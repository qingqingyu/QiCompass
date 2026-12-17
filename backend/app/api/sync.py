"""PR3.1 /api/sync/pull + /api/sync/push 路由,以及 /api/sync/replace(TASK-32.5)。

跨设备命盘同步接口(必须登录)。

- pull:用户拉所有云端命盘(全量,iOS 登录后/启动时调);响应带替换记录
- push:用户上传本地命盘列表(全量,iOS 创建/修改命盘后调),后端 UPSERT;
  该用户已被替换的盘不写入(列在 skipped_replaced 里)
- replace:记录「旧盘被新盘替换」——旧盘下云,之后别的设备既拉不到它、也不会把它推回来
"""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from ..auth.dependencies import require_authenticated_user
from ..errors import InterpretationCacheError
from ..models.sync import (
    ChartReplacementData,
    ChartSyncData,
    SyncPullResponse,
    SyncPushRequest,
    SyncPushResponse,
    SyncReplaceRequest,
    SyncReplaceResponse,
)
from ..sync.store import UserChartSyncStore

router = APIRouter(tags=["sync"])
logger = logging.getLogger(__name__)


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or str(uuid.uuid4())


@router.post("/api/sync/pull", response_model=SyncPullResponse)
async def sync_pull(
    request: Request,
    user_id: str = Depends(require_authenticated_user),
) -> SyncPullResponse:
    """登录用户拉所有云端命盘(全量)。

    用例:iOS 登录后 / App 启动时,拉云端所有命盘到本地 SwiftData。
    后端按 user_id 查 user_chart_sync 表。
    """
    request_id = _request_id(request)
    start = time.perf_counter()

    store: UserChartSyncStore = request.app.state.user_chart_sync_store

    logger.info("sync.pull.start request_id=%s user_id=%s", request_id, user_id[:8])

    # 盘与替换记录取同一个读事务的快照(store.pull_snapshot)
    rows, replacements = await run_in_threadpool(store.pull_snapshot, user_id)
    charts = [
        ChartSyncData(
            content_hash=r.content_hash,
            alias=r.alias,
            schema_version=r.schema_version,
            birth_solar_time=r.birth_solar_time,
            gender=r.gender,
            city_longitude=r.city_longitude,
            city_timezone=r.city_timezone,
            zi_hour_rule=r.zi_hour_rule,
            calc_rule_snapshot_base64=r.calc_rule_snapshot,
            payload_json=r.payload,
            created_at=r.created_at,
        )
        for r in rows
    ]
    # TASK-32.5:替换记录随 pull 下发(旧盘已不在 charts 里——replace 时已下云)
    replacement_items = [
        ChartReplacementData(old_hash=r.old_hash, new_hash=r.new_hash,
                             replaced_at=r.replaced_at)
        for r in replacements
    ]

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "sync.pull.ok request_id=%s user_id=%s count=%d replacements=%d elapsed_ms=%d",
        request_id, user_id[:8], len(charts), len(replacement_items), elapsed_ms,
    )

    return SyncPullResponse(user_id=user_id, charts=charts,
                            replacements=replacement_items)


