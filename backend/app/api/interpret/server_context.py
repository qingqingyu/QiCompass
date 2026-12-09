"""服务端组装上下文——出生信息 → 重算命盘 → 组装 context(D4 B1,S4 起唯一路径)。

路由层在 _prepare_prompt_and_key 之前调用:返回的请求 context 已填好,后续校验 / 渲染 /
算键 / 缓存照常(prompt_prep 不感知来源)。v1 M1-M7 的链字段取自后端自己的缓存行
(目标语言、同一条链)——客户端发什么都进不了 prompt;context token 与章节链回溯已退役。
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
from typing import Any, Final

from starlette.concurrency import run_in_threadpool

from ...ai.cache import InterpretationCache
from ...ai.prompts import (
    CHAPTER_CHAIN_PRODUCER, PROMPT_VERSIONS, REQUIRED_FIELDS, field_within_char_limit, render_prompt,
)
from ...context_assembler import (
    assert_content_hash,
    chapter_chart_context,
    compat_context,
    compute_chart,
    daily_context,
)
from ...engine.term_translations import translate_context
from ...errors import InterpretationCacheError, InvalidInputError, StaleSourceError
from ...models.interpret import (
    CHAPTER_MODULES,
    CHAPTERS_WITH_UPSTREAM,
    _COMPAT_MODULES,
    InterpretRequest,
)
from ...module_registry import MODULES
from .output_contracts import _strip_code_fences, canonical_chain_value
from .prompt_prep import _hash_parent_fingerprint, _prepare_prompt_and_key

logger = logging.getLogger(__name__)

# ---------- 链字段选行 / 源键核验的零件 ----------

_CHAPTER_UPSTREAMS: Final[dict[str, tuple[str, ...]]] = {
    m.name: m.chain_upstream for m in MODULES if m.chain_upstream}

# 翻译源链重建时最多尝试的源语言 M0 根数(按 generated_at 新→旧)。
# 正常用户的根 = 同盘同语言 M0 重生成残留,通常 1-2 个;上限挡「反复重生成 M0 攒根 →
# 每次翻译请求把全部根重建一遍」的 CPU 放大(每个根 = 逐上游行集查询 + 重渲染上游 prompt;
# 排盘每请求只做一次、各根共用同一份基础 context,见 _resolve_with_base,TASK-31.3)。
_MAX_SOURCE_ROOTS: Final[int] = 16


def _extract_chapter_output(text: str) -> dict | None:
    """缓存行原文 → 解析后的 JSON 对象(v1 输出契约;坏行/非对象 → None)。

    坏行(截断时代遗留)对链重建不可用,返回 None 由调用方跳过该行——
    这不是吞错:行级可用性是搜索空间剪枝,最终核验失败仍显式 409。
    """
    try:
        parsed = json.loads(_strip_code_fences(text))
    except (json.JSONDecodeError, RecursionError):
        # RecursionError 与 JSONDecodeError 同款按坏行剪枝(行是服务端
        # 生成,现实风险低;不捕获会 500,防御与 _canonicalize 一致)。
        return None
    return parsed if isinstance(parsed, dict) else None


def _render_upstream_prompt_hash(
    module: str, chart: str, verified_fields: dict[str, str], language: str,
) -> str | None:
    """按已核验上游字段 + 请求 chart 重渲染上游模块 prompt,返回 prompt_hash。

    与行生成路径(_prepare_prompt_and_key)同序:先 translate_context(源语言非 zh
    时 chart 会被 _translate_deep_context 翻译——跳过它则重渲染 hash 与 en/zh-hant
    行的生成 hash 永不相等,合法翻译恒 409),再渲染。链字段规范化由 render_prompt
    内联完成(单一决定点),本函数不再显式规范化,避免走查热路径双重规范化。
    context = REQUIRED_FIELDS[module] 中可由链提供的字段 + chart(上游 m1/m2/m3/m6
    的模板只消费这两类;用户输入字段 m4/m5 不在链上)。
    只按现役版本模板渲染(D2:目录里只有现役文件;调用方已先按版本排除旧版本行)。
    字段缺失(上游输出缺 key)/渲染失败 → None(该行不可核验,剪枝)。
    """
    required = REQUIRED_FIELDS[module]
    context: dict[str, str] = {}
    for name in required:
        if name == "chart":
            context["chart"] = chart
        elif name in verified_fields:
            context[name] = verified_fields[name]
        else:
            return None
    try:
        translated = translate_context(context, language, module)
        rendered = render_prompt(module, translated, language=language)
    except (InvalidInputError, KeyError, FileNotFoundError, ValueError) as e:
        # ChartJSONDecodeError(ValueError 子类,chart 非法 JSON)/术语
        # KeyError(翻译表缺)等:按「该行不可核验」剪枝(→ 409),不伪装成
        # 基础设施故障;但必须留痕——术语表 KeyError 属代码 bug,静默剪枝会让
        # 整条链的翻译恒 409 却无线索(每个 upstream × 版本最多记一次)。
        logger.warning(
            "interpret.server_context.upstream_render_failed upstream=%s "
            "prompt_version=%s language=%s error=%s: %s",
            module, PROMPT_VERSIONS[module], language, type(e).__name__, e)
        return None
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


# ---------- 入口 ----------

async def resolve_server_context(
    request: InterpretRequest, language: str, cache: InterpretationCache,
) -> InterpretRequest:
    """出生信息 → 重算命盘 → 组装 context,返回 context 已填好的请求。

    - chart / 每日 / 合盘:同步 CPU,线程池;重算 hash 须等于 content_hash(422)
    - v1 M1-M7:再按 parent_fingerprint 提示从缓存取链字段(D4b:找不到对应 M0 行 → 409;
      其余上游行须能由「已核验上游字段 + 盘」重渲染对键,见 _select_contribution)
    返回的请求 birth* / compat_context / name_* 清空、context 填好,后续代码不感知来源。
    返回值经 model_copy(update=) 产出,**不做二次 schema 校验**(合盘模块清空 birth_b 后
    过不了 schema 的互斥校验——这是刻意形态,勿对返回值再 validate);后续代码只读
    context / module / content_hash / target_date / parent_fingerprint / m4,m5 输入。
    """
    return await _resolve_with_base(
        request, language, cache,
        await run_in_threadpool(_assemble_context, request, language))


async def _resolve_with_base(
    request: InterpretRequest, language: str, cache: InterpretationCache,
    base_context: dict[str, Any],
) -> InterpretRequest:
    """在已组装好的基础 context 上补链字段,产出 context 已填好的请求。

    base_context 按模块族组装、已核对 content_hash(见 _assemble_context),不含链字段。
    内部先深拷贝一份再补:调用方传进来的 dict 不被修改,同一个请求里多个根(翻译原文
    核验按源语言 M0 根逐个重建源链)可以共用同一份基础 context、各走各的拷贝——出生
    信息在同一请求里不变,每个根都从出生信息重新排一遍盘纯属重复计算(TASK-31.3)。
    """
    context = copy.deepcopy(base_context)
    chain_from: list[str] = []
    if request.module in CHAPTERS_WITH_UPSTREAM:
        chain_from = list(_CHAPTER_UPSTREAMS[request.module])
        context.update(await _resolve_chain_fields(cache, request, language, context["chart"]))
    # 观测:只记 hash 前缀 / 模块 / 语言 / 上游模块名,不含出生信息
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
    assert req.birth is not None  # schema 已校验 birth 必填;None 即代码 bug
    if req.module in CHAPTER_MODULES:
        result = compute_chart(req.birth)
        assert_content_hash(result["content_hash"], req.content_hash, module=req.module)
        context = chapter_chart_context(result)
        # M4/M5 按需输入(age 为 int,其余 str,与模板占位符同形)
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
    上游字段 + 盘按现役模板重渲染对上键**的最新一行(旧版本行直接排除)——只信任可由
    真实链重建的行
    (注入键上的行、chart 漂移后的旧盘行都对不上键 → 排除)。
    chart 逐年漂移(current_year / current_luck)后旧链行对不上键 → 409 重生成
    (与翻译侧既有取舍同款,宁可重生成不可放松)。
    """
    fingerprint = req.parent_fingerprint or ""
    parent_hash = _hash_parent_fingerprint(fingerprint)
    # 本次走查需要的链字段全集:请求模块 + 其全部上游的 REQUIRED_FIELDS 并集(重渲染上游
    # 行要用的字段也在内)。上游行产出的这些字段缺任一(或超长)即整行不可用。
    needed: frozenset[str] = frozenset(REQUIRED_FIELDS[req.module]).union(
        *(REQUIRED_FIELDS[m] for m in _CHAPTER_UPSTREAMS[req.module]))
    verified: dict[str, str] = {}
    for upstream in _CHAPTER_UPSTREAMS[req.module]:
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
            chart, verified, language, needed)
        if contribution is None:
            raise StaleSourceError(
                f"上游章节 {upstream} 的缓存行不存在、产出不全或不属于当前链"
                f"(module={req.module});请从 M0 重新生成",
                content_hash=req.content_hash)
        verified.update(contribution)
    return verified


