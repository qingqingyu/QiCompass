"""线上章节 prompt 与评测机渲染逐字节相等(D6,TASK-32.1)。

D6 拍板:命盘 JSON 只留 `build_v1_chart` 一个生成函数(`chapter_chart_json`),链字段
用同一条规范化(`canonical_chain_value`)、同一条契约校验(`validate_chain_fields`)。
本文件锁「组装代码只有一份,评测机直接调用」的三个面:

1. M0(只有盘):同一张盘,线上组装渲染 == 评测机渲染(普通盘 + 从格盘;从格盘
   `xiji_detail` 键的存在性是当年两套实现唯一的实质内容差异)
2. M1–M7(盘 + 链字段):给定同一组固定上游输出,评测机写回(`_write_back_chain_ctx`)
   后渲染 == 线上服务端组装渲染
3. 链字段违约:评测机记 error(「线上会 503」),不再用 `{}` / `[]` 兜底继续

线上侧直接调用组装与渲染函数(与生成同一条路径:translate_context → render_prompt,
language="zh" 即评测机口径;en / zh-hant 的翻译在评测机不存在,不在本文件范围)。
"""

from __future__ import annotations

import json

import pytest

from app.api.interpret.output_contracts import (
    canonical_chain_value,
    validate_chain_fields,
)
from app.errors import AIProviderError
from app.context_assembler import chapter_chart_context, chapter_chart_json
from app.engine.term_translations import translate_context
from app.ai.prompts import render_prompt

# 固定上游输出(过 validate_chain_fields 的真实形状;与 tests/test_translate_birth_chain
# 的生成夹具同源口径:递归同构、中文值)
FIXTURE_OUTPUTS: dict[str, dict] = {
    "m0_structure": {
        "structure_fingerprint": "七杀驱动的高压结构",
        "main_axis": {"dominant": "七杀", "evidence": "年柱透七杀"},
        "core_loop": {"from": "七杀", "to": "偏财", "flow": "压力转化为产出", "n": 2},
    },
    "m1_talent": {
        "innate": [{"name": "抗压转化", "behavior": "高压下稳定输出"}],
        "defensive": [{"name": "过度自律", "looks_like": "可靠"}],
        "one_leverage": "把压力转化为产出",
    },
    "m2_high_low": {
        "threshold": {"environment": {"enables": "自主空间", "suppresses": "层层审批"}},
        "switch_actions": ["每周复盘一次"],
        "high_config": {"portrait": "输出稳定"},
    },
    "m3_system": {
        "ideal_life_structure": {"mode": "小步快跑"},
        "environment_checklist": ["日照"],
    },
    "m6_dynamics": {"leverage": {"point": "七杀压力", "risk": "过载"}},
}
CHAIN_PRODUCERS = ("m0_structure", "m1_talent", "m2_high_low", "m3_system", "m6_dynamics")

# 评测机对 M4 / M5 注入的固定用户输入(evalkit/runner.py::_M4_USER_INPUT / _M5_USER_INPUT)
M4_INPUTS = {"age": 32, "current_concern": "长期加班,睡眠质量差"}
M5_INPUTS = {"assets_summary": "中等收入,有些积蓄,无房产", "preference": "平衡(中等风险)"}


def _evalkit_chain_ctx(result: dict) -> dict:
    """按评测机的写回顺序从固定输出构造 chain_ctx(chart + canonical 链字段)。"""
    from evalkit.runner import _write_back_chain_ctx

    chain_ctx: dict = {"chart": chapter_chart_json(result)}
    for module in CHAIN_PRODUCERS:
        assert _write_back_chain_ctx(chain_ctx, module, FIXTURE_OUTPUTS[module]) is None
    return chain_ctx


def _online_prompt(module: str, chain_ctx: dict) -> str:
    """线上渲染路径:context(zh wire)→ translate_context → render_prompt。"""
    translated = translate_context(dict(chain_ctx), "zh", module)
    return render_prompt(module, translated, language="zh")


