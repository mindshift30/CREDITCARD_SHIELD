"""Monthly usage, invoicing and sandbox delivery metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision="0007"
down_revision="0006"


def upgrade():
    for table, field in [("organisations","custom_limits"),("invoices","plan_change"),("deliveries","history")]:
        op.add_column(table,sa.Column(field,JSONB,nullable=False,server_default=sa.text("'{}'::jsonb")))
    op.add_column("organisations",sa.Column("owner_id",sa.Uuid(),sa.ForeignKey("users.id")))
    op.add_column("usage_counters",sa.Column("api_count",sa.Integer(),nullable=False,server_default="0"))
    op.add_column("api_keys",sa.Column("name",sa.String(80),nullable=False,server_default="Legacy"))
    op.add_column("api_keys",sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False,
                                        server_default=sa.text("now() + interval '30 days'")))
    for table,column in [("invoices","created_at"),("outbox","created_at"),("deliveries","next_attempt")]:
        op.add_column(table,sa.Column(column,sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.execute("""UPDATE organisations o SET owner_id=(SELECT user_id FROM memberships
        WHERE organisation_id=o.id AND status='active' AND role='organisation_admin' ORDER BY id LIMIT 1)""")
    op.get_bind().exec_driver_sql("""INSERT INTO plans(id,code,limits) VALUES
        (gen_random_uuid(),'free','{"events_per_month":1000,"members":2,"workspaces":1}'),
        (gen_random_uuid(),'professional','{"events_per_month":25000,"members":10,"workspaces":1}'),
        (gen_random_uuid(),'enterprise_demo','{"events_per_month":100000,"members":100,"workspaces":5}')
        ON CONFLICT(code) DO UPDATE SET limits=excluded.limits""")
    for table in ("organisations","subscriptions"):
        op.execute(f"""UPDATE {table} SET plan_id=(SELECT id FROM plans WHERE code='enterprise_demo')
            WHERE plan_id IN (SELECT id FROM plans WHERE code='demo')""")


def downgrade():
    for table, fields in {"organisations":["custom_limits","owner_id"],"api_keys":["name","expires_at"],
                          "invoices":["plan_change","created_at"],"usage_counters":["api_count"],
                          "outbox":["created_at"],"deliveries":["history","next_attempt"]}.items():
        for field in fields:
            op.drop_column(table,field)
