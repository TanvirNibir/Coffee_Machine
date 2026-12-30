"""JSON API, served under /api."""
import hmac

from flask import Blueprint, current_app, request
from werkzeug.exceptions import HTTPException

from app.api.access import csrf_token
from app.api.responses import fail
from app.api.validation import BadInput
from app.extensions import db
from app.services import OrderError

api_bp = Blueprint('api', __name__)

WRITE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}


@api_bp.before_request
def _check_csrf():
    expected = csrf_token()
    if request.method in WRITE_METHODS:
        if not hmac.compare_digest(request.headers.get('X-CSRF-Token', '').encode(), expected.encode()):
            return fail('Invalid or missing CSRF token', 403)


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


# Each module adds its routes to api_bp
from app.api import accounts, menu, reports, settings, staff, stock, till  # noqa: E402,F401
