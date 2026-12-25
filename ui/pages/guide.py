"""使用指南：左侧目录、右侧连续正文，每句测试话术都可以复制。"""
import re
from pathlib import Path

import streamlit as st

from ui.context import current, draw, esc, prose, tag
from ui.i18n import english, tr

svc, _, _ = current()
root = Path(__file__).resolve().parents[2]
text = (root / 'docs' / ('usage_and_scenarios.en.md' if english() else 'usage_and_scenarios.md')).read_text(encoding='utf-8')
text = text.replace('__PROJECT_ROOT__', str(root)).replace('__DATA_ROOT__', str(Path(svc.store.path).resolve().parent))
intro, *sections = re.split(r'\n(?=## )', text)
# 顶部的语言切换链接只对仓库页面有用。
intro = re.sub(r'(?m)^\[?(?:English|中文).*$\n?', '', intro)
st.html('<style>[data-testid="stMainBlockContainer"]{max-width:1160px}</style>')
directory, content = st.columns([1, 3], gap='large')
with directory:
    links = (tag('a', esc(re.sub(r'\s*[（(][^（）()]*[)）]$', '', s.splitlines()[0][3:])), href=f'#part-{i}') for i, s in enumerate(sections, 1))
    draw(tag('nav', *links, cls='toc', aria_label=tr('目录')))
with content:
    st.markdown(prose(intro))
    for index, section in enumerate(sections, 1):
        title, _, body = section.partition('\n')
        st.header(title[3:], anchor=f'part-{index}')
        st.markdown(prose(body))
