"""promo-site 对 backend spikes helper 的冻结副本。

复制自 backend/spikes/prompt_validation/(基线 96091cf):
- run_spike.py:_ELEMENT_ZH / _element_to_zh / _gender_to_zh / build_bazi_deep_context
- run_v1_chain_spike.py:_build_chart_json / _call_module

backend/spikes/ 已冻结为历史实验(见 backend/spikes/README.md,TASK-30.4),
现役代码不再 import 它;promo 仍需要这几个函数,故原样冻结到本文件——
函数体一字未改,只改了 import 来源。本文件不再与 backend/spikes/ 同步;
backend 的 render_prompt / build_v1_chart 等演进仍实时生效(这里 import 的是
backend 现役模块,冻结的只是这三个编排函数)。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

# 自包含 sys.path 注入(与 v1_chain.py 同款;若 main.py 已注入则幂等)
_PROMO_ROOT = Path(__file__).resolve().parent
_BACKEND_ROOT = _PROMO_ROOT.parent.parent / "backend"
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))
# JWT_SECRET_KEY 占位符(若 main.py 已经设过则不覆盖)
if not os.environ.get("JWT_SECRET_KEY"):
    os.environ["JWT_SECRET_KEY"] = "promo-site-dev-not-used"

from app.ai.client import AIClient  # noqa: E402,401
from app.ai.prompts import render_prompt  # noqa: E402
from app.config import resolve_temperature  # noqa: E402
from app.engine.chart_builder import build_v1_chart  # noqa: E402
from evalkit.checks.deterministic import validate_v1_module_output  # noqa: E402
from evalkit.llm_json import parse_llm_json  # noqa: E402


# ---------- 以下原样复制自 backend/spikes/prompt_validation/run_spike.py ----------

_ELEMENT_ZH = {"wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水"}

def _element_to_zh(element: str) -> str:
    """五行英文 → 中文。未知值原样返回(不吞,便于排障)。"""
    return _ELEMENT_ZH.get(element, element)

def _gender_to_zh(gender: str) -> str:
    return "男" if gender == "male" else "女"

def build_bazi_deep_context(
    engine_result: dict[str, Any],
    birth: datetime,
    gender: str,
    longitude: float,
) -> dict[str, Any]:
    """从 BaziEngine.calculate() 输出构建 bazi_deep prompt context。

    必须覆盖后端 REQUIRED_FIELDS["bazi_deep"] 全部 40 个字段。
    与 iOS PromptContextBuilder.build() 逻辑一致。
    """
    p = engine_result["pillars"]
    true_solar_time: datetime = engine_result["true_solar_time"]
    true_solar_str = true_solar_time.strftime("%Y-%m-%d %H:%M")

    # 神煞列表格式:name(position) 、 name(position)
    shensha_items = engine_result["shensha"]
    if shensha_items:
        shensha_list = "、".join(
            f"{s['name']}({s['position']})" for s in shensha_items
        )
    else:
        shensha_list = "无"

    # 五行统计
    eb = engine_result["element_balance"]
    element_balance = f"木:{eb['wood']} 火:{eb['fire']} 土:{eb['earth']} 金:{eb['metal']} 水:{eb['water']}"

    # 喜忌
    favorable = engine_result["favorable_elements"]
    unfavorable = engine_result["unfavorable_elements"]
    favorable_str = "、".join(_element_to_zh(e) for e in favorable) if favorable else ""
    unfavorable_str = "、".join(_element_to_zh(e) for e in unfavorable) if unfavorable else ""

    # 当前柱
    current_luck = engine_result.get("current_luck_pillar")
    current_luck_str = current_luck["gan_zhi"] if current_luck else "未排"
    current_year_str = engine_result.get("current_year_pillar") or "未排"

    return {
        "gender": _gender_to_zh(gender),
        "city": f"经度 {longitude}",
        "true_solar_time": true_solar_str,
        # 年柱
        "year_gan": p["year"]["gan"],
        "year_zhi": p["year"]["zhi"],
        "year_gan_element": _element_to_zh(p["year"]["gan_element"]),
        "year_zhi_element": _element_to_zh(p["year"]["zhi_element"]),
        "year_shishen_gan": p["year"]["shishen_gan"],
        "year_hide_gan": ", ".join(p["year"]["hide_gan"]),
        # 月柱
        "month_gan": p["month"]["gan"],
        "month_zhi": p["month"]["zhi"],
        "month_gan_element": _element_to_zh(p["month"]["gan_element"]),
        "month_zhi_element": _element_to_zh(p["month"]["zhi_element"]),
        "month_shishen_gan": p["month"]["shishen_gan"],
        "month_hide_gan": ", ".join(p["month"]["hide_gan"]),
        # 日柱
        "day_gan": p["day"]["gan"],
        "day_zhi": p["day"]["zhi"],
        "day_gan_element": _element_to_zh(p["day"]["gan_element"]),
        "day_shishen_zhi": ", ".join(p["day"]["shishen_zhi"]),
        "day_hide_gan": ", ".join(p["day"]["hide_gan"]),
        # 时柱
        "hour_gan": p["hour"]["gan"],
        "hour_zhi": p["hour"]["zhi"],
        "hour_gan_element": _element_to_zh(p["hour"]["gan_element"]),
        "hour_zhi_element": _element_to_zh(p["hour"]["zhi_element"]),
        "hour_shishen_gan": p["hour"]["shishen_gan"],
        "hour_hide_gan": ", ".join(p["hour"]["hide_gan"]),
        # 纳音
        "year_nayin": p["year"]["nayin"],
        "month_nayin": p["month"]["nayin"],
        "day_nayin": p["day"]["nayin"],
        "hour_nayin": p["hour"]["nayin"],
        # 命宫
        "ming_gong": engine_result["ming_gong"]["gan_zhi"],
        "ming_gong_nayin": engine_result["ming_gong"]["nayin"],
        # 神煞 / 五行
        "shensha_list": shensha_list,
        "element_balance": element_balance,
        # 喜忌
        "day_master_strength": engine_result["day_master_strength"],
        "favorable_elements": favorable_str,
        "unfavorable_elements": unfavorable_str,
        "tiaoshou_applied": str(engine_result["tiaoshou_applied"]),
        # 当前柱
        "current_luck_pillar": current_luck_str,
        "current_year_pillar": current_year_str,
    }


# ---------- 以下原样复制自 backend/spikes/prompt_validation/run_v1_chain_spike.py ----------

def _build_chart_json(engine_result: dict[str, Any]) -> str:
    """build_v1_chart + json.dumps(ensure_ascii=False, indent=2)。"""
    chart_dict = build_v1_chart(engine_result)
    return json.dumps(chart_dict, ensure_ascii=False, indent=2)

async def _call_module(
    *,
    module: str,
    context: dict[str, Any],
    ai_client: AIClient,
    dry_run: bool,
) -> tuple[str, dict[str, Any] | None, list[str]]:
    """单模块调用:render_prompt → LLM → parse → validate。

    Returns:
        (rendered_prompt, parsed_json, validation_failures)
        dry_run 模式下 parsed_json=None,failures=[]
    """
    rendered = render_prompt(module, context)
    if dry_run:
        return rendered, None, []

    temperature = resolve_temperature(module)
    response = await ai_client.interpret(rendered, temperature=temperature)

    try:
        parsed = parse_llm_json(response)
    except ValueError as e:
        return rendered, None, [f"JSON 解析失败: {e}"]

    failures = validate_v1_module_output(module, parsed)
    return rendered, parsed, failures
