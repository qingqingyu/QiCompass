"""请求带 UTC 偏移(D2,TASK-32.2)。

D4 B1 之后每个带出生信息的请求都由服务端重算命盘,出生时刻此前只能由服务端 tzdata 解析;
tzdata 修订历史数据,同一张盘的 hash 与命盘就会变。D2:首次排盘时服务端把实际用的偏移
放进响应,手机存下;之后的请求带上 `utc_offset_seconds`,服务端直接用它、不查 tzdata。

本文件锁:
1. 14 个金样本用例带偏移与不带偏移:hash、四柱、dst_flags 都相同(hash 公式本子任务不动)
2. 偏移与 tzdata 不同的请求照常成功,只记 `tz.offset_drift` 日志(不含完整出生时间)
3. 偏移超出 ±18 小时 / 非整数 → 422(BaziCalculateRequest 与合盘的 PersonBInput 同口径)
4. 引擎「当前时刻」按出生地时区换算:出生时偏移 ≠ 该时区现在偏移的盘,带不带偏移当前时柱一致
5. 排盘响应带 utc_offset_seconds;合盘模式 B 按请求偏移排 B 盘
6. 引擎的每个调用点都传 birth_timezone(None 只是直喂 aware 时刻的对盘夹具在用)
7. 解读 / 翻译 / 问事的出生信息必须带偏移(缺 → 422);首次排盘与合盘 person_b 保持可选
"""

from __future__ import annotations

import ast
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

import app.context_assembler as ca
from app import hash_selfcheck
from app.core.tz_resolution import (
    MAX_UTC_OFFSET_SECONDS,
    resolve_birth_instant,
    resolve_wall_time,
)
from app.engine.bazi_engine import BaziEngine, hour_unknown_placeholder
from app.engine.current import build_current_hour_pillar
from app.models.bazi import BaziCalculateRequest
from app.models.compatibility import CompatibilityRequest
# 复用快照测试的固定 now fixture(钉住 BaziEngine 的「现在」)
from tests.test_context_assembler import _pinned_now  # noqa: F401
from tests.test_interpret_server_context import BIRTH_A

GOLDEN = hash_selfcheck.GOLDEN_CASES
CASE_IDS = [case.name for case in GOLDEN]


def _req(**overrides) -> BaziCalculateRequest:
    return BaziCalculateRequest(**{**BIRTH_A, "birth_datetime": datetime.fromisoformat(
        BIRTH_A["birth_datetime"]), **overrides})


async def _post(path: str, payload: dict) -> httpx.Response:
    """直接打 ASGI 应用;conftest 把限流阈值设成 1e8,不会被限流先挡下。"""
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as ac:
        return await ac.post(path, json=payload)


async def _calculate(payload: dict) -> httpx.Response:
    return await _post("/api/bazi/calculate", payload)


# ---------- 1. 带偏移与不带偏移排出的盘相同 ----------

@pytest.mark.parametrize("case", GOLDEN, ids=CASE_IDS)
def test_golden_case_with_offset_equals_without(case):
    plain = ca.compute_chart(hash_selfcheck._request(case))
    given = case.expected_utcoffset_seconds
    pinned = ca.compute_chart(
        hash_selfcheck._request(case, utc_offset_seconds=given))

    assert plain["content_hash"] == case.expected_hash
    assert pinned["content_hash"] == plain["content_hash"]
    assert pinned["pillars"] == plain["pillars"]
    assert pinned["dst_flags"] == plain["dst_flags"]
    assert plain["utc_offset_seconds"] == given      # 首次排盘:tzdata 给出的偏移进响应
    assert pinned["utc_offset_seconds"] == given     # 之后的请求:原样回传、原样使用


