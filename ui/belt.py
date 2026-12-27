"""首页的传送带插图：包裹一直在走，按天气戴帽撑伞，按节日换一身打扮。全部手写 SVG，颜色由样式变量控制。

一套节日打扮只有三处：TOP 是包裹头上的小物，GATE 是扫描门上的挂饰，SKY 是天上的动静（FRONT 画在包裹前面）。
坐标约定：TOP 的原点在包裹顶边正中，向上为负；其余画在 1000×152 的整幅画布上，扫描门正中是 x=504。
名字和 src/dates/festivals.csv 的“装扮”一列对应，新增节日在两处各加一项。
"""
from math import cos, pi, sin
from random import Random

from ui.goods import GOODS

RED, GOLD, LEAF, DEEP, SAGE, PAPER, LINE, PEACH, BLUE, RUST = (f'var(--{n})' for n in ('festive', 'gold', 'leaf', 'leaf-deep', 'sage', 'paper', 'line', 'peach', 'blue', 'rust'))
MIDDLE, WIDTH, FLOOR = 504, 1000, 122


def shape(d, fill, extra=''):
    return f'<path d="{d}" fill="{fill}" {extra}/>'


def line(d, color, width=2):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'


def dot(x, y, rx, fill, ry=None, extra=''):
    return f'<ellipse cx="{x:g}" cy="{y:g}" rx="{rx}" ry="{ry or rx}" fill="{fill}" {extra}/>'


def both(part):
    """左右对称的两半。"""
    return part + f'<g transform="scale(-1 1)">{part}</g>'


def around(count, draw, start=0):
    """绕一圈画 count 份，draw 收到角度。"""
    return ''.join(draw(start + 360 * i / count) for i in range(count))


def swing(x, y, part):
    return f'<g class="swing" style="transform-origin:{x}px {y}px">{part}</g>'


def edge(color=LINE, width=1.4):
    return f'stroke="{color}" stroke-width="{width}"'


HEART = 'M0 {0}C-{1} {2}-{1}-{3}-{4}-{3}-{5}-{3} 0-{6} 0-{6} 0-{6} {5}-{3} {4}-{3} {1}-{3} {1} {2} 0 {0}z'


def heart(size, fill):
    n = [round(size * k, 1) for k in (1, 1.25, .15, .85, .62, .25, .45)]
    return shape(HEART.format(*n), fill)


def flower(x, y, petals, size, fill, middle):
    return around(petals, lambda a: dot(x, y - size, size * .55, fill, size, f'transform="rotate({a:g} {x} {y})"')) + dot(x, y, size * .55, middle)


