"""ai/prompts.py 渲染测试(纯单元测试,不调 API)。

验收用例(最终方案 §10):
3. test_three_modules_render:三 module 各自 context → render_prompt 输出含预期占位符值
4. test_special_pattern_honest_degradation:special_pattern → prompt 含诚实降级约束文本
"""

from __future__ import annotations

import re

import pytest

from app.ai.prompts import (
    _DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS,
    _load_template,
    PROMPT_VERSIONS,
    REQUIRED_FIELDS,
    render_prompt,
    validate_context,
)
from app.errors import InvalidInputError
from tests.fixtures.interpret_cases import (
    COMPATIBILITY_CONTEXT,
    DAILY_FORTUNE_CONTEXT,
    DAILY_FORTUNE_UNKNOWN_HOUR_CONTEXT,
)


# ===== 3. 三 module 渲染 =====


def test_daily_fortune_render_replaces_placeholders():
    """daily_fortune context → render_prompt 输出含预期占位符值。

    对齐产线路径(修复批 F1):端点先 translate_context(zh 也走——五行英文
    key 归一)再渲染。夹具已切真实 wire(day_master_element="earth"),直接渲染
    会让 zh prompt 含英文 key,不是产线形态;此处先翻译再断言。
    """
    from app.engine.term_translations import translate_context
    translated = translate_context(DAILY_FORTUNE_CONTEXT, "zh", "daily_fortune")
    prompt = render_prompt("daily_fortune", translated)
    assert translated["day_master"] in prompt
    assert translated["day_master_element"] in prompt
    assert translated["date"] in prompt
    assert translated["lunar_date"] in prompt
    assert translated["day_pillar"] in prompt
    assert translated["day_relation"] in prompt
    assert translated["day_chong"] in prompt
    assert DAILY_FORTUNE_CONTEXT["hour_pillars_with_relations"] in prompt
    assert DAILY_FORTUNE_CONTEXT["huangli_yi"] in prompt
    assert DAILY_FORTUNE_CONTEXT["huangli_ji"] in prompt
    # v4(S6):输出契约改为 JSON 五段,模板内的 {{ }} 经 format_map 还原为
    # 字面 { } ——不能再断言全 prompt 无 "{";改为断言无**占位符形态**残留
    # ({word}),且 JSON 契约五键在场。
    assert not re.search(r"\{[a-z_]+\}", prompt), (
        f"prompt 中仍有未填充占位符: {prompt}")
    for key in ("headline", "work", "relationships", "energy", "reminder"):
        assert f'"{key}"' in prompt, f"v4 JSON 契约缺字段 {key}"


def test_three_modules_all_fields_required():
    """十二 module(老 4 + v1 8)的 REQUIRED_FIELDS 非空;compatibility_free/_paid 共享字段清单(遗留 alias 4 个已删,TASK-30.6)。"""
    assert set(REQUIRED_FIELDS.keys()) == {
        # 老 module
        "compatibility_free", "compatibility_paid",
        "daily_fortune",
        # 问事窗(S4b 2026-10-25):盘面字段清单与 daily_fortune 同引用
        "daily_ask",
        # v1 prompt 系统(Stage 5 落地)
        "m0_structure", "m1_talent", "m2_high_low", "m3_system",
        "m4_health", "m5_wealth", "m6_dynamics", "m7_manual",
    }
    for module, fields in REQUIRED_FIELDS.items():
        assert fields, f"{module} REQUIRED_FIELDS 不应为空"
    # 确认部分 module 特有字段
    assert "context_label" in REQUIRED_FIELDS["compatibility_paid"]
    assert "hour_pillars_with_relations" in REQUIRED_FIELDS["daily_fortune"]
    # M4 拆分:compatibility _free / _paid 共用同一份字段清单(共享 header)
    assert REQUIRED_FIELDS["compatibility_free"] is REQUIRED_FIELDS["compatibility_paid"]
    # v1 module 特有字段断言
    assert REQUIRED_FIELDS["m0_structure"] == ["chart"], "M0 只需 chart"
    assert "structure_fingerprint" in REQUIRED_FIELDS["m1_talent"]
    assert "current_concern" in REQUIRED_FIELDS["m4_health"], (
        "M4 context 含 current_concern(对齐模板占位符)")
    assert "age" in REQUIRED_FIELDS["m4_health"]
    assert "assets_summary" in REQUIRED_FIELDS["m5_wealth"]
    assert "chart" not in REQUIRED_FIELDS["m7_manual"], "M7 不需 chart(基于 M1-M6 结论)"


