"""调度器：并行只读任务、串行准备办理、逐项中断等待确认，结果不足时复盘一次。"""
import copy
import logging
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from src import telemetry, tools
from src.actions import decide_action, prepare_action
from src.agents.memory_agent import extract as extract_memory
from src.capabilities import CAPABILITIES, enabled
from src.errors import ServiceError, classify
from src.llm import sum_usage
from src.payment_methods import PAYMENT_METHODS
from src.planning import make_followup, make_plan
from src.receipts import CANCELLED, DEPENDENCY, facts_for, matches, response
from src.runtime_context import active_context, active_customer, active_profile, active_request

logger = logging.getLogger('support_agent.orchestrator')
TERMINAL = {'succeeded', 'failed', 'rejected', 'skipped', 'cancelled'}


def merge_results(left, right):
    return {**left, **right}


class State(TypedDict, total=False):
    user_id: str
    session_id: str
    request_id: str
    message: str
    history: list
    profile: dict
    context: dict
    knowledge_root: str
    plan: dict
    results: Annotated[dict, merge_results]
    work: list
    task: dict
    inputs: list
    actions: list
    event: dict
    usage: dict
    memory: dict
    memory_usage: dict
    reviewed: bool
    response: dict


def failure(exc):
    """展示给客户的原因：只使用我们写好的说明，其余异常转成通用说明并记录日志。"""
    if type(exc) is ValueError:
        return str(exc), 'INVALID_INPUT'
    if not isinstance(exc, ServiceError):
        logger.error('task failed', exc_info=exc)
    code, _, message = classify(exc)
    return message, code


def scope(state):
    return [(active_customer, active_customer.set(state['user_id'])),
            (active_profile, active_profile.set(state.get('profile', {}))),
            (active_context, active_context.set(state.get('context') or {})),
            (active_request, active_request.set(state['request_id']))]


def reset(tokens):
    for var, token in reversed(tokens):
        var.reset(token)


def plan_node(state):
    tokens = scope(state)
    notify('plan', 'running')
    try:
        plan, usage = make_plan(state['message'], state.get('history'), state.get('profile'))
    finally:
        reset(tokens)
    notify('plan', 'done', tasks=[{k: t[k] for k in ('task_id', 'operation', 'targets')} for t in plan['tasks']])
    return {'plan': plan, 'usage': usage, 'results': {}, 'actions': [], 'inputs': []}


def remember(state):
    """与规划并行提取长期偏好；失败只登记补写，不影响业务。"""
    if not enabled('memory'):
        return {'memory': {'candidates': []}}
    try:
        candidates, usage = extract_memory(state['message'])
        return {'memory': {'candidates': candidates}, 'memory_usage': usage}
    except Exception as exc:
        logger.warning('memory extraction postponed: %s', type(exc).__name__)
        return {'memory': {'candidates': [], 'retry': True}}


def notify(stage, status, **data):
    run = telemetry.active_run.get()
    if run:
        run.notify({'stage': stage, 'status': status, **data})


