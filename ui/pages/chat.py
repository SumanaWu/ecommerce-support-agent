"""对话页：回复、运单、单子、引用来源和处理过程。"""
from uuid import uuid4

import streamlit as st

from src.agents.desk import TOOLS
from src.agents.team import EXPERTS
from src.customers import TRAITS
from src.errors import classify
from src.payment_methods import PAYMENT_METHODS
from src.preferences import NAMES
from ui import art, cards, progress
from ui.citations import cited, references
from ui.context import current, draw, esc, say, tag
from ui.i18n import phrase, speaking, tr

PAGE_SIZE, CHOICES_SHOWN = 10, 6
PICTURES = {'lead': 'advice', 'clerk': 'slip', 'memory': 'habit', 'title': 'habit', **{name: 'advice' for name in EXPERTS}, **{name: tool.picture for name, tool in TOOLS.items()}}
CONFIRM = {'payment': '确认付款', 'refund': '确认退款', 'ticket': '登记工单'}
OPEN = {'payment': '还没有付款，请核对后确认。', 'refund': '还没有提交申请，请核对后确认。', 'ticket': '点一下才会登记。只记录在本地，没有真人实时接单。'}
DONE = {'payment': '付款已记录在本地订单。', 'refund': '申请已登记，尚不代表到账。', 'ticket': '已登记在本地，没有真人实时接单。'}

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


def choose_orders(entry, key):
    """退款选单：只列能退的订单，勾好后一起申请。"""
    with st.container(key='pick_' + key):
        st.markdown('**' + tr('要退哪几笔？') + '**')
        chosen, whole = [], entry['candidates']
        # 最近的在前；太多时先列几笔，其余点开再看。
        visible = whole if st.session_state.get(key + '_all') or len(whole) <= CHOICES_SHOWN + 1 else whole[:CHOICES_SHOWN]
        for item in visible:
            oid, row = item['order_id'], known.get(item['order_id'], {})
            when = tr('{0} 签收', row['delivered_date']) if row.get('delivered_date') else tr('{0} 下单', row['order_date']) if row else ''
            if st.toggle(f"{oid}　{cards.names(row)[0]}　{cards.money(item['amount'])}　:gray[{when}]", key=f'{key}_order_{oid}'):
                chosen.append(item)
        if len(visible) < len(whole) and st.button(tr('显示其余 {0} 笔', len(whole) - len(visible)), key=key + '_more', type='tertiary'):
            st.session_state[key + '_all'] = True
            st.rerun()
        total = sum(float(i['amount']) for i in chosen)
        st.caption(tr('已选 {0} 笔，合计 {1}。点按钮后才会提交申请。', len(chosen), cards.money(total)) if chosen else tr('选好后再提交，不选就什么都不会发生。'))
        place = st.empty()
        with st.container(horizontal=True):
            if st.button(tr('申请退款'), key=key + '_confirm', type='primary', disabled=not chosen):
                decide(entry, 'confirm', place, order_ids=[i['order_id'] for i in chosen])
            if st.button(tr('先不退了'), key=key + '_cancel', type='tertiary'):
                decide(entry, 'cancel', place)


