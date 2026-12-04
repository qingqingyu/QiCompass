"""测试辅助:iOS 组装时代 `PromptContextBuilder*.swift` / `CompatibilityViewModel.cityDisplay` 的手写镜像。

**独立于 backend/app/context_assembler.py**(不 import 组装器的任何格式化函数),用于锁定
「服务端组装的 context 与 iOS 组装时代的 context 渲染出逐字节相同的 prompt / 相同的
缓存键」(D4 B1 硬约束:存量缓存行 / 权益都按那套字节的键寻址)。iOS 组装代码已于
2026-12-04(S4)删除,本镜像是那套格式化口径的唯一留档——改组装器格式化时 parity 测试
(tests/test_context_assembler.py)会暴露漂移。
"""
from __future__ import annotations

import json
from zoneinfo import ZoneInfo

from app.engine.pillars import EN2ZH, GAN_ELEMENT, ZHI_ELEMENT

PLACEHOLDER = "时辰未知"  # PromptContextBuilder.hourUnknownPlaceholder


def ios_chart_json(chart: dict) -> str:
    """给定 chart dict(与 iOS 同结构)→ iOS 序列化字节(pretty + sortedKeys)。"""
    return json.dumps(chart, ensure_ascii=False, indent=2, sort_keys=True)


def ios_chain_json(value) -> str | None:
    """DeepAnalysisViewModel.extractChainFields:dict / list 经 JSONSerialization 紧凑序列化,
    标量字符串原样,其他标量不设置字段(None)。键序 = 上游输出顺序(服务端 canonical 化后无关)。"""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return None


def ios_city_display(longitude: float, language: str = "zh") -> str:
    """CompatibilityViewModel.cityDisplay(for:) + Localizable.xcstrings 的半球词。"""
    word = {"zh": ("东经", "西经"), "zh-hant": ("東經", "西經"), "en": ("E", "W")}[language]
    return f"{word[0] if longitude >= 0 else word[1]}%.2f" % abs(longitude)


def ios_birth_clock_text(dt, timezone_id: str | None) -> str:
    """PromptContextBuilder.birthClockText(出生地时区,en_US_POSIX,yyyy-MM-dd HH:mm)。"""
    if dt is None:
        return PLACEHOLDER
    if timezone_id is None:
        raise NotImplementedError("老快照无时区兜底 .current 的分支不在服务端路径上")
    return dt.astimezone(ZoneInfo(timezone_id)).strftime("%Y-%m-%d %H:%M")


def ios_chart_context(result: dict, gender: str, longitude: float, language: str) -> dict:
    """PromptContextBuilder.chartContext(from:gender:cityDisplay:)。"""
    p = result["pillars"]
    fav = result["favorable_elements"]
    eb = result["element_balance"]
    tz = result["calc_rule_snapshot"]["birth_timezone"]
    return {
        "gender": "男" if gender == "male" else "女",
        "cityDisplay": ios_city_display(longitude, language),
        "birthDisplay": ios_birth_clock_text(result["true_solar_time"], tz),
        "dayMaster": p["day"]["gan"] if p["day"] else PLACEHOLDER,
        "dayMasterStrength": result["day_master_strength"] or "special_pattern",
        "favorable": "—(从格未下喜忌)" if not fav else ", ".join(fav),
        "yearPillar": (p["year"]["gan"] + p["year"]["zhi"]) if p["year"] else PLACEHOLDER,
        "monthPillar": (p["month"]["gan"] + p["month"]["zhi"]) if p["month"] else PLACEHOLDER,
        "dayPillar": (p["day"]["gan"] + p["day"]["zhi"]) if p["day"] else PLACEHOLDER,
        "hourPillar": (p["hour"]["gan"] + p["hour"]["zhi"]) if p["hour"] else PLACEHOLDER,
        "elementBalance": (
            f"木:{eb['wood']} 火:{eb['fire']} 土:{eb['earth']} 金:{eb['metal']} 水:{eb['water']}"),
    }


