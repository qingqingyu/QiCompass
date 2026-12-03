"""缓存命中行的禁词 / JSON 契约自愈(两端点共享)。

本文件由 TASK-30.10 从 api/interpret.py 纯搬移而来(函数体/常量/docstring 未改),
职责边界见包 __init__.py。
"""

from __future__ import annotations

import logging
import time

from starlette.concurrency import run_in_threadpool

from ...ai.cache import InterpretationCache
from ...ai.cache_key import CacheKey
from ...ai.forbidden_words import scan as scan_forbidden_words
from ...errors import AIProviderError, InterpretationCacheError, InterpretationForbiddenError

from .output_contracts import _validate_daily_fortune_json, _validate_v1_module_json

logger = logging.getLogger(__name__)


async def _load_validated_cache_row(
    cache: InterpretationCache,
    cache_key: CacheKey,
    module: str,
    log_ctx: dict,
    request_id: str,
    content_hash: str,
    start: float,
) -> dict | None:
    """查缓存 + 命中行的禁词/JSON 契约自愈(两端点共享)。

    Returns:
        命中且健康的行(含 interpretation / generated_at / provider / model),
        或 None(未命中 / 中毒行已删除落穿)。

    Raises:
        InterpretationCacheError(读/删失败) / InterpretationForbiddenError
        (命中行含禁词,删后显式拦截)
    """
    try:
        cached_row = await run_in_threadpool(cache.get, cache_key)
    except Exception as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "interpret.cache_get_failed elapsed_ms=%.1f %s error=%s",
            elapsed_ms, log_ctx, e,
        )
        raise InterpretationCacheError(
            f"后端缓存读失败({type(e).__name__}): {e}") from e

    if cached_row is None:
        return None

    # 禁词扫描(防止老缓存被污染,US-COMP-04)
    forbidden_hits = scan_forbidden_words(cached_row["interpretation"])
    if forbidden_hits:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.warning(
            "interpret.cache_forbidden elapsed_ms=%.1f %s hits=%s",
            elapsed_ms, log_ctx, forbidden_hits,
        )
        await _invalidate_poisoned_cache(cache, cache_key, log_ctx)
        raise InterpretationForbiddenError(
            f"AI 解读包含禁词,已拦截(命中: {', '.join(forbidden_hits)})",
            request_id=request_id,
            content_hash=content_hash,
        )
    # v1 JSON 契约自愈 + daily 五键自愈:坏行删除后落穿重新生成
    # (纵深防御,详见 /api/interpret 步骤 3 注释)
    try:
        _validate_v1_module_json(module, cached_row["interpretation"])
        _validate_daily_fortune_json(module, cached_row["interpretation"])
    except AIProviderError as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.warning(
            "interpret.cache_invalid_json elapsed_ms=%.1f %s error=%s"
            " — 删除中毒缓存,落穿重新生成",
            elapsed_ms, log_ctx, e,
        )
        await _invalidate_poisoned_cache(cache, cache_key, log_ctx)
        return None
    return cached_row


async def _invalidate_poisoned_cache(
    cache: InterpretationCache,
    cache_key: CacheKey,
    log_ctx: dict,
) -> None:
    """删除被污染的缓存条目(禁词命中 / v1 坏 JSON)。失败抛 InterpretationCacheError(不吞,避免坏缓存无限循环)。

    设计决策:删除失败时不静默吞,因为吞掉会导致同一坏缓存被反复命中,
    用户每次重试都拿到同样的禁词错误,形成无限循环。抛 InterpretationCacheError
    让用户看到"缓存故障"(不同于"禁词拦截"),知道是基础设施问题。
    """
    try:
        await run_in_threadpool(cache.delete, cache_key)
    except Exception as e:
        logger.exception(
            "interpret.cache_delete_failed %s error=%s "
            "cached entry remains poisoned, manual cleanup may be needed",
            log_ctx, e,
        )
        raise InterpretationCacheError(
            f"删除被禁词污染的缓存失败({type(e).__name__}): {e}"
        ) from e
