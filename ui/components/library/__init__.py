"""资料库组件：把全部资料整理成可以连续浏览的目录，一次交给浏览器，滑动、搜索和筛选都不再请求后端。"""
import re
from collections import Counter, defaultdict
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent
MOST, CLAUSE = .8, re.compile(r'(?<=[。；!?！？;])')


def _body(text):
    """去掉 Markdown 标题和引用符号，只留正文。"""
    return '\n'.join(line.lstrip('> ').strip() for line in text.splitlines() if line.strip() and not line.startswith('#')).strip()


def _plain(part):
    return part.strip(' 。；;，')


def digest(catalog):
    """找出重复内容：多个分类都有的套话只在顶部出现一次，同分类共有的规格放在分类标题下，每条只显示自己独有的部分。

    只看重复情况，不依赖章节名或文案，导入其他资料同样适用。
    """
    texts, index, result = [], {}, []

    def ref(text):
        if text not in index:
            index[text] = len(texts)
            texts.append(text)
        return index[text]

    for kind in ('policy', 'product'):
        docs = [d for d in catalog if d['kind'] == kind]
        if not docs:
            continue
        sizes, parsed, seen = Counter(d['category'] for d in docs), [], defaultdict(Counter)
        for doc in docs:
            sections = [(s['location'], _body(s['text'])) for s in doc['sections']]
            sections = [(title, body) for title, body in sections if body]
            # 只差分类名的套话视为同一句。
            clauses = [(title, c.strip(), c.strip().replace(doc['category'], '◯')) for title, body in sections for c in CLAUSE.split(body) if c.strip()]
            parsed.append((doc, sections, clauses))
            for part in {c for _, _, c in clauses} | {_plain(p) for _, _, c in clauses for p in c.split('，')}:
                seen[part][doc['category']] += 1

        def repeated(part):
            """在多个分类里几乎每条都出现。"""
            full = sum(n >= sizes[c] * MOST for c, n in seen[part].items())
            return full >= max(3, len(sizes) * .2)
        common, groups = defaultdict(list), {}
        for doc, sections, clauses in parsed:
            category, model = doc['category'], re.search(r'型号[：:]?\s*([A-Za-z0-9][A-Za-z0-9-]+)', ' '.join(b for _, b in sections))
            model = model[1] if model else ''
            group = groups.setdefault(category, {'category': category, 'shared': [], 'docs': []})
            lead = []
            for title, clause, same in clauses:
                if repeated(same):
                    title = '' if title.endswith(doc['title']) else title
                    if '◯' not in same and clause not in common[title]:
                        common[title].append(clause)
                elif sizes[category] > 1 and seen[same][category] == sizes[category]:
                    if clause not in group['shared']:
                        group['shared'].append(clause)
                elif doc['id'] not in clause and not (model and model in clause):
                    parts = [p for p in clause.split('，') if not repeated(_plain(p.replace(category, '◯')))]
                    if parts:
                        lead.append('，'.join(parts).rstrip('，；;') + ('' if parts[-1][-1] in '。！？!?' else '；'))
            name = re.sub(r'^' + re.escape(doc['id']) + r'\s*', '', doc['title'])
            text = ''.join(lead).rstrip('；')
            group['docs'].append({'id': doc['id'], 'name': name, 'model': model, 'lead': text or name, 'version': doc.get('version', ''), 'sections': [[ref(t), ref(b)] for t, b in sections]})
        result.append({'kind': kind, 'common': [[t, ''.join(c)] for t, c in common.items()], 'groups': list(groups.values())})
    return {'kinds': result, 'texts': texts}


@st.cache_resource
def _component():
    return st.components.v2.component('support_library', html='<div class="library"></div>', css=(HERE / 'library.css').read_text(encoding='utf-8'), js=(HERE / 'library.js').read_text(encoding='utf-8'))


def library(data, labels, icons, names):
    """渲染资料库。labels 是界面文案，names 是英文界面下的分类名。"""
    return _component()(data={**data, 'labels': labels, 'icons': icons, 'names': names}, key='support_library')
