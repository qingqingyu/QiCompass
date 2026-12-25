"""v1 prompt 系统 M0-M7 模板渲染测试 + chart_builder 测试。

覆盖范围(Stage 5C):
1. M0-M7 各自 render_prompt 基本路径
2. M0-M7 必填字段缺失 → InvalidInputError
3. 八章共用同一份开头(以"你在给一个不懂命理的人写信"开头)
4. chart 字段是 JSON 字符串(含 ensure_ascii=False)
5. 链式注入字段(structure_fingerprint 等)是 JSON 字符串
6. PROMPT_VERSIONS 8 个新 entry 全部 = 1
7. 写法约束(没有字数下限、不编场合、通篇称「你」)
8. chart_builder.build_v1_chart() 基本路径 + 从格降级
9. v1 模板无未填充占位符残留(无 { 残留)
"""

from __future__ import annotations

import json
from copy import deepcopy

import pytest

from app.ai.prompts import (
    PROMPT_VERSIONS,
    REQUIRED_FIELDS,
    _load_template,
    render_prompt,
)
from app.engine.branch_relations import analyze_natal_branch_relations
from app.engine.chart_builder import (
    build_v1_chart,
    enrich_v1_chart_branch_relations,
    enrich_v1_chart_ten_gods,
    enrich_v1_chart_xiji_detail,
)
from app.engine.term_translations import translate_context
from app.errors import InvalidInputError


def _zh_template(module: str) -> str:
    """取模块现役 zh 模板正文(模板正文只存 .md 文件,TASK-30.7)。"""
    return _load_template(module, "zh", PROMPT_VERSIONS[module])


# ===== Fixtures =====

# 设计文档 §1 chart schema 示例(chart_builder 输出形状)
_CHART_DICT = {
    "meta": {
        "locale": "zh-CN",
        "gender": "female",
        "birth_local": "1990-03-05T07:20:00+09:00",
        "true_solar_time": "1990-03-05T06:52:00",
        "late_zishi_rule": "day_change_at_23",
        "solar_term_boundary": "惊蛰后",
    },
    "pillars": {"year": {"gan": "庚", "zhi": "午"}},
    "day_master": {"stem": "甲", "element": "木",
                    "strength_score": None, "strength_label": "偏弱"},
    "ten_gods": {"year_stem": "七杀", "month_stem": "正财", "hour_stem": "伤官"},
    "ten_god_weights": {"比肩": 0, "劫财": 3},
    "five_elements": {"木": 2, "火": 2, "土": 1, "金": 1, "水": 2},
    "useful_god_candidates": ["火", "土"],
    "luck_pillars": [{"start_age": 7, "stem": "戊", "branch": "寅"}],
    "current_luck": {"start_age": 27, "stem": "丙", "branch": "子",
                     "ten_god": None},
    "current_year": {"stem": "丙", "branch": "午", "ten_god": None},
}

# chart 占位符值 = JSON 字符串(对齐 plan 决策)
CHART_JSON = json.dumps(_CHART_DICT, ensure_ascii=False, indent=2)

# 链式注入字段(M0-M6 各自输出的 JSON 字符串,作为下一级 M 的 context 字段)
_MAIN_AXIS_JSON = json.dumps(
    {"dominant": "劫财", "secondary": "伤官", "latent": "正印"},
    ensure_ascii=False,
)
_CORE_LOOP_JSON = json.dumps(
    {"from": "劫财", "to": "伤官", "flow": "劫→伤"}, ensure_ascii=False,
)
_INNATE_JSON = json.dumps(
    [{"name": "决断力", "behavior": "快速决策", "energy": "gain"}],
    ensure_ascii=False,
)
_DEFENSIVE_JSON = json.dumps(
    [{"name": "过度负责", "looks_like": "总揽全局", "actual_cost": "耗能"}],
    ensure_ascii=False,
)
_THRESHOLD_JSON = json.dumps(
    {"environment": {"enables": "自主权"}, "belief": {"limiting_belief": "我不够好"}},
    ensure_ascii=False,
)
_IDEAL_LIFE_JSON = json.dumps(
    {"time": "弹性", "collaboration": "低密度"}, ensure_ascii=False,
)
_ONE_LEVERAGE_JSON = json.dumps({"name": "决断力"}, ensure_ascii=False)
_SWITCH_ACTIONS_JSON = json.dumps(["早睡", "运动"], ensure_ascii=False)
_ENV_CHECKLIST_JSON = json.dumps(["q1", "q2", "q3"], ensure_ascii=False)
_LEVERAGE_JSON = json.dumps({"point": "结构层"}, ensure_ascii=False)

# 各 module 完整 context(必填字段全填)
_M0_CONTEXT = {"chart": CHART_JSON}
_M1_CONTEXT = {
    "chart": CHART_JSON,
    "structure_fingerprint": "劫财驱动型,行动先于思考",
    "main_axis": _MAIN_AXIS_JSON,
    "core_loop": _CORE_LOOP_JSON,
}
_M2_CONTEXT = {
    "chart": CHART_JSON,
    "structure_fingerprint": "fp",
    "core_loop": _CORE_LOOP_JSON,
    "innate": _INNATE_JSON,
    "defensive": _DEFENSIVE_JSON,
}
_M3_CONTEXT = {
    "chart": CHART_JSON,
    "structure_fingerprint": "fp",
    "main_axis": _MAIN_AXIS_JSON,
    "core_loop": _CORE_LOOP_JSON,
    "innate": _INNATE_JSON,
    "threshold": _THRESHOLD_JSON,
}
_M4_CONTEXT = {
    "chart": CHART_JSON,
    "structure_fingerprint": "fp",
    "innate": _INNATE_JSON,
    "age": "30",
    "current_concern": "睡眠差",
}
_M5_CONTEXT = {
    "chart": CHART_JSON,
    "structure_fingerprint": "fp",
    "innate": _INNATE_JSON,
    "ideal_life_structure": _IDEAL_LIFE_JSON,
    "assets_summary": "年收入 30 万,无负债",
    "preference": "平衡",
}
_M6_CONTEXT = {
    "chart": CHART_JSON,
    "structure_fingerprint": "fp",
    "core_loop": _CORE_LOOP_JSON,
    "innate": _INNATE_JSON,
    "defensive": _DEFENSIVE_JSON,
    "threshold": _THRESHOLD_JSON,
}
_M7_CONTEXT = {
    "one_leverage": _ONE_LEVERAGE_JSON,
    "switch_actions": _SWITCH_ACTIONS_JSON,
    "environment_checklist": _ENV_CHECKLIST_JSON,
    "leverage": _LEVERAGE_JSON,
}

_V1_CONTEXTS = {
    "m0_structure": _M0_CONTEXT,
    "m1_talent": _M1_CONTEXT,
    "m2_high_low": _M2_CONTEXT,
    "m3_system": _M3_CONTEXT,
    "m4_health": _M4_CONTEXT,
    "m5_wealth": _M5_CONTEXT,
    "m6_dynamics": _M6_CONTEXT,
    "m7_manual": _M7_CONTEXT,
}

_V1_MODULES = sorted(_V1_CONTEXTS.keys())


# ===== 1. M0-M7 render 基本路径 =====

@pytest.mark.parametrize("module", _V1_MODULES)
def test_v1_module_render_returns_non_empty_string(module: str):
    """每个 v1 module 用完整 context 渲染,返回非空字符串。"""
    prompt = render_prompt(module, _V1_CONTEXTS[module])
    assert isinstance(prompt, str)
    assert len(prompt) > 500, f"{module} prompt 太短: {len(prompt)}"


