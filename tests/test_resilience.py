"""故障时的表现：真正原因可见、部分结果可用、会话不被锁死、内部错误不外露。"""
import json
import threading
import time

import httpx
import pytest
from langchain_core.messages import AIMessage

from src import dialogue, errors, experts, orchestrator, tools
from src.errors import ServiceError
from tests.helpers import install_plan, task
from tests.test_actions import business
from tests.test_customer_refunds import svc


def ask(svc, text='模拟指令', request='chat', user='customer_a'):
    return svc.chat(user, 'one', text, request_id=request)


def broken_library(**kwargs):
    raise ConnectionError('Connection refused 127.0.0.1:6333')


def test_library_outage_shows_the_real_reason(svc, monkeypatch):
    install_plan(monkeypatch, task('knowledge.search', query='退货期限'), task('answer.explain', depends_on=['t1']))
    monkeypatch.setattr(svc.knowledge, 'search', broken_library)
    result = ask(svc)
    assert result['status'] == 'completed'
    assert '资料库暂时连接不上' in result['reply'] and 'Qdrant' in result['reply']
    assert '6333' not in result['reply'] and '前置' not in result['reply']
    assert result['tasks'][0]['reason_code'] == 'KNOWLEDGE_UNAVAILABLE'


def test_partial_sources_still_get_an_explanation(svc, monkeypatch):
    install_plan(monkeypatch, task('order.shipment', [1002]), task('search.web', query='北京天气'), task('answer.explain', depends_on=['t1', 't2']))
    monkeypatch.setattr(dialogue, 'search_web', lambda query: {'error': '本次未能获取最新资料，请稍后重试。', 'sources': []})
    seen = []
    monkeypatch.setattr(dialogue, 'compose', lambda question, facts, history=None, focus=None: (seen.append(facts) or '包裹在途，天气没有查到。', {}))
    result = ask(svc)
    assert result['tasks'][2]['status'] == 'succeeded' and '天气没有查到' in result['reply']
    shipment, weather = seen[0]
    assert weather['status'] == 'failed'
    assert shipment['facts'][0]['订单状态'] == '已发货，运输中'


def test_library_outage_is_reported_next_to_partial_explanation(svc, monkeypatch):
    install_plan(monkeypatch, task('order.shipment', [1002]), task('knowledge.search', query='延误规则'), task('answer.explain', depends_on=['t1', 't2']))
    monkeypatch.setattr(svc.knowledge, 'search', broken_library)
    monkeypatch.setattr(dialogue, 'compose', lambda *a: ('包裹仍在途。', {}))
    result = ask(svc)
    assert '包裹仍在途' in result['reply'] and '资料库暂时连接不上' in result['reply']


def test_failed_planning_can_be_retried_or_abandoned(svc, monkeypatch):
    def fail(*args):
        raise ServiceError('模型服务繁忙，请稍后重试。', 'MODEL_BUSY')
    monkeypatch.setattr(orchestrator, 'make_plan', fail)
    with pytest.raises(ServiceError, match='繁忙'):
        ask(svc, request='first')
    turn = svc.snapshot('customer_a', 'one')['turns'][0]
    assert turn['status'] == 'failed' and turn['retryable'] and turn['reason_code'] == 'MODEL_BUSY'
    install_plan(monkeypatch, task('order.status', [1002]))
    assert ask(svc, request='second')['status'] == 'completed'
    assert ask(svc, request='first')['status'] == 'completed'
    assert [t['status'] for t in svc.snapshot('customer_a', 'one')['turns']] == ['completed', 'completed']


def test_failure_after_planning_keeps_the_session_reserved(svc, monkeypatch):
    from src.service import ConflictError
    install_plan(monkeypatch, task('refund.prepare', [1001]))
    original = svc._graph_result
    monkeypatch.setattr(svc, '_graph_result', lambda *a: (_ for _ in ()).throw(RuntimeError('lost')))
    with pytest.raises(RuntimeError):
        ask(svc, request='first')
    monkeypatch.setattr(svc, '_graph_result', original)
    with pytest.raises(ConflictError):
        ask(svc, request='second')
    assert ask(svc, request='first')['status'] == 'awaiting_confirmation'


def test_internal_errors_are_never_shown(svc, monkeypatch):
    import sqlite3
    install_plan(monkeypatch, task('order.status', [1002]), task('payment.status', [1003]))
    def fail(order_id):
        raise sqlite3.OperationalError('no such table: orders [SQL: SELECT * FROM orders]')
    monkeypatch.setattr(tools, 'get_order_status', fail)
    result = ask(svc)
    assert result['tasks'][0]['status'] == 'failed' and result['tasks'][1]['status'] == 'succeeded'
    text = json.dumps(result, ensure_ascii=False)
    assert 'SELECT' not in text and 'sqlite3' not in text and 'no such table' not in text


