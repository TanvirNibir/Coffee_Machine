"""Staff accounts."""
from typing import Dict

import bcrypt
from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.base import iso, utcnow

ROLES = {'cashier', 'manager'}


class User(db.Model):
    """Staff account: cashiers sell, managers also run the back office."""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='cashier', nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=False, nullable=False, server_default=db.false())
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        CheckConstraint("role IN ('cashier', 'manager')", name='check_role_valid'),
    )

    def set_password(self, password: str) -> None:
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    def check_password(self, password: str) -> bool:
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

    @property
    def is_manager(self) -> bool:
        return self.role == 'manager'

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'is_active': self.is_active,
            'must_change_password': self.must_change_password,
            'created_at': iso(self.created_at),
            'last_login': iso(self.last_login),
        }
