"""模型与网络故障的分类和有限重试；技术失败从不升级为业务工单。"""
import logging
import random
import time

logger = logging.getLogger('support_agent.errors')


class ServiceError(RuntimeError):
    """可以直接展示给用户的失败说明；技术细节只写日志。"""

    def __init__(self, message, code='SERVICE_ERROR'):
        super().__init__(message)
        self.code = code


def classify(exc):
    """返回 (错误代码, 是否值得重试, 用户说明)。"""
    if isinstance(exc, ServiceError):
        return exc.code, False, str(exc)
    status = getattr(exc, 'status_code', None) or getattr(getattr(exc, 'response', None), 'status_code', None)
    name = type(exc).__name__
    if status in {401, 403}:
        return 'MODEL_AUTH', False, '模型服务拒绝了当前密钥，请检查 .env 中的 DEEPSEEK_API_KEY。'
    if status == 402:
        return 'MODEL_BALANCE', False, '模型服务账户余额不足，请充值后重试。'
    if status == 429:
        return 'MODEL_BUSY', True, '模型服务繁忙，请稍后重试。'
    if status and 400 <= status < 500:
        return 'MODEL_REQUEST', False, '模型服务不接受本次请求，请换个说法重试。'
    if isinstance(exc, TimeoutError) or 'Timeout' in name:
        return 'TIMEOUT', True, '服务响应超时，请稍后重试。'
    return 'UNAVAILABLE', True, '本次处理暂未完成，请稍后重试。'


def call_with_retry(fn, *, max_attempts=2, deadline=None, on_retry=None):
    """只重试暂时性故障；deadline 为 time.monotonic() 时刻，到期后不再发起新的尝试。"""
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            code, retryable, message = classify(exc)
            logger.warning('Attempt %d/%d failed: %s (%s)', attempt + 1, max_attempts, type(exc).__name__, code)
            expired = deadline is not None and time.monotonic() >= deadline
            if attempt + 1 == max_attempts or not retryable or expired:
                raise ServiceError(message, code) from exc
            if on_retry:
                on_retry(code)
            if getattr(exc, 'status_code', None):
                time.sleep(min(4, 0.5 * 2 ** attempt) + random.random() * 0.2)
