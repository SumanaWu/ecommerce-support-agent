"""我的偏好：正在使用、还在观察、需要确认和最近变更。所有修改立即生效，可以撤销。"""
from datetime import datetime

import streamlit as st

from src.memory import MEMORY_OBSERVATIONS_REQUIRED
from src.preferences import NAMES, STYLE_KEYS, SYNONYMS, effective
from ui.context import current, draw, esc, say, tag
from ui.i18n import tr

svc, user_id, _ = current()
store = svc.store
HINTS = {'shopping_brand': '例如：品牌A', 'shopping_category': '例如：机械键盘', 'shopping_budget': '例如：耳机 500 元以内'}
ACTIONS = {'learn': '记住了', 'observe': '开始观察', 'edit': '改成了', 'confirm': '确认了', 'forget': '忘记了', 'restore': '撤销了上一次变更'}


def change(work, key, undo=None):
    """执行一次修改；undo 是撤销条上的说明。"""
    try:
        work()
    except ValueError as exc:
        st.error(tr(str(exc)))
        return
    st.session_state['pref_changed'] = key
    if undo:
        st.session_state['pref_undo'] = (user_id, key, undo)
    st.rerun()


def value_editor(key, scope, value=''):
    """回答方式从固定说法里点选，购物偏好直接填写。控件编号带上当前值：值在别处变化后重新生成，不会把旧选择写回去。"""
    scope += '_' + value
    if key in STYLE_KEYS:
        options = [name for name, _ in SYNONYMS[key]]
        picked = st.pills(tr(NAMES[key]), options, default=value if value in options else None, format_func=tr, key=f'{scope}_{key}_pick', label_visibility='collapsed')
        if picked and picked != value:
            change(lambda: store.set_memory(user_id, key, picked), key)
        return
    with st.form(f'{scope}_{key}_form', border=False):
        text = st.text_input(tr(NAMES[key]), value, max_chars=100, placeholder=tr(HINTS[key]))
        if st.form_submit_button(tr('保存'), type='primary'):
            change(lambda: store.set_memory(user_id, key, text), key)


def line(name, value, quote='', extra=''):
    draw(tag('div', tag('span', say(name), cls='what'), tag('b', say(value)), extra, cls='pref') + (tag('p', esc(quote), cls='quote') if quote else ''))


def row(key, status):
    fresh = st.session_state.get('pref_changed') == key
    return st.container(key=f"pref_{status}{'_newest_' if fresh else '_'}{key}")


def forget(key, value, manual):
    def work():
        if manual:
            store.save_profile(user_id, '', profile.get('contact_preference', ''))
        if key in memories:
            store.forget_memory(user_id, key)
    change(work, key, None if manual else f'{tr(NAMES[key])} · {tr(value)}')


profile = store.profile(user_id)
memories = {m['key']: m for m in store.memories(user_id)}
using = effective(profile)
watching = [m for m in memories.values() if m['status'] == 'candidate']
expired = [m for m in memories.values() if m['status'] == 'expired']
conflicts = store.memory_conflicts(user_id)

st.markdown('# ' + tr('我记得这些，你可以随时改'))
st.markdown(tr('偏好只影响回答方式和选购建议，不会触发付款或退款。'))

pending = st.session_state.pop('pref_undo', None)
if pending and pending[0] == user_id:
    with st.container(key='undo_' + pending[1], horizontal=True, vertical_alignment='center'):
        st.markdown(tr('已忘记：{0}', pending[2]))
        st.button(tr('撤销'), key='undo_button', on_click=lambda: store.restore_memory(user_id, pending[1]))

if expired or conflicts:
    st.markdown('## ' + tr('需要你确认'))
    for item in conflicts:
        with row(item['key'], 'conflict'):
            line(NAMES[item['key']], item['current'], tr('你最近 {0} 次提到的是“{1}”：{2}', len(item['quotes']), tr(item['value']), ' / '.join(item['quotes'][-2:])))
            with st.container(horizontal=True):
                if st.button(tr('换成“{0}”', tr(item['value'])), key='switch_' + item['key'], type='primary'):
                    change(lambda: store.set_memory(user_id, item['key'], item['value']), item['key'])
                if st.button(tr('保持不变'), key='keep_' + item['key']):
                    change(lambda: store.confirm_memory(user_id, item['key']), item['key'])
    for item in expired:
        with row(item['key'], 'expired'):
            line(NAMES[item['key']], item['value'], tr('很久没有再提到，已经暂停使用。'))
            with st.container(horizontal=True):
                if st.button(tr('还是这样'), key='confirm_' + item['key'], type='primary'):
                    change(lambda: store.confirm_memory(user_id, item['key']), item['key'])
                if st.button(tr('不需要了'), key='forget_' + item['key']):
                    forget(item['key'], item['value'], False)

