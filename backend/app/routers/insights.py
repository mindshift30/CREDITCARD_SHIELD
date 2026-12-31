"""Phase 5 tenant-scoped analytics over persisted transactions and human cases."""
from datetime import datetime,timezone
from uuid import UUID
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select,func,and_,case,or_
from sqlalchemy.orm import Session
from app.core.permissions import Tenant,require_roles
from app.database.session import get_db
from app.models import schema as m

router=APIRouter(tags=["organisation analytics"])
operator=require_roles("organisation_admin","fraud_analyst")
RISKS=("low","medium","high","critical","unavailable")
FLAGGED=("simulated_hold_review","simulated_block_urgent_review")

def scope_filter(org,start,end,risk,merchant_id):
    q=select(m.Transaction).where(m.Transaction.organisation_id==org)
    if (start and start.tzinfo is None) or (end and end.tzinfo is None) or (start and end and start>end):
        raise HTTPException(422,"Use a valid timezone-aware date range")
    if start:q=q.where(m.Transaction.event_time>=start)
    if end:q=q.where(m.Transaction.event_time<=end)
    if risk:
        if risk not in RISKS:raise HTTPException(422,"Invalid risk bucket")
        q=q.where(m.Transaction.risk_bucket==risk)
    if merchant_id:q=q.where(m.Transaction.merchant_id==merchant_id)
    return q.cte("scoped_events")

def grouped(db,t,group):
    flag=t.c.suggested_action.in_(FLAGGED)
    return db.execute(select(group,func.count().label("total"),func.count().filter(flag).label("flagged")).group_by(group)).all()

def counts(db,t):
    flag=t.c.suggested_action.in_(FLAGGED)
    return db.execute(select(func.count(),func.count().filter(flag),func.count().filter(t.c.risk_bucket=="unavailable")).select_from(t)).one()

def money(db,t):
    flag=t.c.suggested_action.in_(FLAGGED)
    return [{"currency":r[0],"value":str(r[1]),"flagged_value":str(r[2])} for r in db.execute(
        select(t.c.currency,func.sum(t.c.amount),func.coalesce(func.sum(t.c.amount).filter(flag),0)).group_by(t.c.currency).order_by(t.c.currency))]

def case_join(t,org):
    return t.outerjoin(m.Case,and_(m.Case.organisation_id==org,m.Case.transaction_id==t.c.id))

def metrics(db,t,org):
    total,flagged,unavailable=counts(db,t)
    open_cases,confirmed=db.execute(select(func.count(m.Case.id).filter(m.Case.status!="closed"),
        func.count(m.Case.id).filter(and_(m.Case.status=="closed",m.Case.disposition=="confirmed_fraud"))).select_from(case_join(t,org))).one()
    closed=select(m.CaseStatusEvent.case_id,func.max(m.CaseStatusEvent.created_at).label("closed_at")).where(
        m.CaseStatusEvent.organisation_id==org,m.CaseStatusEvent.action=="closed",m.CaseStatusEvent.status=="closed").group_by(m.CaseStatusEvent.case_id).subquery()
    duration,n=db.execute(select(func.avg(func.extract("epoch",closed.c.closed_at-m.Case.created_at)),func.count())
        .select_from(t.join(m.Case,and_(m.Case.organisation_id==org,m.Case.transaction_id==t.c.id)).join(closed,closed.c.case_id==m.Case.id))
        .where(m.Case.status=="closed",closed.c.closed_at>=m.Case.created_at)).one()
    return {"total_transactions":total,"flagged_count":flagged,"unavailable_count":unavailable,"open_cases":open_cases,
            "confirmed_fraud":confirmed,"average_review_seconds":float(duration) if duration is not None else None,
            "reviewed_case_count":n,"amounts":money(db,t)}

def distribution(db,t):
    values={r[0]:r[1] for r in grouped(db,t,t.c.risk_bucket)}
    return [{"risk":k,"count":values.get(k,0)} for k in RISKS]

def trend(db,t):
    day=func.date(func.timezone("UTC",t.c.event_time))
    return [{"date":str(r[0]),"total":r[1],"flagged":r[2]} for r in sorted(grouped(db,t,day),key=lambda r:r[0])]

