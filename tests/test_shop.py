from datetime import date, datetime
from decimal import Decimal

import pytest

from app import db
from app.models import Inventory, MenuItem, Order, User
from app.services import ReportService, price_order
from tests.conftest import PASSWORD, Client


def sell(client, *lines, method='card', **extra):
    items = [{'menu_item_id': item.id, 'quantity': quantity} for item, quantity in lines]
    return client.post('/order', items=items, payment_method=method, **extra)


# --- selling ---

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


def test_fractional_tax_rate_is_kept(boss):
    assert boss.put('/shop-config', tax_rate=0.135).get_json()['data']['tax_rate'] == 0.135


@pytest.mark.parametrize('bad', [
    {'items': []}, {'items': 'x'}, {'items': [{'menu_item_id': 1, 'quantity': 0}]},
    {'items': [{'menu_item_id': 1, 'quantity': -2}]}, {'items': [{'menu_item_id': 1}], 'payment_method': 'iou'},
    {'items': [{'menu_item_id': 1}], 'payment_method': 'cash', 'amount_paid': 'NaN'},
])
def test_bad_orders_are_refused(kim, bad):
    assert kim.post('/order', **bad).status_code == 400


# --- stock ---

def test_counted_items_sell_out(kim, item):
    muffin = item('muffin')
    muffin.stock = 2
    db.session.commit()
    assert sell(kim, (muffin, 3)).status_code == 409
    assert sell(kim, (muffin, 2)).status_code == 201
    assert item('muffin').stock == 0
    assert next(i for i in kim.get('/menu').get_json()['data'] if i['name'] == 'muffin')['sold_out']


def test_ingredients_block_only_when_asked(kim, item, config):
    stock = Inventory.get_current()
    stock.milk = 100
    db.session.commit()
    config(block_when_out=True)
    refused = sell(kim, (item('muffin'), 1), (item('latte'), 1))
    assert refused.status_code == 409 and 'milk' in refused.get_json()['error']
    assert Inventory.get_current().water == 20000
    config(block_when_out=False)
    assert sell(kim, (item('latte'), 1)).status_code == 201
    assert (Inventory.get_current().milk, Inventory.get_current().water) == (0, 19960)


# --- history and refunds ---

def test_deleting_an_item_keeps_its_sales(kim, boss, item):
    croissant = item('croissant')
    sell(kim, (croissant, 2))
    before = boss.get('/reports/summary').get_json()['data']
    assert boss.delete(f'/admin/menu/{croissant.id}').status_code == 200
    assert boss.get('/reports/summary').get_json()['data'] == before
    assert before['by_item'][0]['quantity'] == 2


def test_refund_once_and_only_by_a_manager(kim, boss, item):
    order_id = sell(kim, (item('latte'), 1), method='cash', amount_paid=2.7).get_json()['data']['id']
    assert kim.post(f'/orders/{order_id}/refund').status_code == 403
    assert boss.post(f'/orders/{order_id}/refund', reason='spilled').get_json()['data']['refunded_by'] == 'boss'
    assert boss.post(f'/orders/{order_id}/refund').status_code == 409
    report = boss.get('/reports/summary').get_json()['data']
    assert (report['gross'], report['refunds'], report['takings'], report['by_method']) == (2.7, 2.7, 0, {'cash': 0})


def test_refund_counts_on_the_day_the_money_goes_back(app, kim, boss, item):
    order_id = sell(kim, (item('latte'), 1)).get_json()['data']['id']
    order = db.session.get(Order, order_id)
    order.created_at = datetime(2026, 1, 5, 12)
    db.session.commit()
    boss.post(f'/orders/{order_id}/refund')
    assert ReportService.summary(date(2026, 1, 5), date(2026, 1, 5))['takings'] == 2.7
    today = ReportService.shop_today()
    assert ReportService.summary(today, today)['takings'] == -2.7


def test_days_follow_the_shop_clock(app, kim, boss, item, config):
    config(timezone='Europe/Helsinki')
    order = db.session.get(Order, sell(kim, (item('latte'), 1)).get_json()['data']['id'])
    order.created_at = datetime(2026, 1, 5, 22, 30)  # 00:30 on the 6th in Helsinki
    db.session.commit()
    assert ReportService.summary(date(2026, 1, 5), date(2026, 1, 5))['orders'] == 0
    sixth = ReportService.summary(date(2026, 1, 6), date(2026, 1, 6))
    assert sixth['orders'] == 1 and sixth['by_hour'][0] == 2.7


def test_exports(kim, boss, item, config):
    config(currency_symbol='€')
    sell(kim, (item('latte'), 2))
    text = boss.get('/reports/export?format=csv').get_data(as_text=True)
    assert 'Latte,coffee,2,5.00' in text and '€' in text
    assert boss.get('/reports/export?format=pdf').data.startswith(b'%PDF')
    assert boss.get('/reports/export?format=csv&start_date=nope').status_code == 400


def test_thermal_receipt(kim, item, config):
    config(currency_symbol='€')
    order_id = sell(kim, (item('latte'), 2)).get_json()['data']['id']
    data = kim.get(f'/orders/{order_id}/escpos').data
    assert b'2 x Latte' in data and '€5.40'.encode('cp858') in data


# --- access ---

