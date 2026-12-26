"""对话页：回复、运单、小票确认、引用来源和处理过程。"""
import re
from uuid import uuid4

import streamlit as st

from src.errors import classify
from src.payment_methods import PAYMENT_METHODS
from src.planning import Task
from src.service import WAITING
from ui import art, cards, progress
from ui.context import SUPERSCRIPT, cited, current, draw, esc, say, tag
from ui.i18n import tr

PAGE_SIZE = 10
DEFAULT_REASON = Task.model_fields['reason'].default
PREPARE = {'payment.prepare': 'payment', 'refund.prepare': 'refund'}
STATES = {'pending': '还没轮到', 'selected': '已选单', 'succeeded': '完成', 'failed': '没查到', 'rejected': '没有办理', 'skipped': '跳过', 'cancelled': '你取消了',
    'awaiting_input': '等你选择', 'awaiting_confirmation': '等你确认'}
ROLES = {'planner': '理解需求', 'memory': '识别长期偏好', 'advisor': '顾问分析', 'assistant': '撰写说明'}
TOOLS = {'get_order_details': '读取订单', 'get_order_status': '读取订单状态', 'track_shipment': '读取物流', 'get_payment_status': '读取付款', 'check_refund_eligibility': '核对退款资格',
    'knowledge_search': '检索资料', 'browse_products': '浏览同类商品', 'search_web': '联网搜索', 'prepare': '准备办理', 'apply_input': '执行你的确认', 'get_policies': '读取系统帮助'}
PICTURES = {'planner': 'advice', 'memory': 'habit', 'advisor': 'advice', 'assistant': 'slip', 'knowledge_search': 'book', 'browse_products': 'book', 'search_web': 'web', 'get_policies': 'book',
    'prepare': 'slip', 'apply_input': 'slip', 'get_payment_status': 'slip', 'check_refund_eligibility': 'slip'}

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


def readable(turn):
    """正文与资料序号。订单结果由运单呈现，正文里不再重复。"""
    return cited(turn['body'] if turn.get('order_cards') and 'body' in turn else turn['reply'], turn.get('sources') or [])


def show_sources(turn, numbers, key):
    sources = sorted((s for s in turn.get('sources') or [] if s.get('id') or s.get('url')), key=lambda s: numbers.get(s.get('id'), 0))
    if not sources:
        return
    with st.container(horizontal=True, key='sources_' + key):
        for source in sources:
            if source.get('url'):
                st.markdown('[{0}]({1})'.format(source['title'].replace(']', ' '), source['url']))
                continue
            title = source['title']
            with st.popover(f"{str(numbers[source['id']]).translate(SUPERSCRIPT)} {title[:22] + '…' if len(title) > 23 else title}"):
                st.markdown(f'**{title}**')
                st.caption(' · '.join(dict.fromkeys(v for v in (source.get('doc_id'), source.get('location'), source.get('version')) if v and v != title)))
                # 弹窗已有标题；原文的一级标题去掉，小节标题降为粗体。
                body = re.sub(r'(?m)\A\s*# .*$', '', source.get('content', ''))
                st.markdown(re.sub(r'(?m)^#{1,4} (.+)$', r'**\1**', body))


