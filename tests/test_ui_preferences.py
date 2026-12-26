"""偏好页：设置和记忆面板里的每个动作都真的改到存储，且只改当前客户。"""
from types import SimpleNamespace

import pytest

from tests.helpers import HERE, ME, day, open_app
from ui.components import preferences as component

CASE = 'case_1'


@pytest.fixture
def page(stocked, monkeypatch):
    """接住组件收到的数据；act 像点了组件一样发回一个动作。"""
    import streamlit as st
    seen, waiting = {}, []

    def fake(data, key, on_do):
        seen.update(data)
        if waiting:
            st.session_state[key] = SimpleNamespace(do=waiting.pop())
            on_do()
            del st.session_state[key]
            st.rerun()
    monkeypatch.setattr(component, 'preferences', fake)
    app = open_app('preferences', stocked, monkeypatch)

    def act(action, **more):
        waiting.append({'action': action, **more})
        app.run()
        assert not app.exception, app.exception
        return seen
    return SimpleNamespace(app=app, data=seen, act=act, store=stocked.store)


def test_every_setting_is_one_row_with_the_right_control(page):
    kinds = {i['key']: i['type'] for i in page.data['items']}
    assert kinds == {'detail': 'switch', 'language': 'switch', 'emoji': 'switch', 'tone': 'one', 'format': 'many', 'shopping_category': 'many', 'shopping_brand': 'text', 'shopping_budget': 'budget', 'contact': 'text', 'custom': 'long'}
    assert list(kinds)[-1] == 'custom' and page.data['items'][-1]['limit'] == 150
    assert {o[0] for o in next(i for i in page.data['items'] if i['key'] == 'shopping_category')['options']} == {'升降桌', '键盘'}


def test_changes_are_saved_and_can_be_undone(page):
    data = page.act('set', key='shopping_budget', value={'min': 100, 'max': 500, 'currency': '', 'for': '耳机'})
    assert data['kept'][0]['text'] == '耳机 100–500' and page.store.settings('customer_b') == {}
    data = page.act('undo', id=data['events'][0]['id'])
    assert not data['kept'] and '没有设置' in data['events'][0]['text']
    page.act('set', key='custom', value='字' * 151)
    assert '150' in page.app.error[0].value and not page.store.settings(ME)


def test_short_term_memories_can_be_kept_edited_and_dropped(page):
    note = lambda scope, key, value: [{'scope': scope, 'key': key, 'value': value, 'quote': '原话'}]
    page.store.learn(ME, CASE, 'a', note('once', 'detail', 'full'), day(0))
    page.store.learn(ME, CASE, 'b', note('habit', 'tone', 'casual'), day(-2))
    data = page.act('edit', id=1, value='brief')
    assert data['wishes'][0]['text'] == '简洁' and (data['habits'][0]['count'], data['habits'][0]['need'], data['habits'][0]['days']) == (1, 3, 57)
    data = page.act('keep', id=1)
    assert not data['wishes'] and data['kept'][0]['key'] == 'detail'
    assert not page.act('drop', id=2)['habits']


def test_context_shows_orders_and_can_be_cleared(page, stocked, team):
    team.says('lead', '在路上。\n<orders>1002</orders>')
    stocked.chat(ME, CASE, '键盘呢')
    page.app.run()
    assert page.data['context']['recent'] == 1 and page.data['context']['facts'] == ['订单 1002 键盘']
    assert page.act('clear')['context']['turns'] == 0


def test_values_outside_the_choices_stay_visible(page):
    page.store.set(ME, 'language', '日语')
    page.store.set(ME, 'shopping_category', ['帐篷'])
    page.app.run()
    items = {i['key']: i for i in page.data['items']}
    assert items['language']['other'] and items['language']['text'] == '日语' and ['帐篷', '帐篷'] in items['shopping_category']['options']


def test_the_profile_can_be_read_edited_and_undone(page):
    traits = lambda data: {t['key']: t['value'] for t in data['portrait']}
    before = traits(page.data)
    assert before['region'] == '杭州' and len(before) == 11
    data = page.act('trait', key='region', value='上海')
    assert traits(data)['region'] == '上海' and data['events'][0]['id'].startswith('p') and '上海' in data['events'][0]['text']
    assert traits(page.act('undo', id=data['events'][0]['id'])) == before
    page.act('trait', key='age', value='很大')
    assert '120' in page.app.error[0].value
