"""自定义组件的共同部分：每个组件一个目录，里面是同名的 css 和 js。"""
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent


@st.cache_resource
def build(name, html, *sheets):
    """登记一个组件；dom.js 里的小函数各组件都能用，sheets 是要一起用的公共样式。"""
    read = lambda path: (HERE / path).read_text(encoding='utf-8')
    return st.components.v2.component('support_' + name, html=html, css=''.join(map(read, sheets)) + read(f'{name}/{name}.css'), js=read('dom.js') + read(f'{name}/{name}.js'))
