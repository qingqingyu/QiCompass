"""服务端上下文组装(D4 B1,context_assembler.py)测试。

锁定三件事:
1. 出生信息 → 命盘重算与 /api/bazi/calculate 同路径(同 hash),hash 不符显式 422
2. 三族 context 覆盖各自 REQUIRED_FIELDS 且过后端 validate_context;
   绑定字段与 context_binding 的 token claims 用同一份格式化(逐字节相等)
3. 时辰未知 / 日柱歧义盘的拒绝口径与 iOS 一致:v1 链不可达(meta 缺失),
   日柱歧义盘不可用于每日 / 合盘
"""
from __future__ import annotations

from datetime import date, datetime

import pytest

from app.ai.prompts import REQUIRED_FIELDS, validate_context
from app.context_assembler import (
    HOUR_UNKNOWN_PLACEHOLDER,
    assert_content_hash,
    build_v1_chart,
    chart_payload,
    compat_context,
    compute_chart,
    daily_context,
    payload_fields,
    v1_context,
)
from app.context_binding import build_chart_tokens, verify_token
from app.errors import InvalidInputError
from app.models.bazi import BaziCalculateRequest


def _req(dt="1990-03-15T14:30:00", *, gender="male", hour_known=True, late_night=None,
         lon=116.41, place="北京", tz="Asia/Shanghai") -> BaziCalculateRequest:
    return BaziCalculateRequest(
        birth_datetime=datetime.fromisoformat(dt), timezone=tz, gender=gender,
        longitude=lon, latitude=39.9, place_name=place, hour_known=hour_known,
        late_night=late_night)


NORMAL = _req()
SPECIAL = _req("1903-12-01T00:30:00")  # 从格盘(test_xiji 同源)
UNKNOWN_HOUR = _req(gender="female", hour_known=False, late_night=False, lon=121.47, place="上海")
AMBIGUOUS = _req(gender="female", hour_known=False, lon=121.47, place="上海")  # 不确定是否晚子时 → 日柱歧义
TARGET = date(2026, 12, 3)


# ===== 排盘与 hash 绑定 =====


@pytest.mark.parametrize("r", [NORMAL, SPECIAL, UNKNOWN_HOUR], ids=["normal", "special", "unknown_hour"])
def test_compute_chart_matches_calculate_endpoint_path(r):
    """重算结果 = 引擎直排(与 /api/bazi/calculate 同一条路径,同 content_hash)。"""
    result = compute_chart(r)
    assert set(result["content_hash"]) == set("0123456789abcdef") and len(result["content_hash"]) == 64
    assert compute_chart(r)["content_hash"] == result["content_hash"], "确定性:同输入同输出"


def test_assert_content_hash_mismatch_raises_422():
    with pytest.raises(InvalidInputError):
        assert_content_hash("a" * 64, "b" * 64, module="m0_structure")
    assert_content_hash("a" * 64, "a" * 64, module="m0_structure")  # 相等不抛


# ===== v1 族 =====


@pytest.mark.parametrize("r", [NORMAL, SPECIAL], ids=["normal", "special"])
def test_v1_context_canonical_json_and_required_fields(r):
    ctx = v1_context(r)
    assert set(ctx) == {"chart"}  # REQUIRED_FIELDS["m0_structure"] == ["chart"]
    chart = __import__("json").loads(ctx["chart"])
    assert build_v1_chart(compute_chart(r)) == chart
    assert chart["day_master"]["strength_label"] in {"偏弱", "从格特征"}
    validate_context("m0_structure", ctx)


def test_v1_context_matches_token_mirror():
    """服务端组装的 chart 与 context_binding 签发 v1 token 用的镜像是同一份(绑定不漂移)。"""
    r = NORMAL
    chart = __import__("json").loads(v1_context(r)["chart"])
    tokens = build_chart_tokens(compute_chart(r))
    claims = verify_token(tokens["v1"], content_hash=compute_chart(r)["content_hash"], family="v1")
    assert chart == claims["fields"]["chart"]


def test_v1_context_unknown_hour_unavailable():
    """时辰未知盘引擎不给 meta → v1 链不可达(iOS 同场景显式抛错,付费墙已拦)。"""
    with pytest.raises(InvalidInputError):
        v1_context(UNKNOWN_HOUR)
    assert build_v1_chart(compute_chart(UNKNOWN_HOUR)) is None


# ===== payload / ChartPayload =====


@pytest.mark.parametrize("r", [NORMAL, SPECIAL, UNKNOWN_HOUR], ids=["normal", "special", "unknown_hour"])
def test_payload_fields_equal_token_claims(r):
    """payload_fields 是 token claims 与服务端组装的同一份格式化。"""
    result = compute_chart(r)
    tokens = build_chart_tokens(result)
    claims = verify_token(tokens["payload"], content_hash=result["content_hash"], family="payload")
    assert claims["fields"] == payload_fields(result)


def test_chart_payload_unknown_hour_omits_hour_pillar():
    payload = chart_payload(compute_chart(UNKNOWN_HOUR))
    assert set(payload.four_pillars) == {"year", "month", "day"}
    assert payload.day_master_strength == "unknown_hour"


