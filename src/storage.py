"""偏好的存储：长期设置、短期记忆（只管这次会话的要求和还没满三次的习惯）、变更记录与补写队列。"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.preferences import OBSERVATIONS, clean, merge, moment, same, window

TABLES = ('settings (user_id TEXT, key TEXT, value TEXT, source TEXT, quote TEXT, updated_at TEXT, PRIMARY KEY(user_id,key))',
    'notes (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, session_id TEXT, request_id TEXT, scope TEXT, key TEXT, value TEXT, quote TEXT, created_at TEXT, UNIQUE(user_id,request_id,scope,key))',
    'setting_events (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, key TEXT, action TEXT, before TEXT, after TEXT, created_at TEXT)',
    'learning_jobs (user_id TEXT, request_id TEXT, attempts INTEGER DEFAULT 0, next_at TEXT, error TEXT, PRIMARY KEY(user_id,request_id))',
    'current_sessions (user_id TEXT PRIMARY KEY, session_id TEXT NOT NULL)',
    'titles (user_id TEXT, session_id TEXT, title TEXT, PRIMARY KEY(user_id,session_id))',
    'names (user_id TEXT, session_id TEXT, title TEXT, PRIMARY KEY(user_id,session_id))',  # 客户自己起的会话名
    'cleared (user_id TEXT, session_id TEXT, cleared_at TEXT, PRIMARY KEY(user_id,session_id))',
    'greetings (user_id TEXT, session_id TEXT, mark TEXT, payload TEXT, created_at TEXT, PRIMARY KEY(user_id,session_id))',
    'city_news (city TEXT, day TEXT, searches INTEGER, last_at TEXT, pages TEXT, PRIMARY KEY(city,day))')


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False)


class SupportStore:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for table in TABLES:
                db.execute('CREATE TABLE IF NOT EXISTS ' + table)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        return db

    # 首页问候 --------------------------------------------------------------
    def greeting(self, user_id, session_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM greetings WHERE user_id=? AND session_id=?', (user_id, session_id)).fetchone()
        return {**json.loads(row['payload']), 'mark': row['mark'], 'created_at': row['created_at']} if row else {}

    def keep_greeting(self, user_id, session_id, mark, payload):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO greetings VALUES (?,?,?,?,?)', (user_id, session_id, mark, dump(payload), now()))

    def claim_search(self, city, at, most, hours):
        """返回（当天搜到过的网页，这次该用第几个话题去搜）。次数用完或刚搜过时不再搜，第二项是空的。"""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM city_news WHERE city=? AND day=?', (city, at[:10])).fetchone()
            done, pages = (row['searches'], json.loads(row['pages'])) if row else (0, [])
            if done >= most or row and moment(at) - moment(row['last_at']) < timedelta(hours=hours):
                return pages, None
            db.execute('INSERT OR REPLACE INTO city_news VALUES (?,?,?,?,?)', (city, at[:10], done + 1, at, dump(pages)))
        return pages, done

    def keep_pages(self, city, at, pages):
        with self.connect() as db:
            db.execute('UPDATE city_news SET pages=? WHERE city=? AND day=?', (dump(pages), city, at[:10]))

    # 长期 -----------------------------------------------------------------
    def settings(self, user_id):
        """已生效的偏好：{项目: {value, source, quote, updated_at}}。source：said 明说的，learned 从习惯学到的，set 页面上设的。"""
        with self.connect() as db:
            return {r['key']: self._entry(r) for r in db.execute('SELECT * FROM settings WHERE user_id=? ORDER BY updated_at', (user_id,))}

    @staticmethod
    def _entry(row):
        return {'value': json.loads(row['value']), **{k: row[k] for k in ('source', 'quote', 'updated_at')}} if row else None

    def _write(self, db, user_id, key, entry, action, at=None):
        """写入或删除一项，并登记变更，供查看和撤销。"""
        before = self._entry(db.execute('SELECT * FROM settings WHERE user_id=? AND key=?', (user_id, key)).fetchone())
        if entry:
            db.execute('INSERT INTO settings VALUES (?,?,?,?,?,?) ON CONFLICT(user_id,key) DO UPDATE SET value=excluded.value,source=excluded.source,quote=excluded.quote,updated_at=excluded.updated_at',
                (user_id, key, dump(entry['value']), entry['source'], entry.get('quote', ''), entry.get('updated_at') or at or now()))
        else:
            db.execute('DELETE FROM settings WHERE user_id=? AND key=?', (user_id, key))
        if (before and before['value']) != (entry and entry['value']):
            db.execute('INSERT INTO setting_events (user_id,key,action,before,after,created_at) VALUES (?,?,?,?,?,?)', (user_id, key, action, dump(before), dump(entry), at or now()))

    def set(self, user_id, key, value, source='set', quote=''):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._write(db, user_id, key, {'value': clean(key, value), 'source': source, 'quote': quote}, 'set')

    def forget(self, user_id, key):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._write(db, user_id, key, None, 'forget')
            db.execute('DELETE FROM notes WHERE user_id=? AND key=?', (user_id, key))

    def events(self, user_id, limit=20):
        with self.connect() as db:
            rows = db.execute('SELECT * FROM setting_events WHERE user_id=? ORDER BY id DESC LIMIT ?', (user_id, limit)).fetchall()
        return [{**dict(r), 'before': json.loads(r['before']), 'after': json.loads(r['after'])} for r in rows]

    def undo(self, user_id, event_id):
        """把某一项恢复到那次变更之前。"""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM setting_events WHERE id=? AND user_id=?', (event_id, user_id)).fetchone()
            if not row:
                raise ValueError('没有可以撤销的变更')
            before = json.loads(row['before'])
            self._write(db, user_id, row['key'], before and {**before, 'updated_at': now()}, 'undo')

    # 短期 -----------------------------------------------------------------
    def _notes(self, db, user_id, scope, session_id=None):
        rows = db.execute('SELECT * FROM notes WHERE user_id=? AND scope=? ORDER BY created_at, id', (user_id, scope)).fetchall()
        return [{**dict(r), 'value': json.loads(r['value'])} for r in rows if session_id is None or r['session_id'] == session_id]

    def session_wishes(self, user_id, session_id):
        """客户明确说的“这一次怎么回答我”，只在本次会话有效。同一项以最后定下的为准，之后又改了长期设置的就不再算数。"""
        settings = self.settings(user_id)
        with self.connect() as db:
            return {n['key']: n for n in self._notes(db, user_id, 'once', session_id) if n['key'] not in settings or moment(n['created_at']) >= moment(settings[n['key']]['updated_at'])}

    def habits(self, user_id):
        """还没转为长期的习惯，按“同一项、同一个意思”合并，count 到 OBSERVATIONS 次就转为长期。"""
        with self.connect() as db:
            return self._habits(db, user_id)

    def _habits(self, db, user_id, at=None):
        since, groups = moment(at or now()) - window(), []
        for note in self._notes(db, user_id, 'habit'):
            if moment(note['created_at']) < since:
                continue
            group = next((g for g in groups if g['key'] == note['key'] and same(g['value'], note['value'])), None)
            if not group:
                groups.append(group := {'key': note['key'], 'value': note['value'], 'notes': []})
            group['notes'].append({k: note[k] for k in ('id', 'quote', 'created_at')})
        settings = {r['key']: json.loads(r['value']) for r in db.execute('SELECT key,value FROM settings WHERE user_id=?', (user_id,))}
        for group in groups:
            current = settings.get(group['key'])
            group.update(id=group['notes'][0]['id'], count=len(group['notes']), need=OBSERVATIONS, current=current,
                expires_at=(moment(group['notes'][0]['created_at']) + window()).isoformat())
        # 已经是长期设置的说法不用再观察。
        return [g for g in groups if g['current'] is None or not same(merge(g['key'], g['current'], g['value']), g['current'])]

    def _group(self, db, user_id, note_id):
        """某条短期记忆，以及与它同一个意思的其他几次。"""
        row = db.execute('SELECT * FROM notes WHERE id=? AND user_id=?', (note_id, user_id)).fetchone()
        if not row:
            raise ValueError('这条记忆已经不在了')
        value = json.loads(row['value'])
        return row, value, [n['id'] for n in self._notes(db, user_id, row['scope']) if n['key'] == row['key'] and same(n['value'], value)]

    def edit_note(self, user_id, note_id, value):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row, _, ids = self._group(db, user_id, note_id)
            db.executemany('UPDATE notes SET value=? WHERE id=?', [(dump(clean(row['key'], value)), i) for i in ids])

    def drop_note(self, user_id, note_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.executemany('DELETE FROM notes WHERE id=?', [(i,) for i in self._group(db, user_id, note_id)[2]])

    def keep_note(self, user_id, note_id):
        """不用等满三次，现在就转为长期。"""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row, value, ids = self._group(db, user_id, note_id)
            self._promote(db, user_id, row['key'], value, 'said', row['quote'], None)
            db.executemany('DELETE FROM notes WHERE id=?', [(i,) for i in ids])

    def _promote(self, db, user_id, key, value, source, quote, at):
        old = self._entry(db.execute('SELECT * FROM settings WHERE user_id=? AND key=?', (user_id, key)).fetchone())
        self._write(db, user_id, key, {'value': merge(key, old and old['value'], value), 'source': source, 'quote': quote}, 'learn' if source == 'learned' else 'say', at)

    def clear_context(self, user_id, session_id):
        """清空本次会话的上下文：聊天记录还能看，但助手不再参考。"""
        with self.connect() as db:
            db.execute('INSERT INTO cleared VALUES (?,?,?) ON CONFLICT(user_id,session_id) DO UPDATE SET cleared_at=excluded.cleared_at', (user_id, session_id, now()))
            db.execute("DELETE FROM notes WHERE user_id=? AND session_id=? AND scope='once'", (user_id, session_id))

    def cleared_at(self, user_id, session_id):
        with self.connect() as db:
            row = db.execute('SELECT cleared_at FROM cleared WHERE user_id=? AND session_id=?', (user_id, session_id)).fetchone()
        return moment(row[0]) if row else None

    # 学习 -----------------------------------------------------------------
    def learn(self, user_id, session_id, request_id, items, at):
        """登记这句话里的偏好，返回每条的实际结果。同一请求重复执行不会重复计数；页面上更晚的改动优先。"""
        results = []
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for item in items:
                key, scope, value, quote = item['key'], item['scope'], item.get('value'), item['quote']
                old = self._entry(db.execute('SELECT * FROM settings WHERE user_id=? AND key=?', (user_id, key)).fetchone())
                if old and moment(old['updated_at']) > moment(at):
                    continue
                if scope == 'forget':
                    db.execute('DELETE FROM notes WHERE user_id=? AND key=?', (user_id, key))
                    if old:
                        self._write(db, user_id, key, None, 'forget', at)
                    results.append({'key': key, 'state': 'forgotten', 'value': old and old['value']})
                    continue
                if scope == 'always':
                    self._promote(db, user_id, key, value, 'said', quote, at)
                    results.append({'key': key, 'state': 'kept', 'value': value})
                    continue
                db.execute('INSERT OR IGNORE INTO notes (user_id,session_id,request_id,scope,key,value,quote,created_at) VALUES (?,?,?,?,?,?,?,?)', (user_id, session_id, request_id, scope, key, dump(value), quote, at))
                if scope == 'once':
                    results.append({'key': key, 'state': 'session', 'value': value})
                    continue
                group = next((g for g in self._habits(db, user_id, at) if g['key'] == key and same(g['value'], value)), None)
                if not group:
                    continue
                # 客户亲口定下的设置不会被习惯悄悄改掉，只提示他自己决定。
                if group['count'] >= OBSERVATIONS and (not old or old['source'] == 'learned'):
                    self._promote(db, user_id, key, value, 'learned', quote, at)
                    results.append({'key': key, 'state': 'learned', 'value': value, 'count': group['count'], 'need': OBSERVATIONS})
                else:
                    results.append({'key': key, 'state': 'watching', 'value': value, 'count': min(group['count'], OBSERVATIONS), 'need': OBSERVATIONS, 'current': group['current']})
        return results

    def postpone(self, user_id, request_id, error=''):
        """没来得及学的请求稍后补上：30 秒起翻倍等待，最多六次。"""
        with self.connect() as db:
            row = db.execute('SELECT attempts FROM learning_jobs WHERE user_id=? AND request_id=?', (user_id, request_id)).fetchone()
            attempts = row[0] + 1 if row else 0
            later = (datetime.now(timezone.utc) + timedelta(seconds=30 * 2 ** (attempts - 1) if attempts else 0)).isoformat()
            db.execute('INSERT OR REPLACE INTO learning_jobs VALUES (?,?,?,?,?)', (user_id, request_id, attempts, later, error[:60]))

    def due(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM learning_jobs WHERE next_at<=? AND attempts<6 ORDER BY next_at LIMIT 20', (now(),))]

    def learned(self, user_id, request_id):
        with self.connect() as db:
            db.execute('DELETE FROM learning_jobs WHERE user_id=? AND request_id=?', (user_id, request_id))

    # 会话 -----------------------------------------------------------------
    def titles(self, user_id):
        with self.connect() as db:
            return {r['session_id']: r['title'] for r in db.execute('SELECT session_id, title FROM titles WHERE user_id=?', (user_id,))}

    def set_title(self, user_id, session_id, title):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO titles VALUES (?,?,?)', (user_id, session_id, title))

    def names(self, user_id):
        with self.connect() as db:
            return {r['session_id']: r['title'] for r in db.execute('SELECT session_id, title FROM names WHERE user_id=?', (user_id,))}

    def rename(self, user_id, session_id, title):
        """空的名字表示不要自己起的名了。"""
        with self.connect() as db:
            if title:
                db.execute('INSERT OR REPLACE INTO names VALUES (?,?,?)', (user_id, session_id, title))
            else:
                db.execute('DELETE FROM names WHERE user_id=? AND session_id=?', (user_id, session_id))

    def current_session(self, user_id, session_id=None):
        with self.connect() as db:
            row = db.execute('SELECT session_id FROM current_sessions WHERE user_id=?', (user_id,)).fetchone()
            value = session_id or (row[0] if row else 'case_1')
            if not row or row[0] != value:
                db.execute('INSERT INTO current_sessions VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET session_id=excluded.session_id', (user_id, value))
        return value
