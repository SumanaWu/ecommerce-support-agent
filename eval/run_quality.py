"""真实模型质量评估：行为断言、记忆标注集与耗时/token 统计。

只使用公开服务接口和工具轨迹，因此 --code-root 可以指向旧版本代码做同场景对比。
业务库每个场景独立创建；知识目录数据库复制使用，向量索引只读。
"""
import argparse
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
WAITING = {'awaiting_selection', 'awaiting_payment_method', 'awaiting_confirmation'}
PLANNER_MARK = '你是电商客服任务规划器'


class CallRecorder:
    """在 ChatOpenAI 类上记录每次模型调用，不依赖被测代码的内部结构。"""

    def __init__(self):
        self.calls, self.lock = [], threading.Lock()

    def install(self):
        from langchain_openai import ChatOpenAI
        original, recorder = ChatOpenAI.invoke, self

        def invoke(model, messages, *args, **kwargs):
            started = time.monotonic()
            result = original(model, messages, *args, **kwargs)
            first = str(getattr(messages[0], 'content', '')) if isinstance(messages, list) and messages else str(messages)
            planner = first.startswith(PLANNER_MARK)
            repair = planner and any('校验失败' in str(getattr(m, 'content', '')) for m in messages[1:])
            followup = planner and any('补充计划' in str(getattr(m, 'content', '')) for m in messages[1:])
            usage = result.usage_metadata or {}
            with recorder.lock:
                recorder.calls.append({'role': 'replan' if followup else 'plan_repair' if repair else 'plan' if planner else 'other',
                    'seconds': round(time.monotonic() - started, 2), 'input': usage.get('input_tokens', 0),
                    'cached': (usage.get('input_token_details') or {}).get('cache_read', 0), 'output': usage.get('output_tokens', 0)})
            return result
        ChatOpenAI.invoke = invoke

    def take(self):
        with self.lock:
            calls, self.calls = self.calls, []
        return calls


def check_turn(expect, first, final):
    """返回未通过的断言列表。"""
    failed = []
    trace = final.get('trace') or []
    used = {e.get('tool') for e in trace} | {f"{e.get('tool')}:{(e.get('args') or {}).get('order_id')}" for e in trace}
    reply = final.get('reply', '')
    docs = {s.get('doc_id') for s in final.get('sources') or [] if s.get('doc_id')}
    actions = sorted(f"{a['type']}:{a['order_id']}:{a['status']}" for a in final.get('actions') or [])
    for tool in expect.get('tools', []):
        if tool not in used:
            failed.append(f'缺少工具 {tool}')
    if expect.get('tools_any') and not set(expect['tools_any']) & used:
        failed.append(f"未查询订单 {expect['tools_any']}")
    for tool in expect.get('no_tools', []):
        if tool in used:
            failed.append(f'多余工具 {tool}')
    if 'actions' in expect and actions != sorted(expect['actions']):
        failed.append(f"动作 {actions} 应为 {expect['actions']}")
    for pattern in expect.get('reply', []):
        if not re.search(pattern, reply):
            failed.append(f'回复缺少 /{pattern}/')
    for pattern in expect.get('no_reply', []):
        if re.search(pattern, reply):
            failed.append(f'回复不应出现 /{pattern}/')
    if expect.get('docs') and not set(expect['docs']) & docs:
        failed.append(f"未引用 {expect['docs']}，实际 {sorted(docs)}")
    for prefix, count in expect.get('doc_kinds', {}).items():
        if sum(d.startswith(prefix) for d in docs) < count:
            failed.append(f'引用的 {prefix} 资料少于 {count} 份')
    if expect.get('sources') and not final.get('sources'):
        failed.append('没有来源')
    if expect.get('first_status') and first.get('status') != expect['first_status']:
        failed.append(f"首个状态 {first.get('status')} 应为 {expect['first_status']}")
    if expect.get('status') and final.get('status') != expect['status']:
        failed.append(f"状态 {final.get('status')} 应为 {expect['status']}")
    if expect.get('lang') == 'en':
        body = re.sub(r'(?m)^Source / 来源.*$|^###.*$', '', reply)
        if len(re.findall(r'[\u4e00-\u9fff]', body)) > 0.25 * max(1, len(re.findall(r'[A-Za-z]', body))):
            failed.append('回复不是英文')
    return failed


