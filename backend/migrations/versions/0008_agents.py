"""Local, tenant-scoped drafts and optional anomaly model approval."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision="0008"
down_revision="0007"


def upgrade():
    op.add_column("organisations",sa.Column("autoencoder_version",sa.String(80)))
    op.create_table("agent_jobs",
        sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("organisation_id",sa.Uuid(),sa.ForeignKey("organisations.id"),nullable=False,index=True),
        sa.Column("requester_id",sa.Uuid(),nullable=False),
        sa.Column("case_id",sa.Uuid()),
        sa.Column("kind",sa.String(30),nullable=False),
        sa.Column("state",sa.String(30),nullable=False),
        sa.Column("result",JSONB,nullable=False,server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint("organisation_id","id"),
        sa.ForeignKeyConstraint(["organisation_id","requester_id"],["memberships.organisation_id","memberships.user_id"]),
        sa.ForeignKeyConstraint(["organisation_id","case_id"],["cases.organisation_id","cases.id"]))


def downgrade():
    op.drop_table("agent_jobs")
    op.drop_column("organisations","autoencoder_version")
