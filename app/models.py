"""
Database models for the Coffee Machine application.
Designed for scalability and production use.
"""
from app import db
from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint
from typing import Dict, Optional, Tuple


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
    def get_current(cls) -> 'Inventory':
        """Get the current inventory (singleton pattern)."""
        inventory = cls.query.first()
        if not inventory:
            inventory = cls(water=300, milk=200, coffee=100)
            db.session.add(inventory)
            db.session.commit()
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
        db.session.commit()
    
    def add_resources(self, water: int = 0, milk: int = 0, coffee: int = 0) -> None:
        """Add resources to inventory."""
        self.water += water
        self.milk += milk
        self.coffee += coffee
        self.last_updated = datetime.utcnow()
        db.session.commit()
    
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

