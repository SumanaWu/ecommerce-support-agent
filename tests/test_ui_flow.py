"""对话页：小票确认、会话列表、重试与放弃、处理过程。"""
import pytest

from src.errors import ServiceError
from tests.helpers import install_plan, open_app, press, say, shown, slips, task
from tests.test_actions import business
from tests.test_customer_refunds import svc
from tests.test_flow import runner


def test_chat_renders_confirmation_in_turn_and_disables_input(svc, monkeypatch):
    monkeypatch.setattr('src.service.run_orchestrator', runner, raising=False)
    app = say(open_app(service=svc, monkeypatch=monkeypatch), '申请退款')
    assert app.chat_input[0].disabled
    assert len(app.chat_message) == 2
    labels = [getattr(element, 'label', None) for element in app.main]
    assert labels.index('确认退款') < labels.index('处理过程')
    press(app, '确认退款')
    assert app.chat_input[0].disabled
    press(app, '取消本项')
    assert not app.chat_input[0].disabled
    assert len(app.chat_message) == 2
    assert [s[2] for s in slips(app)] == ['completed', 'cancelled']


def test_welcome_questions_use_this_customers_orders_and_can_be_sent(svc, monkeypatch):
    monkeypatch.setattr(svc, 'catalog', lambda: ['割草机', '宠物食盆'])
    app = open_app(service=svc, monkeypatch=monkeypatch)
    questions = [b.label for b in app.button if (b.key or '').startswith('start_')]
    assert len(questions) == 12 and '猫碗能放洗碗机吗？' in questions and '帮我付 1003 这笔订单' in questions
    install_plan(monkeypatch, task('order.shipment', [1002]))
    press(app, next(q for q in questions if '1002' in q))
    assert 'data-order="1002"' in shown(app)
    assert not [b for b in app.button if (b.key or '').startswith('start_')]
    app.sidebar.text_input[0].set_value('customer_b').run()
    assert any('1008' in b.label for b in app.button) and not any('1003' in b.label for b in app.button)
    # 换了商品资料，示例跟着换，不写死品类。
    monkeypatch.setattr(svc, 'catalog', lambda: ['割草机'])
    app.run()
    assert any(b.label == '割草机有哪些使用限制？' for b in app.button)


def test_failed_message_can_be_retried_or_abandoned(svc, monkeypatch):
    from src import orchestrator
    planned = orchestrator.make_plan

    def broken(*args):
        raise ServiceError('模型服务繁忙，请稍后重试。', 'MODEL_BUSY')
    monkeypatch.setattr(orchestrator, 'make_plan', broken)
    app = say(open_app(service=svc, monkeypatch=monkeypatch), '1002物流')
    assert '模型服务繁忙，请稍后重试。' in shown(app)
    assert not app.chat_input[0].disabled
    press(app, '放弃')
    assert '已放弃。' in shown(app)
    assert not any(b.label in {'重试', '放弃'} for b in app.button)
    say(app, '1002物流')
    monkeypatch.setattr(orchestrator, 'make_plan', planned)
    press(app, '重试')
    assert 'data-order="1002"' in shown(app)
    with pytest.raises(ValueError):
        svc.abandon('customer_a', 'case_1', svc.snapshot('customer_a', 'case_1')['turns'][-1]['request_id'])


def test_process_panel_shows_plain_results_and_keeps_raw_data_for_developers(svc, monkeypatch):
    install_plan(monkeypatch, task('order.shipment', [1002]), task('refund.prepare', [1001], reason='杂音'))
    app = press(say(open_app(service=svc, monkeypatch=monkeypatch), '模拟指令'), '取消本项')
    assert not app.json
    assert any(e.label == '处理过程' for e in app.expander)
    request = svc.snapshot('customer_a', 'case_1')['turns'][-1]['request_id']
    app.session_state[f'process_customer_a_case_1_{request}'] = True
    app.run()
    assert not app.exception
    text = shown(app)
    assert '**完成**' in text and '**你取消了**' in text and 'class="steps"' in text
    assert not app.json
    next(t for t in app.toggle if t.label == '开发者视图').set_value(True).run()
    assert app.json


def test_four_or_more_orders_become_one_list(svc, monkeypatch):
    install_plan(monkeypatch, task('order.list'))
    app = say(open_app(service=svc, monkeypatch=monkeypatch), '列出全部订单')
    assert shown(app).count('class="manifest"') == 1 and 'waybill' not in shown(app)
    assert '无线耳机' in shown(app) and '129.00' in shown(app)


def test_older_turns_load_on_request(svc, monkeypatch):
    install_plan(monkeypatch, action='DIRECT', answer='你好')
    for index in range(12):
        svc.chat('customer_a', 'case_1', f'第{index}句')
    app = open_app(service=svc, monkeypatch=monkeypatch)
    assert len(app.chat_message) == 20
    press(app, '显示更早的 2 轮')
    assert len(app.chat_message) == 24


def test_sources_are_numbered_by_first_appearance():
    from uuid import uuid4
    from ui.context import cited
    first, second, unused, unknown = (str(uuid4()) for _ in range(4))
    text, numbers = cited(f'**结论：**先看这条[来源ID：{second}]。再看这条[{first}][{unknown}]。\n\n来源：甲、乙', [{'id': first}, {'id': second}, {'id': unused}, {'url': 'https://example.com'}])
    assert numbers == {second: 1, first: 2, unused: 3}
    assert text == '**结论**：先看这条¹。再看这条²。'
    assert cited(f'两条都支持[{first}][{second}]。', [{'id': first}, {'id': second}])[0] == '两条都支持¹,²。'
