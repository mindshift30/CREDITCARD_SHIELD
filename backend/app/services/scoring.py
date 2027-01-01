"""Phase 3 scoring and registry, never send real card/customer identifiers."""
import hashlib,json,math,sys,time,re,shutil
from pathlib import Path
from threading import Lock
from functools import lru_cache
from uuid import UUID
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.models import schema as m

ROOT=Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from machine_learning.features.shared import FEATURE_FIELDS,SCHEMA_HASH,EXTERNAL_FIELDS,EXTERNAL_SCHEMA_HASH,policy

METRICS=ROOT/"machine_learning"/"evaluation"/"synthetic_metrics.json"
ADVANCED=ROOT/"machine_learning"/"evaluation"/"advanced_metrics.json"
ARTIFACTS=ROOT/"machine_learning"/"data"/"generated"
EXTERNAL_VERSION="external-api-candidate"
LOCAL_NAMES=("logistic_regression","random_forest")
TIMEOUT=httpx.Timeout(3.0,connect=2.0)
_contract_cache={}
_lock=Lock()

class ScoringUnavailable(Exception):
    pass

def contract(url):
    """Verify actual request schema and supported categories; bounded cache."""
    base=url.rstrip("/")
    with _lock:
        cached=_contract_cache.get(base)
        if cached:
            ttl=600 if cached[1] is not None else 20
            if time.monotonic()-cached[0]<ttl:
                if cached[1] is None:raise ScoringUnavailable("external_contract_unavailable")
                return cached[1]
    try:
        with httpx.Client(timeout=TIMEOUT,follow_redirects=False) as client:
            r=client.get(base+"/openapi.json");r.raise_for_status();spec=r.json()
            schema=spec["paths"]["/api/score"]["post"]["requestBody"]["content"]["application/json"]["schema"]
            if "$ref" in schema:schema=spec["components"]["schemas"][schema["$ref"].split("/")[-1]]
            if set(schema["properties"])!=set(EXTERNAL_FIELDS):raise ValueError("schema")
            r=client.get(base+"/api/categories");r.raise_for_status();raw=r.json()
            categories=raw.get("categories") if isinstance(raw,dict) else raw
            if not isinstance(categories,list) or not all(isinstance(c,str) for c in categories):raise ValueError("categories")
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        with _lock:_contract_cache[base]=(time.monotonic(),None)
        raise ScoringUnavailable("external_contract_unavailable") from None
    with _lock:_contract_cache[base]=(time.monotonic(),set(categories))
    return set(categories)

def external_score(payload):
    url=get_settings().model_api_url
    if not url:raise ScoringUnavailable("external_not_configured")
    if set(payload)!=set(EXTERNAL_FIELDS):raise ScoringUnavailable("external_schema_mismatch")
    if payload["category"] not in contract(url):raise ScoringUnavailable("external_category_mismatch")
    key=url.rstrip("/")+"/score-failure"
    with _lock:
        if key in _contract_cache and time.monotonic()-_contract_cache[key][0]<20:
            raise ScoringUnavailable("external_scoring_unavailable")
    try:
        with httpx.Client(timeout=TIMEOUT,follow_redirects=False) as client:
            r=client.post(url.rstrip("/")+"/api/score",json=payload)
            r.raise_for_status();data=r.json()
        score=data.get("risk_score")
        if isinstance(score,bool) or not isinstance(score,(int,float)) or not math.isfinite(score) or not 0<=score<=100:
            raise ValueError("score")
        return float(score),{"method":"external_api","score_label":"model score, not a calibrated probability",
            "explanation":"External risk score returned for validated fictional features; feature contributions not supplied."}
    except (httpx.HTTPError,ValueError,TypeError,AttributeError):
        with _lock:_contract_cache[key]=(time.monotonic(),None)
        raise ScoringUnavailable("external_scoring_unavailable") from None