@pytest.mark.parametrize("module", _V1_MODULES)
def test_v1_module_render_no_unfilled_placeholders(module: str):
    """渲染后无 {xxx} 残留占位符(说明 format_map 全部填上了)。"""
    prompt = render_prompt(module, _V1_CONTEXTS[module])
    # JSON schema 的大括号已转义为单 { } 输出,所以单 { 是合法的(JSON 结构)
    # 但 {xxx} 形式(单词占位符)不应该残留
    import re
    leftover = re.findall(r"\{[a-z_]+\}", prompt)
    assert not leftover, f"{module} 残留未填充占位符: {leftover}"


# ===== 2. 必填字段缺失 =====

@pytest.mark.parametrize("module", _V1_MODULES)
def test_v1_module_missing_field_raises(module: str):
    """删第一个必填字段 → InvalidInputError。"""
    required = REQUIRED_FIELDS[module]
    assert required, f"{module} 无必填字段(异常)"
    first_field = required[0]
    ctx = deepcopy(_V1_CONTEXTS[module])
    del ctx[first_field]
    with pytest.raises(InvalidInputError) as exc_info:
        render_prompt(module, ctx)
    assert first_field in str(exc_info.value)


def test_v1_module_unknown_raises():
    """未注册 module → ValueError(代码 bug,非用户错误)。"""
    with pytest.raises(ValueError, match="未知 module"):
        render_prompt("m8_unknown", {"chart": "{}"})


# ===== 3. 八章共用同一份开头 =====

@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
def test_v1_modules_share_one_opening(language: str):
    """「===== 模块 Mx」之前的写法 / 不能写 / 格式,八章逐字相同,且以写信的交代开头。"""
    marker = {"zh": "===== 模块 M", "zh-hant": "===== 模組 M", "en": "===== Module M"}[language]
    openings = {_load_template(m, language, PROMPT_VERSIONS[m]).split(marker)[0]
                for m in _V1_MODULES}
    assert len(openings) == 1
    assert openings.pop().startswith({
        "zh": "你在给一个不懂命理的人写信", "zh-hant": "你在給一個不懂命理的人寫信",
        "en": "You are writing a letter to someone who knows nothing about BaZi"}[language])


# ===== 4. chart 字段是 JSON 字符串 =====

def test_v1_chart_field_is_injected_as_json_string():
    """M0 context['chart'] 是 JSON 字符串,渲染后 chart 内容出现在 prompt 里。"""
    prompt = render_prompt("m0_structure", _M0_CONTEXT)
    # chart JSON 内的中文字段会被注入 prompt(ensure_ascii=False)
    assert "惊蛰后" in prompt
    assert "甲" in prompt  # day_master.stem


def test_v1_chart_field_must_be_string_type():
    """chart 字段传 dict(非标量)→ InvalidInputError(防止 json 污染 prompt)。"""
    ctx = {"chart": _CHART_DICT}  # dict 不是 str
    with pytest.raises(InvalidInputError, match="类型非法"):
        render_prompt("m0_structure", ctx)


# ===== 5. 链式注入字段是 JSON 字符串 =====

def test_v1_chain_injection_fields_render_correctly():
    """M1 的 structure_fingerprint + main_axis + core_loop 被注入 prompt。"""
    prompt = render_prompt("m1_talent", _M1_CONTEXT)
    assert "劫财驱动型" in prompt  # structure_fingerprint 文本
    # main_axis / core_loop 是 JSON 字符串整体注入
    assert "劫财" in prompt  # main_axis 的 dominant 值


# 上游各字段的完整形状:写给收信人看的成句正文都带「原句」二字,名字和依据不带
_CHAIN_WITH_PROSE = {
    "main_axis": {"headline": "原句一", "body": "原句二", "dominant": "劫财", "secondary": "伤官",
                  "latent": "正印", "evidence": "劫财权重三"},
    "core_loop": {"headline": "原句三", "from": "劫财", "to": "伤官", "flow": "原句四",
                  "driver": "劫财最重", "leak": "原句五", "evidence": "原句六"},
    "innate": [{"name": "拿主意", "behavior": "原句七", "evidence": "劫财透干", "energy": "gain"},
               {"name": "说清楚", "behavior": "原句八", "evidence": "伤官在时", "energy": "gain"}],
    "defensive": [{"name": "什么都扛", "looks_like": "原句九", "actual_cost": "原句十", "evidence": "日主偏弱"}],
    "threshold": {"environment": {"enables": "原句甲", "suppresses": "原句乙"},
                  "belief": {"limiting_belief": "交出去就会出错", "origin": "原句丙", "ceiling_effect": "原句丁"},
                  "awareness": {"key_moment": "原句戊", "what_to_notice": "原句己"}},
    "leverage": {"point": "把话说清楚", "input": "原句庚", "output": "少返工", "why": "原句辛"},
}


@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
@pytest.mark.parametrize("module", ["m1_talent", "m2_high_low", "m3_system", "m4_health",
                                    "m5_wealth", "m6_dynamics", "m7_manual"])
def test_downstream_prompt_gets_names_and_basis_not_the_reader_text(module: str, language: str):
    """上游写给收信人的成句正文不进下游 prompt,名字和依据进。

    2026-12-25 实测:整份塞进去,DeepSeek 照抄,每本书平均 16 对跨章近似重复句。"""
    ctx = {**_V1_CONTEXTS[module],
           **{k: json.dumps(v, ensure_ascii=False) for k, v in _CHAIN_WITH_PROSE.items()
              if k in REQUIRED_FIELDS[module]}}
    before = dict(ctx)
    prompt = render_prompt(module, ctx, language=language)
    assert "原句" not in prompt, f"{module} 的 prompt 里混进了上游写给收信人的句子"
    kept = {"main_axis": "劫财权重三", "core_loop": "劫财最重", "innate": "伤官在时", "defensive": "什么都扛",
            "threshold": "交出去就会出错", "leverage": "少返工"}
    assert [k for k, v in kept.items() if k in REQUIRED_FIELDS[module] and v not in prompt] == []
    assert ctx == before    # 调用方手里的完整字段不被改动(还要进缓存、下发给客户端)


def test_condense_chain_fields_is_idempotent_and_never_drops_what_it_cannot_read():
    from app.ai.prompts import condense_chain_fields
    full = {k: json.dumps(v, ensure_ascii=False) for k, v in _CHAIN_WITH_PROSE.items()}
    once = condense_chain_fields(full)
    assert condense_chain_fields(once) == once
    assert json.loads(once["innate"])[1] == {"name": "说清楚", "evidence": "伤官在时"}
    # 读不懂的形状原样给下游:不是 JSON、没有一个登记的键、空列表、没登记精简规则的字段
    odd = {"innate": "决断力", "defensive": '[{"title":"硬撑"}]', "main_axis": "[]",
           "leverage": '"把话说清楚"', "one_leverage": "本盘不入常格，引擎不下喜忌结论。留拿主意这一项。"}
    assert condense_chain_fields(odd) == odd


def test_v7_does_not_require_chart():
    """M7 不传 chart(基于 M1-M6 结论的总结),正常渲染。"""
    prompt = render_prompt("m7_manual", _M7_CONTEXT)
    assert "===== 模块 M7" in prompt
    # 注入字段值出现在 prompt 里
    assert "决断力" in prompt  # one_leverage JSON 内文本


