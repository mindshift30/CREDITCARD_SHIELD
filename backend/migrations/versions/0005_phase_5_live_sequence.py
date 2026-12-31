"""Durable, tenant-local transaction stream sequence."""
from alembic import op
import sqlalchemy as sa

revision="0005"
down_revision="0004"
branch_labels=None
depends_on=None

def upgrade():
    op.add_column("organisations",sa.Column("live_sequence",sa.BigInteger(),server_default=sa.text("0"),nullable=False))
    op.add_column("transactions",sa.Column("live_sequence",sa.BigInteger(),server_default=sa.text("0"),nullable=False))
    op.execute("""WITH ranked AS (SELECT organisation_id,id,row_number() OVER(PARTITION BY organisation_id ORDER BY event_time,id) AS seq FROM transactions)
        UPDATE transactions t SET live_sequence=r.seq FROM ranked r WHERE t.organisation_id=r.organisation_id AND t.id=r.id""")
    op.execute("""UPDATE organisations o SET live_sequence=COALESCE((SELECT max(t.live_sequence) FROM transactions t WHERE t.organisation_id=o.id),0)""")
    op.create_unique_constraint(op.f("uq_transactions_organisation_id_live_sequence"),"transactions",["organisation_id","live_sequence"])
    op.create_check_constraint(op.f("ck_transactions_positive_live_sequence"),"transactions","live_sequence > 0")
    op.execute("""CREATE FUNCTION cardshield_assign_live_sequence() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          UPDATE organisations SET live_sequence=live_sequence+1 WHERE id=NEW.organisation_id RETURNING live_sequence INTO NEW.live_sequence;
          IF NOT FOUND THEN RAISE EXCEPTION 'Workspace unavailable'; END IF;
          RETURN NEW;
        END $$""")
    op.execute("CREATE TRIGGER cardshield_live_sequence BEFORE INSERT ON transactions FOR EACH ROW EXECUTE FUNCTION cardshield_assign_live_sequence()")

def downgrade():
    op.execute("DROP TRIGGER cardshield_live_sequence ON transactions")
    op.execute("DROP FUNCTION cardshield_assign_live_sequence()")
    op.drop_constraint(op.f("ck_transactions_positive_live_sequence"),"transactions",type_="check")
    op.drop_constraint(op.f("uq_transactions_organisation_id_live_sequence"),"transactions",type_="unique")
    op.drop_column("transactions","live_sequence")
    op.drop_column("organisations","live_sequence")
