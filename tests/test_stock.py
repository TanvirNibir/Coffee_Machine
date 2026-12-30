"""Selling out and ingredients."""
from app.extensions import db
from app.models import Inventory
from tests.helpers import sell


def test_counted_items_sell_out(kim, item):
    muffin = item('muffin')
    muffin.stock = 2
    db.session.commit()
    assert sell(kim, (muffin, 3)).status_code == 409
    assert sell(kim, (muffin, 2)).status_code == 201
    assert item('muffin').stock == 0
    assert next(i for i in kim.get('/menu').get_json()['data'] if i['name'] == 'muffin')['sold_out']


def test_ingredients_block_only_when_asked(kim, item, config):
    stock = Inventory.get_current()
    stock.milk = 100
    db.session.commit()
    config(block_when_out=True)
    refused = sell(kim, (item('muffin'), 1), (item('latte'), 1))
    assert refused.status_code == 409 and 'milk' in refused.get_json()['error']
    assert Inventory.get_current().water == 20000
    config(block_when_out=False)
    assert sell(kim, (item('latte'), 1)).status_code == 201
    assert (Inventory.get_current().milk, Inventory.get_current().water) == (0, 19960)
