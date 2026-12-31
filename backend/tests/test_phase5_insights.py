from datetime import timedelta
from uuid import UUID
import pytest
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect
from app.models import schema as m
from app.services import scoring
from app.core.security import now
from app.database.seed import seed_id
from test_phase2_auth import env,login,tenant,P
from test_phase3_transactions import setup,sim,external

ORIGIN={"origin":"http://localhost:3000"}

def generate(c,h,opts,monkeypatch,score,**extra):
    monkeypatch.setattr(scoring,"contract",lambda url:{x["category"] for x in opts["merchants"]})
    if score is None:
        def unavailable(_):raise scoring.ScoringUnavailable("external_scoring_unavailable")
        monkeypatch.setattr(scoring,"external_score",unavailable)
    else:monkeypatch.setattr(scoring,"external_score",lambda payload:(score,{"explanation":"Fictional test response"}))
    r=c.post(P+"/transactions/simulate",headers=h,json=sim(opts,external=external(),**extra))
    assert r.status_code==201,r.text
    return r.json()["transactions"]

def ticket(c,h):
    r=c.post(P+"/live/authorize",headers=h)
    assert r.status_code==200,r.text
    return r.json()["ticket"]

def test_dashboard_metric_filters_and_drilldown(env,monkeypatch):
    c,pw,_,_=env;h,opts=setup(c,pw)
    high=generate(c,h,opts,monkeypatch,87,amount="100",currency="INR")[0]
    low=generate(c,h,opts,monkeypatch,2,amount="12",currency="USD",merchant_id=opts["merchants"][1]["id"])[0]
    missing=generate(c,h,opts,monkeypatch,None,amount="50",currency="INR")[0]
    r=c.get(P+"/dashboard",headers=h);assert r.status_code==200,r.text
    d=r.json();m=d["metrics"]
    assert m["total_transactions"]==3 and m["flagged_count"]==1 and m["unavailable_count"]==1 and m["open_cases"]==2
    assert m["confirmed_fraud"]==0 and m["average_review_seconds"] is None
    amounts={a["currency"]:a for a in m["amounts"]}
    assert amounts["INR"]["value"]=="150.00" and float(amounts["INR"]["flagged_value"])==100
    assert amounts["USD"]["value"]=="12.00" and float(amounts["USD"]["flagged_value"])==0
    assert sum(x["count"] for x in d["risks"])==3 and sum(x["total"] for x in d["trend"])==3
    filter={"risk":"critical","merchant_id":opts["merchants"][0]["id"],"start":(now()-timedelta(days=1)).isoformat(),"end":(now()+timedelta(days=1)).isoformat()}
    assert c.get(P+"/dashboard",headers=h,params=filter).json()["metrics"]["total_transactions"]==1
    assert [row["id"] for row in c.get(P+"/transactions",headers=h,params={**filter,"flagged":True}).json()]==[high["id"]]
    assert [row["id"] for row in c.get(P+"/transactions?currency=USD",headers=h).json()]==[low["id"]]
    assert c.get(P+"/dashboard?start=2026-01-01T00:00:00",headers=h).status_code==422
    assert c.get(P+"/dashboard",headers=h,params={"start":(now()+timedelta(days=1)).isoformat()}).json()["metrics"]["total_transactions"]==0
    case=next(x for x in c.get(P+"/cases",headers=h).json() if x["transaction_id"]==high["id"])
    base=P+"/cases/"+case["id"]+"/status"
    assert c.patch(base,headers=h,json={"status":"investigating"}).status_code==200
    assert c.patch(base,headers=h,json={"status":"closed","disposition":"confirmed_fraud","reason":"Human reviewed fictional evidence"}).status_code==200
    actual=c.get(P+"/dashboard",headers=h).json()["metrics"]
    assert actual["confirmed_fraud"]==1 and actual["flagged_count"]==1 and actual["reviewed_case_count"]==1 and actual["average_review_seconds"]>=0
    assert [row["id"] for row in c.get(P+"/transactions?disposition=confirmed_fraud",headers=h).json()]==[high["id"]]
    assert [row["id"] for row in c.get(P+"/transactions?case_state=active",headers=h).json()]==[missing["id"]]
    risk=c.get(P+"/risk-intelligence",headers=h).json()
    assert {"risk":"critical","label":"confirmed_fraud","count":1} in risk["comparison"]
    assert any(s["risk"]=="critical" and s["average"]==87 for s in risk["scores"])
    assert len(c.get(P+"/transactions?disposition=unreviewed",headers=h).json())==2

