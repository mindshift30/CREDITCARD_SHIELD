from pathlib import Path
from uuid import uuid4
from secrets import token_urlsafe
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.main import app
from app.database.session import get_db, get_engine
from app.database.seed import seed, seed_id
from app.core.security import hash_password
from app.models import schema as m
from app.services import demo_mail
from app.routers.auth import _attempts

P="/api/v1"
@pytest.fixture
def env(monkeypatch):
    name="phase2_test_"+uuid4().hex
    password=token_urlsafe(24)
    mail=[]
    monkeypatch.setattr(demo_mail,"deliver",lambda email,kind,token:mail.append((email,kind,token)))
    _attempts.clear()
    with get_engine().connect() as conn:
        tx=conn.begin()
        try:
            conn.execute(text(f'CREATE SCHEMA "{name}"'))
            conn.execute(text(f'SET LOCAL search_path TO "{name}"'))
            cfg=Config(str(Path(__file__).resolve().parents[1]/"alembic.ini"))
            cfg.attributes["connection"]=conn
            command.upgrade(cfg,"head")
            with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
                seed(db)
                for u in db.scalars(select(m.User)):
                    u.password_hash=hash_password(password); u.status="active"
                db.commit()
            def override():
                with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
                    yield db
            app.dependency_overrides[get_db]=override
            with TestClient(app) as client:
                yield client,password,mail,conn
        finally:
            app.dependency_overrides.clear()
            tx.rollback()

def login(c,email,pw):
    r=c.post(P+"/auth/login",json={"email":email,"password":pw})
    assert r.status_code==200,r.text
    return {"Authorization":"Bearer "+r.json()["access_token"]}

def tenant(h,bank="bank-a"):
    return {**h,"X-Organisation-ID":str(seed_id(bank))}

def test_session_rotation_logout_and_profile(env):
    c,pw,_,_=env
    h=login(c,"bank-a-organisation_admin@example.invalid",pw)
    old=c.cookies.get("cs_refresh")
    assert old
    r=c.post(P+"/auth/refresh"); assert r.status_code==200
    new=c.cookies.get("cs_refresh"); assert new!=old
    assert c.post(P+"/auth/refresh",cookies={"cs_refresh":old}).status_code==401
    h={"Authorization":"Bearer "+r.json()["access_token"]}
    assert c.patch(P+"/auth/me",headers=h,json={"name":"Fictional Admin"}).json()["name"]=="Fictional Admin"
    assert len(c.get(P+"/auth/sessions",headers=h).json())==1
    assert c.post(P+"/auth/logout",headers=h).status_code==200
    assert c.get(P+"/auth/me",headers=h).status_code==401

def test_tenant_roles_and_target_isolation(env):
    c,pw,_,conn=env
    admin=login(c,"bank-a-organisation_admin@example.invalid",pw)
    assert [x["name"] for x in c.get(P+"/organisations",headers=admin).json()]==["Bank A"]
    assert c.get(P+"/members",headers=tenant(admin,"bank-b")).status_code==404
    own=c.get(P+"/members",headers=tenant(admin)).json()
    assert len(own)==3
    other=seed_id("bank-b:membership:fraud_analyst")
    assert c.patch(P+"/members/"+str(other),headers=tenant(admin),json={"revoke":True}).status_code==404
    assert c.patch(P+"/organisations/"+str(seed_id("bank-b")),headers=tenant(admin),json={"name":"Wrong"}).status_code==404
    analyst=login(c,"bank-a-fraud_analyst@example.invalid",pw)
    assert c.get(P+"/role/analyst",headers=tenant(analyst)).status_code==200
    assert c.get(P+"/members",headers=tenant(analyst)).status_code==403
    assert c.get(P+"/platform/organisations",headers=analyst).status_code==403
    customer=login(c,"bank-a-customer@example.invalid",pw)
    assert c.get(P+"/role/customer",headers=tenant(customer)).json()["customer"]["synthetic_ref"]=="demo-customer-1"
    assert c.get(P+"/role/customer",headers=tenant(customer,"bank-b")).status_code==404
    assert c.get(P+"/role/analyst",headers=tenant(customer)).status_code==403
    platform=login(c,"platform-admin@example.invalid",pw)
    assert c.get(P+"/organisations",headers=platform).json()==[]
    assert c.get(P+"/workspace",headers=tenant(platform)).status_code==403
    assert c.get(P+"/role/customer",headers=tenant(platform)).status_code==403
    rows=c.get(P+"/platform/organisations",headers=platform).json()
    assert set(x["name"] for x in rows)=={"Bank A","Bank B"}
    assert all("email" not in x and "customer" not in x for x in rows)
    assert c.patch(P+"/platform/organisations/"+str(seed_id("bank-a")),headers=platform,json={"status":"suspended"}).status_code==200
    assert c.get(P+"/workspace",headers=tenant(admin)).status_code==404

