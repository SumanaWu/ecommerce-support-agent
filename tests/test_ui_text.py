"""界面里的每一句中文都要有英文翻译，并且占位符一致。"""
import ast
from pathlib import Path
import re

from src.capabilities import CAPABILITIES
from src.errors import MESSAGES
from src.preferences import NAMES, SYNONYMS
from ui.i18n import EN

ROOT = Path(__file__).resolve().parents[1]
# 不经过翻译的内容：语言切换本身、正则、示意图说明和触发词。
SKIP = {'Language / 界面语言', '中文', '、', '服务台与包裹'}


def interface_strings():
    for path in [ROOT / 'app.py', *(ROOT / 'ui').rglob('*.py')]:
        if path.name in {'i18n.py', 'art.py'}:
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
    values = {name for options in SYNONYMS.values() for name, _ in options}
    assert not ({*NAMES.values(), *values, *MESSAGES} - set(EN))
    assert all(c.label_en and not re.search(r'[\u4e00-\u9fff]', c.label_en) for c in CAPABILITIES.values())


def test_placeholders_match():
    for source, target in EN.items():
        assert sorted(re.findall(r'\{\d\}', source)) == sorted(re.findall(r'\{\d\}', target)), source