def test_customers_do_not_wait_for_each_other(svc, monkeypatch):
    plan = orchestrator.make_plan
    started, release = threading.Event(), threading.Event()
    def slow(message, history=None, profile=None):
        if message == '慢':
            started.set()
            assert release.wait(10)
        return plan('你好', history, profile)
    monkeypatch.setattr(orchestrator, 'make_plan', slow)
    worker = threading.Thread(target=lambda: svc.chat('customer_a', 'one', '慢', request_id='slow'))
    worker.start()
    try:
        assert started.wait(10)
        begin = time.monotonic()
        assert svc.chat('customer_b', 'one', '你好', request_id='fast')['status'] == 'completed'
        assert time.monotonic() - begin < 5 and worker.is_alive()
    finally:
        release.set()
        worker.join(10)


class HTTPError(Exception):
    def __init__(self, status):
        super().__init__(f'secret body {status}')
        self.status_code = status


@pytest.mark.parametrize('status,attempts,code', [(401, 1, 'MODEL_AUTH'), (402, 1, 'MODEL_BALANCE'), (400, 1, 'MODEL_REQUEST'), (429, 2, 'MODEL_BUSY'), (503, 2, 'UNAVAILABLE')])
def test_retry_only_for_temporary_failures(monkeypatch, status, attempts, code):
    monkeypatch.setattr(errors.time, 'sleep', lambda seconds: None)
    calls = []
    def fail():
        calls.append(1)
        raise HTTPError(status)
    with pytest.raises(ServiceError) as caught:
        errors.call_with_retry(fail)
    assert len(calls) == attempts and caught.value.code == code and 'secret' not in str(caught.value)


def test_no_new_attempt_after_the_deadline():
    calls = []
    def fail():
        calls.append(1)
        raise TimeoutError()
    with pytest.raises(ServiceError):
        errors.call_with_retry(fail, deadline=time.monotonic() - 1)
    assert len(calls) == 1


def test_search_summary_is_written_only_when_nobody_else_explains_it(svc, monkeypatch):
    calls = []
    monkeypatch.setattr(dialogue, 'search_web', lambda query: {'sources': [{'title': '天气', 'url': 'https://example.com', 'content': '晴'}]})
    monkeypatch.setattr(dialogue, 'compose', lambda *a: (calls.append(a) or '今天晴。', {}))
    install_plan(monkeypatch, task('search.web', query='北京天气'), task('answer.explain', depends_on=['t1']))
    assert ask(svc, request='both')['reply'].count('今天晴。') == 1 and len(calls) == 1
    install_plan(monkeypatch, task('search.web', query='北京天气'))
    assert '今天晴。' in ask(svc, request='alone')['reply'] and len(calls) == 2


def test_web_facts_survive_a_failed_synthesis(svc, monkeypatch):
    monkeypatch.setattr(dialogue, 'search_web', lambda query: {'sources': [{'title': '天气', 'url': 'https://example.com', 'content': '晴'}]})
    def compose(question, facts, history=None, focus=None):
        if 't1' in facts:
            raise ServiceError('服务响应超时，请稍后重试。', 'TIMEOUT')
        return '今天晴。', {}
    monkeypatch.setattr(dialogue, 'compose', compose)
    install_plan(monkeypatch, task('search.web', query='北京天气'), task('answer.explain', depends_on=['t1']))
    assert '今天晴。' in ask(svc)['reply']


def test_english_question_gets_an_english_receipt(svc, monkeypatch):
    install_plan(monkeypatch, task('order.shipment', [1002]), task('refund.check', [1002]))
    reply = ask(svc, 'Where is order 1002 and can I get a refund?')['reply']
    assert '**Order 1002**' in reply and 'Shipped, in transit' in reply and 'Only paid orders' in reply
    assert not __import__('re').search(r'[\u4e00-\u9fff]', reply)


