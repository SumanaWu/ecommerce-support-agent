"""我的偏好：设置和记忆面板。所有修改立即生效，可以撤销。"""
from datetime import datetime, timezone

import streamlit as st

from src.context import RECENT
from src.customers import TRAITS
from src.preferences import CHOICES, CUSTOM_CHARS, MOST, NAMES, moment
from src.slips import KINDS
from ui.components.preferences import preferences
from ui.context import current
from ui.i18n import phrase, tr

svc, user_id, session_id = current()
store, people = svc.store, svc.customers
KEY = 'preferences_' + user_id
# 每一项的控件、说明和可选项；没有写选项的由下面从资料库或文字输入得到。
ROWS = {
    'detail': ('switch', '短一点，还是讲清来龙去脉', CHOICES['detail']),
    'language': ('switch', '没有设置时，跟界面语言一致', {'中文': '中文', '英语': '英语'}),
    'emoji': ('switch', '回答里要不要出现表情', dict(reversed(CHOICES['emoji'].items()))),
    'tone': ('one', '助手和你说话的口吻', CHOICES['tone']),
    'format': ('many', '可以同时选几种', CHOICES['format']),
    'shopping_category': ('many', '推荐时会优先想到这些', {c: c for c in svc.catalog()}),
    'shopping_brand': ('text', '多个品牌用顿号隔开', None),
    'shopping_budget': ('budget', '拖动滑块，或者直接输入金额', None),
    'contact': ('text', '只保存在本地，不会真的发通知', None),
    'custom': ('long', '用你自己的话告诉助手怎么回答', None)}
HINTS = {'shopping_brand': '例如：品牌A、品牌B', 'contact': '例如：优先站内文字联系', 'custom': '例如：先给结论，别说客套话；涉及金额时把算式写出来。'}
SOURCES = {'said': '你亲口说的', 'learned': '从你的习惯里学到的', 'set': '你在这里设置的'}
CHANGES = {'set': '改成了“{0}”', 'say': '记住了“{0}”', 'learn': '习惯转为长期：“{0}”', 'forget': '不再记着“{0}”', 'undo': '撤销，恢复为“{0}”'}


def day(value, form='%m-%d'):
    return moment(value).astimezone().strftime(form)


def on_do():
    """组件里点了什么，就照着改存储；页面随后用新数据重画。"""
    event = st.session_state[KEY].do
    if not event:
        return
    action, item = event['action'], event.get('id')
    about = str(item).startswith('p') and int(item[1:])  # 画像的变更另存一个库，编号带 p
    work = {'trait': lambda: people.set(user_id, event['key'], event['value']), 'set': lambda: store.set(user_id, event['key'], event['value']), 'forget': lambda: store.forget(user_id, event['key']), 'undo': lambda: people.undo(user_id, about) if about else store.undo(user_id, item), 'keep': lambda: store.keep_note(user_id, item),
        'drop': lambda: store.drop_note(user_id, item), 'edit': lambda: store.edit_note(user_id, item, event['value']), 'clear': lambda: store.clear_context(user_id, session_id)}
    try:
        work[action]()
    except ValueError as exc:
        st.session_state['pref_error'] = tr(str(exc))


def told(event):
    """一条变更写成一句话。"""
    entry = event['before'] if event['action'] == 'forget' else event['after']
    return tr(NAMES[event['key']]) + tr('：') + (tr(CHANGES[event['action']], phrase(event['key'], entry['value'])) if entry else tr('撤销，恢复为没有设置'))


def retold(change):
    """画像的一条变更写成一句话。"""
    return tr(TRAITS[change['trait']]) + tr('：') + (tr(CHANGES[change['action']], tr(str(change['after']))) if change['after'] else tr('撤销，恢复为没有设置'))


events = [{'id': e['id'], 'action': e['action'], 'at': e['created_at'], 'text': told(e)} for e in store.events(user_id, 12)] + [{'id': f"p{c['id']}", 'action': c['action'], 'at': c['created_at'], 'text': retold(c)} for c in people.changes(user_id, 12)]
events = sorted(events, key=lambda e: moment(e['at']), reverse=True)[:12]
profile, spoken = people.profile(user_id), {}
for change in reversed(people.changes(user_id, 100)):
    spoken[change['trait']] = change['quote']  # 每个方面最近一次改动依据的原话
