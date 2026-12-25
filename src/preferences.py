"""偏好的确定性处理：同义规范化、明确/观察核对、冲突合并与过期判断。模型只负责提取，不决定是否生效。"""
import os
import re
from datetime import datetime, timedelta, timezone

STYLE_KEYS = ('detail', 'format', 'language', 'tone')
SHOPPING = ('shopping_brand', 'shopping_category', 'shopping_budget')
NAMES = {'detail': '回答详略', 'format': '内容组织', 'language': '回复语言', 'tone': '语气',
    'shopping_brand': '常选品牌', 'shopping_category': '关注品类', 'shopping_budget': '购物预算'}

ENGLISH = {'回答详略': 'Level of detail', '内容组织': 'Structure', '回复语言': 'Reply language', '语气': 'Tone', '常选品牌': 'Preferred brand',
    '关注品类': 'Category of interest', '购物预算': 'Budget', '简洁': 'Brief', '详细': 'Detailed', '先结论后解释': 'Conclusion first', '表格': 'Tables',
    '分步骤': 'Step by step', '列表': 'Bullet points', '英文': 'English', '中文': 'Chinese', '不用表情': 'No emoji', '可用表情': 'Emoji welcome',
    '友好': 'Friendly', '正式': 'Formal', '自然': 'Casual'}

_NO = r'(?:不|别|勿|无|禁|\bno\b|don.?t|without|avoid)'
SYNONYMS = {
    'detail': [('简洁', r'简洁|简短|简单|精简|简要|短一[点些]|少说|brief|short|concise|succinct'),
        ('详细', r'详细|详尽|具体|细一[点些]|讲细|说细|细致|深入|detail|thorough|in.depth|elaborate')],
    'format': [('先结论后解释', r'先[^，。]{0,6}结论|结论[^，。]{0,4}(?:先|前|开头)|conclusion.{0,12}first|lead with|bottom line'),
        ('表格', r'表格|table'), ('分步骤', r'分步|步骤|逐步|step'), ('列表', r'列表|清单|要点|分点|条列|bullet|\blists?\b')],
    'language': [('英文', r'英文|英语|english'), ('中文', r'中文|汉语|普通话|chinese|mandarin')],
    'tone': [('不用表情', _NO + r'.{0,8}(?:表情|emoji)'), ('可用表情', r'表情|emoji'), ('友好', r'友好|温和|亲切|热情|friendly|warm'),
        ('正式', r'正式|专业|严谨|formal|professional'), ('自然', r'自然|随和|轻松|casual|natural')],
}
CATEGORIES = [('耳机', r'耳机|headphones?|headsets?'), ('降噪耳塞', r'耳塞|earbuds?'), ('机械键盘', r'机械键盘|mechanical keyboards?'), ('键盘', r'键盘|keyboards?'),
    ('鼠标', r'鼠标|mouse|mice'), ('摄像头', r'摄像头|webcams?|cameras?'), ('蓝牙音箱', r'音箱|speakers?'), ('扩展坞', r'扩展[坞屋]|拓展坞|\bhubs?\b'), ('升降桌', r'升降桌|standing desks?'),
    ('台灯', r'台灯|desk lamps?'), ('笔记本支架', r'支架|laptop stands?'), ('保温杯', r'保温杯|thermos'), ('空气净化器', r'净化器|purifiers?'), ('空气炸锅', r'炸锅|air fryers?')]
_DIGITS = {c: i for i, c in enumerate('零一二三四五六七八九')} | {'两': 2}

SIGNAL = re.compile(r'记住|记得|记一?下|记着|以后|今后|往后|日后|每次|从今|平时|平常|通常|一般|一向|习惯|喜欢|偏好|偏爱|始终|总是|一直|长期|忘记|忘掉|不要再|别再|删掉|取消.{0,8}(?:偏好|设置|语气|记忆)|预算|关注|常买|'
    r'\b(?:always|usually|normally|typically|prefer|remember|forget|from now on|going forward|habit|like|favou?rite|budget|keep in mind|in (?:the )?future|every time|each time)\b', re.I)
EXPLICIT = re.compile(r'记住|记一?下|记着|往后|日后|每次都|以后(?!\s*(?:还|能|再说|可以|怎))|今后|从今|始终|(?:长期|默认)[^，。]{0,12}(?:改|设|为|用)|(?:改|设|存)[^，。]{0,4}长期|\b(?:always|remember|from now on|going forward|keep in mind|in (?:the )?future|every time)\b', re.I)
TEMPORARY = re.compile(r'这一?次|本次|这回|今天先|暂时|只是(?:今天|现在)|不要(?:保存|记住)|别(?:保存|记住)|不(?:要)?(?:修?改)[^，。]{0,4}长期|\b(?:this time|for now|just once|today only)\b', re.I)
OTHERS = re.compile(r'朋友|同事|同学|老板|客户他|我(?:妈|爸|哥|姐|弟|妹|老公|老婆|妻子|丈夫|孩子|女儿|儿子|家人|奶奶|爷爷)|(?<!其)他(?:们)?(?!的话)|她|送给|\b(?:my (?:friend|mom|mother|dad|father|wife|husband|colleague|boss|son|daughter)|he|she|they|his|her)\b', re.I)


