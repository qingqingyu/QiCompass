"""流年/流日/流时 + 当前大运定位。

- current_year_pillar:EightChar.getYear()(立春换年,精确到交节时刻,按北京钟面判,
  见 core/term_clock.py)
- current_day/hour_pillar:用 Solar.fromDate(now) 现排(出生地钟面)
- current_luck_pillar:在 luck_pillars 里按 start_year <= now.year <= end_year 查
"""

from __future__ import annotations

from datetime import datetime

from lunar_python import Solar

from ..core.term_clock import beijing_clock
from ..models.bazi import CurrentPillar, LuckPillar


def build_current_year_pillar(now: datetime) -> str:
    """流年(按立春切换,非公历年)。

    立春是全球同一瞬间,lunar_python 的节气表是北京时间:`now` 须 offset-aware,按同一绝对时刻的
    北京钟面判年(2026-12-29 口径 B,core/term_clock.py);naive 入参无法换算绝对时刻,显式报错。
    取 EightChar.getYear() 而不是 Lunar.getYearInGanZhiByLiChun():后者按日粒度判(立春当天
    00:00 就换年,2026-12-29 实测 1995-02-04 14:00 即乙亥),前者精确到交节时刻,与年柱同一口径。
    """
    ec = Solar.fromDate(beijing_clock(now)).getLunar().getEightChar()
    ec.setSect(1)
    return ec.getYear()


def build_current_day_pillar(now: datetime) -> str:
    """流日:当日日柱。sect=1。"""
    ec = Solar.fromDate(now).getLunar().getEightChar()
    ec.setSect(1)
    return ec.getDay()


def build_current_hour_pillar(now: datetime) -> str:
    """流时:当时时柱。sect=1。"""
    ec = Solar.fromDate(now).getLunar().getEightChar()
    ec.setSect(1)
    return ec.getTime()


def locate_current_luck_pillar(luck_pillars: list[LuckPillar],
                                now: datetime) -> CurrentPillar | None:
    """在 luck_pillars 里定位当前大运。

    匹配条件:start_year <= now.year <= end_year。
    找不到 → None(不静默用默认值,前端展示「未入运」或「已出运」)。
    """
    year = now.year
    for lp in luck_pillars:
        if lp.start_year <= year <= lp.end_year:
            return CurrentPillar(gan_zhi=lp.gan_zhi,
                                  start_year=lp.start_year,
                                  end_year=lp.end_year)
    return None
