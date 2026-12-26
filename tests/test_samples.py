"""样例数据：数量、分布和状态要像真实的店，并且互相对得上。"""
from collections import Counter

import pytest

from src import tools
from src.backend.db import get_engine, get_session_factory
from src.backend.seed import CUSTOMERS, ORDERS, seed
from src.customers import TRAITS, CustomerStore


@pytest.fixture
def shop(tmp_path):
    engine = get_engine('sqlite:///' + str(tmp_path / 'all.sqlite'))
    tools.configure_db(engine)
    with get_session_factory(engine)() as session:
        seed(session)
    yield {o['order_id']: {**o, 'user': c['user_id']} for c in CUSTOMERS for o in tools.orders(c['user_id'])}
    engine.dispose()


def test_hundred_orders_are_spread_unevenly_over_five_customers(shop):
    counts = Counter(o['user'] for o in shop.values())
    assert sorted(shop) == list(range(1001, 1101)) and counts['customer_a'] == max(counts.values()) == 30
    assert len(counts) == 5 and len(set(counts.values())) == 5


def test_dates_and_states_agree(shop):
    for o in shop.values():
        days = [o[k] for k in ('order_date', 'shipped_date', 'delivered_date') if o[k]]
        assert days == sorted(days), o
        assert bool(o['shipped_date']) == (o['order_status'] in ('shipped', 'delivered')) and bool(o['delivered_date']) == (o['order_status'] == 'delivered'), o
        assert (o['payment_status'] == 'refunded') == (o['refund_status'] == 'completed'), o
        if o['payment_status'] == 'pending':
            assert o['order_status'] in ('placed', 'cancelled') and not o['method'] and o['refund_status'] == 'none', o


def test_every_kind_of_case_is_covered(shop):
    assert {o['refund_status'] for o in shop.values()} == {'none', 'requested', 'approved', 'completed'}
    assert {(o['order_status'], o['payment_status']) for o in shop.values()} == {('placed', 'pending'), ('placed', 'paid'), ('shipped', 'paid'), ('delivered', 'paid'), ('delivered', 'refunded'), ('cancelled', 'pending'), ('cancelled', 'paid'), ('cancelled', 'refunded')}
    assert max(Counter((o['user'], o['sku']) for o in shop.values()).values()) > 1, '要有同一款买两次的'


def test_a_cancelled_order_cannot_be_paid(shop):
    number, user = next((n, o['user']) for n, o in shop.items() if (o['order_status'], o['payment_status']) == ('cancelled', 'pending'))
    with tools._session() as session, session.begin():
        assert tools.pay(session, user, number, 'card') == {'success': False, 'reason': '订单已取消，不能付款'}


def test_profiles_live_in_their_own_store(tmp_path):
    store = CustomerStore(tmp_path)
    assert store.ids() == sorted({o['customer_id'] for o in ORDERS}) and store.profile('nobody') == {}
    assert all(set(store.profile(u)) == {'name', *TRAITS} for u in store.ids()) and all(15 < store.profile(u)['age'] < 100 for u in store.ids())
    with store.connect() as db:
        db.execute("UPDATE customers SET region='南京' WHERE user_id='customer_a'")
    assert CustomerStore(tmp_path).profile('customer_a')['region'] == '南京', '重启不会覆盖改过的画像'