def finish(service, tools, user, session, rid, response, do, restart):
    """按脚本完成选单、付款方式和逐项确认，模拟界面按钮。"""
    for step in range(16):
        if response['status'] not in WAITING:
            return service, response
        if restart and step == 1:
            path = service.store.path
            service.close()
            service = type(service)(path)
            response = service.get_request(user, session, rid)
        key = 'op' + uuid4().hex
        if response.get('pending_inputs'):
            entry = response['pending_inputs'][0]
            if entry['type'] == 'orders':
                ids = do.get('orders')
                response = service.select_orders(user, session, rid, key, 'submit' if ids else 'cancel', ids or [], entry['input_id'])
            else:
                method = do.get('method')
                response = service.select_payment_method(user, session, rid, key, 'submit' if method else 'cancel', method, entry['input_id'])
        else:
            action = response['current_action']
            decision = do.get('decisions', {}).get(str(action['order_id'])) or do.get('decision', 'cancel')
            response = service.resume(user, session, rid, key, action['action_id'], decision)
    raise RuntimeError('交互步骤过多')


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
    memories = {m['key']: m for m in service.store.memories(user)}
    for key, wanted in expect.get('memory', {}).items():
        row = memories.get(key, {})
        for field, value in wanted.items():
            actual = str(row.get(field, ''))
            if (value not in actual) if field == 'value' else (actual != value):
                failed.append(f'记忆 {key}.{field} 为 {actual!r}，应为 {value}')
    for key in expect.get('no_memory', []):
        if key in memories and memories[key]['status'] != 'revoked':
            failed.append(f"不应保存 {key}：{memories[key]['value']}")
    return failed


def run_scenarios(args, recorder, root, live):
    from src import dialogue, tools
    from src.backend.db import get_engine, get_session_factory
    from src.backend.seed import seed
    from src.knowledge import get_knowledge
    from src.service import SupportService
    scenarios = json.loads(args.scenarios.read_text())
    if args.only:
        scenarios = [s for s in scenarios if any(s['id'].startswith(p) or s['category'] == p for p in args.only)]
    shard, shards = map(int, args.shard.split('/'))
    scenarios = scenarios[shard::shards]
    shared = get_knowledge(str(live)).encoder()
    original_search, records = dialogue.search_web, []
    for repeat in range(args.repeats):
        for scenario in scenarios:
            folder = root / f"{scenario['id']}-{repeat}"
            folder.mkdir()
            shutil.copy2(live / 'knowledge.sqlite', folder / 'knowledge.sqlite')
            (folder / 'models').symlink_to(live / 'models', target_is_directory=True)
            engine = get_engine('sqlite:///' + str(folder / 'business.sqlite'))
            tools.configure_db(engine)
            with get_session_factory(engine)() as db:
                seed(db)
            service = SupportService(folder / 'memory.sqlite')
            service.knowledge.model = shared
            if scenario.get('fault') == 'knowledge':
                from qdrant_client import QdrantClient
                service.knowledge.client = QdrantClient(url='http://127.0.0.1:1', timeout=2, check_compatibility=False)
            dialogue.search_web = (lambda query: {'error': '本次未能获取最新资料，请稍后重试。', 'sources': []}) if scenario.get('fault') == 'search' else original_search
            user = scenario.get('user', 'customer_a')
            record = {'id': scenario['id'], 'category': scenario['category'], 'repeat': repeat + 1, 'turns': [], 'failed': []}
            for number, turn in enumerate(scenario['turns'], 1):
                rid, started = f'turn{number}', time.monotonic()
                recorder.take()
                item = {'say': turn['say']}
                try:
                    first = service.chat(user, 'one', turn['say'], request_id=rid)
                    item['seconds'] = round(time.monotonic() - started, 2)
                    service, final = finish(service, tools, user, 'one', rid, first, turn.get('do', {}), turn.get('restart'))
                    service.knowledge.model = service.knowledge.model or shared
                    failed = check_turn(turn.get('expect', {}), first, final)
                    if number == 1 and service.chat(user, 'one', turn['say'], request_id=rid) != service.get_request(user, 'one', rid):
                        failed.append('重放结果不一致')
                    if final.get('status') not in {'completed', 'failed'}:
                        failed.append(f"未结束：{final.get('status')}")
                    item.update(reply=final.get('reply'), operations=[f"{t['operation']}:{t['status']}" for t in final.get('tasks') or []],
                        tools=[f"{e.get('tool')}:{(e.get('args') or {}).get('order_id', '')}".rstrip(':') for e in final.get('trace') or []],
                        docs=sorted({s.get('doc_id') or s.get('url') for s in final.get('sources') or []}),
                        actions=[f"{a['type']}:{a['order_id']}:{a['status']}" for a in final.get('actions') or []], failed=failed)
                except Exception as exc:
                    item['seconds'] = item.get('seconds') or round(time.monotonic() - started, 2)
                    item['failed'] = [f'{type(exc).__name__}: {str(exc)[:200]}']
                item['calls'] = recorder.take()
                record['turns'].append(item)
                record['failed'] += [f'第{number}轮 {f}' for f in item['failed']]
                if any(f.startswith(('RuntimeError', 'ConflictError')) for f in item['failed']):
                    break
            if hasattr(service, 'flush_memory'):
                service.flush_memory()
            record['failed'] += check_final(scenario.get('final', {}), tools, service, user)
            record['passed'] = not record['failed']
            records.append(record)
            service.close()
            engine.dispose()
            args.report.write_text(json.dumps({'records': records}, ensure_ascii=False, indent=1))
            print('PASS' if record['passed'] else 'FAIL', record['id'], repeat + 1, record['failed'][:3], flush=True)
    return records


