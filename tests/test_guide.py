"""使用指南：页面直接读文档，中英文一一对应，每句示例都能发出去。"""
from pathlib import Path

from tests.helpers import language, open_app
from ui.components.guide import VIEWS, read
from ui.i18n import EN

DOCS = Path(__file__).resolve().parents[1] / 'docs'


def test_both_languages_have_the_same_modules():
    (chinese, note), (english, end) = (read((DOCS / f'usage_and_scenarios{x}.md').read_text()) for x in ('', '.en'))
    shape = lambda modules: [(m['view'], [(len(i['points']), [l['who'] for l in i['lines']], [bool(s['say']) for s in i['steps']]) for i in m['items']]) for m in modules]
    assert shape(chinese) == shape(english) and [m['view'] for m in chinese] == VIEWS and note['about'] and end['about']
    for modules in (chinese, english):
        views = {m['view']: m['items'] for m in modules}
        assert all([l['who'] for l in s['lines']][:2] == ['user', 'helper'] and all(l['text'] for l in s['lines']) for s in views['scenes'])
        assert all(s['note'] for i in views['scripts'] for s in i['steps']) and all(i['body'] for name in ('journey', 'questions') for i in views[name])


def test_guide_page_opens_in_both_languages(svc, monkeypatch):
    app = open_app('guide', svc, monkeypatch)
    assert '# 使用指南' in [m.value for m in app.markdown]
    assert '# ' + EN['使用指南'] in [m.value for m in language(app, 'English').markdown]
