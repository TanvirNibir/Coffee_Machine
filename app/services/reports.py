"""Sales figures for a period."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import or_

from app.models import Order, ShopConfig, utcnow
from app.services.pricing import quantize_amount


class ReportService:

    @staticmethod
    def period_bounds(start: date, end: date) -> Tuple[datetime, datetime]:
        """UTC bounds [from, to) covering whole shop days, `end` included."""
        tz = ShopConfig.get_config().tz

        def midnight(day: date) -> datetime:
            return datetime.combine(day, time.min, tz).astimezone(timezone.utc).replace(tzinfo=None)

        return midnight(start), midnight(end + timedelta(days=1))

    @staticmethod
    def shop_today() -> date:
        return datetime.now(ShopConfig.get_config().tz).date()

    @staticmethod
    def orders(start: date, end: date, limit: int = 500) -> List[Dict]:
        """Orders sold or refunded in the period, newest first."""
        since, until = ReportService.period_bounds(start, end)
        query = Order.query.filter(or_(
            (Order.created_at >= since) & (Order.created_at < until),
            (Order.refunded_at >= since) & (Order.refunded_at < until),
        )).order_by(Order.id.desc()).limit(limit)
        return [order.to_dict() for order in query]

    @staticmethod
    def summary(start: date, end: date) -> Dict:
        """Takings for a period, next to the same weekdays just before it.

        A sale counts on the day it was made and a refund on the day the money
        went back, so the cash figure matches what is in the drawer that day.
        """
        days = (end - start).days + 1
        shift = timedelta(days=-(-days // 7) * 7)
        report = ReportService._totals(start, end)
        before = ReportService._totals(start - shift, end - shift)
        now = utcnow()
        if ReportService.period_bounds(start, end)[1] > now:
            # Half a day against a whole one says nothing, so stop at the same moment
            before['takings'] = ReportService._totals(start - shift, end - shift, until=now - shift)['takings']
        report['partial'] = ReportService.period_bounds(start, end)[1] > now
        report['previous'] = {key: before[key] for key in ('start', 'end', 'orders', 'takings', 'average', 'by_hour', 'by_day')}
        return report

    @staticmethod
    def _totals(start: date, end: date, until: Optional[datetime] = None) -> Dict:
        since, day_end = ReportService.period_bounds(start, end)
        until = until or day_end
        tz = ShopConfig.get_config().tz
        sold = Order.query.filter(Order.created_at >= since, Order.created_at < until).all()
        refunded = Order.query.filter(Order.refunded_at >= since, Order.refunded_at < until).all()

        zero = Decimal('0')
        by_method: Dict[str, Decimal] = defaultdict(lambda: zero)
        by_cashier: Dict[str, Dict] = {}
        by_item: Dict[str, Dict] = {}
        by_hour = [zero] * 24
        by_day = [zero] * ((end - start).days + 1)
        for sign, orders in ((1, sold), (-1, refunded)):
            for order in orders:
                by_method[order.payment_method] += sign * order.total
                for line in order.lines:
                    entry = by_item.setdefault(line.name, {'name': line.name, 'category': line.category,
                                                           'quantity': 0, 'revenue': zero})
                    entry['quantity'] += sign * line.quantity
                    entry['revenue'] += sign * line.line_total
        for order in sold:
            local = order.created_at.replace(tzinfo=timezone.utc).astimezone(tz)
            by_hour[local.hour] += order.total
            by_day[(local.date() - start).days] += order.total
            person = by_cashier.setdefault(order.user.username if order.user else 'Unknown', {'orders': 0, 'total': zero})
            person['orders'] += 1
            person['total'] += order.total

        gross = sum((o.total for o in sold), zero)
        refunds = sum((o.total for o in refunded), zero)
        tax = sum((o.tax for o in sold), zero) - sum((o.tax for o in refunded), zero)
        waits = [(o.ready_at - o.created_at).total_seconds() for o in sold if o.ready_at]
        return {
            'start': start.isoformat(),
            'end': end.isoformat(),
            'orders': len(sold),
            'gross': float(gross),
            'refunds': float(refunds),
            'refund_count': len(refunded),
            'discounts': float(sum((o.discount for o in sold), zero)),
            'takings': float(gross - refunds),
            'tax': float(tax),
            'average': float(quantize_amount(gross / len(sold))) if sold else 0.0,
            'average_wait': round(sum(waits) / len(waits)) if waits else None,  # seconds from order to ready
            'by_method': {name: float(value) for name, value in by_method.items()},
            'by_cashier': sorted(({'name': name, 'orders': p['orders'], 'total': float(p['total'])}
                                  for name, p in by_cashier.items()), key=lambda p: -p['total']),
            'by_item': sorted(({**e, 'revenue': float(e['revenue'])} for e in by_item.values()
                               if e['quantity'] or e['revenue']), key=lambda e: (-e['quantity'], e['name'])),
            'by_hour': [float(value) for value in by_hour],
            'by_day': [float(value) for value in by_day],
        }
