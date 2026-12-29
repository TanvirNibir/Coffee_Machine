"""Drop the built-in item pictures; items show the shop's own photo or none.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('menu_items') as batch:
        batch.drop_column('image')
    # The previous default colour, replaced by the new default
    op.execute("UPDATE shop_config SET primary_color = '#17402F' WHERE UPPER(primary_color) = '#7A1238'")


def downgrade():
    with op.batch_alter_table('menu_items') as batch:
        batch.add_column(sa.Column('image', sa.String(40), nullable=True))