def choose_orders(turn, key):
    """退款选单：能退的直接勾选，不能退的收起并写明原因。"""
    selection = turn['selection']
    key += '_' + selection.get('input_id', 'orders')
    eligible = [o for o in selection['candidates'] if o.get('eligible')]
    others = [o for o in selection['candidates'] if not o.get('eligible')]
    drafts = st.session_state.setdefault('draft_' + key, {})
    for oid in set(drafts) - {o['order_id'] for o in eligible}:
        drafts.pop(oid)
    with st.container(key='pick_' + key):
        st.markdown('**' + tr('选择要退款的订单' if eligible else '目前没有可以退款的订单') + '**')
        for order in eligible:
            oid = order['order_id']
            drafts[oid] = st.toggle(f"{oid} · {cards.names(order['item'])[0]} · {cards.money(order['refundable_amount'])}", value=drafts.get(oid, False), key=f'{key}_order_{oid}')
        if others:
            with st.expander(tr('另外 {0} 笔现在不能退，查看原因', len(others)), expanded=not eligible):
                for order in others:
                    st.markdown(f"**{order['order_id']}** · {cards.names(order['item'])[0]} · {tr(order.get('reason') or order.get('error', ''))}")
        chosen = [oid for oid, picked in drafts.items() if picked]
        with st.container(horizontal=True):
            for decision, text in [('submit', tr('准备所选订单退款')), ('cancel', tr('取消选单'))]:
                if st.button(text, key=key + decision, type='primary' if decision == 'submit' else 'tertiary', disabled=decision == 'submit' and not chosen):
                    operation = st.session_state.setdefault(key + decision + str(chosen), uuid4().hex)
                    act(lambda: svc.select_orders(user_id, session_id, turn['request_id'], operation, decision, chosen, selection.get('input_id')))
        st.caption(tr('已选 {0} 笔。这一步只准备申请，下一步逐笔确认。', len(chosen)))


def method_slip(turn, entry, key):
    """付款方式选择：选中后生成待确认的付款单，不会直接付款。"""
    order = entry['orders'][0]
    oid = order['order_id']
    draw(cards.slip('payment', oid, known.get(oid, {}).get('item', ''), order['amount'], 'choosing'))
    key += '_' + entry['input_id']
    method = st.selectbox(tr('付款方式'), list(PAYMENT_METHODS), index=None, format_func=lambda v: tr(PAYMENT_METHODS[v]), placeholder=tr('请选择付款方式'), key=key)
    if method is not None:
        operation = st.session_state.setdefault(f'{key}_submit_{method}', uuid4().hex)
        act(lambda: svc.select_payment_method(user_id, session_id, turn['request_id'], operation, 'submit', method, entry['input_id']))
    with st.container(horizontal=True):
        st.button(tr('确认付款'), key=key + '_confirm', type='primary', disabled=True, help=tr('先选择付款方式'))
        if st.button(tr('取消支付'), key=key + '_cancel', type='tertiary'):
            operation = st.session_state.setdefault(key + '_cancel_request', uuid4().hex)
            act(lambda: svc.select_payment_method(user_id, session_id, turn['request_id'], operation, 'cancel', input_id=entry['input_id']))


def action_slip(turn, action, stamped):
    oid, kind, active = action['order_id'], action['type'], turn.get('current_action')
    mine = bool(active and active['action_id'] == action['action_id'])
    note = {'completed': tr('付款已记录在本地订单。') if kind == 'payment' else tr('申请已登记，尚不代表到账。'), 'cancelled': tr('没有付款。') if kind == 'payment' else tr('没有提交申请。'),
        'rejected': tr((action.get('result') or {}).get('reason') or '这笔没有办理。')}.get(action['status'], tr('还没有执行，请核对后确认。') if mine else tr('等前面的操作完成后再确认。'))
    draw(cards.slip(kind, oid, known.get(oid, {}).get('item', ''), action['amount'], action['status'] if action['status'] != 'pending' or mine else 'waiting',
        action['parameters'].get('method') if kind == 'payment' else None, note, stamped == action['action_id']))
    if mine:
        with st.container(horizontal=True):
            for decision, text in [('confirm', tr('确认付款' if kind == 'payment' else '确认退款')), ('cancel', tr('取消本项'))]:
                key = f"{user_id}_{session_id}_{action['action_id']}_{decision}"
                if st.button(text, key=key, type='primary' if decision == 'confirm' else 'tertiary'):
                    operation = st.session_state.setdefault('op_' + key, uuid4().hex)
                    act(lambda: svc.resume(user_id, session_id, turn['request_id'], operation, action['action_id'], decision), action['action_id'])


