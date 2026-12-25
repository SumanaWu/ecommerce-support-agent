"""规划 Agent：把一句话拆成经过校验的任务。能由程序确定的字段由程序补齐，办理类任务保持严格。"""
import json
import logging
import re
from datetime import datetime, timezone
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.capabilities import CAPABILITIES, available, enabled, planner_guide
from src.errors import ServiceError
from src.llm import as_text, call_model, extract_usage, get_llm, sum_usage

logger = logging.getLogger('support_agent.planning')
MAX_ATTEMPTS = 4


class Condition(BaseModel):
    model_config = ConfigDict(extra='forbid')
    task: str
    field: Literal['order_status', 'payment_status', 'refund_status', 'eligible', 'status']
    operator: Literal['eq', 'ne', 'in', 'not_in'] = 'eq'
    value: str | bool | list[str]

    @model_validator(mode='after')
    def check_status(self):
        if (self.operator in {'in', 'not_in'}) != isinstance(self.value, list):
            raise ValueError('in/not_in需要列表，eq/ne需要单值')
        allowed = {'status': {'succeeded', 'failed', 'rejected', 'skipped', 'cancelled'},
            'order_status': {'placed', 'shipped', 'delivered', 'cancelled'},
            'payment_status': {'pending', 'paid', 'refunded'},
            'refund_status': {'none', 'requested', 'approved', 'completed'}, 'eligible': {True, False}}
        values = self.value if isinstance(self.value, list) else [self.value]
        if any(v not in allowed[self.field] for v in values):
            raise ValueError(f'{self.field}允许的条件值为{allowed[self.field]}')
        return self


class Task(BaseModel):
    model_config = ConfigDict(extra='forbid')
    task_id: str = Field(pattern=r'^t[1-9][0-9]*$')
    operation: str
    targets: list[int] = Field(default_factory=list)
    target_from: str | None = None
    source_text: str
    depends_on: list[str] = Field(default_factory=list)
    conditions: list[Condition] = Field(default_factory=list)
    condition_mode: Literal['all', 'any'] = 'all'
    intent: Literal['query', 'prepare', 'escalate'] = 'query'
    topics: list[str] = Field(default_factory=list)
    query: str = Field(default='', max_length=512)
    knowledge_kind: Literal['policy', 'product', 'all'] = 'all'
    product_ref: str = ''
    category: str = ''
    reason: str = Field(default='客户申请退款', max_length=300)

    @model_validator(mode='after')
    def check_operation(self):
        if self.operation not in CAPABILITIES:
            raise ValueError('不支持的业务操作')
        if self.intent != CAPABILITIES[self.operation].intent:
            raise ValueError('操作与授权意图不一致')
        if self.operation == 'search.web' and len(self.query) > 128:
            raise ValueError('联网问题最多128字符')
        if self.operation in {'search.web', 'knowledge.search'} and not self.query.strip():
            raise ValueError('缺少独立搜索问题')
        if self.operation == 'escalate.ticket' and self.reason not in {'human', 'complaint'}:
            raise ValueError('缺少明确升级原因')
        if any(i < 1 for i in self.targets):
            raise ValueError('无效订单编号')
        self.targets = list(dict.fromkeys(self.targets))
        if not self.source_text.strip():
            raise ValueError('缺少本轮任务依据')
        return self


