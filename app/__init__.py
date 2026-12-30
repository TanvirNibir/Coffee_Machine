"""Coffee shop point of sale: Flask application factory."""
import logging
import uuid

from flask import Flask, g, has_request_context
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import MIGRATIONS_DIR, load_config
from app.extensions import cors, db, migrate


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.update(load_config())
    if app.config['TRUST_PROXY']:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db, directory=MIGRATIONS_DIR)
    cors.init_app(app, resources={
        r'/api/*': {'origins': app.config['ALLOWED_ORIGINS'], 'supports_credentials': True}})
    _configure_logging(app.config['LOG_LEVEL'])
    _add_request_hooks(app)

    from app.api import api_bp
    from app.pages import web_bp
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(web_bp)

    @app.cli.command('prepare-db')
    def prepare_db():
        """Create or upgrade the database. Run once before starting the server."""
        from app.database import prepare_database
        prepare_database()

    return app


def _add_request_hooks(app: Flask) -> None:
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


def _configure_logging(level: str) -> None:
    class RequestIdFilter(logging.Filter):
        def filter(self, record):
            record.request_id = getattr(g, 'request_id', '-') if has_request_context() else '-'
            return True

    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(name)s] [%(request_id)s] %(message)s'))
    logging.basicConfig(level=level, handlers=[handler])
