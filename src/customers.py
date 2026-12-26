"""人物画像：客户是什么样的人，只供推荐商品时参考。单独存一个库；记忆 Agent 从对话里听到变化就改，每次改动都能查、能撤销。"""
import json
import sqlite3
from datetime import date
from functools import lru_cache
from pathlib import Path

from src.backend.seed import CUSTOMERS
from src.preferences import TEXT_CHARS, moment
from src.storage import dump, now

# 画像的各个方面。最近买什么、多久买一次、花多少钱这类从订单现算，不存在这里。
TRAITS = {'gender': '性别', 'age': '年龄', 'region': '地区', 'identity': '身份', 'family': '家庭', 'home': '居住', 'interests': '兴趣', 'scene': '日常场景',
    'spending': '消费水平', 'priority': '看重', 'decision': '决策习惯'}
FIELDS = ('user_id', 'name', 'birth_year', *(t for t in TRAITS if t != 'age'))  # 年龄存成出生年份，不会过期


def clean(trait, value):
    """返回这一项的规范值；填不了就抛出 ValueError。"""
    if trait not in TRAITS:
        raise ValueError('画像里没有这一项')
    if trait == 'age':
        if not str(value).strip().isdigit() or not 1 <= int(value) <= 120:
            raise ValueError('年龄需要是 1 到 120 的整数')
        return int(value)
    value = ' '.join(str(value or '').split())
    if not value or len(value) > TEXT_CHARS:
        raise ValueError(f'内容需要在 {TEXT_CHARS} 个字以内')
    return value


class CustomerStore:
    def __init__(self, root):
        self.path = Path(root) / 'customers.sqlite'
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute(f"CREATE TABLE IF NOT EXISTS customers ({', '.join(FIELDS)}, PRIMARY KEY (user_id))")
            db.execute('CREATE TABLE IF NOT EXISTS changes (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, trait TEXT, action TEXT, before TEXT, after TEXT, quote TEXT, created_at TEXT)')
            if not db.execute('SELECT 1 FROM customers LIMIT 1').fetchone():
                db.executemany(f"INSERT INTO customers VALUES ({','.join('?' * len(FIELDS))})", [tuple(int(c[f]) if f == 'birth_year' else c[f] for f in FIELDS) for c in CUSTOMERS])

    def connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        return db

    def ids(self):
        with self.connect() as db:
            return [r[0] for r in db.execute('SELECT user_id FROM customers ORDER BY user_id')]

    @staticmethod
    def _read(db, user_id):
        row = dict(db.execute('SELECT * FROM customers WHERE user_id=?', (user_id,)).fetchone() or {})
        if row.get('birth_year'):
            row['age'] = date.today().year - row['birth_year']
        return {k: row[k] for k in ('name', *TRAITS) if row.get(k)}

    def profile(self, user_id):
        """这位客户已知的各个方面；没有登记过就是空的。"""
        with self.connect() as db:
            return self._read(db, user_id)

    def _write(self, db, user_id, trait, value, action, quote='', at=None):
        before = self._read(db, user_id).get(trait)
        if before == value:
            return False
        column, stored = ('birth_year', value and date.today().year - value) if trait == 'age' else (trait, value)
        db.execute('INSERT OR IGNORE INTO customers (user_id) VALUES (?)', (user_id,))
        db.execute(f'UPDATE customers SET {column}=? WHERE user_id=?', (stored, user_id))
        db.execute('INSERT INTO changes (user_id,trait,action,before,after,quote,created_at) VALUES (?,?,?,?,?,?,?)', (user_id, trait, action, dump(before), dump(value), quote, at or now()))
        return True

    def set(self, user_id, trait, value):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._write(db, user_id, trait, clean(trait, value), 'set')

    def learn(self, user_id, items, at):
        """按客户亲口说的更新画像，返回真正改了的几条。之后在页面上改过的以页面为准。"""
        results = []
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for item in items:
                last = db.execute('SELECT created_at FROM changes WHERE user_id=? AND trait=? ORDER BY id DESC LIMIT 1', (user_id, item['trait'])).fetchone()
                if not (last and moment(last[0]) > moment(at)) and self._write(db, user_id, item['trait'], item['value'], 'say', item['quote'], at):
                    results.append({'key': item['trait'], 'state': 'profile', 'value': item['value']})
        return results

    def changes(self, user_id, limit=20):
        with self.connect() as db:
            rows = db.execute('SELECT * FROM changes WHERE user_id=? ORDER BY id DESC LIMIT ?', (user_id, limit)).fetchall()
        return [{**dict(r), 'before': json.loads(r['before']), 'after': json.loads(r['after'])} for r in rows]

    def undo(self, user_id, change_id):
        """把某个方面恢复到那次改动之前。"""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM changes WHERE id=? AND user_id=?', (change_id, user_id)).fetchone()
            if not row:
                raise ValueError('没有可以撤销的变更')
            self._write(db, user_id, row['trait'], json.loads(row['before']), 'undo')


@lru_cache(maxsize=4)
def get_customers(root):
    return CustomerStore(root)
