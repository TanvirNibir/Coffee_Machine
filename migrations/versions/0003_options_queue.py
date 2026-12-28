"""Add sizes and extras, discounts, the barista queue and item pictures.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'option_groups',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('name', sa.String(40), nullable=False),
        sa.Column('multiple', sa.Boolean(), nullable=False),
        sa.Column('sections', sa.String(300), nullable=False),
        sa.Column('only_with_milk', sa.Boolean(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
    )
    op.create_table(
        'options',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('group_id', sa.Integer(), sa.ForeignKey('option_groups.id', name='fk_options_group'), nullable=False),
        sa.Column('name', sa.String(40), nullable=False),
        sa.Column('price', sa.Numeric(10, 2), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.CheckConstraint('price >= 0', name='check_option_price_non_negative'),
    )
    op.create_index('ix_options_group_id', 'options', ['group_id'])
    with op.batch_alter_table('order_lines') as batch:
        batch.add_column(sa.Column('options', sa.Text(), nullable=True))
    with op.batch_alter_table('orders') as batch:
        batch.add_column(sa.Column('discount', sa.Numeric(10, 2), nullable=False, server_default='0'))
        batch.add_column(sa.Column('discount_percent', sa.Integer(), nullable=False, server_default='0'))
        batch.add_column(sa.Column('ready_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('collected_at', sa.DateTime(), nullable=True))
        batch.create_index('ix_orders_collected_at', ['collected_at'])
    op.execute('UPDATE orders SET collected_at = created_at')
    with op.batch_alter_table('menu_items') as batch:
        batch.add_column(sa.Column('image', sa.String(40), nullable=True))
        batch.add_column(sa.Column('photo', sa.Text(), nullable=True))
    with op.batch_alter_table('shop_config') as batch:
        batch.add_column(sa.Column('cashier_discount_limit', sa.Integer(), nullable=False, server_default='10'))
    # The previous default blue, replaced by the new default
    op.execute("UPDATE shop_config SET primary_color = '#7A1238' WHERE UPPER(primary_color) = '#1D3F9C'")


def downgrade():
    with op.batch_alter_table('shop_config') as batch:
        batch.drop_column('cashier_discount_limit')
    with op.batch_alter_table('menu_items') as batch:
        batch.drop_column('photo')
        batch.drop_column('image')
    with op.batch_alter_table('orders') as batch:
        batch.drop_index('ix_orders_collected_at')
        for name in ('collected_at', 'ready_at', 'discount_percent', 'discount'):
            batch.drop_column(name)
    with op.batch_alter_table('order_lines') as batch:
        batch.drop_column('options')
    op.drop_table('options')
    op.drop_table('option_groups')
