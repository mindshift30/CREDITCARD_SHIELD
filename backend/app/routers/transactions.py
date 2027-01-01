import csv,io
from app.services import plans
from app.services.exports import spreadsheet_cell
from datetime import datetime,timedelta
from decimal import Decimal
from uuid import UUID,uuid4
from fastapi import Request,APIRouter,Depends,HTTPException,Query,UploadFile,File,Header
from fastapi.responses import Response
from sqlalchemy import select,and_,or_,func,String
from sqlalchemy.orm import Session
from pydantic import ValidationError
from app.core.permissions import Tenant,tenant_scope,require_roles,tenant_audit
from app.core.security import now,digest
from app.database.session import get_db
from app.models import schema as m
from app.schemas.transactions import Event,Simulate,ModelApproval
from app.services import scoring,transactions as service
from machine_learning.features.shared import EXTERNAL_FIELDS

router=APIRouter(tags=["simulated transactions"])
operator=require_roles("organisation_admin","fraud_analyst")
admin=require_roles("organisation_admin")
MAX_CSV_BYTES=1024*1024
MAX_CSV_ROWS=100
REQUIRED={"event_key","event_time","card_id","merchant_id","device_id","amount","currency","channel","location"}
OPTIONAL=set(EXTERNAL_FIELDS)-{"trans_date_trans_time","category","amt"}

def tenant_id(scope):return scope.organisation.id

