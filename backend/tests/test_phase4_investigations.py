from datetime import timedelta
from uuid import uuid4
import pytest
from sqlalchemy import select,func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database.seed import seed_id
from app.core.security import now
from app.models import schema as m
from app.services import scoring
from test_phase2_auth import env,login,tenant,P
from test_phase3_transactions import setup,sim,external

def analyst(c,pw,bank="bank-a"):
    return tenant(login(c,bank+"-fraud_analyst@example.invalid",pw),bank)

def make(c,pw,monkeypatch,score=87):
    h,opts=setup(c,pw)
    monkeypatch.setattr(scoring,"contract",lambda url:{x["category"] for x in opts["merchants"]})
    monkeypatch.setattr(scoring,"external_score",lambda payload:(score,{"explanation":"Fictional test response"}))
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,external=external()))
    assert r.status_code==201,r.text
    tx=r.json()["transactions"][0]
    return h,tx

def get_case(c,h,tx):
    rows=c.get(P+"/cases",headers=h).json()
    return next(x for x in rows if x["transaction_id"]==tx["id"])

def test_high_risk_duplicate_and_alert_audit(env,monkeypatch):
    c,pw,_,conn=env;h,tx=make(c,pw,monkeypatch)
    case=get_case(c,h,tx);cid=case["id"]
    assert case["status"]=="open" and case["severity"]=="critical"
    for _ in range(2):
        r=c.post(P+"/cases",headers=h,json={"transaction_id":tx["id"]})
        assert r.status_code==201 and r.json()["duplicate"] and r.json()["id"]==cid
    assert len(c.get(P+"/cases",headers=h).json())==1
    fraud=c.get(P+"/fraud-detection?risk=critical",headers=h).json()
    assert fraud[0]["score"]==87 and fraud[0]["label"] is None and fraud[0]["case_id"]==cid
    alerts=c.get(P+"/alerts?unread=true&severity=critical",headers=h).json()
    assert len(alerts)==1 and alerts[0]["case_id"]==cid
    aid=alerts[0]["id"]
    a=c.patch(P+"/alerts/"+aid+"/acknowledge",headers=h)
    b=c.patch(P+"/alerts/"+aid+"/acknowledge",headers=h)
    assert a.status_code==b.status_code==200 and a.json()==b.json()
    assert c.get(P+"/alerts?unread=true",headers=h).json()==[]
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        org=seed_id("bank-a")
        assert db.scalar(select(func.count()).select_from(m.Case).where(m.Case.organisation_id==org))==1
        actions=db.scalars(select(m.AuditLog.action).where(m.AuditLog.organisation_id==org)).all()
        assert actions.count("case.created")==1 and actions.count("alert.created")==1 and actions.count("alert.acknowledged")==1
        with pytest.raises(IntegrityError) as err:
            with db.begin_nested():
                db.add(m.Case(organisation_id=org,transaction_id=__import__("uuid").UUID(tx["id"]),status="open",priority="normal"))
                db.flush()
        assert err.value.orig.sqlstate=="23505"

def test_lifecycle_assignment_evidence_and_human_label(env,monkeypatch):
    c,pw,_,conn=env;admin,tx=make(c,pw,monkeypatch)
    h=analyst(c,pw);case=get_case(c,h,tx);cid=case["id"];base=P+"/cases/"+cid
    people=c.get(P+"/cases/reviewers",headers=h).json();assert len(people)==1
    reviewer=people[0]["id"]
    assert c.patch(base+"/assign",headers=h,json={"reviewer_id":reviewer}).status_code==200
    assert c.get(P+"/cases?assignment=mine",headers=h).json()[0]["id"]==cid
    assert c.get(P+"/cases?assignment=unassigned",headers=h).json()==[]
    assert c.patch(base+"/status",headers=h,json={"status":"investigating"}).status_code==200
    assert c.post(base+"/notes",headers=h,json={"text":"Fictional merchant evidence reviewed."}).status_code==201
    assert c.patch(base+"/status",headers=h,json={"status":"pending_review"}).status_code==200
    assert c.patch(base+"/status",headers=h,json={"status":"investigating","reason":"Need additional evidence"}).status_code==200
    assert c.patch(base+"/status",headers=h,json={"status":"pending_review"}).status_code==200
    assert c.patch(base+"/status",headers=h,json={"status":"closed","disposition":"confirmed_fraud","reason":"Human reviewed fictional evidence"}).status_code==200
    d=c.get(base,headers=h).json()
    assert d["status"]=="closed" and d["disposition"]=="confirmed_fraud" and d["allowed_next"]==[]
    assert d["evidence"]["prediction"]["score"]==87 and d["evidence"]["rule_hits"]==[]
    closed=next(e for e in d["timeline"] if e["kind"]=="closed")
    assert closed["actor_id"]==reviewer and closed["disposition"]=="confirmed_fraud" and closed["reason"] and closed["created_at"]
    assert any(e["kind"]=="note" and e["text"]=="Fictional merchant evidence reviewed." for e in d["timeline"])
    assert c.get(P+"/fraud-detection?label=confirmed_fraud",headers=h).json()[0]["label"]=="confirmed_fraud"
    assert c.patch(base+"/status",headers=h,json={"status":"investigating","reason":"Recheck"}).status_code==403
    assert c.patch(base+"/status",headers=admin,json={"status":"investigating"}).status_code==422
    assert c.patch(base+"/status",headers=admin,json={"status":"investigating","reason":"Authorised new evidence"}).status_code==200
    d=c.get(base,headers=admin).json()
    assert d["status"]=="investigating" and d["disposition"] is None
    assert any(e["kind"]=="closed" and e["disposition"]=="confirmed_fraud" for e in d["timeline"])
    assert any(e["kind"]=="reopened" and e["reason"]=="Authorised new evidence" for e in d["timeline"])
    assert c.patch(base+"/status",headers=h,json={"status":"closed","disposition":"inconclusive","reason":"Second human review"}).status_code==200
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        audits=db.scalars(select(m.AuditLog).where(m.AuditLog.organisation_id==seed_id("bank-a"),m.AuditLog.target==cid)).all()
        assert {"case.created","case.assigned","case.status_changed","case.note_added","case.closed","case.reopened"} <= {a.action for a in audits}
        assert all(a.timestamp and a.actor for a in audits)