def _select_contribution(
    rows: list, upstream: str, parent_hash: str, fingerprint: str,
    chart: str, verified: dict[str, str], language: str, needed: frozenset[str],
) -> dict[str, str] | None:
    """从上游模块的缓存行里挑一行,返回它贡献的链字段(canonical);没有可用行 → None。

    rows = cache.get_module_rows 的 (CacheKey, interpretation, generated_at)。
    - M0(链根):parent_hash 为空且输出的 structure_fingerprint == 请求提示;M0 的
      prompt 只含盘(服务端组装,hash 已对账),行本身可信,fingerprint 即选择键
    - 其余上游:行版本须是现役版本(旧版本行无从重渲染 → 直接排除,D2),parent_hash 同链,
      且行键 prompt_hash == 「已核验上游字段 + 盘」按现役模板重渲染的 hash(注入行落在
      注入键、漂移行的旧盘,都对不上键 → 排除)
    - 坏行剪枝(整行不用,取下一行):非 JSON 对象;或该上游负责、本次走查需要的链字段
      缺任一 / 超 validate_context 长度上限。生成侧不校验输出字段的存在与长度,
      残缺行若被选中会让下游模块恒 422(非 409,客户端不会自愈)——宁可 409 重生成。
    同链多行(换模型重生成的变体并存)按 generated_at 取最新,取第一个可用行。
    needed = 本次走查需要的链字段全集(见 _resolve_chain_fields);上游产出但不被
    本次走查消费的字段不进 contribution(无人消费,也不影响重渲染的超集口径)。
    """
    expected_fields = frozenset(
        name for name, producer in CHAPTER_CHAIN_PRODUCER.items()
        if producer == upstream and name in needed)
    if upstream == "m0_structure":
        candidates = [r for r in rows if r[0].parent_hash == ""]
    else:
        candidates = [
            r for r in rows
            if r[0].parent_hash == parent_hash and r[0].user_input_hash == ""]
    candidates.sort(key=lambda r: str(r[2]), reverse=True)
    # 现役模板只有当前版本一份(D2):旧版本的上游行无从重渲染对键 → 直接排除(409 重生成)。
    # 期望 hash 与行版本无关,同版本多行只渲染一次(行集被刷大也不线性放大 CPU)
    expected: str | None = None
    expected_ready = False
    current_version = PROMPT_VERSIONS[upstream]
    for key, text, _ in candidates:
        out = _extract_chapter_output(text)
        if not out:
            continue  # 坏行剪枝
        if upstream == "m0_structure":
            if out.get("structure_fingerprint") != fingerprint:
                continue
        else:
            if key.prompt_version != current_version:
                continue
            if not expected_ready:
                expected = _render_upstream_prompt_hash(upstream, chart, verified, language)
                expected_ready = True
            if expected is None or key.prompt_hash != expected:
                continue  # 注入行 / 旧盘行:对不上真实链重建的键
        contribution: dict[str, str] = {}
        usable = True
        for name in expected_fields:
            value = canonical_chain_value(out.get(name))
            if value is None or not field_within_char_limit(name, value):
                usable = False  # 缺字段 / 超长:整行不可用,见 docstring
                break
            contribution[name] = value
        if not usable:
            continue
        return contribution
    return None


