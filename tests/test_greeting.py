"""首页问候：节日与天气的事实、候选与逐件核对、后台生成、首页和对话的衔接。全部离线。"""
from datetime import date, datetime, timedelta
import json
import time

import httpx
import pytest

from src import events, greeting, weather, web
from src.agents import greeter
from src.customers import address
from src.errors import ServiceError
from src.preferences import instruction
from tests.helpers import HERE, ME, open_app, say, shown
from ui.belt import GATE, TOP, belt
from ui.components import home as component

LOOK, NEWS = weather.look, events.news  # 测试夹具会把联网的两处换掉，这里留住真的


def on(day, language='中文'):
    return events.festival(date.fromisoformat(day), language)


@pytest.mark.parametrize('day,language,name,away', [('2027-09-12', '中文', '中秋节', 3), ('2027-09-15', '中文', '中秋节', 0), ('2027-09-16', '中文', '中秋节', -1), ('2027-09-11', '中文', None, 0), ('2027-02-04', '中文', '除夕', 1),
    ('2027-02-06', '中文', '春节', 0), ('2027-10-07', '中文', '国庆节', 0), ('2027-10-08', '中文', '重阳节', 0), ('2026-12-28', '英语', 'Christmas', -3), ('2026-12-30', '英语', 'New Year’s Day', 2), ('2026-12-30', '中文', '元旦', 2),
    ('2026-12-25', '中文', None, 0), ('2027-02-06', '英语', None, 0), ('2027-07-04', '英语', 'Independence Day', 0)])
def test_festival_starts_early_ends_late_and_follows_the_interface(day, language, name, away):
    found = on(day, language)
    assert found.get('name') == name and found.get('away', 0) == away


def test_every_festival_has_a_look_and_solemn_days_stay_quiet():
    assert {r['装扮'] for r in events.FESTIVALS} == set(TOP) == set(GATE)
    assert on('2027-04-04')['solemn'] and '不说快乐' in on('2027-04-04')['text'] and not on('2027-05-01')['solemn']
    assert '>2027<' in belt('', festival='newyear', year=on('2026-12-30')['year'])
    assert 'class="drop"' in belt('', 'rain', 'spring') and 'burst' not in belt('', 'rain', 'spring'), '过节碰上下雨，天上是真实的雨'


def test_days_off_only_for_the_customers_country():
    day = lambda text, country='CN': events.day_off(date.fromisoformat(text), country)
    assert '第 2 天' in day('2027-01-02') and '明天是春节调休' in day('2027-01-30') and '今天是劳动节调休' in day('2027-05-08')
    assert day('2026-12-24') == '' and '01-01 起放假 3 天' in day('2026-12-25') and day('2027-01-02', 'US') == day('2027-01-02', '') == ''


def forecast(start, code, low=-3, high=8, uv=2):
    days = [start.date() + timedelta(n) for n in (-1, 0, 1)]
    return {'hourly': {'time': [f'{d}T{h:02d}:00' for d in days for h in range(24)], 'temperature_2m': [5] * 72, 'weather_code': [code(d, h) for d in days for h in range(24)]},
        'daily': {'time': list(map(str, days)), 'temperature_2m_min': [low] * 3, 'temperature_2m_max': [high] * 3, 'uv_index_max': [uv] * 3, 'weather_code': [0] * 3}}


@pytest.mark.parametrize('hour,code,extra,sky,words', [(20, lambda d, h: 0, {}, '', '晴'), (8, lambda d, h: 61 if h == 15 else 3, {}, 'rain', '15 点前后有小雨'), (16, lambda d, h: 61 if h == 15 else 3, {}, '', '阴'),
    (9, lambda d, h: 73, {}, 'snow', '中雪'), (10, lambda d, h: 0, {'high': 36, 'uv': 9}, 'sun', '紫外线很强'), (20, lambda d, h: 0, {'high': 36, 'uv': 9}, '', '晴')])
def test_weather_is_read_at_the_same_hour_in_the_customers_city(hour, code, extra, sky, words):
    clock = datetime(2026, 12, 31, hour, 20)
    found = weather.read('杭州', 'CN', forecast(clock, code, **extra), clock)
    assert found['sky'] == sky and words in found['text'], found


