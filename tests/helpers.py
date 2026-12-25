"""测试共用：通过正式的“准备 + 确认”流程改变业务状态。"""
import copy
from uuid import uuid4

from src import actions, tools
from src.planning import Plan
from src.runtime_context import active_customer


def act(kind, order_id, user='customer_a', **parameters):
    """准备并确认一次资金动作，返回动作结果。"""
    proposal = {'type': kind, 'order_id': order_id, **({'method': 'card'} if kind == 'payment' else {'reason': 'test'}), **parameters}
    prepared = actions.prepare_action(user, 'direct', uuid4().hex, 0, proposal)
    return actions.decide_action(user, 'direct', prepared['action_id'], 'confirm')


def as_customer(call, user='customer_a'):
    token = active_customer.set(user)
    try:
        return call()
    finally:
        active_customer.reset(token)


def task(operation, targets=(), **extra):
    return {'operation': operation, 'targets': list(targets), 'source_text': '模拟指令',
        'intent': 'prepare' if operation.endswith('.prepare') else 'escalate' if operation == 'escalate.ticket' else 'query', **extra}


def install_plan(monkeypatch, *tasks, action='PLAN', answer=''):
    """让规划固定返回给定任务，后续执行仍走真实图和工具。"""
    from src import orchestrator
    plan = Plan.model_validate({'action': action, 'answer': answer, 'tasks': [{'task_id': f't{i + 1}', **t} for i, t in enumerate(tasks)]}).model_dump()
    monkeypatch.setattr(orchestrator, 'make_plan', lambda *a: (copy.deepcopy(plan), {}))


def order_amount(order_id):
    return tools.get_order_details(order_id)['amount']


def day(offset):
    """相对今天的 UTC 时间，避免固定日期随时间推移触发过期规则。"""
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) + timedelta(days=offset)).isoformat()


def open_app(page='', service=None, monkeypatch=None):
    """启动真实入口；page 为 ui/pages 下的页面名，默认对话页。"""
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    if service is not None:
        monkeypatch.setattr('src.service.SupportService', lambda: service)
        monkeypatch.setattr(service, 'start_background', lambda: service)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=15).run()
    if page:
        app.switch_page(f'ui/pages/{page}.py').run()
    assert not app.exception, app.exception
    return app


def press(app, label):
    """点击文案匹配的按钮并等待刷新，页面不能出现异常。"""
    next(b for b in app.button if b.label == label).click().run()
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
    import re
    return [(m[2], int(m[1]) if m[1] else None, m[3]) for m in re.finditer(r'data-order="(\d*)" data-kind="(\w+)" data-status="(\w*)"', shown(app))]


def language(app, value):
    next(c for c in app.get('button_group') if c.key == 'ui_language').set_value(value).run()
    assert not app.exception, app.exception
    return app
