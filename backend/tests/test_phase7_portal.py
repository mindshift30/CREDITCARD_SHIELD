from app.database.seed import seed_id
from app.services import scoring
from test_phase2_auth import env, login, tenant, P
from test_phase3_transactions import setup, sim, external
from test_phase4_investigations import analyst


def customer(c, pw, bank="bank-a"):
    return tenant(login(c, bank+"-customer@example.invalid", pw), bank)


def test_cards_and_history(env):
    c, pw, _, _ = env
    admin, opts = setup(c, pw)
    me = customer(c, pw)
    card = c.post(P+"/customer/cards", headers=me).json()
    assert "token" not in card and len(card["last_four"]) == 4
    path = P+"/customer/cards/"
    other = str(seed_id("bank-a:card:2"))
    assert any(x["id"] == other for x in opts["cards"])
    for key, headers in [(other, me), (card["id"], customer(c, pw, "bank-b"))]:
        assert c.patch(path+key, headers=headers, json={"frozen": True}).status_code == 404
    for frozen in [True, False]:
        assert c.patch(path+card["id"], headers=me, json={"frozen": frozen}).status_code == 200
        assert c.post(P+"/transactions/simulate", headers=admin, json=sim(opts, card_id=card["id"])).status_code == (404 if frozen else 201)
    assert len(c.get(P+"/audit-logs?search=card.", headers=admin).json()) == 3
    assert c.get(P+"/customer/home", headers=admin).status_code == 403
    assert c.get(P+"/customers", headers=me).status_code == 403
    staff = analyst(c, pw)
    people = c.get(P+"/customers", headers=staff).json()
    path = P+"/customers/"+people[0]["id"]
    assert c.get(path, headers=staff).status_code == 200
    assert c.get(path, headers=analyst(c, pw, "bank-b")).status_code == 404


def test_dispute_status_and_privacy(env):
    c, pw, _, _ = env
    admin, opts = setup(c, pw)
    me = customer(c, pw)
    path = P+"/customer/disputes"
    for i in [2, 1]:
        row = sim(opts, card_id=str(seed_id(f"bank-a:card:{i}")))
        key = c.post(P+"/transactions/simulate", headers=admin, json=row).json()["transactions"][0]["id"]
        body = {"transaction_id":key, "reason":"Unknown fictional payment"}
        assert c.post(path, headers=me, json=body).status_code == (404 if i == 2 else 201)
    assert c.post(path, headers=me, json=body).status_code == 409
    assert c.post(path, headers=customer(c,pw,"bank-b"), json=body).status_code == 404
    case = next(x for x in c.get(P+"/cases",headers=admin).json() if x["transaction_id"] == key)
    assert c.patch(P+"/cases/"+case["id"]+"/status", headers=admin, json={"status":"investigating"}).status_code == 200
    items = c.get(path,headers=me).json()
    assert len(items)==1 and items[0]["status"]=="investigating"
    assert set(items[0]) == {"transaction_id","reason","created_at","amount","currency","status"}
    home = c.get(P+"/customer/home",headers=me).json()
    assert len(home["alerts"])==1 and len(home["cards"])==1
    for suffix in ["", "/export"]:
        assert c.get(P+"/transactions"+suffix+"?disposition=legitimate",headers=me).status_code==403


def test_reports_and_preferences(env, monkeypatch):
    c, pw, _, _ = env
    admin, opts = setup(c, pw)
    staff, other, me = analyst(c,pw), analyst(c,pw,"bank-b"), customer(c,pw)
    settings = P+"/settings"
    assert c.get(settings, headers=staff).status_code == 403
    prefs = {"thresholds":{"low":20,"medium":40,"high":70},"customer_alerts":False}
    assert c.put(settings, headers=admin, json=prefs).status_code==200
    monkeypatch.setattr(scoring,"contract",lambda url:{x["category"] for x in opts["merchants"]})
    monkeypatch.setattr(scoring,"external_score",lambda payload:(73,{"explanation":"Test"}))
    tx = c.post(P+"/transactions/simulate", headers=admin, json=sim(opts,external=external())).json()["transactions"][0]
    assert tx["risk_bucket"] == "critical"
    assert c.get(P+"/customer/home",headers=me).json()["alerts"] is None
    path = P+"/reports"
    for fmt, kind in [("csv","transactions"),("pdf","cases")]:
        body = {"format":fmt,"kind":kind,"start":"2020-01-01","end":"2050-01-01"}
        key = c.post(path,headers=staff,json=body).json()["id"]
        url = path+"/"+key
        result = c.get(url,headers=staff)
        assert result.status_code==200 and "no-store" in result.headers["cache-control"]
        assert tx["id"] in result.text if fmt=="csv" else result.content.startswith(b"%PDF")
        for headers, status in [(admin,404),(other,404),(me,403),({},401)]:
            assert c.get(url,headers=headers).status_code==status
    assert len(c.get(path,headers=staff).json())==2
    assert c.put(settings,headers=admin,json={**prefs,"analyst_reports":False}).status_code==200
    assert c.get(url,headers=staff).status_code==403


