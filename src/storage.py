"""应用级会话状态与跨会话偏好。不是 LangGraph checkpointer。"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.memory import MEMORY_KEYS, MEMORY_OBSERVATIONS_REQUIRED, SHOPPING_KEYS
from src.preferences import canonical, days, parse_time, recent

CANDIDATE_WINDOW = ('SUPPORT_CANDIDATE_DAYS', 60)
OBSERVED_LIFETIME = ('SUPPORT_OBSERVED_DAYS', 180)


def now():
    return datetime.now(timezone.utc).isoformat()


class SupportStore:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for statement in (
                'sessions (user_id TEXT NOT NULL, session_id TEXT NOT NULL, payload TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(user_id, session_id))',
                'profiles (user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL)',
                'memories (user_id TEXT, key TEXT, value TEXT, origin TEXT, status TEXT, updated_at TEXT, PRIMARY KEY(user_id,key))',
                'memory_evidence (user_id TEXT, request_id TEXT, key TEXT, value TEXT, quote TEXT, created_at TEXT, PRIMARY KEY(user_id,request_id,key))',
                'current_sessions (user_id TEXT PRIMARY KEY, session_id TEXT NOT NULL)',
                'memory_jobs (user_id TEXT, request_id TEXT, candidates TEXT, created_at TEXT, attempts INTEGER DEFAULT 0, next_at TEXT, error TEXT, PRIMARY KEY(user_id,request_id))',
                'memory_events (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, key TEXT, action TEXT, before TEXT, after TEXT, created_at TEXT)',
            ):
                db.execute('CREATE TABLE IF NOT EXISTS ' + statement)

    def connect(self):
        return sqlite3.connect(self.path, timeout=20)

    # 偏好 -----------------------------------------------------------------
    def memories(self, user_id):
        """返回每类偏好及其原话。长期未再出现的观察型偏好标为 expired，数据保留。"""
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            rows = [dict(r) for r in db.execute('SELECT * FROM memories WHERE user_id=?', (user_id,))]
            quotes = [dict(r) for r in db.execute('SELECT * FROM memory_evidence WHERE user_id=? ORDER BY created_at', (user_id,))]
        for row in rows:
            same = canonical(row['key'], row['value'])
            row['evidence'] = [{k: q[k] for k in ('request_id', 'quote', 'created_at')} for q in quotes if canonical(q['key'], q['value'], q['quote'] or '') == same]
            seen = max([row['updated_at'], *(q['created_at'] for q in row['evidence'])], key=parse_time)
            if row['status'] == 'active' and row['origin'] == 'observed' and not recent(seen, now(), days(*OBSERVED_LIFETIME)):
                row['status'] = 'expired'
            if row['status'] == 'candidate':
                row['evidence'] = [q for q in row['evidence'] if recent(q['created_at'], now(), days(*CANDIDATE_WINDOW))] or row['evidence'][-1:]
        return rows

    @staticmethod
    def _row(db, user_id, key):
        row = db.execute('SELECT value,origin,status,updated_at FROM memories WHERE user_id=? AND key=?', (user_id, key)).fetchone()
        return dict(zip(('value', 'origin', 'status', 'updated_at'), row)) if row else None

    def _write(self, db, user_id, key, after, action):
        """写入偏好并登记变更，供用户查看和撤销。"""
        before = self._row(db, user_id, key)
        db.execute('INSERT INTO memories VALUES (?,?,?,?,?,?) ON CONFLICT(user_id,key) DO UPDATE SET value=excluded.value,origin=excluded.origin,status=excluded.status,updated_at=excluded.updated_at',
            (user_id, key, after['value'], after['origin'], after['status'], after['updated_at']))
        if not before or (before['value'], before['status'], before['origin']) != (after['value'], after['status'], after['origin']):
            db.execute('INSERT INTO memory_events (user_id,key,action,before,after,created_at) VALUES (?,?,?,?,?,?)',
                (user_id, key, action, json.dumps(before, ensure_ascii=False), json.dumps(after, ensure_ascii=False), now()))

    def _change(self, user_id, key, action, build):
        if key not in MEMORY_KEYS:
            raise ValueError('不支持的偏好类别')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._write(db, user_id, key, build(self._row(db, user_id, key)), action)

    def forget_memory(self, user_id, key):
        self._change(user_id, key, 'forget', lambda old: {'value': (old or {}).get('value', ''), 'origin': 'explicit', 'status': 'revoked', 'updated_at': now()})

    def set_memory(self, user_id, key, value):
        """用户在页面或接口直接修改，视为明确设置。"""
        value = ' '.join(str(value).split())
        if not 0 < len(value) <= 100:
            raise ValueError('偏好内容需为1至100个字符')
        fixed, normal = canonical(key, value)
        self._change(user_id, key, 'edit', lambda old: {'value': normal if fixed == key else value, 'origin': 'explicit', 'status': 'active', 'updated_at': now()})

    def confirm_memory(self, user_id, key):
        def build(old):
            if not old or old['status'] == 'revoked':
                raise ValueError('没有可以确认的偏好')
            return {**old, 'origin': 'explicit', 'status': 'active', 'updated_at': now()}
        self._change(user_id, key, 'confirm', build)

    def restore_memory(self, user_id, key):
        """撤销该类别最近一次变更。"""
        with self.connect() as db:
            row = db.execute('SELECT before FROM memory_events WHERE user_id=? AND key=? ORDER BY id DESC LIMIT 1', (user_id, key)).fetchone()
        before = json.loads(row[0]) if row else None
        if not row:
            raise ValueError('没有可以撤销的变更')
        self._change(user_id, key, 'restore', lambda old: {**before, 'updated_at': now()} if before else {**old, 'origin': 'explicit', 'status': 'revoked', 'updated_at': now()})

    def memory_conflicts(self, user_id):
        """已生效的偏好与之后的原话不一致：同一个新说法在观察期内出现两次以上时，交给用户决定。"""
        conflicts = []
        with self.connect() as db:
            for item in self.memories(user_id):
                if item['status'] != 'active':
                    continue
                key, current = canonical(item['key'], item['value'])
                rows = db.execute('SELECT value,quote,created_at FROM memory_evidence WHERE user_id=? AND key=? ORDER BY created_at', (user_id, item['key'])).fetchall()
                later = {}
                for value, quote, created in rows:
                    same = canonical(item['key'], value, quote or '')
                    if same[0] == key and same[1] != current and parse_time(created) > parse_time(item['updated_at']) and recent(created, now(), days(*CANDIDATE_WINDOW)):
                        later.setdefault(same[1], []).append(quote)
                value, quotes = max(later.items(), key=lambda pair: len(pair[1]), default=('', []))
                if len(quotes) > 1:
                    conflicts.append({'key': item['key'], 'current': item['value'], 'value': value, 'quotes': quotes})
        return conflicts

    def memory_events(self, user_id, limit=20):
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            rows = [dict(r) for r in db.execute('SELECT * FROM memory_events WHERE user_id=? ORDER BY id DESC LIMIT ?', (user_id, limit))]
        return [{**r, 'before': json.loads(r['before']), 'after': json.loads(r['after'])} for r in rows]

    def apply_memories(self, user_id, request_id, candidates, created_at):
        """确定性合并：明确要求立即生效；观察在期限内累计三次才生效，且不能覆盖明确设置或已撤销的偏好。"""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for item in candidates:
                key, value = item['key'], item['value']
                inserted = db.execute('INSERT OR IGNORE INTO memory_evidence VALUES (?,?,?,?,?,?)', (user_id, request_id, key, value, item['evidence'], created_at)).rowcount
                if not inserted:
                    continue
                old = self._row(db, user_id, key)
                if old and (parse_time(old['updated_at']) > parse_time(created_at) or (item['origin'] == 'observed' and (old['origin'] == 'explicit' or old['status'] == 'revoked'))):
                    continue
                same = canonical(key, value)
                records = db.execute('SELECT value,quote,created_at FROM memory_evidence WHERE user_id=? AND key=?', (user_id, key)).fetchall()
                count = sum(canonical(key, v, q or '') == same and recent(t, created_at, days(*CANDIDATE_WINDOW)) for v, q, t in records)
                if item['origin'] == 'observed' and old and old['status'] == 'active':
                    unchanged = canonical(key, old['value']) == same
                    if not unchanged and (key in SHOPPING_KEYS or count < MEMORY_OBSERVATIONS_REQUIRED):
                        continue
                    if unchanged:
                        db.execute('UPDATE memories SET updated_at=? WHERE user_id=? AND key=?', (created_at, user_id, key))
                        continue
                status = 'revoked' if item['operation'] == 'forget' else 'active' if item['origin'] == 'explicit' or count >= MEMORY_OBSERVATIONS_REQUIRED else 'candidate'
                if item['operation'] == 'forget' and old:
                    value = old['value']
                self._write(db, user_id, key, {'value': value, 'origin': item['origin'], 'status': status, 'updated_at': created_at},
                    'forget' if status == 'revoked' else 'observe' if status == 'candidate' else 'learn')

    # 后台补写 ---------------------------------------------------------------
    def queue_memory(self, user_id, request_id, candidates, created_at, error=''):
        """登记补写；candidates 为 None 表示需要重新提取。同一请求只登记一次。"""
        with self.connect() as db:
            db.execute('INSERT OR IGNORE INTO memory_jobs VALUES (?,?,?,?,0,?,?)', (user_id, request_id,
                None if candidates is None else json.dumps(candidates, ensure_ascii=False), created_at, now(), error[:60]))

    def due_memory_jobs(self, limit=20, max_attempts=6):
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute('SELECT * FROM memory_jobs WHERE next_at<=? AND attempts<? ORDER BY created_at LIMIT ?', (now(), max_attempts, limit)).fetchall()
        return [{**dict(r), 'candidates': json.loads(r['candidates']) if r['candidates'] else None} for r in rows]

    def finish_memory_job(self, job, error=None):
        """成功后移除；失败按 30 秒起翻倍退避。"""
        with self.connect() as db:
            if error is None:
                db.execute('DELETE FROM memory_jobs WHERE user_id=? AND request_id=?', (job['user_id'], job['request_id']))
            else:
                later = (datetime.now(timezone.utc) + timedelta(seconds=30 * 2 ** job['attempts'])).isoformat()
                db.execute('UPDATE memory_jobs SET attempts=attempts+1,next_at=?,error=? WHERE user_id=? AND request_id=?', (later, error[:60], job['user_id'], job['request_id']))

    # 会话与手动设置 -----------------------------------------------------------
    def current_session(self, user_id, session_id=None):
        with self.connect() as db:
            row = db.execute('SELECT session_id FROM current_sessions WHERE user_id=?', (user_id,)).fetchone()
            value = session_id or (row[0] if row else 'case_1')
            if not row or row[0] != value:
                db.execute('INSERT INTO current_sessions VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET session_id=excluded.session_id', (user_id, value))
        return value

    def load_session(self, user_id, session_id):
        """会话的派生状态；聊天记录以 requests 表为准，不再重复保存。"""
        with self.connect() as db:
            row = db.execute('SELECT payload FROM sessions WHERE user_id=? AND session_id=?', (user_id, session_id)).fetchone()
        return json.loads(row[0]) if row else {'recent_order_ids': []}

    def save_session(self, user_id, session_id, value):
        if value == self.load_session(user_id, session_id):
            return
        with self.connect() as db:
            db.execute('INSERT INTO sessions VALUES(?,?,?,?) ON CONFLICT(user_id,session_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at',
                (user_id, session_id, json.dumps(value, ensure_ascii=False), now()))

    def profile(self, user_id):
        with self.connect() as db:
            row = db.execute('SELECT payload,updated_at FROM profiles WHERE user_id=?', (user_id,)).fetchone()
        value = json.loads(row[0]) if row else {}
        memories = self.memories(user_id)
        learned = [r for r in memories if r['status'] == 'active']
        candidates = [r for r in memories if r['status'] == 'candidate']
        if candidates:
            value['candidate_preferences'] = candidates
        if row:
            value['manual_updated_at'] = row[1]
        if learned:
            value['learned_preferences'] = learned
        return value

    def save_profile(self, user_id, tone, contact):
        value = {'tone': tone[:50], 'contact_preference': contact[:100]}
        with self.connect() as db:
            db.execute('INSERT INTO profiles VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at',
                (user_id, json.dumps(value, ensure_ascii=False), now()))
        return value
