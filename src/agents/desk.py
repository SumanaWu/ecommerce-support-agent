"""工具台：Agent 能动手做的事都登记在这里。新增工具只要写一个参数类、一个执行函数，再登记一行。

执行函数收到 (工具台, 参数)，返回写给模型看的文字；查到的资料放进 desk.sources，供引用和展示。
"""
from dataclasses import dataclass, field
from datetime import date
import logging
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from src import slips, telemetry, tools, web
from src.customers import get_customers
from src.errors import ServiceError
from src.knowledge import get_knowledge
from src.payment_methods import PAYMENT_METHODS

logger = logging.getLogger('support_agent.desk')
LIBRARY_DOWN = '平台资料库暂时连不上，这部分没有查到。'
WAYS = {'cancel': '这笔还没发货，点了就取消订单并直接退款，不用等审核。', 'direct': '点了就直接退款，不用等审核。', 'review': '点了只是记录申请，要等审核回复。'}


@dataclass
class Desk:
    """一位客户的一次请求里，某个 Agent 手边的东西。"""
    user_id: str
    session_id: str
    request_id: str
    root: str
    said: str = ''  # 客户在这次会话里说过的话，核对“他决定要办”时用
    wants: bool = True  # 旁听的核对员认为客户现在要办事
    sources: dict = field(default_factory=dict)

    @property
    def library(self):
        return get_knowledge(self.root)

    def show(self, sources):
        """登记资料，并写成带编号的文字。"""
        sources = list(sources)
        self.sources.update({s['id']: s for s in sources})
        return '\n'.join(f"[{s['id']}] {s['title'] + '：' if s['kind'] != 'policy' else ''}{s['content']}" + (f"（{s['date']}）" if s.get('date') else '') for s in sources)

    def find(self, queries, kind='all', rules=8, shelves=2):
        try:
            found = [s for q in queries for s in self.library.find(q, kind, rules, shelves)]
        except ValueError:
            raise
        except Exception as exc:
            logger.exception('library search failed')
            raise ServiceError(LIBRARY_DOWN, 'KNOWLEDGE_UNAVAILABLE') from exc
        return list({s['id']: s for s in found}.values())


def days_kept(row):
    """签收到今天几天；还没签收返回 None。"""
    return (date.today() - date.fromisoformat(row['delivered_date'])).days if row['delivered_date'] else None


def describe_order(row, product):
    """一笔订单的现状，写成一行。"""
    name = f"{product['name']}（{row['item']}）" if product and product['name'] != row['item'] else row['item']
    paid = tools.PAYMENT.get(row['payment_status'], '没有付款记录') + (f"（{PAYMENT_METHODS.get(row['method'], row['method'])}）" if row['method'] else '')
    refund = f"现在不能申请退款：{row['refund_note']}" if not row['refundable'] else f"现在可以申请退款，可退 {row['refundable_amount']}，" + (
        {'cancel': '还没发货，办理后取消订单并直接退款，不用等审核', 'direct': '办理后直接退款，不用等审核'}.get(row['refund_route'])
        or f"办理后只记录申请、等审核回复，不会马上退（{row['refund_wait']}）")
    if row['refund_status'] != 'none':
        refund += f"，进度：{tools.REFUND.get(row['refund_status'], row['refund_status'])}" + (f"（原因：{row['refund_reason']}）" if row['refund_reason'] else '')
    state = tools.ORDER.get(row['order_status'], row['order_status'])
    days = days_kept(row)
    if days is not None:
        state += f"（{row['delivered_date']} 签收，到今天 {days} 天，{'还在' if days <= tools.RETURN_DAYS else '已经超过'}{tools.RETURN_DAYS}日无理由退货期）"
    elif row['shipped_date']:
        state += f"（{row['shipped_date']} 发货，还没签收，{tools.RETURN_DAYS}日无理由退货期要等签收后才开始）"
    return f"{row['order_id']}｜{name}｜{row['order_date']} 下单｜{state}｜金额 {row['amount']}，{paid}｜{refund}"


class search_library(BaseModel):
    """按意思检索平台规则和商品说明。换个说法、换个角度或分开几个问题再查时使用。"""
    queries: list[str] = Field(min_length=1, max_length=4, description='一到四个独立的中文问题或主题，各查各的')
    kind: Literal['all', 'policy', 'product'] = Field('all', description='policy 只查规则，product 只查商品')


class browse_products(BaseModel):
    """列出一个或几个品类里全部商品的规格与限制，用于推荐、对比，或回答某类商品的参数、标价和有没有货；也能列出一个牌子的全部商品。"""
    brands: list[str] = Field(default_factory=list, max_length=3, description='他问某个牌子卖什么、有几款时写牌子名。随事实附上的商品只是意思接近的几类，不能当成这个牌子的全部')
    categories: list[str] = Field(default_factory=list, max_length=6, description='在售品类的原名；不确定有没有时写客户想要的东西，会按意思找最接近的')