def schedule(state):
    results = dict(state.get('results', {}))
    updates, work = {}, []
    operations = {t['task_id']: t['operation'] for t in state['plan']['tasks']}
    for task in state['plan']['tasks']:
        tid = task['task_id']
        if tid in results and results[tid]['status'] != 'selected':
            continue
        deps = [results.get(i) for i in task['depends_on']]
        if any(r is None or r['status'] not in TERMINAL for r in deps):
            continue
        succeeded = [r for r in deps if r['status'] == 'succeeded']
        if len(succeeded) < len(deps) and not (task['operation'] == 'answer.explain' and succeeded):
            # 综合说明可以依据部分结果作答；全部失败时转述真正原因，已单独展示过的不重复。
            causes = [results[d].get('reason') for d in task['depends_on'] if operations[d] == 'knowledge.search' and results[d].get('reason')]
            updates[tid] = {'status': 'skipped', 'facts': [], 'trace': [], 'reason': causes[0] if causes else DEPENDENCY}
            results[tid] = updates[tid]
            continue
        targets = task['targets']
        if task.get('target_from'):
            targets = [r['order_id'] for r in results[task['target_from']].get('facts', []) if r.get('order_id') and not r.get('error')]
        kept, excluded, reasons = [], [], []
        for oid in targets:
            if any(facts_for(r, oid).get('error') for r in deps):
                excluded.append(oid)
                continue
            checks = [matches(c, facts_for(results[c['task']], oid), results[c['task']]) for c in task['conditions']]
            good = not checks or (all(x is True for x in checks) if task['condition_mode'] == 'all' else any(x is True for x in checks))
            (kept if good else excluded).append(oid)
            if not good:
                payment = next((facts_for(r, oid).get('payment_status') for r in deps if facts_for(r, oid).get('payment_status')), None)
                reason = ('已付款，无需再次支付' if payment == 'paid' else '已退款，不能再次支付') if task['operation'] == 'payment.prepare' and payment in {'paid', 'refunded'} else '缺少判断依据，未执行' if any(x is None for x in checks) else '条件未满足，未执行'
                reasons.append(f'订单 {oid}：{reason}')
        if targets and not kept:
            updates[tid] = {'status': 'skipped', 'facts': [], 'trace': [], 'reason': '；'.join(reasons) or '前置订单查询失败，未执行', 'excluded': excluded}
            results[tid] = updates[tid]
        elif task.get('target_from') and not targets:
            updates[tid] = {'status': 'skipped', 'facts': [], 'trace': [], 'reason': '上游没有符合条件的订单'}
            results[tid] = updates[tid]
        else:
            work.append({**task, 'targets': kept, 'excluded': excluded})
    return {'results': updates, 'work': work}


def dispatch(state):
    # Finish one read wave before serial preparation or any human interaction.
    reads = [t for t in state['work'] if t['intent'] == 'query']
    if reads:
        readers = [t for t in state['plan']['tasks'] if t['operation'] == 'answer.explain']
        shared = {k: state[k] for k in ('user_id', 'session_id', 'request_id', 'message', 'profile', 'context', 'knowledge_root') if k in state}
        return [Send('expert', {**shared, 'results': {d: state['results'][d] for d in task['depends_on']},
            **({'history': state.get('history')} if CAPABILITIES[task['operation']].agent in {'assistant', 'advisor', 'search', 'faq'} else {}),
            'task': {**task, 'deferred': any(task['task_id'] in r['depends_on'] for r in readers)}}) for task in reads]
    if state['inputs'] or any(a['status'] == 'pending' for a in state['actions']):
        return 'review'
    if state['work']:
        return 'prepare'
    return 'reflect' if gaps(state) else 'review'


def expert(state):
    task = state['task']
    tid, capability = task['task_id'], CAPABILITIES[task['operation']]
    trace, tokens = [], scope(state)
    notify('task', 'running', task_id=tid)

    def call(name, args, fn):
        with telemetry.span('execute_tool', name, capability.agent):
            value = fn(**args)
        trace.append({'task_id': tid, 'agent': capability.agent, 'tool': name, 'args': args, 'result': value})
        return value
    try:
        result = {'status': 'succeeded', 'trace': trace, 'excluded': task.get('excluded', []), **capability.run(task, state, call)}
        facts = result['facts']
        if facts and all(r.get('error') for r in facts):
            result['status'] = 'failed'
    except Exception as exc:
        reason, code = failure(exc)
        result = {'status': 'failed', 'facts': [], 'trace': trace, 'reason': reason, 'reason_code': code}
    finally:
        reset(tokens)
    notify('task', result['status'], task_id=tid)
    return {'results': {tid: result}}


