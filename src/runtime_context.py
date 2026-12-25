"""单次请求的偏好、请求编号与本地客户访问范围；不提供登录认证。"""
from contextvars import ContextVar

active_profile = ContextVar('active_profile', default={})
active_request = ContextVar('active_request', default=None)

active_customer = ContextVar('active_customer', default=None)

# 本会话最近讨论的订单、已完成办理、更早诉求和在售品类；只供规划理解客户的说法，不作为当前业务事实。
active_context = ContextVar('active_context', default={})
