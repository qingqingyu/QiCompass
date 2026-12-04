#!/usr/bin/env python3
"""prompt 一致性校验:backend ↔ promo-site ↔ iOS 模块清单(方案 A,2026-08-13 拍板)。

单一事实源:backend `REQUIRED_FIELDS` / `PROMPT_VERSIONS`(iOS 与 promo-site 都是消费者)。
背景:prompt 文本全在 backend 渲染,天然一致;但**上下文字段**有两份实现(backend
`context_assembler` 服务端组装器 / promo Python builder),v1 module 清单在 backend 与
iOS 各写一遍——本脚本拦这两类漂移。iOS 自 D4 B1 S4(2026-12-04)起不再组装 context
(`PromptContextBuilder` 已删),只剩模块清单一侧参与比对。

比对规则:
  1. 合盘 / 每日 context 字段:REQUIRED_FIELDS[module] ⊆ 组装器输出键(缺失 = FAIL);
     同时比对 promo builder 的输出键。组装器多出的字段只 WARN(允许展示用扩展字段)
  2. v1 module ID 集合:backend PROMPT_VERSIONS(m*) = iOS ModuleDefinitions = promo v1_chain(不相等 = FAIL)
  3. v1 链式字段:REQUIRED_FIELDS(m*) 减固定集(chart/structure_fingerprint/
     M4/M5 用户输入)= iOS ModuleID.requiredChainFields(不相等 = FAIL)。
     背景(2026-09-25 真机 m1 必 422 事故):链式字段由 iOS 从上游模块输出
     提取后注入 context,此前规则 1 显式跳过 v1 模块 → 清单漂移无人拦截。

用法:
    python3 tools/check_prompt_sync.py          # 在 repo 根执行
退出码:0 = 全部一致;1 = 有 FAIL;2 = 脚本自身错误(文件缺失等)。

注意:promo-site 在 tmp/(gitignore),CI 里不存在 → 打 SKIP 不失败;本地开发应存在。
"""

from __future__ import annotations

import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
PROMO = ROOT / "tmp" / "promo-site"

# ---------- backend 事实源(import;需先垫 JWT 占位,原因同 promo-site main.py) ----------

sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET_KEY", "prompt-sync-check-not-used")

# venv 定位统一走 tools/backend_python.py:非 venv 解释器自动切换 backend venv 再 import 后端
sys.path.insert(0, str(ROOT / "tools"))
from backend_python import ensure_backend_python  # noqa: E402

ensure_backend_python()

from app.ai.prompts import PROMPT_VERSIONS, REQUIRED_FIELDS  # noqa: E402
from app.context_assembler import compat_context, compute_chart, daily_context  # noqa: E402
from app.models.bazi import BaziCalculateRequest  # noqa: E402

# ---------- 提取器 ----------

def _slice(text: str, start: str, end: str | None) -> str:
    i = text.index(start)
    j = text.index(end) if end else len(text)
    return text[i:j]


# 组装器自检用盘(与 promo_runtime_keys 同两张盘:确定性引擎,同盘同输出)
_BIRTH_A = BaziCalculateRequest(
    birth_datetime=datetime(1990, 1, 15, 11, 0), timezone="Asia/Shanghai", gender="male",
    longitude=116.41, zi_hour_rule="zi_next_day")
_BIRTH_B = BaziCalculateRequest(
    birth_datetime=datetime(1992, 6, 20, 15, 0), timezone="Asia/Shanghai", gender="female",
    longitude=121.47, zi_hour_rule="zi_next_day")


def assembler_runtime_keys() -> dict[str, set[str]]:
    """运行时调用服务端组装器,取合盘 / 每日 context 的真实输出键集(无 AI 调用)。"""
    compat_ctx, _ = compat_context(
        req_a=_BIRTH_A, req_b=_BIRTH_B, context="general", name_a="A", name_b="B")
    compat_keys = set(compat_ctx)
    daily_keys = set(daily_context(
        result=compute_chart(_BIRTH_A), target_date=date(2026, 8, 13)))
    return {"compatibility": compat_keys, "daily_fortune": daily_keys}


