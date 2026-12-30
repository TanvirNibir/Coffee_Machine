"""First-run setup, signing in and out, and changing your own password."""
import hmac

from flask import current_app, request, session

from app.api import api_bp
from app.api.access import csrf_token, current_user, sign_in, throttle
from app.api.responses import fail, ok
from app.api.settings import apply_shop_config
from app.api.validation import OLD_DEFAULT_PASSWORD, as_password, as_text, body
from app.database import seed_defaults
from app.extensions import db
from app.models import ShopConfig, User


@api_bp.route('/csrf-token', methods=['GET'])
def get_csrf_token():
    return ok(csrf_token=csrf_token())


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
    apply_shop_config(ShopConfig.get_config(), data)
    db.session.add(user)
    db.session.commit()
    return ok(user.to_dict(), status=201, csrf_token=sign_in(user))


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
    token = sign_in(user)
    return ok(user.to_dict(), csrf_token=token)


@api_bp.route('/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return ok()


@api_bp.route('/auth/password', methods=['POST'])
def change_password():
    user = current_user()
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
    user = current_user()
    return ok(user.to_dict()) if user else fail('Not signed in', 401)