# ===== 6. PROMPT_VERSIONS 完整性 =====

def test_v1_prompt_versions_registry_matches_expected():
    """8 个 v1 module 在 PROMPT_VERSIONS 注册,版本 = expected 表。

    v2(2026-09-27):模板内容不变(_v1.md → _v2.md 改名),bump 唯一目的是
    失效双侧已中毒的截断缓存(max_tokens 1024 时代 m1 等长模块输出被拦腰
    截断,半截 JSON 入了后端 SQLite + iOS SwiftData 两层缓存)。改版本须
    同步改名模板文件(加载器按 {module}_v{version}.md 寻址)。
    v3(2026-10-08):m0 单独 bump;此后各模块版本不再统一,断言以 expected
    表为准(原函数名 ..._all_registered_as_2 已名不符实,改名)。
    """
    v1_modules = {
        "m0_structure", "m1_talent", "m2_high_low", "m3_system",
        "m4_health", "m5_wealth", "m6_dynamics", "m7_manual",
    }
    # 各版本 bump 的动机与内容见 backend/app/ai/prompts/CHANGELOG.md
    # (v1 prompt 系统共享一节 + m0_structure 小节),此处只锁当前数值。
    expected = {m: 2 for m in v1_modules}
    expected["m0_structure"] = 15
    expected["m1_talent"] = 10
    expected["m2_high_low"] = 11
    expected["m3_system"] = 10
    expected["m4_health"] = 10
    expected["m5_wealth"] = 9
    expected["m6_dynamics"] = 9
    expected["m7_manual"] = 9
    for module in v1_modules:
        assert module in PROMPT_VERSIONS, f"{module} 未注册 PROMPT_VERSIONS"
        assert PROMPT_VERSIONS[module] == expected[module], (
            f"{module} 期望版本 {expected[module]},实际 {PROMPT_VERSIONS[module]}")


def test_v1_modules_all_registered_in_templates_and_required_fields():
    """8 个 v1 module 的 zh 模板已文件化,且 PROMPT_VERSIONS 指向的现役文件
    存在、非空、可加载;同时登记在 REQUIRED_FIELDS / PROMPT_VERSIONS。

    模板正文只存 prompts/zh/{module}_v{version}.md 一份(TASK-30.7 删掉了
    prompts.py 里逐字节相同的内联常量),这里只锁「现役文件在、能读」,
    内容断言由下方各渲染测试覆盖。
    """
    from pathlib import Path

    from app.ai.prompts import PROMPTS_DIR
    for module in _V1_MODULES:
        path = Path(PROMPTS_DIR) / "zh" / f"{module}_v{PROMPT_VERSIONS[module]}.md"
        assert path.exists(), f"{module} 缺 zh 模板文件 {path}"
        assert _zh_template(module).strip(), f"{module} zh 模板文件为空 {path}"
        assert module in REQUIRED_FIELDS, f"{module} 未注册 REQUIRED_FIELDS"
        assert module in PROMPT_VERSIONS, f"{module} 未注册 PROMPT_VERSIONS"


def test_v1_special_pattern_clause_trigger_scope():
    """v13 从格条款: m1-m7 模板都含条款,触发条件按各模块可见输入分流。

    m1-m6 接 {chart}(看得到 useful_god_candidates),条款以「字段为空」为
    触发;m7 不接 chart(REQUIRED_FIELDS 仅四项上游结论,ModuleDefinitions
    requiredChainFields 同锁),初版条款照抄 m1-m6 的「useful_god_candidates
    为空时适用」= 引用模型看不见的字段——死触发,还会诱导在普通盘上无中生有
    声明从格。v13 双 review 改为凭上游结论声明触发。声明句统一 M0 既有
    规范句「引擎不下喜忌结论」(m0 数据口径节),不得再出「未下」变体——
    同一张从格盘的命书里 M0 章与 M1-M7 章声明必须同文。
    """
    with_chart = [("m1_talent", _zh_template("m1_talent")),
                  ("m2_high_low", _zh_template("m2_high_low")),
                  ("m3_system", _zh_template("m3_system")),
                  ("m4_health", _zh_template("m4_health")),
                  ("m5_wealth", _zh_template("m5_wealth")),
                  ("m6_dynamics", _zh_template("m6_dynamics"))]
    for name, tpl in with_chart:
        assert "从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：" in tpl, (
            f"{name} 缺从格条款(字段为空触发)")
        assert "引擎不下喜忌结论" in tpl, f"{name} 声明句不是规范句"
    # m7:不接盘面,触发改凭上游结论;模板渲染面不得出现 useful_god_candidates
    m7 = _zh_template("m7_manual")
    assert "useful_god_candidates" not in m7, (
        "M7 不接 chart,模板里出现 useful_god_candidates = 引用不可见字段")
    assert "上游任一结论声明过「本盘不入常格」" in m7
    assert "引擎不下喜忌结论" in m7
    # 全模块声明句不得出现「未下」变体(与 M0 规范句一字之差)
    for name, tpl in [*with_chart, ("m7_manual", m7)]:
        assert "引擎未下喜忌结论" not in tpl, f"{name} 声明句出现「未下」变体"


def test_compat_free_paid_zh_files_load():
    """compatibility_free / compatibility_paid 的现役 zh 模板文件存在、可加载。

    T1a 迁移覆盖现役 10 模块(含合盘两个),但上面的断言只遍历 _V1_MODULES——
    合盘模板的文件存在性此前无测试锁定(render 测试只间接覆盖内容)。
    """
    for module in ("compatibility_free", "compatibility_paid"):
        tpl = _zh_template(module)
        # v7(2026-12-21)起开头不再有「大师」身份包装(与设计文档「不得把 AI 润色写成大师解读」
        # 对齐);v9(2026-12-24)直接说清写什么、写给谁看(name_a 可以是「你」也可以是化名)
        assert tpl.startswith("下面是两个人的命盘。请写一份解读，讲他们放在一起会怎么相处，看的角度是「{context_label}」。"), (
            f"{module} zh 模板开头不合预期")
        assert "读的人不懂命理" in tpl, f"{module} zh 模板没说清读者是谁"
        for block in ("【怎么写】", "【写什么】", "【不能写】", "【格式】"):
            assert block in tpl, f"{module} zh 模板缺 {block}"


# ===== 7. 写法约束(2026-12-24 八章重写:没有字数下限、不编场合、通篇称「你」) =====

@pytest.mark.parametrize("module", _V1_MODULES)
@pytest.mark.parametrize("language, required, removed", [
    ("zh", ("不要编场合、对话和数字", "用「你」称呼对方", "别照抄"),
     ("1500-2500", "150-300", "具体场景/案例", "必须带情境")),
    ("zh-hant", ("不要編場合、對話和數字", "用「你」稱呼對方", "別照抄"),
     ("1500-2500", "150-300", "具體場景/案例", "必須帶情境")),
    ("en", ("do not invent occasions, dialogue or numbers", 'the reader is always "you"',
      "do not copy their sentences"),
     ("900-1500 words", "90-180 words", "concrete scenes", "must carry situation")),
])
def test_v1_chapters_ask_for_plain_letter_in_every_language(module, language, required, removed):
    """八章三语:字数下限与「写具体场景」都已删(模型没有的信息,凑字数只能编);
    前面章节的句子不许搬过来(DeepSeek 会照抄上游字段,同一句话在几章里反复出现)。"""
    template = _load_template(module, language, PROMPT_VERSIONS[module])
    assert [s for s in required if s not in template] == []
    assert [s for s in removed if s in template] == []


