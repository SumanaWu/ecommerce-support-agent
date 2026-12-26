"""处理中的实时路线。只反映后端真实发出的事件，没有模拟进度。"""
import queue
import threading

import streamlit as st

from src.agents.desk import TOOLS
from src.agents.team import EXPERTS
from ui.context import draw, esc, prose, tag
from ui.i18n import english, tr

AGENTS = {'lead': '客服主管', 'clerk': '核对员', 'memory': '记忆', 'title': '会话标题'}


def label(name):
    """工具或同事的名字；新登记的工具和专家自动可用。"""
    item = TOOLS.get(name) or EXPERTS.get(name)
    return (item.label_en if english() else item.label) if item else tr(AGENTS.get(name, name))


class Route:
    """把事件整理成一条会长出来的路线：读订单、主管判断、动手的事、写回复。"""

    def __init__(self):
        self.stops, self.text = [], ''

    def go(self, name, state='run', key=None):
        for stop in self.stops:
            if stop['state'] == 'run' and stop['key'] is None:
                stop['state'] = 'done'
        self.stops.append({'name': name, 'state': state, 'key': key})

    def take(self, event):
        stage = event['stage']
        if stage == 'read':
            self.go(tr('看你的订单'))
        elif stage == 'think':
            self.text = ''
            self.go(tr('判断怎么做') if len(self.stops) < 2 else tr('根据结果再想想'))
        elif stage == 'act':
            stop = next((s for s in self.stops if s['key'] == event['id']), None)
            if stop:
                stop['state'] = 'done' if event['status'] == 'done' else 'fail'
            else:
                self.go(label(event['tool']), key=event['id'])
        elif stage == 'write':
            self.text = event['text']

    def markup(self):
        return tag('div', tag('ol', *(tag('li', esc(s['name']), cls=s['state']) for s in self.stops[-7:])), cls='route', role='status')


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
            draw(route.markup())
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
