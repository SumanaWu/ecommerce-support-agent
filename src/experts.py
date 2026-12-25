"""各能力的执行函数。只读能力在这里直接返回事实；付款、退款和工单由 orchestrator 串行准备。

每个函数接收 (task, state, call)，返回需要合并进任务结果的字段；call 负责执行工具并留下轨迹。
"""
import copy
import logging
import re

from src import dialogue, tools
from src.errors import ServiceError

logger = logging.getLogger('support_agent.experts')
KNOWLEDGE_DOWN = '平台资料库暂时连接不上，这部分没有查到。请确认本地 Qdrant 已启动，稍后重试。'
_ORDER_TOOLS = {'order.details': 'get_order_details', 'order.status': 'get_order_status', 'order.shipment': 'track_shipment',
    'payment.status': 'get_payment_status', 'refund.check': 'check_refund_eligibility'}


def customer_orders(user_id):
    with tools._session() as db:
        return [o.order_id for o in db.query(tools.Order).filter_by(customer_id=user_id).order_by(tools.Order.order_id)]


def list_orders(task, state, call):
    facts = []
    for oid in customer_orders(state['user_id']):
        row = call('get_order_details', {'order_id': oid}, tools.get_order_details)
        facts.append({**row, 'order_status': row['status']})
    return {'facts': facts}


def order_facts(task, state, call):
    if not task['targets']:
        raise ValueError('缺少明确订单，请提供订单号')
    name, facts = _ORDER_TOOLS[task['operation']], []
    for oid in task['targets']:
        row = call(name, {'order_id': oid}, getattr(tools, name))
        if 'status' in row:
            row = {**row, ('payment_status' if task['operation'] == 'payment.status' else 'order_status'): row['status']}
        facts.append(row)
    return {'facts': facts}


def query_knowledge(root, **args):
    """资料库的连接类故障统一成可理解的说明；技术细节只写日志。"""
    from src.knowledge import get_knowledge
    try:
        return get_knowledge(root).search(**args)
    except ValueError:
        raise
    except Exception as exc:
        logger.exception('knowledge search failed')
        raise ServiceError(KNOWLEDGE_DOWN, 'KNOWLEDGE_UNAVAILABLE') from exc


def ordered_products(task, state, call):
    """检索涉及的订单商品，返回 {商品名: 订单号}。先用上游订单，再认检索词里客户自己的订单号。"""
    orders = [r for dep in task['depends_on'] for r in state['results'][dep].get('facts', []) if r.get('item')]
    if not orders and task.get('knowledge_kind') == 'product':
        mentioned = re.findall(r'(?<!\d)\d{4,8}(?!\d)', f"{task.get('product_ref', '')} {task['query']} {task.get('source_text', '')}")
        mine = [i for i in customer_orders(state['user_id']) if str(i) in mentioned] if mentioned else []
        orders = [call('get_order_details', {'order_id': i}, tools.get_order_details) for i in mine[:4]]
    # 一次查了几笔时，只看检索词里提到的那笔。
    orders = [r for r in orders if str(r.get('order_id')) in task['query']] or orders
    names = {r['item']: r['order_id'] for r in orders if r.get('item')}
    return names if len(names) <= (4 if task.get('knowledge_kind') == 'product' else 1) else {}


def search_knowledge(task, state, call):
    """按“客户说的商品名、订单里的商品名、品类”的顺序查，不让客户去找型号。"""
    root, kind, named = state.get('knowledge_root'), task.get('knowledge_kind', 'all'), task.get('product_ref', '')

    def lookup(ref):
        return call('knowledge_search', {'query': task['query'], 'kind': kind, 'product_ref': ref, 'category': task.get('category', '')},
            lambda **a: query_knowledge(root, **a))

    def empty(facts):
        return not any(f.get('sources') or f.get('candidates') for f in facts)
    facts = [lookup(named)] if named else []
    if empty(facts):
        names = ordered_products(task, state, call)
        found = [{**lookup(name), 'message': f'订单{order_id}买的就是这件商品：{name}。'} for name, order_id in names.items()]
        facts = found if found and not empty(found) else facts or [lookup('')]
    if empty(facts) and kind != 'policy' and (named or kind == 'product'):
        from src.knowledge import get_knowledge
        category = get_knowledge(root).category_for(named or task['query'])
        if category:
            note = f'“{named}”不是商品全名。如果只是通称、简称或错别字，按平台在售的“{category}”直接回答，不必提名称不符；如果是下面没有的品牌或型号，只说明没有那款的资料。' if named else f'平台在售的“{category}”如下。'
            facts = [{**call('browse_products', {'category': category}, get_knowledge(root).browse), 'message': note}]
    return {'facts': facts}


def search_web(task, state, call):
    facts = [call('search_web', {'query': task['query']}, dialogue.search_web)]
    if facts[0].get('error') or task.get('deferred'):
        return {'facts': facts}
    return {'facts': facts, **_answer(state, facts[0], task['source_text'])}


def get_policies(topics=None):
    return {'system': tools.system_help()}


def system_help(task, state, call):
    facts = [call('get_policies', {}, get_policies)]
    return {'facts': facts} if task.get('deferred') else {'facts': facts, **_answer(state, facts[0], task['source_text'])}


def _answer(state, facts, focus=None):
    answer, usage = dialogue.compose(state['message'], facts, state.get('history'), focus)
    return {'answer': str(answer), 'usage': usage}


def merge_documents(evidence, limit=6000):
    """多路检索结果去重并轮流取用，避免某一路占满输入预算。"""
    from src.context import estimate
    groups = [fact for result in evidence.values() for fact in result.get('facts', []) if fact.get('knowledge')]
    originals, seen = [fact.get('sources', []) for fact in groups], set()
    for fact in groups:
        fact['sources'] = []
    for position in range(max(map(len, originals), default=0)):
        for fact, candidates in zip(groups, originals):
            if position < len(candidates) and candidates[position]['id'] not in seen:
                size = estimate(candidates[position]['content'])
                if size <= limit:
                    fact['sources'].append(candidates[position])
                    seen.add(candidates[position]['id'])
                    limit -= size


def explain(task, state, call):
    evidence = {tid: copy.deepcopy({k: v for k, v in state['results'][tid].items() if k in {'status', 'facts', 'answer', 'reason'}}) for tid in task['depends_on']}
    merge_documents(evidence)
    from src.receipts import readable
    english = dialogue.response_language(state['message'], state.get('profile')) == 'en'
    for item in evidence.values():
        item['facts'] = [readable(row, english) for row in item.get('facts', [])]
    try:
        # 只交内容，不交内部任务编号，避免回答里出现 t1、t2。
        result = _answer(state, list(evidence.values()), task['source_text'])
    except ServiceError:
        # 综合失败时至少保留联网资料或系统帮助的单独说明。
        parts = [fact for item in evidence.values() for fact in item.get('facts', []) if fact.get('sources') and not fact.get('knowledge')]
        if not parts:
            raise
        result = _answer(state, parts[0], task['source_text'])
    call('compose', {'depends_on': task['depends_on']}, lambda depends_on: {'answer': result['answer']})
    sources = [source for item in evidence.values() for fact in item.get('facts', []) if fact.get('knowledge')
        for source in fact.get('sources', []) if source['id'] in result['answer']]
    return {'facts': [], 'sources': sources, **result}


def consult(task, state, call):
    from src.agents.advisor import run
    return run(task, state, call)
