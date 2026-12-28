"""Brings any database, new or old, up to the current schema."""
import os

from alembic.script import ScriptDirectory
from flask import current_app
from flask_migrate import upgrade
from sqlalchemy import inspect, text

from app import db
from app.models import Inventory, MenuItem, Option, OptionGroup, ShopConfig

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), '..', 'migrations')

# name, category, water ml, milk ml, coffee g, price
DEFAULT_MENU = [
    ('espresso', 'coffee', 40, 0, 18, '1.50'),
    ('macchiato', 'coffee', 40, 20, 18, '2.20'),
    ('americano', 'coffee', 200, 0, 18, '2.00'),
    ('cappuccino', 'coffee', 40, 140, 18, '3.00'),
    ('flat white', 'coffee', 40, 130, 18, '3.20'),
    ('latte', 'coffee', 40, 220, 18, '2.50'),
    ('mocha', 'coffee', 40, 180, 18, '3.50'),
    ('iced coffee', 'coffee', 180, 0, 18, '2.80'),
    ('green tea', 'tea', 300, 0, 0, '2.00'),
    ('black tea', 'tea', 300, 0, 0, '2.00'),
    ('earl grey', 'tea', 300, 0, 0, '2.50'),
    ('herbal tea', 'tea', 300, 0, 0, '2.20'),
    ('chai latte', 'tea', 100, 200, 0, '3.00'),
    ('iced tea', 'tea', 250, 0, 0, '2.50'),
    ('croissant', 'snack', 0, 0, 0, '3.50'),
    ('muffin', 'snack', 0, 0, 0, '2.80'),
    ('bagel', 'snack', 0, 0, 0, '3.00'),
    ('cookie', 'snack', 0, 0, 0, '1.50'),
    ('sandwich', 'snack', 0, 0, 0, '5.50'),
    ('brownie', 'snack', 0, 0, 0, '2.50'),
]

# name, several allowed, sections, only for drinks with milk, answers
DEFAULT_OPTIONS = [
    ('Size', False, 'coffee,tea', False, [('Regular', '0'), ('Large', '0.60')]),
    ('Milk', False, 'coffee,tea', True, [('Whole milk', '0'), ('Oat milk', '0.50'), ('Lactose free', '0')]),
    ('Extras', True, 'coffee', False, [('Extra shot', '0.70'), ('Vanilla', '0.50'), ('Caramel', '0.50'), ('Decaf', '0')]),
]


def prepare_database() -> None:
    """Run migrations and add the starter menu to an empty database. Safe to repeat."""
    _adopt_unversioned_schema()
    upgrade(directory=MIGRATIONS_DIR)
    seed_defaults()


def seed_defaults() -> None:
    if ShopConfig.query.first() is None:
        db.session.add(ShopConfig())
        if MenuItem.query.count() == 0:
            for name, category, water, milk, coffee, cost in DEFAULT_MENU:
                db.session.add(MenuItem(name=name, category=category, water=water, milk=milk, coffee=coffee, cost=cost))
            for position, (name, multiple, sections, milk, answers) in enumerate(DEFAULT_OPTIONS):
                db.session.add(OptionGroup(
                    name=name, multiple=multiple, sections=sections, only_with_milk=milk, position=position,
                    options=[Option(name=answer, price=price, position=i) for i, (answer, price) in enumerate(answers)]))
    if Inventory.query.first() is None:
        db.session.add(Inventory(water=20000, milk=10000, coffee=2000))
    db.session.commit()


def _adopt_unversioned_schema() -> None:
    """Older installs used create_all() or throwaway migrations made at deploy time.

    Their tables match revision 0001 but carry no revision, or one that no
    longer exists, so mark them as 0001 before upgrading.
    """
    if not inspect(db.engine).has_table('menu_items'):
        return
    with db.engine.begin() as conn:
        conn.execute(text('CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)'))
        current = conn.execute(text('SELECT version_num FROM alembic_version')).scalar()
        script = ScriptDirectory(MIGRATIONS_DIR)
        if current in {rev.revision for rev in script.walk_revisions()}:
            return
        current_app.logger.info('Adopting existing database (was %s) as revision 0001', current)
        conn.execute(text('DELETE FROM alembic_version'))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('0001')"))
