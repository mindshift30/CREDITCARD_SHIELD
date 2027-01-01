from uuid import UUID, uuid4
from secrets import randbelow
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from app.core.permissions import Tenant, require_roles, tenant_audit
from app.database.session import get_db
from app.models import schema as m
from app.services.investigations import create_case

router = APIRouter()
admin = require_roles("organisation_admin")
staff = require_roles("organisation_admin", "fraud_analyst")
customer = require_roles("customer")
T, C, D, A = m.Transaction, m.Card, m.Dispute, m.Alert


class Thresholds(BaseModel):
    low: int = Field(30, ge=0)
    medium: int = 60
    high: int = Field(80, le=99)


class Preferences(BaseModel):
    thresholds: Thresholds = Thresholds()
    customer_alerts: bool = True
    analyst_reports: bool = True


@router.get("/settings")
def settings(scope: Tenant = Depends(admin)):
    return Preferences(**scope.organisation.portal_settings)


@router.put("/settings")
def save(data: Preferences, scope: Tenant = Depends(admin), db: Session = Depends(get_db)):
    t = data.thresholds
    if not t.low < t.medium < t.high:
        raise HTTPException(422, "Use increasing risk limits between 0 and 99")
    scope.organisation.portal_settings = data.model_dump()
    tenant_audit(db, scope, "settings.changed", scope.organisation.id)
    db.commit()
    return data


def owner(scope: Tenant = Depends(customer), db: Session = Depends(get_db)):
    row = db.scalar(select(m.Customer).where(m.Customer.organisation_id == scope.organisation.id,
                                           m.Customer.user_id == scope.identity.user.id))
    if not row:
        raise HTTPException(404, "No linked fictional customer in this workspace")
    return row


def history(person, *fields):
    org = person.organisation_id
    return select(*fields).select_from(T).join(C, C.id == T.card_id).where(
        T.organisation_id == org, C.organisation_id == org, C.customer_id == person.id)


@router.get("/customer/home")
def home(person=Depends(owner), scope: Tenant = Depends(customer), db: Session = Depends(get_db)):
    org = person.organisation_id
    month = func.to_char(func.timezone("UTC", T.event_time), "YYYY-MM")
    totals = history(person, month.label("month"), T.currency, func.sum(T.amount).label("amount"))
    alerts = history(person, A.transaction_id, A.severity, A.created_at).join(
        A, A.transaction_id == T.id).where(A.organisation_id == org)
    enabled = scope.organisation.portal_settings.get("customer_alerts", True)
    cards = select(C.id, C.last_four, C.status).where(C.organisation_id == org, C.customer_id == person.id)
    return dict(name=person.display_name, cards=db.execute(cards.order_by(C.last_four)).mappings().all(),
                spending=db.execute(totals.group_by(month, T.currency).order_by(month.desc(), T.currency)).mappings().all(),
                alerts=db.execute(alerts.order_by(A.created_at.desc()).limit(5)).mappings().all() if enabled else None)


@router.post("/customer/cards", status_code=201)
def issue(person=Depends(owner), scope: Tenant = Depends(customer), db: Session = Depends(get_db)):
    card = C(organisation_id=person.organisation_id, customer_id=person.id,
             token="synthetic-"+uuid4().hex, last_four=f"{randbelow(10000):04}", status="active")
    db.add(card)
    db.flush()
    tenant_audit(db, scope, "card.created", card.id)
    result = dict(id=card.id, last_four=card.last_four, status=card.status)
    db.commit()
    return result


class Freeze(BaseModel):
    frozen: bool


@router.patch("/customer/cards/{card_id}")
def freeze(card_id: UUID, data: Freeze, person=Depends(owner), scope: Tenant = Depends(customer),
           db: Session = Depends(get_db)):
    card = db.scalar(select(C).where(C.organisation_id == person.organisation_id,
                     C.customer_id == person.id, C.id == card_id).with_for_update())
    if not card:
        raise HTTPException(404, "Card unavailable")
    status = "frozen" if data.frozen else "active"
    if card.status != status:
        card.status = status
        tenant_audit(db, scope, "card."+status, card.id)
        db.commit()
    return {"status": status}


class Complaint(BaseModel):
    transaction_id: UUID
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


@router.post("/me/disputes",status_code=201)
@router.post("/customer/disputes", status_code=201)
def dispute(data: Complaint, person=Depends(owner), scope: Tenant = Depends(customer),
            db: Session = Depends(get_db)):
    tx = db.scalar(history(person, T).where(T.id == data.transaction_id).with_for_update(of=T))
    if not tx:
        raise HTTPException(404, "Transaction unavailable")
    org = person.organisation_id
    if db.scalar(select(D.id).where(D.organisation_id == org, D.transaction_id == tx.id)):
        raise HTTPException(409, "Already reported. Check Disputes for updates.")
    case, _ = create_case(db, tx, person.user_id, disputed=True)
    db.add(D(organisation_id=org, transaction_id=tx.id, customer_id=person.id,
             status="submitted", reason=data.reason))
    db.add(m.CaseNote(organisation_id=org, case_id=case.id, author_id=person.user_id,
                      text="Customer dispute: "+data.reason))
    tenant_audit(db, scope, "dispute.submitted", tx.id)
    db.commit()
    return {"submitted": True}


@router.get("/customer/disputes")
def disputes(person=Depends(owner), db: Session = Depends(get_db)):
    org = person.organisation_id
    q = history(person, D.transaction_id, D.created_at, D.reason, m.Case.status, T.amount, T.currency).join(
        D, D.transaction_id == T.id).join(m.Case, m.Case.transaction_id == T.id).where(
        D.organisation_id == org, D.customer_id == person.id, m.Case.organisation_id == org)
    return db.execute(q.order_by(D.created_at.desc())).mappings().all()


@router.get("/customers")
def search(q: str = Query("", max_length=100), scope: Tenant = Depends(staff), db: Session = Depends(get_db)):
    p = m.Customer
    query = select(p.id, p.display_name, p.synthetic_ref).where(p.organisation_id == scope.organisation.id,
        or_(p.display_name.icontains(q, autoescape=True), p.synthetic_ref.icontains(q, autoescape=True)))
    return db.execute(query.order_by(p.display_name).limit(50)).mappings().all()


@router.get("/customers/{person_id}")
def records(person_id: UUID, scope: Tenant = Depends(staff), db: Session = Depends(get_db)):
    person = db.scalar(select(m.Customer).where(m.Customer.organisation_id == scope.organisation.id,
                                               m.Customer.id == person_id))
    if not person:
        raise HTTPException(404, "Customer unavailable")
    q = history(person, T.id, T.event_time, T.amount, T.currency, C.last_four, T.risk_bucket)
    return db.execute(q.order_by(T.event_time.desc()).limit(100)).mappings().all()
