from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0006'
down_revision = '0005'

def upgrade():
    op.add_column('organisations', sa.Column('portal_settings', JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.add_column('disputes', sa.Column('reason', sa.String(300)))
    op.add_column('reports', sa.Column('content', sa.LargeBinary()))
    op.add_column('reports', sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))

def downgrade():
    op.drop_column('reports', 'created_at')
    op.drop_column('reports', 'content')
    op.drop_column('disputes', 'reason')
    op.drop_column('organisations', 'portal_settings')
