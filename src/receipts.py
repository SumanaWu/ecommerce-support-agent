"""把任务结果整理成客户看到的回复。金额、状态和办理结论只取自程序结果。"""
import re

from src.capabilities import CAPABILITIES
from src.dialogue import GENERAL_NOTE, checked_reply, response_language
from src.llm import sum_usage
from src.payment_methods import PAYMENT_METHODS

LABELS = {'placed': '已下单，尚未发货', 'shipped': '已发货，运输中', 'delivered': '已签收', 'cancelled': '已取消',
    'pending': '待付款', 'paid': '已付款', 'refunded': '已退款'}
REFUND = {'none': '无申请', 'requested': '申请已记录', 'approved': '已批准', 'completed': '已完成'}
FIELDS = {'item': '商品', 'order_date': '下单日期', 'order_status': '订单状态', 'payment_status': '支付状态', 'amount': '金额',
    'refundable_amount': '可退金额', 'refund_status': '退款状态', 'reason': '说明', 'error': '未办理', '支付': '支付办理', '退款申请': '退款办理'}
CANCELLED, DEPENDENCY = '用户取消，未办理', '前一项没有成功，这一项未执行'
EN = {'已下单，尚未发货': 'Placed, not shipped yet', '已发货，运输中': 'Shipped, in transit', '已签收': 'Delivered', '已取消': 'Cancelled',
    '待付款': 'Awaiting payment', '已付款': 'Paid', '已退款': 'Refunded', '无申请': 'None', '申请已记录': 'Request recorded', '已批准': 'Approved', '已完成': 'Completed',
    '商品': 'Item', '下单日期': 'Order date', '订单状态': 'Order status', '支付状态': 'Payment status', '金额': 'Amount', '可退金额': 'Refundable amount',
    '退款状态': 'Refund status', '说明': 'Note', '未办理': 'Not processed', '支付办理': 'Payment', '退款办理': 'Refund', '支付方式': 'Payment method', '记录方式': 'Recorded method',
    '符合退款条件': 'Eligible for a refund', '已完成退款，无需重复申请': 'Already refunded, no new request needed', '已有退款申请，正在处理中': 'A refund request is already in progress',
    '订单尚未付款': 'The order has not been paid', '没有可退余额': 'No refundable balance', '仅已付款的已下单或已签收订单可申请退款': 'Only paid orders that are placed or delivered can be refunded',
    '订单不存在或无权访问': 'Order not found or not accessible', '未找到支付记录': 'No payment record found', '已付款，无需再次支付': 'Already paid, no further payment needed',
    '已退款，不能再次支付': 'Already refunded, cannot be paid again', '订单不符合支付条件': 'The order cannot be paid', CANCELLED: 'Cancelled by you, not processed',
    '条件未满足，未执行': 'Condition not met, not processed', '缺少判断依据，未执行': 'Not enough information to decide, not processed', DEPENDENCY: 'Skipped because an earlier step did not succeed',
    '前置订单查询失败，未执行': 'Skipped because the order lookup failed', '上游没有符合条件的订单': 'No orders matched the condition',
    '已准备，等待确认，尚未执行': 'Prepared, waiting for your confirmation', '支付已完成': 'Payment completed', '退款申请已记录，尚不代表到账': 'Refund request recorded; the money has not arrived yet',
    '符合退款条件，已准备申请，等待确认，尚未执行': 'Eligible; request prepared, waiting for your confirmation',
    '银行卡 / Card': 'Card', 'Visa卡': 'Visa', '支付宝': 'Alipay', '微信支付': 'WeChat Pay',
    '订单号': 'Order number', '付款状态': 'Payment status', '付款方式': 'Payment method', '退款进度': 'Refund progress', '现在能申请退款': 'Can request a refund now', '能': 'Yes', '不能': 'No',
    '没有申请过': 'Never requested', '申请已登记，处理中，尚不代表到账': 'Request recorded and in progress; the money has not arrived yet',
    '订单结果': 'Order results', '订单': 'Order', '详情': 'Details', '政策说明': 'System help', '综合说明': 'Explanation', '联网资料': 'Web results', '建议': 'Advice',
    '联网资料已获取，见来源。': 'Web results retrieved; see the sources.', '本次未能获取最新资料，请稍后重试。': 'Live results are unavailable right now. Please try again later.',
    '平台资料库暂时连接不上，这部分没有查到。请确认本地 Qdrant 已启动，稍后重试。': 'The document library is unavailable, so this part was not checked. Please make sure local Qdrant is running and retry.'}


