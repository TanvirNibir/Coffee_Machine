"""
Thermal receipt printing module for ESC/POS compatible printers.
Generates byte streams for direct printing to thermal printers.
"""
from typing import List, Dict
from decimal import Decimal
from datetime import datetime


class ESCPOSPrinter:
    """ESC/POS command generator for thermal printers."""
    
    # ESC/POS commands
    ESC = b'\x1B'
    GS = b'\x1D'
    LF = b'\n'
    
    @staticmethod
    def init():
        """Initialize printer."""
        return b'\x1B@'  # ESC @ - Initialize printer
    
    @staticmethod
    def cut():
        """Cut paper."""
        return b'\x1DVA\x00'  # GS V A 0 - Full cut
    
    @staticmethod
    def feed(n=1):
        """Feed paper n lines."""
        return b'\x1Bd' + bytes([n])  # ESC d n
    
    @staticmethod
    def set_font_size(width=1, height=1):
        """Set font size (1x1 to 8x8)."""
        size = (width - 1) | ((height - 1) << 4)
        return b'\x1D!' + bytes([size])  # GS ! n
    
    @staticmethod
    def set_align(align='left'):
        """Set text alignment (left, center, right)."""
        codes = {'left': 0, 'center': 1, 'right': 2}
        return b'\x1Ba' + bytes([codes.get(align, 0)])  # ESC a n
    
    @staticmethod
    def set_bold(enabled=True):
        """Set bold text."""
        return b'\x1BE' + bytes([1 if enabled else 0])  # ESC E n
    
    @staticmethod
    def set_underline(enabled=False):
        """Set underline."""
        return b'\x1B-' + bytes([1 if enabled else 0])  # ESC - n
    
    @staticmethod
    def text(text: str, encoding='utf-8'):
        """Print text."""
        return text.encode(encoding) + b'\n'
    
    @staticmethod
    def separator(char='-', width=32):
        """Print separator line."""
        return (char * width).encode('utf-8') + b'\n'
    
    @staticmethod
    def line(text: str, encoding='utf-8'):
        """Print a line of text."""
        return text.encode(encoding) + b'\n'


def format_currency(amount: Decimal, symbol: str = '$') -> str:
    """Format amount as currency."""
    return f"{symbol}{amount:.2f}"


def generate_receipt(
    shop_name: str,
    address: str = None,
    phone: str = None,
    receipt_number: int = None,
    date: datetime = None,
    items: List[Dict] = None,
    subtotal: Decimal = Decimal('0'),
    tax: Decimal = Decimal('0'),
    total: Decimal = Decimal('0'),
    amount_paid: Decimal = Decimal('0'),
    change: Decimal = Decimal('0'),
    payment_method: str = 'cash',
    currency_symbol: str = '$',
    encoding: str = 'utf-8'
) -> bytes:
    """
    Generate ESC/POS receipt byte stream.
    
    Args:
        shop_name: Name of the shop
        address: Shop address (optional)
        phone: Shop phone (optional)
        receipt_number: Receipt number
        date: Transaction date
        items: List of items with 'name', 'quantity', 'price'
        subtotal: Subtotal amount
        tax: Tax amount
        total: Total amount
        amount_paid: Amount paid
        change: Change given
        payment_method: Payment method
        currency_symbol: Currency symbol
        encoding: Text encoding (utf-8 recommended)
    """
    output = bytearray()
    printer = ESCPOSPrinter()
    
    # Initialize printer
    output.extend(printer.init())
    
    # Header
    output.extend(printer.set_align('center'))
    output.extend(printer.set_font_size(2, 2))
    output.extend(printer.set_bold(True))
    output.extend(printer.line(shop_name))
    output.extend(printer.set_font_size(1, 1))
    output.extend(printer.set_bold(False))
    output.extend(printer.feed(1))
    
    if address:
        output.extend(printer.line(address))
    if phone:
        output.extend(printer.line(f"Phone: {phone}"))
    
    output.extend(printer.feed(1))
    output.extend(printer.separator('=', 32))
    output.extend(printer.feed(1))
    
    # Receipt info
    output.extend(printer.set_align('left'))
    if receipt_number:
        output.extend(printer.set_bold(True))
        output.extend(printer.line(f"Receipt #: {receipt_number:05d}"))
        output.extend(printer.set_bold(False))
    if date:
        output.extend(printer.line(f"Date: {date.strftime('%Y-%m-%d %H:%M:%S')}"))
    
    output.extend(printer.feed(1))
    output.extend(printer.separator('-', 32))
    output.extend(printer.feed(1))
    
    # Items
    if items:
        output.extend(printer.line("Item              Qty  Price"))
        output.extend(printer.separator('-', 32))
        for item in items:
            name = item.get('name', '')[:16].ljust(16)
            qty = str(item.get('quantity', 0)).rjust(3)
            price = format_currency(Decimal(str(item.get('price', 0))), currency_symbol).rjust(7)
            output.extend(printer.line(f"{name} {qty} {price}"))
    
    output.extend(printer.feed(1))
    output.extend(printer.separator('-', 32))
    output.extend(printer.feed(1))
    
    # Totals
    output.extend(printer.set_align('right'))
    output.extend(printer.line(f"Subtotal: {format_currency(subtotal, currency_symbol)}"))
    output.extend(printer.line(f"Tax: {format_currency(tax, currency_symbol)}"))
    output.extend(printer.set_bold(True))
    output.extend(printer.line(f"Total: {format_currency(total, currency_symbol)}"))
    output.extend(printer.set_bold(False))
    
    output.extend(printer.feed(1))
    output.extend(printer.separator('-', 32))
    output.extend(printer.feed(1))
    
    # Payment
    output.extend(printer.set_align('left'))
    output.extend(printer.line(f"Payment: {payment_method.upper()}"))
    output.extend(printer.line(f"Paid: {format_currency(amount_paid, currency_symbol)}"))
    if change > 0:
        output.extend(printer.line(f"Change: {format_currency(change, currency_symbol)}"))
    
    output.extend(printer.feed(2))
    output.extend(printer.separator('=', 32))
    output.extend(printer.feed(1))
    
    # Footer
    output.extend(printer.set_align('center'))
    output.extend(printer.line("Thank you for your visit!"))
    output.extend(printer.feed(2))
    
    # Cut paper
    output.extend(printer.cut())
    
    return bytes(output)

