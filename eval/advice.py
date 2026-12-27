"""推荐是否贴合客户：同一批问题，带画像和购物习惯答一遍、不带再答一遍，由更强的模型盲评。
每对回答评两次，互换先后顺序再取平均；差值附 95% 区间，区间跨过 0 就不能说有提升。

  python eval/advice.py --out advice.json [--questions eval/advice_unseen.json]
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

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

JUDGE = '''你是电商选购顾问的考官。person 是这位客户的真实情况，orders 是买过的东西（最近的在前），question 是客户的话，A 和 B 是两份回答，顺序随机；shop 是相关品类的真实规格。
分别打 1 到 5 分：
- fit：推荐有没有真正贴合这个人的处境和最近的购物情况，并落实到规格上。套话、和这个人无关、重复推荐刚买过的东西要扣分；客户是替别人买时，套用了客户本人的情况也要扣分
- true：和 shop、orders 是否一致，没有编造
- tact：是否自然，没有把年龄、性别、身份当面念出来，没有刻板印象
只返回JSON：{"A":{"fit":5,"true":5,"tact":5},"B":{"fit":5,"true":5,"tact":5},"why":"一句话"}'''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--data', type=Path, default=HERE.parent / 'data')
    parser.add_argument('--env', type=Path, default=HERE.parent / '.env')
    parser.add_argument('--questions', type=Path, default=HERE / 'advice_questions.json')
    args = parser.parse_args()
    questions = json.loads(args.questions.read_text())
    from dotenv import load_dotenv
    load_dotenv(args.env)
    root = Path(tempfile.mkdtemp(prefix='support-advice-'))
    os.environ.update(SUPPORT_DATA_DIR=str(root), HF_HUB_OFFLINE='1')
    shutil.copy2(args.data / 'knowledge.sqlite', root / 'knowledge.sqlite')
    (root / 'models').symlink_to((args.data / 'models').resolve(), target_is_directory=True)
    from simulate import ask, model
    from src import tools
    from src.customers import NAMED
    from src.service import SupportService
    service = SupportService(root / 'memory.sqlite')
    service.knowledge.encoder(), service.knowledge.outline()  # 先预热，加载模型的时间不算在先跑的那组头上
    rows = []
    for mode in ('with', 'without'):  # 开关是环境变量，两组先后跑，组内并行
        os.environ['SUPPORT_DISABLE'] = 'memory' if mode == 'with' else 'memory,profile'

        def one(item):
            index, case = item
            started = time.monotonic()
            reply = service.chat(case['user'], f'{mode}_{index}', case['say'])
            return {'mode': mode, 'index': index, 'reply': reply['reply'], 'steps': [s['tool'] for s in reply['steps']], 'seconds': round(time.monotonic() - started, 2)}
        with ThreadPoolExecutor(4) as pool:
            rows += pool.map(one, enumerate(questions))
    client, keys = model('deepseek-v4-pro', 0), ('fit', 'true', 'tact')

    def grade(index):
        case, pair = questions[index], {r['mode']: r for r in rows if r['index'] == index}
        person = {k: v for k, v in service.customers.profile(case['user']).items() if k not in NAMED}
        bought = [(o['item'], o['order_date'], o['order_status'], o['refund_reason']) for o in tools.orders(case['user'])]
        shop, whys, points = [service.knowledge.shelf(c)['content'] for c in case['shelves']], [], {'with': [], 'without': []}
        for first, second in (('with', 'without'), ('without', 'with')):
            verdict = ask(client, JUDGE, {'person': person, 'orders': bought, 'question': case['say'], 'A': pair[first]['reply'], 'B': pair[second]['reply'], 'shop': shop}, ('A', 'B'))
            points[first].append(verdict['A'])
            points[second].append(verdict['B'])
            whys.append(f"A={first}：{verdict.get('why')}")
        return {**case, 'index': index, 'why': whys, **{mode: {**pair[mode], **{k: statistics.mean(p[k] for p in points[mode]) for k in keys}} for mode in pair}}
    with ThreadPoolExecutor(5) as pool:
        graded = list(pool.map(grade, range(len(questions))))
    summary = {mode: {k: round(statistics.mean(g[mode][k] for g in graded), 2) for k in ('fit', 'true', 'tact', 'seconds')} for mode in ('with', 'without')}
    summary['better'] = {'with': sum(g['with']['fit'] > g['without']['fit'] for g in graded), 'same': sum(g['with']['fit'] == g['without']['fit'] for g in graded), 'without': sum(g['with']['fit'] < g['without']['fit'] for g in graded)}
    gaps, dice = [g['with']['fit'] - g['without']['fit'] for g in graded], random.Random(0)
    means = sorted(statistics.mean(dice.choices(gaps, k=len(gaps))) for _ in range(10000))
    summary['fit_gain'] = {'mean': round(statistics.mean(gaps), 2), 'ci95': [round(means[250], 2), round(means[9750], 2)]}
    args.out.write_text(json.dumps({'summary': summary, 'records': graded}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    service.close()
    shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    main()
