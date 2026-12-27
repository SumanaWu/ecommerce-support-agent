"""多 Agent 流程：主控按进展自己决定下一步，程序只管并行、复核、步数上限和故障。"""
import threading

from langchain_core.messages import AIMessage
import pytest

from src import web
from src.agents import lead
from src.agents.team import EXPERTS
from src.errors import ServiceError
from tests.helpers import HERE, ME, order
from tests.team import call, slip


def ask(svc, text='你好', user=ME, **options):
    return svc.chat(user, HERE, text, **options)


def steps(turn):
    return [(s['agent'], s['tool'], s['ok']) for s in turn['steps']]


def test_simple_question_takes_one_call_with_fresh_orders_in_hand(svc, team):
    team.says('lead', '键盘在路上。\n<orders>1002, 1009</orders>\n<next>1002 能退吗</next>')
    turn = ask(svc, '键盘呢')
    assert turn['reply'] == '键盘在路上。' and turn['suggestions'] == ['1002 能退吗']
    assert [c['order_id'] for c in turn['order_cards']] == [1002], '别人的订单号不会变成卡片'
    assert len(team.seen['lead']) == 1 and not turn['steps']
    facts = team.prompts('lead')[0]
    assert '1002｜' in facts and '已发货，运输中' in facts and '1009' not in facts and '键盘呢' in facts


def test_orders_sit_before_the_history_so_the_model_service_can_cache_them(svc, team):
    ask(svc, '第一句')
    ask(svc, '第二句')
    messages = team.seen['lead'][-1]
    assert '他的全部订单' in messages[1].content and '第一句' in messages[2].content
    assert '他的全部订单' not in messages[-1].content and '第二句' in messages[-1].content


def test_lead_can_look_again_after_seeing_results(stocked, team):
    team.says('lead', call('search_library', queries=['退货期限']), call('browse_products', categories=['升降桌']), '七天内可以退[POL-001]，桌子承重10千克[CAT-01]。编的[POL-999]')
    turn = ask(stocked, '桌子能退吗')
    assert steps(turn)[:2] == [('lead', 'search_library', True), ('lead', 'browse_products', True)]
    assert [s['id'] for s in turn['sources']] == ['POL-001', 'CAT-01'] and 'POL-999' not in turn['reply']
    assert '承重10千克' in team.prompts('lead')[2]


def test_a_brand_is_listed_in_full(stocked, team):
    team.says('lead', call('browse_products', brands=['Sample', '没听过']), '都在这里[BR-001]。')
    turn = ask(stocked, '样品牌都有什么')
    told = team.prompts('lead')[1]
    assert '已列全' in told and all(f'SKU-{n:03d}' in told for n in (1, 2)) and '没有卖“没听过”这个牌子' in told
    assert [s['id'] for s in turn['sources']] == ['BR-001'] and turn['sources'][0]['files'][:2] == ['SKU-001', 'SKU-002']


def test_a_short_rulebook_is_always_at_hand(shelved, team):
    team.says('lead', '签收后七日内可以退[POL-001]。', call('ask_colleague', name='aftersales', task='看看怎么退最合适'), '可以退[POL-001]。')
    turn = ask(shelved, '几天能退')
    assert [s['id'] for s in turn['sources']] == ['POL-001'] and len(team.seen['lead']) == 1
    assert 'search_library' not in lead.own_tools(shelved.knowledge)
    ask(shelved, '桌子怎么退', 'next')
    assert '签收后七日内' in team.prompts('aftersales')[0]


def test_things_asked_together_run_together(svc, team, monkeypatch):
    meet = threading.Barrier(2, timeout=5)

    def search(query):
        meet.wait()
        return [{'id': 'WEB-' + query, 'kind': 'web', 'title': query, 'url': 'https://example.com', 'content': '晴'}]
    monkeypatch.setattr(web, 'search_web', search)
    team.says('lead', (call('search_web', query='AAAA'), call('search_web', query='BBBB')), '都是晴天[WEB-AAAA][WEB-BBBB]。')
    assert len(ask(svc)['sources']) == 2


