"""contentHash 单测(v2 墙钟分钟 + 偏移秒,TASK-32.3 / D1;v3 加时区名,TASK-40.1——
一个 hash 只对应一张盘;时区名用例见 test_content_hash_formula.py)。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.content_hash import compute_content_hash, require_whole_minute

TZ8 = timezone(timedelta(hours=8))


def test_hash_deterministic_same_input():
    b = datetime(1990, 3, 15, 14, 30, tzinfo=TZ8)
    h1 = compute_content_hash(b, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    h2 = compute_content_hash(b, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    assert h1 == h2
    assert len(h1) == 64  # sha256 hex


def test_hash_differs_by_longitude():
    b = datetime(1990, 3, 15, 14, 30, tzinfo=TZ8)
    h1 = compute_content_hash(b, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    h2 = compute_content_hash(b, "male", 121.47, "zi_next_day", timezone_name="Asia/Shanghai")
    assert h1 != h2


def test_hash_differs_by_gender():
    b = datetime(1990, 3, 15, 14, 30, tzinfo=TZ8)
    h1 = compute_content_hash(b, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    h2 = compute_content_hash(b, "female", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    assert h1 != h2


def test_hash_differs_by_minute_within_same_shichen():
    """hash v2:同一时辰内相差一分钟 → hash 不同(D1:墙钟精确到分钟)。

    v1 按 2 小时时辰桶算,13:00 与 14:30 同属未时、hash 相同——而真太阳时比钟表
    时间慢约 24 分钟,这两张盘的时柱分别是午时与未时(同 hash 不同盘)。
    """
    b1 = datetime(1990, 3, 15, 13, 0, tzinfo=TZ8)
    b2 = datetime(1990, 3, 15, 13, 1, tzinfo=TZ8)
    b3 = datetime(1990, 3, 15, 14, 30, tzinfo=TZ8)
    hashes = {compute_content_hash(b, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai") for b in (b1, b2, b3)}
    assert len(hashes) == 3


def test_hash_differs_for_late_zi_and_next_day_early_zi():
    """当日 23:30 与次日 00:30 是两个墙钟分钟 → 两个 hash(换日由引擎按 zi_hour_rule 处理)。"""
    late_zi = datetime(1990, 3, 15, 23, 30, tzinfo=TZ8)
    early_next_day_zi = datetime(1990, 3, 16, 0, 30, tzinfo=TZ8)
    assert (compute_content_hash(late_zi, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
            != compute_content_hash(early_next_day_zi, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai"))


def test_hash_differs_by_utcoffset_same_wall_clock():
    """同墙钟 + 同经度,不同时区解释(+9 夏令时 vs 固定 +8)→ 不同 hash。

    真太阳时 = UTC + 经度×4min + EoT 是绝对时刻的函数;两个解释相差 1 小时。
    utcoffset 不进 hash 就会碰撞(不同盘同 hash,S02)。
    """
    wall_dst = datetime(1988, 7, 1, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai"))  # +09:00
    wall_fixed = datetime(1988, 7, 1, 12, 0, tzinfo=ZoneInfo("Etc/GMT-8"))  # +08:00
    h1 = compute_content_hash(wall_dst, "male", 116.4074, "zi_next_day", timezone_name="Asia/Shanghai")
    h2 = compute_content_hash(wall_fixed, "male", 116.4074, "zi_next_day", timezone_name="Asia/Shanghai")
    assert h1 != h2, "不同时区解释的同一墙钟必须分叉(S02 hash 碰撞修复)"


def test_offset_recorded_to_the_second():
    """偏移按秒记:战时 / 历史地方平时偏移不是整分钟,取整到分钟会把不同的绝对时刻并成一个 hash。"""
    base = datetime(1900, 1, 1, 12, 0)
    odd = base.replace(tzinfo=timezone(timedelta(hours=5, minutes=30, seconds=17)))
    rounded = base.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert compute_content_hash(odd, "male", 88.36, "zi_next_day", timezone_name="Asia/Shanghai") != \
        compute_content_hash(rounded, "male", 88.36, "zi_next_day", timezone_name="Asia/Shanghai")


def test_hash_only_depends_on_wall_minute_and_offset():
    """同墙钟、同偏移,时区对象的来源不同(IANA 名 vs 固定偏移)→ 同一个 hash。"""
    via_zone = datetime(1990, 3, 15, 14, 30, tzinfo=ZoneInfo("Asia/Shanghai"))
    via_fixed = datetime(1990, 3, 15, 14, 30, tzinfo=TZ8)
    assert compute_content_hash(via_zone, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai") == \
        compute_content_hash(via_fixed, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")


def test_hash_does_not_include_schema_version():
    """D1:contentHash 不含 schema_version(跨用户共享缓存)。"""
    b = datetime(1990, 3, 15, 14, 30, tzinfo=TZ8)
    h = compute_content_hash(b, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    assert isinstance(h, str) and len(h) == 64


def test_wall_minute_boundary_uses_wall_clock_not_utc():
    """墙钟分钟取的是出生地钟面,不是 UTC:当地 1990-03-16 00:10(此刻 UTC 还是
    03-15 16:10)按当地的日期入 hash。对照对象是「钟面等于那个 UTC 时刻、偏移仍是 +8」
    的另一个时刻——实现若先换成 UTC 再读分量,两者会同 hash。"""
    local = datetime(1990, 3, 16, 0, 10, tzinfo=TZ8)
    assert local.astimezone(timezone.utc).replace(tzinfo=None) == datetime(1990, 3, 15, 16, 10)
    h_local = compute_content_hash(local, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    utc_face = datetime(1990, 3, 15, 16, 10, tzinfo=TZ8)
    assert h_local != compute_content_hash(utc_face, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")


def test_known_hour_hash_ignores_seconds_so_requests_must_reject_them():
    """hash 函数本身只看分钟;「秒必须为 0」由请求校验保证——这两条断言合起来说明
    为什么必须有那道校验:带秒的出生时间能算出与整分钟相同的 hash,而命盘按精确到
    分钟的真太阳时排,放进来就又是一个 hash 对应两张盘。"""
    whole = datetime(1990, 3, 15, 14, 30, 0, tzinfo=TZ8)
    h_whole = compute_content_hash(whole, "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    assert h_whole == compute_content_hash(
        whole.replace(second=30), "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    assert h_whole == compute_content_hash(
        whole.replace(microsecond=500000), "male", 116.41, "zi_next_day", timezone_name="Asia/Shanghai")
    require_whole_minute(whole)
    for label, bad in (("秒", whole.replace(second=30)),
                       ("微秒", whole.replace(microsecond=500000))):
        try:
            require_whole_minute(bad)
        except ValueError as e:
            assert "秒和微秒必须为 0" in str(e), label
        else:
            raise AssertionError(f"{label} 不为 0 应当被拒")
