"""钱和归属：只有本人点了单子上的按钮，业务数据才会变，而且只变一次。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, update

from src import slips, tools
from src.backend.db import Order, Payment, Refund, Ticket
from tests.helpers import HERE, ME, order

pytestmark = pytest.mark.usefixtures('business')


def draft(kind, order_id=None, user=ME, request='r', **details):
    return slips.draft(user, HERE, request, kind, order_id, **details)


def change(model, order_id, **values):
    with tools._session() as session, session.begin():
        session.execute(update(model).where(model.order_id == order_id).values(**values))


def test_drafting_changes_nothing_and_replays_the_same_slip():
    first = draft('refund', 1001, reason='杂音')
    assert first['amount'] == '79.99' and first['status'] == 'open'
    assert draft('refund', 1001)['slip_id'] == first['slip_id']
    assert order(1001)['refundable'] and order(1001)['refund_status'] == 'none'


def signed(order_id, days, **values):
    change(Order, order_id, status='delivered', delivered_date=date.today() - timedelta(days=days), **values)


def test_inside_seven_days_the_click_refunds_at_once():
    slip = draft('refund', 1006, reason='音质一般')
    assert slip['route'] == 'direct' and order(1006)['payment_status'] == 'paid', '点之前什么都没变'
    for _ in range(2):
        assert slips.decide(ME, HERE, slip['slip_id'], 'confirm')['status'] == 'done'
    assert (order(1006)['refund_status'], order(1006)['payment_status'], order(1006)['refundable']) == ('completed', 'refunded', False)


@pytest.mark.parametrize('days,sku,route,why', [(0, 'SKU-026', 'direct', ''), (7, 'SKU-026', 'direct', ''), (8, 'SKU-026', 'review', '超过了7日'),
    (3, 'SKU-001', 'review', '卫生封签'), (3, 'SKU-891', 'review', '拆封'), (3, 'SKU-没有', 'review', '退货要求')])
def test_the_date_and_the_product_decide_how_a_refund_goes(days, sku, route, why):
    signed(1006, days, sku=sku)
    row = order(1006)
    assert row['refundable'] and row['refund_route'] == route and why in row['refund_wait']
    slips.decide(ME, HERE, draft('refund', 1006)['slip_id'], 'confirm')
    assert (order(1006)['refund_status'], order(1006)['payment_status']) == (('completed', 'refunded') if route == 'direct' else ('requested', 'paid'))


@pytest.mark.parametrize('sku', ['SKU-026', 'SKU-001'])
def test_an_order_not_yet_shipped_is_cancelled_and_refunded_at_once(sku):
    change(Payment, 1003, status='paid')
    change(Order, 1003, sku=sku)  # 没出库就没拆封，卫生封签之类的要求用不上
    assert order(1003)['refund_route'] == 'cancel' and not order(1003)['refund_wait']
    slip = draft('refund', 1003)
    assert slip['route'] == 'cancel' and order(1003)['order_status'] == 'placed', '点之前什么都没变'
    for _ in range(2):
        assert slips.decide(ME, HERE, slip['slip_id'], 'confirm')['status'] == 'done'
    row = order(1003)
    assert (row['order_status'], row['refund_status'], row['payment_status'], row['refundable']) == ('cancelled', 'completed', 'refunded', False)
    with pytest.raises(ValueError):
        draft('payment', 1003)


def test_a_slip_for_an_order_that_has_since_shipped_is_refused():
    change(Payment, 1003, status='paid')
    slip = draft('refund', 1003)
    change(Order, 1003, status='shipped', shipped_date=date.today())
    late = slips.decide(ME, HERE, slip['slip_id'], 'confirm')
    assert late['status'] == 'rejected' and order(1003)['order_status'] == 'shipped' and order(1003)['payment_status'] == 'paid'


def test_a_slip_left_past_the_deadline_is_not_refunded_as_printed():
    signed(1006, 7)
    slip = draft('refund', 1006)
    signed(1006, 8)
    late = slips.decide(ME, HERE, slip['slip_id'], 'confirm')
    assert late['status'] == 'rejected' and '退款方式已变化' in late['result']['reason'] and order(1006)['refund_status'] == 'none'


def test_past_the_deadline_the_click_only_records_a_request():
    done = slips.decide(ME, HERE, draft('refund', 1001)['slip_id'], 'confirm')
    assert done['status'] == 'done' and done['route'] == 'review'
    assert (order(1001)['refund_status'], order(1001)['payment_status'], order(1001)['refundable']) == ('requested', 'paid', False)


def test_withdrawing_needs_enough_of_the_number():
    slip = draft('refund', 1001)
    assert not slips.withdraw(ME, HERE, [slip['slip_id'][:2], ''])
    assert slips.withdraw(ME, HERE, [slip['slip_id'][:6]])


def test_payment_needs_a_listed_method_and_records_it():
    slip = draft('payment', 1003)
    for method in (None, 'bitcoin'):
        with pytest.raises(ValueError):
            slips.decide(ME, HERE, slip['slip_id'], 'confirm', method=method)
    assert order(1003)['payment_status'] == 'pending'
    assert slips.decide(ME, HERE, slip['slip_id'], 'confirm', method='paypal')['status'] == 'done'
    assert (order(1003)['payment_status'], order(1003)['method']) == ('paid', 'paypal')


def test_cancelled_slips_can_never_be_confirmed():
    slip = draft('payment', 1003)
    assert slips.decide(ME, HERE, slip['slip_id'], 'cancel')['status'] == 'cancelled'
    assert slips.decide(ME, HERE, slip['slip_id'], 'confirm', method='card')['status'] == 'cancelled'
    assert order(1003)['payment_status'] == 'pending'


@pytest.mark.parametrize('kind,mine,theirs', [('refund', 1001, 1009), ('payment', 1003, 1008)])
def test_other_customers_orders_and_slips_are_out_of_reach(kind, mine, theirs):
    with pytest.raises(ValueError, match='无权访问'):
        draft(kind, theirs)
    slip = draft(kind, mine)
    for user, session in (('customer_b', HERE), (ME, 'another')):
        with pytest.raises(ValueError, match='不存在'):
            slips.decide(user, session, slip['slip_id'], 'confirm', method='card')
        assert not slips.withdraw(user, session, [slip['slip_id']])
    assert {o['order_id'] for o in tools.orders('customer_b')} == {1008, 1009, 1010} and tools.orders('nobody') == []


@pytest.mark.parametrize('kind,order_id,why', [('refund', 1002, '已签收'), ('refund', 1003, '尚未付款'), ('refund', 1004, '正在处理'), ('refund', 1005, '已完成退款'), ('payment', 1001, '已付款'), ('payment', 1005, '已退款')])
def test_orders_that_do_not_qualify_get_no_slip(kind, order_id, why):
    with pytest.raises(ValueError, match=why):
        draft(kind, order_id)


def test_many_clicks_at_once_act_once():
    slip = draft('payment', 1003)
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: slips.decide(ME, HERE, slip['slip_id'], 'confirm', method='card'), range(6)))
    assert all(r == results[0] for r in results) and results[0]['status'] == 'done'


def test_everything_is_checked_again_at_the_click():
    amount, gone, moved = draft('refund', 1001), draft('refund', 1006), draft('payment', 1003)
    change(Payment, 1001, amount=1)
    change(Payment, 1006, status='refunded')
    change(Order, 1003, customer_id='customer_b')
    assert '金额已变化' in slips.decide(ME, HERE, amount['slip_id'], 'confirm')['result']['reason']
    assert slips.decide(ME, HERE, gone['slip_id'], 'confirm')['status'] == 'rejected'
    with pytest.raises(ValueError, match='无权访问'):
        slips.decide(ME, HERE, moved['slip_id'], 'confirm', method='card')
    with tools._session() as session:
        assert session.scalar(select(func.count()).select_from(Refund).where(Refund.status == 'requested')) == 1
        assert session.scalar(select(Payment.status).where(Payment.order_id == 1003)) == 'pending'


def test_a_crash_rolls_back_both_the_order_and_the_slip(monkeypatch):
    slip, real = draft('refund', 1001), tools.request_refund

    def crash(*args):
        real(*args)
        raise RuntimeError('断电')
    monkeypatch.setattr(tools, 'request_refund', crash)
    with pytest.raises(RuntimeError):
        slips.decide(ME, HERE, slip['slip_id'], 'confirm')
    assert order(1001)['refundable'] and slips.listed(ME, HERE)[0]['status'] == 'open'
    monkeypatch.setattr(tools, 'request_refund', real)
    assert slips.decide(ME, HERE, slip['slip_id'], 'confirm')['status'] == 'done'


def test_a_newer_slip_replaces_the_older_one_for_the_same_order():
    old, new = draft('refund', 1001, request='r1'), draft('refund', 1001, request='r2')
    states = {s['slip_id']: s['status'] for s in slips.listed(ME, HERE)}
    assert states == {old['slip_id']: 'cancelled', new['slip_id']: 'open'}


def test_choosing_orders_refunds_only_the_ticked_ones():
    menu = draft('refund')
    assert menu['kind'] == 'choose' and [c['order_id'] for c in menu['candidates']] == [1006, 1001]
    for bad in ([], None, [1009], [1001, 1002]):
        with pytest.raises(ValueError):
            slips.decide(ME, HERE, menu['slip_id'], 'confirm', order_ids=bad)
    assert slips.decide(ME, HERE, menu['slip_id'], 'confirm', order_ids=[1006, 1006])['status'] == 'done'
    assert order(1006)['refund_status'] == 'completed' and order(1001)['refundable']
    slips.decide(ME, HERE, draft('refund', request='again')['slip_id'], 'confirm')
    assert order(1001)['refund_status'] == 'requested'
    assert [(s['order_id'], s['status']) for s in slips.listed(ME, HERE) if s['kind'] == 'refund'] == [(1006, 'done'), (1001, 'done')]


def test_choice_disappears_when_there_is_nothing_to_choose():
    change(Payment, 1001, status='refunded')
    assert draft('refund', request='one-left')['order_id'] == 1006
    change(Payment, 1006, status='refunded')
    with pytest.raises(ValueError, match='没有可以申请退款'):
        draft('refund', request='none-left')


def test_tickets_wait_for_the_click_too_and_different_ones_can_coexist():
    first, second = draft('ticket', reason='键盘没到'), draft('ticket', reason='扣款核实')
    assert first['slip_id'] != second['slip_id'] and draft('ticket', reason='键盘没到')['slip_id'] == first['slip_id']
    count = lambda: tools._session().scalar(select(func.count()).select_from(Ticket))
    assert count() == 0
    assert slips.decide(ME, HERE, first['slip_id'], 'confirm')['result']['ticket_id']
    slips.decide(ME, HERE, first['slip_id'], 'confirm')
    assert count() == 1 and {s['status'] for s in slips.listed(ME, HERE)} == {'open', 'done'}


def test_business_changes_follow_the_callers_transaction():
    with tools._session() as session:
        assert tools.request_refund(session, ME, 1001, '')['success'] and tools.pay(session, ME, 1003, 'card')['success']
        session.rollback()
    assert order(1001)['refundable'] and order(1003)['payment_status'] == 'pending'
