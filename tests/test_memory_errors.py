import pytest

from src.errors import call_with_retry
from src.memory import history_messages


def test_history_messages_keep_turn_order():
    turns = [{'user': 'where is order 1001?', 'reply': 'It was delivered.'}, {'user': 'thanks', 'reply': 'ok'}]
    assert [(m.type, m.content) for m in history_messages(turns)] == [('human', 'where is order 1001?'), ('ai', 'It was delivered.'), ('human', 'thanks'), ('ai', 'ok')]


def test_call_with_retry_succeeds_first_try():
    result = call_with_retry(lambda: {"ok": True})
    assert result == {"ok": True}


def test_call_with_retry_reports_failure_without_escalation():
    attempts = {"count": 0}

    def flaky():
        attempts["count"] += 1
        raise RuntimeError("simulated rate limit")

    with pytest.raises(RuntimeError):
        call_with_retry(flaky, max_attempts=2)
    assert attempts['count'] == 2
