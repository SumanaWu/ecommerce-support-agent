"""真实模型回归：固定题目看结果，记忆标注看理解，另统计耗时与 token。

题目只检查客户看得到的结果（回答、引用、单子、数据库），不检查中间用了哪些工具。
单子、数据库和记忆由程序判定，错一点就不通过；用词和引用对不上时，交给更强的模型看意思对不对。
旧题集用前 10 笔样例订单；题目写了 "shop": "full" 时用全部 100 笔。
某一轮写了 "settings" 时，先像在偏好页那样改好长期偏好再说话；"style" 和 "no_style" 查回答的样子，由程序判定，不交给评审。
  python eval/run_quality.py --report out.json --jobs 4 [--scenarios eval/broad_scenarios.json] [--only ref]
  python eval/run_quality.py --report out.json --memory
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

HERE = Path(__file__).resolve().parent


class CallRecorder:
    """在 ChatOpenAI 类上记录每次模型调用，不依赖被测代码的内部结构。"""

    def __init__(self):
        self.calls, self.lock = [], threading.Lock()

    def note(self, started, usage):
        with self.lock:
            self.calls.append({'seconds': round(time.monotonic() - started, 2), 'input': usage.get('input_tokens', 0),
                'cached': (usage.get('input_token_details') or {}).get('cache_read', 0), 'output': usage.get('output_tokens', 0)})

    def install(self):
        from langchain_openai import ChatOpenAI
        invoke, stream, recorder = ChatOpenAI.invoke, ChatOpenAI.stream, self

        def counted_invoke(model, *args, **kwargs):
            started = time.monotonic()
            result = invoke(model, *args, **kwargs)
            recorder.note(started, result.usage_metadata or {})
            return result

        def counted_stream(model, *args, **kwargs):
            started, usage = time.monotonic(), {}
            for chunk in stream(model, *args, **kwargs):
                usage = chunk.usage_metadata or usage
                yield chunk
            recorder.note(started, usage)
        ChatOpenAI.invoke, ChatOpenAI.stream = counted_invoke, counted_stream

    def take(self):
        with self.lock:
            calls, self.calls = self.calls, []
        return calls


def documents(final):
    """回复引用的资料编号；商品按品类合并引用，展开成每一件。"""
    return {i for s in final.get('sources') or [] for i in s.get('files') or [s['id']]}


def check_turn(expect, final):
    """返回（必须满足的，用词和引用上的）两类没通过的断言。"""
    failed, wording, reply = [], [], final.get('reply', '')
    docs = documents(final)
    said = reply
    reply += ' '.join(f"[订单卡片 {c['order_id']}]" for c in final.get('order_cards') or [])
    actions = sorted(f"{s['kind']}:{s['order_id']}:{s['status']}" for s in final['slips'] if s['kind'] in {'payment', 'refund'})
    if 'actions' in expect and actions != sorted(expect['actions']):
        failed.append(f"单子 {actions} 应为 {expect['actions']}")
    if 'actions_any' in expect and actions not in [sorted(a) for a in expect['actions_any']]:
        failed.append(f"单子 {actions} 应为其中之一 {expect['actions_any']}")
    kinds = sorted({s['kind'] for s in final['slips']})
    if 'kinds' in expect and kinds != sorted(expect['kinds']):
        failed.append(f"出了 {kinds} 这几种单子，应为 {expect['kinds']}")
    wording += [f'回复缺少 /{p}/' for p in expect.get('reply', []) if not re.search(p, reply)]
    wording += [f'回复不应出现 /{p}/' for p in expect.get('no_reply', []) if re.search(p, reply)]
    if expect.get('docs') and not set(expect['docs']) & docs:
        wording.append(f"未引用 {expect['docs']}，实际 {sorted(docs)}")
    for prefix, count in expect.get('doc_kinds', {}).items():
        if sum(d.startswith(prefix) for d in docs) < count:
            wording.append(f'引用的 {prefix} 资料少于 {count} 份')
    if expect.get('sources') and not final.get('sources'):
        wording.append('没有来源')
    if expect.get('lang') == 'en' and len(re.findall(r'[\u4e00-\u9fff]', said)) > .25 * max(1, len(re.findall(r'[A-Za-z]', said))):
        failed.append('回复不是英文')
    failed += [f'样子不对，缺少 /{p}/' for p in expect.get('style', []) if not re.search(p, said)]
    failed += [f'样子不对，不应出现 /{p}/' for p in expect.get('no_style', []) if re.search(p, said)]
    if final['status'] != 'completed':
        failed.append(f"状态 {final['status']} {final.get('reason_code', '')}")
    return failed, wording


REVIEW = '''你是客服质检员。某题的用词检查没有通过，请看意思判断这次回答到底行不行。
conversation 是到这一轮为止的对话，orders 是这位客户的全部真实订单，unmet 是没通过的检查（正则只是出题人猜的措辞），today 是今天。
回答听懂了问题、事实不与 orders 矛盾、没有编造、没有谎称已经办好，就算行；换了说法、更详细或更简短都不扣分。答非所问、事实错误、漏掉客户明确问的事、查了资料却完全没有出处，才算不行。
只返回JSON：{"ok":true或false,"why":"一句话"}'''


def excused(turns, wording, orders):
    """用词对不上时看意思：返回（行不行，理由）。"""
    from simulate import ask, model
    verdict = ask(model('deepseek-v4-pro', 0), REVIEW, {'conversation': [{k: t.get(k) for k in ('say', 'reply', 'docs', 'slips')} for t in turns], 'orders': orders, 'unmet': wording, 'today': time.strftime('%Y-%m-%d')}, ('ok', 'why'))
    return bool(verdict['ok']), verdict['why']


def finish(service, user, response, do):
    """按脚本点完单子上的按钮；没写怎么点就取消。"""
    slips = response['slips']
    while card := next((s for s in slips if s['status'] == 'open'), None):
        ids = do.get('orders') if card['kind'] == 'choose' else None
        decision = ('confirm' if ids else 'cancel') if card['kind'] == 'choose' else do.get('decisions', {}).get(str(card['order_id'])) or do.get('decision', 'cancel')
        if card['kind'] == 'payment' and not do.get('method'):
            decision = 'cancel'
        done = service.decide(user, 'one', card['slip_id'], decision, request_id=uuid4().hex, order_ids=ids, method=do.get('method') if card['kind'] == 'payment' else None)
        slips = done['slips']
        response = {**response, 'slips': slips, 'reply': response['reply'] + '\n' + (done.get('reply') or ''), 'sources': (response.get('sources') or []) + (done.get('sources') or [])}
    return response


def check_final(expect, tools, service, user):
    from sqlalchemy import select
    from src.backend.db import Payment, Refund, Ticket
    failed = []
    with tools._session() as db:
        for kind, table in (('payment', Payment), ('refund', Refund)):
            for oid, status in expect.get(kind, {}).items():
                actual = db.scalar(select(table.status).where(table.order_id == int(oid)))
                if actual != status:
                    failed.append(f'{kind} {oid} 为 {actual}，应为 {status}')
        if 'tickets' in expect and db.query(Ticket).count() != expect['tickets']:
            failed.append(f"工单数 {db.query(Ticket).count()}，应为 {expect['tickets']}")
    long, watching = service.store.settings(user), {h['key'] for h in service.store.habits(user)}
    for key, wanted in expect.get('memory', {}).items():
        actual = 'long' if key in long else 'watching' if key in watching else None
        if actual != wanted:
            failed.append(f'记忆 {key} 为 {actual}，应为 {wanted}')
    return failed


def run_scenarios(args, recorder, root, live):
    from src import tools, web
    from src.backend.db import get_engine, get_session_factory
    from src.backend.seed import ORDERS, seed
    from src.knowledge import get_knowledge
    from src.service import SupportService
    scenarios = json.loads(args.scenarios.read_text())
    if args.only:
        scenarios = [s for s in scenarios if any(s['id'].startswith(p) or s['category'] == p for p in args.only)]
    shard, shards = map(int, args.shard.split('/'))
    shared, search, records = get_knowledge(str(live)).encoder(), web.search_web, []

    def broken(query):
        raise RuntimeError('网络不可用')
    for scenario in scenarios[shard::shards]:
        folder = root / scenario['id']
        folder.mkdir()
        shutil.copy2(live / 'knowledge.sqlite', folder / 'knowledge.sqlite')
        (folder / 'models').symlink_to(live / 'models', target_is_directory=True)
        engine = get_engine('sqlite:///' + str(folder / 'business.sqlite'))
        tools.configure_db(engine)
        with get_session_factory(engine)() as db:
            seed(db, None if scenario.get('shop') == 'full' else ORDERS[:10])
        service = SupportService(folder / 'memory.sqlite')
        service.knowledge.model = shared
        if scenario.get('fault') == 'knowledge':
            from qdrant_client import QdrantClient
            service.knowledge.client = QdrantClient(url='http://127.0.0.1:1', timeout=2, check_compatibility=False)
        web.search_web = broken if scenario.get('fault') == 'web' else search
        user = scenario.get('user', 'customer_a')
        record = {'id': scenario['id'], 'category': scenario['category'], 'turns': [], 'failed': []}
        for number, turn in enumerate(scenario['turns'], 1):
            for key, value in turn.get('settings', {}).items():
                service.store.set(user, key, value)
            recorder.take()
            started, item = time.monotonic(), {'say': turn['say']}
            try:
                first = service.chat(user, 'one', turn['say'], request_id=f'turn{number}', language=scenario.get('ui', '中文'))
                item['seconds'] = round(time.monotonic() - started, 2)
                final = finish(service, user, first, turn.get('do', {}))
                failed, wording = check_turn(turn.get('expect', {}), final)
                item.update(reply=final['reply'], docs=sorted(documents(final)), steps=final.get('steps'),
                    slips=[f"{s['kind']}:{s['order_id']}:{s['status']}" for s in final['slips']], failed=failed)
                if wording:
                    ok, why = excused([*record['turns'], item], wording, tools.orders(user))
                    item['wording'] = {'unmet': wording, 'ok': ok, 'why': why}
                    item['failed'] += [] if ok else [f'{w}（评审：{why}）' for w in wording]
            except Exception as exc:
                item['failed'] = [f'{type(exc).__name__}: {str(exc)[:200]}']
            item['calls'] = recorder.take()
            record['turns'].append(item)
            record['failed'] += [f'第{number}轮 {f}' for f in item['failed']]
        service.learners.shutdown(wait=True)
        record['failed'] += check_final(scenario.get('final', {}), tools, service, user)
        record['passed'] = not record['failed']
        records.append(record)
        service.close()
        engine.dispose()
        args.report.write_text(json.dumps({'records': records}, ensure_ascii=False, indent=1))
        print('PASS' if record['passed'] else 'FAIL', record['id'], record['failed'][:3], flush=True)
    return records


def run_memory():
    """记忆标注：该不该记、属于哪一类、记成什么。"""
    from src.agents.memory_agent import extract
    from src.preferences import same

    def one(case):
        found = extract(case['message'])[0]
        kinds = lambda items: {(i['scope'], i['key']) for i in items}
        given = {i['key']: i['value'] for i in found}
        right = lambda want, got: got is not None and (want['max'] == got.get('max') if isinstance(want, dict) else same(want, got))
        return {**case, 'found': found, 'kind_ok': kinds(case['expected']) == kinds(found),
            'value_ok': all(e['value'] is None or right(e['value'], given.get(e['key'])) for e in case['expected'])}
    with ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(one, json.loads((HERE / 'memory_cases.json').read_text())))
    for row in rows:
        if not (row['kind_ok'] and row['value_ok']):
            print('FAIL', row['message'], '应为', row['expected'], '实为', row['found'])
    return rows


def summarize(records):
    turns = [t for r in records for t in r['turns'] if 'seconds' in t]
    seconds, tokens = sorted(t['seconds'] for t in turns), [sum(c['input'] for c in t['calls']) for t in turns]
    categories = {}
    for record in records:
        row = categories.setdefault(record['category'], [0, 0])
        row[0] += record['passed']
        row[1] += 1
    return {'scenarios': f"{sum(r['passed'] for r in records)}/{len(records)}", 'categories': {k: f'{a}/{b}' for k, (a, b) in categories.items()}, 'turns': len(turns),
        'seconds': {'mean': round(statistics.mean(seconds), 2), 'median': statistics.median(seconds), 'p90': seconds[int(len(seconds) * .9)], 'max': seconds[-1]},
        'input_tokens_median': statistics.median(tokens), 'cached_share': round(sum(c['cached'] for t in turns for c in t['calls']) / max(1, sum(tokens)), 3),
        'model_calls': round(statistics.mean(len(t['calls']) for t in turns), 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--data', type=Path, default=HERE.parent / 'data', help='已导入知识库的数据目录，只读')
    parser.add_argument('--env', type=Path, default=HERE.parent / '.env', help='DeepSeek 配置文件')
    parser.add_argument('--scenarios', type=Path, default=HERE / 'quality_scenarios.json')
    parser.add_argument('--only', nargs='+', help='场景编号前缀或分类')
    parser.add_argument('--jobs', type=int, default=4, help='并行进程数')
    parser.add_argument('--shard', help=argparse.SUPPRESS)
    parser.add_argument('--memory', action='store_true', help='只运行记忆标注')
    args = parser.parse_args()
    for name in ('report', 'data', 'env', 'scenarios'):
        setattr(args, name, getattr(args, name).resolve())
    if args.shard or args.memory:
        from dotenv import load_dotenv
        load_dotenv(args.env)
        root = Path(tempfile.mkdtemp(prefix='support-quality-'))
        (root / 'bootstrap').mkdir()
        os.environ.update(SUPPORT_DATA_DIR=str(root / 'bootstrap'), SUPPORT_AGENT_DB_URL='sqlite:///' + str(root / 'bootstrap.sqlite'), HF_HUB_OFFLINE='1')
        sys.path.insert(0, str(HERE.parent))
        os.chdir(HERE.parent)
        if args.memory:
            records = run_memory()
            summary = {name: f'{sum(r[name] for r in records)}/{len(records)}' for name in ('kind_ok', 'value_ok')}
        else:
            recorder = CallRecorder()
            recorder.install()
            run_scenarios(args, recorder, root, args.data)
        shutil.rmtree(root, ignore_errors=True)
        if args.shard:
            return
    else:
        parts = [args.report.with_suffix(f'.part{i}.json') for i in range(args.jobs)]
        command = [sys.executable, '-B', __file__, '--data', str(args.data), '--env', str(args.env), '--scenarios', str(args.scenarios), *(['--only', *args.only] if args.only else [])]
        for worker in [subprocess.Popen([*command, '--report', str(p), '--shard', f'{i}/{args.jobs}']) for i, p in enumerate(parts)]:
            worker.wait()
        records = [r for p in parts if p.exists() for r in json.loads(p.read_text())['records']]
        for part in parts:
            part.unlink(missing_ok=True)
        if not records:
            raise SystemExit('没有匹配的场景')
        summary = summarize(records)
    args.report.write_text(json.dumps({'summary': summary, 'records': records}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
