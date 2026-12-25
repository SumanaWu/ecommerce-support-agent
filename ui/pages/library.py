"""资料库：政策与商品连续排列，滑动即可浏览；搜索和展开都在浏览器内完成。"""
import streamlit as st

from ui.art import ICONS
from ui.components.library import digest, library
from ui.context import current
from ui.i18n import EN, english, tr

svc, _, _ = current()


@st.cache_data(show_spinner=False)
def prepared(fingerprint):
    return digest(svc.knowledge.catalog())


catalog = svc.knowledge.catalog()
if not catalog:
    st.markdown('### ' + tr('资料库还是空的'))
    st.markdown(tr('先停止应用，再运行下面的命令导入资料，完成后重新启动。'))
    st.code('python -m scripts.ingest_knowledge --root knowledge', language='bash')
    st.stop()
st.html('<style>[data-testid="stMainBlockContainer"]{max-width:1240px;padding:4rem 1.2rem 0}[data-testid="stMain"]{overflow:hidden}</style>')
data = prepared(tuple((d['id'], d.get('hash')) for d in catalog))
labels = {key: tr(text) for key, text in {'search': '搜索规定、商品、型号或编号', 'clear': '清空搜索', 'categories': '分类', 'policy': '平台政策', 'product': '商品资料', 'count': '{0} 条',
    'shared': '同类都有', 'about': '说明', 'source': '编号', 'common': '以下几条对全部 {0} 份资料都适用，只在这里写一次', 'found': '找到 {0} 条', 'close': '没有完全匹配的内容，下面 {0} 条最接近',
    'none': '没有找到相关资料', 'none_hint': '换一个更短的词试试，或者直接去对话里提问。', 'empty': '资料库还是空的', 'empty_hint': ''}.items()}
names = {g['category']: EN.get(g['category'], g['category']) for kind in data['kinds'] for g in kind['groups']} if english() else {}
library(data, labels, ICONS, names)
