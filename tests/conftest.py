import pytest

from app import create_app
from app.api.access import throttle
from app.database import seed_defaults
from app.extensions import db
from app.models import MenuItem, ShopConfig, User
from tests.helpers import PASSWORD, Client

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
