"""偏好组件：上面是一条条设置，下面是记忆面板。所有改动通过 do 事件交回页面处理。"""
from ui.components import build


def preferences(data, key, on_do):
    return build('preferences', '<div class="prefs sheet"></div>', 'sheet.css')(data=data, key=key, on_do_change=on_do)
