"""资料库：导入、检索、按品类合并、读取各种文件。"""
import fcntl
import json
from collections import Counter
from pathlib import Path

import pytest

from src.knowledge import KnowledgeStore, parse_document
from tests.conftest import GOODS

ROOT = Path(__file__).resolve().parents[1]


def test_search_returns_single_rules_and_whole_categories(library):
    found = library.find('签收后几天可以退货', 'policy', rules=2)
    assert found[0]['id'] == 'POL-001' and '七日内' in found[0]['content'] and len(found) == 2
    goods = library.find('键盘承重多少', 'product', shelves=1)
    assert goods[0]['category'] == '键盘' and goods[0]['files'] == ['SKU-002']
    assert {s['kind'] for s in library.find('退货')} == {'policy', 'product'}


def test_products_are_matched_by_any_of_their_names(library):
    assert {library.product(n)['id'] for n in ('升降桌', GOODS['升降桌'].upper().replace(' ', '  '), 'M1', 'P1')} == {'P1'}
    assert library.product('没有的东西') == {}
    with pytest.raises(ValueError):
        library.shelf('没有的品类')


def test_reimport_replaces_and_removes(library, shelf):
    before = library.backend().count('support_knowledge').count
    library.ingest(shelf)
    assert library.backend().count('support_knowledge').count == before
    (shelf / 'p1.md').write_text('# 退货期限\n\n签收后十日内可以申请。')
    manifest = json.loads((shelf / 'manifest.json').read_text())
    manifest['documents'] = [d for d in manifest['documents'] if d['id'] != 'SKU-002']
    (shelf / 'manifest.json').write_text(json.dumps(manifest))
    library.ingest(shelf)
    assert library.categories('product') == ['升降桌'] and library.documents()['total'] == 4
    assert '十日内' in library.find('退货期限', 'policy', rules=1)[0]['content']


def test_import_needs_the_application_stopped(library, shelf):
    with (library.root / 'knowledge.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        with pytest.raises(ValueError, match='停止应用'):
            library.ingest(shelf)


def test_empty_library_says_so(tmp_path):
    with pytest.raises(ValueError, match='还没有导入'):
        KnowledgeStore(tmp_path).find('退货')


def test_word_and_pdf_files_are_read(tmp_path):
    from docx import Document
    from pypdf import PdfWriter
    doc = Document()
    doc.add_heading('规格', 1)
    doc.add_paragraph('USB-C')
    table = doc.add_table(rows=2, cols=2)
    table.cell(1, 0).text = '500ml'
    doc.save(tmp_path / 'a.docx')
    assert '500ml' in parse_document(tmp_path / 'a.docx')[0]['text']
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(tmp_path / 'a.pdf')
    assert parse_document(tmp_path / 'a.pdf')[0]['text'] == ''


def test_shipped_corpus_is_complete_and_covers_the_sample_orders():
    from src.backend.seed import ORDERS
    data = json.loads((ROOT / 'knowledge/manifest.json').read_text())
    kinds = [d['kind'] for d in data['documents']]
    assert (len(data['products']), kinds.count('policy'), kinds.count('product'), len({d['id'] for d in data['documents']})) == (1000, 200, 1000, 1200)
    shelves = Counter(d['category'] for d in data['documents'] if d['kind'] == 'product')
    assert len(shelves) == 200 and set(shelves.values()) == {5}
    assert {r['sku'] for r in ORDERS} <= {r['id'] for r in data['products']}
    assert all(parse_document(ROOT / 'knowledge' / d['file']) for d in data['documents'])