def gaps(state):
    """需要复盘的结果：资料回答自认依据不足，或商品名没有对上。只检查一次，且不在办理流程中进行。"""
    if state.get('reviewed') or not enabled('review') or state['actions'] or state['inputs']:
        return []
    found = []
    for task in state['plan']['tasks']:
        result = state['results'].get(task['task_id'], {})
        if task['operation'] == 'answer.explain' and result.get('insufficient'):
            found.append(task['task_id'])
    return found


def reflect(state):
    """复盘：让规划 Agent 看到已有结果后补一次只读计划；没有新线索就保留原回答。"""
    tokens, missing = scope(state), gaps(state)
    done = [{'operation': t['operation'], 'query': t.get('query'), 'product_ref': t.get('product_ref'), 'targets': t['targets'], 'status': state['results'][t['task_id']]['status'],
        'result': str(state['results'][t['task_id']].get('answer') or [f.get('message') or [s['title'] for s in f.get('sources', [])] for f in state['results'][t['task_id']].get('facts', [])])[:300]}
        for t in state['plan']['tasks']]
    try:
        extra, usage = make_followup(state['message'], state.get('history'), state.get('profile'), state['plan'], done)
    except Exception as exc:
        logger.warning('review skipped: %s', type(exc).__name__)
        return {'reviewed': True}
    finally:
        reset(tokens)
    if not extra:
        return {'reviewed': True, 'usage': sum_usage(state.get('usage'), usage)}
    # 补查后的回答仍要看到原来的订单事实，否则会说“查不到这笔订单”。
    known = [d for t in state['plan']['tasks'] if t['task_id'] in missing for d in t['depends_on'] if any(f.get('order_id') for f in state['results'][d].get('facts', []))]
    for task in extra:
        if task['operation'] == 'answer.explain':
            task['depends_on'] = list(dict.fromkeys([*known, *task['depends_on']]))
    replaced = {tid: {**state['results'][tid], 'superseded': True} for tid in missing}
    return {'reviewed': True, 'usage': sum_usage(state.get('usage'), usage), 'results': replaced, 'plan': {**state['plan'], 'tasks': [*state['plan']['tasks'], *extra]}}


