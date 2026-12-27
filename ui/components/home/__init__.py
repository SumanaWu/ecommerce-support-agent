"""首页组件：传送带、六个方向、客服的问候和推荐。点一条方向或一件推荐就等于把那句话发出去。"""
from ui.components import build


def home(data, key, on_ask, on_again):
    return build('home', '<div class="home"></div>')(data=data, key=key, on_ask_change=on_ask, on_again_change=on_again)