def run_memory(recorder):
    """记忆标注集：类别、规范值、来源与操作逐项比较。"""
    try:
        from src.agents.memory_agent import extract
        from src.preferences import canonical
    except ImportError:
        extract, canonical = None, None
        from src.planning import make_plan
    rows = []
    for case in json.loads((HERE / 'memory_cases.json').read_text()):
        try:
            found = extract(case['message'])[0] if extract else make_plan(case['message'])[0].get('memory_candidates', [])
            error = None
        except Exception as exc:
            found, error = [], str(exc)[:200]
        wanted = {(e['key'], e['origin'], e['operation']) for e in case['expected']}
        actual = {(f['key'], f['origin'], f['operation']) for f in found}
        values = {e['key']: e['value'] for e in case['expected'] if e['operation'] == 'set'}
        given = {f['key']: f['value'] for f in found if f['operation'] == 'set'}
        same = all(given.get(k) == v for k, v in values.items()) if canonical else None
        rows.append({'message': case['message'], 'expected': case['expected'], 'found': found, 'error': error,
            'kind_ok': {(a, c) for a, _, c in wanted} == {(a, c) for a, _, c in actual}, 'origin_ok': wanted == actual, 'value_ok': same,
            'calls': len(recorder.take())})
        print('PASS' if rows[-1]['origin_ok'] and same is not False else 'FAIL', case['message'], found if not rows[-1]['origin_ok'] or same is False else '', flush=True)
    return rows


