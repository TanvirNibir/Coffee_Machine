"""Coffee shop point of sale: Flask application factory."""
import logging
import os
import re
import secrets
import uuid
from datetime import timedelta

from flask import Flask, g, has_request_context
from flask_cors import CORS
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.proxy_fix import ProxyFix

db = SQLAlchemy()
migrate = Migrate()
cors = CORS()

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def _env_flag(name: str) -> bool:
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


def _configure_logging(app: Flask) -> None:
    class RequestIdFilter(logging.Filter):
        def filter(self, record):
            record.request_id = getattr(g, 'request_id', '-') if has_request_context() else '-'
            return True

    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(name)s] [%(request_id)s] %(message)s'))
    logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO').upper(), handlers=[handler])


def create_app(config_name='development'):
    app = Flask(__name__, static_folder='../static', template_folder='../templates')
    app.config.update(
        SECRET_KEY=_secret_key(),
        SQLALCHEMY_DATABASE_URI=_database_url(),
        SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping': True},
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE=os.environ.get('SESSION_COOKIE_SAMESITE', 'Lax'),
        SESSION_COOKIE_SECURE=_env_flag('SESSION_COOKIE_SECURE'),
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        PREFERRED_URL_SCHEME=os.environ.get('PREFERRED_URL_SCHEME', 'https'),
        ADMIN_TOKEN=os.environ.get('ADMIN_TOKEN'),
        SETUP_CODE=os.environ.get('SETUP_CODE'),
    )
    if _env_flag('TRUST_PROXY'):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db, directory=os.path.join(ROOT, 'migrations'))
    allowed_origins = os.environ.get('ALLOWED_ORIGINS', 'http://localhost:8080').split(',')
    cors.init_app(app, resources={r"/api/*": {"origins": allowed_origins, "supports_credentials": True}})
    _configure_logging(app)

    @app.before_request
    def add_request_id():
        g.request_id = uuid.uuid4().hex[:12]

    @app.after_request
    def security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'same-origin')
        response.headers.setdefault(
            'Content-Security-Policy',
            "default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        return response

    from app.routes import api_bp, web_bp
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(web_bp)

    @app.cli.command('prepare-db')
    def prepare_db():
        """Create or upgrade the database. Run once before starting the server."""
        from app.database import prepare_database
        prepare_database()

    return app
