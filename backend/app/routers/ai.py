from uuid import UUID
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_roles,tenant_audit
from app.database.session import get_db
from app.models import schema as m
from app.services import investigations
from app.routers.reports import permitted
from app.services.plans import check
from app.agents import workflows

router=APIRouter(tags=["local review drafts"])
staff=require_roles("organisation_admin","fraud_analyst")
J=m.AgentJob


class Review(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    decision:Literal["accept","reject"]
    text:str|None=Field(default=None,min_length=1,max_length=2000)


def owned(scope):
    return select(J).where(J.organisation_id==scope.organisation.id,J.requester_id==scope.identity.user.id)


def queue(db,scope,case_id):
    org=scope.organisation.id
    kind="investigation" if case_id else "reporting"
    db.scalar(select(m.Organisation.id).where(m.Organisation.id==org).with_for_update())
    if case_id:
        investigations.case_row(db,org,case_id)
    job=db.scalar(owned(scope).where(J.case_id==case_id,J.kind==kind,J.state=="queued"))
    if not job:
        job=J(organisation_id=org,requester_id=scope.identity.user.id,case_id=case_id,kind=kind,state="queued")
        db.add(job)
        db.flush()
        tenant_audit(db,scope,"agent.queued",job.id)
    key=job.id
    db.commit()
    return {"id":key,"state":"queued"}


@router.post("/cases/{case_id}/summary",status_code=202)
def summary(case_id:UUID,scope=Depends(staff),db:Session=Depends(get_db)):
    return queue(db,scope,case_id)


@router.post("/ai/reports",status_code=202)
def report(scope=Depends(permitted),db:Session=Depends(get_db)):
    return queue(db,scope,None)


def find(db,scope,key,lock=False):
    q=owned(scope).where(J.id==key)
    job=db.scalar(q.with_for_update() if lock else q)
    if not job:
        raise HTTPException(404,"Draft unavailable")
    if job.kind=="reporting":
        permitted(scope)
        check(db,scope.organisation)
    return job


@router.get("/ai/jobs")
def history(case_id:UUID|None=None,scope=Depends(staff),db:Session=Depends(get_db)):
    if not case_id:
        check(db,scope.organisation)
        permitted(scope)
    q=owned(scope).where(J.case_id==case_id).order_by(J.created_at.desc()).limit(10)
    return [dict(id=j.id,state=j.state,created_at=j.created_at) for j in db.scalars(q)]


@router.get("/ai/jobs/{key}")
def detail(key:UUID,scope=Depends(staff),db:Session=Depends(get_db)):
    job=find(db,scope,key)
    result=dict(job.result)
    if job.case_id and job.state=="ready":
        case=investigations.case_row(db,job.organisation_id,job.case_id)
        current=workflows.investigation(db,scope.organisation,case)
        refs=current.pop("references")
        if current!=result:
            return dict(id=job.id,state="stale",result={})
        result["references"]=refs
    return dict(id=job.id,state=job.state,created_at=job.created_at,result=result)


@router.post("/ai/jobs/{key}/review")
def review(key:UUID,data:Review,scope=Depends(staff),db:Session=Depends(get_db)):
    job=find(db,scope,key,True)
    if job.state!="ready":
        raise HTTPException(409,"Only an unreviewed draft can be decided")
    if data.decision=="accept":
        if job.case_id:
            if not data.text:
                raise HTTPException(422,"Review the text before saving a note")
            case=investigations.case_row(db,job.organisation_id,job.case_id,True)
            current=workflows.investigation(db,scope.organisation,case)
            current.pop("references")
            if current!=job.result:
                raise HTTPException(409,"Evidence changed. Request a new draft.")
            investigations.add_note(db,case,scope.identity.user.id,data.text)
        job.state="accepted"
    else:
        job.state="rejected"
    if job.case_id or job.state=="rejected":
        job.result={}
    tenant_audit(db,scope,"agent."+job.state,job.id)
    result={"state":job.state}
    db.commit()
    return result
