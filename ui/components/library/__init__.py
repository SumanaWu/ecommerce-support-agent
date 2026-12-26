"""资料库组件：把全部资料一次交给浏览器，滑动、搜索和筛选都不再请求后端。"""
from ui.components import build


def library(data, labels, icons, names):
    """渲染资料库。labels 是界面文案，names 是英文界面下的分类名。"""
    return build('library', '<div class="library"></div>')(data={**data, 'labels': labels, 'icons': icons, 'names': names}, key='support_library')