st.markdown('## ' + tr('正在使用'))
for key in NAMES:
    if key not in using:
        continue
    item, memory = using[key], memories.get(key)
    if item['origin'] == 'manual':
        source = tr('来自你手动保存的设置')
    elif memory and memory['evidence']:
        quotes = memory['evidence']
        source = (tr('你说过：“{0}”', quotes[-1]['quote']) if item['origin'] == 'explicit' else tr('从你 {0} 次类似的说法里总结：“{1}”', len(quotes), quotes[-1]['quote']))
    else:
        source = tr('你在这里设置的')
    with row(key, 'active'), st.container(horizontal=True, vertical_alignment='center'):
        with st.container():
            line(NAMES[key], item['value'], source)
        with st.popover(tr('修改'), key=f'edit_{user_id}_{key}'):
            value_editor(key, f'edit_{user_id}', item['value'])
        if st.button(tr('忘记'), key=f'forget_{user_id}{key}', type='tertiary'):
            forget(key, item['value'], item['origin'] == 'manual')
if not using:
    st.markdown(tr('还没有生效的偏好。可以在对话里说“请记住，以后先说结论再解释”，也可以在下面自己添加。'))
missing = [k for k in NAMES if k not in using]
if missing:
    with st.popover(tr('自己添加一条')):
        kind = st.selectbox(tr('类别'), missing, format_func=lambda k: tr(NAMES[k]), key=f'add_kind_{user_id}')
        value_editor(kind, f'add_{user_id}')

if watching:
    st.markdown('## ' + tr('还在观察'))
    st.caption(tr('类似的说法在一段时间内出现 {0} 次才会生效。你也可以现在就决定。', MEMORY_OBSERVATIONS_REQUIRED))
    for item in watching:
        count = min(len(item['evidence']), MEMORY_OBSERVATIONS_REQUIRED)
        dots = tag('span', *(tag('i', cls='on' if n < count else '') for n in range(MEMORY_OBSERVATIONS_REQUIRED)), cls='dots', role='img', aria_label=f'{count}/{MEMORY_OBSERVATIONS_REQUIRED}')
        with row(item['key'], 'watching'), st.container(horizontal=True, vertical_alignment='center'):
            with st.container():
                line(NAMES[item['key']], item['value'], tr('你说过：“{0}”', item['evidence'][-1]['quote']) if item['evidence'] else '', dots)
            if st.button(tr('对，记住'), key='confirm_' + item['key']):
                change(lambda: store.confirm_memory(user_id, item['key']), item['key'])
            if st.button(tr('不对'), key='forget_' + item['key'], type='tertiary'):
                forget(item['key'], item['value'], False)

events = store.memory_events(user_id, 12)
if events:
    st.markdown('## ' + tr('最近变更'))
    seen = set()
    for event in events:
        value = (event['after'] if event['action'] != 'forget' else event['before'] or event['after'] or {}).get('value', '')
        moment = datetime.fromisoformat(event['created_at']).astimezone()
        with st.container(horizontal=True, vertical_alignment='center', key=f"log_{event['id']}"):
            told = say(NAMES.get(event['key'], event['key'])) + ' · ' + say(ACTIONS[event['action']]) + (f' “{say(value)}”' if value and event['action'] != 'restore' else '')
            draw(tag('div', tag('time', f'{moment:%m-%d %H:%M}'), told, cls='log'))
            if event['key'] not in seen and event['action'] not in {'restore', 'observe'}:
                if st.button(tr('撤销'), key=f"restore_{event['id']}", type='tertiary'):
                    change(lambda: store.restore_memory(user_id, event['key']), event['key'])
        seen.add(event['key'])

notes = st.container(key='notes_' + user_id)
with notes.expander(tr('什么话会被记住')):
    for title, example in [('明确要求，立刻记住', '请记住，以后先说结论再解释。'), ('只对这一次生效，不会保存', '这一次请详细解释，不要保存成习惯。'), ('忘记已经保存的', '忘记我的耳机预算。')]:
        st.markdown(tr(title))
        st.code(tr(example), language=None)
    st.markdown(tr('没有明说要记住的习惯会先观察；替别人提的要求不会记成你的偏好。'))
with notes.expander(tr('联系偏好')):
    st.caption(tr('只保存在本地，系统没有连接短信或邮件，不会真的发通知。'))
    with st.form('contact_' + user_id, border=False):
        contact = st.text_input(tr('希望怎样联系你'), profile.get('contact_preference', ''), max_chars=100, placeholder=tr('例如：优先站内文字联系'))
        if st.form_submit_button(tr('保存')):
            store.save_profile(user_id, profile.get('tone', ''), contact)
            st.success(tr('已保存。'))
st.session_state.pop('pref_changed', None)