def test_experts_work_on_their_own_and_report_back(stocked, team):
    team.says('lead', (call('ask_colleague', name='aftersales', task='桌子晃，怎么办'), call('ask_colleague', name='shopper', task='比较两款桌子')), '先拧紧螺丝。')
    team.says('aftersales', call('search_library', queries=['售后']), '建议先自查。').says('shopper', '两款一样。')
    turn = ask(stocked, '桌子晃')
    assert {('lead', 'aftersales', True), ('aftersales', 'search_library', True), ('lead', 'shopper', True)} <= set(steps(turn))
    final = team.prompts('lead')[1]
    assert '建议先自查。' in final and '两款一样。' in final
    assert '1001｜' in team.prompts('shopper')[0]


def test_every_expert_is_offered_to_the_lead_without_extra_wiring():
    assert all(a.name in lead.ASK.__doc__ and a.use in lead.ASK.__doc__ for a in EXPERTS.values())


def test_numbers_missing_from_the_facts_are_corrected_once(svc, team):
    team.says('lead', '可以退 88.88，三十天内都行。', '可以退 79.99，三十天内都行。')
    assert ask(svc)['reply'] == '可以退 79.99，三十天内都行。'
    assert '88.88' in team.prompts('lead')[1] and len(team.seen['lead']) == 2


def test_experts_and_web_can_be_switched_off(svc, monkeypatch):
    monkeypatch.setenv('SUPPORT_DISABLE', 'experts,web')
    assert not {'ask_colleague', 'search_web'} & set(lead.own_tools(svc.knowledge))


def test_a_slip_written_with_its_message_needs_no_second_thought(svc, team):
    team.says('lead', slip('refund', 1001, reason='杂音', message='单子备好了，点一下就行。'))
    turn = ask(svc, '耳机我要退')
    assert turn['reply'].startswith('单子备好了') and len(team.seen['lead']) == 1
    assert [(s['kind'], s['order_id'], s['status']) for s in turn['slips']] == [('refund', 1001, 'open')] and order(1001)['refundable']


def test_reply_language_follows_the_interface_until_the_customer_chooses(svc, team):
    line = lambda: team.prompts('lead')[-1].rsplit('（', 1)[-1]
    svc.chat(ME, HERE, 'Hey')
    assert line().startswith('用中文回答')
    svc.chat(ME, HERE, '你好', language='英语')
    assert line().startswith('用英语回答')
    svc.store.set(ME, 'language', '中文')
    svc.chat(ME, HERE, 'Hey', language='英语')
    assert line().startswith('用中文回答')


def test_past_slips_are_remembered_as_tool_calls_not_as_talk(svc, team):
    team.says('lead', slip('refund', 1001, message='退款单备好了，点一下按钮。'))
    ask(svc, '退掉 1001')
    ask(svc, '好的', request_id='next')
    past = next(m for m in team.seen['lead'][1] if m.type == 'ai')
    result = next(m for m in team.seen['lead'][1] if m.type == 'tool')
    assert past.tool_calls[0]['name'] == 'draft_slip' and '备好了' in past.tool_calls[0]['args']['message'] and not past.content
    assert result.tool_call_id == past.tool_calls[0]['id'] and '客户还没点按钮' in result.content


def test_what_he_bought_is_explained_without_searching(shelved, team):
    team.says('lead', '承重10千克[SKU-001]。')
    assert [s['id'] for s in ask(shelved, '1004 能放多重')['sources']] == ['SKU-001']


def test_a_refused_slip_goes_back_to_the_lead_with_the_reason(svc, team):
    team.says('lead', ('单子备好了。', slip('refund', 1002)), '键盘还在路上，现在不能退。')
    turn = ask(svc, '键盘我要退')
    assert not turn['slips'] and turn['reply'] == '键盘还在路上，现在不能退。'
    assert '仅已付款' in team.prompts('lead')[1]


