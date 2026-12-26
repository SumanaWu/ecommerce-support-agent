"""处理中的实时路线。只反映后端真实发出的事件，没有模拟进度。"""
import queue
import threading

import streamlit as st

from src.agents.desk import TOOLS
from src.agents.team import EXPERTS
from ui import art
from ui.context import draw, esc, prose, tag
from ui.i18n import english, tr

AGENTS = {'lead': '客服主管', 'clerk': '核对员', 'memory': '记忆', 'title': '会话标题'}
PICTURES = {'lead': 'advice', 'clerk': 'slip', 'memory': 'habit', 'title': 'habit', **{name: 'advice' for name in EXPERTS}, **{name: tool.picture for name, tool in TOOLS.items()}}
TONES = {'book': 'blue', 'web': 'blue', 'advice': 'rose', 'slip': 'orange', 'habit': 'yellow'}  # 与首页六类示例同色；看订单和主管自己思考用品牌绿


def label(name):
    """工具或同事的名字；新登记的工具和专家自动可用。"""
    item = TOOLS.get(name) or EXPERTS.get(name)
    return (item.label_en if english() else item.label) if item else tr(AGENTS.get(name, name))


class Route:
    """把事件整理成一条会长出来的思考链：读订单、主管判断、动手的事。答完后留在回复上方。"""

    def __init__(self):
        self.stops, self.text, self.round = [], '', 0

    @classmethod
    def of(cls, turn):
        """从存下的回复还原同一条链，刷新页面后也在。"""
        route = cls()
        route.take({'stage': 'read'})
        for number in range(1, turn['rounds'] + 1):
            route.take({'stage': 'think'})
            for index, step in enumerate(turn['steps']):
                if step.get('round') == number:
                    route.go(label(step['tool']), PICTURES.get(step['tool']), 'done' if step['ok'] else 'fail', index)
        route.settle()
        return route

    def settle(self):
        for stop in self.stops:
            if stop['state'] == 'run' and stop['key'] is None:
                stop['state'] = 'done'

    def go(self, name, picture, state='run', key=None):
        self.settle()
        self.stops.append({'name': name, 'picture': picture, 'state': state, 'key': key, 'round': self.round})

    def take(self, event):
        stage = event['stage']
        if stage == 'read':
            self.go(tr('看你的订单'), 'parcel')
        elif stage == 'think':
            self.text = ''
            self.round += 1
            self.go(tr('判断怎么做') if self.round == 1 else tr('根据结果再想想'), 'lead')
        elif stage == 'act':
            stop = next((s for s in self.stops if s['key'] == event['id']), None)
            if stop:
                stop['state'] = 'done' if event['status'] == 'done' else 'fail'
            else:
                self.go(label(event['tool']), PICTURES.get(event['tool']), key=event['id'])
        elif stage == 'write':
            self.text = event['text']

    def markup(self, live=False):
        """同一次判断里重复做的事并成一站，写上次数。"""
        groups = {}
        for stop in self.stops:
            groups.setdefault((stop['round'], stop['name']), []).append(stop)
        items = []
        for (_, name), stops in groups.items():
            states = {s['state'] for s in stops}
            state = 'run' if 'run' in states else 'done' if 'done' in states else 'fail'
            picture = stops[0]['picture']
            drawing = 'advice' if picture == 'lead' else picture or 'parcel'
            items.append(tag('li', tag('span', art.icon(drawing, 20), cls='tile'), tag('span', esc(name), len(stops) > 1 and tag('b', f'×{len(stops)}')),
                cls=f"{state} tone-{TONES.get(picture, 'green')}", title=tr('这一步没有成功') if state == 'fail' else ''))
        return tag('ol', *items, cls='route live' if live else 'route', role='status' if live else '', aria_label=tr('思考过程'))


def follow(work, place):
    """在后台线程执行 work(listener)，主线程按事件刷新路线和正在写的回复；返回结果或抛出原异常。"""
    events, outcome, route = queue.Queue(), {}, Route()

    def target():
        try:
            outcome['value'] = work(events.put)
        except BaseException as exc:
            outcome['error'] = exc
        finally:
            events.put(None)

    threading.Thread(target=target, daemon=True).start()
    with place.container():
        road, bubble = st.empty(), st.empty()
    writing, drafts = None, 0
    while (event := events.get()) is not None:
        route.take(event)
        if not events.empty():
            continue
        with road:
            draw(route.markup(live=True))
        if route.text:
            if not writing:
                drafts += 1  # 同一个气泡只建一次，之后只换里面的字
                with bubble.container(key=f'say_writing_{drafts}'):
                    writing = st.empty()
            writing.markdown(prose(route.text.replace('<', '&lt;')))
        elif writing:
            bubble.empty()
            writing = None
    if 'error' in outcome:
        raise outcome['error']
    return outcome['value']