def ensure_registry(db,org_id):
    """Candidates are not active until explicit approval/activation."""
    versions={x.version:x for x in db.scalars(select(m.ModelVersion).where(m.ModelVersion.organisation_id==org_id))}
    if get_settings().model_api_url and EXTERNAL_VERSION not in versions:
        v=m.ModelVersion(organisation_id=org_id,version=EXTERNAL_VERSION,schema_hash=EXTERNAL_SCHEMA_HASH,
                         artefact_ref="env:MODEL_API_URL",metrics_json={},state="candidate")
        db.add(v);versions[v.version]=v
    if METRICS.is_file():
        data=json.loads(METRICS.read_text(encoding="utf-8"))
        if data["schema_hash"]==SCHEMA_HASH:
            for name in LOCAL_NAMES:
                metric=data["models"][name]
                artifact=ARTIFACTS/(name+".joblib")
                if not artifact.is_file():continue
                version=name+"-"+metric["artifact_sha256"][:12]
                if version not in versions:
                    if hashlib.sha256(artifact.read_bytes()).hexdigest()!=metric["artifact_sha256"]:
                        continue
                    immutable=ARTIFACTS/(version+".joblib")
                    if not immutable.exists():shutil.copyfile(artifact,immutable)
                    if hashlib.sha256(immutable.read_bytes()).hexdigest()!=metric["artifact_sha256"]:
                        continue
                    v=m.ModelVersion(organisation_id=org_id,version=version,schema_hash=SCHEMA_HASH,
                        artefact_ref="machine_learning/data/generated/"+immutable.name,metrics_json=metric,state="candidate")
                    db.add(v);versions[version]=v
                    db.add(m.TrainingRun(organisation_id=org_id,dataset_ref="synthetic_transactions.csv",
                        config_json={"model":name,"split":data["split"],"distribution":data["distribution"],"schema_hash":SCHEMA_HASH,"calibrated":False},
                        metrics_json=metric,state="completed"))
    if ADVANCED.is_file():
        data=json.loads(ADVANCED.read_text(encoding="utf-8"))
        if data["schema_hash"]==SCHEMA_HASH:
            metric=data["models"]["xgboost"]
            artifact=ARTIFACTS/"xgboost.joblib"
            version="xgboost-"+metric["artifact_sha256"][:12]
            if version not in versions and artifact.is_file() and hashlib.sha256(artifact.read_bytes()).hexdigest()==metric["artifact_sha256"]:
                immutable=ARTIFACTS/(version+".joblib")
                if not immutable.exists():shutil.copyfile(artifact,immutable)
                if hashlib.sha256(immutable.read_bytes()).hexdigest()==metric["artifact_sha256"]:
                    v=m.ModelVersion(organisation_id=org_id,version=version,schema_hash=SCHEMA_HASH,
                        artefact_ref="machine_learning/data/generated/"+immutable.name,metrics_json=metric,state="candidate")
                    db.add(v);versions[version]=v
                    db.add(m.TrainingRun(organisation_id=org_id,dataset_ref="synthetic_transactions.csv",
                        config_json={"model":"xgboost","split":data["split"],"distribution":data["distribution"],"schema_hash":SCHEMA_HASH,"calibrated":metric["calibrated"]},
                        metrics_json=metric,state="completed"))
    db.flush()
    return list(versions.values())

@lru_cache(maxsize=4)
def load_local(filename,checksum):
    path=ARTIFACTS/filename
    if not re.fullmatch(r"(logistic_regression|random_forest|xgboost)-[0-9a-f]{12}\.joblib",filename) or not path.is_file():
        raise ScoringUnavailable("local_artifact_missing")
    if hashlib.sha256(path.read_bytes()).hexdigest()!=checksum:
        raise ScoringUnavailable("local_artifact_integrity")
    import joblib
    return joblib.load(path)

@lru_cache(maxsize=4)
def shap_explainer(filename,checksum):
    import shap
    artifact=load_local(filename,checksum)
    model=artifact["pipeline"] if isinstance(artifact,dict) else artifact
    estimator=model.named_steps["model"]
    if filename.startswith("logistic_regression"):
        # LinearExplainer uses a zero transformed reference, explicitly identified below.
        import numpy as np
        return shap.LinearExplainer(estimator,np.zeros((2,estimator.coef_.shape[1])))
    return shap.TreeExplainer(estimator)

def shap_contributions(filename,checksum,model,frame,values=None):
    import numpy as np
    pre=model.named_steps["preprocess"]
    if values is None:values=pre.transform(frame)
    if hasattr(values,"toarray"):values=values.toarray()
    explanation=shap_explainer(filename,checksum)(values)
    contrib=np.asarray(explanation.values)
    if contrib.ndim==3:contrib=contrib[0,:,1]
    else:contrib=contrib[0]
    groups={}
    for name,transform,cols in pre.transformers_:
        if name=="numeric":
            for k,v in zip(cols,contrib[pre.output_indices_[name]]):groups[k]=float(v)
        if name=="categorical":
            start=pre.output_indices_[name].start
            for k,cats in zip(cols,transform.categories_):
                groups[k]=float(sum(contrib[start:start+len(cats)]));start+=len(cats)
    if not groups or not all(math.isfinite(v) for v in groups.values()):raise ValueError("Invalid SHAP values")
    unit="probability units before calibration" if filename.startswith("random_forest") else "raw model log-odds before calibration"
    return {"method":"shap","explanation":"Grouped SHAP feature contributions in "+unit+"; association, not causation.",
        "contribution_unit":unit,"contributions":sorted([{"feature":k,"score_delta":round(v,6)} for k,v in groups.items()],key=lambda x:abs(x["score_delta"]),reverse=True)}

