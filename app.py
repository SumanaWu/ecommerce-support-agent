"""Streamlit 入口：侧栏负责客户与会话，各页面在顶部导航。"""
from uuid import uuid4

import streamlit as st

from src.service import SupportService
from ui.art import LOGO
from ui.context import bind, draw, inject_styles, say, tag
from ui.i18n import english, tr

st.set_page_config(page_title=tr('电商订单与售后助手'), page_icon='ui/icon.svg', layout='wide', initial_sidebar_state='auto')


@st.cache_resource
def service():
    return SupportService().start_background()


def keep(name, widget):
    """跳转页面时侧栏控件会恢复默认值，所以客户另存一份，控件只负责改它。"""
    st.session_state[name] = st.session_state[widget]


def switch_language():
    st.session_state['language'] = '中文' if english() else 'English'


customer = st.session_state.setdefault('customer', 'customer_a')
pages = [st.Page('ui/pages/chat.py', title=tr('对话'), url_path='chat', default=True), st.Page('ui/pages/preferences.py', title=tr('我的偏好'), url_path='preferences'),
    st.Page('ui/pages/library.py', title=tr('资料库'), url_path='library'), st.Page('ui/pages/guide.py', title=tr('使用指南'), url_path='guide'), st.Page('ui/pages/admin.py', title=tr('后台管理'), url_path='admin')]
page = st.navigation(pages, position='top')
inject_styles()
svc = service()
st.button(tr('Switch to English'), key='ui_language', icon=':material/translate:', on_click=switch_language, help=tr('Switch to English'))  # 用对方的语言写，看不懂当前界面的人也认得

with st.sidebar:
    draw(tag('div', LOGO, tag('b', say('电商订单与售后助手')), cls='brand'))
    known = svc.customers.ids()
    user_id = st.selectbox(tr('客户编号'), known if customer in known else [*known, customer], (known + [customer]).index(customer), key='customer_id', on_change=keep, args=('customer', 'customer_id'), accept_new_options=True, help=tr('选一位演示客户，也可以输入新的编号，不是登录。每位客户只能看到自己的订单。这里是本地模拟，不会真的扣款或退款。'))
    try:
        svc.validate(user_id)
    except ValueError as exc:
        st.error(tr(str(exc)))
        st.stop()
    who = svc.customers.profile(user_id)
    if line := [say('{0} 岁', who[k]) if k == 'age' else say(who[k]) for k in ('identity', 'gender', 'age', 'region') if k in who]:
        draw(tag('p', ' · '.join(line), cls='who'))
    key = 'session_' + user_id
    session_id = st.session_state.setdefault(key, svc.store.current_session(user_id))

    def open_session(value):
        st.session_state[key] = value
        svc.store.current_session(user_id, value)

    if st.button(tr('新建会话'), key='new_' + user_id, width='stretch'):
        open_session('case_' + uuid4().hex[:8])
        st.switch_page(pages[0])

    renaming = 'renaming_' + user_id

    def edit(value=None):
        st.session_state[renaming] = value

    def rename(value, shown):
        typed = st.session_state.get(f'name_{user_id}_{value}', shown)
        if typed.strip() != shown:
            svc.rename(user_id, value, typed)
        edit()

    # 标题在回复之后才概括好；没好之前侧栏自己隔一秒看一次，不刷新整页。
    @st.fragment(run_every=1 if (user_id, session_id) in svc.naming else None)
    def recent():
        sessions = svc.sessions(user_id)
        if sessions:
            draw(tag('p', say('最近的会话'), cls='side-title'))
        with st.container(gap=None):
            for item in sessions:
                value, here = item['session_id'], item['session_id'] == session_id
                if st.session_state.get(renaming) == value:
                    st.session_state.setdefault(f'name_{user_id}_{value}', item['title'])
                    st.text_input(tr('会话名称'), key=f'name_{user_id}_{value}', max_chars=40, placeholder=tr('清空就恢复自动标题'), label_visibility='collapsed', on_change=rename, args=(value, item['title']))
                    st.button(tr('完成'), key='renamed_' + value, type='tertiary', on_click=rename, args=(value, item['title']))
                    continue
                with st.container(horizontal=True, gap=None, key='row_' + value):
                    if st.button(item['title'], key=f"open_{'current_' if here else ''}{value}", help=tr('{0} 轮对话 · {1}', item['turns'], value), width='stretch'):
                        open_session(value)
                        st.switch_page(pages[0])
                    st.button('', icon=':material/edit:', key='rename_' + value, help=tr('改名'), type='tertiary', on_click=edit, args=(value,))
    recent()

bind(svc, user_id, session_id)
page.run()
