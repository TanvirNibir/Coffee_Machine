"""
API and web routes for the Coffee Machine application.
RESTful API design with proper error handling.
"""
from flask import Blueprint, request, jsonify, render_template, redirect, url_for
from app import db
from app.models import MenuItem, Inventory, Transaction
from app.services import OrderService, InventoryService, ReportService
from decimal import Decimal, InvalidOperation
from datetime import datetime
from typing import Dict, Any


# API Blueprint
api_bp = Blueprint('api', __name__)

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
def create_order():
    """Create a new order."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
        menu_item_id = data.get('menu_item_id')
        amount_paid = data.get('amount_paid')
        payment_method = data.get('payment_method', 'coins')
        
        if not menu_item_id or amount_paid is None:
            return jsonify({
                'success': False,
                'error': 'menu_item_id and amount_paid are required'
            }), 400
        
        try:
            amount_paid = Decimal(str(amount_paid))
        except (InvalidOperation, ValueError):
            return jsonify({
                'success': False,
                'error': 'Invalid amount_paid format'
            }), 400
        
        success, transaction_data, error = OrderService.process_order(
            menu_item_id, amount_paid, payment_method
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
def update_inventory():
    """Update inventory levels (admin only)."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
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
def add_to_inventory():
    """Add resources to inventory."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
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


# Admin API routes
@api_bp.route('/admin/menu', methods=['GET'])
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
def admin_create_menu_item():
    """Create a new menu item."""
    try:
        data = request.get_json()
        
        required_fields = ['name', 'water', 'milk', 'coffee', 'cost']
        if not all(field in data for field in required_fields):
            return jsonify({
                'success': False,
                'error': f'Missing required fields: {required_fields}'
            }), 400
        
        # Check if name already exists
        if MenuItem.query.filter_by(name=data['name'].lower()).first():
            return jsonify({
                'success': False,
                'error': 'Menu item with this name already exists'
            }), 400
        
        item = MenuItem(
            name=data['name'].lower(),
            category=data.get('category', 'coffee').lower(),
            water=data['water'],
            milk=data['milk'],
            coffee=data['coffee'],
            cost=Decimal(str(data['cost'])),
            is_available=data.get('is_available', True)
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
def admin_update_menu_item(item_id):
    """Update a menu item."""
    try:
        item = MenuItem.query.get_or_404(item_id)
        data = request.get_json()
        
        if 'name' in data:
            item.name = data['name'].lower()
        if 'category' in data:
            item.category = data['category'].lower()
        if 'water' in data:
            item.water = data['water']
        if 'milk' in data:
            item.milk = data['milk']
        if 'coffee' in data:
            item.coffee = data['coffee']
        if 'cost' in data:
            item.cost = Decimal(str(data['cost']))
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
    return render_template('index.html')

@web_bp.route('/admin')
def admin():
    """Admin dashboard."""
    return render_template('admin.html')

