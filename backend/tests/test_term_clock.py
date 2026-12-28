"""节气钟面口径(2026-12-29 拍板 B):年柱 / 月柱按「真太阳时放到北京标准钟面上」排,日柱 / 时柱仍按当地真太阳时。

对盘事实(lunar_python 1.4.8 实证,北京时间节气表):
- 纽约 1995-02-04 10:00(= 北京 23:00,立春 15:12 已过):年柱 乙亥 / 月柱 戊寅(修前 甲戌 / 丁丑),
  日柱 丙寅 / 时柱 癸巳 不变(当地真太阳时 09:49)
- 纽约 1995-03-06 08:00(= 北京 21:00,惊蛰 09:16 已过):月柱 己卯(修前 戊寅)
- 纽约 1995-08-07 20:20 夏令时(= 北京 08-08 08:20,立秋 07:51 已过):月柱 甲申(修前 癸未;
  夏令时若扣两次也会错成 癸未——真太阳时组件本就与夏令时无关,见 core/term_clock.py)
- 中国(含 1986–1991 夏令时期间)标准偏移 UTC+8,两份钟面相同 → 结果与「单一钟面」参考逐柱相等
  (含命宫 / 身宫 / 胎元 / 大运)。北京 1988-07-07 07:20 夏令时出生:真太阳时 06:01 > 小暑 05:33 → 己未,
  与修前相同(修前 DST 期间四柱本来就对,真太阳时已把夏令时吸收;当时错的只有纯展示的钟表时间对照柱)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from lunar_python import EightChar, Solar

from app.core.term_clock import BEIJING, beijing_clock, term_clock
from app.core.true_solar_time import compute_true_solar_time
from app.engine.bazi_engine import BaziEngine, _clock_time_pillars
from app.engine.current import build_current_year_pillar
from app.engine.pillars import build_auxiliary_gong, build_pillars

NY = ZoneInfo("America/New_York")
SH = ZoneInfo("Asia/Shanghai")
NY_LON = -74.006
BJ_LON = 116.4
FIXED_NOW = datetime(2026, 12, 29, 12, 0, tzinfo=BEIJING)


def _calculate(dt: datetime, tz: ZoneInfo | timezone, longitude: float,
               birth_timezone: str | None = None, **overrides):
    tz_name = birth_timezone or getattr(tz, "key", None)
    assert tz_name, "固定偏移 tzinfo 没有 IANA 名,birth_timezone 须显式传(回传 utc_offset_seconds 路径)"
    return BaziEngine(now=FIXED_NOW).calculate(
        birth=dt.replace(tzinfo=tz), gender="male", longitude=longitude,
        zi_hour_rule="zi_next_day",
        birth_timezone=tz_name, audit_log=False, **overrides)


def _gz(pillar) -> str:
    return pillar["gan_zhi"] if pillar else ""


def _single_clock_reference(aware: datetime, longitude: float) -> EightChar:
    """修前的排法(当地真太阳时钟面直接喂 lunar_python)——中国(含 1986–1991 夏令时期间)应与新口径逐柱相等。"""
    adjusted = compute_true_solar_time(aware, longitude).adjusted.replace(tzinfo=None)
    ec = Solar.fromDate(adjusted).getLunar().getEightChar()
    ec.setSect(1)
    return ec


def _single_clock_reference_term(aware: datetime, longitude: float) -> EightChar:
    """新口径的年 / 月柱钟面(真太阳时 → 北京标准钟面)。"""
    adjusted = compute_true_solar_time(aware, longitude).adjusted
    ec = Solar.fromDate(term_clock(adjusted, aware, "Asia/Shanghai")).getLunar().getEightChar()
    ec.setSect(1)
    return ec


# ── beijing_clock(真实时刻)/ term_clock(真太阳时) ──

def test_beijing_clock_converts_instant_to_fixed_utc8():
    assert beijing_clock(datetime(1995, 2, 4, 10, 0, tzinfo=NY)) == datetime(1995, 2, 4, 23, 0)
    assert beijing_clock(datetime(1988, 7, 7, 7, 20, tzinfo=SH)) == datetime(1988, 7, 7, 6, 20)  # 夏令时 +09 → UTC+8
    # 中国非夏令时期间:两份钟面相同(这是「中国不动」的前提)
    assert beijing_clock(datetime(1995, 2, 18, 9, 40, tzinfo=SH)) == datetime(1995, 2, 18, 9, 40)


def test_beijing_clock_rejects_naive_input():
    with pytest.raises(ValueError, match="offset-aware"):
        beijing_clock(datetime(1995, 2, 4, 10, 0))


def test_term_clock_is_true_solar_time_on_the_beijing_dial():
    # 中国非夏令时:北京标准钟面 = 真太阳时组件本身
    birth = datetime(1995, 2, 18, 9, 40, tzinfo=SH)
    adjusted = compute_true_solar_time(birth, BJ_LON).adjusted
    assert term_clock(adjusted, birth, "Asia/Shanghai") == adjusted.replace(tzinfo=None)
    # 纽约冬令时(标准偏移 −05):真太阳时组件 + 13 小时
    birth = datetime(1995, 2, 4, 10, 0, tzinfo=NY)
    adjusted = compute_true_solar_time(birth, NY_LON).adjusted
    assert term_clock(adjusted, birth, "America/New_York") == beijing_clock(adjusted)
    # 纽约夏令时(实际 −04,标准 −05):比 beijing_clock(adjusted) 晚 1 小时——后者把夏令时扣了两次
    birth = datetime(1995, 7, 7, 8, 0, tzinfo=NY)
    adjusted = compute_true_solar_time(birth, NY_LON).adjusted
    assert term_clock(adjusted, birth, "America/New_York") == beijing_clock(adjusted) + timedelta(hours=1)
    assert term_clock(adjusted, birth, "America/New_York") == beijing_clock(birth) + (
        adjusted.replace(tzinfo=None) - birth.replace(tzinfo=None)) + timedelta(hours=1)
    # 同一时刻用固定偏移(回传 utc_offset_seconds 路径)与 ZoneInfo 给同一个值
    fixed = birth.astimezone(timezone(timedelta(hours=-4)))
    assert term_clock(compute_true_solar_time(fixed, NY_LON).adjusted, fixed, "America/New_York") == \
        term_clock(adjusted, birth, "America/New_York")


def test_term_clock_dst_era_china_equals_true_solar_time_components():
    # 1988-07-07 07:20 是夏令时钟面(+09),标准 06:20;真太阳时 06:00:55,小暑 05:32:54 → 己未。
    # 对 adjusted 直接 astimezone(BEIJING) 会得 05:00:55 → 戊午(2026-12-29 review 修的重复扣减)
    birth = datetime(1988, 7, 7, 7, 20, tzinfo=SH)
    adjusted = compute_true_solar_time(birth, BJ_LON).adjusted
    assert birth.utcoffset() == timedelta(hours=9)
    assert term_clock(adjusted, birth, "Asia/Shanghai") == adjusted.replace(tzinfo=None)
    assert term_clock(adjusted, birth, "Asia/Shanghai").strftime("%H:%M:%S") == "06:00:55"
    assert beijing_clock(adjusted).strftime("%H:%M:%S") == "05:00:55"


def test_term_clock_rejects_naive_input():
    aware = datetime(1995, 2, 18, 9, 40, tzinfo=SH)
    with pytest.raises(ValueError, match="offset-aware"):
        term_clock(datetime(1995, 2, 18, 9, 11), aware, "Asia/Shanghai")
    with pytest.raises(ValueError, match="offset-aware"):
        term_clock(compute_true_solar_time(aware, BJ_LON).adjusted, aware.replace(tzinfo=None), "Asia/Shanghai")


def test_term_clock_rejects_unknown_timezone():
    aware = datetime(1995, 2, 18, 9, 40, tzinfo=SH)
    with pytest.raises(KeyError):
        term_clock(compute_true_solar_time(aware, BJ_LON).adjusted, aware, "Mars/Olympus_Mons")


# ── 海外出生:年 / 月柱按绝对时刻 ──

def test_new_york_lichun_day_year_and_month_follow_absolute_instant():
    result = _calculate(datetime(1995, 2, 4, 10, 0), NY, NY_LON)
    pillars = result["pillars"]
    assert (_gz(pillars["year"]), _gz(pillars["month"])) == ("乙亥", "戊寅"), "立春 15:12 北京 = 02:12 纽约,10:00 已过"
    assert (_gz(pillars["day"]), _gz(pillars["hour"])) == ("丙寅", "癸巳"), "日柱 / 时柱仍按当地真太阳时"
    assert result["year_branch_zodiac"] == "Pig"
    assert result["born_before_lichun"] is False


def test_new_york_jingzhe_day_month_follow_absolute_instant():
    result = _calculate(datetime(1995, 3, 6, 8, 0), NY, NY_LON)
    assert _gz(result["pillars"]["month"]) == "己卯", "惊蛰 09:16 北京 = 20:16 纽约前一日,08:00 已过"
    assert _gz(result["pillars"]["day"]) == "丙申"


def test_new_york_summer_dst_birth_after_term_gets_post_term_month():
    # 立秋 1995-08-08 07:51 北京 = 纽约 08-07 19:51 夏令时。20:20 出生已过立秋 → 甲申;
    # 夏令时若扣两次(真太阳时 19:59 再减 1 小时 = 18:59)会错成 癸未
    after = _calculate(datetime(1995, 8, 7, 20, 20), NY, NY_LON)
    assert _gz(after["pillars"]["month"]) == "甲申"
    assert after["meta"]["solar_term_boundary"] == "立秋后"
    assert after["luck_pillars"][0]["gan_zhi"] == "癸未", "乙(阴)年男逆行,申月 → 癸未"
    before = _calculate(datetime(1995, 8, 7, 19, 0), NY, NY_LON)
    assert _gz(before["pillars"]["month"]) == "癸未"
    assert before["meta"]["solar_term_boundary"] == "大暑后"


def test_fixed_offset_round_trip_matches_zoneinfo_for_dst_birth():
    # 回传 utc_offset_seconds(tzinfo 固定偏移)与首次排盘(ZoneInfo)同一张盘:夏令时偏移从 birth_timezone 查,两路一致
    aware = datetime(1995, 8, 7, 20, 20, tzinfo=NY)
    via_zone = _calculate(aware, NY, NY_LON)
    via_fixed = _calculate(aware, timezone(timedelta(hours=-4)), NY_LON,
                           birth_timezone="America/New_York")
    keys = ("pillars", "ming_gong", "shen_gong", "tai_yuan", "luck_pillars", "meta",
            "clock_time_pillars", "current_year_pillar")
    for key in keys:
        assert via_zone[key] == via_fixed[key], key


@pytest.mark.parametrize("naive,tz_name,longitude,actual_hours,std_hours", [
    # 春令时跳过段(不存在的钟面):resolve_wall_time fold=0 按切换前偏移解释 → 实际 −05 = 标准 −05;
    # 若按 astimezone 换算后的时刻查夏令时(02:30 → 03:30 EDT)两路会差 1 小时
    (datetime(1995, 4, 2, 2, 30), "America/New_York", NY_LON, -5, -5),
    # 秋令时回拨段(歧义钟面):fold=0 取较早的一次(+09 夏令时侧)→ 标准 +08
    (datetime(1988, 9, 11, 1, 30), "Asia/Shanghai", BJ_LON, 9, 8),
])
def test_term_clock_dst_gap_and_ambiguous_hour_consistent_across_paths(
        naive, tz_name, longitude, actual_hours, std_hours):
    from app.core.tz_resolution import resolve_birth_instant
    via_zone = resolve_birth_instant(naive, tz_name).aware
    via_fixed = resolve_birth_instant(naive, tz_name, utc_offset_seconds=actual_hours * 3600).aware
    assert via_zone.utcoffset() == via_fixed.utcoffset() == timedelta(hours=actual_hours)
    clocks = [term_clock(compute_true_solar_time(aware, longitude).adjusted, aware, tz_name)
              for aware in (via_zone, via_fixed)]
    # 标准偏移 = 实际偏移 − 夏令时偏移 → 节气钟面 = 真太阳时 + (UTC+8 − 标准偏移),两路同值
    for aware, clock in zip((via_zone, via_fixed), clocks):
        assert clock == compute_true_solar_time(aware, longitude).adjusted.replace(tzinfo=None) + timedelta(
            hours=8 - std_hours)
    assert clocks[0] == clocks[1]


def test_new_york_term_pillar_ten_gods_use_local_day_master():
    result = _calculate(datetime(1995, 2, 4, 10, 0), NY, NY_LON)
    year = result["pillars"]["year"]
    # 日主丙(当地日柱):乙对丙 = 正印;亥藏壬甲 = 七杀 / 偏印;丙在亥 = 绝
    assert year["shishen_gan"] == "正印"
    assert year["shishen_zhi"] == ["七杀", "偏印"]
    assert year["dishi"] == "绝"
    month = result["pillars"]["month"]
    assert month["shishen_gan"] == "食神"     # 戊对丙
    assert month["dishi"] == "长生"            # 丙在寅
    assert month["nayin"] == "城头土"
    assert year["nayin"] == "山头火"


def test_new_york_clock_time_pillars_share_the_term_rule():
    pillars = _clock_time_pillars(datetime(1995, 2, 4, 10, 0, tzinfo=NY))
    assert pillars == {"year": "乙亥", "month": "戊寅", "day": "丙寅", "hour": "癸巳"}


def test_new_york_luck_pillars_follow_corrected_month():
    # 年干乙 = 阴年男 → 逆行;月柱己卯 → 首步大运 戊寅(修前月柱戊寅会推出丁丑)
    result = _calculate(datetime(1995, 3, 6, 8, 0), NY, NY_LON)
    assert [lp["gan_zhi"] for lp in result["luck_pillars"][:3]] == ["戊寅", "丁丑", "丙子"]


# ── 1986–1991 中国夏令时:四柱不动 ──

def test_dst_era_china_birth_unchanged_from_single_clock_rule():
    # 北京 1988-07-07 07:20(夏令时 +09,标准 06:20):真太阳时 06:01 > 小暑 05:33 → 己未,与修前相同。
    # 修前 DST 期间四柱本就按「真太阳时 vs 表」算(真太阳时已吸收夏令时),从来不是己未→戊午
    result = _calculate(datetime(1988, 7, 7, 7, 20), SH, BJ_LON)
    pillars = result["pillars"]
    assert (_gz(pillars["year"]), _gz(pillars["month"])) == ("戊辰", "己未")
    assert (_gz(pillars["day"]), _gz(pillars["hour"])) == ("癸亥", "乙卯")
    assert result["meta"]["solar_term_boundary"] == "小暑后"
    # 真太阳时修正照旧参与:06:50 夏令时 = 标准 06:20 已过小暑,但真太阳时 05:31 未到 → 戊午(非夏令时期间同一条规则)
    early = _calculate(datetime(1988, 7, 7, 6, 50), SH, BJ_LON)
    assert _gz(early["pillars"]["month"]) == "戊午"
    assert early["meta"]["solar_term_boundary"] == "夏至后"
    # 钟表时间对照柱不做真太阳时校正,按真实时刻换到北京标准钟面比:06:20 > 05:33 → 己未
    # (修前拿夏令时钟面 06:50 直接比也得 己未——这一对恰好同答;07:20 那张修前是 己未 / 本栏 己未,同)
    assert _clock_time_pillars(datetime(1988, 7, 7, 6, 50, tzinfo=SH))["month"] == "己未"
    assert _clock_time_pillars(datetime(1988, 7, 7, 7, 20, tzinfo=SH))["month"] == "己未"
    # 对照柱在夏令时期间的真正修正点:夏令时 05:50 = 标准 04:50,小暑前——修前拿夏令时钟面比会读成 己未
    assert _clock_time_pillars(datetime(1988, 7, 7, 5, 50, tzinfo=SH))["month"] == "戊午"
    assert _calculate(datetime(1988, 7, 7, 5, 50), SH, BJ_LON)["pillars"]["month"]["gan_zhi"] == "戊午"


# ── 中国(含夏令时期间)零变化 ──

@pytest.mark.parametrize("wall,hour_known", [
    ((1995, 2, 18, 9, 40), True),
    ((1995, 2, 4, 9, 40), True),     # 立春交界日前段
    ((1995, 2, 4, 20, 0), True),     # 立春后
    ((1988, 5, 21, 12, 0), True),
    ((2024, 5, 20, 23, 30), True),
    ((2000, 1, 1, 0, 30), True),
    ((1990, 3, 15, 12, 0), False),   # 时辰未知(占位正午)
    ((1988, 7, 7, 7, 20), True),     # 夏令时期间(小暑后)
    ((1988, 7, 7, 6, 50), True),     # 夏令时期间(真太阳时未到小暑)
    ((1988, 4, 17, 3, 30), True),    # 1988 夏令时首日(切换点后)
    ((1988, 9, 11, 1, 30), True),    # 1988 夏令时末日(回拨前)
    ((1990, 7, 7, 12, 0), False),    # 夏令时期间 + 时辰未知
])
def test_domestic_birth_matches_single_clock_reference(wall, hour_known):
    aware = datetime(*wall, tzinfo=SH)
    result = _calculate(aware, SH, BJ_LON, hour_known=hour_known)
    ec = _single_clock_reference(aware, BJ_LON)
    ref = build_pillars(ec)
    got = result["pillars"]
    for name, ref_pillar in (("year", ref.year), ("month", ref.month), ("day", ref.day), ("hour", ref.hour)):
        mine = got[name]
        if mine is None:
            assert not hour_known, f"{name} 已知时辰不该是 unknown"
            continue
        assert mine["gan_zhi"] == ref_pillar.gan_zhi
        assert mine["shishen_gan"] == ref_pillar.shishen_gan
        assert mine["shishen_zhi"] == ref_pillar.shishen_zhi
        assert mine["dishi"] == ref_pillar.dishi
    ming, shen, tai = build_auxiliary_gong(ec)
    assert result["ming_gong"]["gan_zhi"] == ming.gan_zhi
    assert result["shen_gong"]["gan_zhi"] == shen.gan_zhi
    assert result["tai_yuan"]["gan_zhi"] == tai.gan_zhi
    if hour_known:
        assert _clock_time_pillars(aware) == _clock_time_pillars_single_clock(aware)
    else:
        # 时辰未知的年月探针与主排盘同口径:夏令时期间与单钟面参考的 00:00 / 23:59:59 直排同判
        for hh, mm, ss in ((0, 0, 0), (23, 59, 59)):
            probe = aware.replace(hour=hh, minute=mm, second=ss, microsecond=0)
            single = _single_clock_reference(probe, BJ_LON)
            composed = _single_clock_reference_term(probe, BJ_LON)
            assert (single.getYear(), single.getMonth()) == (composed.getYear(), composed.getMonth())


def _clock_time_pillars_single_clock(aware: datetime) -> dict[str, str]:
    ec = Solar.fromDate(aware.replace(tzinfo=None)).getLunar().getEightChar()
    ec.setSect(1)
    return {"year": ec.getYear(), "month": ec.getMonth(), "day": ec.getDay(), "hour": ec.getTime()}


def test_domestic_luck_pillars_unchanged():
    result = _calculate(datetime(1995, 2, 18, 9, 40), SH, 120.1614)
    assert [lp["gan_zhi"] for lp in result["luck_pillars"][:3]] == ["丁丑", "丙子", "乙亥"]
    assert [lp["start_age"] for lp in result["luck_pillars"][:3]] == [5, 15, 25]


# ── 拼装路径与库一致(两份 EightChar 同一瞬间、不同对象)──

@pytest.mark.parametrize("wall", [
    (1995, 2, 18, 9, 40), (1990, 2, 4, 12, 0), (1988, 5, 21, 12, 0), (2024, 5, 20, 23, 30),
    (2000, 1, 1, 0, 30), (2001, 2, 4, 2, 0), (1986, 2, 5, 12, 0), (2010, 8, 8, 6, 0),
])
def test_composed_term_pillars_and_aux_gong_match_library(wall):
    aware = datetime(*wall, tzinfo=SH)
    ec = _single_clock_reference(aware, BJ_LON)
    # 同一瞬间的北京钟面另排一份(值全同、对象不同)→ 走拼装路径
    term_ec = Solar.fromDate(beijing_clock(aware)).getLunar().getEightChar()
    term_ec.setSect(1)
    assert term_ec is not ec
    composed = build_pillars(ec, term_ec)
    reference = build_pillars(ec)
    for mine, ref in ((composed.year, reference.year), (composed.month, reference.month)):
        assert mine == ref
    assert build_auxiliary_gong(ec, term_ec) == build_auxiliary_gong(ec)
    assert build_auxiliary_gong(ec, ec) == build_auxiliary_gong(ec)


# ── 时辰未知的歧义探针与流年同口径 ──

def test_pillar_ambiguity_probe_uses_absolute_instant():
    # 纽约 1995-02-04 整天(当地 00:00–23:59 = 北京 13:00–次日 12:59)跨过立春 15:12 → 年 / 月歧义
    result = _calculate(datetime(1995, 2, 4, 12, 0), NY, NY_LON, hour_known=False, late_night=None)
    assert result["pillars"]["year"] is None and result["pillars"]["month"] is None
    assert result["pillar_ambiguity"]["year"] is True and result["pillar_ambiguity"]["month"] is True
    # 次日整天已过立春 → 确定
    result = _calculate(datetime(1995, 2, 5, 12, 0), NY, NY_LON, hour_known=False, late_night=None)
    assert _gz(result["pillars"]["year"]) == "乙亥" and _gz(result["pillars"]["month"]) == "戊寅"
    amb = result["pillar_ambiguity"]
    amb = amb.model_dump() if hasattr(amb, "model_dump") else amb
    assert (amb["year"], amb["month"]) == (False, False)   # day 走 D3 区间测试,与本题无关


def test_pillar_ambiguity_probe_dst_invariant():
    # 纽约 1995-08-07 整天(夏令时;当地 00:00–23:59 = 北京 08-07 12:00 → 08-08 11:59)跨过立秋 08-08 07:51
    # → 月歧义;次日整天已过 → 甲申。探针与主排盘同走 term_clock(夏令时只扣一次)
    result = _calculate(datetime(1995, 8, 7, 12, 0), NY, NY_LON, hour_known=False, late_night=None)
    assert result["pillar_ambiguity"]["month"] is True
    assert result["pillars"]["month"] is None
    result = _calculate(datetime(1995, 8, 8, 12, 0), NY, NY_LON, hour_known=False, late_night=None)
    assert result["pillar_ambiguity"]["month"] is False
    assert _gz(result["pillars"]["month"]) == "甲申"
    # 时辰未知 DST 期间中国:1988-07-07 整天跨小暑 05:33 → 月歧义(与单钟面参考同判,见 domestic 用例)
    result = _calculate(datetime(1988, 7, 7, 12, 0), SH, BJ_LON, hour_known=False, late_night=None)
    assert result["pillar_ambiguity"]["month"] is True
    assert result["pillar_ambiguity"]["year"] is False


def test_current_year_pillar_is_precise_to_the_lichun_instant():
    # 立春 1995-02-04 15:12 北京:15:00 甲戌 / 15:13 乙亥(按日的 getYearInGanZhiByLiChun 会提前到 00:00)
    assert build_current_year_pillar(datetime(1995, 2, 4, 2, 0, tzinfo=NY)) == "甲戌"    # 北京 15:00
    assert build_current_year_pillar(datetime(1995, 2, 4, 2, 13, tzinfo=NY)) == "乙亥"   # 北京 15:13
    assert build_current_year_pillar(datetime(1995, 2, 4, 9, 40, tzinfo=SH)) == "甲戌"
    assert build_current_year_pillar(datetime(1995, 2, 4, 20, 0, tzinfo=SH)) == "乙亥"


def test_current_year_pillar_rejects_naive():
    with pytest.raises(ValueError, match="offset-aware"):
        build_current_year_pillar(datetime(1995, 2, 4, 10, 0))
