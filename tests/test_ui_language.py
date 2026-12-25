"""中英文切换：界面文字变化，客户、动作和付款方式编号不变。"""
from tests.helpers import language, open_app, press, say, shown
from tests.test_actions import business
from tests.test_customer_refunds import svc
from tests.test_flow import runner


def test_language_switch_keeps_customer_and_action(svc, monkeypatch):
    monkeypatch.setattr('src.service.run_orchestrator', runner, raising=False)
    app = say(open_app(service=svc, monkeypatch=monkeypatch), '申请退款')
    original = svc.snapshot('customer_a', 'case_1')['turns'][-1]['current_action']['action_id']
    language(app, 'English')
    assert 'Orders &amp; After-sales Assistant' in shown(app)
    assert app.chat_input[0].disabled
    assert svc.snapshot('customer_a', 'case_1')['turns'][-1]['current_action']['action_id'] == original
    assert any(b.label == 'Confirm refund' for b in app.button)
    press(app, 'Cancel this one')
    language(app, '中文')
    assert '电商订单与售后助手' in shown(app)
    next(t for t in app.text_input if t.key == 'customer_id').set_value('customer_b').run()
    language(app, 'English')
    assert next(t for t in app.text_input if t.key == 'customer_id').value == 'customer_b'


def test_english_payment_keeps_method_identifiers(svc, monkeypatch):
    from tests.test_payment_selection import payment_runner
    monkeypatch.setattr('src.service.run_orchestrator', payment_runner, raising=False)
    app = say(language(open_app(service=svc, monkeypatch=monkeypatch), 'English'), '帮我用PayPal付款')
    methods = next(s for s in app.selectbox if s.label == 'Payment method')
    assert methods.value is None
    assert 'WeChat Pay' in methods.options
    methods.select('paypal').run()
    assert not app.exception
    assert svc.snapshot('customer_a', 'case_1')['turns'][-1]['current_action']['parameters']['method'] == 'paypal'
    press(app, 'Confirm payment')
    assert not app.chat_input[0].disabled
