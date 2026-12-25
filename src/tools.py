"""Tool functions the agents call. Each hits the SQLite backend (read or write).

Docstrings are written for the LLM to read when deciding which tool to call.
"""
import logging
import uuid
from decimal import Decimal
from src.runtime_context import active_customer
from src.payment_methods import PAYMENT_METHODS
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from src.backend.db import Order, Payment, Refund, Ticket, get_engine, get_session_factory, init_db
from src.backend.seed import seed as _seed_data

logger = logging.getLogger("support_agent.tools")

_engine = get_engine()
init_db(_engine)
_SessionLocal = get_session_factory(_engine)


def _ensure_seeded() -> None:
    """Deployed environments (e.g. Streamlit Cloud) only ever run app.py, with
    no separate seed step - so seed on first import if the DB is empty."""
    with _SessionLocal() as s:
        if s.query(Order).count() == 0:
            _seed_data(s)
            logger.info("Auto-seeded empty database on startup.")


_ensure_seeded()


def configure_db(engine) -> None:
    """Point tools at a different engine (used by tests)."""
    global _engine, _SessionLocal
    _engine = engine
    init_db(_engine)
    _SessionLocal = get_session_factory(_engine)


def _session():
    return _SessionLocal()


def get_order_status(order_id: int) -> dict:
    """Look up the current status (placed/shipped/delivered/cancelled) of an order."""
    with _session() as s:
        order = owned_order(s, order_id)
        if not order:
            return inaccessible(order_id)
        return {"order_id": order.order_id, "status": order.status}


def get_order_details(order_id: int) -> dict:
    """Get full details of an order: customer, item, status, date, amount."""
    with _session() as s:
        order = owned_order(s, order_id)
        if not order:
            return inaccessible(order_id)
        return {
            "order_id": order.order_id,
            "customer_name": order.customer_name,
            "item": order.item,
            "status": order.status,
            "order_date": order.order_date.isoformat(),
            "amount": order.amount,
        }


def track_shipment(order_id: int) -> dict:
    """Get shipment tracking info for an order based on its current status."""
    with _session() as s:
        order = owned_order(s, order_id)
        if not order:
            return inaccessible(order_id)
        messages = {
            "placed": "Order placed, not yet shipped.",
            "shipped": "In transit.",
            "delivered": "Delivered.",
            "cancelled": "Order was cancelled; no shipment in progress.",
        }
        return {
            "order_id": order.order_id,
            "status": order.status,
            "tracking_message": messages.get(order.status, "Unknown status."),
        }


def inaccessible(order_id):
    return {"order_id": order_id, "error": "订单不存在或无权访问", "reason_code": "ORDER_NOT_ACCESSIBLE"}


def owned_order(session, order_id, customer_id=None):
    order = session.get(Order, order_id)
    identity = customer_id if customer_id is not None else active_customer.get()
    return order if order and identity and order.customer_id == identity else None


def refund_eligibility(session, order_id, customer_id=None):
    order = owned_order(session, order_id, customer_id)
    if not order:
        return {**inaccessible(order_id), 'eligible': False}
    payment = session.query(Payment).filter_by(order_id=order_id).first()
    refund = session.query(Refund).filter_by(order_id=order_id).first()
    if not payment:
        return {'order_id': order_id, 'eligible': False, 'error': '未找到支付记录'}
    status = refund.status if refund else 'none'
    amount = Decimal(str(payment.amount)).quantize(Decimal('.01'))
    code, reason = 'ELIGIBLE', '符合退款条件'
    if payment.status == 'refunded' or status == 'completed':
        code, reason = 'ALREADY_REFUNDED', '已完成退款，无需重复申请'
    elif status in {'requested', 'approved'}:
        code, reason = 'REFUND_IN_PROGRESS', '已有退款申请，正在处理中'
    elif payment.status != 'paid':
        code, reason = 'UNPAID', '订单尚未付款'
    elif amount <= 0:
        code, reason = 'NO_REFUNDABLE_BALANCE', '没有可退余额'
    elif order.status not in {'placed', 'delivered'}:
        code, reason = 'STATUS_NOT_ELIGIBLE', '仅已付款的已下单或已签收订单可申请退款'
    return {'order_id': order_id, 'eligible': code == 'ELIGIBLE', 'reason_code': code,
            'reason': reason, 'order_status': order.status, 'payment_status': payment.status,
            'refund_status': status, 'refundable_amount': format(amount if code == 'ELIGIBLE' else Decimal(0), '.2f')}


def check_refund_eligibility(order_id: int) -> dict:
    """Check payment, refund, balance and order status for the current customer."""
    with _session() as s:
        return refund_eligibility(s, order_id)


