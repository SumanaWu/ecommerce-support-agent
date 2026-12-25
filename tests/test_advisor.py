"""顾问 Agent：只读、有步数上限、资料编号可还原、下一步只作为普通消息。"""
import json

import pytest
from langchain_core.messages import AIMessage

from src import dialogue
from src.agents import advisor
from tests.helpers import install_plan, task
from tests.test_actions import business
from tests.test_customer_refunds import svc

SOURCE = {'id': '0a0a0a0a-0000-0000-0000-000000000001', 'doc_id': 'POL-111', 'title': '先排查', 'location': '具体规定', 'version': '1', 'content': '功能故障先排查使用环境，三日内反馈。'}


class Model:
    def __init__(self, *steps):
        self.steps, self.seen, self.bound = list(steps), [], []

    def bind_tools(self, tools):
        self.bound.append([t.name for t in tools])
        return self

    def invoke(self, messages):
        self.seen.append(list(messages))
        step = self.steps[min(len(self.seen), len(self.steps)) - 1]
        return step if isinstance(step, AIMessage) else AIMessage(content=step)


def calls(*items):
    return AIMessage(content='', tool_calls=[{'name': n, 'args': a, 'id': str(i), 'type': 'tool_call'} for i, (n, a) in enumerate(items)])


@pytest.fixture
def desk(svc, monkeypatch):
    monkeypatch.setattr(svc.knowledge, 'search', lambda **kwargs: {'knowledge': True, 'sources': [SOURCE]})
    monkeypatch.setattr(svc.knowledge, 'categories', lambda kind='': ['无线耳机'])
    def run(model, targets=(), **extra):
        monkeypatch.setattr(dialogue, 'get_llm', lambda: model)
        install_plan(monkeypatch, task('advisor.consult', targets, **extra))
        return svc.chat('customer_a', 'one', '模拟指令', request_id=str(id(model)))
    return run


def test_known_order_is_checked_before_the_first_model_call(desk):
    model = Model('先检查蓝牙连接[S1]。\n下一步：查1001的退款资格')
    result = desk(model, [1001])
    assert len(model.seen) == 1
    assert {'get_order_details', 'check_refund_eligibility', 'knowledge_search', 'compose'} == {t['tool'] for t in result['trace']}
    assert f"[{SOURCE['id']}]" in result['reply'] and 'S1' not in result['reply'].split('Source')[0]
    assert result['sources'] == [SOURCE] and result['suggestions'] == ['查1001的退款资格']
    assert '下一步' not in result['reply'] and result['recent_order_ids'] == [1001]
    assert not result['actions']


def test_only_read_tools_exist_and_unknown_calls_are_refused(desk):
    names = {t.name for t in advisor.TOOLS}
    assert names == {'my_orders', 'order_overview', 'search_policy', 'product_manual', 'browse_products'}
    model = Model(calls(('process_payment', {'order_id': 1003}), ('order_overview', {'order_id': 1001, 'user_id': 'customer_b'}), ('order_overview', {'order_id': 1009})), '没有查到这笔订单。')
    result = desk(model)
    replies = [json.loads(m.content) for m in model.seen[1] if m.type == 'tool']
    assert '不存在' in replies[0]['error'] and '不正确' in replies[1]['error'] and '无权访问' in replies[2]['说明' if '说明' in replies[2] else 'error']
    assert '29.99' not in json.dumps(replies, ensure_ascii=False)
    assert result['status'] == 'completed'


def test_step_limit_forces_an_answer(desk):
    model = Model(*[calls(('my_orders', {}))] * 3, '目前只有 1003 待付款。')
    result = desk(model)
    assert len(model.seen) == advisor.MAX_STEPS and len(model.bound) == advisor.MAX_STEPS - 1
    assert '1003' in result['reply'] and '不再调用工具' in model.seen[-1][-1].content


def test_unsupported_claims_are_revised_once(desk):
    model = Model('保修 24 个月，已经为您提交申请[S1]。', '资料要求先排查使用环境[S1]。')
    result = desk(model, [1001])
    assert len(model.seen) == 2 and '24 个月' in model.seen[1][-1].content
    assert '24' not in result['reply'].split('Source')[0]


def test_library_outage_is_disclosed(svc, monkeypatch):
    def down(**kwargs):
        raise ConnectionError('refused')
    monkeypatch.setattr(svc.knowledge, 'search', down)
    monkeypatch.setattr(svc.knowledge, 'categories', lambda kind='': [])
    monkeypatch.setattr(dialogue, 'get_llm', lambda: Model('这笔订单已签收，可以先检查连接。'))
    install_plan(monkeypatch, task('advisor.consult', [1001]))
    assert '资料库暂时连接不上' in svc.chat('customer_a', 'one', '模拟指令')['reply']


def test_suggestions_are_plain_messages():
    body, items = advisor.split_suggestions('先排查。\n- **下一步：** “帮我申请1001的退款”\nNext: Track order 1002\n下一步：多余的一条')
    assert body == '先排查。' and items == ['帮我申请1001的退款', 'Track order 1002']


def test_answer_in_the_wrong_language_is_rewritten(svc, monkeypatch):
    monkeypatch.setattr(svc.knowledge, 'search', lambda **kwargs: {'knowledge': True, 'sources': [SOURCE]})
    monkeypatch.setattr(svc.knowledge, 'categories', lambda kind='': ['无线耳机'])
    model = Model('请先检查蓝牙连接，再决定是否申请退款[S1]。', 'Check the Bluetooth connection first, then decide [S1].')
    monkeypatch.setattr(dialogue, 'get_llm', lambda: model)
    install_plan(monkeypatch, {**task('advisor.consult', [1001]), 'source_text': 'The headphones crackle'})
    reply = svc.chat('customer_a', 'one', 'The headphones from order 1001 crackle, what now?')['reply']
    assert reply.startswith('Check the Bluetooth') and 'must be written in English' in str(model.seen[-1])


def test_language_check_allows_names_and_short_answers():
    from src.verify import wrong_language
    assert not wrong_language('No. The webcam (1080p摄像头) does not support 4K video or Windows Hello.', True)
    assert not wrong_language('SKU-006 为 USB-C 有线连接，87 键，型号 SIM-02-01，Mechanical Keyboard。', False)
    assert not wrong_language('PayPal', False)
    assert wrong_language('订单 1001 已签收，可以申请退款。', True)
    assert wrong_language('The order has been delivered and it can be refunded once you confirm the request in the page.', False)


def test_order_questions_check_the_rules_even_when_a_category_is_given(desk):
    result = desk(Model('先停用[S1]。'), [1001], category='无线耳机')
    tools = [t['tool'] for t in result['trace']]
    assert 'knowledge_search' in tools and 'browse_products' not in tools


def test_advice_without_any_lookup_is_marked_as_general_knowledge(desk):
    assert 'AI 的通用知识' in desk(Model('一般选 300 升左右。'))['reply']
    assert 'AI 的通用知识' not in desk(Model('可以申请退款[S1]。'), [1001])['reply']


def test_every_category_in_the_question_is_browsed_first(desk, svc, monkeypatch):
    monkeypatch.setattr(svc.knowledge, 'categories', lambda kind='': ['无线耳机', '降噪耳塞', '台灯'])
    monkeypatch.setattr(svc.knowledge, 'browse', lambda category: {'knowledge': True, 'sources': [SOURCE]})
    result = desk(Model('没有价格信息[S1]。'), query='耳机多少钱（涉及品类：无线耳机、降噪耳塞）')
    assert [t['args']['category'] for t in result['trace'] if t['tool'] == 'browse_products'] == ['无线耳机', '降噪耳塞']
