"""天气：客户所在城市和本机同一个钟点的天气，来自免费的 Open-Meteo（CC BY 4.0）。只发出城市名和坐标。"""
import logging
from functools import lru_cache

import httpx

logger = logging.getLogger('support_agent.weather')
WAIT = 2  # 首页不等慢网络：超过这么多秒就当查不到
WORDS = {0: '晴', 1: '晴', 2: '多云', 3: '阴', 45: '有雾', 48: '有雾', 51: '毛毛雨', 53: '毛毛雨', 55: '毛毛雨', 56: '冻雨', 57: '冻雨', 61: '小雨', 63: '中雨', 65: '大雨', 66: '冻雨', 67: '冻雨',
    71: '小雪', 73: '中雪', 75: '大雪', 77: '小雪', 80: '阵雨', 81: '阵雨', 82: '强阵雨', 85: '阵雪', 86: '强阵雪', 95: '雷阵雨', 96: '雷阵雨夹冰雹', 99: '雷阵雨夹冰雹'}
SNOW, RAIN = {71, 73, 75, 77, 85, 86}, {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
FREEZING, SCORCHING, STRONG_UV = -8, 33, 8
seen = {}  # (城市, 日期, 钟点) → 天气；同城一小时内只查一次


@lru_cache(maxsize=256)
def _place(city):
    found = httpx.get('https://geocoding-api.open-meteo.com/v1/search', params={'name': city, 'count': 1, 'language': 'zh'}, timeout=WAIT)
    found.raise_for_status()
    return found.json()['results'][0]


def known(city, clock):
    """已经查到的天色；没查过就是空的，不去等网络。"""
    return seen.get((city, clock.date(), clock.hour), {}).get('sky', '')


def look(city, clock):
    """clock 是本机此刻。按城市当地的同一个钟点取天气，这样时段和天气不会对不上。查不到返回空。"""
    key = (city, clock.date(), clock.hour)
    if city and key not in seen:
        try:
            place = _place(city)
            answer = httpx.get('https://api.open-meteo.com/v1/forecast', timeout=WAIT, params={'latitude': place['latitude'], 'longitude': place['longitude'], 'timezone': 'auto', 'past_days': 1, 'forecast_days': 3,
                'hourly': 'temperature_2m,weather_code', 'daily': 'temperature_2m_min,temperature_2m_max,uv_index_max,weather_code'})
            answer.raise_for_status()
            seen[key] = read(city, place.get('country_code', ''), answer.json(), clock)
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            logger.warning('weather skipped: %s', type(exc).__name__)
    return seen.get(key, {})


def read(city, country, data, clock):
    """整理成一句给模型看的话，和首页传送带要用的天色 sky。"""
    hourly, daily = data['hourly'], data['daily']
    at, today = hourly['time'].index(f'{clock:%Y-%m-%dT%H}:00'), daily['time'].index(f'{clock:%Y-%m-%d}')
    rest = list(zip(range(clock.hour, 24), hourly['weather_code'][at:]))
    wet = next(((hour, code) for hour, code in rest if code in SNOW | RAIN), None)
    now, low, high, uv = round(hourly['temperature_2m'][at]), round(daily['temperature_2m_min'][today]), round(daily['temperature_2m_max'][today]), daily['uv_index_max'][today] or 0
    span = lambda day: f"{round(daily['temperature_2m_min'][day])}～{round(daily['temperature_2m_max'][day])}℃"
    text = f"{city}现在{WORDS.get(hourly['weather_code'][at], '')}，{now}℃；今天 {span(today)}"
    if wet and wet[0] != clock.hour:
        text += f'，{wet[0]} 点前后有{WORDS[wet[1]]}'
    # 太阳快下山以后，白天的紫外线就不用再提醒了。
    sunny = clock.hour < 16 and not wet and (high >= SCORCHING or uv >= STRONG_UV)
    text += '，紫外线很强' if clock.hour < 16 and uv >= STRONG_UV else ''
    text += f"。明天 {WORDS.get(daily['weather_code'][today + 1], '')}，{span(today + 1)}"
    sky = 'snow' if any(code in SNOW for _, code in rest) else 'rain' if wet else 'sun' if sunny else 'cold' if now <= FREEZING else ''
    return {'city': city, 'country': country, 'text': text, 'sky': sky, 'word': WORDS.get(hourly['weather_code'][at], ''), 'now': now, 'low': low, 'high': high}
