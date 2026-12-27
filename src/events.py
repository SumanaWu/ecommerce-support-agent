"""日子和城里的事：哪天过什么节、哪天放假调休，以及客户所在城市最近的活动。

节日和放假安排写在 src/dates/ 的表里，每年补一次；农历不现算，免得错一天。
"""
import csv
import logging
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from src import web
from src.errors import ServiceError

logger = logging.getLogger('support_agent.events')
SOON, FRESH = 7, 14  # 放假提前几天说；网页最多旧几天
SEARCHES, AGAIN, WAIT = 5, 3, 2  # 每城每天最多搜几次；隔几小时才再搜；一次最多等几秒
TOPICS = ('近期活动 展览 演出', '周末 市集 节庆 活动', '近期 音乐会 体育赛事', '公园 赏花 灯会 活动', '本周 新开 亲子 活动')


def _table(name):
    with (Path(__file__).with_name('dates') / name).open(encoding='utf-8', newline='') as file:
        return [{**row, '开始': date.fromisoformat(row['开始']), '结束': date.fromisoformat(row['结束'])} for row in csv.DictReader(file)]


FESTIVALS, DAYS_OFF = _table('festivals.csv'), _table('days_off.csv')


def _away(row, day):
    """离这个节还有几天：正数是还没到，0 是正在过，负数是过去了。"""
    return max((row['开始'] - day).days, 0) or min((row['结束'] - day).days, 0)


def festival(day, language='中文'):
    """今天该换上哪个节日的样子。节前几天就开始，过后几天才收；两个节挨着时取更近的。没有返回空。"""
    near = [r for r in FESTIVALS if r['语言'] == language and r['开始'] - timedelta(int(r['提前'])) <= day <= r['结束'] + timedelta(int(r['延后']))]
    if not near:
        return {}
    row = min(near, key=lambda r: abs(_away(r, day)))
    away = _away(row, day)
    when = f"{row['节日']}{f'还有 {away} 天' if away > 0 else f'刚过去 {-away} 天' if away else '，就是今天' if row['开始'] == row['结束'] else '期间，今天正在过'}"
    return {'name': row['节日'], 'year': row['开始'].year, 'look': row['装扮'], 'solemn': row['气氛'] == '素净', 'away': away, 'text': when + ('。这个节是用来怀念的，不说快乐' if row['气氛'] == '素净' else '')}


def day_off(day, country):
    """放假和调休，写给模型看；一周内没有就是空的。"""
    lines = []
    for row in (r for r in DAYS_OFF if r['国家'] == country):
        if row['开始'] <= day <= row['结束']:
            lines.append(f"今天是{row['节日']}假期第 {(day - row['开始']).days + 1} 天，放到 {row['结束']:%m-%d}")
        elif 0 < (row['开始'] - day).days <= SOON:
            lines.append(f"{row['节日']}从 {row['开始']:%m-%d} 起放假 {(row['结束'] - row['开始']).days + 1} 天")
        for work in map(date.fromisoformat, row['上班日'].split()):
            if 0 <= (work - day).days <= 1:
                lines.append(f"{'今天' if work == day else '明天'}是{row['节日']}调休，要上班")
    return '；'.join(lines)


def news(city, clock, store):
    """城里最近的活动，只把城市名发给搜索服务。当天搜到的大家共用，次数由库里的计数卡住。"""
    pages, turn = store.claim_search(city, clock.isoformat(), SEARCHES, AGAIN) if city else ([], None)
    if turn is None:
        return pages
    found = []

    def search():
        try:
            fresh = [{k: p[k] for k in ('title', 'content', 'date', 'url')} for p in web.search_web(f'{city} {clock.year}年{clock.month}月 {TOPICS[turn]}') if recent(p['date'], clock.date())]
            found.extend({p['url']: p for p in fresh + pages}.values())
            store.keep_pages(city, clock.isoformat(), found)
        except ServiceError as exc:
            logger.warning('news skipped: %s', exc.code)
    # 搜索慢的时候问候先不等，结果留给下一次用。
    worker = threading.Thread(target=search, name='city-news', daemon=True)
    worker.start()
    worker.join(WAIT)
    return list(found) or pages


def recent(text, day):
    """网页日期写法不一，认不出日期的一律不用。"""
    try:
        return 0 <= (day - datetime.fromisoformat(text[:10].replace('/', '-')).date()).days <= FRESH
    except ValueError:
        return False
