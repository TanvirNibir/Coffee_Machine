"""Who is signed in, and what they may do."""
import functools
import hmac
import secrets
import time
from collections import defaultdict, deque
from typing import Callable, Optional

from flask import current_app, g, request, session

from app.api.responses import fail
from app.extensions import db
from app.models import User, utcnow


def csrf_token() -> str:
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(16)
    return session['csrf_token']


def current_user() -> Optional[User]:
    user = db.session.get(User, session['user_id']) if session.get('user_id') else None
    return user if user and user.is_active else None


def _has_admin_token() -> bool:
    token = current_app.config.get('ADMIN_TOKEN')
    return bool(token) and hmac.compare_digest(request.headers.get('X-Admin-Token', '').encode(), token.encode())


def login_required(func: Callable = None, *, manager: bool = False):
    """Any signed-in staff member, or only managers (or the ADMIN_TOKEN header)."""
    if func is None:
        return functools.partial(login_required, manager=manager)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        g.current_user = current_user()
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


def sign_in(user: User) -> str:
    user.last_login = utcnow()
    db.session.commit()
    session.clear()
    session.permanent = True
    session['user_id'] = user.id
    return csrf_token()
