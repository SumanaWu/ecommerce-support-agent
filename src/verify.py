"""回答中的可核对事实：金额、期限和日期必须能在本轮依据中找到。找不到的请主控改一次，不直接删改回答。"""
import itertools
import re

_DIGITS = {c: i for i, c in enumerate('零一二三四五六七八九')} | {'两': 2}
_WORDS = {w: i for i, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve'.split())} | {'fifteen': 15, 'thirty': 30}
_NUMBER = r'\d+(?:,\d{3})*(?:\.\d+)?'
MONEY = re.compile(rf'(?:[¥$€£]\s*({_NUMBER}))|({_NUMBER})\s*(?:元|美元|块钱|yuan|dollars?|usd|rmb)|(?<![\d.])(\d+\.\d{{2}})(?![\d.])', re.I)
PERIOD = re.compile(rf'(?<![\d.\-–~至到月])({_NUMBER}|[二两三四五六七八九十]+|\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|thirty)\b)[\s-]*(?:个)?\s*'
    r'(?:自然日|工作日|小时|日内|日|天|个月|年|(?:business |calendar |working )?days?|hours?|months?|years?)', re.I)
DATE = re.compile(r'\d{4}\s*[-年/]\s*\d{1,2}\s*[-月/]\s*\d{1,2}')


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


def number(text):
    text = text.lower().replace(',', '')
    if text in _WORDS:
        return float(_WORDS[text])
    try:
        return float(text)
    except ValueError:
        value = chinese_number(text)
        return float(value) if value is not None else None


def numbers(text):
    found = {number(m) for m in re.findall(_NUMBER, text)}
    found |= {number(m) for m in re.findall(r'[一二两三四五六七八九十百]+', text)}
    found |= {number(m) for m in re.findall(r'\b(?:' + '|'.join(_WORDS) + r')\b', text, re.I)}
    return found - {None}


def unsupported(answer, evidence):
    """返回在依据中找不到的说法；允许由两个已知金额相加减得到的差额与合计。"""
    known = numbers(evidence)
    amounts = sorted({float(v) for v in re.findall(r'(?<![\d.])\d+\.\d{1,2}(?![\d.])', evidence)})
    derived = {round(abs(a - b), 2) for a, b in itertools.combinations(amounts, 2)} | {round(a + b, 2) for a, b in itertools.combinations(amounts, 2)}
    derived.add(round(sum(amounts), 2))
    problems = []
    for match in MONEY.finditer(answer):
        value = number(next(g for g in match.groups() if g))
        if value not in known and value not in derived:
            problems.append(match[0].strip())
    for match in PERIOD.finditer(answer):
        value = number(match[1])
        if value is not None and value not in known:
            problems.append(match[0].strip())
    dates = {tuple(map(int, re.findall(r'\d+', d))) for d in DATE.findall(evidence)}
    problems += [d for d in DATE.findall(answer) if tuple(map(int, re.findall(r'\d+', d))) not in dates]
    return list(dict.fromkeys(problems))
