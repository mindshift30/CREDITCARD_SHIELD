"""Local evidence-only workflows. Only the existing ML service performs inference."""
import math
from sqlalchemy import select,func
from app.models import schema as m
from app.services import scoring,plans
from app.workers.webhooks import publish
from app.agents.knowledge import references


def monitor(db,org,row,payload):
    features=row.features_json.get("features",{})
    if (not row.id or row.organisation_id!=org or set(features)!=set(scoring.FEATURE_FIELDS)
            or any(not math.isfinite(v) for v in features.values() if isinstance(v,(float,int)))):
        raise scoring.ScoringUnavailable("invalid_feature_contract")
    return scoring.choose_and_score(db,org,features,payload)


def risk_assessment(row,prediction,hits):
    codes=["band_"+row.risk_bucket if prediction else "scoring_unavailable"]
    codes.extend("rule_"+h["action"] for h in hits)
    return dict(recommendation=row.suggested_action,reason_codes=codes)


def notify(db,org,alert,actor,*,targets=None):
    if not alert.id or alert.organisation_id!=org:
        raise ValueError("Alert unavailable")
    # The persisted alert is the in-app notification. Delivery follows the existing outbox.
    publish(db,org,"alert.created",targets=targets,alert_id=str(alert.id),severity=alert.severity,case_id=str(alert.case_id))
    db.add(m.AuditLog(organisation_id=org,actor=actor,action="alert.created",target=str(alert.id)))


def investigation(db,org,case):
    tx=db.scalar(select(m.Transaction).where(m.Transaction.organisation_id==org.id,m.Transaction.id==case.transaction_id))
    pred=db.scalar(select(m.Prediction).where(m.Prediction.organisation_id==org.id,m.Prediction.transaction_id==tx.id))
    notes=db.scalars(select(m.CaseNote.id).where(m.CaseNote.organisation_id==org.id,m.CaseNote.case_id==case.id)).all()
    alerts=db.scalar(select(func.count()).select_from(m.Alert).where(m.Alert.organisation_id==org.id,m.Alert.case_id==case.id))
    hits=tx.features_json.get("rule_reasons",[]) if plans.current(db,org).code in plans.PAID else []
    assessment=risk_assessment(tx,pred,hits)
    missing=[]
    if not pred:missing.append("No stored prediction")
    if not notes:missing.append("No analyst or customer notes")
    if not case.reviewer_id:missing.append("No reviewer assigned")
    refs=references(db,org.id,"case review "+tx.channel)
    timeline=db.scalar(select(func.count()).select_from(m.CaseStatusEvent).where(
        m.CaseStatusEvent.organisation_id==org.id,m.CaseStatusEvent.case_id==case.id))
    score=f"Stored model score {pred.score}/100." if pred else "Scoring unavailable."
    text=(f"Simulated {tx.channel} transaction {tx.id}, {tx.currency} {tx.amount}. "
          f"Case status: {case.status}. {score} Risk band: {tx.risk_bucket}. "
          f"Stored alerts: {alerts}. Notes: {len(notes)}. Matched rules: {len(hits)}. "
          f"Suggested action: {tx.suggested_action}. Human review required.")
    return dict(text=text,timeline_events=timeline,missing=missing,references=refs,transaction_id=str(tx.id),
                checklist=["Compare the transaction with prior activity","Review alerts, notes and applicable policies",
                           "Record evidence before deciding a disposition"],
                uncertainty="A model signal or review flag cannot establish fraud.",**assessment)


def reporting(db,org):
    t,c=m.Transaction,m.Case
    total,unavailable,flagged=db.execute(select(func.count(t.id),
        func.count(t.id).filter(t.scoring_status=="unavailable"),
        func.count(t.id).filter(t.suggested_action.in_(("simulated_hold_review","simulated_block_urgent_review"))))
        .where(t.organisation_id==org.id)).one()
    active=db.scalar(select(func.count()).select_from(c).where(c.organisation_id==org.id,c.status!="closed"))
    return dict(text=f"All recorded simulated transactions: {total}. Hold or urgent review: {flagged}. "
                     f"Unavailable scores: {unavailable}. Open or in-progress cases: {active}.",
                sources=["Transactions · all records","Case queue · excluding closed"],
                uncertainty="These are workspace totals at draft time. Review flags are not fraud labels.")