def test_invalid_states_no_audit_or_mutation(env,monkeypatch):
    c,pw,_,_=env;h,tx=make(c,pw,monkeypatch);cid=get_case(c,h,tx)["id"];base=P+"/cases/"+cid
    assert c.patch(base+"/status",headers=h,json={"status":"closed","disposition":"legitimate","reason":"Skip investigation"}).status_code==409
    assert c.patch(base+"/status",headers=h,json={"status":"pending_review"}).status_code==409
    assert c.patch(base+"/status",headers=h,json={"status":"open"}).status_code==409
    assert c.patch(base+"/status",headers=h,json={"status":"bogus"}).status_code==422
    assert c.post(base+"/notes",headers=h,json={"text":"   "}).status_code==422
    assert c.patch(base+"/status",headers=h,json={"status":"investigating","disposition":"legitimate"}).status_code==422
    assert c.get(base,headers=h).json()["status"]=="open"
    assert len(c.get(base,headers=h).json()["timeline"])==1
    assert c.patch(base+"/status",headers=h,json={"status":"investigating"}).status_code==200
    assert c.patch(base+"/status",headers=h,json={"status":"closed","disposition":"legitimate"}).status_code==422
    assert c.patch(base+"/status",headers=h,json={"status":"closed","reason":"Reviewed"}).status_code==422
    assert c.patch(base+"/status",headers=h,json={"status":"closed","disposition":"legitimate","reason":"Reviewed by human"}).status_code==200
    assert c.post(base+"/notes",headers=h,json={"text":"Invalid closed note"}).status_code==409
    assert c.get(base,headers=h).json()["disposition"]=="legitimate"

def test_tenant_and_role_isolation_all_case_routes(env,monkeypatch):
    c,pw,_,_=env;h,tx=make(c,pw,monkeypatch);cid=get_case(c,h,tx)["id"];base=P+"/cases/"+cid
    aid=c.get(P+"/alerts",headers=h).json()[0]["id"]
    foreign=analyst(c,pw,"bank-b")
    for path in ["/cases","/alerts","/fraud-detection"]:
        assert c.get(P+path,headers=foreign).json()==[]
    for method,path,data in [("GET",base,None),("POST",P+"/cases",{"transaction_id":tx["id"]}),
        ("PATCH",base+"/assign",{"reviewer_id":str(uuid4())}),("POST",base+"/notes",{"text":"Cross tenant"}),
        ("PATCH",base+"/status",{"status":"investigating"}),("PATCH",P+"/alerts/"+aid+"/acknowledge",None)]:
        assert c.request(method,path,headers=foreign,json=data).status_code==404
    foreign_id=c.get(P+"/cases/reviewers",headers=foreign).json()[0]["id"]
    assert c.patch(base+"/assign",headers=h,json={"reviewer_id":foreign_id}).status_code==404
    customer=tenant(login(c,"bank-a-customer@example.invalid",pw))
    platform=tenant(login(c,"platform-admin@example.invalid",pw))
    for auth in (customer,platform):
        for method,path,body in [("GET",P+"/cases",None),("GET",base,None),("GET",P+"/alerts",None),("GET",P+"/fraud-detection",None),("POST",base+"/notes",{"text":"Denied"}),("PATCH",P+"/alerts/"+aid+"/acknowledge",None)]:
            assert c.request(method,path,headers=auth,json=body).status_code==403
    assert c.get(base,headers=h).json()["status"]=="open"

def test_manual_low_risk_and_filters(env,monkeypatch):
    c,pw,_,_=env;h,tx=make(c,pw,monkeypatch,score=2)
    assert c.get(P+"/cases",headers=h).json()==[]
    assert c.get(P+"/fraud-detection?label=unreviewed",headers=h).json()[0]["score"]==2
    first=c.post(P+"/cases",headers=h,json={"transaction_id":tx["id"]})
    assert first.status_code==201 and not first.json()["duplicate"]
    assert c.post(P+"/cases",headers=h,json={"transaction_id":tx["id"]}).json()["duplicate"]
    rows=c.get(P+"/cases",headers=h,params={"status":"open","severity":"low","assignment":"unassigned","start":(now()-timedelta(days=1)).isoformat(),"end":(now()+timedelta(days=1)).isoformat()}).json()
    assert len(rows)==1
    assert c.get(P+"/cases?severity=critical",headers=h).json()==[]
    assert c.get(P+"/cases?start=2025-01-01T00:00:00",headers=h).status_code==422
    assert c.get(P+"/alerts",headers=h).json()==[]
