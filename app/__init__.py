"""
Coffee Machine Store Application
Production-ready web application for coffee store operations.
"""
from flask import Flask, g, has_request_context, current_app
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_cors import CORS
from datetime import datetime
import logging
import os
import secrets
import uuid
import re

# Initialize extensions
db = SQLAlchemy()
migrate = Migrate()
cors = CORS()

def create_app(config_name='development'):
    """Application factory pattern for clean architecture."""
    app = Flask(__name__, 
                static_folder='../static',
                template_folder='../templates')
    
    # Configuration
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    
    # Handle PostgreSQL URL format from Render and other providers
    database_url = os.environ.get('DATABASE_URL')
    if database_url:
        # Convert postgres:// to postgresql:// for SQLAlchemy
        if database_url.startswith('postgres://'):
            database_url = database_url.replace('postgres://', 'postgresql://', 1)
        app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    else:
        app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{os.path.join(os.path.dirname(__file__), "..", "coffee_machine.db")}'
    
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['JSON_SORT_KEYS'] = False
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = os.environ.get('SESSION_COOKIE_SAMESITE', 'Lax')
    app.config['SESSION_COOKIE_SECURE'] = os.environ.get('SESSION_COOKIE_SECURE', 'False').lower() == 'true'
    app.config['PREFERRED_URL_SCHEME'] = os.environ.get('PREFERRED_URL_SCHEME', 'https')
    app.config['FLASK_DEBUG'] = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    app.config['ADMIN_TOKEN'] = os.environ.get('ADMIN_TOKEN')
    allowed_origins = os.environ.get('ALLOWED_ORIGINS', 'http://localhost:8080').split(',')
    
    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r"/api/*": {"origins": allowed_origins, "supports_credentials": True}})
    
    # Basic structured logging with request-id defaults
    log_level = os.environ.get('LOG_LEVEL', 'INFO').upper()

    # Ensure every LogRecord has request_id, even for startup/werkzeug logs
    old_factory = logging.getLogRecordFactory()
    def record_factory(*args, **kwargs):
        record = old_factory(*args, **kwargs)
        if not hasattr(record, 'request_id'):
            if has_request_context():
                record.request_id = getattr(g, 'request_id', 'no-request-id')
            else:
                record.request_id = 'no-request-id'
        return record
    logging.setLogRecordFactory(record_factory)

    class RequestIdFilter(logging.Filter):
        """Ensure every log record has a request_id attribute."""
        def filter(self, record):
            if has_request_context():
                record.request_id = getattr(g, 'request_id', 'no-request-id')
            else:
                record.request_id = getattr(record, 'request_id', 'no-request-id')
            return True
    
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s %(levelname)s [%(name)s] [%(request_id)s] %(message)s'
    )
    app.logger.addFilter(RequestIdFilter())
    app.logger.setLevel(log_level)
    
    @app.before_request
    def add_request_id():
        """Attach a request-scoped correlation id for tracing."""
        g.request_id = str(uuid.uuid4())
        logging.LoggerAdapter(app.logger, {'request_id': g.request_id})
    
    # Register blueprints
    from app.routes import api_bp, web_bp
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(web_bp)
    
    # Create database tables (Flask-Migrate handles migrations in production)
    # Only use create_all() for development/testing
    with app.app_context():
        from app.models import MenuItem, Inventory, User, ShopConfig
        from sqlalchemy import inspect
        
        # Only create tables if using SQLite (dev)
        db_url = app.config['SQLALCHEMY_DATABASE_URI']
        if db_url.startswith('sqlite'):
            db.create_all()
        
        # Only initialize data if tables exist (migrations have been run)
        # This prevents errors during initial deployment when migrations haven't run yet
        inspector = inspect(db.engine)
        tables_exist = inspector.has_table('users') and inspector.has_table('menu_items')
        
        if tables_exist:
            # Initialize default data separately
            _initialize_default_data()
            # Ensure shop config exists
            ShopConfig.get_config()
        else:
            # Tables don't exist yet - migrations need to run first
            # This is expected on first deployment
            current_app.logger.info("Database tables not found - migrations need to run before initialization")
    
    return app

