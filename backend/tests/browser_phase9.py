"""Phase 9 opt-in signed-in smoke on an isolated PostgreSQL schema."""
from browser_phase8 import env,Static,ThreadingHTTPServer,Thread,app,uvicorn,sync_playwright,setup,sim,P,seed_id,Path


def test_agents_browser(env):
    assert Path("../frontend/build/index.html").is_file(), "Run the frontend production build first"
    client,pw,_,_=env
    admin,opts=setup(client,pw)
    data=sim(opts,card_id=str(seed_id("bank-a:card:1")))
    client.post(P+"/transactions/simulate",headers=admin,json=data).json()["transactions"][0]["id"]
    # The client fixture has no polling worker. Queue durably before Uvicorn starts.
    queued=client.post(P+"/ai/reports",headers=admin).json()["id"]
    path=P+"/ai/jobs/"+queued
    assert client.get(path,headers=admin).json()["state"]=="queued"
    static=ThreadingHTTPServer(("127.0.0.1",3000),Static)
    api=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8000,log_level="error"))
    threads=[Thread(target=fn,daemon=True) for fn in (static.serve_forever,api.run)]
    app.state.isolated_worker=True
    for t in threads:t.start()
    try:
        with sync_playwright() as pwright:
            browser=pwright.chromium.launch(channel="msedge",headless=True)
            page=None
            def login(role,bank="bank-a"):
                nonlocal page
                page=browser.new_page()
                page.set_default_timeout(12000)
                page.on("pageerror",lambda e:print("page error",e.name))
                page.on("response",lambda r:print("HTTP",r.status,r.request.method) if r.status>=400 else None)
                page.goto("http://localhost:3000/login")
                page.locator('input[type=email]').fill(((bank+"-") if bank else "")+role+"@example.invalid")
                page.locator('input[type=password]').fill(pw)
                page.locator("form button").click()
                page.wait_for_url("**/app")
                print("signed in",role,bank)
            def link(name):page.get_by_role("link",name=name,exact=True).click()
            def click(name):page.get_by_role("button",name=name,exact=True).first.click()
            def visible(s):page.get_by_text(s,exact=False).first.wait_for()
            login("organisation_admin")
            page.on("dialog",lambda d:d.accept())
            link("Network & drift")
            visible("Insufficient history")
            assert client.get(path,headers=admin).json()["state"]=="ready"
            print("pre-start queue recovered")
            visible("Transaction network")
            visible("Geographic insights")
            click("Approve separate anomaly checks")
            visible("Disable autoencoder")
            click("Disable autoencoder")
            visible("Approve separate anomaly checks")
            link("Knowledge base")
            page.locator("input[type=file]").set_input_files({"name":"Review.txt","mimeType":"text/plain",
                "buffer":b"Duplicate charge case review requires a receipt."})
            click("Upload for review")
            click("Approve reviewed policy")
            visible("approved")
            print("analytics and approved policy ok")
            page.close()
            login("fraud_analyst")
            link("AI assistant")
            page.get_by_label("Ask about a policy").fill("How should I review a duplicate charge?")
            click("Find policy evidence")
            visible("requires a receipt")
            click("Draft workspace report")
            visible("All recorded simulated transactions: 1")
            click("Accept report draft")
            visible("Accepted")
            link("Case queue")
            page.locator("tbody a").first.click()
            click("Draft case summary")
            visible("Review checklist")
            page.get_by_label("Review and edit").fill("Human checked the fictional receipt.")
            click("Accept and save note")
            visible("Human checked the fictional receipt.")
            print("retrieval, async reporting and case note approval ok")
            page.close()
            login("fraud_analyst","bank-b")
            link("AI assistant")
            page.get_by_label("Ask about a policy").fill("duplicate charge")
            click("Find policy evidence")
            visible("No relevant approved policy")
            link("Network & drift")
            visible("No events yet")
            page.close()
            login("customer")
            page.goto("http://localhost:3000/app/assistant")
            visible("Access denied")
            print("other tenant abstention and customer denial ok")
            browser.close()
    finally:
        api.should_exit=True
        static.shutdown()
        static.server_close()
        app.state.isolated_worker=False
        for t in threads:t.join(5)


def test_two_workers_one_claim(env):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.database.session import get_db
    from app.workers.agents import process
    from app.models.schema import AuditLog
    from sqlalchemy import select,func

    client,pw,_,_=env
    admin,_=setup(client,pw)
    org=seed_id("bank-a")
    job=client.post(P+"/ai/reports",headers=admin).json()["id"]
    barrier=Barrier(2)
    provider=app.dependency_overrides[get_db]

    def claim(_):
        for db in provider():
            barrier.wait(timeout=20)
            won=process(db,org)
        return won

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(claim,range(2)))==[False,True]
    for db in provider():
        assert db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organisation_id==org,AuditLog.action=="agent.ready",AuditLog.target==job))==1
