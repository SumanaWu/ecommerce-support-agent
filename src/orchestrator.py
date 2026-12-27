"""一次请求的流程图：读事实 → 主控思考 ⇄ 并行动手 → 核对 → 收尾。

主控每一步自己决定做什么；图只负责并行、核对数字、步数上限和断点续跑。
核对员按需到场：主控一开口要出单子就请他听，没他点头单子出不来。
"""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import operator
from typing import Annotated, TypedDict

from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import ValidationError

from src import slips, telemetry, tools
from src.agents import clerk, lead
from src.agents.desk import TOOLS, Desk, draft_slip, use
from src.agents.runner import WRAP_UP, consult, notify, specs, think
from src.agents.team import EXPERTS, enabled
from src.context import plain, references
from src.customers import get_customers, habits, portrait
from src.errors import ServiceError
from src.llm import as_text
from src.verify import unsupported


def merge(left, right):
    return {**left, **right}


class State(TypedDict, total=False):
    user_id: str
    session_id: str
    request_id: str
    root: str
    message: str
    event: str
    history: list
    earlier: list
    talked: list
    opening: dict
    said: str
    talk: list
    wants: bool
    preferences: str
    likes: str
    language: str
    briefing: str
    messages: Annotated[list, operator.add]
    sources: Annotated[dict, merge]
    steps: Annotated[list, operator.add]
    rounds: int
    calls: list
    call: dict
    draft: str
    suspects: list
    checked: bool
    response: dict


def desk_of(state):
    return Desk(state['user_id'], state['session_id'], state['request_id'], state['root'], state.get('said', ''), state.get('wants') is not False)


def known(state):
    """这一轮能引用的资料：始终在手边的，加上查到的。"""
    return {s['id']: s for s in desk_of(state).library.handbook()} | state['sources']


def gather(state):
    """读出订单现状，并用客户原话预先查一遍资料，多数问题因此一次就能答完。"""
    notify(stage='read')
    desk, note, found = desk_of(state), '', ''
    orders = tools.orders(state['user_id'])
    products = {o['item']: desk.library.product(o['sku'], o['item']) for o in orders}
    owned = desk.show(filter(None, (desk.library.sheet(i) for i in dict.fromkeys(p.get('doc') for p in products.values()))))
    try:
        if state['message']:
            found = desk.show(desk.find([state['message']], 'product' if desk.library.rulebook() else 'all', rules=20, shelves=3))
    except (ValueError, ServiceError) as exc:
        note = str(exc)
    opening = state.get('opening') or {}
    offered = desk.show(filter(None, (desk.library.sheet(p['id']) for p in opening.get('picks', []))))
    waiting = [s for s in slips.listed(state['user_id'], state['session_id']) if s['status'] == 'open']
    person = portrait(get_customers(state['root']).profile(state['user_id']), habits(orders, products)) if enabled('profile') else ''
    steady, now = lead.facts(orders, products, waiting, state.get('talked') or [], state.get('earlier') or [], owned, found, note, person, lead.opened(opening, offered), state.get('likes', ''))
    briefing = steady + '\n\n' + now
    said = '\n'.join([*(str(m.content) for m in state.get('history') or [] if m.type == 'human'), *(state.get('earlier') or []), state.get('event', ''), state['message']])
    talk = [{'客户' if m.type == 'human' else '客服': str(m.content) or ' '.join(str(c['args'].get('message', '')) for c in m.tool_calls)} for m in state.get('history') or [] if m.type in ('human', 'ai')]
    talk.append({'系统通知': state['event']} if state.get('event') else {'客户': state['message']})
    messages = [lead.system(desk.library), lead.known(steady), *(state.get('history') or []), lead.ask(state['message'], now, state.get('preferences', ''), state['language'], state.get('event', ''))]
    # 点按钮之后接着办的事客户早已说定，不用再请核对员。
    return {'briefing': briefing, 'messages': messages, 'sources': desk.sources, 'steps': [], 'rounds': 0, 'said': said, 'talk': talk} | ({'wants': True} if state.get('event') else {})


def listening(talk):
    """请核对员在另一条线上听，主控不用等他。"""
    pool = ThreadPoolExecutor(1)
    job = pool.submit(copy_context().run, clerk.wants, talk)
    pool.shutdown(wait=False)
    return job


