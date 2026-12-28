"""HTTP layer: JSON API under /api and the HTML pages."""
import base64
import binascii
import csv
import functools
import hmac
import io
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

from flask import (Blueprint, Response, current_app, g, jsonify, redirect, render_template, request, session,
                   url_for)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from app import db
from app.database import seed_defaults
from app.models import Inventory, MenuItem, Option, OptionGroup, Order, ShopConfig, User, utcnow
from app.printing import generate_receipt
from app.services import INGREDIENTS, OrderError, OrderService, ReportService, quantize_amount

api_bp = Blueprint('api', __name__)
web_bp = Blueprint('web', __name__)

WRITE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}
PAYMENT_METHODS = {'cash', 'card', 'coins'}  # 'coins' is no longer offered by the till
ORDER_TYPES = {'dine-in', 'take-away'}
ROLES = {'cashier', 'manager'}
OLD_DEFAULT_PASSWORD = 'admin123'
MIN_PASSWORD = 8
MAX_AMOUNT = Decimal('99999999.99')
MAX_PHOTO = 400_000  # characters of data URL; the browser shrinks photos before sending
PHOTO = re.compile(r'data:(image/(?:webp|jpeg|png));base64,([A-Za-z0-9+/]+=*)')


class BadInput(ValueError):
    """Invalid request data. The message is shown to staff."""


# --- responses -------------------------------------------------------------

def ok(data: Any = None, message: Optional[str] = None, status: int = 200, **extra):
    body = {'success': True, **extra}
    if data is not None:
        body['data'] = data
    if message:
        body['message'] = message
    return jsonify(body), status


def fail(error: str, status: int):
    return jsonify({'success': False, 'error': error}), status


@api_bp.errorhandler(BadInput)
def _bad_input(error):
    db.session.rollback()
    return fail(str(error), 400)


@api_bp.errorhandler(OrderError)
def _order_error(error):
    return fail(str(error), error.status)


@api_bp.errorhandler(HTTPException)
def _http_error(error):
    return fail(error.description, error.code)


@api_bp.errorhandler(Exception)
def _unexpected(error):
    db.session.rollback()
    current_app.logger.exception('Unhandled error on %s %s', request.method, request.path)
    return fail('Something went wrong on the server. Nothing was saved.', 500)


# --- input -----------------------------------------------------------------

def body() -> Dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadInput('No data provided')
    return data


def as_int(value: Any, field: str, low: int = 0, high: int = 10_000_000) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise BadInput(f'{field} must be a whole number')
    if not low <= number <= high:
        raise BadInput(f'{field} must be at least {low}' if number < low else f'{field} is too large')
    return number


