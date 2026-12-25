"""规划的程序补齐与复核：只读任务宽松补全，办理任务严格。"""
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from src import planning
from src.planning import Plan, explicit_orders, make_plan
from src.runtime_context import active_context
from tests.helpers import install_plan, task
from tests.test_actions import business
from tests.test_customer_refunds import svc


class Script:
    """按顺序返回预设输出，并保存收到的消息。"""

    def __init__(self, *outputs):
        self.outputs, self.seen = list(outputs), []

    def invoke(self, messages):
        self.seen.append(list(messages))
        output = self.outputs[min(len(self.seen), len(self.outputs)) - 1]
        return AIMessage(content=output if isinstance(output, str) else json.dumps(output, ensure_ascii=False))


def plan(*tasks):
    return {'action': 'PLAN', 'tasks': [{'task_id': f't{i + 1}', **t} for i, t in enumerate(tasks)]}


def test_read_only_gaps_are_filled_without_another_model_call():
    model = Script(plan({'operation': 'knowledge.search', 'intent': 'prepare', 'query': '退货期限', 'source_text': '不在原文里', 'note': '多余字段'}))
    result, _ = make_plan('退货期限是几天', model=model)
    assert len(model.seen) == 1
    assert [t['operation'] for t in result['tasks']] == ['knowledge.search', 'answer.explain']
    assert result['tasks'][1]['depends_on'] == ['t1'] and result['tasks'][0]['source_text'] == '退货期限是几天'


def test_money_tasks_reject_extra_fields_and_wrong_intent():
    for bad in ({'intent': 'query'}, {'amount': 5}):
        with pytest.raises(RuntimeError):
            make_plan('付1003', model=Script(plan({'operation': 'payment.prepare', 'targets': [1003], 'source_text': '付1003', **bad})))


def test_money_target_must_come_from_the_customer():
    model = Script(plan({'operation': 'refund.prepare', 'targets': [1006], 'source_text': '申请退款'}), plan({'operation': 'refund.prepare', 'targets': [], 'source_text': '申请退款'}))
    result, _ = make_plan('申请退款', model=model)
    assert result['tasks'][0]['targets'] == [] and len(model.seen) == 2
    token = active_context.set({'recent_orders': [1006]})
    try:
        accepted, _ = make_plan('申请退款', model=Script(plan({'operation': 'refund.prepare', 'targets': [1006], 'source_text': '申请退款'})))
    finally:
        active_context.reset(token)
    assert accepted['tasks'][0]['targets'] == [1006]


def test_repair_includes_previous_output_and_reason():
    model = Script('不是JSON', {'action': 'DIRECT', 'answer': '你好'})
    make_plan('你好', model=model)
    assert model.seen[1][-2].content == '不是JSON' and '不是JSON对象' in model.seen[1][-1].content


@pytest.mark.parametrize('message,doubted', [('不要退款，只看1001能不能退', True), ('先别付1003', True), ('只查1003', True),
    ('先付1003，付款成功后查它能不能退款，只查不申请', False), ('帮我申请1003退款，1001不要动', False)])
def test_negation_is_rechecked_once(message, doubted):
    kind = 'refund.prepare' if '退' in message and '付' not in message else 'payment.prepare'
    first = plan({'operation': kind, 'targets': [1003 if '1003' in message else 1001], 'source_text': message})
    model = Script(first, {'action': 'DIRECT', 'answer': '好的，不办理。'})
    result, _ = make_plan(message, model=model)
    assert (len(model.seen) == 2) is doubted
    assert (result['action'] == 'DIRECT') is doubted


