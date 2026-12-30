"""Menu items, their photos, and sizes and extras."""
import base64
import binascii
import re
from typing import Any, Dict, Optional

from flask import Response, request
from sqlalchemy.exc import IntegrityError

from app.api import api_bp
from app.api.access import login_required
from app.api.responses import fail, ok
from app.api.validation import BadInput, as_decimal, as_int, as_list, as_text, body
from app.extensions import db
from app.models import INGREDIENTS, MenuItem, Option, OptionGroup
from app.services import quantize_amount

MAX_PHOTO = 400_000  # characters of data URL; the browser shrinks photos before sending
PHOTO = re.compile(r'data:(image/(?:webp|jpeg|png));base64,([A-Za-z0-9+/]+=*)')


@api_bp.route('/menu/<int:item_id>/photo', methods=['GET'])
@login_required
def get_photo(item_id):
    item = db.get_or_404(MenuItem, item_id, description='Menu item not found')
    match = PHOTO.fullmatch(item.photo or '')
    if not match:
        return fail('No photo', 404)
    response = Response(base64.b64decode(match[2]), mimetype=match[1])
    response.set_etag(str(item.updated_at))
    response.headers['Cache-Control'] = 'private, max-age=60'
    return response.make_conditional(request)


def _as_photo(value: Any) -> Optional[str]:
    if not value:
        return None
    match = PHOTO.fullmatch(value) if isinstance(value, str) and len(value) <= MAX_PHOTO else None
    try:
        base64.b64decode(match[2], validate=True) if match else None
    except binascii.Error:
        match = None
    if not match:
        raise BadInput('That photo cannot be used. Try a smaller JPEG or PNG')
    return value


def _apply_menu_item(item: MenuItem, data: Dict) -> None:
    if 'name' in data:
        item.name = as_text(data['name'], 'Name', 100, required=True).lower()
    if 'category' in data:
        item.category = as_text(data['category'], 'Category', 50, required=True).lower()
    for name in INGREDIENTS:
        if name in data:
            setattr(item, name, as_int(data[name], name.capitalize()))
    if 'cost' in data:
        item.cost = quantize_amount(as_decimal(data['cost'], 'Price'))
    if 'stock' in data:
        item.stock = None if data['stock'] in (None, '') else as_int(data['stock'], 'Pieces in stock')
    if 'photo' in data:
        item.photo = _as_photo(data['photo'])
    if 'is_available' in data:
        item.is_available = bool(data['is_available'])


def _save_menu_item(item: MenuItem):
    try:
        db.session.commit()
    except IntegrityError:
        raise BadInput('There is already an item with that name')


@api_bp.route('/admin/menu', methods=['GET'])
@login_required(manager=True)
def admin_menu():
    with_photo = {row.id for row in db.session.query(MenuItem.id).filter(MenuItem.photo.isnot(None))}
    return ok([{**item.to_dict(), 'has_photo': item.id in with_photo}
               for item in MenuItem.query.order_by(MenuItem.category, MenuItem.id)])


@api_bp.route('/admin/menu', methods=['POST'])
@login_required(manager=True)
def admin_create_menu_item():
    data = body()
    item = MenuItem()
    _apply_menu_item(item, {**dict.fromkeys(INGREDIENTS, 0), 'category': 'coffee', 'name': '', 'cost': None, **data})
    db.session.add(item)
    _save_menu_item(item)
    return ok(item.to_dict(), 'Item added', 201)


@api_bp.route('/admin/menu/<int:item_id>', methods=['PUT'])
@login_required(manager=True)
def admin_update_menu_item(item_id):
    item = db.get_or_404(MenuItem, item_id, description='Menu item not found')
    _apply_menu_item(item, body())
    _save_menu_item(item)
    return ok(item.to_dict(), 'Item saved')


@api_bp.route('/admin/menu/<int:item_id>', methods=['DELETE'])
@login_required(manager=True)
def admin_delete_menu_item(item_id):
    """Remove from the menu. Past orders keep their own copy of name and price."""
    db.session.delete(db.get_or_404(MenuItem, item_id, description='Menu item not found'))
    db.session.commit()
    return ok(message='Item deleted')


@api_bp.route('/options', methods=['GET'])
@login_required
def list_options():
    return ok([group.to_dict() for group in OptionGroup.query.order_by(OptionGroup.position, OptionGroup.id)])


@api_bp.route('/admin/options', methods=['PUT'])
@login_required(manager=True)
def save_options():
    """Replace all choices at once. Past orders keep their own copy."""
    groups = []
    for position, data in enumerate(as_list(body().get('groups'), 'groups')):
        if not isinstance(data, dict):
            raise BadInput('groups must be a list of objects')
        sections = [as_text(s, 'Section', 50, required=True).lower() for s in as_list(data.get('sections'), 'sections')]
        if not sections or any(',' in section for section in sections):
            raise BadInput('Choose at least one menu section for each choice')
        group = OptionGroup(name=as_text(data.get('name'), 'Name', 40, required=True), position=position,
                            multiple=bool(data.get('multiple')), sections=','.join(sections),
                            only_with_milk=bool(data.get('only_with_milk')))
        for place, option in enumerate(as_list(data.get('options'), 'options')):
            if not isinstance(option, dict):
                raise BadInput('options must be a list of objects')
            group.options.append(Option(name=as_text(option.get('name'), 'Name', 40, required=True), position=place,
                                        price=quantize_amount(as_decimal(option.get('price') or 0, 'Price'))))
        if not group.options:
            raise BadInput(f'Add at least one answer to {group.name}')
        groups.append(group)
    for old in OptionGroup.query.all():
        db.session.delete(old)
    db.session.flush()
    db.session.add_all(groups)
    db.session.commit()
    return ok([group.to_dict() for group in groups], 'Choices saved')
