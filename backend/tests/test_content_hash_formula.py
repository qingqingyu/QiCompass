"""content_hash 公式:v2 精确到分钟(TASK-32.3 / D1)+ v3 时区名(TASK-40.1,
2026-12-17)。一个 hash 只对应一张盘。

v1 按「墙钟 2 小时时辰桶」算 hash,而命盘按精确到分钟的真太阳时排;真太阳时与钟表
时间差几十分钟是常态,几乎每个时辰桶都跨两个时辰——同一个 hash 对应时柱不同的两张盘。
D4 B1 之后 hash 是权益与缓存的绑定,这就是串盘。本文件锁:

1. 附录 A:北京 1990-03-15 13:00–13:59 每分钟一个样本,不同 hash 数 = 样本数,
   没有一个 hash 覆盖两种四柱(v1:同一小时 60 个样本只有 1 个 hash、覆盖午时与未时)
2. 时辰已知、秒 / 微秒不为 0 → 422(排盘请求与合盘的 PersonBInput);时辰未知 → 照常通过
3. 夏令时重复段:同一钟面、两个不同偏移 → 两个不同的 hash
4. v3:同墙钟同偏移、IANA 时区名不同 → 两个 hash(当前时柱按时区名换算);
   确定性;timezone_name 空 → ValueError;引擎 birth_timezone 必填;
   合盘 B 盘只改时区名 → compatibility_hash 不同
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from app.context_assembler import chart_payload, compute_chart
from app.models.bazi import BaziCalculateRequest
from app.models.compatibility import CompatibilityRequest

TZ8 = timezone(timedelta(hours=8))
BEIJING = dict(timezone="Asia/Shanghai", gender="male", longitude=116.4, latitude=39.9)


def test_one_hash_one_chart_within_a_single_hour():
    """附录 A(13:00–13:59 每分钟):60 个样本 60 个 hash,没有一个 hash 覆盖两种四柱。

    这一天真太阳时比钟表慢约 24 分钟,时柱在 13:25 由午时换成未时——v1 里这一小时的
    60 个样本共用一个 hash(未时桶),却排出两种时柱。"""
    day = datetime(1990, 3, 15, 13, 0)
    by_hash: dict[str, set] = defaultdict(set)
    samples = 0
    for minute in range(60):
        wall = day + timedelta(minutes=minute)
        result = compute_chart(BaziCalculateRequest(birth_datetime=wall, **BEIJING))
        pillars = result["pillars"]
        by_hash[result["content_hash"]].add(
            tuple(pillars[k]["gan_zhi"] for k in ("year", "month", "day", "hour")))
        samples += 1
    assert samples == 60
    assert len(by_hash) == 60, "墙钟精确到分钟:每分钟一个 hash"
    assert not [h for h, fours in by_hash.items() if len(fours) > 1], "有 hash 覆盖不止一种四柱"
    # 这一个小时确实横跨两个时辰(否则上面的断言没有鉴别力)
    hour_pillars = {next(iter(fours))[3] for fours in by_hash.values()}
    assert len(hour_pillars) == 2, hour_pillars


def test_neighbouring_minutes_can_share_pillars_but_never_share_hash():
    """相邻两分钟可以排出相同的四柱(真太阳时没跨时辰边界),但 hash 仍然不同:
    hash 标识的是出生时刻,不是四柱。"""
    day = datetime(1990, 3, 15, 14, 0)
    results = [compute_chart(BaziCalculateRequest(birth_datetime=day + timedelta(minutes=m), **BEIJING))
               for m in (0, 1)]
    assert results[0]["pillars"] == results[1]["pillars"]
    assert results[0]["content_hash"] != results[1]["content_hash"]


def _payload_a() -> dict:
    a = compute_chart(BaziCalculateRequest(birth_datetime=datetime(1990, 3, 15, 14, 30), **BEIJING))
    return chart_payload(a).model_dump()


@pytest.mark.parametrize("bad", [
    {"second": 30}, {"microsecond": 500000}, {"second": 59, "microsecond": 1},
], ids=["seconds", "microseconds", "both"])
def test_known_hour_rejects_nonzero_seconds(bad):
    """时辰已知、秒或微秒不为 0 → 422:允许的话同一分钟内两个出生时间会同 hash。"""
    wall = datetime(1990, 3, 15, 14, 30, **bad)
    with pytest.raises(ValidationError, match="秒和微秒必须为 0"):
        BaziCalculateRequest(birth_datetime=wall, **BEIJING)
    with pytest.raises(ValidationError, match="秒和微秒必须为 0"):
        CompatibilityRequest(
            person_a_hash="a" * 64,
            person_b={"birth_datetime": wall.isoformat(), "timezone": "Asia/Shanghai",
                      "gender": "female", "longitude": 116.4},
            chart_payload_a=_payload_a())


@pytest.mark.parametrize("late_night", [None, True, False], ids=["unknown", "late", "daytime"])
async def test_unknown_hour_accepts_nonzero_seconds(late_night):
    """时辰未知:钟面时间只取日期,秒无所谓——照常通过,且与整分钟输入排出同一张盘。"""
    from app.main import app

    base = {"timezone": "Asia/Shanghai", "gender": "male", "longitude": 116.4,
            "latitude": 39.9, "hour_known": False, "late_night": late_night}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as ac:
        whole = await ac.post("/api/bazi/calculate", json={
            "birth_datetime": "1992-08-08T12:00:00", **base})
        with_seconds = await ac.post("/api/bazi/calculate", json={
            "birth_datetime": "1992-08-08T12:34:56", **base})
    assert whole.status_code == 200, whole.text
    assert with_seconds.status_code == 200, with_seconds.text
    assert with_seconds.json()["content_hash"] == whole.json()["content_hash"]


async def test_calculate_endpoint_returns_422_for_nonzero_seconds():
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as ac:
        resp = await ac.post("/api/bazi/calculate", json={
            "birth_datetime": "1990-03-15T14:30:07", **BEIJING})
    assert resp.status_code == 422, resp.text
    assert "秒和微秒必须为 0" in resp.text


def test_dst_overlap_same_wall_clock_two_offsets_two_hashes():
    """纽约 2021-11-07 01:30 在钟面上出现两次(回拨重复段):两个偏移是两个不同的绝对时刻,
    必须是两个 hash——偏移按秒进 hash。"""
    wall = datetime(2021, 11, 7, 1, 30)
    before = wall.replace(tzinfo=timezone(timedelta(hours=-4)))   # 回拨前(EDT)
    after = wall.replace(tzinfo=timezone(timedelta(hours=-5)))    # 回拨后(EST)
    h1 = compute_chart(BaziCalculateRequest(
        birth_datetime=wall, utc_offset_seconds=-14400,
        timezone="America/New_York", gender="male", longitude=-74.01, latitude=40.71))
    h2 = compute_chart(BaziCalculateRequest(
        birth_datetime=wall, utc_offset_seconds=-18000,
        timezone="America/New_York", gender="male", longitude=-74.01, latitude=40.71))
    assert len({h1["content_hash"], h2["content_hash"]}) == 2
    # 回拨后的那个绝对时刻比回拨前晚一小时:真太阳时随之不同
    assert h1["true_solar_time"] != h2["true_solar_time"]
    assert before.utcoffset() != after.utcoffset()


# ===== hash v3(TASK-40.1,2026-12-17):IANA 时区名进 hash =====
#
# 墙钟 + 偏移已定位绝对时刻,本命四柱相同;但「当前时柱」按出生地时区换算「现在」,
# 同墙钟同偏移、时区名不同会排出不同的当前时柱——v2 下它们共享一个 hash,
# 一个 hash 仍对应两张盘。v3 起时区名原样入 payload(不做别名归一,见模块 docstring)。

def test_timezone_name_changes_hash_known_hour():
    """时辰已知:同墙钟、同偏移(+8)、同经度,Asia/Shanghai 与 Asia/Taipei
    → 两个 hash(时区名不同 = 新盘,走改绑)。"""
    wall = datetime(1990, 3, 15, 14, 30)
    kw = dict(gender="male", longitude=116.4, latitude=39.9,
              zi_hour_rule="zi_next_day", utc_offset_seconds=8 * 3600)
    sh = compute_chart(BaziCalculateRequest(
        birth_datetime=wall, timezone="Asia/Shanghai", **kw))
    tp = compute_chart(BaziCalculateRequest(
        birth_datetime=wall, timezone="Asia/Taipei", **kw))
    assert sh["utc_offset_seconds"] == tp["utc_offset_seconds"] == 28800, "前置:偏移相同"
    assert sh["content_hash"] != tp["content_hash"]


def test_timezone_name_changes_hash_unknown_hour():
    """时辰未知:同样只改时区名 → hash 不同(两条分支都加时区名)。"""
    kw = dict(gender="male", longitude=116.4, latitude=39.9,
              hour_known=False, late_night=None,
              utc_offset_seconds=8 * 3600)
    sh = compute_chart(BaziCalculateRequest(
        birth_datetime=datetime(1995, 5, 20, 12, 0),
        timezone="Asia/Shanghai", **kw))
    tp = compute_chart(BaziCalculateRequest(
        birth_datetime=datetime(1995, 5, 20, 12, 0),
        timezone="Asia/Hong_Kong", **kw))
    assert sh["utc_offset_seconds"] == tp["utc_offset_seconds"] == 28800
    assert sh["content_hash"] != tp["content_hash"]


def test_same_input_same_hash_deterministic():
    """同一输入跑两次 → hash 相同(确定性,CLAUDE.md 约束)。"""
    req = BaziCalculateRequest(birth_datetime=datetime(1990, 3, 15, 14, 30), **BEIJING)
    assert compute_chart(req)["content_hash"] == compute_chart(req)["content_hash"]


def test_empty_timezone_name_rejected():
    """timezone_name 为空串 → ValueError(hash 不留「没有时区名」的分支)。"""
    from app.core.content_hash import compute_content_hash

    with pytest.raises(ValueError, match="timezone_name"):
        compute_content_hash(
            birth=datetime(1990, 3, 15, 14, 30,
                           tzinfo=ZoneInfo("Asia/Shanghai")),
            gender="male", longitude=116.4, zi_hour_rule="zi_next_day",
            timezone_name="")


def test_engine_birth_timezone_required():
    """引擎不传 birth_timezone → TypeError(必填;替换 v2 时代「退回 birth.tzinfo」
    的回退行为,详细行为断言在 test_utc_offset.py)。"""
    from app.engine.bazi_engine import BaziEngine

    with pytest.raises(TypeError):
        BaziEngine().calculate(
            birth=datetime(1990, 3, 15, 14, 30,
                           tzinfo=ZoneInfo("Asia/Shanghai")),
            gender="male", longitude=116.4, zi_hour_rule="zi_next_day")


def test_compat_b_only_timezone_changed_different_compat_hash():
    """合盘:B 盘只改时区名(偏移同为 +8)→ B content_hash 变 → compatibility_hash 不同。"""
    from app.engine.compatibility import compute_compatibility

    def compat(timezone: str) -> str:
        a = compute_chart(BaziCalculateRequest(
            birth_datetime=datetime(1990, 3, 15, 14, 30), **BEIJING))
        req = CompatibilityRequest(
            person_a_hash=a["content_hash"],
            person_b={"birth_datetime": "1990-03-15T14:30:00", "timezone": timezone,
                      "gender": "female", "longitude": 116.4,
                      "utc_offset_seconds": 8 * 3600},
            chart_payload_a=chart_payload(a).model_dump(),
            context="general")
        return compute_compatibility(
            req, now=datetime(2026, 12, 17, tzinfo=ZoneInfo("UTC"))).compatibility_hash

    assert compat("Asia/Shanghai") != compat("Asia/Taipei")