class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    about: list[str] = Field(default_factory=list)
    action: Literal['DIRECT', 'CLARIFY', 'PLAN']
    answer: str = ''
    tasks: list[Task] = Field(default_factory=list)
    cannot: list[str] = Field(default_factory=list)
    general: bool = False

    @model_validator(mode='after')
    def check_dependencies(self):
        if self.action != 'PLAN':
            if self.tasks:
                raise ValueError('直接回答或澄清不能附带操作')
            return self
        if not self.tasks:
            raise ValueError('任务计划不能为空')
        ids = [t.task_id for t in self.tasks]
        if len(set(ids)) != len(ids):
            raise ValueError('任务编号重复')
        unique, aliases, seen = [], {}, {}
        for task in self.tasks:
            task.depends_on = list(dict.fromkeys(aliases.get(i, i) for i in task.depends_on))
            task.target_from = aliases.get(task.target_from, task.target_from)
            for condition in task.conditions:
                condition.task = aliases.get(condition.task, condition.task)
            key = json.dumps(task.model_dump(exclude={'task_id', 'source_text'}), sort_keys=True)
            if key in seen:
                aliases[task.task_id] = seen[key]
            else:
                seen[key] = task.task_id
                unique.append(task)
        self.tasks = unique
        ids = [t.task_id for t in self.tasks]
        visited = set()
        for task in self.tasks:
            if task.operation == 'answer.explain' and not task.depends_on:
                raise ValueError('综合说明必须依赖实际资料任务，不能用空资料声称无法查询；同轮多个说明应引用各自所需资料，纯能力说明用DIRECT')
            refs = set(task.depends_on) | {c.task for c in task.conditions}
            if task.target_from:
                refs.add(task.target_from)
            if not refs <= visited:
                raise ValueError('依赖必须引用排在前面的任务，不能有循环')
            task.depends_on = sorted(refs, key=ids.index)
            visited.add(task.task_id)
        for task in self.tasks:
            if task.operation == 'knowledge.search' and not any(t.operation == 'answer.explain' and task.task_id in t.depends_on for t in self.tasks):
                raise ValueError('知识检索必须交给依赖它的answer.explain回答')
        return self


