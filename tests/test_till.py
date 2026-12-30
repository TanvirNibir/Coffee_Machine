"""Selling, the barista queue and receipts."""
from decimal import Decimal

import pytest

from app.models import Order
from app.services import price_order
from tests.helpers import option, sell


def test_cart_is_one_order_with_quantities(kim, item):
    body = sell(kim, (item('croissant'), 3), (item('latte'), 1), order_type='take-away').get_json()['data']
    assert [(line['name'], line['quantity']) for line in body['items']] == [('croissant', 3), ('latte', 1)]
    assert (body['subtotal'], body['tax'], body['total']) == (13.0, 1.04, 14.04)
    assert body['cashier'] == 'kim'
    assert Order.query.count() == 1


def test_cash_change_and_short_cash(kim, item):
    short = sell(kim, (item('latte'), 1), method='cash', amount_paid=2.69)
    assert short.status_code == 400
    assert Order.query.count() == 0
    paid = sell(kim, (item('latte'), 1), method='cash', amount_paid=5).get_json()['data']
    assert (paid['total'], paid['change_given']) == (2.7, 2.3)


def test_retry_does_not_charge_twice(kim, item):
    first = sell(kim, (item('latte'), 1), client_ref='abc')
    again = sell(kim, (item('latte'), 1), client_ref='abc')
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.get_json()['data']['id'] == again.get_json()['data']['id']
    assert Order.query.count() == 1


def test_changed_price_stops_the_sale(kim, boss, item):
    latte = item('latte')
    boss.put(f'/admin/menu/{latte.id}', cost=4)
    assert sell(kim, (latte, 1), expected_total=2.7).status_code == 409
    assert Order.query.count() == 0


@pytest.mark.parametrize('lines, rate, inclusive, expected', [
    ('10.00', '0.135', False, ('10.00', '1.35', '11.35')),
    ('13.50', '0.135', True, ('11.89', '1.61', '13.50')),
    ('0.00', '0.08', True, ('0.00', '0.00', '0.00')),
])
def test_tax(lines, rate, inclusive, expected):
    assert price_order(Decimal(lines), Decimal(rate), inclusive) == tuple(map(Decimal, expected))


@pytest.mark.parametrize('bad', [
    {'items': []}, {'items': 'x'}, {'items': [{'menu_item_id': 1, 'quantity': 0}]},
    {'items': [{'menu_item_id': 1, 'quantity': -2}]}, {'items': [{'menu_item_id': 1}], 'payment_method': 'iou'},
    {'items': [{'menu_item_id': 1}], 'payment_method': 'cash', 'amount_paid': 'NaN'},
])
def test_bad_orders_are_refused(kim, bad):
    assert kim.post('/order', **bad).status_code == 400


def test_options_change_the_price_and_are_kept(kim, boss, item):
    line = {'menu_item_id': item('latte').id, 'quantity': 2, 'options': [option('Large'), option('Oat milk'), option('Vanilla')]}
    body = kim.post('/order', items=[line], payment_method='card').get_json()['data']
    assert body['items'][0]['unit_price'] == 4.1 and body['subtotal'] == 8.2
    assert boss.put('/admin/options', groups=[]).status_code == 200
    kept = kim.get('/orders').get_json()['data'][0]['items'][0]['options']
    assert [o['name'] for o in kept] == ['Large', 'Oat milk', 'Vanilla']


@pytest.mark.parametrize('product, names', [('latte', ['Regular', 'Large']), ('croissant', ['Large']), ('espresso', ['Oat milk'])])
def test_options_that_do_not_fit_are_refused(kim, item, product, names):
    line = {'menu_item_id': item(product).id, 'options': [option(name) for name in names]}
    assert kim.post('/order', items=[line], payment_method='card').status_code in (400, 409)


def test_discount_limit_for_cashiers(kim, boss, item, config):
    config(prices_include_tax=True)
    body = sell(kim, (item('croissant'), 1), discount_percent=10).get_json()['data']
    assert (body['discount'], body['total']) == (0.35, 3.15)
    assert sell(kim, (item('croissant'), 1), discount_percent=50).status_code == 403
    assert sell(boss, (item('croissant'), 1), discount_percent=100).get_json()['data']['total'] == 0
    assert boss.get('/reports/summary').get_json()['data']['discounts'] == 3.85


def test_barista_queue(kim, item):
    sell(kim, (item('cookie'), 1))  # nothing to make
    order_id = sell(kim, (item('latte'), 1)).get_json()['data']['id']
    queue = lambda: {k: [o['id'] for o in v] for k, v in kim.get('/queue').get_json()['data'].items()}
    assert queue() == {'making': [order_id], 'ready': []}
    kim.post(f'/orders/{order_id}/progress', step='ready')
    assert queue() == {'making': [], 'ready': [order_id]}
    kim.post(f'/orders/{order_id}/progress', step='collected')
    assert queue() == {'making': [], 'ready': []}
    assert kim.post(f'/orders/{order_id}/progress', step='eaten').status_code == 400


def test_refunded_orders_leave_the_queue(kim, boss, item):
    order_id = sell(kim, (item('latte'), 1)).get_json()['data']['id']
    boss.post(f'/orders/{order_id}/refund')
    assert kim.get('/queue').get_json()['data']['making'] == []


def test_thermal_receipt(kim, item, config):
    config(currency_symbol='€')
    order_id = sell(kim, (item('latte'), 2)).get_json()['data']['id']
    data = kim.get(f'/orders/{order_id}/escpos').data
    assert b'2 x Latte' in data and '€5.40'.encode('cp858') in data
