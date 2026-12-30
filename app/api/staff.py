"""Staff accounts, run by managers."""
from flask import g
from sqlalchemy.exc import IntegrityError

from app.api import api_bp
from app.api.access import login_required
from app.api.responses import ok
from app.api.validation import BadInput, as_password, as_text, body
from app.extensions import db
from app.models import ROLES, User


@api_bp.route('/admin/users', methods=['GET'])
@login_required(manager=True)
def list_users():
    return ok([user.to_dict() for user in User.query.order_by(User.username)])


@api_bp.route('/admin/users', methods=['POST'])
@login_required(manager=True)
def create_user():
    data = body()
    role = str(data.get('role', 'cashier'))
    if role not in ROLES:
        raise BadInput('Role must be cashier or manager')
    user = User(username=as_text(data.get('username'), 'Username', 80, required=True), role=role,
                must_change_password=True)
    user.set_password(as_password(data.get('password')))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        raise BadInput('That username is taken')
    return ok(user.to_dict(), 'Account added', 201)


@api_bp.route('/admin/users/<int:user_id>', methods=['PUT'])
@login_required(manager=True)
def update_user(user_id):
    user = db.get_or_404(User, user_id, description='Account not found')
    data = body()
    if g.current_user and user.id == g.current_user.id:
        raise BadInput('Ask another manager to change your account')
    if 'role' in data:
        if data['role'] not in ROLES:
            raise BadInput('Role must be cashier or manager')
        user.role = data['role']
    if 'is_active' in data:
        user.is_active = bool(data['is_active'])
    if data.get('password'):
        user.set_password(as_password(data['password']))
        user.must_change_password = True
    db.session.commit()
    return ok(user.to_dict(), 'Account saved')
