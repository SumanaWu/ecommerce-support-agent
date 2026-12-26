"""使用指南：内容读自 docs，分成五个模块；示例和脚本里的话可以一键发到对话。"""
from pathlib import Path

import streamlit as st

from ui import art
from ui.components.guide import guide, read
from ui.i18n import english, tr

ROOT = Path(__file__).resolve().parents[2]
modules, note = read((ROOT / 'docs' / ('usage_and_scenarios.en.md' if english() else 'usage_and_scenarios.md')).read_text(encoding='utf-8'))
st.markdown('# ' + tr('使用指南'))
result = guide({'modules': modules, 'note': note, 'pages': ['chat', 'preferences', 'library', '', 'admin'],
    'icons': [art.icon(n, 28) for n in ('advice', 'parcel', '人体工学鼠标', 'slip', 'web', 'habit')], 'moduleIcons': [art.icon(n, 34) for n in ('parcel', 'advice', 'book', 'web', 'slip')],
    'pageIcons': [art.icon(n, 30) for n in ('advice', 'habit', 'book', 'parcel', 'slip')], 'faces': {name: Path(path).read_text(encoding='utf-8') for name, path in art.AVATARS.items()},
    'labels': {k: tr(v) for k, v in {'send': '发到对话里', 'again': '再看一遍', 'open': '打开这一页', 'search': '搜索问题，例如：退款', 'none': '没有找到。换个词试试，或者直接去对话里问。', 'step': '第 {0} 步做完了', 'finished': '这个脚本全部走完了。'}.items()}}, key='guide')
if result.do:
    if result.do['action'] == 'say':
        st.session_state['pending_prompt'] = result.do['value']
    st.switch_page(f"ui/pages/{'chat' if result.do['action'] == 'say' else result.do['value']}.py")
