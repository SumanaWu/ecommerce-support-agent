"""使用指南组件：五个模块切换着看。要发送的话和要打开的页面通过 do 事件交回页面处理。"""
import re

from ui.components import build

VIEWS = ['journey', 'scenes', 'pages', 'questions', 'scripts']


def guide(data, key):
    return build('guide', '<div class="guide"></div>')(data=data, key=key, on_do_change=lambda: None)


def read(text):
    """二级标题是模块，三级标题是其中一项。返回模块列表和最后的补充说明。"""
    modules = []
    for part in text.split('\n## ')[1:]:
        title, _, body = part.partition('\n')
        about, *items = body.split('\n### ')
        modules.append({'title': title.strip(), 'about': about.strip(), 'items': [item(*i.split('\n', 1)) for i in items]})
    *modules, last = modules
    return [{**m, 'view': view} for m, view in zip(modules, VIEWS, strict=True)], last


def item(title, body):
    """一项里可以有正文、要点、对话（- 谁：说了什么，先开口的是客户）和步骤（1. `要发送的话` 预期）。"""
    points, steps = re.findall(r'(?m)^- (.+)$', body), re.findall(r'(?m)^\d+\. (?:`([^`]+)`)?\s*(.*)$', body)
    lines = [p.partition('：' if '：' in p.split(' ')[0] else ': ') for p in points]
    return {'title': title.strip(), 'body': re.sub(r'(?m)^(?:- |\d+\. ).*\n?', '', body).strip(), 'points': points, 'steps': [{'say': say, 'note': note} for say, note in steps],
        'lines': [{'who': 'user' if who == lines[0][0] else 'helper', 'text': text} for who, _, text in lines]}
