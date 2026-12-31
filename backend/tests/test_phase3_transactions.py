from datetime import datetime,timezone
from secrets import token_urlsafe
from uuid import uuid4
import csv,io
import pytest
import httpx
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.core.security import digest,now
from app.database.seed import seed_id
from app.models import schema as m
from app.services import scoring
from machine_learning.features.shared import policy,extract_features
from test_phase2_auth import env,login,tenant,P

def setup(c,pw,bank="bank-a"):
    h=tenant(login(c,bank+"-organisation_admin@example.invalid",pw),bank)
    r=c.post(P+"/transactions/setup",headers=h)
    assert r.status_code==200,r.text
    return h,r.json()

def event(opts,**extra):
    return {"event_key":"sim-"+uuid4().hex,"event_time":datetime.now(timezone.utc).isoformat(),
        "card_id":opts["cards"][0]["id"],"merchant_id":opts["merchants"][0]["id"],
        "device_id":opts["devices"][0]["id"],"amount":"100.00","currency":"INR","channel":"pos",
        "location":"fictional-local",**extra}

def sim(opts,**extra):
    e=event(opts);return {k:v for k,v in e.items() if k not in ("event_key","event_time")}|extra

def external():
    return {"city_pop":10000,"customer_age":35,"lat":0.1,"long":0.2,"merch_lat":0.3,"merch_long":0.4}

def test_demo_policy_and_history():
    assert [policy(x)[0] for x in [0,30,31,60,61,80,81,100,None]]==["low","low","medium","medium","high","high","critical","critical","unavailable"]
    t=now()
    f=extract_features(100,t,"pos","grocery_pos","mobile","fictional-local",[(t,10)])
    assert f["recent_count"]==0 and f["amount_deviation"]==0

def test_local_model_registry_and_tenant_isolation(env):
    c,pw,_,_=env
    h,opts=setup(c,pw)
    rows=c.get(P+"/models",headers=h).json()
    lr=next(v for v in rows if v["version"].startswith("logistic_regression-"))
    assert lr["metrics"]["pr_auc"]>0
    assert c.post(P+"/models/"+lr["id"]+"/activate",headers=h,json={"confirm":True}).status_code==404
    assert c.post(P+"/models/"+lr["id"]+"/approve",headers=h,json={"confirm":True}).status_code==200
    assert c.post(P+"/models/"+lr["id"]+"/activate",headers=h,json={"confirm":True}).status_code==200
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts))
    assert r.status_code==201,r.text
    tx=r.json()["transactions"][0]
    assert tx["scoring_status"]=="scored",tx
    detail=c.get(P+"/transactions/"+tx["id"],headers=h).json()
    assert detail["prediction"]["model_version"]==lr["version"]
    assert 0<=detail["prediction"]["score"]<=100
    assert detail["features"] and detail["prediction"]["explanation"]["contributions"]
    other,_=setup(c,pw,"bank-b")
    assert c.get(P+"/transactions/"+tx["id"],headers=other).status_code==404
    assert c.get(P+"/transactions",headers=other).json()==[]
    assert c.get(P+"/transactions/"+tx["id"],headers=tenant(h,"bank-b")).status_code==404
    assert c.get(P+"/transactions/export",headers=h).status_code==200

def test_external_high_risk_and_failure(env,monkeypatch):
    c,pw,_,conn=env
    h,opts=setup(c,pw)
    monkeypatch.setattr(scoring,"contract",lambda url:{x["category"] for x in opts["merchants"]})
    monkeypatch.setattr(scoring,"external_score",lambda payload:(87,{"method":"test-response"}))
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,external=external()))
    assert r.status_code==201,r.text
    tx=r.json()["transactions"][0]
    assert tx["risk_bucket"]=="critical"
    detail=c.get(P+"/transactions/"+tx["id"],headers=h).json()
    assert detail["prediction"]["score"]==87 and detail["case_ids"]
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        assert db.scalar(select(func.count()).select_from(m.Alert).where(m.Alert.organisation_id==seed_id("bank-a")))==1
    def unavailable(_):raise scoring.ScoringUnavailable("external_scoring_unavailable")
    monkeypatch.setattr(scoring,"external_score",unavailable)
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,external=external()))
    assert r.status_code==201,r.text
    tx=r.json()["transactions"][0]
    assert tx["scoring_status"]=="unavailable" and tx["suggested_action"]=="simulated_review"
    detail=c.get(P+"/transactions/"+tx["id"],headers=h).json()
    assert detail["prediction"] is None and detail["case_ids"]

