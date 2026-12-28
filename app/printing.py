"""ESC/POS receipts for thermal printers."""
import json
import textwrap
from datetime import timezone

from app.models import Order, ShopConfig

WIDTH = 32
INIT = b'\x1b@'
CODE_PAGE = b'\x1bt\x13'  # 858: Western European letters plus the euro sign
CENTER, LEFT = b'\x1ba\x01', b'\x1ba\x00'
BIG, NORMAL = b'\x1d!\x11', b'\x1d!\x00'
BOLD_ON, BOLD_OFF = b'\x1bE\x01', b'\x1bE\x00'
FEED_AND_CUT = b'\n\n\n\x1dVA\x00'


def _text(value: str) -> bytes:
    return value.encode('cp858', 'replace') + b'\n'


def _row(left: str, right: str) -> bytes:
    """Left and right aligned on one line; a long left side wraps above."""
    lines = textwrap.wrap(left, WIDTH - len(right) - 1) or ['']
    return b''.join(_text(line) for line in lines[:-1]) + _text(lines[-1].ljust(WIDTH - len(right)) + right)


def generate_receipt(order: Order, shop: ShopConfig) -> bytes:
    def money(amount) -> str:
        return f'{shop.currency_symbol}{amount:.2f}'

    rule = _text('-' * WIDTH)
    sold_at = order.created_at.replace(tzinfo=timezone.utc).astimezone(shop.tz)

    out = bytearray(INIT + CODE_PAGE + CENTER + BIG + BOLD_ON)
    for line in textwrap.wrap(shop.shop_name, WIDTH // 2):
        out += _text(line)
    out += NORMAL + BOLD_OFF
    for detail in (shop.address, shop.phone, shop.business_id):
        for line in textwrap.wrap(detail or '', WIDTH):
            out += _text(line)

    out += LEFT + rule + _row(f'Order {order.call_number}  (#{order.id})', sold_at.strftime('%d.%m.%Y %H:%M'))
    out += _row('Take away' if order.order_type == 'take-away' else 'Dine in',
                f'Table {order.table_number}' if order.table_number else '')
    if order.customer_name:
        out += _row(order.customer_name, '')
    out += rule
    for line in order.lines:
        out += _row(f'{line.quantity} x {line.name.capitalize()}', money(line.line_total))
        for option in json.loads(line.options or '[]'):
            out += _row(f'  {option["name"]}', '')
        if line.note:
            out += _row(f'  {line.note}', '')
    out += rule

    if order.discount:
        out += _row(f'Discount {order.discount_percent}%', money(-order.discount))
    percent = f'{(order.tax_rate * 100).normalize():f}%'
    out += _row('Before tax', money(order.subtotal))
    out += _row(f'{shop.tax_label} {percent}', money(order.tax))
    out += BOLD_ON + _row('Total', money(order.total)) + BOLD_OFF
    out += _row(order.payment_method.capitalize(), money(order.amount_paid))
    if order.change_given:
        out += _row('Change', money(order.change_given))
    if order.status == 'refunded':
        out += BOLD_ON + _row('REFUNDED', money(-order.total)) + BOLD_OFF

    out += b'\n' + CENTER
    for line in textwrap.wrap(shop.receipt_footer or '', WIDTH):
        out += _text(line)
    return bytes(out + FEED_AND_CUT)