@pytest.mark.parametrize('attempt', [slip('refund', 1009), slip('payment', 1008), slip('payment'), call('draft_slip', kind='transfer'), call('delete_order', id=1), call('ask_colleague', name='boss', task='随便做点什么')])
def test_models_mistakes_become_explanations_not_actions(svc, team, attempt):
    team.says('lead', attempt, '这个办不了。')
    turn = ask(svc)
    assert turn['status'] == 'completed' and not turn['slips'] and not turn['steps'][0]['ok']


def test_open_slips_are_known_and_can_be_withdrawn(svc, team):
    mark = {}
    team.says('lead', ('备好了。', slip('refund', 1001)), lambda messages: ('撤掉了。', call('withdraw_slip', slip_ids=[mark['id'][:6]])), '还有别的吗？')
    mark['id'] = ask(svc, '退耳机')['slips'][0]['slip_id']
    assert ask(svc, '算了不退了')['reply'] == '撤掉了。'
    assert mark['id'][:6] in team.prompts('lead')[1]
    assert svc.snapshot(ME, HERE)['turns'][0]['slips'][0]['status'] == 'cancelled'
    ask(svc, '好')
    assert '没有办理，已取消' in team.prompts('lead')[2]


def test_endless_tool_use_is_stopped_with_an_answer(svc, team):
    team.says('lead', *[call('app_help')] * lead.ROUNDS, '先说我知道的。')
    assert ask(svc)['reply'] == '先说我知道的。' and len(team.seen['lead']) == lead.ROUNDS + 1


def test_customer_words_with_order_numbers_never_leave_for_the_web(svc, team, monkeypatch):
    monkeypatch.setattr(web, 'search_web', lambda query: pytest.fail('不该发出去'))
    team.says('lead', (call('search_web', query='订单1002到哪了'), call('search_web', query='me@example.com')), '查不到。')
    assert [s['ok'] for s in ask(svc)['steps'][:2]] == [False, False]


def test_library_and_web_outages_are_told_to_the_lead(stocked, team, monkeypatch):
    monkeypatch.setattr(stocked.knowledge, 'backend', lambda: (_ for _ in ()).throw(ConnectionError('refused 127.0.0.1:6333')))
    monkeypatch.setattr(web, 'search_web', lambda query: (_ for _ in ()).throw(ServiceError('这次没能联网查到。', 'WEB_UNAVAILABLE')))
    team.says('lead', (call('search_library', queries=['退货']), call('search_web', query='天气')), '资料库连不上，订单我能看到。')
    turn = ask(stocked, '几天能退')
    assert turn['status'] == 'completed' and '资料库暂时连不上' in team.prompts('lead')[0]
    assert '没能联网' in team.prompts('lead')[1] and '6333' not in team.prompts('lead')[1]


def test_unfinished_tags_and_numbers_stay_hidden_while_writing(svc, team):
    team.says('lead', '桌子能放。\n<orders>1004</orders>')
    events = []
    ask(svc, listener=events.append)
    texts = [e['text'] for e in events if e['stage'] == 'write']
    assert texts and all('<' not in t and '1004' not in t for t in texts)
    assert [e['stage'] for e in events][:2] == ['read', 'think']
    assert lead.visible('可以退[POL-0', {'POL-001'}) == '可以退'


def test_reply_tags_are_split_even_when_malformed():
    assert lead.split('好。\n<orders>1001，1002') == ('好。', [1001, 1002], [])
    assert lead.split('好。</next>\n<next>- 甲\n- 乙\n- 丙</next>') == ('好。', [], ['甲'])