@router.get("/dashboard")
def dashboard(start:datetime|None=None,end:datetime|None=None,risk:str|None=None,merchant_id:UUID|None=None,
              scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=scope.organisation.id;t=scope_filter(org,start,end,risk,merchant_id)
    merchants=[{"id":i,"name":n} for i,n in db.execute(select(m.Merchant.id,m.Merchant.fictional_ref).where(m.Merchant.organisation_id==org).order_by(m.Merchant.fictional_ref))]
    return {"metrics":metrics(db,t,org),"risks":distribution(db,t),"trend":trend(db,t),"merchants":merchants,"simulated":True}

@router.get("/risk-intelligence")
def risk_intelligence(start:datetime|None=None,end:datetime|None=None,risk:str|None=None,merchant_id:UUID|None=None,
                      scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=scope.organisation.id;t=scope_filter(org,start,end,risk,merchant_id)
    label=case((m.Case.status=="closed",m.Case.disposition),else_="unreviewed")
    comparison=[{"risk":r[0],"label":r[1],"count":r[2]} for r in db.execute(select(t.c.risk_bucket,label,func.count()).select_from(case_join(t,org)).group_by(t.c.risk_bucket,label).order_by(t.c.risk_bucket,label))]
    # One stored prediction per ingested event; select one deterministically if legacy duplicates exist.
    p=select(m.Prediction.transaction_id,m.Prediction.score,m.Prediction.model_version_id,m.Prediction.model_scope_id).where(
        m.Prediction.organisation_id==org).distinct(m.Prediction.transaction_id).order_by(m.Prediction.transaction_id,m.Prediction.id.desc()).subquery()
    scores=[{"risk":r[0],"model":r[1],"count":r[2],"average":float(r[3]),"min":float(r[4]),"max":float(r[5])} for r in db.execute(
        select(t.c.risk_bucket,m.ModelVersion.version,func.count(),func.avg(p.c.score),func.min(p.c.score),func.max(p.c.score))
        .select_from(t.join(p,p.c.transaction_id==t.c.id).join(m.ModelVersion,and_(m.ModelVersion.id==p.c.model_version_id,m.ModelVersion.scope_id==p.c.model_scope_id)))
        .group_by(t.c.risk_bucket,m.ModelVersion.version).order_by(t.c.risk_bucket,m.ModelVersion.version))]
    merchants=[{"id":i,"name":n} for i,n in db.execute(select(m.Merchant.id,m.Merchant.fictional_ref).where(m.Merchant.organisation_id==org).order_by(m.Merchant.fictional_ref))]
    return {"risks":distribution(db,t),"trend":trend(db,t),"comparison":comparison,"scores":scores,"merchants":merchants,"simulated":True}

@router.get("/entity-insights")
def entity_insights(kind:Literal["merchant","device"]="merchant",start:datetime|None=None,end:datetime|None=None,
                    risk:str|None=None,merchant_id:UUID|None=None,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=scope.organisation.id;t=scope_filter(org,start,end,risk,merchant_id)
    cls,key,category=(m.Merchant,t.c.merchant_id,m.Merchant.category) if kind=="merchant" else (m.Device,t.c.device_id,m.Device.device_type)
    source=t.join(cls,and_(cls.organisation_id==org,cls.id==key))
    features=t.c.features_json["features"]
    flag=t.c.suggested_action.in_(FLAGGED)
    # Observed heuristic features only; no claim of actual fraud.
    unusual=or_(t.c.location=="fictional-new",features["recent_count"].as_integer()>=5,features["amount_deviation"].as_float()>=2)
    q=select(cls.id,cls.fictional_ref,category,func.count(),func.count().filter(flag),func.count().filter(unusual),
             func.count().filter(t.c.risk_bucket=="unavailable")).select_from(source).group_by(cls.id,cls.fictional_ref,category).order_by(func.count().desc(),cls.id)
    values={}
    for i,curr,val in db.execute(select(key,t.c.currency,func.sum(t.c.amount)).group_by(key,t.c.currency).order_by(t.c.currency)):
        values.setdefault(i,[]).append({"currency":curr,"value":str(val)})
    return {"kind":kind,"rows":[{"id":r[0],"name":r[1],"type":r[2],"total":r[3],"flagged":r[4],"unusual":r[5],"unavailable":r[6],"amounts":values.get(r[0],[])} for r in db.execute(q)],
            "merchants":[{"id":i,"name":n} for i,n in db.execute(select(m.Merchant.id,m.Merchant.fictional_ref).where(m.Merchant.organisation_id==org).order_by(m.Merchant.fictional_ref))],"simulated":True}