class search_web(BaseModel):
    """联网搜索公开信息，此刻的实时情况、一般常识、选购知识和法规都查得到。客户问的公开信息平台资料里没有时，先用它查过，再说有没有。平台自己的规则、商品参数、价格和订单不在网上，不用它查。"""
    query: str = Field(min_length=2, max_length=128, description='能直接搜索的独立问题，不带客户的姓名、个人情况、订单号和联系方式')


class draft_slip(BaseModel):
    """客户说了要办就出单子给他点按钮，不必等他说全。他在问能不能、该怎么办、有哪些办法时还没有决定，先回答，不出单子。出单子不等于办成，客户点了按钮才会执行；不符合条件时会告诉你原因。"""
    decision: str = Field(max_length=300, description='客户在对话里说出“要办这件事”的那句原话，逐字照抄，不翻译不改写。问能不能办、怎么办、该不该办，说条件或只是抱怨，都不是决定；找不到这样一句话，就不要出单子')
    kind: Literal['payment', 'refund', 'ticket'] = Field(description='payment 付款；refund 退款，取消还没发货的订单也是它；ticket 登记人工工单')
    order_ids: list[int] = Field(default_factory=list, max_length=20, description='客户点名要办的订单，每笔一张，订单号要和他说的那件商品对得上。他想退款但没点名时留空：屏幕上会出一张列好可退订单的单子由他勾选，这就是在问他要退哪几笔，不用另外再问，也不要替他全选。工单留空')
    reason: str = Field('', max_length=300, description='退款原因或工单要说明的事，用客户的意思概括')
    then: str = Field('', max_length=300, description='只有在这件事办成之后才能接着做的事，没有就留空')
    message: str = Field('', max_length=1500, description='和单子一起给客户看的话，用回答他的那种语言，单子就显示在这段话下面。他看到这句话时还没点按钮，付款、退款或登记都还没有发生，所以只能说单子备好了、点一下按钮才算数。他还问了别的也在这里一并回答。一次出几张时只写在第一张里')
    guess: str = Field('', max_length=120, description='猜客户看到这句话之后接下来最可能说的一句话，用他本人的口吻和回答的语言')


class withdraw_slip(BaseModel):
    """撤掉客户不想办了、还没点按钮的单子。调用后立即撤掉，不需要客户再点按钮。"""
    slip_ids: list[str] = Field(min_length=1, max_length=20, description='单子编号')
    message: str = Field('', max_length=1500, description='撤掉后对客户说的话，用回答他的那种语言')
    guess: str = Field('', max_length=120, description='猜客户看到这句话之后接下来最可能说的一句话，用他本人的口吻和回答的语言')


class app_help(BaseModel):
    """查这个客服应用自己怎么用：页面、按钮、会话、记忆、资料更新等。"""


def _search(desk, args):
    return desk.show(desk.find(args.queries, args.kind)) or '没有找到相关内容。'


def _browse(desk, args):
    if not args.categories and not args.brands:
        raise ValueError('没有说明要看哪个品类或哪个牌子')
    names, made = desk.library.categories('product'), {b: desk.library.brand(b) for b in args.brands}
    known, unknown = [c for c in args.categories if c in names], [c for c in args.categories if c not in names]
    text = desk.show([*filter(None, made.values()), *map(desk.library.shelf, known)])
    if missing := [b for b, goods in made.items() if not goods]:
        text += f"\n没有卖“{'、'.join(missing)}”这个牌子。"
    if unknown:
        text += f"\n没有叫“{'、'.join(unknown)}”的品类，意思最接近的是下面这些，不合适就是没有卖：\n" + desk.show(desk.find(unknown, 'product', shelves=2))
    return text.strip()


def _web(desk, args):
    person = get_customers(desk.root).profile(desk.user_id)
    if web.private(args.query, [o['order_id'] for o in tools.orders(desk.user_id)], [person.get('name'), person.get('name_en')]):
        raise ValueError('搜索内容带有客户信息，没有发送。换成不带订单号和联系方式的问题。')
    return desk.show(web.search_web(args.query)) or '网上没有找到相关内容。'


