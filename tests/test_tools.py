import pytest

from src import tools
from src.backend.db import get_engine, get_session_factory
from src.backend.seed import seed
from tests.helpers import act


@pytest.fixture(autouse=True)
def seeded_db():
    engine = get_engine("sqlite:///:memory:")
    tools.configure_db(engine)
    session = get_session_factory(engine)()
    seed(session)
    yield


def test_get_order_status_found():
    assert tools.get_order_status(1001) == {"order_id": 1001, "status": "delivered"}


def test_get_order_status_not_found():
    result = tools.get_order_status(9999)
    assert "error" in result


def test_get_order_details():
    result = tools.get_order_details(1002)
    assert result["customer_name"] == "Ben Torres"
    assert result["status"] == "shipped"


def test_track_shipment_delivered():
    result = tools.track_shipment(1001)
    assert result["tracking_message"] == "Delivered."


def test_refund_eligibility_delivered_no_existing_refund():
    result = tools.check_refund_eligibility(1001)
    assert result["eligible"] is True


def test_refund_eligibility_not_delivered():
    result = tools.check_refund_eligibility(1002)  # shipped
    assert result["eligible"] is False
    assert result["reason_code"] == "STATUS_NOT_ELIGIBLE"


def test_refund_eligibility_already_requested():
    result = tools.check_refund_eligibility(1004)  # delivered but refund already requested
    assert result["eligible"] is False
    assert result["reason_code"] == "REFUND_IN_PROGRESS"


def test_get_payment_status():
    result = tools.get_payment_status(1003)
    assert result["status"] == "pending"


def test_only_confirmed_actions_change_money():
    """没有绕过确认的直接付款或退款函数。"""
    assert not hasattr(tools, 'initiate_refund') and not hasattr(tools, 'process_payment')
    assert act('refund', 1001)['status'] == 'completed'
    assert tools.check_refund_eligibility(1001)['eligible'] is False
    assert act('payment', 1003, method='paypal')['status'] == 'completed'
    assert tools.get_payment_status(1003)['status'] == 'paid'
    with pytest.raises(ValueError):
        act('refund', 1002)
    with pytest.raises(ValueError):
        act('payment', 1001)


def test_business_actions_can_be_rolled_back_with_caller_transaction():
    with tools._session() as session:
        assert tools._initiate_refund(session, 1001, 'test')['success'] is True
        assert tools._process_payment(session, 1003, 'card')['success'] is True
        session.rollback()
    assert tools.check_refund_eligibility(1001)['eligible'] is True
    assert tools.get_payment_status(1003)['status'] == 'pending'


def test_system_help_covers_usage_and_does_not_replace_platform_policy():
    text = tools.system_help()
    assert text.count('问：') == text.count('答：') >= 12
    assert '已付款、有可退余额' in text and '以资料库为准' in text
    assert 'support@example.com' not in text


def test_escalate_to_human():
    result = tools.escalate_to_human("agent could not resolve", "user asked about order 9999")
    assert result["escalated"] is True
    assert "ticket_id" in result

