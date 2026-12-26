"""对话页：小票与按钮、等待时继续聊、重试与放弃、处理过程、中英文。"""
import pytest

from src.errors import ServiceError
from tests.helpers import ME, button, language, open_app, order, press, say, shown, slips
from tests.team import call, slip

CASE = 'case_1'


@pytest.fixture
def app(svc, monkeypatch):
    return open_app(service=svc, monkeypatch=monkeypatch)


def test_refund_slip_is_confirmed_by_button_and_chat_stays_open(app, team):
    team.says('lead', ('备好了。', slip('refund', 1001)))
    say(app, '耳机退了吧')
    assert slips(app) == [('refund', 1001, 'open')] and not app.chat_input[0].disabled
    say(app, '确认')
    assert order(1001)['refundable'], '打字不算点按钮'
    press(app, '确认退款')
    assert slips(app) == [('refund', 1001, 'done')] and order(1001)['refund_status'] == 'requested'
    assert not any(b.label in {'确认退款', '不办了'} for b in app.button)


def test_payment_method_is_chosen_on_the_slip(app, team):
    team.says('lead', ('备好了。', slip('payment', 1003)))
    say(app, '付 1003')
    assert button(app, '确认付款').disabled
    next(p for p in app.get('button_group') if p.label == '付款方式').set_value('paypal').run()
    press(app, '确认付款')
    assert order(1003)['method'] == 'paypal' and slips(app)[0][2] == 'done'


def test_choosing_which_orders_to_refund(app, team):
    team.says('lead', ('勾一下。', slip('refund')))
    say(app, '有几笔想退')
    assert [t.label.split('　')[0] for t in app.toggle] == ['1006', '1001'] and button(app, '申请退款').disabled
    app.toggle[0].set_value(True).run()
    press(app, '申请退款')
    assert slips(app) == [('refund', 1006, 'done')] and order(1001)['refundable']


def test_ticket_and_withdrawn_slips(app, team):
    team.says('lead', ('备好了。', slip('ticket', reason='键盘没到')))
    say(app, '找人工')
    assert '键盘没到' in shown(app)
    press(app, '不办了')
    assert slips(app) == [('ticket', None, 'cancelled')]


def test_work_after_the_button_shows_up_as_a_reply(app, team):
    team.says('lead', ('先付款。', slip('payment', 1003, then='看能不能退')), '付好了，可以退。')
    say(app, '付完看能不能退')
    next(p for p in app.get('button_group') if p.label == '付款方式').set_value('card').run()
    press(app, '确认付款')
    assert '付好了，可以退。' in shown(app) and len(app.chat_message) == 3 and len(app.text) == 1


def test_welcome_questions_follow_this_customers_orders(app, team, svc, monkeypatch):
    questions = [b.label for b in app.button if (b.key or '').startswith('start_')]
    assert any('1003' in q for q in questions)
    team.says('lead', '在路上。\n<orders>1002</orders>')
    press(app, next(q for q in questions if '1002' in q))
    assert 'data-order="1002"' in shown(app) and not [b for b in app.button if (b.key or '').startswith('start_')]
    app.sidebar.selectbox[0].set_value('customer_b').run()
    assert any('1008' in b.label for b in app.button) and not any('1003' in b.label for b in app.button)
    monkeypatch.setattr(svc, 'catalog', lambda: ['割草机'])
    app.run()
    assert any('割草机' in b.label for b in app.button), '示例来自资料，不写死品类'


def test_failed_message_can_be_retried_or_abandoned(app, team):
    busy = ServiceError('模型服务繁忙，请稍后重试。', 'MODEL_BUSY')
    team.says('lead', busy, busy, '在路上。\n<orders>1002</orders>')
    say(app, '1002呢')
    assert str(busy) in shown(app) and 'class="manifest"' in shown(app) and not app.chat_input[0].disabled
    press(app, '放弃')
    assert '已放弃。' in shown(app) and not any(b.label in {'重试', '放弃'} for b in app.button)
    press(say(app, '1002呢'), '重试')
    assert '在路上。' in shown(app)


def test_many_orders_become_one_list_and_suggestions_can_be_sent(app, team):
    team.says('lead', '都在这。\n<orders>1001,1002,1003,1004</orders>\n<next>1002 到哪了</next>', '在路上。')
    say(app, '全部订单')
    assert shown(app).count('class="manifest"') == 1 and 'waybill' not in shown(app)
    press(app, '1002 到哪了')
    assert '在路上。' in shown(app) and [t.value for t in app.text] == ['全部订单', '1002 到哪了']


def test_process_shows_who_did_what_and_hides_raw_data(app, team, svc):
    team.says('lead', call('search_library', queries=['退货期限']), '查不到资料。')
    say(app, '几天能退')
    app.session_state[f"process_{ME}_{CASE}_{svc.snapshot(ME, CASE)['turns'][-1]['request_id']}"] = True
    app.run()
    text = shown(app)
    assert not app.exception and 'class="did"' in text and '退货期限' in text and 'class="steps"' in text and not app.json
    next(t for t in app.toggle if t.label == '开发者视图').set_value(True).run()
    assert app.json


def test_thinking_chain_stays_above_the_reply(app, team):
    team.says('lead', [call('search_library', queries=['退货期限']), call('search_library', queries=['运费'])], '七天内。')
    text = shown(say(app, '几天能退，运费谁出'))
    chain = text[text.index('class="route"'):text.index('七天内。')]
    assert [chain.index(s) for s in ('看你的订单', '判断怎么做', '×2', '根据结果再想想')] == sorted(chain.index(s) for s in ('看你的订单', '判断怎么做', '×2', '根据结果再想想'))
    assert 'run' not in chain and 'route live' not in text


def test_memory_result_is_shown_with_the_reply(app, team):
    team.notes({'scope': 'always', 'key': 'detail', 'value': 'brief', 'quote': '以后简短'})
    say(app, '以后简短')
    assert '已记住：回答详略，简洁' in shown(app)


def test_model_text_cannot_inject_html(app, team):
    team.says('lead', '<script>alert(1)</script><b>粗</b> 3<5')
    say(app, '<img src=x>')
    assert '<script>' not in shown(app) and '<b>粗' not in shown(app)


def test_sessions_and_customers_stay_apart(app, team, svc, monkeypatch):
    say(app, 'A的第一句')
    app.sidebar.selectbox[0].set_value('customer_b').run()
    assert not app.chat_message and not any(b.label == 'A的第一句' for b in app.sidebar.button)
    app.sidebar.selectbox[0].set_value(ME).run()
    press(app, '新建会话')
    assert not app.chat_message and svc.store.current_session(ME) != CASE
    press(app, 'A的第一句')
    assert svc.store.current_session(ME) == CASE
    assert [t.value for t in open_app(service=svc, monkeypatch=monkeypatch).text] == ['A的第一句']


def test_older_turns_load_on_request(svc, team, monkeypatch):
    for index in range(12):
        svc.chat(ME, CASE, f'第{index}句')
    app = open_app(service=svc, monkeypatch=monkeypatch)
    assert len(app.chat_message) == 20
    assert len(press(app, '显示更早的 2 轮').chat_message) == 24


def test_english_interface_keeps_customer_and_slip(app, team):
    team.says('lead', ('Ready.', slip('refund', 1001)))
    say(app, 'refund my headphones')
    language(app, 'English')
    assert 'Orders &amp; After-sales Assistant' in shown(app) and slips(app) == [('refund', 1001, 'open')]
    press(app, 'Confirm refund')
    assert order(1001)['refund_status'] == 'requested'
