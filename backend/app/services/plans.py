"""Plan decisions are made with server-side tenant data."""
from fastapi import Depends, HTTPException
from sqlalchemy import select, func
from app.core.permissions import require_roles
from app.database.session import get_db
from app.models import schema as m

PAID = ("professional", "enterprise_demo")
ENTERPRISE = "enterprise_demo"


def current(db, org):
    return db.get(m.Plan, org.plan_id)


def limits(db, org):
    plan = current(db, org)
    return {**plan.limits, **(org.custom_limits if plan.code == ENTERPRISE else {})}


def check(db, org, enterprise=False):
    if current(db, org).code not in ((ENTERPRISE,) if enterprise else PAID):
        raise HTTPException(403, "Requires Enterprise Demo" if enterprise else "Requires Professional or Enterprise Demo")


def entitled(*roles, enterprise=False):
    def dependency(scope=Depends(require_roles(*roles)), db=Depends(get_db)):
        check(db, scope.organisation, enterprise)
        return scope
    return dependency


def members(db, org):
    return db.scalar(select(func.count()).select_from(m.Membership).where(
        m.Membership.organisation_id == org.id, m.Membership.status == "active"))


def check_seat(db, org):
    if members(db, org) >= limits(db, org)["members"]:
        raise HTTPException(429, "Member limit reached. Change plan or free a seat.")


def owned(db, owner):
    return db.scalars(select(m.Organisation).where(m.Organisation.owner_id == owner,
                      m.Organisation.status != "archived")).all()


def check_workspace(db, user):
    db.scalar(select(m.User.id).where(m.User.id == user.id).with_for_update())
    workspaces = owned(db, user.id)
    if len(workspaces) >= max((limits(db, o)["workspaces"] for o in workspaces), default=1):
        raise HTTPException(429, "Workspace limit reached. Upgrade an owned workspace to Enterprise Demo.")


def validate_change(db, org, target):
    if members(db, org) > target["members"]:
        raise HTTPException(409, "Too many active members for these limits")
    if org.owner_id:
        db.scalar(select(m.User.id).where(m.User.id == org.owner_id).with_for_update())
        rows = owned(db, org.owner_id)
        capacity = max([target["workspaces"]] + [limits(db, o)["workspaces"] for o in rows if o.id != org.id])
        if len(rows) > capacity:
            raise HTTPException(409, "Archive extra workspaces before reducing this limit")
