"""Selling, the barista queue, refunds and receipts."""
from flask import Response, g

from app.api import api_bp
from app.api.access import login_required
from app.api.responses import ok
from app.api.validation import BadInput, as_decimal, as_int, as_list, as_text, body, report_period
from app.documents.receipt import generate_receipt
from app.extensions import db
from app.models import Order, ShopConfig
from app.services import OrderService, ReportService, quantize_amount

PAYMENT_METHODS = {'cash', 'card', 'coins'}  # 'coins' is no longer offered by the till
ORDER_TYPES = {'dine-in', 'take-away'}


@api_bp.route('/menu', methods=['GET'])
@login_required
def get_menu():
    return ok(OrderService.menu_for_till())


@api_bp.route('/order', methods=['POST'])
@login_required
def create_order():
    data = body()
    items = data.get('items')
    if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
        raise BadInput('items must be a non-empty list')
    if len(items) > 200:
        raise BadInput('Too many lines on one order')
    method = str(data.get('payment_method', 'cash')).lower()
    if method not in PAYMENT_METHODS:
        raise BadInput('payment_method must be cash or card')
    order_type = str(data.get('order_type', 'dine-in'))
    if order_type not in ORDER_TYPES:
        raise BadInput('order_type must be dine-in or take-away')
    paid, expected = data.get('amount_paid'), data.get('expected_total')

    order, created = OrderService.place_order(
        items=[{
            'menu_item_id': as_int(i.get('menu_item_id'), 'menu_item_id', 1),
            'quantity': as_int(i.get('quantity', 1), 'quantity', 1, 999),
            'note': as_text(i.get('note'), 'Note', 80),
            'options': [as_int(o, 'option', 1) for o in as_list(i.get('options'), 'options')],
        } for i in items],
        discount_percent=as_int(data.get('discount_percent', 0), 'Discount', 0, 100),
        payment_method=method,
        amount_paid=None if paid is None else quantize_amount(as_decimal(paid, 'amount_paid')),
        expected_total=None if expected is None else quantize_amount(as_decimal(expected, 'expected_total')),
        user=g.current_user,
        order_type=order_type,
        customer_name=as_text(data.get('customer_name'), 'Name', 80),
        table_number=as_text(data.get('table_number'), 'Table', 20),
        client_ref=as_text(data.get('client_ref'), 'client_ref', 64),
    )
    return ok(order.to_dict(), status=201 if created else 200)


@api_bp.route('/orders', methods=['GET'])
@login_required
def list_orders():
    """Orders for a period. Cashiers always get today's."""
    start, end = report_period()
    if not g.current_user.is_manager:
        start = end = ReportService.shop_today()
    return ok(ReportService.orders(start, end))


@api_bp.route('/queue', methods=['GET'])
@login_required
def get_queue():
    return ok(OrderService.queue())


@api_bp.route('/orders/<int:order_id>/progress', methods=['POST'])
@login_required
def move_order(order_id):
    step = body().get('step')
    if step not in ('making', 'ready', 'collected'):
        raise BadInput('step must be making, ready or collected')
    return ok(OrderService.move_in_queue(order_id, step).to_dict())


@api_bp.route('/orders/<int:order_id>/refund', methods=['POST'])
@login_required(manager=True)
def refund_order(order_id):
    reason = as_text(body().get('reason'), 'Reason', 200)
    return ok(OrderService.refund(order_id, g.current_user, reason).to_dict(), 'Order refunded')


@api_bp.route('/orders/<int:order_id>/escpos', methods=['GET'])
@login_required
def print_receipt(order_id):
    """Raw bytes for an ESC/POS thermal printer."""
    order = db.get_or_404(Order, order_id, description='Order not found')
    return Response(generate_receipt(order, ShopConfig.get_config()), mimetype='application/octet-stream',
                    headers={'Content-Disposition': f'attachment; filename=receipt_{order_id}.prn'})
