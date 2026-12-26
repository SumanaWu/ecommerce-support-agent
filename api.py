"""HTTP 接口，与页面共用同一套服务；未提供登录认证。"""
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from src.service import ConflictError, SupportService

@asynccontextmanager
async def lifespan(app):
    service.start_background()
    try:
        yield
    finally:
        service.close()


app = FastAPI(title='电商订单与售后助手 API', version='2.0.0', lifespan=lifespan)
service = SupportService()

Language = Literal['中文', '英语']  # 界面语言：客户没有自己指定时用它回答


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{1,40}$')
    user_id: str = Field(default='customer_a', pattern=r'^[A-Za-z0-9_-]{1,40}$')
    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex, pattern=r'^[A-Za-z0-9_-]{1,64}$')
    language: Language = '中文'

@app.get('/health')
def health():
    return {'status': 'ok'}


@app.exception_handler(ConflictError)
def conflict(request, exc):
    return JSONResponse({'detail': str(exc)}, 409)


@app.exception_handler(ValueError)
def invalid(request, exc):
    return JSONResponse({'detail': str(exc)}, 400)


# 对话与单子 ---------------------------------------------------------------
@app.post('/chat')
def chat(req: ChatRequest):
    """模型暂时不可用时仍返回 200，status 为 failed，可用 retry 接口继续。"""
    return service.chat(req.user_id, req.session_id, req.message, request_id=req.request_id, language=req.language)


@app.get('/requests/{request_id}')
def get_request(request_id: str, user_id: str, session_id: str):
    return service.get_request(user_id, session_id, request_id)


@app.post('/requests/{request_id}/retry')
def retry(request_id: str, user_id: str, session_id: str, language: Language = '中文'):
    return service.retry(user_id, session_id, request_id, language)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str
    session_id: str
    decision: Literal['confirm', 'cancel']
    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex, pattern=r'^[A-Za-z0-9_-]{1,64}$')
    order_ids: list[StrictInt] | None = None
    method: str | None = None
    language: Language = '中文'


@app.post('/slips/{slip_id}/decide')
def decide(slip_id: str, req: DecisionRequest):
    """付款、退款和工单唯一的执行入口，等同于页面上的按钮。"""
    return service.decide(req.user_id, req.session_id, slip_id, req.decision, req.request_id, req.order_ids, req.method, req.language)


@app.get('/users/{user_id}/sessions')
def sessions(user_id: str):
    return service.sessions(user_id)


# 记忆 --------------------------------------------------------------------
@app.get('/users/{user_id}/memory')
def memory(user_id: str, session_id: str | None = None):
    service.validate(user_id)
    store = service.store
    return {'long_term': store.settings(user_id), 'short_term': {'habits': store.habits(user_id), 'this_session': store.session_wishes(user_id, session_id) if session_id else {}}, 'events': store.events(user_id)}


class SettingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    value: Any


@app.put('/users/{user_id}/memory/{key}')
def set_memory(user_id: str, key: str, req: SettingRequest):
    service.validate(user_id)
    service.store.set(user_id, key, req.value)
    return service.store.settings(user_id)[key]


@app.delete('/users/{user_id}/memory/{key}')
def forget_memory(user_id: str, key: str):
    service.validate(user_id)
    service.store.forget(user_id, key)
    return {'status': 'forgotten'}


@app.post('/users/{user_id}/notes/{note_id}/keep')
def keep_note(user_id: str, note_id: int):
    """不等满三次，现在就转为长期记忆。"""
    service.store.keep_note(user_id, note_id)
    return service.store.settings(user_id)


@app.delete('/users/{user_id}/notes/{note_id}')
def drop_note(user_id: str, note_id: int):
    service.store.drop_note(user_id, note_id)
    return {'status': 'removed'}


@app.post('/users/{user_id}/events/{event_id}/undo')
def undo(user_id: str, event_id: int):
    service.store.undo(user_id, event_id)
    return service.store.settings(user_id)


# 观测与资料 ---------------------------------------------------------------
@app.get('/requests/{request_id}/metrics')
def request_metrics(request_id: str, user_id: str, session_id: str):
    return service.request_metrics(user_id, session_id, request_id)


@app.get('/metrics/summary')
def metrics_summary(user_id: str | None = None, limit: int = 200):
    if not 1 <= limit <= 1000:
        raise HTTPException(status_code=422, detail='limit需为1至1000')
    return service.metrics_summary(user_id, limit)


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
