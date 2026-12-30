"""Database models. Import them from here, so every table is registered."""
from app.models.base import utcnow
from app.models.menu import MenuItem, Option, OptionGroup
from app.models.order import Order, OrderLine
from app.models.shop import ShopConfig
from app.models.stock import INGREDIENTS, Inventory
from app.models.user import ROLES, User

__all__ = ['INGREDIENTS', 'Inventory', 'MenuItem', 'Option', 'OptionGroup', 'Order', 'OrderLine', 'ROLES',
           'ShopConfig', 'User', 'utcnow']