def promo_runtime_keys() -> dict[str, set[str]] | None:
    """运行时调用 promo 的三个 context builder,取真实输出键集。

    不用静态正则:promo builder 用 helper 函数/spike 透传/f-string 拼键
    (如 f"{k}_a"),静态提取会大面积假阳性。BaziEngine 确定性,同盘同输出,
    无 AI 调用。对齐 promo main.py 的调用方式(含 _chart_dict_to_payload 逻辑)。
    """
    if not (PROMO / "context_builder.py").exists():
        return None
    sys.path.insert(0, str(PROMO))

    from datetime import date, datetime, timedelta, timezone

    from app.engine.bazi_engine import BaziEngine
    from app.engine.compatibility import compute_compatibility
    from app.engine.daily_fortune import compute_daily_fortune
    from app.models.compatibility import CompatibilityRequest
    from app.models.daily_fortune import ChartPayload
    from context_builder import build_compat_context, build_daily_context

    def to_payload(chart: dict) -> ChartPayload:
        p = chart["pillars"]
        return ChartPayload(
            day_master=p["day"]["gan"],
            day_master_element=p["day"]["gan_element"],
            day_master_strength=chart["day_master_strength"],
            favorable_elements=chart["favorable_elements"],
            unfavorable_elements=chart["unfavorable_elements"],
            four_pillars={
                pos: {"gan": p[pos]["gan"], "zhi": p[pos]["zhi"]}
                for pos in ("year", "month", "day", "hour")
            },
            luck_pillars=chart["luck_pillars"],
            calc_rule_snapshot=chart.get("calc_rule_snapshot"),
        )

    engine = BaziEngine()
    tz = timezone(timedelta(hours=8))
    birth_a = datetime(1990, 1, 15, 11, 0, tzinfo=tz)
    birth_b = datetime(1992, 6, 20, 15, 0, tzinfo=tz)
    chart_a = engine.calculate(
        birth=birth_a, gender="male", longitude=116.41, zi_hour_rule="zi_next_day",
    )
    chart_b = engine.calculate(
        birth=birth_b, gender="female", longitude=121.47, zi_hour_rule="zi_next_day",
    )

    compat_resp = compute_compatibility(req=CompatibilityRequest(
        person_a_hash=chart_a["content_hash"],
        person_b_hash=chart_b["content_hash"],
        chart_payload_a=to_payload(chart_a),
        chart_payload_b=to_payload(chart_b),
        context="general",
    ))
    compat_keys = set(build_compat_context(
        chart_a, chart_b, compat_resp,
        birth_a, birth_b, "male", "female", 116.41, 121.47,
        context_label_key="general", city_a="北京", city_b="上海",
    ))

    target = date(2026, 8, 13)
    daily_resp = compute_daily_fortune(
        chart_hash=chart_a["content_hash"],
        target_date=target,
        chart_payload=to_payload(chart_a),
    )
    daily_keys = set(build_daily_context(chart_a, daily_resp, target))

    return {
        "compatibility": compat_keys,
        "daily_fortune": daily_keys,
    }


def ios_v1_modules() -> set[str]:
    text = (ROOT / "ios/QiCompass/QiCompass/Models/ModuleDefinitions.swift").read_text()
    return set(re.findall(r'=\s*"(m\d_[a-z_]+)"', text))


