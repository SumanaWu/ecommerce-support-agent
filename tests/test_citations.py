"""引用归组：一句话一个编号，编号与参考资料的每一排对应。"""
import re

from ui.citations import cited


def plain(text):
    """去掉提示内容，只留编号，便于核对位置。"""
    return re.sub(r'<a class="cite"[^>]*>(\d+)<span class="tip">.*?</span></span></a>|<a class="cite"[^>]*>(\d+)<.*?</a>', lambda m: f'({m[1] or m[2]})', text)


def source(key, **extra):
    return {'id': key, 'kind': 'policy', 'title': key + '标题', 'content': key + '正文', 'files': [key], **extra}


def ids(groups):
    return [[s['id'] for s in g] for g in groups]


def test_one_sentence_gets_one_number_and_the_same_files_reuse_it():
    text, groups = cited('承重[S1]都是七十千克[S2][S1]。七天内可退[S3]。五款一样[S1][S2]。没有依据的句子。', [source(k) for k in ('S1', 'S2', 'S3', 'S4')])
    assert plain(text) == '承重都是七十千克(1)。七天内可退(2)。五款一样(1)。没有依据的句子。'
    assert ids(groups) == [['S1', 'S2'], ['S3']]


def test_citations_after_the_full_stop_belong_to_that_sentence():
    text, groups = cited('Keep it dry.[S1][S2] Returns take 7.5 days [S3].', [source(k) for k in ('S1', 'S2', 'S3')])
    assert plain(text) == 'Keep it dry(1). Returns take 7.5 days(2).' and len(groups) == 2


def test_web_pages_join_the_numbering():
    text, groups = cited('可以[S1]。一般如此[W1]。', [source('S1'), {'id': 'W1', 'kind': 'web', 'url': 'https://example.com/a', 'title': '网页甲', 'content': ''}])
    assert plain(text) == '可以(1)。一般如此(2)。' and ids(groups) == [['S1'], ['W1']]


def test_table_cells_keep_their_own_numbers():
    text, groups = cited('| 款式 | 重量 |\n| --- | --- |\n| 甲[S1] | 2千克[S2] |', [source('S1'), source('S2')])
    assert plain(text).splitlines()[-1] == '| 甲(1)| 2千克(2)|' and len(groups) == 2


def test_unknown_numbers_and_model_html_are_not_rendered():
    text, groups = cited('**结论：**看这条[S1][POL-999]，<script>alert(1)</script> 3<5。', [source('S1')])
    assert plain(text) == '**结论**：看这条，&lt;script>alert(1)&lt;/script> 3<5(1)。' and len(groups) == 1
    assert cited('没有资料', []) == ('没有资料', [])


def test_each_number_lists_its_files_and_big_categories_are_combined(stocked, team, monkeypatch):
    from tests.helpers import open_app, say, shown
    from tests.team import call
    team.says('lead', (call('search_library', queries=['退货期限']), call('browse_products', categories=['键盘'])), '七天[POL-001]。承重20千克[CAT-02]。')
    app = say(open_app(service=stocked, monkeypatch=monkeypatch), '几天能退')
    assert '参考资料' in shown(app) and shown(app).count('class="ring"') == 2
    assert '**SKU-002 键盘**' in shown(app) and '七日内' in shown(app)
