"""界面用图：商品线描图标、条码、标识、人物头像和传送带插图。全部为本项目手写 SVG，颜色由样式变量控制。"""
from pathlib import Path

# 线条用 currentColor，点缀色用 class="k"（填充）；画布统一 48×48。
_ICONS = {
    '无线耳机': '<path d="M10 28v-4a14 14 0 0 1 28 0v4"/><rect class="k" x="6" y="26" width="8" height="13" rx="3.5"/><rect class="k" x="34" y="26" width="8" height="13" rx="3.5"/>',
    '机械键盘': '<rect x="4" y="14" width="40" height="21" rx="3"/><path d="M9.5 20h3M16 20h3M22.5 20h3M29 20h3M35.5 20h3M9.5 25h3M16 25h3M22.5 25h3M29 25h3M35.5 25h3M9.5 30h3M35.5 30h3"/><rect class="k" x="16" y="28.5" width="16" height="3.2" rx="1"/>',
    'USB-C扩展坞': '<rect x="5" y="17" width="28" height="15" rx="3"/><path d="M33 24.5h4a5 5 0 0 1 5 5V40"/><rect class="k" x="10" y="22" width="7" height="5" rx="1"/><rect x="21" y="22" width="7" height="5" rx="2.5"/><path d="M12 36v2M26 36v2"/>',
    '升降桌': '<path d="M4 13h40v4H4zM12 17v21M36 17v21M7 40h10M31 40h10"/><path class="s" d="M24 22v14M20 26l4-4 4 4M20 32l4 4 4-4"/>',
    '台灯': '<path d="M13 41h18M22 41V31l-9-10 10-9"/><path class="k" d="M21 7l15 9-7 9-12-11z"/><path d="M36 28l3 4M30 31l1 5M40 22l4 1"/>',
    '蓝牙音箱': '<rect x="11" y="6" width="26" height="36" rx="6"/><circle class="k" cx="24" cy="29" r="7.5"/><circle cx="24" cy="29" r="2.5"/><circle cx="24" cy="14.5" r="3"/>',
    '笔记本支架': '<path d="M15 6h26l-5 17H10z"/><path d="M4 26h32"/><path class="k" d="M8 29.5h22l-3 4.5H14l12 6.5H6z"/>',
    '1080p摄像头': '<circle cx="24" cy="18" r="12"/><circle class="k" cx="24" cy="18" r="5.5"/><path d="M24 30v6M14 41c2-4 5-5 10-5s8 1 10 5zM32 11l1-1"/>',
    '人体工学鼠标': '<path d="M14 22c-1-9 4-15 11-15s12 6 12 16-4 18-12 18S9 36 11 30c1-3 3-4 3-8z"/><path d="M25 7v8M14 22c7 3 16 3 23 0"/><rect class="k" x="23" y="12" width="4" height="8" rx="2"/>',
    '降噪耳塞': '<path d="M12 20v16a3 3 0 0 0 6 0V24M36 20v16a3 3 0 0 1-6 0V24"/><circle class="k" cx="15" cy="16" r="7"/><circle class="k" cx="33" cy="16" r="7"/>',
    '电饭煲': '<path d="M6 21h36v11a8 8 0 0 1-8 8H14a8 8 0 0 1-8-8zM9 21c0-7 6-11 15-11s15 4 15 11M20 10c0-3 8-3 8 0"/><rect class="k" x="18" y="26" width="12" height="7" rx="2"/>',
    '电热水壶': '<path d="M14 16h18l3 25H11zM16 16c0-4 3-6 7-6s7 2 7 6M23 10V7"/><path d="M14 19l-6-2 4 9M33 19c7 0 8 4 8 9s-3 8-7 8"/><path class="k" d="M12.7 29h20.6l1 9.5H11.7z"/>',
    '空气炸锅': '<path d="M10 14a8 8 0 0 1 8-8h12a8 8 0 0 1 8 8v22a5 5 0 0 1-5 5H15a5 5 0 0 1-5-5zM10 24h28"/><circle cx="24" cy="15" r="4"/><path d="M24 11v4"/><rect class="k" x="18" y="29" width="12" height="6" rx="3"/>',
    '吸尘器': '<path d="M36 5L23 30M33 5h6"/><path d="M26 12l7 4-5 10-7-4z"/><path class="k" d="M8 41c0-6 3-10 9-11h7l2 11z"/><path d="M8 41h20"/>',
    '空气净化器': '<rect x="12" y="5" width="24" height="37" rx="5"/><path d="M17 27h14M17 32h14M17 37h14"/><circle class="k" cx="24" cy="15" r="5"/><path d="M41 10c2 2 2 5 0 7M7 10c-2 2-2 5 0 7"/>',
    '保温杯': '<rect class="k" x="16" y="5" width="16" height="8" rx="2"/><path d="M14 13h20v26a3 3 0 0 1-3 3H17a3 3 0 0 1-3-3zM14 21h20M19 27v8"/>',
    '运动背包': '<path d="M11 21a13 13 0 0 1 26 0v18a3 3 0 0 1-3 3H14a3 3 0 0 1-3-3zM19 9V7a5 5 0 0 1 10 0v2M17 20h14"/><rect class="k" x="16" y="27" width="16" height="10" rx="2"/><path d="M11 27H7v9h4M37 27h4v9h-4"/>',
    '瑜伽垫': '<path d="M16 37h27v4H16"/><circle cx="16" cy="29" r="12"/><path class="s" d="M16 35a6 6 0 1 1 5-9M16 29h1"/><circle class="k" cx="16" cy="29" r="2.5"/><path d="M16 17h14c6 0 9 4 10 9"/>',
    '旅行箱': '<rect x="10" y="15" width="28" height="24" rx="3"/><path d="M18 15V6h12v9M16 39v3M32 39v3M16 21v12M32 21v12"/><rect class="k" x="21" y="15" width="6" height="24"/>',
    '棉质床单': '<path d="M7 12h31a4 4 0 0 1 0 8H7zM7 28h31a4 4 0 0 1 0 8H7z"/><path class="k" d="M41 20H11a4 4 0 0 0 0 8h30z"/><path d="M13 16h12M13 32h12"/>',
    '阅读灯': '<path d="M4 39c7-4 13-4 20 0 7-4 13-4 20 0V23c-7-4-13-4-20 0-7-4-13-4-20 0zM24 23v16"/><path d="M24 23c0-9 1-13 6-14"/><path class="k" d="M29 4l11 3-3 8-9-3z"/>',
    '手工具套装': '<path d="M5 19h38v21H5zM17 19v-6a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v6M5 27h14M29 27h14"/><rect class="k" x="19" y="23" width="10" height="8" rx="1.5"/>',
    '宠物食盆': '<path d="M6 25h36l-4 14H10z"/><circle class="k" cx="16" cy="20" r="3.5"/><circle class="k" cx="24" cy="17" r="3.5"/><circle class="k" cx="32" cy="20" r="3.5"/><path d="M20 32h8"/>',
    '绘画套装': '<path d="M22 7c11 0 20 6 20 15 0 6-5 7-10 7-4 0-5 3-3 6s0 6-5 6C13 41 5 34 5 24S11 7 22 7z"/><circle class="k" cx="14" cy="21" r="3"/><circle class="k" cx="22" cy="14.5" r="3"/><circle class="k" cx="32" cy="18" r="3"/><circle cx="15" cy="30" r="3"/>',
    '园艺花盆': '<path d="M10 25h28v5H10zM13 30h22l-3 12H16z"/><path class="k" d="M24 25c0-9 4-15 13-16 0 9-4 15-13 16z"/><path class="k" d="M24 25c0-6-4-11-11-11 0 7 4 11 11 11z"/>',
}
_BOX = '<path d="M6 15l18-9 18 9v19l-18 9-18-9zM6 15l18 9 18-9M24 24v19"/><path class="k" d="M15 10.5l18 9v7l-4-2v-3L11 12.5z"/>'
# 首页六组示例的图标，与商品图标同一画风。
_TOPICS = {
    'parcel': '<path d="M4 14h23v20H4zM27 20h9l8 8v6H27z"/><path d="M4 21h8M4 27h5"/><circle class="k" cx="13" cy="36" r="4"/><circle class="k" cx="35" cy="36" r="4"/>',
    'book': '<path d="M24 12c-5-4-12-5-19-4v29c7-1 14 0 19 4 5-4 12-5 19-4V8c-7-1-14 0-19 4zM24 12v29"/><path class="k" d="M31 8.5v14l3.5-3.5 3.5 3.5V8z"/><path d="M10 16h8M10 22h8"/>',
    'advice': '<path d="M6 9h26v19H18l-7 7v-7H6z"/><path d="M12 16h14M12 21h8"/><path class="k" d="M37 17h6v18h-4v6l-7-6H20l4-4h13z"/>',
    'slip': '<path d="M10 6l4 3 4-3 4 3 4-3 4 3 4-3v35H10z"/><path d="M16 17h12M16 23h8"/><circle class="k" cx="33" cy="33" r="8"/><path d="M29.5 33l2.5 2.5 4.5-5"/>',
    'web': '<circle cx="21" cy="21" r="15"/><path d="M6 21h30M21 6c-9 9-9 21 0 30M21 6c9 9 9 21 0 30"/><path class="k" d="M33 30l11 11-3 3-11-11z"/>',
    'habit': '<path d="M9 7h24v34H9z"/><path d="M15 17h12M15 24h12M15 31h7"/><path class="k" d="M29 7h9v15l-4.5-4-4.5 4z"/>',
}
# 人物画像各个方面的图标。
_PERSON = {
    'gender': '<circle cx="24" cy="16" r="9"/><path d="M8 42c0-9 7-14 16-14s16 5 16 14z"/><circle class="k" cx="24" cy="36" r="2.5"/>',
    'age': '<path d="M7 26h34v15H7zM7 33c4 4 7 4 11 0 4 4 8 4 12 0 4 4 7 4 11 0M24 26v-9"/><path class="k" d="M24 5c4 5 4 9 0 10-4-1-4-5 0-10z"/>',
    'region': '<path d="M24 43C14 32 9 26 9 19a15 15 0 0 1 30 0c0 7-5 13-15 24z"/><circle class="k" cx="24" cy="19" r="5.5"/>',
    'identity': '<path d="M5 12h38v27H5z"/><circle cx="16" cy="22" r="4"/><path d="M9 33c1-4 3-5 7-5s6 1 7 5M29 28h9M29 33h6"/><path class="k" d="M29 18h9v4h-9z"/>',
    'family': '<circle cx="15" cy="15" r="7"/><circle cx="34" cy="19" r="5.5"/><path d="M3 40c0-9 5-13 12-13s12 4 12 13zM31 30c8-2 14 2 14 10H33"/><circle class="k" cx="15" cy="35" r="2.5"/>',
    'home': '<path d="M5 23L24 7l19 16M10 19v22h28V19"/><path class="k" d="M20 28h8v13h-8z"/>',
    'scene': '<circle cx="24" cy="24" r="17"/><path d="M24 13v11l8 5"/><circle class="k" cx="24" cy="24" r="3"/>',
    'interests': '<path d="M24 41C11 32 5 25 5 17a9.5 9.5 0 0 1 19-3 9.5 9.5 0 0 1 19 3c0 8-6 15-19 24z"/><circle class="k" cx="33" cy="17" r="3"/>',
    'spending': '<path d="M6 14h32a4 4 0 0 1 4 4v19a4 4 0 0 1-4 4H10a4 4 0 0 1-4-4zM6 14l25-7v7"/><path class="k" d="M31 24h13v8H31a4 4 0 0 1 0-8z"/>',
    'priority': '<path d="M24 5l6 12 13 2-9.5 9 2 13L24 35l-11.5 6 2-13L5 19l13-2z"/><circle class="k" cx="24" cy="25" r="4"/>',
    'decision': '<path d="M24 7v34M14 41h20M8 14h32M8 14L3 27h11zM40 14l-6 13h11z"/><path class="k" d="M3 27h11c0 7-11 7-11 0zM34 27h11c0 7-11 7-11 0z"/>',
}
ICONS = _ICONS | _TOPICS | _PERSON


