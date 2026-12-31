from datetime import timedelta
from hashlib import sha256
from uuid import uuid4
from sqlalchemy import select
from fastapi import HTTPException
from app.models import schema as m
from app.core.security import now
from app.services import scoring, investigations, rules
from machine_learning.features.shared import extract_features,policy,CATEGORIES,DEVICES,EXTERNAL_FIELDS

def lock_org(db,org_id):
    row=db.scalar(select(m.Organisation).where(m.Organisation.id==org_id,m.Organisation.status=="active").with_for_update())
    if not row:raise HTTPException(404,"Workspace unavailable")
    return row

def prepare_catalog(db,org_id):
    lock_org(db,org_id)
    for c in CATEGORIES:
        ref="fictional-"+c
        if not db.scalar(select(m.Merchant.id).where(m.Merchant.organisation_id==org_id,m.Merchant.fictional_ref==ref)):
            db.add(m.Merchant(organisation_id=org_id,fictional_ref=ref,category=c))
    for c in DEVICES:
        ref="fictional-"+c
        if not db.scalar(select(m.Device.id).where(m.Device.organisation_id==org_id,m.Device.fictional_ref==ref)):
            db.add(m.Device(organisation_id=org_id,fictional_ref=ref,device_type=c))
    if not db.scalar(select(m.Card.id).where(m.Card.organisation_id==org_id)):
        customer=m.Customer(organisation_id=org_id,user_id=None,display_name="Fictional simulator customer",synthetic_ref="simulator-customer")
        db.add(customer);db.flush()
        db.add(m.Card(organisation_id=org_id,customer_id=customer.id,token="synthetic-"+uuid4().hex,last_four="0001",status="active"))
    scoring.ensure_registry(db,org_id)
    db.flush()

def options(db,org_id):
    return {"cards":[{"id":c.id,"last_four":c.last_four,"token":c.token} for c in db.scalars(
        select(m.Card).where(m.Card.organisation_id==org_id,m.Card.status=="active").order_by(m.Card.token))],
        "merchants":[{"id":r.id,"name":r.fictional_ref,"category":r.category} for r in db.scalars(
        select(m.Merchant).where(m.Merchant.organisation_id==org_id).order_by(m.Merchant.fictional_ref))],
        "devices":[{"id":r.id,"name":r.fictional_ref,"type":r.device_type} for r in db.scalars(
        select(m.Device).where(m.Device.organisation_id==org_id).order_by(m.Device.fictional_ref))]}

