"""平台资料没有的内容：联网或用常识补充，由程序注明来源，且不影响已有回答。"""
import json
from types import SimpleNamespace

import pytest

from src import dialogue, experts, planning, receipts
from src.errors import ServiceError

PAGE = {'title': '选购指南', 'url': 'https://example.com/a', 'content': '三口之家一般选200到300升。', 'published_at': '2026-01-01'}
STATE = {'user_id': 'customer_a', 'message': '冰箱一般选多大的', 'profile': {}}
ANSWER = {'answer': '平台没有冰箱。', 'usage': {}, 'sources': []}


def replies(monkeypatch, *payloads):
    """让模型依次返回给定内容，并记录收到的消息。"""
    queue, seen = list(payloads), []

    def model(llm, messages, role, **options):
        seen.append(messages)
        payload = queue.pop(0)
        return SimpleNamespace(content=payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False), usage_metadata=None, response_metadata={})
    monkeypatch.setattr(dialogue, 'call_model', model)
    monkeypatch.setattr(dialogue, 'get_llm', lambda: None)
    return seen


def fill(monkeypatch, query='冰箱一般选多大容量', pages=(PAGE,), state=STATE):
    searched = []
    monkeypatch.setattr(experts, 'customer_orders', lambda user: [1001])
    monkeypatch.setattr(dialogue, 'search_web', lambda query: searched.append(query) or {'sources': list(pages)})
    return experts.supplement(state, lambda name, args, fn: fn(**args), query, dict(ANSWER)), searched


@pytest.mark.parametrize('used,label,links', [([1], '联网搜索所得', 1), ([], 'AI 的通用常识，未经查证', 0), ([9], 'AI 的通用常识，未经查证', 0)])
def test_label_follows_what_was_really_used(monkeypatch, used, label, links):
    replies(monkeypatch, {'answer': '三口之家一般选200到300升。', 'used': used})
    result, searched = fill(monkeypatch)
    assert searched == ['冰箱一般选多大容量']
    assert result['answer'].startswith('平台没有冰箱。') and label in result['answer'] and len(result['sources']) == links


def test_prices_are_never_filled_in_from_the_web(monkeypatch):
    replies(monkeypatch, {'platform_only': True, 'answer': '市面上一般几百元。', 'used': [1]})
    result, _ = fill(monkeypatch)
    assert result['answer'] == '平台没有冰箱。' and not result['sources']


def test_invented_period_is_not_presented_as_a_search_result(monkeypatch):
    seen = replies(monkeypatch, *[{'answer': '一般保修36个月。', 'used': [1]}] * 2)
    result, _ = fill(monkeypatch)
    assert len(seen) == 2 and result['answer'] == '平台没有冰箱。' and not result['sources']


@pytest.mark.parametrize('query', ['', '订单1001怎么修', '1001 耳机 维修', 'a@b.com 的耳机', '13800001111 冰箱'])
def test_nothing_private_is_sent_out(monkeypatch, query):
    replies(monkeypatch)
    result, searched = fill(monkeypatch, query)
    assert not searched and result == ANSWER


def test_supplement_can_be_disabled_and_never_breaks_the_answer(monkeypatch):
    def down(*args, **options):
        raise ServiceError('模型不可用')
    replies(monkeypatch)
    monkeypatch.setattr(dialogue, 'call_model', down)
    assert fill(monkeypatch)[0] == ANSWER
    monkeypatch.setenv('SUPPORT_DISABLE', 'web')
    assert fill(monkeypatch) == (ANSWER, [])


def test_search_outage_falls_back_to_labelled_general_knowledge(monkeypatch):
    replies(monkeypatch, {'answer': 'A family of three usually needs a medium one.', 'used': []})
    result, _ = fill(monkeypatch, pages=(), state={**STATE, 'message': 'What size of fridge do people usually choose?'})
    assert 'general knowledge from the AI, not verified' in result['answer']


def test_document_answer_reports_what_can_be_looked_up(monkeypatch):
    replies(monkeypatch, {'answer': '平台没有冰箱。', 'source_ids': [], 'insufficient': True, 'web_query': '冰箱一般选多大容量'})
    answer, _ = dialogue.compose('冰箱一般选多大的', [{'knowledge': True, 'sources': [], 'message': '没有'}])
    assert answer.lookup == '冰箱一般选多大容量'


def test_advisor_lookup_line_is_removed_from_the_reply():
    from src.agents.advisor import split_lookup
    assert split_lookup('选这款。\n待查：青轴和红轴的区别\n下一步：查1001') == ('选这款。\n\n下一步：查1001', '青轴和红轴的区别')
    assert split_lookup('没有这一行') == ('没有这一行', '')


@pytest.mark.parametrize('general,message,note', [(True, '蓝牙是什么原理', 'AI 的通用知识'), (True, 'What is Bluetooth?', 'General knowledge from the AI'), (False, '你好', '')])
def test_general_knowledge_replies_are_labelled(general, message, note):
    plan = planning.complete({'action': 'DIRECT', 'answer': '回答', 'general': general}, message)
    reply = receipts.response({'plan': planning.Plan.model_validate(plan).model_dump(), 'results': {}, 'actions': [], 'inputs': [], 'message': message})['reply']
    assert reply.startswith('回答') and (note in reply if note else reply == '回答')


def test_missing_category_names_what_is_sold_instead_of_asking_for_a_model(monkeypatch):
    monkeypatch.setattr(experts, 'customer_orders', lambda user: [])
    monkeypatch.setattr(experts, 'get_catalog', lambda root: ['割草机', '洒水壶'])
    monkeypatch.setattr(experts, 'query_knowledge', lambda root, **args: {'knowledge': True, 'sources': [], 'message': '请提供商品名称、型号或编号。'})
    monkeypatch.setattr('src.knowledge.get_knowledge', lambda root=None: SimpleNamespace(category_for=lambda text: ''))
    task = {'query': '冰箱容量', 'knowledge_kind': 'product', 'product_ref': '冰箱', 'category': '', 'depends_on': []}
    facts = experts.search_knowledge(task, {'user_id': 'customer_a', 'results': {}}, lambda name, args, fn: fn(**args))['facts']
    assert '割草机、洒水壶' in facts[0]['message'] and '请提供' not in facts[0]['message']


def test_rules_are_not_crowded_out_by_product_pages(monkeypatch):
    searched = []

    def query_knowledge(root, **args):
        searched.append(args['kind'])
        kind = 'policy' if args['kind'] == 'policy' else 'product'
        return {'knowledge': True, 'sources': [{'id': kind, 'kind': kind}], 'message': ''}
    monkeypatch.setattr(experts, 'query_knowledge', query_knowledge)
    task = {'query': '保修多久', 'knowledge_kind': 'all', 'product_ref': '', 'category': '', 'depends_on': []}
    facts = experts.search_knowledge(task, STATE, lambda name, args, fn: fn(**args))['facts']
    assert searched == ['all', 'policy'] and [f['sources'][0]['id'] for f in facts] == ['product', 'policy']
