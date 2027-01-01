"""Opt-in local smoke test. Requires a frontend build, Playwright, Edge and free ports 3000/8000.
Run from backend with python -m pytest tests/browser_phase8.py. A disposable schema isolates concurrent browser requests.
"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import pytest
import uvicorn
sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
from test_phase2_auth import P, app, seed_id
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

@pytest.fixture
def env():
    from secrets import token_urlsafe
    from uuid import uuid4
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient
    from sqlalchemy import select, text
    from sqlalchemy.schema import CreateSchema, DropSchema
    from sqlalchemy.orm import Session
    from app.database.seed import seed
    from app.database.session import get_engine, get_db
    from app.models.schema import User
    from app.core.security import hash_password
    name="browser8_"+uuid4().hex
    engine=get_engine()
    pw=token_urlsafe(24)
    with engine.begin() as conn:
        conn.execute(CreateSchema(name))
        conn.execute(text(f'SET LOCAL search_path TO "{name}"'))
        cfg=Config(str(Path("alembic.ini").resolve()))
        cfg.attributes["connection"]=conn
        command.upgrade(cfg,"head")
    def isolated():
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{name}"'))
            conn.commit()
            try:
                with Session(conn) as db:
                    yield db
            finally:
                conn.rollback()
                conn.execute(text("RESET search_path"))
                conn.commit()
    try:
        for db in isolated():
            seed(db)
            for user in db.scalars(select(User)):
                user.password_hash=hash_password(pw)
                user.status="active"
            db.commit()
        app.dependency_overrides[get_db]=isolated
        with TestClient(app) as client:
            yield client,pw,None,None
    finally:
        app.dependency_overrides.pop(get_db,None)
        with engine.begin() as conn:
            conn.execute(DropSchema(name,cascade=True))


def test_saas_browser(env):
    assert Path("../frontend/build/index.html").is_file(), "Run the frontend production build first"
    client,pw,_,_=env
    admin,opts=setup(client,pw)
    data=sim(opts,card_id=str(seed_id("bank-a:card:1")))
    client.post(P+"/transactions/simulate",headers=admin,json=data).json()["transactions"][0]["id"]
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
            link("Usage & plan")
            visible("No simulated plan changes")
            link("Developer portal")
            page.get_by_label("Key name").fill("Browser importer")
            click("Create API key")
            visible("Save this secret")
            key=page.locator(".one-time code").inner_text()
            import json
            body=json.loads(page.locator("pre").inner_text())
            click("Dismiss secret")
            click("Enable retry")
            visible("Save this secret")
            click("Dismiss secret")
            url="http://localhost:8000/api/v1/transactions/ingest"
            def ingest():
                return page.request.post(url,headers={"X-API-Key":key},data=body)
            assert ingest().status==200
            assert ingest().json()["duplicate"]
            click("Run due deliveries")
            visible("3 attempts processed")
            page.locator("details summary").first.click()
            visible("Sandbox HTTP 503")
            import time
            time.sleep(5.2)
            click("Run due deliveries")
            visible("delivered")
            click("Revoke")
            visible("Revoked")
            assert ingest().status==403
            print("key, ingestion, retry and revoke ok")
            link("Usage & plan")
            visible("1 accepted API")
            click("Switch to Professional")
            visible("simulated, no charge")
            link("Developer portal")
            visible("Sandbox webhooks require")
            page.close()
            print("usage and plan change ok")
            login("fraud_analyst")
            page.goto("http://localhost:3000/app/developer")
            visible("Access denied")
            page.close()
            login("platform-admin",None)
            visible("Database connected")
            visible("Bank B")
            page.locator("summary").first.click()
            page.locator("input[name=members]").first.fill("90")
            click("Save limits")
            page.locator("summary").first.wait_for()
            page.reload()
            visible("Database connected")
            assert page.locator("input[name=members]").first.input_value()=="90"
            print("platform health and custom quota ok")
            browser.close()
    finally:
        api.should_exit=True
        static.shutdown()
        static.server_close()
        for t in threads:t.join(5)
