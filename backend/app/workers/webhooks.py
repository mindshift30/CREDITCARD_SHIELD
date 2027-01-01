"""Local sandbox only. No DNS lookup, redirect or outbound socket is used."""
import hmac
import logging
import json
import time
from datetime import timedelta
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import now, signing_key
from app.database.session import get_engine
from app.models import schema as m
from app.services.plans import current, ENTERPRISE

ENDPOINTS = ("https://sandbox.example.invalid/events", "https://sandbox.example.invalid/retry")
MAX_ATTEMPTS = 3


def secret(hook):
    label = f"cardshield-webhook-v1:{hook.organisation_id}:{hook.secret_ref}"
    return hmac.digest(signing_key().encode(), label.encode(), "sha256").hex()


def subscriptions(db, org):
    """Snapshot active subscriptions for one atomic tenant event group."""
    hooks = []
    if current(db, db.get(m.Organisation, org)).code == ENTERPRISE:
        hooks = db.scalars(select(m.Webhook).where(m.Webhook.organisation_id == org,
                                                  m.Webhook.state == "active")).all()
    return org, hooks


def publish(db, org, kind, *, targets=None, **fields):
    event_id = uuid4()
    payload = {"event_id": str(event_id), "type": kind, **fields}
    tenant, hooks = subscriptions(db, org) if targets is None else targets
    if tenant != org or any(h.organisation_id != org for h in hooks):
        raise ValueError("Webhook tenant mismatch")
    db.add(m.Outbox(organisation_id=org, event_id=event_id, payload=payload,
                    state="pending" if hooks else "no_subscribers", created_at=now()))
    if hooks:
        db.flush()
        for hook in hooks:
            db.add(m.Delivery(organisation_id=org, event_id=event_id, webhook_id=hook.id, next_attempt=now()))


def send(hook, payload, attempt):
    if hook.endpoint not in ENDPOINTS:
        raise ValueError("Unapproved sandbox")
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    key = secret(hook).encode()
    timestamp = str(int(now().timestamp()))
    signature = hmac.digest(key, timestamp.encode()+b"."+body, "sha256").hex()

    def receiver(request):
        stamp = request.headers["X-CardShield-Timestamp"]
        expected = hmac.digest(key, stamp.encode()+b"."+request.content, "sha256").hex()
        if not hmac.compare_digest(request.headers["X-CardShield-Signature"], expected):
            return httpx.Response(401)
        if str(request.url) == ENDPOINTS[1] and attempt == 1:
            return httpx.Response(503)
        return httpx.Response(204)

    with httpx.Client(transport=httpx.MockTransport(receiver), timeout=3, trust_env=False,
                      follow_redirects=False) as client:
        return client.post(hook.endpoint, content=body, headers={
            "Content-Type":"application/json", "X-CardShield-Timestamp":timestamp,
            "X-CardShield-Signature":signature, "X-CardShield-Event-ID":payload["event_id"]}).status_code


def process(db, org_id, limit=50):
    org = db.scalar(select(m.Organisation).where(m.Organisation.id == org_id,
        m.Organisation.status == "active").with_for_update(skip_locked=True).execution_options(populate_existing=True))
    if not org or current(db, org).code != ENTERPRISE:
        return 0
    D, H, O = m.Delivery, m.Webhook, m.Outbox
    rows = db.execute(select(D,H,O).join(H,H.id == D.webhook_id).join(O,O.event_id == D.event_id)
        .where(D.organisation_id == org_id, H.organisation_id == org_id, O.organisation_id == org_id,
               O.state == "pending", ~D.history.contains({"done":True}), D.next_attempt <= now(), D.attempts < MAX_ATTEMPTS)
        .order_by(D.next_attempt, D.id).limit(limit).with_for_update(of=D,skip_locked=True)).all()
    for delivery, hook, event in rows:
        if delivery.history.get("done"):
            continue
        delivery.attempts += 1
        code = None
        try:
            if hook.state != "active":
                raise ValueError()
            code = send(hook, event.payload, delivery.attempts)
            delivery.error = None if 200 <= code < 300 else f"Sandbox HTTP {code}"
        except httpx.TransportError:
            delivery.error = "Sandbox transport error"
        except ValueError:
            delivery.error = "Disabled or unapproved endpoint"
        retry = (delivery.error is not None and delivery.attempts < MAX_ATTEMPTS
                 and (code in (408,429) or (code and code >= 500) or delivery.error == "Sandbox transport error"))
        entry = dict(at=now().isoformat(), status=code, error=delivery.error)
        delivery.history = {"done":not retry, "attempts":[*delivery.history.get("attempts",[]),entry]}
        if retry:
            delivery.next_attempt = now()+timedelta(seconds=5*2**(delivery.attempts-1))
    db.flush()
    for event_id in {event.event_id for _,_,event in rows}:
        targets = db.scalars(select(D).where(D.organisation_id==org_id,D.event_id==event_id)).all()
        if all(d.history.get("done") for d in targets):
            event = db.scalar(select(O).where(O.organisation_id==org_id,O.event_id==event_id))
            event.state = "failed" if any(d.error for d in targets) else "delivered"
    return len(rows)


def run():
    engine = get_engine()
    while True:
        try:
            with Session(engine) as db:
                ids = db.scalars(select(m.Organisation.id).where(m.Organisation.status=="active")).all()
            for org_id in ids:
                with Session(engine) as db, db.begin():
                    process(db, org_id)
        except SQLAlchemyError:
            logging.warning("Sandbox database unavailable. Retrying after rollback.")
        time.sleep(2)


if __name__ == "__main__":
    run()