def test_compatibility_free_render_replaces_placeholders():
    """compatibility_free context → render 输出含 header 占位符值 + 免费 2 章写作要求。"""
    prompt = render_prompt("compatibility_free", COMPATIBILITY_CONTEXT)
    # header 字段已替换(共享同 compatibility)
    assert COMPATIBILITY_CONTEXT["context_label"] in prompt
    assert COMPATIBILITY_CONTEXT["gender_a"] in prompt
    assert COMPATIBILITY_CONTEXT["day_master_a"] in prompt
    assert COMPATIBILITY_CONTEXT["five_elements_assessment"] in prompt
    assert COMPATIBILITY_CONTEXT["synced_fortune_table"] in prompt
    # 免费 2 章写作要求存在(MONETIZATION.md §合盘 §免费/付费内容分界)
    assert "基础相处模式" in prompt
    assert "互补与冲突总览" in prompt
    assert "免费 2 章" in prompt
    # 不应包含付费章节关键词(S1:爱情深度已全局替换为五行共振,两者都不得泄漏到免费)
    assert "五行共振" not in prompt
    assert "爱情深度" not in prompt
    assert "合作事业" not in prompt
    assert "{" not in prompt


def test_compatibility_paid_render_replaces_placeholders():
    """compatibility_paid context → render 输出含 header 占位符值 + 付费 4 章写作要求。"""
    prompt = render_prompt("compatibility_paid", COMPATIBILITY_CONTEXT)
    # header 字段已替换
    assert COMPATIBILITY_CONTEXT["context_label"] in prompt
    assert COMPATIBILITY_CONTEXT["day_master_a"] in prompt
    # 付费 4 章写作要求存在(S1:第一章已替换为五行共振)
    assert "五行共振" in prompt
    # 五行共振章内容要素(决策 §Q4:机制 + 互动体现 + 护栏句)
    assert "补喜神" in prompt
    assert "日主生克" in prompt
    assert "不预设关系类型" in prompt
    assert "爱情深度" not in prompt
    assert "合作事业" in prompt
    assert "财运合拍" in prompt
    assert "流年同步" in prompt
    assert "付费 4 章" in prompt
    # 不应包含免费章节关键词作为章节标题(免费段已拆走)
    assert "免费 2 章" not in prompt
    assert "{" not in prompt


def test_compatibility_global_guardrail_in_both_templates():
    """S2 全局护栏(决策 §Q5)× v4(2026-09-27 位置锁更新):free/paid 通用要求
    均含「叙事用『两人』而非关系预设词;不预设关系类型」。
    v4 起首项让位给「**称谓**」约束(A/B 代号修复为最高优先),
    「叙事用两人」退居前三内(alias 老模板已随遗留模块删除,TASK-30.6)。"""
    for module in ("compatibility_free", "compatibility_paid"):
        prompt = render_prompt(module, COMPATIBILITY_CONTEXT)
        assert "不预设关系类型（婚恋/友谊/合作/亲情）" in prompt, f"{module} 缺全局护栏句"
        assert "情侣/夫妻/朋友/合伙人" in prompt, f"{module} 缺「两人」叙事约束"
        assert "- 叙事用「两人」而非" in prompt, f"{module} 「两人」护栏句丢失"
    # free/paid v4:称谓首项 + 干支接地 + 纯简体中文
    for module in ("compatibility_free", "compatibility_paid"):
        prompt = render_prompt(module, COMPATIBILITY_CONTEXT)
        assert "通用要求：\n- **称谓**：" in prompt, f"{module} 称谓约束不在首项"
        assert "干支接地" in prompt, f"{module} 缺干支接地禁令"
        assert "不得夹杂英文单词" in prompt, f"{module} 缺纯简体中文约束"