# 包裹头上的小物 --------------------------------------------------------------
TOP = {
    'newyear': shape('M-14 1L0-31 14 1z', GOLD) + shape('M-10.5-7L5.5-18.5 8.500-12-6 1h-8z', RED) + dot(0, -32, 4.6, PAPER, extra=edge(RED, 1.5)),
    'spring': both(line('M7-3C8-19 25-22 27-11 28-4 19-2 18.5-8', GOLD, 6.5) + shape('M16 1c5-5 12-5 16-1-4 5-11 6-16 1z', PAPER, edge(GOLD, 1.2))) + both(shape('M0-4C5-12 13-12 12-5 12 1 5 1 0-4z', RED) + line('M1-3l5 9', RED, 2.6)) + dot(0, -4, 3, GOLD),
    'lantern': dot(-9, -13, 7, PAPER, extra=edge()) + dot(9, -13, 7, PAPER, extra=edge()) + dot(0, -17, 7.5, PAPER, extra=edge()) + shape('M-21-11H21C20-2 13 1 0 1S-20-2-21-11z', RED) + line('M-14-6q3.500 3 7 0t7 0 7 0 7 0', GOLD, 1.6),
    'qingming': dot(0, -11, 15, SAGE, 12) + dot(-5, -16, 4, PAPER, 2.4, 'opacity=".5"') + shape('M-22 1C-12-7 12-7 22 1z', LEAF),
    'labor': shape('M-17-4C-17-22-8-28 0-28S17-22 17-4z', GOLD) + shape('M-4-29h8V-5h-8z', PEACH) + f'<rect x="-22" y="-6" width="44" height="6.500" rx="3.200" fill="{GOLD}" {edge(PEACH, 1.2)}/>',
    'dragon': f'<path d="M0-26L19-2H-19z" fill="{SAGE}" stroke="{SAGE}" stroke-width="6" stroke-linejoin="round"/>' + line('M0-27L-8 0M0-27L10 0', LEAF, 1.8) + line('M-13-10H13M-16-5H16', GOLD, 2.4) + both(line('M0-10c4-7 10-6 9-2-1 3-6 3-9 2', GOLD, 2)),
    'qixi': both(shape('M3 0C2-9 7-17 15-17 21-17 24-13 24-10L30-8 23-6C21 0 12 2 3 0z', DEEP) + shape('M7-1C7-7 12-9 18-7 16-1 12 1 7-1z', PAPER) + dot(20, -12, 1.3, PAPER)) + heart(4.5, RED).replace('<path', '<path transform="translate(0 -23)"'),
    'moon': both(shape('M3 1C15-9 17-31 10-33 3-34 1-14 0 1z', PAPER, edge(LINE, 1.5)) + shape('M6-6C11-13 12-26 9.5-27.5 6-28 5-15 5-6z', 'var(--rose)')),
    'national': line('M0 0C-1-8-6-10-9-15M0 0c1-6 6-8 8-13', 'var(--muted)', 1.4) + dot(9, -23, 8, GOLD, 9.5) + dot(-10, -26, 9, RED, 10.5) + dot(-13, -30, 2.2, PAPER, 3.2, 'opacity=".55"') + dot(6.5, -27, 2, PAPER, 2.8, 'opacity=".6"'),
    'chongyang': flower(0, -12, 14, 11, GOLD, PEACH) + shape('M-15 1C-12-7-4-6 0 0 4-6 12-7 15 1z', LEAF),
    'valentine': line('M-17 1C-17-13 17-13 17 1', RED, 2.6) + ''.join(f'<g transform="translate({x} -17) rotate({x * 1.2:g})">{heart(8, RED)}</g>' for x in (-13, 13)),
    'patrick': shape('M-12-4L-14-28h28L12-4z', LEAF) + shape('M-12.500-11h25l-.6 7h-23.800z', DEEP) + dot(0, -3, 21, LEAF, 4) + f'<rect x="-4.500" y="-12" width="9" height="8" rx="1.200" fill="none" stroke="{GOLD}" stroke-width="2.200"/>',
    'easter': shape('M0-31C9-31 15-18 15-11 15-3 8 1 0 1S-15-3-15-11C-15-18-9-31 0-31z', 'var(--rose)') + line('M-13.500-14l4.500 4 4.500-4 4.500 4 4.500-4 4.500 4 4.500-4', PAPER, 2.4) + ''.join(dot(x, -21, 1.8, GOLD) for x in (-6, 0, 6)) + ''.join(dot(x, -5, 1.8, SAGE) for x in (-8, 0, 8)),
    'memorial': line('M-7 1V-32', 'var(--muted)', 2) + shape('M-6-32H17v15H-6z', PAPER, edge()) + ''.join(shape(f'M-6{y}H17v2.200H-6z', RED) for y in (-32, -27.7, -23.4, -19.2)) + shape('M-6-32H4v8.500H-6z', BLUE),
    'july4': shape('M-13-4L-15-29h30L13-4z', PAPER, edge()) + shape('M-15-29h6l1.5 25H-13zM-3-29h6v25h-6zM9-29h6l-2 25H7.5z', RED) + shape('M-14-13h28l-.8 9.500h-26.400z', BLUE) + dot(0, -3, 22, BLUE, 4) + shape('M0-13.5l1.5 3.200 3.500.4-2.600 2.300.7 3.500L0-5.900l-3.100 1.800.7-3.500L-5-9.900l3.500-.4z', PAPER),
    'halloween': shape('M-14-3C-9-13-9-24 5-34 8-31 4-27 7-23c3 6 5 13 8 20z', DEEP) + shape('M-12.5-8.5C-4-6 6-6 13-8.500l2 5.500h-29z', 'var(--peach-deep)') + dot(0, -3, 24, DEEP, 4.2) + '<rect x="-3.500" y="-9" width="7" height="6" rx="1.200" fill="none" stroke="var(--butter)" stroke-width="1.800"/>',
    'thanksgiving': '<g clip-path="url(#above)">' + ''.join(dot(0, -19, 7.6, c, 17, f'transform="rotate({a} 0 5)"') for a, c in ((-68, RED), (68, RED), (-34, GOLD), (34, GOLD), (0, PEACH))) + '</g>' + dot(0, -6, 8.5, RUST) + ''.join(dot(x, -8, 1.5, PAPER) + dot(x, -8, .8, 'var(--ink)') for x in (-3, 3)) + shape('M-3-5h6L0-.5z', GOLD) + shape('M1.5-2c3 1 3 6 .5 6s-2-4-.5-6z', RED),
    'christmas': shape('M-17-5C-15-20-7-32 5-33 18-33 26-23 27-10L20-9C19-17 15-20 11-19 15-14 17-9 17-5z', RED) + f'<rect x="-21" y="-8" width="42" height="8.500" rx="4.200" fill="{PAPER}" {edge(width=1)}/>' + dot(24, -7, 5, PAPER, extra=edge(width=1)),
}


