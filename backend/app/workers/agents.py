"""PostgreSQL transactions double as crash-safe claims for local, side-effect-free drafts."""
import asyncio
import logging
from contextlib import asynccontextmanager
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from app.models import schema as m
from app.agents import workflows
from app.database.session import get_db
from app.services.plans import PAID,current

J=m.AgentJob


def process(db,org_id):
    # Readers lock the tenant and membership through completion. Revocation cannot race a commit.
    org=db.scalar(select(m.Organisation).where(m.Organisation.id==org_id).with_for_update(read=True)
                  .execution_options(populate_existing=True))
    job=db.scalar(select(J).where(J.organisation_id==org_id,J.state=="queued")
        .order_by(J.created_at,J.id).limit(1).with_for_update(skip_locked=True))
    if not job:
        return False
    role=db.scalar(select(m.Membership.role).join(m.User,m.User.id==m.Membership.user_id)
        .where(m.Membership.organisation_id==org_id,m.Membership.user_id==job.requester_id,
               m.Membership.status=="active",m.User.status=="active",m.User.is_platform_admin.is_(False))
        .with_for_update(read=True))
    if (not org or org.status!="active" or role not in ("organisation_admin","fraud_analyst")
        or (job.kind=="reporting" and (current(db,org).code not in PAID or
            (role=="fraud_analyst" and not org.portal_settings.get("analyst_reports",True))))):
        job.state="cancelled"
    else:
        try:
            with db.begin_nested():
                if job.kind=="investigation":
                    case=db.scalar(select(m.Case).where(m.Case.organisation_id==org_id,m.Case.id==job.case_id))
                    result=workflows.investigation(db,org,case)
                    # Resolve approved citations afresh when displayed. Do not retain document text.
                    result.pop("references")
                elif job.kind=="reporting":
                    result=workflows.reporting(db,org)
                else:
                    raise ValueError("Unsupported job")
                job.result=result
                job.state="ready"
        except SQLAlchemyError:
            raise
        except Exception:
            job.state="failed"
            job.result={}
    db.add(m.AuditLog(organisation_id=org_id,actor=job.requester_id,
                      action="agent."+job.state,target=str(job.id)))
    db.commit()
    return True


def sweep(provider):
    for db in provider():
        orgs=db.scalars(select(m.Organisation.id)).all()
    for org_id in orgs:
        for db in provider():
            process(db,org_id)


@asynccontextmanager
async def lifespan(app):
    # A test transaction shared by API tests cannot be polled from a separate thread.
    if get_db in app.dependency_overrides and not getattr(app.state,"isolated_worker",False):
        yield
        return
    provider=app.dependency_overrides.get(get_db,get_db)
    stop=asyncio.Event()
    async def poll():
        while not stop.is_set():
            try:
                await asyncio.to_thread(sweep,provider)
            except Exception:
                logging.warning("Draft queue unavailable. Retrying after rollback.")
            try:
                await asyncio.wait_for(stop.wait(),timeout=2)
            except asyncio.TimeoutError:
                pass
    task=asyncio.create_task(poll())
    try:
        yield
    finally:
        stop.set()
        await task
