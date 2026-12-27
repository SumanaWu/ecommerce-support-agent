"""首页问候：备好事实、检索候选、请问候 Agent 写话和挑选，再逐件核对。

事实由程序从订单、对话、画像、天气和节日表里取，每条有编号；每条事实各自去资料库找候选，
模型只能从候选里挑，所以商品再多，它看到的也只有几十件。
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from src import events, weather
from src.agents import greeter
from src.agents.team import enabled
from src.customers import NAMED, TITLES, habits, portrait
from src.preferences import NAMES, SHOPPING, instruction, readable

logger = logging.getLogger('support_agent.greeting')
SHOWN, LONGEST, REASON = 3, 90, 48  # 展示几件；问候和理由最长多少个字符（英文更占地方）
ENOUGH = 2  # 备选至少剩这么多件，换一批才直接用
REPEAT_DAYS, SAID_DAYS, SAID, SAID_CHARS = 60, 14, 4, 80  # 多少天内买过的品类不再推；对话往回看几天、最多几句、每句留多长
ABOUT = ('interests', 'scene', 'home', 'family')  # 画像里能看出他用得上什么的几个方面
MANNER = ('emoji', 'tone', 'custom')  # 问候只有一两句，详略和内容组织用不上
PART = ((5, '夜深了'), (9, '早上'), (11, '上午'), (13, '中午'), (18, '下午'), (23, '晚上'), (24, '夜深了'))
HELLO = {'夜深了': '夜深了，有什么要帮忙的，直接说就好。', '早上': '早上好，有什么要帮忙的，直接说就好。', '上午': '上午好，有什么要帮忙的，直接说就好。',
    '中午': '中午好，有什么要帮忙的，直接说就好。', '下午': '下午好，有什么要帮忙的，直接说就好。', '晚上': '晚上好，有什么要帮忙的，直接说就好。'}


def part_of_day(clock):
    return next(name for hour, name in PART if clock.hour < hour)


def plain_hello(clock):
    """模型没写成时用的一句普通问好。"""
    return HELLO[part_of_day(clock)]


def bought(orders, products):
    """(买过的商品编号, 近期买过、不必再推的品类)。买过不止一次的品类说明他会反复买，不排除。"""
    dates = {}
    for order in orders:
        product = products.get(order['order_id']) or {}
        if product.get('category') and order['order_status'] != 'cancelled':
            dates.setdefault(product['category'], []).append((date.today() - date.fromisoformat(order['order_date'])).days)
    return {p['doc'] for p in products.values() if p.get('doc')}, {c for c, days in dates.items() if len(days) == 1 and days[0] <= REPEAT_DAYS}


def had(orders, products):
    """每个品类他手上最近买的一件：(名称, 几天前)。取消和退掉的不算。"""
    kinds = {}
    for order in orders:
        product = products.get(order['order_id'])
        if product and order['order_status'] != 'cancelled' and order['payment_status'] != 'refunded':
            kinds.setdefault(product['category'], (product['name'], (date.today() - date.fromisoformat(order['order_date'])).days))
    return kinds


def reasons(orders, products, said, profile, settings, sky, festival, day_off, pages):
    """可以拿来推荐的事实。text 写给模型，detail 写给客户看，query 是去资料库找候选的话；没有 query 的只用在问候里。"""
    rows = []
    add = lambda kind, text, query='', detail='': rows.append({'kind': kind, 'text': text, 'query': query, 'detail': detail})
    if festival:
        add('festival', '节日：' + festival['text'], '' if festival['solemn'] else f"{festival['name']}用得上的、应景的东西", festival['name'])
    if sky:
        add('weather', '天气：' + sky['text'], sky['text'].split('。')[0], {k: sky[k] for k in ('word', 'now', 'low', 'high') if k in sky})
    if day_off:
        add('day_off', '放假：' + day_off, '放假出门、在家休息')
    for page in pages[:4]:
        add('news', f"城里的活动（网页，{page['date'][:10]}）：{page['title']}。{' '.join(page['content'].split())[:160]}")
    kinds = {}
    for order in orders:
        product = products.get(order['order_id'])
        if product and order['order_status'] != 'cancelled':
            kinds.setdefault(product['category'], []).append((order['order_date'], product['name'], order['order_id']))
    # 买得最多的两类，加上最近买的两类。
    for category in dict.fromkeys([*sorted(kinds, key=lambda k: -len(kinds[k]))[:2], *list(kinds)[:2]]):
        day, name, order_id = kinds[category][0]
        add('orders', f"他买过的{category}：{'、'.join(f'{day} {name}' for day, name, _ in kinds[category][:3])}", f'已经有{category}，平时搭配着用、用完要补的东西', {'order': order_id, 'name': name, 'date': day})
    for text in said:
        add('talk', f'他说过：{text}', text, text)
    for key in SHOPPING:
        if key in settings:
            value = readable(key, settings[key]['value'])
            add('profile', f'他定下的{NAMES[key]}：{value}', '' if key == 'shopping_budget' else value, value)
    for key in ABOUT:
        if key in profile:
            add('profile', f'他的情况：{profile[key]}', profile[key], profile[key])
    return rows


def briefing(rows, groups, clock, profile, orders, products):
    """写给问候 Agent 的事实，候选列在各自的事实下面。同一件商品的说明只写一次。"""
    mine, told, parts = had(orders, products), set(), [f"此刻：{clock:%Y-%m-%d} 星期{'一二三四五六日'[clock.weekday()]} {clock:%H:%M}（{part_of_day(clock)}）"]
    for number, (row, goods) in enumerate(zip(rows, groups), 1):
        lines = [f'[{number}] {row["text"]}']
        for item in goods:
            about = f"（{item['category']}）：{item['about']}"
            if owned := mine.get(item['category']):
                about += f"。他已有同类：{owned[0]}，{owned[1]} 天前买的"
            lines.append(f"  - {item['id']} {item['name']}" + ('' if item['id'] in told else about))
            told.add(item['id'])
        parts.append('\n'.join(lines))
    # 没有的也要写明，不写它会自己猜一个。
    parts += [f'{name}：{none}' for kind, name, none in (('festival', '节日', '最近没有节日'), ('weather', '天气', '没查到')) if kind not in {r['kind'] for r in rows}]
    person = portrait(profile, habits(orders, {o['item']: products.get(o['order_id']) for o in orders}))
    return '\n\n'.join(parts + ['他是什么样的人（只供你把握语气和挑选，不要说出来）：\n' + person] if person else parts)


def check(answer, rows, groups, hidden, seen=(), language='中文'):
    """逐件核对：编号要在那条事实的候选里，品类不重复。合格的里面先取依据不同的，留三件，其余留着换一批。"""
    good = []
    for pick in answer.get('picks') or []:
        at = pick.get('fact') if isinstance(pick, dict) else None
        if not isinstance(at, int) or not 1 <= at <= len(rows):
            continue
        item = next((g for g in groups[at - 1] if g['id'] == pick.get('sku')), None)
        reason = ' '.join(str(pick.get('reason') or '').split()).strip('。.')
        if item and item['id'] not in seen and reason and len(reason) <= REASON and not leaks(reason, hidden) and item['category'] not in {g['category'] for g in good}:
            good.append({'id': item['id'], 'category': item['category'], 'reason': reason, 'kind': rows[at - 1]['kind'], 'detail': rows[at - 1]['detail']})
    kind = lambda g: 'now' if g['kind'] in ('weather', 'festival', 'day_off') else g['kind']
    first = [g for i, g in enumerate(good) if kind(g) not in map(kind, good[:i])]
    chosen = (first + [g for g in good if g not in first])[:SHOWN]
    text = ' '.join(str(answer.get('greeting') or '').split())
    # 称呼由程序加；模型自己写了先生女士，多半是编的姓。
    fine = text and len(text) <= LONGEST * (2 if language == '英语' else 1) and not leaks(text, [*hidden, *(t for pair in TITLES.values() for t in pair)])
    return {'greeting': text if fine else '', 'picks': chosen, 'spare': [g for g in good if g not in chosen]}


def leaks(text, hidden):
    return any(word in text for word in hidden)


def compose(clock, language, edition, orders, said, profile, settings, library, store, seen=()):
    """走完一遍，返回 {greeting, picks}。language 是回答用的语言，edition 是界面语言，决定过哪边的节日。

    模型没写好的部分留空，由界面补上普通的问候。"""
    city, products, orders = profile.get('region', ''), {i: o['product'] for i, o in orders.items()}, list(orders.values())
    festival, blank = events.festival(clock.date(), edition), {'greeting': '', 'picks': []}
    if not (orders or said or settings or profile):
        return blank  # 对他一无所知时只问好，不硬推荐
    with ThreadPoolExecutor(2) as pool:
        sky, pages = pool.submit(weather.look, city, clock), pool.submit(events.news, city, clock, store) if enabled('web') else None
        sky, pages = sky.result(), pages.result() if pages else []
    rows = reasons(orders, products, said, profile, settings, sky, festival, events.day_off(clock.date(), sky.get('country', '')), pages)
    owned, closed = bought(orders, products)
    asked = [r for r in rows if r['query']]
    try:
        found = iter(library.candidates([r['query'] for r in asked], owned | set(seen), closed))
    except Exception as exc:
        logger.warning('candidates skipped: %s', type(exc).__name__)  # 向量库没开也要能问好，只是没有推荐
        found = iter([[]] * len(asked))
    groups = [next(found, []) if r['query'] else [] for r in rows]
    hidden = [str(profile[k]) for k in (*NAMED, 'identity') if profile.get(k)] + ([f"{profile['age']}岁"] if profile.get('age') else [])
    try:
        manner = '\n'.join(f"- {NAMES[k]}：{instruction(k, settings[k]['value'])}" for k in MANNER if k in settings)
        return check(greeter.greet(briefing(rows, groups, clock, profile, orders, products), language, manner), rows, groups, hidden, seen, language)
    except Exception as exc:
        logger.warning('greeting skipped: %s', type(exc).__name__)
        return blank