@pytest.mark.parametrize("module", _V1_MODULES)
def test_v1_templates_address_the_reader_as_you(module):
    """中文字段说明里指收信的人只写「你」,不写「他」,也不写「读者」——模型会照抄。

    2026-12-24 实测:写「他平时会怎么做」,40 章里 16 章整章称呼成「他」;改写「读者」,
    M0 的正文里仍会漏出「读者」两个字。M0 写错之后,后面各章跟着上游字段一路错下去。"""
    for language in ("zh", "zh-hant"):
        template = _load_template(module, language, PROMPT_VERSIONS[module])
        rest = template.replace("不写「他」「她」", "").replace("不寫「他」「她」", "")
        assert [w for w in ("他", "读者", "讀者") if w in rest] == [], language


@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
def test_m6_energy_path_item_does_not_end_with_mechanism(language: str):
    """energy_path 每一项不能以 mechanism 收尾:JSON 写坏了,用户看到的是 503。

    2026-12-25 实测:它排在最后时,模型写到 vulnerability.mechanism 会照着 energy_path 的样子
    直接收尾,漏掉 self_check 或写坏 JSON(180 份里 14 份);挪到中间后 120 份全对。"""
    import re
    template = _load_template("m6_dynamics", language, PROMPT_VERSIONS["m6_dynamics"])
    item = re.search(r'"energy_path": \[\{\{(.+?)\}\}\]', template).group(1)
    assert re.findall(r'"(\w+)": "', item) == ["stage", "mechanism", "gain_or_loss"]


# ===== 8. chart_builder 测试 =====

# 模拟 BaziEngine.calculate() 返回值的完整 snapshot
def _make_snapshot(strength: str = "weak") -> dict:
    return {
        "meta": _CHART_DICT["meta"],
        "pillars": {
            "year":  {"gan_zhi": "庚午", "gan": "庚", "zhi": "午",
                      "gan_element": "metal", "zhi_element": "fire",
                      "hide_gan": ["丁", "己"], "shishen_gan": "七杀",
                      "shishen_zhi": ["正官", "正财"], "nayin": "路旁土",
                      "dishi": "死", "xunkong": "戌亥"},
            "month": {"gan_zhi": "己卯", "gan": "己", "zhi": "卯",
                      "gan_element": "earth", "zhi_element": "wood",
                      "hide_gan": ["乙"], "shishen_gan": "正财",
                      "shishen_zhi": ["劫财"], "nayin": "城头土",
                      "dishi": "病", "xunkong": "申酉"},
            "day":   {"gan_zhi": "甲子", "gan": "甲", "zhi": "子",
                      "gan_element": "wood", "zhi_element": "water",
                      "hide_gan": ["癸"], "shishen_gan": "日主",
                      "shishen_zhi": ["正印"], "nayin": "海中金",
                      "dishi": "沐浴", "xunkong": "戌亥"},
            "hour":  {"gan_zhi": "丁卯", "gan": "丁", "zhi": "卯",
                      "gan_element": "fire", "zhi_element": "wood",
                      "hide_gan": ["乙"], "shishen_gan": "伤官",
                      "shishen_zhi": ["劫财"], "nayin": "炉中火",
                      "dishi": "病", "xunkong": "申酉"},
        },
        "element_balance": {"wood": 2, "fire": 2, "earth": 1, "metal": 1, "water": 2},
        "day_master_strength": strength,
        "useful_god_candidates": ["火", "土"],
        "ten_god_weights": {"比肩": 0, "劫财": 3, "食神": 0, "伤官": 5,
                            "正财": 5, "偏财": 0, "正官": 3, "七杀": 5,
                            "正印": 4, "偏印": 0},
        "luck_pillars": [
            {"gan_zhi": "戊寅", "start_year": 1997, "end_year": 2006,
             "start_age": 7, "end_age": 16},
            {"gan_zhi": "丙子", "start_year": 2017, "end_year": 2026,
             "start_age": 27, "end_age": 36},
        ],
        "current_luck_pillar": {"gan_zhi": "丙子", "start_year": 2017,
                                "end_year": 2026},
        "current_year_pillar": "丙午",
    }


def test_chart_builder_returns_all_v1_schema_keys():
    """build_v1_chart 输出含设计文档 §1 全部 10 个顶层 keys + branch_relations
    + xiji_detail(2026-11-07 借鉴项②③新增,共 12 键)。"""
    chart = build_v1_chart(_make_snapshot())
    expected_keys = {
        "meta", "pillars", "day_master", "ten_gods", "ten_god_weights",
        "five_elements", "useful_god_candidates", "luck_pillars",
        "current_luck", "current_year", "branch_relations", "xiji_detail",
    }
    assert set(chart.keys()) == expected_keys


def test_chart_builder_day_master_aggregates_stem_element_label():
    """day_master 含 stem(日柱天干) + element(中文五行) + strength_label(中文)。"""
    chart = build_v1_chart(_make_snapshot(strength="weak"))
    dm = chart["day_master"]
    assert dm["stem"] == "甲"
    assert dm["element"] == "木"
    assert dm["strength_label"] == "偏弱"
    assert dm["strength_score"] is None  # BaziEngine 未透传 xiji.score


def test_chart_builder_ten_gods_aggregates_stems_and_hidden():
    """ten_gods 含 year/month/hour stem + 各柱 hidden 十神 list。"""
    chart = build_v1_chart(_make_snapshot())
    tg = chart["ten_gods"]
    assert tg["year_stem"] == "七杀"
    assert tg["month_stem"] == "正财"
    assert tg["hour_stem"] == "伤官"
    # hidden.* 是 shishen_zhi 的十神 list
    assert tg["hidden"]["year_branch"] == ["正官", "正财"]
    assert tg["hidden"]["day_branch"] == ["正印"]


def test_chart_builder_five_elements_translated_to_chinese():
    """five_elements 用中文 key(木/火/土/金/水),值来自 ElementBalance。"""
    chart = build_v1_chart(_make_snapshot())
    fe = chart["five_elements"]
    assert fe == {"木": 2, "火": 2, "土": 1, "金": 1, "水": 2}


def test_chart_builder_luck_pillars_split_gan_zhi():
    """luck_pillars 把 gan_zhi '戊寅' 拆为 stem '戊' + branch '寅' + 运神十神。

    运神 = 大运天干对日主(甲)的十神,确定性查表(pillars.SHISHEN_GAN,
    2026-11-07 借鉴项①;期望值手算自表:甲见戊=偏财,甲见丙=食神)。
    """
    chart = build_v1_chart(_make_snapshot())
    lp0 = chart["luck_pillars"][0]
    assert lp0["start_age"] == 7
    assert lp0["stem"] == "戊"
    assert lp0["branch"] == "寅"
    assert lp0["ten_god"] == "偏财"
    lp1 = chart["luck_pillars"][1]
    assert lp1["stem"] == "丙"
    assert lp1["ten_god"] == "食神"


def test_chart_builder_current_luck_split_and_lookup_start_age():
    """current_luck 拆 gan_zhi + 反查 luck_pillars 拿 start_age + 运神十神。"""
    chart = build_v1_chart(_make_snapshot())
    cl = chart["current_luck"]
    assert cl["stem"] == "丙"
    assert cl["branch"] == "子"
    assert cl["start_age"] == 27  # 反查 luck_pillars[1].start_age
    assert cl["ten_god"] == "食神"  # 甲日主见丙(手算自表,不再让 LLM 自推)


