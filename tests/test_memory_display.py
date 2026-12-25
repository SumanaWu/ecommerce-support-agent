"""我的偏好：观察进度、确认、忘记与撤销、冲突和过期。"""
from tests.helpers import day, open_app, press, shown
from tests.test_actions import business
from tests.test_customer_refunds import svc


def candidate(key, value, origin='observed', evidence=None):
    return dict(key=key, value=value, origin=origin, operation='set', evidence=evidence or value)


def status(svc, key):
    return next((m['status'] for m in svc.store.memories('customer_a') if m['key'] == key), None)


def test_memory_page_shows_real_evidence_progress(svc, monkeypatch):
    for key, value, count, origin in [('detail', '详细', 1, 'observed'), ('format', '先结论', 2, 'observed'), ('language', '中文', 1, 'explicit')]:
        for index in range(count):
            svc.store.apply_memories('customer_a', f'{key}{index}', [candidate(key, value, origin)], day(index - 9))
        svc.store.apply_memories('customer_a', f'{key}0', [candidate(key, value, origin)], day(-9))
    svc.store.forget_memory('customer_a', 'tone')
    svc.store.apply_memories('customer_b', 'foreign', [candidate('detail', '不要泄露其他客户', evidence='其他客户的原话')], day(-9))
    app = open_app('preferences', svc, monkeypatch)
    text = shown(app)
    assert '正在使用' in text and '还在观察' in text and '需要你确认' not in text
    assert 'aria-label="1/3"' in text and 'aria-label="2/3"' in text
    assert '不要泄露其他客户' not in text and '其他客户的原话' not in text
    next(b for b in app.button if b.key == 'confirm_format').click().run()
    assert not app.exception and status(svc, 'format') == 'active'
    next(b for b in app.button if b.key == 'forget_detail').click().run()
    assert not app.exception and status(svc, 'detail') == 'revoked'
    assert '还在观察' not in shown(app)


def test_forget_can_be_undone_from_the_page(svc, monkeypatch):
    svc.store.apply_memories('customer_a', 'a', [candidate('detail', '简洁', 'explicit', '以后都简洁')], day(-1))
    app = press(open_app('preferences', svc, monkeypatch), '忘记')
    assert status(svc, 'detail') == 'revoked' and '已忘记：回答详略 · 简洁' in shown(app)
    next(b for b in app.button if b.key == 'undo_button').click().run()
    assert not app.exception and status(svc, 'detail') == 'active'
    assert '以后都简洁' in shown(app)


def test_repeated_new_habit_asks_before_replacing_a_setting(svc, monkeypatch):
    svc.store.apply_memories('customer_a', 'a', [candidate('detail', '简洁', 'explicit', '以后都简洁')], day(-9))
    for index in range(2):
        svc.store.apply_memories('customer_a', f'b{index}', [candidate('detail', '详细', evidence='我喜欢详细解释')], day(index - 5))
    assert svc.store.memory_conflicts('customer_a') == [{'key': 'detail', 'current': '简洁', 'value': '详细', 'quotes': ['我喜欢详细解释'] * 2}]
    app = open_app('preferences', svc, monkeypatch)
    assert '需要你确认' in shown(app)
    press(app, '换成“详细”')
    assert next(m['value'] for m in svc.store.memories('customer_a') if m['key'] == 'detail') == '详细'
    app.run()  # 再次刷新也不能被编辑框里的旧选项改回去
    assert next(m['value'] for m in svc.store.memories('customer_a') if m['key'] == 'detail') == '详细'
    assert not svc.store.memory_conflicts('customer_a')


def test_keeping_the_current_setting_closes_the_conflict(svc, monkeypatch):
    svc.store.apply_memories('customer_a', 'a', [candidate('detail', '简洁', 'explicit', '以后都简洁')], day(-9))
    for index in range(2):
        svc.store.apply_memories('customer_a', f'b{index}', [candidate('detail', '详细', evidence='我喜欢详细解释')], day(index - 5))
    press(open_app('preferences', svc, monkeypatch), '保持不变')
    assert not svc.store.memory_conflicts('customer_a')
    assert next(m['value'] for m in svc.store.memories('customer_a') if m['key'] == 'detail') == '简洁'


def test_expired_habit_is_paused_until_confirmed(svc, monkeypatch):
    for index in range(3):
        svc.store.apply_memories('customer_a', f'r{index}', [candidate('detail', '详细')], day(index - 300))
    assert status(svc, 'detail') == 'expired'
    press(open_app('preferences', svc, monkeypatch), '还是这样')
    assert status(svc, 'detail') == 'active'


def test_third_distinct_request_promotes_candidate(svc):
    item = candidate('detail', '详细', evidence='详细一点')
    for count in range(1, 4):
        svc.store.apply_memories('customer_a', str(count), [item], day(count - 9))
        saved = svc.store.memories('customer_a')[0]
        assert len(saved['evidence']) == count
        assert saved['status'] == ('candidate' if count < 3 else 'active')