def readable(row, english=False):
    """交给模型的订单事实：内部状态码换成可读说法，并与回复语言一致，避免英文回答里夹中文。"""
    if not isinstance(row, dict) or 'order_id' not in row:
        return row
    labels = {'item': '商品', 'order_date': '下单日期', 'order_status': '订单状态', 'payment_status': '付款状态', 'amount': '金额', 'refundable_amount': '可退金额',
        'refund_status': '退款进度', 'method': '付款方式', 'eligible': '现在能申请退款', 'reason': '说明', 'error': '说明'}
    result = {'订单号': row['order_id']}
    for key, label in labels.items():
        value = row.get(key)
        if value is None or value == '':
            continue
        result[label] = (format(float(value), '.2f') if key in {'amount', 'refundable_amount'} else {'none': '没有申请过', 'requested': '申请已登记，处理中，尚不代表到账'}.get(value, REFUND.get(value, value)) if key == 'refund_status'
            else PAYMENT_METHODS.get(value, value) if key == 'method' else ('能' if value else '不能') if key == 'eligible' else LABELS.get(value, value))
    return {EN.get(k, k): EN.get(v, v) if isinstance(v, str) else v for k, v in result.items()} if english else result


def facts_for(result, oid):
    return next((r for r in result.get('facts', []) if r.get('order_id') == oid), {})


def matches(condition, row, result):
    value = result.get('status') if condition['field'] == 'status' else row.get(condition['field'])
    if value is None:
        return None
    other, op = condition['value'], condition['operator']
    if op == 'eq':
        return value == other
    if op == 'ne':
        return value != other
    if not isinstance(other, list):
        raise ValueError('集合条件必须使用列表')
    return value in other if op == 'in' else value not in other


def order_table(orders, tasks, say):
    """单个订单用列表，四个以上用表格，避免长回复。"""
    rendered = []
    for oid, row in orders.items():
        refund_context = any(t['operation'].startswith('refund.') and any(f.get('order_id') == oid for f in t.get('facts', [])) for t in tasks) and not any(
            t['operation'] == 'order.details' and oid in t['targets'] and '详情' in t['source_text'] for t in tasks)
        details = []
        for key, label in FIELDS.items():
            if key not in row or (refund_context and key in {'order_date', 'amount'}):
                continue
            value = format(float(row[key]), '.2f') if key in {'amount', 'refundable_amount'} else REFUND.get(row[key], str(row[key])) if key == 'refund_status' else LABELS.get(str(row[key]), str(row[key]))
            details.append(f'{say(label)}{say.colon}{say(value)}')
        if row.get('method') and not refund_context:
            label = '支付方式' if row.get('payment_status') == 'paid' or '支付' in row else '记录方式'
            details.append(f"{say(label)}{say.colon}{say(PAYMENT_METHODS.get(row['method'], row['method']))}")
        rendered.append((oid, details))
    if len(rendered) < 4:
        return [f"**{say('订单')} {oid}**\n\n" + '\n'.join('- ' + d for d in details) for oid, details in rendered]
    return [f"| {say('订单')} | {say('详情')} |\n| --- | --- |\n" + '\n'.join(
        f'| **{oid}** | ' + say.semicolon.join(d.replace('|', '\\|').replace('\n', ' ') for d in details) + ' |' for oid, details in rendered)]