def test_compatibility_v4_names_rendered_and_fallback():
    """v4(2026-09-27):name_a/name_b 进 header 与称谓约束;老客户端 context
    缺名字字段 → render_prompt setdefault 兜底 A/B,不 KeyError(500)。"""
    ctx = dict(COMPATIBILITY_CONTEXT)
    ctx["name_a"] = "你"
    ctx["name_b"] = "小林"
    for module in ("compatibility_free", "compatibility_paid"):
        prompt = render_prompt(module, ctx)
        assert "你（男，北京" in prompt, f"{module} header 未名字化(A 侧)"
        assert "小林（女，上海" in prompt, f"{module} header 未名字化(B 侧)"
        assert "「你」「小林」" in prompt, f"{module} 称谓约束未带名字"
        assert "A 盘" not in prompt and "B 盘" not in prompt, f"{module} 残留 A/B 盘字样"
    # 老客户端(无 name_*):兜底 A/B,渲染完整
    for module in ("compatibility_free", "compatibility_paid"):
        prompt = render_prompt(module, COMPATIBILITY_CONTEXT)
        assert "A（男，北京" in prompt, f"{module} 老 context 兜底失败"
        assert "B（女，上海" in prompt
        assert "{" not in prompt


def test_compatibility_v4_chapter_title_standalone_rule():
    """v4 输出格式约定:章节标题独立成行(iOS CompatibilityChapterText 按行
    解析分章排版;老整段渲染退化兜底,靠此约定拿到结构)。"""
    free = render_prompt("compatibility_free", COMPATIBILITY_CONTEXT)
    assert "每章标题独立成行" in free
    assert "「第一章 基础相处模式」" in free
    paid = render_prompt("compatibility_paid", COMPATIBILITY_CONTEXT)
    assert "「第一章 五行共振」" in paid
    # en 模板对称约定(Naming/Grounding/标题行)
    en_free = _load_template(
        "compatibility_free", "en", PROMPT_VERSIONS["compatibility_free"])
    assert "on its own line" in en_free
    assert "Naming" in en_free
    en_paid = _load_template(
        "compatibility_paid", "en", PROMPT_VERSIONS["compatibility_paid"])
    assert "Grounding" in en_paid


def test_compatibility_versions_bumped_v6():
    """v3→4(2026-09-27):名字化 + 干支接地 + 纯中文 + 标题行;v4→5
    (2026-10-08):COMPATIBILITY_RULE_VERSION 1→2 联动补课;v5→6(2026-11-09):
    COMPATIBILITY_RULE_VERSION 2→3 联动(xiji v2 旺衰公式改变喜忌 → 合盘
    five_elements/流年同步标签输入变化;模板内容不变,纯缓存失效)。"""
    assert PROMPT_VERSIONS["compatibility_free"] == 6
    assert PROMPT_VERSIONS["compatibility_paid"] == 6