def test_chart_builder_current_year_split_string():
    """current_year 把 '丙午' 字符串拆为 stem '丙' + branch '午' + 十神。"""
    chart = build_v1_chart(_make_snapshot())
    cy = chart["current_year"]
    assert cy["stem"] == "丙"
    assert cy["branch"] == "午"
    assert cy["ten_god"] == "食神"


def test_chart_builder_special_pattern_clears_useful_god_candidates():
    """从格命中(special_pattern)→ useful_god_candidates=[] + label='从格特征'。"""
    snapshot = _make_snapshot(strength="special_pattern")
    chart = build_v1_chart(snapshot)
    assert chart["useful_god_candidates"] == []
    assert chart["day_master"]["strength_label"] == "从格特征"


def test_chart_builder_normal_strength_keeps_useful_god_candidates():
    """普通盘(weak/strong/balanced)useful_god_candidates 保留。"""
    for strength in ("weak", "strong", "balanced"):
        chart = build_v1_chart(_make_snapshot(strength=strength))
        assert chart["useful_god_candidates"] == ["火", "土"]
        assert chart["day_master"]["strength_label"] != "从格特征"


def test_chart_builder_missing_key_raises_key_error():
    """snapshot 缺关键字段 → KeyError(不静默填空)。"""
    bad_snapshot = _make_snapshot()
    del bad_snapshot["pillars"]
    with pytest.raises(KeyError):
        build_v1_chart(bad_snapshot)


def test_chart_builder_missing_current_luck_pillar_key_raises_key_error():
    """snapshot 缺 current_luck_pillar key → KeyError(不静默当作 None)。

    覆盖 chart_builder.py 第 132-134 行防御:违反"错误显式传播"的话,
    .get() 会把 schema 缺字段静默吞为 None → current_luck=None 输出。
    """
    bad_snapshot = _make_snapshot()
    del bad_snapshot["current_luck_pillar"]
    with pytest.raises(KeyError, match="current_luck_pillar"):
        build_v1_chart(bad_snapshot)


def test_chart_builder_none_current_year_pillar_raises_value_error():
    """current_year_pillar = None → ValueError(不抛 TypeError)。

    覆盖 chart_builder.py 第 164-167 行防御:models/bazi.py:186 允许
    current_year_pillar: str | None,None 时应显式抛 ValueError,
    而非 len(None) → TypeError(违反 docstring 承诺的 ValueError 契约)。
    """
    bad_snapshot = _make_snapshot()
    bad_snapshot["current_year_pillar"] = None
    with pytest.raises(ValueError, match="None"):
        build_v1_chart(bad_snapshot)


def test_chart_builder_invalid_gan_zhi_length_raises_value_error():
    """gan_zhi 长度 ≠ 2 → ValueError(显式暴露数据不一致)。"""
    snapshot = _make_snapshot()
    snapshot["luck_pillars"][0]["gan_zhi"] = "戊"  # 长度 1,异常
    with pytest.raises(ValueError, match="长度异常"):
        build_v1_chart(snapshot)


# ===== 9. 端到端:chart_builder 输出 → M0 render =====

def test_e2e_chart_builder_to_m0_render():
    """chart_builder 输出 json.dumps 后塞进 M0 context,render 成功。"""
    snapshot = _make_snapshot()
    chart = build_v1_chart(snapshot)
    chart_json = json.dumps(chart, ensure_ascii=False, indent=2)
    prompt = render_prompt("m0_structure", {"chart": chart_json})

    # 八章共用的开头
    assert prompt.startswith("你在给一个不懂命理的人写信")
    # chart 内容注入
    assert "甲" in prompt  # day_master.stem
    assert "偏弱" in prompt  # day_master.strength_label
    # M0 模块 header
    assert "===== 模块 M0" in prompt
    # JSON 输出 schema
    assert "structure_fingerprint" in prompt


def test_render_prompt_canonicalizes_v1_chain_fields():
    """render_prompt 内联链字段规范化(2026-10-08 外评 #9 收口):非 canonical
    形态(带空格分隔 / 键序非 sort_keys)的链字段直调渲染也被收敛——evalkit /
    spike 等直调方与线上 prompt 字节一致,prompt 回归守护栏覆盖线上真实形态。
    修复前规范化只在 API 层(_prepare_prompt_and_key),直调 render_prompt 会把
    evalkit 的默认分隔符形态(带空格)直接嵌进模板。"""
    import hashlib

    # 插入序与 sort_keys 不同 + 默认分隔符(带空格)——双重非 canonical
    spaced = json.dumps(
        {"latent": "正印", "dominant": "劫财"}, ensure_ascii=False)
    canonical = json.dumps(
        {"latent": "正印", "dominant": "劫财"}, ensure_ascii=False,
        sort_keys=True, separators=(",", ":"))
    assert spaced != canonical, "fixture 恰为 canonical 形态,构造失效"
    ctx = dict(_M1_CONTEXT)
    ctx["main_axis"] = spaced

    prompt = render_prompt("m1_talent", ctx, language="zh")
    assert canonical in prompt, "渲染必须内嵌 canonical 形态(键排序+紧凑分隔)"
    assert spaced not in prompt, "非 canonical 序列化形态不得残留进 prompt"
    # 幂等:API 层先规范化再渲染,与直调渲染字节一致(同一 prompt_hash)
    from app.ai.prompts import canonicalize_chain_fields
    pre_canonical = render_prompt(
        "m1_talent", canonicalize_chain_fields("m1_talent", ctx),
        language="zh")
    assert hashlib.sha256(prompt.encode()).hexdigest() == hashlib.sha256(
        pre_canonical.encode()).hexdigest(), "双重规范化必须幂等(字节一致)"


# ===== 运神注入(2026-11-07 借鉴项①,方案 B 后端注入)=====

def test_enrich_fills_ten_gods_golden_values():
    """注入金值:甲日主 → 戊=偏财 / 丙=食神(手算自 SHISHEN_GAN 表,
    构造性 ground truth——表本身即 lunar_python 对盘数据源)。"""
    enriched = json.loads(enrich_v1_chart_ten_gods(CHART_JSON))
    assert enriched["luck_pillars"][0]["ten_god"] == "偏财"
    assert enriched["current_luck"]["ten_god"] == "食神"
    assert enriched["current_year"]["ten_god"] == "食神"


def test_enrich_idempotent_on_build_v1_chart_output():
    """幂等:build_v1_chart 直出(已带值)再注入是字节级 no-op——
    evalkit/spike 直调渲染与线上注入路径因此天然字节一致。"""
    chart_json = json.dumps(build_v1_chart(_make_snapshot()),
                            ensure_ascii=False, indent=2)
    assert enrich_v1_chart_ten_gods(chart_json) == chart_json


def test_enrich_byte_variants_collapse_to_same_form():
    """渲染层归一:解析等价的字节变体注入后字节相同——变体刷行攻击面
    结构性消失的单元锚(集成面的链行对键在 test_interpret_server_context /
    test_translate_birth_chain)。"""
    compact = json.dumps(_CHART_DICT, ensure_ascii=False)
    padded = json.dumps(_CHART_DICT, ensure_ascii=False, indent=4)
    assert compact != padded
    assert enrich_v1_chart_ten_gods(compact) == enrich_v1_chart_ten_gods(padded)


