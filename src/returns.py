"""商品自己的退货要求。和商品说明出自同一张品类表，程序判断和客服说的才不会两样。"""
import csv
from functools import lru_cache
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / 'knowledge' / 'catalog'


@lru_cache(maxsize=1)
def _needs():
    """{商品编号: 退货要求}，没有特别要求的是空字符串。"""
    def table(name):
        with (CATALOG / name).open(encoding='utf-8', newline='') as file:
            return list(csv.DictReader(file))
    kinds = {c['品类']: c['退货要求'] for c in table('categories.csv')}
    return {p['编号']: kinds[p['品类']] for p in table('products.csv')}


def need(sku):
    """退款前要先核实什么；商品表里没有的商品说不准，也要先核实。"""
    return _needs().get(sku, '要先核实这件商品的退货要求')
