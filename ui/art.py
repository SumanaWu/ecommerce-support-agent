"""界面用图：商品线描图标、条码、标识和服务台插图。全部为本项目手写 SVG，两种颜色由样式变量控制。"""
import re

# 线条用 currentColor，点缀色用 class="k"（填充）；画布统一 48×48。
_ICONS = {
    '无线耳机': '<path d="M10 28v-4a14 14 0 0 1 28 0v4"/><rect class="k" x="6" y="26" width="8" height="13" rx="3.5"/><rect class="k" x="34" y="26" width="8" height="13" rx="3.5"/>',
    '机械键盘': '<rect x="4" y="14" width="40" height="21" rx="3"/><path d="M9.5 20h3M16 20h3M22.500 20h3M29 20h3M35.500 20h3M9.500 25h3M16 25h3M22.500 25h3M29 25h3M35.500 25h3M9.500 30h3M35.500 30h3"/><rect class="k" x="16" y="28.500" width="16" height="3.200" rx="1"/>',
    'USB-C扩展坞': '<rect x="5" y="17" width="28" height="15" rx="3"/><path d="M33 24.500h4a5 5 0 0 1 5 5V40"/><rect class="k" x="10" y="22" width="7" height="5" rx="1"/><rect x="21" y="22" width="7" height="5" rx="2.500"/><path d="M12 36v2M26 36v2"/>',
    '升降桌': '<path d="M4 13h40v4H4zM12 17v21M36 17v21M7 40h10M31 40h10"/><path class="s" d="M24 22v14M20 26l4-4 4 4M20 32l4 4 4-4"/>',
    '台灯': '<path d="M13 41h18M22 41V31l-9-10 10-9"/><path class="k" d="M21 7l15 9-7 9-12-11z"/><path d="M36 28l3 4M30 31l1 5M40 22l4 1"/>',
    '蓝牙音箱': '<rect x="11" y="6" width="26" height="36" rx="6"/><circle class="k" cx="24" cy="29" r="7.500"/><circle cx="24" cy="29" r="2.500"/><circle cx="24" cy="14.500" r="3"/>',
    '笔记本支架': '<path d="M15 6h26l-5 17H10z"/><path d="M4 26h32"/><path class="k" d="M8 29.500h22l-3 4.500H14l12 6.500H6z"/>',
    '1080p摄像头': '<circle cx="24" cy="18" r="12"/><circle class="k" cx="24" cy="18" r="5.500"/><path d="M24 30v6M14 41c2-4 5-5 10-5s8 1 10 5zM32 11l1-1"/>',
    '人体工学鼠标': '<path d="M14 22c-1-9 4-15 11-15s12 6 12 16-4 18-12 18S9 36 11 30c1-3 3-4 3-8z"/><path d="M25 7v8M14 22c7 3 16 3 23 0"/><rect class="k" x="23" y="12" width="4" height="8" rx="2"/>',
    '降噪耳塞': '<path d="M12 20v16a3 3 0 0 0 6 0V24M36 20v16a3 3 0 0 1-6 0V24"/><circle class="k" cx="15" cy="16" r="7"/><circle class="k" cx="33" cy="16" r="7"/>',
    '电饭煲': '<path d="M6 21h36v11a8 8 0 0 1-8 8H14a8 8 0 0 1-8-8zM9 21c0-7 6-11 15-11s15 4 15 11M20 10c0-3 8-3 8 0"/><rect class="k" x="18" y="26" width="12" height="7" rx="2"/>',
    '电热水壶': '<path d="M14 16h18l3 25H11zM16 16c0-4 3-6 7-6s7 2 7 6M23 10V7"/><path d="M14 19l-6-2 4 9M33 19c7 0 8 4 8 9s-3 8-7 8"/><path class="k" d="M12.700 29h20.600l1 9.500H11.700z"/>',
    '空气炸锅': '<path d="M10 14a8 8 0 0 1 8-8h12a8 8 0 0 1 8 8v22a5 5 0 0 1-5 5H15a5 5 0 0 1-5-5zM10 24h28"/><circle cx="24" cy="15" r="4"/><path d="M24 11v4"/><rect class="k" x="18" y="29" width="12" height="6" rx="3"/>',
    '吸尘器': '<path d="M36 5L23 30M33 5h6"/><path d="M26 12l7 4-5 10-7-4z"/><path class="k" d="M8 41c0-6 3-10 9-11h7l2 11z"/><path d="M8 41h20"/>',
    '空气净化器': '<rect x="12" y="5" width="24" height="37" rx="5"/><path d="M17 27h14M17 32h14M17 37h14"/><circle class="k" cx="24" cy="15" r="5"/><path d="M41 10c2 2 2 5 0 7M7 10c-2 2-2 5 0 7"/>',
    '保温杯': '<rect class="k" x="16" y="5" width="16" height="8" rx="2"/><path d="M14 13h20v26a3 3 0 0 1-3 3H17a3 3 0 0 1-3-3zM14 21h20M19 27v8"/>',
    '运动背包': '<path d="M11 21a13 13 0 0 1 26 0v18a3 3 0 0 1-3 3H14a3 3 0 0 1-3-3zM19 9V7a5 5 0 0 1 10 0v2M17 20h14"/><rect class="k" x="16" y="27" width="16" height="10" rx="2"/><path d="M11 27H7v9h4M37 27h4v9h-4"/>',
    '瑜伽垫': '<path d="M16 37h27v4H16"/><circle cx="16" cy="29" r="12"/><path class="s" d="M16 35a6 6 0 1 1 5-9M16 29h1"/><circle class="k" cx="16" cy="29" r="2.500"/><path d="M16 17h14c6 0 9 4 10 9"/>',
    '旅行箱': '<rect x="10" y="15" width="28" height="24" rx="3"/><path d="M18 15V6h12v9M16 39v3M32 39v3M16 21v12M32 21v12"/><rect class="k" x="21" y="15" width="6" height="24"/>',
    '棉质床单': '<path d="M7 12h31a4 4 0 0 1 0 8H7zM7 28h31a4 4 0 0 1 0 8H7z"/><path class="k" d="M41 20H11a4 4 0 0 0 0 8h30z"/><path d="M13 16h12M13 32h12"/>',
    '阅读灯': '<path d="M4 39c7-4 13-4 20 0 7-4 13-4 20 0V23c-7-4-13-4-20 0-7-4-13-4-20 0zM24 23v16"/><path d="M24 23c0-9 1-13 6-14"/><path class="k" d="M29 4l11 3-3 8-9-3z"/>',
    '手工具套装': '<path d="M5 19h38v21H5zM17 19v-6a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v6M5 27h14M29 27h14"/><rect class="k" x="19" y="23" width="10" height="8" rx="1.500"/>',
    '宠物食盆': '<path d="M6 25h36l-4 14H10z"/><circle class="k" cx="16" cy="20" r="3.500"/><circle class="k" cx="24" cy="17" r="3.500"/><circle class="k" cx="32" cy="20" r="3.500"/><path d="M20 32h8"/>',
    '绘画套装': '<path d="M22 7c11 0 20 6 20 15 0 6-5 7-10 7-4 0-5 3-3 6s0 6-5 6C13 41 5 34 5 24S11 7 22 7z"/><circle class="k" cx="14" cy="21" r="3"/><circle class="k" cx="22" cy="14.500" r="3"/><circle class="k" cx="32" cy="18" r="3"/><circle cx="15" cy="30" r="3"/>',
    '园艺花盆': '<path d="M10 25h28v5H10zM13 30h22l-3 12H16z"/><path class="k" d="M24 25c0-9 4-15 13-16 0 9-4 15-13 16z"/><path class="k" d="M24 25c0-6-4-11-11-11 0 7 4 11 11 11z"/>',
}
_BOX = '<path d="M6 15l18-9 18 9v19l-18 9-18-9zM6 15l18 9 18-9M24 24v19"/><path class="k" d="M15 10.500l18 9v7l-4-2v-3L11 12.500z"/>'
# 首页六组示例的图标，与商品图标同一画风。
_TOPICS = {
    'parcel': '<path d="M4 14h23v20H4zM27 20h9l8 8v6H27z"/><path d="M4 21h8M4 27h5"/><circle class="k" cx="13" cy="36" r="4"/><circle class="k" cx="35" cy="36" r="4"/>',
    'book': '<path d="M24 12c-5-4-12-5-19-4v29c7-1 14 0 19 4 5-4 12-5 19-4V8c-7-1-14 0-19 4zM24 12v29"/><path class="k" d="M31 8.500v14l3.500-3.500 3.500 3.500V8z"/><path d="M10 16h8M10 22h8"/>',
    'advice': '<path d="M6 9h26v19H18l-7 7v-7H6z"/><path d="M12 16h14M12 21h8"/><path class="k" d="M37 17h6v18h-4v6l-7-6H20l4-4h13z"/>',
    'slip': '<path d="M10 6l4 3 4-3 4 3 4-3 4 3 4-3v35H10z"/><path d="M16 17h12M16 23h8"/><circle class="k" cx="33" cy="33" r="8"/><path d="M29.500 33l2.500 2.500 4.500-5"/>',
    'web': '<circle cx="21" cy="21" r="15"/><path d="M6 21h30M21 6c-9 9-9 21 0 30M21 6c9 9 9 21 0 30"/><path class="k" d="M33 30l11 11-3 3-11-11z"/>',
    'habit': '<path d="M9 7h24v34H9z"/><path d="M15 17h12M15 24h12M15 31h7"/><path class="k" d="M29 7h9v15l-4.500-4-4.500 4z"/>',
}
# 订单里的英文商品名对应到品类图标。
_ITEMS = [('降噪耳塞', r'earbuds?|耳塞'), ('无线耳机', r'headphones?|headsets?|耳机'), ('机械键盘', r'keyboards?|键盘'), ('人体工学鼠标', r'mouse|鼠标'), ('1080p摄像头', r'webcam|camera|摄像头'),
    ('蓝牙音箱', r'speaker|音箱'), ('USB-C扩展坞', r'\bhub\b|dock|扩展坞'), ('升降桌', r'desk(?!\s*lamp)|升降桌'), ('台灯', r'lamp|台灯'), ('笔记本支架', r'stand|支架')]


