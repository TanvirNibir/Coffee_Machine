"""Ingredients on hand."""
from app.api import api_bp
from app.api.access import login_required
from app.api.responses import ok
from app.api.validation import as_int, body
from app.extensions import db
from app.models import INGREDIENTS, Inventory


@api_bp.route('/inventory', methods=['GET'])
@login_required
def get_inventory():
    return ok(Inventory.get_current().to_dict())


@api_bp.route('/inventory', methods=['PUT'])
@login_required(manager=True)
def update_inventory():
    """Set counted amounts and low-stock warning levels."""
    data, inventory = body(), Inventory.get_current()
    for field in (*INGREDIENTS, *(f'low_{name}' for name in INGREDIENTS)):
        if field in data:
            setattr(inventory, field, as_int(data[field], field.replace('_', ' ').capitalize()))
    db.session.commit()
    return ok(inventory.to_dict(), 'Stock updated')


@api_bp.route('/inventory/add', methods=['POST'])
@login_required(manager=True)
def add_to_inventory():
    data, inventory = body(), Inventory.get_current()
    for name in INGREDIENTS:
        # Added in SQL so a sale made at the same moment is not lost
        setattr(inventory, name, getattr(Inventory, name) + as_int(data.get(name, 0), name.capitalize()))
    db.session.commit()
    return ok(inventory.to_dict(), 'Delivery added')
