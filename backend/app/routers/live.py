"""Authenticated tenant-local durable WebSocket stream. No credentials in URLs."""
import asyncio
from datetime import timedelta,timezone
from uuid import UUID
import jwt
from fastapi import APIRouter,Depends,HTTPException,WebSocket,WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select,and_
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.core.config import get_settings
from app.core.permissions import Tenant,require_roles
from app.core.security import signing_key,now
from app.database.session import get_db
from app.models import schema as m
from app.services.transactions import summary

router=APIRouter(tags=["live monitor"])
operator=require_roles("organisation_admin","fraud_analyst")
ROLES=("organisation_admin","fraud_analyst")
AUD="cardshield-live"

@router.post("/live/authorize")
def authorize(scope:Tenant=Depends(operator)):
    t=now()
    token=jwt.encode({"sub":str(scope.identity.user.id),"sid":str(scope.identity.session.id),
        "org":str(scope.organisation.id),"iat":t,"exp":min(t+timedelta(minutes=10),scope.identity.session.expires_at),
        "iss":"cardshield","aud":AUD,"kind":"live"},signing_key(),algorithm="HS256")
    return {"ticket":token}

def claims(token):
    try:
        d=jwt.decode(token,signing_key(),algorithms=["HS256"],issuer="cardshield",audience=AUD,
            options={"require":["sub","sid","org","exp","iat","kind"]})
        if d["kind"]!="live":raise ValueError()
        return UUID(d["sub"]),UUID(d["sid"]),UUID(d["org"])
    except (jwt.PyJWTError,ValueError,TypeError,KeyError):
        raise HTTPException(401,"Invalid live authorization") from None

def batch(db,token,after):
    try:
        uid,sid,org=claims(token)
        session=db.scalar(select(m.AuthSession.id).where(m.AuthSession.id==sid,m.AuthSession.user_id==uid,
            m.AuthSession.revoked_at.is_(None),m.AuthSession.expires_at>now()))
        if not session:raise HTTPException(401,"Expired session")
        max_seq=db.scalar(select(m.Organisation.live_sequence).join(m.Membership,m.Membership.organisation_id==m.Organisation.id)
            .join(m.User,m.User.id==m.Membership.user_id).where(m.Organisation.id==org,m.Organisation.status=="active",
            m.Membership.user_id==uid,m.Membership.status=="active",m.Membership.role.in_(ROLES),m.User.status=="active",m.User.is_platform_admin.is_(False)))
        if max_seq is None:raise HTTPException(403,"Workspace unavailable")
        if after is not None and after>max_seq:raise HTTPException(400,"Invalid cursor")
        q=select(m.Transaction,m.Merchant.fictional_ref).join(m.Merchant,and_(m.Merchant.organisation_id==org,m.Merchant.id==m.Transaction.merchant_id)).where(m.Transaction.organisation_id==org)
        if after is None:
            rows=list(reversed(db.execute(q.order_by(m.Transaction.live_sequence.desc()).limit(25)).all()))
        else:
            rows=db.execute(q.where(m.Transaction.live_sequence>after).order_by(m.Transaction.live_sequence).limit(100)).all()
        items=[{**summary(t),"event_time":t.event_time.astimezone(timezone.utc),"merchant":name,"sequence":str(t.live_sequence)} for t,name in rows]
        cursor=int(items[-1]["sequence"]) if items else max_seq
        return jsonable_encoder({"type":"events","events":items,"cursor":str(cursor),"has_more":cursor<max_seq,"simulated":True})
    finally:
        db.rollback()   # release read transaction and connection between polls

@router.websocket("/ws/transactions")
@router.websocket("/live/ws")
async def live(ws:WebSocket,db:Session=Depends(get_db)):
    if ws.headers.get("origin") not in get_settings().cors_origins:
        await ws.close(code=4403);return
    await ws.accept()
    try:
        auth=await asyncio.wait_for(ws.receive_json(),timeout=5)
        if not isinstance(auth,dict) or not isinstance(auth.get("ticket"),str) or len(auth["ticket"])>4096:
            await ws.close(code=4401);return
        token=auth["ticket"];raw=auth.get("after")
        if raw is not None and (not isinstance(raw,str) or not raw.isascii() or not raw.isdigit() or len(raw)>19 or int(raw)>9223372036854775807):
            await ws.close(code=4400);return
        after=None if raw is None else int(raw)
        while True:
            data=await run_in_threadpool(batch,db,token,after)
            await ws.send_json(data)
            after=int(data["cursor"])
            if data["has_more"]:continue
            try:
                message=await asyncio.wait_for(ws.receive(),timeout=1)
                if message["type"]=="websocket.disconnect":return
                await ws.close(code=4400);return
            except asyncio.TimeoutError:pass
    except HTTPException as e:
        await ws.close(code={401:4401,403:4403,400:4400}.get(e.status_code,1011))
    except (WebSocketDisconnect,RuntimeError):return
    except (ValueError,TypeError,asyncio.TimeoutError):
        await ws.close(code=4400)