def test_forgotten_order_is_rechecked_but_declined_order_is_not():
    only = plan({'operation': 'refund.prepare', 'targets': [1006], 'source_text': '申请退款'})
    model = Script(only)
    make_plan('1001和1006里，只给1006申请退款，1001不要动', model=model)
    assert len(model.seen) == 1
    model = Script(plan({'operation': 'order.shipment', 'targets': [1002], 'source_text': '物流'}),
        plan({'operation': 'order.shipment', 'targets': [1002, 1007], 'source_text': '物流'}))
    result, _ = make_plan('查1002和1007的物流', model=model)
    assert result['tasks'][0]['targets'] == [1002, 1007] and '1007' in model.seen[1][-1].content


def test_order_numbers_ignore_prices_years_and_specs():
    assert explicit_orders('退款1001到1003和1006和1001') == [1001, 1002, 1003, 1006]
    assert explicit_orders('pay for 1008. Then 1009, please') == [1008, 1009]
    assert explicit_orders('预算1000元，2026年，1080p，SKU-1001，3.1415') == []


def test_context_and_stable_prefix():
    token = active_context.set({'recent_orders': [1001, 1006], 'actions': [{'order_id': 1003, 'type': 'payment', 'status': 'completed'}], 'earlier': ['问过保修']})
    model = Script({'action': 'DIRECT', 'answer': '好的'})
    try:
        make_plan('那两笔呢', [HumanMessage(content='早'), AIMessage(content='你好')], {'tone': '简洁'}, model=model)
        make_plan('别的问题', model=model)
    finally:
        active_context.reset(token)
    first, second = model.seen
    assert first[0].content == second[0].content
    assert '1001、1006' in first[-2].content and '1003付款已完成' in first[-2].content and '问过保修' in first[-2].content
    assert '"回答详略": "简洁"' in first[-2].content
    assert first[-1].content == '那两笔呢'


def test_advisor_can_be_switched_off(monkeypatch):
    monkeypatch.setenv('SUPPORT_DISABLE', 'advisor')
    assert 'advisor.consult：' not in planning.system_prompt()
    monkeypatch.delenv('SUPPORT_DISABLE')
    assert 'advisor.consult：' in planning.system_prompt()


def test_unsupported_requests_are_listed_next_to_the_result(svc, monkeypatch):
    message = '取消1010订单，改收货地址，再查1002物流'
    data = plan({'operation': 'order.shipment', 'targets': [1002], 'source_text': '查1002物流'}) | {'cannot': ['取消1010订单', '改收货地址', '', 5]}
    result, _ = make_plan(message, model=Script(data, data))
    assert result['cannot'] == ['取消1010订单', '改收货地址', '5']
    install_plan(monkeypatch, task('order.shipment', [1002]))
    from src import orchestrator
    base = orchestrator.make_plan
    monkeypatch.setattr(orchestrator, 'make_plan', lambda *a: ({**base(*a)[0], 'cannot': ['取消订单']}, {}))
    response = svc.chat('customer_a', 'one', '模拟指令')
    assert response['reply'].startswith('这些事目前不能在这里办理：取消订单。') and '已发货' in response['reply']


def test_order_mentioned_only_to_name_a_product_is_not_rechecked():
    message = 'Does the Webcam 1080p in order 1008 support 4K?'
    model = Script(plan({'operation': 'knowledge.search', 'query': '4K', 'product_ref': 'Webcam 1080p', 'source_text': message}))
    make_plan(message, model=model)
    assert len(model.seen) == 1


def test_one_message_creates_at_most_one_ticket():
    from src.planning import Plan, complete
    message = 'I formally complain about order 1010 and request a human.'
    data = {'action': 'PLAN', 'tasks': [
        {'task_id': 't1', 'operation': 'escalate.ticket', 'reason': 'human', 'source_text': 'request a human'},
        {'task_id': 't2', 'operation': 'escalate.ticket', 'reason': 'complaint', 'source_text': 'I formally complain about order 1010', 'depends_on': ['t1']},
        {'task_id': 't3', 'operation': 'order.shipment', 'targets': [1010], 'source_text': 'order 1010', 'depends_on': ['t2']}]}
    plan = Plan.model_validate(complete(data, message))
    assert [(t.task_id, t.operation, t.depends_on) for t in plan.tasks] == [('t1', 'escalate.ticket', []), ('t3', 'order.shipment', ['t1'])]
    assert plan.tasks[0].reason == 'complaint' and plan.tasks[0].source_text == message


