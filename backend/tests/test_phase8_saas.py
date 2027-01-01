import hmac
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.security import now, digest
from app.database.seed import seed_id
from app.models import schema as m
from app.workers import webhooks as hooks
from app.services.transactions import ingest_event
from app.schemas.transactions import Event
from test_phase2_auth import env, login, tenant, P
from test_phase3_transactions import setup, event, sim
from test_phase4_investigations import analyst
from test_phase7_portal import customer

A=seed_id("bank-a")
B=seed_id("bank-b")
KEY={"name":"Demo importer","scope":"ingest","days":10}


def session(conn):
    return Session(bind=conn,join_transaction_mode="create_savepoint")


def test_key_lifecycle(env):
    c,pw,_,conn=env
    admin,opts=setup(c,pw)
    other,_=setup(c,pw,"bank-b")
    assert c.post(P+"/api-keys",headers=admin,json={**KEY,"scope":"admin"}).status_code==422
    response=c.post(P+"/api-keys",headers=admin,json=KEY)
    assert response.status_code==201 and response.headers["Cache-Control"]=="no-store"
    issued=response.json()
    auth={"X-API-Key":issued["secret"],"X-Organisation-ID":str(B)}
    key_id=issued["id"]
    url=P+"/transactions/ingest"
    data=event(opts)
    first=c.post(url,headers=auth,json=data)
    assert first.status_code==200 and not first.json()["duplicate"]
    assert c.post(url,headers=auth,json=data).json()["duplicate"]
    usage=c.get(P+"/usage",headers=admin).json()
    assert usage["events"]==usage["api"]==1
    assert c.get(P+"/usage",headers=other).json()["events"]==0
    assert c.delete(P+"/api-keys/"+key_id,headers=other).status_code==404
    for path in ("/api-keys","/audit-logs"):
        listing=c.get(P+path,headers=admin).text
        assert issued["secret"] not in listing and "secret_hash" not in listing
    with session(conn) as db:
        key=db.scalar(select(m.ApiKey).where(m.ApiKey.organisation_id==A))
        assert key.secret_hash==digest(issued["secret"].split(".")[1])
        key.scope={"ingest":False}
        db.commit()
        assert c.post(url,headers=auth,json=data).status_code==403
        key.scope={"ingest":True}
        key.expires_at=now()-timedelta(seconds=1)
        db.commit()
        assert c.post(url,headers=auth,json=data).status_code==403
        key.expires_at=now()+timedelta(days=1)
        db.commit()
    platform=login(c,"platform-admin@example.invalid",pw)
    for status in ("suspended","active"):
        assert c.patch(P+"/platform/organisations/"+str(A),headers=platform,json={"status":status}).status_code==200
        assert c.post(url,headers=auth,json=data).status_code==(404 if status=="suspended" else 200)
    assert c.delete(P+"/api-keys/"+key_id,headers=admin).status_code==200
    assert c.post(url,headers=auth,json=data).status_code==403


def test_roles_limits_and_invoices(env):
    c,pw,_,conn=env
    admin,opts=setup(c,pw)
    platform=login(c,"platform-admin@example.invalid",pw)
    staff=analyst(c,pw)
    for hdr in (staff,customer(c,pw),tenant(platform)):
        for path in ("/usage","/webhooks","/api-keys"):
            assert c.get(P+path,headers=hdr).status_code==403
        assert c.patch(P+"/subscription",headers=hdr,json={"code":"free"}).status_code==403
    assert c.get(P+"/platform/health",headers=platform).json()["database"]=="connected"
    assert c.get(P+"/platform/health",headers=admin).status_code==403
    rows=c.get(P+"/platform/organisations",headers=platform).json()
    assert all(set(x)=={"id","name","status","plan","simulated_event_count"} for x in rows)
    path=P+"/platform/organisations/"+str(A)+"/limits"
    limits={"members":3,"events_per_month":1,"workspaces":1}
    assert c.patch(path,headers=admin,json=limits).status_code==403
    assert c.patch(path,headers=platform,json=limits).status_code==200
    assert c.post(P+"/organisations",headers=admin,json={"name":"Extra bank"}).status_code==429
    assert c.post(P+"/invitations",headers=admin,json={"email":"extra@example.invalid","role":"customer"}).status_code==429
    assert c.post(P+"/transactions/simulate",headers=admin,json=sim(opts,count=2)).status_code==429
    assert c.get(P+"/usage",headers=admin).json()["events"]==0
    assert c.post(P+"/transactions/simulate",headers=admin,json=sim(opts)).status_code==201
    assert c.post(P+"/transactions/simulate",headers=admin,json=sim(opts)).status_code==429
    def change(code):
        return c.patch(P+"/subscription",headers=admin,json={"code":code})
    assert change("free").status_code==409
    assert change("professional").status_code==200
    u=c.get(P+"/usage",headers=admin).json()
    assert u["limits"]=={"events_per_month":25000,"members":10,"workspaces":1}
    assert u["events"]==1 and u["invoices"][0]["status"]=="simulated_no_charge"
    assert c.get(P+"/webhooks",headers=admin).status_code==403
    assert c.get(P+"/reports",headers=admin).status_code==200
    assert c.get(P+"/rules",headers=admin).status_code==200
    assert c.post(P+"/models/rollback",headers=admin,json={"confirm":True}).status_code==403
    assert c.patch(P+"/members/"+str(seed_id("bank-a:membership:customer")),headers=admin,json={"revoke":True}).status_code==200
    assert change("free").status_code==200
    u=c.get(P+"/usage",headers=admin).json()
    assert u["limits"]=={"events_per_month":1000,"members":2,"workspaces":1}
    assert len(u["invoices"])==2
    for path in ("/reports","/webhooks","/rules"):
        assert c.get(P+path,headers=admin).status_code==403
    assert c.post(P+"/transactions/simulate",headers=admin,json=sim(opts)).status_code==201
    with session(conn) as db:
        assert db.scalar(select(func.count()).select_from(m.Outbox).where(m.Outbox.organisation_id==A))==6