@router.post("/transactions/setup")
def setup(scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    service.prepare_catalog(db,tenant_id(scope));db.commit()
    return service.options(db,tenant_id(scope))

@router.get("/transactions/options")
def options(scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    return service.options(db,tenant_id(scope))

@router.post("/transactions/simulate",status_code=201)
def simulate(data:Simulate,scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    rows=[];base=now()
    for i in range(data.count):
        # Scenario is a fictional context, not an assigned fraud label.
        location=data.location if data.scenario=="normal" else "fictional-new" if data.scenario=="unusual" else data.location
        amount=data.amount if data.scenario!="high_value" else min(data.amount*Decimal("5"),Decimal("9999999999999999.99"))
        event=Event(event_key="sim-"+uuid4().hex,event_time=base+timedelta(microseconds=i),
            card_id=data.card_id,merchant_id=data.merchant_id,device_id=data.device_id,amount=amount,
            currency=data.currency,channel=data.channel,location=location,external=data.external)
        row,duplicate=service.ingest_event(db,tenant_id(scope),event,scope.identity.user.id)
        rows.append(service.summary(row,duplicate))
    db.commit()
    return {"simulated":True,"created":len(rows),"transactions":rows}

def key_scope(db,raw):
    if not raw or len(raw)>200 or "." not in raw:raise HTTPException(401,"Invalid ingestion key")
    prefix,secret=raw.split(".",1)
    key=db.scalar(select(m.ApiKey).where(m.ApiKey.prefix==prefix,m.ApiKey.secret_hash==digest(secret),m.ApiKey.revoked_at.is_(None)))
    if not key or key.expires_at<=now() or key.scope.get("ingest") is not True:raise HTTPException(403,"Invalid ingestion key or scope")
    return key

@router.post("/transactions/ingest")
def ingest(request:Request,event:Event,x_api_key:str|None=Header(default=None,alias="X-API-Key"),db:Session=Depends(get_db)):
    from app.routers.auth import throttle
    throttle(request,"ingestion",120)
    key=key_scope(db,x_api_key)
    row,duplicate=service.ingest_event(db,key.organisation_id,event,api_key_id=key.id)
    result=service.summary(row,duplicate);db.commit();return result

def parse_csv(raw):
    if len(raw)>MAX_CSV_BYTES:raise HTTPException(413,"CSV exceeds 1 MB")
    try:
        reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
        columns=reader.fieldnames or []
        if len(columns)!=len(set(columns)) or not REQUIRED<=set(columns) or set(columns)-REQUIRED-OPTIONAL:
            raise HTTPException(422,"CSV needs the fictional ingestion columns; anonymised PCA CSV is not an ingestion file")
        parsed=[];errors=[]
        for number,item in enumerate(reader,2):
            if number>MAX_CSV_ROWS+1:raise HTTPException(413,"CSV exceeds 100 rows")
            try:
                if None in item or any(v is None for v in item.values()):raise ValueError()
                ext={k:item.pop(k) for k in OPTIONAL if k in item and item[k]!=" "}
                ext={k:v for k,v in ext.items() if v.strip()}
                for k in OPTIONAL:item.pop(k,None)
                if ext:item["external"]=ext
                parsed.append((number,Event.model_validate(item)))
            except (ValidationError,ValueError,TypeError):errors.append({"row":number,"reason":"Invalid fields or missing required values"})
        return columns,parsed,errors
    except (UnicodeError,csv.Error):raise HTTPException(422,"Invalid UTF-8 CSV")

async def read_csv(file):
    try:
        if not file.filename or not file.filename.lower().endswith(".csv"):raise HTTPException(422,"Upload a CSV file")
        raw=await file.read(MAX_CSV_BYTES+1)
        return parse_csv(raw)
    finally:await file.close()

def validate_rows(db,org_id,rows,errors):
    seen=set();valid=[];duplicates=[]
    for number,event in rows:
        if event.event_key in seen:
            duplicates.append(number);continue
        seen.add(event.event_key)
        if db.scalar(select(m.Transaction.id).where(m.Transaction.organisation_id==org_id,m.Transaction.event_key==event.event_key)):
            duplicates.append(number);continue
        if not db.scalar(select(m.Card.id).where(m.Card.organisation_id==org_id,m.Card.id==event.card_id,m.Card.status=="active")) or not all(db.scalar(select(cls.id).where(cls.organisation_id==org_id,cls.id==value)) for cls,value in
            ((m.Card,event.card_id),(m.Merchant,event.merchant_id),(m.Device,event.device_id))):
            errors.append({"row":number,"reason":"Fictional reference unavailable"});continue
        valid.append((number,event))
    return valid,duplicates

@router.post("/transactions/import/preview")
async def preview(file:UploadFile=File(...),scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    columns,rows,errors=await read_csv(file)
    valid,dupes=validate_rows(db,tenant_id(scope),rows,errors)
    return {"columns":columns,"valid_rows":len(valid),"duplicate_rows":dupes,"errors":errors,"simulated":True}

@router.post("/transactions/import")
async def import_csv(file:UploadFile=File(...),scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    columns,rows,errors=await read_csv(file)
    valid,dupes=validate_rows(db,tenant_id(scope),rows,errors)
    created=[]
    for number,event in valid:
        try:
            with db.begin_nested():
                row,duplicate=service.ingest_event(db,tenant_id(scope),event,scope.identity.user.id)
                if duplicate:dupes.append(number)
                else:created.append(str(row.id))
        except HTTPException as exc:errors.append({"row":number,"reason":str(exc.detail)})
    db.commit()
    return {"status":"completed","created":len(created),"transaction_ids":created,"duplicate_rows":dupes,"errors":errors,"simulated":True}

def query(scope):
    org_id=tenant_id(scope)
    q=select(m.Transaction,m.Card,m.Merchant).join(m.Card,and_(m.Card.organisation_id==org_id,m.Card.id==m.Transaction.card_id)).join(
        m.Merchant,and_(m.Merchant.organisation_id==org_id,m.Merchant.id==m.Transaction.merchant_id)).where(m.Transaction.organisation_id==org_id)
    if scope.membership.role=="customer":
        q=q.join(m.Customer,and_(m.Customer.organisation_id==org_id,m.Customer.id==m.Card.customer_id)).where(m.Customer.user_id==scope.identity.user.id)
    elif scope.membership.role not in ("organisation_admin","fraud_analyst"):raise HTTPException(403,"Role not permitted")
    return q

def filters(q,search,risk,decision,start,end,min_amount,max_amount,scope,merchant_id=None,device_id=None,flagged=False,case_state=None,disposition=None,currency=None,unusual=False):
    if scope.membership.role=="customer" and (risk or case_state or disposition or unusual or flagged or merchant_id or device_id):
        raise HTTPException(403,"Staff filters unavailable")
    if merchant_id:q=q.where(m.Transaction.merchant_id==merchant_id)
    if device_id:q=q.where(m.Transaction.device_id==device_id)
    if currency:q=q.where(m.Transaction.currency==currency)
    if unusual:
        f=m.Transaction.features_json["features"]
        q=q.where(or_(m.Transaction.location=="fictional-new",f["recent_count"].as_integer()>=5,f["amount_deviation"].as_float()>=2))
    if flagged:q=q.where(m.Transaction.suggested_action.in_(("simulated_hold_review","simulated_block_urgent_review")))
    if case_state or disposition:
        if scope.membership.role not in ("organisation_admin","fraud_analyst"):raise HTTPException(403,"Role not permitted")
        q=q.outerjoin(m.Case,and_(m.Case.organisation_id==tenant_id(scope),m.Case.transaction_id==m.Transaction.id))
        if case_state=="active":q=q.where(m.Case.status!="closed")
        elif case_state:q=q.where(m.Case.status==case_state)
        if disposition=="unreviewed":q=q.where(m.Case.disposition.is_(None))
        elif disposition:q=q.where(m.Case.status=="closed",m.Case.disposition==disposition)
    if search:q=q.where(or_(m.Transaction.event_key.ilike("%"+search+"%"),m.Transaction.id.cast(String).ilike("%"+search+"%"),(m.Card.last_four if scope.membership.role=="customer" else m.Card.token).ilike("%"+search+"%"),m.Merchant.fictional_ref.ilike("%"+search+"%")))
    if risk:q=q.where(m.Transaction.risk_bucket==risk)
    if decision:q=q.where(m.Transaction.suggested_action==decision)
    if start and start.tzinfo is None or end and end.tzinfo is None:raise HTTPException(422,"Use timezone-aware date filters")
    if start:q=q.where(m.Transaction.event_time>=start)
    if end:q=q.where(m.Transaction.event_time<=end)
    if min_amount is not None:q=q.where(m.Transaction.amount>=min_amount)
    if max_amount is not None:q=q.where(m.Transaction.amount<=max_amount)
    return q

def row_view(row,card,merchant,scope):
    if scope.membership.role=="customer":
        return {"id":row.id,"event_key":row.event_key,"amount":str(row.amount),"currency":row.currency,
                "event_time":row.event_time,"channel":row.channel,"location":row.location,
                "card_last_four":card.last_four,"merchant":merchant.fictional_ref,
                "suggested_action":row.suggested_action,"simulated":True}
    return {**service.summary(row),"card_last_four":card.last_four,"merchant":merchant.fictional_ref}

@router.get("/me/transactions",dependencies=[Depends(require_roles("customer"))])
@router.get("/transactions")
def list_transactions(search:str=Query("",max_length=100),risk:str|None=None,decision:str|None=None,
    start:datetime|None=None,end:datetime|None=None,min_amount:Decimal|None=None,max_amount:Decimal|None=None,
    offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),merchant_id:UUID|None=None,device_id:UUID|None=None,
    flagged:bool=False,case_state:str|None=None,disposition:str|None=None,currency:str|None=None,unusual:bool=False,scope:Tenant=Depends(tenant_scope),db:Session=Depends(get_db)):
    q=filters(query(scope),search,risk,decision,start,end,min_amount,max_amount,scope,merchant_id,device_id,flagged,case_state,disposition,currency,unusual)
    return [row_view(*r,scope) for r in db.execute(q.order_by(m.Transaction.event_time.desc(),m.Transaction.id).offset(offset).limit(limit)).all()]

@router.get("/transactions/export")
def export_transactions(search:str=Query("",max_length=100),risk:str|None=None,decision:str|None=None,
    start:datetime|None=None,end:datetime|None=None,min_amount:Decimal|None=None,max_amount:Decimal|None=None,
    merchant_id:UUID|None=None,device_id:UUID|None=None,flagged:bool=False,case_state:str|None=None,disposition:str|None=None,currency:str|None=None,unusual:bool=False,
    scope:Tenant=Depends(tenant_scope),db:Session=Depends(get_db)):
    q=filters(query(scope),search,risk,decision,start,end,min_amount,max_amount,scope,merchant_id,device_id,flagged,case_state,disposition,currency,unusual)
    buf=io.StringIO();writer=csv.writer(buf)
    staff=scope.membership.role!="customer"
    writer.writerow(["id","event_key","timestamp","amount","currency","last_four","merchant",*(["risk"] if staff else []),"decision","simulated"])
    for row,card,merchant in db.execute(q.order_by(m.Transaction.event_time.desc()).limit(1000)):
        writer.writerow(map(spreadsheet_cell,[row.id,row.event_key,row.event_time.isoformat(),str(row.amount),row.currency,card.last_four,
                         merchant.fictional_ref,*([row.risk_bucket] if staff else []),row.suggested_action,"true"]))
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=simulated-transactions.csv"})

@router.get("/transactions/{transaction_id}")
def details(transaction_id:UUID,scope:Tenant=Depends(tenant_scope),db:Session=Depends(get_db)):
    found=db.execute(query(scope).where(m.Transaction.id==transaction_id)).first()
    if not found:raise HTTPException(404,"Transaction unavailable")
    row,card,merchant=found;org_id=tenant_id(scope)
    result=row_view(row,card,merchant,scope)
    # Customers get only their own simulated transaction/outcome, not internal fraud evidence.
    if scope.membership.role=="customer":return result
    pred=db.execute(select(m.Prediction,m.ModelVersion).join(m.ModelVersion,m.ModelVersion.id==m.Prediction.model_version_id)
        .where(m.Prediction.organisation_id==org_id,m.Prediction.transaction_id==row.id,m.ModelVersion.organisation_id==org_id)).first()
    cases=db.scalars(select(m.Case.id).where(m.Case.organisation_id==org_id,m.Case.transaction_id==row.id)).all()
    hits=db.execute(select(m.Rule.id,m.Rule.name,m.Rule.version,m.Rule.definition).join(m.RuleHit,and_(m.RuleHit.organisation_id==org_id,m.RuleHit.rule_id==m.Rule.id))
        .where(m.Rule.organisation_id==org_id,m.RuleHit.transaction_id==row.id)).all()
    if plans.current(db,scope.organisation).code==plans.ENTERPRISE:
        result["reconstruction"]=row.features_json.get("reconstruction")
    result["assessment"]=row.features_json.get("assessment")
    result.update(features=row.features_json.get("features",{}),behaviour_profile=row.features_json.get("behaviour_profile"),anomaly=row.features_json.get("anomaly"),prediction=None if not pred else {"id":pred[0].id,"score":float(pred[0].score),"model_version":pred[1].version,"explanation":pred[0].explanation_json},
        case_ids=cases,rule_hits=[{"id":i,"name":n,"version":v,"action":d.get("action"),"reason":"All configured fictional conditions matched"} for i,n,v,d in hits])
    if plans.current(db,scope.organisation).code not in plans.PAID:
        result["assessment"]=None
        result["rule_hits"]=[]
        result["anomaly"]=None
        if result["prediction"]:
            result["prediction"]["explanation"]={"explanation":"Baseline simulated score"}
    return result

def model_view(v,active):
    return {"id":v.id,"version":v.version,"schema_hash":v.schema_hash,"state":v.state,"metrics":v.metrics_json,"active":v.id==active}

@router.get("/models")
def models(scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org_id=tenant_id(scope)
    active=db.scalar(select(m.ModelActivation.model_version_id).where(m.ModelActivation.organisation_id==org_id).order_by(m.ModelActivation.activated_at.desc(),m.ModelActivation.id.desc()).limit(1))
    versions=db.scalars(select(m.ModelVersion).where(m.ModelVersion.organisation_id==org_id).order_by(m.ModelVersion.version)).all()
    if plans.current(db,scope.organisation).code!=plans.ENTERPRISE:
        baseline=scoring.approved_baseline(versions)
        active=baseline.id if baseline else None
    return [model_view(v,active) for v in versions]

@router.post("/models/sync")
def sync(scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    service.lock_org(db,tenant_id(scope));scoring.ensure_registry(db,tenant_id(scope));db.commit();return {"ok":True}

@router.post("/models/{model_id}/approve")
def approve(model_id:UUID,data:ModelApproval,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    org=service.lock_org(db,tenant_id(scope))
    v=db.scalar(select(m.ModelVersion).where(m.ModelVersion.organisation_id==tenant_id(scope),m.ModelVersion.id==model_id))
    if not v:raise HTTPException(404,"Model unavailable")
    if not v.version.startswith("logistic_regression-"):plans.check(db,org,True)
    if v.version==scoring.EXTERNAL_VERSION:
        try:scoring.contract(scoring.get_settings().model_api_url or "")
        except scoring.ScoringUnavailable:raise HTTPException(503,"External contract unavailable")
    else:
        try:scoring.check_artifact(v)
        except scoring.ScoringUnavailable:raise HTTPException(409,"Model has no compatible evaluated artifact")
    v.state="approved";tenant_audit(db,scope,"model.approved",v.id);db.commit();return {"ok":True}

@router.post("/models/{model_id}/activate")
def activate(model_id:UUID,data:ModelApproval,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    plans.check(db,service.lock_org(db,tenant_id(scope)),True)
    v=db.scalar(select(m.ModelVersion).where(m.ModelVersion.organisation_id==tenant_id(scope),m.ModelVersion.id==model_id,m.ModelVersion.state=="approved"))
    if not v:raise HTTPException(404,"Approved model unavailable")
    if v.version==scoring.EXTERNAL_VERSION:
        try:scoring.contract(scoring.get_settings().model_api_url or "")
        except scoring.ScoringUnavailable:raise HTTPException(503,"External contract unavailable")
    else:
        try:scoring.check_artifact(v)
        except scoring.ScoringUnavailable:raise HTTPException(409,"Model artifact unavailable")
    current=db.scalar(select(m.ModelActivation.model_version_id).where(m.ModelActivation.organisation_id==tenant_id(scope))
        .order_by(m.ModelActivation.activated_at.desc(),m.ModelActivation.id.desc()).limit(1))
    if current==v.id:return {"ok":True}
    db.add(m.ModelActivation(organisation_id=tenant_id(scope),model_version_id=v.id,model_scope_id=tenant_id(scope),activated_by=scope.identity.user.id,activated_at=now()))
    tenant_audit(db,scope,"model.activated",v.id);db.commit();return {"ok":True}


@router.get("/models/activations")
def activation_history(scope:Tenant=Depends(operator),db:Session=Depends(get_db)):
    org=tenant_id(scope)
    rows=db.execute(select(m.ModelActivation,m.ModelVersion).join(m.ModelVersion,
        and_(m.ModelVersion.organisation_id==org,m.ModelVersion.id==m.ModelActivation.model_version_id))
        .where(m.ModelActivation.organisation_id==org).order_by(m.ModelActivation.activated_at.desc(),m.ModelActivation.id.desc()).limit(100))
    return [{"id":a.id,"model_id":v.id,"version":v.version,"activated_at":a.activated_at} for a,v in rows]

@router.post("/models/rollback")
def rollback(data:ModelApproval,scope:Tenant=Depends(admin),db:Session=Depends(get_db)):
    org=tenant_id(scope);plans.check(db,service.lock_org(db,org),True)
    current=db.scalar(select(m.ModelActivation).where(m.ModelActivation.organisation_id==org)
        .order_by(m.ModelActivation.activated_at.desc(),m.ModelActivation.id.desc()).limit(1))
    if not current:raise HTTPException(409,"No active model to roll back")
    prior=db.scalar(select(m.ModelVersion).join(m.ModelActivation,and_(m.ModelActivation.organisation_id==org,
        m.ModelActivation.model_version_id==m.ModelVersion.id)).where(m.ModelVersion.organisation_id==org,
        m.ModelVersion.state=="approved",m.ModelVersion.id!=current.model_version_id)
        .order_by(m.ModelActivation.activated_at.desc(),m.ModelActivation.id.desc()).limit(1))
    if not prior:raise HTTPException(409,"No previous approved activation")
    if prior.version==scoring.EXTERNAL_VERSION:
        try:scoring.contract(scoring.get_settings().model_api_url or "")
        except scoring.ScoringUnavailable:raise HTTPException(503,"External contract unavailable")
    else:
        try:scoring.check_artifact(prior)
        except scoring.ScoringUnavailable:raise HTTPException(409,"Previous artifact unavailable")
    db.add(m.ModelActivation(organisation_id=org,model_version_id=prior.id,model_scope_id=org,activated_by=scope.identity.user.id,activated_at=now()))
    tenant_audit(db,scope,"model.rolled_back",prior.id);db.commit();return {"ok":True,"model_id":prior.id}
