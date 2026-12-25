"""资料库：重复内容只出现一次，每条都能直接看到自己的规定，导入的其他资料同样适用。"""
import json

from tests.helpers import open_app, shown
from tests.test_actions import business
from tests.test_customer_refunds import svc
from ui.components.library import digest


def document(identifier, title, kind, category, *sections):
    return {'id': identifier, 'title': title, 'kind': kind, 'category': category, 'version': '1',
        'sections': [{'location': name, 'text': f'## {name}\n\n{text}'} for name, text in sections]}


def catalog():
    policies = [document(f'POL-{c}{n}', f'POL-{c}{n} {name}规定{n}', 'policy', name, ('核心规定', f'{name}的第{n}条独有规定。'), ('适用范围', f'本条适用于{name}。以订单快照为准。'))
        for c, name in enumerate(['退款', '配送', '发票', '优惠']) for n in range(3)]
    products = [document(f'SKU-{n}', f'耳机 0{n}款', 'product', '耳机', ('规格', f'商品编号SKU-{n}，型号EL-0{n}。续航{n}0小时；蓝牙5.3。')) for n in range(1, 4)]
    return policies + products


def test_digest_moves_repeated_text_out_of_each_row():
    data = digest(catalog())
    policy, product = data['kinds']
    assert [g['category'] for g in policy['groups']] == ['退款', '配送', '发票', '优惠']
    assert policy['groups'][0]['docs'][1]['lead'] == '退款的第1条独有规定。'
    assert ''.join(text for _, text in policy['common']).count('以订单快照为准。') == 1
    headphones = product['groups'][0]
    assert headphones['shared'] == ['蓝牙5.3。']
    assert [d['model'] for d in headphones['docs']] == ['EL-01', 'EL-02', 'EL-03']
    assert [d['lead'] for d in headphones['docs']] == ['续航10小时', '续航20小时', '续航30小时']


def test_digest_keeps_every_full_text():
    source = catalog()
    data = digest(source)
    kept = {d['id']: ''.join(data['texts'][body] for _, body in d['sections']) for k in data['kinds'] for g in k['groups'] for d in g['docs']}
    assert set(kept) == {d['id'] for d in source}
    for item in source:
        assert all(s['text'].split('\n\n', 1)[1] in kept[item['id']] for s in item['sections'])


def test_digest_accepts_a_single_unstructured_document():
    data = digest([{'id': 'X', 'title': '说明', 'kind': 'policy', 'category': '其他', 'version': '', 'sections': [{'location': '正文', 'text': '只有一句话'}]}])
    assert data['kinds'][0]['groups'][0]['docs'][0]['lead'] == '只有一句话'


def test_library_page_with_and_without_documents(svc, monkeypatch):
    app = open_app('library', svc, monkeypatch)
    assert '资料库还是空的' in shown(app) and any('ingest_knowledge' in c.value for c in app.code)
    with svc.knowledge.connect() as db:
        for item in catalog():
            db.execute('INSERT INTO documents VALUES (?,?)', (item['id'], json.dumps(item, ensure_ascii=False)))
    app = open_app('library', svc, monkeypatch)
    assert '资料库还是空的' not in shown(app)
