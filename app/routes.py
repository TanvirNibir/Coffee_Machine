"""
API and web routes for the Coffee Machine application.
RESTful API design with proper error handling.
"""
from flask import Blueprint, request, jsonify, render_template, session, current_app, g, redirect, url_for, Response
from app import db
from app.models import MenuItem, Inventory, Transaction, User, ShopConfig
from app.services import OrderService, InventoryService, ReportService, TAX_RATE, quantize_amount
from app.printing import generate_receipt
from decimal import Decimal, InvalidOperation
from datetime import datetime
from typing import Dict, Any, Tuple, Callable
import functools
import secrets
import csv
import io
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch


# API Blueprint
api_bp = Blueprint('api', __name__)

WRITE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}
ALLOWED_PAYMENT_METHODS = {'coins', 'cash', 'card'}
STATE_CHANGING_METHODS = {'POST', 'PUT', 'DELETE', 'PATCH'}


def _validate_positive_int(value: Any, field: str) -> Tuple[bool, Any]:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return False, f'{field} must be an integer'
    if parsed < 0:
        return False, f'{field} must be non-negative'
    return True, parsed


def _parse_decimal_field(value: Any, field: str) -> Tuple[bool, Decimal]:
    try:
        dec_value = quantize_amount(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        return False, Decimal('0')
    if dec_value < 0:
        return False, Decimal('0')
    return True, dec_value


def _get_or_create_csrf_token() -> str:
    """Ensure a CSRF token exists in the session."""
    token = session.get('csrf_token')
    if not token:
        token = secrets.token_hex(16)
        session['csrf_token'] = token
    return token


def _require_csrf() -> Tuple[bool, Any]:
    """Validate CSRF token for state-changing requests."""
    if request.method not in WRITE_METHODS:
        return True, None, None
    token = session.get('csrf_token')
    header = request.headers.get('X-CSRF-Token')
    if not token or not header or header != token:
        return False, jsonify({'success': False, 'error': 'Invalid or missing CSRF token'}), 403
    return True, None, None


def _get_current_user():
    """Get current logged-in user from session."""
    user_id = session.get('user_id')
    if user_id:
        return User.query.get(user_id)
    return None


def _require_login():
    """Ensure user is logged in."""
    user = _get_current_user()
    if not user or not user.is_active:
        return False, jsonify({'success': False, 'error': 'Authentication required'}), 401
    return True, user, None


def _require_role(required_role: str):
    """Ensure user has required role (manager for admin operations)."""
    valid, user_or_resp, status = _require_login()
    if not valid:
        return valid, user_or_resp, status
    user = user_or_resp
    # Managers can do everything, so allow manager role for any required_role
    if user.role != required_role and user.role != 'manager':
        return False, jsonify({'success': False, 'error': 'Insufficient permissions'}), 403
    return True, user, None


def _require_admin():
    """Legacy admin token check (for backward compatibility)."""
    admin_token = current_app.config.get('ADMIN_TOKEN')
    header_token = request.headers.get('X-Admin-Token')
    # If using token auth, check token; otherwise check session
    if admin_token and header_token:
        if header_token == admin_token:
            return True, None, None
    # Fall back to session-based auth
    return _require_role('manager')


def csrf_protected(func: Callable):
    """Decorator to enforce CSRF on mutating endpoints."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        valid, resp, status = _require_csrf()
        if not valid:
            return resp, status
        return func(*args, **kwargs)
    return wrapper


def admin_protected(func: Callable):
    """Decorator to protect admin endpoints (requires manager role or admin token)."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        valid, resp, status = _require_admin()
        if not valid:
            return resp, status
        # Store user in g for route access
        if resp:
            g.current_user = resp
        return func(*args, **kwargs)
    return wrapper


def manager_required(func: Callable):
    """Decorator requiring manager role."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        valid, resp, status = _require_role('manager')
        if not valid:
            return resp, status
        g.current_user = resp  # Attach user to g for route access
        return func(*args, **kwargs)
    return wrapper


def login_required(func: Callable):
    """Decorator requiring any authenticated user."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        valid, resp, status = _require_login()
        if not valid:
            return resp, status
        g.current_user = resp
        return func(*args, **kwargs)
    return wrapper


@api_bp.before_request
def ensure_csrf_token():
    """Guarantee CSRF token exists for every API interaction."""
    _get_or_create_csrf_token()


@api_bp.route('/csrf-token', methods=['GET'])
def get_csrf_token():
    """Expose CSRF token so frontend can include it in write requests."""
    token = _get_or_create_csrf_token()
    return jsonify({'success': True, 'csrf_token': token}), 200

@api_bp.route('/menu', methods=['GET'])
def get_menu():
    """Get all available menu items."""
    try:
        items = OrderService.get_available_items()
        return jsonify({
            'success': True,
            'data': items
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/menu/<int:item_id>', methods=['GET'])
def get_menu_item(item_id):
    """Get a specific menu item."""
    try:
        item = MenuItem.query.get_or_404(item_id)
        return jsonify({
            'success': True,
            'data': item.to_dict()
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 404


@api_bp.route('/menu/<int:item_id>/check', methods=['GET'])
def check_availability(item_id):
    """Check if a menu item can be made."""
    try:
        available, message = OrderService.check_item_availability(item_id)
        return jsonify({
            'success': True,
            'available': available,
            'message': message
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/order', methods=['POST'])
@csrf_protected
def create_order():
    """Create a new order."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
        items = data.get('items')
        amount_paid = data.get('amount_paid')
        payment_method = data.get('payment_method', 'coins').lower()
        
        if not items or not isinstance(items, list):
            return jsonify({'success': False, 'error': 'items must be a non-empty list'}), 400
        
        if payment_method not in ALLOWED_PAYMENT_METHODS:
            return jsonify({'success': False, 'error': f'payment_method must be one of {ALLOWED_PAYMENT_METHODS}'}), 400
        
        try:
            amount_paid = quantize_amount(Decimal(str(amount_paid)))
        except (InvalidOperation, ValueError, TypeError):
            return jsonify({'success': False, 'error': 'Invalid amount_paid format'}), 400
        
        validated_items = []
        for item in items:
            try:
                menu_item_id = int(item.get('menu_item_id'))
                quantity = int(item.get('quantity', 1))
            except (TypeError, ValueError):
                return jsonify({'success': False, 'error': 'menu_item_id and quantity must be integers'}), 400
            
            if menu_item_id <= 0 or quantity <= 0:
                return jsonify({'success': False, 'error': 'menu_item_id and quantity must be positive'}), 400
            
            validated_items.append({'menu_item_id': menu_item_id, 'quantity': quantity})
        
        success, transaction_data, error = OrderService.process_cart(
            validated_items, amount_paid, payment_method
        )
        
        if success:
            return jsonify({
                'success': True,
                'data': transaction_data,
                'message': f'Order completed! Change: ${transaction_data["change_given"]:.2f}'
            }), 201
        else:
            return jsonify({
                'success': False,
                'error': error
            }), 400
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/inventory', methods=['GET'])
def get_inventory():
    """Get current inventory levels."""
    try:
        inventory = InventoryService.get_current_inventory()
        return jsonify({
            'success': True,
            'data': inventory
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/inventory', methods=['PUT'])
@csrf_protected
@admin_protected
def update_inventory():
    """Update inventory levels (admin only)."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
        for field in ['water', 'milk', 'coffee']:
            if field in data:
                valid, parsed = _validate_positive_int(data.get(field), field)
                if not valid:
                    return jsonify({'success': False, 'error': parsed}), 400
                data[field] = parsed
        
        inventory = InventoryService.update_inventory(
            water=data.get('water'),
            milk=data.get('milk'),
            coffee=data.get('coffee')
        )
        
        return jsonify({
            'success': True,
            'data': inventory,
            'message': 'Inventory updated successfully'
        }), 200
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/inventory/add', methods=['POST'])
@csrf_protected
@admin_protected
def add_to_inventory():
    """Add resources to inventory."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
        for field in ['water', 'milk', 'coffee']:
            valid, parsed = _validate_positive_int(data.get(field, 0), field)
            if not valid:
                return jsonify({'success': False, 'error': parsed}), 400
            data[field] = parsed
        
        inventory = InventoryService.add_to_inventory(
            water=data.get('water', 0),
            milk=data.get('milk', 0),
            coffee=data.get('coffee', 0)
        )
        
        return jsonify({
            'success': True,
            'data': inventory,
            'message': 'Resources added successfully'
        }), 200
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/reports/dashboard', methods=['GET'])
@admin_protected
def get_dashboard():
    """Get dashboard statistics."""
    try:
        stats = ReportService.get_dashboard_stats()
        return jsonify({
            'success': True,
            'data': stats
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/reports/sales', methods=['GET'])
@admin_protected
def get_sales_report():
    """Get sales report."""
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        start = datetime.fromisoformat(start_date) if start_date else None
        end = datetime.fromisoformat(end_date) if end_date else None
        
        report = ReportService.get_sales_report(start, end)
        return jsonify({
            'success': True,
            'data': report
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/transactions', methods=['GET'])
@admin_protected
def get_transactions():
    """Get recent transactions."""
    try:
        limit = request.args.get('limit', 50, type=int)
        transactions = ReportService.get_recent_transactions(limit)
        return jsonify({
            'success': True,
            'data': transactions
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/receipt/<int:transaction_id>/print', methods=['GET'])
@login_required
def print_receipt(transaction_id):
    """Generate thermal receipt for a transaction."""
    try:
        transaction = Transaction.query.get_or_404(transaction_id)
        shop_config = ShopConfig.get_config()
        
        # Build receipt items from transaction
        items = [{
            'name': transaction.menu_item.name,
            'quantity': 1,
            'price': float(transaction.menu_item.cost)
        }]
        
        subtotal = Decimal(str(transaction.menu_item.cost))
        tax_rate = shop_config.tax_rate
        tax = quantize_amount(subtotal * tax_rate)
        total = quantize_amount(subtotal + tax)
        
        receipt_bytes = generate_receipt(
            shop_name=shop_config.shop_name,
            address=shop_config.address,
            phone=shop_config.phone,
            receipt_number=transaction.id,
            date=transaction.created_at,
            items=items,
            subtotal=subtotal,
            tax=tax,
            total=total,
            amount_paid=transaction.amount_paid,
            change=transaction.change_given,
            payment_method=transaction.payment_method,
            currency_symbol=shop_config.currency_symbol
        )
        
        return Response(
            receipt_bytes,
            mimetype='application/octet-stream',
            headers={
                'Content-Disposition': f'attachment; filename=receipt_{transaction_id}.prn'
            }
        )
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@api_bp.route('/reports/export', methods=['GET'])
@manager_required
def export_report():
    """Export sales report as CSV or PDF."""
    try:
        export_format = request.args.get('format', 'csv').lower()
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        start = datetime.fromisoformat(start_date) if start_date else None
        end = datetime.fromisoformat(end_date) if end_date else None
        
        report = ReportService.get_sales_report(start, end)
        shop_config = ShopConfig.get_config()
        
        if export_format == 'csv':
            return _generate_csv_report(report, shop_config, start, end)
        elif export_format == 'pdf':
            return _generate_pdf_report(report, shop_config, start, end)
        else:
            return jsonify({'success': False, 'error': 'Invalid format. Use csv or pdf'}), 400
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def _generate_csv_report(report: Dict, shop_config: ShopConfig, start: datetime, end: datetime) -> Response:
    """Generate CSV export."""
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow([shop_config.shop_name])
    writer.writerow(['Sales Report'])
    if start:
        writer.writerow([f'From: {start.strftime("%Y-%m-%d")}'])
    if end:
        writer.writerow([f'To: {end.strftime("%Y-%m-%d")}'])
    writer.writerow([])
    
    # Summary
    writer.writerow(['Summary'])
    writer.writerow(['Total Revenue', f'{shop_config.currency_symbol}{report["total_revenue"]:.2f}'])
    writer.writerow(['Total Transactions', report['total_transactions']])
    writer.writerow([])
    
    # Sales by item
    writer.writerow(['Sales by Item'])
    writer.writerow(['Item', 'Quantity', 'Revenue'])
    for item_name, item_data in report['sales_by_item'].items():
        writer.writerow([
            item_name,
            item_data['count'],
            f'{shop_config.currency_symbol}{item_data["revenue"]:.2f}'
        ])
    
    csv_data = output.getvalue()
    output.close()
    
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=sales_report.csv'}
    )


def _generate_pdf_report(report: Dict, shop_config: ShopConfig, start: datetime, end: datetime) -> Response:
    """Generate PDF export."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    styles = getSampleStyleSheet()
    
    # Title
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor(shop_config.primary_color),
        spaceAfter=30
    )
    elements.append(Paragraph(shop_config.shop_name, title_style))
    elements.append(Paragraph('Sales Report', styles['Heading2']))
    elements.append(Spacer(1, 0.2*inch))
    
    # Date range
    if start or end:
        date_text = 'Period: '
        if start:
            date_text += start.strftime('%Y-%m-%d')
        if start and end:
            date_text += ' to '
        if end:
            date_text += end.strftime('%Y-%m-%d')
        elements.append(Paragraph(date_text, styles['Normal']))
        elements.append(Spacer(1, 0.3*inch))
    
    # Summary table
    summary_data = [
        ['Total Revenue', f'{shop_config.currency_symbol}{report["total_revenue"]:.2f}'],
        ['Total Transactions', str(report['total_transactions'])]
    ]
    summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.grey),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('BACKGROUND', (1, 0), (1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 0.4*inch))
    
    # Sales by item table
    elements.append(Paragraph('Sales by Item', styles['Heading3']))
    items_data = [['Item', 'Quantity', 'Revenue']]
    for item_name, item_data in report['sales_by_item'].items():
        items_data.append([
            item_name,
            str(item_data['count']),
            f'{shop_config.currency_symbol}{item_data["revenue"]:.2f}'
        ])
    
    items_table = Table(items_data, colWidths=[3*inch, 1.5*inch, 1.5*inch])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(shop_config.primary_color)),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey])
    ]))
    elements.append(items_table)
    
    doc.build(elements)
    buffer.seek(0)
    
    return Response(
        buffer.getvalue(),
        mimetype='application/pdf',
        headers={'Content-Disposition': 'attachment; filename=sales_report.pdf'}
    )


