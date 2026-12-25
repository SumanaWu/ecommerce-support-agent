"""界面冒烟检查：离线走一遍四个页面和付款、退款、选单流程。不调用模型，使用临时数据目录。"""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
os.chdir(root)


def main():
    from streamlit.testing.v1 import AppTest
    from src import dialogue, orchestrator
    from src.planning import Plan
    from tests.fake_model import DemoChatModel, plan_query
    orchestrator.make_plan = lambda message, history=None, profile=None: (Plan.model_validate(plan_query(message, history)).model_dump(), {})
    orchestrator.extract_memory = lambda message: ([], {})
    dialogue.get_llm = DemoChatModel
    app = AppTest.from_file(str(root / 'app.py'), default_timeout=60).run()

    def ok(step):
        assert not app.exception, app.exception
        print('通过：' + step)

    def shown():
        return '\n'.join(str(m.value) for m in app.markdown)

    def say(text):
        app.chat_input[0].set_value(text).run()

    def press(label):
        next(b for b in app.button if b.label == label).click().run()

    ok('初始页面')
    say('查询订单 1002 的物流')
    assert 'data-order="1002"' in shown()
    ok('物流运单')
    say('帮我申请退款')
    assert len(app.toggle) == 2 and app.chat_input[0].disabled
    press('取消选单')
    ok('退款选单')
    say('帮我申请订单 1001 的退款')
    assert app.chat_input[0].disabled
    press('确认退款')
    assert 'data-status="completed"' in shown() and not app.chat_input[0].disabled
    ok('退款确认')
    say('帮我支付订单 1003')
    app.selectbox[0].select('paypal').run()
    press('确认付款')
    assert shown().count('data-status="completed"') == 2
    ok('付款确认')
    press('新建会话')
    assert not app.chat_message
    ok('新建会话')
    app.sidebar.text_input[0].set_value('customer_b').run()
    assert not app.chat_message
    ok('切换客户')
    for name, title in [('library', '资料库'), ('preferences', '我的偏好'), ('guide', '使用指南')]:
        app.switch_page(f'ui/pages/{name}.py').run()
        ok(title)


with TemporaryDirectory() as folder:
    os.environ['SUPPORT_DATA_DIR'] = folder
    os.environ.pop('SUPPORT_AGENT_DB_URL', None)
    main()