PLANNER_PROMPT = '''你是电商客服任务规划器。把客户本轮消息拆成任务，只输出一个JSON对象，不执行业务，不编造状态。

# 输出
{"about":[],"action":"DIRECT|CLARIFY|PLAN","answer":"","tasks":[]}
- about：最先写。客户想了解或选购的商品对应文末“在售品类”里的哪些，写品类原名。客户常用通称、用途、外形、错别字或英文，要按意思对应，例如“听歌戴的”对应无线耳机和降噪耳塞；拿不准就把可能的都写上。只说“1006买的东西”“那单的商品”而看不出是什么时写[]，不要猜；问它的规格或用法时仍要order.details加knowledge.search（knowledge_kind为product），系统会按订单里的商品去查。没问商品、只解释概念或只说偏好时写[]。
- DIRECT：问候、闲聊、通用常识、说明能力边界。answer写完整回答，用日常说法，不出现操作名和字段名，tasks为空。answer讲的是通用知识（概念、原理、生活常识）而不是问候、本系统或本平台时，加上"general":true，系统会注明不是平台资料。
- CLARIFY：只在两种情况用：从这句话和上下文完全看不出客户问的是什么；或必要信息系统查不到（如联网查天气却没有城市）。answer写一个问题，并给出两到四个具体选项供客户选，不要让客户去找型号、商品全名或订单号。tasks为空。
- PLAN：业务、政策、商品或联网问题。answer留空。
任务字段（默认值不用写）：
- task_id按t1,t2递增；operation；source_text逐字摘自本轮原文的对应片段。
- targets：只写本任务的订单号数组，不要把全句编号复制给每一项；支持把“1001到1006”展开。
- depends_on：需要前面哪些任务先成功；target_from：订单来自前面哪个任务的结果。都只能引用排在前面的任务。
- conditions：[{"task":"t1","field":"","operator":"eq|ne|in|not_in","value":""}]，按上游结果逐单筛选；多个条件用condition_mode为all或any。
  取值：order_status=placed/shipped/delivered/cancelled；payment_status=pending/paid/refunded；refund_status=none/requested/approved/completed；eligible=true/false；status=succeeded等。依赖成功只写depends_on，不必加status条件。

# 操作
__GUIDE__

# 规则
0. 先查再问。客户说得笼统是常态：没说哪一款，就按品类查全部；问的是自己的订单却没给订单号，就先order.list，再用target_from和conditions只查有关的那几笔，最后用answer.explain给出结论；问规则或商品的一般情况不用查订单。查到的内容足以分情况回答时，不要反问。
1. 保留全部问题、否定、条件和先后顺序。独立的查询可并行；明确要求先后时用depends_on。
2. 付款、退款、工单必须有客户本轮明确意愿。“不要、先别、只查、如果可以吗”只查询不准备。金额、付款方式和最后确认由界面处理，不要追问。
3. 订单号从本轮原文或上下文里唯一的指代得到。申请退款没给订单号且没有唯一指代时，仍规划refund.prepare且targets留空让客户选单，不要CLARIFY。
4. 查订单详情或泛问某订单情况：order.details加payment.status。只问物流或付款就只查那一项。
5. 平台政策、退货期限、到账、配送、投诉渠道一律knowledge.search，再用answer.explain依赖它作答，不能凭常识回答。多个独立问题拆成多个检索。没说是哪种商品、答案又可能写在商品说明里（如保修、清洁保养）时，不用问是哪款，knowledge_kind写all。
   商品问题（about非空）也必须查资料：问规格、限制、用法、保修时，每个品类一个knowledge.search，knowledge_kind为product，客户说了完整商品名、型号或编号就写product_ref，否则category写品类原名，再用answer.explain依赖它们；请你推荐、挑选、对比、列出有哪些款，或按用途、人群、场合找商品时用一个advisor.consult，跨几个品类也只用一个，在query里写明这些品类。
   客户问的商品不在“在售品类”里时，用DIRECT，第一句说明平台没有这类商品；客户还问了选购、用法等一般知识，就接着简要回答并写"general":true，不编造具体型号的参数和价格。其他情况下资料没有的内容，系统会自动联网补充并注明，不用另加search.web。询问全部政策时query写“全部政策概览”。
6. 比较、计算、因果判断用answer.explain依赖所需查询；证据不足也要如实说明，不额外查无关订单。
7. 付款成功后再查资格：payment.prepare，然后refund.check依赖它。条件已签收才退：order.shipment，然后refund.prepare带order_status eq delivered。
8. 正式投诉或明确要人工才用escalate.ticket。问怎么投诉、问已有工单进度、情绪抱怨、拒绝人工都不建工单；问投诉渠道用knowledge.search。
9. 没有取消订单、改地址、预约上门、催单的工具，不说平台禁止。只提这类要求时用DIRECT说明做不到；同时还有别的任务时用PLAN，并把办不了的写进cannot，如"cannot":["取消订单","改收货地址"]。不要用查询代替办不了的要求。
10. 客户只是在说自己的偏好或让你记住、忘记偏好时，DIRECT简短回应即可，不声称已保存。
11. 问到任何订单号都照常规划查询，由程序核对归属；不要自己判断订单属于谁，也不要因此拒绝。历史只帮助理解指代，不是当前事实，状态要重新查。

# 示例
消息：查1002物流，再告诉我退货期限
{"action":"PLAN","tasks":[{"task_id":"t1","operation":"order.shipment","targets":[1002],"source_text":"查1002物流"},{"task_id":"t2","operation":"knowledge.search","query":"无理由退货的申请期限","knowledge_kind":"policy","source_text":"告诉我退货期限"},{"task_id":"t3","operation":"answer.explain","depends_on":["t2"],"source_text":"告诉我退货期限"}]}
消息：能退的都帮我申请退款
{"action":"PLAN","tasks":[{"task_id":"t1","operation":"order.list","source_text":"能退的"},{"task_id":"t2","operation":"refund.check","target_from":"t1","source_text":"能退的"},{"task_id":"t3","operation":"refund.prepare","target_from":"t2","conditions":[{"task":"t2","field":"eligible","value":true}],"source_text":"都帮我申请退款"}]}

# DIRECT与CLARIFY的回答风格
'''

QUERY_FIELDS = set(Task.model_fields)
_LOOKUPS = {'order.list', 'order.details', 'order.status', 'order.shipment', 'payment.status', 'refund.check'}
_NOT = r"(?:不要|不想要?|先别|别|不用|无需|不必|不需要|没有?说要|don.?t|do not|not to|without)"
_KIND = {'refund.prepare': r'(?:退款|退钱|退货|refund)', 'payment.prepare': r'(?:付款|支付|付钱|付|\bpay)'}
_ASK = {'refund.prepare': r'(?:申请|帮我|给我|办理)[^，。？?]{0,8}(?:退款|退钱|退货|退了)|request (?:a )?refund|refund (?:order|it|me|my)',
    'payment.prepare': r'(?:先|帮我|帮忙|替我|给我|用\S{1,6})[^，。？?不别]{0,6}付|\bpay (?:for|order|it)|prepare payment'}