def test_direct_answer_never_shows_internal_operation_names():
    import json
    from langchain_core.messages import AIMessage
    from src.planning import make_plan as real

    class Model:
        replies = ['Use payment.prepare to pay.', 'Say “pay for order 1003” and confirm on the slip.']

        def invoke(self, messages, **kwargs):
            return AIMessage(content=json.dumps({'action': 'DIRECT', 'answer': self.replies.pop(0)}))

        def bind(self, **kwargs):
            return self
    assert real('How do I pay?', model=Model())[0]['answer'].startswith('Say')


def test_english_facts_and_ticket_receipt_contain_no_chinese():
    import re
    from src.receipts import readable, response
    row = readable({'order_id': 1008, 'item': 'Webcam', 'order_status': 'placed', 'payment_status': 'paid', 'method': 'wechat_pay', 'refund_status': 'requested',
        'eligible': False, 'amount': 55, 'refundable_amount': 0, 'reason': '已有退款申请，正在处理中'}, english=True)
    assert not re.search('[\u4e00-\u9fff]', str(row)), row
    task = {'task_id': 't1', 'operation': 'escalate.ticket', 'targets': [], 'depends_on': [], 'conditions': [], 'source_text': 'complain'}
    state = {'message': 'I want to file a complaint', 'plan': {'action': 'PLAN', 'tasks': [task]}, 'actions': [], 'inputs': [],
        'results': {'t1': {'status': 'succeeded', 'facts': [{'ticket_id': 'abc', 'message': '已生成本地待处理工单 #abc。'}], 'trace': []}}}
    reply = response(state)['reply']
    assert '#abc' in reply and not re.search('[\u4e00-\u9fff]', reply)


def test_shopping_advice_must_use_the_catalog():
    from src.planning import Plan, doubts
    direct = Plan(action='DIRECT', answer='可以选垂直鼠标。')
    assert doubts(direct, '手腕疼，想换个鼠标，有什么建议？')
    assert doubts(direct, '会议用的那个摄像头要装驱动吗？')
    assert doubts(Plan(action='CLARIFY', answer='请问是哪一款摄像头？'), '会议用的那个摄像头要装驱动吗？')
    assert not doubts(direct, '鼠标是什么？') and not doubts(direct, '我平时喜欢耳机')
    assert not doubts(direct, '谢谢，不用推荐了')


def test_product_search_waits_for_the_order_that_names_the_product():
    message = '我1006买的东西能带去淋雨吗？'
    order = {'task_id': 't1', 'operation': 'order.details', 'targets': [1006], 'source_text': message}
    search = {'task_id': 't2', 'operation': 'knowledge.search', 'query': '订单1006的商品是否防水', 'knowledge_kind': 'product', 'source_text': message}
    explain = {'task_id': 't3', 'operation': 'answer.explain', 'depends_on': ['t1', 't2'], 'source_text': message}
    from src.planning import complete
    assert complete({'action': 'PLAN', 'tasks': [dict(order), dict(search), dict(explain)]}, message)['tasks'][1]['depends_on'] == ['t1']
    named = complete({'action': 'PLAN', 'tasks': [dict(order), {**search, 'product_ref': 'Bluetooth Speaker', 'query': '是否防水'}, dict(explain)]}, message)
    assert not named['tasks'][1].get('depends_on')


