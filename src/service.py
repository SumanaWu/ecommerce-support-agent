"""应用服务：请求幂等、会话边界、图执行与恢复、偏好写入和观测。"""
import json
import logging
import os
import re
import sqlite3
import threading
import weakref
from collections import defaultdict
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from sqlalchemy import func, select

from src import telemetry, tools
from src.backend.db import RequestRecord
from src.errors import ServiceError, classify
from src.dialogue import response_language
from src.memory import MEMORY_OBSERVATIONS_REQUIRED, history_messages
from src.preferences import honest, outcomes
from src.payment_methods import PAYMENT_METHODS
from src.storage import SupportStore

logger = logging.getLogger('support_agent.service')
WAITING = {'processing', 'awaiting_selection', 'awaiting_payment_method', 'awaiting_confirmation'}


class ConflictError(ValueError):
    pass


class SupportService:
    def __init__(self, path=None):
        path = Path(path or Path(os.environ.get('SUPPORT_DATA_DIR', str(Path(__file__).resolve().parents[1] / 'data'))) / 'memory.sqlite')
        self.store = SupportStore(path)
        import fcntl
        self.knowledge_lock = (path.parent / 'knowledge.lock').open('a')
        fcntl.flock(self.knowledge_lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        from src.knowledge import get_knowledge
        self.knowledge = get_knowledge(str(path.parent))
        self.locks, self.lock_guard = defaultdict(threading.RLock), threading.Lock()
        self.stopped = threading.Event()
        self.connection = sqlite3.connect(path.parent / 'checkpoints.sqlite', check_same_thread=False)
        self._close = weakref.finalize(self, self.connection.close)
        from src.orchestrator import build_workflow
        self.graph = build_workflow(SqliteSaver(self.connection))

    def lock_for(self, user_id):
        """同一客户串行，不同客户互不等待。"""
        with self.lock_guard:
            return self.locks[user_id]

    def start_background(self, interval=30):
        """应用入口调用：预热检索模型，并定期补写失败的偏好。"""
        def work():
            try:
                self.knowledge.encoder()
            except Exception as exc:
                logger.warning('encoder warmup skipped: %s', type(exc).__name__)
            while not self.stopped.is_set():
                try:
                    self.flush_memory()
                except Exception:
                    logger.exception('memory flush failed')
                self.stopped.wait(interval)
        threading.Thread(target=work, name='support-background', daemon=True).start()
        return self

    def close(self):
        self.stopped.set()
        self._close()
        self.knowledge_lock.close()

    def validate(self, *values):
        if any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', v) for v in values):
            raise ValueError('编号只允许1至64位字母、数字、下划线、短横线')

    def _scoped_response(self, user_id, response):
        records = list(response.get('actions') or []) + list((response.get('selection') or {}).get('candidates', []))
        records += (response.get('payment_selection') or {}).get('orders', [])
        records += [e['result'] for e in response.get('trace') or [] if isinstance(e.get('result'), dict) and not e['result'].get('error')]
        records += [i for i in response.get('order_results') or [] if i.get('amount') is not None]
        with tools._session() as session:
            if any(r.get('order_id') and not tools.owned_order(session, r['order_id'], user_id) for r in records):
                return {**response, 'status': 'failed', 'reply': '订单不存在或无权访问',
                        'trace': [], 'actions': [], 'current_action': None, 'selection': None,
                        'payment_selection': None, 'pending_inputs': [], 'tasks': [], 'order_results': [], 'order_cards': [], 'body': '', 'recent_order_ids': []}
        return response

    def _load(self, user_id, request_id):
        with tools._session() as s:
            row = s.get(RequestRecord, (user_id, request_id))
            if row is None:
                return None
            return {'input': json.loads(row.input_data), 'response': self._scoped_response(user_id, json.loads(row.response)) if row.response else None,
                    'session_id': row.session_id}

    def _save(self, user_id, request_id, response):
        with tools._session() as s, s.begin():
            row = s.get(RequestRecord, (user_id, request_id))
            row.response = json.dumps(response, ensure_ascii=False)
            row.tokens = (response.get('usage') or {}).get('total_tokens') or 0

    def snapshot(self, user_id, session_id):
        self.validate(user_id, session_id)
        with tools._session() as s:
            rows = s.scalars(select(RequestRecord).where(RequestRecord.user_id == user_id,
                RequestRecord.session_id == session_id, RequestRecord.kind == 'chat')
                .order_by(RequestRecord.created_at.desc()).limit(50)).all()
            total = s.scalar(select(func.sum(RequestRecord.tokens)).where(RequestRecord.user_id == user_id,
                RequestRecord.session_id == session_id, RequestRecord.kind == 'chat')) or 0
            recent = self.store.load_session(user_id, session_id).get('recent_order_ids', [])
            turns = []
            for row in reversed(rows):
                source = json.loads(row.input_data)
                result = self._scoped_response(user_id, json.loads(row.response)) if row.response else {'reply': '正在处理', 'agent': '', 'status': 'processing'}
                turn = {'user': source['message'], 'request_id': row.request_id, **result}
                turns.append(turn)
                ids = result.get('recent_order_ids')
                if ids is not None:
                    recent = ids
        self.store.save_session(user_id, session_id, {'recent_order_ids': recent})
        return {'turns': turns, 'recent_order_ids': recent, 'last_order_id': recent[0] if len(recent) == 1 else None, 'total_tokens': total}

    def orders(self, user_id):
        """客户本人全部订单的当前信息，供界面显示商品名和常用问题。"""
        self.validate(user_id)
        with tools._session() as s:
            rows = s.execute(select(tools.Order, tools.Payment).outerjoin(tools.Payment, tools.Payment.order_id == tools.Order.order_id).where(
                tools.Order.customer_id == user_id).order_by(tools.Order.order_id)).all()
            return {o.order_id: {'item': o.item, 'order_date': o.order_date.isoformat(), 'order_status': o.status, 'amount': o.amount,
                'payment_status': p.status if p else None} for o, p in rows}

    def sessions(self, user_id, limit=20):
        """最近会话：标题取首条消息，按最后活动排序。"""
        self.validate(user_id)
        with tools._session() as s:
            chats = s.query(RequestRecord.session_id, func.count().label('turns'), func.min(RequestRecord.created_at).label('first'), func.max(RequestRecord.created_at).label('last')).filter(
                RequestRecord.user_id == user_id, RequestRecord.kind == 'chat').group_by(RequestRecord.session_id).order_by(func.max(RequestRecord.created_at).desc()).limit(limit).all()
            rows = []
            for session_id, turns, first, last in chats:
                record = s.scalars(select(RequestRecord).where(RequestRecord.user_id == user_id, RequestRecord.session_id == session_id,
                    RequestRecord.kind == 'chat', RequestRecord.created_at == first)).first()
                rows.append({'session_id': session_id, 'title': json.loads(record.input_data)['message'][:40], 'turns': turns, 'updated_at': last.isoformat()})
        return rows

    def _context(self, payload):
        """供规划理解指代的结构化事实：近期订单、已办事项、六轮以前的诉求和在售品类。"""
        done = [t for t in payload['turns'] if t['status'] == 'completed']
        orders, actions = [], []
        for turn in done:
            for oid in turn.get('recent_order_ids') or []:
                orders = [o for o in orders if o != oid] + [oid]
            actions += [{k: a[k] for k in ('order_id', 'type', 'status')} for a in turn.get('actions') or [] if a['status'] != 'pending']
        return {'recent_orders': orders[-8:], 'actions': actions[-6:], 'earlier': [t['user'][:60] for t in done[:-6]][-10:], 'catalog': self.catalog()}

    def catalog(self):
        """在售品类，供规划对应客户的说法和界面生成示例；资料库读不到时照常规划。"""
        from src.knowledge import get_knowledge
        try:
            return get_knowledge(str(Path(self.store.path).parent)).categories('product')
        except Exception as exc:
            logger.warning('catalog unavailable: %s', type(exc).__name__)
            return []

    def _config(self, user_id, session_id, request_id):
        return {'configurable': {'thread_id': uuid5(NAMESPACE_URL, json.dumps([user_id, session_id, request_id])).hex}, 'recursion_limit': 1000}

    def _invoke(self, value, config):
        for attempt in range(2):
            try:
                return self.graph.invoke(value, config, durability='sync')
            except Exception as exc:
                logger.warning('graph interrupted: %s', type(exc).__name__, exc_info=not isinstance(exc, ServiceError))
                state = self.graph.get_state(config)
                if 'plan' not in state.values:
                    code, _, message = classify(exc)
                    raise ServiceError(message, code) from exc
                if attempt:
                    raise RuntimeError('处理暂未完成，请继续原请求。') from exc
                interruptions = [i for task in state.tasks for i in task.interrupts]
                if state.values and not interruptions:
                    value = None

    def _graph_result(self, user_id, session_id, request_id, result):
        response = {**result['response'], 'user_id': user_id,
                    'session_id': session_id, 'request_id': request_id}
        inputs = response['pending_inputs']
        orders = next((i for i in inputs if i['type'] == 'orders'), None)
        method = next((i for i in inputs if i['type'] == 'method'), None)
        response['selection'] = {**orders, 'recent_order_ids': self.store.load_session(user_id, session_id).get('recent_order_ids', [])} if orders else None
        response['payment_selection'] = method
        ids = list(dict.fromkeys(i for t in response['tasks'] for i in [*(f['order_id'] for f in t.get('facts', []) if f.get('order_id') and not f.get('error')), *t.get('orders', [])]))
        if ids:
            response['recent_order_ids'] = ids
        self._save(user_id, request_id, response)
        if response['status'] == 'completed':
            memory = result.get('memory') or {}
            response['memory'] = {'status': 'pending', 'candidates': memory.get('candidates', []), **({'retry': True} if memory.get('retry') else {})}
            self._save(user_id, request_id, response)
            self._apply_memory(user_id, request_id, response)
        return response

    def _apply_memory(self, user_id, request_id, response):
        """写入偏好；失败登记补写，已完成的业务回复不受影响。"""
        item = response.get('memory', {})
        if item.get('status') != 'pending':
            return
        created = self._created(user_id, request_id)
        try:
            if item.pop('retry', False):
                self.store.queue_memory(user_id, request_id, None, created, 'extract')
                item['status'] = 'queued'
            else:
                self.store.apply_memories(user_id, request_id, item['candidates'], created)
                item['status'] = 'applied'
            self._tell_memory(user_id, request_id, response)
            self._save(user_id, request_id, response)
        except Exception as exc:
            logger.exception('Memory write postponed: %s', request_id)
            try:
                self.store.queue_memory(user_id, request_id, item['candidates'], created, type(exc).__name__)
            except Exception:
                logger.exception('Memory queue unavailable')

    def _tell_memory(self, user_id, request_id, response):
        """偏好是否生效以数据库为准。没有业务任务的回复直接写明，其余放在 memory.notes。"""
        item = response['memory']
        english = response_language(self._load(user_id, request_id)['input']['message'], self.store.profile(user_id)) == 'en'
        if item['status'] == 'queued':
            item['notes'] = ['The preference will be recorded shortly.' if english else '偏好稍后补记，结果可在“我的偏好”查看。']
        else:
            item['notes'] = outcomes(item['candidates'], self.store.memories(user_id), MEMORY_OBSERVATIONS_REQUIRED, english)
        if not response.get('tasks'):
            for field in ('reply', 'body'):
                if response.get(field):
                    response[field] = honest(response[field], item['notes'], english)

    def _created(self, user_id, request_id):
        with tools._session() as db:
            moment = db.get(RequestRecord, (user_id, request_id)).created_at
        # SQLite 取回的时间不带时区；统一成 UTC，才能与页面修改的时间比较先后。
        from datetime import timezone
        return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).isoformat()

    def flush_memory(self):
        """执行到期的补写。证据按请求编号去重，重复执行不会重复计数。"""
        from src.agents.memory_agent import extract
        done = 0
        for job in self.store.due_memory_jobs():
            user_id, request_id = job['user_id'], job['request_id']
            try:
                with self.lock_for(user_id):
                    record = self._load(user_id, request_id)
                    candidates = job['candidates'] if job['candidates'] is not None else extract(record['input']['message'])[0]
                    self.store.apply_memories(user_id, request_id, candidates, job['created_at'])
                    if record['response']:
                        response = {**record['response'], 'memory': {'status': 'applied', 'candidates': candidates}}
                        self._tell_memory(user_id, request_id, response)
                        self._save(user_id, request_id, response)
                    self.store.finish_memory_job(job)
                done += 1
            except Exception as exc:
                self.store.finish_memory_job(job, type(exc).__name__)
        return done

    def chat(self, user_id, session_id, message, request_id=None, listener=None):
        request_id = request_id or uuid4().hex
        session_id = session_id or (self._load(user_id, request_id) or {}).get('session_id') or uuid4().hex
        self.validate(user_id, session_id, request_id)
        if not message.strip() or len(message) > 2000:
            raise ValueError('消息需为1至2000个字符')
        with self.lock_for(user_id):
            old = self._load(user_id, request_id)
            source = {'message': message, 'session_id': session_id}
            if old:
                if old['input'] != source:
                    raise ConflictError('请求编号已用于其他内容')
                if old['response'] and old['response']['status'] != 'processing' and not old['response'].get('retryable'):
                    self._apply_memory(user_id, request_id, old['response'])
                    return old['response']
            else:
                if any(t['status'] in WAITING for t in self.snapshot(user_id, session_id)['turns']):
                    raise ConflictError('请先完成当前操作的确认或取消')
                with tools._session() as db, db.begin():
                    db.add(RequestRecord(user_id=user_id, request_id=request_id, session_id=session_id,
                        kind='chat', input_data=json.dumps(source)))
            config = self._config(user_id, session_id, request_id)
            state = self.graph.get_state(config)
            payload = self.snapshot(user_id, session_id)
            recent = [t for t in payload['turns'] if t['status'] == 'completed'][-6:]
            run = telemetry.Run(user_id, request_id, 'chat', listener)
            token, outcome = telemetry.active_run.set(run), 'failed'
            try:
                value = None if state.values else {'user_id': user_id, 'session_id': session_id,
                    'request_id': request_id, 'message': message, 'history': history_messages(recent), 'context': self._context(payload),
                    'profile': self.store.profile(user_id), 'knowledge_root': str(Path(self.store.path).parent)}
                pending = None
                interruptions = [i for task in state.tasks for i in task.interrupts]
                if interruptions:
                    with tools._session() as db:
                        records = db.scalars(select(RequestRecord).where(RequestRecord.user_id == user_id,
                            RequestRecord.session_id == session_id, RequestRecord.kind == 'decision', RequestRecord.response.is_(None))).all()
                        for row in records:
                            event = json.loads(row.input_data)
                            if event.pop('chat_request_id') != request_id:
                                continue
                            if event['type'] != 'decision' and not event.get('input_id'):
                                candidates = [i for i in interruptions[0].value['pending_inputs'] if i['type'] == event['type']]
                                if len(candidates) != 1:
                                    continue
                                event['input_id'] = candidates[0]['input_id']
                            pending, value = row.request_id, Command(resume=event)
                            break
                result = self._invoke(value, config)
                response = self._graph_result(user_id, session_id, request_id, result)
                if pending:
                    self._save(user_id, pending, response)
                outcome = response['status']
                return response
            except Exception as exc:
                if 'plan' in self.graph.get_state(config).values:
                    # 已进入办理：保持占用，避免用户另发请求造成重复执行。
                    outcome = 'processing'
                    self._save(user_id, request_id, {'status': 'processing',
                        'reply': '本次处理尚未完成，请继续处理原请求。', 'agent': 'assistant', 'trace': [], 'usage': {}})
                else:
                    # 还没有任何业务动作：允许原样重试，也允许直接发新消息。
                    code, _, reason = classify(exc)
                    self._save(user_id, request_id, {'status': 'failed', 'retryable': True, 'reason_code': code, 'reply': reason,
                        'agent': 'assistant', 'trace': [], 'usage': {}, 'request_id': request_id})
                raise
            finally:
                telemetry.active_run.reset(token)
                telemetry.save(run, outcome, tools._session)

    def abandon(self, user_id, session_id, request_id):
        """放弃一条规划失败的消息；还没有任何业务动作，因此只关闭重试入口。"""
        with self.lock_for(user_id):
            response = self.get_request(user_id, session_id, request_id)
            if not response.get('retryable'):
                raise ConflictError('这条请求不能放弃')
            response = {**response, 'retryable': False, 'abandoned': True}
            self._save(user_id, request_id, response)
        return response

    def _submit(self, user_id, session_id, chat_request_id, request_id, event, listener=None):
        self.validate(user_id, session_id, chat_request_id, request_id)
        if event['decision'] not in ({'confirm', 'cancel'} if event['type'] == 'decision' else {'submit', 'cancel'}):
            raise ValueError('无效决定')
        with self.lock_for(user_id):
            base = self.get_request(user_id, session_id, chat_request_id)
            old = self._load(user_id, request_id)
            source = {'chat_request_id': chat_request_id, **event}
            if old:
                if old['input'] != source or old['session_id'] != session_id:
                    raise ConflictError('请求编号已用于其他内容')
                if old['response']:
                    return old['response']
            if event['type'] == 'decision':
                current = base.get('current_action')
                if not current or current['action_id'] != event['action_id']:
                    if any(a['action_id'] == event['action_id'] and a['status'] != 'pending' for a in base.get('actions', [])):
                        return base
                    raise ConflictError('确认操作已变化')
            else:
                candidates = [i for i in base.get('pending_inputs', []) if i['type'] == event['type'] and (not event.get('input_id') or i['input_id'] == event['input_id'])]
                if len(candidates) != 1:
                    raise ConflictError('请选择明确的输入项')
                event = {**event, 'input_id': candidates[0]['input_id']}
                if event['type'] == 'method' and event['decision'] == 'submit' and event.get('method') not in PAYMENT_METHODS:
                    raise ValueError('请选择列表中的支付方式')
                if event['type'] == 'orders' and event['decision'] == 'submit':
                    ids = event['order_ids']
                    if not ids:
                        raise ValueError('请至少选择一笔订单')
                    if not set(ids) <= {i['order_id'] for i in candidates[0]['candidates']}:
                        raise ConflictError('所选订单不在候选集合中')
            if not old:
                with tools._session() as db, db.begin():
                    db.add(RequestRecord(user_id=user_id, request_id=request_id, session_id=session_id,
                        kind='decision', input_data=json.dumps(source)))
            config = self._config(user_id, session_id, chat_request_id)
            state = self.graph.get_state(config)
            interruptions = [i for task in state.tasks for i in task.interrupts]
            if old and interruptions:
                waiting = interruptions[0].value
                consumed = ((event['type'] == 'decision' and (waiting.get('current_action') or {}).get('action_id') != event['action_id'])
                    or (event['type'] != 'decision' and not any(i['input_id'] == event['input_id'] for i in waiting.get('pending_inputs', []))))
                if consumed:
                    response = self._graph_result(user_id, session_id, chat_request_id, state.values)
                    self._save(user_id, request_id, response)
                    return response
            run = telemetry.Run(user_id, chat_request_id, 'decision', listener)
            token, outcome = telemetry.active_run.set(run), 'processing'
            try:
                result = self._invoke(Command(resume=event), config)
                outcome = result['response']['status']
            except RuntimeError:
                self._save(user_id, chat_request_id, {**base, 'status': 'processing'})
                raise
            finally:
                telemetry.active_run.reset(token)
                telemetry.save(run, outcome, tools._session)
            response = self._graph_result(user_id, session_id, chat_request_id, result)
            self._save(user_id, request_id, response)
            return response

    def get_request(self, user_id, session_id, request_id):
        self.validate(user_id, session_id, request_id)
        record = self._load(user_id, request_id)
        if not record or record['session_id'] != session_id or 'message' not in record['input']:
            raise ConflictError('请求不存在')
        return record['response'] or {'status': 'processing', 'request_id': request_id}

    def resume(self, user_id, session_id, chat_request_id, request_id, action_id, decision):
        return self._submit(user_id, session_id, chat_request_id, request_id,
            {'type': 'decision', 'action_id': action_id, 'decision': decision})

    def select_orders(self, user_id, session_id, chat_request_id, request_id, decision, order_ids, input_id=None):
        return self._submit(user_id, session_id, chat_request_id, request_id,
            {'type': 'orders', 'decision': decision, 'order_ids': order_ids, 'input_id': input_id})

    def select_payment_method(self, user_id, session_id, chat_request_id, request_id, decision, method=None, input_id=None):
        return self._submit(user_id, session_id, chat_request_id, request_id,
            {'type': 'method', 'decision': decision, 'method': method, 'input_id': input_id})

    def request_metrics(self, user_id, session_id, request_id):
        self.get_request(user_id, session_id, request_id)
        return telemetry.request_metrics(tools._session, user_id, request_id)

    def metrics_summary(self, user_id=None, limit=200):
        return telemetry.summary(tools._session, user_id, limit)
