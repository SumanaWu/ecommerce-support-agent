"""会话服务：重复提交、失败重试、重启恢复、办完接着做、上下文和客户隔离。"""
import json
import threading
import time

import pytest

from src.errors import ServiceError
from src.service import ConflictError, SupportService
from tests.helpers import HERE, ME, order
from tests.team import call, slip

BUSY = ServiceError('模型服务繁忙，请稍后重试。', 'MODEL_BUSY')


def test_same_request_is_answered_once(svc, team):
    team.says('lead', '第一次', '第二次')
    assert svc.chat(ME, HERE, '你好', 'r')['reply'] == svc.chat(ME, HERE, '你好', 'r')['reply'] == '第一次'
    with pytest.raises(ConflictError):
        svc.chat(ME, HERE, '换一句', 'r')
    assert svc.chat('customer_b', HERE, '你好', 'r')['reply'] == '第二次'


@pytest.mark.parametrize('user,session,text', [('a b', HERE, '你好'), (ME, '../x', '你好'), (ME, HERE, '  '), (ME, HERE, '字' * 2001)])
def test_bad_input_is_refused(svc, user, session, text):
    with pytest.raises(ValueError):
        svc.chat(user, session, text)


def test_failure_keeps_orders_visible_and_can_be_retried(svc, team):
    team.says('lead', BUSY, '好了。')
    failed = svc.chat(ME, HERE, '1002到哪了', 'r')
    assert failed['status'] == 'failed' and failed['reply'] == str(BUSY) and failed['retryable'] and len(failed['order_cards']) == 7
    done = svc.retry(ME, HERE, 'r')
    assert done['status'] == 'completed' and done['reply'] == '好了。'
    with pytest.raises(ConflictError):
        svc.abandon(ME, HERE, 'r')


def test_failure_does_not_block_the_conversation(svc, team):
    team.says('lead', ('备好了。', slip('refund', 1001), call('app_help')), BUSY, '下一句照常。')
    first = svc.chat(ME, HERE, '退耳机', 'r')
    assert first['status'] == 'failed' and [s['status'] for s in first['slips']] == ['open']
    assert svc.chat(ME, HERE, '你好')['reply'] == '下一句照常。'
    gone = svc.abandon(ME, HERE, 'r')
    assert gone['abandoned'] and gone['slips'][0]['status'] == 'cancelled' and order(1001)['refundable']


def test_retry_continues_where_it_stopped(svc, team):
    """已经做过的步骤不重做，单子也不会多出一张。"""
    team.says('lead', (slip('refund', 1001), call('app_help')), BUSY, '备好了。')
    svc.chat(ME, HERE, '退耳机', 'r')
    done = svc.retry(ME, HERE, 'r')
    assert done['reply'] == '备好了。' and len(done['slips']) == 1 and [s['tool'] for s in done['steps'] if s['agent'] == 'lead'] == ['draft_slip', 'app_help']


def test_internal_details_never_reach_the_customer(svc, team):
    team.says('lead', RuntimeError('SELECT * FROM orders key=sk-123'))
    reply = svc.chat(ME, HERE, '你好')['reply']
    assert 'SELECT' not in reply and 'sk-' not in reply


def test_restart_keeps_conversation_slips_and_progress(svc, team):
    team.says('lead', ('备好了。', slip('payment', 1003)), BUSY, '还在。')
    waiting = svc.chat(ME, HERE, '付 1003')['slips'][0]
    svc.chat(ME, HERE, '在吗', 'broken')
    again = SupportService(svc.store.path)
    try:
        assert again.decide(ME, HERE, waiting['slip_id'], 'confirm', method='card')['slips'][0]['status'] == 'done'
        assert again.retry(ME, HERE, 'broken')['reply'] == '还在。'
        assert order(1003)['payment_status'] == 'paid' and len(again.snapshot(ME, HERE)['turns']) == 2
    finally:
        again.close()


def test_double_click_and_reused_click_number(svc, team):
    team.says('lead', ('备好了。', slip('refund', 1001)))
    entry = svc.chat(ME, HERE, '退耳机')['slips'][0]
    first = svc.decide(ME, HERE, entry['slip_id'], 'confirm', 'click')
    assert svc.decide(ME, HERE, entry['slip_id'], 'confirm', 'click') == first and first['slips'][0]['status'] == 'done'
    with pytest.raises(ConflictError):
        svc.decide(ME, HERE, entry['slip_id'], 'cancel', 'click')
    with pytest.raises(ValueError):
        svc.decide('customer_b', HERE, entry['slip_id'], 'confirm')


def test_work_left_for_afterwards_continues_once_the_slip_is_done(svc, team):
    team.says('lead', ('先付款。', slip('payment', 1003, then='看看能不能退')), '付好了，现在可以退。\n<orders>1003</orders>')
    entry = svc.chat(ME, HERE, '付 1003，付完看能不能退')['slips'][0]
    result = svc.decide(ME, HERE, entry['slip_id'], 'confirm', 'click', method='card')
    assert result['reply'] == '付好了，现在可以退。'
    assert '看看能不能退' in team.prompts('lead')[1] and '现在可以申请退款' in team.prompts('lead')[1]
    svc.decide(ME, HERE, entry['slip_id'], 'confirm', 'click', method='card')
    assert [t['kind'] for t in svc.snapshot(ME, HERE)['turns']] == ['chat', 'follow'] and len(team.seen['lead']) == 2