# Authentication routes
@api_bp.route('/auth/login', methods=['POST'])
@csrf_protected
def login():
    """Authenticate user and create session."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        username = data.get('username', '').strip()
        password = data.get('password', '')
        
        if not username or not password:
            return jsonify({'success': False, 'error': 'Username and password required'}), 400
        
        user = User.query.filter_by(username=username).first()
        if not user or not user.check_password(password):
            return jsonify({'success': False, 'error': 'Invalid credentials'}), 401
        
        if not user.is_active:
            return jsonify({'success': False, 'error': 'Account is disabled'}), 403
        
        # Update last login
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        # Clear existing session and create new one
        session.clear()
        session.permanent = True
        session['user_id'] = user.id
        session['username'] = user.username
        session['role'] = user.role
        
        # Regenerate CSRF token on login for security
        csrf_token = _get_or_create_csrf_token()
        
        return jsonify({
            'success': True,
            'data': user.to_dict(),
            'csrf_token': csrf_token,
            'message': 'Login successful'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f'Login error: {str(e)}', exc_info=True)
        return jsonify({'success': False, 'error': 'Login failed. Please try again.'}), 500


@api_bp.route('/auth/logout', methods=['POST'])
@csrf_protected
def logout():
    """Log out current user."""
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out successfully'}), 200


@api_bp.route('/auth/me', methods=['GET'])
def get_current_user():
    """Get current user info."""
    user = _get_current_user()
    if not user:
        return jsonify({'success': False, 'error': 'Not authenticated'}), 401
    return jsonify({'success': True, 'data': user.to_dict()}), 200


@api_bp.route('/shop-config', methods=['GET'])
def get_shop_config():
    """Get shop configuration for branding."""
    try:
        config = ShopConfig.get_config()
        return jsonify({'success': True, 'data': config.to_dict()}), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@api_bp.route('/shop-config', methods=['PUT'])
@csrf_protected
@manager_required
def update_shop_config():
    """Update shop configuration (manager only)."""
    try:
        config = ShopConfig.get_config()
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        if 'shop_name' in data:
            config.shop_name = str(data['shop_name']).strip()
        if 'logo_url' in data:
            config.logo_url = data['logo_url'] if data['logo_url'] else None
        if 'primary_color' in data:
            config.primary_color = str(data['primary_color']).strip()
        if 'address' in data:
            config.address = data['address'] if data['address'] else None
        if 'phone' in data:
            config.phone = data['phone'] if data['phone'] else None
        if 'email' in data:
            config.email = data['email'] if data['email'] else None
        if 'tax_rate' in data:
            valid, parsed = _parse_decimal_field(data['tax_rate'], 'tax_rate')
            if not valid:
                return jsonify({'success': False, 'error': 'tax_rate must be a non-negative number'}), 400
            config.tax_rate = parsed
        if 'currency_symbol' in data:
            config.currency_symbol = str(data['currency_symbol']).strip()
        
        config.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'data': config.to_dict(),
            'message': 'Shop configuration updated'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# Admin API routes
@api_bp.route('/admin/menu', methods=['GET'])
@admin_protected
def admin_get_all_menu_items():
    """Get all menu items (including unavailable)."""
    try:
        items = MenuItem.query.all()
        return jsonify({
            'success': True,
            'data': [item.to_dict() for item in items]
        }), 200
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/admin/menu', methods=['POST'])
@csrf_protected
@admin_protected
def admin_create_menu_item():
    """Create a new menu item."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        required_fields = ['name', 'water', 'milk', 'coffee', 'cost']
        if not all(field in data for field in required_fields):
            return jsonify({
                'success': False,
                'error': f'Missing required fields: {required_fields}'
            }), 400
        
        name = str(data['name']).strip().lower()
        if not name:
            return jsonify({'success': False, 'error': 'name is required'}), 400
        
        for numeric_field in ['water', 'milk', 'coffee']:
            valid, parsed = _validate_positive_int(data.get(numeric_field), numeric_field)
            if not valid:
                return jsonify({'success': False, 'error': parsed}), 400
            data[numeric_field] = parsed
        
        valid_cost, parsed_cost = _parse_decimal_field(data.get('cost'), 'cost')
        if not valid_cost:
            return jsonify({'success': False, 'error': 'cost must be a non-negative number'}), 400
        
        # Check if name already exists
        if MenuItem.query.filter_by(name=name).first():
            return jsonify({
                'success': False,
                'error': 'Menu item with this name already exists'
            }), 400
        
        item = MenuItem(
            name=name,
            category=str(data.get('category', 'coffee')).lower(),
            water=data['water'],
            milk=data['milk'],
            coffee=data['coffee'],
            cost=parsed_cost,
            is_available=bool(data.get('is_available', True))
        )
        
        db.session.add(item)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'data': item.to_dict(),
            'message': 'Menu item created successfully'
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/admin/menu/<int:item_id>', methods=['PUT'])
@csrf_protected
@admin_protected
def admin_update_menu_item(item_id):
    """Update a menu item."""
    try:
        item = MenuItem.query.get_or_404(item_id)
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        if 'name' in data:
            new_name = str(data['name']).strip().lower()
            if not new_name:
                return jsonify({'success': False, 'error': 'name cannot be empty'}), 400
            item.name = new_name
        if 'category' in data:
            item.category = data['category'].lower()
        if 'water' in data:
            valid, parsed = _validate_positive_int(data['water'], 'water')
            if not valid:
                return jsonify({'success': False, 'error': parsed}), 400
            item.water = parsed
        if 'milk' in data:
            valid, parsed = _validate_positive_int(data['milk'], 'milk')
            if not valid:
                return jsonify({'success': False, 'error': parsed}), 400
            item.milk = parsed
        if 'coffee' in data:
            valid, parsed = _validate_positive_int(data['coffee'], 'coffee')
            if not valid:
                return jsonify({'success': False, 'error': parsed}), 400
            item.coffee = parsed
        if 'cost' in data:
            valid_cost, parsed_cost = _parse_decimal_field(data['cost'], 'cost')
            if not valid_cost:
                return jsonify({'success': False, 'error': 'cost must be a non-negative number'}), 400
            item.cost = parsed_cost
        if 'is_available' in data:
            item.is_available = data['is_available']
        
        item.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'data': item.to_dict(),
            'message': 'Menu item updated successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@api_bp.route('/admin/menu/<int:item_id>', methods=['DELETE'])
@csrf_protected
@admin_protected
def admin_delete_menu_item(item_id):
    """Delete a menu item."""
    try:
        item = MenuItem.query.get_or_404(item_id)
        db.session.delete(item)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Menu item deleted successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# Web Blueprint
web_bp = Blueprint('web', __name__)

@web_bp.route('/')
def index():
    """Customer-facing ordering interface."""
    total_orders = Transaction.query.filter_by(status='completed').count()
    return render_template('index.html', total_orders=total_orders)

@web_bp.route('/login')
def login_page():
    """Login page."""
    # Redirect if already logged in
    if _get_current_user():
        return redirect(url_for('web.admin'))
    return render_template('login.html')

@web_bp.route('/admin')
def admin():
    """Admin dashboard (requires authentication)."""
    user = _get_current_user()
    if not user:
        return redirect(url_for('web.login_page'))
    return render_template('admin.html')

@web_bp.route('/logout')
def logout_page():
    """Logout and redirect to login."""
    session.clear()
    return redirect(url_for('web.login_page'))

