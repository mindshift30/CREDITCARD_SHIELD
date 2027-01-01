from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import Request, APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_roles, tenant_audit, security_audit, platform
from app.core.security import digest, new_token, now
from app.database.session import get_db, check_database
from app.models import schema as m
from app.routers.auth import PLANS, throttle
from app.routers.workspaces import lock_org
from app.services import plans
from app.workers import webhooks

router = APIRouter(tags=["simulated SaaS"])
admin = require_roles("organisation_admin")
enterprise = plans.entitled("organisation_admin",enterprise=True)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)


class Change(Input):
    code: Literal["free","professional","enterprise_demo"]


class Custom(Input):
    members: int = Field(ge=1,le=10000)
    workspaces: int = Field(ge=1,le=1000)
    events_per_month: int = Field(ge=1,le=10000000)


class Key(Input):
    name: str = Field(min_length=1,max_length=80,pattern=r"^[a-zA-Z0-9 _.-]+$")
    scope: Literal["ingest"]
    days: int = Field(ge=1,le=365)


class Endpoint(Input):
    endpoint: str = Field(max_length=2048)


@router.get("/usage")
def usage(offset:int=Query(0,ge=0),scope=Depends(admin),db:Session=Depends(get_db)):
    org = scope.organisation
    month = now().strftime("%Y-%m")
    u = m.UsageCounter
    stats = db.scalar(select(u).where(u.organisation_id==org.id,u.month==month))
    i = m.Invoice
    invoices = db.execute(select(i.id,i.plan_change,i.status,i.amount,i.created_at).where(
        i.organisation_id==org.id).order_by(i.created_at.desc()).offset(offset).limit(10)).mappings().all()
    return dict(month=month,events=stats.event_count if stats else 0,api=stats.api_count if stats else 0,
        members=plans.members(db,org),code=plans.current(db,org).code,limits=plans.limits(db,org),
        plans=PLANS,invoices=invoices,simulated=True)


@router.patch("/subscription")
def change(data:Change,scope=Depends(admin),db:Session=Depends(get_db)):
    org = lock_org(db,scope)
    before = plans.current(db,org).code
    if before == data.code:
        raise HTTPException(409,"This plan is already active")
    target = db.scalar(select(m.Plan).where(m.Plan.code==data.code))
    if not target:
        raise HTTPException(409,"Plan unavailable")
    limits = {**target.limits, **(org.custom_limits if data.code==plans.ENTERPRISE else {})}
    plans.validate_change(db,org,limits)
    sub = db.scalar(select(m.Subscription).where(m.Subscription.organisation_id==org.id))
    org.plan_id = sub.plan_id = target.id
    db.add(m.Invoice(organisation_id=org.id,amount=0,status="simulated_no_charge",
                     plan_change={"from":before,"to":data.code},created_at=now()))
    tenant_audit(db,scope,"subscription.simulated_changed",data.code)
    db.commit()
    return {"simulated":True,"code":data.code}


@router.get("/api-keys")
def keys(scope=Depends(admin),db:Session=Depends(get_db)):
    k = m.ApiKey
    return db.execute(select(k.id,k.name,k.prefix,k.scope,k.expires_at,k.revoked_at).where(
        k.organisation_id==scope.organisation.id).order_by(k.expires_at.desc())).mappings().all()


@router.post("/api-keys",status_code=201)
def issue(request:Request,data:Key,response:Response,scope=Depends(admin),db:Session=Depends(get_db)):
    org = lock_org(db,scope)
    throttle(request,"issue_key",20)
    token = new_token()
    prefix = "cs_"+uuid4().hex
    row = m.ApiKey(organisation_id=org.id,prefix=prefix,name=data.name,scope={data.scope:True},
                   expires_at=now()+timedelta(days=data.days),secret_hash=digest(token))
    db.add(row)
    db.flush()
    key = row.id
    tenant_audit(db,scope,"api_key.created",key)
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return {"id":key,"secret":prefix+"."+token}


@router.delete("/api-keys/{key_id}")
def revoke(key_id:UUID,scope=Depends(admin),db:Session=Depends(get_db)):
    org = lock_org(db,scope)
    row = db.scalar(select(m.ApiKey).where(m.ApiKey.organisation_id==org.id,m.ApiKey.id==key_id))
    if not row:
        raise HTTPException(404,"Key unavailable")
    if not row.revoked_at:
        row.revoked_at = now()
        tenant_audit(db,scope,"api_key.revoked",row.id)
        db.commit()
    return {"revoked":True}


