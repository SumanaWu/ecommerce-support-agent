"""对话页：回复、运单、单子、引用来源和处理过程。"""
from uuid import uuid4

import streamlit as st

from src.agents.team import EXPERTS
from src.customers import TRAITS
from src.errors import classify
from src.payment_methods import PAYMENT_METHODS
from src.preferences import NAMES
from src.tools import AT_ONCE
from ui import art, cards, home, progress
from ui.citations import cited, references
from ui.components.nextline import nextline
from ui.context import current, draw, esc, say, tag
from ui.i18n import phrase, speaking, tr

PAGE_SIZE, CHOICES_SHOWN = 10, 6
CONFIRM = {'payment': '确认付款', 'cancel': '确认取消并退款', 'direct': '确认退款', 'review': '提交申请', 'ticket': '登记工单'}  # 退款按怎么退分三种
OPEN = {'payment': '还没有付款，请核对后确认。', 'cancel': '这笔还没发货。确认后订单取消、款直接退回，不用等审核。', 'direct': '符合七日无理由退货，确认后直接退款，不用等审核。', 'review': '这笔要先审核。确认后帮你记录申请，再等回复。', 'ticket': '点一下才会登记。只记录在本地，没有真人实时接单。'}
DONE = {'payment': '付款已记录在本地订单。', 'cancel': '订单已取消，款已直接退回。只改了本地订单，没有真实转账。', 'direct': '已直接退款，不用等审核。只改了本地订单，没有真实转账。', 'review': '已帮你记录，等待审核回复。现在还没有退款。', 'ticket': '已登记在本地，没有真人实时接单。'}

svc, user_id, session_id = current()
known = svc.orders(user_id)


def explain(exc):
    return tr(str(exc) if isinstance(exc, ValueError) else classify(exc)[2])


def act(work, stamped=None):
    """执行一次按钮动作并刷新。stamped 标记刚完成的办理，只播放一次盖章。"""
    try:
        work()
    except Exception as exc:
        st.session_state['notice'] = explain(exc)
    else:
        if stamped:
            st.session_state['stamped'] = stamped
    st.rerun()


def decide(entry, decision, place, **choice):
    """点了单子上的按钮。同一个按钮连点几次只算一次；办完还有事要接着做时，就地显示进度。"""
    operation = st.session_state.setdefault(f"op_{entry['slip_id']}_{decision}_{choice}", uuid4().hex)
    act(lambda: progress.follow(lambda listener: svc.decide(user_id, session_id, entry['slip_id'], decision, operation, language=speaking(), listener=listener, **choice), place), entry['request_id'])


def check(key, items, chosen):
    """把选单上的开关一次设好。只是勾选，点了申请按钮才会办。"""
    for item in items:
        st.session_state[f"{key}_order_{item['order_id']}"] = item['order_id'] in chosen


