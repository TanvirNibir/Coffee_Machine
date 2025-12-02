"""
Business logic layer for the Coffee Machine application.
Separates business rules from API routes for maintainability.
"""
from app import db
from app.models import MenuItem, Inventory, Transaction
from decimal import Decimal
from typing import Dict, Optional, Tuple
from datetime import datetime, timedelta


class OrderService:
    """Service for handling coffee orders."""
    
    @staticmethod
    def process_order(menu_item_id: int, amount_paid: Decimal, 
                     payment_method: str = 'coins') -> Tuple[bool, Dict, Optional[str]]:
        """
        Process a coffee order.
        
        Returns:
            (success: bool, transaction_data: dict, error_message: str)
        """
        menu_item = MenuItem.query.get(menu_item_id)
        if not menu_item:
            return False, {}, "Menu item not found"
        
        if not menu_item.is_available:
            return False, {}, "This item is currently unavailable"
        
        inventory = Inventory.get_current()
        sufficient, missing = inventory.has_sufficient_resources(menu_item)
        
        if not sufficient:
            return False, {}, f"Insufficient {missing}. Please restock."
        
        if amount_paid < menu_item.cost:
            return False, {}, f"Insufficient payment. Required: ${menu_item.cost:.2f}"
        
        # Calculate change
        change = amount_paid - menu_item.cost
        
        # Create transaction
        transaction = Transaction(
            menu_item_id=menu_item_id,
            amount_paid=amount_paid,
            change_given=change,
            payment_method=payment_method,
            status='completed'
        )
        
        # Consume resources
        inventory.consume_resources(menu_item)
        
        db.session.add(transaction)
        db.session.commit()
        
        return True, transaction.to_dict(), None
    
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

