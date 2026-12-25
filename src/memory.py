"""对话历史与偏好候选的基本校验。"""
from langchain_core.messages import AIMessage, HumanMessage

SHOPPING_KEYS = {'shopping_brand', 'shopping_category', 'shopping_budget'}
MEMORY_KEYS = {'detail', 'format', 'language', 'tone'} | SHOPPING_KEYS
MEMORY_OBSERVATIONS_REQUIRED = 3


def history_messages(turns):
    """把已完成的轮次转换为模型历史。"""
    return [m for t in turns for m in (HumanMessage(content=t['user']), AIMessage(content=t['reply']))]


def memory_candidates(raw, message):
    """格式不对或没有原话依据的候选直接丢弃。"""
    if not isinstance(raw, list):
        return []
    result = []
    for item in raw[:7]:
        if not isinstance(item, dict):
            continue
        if (item.get('key') not in MEMORY_KEYS or item.get('origin') not in {'explicit', 'observed'}
                or item.get('operation') not in {'set', 'forget'}):
            continue
        value, evidence = item.get('value'), item.get('evidence')
        if item['operation'] == 'forget' and not value:
            value = '已撤销'
        if not isinstance(value, str) or not 0 < len(value) <= 100 or not isinstance(evidence, str) or not evidence or evidence not in message:
            continue
        if item['operation'] == 'forget' and item['origin'] != 'explicit':
            continue
        entry = {**{k: item[k] for k in ('key', 'origin', 'operation', 'evidence')}, 'value': value}
        if entry not in result:
            result.append(entry)
    return result
