"""Chronological synthetic-only XGBoost, calibration and anomaly experiment."""
import hashlib,json
from time import perf_counter
import joblib,numpy as np,pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder,StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score,roc_auc_score,precision_score,recall_score,
    f1_score,confusion_matrix,brier_score_loss,log_loss)
from xgboost import XGBClassifier
from machine_learning.training.train import OUT,REPORT,distribution,threshold_for
from machine_learning.features.shared import FEATURE_FIELDS,SCHEMA_HASH

def preprocessing():
    cat=["channel","merchant_category","device_type","location"]
    return ColumnTransformer([("numeric",StandardScaler(),[k for k in FEATURE_FIELDS if k not in cat]),
        ("categorical",OneHotEncoder(handle_unknown="ignore",sparse_output=False),cat)])

def run():
    df=pd.read_csv(OUT/"synthetic_transactions.csv").sort_values("timestamp",kind="stable")
    # 60% train, 5% tuning, 10% calibration, 5% threshold/selection, 20% untouched test.
    bounds=[0]+[int(len(df)*p) for p in (.6,.65,.75,.8)]+[len(df)]
    for i in range(1,5):
        while df.timestamp.iloc[bounds[i]]==df.timestamp.iloc[bounds[i]-1]:bounds[i]+=1
    xs=[df.iloc[a:b][list(FEATURE_FIELDS)] for a,b in zip(bounds,bounds[1:])]
    ys=[df.iloc[a:b].is_fraud.astype(int) for a,b in zip(bounds,bounds[1:])]
    assert all(len(set(y))==2 for y in ys)
    train,tune,cal,valid,test=xs
    yt,yu,yc,yv,ye=ys
    candidates=[]
    for depth in (2,4,6):
        start=perf_counter()
        model=Pipeline([("preprocess",preprocessing()),("model",XGBClassifier(n_estimators=120,
            max_depth=depth,learning_rate=.05,subsample=.85,colsample_bytree=.9,
            scale_pos_weight=float((yt==0).sum()/yt.sum()),random_state=42,n_jobs=2,eval_metric="logloss"))])
        model.fit(train,yt)
        ap=float(average_precision_score(yu,model.predict_proba(tune)[:,1]))
        candidates.append((ap,depth,model,perf_counter()-start))
    _,depth,model,fit_seconds=max(candidates,key=lambda x:x[0])
    def margins(x):
        return model.named_steps["model"].predict(model.named_steps["preprocess"].transform(x),output_margin=True)
    calibrator=LogisticRegression(random_state=42).fit(margins(cal).reshape(-1,1),yc)
    def calibrated(x):
        return calibrator.predict_proba(margins(x).reshape(-1,1))[:,1]
    raw_val=model.predict_proba(valid)[:,1];cv=calibrated(valid)
    # Calibration accepted only if held-out validation Brier and log loss improve.
    valid_cal=bool(brier_score_loss(yv,cv)<brier_score_loss(yv,raw_val) and log_loss(yv,cv)<log_loss(yv,raw_val) and calibrator.coef_[0,0]>0)
    def prob(x):return calibrated(x) if valid_cal else model.predict_proba(x)[:,1]
    vp=prob(valid);threshold=threshold_for(yv,vp)
    ep=prob(test);pred=ep>=threshold
    cm=confusion_matrix(ye,pred,labels=[0,1]).tolist()
    timings=[]
    for i in range(min(100,len(test))):
        start=perf_counter();prob(test.iloc[i:i+1]);timings.append((perf_counter()-start)*1000)
    demo={}
    for cutoff in (31,61,81):
        flags=np.rint(vp*100)>=cutoff
        demo[str(cutoff)]={"recall":float(recall_score(yv,flags,zero_division=0)),"false_positives":int(((yv==0)&flags).sum())}
    artifact=OUT/"xgboost.joblib"
    joblib.dump({"pipeline":model,"calibrator":calibrator if valid_cal else None},artifact)
    anomaly=Pipeline([("preprocess",preprocessing()),("model",IsolationForest(n_estimators=100,random_state=42,n_jobs=2))])
    anomaly.fit(train) # unsupervised, train only
    av=-anomaly.score_samples(valid);ae=-anomaly.score_samples(test)
    threshold_a=float(np.quantile(av,.95))
    anomaly_path=OUT/"isolation_forest.joblib"
    joblib.dump(anomaly,anomaly_path)
    metric={"artifact_sha256":hashlib.sha256(artifact.read_bytes()).hexdigest(),"calibrated":valid_cal,
        "validation_pr_auc":float(average_precision_score(yv,vp)),"threshold_validation_f1":threshold,
        "precision":float(precision_score(ye,pred,zero_division=0)),"recall":float(recall_score(ye,pred,zero_division=0)),
        "f1":float(f1_score(ye,pred,zero_division=0)),"pr_auc":float(average_precision_score(ye,ep)),
        "roc_auc":float(roc_auc_score(ye,ep)),"confusion_matrix":cm,"fit_seconds":fit_seconds,
        "single_row_p50_ms":float(np.percentile(timings,50)),"single_row_p95_ms":float(np.percentile(timings,95)),
        "validation_demo_thresholds":demo,"depth":depth,"tuning_pr_auc":{str(d):p for p,d,_,_ in candidates},
        "calibration":{"validation_brier_before":float(brier_score_loss(yv,raw_val)),"validation_brier_after":float(brier_score_loss(yv,cv)),
        "validation_log_loss_before":float(log_loss(yv,raw_val)),"validation_log_loss_after":float(log_loss(yv,cv)),
        "test_brier":float(brier_score_loss(ye,ep))}}
    result={"schema_hash":SCHEMA_HASH,"split":"chronological 60/5/10/5/20 train/tune/calibrate/select/test",
        "distribution":{k:distribution(y) for k,y in zip(("train","tune","calibration","validation","test"),ys)},
        "models":{"xgboost":metric},"anomaly":{"artifact_sha256":hashlib.sha256(anomaly_path.read_bytes()).hexdigest(),
        "threshold_validation_95th_percentile":threshold_a,"test_flagged":int((ae>=threshold_a).sum()),
        "test_pr_auc":float(average_precision_score(ye,ae)),"test_roc_auc":float(roc_auc_score(ye,ae)),
        "meaning":"negative Isolation Forest score_samples; higher is more unusual, not fraud probability"}}
    (REPORT/"advanced_metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":run()
