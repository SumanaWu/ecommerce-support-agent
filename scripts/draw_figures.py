"""画文档里的说明图：中英各一套，颜色和图标直接用应用里的那一份，由本机 Chrome 渲染成两倍图。

python -m scripts.draw_figures [图名 …]
图例：气泡是客户，蓝色是模型调用，贴封箱带的是程序，撕边的是单子，虚线是按需才到场。
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ui.art import ICONS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/images/figures'
CHROME = os.environ.get('CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
WIDTH = 1080
SPARE = 120  # 无界面 Chrome 的可视区比窗口矮一截，多开一些再裁掉

STYLE = '''
html, body { margin: 0; padding: 0; }
.sheet { position: relative; width: 1080px; overflow: hidden; background: var(--page); color: var(--ink); font: 14px/1.5 "PingFang SC", "Helvetica Neue", sans-serif; }
.sheet > * { position: absolute; box-sizing: border-box; }
h1 { left: 36px; top: 24px; margin: 0; font: 600 25px/1.35 var(--title); }
.about { left: 36px; top: 62px; margin: 0; color: var(--muted); font-size: 14.5px; }
.key { right: 36px; top: 34px; display: flex; gap: 14px; font-size: 12.5px; color: var(--muted); }
.key span { display: flex; align-items: center; gap: 6px; } .key i { width: 16px; height: 13px; display: block; }
svg.wires { left: 0; top: 0; overflow: visible; z-index: 1; }
.node, .note, .token { z-index: 2; }
.wires path { fill: none; stroke: var(--sage); stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; } .wires path.ask { stroke-dasharray: 2 7; }
.wires marker path { fill: var(--sage); stroke: none; }
.node { display: flex; flex-direction: column; justify-content: center; gap: 3px; padding: 10px 14px; }
.node b { font: 600 16.5px/1.35 var(--title); display: flex; align-items: center; gap: 8px; } .node span { font-size: 13px; line-height: 1.5; color: var(--muted); }
.icon { flex: none; fill: none; stroke: var(--leaf); stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; } .icon .k { fill: var(--peach); stroke: var(--peach); }
.cust { background: var(--apricot); border-radius: 18px 18px 4px 18px; box-shadow: var(--rest); } .cust span { color: var(--rust); }
.model { background: var(--fog); border-radius: 18px; box-shadow: var(--rest); } .model b { color: var(--blue); } .model .icon { stroke: var(--blue); }
.ask { border: 2px dashed var(--blue); box-shadow: none; }
.code { background: var(--paper); border-radius: 5px; box-shadow: var(--rest); padding-top: 17px; }
.code::before { content: ""; position: absolute; left: 50%; top: 0; width: 46px; height: 10px; margin-left: -23px; background: var(--wash); }
.code b { color: var(--leaf-deep); }
.done { background: var(--wash); } .done::before { background: var(--sage); }
.stop { background: var(--rose); } .stop::before { background: var(--berry); opacity: .35; } .stop b { color: var(--berry); }
.wait { background: var(--apricot-soft); } .wait::before { background: var(--peach); opacity: .6; } .wait b { color: var(--rust); }
.slip { background: var(--butter); padding: 16px 14px 18px; --z: 12px; mask: conic-gradient(from 135deg at top, #0000, #000 1deg 89deg, #0000 90deg) top/var(--z) 51% repeat-x, conic-gradient(from -45deg at bottom, #0000, #000 1deg 89deg, #0000 90deg) bottom/var(--z) 51% repeat-x; }
.slip b { color: var(--honey); } .slip span { color: var(--honey); }
.drawer { background: var(--mist); border-radius: 12px; box-shadow: var(--sunk); }
.belt { background: var(--mist); border-radius: 26px; box-shadow: var(--sunk); }
.roller { width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--sage); background: var(--paper); }
.note { font-size: 13px; color: var(--muted); white-space: nowrap; } .note.mid { transform: translateX(-50%); } .note.tag { background: var(--page); padding: 0 7px; border-radius: 8px; }
.center { text-align: center; align-items: center; } .center b { justify-content: center; }
.token { display: flex; align-items: center; justify-content: center; gap: 7px; height: 34px; border-radius: 17px; background: var(--fog); color: var(--blue); font: 600 14px/1 var(--title); box-shadow: var(--rest); }
.token.ask { background: var(--page); }
.row { border-radius: 10px; background: var(--paper); box-shadow: var(--rest); }
.total { font: 500 30px/1 var(--label); color: var(--leaf-deep); text-align: right; }
.label { font: 600 15px/1.4 var(--title); display: flex; align-items: center; gap: 10px; }
'''


def icon(name, size=22):
    return f'<svg class="icon" viewBox="0 0 48 48" width="{size}" height="{size}">{ICONS[name]}</svg>' if name else ''


class Sheet:
    """一张图：节点按坐标摆放，连线画在同一坐标系里。"""

    def __init__(self, english, height, title, about, key=('cust', 'model', 'code', 'slip', 'ask')):
        self.english, self.height, self.parts, self.wires = english, height, [], []
        self.add(f'<h1>{self.say(title)}</h1><p class="about">{self.say(about)}</p>')
        legend = {'cust': ('客户', 'Customer', 'background:var(--apricot);border-radius:6px 6px 2px 6px'), 'model': ('模型调用', 'Model call', 'background:var(--fog);border-radius:6px'),
            'code': ('程序', 'Code', 'background:var(--paper);border-top:4px solid var(--sage)'), 'slip': ('单子', 'Slip', 'background:var(--butter)'), 'ask': ('按需', 'Only when needed', 'border:2px dashed var(--blue);box-sizing:border-box;border-radius:4px')}
        self.add('<div class="key">' + ''.join(f'<span><i style="{style}"></i>{en if english else zh}</span>' for zh, en, style in map(legend.get, key)) + '</div>')

    def say(self, text):
        """(中文, English) 取当前语言；两种语言一样的直接写字符串。"""
        return text if isinstance(text, str) else text[self.english]

    def add(self, markup):
        self.parts.append(markup)

    def box(self, kind, x, y, w, h, title='', text='', picture='', style=''):
        head = f'<b>{icon(picture)}{self.say(title)}</b>' if title else ''
        body = f'<span>{self.say(text)}</span>' if text else ''
        self.add(f'<div class="node {kind}" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;{style}">{head}{body}</div>')

    def plain(self, cls, x, y, content='', w=None, h=None, style=''):
        size = (f'width:{w}px;' if w else '') + (f'height:{h}px;' if h else '')
        self.add(f'<div class="{cls}" style="left:{x}px;top:{y}px;{size}{style}">{content}</div>')

    def note(self, x, y, text, cls='note mid tag'):
        self.plain(cls, x, y, self.say(text))

    def wire(self, path, ask=False, head=True, both=False):
        marks = ' marker-end="url(#a)"' if head else ''
        marks += ' marker-start="url(#a)"' if both else ''
        marks += ' class="ask"' if ask else ''
        self.wires.append(f'<path d="{path}"{marks}/>')

    def page(self):
        theme = (ROOT / 'ui/theme.css').read_text(encoding='utf-8')
        wires = (f'<svg class="wires" width="{WIDTH}" height="{self.height}"><defs><marker id="a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
            f'<path d="M0 0L10 5L0 10z"/></marker></defs>{"".join(self.wires)}</svg>')
        return f'<!doctype html><meta charset="utf-8"><style>{theme}{STYLE}</style><div class="sheet" style="height:{self.height}px">{wires}{"".join(self.parts)}</div>'


# 一次对话怎么走 ------------------------------------------------------------------
def flow(en):
    s = Sheet(en, 712, ('一次对话怎么走', 'How one message is handled'), ('主控自己决定查什么、请谁、出不出单子；别的环节用得上才到场', 'The lead decides what to look up, whom to ask and whether to prepare a slip'))
    s.plain('belt', 20, 262, w=1040, h=140)
    for x in range(34, 1040, 64):
        s.plain('roller', x, 396)
    s.box('cust center', 36, 284, 140, 96, ('客户的话', 'Customer'), ('打字或点一下问题', 'Types or taps a question'))
    s.box('code', 212, 280, 184, 104, ('备好事实', 'Facts first'), ('全部订单、等按钮的单子、规则和相关商品', 'All orders, open slips, rules and matching goods'), 'parcel')
    s.box('model', 436, 270, 232, 124, ('客服主管', 'Lead agent'), ('直接答复客户；需要时用工具、请专家，看到结果还能改主意', 'Answers the customer; uses tools or experts and may change course'), 'advice')
    s.box('code', 696, 280, 176, 104, ('核对数字', 'Check figures'), ('金额、期限、日期要有依据', 'Amounts, periods and dates need a source'), 'book')
    s.box('code done', 900, 280, 146, 104, ('回复', 'Reply'), ('正文、订单卡片、单子、引用', 'Text, order cards, slips, citations'))
    for path in ('M176 332H208', 'M396 332H432', 'M668 332H692', 'M872 332H896'):
        s.wire(path)
    s.wire('M784 280C784 232 600 232 590 266')
    s.note(690, 224, ('没依据就改一次', 'No source: rewrite once'))
    # 同时进行：记忆
    s.box('model', 212, 116, 236, 92, ('记忆 Agent', 'Memory agent'), ('和回复同时跑：学偏好、更新画像', 'Alongside the reply: preferences and profile'), 'habit')
    s.box('drawer center', 500, 130, 170, 64, ('记忆与画像', 'Memory, profile'))
    s.wire('M106 284C106 190 140 162 208 162')
    s.wire('M448 162H496')
    s.note(118, 206, ('同时', 'in parallel'), 'note tag')
    # 按需：工具与专家
    s.box('code', 340, 456, 196, 96, ('工具', 'Tools'), ('查资料、看商品、联网、出单子、撤单子', 'Search, browse, web, prepare or withdraw a slip'), 'web')
    s.box('model ask', 566, 456, 200, 96, ('专家', 'Experts'), ('资料研究员、售后顾问、选购顾问，可同时几位', 'Research, after-sales, shopping; several at once'), 'advice')
    s.wire('M500 394V424Q500 440 484 440H454Q438 440 438 452', both=True)
    s.wire('M604 394V424Q604 440 620 440H650Q666 440 666 452', ask=True, both=True)
    # 办事
    s.box('model ask', 212, 594, 204, 92, ('核对员', 'Checker'), ('只看对话：是真的要办吗', 'Reads the chat: does the customer want it?'), 'slip')
    s.box('slip', 452, 592, 190, 98, ('单子', 'Slip'), ('付款单、退款单、工单', 'Payment, refund or ticket'), 'slip')
    s.box('cust center', 678, 594, 150, 92, ('点按钮', 'Button click'), ('点了才办', 'Nothing before the click'))
    s.box('code done', 864, 590, 182, 100, ('业务库', 'Database'), ('同一事务里重查归属、金额和资格', 'Owner, amount and eligibility rechecked'))
    s.wire('M372 552V590', ask=True)
    s.note(382, 560, ('要出单子时', 'before a slip'), 'note tag')
    for path in ('M416 640H448', 'M642 640H674', 'M828 640H860'):
        s.wire(path)
    s.box('model ask center', 884, 456, 162, 92, ('会话标题', 'Chat title'), ('第 1、2 轮和每第 4 轮', 'Turns 1, 2, then every 4th'))
    s.wire('M965 384V452', ask=True)
    s.note(965, 418, ('回复之后', 'after the reply'))
    return s


# 什么场景调几次模型 ----------------------------------------------------------------
def calls(en):
    lead, memory, clerk, greeter = ('主管', 'Lead'), ('记忆', 'Memory'), ('核对员', 'Checker'), ('问候', 'Greeter')
    rows = [('advice', ('闲聊、查订单、问规则和商品', 'Chat, orders, rules, goods'), [lead, memory], '2'),
        ('web', ('要联网查的问题', 'Needs a web search'), [lead, lead, memory], '3'),
        ('slip', ('付款、退款、取消未发货、工单', 'Pay, refund, cancel, ticket'), [lead, memory, clerk], '3'),
        ('parcel', ('点单子上的按钮', 'Clicking a button'), [], '0'),
        ('habit', ('点完接着办交代过的事', 'Follow-up after a click'), [lead], '1'),
        ('book', ('打开首页', 'Opening the home page'), [greeter], '1'),
        ('interests', ('首页换一批', 'Another batch on home'), [], '0')]
    s = Sheet(en, 640, ('什么场景调几次模型', 'Model calls by situation'), ('只有用得上的环节才调用；点按钮、换一批不用模型', 'Each step is called only when it has something to do'), ('model', 'ask'))
    s.note(36, 100, ('场景', 'Situation'), 'note')
    s.note(360, 100, ('这一次调用了谁', 'Who is called'), 'note')
    s.note(970, 100, ('合计', 'Calls'), 'note')
    for n, (picture, name, tokens, total) in enumerate(rows):
        y = 126 + n * 62
        s.plain('row', 24, y, w=1032, h=52)
        s.plain('label', 40, y + 15, icon(picture) + s.say(name))
        for i, who in enumerate(tokens):
            s.plain('token' + (' ask' if who == clerk else ''), 360 + i * 132, y + 9, s.say(who), w=118)
        if not tokens:
            s.note(360, y + 16, ('不调模型', 'no model call') if n != 6 else ('用上次多挑的几件；用完才再调一次', 'uses the spare picks; calls again only when they run out'), 'note')
        s.plain('total', 940, y + 11, total, w=92)
    s.note(36, 576, ('另外按需：会话标题在第 1、2 轮和每第 4 轮回复之后起；主控请专家时每位另计；回复里的金额或日期找不到依据时，主控重写一次。',
        'Also when needed: a title after turns 1, 2 and every 4th; each expert the lead asks; one rewrite if a figure has no source.'), 'note')
    s.note(36, 602, ('回复里的金额、期限和日期由程序比对，不调模型。', 'Figures in the reply are compared by code, without a model.'), 'note')
    return s


# 退款怎么分流 --------------------------------------------------------------------
def refund(en):
    s = Sheet(en, 640, ('退款怎么分流', 'How a refund is routed'), ('走哪条路由程序按订单状态、日期和商品要求决定，模型照着说', 'Code picks the route from order status, dates and product terms'), ('cust', 'code', 'slip'))
    s.box('cust center', 36, 236, 150, 84, ('想退', 'Wants a refund'), ('或想取消订单', 'or to cancel'))
    s.box('code', 226, 222, 210, 112, ('能申请吗', 'Eligible?'), ('本人的订单、已付款、没退过，且还没发货或已签收', 'Own order, paid, not refunded yet, unshipped or delivered'), 'parcel')
    s.box('code stop', 226, 408, 210, 92, ('不能', 'No'), ('说明原因，例如还在运输中', 'Says why, e.g. still in transit'))
    s.wire('M186 278H222')
    s.wire('M331 334V404')
    s.note(331, 358, ('否', 'no'))
    s.box('code', 500, 104 + 30, 224, 90, ('还没发货', 'Not shipped'), ('不用寄回，也没拆封', 'Nothing to send back or open'))
    s.box('code', 500, 246, 224, 90, ('签收七日内', 'Within 7 days'), ('商品没有特别退货要求', 'No special return terms'))
    s.box('code', 500, 360, 224, 108, ('其余已签收的', 'Other delivered'), ('超过七日，或要先核实拆封、卫生封签、激活绑定', 'Over 7 days, or opening, seal or activation must be checked'))
    s.wire('M436 262C466 262 462 179 496 179')
    s.wire('M436 280C464 280 466 291 496 291')
    s.wire('M436 298C468 298 458 414 496 414')
    s.box('code done', 792, 134, 254, 90, ('取消订单并直接退款', 'Cancel and refund'), ('不用审核，订单记为已取消', 'No review; order marked cancelled'), 'parcel')
    s.box('code done', 792, 246, 254, 90, ('直接退款', 'Refund at once'), ('不用审核', 'No review'), 'slip')
    s.box('code wait', 792, 369, 254, 90, ('记录申请，等审核', 'Recorded for review'), ('现在还没有退款', 'Not refunded yet'), 'habit')
    for y in (179, 291, 414):
        s.wire(f'M724 {y}H788')
    s.box('slip', 120, 532, 250, 84, ('先出单子', 'A slip first'), ('写明金额和走哪条路', 'Shows the amount and the route'), 'slip')
    s.box('cust center', 428, 532, 190, 80, ('客户点按钮', 'Customer clicks'), ('打字说“确认”不算', 'Typing “confirm” does nothing'))
    s.box('code done', 676, 524, 370, 96, ('事务里再核对一次', 'Rechecked in the transaction'), ('单子放过期限、订单已经发货，都不按票面办；重复点击只算一次', 'An outdated slip is refused; repeated clicks count once'))
    s.wire('M370 572H424')
    s.wire('M618 572H672')
    s.note(36, 508, ('三条能办的路都走下面这一步', 'All three routes end here'), 'note')
    return s


# 首页三件推荐怎么挑 ----------------------------------------------------------------
def picks(en):
    s = Sheet(en, 660, ('首页的问候和三件推荐', 'The greeting and three picks on the home page'), ('模型只负责挑和写，能不能推荐由程序决定', 'The model writes and chooses; code decides what may be shown'), ('model', 'code', 'ask'))
    facts = [('habit', ('本机时间', 'Local time'), ('日期、钟点', 'Date and hour')), ('web', ('城市天气', 'City weather'), ('同一钟点', 'Same hour')),
        ('interests', ('节日与活动', 'Festivals, events'), ('跟界面语言', 'Per interface')), ('parcel', ('订单与画像', 'Orders, profile'), ('常买什么', 'What is bought')), ('advice', ('最近对话', 'Recent chats'), ('两周内', 'Last two weeks'))]
    for i, (picture, name, text) in enumerate(facts):
        x = 36 + i * 204
        s.box('drawer center', x, 104, 192, 82, name, text, picture)
        s.wire(f'M{x + 96} 186V204Q{x + 96} 216 {x + 96 + (12 if i < 2 else -12 if i > 2 else 0)} 216H{540 + (-12 if i < 2 else 12 if i > 2 else 0)}Q540 216 540 228' if i != 2 else 'M540 186V228', head=i == 2)
    s.box('code center', 180, 232, 720, 92, ('每条事实各查一次候选', 'One candidate search per fact'), ('去掉买过的、近期买过的品类、缺货停售；写明他已有的同类', 'Drops owned goods, recent categories and unavailable items; notes what is already owned'), 'book')
    s.wire('M540 324V350')
    s.box('model center', 250, 354, 580, 88, ('问候 Agent：一次调用', 'Greeter: a single call'), ('写一句问候，从几十件候选里挑最多六件并写理由', 'Writes a greeting and picks up to six from a few dozen, with reasons'), 'advice')
    s.wire('M540 442V468')
    s.box('code center', 250, 472, 580, 72, ('逐件核对：编号在候选里、依据对得上、品类不重复', 'Each pick checked: real id, matching fact, one per category'))
    s.wire('M540 544V570')
    s.box('code done center', 300, 574, 480, 64, ('首页展示三件', 'Three shown on the home page'), ('开始聊天后缩成第一条消息', 'Folds into the first message once chatting'))
    s.box('model ask center', 838, 564, 208, 84, ('换一批', 'Another batch'), ('先用多挑的，用完才再调', 'Spares first, then a call'))
    s.wire('M780 606H834', ask=True)
    return s


# 记忆与画像 ----------------------------------------------------------------------
def memory(en):
    s = Sheet(en, 590, ('三种记忆和人物画像', 'Three kinds of memory and the profile'), ('意思由记忆 Agent 判断；次数、期限和冲突由程序处理；都能查看、修改、撤销', 'The memory agent reads meaning; code counts, expires and resolves conflicts'), ('cust', 'model', 'code'))
    s.box('cust center', 36, 130, 190, 90, ('客户说的话', 'What is said'), ('查订单、闲聊时也一样', 'During any conversation'))
    s.box('model', 286, 130, 230, 90, ('记忆 Agent', 'Memory agent'), ('只认原话里有依据的内容', 'Keeps only what the words support'), 'habit')
    s.wire('M226 175H282')
    s.box('drawer', 36, 300, 212, 150, ('短期记忆', 'Short term'), ('只这一次的要求（本次会话）；还没满三次的习惯（60 天内累计）', 'Requests for this session only; habits seen fewer than three times in 60 days'), 'habit')
    s.box('code done', 340, 300, 220, 150, ('长期记忆', 'Long term'), ('以后每次都照做的偏好，查询、办事、闲聊和首页问候都算', 'Preferences followed every time: lookups, actions, small talk and the greeting'), 'book')
    s.box('drawer', 584, 300, 214, 150, ('上下文', 'Context'), ('本次会话的订单、办过的事和最近几轮对话，可一键清空', 'This session’s orders, actions and recent turns; can be cleared'), 'advice')
    s.box('code', 822, 300, 224, 150, ('人物画像', 'Profile'), ('是什么样的人，11 个方面；只在推荐和首页问候时参考，另存一个库', 'Who the customer is, 11 traits; used only for picks and the greeting; stored apart'), 'identity')
    s.wire('M360 220C360 270 142 250 142 296')
    s.note(208, 256, ('随口提到', 'mentioned'))
    s.wire('M450 220V296')
    s.note(450, 252, ('明说“记住”', '“remember this”'))
    s.wire('M516 190H858Q934 190 934 266V296')
    s.note(690, 180, ('亲口说的本人情况', 'facts about the speaker'))
    s.wire('M248 376H336')
    s.note(294, 344, ('满三次', '3 times'))
    s.box('code', 36, 494, 1010, 70, ('不记电话、住址、证件、收入、健康和信仰；姓名不发给模型，也不进搜索词', 'Never kept: phone, address, ID, income, health, beliefs. Names are not sent to the model or into searches'))
    return s


FIGURES = {'flow': flow, 'calls': calls, 'refund': refund, 'picks': picks, 'memory': memory}


def render(name, sheet, suffix, folder):
    from PIL import Image
    page, shot = folder / f'{name}_{suffix}.html', OUT / f'{name}_{suffix}.png'
    page.write_text(sheet.page(), encoding='utf-8')
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=2', f'--window-size={WIDTH},{sheet.height + SPARE}',
        f'--user-data-dir={folder / "chrome"}', f'--screenshot={shot}', page.as_uri()], check=True, capture_output=True, timeout=90)
    with Image.open(shot) as image:
        image.crop((0, 0, WIDTH * 2, sheet.height * 2)).convert('RGB').save(shot, optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        for name in sys.argv[1:] or FIGURES:
            for english, suffix in enumerate(('zh', 'en')):
                render(name, FIGURES[name](english), suffix, Path(folder))
                print(f'{name}_{suffix}.png')


if __name__ == '__main__':
    main()
