"""内容寻址 hash(hash v3,TASK-40.1,2026-12-17;v2 见下方历史说明)。

定义:对下面这个 payload 做 `sha256(canonical JSON)`,**一个 hash 只对应一张盘**。

时辰已知:
    {
        "birth_wall_minute": "1990-03-15T13:05",   # 出生地墙钟时间,精确到分钟
        "timezone": "Asia/Shanghai",               # 出生地 IANA 时区名(TASK-40.1 起)
        "utcoffset_seconds": 28800,                # 出生时刻的 UTC 偏移(秒)
        "gender": "male",
        "longitude": 116.4,                        # 固定 6 位小数,避免浮点抖动
        "zi_hour_rule": "zi_next_day",
    }
时辰未知(2026-08-31 起;时辰部分无意义,钟面时间只取日期):
    {
        "hour_known": False, "birth_date": "1995-05-20", "late_night": ...,
        "pillar_ambiguity": {...}, "timezone": ..., "utcoffset_seconds": ...,
        "gender": ..., ...
    }

- **为什么时区名进 hash(v3)**:墙钟 + 偏移已能定位绝对时刻,本命四柱相同;但
  「当前时柱」按出生地时区换算「现在」(引擎第 5 步,birth_timezone),同墙钟同偏移、
  时区名不同(如 +8 的 Asia/Shanghai 与 Asia/Taipei)会排出不同的当前时柱——
  v2 下它们共享一个 hash,一个 hash 仍对应两张盘。v3 起时区名原样入 payload,
  只改时区名也算新盘(2026-12-17 用户拍板)。**不做别名归一**:iOS 存档原样回传
  同一个字符串,已排的盘不受影响;归一要维护别名表,tzdata 改名时反而会动到
  已有用户的 hash(`Asia/Calcutta` 与 `Asia/Kolkata` 算两张盘,接受)。
- **为什么精确到分钟**:命盘按精确到分钟的真太阳时排。v1 的 hash 按「墙钟 2 小时时辰桶」
  算,而真太阳时与钟表时间差几十分钟是常态,几乎每个桶都跨两个时辰——同一个 hash 会
  对应时柱不同的两张盘(TASK-32 附录 A:北京 1990-03-15 全天 288 个样本只有 13 个
  hash,其中 12 个各覆盖两种四柱)。D4 B1 起 hash 是权益和缓存的绑定,同 hash 不同盘
  就是串盘。v2 起墙钟精确到分钟,并要求出生时间的秒为 0(否则同一个 hash 又会对应
  不同的盘,请求校验 422)。
- **偏移的来源**(D2,TASK-32.2):首次排盘时来自服务端 tzdata,之后由客户端把排盘响应
  里的值原样回传——已有用户的 hash 不再随服务端 tzdata 修订而变。偏移参与 hash 是为了
  区分「同一墙钟、不同时区解释」(同一钟面在 +9 夏令时与固定 +8 下是不同的绝对时刻)。
- 偏移按秒记(战时 / 历史地方平时偏移不是整分钟):v1 记的是取整到分钟的
  `utcoffset_minutes`,时辰已知 / 未知两条分支本次一并改为 `utcoffset_seconds`。
- 不含 schema_version(ChartSnapshot D1:跨用户共享缓存命中率最大)。
- hour_known=False 时歧义标记参与(S02/D10):节气边界 / 西偏换日命中 → 同出生信息不同
  降级输出,不带标记会同 hash 不同输出。
- 晚子时(23:00–23:59)不再像 v1 那样把桶日期归到次日:墙钟分钟本身就能区分
  「当日 23:30」与「次日 00:30」,换日由引擎按 zi_hour_rule 处理。

同一输入永远同一输出 —— 满足 CLAUDE.md 确定性约束。
v1(2 小时时辰桶)、v2(不含时区名)的 hash 值与 v3 完全不同;2026-12-17 之前排的盘
全部需要重新排盘(上线前没有存量用户,不做兼容)。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime


def _wall_minute(birth: datetime) -> str:
    """带时区的出生时刻 → 出生地墙钟时间,精确到分钟(YYYY-MM-DDTHH:MM)。

    取的是 birth 自身的年月日时分——解析入口 resolve_birth_instant 产出的 aware 时刻,
    无论挂的是 IANA 时区还是请求回传的固定偏移,钟面分量都是出生地墙钟时间。
    """
    return (f"{birth.year:04d}-{birth.month:02d}-{birth.day:02d}"
            f"T{birth.hour:02d}:{birth.minute:02d}")


def _utcoffset_seconds(birth: datetime) -> int:
    offset = birth.utcoffset()
    if offset is None:
        raise ValueError(
            f"compute_content_hash 要求 offset-aware birth(收到 naive {birth});"
            "钟面→绝对时刻的解释在 API 层完成(S02 契约)")
    return int(offset.total_seconds())


def require_whole_minute(wall: datetime, *, label: str = "birth_datetime") -> None:
    """时辰已知时,出生钟面时间的秒和微秒必须为 0(BaziCalculateRequest 与 PersonBInput
    两个请求模型共用这一条规则;时辰未知的请求不调用)。

    hash 按墙钟分钟算;允许秒的话,同一分钟内两个不同的出生时间会同 hash,而命盘按
    精确到分钟的真太阳时排——又回到「一个 hash 对应两张盘」。时辰未知的请求不走这里
    (钟面时间只取日期,秒无所谓)。pydantic 模型把 microsecond 截到 6 位,精确到微秒比较。
    """
    if wall.second or wall.microsecond:
        raise ValueError(
            f"时辰已知时 {label} 的秒和微秒必须为 0(出生时间精确到分钟;"
            f"收到 {wall.second} 秒 {wall.microsecond} 微秒)")


def compute_content_hash(birth: datetime, gender: str, longitude: float,
                          zi_hour_rule: str,
                          *,
                          timezone_name: str,
                          hour_known: bool = True,
                          late_night: bool | None = None,
                          pillar_ambiguity: dict[str, bool] | None = None,
                          ) -> str:
    """计算 contentHash(hash v3)。

    Args:
        birth: 出生时刻(timezone-aware;钟面分量即出生地墙钟时间)。hour_known=False
               时调用方应传候选区间中点占位归一后的值(见 bazi_engine),只有日期入 hash
        gender: "male" | "female"
        longitude: 经度(东正西负)
        zi_hour_rule: 子时规则
        timezone_name: 出生地 IANA 时区名(v3,TASK-40.1)。必填、原样入 payload,
                    不做别名归一(见模块 docstring)。当前时柱按它换算,时区名不同
                    即不同的盘
        hour_known: 是否知道出生时刻(docs/时辰未知设计决策.md)。True 时墙钟精确到
                    分钟参与(调用方须保证秒与微秒为 0);False 时钟面时间只取日期,
                    late_night 与歧义标记参与
        late_night: 「半夜出生」三态(True/False/None),仅 hour_known=False 时入 payload
        pillar_ambiguity: 柱歧义标记(S02/D10,形如
            {"year": bool, "month": bool, "day": bool})。hour_known=False 时**必传**
            (缺省视为无歧义会掩盖漏检,显式抛错);hour_known=True 时必须为 None

    Returns:
        64 字符 hex sha256

    Raises:
        ValueError: birth 非 offset-aware / timezone_name 为空 / hour_known 与
                    pillar_ambiguity 组合违反契约(显式报错不静默)
    """
    if not timezone_name:
        raise ValueError(
            "compute_content_hash 要求非空的 timezone_name(时区名参与 hash;"
            "当前时柱按出生地时区换算,缺了就不是「一个 hash 一张盘」)")
    offset_seconds = _utcoffset_seconds(birth)
    if hour_known and pillar_ambiguity is not None:
        raise ValueError(
            "hour_known=true 不接受 pillar_ambiguity(已知时辰永不触发歧义检测)")
    if not hour_known and pillar_ambiguity is None:
        raise ValueError(
            "hour_known=false 必须传 pillar_ambiguity(S02 红线:歧义标记参与 "
            "hash;缺省静默按无歧义处理会掩盖漏检)")
    if hour_known:
        payload = {
            "birth_wall_minute": _wall_minute(birth),
            "timezone": timezone_name,
            "utcoffset_seconds": offset_seconds,
            "gender": gender,
            # 经度固定 6 位小数,避免浮点抖动影响 hash 稳定性
            "longitude": round(longitude, 6),
            "zi_hour_rule": zi_hour_rule,
        }
    else:
        # 时辰未知:钟面时间只取日期,late_night + 歧义标记参与。
        # 偏移 / 经度 / 时区名仍参与:占位时刻的真太阳时解释随偏移 / 时区变化,
        # 可能落在不同日 / 节气;当前时柱按时区名换算;
        # 歧义标记使「同日有 / 无歧义」不同 hash(降级输出不同,防缓存碰撞)
        payload = {
            "hour_known": False,
            "birth_date": (
                f"{birth.year:04d}-{birth.month:02d}-{birth.day:02d}"
            ),
            "late_night": late_night,
            "pillar_ambiguity": dict(pillar_ambiguity),
            "timezone": timezone_name,
            "utcoffset_seconds": offset_seconds,
            "gender": gender,
            "longitude": round(longitude, 6),
            "zi_hour_rule": zi_hour_rule,
        }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
