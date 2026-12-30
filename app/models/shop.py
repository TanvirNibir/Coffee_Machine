"""Shop settings."""
from decimal import Decimal
from typing import Dict
from zoneinfo import ZoneInfo

from app.extensions import db
from app.models.base import utcnow


class ShopConfig(db.Model):
    """Shop name, tax and receipt settings (a single row)."""
    __tablename__ = 'shop_config'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_name = db.Column(db.String(200), default='Coffee Machine', nullable=False)
    logo_url = db.Column(db.String(500), nullable=True)
    primary_color = db.Column(db.String(7), default='#17402F', nullable=False)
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
        return '#FFFFFF' if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.26 else '#1A1A1A'

    @property
    def primary_deep(self) -> str:
        """A step away from the text colour, for the top bar above the menu wall."""
        towards = 0 if self.on_primary == '#FFFFFF' else 255
        channels = [int(self.primary_color[i:i + 2], 16) for i in (1, 3, 5)]
        return '#' + ''.join(f'{round(c * 0.7 + towards * 0.3):02X}' for c in channels)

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
