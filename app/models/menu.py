"""What the shop sells, and the choices staff can make for a drink."""
from typing import Dict

from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.base import utcnow


class MenuItem(db.Model):
    """Something the shop sells, with its recipe and an optional piece count."""
    __tablename__ = 'menu_items'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)
    category = db.Column(db.String(50), default='coffee', nullable=False, index=True)
    water = db.Column(db.Integer, nullable=False, default=0)
    milk = db.Column(db.Integer, nullable=False, default=0)
    coffee = db.Column(db.Integer, nullable=False, default=0)
    cost = db.Column(db.Numeric(10, 2), nullable=False)
    stock = db.Column(db.Integer, nullable=True)  # pieces left; NULL means not counted
    is_available = db.Column(db.Boolean, default=True, nullable=False, index=True)
    photo = db.deferred(db.Column(db.Text))  # the shop's own photo as a data URL
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint('water >= 0', name='check_water_non_negative'),
        CheckConstraint('milk >= 0', name='check_milk_non_negative'),
        CheckConstraint('coffee >= 0', name='check_coffee_non_negative'),
        CheckConstraint('cost >= 0', name='check_cost_non_negative'),
        CheckConstraint('stock >= 0', name='check_stock_non_negative'),
    )

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'water': self.water,
            'milk': self.milk,
            'coffee': self.coffee,
            'cost': float(self.cost),
            'stock': self.stock,
            'is_available': self.is_available,
        }


class OptionGroup(db.Model):
    """A choice staff make for a drink, such as size, milk or extras."""
    __tablename__ = 'option_groups'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(40), nullable=False)
    multiple = db.Column(db.Boolean, default=False, nullable=False)  # False: exactly one, the first by default
    sections = db.Column(db.String(300), default='coffee', nullable=False)  # comma separated menu sections
    only_with_milk = db.Column(db.Boolean, default=False, nullable=False)
    position = db.Column(db.Integer, default=0, nullable=False)

    options = db.relationship('Option', backref='group', lazy='selectin',
                              cascade='all, delete-orphan', order_by='Option.position')

    def applies_to(self, item: MenuItem) -> bool:
        return item.category in self.sections.split(',') and (item.milk > 0 or not self.only_with_milk)

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'multiple': self.multiple,
            'sections': self.sections.split(','),
            'only_with_milk': self.only_with_milk,
            'options': [{'id': o.id, 'name': o.name, 'price': float(o.price)} for o in self.options],
        }


class Option(db.Model):
    """One answer in an option group, with what it adds to the price."""
    __tablename__ = 'options'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    group_id = db.Column(db.Integer, db.ForeignKey('option_groups.id', name='fk_options_group'),
                         nullable=False, index=True)
    name = db.Column(db.String(40), nullable=False)
    price = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    position = db.Column(db.Integer, default=0, nullable=False)

    __table_args__ = (CheckConstraint('price >= 0', name='check_option_price_non_negative'),)
