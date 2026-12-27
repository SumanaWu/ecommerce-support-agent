"""偏好有哪几项、每项能填什么。含义由模型判断，这里只核对格式，并写成人能读懂的话。"""
import json
import os
from datetime import datetime, timedelta, timezone

OBSERVATIONS = 3  # 同一个习惯出现几次后转为长期
CUSTOM_CHARS, TEXT_CHARS, MOST = 150, 60, 20  # 自定义风格与文字的字数上限；多选最多几项
CHOICES = {'detail': {'brief': '简洁', 'full': '详细'}, 'emoji': {'on': '可用', 'off': '不可用'}, 'tone': {'friendly': '友好', 'formal': '正式', 'casual': '自然'},
    'format': {'conclusion': '先说结论', 'steps': '分步骤', 'bullets': '列要点', 'table': '用表格'}}
MANY = {'format', 'shopping_category', 'shopping_brand'}
NAMES = {'detail': '回答详略', 'language': '回复语言', 'emoji': '表情符号', 'format': '内容组织', 'tone': '语气', 'shopping_category': '关注品类', 'shopping_brand': '常选品牌',
    'shopping_budget': '购物预算', 'contact': '联系方式', 'custom': '自定义风格'}

# 页面上的短标签写给客户看，模型读了会当成“可以这样”；给模型的要写明每次怎么做。
ASKS = {'detail': {'brief': '尽量短，一两句说完，只留结论和他必须知道的', 'full': '就他问的这件事讲详细，原因、条件和接下来怎么做都说清楚'},
    'emoji': {'on': '每条回答都放一两个贴切的表情符号，只是报状态或讲规则时也要有', 'off': '一个表情符号都不用'},
    'tone': {'friendly': '亲切热情', 'formal': '正式礼貌，中文里始终用“您”称呼他', 'casual': '自然随意，像朋友聊天'},
    'format': {'conclusion': '第一句就是结论', 'steps': '要他动手做的事，按 1. 2. 3. 分步写', 'bullets': '有两点以上就用“- ”分条列出', 'table': '几样东西并列或比较时用表格'}}
SHOPPING = ('shopping_category', 'shopping_brand', 'shopping_budget')


def clean(key, value):
    """返回这一项的规范值；填不了就抛出 ValueError。"""
    if key not in NAMES:
        raise ValueError('没有这一项偏好')
    if key == 'shopping_budget':
        if not isinstance(value, dict):
            raise ValueError('预算需要写成最低和最高')
        low, high = (None if value.get(k) in {None, ''} else round(float(value[k]), 2) for k in ('min', 'max'))
        if low is None and high is None or (low or 0) < 0 or (high is not None and high < (low or 0)):
            raise ValueError('预算的最高金额不能低于最低金额')
        return {'min': low, 'max': high, 'currency': str(value.get('currency') or '')[:8], 'for': str(value.get('for') or '')[:20]}
    if key in MANY:
        texts = [str(v).strip()[:TEXT_CHARS] for v in (value if isinstance(value, list) else [value])]
        items = list({v.casefold(): v for v in reversed(texts) if v}.values())[::-1]  # 大小写不同算同一个，保留先写的
        if not items or key in CHOICES and not set(items) <= set(CHOICES[key]):
            raise ValueError('没有这个选项')
        return sorted(items, key=list(CHOICES[key]).index) if key in CHOICES else items[:MOST]
    value = ' '.join(str(value).split())
    if key in CHOICES:
        if value not in CHOICES[key]:
            raise ValueError('没有这个选项')
        return value
    limit = CUSTOM_CHARS if key == 'custom' else TEXT_CHARS
    if not value or len(value) > limit:
        raise ValueError(f'内容需要在 {limit} 个字以内')
    return value


def same(a, b):
    """两个值是不是同一个意思：忽略大小写与先后顺序。"""
    plain = lambda v: json.dumps(sorted(map(str.casefold, v)) if isinstance(v, list) else v.casefold() if isinstance(v, str) else v, ensure_ascii=False, sort_keys=True)
    return plain(a) == plain(b)


def amount(value):
    return format(value, 'g') if value < 1e6 else str(round(value))


def readable(key, value):
    """把一个值写成一句短语。"""
    if key == 'shopping_budget':
        low, high, unit = value.get('min'), value.get('max'), value.get('currency', '')
        text = f'{amount(low)}–{amount(high)}{unit}' if low and high else f'最多 {amount(high)}{unit}' if high is not None else f'至少 {amount(low)}{unit}'
        return (value.get('for', '') + ' ' + text).strip()
    names = CHOICES.get(key, {})
    return '、'.join(names.get(v, v) for v in value) if isinstance(value, list) else names.get(value, value)


def instruction(key, value):
    """把一项回答偏好写成给模型的明确要求。"""
    return '；'.join(ASKS[key][v] for v in (value if isinstance(value, list) else [value])) if key in ASKS else value


def merge(key, old, new):
    """学到的新内容怎样并入已有设置：品类、品牌和自定义风格是追加，其余是替换。"""
    if old is None or key not in {'shopping_category', 'shopping_brand', 'custom'}:
        return new
    if key == 'custom':
        return old if new in old else new if old in new or len(old) + len(new) + 1 > CUSTOM_CHARS else f'{old}；{new}'
    return clean(key, [*old, *(v for v in new if v not in old)])


def window():
    """习惯在多少天内累计才算数。"""
    return timedelta(days=int(os.environ.get('SUPPORT_HABIT_DAYS') or 60))


def moment(value):
    value = datetime.fromisoformat(value) if isinstance(value, str) else value
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