def test_enrich_noop_without_valid_day_master():
    """day_master 缺失 / stem 非十干 → 原样返回不猜(脏数据交 token 验签
    统一拒绝,注入不是安全边界)。"""
    no_dm = json.dumps({"luck_pillars": [{"stem": "戊"}]}, ensure_ascii=False)
    assert enrich_v1_chart_ten_gods(no_dm) == no_dm
    dirty = json.dumps(
        {"day_master": {"stem": "Ω"},
         "luck_pillars": [{"stem": "戊"}]}, ensure_ascii=False)
    assert enrich_v1_chart_ten_gods(dirty) == dirty


def test_enrich_skips_dirty_stem_entries():
    """未验签 chart 的脏 stem 条目跳过不填,不影响其余条目注入。"""
    chart = json.dumps({
        "day_master": {"stem": "甲"},
        "luck_pillars": [{"stem": "戊"}, {"stem": "Ψ"}],
    }, ensure_ascii=False)
    out = json.loads(enrich_v1_chart_ten_gods(chart))
    assert out["luck_pillars"][0]["ten_god"] == "偏财"
    assert "ten_god" not in out["luck_pillars"][1]


def test_enrich_raises_on_drift_value():
    """已有不等值 ten_god(按契约只可能来自服务端 build_v1_chart)→
    显式抛不静默:表与 schema 漂移 = 代码 bug。"""
    chart = json.dumps({
        "day_master": {"stem": "甲"},
        "current_year": {"stem": "丙", "ten_god": "正官"},
    }, ensure_ascii=False)
    with pytest.raises(ValueError, match="漂移"):
        enrich_v1_chart_ten_gods(chart)


def test_enrich_bad_json_raises_decode_error():
    """坏 JSON 原样上抛 json.JSONDecodeError(调用方 translate_context
    defer-to-gate:zh 由验签 403 / en 由 _translate_chart_json 结构化 500)。"""
    with pytest.raises(json.JSONDecodeError):
        enrich_v1_chart_ten_gods("{not json")


def test_translate_context_injects_before_translation():
    """注入必须发生在值翻译之前:zh-hant 请求拿到繁体十神,无简体泄漏
    (若注入挪到 render_prompt/翻译后,这里会是简体「偏财」)。"""
    translated = translate_context(
        {"chart": CHART_JSON}, "zh-hant", "m0_structure")
    chart = json.loads(translated["chart"])
    assert chart["luck_pillars"][0]["ten_god"] == "偏財"
    assert chart["current_year"]["ten_god"] == "食神"


def test_translate_context_zh_path_injects_too():
    """zh 直通分支同样注入(放 _translate_deep_context 会漏掉 zh 请求);
    非 v1 deep module 不注入。"""
    translated = translate_context({"chart": CHART_JSON}, "zh", "m0_structure")
    assert json.loads(translated["chart"])["current_luck"]["ten_god"] == "食神"
    daily = translate_context({"chart": CHART_JSON}, "zh", "daily_fortune")
    assert daily["chart"] == CHART_JSON


def test_prepare_path_prompt_contains_ten_god():
    """路由同款管道(translate_context → render_prompt,与
    _prepare_prompt_and_key / 链走查同一代码路径)渲染出的 M0 prompt
    含确定性运神值——「不再让 LLM 自推十神」的端到端锚点。"""
    prompt = render_prompt(
        "m0_structure",
        translate_context({"chart": CHART_JSON}, "zh", "m0_structure"),
        language="zh",
    )
    assert '"ten_god": "偏财"' in prompt
    assert '"ten_god": "食神"' in prompt


def test_enrich_noop_on_non_dict_top_level():
    """顶层非对象(深嵌套数组构造)原样返回——defer-to-gate:注入层不是
    安全边界,坏 chart 交下游(en _translate_chart_json 结构化 500)。

    深度取 200 而非 1200:Python 3.11 的 json 解码器按 sys.getrecursionlimit()
    (默认 1000)计 C 递归,1200 层在 json.loads 就抛 RecursionError,根本到不了
    被测分支(CI runner 是 3.11,开发 venv / 生产镜像是 3.12——后者 C 层另有更高的
    独立上限,所以本地绿、CI 红,2026-12-17 实测);200 层在两版都低于上限。"""
    deep = "[" * 200 + "]" * 200
    assert enrich_v1_chart_ten_gods(deep) == deep


# ===== 地支关系注入(2026-11-07 借鉴项②,方案 B 复用①管道)=====

def test_analyze_xuziping_sample_chart_golden():
    """徐子平 sample 盘(年午/月巳/日酉/时未):年-时六合 + 巳午未三会火方
    ——与 paipan.py sample_output.txt 逐条对齐(A4 证据复现)。"""
    out = analyze_natal_branch_relations(
        {"year": {"zhi": "午"}, "month": {"zhi": "巳"},
         "day": {"zhi": "酉"}, "hour": {"zhi": "未"}})
    assert out["pairs"] == [{
        "pillars": ["year", "hour"], "branches": ["午", "未"], "type": "六合"}]
    assert out["groups"] == [{
        "pillars": ["year", "month", "hour"],
        "branches": ["巳", "午", "未"], "type": "三会", "element": "火"}]
    assert out["note"] == "四柱地支客观关系;成化与否未判定"


def test_analyze_sanhe_group_with_element_and_chong():
    """申子辰全 → 三合水局;子午并存 → 六冲(组/对并存)。"""
    out = analyze_natal_branch_relations(
        {"year": {"zhi": "申"}, "month": {"zhi": "子"},
         "day": {"zhi": "辰"}, "hour": {"zhi": "午"}})
    assert out["groups"] == [{
        "pillars": ["year", "month", "day"],
        "branches": ["子", "辰", "申"], "type": "三合", "element": "水"}]
    assert out["pairs"] == [{
        "pillars": ["month", "hour"], "branches": ["子", "午"],
        "type": "六冲"}]


def test_analyze_level_double_recording():
    """层级双录:寅巳 pair 记相害,寅巳申全时组层另记三刑;同盘寅申六冲、
    巳申六合各自独立成条(清单陈列,非合盘汇总标签竞争序)。"""
    out = analyze_natal_branch_relations(
        {"year": {"zhi": "寅"}, "month": {"zhi": "巳"},
         "day": {"zhi": "申"}, "hour": {"zhi": "子"}})
    assert {(p["pillars"][0], p["pillars"][1], p["type"]) for p in out["pairs"]} == {
        ("year", "month", "相害"), ("year", "day", "六冲"),
        ("month", "day", "六合")}
    assert out["groups"] == [{
        "pillars": ["year", "month", "day"],
        "branches": ["寅", "巳", "申"], "type": "三刑"}]


def test_analyze_zixing_and_zimao_xing():
    """辰辰重复 → 自刑;子卯 → 相刑;卯辰 → 相害;卯重复(非自刑支)不记。"""
    out = analyze_natal_branch_relations(
        {"year": {"zhi": "辰"}, "month": {"zhi": "辰"},
         "day": {"zhi": "子"}, "hour": {"zhi": "卯"}})
    types = [(p["pillars"][0], p["pillars"][1], p["type"]) for p in out["pairs"]]
    assert ("year", "month", "自刑") in types
    assert ("day", "hour", "相刑") in types
    assert ("month", "hour", "相害") in types  # 辰卯 相害
    assert ("year", "hour", "相害") in types
    assert all(t != ("month", "day", "自刑") for t in types)  # 辰子非自刑


