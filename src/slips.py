"""单子：把要改动数据的事先写成一张单子，客户点按钮后才在同一事务里核对并执行。"""
import json
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, text

from src import tools
from src.backend.db import Order, Payment, Refund, Slip, Ticket
from src.payment_methods import PAYMENT_METHODS

MARK = 6  # 告诉模型的单子编号就是这么长
KINDS = {'payment': '付款单', 'refund': '退款单', 'ticket': '人工工单', 'choose': '退款选单'}


def _begin(session):
    if session.bind.dialect.name == 'sqlite':
        session.execute(text('BEGIN IMMEDIATE'))


def view(row):
    details = json.loads(row.details)
    return {'slip_id': row.slip_id, 'request_id': row.request_id, 'session_id': row.session_id, 'kind': row.kind, 'order_id': row.order_id, 'amount': format(tools.money(row.amount), '.2f') if row.amount is not None else None,
        'status': row.status, 'result': json.loads(row.result) if row.result else {}, 'reason': details.get('reason', ''), 'then': details.get('then', ''),
        **({'route': details.get('route', 'review')} if row.kind == 'refund' else {}),
        **({'candidates': details['candidates']} if 'candidates' in details else {}), **({'methods': PAYMENT_METHODS} if row.kind == 'payment' and row.status == 'open' else {})}


def _facts(session, user_id, order_id):
    order = tools.owned_order(session, order_id, user_id)
    if not order:
        raise ValueError(tools.NOT_YOURS)
    return order, session.scalar(select(Payment).where(Payment.order_id == order_id)), session.scalar(select(Refund).where(Refund.order_id == order_id))


def _add(session, user_id, session_id, request_id, kind, order_id, amount, reason, then, **details):
    """同一请求里的同一件事只有一张单子；同一笔订单更早的未办单子让位给新的。"""
    slip_id = uuid5(NAMESPACE_URL, json.dumps(['slip', user_id, request_id, kind, order_id if kind != 'ticket' else reason])).hex
    row = session.get(Slip, slip_id)
    if row and row.status == 'open':
        return row
    if row:
        slip_id = uuid5(NAMESPACE_URL, slip_id + row.updated_at.isoformat()).hex
    replaced = [] if kind == 'ticket' else session.scalars(select(Slip).where(Slip.user_id == user_id, Slip.kind == kind, Slip.order_id == order_id, Slip.status == 'open'))
    for old in replaced:
        old.status, old.result = 'cancelled', json.dumps({'reason': '已换成后面的新单子'}, ensure_ascii=False)
    row = Slip(slip_id=slip_id, request_id=request_id, user_id=user_id, session_id=session_id, kind=kind, order_id=order_id, amount=amount, status='open',
        details=json.dumps({'reason': reason[:300], 'then': then[:300], **details}, ensure_ascii=False))
    session.add(row)
    session.flush()
    return row


def draft(user_id, session_id, request_id, kind, order_id=None, reason='', then=''):
    """准备一张单子，不改动业务数据。不符合条件时抛出 ValueError 说明原因。"""
    with tools._session() as session, session.begin():
        _begin(session)
        if kind == 'ticket':
            return view(_add(session, user_id, session_id, request_id, kind, None, None, reason or '客户希望人工处理', then))
        if kind == 'refund' and order_id is None:
            rows = [o for o in session.scalars(select(Order).where(Order.customer_id == user_id).order_by(Order.order_date.desc(), Order.order_id.desc()))]
            able = [(o.order_id, tools.refund_check(*_facts(session, user_id, o.order_id))) for o in rows]
            routes = {o.order_id: tools.refund_route(o)[0] for o in rows}
            able = [(oid, amount) for oid, (ok, _, amount) in able if ok]
            if not able:
                raise ValueError('目前没有可以申请退款的订单')
            if len(able) > 1:
                return view(_add(session, user_id, session_id, request_id, 'choose', None, None, reason, then, candidates=[{'order_id': oid, 'amount': format(amount, '.2f'), 'route': routes[oid]} for oid, amount in able]))
            order_id = able[0][0]
        (order, payment, refund), details = _facts(session, user_id, order_id), {}
        if kind == 'refund':
            able, why, amount = tools.refund_check(order, payment, refund)
            details = {'route': tools.refund_route(order)[0]}
        elif kind == 'payment':
            (able, why), amount = tools.payment_check(order, payment), payment and payment.amount
        else:
            raise ValueError('没有这种单子')
        if not able:
            raise ValueError(why)
        return view(_add(session, user_id, session_id, request_id, kind, order_id, float(amount), reason, then, **details))


