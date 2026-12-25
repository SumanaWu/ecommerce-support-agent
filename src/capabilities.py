"""能力唯一登记处：规划提示、任务校验、调度和界面标签都由这里生成。新增能力只需登记一项并实现执行函数。"""
from dataclasses import dataclass
import os

from src import experts


@dataclass(frozen=True)
class Capability:
    operation: str
    agent: str
    intent: str  # query 可并行；prepare 与 escalate 串行，且必须来自客户明确授权
    label: str
    label_en: str
    guide: str
    run: object = None
    fields: tuple = ()


_ALL = [
    Capability('order.list', 'order', 'query', '我的订单', 'My orders', '列出本人全部订单，订单号未知或要筛选时先用它', experts.list_orders),
    Capability('order.details', 'order', 'query', '订单详情', 'Order details', '商品、日期、金额和订单状态', experts.order_facts),
    Capability('order.status', 'order', 'query', '订单状态', 'Order status', '只查订单状态', experts.order_facts),
    Capability('order.shipment', 'order', 'query', '物流', 'Shipment', '物流状态', experts.order_facts),
    Capability('payment.status', 'payment', 'query', '付款状态', 'Payment status', '付款状态、方式和金额', experts.order_facts),
    Capability('payment.prepare', 'payment', 'prepare', '准备付款', 'Prepare payment', '客户明确要求付款时使用；付款方式由界面选择', None),
    Capability('refund.check', 'refund', 'query', '退款资格', 'Refund eligibility', '只查能否退款、可退金额和退款进度', experts.order_facts),
    Capability('refund.prepare', 'refund', 'prepare', '准备退款', 'Prepare refund', '客户明确要求申请退款时使用；没给订单号则targets留空，界面会让客户选单', None),
    Capability('knowledge.search', 'knowledge', 'query', '查阅资料', 'Search documents',
        '平台政策和具体商品说明。query写补全指代后的独立中文问题；knowledge_kind为policy/product/all；客户说了商品全名、型号或编号时写product_ref，只说了大概是什么时用category写在售品类的原名', experts.search_knowledge, ('query', 'knowledge_kind', 'product_ref', 'category')),
    Capability('search.web', 'search', 'query', '联网搜索', 'Web search', '天气、新闻等实时信息，以及与本平台商品和规则无关、需要查证的公开知识。query最多128字符，不得包含客户、订单或资金信息', experts.search_web, ('query',)),
    Capability('faq.policies', 'faq', 'query', '系统使用帮助', 'System help', '本系统的使用方法：选单、确认、会话、记忆、导入资料、本地退款资格规则', experts.system_help),
    Capability('answer.explain', 'assistant', 'query', '综合说明', 'Explanation', '依据depends_on中的结果作比较、计算、解释或回答资料问题；没有依赖不能用', experts.explain),
    Capability('advisor.consult', 'advisor', 'query', '售后与选购顾问', 'Service advisor',
        '开放式问题：商品有故障、破损、迟迟没到、不想要了该怎么办；哪些订单需要处理；选购推荐、有哪些款、同类商品对比。它会自己查订单、政策和商品目录，因此不再为同一问题添加其他查询或answer.explain。query写补全指代后的完整问题，targets写涉及的订单，category写商品品类', experts.consult, ('query', 'category')),
    Capability('escalate.ticket', 'escalate', 'escalate', '人工工单', 'Support ticket', '客户明确要求人工或正式投诉时使用，reason为human或complaint', None),
]
CAPABILITIES = {c.operation: c for c in _ALL}


def enabled(feature):
    """可选环节的开关，用于对比评估和应急关闭：advisor、memory、verify、web（资料没有时联网补充）。"""
    return feature not in {v.strip() for v in os.environ.get('SUPPORT_DISABLE', '').split(',')}


def available():
    return [c for c in _ALL if c.operation != 'advisor.consult' or enabled('advisor')]


def planner_guide():
    return '\n'.join(f'- {c.operation}：{c.guide}' for c in available())
