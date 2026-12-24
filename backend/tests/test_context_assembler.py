"""服务端上下文组装(D4 B1,context_assembler.py)测试。

锁定三件事:
1. 出生信息 → 命盘重算与 /api/bazi/calculate 同路径(同 hash),hash 不符显式 422
2. 三族 context 覆盖各自 REQUIRED_FIELDS 且过后端 validate_context;
   合盘 / 每日 prompt 与固定快照逐字节相等(D6:prompt_snapshots/ 为唯一字节锚)
3. 时辰未知 / 日柱歧义盘的拒绝口径:v1 链不可达(meta 缺失),
   日柱歧义盘不可用于每日 / 合盘
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from pathlib import Path

import pytest

from app.ai.prompts import REQUIRED_FIELDS, validate_context
from app.context_assembler import (
    HOUR_UNKNOWN_PLACEHOLDER,
    assert_content_hash,
    chart_payload,
    chapter_chart_context,
    chapter_context,
    compat_context,
    compute_chart,
    daily_context,
)
from app.core.tz_resolution import resolve_wall_time
from app.errors import InvalidInputError
from app.models.bazi import BaziCalculateRequest


def _req(dt="1990-03-15T14:30:00", *, gender="male", hour_known=True, late_night=None,
         lon=116.41, place="北京", tz="Asia/Shanghai") -> BaziCalculateRequest:
    return BaziCalculateRequest(
        birth_datetime=datetime.fromisoformat(dt), timezone=tz, gender=gender,
        longitude=lon, latitude=39.9, place_name=place, hour_known=hour_known,
        late_night=late_night)


def _with_offset(chart: BaziCalculateRequest) -> BaziCalculateRequest:
    """解读类请求的偏移必填(TASK-32.9):带服务端按出生地时区解析出的值(与排盘结果一致)。"""
    offset = resolve_wall_time(chart.birth_datetime, chart.timezone).utc_offset_seconds
    return chart.model_copy(update={"utc_offset_seconds": offset})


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
    # 64 位小写十六进制:只断言字符集与长度。sha256 的输出不保证 16 个数字符都出现
    # ——hash v2 换值后普通盘的 hash 恰好不含 "0",旧断言
    # set(...) == set("0123456789abcdef") 是个与结论无关的巧合,换 hash 就红
    assert re.fullmatch(r"[0-9a-f]{64}", result["content_hash"])
    assert compute_chart(r)["content_hash"] == result["content_hash"], "确定性:同输入同输出"


def test_assert_content_hash_mismatch_raises_422():
    with pytest.raises(InvalidInputError):
        assert_content_hash("a" * 64, "b" * 64, module="m0_structure")
    assert_content_hash("a" * 64, "a" * 64, module="m0_structure")  # 相等不抛


# ===== v1 族 =====


@pytest.mark.parametrize("r", [NORMAL, SPECIAL], ids=["normal", "special"])
def test_chapter_context_canonical_json_and_required_fields(r):
    ctx = chapter_context(r)
    assert set(ctx) == {"chart"}  # REQUIRED_FIELDS["m0_structure"] == ["chart"]
    chart = __import__("json").loads(ctx["chart"])
    # D6:章节命盘 JSON 只剩 build_v1_chart 一个生成函数(chapter_chart_json 直出)
    from app.engine.chart_builder import build_v1_chart

    assert chart == build_v1_chart(compute_chart(r))
    assert chart["day_master"]["strength_label"] in {"偏弱", "从格特征"}
    validate_context("m0_structure", ctx)


def test_v1_context_unknown_hour_unavailable():
    """时辰未知盘引擎不给 meta → 章节链不可达(付费墙已拦;D6 起由
    chapter_chart_json 显式 422,不再是镜像返回 None)。"""
    with pytest.raises(InvalidInputError):
        chapter_context(UNKNOWN_HOUR)


def test_chapter_chart_unknown_strength_enum_rejected():
    """未知 strength 枚举 = 代码 bug:显式 422(旧镜像同口径返回 None → 422),
    不放给 build_v1_chart 变 ValueError 500。"""
    result = compute_chart(NORMAL)
    result["day_master_strength"] = "bogus_enum"
    with pytest.raises(InvalidInputError):
        chapter_chart_context(result)


# ===== payload / ChartPayload =====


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
    # 未来三年 = 当前年 +1..+3(引擎按 UTC now 取年);不写死年份,跨年不变成定时炸弹
    next_year = datetime.now(timezone.utc).year + 1
    lines = ctx["synced_fortune_table"].splitlines()
    assert [ln[:7] for ln in lines] == [f"- {next_year + i}年" for i in range(3)]
    assert len(compat_hash) == 64
    validate_context("compatibility_paid", ctx)


@pytest.mark.parametrize("language, good, hard, unclear", [
    ("zh", "{n}顺", "{n}费力", "{n}看不出顺不顺"),
    ("zh-hant", "{n}順", "{n}費力", "{n}看不出順不順"),
    ("en", "an easier year for {n}", "a harder year for {n}", "no clear sign for {n}"),
])
def test_compat_years_say_who_has_it_easier(language, good, hard, unclear):
    """未来三年直接写明谁顺谁费力,且与引擎的同步标签逐年一致;不带大运流年干支。

    原先只给「运势分化」,模型只能猜是谁顺(合盘 v9)。
    """
    from app.engine.compatibility import _is_favorable_for, _sync_label
    from app.engine.pillars import year_pillar_ganzhi

    ctx, _ = compat_context(req_a=NORMAL, req_b=SPECIAL, context="general",
                            name_a="你", name_b="小丽", language=language)
    fav = [compute_chart(r)["favorable_elements"] for r in (NORMAL, SPECIAL)]
    assert fav[0] and not fav[1], "用例前提:SPECIAL 是从格盘,无喜忌"
    first = datetime.now(timezone.utc).year + 1
    lines = ctx["synced_fortune_table"].splitlines()
    assert len(lines) == 3
    for year, text in zip(range(first, first + 3), lines, strict=True):
        ok = _is_favorable_for(year_pillar_ganzhi(year), fav[0])
        assert (good if ok else hard).replace("{n}", "你") in text
        assert unclear.replace("{n}", "小丽") in text
        assert _sync_label(*fav, year_pillar_ganzhi(year)) == "难以定性"
        assert not set(text) & set("甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥")


def test_compat_years_split_verdict_names_the_right_person():
    """「运势分化」的年份:顺的是喜用里有该年五行的那个人,不是另一个。"""
    from app.context_assembler import _format_synced_fortune
    from app.models.compatibility import SyncedFortune

    # 2028 戊申 = 土 / 金
    items = [SyncedFortune(year=2028, person_a="甲子运 戊申年",
                           person_b="乙丑运 戊申年", sync="运势分化")]
    kw = {"name_a": "你", "name_b": "小{name}丽", "language": "zh"}
    assert _format_synced_fortune(
        items, favorable_a=["木"], favorable_b=["金"], **kw
    ) == "- 2028年：你费力，小{name}丽顺", "称呼里带花括号也原样保留"
    assert _format_synced_fortune(
        items, favorable_a=["土"], favorable_b=["水"], **kw
    ) == "- 2028年：你顺，小{name}丽费力"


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


async def _resolve(req, language):
    """走真实组装路径(compat / daily 族不读缓存,cache 传 None)。"""
    from app.api.interpret.server_context import resolve_server_context

    return await resolve_server_context(req, language, None)


# ===== 与固定快照逐字节相等(D6:唯一字节锚 = tests/fixtures/prompt_snapshots/)=====

# 合盘 prompt 含流年同步表(引擎按 UTC now 取 now.year+1..+3),随真实时钟跨年变化;
# 每日 prompt 实测不随 now 变。两组测试统一固定 now(排盘引擎 BaziEngine 与合盘引擎的
# datetime.now),快照按同一 now 生成:合盘快照用 tools/regen_prompt_snapshots.py(与
# _pin_now 共用同一份钉法;最近一次重生成 = 2026-12-21 去 AI 味 v7,只动模板文字行),
# 每日快照沿用 TASK-32.1 改动前与旧 iOS 组装逐字节一致的口径(镜像 D6 起删除)。
_FIXED_NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


def _pin_now(mp) -> None:
    """把排盘引擎与合盘引擎的 now 钉在 _FIXED_NOW。

    mp = pytest 的 MonkeyPatch(fixture 的 monkeypatch,或 tools/regen_prompt_snapshots.py 里的
    MonkeyPatch.context()),离开作用域自动还原。fixture 与生成脚本共用这一份钉法,快照才可复现。
    """
    import app.context_assembler as ca
    import app.engine.bazi_engine as be_mod
    import app.engine.compatibility as comp_mod

    real = be_mod.BaziEngine

    class _PinnedEngine:
        def __init__(self, *args, **kwargs):
            self._e = real(now=_FIXED_NOW)

        def calculate(self, **kwargs):
            return self._e.calculate(**kwargs)

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return _FIXED_NOW if tz is None else _FIXED_NOW.astimezone(tz)

    mp.setattr(ca, "BaziEngine", _PinnedEngine)
    mp.setattr(comp_mod, "datetime", _FixedDatetime)


@pytest.fixture
def _pinned_now(monkeypatch):
    _pin_now(monkeypatch)
    yield


def _snapshot(name: str) -> str:
    p = Path(__file__).parent / "fixtures" / "prompt_snapshots" / name
    # 缺失 = 仓库不完整,先 git checkout 找回;只有合盘快照有重生成脚本(每日快照不在脚本范围),
    # 提示按前缀给,免得 daily_* 缺失时把人引去跑一个不会生成它的脚本
    regen_hint = (";有意改动后重生成:python3 tools/regen_prompt_snapshots.py"
                  if name.startswith("compat_") else "")
    assert p.exists(), f"prompt 快照缺失: {p.name}{regen_hint}"
    return p.read_text(encoding="utf-8")


def _compat_request():
    from app.models.interpret import InterpretRequest

    ra, rb = compute_chart(NORMAL), compute_chart(B_KNOWN)
    comp = _comp_assessment(ra, B_KNOWN)
    return InterpretRequest(
        content_hash=comp.compatibility_hash, module="compatibility_free",
        birth=_with_offset(NORMAL), birth_b=_with_offset(B_KNOWN), compat_context="business",
        name_a="你", name_b="小丽", user_local_id="u")


@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
@pytest.mark.parametrize("module", ["compatibility_free", "compatibility_paid"])
async def test_compat_prompt_bytes_equal_snapshot(language, module, _pinned_now):
    """服务端组装渲染出的合盘 prompt 与固定快照逐字节相同。

    D6 起快照是合盘 prompt 的唯一字节锚(原 iOS 手写镜像已删):首次 = TASK-32.1 改动前与
    旧 iOS 组装逐字节一致的口径在固定 now 下生成;之后每次改合盘模板,用
    tools/regen_prompt_snapshots.py 在同一 now 下重生成,并核对 diff 只有模板文字行
    (命盘数据 / 定性评估 / 流年同步表逐字节不变)。"""
    resolved = await _resolve(
        _compat_request().model_copy(update={"module": module}), language)
    p_srv = _render(resolved, language)
    assert p_srv.prompt == _snapshot(f"compat_{language}_{module}.txt")


@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
@pytest.mark.parametrize("chart", [NORMAL, SPECIAL, UNKNOWN_HOUR],
                         ids=["normal", "special", "unknown_hour"])
async def test_daily_prompt_bytes_equal_snapshot(language, chart, _pinned_now):
    """同一盘同一天:服务端组装渲染出的每日 prompt 与固定快照逐字节相同(同上)。"""
    from app.engine.daily_fortune import compute_daily_fortune
    from app.models.interpret import InterpretRequest

    result = compute_chart(chart)
    payload = chart_payload(result)
    response = compute_daily_fortune(chart_hash=result["content_hash"],
                                     target_date=TARGET, chart_payload=payload)
    resolved = await _resolve(InterpretRequest(
        content_hash=result["content_hash"], module="daily_fortune",
        birth=_with_offset(chart), target_date=TARGET), language)
    p_srv = _render(resolved, language)
    chart_id = {id(NORMAL): "normal", id(SPECIAL): "special",
                id(UNKNOWN_HOUR): "unknown_hour"}[id(chart)]
    assert p_srv.prompt == _snapshot(f"daily_{language}_{chart_id}.txt")


def test_compat_context_computes_each_chart_once(monkeypatch):
    """合盘组装对 A / B 两盘各排一次(TASK-31.3):B 盘的展示字段取自同一条排盘路径,
    但此前多排了一次没人用的结果(改前 compute_chart 被调 3 次)。compute_compatibility
    内部那次是引擎自己的,不在此计数内。"""
    import app.context_assembler as ca

    calls = []
    real = ca.compute_chart
    monkeypatch.setattr(
        ca, "compute_chart", lambda req: (calls.append(req), real(req))[1])
    context, _ = compat_context(
        req_a=NORMAL, req_b=B_KNOWN, context="general", name_a="A", name_b="B")
    # A、B 各一次,且不是把同一张盘排了两遍
    assert [c.birth_datetime for c in calls] == [NORMAL.birth_datetime, B_KNOWN.birth_datetime]
    assert set(context)  # 组装结果照常产出


def test_place_name_never_enters_compat_prompt():
    """place_name 是展示 / 存档字段(iOS 不把它放进 prompt);服务端组装也不得用它。"""
    named = _req("1988-05-15T08:00:00", gender="female", lon=121.47, place="上海")
    unnamed = _req("1988-05-15T08:00:00", gender="female", lon=121.47, place=None)
    c1, _ = compat_context(req_a=NORMAL, req_b=named, context="general", name_a="A", name_b="B")
    c2, _ = compat_context(req_a=NORMAL, req_b=unnamed, context="general", name_a="A", name_b="B")
    assert c1 == c2
    assert "上海" not in "".join(c1.values())
