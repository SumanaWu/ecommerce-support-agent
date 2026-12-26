"""页面共用的当前客户、会话与服务。由 app.py 在每次运行开始时写入。"""
import html
import re
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent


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


def draw(markup):
    """输出本项目生成的 HTML；其中的数据必须先经过 esc()。"""
    st.markdown(re.sub(r'\s*\n\s*', '', markup), unsafe_allow_html=True)


def inject_styles():
    st.html('<style>' + ''.join((HERE / name).read_text(encoding='utf-8') for name in ('theme.css', 'style.css')) + '</style>')