def as_decimal(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise BadInput(f'{field} must be a number')
    if not number.is_finite() or number < 0 or number > MAX_AMOUNT:
        raise BadInput(f'{field} must be a positive number')
    return number


def as_text(value: Any, field: str, limit: int, required: bool = False) -> Optional[str]:
    cleaned = '' if value is None else str(value).strip()
    if required and not cleaned:
        raise BadInput(f'{field} is required')
    if len(cleaned) > limit:
        raise BadInput(f'{field} can be at most {limit} characters')
    return cleaned or None


def as_list(value: Any, field: str) -> List:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 50:
        raise BadInput(f'{field} must be a list')
    return value


def as_password(value: Any) -> str:
    password = value if isinstance(value, str) else ''
    if len(password) < MIN_PASSWORD:
        raise BadInput(f'Use a password of at least {MIN_PASSWORD} characters')
    if len(password.encode('utf-8')) > 72:
        raise BadInput('That password is too long')
    if password == OLD_DEFAULT_PASSWORD:
        raise BadInput('That password is public. Choose another one')
    return password


def report_period():
    """start_date and end_date from the query string; both default to today."""
    today = ReportService.shop_today()
    try:
        start = date.fromisoformat(request.args.get('start_date') or today.isoformat())
        end = date.fromisoformat(request.args.get('end_date') or start.isoformat())
    except ValueError:
        raise BadInput('Dates must look like 2026-01-31')
    if end < start:
        raise BadInput('The end date is before the start date')
    if end - start > timedelta(days=3660):
        raise BadInput('Choose a period of ten years or less')
    return start, end


# --- access ----------------------------------------------------------------

def _csrf_token() -> str:
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(16)
    return session['csrf_token']


def _current_user() -> Optional[User]:
    user = db.session.get(User, session['user_id']) if session.get('user_id') else None
    return user if user and user.is_active else None


@api_bp.before_request
def _check_csrf():
    expected = _csrf_token()
    if request.method in WRITE_METHODS:
        if not hmac.compare_digest(request.headers.get('X-CSRF-Token', '').encode(), expected.encode()):
            return fail('Invalid or missing CSRF token', 403)


def _has_admin_token() -> bool:
    token = current_app.config.get('ADMIN_TOKEN')
    return bool(token) and hmac.compare_digest(request.headers.get('X-Admin-Token', '').encode(), token.encode())


def login_required(func: Callable = None, *, manager: bool = False):
    """Any signed-in staff member, or only managers (or the ADMIN_TOKEN header)."""
    if func is None:
        return functools.partial(login_required, manager=manager)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        g.current_user = _current_user()
        if manager and _has_admin_token():
            return func(*args, **kwargs)
        if g.current_user is None:
            return fail('Sign in to continue', 401)
        if g.current_user.must_change_password:
            return fail('Choose a new password first', 403)
        if manager and not g.current_user.is_manager:
            return fail('Only a manager can do this', 403)
        return func(*args, **kwargs)
    return wrapper


class LoginThrottle:
    """Slows password guessing. Kept in memory, so each worker counts separately."""
    LIMIT, WINDOW = 8, 300

    def __init__(self):
        self._failures = defaultdict(deque)

    def blocked(self, key) -> bool:
        attempts = self._failures.get(key)
        while attempts and attempts[0] < time.monotonic() - self.WINDOW:
            attempts.popleft()
        if not attempts:
            self._failures.pop(key, None)
            return False
        return len(attempts) >= self.LIMIT

    def failed(self, key) -> None:
        self._failures[key].append(time.monotonic())

    def reset(self, key) -> None:
        self._failures.pop(key, None)


throttle = LoginThrottle()


def _sign_in(user: User) -> str:
    user.last_login = utcnow()
    db.session.commit()
    session.clear()
    session.permanent = True
    session['user_id'] = user.id
    return _csrf_token()


@api_bp.route('/csrf-token', methods=['GET'])
def get_csrf_token():
    return ok(csrf_token=_csrf_token())


@api_bp.route('/setup', methods=['POST'])
def first_run_setup():
    """Create the first manager. Only works while there are no accounts."""
    if User.query.count():
        return fail('This shop is already set up', 409)
    data = body()
    code = current_app.config.get('SETUP_CODE')
    if code and not hmac.compare_digest(str(data.get('setup_code', '')).strip().encode(), code.encode()):
        return fail('That setup code is not right', 403)
    user = User(username=as_text(data.get('username'), 'Username', 80, required=True), role='manager')
    user.set_password(as_password(data.get('password')))
    seed_defaults()
    _apply_shop_config(ShopConfig.get_config(), data)
    db.session.add(user)
    db.session.commit()
    return ok(user.to_dict(), status=201, csrf_token=_sign_in(user))


@api_bp.route('/auth/login', methods=['POST'])
def login():
    data = body()
    username, password = str(data.get('username', '')).strip(), str(data.get('password', ''))
    key = (username.lower(), request.remote_addr)
    if throttle.blocked(key):
        return fail('Too many tries. Wait five minutes, then try again', 429)
    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        throttle.failed(key)
        return fail('Wrong username or password', 401)
    if not user.is_active:
        return fail('This account is switched off', 403)
    throttle.reset(key)
    if password == OLD_DEFAULT_PASSWORD:
        user.must_change_password = True
    token = _sign_in(user)
    return ok(user.to_dict(), csrf_token=token)


@api_bp.route('/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return ok()


@api_bp.route('/auth/password', methods=['POST'])
def change_password():
    user = _current_user()
    if user is None:
        return fail('Sign in to continue', 401)
    data = body()
    if not user.check_password(str(data.get('current_password', ''))):
        return fail('Your current password is not right', 400)
    user.set_password(as_password(data.get('new_password')))
    user.must_change_password = False
    db.session.commit()
    return ok(message='Password changed')


@api_bp.route('/auth/me', methods=['GET'])
def get_current_user():
    user = _current_user()
    return ok(user.to_dict()) if user else fail('Not signed in', 401)


# --- till ------------------------------------------------------------------

@api_bp.route('/menu', methods=['GET'])
@login_required
def get_menu():
    return ok(OrderService.menu_for_till())


@api_bp.route('/order', methods=['POST'])
@login_required
def create_order():
    data = body()
    items = data.get('items')
    if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
        raise BadInput('items must be a non-empty list')
    if len(items) > 200:
        raise BadInput('Too many lines on one order')
    method = str(data.get('payment_method', 'cash')).lower()
    if method not in PAYMENT_METHODS:
        raise BadInput('payment_method must be cash or card')
    order_type = str(data.get('order_type', 'dine-in'))
    if order_type not in ORDER_TYPES:
        raise BadInput('order_type must be dine-in or take-away')
    paid, expected = data.get('amount_paid'), data.get('expected_total')

    order, created = OrderService.place_order(
        items=[{
            'menu_item_id': as_int(i.get('menu_item_id'), 'menu_item_id', 1),
            'quantity': as_int(i.get('quantity', 1), 'quantity', 1, 999),
            'note': as_text(i.get('note'), 'Note', 80),
            'options': [as_int(o, 'option', 1) for o in as_list(i.get('options'), 'options')],
        } for i in items],
        discount_percent=as_int(data.get('discount_percent', 0), 'Discount', 0, 100),
        payment_method=method,
        amount_paid=None if paid is None else quantize_amount(as_decimal(paid, 'amount_paid')),
        expected_total=None if expected is None else quantize_amount(as_decimal(expected, 'expected_total')),
        user=g.current_user,
        order_type=order_type,
        customer_name=as_text(data.get('customer_name'), 'Name', 80),
        table_number=as_text(data.get('table_number'), 'Table', 20),
        client_ref=as_text(data.get('client_ref'), 'client_ref', 64),
    )
    return ok(order.to_dict(), status=201 if created else 200)


@api_bp.route('/orders', methods=['GET'])
@login_required
def list_orders():
    """Orders for a period. Cashiers always get today's."""
    start, end = report_period()
    if not g.current_user.is_manager:
        start = end = ReportService.shop_today()
    return ok(ReportService.orders(start, end))


@api_bp.route('/queue', methods=['GET'])
@login_required
def get_queue():
    return ok(OrderService.queue())


@api_bp.route('/orders/<int:order_id>/progress', methods=['POST'])
@login_required
def move_order(order_id):
    step = body().get('step')
    if step not in ('making', 'ready', 'collected'):
        raise BadInput('step must be making, ready or collected')
    return ok(OrderService.move_in_queue(order_id, step).to_dict())


@api_bp.route('/options', methods=['GET'])
@login_required
def list_options():
    return ok([group.to_dict() for group in OptionGroup.query.order_by(OptionGroup.position, OptionGroup.id)])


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


@api_bp.route('/orders/<int:order_id>/refund', methods=['POST'])
@login_required(manager=True)
def refund_order(order_id):
    reason = as_text(body().get('reason'), 'Reason', 200)
    return ok(OrderService.refund(order_id, g.current_user, reason).to_dict(), 'Order refunded')


@api_bp.route('/orders/<int:order_id>/escpos', methods=['GET'])
@login_required
def print_receipt(order_id):
    """Raw bytes for an ESC/POS thermal printer."""
    order = db.get_or_404(Order, order_id, description='Order not found')
    return Response(generate_receipt(order, ShopConfig.get_config()), mimetype='application/octet-stream',
                    headers={'Content-Disposition': f'attachment; filename=receipt_{order_id}.prn'})


# --- stock -----------------------------------------------------------------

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


# --- menu ------------------------------------------------------------------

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
    if 'image' in data:
        item.image = as_text(data['image'], 'Picture', 40)
        if item.image and not re.fullmatch(r'[a-z]+', item.image):
            raise BadInput('Unknown picture')
    if 'photo' in data:
        item.photo = _as_photo(data['photo'])
    if 'is_available' in data:
        item.is_available = bool(data['is_available'])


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


# --- staff -----------------------------------------------------------------

@api_bp.route('/admin/users', methods=['GET'])
@login_required(manager=True)
def list_users():
    return ok([user.to_dict() for user in User.query.order_by(User.username)])


@api_bp.route('/admin/users', methods=['POST'])
@login_required(manager=True)
def create_user():
    data = body()
    role = str(data.get('role', 'cashier'))
    if role not in ROLES:
        raise BadInput('Role must be cashier or manager')
    user = User(username=as_text(data.get('username'), 'Username', 80, required=True), role=role,
                must_change_password=True)
    user.set_password(as_password(data.get('password')))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        raise BadInput('That username is taken')
    return ok(user.to_dict(), 'Account added', 201)


@api_bp.route('/admin/users/<int:user_id>', methods=['PUT'])
@login_required(manager=True)
def update_user(user_id):
    user = db.get_or_404(User, user_id, description='Account not found')
    data = body()
    if g.current_user and user.id == g.current_user.id:
        raise BadInput('Ask another manager to change your account')
    if 'role' in data:
        if data['role'] not in ROLES:
            raise BadInput('Role must be cashier or manager')
        user.role = data['role']
    if 'is_active' in data:
        user.is_active = bool(data['is_active'])
    if data.get('password'):
        user.set_password(as_password(data['password']))
        user.must_change_password = True
    db.session.commit()
    return ok(user.to_dict(), 'Account saved')


# --- settings --------------------------------------------------------------

def _apply_shop_config(config: ShopConfig, data: Dict) -> None:
    if 'shop_name' in data:
        config.shop_name = as_text(data['shop_name'], 'Shop name', 200, required=True)
    for field, label, limit in (('address', 'Address', 500), ('phone', 'Phone', 50), ('email', 'Email', 100),
                                ('business_id', 'Business ID', 50), ('receipt_footer', 'Receipt message', 200)):
        if field in data:
            setattr(config, field, as_text(data[field], label, limit))
    if 'logo_url' in data:
        config.logo_url = as_text(data['logo_url'], 'Logo link', 500)
        if config.logo_url and not config.logo_url.startswith('https://'):
            raise BadInput('The logo link must start with https://')
    if 'primary_color' in data:
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(data['primary_color'])):
            raise BadInput('Colour must look like #1D3F9C')
        config.primary_color = data['primary_color']
    if 'tax_rate' in data:
        rate = as_decimal(data['tax_rate'], 'Tax rate')
        if rate >= 1:
            raise BadInput('Tax rate must be below 100%')
        config.tax_rate = rate.quantize(Decimal('0.0001'))
    if 'tax_label' in data:
        config.tax_label = as_text(data['tax_label'], 'Tax name', 20, required=True)
    if 'currency_symbol' in data:
        config.currency_symbol = as_text(data['currency_symbol'], 'Currency symbol', 5, required=True)
    if 'timezone' in data:
        try:
            ZoneInfo(str(data['timezone']))
        except (KeyError, ValueError, OSError):
            raise BadInput('Unknown time zone')
        config.timezone = data['timezone']
    if 'cashier_discount_limit' in data:
        config.cashier_discount_limit = as_int(data['cashier_discount_limit'], 'Discount limit', 0, 100)
    for flag in ('prices_include_tax', 'block_when_out'):
        if flag in data:
            setattr(config, flag, bool(data[flag]))


@api_bp.route('/shop-config', methods=['GET'])
@login_required
def get_shop_config():
    return ok(ShopConfig.get_config().to_dict())


@api_bp.route('/shop-config', methods=['PUT'])
@login_required(manager=True)
def update_shop_config():
    config = ShopConfig.get_config()
    _apply_shop_config(config, body())
    db.session.commit()
    return ok(config.to_dict(), 'Settings saved')


# --- reports ---------------------------------------------------------------

@api_bp.route('/reports/summary', methods=['GET'])
@login_required(manager=True)
def get_summary():
    return ok(ReportService.summary(*report_period()))


@api_bp.route('/reports/export', methods=['GET'])
@login_required(manager=True)
def export_report():
    build = {'csv': _csv_report, 'pdf': _pdf_report}.get(request.args.get('format', 'csv').lower())
    if build is None:
        raise BadInput('Format must be csv or pdf')
    return build(ReportService.summary(*report_period()), ShopConfig.get_config())


def _report_rows(report: Dict, shop: ShopConfig) -> List:
    rows = [
        ('Orders', str(report['orders'])),
        ('Sales', f'{report["gross"]:.2f}'),
        ('Discounts, already taken off sales', f'{report["discounts"]:.2f}'),
        (f'Refunds ({report["refund_count"]})', f'{-report["refunds"] or 0:.2f}'),
        ('Takings', f'{report["takings"]:.2f}'),
        (f'{shop.tax_label} included in takings', f'{report["tax"]:.2f}'),
    ]
    return rows + [(f'{method.capitalize()} takings', f'{amount:.2f}')
                   for method, amount in sorted(report['by_method'].items())]


def _revenue_heading(shop: ShopConfig) -> str:
    return 'Revenue' if shop.prices_include_tax else f'Revenue before {shop.tax_label}'


def _csv_cell(value: str) -> str:
    """Stop spreadsheets from running a name such as `=cmd()` as a formula."""
    return "'" + value if value[:1] in '=+-@' else value


def _csv_report(report: Dict, shop: ShopConfig) -> Response:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([_csv_cell(shop.shop_name)])
    writer.writerow(['From', report['start'], 'To', report['end']])
    writer.writerow(['Currency', shop.currency_symbol])
    writer.writerow([])
    writer.writerows(_report_rows(report, shop))
    writer.writerow([])
    writer.writerow(['Item', 'Category', 'Quantity', _revenue_heading(shop)])
    for item in report['by_item']:
        writer.writerow([_csv_cell(item['name'].capitalize()), _csv_cell(item['category']), item['quantity'],
                         f'{item["revenue"]:.2f}'])
    # The BOM makes Excel read € and accents correctly
    return _download('\ufeff' + out.getvalue(), 'text/csv', report, 'csv')


def _pdf_report(report: Dict, shop: ShopConfig) -> Response:
    brand, rule = colors.HexColor(shop.primary_color), colors.HexColor('#D5DDE8')
    styles = getSampleStyleSheet()
    title = ParagraphStyle('ShopTitle', parent=styles['Title'], alignment=0, textColor=brand, spaceAfter=2 * mm)

    def table(rows, widths, header=False):
        style = [('ALIGN', (1, 0), (-1, -1), 'RIGHT'), ('LINEBELOW', (0, 0), (-1, -1), 0.5, rule),
                 ('FONTSIZE', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]
        if header:
            style += [('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('TEXTCOLOR', (0, 0), (-1, 0), brand)]
        return Table(rows, colWidths=widths, style=TableStyle(style), hAlign='LEFT', repeatRows=int(header))

    def plain(value: str) -> str:
        return value.replace('&', '&amp;').replace('<', '&lt;')

    period = report['start'] if report['start'] == report['end'] else f'{report["start"]} to {report["end"]}'
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, title='Sales report').build([
        Paragraph(plain(shop.shop_name), title),
        Paragraph(f'Sales report, {period}. Amounts in {plain(shop.currency_symbol)}', styles['Normal']),
        Spacer(1, 6 * mm),
        table(_report_rows(report, shop), [90 * mm, 40 * mm]),
        Spacer(1, 8 * mm),
        table([['Item', 'Quantity', _revenue_heading(shop)]] + [
            [item['name'].capitalize(), str(item['quantity']), f'{item["revenue"]:.2f}'] for item in report['by_item']
        ], [80 * mm, 30 * mm, 60 * mm], header=True),
    ])
    return _download(buffer.getvalue(), 'application/pdf', report, 'pdf')


def _download(content, mimetype: str, report: Dict, extension: str) -> Response:
    name = f'sales_{report["start"]}_{report["end"]}.{extension}'
    return Response(content, mimetype=mimetype, headers={'Content-Disposition': f'attachment; filename={name}'})


# --- pages -----------------------------------------------------------------

@web_bp.app_context_processor
def _page_context():
    return {'shop': ShopConfig.get_config}


def page(manager: bool = False):
    """Send visitors to setup, sign-in or the password page when needed."""
    def decorate(func):
        @functools.wraps(func)
        def wrapper():
            user = _current_user()
            if user is None:
                return redirect(url_for('web.login_page'))
            if user.must_change_password:
                return redirect(url_for('web.password_page'))
            if manager and not user.is_manager:
                return redirect(url_for('web.index'))
            return func(user)
        return wrapper
    return decorate


@web_bp.route('/')
@page()
def index(user):
    return render_template('index.html', user=user)


@web_bp.route('/barista')
@page()
def barista(user):
    return render_template('barista.html', user=user)


@web_bp.route('/board')
@page()
def board(user):
    return render_template('board.html', user=user)


@web_bp.route('/admin')
@page(manager=True)
def admin(user):
    return render_template('admin.html', user=user)


@web_bp.route('/setup')
def setup_page():
    if User.query.count():
        return redirect(url_for('web.login_page'))
    return render_template('login.html', mode='setup', needs_code=bool(current_app.config.get('SETUP_CODE')))


@web_bp.route('/login')
def login_page():
    if not User.query.count():
        return redirect(url_for('web.setup_page'))
    if _current_user():
        return redirect(url_for('web.index'))
    return render_template('login.html', mode='login')


@web_bp.route('/password')
def password_page():
    user = _current_user()
    if user is None:
        return redirect(url_for('web.login_page'))
    return render_template('login.html', mode='password', user=user)


@web_bp.route('/healthz')
def healthz():
    db.session.execute(text('SELECT 1'))
    return 'ok'