def _initiate_refund(s, order_id: int, reason: str) -> dict:
    """Apply a refund within the caller's transaction, without committing it."""
    order = owned_order(s, order_id)
    if not order:
        return inaccessible(order_id)
    eligibility = refund_eligibility(s, order_id)
    if not eligibility.get('eligible'):
        return {**eligibility, 'success': False}
    refund = s.query(Refund).filter_by(order_id=order_id).first()
    if refund:
        changed = s.execute(update(Refund).where(Refund.order_id == order_id, Refund.status == "none").values(status="requested", reason=reason[:300]))
        if changed.rowcount != 1:
            return {"success": False, "order_id": order_id, "reason": "A refund is already requested/approved/completed."}
    else:
        refund = Refund(order_id=order_id, status="requested", reason=reason[:300])
        s.add(refund)
        s.flush()
    return {"success": True, "order_id": order_id, "refund_id": refund.refund_id, "status": "requested"}


def get_payment_status(order_id: int) -> dict:
    """Look up the payment status (pending/paid/refunded) for an order."""
    with _session() as s:
        if not owned_order(s, order_id):
            return inaccessible(order_id)
        payment = s.query(Payment).filter_by(order_id=order_id).first()
        if not payment:
            return {"error": f"No payment found for order {order_id}"}
        return {
            "order_id": order_id,
            "status": payment.status,
            "method": payment.method,
            "amount": payment.amount,
        }


def _process_payment(s, order_id: int, method: str) -> dict:
    """Apply a payment within the caller's transaction, without committing it."""
    if not owned_order(s, order_id):
        return inaccessible(order_id)
    if method not in PAYMENT_METHODS:
        return {"success": False, "order_id": order_id, "reason": "Unsupported payment method."}
    payment = s.query(Payment).filter_by(order_id=order_id).first()
    if not payment:
        return {"error": f"No payment found for order {order_id}"}
    changed = s.execute(update(Payment).where(Payment.order_id == order_id, Payment.status == "pending").values(status="paid", method=method))
    if changed.rowcount != 1:
        return {"success": False, "order_id": order_id, "reason": "Only pending payments can be processed; it may already be paid or refunded."}
    return {"success": True, "order_id": order_id, "status": "paid", "method": method}


_SYSTEM_HELP = "问：如何开始使用？答：选择客户编号，在客服对话输入问题；客户编号只是本地演示身份。\n问：为什么不能继续输入？答：请先完成当前选单、支付方式或逐项确认。\n问：聊天说确认会执行吗？答：不会，资金动作必须使用按钮。\n问：新建会话会清空订单吗？答：不会，业务数据和长期偏好保留。\n问：历史保存多久？答：页面展示最近50条请求，助手读取最近6个完成轮次和更早诉求的摘要。\n问：如何忘记偏好？答：在“我的偏好”页点忘记；也可明确要求忘记。\n问：如何查看规则全文？答：打开“资料库”页，上下滑动或搜索即可。\n问：如何更新知识库？答：停止应用，修改目录及manifest.json，运行目录导入命令后重启。\n问：导入需要什么？答：本地Qdrant和缓存的多语言E5；首次下载需要联网。\n问：删除数据库后怎么办？答：启动会创建新业务与记忆库并初始化十笔样例订单；知识库需要重新导入。\n问：本系统按什么判断能否退款？答：订单已付款、有可退余额、没有已有退款，且为已下单或已签收状态；已发货未签收暂不能申请。平台退货期限和品类规定以资料库为准，本系统不会自动核验期限。\n问：申请退款后就到账了吗？答：不是，只记录本地申请，本系统没有连接真实退款渠道。\n问：技术失败会转人工吗？答：不会，只有明确要求人工或投诉才创建本地工单。\n问：联系偏好会发消息吗？答：不会，目前没有真实通知渠道。"


def system_help() -> str:
    """本系统自身的使用说明；平台政策一律以资料库为准。"""
    return _SYSTEM_HELP


def escalate_to_human(reason: str, context: str) -> dict:
    """Escalate the conversation to a human agent when the request can't be resolved automatically."""
    from src.runtime_context import active_request
    key = active_request.get()
    ticket_id = uuid.uuid5(uuid.NAMESPACE_URL, 'ticket:' + key).hex if key else uuid.uuid4().hex
    with _session() as s:
        if s.get(Ticket, ticket_id) is None:
            s.add(Ticket(ticket_id=ticket_id, reason=reason[:300], context=context[:1000], status="pending"))
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                if s.get(Ticket, ticket_id) is None:
                    raise
    logger.warning("ESCALATION ticket=%s", ticket_id)
    return {
        "escalated": True,
        "ticket_id": ticket_id,
        "message": f"已生成本地待处理工单 #{ticket_id}。尚未连接人工通知渠道，不代表真人已接单。",
    }

