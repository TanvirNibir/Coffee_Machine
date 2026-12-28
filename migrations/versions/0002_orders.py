"""Group sales into orders, and add stock counts, tax and receipt settings.

Every row of the old `transactions` table becomes a one-line order. The old
table stays in place, untouched, as a backup.

Revision ID: 0002
Revises: 0001
"""
from decimal import Decimal, ROUND_HALF_UP

from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

CENT = Decimal('0.01')


def upgrade():
    op.create_table(
        'orders',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('client_ref', sa.String(64), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', name='fk_orders_user'), nullable=True),
        sa.Column('order_type', sa.String(20), nullable=False),
        sa.Column('customer_name', sa.String(80), nullable=True),
        sa.Column('table_number', sa.String(20), nullable=True),
        sa.Column('subtotal', sa.Numeric(10, 2), nullable=False),
        sa.Column('tax', sa.Numeric(10, 2), nullable=False),
        sa.Column('total', sa.Numeric(10, 2), nullable=False),
        sa.Column('tax_rate', sa.Numeric(5, 4), nullable=False),
        sa.Column('prices_include_tax', sa.Boolean(), nullable=False),
        sa.Column('payment_method', sa.String(20), nullable=False),
        sa.Column('amount_paid', sa.Numeric(10, 2), nullable=False),
        sa.Column('change_given', sa.Numeric(10, 2), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('refunded_at', sa.DateTime(), nullable=True),
        sa.Column('refunded_by_id', sa.Integer(), sa.ForeignKey('users.id', name='fk_orders_refunded_by'), nullable=True),
        sa.Column('refund_reason', sa.String(200), nullable=True),
        sa.CheckConstraint("status IN ('completed', 'refunded')", name='check_order_status_valid'),
        sa.CheckConstraint('total >= 0', name='check_order_total_non_negative'),
        sa.CheckConstraint('change_given >= 0', name='check_order_change_non_negative'),
    )
    op.create_index('ix_orders_client_ref', 'orders', ['client_ref'], unique=True)
    op.create_index('ix_orders_created_at', 'orders', ['created_at'])
    op.create_index('ix_orders_refunded_at', 'orders', ['refunded_at'])
    op.create_table(
        'order_lines',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', name='fk_order_lines_order'), nullable=False),
        sa.Column('menu_item_id', sa.Integer(),
                  sa.ForeignKey('menu_items.id', name='fk_order_lines_menu_item', ondelete='SET NULL'), nullable=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('category', sa.String(50), nullable=False),
        sa.Column('unit_price', sa.Numeric(10, 2), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('line_total', sa.Numeric(10, 2), nullable=False),
        sa.Column('note', sa.String(80), nullable=True),
        sa.CheckConstraint('quantity > 0', name='check_line_quantity_positive'),
    )
    op.create_index('ix_order_lines_order_id', 'order_lines', ['order_id'])
    op.create_index('ix_order_lines_menu_item_id', 'order_lines', ['menu_item_id'])

    with op.batch_alter_table('menu_items') as batch:
        batch.add_column(sa.Column('stock', sa.Integer(), nullable=True))
        batch.create_check_constraint('check_stock_non_negative', 'stock >= 0')
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('must_change_password', sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table('inventory') as batch:
        batch.add_column(sa.Column('low_water', sa.Integer(), nullable=False, server_default='2000'))
        batch.add_column(sa.Column('low_milk', sa.Integer(), nullable=False, server_default='2000'))
        batch.add_column(sa.Column('low_coffee', sa.Integer(), nullable=False, server_default='500'))
    with op.batch_alter_table('shop_config') as batch:
        batch.add_column(sa.Column('prices_include_tax', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('tax_label', sa.String(20), nullable=False, server_default='Tax'))
        batch.add_column(sa.Column('business_id', sa.String(50), nullable=True))
        batch.add_column(sa.Column('receipt_footer', sa.String(200), nullable=True))
        batch.add_column(sa.Column('timezone', sa.String(64), nullable=False, server_default='UTC'))
        # Shops that already ran with blocking on keep it.
        batch.add_column(sa.Column('block_when_out', sa.Boolean(), nullable=False, server_default=sa.true()))
    # The old default brown never reached the screen, so nobody chose it.
    op.execute("UPDATE shop_config SET primary_color = '#1D3F9C' WHERE UPPER(primary_color) = '#6F4E37'")

    _copy_old_sales()
    _release_menu_items_from_old_sales()


def _copy_old_sales():
    conn = op.get_bind()
    rate = conn.execute(sa.text('SELECT tax_rate FROM shop_config')).scalar()
    rate = Decimal(str(rate)) if rate is not None else Decimal('0.08')
    dt = sa.DateTime()
    num = sa.Numeric(10, 2)
    old = sa.table(
        'transactions', sa.column('id'), sa.column('menu_item_id'), sa.column('amount_paid', num),
        sa.column('change_given', num), sa.column('payment_method'), sa.column('status'), sa.column('created_at', dt))
    items = sa.table('menu_items', sa.column('id'), sa.column('name'), sa.column('category'))
    meta = sa.MetaData()
    orders = sa.Table('orders', meta, autoload_with=conn)
    lines = sa.Table('order_lines', meta, autoload_with=conn)

    rows = conn.execute(
        sa.select(old, items.c.name, items.c.category)
        .select_from(old.outerjoin(items, items.c.id == old.c.menu_item_id))
        .where(old.c.status != 'failed')
        .order_by(old.c.id)
    ).fetchall()
    for r in rows:
        total = Decimal(str(r.amount_paid)) - Decimal(str(r.change_given))
        # The rate in force at the time was not stored; the current one is the best available.
        net = (total / (1 + rate)).quantize(CENT, ROUND_HALF_UP)
        refunded = r.status == 'refunded'
        conn.execute(orders.insert().values(
            id=r.id, created_at=r.created_at, order_type='dine-in', subtotal=net, tax=total - net, total=total,
            tax_rate=rate, prices_include_tax=False, payment_method=r.payment_method, amount_paid=r.amount_paid,
            change_given=r.change_given, status=r.status, refunded_at=r.created_at if refunded else None))
        conn.execute(lines.insert().values(
            order_id=r.id, menu_item_id=r.menu_item_id if r.name else None, name=r.name or 'deleted item',
            category=r.category or 'other', unit_price=net, quantity=1, line_total=net))
    if rows and conn.dialect.name == 'postgresql':
        conn.execute(sa.text("SELECT setval(pg_get_serial_sequence('orders', 'id'), (SELECT MAX(id) FROM orders))"))


def _release_menu_items_from_old_sales():
    """Drop the backup table's link to menu_items so menu items can be deleted."""
    conn = op.get_bind()
    if conn.dialect.name == 'sqlite':
        return  # SQLite does not enforce the link
    for fk in sa.inspect(conn).get_foreign_keys('transactions'):
        op.drop_constraint(fk['name'], 'transactions', type_='foreignkey')


def downgrade():
    with op.batch_alter_table('shop_config') as batch:
        for name in ('block_when_out', 'timezone', 'receipt_footer', 'business_id', 'tax_label', 'prices_include_tax'):
            batch.drop_column(name)
    with op.batch_alter_table('inventory') as batch:
        for name in ('low_coffee', 'low_milk', 'low_water'):
            batch.drop_column(name)
    with op.batch_alter_table('users') as batch:
        batch.drop_column('must_change_password')
    with op.batch_alter_table('menu_items') as batch:
        batch.drop_constraint('check_stock_non_negative', type_='check')
        batch.drop_column('stock')
    op.drop_table('order_lines')
    op.drop_table('orders')