# 扫描门上的挂饰 ---------------------------------------------------------------
def lamp(x, color, y=38):
    ribs = GOLD if color == RED else 'var(--butter)'
    return swing(x, y - 8, line(f'M{x} {y - 8}v5', DEEP, 1.6) + dot(x, y + 7, 11, color, 9.5) + f'<path d="M{x - 5} {y - 1.5}q-3 8.500 0 17M{x + 5} {y - 1.5}q3 8.500 0 17M{x} {y - 2}v18" fill="none" stroke="{ribs}" stroke-width="1.300"/><path d="M{x - 5} {y - 2.5}h10M{x - 5} {y + 16.5}h10" stroke="{GOLD}" stroke-width="2.600"/>' + line(f'M{x} {y + 18}v8M{x - 2.5} {y + 18}v6M{x + 2.5} {y + 18}v6', color, 1.4))


def lamps(color):
    return line('M470 30H456M538 30h14', LEAF, 3) + lamp(456, color) + lamp(552, color)


def twig(x, bends, leaf, base=90, tip=40):
    """一枝叶子：从 base 长到 tip，bends 是每根枝条往哪边弯。"""
    span = base - tip
    return ''.join(line(f'M{x} {base}Q{x + b * .6:g} {base - span * .48:g} {x + b} {tip}', LEAF, 1.6) + ''.join(leaf(x + b * (.55 + i * .13) + d * 4.2, base - span * (.36 + i * .18), d) for i in range(4) for d in (-1, 1)) for b in bends)


def mugwort(x):
    return twig(x, (-9, 5), lambda px, py, d: dot(px, py, 2.3, SAGE, 5.4, f'transform="rotate({d * 42} {px:g} {py:g})"')) + line(f'M{x - 4.5} 84h9', RED, 3.2)


def dogwood(x):
    return twig(x, (-10, 6), lambda px, py, d: dot(px, py, 2.9, RED) if d > 0 else dot(px, py, 2.2, SAGE, 5, f'transform="rotate(-42 {px:g} {py:g})"')) + line(f'M{x - 4.5} 84h9', GOLD, 3)


def willow(x, length, lean):
    leaves = ''.join(dot(x + lean * k / 6 + (3 if k % 2 else -3), 30 + length * k / 6, 1.7, SAGE, 4.6, f'transform="rotate({-28 if k % 2 else 28} {x + lean * k / 6 + (3 if k % 2 else -3):g} {30 + length * k / 6:g})"') for k in range(1, 7))
    return swing(x, 30, line(f'M{x} 30Q{x + lean * .2:g} {30 + length * .6:g} {x + lean} {30 + length}', LEAF, 1.5) + leaves)


def wheat(x, s):
    return line(f'M{x} 82Q{x + 3 * s} 60 {x + 7 * s} 42', GOLD, 2) + ''.join(dot(x + 7 * s + dx * s, 46 + i * 6, 2.7, GOLD, 4.4, f'transform="rotate({r * s} {x + 7 * s + dx * s} {46 + i * 6})"') for i in range(4) for dx, r in ((-4, -24), (3, 24)))


def ring(petal):
    return ''.join(petal(k, round(MIDDLE + 13 * cos(k * pi / 6), 1), round(51 + 13 * sin(k * pi / 6), 1)) for k in range(12))


