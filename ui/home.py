"""首页：传送带、六个方向，以及客服先开口的问候和三件推荐。问候在后台写，写好之前先显示页面。"""
from datetime import datetime
from pathlib import Path
from zlib import crc32

import streamlit as st

from src import weather
from src.customers import address
from src.events import festival
from src.greeting import plain_hello
from ui import art
from ui.belt import belt
from ui.cards import money
from ui.components.home import home
from ui.context import esc, say, tag
from ui.i18n import english, speaking, tr

KEY, EVERY = 'support_home', .4  # 问候没写好时隔几秒看一次
AVATAR = Path(__file__).with_name('avatar_helper.svg').read_text(encoding='utf-8')
WHY = {'weather': '{0}天气', 'day_off': '假期', 'orders': '你的订单', 'talk': '你提到过', 'profile': '你的习惯'}
TONES = {'weather': 'fog', 'festival': 'kraft', 'day_off': 'kraft', 'orders': 'kraft', 'talk': 'pale', 'profile': 'sage'}


def questions(svc, known, session_id):
    """六个方向各一句可以直接点的问题，用这位客户的真实订单生成。每个方向备两句，换一次会话换一句。"""
    order = lambda match: next((i for i, o in known.items() if match(o)), None)
    shipped = order(lambda o: o['order_status'] == 'shipped')
    unpaid = order(lambda o: o['payment_status'] == 'pending' and o['order_status'] != 'cancelled')
    received = order(lambda o: o['order_status'] == 'delivered' and o['payment_status'] == 'paid')
    catalog, owned = svc.catalog(), known[received]['product'].get('category') if received else None
    product = tr('我买的{0}怎么保养？', tr(owned)) if owned else tr('{0}有哪些使用限制？', tr(catalog[0])) if catalog else tr('有哪些商品可以看？')
    groups = [('parcel', 'green', '订单与物流', tr('我的快递到哪了？'), tr('哪些订单还没付款？')),
        ('book', 'blue', '商品与规则', product, tr('几天内能退货？运费谁出？')),
        ('advice', 'rose', '售后与选购', tr('{0} 有问题，怎么处理？', received) if received else tr('商品有问题该怎么处理？'), tr('周末去露营，有什么能带的？')),
        ('slip', 'orange', '付款与退款', tr('帮我付 {0} 这笔订单', unpaid) if unpaid else tr('我的订单都付清了吗？'), tr('能退的订单都帮我申请退款')),
        ('web', 'blue', '资料里没有的', tr('无线耳机一般能用几年？'), tr('冰箱一般选多大的？')),
        ('habit', 'yellow', '习惯和多件事', tr('以后回答尽量简短，先说结论'), tr('{0} 到哪了？{1} 能退吗？', shipped, received) if shipped and received else tr('列出我的订单，再说说怎么退货'))]
    turn = crc32(session_id.encode())
    return [{'icon': art.icon(icon, 18), 'tone': tone, 'title': tr(title), 'ask': pair[(turn >> number) & 1]} for number, (icon, tone, title, *pair) in enumerate(groups)]


def spoken(answer, profile):
    """称呼加问候。模型没写成时用一句普通的问好。"""
    who, text = address(profile, speaking()), answer.get('greeting') or tr(plain_hello(datetime.now()))
    return tr('{0}，{1}', who, text) if who else text


def evidence(pick, city):
    """悬停时给客户看的依据：具体是哪笔订单、当时什么天气、哪句话或哪条偏好。"""
    kind, detail = pick['kind'], pick.get('detail')
    if kind == 'orders' and isinstance(detail, dict):
        return tr('订单 {0}：{1}，{2} 下单', detail['order'], detail['name'], detail['date'])
    if kind == 'weather' and isinstance(detail, dict) and detail:
        return tr('{0}现在{1} {2}℃，今天 {3}～{4}℃', tr(city), tr(detail['word']), detail['now'], detail['low'], detail['high'])
    if kind == 'talk':
        return detail
    return tr(detail) if kind == 'profile' and detail else ''


def cards(svc, picks, city):
    """推荐的商品：名称、品牌和标价现从资料库取，模型只给了编号和理由。资料库里已经没有的跳过。"""
    rows, goods, end = [], svc.knowledge.goods([p['id'] for p in picks]), '_en' if english() else ''
    for pick, item in ((p, goods[p['id']]) for p in picks if p['id'] in goods):
        name, brand = item['name' + end], item['brand' + end]
        rows.append({'icon': art.icon(item['category'], 34), 'tone': TONES[pick['kind']], 'name': name.removeprefix(brand).strip() or name, 'brand': brand, 'price': money(item['price']), 'reason': pick['reason'],
            'why': pick['detail'] if pick['kind'] == 'festival' else tr(WHY[pick['kind']], tr(city)) if pick['kind'] == 'weather' else tr(WHY[pick['kind']]),
            'detail': evidence(pick, city), 'ask': tr('介绍一下 {0}', name)})
    return rows


def show(svc, user_id, session_id, known):
    """画首页。客户点了哪句话就放进 pending_prompt，由对话页发出。"""
    profile, today = svc.customers.profile(user_id), datetime.now()
    day, city = festival(today.date(), speaking()), profile.get('region', '')
    waiting = not svc.welcome(user_id, session_id, speaking())['ready']

    def ask():
        st.session_state['pending_prompt'] = st.session_state[KEY].ask

    @st.fragment(run_every=EVERY if waiting else None)
    def page():
        answer = svc.welcome(user_id, session_id, speaking())
        # 写好了，或者客户刚点了换一批：整页刷新一次，好停掉或启动定时查看。
        if 'pending_prompt' in st.session_state or answer['ready'] == waiting:
            st.rerun()
        labels = {k: tr(v) for k, v in {'title': '今天想处理哪件事？', 'about': '直接问，或者点一句试试。', 'again': '换一批', 'wait': '正在看天气和你的订单'}.items()}
        home({'belt': belt(say('传送带上的包裹'), weather.known(city, today), day.get('look', ''), day.get('year', '')), 'rows': questions(svc, known, session_id), 'avatar': AVATAR, 'waiting': waiting, 'labels': labels,
            'said': '' if waiting and not answer['greeting'] else spoken(answer, profile), 'picks': cards(svc, answer['picks'], city), 'more': bool(answer['picks']) or waiting and bool(answer['greeting'])},
            KEY, ask, lambda: svc.welcome(user_id, session_id, speaking(), again=True))
    page()


def opening(svc, user_id, session_id):
    """开始聊天后，首页说过的话和推荐过的商品缩成第一条消息；没写好过就没有。"""
    saved = svc.store.greeting(user_id, session_id)
    if not (saved.get('greeting') or saved.get('picks')):
        return ''
    profile = svc.customers.profile(user_id)
    rows = ''.join(tag('li', tag('i', number), card['icon'], tag('span', esc(card['name']), tag('em', esc(card['reason']))), tag('span', esc(card['price']), cls='price'))
        for number, card in enumerate(cards(svc, saved['picks'], profile.get('region', '')), 1))
    return esc(spoken(saved, profile)) + (tag('ol', rows, cls='offered') if rows else '')