def ios_compat_context(
    result_a: dict, result_b: dict, *, gender_a: str, gender_b: str, longitude_a: float,
    longitude_b: float, context: str, assessment, synced_fortune, name_a: str, name_b: str,
    language: str = "zh",
) -> dict:
    """PromptContextBuilder.buildCompatibility(contextLabel:chartA:chartB:assessment:syncedFortune:nameA:nameB:)。"""
    ca = ios_chart_context(result_a, gender_a, longitude_a, language)
    cb = ios_chart_context(result_b, gender_b, longitude_b, language)
    label = {"general": "通用", "marriage": "婚姻", "business": "事业"}.get(context, context)
    return {
        "context_label": label, "name_a": name_a, "name_b": name_b,
        "gender_a": ca["gender"], "city_a": ca["cityDisplay"], "birth_a": ca["birthDisplay"],
        "day_master_a": ca["dayMaster"], "day_master_strength_a": ca["dayMasterStrength"],
        "favorable_a": ca["favorable"], "year_a": ca["yearPillar"], "month_a": ca["monthPillar"],
        "day_a": ca["dayPillar"], "hour_a": ca["hourPillar"], "element_balance_a": ca["elementBalance"],
        "gender_b": cb["gender"], "city_b": cb["cityDisplay"], "birth_b": cb["birthDisplay"],
        "day_master_b": cb["dayMaster"], "day_master_strength_b": cb["dayMasterStrength"],
        "favorable_b": cb["favorable"], "year_b": cb["yearPillar"], "month_b": cb["monthPillar"],
        "day_b": cb["dayPillar"], "hour_b": cb["hourPillar"], "element_balance_b": cb["elementBalance"],
        "five_elements_assessment": assessment.five_elements,
        "day_master_relation": assessment.day_master_relation,
        "zodiac_match": assessment.zodiac_match,
        "branch_harmony": assessment.branch_harmony,
        "synced_fortune_table": "\n".join(
            f"- {sf.year}:{name_a}「{sf.person_a}」 {name_b}「{sf.person_b}」→ {sf.sync}"
            for sf in synced_fortune),
    }


def ios_daily_context(response, payload, business_date) -> dict:
    """PromptContextBuilder.buildDailyFortune(chartPayload:response:businessDate:)。

    payload: ChartPayloadDTO 同形对象(day_master / day_master_element / day_master_strength /
    favorable_elements / unfavorable_elements 属性);response: /api/bazi/daily-fortune 响应模型。
    """
    dp = response.day_pillar
    day_stem, day_branch = dp[:1], dp[-1:]
    day_stem_element = EN2ZH[GAN_ELEMENT[day_stem]] if day_stem in GAN_ELEMENT else day_stem
    day_branch_element = EN2ZH[ZHI_ELEMENT[day_branch]] if day_branch in ZHI_ELEMENT else day_branch
    if response.day_chong:
        targets = f"(冲{'、'.join(response.day_chong_targets)})" if response.day_chong_targets else ""
        day_chong = f"{response.day_chong}{targets}"
    else:
        day_chong = "无"
    lines = []
    for hp in response.hour_pillars:
        line = f"- {hp.hour}时({hp.time_range}):{hp.pillar} {hp.relation}"
        if hp.chong:
            targets = f"(冲{'、'.join(hp.chong_targets)})" if hp.chong_targets else ""
            line += f" 冲{hp.chong}{targets}"
        lines.append(line)
    return {
        "day_master": payload.day_master,
        "day_master_element": payload.day_master_element,
        "day_master_strength": payload.day_master_strength,
        "favorable_elements": ", ".join(payload.favorable_elements),
        "unfavorable_elements": ", ".join(payload.unfavorable_elements),
        "date": f"{business_date.year}年{business_date.month}月{business_date.day}日",
        "lunar_date": response.lunar_date,
        "day_pillar": dp, "day_stem": day_stem, "day_stem_element": day_stem_element,
        "day_branch": day_branch, "day_branch_element": day_branch_element,
        "day_relation": response.day_relation_to_day_master, "day_chong": day_chong,
        "hour_pillars_with_relations": "\n".join(lines),
        "huangli_yi": "、".join(response.huangli_yi),
        "huangli_ji": "、".join(response.huangli_ji),
    }
