"""Optional reconstruction error, independent of the transaction decision."""
import hashlib
import json
import math
from functools import lru_cache
from io import BytesIO

from app.services.scoring import ARTIFACTS, METRICS, SCHEMA_HASH, FEATURE_FIELDS

REPORT = METRICS.with_name("autoencoder_metrics.json")
MODEL = ARTIFACTS/"autoencoder.joblib"


def candidate():
    try:
        result=json.loads(REPORT.read_text(encoding="utf8"))
        if (result["schema_hash"]==SCHEMA_HASH and result["schema"]==list(FEATURE_FIELDS)
                and result["artifact_sha256"]==hashlib.sha256(MODEL.read_bytes()).hexdigest()
                and math.isfinite(result["threshold"])):
            return result
    except (OSError,KeyError,TypeError,ValueError):
        pass
    return None


def revision(report):
    return hashlib.sha256(json.dumps(report,sort_keys=True).encode()).hexdigest()


@lru_cache(maxsize=2)
def load(checksum):
    import joblib
    binary=MODEL.read_bytes()
    if hashlib.sha256(binary).hexdigest()!=checksum:
        raise ValueError("Unexpected reconstruction model")
    return joblib.load(BytesIO(binary))


def measure(features,approval):
    if not approval:
        return None
    try:
        import pandas as pd
        from machine_learning.training.autoencoder import errors
        report=candidate()
        if not report or revision(report)!=approval or set(features)!=set(FEATURE_FIELDS):
            return None
        value=float(errors(load(report["artifact_sha256"]),pd.DataFrame([features]))[0])
        if math.isfinite(value):
            return dict(version=report["version"],error=value,threshold=report["threshold"],
                        unusual=value>report["threshold"])
    except Exception:
        # An optional artefact cannot interrupt primary scoring.
        return None
    return None