def show_slip(entry, stamped):
    kind, status, key = entry['kind'], entry['status'], f"{user_id}_{session_id}_{entry['slip_id']}"
    with st.container(key='slip_' + key):
        if kind == 'choose':
            if status == 'open':
                choose_orders(entry, key)
            elif status == 'cancelled':
                st.caption(tr('没有选择要退的订单。'))
            return
        note = tr(OPEN[kind] if status == 'open' else DONE[kind] if status == 'done' else (entry['result'] or {}).get('reason') or '没有办理。')
        draw(cards.slip(entry, known.get(entry['order_id']), note, stamped == entry['request_id']))
        if status != 'open':
            return
        method = st.pills(tr('付款方式'), list(PAYMENT_METHODS), format_func=lambda v: tr(PAYMENT_METHODS[v]), key=key + '_method') if kind == 'payment' else None
        place = st.empty()
        with st.container(horizontal=True):
            if st.button(tr(CONFIRM[kind]), key=key + '_confirm', type='primary', disabled=kind == 'payment' and not method, help=tr('先选择付款方式') if kind == 'payment' and not method else None):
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
            draw(tag('ul', *(tag('li', tag('span', art.icon(PICTURES.get(s['tool'], 'parcel'), 22), cls='pic'),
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
                rows += tag('li', tag('span', art.icon(PICTURES.get(name, 'parcel'), 22), cls='pic'), tag('span', esc(progress.label(name)), extra and tag('em', esc(extra))), tag('span', tag('i', style=f'{place};--i:{index}'), cls='bar'), tag('span', seconds(span['duration_ms']), cls='ms'), cls='model' if model else 'tool')
            draw(tag('ol', rows, cls='steps'))
            st.caption(tr('条形的左端是开始的时刻，重叠的部分在同时进行；会话标题在回复之后才做，不算在总耗时里。') + '\n\n' + tr('输入 {0} token（其中 {1} 来自缓存），输出 {2} token。', totals['input_tokens'], totals['cached_tokens'], totals['output_tokens']))
        if st.toggle(tr('开发者视图'), key='raw_' + key):
            st.json(steps, expanded=1)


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
            return
        anchor = 'ref-' + turn['request_id'][:12]
        text, groups = cited(turn['reply'], turn.get('sources') or [], anchor)
        if text:
            speak(key, text)
        # 已经有单子的订单不再重复出运单。
        slipped = {s['order_id'] for s in turn['slips']}
        for markup in cards.orders([{**o, 'product': known.get(o['order_id'], {}).get('product')} for o in turn.get('order_cards') or [] if o['order_id'] not in slipped], newest):
            draw(markup)
        for entry in turn['slips']:
            show_slip(entry, stamped)
        references(groups, key, svc.knowledge, anchor, turn.get('looked') or ())
        if newest and turn.get('suggestions'):
            with st.container(horizontal=True, key='next_' + key):
                for index, text in enumerate(turn['suggestions']):
                    if st.button(text, key=f'suggest_{key}_{index}'):
                        st.session_state['pending_prompt'] = text
                        st.rerun()
        if turn['memory']:
            show_memory(turn['memory'])
        show_process(turn, key)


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
    return [('parcel', 'green', '订单与物流', '不写订单号也能查', [tr('我的快递到哪了？'), tr('哪些订单还没付款？')]),
        ('book', 'blue', '商品与规则', '查资料库，附上原文出处', [product([('升降桌', '桌子能承多重？'), ('宠物食盆', '猫碗能放洗碗机吗？'), ('电饭煲', '煮饭的锅能干烧吗？')]), tr('几天内能退货？运费谁出？')]),
        ('advice', 'rose', '售后与选购', '专家边查边给建议', [tr('{0} 有问题，怎么处理？', received) if received else tr('商品有问题该怎么处理？'), tr('周末去露营，有什么能带的？')]),
        ('slip', 'orange', '付款与退款', '先出单子，你确认了才办', [tr('帮我付 {0} 这笔订单', unpaid) if unpaid else tr('我的订单都付清了吗？'), tr('能退的订单都帮我申请退款')]),
        ('web', 'blue', '资料里没有的', '联网补充，并注明来源', [tr('无线耳机一般能用几年？'), tr('冰箱一般选多大的？')]),
        ('habit', 'yellow', '习惯和多件事', '记住偏好，一句话办几件', [tr('以后回答尽量简短，先说结论'), tr('{0} 到哪了？{1} 能退吗？', shipped, received) if shipped and received else tr('列出我的订单，再说说怎么退货')])]


def welcome():
    with st.container(key='welcome'):
        draw(tag('div', tag('h1', say('今天想处理哪件事？')), tag('p', say('用平常说话的方式问就行，说得笼统也没关系。下面每句都可以直接点。')), cls='hello') + art.belt(say('传送带上的包裹')))
    groups = questions()
    for start in range(0, len(groups), 3):
        row = st.container(key=f'shelf_{start}')
        for column, index in zip(row.columns(3), range(start, start + 3)):
            picture, tone, title, hint, items = groups[index]
            with column, st.container(key=f'try_{index}', gap=None):
                draw(tag('div', tag('span', art.icon(picture, 32), cls='tile'), tag('div', tag('b', say(title)), tag('span', say(hint))), cls=f'shelf tone-{tone}'))
                for number, text in enumerate(items):
                    if st.button(text, key=f'start_{index}_{number}_{user_id}', width='stretch'):
                        st.session_state['pending_prompt'] = text
                        st.rerun()


try:
    turns = svc.snapshot(user_id, session_id)['turns']
except (ValueError, RuntimeError) as exc:
    st.error(explain(exc))
    st.stop()

prompt = st.chat_input(tr('输入问题，例如：1002 的物流到哪了'), max_chars=2000) or st.session_state.pop('pending_prompt', None)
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
    with st.container(key='newest_sending'), st.chat_message('assistant', avatar=art.AVATARS['helper']):
        place = st.empty()
    act(lambda: progress.follow(lambda listener: svc.chat(user_id, session_id, prompt, request_id=uuid4().hex, language=speaking(), listener=listener), place))