@pytest.mark.parametrize("case", GOLDEN, ids=CASE_IDS)
async def test_calculate_response_carries_offset_used(case):
    """响应里的 utc_offset_seconds = 本次排盘实际用的偏移(没传 = tzdata 给出的)。"""
    # 时辰未知用例按生产占位时刻(late_night 三态各自的中点)算期望偏移
    wall = (case.birth if case.hour_known
            else hour_unknown_placeholder(case.birth, case.late_night))
    resp = await _calculate({
        "birth_datetime": wall.isoformat(), "timezone": case.timezone,
        "gender": case.gender, "longitude": case.longitude, "latitude": case.latitude,
        "hour_known": case.hour_known, "late_night": case.late_night,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    expected = resolve_wall_time(wall, case.timezone).utc_offset_seconds
    assert body["utc_offset_seconds"] == expected
    assert body["content_hash"] == case.expected_hash


# ---------- 2. 偏移与 tzdata 不同:照常成功,只记日志 ----------

async def test_offset_drift_succeeds_and_logs_without_full_birth_time(caplog):
    """北京 1990 年按 +9 小时(当年夏令时的偏移)回传:盘按该偏移排,请求成功;
    tzdata(+8)与请求不同 → 记 `tz.offset_drift`,字段只有时区名 / 出生年份 / 两个偏移。"""
    plain = ca.compute_chart(_req())
    with caplog.at_level(logging.INFO, logger="app.core.tz_resolution"):
        resp = await _calculate({**BIRTH_A, "utc_offset_seconds": 9 * 3600})
    assert resp.status_code == 200, resp.text
    assert resp.json()["utc_offset_seconds"] == 9 * 3600
    assert resp.json()["content_hash"] != plain["content_hash"]  # 不同偏移 = 不同的绝对时刻

    records = [r for r in caplog.records if "tz.offset_drift" in r.getMessage()]
    assert len(records) == 1
    message = records[0].getMessage()
    assert "timezone=Asia/Shanghai" in message
    assert "birth_year=1990" in message
    assert "tzdata_offset_seconds=28800" in message
    assert "request_offset_seconds=32400" in message
    assert "14:30" not in message and "03-15" not in message  # 不记完整出生时间


def test_no_drift_log_when_offset_matches_tzdata(caplog):
    offset = resolve_wall_time(_req().birth_datetime, "Asia/Shanghai").utc_offset_seconds
    with caplog.at_level(logging.INFO, logger="app.core.tz_resolution"):
        resolve_birth_instant(_req().birth_datetime, "Asia/Shanghai", offset)
    assert not [r for r in caplog.records if "tz.offset_drift" in r.getMessage()]


# ---------- 3. 校验:±18 小时、整数 ----------

@pytest.mark.parametrize("bad", [
    MAX_UTC_OFFSET_SECONDS + 1, -MAX_UTC_OFFSET_SECONDS - 1,
    3600.5, "3600", True,
], ids=["over-max", "under-min", "fraction", "string", "bool"])
async def test_calculate_rejects_bad_offset(bad):
    resp = await _calculate({**BIRTH_A, "utc_offset_seconds": bad})
    assert resp.status_code == 422, resp.text
    assert "utc_offset_seconds" in resp.text


async def test_calculate_accepts_boundary_offsets():
    for value in (MAX_UTC_OFFSET_SECONDS, -MAX_UTC_OFFSET_SECONDS):
        resp = await _calculate({**BIRTH_A, "utc_offset_seconds": value})
        assert resp.status_code == 200, resp.text
        assert resp.json()["utc_offset_seconds"] == value


@pytest.mark.parametrize("bad", [MAX_UTC_OFFSET_SECONDS + 1, 3600.5, "3600"],
                         ids=["over-max", "fraction", "string"])
def test_person_b_input_rejects_bad_offset_same_as_calculate(bad):
    with pytest.raises(ValidationError) as ei:
        CompatibilityRequest(
            person_a_hash="a" * 64,
            person_b={"birth_datetime": "1990-03-15T14:30:00", "timezone": "Asia/Shanghai",
                      "gender": "female", "longitude": 116.4, "utc_offset_seconds": bad},
            chart_payload_a=_payload_a())
    assert "utc_offset_seconds" in str(ei.value)


def test_resolve_birth_instant_rejects_out_of_range_offset():
    with pytest.raises(ValueError, match="±18 小时"):
        resolve_birth_instant(_req().birth_datetime, "Asia/Shanghai", MAX_UTC_OFFSET_SECONDS + 1)


# ---------- 4. 引擎「当前时刻」按出生地时区 ----------

def test_current_hour_pillar_ignores_birth_offset(_pinned_now):
    """in_1945 / us_overlap_2021 / br_dst_1995 三个金样本用例出生时的偏移与出生地时区
    现在的偏移不同(印度 1945 是 +6:30 战时偏移、现在是 +5:30;纽约 2021-11-07 重复段
    取夏令时的 -4h、现在是 -5h;巴西 1995 是夏令时 -2h、现在是 -3h)——按请求偏移
    排盘时,「现在」必须按出生地 IANA 时区换算,当前时柱才与不带偏移时一致。"""
    drifting = [c for c in GOLDEN if c.name in ("in_1945", "us_overlap_2021", "br_dst_1995")]
    assert len(drifting) == 3
    for case in drifting:
        plain = ca.compute_chart(hash_selfcheck._request(case))
        pinned = ca.compute_chart(hash_selfcheck._request(
            case, utc_offset_seconds=case.expected_utcoffset_seconds))
        assert pinned["current_hour_pillar"] == plain["current_hour_pillar"], case.name
        assert pinned["current_day_pillar"] == plain["current_day_pillar"], case.name


def test_engine_now_follows_birth_place_zone_not_birth_offset():
    """「现在」按 birth_timezone 换算,不用 birth 自带的偏移。

    构造一个差异可见的盘:出生在纽约的夏令时期间(固定偏移 -4h),now 取纽约的冬令时
    时刻(该时区现在偏移 -5h)。按出生地时区算,当前时柱是冬令时的钟面;若误用出生
    时刻的 -4h,钟面会早一小时——本例 now 特意取在时辰边界附近,两者时柱不同。"""
    # 纽约 2030-01-15 02:30(EST,-5h)= 07:30 UTC;丑时(01:00–03:00)。按 -4h 换算是 03:30(寅时)
    now = datetime(2030, 1, 15, 7, 30, tzinfo=timezone.utc)
    birth = datetime(1990, 7, 1, 14, 30, tzinfo=timezone(timedelta(hours=-4)))
    kw = dict(gender="male", longitude=-74.0, zi_hour_rule="zi_next_day")
    by_zone = BaziEngine(now=now).calculate(birth=birth, birth_timezone="America/New_York", **kw)
    assert by_zone["current_hour_pillar"] == build_current_hour_pillar(
        now.astimezone(ZoneInfo("America/New_York")))
    assert by_zone["current_hour_pillar"] != build_current_hour_pillar(
        now.astimezone(timezone(timedelta(hours=-4))))


def test_engine_without_birth_timezone_falls_back_to_birth_tzinfo():
    """对盘夹具直喂 aware 时刻(birth_timezone=None):沿用 birth.tzinfo 换算「现在」。"""
    now = datetime(2030, 1, 15, 7, 30, tzinfo=timezone.utc)
    birth = datetime(1990, 7, 1, 14, 30, tzinfo=timezone(timedelta(hours=-4)))
    kw = dict(gender="male", longitude=-74.0, zi_hour_rule="zi_next_day")
    fallback = BaziEngine(now=now).calculate(birth=birth, birth_timezone=None, **kw)
    assert fallback["current_hour_pillar"] == build_current_hour_pillar(
        now.astimezone(timezone(timedelta(hours=-4))))
    assert fallback["utc_offset_seconds"] == -4 * 3600


def test_every_engine_calculate_call_site_passes_birth_timezone():
    """引擎按 birth_timezone 换算「现在」;漏传会退回 birth.tzinfo(固定偏移时算错当前时柱)。
    生产代码里每个 BaziEngine.calculate 调用都必须显式传 birth_timezone。"""
    root = Path(__file__).parent.parent / "app"
    missing = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Attribute) and node.attr == "calculate"):
                continue
            direct = [c for c in calls if c.func is node]
            if not direct:
                # 取了 .calculate 却没有直接调用(赋给变量 / functools.partial 等):
                # 绕过了下面的关键字检查,一律算漏传
                missing.append(f"{path.relative_to(root)}:{node.lineno} 未直接调用")
                continue
            keywords = {k.arg for k in direct[0].keywords}
            if "birth" in keywords and "birth_timezone" not in keywords:
                missing.append(f"{path.relative_to(root)}:{node.lineno}")
    assert missing == [], missing


