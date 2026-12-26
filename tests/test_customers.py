"""人物画像：只按客户亲口说的改，只改他自己的，改动能查能撤销。"""
import pytest

from src.agents.memory_agent import extract
from src.customers import CustomerStore
from tests.helpers import HERE, ME, day


@pytest.fixture
def people(tmp_path):
    return CustomerStore(tmp_path)


def fact(trait, value, quote='原话'):
    return {'trait': trait, 'value': value, 'quote': quote}


def test_only_facts_with_a_real_quote_are_kept(team):
    team.notes(about=[fact('region', '上海', '搬到上海了'), fact('home', '别墅', '没说过'), fact('age', '不小了', '搬到上海了'), fact('mood', '开心', '搬到上海了'), fact('age', '33', '今年33')])
    assert extract('我搬到上海了，今年33')[1] == [fact('region', '上海', '搬到上海了'), fact('age', 33, '今年33')]


def test_a_conversation_updates_the_profile_and_shows_it(svc, team):
    team.notes(about=[fact('region', '上海', '搬到上海了')])
    turn = svc.chat(ME, HERE, '我搬到上海了，有什么推荐')
    assert turn['memory'] == [{'key': 'region', 'state': 'profile', 'value': '上海'}]
    assert svc.customers.profile(ME)['region'] == '上海' and svc.customers.profile('customer_b')['region'] == '武汉'
    svc.chat(ME, HERE, '好的')
    sent = team.prompts('memory')[-1]
    assert '上海' in sent and svc.customers.profile(ME)['name'] not in sent, '姓名用不上，不发给模型'


def test_changes_are_recorded_and_can_be_undone(people):
    people.learn(ME, [fact('age', 40)], day(0))
    assert people.profile(ME)['age'] == 40 and people.learn(ME, [fact('age', 40)], day(0)) == [], '没有变化就不记'
    people.undo(ME, people.changes(ME)[0]['id'])
    assert people.profile(ME)['age'] == CustomerStore(people.path.parent).profile(ME)['age'] != 40
    with pytest.raises(ValueError):
        people.undo('customer_b', people.changes(ME)[0]['id'])


def test_later_edits_on_the_page_win_over_older_messages(people):
    people.set(ME, 'region', '南京')
    assert people.learn(ME, [fact('region', '上海')], day(-1)) == [] and people.profile(ME)['region'] == '南京'
    for trait, value in (('region', ''), ('age', 'x'), ('age', 0), ('mood', '好'), ('home', '字' * 61)):
        with pytest.raises(ValueError):
            people.set(ME, trait, value)


def test_a_new_customer_gets_a_profile_from_what_they_say(people):
    people.learn('newcomer', [fact('identity', '护士')], day(0))
    assert people.profile('newcomer') == {'identity': '护士'} and 'newcomer' in people.ids()
    people.undo('newcomer', people.changes('newcomer')[0]['id'])
    assert people.profile('newcomer') == {}
