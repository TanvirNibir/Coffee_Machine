"""Signing in and permissions."""
from app.extensions import db
from app.models import MenuItem, User
from tests.helpers import PASSWORD, Client, sell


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
