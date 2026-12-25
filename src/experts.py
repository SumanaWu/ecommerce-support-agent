"""各能力的执行函数。只读能力在这里直接返回事实；付款、退款和工单由 orchestrator 串行准备。

每个函数接收 (task, state, call)，返回需要合并进任务结果的字段；call 负责执行工具并留下轨迹。
"""
import copy
import logging
import re

from src import dialogue, tools
from src.errors import ServiceError
from src.llm import sum_usage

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


def get_catalog(root):
    from src.knowledge import get_knowledge
    return get_knowledge(root).categories('product')


def category_facts(category, named, task, state, call):
    """整个品类的规格，加上与问题最相关的说明；让回答能分情况说清，不必让客户先报型号。"""
    from src.knowledge import get_knowledge
    root = state.get('knowledge_root')
    note = (f'客户说的“{named}”不是商品全名。只是通称、简称或错别字时直接回答，不必提名称不符；是下面没有的品牌或型号时，只说明没有那款的资料。' if named else '客户没有指明哪一款。') + (
        f'以下是在售的“{category}”：各款相同就直接给结论，不同就按差别分别说明，不要让客户提供型号。')
    facts = [{**call('browse_products', {'category': category}, get_knowledge(root).browse), 'message': note}]
    try:
        facts.append(call('knowledge_search', {'query': task['query'], 'kind': 'product', 'product_ref': '', 'category': category}, lambda **a: query_knowledge(root, **a)))
    except ServiceError:
        # 向量检索连不上时，目录里的规格仍然可用。
        logger.warning('category detail search unavailable')
    return facts


def search_knowledge(task, state, call):
    """按“客户说的商品名、订单里的商品名、品类”的顺序查，不让客户去找型号。"""
    root, kind, named = state.get('knowledge_root'), task.get('knowledge_kind', 'all'), task.get('product_ref', '')

    def lookup(ref):
        return call('knowledge_search', {'query': task['query'], 'kind': kind, 'product_ref': ref, 'category': ''}, lambda **a: query_knowledge(root, **a))

    def empty(facts):
        return not any(f.get('sources') or f.get('candidates') for f in facts)
    facts = [lookup(named)] if named else []
    if empty(facts):
        names = ordered_products(task, state, call)
        found = [{**lookup(name), 'message': f'订单{order_id}买的就是这件商品：{name}。'} for name, order_id in names.items()]
        facts = found if found and not empty(found) else facts
        # 订单里的商品最可靠；它与规划判断的品类不同时两份都给，由回答按问题取舍。
        if found and facts is found and task.get('category') and task['category'] not in {s.get('category') for f in found for s in f['sources']}:
            facts = [*found, *category_facts(task['category'], '', task, state, call)]
    if empty(facts) and kind != 'policy':
        from src.knowledge import get_knowledge
        category = task.get('category') or (get_knowledge(root).category_for(named or task['query']) if named or kind == 'product' else '')
        if category:
            facts = category_facts(category, named, task, state, call)
            # 类型是 all 时平台政策也在问题范围内。
            if kind == 'all':
                facts.append(lookup(''))
    if not facts:
        facts = [lookup('')]
        if kind == 'all' and not any(s.get('kind') == 'policy' for s in facts[0].get('sources', [])):
            # 商品说明很多、文字又相近，会把平台规则挤出前几名，两边都要看到。
            facts.append(call('knowledge_search', {'query': task['query'], 'kind': 'policy', 'product_ref': '', 'category': ''}, lambda **a: query_knowledge(root, **a)))
            facts[0]['message'] = '客户没说是哪种商品，这里是最相关的几份商品说明，不是全部：先按它们给出结论，再说明其他商品以各自说明为准，不要反问是哪一款。'
    if kind == 'product' and empty(facts):
        # 平台确实没有：说清楚有什么，而不是让客户再报一次型号。
        facts[0]['message'] = f'没有查到客户说的“{named or task["query"]}”。本平台只有这些品类：{"、".join(get_catalog(root))}。不在其中就直接说明平台没有这类商品，不要让客户提供型号。'
    return {'facts': facts}


def search_web(task, state, call):
    facts = [call('search_web', {'query': task['query']}, dialogue.search_web)]
    if facts[0].get('error') or task.get('deferred'):
        return {'facts': facts}
    result = _answer(state, facts[0], task['source_text'])
    return {'facts': facts, **result, 'answer': result['answer'] + web_note(state)}


def web_note(state):
    """联网得到的回答由程序注明来源，不依赖模型自觉。"""
    english = dialogue.response_language(state['message'], state.get('profile')) == 'en'
    return '\n\n' + ('Web results come from public sources, not from this store.' if english else '其中联网查到的内容来自网上公开资料，不代表本平台的说明。')


def private(query, user_id):
    """搜索词会发给外部服务，带有订单号或联系方式时不发送。"""
    mine = {str(i) for i in customer_orders(user_id)}
    return bool(mine & set(re.findall(r'\d+', query)) or re.search(r'\S@\S|\d{8,}|(?:订单|order)\D{0,6}\d{4,}', query, re.I))


def supplement(state, call, query, result):
    """平台资料没有的内容：先联网，搜不到再用模型常识，单独成段并注明。失败不影响已有回答。"""
    from src.capabilities import enabled
    query = query.strip()[:128]
    if not query or not enabled('web') or private(query, state['user_id']):
        return result
    try:
        found = call('search_web', {'query': query}, dialogue.search_web)
        text, used, usage = dialogue.beyond(state['message'], result['answer'], found.get('sources') or [])
    except Exception as exc:
        logger.warning('supplement skipped: %s', type(exc).__name__)
        return result
    if not text:
        return {**result, 'usage': sum_usage(result.get('usage'), usage)}
    return {**result, 'answer': result['answer'] + '\n\n' + text, 'sources': [*result.get('sources', []), *used], 'usage': sum_usage(result.get('usage'), usage)}


def get_policies(topics=None):
    return {'system': tools.system_help()}


def system_help(task, state, call):
    facts = [call('get_policies', {}, get_policies)]
    return {'facts': facts} if task.get('deferred') else {'facts': facts, **_answer(state, facts[0], task['source_text'])}


def _answer(state, facts, focus=None):
    answer, usage = dialogue.compose(state['message'], facts, state.get('history'), focus)
    return {'answer': str(answer), 'lookup': getattr(answer, 'lookup', ''), 'usage': usage}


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
    if any(source.get('url') for item in evidence.values() for fact in item.get('facts', []) for source in fact.get('sources') or []):
        # 这一轮已经联网查过，只注明来源，不再重复搜索。
        return {'facts': [], 'sources': sources, **result, 'answer': result['answer'] + web_note(state)}
    return {'facts': [], **supplement(state, call, result.pop('lookup', ''), {**result, 'sources': sources})}


def consult(task, state, call):
    from src.agents.advisor import run
    return run(task, state, call)
