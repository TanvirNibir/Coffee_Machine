"""Refunds, sales figures and exports."""
from datetime import date, datetime, timedelta

from app.extensions import db
from app.models import Order
from app.services import ReportService
from tests.helpers import sell


def test_deleting_an_item_keeps_its_sales(kim, boss, item):
    croissant = item('croissant')
    sell(kim, (croissant, 2))
    before = boss.get('/reports/summary').get_json()['data']
    assert boss.delete(f'/admin/menu/{croissant.id}').status_code == 200
    assert boss.get('/reports/summary').get_json()['data'] == before
    assert before['by_item'][0]['quantity'] == 2


def test_refund_once_and_only_by_a_manager(kim, boss, item):
    order_id = sell(kim, (item('latte'), 1), method='cash', amount_paid=2.7).get_json()['data']['id']
    assert kim.post(f'/orders/{order_id}/refund').status_code == 403
    assert boss.post(f'/orders/{order_id}/refund', reason='spilled').get_json()['data']['refunded_by'] == 'boss'
    assert boss.post(f'/orders/{order_id}/refund').status_code == 409
    report = boss.get('/reports/summary').get_json()['data']
    assert (report['gross'], report['refunds'], report['takings'], report['by_method']) == (2.7, 2.7, 0, {'cash': 0})


def test_refund_counts_on_the_day_the_money_goes_back(app, kim, boss, item):
    order_id = sell(kim, (item('latte'), 1)).get_json()['data']['id']
    order = db.session.get(Order, order_id)
    order.created_at = datetime(2026, 1, 5, 12)
    db.session.commit()
    boss.post(f'/orders/{order_id}/refund')
    assert ReportService.summary(date(2026, 1, 5), date(2026, 1, 5))['takings'] == 2.7
    today = ReportService.shop_today()
    assert ReportService.summary(today, today)['takings'] == -2.7


def test_days_follow_the_shop_clock(app, kim, boss, item, config):
    config(timezone='Europe/Helsinki')
    order = db.session.get(Order, sell(kim, (item('latte'), 1)).get_json()['data']['id'])
    order.created_at = datetime(2026, 1, 5, 22, 30)  # 00:30 on the 6th in Helsinki
    db.session.commit()
    assert ReportService.summary(date(2026, 1, 5), date(2026, 1, 5))['orders'] == 0
    sixth = ReportService.summary(date(2026, 1, 6), date(2026, 1, 6))
    assert sixth['orders'] == 1 and sixth['by_hour'][0] == 2.7


def test_comparison_with_last_week(app, kim, item):
    order = db.session.get(Order, sell(kim, (item('latte'), 1)).get_json()['data']['id'])
    order.created_at -= timedelta(days=7)
    db.session.commit()
    today = ReportService.shop_today()
    report = ReportService.summary(today, today)
    assert report['takings'] == 0 and report['previous']['takings'] == 2.7
    assert report['partial']
    order.created_at += timedelta(hours=1)  # later that day last week does not count yet
    db.session.commit()
    if order.created_at < ReportService.period_bounds(today, today)[1] - timedelta(days=7):
        assert ReportService.summary(today, today)['previous']['takings'] == 0
    order.created_at -= timedelta(days=7)  # clear of the week, whatever the time of day
    db.session.commit()
    assert ReportService.summary(today - timedelta(days=6), today)['by_day'] == [0] * 7


def test_exports(kim, boss, item, config):
    config(currency_symbol='€')
    sell(kim, (item('latte'), 2))
    text = boss.get('/reports/export?format=csv').get_data(as_text=True)
    assert 'Latte,coffee,2,5.00' in text and '€' in text
    assert boss.get('/reports/export?format=pdf').data.startswith(b'%PDF')
    assert boss.get('/reports/export?format=csv&start_date=nope').status_code == 400