def test_compatibility_local_guardrails_two_high_risk_chapters():
    """S3 局部护栏(决策 §Q5):仅 2 个高风险章节加针对性护栏——
    免费「基础相处模式」(防同居/伴侣场景预设) + paid「合作事业」
    (公共目标协作涵盖多种关系);其余章节不加(避免过度工程)。"""
    # 免费模板:基础相处模式局部护栏
    free_prompt = render_prompt("compatibility_free", COMPATIBILITY_CONTEXT)
    assert "不写同居/伴侣等具体生活场景预设" in free_prompt, "free 基础相处模式缺局部护栏"

    # paid:合作事业局部护栏
    paid_prompt = render_prompt("compatibility_paid", COMPATIBILITY_CONTEXT)
    assert "涵盖夫妻共业/朋友共谋/合伙人共事" in paid_prompt, "paid 合作事业缺局部护栏"

    # 中低风险章节不加局部护栏(互补冲突/财运合拍/流年同步/五行共振无额外护栏句)。
    # 计数断言锁「只加指定章节」:多一处/漏一处都红。
    assert paid_prompt.count("不写具体关系预设") == 1, "paid 只应有合作事业一处「不写具体关系预设」"
    assert free_prompt.count("不写具体关系预设") == 0, "free 无合作事业章,不应出现该护栏句式"
    assert free_prompt.count("不写同居/伴侣等具体生活场景预设") == 1, "free 基础相处模式护栏只应一处"


# ===== 4. 从格诚实降级 =====


# ===== 5. 时辰未知诚实降级(S06,免费 2 章换轴叙事)=====


# ===== 5b. 时辰未知降级 en 路径(S06 修订 2026-09-01:zh/en 双 suffix)=====


def _stub_en_template(monkeypatch):
    """桩掉 _load_template,提供最小 en 模板(含一个占位符)。

    prompts/en/ 目前只有 daily_fortune 系列文件;bazi_deep 系列的 en 模板
    本体是 i18n Slice 2 既有债(缺失即 FileNotFoundError,test_i18n.py 已锁
    该现状)。R4 修复目标是 **suffix 机制本身**对 en 不 raise,用模板桩把
    机制层与模板文件债隔离验证。
    """
    import app.ai.prompts as prompts_module
    monkeypatch.setattr(
        prompts_module, "_load_template",
        lambda module, language, version:
            f"EN TEMPLATE ({module}/{language}) {{day_master_strength}}",
    )


# ===== 6. 每日运势时辰未知降级(S09,模板变体 + REQUIRED 按 context 分字段集)=====


def test_unknown_hour_daily_renders_degraded_variant():
    """unknown_hour context → 整体切 daily_fortune_unknown_hour 变体:
    含日柱×流日叙事轴 + 局限明示句;**无**喜忌栏与 12 时辰段
    (数据块不进 prompt,不是靠指令压制)。"""
    ctx = DAILY_FORTUNE_UNKNOWN_HOUR_CONTEXT
    assert ctx["day_master_strength"] == "unknown_hour"
    prompt = render_prompt("daily_fortune", ctx)
    # 诚实明示局限(D5:基于日柱推演,时辰与喜忌维度需准确出生时刻)
    assert "基于日柱推演" in prompt
    assert "时辰与喜忌维度需准确出生时刻" in prompt
    # 日柱×流日十神关系为叙事轴:轴心字段已注入
    assert ctx["day_pillar"] in prompt
    assert ctx["day_relation"] in prompt
    # 喜忌栏整体删除:数据块无喜忌行,也无「喜忌已给出」硬引用
    assert "命局喜" not in prompt
    assert "命局忌" not in prompt
    assert "喜忌已由后端确定性给出" not in prompt
    # 12 时辰段整体删除(时辰柱不可得,不输出)
    assert "12 时辰" not in prompt
    assert "hour_pillars" not in prompt
    # LLM 边界:禁止自推喜忌 + 禁提时辰柱
    assert "推断、编造或暗示任何喜忌结论" in prompt
    assert "无从推演" in prompt
    # 渲染成功本身即证明变体未引用被免检的 3 字段(_StrictFormatDict 会 KeyError)
    # v4(S6):输出契约是 JSON 五段,模板 {{ }} 还原后含字面 { } ——断言
    # 占位符形态不残留,而非全 prompt 无 "{"
    assert not re.search(r"\{[a-z_]+\}", prompt), (
        f"prompt 中仍有未填充占位符: {prompt}")
    for key in ("headline", "work", "relationships", "energy", "reminder"):
        assert f'"{key}"' in prompt, f"v4 JSON 契约缺字段 {key}(unknown_hour 变体)"