def test_product_name_comes_from_the_order_mentioned_in_the_query():
    from src.experts import search_knowledge
    facts = [{'order_id': 1001, 'item': 'Wireless Headphones'}, {'order_id': 1006, 'item': 'Bluetooth Speaker'}]
    seen = []
    task = {'query': '订单1006的商品是否防水', 'knowledge_kind': 'product', 'depends_on': ['t1']}
    search_knowledge(task, {'results': {'t1': {'facts': facts}}}, lambda name, args, fn: seen.append(args) or {'sources': [{'id': 'x'}]})
    assert [a['product_ref'] for a in seen] == ['Bluetooth Speaker']
    seen.clear()
    both = {**task, 'query': '订单1001和1006的商品哪个防水'}
    search_knowledge(both, {'results': {'t1': {'facts': facts}}}, lambda name, args, fn: seen.append(args) or {'sources': [{'id': 'x'}]})
    assert [a['product_ref'] for a in seen] == ['Wireless Headphones', 'Bluetooth Speaker']


@pytest.mark.parametrize('ref,query,browsed', [('蓝芽音箱', '是否防水', '蓝牙音箱'), ('', '订单里的支架能放多大的电脑', '笔记本支架'), ('SKU-999', '材质', None)])
def test_unknown_product_name_falls_back_to_its_category(monkeypatch, ref, query, browsed):
    from src import experts, knowledge
    store = knowledge.KnowledgeStore.__new__(knowledge.KnowledgeStore)
    monkeypatch.setattr(store, 'categories', lambda kind='': ['蓝牙音箱', '笔记本支架', '无线耳机'], raising=False)
    monkeypatch.setattr(store, 'browse', lambda category: {'knowledge': True, 'sources': [{'id': category}], 'message': ''}, raising=False)
    monkeypatch.setattr(store, 'search', lambda **kwargs: {'knowledge': True, 'sources': [], 'message': '请提供准确商品名称、型号或编号。'}, raising=False)
    monkeypatch.setattr(knowledge, 'get_knowledge', lambda root=None: store)
    task = {'query': query, 'knowledge_kind': 'product', 'product_ref': ref, 'depends_on': []}
    fact = experts.search_knowledge(task, {'results': {}}, lambda name, args, fn: fn(**args))['facts'][0]
    if browsed:
        assert fact['sources'] == [{'id': browsed}] and browsed in fact['message']
    else:
        assert not fact['sources']


def test_unclear_product_name_uses_the_ordered_item_before_the_category():
    from src.experts import search_knowledge
    seen = []

    def call(name, args, fn):
        seen.append((name, args.get('product_ref')))
        return {'sources': [{'id': 'x'}] if args.get('product_ref') == 'Laptop Stand' else []}
    task = {'query': '订单1007中的支架能放多大的电脑', 'knowledge_kind': 'product', 'product_ref': '支架', 'depends_on': ['t1']}
    search_knowledge(task, {'results': {'t1': {'facts': [{'order_id': 1007, 'item': 'Laptop Stand'}]}}}, call)
    assert seen == [('knowledge_search', '支架'), ('knowledge_search', 'Laptop Stand')]


def test_order_number_in_a_product_question_is_not_taken_for_a_model(svc):
    from src.experts import search_knowledge
    seen = []

    def call(name, args, fn):
        seen.append(args.get('order_id') or args.get('product_ref'))
        if name == 'get_order_details':
            return fn(**args)
        return {'sources': [{'id': 'x'}] if args.get('product_ref') == 'Laptop Stand' else []}
    task = {'query': '1007订单的支架能放多大的电脑', 'knowledge_kind': 'product', 'product_ref': '支架', 'depends_on': []}
    fact = search_knowledge(task, {'user_id': 'customer_a', 'results': {}}, call)['facts'][0]
    assert seen == ['支架', 1007, 'Laptop Stand'] and '订单1007' in fact['message']


def test_another_customers_order_number_reveals_nothing(svc):
    from src.experts import ordered_products
    task = {'query': '1010的商品防水吗', 'knowledge_kind': 'product', 'depends_on': []}
    assert ordered_products(task, {'user_id': 'customer_a', 'results': {}}, lambda *a: pytest.fail('不应查询别人的订单')) == {}