def choose_orders(entry, key):
    """退款选单：只列能退的订单，勾好后一起申请。"""
    with st.container(key='pick_' + key):
        st.markdown('**' + tr('要退哪几笔？') + '**')
        whole = entry['candidates']
        ticked = lambda item: st.session_state.get(f"{key}_order_{item['order_id']}", False)
        if len(whole) > 2:
            with st.container(horizontal=True, key='all_' + key):
                every, at_once = {i['order_id'] for i in whole}, {i['order_id'] for i in whole if i.get('route') in AT_ONCE}
                none = all(map(ticked, whole))
                st.button(tr('全不选' if none else '全选'), key=key + '_every', type='tertiary', on_click=check, args=(key, whole, set() if none else every))
                if at_once and at_once != every:
                    st.button(tr('只选能直接退的'), key=key + '_quick', type='tertiary', on_click=check, args=(key, whole, at_once))
        # 最近的在前；太多时先列几笔，其余点开再看，看完能收起。
        short, opened = len(whole) <= CHOICES_SHOWN + 1, st.session_state.get(key + '_all', False)
        visible, hidden = (whole, []) if short or opened else (whole[:CHOICES_SHOWN], whole[CHOICES_SHOWN:])
        for item in hidden:  # 没画出来的开关，Streamlit 会丢掉它的勾选，这里接着存着
            st.session_state[f"{key}_order_{item['order_id']}"] = ticked(item)
        for item in visible:
            oid, row = item['order_id'], known.get(item['order_id'], {})
            when = tr('{0} 签收', row['delivered_date']) if row.get('delivered_date') else tr('{0} 下单', row['order_date']) if row else ''
            way = tr({'cancel': '取消并退款', 'direct': '直接退款'}.get(item.get('route'), '要审核'))
            st.toggle(f"{oid}　{cards.names(row)[0]}　{cards.money(item['amount'])}　:gray[{when} · {way}]", key=f'{key}_order_{oid}')
        if not short:
            inside = sum(map(ticked, hidden))
            more = tr('显示其余 {0} 笔（已勾 {1} 笔）', len(hidden), inside) if inside else tr('显示其余 {0} 笔', len(hidden))
            if st.button(tr('收起来') if opened else more, key=key + '_more', type='tertiary'):
                st.session_state[key + '_all'] = not opened
                st.rerun()
        chosen = [item for item in whole if ticked(item)]
        total = sum(float(i['amount']) for i in chosen)
        st.caption(tr('已选 {0} 笔，合计 {1}。点按钮后才会办理。', len(chosen), cards.money(total)) if chosen else tr('选好后再提交，不选就什么都不会发生。'))
        place = st.empty()
        with st.container(horizontal=True):
            if st.button(tr('申请退款'), key=key + '_confirm', type='primary', disabled=not chosen):
                decide(entry, 'confirm', place, order_ids=[i['order_id'] for i in chosen])
            if st.button(tr('先不退了'), key=key + '_cancel', type='tertiary'):
                decide(entry, 'cancel', place)


def show_slip(entry, stamped):
    kind, status, key = entry['kind'], entry['status'], f"{user_id}_{session_id}_{entry['slip_id']}"
    way = entry.get('route', kind)
    with st.container(key='slip_' + key):
        if kind == 'choose':
            if status == 'open':
                choose_orders(entry, key)
            elif status == 'cancelled':
                st.caption(tr('没有选择要退的订单。'))
            return
        note = tr(OPEN[way] if status == 'open' else DONE[way] if status == 'done' else (entry['result'] or {}).get('reason') or '没有办理。')
        draw(cards.slip(entry, known.get(entry['order_id']), note, stamped == entry['request_id']))
        if status != 'open':
            return
        method = st.pills(tr('付款方式'), list(PAYMENT_METHODS), format_func=lambda v: tr(PAYMENT_METHODS[v]), key=key + '_method') if kind == 'payment' else None
        place = st.empty()
        with st.container(horizontal=True):
            if st.button(tr(CONFIRM[way]), key=key + '_confirm', type='primary', disabled=kind == 'payment' and not method, help=tr('先选择付款方式') if kind == 'payment' and not method else None):
                decide(entry, 'confirm', place, **({'method': method} if method else {}))
            if st.button(tr('不办了'), key=key + '_cancel', type='tertiary'):
                decide(entry, 'cancel', place)


def seconds(ms):
    return f'{ms / 1000:.2f} s' if ms < 10000 else f'{ms / 1000:.1f} s'


def brief(step):
    """一步做了什么，用查询内容或任务说明概括。"""
    data = step['input']
    return '；'.join(map(str, data.get('queries') or data.get('categories') or data.get('order_ids') or [])) or data.get('query') or data.get('task') or data.get('reason') or ''


