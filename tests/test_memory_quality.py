"""偏好：同义规范化、来源核对、冲突合并、过期、纠错和补写。"""
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from src import dialogue, orchestrator
from src.agents import memory_agent
from src.preferences import canonical, effective, for_prompt, refine
from src.storage import SupportStore
from tests.helpers import day, install_plan
from tests.test_actions import business
from tests.test_customer_refunds import svc


def item(key, value, evidence, origin='observed', operation='set'):
    return dict(key=key, value=value, evidence=evidence, origin=origin, operation=operation)


@pytest.mark.parametrize('key,value,expected', [
    ('detail', '讲细一些', ('detail', '详细')), ('detail', 'in detail', ('detail', '详细')), ('format', '回答简短', ('detail', '简洁')),
    ('format', '喜欢详细解释', ('detail', '详细')), ('format', '先说结论再解释', ('format', '先结论后解释')), ('tone', 'reply in English', ('language', '英文')),
    ('tone', '不使用表情符号', ('tone', '不用表情')), ('shopping_brand', '偏好品牌a', ('shopping_brand', '品牌A')),
    ('shopping_budget', '耳机五百元以内', ('shopping_budget', '耳机≤500元')), ('shopping_budget', '300-500元 键盘', ('shopping_budget', '键盘300–500元')),
    ('shopping_category', 'mechanical keyboards', ('shopping_category', '机械键盘'))])
def test_synonyms_share_one_value(key, value, expected):
    assert canonical(key, value) == expected
    assert canonical(*expected) == expected


def test_origin_is_decided_by_wording_not_by_the_model():
    kept, _ = refine([item('detail', '详细', '我平时喜欢详细解释', 'explicit')], '我平时喜欢详细解释')
    assert kept[0]['origin'] == 'observed'
    kept, _ = refine([item('detail', '简洁', '以后都简短回答')], '以后都简短回答')
    assert kept[0]['origin'] == 'explicit'


@pytest.mark.parametrize('message', ['这次请详细解释', '详细解释，不要保存', '我同事一般喜欢详细解释', 'My friend likes detailed answers'])
def test_temporary_and_other_people_are_dropped(message):
    kept, dropped = refine([item('detail', '详细', message)], message)
    assert not kept and dropped[0]['reason']


def test_same_turn_conflicts():
    message = '以后回答详细点，不对，以后都简短回答'
    kept, dropped = refine([item('detail', '详细', '以后回答详细点'), item('detail', '简洁', '以后都简短回答')], message)
    assert [k['value'] for k in kept] == ['简洁'] and dropped[0]['value'] == '详细'
    message = '我平时喜欢详细解释，也喜欢简短的回答'
    kept, dropped = refine([item('detail', '详细', '喜欢详细解释'), item('detail', '简洁', '喜欢简短的回答')], message)
    assert not kept and len(dropped) == 2


def test_model_is_only_called_when_there_is_a_signal(monkeypatch):
    calls = []
    class Model:
        def invoke(self, messages):
            calls.append(messages)
            return AIMessage(content=json.dumps({'preferences': [item('detail', '讲细些', '平时喜欢讲细些')]}))
    monkeypatch.setattr(dialogue, 'get_llm', Model)
    assert memory_agent.extract('查1002物流') == ([], {}) and not calls
    assert memory_agent.extract('我平时喜欢讲细些')[0][0]['value'] == '详细' and len(calls) == 1


def test_three_differently_worded_observations_activate(tmp_path):
    store = SupportStore(tmp_path / 'memory.sqlite')
    for n, value in enumerate(['详细', '讲细一些', 'detailed explanations']):
        store.apply_memories('a', str(n), [item('detail', value, value)], day(n - 5))
    row = store.memories('a')[0]
    assert row['status'] == 'active' and len(row['evidence']) == 3


def test_old_observations_stop_counting(tmp_path):
    store = SupportStore(tmp_path / 'memory.sqlite')
    for n, when in enumerate([-90, -80, -2, -1]):
        store.apply_memories('a', str(n), [item('detail', '详细', '详细')], day(when))
    assert store.memories('a')[0]['status'] == 'candidate'
    store.apply_memories('a', 'last', [item('detail', '详细', '详细')], day(0))
    assert store.memories('a')[0]['status'] == 'active'


