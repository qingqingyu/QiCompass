#!/usr/bin/env python3
"""导出官网程序化数据(S11 #1):backend 引擎 → site/src/data/*.json。

S11 规定一个脚本名,按「类」分文件输出。**本任务(TASK-37)只实现「合盘配对」这一类**
(`compat-pairs.json`);以后加别的类(日柱等)时在本文件的 CATEGORIES 里加一项,
输出与 --check 流程共用,不另起脚本。

单一事实源(不在本脚本里复制算法 / 表):
- 天干顺序 STEM_ORDER:site/src/lib/daymaster.mjs(与 gen-pair-redirects.mjs、
  check_site_content.compat_stem_slugs 同一来源,文本解析,不 import)
- 天干 slug / 译名:site/src/data/terms.json(export_site_terms.py 的产物,勿手改)
- 十神、天干五行、五行生克表、日主关系:backend venv 里调
  app.engine.pillars.ten_god / GAN_ELEMENT / EN2ZH / WO_SHENG / WO_KE 与
  app.engine.compatibility._assess_day_master(权威逻辑;和 App 合盘结果页同一个判定)。经 tools/backend_python.py 拿解释器后用 subprocess 执行,不在系统
  Python 里 import backend(term_translations 经 chart_builder 拖起 pydantic)。
- 天干五合 / 相冲:backend 没有这两张表,写在本脚本里(五合与 daymaster.mjs 的
  STEM_COMBINE 由测试比对一致)。

查表失败 / 未知天干 / 结构异常 → 抛 ValueError(exit 2),不用默认值兜底。

输出进 git(构建机 / Astro 无需 Python);确定性:同输入 → 同字节。

用法(仓库根):
  python3 tools/export_site_programmatic.py            # 写 site/src/data/compat-pairs.json
  python3 tools/export_site_programmatic.py --check    # 重算后与文件比对,有差异非零退出
退出码:0 成功;1 --check 有差异;2 脚本错误。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
SITE = ROOT / "site"
TERMS_JSON = SITE / "src" / "data" / "terms.json"
DAYMASTER_MJS = SITE / "src" / "lib" / "daymaster.mjs"

# python3 -I 不把 tools/ 放进 sys.path,须显式垫入
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend_python import backend_python_cmd  # noqa: E402

# 输出的「类」:键 = 输出文件名(site/src/data/{键}.json),值 = 构建函数。
# 本任务只有合盘配对;以后加类在这里登记,main() 逐类写 / 比对。
CATEGORIES: dict[str, str] = {
    "compat-pairs": "build_compat_pairs",
}

# 天干五合(甲己 / 乙庚 / 丙辛 / 丁壬 / 戊癸)。backend 没有这张表;site 的
# daymaster.mjs STEM_COMBINE 是同一张(测试比对两侧一致)。
STEM_COMBINE: dict[str, str] = {
    "甲": "己", "己": "甲", "乙": "庚", "庚": "乙", "丙": "辛",
    "辛": "丙", "丁": "壬", "壬": "丁", "戊": "癸", "癸": "戊",
}

# 天干相冲(甲庚 / 乙辛 / 丙壬 / 丁癸;戊己居中无冲)。通行口径(四组七位相冲),
# backend 不用这张表——App 的合盘只看日主五行生克,冲只用于官网叙述。
STEM_CLASH: dict[str, str] = {
    "甲": "庚", "庚": "甲", "乙": "辛", "辛": "乙", "丙": "壬",
    "壬": "丙", "丁": "癸", "癸": "丁",
}


def stem_order() -> list[str]:
    """天干顺序:解析 daymaster.mjs 的 STEM_ORDER(单一事实源,不另写天干表)。"""
    m = re.search(r"STEM_ORDER\s*=\s*\[([^\]]*)\]", DAYMASTER_MJS.read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"daymaster.mjs 里解析不出 STEM_ORDER({DAYMASTER_MJS})")
    stems = re.findall(r'"([^"]+)"', m.group(1))
    if len(stems) != 10 or len(set(stems)) != 10:
        raise ValueError(f"STEM_ORDER 解析异常:{stems}(须 10 个互异天干)")
    return stems


def stem_slugs(stems: list[str], terms: dict) -> dict[str, str]:
    """天干 → URL slug(terms.json heavenlyStems 的 path 末段,如 甲 → jia-wood)。"""
    entries = terms.get("groups", {}).get("heavenlyStems")
    if not isinstance(entries, dict):
        raise ValueError("terms.json 缺 groups.heavenlyStems(先跑 export_site_terms.py)")
    if set(entries) != set(stems):
        raise ValueError(
            f"terms.json heavenlyStems 与 STEM_ORDER 集合不一致:{sorted(entries)} vs {stems}")
    out: dict[str, str] = {}
    for stem in stems:
        path = entries[stem].get("path") if isinstance(entries[stem], dict) else None
        if not (isinstance(path, str) and path.startswith("/")):
            raise ValueError(f"terms.json heavenlyStems「{stem}」缺合法 path")
        out[stem] = path.rstrip("/").split("/")[-1]
    if len(set(out.values())) != 10:
        raise ValueError(f"heavenlyStems path 末段重复:{out}")
    return out


def pair_slugs(stems: list[str], slugs: dict[str, str]) -> list[tuple[str, str, str]]:
    """55 对 (slug, stemA, stemB):STEM_ORDER 顺序 a ≤ b(含 10 个自配对)。"""
    return [
        (f"{slugs[a]}-and-{slugs[b]}", a, b)
        for i, a in enumerate(stems)
        for b in stems[i:]
    ]


# 在 backend venv 里执行的事实查询(多行源码,经 -c 传入;BACKEND 路径用 %r 填入)。
BACKEND_FACTS_CODE = """
import json, sys
sys.path.insert(0, %r)
from app.engine.pillars import ten_god, GAN_ELEMENT, EN2ZH, WO_SHENG, WO_KE
from app.engine.compatibility import _assess_day_master