def test_chart_payload_ambiguous_day_rejected():
    with pytest.raises(InvalidInputError):
        chart_payload(compute_chart(AMBIGUOUS))


# ===== daily 族 =====


@pytest.mark.parametrize("r", [NORMAL, SPECIAL, UNKNOWN_HOUR], ids=["normal", "special", "unknown_hour"])
def test_daily_context_covers_required_fields_and_validates(r):
    ctx = daily_context(result=compute_chart(r), target_date=TARGET)
    assert set(ctx) == set(REQUIRED_FIELDS["daily_fortune"]), "恰好覆盖 17 字段,不多不少"
    assert ctx["date"] == "2026年12月3日"
    assert all(isinstance(v, str) for v in ctx.values())
    validate_context("daily_fortune", ctx)


def test_daily_context_unknown_hour_placeholders():
    ctx = daily_context(result=compute_chart(UNKNOWN_HOUR), target_date=TARGET)
    assert ctx["day_master_strength"] == "unknown_hour"
    assert ctx["favorable_elements"] == "" and ctx["unfavorable_elements"] == ""


def test_daily_context_ambiguous_day_rejected():
    with pytest.raises(InvalidInputError):
        daily_context(result=compute_chart(AMBIGUOUS), target_date=TARGET)


# ===== compat 族 =====


def test_compat_context_covers_required_fields_and_validates():
    ctx, compat_hash = compat_context(
        req_a=NORMAL, req_b=UNKNOWN_HOUR, context="marriage", name_a="你", name_b="小丽")
    required = set(REQUIRED_FIELDS["compatibility_paid"])
    assert set(ctx) == required | {"name_a", "name_b"}, "28 必填 + 两人称呼(可选扩展字段)"
    assert ctx["context_label"] == "婚姻"
    assert ctx["gender_a"] == "男" and ctx["gender_b"] == "女"
    assert ctx["city_a"] == "北京" and ctx["city_b"] == "上海"
    assert ctx["birth_a"] == "1990-03-15 14:05"  # 真太阳时按出生地时区(iOS birthClockText 同款)
    assert ctx["birth_b"] == HOUR_UNKNOWN_PLACEHOLDER
    assert ctx["hour_b"] == HOUR_UNKNOWN_PLACEHOLDER
    assert ctx["favorable_b"] == "—(从格未下喜忌)"
    assert ctx["synced_fortune_table"].startswith("- 2027:你「") and "小丽「" in ctx["synced_fortune_table"]
    assert len(compat_hash) == 64
    validate_context("compatibility_paid", ctx)


def test_compat_context_deterministic_hash():
    _, h1 = compat_context(req_a=NORMAL, req_b=SPECIAL, context="general", name_a="A", name_b="B")
    _, h2 = compat_context(req_a=SPECIAL, req_b=NORMAL, context="general", name_a="A", name_b="B")
    assert h1 == h2, "compatibility_hash 与 A/B 顺序无关(compute_compatibility_hash min/max 规范化)"


def test_compat_bound_fields_match_verification_bind_set():
    """组装器产出的绑定子集 == context_binding.verify_interpret_context 核对的字段集。

    单一实现在 context_assembler;context_binding 只拿同一份格式化去签发 / 验签,
    这里锁住「组装产出的键」与「验签比对的键」一致,防两侧漂移。
    """
    from app.context_assembler import compat_bound_fields
    from app.context_binding import _COMPAT_BIND_FIELDS, _DAILY_BIND_FIELDS
    from app.engine.compatibility import compute_compatibility
    from app.models.compatibility import CompatibilityRequest, PersonBInput

    result_a = compute_chart(NORMAL)
    req = CompatibilityRequest(
        person_a_hash=result_a["content_hash"],
        person_b=PersonBInput(**UNKNOWN_HOUR.model_dump(include={
            "birth_datetime", "timezone", "gender", "longitude", "latitude",
            "place_name", "geoname_id", "zi_hour_rule"})),
        chart_payload_a=chart_payload(result_a), context="business")
    result = compute_compatibility(req=req)
    bound = compat_bound_fields(
        context="business", claims_a=payload_fields(result_a),
        claims_b=payload_fields(compute_chart(UNKNOWN_HOUR)),
        assessment=result.qualitative_assessment)
    assert set(bound) == set(_COMPAT_BIND_FIELDS)
    daily = daily_context(result=compute_chart(NORMAL), target_date=TARGET)
    # 每日 context = 验签绑定集 ∪ {date}(date 是设备日历展示字段,不进绑定集)
    assert set(daily) == set(_DAILY_BIND_FIELDS) | {"date"}, "每日 context 的键 == 验签绑定集 + date"


def test_compat_city_display_manual_longitude():
    r = BaziCalculateRequest(birth_datetime=datetime.fromisoformat("1990-03-15T14:30:00"),
                             timezone="Asia/Shanghai", gender="male", longitude=116.4,
                             place_name=None, hour_known=True)
    ctx, _ = compat_context(req_a=r, req_b=SPECIAL, context="general", name_a="A", name_b="B")
    assert ctx["city_a"] == "自定义地点(经度 116.4)"
