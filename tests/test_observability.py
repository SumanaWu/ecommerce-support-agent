"""观测、输入预算与事实核验。"""
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from src import context, dialogue, llm, orchestrator, telemetry, tools
from src.errors import ServiceError
from src.planning import make_plan
from src.verify import unsupported
from tests.helpers import install_plan, task
from tests.test_actions import business
from tests.test_customer_refunds import svc


class Model:
    def __init__(self, content='完成', failures=0):
        self.content, self.failures = content, failures

    def invoke(self, messages):
        if self.failures:
            self.failures -= 1
            raise TimeoutError()
        return AIMessage(content=self.content, usage_metadata={'input_tokens': 100, 'output_tokens': 10, 'total_tokens': 110, 'input_token_details': {'cache_read': 60}})


def test_request_metrics_cover_models_tools_retries_and_outcome(svc, monkeypatch):
    planned = json.dumps({'action': 'PLAN', 'tasks': [{'task_id': 't1', 'operation': 'order.shipment', 'targets': [1002], 'source_text': '查1002'},
        {'task_id': 't2', 'operation': 'answer.explain', 'depends_on': ['t1'], 'source_text': '查1002'}]})
    monkeypatch.setattr(orchestrator, 'make_plan', lambda message, history, profile: make_plan(message, history, profile, model=Model(planned, failures=1)))
    monkeypatch.setattr(dialogue, 'get_llm', lambda: Model('包裹在途。'))
    svc.chat('customer_a', 'one', '查1002', request_id='r')
    metrics = svc.request_metrics('customer_a', 'one', 'r')
    totals = metrics['totals']
    assert (totals['model_calls'], totals['tool_calls'], totals['retries'], totals['outcome']) == (2, 2, 1, 'completed')
    assert (totals['input_tokens'], totals['cached_tokens'], totals['output_tokens']) == (200, 120, 20)
    assert {s['agent'] for s in metrics['spans'] if s['operation'] == 'chat'} == {'planner', 'assistant'}
    assert all(s['estimated_tokens'] > 0 for s in metrics['spans'] if s['operation'] == 'chat')
    assert '查1002' not in json.dumps(metrics, ensure_ascii=False)


def test_failed_requests_and_confirmations_are_recorded(svc, monkeypatch):
    monkeypatch.setattr(orchestrator, 'make_plan', lambda *a: make_plan('你好', model=Model(failures=9)))
    with pytest.raises(ServiceError):
        svc.chat('customer_a', 'one', '你好', request_id='bad')
    totals = svc.request_metrics('customer_a', 'one', 'bad')['totals']
    assert totals['outcome'] == 'failed' and totals['errors'] == 1
    install_plan(monkeypatch, task('refund.prepare', [1001]))
    result = svc.chat('customer_a', 'two', '模拟指令', request_id='pay')
    svc.resume('customer_a', 'two', 'pay', 'ok', result['current_action']['action_id'], 'confirm')
    spans = svc.request_metrics('customer_a', 'two', 'pay')['spans']
    assert [s['name'] for s in spans if s['operation'] == 'invoke_workflow'] == ['chat', 'decision']
    summary = svc.metrics_summary('customer_a')
    assert summary['requests'] == 2 and summary['outcomes'] == {'completed': 1, 'failed': 1}
    assert svc.metrics_summary('customer_b')['requests'] == 0


def test_metrics_api_checks_ownership(svc, monkeypatch):
    import api
    monkeypatch.setattr(api, 'service', svc)
    svc.chat('customer_a', 'one', '你好', request_id='r')
    client = TestClient(api.app)
    assert client.get('/requests/r/metrics', params={'user_id': 'customer_a', 'session_id': 'one'}).json()['totals']['outcome'] == 'completed'
    assert client.get('/requests/r/metrics', params={'user_id': 'customer_b', 'session_id': 'one'}).status_code == 409
    assert client.get('/metrics/summary').json()['requests'] == 1
    assert client.get('/users/customer_a/sessions').json()[0]['title'] == '你好'


def test_telemetry_failure_does_not_break_the_answer(svc, monkeypatch):
    monkeypatch.setattr(telemetry, 'RunSpan', None, raising=False)
    from src.backend import db
    monkeypatch.setattr(db, 'RunSpan', lambda **k: (_ for _ in ()).throw(RuntimeError('full')))
    assert svc.chat('customer_a', 'one', '你好')['status'] == 'completed'


def test_model_call_limit_per_turn():
    run = telemetry.Run('a', 'r')
    token = telemetry.active_run.set(run)
    try:
        for _ in range(telemetry.MAX_MODEL_CALLS):
            llm.call_model(Model(), [HumanMessage(content='x')], 'assistant')
        with pytest.raises(ServiceError, match='上限'):
            llm.call_model(Model(), [HumanMessage(content='x')], 'assistant')
    finally:
        telemetry.active_run.reset(token)