def show_process(turn, key):
    """一条回复是怎么来的：谁做了什么、真实耗时和用量。原始记录只在开发者视图出现。"""
    box = st.expander(tr('处理过程'), key='process_' + key, on_change='rerun')
    if not box.open:
        return
    with box:
        metrics = svc.request_metrics(user_id, session_id, turn['request_id'])
        totals, spans = metrics['totals'], sorted((s for s in metrics['spans'] if s['operation'] != 'invoke_workflow'), key=lambda s: s['offset_ms'])
        draw(tag('div', *(tag('div', tag('b', esc(value)), tag('span', say(name))) for value, name in [(seconds(totals['duration_ms']), '总耗时'), (totals['model_calls'], '次模型调用'),
            (f"{totals['input_tokens'] + totals['output_tokens']:,}", 'token')]), cls='stats'))
        steps = turn.get('steps') or []
        if steps:
            draw(tag('ul', *(tag('li', tag('span', art.icon(progress.PICTURES.get(s['tool'], 'parcel'), 22), cls='pic'),
                tag('div', tag('b', esc(progress.label(s['tool']))), s['agent'] in EXPERTS and tag('i', esc(progress.label(s['agent']))),
                    tag('span', esc(brief(s))) + ('' if s['ok'] else tag('em', esc(s['output'][:120]))))) for s in steps), cls='did'))
        if spans:
            end = max(s['offset_ms'] + s['duration_ms'] for s in spans) or 1
            rows = ''
            for index, span in enumerate(spans):
                model = span['operation'] == 'chat'
                extra = tr('模型 · 输入 {0}，输出 {1}', span['input_tokens'], span['output_tokens']) + (tr(' · 重试 {0} 次', span['retries']) if span['retries'] else '') if model else ''
                place = f"left:{span['offset_ms'] / end * 100:.1f}%;width:{max(.4, span['duration_ms'] / end * 100):.1f}%"
                name = span['agent'] if model else span['name']
                rows += tag('li', tag('span', art.icon(progress.PICTURES.get(name, 'parcel'), 22), cls='pic'), tag('span', esc(progress.label(name)), extra and tag('em', esc(extra))), tag('span', tag('i', style=f'{place};--i:{index}'), cls='bar'), tag('span', seconds(span['duration_ms']), cls='ms'), cls='model' if model else 'tool')
            draw(tag('ol', rows, cls='steps'))
            st.caption(tr('条形的左端是开始的时刻，重叠的部分在同时进行；会话标题在回复之后才做，不算在总耗时里。') + '\n\n' + tr('输入 {0} token（其中 {1} 来自缓存），输出 {2} token。', totals['input_tokens'], totals['cached_tokens'], totals['output_tokens']))
        if st.toggle(tr('开发者视图'), key='raw_' + key):
            if turn['status'] == 'completed' and not steps:
                st.caption(tr('这一轮没有调用工具：订单和相关资料在回答前已经读好，主管直接作答，所以 steps 是空的。'))
            st.json({**turn, 'spans': spans}, expanded=1)


def show_memory(notes):
    """这句话让记忆有了什么变化，由记忆 Agent 的实际结果生成。"""
    lines = []
    for note in notes:
        name, value = tr(NAMES.get(note['key']) or TRAITS[note['key']]), str(note['value']) if note['state'] == 'profile' else phrase(note['key'], note['value']) if note.get('value') else ''
        lines.append({'kept': tr('已记住：{0}，{1}', name, value), 'learned': tr('你说过 {2} 次，已转为长期记忆：{0}，{1}', name, value, note.get('count')), 'forgotten': tr('已忘记：{0}', name), 'profile': tr('已更新你的画像：{0}，{1}', name, value),
            'session': tr('只在这次会话里：{0}，{1}', name, value), 'watching': tr('先记在短期记忆：{0}，{1}（{2}/{3}）', name, value, note.get('count'), note.get('need'))}[note['state']])
    draw(tag('div', *(tag('span', art.icon('habit', 18), esc(line)) for line in lines), cls='noted'))


def speak(key, text):
    """助手说的话放在气泡里；运单和单子另外排在气泡下面。"""
    with st.container(key='say_' + key):
        st.markdown(text, unsafe_allow_html=True)


