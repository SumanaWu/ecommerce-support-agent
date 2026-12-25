"""与页面共用应用级会话持久化；未提供登录认证。"""
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Response
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from src.service import ConflictError, SupportService

@asynccontextmanager
async def lifespan(app):
    service.start_background()
    try:
        yield
    finally:
        service.close()


app = FastAPI(title='电商订单与售后助手 API', version='1.3.0', lifespan=lifespan)
service = SupportService()

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{1,40}$')
    user_id: str = Field(default='customer_a', pattern=r'^[A-Za-z0-9_-]{1,40}$')
    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex, pattern=r'^[A-Za-z0-9_-]{1,64}$')

@app.get('/health')
def health():
    return {'status': 'ok'}

@app.post('/chat')
def chat(req: ChatRequest, response: Response):
    try:
        result = service.chat(req.user_id, req.session_id, req.message, request_id=req.request_id)
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    response.status_code = 202 if result.get('status') == 'processing' else 200
    return result


class ResumeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str
    session_id: str
    request_id: str
    action_id: str
    decision: Literal['confirm', 'cancel']


@app.get('/requests/{request_id}')
def get_request(request_id: str, user_id: str, session_id: str, response: Response):
    try:
        result = service.get_request(user_id, session_id, request_id)
        response.status_code = 202 if result.get('status') == 'processing' else 200
        return result
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post('/requests/{chat_request_id}/resume')
def resume(chat_request_id: str, req: ResumeRequest):
    try:
        return service.resume(req.user_id, req.session_id, chat_request_id, req.request_id,
                              req.action_id, req.decision)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class SelectOrdersRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str
    session_id: str
    request_id: str
    decision: Literal['submit', 'cancel']
    order_ids: list[StrictInt] = Field(default_factory=list)
    input_id: str | None = None


@app.post('/requests/{chat_request_id}/select-orders')
def select_orders(chat_request_id: str, req: SelectOrdersRequest):
    try:
        return service.select_orders(req.user_id, req.session_id, chat_request_id, req.request_id, req.decision, req.order_ids, req.input_id)
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class SelectPaymentMethodRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str
    session_id: str
    request_id: str
    decision: Literal['submit', 'cancel']
    method: str | None = None
    input_id: str | None = None


@app.post('/requests/{chat_request_id}/select-payment-method')
def select_payment_method(chat_request_id: str, req: SelectPaymentMethodRequest):
    try:
        return service.select_payment_method(req.user_id, req.session_id, chat_request_id,
                                             req.request_id, req.decision, req.method, req.input_id)
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def bad_request(action, *args):
    """执行一次校验过的写入，把输入错误转成 400。"""
    try:
        service.validate(args[0])
        action(*args)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get('/users/{user_id}/memories')
def memories(user_id: str):
    from src.preferences import effective
    service.validate(user_id)
    profile = service.store.profile(user_id)
    return {'profile': profile, 'items': service.store.memories(user_id), 'effective': effective(profile), 'events': service.store.memory_events(user_id)}


class MemoryRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    value: str = Field(min_length=1, max_length=100)


@app.put('/users/{user_id}/memories/{key}')
def set_memory(user_id: str, key: str, req: MemoryRequest):
    bad_request(service.store.set_memory, user_id, key, req.value)
    return {'status': 'active'}


@app.post('/users/{user_id}/memories/{key}/confirm')
def confirm_memory(user_id: str, key: str):
    bad_request(service.store.confirm_memory, user_id, key)
    return {'status': 'active'}


@app.post('/users/{user_id}/memories/{key}/restore')
def restore_memory(user_id: str, key: str):
    bad_request(service.store.restore_memory, user_id, key)
    return {'status': 'restored'}


@app.get('/users/{user_id}/sessions')
def sessions(user_id: str):
    try:
        return service.sessions(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get('/requests/{request_id}/metrics')
def request_metrics(request_id: str, user_id: str, session_id: str):
    try:
        return service.request_metrics(user_id, session_id, request_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get('/metrics/summary')
def metrics_summary(user_id: str | None = None, limit: int = 200):
    if not 1 <= limit <= 1000:
        raise HTTPException(status_code=422, detail='limit需为1至1000')
    return service.metrics_summary(user_id, limit)


@app.delete('/users/{user_id}/memories/{key}')
def forget_memory(user_id: str, key: str):
    bad_request(service.store.forget_memory, user_id, key)
    return {'status': 'revoked'}


@app.get('/knowledge/documents')
def documents(kind: str = '', category: str = '', product_id: str = '', q: str = '', offset: int = 0, limit: int = 20):
    if kind not in {'','policy','product'} or offset < 0 or not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail='资料类型或分页参数无效')
    return service.knowledge.documents(kind,category,product_id,q,offset,limit)


@app.get('/knowledge/documents/{document_id}')
def document(document_id: str):
    try:
        return service.knowledge.document(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=404,detail=str(exc)) from exc
