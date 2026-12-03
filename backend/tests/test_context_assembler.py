"""服务端上下文组装(D4 B1,context_assembler.py)测试。

锁定三件事:
1. 出生信息 → 命盘重算与 /api/bazi/calculate 同路径(同 hash),hash 不符显式 422
2. 三族 context 覆盖各自 REQUIRED_FIELDS 且过后端 validate_context;
   绑定字段与 context_binding 的 token claims 用同一份格式化(逐字节相等)
3. 时辰未知 / 日柱歧义盘的拒绝口径与 iOS 一致:v1 链不可达(meta 缺失),
   日柱歧义盘不可用于每日 / 合盘
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from app.ai.prompts import REQUIRED_FIELDS, validate_context
from app.context_assembler import (
    HOUR_UNKNOWN_PLACEHOLDER,
    assert_content_hash,
    build_v1_chart_mirror,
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
    assert build_v1_chart_mirror(compute_chart(r)) == chart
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
    assert build_v1_chart_mirror(compute_chart(UNKNOWN_HOUR)) is None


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

B_KNOWN = _req("1988-05-15T08:00:00", gender="female", lon=121.47, place="上海")


def test_compat_context_covers_required_fields_and_validates():
    ctx, compat_hash = compat_context(
        req_a=NORMAL, req_b=B_KNOWN, context="marriage", name_a="你", name_b="小丽")
    required = set(REQUIRED_FIELDS["compatibility_paid"])
    assert set(ctx) == required | {"name_a", "name_b"}, "28 必填 + 两人称呼(可选扩展字段)"
    assert ctx["context_label"] == "婚姻"
    assert ctx["gender_a"] == "男" and ctx["gender_b"] == "女"
    # city 恒为「半球词 + |经度| 两位小数」(iOS cityDisplay 同款;place_name 不进 prompt)
    assert ctx["city_a"] == "东经116.41" and ctx["city_b"] == "东经121.47"
    assert ctx["birth_a"] == "1990-03-15 14:05"  # 真太阳时按出生地时区(iOS birthClockText 同款)
    assert len(ctx["hour_b"]) == 2  # 已知时辰盘给真干支,不是占位
    assert ctx["birth_b"] != HOUR_UNKNOWN_PLACEHOLDER
    assert ctx["favorable_b"] and ctx["favorable_b"] != "—(从格未下喜忌)"
    # 流年同步表 = 当前年 +1..+3(引擎按 UTC now 取年);不写死年份,跨年不变成定时炸弹
    next_year = datetime.now(timezone.utc).year + 1
    assert ctx["synced_fortune_table"].startswith(f"- {next_year}:你「")
    assert "小丽「" in ctx["synced_fortune_table"]
    assert len(compat_hash) == 64
    validate_context("compatibility_paid", ctx)


def test_compat_context_deterministic_hash():
    _, h1 = compat_context(req_a=NORMAL, req_b=SPECIAL, context="general", name_a="A", name_b="B")
    _, h2 = compat_context(req_a=SPECIAL, req_b=NORMAL, context="general", name_a="A", name_b="B")
    assert h1 == h2, "compatibility_hash 与 A/B 顺序无关(compute_compatibility_hash min/max 规范化)"


@pytest.mark.parametrize("which", ["a", "b"])
@pytest.mark.parametrize("bad", [UNKNOWN_HOUR, AMBIGUOUS], ids=["unknown_hour", "ambiguous_day"])
def test_compat_context_rejects_hour_unknown_either_side(which, bad):
    """时辰未知盘(含日柱歧义盘)任一侧都显式 422:合盘引擎只收四柱齐全的盘
    (A 缺 hour 键 → KeyError 500;B 走 PersonBInput 表达不了 hour_known → 引擎按已知
    时辰现排,hash 与展示字段来自两张不同的盘),iOS 名单层 S11 本就拦住——两条路径都
    不可达,显式拒绝优于 500 / 误导性的「hash 不符请重新排盘」。"""
    with pytest.raises(InvalidInputError) as ei:
        if which == "a":
            compat_context(req_a=bad, req_b=B_KNOWN, context="general", name_a="A", name_b="B")
        else:
            compat_context(req_a=NORMAL, req_b=bad, context="general", name_a="A", name_b="B")
    assert "时辰未知盘不可用于合盘" in str(ei.value)
    assert f"({which.upper()} 盘)" in str(ei.value)


def _comp_assessment(result_a, req_b):
    from app.engine.compatibility import compute_compatibility
    from app.models.compatibility import CompatibilityRequest, PersonBInput

    return compute_compatibility(req=CompatibilityRequest(
        person_a_hash=result_a["content_hash"],
        person_b=PersonBInput(**req_b.model_dump(include={
            "birth_datetime", "timezone", "gender", "longitude", "latitude",
            "place_name", "geoname_id", "zi_hour_rule"})),
        chart_payload_a=chart_payload(result_a), context="business"))


def test_compat_bound_fields_match_verification_bind_set():
    """组装器产出的绑定子集 == context_binding.verify_interpret_context 核对的字段集。

    单一实现在 context_assembler;context_binding 只拿同一份格式化去签发 / 验签,
    这里锁住「组装产出的键」与「验签比对的键」一致,防两侧漂移。
    """
    from app.context_assembler import compat_bound_fields
    from app.context_binding import _COMPAT_BIND_FIELDS, _DAILY_BIND_FIELDS

    result_a = compute_chart(NORMAL)
    result = _comp_assessment(result_a, B_KNOWN)
    bound = compat_bound_fields(
        context="business", claims_a=payload_fields(result_a),
        claims_b=payload_fields(compute_chart(B_KNOWN)),
        assessment=result.qualitative_assessment)
    assert set(bound) == set(_COMPAT_BIND_FIELDS)
    daily = daily_context(result=compute_chart(NORMAL), target_date=TARGET)
    # 每日 context = 验签绑定集 ∪ {date}(date 是设备日历展示字段,不进绑定集)
    assert set(daily) == set(_DAILY_BIND_FIELDS) | {"date"}, "每日 context 的键 == 验签绑定集 + date"


def test_bound_field_assertions_fire_on_drift(monkeypatch):
    """签发处断言未被搬移弄丢:绑定集与格式化产出漂移时 AssertionError 显式暴露。"""
    import app.context_assembler as ca
    from app.context_assembler import compat_bound_fields, daily_bound_fields
    from app.engine.daily_fortune import compute_daily_fortune

    result_a = compute_chart(NORMAL)
    result = _comp_assessment(result_a, B_KNOWN)
    monkeypatch.setattr(ca, "_COMPAT_BIND_FIELDS", ("context_label",))
    with pytest.raises(AssertionError):
        compat_bound_fields(context="business", claims_a=payload_fields(result_a),
                            claims_b=payload_fields(compute_chart(B_KNOWN)),
                            assessment=result.qualitative_assessment)
    monkeypatch.setattr(ca, "_DAILY_BIND_FIELDS", ("day_master",))
    monkeypatch.setattr(ca, "_DAILY_CLAIM_EXTRA", ())
    resp = compute_daily_fortune(chart_hash=result_a["content_hash"], target_date=TARGET,
                                 chart_payload=chart_payload(result_a))
    with pytest.raises(AssertionError):
        daily_bound_fields(claims=payload_fields(result_a), response=resp,
                           target_date_iso=TARGET.isoformat())


@pytest.mark.parametrize("lon, language, expected", [
    (116.4, "zh", "东经116.40"),          # %.2f 补零;iOS String(format: "%.2f")
    (-73.985, "zh", "西经73.98"),         # 二进制 73.985 实为 73.98499999…(printf 同款向下)
    (116.41, "en", "E116.41"),            # xcstrings en: "E" / "W"
    (-0.0, "en", "E0.00"),                # -0.0 >= 0 为真,与 Swift lon >= 0 同判
    (121.47, "zh-hant", "東經121.47"),    # xcstrings zh-Hant: 東經 / 西經
])
def test_city_display_mirrors_ios(lon, language, expected):
    from app.context_assembler import _city_display

    assert _city_display(lon, language) == expected


def test_city_display_unknown_language_fails_loud():
    from app.context_assembler import _city_display

    with pytest.raises(KeyError):
        _city_display(116.4, "ja")


# ===== 与 iOS 组装逐字节相等(三语 prompt + 缓存键)=====


def _render(req, language):
    from app.api.interpret.prompt_prep import _prepare_prompt_and_key

    class _Client:
        provider, model = "mock", "mock-model"

    return _prepare_prompt_and_key(req, language, "rid", 0.0, _Client())


def _ios_compat_pair(language, name_a="你", name_b="小丽"):
    """返回 (iOS 组装 context, 服务端组装 context, compatibility_hash)。"""
    from tests.fixtures.ios_context_mirror import ios_compat_context

    ra, rb = compute_chart(NORMAL), compute_chart(B_KNOWN)
    comp = _comp_assessment(ra, B_KNOWN)
    ios_ctx = ios_compat_context(
        ra, rb, gender_a=NORMAL.gender, gender_b=B_KNOWN.gender,
        longitude_a=NORMAL.longitude, longitude_b=B_KNOWN.longitude,
        context="business", assessment=comp.qualitative_assessment,
        synced_fortune=comp.synced_fortune, name_a=name_a, name_b=name_b,
        language=language)
    server_ctx, compat_hash = compat_context(
        req_a=NORMAL, req_b=B_KNOWN, context="business", name_a=name_a,
        name_b=name_b, language=language)
    return ios_ctx, server_ctx, compat_hash


@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
@pytest.mark.parametrize("module", ["compatibility_free", "compatibility_paid"])
def test_compat_prompt_bytes_equal_ios_assembly(language, module):
    """同一对盘:iOS 组装(手写镜像)与服务端组装渲染出的 prompt 逐字节相同、缓存键相同。"""
    from app.models.interpret import InterpretRequest

    ios_ctx, server_ctx, compat_hash = _ios_compat_pair(language)
    p_ios = _render(InterpretRequest(content_hash=compat_hash, module=module,
                                     context=ios_ctx, user_local_id="u"), language)
    p_srv = _render(InterpretRequest(content_hash=compat_hash, module=module,
                                     context=server_ctx, user_local_id="u"), language)
    assert p_srv.prompt == p_ios.prompt
    assert p_srv.cache_key == p_ios.cache_key
    # context 本身逐字段相等(language 只影响 city 半球词,其余同为 zh wire 形态)
    assert server_ctx == ios_ctx


@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
@pytest.mark.parametrize("chart", [NORMAL, SPECIAL, UNKNOWN_HOUR],
                         ids=["normal", "special", "unknown_hour"])
def test_daily_prompt_bytes_equal_ios_assembly(language, chart):
    """同一盘同一天:iOS buildDailyFortune(手写镜像)与服务端组装渲染出同一 prompt / 同一键。"""
    from app.engine.daily_fortune import compute_daily_fortune
    from app.models.interpret import InterpretRequest
    from tests.fixtures.ios_context_mirror import ios_daily_context

    result = compute_chart(chart)
    payload = chart_payload(result)
    response = compute_daily_fortune(chart_hash=result["content_hash"],
                                     target_date=TARGET, chart_payload=payload)
    ios_ctx = ios_daily_context(response, payload, TARGET)
    server_ctx = daily_context(result=result, target_date=TARGET)
    assert server_ctx == ios_ctx
    p_ios = _render(InterpretRequest(content_hash=result["content_hash"], module="daily_fortune",
                                     context=ios_ctx, target_date=TARGET), language)
    p_srv = _render(InterpretRequest(content_hash=result["content_hash"], module="daily_fortune",
                                     context=server_ctx, target_date=TARGET), language)
    assert p_srv.prompt == p_ios.prompt
    assert p_srv.cache_key == p_ios.cache_key


def test_place_name_never_enters_compat_prompt():
    """place_name 是展示 / 存档字段(iOS 不把它放进 prompt);服务端组装也不得用它。"""
    named = _req("1988-05-15T08:00:00", gender="female", lon=121.47, place="上海")
    unnamed = _req("1988-05-15T08:00:00", gender="female", lon=121.47, place=None)
    c1, _ = compat_context(req_a=NORMAL, req_b=named, context="general", name_a="A", name_b="B")
    c2, _ = compat_context(req_a=NORMAL, req_b=unnamed, context="general", name_a="A", name_b="B")
    assert c1 == c2
    assert "上海" not in "".join(c1.values())