def _source_chain_fingerprints(cache: InterpretationCache, req: InterpretRequest,
                               source_language: str) -> list[str]:
    """源语言 M0 根行的 structure_fingerprint 去重清单(按 generated_at 新→旧)。

    翻译防伪按源语言重建链时用:M0 译文里的 fingerprint 是**译后**文本(翻译模板对
    JSON 字符串值一律翻译),请求回传的是目标语言 fingerprint,拿它去源语言行里找
    M0 根必不命中——源链的根只能从源语言行自己枚举。根行数有界(同盘同语言重生成
    残留,通常 1-2 行);超过 `_MAX_SOURCE_ROOTS` 时只取最新的那几个(当前链 = 最新根)。
    """
    try:
        rows = cache.get_module_rows(req.content_hash, "m0_structure", source_language)
    except Exception as e:
        logger.exception(
            "interpret.server_context.rows_failed module=m0_structure upstream=source error=%r", e)
        raise InterpretationCacheError(
            f"后端链字段缓存读失败({type(e).__name__}): {e}",
            content_hash=req.content_hash) from e
    seen: dict[str, str] = {}
    for key, text, generated_at in rows:
        if key.parent_hash != "":
            continue
        out = _extract_chapter_output(text)
        fp = (out or {}).get("structure_fingerprint")
        if isinstance(fp, str) and fp and fp not in seen:
            seen[fp] = generated_at  # ISO 8601 UTC,字典序即时序
    ordered = sorted(seen, key=lambda fp: seen[fp], reverse=True)
    if len(ordered) > _MAX_SOURCE_ROOTS:
        # 超限留痕:正常用户到不了;只试最新的 _MAX_SOURCE_ROOTS 个根(当前链 = 最新根)
        logger.warning(
            "interpret.server_context.source_roots_truncated module=%s roots=%d "
            "cap=%d content_hash=%s", req.module, len(ordered), _MAX_SOURCE_ROOTS,
            req.content_hash[:8])
        ordered = ordered[:_MAX_SOURCE_ROOTS]
    return ordered


