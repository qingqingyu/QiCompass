"""权益接口:/api/entitlement/redeem(购买后同步)与 /api/entitlement/rebind(改绑,TASK-32.4)。

 redeem — iOS 购买完成后同步 entitlement 到后端(M2b)。

**鉴权可选**(2026-09-27 匿名购买改造):无 JWT → 匿名 redeem,行落
user_id NULL(user_local_id 维度兜底查询);带 JWT → 绑账号维度。
幂等分支撞到"匿名行 + JWT 请求"时顺手补绑(claim_user_id),覆盖
backfill(登录时点)够不到的竞态行。恶意/坏 token 仍然 401。

流程:
1. 幂等查表:同 transaction_id 已 active → 直接返回(不重复调 Apple;
   JWT 在场且存量行 user_id NULL → 先 claim_user_id 补绑再返回)
2. 幂等查表:同 transaction_id 已 inactive → 403(已退款/撤销,不能重新激活)
3. Apple 验证:verify_transaction(transaction_id)
   - 网络/签名/SDK 失败 → 502 AppleVerificationError
   - Apple 返回 is_refunded=True → 403 EntitlementError(理论上 webhook 已经处理)
4. 校验 product_id 匹配请求中的 product_id(防 iOS 传错),
   并按 PRODUCT_MODULE_MAP 校验 module 与 SKU 固定对应(防跨 SKU redeem)
5. 写表(INSERT OR IGNORE,极小概率并发 redeem)
6. 返回 entitled=true + 时间戳

错误显式传播(对齐 backend/app/api/interpret/):
- Apple 调用失败不吞,抛 AppleVerificationError
- DB 失败不吞,抛 InterpretationCacheError(复用 500 体系)
- product_id 不匹配不静默接受,抛 AppleVerificationError
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from ..context_assembler import compute_chart
from ..engine.compatibility import compute_compatibility_hash
from ..entitlement import AppleServerAPI, EntitlementStore
from ..entitlement.rebind import COMMITTABLE, RebindOwner
from ..errors import (
    AppleVerificationError,
    BaziError,
    EntitlementError,
    InterpretationCacheError,
    RebindConflictError,
)
from ..auth.dependencies import get_current_user_id, require_authenticated_user
from .rate_limit import require_rate_limit
from ..models.entitlement import (
    PRODUCT_MODULE_MAP,
    EntitlementListItem,
    EntitlementListResponse,
    EntitlementRedeemRequest,
    EntitlementRebindRequest,
    EntitlementRebindResponse,
    EntitlementRedeemResponse,
    RebindItem,
    RebindItemResult,
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/api/entitlement/redeem", response_model=EntitlementRedeemResponse)
async def redeem(
    req: EntitlementRedeemRequest, request: Request,
    current_user_id: str | None = Depends(get_current_user_id),
) -> EntitlementRedeemResponse:
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    start = time.perf_counter()

    store: EntitlementStore = request.app.state.entitlement_store
    apple: AppleServerAPI = request.app.state.apple_server_api

    log_ctx = {
        "request_id": request_id,
        "transaction_id": req.transaction_id,
        "product_id": req.product_id,
        "content_hash": req.content_hash,
        "module": req.module,
        # user_local_id 脱敏只留前 8 位(2026-10-07:get_active 按它兜底查询,
        # 全文进日志 = 泄露即可冒用购买记录;DB 存全文不受影响)
        "user_local_id": req.user_local_id[:8],
    }
    logger.info("entitlement.redeem.start %s", log_ctx)

    # 1. 幂等查表(同 transaction_id 已存在)
    try:
        existing = await run_in_threadpool(
            store.get_by_transaction, req.transaction_id)
    except Exception as e:
        logger.exception(
            "entitlement.redeem.lookup_failed %s error=%r", log_ctx, e)
        raise InterpretationCacheError(
            f"entitlement 查询失败({type(e).__name__}): {e}",
            request_id=request_id, content_hash=req.content_hash,
        ) from e

    if existing is not None:
        if existing["is_active"] == 1:
            # 幂等命中核对(2026-08-23 修复):请求的 content_hash/module/user
            # 必须与存量行一致,否则拒绝。防止拿到他人 transaction_id 的调用方
            # 换自己的 hash 骗 entitled=true 响应(iOS 会据此写一条错配的
            # 本地镜像,UI 出现假解锁)。user 维度双轨:同 user_id(跨设备新
            # user_local_id 场景)或同 user_local_id 任一命中即认可。
            if (existing["content_hash"] != req.content_hash
                    or existing["module"] != req.module):
                logger.warning(
                    "entitlement.redeem.mismatch_reject %s "
                    "existing_content_hash=%s existing_module=%s",
                    log_ctx, existing["content_hash"], existing["module"])
                raise EntitlementError(
                    f"交易 {req.transaction_id} 已绑定其他 content_hash/module,"
                    f"与请求不一致,拒绝幂等返回",
                    request_id=request_id, content_hash=req.content_hash,
                )
            user_match = (
                # 匿名请求(current_user_id=None)不允许走 user_id 维度匹配,
                # 否则匿名行(user_id NULL)会出现 None==None 恒真,任何匿名
                # 调用方都能幂等命中他人交易(2026-09-27 收紧)
                (current_user_id is not None
                    and existing.get("user_id") == current_user_id)
                or existing.get("user_local_id") == req.user_local_id
            )
            if not user_match:
                logger.warning(
                    "entitlement.redeem.user_mismatch_reject %s "
                    "existing_user_id=%s",
                    log_ctx, existing.get("user_id"))
                raise EntitlementError(
                    f"交易 {req.transaction_id} 不属于当前用户,拒绝幂等返回",
                    request_id=request_id, content_hash=req.content_hash,
                )
            # 匿名行 + JWT 请求 → 补绑(登录后 redeem 撞到匿名时期购买的行;
            # backfill 只覆盖登录时点之前落库的行,这里覆盖竞态行)
            if current_user_id is not None and existing.get("user_id") is None:
                claimed = await run_in_threadpool(
                    store.claim_user_id,
                    transaction_id=req.transaction_id,
                    user_id=current_user_id,
                )
                logger.info(
                    "entitlement.redeem.claimed %s claimed=%s", log_ctx, claimed)
            # 已激活 → 幂等返回(不重复调 Apple)
            logger.info(
                "entitlement.redeem.idempotent_hit %s "
                "purchased_at=%s", log_ctx, existing["purchased_at"])
            return EntitlementRedeemResponse(
                entitled=True,
                transaction_id=existing["transaction_id"],
                purchased_at=datetime.fromisoformat(existing["purchased_at"]),
                original_purchase_date=datetime.fromisoformat(
                    existing["original_purchase_date"]),
            )
        else:
            # 已 inactive(退款/撤销)→ 不能重新激活
            logger.warning(
                "entitlement.redeem.inactive_reject %s "
                "refunded_at=%s revoked_at=%s",
                log_ctx, existing.get("refunded_at"), existing.get("revoked_at"))
            raise EntitlementError(
                f"交易 {req.transaction_id} 已退款/撤销,无法重新激活",
                request_id=request_id, content_hash=req.content_hash,
            )

    # 2. Apple 验证(同步 SDK → run_in_threadpool)
    try:
        apple_info = await run_in_threadpool(
            apple.verify_transaction, req.transaction_id)
    except (AppleVerificationError, EntitlementError):
        raise
    except Exception as e:
        # apple_client 抛 AppleVerificationError,Mock 也抛;但兜底防未知异常
        logger.exception(
            "entitlement.redeem.apple_unexpected_error %s error=%r",
            log_ctx, e)
        raise AppleVerificationError(
            f"Apple 验证未预期失败({type(e).__name__}): {e}",
        ) from e

    # 3. 校验 product_id 匹配
    if apple_info.product_id != req.product_id:
        logger.warning(
            "entitlement.redeem.product_mismatch %s apple_product_id=%s",
            log_ctx, apple_info.product_id)
        raise AppleVerificationError(
            f"product_id 不匹配:请求 {req.product_id} / Apple {apple_info.product_id}",
        )

    # 3b. 校验 module 与 product_id 的固定对应(2026-09-28 恢复购买跨 SKU 修复)。
    #     module 不信任客户端声明,按 Apple 返回的 product_id 反查 PRODUCT_MODULE_MAP;
    #     不一致 → 403(客户端 restore 流程对该码走"跳过不 finish",交易保留给
    #     对应模块的付费墙恢复)。Apple 返回未知 product_id 同样拒绝,不放行。
    expected_module = PRODUCT_MODULE_MAP.get(apple_info.product_id)
    if expected_module is None:
        logger.warning(
            "entitlement.redeem.unknown_product_module %s apple_product_id=%s",
            log_ctx, apple_info.product_id)
        raise AppleVerificationError(
            f"Apple 返回未知 product_id: {apple_info.product_id}",
        )
    if expected_module != req.module:
        logger.warning(
            "entitlement.redeem.module_mismatch %s expected_module=%s",
            log_ctx, expected_module)
        raise EntitlementError(
            f"product {apple_info.product_id} 对应 module {expected_module},"
            f"与请求 module {req.module} 不符,拒绝",
            request_id=request_id, content_hash=req.content_hash,
        )

    # 4. 校验未退款
    if apple_info.is_refunded:
        logger.warning(
            "entitlement.redeem.apple_says_refunded %s", log_ctx)
        raise EntitlementError(
            f"Apple 返回交易 {req.transaction_id} 已退款/撤销",
            request_id=request_id, content_hash=req.content_hash,
        )

    # 5. 写表(INSERT OR IGNORE 幂等)
    now_utc = datetime.now(timezone.utc)
    purchased_at_iso = now_utc.replace(microsecond=0).isoformat()
    original_purchase_date_iso = apple_info.original_purchase_date.replace(
        microsecond=0).isoformat()

    try:
        inserted = await run_in_threadpool(
            store.insert,
            transaction_id=req.transaction_id,
            product_id=apple_info.product_id,
            content_hash=req.content_hash,
            module=req.module,
            user_local_id=req.user_local_id,
            user_id=current_user_id,  # JWT 在场=绑账号;匿名 redeem 为 None(表列可空)
            purchased_at=purchased_at_iso,
            original_purchase_date=original_purchase_date_iso,
            environment=apple_info.environment,  # TASK-02:对账排除沙盒记录
        )
    except Exception as e:
        logger.exception(
            "entitlement.redeem.insert_failed %s error=%r", log_ctx, e)
        raise InterpretationCacheError(
            f"entitlement 写入失败({type(e).__name__}): {e}",
            request_id=request_id, content_hash=req.content_hash,
        ) from e

    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "entitlement.redeem.ok elapsed_ms=%.1f %s inserted=%s",
        elapsed_ms, log_ctx, inserted)

    return EntitlementRedeemResponse(
        entitled=True,
        transaction_id=req.transaction_id,
        purchased_at=now_utc,
        original_purchase_date=apple_info.original_purchase_date,
    )


def _rebind_targets(items: list[RebindItem]) -> list[dict[str, str]]:
    """按每项的新出生信息重算目标盘 hash(同步 CPU;调用方放线程池,一次算完所有项)。

    目标盘 hash 只认服务端算出来的:hash 即绑定,客户端给的值不作数。
    深度解析 = 新盘的 content_hash;合盘 = 按新 A / B 盘和语境算出的
    compatibility_hash。排盘 / 时区解析的异常原样上抛(不转成「不可转」)。
    """
    targets: list[dict[str, str]] = []
    for item in items:
        hash_a = compute_chart(item.birth)["content_hash"]
        if item.module == "bazi_deep":
            target_hash = hash_a
        elif item.birth_b is not None and item.compat_context is not None:
            hash_b = compute_chart(item.birth_b)["content_hash"]
            target_hash = compute_compatibility_hash(
                hash_a, hash_b, item.compat_context)
        else:
            # schema 的 model_validator 已按 module 校验字段形状,正常到不了这里。
            # 不用 assert(python -O 下被剥掉):显式报错,不静默算出错的 hash
            raise EntitlementError(
                f"改绑项 {item.transaction_id} 的 module={item.module} 与出生信息"
                f"字段不符(合盘需 birth_b 与 compat_context;深度解析不得带)")
        targets.append({
            "transaction_id": item.transaction_id,
            "module": item.module,
            "target_hash": target_hash,
        })
    return targets


async def _rebind_rate_limit(
    request: Request,
    req: EntitlementRebindRequest,
    current_user_id: str | None = Depends(get_current_user_id),
) -> None:
    """改绑的限流依赖(TASK-32.6):按项数扣令牌。

    一项要排 1–2 次盘(合盘排 A、B 两张),单请求最多 10 项 ≈ 20 次排盘;按 1 个令牌
    计会让一次改绑顶得上几十次普通请求。请求体在这里和端点各解析一次(校验很便宜),
    与端点共用同一个 get_current_user_id 结果(每请求只验一次 JWT)。
    """
    await require_rate_limit(request, cost=len(req.items), current_user_id=current_user_id)


@router.post("/api/entitlement/rebind", response_model=EntitlementRebindResponse,
             dependencies=[Depends(_rebind_rate_limit)])  # TASK-32.6 限流
async def rebind(
    req: EntitlementRebindRequest, request: Request,
    current_user_id: str | None = Depends(get_current_user_id),
) -> EntitlementRebindResponse:
    """付费后修改出生信息:把购买改绑到新盘(D1 补充,TASK-32.4)。

    鉴权与 redeem 同款(可选 JWT):登录用户按账号核对本人,匿名按 user_local_id。
    每笔购买只能改绑一次;转错了可改回最初那张盘一次,改回后整笔冻结。

    流程:
    1. 按每项的新出生信息重算目标盘 hash(服务端算,不信任客户端)
    2. 事务内(BEGIN IMMEDIATE)重新判定每一项;dry_run 只返回状态
    3. dry_run=false 且全部可提交 → 写库,每项返回 rebound;
       有一项不可转 → 整批不写,409 REBIND_CONFLICT(含 not_available:不比 dry_run
       多暴露「交易存不存在」,也避免 iOS 当成兑换失败的 403)
    """
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    start = time.perf_counter()

    store: EntitlementStore = request.app.state.entitlement_store
    owner = RebindOwner(user_id=current_user_id, user_local_id=req.user_local_id)
    # user_local_id 脱敏只留前 8 位(同 redeem:全文进日志 = 泄露即可冒用购买记录)
    log_ctx = {
        "request_id": request_id,
        "dry_run": req.dry_run,
        "user_local_id": req.user_local_id[:8],
        "items": len(req.items),
    }
    logger.info("entitlement.rebind.start %s", log_ctx)

    # 1. 目标盘 hash(排盘是同步 CPU,放线程池)
    try:
        targets = await run_in_threadpool(_rebind_targets, req.items)
    except BaziError:
        raise  # 排盘 / 时区解析的业务错误(422 / 500)按本来语义上抛
    except Exception as e:
        logger.exception("entitlement.rebind.chart_failed %s error=%r", log_ctx, e)
        raise InterpretationCacheError(
            f"目标盘排盘失败({type(e).__name__}): {e}", request_id=request_id,
        ) from e

    # 2. 事务内判定(+ 写)
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    try:
        results = await run_in_threadpool(
            store.rebind, targets,
            dry_run=req.dry_run, owner=owner, now_iso=now_iso)
    except RebindConflictError as e:
        # 判定后状态又变(并发改绑 / 退款):store 已整批回滚。钱的归属被并发顶掉
        # 是要能追查的事件——留一条 warning(只记脱敏上下文 log_ctx)
        logger.warning("entitlement.rebind.stale_conflict %s reason=%s", log_ctx, e)
        raise
    except Exception as e:
        logger.exception("entitlement.rebind.store_failed %s error=%r", log_ctx, e)
        raise InterpretationCacheError(
            f"entitlement 改绑失败({type(e).__name__}): {e}",
            request_id=request_id,
        ) from e

    items = [RebindItemResult(**r) for r in results]
    for r in results:
        # hash 只记前 12 位(可穷举还原出生信息)
        logger.info(
            "entitlement.rebind.item transaction_id=%s module=%s status=%s "
            "from=%s to=%s",
            r["transaction_id"], r["module"], r["status"],
            (r["current_hash"] or "")[:12], r["to_hash"][:12])

    blocked = [i for i in items if i.status not in COMMITTABLE]
    if blocked and not req.dry_run:
        logger.warning(
            "entitlement.rebind.conflict %s blocked=%s",
            log_ctx, [(i.transaction_id, i.status) for i in blocked])
        raise RebindConflictError(
            "部分购买无法转移到新盘,整批未写入;请重新预检后确认",
            request_id=request_id,
        )

    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "entitlement.rebind.ok elapsed_ms=%.1f %s committed=%s",
        elapsed_ms, log_ctx, not req.dry_run)
    return EntitlementRebindResponse(dry_run=req.dry_run, items=items)


@router.get("/api/entitlement/list", response_model=EntitlementListResponse)
async def list_entitlements(
    request: Request,
    current_user_id: str = Depends(require_authenticated_user),
) -> EntitlementListResponse:
    """拉取当前登录用户的全部 entitlement(跨设备 / 重装 / 退登回登同步用)。

    流程:
    1. JWT 验签(require_authenticated_user)→ current_user_id = qicompass_user.id
    2. store.list_by_user_id(user_id) → list[dict](按 purchased_at DESC)
    3. 包装成 EntitlementListResponse 返回

    iOS 客户端在 onSignedIn 回调里调用此接口,把远端 entitlement 批量写入
    本地 SwiftData。包含 inactive 记录(客户端自行筛选,用于正确同步退款状态)。

    **未带 JWT / 验签失败** → require_authenticated_user 抛 401(对齐强制登录决策)。
    """
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    start = time.perf_counter()

    store: EntitlementStore = request.app.state.entitlement_store

    log_ctx = {"request_id": request_id, "user_id": current_user_id}
    logger.info("entitlement.list.start %s", log_ctx)

    try:
        rows = await run_in_threadpool(store.list_by_user_id, current_user_id)
    except Exception as e:
        logger.exception(
            "entitlement.list.lookup_failed %s error=%r", log_ctx, e)
        raise InterpretationCacheError(
            f"entitlement 列表查询失败({type(e).__name__}): {e}",
            request_id=request_id,
        ) from e

    entitlements: list[EntitlementListItem] = []
    for row in rows:
        # is_active 在 DB 里是 INTEGER(0/1),转 bool 给 Pydantic schema
        row["is_active"] = bool(row["is_active"])
        # datetime 字段从 ISO 字符串解析回去(对齐 EntitlementRedeemResponse 的 datetime 类型)
        row["purchased_at"] = datetime.fromisoformat(row["purchased_at"])
        row["original_purchase_date"] = datetime.fromisoformat(
            row["original_purchase_date"])
        if row.get("refunded_at"):
            row["refunded_at"] = datetime.fromisoformat(row["refunded_at"])
        if row.get("revoked_at"):
            row["revoked_at"] = datetime.fromisoformat(row["revoked_at"])
        entitlements.append(EntitlementListItem(**row))

    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "entitlement.list.ok elapsed_ms=%.1f %s count=%d is_active_count=%d",
        elapsed_ms, log_ctx, len(entitlements),
        sum(1 for e in entitlements if e.is_active),
    )

    return EntitlementListResponse(entitlements=entitlements)
