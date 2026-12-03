"""服务端上下文组装(D4 B1,docs/服务端上下文与章节链设计决策.md §4 S1)。

客户端不再组装 prompt context:它只发出生信息(+ 合盘两人称呼 / 链提示),服务端确定性地
重算命盘并核对 content_hash——同一出生信息永远同一张盘(ChartSnapshot D1),hash 本身
就是绑定,context token 不再承担上下文完整性的职责。

本模块是**纯计算 + 同步 CPU**(排盘 / 合盘 / 每日引擎都是同步的),不做任何 I/O:
v1 的链字段取自缓存行,由调用方(api/interpret)完成;调用方负责 run_in_threadpool。
隐私:出生信息只在请求体里过一遍,不落库(后端对命盘无状态,daily_fortune 引擎同口径)。

格式化口径单一实现:v1 chart 镜像 / 合盘单盘字段 / 每日字段都在这里;context_binding
的 token claims 取本模块同一份格式化(D4 S4 拆旧路径后 context_binding 整体删除)。
**逐字节对齐的锚是 iOS**(PromptContextBuilder.swift / +Compatibility.swift /
CompatibilityViewModel.cityDisplay):两路同一张盘必须渲染出同一个 prompt(同缓存键,
只烧一次 LLM),改任何格式化都要对 iOS 同名逻辑逐行核对(tests/test_context_assembler.py
用手写 iOS 镜像锁三语 prompt 逐字节相等)。语言维度三分:术语类值产 zh wire 形态,由
engine/term_translations.translate_context 译成目标语言;合盘称呼(name_a / name_b)是
用户输入由客户端传;合盘 city 的半球词在**产地**按语言选词(iOS 组装时就本地化,
translate_context 对 city 不翻译)。
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from .core.tz_resolution import resolve_wall_time
from .engine.bazi_engine import BaziEngine, hour_unknown_placeholder
from .engine.chart_builder import lookup_current_luck_start_age
from .engine.compatibility import compute_compatibility
from .engine.daily_fortune import compute_daily_fortune
from .engine.pillars import EN2ZH, GAN_ELEMENT, ZHI_ELEMENT
from .errors import InvalidInputError
from .models.bazi import BaziCalculateRequest
from .models.compatibility import CompatibilityRequest, Context, PersonBInput
from .models.daily_fortune import ChartPayload

# iOS 端占位字面量(PromptContextBuilder.hourUnknownPlaceholder,时辰未知 / 柱歧义)
HOUR_UNKNOWN_PLACEHOLDER = "时辰未知"
# v1 strength_label(iOS buildV1ChartJSON 同款,含 unknown_hour / 兜底)
_STRENGTH_LABEL = {
    "strong": "偏旺", "weak": "偏弱", "balanced": "中和",
    "special_pattern": "从格特征", "unknown_hour": "时辰未知",
}
_COMPAT_CONTEXT_LABEL = {"general": "通用", "marriage": "婚姻", "business": "事业"}

# 合盘 city 展示的半球词,三语值与 iOS Localizable.xcstrings 同源
# (CompatibilityViewModel.cityDisplay:String(localized: "东经"/"西经") + "%.2f" 经度)。
# 产地本地化:iOS 在组装 context 时就已按语言选词,_translate_compat_context 对
# city_a/b 不翻译(「用户/locale 数据」)——服务端组装照同一口径在产地选词。
_CITY_HEMISPHERE: dict[str, tuple[str, str]] = {
    "zh": ("东经", "西经"),
    "zh-hant": ("東經", "西經"),
    "en": ("E", "W"),
}


# ---------- 排盘:出生信息 → 命盘(与 /api/bazi/calculate 同一条路径) ----------

def compute_chart(req: BaziCalculateRequest) -> dict[str, Any]:
    """按 BaziCalculateRequest 重算命盘,返回 BaziEngine.calculate 的 result dict。

    与 api/bazi.py 共用:钟面 → 绝对时刻(时辰未知先归一到候选区间中点占位)→ 引擎。
    同步 CPU-bound,调用方负责 run_in_threadpool。引擎异常原样上抛。
    """
    effective_wall = (
        req.birth_datetime if req.hour_known
        else hour_unknown_placeholder(req.birth_datetime, req.late_night)
    )
    resolved = resolve_wall_time(effective_wall, req.timezone)
    return BaziEngine().calculate(
        birth=resolved.aware,
        gender=req.gender,
        longitude=req.longitude,
        zi_hour_rule=req.zi_hour_rule,
        dst_flags=resolved.dst_flags,
        birth_timezone=req.timezone,
        hour_known=req.hour_known,
        late_night=req.late_night,
    )


def assert_content_hash(recomputed: str, claimed: str, *, module: str) -> None:
    """重算出的 hash 必须等于请求声明的 content_hash——这是 B1 的绑定本体。

    不等 = 出生信息与 hash 不符(客户端 bug 或篡改)→ 422,不静默改用重算结果。
    """
    if recomputed != claimed:
        raise InvalidInputError(
            f"出生信息重算出的 hash 与 content_hash 不符(module={module});请重新排盘")


# ---------- v1 族:m0-m7 的 chart JSON ----------

def v1_chart_context(result: dict[str, Any]) -> dict[str, str]:
    """v1 模块的 context(只含 chart 字段,canonical JSON);链字段 / 用户输入由调用方按模块补齐。

    result = compute_chart(req)(调用方已排盘并核对 hash,这里不重复排盘)。
    数据缺失盘(时辰未知 / 日柱歧义 / meta 或流年缺失)不可组装 → 422(对齐 iOS 端
    显式抛错,链路本就不可达)。
    """
    chart = build_v1_chart_mirror(result)
    if chart is None:
        raise InvalidInputError(
            "命盘数据不完整,无法组装 v1 上下文(时辰未知盘 / 日柱缺失 / meta 或流年缺失)")
    return {"chart": json.dumps(chart, sort_keys=True, ensure_ascii=False,
                                separators=(",", ":"))}


def v1_context(req: BaziCalculateRequest) -> dict[str, str]:
    """按出生信息排盘并组装 v1 chart context(脚本 / 测试的便捷入口;端点走
    v1_chart_context 复用已排好的盘)。"""
    return v1_chart_context(compute_chart(req))


def _pillar_or_none(pillars: dict, pos: str) -> dict | None:
    p = pillars.get(pos)
    return p if isinstance(p, dict) else None


def build_v1_chart_mirror(result: dict[str, Any]) -> dict | None:
    """镜像 iOS buildV1ChartJSON 的 chart 结构(canonical 比对 / 服务端组装共用)。

    与 engine/chart_builder.build_v1_chart 的差异:后者对时辰未知盘会
    KeyError/TypeError(hour/day 为 None 时直接下标),而 iOS 端对缺失柱
    输出 null、unknown_hour 有专属 label——绑定必须跟 iOS 口径(客户端
    送什么、服务端就锁什么),故此处独立实现容忍版。日柱缺失(歧义盘,
    D5 全拦截,不应进入 v1 链)或 meta/current_year 缺失 → 返回 None
    (不签发 v1 token,对齐 iOS 端显式抛错 = 链路本就不可达)。
    """
    pillars = result["pillars"]
    day = _pillar_or_none(pillars, "day")
    meta = result.get("meta")
    cyp = result.get("current_year_pillar")
    if day is None or not meta or not cyp or len(cyp) != 2:
        return None

    strength = result.get("day_master_strength")
    strength_label = (
        _STRENGTH_LABEL.get(strength) if strength else "未判定"
    )
    if strength_label is None:
        return None  # 未知枚举 = 代码 bug,iOS 端同样显式抛错不进链

    def _split(gz: str) -> dict[str, str]:
        return {"stem": gz[0], "branch": gz[1]}

    luck_pillars = []
    for lp in result.get("luck_pillars") or []:
        if len(lp["gan_zhi"]) != 2:
            return None
        luck_pillars.append({
            "start_age": lp["start_age"],
            **_split(lp["gan_zhi"]),
        })

    clp = result.get("current_luck_pillar")
    current_luck: dict | None = None
    if clp is not None:
        if len(clp["gan_zhi"]) != 2:
            return None
        current_luck = {
            "start_age": lookup_current_luck_start_age(
                result.get("luck_pillars") or [],
                clp["start_year"], clp["end_year"]),
            **_split(clp["gan_zhi"]),
            "ten_god": None,
        }

    def _gz(p: dict | None) -> dict | None:
        # ten_gods 的天干十神:柱缺失 → null(iOS ?? NSNull)
        return p["shishen_gan"] if p else None

    def _zhis(p: dict | None) -> Any:
        return p["shishen_zhi"] if p else None

    return {
        "meta": meta,
        "pillars": {
            "year": _pillar_or_none(pillars, "year"),
            "month": _pillar_or_none(pillars, "month"),
            "day": day,
            "hour": _pillar_or_none(pillars, "hour"),
        },
        "day_master": {
            "stem": day["gan"],
            "element": EN2ZH[day["gan_element"]],
            "strength_score": None,
            "strength_label": strength_label,
        },
        "ten_gods": {
            "year_stem": _gz(_pillar_or_none(pillars, "year")),
            "month_stem": _gz(_pillar_or_none(pillars, "month")),
            "hour_stem": _gz(_pillar_or_none(pillars, "hour")),
            "hidden": {
                "year_branch": _zhis(_pillar_or_none(pillars, "year")),
                "month_branch": _zhis(_pillar_or_none(pillars, "month")),
                "day_branch": day["shishen_zhi"],
                "hour_branch": _zhis(_pillar_or_none(pillars, "hour")),
            },
        },
        # iOS 端透传 useful_god_candidates(不做从格清空;engine 对从格
        # 本就产空表,镜像跟 iOS 口径透传)
        "ten_god_weights": result.get("ten_god_weights") or {},
        "five_elements": _five_elements(result),
        "useful_god_candidates": result.get("useful_god_candidates") or [],
        "luck_pillars": luck_pillars,
        "current_luck": current_luck,
        "current_year": {**_split(cyp), "ten_god": None},
    }


def _five_elements(result: dict) -> dict[str, int]:
    eb = result["element_balance"]
    return {"木": eb["wood"], "火": eb["fire"], "土": eb["earth"],
            "金": eb["metal"], "水": eb["water"]}


# ---------- ChartPayload(合盘 / 每日引擎的输入) ----------

def chart_payload(result: dict[str, Any]) -> ChartPayload:
    """引擎 result → ChartPayload(日主 / 喜忌 / 四柱 / 大运 / 规则快照)。

    与客户端从存档 ChartSnapshot.payload 解出的字段同形;four_pillars 缺柱不填键
    (时辰未知盘,引擎对缺失位置跳过冲合检测)。
    """
    pillars = result["pillars"]
    four = {}
    for pos in ("year", "month", "day", "hour"):
        p = _pillar_or_none(pillars, pos)
        if p is not None:
            four[pos] = {"gan": p["gan"], "zhi": p["zhi"]}
    day = _pillar_or_none(pillars, "day")
    if day is None:
        raise InvalidInputError(
            "日柱歧义盘(时辰未知且不确定是否晚子时)不可用于每日 / 合盘,"
            "App 在付费墙已拦截此盘")
    return ChartPayload(
        day_master=day["gan"],
        day_master_element=day["gan_element"],
        day_master_strength=result.get("day_master_strength") or "unknown_hour",
        favorable_elements=list(result.get("favorable_elements") or []),
        unfavorable_elements=list(result.get("unfavorable_elements") or []),
        four_pillars=four,
        luck_pillars=result.get("luck_pillars") or [],
        calc_rule_snapshot=result.get("calc_rule_snapshot"),
    )


# ---------- payload 族:per-chart 对账字段 ----------

def payload_fields(result: dict[str, Any]) -> dict[str, Any]:
    """per-chart claims:ChartPayload 可对账字段 + element_balance。

    合盘/每日端点的 chart_payload 客户端自持,与 content_hash 单向不可逆,
    无法服务端复算——token 在排盘时签发,合盘/每日端点用「claims ↔ payload」
    对账关死伪造 payload。element_balance 不在 ChartPayload 里,但进 claims:
    合盘 context 的 element_balance_a/b 展示串由它派生(签发链携带)。

    luck_pillars 不进 claims/daily 端点按契约不填(models/daily_fortune.py
    ChartPayload docstring),若对账会把合法请求误杀;合盘侧流年同步表在
    context 绑定集之外(内嵌两人称呼,随语言本地化),无对账必要。
    """
    pillars = result["pillars"]

    def _ref(pos: str) -> dict | None:
        p = _pillar_or_none(pillars, pos)
        return {"gan": p["gan"], "zhi": p["zhi"]} if p else None

    four_pillars = {
        pos: _ref(pos) for pos in ("year", "month", "day", "hour")
        if _ref(pos) is not None
    }
    return {
        "day_master": _pillar_or_none(pillars, "day")["gan"]
        if _pillar_or_none(pillars, "day") else "",
        "day_master_element": _pillar_or_none(pillars, "day")["gan_element"]
        if _pillar_or_none(pillars, "day") else "",
        "day_master_strength": result.get("day_master_strength"),
        "favorable_elements": list(result.get("favorable_elements") or []),
        "unfavorable_elements": list(
            result.get("unfavorable_elements") or []),
        "four_pillars": four_pillars,
        "element_balance": result["element_balance"],
    }


# ---------- compat 族:合盘 context ----------

# 合盘 token 的绑定字段集(签发 compat_bound_fields 产出的键 == verify_interpret_context
# 比对的键;两处同用本元组,签发处断言锁死不漂移)
_COMPAT_BIND_FIELDS: tuple[str, ...] = (
    "context_label",
    "day_master_a", "day_master_strength_a", "favorable_a",
    "year_a", "month_a", "day_a", "hour_a", "element_balance_a",
    "day_master_b", "day_master_strength_b", "favorable_b",
    "year_b", "month_b", "day_b", "hour_b", "element_balance_b",
    "five_elements_assessment", "day_master_relation",
    "zodiac_match", "branch_harmony",
)


def _compat_person_fields(claims: dict, suffix: str) -> dict[str, Any]:
    """从 payload 族 claims 镜像 iOS ChartPromptContext 的绑定字段。"""
    ph = HOUR_UNKNOWN_PLACEHOLDER
    fp = claims["four_pillars"]

    def _gz(pos: str) -> str:
        ref = fp.get(pos)
        return ref["gan"] + ref["zhi"] if ref else ph

    favorable = claims["favorable_elements"]
    eb = claims["element_balance"]
    strength = claims["day_master_strength"]
    return {
        f"day_master{suffix}": claims["day_master"] or ph,
        f"day_master_strength{suffix}":
            strength if strength else "special_pattern",
        # iOS:空喜忌(从格)→ 「—(从格未下喜忌)」
        f"favorable{suffix}":
            "—(从格未下喜忌)" if not favorable else ", ".join(favorable),
        f"year{suffix}": _gz("year"), f"month{suffix}": _gz("month"),
        f"day{suffix}": _gz("day"), f"hour{suffix}": _gz("hour"),
        f"element_balance{suffix}": (
            f"木:{eb['wood']} 火:{eb['fire']} 土:{eb['earth']}"
            f" 金:{eb['metal']} 水:{eb['water']}"
        ),
    }


def compat_bound_fields(
    *,
    context: str,
    claims_a: dict,
    claims_b: dict,
    assessment,
) -> dict[str, Any]:
    """合盘 token 的绑定字段(镜像 buildCompatibility 的绑定子集)。

    未锁:name_a/name_b(用户输入+随语言本地化)、gender/city/birth 展示串、
    synced_fortune_table(内嵌称呼)。
    """
    fields: dict[str, Any] = {
        "context_label": _COMPAT_CONTEXT_LABEL.get(context, context),
        **_compat_person_fields(claims_a, "_a"),
        **_compat_person_fields(claims_b, "_b"),
        "five_elements_assessment": assessment.five_elements,
        "day_master_relation": assessment.day_master_relation,
        "zodiac_match": assessment.zodiac_match,
        "branch_harmony": assessment.branch_harmony,
    }
    assert set(fields) == set(_COMPAT_BIND_FIELDS), (
        "compat_bound_fields 与 _COMPAT_BIND_FIELDS 漂移")
    return fields


def _gender_zh(gender: str) -> str:
    """后端 prompt 模板期望中文「男」/「女」,request.gender 是 male/female。"""
    return "男" if gender == "male" else "女"


def _city_display(longitude: float, language: str = "zh") -> str:
    """合盘 city 展示串(iOS CompatibilityViewModel.cityDisplay 同款,含语言)。

    iOS 不存城市名进 ChartSnapshot,prompt 里恒用「半球词 + |经度| 保留两位」:
    `String(format: "%.2f", abs(lon))`(东经 116.41 → 「东经116.41」,无空格 /
    冒号;en → 「E116.41」)。半球词按语言取 _CITY_HEMISPHERE,未知语言显式
    KeyError(加语言时须在此登记,不让 en prompt 漏进中文)。
    """
    east, west = _CITY_HEMISPHERE[language]
    hemisphere = east if longitude >= 0 else west
    return f"{hemisphere}{abs(longitude):.2f}"


def _birth_clock_text(result: dict[str, Any], timezone: str) -> str:
    """出生串「yyyy-MM-dd HH:mm」按出生地时区渲染(iOS birthClockText 同款)。

    true_solar_time 为 None(时辰未知)→ 占位。timezone 已由 Pydantic 校验为合法
    IANA 名,ZoneInfo 失败即 invariant 破坏,不吞。
    """
    tst = result.get("true_solar_time")
    if not tst:
        return HOUR_UNKNOWN_PLACEHOLDER
    return tst.astimezone(ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M")


def _format_synced_fortune(items: list, *, name_a: str, name_b: str) -> str:
    """流年同步表(iOS formatSyncedFortune 同款)。"""
    return "\n".join(
        f"- {sf.year}:{name_a}「{sf.person_a}」 {name_b}「{sf.person_b}」→ {sf.sync}"
        for sf in items)


def compat_context(
    *,
    req_a: BaziCalculateRequest,
    req_b: BaziCalculateRequest,
    context: Context,
    name_a: str,
    name_b: str,
    language: str = "zh",
) -> tuple[dict[str, str], str]:
    """服务端组装合盘 prompt context,返回 (context, compatibility_hash)。

    两盘都由出生信息重算;定性评估 / 流年同步由引擎确定性算出;两人称呼是用户输入,
    由客户端传。调用方用返回的 compatibility_hash 与请求 content_hash 对账。
    language 只决定 city 半球词(产地本地化,见 _city_display);其余字段产 zh wire
    形态,由 translate_context 译成目标语言。
    时辰未知盘(含日柱歧义盘)两盘都拒(422):合盘引擎只收四柱齐全的盘
    (缺 hour 键即 KeyError 500;PersonBInput 也表达不了 hour_known),iOS 名单
    层 S11「任一方无时辰即拦」——两条路径都不可达,显式拒绝优于 500 / 误导性 422。
    同步 CPU-bound;引擎异常(ValueError / BaziError)原样上抛,由调用方按各自入口的
    口径包装(排盘端点 ValueError → 422;interpret birth 路径见 server_context)。
    """
    for label, r in (("A", req_a), ("B", req_b)):
        if not r.hour_known:
            raise InvalidInputError(
                f"时辰未知盘不可用于合盘({label} 盘);App 在名单已拦截此盘")
    result_a = compute_chart(req_a)
    result_b = compute_chart(req_b)
    payload_a = chart_payload(result_a)
    req = CompatibilityRequest(
        person_a_hash=result_a["content_hash"],
        person_b=PersonBInput(
            birth_datetime=req_b.birth_datetime, timezone=req_b.timezone,
            gender=req_b.gender, longitude=req_b.longitude,
            latitude=req_b.latitude, place_name=req_b.place_name,
            geoname_id=req_b.geoname_id, zi_hour_rule=req_b.zi_hour_rule),
        chart_payload_a=payload_a,
        context=context,
    )
    result = compute_compatibility(req=req)
    # B 盘展示字段取自同一条排盘路径(引擎的 person_b_chart 响应里 true_solar_time 已序列化
    # 成字符串,展示字段要 datetime);两盘都已知时辰,确定性保证与引擎内部现排的 B 盘
    # 同一张盘(compatibility_hash 即由这两张盘的 content_hash 派生,调用方对账)
    result_b = compute_chart(req_b)
    fields = compat_bound_fields(
        context=context,
        claims_a=payload_fields(result_a),
        claims_b=payload_fields(result_b),
        assessment=result.qualitative_assessment,
    )
    fields.update({
        "name_a": name_a,
        "name_b": name_b,
        "gender_a": _gender_zh(req_a.gender),
        "gender_b": _gender_zh(req_b.gender),
        "city_a": _city_display(req_a.longitude, language),
        "city_b": _city_display(req_b.longitude, language),
        "birth_a": _birth_clock_text(result_a, req_a.timezone),
        "birth_b": _birth_clock_text(result_b, req_b.timezone),
        "synced_fortune_table": _format_synced_fortune(
            result.synced_fortune, name_a=name_a, name_b=name_b),
    })
    return {k: str(v) for k, v in fields.items()}, result.compatibility_hash


# ---------- daily 族:每日运势 context ----------

# 每日 token 的绑定字段集(签发 daily_bound_fields 产出的键 == verify_interpret_context
# 比对的键);_DAILY_CLAIM_EXTRA 是 claims 内附加维度(不进 context,单独比对)
_DAILY_BIND_FIELDS: tuple[str, ...] = (
    "day_master", "day_master_element", "day_master_strength",
    "favorable_elements", "unfavorable_elements",
    "day_pillar", "day_stem", "day_stem_element",
    "day_branch", "day_branch_element", "day_relation", "day_chong",
    "lunar_date", "huangli_yi", "huangli_ji",
    "hour_pillars_with_relations",
)
_DAILY_CLAIM_EXTRA: tuple[str, ...] = ("target_date",)


def daily_context(*, result: dict[str, Any], target_date: date) -> dict[str, str]:
    """服务端组装 daily_fortune prompt context(覆盖 REQUIRED_FIELDS 的 17 字段)。

    result = compute_chart(req)(调用方已排盘并核对 hash,这里不重复排盘)。
    date 由 target_date 格式化(iOS 端按设备时区格式化业务日期,这里是同一日历日)。
    同步 CPU-bound;引擎异常(ValueError / BaziError)原样上抛,由调用方按各自入口的
    口径包装(排盘端点 ValueError → 422;interpret birth 路径见 server_context)。
    """
    response = compute_daily_fortune(
        chart_hash=result["content_hash"], target_date=target_date,
        chart_payload=chart_payload(result))
    fields = daily_bound_fields(
        claims=payload_fields(result), response=response,
        target_date_iso=target_date.isoformat())
    fields.pop("target_date", None)  # claims 附加维度,不进 context
    fields["date"] = f"{target_date.year}年{target_date.month}月{target_date.day}日"
    return {k: str(v) for k, v in fields.items()}


def daily_bound_fields(
    *, claims: dict, response, target_date_iso: str,
) -> dict[str, Any]:
    """签发每日 token 的绑定字段(镜像 buildDailyFortune 的绑定子集)。

    未锁:date(设备日历格式化「2026年10月7日」)。
    target_date 进 claims:同盘不同日的 token 不可互用(缓存键含日期)。
    """
    day_pillar = response.day_pillar
    day_stem, day_branch = day_pillar[0], day_pillar[1]
    # iOS:ElementColors.ofGan/ofZhi → elementToChinese;后端同源查表,
    # 未知字原样返回(iOS ?? dayStem 兜底同款)
    stem_el = GAN_ELEMENT.get(day_stem)
    branch_el = ZHI_ELEMENT.get(day_branch)
    day_stem_element = EN2ZH[stem_el] if stem_el else day_stem
    day_branch_element = EN2ZH[branch_el] if branch_el else day_branch

    if response.day_chong:
        targets = response.day_chong_targets
        day_chong = response.day_chong + (
            f"(冲{'、'.join(targets)})" if targets else "")
    else:
        day_chong = "无"

    hour_lines = []
    for hp in response.hour_pillars:
        line = f"- {hp.hour}时({hp.time_range}):{hp.pillar} {hp.relation}"
        if hp.chong:
            targets = hp.chong_targets
            line += f" 冲{hp.chong}" + (
                f"(冲{'、'.join(targets)})" if targets else "")
        hour_lines.append(line)

    favorable = claims["favorable_elements"]
    unfavorable = claims["unfavorable_elements"]
    strength = claims["day_master_strength"]
    fields: dict[str, Any] = {
        "day_master": claims["day_master"],
        "day_master_element": claims["day_master_element"],
        "day_master_strength":
            strength if strength else "special_pattern",
        "favorable_elements": ", ".join(favorable),
        "unfavorable_elements": ", ".join(unfavorable),
        "day_pillar": day_pillar,
        "day_stem": day_stem,
        "day_stem_element": day_stem_element,
        "day_branch": day_branch,
        "day_branch_element": day_branch_element,
        "day_relation": response.day_relation_to_day_master,
        "day_chong": day_chong,
        "lunar_date": response.lunar_date,
        "huangli_yi": "、".join(response.huangli_yi),
        "huangli_ji": "、".join(response.huangli_ji),
        "hour_pillars_with_relations": "\n".join(hour_lines),
        "target_date": target_date_iso,
    }
    assert set(fields) == set(_DAILY_BIND_FIELDS) | set(_DAILY_CLAIM_EXTRA), (
        "daily_bound_fields 与 _DAILY_BIND_FIELDS 漂移")
    return fields