def test_weather_sends_only_the_city_and_survives_a_dead_network(monkeypatch):
    sent = []

    def get(url, params, timeout):
        sent.append(params)
        raise httpx.ConnectError('down')
    monkeypatch.setattr(weather.httpx, 'get', get)
    assert LOOK('离线城', datetime.now()) == {} and sent == [{'name': '离线城', 'count': 1, 'language': 'zh'}] and LOOK('', datetime.now()) == {}


def test_city_news_is_limited_and_only_recent(svc, monkeypatch):
    asked, clock = [], datetime(2027, 3, 3, 0, 30)
    page = lambda n, day: {'title': f'展览{n}', 'content': '开展', 'date': day, 'url': f'https://e.com/{n}', 'id': 'W1'}

    def search(query):
        asked.append(query)
        return [page(len(asked), '2027-03-01T00:00:00'), page('旧', '2026-12-01'), page('没日期', '')]
    monkeypatch.setattr(web, 'search_web', search)
    for hours in range(0, 24, 2):
        found = NEWS('杭州', clock + timedelta(hours=hours), svc.store)
    assert len(asked) == events.SEARCHES == 5 and len(set(asked)) == 5 and all(q.startswith('杭州 2027年3月') for q in asked)
    assert [p['title'] for p in found] == ['展览5', '展览4', '展览3', '展览2', '展览1']
    NEWS('武汉', clock, svc.store)
    assert len(asked) == 6, '次数按城市分开算'

    def broken(query):
        raise ServiceError('搜索服务繁忙', 'SEARCH')
    monkeypatch.setattr(web, 'search_web', broken)
    assert NEWS('成都', clock, svc.store) == []


def test_address_is_filled_in_by_the_program():
    person = {'name': '王建国', 'name_en': 'Jianguo Wang', 'gender': '男', 'age': 46}
    assert (address(person, '中文'), address(person, '英语')) == ('王先生', 'Mr. Wang')
    assert (address(person | {'age': 20}, '中文'), address(person | {'age': 20}, '英语')) == ('建国', 'Jianguo')
    assert address({}, '中文') == address({'name': '王建国', 'age': 46}, '中文') == address({'name': '王建国', 'gender': '男'}, '中文') == ''


ROWS = [{'kind': k, 'text': k, 'query': k, 'detail': k} for k in ('weather', 'talk', 'orders', 'orders')]
GROUPS = [[{'id': f'S{i}{n}', 'category': f'类{i}{n}'} for n in range(3)] for i in range(1, 5)]
GROUPS[2][0]['category'] = '类10'
pick = lambda fact, sku, reason='轻便好带': {'fact': fact, 'sku': sku, 'reason': reason}


def test_each_pick_is_checked_against_its_own_fact():
    answer = {'greeting': '早上好，出门带伞。', 'picks': [pick(1, 'S10'), pick(1, 'S11'), pick(2, 'S10'), pick(9, 'S20'), 'x', pick(2, '没有'), pick(3, 'S30'), pick(2, 'S20'), pick(3, 'S31'), pick(4, 'S40')]}
    found = greeting.check(answer, ROWS, GROUPS, [])
    assert [(p['id'], p['kind']) for p in found['picks']] == [('S10', 'weather'), ('S20', 'talk'), ('S31', 'orders')], '编号、依据、品类都要对，依据尽量不同'
    assert [p['id'] for p in greeting.check(answer, ROWS, GROUPS, [], seen=['S10'])['picks']][0] == 'S11'


@pytest.mark.parametrize('text', ['张先生，早上好。', '早上好，陈嘉宁。', '好' * 200, ''])
def test_greeting_with_a_made_up_or_real_name_is_dropped(text):
    assert greeting.check({'greeting': text, 'picks': [pick(1, 'S10', '适合上班族')]}, ROWS, GROUPS, ['陈嘉宁', '上班族']) == {'greeting': '', 'picks': [], 'spare': []}


