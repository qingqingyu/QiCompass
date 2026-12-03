"""D4 B1:服务端组装路径——出生信息 → 重算命盘 → 组装 context,产出等价的客户端组装形态请求。

路由层在 _prepare_prompt_and_key 之前调用:返回的请求 context 已填好,后续校验 / 渲染 /
算键 / 缓存与客户端组装路径走完全同一段代码(prompt_prep 不感知两条路径)。
v1 M1-M7 的链字段取自后端自己的缓存行(目标语言、同一条链)——客户端发什么都进不了
prompt,context token 与章节链回溯随之退役(S4 拆旧路径)。

模式开关 CONTEXT_ASSEMBLY_MODE(both / client / server)只在本模块与路由入口判定。
"""
from __future__ import annotations

import logging
from typing import Any

from starlette.concurrency import run_in_threadpool

from ...ai.cache import InterpretationCache
from ...ai.prompts import V1_CHAIN_PRODUCER
from ...config import CONTEXT_ASSEMBLY_MODE
from ...context_assembler import (
    assert_content_hash,
    compat_context,
    compute_chart,
    daily_context,
    v1_chart_context,
)
from ...errors import InterpretationCacheError, InvalidInputError, StaleSourceError
from ...models.interpret import (
    InterpretRequest,
    V1_CHILDREN_MODULES,
    V1_MODULES,
    _COMPAT_MODULES,
)
from .prompt_prep import _hash_parent_fingerprint, _prepare_prompt_and_key
from .translate_chain import (
    _V1_SOURCE_WALK_DEPS,
    _canonical_chain_value,
    _extract_v1_output,
    _render_v1_upstream_prompt_hash,
)

