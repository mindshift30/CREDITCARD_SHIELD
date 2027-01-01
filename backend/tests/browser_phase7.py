"""Opt-in local smoke test. Requires a frontend build, Playwright, Edge and free ports 3000/8000.
Run from backend with python -m pytest tests/browser_phase7.py. The env fixture rolls back the test schema.
"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import pytest
import uvicorn
sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
from test_phase2_auth import env, P, app, seed_id
from test_phase3_transactions import setup, sim

class Static(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory="../frontend/build",**kwargs)
    def do_GET(self):
        if self.path.startswith(("/login","/app")):
            self.path="/index.html"
        super().do_GET()
    def log_message(self,*args):
        pass

def test_portal_browser(env):
    assert Path("../frontend/build/index.html").is_file(), "Run the frontend production build first"
    client,pw,_,_=env
    admin,opts=setup(client,pw)
    data=sim(opts,card_id=str(seed_id("bank-a:card:1")))
    tx=client.post(P+"/transactions/simulate",headers=admin,json=data).json()["transactions"][0]["id"]
    static=ThreadingHTTPServer(("127.0.0.1",3000),Static)
    api=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8000,log_level="error"))
    threads=[Thread(target=fn,daemon=True) for fn in (static.serve_forever,api.run)]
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
                page.locator('input[type=email]').fill(bank+"-"+role+"@example.invalid")
                page.locator('input[type=password]').fill(pw)
                page.locator("form button").click()
                page.wait_for_url("**/app")
                print("signed in",role,bank)
            def link(name):page.get_by_role("link",name=name,exact=True).click()
            def click(name):page.get_by_role("button",name=name,exact=True).first.click()
            def visible(s):page.get_by_text(s,exact=False).first.wait_for()
            login("customer")
            visible("Monthly spending")
            link("Cards")
            click("Freeze (simulated)")
            click("Unfreeze (simulated)")
            visible("Freeze (simulated)")
            click("Create fictional card")
            page.get_by_role("button",name="Freeze (simulated)",exact=True).nth(1).wait_for()
            print("cards ok")
            link("My transactions")
            assert page.locator("main").get_by_text("Risk",exact=True).count()==0
            page.locator("tbody a").first.click()
            page.locator("input[name=reason]").fill("Fictional unknown payment")
            click("Submit simulated dispute")
            visible("Simulated update")
            print("dispute ok")
            page.close()
            login("customer","bank-b")
            page.goto("http://localhost:3000/app/transactions/"+tx)
            visible("Transaction unavailable")
            assert not page.locator("input[name=reason]").count()
            print("other tenant blocked")
            page.close()
            login("fraud_analyst")
            link("Customers")
            page.get_by_role("searchbox").fill("demo-customer-1")
            page.locator("main .actions button").first.click()
            visible("Latest 100")
            link("Reports")
            visible("Generate report")
            assert not page.get_by_role("link",name="Settings").count()
            print("analyst search and reports ok")
            page.close()
            login("organisation_admin")
            link("Settings")
            page.locator("input[name=alerts]").uncheck()
            click("Save settings")
            visible("Saved successfully")
            link("Customers")
            page.locator("main .actions button").first.click()
            visible("Latest 100")
            link("Audit history")
            page.get_by_role("searchbox").fill("settings.changed")
            visible("settings.changed")
            print("settings search audit ok")
            link("Reports")
            for fmt in ["csv","pdf"]:
                page.locator("select[name=format]").select_option(fmt)
                page.locator("input[name=start]").fill("2020-01-01")
                page.locator("input[name=end]").fill("2050-01-01")
                click("Generate report")
                with page.expect_download() as info:click("Download "+fmt.upper())
                content=info.value.path().read_bytes()
                assert tx.encode() in content if fmt=="csv" else content.startswith(b"%PDF")
                print(fmt,"download ok")
            browser.close()
    finally:
        api.should_exit=True
        static.shutdown()
        static.server_close()
        for t in threads:t.join(5)
