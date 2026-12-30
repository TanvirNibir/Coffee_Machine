"""The HTML pages."""
import functools

from flask import Blueprint, current_app, redirect, render_template, url_for
from sqlalchemy import text

from app.api.access import current_user
from app.extensions import db
from app.models import ShopConfig, User

web_bp = Blueprint('web', __name__)


@web_bp.app_context_processor
def _page_context():
    return {'shop': ShopConfig.get_config}


def page(manager: bool = False):
    """Send visitors to setup, sign-in or the password page when needed."""
    def decorate(func):
        @functools.wraps(func)
        def wrapper():
            user = current_user()
            if user is None:
                return redirect(url_for('web.login_page'))
            if user.must_change_password:
                return redirect(url_for('web.password_page'))
            if manager and not user.is_manager:
                return redirect(url_for('web.index'))
            return func(user)
        return wrapper
    return decorate


@web_bp.route('/')
@page()
def index(user):
    return render_template('index.html', user=user)


@web_bp.route('/barista')
@page()
def barista(user):
    return render_template('barista.html', user=user)


@web_bp.route('/board')
@page()
def board(user):
    return render_template('board.html', user=user)


@web_bp.route('/admin')
@page(manager=True)
def admin(user):
    return render_template('admin.html', user=user)


@web_bp.route('/setup')
def setup_page():
    if User.query.count():
        return redirect(url_for('web.login_page'))
    return render_template('login.html', mode='setup', needs_code=bool(current_app.config.get('SETUP_CODE')))


@web_bp.route('/login')
def login_page():
    if not User.query.count():
        return redirect(url_for('web.setup_page'))
    if current_user():
        return redirect(url_for('web.index'))
    return render_template('login.html', mode='login')


@web_bp.route('/password')
def password_page():
    user = current_user()
    if user is None:
        return redirect(url_for('web.login_page'))
    return render_template('login.html', mode='password', user=user)


@web_bp.route('/healthz')
def healthz():
    db.session.execute(text('SELECT 1'))
    return 'ok'