@router.post("/api/sync/push", response_model=SyncPushResponse)
async def sync_push(
    req: SyncPushRequest,
    request: Request,
    user_id: str = Depends(require_authenticated_user),
) -> SyncPushResponse:
    """登录用户上传本地命盘列表(全量,后端 UPSERT)。

    用例:iOS 创建/修改命盘后,上传本地所有命盘到云端。
    后端按 (user_id, content_hash) UPSERT,保留 created_at,更新其他字段 + updated_at。

    返回 upserted_count(实际操作行数,可能 < len(charts) 如果都是 no-op)
    + total_count(云端总行数,含本次未传的)+ skipped_replaced(该用户已被新盘替换、
    本次没有写入的 content_hash)。
    """
    request_id = _request_id(request)
    start = time.perf_counter()

    store: UserChartSyncStore = request.app.state.user_chart_sync_store

    logger.info(
        "sync.push.start request_id=%s user_id=%s incoming_count=%d",
        request_id, user_id[:8], len(req.charts),
    )

    upserted = 0
    # TASK-32.5:该用户已被替换的盘不写入——否则老设备下次 push 会把旧盘写回云端。
    # 检查与写入在 store 的同一个写事务里(upsert_unless_replaced):先查墓碑再逐条写
    # 的话,push 进行中有别的设备调了 replace,刚下云的旧盘又会被写回去,而 push 只
    # 不写、不删云端的行,它就会一直留在云端
    skipped_replaced: list[str] = []
    for chart in req.charts:
        # run_in_threadpool 每条单独包(批量 INSERT 在 SQLite WAL 下并发安全,但单线程简单)
        written = await run_in_threadpool(
            store.upsert_unless_replaced,
            user_id=user_id,
            content_hash=chart.content_hash,
            alias=chart.alias,
            schema_version=chart.schema_version,
            birth_solar_time=chart.birth_solar_time,
            gender=chart.gender,
            city_longitude=chart.city_longitude,
            city_timezone=chart.city_timezone,
            zi_hour_rule=chart.zi_hour_rule,
            calc_rule_snapshot=chart.calc_rule_snapshot_base64,
            payload=chart.payload_json,
            created_at=chart.created_at,
        )
        if written is None:
            skipped_replaced.append(chart.content_hash)
        else:
            upserted += 1

    total = await run_in_threadpool(store.count_by_user, user_id)

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "sync.push.ok request_id=%s user_id=%s upserted=%d total=%d "
        "skipped_replaced=%d elapsed_ms=%d",
        request_id, user_id[:8], upserted, total, len(skipped_replaced), elapsed_ms,
    )

    return SyncPushResponse(
        user_id=user_id, upserted_count=upserted, total_count=total,
        skipped_replaced=skipped_replaced,
    )


@router.post("/api/sync/replace", response_model=SyncReplaceResponse)
async def sync_replace(
    req: SyncReplaceRequest,
    request: Request,
    user_id: str = Depends(require_authenticated_user),
) -> SyncReplaceResponse:
    """记录「旧盘被新盘替换」(TASK-32.5;鉴权与 push 相同,必须登录)。

    调用时机:用户在设备上改出生信息 / 补时辰,新盘已 push 上云之后。五步在一个事务里
    完成(见 UserChartSyncStore.replace):旧盘下云 → 清掉「新盘原先当墓碑」的记录 →
    折叠链条 → 写入替换记录 → 校验不变量。同一请求重放,结果不变。

    旧盘与谁都不绑(user_id 维度隔离):只动当前用户自己的行。
    """
    request_id = _request_id(request)
    start = time.perf_counter()

    store: UserChartSyncStore = request.app.state.user_chart_sync_store
    # hash 可穷举还原出生信息,日志只记前 12 位
    logger.info(
        "sync.replace.start request_id=%s user_id=%s old=%s new=%s",
        request_id, user_id[:8], req.old_hash[:12], req.new_hash[:12],
    )

    try:
        record = await run_in_threadpool(
            store.replace, user_id=user_id, old_hash=req.old_hash,
            new_hash=req.new_hash)
    except InterpretationCacheError:
        raise  # 不变量不成立:store 已回滚
    except Exception as e:
        logger.exception("sync.replace.store_failed request_id=%s error=%r",
                         request_id, e)
        raise InterpretationCacheError(
            f"同步替换失败({type(e).__name__}): {e}", request_id=request_id,
        ) from e

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "sync.replace.ok request_id=%s user_id=%s old=%s new=%s elapsed_ms=%d",
        request_id, user_id[:8], req.old_hash[:12], req.new_hash[:12], elapsed_ms,
    )
    return SyncReplaceResponse(
        user_id=user_id, old_hash=record.old_hash, new_hash=record.new_hash,
        replaced_at=record.replaced_at,
    )
