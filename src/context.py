"""完整输入预算：估算并裁剪历史、资料等可压缩部分；当前问题、规则与本轮事实不裁剪。"""
import os
import re

from langchain_core.messages import AIMessage

# DeepSeek 官方换算：1 个中文字符约 0.6 token，1 个英文字符约 0.3 token。
CITATION = re.compile(r'\s*\[(?:来源ID[:：]\s*)?[0-9a-f]{8}-[0-9a-f-]{27}\]')
SOURCE_LINE = re.compile(r'(?m)^\s*(?:Source / )?来源：.*$\n?')
NEVER, OLD_REPLY = 2, 160


def limit(name, default):
    return max(1000, int(os.environ.get(name) or default))


def planner_budget():
    return limit('SUPPORT_PLANNER_TOKENS', 8000)


def answer_budget():
    return limit('SUPPORT_ANSWER_TOKENS', 16000)


def estimate(text):
    wide = sum(ord(c) > 0x2e7f for c in text)
    return round(wide * .6 + (len(text) - wide) * .3)


def estimate_messages(messages):
    if isinstance(messages, str):
        return estimate(messages)
    return sum(estimate(str(m.content)) + 4 for m in messages)


def strip_citations(text):
    """历史中的来源行和引用编号不帮助理解指代，只占输入。"""
    return re.sub(r'\n{3,}', '\n\n', SOURCE_LINE.sub('', CITATION.sub('', text))).strip()


def _shorten(text, size):
    return text if len(text) <= size else text[:size].rstrip() + '……（较早回复已截短）'


def fit_history(history, available):
    """先去引用，再截短较早的助手回复，最后从最早一轮开始成对移除。"""
    history = [AIMessage(content=strip_citations(str(m.content))) if isinstance(m, AIMessage) else m for m in history or []]
    recent = len(history) - NEVER
    for index in range(len(history)):
        if estimate_messages(history) <= available:
            return history
        if index < recent and isinstance(history[index], AIMessage):
            history[index] = AIMessage(content=_shorten(str(history[index].content), OLD_REPLY))
    while len(history) > NEVER and estimate_messages(history) > available:
        history = history[2:]
    if history and estimate_messages(history) > available:
        size = max(200, available)
        history = [AIMessage(content=_shorten(str(m.content), size)) if isinstance(m, AIMessage) else m for m in history]
    return history


def fit_sources(sources, available):
    """按排名保留资料，至少保留排名第一的一份。"""
    kept, used = [], 0
    for source in sources:
        size = estimate(str(source.get('content', ''))) + 30
        if kept and used + size > available:
            break
        kept.append(source)
        used += size
    return kept