def _with_root(birth_req: InterpretRequest, fingerprint: str) -> InterpretRequest:
    """把请求的链根提示换成源语言根 fingerprint(parent_hash 随之派生,不二次校验)。"""
    return birth_req.model_copy(update={"parent_fingerprint": fingerprint})


# ---------- 翻译 birth 路径的原文防伪 ----------

async def verify_server_translation_source(
    birth_req: InterpretRequest, cache: InterpretationCache, *,
    source_language: str, source_interpretation: str, target_date_iso: str | None,
    prompt_version: int, request_id: str, start: float, ai_client,
) -> bool:
    """birth 路径翻译原文防伪:按**源语言**组装源上下文 → 与生成同一代码路径算完整源键
    → has_interpretation_exact 逐字核验(prompt_hash / parent_hash / user_input_hash 三维全比)。

    注入链字段生成的行落在注入键,M4/M5 换输入生成的行 user_input_hash 不同,都与真实
    源键永不相等。

    源链的根(fingerprint):请求回传的是**目标语言** M0 译文的 fingerprint,与源语言
    M0 行的 fingerprint 文本不同(译后);所以 M1-M7 逐个尝试源语言 M0 根行的 fingerprint
    重建源链(见 _source_chain_fingerprints),任一条链对上精确源键即通过;全部对不上 →
    False(409)。无链模块(M0 / daily_fortune)不涉根,直接组装。

    仅合盘模块不走本函数(name_a/name_b 随语言本地化,源键算不出,用文本级核验)。
    """

    # 基础 context 只组装一次(含 hash 核对;每个根一张深拷贝,见 _resolve_with_base):
    # 根数上限 16,此前每个根都从出生信息重新排盘,注定失败的伪造请求要按根数烧 CPU。
    roots: list[str | None] = [None]  # None = 无链模块(M0 / daily_fortune),不换根
    if birth_req.module in CHAPTERS_WITH_UPSTREAM:
        roots = await run_in_threadpool(
            _source_chain_fingerprints, cache, birth_req, source_language)
        if not roots:
            return False  # 没有源语言 M0 根:不排盘直接 409(与拆分前一致)
    base_context = await run_in_threadpool(_assemble_context, birth_req, source_language)

    async def _exact_under(source_root_req: InterpretRequest) -> bool | None:
        """按给定请求(其 parent_fingerprint 即源链的根)重建源链并核验;不可重建 → None。"""
        try:
            source_req = await _resolve_with_base(
                source_root_req, source_language, cache, base_context)
        except StaleSourceError:
            return None  # 该根下的源链不可重建(行缺失 / 注入行):换下一个根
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
            # 只包缓存读失败(基础设施故障);组装 / 渲染侧的错误按其本来语义上抛
            # (StaleSourceError 已在上面接住;InvalidInputError 等与生成端点同码),
            # 不把请求面错误伪装成「后端原文核验读失败」。
            raise InterpretationCacheError(
                f"后端原文核验读失败({type(e).__name__}): {e}",
                request_id=request_id, content_hash=birth_req.content_hash) from e

    for fingerprint in roots:
        source_root_req = (birth_req if fingerprint is None
                           else _with_root(birth_req, fingerprint))
        verified = await _exact_under(source_root_req)
        if verified is None:
            continue  # 该根下的源链不可重建:换下一个根
        if verified:
            return True
    return False