def test_known_hour_daily_renders_main_template_semantics_unchanged():
    """正常 context → 主模板(当前 v4):12 时辰段与喜忌栏照常注入;
    喜忌约束改条件式(S06 同款,非空语义不变);无降级变体内容。"""
    ctx = DAILY_FORTUNE_CONTEXT
    assert ctx["day_master_strength"] == "weak"
    prompt = render_prompt("daily_fortune", ctx)
    # 主模板数据块完整:喜忌栏 + 12 时辰段
    assert "命局喜" in prompt
    assert ctx["favorable_elements"] in prompt
    assert "12 时辰（按 zi_hour_rule 排序）" in prompt
    assert ctx["hour_pillars_with_relations"] in prompt
    # 喜忌约束条件式(S06 同款):非空严格按后端 + 为空不谈喜忌
    assert "严格按后端的 favorable/unfavorable 展开" in prompt
    assert "上下文喜忌为空时" in prompt
    assert "不谈喜忌" in prompt
    # 降级变体内容不出现(确认真切了主模板而非变体)
    assert "基于日柱推演" not in prompt
    assert "出生时辰未知" not in prompt
    # v4(S6):主模板同含 JSON 输出契约,断言占位符形态不残留即可
    assert not re.search(r"\{[a-z_]+\}", prompt)


def test_daily_fortune_variant_files_exist_both_languages():
    """降级变体模板 zh/en 双语齐载,共用主 module 版本号
    (PV 注释语义锁定:同一 module 的两个渲染面,缓存按 prompt_hash 分叉)。"""
    version = PROMPT_VERSIONS["daily_fortune"]
    zh = _load_template("daily_fortune_unknown_hour", "zh", version)
    en = _load_template("daily_fortune_unknown_hour", "en", version)
    assert "基于日柱推演" in zh
    assert "Day Pillar only" in en
    assert zh != en, "zh/en 变体应是两个真不同的文件"


def test_validate_context_unknown_hour_exempts_known_hour_only_fields():
    """REQUIRED 新语义(S09):
    - unknown_hour context 对喜忌类/时柱类 3 字段免检(降级模板不引用)
    - 降级集内其余 14 字段仍必填
    - 正常 context 仍 17 字段全集(免检不生效)
    - 注册表本身保持 known-hour 全集(check_prompt_sync 三边契约)"""
    # 14 字段集通过(3 个 known-hour-only 字段缺失不报错)
    validate_context("daily_fortune", DAILY_FORTUNE_UNKNOWN_HOUR_CONTEXT)
    # 降级集内字段仍必填:缺 day_relation → InvalidInputError
    broken = {k: v for k, v in DAILY_FORTUNE_UNKNOWN_HOUR_CONTEXT.items()
              if k != "day_relation"}
    with pytest.raises(InvalidInputError) as ei:
        validate_context("daily_fortune", broken)
    assert "day_relation" in str(ei.value)
    # 正常 context 免检不生效:strength 正常但缺 favorable_elements → 报错
    normal_missing = {k: v for k, v in DAILY_FORTUNE_CONTEXT.items()
                      if k != "favorable_elements"}
    with pytest.raises(InvalidInputError) as ei2:
        validate_context("daily_fortune", normal_missing)
    assert "favorable_elements" in str(ei2.value)
    # 注册表保持 known-hour 全集(17 字段),免检集是其子集
    assert len(REQUIRED_FIELDS["daily_fortune"]) == 17
    assert set(_DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS) <= set(
        REQUIRED_FIELDS["daily_fortune"])


