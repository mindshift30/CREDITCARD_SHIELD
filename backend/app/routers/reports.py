import csv
from app.services.plans import entitled
from app.services.exports import spreadsheet_cell
from datetime import date, datetime, time, timezone
from io import BytesIO, StringIO
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Tenant, require_roles, tenant_audit
from app.database.session import get_db
from app.models import schema as m

router = APIRouter(prefix="/reports")


def permitted(scope: Tenant = Depends(entitled("organisation_admin", "fraud_analyst"))):
    if scope.membership.role == "fraud_analyst" and not scope.organisation.portal_settings.get("analyst_reports", True):
        raise HTTPException(403, "Analyst reports disabled")
    return scope


class Filters(BaseModel):
    start: date
    end: date
    kind: Literal["transactions", "cases"]
    format: Literal["csv", "pdf"]


def render(filters, rows):
    fields = ["UTC", "Transaction ID", "Currency", "Amount", "Simulated decision" if filters.kind == "transactions" else "Simulated case status"]
    values = [(stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), str(key), currency, str(amount), state)
              for stamp, key, currency, amount, state in rows]
    if filters.format == "csv":
        stream = StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(map(spreadsheet_cell, row) for row in values)
        return stream.getvalue().encode()
    stream = BytesIO()
    pdf = Canvas(stream, pagesize=(842, 595))
    title = f"CardShield AI | Simulated {filters.kind} | {filters.start} through {filters.end} UTC"
    pdf.setTitle(title)
    for index in range(0, max(1, len(values)), 32):
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(30, 556, title)
        pdf.setFont("Courier", 9)
        for n, row in enumerate([fields] + values[index:index+32]):
            for x, value in zip((30, 156, 395, 465, 600), row):
                pdf.drawString(x, 525 - n*15, value)
        pdf.drawString(30, 22, f"{len(values)} records   |   Page {index//32+1}")
        pdf.showPage()
    pdf.save()
    return stream.getvalue()


@router.post("", status_code=201)
def generate(data: Filters, scope: Tenant = Depends(permitted), db: Session = Depends(get_db)):
    if data.start > data.end:
        raise HTTPException(422, "Start date must precede or equal end date")
    org = scope.organisation.id
    t, c = m.Transaction, m.Case
    cases = data.kind == "cases"
    stamp = c.created_at if cases else t.event_time
    query = select(stamp, t.id, t.currency, t.amount, c.status if cases else t.suggested_action).select_from(t)
    if cases:
        query = query.join(c, c.transaction_id == t.id).where(c.organisation_id == org)
    rows = db.execute(query.where(t.organisation_id == org,
        stamp.between(datetime.combine(data.start, time.min, timezone.utc),
                      datetime.combine(data.end, time.max, timezone.utc))).order_by(stamp, t.id).limit(5001)).all()
    if len(rows) > 5000:
        raise HTTPException(422, "Over 5,000 records. Choose a shorter range.")
    report = m.Report(organisation_id=org, creator_id=scope.identity.user.id,
                      filters=data.model_dump(mode="json"), content=render(data, rows))
    db.add(report)
    db.flush()
    key = report.id
    report.file_ref = f"simulated-{data.kind}-{key}.{data.format}"
    tenant_audit(db, scope, "report.created", key)
    db.commit()
    return {"id": key}


def owned(scope, *fields):
    return select(*fields).where(m.Report.organisation_id == scope.organisation.id,
        m.Report.creator_id == scope.identity.user.id, m.Report.content.is_not(None))


@router.get("")
def recent(scope: Tenant = Depends(permitted), db: Session = Depends(get_db)):
    r = m.Report
    return db.execute(owned(scope, r.id, r.filters, r.created_at).order_by(r.created_at.desc()).limit(25)).mappings().all()


@router.get("/{key}")
def download(key: UUID, scope: Tenant = Depends(permitted), db: Session = Depends(get_db)):
    report = db.scalar(owned(scope, m.Report).where(m.Report.id == key))
    if not report:
        raise HTTPException(404, "Report unavailable")
    response = Response(report.content, media_type="application/pdf" if report.filters["format"] == "pdf" else "text/csv",
        headers={"Content-Disposition": f'attachment; filename="{report.file_ref}"', "Cache-Control": "private, no-store"})
    tenant_audit(db, scope, "report.downloaded", key)
    db.commit()
    return response