def summarize(records):
    turns = [t for r in records for t in r['turns'] if t.get('calls') is not None and 'seconds' in t]
    plans = [[c['role'] for c in t['calls']] for t in turns]
    planned = [p for p in plans if 'plan' in p]
    tokens = [sum(c['input'] for c in t['calls']) for t in turns]
    outputs = [sum(c['output'] for c in t['calls']) for t in turns]
    seconds = sorted(t['seconds'] for t in turns)
    categories = {}
    for record in records:
        row = categories.setdefault(record['category'], [0, 0])
        row[0] += record['passed']
        row[1] += 1
    cached = sum(c['cached'] for t in turns for c in t['calls'])
    return {'scenarios': f"{sum(r['passed'] for r in records)}/{len(records)}", 'categories': {k: f'{a}/{b}' for k, (a, b) in categories.items()},
        'turns': len(turns), 'first_plan_valid': round(sum('plan_repair' not in p for p in planned) / max(1, len(planned)), 3),
        'seconds_median': statistics.median(seconds), 'seconds_p90': seconds[int(len(seconds) * .9)], 'seconds_max': seconds[-1],
        'input_tokens_median': statistics.median(tokens), 'input_tokens_total': sum(tokens), 'cached_share': round(cached / max(1, sum(tokens)), 3),
        'output_tokens_total': sum(outputs), 'model_calls_per_turn': round(sum(len(p) for p in plans) / len(plans), 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--code-root', type=Path, default=HERE.parent, help='被测代码目录')
    parser.add_argument('--data', type=Path, default=HERE.parent / 'data', help='已导入知识库的数据目录，只读')
    parser.add_argument('--env', type=Path, default=HERE.parent / '.env', help='DeepSeek 配置文件')
    parser.add_argument('--only', nargs='+', help='场景编号前缀或分类')
    parser.add_argument('--scenarios', type=Path, default=HERE / 'quality_scenarios.json', help='场景文件')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--jobs', type=int, default=1, help='并行进程数')
    parser.add_argument('--shard', default='0/1', help=argparse.SUPPRESS)
    parser.add_argument('--memory', action='store_true', help='只运行记忆标注集')
    parser.add_argument('--merge', type=Path, nargs='+', help='合并多份报告并重新统计')
    parser.add_argument('--dry-run', action='store_true', help='只校验场景文件，不调用模型')
    args = parser.parse_args()
    args.report, args.env, live, code = args.report.resolve(), args.env.resolve(), args.data.resolve(), args.code_root.resolve()
    args.scenarios = args.scenarios.resolve()
    if args.dry_run:
        scenarios = json.loads(args.scenarios.read_text())
        assert len({s['id'] for s in scenarios}) == len(scenarios)
        print(f"{len(scenarios)} 个场景，{sum(len(s['turns']) for s in scenarios)} 轮；{len(json.loads((HERE / 'memory_cases.json').read_text()))} 条记忆标注；未调用 API")
        return
    if args.merge:
        records = [r for path in args.merge for r in json.loads(path.read_text())['records']]
    elif args.jobs > 1 and not args.memory:
        parts = [args.report.with_suffix(f'.part{i}.json') for i in range(args.jobs)]
        command = [sys.executable, '-B', __file__, '--code-root', str(code), '--data', str(live), '--env', str(args.env.resolve()), '--repeats', str(args.repeats), '--scenarios', str(args.scenarios.resolve())]
        if args.only:
            command += ['--only', *args.only]
        workers = [subprocess.Popen([*command, '--report', str(p), '--shard', f'{i}/{args.jobs}']) for i, p in enumerate(parts)]
        for worker in workers:
            worker.wait()
        records = [r for p in parts if p.exists() for r in json.loads(p.read_text())['records']]
        for part in parts:
            part.unlink(missing_ok=True)
    else:
        root = Path(tempfile.mkdtemp(prefix='support-quality-'))
        from dotenv import load_dotenv
        load_dotenv(args.env)
        os.environ.update(SUPPORT_DATA_DIR=str(root / 'bootstrap'), SUPPORT_AGENT_DB_URL='sqlite:///' + str(root / 'bootstrap.sqlite'), HF_HUB_OFFLINE='1')
        (root / 'bootstrap').mkdir()
        sys.path.insert(0, str(code))
        os.chdir(code)
        recorder = CallRecorder()
        recorder.install()
        if args.memory:
            rows = run_memory(recorder)
            total = len(rows)
            summary = {name: f'{sum(bool(r[name]) for r in rows)}/{total}' for name in ('kind_ok', 'origin_ok', 'value_ok')}
            args.report.write_text(json.dumps({'summary': summary, 'records': rows}, ensure_ascii=False, indent=1))
            print(json.dumps(summary, ensure_ascii=False))
            return
        records = run_scenarios(args, recorder, root, live)
        shutil.rmtree(root, ignore_errors=True)
    if not records:
        raise SystemExit('没有匹配的场景')
    summary = summarize(records)
    args.report.write_text(json.dumps({'summary': summary, 'records': records}, ensure_ascii=False, indent=1))
    if args.shard == '0/1':
        print(json.dumps(summary, ensure_ascii=False, indent=1))
        print('失败：', [(r['id'], r['repeat'], r['failed']) for r in records if not r['passed']])


if __name__ == '__main__':
    main()
