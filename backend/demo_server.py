"""Loopback-only production-build preview and API. The stop file belongs to this checkout."""
import asyncio
import os
from pathlib import Path
import threading
import uvicorn
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer

root=Path(__file__).resolve().parent.parent
build=root/"frontend"/"build"
runtime=root/".cardshield-runtime"


class Frontend(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(build),**kwargs)

    def do_GET(self):
        path=self.path.split("?")[0]
        if not Path(path).suffix and not path.startswith("/static/"):
            self.path="/index.html"
        super().do_GET()

    def list_directory(self,path):
        self.send_error(404)

    def log_message(self,*args):
        pass


async def run():
    if not (build/"index.html").is_file():
        raise SystemExit("Run npm run build in frontend first.")
    from app.database.session import check_database
    from app.core.security import signing_key
    signing_key()
    if not check_database():
        raise SystemExit("Database unavailable. Check backend/.env and PostgreSQL.")
    server=uvicorn.Server(uvicorn.Config("app.main:app",host="127.0.0.1",port=8000,
        log_level="warning",access_log=False,timeout_graceful_shutdown=6))
    with ThreadingHTTPServer(("127.0.0.1",3000),Frontend) as ui:
        thread=threading.Thread(target=ui.serve_forever,daemon=True)
        thread.start()
        task=asyncio.create_task(server.serve())
        try:
            while not task.done():
                if (runtime/"stop").exists():
                    server.should_exit=True
                    break
                if server.started and not (runtime/"ready").exists():
                    (runtime/"ready").write_text(str(os.getpid()))
                await asyncio.sleep(.25)
            await task
        finally:
            ui.shutdown()
            (runtime/"ready").unlink(missing_ok=True)
            (runtime/"stop").unlink(missing_ok=True)


if __name__=="__main__":
    runtime.mkdir(exist_ok=True)
    asyncio.run(run())