def chinese_number(text):
    """解析千以内常见中文数字；无法识别返回 None。"""
    total, digit = 0, 0
    for char in text:
        if char in _DIGITS:
            digit = _DIGITS[char]
        elif char in '十百千万':
            total += (digit or 1) * {'十': 10, '百': 100, '千': 1000, '万': 10000}[char]
            digit = 0
        else:
            return None
    return total + digit if text else None


def _budget(value, quote):
    text = value if re.search(r'\d|[百千万]', value) else value + ' ' + quote
    numbers = [int(float(n.replace(',', ''))) for n in re.findall(r'\d[\d,]*(?:\.\d+)?', text)]
    numbers = numbers or [n for n in (chinese_number(m) for m in re.findall(r'[零一二两三四五六七八九十百千万]{2,}', text)) if n]
    if not numbers:
        return value.strip()
    whole = value + ' ' + quote
    category = next((name for name, pattern in CATEGORIES if re.search(pattern, value, re.I)), None) or next(
        (name for name, pattern in CATEGORIES if re.search(pattern, quote, re.I)), '')
    currency = '美元' if re.search(r'美元|美金|\$|dollars?|usd', whole, re.I) else '元' if re.search(r'元|块|人民币|rmb|yuan|¥', whole, re.I) else ''
    if len(numbers) > 1 and re.search(r'\d\s*(?:-|–|~|到|至|to)\s*\d', text):
        return f'{category}{numbers[0]}–{numbers[1]}{currency}'
    sign = '≥' if re.search(r'以上|不低于|至少|at least|over', text, re.I) else '约' if re.search(r'左右|大约|around|about', text, re.I) else '≤'
    return f'{category}{sign}{numbers[-1]}{currency}'


def canonical(key, value, quote=''):
    """返回 (类别, 规范值)。模型放错类别时由同义词表纠正。"""
    value = ' '.join(str(value).split())
    if key in STYLE_KEYS:
        for candidate in (key, *(k for k in ('language', 'format', 'tone', 'detail') if k != key)):
            for name, pattern in SYNONYMS[candidate]:
                if re.search(pattern, value, re.I):
                    return candidate, name
        return key, value
    if key == 'shopping_budget':
        return key, _budget(value, quote)
    if key == 'shopping_category':
        return key, next((name for name, pattern in CATEGORIES if re.search(pattern, value, re.I)), re.sub(r'(?:类)?(?:商品|产品)$', '', value))
    if key == 'shopping_brand':
        match = re.search(r'(?:品牌|brand)\s*([A-Za-z0-9]+)', value, re.I)
        return key, '品牌' + match[1].upper() if match else re.sub(r'^(?:偏好|喜欢|偏爱|常买)', '', value)
    return key, value


def _clause(message, evidence):
    """证据所在的完整分句，用于判断临时要求和他人偏好。"""
    start = message.find(evidence)
    left = max((message.rfind(c, 0, start) for c in '。！？!?；;\n.'), default=-1) + 1
    ends = [i for i in (message.find(c, start + len(evidence)) for c in '。！？!?；;\n') if i >= 0]
    return message[left:min(ends)] if ends else message[left:]


def refine(candidates, message):
    """核对模型提取的候选，返回 (采用, 放弃及原因)。"""
    accepted, dropped = {}, []
    remembered = re.search(r'记住|记一?下|记着|\bremember\b', message, re.I) and not re.search(r'(?:不要|别|不用)记', message)
    for item in candidates:
        clause = _clause(message, item['evidence'])
        if item['operation'] == 'set':
            if OTHERS.search(clause):
                dropped.append({**item, 'reason': '他人的偏好'})
                continue
            explicit = bool(EXPLICIT.search(clause) or remembered)
            if TEMPORARY.search(clause) or TEMPORARY.search(message) and not explicit:
                dropped.append({**item, 'reason': '仅本次要求'})
                continue
            key, value = canonical(item['key'], item['value'], clause)
            item = {**item, 'key': key, 'value': value, 'origin': 'explicit' if explicit else 'observed'}
        item['position'] = message.rfind(item['evidence'])
        old = accepted.get(item['key'])
        if old and old['value'] != item['value']:
            if old['origin'] == item['origin'] == 'observed':
                dropped += [{**old, 'reason': '同轮观察互相矛盾'}, {**item, 'reason': '同轮观察互相矛盾'}]
                accepted[item['key']] = {**old, 'conflict': True}
                continue
            newer = (item['origin'] == 'explicit', item['position']) > (old['origin'] == 'explicit', old['position'])
            dropped.append({**(old if newer else item), 'reason': '同轮有更明确或更新的要求'})
            if not newer:
                continue
        elif old and old['origin'] == 'explicit':
            continue
        accepted[item['key']] = item
    kept = [{k: v for k, v in i.items() if k != 'position'} for i in accepted.values() if not i.get('conflict')]
    return kept, [{k: v for k, v in i.items() if k != 'position'} for i in dropped]