@pytest.mark.parametrize("label, birth", [
    ("normal", "1990-03-15T14:30"),
    ("special", "1903-12-01T00:30"),  # 从格盘:build_v1_chart 带 xiji_detail=null
])
def test_m0_prompt_online_equals_evalkit(birth, label):
    """同一张盘:M0 的 prompt 只含命盘 JSON,线上与评测机必须逐字节相同。"""
    from app.context_assembler import compute_chart
    from app.models.bazi import BaziCalculateRequest

    result = compute_chart(BaziCalculateRequest(
        birth_datetime=__import__("datetime").datetime.fromisoformat(birth),
        timezone="Asia/Shanghai", gender="male", longitude=116.41, latitude=39.9,
        hour_known=True))
    if label == "special":
        assert result["day_master_strength"] == "special_pattern"
    online = _online_prompt("m0_structure", chapter_chart_context(result))
    from evalkit.runner import _build_chart_json

    evalkit = render_prompt("m0_structure", {"chart": _build_chart_json(result)})
    assert online == evalkit
    # 从格盘的实质差异锁定:直出口径带 xiji_detail 键且为 null(旧镜像没有该键,
    # 评测机当年写 null、线上缺键——内容层面的唯一实质差异,TASK-31 附录 D)
    if label == "special":
        assert json.loads(chapter_chart_json(result))["xiji_detail"] is None


def test_chain_prompt_online_equals_evalkit_for_downstream_modules():
    """给定同一组 M0–M6 固定输出:M1–M7 的 prompt 线上 == 评测机(含 M4 / M5 的固定输入)。"""
    from app.context_assembler import compute_chart
    from app.models.bazi import BaziCalculateRequest

    result = compute_chart(BaziCalculateRequest(
        birth_datetime=__import__("datetime").datetime(1990, 3, 15, 14, 30),
        timezone="Asia/Shanghai", gender="male", longitude=116.41, latitude=39.9,
        hour_known=True))
    chain_ctx = _evalkit_chain_ctx(result)

    for module in ("m1_talent", "m2_high_low", "m3_system", "m6_dynamics", "m7_manual"):
        online = _online_prompt(module, chain_ctx)
        evalkit = render_prompt(module, dict(chain_ctx))
        assert online == evalkit, module

    for module, inputs in (("m4_health", M4_INPUTS), ("m5_wealth", M5_INPUTS)):
        context = dict(chain_ctx)
        context.update(inputs)
        online = _online_prompt(module, context)
        evalkit = render_prompt(module, dict(context))
        assert online == evalkit, module


def test_chain_field_violation_is_error_not_fallback():
    """链字段违约:写回返回「线上会 503」的错误文案,chain_ctx 不被兜底值污染。"""
    from evalkit.runner import _write_back_chain_ctx

    chain_ctx: dict = {"chart": "{}"}
    broken = {**FIXTURE_OUTPUTS["m1_talent"]}
    del broken["one_leverage"]  # 缺下游消费的字段
    error = _write_back_chain_ctx(chain_ctx, "m1_talent", broken)
    assert error is not None and "线上会 503" in error
    assert "innate" not in chain_ctx and "defensive" not in chain_ctx

    with pytest.raises(AIProviderError):
        validate_chain_fields("m1_talent", broken)

    # 无下游的模块不写回也不校验(与线上契约失败路径的边界一致)
    assert _write_back_chain_ctx(chain_ctx, "m7_manual", {"manual": "x"}) is None


def test_canonical_chain_values_shared_by_both_sides():
    """写回值 = canonical_chain_value(与线上链字段选行同一条规范化)。"""
    from evalkit.runner import _write_back_chain_ctx

    chain_ctx: dict = {"chart": "{}"}
    assert _write_back_chain_ctx(chain_ctx, "m0_structure", FIXTURE_OUTPUTS["m0_structure"]) is None
    assert chain_ctx["structure_fingerprint"] == canonical_chain_value(
        FIXTURE_OUTPUTS["m0_structure"]["structure_fingerprint"])
    assert chain_ctx["main_axis"] == json.dumps(
        FIXTURE_OUTPUTS["m0_structure"]["main_axis"], sort_keys=True,
        ensure_ascii=False, separators=(",", ":"))
