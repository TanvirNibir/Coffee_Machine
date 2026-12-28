"""Alembic environment: uses the running Flask app's database and models."""
from alembic import context
from flask import current_app

db = current_app.extensions['migrate'].db


def run_migrations_online():
    with db.engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=db.metadata,
            # Old sales kept as a backup by revision 0002; not a model any more
            include_name=lambda name, kind, parents: not (kind == 'table' and name == 'transactions'),
            render_as_batch=True,  # SQLite cannot ALTER constraints in place
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