def slips(turn, key, stamped):
    """按计划顺序逐单展示办理小票；同一笔从等待到完成始终在原位置。"""
    actions, inputs = turn.get('actions') or [], turn.get('pending_inputs') or []
    for task in turn.get('tasks') or []:
        kind, tid = PREPARE.get(task.get('operation')), task['task_id']
        if not kind:
            continue
        dropped = [f['order_id'] for f in task.get('facts', []) if f.get('order_id') and cards.cancelled(f)]
        waiting = task.get('targets', []) if task.get('status') == 'pending' else []
        entries = {e['orders'][0]['order_id']: e for e in inputs if e['type'] == 'method' and e['task_id'] == tid}
        done = {a['order_id']: a for a in actions if a['task_id'] == tid}
        order = [f['order_id'] for f in task.get('facts', []) if f.get('order_id')]
        for oid in sorted({*waiting, *entries, *done, *dropped}, key=lambda o: (order.index(o) if o in order else len(order), o)):
            with st.container(key=f'slip_{key}_{tid}_{oid}'):
                if oid in entries:
                    method_slip(turn, entries[oid], key)
                elif oid in done:
                    action_slip(turn, done[oid], stamped)
                elif oid in dropped:
                    fact = next(f for f in task['facts'] if f.get('order_id') == oid)
                    draw(cards.slip(kind, oid, known.get(oid, {}).get('item', ''), fact.get('amount'), 'cancelled', note=tr('没有付款。') if kind == 'payment' else tr('没有提交申请。')))
                else:
                    draw(cards.slip(kind, oid, known.get(oid, {}).get('item', ''), status='waiting', note=tr('等前面的操作完成后再核对。')))
        if task.get('status') == 'pending' and not waiting:
            with st.container(key=f'slip_{key}_{tid}'):
                draw(cards.slip(kind, status='waiting', note=tr('等前面的步骤确定订单。')))


def seconds(ms):
    return f'{ms / 1000:.2f} s' if ms < 10000 else f'{ms / 1000:.1f} s'


def show_process(turn, key):
    """一条回复是怎么来的：任务结论、真实耗时和用量。原始记录只在开发者视图出现。"""
    box = st.expander(tr('处理过程'), key='process_' + key, on_change='rerun')
    if not box.open:
        return
    with box:
        lines = []
        for task in turn.get('tasks') or []:
            targets = ' '.join(map(str, task.get('targets') or task.get('orders') or []))
            why = task.get('reason') if task['status'] in {'failed', 'skipped', 'rejected'} and task.get('reason') != DEFAULT_REASON else ''
            lines.append(f"- {progress.label(task['operation'])} {targets} · **{tr(STATES.get(task['status'], task['status']))}**" + (f' · {tr(why)}' if why else ''))
        st.markdown('\n'.join(lines))
        metrics = svc.request_metrics(user_id, session_id, turn['request_id'])
        spans, totals, base = [], metrics['totals'], 0
        for span in metrics['spans']:
            # 确认后继续执行会产生新的一段，时间线接在上一段后面。
            if span['operation'] == 'invoke_workflow':
                base += span['duration_ms']
            else:
                spans.append({**span, 'offset_ms': span['offset_ms'] + base})
        if spans:
            end = max(s['offset_ms'] + s['duration_ms'] for s in spans) or 1
            rows = ''
            for index, span in enumerate(spans):
                model = span['operation'] == 'chat'
                name = say(ROLES.get(span['agent'], span['agent']) if model else TOOLS.get(span['name'], span['name']))
                extra = tr('模型 · 输入 {0}，输出 {1}', span['input_tokens'], span['output_tokens']) + (tr(' · 重试 {0} 次', span['retries']) if span['retries'] else '') if model else ''
                place = f"left:{span['offset_ms'] / end * 100:.1f}%;width:{max(.4, span['duration_ms'] / end * 100):.1f}%"
                rows += tag('li', tag('span', art.icon(PICTURES.get(span['agent'] if model else span['name'], 'parcel'), 22), cls='pic'), tag('span', name, extra and tag('em', esc(extra))), tag('span', tag('i', style=f'{place};--i:{index}'), cls='bar'), tag('span', seconds(span['duration_ms']), cls='ms'), cls='model' if model else 'tool')
            draw(tag('div', *(tag('div', tag('b', esc(value)), tag('span', say(name))) for value, name in [(seconds(totals['duration_ms']), '总耗时'), (totals['model_calls'], '次模型调用'),
                (f"{totals['input_tokens'] + totals['output_tokens']:,}", 'token')]), cls='stats') + tag('ol', rows, cls='steps'))
            st.caption(tr('输入 {0} token（其中 {1} 来自缓存），输出 {2} token。', totals['input_tokens'], totals['cached_tokens'], totals['output_tokens']))
        if st.toggle(tr('开发者视图'), key='raw_' + key):
            st.json(turn.get('trace', []), expanded=1)


