"""输入框里预测的下一句：按 Tab 或点“填入”把它放进输入框，发不发仍由客户决定。"""
from ui.components import build


def nextline(data, key):
    return build('nextline', '<span></span>')(data=data, key=key)