def test_observed_preference_expires_but_explicit_does_not(tmp_path):
    store = SupportStore(tmp_path / 'memory.sqlite')
    for n in range(3):
        store.apply_memories('a', str(n), [item('detail', '详细', '详细')], day(n - 210))
    store.apply_memories('a', 'x', [item('language', '中文', '中文', 'explicit')], day(-400))
    status = {m['key']: m['status'] for m in store.memories('a')}
    assert status == {'detail': 'expired', 'language': 'active'}
    assert for_prompt(store.profile('a')) == {'回复语言': '中文'}
    store.confirm_memory('a', 'detail')
    assert for_prompt(store.profile('a'))['回答详略'] == '详细'


def test_manual_and_automatic_settings_merge_to_one_value():
    learned = {'key': 'detail', 'value': '详细', 'status': 'active', 'origin': 'explicit', 'updated_at': day(-1)}
    assert effective({'tone': '简洁', 'manual_updated_at': day(-2), 'learned_preferences': [learned]})['detail']['value'] == '详细'
    assert effective({'tone': '简洁', 'manual_updated_at': day(0), 'learned_preferences': [learned]})['detail']['value'] == '简洁'
    observed = {**learned, 'origin': 'observed', 'updated_at': day(0)}
    assert effective({'tone': '简洁', 'manual_updated_at': day(-9), 'learned_preferences': [observed]})['detail']['origin'] == 'manual'
    legacy = {**learned, 'key': 'format', 'value': '喜欢详细解释'}
    assert effective({'learned_preferences': [legacy]}) == {'detail': {'value': '详细', 'origin': 'explicit', 'updated_at': learned['updated_at']}}


def test_edit_forget_restore_and_history(tmp_path):
    store = SupportStore(tmp_path / 'memory.sqlite')
    store.set_memory('a', 'detail', '讲细一些')
    assert store.memories('a')[0]['value'] == '详细'
    store.set_memory('a', 'detail', '简洁')
    store.forget_memory('a', 'detail')
    assert not store.profile('a')
    store.restore_memory('a', 'detail')
    assert store.profile('a')['learned_preferences'][0]['value'] == '简洁'
    assert [e['action'] for e in store.memory_events('a')] == ['restore', 'forget', 'edit', 'edit']
    assert not store.memory_events('b')
    for action in (lambda: store.set_memory('a', 'detail', ' '), lambda: store.set_memory('a', 'password', 'x'), lambda: store.confirm_memory('b', 'detail'), lambda: store.restore_memory('b', 'detail')):
        with pytest.raises(ValueError):
            action()


def test_failed_write_is_retried_in_background_without_double_counting(svc, monkeypatch):
    install_plan(monkeypatch, action='DIRECT', answer='好的')
    wanted = [item('language', '英文', '以后用英文', 'explicit')]
    monkeypatch.setattr(orchestrator, 'extract_memory', lambda message: (wanted, {}))
    original = svc.store.apply_memories
    monkeypatch.setattr(svc.store, 'apply_memories', lambda *a: (_ for _ in ()).throw(OSError('disk')))
    result = svc.chat('customer_a', 'one', '以后用英文', request_id='r')
    assert result['reply'] == '好的' and result['memory']['status'] == 'pending'
    monkeypatch.setattr(svc.store, 'apply_memories', original)
    assert svc.flush_memory() == 1 and svc.flush_memory() == 0
    assert len(svc.store.memories('customer_a')[0]['evidence']) == 1
    assert svc.get_request('customer_a', 'one', 'r')['memory']['status'] == 'applied'


def test_failed_extraction_is_queued_with_backoff(svc, monkeypatch):
    install_plan(monkeypatch, action='DIRECT', answer='好的')
    def fail(message):
        raise TimeoutError()
    monkeypatch.setattr(orchestrator, 'extract_memory', fail)
    assert svc.chat('customer_a', 'one', '以后用英文', request_id='r')['memory']['status'] == 'queued'
    monkeypatch.setattr(memory_agent, 'extract', fail)
    assert svc.flush_memory() == 0 and not svc.store.due_memory_jobs()
    with svc.store.connect() as db:
        assert db.execute('SELECT attempts,error FROM memory_jobs').fetchone() == (1, 'TimeoutError')
        db.execute("UPDATE memory_jobs SET next_at='2000-01-01'")
    monkeypatch.setattr(memory_agent, 'extract', lambda message: ([item('language', '英文', '以后用英文', 'explicit')], {}))
    assert svc.flush_memory() == 1
    assert svc.store.memories('customer_a')[0]['status'] == 'active'


