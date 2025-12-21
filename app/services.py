"""
Business logic layer for the Coffee Machine application.
Separates business rules from API routes for maintainability.
"""
from app import db
from app.models import MenuItem, Inventory, Transaction, ShopConfig
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Optional, Tuple, List
from datetime import datetime, timedelta

CURRENCY_QUANT = Decimal('0.01')
TAX_RATE = Decimal('0.08')  # Default, overridden by ShopConfig


def quantize_amount(value: Decimal) -> Decimal:
    """Ensure currency values are consistently rounded."""
    return value.quantize(CURRENCY_QUANT, rounding=ROUND_HALF_UP)


class OrderService:
    """Service for handling coffee orders."""
    
    @staticmethod
    def process_order(menu_item_id: int, amount_paid: Decimal,
                     payment_method: str = 'coins') -> Tuple[bool, Dict, Optional[str]]:
        """Backward-compatible single-item order processing."""
        return OrderService.process_cart(
            [{'menu_item_id': menu_item_id, 'quantity': 1}],
            amount_paid,
            payment_method
        )
    
    @staticmethod
    def process_cart(order_items: List[Dict], amount_paid: Decimal,
                     payment_method: str = 'coins') -> Tuple[bool, Dict, Optional[str]]:
        """
        Process a cart of items atomically.
        Returns: (success, data, error_message)
        """
        if not order_items:
            return False, {}, "No items provided"
        
        # Fetch menu items and validate existence/availability
        quantities: Dict[int, int] = {}
        for item in order_items:
            mid = int(item['menu_item_id'])
            qty = int(item.get('quantity', 1))
            quantities[mid] = quantities.get(mid, 0) + qty
        item_ids = list(quantities.keys())
        
        menu_items = {m.id: m for m in MenuItem.query.filter(MenuItem.id.in_(item_ids)).all()}
        missing_ids = [mid for mid in item_ids if mid not in menu_items]
        if missing_ids:
            return False, {}, f"Menu items not found: {missing_ids}"
        
        for mid, menu_item in menu_items.items():
            if not menu_item.is_available:
                return False, {}, f"{menu_item.name} is currently unavailable"
        
        # Compute totals (use shop config tax rate)
        shop_config = ShopConfig.get_config()
        tax_rate = shop_config.tax_rate
        subtotal = sum(menu_items[mid].cost * quantities[mid] for mid in item_ids)
        tax = quantize_amount(subtotal * tax_rate)
        required_total = quantize_amount(subtotal + tax)
        
        if amount_paid < required_total:
            return False, {}, f"Insufficient payment. Required: ${required_total:.2f}"
        
        change_total = quantize_amount(amount_paid - required_total)
        
        # Aggregate required resources
        required_resources = {'water': 0, 'milk': 0, 'coffee': 0}
        for mid, qty in quantities.items():
            menu_item = menu_items[mid]
            required_resources['water'] += menu_item.water * qty
            required_resources['milk'] += menu_item.milk * qty
            required_resources['coffee'] += menu_item.coffee * qty
        
        transactions_data = []
        
        try:
            # Get inventory with row-level lock
            inventory = Inventory.get_current(for_update=True)
            
            # Resource checks under lock
            for resource, required in required_resources.items():
                current = getattr(inventory, resource)
                if required > current:
                    # No rollback needed - no changes made yet
                    return False, {}, f"Insufficient {resource}. Needed {required}, available {current}"
            
            # Consume resources
            inventory.water -= required_resources['water']
            inventory.milk -= required_resources['milk']
            inventory.coffee -= required_resources['coffee']
            inventory.last_updated = datetime.utcnow()
            
            # Build transactions, allocating tax proportionally
            total_transactions = []
            for idx, mid in enumerate(item_ids):
                qty = quantities[mid]
                item = menu_items[mid]
                line_subtotal = item.cost * qty
                line_tax = quantize_amount((line_subtotal / subtotal) * tax) if subtotal > 0 else Decimal('0')
                line_total = quantize_amount(line_subtotal + line_tax)
                
                # Allocate change to the last transaction
                change_given = change_total if idx == len(item_ids) - 1 else Decimal('0')
                
                transaction = Transaction(
                    menu_item_id=mid,
                    amount_paid=quantize_amount(line_total + change_given),
                    change_given=change_given,
                    payment_method=payment_method,
                    status='completed'
                )
                db.session.add(transaction)
                total_transactions.append(transaction)
            
            # Commit the transaction - Flask-SQLAlchemy will handle this automatically,
            # but we can commit explicitly here for clarity
            db.session.commit()
            
            transactions_data = [t.to_dict() for t in total_transactions]
        except Exception as exc:
            # Rollback only if an exception occurred after changes were made
            db.session.rollback()
            return False, {}, f"Order processing failed: {str(exc)}"
        
        return True, {
            'transactions': transactions_data,
            'subtotal': float(quantize_amount(subtotal)),
            'tax': float(tax),
            'total': float(required_total),
            'change_given': float(change_total)
        }, None
    
    @staticmethod
    def get_available_items() -> list:
        """Get all available menu items."""
        items = MenuItem.query.filter_by(is_available=True).all()
        return [item.to_dict() for item in items]
    
    @staticmethod
    def check_item_availability(menu_item_id: int) -> Tuple[bool, Optional[str]]:
        """Check if a menu item can be made with current inventory."""
        menu_item = MenuItem.query.get(menu_item_id)
        if not menu_item:
            return False, "Menu item not found"
        
        if not menu_item.is_available:
            return False, "Item is unavailable"
        
        inventory = Inventory.get_current()
        sufficient, missing = inventory.has_sufficient_resources(menu_item)
        
        if not sufficient:
            return False, f"Insufficient {missing}"
        
        return True, None


