"""节气钟面:年柱 / 月柱的交节判定按「真太阳时放到北京标准钟面上」排(2026-12-29 拍板 B)。

节气是全球同一瞬间;lunar_python 的节气表用北京时间(固定 UTC+8,不含 1986–1991 的中国夏令时)
标注这个瞬间。此前引擎把出生地真太阳时(当地钟面组件)直接喂给 lunar_python,等于拿当地钟面当北京
时间比——东八区以外,交节日前后「时差那么宽」的窗口里年柱 / 月柱会算错(纽约 1995-02-04 10:00 →
甲戌 / 丁丑,实为乙亥 / 戊寅;纽约 1995-03-06 08:00 月柱戊寅,实为己卯)。

口径(B,「只修时差,中国不动」):
- 年柱 / 月柱 / 节气名(solar_term_boundary)/ 起运时长 → 用 `term_clock` 那份 EightChar:
  真太阳时(compute_true_solar_time 的钟面组件)放到**北京标准钟面**上。日柱 / 时柱 / 命宫的时支
  仍按当地真太阳时——日柱要当地日期、时柱要当地时辰,换到北京钟面就错了,所以 EightChar 排两份再拼
- 出生地标准偏移 = UTC+8(中国,含 1986–1991 夏令时期间)时,北京标准钟面就是真太阳时组件本身,
  两份钟面相同(调用方直接复用同一个 EightChar,与修前「真太阳时直接喂库」逐柱相同——这就是
  「中国不动」的全部含义;修前 DST 期间中国的四柱本来就是这么算的,真太阳时已把夏令时吸收进去,
  当时错的只有纯展示的「钟表时间对照柱」与按日判的节气名)
- 夏令时只扣一次(2026-12-29 review 修正):真太阳时伪时刻挂的 tzinfo 是出生地**实际**偏移(含
  夏令时),直接对它 astimezone(BEIJING) 会把夏令时那 1 小时再减一遍——交节后 1 小时内出生的人
  拿到交节前的年 / 月柱(北京 1988-07-07 07:20 夏令时出生,真太阳时 06:01 > 小暑 05:33,实为己未,
  减两次得 05:01 → 戊午)。所以标准偏移 = 实际偏移 − 夏令时偏移,夏令时偏移只看出生地 IANA 时区
- 时辰未知的歧义探针(pillar_ambiguity)同口径;「钟表时间对照柱」(_clock_time_pillars)与流年
  (current.py)不涉真太阳时,用 `beijing_clock` 直接换算真实时刻
- 已落库的存档不因此重算(先例:pillars.py 2026-12-21 修正「不涉及 calc_rule_snapshot」);
  受影响的只有海外交节窗口内出生的盘,App 尚未上线

纯函数、无外部依赖;不引入天文库(遵循「不擅自加依赖」)。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BEIJING = timezone(timedelta(hours=8), "北京(固定 UTC+8)")


def beijing_clock(moment_aware: datetime) -> datetime:
    """同一绝对时刻的北京钟面(naive,可直接喂 lunar_python)。

    只给**真实时刻**用(钟表时间对照柱、流年)。真太阳时伪时刻(compute_true_solar_time 的
    adjusted)请走 `term_clock`——它挂的 tzinfo 含夏令时,直接换算会把夏令时扣两次。

    Raises:
        ValueError: 入参不带时区(naive 钟面换算不了绝对时刻,不猜)
    """
    if moment_aware.tzinfo is None:
        raise ValueError(
            f"beijing_clock 需 offset-aware 时刻,收到 naive: {moment_aware!r}")
    return moment_aware.astimezone(BEIJING).replace(tzinfo=None)


def term_clock(adjusted_aware: datetime, birth_aware: datetime,
               birth_timezone: str) -> datetime:
    """年 / 月柱的节气钟面(naive,可直接喂 lunar_python):真太阳时放到北京标准钟面上。

    值 = 真太阳时组件 + (UTC+8 − 出生地标准偏移),标准偏移 = 实际偏移 − 夏令时偏移。
    出生地标准偏移为 UTC+8 时值就是真太阳时组件本身(调用方据此复用同一个 EightChar)。

    Args:
        adjusted_aware: compute_true_solar_time(...).adjusted——它的**钟面组件**就是出生地真太阳时
            (那边按时区实际偏移推中央经度,夏令时已吸收进去,组件本身与夏令时无关)。
        birth_aware: 同一出生时刻(offset-aware),只用来查出生地的夏令时偏移——按它的**墙钟组件**查
            (birth.replace(tzinfo=出生地时区).dst(),沿用 resolve_wall_time 的 fold 解释),不按
            astimezone 换算后的时刻查:春令时跳过段(不存在的钟面)astimezone 会把 02:30 解析成
            03:30 切换后,首次排盘(tzinfo 是 ZoneInfo)与回传固定偏移两路会差 1 小时。也不用
            adjusted:它是平移过的伪时刻,跨切换点时夏令时状态可能与出生时刻不同。
        birth_timezone: 出生地 IANA 时区名。夏令时偏移只有 tzdata 知道;首次排盘(tzinfo 是
            ZoneInfo)与回传 utc_offset_seconds(tzinfo 是固定偏移)两条路径都从它查,结果才一致
            (resolve_birth_instant 两条路径也都查 tzdata 求 dst_flags,同一先例)。

    Raises:
        ValueError: 任一入参 naive;时区在该时刻给不出夏令时偏移(ZoneInfo 不会,防御不静默)。
        ZoneInfoNotFoundError: 时区名非法(原样向上抛;API 层 pydantic 已校验过)。
    """
    if adjusted_aware.tzinfo is None or birth_aware.tzinfo is None:
        raise ValueError(
            "term_clock 需 offset-aware 时刻,收到 naive: "
            f"adjusted={adjusted_aware!r} birth={birth_aware!r}")
    actual_offset = birth_aware.utcoffset()
    if actual_offset is None:
        raise ValueError(f"出生时刻给不出 UTC 偏移: {birth_aware!r}")
    dst_shift = birth_aware.replace(tzinfo=ZoneInfo(birth_timezone)).dst()
    if dst_shift is None:
        raise ValueError(
            f"时区 {birth_timezone!r} 在 {birth_aware!r} 给不出夏令时偏移,无法定节气钟面")
    standard_offset = actual_offset - dst_shift
    return adjusted_aware.replace(tzinfo=None) + (
        BEIJING.utcoffset(None) - standard_offset)
