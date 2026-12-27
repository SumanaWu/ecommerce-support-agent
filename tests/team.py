"""照台词说话的假团队：只替换模型，流程、工具、数据库和存储都是真的。"""
from collections import defaultdict, deque
from itertools import count
import json
import re

from langchain_core.messages import AIMessage, AIMessageChunk

from src.agents import clerk, greeter, lead, memory_agent, title
from src.agents.team import EXPERTS

NUMBER = count(1)


def call(name, /, **args):
    """一次工具调用。"""
    return {'name': name, 'args': args, 'id': f'call_{next(NUMBER)}', 'type': 'tool_call'}


def slip(kind, *order_ids, **args):
    """没写 decision 时，由假模型照抄客户刚说的话。"""
    return call('draft_slip', kind=kind, order_ids=list(order_ids), **args)


class Team:
    """给每个角色排好台词：文字、工具调用、两者的组合、异常，或收到消息后再决定的函数。台词用完就说默认的话。"""

    def __init__(self):
        self.lines, self.seen = defaultdict(deque), defaultdict(list)
        self.default = {'lead': '好的。', 'memory': '{"items":[]}', 'clerk': '{"wants":true}', 'greeter': '{}', 'title': lambda messages: json.loads(messages[-1].content)['conversation'][0]['user']}

    def says(self, who, *lines):
        self.lines[who].extend(lines)
        return self

    def notes(self, *items, about=()):
        return self.says('memory', json.dumps({'items': list(items), 'about': list(about)}, ensure_ascii=False))

    def prompts(self, who):
        """某个角色每次收到的全部文字。"""
        return ['\n'.join(str(m.content) for m in messages) for messages in self.seen[who]]


class Model:
    def __init__(self, team, tools=()):
        self.team, self.tools = team, tools

    def bind_tools(self, tools):
        return Model(self.team, tools)

    def bind(self, **options):
        return self

    def who(self, messages):
        head = str(messages[0].content)
        roles = {'lead': lead.ROLE, 'memory': memory_agent.PROMPT, 'title': title.PROMPT, 'clerk': clerk.PROMPT, 'greeter': greeter.PROMPT, **{a.name: a.role for a in EXPERTS.values()}}
        return next(name for name, role in roles.items() if head.startswith(role))

    def invoke(self, messages):
        who = self.who(messages)
        self.team.seen[who].append(list(messages))
        line = self.team.lines[who].popleft() if self.team.lines[who] else self.team.default.get(who, '没有补充。')
        if callable(line):
            line = line(messages)
        if isinstance(line, Exception):
            raise line
        if isinstance(line, AIMessage):
            return line
        parts = line if isinstance(line, (tuple, list)) else (line,)
        for part in parts:
            if isinstance(part, dict) and part['name'] == 'draft_slip':
                part['args'].setdefault('decision', re.search(r'(?:客户说：|不是客户说的话）)(.*?)\n\n（用', [m for m in messages if m.type == 'human'][-1].content, re.S)[1])
        return AIMessage(content=''.join(p for p in parts if isinstance(p, str)), tool_calls=[p for p in parts if isinstance(p, dict)],
            usage_metadata={'input_tokens': 100, 'output_tokens': 10, 'total_tokens': 110, 'input_token_details': {'cache_read': 60}})

    def stream(self, messages):
        whole = self.invoke(messages)
        for index in range(0, len(whole.content), 4):
            yield AIMessageChunk(content=whole.content[index:index + 4])
        calls = [(c['name'], json.dumps(c['args']), c['id']) for c in whole.tool_calls] + [(c['name'], c['args'], c['id']) for c in whole.invalid_tool_calls]
        yield AIMessageChunk(content='', tool_call_chunks=[{'name': name, 'args': args, 'id': i_d, 'index': i, 'type': 'tool_call_chunk'} for i, (name, args, i_d) in enumerate(calls)], usage_metadata=whole.usage_metadata)
