"""对话历史的长度控制：最近几轮保留原文，更早的只留客户说过的话。"""
import os
import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

RECENT, OLD_CHARS, REPLY_CHARS = 10, 60, 700
HISTORY_TOKENS = 10000
UNKNOWN = re.compile(r'\s*[\[【][A-Z]{2,}-[^\]】\n]*[\]】]')


def limit(name, default):
    return max(500, int(os.environ.get(name) or default))


def history_limit():
    """带给模型的对话原文最多多少 token。"""
    return limit('SUPPORT_HISTORY_TOKENS', HISTORY_TOKENS)


def estimate(text):
    """DeepSeek 官方换算：1 个中文字符约 0.6 token，1 个英文字符约 0.3 token。"""
    wide = sum(ord(c) > 0x2e7f for c in text)
    return round(wide * .6 + (len(text) - wide) * .3)


def estimate_messages(messages):
    return estimate(messages) if isinstance(messages, str) else sum(estimate(str(m.content)) + 4 for m in messages)


def references(text, ids):
    """找出正文里引用的资料编号，按出现顺序返回；写法统一成一个方括号一个编号，不存在的编号去掉。"""
    used = []
    if ids:
        one = '(?:' + '|'.join(sorted(map(re.escape, ids), key=len, reverse=True)) + ')'

        def tidy(match):
            found = re.findall(one, match[0])
            used.extend(found)
            return ''.join(f'[{i}]' for i in dict.fromkeys(found))
        text = re.sub(rf'\s*[\[【]\s*{one}(?:\s*[,，、;；]?\s*{one})*\s*[\]】]', tidy, text)
    text = UNKNOWN.sub(lambda m: m[0].strip() if m[0].strip()[1:-1] in used else '', text)
    return text, list(dict.fromkeys(used))


def plain(text, ids):
    """去掉引用编号，只留说的话。"""
    text, used = references(text, ids)
    for i in used:
        text = text.replace(f'[{i}]', '')
    return text


def history_messages(turns):
    """turns 是 [{user, reply, after, acts}]，reply 已去掉引用编号；after 写明当时出的单子后来怎样了。返回模型历史和更早的诉求。

    出过或撤过单子的那一轮还原成“调用工具、得到结果”。只留一句“单子备好了”，模型会照着学成光说不做。
    """
    budget, messages, kept = history_limit(), [], 0
    for turn in reversed(turns[-RECENT:]):
        reply = turn['reply']
        reply = reply if len(reply) <= REPLY_CHARS else reply[:REPLY_CHARS] + '……'
        after, acts = turn.get('after'), turn.get('acts')
        if acts:
            calls = [{'name': a['name'], 'args': {**a['args'], 'message': '' if i else reply}, 'id': f'past_{len(turns)}_{kept}_{i}', 'type': 'tool_call'} for i, a in enumerate(acts)]
            pair = [HumanMessage(content=turn['user']), AIMessage(content='', tool_calls=calls),
                *(ToolMessage(content=a['result'] + (f'\n{after}' if after and not i else ''), tool_call_id=c['id'], name=a['name']) for i, (a, c) in enumerate(zip(acts, calls)))]
        else:
            pair = [HumanMessage(content=turn['user']), AIMessage(content=(reply + (f'\n（{after}）' if after else '')) or '（没有说话）')]
        budget -= estimate_messages(pair) + (estimate(reply) if acts else 0)
        if budget < 0 and kept:
            break
        messages, kept = pair + messages, kept + 1
    return messages, [t['user'][:OLD_CHARS] for t in turns[:len(turns) - kept]][-12:]
