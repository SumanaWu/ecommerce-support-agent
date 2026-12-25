"""处理中的实时步骤。只反映后端真实发出的事件，没有模拟进度。"""
import queue
import threading

import streamlit as st

from src.capabilities import CAPABILITIES
from ui.context import draw, esc, tag
from ui.i18n import english, tr


def label(operation):
    item = CAPABILITIES.get(operation)
    return (item.label_en if english() else item.label) if item else operation


class Route:
    """把事件整理成一条路线：理解需求、各项任务、整理回复。"""

    def __init__(self):
        self.plan, self.tasks = 'run', []

    def take(self, event):
        if event['stage'] == 'plan' and event['status'] == 'done':
            self.plan = 'done'
            known = {t['task_id']: t for t in self.tasks}
            self.tasks = [known.get(t['task_id']) or {**t, 'state': ''} for t in event['tasks']]
        elif event['stage'] == 'task':
            for task in self.tasks:
                if task['task_id'] == event['task_id']:
                    task['state'] = {'running': 'run', 'failed': 'fail', 'rejected': 'fail', 'skipped': 'fail'}.get(event['status'], 'done')

    def markup(self):
        busy = [t for t in self.tasks if t['state'] == 'run']
        title = tr('正在理解你的问题') if self.plan == 'run' else tr('正在处理：{0}', '、'.join(dict.fromkeys(label(t['operation']) for t in busy))) if busy else tr('正在整理结果')
        shown = self.tasks[:6]
        stations = [(self.plan, tr('理解需求'), '')] + [(t['state'], label(t['operation']), ' '.join(map(str, t.get('targets', [])[:3]))) for t in shown]
        if len(self.tasks) > 6:
            stations.append(('', tr('另外 {0} 项', len(self.tasks) - 6), ''))
        finished = self.tasks and all(t['state'] in {'done', 'fail'} for t in self.tasks)
        stations.append(('run' if finished else '', tr('整理回复'), ''))
        items = (tag('li', esc(name), note and '<br>' + esc(note), cls=state) for state, name, note in stations)
        return tag('div', tag('p', esc(title)), tag('ol', *items), cls='route', role='status')


def follow(work):
    """在后台线程执行 work(listener)，主线程按事件刷新路线；返回结果或抛出原异常。"""
    events, outcome, route, place = queue.Queue(), {}, Route(), st.empty()

    def target():
        try:
            outcome['value'] = work(events.put)
        except BaseException as exc:
            outcome['error'] = exc
        finally:
            events.put(None)
    with place.container():
        draw(route.markup())
    threading.Thread(target=target, daemon=True).start()
    while (event := events.get()) is not None:
        route.take(event)
        if not events.empty():
            continue
        with place.container():
            draw(route.markup())
    place.empty()
    if 'error' in outcome:
        raise outcome['error']
    return outcome['value']