def test_work_left_on_the_first_slip_continues_after_the_last_click(svc, team):
    team.says('lead', (slip('refund', 1001, then='说一下还剩几笔能退', message='两张单子。'), slip('refund', 1006)), '还剩这些。')
    first, second = svc.chat(ME, HERE, '1001 和 1006 都退，退完说还剩几笔')['slips']
    then, other = (first, second) if first['then'] else (second, first)
    assert not svc.decide(ME, HERE, then['slip_id'], 'confirm', 'a')['reply']
    assert svc.decide(ME, HERE, other['slip_id'], 'confirm', 'b')['reply'] == '还剩这些。'


def test_nothing_continues_after_a_cancelled_slip(svc, team):
    team.says('lead', ('先付款。', slip('payment', 1003, then='再退款')))
    entry = svc.chat(ME, HERE, '付完再退')['slips'][0]
    svc.decide(ME, HERE, entry['slip_id'], 'cancel')
    assert len(svc.snapshot(ME, HERE)['turns']) == 1 and len(team.seen['lead']) == 1


def test_chat_goes_on_while_a_slip_is_waiting(svc, team):
    team.says('lead', ('备好了。', slip('refund', 1001)), '桌子已签收。')
    svc.chat(ME, HERE, '退耳机')
    assert svc.chat(ME, HERE, '桌子呢')['reply'] == '桌子已签收。'
    assert svc.snapshot(ME, HERE)['turns'][0]['slips'][0]['status'] == 'open'


def test_context_remembers_and_can_be_cleared(svc, team):
    team.says('lead', '键盘在路上。\n<orders>1002</orders>', '好。', '好。')
    svc.chat(ME, HERE, '键盘呢')
    svc.chat(ME, HERE, '它能退吗')
    assert '键盘在路上。' in team.prompts('lead')[1] and svc.context(ME, HERE)['orders'] == [1002]
    svc.store.clear_context(ME, HERE)
    svc.chat(ME, HERE, '你好')
    assert '键盘在路上。' not in team.prompts('lead')[2] and len(svc.snapshot(ME, HERE)['turns']) == 3
    svc.chat(ME, 'other', '你好')
    assert '键盘呢' not in team.prompts('lead')[3]


def test_long_conversations_keep_early_requests_in_short_form(svc, team):
    for n in range(12):
        svc.chat(ME, HERE, f'第{n}件事')
    last = team.prompts('lead')[-1]
    assert '他更早说过：第0件事' in last and svc.context(ME, HERE)['turns'] == 12 and svc.context(ME, HERE)['recent'] == 10


def test_sessions_are_listed_per_customer(svc, team):
    svc.chat(ME, HERE, '第一段')
    svc.chat(ME, 'two', '第二段')
    assert [s['title'] for s in svc.sessions(ME)] == ['第二段', '第一段'] and svc.sessions('customer_b') == []
    with pytest.raises(ConflictError):
        svc.get_request('customer_b', HERE, svc.snapshot(ME, HERE)['turns'][0]['request_id'])


def test_session_titles_are_refreshed_on_some_turns_only(svc, team):
    team.says('title', '键盘物流', BUSY, '“键盘物流与退款”')
    named = []
    for index in range(12):
        before = len(team.seen['title'])
        svc.chat(ME, HERE, f'第{index}句')
        while svc.naming:
            time.sleep(.005)
        named += [index + 1] if len(team.seen['title']) > before else []
        title = svc.sessions(ME)[0]['title']
        assert title == {0: '键盘物流', 1: '键盘物流', 2: '键盘物流'}.get(index, title), '没起成就留着原来的'
    assert named == [1, 2, 4, 8, 12], '前两轮和每第四轮'
    asked = json.loads(team.seen['title'][-1][-1].content)
    assert [t['user'] for t in asked['conversation']] == [f'第{i}句' for i in range(2, 12)] and asked['current']


def test_a_name_the_customer_gave_is_kept(svc, team):
    def settle():
        while svc.naming:
            time.sleep(.005)
    team.says('title', '自动标题')
    svc.chat(ME, HERE, '第一句')
    settle()
    svc.rename(ME, HERE, '  我的   键盘 ')
    asked = len(team.seen['title'])
    svc.chat(ME, HERE, '第二句')
    settle()
    assert svc.sessions(ME)[0]['title'] == '我的 键盘' and len(team.seen['title']) == asked, '起过名就不再请模型'
    svc.rename(ME, HERE, '')
    assert svc.sessions(ME)[0]['title'] == '自动标题' and svc.sessions('customer_b') == []


def test_customers_do_not_wait_for_each_other(svc, team):
    started, release = threading.Event(), threading.Event()

    def slow(messages):
        started.set()
        assert release.wait(10)
        return '慢'
    team.says('lead', slow, '快')
    worker = threading.Thread(target=lambda: svc.chat(ME, HERE, '慢'))
    worker.start()
    try:
        assert started.wait(10)
        begin = time.monotonic()
        assert svc.chat('customer_b', HERE, '快')['reply'] == '快'
        assert time.monotonic() - begin < 5 and worker.is_alive()
    finally:
        release.set()
        worker.join(10)


def test_catalog_and_orders_come_from_the_data(stocked):
    assert set(stocked.catalog()) == {'升降桌', '键盘'}
    assert stocked.orders(ME)[1004]['product'] == {'id': 'P1', 'name': '升降桌', 'category': '升降桌', 'doc': 'SKU-001'} and stocked.orders(ME)[1001]['product'] == {}
