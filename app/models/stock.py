"""Ingredients on hand."""
from typing import Dict

from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.base import iso, utcnow

INGREDIENTS = ('water', 'milk', 'coffee')  # columns on both Inventory and MenuItem


class Inventory(db.Model):
    """Ingredients on hand (a single row)."""
    __tablename__ = 'inventory'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    water = db.Column(db.Integer, nullable=False, default=0)
    milk = db.Column(db.Integer, nullable=False, default=0)
    coffee = db.Column(db.Integer, nullable=False, default=0)
    low_water = db.Column(db.Integer, nullable=False, default=2000, server_default='2000')
    low_milk = db.Column(db.Integer, nullable=False, default=2000, server_default='2000')
    low_coffee = db.Column(db.Integer, nullable=False, default=500, server_default='500')
    last_updated = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint('water >= 0', name='check_inv_water_non_negative'),
        CheckConstraint('milk >= 0', name='check_inv_milk_non_negative'),
        CheckConstraint('coffee >= 0', name='check_inv_coffee_non_negative'),
    )

    @classmethod
    def get_current(cls) -> 'Inventory':
        inventory = cls.query.first()
        if not inventory:
            inventory = cls(water=0, milk=0, coffee=0)
            db.session.add(inventory)
            db.session.commit()
        return inventory

    def to_dict(self) -> Dict:
        return {
            'water': self.water,
            'milk': self.milk,
            'coffee': self.coffee,
            'low_water': self.low_water,
            'low_milk': self.low_milk,
            'low_coffee': self.low_coffee,
            'last_updated': iso(self.last_updated),
        }