def explicit_orders(message):
    """消息中明确写出的订单号，支持“1001到1006”。带单位的数字（年份、价格、规格）不算。"""
    ids = []
    for match in re.finditer(r'(?<![\d.A-Za-z-])(\d{4,8})(?:\s*(?:到|至|[-–—~]|to|through)\s*(\d{4,8}))?(?!\d|\.\d|\s*(?:元|块|年|毫升|ml\b|p\b|k\b|mah|nm))', message, re.I):
        start = int(match[1])
        end = int(match[2]) if match[2] else start
        if end < start or end - start > 1000:
            raise ValueError('订单范围需递增，且不超过1001笔')
        ids.extend(range(start, end + 1))
    return list(dict.fromkeys(ids))


def ticket_status_only(message):
    """An existing ticket's progress does not authorize a second ticket."""
    ticket = re.search(r'\bticket\b|工单', message, re.I)
    progress = re.search(r'notified|assigned|resolution|resolved|handled|\bstatus\b|\bprogress\b|接单|通知|状态|进度|处理完|多久|解决', message, re.I)
    new_request = re.search(r'\b(?:create|open|file|submit|raise|escalate|request|connect|transfer)\b|新建|创建|提交|转接|申请|正式投诉', message, re.I)
    return bool(ticket and progress and not new_request)


def catalog():
    """资料库里真实的商品品类，由服务在每轮开始时读取；换了商品资料会自动更新。"""
    from src.runtime_context import active_context
    return active_context.get().get('catalog') or []


def next_id(tasks):
    used = [int(m[1]) for t in tasks if (m := re.fullmatch(r't(\d+)', str(t.get('task_id'))))]
    return f't{max(used, default=0) + 1}'


def fold(tasks, same):
    """把同一件事的几个任务并成第一个，并改正其他任务的依赖。"""
    first, extra = same[0]['task_id'], {t.get('task_id') for t in same[1:]}
    tasks = [t for t in tasks if t.get('task_id') not in extra]
    for task in tasks:
        task['depends_on'] = list(dict.fromkeys(first if i in extra else i for i in task.get('depends_on') or [] if first != task.get('task_id') or i not in extra))
    return tasks