FLAGS = ''.join(shape(f'M{456 + i * 14} {31 + 9 * (1 - ((i - 3.5) / 3.5) ** 2):.1f}h11l-5.500 13z', c) for i, c in enumerate((RED, GOLD, LEAF, BLUE, RED, GOLD, LEAF, BLUE)))
BULBS = ''.join(f'<circle class="bulb" style="--w:{-i * .4:g}s" cx="{x}" cy="{y}" r="3.400" fill="{c}"/>' for i, (x, y, c) in enumerate(((468, 46, RED), (468, 64, GOLD), (468, 82, BLUE), (468, 100, RED), (540, 46, GOLD), (540, 64, RED), (540, 82, GOLD), (540, 100, BLUE))))
GATE = {
    'newyear': swing(504, 30, line('M490 31v8M518 31v8', DEEP, 1.6) + f'<rect x="481" y="38" width="46" height="20" rx="5" fill="{RED}"/><text x="504" y="53" class="year">{{year}}</text>'),
    'spring': lamps(RED) + swing(504, 30, line('M504 30v6', GOLD, 1.6) + f'<rect x="492" y="39" width="24" height="24" rx="2" transform="rotate(45 504 51)" fill="{RED}"/><text x="504" y="57" class="luck">福</text>'),
    'lantern': lamps(GOLD) + lamp(504, RED, 40),
    'qingming': willow(474, 62, -7) + willow(486, 46, -4) + willow(522, 50, 4) + willow(534, 66, 7),
    'labor': line('M452 30Q504 50 556 30', LEAF, 1.6) + FLAGS,
    'dragon': mugwort(474) + mugwort(534) + swing(504, 30, line('M504 30v8', RED, 1.6) + shape('M504 62c-14-9-15-22-6-24 4-1 6 2 6 4 0-2 2-5 6-4 9 2 8 15-6 24z', RED) + line('M498 49c3 3 9 3 12 0', GOLD, 1.8) + line('M504 62v9M501 62v7M507 62v7', GOLD, 1.4)),
    'qixi': line('M474 60C486 76 494 40 504 52 514 40 522 76 534 60', RED, 2.4) + f'<g transform="translate(504 53)">{heart(9, RED)}</g>' + line('M474 60v16M534 60v16', RED, 2),
    'moon': lamps(GOLD),
    'national': flower(504, 44, 8, 9, RED, GOLD) + line('M500 53l-5 17M508 53l5 17', RED, 4) + lamps(RED),
    'chongyang': dogwood(474) + dogwood(534) + flower(504, 47, 12, 9, GOLD, PEACH),
    'valentine': swing(504, 30, line('M504 30v9', RED, 1.6) + f'<rect x="485" y="39" width="38" height="26" rx="3" fill="{PAPER}" {edge("var(--berry)", 1.4)}/>' + line('M486 40l18 14 18-14', 'var(--berry)', 1.4) + f'<g transform="translate(504 53)">{heart(7, RED)}</g>'),
    'patrick': line('M504 54q-2 12 5 20', LEAF, 2.4) + around(3, lambda a: f'<g transform="translate(504 51) rotate({a:g}) translate(0 -9)">{heart(9, LEAF)}</g>'),
    'easter': ring(lambda k, x, y: dot(x, y, 4.6, SAGE if k % 2 else LEAF)) + ''.join(flower(x, y, 5, 3.6, c, GOLD) for x, y, c in ((493, 43, 'var(--rose)'), (516, 45, PAPER), (497, 63, PAPER), (513, 61, 'var(--rose)'))),
    'memorial': around(4, lambda a: dot(504, 41, 9, RED, 8.5, f'transform="rotate({a:g} 504 49)"'), 45) + dot(504, 49, 4.5, DEEP) + around(8, lambda a: dot(504, 42.5, .9, DEEP, extra=f'transform="rotate({a:g} 504 49)"')) + line('M504 60v14', LEAF, 2),
    'july4': ''.join(f'<path d="M{504 - a} 32a{a} {a * .82:g} 0 0 0 {2 * a} 0z" fill="{c}"/>' for a, c in ((29, RED), (20.5, PAPER), (12, BLUE))),
    'halloween': line('M474 34l22 22M474 34l27 9M474 34l8 28M487 38.500q0 7-10 7.500M496 41.500q0 14-15 16', SAGE, 1.3) + swing(510, 30, line('M512 30v9', DEEP, 1.6) + dot(512, 49, 13.5, 'var(--peach-deep)', 10.5) + line('M505 40q-4 9 0 18M519 40q4 9 0 18', RUST, 1.2) + shape('M505 46l3.500-4 3 4zM513 46l3-4 3.500 4zM504 50.500q8 7.500 16 0l-3.500 1.500-2 -1.500-2.500 2-2.500-2-2 1.500z', 'var(--butter)')),
    'thanksgiving': wheat(470, -1) + wheat(538, 1) + dot(504, 50, 13, 'var(--peach-deep)', 9.5) + line('M498 42q-4 8 0 16.500M510 42q4 8 0 16.500M504 41v18', RUST, 1.2) + line('M504 41q0-5 4-6', LEAF, 2.6),
    'christmas': ring(lambda k, x, y: dot(x, y, 4.6, LEAF if k % 2 else SAGE)) + ''.join(dot(504 + 13 * x, 51 + 13 * y, 2, RED) for x, y in ((-.95, .3), (.95, .3), (-.5, .87), (.5, .87))) + shape('M504 38l-9-5v9zM504 38l9-5v9z', RED) + BULBS,
}


