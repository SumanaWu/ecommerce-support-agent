"""故障、联网、核对与观测：真正原因可见，内部细节不外露。"""
import json
import time

import httpx
import pytest

from src import context, errors, llm, telemetry, web
from src.errors import ServiceError
from src.verify import unsupported
from tests.helpers import HERE, ME
from tests.team import Model, call


class HTTPError(Exception):
    def __init__(self, status):
        super().__init__(f'secret body {status}')
        self.status_code = status


@pytest.mark.parametrize('status,attempts,code', [(401, 1, 'MODEL_AUTH'), (402, 1, 'MODEL_BALANCE'), (400, 1, 'MODEL_REQUEST'), (429, 2, 'MODEL_BUSY'), (503, 2, 'UNAVAILABLE')])
def test_only_temporary_failures_are_retried(monkeypatch, status, attempts, code):
    monkeypatch.setattr(errors.time, 'sleep', lambda seconds: None)
    calls = []

    def fail():
        calls.append(1)
        raise HTTPError(status)
    with pytest.raises(ServiceError) as caught:
        errors.call_with_retry(fail)
    assert (len(calls), caught.value.code) == (attempts, code) and 'secret' not in str(caught.value)


def test_no_new_attempt_after_the_deadline():
    calls = []

    def fail():
        calls.append(1)
        raise TimeoutError
    with pytest.raises(ServiceError):
        errors.call_with_retry(fail, deadline=time.monotonic() - 1)
    assert len(calls) == 1


def test_one_turn_cannot_call_models_forever(team):
    run = telemetry.Run(ME, 'r')
    token = telemetry.active_run.set(run)
    team.default['lead'] = '好'
    from src.agents import lead
    from langchain_core.messages import SystemMessage
    try:
        for _ in range(telemetry.MAX_MODEL_CALLS):
            llm.call_model(Model(team), [SystemMessage(content=lead.ROLE)], 'lead')
        with pytest.raises(ServiceError, match='上限'):
            llm.call_model(Model(team), [SystemMessage(content=lead.ROLE)], 'lead')
    finally:
        telemetry.active_run.reset(token)


def test_metrics_cover_every_agent_and_tool_without_content(svc, team):
    team.says('lead', TimeoutError(), call('app_help'), '点按钮。')
    svc.chat(ME, HERE, '怎么用呀', 'r')
    svc.learners.shutdown(wait=True)
    metrics = svc.request_metrics(ME, HERE, 'r')
    totals = metrics['totals']
    assert (totals['model_calls'], totals['tool_calls'], totals['retries'], totals['outcome']) == (4, 1, 1, 'completed')
    assert (totals['input_tokens'], totals['cached_tokens'], totals['output_tokens']) == (400, 240, 40)
    assert {s['agent'] for s in metrics['spans'] if s['operation'] == 'chat'} == {'lead', 'memory', 'title'}
    assert '怎么用呀' not in json.dumps(metrics, ensure_ascii=False)
    with pytest.raises(ValueError):
        svc.request_metrics('customer_b', HERE, 'r')


def test_failures_are_counted_and_broken_metrics_do_no_harm(svc, team, monkeypatch):
    team.says('lead', ServiceError('繁忙', 'MODEL_BUSY'))
    svc.chat(ME, HERE, '你好')
    svc.chat(ME, HERE, '你好')
    summary = svc.metrics_summary(ME)
    assert summary['requests'] == 2 and summary['outcomes'] == {'completed': 1, 'failed': 1} and svc.metrics_summary('customer_b')['requests'] == 0
    from src.backend import db
    monkeypatch.setattr(db, 'RunSpan', lambda **values: (_ for _ in ()).throw(RuntimeError('磁盘满')))
    assert svc.chat(ME, HERE, '你好')['status'] == 'completed'


def respond(monkeypatch, *answers):
    sent, answers = [], list(answers)

    def post(url, **options):
        sent.append(options['json'])
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer[0], json=answer[1], request=httpx.Request('POST', url))
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'k')
    monkeypatch.setattr(web.httpx, 'post', post)
    return sent


def test_web_results_get_stable_numbers_and_one_retry(monkeypatch):
    page = {'results': [{'title': '天气', 'url': 'https://example.com', 'snippet': '晴', 'date': '2026-12-01'}]}
    respond(monkeypatch, httpx.ConnectError('断'), (200, page), (200, page))
    first = web.search_web('天气')
    assert first == web.search_web('天气') and first[0]['id'].startswith('WEB-') and first[0]['content'] == '晴'
    sent = respond(monkeypatch, (400, {}))
    with pytest.raises(ServiceError, match='没能联网'):
        web.search_web('天气')
    assert len(sent) == 1
    monkeypatch.delenv('DEEPSEEK_API_KEY')
    with pytest.raises(ServiceError, match='密钥'):
        web.search_web('天气')


def test_private_queries_are_recognised():
    assert all(web.private(q, [1002]) for q in ('1002到哪了', 'a@b.com', '电话13800001111'))
    assert not web.private('2026年耳机怎么选，1000元以内', [1002], ['陈嘉宁']) and web.private('陈嘉宁适合什么耳机', [], ['陈嘉宁'])
    assert web.private('earbuds for Jianing Chen', [], ['陈嘉宁', 'jianing chen']), '英文姓名也算'
    # 型号和规格里的数字不是订单号。
    assert not any(web.private(q, [1080], []) for q in ('1080p摄像头怎么选', 'RTX1080 够用吗', '屏幕 2.1080 英寸'))
    assert all(web.private(q, [1080], []) for q in ('1080号订单', 'where is order 1080.', '订单#1080'))


def test_amounts_periods_and_dates_must_come_from_the_facts():
    facts = '金额 79.99，另一笔 59.99；签收后七日内申请；2026-06-01 下单'
    assert unsupported('一共 139.98，差 20.00，7天内申请，2026年6月1日下单', facts) == []
    assert unsupported('退 88.00，十五天内，2026-06-02', facts) == ['88.00', '十五天', '2026-06-02']


def test_citation_numbers_are_tidied_and_unknown_ones_removed():
    text, used = context.references('可以[POL-001, CAT-01]，也行【POL-001】。假的[POL-999]。编的[POL-001 类：随便写]。[注意]', {'POL-001', 'CAT-01'})
    assert text == '可以[POL-001][CAT-01]，也行[POL-001]。假的。编的。[注意]' and used == ['POL-001', 'CAT-01']
    assert context.plain(text, {'POL-001', 'CAT-01'}) == '可以，也行。假的。编的。[注意]'


def test_history_keeps_the_newest_turn_even_over_budget(monkeypatch):
    turns = [{'user': f'问题{n}', 'reply': '答' * 650, 'after': ''} for n in range(6)]
    monkeypatch.setenv('SUPPORT_HISTORY_TOKENS', '1000')
    messages, earlier = context.history_messages(turns)
    assert messages[-2].content == '问题5' and len(messages) == 4 and earlier == ['问题0', '问题1', '问题2', '问题3']
    turns[-1]['reply'] = '答' * 9000
    assert '……' in context.history_messages(turns)[0][-1].content
