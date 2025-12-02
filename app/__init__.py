"""
Coffee Machine Store Application
Production-ready web application for coffee store operations.
"""
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from datetime import datetime
import os

# Initialize extensions
db = SQLAlchemy()
cors = CORS()

def create_app(config_name='development'):
    """Application factory pattern for clean architecture."""
    app = Flask(__name__, 
                static_folder='../static',
                template_folder='../templates')
    
    # Configuration
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
        'DATABASE_URL', 
        f'sqlite:///{os.path.join(os.path.dirname(__file__), "..", "coffee_machine.db")}'
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['JSON_SORT_KEYS'] = False
    
    # Initialize extensions
    db.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": "*"}})
    
    # Register blueprints
    from app.routes import api_bp, web_bp
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(web_bp)
    
    # Create database tables
    with app.app_context():
        db.create_all()
        # Initialize default data if needed
        from app.models import MenuItem, Inventory
        if MenuItem.query.count() == 0:
            _initialize_default_data()
    
    return app

def _initialize_default_data():
    """Initialize database with default menu items and inventory."""
    from app.models import MenuItem, Inventory
    
    # Default menu items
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
    
    # Only add items that don't already exist
    for item_data in default_items:
        existing = MenuItem.query.filter_by(name=item_data.name).first()
        if not existing:
            db.session.add(item_data)
    
    # Default inventory (only if it doesn't exist)
    existing_inventory = Inventory.query.first()
    if not existing_inventory:
        default_inventory = Inventory(
            water=300,
            milk=200,
            coffee=100
        )
        db.session.add(default_inventory)
    
    db.session.commit()