def test_settings_browser_preflight(env):
    client, *_ = env
    response = client.options(P+"/settings", headers={
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "authorization,content-type,x-organisation-id",
    })
    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]


def test_two_customers_one_bank(env):
    import csv
    import io
    from sqlalchemy.orm import Session
    from app.models import schema as m
    from test_phase3_transactions import event
    c, pw, _, conn = env
    admin, opts = setup(c, pw)
    first = customer(c, pw)
    org = seed_id("bank-a")
    with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
        from sqlalchemy import select
        user = db.scalar(select(m.User).where(m.User.email=="bank-b-customer@example.invalid"))
        db.add(m.Membership(organisation_id=org, user_id=user.id, role="customer", status="active"))
        db.flush()
        from sqlalchemy import update
        db.execute(update(m.Customer).where(m.Customer.organisation_id==org,
            m.Customer.id==seed_id("bank-a:extra-customer")).values(user_id=user.id))
        db.commit()
    second = tenant(login(c, "bank-b-customer@example.invalid", pw))
    card = str(seed_id("bank-a:card:2"))
    tx = c.post(P+"/transactions/simulate", headers=admin, json=sim(opts,card_id=card)).json()["transactions"][0]["id"]
    path = P+"/transactions/"+tx
    allowed = {"id","event_key","event_time","amount","currency","merchant","card_last_four",
               "location","channel","suggested_action","simulated"}
    assert set(c.get(path,headers=second).json()) == allowed
    assert set(c.get(P+"/transactions",headers=second).json()[0]) == allowed
    assert c.get(path,headers=first).status_code == 404
    assert tx not in c.get(P+"/transactions/export",headers=first).text
    assert c.post(P+"/customer/disputes",headers=second,json={"transaction_id":tx,"reason":"Test"}).status_code==201
    assert c.get(P+"/customer/disputes",headers=first).json()==[]
    home = c.get(P+"/customer/home",headers=first).json()
    assert not home["alerts"] and not home["spending"] and card not in str(home)
    other = c.get(P+"/customer/home",headers=second).json()
    assert set(other["alerts"][0])=={"transaction_id","severity","created_at"}
    assert set(other["cards"][0])=={"id","last_four","status"}
    for frozen in (True, False):
        url=P+"/customer/cards/"+card
        assert c.patch(url,headers=first,json={"frozen":frozen}).status_code==404
        assert c.patch(url,headers=second,json={"frozen":frozen}).status_code==200
        data=event(opts,card_id=card)
        buf=io.StringIO()
        writer=csv.DictWriter(buf,fieldnames=list(data))
        writer.writeheader()
        writer.writerow(data)
        response=c.post(P+"/transactions/import",headers=admin,files={"file":("test.csv",buf.getvalue(),"text/csv")})
        assert response.json()["created"] == int(not frozen)
    logs=c.get(P+"/audit-logs?search="+card,headers=admin).json()
    assert {r["action"] for r in logs}=={"card.frozen","card.active"}


def test_administration_and_revoked_reports(env):
    c,pw,_,_=env
    admin,_=setup(c,pw)
    other,_=setup(c,pw,"bank-b")
    staff=analyst(c,pw)
    me=customer(c,pw)
    platform=tenant(login(c,"platform-admin@example.invalid",pw))
    for headers in (staff,me,platform):
        for path in ("/settings","/audit-logs"):
            assert c.get(P+path,headers=headers).status_code==403
        assert c.put(P+"/settings",headers=headers,json={}).status_code==403
    for path in ("/customers","/customer/home","/transactions","/reports","/customer/disputes"):
        assert c.get(P+path,headers=platform).status_code==403
    for limits in ((30,30,90),(-1,20,50),(20,40,100),(60,40,70)):
        assert c.put(P+"/settings",headers=admin,json={"thresholds":dict(zip(["low","medium","high"],limits))}).status_code==422
    c.put(P+"/settings",headers=admin,json={"customer_alerts":False})
    assert c.get(P+"/settings",headers=other).json()["customer_alerts"]
    assert not c.get(P+"/audit-logs?search=settings.changed",headers=other).json()
    logs=c.get(P+"/audit-logs?search=settings.changed",headers=admin).json()
    assert set(logs[0])=={"id","actor","action","target","timestamp"} and logs[0]["target"]==str(seed_id("bank-a"))
    body={"start":"2020-01-01","end":"2050-01-01","kind":"cases","format":"pdf"}
    assert c.post(P+"/reports",headers=me,json=body).status_code==403
    key=c.post(P+"/reports",headers=staff,json=body).json()["id"]
    assert c.patch(P+"/members/"+str(seed_id("bank-a:membership:fraud_analyst")),headers=admin,json={"revoke":True}).status_code==200
    assert c.get(P+"/reports/"+key,headers=staff).status_code==404


def test_csv_formula_protection():
    from app.services.exports import spreadsheet_cell
    for cell in ("=1+1"," +1","\t-2","\r@SUM(A1)"):
        assert spreadsheet_cell(cell)=="'"+cell
    assert spreadsheet_cell("sim-1")=="sim-1"
