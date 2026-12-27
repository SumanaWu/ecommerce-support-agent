"""后台管理页：画像能看能改能撤销；流程、限制和用量都来自真实的运行记录，不含对话内容。"""
import json
import threading
from types import SimpleNamespace

import pytest

from src import telemetry
from src.agents import lead
from src.agents.desk import TOOLS
from src.agents.team import EXPERTS
from src.customers import TRAITS
from tests.helpers import HERE, ME, open_app
from tests.team import slip
from ui.components import admin as component


@pytest.fixture
def page(svc, team, monkeypatch):
    """接住两块组件收到的数据；act 像点了画像一样发回一个动作。"""
    import streamlit as st
    seen, waiting = {}, []

    def fake(data, key, on_do=None):
        seen[data['part']] = data
        if waiting and on_do:
            st.session_state[key] = SimpleNamespace(do=waiting.pop())
            on_do()
            del st.session_state[key]
            st.rerun()
    monkeypatch.setattr(component, 'admin', fake)
    app = open_app('admin', svc, monkeypatch)

    def act(action, **more):
        waiting.append({'action': action, **more})
        app.run()
        assert not app.exception, app.exception
        return seen
    return SimpleNamespace(app=app, data=seen, act=act, svc=svc, team=team)


def nodes(data):
    return {n['id']: n for lane in data['live']['lanes'] for n in lane['nodes']}


def test_the_profile_can_be_read_edited_and_undone(page):
    traits = lambda data: {t['key']: t['value'] for g in data['portrait']['groups'] for t in g['traits']}
    before = traits(page.data)
    assert before['region'] == '杭州' and set(before) == set(TRAITS), '画像新增一项时，也要分到某一行'
    data = page.act('trait', key='region', value='上海')
    assert traits(data)['region'] == '上海' and '上海' in data['portrait']['events'][0]['text']
    assert traits(page.act('undo', id=data['portrait']['events'][0]['id'])) == before
    page.act('trait', key='age', value='很大')
    assert '120' in page.app.error[0].value


def test_the_flow_lights_up_after_a_turn_and_never_shows_the_conversation(page):
    assert page.data['live']['state'] == 'idle' and not page.data['live']['numbers']
    assert {*TOOLS, *EXPERTS} <= set(nodes(page.data)), '新登记的工具和专家自动出现'
    page.team.says('lead', slip('refund', 1001, message='单子备好了。'))
    page.svc.chat(ME, HERE, '把耳机退了', 'r')
    page.svc.learners.shutdown(wait=True)
    page.app.run()
    states = {k: n['state'] for k, n in nodes(page.data).items()}
    assert all(states[k] == 'done' for k in ('facts', 'lead', 'clerk', 'memory', 'draft_slip', 'check', 'reply', 'title')) and states['search_web'] == 'idle'
    spans = {s['agent']: s['offset_ms'] for s in page.svc.request_metrics(ME, HERE, 'r')['spans'] if s['operation'] == 'chat'}
    assert spans['title'] >= max(spans['lead'], spans['clerk']), '标题在回复之后才起，时间轴上不能和主管并排'
    limits = {l['name']: (l['used'], l['most']) for l in page.data['live']['limits']}
    assert limits['主管思考'] == (1, lead.ROUNDS + 1) and limits['模型调用'] == (2, telemetry.MAX_MODEL_CALLS)
    assert page.data['live']['agents'] and '耳机' not in json.dumps(page.data['live'], ensure_ascii=False)
    telemetry.latest.clear()  # 相当于重启：从库里读上一轮
    page.app.run()
    assert nodes(page.data)['lead']['state'] == 'done' and page.data['live']['state'] == 'done'


def test_a_turn_can_be_watched_while_it_runs(page):
    reached, go_on = threading.Event(), threading.Event()

    def slowly(messages):
        reached.set()
        go_on.wait(10)
        return '在路上。'
    page.team.says('lead', slowly)
    work = threading.Thread(target=page.svc.chat, args=(ME, HERE, '键盘呢', 'r'))
    work.start()
    try:
        assert reached.wait(10)
        page.app.run()
        assert page.data['live']['state'] == 'run' and nodes(page.data)['lead']['state'] == 'run' and nodes(page.data)['reply']['state'] == 'idle'
    finally:
        go_on.set()
        work.join()


def test_switched_off_parts_are_marked(page, monkeypatch):
    monkeypatch.setenv('SUPPORT_DISABLE', 'web')
    page.app.run()
    assert dict(page.data['live']['limits'][-1]['switches']) == {'请专家': True, '记忆': True, '联网': False, '画像': True, '首页问候': True}
