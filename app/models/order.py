"""Sales."""
import json
from typing import Dict

from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.base import iso, utcnow


class Order(db.Model):
    """One sale. Prices and names are copied in, so later menu edits never change it."""
    __tablename__ = 'orders'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    client_ref = db.Column(db.String(64), unique=True, index=True)  # makes retries safe
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', name='fk_orders_user'))
    order_type = db.Column(db.String(20), default='dine-in', nullable=False)
    customer_name = db.Column(db.String(80))
    table_number = db.Column(db.String(20))
    discount = db.Column(db.Numeric(10, 2), default=0, nullable=False, server_default='0')  # already in the totals
    discount_percent = db.Column(db.Integer, default=0, nullable=False, server_default='0')
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)  # always before tax, after discount
    tax = db.Column(db.Numeric(10, 2), nullable=False)
    total = db.Column(db.Numeric(10, 2), nullable=False)
    tax_rate = db.Column(db.Numeric(5, 4), nullable=False)
    prices_include_tax = db.Column(db.Boolean, nullable=False)
    payment_method = db.Column(db.String(20), nullable=False)
    amount_paid = db.Column(db.Numeric(10, 2), nullable=False)
    change_given = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.String(20), default='completed', nullable=False)
    ready_at = db.Column(db.DateTime)
    collected_at = db.Column(db.DateTime, index=True)
    refunded_at = db.Column(db.DateTime, index=True)
    refunded_by_id = db.Column(db.Integer, db.ForeignKey('users.id', name='fk_orders_refunded_by'))
    refund_reason = db.Column(db.String(200))

    lines = db.relationship('OrderLine', backref='order', lazy='selectin',
                            cascade='all, delete-orphan', order_by='OrderLine.id')
    user = db.relationship('User', foreign_keys=[user_id], lazy='joined')
    refunded_by = db.relationship('User', foreign_keys=[refunded_by_id], lazy='joined')

    __table_args__ = (
        CheckConstraint("status IN ('completed', 'refunded')", name='check_order_status_valid'),
        CheckConstraint('total >= 0', name='check_order_total_non_negative'),
        CheckConstraint('change_given >= 0', name='check_order_change_non_negative'),
    )

    @property
    def call_number(self) -> int:
        """Short number to call out, 1 to 99."""
        return (self.id - 1) % 99 + 1

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'call': self.call_number,
            'created_at': iso(self.created_at),
            'ready_at': iso(self.ready_at),
            'collected_at': iso(self.collected_at),
            'cashier': self.user.username if self.user else None,
            'order_type': self.order_type,
            'customer_name': self.customer_name,
            'table_number': self.table_number,
            'items': [line.to_dict() for line in self.lines],
            'discount': float(self.discount),
            'discount_percent': self.discount_percent,
            'subtotal': float(self.subtotal),
            'tax': float(self.tax),
            'total': float(self.total),
            'tax_rate': float(self.tax_rate),
            'prices_include_tax': self.prices_include_tax,
            'payment_method': self.payment_method,
            'amount_paid': float(self.amount_paid),
            'change_given': float(self.change_given),
            'status': self.status,
            'refunded_at': iso(self.refunded_at),
            'refunded_by': self.refunded_by.username if self.refunded_by else None,
            'refund_reason': self.refund_reason,
        }


class OrderLine(db.Model):
    """One product on an order."""
    __tablename__ = 'order_lines'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id', name='fk_order_lines_order'),
                         nullable=False, index=True)
    menu_item_id = db.Column(
        db.Integer, db.ForeignKey('menu_items.id', name='fk_order_lines_menu_item', ondelete='SET NULL'), index=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    line_total = db.Column(db.Numeric(10, 2), nullable=False)
    note = db.Column(db.String(80))
    options = db.Column(db.Text)  # JSON copy of the chosen options: [{name, price}]

    menu_item = db.relationship('MenuItem', backref=db.backref('order_lines', lazy='dynamic'))

    __table_args__ = (CheckConstraint('quantity > 0', name='check_line_quantity_positive'),)

    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'category': self.category,
            'unit_price': float(self.unit_price),
            'quantity': self.quantity,
            'line_total': float(self.line_total),
            'note': self.note,
            'options': json.loads(self.options) if self.options else [],
        }
