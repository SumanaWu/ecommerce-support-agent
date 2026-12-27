"""一次请求内 Agent、模型、工具与重试的统一观测。只记录度量，不记录对话内容、参数或密钥。

字段命名参考 OpenTelemetry GenAI 语义约定（gen_ai.operation.name、gen_ai.usage.*）。
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import logging
import threading
import time

from sqlalchemy import func, select

logger = logging.getLogger('support_agent.telemetry')
MAX_MODEL_CALLS = 16
TURN_SECONDS = 90
active_run = ContextVar('active_run', default=None)
active_agent = ContextVar('active_agent', default='')
latest = {}  # (客户, 种类) → 本进程里最近一次执行，后台页面靠它看走到哪一步


class Run:
    """一次进程内执行；同一请求重试会产生新的 Run，按请求编号汇总。"""

    def __init__(self, user_id, request_id, kind='chat', listener=None):
        self.user_id, self.request_id, self.kind, self.listener = user_id, request_id, kind, listener
        self.started, self.deadline = time.monotonic(), time.monotonic() + TURN_SECONDS
        self.spans, self.open, self.lock, self.model_calls = [], {}, threading.Lock(), 0
        self.outcome, self.took = None, None
        turn = latest.get((user_id, 'chat'))  # 起标题在回复之后才开始，时间要接着这一轮算，不能从零开始
        self.shift = round((self.started - turn.started) * 1000) if turn and kind != 'chat' and turn.request_id == request_id else 0
        latest[user_id, kind] = self

    def add(self, **span):
        with self.lock:
            self.spans.append(span)

    def progress(self):
        """已完成和正在进行的每一段。"""
        now = self.shift + round((time.monotonic() - self.started) * 1000)
        with self.lock:
            return [{**s, 'running': False} for s in self.spans] + [{**s, 'duration_ms': now - s['offset_ms'], 'running': True} for s in self.open.values()]

    def reserve_model_call(self):
        """返回是否还可以调用模型；到上限时本轮直接收尾。"""
        with self.lock:
            if self.model_calls >= MAX_MODEL_CALLS or time.monotonic() >= self.deadline:
                return False
            self.model_calls += 1
            return True

    def tokens(self):
        with self.lock:
            return sum((s.get('input_tokens') or 0) + (s.get('output_tokens') or 0) for s in self.spans)

    def notify(self, event):
        if self.listener:
            try:
                self.listener(event)
            except Exception:
                logger.debug('progress listener failed', exc_info=True)


@contextmanager
def span(operation, name, agent=None):
    """记录一段执行。yield 的字典可补充 token、重试次数或错误代码。"""
    run, started, attributes = active_run.get(), time.monotonic(), {}
    token = active_agent.set(agent) if agent else None
    owner = active_agent.get()
    if run:
        with run.lock:
            run.open[id(attributes)] = {'operation': operation, 'name': name, 'agent': owner, 'offset_ms': run.shift + round((started - run.started) * 1000)}
    try:
        yield attributes
    except Exception as exc:
        attributes.setdefault('error', getattr(exc, 'code', None) or type(exc).__name__)
        raise
    finally:
        if token:
            active_agent.reset(token)
        if run:
            with run.lock:
                run.open.pop(id(attributes), None)
            run.add(operation=operation, name=name, agent=owner, offset_ms=run.shift + round((started - run.started) * 1000),
                duration_ms=round((time.monotonic() - started) * 1000), **attributes)


def save(run, outcome, session_factory):
    """观测写入失败不影响业务结果。"""
    from src.backend.db import RunSpan
    run.outcome, run.took = outcome, round((time.monotonic() - run.started) * 1000)
    try:
        with run.lock:
            spans = list(run.spans)
        spans.append({'operation': 'invoke_workflow', 'name': run.kind, 'agent': '', 'offset_ms': 0,
            'duration_ms': run.took, 'outcome': outcome})
        with session_factory() as db, db.begin():
            db.add_all([RunSpan(user_id=run.user_id, request_id=run.request_id, **s) for s in spans])
    except Exception:
        logger.exception('telemetry write failed')


def _totals(rows):
    models = [r for r in rows if r.operation == 'chat']
    tools = [r for r in rows if r.operation == 'execute_tool']
    # 记忆和会话标题不占客户等待的时间。
    runs = [r for r in rows if r.operation == 'invoke_workflow' and r.name not in {'memory', 'title', 'greeter'}]
    return {'duration_ms': sum(r.duration_ms for r in runs), 'model_calls': len(models), 'model_ms': sum(r.duration_ms for r in models),
        'tool_calls': len(tools), 'tool_ms': sum(r.duration_ms for r in tools), 'retries': sum(r.retries for r in rows),
        'input_tokens': sum(r.input_tokens for r in models), 'cached_tokens': sum(r.cached_tokens for r in models),
        'output_tokens': sum(r.output_tokens for r in models), 'errors': sum(bool(r.error) for r in rows if r.operation != 'invoke_workflow'),
        'outcome': runs[-1].outcome if runs else None}


def request_metrics(session_factory, user_id, request_id):
    from src.backend.db import RunSpan
    with session_factory() as db:
        rows = db.scalars(select(RunSpan).where(RunSpan.user_id == user_id, RunSpan.request_id == request_id).order_by(RunSpan.id)).all()
        return {'request_id': request_id, 'totals': _totals(rows), 'spans': [
            {k: getattr(r, k) for k in ('operation', 'name', 'agent', 'offset_ms', 'duration_ms', 'input_tokens', 'cached_tokens',
                'output_tokens', 'estimated_tokens', 'retries', 'error', 'outcome')} for r in rows]}


def live(session_factory, user_id):
    """这位客户最近一轮走到哪一步。正在处理的从内存读；重启之后读库里的上一轮，没有就返回 None。"""
    from src.backend.db import RunSpan
    if run := latest.get((user_id, 'chat')):
        same = [r for kind in ('chat', 'memory', 'title') if (r := latest.get((user_id, kind))) and r.request_id == run.request_id]
        return {'request_id': run.request_id, 'outcome': run.outcome, 'elapsed_ms': run.took if run.outcome else round((time.monotonic() - run.started) * 1000), 'spans': [s for r in same for s in r.progress()]}
    with session_factory() as db:
        last = db.scalar(select(RunSpan).where(RunSpan.user_id == user_id, RunSpan.operation == 'invoke_workflow', RunSpan.name == 'chat').order_by(RunSpan.id.desc()).limit(1))
    if last:
        spans = request_metrics(session_factory, user_id, last.request_id)['spans']
        return {'request_id': last.request_id, 'outcome': last.outcome, 'elapsed_ms': last.duration_ms, 'spans': [{**s, 'running': False} for s in spans if s['operation'] != 'invoke_workflow']}


def summary(session_factory, user_id=None, limit=200):
    """最近若干请求的耗时、token、重试与结果分布。"""
    from src.backend.db import RunSpan
    with session_factory() as db:
        recent = select(RunSpan.user_id, RunSpan.request_id, func.max(RunSpan.id).label('last')).group_by(RunSpan.user_id, RunSpan.request_id)
        if user_id:
            recent = recent.where(RunSpan.user_id == user_id)
        # 首页问候不是一轮对话，不拉低平均耗时。
        recent = recent.where(RunSpan.request_id.not_in(select(RunSpan.request_id).where(RunSpan.operation == 'invoke_workflow', RunSpan.name == 'greeter')))
        keys = db.execute(recent.order_by(func.max(RunSpan.id).desc()).limit(limit)).all()
        grouped, agents = [], {}
        for owner, request_id, _ in keys:
            rows = db.scalars(select(RunSpan).where(RunSpan.user_id == owner, RunSpan.request_id == request_id).order_by(RunSpan.id)).all()
            grouped.append(_totals(rows))
            for r in rows:
                if r.operation == 'chat':
                    item = agents.setdefault(r.agent or 'unknown', {'calls': 0, 'duration_ms': 0, 'input_tokens': 0, 'output_tokens': 0, 'errors': 0})
                    item['calls'] += 1
                    item['duration_ms'] += r.duration_ms
                    item['input_tokens'] += r.input_tokens
                    item['output_tokens'] += r.output_tokens
                    item['errors'] += bool(r.error)
    if not grouped:
        return {'requests': 0, 'outcomes': {}, 'agents': {}}
    durations = sorted(g['duration_ms'] for g in grouped)
    outcomes = {}
    for g in grouped:
        outcomes[g['outcome'] or 'unknown'] = outcomes.get(g['outcome'] or 'unknown', 0) + 1
    count = len(grouped)
    return {'requests': count, 'outcomes': outcomes, 'agents': agents,
        'duration_ms': {'p50': durations[(count - 1) // 2], 'p90': durations[min(count - 1, int(count * .9))], 'max': durations[-1]},
        **{k: sum(g[k] for g in grouped) for k in ('model_calls', 'tool_calls', 'retries', 'errors', 'input_tokens', 'cached_tokens', 'output_tokens')},
        'created_at': datetime.now(timezone.utc).isoformat()}
