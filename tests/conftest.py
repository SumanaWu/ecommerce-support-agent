import json
import os
import tempfile

import pytest
from qdrant_client import QdrantClient

os.environ['SUPPORT_DATA_DIR'] = tempfile.mkdtemp()  # 导入时就会建库，先指到临时目录，不碰真实数据

from src import events, telemetry, tools, weather
from src.agents import greeter
from src.backend.db import get_engine, get_session_factory
from src.backend.seed import ORDERS, seed
from src.knowledge import KnowledgeStore
from src.service import SupportService
from tests.team import Model, Team

RULES = {'退货期限': '签收后七日内可以申请无理由退货。', '配送时效': '普通配送参考三至五个工作日。', '发票': '订单完成后可以申请电子发票。'}
GOODS = {'升降桌': 1004, '键盘': 1002}
GOODS = {name: next(o['item'] for o in ORDERS if o['order_id'] == number) for name, number in GOODS.items()}  # 别名跟着样例订单走


@pytest.fixture(autouse=True)
def team(monkeypatch):
    """离线测试不碰真实模型。"""
    import streamlit as st
    st.cache_resource.clear()
    st.cache_data.clear()
    monkeypatch.delenv('SUPPORT_DISABLE', raising=False)
    telemetry.latest.clear()
    team = Team()
    for module in ('runner', 'memory_agent', 'title', 'clerk'):
        monkeypatch.setattr(f'src.agents.{module}.get_llm', lambda: Model(team))
    monkeypatch.setattr(greeter, 'get_llm', lambda temperature: Model(team))
    monkeypatch.setattr(weather, 'look', lambda city, clock: {})
    monkeypatch.setattr(events, 'news', lambda city, clock, store: [])
    return team


@pytest.fixture
def business(tmp_path):
    engine = get_engine('sqlite:///' + str(tmp_path / 'business.sqlite'))
    tools.configure_db(engine)
    with get_session_factory(engine)() as session:
        seed(session, ORDERS[:10])  # 固定的小样本，改样例数据时测试不受影响
    yield engine
    engine.dispose()


@pytest.fixture
def svc(business, tmp_path):
    service = SupportService(tmp_path / 'memory.sqlite')
    yield service
    service.close()


class Tokenizer:
    def encode(self, text, **options):
        return [ord(c) for c in text]

    def decode(self, ids, **options):
        return ''.join(chr(c) for c in ids)


class Encoder:
    """按字面重合度给向量，够用来分出先后。"""
    tokenizer = Tokenizer()

    def encode(self, texts, **options):
        import numpy as np
        rows = np.full((len(texts), 384), 1e-3)
        for row, text in zip(rows, texts):
            for char in text.split(': ', 1)[-1]:
                row[ord(char) % 384] += 1
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


@pytest.fixture
def shelf(tmp_path):
    """写一份小资料，返回目录。"""
    folder = tmp_path / 'corpus'
    folder.mkdir()
    documents, products = [], []
    for n, (title, text) in enumerate(RULES.items(), 1):
        (folder / f'p{n}.md').write_text(f'# {title}\n\n## 具体规定\n\n{text}')
        documents.append({'id': f'POL-{n:03d}', 'file': f'p{n}.md', 'title': title, 'kind': 'policy', 'category': title, 'version': '1'})
    for n, (name, alias) in enumerate(GOODS.items(), 1):
        (folder / f's{n}.md').write_text(f'# {name}\n\n## 规格\n\n{name}承重{n}0千克。')
        products.append({'id': f'P{n}', 'name': name, 'name_en': f'Item {n}', 'brand': '样品', 'brand_en': 'Sample', 'price': n * 10, 'category': name, 'model': f'M{n}', 'aliases': [alias]})
        documents.append({'id': f'SKU-{n:03d}', 'file': f's{n}.md', 'title': name, 'kind': 'product', 'category': name, 'version': '1', 'product_id': f'P{n}', 'price': n * 10, 'status': '在售'})
    needs = [{'category': '升降桌', 'text': '久坐腰酸，想站着办公时。'}, {'category': '键盘', 'text': '打字多，想要手感好一点时。'}]
    (folder / 'manifest.json').write_text(json.dumps({'products': products, 'shelves': needs, 'documents': documents}))
    return folder


@pytest.fixture
def library(shelf, tmp_path):
    store = KnowledgeStore(tmp_path / 'library', client=QdrantClient(':memory:'), model=Encoder())
    store.ingest(shelf)
    return store


@pytest.fixture
def shelved(svc, library, monkeypatch):
    """带资料库的服务，规则少，整本在手边。"""
    monkeypatch.setattr('src.agents.desk.get_knowledge', lambda root: library)
    svc.knowledge = library
    return svc


@pytest.fixture
def stocked(shelved, monkeypatch):
    """规则多到放不下，要靠检索。"""
    monkeypatch.setattr('src.knowledge.RULEBOOK_TOKENS', 0)
    return shelved
