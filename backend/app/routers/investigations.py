from datetime import datetime,timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, and_, func
from sqlalchemy.orm import Session
from app.core.permissions import Tenant,require_roles
from app.core.security import now
from app.database.session import get_db
from app.models import schema as m
from app.schemas.investigations import OpenCase,Assignment,Note,Transition,Status
from app.services import investigations as svc
from app.routers.transactions import details as transaction_detail
from app.services.transactions import summary

router=APIRouter(tags=["fraud investigations"])
operator=require_roles("organisation_admin","fraud_analyst")

def org_id(scope):return scope.organisation.id
def actor(scope):return scope.identity.user.id
def utc(value):return value.astimezone(timezone.utc) if value is not None else None
def tx_view(tx):return {**summary(tx),"event_time":utc(tx.event_time)}

def tx_row(db,org,tid,lock=False):
    q=select(m.Transaction).where(m.Transaction.organisation_id==org,m.Transaction.id==tid)
    tx=db.scalar(q.with_for_update() if lock else q)
    if not tx:raise HTTPException(404,"Transaction unavailable")
    return tx

def case_view(row,tx):
    return {"id":row.id,"transaction_id":row.transaction_id,"status":row.status,"priority":row.priority,
        "reviewer_id":row.reviewer_id,"disposition":row.disposition,"disposition_reason":row.disposition_reason,
        "created_at":utc(row.created_at),"transaction":tx_view(tx),"severity":tx.risk_bucket,"simulated":True}

def allowed(row,scope):
    return [] if row.status=="closed" and scope.membership.role!="organisation_admin" else list(svc.NEXT[row.status])

@router.get("/fraud-detection")
def fraud_detection(risk:str|None=None,label:str|None=None,offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),
                    scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=org_id(scope)
    q=select(m.Transaction,m.Case).outerjoin(m.Case,and_(m.Case.organisation_id==org,m.Case.transaction_id==m.Transaction.id)).where(m.Transaction.organisation_id==org)
    if risk:q=q.where(m.Transaction.risk_bucket==risk)
    if label=="unreviewed":q=q.where(m.Case.disposition.is_(None))
    elif label:q=q.where(m.Case.disposition==label,m.Case.status=="closed")
    rows=[]
    for tx,case in db.execute(q.order_by(m.Transaction.event_time.desc(),m.Transaction.id).offset(offset).limit(limit)):
        pred=db.execute(select(m.Prediction,m.ModelVersion).join(m.ModelVersion,m.ModelVersion.id==m.Prediction.model_version_id)
            .where(m.Prediction.organisation_id==org,m.Prediction.transaction_id==tx.id,m.ModelVersion.scope_id==m.Prediction.model_scope_id)
            .order_by(m.Prediction.id.desc()).limit(1)).first()
        rows.append({**tx_view(tx),"score":float(pred[0].score) if pred else None,"model_version":pred[1].version if pred else None,
            "reason":pred[0].explanation_json.get("explanation") if pred else tx.scoring_reason,
            "label":case.disposition if case and case.status=="closed" else None,"case_id":case.id if case else None})
    return rows

