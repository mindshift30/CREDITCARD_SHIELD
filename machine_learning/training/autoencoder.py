"""Offline synthetic reconstruction experiment. Never activates a risk classifier."""
import hashlib
import json
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from threadpoolctl import threadpool_limits

from machine_learning.features.shared import FEATURE_FIELDS, SCHEMA_HASH
from machine_learning.training.train import OUT, REPORT, distribution


def split(frame):
    frame = frame.copy()
    frame["timestamp"] = pd.to_datetime(frame.timestamp, utc=True)
    frame = frame.sort_values("timestamp", kind="stable")
    if frame[list(FEATURE_FIELDS)+["timestamp","is_fraud"]].isna().any().any() or not frame.is_fraud.isin([0,1]).all():
        raise ValueError("Invalid synthetic labels or features")
    n = len(frame)
    def boundary(i):
        while i<n and frame.timestamp.iloc[i] == frame.timestamp.iloc[i-1]:
            i += 1
        return i
    a,b = boundary(n*3//5),boundary(n*4//5)
    if not 0<a<b<n:
        raise ValueError("Insufficient chronological history")
    return frame.iloc[:a],frame.iloc[a:b],frame.iloc[b:]


def fit(train):
    legitimate = train.loc[train.is_fraud==0,list(FEATURE_FIELDS)]
    categories = ["channel","merchant_category","device_type","location"]
    prep = ColumnTransformer([("scale",StandardScaler(),[k for k in FEATURE_FIELDS if k not in categories]),
                              ("category",OneHotEncoder(handle_unknown="ignore",sparse_output=False),categories)])
    x = prep.fit_transform(legitimate)
    model = MLPRegressor(hidden_layer_sizes=(12,4,12),activation="relu",random_state=42,
                         max_iter=180,learning_rate_init=.003,n_iter_no_change=10)
    model.fit(x,x)
    return prep,model


def errors(pair,frame):
    prep,model=pair
    x=prep.transform(frame[list(FEATURE_FIELDS)])
    return np.mean(np.square(model.predict(x)-x),axis=1)


def run():
    train,val,test=split(pd.read_csv(OUT/"synthetic_transactions.csv"))
    with threadpool_limits(limits=1):
        pair=fit(train)
        threshold=float(np.quantile(errors(pair,val[val.is_fraud==0]),.95))
        values=errors(pair,test)
        y=test.is_fraud
        flags=values>threshold
        times=[]
        for i in range(min(100,len(test))):
            start=perf_counter()
            errors(pair,test.iloc[i:i+1])
            times.append((perf_counter()-start)*1000)
    path=OUT/"autoencoder.joblib"
    joblib.dump(pair,path)
    checksum=hashlib.sha256(path.read_bytes()).hexdigest()
    matrix=confusion_matrix(y,flags,labels=[0,1]).tolist()
    result=dict(version="ae-"+checksum[:12],artifact_sha256=checksum,schema_hash=SCHEMA_HASH,
        schema=list(FEATURE_FIELDS),split="Chronological 60/20/20 with ties kept together",
        distribution={name:distribution(part.is_fraud) for name,part in zip(["train","validation","test"],[train,val,test])},
        fit_rows=int((train.is_fraud==0).sum()),threshold=threshold,threshold_method="95th percentile of legitimate validation MSE",
        precision=float(precision_score(y,flags,zero_division=0)),recall=float(recall_score(y,flags)),
        f1=float(f1_score(y,flags)),pr_auc=float(average_precision_score(y,values)),roc_auc=float(roc_auc_score(y,values)),
        false_positives=matrix[0][1],confusion_matrix=matrix,single_row_p95_ms=float(np.percentile(times,95)))
    (REPORT/"autoencoder_metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(result))


if __name__=="__main__":
    run()
