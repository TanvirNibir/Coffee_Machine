"""Shop name, tax, currency and receipt settings."""
import re
from decimal import Decimal
from typing import Dict
from zoneinfo import ZoneInfo

from app.api import api_bp
from app.api.access import login_required
from app.api.responses import ok
from app.api.validation import BadInput, as_decimal, as_int, as_text, body
from app.extensions import db
from app.models import ShopConfig


def apply_shop_config(config: ShopConfig, data: Dict) -> None:
    if 'shop_name' in data:
        config.shop_name = as_text(data['shop_name'], 'Shop name', 200, required=True)
    for field, label, limit in (('address', 'Address', 500), ('phone', 'Phone', 50), ('email', 'Email', 100),
                                ('business_id', 'Business ID', 50), ('receipt_footer', 'Receipt message', 200)):
        if field in data:
            setattr(config, field, as_text(data[field], label, limit))
    if 'logo_url' in data:
        config.logo_url = as_text(data['logo_url'], 'Logo link', 500)
        if config.logo_url and not config.logo_url.startswith('https://'):
            raise BadInput('The logo link must start with https://')
    if 'primary_color' in data:
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(data['primary_color'])):
            raise BadInput('Colour must look like #17402F')
        config.primary_color = data['primary_color']
    if 'tax_rate' in data:
        rate = as_decimal(data['tax_rate'], 'Tax rate')
        if rate >= 1:
            raise BadInput('Tax rate must be below 100%')
        config.tax_rate = rate.quantize(Decimal('0.0001'))
    if 'tax_label' in data:
        config.tax_label = as_text(data['tax_label'], 'Tax name', 20, required=True)
    if 'currency_symbol' in data:
        config.currency_symbol = as_text(data['currency_symbol'], 'Currency symbol', 5, required=True)
    if 'timezone' in data:
        try:
            ZoneInfo(str(data['timezone']))
        except (KeyError, ValueError, OSError):
            raise BadInput('Unknown time zone')
        config.timezone = data['timezone']
    if 'cashier_discount_limit' in data:
        config.cashier_discount_limit = as_int(data['cashier_discount_limit'], 'Discount limit', 0, 100)
    for flag in ('prices_include_tax', 'block_when_out'):
        if flag in data:
            setattr(config, flag, bool(data[flag]))


@api_bp.route('/shop-config', methods=['GET'])
@login_required
def get_shop_config():
    return ok(ShopConfig.get_config().to_dict())


@api_bp.route('/shop-config', methods=['PUT'])
@login_required(manager=True)
def update_shop_config():
    config = ShopConfig.get_config()
    apply_shop_config(config, body())
    db.session.commit()
    return ok(config.to_dict(), 'Settings saved')