def days(name, default):
    return timedelta(days=int(os.environ.get(name) or default))


def parse_time(value):
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def recent(created_at, reference, window):
    return parse_time(reference) - parse_time(created_at) <= window


def effective(profile):
    """合并手动设置与已生效偏好，每类只输出一个结果：明确设置按时间较新者生效，观察结果只补空缺。"""
    result = {}
    for item in (profile or {}).get('learned_preferences', []):
        if item.get('status', 'active') != 'active':
            continue
        key, value = canonical(item['key'], item['value'])
        entry = {'value': value, 'origin': item.get('origin', 'explicit'), 'updated_at': item.get('updated_at', '')}
        old = result.get(key)
        if not old or (entry['origin'] == 'explicit', entry['updated_at']) > (old['origin'] == 'explicit', old['updated_at']):
            result[key] = entry
    tone = (profile or {}).get('tone')
    if tone:
        key, value = canonical('tone', tone)
        old, when = result.get(key), profile.get('manual_updated_at', '')
        if not old or old['origin'] == 'observed' or parse_time(when) >= parse_time(old['updated_at']):
            result[key] = {'value': value, 'origin': 'manual', 'updated_at': when}
    return result


def for_prompt(profile):
    """交给模型的最小偏好数据：不含证据原话、候选和联系方式。"""
    return {NAMES[key]: item['value'] for key, item in effective(profile).items()}


_PROMISE = re.compile(r"记住|记下|补记|保存|之后|以后|今后|往后|下次|接下来|优先|\b(?:remember|noted?|saved?|from now on|going forward|next time|in (?:the )?future|I'll (?:keep|use|make|prioriti[sz]e))\b", re.I)
_CLAIM = re.compile(r"^(?!.*(?:[不没无别？?吗]|n't|\bnot\b)).*(?:(?:已经?|会|我|帮你|为你)[^，。！？]{0,6}(?:记住|记下|保存)|\bI(?:'ll|'ve| will| have)? (?:remember|noted|saved))", re.I)

# 没有保存却承诺今后一直这样做。
_FUTURE = re.compile(r'(?:以后|往后|今后|日后|之后)[^，。！？]{0,12}(?:尽量|都会|都用|都按|都先|会用|会先|保持)|\b(?:from now on|going forward)\b', re.I)


def outcomes(candidates, rows, required, english=False):
    """每条候选实际有没有生效，用一句话说明。rows 是写入后的偏好。"""
    say = (lambda zh, en, *v: en.format(*(ENGLISH.get(x, x) for x in v))) if english else (lambda zh, en, *v: zh.format(*v))
    notes, saved = [], {r['key']: r for r in rows}
    for item in candidates:
        key, row = item['key'], saved.get(item['key'])
        name = NAMES[key]
        if item['operation'] == 'forget':
            notes.append(say('已忘记：{0}。', 'Forgotten: {0}.', name))
        elif not row or row['status'] == 'revoked':
            notes.append(say('{0}这一项你之前要求忘记过，这次没有重新保存。想恢复请说“请记住”。', '{0}: you asked me to forget this earlier, so it was not saved again. Say “please remember” to bring it back.', name))
        elif canonical(key, row['value']) != canonical(key, item['value']):
            notes.append(say('{0}目前是“{1}”，这次的说法先不改动。想换请说“请记住”。', '{0} is currently “{1}” and stays unchanged. Say “please remember” to switch.', name, row['value']))
        elif row['status'] == 'active':
            notes.append(say('已记住：{0}“{1}”。', 'Remembered: {0} “{1}”.', name, row['value'])
                + (say('现有资料没有商品价格，选购时需要你自己核对。', ' Product documents have no prices, so please check them yourself.') if key == 'shopping_budget' else ''))
        else:
            count = min(len(row.get('evidence', [])), required)
            notes.append(say('先观察：{0}“{1}”（{2}/{3}），类似的说法再出现{4}次才会生效。想马上生效请说“请记住”。', 'Watching: {0} “{1}” ({2}/{3}); it takes effect after {4} more similar mentions. Say “please remember” to apply it now.',
                name, row['value'], count, required, required - count))
    return notes


def honest(answer, notes, english=False):
    """是否记住由程序说明：去掉模型对“记住”和今后的承诺，换成实际结果。"""
    if notes:
        kept = [s for s in re.findall(r'[^。！？!?\n]+[。！？!?]?|\n+', answer) if not _PROMISE.search(s)] if not english else [s for s in re.findall(r'[^.!?\n]+[.!?]*\s*|\n+', answer) if not _PROMISE.search(s)]
        return '\n\n'.join(p for p in [''.join(kept).strip(), (' ' if english else '').join(notes)] if p)
    if any(_CLAIM.search(s) or _FUTURE.search(s) for s in re.split(r'(?<=[。！!.])|\n', answer)):
        return answer.rstrip() + ('\n\nThis was not saved as a long-term preference; it only applies to this conversation.' if english else '\n\n这句话没有保存为长期偏好，只在当前会话里有效。')
    return answer
