from datetime import timedelta
from threading import Lock
from time import monotonic
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Cookie
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.permissions import Identity, identity, security_audit
from app.core.security import access_token, digest, hash_password, new_token, now, verify_password, signing_key
from app.database.session import get_db
from app.models import schema as m
from app.schemas import auth as a
from app.services import demo_mail

router=APIRouter(prefix="/auth",tags=["identity"])
COOKIE="cs_refresh"
PLANS=[
    {"code":"free","name":"Free","limits":{"events_per_month":1000,"members":2,"workspaces":1}},
    {"code":"professional","name":"Professional","limits":{"events_per_month":25000,"members":10,"workspaces":1}},
    {"code":"enterprise_demo","name":"Enterprise Demo","limits":{"events_per_month":100000,"members":100,"workspaces":5}},
]
# Single-process local demo throttle. No account-dependent response.
_attempts={}
_lock=Lock()
def throttle(request, kind, limit=12):
    key=(request.client.host if request.client else "unknown",kind)
    t=monotonic()
    with _lock:
        for k,v in list(_attempts.items()):
            if t-v[0]>=60: del _attempts[k]
        start,n=_attempts.get(key,(t,0))
        if n>=limit: raise HTTPException(429,"Too many requests; retry later")
        if len(_attempts)>=4096 and key not in _attempts: raise HTTPException(429,"Try again later")
        _attempts[key]=(start,n+1)

def cookie_origin(request):
    origin=request.headers.get("origin")
    if origin and origin not in get_settings().cors_origins:
        raise HTTPException(403,"Origin not permitted")

def set_cookie(response, token):
    response.set_cookie(COOKIE,token,httponly=True,secure=get_settings().auth_cookie_secure,
                        samesite="strict",path="/api/v1/auth",max_age=7*24*3600)

def clear_cookie(response):
    response.delete_cookie(COOKIE,path="/api/v1/auth",httponly=True,secure=get_settings().auth_cookie_secure,samesite="strict")

def user_view(user):
    return {"id":user.id,"name":user.name,"email":user.email,"is_platform_admin":user.is_platform_admin}

def ensure_plans(db):
    for plan in PLANS:
        db.execute(insert(m.Plan).values(code=plan["code"],limits=plan["limits"]).on_conflict_do_nothing(index_elements=["code"]))
    return db.scalar(select(m.Plan).where(m.Plan.code=="free"))

def create_workspace(db,user,name):
    plan=ensure_plans(db)
    org=m.Organisation(owner_id=user.id,name=name,status="active",plan_id=plan.id)
    db.add(org); db.flush()
    db.add(m.Membership(organisation_id=org.id,user_id=user.id,role="organisation_admin",status="active"))
    db.add(m.Subscription(organisation_id=org.id,plan_id=plan.id,status="simulated_active"))
    db.flush()
    db.add(m.AuditLog(organisation_id=org.id,actor=user.id,action="workspace.created",target=str(org.id)))
    return org

def issue(db,user,request,response):
    signing_key()
    token=new_token()
    session=m.AuthSession(user_id=user.id,refresh_hash=digest(token),expires_at=now()+timedelta(days=7),
                          label="Browser session")
    db.add(session); db.flush()
    security_audit(db,user.id,"session.created",session.id)
    result={"access_token":access_token(user.id,session.id),"token_type":"bearer","user":user_view(user)}
    db.commit()
    set_cookie(response,token)
    return result

@router.post("/register",status_code=201)
def register(data:a.Register,request:Request,response:Response,db:Session=Depends(get_db)):
    throttle(request,"register",6); cookie_origin(request)
    if db.scalar(select(m.User.id).where(m.User.email==data.email)):
        raise HTTPException(409,"Account unavailable")
    user=m.User(email=data.email,name=data.name,password_hash=hash_password(data.password),status="active",is_platform_admin=False)
    db.add(user)
    try:
        db.flush(); create_workspace(db,user,data.organisation_name)
        return issue(db,user,request,response)
    except IntegrityError:
        db.rollback(); raise HTTPException(409,"Account unavailable")

@router.post("/login")
def login(data:a.Login,request:Request,response:Response,db:Session=Depends(get_db)):
    throttle(request,"login"); cookie_origin(request)
    user=db.scalar(select(m.User).where(m.User.email==data.email))
    valid=verify_password(data.password,user.password_hash if user and user.status=="active" else None)
    if not user or user.status!="active" or not valid:
        raise HTTPException(401,"Invalid credentials")
    return issue(db,user,request,response)