class InventoryService:
    """Service for managing inventory."""
    
    @staticmethod
    def get_current_inventory() -> Dict:
        """Get current inventory levels."""
        inventory = Inventory.get_current()
        return inventory.to_dict()
    
    @staticmethod
    def update_inventory(water: Optional[int] = None, 
                        milk: Optional[int] = None, 
                        coffee: Optional[int] = None) -> Dict:
        """Update inventory levels."""
        inventory = Inventory.get_current()
        
        if water is not None:
            inventory.water = max(0, water)
        if milk is not None:
            inventory.milk = max(0, milk)
        if coffee is not None:
            inventory.coffee = max(0, coffee)
        
        inventory.last_updated = datetime.utcnow()
        db.session.commit()
        
        return inventory.to_dict()
    
    @staticmethod
    def add_to_inventory(water: int = 0, milk: int = 0, coffee: int = 0) -> Dict:
        """Add resources to inventory."""
        inventory = Inventory.get_current()
        inventory.add_resources(water=water, milk=milk, coffee=coffee)
        db.session.commit()
        return inventory.to_dict()


class ReportService:
    """Service for generating reports and analytics."""
    
    @staticmethod
    def get_sales_report(start_date: Optional[datetime] = None, 
                        end_date: Optional[datetime] = None) -> Dict:
        """Generate sales report."""
        query = Transaction.query.filter_by(status='completed')
        
        if start_date:
            query = query.filter(Transaction.created_at >= start_date)
        if end_date:
            query = query.filter(Transaction.created_at <= end_date)
        
        transactions = query.all()
        
        total_revenue = sum(float(t.net_amount) for t in transactions)
        total_transactions = len(transactions)
        
        # Sales by item
        sales_by_item = {}
        for transaction in transactions:
            item_name = transaction.menu_item.name
            if item_name not in sales_by_item:
                sales_by_item[item_name] = {'count': 0, 'revenue': 0.0}
            sales_by_item[item_name]['count'] += 1
            sales_by_item[item_name]['revenue'] += float(transaction.net_amount)
        
        return {
            'total_revenue': total_revenue,
            'total_transactions': total_transactions,
            'sales_by_item': sales_by_item,
            'period': {
                'start': start_date.isoformat() if start_date else None,
                'end': end_date.isoformat() if end_date else None
            }
        }
    
    @staticmethod
    def get_dashboard_stats() -> Dict:
        """Get dashboard statistics."""
        inventory = Inventory.get_current()
        
        # Today's stats
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        today_transactions = Transaction.query.filter(
            Transaction.created_at >= today_start,
            Transaction.status == 'completed'
        ).all()
        
        today_revenue = sum(float(t.net_amount) for t in today_transactions)
        today_count = len(today_transactions)
        
        # All-time stats
        all_transactions = Transaction.query.filter_by(status='completed').all()
        all_time_revenue = sum(float(t.net_amount) for t in all_transactions)
        
        return {
            'inventory': inventory.to_dict(),
            'today': {
                'revenue': today_revenue,
                'transactions': today_count
            },
            'all_time': {
                'revenue': all_time_revenue,
                'transactions': len(all_transactions)
            }
        }
    
    @staticmethod
    def get_recent_transactions(limit: int = 50) -> list:
        """Get recent transactions."""
        transactions = Transaction.query.order_by(
            Transaction.created_at.desc()
        ).limit(limit).all()
        
        return [t.to_dict() for t in transactions]