def test_signed_out_visitors_get_nothing(visitor, item):
    assert sell(visitor, (item('latte'), 1)).status_code == 401
    for path in ('/menu', '/orders', '/shop-config', '/reports/summary', '/admin/users'):
        assert visitor.get(path).status_code == 401
    assert visitor.http.get('/').headers['Location'] == '/login'


def test_cashiers_stay_out_of_the_back_office(kim):
    for path in ('/admin/menu', '/admin/users', '/reports/summary', '/reports/export'):
        assert kim.get(path).status_code == 403
    assert kim.put('/shop-config', shop_name='x').status_code == 403
    assert kim.http.get('/admin').headers['Location'] == '/'


def test_csrf_is_required(kim):
    assert kim.http.post('/api/order', json={}).status_code == 403


def test_admin_token(visitor):
    assert visitor.http.get('/api/admin/menu', headers={'X-Admin-Token': 'wrong'}).status_code == 401
    assert visitor.http.get('/api/admin/menu', headers={'X-Admin-Token': 'test-token'}).status_code == 200


def test_old_default_password_must_be_replaced(app):
    admin = User(username='admin', role='manager')
    admin.set_password('admin123')
    db.session.add(admin)
    db.session.commit()
    client = Client(app)
    client.token = client.post('/auth/login', username='admin', password='admin123').get_json()['csrf_token']
    assert client.get('/menu').status_code == 403
    assert client.http.get('/').headers['Location'] == '/password'
    assert client.post('/auth/password', current_password='admin123', new_password='admin123').status_code == 400
    assert client.post('/auth/password', current_password='admin123', new_password='ristretto-7').status_code == 200
    assert client.get('/menu').status_code == 200


def test_password_guessing_is_slowed(visitor):
    codes = [visitor.post('/auth/login', username='kim', password='nope').status_code for _ in range(9)]
    assert codes == [401] * 8 + [429]


def test_switched_off_staff_lose_access(boss, kim):
    kim_id = User.query.filter_by(username='kim').one().id
    assert boss.put(f'/admin/users/{kim_id}', is_active=False).status_code == 200
    assert kim.get('/menu').status_code == 401


def test_first_run_setup_works_once(empty_app):
    client = Client(empty_app)
    assert client.http.get('/login').headers['Location'] == '/setup'
    details = dict(username='tanvir', password=PASSWORD, shop_name='Harbour', currency_symbol='€',
                   tax_rate=0.135, prices_include_tax=True, timezone='Europe/Helsinki')
    empty_app.config['SETUP_CODE'] = 'letmein'
    assert client.post('/setup', **details).status_code == 403
    assert client.post('/setup', setup_code='letmein', **details).status_code == 201
    assert MenuItem.query.count() == 20
    assert Client(empty_app).post('/setup', setup_code='letmein', **details).status_code == 409


def test_bad_menu_items_are_refused(boss, item):
    assert boss.post('/admin/menu', name='latte', cost=1).status_code == 400
    assert boss.post('/admin/menu', name='', cost=1).status_code == 400
    assert boss.post('/admin/menu', name='cortado').status_code == 400
    assert boss.post('/admin/menu', name='Cortado', cost='2.80', milk=60, water=40, coffee=18).status_code == 201
    assert item('cortado').cost == Decimal('2.80')


# --- sizes, discounts, queue, pictures ---

def option(name):
    from app.models import Option
    return Option.query.filter_by(name=name).one().id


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


def test_item_photo(boss, kim, item):
    latte = item('latte').id
    pixel = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    assert boss.put(f'/admin/menu/{latte}', photo=pixel).status_code == 200
    assert kim.get(f'/menu/{latte}/photo').mimetype == 'image/png'
    assert next(i for i in kim.get('/menu').get_json()['data'] if i['id'] == latte)['has_photo']
    for bad in ('data:text/html;base64,PGI+', 'https://example.com/x.png', 'data:image/png;base64,' + 'A' * 500_000):
        assert boss.put(f'/admin/menu/{latte}', photo=bad).status_code == 400
    assert boss.put(f'/admin/menu/{latte}', photo=None).status_code == 200
    assert kim.get(f'/menu/{latte}/photo').status_code == 404


def test_comparison_with_last_week(app, kim, item):
    from datetime import timedelta
    order = db.session.get(Order, sell(kim, (item('latte'), 1)).get_json()['data']['id'])
    order.created_at -= timedelta(days=7)
    db.session.commit()
    today = ReportService.shop_today()
    report = ReportService.summary(today, today)
    assert report['takings'] == 0 and report['previous']['takings'] == 2.7
    assert report['partial']
    order.created_at += timedelta(hours=1)  # later that day last week does not count yet
    db.session.commit()
    if order.created_at < ReportService.period_bounds(today, today)[1] - timedelta(days=7):
        assert ReportService.summary(today, today)['previous']['takings'] == 0
    order.created_at -= timedelta(days=7)  # clear of the week, whatever the time of day
    db.session.commit()
    assert ReportService.summary(today - timedelta(days=6), today)['by_day'] == [0] * 7


@pytest.mark.parametrize('colour, text, deep', [('#17402F', '#FFFFFF', '#102D21'), ('#FFE08A', '#1A1A1A', '#FFE9AD')])
def test_any_brand_colour_stays_readable(boss, colour, text, deep):
    boss.put('/shop-config', primary_color=colour)
    page = boss.http.get('/').get_data(as_text=True)
    assert f'--on-brand: {text}; --brand-deep: {deep}' in page
