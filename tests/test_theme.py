"""颜色只有一个出处：页面与组件引用变量，Streamlit 配置与变量一致，常用文字组合达到可读对比度。"""
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
COLORS = dict(re.findall(r'--([\w-]+): (#[0-9A-F]{6})', (ROOT / 'ui/theme.css').read_text()))


def test_config_uses_theme_colors():
    theme = tomllib.loads((ROOT / '.streamlit/config.toml').read_text())['theme']
    names = {'primaryColor': 'leaf', 'backgroundColor': 'page', 'secondaryBackgroundColor': 'mist', 'textColor': 'ink', 'borderColor': 'line', 'linkColor': 'leaf', 'codeBackgroundColor': 'mist'}
    assert {k: theme[k] for k in names} == {k: COLORS[v] for k, v in names.items()}
    assert theme['sidebar']['backgroundColor'] == COLORS['wash']


def test_styles_only_use_known_variables():
    for path in (ROOT / 'ui').rglob('*.css'):
        text = path.read_text()
        used, own = set(re.findall(r'var\(--([\w-]+)', text)), set(re.findall(r'--([\w-]+):', text))
        known = own | set(re.findall(r'--([\w-]+):', (ROOT / 'ui/theme.css').read_text())) | {'i', 'run', 'a', 'b', 'at', 'n', 'w', 'x', 'y', 't', 'd', 'done'}  # 由程序写在元素上
        assert used <= known, (path.name, used - known)


def contrast(a, b):
    def light(color):
        parts = [int(COLORS[color][i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= .03928 else ((p + .055) / 1.055) ** 2.4 for p in parts)
        return .2126 * r + .7152 * g + .0722 * b
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + .05) / (low + .05)


def test_text_is_readable():
    pairs = [('ink', 'page'), ('ink', 'wash'), ('ink', 'apricot'), ('ink', 'peach'), ('ink', 'peach-deep'), ('muted', 'page'), ('muted', 'wash'), ('muted', 'paper'), ('leaf', 'paper'), ('leaf', 'page'),
        ('leaf-deep', 'wash'), ('paper', 'leaf'), ('rust', 'apricot-soft'), ('rust', 'paper'), ('blue', 'paper'), ('blue', 'fog'), ('ink', 'fog'), ('ink', 'butter'), ('ink', 'rose'), ('leaf-deep', 'mist'), ('rust', 'apricot'), ('honey', 'butter'), ('berry', 'rose'), ('muted', 'mist'), ('muted', 'fog'), ('muted', 'butter')]
    assert {p: round(contrast(*p), 2) for p in pairs if contrast(*p) < 4.5} == {}
