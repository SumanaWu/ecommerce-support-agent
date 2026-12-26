"""页面共用的当前客户、会话与服务。由 app.py 在每次运行开始时写入。"""
import html
import re
from pathlib import Path

import streamlit as st

from src.context import CITATION, SOURCE_LINE

HERE = Path(__file__).resolve().parent
SUPERSCRIPT = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')


def bind(service, user_id, session_id):
    st.session_state['_support'] = (service, user_id, session_id)


def current():
    return st.session_state['_support']


def esc(value):
    return html.escape(str(value), quote=True)


def tag(name, *children, cls='', **attributes):
    """拼一个 HTML 元素。children 是已处理好的片段，纯文字请先用 say() 或 esc()。"""
    extra = ''.join(f' {k.replace("_", "-")}="{esc(v)}"' for k, v in {'class': cls, **attributes}.items() if v != '')
    return f'<{name}{extra}>' + ''.join(str(c) for c in children if c) + f'</{name}>'


def say(text, *values):
    """翻译并转义一段界面文字。"""
    from ui.i18n import tr
    return esc(tr(text, *values))


EDGE = re.compile(r'^([“‘《「（(]*)(.*?)([：:，,。；;！!？?”’》」）)]*)$')


def prose(text):
    """标点贴着 ** 时，中文加粗会原样显示成星号；把两端标点移到加粗外面。"""
    return re.sub(r'\*\*([^*\n]+)\*\*', lambda m: '{0}**{1}**{2}'.format(*EDGE.match(m[1]).groups()) if EDGE.match(m[1])[2] else m[0], text)


def cited(text, sources):
    """把资料长编号换成按出现顺序排列的上标，返回 (正文, {资料编号: 序号})。来源行由来源按钮代替。"""
    text = SOURCE_LINE.sub('', text)
    known = [s['id'] for s in sources if s.get('id')]
    used = [i for m in CITATION.finditer(text) if (i := re.search(r'[0-9a-f-]{36}', m[0])[0]) in known]
    numbers = {identifier: n for n, identifier in enumerate(dict.fromkeys(used + known), 1)}
    text = CITATION.sub(lambda m: '\x1f' + str(numbers.get(re.search(r'[0-9a-f-]{36}', m[0])[0], '')).translate(SUPERSCRIPT), text)
    text = re.sub(r'(?<=[⁰¹²³⁴⁵⁶⁷⁸⁹])\x1f(?=[⁰¹²³⁴⁵⁶⁷⁸⁹])', ',', text).replace('\x1f', '')  # 相邻引用用逗号隔开，避免 1、3 看成 13
    return prose(re.sub(r'\n{3,}', '\n\n', text).strip()), numbers


def draw(markup):
    """输出本项目生成的 HTML；其中的数据必须先经过 esc()。"""
    st.markdown(re.sub(r'\s*\n\s*', '', markup), unsafe_allow_html=True)


def inject_styles():
    st.html('<style>' + ''.join((HERE / name).read_text(encoding='utf-8') for name in ('theme.css', 'style.css')) + '</style>')
