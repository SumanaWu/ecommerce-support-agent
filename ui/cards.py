"""订单的三种呈现：运单（查询结果）、清单（四笔以上）、小票（付款与退款）。"""
from src.payment_methods import PAYMENT_METHODS
from src.receipts import CANCELLED, LABELS, REFUND
from ui.art import barcode, category_of, icon
from ui.context import esc, say, tag
from ui.i18n import english

STAGES = [('placed', '已下单'), ('shipped', '运输中'), ('delivered', '已签收')]
STAMPS = {('payment', 'completed'): '已付款', ('refund', 'completed'): '已登记', ('payment', 'cancelled'): '已取消', ('refund', 'cancelled'): '已取消',
    ('payment', 'rejected'): '未办理', ('refund', 'rejected'): '未办理'}


def money(value):
    return f'{float(value):.2f}'


def names(item):
    """中文界面先写品类中文名，订单里的原名放在旁边。"""
    local = '' if english() else category_of(item)
    return (local, item) if local and local != item else (item, '')


def track(status):
    """物流轨迹只画到系统里真实记录的状态。"""
    if status == 'cancelled':
        return tag('p', say('订单已取消'), cls='wb-off')
    at = next((i for i, (name, _) in enumerate(STAGES) if name == status), None)
    if at is None:
        return ''
    van = icon('parcel', 24).replace('class="icon"', 'class="icon van"') if status == 'shipped' else ''
    return tag('ol', *(tag('li', say(label), van if i == at else '', cls=('now moving' if van else 'now') if i == at else 'done' if i < at else '') for i, (_, label) in enumerate(STAGES)), cls='track')


def facts(row):
    """轨迹之外的事实，按客户关心的顺序排列。"""
    items = []
    if row.get('payment_status'):
        value = say(LABELS.get(row['payment_status'], row['payment_status']))
        if row.get('method') and row['payment_status'] == 'paid':
            value += ' · ' + say(PAYMENT_METHODS.get(row['method'], row['method']))
        items.append(('付款', value, ''))
    if float(row.get('refundable_amount') or 0) > 0:
        items.append(('可退金额', money(row['refundable_amount']), ''))
    if row.get('refund_status') not in {None, 'none'}:
        items.append(('退款进度', say(REFUND.get(row['refund_status'], row['refund_status'])), ''))
    if row.get('error') or row.get('reason'):
        items.append(('说明', say(row.get('error') or row['reason']), 'wide'))
    return tag('dl', *(tag('div', tag('dt', say(name)), tag('dd', value), cls=kind) for name, value, kind in items), cls='wb-facts') if items else ''


def waybill(row, known, fresh=False):
    """一笔订单的运单。known 是订单的商品名和下单日期，查询结果缺少时用来补全。"""
    item, date = row.get('item') or known.get('item', ''), row.get('order_date') or known.get('order_date', '')
    title, original = names(item)
    under = ' · '.join(x for x in (esc(original), date and say('{0} 下单', date)) if x)
    goods = tag('div', icon(item, 44), tag('div', tag('b', esc(title)), tag('span', under)), cls='wb-goods') if item else ''
    total = tag('div', tag('small', say('金额')), tag('div', money(row['amount']), cls='wb-money')) if row.get('amount') is not None else ''
    stub = tag('div', tag('div', tag('small', say('订单')), tag('div', esc(row['order_id']), cls='wb-no')), total, barcode(row['order_id']), cls='wb-stub')
    return tag('article', tag('div', goods, track(row.get('order_status')), facts(row), cls='wb-main'), stub, cls='waybill fresh' if fresh else 'waybill', data_order=row['order_id'])


def manifest(rows, known):
    """四笔以上合成一张清单，避免连续堆叠运单。"""
    priced, body = any(r.get('amount') is not None or r.get('refundable_amount') is not None for r in rows), []
    for row in rows:
        item = row.get('item') or known.get(row['order_id'], {}).get('item', '')
        lines = [say(LABELS.get(row[k], row[k])) for k in ('order_status', 'payment_status') if row.get(k)]
        if row.get('refund_status') not in {None, 'none'}:
            lines.append(say('退款进度') + ' · ' + say(REFUND.get(row['refund_status'], row['refund_status'])))
        if row.get('error') or row.get('reason'):
            lines.append(say(row.get('error') or row['reason']))
        value = row.get('amount') if row.get('amount') is not None else row.get('refundable_amount')
        body.append(tag('tr', tag('td', esc(row['order_id']), cls='no'), tag('td', tag('div', icon(item, 28), tag('span', esc(names(item)[0])), cls='goods')),
            tag('td', *lines[:1], *(tag('em', line) for line in lines[1:])), tag('td', money(value) if value is not None else '', cls='money') if priced else ''))
    head = tag('tr', *(tag('th', say(h)) for h in ['订单', '商品', '状态'] + ['金额'] * priced))
    return tag('div', tag('table', tag('thead', head), tag('tbody', *body)), cls='manifest')


def orders(rows, known, fresh=False):
    if len(rows) > 3:
        return [manifest(rows, known)]
    return [waybill(row, known.get(row['order_id'], {}), fresh) for row in rows]


def slip(kind, order_id=None, item='', amount=None, status='', method=None, note='', fresh=False):
    """付款单或退款申请单的票面；按钮由页面放在票面下方。note 是已翻译的说明。"""
    head = tag('div', tag('h4', say('付款单' if kind == 'payment' else '退款申请单')),
        order_id and tag('div', tag('small', say('订单')), tag('div', esc(order_id), cls='slip-no')), cls='slip-head')
    goods = tag('div', icon(item, 34), tag('span', esc(names(item)[0])), cls='slip-goods') if item else ''
    total = tag('div', tag('span', say('应付金额' if kind == 'payment' else '退款金额')), tag('b', money(amount)), cls='slip-sum') if amount is not None else ''
    paid_by = tag('div', tag('span', say('付款方式')), tag('span', say(PAYMENT_METHODS.get(method, method))), cls='slip-row') if method else ''
    face = tag('div', head, goods, total, paid_by, note and tag('div', esc(note), cls='slip-state'), cls='slip wait' if status == 'waiting' else 'slip',
        data_order=order_id or '', data_kind=kind, data_status=status)
    mark = STAMPS.get((kind, status))
    if not mark:
        return face
    look = 'stamp' + ('' if status == 'completed' else ' off') + (' drop' if fresh else '')
    return face + tag('div', say(mark), tag('small', esc(order_id)), cls=look)


def cancelled(fact):
    return fact.get('error') == CANCELLED
