"""测试共用的小工具。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re

from src import tools

ME, HERE = 'customer_a', 'one'


def order(order_id, user=ME):
    return next(o for o in tools.orders(user) if o['order_id'] == order_id)


def day(offset):
    """相对今天的时间，避免固定日期过期。"""
    return (datetime.now(timezone.utc) + timedelta(days=offset)).isoformat()


def open_app(page='', service=None, monkeypatch=None):
    """启动真实入口；page 为 ui/pages 下的页面名，默认对话页。"""
    from streamlit.testing.v1 import AppTest
    if service is not None:
        monkeypatch.setattr('src.service.SupportService', lambda: service)
        monkeypatch.setattr(service, 'start_background', lambda: service)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=15).run()
    if page:
        app.switch_page(f'ui/pages/{page}.py').run()
    assert not app.exception, app.exception
    return app


def button(app, label):
    return next(b for b in app.button if b.label == label)


def press(app, label):
    """点击文案匹配的按钮并等待刷新，页面不能出现异常。"""
    button(app, label).click().run()
    assert not app.exception, app.exception
    return app


def say(app, text):
    app.chat_input[0].set_value(text).run()
    assert not app.exception, app.exception
    return app


def shown(app):
    return '\n'.join(str(m.value) for m in app.markdown)


def slips(app):
    """界面上的小票，按出现顺序返回 (类型, 订单号, 状态)。"""
    return [(m[2], int(m[1]) if m[1] else None, m[3]) for m in re.finditer(r'class="slip [\w-]+"(?: data-order="(\d+)")? data-kind="(\w+)" data-status="(\w+)"', shown(app))]


def language(app, value):
    next(b for b in app.button if b.key == 'ui_language').click().run()
    assert not app.exception and app.session_state['language'] == value, app.exception
    return app
