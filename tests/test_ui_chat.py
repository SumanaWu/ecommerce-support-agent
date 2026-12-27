"""对话页：小票与按钮、等待时继续聊、重试与放弃、处理过程、中英文。"""
import json

import pytest

from src.backend.db import Payment, get_session_factory
from src.backend.seed import ORDERS, seed
from src.errors import ServiceError
from tests.helpers import ME, button, language, open_app, order, press, say, shown, slips
from tests.team import call, slip
from tests.test_money import change
from ui.home import questions

CASE = 'case_1'


@pytest.fixture
def app(svc, monkeypatch):
    return open_app(service=svc, monkeypatch=monkeypatch)


def unfold(app, svc):
    """展开最新一条回复的处理过程。"""
    app.session_state[f"process_{ME}_{CASE}_{svc.snapshot(ME, CASE)['turns'][-1]['request_id']}"] = True
    app.run()


def raw(app):
    """打开最新一条回复的开发者视图，返回里面的记录。"""
    [t for t in app.toggle if t.label == '开发者视图'][-1].set_value(True).run()
    assert not app.exception, app.exception
    return json.loads(app.json[-1].value)


def captions(app):
    return '\n'.join(c.value for c in app.caption)


def test_refund_slip_is_confirmed_by_button_and_chat_stays_open(app, team):
    team.says('lead', ('备好了。', slip('refund', 1001)))
    say(app, '耳机退了吧')
    assert slips(app) == [('refund', 1001, 'open')] and not app.chat_input[0].disabled
    say(app, '确认')
    assert order(1001)['refundable'], '打字不算点按钮'
    press(app, '提交申请')
    assert slips(app) == [('refund', 1001, 'done')] and order(1001)['refund_status'] == 'requested' and '已帮你记录，等待审核回复' in shown(app)
    assert not any(b.label in {'提交申请', '不办了'} for b in app.button)


def test_a_refund_inside_seven_days_is_done_at_the_click(app, team):
    team.says('lead', ('备好了。', slip('refund', 1006)))
    say(app, '音箱退了')
    assert '确认后直接退款，不用等审核' in shown(app)
    press(app, '确认退款')
    assert order(1006)['refund_status'] == 'completed' and '已直接退款' in shown(app) and '>已退款<' in shown(app)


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


def test_the_picker_can_tick_everything_or_only_instant_refunds(app, team):
    change(Payment, 1003, status='paid')  # 加上这笔还没发货的，三笔可退
    team.says('lead', ('勾一下。', slip('refund')))
    say(app, '有几笔想退')
    ticked = lambda: {int(t.label.split('　')[0]) for t in app.toggle if t.value}
    press(app, '全选')
    assert ticked() == {1001, 1003, 1006}
    press(app, '全不选')
    assert not ticked()
    press(app, '只选能直接退的')
    assert ticked() == {1003, 1006}, '勾上不等于办了'
    assert order(1006)['refund_status'] == 'none'
    press(app, '申请退款')
    assert sorted(slips(app)) == [('refund', 1003, 'done'), ('refund', 1006, 'done')] and order(1003)['order_status'] == 'cancelled'


def test_the_picker_closes_again_and_keeps_what_was_ticked(app, team, business):
    with get_session_factory(business)() as session:
        seed(session, ORDERS)
    team.says('lead', ('勾一下。', slip('refund')))
    say(app, '有几笔想退')
    listed = len(app.toggle)
    press(app, next(b.label for b in app.button if b.label.startswith('显示其余')))
    total = len(app.toggle)
    press(app, '全选')
    press(app, '收起来')
    assert len(app.toggle) == listed and button(app, f'显示其余 {total - listed} 笔（已勾 {total - listed} 笔）')
    assert f'已选 {total} 笔' in captions(app), '收起来的仍然算数'
    press(app, next(b.label for b in app.button if b.label.startswith('显示其余')))
    assert all(t.value for t in app.toggle) and len(app.toggle) == total


def test_past_chats_can_be_renamed(app, svc, team):
    say(app, '耳机')
    next(b for b in app.button if b.key == f'rename_{CASE}').click().run()
    next(t for t in app.text_input if t.label == '会话名称').set_value('我的耳机').run()
    assert not app.exception and svc.sessions(ME)[0]['title'] == '我的耳机'
    assert any(b.label == '我的耳机' for b in app.button) and not any(t.label == '会话名称' for t in app.text_input)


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


def test_home_questions_follow_this_customers_orders(svc, monkeypatch):
    asked = lambda user: {q['ask'] for n in range(40) for q in questions(svc, svc.orders(user), f'case_{n}')}
    mine, other = asked(ME), asked('customer_b')
    assert len(mine) == 12 and any('1003' in q for q in mine) and any('1002' in q for q in mine), '每个方向两句，换会话会换'
    assert any('1008' in q for q in other) and not any('1003' in q for q in other)
    paid = svc.orders(ME)
    paid[1003]['payment_status'] = 'paid'
    paid[1005]['payment_status'] = 'pending'  # 已取消又没付款的订单，不能请客户去付
    assert paid[1005]['order_status'] == 'cancelled' and not any('帮我付' in q['ask'] for n in range(40) for q in questions(svc, paid, f'case_{n}'))
    monkeypatch.setattr(svc, 'catalog', lambda: ['割草机'])
    assert any('割草机' in q for q in asked('newcomer')), '示例来自资料，不写死品类'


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
    assert app.chat_input[0].placeholder == '1002 到哪了' and not any(b.label == '1002 到哪了' for b in app.button)
    say(app, '1002 到哪了')
    assert '在路上。' in shown(app) and [t.value for t in app.text] == ['全部订单', '1002 到哪了']
    assert app.chat_input[0].placeholder == '1002 的物流到哪了', '这轮没猜，换回在路上的那笔'


def test_process_shows_who_did_what_and_hides_raw_data(app, team, svc):
    team.says('lead', call('search_library', queries=['退货期限']), '查不到资料。')
    say(app, '几天能退')
    unfold(app, svc)
    text = shown(app)
    assert not app.exception and 'class="did"' in text and '退货期限' in text and 'class="steps"' in text and not app.json
    record = raw(app)
    assert record['steps'][0]['input'] == {'queries': ['退货期限']} and '没有调用工具' not in captions(app)


def test_developer_view_is_never_blank(app, team, svc):
    """没用工具就答完、或没答成的回复，也要看得到完整记录。"""
    team.says('lead', '在路上。', ServiceError('模型服务繁忙，请稍后重试。', 'MODEL_BUSY'))
    say(app, '1002 到哪了')
    unfold(app, svc)
    record = raw(app)
    assert record['steps'] == [] and record['reply'] == '在路上。' and 'lead' in {s['agent'] for s in record['spans']}
    assert '没有调用工具' in captions(app)
    say(app, '1003 呢')
    unfold(app, svc)
    record = raw(app)
    assert record['status'] == 'failed' and record['reason_code'] == 'MODEL_BUSY' and any(s['error'] for s in record['spans'])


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
    press(app, 'Submit request')
    assert order(1001)['refund_status'] == 'requested'