class Speaker:
    """回执语言。未收录的句子保持原文，不猜测翻译。"""

    def __init__(self, english):
        self.english, self.colon, self.semicolon = english, ': ' if english else '：', '; ' if english else '；'

    def __call__(self, text):
        if not self.english or not isinstance(text, str):
            return text
        return EN.get(text) or '; '.join(re.sub(r'^订单 (\d+)：(.*)$', lambda m: f'Order {m[1]}: {EN.get(m[2], m[2])}', part) for part in text.split('；'))


def response(state):
    say = Speaker(response_language(state.get('message', ''), state.get('profile')) == 'en' if state.get('message') else False)
    tasks, trace, sources, sections, agents, order_results, suggestions, orders = [], [], [], [], [], [], [], {}
    plan, results = state['plan'], state['results']
    usage = sum_usage(state.get('usage'), state.get('memory_usage'))

    def add(title, text):
        sections.append((title, str(text)))

    if plan.get('cannot'):
        add('', ('These cannot be done here: ' + ', '.join(plan['cannot']) + '. If you need someone to follow up, ask me to create a support ticket.') if say.english
            else '这些事目前不能在这里办理：' + '、'.join(plan['cannot']) + '。需要有人跟进时，可以说“帮我转人工”。')

    for task in plan['tasks']:
        result = results.get(task['task_id'], {'status': 'pending', 'facts': [], 'trace': []})
        operation, agent = task['operation'], CAPABILITIES[task['operation']].agent
        if result.get('trace') and agent not in agents:
            agents.append(agent)
        tasks.append({**task, **result, 'agent': agent})
        trace.extend(result.get('trace', []))
        usage = sum_usage(usage, result.get('usage'))
        sources.extend(result.get('sources', []))
        suggestions.extend(result.get('suggestions', []))
        readers = [o for o in plan['tasks'] if o['operation'] == 'answer.explain' and task['task_id'] in o['depends_on']]
        if operation == 'knowledge.search':
            # 资料由综合说明呈现；综合成功但这份资料没查到时，单独说明原因。
            if result.get('reason') and any(results.get(o['task_id'], {}).get('status') == 'succeeded' for o in readers):
                add('', say(result['reason']))
            continue
        explained = operation in {'faq.policies', 'search.web'} and any(results.get(o['task_id'], {}).get('answer') and results[o['task_id']]['status'] == 'succeeded' for o in readers)
        if result.get('answer') and not explained:
            add({'faq.policies': '政策说明', 'answer.explain': '综合说明', 'advisor.consult': '建议'}.get(operation, '联网资料'), result['answer'])
        for oid in result.get('excluded', []):
            row = orders.setdefault(oid, {})
            for dep in task['depends_on']:
                row.update({k: v for k, v in facts_for(results[dep], oid).items() if k not in {'status', 'order_id'}})
            checks = [matches(c, facts_for(results[c['task']], oid), results[c['task']]) for c in task['conditions']]
            if operation == 'payment.prepare' and row.get('payment_status') in {'paid', 'refunded'}:
                row['reason'] = '已付款，无需再次支付' if row['payment_status'] == 'paid' else '已退款，不能再次支付'
            else:
                row['reason'] = '缺少判断依据，未执行' if any(x is None for x in checks) else '条件未满足，未执行'
        if result.get('reason') and not result.get('excluded'):
            add('', task['source_text'] + say.colon + say(result['reason']))
        for row in result.get('facts', []):
            paid = next((a for a in state['actions'] if a['type'] == 'payment' and a['status'] == 'completed' and a['order_id'] == row.get('order_id')), None)
            if paid and 'payment_status' in row:
                row = {**row, 'payment_status': 'paid', 'method': paid['parameters']['method']}
            if operation.startswith('refund.') and row.get('order_id'):
                order_results.append(refund_result(task, row, state['actions']))
            if row.get('sources') is not None:
                sources.extend(row['sources'])
                if not result.get('answer') and not explained:
                    add('联网资料', say(row.get('error') or '联网资料已获取，见来源。'))
            elif row.get('message'):
                add('', f"Support ticket #{row['ticket_id']} has been recorded locally. No human notification channel is connected yet, so this does not mean a person has picked it up." if say.english and row.get('ticket_id') else row['message'])
            elif 'order_id' in row:
                orders.setdefault(row['order_id'], {}).update({k: v for k, v in row.items() if k not in {'status', 'order_id'}})
            elif not result.get('answer') and not explained:
                sections.extend(('', str(v)) for v in row.values())
    apply_actions(orders, state['actions'])
    if orders:
        blocks = order_table(orders, tasks, say)
        sections.append(('订单结果', '\n\n'.join(blocks)))
    # 只有一段内容时不加标题，直接回答。body 是不含订单结果的正文，界面用 order_cards 单独呈现订单。
    def join(items):
        titled = sum(bool(title) for title, _ in items) > 1
        return '\n\n'.join(dict.fromkeys((f'### {say(title)}\n\n' if title and titled else '') + text for title, text in items))
    body = join([item for item in sections if item[0] != '订单结果'])
    queried = {f.get('order_id') for t in tasks if CAPABILITIES[t['operation']].intent == 'query' for f in t.get('facts', [])}
    cards = [{'order_id': oid, 'queried': oid in queried, **{k: v for k, v in row.items() if not k.startswith('customer')}} for oid, row in orders.items()]
    current = next((a for a in state['actions'] if a['status'] == 'pending'), None)
    status = 'awaiting_selection' if any(i['type'] == 'orders' for i in state['inputs']) else 'awaiting_payment_method' if state['inputs'] else 'awaiting_confirmation' if current else 'completed'
    unique = list({(s.get('id') or s.get('url')): s for s in sources}.values())
    return {'status': status, 'reply': join(sections) or checked_reply(plan.get('answer', '')) + (GENERAL_NOTE[say.english] if plan.get('general') else ''), 'body': body, 'order_cards': cards,
        'agent': 'collaboration' if len(agents) > 1 else (agents[0] if agents and agents[0] != 'search' else 'assistant'),
        'agents': agents, 'tasks': tasks, 'trace': trace, 'sources': unique, 'actions': state['actions'], 'suggestions': list(dict.fromkeys(suggestions))[:3],
        'current_action': current if not state['inputs'] else None, 'pending_inputs': state['inputs'], 'order_results': order_results, 'usage': usage}


