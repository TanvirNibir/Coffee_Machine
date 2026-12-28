import os
import pytest
from decimal import Decimal

from app import create_app, db
from app.models import MenuItem


@pytest.fixture(scope="function")
def app():
    os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
    os.environ['ADMIN_TOKEN'] = 'test-token'
    os.environ['FLASK_DEBUG'] = 'False'
    test_app = create_app('testing')
    test_app.config['TESTING'] = True
    with test_app.app_context():
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture(scope="function")
def client(app):
    return app.test_client()


def fetch_csrf(client):
    resp = client.get('/api/csrf-token')
    assert resp.status_code == 200
    return resp.get_json()['csrf_token']


def test_csrf_required_for_order(client):
    resp = client.post('/api/order', json={})
    assert resp.status_code == 403


def test_process_order_cart_success(client, app):
    csrf_token = fetch_csrf(client)
    with app.app_context():
        first_item = MenuItem.query.first()
        assert first_item is not None
        required_total = (first_item.cost * 1) * Decimal('1.08')
    
    payload = {
        'items': [{'menu_item_id': first_item.id, 'quantity': 1}],
        'amount_paid': float(required_total + Decimal('1.00')),
        'payment_method': 'cash'
    }
    resp = client.post('/api/order', json=payload, headers={'X-CSRF-Token': csrf_token})
    assert resp.status_code == 201
    body = resp.get_json()
    assert body['success'] is True
    assert body['data']['total'] >= float(required_total.quantize(Decimal('0.01')))


def test_admin_token_required(client):
    csrf_token = fetch_csrf(client)
    # Missing admin token should be rejected
    resp = client.get('/api/admin/menu', headers={'X-CSRF-Token': csrf_token})
    assert resp.status_code == 401 or resp.status_code == 503
    # With admin token
    resp_ok = client.get('/api/admin/menu', headers={'X-CSRF-Token': csrf_token, 'X-Admin-Token': 'test-token'})
    assert resp_ok.status_code == 200


def test_order_page_shows_order_count(client, app):
    assert '<span id="total-orders">0</span>' in client.get('/').get_data(as_text=True)
    with app.app_context():
        item_id = MenuItem.query.first().id
    resp = client.post(
        '/api/order',
        json={'items': [{'menu_item_id': item_id, 'quantity': 1}], 'amount_paid': 20, 'payment_method': 'card'},
        headers={'X-CSRF-Token': fetch_csrf(client)},
    )
    assert resp.status_code == 201
    assert '<span id="total-orders">1</span>' in client.get('/').get_data(as_text=True)