@router.post("/refresh")
def refresh(request:Request,response:Response,cs_refresh:str|None=Cookie(default=None),db:Session=Depends(get_db)):
    cookie_origin(request); throttle(request,"refresh",60)
    if not cs_refresh or len(cs_refresh)>200: raise HTTPException(401,"Invalid session")
    row=db.scalar(select(m.AuthSession).where(m.AuthSession.refresh_hash==digest(cs_refresh),
        m.AuthSession.revoked_at.is_(None),m.AuthSession.expires_at>now()).with_for_update())
    if not row: raise HTTPException(401,"Invalid session")
    user=db.get(m.User,row.user_id)
    if not user or user.status!="active": raise HTTPException(401,"Invalid session")
    token=new_token(); row.refresh_hash=digest(token); row.last_seen_at=now()
    result={"access_token":access_token(user.id,row.id),"token_type":"bearer","user":user_view(user)}
    db.commit(); set_cookie(response,token)
    return result

@router.post("/logout")
def logout(request:Request,response:Response,auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    cookie_origin(request)
    auth.session.revoked_at=now()
    security_audit(db,auth.user.id,"session.revoked",auth.session.id)
    db.commit(); clear_cookie(response)
    return {"ok":True}

@router.post("/password/forgot")
def forgot(data:a.Forgot,request:Request,db:Session=Depends(get_db)):
    throttle(request,"forgot",6)
    user=db.scalar(select(m.User).where(m.User.email==data.email,m.User.status=="active").with_for_update())
    if user:
        db.execute(update(m.PasswordReset).where(m.PasswordReset.user_id==user.id,m.PasswordReset.used_at.is_(None)).values(used_at=now()))
        token=new_token()
        db.add(m.PasswordReset(user_id=user.id,token_hash=digest(token),expires_at=now()+timedelta(minutes=20)))
        db.flush()
        try: demo_mail.deliver(user.email,"password_reset",token)
        except (OSError,RuntimeError):
            db.rollback()
            return {"message":"If eligible, a reset link is available in local demo mail."}
        security_audit(db,user.id,"password.reset_requested")
        db.commit()
    return {"message":"If eligible, a reset link is available in local demo mail."}

@router.post("/password/reset")
def reset(data:a.Reset,request:Request,db:Session=Depends(get_db)):
    throttle(request,"reset",8)
    row=db.scalar(select(m.PasswordReset).where(m.PasswordReset.token_hash==digest(data.token),
        m.PasswordReset.used_at.is_(None),m.PasswordReset.expires_at>now()).with_for_update())
    if not row: raise HTTPException(400,"Invalid or expired reset link")
    user=db.get(m.User,row.user_id)
    if not user or user.status!="active": raise HTTPException(400,"Invalid or expired reset link")
    user.password_hash=hash_password(data.password); row.used_at=now()
    db.execute(update(m.PasswordReset).where(m.PasswordReset.user_id==user.id,m.PasswordReset.used_at.is_(None)).values(used_at=now()))
    db.execute(update(m.AuthSession).where(m.AuthSession.user_id==user.id,m.AuthSession.revoked_at.is_(None)).values(revoked_at=now()))
    security_audit(db,user.id,"password.reset")
    db.commit(); return {"ok":True}

@router.get("/me")
def profile(auth:Identity=Depends(identity)):
    return user_view(auth.user)

@router.patch("/me")
def edit_profile(data:a.Profile,auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    auth.user.name=data.name; security_audit(db,auth.user.id,"profile.updated"); db.commit()
    return user_view(auth.user)

@router.post("/password/change")
def change_password(data:a.ChangePassword,response:Response,auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    if not verify_password(data.current_password,auth.user.password_hash):
        raise HTTPException(400,"Incorrect current password")
    auth.user.password_hash=hash_password(data.password)
    db.execute(update(m.AuthSession).where(m.AuthSession.user_id==auth.user.id,m.AuthSession.revoked_at.is_(None)).values(revoked_at=now()))
    db.execute(update(m.PasswordReset).where(m.PasswordReset.user_id==auth.user.id,m.PasswordReset.used_at.is_(None)).values(used_at=now()))
    security_audit(db,auth.user.id,"password.changed"); db.commit(); clear_cookie(response)
    return {"ok":True}

@router.get("/sessions")
def sessions(auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    rows=db.scalars(select(m.AuthSession).where(m.AuthSession.user_id==auth.user.id,
        m.AuthSession.revoked_at.is_(None),m.AuthSession.expires_at>now()).order_by(m.AuthSession.created_at.desc())).all()
    return [{"id":r.id,"label":r.label,"created_at":r.created_at,"last_seen_at":r.last_seen_at,"expires_at":r.expires_at,"current":r.id==auth.session.id} for r in rows]

@router.delete("/sessions/{sid}")
def revoke_session(sid:UUID,response:Response,auth:Identity=Depends(identity),db:Session=Depends(get_db)):
    row=db.scalar(select(m.AuthSession).where(m.AuthSession.id==sid,m.AuthSession.user_id==auth.user.id,m.AuthSession.revoked_at.is_(None)))
    if not row: raise HTTPException(404,"Session unavailable")
    row.revoked_at=now(); security_audit(db,auth.user.id,"session.revoked",sid); db.commit()
    if sid==auth.session.id: clear_cookie(response)
    return {"ok":True}
