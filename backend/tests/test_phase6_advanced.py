from datetime import timedelta
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.security import now
from app.models import schema as m
from app.services import scoring
from app.database.seed import seed_id
from test_phase2_auth import env,login,tenant,P
from test_phase3_transactions import setup,sim,external

def rule(name="Large amount",enabled=True,action="hold"):
    return {"name":name,"enabled":enabled,"action":action,"conditions":[{"field":"amount","operator":"gte","value":500}]}
def fictional():
    return {"amount":600,"hour":12,"amount_deviation":2,"recent_count":1,"seconds_since_previous":3600,
        "channel":"pos","merchant_category":"grocery_pos","device_type":"mobile","location":"fictional-local","currency":"INR"}

def test_rule_versions_preview_scope_and_audit(env,monkeypatch):
    c,pw,_,conn=env;h,opts=setup(c,pw);b,_=setup(c,pw,"bank-b")
    analyst=tenant(login(c,"bank-a-fraud_analyst@example.invalid",pw))
    customer=tenant(login(c,"bank-a-customer@example.invalid",pw))
    platform=tenant(login(c,"platform-admin@example.invalid",pw))
    data=rule()
    assert c.post(P+"/rules",headers=analyst,json=data).status_code==403
    for auth in (customer,platform):
        assert c.get(P+"/rules",headers=auth).status_code==403
        assert c.post(P+"/rules/preview",headers=auth,json={"rule":{k:v for k,v in data.items() if k!="name"},"event":fictional()}).status_code==403
    invalid={**data,"conditions":[{"field":"__import__","operator":"eq","value":"bad"}]}
    assert c.post(P+"/rules",headers=h,json=invalid).status_code==422
    r=c.post(P+"/rules",headers=h,json=data);assert r.status_code==201,r.text
    a=r.json()
    assert c.get(P+"/rules",headers=b).json()==[]
    assert c.get(P+"/rules/"+a["id"]+"/versions",headers=b).status_code==404
    new={k:v for k,v in data.items() if k!="name"}
    pre=c.post(P+"/rules/preview",headers=analyst,json={"rule":new,"event":fictional()})
    assert pre.status_code==200,pre.text
    assert pre.json()["would_hit"]
    assert c.get(P+"/transactions",headers=h).json()==[]
    assert c.patch(P+"/rules/"+a["id"],headers=b,json={**new,"expected_version":1}).status_code==404
    monkeypatch.setattr(scoring,"contract",lambda _:{x["category"] for x in opts["merchants"]})
    monkeypatch.setattr(scoring,"external_score",lambda _:(5,{"method":"test"}))
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="700",external=external()))
    assert r.status_code==201,r.text
    tx=r.json()["transactions"][0];assert tx["risk_bucket"]=="high"
    detail=c.get(P+"/transactions/"+tx["id"],headers=h).json()
    assert detail["prediction"]["score"]==5 and detail["case_ids"] and detail["rule_hits"][0]["version"]==1
    r=c.patch(P+"/rules/"+a["id"],headers=h,json={**new,"enabled":False,"expected_version":1})
    assert r.status_code==200,r.text
    assert r.json()["version"]==2
    assert c.patch(P+"/rules/"+a["id"],headers=h,json={**new,"expected_version":1}).status_code==409
    assert [x["version"] for x in c.get(P+"/rules/"+a["id"]+"/versions",headers=h).json()]==[2,1]
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="700",external=external()))
    assert r.json()["transactions"][0]["risk_bucket"]=="low"
    assert c.get(P+"/transactions/"+tx["id"],headers=h).json()["rule_hits"][0]["version"]==1
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        actions=set(db.scalars(select(m.AuditLog.action).where(m.AuditLog.organisation_id==seed_id("bank-a"))))
        assert {"rule.created","rule.revised"}<=actions

def test_model_calibration_shap_anomaly_and_rollback(env):
    c,pw,_,conn=env;h,opts=setup(c,pw);b,_=setup(c,pw,"bank-b")
    models=c.get(P+"/models",headers=h).json()
    x=next(v for v in models if v["version"].startswith("xgboost-"))
    lr=next(v for v in models if v["version"].startswith("logistic_regression-"))
    assert x["metrics"]["calibrated"] and x["metrics"]["calibration"]["validation_brier_after"]<x["metrics"]["calibration"]["validation_brier_before"]
    assert c.post(P+"/models/"+x["id"]+"/activate",headers=b,json={"confirm":True}).status_code==404
    assert c.post(P+"/models/rollback",headers=h,json={"confirm":True}).status_code==409
    for v in (lr,x):
        for action in ("approve","activate"):
            r=c.post(P+"/models/"+v["id"]+"/"+action,headers=h,json={"confirm":True})
            assert r.status_code==200,r.text
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="1000"))
    assert r.status_code==201,r.text
    tx=r.json()["transactions"][0]
    d=c.get(P+"/transactions/"+tx["id"],headers=h).json()
    assert d["prediction"]["model_version"]==x["version"] and d["prediction"]["explanation"]["method"]=="shap",d
    assert "calibrated synthetic" in d["prediction"]["explanation"]["score_label"]
    assert d["anomaly"] and "not fraud probability" in d["anomaly"]["meaning"]
    assert d["behaviour_profile"]["prior_events"]==0
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="200"))
    d2=c.get(P+"/transactions/"+r.json()["transactions"][0]["id"],headers=h).json()
    assert d2["behaviour_profile"]["prior_events"]==1 and d2["behaviour_profile"]["mean_amount"]==1000
    # Different currency has its own behaviour profile.
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,currency="USD"))
    assert c.get(P+"/transactions/"+r.json()["transactions"][0]["id"],headers=h).json()["behaviour_profile"]["prior_events"]==0
    assert c.get(P+"/models/activations",headers=b).json()==[]
    r=c.post(P+"/models/rollback",headers=h,json={"confirm":True});assert r.status_code==200,r.text
    assert r.json()["model_id"]==lr["id"]
    assert next(v for v in c.get(P+"/models",headers=h).json() if v["active"])["id"]==lr["id"]
    assert len(c.get(P+"/models/activations",headers=h).json())==3
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        assert db.scalar(select(m.AuditLog.id).where(m.AuditLog.organisation_id==seed_id("bank-a"),m.AuditLog.action=="model.rolled_back"))

def test_rules_never_lower_review_or_mask_scoring_failure(env,monkeypatch):
    c,pw,_,_=env;h,opts=setup(c,pw)
    assert c.post(P+"/rules",headers=h,json=rule(action="verify")).status_code==201
    monkeypatch.setattr(scoring,"contract",lambda _:{x["category"] for x in opts["merchants"]})
    monkeypatch.setattr(scoring,"external_score",lambda _:(95,{"method":"test"}))
    tx=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="700",external=external())).json()["transactions"][0]
    assert tx["risk_bucket"]=="critical"
    def fail(_):raise scoring.ScoringUnavailable("external_scoring_unavailable")
    monkeypatch.setattr(scoring,"external_score",fail)
    tx=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="700",external=external())).json()["transactions"][0]
    assert tx["risk_bucket"]=="unavailable" and tx["suggested_action"]=="simulated_review"
    d=c.get(P+"/transactions/"+tx["id"],headers=h).json()
    assert d["rule_hits"] and d["case_ids"] and d["prediction"] is None
