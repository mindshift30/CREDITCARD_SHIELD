from datetime import timedelta
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database.session import get_db
from app.core.permissions import Identity, Tenant, identity, tenant_scope, require_roles, platform, tenant_audit, security_audit
from app.core.security import new_token, digest, now, hash_password, verify_password
from app.models import schema as m
from app.schemas import auth as a
from app.routers.auth import create_workspace, issue, throttle, cookie_origin, PLANS
from app.services import demo_mail, plans as policy

router=APIRouter(tags=["workspaces"])
admin=require_roles("organisation_admin")

def org_view(org,role=None,plan=None):
    result={"id":org.id,"name":org.name,"status":org.status}
    if role: result["role"]=role
    if plan: result["plan"]={"code":plan.code,"limits":{**plan.limits,**(org.custom_limits if plan.code==policy.ENTERPRISE else {})}}
    return result

@router.get("/plans")
def plans():
    return {"simulated":True,"plans":PLANS}

@router.get("/organisations")
def organisations(auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    if auth.user.is_platform_admin: return []
    rows=db.execute(select(m.Organisation,m.Membership,m.Plan).join(m.Membership,m.Membership.organisation_id==m.Organisation.id)
      .join(m.Plan,m.Plan.id==m.Organisation.plan_id).where(m.Membership.user_id==auth.user.id,
      m.Membership.status=="active",m.Organisation.status=="active").order_by(m.Organisation.name)).all()
    return [org_view(o,mem.role,p) for o,mem,p in rows]

@router.post("/organisations",status_code=201)
def new_workspace(data:a.Workspace,auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    if auth.user.is_platform_admin: raise HTTPException(403,"Platform role cannot create tenant membership")
    policy.check_workspace(db,auth.user)
    org=create_workspace(db,auth.user,data.name); result=org_view(org,"organisation_admin"); db.commit()
    return result

@router.get("/workspace")
def workspace(scope:Tenant=Depends(tenant_scope),db:Session=Depends(get_db)):
    return org_view(scope.organisation,scope.membership.role,db.get(m.Plan,scope.organisation.plan_id))

def lock_org(db,scope):
    org=db.scalar(select(m.Organisation).where(m.Organisation.id==scope.organisation.id,
        m.Organisation.status=="active").with_for_update().execution_options(populate_existing=True))
    role=db.scalar(select(m.Membership.role).where(m.Membership.organisation_id==scope.organisation.id,
        m.Membership.user_id==scope.identity.user.id,m.Membership.status=="active"))
    if not org or role!="organisation_admin": raise HTTPException(403,"Workspace administrator required")
    return org

@router.patch("/organisations/{org_id}")
def patch_workspace(org_id:UUID,data:a.WorkspacePatch,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    if org_id!=scope.organisation.id: raise HTTPException(404,"Workspace unavailable")
    org=lock_org(db,scope)
    if data.archive:
        if data.confirm!=org.name: raise HTTPException(400,"Confirm the exact workspace name")
        org.status="archived"; tenant_audit(db,scope,"workspace.archived",org.id)
    elif data.name:
        org.name=data.name; tenant_audit(db,scope,"workspace.renamed",org.id)
    else: raise HTTPException(400,"No changes requested")
    result=org_view(org,scope.membership.role); db.commit(); return result

@router.get("/members")
def members(search:str=Query("",max_length=100),offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),
            scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    stmt=select(m.Membership,m.User).join(m.User,m.User.id==m.Membership.user_id).where(m.Membership.organisation_id==scope.organisation.id)
    if search: stmt=stmt.where(m.User.email.ilike("%"+search+"%"))
    rows=db.execute(stmt.order_by(m.User.email).offset(offset).limit(limit)).all()
    return [{"id":mem.id,"name":u.name,"email":u.email,"role":mem.role,"status":mem.status} for mem,u in rows]

@router.patch("/members/{member_id}")
def patch_member(member_id:UUID,data:a.MemberPatch,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    lock_org(db,scope)
    mem=db.scalar(select(m.Membership).where(m.Membership.organisation_id==scope.organisation.id,m.Membership.id==member_id).with_for_update())
    if not mem: raise HTTPException(404,"Member unavailable")
    if mem.status!="active": raise HTTPException(409,"Membership is not active")
    if not data.role and not data.revoke: raise HTTPException(400,"No change requested")
    if mem.role=="organisation_admin" and (data.revoke or data.role!="organisation_admin"):
        count=db.scalar(select(func.count()).select_from(m.Membership).where(m.Membership.organisation_id==scope.organisation.id,
             m.Membership.role=="organisation_admin",m.Membership.status=="active"))
        if count<=1: raise HTTPException(409,"Keep at least one workspace administrator")
    if data.revoke: mem.status="revoked"
    elif data.role: mem.role=data.role
    tenant_audit(db,scope,"membership.revoked" if data.revoke else "membership.role_changed",mem.id)
    db.commit(); return {"ok":True}

def invite_view(row):
    status="expired" if row.status=="pending" and row.expires_at<=now() else row.status
    return {"id":row.id,"email":row.email,"role":row.role,"status":status,"expires_at":row.expires_at}

@router.get("/invitations")
def invitations(offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    rows=db.scalars(select(m.Invitation).where(m.Invitation.organisation_id==scope.organisation.id)
        .order_by(m.Invitation.expires_at.desc()).offset(offset).limit(limit)).all()
    return [invite_view(row) for row in rows]

@router.post("/invitations",status_code=201)
def invite(data:a.Invite,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    policy.check_seat(db,lock_org(db,scope))
    user=db.scalar(select(m.User).where(m.User.email==data.email))
    if user:
        if user.is_platform_admin: raise HTTPException(400,"Account cannot join a tenant")
        if db.scalar(select(m.Membership.id).where(m.Membership.organisation_id==scope.organisation.id,
                    m.Membership.user_id==user.id,m.Membership.status=="active")):
            raise HTTPException(409,"Already a member")
    if db.scalar(select(m.Invitation.id).where(m.Invitation.organisation_id==scope.organisation.id,m.Invitation.email==data.email,
                m.Invitation.status=="pending",m.Invitation.expires_at>now())): raise HTTPException(409,"Invitation already pending")
    token=new_token()
    row=m.Invitation(organisation_id=scope.organisation.id,email=data.email,role=data.role,token_hash=digest(token),
                    status="pending",expires_at=now()+timedelta(days=2))
    db.add(row); db.flush()
    try: demo_mail.deliver(row.email,"invitation",token)
    except (OSError,RuntimeError): raise HTTPException(503,"Local demo mail unavailable")
    tenant_audit(db,scope,"invitation.created",row.id)
    result=invite_view(row); db.commit(); return result

@router.delete("/invitations/{invite_id}")
def revoke_invite(invite_id:UUID,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    lock_org(db,scope)
    row=db.scalar(select(m.Invitation).where(m.Invitation.organisation_id==scope.organisation.id,m.Invitation.id==invite_id,
                    m.Invitation.status=="pending").with_for_update())
    if not row: raise HTTPException(404,"Invitation unavailable")
    row.status="revoked"; tenant_audit(db,scope,"invitation.revoked",row.id); db.commit(); return {"ok":True}

@router.post("/invitations/accept")
def accept(data:a.InviteAccept,request:Request,response:Response,db:Session=Depends(get_db)):
    throttle(request,"accept",8); cookie_origin(request)
    initial=db.scalar(select(m.Invitation).where(m.Invitation.token_hash==digest(data.token)))
    if not initial: raise HTTPException(400,"Invalid or expired invitation")
    org=db.scalar(select(m.Organisation).where(m.Organisation.id==initial.organisation_id,m.Organisation.status=="active").with_for_update().execution_options(populate_existing=True))
    row=db.scalar(select(m.Invitation).where(m.Invitation.organisation_id==initial.organisation_id,m.Invitation.id==initial.id,
       m.Invitation.status=="pending",m.Invitation.expires_at>now()).with_for_update())
    if not org or not row: raise HTTPException(400,"Invalid or expired invitation")
    policy.check_seat(db,org)
    user=db.scalar(select(m.User).where(m.User.email==row.email))
    if not data.password: raise HTTPException(400,"Password required")
    if user:
        if user.status!="active" or user.is_platform_admin or not verify_password(data.password,user.password_hash):
            raise HTTPException(401,"Account cannot accept invitation")
    else:
        if not data.name: raise HTTPException(400,"Name required")
        user=m.User(name=data.name,email=row.email,password_hash=hash_password(data.password),status="active",is_platform_admin=False)
        db.add(user)
        try: db.flush()
        except IntegrityError: raise HTTPException(409,"Retry using existing account")
    mem=db.scalar(select(m.Membership).where(m.Membership.organisation_id==org.id,m.Membership.user_id==user.id))
    if mem and mem.status=="active": raise HTTPException(409,"Already a member")
    if mem: mem.role=row.role; mem.status="active"
    else: db.add(m.Membership(organisation_id=org.id,user_id=user.id,role=row.role,status="active"))
    db.flush()
    row.status="accepted"
    db.add(m.AuditLog(organisation_id=org.id,actor=user.id,action="invitation.accepted",target=str(row.id)))
    return issue(db,user,request,response)

@router.get("/audit-logs")
def audit_logs(search:str=Query("",max_length=100),offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    from sqlalchemy import or_, String
    log=m.AuditLog
    query=select(log).where(log.organisation_id==scope.organisation.id)
    if search:
        query=query.where(or_(*(field.icontains(search,autoescape=True) for field in (log.action,log.target,log.actor.cast(String)))))
    rows=db.scalars(query
       .order_by(m.AuditLog.timestamp.desc()).offset(offset).limit(limit)).all()
    return [{"id":r.id,"actor":r.actor,"action":r.action,"target":r.target,"timestamp":r.timestamp} for r in rows]

@router.get("/platform/organisations")
def platform_orgs(offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),auth:Identity=Depends(platform),db:Session=Depends(get_db)):
    rows=db.execute(select(m.Organisation,m.Plan).join(m.Plan,m.Plan.id==m.Organisation.plan_id)
        .order_by(m.Organisation.name).offset(offset).limit(limit)).all()
    return [{**org_view(o,plan=p),"simulated_event_count":db.scalar(select(func.coalesce(func.sum(m.UsageCounter.event_count),0))
              .where(m.UsageCounter.organisation_id==o.id))} for o,p in rows]

@router.patch("/platform/organisations/{org_id}")
def platform_update(org_id:UUID,data:a.PlatformPatch,auth:Identity=Depends(platform),db:Session=Depends(get_db)):
    org=db.scalar(select(m.Organisation).where(m.Organisation.id==org_id,m.Organisation.status.in_(["active","suspended"])).with_for_update())
    if not org: raise HTTPException(404,"Workspace unavailable")
    org.status=data.status; security_audit(db,auth.user.id,"platform.organisation."+data.status,org.id)
    result=org_view(org); db.commit(); return result

@router.get("/role/analyst")
def analyst_home(scope:Tenant=Depends(require_roles("fraud_analyst"))):
    return org_view(scope.organisation,scope.membership.role)

@router.get("/role/customer")
def customer_home(scope:Tenant=Depends(require_roles("customer")),db:Session=Depends(get_db)):
    row=db.scalar(select(m.Customer).where(m.Customer.organisation_id==scope.organisation.id,m.Customer.user_id==scope.identity.user.id))
    return {"workspace":org_view(scope.organisation,scope.membership.role),"customer":None if not row else {"id":row.id,"display_name":row.display_name,"synthetic_ref":row.synthetic_ref}}
