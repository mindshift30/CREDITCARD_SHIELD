from dataclasses import dataclass
from uuid import UUID
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.core.security import now, read_access
from app.models import schema as m
bearer = HTTPBearer(auto_error=False)

@dataclass
class Identity:
    user: m.User
    session: m.AuthSession

@dataclass
class Tenant:
    identity: Identity
    membership: m.Membership
    organisation: m.Organisation

def identity(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if not credentials:
        raise HTTPException(401, "Sign in required")
    user_id, sid = read_access(credentials.credentials)
    user = db.get(m.User, user_id)
    session = db.scalar(select(m.AuthSession).where(m.AuthSession.id == sid, m.AuthSession.user_id == user_id,
        m.AuthSession.revoked_at.is_(None), m.AuthSession.expires_at > now()))
    if user is None or user.status != "active" or session is None:
        raise HTTPException(401, "Invalid or expired session")
    return Identity(user, session)

def tenant_scope(auth: Identity = Depends(identity), db: Session = Depends(get_db),
                 organisation_id: UUID | None = Header(default=None, alias="X-Organisation-ID")):
    if auth.user.is_platform_admin:
        raise HTTPException(403, "Platform administrator has no tenant data access")
    if organisation_id is None:
        raise HTTPException(400, "Select a workspace")
    row = db.execute(select(m.Membership,m.Organisation).join(m.Organisation,m.Organisation.id==m.Membership.organisation_id)
        .where(m.Membership.organisation_id==organisation_id,m.Membership.user_id==auth.user.id,
               m.Membership.status=="active",m.Organisation.status=="active")).first()
    if row is None:
        raise HTTPException(404, "Workspace unavailable")
    return Tenant(auth,row[0],row[1])

def require_roles(*roles):
    def dependency(scope: Tenant = Depends(tenant_scope)):
        if scope.membership.role not in roles:
            raise HTTPException(403,"Role not permitted")
        return scope
    return dependency

def platform(auth: Identity = Depends(identity)):
    if not auth.user.is_platform_admin:
        raise HTTPException(403,"Platform role required")
    return auth

def tenant_audit(db, scope, action, target):
    db.add(m.AuditLog(organisation_id=scope.organisation.id, actor=scope.identity.user.id, action=action, target=str(target)))

def security_audit(db, user_id, action, target=""):
    db.add(m.SecurityEvent(user_id=user_id, action=action, target=str(target)))