def complete(data, message):
    """补齐只读任务中程序能确定的内容；办理类任务的矛盾留给校验拒绝。"""
    if not isinstance(data, dict):
        raise ValueError('计划必须是对象')
    data = {k: v for k, v in data.items() if k in {'about', 'action', 'answer', 'tasks', 'cannot', 'general'} and v is not None}
    data['general'] = data.get('general') is True and data.get('action') == 'DIRECT'
    names, about = catalog(), data.get('about')
    data['about'] = about = [v for v in dict.fromkeys(map(str, about)) if v in names] if isinstance(about, list) else []
    cannot = data.get('cannot')
    data['cannot'] = [str(v).strip()[:40] for v in cannot if str(v).strip()][:5] if isinstance(cannot, list) else []
    tasks = data.get('tasks') or []
    if not isinstance(tasks, list) or not all(isinstance(t, dict) for t in tasks):
        raise ValueError('tasks必须是对象数组')
    data['tasks'] = tasks
    data.setdefault('action', 'PLAN' if tasks else 'DIRECT')
    if data['cannot'] and not tasks:
        data['action'] = 'DIRECT'
    if data['action'] != 'PLAN' and str(data.get('answer') or '').strip():
        data['cannot'] = []
    for task in tasks:
        capability = CAPABILITIES.get(task.get('operation'))
        if not capability:
            continue
        for key in [k for k, v in task.items() if v is None]:
            del task[key]
        if capability.intent == 'query':
            task['intent'] = 'query'
            for key in set(task) - QUERY_FIELDS:
                del task[key]
            source = str(task.get('source_text') or '')
            if not source or source not in message:
                task['source_text'] = message
            searching = capability.operation == 'knowledge.search'
            if names and (task.get('category') not in names or searching and task.get('knowledge_kind') == 'policy'):
                task.pop('category', None)
            # 只涉及一个品类时，由程序补上，检索和顾问都不必再猜。
            if len(about) == 1 and not (task.get('category') or task.get('product_ref') or task.get('targets')) and (
                    capability.operation == 'advisor.consult' or searching and task.get('knowledge_kind') == 'product'):
                task['category'] = about[0]
            if capability.operation in {'knowledge.search', 'search.web'} and not str(task.get('query') or '').strip():
                task['query'] = task['source_text'][:128]
        else:
            task.setdefault('intent', capability.intent)
    # “正式投诉并要求人工”是同一件事：一条消息最多登记一张工单，原文整句留在工单里。
    tickets = [t for t in tasks if t.get('operation') == 'escalate.ticket']
    if len(tickets) > 1:
        tickets[0].update(source_text=message, reason='complaint' if any(t.get('reason') == 'complaint' for t in tickets) else tickets[0].get('reason'))
        data['tasks'] = tasks = fold(tasks, tickets)
    # 同一句选购问题跨几个品类时只问一次顾问，否则会得到几份重复的建议。
    shopping = [t for t in tasks if t.get('operation') == 'advisor.consult' and not (t.get('targets') or t.get('depends_on') or t.get('target_from'))]
    involved = list(dict.fromkeys([t['category'] for t in shopping if t.get('category')] + about))
    if shopping and len({t['source_text'] for t in shopping}) == 1 and max(len(shopping), len(involved)) > 1:
        shopping[0].update(query=str((shopping[0].get('query') if len(shopping) == 1 else '') or shopping[0]['source_text']) + (f'（涉及品类：{"、".join(involved)}）' if involved else ''), category='')
        data['tasks'] = tasks = fold(tasks, shopping)
    # “1006买的东西能淋雨吗”：商品名要等订单详情查出来，否则检索不知道是哪件商品。
    details = [t['task_id'] for t in tasks if t.get('operation') == 'order.details' and t.get('task_id')]
    for task in tasks:
        if details and task.get('operation') == 'knowledge.search' and task.get('knowledge_kind') != 'policy' and not task.get('depends_on'):
            named = str(task.get('product_ref') or '')
            unnamed = task.get('knowledge_kind') == 'product' and not named and not task.get('category')
            if unnamed or explicit_orders(f"{named or task['source_text']} {task.get('query')}"):
                task['depends_on'] = list(details)
    used = {i for t in tasks if t.get('operation') == 'answer.explain' for i in t.get('depends_on') or []}
    loose = [t for t in tasks if t.get('operation') == 'knowledge.search' and t.get('task_id') not in used]
    if loose:
        tasks.append({'task_id': next_id(tasks), 'operation': 'answer.explain', 'intent': 'query', 'depends_on': [t['task_id'] for t in loose],
            'source_text': loose[0]['source_text'] if len(loose) == 1 else message})
    # 同一句话只写一段综合说明，不分几段各说各的。
    explains = [t for t in tasks if t.get('operation') == 'answer.explain']
    relied = {i for t in tasks for i in [*(t.get('depends_on') or []), t.get('target_from')]}
    if len(explains) > 1 and len({t['source_text'] for t in explains}) == 1 and not relied & {t.get('task_id') for t in explains}:
        explains[-1]['depends_on'] = list(dict.fromkeys(i for t in explains for i in t.get('depends_on') or []))
        data['tasks'] = tasks = fold(tasks, explains[::-1])
    # 没给订单号、由程序从全部订单里找出来的，先用一句话说结论，再列订单。
    listed = {t.get('task_id') for t in tasks if t.get('operation') == 'order.list'}
    found = [t['task_id'] for t in tasks if t.get('target_from') in listed and t.get('task_id')]
    if found and all(t.get('operation') in _LOOKUPS for t in tasks):
        tasks.append({'task_id': next_id(tasks), 'operation': 'answer.explain', 'intent': 'query', 'depends_on': found, 'source_text': message})
    return data