def ios_chain_fields() -> dict[str, set[str]]:
    """提取 iOS ModuleID.requiredChainFields(case .mN: return [...])。

    与规则 ③ 配套:backend REQUIRED_FIELDS(m*) 减固定集必须与本清单相等,
    防 v1 链式字段清单漂移(2026-09-25 m1 真机必 422 的根因类别)。
    """
    path = ROOT / "ios/QiCompass/QiCompass/Models/ModuleDefinitions.swift"
    text = path.read_text()
    ids = dict(re.findall(r'case (m\d) = "(m\d_[a-z_]+)"', text))
    # 注意:不能复用 _slice(它的 end 标记从全文找,会命中属性之前的闭括号);
    # 这里从 start 起找本属性块的闭括号(4 空格缩进),切出 switch 体。
    start = text.index("var requiredChainFields")
    end = text.index("\n    }", start)
    block = text[start:end]
    fields: dict[str, set[str]] = {}
    for short, literal in re.findall(r'case \.(m\d):\s*return \[([^\]]*)\]', block):
        if short not in ids:
            # 手误防线:switch 里出现 enum 未登记的 case → 显式报错而非
            # 未捕获 KeyError traceback(top-level 捕 ValueError,exit 2 带清晰消息)
            raise ValueError(
                f"ModuleDefinitions.swift: requiredChainFields 出现 case .{short} "
                f"但 enum 未登记该模块(检查 case 声明)"
            )
        fields[ids[short]] = {
            s.strip().strip('"') for s in literal.split(",") if s.strip()
        }
    return fields


def promo_v1_modules() -> set[str] | None:
    f = PROMO / "v1_chain.py"
    if not f.exists():
        return None
    return set(re.findall(r'"(m\d_[a-z_]+)":\s*\{', f.read_text()))


# ---------- 主流程 ----------

# REQUIRED_FIELDS 键 → builder 组名(builders / promo_runtime_keys 的键)。
# 不在表里的模块按自身名查;查不到 builder 的跳过——daily_ask 的盘面字段清单与
# daily_fortune 同一份对象(_DAILY_FORTUNE_REQUIRED_FIELDS),由同一个 daily_context
# 组装器产出(端点另注入 4 个问事字段),随 daily_fortune 组一并覆盖。
_BUILDER_GROUP: dict[str, str] = {
    "compatibility_free": "compatibility",
    "compatibility_paid": "compatibility",
}

def _finish(failures: list[str], warnings: list[str]) -> int:
    print("=" * 64)
    if failures:
        print(f"结果: FAIL({len(failures)} 项)")
        for f in failures:
            print(f"  ✗ {f}")
        return 1
    print(f"结果: PASS(warning {len(warnings)} 项,均为扩展字段/跳过,不算失败)")
    return 0


