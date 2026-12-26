"""Single-platform document catalog, offline import and local multilingual retrieval."""
import fcntl
import hashlib
import json
import re
import os
import sqlite3
import threading
import unicodedata
import uuid
from pathlib import Path

from src.context import estimate
from src.digest import digest

SHELF_CHARS, RULEBOOK_TOKENS = 2400, 6000


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


class KnowledgeStore:
    def __init__(self, root=None, client=None, model=None):
        self.root = Path(root or os.environ.get('SUPPORT_DATA_DIR', 'data'))
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'knowledge.sqlite'
        self.client, self.model = client, model
        self.model_lock = threading.RLock()
        self._outline = (None, {'kinds': [], 'texts': []})
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS aliases (alias TEXT, product_id TEXT, payload TEXT, PRIMARY KEY(alias,product_id));
            CREATE TABLE IF NOT EXISTS index_state (id INTEGER PRIMARY KEY, status TEXT, fingerprint TEXT);
            ''')

    def connect(self):
        return sqlite3.connect(self.path, timeout=20)

    def status(self):
        with self.connect() as db:
            row = db.execute('SELECT status FROM index_state WHERE id=1').fetchone()
        return row[0] if row else 'empty'

    def backend(self):
        if self.client is None:
            from qdrant_client import QdrantClient
            self.client = QdrantClient(url=os.environ.get('SUPPORT_QDRANT_URL', 'http://127.0.0.1:6333'), timeout=30)
        return self.client

    def encoder(self, download=False):
        with self.model_lock:
            if self.model is None:
                from sentence_transformers import SentenceTransformer
                self.model = SentenceTransformer('intfloat/multilingual-e5-small', device='cpu',
                    cache_folder=str(self.root / 'models'), local_files_only=not download)
        return self.model

    def documents(self, kind='', category='', product_id='', q='', offset=0, limit=20):
        conditions, args = [], []
        for field, value in (('kind',kind),('category',category),('product_id',product_id)):
            if value:
                conditions.append(f"json_extract(payload,'$.{field}')=?")
                args.append(value)
        if q:
            conditions.append("(id || ' ' || json_extract(payload,'$.title') || ' ' || coalesce(json_extract(payload,'$.product_name'),'') || ' ' || coalesce(json_extract(payload,'$.product_id'),'')) LIKE ?")
            args.append('%'+q+'%')
        where = ' WHERE '+' AND '.join(conditions) if conditions else ''
        with self.connect() as db:
            total = db.execute('SELECT count(*) FROM documents'+where,args).fetchone()[0]
            rows = db.execute("SELECT json_remove(payload,'$.sections') FROM documents"+where+' ORDER BY id LIMIT ? OFFSET ?', [*args,limit,offset]).fetchall()
        return {'items':[json.loads(r[0]) for r in rows], 'total':total, 'index_status':self.status()}

    def categories(self, kind=''):
        with self.connect() as db:
            rows = db.execute("SELECT DISTINCT json_extract(payload,'$.category') FROM documents WHERE (? = '' OR json_extract(payload,'$.kind') = ?) ORDER BY 1", (kind, kind)).fetchall()
        return [row[0] for row in rows if row[0]]

    def catalog(self, kind='', category=''):
        """一次返回全部条目的正文分段，供资料库页面连续浏览和顾问按品类对比。"""
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM documents WHERE (?='' OR json_extract(payload,'$.kind')=?) AND (?='' OR json_extract(payload,'$.category')=?) ORDER BY id", (kind, kind, category, category)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def outline(self):
        """去掉重复套话后的目录；资料没变时直接用缓存。"""
        with self.connect() as db:
            mark = tuple(db.execute("SELECT id, json_extract(payload,'$.hash') FROM documents ORDER BY id").fetchall())
        if mark != self._outline[0]:
            self._outline = (mark, digest(self.catalog()))
        return self._outline[1]

    def groups(self, kind):
        return next((k['groups'] for k in self.outline()['kinds'] if k['kind'] == kind), [])

    def common(self):
        """对全部资料都适用的说明，每类资料一份。"""
        return [{'id': f'ALL-{k["kind"].upper()}', 'kind': k['kind'], 'title': {'policy': '全部规则的通用说明', 'product': '全部商品的通用说明'}[k['kind']],
            'content': ' '.join(text for _, text in k['common'])} for k in self.outline()['kinds'] if k['common']]

    def rulebook(self):
        """去掉套话后的全部规则。放得进提示词就整本给模型：一件事常牵涉好几条规则，检索容易漏，漏了又要多查一轮。太多时返回空，改用检索。"""
        rules = [{'id': d['id'], 'kind': 'policy', 'category': g['category'], 'title': d['name'], 'content': ''.join(g['shared']) + d['lead'], 'files': [d['id']]} for g in self.groups('policy') for d in g['docs']]
        return rules if estimate(''.join(r['id'] + r['content'] for r in rules)) <= RULEBOOK_TOKENS else []

    def handbook(self):
        """每轮都相同、始终在手边的资料：通用说明和整本规则。"""
        return self.common() + self.rulebook()

    def product(self, *names):
        """按编号、名称、别名或型号依次对到商品，返回 {id, name, category, doc}；都对不上返回空。"""
        with self.connect() as db:
            row = next(filter(None, (db.execute("SELECT a.payload, json_extract(d.payload,'$.category'), d.id FROM aliases a LEFT JOIN documents d ON json_extract(d.payload,'$.product_id')=a.product_id WHERE alias=?", (normalized(n),)).fetchone() for n in names)), None)
        return {**{k: json.loads(row[0])[k] for k in ('id', 'name')}, 'category': row[1], 'doc': row[2]} if row else {}

    def shelf(self, category, first=()):
        """一个品类合成一份资料：同款共有的规格只写一次，再列各款的不同。first 是最相关的几款，排在前面。"""
        groups = self.groups('product')
        at = next((i for i, g in enumerate(groups) if g['category'] == category), None)
        if at is None:
            raise ValueError(f'没有“{category}”这个品类')
        docs = sorted(groups[at]['docs'], key=lambda d: d['id'] not in first)
        shared = ''.join(groups[at]['shared'])
        text = (f'共有规格：{shared}\n' if shared else '') + '\n'.join(f"{d['id']} {d['name']}：{d['lead']}" for d in docs)
        return {'id': f'CAT-{at + 1:02d}', 'kind': 'product', 'category': category, 'title': f'{category}（{len(docs)} 款）', 'content': text[:SHELF_CHARS], 'files': [d['id'] for d in docs]}

    def sheet(self, doc_id):
        """一件商品自己的说明：同款共有的规格，加上它独有的部分。"""
        return next(({'id': d['id'], 'kind': 'product', 'category': g['category'], 'title': d['name'], 'content': ''.join(g['shared']) + d['lead'], 'files': [d['id']]}
            for g in self.groups('product') for d in g['docs'] if d['id'] == doc_id), None)

    def rule(self, doc_id):
        for group in self.groups('policy'):
            for doc in group['docs']:
                if doc['id'] == doc_id:
                    return {'id': doc_id, 'kind': 'policy', 'category': group['category'], 'title': doc['name'], 'content': ''.join(group['shared']) + doc['lead'], 'files': [doc_id]}
        raise ValueError('资料不存在')

    def find(self, query, kind='all', rules=8, shelves=3):
        """按意思检索，返回最相关的规则和商品品类。规则一条一份，商品按品类合并。"""
        from qdrant_client import models
        if self.status() != 'ready':
            raise ValueError('资料库还没有导入完成')
        with self.model_lock:
            vector = self.encoder().encode(['query: ' + query], normalize_embeddings=True)[0].tolist()
        kinds = [k for k in ('policy', 'product') if kind in {'all', k}]
        limits = {'policy': rules * 2, 'product': 40}
        answers = self.backend().query_batch_points('support_knowledge', [models.QueryRequest(query=vector, limit=limits[k], with_payload=['doc_id', 'category'],
            filter=models.Filter(must=[models.FieldCondition(key='kind', match=models.MatchValue(value=k))])) for k in kinds])
        found = []
        for name, answer in zip(kinds, answers):
            hits = [p.payload for p in answer.points]
            if name == 'policy':
                found += [self.rule(i) for i in list(dict.fromkeys(h['doc_id'] for h in hits))[:rules]]
            else:
                found += [self.shelf(c, {h['doc_id'] for h in hits[:10]}) for c in list(dict.fromkeys(h['category'] for h in hits))[:shelves]]
        return found

    def document(self, document_id):
        with self.connect() as db:
            row = db.execute('SELECT payload FROM documents WHERE id=?', (document_id,)).fetchone()
        if not row:
            raise ValueError('资料不存在')
        return json.loads(row[0])

    def ingest(self, directory):
        from qdrant_client import models
        directory = Path(directory).resolve()
        with (self.root / 'knowledge.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError('请先停止应用再导入资料') from exc
            manifest = json.loads((directory / 'manifest.json').read_text())
            products = {r['id']:r for r in manifest['products']}
            if len(products) != len(manifest['products']):
                raise ValueError('商品编号重复')
            prepared = []
            for meta in manifest['documents']:
                path = (directory / meta['file']).resolve()
                if not path.is_relative_to(directory) or meta['kind'] not in {'policy','product'}:
                    raise ValueError('无效路径或资料类型')
                if meta['kind'] == 'product' and meta.get('product_id') not in products:
                    raise ValueError('未知商品引用')
                sections = parse_document(path)
                if not sections or not any(r['text'].strip() for r in sections):
                    raise ValueError(f'{path.name}没有可提取的文字，扫描件请先OCR')
                item = {**meta, 'sections':sections}
                if meta.get('product_id'):
                    item['product_name'] = products[meta['product_id']]['name']
                item['hash'] = hashlib.sha256(json.dumps(item,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                prepared.append(item)
            if len({r['id'] for r in prepared}) != len(prepared):
                raise ValueError('文档编号重复')
            model = self.encoder(download=True)
            model.max_seq_length = 480
            fingerprint = 'multilingual-e5-small:384:chunks-v3-budgeted-60'
            client = self.backend()
            with self.connect() as db:
                old = {r[0]:json.loads(r[1]) for r in db.execute('SELECT id,payload FROM documents')}
                catalog_ids = set(old)
                previous = db.execute('SELECT fingerprint,status FROM index_state WHERE id=1').fetchone()
                db.execute("INSERT OR REPLACE INTO index_state VALUES (1,'importing',?)", (fingerprint,))
            try:
                if not client.collection_exists('support_knowledge') or not previous or previous[0] != fingerprint:
                    if client.collection_exists('support_knowledge'):
                        client.delete_collection('support_knowledge')
                    client.create_collection('support_knowledge', vectors_config=models.VectorParams(size=384,distance=models.Distance.COSINE,on_disk=True))
                    for key in ('doc_id','kind','product_id','category'):
                        client.create_payload_index('support_knowledge', key, models.PayloadSchemaType.KEYWORD)
                    old = {}
                if previous and previous[1] != 'ready':
                    old = {}
                expected_points = 0
                for item in prepared:
                    if old.get(item['id'],{}).get('hash') != item['hash']:
                        chunks = []
                        sections = item['sections']
                        if item['kind'] == 'policy':
                            # A policy is a single rule: keep its conditions and exceptions together.
                            sections = [{'id':'policy','location':item['title'],'text':'\n\n'.join(r['text'] for r in sections)}]
                        for section in sections:
                            ids = model.tokenizer.encode(section['text'],add_special_tokens=False)
                            available = max(64,460-len(model.tokenizer.encode('passage: '+item['title'][:40],add_special_tokens=False)))
                            for start in range(0,max(1,len(ids)-60),max(1,available-60)):
                                text = model.tokenizer.decode(ids[start:start+available],skip_special_tokens=True)
                                source_id = str(uuid.uuid5(uuid.NAMESPACE_URL, item['id']+item['hash']+section['id']+str(start)))
                                chunks.append({'id':source_id,'doc_id':item['id'],'title':item['title'],'kind':item['kind'], 'category':item['category'], 'product_id':item.get('product_id',''), 'version':item['version'],'section':section['id'],'location':section['location'],'content':text})
                        client.delete('support_knowledge', models.FilterSelector(filter=models.Filter(must=[models.FieldCondition(key='doc_id',match=models.MatchValue(value=item['id']))])),wait=True)
                        for start in range(0,len(chunks),32):
                            batch = chunks[start:start+32]
                            vectors = model.encode(['passage: '+r['title'][:40]+' '+r['content'] for r in batch],normalize_embeddings=True,batch_size=32)
                            client.upsert('support_knowledge',[models.PointStruct(id=r['id'],vector=v.tolist(),payload=r) for r,v in zip(batch,vectors)],wait=True)
                        item['chunk_count'] = len(chunks)
                        with self.connect() as db:
                            db.execute('INSERT OR REPLACE INTO documents VALUES (?,?)',(item['id'],json.dumps(item,ensure_ascii=False)))
                    expected_points += item.get('chunk_count',old.get(item['id'],{}).get('chunk_count',0))
                for removed in catalog_ids-{r['id'] for r in prepared}:
                    client.delete('support_knowledge',models.FilterSelector(filter=models.Filter(must=[models.FieldCondition(key='doc_id',match=models.MatchValue(value=removed))])),wait=True)
                if client.count('support_knowledge',exact=True).count != expected_points:
                    raise ValueError('索引片段数量校验失败，请重新导入')
                with self.connect() as db:
                    db.execute('DELETE FROM aliases')
                    for product in products.values():
                        for alias in {product['id'], product['name'],product.get('model',''),*product.get('aliases',[])}-{''}:
                            db.execute('INSERT OR IGNORE INTO aliases VALUES (?,?,?)',(normalized(alias),product['id'],json.dumps(product,ensure_ascii=False)))
                    for removed in catalog_ids-{r['id'] for r in prepared}:
                        db.execute('DELETE FROM documents WHERE id=?',(removed,))
                    db.execute("UPDATE index_state SET status='ready' WHERE id=1")
            except Exception:
                with self.connect() as db:
                    db.execute("UPDATE index_state SET status='failed' WHERE id=1")
                raise
            return {'documents':len(prepared),'products':len(products),'status':'ready'}


def parse_document(path):
    suffix = path.suffix.lower()
    if suffix == '.pdf':
        from pypdf import PdfReader
        return [{'id':str(i+1),'location':f'第{i+1}页','text':page.extract_text() or ''} for i,page in enumerate(PdfReader(path).pages)]
    if suffix == '.docx':
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        texts = []
        for block in Document(path).iter_inner_content():
            texts.append(block.text if isinstance(block,Paragraph) else '\n'.join(' | '.join(c.text for c in row.cells) for row in block.rows) if isinstance(block,Table) else '')
        text = '\n\n'.join(texts)
    elif suffix in {'.txt','.md'}:
        text = path.read_text(encoding='utf-8-sig')
    else:
        raise ValueError(f'不支持文件格式：{suffix}')
    import re
    parts = re.split(r'(?m)(?=^#{1,6} )',text)
    return [{'id':str(i+1),'location':p.splitlines()[0].lstrip('# ').strip()[:100], 'text':p.strip()} for i,p in enumerate(parts) if p.strip()]


from functools import lru_cache


@lru_cache(maxsize=4)
def get_knowledge(root):
    return KnowledgeStore(root)