@router.get("/cases")
def cases(status:Status|None=None,severity:str|None=None,assignment:str|None=None,start:datetime|None=None,end:datetime|None=None,
          offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=org_id(scope)
    q=select(m.Case,m.Transaction).join(m.Transaction,and_(m.Transaction.organisation_id==org,m.Transaction.id==m.Case.transaction_id)).where(m.Case.organisation_id==org)
    if status:q=q.where(m.Case.status==status)
    if severity:q=q.where(m.Transaction.risk_bucket==severity)
    if assignment=="unassigned":q=q.where(m.Case.reviewer_id.is_(None))
    elif assignment=="assigned":q=q.where(m.Case.reviewer_id.is_not(None))
    elif assignment=="mine":q=q.where(m.Case.reviewer_id==actor(scope))
    elif assignment:raise HTTPException(422,"Unknown assignment filter")
    if (start and start.tzinfo is None) or (end and end.tzinfo is None) or (start and end and start>end):raise HTTPException(422,"Use a valid timezone-aware date range")
    if start:q=q.where(m.Case.created_at>=start)
    if end:q=q.where(m.Case.created_at<end)
    people=dict(db.execute(select(m.User.id,m.User.name).join(m.Membership,m.Membership.user_id==m.User.id)
        .where(m.Membership.organisation_id==org)).all())
    return [{**case_view(c,t),"reviewer_name":people.get(c.reviewer_id)} for c,t in db.execute(q.order_by(m.Case.created_at.desc(),m.Case.id).offset(offset).limit(limit))]

@router.post("/cases",status_code=201)
def open_case(data:OpenCase,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    tx=tx_row(db,org_id(scope),data.transaction_id,True)
    row,duplicate=svc.create_case(db,tx,actor(scope))
    result={**case_view(row,tx),"duplicate":duplicate};db.commit();return result

@router.get("/cases/reviewers")
def reviewers(scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    return [{"id":uid,"name":name} for uid,name in db.execute(select(m.User.id,m.User.name).join(m.Membership,m.Membership.user_id==m.User.id)
        .where(m.Membership.organisation_id==org_id(scope),m.Membership.role=="fraud_analyst",m.Membership.status=="active",m.User.status=="active").order_by(m.User.name,m.User.id))]

@router.get("/cases/{case_id}")
def detail(case_id:UUID,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=org_id(scope);row=svc.case_row(db,org,case_id);tx=tx_row(db,org,row.transaction_id)
    evidence=transaction_detail(row.transaction_id,scope,db)
    evidence["event_time"]=utc(evidence["event_time"])
    events=[{"id":e.id,"kind":e.action,"status":e.status,"actor_id":e.actor_id,"reason":e.reason,
        "disposition":e.disposition,"reviewer_id":e.reviewer_id,"created_at":utc(e.created_at)} for e in db.scalars(
        select(m.CaseStatusEvent).where(m.CaseStatusEvent.organisation_id==org,m.CaseStatusEvent.case_id==row.id))]
    notes=[{"id":n.id,"kind":"note","actor_id":n.author_id,"text":n.text,"created_at":utc(n.created_at)} for n in db.scalars(
        select(m.CaseNote).where(m.CaseNote.organisation_id==org,m.CaseNote.case_id==row.id))]
    if not any(e["kind"]=="opened" for e in events):
        events.append({"id":row.id,"kind":"legacy_opened","actor_id":None,"created_at":utc(row.created_at)})
    names=dict(db.execute(select(m.User.id,m.User.name).join(m.Membership,m.Membership.user_id==m.User.id)
        .where(m.Membership.organisation_id==org)).all())
    timeline=sorted(events+notes,key=lambda e:(e["created_at"],str(e["id"])))
    for e in timeline:
        e["actor_name"]=names.get(e["actor_id"],"System" if e["actor_id"] is None else "Former member")
        e["reviewer_name"]=names.get(e.get("reviewer_id"))
    return {**case_view(row,tx),"reviewer_name":names.get(row.reviewer_id),"allowed_next":allowed(row,scope),
            "evidence":evidence,"timeline":timeline,"notes":notes}

@router.patch("/cases/{case_id}/assign")
def assign(case_id:UUID,data:Assignment,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    row=svc.case_row(db,org_id(scope),case_id,True);svc.assign(db,row,actor(scope),data.reviewer_id);db.commit();return {"ok":True}

@router.post("/cases/{case_id}/notes",status_code=201)
def note(case_id:UUID,data:Note,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    row=svc.case_row(db,org_id(scope),case_id,True);n=svc.add_note(db,row,actor(scope),data.text)
    result={"id":n.id,"created_at":utc(n.created_at)};db.commit();return result

@router.patch("/cases/{case_id}")
@router.patch("/cases/{case_id}/status")
def status_change(case_id:UUID,data:Transition,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    row=svc.case_row(db,org_id(scope),case_id,True);svc.transition(db,row,actor(scope),scope.membership.role,data);db.commit();return {"ok":True}

@router.get("/alerts")
def alerts(unread:bool=False,severity:str|None=None,offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),
           scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=org_id(scope)
    q=select(m.Alert,m.Transaction).join(m.Transaction,and_(m.Transaction.organisation_id==org,m.Transaction.id==m.Alert.transaction_id)).where(m.Alert.organisation_id==org)
    if unread:q=q.where(m.Alert.acknowledged_at.is_(None))
    if severity:q=q.where(m.Alert.severity==severity)
    return [{"id":a.id,"case_id":a.case_id,"transaction_id":a.transaction_id,"severity":a.severity,
        "created_at":utc(a.created_at),"acknowledged_at":utc(a.acknowledged_at),"acknowledged_by":a.acknowledged_by,
        "event_key":t.event_key,"message":"Scoring unavailable; human review required" if a.severity=="review" else "Simulated "+a.severity+" risk transaction",
        "simulated":True} for a,t in db.execute(q.order_by(m.Alert.created_at.desc(),m.Alert.id).offset(offset).limit(limit))]

@router.patch("/alerts/{alert_id}")
@router.patch("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id:UUID,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    row=db.scalar(select(m.Alert).where(m.Alert.organisation_id==org_id(scope),m.Alert.id==alert_id).with_for_update())
    if not row:raise HTTPException(404,"Alert unavailable")
    if row.acknowledged_at is None:
        row.acknowledged_at=now();row.acknowledged_by=actor(scope)
        svc.audit(db,org_id(scope),actor(scope),"alert.acknowledged",row.id)
    result={"id":row.id,"acknowledged_at":utc(row.acknowledged_at)};db.commit();return result
