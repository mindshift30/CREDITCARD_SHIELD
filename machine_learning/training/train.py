"""Chronological, independent synthetic and anonymised experiments."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score,roc_auc_score,precision_score,recall_score,
    f1_score,confusion_matrix,precision_recall_curve)
from machine_learning.features.shared import FEATURE_FIELDS,SCHEMA_HASH
from machine_learning.data.generate import main as generate

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"data"/"generated"
REPORT=ROOT/"evaluation"

def fitted_model(kind,numeric,categorical):
    preprocessing=ColumnTransformer([("numeric",StandardScaler(),numeric),
        ("categorical",OneHotEncoder(handle_unknown="ignore"),categorical)])
    estimator=LogisticRegression(class_weight="balanced",max_iter=350,random_state=42,solver="liblinear") if kind=="logistic_regression" else RandomForestClassifier(
        n_estimators=40,max_depth=12,min_samples_leaf=3,class_weight="balanced_subsample",random_state=42,n_jobs=2,max_samples=0.45)
    return Pipeline([("preprocess",preprocessing),("model",estimator)])

def distribution(y):
    return {"rows":int(len(y)),"fraud":int(y.sum()),"legitimate":int(len(y)-y.sum())}

def threshold_for(y,prob):
    p,r,t=precision_recall_curve(y,prob)
    f=2*p[:-1]*r[:-1]/np.maximum(p[:-1]+r[:-1],1e-12)
    return float(t[int(np.argmax(f))])

def run(dataset):
    OUT.mkdir(parents=True,exist_ok=True);REPORT.mkdir(exist_ok=True)
    if dataset=="synthetic":
        generate()
        df=pd.read_csv(OUT/"synthetic_transactions.csv").sort_values("timestamp",kind="stable")
        cols=list(FEATURE_FIELDS);label="is_fraud";date="timestamp"
        categorical=["channel","merchant_category","device_type","location"]
    else:
        path=ROOT/"data"/"raw"/"creditcard.csv"
        if not path.exists():raise FileNotFoundError("machine_learning/data/raw/creditcard.csv")
        df=pd.read_csv(path).sort_values("Time",kind="stable")
        cols=["Time"]+[f"V{i}" for i in range(1,29)]+["Amount"];label="Class";date="Time";categorical=[]
    if df[cols+[label]].isna().any().any() or not set(df[label].unique())<={0,1}:
        raise ValueError("Invalid features or labels")
    x=df[cols];y=df[label].astype(int)
    # Move boundaries past tied timestamps so validation/test never share a timestamp with training.
    n=len(df); a=int(n*.6);b=int(n*.8)
    while a<n and df[date].iloc[a]==df[date].iloc[a-1]:a+=1
    while b<n and df[date].iloc[b]==df[date].iloc[b-1]:b+=1
    assert 0<a<b<n
    splits=[(x.iloc[:a],y.iloc[:a]),(x.iloc[a:b],y.iloc[a:b]),(x.iloc[b:],y.iloc[b:])]
    assert all(len(set(yy))==2 for _,yy in splits)
    numeric=[c for c in cols if c not in categorical]
    result={"experiment":dataset,"schema":cols,"schema_hash":SCHEMA_HASH if dataset=="synthetic" else hashlib.sha256(json.dumps(cols).encode()).hexdigest(),
       "split":"chronological 60/20/20, boundaries adjusted for ties","distribution":{k:distribution(yy) for k,(_,yy) in zip(("train","validation","test"),splits)},
       "calibrated":False,"score_label":"model score, not a calibrated probability","models":{}}
    trainx,trainy=splits[0]; valx,valy=splits[1]; testx,testy=splits[2]
    for name in ("logistic_regression","random_forest"):
        print("Training",dataset,name,flush=True)
        model=fitted_model(name,numeric,categorical)
        start=perf_counter();model.fit(trainx,trainy);fit_seconds=perf_counter()-start
        val=model.predict_proba(valx)[:,1];threshold=threshold_for(valy,val)
        start=perf_counter();prob=model.predict_proba(testx)[:,1];batch_ms=(perf_counter()-start)*1000/len(testx)
        pred=prob>=threshold
        # Single-row timing includes preprocessing, on fixed held-out rows; report p50/p95.
        latency=[]
        for j in range(min(100,len(testx))):
            start=perf_counter();model.predict_proba(testx.iloc[j:j+1]);latency.append((perf_counter()-start)*1000)
        matrix=confusion_matrix(testy,pred,labels=[0,1]).tolist()
        demo={}
        for cutoff in (31,61,81):
            vp=np.rint(val*100)>=cutoff
            vm=confusion_matrix(valy,vp,labels=[0,1]).tolist()
            demo[str(cutoff)]={"recall":float(recall_score(valy,vp,zero_division=0)),"false_positives":vm[0][1]}
        metrics={"validation_pr_auc":float(average_precision_score(valy,val)),"threshold_validation_f1":threshold,
            "precision":float(precision_score(testy,pred,zero_division=0)),"recall":float(recall_score(testy,pred,zero_division=0)),
            "f1":float(f1_score(testy,pred,zero_division=0)),"pr_auc":float(average_precision_score(testy,prob)),
            "roc_auc":float(roc_auc_score(testy,prob)),"confusion_matrix":matrix,"false_positives":matrix[0][1],
            "fit_seconds":fit_seconds,"batch_ms_per_row":batch_ms,"single_row_p50_ms":float(np.percentile(latency,50)),
            "single_row_p95_ms":float(np.percentile(latency,95)),"validation_demo_thresholds":demo}
        result["models"][name]=metrics
        if dataset=="synthetic":
            path=OUT/(name+".joblib")
            joblib.dump(model,path)
            metrics["artifact_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
        print(name,json.dumps({k:metrics[k] for k in ("precision","recall","f1","pr_auc","roc_auc","confusion_matrix","single_row_p95_ms")}),flush=True)
    result["validation_selected_model"]=max(result["models"],key=lambda k:result["models"][k]["validation_pr_auc"])
    (REPORT/(dataset+"_metrics.json")).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Completed",dataset,"distribution",result["distribution"],flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("dataset",choices=["synthetic","anonymised"])
    run(parser.parse_args().dataset)