def speak(key, text):
    """助手说的话放在气泡里；运单和小票另外排在气泡下面。"""
    with st.container(key='say_' + key):
        st.markdown(text)


def show_turn(turn, newest, stamped):
    key = f"{user_id}_{session_id}_{turn['request_id']}"
    with st.container(key='ask_' + key), st.chat_message('user', avatar=art.AVATARS['user']):
        st.text(turn['user'])
    with st.container(key=('newest_' if newest else 'reply_') + key), st.chat_message('assistant', avatar=art.AVATARS['helper']):
        if turn['status'] == 'processing':
            speak(key, tr('这条请求还没处理完。'))
            if st.button(tr('继续处理'), key='retry_' + key, type='primary'):
                run(turn['user'], turn['request_id'])
            return
        if turn['status'] == 'failed' and 'retryable' in turn:
            speak(key, tr(turn['reply']) + (' ' + tr('已放弃。') if turn.get('abandoned') else ''))
            if turn['retryable']:
                with st.container(horizontal=True):
                    if st.button(tr('重试'), key='retry_' + key, type='primary'):
                        run(turn['user'], turn['request_id'])
                    if st.button(tr('放弃'), key='abandon_' + key, type='tertiary'):
                        act(lambda: svc.abandon(user_id, session_id, turn['request_id']))
            return
        text, numbers = readable(turn)
        slipped = {a['order_id'] for a in turn.get('actions') or []} | {o['order_id'] for e in turn.get('pending_inputs') or [] for o in e.get('orders', [])} | {
            f['order_id'] for t in turn.get('tasks') or [] if t.get('operation') in PREPARE for f in t.get('facts', []) if cards.cancelled(f)}
        rows = [c for c in turn.get('order_cards') or [] if c.get('queried') or c['order_id'] not in slipped]
        if text:
            speak(key, text)
        for markup in cards.orders(rows, known, newest):
            draw(markup)
        if turn['status'] == 'awaiting_selection':
            choose_orders(turn, key)
        slips(turn, key, stamped)
        show_sources(turn, numbers, key)
        if newest and turn['status'] == 'completed' and turn.get('suggestions'):
            with st.container(horizontal=True, key='next_' + key):
                for index, text in enumerate(turn['suggestions']):
                    if st.button(text, key=f'suggest_{key}_{index}'):
                        st.session_state['pending_prompt'] = text
                        st.rerun()
        notes = (turn.get('memory') or {}).get('notes')
        if notes and turn.get('tasks'):
            st.caption(' '.join(notes))
        show_process(turn, key)


def run(prompt, request_id=None):
    """发送一条消息；业务动作仍需在小票上确认。"""
    try:
        progress.follow(lambda listener: svc.chat(user_id, session_id, prompt, request_id=request_id or uuid4().hex, listener=listener))
    except Exception as exc:
        if isinstance(exc, ValueError):
            st.session_state['notice'] = explain(exc)
    st.rerun()