# 天上的动静 ------------------------------------------------------------------
dice = Random(8)  # 固定种子，每次画出来都一样


def burst(x, y, r, color, wait):
    return f'<g transform="translate({x} {y})"><g class="burst" style="--w:{wait}s">' + around(10, lambda a: f'<path d="M0-{r * .38:.1f}V-{r}" transform="rotate({a:g})" stroke="{color}" stroke-width="2.600" stroke-linecap="round"/>') + around(5, lambda a: dot(0, -r * 1.25, 1.6, color, extra=f'transform="rotate({a:g})"'), 18) + '</g></g>'


def fireworks(first, second):
    return burst(150, 40, 22, first, 0) + burst(330, 32, 16, second, -1.1) + burst(700, 34, 19, second, -.6) + burst(880, 42, 23, first, -1.7)


def drift(count, draw, colors, slow, slower, cls='drift'):
    """从天上飘下来（或升上去）的小东西，快慢和先后错开。"""
    return ''.join(f'<g class="{cls}" style="--x:{dice.randint(20, 980)}px;--t:{dice.uniform(slow, slower):.1f}s;--w:{-dice.uniform(0, slower):.1f}s"><g class="turn">{draw(dice.choice(colors))}</g></g>' for _ in range(count))


def fly(draw, plan):
    return ''.join(f'<g class="fly" style="--t:{t}s;--w:{w}s;--y:{y}px">{draw(i)}</g>' for i, (t, w, y) in enumerate(plan))


def full_moon(x, y):
    return f'<g transform="translate({x} {y})"><circle r="38" fill="var(--butter)" opacity=".35"/><circle r="30" fill="var(--mark)"/>' + dot(-9, -6, 5, 'var(--butter)') + dot(8, 9, 7, 'var(--butter)') + dot(10, -13, 3, 'var(--butter)') + '</g>'


def leaf(color):
    return shape('M0-8c3 3 7 2 8 5-1 2-3 2-3 4 0 2-3 3-5 6-2-3-5-4-5-6 0-2-2-2-3-4 1-3 5-2 8-5z', color) + line('M0-4V10', RUST, 1)


def petals(color):
    return around(4, lambda a: dot(0, -3, 1.8, color, 3, f'transform="rotate({a:g})"'))