def test_sandbox_signature_retry_history_and_isolation(env,monkeypatch):
    c,pw,_,conn=env
    admin,opts=setup(c,pw)
    other,_=setup(c,pw,"bank-b")
    path=P+"/webhooks"
    for url in ("http://localhost","https://127.0.0.1","https://[::1]","https://10.0.0.1",
                "https://169.254.169.254","https://sandbox.example.invalid/events@evil.invalid",hooks.ENDPOINTS[0]+"?x"):
        assert c.post(path,headers=admin,json={"endpoint":url}).status_code==422
    hook=c.post(path,headers=admin,json={"endpoint":hooks.ENDPOINTS[1]}).json()
    assert c.delete(path+"/"+hook["id"],headers=other).status_code==404
    assert c.post(P+"/transactions/simulate",headers=admin,json=sim(opts)).status_code==201
    assert c.get(path,headers=other).json()["deliveries"]==[]
    assert hook["secret"] not in c.get(path,headers=admin).text
    expected={"transaction.scored":{"transaction_id","risk_level","model_version"},
              "alert.created":{"alert_id","severity","case_id"},"case.updated":{"case_id","status"}}
    seen=[]
    original=httpx.MockTransport.handle_request
    def capture(self, request):
        stamp=request.headers["X-CardShield-Timestamp"]
        signature=hmac.digest(hook["secret"].encode(),stamp.encode()+b"."+request.content,"sha256").hex()
        assert hmac.compare_digest(signature,request.headers["X-CardShield-Signature"])
        import json
        payload=json.loads(request.content)
        assert set(payload)==expected[payload["type"]]|{"event_id","type"}
        assert request.headers["X-CardShield-Event-ID"]==payload["event_id"]
        seen.append(payload["event_id"])
        return original(self,request)
    monkeypatch.setattr(httpx.MockTransport,"handle_request",capture)
    def process():
        return c.post(path+"/process",headers=admin).json()["processed"]
    assert process()==3
    data=c.get(path,headers=admin).json()["deliveries"]
    assert {r["kind"] for r in data}==set(expected)
    assert all(r["history"][0]["status"]==503 for r in data)
    with session(conn) as db:
        for d in db.scalars(select(m.Delivery).where(m.Delivery.organisation_id==A)):
            d.next_attempt=now()-timedelta(seconds=1)
        db.commit()
    assert process()==3 and process()==0
    assert len(set(seen))==3 and sorted(seen[:3])==sorted(seen[3:])
    assert all(r["state"]=="delivered" and len(r["history"])==2 for r in c.get(path,headers=admin).json()["deliveries"])
    assert c.delete(path+"/"+hook["id"],headers=admin).status_code==200


def test_rollback_has_no_event_or_delivery(env):
    c,pw,_,conn=env
    admin,opts=setup(c,pw)
    c.post(P+"/webhooks",headers=admin,json={"endpoint":hooks.ENDPOINTS[0]})
    with session(conn) as db:
        ingest_event(db,A,Event(**event(opts)))
        assert db.scalar(select(func.count()).select_from(m.Delivery).where(m.Delivery.organisation_id==A))==3
        db.rollback()
        for table in (m.Outbox,m.Delivery,m.UsageCounter,m.Transaction):
            assert not db.scalar(select(func.count()).select_from(table).where(table.organisation_id==A))