def show_turn(turn, newest, stamped):
    key = f"{user_id}_{session_id}_{turn['request_id']}"
    if turn['user']:
        with st.container(key='ask_' + key), st.chat_message('user', avatar=art.AVATARS['user']):
            st.text(turn['user'])
    with st.container(key=('newest_' if newest else 'reply_') + key), st.chat_message('assistant', avatar=art.AVATARS['helper']):
        if turn['status'] != 'completed':
            speak(key, tr(turn['reply'] or '这条还没处理完。') + (' ' + tr('已放弃。') if turn.get('abandoned') else ''))
            if turn.get('order_cards') and not turn.get('abandoned'):
                st.caption(tr('你的订单目前是这样，重试后会接着处理：'))
                draw(cards.manifest([known[o['order_id']] for o in turn['order_cards'] if o['order_id'] in known]))
            if not turn.get('abandoned'):
                place = st.empty()
                with st.container(horizontal=True):
                    if st.button(tr('重试'), key='retry_' + key, type='primary'):
                        act(lambda: progress.follow(lambda listener: svc.retry(user_id, session_id, turn['request_id'], speaking(), listener), place))
                    if turn.get('retryable') and st.button(tr('放弃'), key='abandon_' + key, type='tertiary'):
                        act(lambda: svc.abandon(user_id, session_id, turn['request_id']))
            if turn['status'] == 'failed':
                show_process(turn, key)
            return
        anchor = 'ref-' + turn['request_id'][:12]
        text, groups = cited(turn['reply'], turn.get('sources') or [], anchor)
        if turn.get('rounds'):
            draw(progress.Route.of(turn).markup())
        if text:
            speak(key, text)
        # 已经有单子的订单不再重复出运单。
        slipped = {s['order_id'] for s in turn['slips']}
        for markup in cards.orders([{**o, 'product': known.get(o['order_id'], {}).get('product')} for o in turn.get('order_cards') or [] if o['order_id'] not in slipped], newest):
            draw(markup)
        for entry in turn['slips']:
            show_slip(entry, stamped)
        references(groups, key, svc.knowledge, anchor, turn.get('looked') or ())
        if turn['memory']:
            show_memory(turn['memory'])
        show_process(turn, key)


try:
    turns = svc.snapshot(user_id, session_id)['turns']
except (ValueError, RuntimeError) as exc:
    st.error(explain(exc))
    st.stop()



def next_line():
    """客户下一句最可能说什么：主控随回复猜的；还没聊过或这次没猜，就问他在路上的那笔。"""
    if turns and (guess := turns[-1].get('suggestions')):
        return guess[0]
    moving = max((o for o in known.values() if o['order_status'] == 'shipped'), key=lambda o: o['shipped_date'] or '', default=None)
    return tr('{0} 的物流到哪了', moving['order_id']) if moving else tr('我的快递到哪了？')


# 正在回答时不留上一轮的猜测，客户可能就是照它发的
line = '' if st.session_state.get('ask') or st.session_state.get('pending_prompt') else next_line()
prompt = st.chat_input(line, key='ask', max_chars=2000) or st.session_state.pop('pending_prompt', None)
with st.container(key='nextline'):
    nextline({'text': line, 'label': tr('填入'), 'hint': tr('把这句填进输入框：{0}')}, key='support_nextline')
hero = st.empty()  # 固定占位：开始处理时立即清掉示例问题，不留旧按钮
if not turns and not prompt:
    with hero.container():
        home.show(svc, user_id, session_id, known)
limit_key = f'shown_{user_id}_{session_id}'
shown = st.session_state.get(limit_key, PAGE_SIZE)
if len(turns) > shown and st.button(tr('显示更早的 {0} 轮', min(PAGE_SIZE, len(turns) - shown)), key='earlier', type='tertiary'):
    st.session_state[limit_key] = shown + PAGE_SIZE
    st.rerun()
if shown > PAGE_SIZE and len(turns) > PAGE_SIZE and st.button(tr('收起更早的对话'), key='fewer', type='tertiary'):
    st.session_state[limit_key] = PAGE_SIZE
    st.rerun()
if (turns or prompt) and len(turns) <= shown and (words := home.opening(svc, user_id, session_id)):
    with st.container(key='reply_opening'), st.chat_message('assistant', avatar=art.AVATARS['helper']):
        speak('opening', words)
stamped = st.session_state.pop('stamped', None)
for turn in turns[-shown:]:
    show_turn(turn, turn is turns[-1] and not prompt, stamped)
notice = st.session_state.pop('notice', None)
if notice:
    st.warning(notice)
if prompt:
    with st.container(key='ask_sending'), st.chat_message('user', avatar=art.AVATARS['user']):
        st.text(prompt)
    with st.container(key='newest_sending'), st.chat_message('assistant', avatar=art.AVATARS['helper']):
        place = st.empty()
    act(lambda: progress.follow(lambda listener: svc.chat(user_id, session_id, prompt, request_id=uuid4().hex, language=speaking(), listener=listener), place))