BAT = '<path class="flap" d="M0 0c-2-4-3-4-4-1-4-5-11-5-15 0 4 0 6 1 7 5 3-3 6-2 8 2 1 1 3 3 4 3s3-2 4-3c2-4 5-5 8-2 1-4 3-5 7-5-4-5-11-5-15 0-1-3-2-3-4 1z" fill="var(--leaf-deep)"/>'
CLOUD = f'<g class="cloud"><path d="M770 66h54a8 8 0 0 0 0-16 12 12 0 0 0-22-5 10 10 0 0 0-18 5h-14a8 8 0 0 0 0 16z" fill="{PAPER}" {edge(width=1.5)}/></g>'
KITE = lambda x, y, color: f'<g transform="translate({x} {y})"><g class="kite">' + line('M0 16Q-14 50-60 92', LINE, 1.2) + shape('M0-20L17 0 0 22-17 0z', color) + line('M0-20V22M-17 0H17', PAPER, 1.4) + line('M0 22q7 7 0 13t0 12', color, 2) + '</g></g>'
BUTTERFLY = lambda i: '<g class="flap">' + ''.join(both(dot(5, -3, 5, c, 4.2) + dot(4, 4, 3.2, c)) for c in ((PEACH, BLUE, 'var(--berry)')[i % 3],)) + '</g>' + line('M0-5V6', DEEP, 1.8)
STARS = ''.join(f'<path class="star" style="--w:{-i * .5:g}s" transform="translate({x} {y}) scale({k})" d="M0-8l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" fill="{GOLD}"/>' for i, (x, y, k) in enumerate(((70, 30, 1), (165, 58, .6), (250, 22, .8), (345, 48, 1), (415, 24, .6), (610, 26, .9), (690, 56, .6), (770, 24, 1), (860, 48, .7), (940, 24, .9))))
RAINBOW = ''.join(f'<path d="M{770 - r} 122a{r} {r * .95:g} 0 0 1 {2 * r} 0" fill="none" stroke="{c}" stroke-width="7" opacity=".75"/>' for r, c in ((112, RED), (105, PEACH), (98, GOLD), (91, SAGE), (84, BLUE)))
WAVE = 'M-40 128' + 'q10-9 20 0t20 0' * 28
SKY = {
    'newyear': fireworks(RED, GOLD), 'spring': fireworks(RED, GOLD), 'national': fireworks(RED, GOLD), 'july4': fireworks(RED, BLUE),
    'lantern': full_moon(836, 47),
    'qingming': KITE(210, 40, PEACH) + KITE(800, 34, BLUE),
    'labor': drift(16, lambda c: f'<rect x="-3" y="-5" width="6" height="10" rx="1" fill="{c}"/>', [RED, GOLD, SAGE, BLUE], 6, 10),
    'qixi': STARS,
    'moon': full_moon(836, 47) + CLOUD + drift(9, petals, [GOLD, 'var(--butter)'], 9, 14),
    'chongyang': drift(12, lambda c: dot(0, 0, 2.4, c, 6), [GOLD, 'var(--butter)', PEACH], 8, 13),
    'valentine': drift(12, lambda c: heart(6, c), [RED, 'var(--rose)', PEACH], 7, 12, 'rise'),
    'patrick': RAINBOW,
    'easter': fly(BUTTERFLY, ((17, -3, 30), (21, -13, 52), (19, -9, 20))),
    'halloween': fly(lambda i: BAT, ((13, -2, 26), (16, -9, 46), (15, -13, 18))),
    'thanksgiving': drift(12, leaf, [PEACH, RUST, GOLD], 7, 12),
}
SKY['christmas'] = SNOW = ''.join(f'<circle class="flake" cx="{dice.randint(0, WIDTH)}" cy="-26" r="{dice.choice((1.8, 2.4, 3))}" style="--t:{dice.uniform(5, 9):.1f}s;--w:{-dice.uniform(0, 9):.1f}s"/>' for _ in range(20))
RAIN = ''.join(f'<path class="drop" d="M{dice.randint(0, WIDTH)}-34l-3 11" style="--t:{dice.uniform(.9, 1.5):.2f}s;--w:{-dice.uniform(0, 1.5):.2f}s"/>' for _ in range(24))
SUN = f'<g class="sun" transform="translate(905 40)"><g class="rays">{around(8, lambda a: f"""<path d="M0-24v-7" transform="rotate({a:g})"/>""")}</g><circle r="16"/></g>'
WEATHER = {'snow': SNOW, 'rain': RAIN, 'sun': SUN}
FRONT = {'dragon': f'<g class="waves"><path d="{WAVE}V152H-40z" fill="var(--fog)" opacity=".95"/>{line(WAVE, BLUE, 1.8)}</g>'}


