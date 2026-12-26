"""提示词和工具说明只写普遍适用的原则：不出现样例订单、具体商品，也不照抄题库里的句子。"""
import json
from pathlib import Path
import re

from src.agents import lead, memory_agent
from src.agents.desk import HELP, TOOLS
from src.agents.runner import WRAP_UP
from src.agents.team import EXPERTS, FACTS
from src.backend.seed import ORDERS

ROOT = Path(__file__).resolve().parents[1]


def instructions():
    specs = json.dumps([t.spec.model_json_schema() for t in TOOLS.values()] + [lead.ASK.model_json_schema()], ensure_ascii=False)
    return '\n'.join([lead.ROLE, FACTS, HELP, WRAP_UP, memory_agent.PROMPT, specs, *(a.role + a.use for a in EXPERTS.values())])


def test_no_sample_orders_or_products():
    text = instructions()
    names = {p['name'] for p in json.loads((ROOT / 'knowledge/manifest.json').read_text())['products']}
    names |= {re.sub(r'\s*[A-Z]?\d*款$', '', n) for n in names} | {r['item'] for r in ORDERS} | {str(r['order_id']) for r in ORDERS}
    assert not {n for n in names if len(n) > 1 and n in text}


def test_no_sentences_from_the_question_sets():
    text, asked = instructions(), set()

    def collect(value):
        if isinstance(value, dict):
            [collect(v) for v in value.values()]
        elif isinstance(value, list):
            [collect(v) for v in value]
        elif isinstance(value, str) and 6 <= len(value) <= 200:
            asked.add(value.strip())
    for path in (ROOT / 'eval').glob('*.json'):
        collect(json.loads(path.read_text()))
    assert asked and not {s for s in asked if s in text and re.search(r'[\u4e00-\u9fff]{4}', s)}
