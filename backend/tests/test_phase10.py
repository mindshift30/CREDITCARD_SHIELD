"""Local contract fixture. No hosted score or customer data is used."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from test_phase3_transactions import P, env, setup, sim, external, scoring


def test_model_api_loopback_and_outage(env, monkeypatch):
    c,pw,_,_=env
    h,opts=setup(c,pw)
    calls=[]

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def reply(self,data):
            calls.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            if self.path=="/api/categories":
                self.reply([x["category"] for x in opts["merchants"]])
            else:
                schema={"properties":dict.fromkeys(scoring.EXTERNAL_FIELDS,{})}
                body={"content":{"application/json":{"schema":schema}}}
                self.reply({"paths":{"/api/score":{"post":{"requestBody":body}}}})

        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert set(data)==set(scoring.EXTERNAL_FIELDS)
            self.reply({"risk_score":87})

    def simulate():
        res=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,external=external()))
        assert res.status_code==201
        return res.json()["transactions"][0]

    with ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server:
        monkeypatch.setattr(scoring.get_settings(),"model_api_url",f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setattr(scoring,"_contract_cache",{})
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            tx=simulate()
            assert calls==["/openapi.json","/api/categories","/api/score"]
            assert tx["risk_bucket"]=="critical"
            detail=c.get(P+"/transactions/"+tx["id"],headers=h).json()
            path=P+"/predictions/"+detail["prediction"]["id"]+"/explanation"
            assert c.get(path,headers=h).json()["score"]==87
            alert=c.get(P+"/alerts",headers=h).json()[0]["id"]
            assert c.patch(P+"/alerts/"+alert,headers=h).status_code==200
            other,_=setup(c,pw,"bank-b")
            assert c.get(path,headers=other).status_code==404
        finally:
            server.shutdown()
            thread.join()
    failed=simulate()
    assert failed["scoring_status"]=="unavailable"
    assert failed["suggested_action"]=="simulated_review"


def test_candidate_requires_confirmation(env):
    c,pw,_,_=env
    h,opts=setup(c,pw)
    path=P+"/training-runs"
    assert c.post(path,headers=h,json={"confirm":False}).status_code==422
    run=c.post(path,headers=h,json={"confirm":True})
    assert run.status_code==201,run.text
    assert run.json()["metrics"]["pr_auc"]>0
    assert c.post(P+"/transactions/simulate",headers=h,json=sim(opts,amount="-1")).status_code==422


def test_single_row_matches_fitted_pipelines():
    import numpy as np
    import pandas as pd
    import joblib
    frame=pd.read_csv(scoring.ARTIFACTS/"synthetic_transactions.csv").iloc[::197][list(scoring.FEATURE_FIELDS)].copy()
    frame.loc[frame.index[0],"location"]="fictional-unseen"
    logistic=joblib.load(scoring.ARTIFACTS/"logistic_regression.joblib")
    forest=joblib.load(scoring.ARTIFACTS/"isolation_forest.joblib")
    rows=frame.to_dict("records")
    values=np.vstack([scoring.single_row(logistic.named_steps["preprocess"],r) for r in rows])
    np.testing.assert_allclose(logistic.named_steps["model"].predict_proba(values),
                               logistic.predict_proba(frame),rtol=1e-12,atol=1e-12)
    np.testing.assert_allclose([scoring.isolation_value(forest,r) for r in rows],
                               -forest.score_samples(frame),rtol=1e-12,atol=1e-12)

def test_customer_aliases_and_tenant_behaviour(env):
    from test_phase2_auth import tenant, login
    from app.database.seed import seed_id
    c,pw,_,_=env
    admin,opts=setup(c,pw)
    me=tenant(login(c,"bank-a-customer@example.invalid",pw))
    b,_=setup(c,pw,"bank-b")
    tx=c.post(P+"/transactions/simulate",headers=admin,
              json=sim(opts,card_id=str(seed_id("bank-a:card:1")))).json()["transactions"][0]["id"]
    assert c.get(P+"/me/transactions",headers=me).json()[0]["id"]==tx
    assert c.get(P+"/me/transactions",headers=admin).status_code==403
    complaint={"transaction_id":tx,"reason":"Fictional disputed purchase"}
    assert c.post(P+"/me/disputes",headers=me,json=complaint).status_code==201
    people=c.get(P+"/customers",headers=admin).json()
    paths=[P+"/customers/"+p["id"]+"/behaviour" for p in people]
    assert any(tx in c.get(path,headers=admin).text for path in paths)
    assert c.get(paths[0],headers=b).status_code==404
    assert c.get(paths[0],headers=me).status_code==403

def test_scoring_catalogue_isolation_and_atomic_side_effects(env):
    from sqlalchemy import select,func
    from sqlalchemy.orm import Session
    from app.models import schema as m
    from app.database.seed import seed_id
    from app.workers.webhooks import publish
    import pytest
    c,pw,_,conn=env
    a,opts=setup(c,pw)
    _,foreign=setup(c,pw,"bank-b")
    for field,group in (("card_id","cards"),("merchant_id","merchants"),("device_id","devices")):
        mixed=sim(opts,**{field:foreign[group][0]["id"]})
        assert c.post(P+"/transactions/simulate",headers=a,json=mixed).status_code==404
    assert c.get(P+"/usage",headers=a).json()["events"]==0
    aid=seed_id("bank-a")
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        with pytest.raises(ValueError,match="tenant mismatch"):
            publish(db,aid,"case.updated",targets=(seed_id("bank-b"),[]))
        for kind in [m.Transaction,m.Outbox,m.Alert,m.Case]:
            assert db.scalar(select(func.count()).select_from(kind).where(kind.organisation_id==aid))==0
