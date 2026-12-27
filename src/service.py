"""应用服务：请求去重、会话边界、流程执行、按钮办理、记忆学习和观测。"""
from collections import defaultdict
from contextvars import copy_context
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import threading
import weakref
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Waiting
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5

from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import func, select

from src import greeting, slips, telemetry, tools
from src.agents import greeter, lead, title
from src.agents.desk import TOOLS
from src.agents.team import enabled
from src.backend.db import Turn
from src.context import history_messages, plain
from src.customers import NAMED, get_customers
from src.errors import classify
from src.llm import get_llm
from src.preferences import moment
from src.storage import SupportStore

logger = logging.getLogger('support_agent.service')
SAID = ('chat', 'follow')
GREETING_KEPT, GREETING_RETRY = timedelta(minutes=30), timedelta(minutes=1)  # 情况没变时问候用多久；没写成时隔多久再试
MEMORY_WAIT = .5  # 回复已经写好时，最多再等记忆 Agent 这么久
TITLE_EVERY = 4  # 前两轮之后，隔这么多轮才重起一次标题
STATES = {'open': '客户还没点按钮，没有办理', 'done': '客户点了确认，已办理', 'cancelled': '没有办理，已取消', 'rejected': '没有办成'}
REFUNDED = {'cancel': '客户点了确认，订单已取消，款已直接退回，到账时间看付款渠道', 'direct': '客户点了确认，已经直接退款，到账时间看付款渠道', 'review': '客户点了确认，申请已记录，等审核回复，还没有退款'}


class ConflictError(ValueError):
    pass


def outcome(slip):
    """一张单子后来怎样了，写给模型看。编号客户在小票上看得到，问起来要答得出。"""
    result, state = slip['result'], STATES[slip['status']]
    if (slip['kind'], slip['status']) == ('refund', 'done'):
        state = REFUNDED[slip['route']]
    return slips.KINDS[slip['kind']] + (f" 订单 {slip['order_id']}" if slip['order_id'] else '') + '：' + state + (f"，编号 {result['ticket_id']}" if result.get('ticket_id') else '') + (f"，{result['reason']}" if result.get('reason') else '')


