"""Business rules: pricing, selling, the barista queue, refunds, stock and reports."""
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from sqlalchemy import case, func, or_, update
from sqlalchemy.exc import IntegrityError

from app import db
from app.models import Inventory, MenuItem, Option, Order, OrderLine, ShopConfig, User, utcnow

CENT = Decimal('0.01')
INGREDIENTS = ('water', 'milk', 'coffee')


class OrderError(Exception):
    """A sale or refund that cannot go through. The message is shown to staff."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def quantize_amount(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def price_order(lines_total: Decimal, tax_rate: Decimal, inclusive: bool) -> Tuple[Decimal, Decimal, Decimal]:
    """Return (subtotal before tax, tax, total). static/js/app.js mirrors this for display."""
    if inclusive:
        tax = quantize_amount(lines_total * tax_rate / (1 + tax_rate))
        return lines_total - tax, tax, lines_total
    tax = quantize_amount(lines_total * tax_rate)
    return lines_total, tax, lines_total + tax


class OrderService:

    @staticmethod
    def place_order(items: List[Dict], payment_method: str, amount_paid: Optional[Decimal] = None,
                    user: Optional[User] = None, order_type: str = 'dine-in', customer_name: Optional[str] = None,
                    table_number: Optional[str] = None, client_ref: Optional[str] = None,
                    expected_total: Optional[Decimal] = None, discount_percent: int = 0) -> Tuple[Order, bool]:
        """Record a sale and take its ingredients from stock, all or nothing.

        Returns (order, created). `created` is False when client_ref was already
        used, which means the till is retrying a sale that did go through.
        """
        if client_ref:
            existing = Order.query.filter_by(client_ref=client_ref).first()
            if existing:
                return existing, False

        menu = {m.id: m for m in MenuItem.query.filter(MenuItem.id.in_({i['menu_item_id'] for i in items}))}
        options = {o.id: o for o in Option.query}
        lines = []
        for item in items:
            product = menu.get(item['menu_item_id'])
            if product is None:
                raise OrderError('An item on this order is no longer on the menu. Remove it and try again.', 409)
            if not product.is_available:
                raise OrderError(f'{product.name.capitalize()} is switched off in the menu.', 409)
            chosen = OrderService._options_for(product, item.get('options') or [], options)
            unit_price = product.cost + sum((option.price for option in chosen), Decimal('0'))
            lines.append(OrderLine(
                menu_item=product, name=product.name, category=product.category, unit_price=unit_price,
                quantity=item['quantity'], line_total=unit_price * item['quantity'], note=item.get('note') or None,
                options=json.dumps([{'name': o.name, 'price': float(o.price)} for o in chosen]) if chosen else None))

        config = ShopConfig.get_config()
        limit = 100 if user is None or user.is_manager else config.cashier_discount_limit
        if discount_percent > limit:
            raise OrderError(f'Discounts above {limit}% need a manager.', 403)
        items_total = sum((line.line_total for line in lines), Decimal('0'))
        discount = quantize_amount(items_total * discount_percent / 100)
        subtotal, tax, total = price_order(items_total - discount, config.tax_rate, config.prices_include_tax)
        if expected_total is not None and expected_total != total:
            raise OrderError('Prices have changed since this order was started. Check the new total.', 409)
        if payment_method == 'card':
            amount_paid = total
        elif amount_paid is None or amount_paid < total:
            raise OrderError(f'Not enough cash: {config.currency_symbol}{total:.2f} is due.')

        # Nothing to make: handed over right away, so it skips the barista queue
        to_make = any(getattr(line.menu_item, name) for line in lines for name in INGREDIENTS)
        order = Order(
            discount=discount, discount_percent=discount_percent, collected_at=None if to_make else utcnow(),
            client_ref=client_ref, user=user, order_type=order_type, customer_name=customer_name or None,
            table_number=table_number or None, subtotal=subtotal, tax=tax, total=total, tax_rate=config.tax_rate,
            prices_include_tax=config.prices_include_tax, payment_method=payment_method, amount_paid=amount_paid,
            change_given=amount_paid - total, lines=lines)
        try:
            with db.session.no_autoflush:
                OrderService._take_from_stock(lines, config.block_when_out)
            db.session.add(order)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            existing = Order.query.filter_by(client_ref=client_ref).first() if client_ref else None
            if existing:
                return existing, False
            raise
        except Exception:
            db.session.rollback()
            raise
        return order, True

    @staticmethod
    def _options_for(product: MenuItem, option_ids: List[int], options: Dict[int, Option]) -> List[Option]:
        chosen = [options.get(option_id) for option_id in dict.fromkeys(option_ids)]
        if any(option is None or not option.group.applies_to(product) for option in chosen):
            raise OrderError(f'A choice for {product.name} is no longer offered. Pick it again.', 409)
        single = [option.group_id for option in chosen if not option.group.multiple]
        if len(single) != len(set(single)):
            raise OrderError(f'Pick only one of each choice for {product.name}.')
        return sorted(chosen, key=lambda option: (option.group.position, option.position))

    @staticmethod
    def queue() -> Dict[str, List[Dict]]:
        """Orders still being made and orders waiting to be picked up, oldest first."""
        waiting = Order.query.filter(
            Order.collected_at.is_(None), Order.status == 'completed',
            Order.created_at >= utcnow() - timedelta(hours=12)).order_by(Order.id).all()
        return {'making': [o.to_dict() for o in waiting if o.ready_at is None],
                'ready': [o.to_dict() for o in waiting if o.ready_at is not None]}

    @staticmethod
    def move_in_queue(order_id: int, step: str) -> Order:
        order = db.session.get(Order, order_id)
        if order is None:
            raise OrderError('Order not found.', 404)
        if step == 'making':
            order.ready_at = order.collected_at = None
        elif step == 'ready':
            order.ready_at, order.collected_at = order.ready_at or utcnow(), None
        else:
            order.collected_at = utcnow()
        db.session.commit()
        return order

    @staticmethod
    def _take_from_stock(lines: List[OrderLine], block_when_out: bool) -> None:
        """Single UPDATE statements, so two tills can never sell the same last piece."""
        pieces: Dict[MenuItem, int] = defaultdict(int)
        needed = dict.fromkeys(INGREDIENTS, 0)
        for line in lines:
            pieces[line.menu_item] += line.quantity
            for name in INGREDIENTS:
                needed[name] += getattr(line.menu_item, name) * line.quantity

        for product, quantity in sorted(pieces.items(), key=lambda pair: pair[0].id):
            taken = db.session.execute(
                update(MenuItem)
                .where(MenuItem.id == product.id, or_(MenuItem.stock.is_(None), MenuItem.stock >= quantity))
                .values(stock=MenuItem.stock - quantity)
                .execution_options(synchronize_session=False))
            if not taken.rowcount:
                raise OrderError(f'Only {product.stock} {product.name} left.', 409)

        inventory = Inventory.get_current()
        columns = {name: getattr(Inventory, name) for name in INGREDIENTS}
        statement = update(Inventory).where(Inventory.id == inventory.id)
        if block_when_out:
            statement = statement.where(*(columns[name] >= needed[name] for name in INGREDIENTS))
        used = db.session.execute(statement.values(last_updated=utcnow(), **{
            name: case((column > needed[name], column - needed[name]), else_=0) for name, column in columns.items()
        }).execution_options(synchronize_session=False))
        if not used.rowcount:
            short = [name for name in INGREDIENTS if getattr(inventory, name) < needed[name]]
            raise OrderError(f'Not enough {" or ".join(short) or "stock"} for this order.', 409)

    @staticmethod
    def refund(order_id: int, user: Optional[User], reason: Optional[str]) -> Order:
        """Refund a whole order. Stock is not put back: the drink has been made."""
        order = db.session.get(Order, order_id)
        if order is None:
            raise OrderError('Order not found.', 404)
        changed = db.session.execute(
            update(Order)
            .where(Order.id == order_id, Order.status == 'completed')
            .values(status='refunded', refunded_at=utcnow(), refunded_by_id=user.id if user else None,
                    refund_reason=reason or None)
            .execution_options(synchronize_session=False))
        db.session.commit()
        if not changed.rowcount:
            raise OrderError('This order has already been refunded.', 409)
        db.session.refresh(order)
        return order

    @staticmethod
    def menu_for_till() -> List[Dict]:
        """Items on sale, each with `sold_out` worked out from current stock."""
        inventory = Inventory.get_current()
        block = ShopConfig.get_config().block_when_out
        sold = dict(db.session.query(OrderLine.menu_item_id, func.sum(OrderLine.quantity)).join(Order).filter(
            Order.status == 'completed', Order.created_at >= utcnow() - timedelta(days=30)
        ).group_by(OrderLine.menu_item_id).all())
        with_photo = {row.id for row in db.session.query(MenuItem.id).filter(MenuItem.photo.isnot(None))}
        result = []
        for item in MenuItem.query.filter_by(is_available=True).order_by(MenuItem.id):
            out = item.stock == 0 or (
                block and any(getattr(item, name) > getattr(inventory, name) for name in INGREDIENTS))
            result.append({**item.to_dict(), 'sold_out': out, 'has_photo': item.id in with_photo,
                           'sold': int(sold.get(item.id) or 0)})
        return result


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
