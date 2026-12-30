"""Money: rounding and tax."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Tuple

CENT = Decimal('0.01')


def quantize_amount(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def price_order(lines_total: Decimal, tax_rate: Decimal, inclusive: bool) -> Tuple[Decimal, Decimal, Decimal]:
    """Return (subtotal before tax, tax, total). app/static/js/app.js mirrors this for display."""
    if inclusive:
        tax = quantize_amount(lines_total * tax_rate / (1 + tax_rate))
        return lines_total - tax, tax, lines_total
    tax = quantize_amount(lines_total * tax_rate)
    return lines_total, tax, lines_total + tax
