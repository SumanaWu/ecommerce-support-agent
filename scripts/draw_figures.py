"""画文档里的说明图：论文插图的画法，中英各一套，由本机 Chrome 渲染成两倍图。

python -m scripts.draw_figures [图名 …]
颜色和应用界面分开定：插图要清冷、克制，按角色分色，线描图标，打印出来也分得清。
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/images/figures'
CHROME = os.environ.get('CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
WIDTH = 960
SPARE = 120  # 无界面 Chrome 的可视区比窗口矮一截，多开一些再裁掉

# 每种角色一组颜色：(底色, 描边和图标, 标题字)
ROLES = {
    'user': ('#E4F1EF', '#3B7F76', '#22524C'),
    'model': ('#E6EEF8', '#3D669B', '#23436B'),
    'code': ('#F5F7F9', '#66758A', '#2B3645'),
    'data': ('#EFEDF5', '#706A96', '#3F3A5E'),
    'slip': ('#F8F1DF', '#9A7A35', '#62491A'),
    'ok': ('#E8F2EA', '#4C8260', '#285239'),
    'no': ('#F7EBE9', '#A35D55', '#6E342E'),
}

ICONS = {
    'user': '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
    'chip': '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2.5V6M15 2.5V6M9 18v3.5M15 18v3.5M2.500 9H6M2.500 15H6M18 9h3.500M18 15h3.500"/>',
    'mark': '<path d="M6 3h12v18l-6-4-6 4z"/>',
    'data': '<ellipse cx="12" cy="5.500" rx="8" ry="3"/><path d="M4 5.500v13c0 1.700 3.600 3 8 3s8-1.300 8-3v-13M4 12c0 1.700 3.600 3 8 3s8-1.300 8-3"/>',
    'list': '<path d="M9 6h12M9 12h12M9 18h12M3.500 6h1M3.500 12h1M3.500 18h1"/>',
    'search': '<circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.500 15.500L21 21"/>',
    'people': '<circle cx="9" cy="8" r="3.500"/><path d="M2.500 20c0-4 3-6 6.500-6s6.500 2 6.500 6M16 4.700a3.500 3.500 0 010 6.600M18 14.500c2.300.8 3.500 2.700 3.500 5.500"/>',
    'hash': '<path d="M9.500 4L7.500 20M16.500 4l-2 16M4.500 9h16M3.500 15h16"/>',
    'reply': '<path d="M4 5h16v11h-9l-5 4v-4H4zM8 9h8M8 12h5"/>',
    'tag': '<path d="M3.500 12V4H12l9 9-8 8z"/><circle cx="8" cy="8.500" r="1.300"/>',
    'shield': '<path d="M12 3l8 3v6c0 4.500-3.200 7.800-8 9-4.800-1.200-8-4.500-8-9V6zM8.500 12l2.500 2.500 4.500-5"/>',
    'slip': '<path d="M6 3h12v18l-2-1.500-2 1.500-2-1.500-2 1.500-2-1.500-2 1.500zM9 8h6M9 12h6"/>',
    'click': '<path d="M10 10l10.500 4-4.600 1.600L14.300 20.500zM9 3.500V6M3.500 9H6M5 5l1.800 1.800"/>',
    'clock': '<circle cx="12" cy="12" r="8.500"/><path d="M12 7v5l3.500 2"/>',
    'cloud': '<path d="M7 18h10a4 4 0 00.500-8 5.500 5.500 0 00-10.700 1.200A3.500 3.500 0 007 18z"/>',
    'gift': '<path d="M4 10h16v10H4zM3 7h18v3H3zM12 7v13M12 7c-1-4-6-4-5-1 .5 1 3 1 5 1zM12 7c1-4 6-4 5-1-.5 1-3 1-5 1z"/>',
    'box': '<path d="M3.500 7.500L12 3.500l8.500 4v9L12 20.500l-8.500-4zM3.500 7.500L12 11.500l8.500-4M12 11.500v9"/>',
    'truck': '<path d="M2.500 6h11v10h-11zM13.500 9.500h4l4 4V16h-8"/><circle cx="7" cy="17.500" r="1.800"/><circle cx="17" cy="17.500" r="1.800"/>',
    'back': '<path d="M9 5L4 10l5 5M4 10h10a5.500 5.500 0 015.500 5.500V19"/>',
    'info': '<circle cx="12" cy="12" r="8.500"/><path d="M12 11v5.500M12 7.500v.5"/>',
    'again': '<path d="M19.500 12a7.500 7.500 0 11-2.200-5.300M19.500 3.500v5h-5"/>',
    'home': '<path d="M4 11l8-7 8 7M6 10v10h12V10M10 20v-5h4v5"/>',
    'web': '<circle cx="12" cy="12" r="8.500"/><path d="M3.500 12h17M12 3.500c-5 5-5 12 0 17 5-5 5-12 0-17"/>',
    'next': '<path d="M4 6l7 6-7 6zM13 6l7 6-7 6z"/>',
}

STYLE = '''
html, body { margin: 0; padding: 0; }
.sheet { position: relative; width: 960px; overflow: hidden; background: #fff; color: #1C2733; font: 13px/1.45 "Helvetica Neue", "PingFang SC", sans-serif; }
.sheet > * { position: absolute; box-sizing: border-box; }
svg.icon { flex: none; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
svg.wires { left: 0; top: 0; overflow: visible; z-index: 1; }
.wires path { fill: none; stroke: #4A5866; stroke-width: 1.2; } .wires path.ask { stroke-dasharray: 5 4; }
.wires marker path { fill: #4A5866; stroke: none; }
.wires polygon { stroke-width: 1.2; }
.node { z-index: 2; display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center; gap: 2px; padding: 4px 10px; border: 1.2px solid var(--edge); border-radius: 3px; background: var(--fill); }
.node b { display: flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 600; line-height: 1.35; color: var(--text); } .node b svg { color: var(--edge); }
.node span { font-size: 11.8px; line-height: 1.45; color: #56626F; }
.user { border-radius: 999px; } .data { border-top: 4px double var(--edge); }
.ask { border-style: dashed; }
.bare { border: 0; background: none; }
.panel { border: 1px solid var(--edge); border-radius: 4px; background: var(--fill); }
.panel i { position: absolute; left: 10px; top: 6px; font-style: normal; font-size: 12px; font-weight: 600; color: var(--text); }
.note { z-index: 2; font-size: 11.8px; color: #56626F; white-space: nowrap; line-height: 16px; } .note.mid { transform: translateX(-50%); } .note.tag { background: #fff; padding: 0 4px; border-radius: 2px; }
.caption { left: 24px; right: 24px; text-align: center; font: 13.5px/1.6 "Times New Roman", "Songti SC", serif; }
.caption b { margin-right: .6em; }
.key { left: 24px; right: 24px; display: flex; justify-content: center; gap: 22px; font-size: 11.8px; color: #56626F; }
.key span { display: flex; align-items: center; gap: 6px; } .key i { width: 22px; height: 12px; box-sizing: border-box; border: 1.2px solid var(--edge); background: var(--fill); }
.rule { height: 0; border-top: 1.6px solid #1C2733; } .rule.thin { border-top-width: .8px; } .rule.faint { border-top: .6px solid #D5DBE2; }
.cell { display: flex; align-items: center; gap: 8px; font-size: 13px; line-height: 20px; white-space: nowrap; } .cell.mid { transform: translateX(-50%); } .cell.head { font-weight: 600; }
.dot { width: 12px; height: 12px; border-radius: 50%; background: var(--edge); } .dot.ask { width: 14px; height: 14px; background: var(--fill); border: 1.5px dashed var(--edge); }
'''

LEGEND = {'user': ('客户', 'Customer'), 'model': ('模型调用', 'Model call'), 'code': ('程序', 'Code'), 'data': ('数据', 'Data'), 'slip': ('单子', 'Slip'), 'ok': ('办成', 'Completed'), 'ask': ('按需', 'On demand')}


def paint(role):
    fill, edge, text = ROLES[role]
    return f'--fill:{fill};--edge:{edge};--text:{text};'


def icon(name, size=15):
    return f'<svg class="icon" viewBox="0 0 24 24" width="{size}" height="{size}">{ICONS[name]}</svg>' if name else ''


class Sheet:
    """一张图：节点按坐标摆放，连线画在同一坐标系里，图例和图题在最下面。"""

    def __init__(self, english, height, number, title, about='', key=()):
        self.english, self.height, self.parts, self.wires, self.shapes = english, height, [], [], []
        label = ('表' if number[0] == 't' else '图', 'Table' if number[0] == 't' else 'Figure')[english]
        said = self.say(title) + (('. ' if english else '。') + self.say(about) if about else '')
        self.add(f'<div class="caption" style="bottom:14px"><b>{label} {number[1:]}</b>{said}</div>')
        if key:
            swatch = lambda k: f'<i class="ask" style="{paint("model")}border-style:dashed;background:#fff"></i>' if k == 'ask' else f'<i style="{paint(k)}"></i>'
            self.add(f'<div class="key" style="bottom:{62 if about else 42}px">' + ''.join(f'<span>{swatch(k)}{LEGEND[k][english]}</span>' for k in key) + '</div>')

    def say(self, text):
        """(中文, English) 取当前语言；两种语言一样的直接写字符串。"""
        return text if isinstance(text, str) else text[self.english]

    def add(self, markup):
        self.parts.append(markup)

    def box(self, role, x, y, w, h, title='', text='', picture='', cls=''):
        head = f'<b>{icon(picture)}{self.say(title)}</b>' if title else ''
        body = f'<span>{self.say(text)}</span>' if text else ''
        shape = cls if role in ('code', 'model', 'slip', 'ok', 'no') else f'{role} {cls}'
        self.add(f'<div class="node {shape}" style="{paint(role)}left:{x}px;top:{y}px;width:{w}px;height:{h}px">{head}{body}</div>')

    def panel(self, role, x, y, w, h, label):
        fill, edge, text = ROLES[role]
        self.add(f'<div class="panel" style="--fill:{fill}55;--edge:{edge}55;--text:{text};left:{x}px;top:{y}px;width:{w}px;height:{h}px"><i>{self.say(label)}</i></div>')

    def diamond(self, x, y, w, h, title):
        fill, edge, _ = ROLES['code']
        self.shapes.append(f'<polygon fill="{fill}" stroke="{edge}" points="{x},{y - h / 2} {x + w / 2},{y} {x},{y + h / 2} {x - w / 2},{y}"/>')
        self.box('code', x - w / 2 + 24, y - h / 2 + 8, w - 48, h - 16, title, cls='bare')

    def put(self, cls, x, y, content='', style=''):
        self.add(f'<div class="{cls}" style="left:{x}px;top:{y}px;{style}">{content}</div>')

    def note(self, x, y, text, cls='note mid tag'):
        self.put(cls, x, y, self.say(text))

    def wire(self, path, ask=False, head=True, both=False):
        marks = ' marker-end="url(#a)"' if head else ''
        marks += ' marker-start="url(#a)"' if both else ''
        marks += ' class="ask"' if ask else ''
        self.wires.append(f'<path d="{path}"{marks}/>')

    def page(self):
        wires = (f'<svg class="wires" width="{WIDTH}" height="{self.height}"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
            f'<path d="M0 1L10 5L0 9z"/></marker></defs>{"".join(self.shapes)}{"".join(self.wires)}</svg>')
        return f'<!doctype html><meta charset="utf-8"><style>{STYLE}</style><div class="sheet" style="height:{self.height}px">{wires}{"".join(self.parts)}</div>'


# 一次对话怎么走 ------------------------------------------------------------------
def flow(en):
    s = Sheet(en, 648, 'f1', ('一次对话的处理流程', 'How one message is handled'), ('实线每次都走，虚线用得上才走', 'Solid paths always run; dashed ones only when needed'), ('user', 'model', 'code', 'data', 'slip', 'ask'))
    s.panel('data', 176, 16, 464, 100, ('(b) 并行记忆', '(b) Memory, in parallel'))
    s.panel('model', 16, 130, 928, 286, ('(a) 回复主链路', '(a) Reply path'))
    s.panel('slip', 176, 442, 768, 108, ('(c) 办理链路', '(c) Action path'))
    s.box('model', 200, 40, 220, 64, ('记忆 Agent', 'Memory agent'), ('学偏好、更新画像', 'Preferences and profile'), 'mark')
    s.box('data', 462, 44, 162, 56, ('记忆与画像', 'Memory, profile'), picture='data')
    s.box('user', 28, 190, 120, 62, ('客户的话', 'Message'), picture='user')
    s.box('code', 176, 180, 156, 82, ('备好事实', 'Gather facts'), ('订单、单子、规则、相关商品', 'Orders, slips, rules, matching goods'), 'list')
    s.box('model', 368, 172, 192, 98, ('客服主管', 'Lead agent'), ('直接答复；需要时用工具或请专家，看到结果还能改主意', 'Answers; may use tools or experts and change course'), 'chip')
    s.box('code', 596, 180, 140, 82, ('核对数字', 'Check figures'), ('金额、期限、日期要有依据', 'Amounts and dates need a source'), 'hash')
    s.box('ok', 772, 180, 156, 82, ('回复', 'Reply'), ('正文、订单卡片、单子、引用', 'Text, order cards, slips, citations'), 'reply')
    for path in ('M148 221H176', 'M332 221H368', 'M560 221H596', 'M736 221H772'):
        s.wire(path)
    s.wire('M666 180V156H520V172', ask=True)
    s.note(593, 148, ('没有依据则重写一次', 'No source: rewrite once'))
    s.wire('M128 192V72H200')
    s.wire('M420 72H462')
    s.box('code', 252, 322, 186, 72, ('工具', 'Tools'), ('查资料、看商品、联网、出单子、撤单子', 'Search, browse, web, draft or withdraw a slip'), 'search')
    s.box('model', 472, 322, 186, 72, ('专家', 'Experts'), ('研究、售后、选购，可同时几位', 'Research, after-sales, shopping'), 'people', 'ask')
    s.box('model', 772, 322, 156, 72, ('会话标题', 'Chat title'), ('第 1、2 轮和每第 4 轮', 'Turns 1, 2, then every 4th'), 'tag', 'ask')
    s.wire('M424 270V296H345V322', both=True)
    s.wire('M504 270V296H565V322', ask=True, both=True)
    s.wire('M850 262V322', ask=True)
    s.note(850, 286, ('回复之后', 'after the reply'))
    s.box('model', 200, 470, 180, 68, ('核对员', 'Checker'), ('只看对话：客户真的要办吗', 'Does the customer want it done?'), 'shield', 'ask')
    s.box('slip', 420, 470, 136, 68, ('单子', 'Slip'), ('付款、退款、工单', 'Payment, refund, ticket'), 'slip')
    s.box('user', 592, 473, 136, 62, ('客户点按钮', 'Button click'), picture='click')
    s.box('data', 764, 470, 164, 68, ('业务库', 'Database'), ('事务内重查归属、金额、资格', 'Owner and amount rechecked'), 'data')
    s.wire('M290 394V470', ask=True)
    s.note(290, 421, ('要出单子时', 'before a slip'))
    for path in ('M380 504H420', 'M556 504H592', 'M728 504H764'):
        s.wire(path)
    return s


# 什么场景调几次模型 ----------------------------------------------------------------
def calls(en):
    s = Sheet(en, 440, 't1', ('各场景的模型调用次数', 'Model calls by situation'))
    columns = [(420, ('客服主管', 'Lead'), 'chip', 'model'), (530, ('记忆', 'Memory'), 'mark', 'data'), (640, ('核对员', 'Checker'), 'shield', 'slip'), (750, ('问候', 'Greeter'), 'home', 'user')]
    rows = [('reply', ('闲聊、查订单、问规则和商品', 'Chat, orders, rules, goods'), (1, 1, 0, 0), '2'),
        ('web', ('需要联网查', 'Needs a web search'), (2, 1, 0, 0), '3'),
        ('slip', ('付款、退款、取消未发货、工单', 'Pay, refund, cancel, ticket'), (1, 1, 'ask', 0), '3'),
        ('click', ('点单子上的按钮', 'Clicking a button'), (0, 0, 0, 0), '0'),
        ('next', ('点完接着办交代过的事', 'Follow-up after a click'), (1, 0, 0, 0), '1'),
        ('home', ('打开首页', 'Opening the home page'), (0, 0, 0, 1), '1'),
        ('again', ('首页换一批', 'Another batch on the home page'), (0, 0, 0, 0), '0')]
    s.put('rule', 32, 20, style='width:896px')
    s.put('cell head', 44, 31, s.say(('场景', 'Situation')))
    for x, name, picture, role in columns:
        s.put('cell head mid', x, 31, f'<span style="color:{ROLES[role][1]};display:flex">{icon(picture)}</span>{s.say(name)}', f'color:{ROLES[role][2]}')
    s.put('cell head mid', 864, 31, s.say(('合计', 'Total')))
    s.put('rule thin', 32, 62, style='width:896px')
    for n, (picture, name, marks, total) in enumerate(rows):
        y = 74 + n * 36
        s.put('cell', 44, y, f'<span style="color:#66758A;display:flex">{icon(picture, 16)}</span>{s.say(name)}')
        for (x, _, _, role), mark in zip(columns, marks):
            if not mark:
                s.put('cell mid', x, y, '–', 'color:#B7C0CA')
            elif mark == 'ask':
                s.put('dot ask', x - 7, y + 3, style=paint(role))
            else:
                s.put('dot', x - (6 if mark == 1 else 15), y + 4, style=paint(role))
                if mark == 2:
                    s.put('dot', x + 3, y + 4, style=paint(role))
        s.put('cell head mid', 864, y, total)
        if n < len(rows) - 1:
            s.put('rule faint', 32, y + 28, style='width:896px')
    s.put('rule', 32, 322, style='width:896px')
    notes = [('实心圆：调用一次；虚线圆：只在出单子时调用；两个圆：主管先查后答。', 'Filled: one call. Dashed: only when a slip is prepared. Two: the lead looks up, then answers.'),
        ('另按需：会话标题在第 1、2 轮和每第 4 轮之后；每请一位专家另计；金额或日期没有依据时主管重写一次。', 'Also: a title after turns 1, 2 and every 4th; each expert asked; one rewrite when a figure has no source.'),
        ('换一批先用上次多挑的几件，用完才再调一次问候模型。', 'Another batch uses the spare picks first and calls the greeter again only when they run out.')]
    for n, text in enumerate(notes):
        s.put('note', 44, 334 + n * 20, s.say(text))
    return s


# 退款怎么分流 --------------------------------------------------------------------
def refund(en):
    s = Sheet(en, 652, 'f2', ('退款分流', 'Refund routing'), ('能申请指本人订单、已付款、有余额、没退过，且未发货或已签收', 'Eligible: own order, paid, not refunded yet, and either unshipped or delivered'), ('user', 'code', 'slip', 'ok'))
    s.box('user', 70, 20, 200, 50, ('想退款或取消订单', 'Wants a refund'), picture='user')
    s.diamond(170, 142, 200, 84, ('能申请？', 'Eligible?'))
    s.diamond(170, 272, 200, 84, ('已发货？', 'Shipped?'))
    s.diamond(170, 412, 292, 112, ('签收七日内且<br>无特别要求？', 'Within 7 days,<br>no special terms?'))
    s.box('no', 400, 116, 220, 52, ('说明原因', 'Explain why'), ('例如仍在运输中', 'e.g. still in transit'), 'info')
    s.box('ok', 400, 246, 220, 52, ('取消订单并直接退款', 'Cancel and refund'), ('不用审核', 'No review'), 'truck')
    s.box('ok', 400, 386, 220, 52, ('直接退款', 'Refund at once'), ('不用审核', 'No review'), 'back')
    s.box('slip', 400, 494, 220, 52, ('记录申请，等审核', 'Record for review'), ('此时尚未退款', 'Not refunded yet'), 'clock')
    s.wire('M170 70V100')
    s.wire('M270 142H400')
    s.note(308, 126, ('否', 'no'))
    s.wire('M170 184V230')
    s.note(170, 198, ('是', 'yes'))
    s.wire('M270 272H400')
    s.note(308, 256, ('否', 'no'))
    s.wire('M170 314V356')
    s.note(170, 326, ('是', 'yes'))
    s.wire('M316 412H400')
    s.note(358, 396, ('是', 'yes'))
    s.wire('M170 468V520H400')
    s.note(230, 504, ('否', 'no'))
    s.box('slip', 720, 246, 208, 60, ('出退款单', 'Refund slip'), ('写明金额和走哪条路', 'States amount and route'), 'slip')
    s.box('user', 744, 362, 160, 50, ('客户点按钮', 'Button click'), picture='click')
    s.box('code', 712, 468, 224, 74, ('事务内再核对', 'Rechecked'), ('单子过时则拒绝；重复点击只算一次', 'Outdated slips refused; repeats count once'), 'shield')
    for y in (272, 412, 520):
        s.wire(f'M620 {y}H668', head=False)
    s.wire('M668 520V272', head=False)
    s.wire('M668 276H720')
    s.wire('M824 306V362')
    s.wire('M824 412V468')
    return s


# 首页三件推荐怎么挑 ----------------------------------------------------------------
def picks(en):
    s = Sheet(en, 576, 'f3', ('首页问候与推荐', 'Greeting and picks on the home page'), ('模型负责写和挑，能不能推荐由程序决定', 'The model writes and chooses; code decides what may be shown'), ('model', 'code', 'data', 'ok', 'ask'))
    facts = [('clock', ('本机时间', 'Local time'), ('日期、钟点', 'Date and hour')), ('cloud', ('城市天气', 'Weather'), ('按客户所在城市', 'Customer’s city')),
        ('gift', ('节日与活动', 'Festivals'), ('随界面语言', 'By interface')), ('box', ('订单与画像', 'Orders, profile'), ('偏好、常买品类', 'Preferences, habits')), ('reply', ('最近对话', 'Recent chats'), ('两周内', 'Last two weeks'))]
    for i, (picture, name, text) in enumerate(facts):
        x = 32 + i * 182
        s.box('data', x, 20, 168, 58, name, text, picture)
        s.wire(f'M{x + 84} 78V104H480', head=False)
    s.wire('M480 104V128')
    s.box('code', 220, 128, 520, 66, ('每条事实各检索一次候选', 'One candidate search per fact'), ('去掉买过的、近期买过的品类、缺货停售；注明他已有的同类', 'Drops owned goods, recent categories and unavailable items; notes what is owned'), 'search')
    s.box('model', 220, 226, 520, 66, ('问候 Agent（一次调用）', 'Greeter (a single call)'), ('写一句问候，从几十件候选里挑最多六件并写理由', 'Writes a greeting and picks up to six of a few dozen, with reasons'), 'chip')
    s.box('code', 220, 324, 520, 54, ('逐件核对', 'Check each pick'), ('编号在候选里、依据对得上、品类不重复', 'Real candidate, matching fact, one per category'), 'shield')
    s.box('ok', 340, 410, 280, 58, ('首页展示三件', 'Three on the home page'), ('开始聊天后缩成第一条消息', 'Folds into the first message'), 'home')
    s.box('code', 732, 410, 196, 58, ('换一批', 'Another batch'), ('先用多挑的，用完才再调模型', 'Spares first, then a new call'), 'again', 'ask')
    for path in ('M480 194V226', 'M480 292V324', 'M480 378V410'):
        s.wire(path)
    s.wire('M620 439H732', ask=True)
    return s


# 记忆与画像 ----------------------------------------------------------------------
def memory(en):
    s = Sheet(en, 482, 'f4', ('三种记忆与人物画像', 'Three kinds of memory and the profile'), ('意思由记忆 Agent 判断；次数、期限和冲突由程序处理', 'The agent reads meaning; code counts, expires and resolves conflicts'), ('user', 'model', 'data'))
    s.box('user', 32, 31, 150, 54, ('客户说的话', 'What is said'), picture='user')
    s.box('model', 236, 24, 224, 68, ('记忆 Agent', 'Memory agent'), ('只认原话里有依据的内容', 'Keeps only what the words support'), 'chip')
    s.wire('M182 58H236')
    s.box('data', 32, 190, 186, 122, ('短期记忆', 'Short term'), ('只这一次的要求；不满三次的习惯（60 天内累计）', 'This-session requests; habits seen under three times in 60 days'), 'clock')
    s.box('ok', 298, 190, 186, 122, ('长期记忆', 'Long term'), ('以后每次都照做，查询、办事、闲聊和首页问候都算', 'Followed every time, including the home greeting'), 'mark')
    s.box('code', 520, 190, 186, 122, ('上下文', 'Context'), ('本次会话的订单、办过的事和最近几轮，可清空', 'This session’s orders, actions and recent turns; can be cleared'), 'reply')
    s.box('slip', 742, 190, 186, 122, ('人物画像', 'Profile'), ('11 个方面；只在推荐和首页问候时参考；另存一库', '11 traits; used for picks and greetings only; stored apart'), 'people')
    s.wire('M290 92V138H125V190')
    s.note(200, 130, ('随口提到', 'mentioned'))
    s.wire('M391 92V190')
    s.note(391, 148, ('明说“记住”', '“remember this”'))
    s.wire('M460 58H835V190')
    s.note(700, 50, ('亲口说的本人情况', 'facts about the speaker'))
    s.wire('M218 251H298')
    s.note(258, 233, ('满三次', '3 times'))
    s.box('no', 32, 336, 896, 36, text=('不记电话、住址、证件、收入、健康和信仰；姓名不发给模型，也不进搜索词。记忆和画像都能查看、修改、撤销。',
        'Never kept: phone, address, ID, income, health, beliefs. Names never reach the model or searches. All can be viewed, edited and undone.'), cls='ask')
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