class SupportService:
    def __init__(self, path=None):
        path = Path(path or Path(os.environ.get('SUPPORT_DATA_DIR', str(Path(__file__).resolve().parents[1] / 'data'))) / 'memory.sqlite')
        self.store, self.root = SupportStore(path), str(path.parent)
        import fcntl
        self.knowledge_lock = (path.parent / 'knowledge.lock').open('a')
        fcntl.flock(self.knowledge_lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        from src.knowledge import get_knowledge
        self.knowledge, self.customers = get_knowledge(self.root), get_customers(self.root)
        self.locks, self.lock_guard = defaultdict(threading.RLock), threading.Lock()
        self.stopped, self.learners = threading.Event(), ThreadPoolExecutor(4, thread_name_prefix='background')
        self.naming = set()  # 正在起标题的会话，侧栏据此知道要不要再刷新
        self.greeting_now = {}  # 正在写问候的会话 → 换一批之前的那份
        self.connection = sqlite3.connect(path.parent / 'runs.sqlite', check_same_thread=False)
        self._close = weakref.finalize(self, self.connection.close)
        from src.orchestrator import build_workflow
        self.saver = SqliteSaver(self.connection)
        self.graph = build_workflow(self.saver)

    def lock_for(self, user_id):
        """同一客户串行，不同客户互不等待。"""
        with self.lock_guard:
            return self.locks[user_id]

    def start_background(self, interval=30):
        """应用入口调用：预热模型客户端和检索模型，并定期补学失败的记忆。"""
        def work():
            try:
                get_llm()
                self.knowledge.encoder()
                self.knowledge.outline()
            except Exception as exc:
                logger.warning('warmup skipped: %s', type(exc).__name__)
            while not self.stopped.is_set():
                try:
                    self.catch_up()
                except Exception:
                    logger.exception('memory catch-up failed')
                self.stopped.wait(interval)
        threading.Thread(target=work, name='support-background', daemon=True).start()
        return self

    def close(self):
        self.stopped.set()
        self.learners.shutdown(wait=True)
        self._close()
        self.knowledge_lock.close()

    def validate(self, *values):
        if any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', v) for v in values):
            raise ValueError('编号只允许1至64位字母、数字、下划线、短横线')

    # 读取 -----------------------------------------------------------------
    def orders(self, user_id):
        """客户本人全部订单的当前状态，并对上资料库里的商品名和品类。"""
        self.validate(user_id)
        return {o['order_id']: {**o, 'product': self.knowledge.product(o['sku'], o['item'])} for o in tools.orders(user_id)}

    def catalog(self):
        return self.knowledge.categories('product')

    def _load(self, user_id, request_id):
        with tools._session() as s:
            row = s.get(Turn, (user_id, request_id))
            return row and {'message': row.message, 'session_id': row.session_id, 'kind': row.kind, 'created_at': row.created_at, 'memory': json.loads(row.memory) if row.memory else [],
                'response': json.loads(row.response) if row.response else None}

    def _save(self, user_id, request_id, response):
        with tools._session() as s, s.begin():
            slips._begin(s)
            row = s.get(Turn, (user_id, request_id))
            row.response, row.tokens = json.dumps(response, ensure_ascii=False), response.get('tokens') or 0

    def _present(self, user_id, session_id, rows):
        """单子的状态以业务库为准，每次读取时现查。"""
        mine = defaultdict(list)
        for slip in slips.listed(user_id, session_id, [r['request_id'] for r in rows]):
            mine[slip['request_id']].append(slip)
        return [{**r, 'slips': mine[r['request_id']]} for r in rows]

    def snapshot(self, user_id, session_id, limit=50):
        self.validate(user_id, session_id)
        with tools._session() as s:
            where = (Turn.user_id == user_id, Turn.session_id == session_id, Turn.kind.in_(SAID))
            rows = s.scalars(select(Turn).where(*where).order_by(Turn.created_at.desc()).limit(limit)).all()
            total = s.scalar(select(func.sum(Turn.tokens)).where(*where)) or 0
            turns = [{'user': r.message, 'kind': r.kind, 'request_id': r.request_id, 'created_at': r.created_at.isoformat(), 'memory': json.loads(r.memory) if r.memory else [], **(json.loads(r.response) if r.response else {'status': 'processing', 'reply': ''})} for r in reversed(rows)]
        return {'turns': self._present(user_id, session_id, turns), 'total_tokens': total}

    def sessions(self, user_id, limit=20):
        """最近会话，按最后活动排序。客户起过名就用他的；否则由模型概括，还没概括好时先用首条消息。"""
        self.validate(user_id)
        titles = self.store.titles(user_id) | self.store.names(user_id)
        with tools._session() as s:
            chats = s.query(Turn.session_id, func.count().label('turns'), func.min(Turn.created_at).label('first'), func.max(Turn.created_at).label('last')).filter(
                Turn.user_id == user_id, Turn.kind == 'chat').group_by(Turn.session_id).order_by(func.max(Turn.created_at).desc()).limit(limit).all()
            return [{'session_id': i, 'title': titles.get(i) or s.scalar(select(Turn.message).where(Turn.user_id == user_id, Turn.session_id == i, Turn.kind == 'chat', Turn.created_at == first))[:40],
                'turns': turns, 'updated_at': last.isoformat()} for i, turns, first, last in chats]

    def rename(self, user_id, session_id, name):
        """给过去的会话起名字，清空就换回自动概括的。"""
        self.validate(user_id, session_id)
        self.store.rename(user_id, session_id, ' '.join(name.split())[:title.MOST])

    def get_request(self, user_id, session_id, request_id):
        self.validate(user_id, session_id, request_id)
        record = self._load(user_id, request_id)
        if not record or record['session_id'] != session_id or record['kind'] not in SAID:
            raise ConflictError('请求不存在')
        response = record['response'] or {'status': 'processing', 'reply': ''}
        return self._present(user_id, session_id, [{**response, 'memory': record['memory'], 'request_id': request_id, 'session_id': session_id, 'user_id': user_id}])[0]

    def context(self, user_id, session_id):
        """上下文记忆：助手在这次会话里还记得什么。"""
        turns, since = self.snapshot(user_id, session_id)['turns'], self.store.cleared_at(user_id, session_id)
        done = [t for t in turns if t['status'] == 'completed' and (not since or moment(t['created_at']) > since)]
        plainly = [{'user': t['user'] or '（系统通知：客户点了按钮）', 'reply': plain(t['reply'], [s['id'] for s in t.get('sources') or []]),
            'after': '；'.join('现在：' + outcome(s) for s in t['slips']),
            'acts': [{'name': s['tool'], 'args': s['input'], 'result': s['output']} for s in t.get('steps') or [] if s['ok'] and s['tool'] in TOOLS and TOOLS[s['tool']].settles]} for t in done]
        history, earlier = history_messages(plainly)
        mine = {o['order_id'] for o in tools.orders(user_id)}

        def about(turn):
            """这一轮谈到的订单：客户自己写出的编号、单子和卡片。整张清单不算谈到哪一笔。"""
            cards = [c['order_id'] for c in turn.get('order_cards') or []]
            return [i for i in [*map(int, re.findall(r'\d+', turn['user'])), *(s['order_id'] for s in turn['slips']), *(cards if len(cards) <= 3 else [])] if i in mine]
        return {'history': history, 'earlier': earlier, 'turns': len(done), 'recent': sum(m.type == 'human' for m in history),
            'talked': list(dict.fromkeys(i for t in done for i in about(t))),
            'orders': list(dict.fromkeys(i for t in reversed(done) for i in [*(s['order_id'] for s in t['slips'] if s['order_id']), *(c['order_id'] for c in t.get('order_cards') or [])])),
            'slips': [s for t in done for s in t['slips'] if s['kind'] != 'choose']}

    # 对话 -----------------------------------------------------------------
    def chat(self, user_id, session_id, message, request_id=None, language='中文', listener=None):
        """language 是界面语言，客户自己没有指定时用它回答。"""
        request_id = request_id or uuid4().hex
        session_id = session_id or (self._load(user_id, request_id) or {}).get('session_id') or uuid4().hex
        self.validate(user_id, session_id, request_id)
        if not message.strip() or len(message) > 2000:
            raise ValueError('消息需为1至2000个字符')
        with self.lock_for(user_id):
            old = self._load(user_id, request_id)
            if old:
                if (old['message'], old['session_id'], old['kind']) != (message, session_id, 'chat'):
                    raise ConflictError('请求编号已用于其他内容')
                if old['response'] and not old['response'].get('retryable'):
                    return self.get_request(user_id, session_id, request_id)
            else:
                self._open(user_id, session_id, request_id, 'chat', message)
            learning = self._learn_soon(user_id, session_id, request_id)
            self._answer(user_id, session_id, request_id, language, message=message, listener=listener)
            if self._title_due(user_id, session_id):
                self.naming.add((user_id, session_id))
                self.learners.submit(self._name_session, user_id, session_id, request_id, language)
            if learning:
                try:
                    learning.result(MEMORY_WAIT)
                except Waiting:
                    pass  # 学完会自己记到这条回复上
            return self.get_request(user_id, session_id, request_id)

    def _reply_language(self, user_id, session_id, language):
        """客户明确指定过的语言优先，否则跟界面一致。"""
        chosen = self.store.session_wishes(user_id, session_id).get('language') or self.store.settings(user_id).get('language')
        return chosen['value'] if chosen else language

    def _title_due(self, user_id, session_id):
        """话题多在头两轮就定了，之后隔几轮看一次；还没有标题时每轮都试。客户自己起过名的不用再起。"""
        if session_id in self.store.names(user_id):
            return False
        with tools._session() as db:
            turns = db.scalar(select(func.count()).select_from(Turn).where(Turn.user_id == user_id, Turn.session_id == session_id, Turn.kind == 'chat'))
        return session_id not in self.store.titles(user_id) or turns <= 2 or turns % TITLE_EVERY == 0

    def _name_session(self, user_id, session_id, request_id, language):
        """回复之后在后台更新会话标题。没起成就留着原来的，下一轮再试。"""
        run = telemetry.Run(user_id, request_id, title.NAME)
        token = telemetry.active_run.set(run)
        try:
            turns = [t for t in self.snapshot(user_id, session_id, title.TURNS)['turns'] if t['status'] == 'completed' and t['user']]
            if turns and (name := title.summarize(turns, self.store.titles(user_id).get(session_id, ''), self._reply_language(user_id, session_id, language))):
                self.store.set_title(user_id, session_id, name)
        except Exception as exc:
            logger.warning('title skipped: %s', type(exc).__name__)
        finally:
            self.naming.discard((user_id, session_id))
            telemetry.active_run.reset(token)
            telemetry.save(run, title.NAME, tools._session)

    def _open(self, user_id, session_id, request_id, kind, message):
        with tools._session() as db, db.begin():
            db.add(Turn(user_id=user_id, request_id=request_id, session_id=session_id, kind=kind, message=message))

    def _answer(self, user_id, session_id, request_id, language, message='', event='', listener=None):
        """跑一遍流程并保存回复。中途失败时保留进度：重试会从断点继续，也可以直接发新消息。"""
        config = {'configurable': {'thread_id': uuid5(NAMESPACE_URL, json.dumps([user_id, session_id, request_id])).hex}, 'recursion_limit': 60}
        run = telemetry.Run(user_id, request_id, 'chat', listener)
        token, outcome = telemetry.active_run.set(run), 'failed'
        try:
            value = None
            if not self.graph.get_state(config).values:
                known, wanted = self.context(user_id, session_id), (self.store.settings(user_id), self.store.session_wishes(user_id, session_id))
                value = {'user_id': user_id, 'session_id': session_id, 'request_id': request_id, 'root': self.root, 'message': message, 'event': event,
                    'language': self._reply_language(user_id, session_id, language), 'history': known['history'], 'earlier': known['earlier'], 'talked': known['talked'], 'opening': self.store.greeting(user_id, session_id), 'preferences': lead.wishes(*wanted), 'likes': lead.likes(*wanted)}
            response = self.graph.invoke(value, config, durability='sync')['response']
            outcome = 'completed'
            self._save(user_id, request_id, {**response, 'tokens': run.tokens()})
            self.saver.delete_thread(config['configurable']['thread_id'])
        except Exception as exc:
            code, _, reason = classify(exc)
            logger.warning('turn failed: %s', code, exc_info=exc)
            self._save(user_id, request_id, {'status': 'failed', 'retryable': True, 'reason_code': code, 'reply': reason, 'tokens': run.tokens(),
                'order_cards': tools.orders(user_id)})
        finally:
            telemetry.active_run.reset(token)
            telemetry.save(run, outcome, tools._session)

    def retry(self, user_id, session_id, request_id, language='中文', listener=None):
        """从断点继续一条没有完成的请求。"""
        with self.lock_for(user_id):
            response = self.get_request(user_id, session_id, request_id)
            if response['status'] == 'processing' or response.get('retryable'):
                self._answer(user_id, session_id, request_id, language, self._load(user_id, request_id)['message'], listener=listener)
            return self.get_request(user_id, session_id, request_id)

    def abandon(self, user_id, session_id, request_id):
        """不再重试一条失败的消息，并撤掉它已经备好的单子。"""
        with self.lock_for(user_id):
            response = self.get_request(user_id, session_id, request_id)
            if not response.get('retryable'):
                raise ConflictError('这条请求不能放弃')
            slips.withdraw(user_id, session_id, [s['slip_id'] for s in response['slips']])
            self._save(user_id, request_id, {**self._load(user_id, request_id)['response'], 'retryable': False, 'abandoned': True})
            return self.get_request(user_id, session_id, request_id)

    def decide(self, user_id, session_id, slip_id, decision, request_id=None, order_ids=None, method=None, language='中文', listener=None):
        """客户点了单子上的按钮。同一个 request_id 重复提交只返回同样的结果。"""
        request_id = request_id or uuid4().hex
        self.validate(user_id, session_id, request_id, slip_id)
        chosen = json.dumps([slip_id, decision, sorted(order_ids or []), method])
        with self.lock_for(user_id):
            old = self._load(user_id, request_id)
            if old and (old['message'], old['session_id'], old['kind']) != (chosen, session_id, 'decision'):
                raise ConflictError('请求编号已用于其他内容')
            slip = slips.decide(user_id, session_id, slip_id, decision, order_ids, method)
            if not old:
                self._open(user_id, session_id, request_id, 'decision', chosen)
            group = slips.listed(user_id, session_id, [slip['request_id']])
            follow = uuid5(NAMESPACE_URL, json.dumps([user_id, slip['request_id'], 'follow'])).hex
            # 办成的单子里还有事要接着做，而且这一批单子都有了结果，才再请主控说一次。最后点的不一定是带着后续的那张。
            then = '；'.join(dict.fromkeys(s['then'] for s in group if s['status'] == 'done' and s['then']))
            if then and all(s['status'] != 'open' for s in group):
                if not self._load(user_id, follow):
                    self._open(user_id, session_id, follow, 'follow', '')
                    done = '；'.join(outcome(s) for s in group if s['kind'] != 'choose')
                    self._answer(user_id, session_id, follow, language, event=f"客户刚点了按钮，结果：{done}。他之前交代办成之后要接着做：{then}。现在接着做，不用重复办理结果。", listener=listener)
                return self.get_request(user_id, session_id, follow) | {'slips': group}
            return {'status': 'completed', 'reply': '', 'request_id': slip['request_id'], 'session_id': session_id, 'user_id': user_id, 'slips': group}

    # 首页问候 --------------------------------------------------------------
    def welcome(self, user_id, session_id, language='中文', again=False):
        """首页的问候和推荐。ready 为假表示正在后台写，过一会儿再来取；again 是客户点了换一批。"""
        self.validate(user_id, session_id)
        key, nothing = (user_id, session_id), {'greeting': '', 'picks': []}
        if not enabled('greeting'):
            return {**nothing, 'ready': True}
        if key not in self.greeting_now:
            saved, mark = self.store.greeting(*key), self._greeting_mark(user_id, language)
            age = datetime.now(timezone.utc) - moment(saved['created_at']) if saved else None
            fresh = saved and saved['mark'] == mark and age < (GREETING_KEPT if saved['greeting'] else GREETING_RETRY)
            if fresh and not again:
                return {**saved, 'ready': True}
            # 上次多挑的还够用，换一批就不用再请模型。
            if fresh and len(spare := saved.get('spare', [])) >= greeting.ENOUGH:
                swapped = {'greeting': saved['greeting'], 'picks': spare[:greeting.SHOWN], 'spare': spare[greeting.SHOWN:], 'seen': [*saved.get('seen', []), *(p['id'] for p in saved['picks'])]}
                self.store.keep_greeting(user_id, session_id, mark, swapped)
                return {**swapped, 'ready': True}
            self.greeting_now[key] = before = saved if again else {}
            self.learners.submit(self._greet, user_id, session_id, language, mark, before)
        return {**nothing, 'greeting': self.greeting_now.get(key, {}).get('greeting', ''), 'ready': False}

    def _greeting_mark(self, user_id, language):
        """日期、语言、订单、对话和偏好有一样变了，问候就要重写。"""
        now = [(o['order_id'], o['order_status'], o['payment_status'], o['refund_status']) for o in tools.orders(user_id)]
        return uuid5(NAMESPACE_URL, json.dumps([f'{datetime.now():%Y-%m-%d}', language, self._reply_language(user_id, '', language), now, self._said(user_id), self.customers.profile(user_id), {k: v['value'] for k, v in sorted(self.store.settings(user_id).items())}], ensure_ascii=False)).hex

    def _said(self, user_id):
        """他最近两周说过的话，新的在前。清除过上下文的会话不算。"""
        with tools._session() as s:
            rows = s.execute(select(Turn.message, Turn.session_id, Turn.created_at).where(Turn.user_id == user_id, Turn.kind == 'chat', Turn.created_at >= datetime.now(timezone.utc) - timedelta(days=greeting.SAID_DAYS)).order_by(Turn.created_at.desc()).limit(greeting.SAID * 3)).all()
        kept = [m[:greeting.SAID_CHARS] for m, session_id, at in rows if not (since := self.store.cleared_at(user_id, session_id)) or moment(at) > since]
        return list(dict.fromkeys(kept))[:greeting.SAID]

    def _greet(self, user_id, session_id, language, mark, before):
        run = telemetry.Run(user_id, uuid4().hex, greeter.NAME)
        token, outcome = telemetry.active_run.set(run), 'failed'
        try:
            profile, seen = self.customers.profile(user_id), [*before.get('seen', []), *(p['id'] for p in before.get('picks', []))]
            if not enabled('profile'):
                profile = {k: v for k, v in profile.items() if k in (*NAMED, 'gender', 'region')}
            answer = greeting.compose(datetime.now(), self._reply_language(user_id, session_id, language), language, self.orders(user_id), self._said(user_id), profile, self.store.settings(user_id), self.knowledge, self.store, seen)
            if before:
                answer |= {'greeting': before['greeting'], 'seen': seen}  # 换一批只换商品，话不重说
            # 他已经先开口了，就不再插一句问候。
            if not self.snapshot(user_id, session_id, 1)['turns']:
                self.store.keep_greeting(user_id, session_id, mark, answer)
            outcome = 'completed'
        except Exception as exc:
            logger.warning('greeting failed: %s', type(exc).__name__, exc_info=exc)
            self.store.keep_greeting(user_id, session_id, mark, {'greeting': '', 'picks': [], **before})
        finally:
            self.greeting_now.pop((user_id, session_id), None)
            telemetry.active_run.reset(token)
            telemetry.save(run, outcome, tools._session)

    # 记忆 -----------------------------------------------------------------
    def _learn_soon(self, user_id, session_id, request_id):
        """与主控同时进行，不占回复时间。"""
        if not enabled('memory'):
            return None
        return self.learners.submit(copy_context().run, self._learn, user_id, session_id, request_id)

    def _learn(self, user_id, session_id, request_id):
        from src.agents.memory_agent import extract
        record = self._load(user_id, request_id)
        at = record['created_at'].replace(tzinfo=record['created_at'].tzinfo or timezone.utc).isoformat()
        run = telemetry.Run(user_id, request_id, 'memory')
        token = telemetry.active_run.set(run)
        try:
            before = next((t['reply'] for t in reversed(self.snapshot(user_id, session_id, 3)['turns']) if t['request_id'] != request_id and t.get('reply')), '')
            known = {'long_term': {k: v['value'] for k, v in self.store.settings(user_id).items()}, 'watching': [{'key': h['key'], 'value': h['value']} for h in self.store.habits(user_id)]}
            profile = {k: v for k, v in self.customers.profile(user_id).items() if k not in NAMED}
            wishes, about = extract(record['message'], before, known, self.catalog(), profile)
            notes = self.store.learn(user_id, session_id, request_id, wishes, at) + self.customers.learn(user_id, about, at)
            self.store.learned(user_id, request_id)
        except Exception as exc:
            logger.warning('learning postponed: %s', type(exc).__name__, exc_info=exc)
            self.store.postpone(user_id, request_id, type(exc).__name__)
            return False
        finally:
            telemetry.active_run.reset(token)
            telemetry.save(run, 'memory', tools._session)
        if notes:
            with tools._session() as s, s.begin():
                slips._begin(s)
                s.get(Turn, (user_id, request_id)).memory = json.dumps(notes, ensure_ascii=False)
        return True

    def catch_up(self):
        """补学之前没学成的请求。同一请求只记一次，重复执行不会多算。"""
        learned = 0
        for job in self.store.due():
            if record := self._load(job['user_id'], job['request_id']):
                learned += self._learn(job['user_id'], record['session_id'], job['request_id'])
            else:
                self.store.learned(job['user_id'], job['request_id'])  # 那轮对话已经不在了，没什么可补的
        return learned

    # 观测 -----------------------------------------------------------------
    def request_metrics(self, user_id, session_id, request_id):
        self.get_request(user_id, session_id, request_id)
        return telemetry.request_metrics(tools._session, user_id, request_id)

    def live(self, user_id):
        return telemetry.live(tools._session, user_id)

    def metrics_summary(self, user_id=None, limit=200):
        return telemetry.summary(tools._session, user_id, limit)
