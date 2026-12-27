"""界面冒烟检查：离线走一遍各页面和付款、退款、选单流程。模型照台词回答，数据放在临时目录。"""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
os.chdir(root)


def main():
    from src import events, weather
    from src.agents import clerk, greeter, memory_agent, runner, title
    from ui import home
    from tests.helpers import button, language, open_app, press, say, shown, slips
    from tests.team import Model, Team, slip
    team = Team()
    runner.get_llm = memory_agent.get_llm = title.get_llm = clerk.get_llm = lambda: Model(team)
    greeter.get_llm, weather.look, events.news = lambda temperature: Model(team), lambda city, clock: {}, lambda city, clock, store: []
    first_page = {}
    home.home = lambda data, *rest: first_page.update(data)
    app = open_app()

    def check(step, passed):
        assert passed, f'没通过：{step}'
        print('通过：' + step)

    check('首页示例', len(first_page['rows']) == 6 and 'class="belt"' in first_page['belt'])
    team.says('lead', '在路上。\n<orders>1002</orders>')
    check('物流运单', 'data-order="1002"' in shown(say(app, '1002 到哪了')))
    team.says('lead', ('勾一下要退的。', slip('refund')))
    say(app, '有几笔想退')
    first = len(app.toggle)
    app.button(key=next(b.key for b in app.button if (b.key or '').endswith('_more'))).click().run()
    check('退款选单', len(app.toggle) > first and not app.chat_input[0].disabled)
    next(t for t in app.toggle if t.label.startswith('1001')).set_value(True).run()
    check('申请退款', slips(press(app, '申请退款'))[-1] == ('refund', 1001, 'done'))
    team.says('lead', ('单子好了。', slip('payment', 1003)))
    say(app, '付 1003')
    check('未选付款方式不能付款', button(app, '确认付款').disabled)
    next(p for p in app.get('button_group') if p.label == '付款方式').set_value('paypal').run()
    check('确认付款', slips(press(app, '确认付款'))[-1] == ('payment', 1003, 'done'))
    check('新建会话', not press(app, '新建会话').chat_message)
    app.sidebar.selectbox[0].set_value('customer_b').run()
    check('切换客户', not app.exception and not app.chat_message)
    language(app, 'English')
    for name in ('chat', 'preferences', 'library', 'guide', 'admin'):
        app.switch_page(f'ui/pages/{name}.py').run()
        check(f'英文页面 {name}', not app.exception)


with TemporaryDirectory() as folder:
    os.environ['SUPPORT_DATA_DIR'] = folder
    os.environ.pop('SUPPORT_AGENT_DB_URL', None)
    main()