def test_entity_patterns_and_isolation(env,monkeypatch):
    c,pw,_,_=env;h,opts=setup(c,pw)
    created=generate(c,h,opts,monkeypatch,87,scenario="unusual",count=2)
    for kind,field in [("merchant","merchant_id"),("device","device_id")]:
        r=c.get(P+"/entity-insights",headers=h,params={"kind":kind});assert r.status_code==200,r.text
        row=r.json()["rows"][0]
        assert row["total"]==row["flagged"]==row["unusual"]==2
        got=c.get(P+"/transactions",headers=h,params={field:row["id"],"unusual":True}).json()
        assert {x["id"] for x in got}=={x["id"] for x in created}
    b,bopts=setup(c,pw,"bank-b")
    generate(c,b,bopts,monkeypatch,2)
    assert c.get(P+"/dashboard",headers=b).json()["metrics"]["total_transactions"]==1
    assert c.get(P+"/dashboard",headers=b,params={"merchant_id":opts["merchants"][0]["id"]}).json()["metrics"]["total_transactions"]==0
    assert sum(x["total"] for x in c.get(P+"/entity-insights",headers=b).json()["rows"])==1
    assert c.get(P+"/dashboard",headers=tenant(h,"bank-b")).status_code==404
    for account in ("bank-a-customer@example.invalid","platform-admin@example.invalid"):
        auth=tenant(login(c,account,pw))
        for path in ("/dashboard","/risk-intelligence","/entity-insights"):
            assert c.get(P+path,headers=auth).status_code==403
        assert c.post(P+"/live/authorize",headers=auth).status_code==403

def test_websocket_resume_order_and_tenant_scope(env,monkeypatch):
    c,pw,_,conn=env;h,opts=setup(c,pw);b,bopts=setup(c,pw,"bank-b")
    first=generate(c,h,opts,monkeypatch,2)[0]
    foreign=generate(c,b,bopts,monkeypatch,87)[0]
    ta=ticket(c,h);tb=ticket(c,b)
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":ta,"after":None,"organisation_id":str(seed_id("bank-b"))})
        frame=ws.receive_json()
        assert [x["id"] for x in frame["events"]]==[first["id"]]
        assert frame["cursor"]=="1"
    later=generate(c,h,opts,monkeypatch,87,count=3)
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        db.execute(update(m.Transaction).where(m.Transaction.organisation_id==seed_id("bank-a"),
            m.Transaction.id==UUID(later[0]["id"])).values(event_time=now()-timedelta(days=5)))
        db.commit()
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":ta,"after":frame["cursor"]})
        catchup=ws.receive_json()
        assert [x["id"] for x in catchup["events"]]==[x["id"] for x in later]
        assert [x["sequence"] for x in catchup["events"]]==["2","3","4"]
        assert catchup["cursor"]=="4"
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":ta,"after":catchup["cursor"]})
        assert ws.receive_json()["events"]==[]
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":tb,"after":None})
        only=ws.receive_json()
        assert [x["id"] for x in only["events"]]==[foreign["id"]] and only["cursor"]=="1"

def test_websocket_reject_origin_wrong_token_and_revocation(env):
    c,pw,_,conn=env;h,_=setup(c,pw)
    with pytest.raises(WebSocketDisconnect) as e:
        with c.websocket_connect(P+"/live/ws",headers={"origin":"https://example.invalid"}):pass
    assert e.value.code==4403
    ta=ticket(c,h)
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":h["Authorization"].split()[1],"after":None})
        with pytest.raises(WebSocketDisconnect) as e:ws.receive_json()
        assert e.value.code==4401
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":ta,"after":"900"})
        with pytest.raises(WebSocketDisconnect) as e:ws.receive_json()
        assert e.value.code==4400
    with Session(bind=conn,join_transaction_mode="create_savepoint") as db:
        user_id=db.scalar(select(m.User.id).where(m.User.email=="bank-a-organisation_admin@example.invalid"))
        db.execute(update(m.AuthSession).where(m.AuthSession.user_id==user_id).values(revoked_at=now()))
        db.commit()
    with c.websocket_connect(P+"/live/ws",headers=ORIGIN) as ws:
        ws.send_json({"ticket":ta,"after":None})
        with pytest.raises(WebSocketDisconnect) as e:ws.receive_json()
        assert e.value.code==4401