def prepare(state):
    task = state['work'][0]
    tid, op = task['task_id'], task['operation']
    tokens = scope(state)
    try:
        if op == 'escalate.ticket':
            token = active_request.set(state['request_id'] + ':' + tid)
            try:
                result = tools.escalate_to_human(task['reason'], task['source_text'])
            finally:
                active_request.reset(token)
            return {'results': {tid: {'status': 'succeeded', 'facts': [result], 'trace': [
                {'task_id': tid, 'agent': 'escalate', 'tool': 'escalate_to_human', 'args': {}, 'result': result}]}}}
        kind = 'payment' if op == 'payment.prepare' else 'refund'
        targets = task['targets']
        if not targets and kind == 'refund':
            with tools._session() as db:
                candidates = [{**tools.get_order_details(o.order_id), **tools.refund_eligibility(db, o.order_id)}
                    for o in db.query(tools.Order).filter_by(customer_id=state['user_id']).order_by(tools.Order.order_id)]
            candidates.sort(key=lambda o: (not o.get('eligible', False), o['order_id']))
            item = {'input_id': tid + '_orders', 'task_id': tid, 'type': 'orders', 'candidates': candidates}
            trace = [{'task_id': tid, 'agent': 'refund', 'tool': 'list_customer_orders', 'args': {}, 'result': candidates}]
            return {'results': {tid: {'status': 'awaiting_input', 'facts': [], 'trace': trace, 'kind': kind}}, 'inputs': [*state['inputs'], item]}
        if not targets:
            raise ValueError('缺少付款订单，请提供订单号')
        facts, trace, actions, inputs = [], [], list(state['actions']), list(state['inputs'])
        for oid in targets:
            try:
                row = tools.get_payment_status(oid) if kind == 'payment' else tools.check_refund_eligibility(oid)
                trace.append({'task_id': tid, 'agent': kind, 'tool': 'get_payment_status' if kind == 'payment' else 'check_refund_eligibility', 'args': {'order_id': oid}, 'result': row})
                if kind == 'payment' and 'status' in row:
                    row = {**row, 'payment_status': row['status']}
                if kind == 'payment' and row.get('status') == 'paid':
                    facts.append({**row, 'payment_status': 'paid', 'reason': '已付款，无需再次支付'})
                elif row.get('error') or (kind == 'refund' and not row.get('eligible')) or (kind == 'payment' and row.get('status') != 'pending'):
                    facts.append({**row, 'error': row.get('error') or row.get('reason') or ('已退款，不能再次支付' if row.get('status') == 'refunded' else '订单不符合支付条件')})
                elif kind == 'payment':
                    inputs.append({'input_id': tid + '_method_' + str(oid), 'task_id': tid, 'type': 'method',
                        'orders': [{'order_id': oid, 'amount': format(row['amount'], '.2f')}], 'methods': PAYMENT_METHODS})
                    facts.append({**row, 'payment_status': row['status']})
                else:
                    action = prepare_action(state['user_id'], state['session_id'], state['request_id'], tid + ':' + str(oid) + ':refund',
                        {'type': 'refund', 'order_id': oid, 'reason': task['reason']})
                    actions.append({**action, 'task_id': tid})
                    trace.append({'task_id': tid, 'agent': 'refund', 'tool': 'prepare_refund',
                        'args': {'order_id': oid, 'reason': task['reason']}, 'result': {'pending_action': action}})
                    facts.append(row)
            except Exception as exc:
                facts.append({'order_id': oid, 'error': failure(exc)[0], 'reason_code': 'PREPARATION_FAILED'})
        status = 'awaiting_input' if any(i['task_id'] == tid for i in inputs) else 'awaiting_confirmation' if any(a['task_id'] == tid and a['status'] == 'pending' for a in actions) else 'rejected' if any(f.get('error') for f in facts) else 'succeeded'
        return {'results': {tid: {'status': status, 'facts': facts, 'trace': trace, 'kind': kind, 'excluded': task.get('excluded', [])}}, 'actions': actions, 'inputs': inputs}
    except ValueError as exc:
        return {'results': {tid: {'status': 'rejected', 'facts': [], 'trace': [], 'reason': str(exc)}}}
    finally:
        reset(tokens)


def review(state):
    return {'response': response(state)}


def after_review(state):
    return 'wait' if state['inputs'] or any(a['status'] == 'pending' for a in state['actions']) else END


def wait(state):
    # Exactly one interrupt; preparation and execution live in separate nodes.
    return {'event': interrupt(state['response'])}