def test_daily_fortune_version_bumped_s09_then_s6():
    """版本史:S09 2→3(时辰未知降级)→ S6(2026-09-30 BP 评审)3→4
    (输出散文 → JSON 五段今日洞察;变体与主模板共用版本号,
    两个渲染面缓存按 prompt_hash 自然分叉,老 v3 缓存随 v4 失效)
    → S7(2026-10-18 今日页视觉评审)4→5(headline 不加括号/全文最多一处
    括注/禁文言缩略;JSON 五段契约不变,老 v4 缓存随版本失效)
    → S2(2026-10-25 问事窗)5→6(headline 两短句 \n 分隔去逗号 + 新增
    可选第六键 ask_suggestions 三条候选;五键契约不变,老 v5 缓存照常
    解析、候选回落 iOS 确定性表)。"""
    # v7(F2,2026-11-23):en 加显式语言指令;zh/zh-hant 内容不变
    assert PROMPT_VERSIONS["daily_fortune"] == 7


# ===== validate_context 单元测试 =====


def test_validate_context_missing_field_raises_invalid_input():
    """缺字段 → InvalidInputError,message 含缺失字段名列表。"""
    incomplete = {k: v for k, v in COMPATIBILITY_CONTEXT.items()
                  if k not in ("context_label", "five_elements_assessment")}
    with pytest.raises(InvalidInputError) as exc_info:
        validate_context("compatibility_paid", incomplete)
    msg = str(exc_info.value)
    assert "context_label" in msg
    assert "five_elements_assessment" in msg


def test_validate_context_unknown_module_raises_value_error():
    """module 未注册 → ValueError(代码 bug,非用户错误)。"""
    with pytest.raises(ValueError, match="未知 module"):
        validate_context("nonexistent_module", {})


def test_validate_context_all_fields_present_passes():
    """字段齐全 → 不抛异常。"""
    validate_context("compatibility_paid", COMPATIBILITY_CONTEXT)  # 不抛即通过
    validate_context("daily_fortune", DAILY_FORTUNE_CONTEXT)


def test_validate_context_non_scalar_value_raises_invalid_input():
    """值类型为 list/dict(非标量)→ InvalidInputError(str.format_map 会污染 prompt)。"""
    bad_context = {**COMPATIBILITY_CONTEXT, "gender_a": ["男", "female"]}
    with pytest.raises(InvalidInputError, match="类型非法"):
        validate_context("compatibility_paid", bad_context)


def test_validate_context_scalar_types_accepted():
    """标量类型(str/int/float/bool)均应通过校验。"""
    mixed = {**COMPATIBILITY_CONTEXT, "day_master_a": 5, "favorable_a": "火"}
    validate_context("compatibility_paid", mixed)  # 不抛即通过


def test_validate_context_nested_garbage_counted_toward_total():
    """额外 key 塞嵌套 list 垃圾字段 → 计入总量并 422(2026-10-07 review:
    旧实现只累加字符串值,嵌套 list/dict 绕过 _CONTEXT_TOTAL_CHAR_LIMIT)。"""
    garbage = {**COMPATIBILITY_CONTEXT, "garbage": ["x" * 8] * 20000}
    with pytest.raises(InvalidInputError, match="总长度"):
        validate_context("compatibility_paid", garbage)


# ===== v1 prompt 系统(Stage 5):M0-M7 模板渲染 =====


# 全局 System Prompt 必须含的关键短语(任何 v1 模板渲染后都应包含)
_V1_SYSTEM_PROMPT_MARKERS = (
    "命理结构分析师",
    "命是底盘，运是时机",
    "禁止",
    "严格按要求的 JSON 输出",
)


def _v1_chart_json() -> str:
    """v1 chart JSON 字符串(对齐 v1 §1 schema 简化版,标量 str 即可)。"""
    return (
        '{"meta":{"locale":"zh-CN","gender":"female",'
        '"solar_term_boundary":"雨水后"},'
        '"pillars":{"year":{"stem":"庚","branch":"午"}},'
        '"day_master":{"stem":"己","element":"土","strength_label":"中和"},'
        '"ten_god_weights":{"比肩":8,"劫财":22}}'
    )


