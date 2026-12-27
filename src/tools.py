"""订单、付款与退款的业务读写。归属、金额和资格都以数据库为准；每个函数都要求指明是哪位客户。"""
import logging
from datetime import date
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from src.backend.db import Order, Payment, Refund, get_engine, get_session_factory, init_db
from src.backend.seed import seed as _seed_data
from src.returns import need

logger = logging.getLogger('support_agent.tools')
ORDER = {'placed': '已下单，尚未发货', 'shipped': '已发货，运输中', 'delivered': '已签收', 'cancelled': '已取消'}
PAYMENT = {'pending': '待付款', 'paid': '已付款', 'refunded': '已退款'}
REFUND = {'none': '无申请', 'requested': '已记录，等审核回复', 'approved': '已批准', 'completed': '已完成'}
RETURN_DAYS = 7  # 无理由退货的期限，和资料库的 POL-101 一致：签收次日算第一天，期内直接退款
AT_ONCE = {'cancel', 'direct'}  # 这两种走法点了按钮就退好，不用审核
NOT_YOURS = '订单不存在或无权访问'

_engine = get_engine()
init_db(_engine)
_SessionLocal = get_session_factory(_engine)


def _ensure_seeded():
    """部署环境只运行 app.py，没有单独的初始化步骤，空库时自动写入样例。"""
    with _SessionLocal() as s:
        try:
            empty = s.query(Order).count() == 0
        except OperationalError as exc:
            raise RuntimeError('样例数据的格式更新了。请停止应用，删除数据目录里的 business.sqlite，再重新启动。') from exc
        if empty:
            _seed_data(s)
            logger.info('Auto-seeded empty database on startup.')


_ensure_seeded()


def configure_db(engine):
    """切换到另一个数据库（测试与评估使用）。"""
    global _engine, _SessionLocal
    _engine = engine
    init_db(_engine)
    _SessionLocal = get_session_factory(_engine)


def _session():
    return _SessionLocal()


def money(value):
    return Decimal(str(value)).quantize(Decimal('.01'))


def owned_order(session, order_id, user_id):
    order = session.get(Order, order_id)
    return order if order and user_id and order.customer_id == user_id else None


def refund_check(order, payment, refund):
    """能否申请退款、原因和可退金额。"""
    if not payment:
        return False, '未找到支付记录', Decimal(0)
    status, amount = refund.status if refund else 'none', money(payment.amount)
    if payment.status == 'refunded' or status == 'completed':
        reason = '已完成退款，无需重复申请'
    elif status in {'requested', 'approved'}:
        reason = '已有退款申请，正在处理中'
    elif payment.status != 'paid':
        reason = '订单尚未付款'
    elif amount <= 0:
        reason = '没有可退余额'
    elif order.status not in {'placed', 'delivered'}:
        reason = '仅已付款的已下单或已签收订单可申请退款'
    else:
        return True, '符合退款条件', amount
    return False, reason, Decimal(0)


def refund_route(order):
    """这笔退款怎么走：cancel 还没发货，点按钮就退款并取消订单；direct 点按钮就退好；review 只记录申请、等审核回复，同时说明为什么。"""
    if not order.delivered_date:
        # 还没出库，不用寄回也没拆封，商品自己的退货要求用不上。
        return ('cancel', '') if order.status == 'placed' else ('review', '还没签收')
    days = (date.today() - order.delivered_date).days
    if days > RETURN_DAYS:
        return 'review', f'签收已经 {days} 天，超过了{RETURN_DAYS}日'
    wait = need(order.sku)
    return ('review', wait) if wait else ('direct', '')


def payment_check(order, payment):
    if not payment:
        return False, '未找到支付记录'
    if order.status == 'cancelled' and payment.status == 'pending':
        return False, '订单已取消，不能付款'
    return payment.status == 'pending', {'pending': '', 'paid': '已付款，无需再次支付'}.get(payment.status, '已退款，不能再次支付')


def orders(user_id):
    """客户本人全部订单的当前状态，最近下单的在前。"""
    with _session() as s:
        rows = s.execute(select(Order, Payment, Refund).outerjoin(Payment, Payment.order_id == Order.order_id).outerjoin(Refund, Refund.order_id == Order.order_id)
            .where(Order.customer_id == user_id).order_by(Order.order_date.desc(), Order.order_id.desc())).all()
        result = []
        for order, payment, refund in rows:
            able, reason, amount = refund_check(order, payment, refund)
            route, wait = refund_route(order) if able else ('', '')
            result.append({'order_id': order.order_id, 'sku': order.sku, 'item': order.item, 'order_status': order.status, 'amount': format(money(order.amount), '.2f'),
                **{k: day and day.isoformat() for k, day in (('order_date', order.order_date), ('shipped_date', order.shipped_date), ('delivered_date', order.delivered_date))},
                'payment_status': payment.status if payment else None, 'method': payment.method if payment and payment.status != 'pending' else None,
                'refund_status': refund.status if refund else 'none', 'refund_reason': refund.reason if refund else None, 'refundable': able, 'refundable_amount': format(amount, '.2f'), 'refund_note': reason, 'refund_route': route, 'refund_wait': wait})
        return result


def request_refund(s, user_id, order_id, reason):
    """在调用方的事务里退款：能直接退的当场退好，还没发货的同时取消订单，其余只记录申请。条件不再满足时返回原因。"""
    order = owned_order(s, order_id, user_id)
    if not order:
        return {'success': False, 'reason': NOT_YOURS}
    payment, refund = s.scalar(select(Payment).where(Payment.order_id == order_id)), s.scalar(select(Refund).where(Refund.order_id == order_id))
    able, why, _ = refund_check(order, payment, refund)
    if not able:
        return {'success': False, 'reason': why}
    route, _ = refund_route(order)
    status = 'completed' if route in AT_ONCE else 'requested'
    if refund:
        changed = s.execute(update(Refund).where(Refund.order_id == order_id, Refund.status == 'none').values(status=status, reason=reason[:300]))
        if changed.rowcount != 1:
            return {'success': False, 'reason': '已有退款申请，正在处理中'}
    else:
        s.add(Refund(order_id=order_id, status=status, reason=reason[:300]))
    if route in AT_ONCE:
        payment.status = 'refunded'
    if route == 'cancel':
        order.status = 'cancelled'
    return {'success': True}


def pay(s, user_id, order_id, method):
    """在调用方的事务里记录付款；只有待付款的订单会变化。"""
    order, payment = owned_order(s, order_id, user_id), s.scalar(select(Payment).where(Payment.order_id == order_id))
    if not order:
        return {'success': False, 'reason': NOT_YOURS}
    able, why = payment_check(order, payment)
    if not able:
        return {'success': False, 'reason': why}
    changed = s.execute(update(Payment).where(Payment.order_id == order_id, Payment.status == 'pending').values(status='paid', method=method))
    if changed.rowcount != 1:
        return {'success': False, 'reason': '付款状态已变化，请重新查看'}
    return {'success': True, 'method': method}