out = []
for a, b in json.loads(sys.argv[1]):
    ea, eb = GAN_ELEMENT[a], GAN_ELEMENT[b]
    if WO_SHENG.get(ea) == eb:
        generates = "A"
    elif WO_SHENG.get(eb) == ea:
        generates = "B"
    else:
        generates = None
    if WO_KE.get(ea) == eb:
        controls = "A"
    elif WO_KE.get(eb) == ea:
        controls = "B"
    else:
        controls = None
    out.append({
        "elementA": EN2ZH[ea], "elementB": EN2ZH[eb],
        "tenGodAtoB": ten_god(a, b), "tenGodBtoA": ten_god(b, a),
        "dayMasterRelation": _assess_day_master(a, b),
        "generatingDirection": generates, "controllingDirection": controls,
    })
print(json.dumps(out, ensure_ascii=False))
"""


def backend_facts(stem_pairs: list[tuple[str, str]]) -> list[dict]:
    """经 backend venv 查每对的事实:五行、十神双向、日主关系、生克方向。"""
    code = BACKEND_FACTS_CODE % str(BACKEND)
    # app.engine.compatibility 的 import 链会读到 app.config(要求 JWT_SECRET_KEY);
    # 这里只查表、不起服务,环境里没有就补一个占位值(只作用于子进程,不写任何文件)
    env = dict(os.environ)
    env.setdefault("JWT_SECRET_KEY", "export-site-programmatic-only")
    try:
        proc = subprocess.run(
            [*backend_python_cmd(), "-c", code, json.dumps(stem_pairs, ensure_ascii=False)],
            capture_output=True, text=True, timeout=60, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"backend venv 调用失败: {e}") from e
    if proc.returncode != 0:
        raise ValueError(f"backend 查表失败: {proc.stderr.strip()[-400:]}")
    facts = json.loads(proc.stdout)
    if not isinstance(facts, list) or len(facts) != len(stem_pairs):
        raise ValueError(f"backend 返回结构异常(应 {len(stem_pairs)} 条)")
    return facts


def build_compat_pairs() -> dict:
    stems = stem_order()
    try:
        terms = json.loads(TERMS_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"terms.json 读取失败 {e}(先跑 python3 tools/export_site_terms.py)") from e
    slugs = stem_slugs(stems, terms)
    ten_gods = terms.get("groups", {}).get("tenGods")
    if not isinstance(ten_gods, dict):
        raise ValueError("terms.json 缺 groups.tenGods(页面按它取十神译名,先跑 export_site_terms.py)")
    triples = pair_slugs(stems, slugs)
    facts = backend_facts([(a, b) for _, a, b in triples])
    pairs = []
    for (slug, a, b), fact in zip(triples, facts):
        unknown = [k for k in ("elementA", "elementB") if fact[k] not in ("木", "火", "土", "金", "水")]
        if unknown:
            raise ValueError(f"backend 返回未知五行: {fact}")
        # 十神名要是 terms.json tenGods 的键(CompatibilityPairPage 按键取译名 / 内链;
        # backend 改了十神用字在这里就报,不等 Astro 构建才炸)
        unknown_god = [k for k in ("tenGodAtoB", "tenGodBtoA") if fact[k] not in ten_gods]
        if unknown_god:
            raise ValueError(f"{slug}: backend 返回的十神 {unknown_god} 不在 terms.json tenGods 内: {fact}")
        if a != b and fact["dayMasterRelation"] == "同气" and fact["elementA"] != fact["elementB"]:
            raise ValueError(f"日主关系与五行不一致: {a}/{b} {fact}")
        pairs.append({
            "slug": slug,
            "stemA": a,
            "stemB": b,
            "elementA": fact["elementA"],
            "elementB": fact["elementB"],
            "tenGodAtoB": fact["tenGodAtoB"],
            "tenGodBtoA": fact["tenGodBtoA"],
            "dayMasterRelation": fact["dayMasterRelation"],
            "generatingDirection": fact["generatingDirection"],
            "controllingDirection": fact["controllingDirection"],
            "stemCombine": a != b and STEM_COMBINE[a] == b,
            "stemClash": a != b and STEM_CLASH.get(a) == b,
        })
    return {
        "_meta": {
            "source": "backend app.engine.pillars.ten_god / GAN_ELEMENT / EN2ZH / WO_SHENG / WO_KE "
                      "+ app.engine.compatibility._assess_day_master(venv subprocess);"
                      "STEM_ORDER 自 site/src/lib/daymaster.mjs;天干 slug 自 terms.json;"
                      "天干五合 / 相冲两张表写在导出脚本里",
            "generator": "tools/export_site_programmatic.py",
            "order": "STEM_ORDER 顺序 a ≤ b(含 10 个自配对);勿手改,重跑生成器",
            "fields": {
                "elementA/B": "天干五行(木火土金水)",
                "tenGodAtoB": "A 看 B 是什么十神;tenGodBtoA 反之",
                "dayMasterRelation": "同气 / 相生 / 相克(与 App 合盘结果页同一判定)",
                "generatingDirection": "相生时谁生谁:A / B;同气为 null",
                "controllingDirection": "相克时谁克谁:A / B;同气为 null",
                "stemCombine": "是否天干五合;stemClash:是否天干相冲",
            },
        },
        "stemOrder": stems,
        "stemSlugs": slugs,
        "pairs": pairs,
    }


def display_path(path: Path) -> Path:
    """给终端看的路径:仓库内显示相对路径,仓库外(测试的临时目录)显示绝对路径。"""
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def render(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def build(name: str) -> dict:
    builder = globals().get(CATEGORIES[name])
    if builder is None:
        raise ValueError(f"未登记的类 {name!r}(CATEGORIES 里的函数名写错了?)")
    return builder()  # type: ignore[no-any-return]


def main() -> int:
    check_only = sys.argv[1:] == ["--check"]
    if sys.argv[1:] not in ([], ["--check"]):
        print("用法: export_site_programmatic.py [--check]", file=sys.stderr)
        return 2
    status = 0
    for name in CATEGORIES:
        data = build(name)
        rendered = render(data)
        out = SITE / "src" / "data" / f"{name}.json"
        if check_only:
            if not out.exists():
                print(f"FAIL: {display_path(out)} 不存在(先跑 python3 tools/export_site_programmatic.py)",
                      file=sys.stderr)
                status = 1
                continue
            current = out.read_text(encoding="utf-8")
            if current != rendered:
                print(f"FAIL: {display_path(out)} 与重算结果不一致(改了 backend 表 / terms.json 后"
                      "重跑 python3 tools/export_site_programmatic.py)", file=sys.stderr)
                status = 1
            else:
                print(f"OK: {name}.json 与重算结果一致")
        else:
            out.write_text(rendered, encoding="utf-8")
            print(f"已写入 {display_path(out)}:{len(data['pairs'])} 对")
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as e:
        print(f"FAIL(脚本错误/backend 结构变化): {e}", file=sys.stderr)
        sys.exit(2)
