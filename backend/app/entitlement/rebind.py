"""权益改绑(D1 补充,TASK-32.4,2026-12-13):付费后修改出生信息,把一笔购买改绑到新盘。

规则(用户拍板):
- 每笔购买只能改绑一次;转错了可以改回这笔购买**最初绑定**的盘,限一次;改回后整笔冻结,
  不能再转到任何盘(包括刚才那张)。一笔购买最多看过两张盘
- 身份核对与兑换接口同口径:登录用户按账号(user_id),匿名用户按本机安装 ID(user_local_id)
- 批量、全有或全无:只要有一项不可转,整批不写
- 已退款 / 吊销的购买不能转

本模块只有纯逻辑(状态判定),不碰数据库;SQL 与事务在 `store.EntitlementStore.rebind`。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

# 每项的状态(响应里的 status 取值)
NOT_AVAILABLE = "not_available"      # 交易不存在 / 不属于请求方 / 已退款或吊销 / module 不符
REBOUND = "rebound"                  # 已改绑,且权益行当前就绑在本次目标上(重试,幂等成功)
REVERTIBLE = "revertible"            # 已改绑、尚未改回,目标 = 最初绑定的盘
ALREADY_REBOUNDED = "already_rebound"  # 已改绑,目标不是上面两种:不能再转
SAME_CHART = "same_chart"            # 没有改绑记录,目标等于当前绑定
TARGET_ENTITLED = "target_entitled"  # 请求方在目标盘、同一 module 上已有别的有效权益
MOVABLE = "movable"                  # 首次转移,可以转

ALL_STATUSES = (
    NOT_AVAILABLE, REBOUND, REVERTIBLE, ALREADY_REBOUNDED,
    SAME_CHART, TARGET_ENTITLED, MOVABLE,
)
# dry_run=false 时允许提交的状态:其余任何一项出现,整批不写、返回 409
COMMITTABLE = frozenset({MOVABLE, REVERTIBLE, REBOUND})


@dataclass(frozen=True)
class RebindOwner:
    """请求方身份。user_id 为 None = 匿名请求,只按 user_local_id 核对。"""
    user_id: str | None
    user_local_id: str


def owns(row: dict[str, Any], owner: RebindOwner) -> bool:
    """这笔交易是否属于请求方——与 redeem 的本人核对同口径。

    匿名请求(current_user_id 为 None)不走 user_id 维度:否则匿名行(user_id 为 NULL)
    会出现 None == None 恒真,任何匿名调用方都能改绑他人的交易。
    """
    return (
        (owner.user_id is not None and row.get("user_id") == owner.user_id)
        or row.get("user_local_id") == owner.user_local_id
    )


def evaluate_status(
    *, row: dict[str, Any] | None, rebind_row: dict[str, Any] | None,
    module: str, target_hash: str, owner: RebindOwner,
    target_has_other_entitlement: Callable[[], bool],
) -> str:
    """判定一项的状态。判定顺序即任务书定的顺序:

    not_available → rebound → same_chart → target_entitled → revertible / already_rebound → movable

    Args:
        row: 该交易的权益行(整行 dict),不存在传 None
        rebind_row: 该交易的改绑记录(整行 dict),没有传 None
        module: 请求里的 module
        target_hash: 本次目标盘的 hash(服务端按新出生信息算出)
        owner: 请求方身份
        target_has_other_entitlement: 惰性求值——请求方在 (target_hash, module) 上
            是否有**本交易以外**的有效权益(只有判定走到需要它时才调用)
    """
    if row is None:
        return NOT_AVAILABLE
    if not owns(row, owner):
        return NOT_AVAILABLE
    if row["is_active"] != 1:
        return NOT_AVAILABLE  # 已退款 / 吊销
    if row["module"] != module:
        return NOT_AVAILABLE
    current = row["content_hash"]

    if rebind_row is not None:
        if rebind_row["reverted_at"] is not None:
            # 已改回:整笔冻结。权益行当前绑在最初的盘上 → 对同一目标重试是幂等成功
            if target_hash == rebind_row["from_hash"]:
                return REBOUND
            return ALREADY_REBOUNDED
        if target_hash == rebind_row["to_hash"]:
            return REBOUND  # 首次转移的重试

    if rebind_row is None and target_hash == current:
        return SAME_CHART

    if target_has_other_entitlement():
        return TARGET_ENTITLED

    if rebind_row is not None:
        if target_hash == rebind_row["from_hash"]:
            return REVERTIBLE
        return ALREADY_REBOUNDED  # 未改回时想转到第三张盘
    return MOVABLE
