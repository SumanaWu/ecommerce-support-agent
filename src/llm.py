"""DeepSeek 客户端：复用连接、JSON 模式、重试与逐次调用观测。"""
from functools import lru_cache
import os

from dotenv import load_dotenv
from langchain_core.messages import message_chunk_to_message

from src import telemetry
from src.errors import ServiceError, call_with_retry

load_dotenv()

EMPTY_USAGE = {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}


@lru_cache(maxsize=8)
def _client(factory, model, key, base_url, temperature):
    # factory 参与缓存键：测试替换 ChatOpenAI 时不会取到旧客户端。
    return factory(model=model, api_key=key, base_url=base_url, temperature=temperature, max_retries=0, timeout=40, stream_usage=True,
        use_responses_api=False, extra_body={'thinking': {'type': 'disabled'}})


def get_llm(model: str | None = None, temperature: float = 0.0):
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        raise ServiceError('未配置 DEEPSEEK_API_KEY，请在本地 .env 中填写。', 'MODEL_KEY_MISSING')
    import langchain_openai
    return _client(langchain_openai.ChatOpenAI, model or os.environ.get('DEEPSEEK_MODEL', 'deepseek-flash'), key,
        os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com'), temperature)


def as_text(content) -> str:
    """Convert plain text or text blocks to a string."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ''.join(b if isinstance(b, str) else b.get('text', '') for b in content
            if isinstance(b, str) or isinstance(b, dict) and b.get('type') == 'text')
    return str(content)


def extract_usage(ai_message) -> dict:
    meta = getattr(ai_message, 'usage_metadata', None)
    return {k: meta.get(k) for k in EMPTY_USAGE} if meta else {}


def sum_usage(*usages: dict) -> dict:
    return {key: sum((u or {}).get(key) or 0 for u in usages) for key in EMPTY_USAGE}


def call_model(model, messages, agent, json_mode=False, tools=None, on_text=None):
    """所有 Agent 的唯一模型入口：预算、重试、JSON 模式与度量都在这里处理。on_text 收到边生成边更新的全文。"""
    from src.context import estimate_messages
    run = telemetry.active_run.get()
    if run and not run.reserve_model_call():
        raise ServiceError('本轮处理已达到调用上限，请缩小问题后重试。', 'TURN_BUDGET')
    if tools:
        model = model.bind_tools(tools)
    if json_mode and hasattr(model, 'bind'):
        model = model.bind(response_format={'type': 'json_object'})
    with telemetry.span('chat', os.environ.get('DEEPSEEK_MODEL', 'deepseek-flash'), agent) as record:
        record['estimated_tokens'] = estimate_messages(messages)
        def retried(code):
            record['retries'] = record.get('retries', 0) + 1

        def request():
            if not on_text:
                return model.invoke(messages)
            whole = None
            for chunk in model.stream(messages):
                whole = chunk if whole is None else whole + chunk
                if chunk.content:
                    on_text(as_text(whole.content))
            return message_chunk_to_message(whole)
        response = call_with_retry(request, deadline=run and run.deadline, on_retry=retried)
        meta = getattr(response, 'usage_metadata', None) or {}
        record.update(input_tokens=meta.get('input_tokens') or 0, output_tokens=meta.get('output_tokens') or 0,
            cached_tokens=(meta.get('input_token_details') or {}).get('cache_read') or 0)
    return response