# ---------- 5. 合盘模式 B ----------

def _payload_a():
    return ca.chart_payload(ca.compute_chart(_req())).model_dump()


def _compat_body(person_b: dict) -> dict:
    a = ca.compute_chart(_req())
    return {
        "person_a_hash": a["content_hash"],
        "person_b": person_b,
        "chart_payload_a": ca.chart_payload(a).model_dump(),
        "context": "business",
    }


B_BIRTH = {
    "birth_datetime": "1990-03-15T14:30:00", "timezone": "Asia/Shanghai",
    "gender": "female", "longitude": 116.4, "latitude": 39.9,
}


def test_compat_birth_text_same_with_and_without_offset():
    """合盘 prompt 的出生串 = 真太阳时的钟面,带不带偏移都一样:带偏移时 true_solar_time
    挂的是固定偏移,若再按 IANA 时区换算一次,服务端 tzdata 会把它重新解释——真太阳时
    落在夏令时跳变点附近时差 1 小时,同一个偏移、同一张盘,两条路径的 prompt 却不同。
    (回传偏移与 tzdata 不同的盘是另一张盘——真太阳时的标准经线取自偏移——不在此列。)"""
    # 纽约 2021-03-14 01:50(EST,-5h);经度 -70 → 真太阳时修正约 +16 分钟,落进 02:00 跳过段
    dt, tz, lon, lat, offset = "2021-03-14T01:50:00", "America/New_York", -70.0, 40.7, -5 * 3600
    def ctx(off):
        req = _req(birth_datetime=datetime.fromisoformat(dt), timezone=tz,
                   longitude=lon, latitude=lat, utc_offset_seconds=off)
        return ca.compat_context(req_a=req, req_b=req, context="general",
                                 name_a="你", name_b="小丽")[0]

    plain, pinned = ctx(None), ctx(offset)
    assert pinned["birth_a"] == plain["birth_a"]
    assert pinned["birth_b"] == plain["birth_b"]