def test_analyze_unknown_hour_and_empty_and_dirty():
    """时柱缺失只算三支;全缺 → None;脏支跳过(交验签拒绝)。"""
    three = analyze_natal_branch_relations(
        {"year": {"zhi": "寅"}, "month": {"zhi": "戌"},
         "day": {"zhi": "申"}, "hour": None})
    assert three["pairs"] == [{
        "pillars": ["year", "day"], "branches": ["寅", "申"], "type": "六冲"}]
    assert analyze_natal_branch_relations({}) is None
    assert analyze_natal_branch_relations(
        {"year": {"zhi": "Ω"}, "hour": {"zhi": "子"}})["pairs"] == []
    # 零关系盘(「无」与「缺」区分):满四柱下不存在零关系组合(暴力验证
    # C(12,4)=495 全空),三支盘存在——子/寅/辰 无任何 pair/group
    zero = analyze_natal_branch_relations(
        {"year": {"zhi": "子"}, "month": {"zhi": "寅"},
         "day": {"zhi": "辰"}, "hour": None})
    assert zero["pairs"] == [] and zero["groups"] == [] and zero["note"]


def test_chart_builder_branch_relations_from_snapshot():
    """build_v1_chart 含 branch_relations(fixture 午/卯/子/卯:子午冲 +
    子卯刑×2,组空)——10 键断言已更新为 11 键(见 schema keys 测试)。"""
    chart = build_v1_chart(_make_snapshot())
    br = chart["branch_relations"]
    assert br is not None
    assert [(p["pillars"], p["type"]) for p in br["pairs"]] == [
        (["year", "day"], "六冲"), (["month", "day"], "相刑"),
        (["day", "hour"], "相刑")]
    assert br["groups"] == []


def test_enrich_branch_relations_golden_idempotent():
    """客户端 chart(无 branch_relations 键)注入;build_v1_chart 直出再过
    一次是字节级 no-op。"""
    client_chart = json.dumps(_CHART_DICT, ensure_ascii=False)
    enriched = json.loads(enrich_v1_chart_branch_relations(client_chart))
    assert enriched["branch_relations"]["note"] == "四柱地支客观关系;成化与否未判定"
    built = json.dumps(build_v1_chart(_make_snapshot()),
                       ensure_ascii=False, indent=2)
    assert enrich_v1_chart_branch_relations(built) == built


def test_enrich_branch_relations_drift_and_defer():
    """漂移 raise(代码 bug 显式);顶层非对象/无 pillars → 原样返回。"""
    drifted = json.dumps({
        "pillars": {"year": {"zhi": "午"}},
        "branch_relations": {"pairs": [], "groups": [], "note": "伪造"}},
        ensure_ascii=False)
    with pytest.raises(ValueError, match="漂移"):
        enrich_v1_chart_branch_relations(drifted)
    assert enrich_v1_chart_branch_relations("[1,2,3]") == "[1,2,3]"
    no_pillars = json.dumps({"day_master": {"stem": "甲"}}, ensure_ascii=False)
    assert enrich_v1_chart_branch_relations(no_pillars) == no_pillars


def test_translate_context_injects_branch_relations_translated():
    """注入的 zh 值随管道译成 zh-hant:三会→三會、注记整句翻译,
    无简体泄漏(次序约束①的回归锚)。"""
    zh = translate_context({"chart": CHART_JSON}, "zh", "m0_structure")
    assert "branch_relations" in json.loads(zh["chart"])
    chart = json.dumps({
        "pillars": {"year": {"zhi": "巳"}, "month": {"zhi": "午"},
                    "day": {"zhi": "未"}, "hour": {"zhi": "子"}}},
        ensure_ascii=False)
    translated = json.loads(translate_context(
        {"chart": chart}, "zh-hant", "m0_structure")["chart"])
    br = translated["branch_relations"]
    assert br["groups"][0]["type"] == "三會"
    assert br["note"] == "四柱地支客觀關係;成化與否未判定"


# ===== 喜用口径分层注入(2026-11-07 借鉴项③,纯暴露不改规则)=====

# 手工盘构造器:金值测试用(xiji_detail 消费 Pillars 模型)
_GAN_EL = {"甲": "wood", "乙": "wood", "丙": "fire", "丁": "fire", "戊": "earth",
           "己": "earth", "庚": "metal", "辛": "metal", "壬": "water", "癸": "water"}
_ZHI_EL = {"子": "water", "丑": "earth", "寅": "wood", "卯": "wood", "辰": "earth",
           "巳": "fire", "午": "fire", "未": "earth", "申": "metal", "酉": "metal",
           "戌": "earth", "亥": "water"}
_HIDE = {"子": ["癸"], "丑": ["己", "癸", "辛"], "寅": ["甲", "丙", "戊"],
         "卯": ["乙"], "辰": ["戊", "乙", "癸"], "巳": ["丙", "庚", "戊"],
         "午": ["丁", "己"], "未": ["己", "丁", "乙"], "申": ["庚", "壬", "戊"],
         "酉": ["辛"], "戌": ["戊", "辛", "丁"], "亥": ["壬", "甲"]}


def _chart_with_pillars(**pillars_gz) -> dict:
    """构造带完整四柱的 chart dict(十神由 ten_god 表从日主确定性推导——
    compute_xiji 链上的 compute_ten_god_weights 校验 shishen 合法性,
    占位假值会 ValueError,引擎防御恰好由本构造器绕不过)。"""
    from app.engine.pillars import ten_god

    chart = dict(_CHART_DICT)
    day_gz = pillars_gz["day"]
    day_gan = day_gz[0]
    pillars = {}
    for key, gz in pillars_gz.items():
        if gz is None:
            pillars[key] = None
            continue
        pillars[key] = {
            "gan_zhi": gz, "gan": gz[0], "zhi": gz[1],
            "gan_element": _GAN_EL[gz[0]], "zhi_element": _ZHI_EL[gz[1]],
            "hide_gan": _HIDE[gz[1]],
            "shishen_gan": ("日主" if key == "day"
                            else ten_god(day_gan, gz[0])),
            "shishen_zhi": [ten_god(day_gan, h) for h in _HIDE[gz[1]]],
            "nayin": "测", "dishi": "测", "xunkong": "测",
        }
    chart["pillars"] = pillars
    return chart


def test_xiji_detail_strong_with_tiaoshou_dual_source():
    """甲木日主子月身强:火同时是扶抑(食伤)与调候(暖局)方向——标调候
    (更具体的口径);note 声明冲突优先级。"""
    from app.engine.pillars import compute_element_balance
    from app.engine.xiji import compute_xiji, xiji_detail
    from app.models.bazi import Pillar, Pillars

    def model(chart):
        return Pillars(**{
            k: Pillar(**v) if isinstance(v, dict) else None
            for k, v in chart["pillars"].items()})

    chart = _chart_with_pillars(year="庚午", month="丙子",
                                day="甲寅", hour="甲子")
    pl = model(chart)
    result = compute_xiji(pl, compute_element_balance(pl))
    assert result.day_master_strength == "strong"
    assert result.favorable_elements == ["火", "土", "金"]
    detail = xiji_detail(result, pl)
    assert detail["method"] == "扶抑+调候"
    assert detail["favorable"] == [
        {"element": "火", "source": "调候", "reason": "严寒月调候,暖局为先"},
        {"element": "土", "source": "扶抑", "reason": "财星耗身"},
        {"element": "金", "source": "扶抑", "reason": "官杀制身"}]
    assert detail["unfavorable"] == [
        {"element": "木", "source": "扶抑", "reason": "身旺忌比劫助身"},
        {"element": "水", "source": "扶抑", "reason": "身旺忌印再生身"}]
    assert detail["note"] == "调候与扶抑冲突时以调候为先"


