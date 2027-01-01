"""Tenant-scoped case creation and human lifecycle. All writes are transactional."""
from fastapi import HTTPException
from sqlalchemy import select
from app.core.security import now
from app.workers.webhooks import publish
from app.models import schema as m

NEXT = {"open": ("investigating",), "investigating": ("pending_review","closed"),
        "pending_review": ("investigating","closed"), "closed": ("investigating",)}

def audit(db, org, actor, action, target):
    db.add(m.AuditLog(organisation_id=org,actor=actor,action=action,target=str(target),timestamp=now()))

def timeline(db, row, actor, action, reason=None, reviewer_id=None, *, targets=None):
    publish(db,row.organisation_id,"case.updated",targets=targets,case_id=str(row.id),status=row.status)
    db.add(m.CaseStatusEvent(organisation_id=row.organisation_id,case_id=row.id,actor_id=actor,
        status=row.status,action=action,reason=reason,disposition=row.disposition,
        reviewer_id=reviewer_id,created_at=now()))

def create_case(db, tx, actor=None, automatic=False, disputed=False, *, targets=None):
    # Serialise automatic/manual creation on the same transaction. UNIQUE is the final guard.
    org=tx.organisation_id
    # Only ingestion uses automatic=True, immediately after inserting a fresh UUID.
    # No other transaction can see that uncommitted row or have linked alerts yet.
    if not automatic:
        db.scalar(select(m.Transaction.id).where(m.Transaction.organisation_id==org,m.Transaction.id==tx.id).with_for_update())
        row=db.scalar(select(m.Case).where(m.Case.organisation_id==org,m.Case.transaction_id==tx.id))
        if row:return row,True
    row=m.Case(organisation_id=org,transaction_id=tx.id,status="open",
        priority="urgent" if tx.risk_bucket=="critical" else "normal",created_at=now())
    db.add(row);db.flush([row])
    timeline(db,row,actor,"opened", "Automatic simulated risk review" if automatic else "Customer dispute" if disputed else "Opened by investigator",targets=targets)
    audit(db,org,actor,"case.created",row.id)
    if automatic:return row,False
    # Link any pre-existing unlinked alerts for this exact transaction.
    for alert in db.scalars(select(m.Alert).where(m.Alert.organisation_id==org,m.Alert.transaction_id==tx.id,m.Alert.case_id.is_(None))):
        alert.case_id=row.id
    return row,False

def case_row(db,org,case_id,lock=False):
    q=select(m.Case).where(m.Case.organisation_id==org,m.Case.id==case_id)
    row=db.scalar(q.with_for_update() if lock else q)
    if not row:raise HTTPException(404,"Case unavailable")
    return row

def assign(db,row,actor,reviewer):
    if row.status=="closed":raise HTTPException(409,"Closed cases cannot be assigned")
    membership=db.scalar(select(m.Membership).join(m.User,m.User.id==m.Membership.user_id)
        .where(m.Membership.organisation_id==row.organisation_id,m.Membership.user_id==reviewer,
        m.Membership.role=="fraud_analyst",m.Membership.status=="active",m.User.status=="active"))
    if not membership:raise HTTPException(404,"Active fraud analyst unavailable")
    if row.reviewer_id==reviewer:return
    row.reviewer_id=reviewer
    timeline(db,row,actor,"assigned",reviewer_id=reviewer)
    audit(db,row.organisation_id,actor,"case.assigned",row.id)

def add_note(db,row,actor,text):
    if row.status=="closed":raise HTTPException(409,"Reopen case before adding evidence")
    note=m.CaseNote(organisation_id=row.organisation_id,case_id=row.id,author_id=actor,text=text,created_at=now())
    db.add(note);db.flush()
    publish(db,row.organisation_id,"case.updated",case_id=str(row.id),status=row.status)
    audit(db,row.organisation_id,actor,"case.note_added",row.id)
    return note

def transition(db,row,actor,role,data):
    target=data.status
    if target not in NEXT[row.status]:raise HTTPException(409,"Invalid case state transition")
    if row.status=="closed":
        if role!="organisation_admin":raise HTTPException(403,"Only an organisation administrator can reopen")
        if not data.reason or data.disposition:raise HTTPException(422,"Reopening needs a reason and no disposition")
    elif target=="closed":
        if not data.disposition or not data.reason:raise HTTPException(422,"Closing requires human disposition and reason")
    elif data.disposition:raise HTTPException(422,"Disposition is only recorded on closure")
    previous=row.status
    row.status=target
    row.disposition=data.disposition if target=="closed" else None
    row.disposition_reason=data.reason if target=="closed" else None
    action="reopened" if previous=="closed" else "closed" if target=="closed" else "status"
    timeline(db,row,actor,action,data.reason)
    audit(db,row.organisation_id,actor,"case."+("status_changed" if action=="status" else action),row.id)