def _clean(markup):
    return re.sub(r'(\.\d)00\b', r'\1', markup)


ICONS = {name: _clean(body) for name, body in (_ICONS | _TOPICS).items()}


def category_of(item):
    return next((name for name, pattern in _ITEMS if re.search(pattern, item or '', re.I)), item if item in ICONS else '')


def icon(item, size=40):
    """按品类或商品名取图标；没有对应图标时用包裹。"""
    return f'<svg class="icon" viewBox="0 0 48 48" width="{size}" height="{size}" aria-hidden="true">{ICONS.get(category_of(item), _BOX)}</svg>'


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


LOGO = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 34" width="34" height="34"><path d="M3 9.500L17 3l14 6.500v15L17 31 3 24.500z" fill="#fff"/><path d="M3 9.500L17 16l14-6.500M17 16v15" fill="none" stroke="#0F5C4A" stroke-width="1.800"/><path d="M10 6.200l14 6.500v6l-3.500-1.700v-2.600L6.500 7.800z" fill="#E8622C"/></svg>'''


def _parcel(x, y, w, h, tone, label=True):
    """插图里的一只箱子：封箱带居中，右下角贴运单。"""
    tape = f'<rect x="{x + w / 2 - 7}" y="{y}" width="14" height="{min(18, h / 3)}" class="tape"/>'
    slip = (f'<g transform="translate({x + w - 40} {y + h - 27})"><rect width="31" height="19" fill="#fff"/><path d="M4 5h14M4 9h9" class="fine"/>'
        '<path d="M4 13v3M6.500 13v3M8 13v3M11 13v3M13.500 13v3M15 13v3M18 13v3M20 13v3M23.500 13v3M26 13v3" class="fine"/></g>') if label else ''
    return f'<g class="parcel"><rect x="{x}" y="{y}" width="{w}" height="{h}" class="{tone}"/>{tape}{slip}</g>'