@router.get("/webhooks")
def list_hooks(offset:int=Query(0,ge=0),scope=Depends(enterprise),db:Session=Depends(get_db)):
    org = scope.organisation.id
    H,D,O = m.Webhook,m.Delivery,m.Outbox
    hooks = db.execute(select(H.id,H.endpoint,H.state).where(H.organisation_id==org)).mappings().all()
    rows = db.execute(select(D,H,O).join(H,H.id==D.webhook_id).join(O,O.event_id==D.event_id).where(
        D.organisation_id==org,H.organisation_id==org,O.organisation_id==org)
        .order_by(O.created_at.desc(),D.id).offset(offset).limit(10))
    return {"allowed":webhooks.ENDPOINTS,"hooks":hooks,"deliveries":[dict(id=d.id,event_id=d.event_id,
        endpoint=h.endpoint,kind=o.payload["type"],created_at=o.created_at,history=d.history.get("attempts",[]),
        error=d.error,state=("failed" if d.error else "delivered") if d.history.get("done") else "pending",
        next_attempt=d.next_attempt) for d,h,o in rows]}


@router.post("/webhooks",status_code=201)
def configure(data:Endpoint,response:Response,scope=Depends(enterprise),db:Session=Depends(get_db)):
    if data.endpoint not in webhooks.ENDPOINTS:
        raise HTTPException(422,"Choose an approved sandbox endpoint")
    org = lock_org(db,scope)
    plans.check(db,org,True)
    hook = db.scalar(select(m.Webhook).where(m.Webhook.organisation_id==org.id,m.Webhook.endpoint==data.endpoint))
    if hook and hook.state=="active":
        raise HTTPException(409,"Endpoint already active")
    if not hook:
        hook = m.Webhook(organisation_id=org.id,endpoint=data.endpoint)
        db.add(hook)
    hook.state="active"
    hook.secret_ref=uuid4().hex
    db.flush()
    result={"id":hook.id,"secret":webhooks.secret(hook)}
    tenant_audit(db,scope,"webhook.enabled",hook.id)
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return result


@router.delete("/webhooks/{key}")
def disable(key:UUID,scope=Depends(enterprise),db:Session=Depends(get_db)):
    org = lock_org(db,scope)
    hook = db.scalar(select(m.Webhook).where(m.Webhook.organisation_id==org.id,m.Webhook.id==key))
    if not hook:
        raise HTTPException(404,"Endpoint unavailable")
    hook.state="disabled"
    # Do not send queued events under a replacement signing secret.
    D,O = m.Delivery,m.Outbox
    pending=db.scalars(select(D).where(D.organisation_id==org.id,D.webhook_id==key,
                                      ~D.history.contains({"done":True}))).all()
    for delivery in pending:
        delivery.error="Cancelled when endpoint disabled"
        delivery.history={"done":True,"attempts":delivery.history.get("attempts",[])}
    db.flush()
    for delivery in pending:
        if not db.scalar(select(D.id).where(D.organisation_id==org.id,D.event_id==delivery.event_id,
                                             ~D.history.contains({"done":True}))):
            record=db.scalar(select(O).where(O.organisation_id==org.id,O.event_id==delivery.event_id))
            record.state="failed"
    tenant_audit(db,scope,"webhook.disabled",key)
    db.commit()
    return {"disabled":True}


@router.post("/webhooks/process")
def dispatch(scope=Depends(enterprise),db:Session=Depends(get_db)):
    count = webhooks.process(db,scope.organisation.id)
    tenant_audit(db,scope,"webhook.processed",count)
    db.commit()
    return {"processed":count}


@router.get("/platform/health")
def health(auth=Depends(platform)):
    return {"api":"online","database":"connected" if check_database() else "unavailable"}


@router.patch("/platform/organisations/{org_id}/limits")
def custom(org_id:UUID,data:Custom,auth=Depends(platform),db:Session=Depends(get_db)):
    org=db.scalar(select(m.Organisation).where(m.Organisation.id==org_id,m.Organisation.status=="active").with_for_update())
    if not org:
        raise HTTPException(404,"Workspace unavailable")
    plans.check(db,org,True)
    plans.validate_change(db,org,data.model_dump())
    org.custom_limits=data.model_dump()
    security_audit(db,auth.user.id,"platform.limits.changed",org.id)
    db.commit()
    return data
