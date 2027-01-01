"""解读/翻译两端点共享的「校验 → context 翻译 → 渲染 → 算缓存键」(缓存键对齐的唯一实现)。

本文件由 TASK-30.10 从 api/interpret.py 纯搬移而来(函数体/常量/docstring 未改),
职责边界见包 __init__.py。
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import NamedTuple

from ...ai.cache_key import CacheKey
from ...ai.prompts import (
    PROMPT_VERSIONS, canonicalize_chain_fields, render_prompt, validate_context,
)
from ...engine.term_translations import ChartJSONDecodeError, translate_context
from ...errors import BaziCalculationFailedError, InvalidInputError
from ...models.interpret import InterpretRequest

logger = logging.getLogger(__name__)


def _hash_parent_fingerprint(fingerprint: str | None) -> str:
    """M0 structure_fingerprint → sha256 hex(作 CacheKey.parent_hash)。

    None / 空串 → 空串(M0 自身与无 parent 的模块,缓存键少一个维度)。
    用于 v1 链式调用:M0 重算后 fingerprint 变,M1-M7 缓存自动隔离。
    """
    if not fingerprint:
        return ""
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


# ---------- 端点共享层(D10.1:两个端点共用,禁止复制粘贴) ----------


class _PreparedPrompt(NamedTuple):
    """「校验 → context 翻译 → 渲染 → 算缓存键」的共享产物。

    /api/interpret 直接把 prompt 发给 LLM;/api/interpret/translate 只消费
    cache_key(渲染出的目标语言 prompt 决定 prompt_hash 维度——这正是
    「译文写入的键 = 目标语言正常生成会算出的键」对齐的机制:
    两个端点跑同一段代码,不复制粘贴)。
    """

    prompt_version: int
    translated_context: dict
    prompt: str
    cache_key: CacheKey
    log_ctx: dict


def _prepare_prompt_and_key(
    req: InterpretRequest,
    language: str,
    request_id: str,
    start: float,
    ai_client,
) -> _PreparedPrompt:
    """取版本 → context 翻译 → 校验 → 渲染 → hash → CacheKey(共享,纯 CPU)。

    错误包装与 /api/interpret 原行为逐字对齐(InvalidInputError 422 /
    术语 KeyError → BaziCalculationFailedError 500 / ChartJSONDecodeError →
    结构化 500 / FileNotFoundError → 500),两个端点的错误面一致。
    """
    # 1. 取 prompt_version(后端配置,不从客户端读)
    prompt_version = PROMPT_VERSIONS.get(req.module)
    if prompt_version is None:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.warning(
            "interpret.module_not_registered elapsed_ms=%.1f request_id=%s "
            "module=%s content_hash=%s",
            elapsed_ms, request_id, req.module, req.content_hash,
        )
        raise InvalidInputError(
            f"module={req.module} 尚未支持(PROMPT_VERSIONS 未注册)",
            request_id=request_id,
        )
    target_date_str = str(req.target_date) if req.target_date else None

    # 2. 校验 context + 渲染 prompt。缓存键必须覆盖 prompt 内容,否则同一
    # content_hash 携带不同 context 会污染跨用户缓存。
    # v1 链式字段先规范化:dict/list 链字段的 prompt_hash 取 canonical 形态,与缓存行里
    # 的序列化字节形式解耦——翻译防伪的源键重建(server_context)才能从上游缓存行
    # 精确复原生成键。
    if req.context is None:
        # context 是服务端内部承载字段,调用前须经 resolve_server_context 组装;
        # None 即调用序代码 bug,显式暴露(不交给下游 NoneType AttributeError)
        raise RuntimeError(
            "_prepare_prompt_and_key invariant violated: req.context is None "
            f"(module={req.module!r};须经 resolve_server_context 组装后再调用)")
    try:
        translated_context = canonicalize_chain_fields(
            req.module,
            translate_context(req.context, language, req.module),
        )
        validate_context(req.module, translated_context)
        prompt = render_prompt(req.module, translated_context, language=language)
    except InvalidInputError as e:
        e.request_id = request_id
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.warning(
            "interpret.validate_failed elapsed_ms=%.1f request_id=%s "
            "content_hash=%s module=%s target_date=%s error=%r",
            elapsed_ms, request_id, req.content_hash, req.module,
            target_date_str, e,
            exc_info=True,
        )
        raise
    except KeyError as e:
        # translate_context 术语未注册 → 500(后端配置问题,非用户错误)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.error(
            "interpret.translate_context_failed elapsed_ms=%.1f request_id=%s "
            "content_hash=%s module=%s language=%s error=%r",
            elapsed_ms, request_id, req.content_hash, req.module,
            language, e,
            exc_info=True,
        )
        raise BaziCalculationFailedError(
            f"术语翻译失败({e}),需补齐 term_translations.py 翻译表",
            request_id=request_id, content_hash=req.content_hash,
        ) from e
    except ChartJSONDecodeError as e:
        # chart 字段非 JSON(D4 B1 起由服务端组装,到不了这里;直调旁路输入的结构化 500)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.error(
            "interpret.translate_context_invalid_chart elapsed_ms=%.1f "
            "request_id=%s content_hash=%s module=%s language=%s error=%r",
            elapsed_ms, request_id, req.content_hash, req.module,
            language, e,
            exc_info=True,
        )
        raise BaziCalculationFailedError(
            f"context.chart 非合法 JSON({e}),"
            f"深度解析 chart 字段须为 JSON 字符串(v1 §1 schema)",
            request_id=request_id, content_hash=req.content_hash,
        ) from e
    except FileNotFoundError as e:
        # render_prompt 模板文件缺失 → 500(后端配置问题)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.error(
            "interpret.template_missing elapsed_ms=%.1f request_id=%s "
            "content_hash=%s module=%s language=%s error=%r",
            elapsed_ms, request_id, req.content_hash, req.module,
            language, e,
            exc_info=True,
        )
        raise BaziCalculationFailedError(
            f"prompt 模板缺失({e}),需补齐 prompts/{{language}}/ 目录",
            request_id=request_id, content_hash=req.content_hash,
        ) from e

    prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    parent_hash = _hash_parent_fingerprint(req.parent_fingerprint)

    log_ctx = {
        "request_id": request_id,
        "content_hash": req.content_hash,
        "module": req.module,
        "prompt_version": prompt_version,
        "target_date": target_date_str,
        "prompt_hash": prompt_hash,
        "provider": ai_client.provider,
        "model": ai_client.model,
        "parent_hash": parent_hash,
        "language": language,
    }
    cache_key = CacheKey(
        content_hash=req.content_hash,
        module=req.module,
        prompt_version=prompt_version,
        target_date=target_date_str,
        prompt_hash=prompt_hash,
        provider=ai_client.provider,
        model=ai_client.model,
        parent_hash=parent_hash,
        language=language,
    )
    return _PreparedPrompt(
        prompt_version=prompt_version,
        translated_context=translated_context,
        prompt=prompt,
        cache_key=cache_key,
        log_ctx=log_ctx,
    )
