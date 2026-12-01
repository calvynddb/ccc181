"""add ticket indexes

Revision ID: 4ac838817609
Revises: f837738006a7
Create Date: 2026-12-01 19:31:07.025916

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '4ac838817609'
down_revision = 'f837738006a7'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('tickets', schema=None) as batch_op:
        batch_op.create_index('ix_tickets_created_at', ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_tickets_service_id'), ['service_id'], unique=False)
        batch_op.create_index(
            'ix_tickets_waiting', ['service_id', 'created_at', 'id'],
            unique=False, postgresql_where=sa.text("status = 'waiting'"),
        )


def downgrade():
    with op.batch_alter_table('tickets', schema=None) as batch_op:
        batch_op.drop_index('ix_tickets_waiting', postgresql_where=sa.text("status = 'waiting'"))
        batch_op.drop_index(batch_op.f('ix_tickets_service_id'))
        batch_op.drop_index('ix_tickets_created_at')