def test_register_invite_role_changes_and_audit(env):
    c,pw,mail,_=env
    r=c.post(P+"/auth/register",json={"email":"new@example.invalid","name":"Fictional Owner","password":pw,"organisation_name":"Bank C"})
    assert r.status_code==201,r.text
    h={"Authorization":"Bearer "+r.json()["access_token"]}
    org=c.get(P+"/organisations",headers=h).json()[0]
    assert org["role"]=="organisation_admin"
    h={**h,"X-Organisation-ID":org["id"]}
    inv=c.post(P+"/invitations",headers=h,json={"email":"invitee@example.invalid","role":"fraud_analyst"})
    assert inv.status_code==201,inv.text
    assert "token" not in inv.json()
    assert mail[-1][:2]==("invitee@example.invalid","invitation")
    token=mail[-1][2]
    r=c.post(P+"/invitations/accept",json={"token":token,"password":pw,"name":"Fictional Analyst"})
    assert r.status_code==200,r.text
    assert c.post(P+"/invitations/accept",json={"token":token,"password":pw}).status_code==400
    analyst={"Authorization":"Bearer "+r.json()["access_token"],"X-Organisation-ID":org["id"]}
    assert c.get(P+"/role/analyst",headers=analyst).status_code==200
    rows=c.get(P+"/members",headers=h).json()
    owner=next(x for x in rows if x["role"]=="organisation_admin")
    member=next(x for x in rows if x["role"]=="fraud_analyst")
    assert c.patch(P+"/members/"+owner["id"],headers=h,json={"revoke":True}).status_code==409
    assert c.patch(P+"/members/"+member["id"],headers=h,json={"revoke":True}).status_code==200
    assert c.get(P+"/role/analyst",headers=analyst).status_code==404
    assert "membership.revoked" in {x["action"] for x in c.get(P+"/audit-logs",headers=h).json()}

def test_reset_single_use_and_revokes_sessions(env):
    c,pw,mail,_=env
    email="bank-a-customer@example.invalid"
    h=login(c,email,pw)
    assert c.post(P+"/auth/password/forgot",json={"email":email}).status_code==200
    token=mail[-1][2]
    replacement=token_urlsafe(24)
    assert c.post(P+"/auth/password/reset",json={"token":token,"password":replacement}).status_code==200
    assert c.post(P+"/auth/password/reset",json={"token":token,"password":replacement}).status_code==400
    assert c.get(P+"/auth/me",headers=h).status_code==401
    assert c.post(P+"/auth/login",json={"email":email,"password":pw}).status_code==401
    login(c,email,replacement)

def test_validation_and_cookie_origin(env):
    c,pw,_,_=env
    r=c.post(P+"/auth/register",json={"email":"invalid","password":pw,"name":"Fictional","organisation_name":"Demo"})
    assert r.status_code==422 and pw not in r.text
    assert c.post(P+"/auth/login",headers={"Origin":"https://evil.example"},json={"email":"bank-a-customer@example.invalid","password":pw}).status_code==403
    assert c.get(P+"/members").status_code==401


def test_local_demo_mail_file(tmp_path):
    import json
    token=token_urlsafe(32)
    path=demo_mail.deliver("fictional@example.invalid","password_reset",token,directory=tmp_path)
    data=json.loads(path.read_text(encoding="utf-8"))
    assert data["to"]=="fictional@example.invalid" and data["link"].endswith("#token="+token)
