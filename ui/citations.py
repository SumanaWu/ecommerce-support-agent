"""引用归组：同一句话用到的全部资料合成一个带圈编号，参考资料中每个编号占一排。"""
import re

import streamlit as st

from src.context import CITATION, SOURCE_LINE
from ui.context import draw, esc, prose, say, tag

# 一句话到句末标点为止；标点后面紧跟的引用仍属于这句话。引用先换成 \ue000序号\ue001，不会与正文混淆。
SENTENCE = re.compile(r'(.+?)((?:[。！？!?；;…]|\.(?=[\s\ue000]|$))+["”’」）)]*|$)((?:\s*\ue000\d+\ue001)*)')
MARK = re.compile(r'\s*\ue000(\d+)\ue001')


def documents(sources):
    """把同一份资料的多个片段合并，返回 (资料列表, {片段编号: 资料序号})。"""
    found, place = {}, {}
    for source in sources:
        key = source.get('url') or source.get('doc_id') or source.get('id')
        if not key:
            continue
        entry = found.setdefault(key, {'title': source.get('title') or key, 'url': source.get('url'), 'code': source.get('doc_id'), 'version': source.get('version'), 'parts': []})
        part = (source.get('location') or '', source.get('content') or '')
        if part not in entry['parts']:
            entry['parts'].append(part)
        if source.get('id'):
            place[str(source['id'])] = list(found).index(key)
    return list(found.values()), place


def cited(text, sources, anchor='ref'):
    """返回 (可直接显示的正文, [[资料]…] 按编号排列, 没有被引用的资料)。"""
    docs, place = documents(sources)
    text = SOURCE_LINE.sub('', text)
    if place:
        text = re.sub(r'\[(?:来源ID[:：]\s*)?(' + '|'.join(map(re.escape, place)) + r')\]', lambda m: f'\ue000{place[m[1]]}\ue001', text)
    text = CITATION.sub('', text)
    # 正文来自模型，其中的 HTML 一律按文字显示；编号由程序生成。
    text, groups = re.sub(r'<(?=[A-Za-z/!])', '\ue002', text), {}

    def number(match):
        body, end, after = match.groups()
        used = tuple(sorted({int(i) for i in MARK.findall(body + after)}))
        if not used:
            return match[0]
        index = groups.setdefault(used, len(groups) + 1)
        tip = tag('span', *(tag('span', esc(docs[i]['title'])) for i in used), cls='tip')
        return MARK.sub('', body).rstrip() + tag('a', str(index), tip, cls='cite', href=f'#{anchor}-{index}') + end
    lines = []
    for line in text.split('\n'):
        cells = line.split('|') if line.lstrip().startswith('|') else [line]
        lines.append('|'.join(SENTENCE.sub(number, cell) for cell in cells))
    seen = {i for used in groups for i in used}
    return prose(re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()).replace('\ue002', '&lt;'), [[docs[i] for i in used] for used in groups], [d for i, d in enumerate(docs) if i not in seen]


def _document(doc):
    title = doc['title']
    if doc['url']:
        draw(tag('a', tag('span', say('网页'), cls='web'), esc(title[:44] + '…' if len(title) > 45 else title), cls='doc', href=doc['url'], target='_blank', rel='noopener noreferrer'))
        return
    with st.popover(title[:26] + '…' if len(title) > 27 else title):
        st.markdown(f'**{title}**')
        st.caption(' · '.join(v for v in (doc['code'], doc['version']) if v and v != title))
        for _, content in doc['parts']:
            # 弹窗已有标题；原文的一级标题去掉，小节标题降为粗体。
            st.markdown(re.sub(r'(?m)^#{1,4} (.+)$', r'**\1**', re.sub(r'(?m)\A\s*# .*$', '', content)))


def references(groups, rest, key, anchor='ref'):
    """参考资料：①②③ 各占一排；查过但没有写进回答的放在最后。"""
    if not groups and not rest:
        return
    with st.container(key='refs_' + key, gap=None):
        draw(tag('p', say('参考资料'), cls='refs-title'))
        for index, docs in enumerate(groups, 1):
            with st.container(horizontal=True, key=f'ref_{key}_{index}', vertical_alignment='center'):
                draw(tag('span', str(index), cls='ring', id=f'{anchor}-{index}'))
                for doc in docs:
                    _document(doc)
        if rest:
            with st.container(horizontal=True, key=f'ref_{key}_rest', vertical_alignment='center'):
                draw(tag('span', say('也查过' if groups else '查阅过'), cls='rest'))
                for doc in rest:
                    _document(doc)