def icon(name, size=40):
    """按品类取图标；没有画过的品类用包裹。"""
    return f'<svg class="icon" viewBox="0 0 48 48" width="{size}" height="{size}" aria-hidden="true">{ICONS.get(name, _BOX)}</svg>'


def barcode(number, height=26):
    """由编号确定的条码纹样，仅作识别用的图案。"""
    bars, x = [], 0
    for index, char in enumerate(f'*{number}*'):
        code = (ord(char) * 37 + index * 11) % 128
        for bit in range(7):
            width = 2.2 if code >> bit & 1 else 1.1
            if bit % 2 == 0:
                bars.append(f'<rect x="{x:.1f}" y="0" width="{width}" height="{height}"/>')
            x += width
        x += 1.1
    return f'<svg class="barcode" viewBox="0 0 {x:.1f} {height}" width="{x:.0f}" height="{height}" preserveAspectRatio="none" aria-hidden="true">{"".join(bars)}</svg>'


AVATARS = {name: str(Path(__file__).with_name(f'avatar_{name}.svg')) for name in ('user', 'helper')}
LOGO = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 34" width="34" height="34"><path d="M3 9.5L17 3l14 6.5v15L17 31 3 24.5z" fill="#CFE2D4"/><path d="M3 9.5L17 16l14-6.5M17 16v15" fill="none" stroke="#2C7257" stroke-width="1.8"/><path d="M10 6.2l14 6.5v6l-3.5-1.7v-2.6L6.5 7.8z" fill="#F79F68"/></svg>'''


