"""Streamlit 入口：侧栏负责客户与会话，四个页面在顶部导航。"""
from uuid import uuid4

import streamlit as st

from src.service import SupportService
from ui.art import LOGO
from ui.context import bind, draw, inject_styles, say, tag
from ui.i18n import tr

st.set_page_config(page_title=tr('电商订单与售后助手'), page_icon='ui/icon.svg', layout='wide', initial_sidebar_state='auto')


@st.cache_resource
def service():
    return SupportService().start_background()


def keep(name, widget):
    """跳转页面时侧栏控件会恢复默认值，所以客户和语言另存一份，控件只负责改它。"""
    st.session_state[name] = st.session_state[widget]


customer = st.session_state.setdefault('customer', 'customer_a')
pages = [st.Page('ui/pages/chat.py', title=tr('对话'), url_path='chat', default=True), st.Page('ui/pages/library.py', title=tr('资料库'), url_path='library'),
    st.Page('ui/pages/preferences.py', title=tr('我的偏好'), url_path='preferences'), st.Page('ui/pages/guide.py', title=tr('使用指南'), url_path='guide')]
page = st.navigation(pages, position='top')
inject_styles()
svc = service()

with st.sidebar:
    draw(tag('div', LOGO, tag('b', say('电商订单与售后助手')), cls='brand'))
    user_id = st.text_input(tr('客户编号'), customer, key='customer_id', on_change=keep, args=('customer', 'customer_id'), help=tr('用来切换演示客户，不是登录。每位客户只能看到自己的订单。这里是本地模拟，不会真的扣款或退款。'))
    try:
        svc.validate(user_id)
    except ValueError as exc:
        st.error(tr(str(exc)))
        st.stop()
    key = 'session_' + user_id
    session_id = st.session_state.setdefault(key, svc.store.current_session(user_id))

    def open_session(value):
        st.session_state[key] = value
        svc.store.current_session(user_id, value)

    if st.button(tr('新建会话'), key='new_' + user_id, width='stretch'):
        open_session('case_' + uuid4().hex[:8])
        st.switch_page(pages[0])

    # 标题在回复之后才概括好；没好之前侧栏自己隔一秒看一次，不刷新整页。
    @st.fragment(run_every=1 if (user_id, session_id) in svc.naming else None)
    def recent():
        sessions = svc.sessions(user_id)
        if sessions:
            draw(tag('p', say('最近的会话'), cls='side-title'))
        with st.container(gap=None):
            for item in sessions:
                here = item['session_id'] == session_id
                if st.button(item['title'], key=f"open_{'current_' if here else ''}{item['session_id']}", help=tr('{0} 轮对话 · {1}', item['turns'], item['session_id']), width='stretch'):
                    open_session(item['session_id'])
                    st.switch_page(pages[0])
    recent()
    st.segmented_control('Language / 界面语言', ['中文', 'English'], default=st.session_state.setdefault('language', '中文'), required=True, key='ui_language', on_change=keep, args=('language', 'ui_language'), label_visibility='collapsed')

bind(svc, user_id, session_id)
page.run()
