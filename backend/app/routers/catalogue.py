"""Additional PRD catalogue entry points sharing the existing role and model controls."""
import hashlib
import io
import time
from uuid import UUID

from fastapi import APIRouter,Depends,HTTPException,Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_roles,tenant_audit
from app.database.session import get_db
from app.models import schema as m
from app.routers.auth import throttle
from app.routers.customer_portal import history
from app.routers.workspaces import lock_org
from app.services import plans,scoring
from app.schemas.transactions import ModelApproval

router=APIRouter(tags=["catalogue"])
staff=require_roles("organisation_admin","fraud_analyst")


@router.get("/predictions/{key}/explanation")
def explanation(key:UUID,scope=Depends(staff),db:Session=Depends(get_db)):
    p=db.scalar(select(m.Prediction).where(m.Prediction.organisation_id==scope.organisation.id,m.Prediction.id==key))
    if not p:
        raise HTTPException(404,"Prediction unavailable")
    detail=p.explanation_json if plans.current(db,scope.organisation).code in plans.PAID else {"explanation":"Baseline simulated score"}
    return {"id":key,"transaction_id":p.transaction_id,"score":p.score,"explanation":detail}


@router.get("/customers/{key}/behaviour")
def behaviour(key:UUID,scope=Depends(staff),db:Session=Depends(get_db)):
    person=db.scalar(select(m.Customer).where(m.Customer.organisation_id==scope.organisation.id,m.Customer.id==key))
    if not person:
        raise HTTPException(404,"Customer unavailable")
    t=m.Transaction
    rows=db.scalars(history(person,t).order_by(t.event_time.desc(),t.id).limit(100))
    return [{"transaction_id":r.id,"event_time":r.event_time,"profile":r.features_json.get("behaviour_profile")} for r in rows]


def fit_baseline():
    import joblib
    import pandas as pd
    from sklearn.metrics import average_precision_score,roc_auc_score,precision_score,recall_score,f1_score,confusion_matrix
    from machine_learning.training.autoencoder import split
    from machine_learning.training.train import fitted_model,distribution,threshold_for
    path=scoring.ARTIFACTS/"synthetic_transactions.csv"
    if not path.is_file() or path.stat().st_size>20000000:
        raise HTTPException(409,"Generate the local synthetic training data first.")
    train,val,test=split(pd.read_csv(path))
    cols=list(scoring.FEATURE_FIELDS)
    cat=["channel","merchant_category","device_type","location"]
    model=fitted_model("logistic_regression",[k for k in cols if k not in cat],cat)
    model.fit(train[cols],train.is_fraud)
    threshold=threshold_for(val.is_fraud,model.predict_proba(val[cols])[:,1])
    start=time.perf_counter()
    prob=model.predict_proba(test[cols])[:,1]
    ms=1000*(time.perf_counter()-start)/len(test)
    y=test.is_fraud
    pred=prob>=threshold
    buf=io.BytesIO()
    joblib.dump(model,buf)
    binary=buf.getvalue()
    sha=hashlib.sha256(binary).hexdigest()
    version="logistic_regression-"+sha[:12]
    target=scoring.ARTIFACTS/(version+".joblib")
    try:
        with target.open("xb") as out:
            out.write(binary)
    except FileExistsError:
        if hashlib.sha256(target.read_bytes()).hexdigest()!=sha:
            raise HTTPException(409,"Candidate checksum mismatch. Check the local artifacts.")
    metrics=dict(artifact_sha256=sha,threshold_validation_f1=threshold,precision=float(precision_score(y,pred,zero_division=0)),
        recall=float(recall_score(y,pred)),f1=float(f1_score(y,pred)),pr_auc=float(average_precision_score(y,prob)),
        roc_auc=float(roc_auc_score(y,prob)),confusion_matrix=confusion_matrix(y,pred).tolist(),
        batch_ms_per_row=ms,distribution={k:distribution(v.is_fraud) for k,v in zip(("train","validation","test"),(train,val,test))})
    return version,metrics


@router.post("/training-runs",status_code=201)
def train(data:ModelApproval,request:Request,scope=Depends(require_roles("organisation_admin")),db:Session=Depends(get_db)):
    org=lock_org(db,scope)
    plans.check(db,org,True)
    throttle(request,"training",3)
    try:
        version,metrics=fit_baseline()
    except (OSError,ValueError,KeyError,TypeError):
        raise HTTPException(409,"Check the local fictional data and schema before training.") from None
    candidate=db.scalar(select(m.ModelVersion).where(m.ModelVersion.organisation_id==org.id,m.ModelVersion.version==version))
    if not candidate:
        candidate=m.ModelVersion(organisation_id=org.id,version=version,schema_hash=scoring.SCHEMA_HASH,
            artefact_ref="machine_learning/data/generated/"+version+".joblib",metrics_json=metrics,state="candidate")
        db.add(candidate)
    run=m.TrainingRun(organisation_id=org.id,dataset_ref="synthetic_transactions.csv",
        config_json={"model":version,"schema_hash":scoring.SCHEMA_HASH,"split":"chronological 60/20/20"},
        metrics_json=metrics,state="completed")
    db.add(run)
    db.flush()
    result={"id":run.id,"version":version,"state":run.state,"metrics":metrics}
    tenant_audit(db,scope,"training.completed",run.id)
    db.commit()
    return result