def counter():
    """空会话插图：货架、包裹、台铃和正在出单的小票机。"""
    shelf = ''.join(f'<path d="M{x} 24v112" class="line"/>' for x in (40, 128, 216, 304)) + '<path d="M40 24h264M40 80h264M40 136h264" class="line"/>'
    stock = (_parcel(52, 44, 46, 36, 'pale', False) + _parcel(140, 52, 36, 28, 'kraft', False) + _parcel(180, 58, 26, 22, 'pale', False) + _parcel(228, 36, 60, 44, 'pine', False)
        + _parcel(54, 106, 30, 30, 'kraft', False) + _parcel(88, 112, 30, 24, 'pine', False) + _parcel(146, 98, 56, 38, 'pale', False) + _parcel(230, 110, 34, 26, 'kraft', False))
    front = _parcel(372, 92, 118, 84, 'kraft') + _parcel(392, 44, 74, 48, 'pale') + _parcel(500, 122, 78, 54, 'pine')
    bell = '<g class="bell"><path d="M622 170a22 22 0 0 1 44 0z" class="accent"/><path d="M616 170h56v6h-56z" class="solid"/><path d="M644 148v-6" class="line"/><circle cx="644" cy="140" r="3.500" class="solid"/></g>'
    printer = ('<g><rect x="716" y="128" width="104" height="48" rx="4" class="solid"/><rect x="728" y="122" width="80" height="8" class="slot"/><circle cx="804" cy="160" r="4" class="accent"/><path d="M730 160h34" class="light"/>'
        '<g class="receipt"><path d="M738 126V46l6 5 6-5 6 5 6-5 6 5 6-5 6 5 6-5 6 5 6-5v80z" fill="#fff" class="edge"/><path d="M748 66h32M748 76h44M748 86h24M784 86h8" class="fine"/>'
        '<path d="M748 98v14M751 98v14M754 98v14M759 98v14M762 98v14M767 98v14M770 98v14M775 98v14M779 98v14M782 98v14M787 98v14M791 98v14" class="fine"/></g></g>')
    desk = '<rect x="0" y="176" width="880" height="12" class="solid"/><path d="M0 188h880v32H0z" class="front"/><path d="M110 188v32M330 188v32M550 188v32M770 188v32" class="seam"/>'
    return f'<svg class="counter" viewBox="0 0 880 220" role="img" aria-label="服务台与包裹">{shelf}{stock}{front}{bell}{printer}{desk}</svg>'
