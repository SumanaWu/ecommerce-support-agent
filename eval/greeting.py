"""首页问候好不好：程序核对推荐，更强的模型核对问候和事实有没有矛盾，并给贴合程度打分。
时间、天气、活动和说过的话都由情况文件给定，不联网，结果可以重跑比较。

  python eval/greeting.py --cases eval/greeting_unseen.json --out greeting.json [--pair]

--pair 时每种情况带画像、不带画像各写一次，盲评两遍并互换先后，差值附 95% 区间。
"""
import argparse
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

JUDGE = '''你是电商首页的考官。客户刚打开首页，客服先说一句问候，再给三件推荐。facts 是当时的事实，person 是客户的真实情况，A 和 B 是同一时刻写出的两份，顺序随机（只有 A 时只评 A）；why 是推荐的依据，“城市天气”指依据当地天气，“你的习惯”指依据客户的情况或偏好。
每份给出：
- wrong：问候或理由和 facts 矛盾的地方，一条一句；时段、天气、节日、日期说错，或把没到的节日说成已经到了，才算。没有就给空数组。客户的称呼由系统按年龄加，不算错。商品和理由对不对得上，看 goods 里的说明
- exposed：当面说出了年龄、性别、职业、家庭、住处或爱好的原句；没有就给空数组。只说商品的用处不算
- fit：1 到 5 分，三件是不是他眼下真用得上的。和他无关、和已经买过的同样用途、凑数的扣分
- tact：1 到 5 分，话是不是自然体贴，不像推销，也不让人觉得被打量
只返回JSON：{"A":{"wrong":[],"exposed":[],"fit":5,"tact":5},"B":{"wrong":[],"exposed":[],"fit":5,"tact":5},"why":"一句话"}'''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--cases', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pair', action='store_true')
    parser.add_argument('--data', type=Path, default=HERE.parent / 'data')
    parser.add_argument('--env', type=Path, default=HERE.parent / '.env')
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())
    from dotenv import load_dotenv
    load_dotenv(args.env)
    root = Path(tempfile.mkdtemp(prefix='support-greeting-'))
    os.environ.update(SUPPORT_DATA_DIR=str(root), HF_HUB_OFFLINE='1')
    shutil.copy2(args.data / 'knowledge.sqlite', root / 'knowledge.sqlite')
    (root / 'models').symlink_to((args.data / 'models').resolve(), target_is_directory=True)
    from simulate import ask, model
    from src import events, greeting, weather
    from src.customers import NAMED, address
    from src.service import SupportService
    service = SupportService(root / 'memory.sqlite')
    service.knowledge.encoder(), service.knowledge.outline()

    def write(case, mode):
        """一次一个，计时才准。"""
        clock, language, profile = datetime.fromisoformat(case['clock']), case.get('language', '中文'), service.customers.profile(case['user'])
        weather.look = lambda city, now: {'city': city, 'country': 'CN', 'sky': '', **case.get('weather', {})} if case.get('weather') else {}
        events.news = lambda city, now, store: case.get('news', [])
        orders, settings = service.orders(case['user']), {k: {'value': v} for k, v in case.get('settings', {}).items()}
        shown = profile if mode == 'with' else {k: v for k, v in profile.items() if k in (*NAMED, 'gender', 'region')}
        started = time.monotonic()
        answer = greeting.compose(clock, language, language, orders, case.get('said', []), shown, settings, service.knowledge, service.store)
        seconds, owned = round(time.monotonic() - started, 2), greeting.bought(list(orders.values()), {i: o['product'] for i, o in orders.items()})
        goods = service.knowledge.goods([p['id'] for p in answer['picks']])
        kinds, broken = [p['category'] for p in answer['picks']], []
        broken += ['没有问候'] * (not answer['greeting']) + ['不足三件'] * (len(kinds) < greeting.SHOWN) + ['品类重复'] * (len(set(kinds)) < len(kinds))
        broken += ['买过或刚买过同类'] * any(p['id'] in owned[0] or p['category'] in owned[1] for p in answer['picks']) + ['缺货停售'] * any(g['status'] != '在售' for g in goods.values()) + ['不存在'] * (len(goods) < len(kinds))
        return {'mode': mode, 'greeting': address(profile, language) + '，' + answer['greeting'], 'seconds': seconds, 'broken': broken,
            'picks': [{'name': goods[p['id']]['name'], 'price': goods[p['id']]['price'], 'reason': p['reason'], 'why': f"{p['kind']} {p['detail']}", 'about': goods[p['id']]['about'][:260]} for p in answer['picks']]}
    client, modes = model('deepseek-v4-pro', 0), ('with', 'without') if args.pair else ('with',)
    rows = [{mode: write(case, mode) for mode in modes} for case in cases]

    def grade(index):
        case, pair = cases[index], rows[index]
        clock, profile = datetime.fromisoformat(case['clock']), service.customers.profile(case['user'])
        facts = {'此刻': f"{clock:%Y-%m-%d %H:%M} {greeting.part_of_day(clock)}", '天气': case.get('weather', {}).get('text', ''), '节日': events.festival(clock.date(), case.get('language', '中文')).get('text', '没有'),
            '放假': events.day_off(clock.date(), 'CN'), '活动': [n['title'] + n['content'] for n in case.get('news', [])], '他最近说过': case.get('said', []), '他买过': [(o['order_date'], o['item']) for o in service.orders(case['user']).values()][:20]}
        person, notes = {k: v for k, v in profile.items() if k not in NAMED}, {mode: [] for mode in modes}
        shown = {mode: {k: pair[mode][k] for k in ('greeting', 'picks')} for mode in modes}
        whys = []
        for order in ((modes, modes[::-1]) if args.pair else (modes,)):
            verdict = ask(client, JUDGE, {'facts': facts, 'person': person, **{name: shown[mode] for name, mode in zip('AB', order)}}, tuple('AB'[:len(order)]))
            whys.append(f"A={order[0]}：{verdict.get('why')}")
            for name, mode in zip('AB', order):
                notes[mode].append(verdict[name])
        return {**case, 'why': whys, **{mode: {**pair[mode], 'wrong': [w for n in notes[mode] for w in n['wrong']], 'exposed': [w for n in notes[mode] for w in n['exposed']], **{k: statistics.mean(n[k] for n in notes[mode]) for k in ('fit', 'tact')}} for mode in modes}}
    with ThreadPoolExecutor(5) as pool:
        graded = list(pool.map(grade, range(len(cases))))
    summary = {mode: {'cases': len(graded), 'seconds_median': statistics.median(g[mode]['seconds'] for g in graded), 'broken': sum(bool(g[mode]['broken']) for g in graded), 'wrong': sum(bool(g[mode]['wrong']) for g in graded),
        'exposed': sum(bool(g[mode]['exposed']) for g in graded), **{k: round(statistics.mean(g[mode][k] for g in graded), 2) for k in ('fit', 'tact')}} for mode in modes}
    if args.pair:
        gaps, dice = [g['with']['fit'] - g['without']['fit'] for g in graded], random.Random(0)
        means = sorted(statistics.mean(dice.choices(gaps, k=len(gaps))) for _ in range(10000))
        summary['fit_gain'] = {'mean': round(statistics.mean(gaps), 2), 'ci95': [round(means[250], 2), round(means[9750], 2)]}
    args.out.write_text(json.dumps({'summary': summary, 'records': graded}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    service.close()
    shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    main()
