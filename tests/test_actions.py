from concurrent.futures import ThreadPoolExecutor

import pytest

from src import actions, tools
from src.backend.db import get_engine, get_session_factory
from src.backend.seed import seed


@pytest.fixture
def business(tmp_path):
    engine = get_engine('sqlite:///' + str(tmp_path / 'business.sqlite'))
    tools.configure_db(engine)
    with get_session_factory(engine)() as session:
        seed(session)
    yield engine
    engine.dispose()

def test_refund_confirmation_is_durable_and_replayed(business):
    proposal = {'type': 'refund', 'order_id': 1001, 'reason': 'test', 'amount': 1}
    action = actions.prepare_action('customer_a', 'one', 'request', 0, proposal)
    assert action['amount'] == '79.99'
    assert tools.check_refund_eligibility(1001)['eligible']
    replay = actions.prepare_action('customer_a', 'one', 'request', 0, proposal)
    assert replay['action_id'] == action['action_id']
    result = actions.decide_action('customer_a', 'one', action['action_id'], 'confirm')
    assert result['status'] == 'completed'
    assert actions.decide_action('customer_a', 'one', action['action_id'], 'confirm') == result
    assert not tools.check_refund_eligibility(1001)['eligible']

def test_cancel_and_wrong_owner_cannot_write(business):
    action = actions.prepare_action('customer_a', 'one', 'request', 0,
                                    {'type': 'payment', 'order_id': 1003, 'method': 'card'})
    with pytest.raises(ValueError):
        actions.decide_action('customer_b', 'one', action['action_id'], 'confirm')
    assert actions.decide_action('customer_a', 'one', action['action_id'], 'cancel')['status'] == 'cancelled'
    assert actions.decide_action('customer_a', 'one', action['action_id'], 'confirm')['status'] == 'cancelled'
    assert tools.get_payment_status(1003)['status'] == 'pending'


def test_concurrent_confirmation_changes_payment_once(business):
    action = actions.prepare_action('customer_a', 'one', 'request', 0,
                                    {'type': 'payment', 'order_id': 1003, 'method': 'card'})
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: actions.decide_action('customer_a', 'one', action['action_id'], 'confirm'), range(4)))
    assert all(result == results[0] for result in results)
    assert results[0]['status'] == 'completed'
    assert tools.get_payment_status(1003)['status'] == 'paid'

def test_action_failure_rolls_back_business_and_action_log(business, monkeypatch):
    action = actions.prepare_action('customer_a', 'one', 'request', 0,
                                    {'type': 'refund', 'order_id': 1001, 'reason': 'test'})
    original = tools._initiate_refund
    def fail_after_write(*args):
        original(*args)
        raise RuntimeError('crash before commit')
    monkeypatch.setattr(tools, '_initiate_refund', fail_after_write)
    with pytest.raises(RuntimeError):
        actions.decide_action('customer_a', 'one', action['action_id'], 'confirm')
    assert tools.check_refund_eligibility(1001)['eligible']
    monkeypatch.setattr(tools, '_initiate_refund', original)
    assert actions.decide_action('customer_a', 'one', action['action_id'], 'confirm')['status'] == 'completed'
