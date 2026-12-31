"""Local file delivery only. Never returns a token to a public caller or prints mail."""
from pathlib import Path
import json
from uuid import uuid4
from urllib.parse import quote
from app.core.config import get_settings

def deliver(email, kind, token, *, directory=None):
    settings = get_settings()
    if not settings.demo_mail_enabled:
        raise RuntimeError("Local demo mail is disabled")
    root = Path(directory) if directory is not None else Path(__file__).resolve().parents[2] / ".local-demo-mail"
    root.mkdir(mode=0o700, exist_ok=True)
    route = "reset-password" if kind == "password_reset" else "accept-invitation"
    data = {"to":email, "purpose":kind,
            "link":settings.demo_frontend_url.rstrip("/") + "/" + route + "#token=" + quote(token)}
    path = root / (uuid4().hex + ".json")
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f)
    return path