def known_orders(message, history):
    """可以被指代的订单：本轮原文、近期讨论和历史文字中出现过的编号。"""
    from src.runtime_context import active_context
    context = active_context.get()
    known = set(explicit_orders(message)) | set(context.get('recent_orders', [])) | {a['order_id'] for a in context.get('actions', [])}
    return known | {int(n) for m in history or [] for n in re.findall(r'(?<!\d)\d{4,8}(?!\d)', str(m.content))}


def doubts(plan, message):
    """值得让规划模型复核一次的疑点。复核后仍坚持则放行，资金动作还有逐项确认兜底。"""
    issues = []
    for task in plan.tasks:
        pattern = _KIND.get(task.operation)
        if not pattern:
            continue
        negated = re.search(_NOT + r'[^，。,.;；\n]{0,8}' + pattern, message, re.I)
        # “先付款，再查能不能退，只查不申请”里的“只查”不针对付款：原文已明确要求付款时不再质疑。
        asked = re.search(_ASK[task.operation], message, re.I)
        only = None if asked else re.search(r'只(?:是)?(?:查|看|问|想知道|列)|仅查|(?:just|only) (?:check|tell|look)', message, re.I)
        if negated or only:
            issues.append(f'原文有“{(negated or only)[0]}”，请确认客户是否真的要求{task.operation}订单{task.targets or ""}；没有明确办理意愿就改为查询')
    if plan.action == 'DIRECT' and plan.about:
        issues.append(f'你判断客户在问在售的{"、".join(plan.about)}，请查资料后回答，不要凭常识；如果客户只是说偏好或问概念，about写[]')
    elif plan.action == 'CLARIFY':
        issues.append('反问前再确认一次：客户说的商品按意思能否对应“在售品类”（可以是几个），能不能先查本人订单、政策或整个品类再分情况回答。能查就改成PLAN；确实无从判断才保留CLARIFY，并给出两到四个具体选项')
    if plan.action == 'PLAN' and not any(t.operation == 'order.list' or t.target_from for t in plan.tasks):
        covered = {i for t in plan.tasks for i in t.targets}
        products = [t.product_ref.lower() for t in plan.tasks if t.product_ref]
        mentioned, declined = [], []
        for clause in re.split(r'[，。,;；！!？?\n]', message):
            mentioned.extend(explicit_orders(clause))
            # “1008的Webcam支持4K吗”只问商品本身时，订单号不必另查。
            if re.search(_NOT, clause, re.I) or any(p in clause.lower() for p in products):
                declined.extend(explicit_orders(clause))
        missing = [i for i in dict.fromkeys(mentioned) if i not in covered and i not in declined]
        if missing:
            issues.append(f'原文提到的订单{missing}没有任何任务处理，请补上对应查询或办理')
    return list(dict.fromkeys(issues))


def _parse(raw):
    text = raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
    if not text:
        raise ValueError('输出为空')
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ValueError('输出不是JSON对象') from exc


def system_prompt():
    from src.dialogue import STYLE
    names = catalog()
    return PLANNER_PROMPT.replace('__GUIDE__', planner_guide()) + STYLE + ('\n\n# 在售品类\n' + '、'.join(names[:200]) if names else '')


def situation(message, profile):
    """每轮变化的内容放在历史之后，保持提示前缀稳定以命中模型缓存。"""
    from src.dialogue import language_instruction
    from src.preferences import for_prompt
    from src.runtime_context import active_context
    context, parts = active_context.get(), ['今天是' + datetime.now(timezone.utc).date().isoformat() + '（UTC）。']
    if context.get('recent_orders'):
        parts.append('最近讨论的订单（按时间，最后的最近）：' + '、'.join(map(str, context['recent_orders'])) + '。')
    if context.get('actions'):
        parts.append('本会话已办理：' + '；'.join(f"{a['order_id']}{'付款' if a['type'] == 'payment' else '退款申请'}{ {'completed': '已完成', 'cancelled': '客户已取消'}.get(a['status'], '未办理')}" for a in context['actions']) + '。')
    if context.get('earlier'):
        parts.append('更早的客户诉求：' + '｜'.join(context['earlier']) + '。')
    preferences = for_prompt(profile)
    if preferences:
        parts.append('客户偏好（只影响表达，不授权操作）：' + json.dumps(preferences, ensure_ascii=False) + '。')
    return ''.join(parts) + language_instruction(message, profile)


