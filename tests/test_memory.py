"""记忆：只管这次的要求、还没满三次的习惯、已经生效的长期偏好，三者各走各的路。"""
import json

import pytest

from src.agents.memory_agent import extract
from src.errors import ServiceError
from src.preferences import ASKS, CHOICES, CUSTOM_CHARS, clean, instruction, merge, readable, same
from src.storage import SupportStore, now
from tests.helpers import HERE, ME, day
from tests.team import call, slip


@pytest.fixture
def store(tmp_path):
    return SupportStore(tmp_path / 'memory.sqlite')


def note(scope, key, value=None, quote='原话'):
    return {'scope': scope, 'key': key, 'value': value, 'quote': quote}


def learn(store, item, request, at=None, session=HERE, user=ME):
    return store.learn(user, session, request, [item], at or day(0))


def values(store, user=ME):
    return {k: v['value'] for k, v in store.settings(user).items()}


def test_explicit_wishes_last_and_one_time_wishes_stay_in_the_session(store):
    assert learn(store, note('always', 'detail', 'brief'), '1')[0]['state'] == 'kept'
    assert learn(store, note('once', 'detail', 'full'), '2')[0]['state'] == 'session'
    assert values(store) == {'detail': 'brief'} and store.session_wishes(ME, HERE)['detail']['value'] == 'full'
    assert not store.session_wishes(ME, 'another') and not values(store, 'customer_b')


def test_a_habit_becomes_long_term_on_the_third_time(store):
    states = [learn(store, note('habit', 'shopping_brand', [brand]), str(n), day(n - 5))[0] for n, brand in enumerate(['Anker', 'anker', 'ANKER'])]
    assert [(s['state'], s['count']) for s in states] == [('watching', 1), ('watching', 2), ('learned', 3)]
    assert store.settings(ME)['shopping_brand']['source'] == 'learned' and store.habits(ME) == []


def test_the_same_request_never_counts_twice_and_old_habits_fade(store):
    item = note('habit', 'tone', 'formal')
    learn(store, item, '1', day(-70))
    for _ in range(3):
        learn(store, item, '2')
    assert [(h['count'], h['need']) for h in store.habits(ME)] == [(1, 3)]


def test_habits_never_overrule_what_the_customer_said(store):
    learn(store, note('always', 'detail', 'brief'), 'said', day(-9))
    for n in range(4):
        last = learn(store, note('habit', 'detail', 'full'), str(n), day(n - 6))[0]
    assert last['state'] == 'watching' and last['current'] == 'brief' and values(store)['detail'] == 'brief'
    assert store.habits(ME)[0]['current'] == 'brief', '留给客户自己决定'


def test_later_edits_win_over_slower_learning(store):
    store.set(ME, 'detail', 'full')
    assert learn(store, note('always', 'detail', 'brief'), 'late', day(-1)) == [] and values(store)['detail'] == 'full'


def test_forgetting_clears_the_setting_and_its_observations(store):
    learn(store, note('habit', 'tone', 'casual'), '1')
    learn(store, note('always', 'tone', 'formal'), '2')
    assert learn(store, note('forget', 'tone'), '3')[0]['state'] == 'forgotten'
    assert not values(store) and not store.habits(ME)


def test_habits_can_be_edited_dropped_or_kept_early(store):
    for n in range(2):
        learn(store, note('habit', 'shopping_budget', clean('shopping_budget', {'max': 500})), str(n))
    learn(store, note('habit', 'tone', 'casual'), 'x')
    budget, tone = store.habits(ME)
    store.edit_note(ME, budget['id'], {'max': 800})
    assert store.habits(ME)[0]['value']['max'] == 800 and store.habits(ME)[0]['count'] == 2
    store.keep_note(ME, budget['id'])
    store.drop_note(ME, tone['id'])
    assert values(store)['shopping_budget']['max'] == 800 and store.habits(ME) == []
    with pytest.raises(ValueError):
        store.keep_note(ME, tone['id'])
    learn(store, note('habit', 'tone', 'casual'), 'y')
    with pytest.raises(ValueError):
        store.drop_note('customer_b', store.habits(ME)[0]['id'])


def test_every_change_can_be_undone(store):
    store.set(ME, 'detail', 'brief')
    store.set(ME, 'detail', 'full')
    store.set(ME, 'detail', 'full')
    store.forget(ME, 'detail')
    events = store.events(ME)
    assert [(e['before'] and e['before']['value'], e['after'] and e['after']['value']) for e in events] == [('full', None), ('brief', 'full'), (None, 'brief')]
    store.undo(ME, events[0]['id'])
    assert values(store)['detail'] == 'full'
    store.undo(ME, events[2]['id'])
    assert not values(store)
    with pytest.raises(ValueError):
        store.undo('customer_b', events[0]['id'])


def test_values_are_checked_and_normalised():
    assert clean('format', ['table', 'conclusion']) == ['conclusion', 'table'] and same(['A', 'b'], ['B', 'a'])
    assert clean('shopping_budget', {'min': '100', 'max': 300})['min'] == 100
    for key, value in [('detail', 'medium'), ('format', []), ('shopping_budget', {'min': 5, 'max': 1}), ('shopping_budget', {}), ('custom', '字' * (CUSTOM_CHARS + 1)), ('mood', 'x')]:
        with pytest.raises(ValueError):
            clean(key, value)
    assert merge('custom', '别说客套话', '先报价格') == '别说客套话；先报价格' and merge('custom', '别说客套话', '别说客套话') == '别说客套话'
    assert merge('shopping_brand', ['A'], ['B', 'A']) == ['A', 'B'] and merge('detail', 'full', 'brief') == 'brief'
    assert readable('shopping_budget', clean('shopping_budget', {'max': 500, 'for': '耳机'})) == '耳机 最多 500'