def test_external_response_validation(monkeypatch):
    payload=dict(zip(scoring.EXTERNAL_FIELDS,["2025-01-01 00:00:00","grocery_pos",10,10000,35,0,0,0,0]))
    monkeypatch.setattr(scoring,"contract",lambda _:{"grocery_pos"})
    for invalid in [True,"80",101,-1,None]:
        scoring._contract_cache.clear()
        real=httpx.Client
        with monkeypatch.context() as mp:
            mp.setattr(scoring.httpx,"Client",lambda **kw:real(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={"risk_score":invalid}))))
            with pytest.raises(scoring.ScoringUnavailable):scoring.external_score(payload)
    scoring._contract_cache.clear()

def test_api_key_duplicate_quota_revocation(env):
    c,pw,_,conn=env
    h,opts=setup(c,pw)
    secret=token_urlsafe(24);prefix="demo-"+uuid4().hex
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        key=m.ApiKey(organisation_id=seed_id("bank-a"),prefix=prefix,secret_hash=digest(secret),scope={"ingest":True})
        db.add(key);db.flush();kid=key.id
        org=db.get(m.Organisation,seed_id("bank-a"));plan=db.get(m.Plan,org.plan_id)
        plan.limits={"events_per_month":1};db.commit()
    auth={"X-API-Key":prefix+"."+secret}
    e=event(opts)
    a=c.post(P+"/transactions/ingest",headers=auth,json=e)
    assert a.status_code==200,a.text
    b=c.post(P+"/transactions/ingest",headers=auth,json=e)
    assert b.status_code==200 and b.json()["duplicate"] and a.json()["id"]==b.json()["id"]
    assert c.post(P+"/transactions/ingest",headers=auth,json={**e,"amount":"101"}).status_code==409
    assert c.post(P+"/transactions/ingest",headers=auth,json=event(opts)).status_code==429
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        usage=db.scalar(select(m.UsageCounter).where(m.UsageCounter.organisation_id==seed_id("bank-a")))
        assert usage.event_count==1
        db.get(m.ApiKey,kid).revoked_at=now();db.commit()
    assert c.post(P+"/transactions/ingest",headers=auth,json=event(opts)).status_code==403

def test_csv_invalid_duplicate_and_customer_ownership(env):
    c,pw,_,_=env
    h,opts=setup(c,pw)
    linked=next(x for x in opts["cards"] if x["id"]==str(seed_id("bank-a:card:1")))
    other=next(x for x in opts["cards"] if x["id"]!=linked["id"])
    e=event(opts,card_id=linked["id"]); e2=event(opts,card_id=other["id"])
    rows=[e,e,e2,{**event(opts),"amount":"-1"}]
    buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=list(e));w.writeheader();w.writerows(rows)
    def csv_upload(path):return c.post(P+path,headers=h,files={"file":("fictional.csv",buf.getvalue(),"text/csv")})
    preview=csv_upload("/transactions/import/preview")
    assert preview.status_code==200,preview.text
    assert preview.json()["valid_rows"]==2 and len(preview.json()["errors"])==1 and len(preview.json()["duplicate_rows"])==1
    r=csv_upload("/transactions/import")
    assert r.status_code==200,r.text
    assert r.json()["created"]==2
    assert csv_upload("/transactions/import").json()["created"]==0
    customer=tenant(login(c,"bank-a-customer@example.invalid",pw))
    visible=c.get(P+"/transactions",headers=customer).json()
    assert len(visible)==1 and visible[0]["event_key"]==e["event_key"]
    hidden=next(x for x in c.get(P+"/transactions",headers=h).json() if x["event_key"]==e2["event_key"])
    assert c.get(P+"/transactions/"+hidden["id"],headers=customer).status_code==404
    assert c.post(P+"/transactions/simulate",headers=customer,json=sim(opts)).status_code==403
    assert c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="-1")).status_code==422
