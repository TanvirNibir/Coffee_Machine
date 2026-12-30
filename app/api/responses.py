"""The JSON envelope every API route answers with."""
from typing import Any, Optional

from flask import jsonify


def ok(data: Any = None, message: Optional[str] = None, status: int = 200, **extra):
    body = {'success': True, **extra}
    if data is not None:
        body['data'] = data
    if message:
        body['message'] = message
    return jsonify(body), status


def fail(error: str, status: int):
    return jsonify({'success': False, 'error': error}), status
