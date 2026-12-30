"""Settings, read from environment variables when the app is created."""
import os
import re
import secrets
from datetime import timedelta
from typing import Dict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MIGRATIONS_DIR = os.path.join(ROOT, 'migrations')


def env_flag(name: str) -> bool:
    return os.environ.get(name, 'False').lower() == 'true'


def _database_url() -> str:
    url = os.environ.get('DATABASE_URL')
    if not url:
        return f'sqlite:///{os.path.join(ROOT, "coffee_machine.db")}'
    # Hosts hand out postgres:// or postgresql://; name the driver we install,
    # because SQLAlchemy's default changed between versions
    return re.sub(r'^postgres(ql)?://', 'postgresql+psycopg2://', url)


def _secret_key() -> str:
    """SECRET_KEY from the environment, or a random one kept in instance/."""
    if os.environ.get('SECRET_KEY'):
        return os.environ['SECRET_KEY']
    path = os.path.join(ROOT, 'instance', 'secret_key')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path) as handle:
        return handle.read().strip()


def load_config() -> Dict:
    return dict(
        SECRET_KEY=_secret_key(),
        SQLALCHEMY_DATABASE_URI=_database_url(),
        SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping': True},
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE=os.environ.get('SESSION_COOKIE_SAMESITE', 'Lax'),
        SESSION_COOKIE_SECURE=env_flag('SESSION_COOKIE_SECURE'),
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        PREFERRED_URL_SCHEME=os.environ.get('PREFERRED_URL_SCHEME', 'https'),
        ADMIN_TOKEN=os.environ.get('ADMIN_TOKEN'),
        SETUP_CODE=os.environ.get('SETUP_CODE'),
        TRUST_PROXY=env_flag('TRUST_PROXY'),
        ALLOWED_ORIGINS=os.environ.get('ALLOWED_ORIGINS', 'http://localhost:8080').split(','),
        LOG_LEVEL=os.environ.get('LOG_LEVEL', 'INFO').upper(),
    )
