"""引用归组：一句话一个编号，编号与参考资料的每一排对应。"""
import re
from uuid import uuid4

from ui.citations import cited


def plain(text):
    """去掉提示内容，只留编号，便于核对位置。"""
    return re.sub(r'<a class="cite"[^>]*>(\d+)<span class="tip">.*?</span></span></a>|<a class="cite"[^>]*>(\d+)<.*?</a>', lambda m: f'({m[1] or m[2]})', text)


def source(key, doc=None, **extra):
    return {'id': key, 'doc_id': doc or key, 'title': (doc or key) + '标题', 'content': key + '正文', **extra}


def test_one_sentence_gets_one_number_and_same_documents_reuse_it():
    sources = [source(k) for k in ('S1', 'S2', 'S3', 'S4')]
    text, groups, rest = cited('承重[S1]都是七十千克[S2][S1]。七天内可退[S3]。五款一样[S1][S2]。没有依据的句子。', sources)
    assert plain(text) == '承重都是七十千克(1)。七天内可退(2)。五款一样(1)。没有依据的句子。'
    assert [[d['code'] for d in g] for g in groups] == [['S1', 'S2'], ['S3']]
    assert [d['code'] for d in rest] == ['S4']


def test_citations_after_the_full_stop_belong_to_that_sentence():
    text, groups, _ = cited('Keep it dry.[S1][S2] Returns take 7.5 days [S3].', [source(k) for k in ('S1', 'S2', 'S3')])
    assert plain(text) == 'Keep it dry(1). Returns take 7.5 days(2).' and len(groups) == 2


def test_parts_of_one_document_merge_and_web_pages_join_the_numbering():
    sources = [source('S1', 'SKU-1', location='规格'), source('S2', 'SKU-1', location='维护'), {'id': 'W1', 'url': 'https://example.com/a', 'title': '网页甲'}]
    text, groups, rest = cited('可以[S1][S2]。一般如此[W1]。', sources)
    assert plain(text) == '可以(1)。一般如此(2)。'
    assert len(groups[0]) == 1 and len(groups[0][0]['parts']) == 2 and groups[1][0]['url'] == 'https://example.com/a' and not rest


def test_table_cells_keep_their_own_numbers():
    text, groups, _ = cited('| 款式 | 重量 |\n| --- | --- |\n| 甲[S1] | 2千克[S2] |', [source('S1'), source('S2')])
    assert plain(text).splitlines()[-1] == '| 甲(1)| 2千克(2)|' and len(groups) == 2


def test_unknown_numbers_and_model_html_are_not_rendered():
    known, unknown = str(uuid4()), str(uuid4())
    text, groups, _ = cited(f'**结论：**看这条[来源ID：{known}][{unknown}]，<script>alert(1)</script> 3<5。\n\n来源：甲', [source(known)])
    assert plain(text) == '**结论**：看这条，&lt;script>alert(1)&lt;/script> 3<5(1)。' and len(groups) == 1
    assert cited('没有资料', []) == ('没有资料', [], [])