def _initialize_default_data():
    """Initialize database with default menu items, inventory, and admin user."""
    from app.models import MenuItem, Inventory, User
    
    try:
        # Always ensure admin user exists (separate from menu initialization)
        if User.query.filter_by(username='admin').first() is None:
            default_manager = User(
                username='admin',
                role='manager',
                is_active=True
            )
            default_manager.set_password('admin123')  # Should be changed on first login
            db.session.add(default_manager)
            db.session.commit()
    except Exception as e:
        current_app.logger.warning(f"Failed to initialize admin user: {e}")
        db.session.rollback()
    
    try:
        # Initialize menu items only if none exist
        if MenuItem.query.count() == 0:
            default_items = [
            # Coffee items
            MenuItem(name="latte", category="coffee", water=200, milk=150, coffee=24, cost=2.5, is_available=True),
            MenuItem(name="espresso", category="coffee", water=50, milk=0, coffee=18, cost=1.5, is_available=True),
            MenuItem(name="cappuccino", category="coffee", water=250, milk=50, coffee=24, cost=3.0, is_available=True),
            MenuItem(name="americano", category="coffee", water=250, milk=0, coffee=18, cost=2.0, is_available=True),
            MenuItem(name="mocha", category="coffee", water=200, milk=100, coffee=24, cost=3.5, is_available=True),
            MenuItem(name="flat white", category="coffee", water=200, milk=120, coffee=24, cost=3.2, is_available=True),
            MenuItem(name="macchiato", category="coffee", water=50, milk=50, coffee=18, cost=2.2, is_available=True),
            MenuItem(name="iced coffee", category="coffee", water=200, milk=0, coffee=24, cost=2.8, is_available=True),
            
            # Tea items
            MenuItem(name="green tea", category="tea", water=250, milk=0, coffee=0, cost=2.0, is_available=True),
            MenuItem(name="black tea", category="tea", water=250, milk=0, coffee=0, cost=2.0, is_available=True),
            MenuItem(name="chai latte", category="tea", water=200, milk=150, coffee=0, cost=3.0, is_available=True),
            MenuItem(name="earl grey", category="tea", water=250, milk=0, coffee=0, cost=2.5, is_available=True),
            MenuItem(name="herbal tea", category="tea", water=250, milk=0, coffee=0, cost=2.2, is_available=True),
            MenuItem(name="iced tea", category="tea", water=250, milk=0, coffee=0, cost=2.5, is_available=True),
            
            # Snacks
            MenuItem(name="croissant", category="snack", water=0, milk=0, coffee=0, cost=3.5, is_available=True),
            MenuItem(name="muffin", category="snack", water=0, milk=0, coffee=0, cost=2.8, is_available=True),
            MenuItem(name="bagel", category="snack", water=0, milk=0, coffee=0, cost=3.0, is_available=True),
            MenuItem(name="cookie", category="snack", water=0, milk=0, coffee=0, cost=1.5, is_available=True),
            MenuItem(name="sandwich", category="snack", water=0, milk=0, coffee=0, cost=5.5, is_available=True),
            MenuItem(name="brownie", category="snack", water=0, milk=0, coffee=0, cost=2.5, is_available=True),
            ]
            
            for item_data in default_items:
                db.session.add(item_data)
            db.session.commit()
    except Exception as e:
        current_app.logger.warning(f"Failed to initialize menu items: {e}")
        db.session.rollback()
    
    try:
        # Default inventory (only if it doesn't exist)
        if Inventory.query.first() is None:
            default_inventory = Inventory(
                water=300,
                milk=200,
                coffee=100
            )
            db.session.add(default_inventory)
            db.session.commit()
    except Exception as e:
        current_app.logger.warning(f"Failed to initialize inventory: {e}")
        db.session.rollback()

