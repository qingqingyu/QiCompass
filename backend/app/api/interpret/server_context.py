"""D4 B1:服务端组装路径——出生信息 → 重算命盘 → 组装 context,产出等价的客户端组装形态请求。

路由层在 _prepare_prompt_and_key 之前调用:返回的请求 context 已填好,后续校验 / 渲染 /
算键 / 缓存与客户端组装路径走完全同一段代码(prompt_prep 不感知两条路径)。
v1 M1-M7 的链字段取自后端自己的缓存行(目标语言、同一条链)——客户端发什么都进不了
prompt,context token 与章节链回溯随之退役(S4 拆旧路径)。

模式开关 CONTEXT_ASSEMBLY_MODE(both / client / server)只在本模块与路由入口判定。
"""
from __future__ import annotations

import json
from typing import Any

from starlette.concurrency import run_in_threadpool

from ...ai.cache import InterpretationCache
from ...ai.prompts import V1_CHAIN_PRODUCER
from ...config import CONTEXT_ASSEMBLY_MODE
from ...context_assembler import (
    assert_content_hash,
    build_v1_chart,
    compat_context,
    compute_chart,
    daily_context,
)
from ...errors import InvalidInputError, StaleSourceError
from ...models.interpret import (
    InterpretRequest,
    V1_CHILDREN_MODULES,
    V1_MODULES,
    _COMPAT_MODULES,
)
from .prompt_prep import _hash_parent_fingerprint
from .translate_chain import (
    _V1_SOURCE_WALK_DEPS,
    _canonical_chain_value,
    _extract_v1_output,
)


# ---------- 模式门 ----------

def gate_server_path() -> None:
    if CONTEXT_ASSEMBLY_MODE == "client":
        raise InvalidInputError("服务端组装路径已关闭(请用 context + context_token)")


def gate_client_path() -> None:
    if CONTEXT_ASSEMBLY_MODE == "server":
        raise InvalidInputError(
            "客户端组装 context 的路径已关闭(请升级 App,改发 birth)")


# ---------- 入口 ----------

async def resolve_server_context(
    request: InterpretRequest, language: str, cache: InterpretationCache,
) -> InterpretRequest:
    """把 birth 路径的请求解析成 context 已填好的等价请求。

    - chart / 每日 / 合盘:同步 CPU,线程池;重算 hash 须等于 content_hash(422)
    - v1 M1-M7:再按 parent_fingerprint 提示从缓存取链字段(D4b:找不到对应 M0 行 → 409)
    返回的请求 birth* / compat_context / name_* 清空、context 填好,后续代码不感知来源。
    """
    gate_server_path()
    context = await run_in_threadpool(_assemble_context, request)
    if request.module in V1_CHILDREN_MODULES:
        context.update(await _resolve_chain_fields(cache, request, language))
    return request.model_copy(update={
        "context": context, "birth": None, "birth_b": None,
        "compat_context": None, "name_a": None, "name_b": None,
    })


def _assemble_context(req: InterpretRequest) -> dict[str, Any]:
    """按 module 族组装 context(不含链字段),并核对 content_hash。"""
    assert req.birth is not None  # 路由层只在 birth 路径调用;None 即代码 bug
    if req.module in V1_MODULES:
        result = compute_chart(req.birth)
        assert_content_hash(result["content_hash"], req.content_hash, module=req.module)
        chart = build_v1_chart(result)
        if chart is None:
            raise InvalidInputError(
                "命盘数据不完整,无法组装 v1 上下文(时辰未知盘不可进入深度解析)")
        context: dict[str, Any] = {
            "chart": json.dumps(chart, sort_keys=True, ensure_ascii=False,
                                separators=(",", ":")),
        }
        # M4/M5 按需输入:与客户端组装同形(age 为 int,其余 str)
        if req.m4_age is not None:
            context["age"] = req.m4_age
        if req.m4_current_concern is not None:
            context["current_concern"] = req.m4_current_concern
        if req.m5_assets_summary is not None:
            context["assets_summary"] = req.m5_assets_summary
        if req.m5_preference is not None:
            context["preference"] = req.m5_preference
        return context
    if req.module in _COMPAT_MODULES:
        assert req.birth_b is not None and req.compat_context is not None  # schema 已校验
        context, compat_hash = compat_context(
            req_a=req.birth, req_b=req.birth_b, context=req.compat_context,
            name_a=req.name_a or "A", name_b=req.name_b or "B")
        # compatibility_hash 由两盘 content_hash 派生,相等即两盘都与请求一致
        assert_content_hash(compat_hash, req.content_hash, module=req.module)
        return context
    # daily_fortune(schema 已保证 target_date 非空)
    assert req.target_date is not None
    result = compute_chart(req.birth)
    assert_content_hash(result["content_hash"], req.content_hash, module=req.module)
    return daily_context(result=result, target_date=req.target_date)


# ---------- v1 链字段:取自后端缓存行 ----------

async def _resolve_chain_fields(
    cache: InterpretationCache, req: InterpretRequest, language: str,
) -> dict[str, str]:
    """M1-M7 的链字段:按拓扑序逐个上游模块取「同链」缓存行。

    「同链」= parent_hash 等于 sha256(请求回传的 M0 fingerprint)。M0 行按 fingerprint
    本身匹配(D4b:找不到 → 409,客户端走既有重新生成路径);其它上游取同链最新一行
    (换模型重生成的变体并存时取最新,客户端与服务端看到的链一致)。
    """
    fingerprint = req.parent_fingerprint or ""
    parent_hash = _hash_parent_fingerprint(fingerprint)
    verified: dict[str, str] = {}
    for upstream in _V1_SOURCE_WALK_DEPS[req.module]:
        rows = await run_in_threadpool(
            cache.get_module_rows, req.content_hash, upstream, language)
        contribution = _select_contribution(rows, upstream, parent_hash, fingerprint)
        if contribution is None:
            raise StaleSourceError(
                f"上游章节 {upstream} 的缓存行不存在或不属于当前链(module={req.module});"
                f"请从 M0 重新生成",
                content_hash=req.content_hash)
        verified.update(contribution)
    return verified


def _select_contribution(
    rows: list, upstream: str, parent_hash: str, fingerprint: str,
) -> dict[str, str] | None:
    """从上游模块的缓存行里挑一行,返回它贡献的链字段(canonical);没有可用行 → None。

    rows = cache.get_module_rows 的 (CacheKey, interpretation, generated_at)。同链多行
    (换模型重生成的变体并存)按 generated_at 取最新。
    """
    if upstream == "m0_structure":
        candidates = [r for r in rows if r[0].parent_hash == ""]
    else:
        candidates = [r for r in rows if r[0].parent_hash == parent_hash]
    candidates.sort(key=lambda r: str(r[2]), reverse=True)
    for _, text, _ in candidates:
        out = _extract_v1_output(text)
        if not out:
            continue  # 坏行剪枝
        if upstream == "m0_structure" and out.get("structure_fingerprint") != fingerprint:
            continue
        contribution = {}
        for name, producer in V1_CHAIN_PRODUCER.items():
            if producer == upstream and name in out:
                value = _canonical_chain_value(out.get(name))
                if value is not None:
                    contribution[name] = value
        if contribution:
            return contribution
    return None
