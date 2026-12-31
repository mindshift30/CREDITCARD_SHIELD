"""Phase 4 case lifecycle and alert acknowledgement."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("cases", sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column("cases", sa.Column("disposition_reason", sa.Text(), nullable=True))
    op.add_column("alerts", sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column("alerts", sa.Column("acknowledged_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f("fk_alerts_organisation_id_acknowledged_by_memberships"), "alerts", "memberships",
                          ["organisation_id", "acknowledged_by"], ["organisation_id", "user_id"])
    op.alter_column("case_status_events", "actor_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("case_status_events", sa.Column("action", sa.String(30), server_default=sa.text("'status'"), nullable=False))
    op.add_column("case_status_events", sa.Column("reason", sa.Text(), nullable=True))
    op.add_column("case_status_events", sa.Column("disposition", sa.String(50), nullable=True))
    op.add_column("case_status_events", sa.Column("reviewer_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f("fk_case_status_events_organisation_id_reviewer_id_memberships"), "case_status_events", "memberships",
                          ["organisation_id", "reviewer_id"], ["organisation_id", "user_id"])
    # Legacy Phase 3 cases have no creation timestamp; use linked transaction time.
    op.execute("UPDATE cases c SET created_at=t.event_time FROM transactions t WHERE c.organisation_id=t.organisation_id AND c.transaction_id=t.id")
    op.execute("UPDATE alerts a SET created_at=t.event_time FROM transactions t WHERE a.organisation_id=t.organisation_id AND a.transaction_id=t.id")
    op.create_unique_constraint(op.f("uq_cases_organisation_id_transaction_id"), "cases", ["organisation_id", "transaction_id"])
    op.create_check_constraint(op.f("ck_cases_lifecycle_status"), "cases", "status IN ('open','investigating','pending_review','closed')")
    op.create_check_constraint(op.f("ck_cases_final_disposition"), "cases", "(status = 'closed' AND disposition IS NOT NULL AND disposition IN ('confirmed_fraud','legitimate','inconclusive') AND disposition_reason IS NOT NULL AND length(trim(disposition_reason)) > 0) OR (status <> 'closed' AND disposition IS NULL AND disposition_reason IS NULL)")
    # Existing records are not silently merged or assigned a fabricated disposition.

def downgrade():
    op.drop_constraint(op.f("ck_cases_final_disposition"), "cases", type_="check")
    op.drop_constraint(op.f("ck_cases_lifecycle_status"), "cases", type_="check")
    op.drop_constraint(op.f("uq_cases_organisation_id_transaction_id"), "cases", type_="unique")
    op.drop_constraint(op.f("fk_case_status_events_organisation_id_reviewer_id_memberships"), "case_status_events", type_="foreignkey")
    for col in ("reviewer_id","disposition","reason","action"):
        op.drop_column("case_status_events", col)
    # Prior schema did not allow system events; remove only those unrepresentable rows on downgrade.
    op.execute("DELETE FROM case_status_events WHERE actor_id IS NULL")
    op.alter_column("case_status_events","actor_id",existing_type=sa.Uuid(),nullable=False)
    op.drop_constraint(op.f("fk_alerts_organisation_id_acknowledged_by_memberships"), "alerts", type_="foreignkey")
    op.drop_column("alerts","acknowledged_by")
    op.drop_column("alerts","created_at")
    op.drop_column("cases","disposition_reason")
    op.drop_column("cases","created_at")