def test_review_adds_one_read_only_round_when_evidence_is_missing(svc, monkeypatch):
    install_plan(monkeypatch, task('knowledge.search', query='清洗'), task('answer.explain', depends_on=['t1']))
    monkeypatch.setattr(svc.knowledge, 'search', lambda **kwargs: {'knowledge': True, 'sources': []})
    answers = iter([('资料里没有找到。', True), ('用干布清洁。', True)])
    def compose(*args):
        text, missing = next(answers)
        answer = dialogue.Answer(text)
        answer.insufficient = missing
        return answer, {}
    monkeypatch.setattr(dialogue, 'compose', compose)
    rounds = []
    def followup(message, history, profile, plan, findings):
        rounds.append(findings)
        extra = [{**t, 'task_id': f't{i + 3}', 'depends_on': ['t3'] if i else []} for i, t in enumerate(plan['tasks'])]
        return extra, {}
    monkeypatch.setattr(orchestrator, 'make_followup', followup)
    result = ask(svc)
    assert len(rounds) == 1 and result['reply'] == '用干布清洁。'
    assert [t['status'] for t in result['tasks']] == ['succeeded'] * 4


def test_review_failure_keeps_the_first_answer(svc, monkeypatch):
    install_plan(monkeypatch, task('knowledge.search', query='清洗'), task('answer.explain', depends_on=['t1']))
    monkeypatch.setattr(svc.knowledge, 'search', lambda **kwargs: {'knowledge': True, 'sources': []})
    answer = dialogue.Answer('资料里没有找到。')
    answer.insufficient = True
    monkeypatch.setattr(dialogue, 'compose', lambda *a: (answer, {}))
    monkeypatch.setattr(orchestrator, 'make_followup', lambda *a: (_ for _ in ()).throw(ServiceError('忙')))
    assert ask(svc)['reply'] == '资料里没有找到。'


def test_system_help_answers_only_its_own_part(svc, monkeypatch):
    message = '查1002物流，再说明选单怎么用'
    install_plan(monkeypatch, {**task('order.shipment', [1002]), 'source_text': '查1002物流'}, {**task('faq.policies'), 'source_text': '说明选单怎么用'})
    seen = []
    monkeypatch.setattr(dialogue, 'compose', lambda question, facts, history=None, focus=None: (seen.append(focus) or '勾选订单后提交。', {}))
    assert '勾选订单后提交' in svc.chat('customer_a', 'one', message)['reply']
    assert seen == ['说明选单怎么用']


def test_web_search_answers_only_its_own_part(svc, monkeypatch):
    install_plan(monkeypatch, {**task('order.shipment', [1002]), 'source_text': '查1002物流'}, {**task('search.web', query='北京天气'), 'source_text': '北京天气怎么样'})
    monkeypatch.setattr(dialogue, 'search_web', lambda query: {'sources': [{'id': 'w1', 'title': '天气', 'url': 'https://example.com', 'content': '晴'}]})
    seen = []
    monkeypatch.setattr(dialogue, 'compose', lambda question, facts, history=None, focus=None: (seen.append(focus) or '晴。', {}))
    svc.chat('customer_a', 'one', '查1002物流，再看看北京天气怎么样')
    assert seen == ['北京天气怎么样']


def test_follow_up_answer_keeps_the_order_facts(svc, monkeypatch):
    install_plan(monkeypatch, task('order.details', [1006]), task('knowledge.search', query='防水'), task('answer.explain', depends_on=['t1', 't2']))
    source = {'id': '0a0a0a0a-0000-0000-0000-000000000009', 'doc_id': 'SKU-026', 'title': '音箱', 'location': '限制', 'version': '1', 'content': 'IPX5'}
    monkeypatch.setattr(svc.knowledge, 'search', lambda **kwargs: {'knowledge': True, 'sources': [source]})
    base = dict(target_from=None, conditions=[], condition_mode='all', topics=[], knowledge_kind='product', product_ref='', category='', reason='', targets=[], source_text='防水吗')
    monkeypatch.setattr(orchestrator, 'make_followup', lambda *a: ([{**base, 'task_id': 't4', 'operation': 'knowledge.search', 'intent': 'query', 'query': '音箱防水', 'depends_on': []},
        {**base, 'task_id': 't5', 'operation': 'answer.explain', 'intent': 'query', 'query': '', 'depends_on': ['t4']}], {}))
    seen = []

    def compose(question, facts, history=None, focus=None):
        seen.append(facts)
        answer = dialogue.Answer('资料不足。' if len(seen) == 1 else '可以短时间淋雨。')
        answer.insufficient = len(seen) == 1
        return answer, {}
    monkeypatch.setattr(dialogue, 'compose', compose)
    result = ask(svc)
    assert '可以短时间淋雨' in result['reply'] and '资料不足' not in result['reply']
    assert seen[1][0]['facts'][0]['订单号'] == 1006 and len(seen) == 2