def wear(index, sky):
    """平常日子里包裹按天气穿戴：冷了戴毛线帽，下雨撑伞，大太阳戴草帽。"""
    if sky in ('cold', 'snow'):
        return shape('M-17-3C-17-17-11-24 0-24S17-17 17-3z', SAGE) + f'<rect x="-20" y="-7" width="40" height="8.500" rx="4.200" fill="{LEAF}"/>' + dot(0, -26, 5.5, PAPER, extra=edge(SAGE, 1.5))
    if sky == 'rain':
        return line('M0 0v-20', DEEP, 2.5) + shape('M-30-14C-28-27-16-34 0-34S28-27 30-14C25-19 15-19 10-14 5-19-5-19-10-14-15-19-25-19-30-14z', (PEACH, SAGE, BLUE)[index % 3])
    if sky == 'sun':
        if index % 2:  # 一半戴草帽，一半打遮阳伞
            return line('M0 0L4-22', DEEP, 2.2) + '<g transform="translate(4 -22) rotate(11)">' + shape('M-29 0C-25-13-13-18 0-18S25-13 29 0z', PEACH) + shape('M-10 0C-9-12-4-18 0-18S9-12 10 0z', PAPER) + dot(0, -19, 2.2, DEEP) + '</g>'
        return shape('M-12-5C-12-15-8-19 0-19S12-15 12-5z', GOLD) + dot(0, -3, 26, GOLD, 4.5) + shape('M-12-7h24v3h-24z', RUST)
    return ''


LOADS = [('无线耳机', 78, 62, 'kraft'), ('晴雨伞', 58, 72, 'pale'), ('蓝牙音箱', 66, 56, 'sage'), ('旅行箱', 84, 76, 'kraft'), ('保温杯', 52, 64, 'fog'), ('帐篷', 92, 58, 'pale'), ('园艺花盆', 60, 66, 'sage'), ('咖啡机', 68, 70, 'kraft'), ('积木', 64, 54, 'fog'), ('宠物食盆', 76, 52, 'pale'), ('鱼竿', 62, 72, 'sage')]


def parcel(x, w, h, tone, picture, top, wait):
    """传送带上的一只包裹：封箱带居中，正面印着里面的商品。点一下会跳。"""
    size, y = min(w, h) * .62, FLOOR - h
    mark = f'<svg class="icon" x="{x + (w - size) / 2:.1f}" y="{y + h - size - 5:.1f}" width="{size:.1f}" height="{size:.1f}" viewBox="0 0 48 48">{GOODS[picture]}</svg>'
    return f'<g class="hop" style="--d:{wait:.2f}s"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" class="{tone}"/><rect x="{x + w / 2 - 6}" y="{y}" width="12" height="{h * .2:.1f}" class="tape"/>{mark}' + (f'<g transform="translate({x + w / 2} {y})">{top}</g>' if top else '') + '</g>'


def belt(label, sky='', festival='', year=''):
    """画一条传送带。过节时包裹和门换节日打扮，天上有雨雪就画真实的雨雪。两组相同的包裹首尾相接，循环时看不出接缝。"""
    group, x = '', 20
    for index, (name, w, h, tone) in enumerate(LOADS):
        top = (TOP.get(festival) or wear(index // 2, sky)) if index % 2 == 0 else ''
        group += parcel(x, w, h, tone, name, top, -(index * .37) % 1.8)
        x += w + 92
    above = WEATHER.get(sky, '') if sky in ('snow', 'rain') or not festival else SKY.get(festival, '')
    rollers = ''.join(f'<g transform="translate({cx} 137)"><g class="roller"><circle r="8" class="wheel"/><path d="M-4.5 0h9M0-4.5v9" class="spoke"/></g></g>' for cx in range(24, WIDTH, 56))
    gate = f'<g class="gate"><path d="M468 {FLOOR}V34a12 12 0 0 1 12-12h48a12 12 0 0 1 12 12v88" class="frame"/><rect x="484" y="12" width="40" height="18" rx="5" class="head"/><circle cx="504" cy="21" r="3.6" class="lamp"/><path d="M490 32h28l16 90h-60z" class="beam"/></g>'
    return (f'<svg class="belt" viewBox="0 5 {WIDTH} 147" role="img" aria-label="{label}" style="--run:{x}"><defs><clipPath id="above"><path d="M-60-60H60V1H-60z"/></clipPath></defs><g class="sky">{above}</g>'
        f'<g class="moving">{group}<g transform="translate({x} 0)">{group}</g></g>{FRONT.get(festival, "")}{gate}{GATE.get(festival, "").replace("{year}", str(year))}<path d="M0 124h{WIDTH}" class="top"/><path d="M0 149h{WIDTH}" class="top"/>{rollers}</svg>')