def written(svc, user=ME, session=HERE, language='中文', **options):
    """等后台写完。"""
    svc.welcome(user, session, language, **options)
    for _ in range(200):
        if (user, session) not in svc.greeting_now:
            return svc.welcome(user, session, language)
        time.sleep(.02)
    raise AssertionError('问候一直没写完')


def choose(messages):
    """从收到的候选里照抄第一件。"""
    facts, number = messages[-1].content, 0
    for line in facts.splitlines():
        if line.startswith('['):
            number = int(line[1:line.index(']')])
        if line.startswith('  - '):
            return json.dumps({'greeting': '早上好，记得喝水。', 'picks': [pick(number, line.split()[1])]}, ensure_ascii=False)
    return json.dumps({'greeting': '早上好，记得喝水。', 'picks': []}, ensure_ascii=False)


def test_greeting_is_written_once_and_again_when_things_change(shelved, team):
    svc = shelved
    team.says('greeter', *[choose] * 9)
    assert svc.welcome(ME, HERE)['ready'] is False
    first = written(svc)
    assert first['greeting'] == '早上好，记得喝水。' and written(svc) == first and len(team.seen['greeter']) == 1
    sent = team.prompts('greeter')[0]
    person = svc.customers.profile(ME)
    assert person['name'] not in sent and person['name_en'] not in sent and '此刻：' in sent and '他买过的' in sent
    assert '天气：没查到' in sent, '没有的事实要写明，免得模型自己猜'
    written(svc, session='two')
    written(svc, language='英语')
    svc.customers.set(ME, 'region', '上海')
    written(svc, language='英语')
    assert len(team.seen['greeter']) == 4, '新会话、换语言、画像变了都重写'


def test_another_batch_uses_the_spares_before_asking_the_model_again(shelved, team, monkeypatch):
    svc = shelved
    # 测试资料库只有两件客户都买过的商品，这里给每条事实一件各不同品类的候选。
    monkeypatch.setattr(svc.knowledge, 'candidates', lambda queries, *rest: [[{'id': f'G{n}', 'name': f'货{n}', 'category': f'类{n}', 'about': '好用'}] for n, _ in enumerate(queries)])

    def six(messages):
        """每个品类的第一件都挑上。"""
        picks, number, taken = [], 0, set()
        for line in messages[-1].content.splitlines():
            if line.startswith('['):
                number = int(line[1:line.index(']')])
            if line.startswith('  - ') and line.split()[1] not in taken:
                taken.add(line.split()[1])
                picks.append(pick(number, line.split()[1]))
        return json.dumps({'greeting': '早上好，记得喝水。', 'picks': picks[:6]}, ensure_ascii=False)
    team.says('greeter', six, six)
    first = written(svc)
    assert len(first['picks']) == 3 and len(first['spare']) >= greeting.ENOUGH, first
    second = svc.welcome(ME, HERE, again=True)
    assert second['ready'] and second['greeting'] == first['greeting'] and len(team.seen['greeter']) == 1, '备选够用，不再请模型'
    assert second['picks'] == first['spare'][:3] and {p['id'] for p in first['picks']} <= set(second['seen'])
    written(svc, again=True)
    assert len(team.seen['greeter']) == 2, '备选用完才请模型'


def test_greeting_follows_how_he_wants_to_be_spoken_to(shelved, team):
    team.says('greeter', *[choose] * 3)
    written(shelved)
    for value in ('on', 'off'):
        shelved.store.set(ME, 'emoji', value)
        assert written(shelved)['greeting'] == '早上好，记得喝水。'
    sent = team.prompts('greeter')
    assert len(sent) == 3, '同一项偏好换了值也要重写'
    assert [instruction('emoji', v) in text for v, text in zip(('on', 'on', 'off'), sent)] == [False, True, True]


