"""后台管理组件：画像和实时流程是同一套样式的两块，分开挂载，流程每秒刷新时不会打断正在改的画像。"""
from ui.components import build


def admin(data, key, on_do=lambda: None):
    return build('admin', '<div class="admin sheet"></div>', 'sheet.css')(data=data, key=key, on_do_change=on_do)