def think_step(state):
    last, extra = state['rounds'] >= lead.ROUNDS, []
    if state.get('suspects'):
        extra = [SystemMessage(content=f"这份草稿还没有发给客户。其中这些金额、期限或日期在订单、查到的资料和你标了编号的规则里都找不到：{'、'.join(state['suspects'])}。出自规则的补上编号，没有依据的去掉或改对，重新写出完整的回复，不要提到这次核对。")]
    elif last:
        extra = [SystemMessage(content=WRAP_UP)]
    notify(stage='think')
    names, sources = lead.own_tools(desk_of(state).library), known(state)
    spec = specs([n for n in names if n in TOOLS]) + ([lead.ASK] if lead.ASK.__name__ in names else [])
    shown = {'text': ''}

    def stream(text):
        text = lead.visible(text, sources)
        if text != shown['text']:
            shown['text'] = text
            notify(stage='write', text=text)
    run, heard, unasked = telemetry.active_run.get(), [], state.get('wants') is None

    def overhear(tool):
        # 工具名一出来就开始核对，主控写参数的这段时间正好用上。
        if tool == draft_slip.__name__ and not heard:
            heard.append(listening(state['talk']))
    answer = think(lead.NAME, state['messages'] + extra, () if last else spec, stream if run and run.listener else None, overhear if unasked and not last else None)
    calls = [] if last else list(answer.tool_calls)[:8]
    # 每个工具调用都要有回执，没执行的也一样，否则下一步会被接口拒绝。
    skipped = [ToolMessage(content='这一步没有执行，一次最多八项', tool_call_id=c['id'], name=c['name']) for c in answer.tool_calls[len(calls):]]
    draft = lead.spoken(as_text(answer.content), calls)
    if not (calls or draft.strip() or any(s['ok'] and s['tool'] in TOOLS and TOOLS[s['tool']].settles for s in state['steps'])):
        raise ServiceError('这次没有生成出回复，请重试。', 'EMPTY_REPLY')
    wants = {}
    if unasked and any(c['name'] == draft_slip.__name__ for c in calls):
        wants = {'wants': heard[0].result() if heard else clerk.wants(state['talk'])}
    return {'messages': [*extra, answer, *skipped], 'rounds': state['rounds'] + 1, 'calls': calls, 'draft': draft, 'suspects': []} | wants


def after_thinking(state):
    if state['calls']:
        shared = {k: state[k] for k in ('user_id', 'session_id', 'request_id', 'root', 'briefing', 'said', 'rounds')} | {'wants': state.get('wants')}
        return [Send('act', {**shared, 'call': call}) for call in state['calls']]
    return 'check'


def act(state):
    """执行主控要的一件事：用工具，或请一位专家。"""
    call, desk = state['call'], desk_of(state)
    if call['name'] == lead.ASK.__name__:
        try:
            wanted = lead.ASK.model_validate(call['args'])
        except ValidationError:
            result = {'text': '没有这位同事，或任务没有写清楚。', 'ok': False}
        else:
            agent = EXPERTS[wanted.name]
            notify(stage='act', id=call['id'], tool=agent.name, status='running')
            result = consult(agent, wanted.task, desk, state['briefing'])
        name = call['args'].get('name', call['name'])
    else:
        name = call['name']
        notify(stage='act', id=call['id'], tool=name, status='running')
        result = use(desk, call, lead.own_tools(desk.library), lead.NAME)
    notify(stage='act', id=call['id'], tool=name, status='done' if result['ok'] else 'failed')
    step = {'agent': lead.NAME, 'round': state['rounds'], 'tool': name, 'input': call['args'], 'ok': result['ok'], 'output': result['text']}
    return {'messages': [ToolMessage(content=result['text'], tool_call_id=call['id'], name=call['name'])], 'sources': desk.sources, 'steps': [step, *result.get('steps', [])]}


def after_acting(state):
    """只是出了单子或撤了单子，而且话已经写好，就不用再想一遍。"""
    done = state['steps'][-len(state['calls']):] if state['calls'] else []
    settled = all(c['name'] in TOOLS and TOOLS[c['name']].settles for c in state['calls']) and all(s['ok'] for s in done)
    if settled and lead.split(state['draft'])[0]:
        return 'check'
    return 'think'


def check(state):
    """草稿里的金额、期限和日期都要在给到主控的事实里找得到；找不到的请它改一次。"""
    if state.get('checked'):
        return {'suspects': []}
    draft, sources = lead.split(state['draft'])[0], known(state)
    facts = [*(sources[i]['content'] for i in references(draft, sources)[1]), state['briefing'], state['message'], state.get('event', ''), *(str(m.content) for m in state.get('history') or []), *(s['output'] for s in state['steps'])]
    return {'suspects': unsupported(plain(draft, sources), '\n'.join(facts)), 'checked': True}


def finish(state):
    """正文、订单卡片、引用和建议分开交给界面。编号和订单号都要真实存在。"""
    text, wanted, suggestions = lead.split(state['draft'])
    sources = known(state)
    text, used = references(text, sources)
    rows = {o['order_id']: o for o in tools.orders(state['user_id'])}
    wanted = list(rows) if lead.EVERY in wanted else wanted
    # 联网查过、回答里却一处没标的，单独列出来，让客户知道查过什么。
    looked = [s for i, s in state['sources'].items() if s['kind'] == 'web'] if not any(sources[i]['kind'] == 'web' for i in used) else []
    return {'response': {'status': 'completed', 'reply': text, 'order_cards': [rows[i] for i in wanted if i in rows], 'looked': looked[:5], 'suggestions': suggestions,
        'sources': [sources[i] for i in used], 'steps': state['steps'], 'rounds': state['rounds']}}


def build_workflow(checkpointer):
    graph = StateGraph(State)
    for name, node in (('gather', gather), ('think', think_step), ('act', act), ('check', check), ('finish', finish)):
        graph.add_node(name, node)
    graph.add_node('settle', lambda state: {})
    graph.add_edge(START, 'gather')
    graph.add_edge('gather', 'think')
    graph.add_conditional_edges('think', after_thinking, ['act', 'check'])
    graph.add_edge('act', 'settle')
    graph.add_conditional_edges('settle', after_acting, ['think', 'check'])
    graph.add_conditional_edges('check', lambda state: 'think' if state['suspects'] else 'finish', ['think', 'finish'])
    graph.add_edge('finish', END)
    return graph.compile(checkpointer=checkpointer)
