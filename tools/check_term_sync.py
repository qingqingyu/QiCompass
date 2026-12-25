#!/usr/bin/env python3
"""术语表一致性校验:backend term_translations.py ↔ iOS BaziTerms.swift ↔ 官网 terms.json。

背景(i18n-display-layer-handoff.md 决策 B):排盘响应保持中文术语作稳定 id,
iOS 建展示层三语表(BaziTerms.swift)——两边各一份术语表,有漂移风险,本脚本拦截。
对齐 check_prompt_sync.py 的既有模式(本地跑,不接 GitHub Actions)。

比对规则(2026-12-04 D6 起术语表的生成区由 `tools/gen_swift_contracts.py` 从 backend 写回):
  ① 生成区重跑无 diff(`gen_swift_contracts.py --check`):五行 / 十神 / 日主 / 纳音 /
     十二长生 / 神煞 / 合盘枚举 键 + en + zh-hant 三相等;干支 键集合相等(en 值**有意**
     不同:backend 拼音进 prompt / iOS 汉字主标);旺衰标签 后端 ⊆ 生成区(iOS 超集的
     UI 词汇留在手写区)
  ② romanization 表(iOS 独有,手写)键集合 = 干支并集
  ③ 柱位标签(iOS 手写,后端只有键)键集合 = shensha.py _PILLAR_LABELS
  ④ iOS 自检:跨表键冲突 / 三语字段空值(含手写区 xijiMethods / pillarPositions / syncLabels)
  ⑤ 官网 terms.json(S02,2026-11-25):七组术语 键集合 + en + zh-hant 值三相等
     (tools/export_site_terms.py 产物,进 git;站点任何译名只许来自它);
     branchRelations 与 backend compute_friends_and_clash 直算比对(防手改 JSON)

范围外(显式记录,不算缺口):GENDER_EN / STRENGTH_LABEL_EN
(raw key)只服务后端 prompt context 翻译,iOS 展示不消费;
COMPAT_TERMS_EN 已入 ① 组(AssessmentCardGrid 展示消费);xijiMethods 值域来自
backend/app/engine/xiji.py 的代码字面量,后端无表,无法机器比对(改值时人工同步)。

用法:
    python3 tools/check_term_sync.py   # repo 根执行;非 venv 解释器会自动切换 backend venv
    (backend 表经 chart_builder 依赖 pydantic;macOS 上 venv 是 arm64,系统 python3
    可能是 x86_64,直接 import 会 dlopen 失败——2026-11-25 实测,故自动 re-exec)
退出码:0 = 全部一致;1 = 有 FAIL;2 = 脚本自身错误(文件缺失等)。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"

sys.path.insert(0, str(BACKEND))

# venv 定位统一走 tools/backend_python.py:非 venv 解释器(含 x86_64 python 撞
# arm64 pydantic_core)自动用 backend venv 重新执行本脚本,stderr 有切换提示
sys.path.insert(0, str(ROOT / "tools"))
from backend_python import ensure_backend_python  # noqa: E402

ensure_backend_python()

# gen_swift_contracts 是纯 stdlib 模块,import 它不触发 venv 切换(backend 侧仍由上面的切换保证)
from gen_swift_contracts import check_via_subprocess  # noqa: E402

from app.engine.shensha import _PILLAR_LABELS  # noqa: E402
from app.engine.term_translations import (  # noqa: E402
    EARTHLY_BRANCHES_EN,
    EARTHLY_BRANCHES_ZH_HANT,
    FIVE_ELEMENTS_EN,
    FIVE_ELEMENTS_ZH_HANT,
    HEAVENLY_STEMS_EN,
    HEAVENLY_STEMS_ZH_HANT,
    NAYIN_EN,
    NAYIN_ZH_HANT,
    SHENSHA_EN,
    SHENSHA_ZH_HANT,
    TEN_GODS_EN,
    TEN_GODS_ZH_HANT,
    TWELVE_STAGES_EN,
    TWELVE_STAGES_ZH_HANT,
)

# ---------- iOS 侧静态提取 ----------

SWIFT = ROOT / "ios/QiCompass/QiCompass/L10n/BaziTerms.swift"

# .init(zh: "…", zhHant: "…", en: "…") —— 允许多行书写(算法标注条目换行排)
_ENTRY = re.compile(
    r'\.init\(zh:\s*"((?:[^"\\]|\\.)*)",\s*'
    r'zhHant:\s*"((?:[^"\\]|\\.)*)",\s*'
    r'en:\s*"((?:[^"\\]|\\.)*)"\)',
    re.S,
)


def swift_table(name: str) -> dict[str, tuple[str, str]]:
    """提取 `static let <name>: [Term] = [...]` 的 {zh 键: (zhHant, en)}。"""
    text = SWIFT.read_text()
    start = f"static let {name}: [Term] = ["
    i = text.index(start)
    j = text.index("\n    ]", i)
    entries: dict[str, tuple[str, str]] = {}
    for zh, zh_hant, en in _ENTRY.findall(text[i:j]):
        if zh in entries:
            raise ValueError(f"BaziTerms.swift 表 {name} 键重复: {zh!r}")
        entries[zh] = (zh_hant, en)
    if not entries:
        raise ValueError(f"BaziTerms.swift 表 {name} 提取为空(书写格式变了?)")
    return entries


def swift_romanization_keys() -> set[str]:
    text = SWIFT.read_text()
    start = "static let romanization: [String: String] = ["
    i = text.index(start)
    j = text.index("\n    ]", i)
    return set(re.findall(r'"([^"]+)"\s*:', text[i:j]))


# ---------- 主流程 ----------

def main() -> int:
    failures: list[str] = []
    warnings: list[str] = []

    ios_tables = {
        name: swift_table(name)
        for name in ("heavenlyStems", "earthlyBranches", "fiveElements", "tenGods",
                     "misc", "shensha", "nayin", "twelveStages", "strengthLabels",
                     "pillarPositions", "xijiMethods", "compatTerms", "syncLabels")
    }

    print("=" * 64)
    print("① 生成区与 backend 单一来源一致(tools/gen_swift_contracts.py --check)")
    print("=" * 64)
    gen_ok, gen_detail = check_via_subprocess()
    if not gen_ok:
        failures.append(
            "Swift 生成区与 backend 不一致或无法校验(gen_swift_contracts --check):"
            f"跑 python3 tools/gen_swift_contracts.py 写回;详情:\n{gen_detail}")
        print("  术语    FAIL 生成区过期 / 无法校验(详情见末尾 FAIL 清单)")
    else:
        print("  术语    OK   生成区与 backend 一致(五行 / 十神 / 干支 / 纳音 / 长生 / 神煞 / 合盘 / 旺衰 / 日主)")

    print("=" * 64)
    print("② 手写区键集合:romanization(iOS 独有表)")
    print("=" * 64)
    ganzi_backend = {**HEAVENLY_STEMS_EN, **EARTHLY_BRANCHES_EN}
    roman_keys = swift_romanization_keys()
    if roman_keys != set(ganzi_backend):
        failures.append(
            f"romanization 表键集合 ≠ 干支并集: 仅表={sorted(roman_keys - set(ganzi_backend))} "
            f"仅干支={sorted(set(ganzi_backend) - roman_keys)}"
        )
        print("  转写    FAIL romanization 键 ≠ 干支并集")
    else:
        print("  转写    OK   romanization 键集合 = 干支并集")
    print("=" * 64)
    print("③ 手写区键集合:pillarPositions(后端只有键,译名在 iOS)")
    print("=" * 64)
    pillar_backend = {label for _attr, label in _PILLAR_LABELS}
    pillar_ios = set(ios_tables["pillarPositions"])
    if pillar_backend != pillar_ios:
        failures.append(
            f"表 pillarPositions 键集合漂移: 仅backend={sorted(pillar_backend - pillar_ios)} "
            f"仅iOS={sorted(pillar_ios - pillar_backend)}")
        print("  柱位    FAIL 键集合漂移(后端只有键,译名在 iOS 手写)")
    else:
        print("  柱位    OK   键集合 = shensha.py _PILLAR_LABELS(译名 iOS 手写)")

    print("=" * 64)
    print("④ iOS 自检(跨表冲突 / 空值;含手写区)")
    print("=" * 64)
    seen: dict[str, str] = {}
    collision = False
    for name, table in ios_tables.items():
        for zh, (zh_hant, en) in table.items():
            if not zh_hant or not en:
                failures.append(f"表 {name} 条目 {zh!r} 三语字段有空值")
            if zh in seen and seen[zh] != name:
                failures.append(f"跨表键冲突: {zh!r} 同时在 {seen[zh]} 与 {name}")
                collision = True
            seen[zh] = name
    if not collision:
        print(f"  全部 {sum(len(t) for t in ios_tables.values())} 条 / "
              f"{len(ios_tables)} 表无冲突,无空值"
              + ("" if not [f for f in failures if "空值" in f] else " —— 见上方 FAIL"))

    print("=" * 64)
    print("⑤ 官网 terms.json(键集合 + en + zh-hant 值三相等;branchRelations 对 backend 直算)")
    print("=" * 64)
    terms_path = ROOT / "site" / "src" / "data" / "terms.json"
    try:
        raw = json.loads(terms_path.read_text(encoding="utf-8"))
        # 形状校验:groups 非对象也算脚本错误(isinstance 先行,避免后面 .get TypeError 逃逸)
        site_groups = raw["groups"] if isinstance(raw, dict) and isinstance(raw.get("groups"), dict) else None
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as e:
        failures.append(f"terms.json 读取失败: {e}(先跑 python3 tools/export_site_terms.py)")
        print("  terms.json FAIL 读取/结构失败")
        site_groups = {}
    if site_groups is None:
        failures.append("terms.json 结构异常: groups 不是对象(勿手改,重跑 export_site_terms.py)")
        print("  terms.json FAIL 结构异常(groups 非对象)")
        site_groups = {}
    site_group_tables = {
        "五行": (FIVE_ELEMENTS_EN, FIVE_ELEMENTS_ZH_HANT, "fiveElements"),
        "十神": (TEN_GODS_EN, TEN_GODS_ZH_HANT, "tenGods"),
        "纳音": (NAYIN_EN, NAYIN_ZH_HANT, "nayin"),
        "十二长生": (TWELVE_STAGES_EN, TWELVE_STAGES_ZH_HANT, "twelveStages"),
        "神煞": (SHENSHA_EN, SHENSHA_ZH_HANT, "shensha"),
        "天干": (HEAVENLY_STEMS_EN, HEAVENLY_STEMS_ZH_HANT, "heavenlyStems"),
        "地支": (EARTHLY_BRANCHES_EN, EARTHLY_BRANCHES_ZH_HANT, "earthlyBranches"),
    }
    for label, (backend_table, backend_hant, group_name) in site_group_tables.items():
        site = site_groups.get(group_name)
        out = f"  {label:<6} terms.json:{group_name}"
        if site is None:
            failures.append(f"terms.json 缺组 {group_name}")
            print(f"{out} FAIL 缺组")
            continue
        if set(site) != set(backend_table):
            failures.append(
                f"terms.json {group_name} 键集合漂移: 仅backend={sorted(set(backend_table) - set(site))} "
                f"仅terms.json={sorted(set(site) - set(backend_table))}"
            )
            print(f"{out} FAIL 键集合漂移")
            continue
        drift = [
            k for k in backend_table
            if not isinstance(site[k], dict)
            or site[k].get("en") != backend_table[k]
            or site[k].get("zhHant") != backend_hant[k]
        ]
        if drift:
            def site_show(k: str):
                # 值可能是手改坏的非 dict,消息生成不得再抛(检测已守卫,此处同样守卫)
                if not isinstance(site[k], dict):
                    return repr(site[k])
                return f"en={site[k].get('en')!r} hant={site[k].get('zhHant')!r}"

            failures.append(
                f"terms.json {group_name} en/zh-hant 值漂移: "
                + "; ".join(
                    f"{k}: backend en={backend_table[k]!r} hant={backend_hant[k]!r} site {site_show(k)}"
                    for k in drift[:5])
            )
            print(f"{out} FAIL en/zh-hant 值漂移 {len(drift)} 条")
        else:
            print(f"{out} OK   {len(backend_table)} 条键值全等")

    # branchRelations:terms.json 必须与 backend compute_friends_and_clash 直算一致
    from app.engine.branch_relations import compute_friends_and_clash  # noqa: E402

    site_relations = site_groups.get("branchRelations")
    if not isinstance(site_relations, dict):
        failures.append("terms.json 缺组 branchRelations")
        print("  地支关系 terms.json:branchRelations FAIL 缺组")
    else:
        expected = {
            z: {"friends": list(fs), "clash": c}
            for z, (fs, c) in (
                (zhi, compute_friends_and_clash(zhi)) for zhi in "子丑寅卯辰巳午未申酉戌亥"
            )
        }
        rel_drift = [z for z in expected if site_relations.get(z) != expected[z]]
        if set(site_relations) != set(expected) or rel_drift:
            failures.append(
                f"terms.json branchRelations 与 backend 直算漂移: "
                f"键差={sorted(set(site_relations) ^ set(expected))[:12]} "
                f"值漂移={rel_drift[:5]}"
            )
            print("  地支关系 terms.json:branchRelations FAIL 与 backend 直算不一致")
        else:
            print(f"  地支关系 terms.json:branchRelations OK   {len(expected)} 支与 backend 直算全等")

    print("=" * 64)
    if failures:
        print(f"结果: FAIL({len(failures)} 项)")
        for f in failures:
            print(f"  ✗ {f}")
        return 1
    print(f"结果: PASS(warning {len(warnings)} 项)")
    print("范围外(显式记录):GENDER/STRENGTH_LABEL_EN(raw key)只服务后端"
          " prompt context 翻译;xijiMethods 后端无表(值域在 xiji.py 代码字面量,人工同步)。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FileNotFoundError, ValueError) as e:
        print(f"脚本自身错误(文件缺失/标记找不到): {e}", file=sys.stderr)
        sys.exit(2)
