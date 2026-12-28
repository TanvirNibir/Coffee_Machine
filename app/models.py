"""Database models."""
import colorsys
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Optional
from zoneinfo import ZoneInfo

import bcrypt
from sqlalchemy import CheckConstraint

from app import db


def utcnow() -> datetime:
    """Current UTC time without tzinfo: every stored timestamp is naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat(timespec='seconds') + 'Z' if value else None


class MenuItem(db.Model):
    """Something the shop sells, with its recipe and an optional piece count."""
    __tablename__ = 'menu_items'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)
    category = db.Column(db.String(50), default='coffee', nullable=False, index=True)
    water = db.Column(db.Integer, nullable=False, default=0)
    milk = db.Column(db.Integer, nullable=False, default=0)
    coffee = db.Column(db.Integer, nullable=False, default=0)
    cost = db.Column(db.Numeric(10, 2), nullable=False)
    stock = db.Column(db.Integer, nullable=True)  # pieces left; NULL means not counted
    is_available = db.Column(db.Boolean, default=True, nullable=False, index=True)
    image = db.Column(db.String(40))  # a picture from static/img/items; NULL picks one by name
    photo = db.deferred(db.Column(db.Text))  # the shop's own photo as a data URL
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint('water >= 0', name='check_water_non_negative'),
        CheckConstraint('milk >= 0', name='check_milk_non_negative'),
        CheckConstraint('coffee >= 0', name='check_coffee_non_negative'),
        CheckConstraint('cost >= 0', name='check_cost_non_negative'),
        CheckConstraint('stock >= 0', name='check_stock_non_negative'),
    )

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'water': self.water,
            'milk': self.milk,
            'coffee': self.coffee,
            'cost': float(self.cost),
            'stock': self.stock,
            'image': self.image,
            'is_available': self.is_available,
        }


class Inventory(db.Model):
    """Ingredients on hand (a single row)."""
    __tablename__ = 'inventory'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    water = db.Column(db.Integer, nullable=False, default=0)
    milk = db.Column(db.Integer, nullable=False, default=0)
    coffee = db.Column(db.Integer, nullable=False, default=0)
    low_water = db.Column(db.Integer, nullable=False, default=2000, server_default='2000')
    low_milk = db.Column(db.Integer, nullable=False, default=2000, server_default='2000')
    low_coffee = db.Column(db.Integer, nullable=False, default=500, server_default='500')
    last_updated = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint('water >= 0', name='check_inv_water_non_negative'),
        CheckConstraint('milk >= 0', name='check_inv_milk_non_negative'),
        CheckConstraint('coffee >= 0', name='check_inv_coffee_non_negative'),
    )

    @classmethod
    def get_current(cls) -> 'Inventory':
        inventory = cls.query.first()
        if not inventory:
            inventory = cls(water=0, milk=0, coffee=0)
            db.session.add(inventory)
            db.session.commit()
        return inventory

    def to_dict(self) -> Dict:
        return {
            'water': self.water,
            'milk': self.milk,
            'coffee': self.coffee,
            'low_water': self.low_water,
            'low_milk': self.low_milk,
            'low_coffee': self.low_coffee,
            'last_updated': _iso(self.last_updated),
        }


class OptionGroup(db.Model):
    """A choice staff make for a drink, such as size, milk or extras."""
    __tablename__ = 'option_groups'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(40), nullable=False)
    multiple = db.Column(db.Boolean, default=False, nullable=False)  # False: exactly one, the first by default
    sections = db.Column(db.String(300), default='coffee', nullable=False)  # comma separated menu sections
    only_with_milk = db.Column(db.Boolean, default=False, nullable=False)
    position = db.Column(db.Integer, default=0, nullable=False)

    options = db.relationship('Option', backref='group', lazy='selectin',
                              cascade='all, delete-orphan', order_by='Option.position')

    def applies_to(self, item: MenuItem) -> bool:
        return item.category in self.sections.split(',') and (item.milk > 0 or not self.only_with_milk)

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'multiple': self.multiple,
            'sections': self.sections.split(','),
            'only_with_milk': self.only_with_milk,
            'options': [{'id': o.id, 'name': o.name, 'price': float(o.price)} for o in self.options],
        }


class Option(db.Model):
    """One answer in an option group, with what it adds to the price."""
    __tablename__ = 'options'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    group_id = db.Column(db.Integer, db.ForeignKey('option_groups.id', name='fk_options_group'),
                         nullable=False, index=True)
    name = db.Column(db.String(40), nullable=False)
    price = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    position = db.Column(db.Integer, default=0, nullable=False)

    __table_args__ = (CheckConstraint('price >= 0', name='check_option_price_non_negative'),)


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
            'created_at': _iso(self.created_at),
            'ready_at': _iso(self.ready_at),
            'collected_at': _iso(self.collected_at),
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
            'refunded_at': _iso(self.refunded_at),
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


class User(db.Model):
    """Staff account: cashiers sell, managers also run the back office."""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='cashier', nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=False, nullable=False, server_default=db.false())
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        CheckConstraint("role IN ('cashier', 'manager')", name='check_role_valid'),
    )

    def set_password(self, password: str) -> None:
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    def check_password(self, password: str) -> bool:
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

    @property
    def is_manager(self) -> bool:
        return self.role == 'manager'

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'is_active': self.is_active,
            'must_change_password': self.must_change_password,
            'created_at': _iso(self.created_at),
            'last_login': _iso(self.last_login),
        }


class ShopConfig(db.Model):
    """Shop name, tax and receipt settings (a single row)."""
    __tablename__ = 'shop_config'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_name = db.Column(db.String(200), default='Coffee Machine', nullable=False)
    logo_url = db.Column(db.String(500), nullable=True)
    primary_color = db.Column(db.String(7), default='#7A1238', nullable=False)
    address = db.Column(db.String(500), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    email = db.Column(db.String(100), nullable=True)
    business_id = db.Column(db.String(50), nullable=True)
    receipt_footer = db.Column(db.String(200), nullable=True)
    tax_rate = db.Column(db.Numeric(5, 4), default=Decimal('0.08'), nullable=False)
    tax_label = db.Column(db.String(20), default='Tax', nullable=False, server_default='Tax')
    prices_include_tax = db.Column(db.Boolean, default=False, nullable=False, server_default=db.false())
    currency_symbol = db.Column(db.String(5), default='$', nullable=False)
    timezone = db.Column(db.String(64), default='UTC', nullable=False, server_default='UTC')
    block_when_out = db.Column(db.Boolean, default=False, nullable=False, server_default=db.true())
    cashier_discount_limit = db.Column(db.Integer, default=10, nullable=False, server_default='10')
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    @classmethod
    def get_config(cls) -> 'ShopConfig':
        config = cls.query.first()
        if not config:
            config = cls()
            db.session.add(config)
            db.session.commit()
        return config

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def on_primary(self) -> str:
        """Text colour that stays readable on the brand colour (WCAG luminance)."""
        channels = [int(self.primary_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return '#FFFFFF' if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.26 else '#14203A'

    def shade(self, lightness: float, max_saturation: float = 1.0) -> str:
        """The brand hue at another lightness, for the dark frame around the screens."""
        r, g, b = (int(self.primary_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        hue, _, saturation = colorsys.rgb_to_hls(r, g, b)
        return '#' + ''.join(f'{round(c * 255):02X}' for c in
                             colorsys.hls_to_rgb(hue, lightness, min(saturation, max_saturation)))

    def to_dict(self) -> Dict:
        return {
            'shop_name': self.shop_name,
            'logo_url': self.logo_url,
            'primary_color': self.primary_color,
            'address': self.address,
            'phone': self.phone,
            'email': self.email,
            'business_id': self.business_id,
            'receipt_footer': self.receipt_footer,
            'tax_rate': float(self.tax_rate),
            'tax_label': self.tax_label,
            'prices_include_tax': self.prices_include_tax,
            'currency_symbol': self.currency_symbol,
            'timezone': self.timezone,
            'block_when_out': self.block_when_out,
            'cashier_discount_limit': self.cashier_discount_limit,
        }
