"""旧「客户端组装 context」请求形态的测试垫片(仅测试环境)。

D4 B1 S4(2026-12-04)起生产代码只有 birth 路径:客户端发出生信息,服务端重算命盘并
核对 content_hash。存量行为测试(缓存 / 配额 / 权益 / 翻译 / 章节链)大量用**合成的**
content_hash(如 "hash-tr-compat")配一份手写 context 发请求——这些 hash 不对应任何
真实出生信息,无法走真重算。本垫片让这类请求保持可用:

1. `rewrite_interpret_body` / `rewrite_daily_ask_body`(conftest 的 httpx 请求钩子调用):
   把 `context` 从请求体挪进登记表,补一份合法的合成 `birth`(+ 合盘的 birth_b /
   compat_context)过 schema;
2. `install`(conftest autouse,monkeypatch 自动还原):把 `resolve_server_context`
   拆开后的两步——`server_context._assemble_context`(排盘 + 核对 hash)与
   `_resolve_with_base`(补链字段;翻译原文核验也走它,TASK-31.3)——和 daily_ask 的
   `_assemble_daily_context` 换成「登记表命中 → 返回登记的 context(按目标语言
   translate_context);未命中 → 原函数」。
   birth 路径的测试(test_interpret_server_context / test_context_assembler)不受影响。

登记键 = (content_hash, module)(问事按 content_hash),钩子在请求送达前一刻执行,
顺序请求「后写覆盖」即正确语义;`install` 时清空。链字段随登记的 context 原样进
prompt(旧客户端形态),所以**本垫片下的测试不覆盖**链行选取 / hash 核对——那是
birth 路径测试的职责。
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any

from app.api import daily_ask as _daily_ask
from app.api.interpret import server_context as _server_context
from app.core.tz_resolution import resolve_wall_time
from app.models.interpret import InterpretRequest
from app.module_registry import MODULES

_COMPAT_MODULES = frozenset(m.name for m in MODULES if m.family == "compat")

# (content_hash, module) → 手写 context;问事 (content_hash, "daily_ask")
_LEGACY: dict[tuple[str, str], dict[str, Any]] = {}


def reset() -> None:
    _LEGACY.clear()


def synthetic_birth(seed: str) -> dict[str, Any]:
    """由 seed 确定性派生一份合法出生信息 dict(仅过 schema,登记命中时不会被真排盘)。"""
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    year = 1940 + digest[0] % 60
    month = 1 + digest[1] % 12
    day = 1 + digest[2] % 28
    hour = digest[3] % 24
    minute = digest[4] % 60
    birth_datetime = f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:00"
    # 偏移 = 服务端对这个时刻的解析值(解读类请求的偏移必填,TASK-32.9):合成 birth 与
    # 真排盘口径一致,登记没命中被真排盘时也不会记 offset_drift
    offset = resolve_wall_time(
        datetime.fromisoformat(birth_datetime), "Asia/Shanghai").utc_offset_seconds
    return {
        "birth_datetime": birth_datetime,
        "timezone": "Asia/Shanghai",
        "gender": "male" if digest[5] % 2 else "female",
        "longitude": 116.4,
        "latitude": 39.9,
        "place_name": "北京",
        "geoname_id": 1816670,
        "zi_hour_rule": "zi_next_day",
        "hour_known": True,
        "late_night": False,
        "utc_offset_seconds": offset,
    }


def rewrite_interpret_body(body: dict[str, Any]) -> None:
    """/api/interpret(+/translate):`context` 形态 → 登记 + 合成 birth。"""
    context = body.pop("context", None)
    if context is None or "birth" in body:
        return
    key = (body["content_hash"], body["module"])
    _LEGACY[key] = context
    body["birth"] = synthetic_birth(f"{key[0]}|{key[1]}|a")
    if key[1] in _COMPAT_MODULES:
        body["birth_b"] = synthetic_birth(f"{key[0]}|{key[1]}|b")
        body["compat_context"] = "general"  # 旧 context 无此维,仅过 schema


def rewrite_daily_ask_body(body: dict[str, Any]) -> None:
    """/api/bazi/daily-ask:`context` 形态 → 登记 + 合成 birth。"""
    context = body.pop("context", None)
    if context is None or "birth" in body:
        return
    key = (body["content_hash"], "daily_ask")
    _LEGACY[key] = context
    body["birth"] = synthetic_birth(f"{key[0]}|daily_ask")


def legacy_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """直接构造 InterpretRequest / TranslateRequest 的测试用:同 rewrite_interpret_body,返回新 dict。"""
    body = dict(payload)
    rewrite_interpret_body(body)
    return body


def legacy(model_cls, /, **kwargs):
    """model_cls(**旧形态 kwargs):只要一个能过 schema 的请求对象、不读 context 的测试用。"""
    return model_cls(**legacy_payload(kwargs))


def legacy_request(model_cls, payload: dict[str, Any]):
    """旧 payload → 已组装好 context 的请求对象(等价 legacy 分支的 resolve_server_context 产物)。

    直接调 _prepare_prompt_and_key 落种子行 / 算键的测试用;未登记的 payload 是测试写错,显式报错。
    登记的 context 视为 zh wire 形态(与真实组装同口径):目标语言翻译留给
    _prepare_prompt_and_key 里的 translate_context,本函数不预先翻译。
    """
    req = model_cls(**legacy_payload(payload))
    ctx = _legacy_context(req)
    if ctx is None:
        raise AssertionError(f"legacy 垫片:payload 未登记({req.content_hash}, {req.module})")
    return req.model_copy(update={
        "context": ctx, "birth": None, "birth_b": None,
        "compat_context": None, "name_a": None, "name_b": None,
    })


def _legacy_context(req: InterpretRequest) -> dict[str, Any] | None:
    context = _LEGACY.get((req.content_hash, req.module))
    if context is None:
        return None
    ctx = dict(context)
    # M4/M5 按需输入与真实组装同形(见 server_context._assemble_context)
    if req.m4_age is not None:
        ctx["age"] = req.m4_age
    if req.m4_current_concern is not None:
        ctx["current_concern"] = req.m4_current_concern
    if req.m5_assets_summary is not None:
        ctx["assets_summary"] = req.m5_assets_summary
    if req.m5_preference is not None:
        ctx["preference"] = req.m5_preference
    return ctx


def install(monkeypatch) -> None:
    """给当前测试装垫片(monkeypatch 自动还原)。"""
    reset()
    real_assemble = _server_context._assemble_context
    real_resolve_with_base = _server_context._resolve_with_base
    real_assemble_daily = _daily_ask._assemble_daily_context

    def assemble(req, language):
        # 登记命中:context 整份来自登记表,不排盘、不核对 hash(合成 hash 过不了核对)
        ctx = _legacy_context(req)
        if ctx is None:
            return real_assemble(req, language)
        return ctx

    async def resolve(req, language, cache, base_context):
        ctx = _legacy_context(req)
        if ctx is None:
            return await real_resolve_with_base(req, language, cache, base_context)
        return req.model_copy(update={
            "context": ctx, "birth": None, "birth_b": None,
            "compat_context": None, "name_a": None, "name_b": None,
        })

    def assemble_daily(req):
        context = _LEGACY.get((req.content_hash, "daily_ask"))
        if context is None:
            return real_assemble_daily(req)
        return dict(context)

    # routes 仍从 server_context 按名导入 resolve_server_context;它内部按模块全局名调
    # 下面两步,所以只换 server_context 里的两个名字即可(无需再换 routes 的绑定名)
    monkeypatch.setattr(_server_context, "_assemble_context", assemble)
    monkeypatch.setattr(_server_context, "_resolve_with_base", resolve)
    monkeypatch.setattr(_daily_ask, "_assemble_daily_context", assemble_daily)
