"""Shared by the tests."""
from app.models import Option

PASSWORD = 'flat-white-9'


class Client:
    """Test client that is signed in and sends the CSRF token by itself."""

    def __init__(self, app, username=None):
        self.http = app.test_client()
        self.token = self.http.get('/api/csrf-token').get_json()['csrf_token']
        if username:
            response = self.post('/auth/login', username=username, password=PASSWORD)
            assert response.status_code == 200
            self.token = response.get_json()['csrf_token']

    def _send(self, method, path, data):
        return self.http.open(f'/api{path}', method=method, json=data, headers={'X-CSRF-Token': self.token})

    def get(self, path):
        return self.http.get(f'/api{path}')

    def post(self, path, **data):
        return self._send('POST', path, data)

    def put(self, path, **data):
        return self._send('PUT', path, data)

    def delete(self, path):
        return self._send('DELETE', path, None)


def sell(client, *lines, method='card', **extra):
    items = [{'menu_item_id': item.id, 'quantity': quantity} for item, quantity in lines]
    return client.post('/order', items=items, payment_method=method, **extra)


def option(name):
    return Option.query.filter_by(name=name).one().id
