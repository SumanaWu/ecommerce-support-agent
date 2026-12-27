"""后台管理：客户的画像、Agent 的实时流程、运行限制和最近用量。流程只有度量，不显示对话内容。"""
from datetime import timedelta

import streamlit as st

from src.agents import lead
from src.agents.desk import TOOLS
from src.agents.team import EXPERTS, enabled
from src.context import RECENT, history_limit
from src.customers import TRAITS
from src.preferences import OBSERVATIONS, moment, window
from src.telemetry import MAX_MODEL_CALLS, TURN_SECONDS
from src.tools import RETURN_DAYS
from ui import art
from ui.components.admin import admin
from ui.context import current
from ui.i18n import tr
from ui.progress import label

svc, user_id, _ = current()
people, KEY, TURNS = svc.customers, 'portrait_' + user_id, 50
CHANGES = {'set': '改成了“{0}”', 'learn': '记住了“{0}”', 'undo': '撤销，恢复为“{0}”'}
FEATURES = {'experts': '请专家', 'memory': '记忆', 'web': '联网', 'profile': '画像', 'greeting': '首页问候'}
# 每一步：[图标, 色系, 说明]。工具和专家从登记处读，不在这里列。
STEPS = {'facts': ['parcel', 'green', '主管开口前先读好全部订单、等按钮的单子、画像、规则和相关商品'],
    'lead': ['advice', 'orange', '直接面对客户，自己决定查什么、请谁、出不出单子；看到结果还能改主意'],
    'check': ['book', 'blue', '金额、期限和日期在依据里找不到时，让主管改一次'],
    'reply': ['slip', 'green', '付款、退款和工单只出单子，客户点了按钮才办'],
    'clerk': ['slip', 'yellow', '主管要出单子时才到场，只看对话，判断客户是真的要办，还是在打听或说情况；没他点头单子出不来'],
    'memory': ['habit', 'rose', '留意客户的习惯、对回答的要求和近况，更新记忆和画像'],
    'title': ['habit', 'blue', '第 1、2 轮和每第 4 轮在回复之后概括，不占等待时间']}
# 画像按三类排成三行：[名字, 色系, 各个方面]。
GROUPS = [['基本情况', 'green', ['gender', 'age', 'region', 'identity']], ['生活', 'yellow', ['family', 'home', 'scene', 'interests']], ['购物', 'orange', ['spending', 'priority', 'decision']]]
NAMES = {'facts': '备好事实', 'check': '核对数字', 'reply': '回复客户'}


def on_do():
    event = st.session_state[KEY].do
    if not event:
        return
    try:
        people.set(user_id, event['key'], event['value']) if event['action'] == 'trait' else people.undo(user_id, event['id'])
    except ValueError as exc:
        st.session_state['admin_error'] = tr(str(exc))


def told(change):
    """画像的一条变更写成一句话。"""
    return tr(TRAITS[change['trait']]) + tr('：') + (tr(CHANGES[change['action']], tr(str(change['after']))) if change['after'] else tr('撤销，恢复为没有设置'))


def seconds(ms):
    return tr('{0} 秒', f'{ms / 1000:.1f}')


def portrait():
    profile, spoken = people.profile(user_id), {}
    for change in reversed(people.changes(user_id, 100)):
        spoken[change['trait']] = change['quote']  # 每个方面最近一次改动依据的原话
    trait = lambda k: {'key': k, 'name': tr(TRAITS[k]), 'icon': art.icon(k, 24), 'value': profile.get(k), 'text': tr(str(profile[k])) if k in profile else '', 'quote': spoken.get(k)}
    return {'part': 'portrait', 'who': user_id, 'groups': [{'name': tr(name), 'tone': tone, 'traits': [trait(k) for k in keys]} for name, tone, keys in GROUPS],
        'events': [{'id': c['id'], 'action': c['action'], 'text': told(c), 'time': moment(c['created_at']).astimezone().strftime('%m-%d %H:%M')} for c in people.changes(user_id, 12)],
        'labels': {k: tr(v) for k, v in {'portrait': '人物画像', 'portraitAbout': '推荐商品时参考。客户在对话里说到自己的情况变了，会跟着更新；点一下也能改。', 'unknown': '还不知道', 'history': '最近变更', 'undo': '撤销'}.items()}}