@lru_cache(maxsize=2)
def load_anomaly(checksum):
    path=ARTIFACTS/"isolation_forest.joblib"
    if hashlib.sha256(path.read_bytes()).hexdigest()!=checksum:raise ValueError("Anomaly integrity")
    import joblib
    return joblib.load(path)

def single_row(pre, features):
    """Apply this project's fitted StandardScaler + one-hot encoder to one event."""
    import numpy as np
    numeric, categorical = pre.transformers_[:2]
    scale, encoder = numeric[1], categorical[1]
    if (numeric[0] != "numeric" or categorical[0] != "categorical"
            or encoder.drop is not None or encoder.handle_unknown != "ignore"
            or not scale.with_mean or not scale.with_std or len(pre.transformers_) != 2):
        import pandas as pd
        return pre.transform(pd.DataFrame([features], columns=list(FEATURE_FIELDS)))
    raw = np.asarray([features[k] for k in numeric[2]], dtype=float)
    values = (raw - scale.mean_) / scale.scale_
    flags = [levels == features[k] for k, levels in zip(categorical[2], encoder.categories_)]
    return np.concatenate([values, *flags]).reshape(1, -1)


def isolation_value(pipeline, features):
    """Single-sample path length using the pinned sklearn forest's fitted leaf tables."""
    import numpy as np
    forest = pipeline.named_steps["model"]
    values = single_row(pipeline.named_steps["preprocess"], features).astype(np.float32)
    if (forest.max_features != 1.0 or forest.max_samples_ < 3 or not np.isfinite(values).all()
            or not hasattr(forest, "_decision_path_lengths") or not hasattr(forest, "_average_path_length_per_tree")):
        return float(-forest.score_samples(values)[0])
    total = 0.0
    for tree, depths, adjustment in zip(forest.estimators_, forest._decision_path_lengths,
                                        forest._average_path_length_per_tree, strict=True):
        leaf = tree.apply(values, check_input=False)[0]
        total += depths[leaf] + adjustment[leaf] - 1
    n = forest.max_samples_
    normalizer = 2 * (np.log(n - 1) + np.euler_gamma - (n - 1) / n)
    return float(2 ** (-total / (len(forest.estimators_) * normalizer)))


def anomaly_score(features):
    try:
        import pandas as pd
        data=json.loads(ADVANCED.read_text(encoding="utf-8"))
        if data["schema_hash"]!=SCHEMA_HASH or set(features)!=set(FEATURE_FIELDS):raise ValueError()
        metric=data["anomaly"]
        val=isolation_value(load_anomaly(metric["artifact_sha256"]), features)
        if not math.isfinite(val):raise ValueError()
        cutoff=metric["threshold_validation_95th_percentile"]
        return {"score":round(val,6),"unusual":bool(val>=cutoff),"threshold":cutoff,"meaning":metric["meaning"]}
    except Exception:return None

def check_artifact(version):
    if version.schema_hash!=SCHEMA_HASH:raise ScoringUnavailable("local_schema_mismatch")
    try:
        filename=Path(version.artefact_ref).name
        checksum=version.metrics_json["artifact_sha256"]
        if hashlib.sha256((ARTIFACTS/filename).read_bytes()).hexdigest()!=checksum:raise ValueError("integrity")
        load_local(filename,checksum)
    except Exception:raise ScoringUnavailable("local_artifact_unavailable") from None

