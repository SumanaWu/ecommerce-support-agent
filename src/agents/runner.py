"""所有 Agent 共用的运行方式：想一步、并行用工具、再想，直到能回答。"""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import json
import re
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from src import telemetry
from src.agents.desk import TOOLS, use
from src.agents.team import FACTS, available, handbook
from src.errors import ServiceError
from src.llm import as_text, call_model, get_llm

WRAP_UP = '不要再用工具了，根据已经知道的内容直接给出最终答复；没查到的部分照实说。'


# 模型偶尔把工具调用写成正文里的 <工具名>{参数}</工具名>
WRITTEN = re.compile(r'<\s*(\w+)\s*>\s*(\{.*?\})\s*(?:<\s*/\s*\1\s*>|$)', re.S)


def specs(names):
    return [convert_to_openai_tool(TOOLS[n].spec) for n in names]


def think(name, messages, tools=(), on_text=None):
    """让某位 Agent 想一步。没有工具时它只能直接回答。"""
    return recover(call_model(get_llm(), messages, name, tools=list(tools) or None, on_text=on_text), {t['function']['name'] if isinstance(t, dict) else t.__name__ for t in tools})


def recover(answer, offered):
    """写进正文的工具调用还原成真的调用；不然客户只看到一段代码，事情却没有办。"""
    text, calls = as_text(answer.content), []

    def lift(found):
        try:
            args = json.loads(found[2])
        except ValueError:
            return found[0]
        if found[1] not in offered:
            return found[0]
        calls.append({'name': found[1], 'args': args, 'id': f'call_{uuid4().hex}', 'type': 'tool_call'})
        return ''
    text = WRITTEN.sub(lift, text).strip()
    return answer.model_copy(update={'content': text, 'tool_calls': [*answer.tool_calls, *calls]}) if calls else answer


def together(jobs):
    """同时执行几件事，保持顺序，并带上观测上下文。"""
    if len(jobs) == 1:
        return [jobs[0]()]
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [f.result() for f in [pool.submit(copy_context().run, job) for job in jobs]]


def consult(agent, task, desk, briefing):
    """请一位专家独立处理一个任务，返回 {text, ok, steps}。briefing 是主控手边已有的事实。"""
    allowed, steps = available(agent.tools, desk.library), []
    messages = [SystemMessage(content=f'{agent.role}\n你的结论交给客服主管，由他答复客户。先写结论，再写依据，不寒暄，一般不超过300字。互不依赖的查询一次同时做。\n{FACTS}{handbook(desk.library)}'),
        HumanMessage(content=f'{briefing}\n\n交给你的任务：{task}')]
    try:
        for step in range(agent.steps):
            last = step == agent.steps - 1
            if last:
                messages.append(SystemMessage(content=WRAP_UP))
            answer = think(agent.name, messages, () if last else specs(allowed))
            messages.append(answer)
            calls = [] if last else answer.tool_calls[:6]
            if not calls:
                return {'text': as_text(answer.content), 'ok': bool(as_text(answer.content).strip()), 'steps': steps}
            results = together([lambda c=c: use(desk, c, allowed, agent.name) for c in calls])
            for call, result in zip(calls, results):
                steps.append({'agent': agent.name, 'tool': call['name'], 'input': call['args'], 'ok': result['ok'], 'output': result['text']})
                messages.append(ToolMessage(content=result['text'], tool_call_id=call['id'], name=call['name']))
            messages += [ToolMessage(content='一次最多六项', tool_call_id=c['id'], name=c['name']) for c in answer.tool_calls[6:]]
    except ServiceError as exc:
        return {'text': f'这位同事没能完成：{exc}', 'ok': False, 'steps': steps}


def notify(**event):
    run = telemetry.active_run.get()
    if run:
        run.notify(event)
