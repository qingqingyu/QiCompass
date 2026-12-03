"""POST /api/interpret 解读 / 翻译 / 章末反馈三个端点与请求级编排(整体流程与线程池策略见包 __init__.py)。

本文件由 TASK-30.10 从 api/interpret.py 纯搬移而来(函数体/常量/docstring 未改),
职责边界见包 __init__.py。
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Final

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from ...ai.cache import InterpretationCache
from ...ai.forbidden_words import validate_interpretation
from ...ai.prompts import COMPATIBILITY_MODULES, PROMPT_VERSIONS
from ...ai.router import resolve_ai_client
from ...ai.singleflight import SingleflightCoalescer
from ...auth.dependencies import get_current_user_id
from ...config import AI_MAX_OUTPUT_TOKENS, resolve_temperature
from ...context_binding import verify_interpret_context
from ...engine.term_translations import build_translation_term_pairs
from ...errors import (
    AIProviderError, InterpretationCacheError, InvalidInputError, StaleSourceError,
)
from ...models.interpret import (
    ChapterFeedbackRequest, ChapterFeedbackResponse, InterpretRequest, InterpretResponse,
    TranslateRequest, V1_CHILDREN_MODULES, V1_MODULES,
)
from ..language import resolve_language

from .cache_guard import _load_validated_cache_row
from .compat_postprocess import (
    _COMPAT_POSTPROCESS_MODULES, _TRANSLATE_COMPAT_MODULES, _log_offchart_ganzhi,
    _maybe_replace_ab_labels,
)
from .output_contracts import (
    _assert_translation_fidelity, _parse_daily_source_interpretation,
    _parse_v1_source_interpretation, _validate_daily_fortune_json, _validate_v1_module_json,
)
from .prompt_prep import _prepare_prompt_and_key
from .server_context import (
    gate_client_path, resolve_server_context, verify_server_translation_source,
)
from .quota import (
    _REFUND_CONTRACT_EXEMPT_MODULES, _REFUND_FIDELITY_EXEMPT_MODULES, _enforce_daily_quota,
    _normalize_client_ip, _paid_bucket_owner, _quota_exhausted, _quota_tier, _raise_quota_exceeded,
    _refund_daily_quota, _require_entitlement,
)
from .translate_chain import _verify_v1_chain_translation_source

logger = logging.getLogger(__name__)


router = APIRouter()


@router.post("/api/interpret", response_model=InterpretResponse)
async def interpret(
    req: InterpretRequest,
    request: Request,
    current_user_id: str | None = Depends(get_current_user_id),
) -> InterpretResponse:
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    start = time.perf_counter()

    # 1.5 i18n:解析目标语言(从 X-QiCompass-Lang / Accept-Language header)
    # 解析层见 backend/app/api/language.py(i18n 决策 2:方案 4 双 header 混合)
    language = resolve_language(request)

    # 分模块路由:CacheKey 身份/生成调用/响应身份全吃 resolved
    ai_client = resolve_ai_client(request.app.state.ai_client, req.module)

    # 1-2. 校验 context + 渲染 prompt + 算缓存键(与 /api/interpret/translate
    # 共享 _prepare_prompt_and_key——D10.1 缓存键对齐的关键:两个端点跑同一段
    # 代码,译文写入的键与目标语言正常生成的键逐字段相等)
    #
    # D4 B1 双轨:birth 路径先在这里解析成 context 已填好的等价请求(重算命盘 +
    # 核对 content_hash + 从缓存取链字段),之后与客户端组装路径同一段代码;
    # 该路径不验 token(客户端发什么都进不了 prompt)。
    server_path = req.birth is not None
    if server_path:
        req = await resolve_server_context(req, language, request.app.state.cache)
    else:
        gate_client_path()
    prepared = _prepare_prompt_and_key(req, language, request_id, start, ai_client)

    # 2.2 context_token 验签(一刀切:免费+付费;仅客户端组装路径)。
    # context 核心字段(四柱/喜忌/日主强度等盘身)必须与排盘端点签发的
    # token 一致——「买一次盘给任意命盘生成付费内容」的通道在此关闭;
    # 翻译端点同闸(见 interpret_translate),否则伪造原文投毒共享键关不死。
    # 置于 _prepare 之后:形状非法的 context 先吃 422(客户端契约错误优先
    # 暴露),验签用 raw context(绑定字段与语言无关);仍在 entitlement /
    # 缓存 / LLM 之前,安全序不变。
    if not server_path:
        verify_interpret_context(
            req.context_token, module=req.module, content_hash=req.content_hash,
            context=req.context,
            target_date_iso=(req.target_date.isoformat()
                             if req.target_date else None),
        )
    prompt_version = prepared.prompt_version
    translated_context = prepared.translated_context
    prompt = prepared.prompt
    cache_key = prepared.cache_key
    log_ctx = prepared.log_ctx
    logger.info("interpret.start %s", log_ctx)

    # 2.5 Entitlement 检查(仅 PAID_MODULES;MONETIZATION.md M2 越狱保护核心防线)
    # 越狱设备绕过 iOS UI 直调 /api/interpret 付费 module → 此处拦下;
    # base module 映射(entitlement_base_module 单一事实源):
    # v1 m2-m7 → "bazi_deep"(单 SKU 解锁该盘全部深度付费内容;
    #                 bazi_deep_paid 遗留模块已删,权益名沿用)
    # compatibility_paid → "compatibility"
    # (v1 m2-m7 必须按 bazi_deep 查:iOS redeem 恒写 bazi_deep,按原名查会让已购用户 403)
    entitlement = await _require_entitlement(
        request, req, current_user_id, request_id)
    paid_owner = _paid_bucket_owner(entitlement, req, current_user_id)

    cache: InterpretationCache = request.app.state.cache

    # 3. 查后端缓存(禁词 + JSON 契约自愈,与 translate 端点共享)
    cached_row = await _load_validated_cache_row(
        cache, cache_key, req.module, log_ctx, request_id, req.content_hash,
        start,
    )
    if cached_row is not None:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "interpret.cache_hit elapsed_ms=%.1f %s",
            elapsed_ms, log_ctx,
        )
        return InterpretResponse(
            interpretation=cached_row["interpretation"],
            prompt_version=prompt_version,
            cached=True,
            generated_at=cached_row["generated_at"],
            provider=cached_row["provider"],
            model=cached_row["model"],
            language=language,
        )

    # 4. 调用选中 provider(async httpx 直接 await,不走线程池)
    #    singleflight 合并:同 key 并发只调一次 LLM,所有等待者共享结果
    #    (成本 + 延迟双省;多 worker 下各自独立,跨进程合并是 v2 Redis 的事)
    # 3.7 每日配额:仅对真烧 LLM 的调用计数(缓存命中已在上方返回);免费/付费分桶
    #     分档(付费走 PAID_DAILY_LIMIT 独立计数,收口 M4/M5 换输入无限烧的通道)。
    #     达限 429 不降级。扣/退移入 singleflight factory:只有真正发 LLM 的 leader
    #     扣 1 次(并发同 key 的 follower 共享结果不重复扣);provider 抛错退回。
    # v1 prompt 系统:按 module 分级 temperature(注册表声明,M0-M2=0.3 稳结构,
    # M3-M7=0.6 重质感)。
    #
    # 后置处理(4.2)/ 契约校验(4.4)/ 禁词(4.5)/ 写缓存(5)一并收进 factory:若放在
    # handler 侧 coalesce 之后执行,创建者请求被取消(客户端断连)时 shield 保护的
    # factory 照常烧完 LLM、扣掉配额,但结果随 handler 取消被丢弃——重试 = 再烧一次
    # LLM 再扣一次额度。收进 factory 后无论调用方存亡,成品必经验证并落缓存。
    logger.info("interpret.provider_called %s", log_ctx)
    sf: SingleflightCoalescer = request.app.state.llm_singleflight
    # CacheKey 是 frozen dataclass,自动 hashable,直接作 singleflight dict key
    # (语义对齐:同 cache key 的并发 LLM 调用合并为一次)
    sf_key = cache_key
    temperature = resolve_temperature(req.module)

    async def _generate() -> tuple[str, str]:

        # 已知取舍(记录不修):配额在 singleflight factory 内只按 **leader 的身份** 扣
        # ——并发同 key 的 follower 共享结果,自己的 bucket 不扣。即:leader 超额 →
        # 同 key 的有额用户一起 429;leader 有额 → 超额用户搭车白得一次。触发前提
        # 是不同用户同时对同一 (盘, module, 语言) 发起请求,实际并发窗口极窄;按身份
        # 分别扣需要把配额闸移出 factory 在 coalesce 外逐请求执行,会失去「并发重复
        # 请求只烧一次 LLM」的合并价值,得不偿失。iOS 侧 429 已映射达限态
        # (QUOTA_EXCEEDED → dailyLimitReached),误伤用户有明确出口。
        day = datetime.now(timezone.utc).date().isoformat()
        await _enforce_daily_quota(
            request, req, current_user_id, day, paid_owner=paid_owner)
        try:
            interpretation = await ai_client.interpret(
                prompt, temperature=temperature, module=req.module)
        except Exception as e:
            # 只在真烧过 LLM 的路径退回(配额已扣);QuotaExceededError 在扣费前抛出,
            # 不会走到这里。CancelledError 是 BaseException,不进 except Exception,不误退。
            # LLM 正常返回后的失败见 4.4/4.5 的分类退款(契约/截断/保真退,禁词不退)。
            # factory 内留痕:生成已收进共享任务,创建者断连且无跟随者时异常只被
            # singleflight done_callback 检索、无人日志——本行是该场景下共享失败的唯一锚点;
            # 消费侧 provider_failed 日志保留(标记谁收到了它)。
            logger.exception(
                "interpret.factory_provider_failed %s error=%r",
                log_ctx, e,
            )
            await _refund_daily_quota(
                request, req, current_user_id, day, paid_owner=paid_owner)
            raise

        # 4.2 合盘后置处理:A/B 代号确定性替换 + 干支接地违约观测。
        # 在禁词扫描/写缓存之前——扫描与缓存看到的都是最终文本。
        # 名字从 translated_context 取(请求无名字 → render_prompt 已 setdefault 兜底
        # "A"/"B",替换退化为恒等)。
        if req.module in _COMPAT_POSTPROCESS_MODULES:
            interpretation = _maybe_replace_ab_labels(
                interpretation,
                translated_context.get("name_a") or "A",
                translated_context.get("name_b") or "B",
                language,
            )
            _log_offchart_ganzhi(interpretation, translated_context, log_ctx)

        # 4.4 v1 JSON 契约校验:M0-M7 输出必须是完整 JSON 对象。截断/违约 →
        # AIProviderError(503),不进禁词扫描、不写缓存、不返回(半截 JSON 一旦入缓存,
        # iOS 渲染层 parse 失败退回散文 = 正文 JSON 裸奔,真机 m1_talent 实证)。
        # daily_fortune 五键契约同门:违约不进双层缓存,防 iOS 端「Retry 拿回同一段
        # 坏文本」的缓存毒化循环。
        try:
            _validate_v1_module_json(req.module, interpretation)
            _validate_daily_fortune_json(req.module, interpretation)
        except AIProviderError as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "interpret.v1_invalid_json elapsed_ms=%.1f %s error=%s",
                elapsed_ms, log_ctx, e,
            )
            # 分类退款:契约/截断失败属服务商侧非用户过错——校验已收进 factory,天然只由
            # 真正扣款的 leader 执行(follower 共享结果未扣款,退了会把自己 bucket 其他
            # 请求的计数减 1);受退款日上限保护。豁免范围见 _REFUND_CONTRACT_EXEMPT_MODULES
            # (链字段 / m4/m5 自由文本是客户端注入向量,可故意触发契约失败)。退款按
            # tier 桶:免费/付费各自封顶。
            if req.module not in _REFUND_CONTRACT_EXEMPT_MODULES:
                await _refund_daily_quota(
                request, req, current_user_id, day, paid_owner=paid_owner)
            raise

        # 4.5 禁词扫描(LLM 输出守卫,US-COMP-04)
        # 命中即拦截:不替换文本,不写缓存,不返回原文,直接抛错让客户端进入
        # error 态。禁词命中**不退**——用户可构造能触发禁词的输入,退款 = 免费烧
        # LLM 不扣额的通道(退款日上限只兜底,此处直接不进退款类)。
        validate_interpretation(
            interpretation,
            request_id=request_id,
            content_hash=req.content_hash,
            log_ctx=log_ctx,
        )

        # 5. 写缓存(同步 → 线程池)
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            await run_in_threadpool(
                cache.set, cache_key, interpretation, now_iso,
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "interpret.cache_set_failed elapsed_ms=%.1f %s error=%s",
                elapsed_ms, log_ctx, e,
            )
            raise InterpretationCacheError(
                f"后端缓存写失败({type(e).__name__}): {e}") from e
        # 合盘缓存归属联动:compat 模块 + 登录用户才记(匿名无账号可删)。best-effort
        # ——失败记日志不阻断生成(该行缓存不随删号清)
        if req.module in COMPATIBILITY_MODULES and current_user_id:
            try:
                await run_in_threadpool(
                    cache.link_compat_ownership,
                    req.content_hash, current_user_id,
                )
            except Exception as link_err:
                logger.warning(
                    "interpret.compat_ownership_link_failed %s error=%s",
                    log_ctx, link_err,
                )
        return interpretation, now_iso

    try:
        interpretation, now_iso = await sf.coalesce(sf_key, _generate)
    except AIProviderError as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "interpret.provider_failed elapsed_ms=%.1f %s error=%s",
            elapsed_ms, log_ctx, e,
        )
        # request_id 只在消费侧逐请求打:factory 内不戳共享异常对象(否则跟随者拿到
        # 创建者的 id);本行 → raise → 响应序列化之间无 await 点,并发消费者各自覆盖
        # 不影响各自响应。
        e.request_id = request_id
        raise
    # 非预期异常(AttributeError/TypeError 等代码 bug)不包装,
    # 向上抛由全局 handler 处理为 500,避免用 503 掩盖代码缺陷

    # 6. 返回(后置处理 4.2 / 契约校验 4.4 / 禁词 4.5 / 写缓存 5 已收进 factory:
    # 创建者请求被取消时 shield 保护的 factory 仍会完整跑完「LLM → 校验 → 落缓存」,
    # 重试命中缓存而不再烧 LLM/扣额度)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "interpret.ok elapsed_ms=%.1f cached=False %s",
        elapsed_ms, log_ctx,
    )
    return InterpretResponse(
        interpretation=interpretation,
        prompt_version=prompt_version,
        cached=False,
        generated_at=now_iso,
        provider=ai_client.provider,
        model=ai_client.model,
        language=language,
    )

# ---------- POST /api/interpret/translate(D10) ----------

# 客户端提交原文的长度硬上限:按 max_tokens × 语言系数折算字符数(D10.1)。
# zh/zh-hant ≈ 1 字/token(×1.5 含 JSON 结构开销余量);en ≈ 4 字符/token——按
# source_language 分档:统一 ×1.5 是按中文估的,en 长章(M1/M2/M3/M5/M7)合法输出可到
# 12k-16k 字符,会被误伤 422 → en→中翻译永久不可用。
# 上限目的只是拦「非本模块解读文本 / 滥用翻译端点当通用翻译器」,系数取宽侧。
_SOURCE_INTERPRETATION_CHAR_LIMITS: Final[dict[str, int]] = {
    "zh": int(AI_MAX_OUTPUT_TOKENS * 1.5),
    "zh-hant": int(AI_MAX_OUTPUT_TOKENS * 1.5),
    "en": int(AI_MAX_OUTPUT_TOKENS * 4),
}


def _render_translate_prompt(
    source_language: str, target_language: str, source_interpretation: str,
) -> str:
    """拼翻译 prompt(translate 模板按**目标语言**与当前版本取件 + 术语对 + 原文)。

    原文以拼接方式附加(不走 str.format_map):v1 模块原文是 JSON,含大量
    字面花括号,进 format_map 会 KeyError/误替换——模板只渲染 {term_table}
    一个安全占位符(术语对内容无花括号)。
    """
    from ...ai.prompts import _load_template

    pairs = build_translation_term_pairs(source_language, target_language)
    term_table = "\n".join(f"- {src} → {tgt}" for src, tgt in pairs)
    template = _load_template(
        "translate", target_language, PROMPT_VERSIONS["translate"])
    prompt = template.format_map({"term_table": term_table})
    return f"{prompt}{source_interpretation}\n===== 原文结束 ====="


@router.post("/api/interpret/translate", response_model=InterpretResponse)
async def interpret_translate(
    req: TranslateRequest,
    request: Request,
    current_user_id: str | None = Depends(get_current_user_id),
) -> InterpretResponse:
    """POST /api/interpret/translate — 已生成解读的跨语言翻译(D10)。

    切换语言后,已生成的深度解析(M0-M7)/ 合盘 / 每日运势按**翻译原文**落到
    目标语言缓存键,而不是重新解读(LLM 非确定性 → 同一张盘换个语言结论可能变,
    「换语言命就变了」违背「专业不忽悠」;每日运势另有硬约束:重生成会扣每日次数,
    次数耗尽时切语言当天一段新语言解读都看不到)。

    流程:
    1. 目标语言 = resolve_language(与 /api/interpret 同口径);
       source == 目标 → 422
    2. source_prompt_version ≠ 当前版本 → 409 STALE_SOURCE(走正常生成)
    3. 原文长度上限(按 source_language 分档系数,en 与 zh 系不同)→ 422
    3.5 原文形状前置校验(v1 / daily:非该模块形状 JSON → 422,不烧 LLM;
       daily 请求必须带 target_date——缓存键对齐的前提)
    4. 共享 _prepare_prompt_and_key:**译文写入的缓存键 = 目标语言下
       /api/interpret 会算出的键**(逐字段相等,含目标语言模板渲染出的
       prompt_hash / parent_hash / user_input_hash / language)——之后任何
       设备以目标语言请求 /api/interpret 都命中这份译文
    5. entitlement 同检(付费模块;翻译不另收费、不消耗次数)
    5.4 先查后译(前置到防伪之前):目标键命中 →
        cached=True 直接返回(不调 LLM、不走链式源核验——命中行写入时已过
        全量校验,token+entitlement 已拦住未授权读取);防伪通过后步骤 6
        同道再查一次(仅剩并发窗口落盘的译文可命中,免烧一次 LLM)
    5.5 服务端原文防伪(P1 安全收口):译文落的是**跨用户共享键**,客户端
       自由文本不可作为内容事实源——否则知道某盘出生数据的人可向该盘的
       目标语言键投毒任意文案。要求原文逐字存在于本后端为
       (content_hash, module, 当前版本, source_language) 生成过的缓存行;
       不可核验(清库 / 换环境 / 伪造)→ 409 STALE_SOURCE,客户端走重新生成
    7. translate 模板(按目标语言,当前版本)+ 术语对注入 + 原文 → LLM(singleflight)
    8. 保真校验(v1 JSON 递归同构 / 合盘章节数+名字)+ 禁词;失败显式
       AIProviderError,**不回退原文、不静默改走重新生成、不写缓存**
    9. 写缓存 + 返回(translated_from = source_language,来源只进日志不进 DB)
    """
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    start = time.perf_counter()
    language = resolve_language(request)

    # 1. 同语言翻译 → 422(客户端缓存行语言判定出错时的防御)
    if req.source_language == language:
        raise InvalidInputError(
            f"source_language({req.source_language})与目标语言({language})"
            f"相同,无需翻译", request_id=request_id)

    # 2. 陈旧原文 → 409:原文来自旧 prompt,本来就该按新版本重新生成,
    #    翻译会把旧版叙事固化进新版本键空间。客户端收到后走正常
    #    /api/interpret(重生成不视为失败重试,不反复弹翻译入口)。
    current_version = PROMPT_VERSIONS.get(req.module)
    if current_version is None:
        # schema 白名单 ⊆ PROMPT_VERSIONS,这里到不了;显式暴露失同步 bug
        raise RuntimeError(
            f"module={req.module!r} 在 TRANSLATE_MODULES 但不在 PROMPT_VERSIONS"
            f"(白名单与版本表失同步,代码 bug)")
    if req.source_prompt_version != current_version:
        logger.warning(
            "interpret.translate.stale_source request_id=%s module=%s "
            "source_prompt_version=%s current=%s",
            request_id, req.module, req.source_prompt_version, current_version,
        )
        raise StaleSourceError(
            f"原文 prompt_version={req.source_prompt_version} 已过期"
            f"(当前 {current_version}),请按正常 /api/interpret 重新生成",
            request_id=request_id, content_hash=req.content_hash)

    # 3. 长度上限(防免费通用翻译器滥用,D10.1;系数按 source_language 分档)
    char_limit = _SOURCE_INTERPRETATION_CHAR_LIMITS[req.source_language]
    if len(req.source_interpretation) > char_limit:
        raise InvalidInputError(
            f"source_interpretation 长度 {len(req.source_interpretation)} 超上限"
            f" {char_limit}"
            f"(按该模块 max_tokens 与原文语言折算;疑似非本模块解读文本)",
            request_id=request_id)

    # 3.5 原文形状前置校验(422 客户端输入错误):非该模块形状的原文
    # 不烧 LLM 就拒掉——保真校验(步骤 8)兜底复检,两层同 helper 同口径。
    if req.module in V1_MODULES:
        _parse_v1_source_interpretation(req.module, req.source_interpretation)
    elif req.module == "daily_fortune":
        _parse_daily_source_interpretation(req.source_interpretation)

    # 分模块路由:translate 按源模块路由(译后内容落当前翻译 client 的键)
    ai_client = resolve_ai_client(request.app.state.ai_client, req.module)

    # 4. 共享「校验 → 翻译 → 渲染 → 算 key」(缓存键对齐的关键,见 docstring)
    # D4 B1 双轨:birth 路径先解析成等价请求(目标语言的链字段取自目标语言缓存行),
    # 之后与客户端组装路径同一段代码;不验 token。
    cache: InterpretationCache = request.app.state.cache
    server_path = req.birth is not None
    # 5.5 的源语言精确核验要用 birth 路径的原始请求(带出生信息);client 路径不用
    original_req = req
    if server_path:
        req = await resolve_server_context(req, language, cache)
    else:
        gate_client_path()
    prepared = _prepare_prompt_and_key(req, language, request_id, start, ai_client)
    prompt_version = prepared.prompt_version
    translated_context = prepared.translated_context
    cache_key = prepared.cache_key
    log_ctx = prepared.log_ctx
    logger.info(
        "interpret.translate.start %s source_language=%s",
        log_ctx, req.source_language,
    )

    # 4.2 context_token 验签(与 /api/interpret 同一道;仅客户端组装路径):
    # 翻译写跨用户共享键,context 盘身必须与 token 一致——「受害者 hash +
    # 自己生成的原文 + 受害者 context」投毒目标语言键的通道依赖此闸关闭。
    # 置于 _prepare 之后(同 /api/interpret:形状 422 优先),entitlement 之前。
    if not server_path:
        verify_interpret_context(
            req.context_token, module=req.module, content_hash=req.content_hash,
            context=req.context,
            target_date_iso=(req.target_date.isoformat()
                             if req.target_date else None),
        )

    # 5. entitlement(与 /api/interpret 完全同一道;不另收费、不消耗次数)
    entitlement = await _require_entitlement(
        request, req, current_user_id, request_id)
    paid_owner = _paid_bucket_owner(entitlement, req, current_user_id)

    async def _cached_hit_response() -> InterpretResponse | None:
        """目标键缓存命中 → cached=True 响应(D10.1 共享,5.4 与步骤 6 同一道)。

        命中行可能是他设备正常生成 / 先前翻译,同键内容等价,不区分来源
        (translated_from=None,来源只进日志不进 DB)。未命中 / 中毒行已删
        落穿 → None。禁词/JSON 契约自愈由 _load_validated_cache_row 承担。
        """
        cached_row = await _load_validated_cache_row(
            cache, cache_key, req.module, log_ctx, request_id, req.content_hash,
            start,
        )
        if cached_row is None:
            return None
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "interpret.translate.cache_hit elapsed_ms=%.1f %s",
            elapsed_ms, log_ctx,
        )
        return InterpretResponse(
            interpretation=cached_row["interpretation"],
            prompt_version=prompt_version,
            cached=True,
            generated_at=cached_row["generated_at"],
            provider=cached_row["provider"],
            model=cached_row["model"],
            language=language,
            translated_from=None,
        )

    # 5.4 先查后译,提前到原文防伪**之前**:v1 M1-M7 的链式源核验要按分支×版本
    # 重渲染上游(CPU 最重的一步),目标语言已有缓存时纯属白走——且持有 token 者可
    # 反复请求同一叶子模块把走查当 CPU 放大器。
    # 安全性:目标缓存行的内容在**写入时**已经过当时的生成/翻译全量校验,本请求又
    # 已过 token 验签(盘身一致)+ entitlement(付费门),直接返回不引入新内容面。
    # 「命中即免走查」挡不住主动 miss:目标键含客户端可控的链式字段值,每换一个值必
    # miss → 走查照样跑——故 5.45 对达限 bucket 加配额 peek 闸,连走查都不进。
    hit = await _cached_hit_response()
    if hit is not None:
        return hit

    # 5.45 配额 peek 闸:走查(5.5)不烧 LLM 原本不计配额,但达限 bucket 换链字段值
    # 重放 = 无限 CPU;peek 只读不消费,真烧 LLM 的扣计数仍在 factory 内(leader 一次)。
    # 付费同样 peek:「factory 内 PAID_DAILY_LIMIT 硬闸」只界定 LLM 烧次,付费桶耗尽后
    # 的走查重放仍是免费 CPU——与免费洞同构,peek 与 enforce 同 tier 同桶。达限 429 与
    # factory 内 429 同错误面,客户端既有 429 处理接管;缓存命中在 peek 之前返回,合法
    # 达限用户命中不受影响。
    day = datetime.now(timezone.utc).date().isoformat()
    tier, limit = _quota_tier(req)
    if await _quota_exhausted(
            request, req, current_user_id, day, paid_owner=paid_owner):
        logger.warning(
            "interpret.translate.quota_peek_exceeded tier=%s request_id=%s "
            "module=%s content_hash=%s",
            tier, request_id, req.module, req.content_hash,
        )
        _raise_quota_exceeded(req.content_hash, tier=tier, limit=limit)

    # 5.5 服务端原文防伪(P1 安全收口,见端点 docstring):原文必须逐字存在于本后端
    # 为该盘 / 该模块 / 当前版本 / source_language 生成过的缓存行,否则翻译会把客户端
    # 伪造文本固化进跨用户共享键。不可核验 → 409 STALE_SOURCE(iOS 既有 STALE 处理 =
    # 清提议走重新生成,不会陷入重试翻译循环);正常流不受影响——iOS 本地原文就是后端
    # 生成后逐字存档的那份,后端缓存行持久(无 TTL)。
    #
    # 分支口径:
    # - 合盘(两条路径同):name_a/name_b 随语言本地化(Compatibility.selfReferenceYou
    #   你/you),服务端算不出源语言 name 值,保留宽松文本核验(单独记风险)。
    # - birth 路径(合盘之外):服务端自己有盘与链——按**源语言**组装源上下文,走与生成
    #   同一代码路径(_prepare_prompt_and_key)算出完整源键后精确比对
    #   (verify_server_translation_source);链行先过「可由已核验上游字段 + 盘重渲染对键」
    #   的筛(同 _select_contribution),注入行 / M4-M5 换输入生成的行都对不上源键。
    # - client 路径 v1 M1-M7:请求携带**目标语言**链式字段,源键不可由请求 context 重渲染
    #   (按请求重渲染会让合法翻译恒 409);改为从缓存按上游链递归核验后精确重建源键
    #   (_verify_v1_chain_translation_source)——链字段注入生成的行落在注入键上,与
    #   真实链重建的键永不相等,投毒通道保持关死。
    # - client 路径 v1 M0 / daily:context 全部确定性(M0 仅 chart,daily 的 date 固定中文格式),
    #   按源语言重渲染即原文生成键,精确比对。
    # target_date 一并进防伪:daily_fortune 不比对日期会让昨天的原文通过核验、译文写进
    # 今天的共享键;schema 层 target_date_matches_module 已保证 daily 请求必带(缺 → 422)。
    target_date_iso = req.target_date.isoformat() if req.target_date else None
    if req.module in _TRANSLATE_COMPAT_MODULES:
        try:
            source_verified = await run_in_threadpool(
                cache.has_interpretation_text,
                req.content_hash, req.module, current_version,
                req.source_language, req.source_interpretation,
                target_date_iso,
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "interpret.translate.source_verify_failed elapsed_ms=%.1f %s "
                "error=%r", elapsed_ms, log_ctx, e,
            )
            raise InterpretationCacheError(
                f"后端原文核验读失败({type(e).__name__}): {e}") from e
    elif server_path:
        # D4 B1:服务端有盘与链,按源语言组装源上下文 → 完整源键精确核验(prompt_hash /
        # parent_hash / user_input_hash 三维全比,与旧路径 M0 / daily 分支同判据;链行经
        # _select_contribution 的重渲染对键筛,注入行进不来)。纯文本级核验对本路径
        # 不够:双轨期旧客户端路径仍能写入注入链字段的行,M4/M5 换输入生成的行也和
        # 受害者输入不同——不比对键,译文就会落进真实链 / 受害者输入的目标语言共享键。
        source_verified = await verify_server_translation_source(
            original_req, cache,
            source_language=req.source_language,
            source_interpretation=req.source_interpretation,
            target_date_iso=target_date_iso, prompt_version=current_version,
            request_id=request_id, start=start, ai_client=ai_client)
    elif req.module in V1_CHILDREN_MODULES:
        source_verified = await _verify_v1_chain_translation_source(
            request, req, req.source_language, req.source_interpretation,
            target_date_iso, current_version, request_id, start)
    else:
        # v1 M0 / daily:按源语言重渲染得完整源缓存键(prompt_hash/
        # parent_hash/user_input_hash)。重渲染的 422/500 语义与
        # /api/interpret 同源,原样上抛不包装为缓存错误(源 context 本应
        # 合法,违例即客户端/配置错误,不该伪装成基础设施故障)。
        # 纯 CPU,放线程池防阻塞事件循环(M1-M7 链重建侧
        # _verify_v1_chain_translation_source 同款)。
        source_prepared = await run_in_threadpool(
            _prepare_prompt_and_key, req, req.source_language,
            request_id, start, ai_client)
        try:
            source_verified = await run_in_threadpool(
                cache.has_interpretation_exact,
                req.content_hash, req.module, source_prepared.prompt_version,
                req.source_language, req.source_interpretation,
                source_prepared.cache_key.prompt_hash,
                source_prepared.cache_key.parent_hash,
                source_prepared.cache_key.user_input_hash,
                target_date_iso,
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "interpret.translate.source_verify_failed elapsed_ms=%.1f %s "
                "error=%r", elapsed_ms, source_prepared.log_ctx, e,
            )
            raise InterpretationCacheError(
                f"后端原文核验读失败({type(e).__name__}): {e}") from e
    if not source_verified:
        logger.warning(
            "interpret.translate.source_unverified request_id=%s module=%s "
            "source_language=%s content_hash=%s source_len=%d",
            request_id, req.module, req.source_language, req.content_hash,
            len(req.source_interpretation),
        )
        raise StaleSourceError(
            f"原文在后端缓存不可核验(module={req.module},source_language="
            f"{req.source_language};清库/换环境后请重新生成,伪造原文不予翻译)",
            request_id=request_id, content_hash=req.content_hash)

    # 6. 先查后译(与 5.4 同一道,非冗余):5.4 miss 到此处之间隔着原文
    # 防伪(纯读不写),另一并发请求(同键翻译/生成)恰在此窗口落盘时,
    # 此处命中可免烧一次 LLM——这是 5.4 前置后本检查仅剩的存在价值,
    # 语义与 D10.1「译文落目标键后任何设备直接命中」一致。
    hit = await _cached_hit_response()
    if hit is not None:
        return hit

    # 7. 翻译 prompt + LLM(singleflight 按目标 cache_key 合并同 key 并发)。
    #    键加 "translate" 命名空间:翻译与 /api/interpret 共用 llm_singleflight 且
    #    cache_key 相同,但两边 factory 发的 prompt 不同——同盘同模块并发时后到方会
    #    拿到对方的 LLM 结果(生成方拿到译文 / 翻译方拿到生成文本并被保真校验误判
    #    503),结果还写进共享缓存键。隔离后各自只与同端点并发合并。
    translate_prompt = _render_translate_prompt(
        req.source_language, language, req.source_interpretation)
    logger.info(
        "interpret.translate.provider_called %s source_language=%s target=%s",
        log_ctx, req.source_language, language,
    )
    # 每日配额(与 /api/interpret 同一道,免费/付费分桶分档):真烧 LLM 的翻译计数
    # (付费翻译同计 paid 桶——源文须先落缓存行,翻译侧消耗有界,计数只为护栏口径统一)。
    # 扣/退移入 singleflight factory(同 /api/interpret:leader 扣一次、provider 抛错退回)。
    # 后置处理(7.5)/ 保真校验(8)/ 写缓存(9)一并收进 factory(理由同 /api/interpret:
    # 创建者请求被取消时校验+写缓存若在 handler 侧随请求一起被取消,结果丢弃,重试 =
    # 再烧一次 LLM 再扣一次额度);退款按分类口径(provider 抛错/保真失败退,禁词不退,
    # 均受退款日上限保护,见 factory 内注释)。
    sf: SingleflightCoalescer = request.app.state.llm_singleflight

    async def _generate_translation() -> tuple[str, str]:
        day = datetime.now(timezone.utc).date().isoformat()
        # paid_owner 必传:漏传时扣次按请求者身份找桶,而本端点 peek(前置)与退款
        # (下方两处)按 entitlement 主体找桶——同一笔匿名购买被多个登录账号翻译时,
        # 每号各开一个付费桶,且扣 A 桶退 B 桶、B 桶无消耗行时退款 no-op 仍烧退款计数
        # (B 桶有消耗行时更糟:合法计数被退款冲掉)。
        await _enforce_daily_quota(
            request, req, current_user_id, day, paid_owner=paid_owner)
        try:
            translated = await ai_client.interpret(
                translate_prompt,
                temperature=resolve_temperature("translate"),
                # 监控维度加 translate: 前缀:翻译与生成同 module 名混在一个桶,失败率
                # 分不出哪类出问题;module 形参仅 MeteredAIClient 消费,真实 client 不消费,
                # 前缀不影响缓存键/配额桶(各自独立维度)。
                module=f"translate:{req.module}",
            )
        except Exception as e:
            # factory 内留痕(同 /api/interpret 4.1):创建者断连且无跟随者时异常只被
            # done_callback 检索、无人日志。
            logger.exception(
                "interpret.translate.factory_provider_failed %s error=%r",
                log_ctx, e,
            )
            await _refund_daily_quota(
                request, req, current_user_id, day, paid_owner=paid_owner)
            raise

        # 7.5 合盘后置处理(A/B 代号兜底 + 干支接地观测,与 /api/interpret 同款)
        name_a = translated_context.get("name_a") or "A"
        name_b = translated_context.get("name_b") or "B"
        if req.module in _TRANSLATE_COMPAT_MODULES:
            translated = _maybe_replace_ab_labels(
                translated, name_a, name_b, language)
            _log_offchart_ganzhi(translated, translated_context, log_ctx)

        # 8. 保真校验(同构/章节/名字)+ 禁词;失败显式抛错,不写缓存(D10.3)
        try:
            _assert_translation_fidelity(
                req.module, req.source_interpretation, translated,
                name_a, name_b)
        except AIProviderError as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "interpret.translate.fidelity_failed elapsed_ms=%.1f %s error=%s",
                elapsed_ms, log_ctx, e,
            )
            # 分类退款:v1/daily 的源文经链走查/精确键核验为缓存原文,保真失败 =
            # 服务商侧非用户过错,退;合盘豁免不退——豁免范围见 _REFUND_FIDELITY_EXEMPT_MODULES
            # (name_a/name_b 是用户输入、不在 token 绑定集,中文常用单字名可确定性触发保真
            # 失败)。校验已收进 factory,天然只由真正扣款的 leader 执行;退款受日上限保护。
            if req.module not in _REFUND_FIDELITY_EXEMPT_MODULES:
                await _refund_daily_quota(
                request, req, current_user_id, day, paid_owner=paid_owner)
            raise
        # 禁词不退(用户输入可触发的失败退款 = 免费烧 LLM 通道;同 /api/interpret 4.5)
        validate_interpretation(
            translated,
            request_id=request_id,
            content_hash=req.content_hash,
            log_ctx=log_ctx,
        )

        # 9. 写缓存(键 = 目标语言正常生成的键)
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            await run_in_threadpool(
                cache.set, cache_key, translated, now_iso,
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "interpret.translate.cache_set_failed elapsed_ms=%.1f %s error=%s",
                elapsed_ms, log_ctx, e,
            )
            raise InterpretationCacheError(
                f"后端缓存写失败({type(e).__name__}): {e}") from e
        # 合盘缓存归属联动(同生成路;翻译行同样含对方称呼)
        if req.module in COMPATIBILITY_MODULES and current_user_id:
            try:
                await run_in_threadpool(
                    cache.link_compat_ownership,
                    req.content_hash, current_user_id,
                )
            except Exception as link_err:
                logger.warning(
                    "interpret.translate.compat_ownership_link_failed %s error=%s",
                    log_ctx, link_err,
                )
        return translated, now_iso

    try:
        translated, now_iso = await sf.coalesce(
            ("translate", cache_key), _generate_translation,
        )
    except AIProviderError as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "interpret.translate.provider_failed elapsed_ms=%.1f %s error=%s",
            elapsed_ms, log_ctx, e,
        )
        e.request_id = request_id
        raise

    # 7.5 / 8 / 9(后置处理/保真校验/写缓存)已收进 factory,见上方注释;
    # 下方直接用 factory 产出的 (translated, now_iso) 返回
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "interpret.translate.ok elapsed_ms=%.1f cached=False %s "
        "source_language=%s target=%s",
        elapsed_ms, log_ctx, req.source_language, language,
    )
    return InterpretResponse(
        interpretation=translated,
        prompt_version=prompt_version,
        cached=False,
        generated_at=now_iso,
        provider=ai_client.provider,
        model=ai_client.model,
        language=language,
        translated_from=req.source_language,
    )


@router.post(
    "/api/interpret/feedback", response_model=ChapterFeedbackResponse)
async def chapter_feedback(
    req: ChapterFeedbackRequest, request: Request
) -> ChapterFeedbackResponse:
    """章末「准 / 不准」反馈落表。

    免鉴权 + 幂等尽力而为:同 (content_hash, module, IP, 日) 重复与达
    IP 日限都回 200(差异只在日志与落表与否);prompt_version / provider /
    model 由 store 从 interpretation_cache 同行 best-effort 反查(miss 落
    NULL)——客户端只报展示层事实,禁止客户端自报版本/模型(可伪造,分析
    失真)。store 层 sqlite 异常显式上抛(反馈是旁路但不静默吞失败)。
    """
    from ...ai.feedback_store import FeedbackOutcome

    store = request.app.state.chapter_feedback_store
    # IP 归一化(对齐 _free_quota_bucket / daily_ask):幂等键与 IP 日限都以 client_ip
    # 为键,不归一化 = IPv6 在 /64 内换址即绕过同章幂等(灌假反馈污染版本/模型对比)
    # 且日限失效;::ffff: 映射形态与裸 IPv4 也须收敛为同一键。
    client_ip = _normalize_client_ip(
        request.client.host if request.client else "unknown")
    start = time.perf_counter()
    try:
        outcome = await run_in_threadpool(
            store.record,
            content_hash=req.content_hash,
            module=req.module,
            verdict=req.verdict,
            section=req.section,
            app_language=req.app_language,
            client_ip=client_ip,
        )
    except Exception as e:
        # 落库失败 = 基础设施故障(与 cache 层同生死),500 + 留痕,不吞
        logger.exception(
            "interpret.chapter_feedback.store_failed elapsed_ms=%.1f "
            "module=%s verdict=%s error=%s",
            (time.perf_counter() - start) * 1000,
            req.module, req.verdict, e,
        )
        raise
    elapsed_ms = (time.perf_counter() - start) * 1000
    if outcome == FeedbackOutcome.RECORDED:
        logger.info(
            "interpret.chapter_feedback.recorded elapsed_ms=%.1f module=%s "
            "verdict=%s section=%s language=%s",
            elapsed_ms, req.module, req.verdict,
            req.section or "-", req.app_language,
        )
    else:
        # DUPLICATE / RATE_LIMITED:客户端语义无差,只留痕
        logger.info(
            "interpret.chapter_feedback.skipped elapsed_ms=%.1f module=%s "
            "outcome=%s",
            elapsed_ms, req.module, outcome.value,
        )
    return ChapterFeedbackResponse(status="ok")
