"""样例数据：数量、分布和状态要像真实的店，并且互相对得上。"""
from collections import Counter

import pytest

from src import tools
from src.backend.db import get_engine, get_session_factory
from src.backend.seed import CUSTOMERS, ORDERS, seed
from src.customers import NAMED, TRAITS, CustomerStore, habits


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


def test_a_long_list_folds_and_cancelled_orders_stop_asking_for_payment(shop):
    from ui import cards
    rows = tools.orders('customer_a')
    page = cards.manifest(rows)
    assert page.count('<tr>') == 31 and page.index('<details>') > page.index(str(rows[7]['order_id'])) and '显示其余 22 笔' in page
    assert '<details>' not in cards.manifest(rows[:7])
    dropped = next(o for o in shop.values() if (o['order_status'], o['payment_status']) == ('cancelled', 'pending'))
    assert '未付款' in cards.waybill(dropped) and '待付款' not in cards.waybill(dropped) and cards.tone(dropped) == 'tone-rose'


def test_profiles_live_in_their_own_store(tmp_path):
    store = CustomerStore(tmp_path)
    assert store.ids() == sorted({o['customer_id'] for o in ORDERS}) and store.profile('nobody') == {}
    assert all(set(store.profile(u)) == {*NAMED, *TRAITS} for u in store.ids()) and all(15 < store.profile(u)['age'] < 100 for u in store.ids())
    with store.connect() as db:
        db.execute("UPDATE customers SET region='南京' WHERE user_id='customer_a'")
    assert CustomerStore(tmp_path).profile('customer_a')['region'] == '南京', '重启不会覆盖改过的画像'


def test_habits_are_counted_from_orders_with_recent_ones_first():
    from datetime import date, timedelta
    today = date(2026, 1, 1)

    def bought(item, days, status='delivered', refund='none', reason=None):
        return {'item': item, 'order_date': (today - timedelta(days=days)).isoformat(), 'order_status': status, 'amount': '10.00', 'refund_status': refund, 'refund_reason': reason}
    products = {'碗 1': {'name': '碗 1', 'category': '碗'}, '灯 1': {'name': '灯 1', 'category': '灯'}, '灯 2': {'name': '灯 2', 'category': '灯'}, '锅 1': {'name': '锅 1', 'category': '锅'}}
    text = habits([bought('灯 1', 300), bought('灯 2', 280, refund='completed', reason='太暗'), bought('碗 1', 3), bought('碗 1', 40), bought('锅 1', 1, 'cancelled')], products, today)
    assert text.index('碗（2 次，最近 3 天前）') < text.index('灯（2 次，最近 280 天前）') and '锅' not in text, '近的排前面，取消的不算'
    assert '同一款买过不止一次：碗 1（2 次）' in text and '灯 2（太暗）' in text and '近 90 天下单 2 笔' in text
    assert habits([], products) == ''


def test_the_return_period_matches_the_rulebook():
    from pathlib import Path
    rule = (Path(__file__).parents[1] / 'knowledge/policies/POL-101.md').read_text()
    assert tools.RETURN_DAYS == 7 and '签收后七日内' in rule and '直接退款' in rule


def test_product_pages_and_the_program_agree_on_return_needs():
    from pathlib import Path
    from src import returns
    needs = returns._needs()
    pages = {p.stem: p.read_text() for p in (Path(__file__).parents[1] / 'knowledge/products').glob('SKU-*.md')}
    assert set(pages) == set(needs) and any(needs.values())
    assert all((f'退货要求：{need}' in pages[sku]) if need else '退货要求' not in pages[sku] for sku, need in needs.items())
