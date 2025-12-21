"""
Database models for the Coffee Machine application.
Designed for scalability and production use.
"""
from app import db
from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint
from typing import Dict, Optional, Tuple
import bcrypt


class MenuItem(db.Model):
    """Menu item model representing available coffee drinks."""
    __tablename__ = 'menu_items'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)
    category = db.Column(db.String(50), default='coffee', nullable=False, index=True)
    water = db.Column(db.Integer, nullable=False, default=0)
    milk = db.Column(db.Integer, nullable=False, default=0)
    coffee = db.Column(db.Integer, nullable=False, default=0)
    cost = db.Column(db.Numeric(10, 2), nullable=False)
    is_available = db.Column(db.Boolean, default=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    transactions = db.relationship('Transaction', backref='menu_item', lazy=True, cascade='all, delete-orphan')
    
    __table_args__ = (
        CheckConstraint('water >= 0', name='check_water_non_negative'),
        CheckConstraint('milk >= 0', name='check_milk_non_negative'),
        CheckConstraint('coffee >= 0', name='check_coffee_non_negative'),
        CheckConstraint('cost >= 0', name='check_cost_non_negative'),
    )
    
    def to_dict(self) -> Dict:
        """Convert model to dictionary for JSON serialization."""
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'water': self.water,
            'milk': self.milk,
            'coffee': self.coffee,
            'cost': float(self.cost),
            'is_available': self.is_available,
            'ingredients': {
                'water': self.water,
                'milk': self.milk,
                'coffee': self.coffee
            }
        }
    
    def __repr__(self):
        return f'<MenuItem {self.name}>'


class Inventory(db.Model):
    """Inventory model tracking available resources."""
    __tablename__ = 'inventory'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    water = db.Column(db.Integer, nullable=False, default=0)
    milk = db.Column(db.Integer, nullable=False, default=0)
    coffee = db.Column(db.Integer, nullable=False, default=0)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        CheckConstraint('water >= 0', name='check_inv_water_non_negative'),
        CheckConstraint('milk >= 0', name='check_inv_milk_non_negative'),
        CheckConstraint('coffee >= 0', name='check_inv_coffee_non_negative'),
    )
    
    @classmethod
    def get_current(cls, for_update: bool = False) -> 'Inventory':
        """
        Get the current inventory (singleton pattern).
        Optionally lock the row for update to prevent race conditions.
        
        Note: Flask-SQLAlchemy manages transactions automatically.
        Don't commit here - let the request lifecycle handle it.
        """
        query = cls.query
        if for_update:
            query = query.with_for_update()
        inventory = query.first()
        if not inventory:
            inventory = cls(water=300, milk=200, coffee=100)
            db.session.add(inventory)
            # Don't commit here - Flask-SQLAlchemy will commit at end of request
            # If for_update was requested, we'll get it on the next query
            if for_update:
                # Flush to ensure the new inventory is available for locking
                db.session.flush()
                inventory = cls.query.with_for_update().first()
        return inventory
    
    def to_dict(self) -> Dict:
        """Convert model to dictionary for JSON serialization."""
        return {
            'water': self.water,
            'milk': self.milk,
            'coffee': self.coffee,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }
    
    def has_sufficient_resources(self, menu_item: MenuItem) -> Tuple[bool, Optional[str]]:
        """
        Check if inventory has sufficient resources for a menu item.
        Returns (is_sufficient, missing_resource).
        """
        if menu_item.water > self.water:
            return False, 'water'
        if menu_item.milk > self.milk:
            return False, 'milk'
        if menu_item.coffee > self.coffee:
            return False, 'coffee'
        return True, None
    
    def consume_resources(self, menu_item: MenuItem) -> None:
        """Deduct resources for a menu item."""
        self.water -= menu_item.water
        self.milk -= menu_item.milk
        self.coffee -= menu_item.coffee
        self.last_updated = datetime.utcnow()
    
    def add_resources(self, water: int = 0, milk: int = 0, coffee: int = 0) -> None:
        """Add resources to inventory."""
        self.water += water
        self.milk += milk
        self.coffee += coffee
        self.last_updated = datetime.utcnow()
    
    def __repr__(self):
        return f'<Inventory water={self.water} milk={self.milk} coffee={self.coffee}>'


class Transaction(db.Model):
    """Transaction model tracking all orders and payments."""
    __tablename__ = 'transactions'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_items.id'), nullable=False, index=True)
    amount_paid = db.Column(db.Numeric(10, 2), nullable=False)
    change_given = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    payment_method = db.Column(db.String(50), default='coins', nullable=False)
    status = db.Column(db.String(20), default='completed', nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    __table_args__ = (
        CheckConstraint('amount_paid >= 0', name='check_amount_paid_non_negative'),
        CheckConstraint('change_given >= 0', name='check_change_non_negative'),
        CheckConstraint("status IN ('completed', 'failed', 'refunded')", name='check_status_valid'),
    )
    
    def to_dict(self) -> Dict:
        """Convert model to dictionary for JSON serialization."""
        return {
            'id': self.id,
            'menu_item': self.menu_item.name if self.menu_item else None,
            'menu_item_id': self.menu_item_id,
            'amount_paid': float(self.amount_paid),
            'change_given': float(self.change_given),
            'payment_method': self.payment_method,
            'status': self.status,
            'created_at': self.created_at.isoformat()
        }
    
    @property
    def net_amount(self) -> Decimal:
        """Calculate net amount (amount paid - change)."""
        return self.amount_paid - self.change_given
    
    def __repr__(self):
        return f'<Transaction {self.id} - {self.menu_item_id} - ${self.amount_paid}>'


class User(db.Model):
    """User model for authentication with role-based access."""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='cashier', nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)
    
    __table_args__ = (
        CheckConstraint("role IN ('cashier', 'manager')", name='check_role_valid'),
    )
    
    def set_password(self, password: str) -> None:
        """Hash and set password."""
        salt = bcrypt.gensalt()
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
    
    def check_password(self, password: str) -> bool:
        """Verify password against hash."""
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))
    
    def to_dict(self) -> Dict:
        """Convert to dictionary (excluding password)."""
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None
        }
    
    @property
    def is_manager(self) -> bool:
        """Check if user has manager role."""
        return self.role == 'manager'
    
    def __repr__(self):
        return f'<User {self.username} ({self.role})>'


class ShopConfig(db.Model):
    """Shop configuration for branding and customization."""
    __tablename__ = 'shop_config'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_name = db.Column(db.String(200), default='Coffee Machine', nullable=False)
    logo_url = db.Column(db.String(500), nullable=True)
    primary_color = db.Column(db.String(7), default='#6F4E37', nullable=False)  # Hex color
    address = db.Column(db.String(500), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    email = db.Column(db.String(100), nullable=True)
    tax_rate = db.Column(db.Numeric(5, 4), default=0.08, nullable=False)  # 8% default
    currency_symbol = db.Column(db.String(5), default='$', nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    @classmethod
    def get_config(cls) -> 'ShopConfig':
        """Get shop configuration (singleton)."""
        config = cls.query.first()
        if not config:
            config = cls()
            db.session.add(config)
            db.session.commit()
        return config
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            'shop_name': self.shop_name,
            'logo_url': self.logo_url,
            'primary_color': self.primary_color,
            'address': self.address,
            'phone': self.phone,
            'email': self.email,
            'tax_rate': float(self.tax_rate),
            'currency_symbol': self.currency_symbol
        }
    
    def __repr__(self):
        return f'<ShopConfig {self.shop_name}>'