settings, known, context = store.settings(user_id), svc.orders(user_id), svc.context(user_id, session_id)
note = lambda n: {'id': n['id'], 'key': n['key'], 'name': tr(NAMES[n['key']]), 'value': n['value'], 'text': phrase(n['key'], n['value'])}
items = []
for key, (kind, about, options) in ROWS.items():
    if options == {}:
        continue  # 资料库还是空的，没有品类可选
    value = settings.get(key, {}).get('value')
    # 学到的品类可能不在售、语言可能是第三种，照样要看得见。
    if kind == 'many' and value:
        options = {**options, **{v: v for v in value if v not in options}}
    items.append({'key': key, 'type': kind, 'name': tr(NAMES[key]), 'about': tr(about), 'value': value, 'text': phrase(key, value) if value else '', 'hint': tr(HINTS.get(key, '')), 'limit': CUSTOM_CHARS, 'most': MOST, 'fixed': len(ROWS[key][2] or {}), 'list': key == 'shopping_brand',
        'options': [[k, tr(v)] for k, v in (options or {}).items()], 'other': bool(kind == 'switch' and value and value not in options)})
data = {'who': f'{user_id}/{session_id}', 'items': items,
    'wishes': [{**note(n), 'quote': n['quote']} for n in store.session_wishes(user_id, session_id).values()],
    'habits': [{**note(h), 'count': min(h['count'], h['need']), 'need': h['need'], 'current': h['current'] and phrase(h['key'], h['current']), 'notes': [{'quote': n['quote'], 'day': day(n['created_at'])} for n in h['notes'][-h['need']:]],
        'days': max(0, (moment(h['expires_at']) - datetime.now(timezone.utc)).days)} for h in store.habits(user_id)],
    'kept': [{'key': k, 'name': tr(NAMES[k]), 'value': v['value'], 'text': phrase(k, v['value']), 'quote': v['quote'], 'source': tr(SOURCES[v['source']]) + ' ' + day(v['updated_at'])} for k, v in reversed(settings.items())],
    'context': {'turns': context['turns'], 'recent': context['recent'], 'size': RECENT, 'facts': [tr('订单 {0}', i) + (f" {tr(known[i]['product'].get('name') or known[i]['item'])}" if i in known else '') for i in context['orders'][:6]]
        + [tr({'done': '{0} 已办理', 'open': '{0} 等你确认', 'cancelled': '{0} 已取消', 'rejected': '{0} 没有办成'}[s['status']], tr(KINDS[s['kind']])) for s in context['slips'][-4:]]},
    'portrait': [{'key': k, 'name': tr(v), 'value': profile.get(k), 'text': tr(str(profile[k])) if k in profile else '', 'quote': spoken.get(k)} for k, v in TRAITS.items()],
    'events': [{**e, 'time': day(e['at'], '%m-%d %H:%M')} for e in events],
    'labels': {k: tr(v) for k, v in {'reset': '恢复默认', 'lowest': '最低金额', 'highest': '最高金额', 'unlimited': '不限', 'budgetFor': '针对什么商品，可不填', 'memory': '助手记得什么', 'edit': '修改', 'choose': '选择', 'close': '收起', 'own': '自定义', 'ownHint': '写一个品类', 'always': '以后都这样', 'drop': '不对，删掉', 'now': '现在就记住',
        'replace': '换成这个', 'forget': '忘记', 'undo': '撤销', 'onlyNow': '只在这次会话里有效', 'left': '再出现 {0} 次就转为长期，第一次记录还有 {1} 天过期', 'differs': '和你定下的“{0}”不一样，要不要换由你决定', 'short': '短期记忆', 'shortAbout': '这次的要求，和还没满三次的习惯',
        'shortNone': '现在没有。试着在对话里说“这次讲详细一点”。', 'long': '长期记忆', 'longAbout': '每次回答都会用到', 'longNone': '还没有。在上面设置，或者在对话里说“以后都先说结论”。', 'context': '上下文记忆', 'contextAbout': '这次会话里聊过的订单和办过的事，新建会话后重新开始',
        'window': '记得最近 {0} 轮原话，最多 {1} 轮', 'clear': '清空上下文', 'portrait': '人物画像', 'portraitAbout': '推荐商品时参考。你在对话里说到自己的情况变了，会跟着更新；点一下也能自己改', 'unknown': '还不知道', 'history': '最近变更'}.items()}}

st.markdown('# ' + tr('我的偏好'))
st.markdown(tr('改完立即生效，只影响回答方式和选购建议，不会触发付款或退款。'))
error = st.session_state.pop('pref_error', None)
if error:
    st.error(error)
preferences(data, KEY, on_do)