def _draft(desk, args):
    plainly = lambda text: re.sub(r'[\W_]+', '', text).lower()
    if not plainly(args.decision) or plainly(args.decision) not in plainly(desk.said):
        raise ValueError('没有出单子：对话里找不到客户说要办的这句原话。先回答他的问题')
    if not desk.wants:
        raise ValueError('没有出单子：客户还没有说要办，只是在问或在说情况。直接回应他说的，想办的话请他说一声。客户看不到这一步，不要提起这张单子')
    if args.kind == 'payment' and not args.order_ids:
        raise ValueError('没有说明付哪一笔')
    lines, failed = [], 0
    for order_id in (args.order_ids if args.kind != 'ticket' else []) or [None]:
        try:
            slip = slips.draft(desk.user_id, desk.session_id, desk.request_id, args.kind, order_id, args.reason, args.then)
            lines.append(f"已出{slips.KINDS[slip['kind']]} {slip['slip_id'][:slips.MARK]}" + (f"，订单 {slip['order_id']}，金额 {slip['amount']}" if slip['order_id'] else '') + '，等客户点按钮，还没有办理。' + (WAYS[slip['route']] if slip['kind'] == 'refund' else ''))
        except ValueError as exc:
            failed += 1
            lines.append((f'订单 {order_id}' if order_id else '') + f'没有出单子：{exc}。')
    if failed:
        raise ValueError(' '.join(lines))
    return ' '.join(lines)


def _withdraw(desk, args):
    gone = slips.withdraw(desk.user_id, desk.session_id, args.slip_ids)
    if not gone:
        raise ValueError('没有找到还能撤掉的单子')
    return '已撤掉：' + '、'.join(slips.KINDS[s['kind']] + (f" {s['order_id']}" if s['order_id'] else '') for s in gone) + '。没有办理。'


HELP = '''客户编号只用来切换演示客户，不是登录；每位客户只能看到自己的订单。
付款、退款和人工工单都会先出一张单子，点按钮才办理；聊天里说“确认”不会执行。等待期间可以继续聊别的，也可以让我撤掉单子。
付款只记录在本地，不会真的扣款。退款也只改本地记录，没有连接真实退款渠道：还没发货的订单，点按钮就取消并直接退款；签收七日内、商品没有特别退货要求的，点按钮就直接退好；其余的先记录申请，等审核回复。待付款和已经发货的订单取消不了。
人工工单只登记在本地，没有连接真人客服，没有人会主动联系。
新建会话会开始一段新的上下文；订单、单子和长期偏好都保留。
页面右上角的“文A”按钮切换中英文界面。
“资料库”页可以浏览全部规则和商品说明。
“我的偏好”页可以查看和修改长期记忆、短期记忆，也能设置回答详略、语言、语气、预算和自定义风格。直接在对话里说“记住……”“忘掉……”也可以。
“后台管理”页可以查看和修改人物画像，还能看到助手处理到哪一步、有哪些运行限制。
同一个习惯出现三次会自动转为长期记忆；说“这次……”只在当前会话有效。
更新资料：停止应用，修改 knowledge 目录，运行 python -m scripts.ingest_knowledge --root ./knowledge，再重新启动。'''


@dataclass(frozen=True)
class Tool:
    spec: type
    run: object
    label: str
    label_en: str
    picture: str
    settles: bool = False  # 成功后不需要再想：写在 message 里的话可以直接回复客户

    @property
    def name(self):
        return self.spec.__name__


TOOLS = {t.name: t for t in (
    Tool(search_library, _search, '检索资料', 'Search documents', 'book'),
    Tool(browse_products, _browse, '浏览商品', 'Browse products', 'book'),
    Tool(search_web, _web, '联网搜索', 'Search the web', 'web'),
    Tool(draft_slip, _draft, '准备单子', 'Prepare a slip', 'slip', True),
    Tool(withdraw_slip, _withdraw, '撤回单子', 'Withdraw a slip', 'slip', True),
    Tool(app_help, lambda desk, args: HELP, '查看使用说明', 'Read app help', 'book'),
)}


def use(desk, call, allowed, agent):
    """执行一次工具调用，返回 {text, ok}。不认识的工具、不合格的参数和故障都写成说明交还给 Agent。"""
    name = call['name']
    if name not in allowed:
        return {'text': '没有这个工具。', 'ok': False}
    try:
        args = TOOLS[name].spec.model_validate(call['args'])
        with telemetry.span('execute_tool', name, agent):
            return {'text': TOOLS[name].run(desk, args), 'ok': True}
    except ValidationError as exc:
        return {'text': '参数不对：' + '；'.join(f"{'.'.join(map(str, e['loc']))} {e['msg']}" for e in exc.errors()[:3]), 'ok': False}
    except (ValueError, ServiceError) as exc:
        return {'text': str(exc), 'ok': False}
    except Exception:
        # 一件工具出意外只少一部分内容，不该让整轮回答失败。
        logger.exception('tool %s failed', name)
        return {'text': '这一步没有成功，暂时查不到。', 'ok': False}