def test_v1_m0_renders_with_chart_only():
    """M0 只需 chart context,渲染后含 _V1_SYSTEM_PROMPT + chart JSON。"""
    prompt = render_prompt("m0_structure", {"chart": _v1_chart_json()})
    # 全局 system prompt 关键短语
    for marker in _V1_SYSTEM_PROMPT_MARKERS:
        assert marker in prompt, f"M0 prompt 缺 SYSTEM_PROMPT 关键短语 {marker!r}"
    # chart JSON 已注入(用 chart 特有字段名断言,避免 system prompt 里的"自己"误通过)
    assert "雨水后" in prompt
    assert '"stem":"己"' in prompt
    # M0 模块标识
    assert "M0" in prompt or "主线结构" in prompt
    # 输出 JSON schema 在 prompt 里(双花括号 escape 后应还原为单花括号)
    assert '"structure_fingerprint"' in prompt
    # 无未填充占位符(通用检查:不含任何 {word} 形式的单花括号残留)
    leftover = re.findall(r'(?<!\{)\{[a-z_][a-z0-9_]*\}(?!\})', prompt)
    assert not leftover, f"M0 prompt 中仍有未填充占位符: {leftover}"


def test_v1_m1_renders_with_chain_inputs():
    """M1 需 chart + structure_fingerprint + main_axis + core_loop。"""
    ctx = {
        "chart": _v1_chart_json(),
        "structure_fingerprint": "伤官生财循环,外显执行力",
        "main_axis": '{"dominant":"伤官","secondary":"财"}',
        "core_loop": '{"from":"伤官","to":"财"}',
    }
    prompt = render_prompt("m1_talent", ctx)
    assert "伤官生财循环" in prompt
    assert '"dominant":"伤官"' in prompt
    assert "innate" in prompt
    assert "one_leverage" in prompt
    # 无未填充占位符(与 M0/M2-M6 同标准检查)
    leftover = re.findall(r'(?<!\{)\{[a-z_][a-z0-9_]*\}(?!\})', prompt)
    assert not leftover, f"M1 prompt 中仍有未填充占位符: {leftover}"
    # M1 追加了 _V1_LENGTH_HINT_LONG(篇幅约束 1500-2500 字)
    assert "1500-2500" in prompt, "M1 应含篇幅约束(加长版)"


def test_v1_m2_to_m6_render_with_chain_inputs():
    """M2-M6 各自的链式注入字段都能渲染(无未填充占位符)。"""
    # 每 module 的"输出 JSON schema 标志字段"(验证双花括号 escape 已正确还原)
    expected_json_markers = {
        "m2_high_low": '"threshold"',
        "m3_system": '"operating_mode"',
        "m4_health": '"battery_type"',
        "m5_wealth": '"income_forms"',
        "m6_dynamics": '"energy_path"',
    }
    test_cases = [
        ("m2_high_low", {
            "chart": _v1_chart_json(), "structure_fingerprint": "fp",
            "core_loop": '{"from":"伤官","to":"财"}',
            "innate": '[{"name":"创造力"}]', "defensive": '[{"name":"讨好"}]',
        }),
        ("m3_system", {
            "chart": _v1_chart_json(), "structure_fingerprint": "fp",
            "main_axis": '{"dominant":"伤官"}',
            "core_loop": '{"from":"伤官","to":"财"}',
            "innate": '[{"name":"创造力"}]',
            "threshold": '{"environment":{"enables":"自主权"}}',
        }),
        ("m4_health", {
            "chart": _v1_chart_json(), "structure_fingerprint": "fp",
            "innate": '[{"name":"创造力"}]',
            "age": 30, "current_concern": "睡眠不好",
        }),
        ("m5_wealth", {
            "chart": _v1_chart_json(), "structure_fingerprint": "fp",
            "innate": '[{"name":"创造力"}]',
            "ideal_life_structure": '{"time":"灵活"}',
            "assets_summary": "中等收入", "preference": "平衡",
        }),
        ("m6_dynamics", {
            "chart": _v1_chart_json(), "structure_fingerprint": "fp",
            "core_loop": '{"from":"伤官","to":"财"}',
            "innate": '[{"name":"创造力"}]', "defensive": '[{"name":"讨好"}]',
            "threshold": '{"environment":{"enables":"自主权"}}',
        }),
    ]
    for module, ctx in test_cases:
        prompt = render_prompt(module, ctx)
        marker = expected_json_markers[module]
        assert marker in prompt, (
            f"{module} 渲染后应含 JSON schema marker {marker!r},"
            f"实际:{prompt[:300]}"
        )
        # 无未填充 context 占位符(通用检查:不含任何 {word} 形式的单花括号残留)
        leftover = re.findall(r'(?<!\{)\{[a-z_][a-z0-9_]*\}(?!\})', prompt)
        assert not leftover, f"{module} prompt 中仍有未填充占位符: {leftover}"