def local_score(version,features,explain=True):
    if version.schema_hash!=SCHEMA_HASH or set(features)!=set(FEATURE_FIELDS):
        raise ScoringUnavailable("local_schema_mismatch")
    try:
        import pandas as pd
        filename=Path(version.artefact_ref).name;checksum=version.metrics_json["artifact_sha256"]
        artifact=load_local(filename,checksum)
        model=artifact["pipeline"] if isinstance(artifact,dict) else artifact
        frame=pd.DataFrame([features],columns=list(FEATURE_FIELDS))
        calibrator=artifact.get("calibrator") if isinstance(artifact,dict) else None
        def predict(rows):
            if calibrator is not None:
                margin=model.named_steps["model"].predict(model.named_steps["preprocess"].transform(rows),output_margin=True)
                return calibrator.predict_proba(margin.reshape(-1,1))[:,1]*100
            return model.predict_proba(rows)[:,1]*100
        values=None
        if filename.startswith("logistic_regression-") and calibrator is None:
            values=single_row(model.named_steps["preprocess"],features)
            score=float(model.named_steps["model"].predict_proba(values)[0,1]*100)
        else:
            score=float(predict(frame)[0])
        if not math.isfinite(score) or not 0<=score<=100:raise ValueError()
        label="calibrated synthetic fraud probability (demo)" if calibrator is not None else "model score, not a calibrated probability"
        try:
            if not explain:return score,{"score_label":label,"explanation":"Baseline simulated score"}
            result=shap_contributions(filename,checksum,model,frame,values)
            return score,{"score_label":label,**result}
        except Exception:
            pass # Explicit reference perturbation fallback, never masquerades as SHAP.
        pre=model.named_steps["preprocess"]
        references={}
        for name,transform,cols in pre.transformers_:
            if name=="numeric":references.update(zip(cols,map(float,transform.mean_)))
            if name=="categorical":references.update((c,str(cats[0])) for c,cats in zip(cols,transform.categories_))
        rows=[features]+[{**features,k:v} for k,v in references.items()]
        values=predict(pd.DataFrame(rows,columns=list(FEATURE_FIELDS)))
        if not all(math.isfinite(float(v)) and 0<=v<=100 for v in values):
            raise ValueError()
        deltas=[{"feature":k,"score_delta":round(float(values[0]-v),3)} for k,v in zip(references,values[1:])]
        deltas.sort(key=lambda x:abs(x["score_delta"]),reverse=True)
        return float(values[0]),{"method":"reference_perturbation","score_label":label,
            "explanation":"Score change from replacing one feature with its training reference; association, not causation.",
            "contributions":deltas}
    except ScoringUnavailable:raise
    except Exception:raise ScoringUnavailable("local_scoring_unavailable") from None

def approved_baseline(versions):
    return max((v for v in versions if v.state=="approved" and v.version.startswith("logistic_regression-")),
               key=lambda v:v.version,default=None)


def choose_and_score(db,org_id,features,payload):
    try:versions=ensure_registry(db,org_id)
    except (OSError,ValueError,KeyError,TypeError):raise ScoringUnavailable("registry_unavailable") from None
    plan=db.get(m.Plan,db.get(m.Organisation,org_id).plan_id)
    if plan.code in ("free","professional"):
        baseline=approved_baseline(versions)
        if not baseline:raise ScoringUnavailable("no_approved_baseline")
        score,explanation=local_score(baseline,features,explain=plan.code=="professional")
        return baseline,score,explanation
    external=next((v for v in versions if v.version==EXTERNAL_VERSION),None)
    # The project owner explicitly authorised the existing external API for matching
    # synthetic fields. Verify contract before using it and record approval decision.
    if payload is not None and external is not None:
        if external.schema_hash!=EXTERNAL_SCHEMA_HASH:
            raise ScoringUnavailable("external_schema_mismatch")
        if external.state not in ("candidate","approved"):
            raise ScoringUnavailable("external_not_approved")
        if external.state=="candidate":
            if payload["category"] not in contract(get_settings().model_api_url):raise ScoringUnavailable("external_category_mismatch")
            external.state="approved"
            db.add(m.SecurityEvent(user_id=None,action="model.external_demo_approved",target=str(external.id)))
        score,explanation=external_score(payload)
        return external,score,explanation
    active=db.scalar(select(m.ModelActivation).where(m.ModelActivation.organisation_id==org_id)
                     .order_by(m.ModelActivation.activated_at.desc(),m.ModelActivation.id.desc()).limit(1))
    if active:
        # The tenant registry already includes these rows in this locked transaction.
        version=next((v for v in versions if v.id==active.model_version_id
                      and v.organisation_id==org_id and v.state=="approved"),None)
        if version and version.version!=EXTERNAL_VERSION:
            score,explanation=local_score(version,features)
            return version,score,explanation
    raise ScoringUnavailable("no_approved_compatible_model")
