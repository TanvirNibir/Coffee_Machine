import pytest

from app import create_app, db
from app.database import seed_defaults
from app.models import MenuItem, ShopConfig, User
from app.routes import throttle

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


@pytest.fixture
def empty_app(monkeypatch):
    """A new shop: tables exist, nobody has set it up yet."""
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///:memory:')
    monkeypatch.setenv('SECRET_KEY', 'test')
    monkeypatch.setenv('ADMIN_TOKEN', 'test-token')
    monkeypatch.delenv('SETUP_CODE', raising=False)
    app = create_app()
    throttle._failures.clear()
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def app(empty_app):
    seed_defaults()
    for name, role in (('boss', 'manager'), ('kim', 'cashier')):
        user = User(username=name, role=role)
        user.set_password(PASSWORD)
        db.session.add(user)
    db.session.commit()
    return empty_app


@pytest.fixture
def boss(app):
    return Client(app, 'boss')


@pytest.fixture
def kim(app):
    return Client(app, 'kim')


@pytest.fixture
def visitor(app):
    return Client(app)


@pytest.fixture
def item(app):
    return lambda name: MenuItem.query.filter_by(name=name).one()


@pytest.fixture
def config(app):
    def change(**values):
        shop = ShopConfig.get_config()
        for key, value in values.items():
            setattr(shop, key, value)
        db.session.commit()
    return change
