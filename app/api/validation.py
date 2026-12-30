"""Checks on what the browser sends."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from flask import request

from app.services import ReportService

OLD_DEFAULT_PASSWORD = 'admin123'
MIN_PASSWORD = 8
MAX_AMOUNT = Decimal('99999999.99')


class BadInput(ValueError):
    """Invalid request data. The message is shown to staff."""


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