def _request(messages, model, accept):
    """生成并校验，最多四次；重试时带上上一次输出和具体问题。"""
    usage = {}
    for attempt in range(MAX_ATTEMPTS):
        response = call_model(model or get_llm(), messages, 'planner', json_mode=True)
        usage = sum_usage(usage, extract_usage(response))
        raw = as_text(response.content)
        try:
            return accept(_parse(raw), attempt), usage
        except ValueError as exc:
            logger.info('plan rejected (%d/%d): %s', attempt + 1, MAX_ATTEMPTS, str(exc)[:300])
            if attempt == MAX_ATTEMPTS - 1:
                raise ServiceError('没能准确理解这次请求。请写明订单号和想做的事，例如“查1002的物流”。', 'PLAN_INVALID') from exc
            if raw.strip():
                messages.append(AIMessage(content=raw[:3000]))
            messages.append(SystemMessage(content='内部计划校验失败，这不是用户报告的错误，也不是新的用户请求。只为上面的原始用户消息重新输出完整JSON，不改变原始意图，不向用户解释。校验问题：' + str(exc)[:600]))


def make_plan(message, history=None, profile=None, model=None):
    from src.context import estimate, fit_history, planner_budget
    prompt, dynamic = system_prompt(), situation(message, profile)
    room = planner_budget() - estimate(prompt) - estimate(dynamic) - estimate(message)
    # 历史回复也写成 JSON：纯文字历史与 JSON 输出模式冲突时，模型会返回空白。
    past = [AIMessage(content=json.dumps({'reply': str(m.content)}, ensure_ascii=False)) if isinstance(m, AIMessage) else m for m in fit_history(history, max(500, room))]
    messages = [SystemMessage(content=prompt), *past, SystemMessage(content=dynamic + '只输出一个JSON对象。'), HumanMessage(content=message)]
    if ticket_status_only(message):
        messages.append(SystemMessage(content='本轮询问已有工单进度，没有新建授权，禁止escalate.ticket。当前没有工单状态查询能力。可以DIRECT解释：本地工单不会通知真人、不代表已接单、不能保证处理时限；不推断状态变化。如还询问其他独立业务，仅规划受支持的只读任务。仅返回JSON。'))
    allowed = known_orders(message, history)

    def accept(data, attempt):
        plan = Plan.model_validate(complete(data, message))
        for task in plan.tasks:
            if task.source_text not in message:
                raise ValueError('source_text不是本次原文片段')
            if task.operation == 'advisor.consult' and not enabled('advisor'):
                raise ValueError('不支持的业务操作')
            if task.operation == 'escalate.ticket' and ticket_status_only(message):
                raise ValueError('本轮只咨询已有工单进度，没有授权新建工单；重新规划为状态说明，不可重复升级')
            if task.operation in _KIND and not set(task.targets) <= allowed:
                raise ValueError(f'订单{sorted(set(task.targets) - allowed)}没有在原文或近期对话中出现，不能为它办理')
        if plan.action != 'PLAN' and not plan.answer.strip() and not plan.cannot:
            raise ValueError('DIRECT和CLARIFY必须写answer')
        leaked = [name for name in CAPABILITIES if name in plan.answer]
        if leaked and attempt < MAX_ATTEMPTS - 1:
            raise ValueError(f'answer里不能出现内部操作名{leaked}，请改成客户能看懂的说法')
        issues = doubts(plan, message) if attempt == 0 else []
        if issues:
            raise ValueError('；'.join(issues))
        return plan.model_dump()
    return _request(messages, model, accept)
