"""联网搜索。搜索词会发给外部服务，先确认不带客户信息。"""
import os
import re
from hashlib import md5

import httpx

from src.errors import ServiceError


def private(query, order_ids, names=()):
    """带有客户自己的订单号、姓名、邮箱或长串号码时不发送。1080p 这类型号和规格里的数字不算订单号。"""
    lowered, numbers = query.lower(), set(re.findall(r'(?<![A-Za-z0-9])(?<!\d\.)\d+(?![A-Za-z0-9]|\.\d)', query))
    return bool(any(n and n.lower() in lowered for n in names) or {str(i) for i in order_ids} & numbers or re.search(r'\S@\S|\d{8,}', query))


def search_web(query):
    """返回网页列表；查不到时抛出可以告诉客户的原因。"""
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        raise ServiceError('没有配置密钥，不能联网查询。', 'WEB_UNAVAILABLE')
    base = os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com').rstrip('/').removesuffix('/v1')
    for attempt in range(2):
        try:
            response = httpx.post(base + '/v1/tools/search', headers={'Authorization': 'Bearer ' + key}, json={'query': query.strip()[:128], 'count': 5, 'need_content': False}, timeout=10)
            response.raise_for_status()
            return [{'id': 'WEB-' + md5(r['url'].encode()).hexdigest()[:4].upper(), 'kind': 'web', 'title': r['title'], 'url': r['url'], 'content': (r.get('summary') or r.get('snippet') or '')[:900], 'date': r.get('date') or ''}
                for r in response.json().get('results', [])]
        except (httpx.HTTPError, ValueError) as exc:
            passing = not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code == 429 or exc.response.status_code >= 500
            if attempt or not passing:
                raise ServiceError('这次没能联网查到。', 'WEB_UNAVAILABLE') from exc