def test_xiji_detail_weak_direction_reasons():
    """戊土日主子月身弱(v2 口径:月令正财失令,全局仅时支申中余气微根,
    年月日支皆无根、天干无比劫印):比劫帮身/印星生扶 + 忌克泄耗三件套;
    调候火已在喜(印),不产生移位。"""
    from app.engine.pillars import compute_element_balance
    from app.engine.xiji import compute_xiji, xiji_detail
    from app.models.bazi import Pillar, Pillars

    chart = _chart_with_pillars(year="甲子", month="甲子",
                                day="戊子", hour="庚申")
    pl = Pillars(**{k: Pillar(**v) for k, v in chart["pillars"].items()})
    result = compute_xiji(pl, compute_element_balance(pl))
    assert result.day_master_strength == "weak"
    detail = xiji_detail(result, pl)
    assert detail["favorable"] == [
        {"element": "土", "source": "扶抑", "reason": "比劫帮身"},
        {"element": "火", "source": "调候", "reason": "严寒月调候,暖局为先"}]
    assert detail["unfavorable"] == [
        {"element": "金", "source": "扶抑", "reason": "食伤泄身"},
        {"element": "水", "source": "扶抑", "reason": "财星耗身"},
        {"element": "木", "source": "扶抑", "reason": "官杀克身"}]


def test_xiji_detail_special_and_unknown_return_none():
    """从格/时辰未知 → None(喜忌留空,模板诚实降级条款接管);
    三甲克戊盘命中从格检测(引擎 D3 行为,非本批改动)。"""
    from app.engine.pillars import compute_element_balance
    from app.engine.xiji import compute_xiji, xiji_detail
    from app.models.bazi import Pillar, Pillars

    congge = _chart_with_pillars(year="甲寅", month="甲子",
                                 day="戊午", hour="甲寅")
    pl = Pillars(**{k: Pillar(**v) for k, v in congge["pillars"].items()})
    result = compute_xiji(pl, compute_element_balance(pl))
    assert result.day_master_strength == "special_pattern"
    assert xiji_detail(result, pl) is None
    unknown = _chart_with_pillars(year="庚午", month="丙子",
                                  day="甲寅", hour=None)
    result2 = compute_xiji(
        Pillars(**{k: (Pillar(**v) if isinstance(v, dict) else None)
                   for k, v in unknown["pillars"].items()}),
        compute_element_balance(
            Pillars(**{k: (Pillar(**v) if isinstance(v, dict) else None)
                       for k, v in unknown["pillars"].items()})))
    assert result2.day_master_strength == "unknown_hour"
    assert xiji_detail(result2, Pillars(**{
        k: (Pillar(**v) if isinstance(v, dict) else None)
        for k, v in unknown["pillars"].items()})) is None


def test_enrich_xiji_detail_golden_and_idempotent():
    """客户端 chart(无 xiji_detail)注入;build_v1_chart 直出再过一次字节级
    no-op;chart 期望与重算一致(本测试的 chart 由同引擎金值构造)。"""
    from app.engine.pillars import compute_element_balance
    from app.engine.xiji import compute_xiji
    from app.models.bazi import Pillar, Pillars

    chart = _chart_with_pillars(year="庚午", month="丙子",
                                day="甲寅", hour="甲子")
    pl = Pillars(**{k: Pillar(**v) for k, v in chart["pillars"].items()})
    result = compute_xiji(pl, compute_element_balance(pl))
    chart["day_master"]["strength_label"] = "偏旺"
    chart["useful_god_candidates"] = list(result.favorable_elements)
    client_json = json.dumps(chart, ensure_ascii=False)
    enriched = json.loads(enrich_v1_chart_xiji_detail(client_json))
    assert enriched["xiji_detail"]["method"] == "扶抑+调候"
    assert enriched["xiji_detail"]["favorable"][0]["source"] == "调候"
    built = json.dumps(build_v1_chart(_make_snapshot()),
                       ensure_ascii=False, indent=2)
    assert enrich_v1_chart_xiji_detail(built) == built


def test_enrich_xiji_detail_skew_and_drift_and_defer():
    """重算与 chart 期望不一致 → 降级跳过(前向兼容,不 raise);
    已有不等值 → 漂移 raise;顶层非对象/缺 pillars → 原样返回。"""
    chart = _chart_with_pillars(year="庚午", month="丙子",
                                day="甲寅", hour="甲子")
    chart["day_master"]["strength_label"] = "偏弱"  # 与重算(strong)不一致
    chart["useful_god_candidates"] = ["水"]
    skewed = json.dumps(chart, ensure_ascii=False)
    assert enrich_v1_chart_xiji_detail(skewed) == skewed
    # 漂移分支要求重算成功(pillars 合法且与期望一致)而已有值不等——
    # 用金值盘 + 伪造 xiji_detail 构造
    drift_chart = _chart_with_pillars(year="庚午", month="丙子",
                                      day="甲寅", hour="甲子")
    drift_chart["day_master"]["strength_label"] = "偏旺"
    from app.engine.pillars import compute_element_balance
    from app.engine.xiji import compute_xiji
    from app.models.bazi import Pillar, Pillars
    pl = Pillars(**{k: (Pillar(**v) if isinstance(v, dict) else None)
                    for k, v in drift_chart["pillars"].items()})
    drift_chart["useful_god_candidates"] = list(
        compute_xiji(pl, compute_element_balance(pl)).favorable_elements)
    drift_chart["xiji_detail"] = {"method": "伪造"}
    with pytest.raises(ValueError, match="漂移"):
        enrich_v1_chart_xiji_detail(
            json.dumps(drift_chart, ensure_ascii=False))
    assert enrich_v1_chart_xiji_detail("[1]") == "[1]"
    no_pillars = json.dumps({"day_master": {"stem": "甲"}}, ensure_ascii=False)
    assert enrich_v1_chart_xiji_detail(no_pillars) == no_pillars


def test_translate_context_injects_xiji_detail_translated():
    """注入的 zh 值随管道译成 zh-hant:調候/嚴寒月調候 无简体泄漏。"""
    from app.engine.pillars import compute_element_balance
    from app.engine.xiji import compute_xiji
    from app.models.bazi import Pillar, Pillars

    chart = _chart_with_pillars(year="庚午", month="丙子",
                                day="甲寅", hour="甲子")
    pl = Pillars(**{k: Pillar(**v) for k, v in chart["pillars"].items()})
    result = compute_xiji(pl, compute_element_balance(pl))
    chart["day_master"]["strength_label"] = "偏旺"
    chart["useful_god_candidates"] = list(result.favorable_elements)
    translated = json.loads(translate_context(
        {"chart": json.dumps(chart, ensure_ascii=False)},
        "zh-hant", "m0_structure")["chart"])
    detail = translated["xiji_detail"]
    assert detail["favorable"][0] == {
        "element": "火", "source": "調候", "reason": "嚴寒月調候,暖局為先"}
    assert detail["method"] == "扶抑+調候"