def apply_input(state):
    event = state['event']
    results, actions, inputs = copy.deepcopy(state['results']), copy.deepcopy(state['actions']), copy.deepcopy(state['inputs'])
    if event['type'] == 'decision':
        current = next(a for a in actions if a['status'] == 'pending')
        if current['action_id'] != event['action_id'] or inputs:
            raise ValueError('确认操作不匹配')
        done = decide_action(state['user_id'], state['session_id'], current['action_id'], event['decision'])
        current.update(done)
        tid = current['task_id']
        related = [a for a in actions if a['task_id'] == tid]
        if all(a['status'] != 'pending' for a in related):
            results[tid]['status'] = 'succeeded' if any(a['status'] == 'completed' for a in related) else 'cancelled' if any(a['status'] == 'cancelled' for a in related) else 'rejected'
        row = facts_for(results[tid], current['order_id'])
        if current['status'] == 'completed':
            if current['type'] == 'payment':
                row.update(payment_status='paid', method=current['parameters']['method'])
            else:
                row.update(refund_status='requested', eligible=False, reason='退款申请已记录，尚不代表到账')
        else:
            row['error'] = (current.get('result') or {}).get('reason', CANCELLED)
    else:
        item = next((i for i in inputs if i['input_id'] == event['input_id']), None)
        if item is None:
            raise ValueError('输入已失效')
        tid = item['task_id']
        if event['decision'] == 'cancel':
            inputs.remove(item)
            if item['type'] == 'method':
                facts_for(results[tid], item['orders'][0]['order_id'])['error'] = CANCELLED
            results[tid]['status'] = 'awaiting_input' if any(i['task_id'] == tid for i in inputs) else 'awaiting_confirmation' if any(a['task_id'] == tid and a['status'] == 'pending' for a in actions) else 'cancelled'
        elif item['type'] == 'method':
            method = event.get('method')
            if method not in PAYMENT_METHODS:
                raise ValueError('请选择列表中的支付方式')
            oid = item['orders'][0]['order_id']
            try:
                action = prepare_action(state['user_id'], state['session_id'], state['request_id'], tid + ':' + str(oid) + ':payment',
                    {'type': 'payment', 'order_id': oid, 'method': method})
                actions.append({**action, 'task_id': tid})
            except ValueError as exc:
                payment = tools.get_payment_status(oid)
                if payment.get('status') == 'paid':
                    facts_for(results[tid], oid).update(payment_status='paid', method=payment['method'], reason='已付款，无需再次支付')
                else:
                    results[tid]['facts'].append({'order_id': oid, 'error': str(exc)})
            inputs.remove(item)
            results[tid]['status'] = 'awaiting_input' if any(i['task_id'] == tid for i in inputs) else 'awaiting_confirmation' if any(a['task_id'] == tid and a['status'] == 'pending' for a in actions) else 'succeeded' if facts_for(results[tid], oid).get('payment_status') == 'paid' else 'rejected'
        else:
            ids = list(dict.fromkeys(event['order_ids']))
            allowed = {i['order_id'] for i in item['candidates']}
            if not ids or not set(ids) <= allowed:
                raise ValueError('所选订单不在候选集合中')
            # Store selection into the existing immutable task identity, not a new plan.
            plan = copy.deepcopy(state['plan'])
            next(t for t in plan['tasks'] if t['task_id'] == tid)['targets'] = ids
            results.pop(tid)
            inputs.remove(item)
            return {'plan': plan, 'results': {tid: {'status': 'selected', 'facts': [], 'trace': []}}, 'inputs': inputs}
    positions = {(task['task_id'], row.get('order_id')): (i, j)
        for i, task in enumerate(state['plan']['tasks'])
        for j, row in enumerate(results.get(task['task_id'], {}).get('facts', []))}
    actions.sort(key=lambda a: positions[(a['task_id'], a['order_id'])])
    return {'results': results, 'actions': actions, 'inputs': inputs}


def timed(name, fn):
    """办理类步骤同样计入工具耗时和进度。"""
    def run(state):
        tid = state['work'][0]['task_id'] if name == 'prepare' else None
        if tid:
            notify('task', 'running', task_id=tid)
        with telemetry.span('execute_tool', name, 'scheduler'):
            result = fn(state)
        if tid:
            notify('task', result['results'][tid]['status'], task_id=tid)
        return result
    return run


def build_workflow(checkpointer):
    graph = StateGraph(State)
    for name, fn in [('plan', plan_node), ('remember', remember), ('reflect', reflect), ('schedule', schedule), ('expert', expert), ('prepare', timed('prepare', prepare)), ('review', review), ('wait', wait), ('apply_input', timed('apply_input', apply_input))]:
        graph.add_node(name, fn)
    graph.add_edge(START, 'plan')
    graph.add_edge(START, 'remember')
    graph.add_edge(['plan', 'remember'], 'schedule')
    graph.add_edge('reflect', 'schedule')
    graph.add_conditional_edges('schedule', dispatch, ['expert', 'prepare', 'reflect', 'review'])
    graph.add_edge('expert', 'schedule')
    graph.add_edge('prepare', 'schedule')
    graph.add_conditional_edges('review', after_review, ['wait', END])
    graph.add_edge('wait', 'apply_input')
    graph.add_edge('apply_input', 'schedule')
    return graph.compile(checkpointer=checkpointer)
