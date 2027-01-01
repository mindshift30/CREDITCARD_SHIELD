from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.permissions import Tenant,require_roles,tenant_audit
from app.database.session import get_db
from app.models import schema as m
from app.services import rules
from app.services.plans import check, entitled
from app.services.transactions import lock_org

router=APIRouter(tags=["custom rules"])
operator=entitled("organisation_admin","fraud_analyst")
admin=entitled("organisation_admin")
def view(r):return {"id":r.id,"name":r.name,"version":r.version,**r.definition}
@router.get("/rules")
def list_rules(scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    return [view(r) for r in rules.latest(db,scope.organisation.id)]
@router.post("/rules",status_code=201)
def create(data:rules.CreateRule,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    org=scope.organisation.id;check(db,lock_org(db,org))
    if db.scalar(select(m.Rule.id).where(m.Rule.organisation_id==org,m.Rule.name==data.name).limit(1)):
        raise HTTPException(409,"Rule name already exists")
    r=m.Rule(organisation_id=org,name=data.name,version=1,definition=data.model_dump(exclude={"name"}))
    db.add(r);db.flush();tenant_audit(db,scope,"rule.created",r.id);result=view(r);db.commit();return result
@router.post("/rules/preview")
def preview(data:rules.Preview,scope:Tenant=Depends(operator)):
    matched=rules.matches(data.rule,data.event)
    return {"matched":matched,"enabled":data.rule.enabled,"would_hit":matched and data.rule.enabled,
            "review_level":data.rule.action if matched and data.rule.enabled else None,"simulated":True}
@router.get("/rules/{rule_id}/versions")
def versions(rule_id:UUID,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=scope.organisation.id
    prior=db.scalar(select(m.Rule).where(m.Rule.organisation_id==org,m.Rule.id==rule_id))
    if not prior:raise HTTPException(404,"Rule unavailable")
    return [view(r) for r in db.scalars(select(m.Rule).where(m.Rule.organisation_id==org,
        m.Rule.name==prior.name).order_by(m.Rule.version.desc()))]
@router.patch("/rules/{rule_id}")
def revise(rule_id:UUID,data:rules.EditRule,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    org=scope.organisation.id;check(db,lock_org(db,org))
    prior=db.scalar(select(m.Rule).where(m.Rule.organisation_id==org,m.Rule.id==rule_id))
    if not prior:raise HTTPException(404,"Rule unavailable")
    current=next(r for r in rules.latest(db,org) if r.name==prior.name)
    if current.id!=rule_id or current.version!=data.expected_version:raise HTTPException(409,"Rule changed; reload latest version")
    r=m.Rule(organisation_id=org,name=prior.name,version=prior.version+1,definition=data.model_dump(exclude={"expected_version"}))
    db.add(r);db.flush();tenant_audit(db,scope,"rule.revised",r.id);result=view(r);db.commit();return result