def test_extraction_keeps_only_valid_items_with_a_real_quote(team):
    team.notes(note('always', 'detail', 'brief', '短一点'), note('always', 'tone', 'formal', '没说过的话'), note('always', 'mood', 'x', '以后'), note('soon', 'detail', 'full', '以后'), note('once', 'format', 'pie', '以后'), 'noise', note('forget', 'emoji', None, '以后'))
    assert extract('以后 短一点')[0] == [note('always', 'detail', 'brief', '短一点'), note('forget', 'emoji', None, '以后')]


def test_preferences_reach_the_next_reply_and_this_time_wins(svc, team):
    team.notes(note('always', 'detail', 'brief', '以后简短'))
    first = svc.chat(ME, HERE, '以后简短')
    assert first['memory'] == [{'key': 'detail', 'state': 'kept', 'value': 'brief'}]
    svc.chat(ME, HERE, '你好')
    team.notes(note('once', 'detail', 'full', '这次详细'))
    svc.chat(ME, HERE, '这次详细')
    svc.chat(ME, HERE, '你好')
    svc.chat(ME, 'new', '你好')
    brief, full = (f"回答详略：{instruction('detail', v)}" for v in ('brief', 'full'))
    assert brief in team.prompts('lead')[1]
    assert full in team.prompts('lead')[3] and brief not in team.prompts('lead')[3]
    assert brief in team.prompts('lead')[4]


def test_wishes_apply_to_business_and_to_what_is_said_after_a_button(svc, team):
    svc.store.set(ME, 'emoji', 'on')
    svc.store.set(ME, 'custom', '结尾署名')
    team.says('lead', slip('payment', 1003, then='说说多久发货', message='单子备好了'))
    team.notes(note('once', 'custom', '先报金额', '付款'))
    card = svc.chat(ME, HERE, '付款')['slips'][0]
    svc.decide(ME, HERE, card['slip_id'], 'confirm', method='alipay')
    svc.chat(ME, HERE, '到哪了')
    sent = team.prompts('lead')
    assert len(sent) == 3 and all(f"表情符号：{instruction('emoji', 'on')}" in text and '结尾署名' in text for text in sent)
    assert '结尾署名' in sent[2] and '先报金额' in sent[2], '自定义风格各说各的事，不互相顶掉'
    assert sent[2].index('结尾署名') < sent[2].rindex('客户说：到哪了'), '客户的话要留在最后，不然容易办错单子'


def test_every_choice_is_spelled_out_for_the_model():
    assert {k: set(v) for k, v in ASKS.items()} == {k: set(v) for k, v in CHOICES.items()}


def test_shopping_likes_reach_the_expert_and_count_as_facts(svc, team):
    svc.store.set(ME, 'shopping_budget', {'max': 432})
    team.says('lead', call('ask_colleague', name='shopper', task='帮他挑一把键盘'), '在你 432 元的预算内。')
    assert svc.chat(ME, HERE, '推荐键盘')['reply'] == '在你 432 元的预算内。'
    assert '购物预算：最多 432' in team.prompts('shopper')[0] and len(team.prompts('lead')) == 2, '预算有出处，不用再改一遍'


def test_contact_details_are_not_sent_to_the_model(svc, team):
    svc.store.set(ME, 'contact', '微信 abc')
    svc.chat(ME, HERE, '你好')
    assert '微信 abc' not in team.prompts('lead')[0]


def test_a_job_whose_turn_is_gone_does_not_block_the_queue(svc, team):
    svc.store.postpone(ME, 'gone', 'BUSY')  # 删过业务库：记忆库里还排着，那轮对话已经没了
    team.says('memory', ServiceError('忙', 'MODEL_BUSY'))
    svc.chat(ME, HERE, '以后简短点', 'kept')
    svc.learners.shutdown(wait=True)
    assert svc.catch_up() == 1 and svc.store.due() == []


def test_failed_learning_never_breaks_the_reply_and_is_caught_up_once(svc, team):
    team.says('lead', '好。').says('memory', '这不是JSON')
    assert svc.chat(ME, HERE, '以后简短', 'r')['reply'] == '好。' and not values(svc.store)
    team.notes(note('habit', 'detail', 'brief', '简短'))
    assert svc.catch_up() == 1 and svc.catch_up() == 0
    assert svc.store.habits(ME)[0]['count'] == 1 and svc.get_request(ME, HERE, 'r')['memory'][0]['state'] == 'watching'


def test_a_newer_setting_overrides_what_was_asked_in_the_chat(store):
    store.learn(ME, HERE, 'r1', [note('once', 'language', '英语', '只这次用英文')], day(0))
    assert store.session_wishes(ME, HERE)['language']['value'] == '英语'
    store.set(ME, 'language', '中文')
    assert not store.session_wishes(ME, HERE)
    store.learn(ME, HERE, 'r2', [note('always', 'language', '英语', '用英文回答我')], now())
    assert values(store) == {'language': '英语'}


def test_repeated_failures_wait_longer_and_give_up(store):
    for _ in range(3):
        store.postpone(ME, 'r')
    assert store.due() == []
    with store.connect() as db:
        db.execute('UPDATE learning_jobs SET next_at=?', (day(-1),))
    assert len(store.due()) == 1
    with store.connect() as db:
        db.execute('UPDATE learning_jobs SET attempts=6')
    assert store.due() == []


def test_known_preferences_and_categories_are_given_to_the_memory_agent(stocked, team):
    stocked.store.set(ME, 'tone', 'formal')
    stocked.chat(ME, HERE, '你好')
    data = json.loads(str(team.seen['memory'][0][-1].content))
    assert data['known']['long_term'] == {'tone': 'formal'} and set(data['categories']) == {'升降桌', '键盘'}