def test_memory_api(svc, monkeypatch):
    import api
    monkeypatch.setattr(api, 'service', svc)
    client = TestClient(api.app)
    assert client.put('/users/customer_a/memories/detail', json={'value': '详细点'}).status_code == 200
    body = client.get('/users/customer_a/memories').json()
    assert body['effective']['detail']['value'] == '详细' and body['events'][0]['action'] == 'edit'
    assert client.delete('/users/customer_a/memories/detail').json() == {'status': 'revoked'}
    assert client.post('/users/customer_a/memories/detail/restore').status_code == 200
    assert client.post('/users/customer_a/memories/detail/confirm').status_code == 200
    assert client.put('/users/customer_a/memories/unknown', json={'value': 'x'}).status_code == 400
    assert client.put('/users/bad user/memories/detail', json={'value': 'x'}).status_code == 400
    assert client.get('/users/customer_b/memories').json()['items'] == []


def spoken(svc, monkeypatch, message, answer, *candidates, request='r'):
    from src import orchestrator
    from tests.helpers import install_plan
    install_plan(monkeypatch, action='DIRECT', answer=answer)
    monkeypatch.setattr(orchestrator, 'extract_memory', lambda text: (list(candidates), {}))
    return svc.chat('customer_a', 'one', message, request_id=request)


def test_reply_states_the_real_outcome_instead_of_the_models_promise(svc, monkeypatch):
    seen = dict(key='detail', value='详细', origin='observed', operation='set', evidence='喜欢详细')
    result = spoken(svc, monkeypatch, '我平时喜欢详细一点', '好的，我记住了。之后我会说得更清楚。', seen)
    assert '我记住了' not in result['reply'] and '之后我会' not in result['reply']
    assert '先观察：回答详略“详细”（1/3）' in result['reply'] and '再出现2次' in result['reply']
    budget = dict(key='shopping_budget', value='耳机≤500元', origin='explicit', operation='set', evidence='预算500元')
    result = spoken(svc, monkeypatch, '请记住耳机预算500元', '好的，之后会优先推荐这个价位的款式。', budget, request='b')
    assert result['reply'].startswith('已记住：购物预算“耳机≤500元”。') and '没有商品价格' in result['reply'] and '优先推荐' not in result['reply']
    forget = dict(key='shopping_budget', value='已撤销', origin='explicit', operation='forget', evidence='忘记预算')
    assert spoken(svc, monkeypatch, '忘记预算', '好的。', forget, request='f')['reply'].endswith('已忘记：购物预算。')


def test_reply_does_not_claim_memory_when_nothing_was_saved(svc, monkeypatch):
    result = spoken(svc, monkeypatch, '请记住我叫小王', '好的小王，我记住了。')
    assert '没有保存为长期偏好' in result['reply']
    assert spoken(svc, monkeypatch, '密码是1', '我不会记住密码。', request='p')['reply'] == '我不会记住密码。'


@pytest.mark.parametrize('message', ['记一下，往后跟我说话都简短点', '日后回复请都用英文', '每次都先告诉我结论', 'In future, keep your answers short.', 'Keep in mind that I want tables.'])
def test_lasting_wording_reaches_the_memory_agent_as_explicit(message):
    from src.preferences import EXPLICIT, SIGNAL
    assert SIGNAL.search(message) and EXPLICIT.search(message)


def test_future_promises_without_a_saved_preference_are_corrected():
    from src.preferences import honest
    assert '没有保存为长期偏好' in honest('好的，以后尽量简短。', [])
    assert 'was not saved' in honest("Got it, I'll keep it short from now on.", [], english=True)
    assert honest('订单会保留，以后还能查到。', []) == '订单会保留，以后还能查到。'