def test_failed_or_disabled_greeting_never_blocks_the_home_page(svc, team, monkeypatch):
    team.says('greeter', ServiceError('忙', 'MODEL_BUSY'), '不是 JSON')
    assert written(svc) == {'greeting': '', 'picks': [], 'ready': True, **{k: v for k, v in written(svc).items() if k in ('mark', 'created_at')}}
    before = len(team.seen['greeter'])
    assert written(svc, 'newcomer')['greeting'] == '' and len(team.seen['greeter']) == before, '一无所知的新客户只问好，不调用模型'
    monkeypatch.setenv('SUPPORT_DISABLE', 'greeting')
    assert svc.welcome(ME, 'three') == {'greeting': '', 'picks': [], 'ready': True}


def test_greeting_is_not_inserted_after_the_customer_spoke_first(svc, team):
    svc.chat(ME, HERE, '你好')
    written(svc)
    assert svc.store.greeting(ME, HERE) == {}


def test_greeting_does_not_count_as_a_turn(svc, team):
    written(svc)
    assert svc.metrics_summary()['requests'] == 0


@pytest.fixture
def page(shelved, monkeypatch):
    seen = {}
    monkeypatch.setattr('ui.home.home', lambda data, key, on_ask, on_again: seen.update(data, ask=on_ask, more_now=on_again))
    return seen, lambda: open_app(service=shelved, monkeypatch=monkeypatch)


def test_home_shows_the_words_and_goods_then_folds_them_into_the_chat(shelved, team, page):
    data, start = page
    bought = {p['product']['category'] for p in shelved.orders(ME).values() if p['product']}
    shelved.store.keep_greeting(ME, 'case_1', shelved._greeting_mark(ME, '中文'), {'greeting': '早上好，记得喝水。', 'picks': [{'id': 'SKU-001', 'category': '升降桌', 'reason': '站着办公', 'kind': 'talk', 'detail': '腰有点酸'}]})
    app = start()
    assert data['said'] == '嘉宁，早上好，记得喝水。' and data['picks'][0]['reason'] == '站着办公' and data['picks'][0]['why'] == '你提到过' and bought
    assert len(data['rows']) == 6 and not data['waiting']
    say(app, '第一件承重多少')
    assert '嘉宁，早上好，记得喝水。' in shown(app) and 'class="offered"' in shown(app)
    shelved.store.keep_greeting(ME, 'case_1', '', {'greeting': '早上好。', 'picks': [{'id': 'SKU-999', 'category': '升降桌', 'reason': '已经下架', 'kind': 'talk', 'detail': ''}]})
    app.run()
    assert not app.exception and '已经下架' not in shown(app), '推荐过的商品后来下架，旧会话照常打开'
    sent = team.prompts('lead')[0]
    assert '他说第几件就是指这里的' in sent and '你在首页先对他说过：早上好，记得喝水。' in sent and '陈嘉宁' not in sent


def test_the_greeter_is_told_what_he_already_owns():
    row = lambda number, days, status='delivered', paid='paid': {'order_id': number, 'order_date': str(date.today() - timedelta(days)), 'order_status': status, 'payment_status': paid}
    orders = [row(1, 3, 'cancelled', 'refunded'), row(2, 5, paid='refunded'), row(3, 18), row(4, 180)]
    products = {n: {'category': '保温杯', 'name': f'杯{n}'} for n in (1, 2, 3, 4)}
    assert greeting.had(orders, products) == {'保温杯': ('杯3', 18)}, '取消和退掉的不算他手上有的'


def test_hovering_a_pick_names_the_order_and_the_weather(monkeypatch):
    from ui.home import evidence
    assert evidence({'kind': 'orders', 'detail': {'order': 1081, 'name': '保温杯', 'date': '2026-12-09'}}, '沈阳') == '订单 1081：保温杯，2026-12-09 下单'
    assert evidence({'kind': 'weather', 'detail': {'word': '小雪', 'now': -3, 'low': -9, 'high': 1}}, '沈阳') == '沈阳现在小雪 -3℃，今天 -9～1℃'
    assert evidence({'kind': 'talk', 'detail': '腰有点酸'}, '沈阳') == '腰有点酸' and evidence({'kind': 'festival', 'detail': '元旦'}, '沈阳') == ''


def test_prompt_never_names_real_goods():
    assert '{' in greeter.PROMPT and 'SKU-' not in greeter.PROMPT