def refund_result(task, row, actions):
    action = next((a for a in actions if a['task_id'] == task['task_id'] and a['order_id'] == row['order_id']), None)
    item = {'task_id': task['task_id'], 'order_id': row['order_id'], 'reason': row.get('reason', row.get('error', '')), 'reason_code': row.get('reason_code'),
        'stage': '准备失败' if row.get('reason_code') == 'PREPARATION_FAILED' else '符合条件' if row.get('eligible') else '不符合条件'}
    if action:
        item.update(action_id=action['action_id'], amount=action['amount'],
            stage={'pending': '待确认', 'completed': '已提交申请', 'cancelled': '用户取消', 'rejected': '未办理'}[action['status']])
        if (action.get('result') or {}).get('reason'):
            item.update(reason=action['result']['reason'], reason_code=action['result'].get('reason_code'))
    return item


def apply_actions(orders, actions):
    """资金动作的状态覆盖查询时的旧事实。"""
    for action in actions:
        row, payment = orders.setdefault(action['order_id'], {}), action['type'] == 'payment'
        kind = '支付' if payment else '退款申请'
        row[kind] = {'pending': '已准备，等待确认，尚未执行', 'completed': '支付已完成' if payment else '退款申请已记录，尚不代表到账',
            'cancelled': CANCELLED, 'rejected': (action.get('result') or {}).get('reason', '未办理')}[action['status']]
        if payment:
            row['method'] = action['parameters']['method']
        elif action['status'] == 'pending':
            row[kind] = '符合退款条件，已准备申请，等待确认，尚未执行'
            row.pop('refund_status', None)
        row.pop('reason', None)
        if action['status'] == 'cancelled' and row.get('error') == CANCELLED:
            row.pop('error')
        if action['status'] == 'completed':
            row.update(payment_status='paid') if payment else row.update(refund_status='requested')