def test_a_slip_needs_the_words_in_which_the_customer_decided(svc, team):
    team.says('lead', slip('refund', 1001, decision='帮我退了'), '可以申请，要退的话跟我说一声。')
    turn = svc.chat(ME, HERE, '1001 能退款吗？')
    assert turn['slips'] == [] and turn['reply'] == '可以申请，要退的话跟我说一声。'
    assert '找不到客户说要办的这句原话' in team.prompts('lead')[-1]
    team.says('lead', ('备好了。', slip('refund', 1001, decision='那就退了吧')))
    assert svc.chat(ME, HERE, '那就，退了吧')['slips'][0]['order_id'] == 1001


def test_a_tool_call_written_as_text_is_still_carried_out(svc, team):
    written = lambda said: f'好的，单子在下面。\n\n<draft_slip>\n{{"decision": "{said}", "kind": "refund", "order_ids": [1001], "message": "点一下按钮才算提交。"}}\n</draft_slip>'
    team.says('lead', written('把耳机退了'))
    turn = ask(svc, '把耳机退了')
    assert [s['order_id'] for s in turn['slips']] == [1001] and turn['reply'] == '点一下按钮才算提交。' and len(team.seen['lead']) == 1
    team.says('lead', written('客户没说过的话'), '先说说情况。')
    turn = svc.chat(ME, 'another', '耳机能退吗')
    assert not turn['slips'] and turn['reply'] == '先说说情况。', '还原出来的调用照样要核对原话'
    assert lead.visible(written('把耳机退了')[:60], {}) == '好的，单子在下面。'


@pytest.mark.parametrize('body', [
    '\n<parameter name="decision">把耳机退了</parameter>\n<parameter name="kind">refund</parameter>\n<parameter name="order_ids">[1001]</parameter>\n<parameter name="message">点一下按钮。</parameter>\n</draft_slip>',
    '{"decision": "把耳机退了", "kind": "refund", "order_ids": [1001], "message": "点一下按钮。"}'])
def test_other_ways_of_writing_a_call_are_understood_too(svc, team, body):
    team.says('lead', '好的。\n<draft_slip>' + body)
    turn = ask(svc, '把耳机退了')
    assert [s['order_id'] for s in turn['slips']] == [1001] and turn['reply'] == '点一下按钮。'


def test_an_unreadable_written_call_goes_back_to_the_lead(svc, team):
    team.says('lead', '单子备好了。<draft_slip>\n<parameter name="kind">refund', '您是想退耳机吗？')
    turn = ask(svc, '耳机')
    assert not turn['slips'] and turn['reply'] == '您是想退耳机吗？' and turn['steps'][0]['ok'] is False


def test_a_second_pair_of_eyes_checks_that_he_wants_it_done(svc, team):
    team.says('lead', slip('refund', 1001, message='单子备好了。'), '现在还能退，要办就说一声。').says('clerk', '{"wants":false}')
    turn = ask(svc, '耳机还能退吗')
    assert not turn['slips'] and turn['reply'] == '现在还能退，要办就说一声。'
    team.says('lead', slip('refund', 1001, message='单子备好了。'))
    assert [s['order_id'] for s in ask(svc, '那就退吧')['slips']] == [1001]
    assert '现在还能退' in team.prompts('clerk')[-1], '要看得到上一句客服说了什么，才知道他在答应什么'
    team.says('lead', slip('refund', 1006, message='单子备好了。')).says('clerk', ServiceError('忙', 'BUSY'))
    assert ask(svc, '音箱也退')['slips'], '核对不了时不挡住客户，反正还要点按钮'


def test_the_checker_comes_only_when_a_slip_is_being_prepared(svc, team):
    team.says('lead', call('app_help'), '点按钮。')
    ask(svc, '怎么用')
    ask(svc, '你好')
    assert team.seen['clerk'] == [], '聊天、查询不请核对员'
    team.says('lead', slip('refund', 1006, message='单子备好了。'))
    assert ask(svc, '音箱退了')['slips'] and len(team.seen['clerk']) == 1
    team.says('lead', '好的。<draft_slip>{"decision": "耳机也退", "kind": "refund", "order_ids": [1001]}</draft_slip>', '备好了。')
    assert ask(svc, '耳机也退')['slips'] and len(team.seen['clerk']) == 2, '写在正文里的调用同样要过核对员'