def test_history_is_compressed_before_it_is_dropped():
    long = '说明' * 400 + ' [0a0a0a0a-0000-0000-0000-000000000001]\n\nSource / 来源：退货 · 规定 · 1 [0a0a0a0a-0000-0000-0000-000000000001]'
    history = [m for n in range(6) for m in (HumanMessage(content=f'问题{n}'), AIMessage(content=long))]
    light = context.fit_history(history, 99999)
    assert len(light) == 12 and all('来源' not in m.content and '0a0a' not in m.content for m in light)
    fitted = context.fit_history(history, 1200)
    assert context.estimate_messages(fitted) <= 1200
    assert fitted[-2].content == '问题5' and any('已截短' in m.content for m in fitted)
    tiny = context.fit_history(history, 100)
    assert tiny[0].content == '问题5' and len(tiny) == 2


def test_current_question_is_never_trimmed(monkeypatch):
    monkeypatch.setenv('SUPPORT_PLANNER_TOKENS', '1000')
    seen = []
    class Planner:
        def invoke(self, messages):
            seen.append(messages)
            return AIMessage(content='{"action":"DIRECT","answer":"好"}')
    question = '退货' * 900
    make_plan(question, [HumanMessage(content='旧'), AIMessage(content='旧' * 3000)], model=Planner())
    assert seen[0][-1].content == question


@pytest.mark.parametrize('answer,evidence,problem', [
    ('签收后7天内申请', '签收后七日内提出申请', None), ('签收后15天内申请', '签收后七日内提出申请', '15天'),
    ('相差20.00', '79.99 和 59.99', None), ('可退 88.00 元', '79.99', '88.00 元'), ('within seven days', '七日内', None), ('within ten business days', '七日内', 'ten business days'),
    ('已经为您提交退款申请', '', '已经为您提交'), ('我不能说已经为您提交申请', '', None), ('下单于2026-06-10', '2026-06-10', None), ('预计2026年7月1日到', '2026-06-10', '2026年7月1日'),
    ('I have submitted the refund', '', 'I have submitted')])
def test_checkable_claims(answer, evidence, problem):
    found = unsupported(answer, evidence)
    assert any(problem in f or f in problem for f in found) if problem else not found, found


def test_answer_is_revised_once_when_a_claim_has_no_basis(monkeypatch):
    source = {'id': '0a0a0a0a-0000-0000-0000-000000000001', 'title': '退货', 'location': '规定', 'version': '1', 'content': '签收后七日内申请'}
    outputs = iter(['签收后30天内申请[S1]', '签收后七日内申请[S1]'])
    seen = []
    class Answering:
        def invoke(self, messages):
            seen.append(messages)
            return AIMessage(content=json.dumps({'answer': next(outputs), 'source_ids': ['S1'], 'insufficient': False}, ensure_ascii=False))
    monkeypatch.setattr(dialogue, 'get_llm', Answering)
    answer, _ = dialogue.compose('退货期限', {'knowledge': True, 'sources': [source]})
    assert '七日内申请[0a0a0a0a' in answer and '30天' not in answer and '30天' in seen[1][-1].content
    assert source['id'] not in seen[0][-1].content
    monkeypatch.setenv('SUPPORT_DISABLE', 'verify')
    outputs = iter(['签收后30天内申请[S1]'])
    assert '30天' in dialogue.compose('退货期限', {'knowledge': True, 'sources': [source]})[0]


def test_progress_events_follow_real_steps(svc, monkeypatch):
    install_plan(monkeypatch, task('order.shipment', [1002]), task('payment.status', [1003]))
    events = []
    svc.chat('customer_a', 'one', '模拟指令', listener=events.append)
    assert [e['status'] for e in events if e['stage'] == 'plan'] == ['running', 'done']
    assert {(e['task_id'], e['status']) for e in events if e['stage'] == 'task'} == {('t1', 'running'), ('t1', 'succeeded'), ('t2', 'running'), ('t2', 'succeeded')}


def test_no_documents_is_an_honest_answer_not_a_format_error(monkeypatch):
    class Answering:
        def invoke(self, messages):
            return AIMessage(content='{"answer":"没有找到SKU-999的资料[S1]。","source_ids":["S1"],"insufficient":true}')
    monkeypatch.setattr(dialogue, 'get_llm', Answering)
    answer, _ = dialogue.compose('SKU-999', {'knowledge': True, 'sources': []})
    assert answer == '没有找到SKU-999的资料。' and answer.insufficient


def test_order_cards_follow_queried_facts(svc, monkeypatch):
    install_plan(monkeypatch, task('order.details', [1001]), task('refund.prepare', [1006]))
    result = svc.chat('customer_a', 'one', '模拟指令')
    cards = {c['order_id']: c for c in result['order_cards']}
    assert cards[1001]['queried'] and cards[1001]['item'] == 'Wireless Headphones' and 'customer_name' not in cards[1001]
    assert not cards[1006]['queried'] and result['body'] == ''
    assert svc.orders('customer_b')[1009]['item'] == 'Ergonomic Mouse' and 1001 not in svc.orders('customer_b')