def main() -> int:
    failures: list[str] = []
    warnings: list[str] = []

    # module 组(取 paid 代表;free/paid 同一份字段清单)→ 服务端组装器运行时输出
    try:
        builders = assembler_runtime_keys()
    except Exception as e:  # noqa: BLE001 —— 组装器失败显式降级为 FAIL,不能静默
        failures.append(f"组装器运行时调用失败({type(e).__name__}: {e})")
        return _finish(failures, warnings)
    promo_builders: dict[str, set[str] | None] = {k: None for k in builders}
    try:
        runtime = promo_runtime_keys()
    except Exception as e:  # noqa: BLE001 —— promo 侧任何失败显式降级为 FAIL,不能静默
        failures.append(f"promo builder 运行时调用失败({type(e).__name__}: {e})——可能是 promo 在 CI 缺失以外的原因,须排查")
        runtime = None
    if runtime is not None:
        promo_builders = runtime  # type: ignore[assignment]
    elif not failures or all("promo builder" not in f for f in failures):
        warnings.append("promo-site 不存在(tmp/ 被 gitignore?),promo 侧比对 SKIP(CI 场景正常,本地应有)")

    print("=" * 64)
    print("① 合盘 / 每日 context 字段(backend REQUIRED ⊆ 组装器 / promo builder 输出键)")
    print("=" * 64)
    # REQUIRED_FIELDS 键 → builder 组:合盘 free/paid 共用同一份字段清单与同一个 builder
    # (组名 "compatibility")。必须按组名映射——30.6 删掉 alias "compatibility" 后,若仍按
    # module 名直接查 builders,合盘组会悄悄退出本检查(实测:只剩 daily_fortune 在比)。
    # 每组只比第一个模块(同组字段清单同引用,比对两次是重复)。
    seen_groups: set[str] = set()
    for module, required in REQUIRED_FIELDS.items():
        if module.startswith("m") and "_" in module:
            continue  # v1 module 走下面 ②(module ID 集合)+ ③(链式字段)
        group = _BUILDER_GROUP.get(module, module)
        if group not in builders or group in seen_groups:
            continue
        seen_groups.add(group)
        req = set(required)
        for side, keys in (("assembler", builders.get(group)), ("promo", promo_builders.get(group))):
            if keys is None:
                continue
            missing = req - keys
            extra = keys - req
            label = f"  {module:<22} {side:<9}"
            if missing:
                failures.append(f"{module}({side}) 缺字段: {sorted(missing)}")
                print(f"{label} FAIL 缺 {sorted(missing)}")
            else:
                note = f" WARN 多出 {sorted(extra)}" if extra else ""
                if note:
                    warnings.append(f"{module}({side}) 多出 {sorted(extra)}")
                print(f"{label} OK   {len(req)} 字段全命中{note}")

    print("=" * 64)
    print("② v1 module ID 集合(三边必须相等)")
    print("=" * 64)
    backend_v1 = {k for k in PROMPT_VERSIONS if re.match(r"^m\d_", k)}
    ios_v1 = ios_v1_modules()
    promo_v1 = promo_v1_modules()

    print(f"  backend ({len(backend_v1)}): {sorted(backend_v1)}")
    print(f"  ios     ({len(ios_v1)}): {sorted(ios_v1)}")
    if promo_v1 is not None:
        print(f"  promo   ({len(promo_v1)}): {sorted(promo_v1)}")

    if backend_v1 != ios_v1:
        failures.append(f"v1 module 不一致 backend↔ios: 仅backend={sorted(backend_v1 - ios_v1)} 仅ios={sorted(ios_v1 - backend_v1)}")
    if promo_v1 is not None and backend_v1 != promo_v1:
        failures.append(f"v1 module 不一致 backend↔promo: 仅backend={sorted(backend_v1 - promo_v1)} 仅promo={sorted(promo_v1 - backend_v1)}")
    if not failures or all("v1 module" not in f for f in failures):
        print("  三边一致 ✓" if promo_v1 is not None else "  backend↔ios 一致 ✓(promo SKIP)")

    print("=" * 64)
    print("③ v1 链式字段(backend REQUIRED 减固定集 == iOS requiredChainFields)")
    print("=" * 64)
    fixed = {
        "chart", "structure_fingerprint",
        "age", "current_concern", "assets_summary", "preference",
    }
    ios_chain = ios_chain_fields()
    backend_chain = {
        mod: set(fields) - fixed
        for mod, fields in REQUIRED_FIELDS.items()
        if re.match(r"^m\d_", mod)
    }
    for mod in sorted(backend_chain):
        want, got = backend_chain[mod], ios_chain.get(mod)
        label = f"  {mod:<14}"
        if got is None:
            failures.append(f"v1 链式字段 {mod}: iOS requiredChainFields 未登记该模块")
            print(f"{label} FAIL iOS 缺登记(backend 要求 {sorted(want)})")
            continue
        if want != got:
            failures.append(
                f"v1 链式字段 {mod} 不一致 backend↔ios: "
                f"仅backend={sorted(want - got)} 仅ios={sorted(got - want)}"
            )
            print(f"{label} FAIL 仅backend={sorted(want - got)} 仅ios={sorted(got - want)}")
        else:
            print(f"{label} OK   {sorted(want) if want else '(无链式字段)'}")
    for mod in sorted(set(ios_chain) - set(backend_chain)):
        failures.append(f"v1 链式字段 {mod}: iOS requiredChainFields 多出 backend 未要求的模块")
        print(f"  {mod:<14} FAIL iOS 多出登记")

    return _finish(failures, warnings)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FileNotFoundError, ValueError) as e:
        print(f"脚本自身错误(文件缺失/标记找不到): {e}", file=sys.stderr)
        sys.exit(2)