def test_v1_m7_renders_without_chart():
    """M7 不需要 chart(基于 M1-M6 结论的总结)。"""
    ctx = {
        "one_leverage": "伤官生财",
        "switch_actions": '["减少讨好"]',
        "environment_checklist": '["是否需要自主权"]',
        "leverage": '{"point":"伤官"}',
    }
    prompt = render_prompt("m7_manual", ctx)
    assert "伤官生财" in prompt
    assert "90 天" in prompt or "90天" in prompt
    # M7 模板不含 {chart} 占位符,渲染后也不应出现 chart JSON 数据
    assert "{chart}" not in prompt
    assert '"pillars"' not in prompt, "M7 不应含 chart 数据(pillars 字段)"


def test_v1_m4_accepts_int_age():
    """M4 age 字段可以是 int(validate_context 允许标量)。"""
    ctx = {
        "chart": _v1_chart_json(),
        "structure_fingerprint": "fp",
        "innate": '[{"name":"创造力"}]',
        "age": 35,  # int
        "current_concern": "焦虑",
    }
    prompt = render_prompt("m4_health", ctx)
    assert "35" in prompt


def test_v1_m0_missing_chart_returns_invalid_input_error():
    """M0 缺 chart 字段 → InvalidInputError(422)。"""
    with pytest.raises(InvalidInputError, match="缺字段"):
        render_prompt("m0_structure", {})  # 缺 chart


def test_v1_m1_missing_chain_field_returns_invalid_input_error():
    """M1 缺 main_axis → InvalidInputError(422)。"""
    ctx = {
        "chart": _v1_chart_json(),
        "structure_fingerprint": "fp",
        # 故意缺 main_axis / core_loop
    }
    with pytest.raises(InvalidInputError, match="缺字段"):
        render_prompt("m1_talent", ctx)


def test_v1_m0_rejects_non_scalar_chart():
    """v1 module 仍要求标量 context(dict 类型 chart 应被拒)。"""
    bad_ctx = {"chart": {"meta": "not a string"}}  # dict 不是标量
    with pytest.raises(InvalidInputError, match="类型非法"):
        render_prompt("m0_structure", bad_ctx)


def test_v1_prompt_versions_registered():
    """所有 m0-m7 必须在 PROMPT_VERSIONS 注册(Stage 5 落地后)。"""
    for module in (
        "m0_structure", "m1_talent", "m2_high_low", "m3_system",
        "m4_health", "m5_wealth", "m6_dynamics", "m7_manual",
    ):
        assert module in PROMPT_VERSIONS, (
            f"{module} 必须在 PROMPT_VERSIONS 注册"
        )
        assert isinstance(PROMPT_VERSIONS[module], int)
        assert PROMPT_VERSIONS[module] >= 1