def questions():
    """按能力分组的示例，用这位客户的真实订单和资料库里的真实品类生成；每句都可以直接点。"""
    def order(match):
        return next((i for i, o in known.items() if match(o)), None)

    def product(wanted):
        """资料库换成别的商品时，改用库里已有的品类提问。"""
        named = next((text for name, text in wanted if name in catalog), None)
        return tr(named) if named else tr('{0}有哪些使用限制？', catalog[0]) if catalog else tr('有哪些商品可以看？')
    catalog = svc.catalog()
    shipped, unpaid = order(lambda o: o['order_status'] == 'shipped'), order(lambda o: o['payment_status'] == 'pending')
    received = order(lambda o: o['order_status'] == 'delivered' and o['payment_status'] == 'paid')
    return [('parcel', '订单与物流', '不写订单号也能查', [tr('我的快递到哪了？'), tr('哪些订单还没付款？')]),
        ('book', '商品与规则', '查资料库，附上原文出处', [product([('升降桌', '桌子能承多重？'), ('宠物食盆', '猫碗能放洗碗机吗？'), ('电饭煲', '煮饭的锅能干烧吗？')]), tr('几天内能退货？运费谁出？')]),
        ('advice', '售后与选购', '顾问边查边给建议', [tr('{0} 有问题，怎么处理？', received) if received else tr('商品有问题该怎么处理？'), tr('周末去露营，有什么能带的？')]),
        ('slip', '付款与退款', '先出单子，你确认了才办', [tr('帮我付 {0} 这笔订单', unpaid) if unpaid else tr('我的订单都付清了吗？'), tr('能退的订单都帮我申请退款')]),
        ('web', '资料里没有的', '联网补充，并注明来源', [tr('无线耳机一般能用几年？'), tr('冰箱一般选多大的？')]),
        ('habit', '习惯和多件事', '记住偏好，一句话办几件', [tr('以后回答尽量简短，先说结论'), tr('查 {0} 物流，看 {1} 能退吗', shipped, received) if shipped and received else tr('列出我的订单，再说说怎么退货')])]


def welcome():
    with st.container(key='welcome'):
        draw(tag('div', tag('h1', say('今天想处理哪件事？')), tag('p', say('用平常说话的方式问就行，说得笼统也没关系。下面每句都可以直接点。')), cls='hello') + art.belt(say('传送带上的包裹')))
    groups = questions()
    for start in range(0, len(groups), 3):
        row = st.container(key=f'shelf_{start}')
        for column, index in zip(row.columns(3), range(start, start + 3)):
            picture, title, hint, items = groups[index]
            with column, st.container(key=f'try_{index}', gap=None):
                draw(tag('div', art.icon(picture, 38), tag('div', tag('b', say(title)), tag('span', say(hint))), cls='shelf'))
                for number, text in enumerate(items):
                    if st.button(text, key=f'start_{index}_{number}_{user_id}', width='stretch'):
                        st.session_state['pending_prompt'] = text
                        st.rerun()


try:
    turns = svc.snapshot(user_id, session_id)['turns']
except (ValueError, RuntimeError) as exc:
    st.error(explain(exc))
    st.stop()

waiting = any(t['status'] in WAITING for t in turns)
prompt = st.chat_input(tr('先完成上面这一步，再继续提问') if waiting else tr('输入问题，例如：1002 的物流到哪了'), max_chars=2000, disabled=waiting)
prompt = prompt or (None if waiting else st.session_state.pop('pending_prompt', None))
hero = st.empty()  # 固定占位：开始处理时立即清掉示例问题，不留旧按钮
if not turns and not prompt:
    with hero.container():
        welcome()
limit_key = f'shown_{user_id}_{session_id}'
shown = st.session_state.get(limit_key, PAGE_SIZE)
if len(turns) > shown and st.button(tr('显示更早的 {0} 轮', min(PAGE_SIZE, len(turns) - shown)), key='earlier', type='tertiary'):
    st.session_state[limit_key] = shown + PAGE_SIZE
    st.rerun()
stamped = st.session_state.pop('stamped', None)
for turn in turns[-shown:]:
    show_turn(turn, turn is turns[-1] and not prompt, stamped)
notice = st.session_state.pop('notice', None)
if notice:
    st.warning(notice)
if prompt:
    with st.container(key='ask_sending'), st.chat_message('user', avatar=art.AVATARS['user']):
        st.text(prompt)
    run(prompt)