def ingest_event(db,org_id,event,actor=None,api_key_id=None):
    org=lock_org(db,org_id)
    if api_key_id:
        key=db.scalar(select(m.ApiKey).where(m.ApiKey.id==api_key_id,m.ApiKey.organisation_id==org_id,m.ApiKey.revoked_at.is_(None)))
        if not key or key.scope.get("ingest") is not True:raise HTTPException(403,"API key unavailable")
    fingerprint=sha256(event.model_dump_json().encode()).hexdigest()
    existing=db.scalar(select(m.Transaction).where(m.Transaction.organisation_id==org_id,m.Transaction.event_key==event.event_key))
    if existing:
        if existing.features_json.get("event_fingerprint")!=fingerprint:raise HTTPException(409,"Event key conflicts with a different event")
        return existing,True
    card=db.scalar(select(m.Card).where(m.Card.organisation_id==org_id,m.Card.id==event.card_id,m.Card.status=="active"))
    merchant=db.scalar(select(m.Merchant).where(m.Merchant.organisation_id==org_id,m.Merchant.id==event.merchant_id))
    device=db.scalar(select(m.Device).where(m.Device.organisation_id==org_id,m.Device.id==event.device_id))
    if not card or not merchant or not device:raise HTTPException(404,"Fictional card, merchant or device unavailable")
    plan=db.get(m.Plan,org.plan_id)
    limit=plan.limits.get("events_per_month",1000)
    if not isinstance(limit,int) or isinstance(limit,bool) or limit<0:raise HTTPException(503,"Invalid quota configuration")
    month=now().strftime("%Y-%m")
    usage=db.scalar(select(m.UsageCounter).where(m.UsageCounter.organisation_id==org_id,m.UsageCounter.month==month))
    if usage is None:
        usage=m.UsageCounter(organisation_id=org_id,month=month,event_count=0);db.add(usage);db.flush()
    if usage.event_count>=limit:raise HTTPException(429,"Simulated event quota exhausted")
    history=db.execute(select(m.Transaction.event_time,m.Transaction.amount).where(m.Transaction.organisation_id==org_id,
        m.Transaction.card_id==card.id,m.Transaction.currency==event.currency,m.Transaction.event_time<event.event_time).order_by(m.Transaction.event_time.desc()).limit(20)).all()
    features=extract_features(event.amount,event.event_time,event.channel,merchant.category,device.device_type,event.location,history)
    profile={"prior_events":len(history),"currency":event.currency,
        "mean_amount":round(sum(float(a) for _,a in history)/len(history),2) if history else None,
        "last_event_at":history[0][0].isoformat() if history else None,
        "recent_count":features["recent_count"],"amount_deviation":features["amount_deviation"],
        "window":"20 previous same-card, same-currency events strictly before event time"}
    anomaly=scoring.anomaly_score(features)
    payload=None
    if event.external:
        payload={"trans_date_trans_time":event.event_time.strftime("%Y-%m-%d %H:%M:%S"),"category":merchant.category,
                 "amt":float(event.amount),**event.external.model_dump()}
        assert set(payload)==set(EXTERNAL_FIELDS)
    row=m.Transaction(organisation_id=org_id,card_id=card.id,merchant_id=merchant.id,device_id=device.id,
        amount=event.amount,currency=event.currency,event_time=event.event_time,event_key=event.event_key,
        channel=event.channel,location=event.location,features_json={"features":features,"event_fingerprint":fingerprint,"behaviour_profile":profile,"anomaly":anomaly},
        scoring_status="unavailable",risk_bucket="unavailable",suggested_action="simulated_review")
    db.add(row);db.flush()
    prediction=None
    try:
        version,score,explanation=scoring.choose_and_score(db,org_id,features,payload)
        bucket,action=policy(score)
        if bucket=="unavailable":raise scoring.ScoringUnavailable("invalid_score")
        row.scoring_status="scored";row.risk_bucket=bucket;row.suggested_action=action
        prediction=m.Prediction(organisation_id=org_id,transaction_id=row.id,model_version_id=version.id,
            model_scope_id=org_id,score=round(score,4),anomaly_score=anomaly["score"] if anomaly else None,
            explanation_json=explanation,suggested_action=action)
        db.add(prediction)
    except scoring.ScoringUnavailable as e:
        row.scoring_reason=str(e)
    hits=rules.apply(db,org_id,row,features)
    if hits:
        row.features_json={**row.features_json,"rule_reasons":hits}
        if prediction:
            prediction.suggested_action=row.suggested_action
            prediction.explanation_json={**prediction.explanation_json,"rule_reasons":hits}
    if row.risk_bucket in ("high","critical","unavailable"):
        case,_=investigations.create_case(db,row,actor,automatic=True)
        alert=m.Alert(organisation_id=org_id,transaction_id=row.id,case_id=case.id,created_at=now(),
            severity="critical" if row.risk_bucket=="critical" else "high" if row.risk_bucket=="high" else "review")
        db.add(alert);db.flush()
        investigations.audit(db,org_id,actor,"alert.created",alert.id)
    usage.event_count+=1
    db.add(m.AuditLog(organisation_id=org_id,actor=actor,action="transaction.simulated_ingested",target=str(row.id)))
    db.flush()
    return row,False

def summary(row,duplicate=False):
    return {"id":row.id,"event_key":row.event_key,"amount":str(row.amount),"currency":row.currency,
        "event_time":row.event_time,"channel":row.channel,"location":row.location,"risk_bucket":row.risk_bucket,
        "scoring_status":row.scoring_status,"scoring_reason":row.scoring_reason,"suggested_action":row.suggested_action,
        "duplicate":duplicate,"simulated":True}
