"""Opt-in production build checks on isolated fictional records in local Edge."""
from pathlib import Path
from threading import Thread
from time import sleep
from browser_phase8 import env, Static, app, setup, sim, P, seed_id, ThreadingHTTPServer, uvicorn, sync_playwright


def test_navigation_and_recovery(env, monkeypatch):
    client,pw,_,_=env
    admin,opts=setup(client,pw)
    tx=client.post(P+"/transactions/simulate",headers=admin,json=sim(opts,card_id=str(seed_id("bank-a:card:1")))).json()["transactions"][0]["id"]
    static=ThreadingHTTPServer(("127.0.0.1",3000),Static)
    Thread(target=static.serve_forever,daemon=True).start()

    def start():
        api=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8000,log_level="error"))
        thread=Thread(target=api.run,daemon=True)
        thread.start()
        for _ in range(200):
            if api.started:return api,thread
            sleep(.1)
        raise RuntimeError("API startup failed")

    api,thread=start()
    errors=[]
    widths=[]
    try:
        with sync_playwright() as tool:
            browser=tool.chromium.launch(channel="msedge",headless=True)
            for role in ("platform-admin","bank-a-organisation_admin","bank-a-fraud_analyst","bank-a-customer","bank-b-organisation_admin"):
                page=browser.new_page(viewport={"width":1366,"height":860})
                page.set_default_timeout(25000)
                page.on("pageerror",lambda e:errors.append(e.name))
                page.on("response",lambda r:errors.append((r.status,r.request.method)) if r.status>=400 and not r.url.endswith("/auth/refresh") else None)
                page.on("console",lambda msg:print("console",msg.type,msg.text[:32]) if msg.type=="error" else None)
                page.goto("http://localhost:3000/login")
                page.locator('input[type=email]').fill(role+"@example.invalid")
                page.locator('input[type=password]').fill(pw)
                page.locator("form button").click()
                page.wait_for_url("**/app")
                nav=page.locator("aside nav a")
                nav.first.wait_for()
                page.reload()
                nav.first.wait_for()
                page.keyboard.press("Tab")
                assert page.locator(".skip-main").evaluate("el=>document.activeElement===el")
                page.keyboard.press("Enter")
                assert page.locator("main").evaluate("el=>document.activeElement===el")
                links=nav.evaluate_all("els=>els.map(el=>el.getAttribute('href'))")
                print(role,links,flush=True)
                for link in links:
                    page.locator('aside a[href="'+link+'"]').click()
                    page.wait_for_load_state("networkidle")
                    page.locator("main h1").first.wait_for()
                    if role.startswith("bank-b"):assert tx not in page.locator("main").inner_text()
                    if role.startswith("bank-a") and link in ("/app","/app/dashboard","/app/transactions") and role!="bank-a-fraud_analyst":
                        path=Path("../docs/screenshots")/(role+"-"+link.split("/")[-1]+".png")
                        path.parent.mkdir(parents=True,exist_ok=True)
                        page.screenshot(path=str(path))
                    if role=="bank-a-organisation_admin" and link=="/app/simulator":
                        amount=page.get_by_label("Amount",exact=True)
                        amount.fill("-1")
                        generate=page.get_by_role("button",name="Generate simulated transactions")
                        generate.click()
                        assert not amount.evaluate("el=>el.validity.valid")
                        amount.fill("125")
                        assert not page.get_by_role("checkbox",name="Use external API",exact=False).is_checked()
                        generate.click()
                        page.get_by_text("1 simulated events saved").wait_for()
                    if role=="bank-a-organisation_admin" and link=="/app/import":
                        with page.expect_download() as template:
                            page.get_by_role("button",name="Download fictional CSV template").click()
                        page.locator('input[type=file]').set_input_files(
                            {"name":"fictional.csv","mimeType":"text/csv","buffer":template.value.path().read_bytes()})
                        preview=page.get_by_role("button",name="Preview and validate")
                        preview.click()
                        page.get_by_role("button",name="Import valid rows").click()
                        page.get_by_text("Import complete",exact=True).wait_for()
                        preview.click()
                        page.get_by_text("Duplicate rows:",exact=False).first.wait_for()
                    page.set_viewport_size({"width":390,"height":844})
                    page.wait_for_timeout(220)
                    width=page.evaluate("document.documentElement.scrollWidth")
                    if width>391:
                        widths.append((role,link,width,page.evaluate("Array.from(document.querySelectorAll('main *')).filter(el=>el.getBoundingClientRect().right>391).slice(0,6).map(el=>el.tagName+'.'+el.className)")))
                    page.set_viewport_size({"width":1366,"height":860})
                if role=="bank-a-customer":
                    from app.database.session import get_db
                    from app.models.schema import AuthSession
                    from app.core.security import now
                    from sqlalchemy import update
                    from datetime import timedelta
                    # This fixture is a disposable, isolated schema. Expire its customer session.
                    for db in app.dependency_overrides[get_db]():
                        db.execute(update(AuthSession).where(AuthSession.user_id==seed_id("bank-a:customer")).values(
                            expires_at=now()-timedelta(seconds=5)))
                        db.commit()
                    page.reload()
                    page.wait_for_url("**/login")
                if role.startswith("bank-b"):
                    api.should_exit=True
                    thread.join(20)
                    assert not thread.is_alive()
                    page.reload()
                    page.wait_for_load_state("networkidle")
                    page.get_by_text("CardShield is offline").wait_for()
                    api,thread=start()
                    page.get_by_role("button",name="Retry connection").click()
                    nav.first.wait_for()
                    page.get_by_role("button",name="Sign out").click()
                    page.wait_for_url("**/login")
                    page.goto("http://localhost:3000/app")
                    page.wait_for_url("**/login")
                page.close()
            from app.services import demo_mail
            mail=[]
            monkeypatch.setattr(demo_mail,"deliver",lambda email,kind,token:mail.append(token))
            page=browser.new_page()
            page.set_default_timeout(20000)
            page.on("pageerror",lambda e:errors.append(e.name))
            page.goto("http://localhost:3000/login")
            page.get_by_role("link",name="Create account",exact=True).click()
            email="new-browser@example.invalid"
            for name,value in dict(name="Fictional operator",organisation_name="Browser bank",
                                   email=email,password=pw).items():
                page.locator('input[name="'+name+'"]').fill(value)
            page.locator("form button").focus()
            page.keyboard.press("Enter")
            page.wait_for_url("**/app")
            page.get_by_role("button",name="Sign out").click()
            page.wait_for_url("**/login")
            page.get_by_role("link",name="Forgot password?").click()
            page.locator("input[name=email]").fill(email)
            page.locator("form button").click()
            page.get_by_text("If eligible",exact=False).wait_for()
            assert len(mail)==1
            print("keyboard registration and reset request passed")
            browser.close()
        print("errors",errors,"overflow",widths)
        assert not errors and not widths
    finally:
        api.should_exit=True
        thread.join(20)
        static.shutdown()
        static.server_close()
