"""无密钥的关键词规划器与假模型：只供离线测试，图与工具照常执行。"""
from langchain_core.messages import AIMessage, HumanMessage


def route_query(text):
    q = text.lower()
    if any(x in q for x in ['投诉', '人工', 'complaint', 'human']):
        return 'ESCALATE'
    if any(x in q for x in ['政策', '规则', 'policy', '多久', '退货条件']):
        return 'FAQ'
    if any(x in q for x in ['退款', '退钱', 'refund']):
        return 'REFUND'
    if any(x in q for x in ['支付', '付款', 'payment', 'pay ']):
        return 'PAYMENT'
    if any(x in q for x in ['订单', 'order', '物流', '快递', 'tracking']):
        return 'ORDER'
    return 'DIRECT'


def plan_query(message, history=None):
    from src.planning import Plan, explicit_orders
    ids = explicit_orders(message)
    route = route_query(message)
    if not ids and route != 'REFUND':
        previous = [m for m in history or [] if isinstance(m, HumanMessage)]
        if previous:
            ids = explicit_orders(str(previous[-1].content))
    operation = {'ORDER': 'order.shipment' if '物流' in message else 'order.details',
        'PAYMENT': 'payment.prepare' if any(w in message for w in ['帮我', '付款', '支付吧']) and '状态' not in message else 'payment.status',
        'REFUND': 'refund.check' if any(w in message for w in ['能', '资格', '状态', '吗']) else 'refund.prepare',
        'FAQ': 'faq.policies', 'ESCALATE': 'escalate.ticket'}.get(route)
    if '天气' in message:
        return {'action': 'PLAN', 'answer': '', 'tasks': [{'task_id': 't1', 'operation': 'search.web', 'query': '北京今日天气', 'source_text': message, 'intent': 'query'}]}
    if not operation:
        return {'action': 'DIRECT', 'answer': '你好，有什么可以帮你？', 'tasks': []}
    task = {'task_id': 't1', 'operation': operation, 'targets': ids, 'source_text': message,
        'intent': 'prepare' if operation.endswith('.prepare') else 'escalate' if route == 'ESCALATE' else 'query'}
    if route == 'ESCALATE':
        task['reason'] = 'complaint'
    return Plan.model_validate({'action': 'PLAN', 'tasks': [task]}).model_dump()


class DemoChatModel:
    """把收到的事实原样返回，便于断言回答只来自工具结果。"""

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        return AIMessage(content=str(messages[-1].content))