def test_broken_or_too_many_tool_calls_still_get_answered(svc, team):
    broken = AIMessage(content='', invalid_tool_calls=[{'name': 'search_library', 'args': '{"queries": [', 'id': 'bad', 'error': '', 'type': 'invalid_tool_call'}])
    team.says('lead', lambda messages: broken, '换个说法再问一次？')
    turn = ask(svc, '运费')
    assert turn['reply'] == '换个说法再问一次？' and turn['steps'][0]['ok'] is False
    team.says('lead', [call('app_help') for _ in range(10)], '说完了。')
    assert ask(svc, '怎么用')['reply'] == '说完了。'
    answered = {m.tool_call_id for m in team.seen['lead'][-1] if m.type == 'tool'}
    asked = {c['id'] for m in team.seen['lead'][-1] if m.type == 'ai' for c in m.tool_calls}
    assert len(asked) == 10 and answered == asked, '每个调用都有回执'


def test_an_empty_answer_is_a_failure_that_can_be_retried(svc, team):
    team.says('lead', '', '好了。')
    turn = svc.chat(ME, HERE, '在吗', 'r')
    assert turn['status'] == 'failed' and turn['retryable'] and turn['reason_code'] == 'EMPTY_REPLY'
    assert svc.retry(ME, HERE, 'r')['reply'] == '好了。'


def test_facts_say_who_is_inside_the_return_period(svc, team):
    ask(svc)
    lines = {line[:4]: line for line in team.prompts('lead')[0].splitlines() if '｜' in line}
    assert '还在7日无理由退货期' in lines['1006'] and '已经超过7日' in lines['1001'] and '还没签收' in lines['1002']
    assert '退货期内的只有：1006）' in team.prompts('lead')[0], '哪些还在期内由程序列好'
    assert '能直接退款的只有：1006，' in team.prompts('lead')[0] and '办理后直接退款' in lines['1006'] and '等审核回复' in lines['1001'], '怎么退由程序写明'
    assert '屏幕上没有等客户点按钮的单子' in team.prompts('lead')[0]


def test_facts_carry_counts_the_order_of_topics_and_the_person(svc, team, monkeypatch):
    team.says('lead', '在路上。\n<orders>1002</orders>')
    svc.chat(ME, HERE, '1002 到哪了')
    svc.chat(ME, HERE, '1001 呢')
    svc.chat(ME, HERE, '我问的第一笔多少钱')
    sent = team.prompts('lead')[-1]
    assert '共 7 笔' in sent and '先谈的在前）：1002、1001' in sent
    assert '他是什么样的人' in sent and '杭州' in sent and svc.customers.profile(ME)['name'] not in sent
    monkeypatch.setenv('SUPPORT_DISABLE', 'profile')
    svc.chat(ME, HERE, '好')
    assert '他是什么样的人' not in team.prompts('lead')[-1]


def test_all_orders_can_be_shown_without_listing_numbers(svc, team):
    team.says('lead', '一共 7 笔。\n<orders>all</orders>')
    turn = svc.chat(ME, HERE, '列出我的订单')
    assert len(turn['order_cards']) == 7 and turn['reply'] == '一共 7 笔。'


def test_the_next_line_guess_comes_with_the_slip(svc, team):
    """出单子时话写在工具里，猜的下一句也跟着工具走。"""
    team.says('lead', ('备好了。', slip('refund', 1001, guess='什么时候有回复')))
    turn = svc.chat('customer_a', 'case_1', '耳机退了吧', request_id='r1')
    assert turn['reply'] == '备好了。' and turn['suggestions'] == ['什么时候有回复']

