"""界面里的每一句中文都要有英文翻译，并且占位符一致。"""
import ast
from pathlib import Path
import re

from src import slips, tools
from src.agents.desk import TOOLS
from src.agents.team import EXPERTS
from src.backend.seed import CUSTOMERS
from src.customers import TRAITS
from src.errors import FAILURES
from src.payment_methods import PAYMENT_METHODS
from src.preferences import CHOICES, NAMES
from ui.i18n import EN

ROOT = Path(__file__).resolve().parents[1]
# 不经过翻译的内容：语言切换本身、正则、示意图说明和触发词。
SKIP = {'Language / 界面语言', '中文', '、', '服务台与包裹'}


def interface_strings():
    for path in [ROOT / 'app.py', *(ROOT / 'ui').rglob('*.py')]:
        if path.name in {'i18n.py', 'art.py', 'belt.py'}:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        documented = [n for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))]
        docs = {id(n.body[0].value) for n in documented if n.body and isinstance(n.body[0], ast.Expr)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs and re.search(r'[\u4e00-\u9fff]', node.value) and not re.search(r'[\\^$]', node.value):
                yield path.name, node.value


def test_every_interface_string_is_translated():
    missing = {(name, text) for name, text in interface_strings() if text not in SKIP and text not in EN}
    assert not missing, missing


def test_backend_text_shown_in_the_interface_is_translated():
    """状态、偏好、错误原因来自后端，界面上同样要有英文。"""
    shown = {*NAMES.values(), *TRAITS.values(), *(message for _, message in FAILURES.values()), *PAYMENT_METHODS.values(), *slips.KINDS.values(), *(name for options in CHOICES.values() for name in options.values())}
    shown |= {row[k] for row in CUSTOMERS for k in ('identity', 'region')}
    shown |= {name for names in (tools.ORDER, tools.PAYMENT, tools.REFUND) for name in names.values()}
    for module in ('slips', 'tools', 'service', 'storage', 'preferences', 'customers'):
        tree = ast.parse((ROOT / f'src/{module}.py').read_text(encoding='utf-8'))
        raised = [n.exc for n in ast.walk(tree) if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call)]
        shown |= {a.value for call in raised for a in call.args if isinstance(a, ast.Constant)}
    assert not {t for t in shown if re.search(r'[\u4e00-\u9fff]', t)} - set(EN)
    assert all(t.label_en and not re.search(r'[\u4e00-\u9fff]', t.label_en) for t in [*TOOLS.values(), *EXPERTS.values()])


def test_no_unused_translations():
    """删掉界面文案时一起删掉翻译。"""
    code = (ROOT / 'src/backend/samples/customers.csv').read_text(encoding='utf-8') + '\n'.join(p.read_text(encoding='utf-8') for p in [ROOT / 'app.py', *(ROOT / 'ui').rglob('*.py'), *(ROOT / 'src').rglob('*.py')] if p.name != 'i18n.py') + (ROOT / 'knowledge/manifest.json').read_text(encoding='utf-8') + (ROOT / 'ui/i18n.py').read_text(encoding='utf-8').rsplit("'''", 1)[1]
    assert not {text for text in EN if text not in code}


def test_placeholders_match():
    for source, target in EN.items():
        assert sorted(re.findall(r'\{\d\}', source)) == sorted(re.findall(r'\{\d\}', target)), source
