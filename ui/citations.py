"""引用归组：同一句话用到的全部资料合成一个带圈编号，参考资料中每个编号占一排。"""
import re

import streamlit as st

from src.context import UNKNOWN
from ui.context import draw, esc, prose, say, tag

# 一句话到句末标点为止；标点后面紧跟的引用仍属于这句话。引用先换成 \ue000序号\ue001，不会与正文混淆。
SENTENCE = re.compile(r'(.+?)((?:[。！？!?；;…]|\.(?=[\s\ue000]|$))+["”’」）)]*|$)((?:\s*\ue000\d+\ue001)*)')
MOST_FILES = 5  # 一个品类的款式太多时，合成一份显示
MARK = re.compile(r'\s*\ue000(\d+)\ue001')


def cited(text, sources, anchor='ref'):
    """返回 (可直接显示的正文, [[资料]…] 按编号排列)。"""
    place = {s['id']: i for i, s in enumerate(sources)}
    if place:
        text = re.sub(r'\[(' + '|'.join(map(re.escape, place)) + r')\]', lambda m: f'\ue000{place[m[1]]}\ue001', text)
    text = UNKNOWN.sub('', text)
    # 正文来自模型，其中的 HTML 一律按文字显示；编号由程序生成。
    text, groups = re.sub(r'<(?=[A-Za-z/!])', '\ue002', text), {}

    def number(match):
        body, end, after = match.groups()
        used = tuple(sorted({int(i) for i in MARK.findall(body + after)}))
        if not used:
            return match[0]
        index = groups.setdefault(used, len(groups) + 1)
        tip = tag('span', *(tag('span', esc(sources[i]['title'])) for i in used), cls='tip')
        return MARK.sub('', body).rstrip() + tag('a', str(index), tip, cls='cite', href=f'#{anchor}-{index}') + end
    lines = []
    for line in text.split('\n'):
        cells = line.split('|') if line.lstrip().startswith('|') else [line]
        lines.append('|'.join(SENTENCE.sub(number, cell) for cell in cells))
    return prose(re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()).replace('\ue002', '&lt;'), [[sources[i] for i in used] for used in groups]


def _show(title, code, content, version=''):
    with st.popover(title[:26] + '…' if len(title) > 27 else title):
        st.markdown(f'**{title}**')
        if code:
            st.caption(' '.join(v for v in (code, version) if v))
        # 弹窗已有标题；原文的一级标题去掉，小节标题降为粗体。
        st.markdown(re.sub(r'(?m)^#{1,4} (.+)$', r'**\1**', re.sub(r'(?m)^\s*# .*$', '', content)))


def _source(source, library):
    """网页给链接；平台资料逐份列出文件，点开看原文。"""
    title = source['title']
    if source.get('url'):
        draw(tag('a', tag('span', say('网页'), cls='web'), esc(title[:44] + '…' if len(title) > 45 else title), cls='doc', href=source['url'], target='_blank', rel='noopener noreferrer'))
        return
    if not 0 < len(source.get('files') or []) <= MOST_FILES:
        return _show(title, '', source['content'].replace('\n', '\n\n'))
    for doc_id in source['files']:
        try:
            doc = library.document(doc_id)
        except ValueError:
            continue  # 资料后来被删掉了
        name = doc['title'].removeprefix(doc_id).strip()
        _show(f'{doc_id} {name}' if doc['kind'] == 'product' else name, doc_id, '\n\n'.join(s['text'] for s in doc['sections']), doc.get('version', ''))


def references(groups, key, library, anchor='ref', looked=()):
    """参考资料：①②③ 各占一排，依次列出文件。联网查过但正文没标的，最后单列一排。"""
    if not groups and not looked:
        return
    with st.container(key='refs_' + key, gap=None):
        draw(tag('p', say('参考资料'), cls='refs-title'))
        for index, sources in enumerate(groups, 1):
            with st.container(horizontal=True, key=f'ref_{key}_{index}', vertical_alignment='center'):
                draw(tag('span', str(index), cls='ring', id=f'{anchor}-{index}'))
                for source in sources:
                    _source(source, library)
        if looked:
            with st.container(horizontal=True, key=f'ref_{key}_looked', vertical_alignment='center'):
                draw(tag('span', say('回答时查过'), cls='looked'))
                for source in looked:
                    _source(source, library)