def _parcel(x, y, w, h, tone, picture=''):
    """传送带上的一只包裹：封箱带居中，正面印着里面的商品。"""
    size = min(w, h) * .62
    mark = f'<svg class="icon" x="{x + (w - size) / 2:.1f}" y="{y + h - size - 5:.1f}" width="{size:.1f}" height="{size:.1f}" viewBox="0 0 48 48">{ICONS[picture]}</svg>' if picture else ''
    return f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" class="{tone}"/><rect x="{x + w / 2 - 6}" y="{y}" width="12" height="{h * .2:.1f}" class="tape"/>{mark}</g>'


def belt(label):
    """空会话插图：一条一直在走的传送带。两组相同的包裹首尾相接，循环时看不出接缝。"""
    loads = [('无线耳机', 78, 62, 'kraft'), ('台灯', 58, 72, 'pale'), ('蓝牙音箱', 66, 56, 'sage'), ('旅行箱', 84, 78, 'kraft'), ('保温杯', 52, 64, 'fog'), ('机械键盘', 96, 54, 'pale'), ('园艺花盆', 60, 66, 'sage'), ('宠物食盆', 74, 52, 'kraft')]
    group, x = '', 20
    for name, w, h, tone in loads:
        group += _parcel(x, 116 - h, w, h, tone, name)
        x += w + 62
    rollers = ''.join(f'<g transform="translate({cx} 131)"><g class="roller"><circle r="8" class="wheel"/><path d="M-4.5 0h9M0-4.5v9" class="spoke"/></g></g>' for cx in range(24, 1000, 56))
    gate = '<g class="gate"><path d="M468 116V34a12 12 0 0 1 12-12h48a12 12 0 0 1 12 12v82" class="frame"/><rect x="484" y="12" width="40" height="18" rx="5" class="head"/><circle cx="504" cy="21" r="3.6" class="lamp"/><path d="M490 32h28l16 84h-60z" class="beam"/></g>'
    return (f'<svg class="belt" viewBox="0 0 1000 150" role="img" aria-label="{label}" style="--run:{x}"><g class="moving">{group}<g transform="translate({x} 0)">{group}</g></g>{gate}'
        f'<path d="M0 118h1000" class="top"/><path d="M0 144h1000" class="top"/>{rollers}</svg>')