@st.cache_data(ttl=3, show_spinner=False)
def numbers(user_id, request_id, outcome):
    """最近若干轮的汇总。页面每秒刷新，统计不用每秒都重算。"""
    return svc.metrics_summary(user_id, TURNS)


def live():
    turn = svc.live(user_id)
    spans, busy = turn['spans'] if turn else [], bool(turn and not turn['outcome'])
    models = lambda name: [s for s in spans if s['operation'] == 'chat' and s['agent'] == name]
    past = numbers(user_id, turn and turn['request_id'], turn and turn['outcome'])

    def node(key, name, about, icon, tone, mine, facts=()):
        state = 'idle' if not mine else 'run' if any(s['running'] for s in mine) else 'fail' if mine[-1].get('error') else 'done'
        spent = sum(s['duration_ms'] for s in mine)
        return {'id': key, 'name': name, 'about': about, 'icon': art.icon(icon, 24), 'tone': tone, 'state': state, 'facts': list(facts),
            'time': (seconds(spent) + (f' ×{len(mine)}' if len(mine) > 1 else '')) if mine else '—'}

    def step(key):
        icon, tone, about = STEPS[key]
        if key not in NAMES:
            used = past['agents'].get(key)
            return node(key, label(key), tr(about), icon, tone, models(key), [tr('最近平均 {0}', seconds(used['duration_ms'] / used['calls']))] if used else ())
        item, first = node(key, tr(NAMES[key]), tr(about), icon, tone, []), min((s['offset_ms'] for s in models('lead')), default=None)
        if key == 'facts' and turn:
            item['state'], item['time'] = ('run', '—') if busy and first is None else ('done', seconds(first or 0))
        elif turn and not busy:
            item['state'], item['time'] = ('done', tr('完成')) if turn['outcome'] == 'completed' else ('fail', tr('没有完成'))
        return item

    experts = [node(a.name, label(a.name), tr(a.use), 'advice', 'orange', models(a.name), [tr('最多 {0} 步', a.steps), *(label(t) for t in a.tools)]) for a in EXPERTS.values()]
    tools = [node(t.name, label(t.name), tr('主管和专家都能按需使用') if any(t.name in a.tools for a in EXPERTS.values()) else tr('只有主管能用'), t.picture, 'yellow', [s for s in spans if s['operation'] == 'execute_tool' and s['name'] == t.name]) for t in TOOLS.values()]
    thinks, calls = len(models('lead')), sum(s['operation'] == 'chat' and s['agent'] not in ('memory', 'title') for s in spans)
    spent = turn['elapsed_ms'] / 1000 if turn else 0
    status = (tr('正在处理，已经 {0}', seconds(turn['elapsed_ms'])) if busy else tr('最近一轮用了 {0}', seconds(turn['elapsed_ms'])) if turn['outcome'] == 'completed' else tr('最近一轮没有完成')) if turn else tr('还没有对话。去对话页说句话，这里会跟着亮起来')
    limit = lambda icon, tone, name, about, value, used=0, most=0: {'icon': art.icon(icon, 24), 'tone': tone, 'name': tr(name), 'about': about, 'value': value, 'used': used, 'most': most}
    limits = [limit('advice', 'orange', '主管思考', tr('每次可以同时用几件工具，最后一次必须作答'), tr('{0} / {1} 次', thinks, lead.ROUNDS + 1), thinks, lead.ROUNDS + 1),
        limit('web', 'blue', '模型调用', tr('主管、核对员和专家加在一起，到上限就收尾'), tr('{0} / {1} 次', calls, MAX_MODEL_CALLS), calls, MAX_MODEL_CALLS),
        limit('parcel', 'green', '处理时间', tr('超过就不再发起新的调用'), tr('{0} / {1} 秒', f'{spent:.1f}', TURN_SECONDS), spent, TURN_SECONDS),
        limit('habit', 'rose', '对话原文', tr('带最近 {0} 轮，超出上限从最早的开始省略', RECENT), f'{history_limit():,} token'),
        limit('habit', 'yellow', '习惯转为长期', tr('{0} 天内说到同一个意思', window() // timedelta(days=1)), tr('{0} 次', OBSERVATIONS)),
        limit('slip', 'orange', '无理由退货期', tr('没发货的直接取消退款；签收次日算第一天，期内直接退款，过期的先记录、等审核'), tr('{0} 天', RETURN_DAYS)),
        {**limit('book', 'green', '可选环节', tr('在 .env 的 SUPPORT_DISABLE 里关闭，重启后生效'), ''), 'switches': [[tr(name), enabled(key)] for key, name in FEATURES.items()]}]
    count, tokens = past['requests'], past.get('input_tokens', 0)
    totals = [[tr('处理了几轮'), str(count)], [tr('一半的回复快于'), seconds(past['duration_ms']['p50'])], [tr('九成的回复快于'), seconds(past['duration_ms']['p90'])], [tr('每轮输入 token'), f'{tokens // count:,}'],
        [tr('其中来自缓存'), f"{past['cached_tokens'] / max(1, tokens):.0%}"], [tr('出错次数'), str(past['errors'])]] if count else []
    return {'part': 'live', 'who': user_id, 'status': status, 'state': 'idle' if not turn else 'run' if busy else 'done' if turn['outcome'] == 'completed' else 'fail',
        'lanes': [{'kind': 'main', 'name': tr('主线'), 'nodes': [step(k) for k in ('facts', 'lead', 'check', 'reply')]}, {'kind': 'beside', 'name': tr('同时进行'), 'nodes': [step('memory')]}, {'kind': 'ask', 'name': tr('出单子时'), 'nodes': [step('clerk')]},
            {'kind': 'ask', 'name': tr('按需请专家'), 'nodes': experts}, {'kind': 'ask', 'name': tr('按需用工具'), 'nodes': tools}, {'kind': 'after', 'name': tr('回复之后'), 'nodes': [step('title')]}],
        'limits': limits, 'numbers': totals, 'agents': [[label(name), str(a['calls']), seconds(a['duration_ms'] / a['calls']), f"{a['input_tokens'] // a['calls']:,}", f"{a['output_tokens'] // a['calls']:,}", str(a['errors'])] for name, a in sorted(past['agents'].items(), key=lambda x: -x[1]['calls'])],
        'labels': {**{k: tr(v) for k, v in {'flow': '实时流程', 'flowAbout': '跟着这位客户最近的一轮走，每秒更新。点一个环节看它做什么。', 'limits': '运行限制', 'limitsAbout': '由程序执行，模型改不了。进度条是最近一轮用了多少。', 'recent': '最近用量', 'none': '还没有记录。', 'on': '开', 'off': '关'}.items()},
            'recentAbout': tr('这位客户最近 {0} 轮，只记耗时和用量，不记对话内容。', TURNS), 'columns': [tr(c) for c in ('谁', '调用次数', '平均耗时', '每次输入 token', '每次输出 token', '出错')]}}


st.markdown('# ' + tr('后台管理'))
st.markdown(tr('左侧选中的客户是谁、助手正在怎么处理、有哪些限制。'))
if error := st.session_state.pop('admin_error', None):
    st.error(error)
admin(portrait(), KEY, on_do)


@st.fragment(run_every=1)
def follow():
    admin(live(), 'live_' + user_id)


follow()
