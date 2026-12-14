"""出生钟面时间 → 绝对时刻解析(stdlib zoneinfo,零新依赖)。

Parent 决策: docs/城市搜索设计决策.md Q5(docs/城市搜索-slices/S02)
- 客户端只发**裸钟面时间 + IANA 时区名**,解释责任在后端
  (「客户端不做历法计算」红线)
- 历史规则(1986-91 中国夏令时 / 伦敦 BDST / 美国 2007 前 DST)由 tzdb 自动套用,
  不需要也不应该问用户「你这是夏令时吗」——用户记忆的钟面 = tzdb 记录的实际墙钟

歧义策略(确定性,PEP 495 fold):
- 歧义小时(秋令时回拨重复段,utcoffset fold0 > fold1)→ fold=0 取较早的一次
- 不存在小时(春令时跳过段,fold0 < fold1)→ fold=0 按切换前偏移解释,
  实际绝对时刻落在跳变之后(等效向后平移)

错误显式传播:两类边角 + 切换点附近(±3h)→ dst_flags,由 API 层并入
boundary_warning 提示用户核对;不静默吞。

部署备忘:zoneinfo 是 Python 3.9+ stdlib,但依赖系统 tzdata —— macOS/Linux
开发环境自带零动作;若容器化用 Alpine 镜像,需 apk add tzdata(否则历史
夏令时规则缺失,1986-91 中国盘会算错)。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FLAG_AMBIGUOUS = "dst_ambiguous"
FLAG_NONEXISTENT = "dst_nonexistent"
FLAG_NEAR_TRANSITION = "dst_transition"

# 切换点附近的探测窗口(小时)。窗口内 offset 变化 → 提示核对
NEAR_TRANSITION_HOURS = 3

# 请求回传的 UTC 偏移上限(秒):±18 小时。tzdata 里 1900 年以后的真实偏移都在
# ±15 小时以内,这只是防呆,不是业务规则(TASK-32.2 / D2)
MAX_UTC_OFFSET_SECONDS = 18 * 3600

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResolvedBirth:
    """钟面时间解析结果。

    aware: 绝对时刻(offset-aware,挂出生地时区)
    dst_flags: 可能含 dst_ambiguous / dst_nonexistent / dst_transition
    utc_offset_seconds: aware 实际使用的 UTC 偏移(秒;回传给客户端存档,之后的请求
        带上它就不再依赖服务端 tzdata,TASK-32.2 / D2)
    """

    aware: datetime
    dst_flags: frozenset[str]
    utc_offset_seconds: int


def validate_timezone(name: str) -> ZoneInfo:
    """IANA 时区名校验(pydantic validator 调用,非法 → ValueError → 422)。"""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError) as e:
        raise ValueError(f"timezone 必须是合法 IANA 时区名,收到 {name!r}") from e


def resolve_wall_time(naive: datetime, tz_name: str) -> ResolvedBirth:
    """裸钟面 + IANA 时区名 → 绝对时刻。

    Args:
        naive: 出生钟面时间(必须 naive,带 offset 属于契约违反)
        tz_name: IANA 时区名(须已通过 validate_timezone;此处再验一次,
                 双保险不产生额外成本)

    Raises:
        ValueError: birth_datetime 带 offset / 时区名非法(调用方保证不触发,
                    触发即 500 暴露 bug,不静默)
    """
    if naive.tzinfo is not None and naive.utcoffset() is not None:
        raise ValueError(
            f"birth_datetime 必须是裸钟面时间(naive),收到 {naive.isoformat()};"
            "时区由 timezone 字段解释(S02 契约)"
        )
    zone = validate_timezone(tz_name)

    d0 = naive.replace(tzinfo=zone, fold=0)
    d1 = naive.replace(tzinfo=zone, fold=1)
    off0, off1 = d0.utcoffset(), d1.utcoffset()

    flags: set[str] = set()
    if off0 == off1:
        aware = d0
    elif off0 > off1:
        # 回拨重复段:同一钟面出现两次 → fold=0 较早的一次
        aware = d0
        flags.add(FLAG_AMBIGUOUS)
    else:
        # 跳过段:钟面从未存在 → fold=0 按切换前偏移,绝对时刻落在跳变后
        aware = d0
        flags.add(FLAG_NONEXISTENT)

    base_off = aware.utcoffset()
    for hours in (-NEAR_TRANSITION_HOURS, -2, -1, 1, 2, NEAR_TRANSITION_HOURS):
        probe = (naive + timedelta(hours=hours)).replace(tzinfo=zone)
        if probe.utcoffset() != base_off:
            flags.add(FLAG_NEAR_TRANSITION)
            break

    return ResolvedBirth(aware=aware, dst_flags=frozenset(flags),
                         utc_offset_seconds=_offset_seconds(aware))


def _offset_seconds(aware: datetime) -> int:
    offset = aware.utcoffset()
    if offset is None:  # resolve_wall_time 的产物恒 offset-aware;None 即代码 bug
        raise ValueError("出生时刻不带 UTC 偏移(内部错误:resolve_wall_time 的产物应恒 offset-aware)")
    return int(offset.total_seconds())


def validate_utc_offset_seconds(value: int) -> int:
    """请求字段 utc_offset_seconds 的校验(pydantic validator 与解析入口共用)。

    只做 ±18 小时的防呆;偏移本身永远来自服务端的排盘响应,不在这里做别的推断。
    """
    if not -MAX_UTC_OFFSET_SECONDS <= value <= MAX_UTC_OFFSET_SECONDS:
        raise ValueError(
            f"utc_offset_seconds 必须在 ±{MAX_UTC_OFFSET_SECONDS} 秒(±18 小时)以内,"
            f"收到 {value}")
    return value


def require_utc_offset(label: str, birth: Any) -> None:
    """「之后回传」的出生信息必须带 utc_offset_seconds(D2 / TASK-32.9);缺 → ValueError(422)。

    首次排盘(/api/bazi/calculate、合盘的 person_b)不带偏移,不走这里;解读 / 翻译 /
    问事 / 改绑的请求模型共用这一条规则——改口径只改这一处。
    """
    if birth.utc_offset_seconds is None:
        raise ValueError(f"{label} 必须带 utc_offset_seconds(取自排盘响应)")


def resolve_birth_instant(
    naive: datetime, tz_name: str, utc_offset_seconds: int | None = None,
) -> ResolvedBirth:
    """出生钟面 → 绝对时刻的**唯一入口**(排盘 / 解读 / 翻译 / 问事 / 合盘 B 盘都走这里)。

    - 没给偏移(首次排盘):与 `resolve_wall_time` 完全相同,PEP 495 fold=0 规则不变,
      偏移来自服务端 tzdata。
    - 给了偏移(之后的请求):出生时刻 = 钟面 + 固定偏移,**不用 tzdata 的结果**——同一张
      盘的 hash 与命盘不再随服务端 tzdata 修订而变(D2,TASK-32.2)。tzdata 现在给出的
      偏移与请求不同时只记 info 日志 `tz.offset_drift`(字段只含时区名、出生年份和两个
      偏移,不记完整出生时间),请求照常成功。
    - dst_flags 两种情况都由 `resolve_wall_time` 求,只用于提示文案,不进 hash、不进命盘。

    Raises:
        ValueError: 钟面带 offset / 时区名非法 / 偏移超出 ±18 小时
    """
    resolved = resolve_wall_time(naive, tz_name)
    if utc_offset_seconds is None:
        return resolved
    validate_utc_offset_seconds(utc_offset_seconds)
    if utc_offset_seconds != resolved.utc_offset_seconds:
        logger.info(
            "tz.offset_drift timezone=%s birth_year=%s tzdata_offset_seconds=%s "
            "request_offset_seconds=%s",
            tz_name, naive.year, resolved.utc_offset_seconds, utc_offset_seconds)
    return ResolvedBirth(
        aware=naive.replace(tzinfo=timezone(timedelta(seconds=utc_offset_seconds))),
        dst_flags=resolved.dst_flags,
        utc_offset_seconds=utc_offset_seconds,
    )