logger = logging.getLogger(__name__)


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
    - v1 M1-M7:再按 parent_fingerprint 提示从缓存取链字段(D4b:找不到对应 M0 行 → 409;
      其余上游行须能由「已核验上游字段 + 盘」重渲染对键,见 _select_contribution)
    返回的请求 birth* / compat_context / name_* 清空、context 填好,后续代码不感知来源。
    返回值经 model_copy(update=) 产出,**不做二次 schema 校验**(合盘模块清空 birth_b 后
    过不了 context_source_exclusive——这是刻意形态,勿对返回值再 validate);后续代码只读
    context / module / content_hash / target_date / parent_fingerprint / m4,m5 输入。
    """
    gate_server_path()
    context = await run_in_threadpool(_assemble_context, request, language)
    chain_from: list[str] = []
    if request.module in V1_CHILDREN_MODULES:
        chain_from = list(_V1_SOURCE_WALK_DEPS[request.module])
        context.update(await _resolve_chain_fields(cache, request, language, context["chart"]))
    # 双轨期灰度观测:只记 hash 前缀 / 模块 / 语言 / 上游模块名,不含出生信息
    logger.info(
        "interpret.server_context content_hash=%s module=%s language=%s chain_from=%s",
        request.content_hash[:8], request.module, language, chain_from)
    return request.model_copy(update={
        "context": context, "birth": None, "birth_b": None,
        "compat_context": None, "name_a": None, "name_b": None,
    })


def _assemble_context(req: InterpretRequest, language: str) -> dict[str, Any]:
    """按 module 族组装 context(不含链字段),并核对 content_hash。

    language 只用于合盘 city 半球词的产地本地化(其余字段产 zh wire 形态,由
    _prepare_prompt_and_key 的 translate_context 翻译)。
    """
    assert req.birth is not None  # 路由层只在 birth 路径调用;None 即代码 bug
    if req.module in V1_MODULES:
        result = compute_chart(req.birth)
        assert_content_hash(result["content_hash"], req.content_hash, module=req.module)
        context = v1_chart_context(result)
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
        try:
            context, compat_hash = compat_context(
                req_a=req.birth, req_b=req.birth_b, context=req.compat_context,
                name_a=req.name_a or "A", name_b=req.name_b or "B", language=language)
        except ValueError as e:
            # 与 /api/bazi/compatibility 同口径:引擎对盘字段的 ValueError → 422,
            # 不落成 INTERNAL_ERROR(服务端自算 payload 实际到不了这里,保持两入口同码)
            raise InvalidInputError(f"合盘请求字段非法: {e}") from e
        # compatibility_hash 由两盘 content_hash 派生,相等即两盘都与请求一致
        assert_content_hash(compat_hash, req.content_hash, module=req.module)
        return context
    # daily_fortune(schema 已保证 target_date 非空)
    assert req.target_date is not None
    result = compute_chart(req.birth)
    assert_content_hash(result["content_hash"], req.content_hash, module=req.module)
    try:
        return daily_context(result=result, target_date=req.target_date)
    except ValueError as e:
        # 与 /api/bazi/daily-fortune 同口径(见上)
        raise InvalidInputError(f"chart_payload 字段非法: {e}") from e


# ---------- v1 链字段:取自后端缓存行 ----------

async def _resolve_chain_fields(
    cache: InterpretationCache, req: InterpretRequest, language: str, chart: str,
) -> dict[str, str]:
    """M1-M7 的链字段:按拓扑序逐个上游模块取「同链且可对键」的缓存行。

    「同链」= parent_hash 等于 sha256(请求回传的 M0 fingerprint)。M0 行按 fingerprint
    本身匹配(D4b:找不到 → 409,客户端走既有重新生成路径);其余上游取**能由已核验
    上游字段 + 盘按行自身版本重渲染对上键**的最新一行——双轨期旧客户端路径仍能把
    未绑定的链字段写进缓存(PoC4b:注入字段生成落注入键),不校验键就会把注入行
    当链字段喂给别的用户;只信任可由真实链重建的行(与 translate_chain 同一判据)。
    chart 逐年漂移(current_year / current_luck)后旧链行对不上键 → 409 重生成
    (与翻译侧既有取舍同款,宁可重生成不可放松)。
    """
    fingerprint = req.parent_fingerprint or ""
    parent_hash = _hash_parent_fingerprint(fingerprint)
    verified: dict[str, str] = {}
    for upstream in _V1_SOURCE_WALK_DEPS[req.module]:
        try:
            rows = await run_in_threadpool(
                cache.get_module_rows, req.content_hash, upstream, language)
        except Exception as e:
            logger.exception(
                "interpret.server_context.rows_failed module=%s upstream=%s error=%r",
                req.module, upstream, e)
            raise InterpretationCacheError(
                f"后端链字段缓存读失败({type(e).__name__}): {e}",
                content_hash=req.content_hash) from e
        contribution = await run_in_threadpool(
            _select_contribution, rows, upstream, parent_hash, fingerprint,
            chart, verified, language)
        if contribution is None:
            raise StaleSourceError(
                f"上游章节 {upstream} 的缓存行不存在或不属于当前链(module={req.module});"
                f"请从 M0 重新生成",
                content_hash=req.content_hash)
        verified.update(contribution)
    return verified


def _select_contribution(
    rows: list, upstream: str, parent_hash: str, fingerprint: str,
    chart: str, verified: dict[str, str], language: str,
) -> dict[str, str] | None:
    """从上游模块的缓存行里挑一行,返回它贡献的链字段(canonical);没有可用行 → None。

    rows = cache.get_module_rows 的 (CacheKey, interpretation, generated_at)。
    - M0(链根):parent_hash 为空且输出的 structure_fingerprint == 请求提示;M0 的
      prompt 只含盘(token 绑定 / 服务端组装),行本身可信,fingerprint 即选择键
    - 其余上游:parent_hash 同链,且行键 prompt_hash == 「已核验上游字段 + 盘」按行
      自身版本重渲染的 hash(注入行落在注入键、漂移行的旧盘,都对不上 → 排除)
    同链多行(换模型重生成的变体并存)按 generated_at 取最新。
    """
    if upstream == "m0_structure":
        candidates = [r for r in rows if r[0].parent_hash == ""]
    else:
        candidates = [
            r for r in rows
            if r[0].parent_hash == parent_hash and r[0].user_input_hash == ""]
    candidates.sort(key=lambda r: str(r[2]), reverse=True)
    # 期望 hash 只随 prompt_version 变(同版本多行只渲染一次,行集被刷大也不线性放大 CPU)
    expected_by_version: dict[int, str | None] = {}
    for key, text, _ in candidates:
        out = _extract_v1_output(text)
        if not out:
            continue  # 坏行剪枝
        if upstream == "m0_structure":
            if out.get("structure_fingerprint") != fingerprint:
                continue
        else:
            if key.prompt_version not in expected_by_version:
                expected_by_version[key.prompt_version] = (
                    _render_v1_upstream_prompt_hash(
                        upstream, chart, verified, language, key.prompt_version))
            expected = expected_by_version[key.prompt_version]
            if expected is None or key.prompt_hash != expected:
                continue  # 注入行 / 旧盘行:对不上真实链重建的键
        contribution = {}
        for name, producer in V1_CHAIN_PRODUCER.items():
            if producer == upstream and name in out:
                value = _canonical_chain_value(out.get(name))
                if value is not None:
                    contribution[name] = value
        if contribution:
            return contribution
    return None


# ---------- 翻译 birth 路径的原文防伪 ----------

async def verify_server_translation_source(
    birth_req: InterpretRequest, cache: InterpretationCache, *,
    source_language: str, source_interpretation: str, target_date_iso: str | None,
    prompt_version: int, request_id: str, start: float, ai_client,
) -> bool:
    """birth 路径翻译原文防伪:按**源语言**组装源上下文 → 与生成同一代码路径算完整源键
    → has_interpretation_exact 逐字核验(prompt_hash / parent_hash / user_input_hash 三维全比)。

    与旧客户端路径 M0 / daily 分支同一判据、与 v1 链回溯同一结论(注入链字段生成的行落
    在注入键,M4/M5 换输入生成的行 user_input_hash 不同,都与真实源键永不相等),但服务端
    自己有盘与链,不需要按分支×版本回溯。源语言链行缺失 → resolve 内 409(原文不可核验)。

    仅合盘模块不走本函数(name_a/name_b 随语言本地化,源键算不出,两路同为文本级核验)。
    """
    source_req = await resolve_server_context(birth_req, source_language, cache)
    source_prepared = await run_in_threadpool(
        _prepare_prompt_and_key, source_req, source_language, request_id, start,
        ai_client)
    try:
        return await run_in_threadpool(
            cache.has_interpretation_exact,
            birth_req.content_hash, birth_req.module, prompt_version,
            source_language, source_interpretation,
            source_prepared.cache_key.prompt_hash,
            source_prepared.cache_key.parent_hash,
            source_prepared.cache_key.user_input_hash,
            target_date_iso,
        )
    except Exception as e:
        raise InterpretationCacheError(
            f"后端原文核验读失败({type(e).__name__}): {e}",
            request_id=request_id, content_hash=birth_req.content_hash) from e
