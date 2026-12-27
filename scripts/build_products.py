"""由 knowledge/catalog 里的两张表生成商品说明和清单。增删改商品只改表，再运行一次：

  python -m scripts.build_products
"""
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'knowledge'
PER_CATEGORY = 5
STATES = {'在售': '', '缺货': '目前缺货。', '停售': '已经停售。'}
WARRANTY = {'0': '不设保修，质量问题按平台售后规则处理。', '食品': '保质期见包装，变质或包装破损按平台售后规则处理。'}


def table(name):
    with (ROOT / 'catalog' / name).open(encoding='utf-8', newline='') as file:
        return list(csv.DictReader(file))


def check(categories, products):
    """数量、品牌和雷同都在这里把关，有问题就不生成。"""
    known, groups, problems = {c['品类'] for c in categories}, defaultdict(list), []
    if len({p['编号'] for p in products}) != len(products):
        problems.append('商品编号重复')
    for product in products:
        groups[product['品类']].append(product)
        if product['状态'] not in STATES or float(product['标价']) <= 0:
            problems.append(f"{product['编号']} 的状态或标价不对")
    problems += [f'{c} 没有写进品类表' for c in groups.keys() - known]
    for category in known:
        rows = groups[category]
        plain = {re.sub(r'[\d.]+|[一-龥]?色', '', p['名称'] + p['规格']) for p in rows}
        if not len(rows) == len({p['品牌'] for p in rows}) == len(plain) == PER_CATEGORY:
            problems.append(f'{category} 应该正好有 {PER_CATEGORY} 款，品牌各不相同，去掉数字和颜色后也不雷同')
    if problems:
        raise SystemExit('\n'.join(problems))


def title(brand, name):
    """中文品牌接中文名不留空，碰到字母或数字就空一格。"""
    return brand + (' ' if brand[-1].isascii() or name[0].isascii() else '') + name


def returns(category):
    """没有特别要求的不写；写了的，签收七日内也不直接退款，和 src/returns.py 的判断一致。"""
    need = category['退货要求']
    return f'退货要求：{need}，签收七日内也是先记录申请、等审核回复。' if need else ''


def page(product, category):
    months = category['保修月数']
    questions = category['常见问题'].replace('；；', '\n')
    return f'''# {product['编号']} {title(product['品牌'], product['名称'])}

> 演示数据：品牌和型号真实存在，标价、库存状态和部分细节是模拟的，以品牌官方说明为准。

标价：{product['标价']}。{STATES[product['状态']]}
规格：{product['规格']}。
适合：{product['亮点']}。
提醒：{product['提醒']}。
标价是现在的价格，订单金额以下单时付的为准。没有注明缺货或停售的都在售，不提供具体库存数量。

## 限制、保养与保修
{category['限制']}{category['保养']}
{WARRANTY.get(months) or f'保修{months}个月，耗材正常损耗和人为损坏除外。'}七日无理由退货按平台规则和商品状态判断。{returns(category)}
包装包含商品本体、规格里写明的配件和说明书，没有写到的耗材、电池和安装服务不在内。开箱时逐项核对，缺件请保留包装和照片。出现破损、漏液、异味或异常发热时停用。

## 什么时候用得上，怎么选
{category['什么时候用得上']}
{category['选购要点']}

## 常见问题
{questions}

## 遇到问题先这样试
{category['遇到问题']}
仍没有解决就停用，带上照片或视频申请售后。
'''


def main():
    categories, products = table('categories.csv'), table('products.csv')
    check(categories, products)
    about, manifest = {c['品类']: c for c in categories}, json.loads((ROOT / 'manifest.json').read_text())
    for old in (ROOT / 'products').glob('SKU-*.md'):
        old.unlink()
    items, documents = [], [d for d in manifest['documents'] if d['kind'] == 'policy']
    for p in sorted(products, key=lambda p: int(p['编号'][4:])):
        number, category = p['编号'], about[p['品类']]
        (ROOT / 'products' / f'{number}.md').write_text(page(p, category), encoding='utf-8')
        facts = {'brand': p['品牌'], 'price': float(p['标价']), 'status': p['状态']}
        english = f"{p['品牌英文']} {p['英文名']}"
        items.append({'id': number, 'name': title(p['品牌'], p['名称']), 'name_en': english, 'style': p['名称'], 'style_en': p['英文名'], 'brand_en': p['品牌英文'], 'category': p['品类'], **facts, 'aliases': [p['名称'], p['英文名'], english]})
        documents.append({'id': number, 'file': f'products/{number}.md', 'title': title(p['品牌'], p['名称']), 'kind': 'product', 'category': p['品类'], 'department': category['大类'], 'version': '模拟版3', 'product_id': number, **facts})
    (ROOT / 'manifest.json').write_text(json.dumps({'products': items, 'shelves': [{'category': c['品类'], 'text': c['什么时候用得上'] + c['选购要点']} for c in categories], 'documents': documents}, ensure_ascii=False, indent=1) + '\n')
    print(f'{len(categories)} 个品类，{len(items)} 件商品')


if __name__ == '__main__':
    main()
