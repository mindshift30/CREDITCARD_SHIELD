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
    db.flush()
    return list(versions.values())

@lru_cache(maxsize=4)
def load_local(filename,checksum):
    path=ARTIFACTS/filename
    if not re.fullmatch(r"(logistic_regression|random_forest)-[0-9a-f]{12}\.joblib",filename) or not path.is_file():
        raise ScoringUnavailable("local_artifact_missing")
    if hashlib.sha256(path.read_bytes()).hexdigest()!=checksum:
        raise ScoringUnavailable("local_artifact_integrity")
    import joblib
    return joblib.load(path)

def local_score(version,features):
    if version.schema_hash!=SCHEMA_HASH or set(features)!=set(FEATURE_FIELDS):
        raise ScoringUnavailable("local_schema_mismatch")
    try:
        import pandas as pd
        model=load_local(Path(version.artefact_ref).name,version.metrics_json["artifact_sha256"])
        pre=model.named_steps["preprocess"]
        references={}
        for name,transform,cols in pre.transformers_:
            if name=="numeric":references.update(zip(cols,map(float,transform.mean_)))
            if name=="categorical":references.update((c,str(cats[0])) for c,cats in zip(cols,transform.categories_))
        rows=[features]+[{**features,k:v} for k,v in references.items()]
        values=model.predict_proba(pd.DataFrame(rows,columns=list(FEATURE_FIELDS)))[:,1]*100
        if not all(math.isfinite(float(v)) and 0<=v<=100 for v in values):
            raise ValueError()
        deltas=[{"feature":k,"score_delta":round(float(values[0]-v),3)} for k,v in zip(references,values[1:])]
        deltas.sort(key=lambda x:abs(x["score_delta"]),reverse=True)
        return float(values[0]),{"method":"reference_perturbation","score_label":"model score, not a calibrated probability",
            "explanation":"Score change from replacing one feature with its training reference; association, not causation.",
            "contributions":deltas}
    except ScoringUnavailable:raise
    except Exception:raise ScoringUnavailable("local_scoring_unavailable") from None

def choose_and_score(db,org_id,features,payload):
    try:versions=ensure_registry(db,org_id)
    except (OSError,ValueError,KeyError,TypeError):raise ScoringUnavailable("registry_unavailable") from None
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
        version=db.scalar(select(m.ModelVersion).where(m.ModelVersion.id==active.model_version_id,
            m.ModelVersion.organisation_id==org_id,m.ModelVersion.state=="approved"))
        if version and version.version!=EXTERNAL_VERSION:
            score,explanation=local_score(version,features)
            return version,score,explanation
    raise ScoringUnavailable("no_approved_compatible_model")
