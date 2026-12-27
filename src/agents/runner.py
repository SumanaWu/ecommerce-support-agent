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


def specs(names):
    return [convert_to_openai_tool(TOOLS[n].spec) for n in names]


def think(name, messages, tools=(), on_text=None, on_call=None):
    """让某位 Agent 想一步。没有工具时它只能直接回答。"""
    return recover(call_model(get_llm(), messages, name, tools=list(tools) or None, on_text=on_text, on_call=on_call),
        {t['function']['name'] if isinstance(t, dict) else t.__name__ for t in tools})


def recover(answer, offered):
    """写进正文的工具调用（<工具名>参数</工具名>）还原成真的调用；不然客户只看到一段代码，事情却没有办。
    参数读不出来也照样还原，由工具自己的校验把问题告诉模型。
    接口认不出参数的调用同样按工具调用处理：丢掉它，回复会是空的，下一步还会因为缺回执被拒绝。"""
    text = as_text(answer.content)
    broken = getattr(answer, 'invalid_tool_calls', [])
    calls = [{'name': c['name'], 'args': arguments(c['args'] or ''), 'id': c['id'] or f'call_{uuid4().hex}', 'type': 'tool_call'} for c in broken if c['name'] in offered]
    names = '|'.join([*TOOLS, *(n for n in offered if n not in TOOLS)])

    def lift(found):
        if found[1] in offered:
            calls.append({'name': found[1], 'args': arguments(found[2]), 'id': f'call_{uuid4().hex}', 'type': 'tool_call'})
        return ''
    text = re.sub(rf'<\s*({names})\s*>(.*?)(?:<\s*/\s*\1\s*>|(?=<\s*(?:{names})\s*>)|$)', lift, text, flags=re.S)
    if text == as_text(answer.content) and not broken:
        return answer
    return answer.model_copy(update={'content': text.strip(), 'tool_calls': [*answer.tool_calls, *calls], 'invalid_tool_calls': []})


def arguments(text):
    """两种常见写法：一个 JSON 对象，或一串 <parameter name="…">值</parameter>。"""
    try:
        return json.loads(text[text.index('{'):text.rindex('}') + 1])
    except ValueError:
        pass
    found = {}
    for key, value in re.findall(r'<\s*parameter\s+name="(\w+)"[^>]*>(.*?)<\s*/\s*parameter\s*>', text, re.S):
        try:
            found[key] = json.loads(value)
        except ValueError:
            found[key] = value.strip()
    return found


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