def test_concurrent_ingestion_and_last_quota_slot():
    """Two real PostgreSQL connections must see the winner's commit."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from fastapi import HTTPException
    from sqlalchemy import text
    from sqlalchemy.schema import CreateSchema, DropSchema
    from app.database.session import get_engine
    from app.database.seed import seed
    from app.services.transactions import prepare_catalog, options

    name="phase8_test_"+uuid4().hex
    engine=get_engine()
    search=text(f'SET LOCAL search_path TO "{name}"')
    with engine.begin() as conn:
        conn.execute(CreateSchema(name))
        conn.execute(search)
        cfg=Config(str(Path(__file__).resolve().parents[1]/"alembic.ini"))
        cfg.attributes["connection"]=conn
        command.upgrade(cfg,"head")
    try:
        with Session(engine) as db,db.begin():
            db.execute(search)
            seed(db)
            prepare_catalog(db,A)
            opts=options(db,A)
            db.get(m.Organisation,A).custom_limits={"events_per_month":2}
            key=m.ApiKey(organisation_id=A,prefix=uuid4().hex,scope={"ingest":True},secret_hash=digest(uuid4().hex))
            db.add(key)
            db.flush()
            key_id=key.id
        def race(events):
            barrier=Barrier(2)
            def submit(body):
                try:
                    with Session(engine) as db,db.begin():
                        db.execute(search)
                        barrier.wait(timeout=20)
                        row,duplicate=ingest_event(db,A,Event(**body),api_key_id=key_id)
                        return 200 if duplicate else 201
                except HTTPException as e:
                    return e.status_code
            with ThreadPoolExecutor(max_workers=2) as pool:
                return sorted(pool.map(submit,events))
        first=event(opts)
        assert race([first,first])==[200,201]
        assert race([event(opts),event(opts)])==[201,429]
        with Session(engine) as db:
            db.execute(search)
            usage=db.scalar(select(m.UsageCounter).where(m.UsageCounter.organisation_id==A))
            assert usage.event_count==usage.api_count==2
            assert db.scalar(select(func.count()).select_from(m.Transaction).where(m.Transaction.organisation_id==A))==2
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(name,cascade=True))


def test_worker_terminal_failure_and_disabled_endpoint(env,monkeypatch):
    c,pw,_,conn=env
    admin,opts=setup(c,pw)
    path=P+"/webhooks"
    def configure():
        return c.post(path,headers=admin,json={"endpoint":hooks.ENDPOINTS[0]}).json()["id"]
    hook=configure()
    assert c.post(P+"/transactions/simulate",headers=admin,json=sim(opts)).status_code==201
    assert c.delete(path+"/"+hook,headers=admin).status_code==200
    configure()
    assert c.post(path+"/process",headers=admin).json()["processed"]==0
    case=c.get(P+"/cases",headers=admin).json()[0]
    assert c.patch(P+"/cases/"+case["id"]+"/status",headers=admin,json={"status":"investigating"}).status_code==200
    def timeout(*args):
        raise httpx.ReadTimeout("test transport")
    monkeypatch.setattr(hooks,"send",timeout)
    for expected in (1,1,1,0):
        with session(conn) as db:
            for d in db.scalars(select(m.Delivery).where(m.Delivery.organisation_id==A)):
                d.next_attempt=now()-timedelta(seconds=1)
            db.commit()
        assert c.post(path+"/process",headers=admin).json()["processed"]==expected
    records=c.get(path,headers=admin).json()["deliveries"]
    assert all(r["state"]=="failed" for r in records)
    assert records[0]["kind"]=="case.updated" and len(records[0]["history"])==3
    assert all(r["error"]=="Sandbox transport error" for r in records[0]["history"])


def test_pending_invites_recheck_last_seat_and_month_rollover(env):
    c,pw,mail,conn=env
    reg=c.post(P+"/auth/register",json={"email":"demo8@example.invalid","password":pw,
                                       "name":"Fictional Owner","organisation_name":"Fictional Bank"})
    headers={"Authorization":"Bearer "+reg.json()["access_token"]}
    org=c.get(P+"/organisations",headers=headers).json()[0]["id"]
    headers["X-Organisation-ID"]=org
    for i in range(2):
        assert c.post(P+"/invitations",headers=headers,json={"email":f"demo8-{i}@example.invalid",
                      "role":"fraud_analyst"}).status_code==201
    for token,expected in zip([row[2] for row in mail[-2:]],(200,429)):
        assert c.post(P+"/invitations/accept",json={"token":token,"name":"Fictional Analyst","password":pw}).status_code==expected
    from uuid import UUID
    with session(conn) as db:
        db.add(m.UsageCounter(organisation_id=UUID(org),month="2001-01",event_count=1000,api_count=1000))
        db.commit()
    usage=c.get(P+"/usage",headers=headers).json()
    assert usage["api"]==usage["events"]==0 and usage["members"]==2
    assert c.post(P+"/organisations",headers=headers,json={"name":"Extra bank"}).status_code==429
    assert c.patch(P+"/subscription",headers=headers,json={"code":"enterprise_demo"}).status_code==200
    assert c.post(P+"/organisations",headers=headers,json={"name":"Extra bank"}).status_code==201
    assert c.patch(P+"/subscription",headers=headers,json={"code":"professional"}).status_code==409
