from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from src import tools
from src.backend.db import get_engine, get_session_factory, Ticket, Refund
from src.backend.seed import seed
from src.service import SupportService
from tests.helpers import act

@pytest.fixture
def isolated(tmp_path, monkeypatch):
    engine = get_engine('sqlite:///' + str(tmp_path/'business.sqlite'))
    tools.configure_db(engine)
    with get_session_factory(engine)() as s:
        seed(s)
    yield SupportService(tmp_path/'memory.sqlite'), engine
    engine.dispose()


def test_restart_and_reference_resolution(isolated):
    svc, _ = isolated
    svc.chat('customer_a','one','查询订单 1002 的物流')
    new = SupportService(svc.store.path)
    result = new.chat('customer_a','one','帮我申请退款')
    assert result['agent']=='refund'
    assert result['status'] == 'awaiting_selection'
    assert result['selection']['recent_order_ids'] == [1002]
    assert len(result['selection']['candidates']) == 7
    assert len(new.snapshot('customer_a','one')['turns'])==2


def test_profile_cross_session_and_user_scope(isolated):
    svc, _ = isolated
    svc.store.save_profile('customer_a','简洁','文字')
    svc.chat('customer_a','one','查询订单 1001')
    assert svc.snapshot('customer_a','two')['turns']==[]
    assert svc.store.profile('customer_a')['tone']=='简洁'
    assert svc.store.profile('customer_b')=={}
    assert svc.snapshot('customer_b','one')['turns']==[]


def test_explicit_new_order_overrides_reference(isolated):
    svc,_=isolated
    svc.chat('customer_a','one','查询订单 1002')
    result=svc.chat('customer_a','one','帮我申请订单 1001 的退款')
    assert result['trace'][-1]['result']['pending_action']['order_id'] == 1001
    assert svc.snapshot('customer_a','one')['last_order_id']==1001


def test_bad_order_not_memorized(isolated):
    svc,_=isolated
    svc.chat('customer_a','one','查询订单 9999')
    assert svc.snapshot('customer_a','one')['last_order_id'] is None


def test_complaint_not_classified_by_old_order(isolated):
    svc,engine=isolated
    svc.chat('customer_a','one','查询订单 1001')
    result=svc.chat('customer_a','one','我要投诉这个问题')
    assert result['agent']=='escalate'
    tid=result['trace'][0]['result']['ticket_id']
    with get_session_factory(engine)() as s:
        assert s.get(Ticket,tid).status=='pending'


def attempt(kind, order_id):
    """并发办理：已被其他线程办完时，准备阶段会直接拒绝。"""
    try:
        return act(kind, order_id)['status']
    except ValueError:
        return 'refused'


def test_concurrent_refund_at_most_one_change(isolated):
    _,engine=isolated
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:attempt('refund', 1001), range(6)))
    assert results.count('completed')==1
    with get_session_factory(engine)() as s:
        rows=s.scalars(select(Refund).where(Refund.order_id==1001)).all()
        assert len(rows)==1 and rows[0].status=='requested'


def test_concurrent_payment_at_most_one_change(isolated):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:attempt('payment', 1003), range(6)))
    assert results.count('completed')==1


def test_prepared_actions_do_not_modify_business_data(isolated):
    from src.actions import prepare_action
    refund = prepare_action('customer_a', 'one', 'r', 0, {'type': 'refund', 'order_id': 1001, 'reason': 'test'})
    payment = prepare_action('customer_a', 'one', 'p', 0, {'type': 'payment', 'order_id': 1003, 'method': 'card'})
    assert refund['status'] == payment['status'] == 'pending'
    assert tools.check_refund_eligibility(1001)['eligible'] is True
    assert tools.get_payment_status(1003)['status'] == 'pending'


def test_history_window_and_storage_limit(isolated):
    svc,_=isolated
    histories=[]
    def fake(message,history=None):
        histories.append(len(history))
        return {'reply':'ok','agent':'order','trace':[],'usage':{}}
    for i in range(53):
        svc.chat('customer_a','one','hi',runner=fake)
    assert max(histories)==12
    assert len(svc.snapshot('customer_a','one')['turns'])==50


def test_context_profile_and_mode_are_reset(isolated):
    from src.runtime_context import active_profile
    svc,_=isolated
    svc.store.save_profile('customer_a','简洁','文字')
    seen=[]
    def fake(message,history=None):
        seen.append(active_profile.get())
        return {'reply':'ok','agent':'order','trace':[],'usage':{}}
    svc.chat('customer_a','one','hi',runner=fake)
    assert seen[0]['tone']=='简洁'
    assert active_profile.get()=={}


def test_invalid_input_and_ambiguous_route(isolated):
    svc,_=isolated
    for args in [('a/other','one','hi'),('customer_a','one','x'*2001)]:
        with pytest.raises(ValueError):svc.chat(*args)
