"""HTTP 接口与页面共用同一套服务和同一套边界。"""
import pytest
from fastapi.testclient import TestClient

import api
from tests.helpers import HERE, ME, order
from tests.team import slip

WHO = {'user_id': ME, 'session_id': HERE}


@pytest.fixture
def http(svc, monkeypatch):
    monkeypatch.setattr(api, 'service', svc)
    return TestClient(api.app)


def test_chat_and_replay(http, team):
    team.says('lead', '你好呀。')
    assert http.get('/health').json() == {'status': 'ok'}
    first = http.post('/chat', json={**WHO, 'message': '你好', 'request_id': 'r'}).json()
    assert first['reply'] == '你好呀。' and http.get('/requests/r', params=WHO).json() == first
    assert http.get('/requests/r', params={**WHO, 'user_id': 'customer_b'}).status_code == 409
    assert http.post('/chat', json={**WHO, 'message': '别的', 'request_id': 'r'}).status_code == 409
    assert http.post('/chat', json={'message': '你好'}).json()['session_id']
    assert [s['title'] for s in http.get(f'/users/{ME}/sessions').json()][-1] == '你好'


@pytest.mark.parametrize('body', [{'message': ''}, {'message': 'hi', 'mode': 'demo'}, {'message': 'hi', 'user_id': 'a b'}])
def test_invalid_messages(http, body):
    assert http.post('/chat', json=body).status_code in {400, 422}


def test_slips_are_the_only_way_to_change_money(http, team):
    team.says('lead', ('备好了。', slip('payment', 1003)))
    entry = http.post('/chat', json={**WHO, 'message': '付款'}).json()['slips'][0]
    url = f"/slips/{entry['slip_id']}/decide"
    assert http.post(url, json={**WHO, 'decision': 'confirm'}).status_code == 400
    assert http.post(url, json={**WHO, 'user_id': 'customer_b', 'decision': 'confirm', 'method': 'card'}).status_code == 400
    assert http.post(url, json={**WHO, 'decision': 'maybe'}).status_code == 422
    assert http.post(url, json={**WHO, 'decision': 'confirm', 'order_ids': ['1003']}).status_code == 422
    assert order(1003)['payment_status'] == 'pending'
    body = {**WHO, 'decision': 'confirm', 'method': 'card', 'request_id': 'click'}
    assert http.post(url, json=body).json()['slips'][0]['status'] == 'done' and http.post(url, json=body).status_code == 200


def test_failed_requests_can_be_retried(http, team):
    team.says('lead', ValueError('坏'), ValueError('坏'), '好了。')
    failed = http.post('/chat', json={**WHO, 'message': '你好', 'request_id': 'r'})
    assert failed.status_code == 200 and failed.json()['status'] == 'failed'
    assert http.post('/requests/r/retry', params=WHO).json()['reply'] == '好了。'
    assert http.get('/requests/r/metrics', params=WHO).json()['totals']['outcome'] == 'completed'
    assert http.get('/metrics/summary').json()['requests'] == 1 and http.get('/metrics/summary', params={'limit': 0}).status_code == 422


def test_memory_can_be_read_edited_and_undone(http, svc):
    base = f'/users/{ME}'
    assert http.put(base + '/memory/detail', json={'value': 'brief'}).json()['value'] == 'brief'
    assert http.put(base + '/memory/detail', json={'value': 'huge'}).status_code == 400
    event = http.get(base + '/memory').json()['events'][0]['id']
    assert http.post(f'{base}/events/{event}/undo').json() == {}
    svc.store.learn(ME, HERE, 'r', [{'scope': 'habit', 'key': 'tone', 'value': 'formal', 'quote': 'x'}], '2026-12-25T00:00:00+00:00')
    note = http.get(base + '/memory').json()['short_term']['habits'][0]['id']
    assert http.post(f'/users/customer_b/notes/{note}/keep').status_code == 400
    assert http.post(f'{base}/notes/{note}/keep').json()['tone']['value'] == 'formal'
    assert http.delete(base + '/memory/tone').json() == {'status': 'forgotten'} and http.get(base + '/memory').json()['long_term'] == {}


def test_documents(http, svc, library):
    svc.knowledge = library
    assert http.get('/knowledge/documents', params={'kind': 'policy'}).json()['total'] == 3
    assert http.get('/knowledge/documents/POL-001').json()['title'] == '退货期限'