def _execute(session, row, method):
    """核对单子上的金额与归属后执行，结果写回单子。"""
    if row.kind == 'ticket':
        ticket_id = uuid5(NAMESPACE_URL, 'ticket:' + row.slip_id).hex
        session.merge(Ticket(ticket_id=ticket_id, reason=json.loads(row.details)['reason'][:300], context=row.session_id, status='pending'))
        result = {'success': True, 'ticket_id': ticket_id[:8]}
    else:
        order, payment, _ = _facts(session, row.user_id, row.order_id)
        details = json.loads(row.details)
        if not payment or tools.money(payment.amount) != tools.money(row.amount):
            result = {'success': False, 'reason': '订单金额已变化，请重新发起'}
        elif row.kind == 'refund' and details.get('route', 'review') != tools.refund_route(order)[0]:
            result = {'success': False, 'reason': '退款方式已变化，请重新发起'}  # 比如单子放到了期限之后，不能按票面上写的办
        elif row.kind == 'payment':
            result = tools.pay(session, row.user_id, row.order_id, method)
        else:
            result = tools.request_refund(session, row.user_id, row.order_id, details['reason'])
    row.status, row.result = 'done' if result.pop('success') else 'rejected', json.dumps(result, ensure_ascii=False)


def decide(user_id, session_id, slip_id, decision, order_ids=None, method=None):
    """客户点了按钮。确认、核对和执行在一个事务里完成；重复点击只返回已有结果。"""
    if decision not in {'confirm', 'cancel'}:
        raise ValueError('无效决定')
    with tools._session() as session, session.begin():
        _begin(session)
        row = session.get(Slip, slip_id)
        if not row or (row.user_id, row.session_id) != (user_id, session_id):
            raise ValueError('这张单子不存在')
        if row.status != 'open':
            return view(row)
        if decision == 'cancel':
            row.status = 'cancelled'
        elif row.kind == 'choose':
            details = json.loads(row.details)
            chosen, allowed = list(dict.fromkeys(order_ids or [])), {c['order_id']: c for c in details['candidates']}
            if not chosen or not set(chosen) <= set(allowed):
                raise ValueError('请至少选择一笔列表里的订单')
            for order_id in chosen:
                _execute(session, _add(session, user_id, session_id, row.request_id, 'refund', order_id, float(allowed[order_id]['amount']), details['reason'], details['then'], route=allowed[order_id].get('route', 'review')), None)
            row.status, row.result = 'done', json.dumps({'order_ids': chosen})
        else:
            if row.kind == 'payment' and method not in PAYMENT_METHODS:
                raise ValueError('请选择列表中的付款方式')
            _execute(session, row, method)
        return view(row)


def withdraw(user_id, session_id, marks):
    """撤掉还没办理的单子；marks 是单子编号的前几位，至少六位，短了会一次撤掉好几张。返回撤掉的单子。"""
    with tools._session() as session, session.begin():
        _begin(session)
        rows = [r for r in session.scalars(select(Slip).where(Slip.user_id == user_id, Slip.session_id == session_id, Slip.status == 'open')) if any(len(m) >= MARK and r.slip_id.startswith(m) for m in marks)]
        for row in rows:
            row.status, row.result = 'cancelled', json.dumps({'reason': '按你的意思撤掉了'}, ensure_ascii=False)
        return [view(r) for r in rows]


def listed(user_id, session_id, request_ids=None):
    with tools._session() as session:
        query = select(Slip).where(Slip.user_id == user_id, Slip.session_id == session_id).order_by(Slip.created_at, Slip.order_id)
        if request_ids is not None:
            query = query.where(Slip.request_id.in_(request_ids))
        return [view(r) for r in session.scalars(query)]
