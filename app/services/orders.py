"""Selling, the barista queue, refunds and taking from stock."""
import json
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import case, func, or_, update
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import INGREDIENTS, Inventory, MenuItem, Option, Order, OrderLine, ShopConfig, User, utcnow
from app.services.pricing import price_order, quantize_amount


class OrderError(Exception):
    """A sale or refund that cannot go through. The message is shown to staff."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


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