async def test_compat_mode_b_respects_request_offset():
    from app.main import app

    given = 9 * 3600
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as ac:
        with_offset = await ac.post(
            "/api/bazi/compatibility", json=_compat_body({**B_BIRTH, "utc_offset_seconds": given}))
        without = await ac.post("/api/bazi/compatibility", json=_compat_body(dict(B_BIRTH)))
    assert with_offset.status_code == 200, with_offset.text
    assert without.status_code == 200, without.text

    b_chart = with_offset.json()["person_b_chart"]
    assert b_chart["utc_offset_seconds"] == given
    # B 盘就是「同一出生信息 + 该偏移」单独排盘的结果
    standalone = ca.compute_chart(_req(**{**B_BIRTH, "utc_offset_seconds": given}))
    assert b_chart["content_hash"] == standalone["content_hash"]
    assert b_chart["pillars"] == standalone["pillars"]
    assert b_chart["content_hash"] != without.json()["person_b_chart"]["content_hash"]


# ---------- 7. 解读 / 翻译 / 问事:偏移必填(TASK-32.9);首次排盘保持可选 ----------

_NO_OFFSET = {k: v for k, v in BIRTH_A.items() if k != "utc_offset_seconds"}
_HASH_A = ca.compute_chart(_req())["content_hash"]


def _assert_422_names_offset(resp: httpx.Response) -> None:
    assert resp.status_code == 422, (resp.status_code, resp.text)
    assert "utc_offset_seconds" in resp.text, resp.text


async def test_first_time_calculation_still_accepts_birth_without_offset():
    """首次排盘没有偏移可带:/api/bazi/calculate 保持可选(合盘 person_b 同理,见模式 B 用例)。"""
    resp = await _calculate(_NO_OFFSET)
    assert resp.status_code == 200, resp.text
    assert resp.json()["content_hash"] == _HASH_A


async def test_interpret_requires_offset_on_birth(interpret_client, mock_ai_client):
    body = {"content_hash": _HASH_A, "module": "m0_structure",
            "birth": _NO_OFFSET, "target_date": None}
    _assert_422_names_offset(await _post("/api/interpret", body))
    assert mock_ai_client.call_count == 0
    # 带上偏移就不再卡在 schema:请求走到了 AI(之后的状态码取决于 mock 回什么,不在此锁)
    ok = await interpret_client.post("/api/interpret", json={**body, "birth": BIRTH_A})
    assert ok.status_code != 422, ok.text
    assert mock_ai_client.call_count == 1


async def test_interpret_requires_offset_on_birth_b():
    """birth 带了偏移、birth_b 没带(模式 B 的 B_BIRTH 本就不带):同样 422,点名 birth_b。"""
    body = {"content_hash": "x" * 64, "module": "compatibility_free",
            "birth": BIRTH_A, "birth_b": B_BIRTH, "compat_context": "general",
            "target_date": None}
    resp = await _post("/api/interpret", body)
    _assert_422_names_offset(resp)
    assert "birth_b" in resp.text, resp.text


async def test_translate_requires_offset():
    """翻译请求与解读同一校验。"""
    body = {"content_hash": _HASH_A, "module": "m0_structure", "birth": _NO_OFFSET,
            "target_date": None, "user_local_id": "u1", "source_language": "zh",
            "source_prompt_version": 1, "source_interpretation": "原文"}
    _assert_422_names_offset(await _post("/api/interpret/translate", body))


async def test_daily_ask_requires_offset():
    body = {"content_hash": _HASH_A, "birth": _NO_OFFSET, "target_date": "2026-12-14",
            "user_local_id": "u1", "question": "今天适合谈合作吗",
            "daily_interpretation": "今日解读正文"}
    _assert_422_names_offset(await _post("/api/bazi/daily-ask", body))
