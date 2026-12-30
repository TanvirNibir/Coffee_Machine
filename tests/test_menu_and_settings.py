"""What managers can change."""
from decimal import Decimal

import pytest


def test_bad_menu_items_are_refused(boss, item):
    assert boss.post('/admin/menu', name='latte', cost=1).status_code == 400
    assert boss.post('/admin/menu', name='', cost=1).status_code == 400
    assert boss.post('/admin/menu', name='cortado').status_code == 400
    assert boss.post('/admin/menu', name='Cortado', cost='2.80', milk=60, water=40, coffee=18).status_code == 201
    assert item('cortado').cost == Decimal('2.80')


def test_item_photo(boss, kim, item):
    latte = item('latte').id
    pixel = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    assert boss.put(f'/admin/menu/{latte}', photo=pixel).status_code == 200
    assert kim.get(f'/menu/{latte}/photo').mimetype == 'image/png'
    assert next(i for i in kim.get('/menu').get_json()['data'] if i['id'] == latte)['has_photo']
    for bad in ('data:text/html;base64,PGI+', 'https://example.com/x.png', 'data:image/png;base64,' + 'A' * 500_000):
        assert boss.put(f'/admin/menu/{latte}', photo=bad).status_code == 400
    assert boss.put(f'/admin/menu/{latte}', photo=None).status_code == 200
    assert kim.get(f'/menu/{latte}/photo').status_code == 404


def test_fractional_tax_rate_is_kept(boss):
    assert boss.put('/shop-config', tax_rate=0.135).get_json()['data']['tax_rate'] == 0.135


@pytest.mark.parametrize('colour, text, deep', [('#17402F', '#FFFFFF', '#102D21'), ('#FFE08A', '#1A1A1A', '#FFE9AD')])
def test_any_brand_colour_stays_readable(boss, colour, text, deep):
    boss.put('/shop-config', primary_color=colour)
    page = boss.http.get('/').get_data(as_text=True)
    assert f'--on-brand: {text}; --brand-deep: {deep}' in page
