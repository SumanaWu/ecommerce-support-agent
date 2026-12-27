"""订单的三种呈现：运单（查询结果）、清单（四笔以上）、小票（付款与退款）。"""
from src.payment_methods import PAYMENT_METHODS
from src.tools import AT_ONCE, ORDER, PAYMENT, REFUND
from ui.art import barcode, icon
from ui.context import esc, say, tag
from ui.i18n import english

STAGES = [('placed', '已下单'), ('shipped', '运输中'), ('delivered', '已签收')]
LABELS = ORDER | PAYMENT
STAMPS = {'done': '已登记', 'cancelled': '已取消', 'rejected': '未办理'}
TITLES = {'payment': '付款单', 'refund': '退款单', 'ticket': '人工工单'}
TONES = {'payment': 'blue', 'refund': 'orange', 'ticket': 'yellow', 'shipped': 'blue', 'delivered': 'green', 'cancelled': 'rose'}


def tone(row):
    """订单卡片的色系跟着状态走；还没付款的要引起注意，已经取消的不用再付。"""
    return 'tone-' + ('yellow' if row.get('payment_status') == 'pending' and row['order_status'] != 'cancelled' else TONES.get(row['order_status'], 'green'))


def paid(row):
    """付款状态的说法；取消的订单不再等着付款。"""
    status = row['payment_status']
    return say('未付款' if status == 'pending' and row['order_status'] == 'cancelled' else LABELS.get(status, status))


def money(value):
    return f'{float(value):.2f}'


def names(row):
    """中文界面先写资料库里的商品名，订单里的原名放在旁边。"""
    local, item = '' if english() else (row.get('product') or {}).get('name', ''), row.get('item', '')
    return (local, item) if local and local != item else (item, '')


def picture(row, size):
    return icon((row.get('product') or {}).get('category', ''), size)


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
        value = paid(row)
        if row.get('method') and row['payment_status'] == 'paid':
            value += ' · ' + say(PAYMENT_METHODS.get(row['method'], row['method']))
        items.append(('付款', value, ''))
    if float(row.get('refundable_amount') or 0) > 0:
        items.append(('可退金额', money(row['refundable_amount']), ''))
    if row.get('refund_status') not in {None, 'none'}:
        items.append(('退款进度', say(REFUND.get(row['refund_status'], row['refund_status'])), ''))
    return tag('dl', *(tag('div', tag('dt', say(name)), tag('dd', value), cls=kind) for name, value, kind in items), cls='wb-facts') if items else ''


def waybill(row, fresh=False):
    """一笔订单的运单。"""
    title, original = names(row)
    under = ' · '.join(x for x in (esc(original), say('{0} 下单', row['order_date']), row.get('delivered_date') and say('{0} 签收', row['delivered_date'])) if x)
    goods = tag('div', picture(row, 44), tag('div', tag('b', esc(title)), tag('span', under)), cls='wb-goods')
    total = tag('div', tag('small', say('金额')), tag('div', money(row['amount']), cls='wb-money'))
    stub = tag('div', tag('div', tag('small', say('订单')), tag('div', esc(row['order_id']), cls='wb-no')), total, barcode(row['order_id']), cls='wb-stub')
    return tag('article', tag('div', goods, track(row['order_status']), facts(row), cls='wb-main'), stub, cls=f"waybill {tone(row)}{' fresh' if fresh else ''}", data_order=row['order_id'])


def manifest(rows):
    """四笔以上合成一张清单，避免连续堆叠运单；太长时先列最近的几笔，其余点开再看。"""
    body = []
    for row in rows:
        lines = [say(LABELS.get(row['order_status'], row['order_status'])), paid(row)]
        if row['refund_status'] != 'none':
            lines.append(say('退款进度') + ' · ' + say(REFUND.get(row['refund_status'], row['refund_status'])))
        body.append(tag('tr', tag('td', esc(row['order_id']), cls='no'), tag('td', tag('div', picture(row, 28), tag('span', esc(names(row)[0])), cls='goods')),
            tag('td', tag('span', *lines[:1], cls='state ' + tone(row)), *(tag('em', line) for line in lines[1:])), tag('td', money(row['amount']), cls='money')))
    head = tag('tr', *(tag('th', say(h)) for h in ('订单', '商品', '状态', '金额')))
    first = 8 if len(body) > 10 else len(body)
    toggle = tag('summary', tag('span', say('显示其余 {0} 笔', len(body) - first), cls='more'), tag('span', say('收起来'), cls='less'))
    rest = tag('details', toggle, tag('table', tag('tbody', *body[first:]))) if body[first:] else ''
    return tag('div', tag('table', tag('thead', head), tag('tbody', *body[:first])), rest, cls='manifest')


def orders(rows, fresh=False):
    return [manifest(rows)] if len(rows) > 3 else [waybill(row, fresh) for row in rows]


def slip(entry, order=None, note='', fresh=False):
    """付款单、退款单或工单的票面；按钮由页面放在票面下方。note 是已翻译的说明。"""
    kind, status, number = entry['kind'], entry['status'], entry['order_id'] or (entry['result'] or {}).get('ticket_id')
    head = tag('div', tag('h4', say(TITLES[kind])), number and tag('div', tag('small', say('订单' if entry['order_id'] else '编号')), tag('div', esc(number), cls='slip-no')), cls='slip-head')
    goods = tag('div', picture(order, 34), tag('span', esc(names(order)[0])), cls='slip-goods') if order else ''
    total = tag('div', tag('span', say('应付金额' if kind == 'payment' else '退款金额')), tag('b', money(entry['amount'])), cls='slip-sum') if entry['amount'] else ''
    method = (entry['result'] or {}).get('method')
    paid_by = tag('div', tag('span', say('付款方式')), tag('span', say(PAYMENT_METHODS.get(method, method))), cls='slip-row') if method else ''
    about = tag('div', esc(entry['reason']), cls='slip-about') if kind == 'ticket' and entry['reason'] else ''
    face = tag('div', head, goods, about, total, paid_by, note and tag('div', esc(note), cls='slip-state'), cls='slip tone-' + TONES[kind], data_order=entry['order_id'] or '', data_kind=kind, data_status=status)
    if status == 'open':
        return face
    mark = STAMPS[status] if status != 'done' else '已付款' if kind == 'payment' else '已退款' if entry.get('route') in AT_ONCE else '已登记'
    return face + tag('div', say(mark), tag('small', esc(number or '')), cls='stamp' + ('' if status == 'done' else ' off') + (' drop' if fresh else ''))
