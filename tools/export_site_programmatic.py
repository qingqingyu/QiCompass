#!/usr/bin/env python3
"""导出官网程序化数据(S11 #1):backend 引擎 → site/src/data/*.json。

S11 规定一个脚本名,按「类」分文件输出,输出与 --check 流程共用,不另起脚本。
现有的类(CATEGORIES,键 = site/src/data/{键}.json):
- compat-pairs(TASK-37,合盘配对 55 对)
- zodiac(TASK-46.1,2026-12-21:12 生肖 + 1924–2043 生肖年份表 + 2026 / 2027 年份页数据)
- zodiac-pairs(TASK-47,2026-12-21:生肖配对 78 对 = 66 个不同生肖组合 + 12 个自配对)
以后加别的类(日柱等)在 CATEGORIES 里登记一项,main() 逐类写 / 比对。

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
- 生肖(zodiac 类):backend venv 里调 app.engine.pillars(ZODIAC_NAME 三表 /
  ZHI_ELEMENT / EN2ZH / year_pillar_ganzhi)与 app.engine.branch_relations.
  relations_between,lunar_python 的节气表(立春时刻)、LunarUtil.NAYIN(纳音,
  与 EightChar.getYearNaYin 同一张)、ZHI_HIDE_GAN(藏干,与 EightChar.getYearHideGan
  同一张)、EightChar.MONTH_ZHI(月序,寅 = 1);好朋友 / 需磨合直接读 terms.json 的
  branchRelations(不重算)。
- 生肖配对(zodiac-pairs 类,TASK-47):backend venv 里调 app.engine.branch_relations.
  relations_between(六合 / 三合 / 六冲 / 相害 / 相刑,与年份页同一函数)+ SANHUI /
  SANHUI_ELEMENT / SANHE_ELEMENT 三张表(三会与组五行),两支五行 / 阴阳与五行生克
  同 pillars.ZHI_ELEMENT / EN2ZH / WO_SHENG / WO_KE;不新增关系种类。标题用哪一种关系
  沿用引擎 analyze_natal_branch_relations 的单标签优先序(六合 → 六冲 → 相害 → 相刑)。

查表失败 / 未知天干地支 / 结构异常 / lunar_python 返回不符预期 → 抛 ValueError(exit 2),
不用默认值兜底。

输出进 git(构建机 / Astro 无需 Python);确定性:同输入 → 同字节。

用法(仓库根):
  python3 tools/export_site_programmatic.py            # 写 site/src/data/{compat-pairs,zodiac,zodiac-pairs}.json
  python3 tools/export_site_programmatic.py --check    # 逐类重算后与文件比对,有差异非零退出
退出码:0 成功;1 --check 有差异;2 脚本错误。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
SITE = ROOT / "site"
TERMS_JSON = SITE / "src" / "data" / "terms.json"
DAYMASTER_MJS = SITE / "src" / "lib" / "daymaster.mjs"

# python3 -I 不把 tools/ 放进 sys.path,须显式垫入
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend_python import backend_python_cmd  # noqa: E402

# 输出的「类」:键 = 输出文件名(site/src/data/{键}.json),值 = 构建函数名。
# 加类在这里登记,main() 逐类写 / 比对;SUMMARIES 同步加一行(写入时的终端摘要)。
CATEGORIES: dict[str, str] = {
    "compat-pairs": "build_compat_pairs",
    "zodiac": "build_zodiac",
    "zodiac-pairs": "build_zodiac_pairs",
}

# 写入时「已写入 …:{摘要}」用的产出规模(--check 不用);每个类都要有,缺了 main() 报错
SUMMARIES: dict[str, Callable[[dict], str]] = {
    "compat-pairs": lambda d: f"{len(d['pairs'])} 对",
    "zodiac": lambda d: f"{len(d['animals'])} 生肖 / {len(d['years'])} 年 / {len(d['yearPages'])} 个年份页",
    "zodiac-pairs": lambda d: (
        f"{len(d['pairs'])} 对({sum(1 for p in d['pairs'] if p['selfPair'])} 个自配对 / "
        f"{sum(1 for p in d['pairs'] if not p['selfPair'] and not p['relations'])} 对无特殊关系)"),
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


def run_backend(code: str, *args: str) -> object:
    """经 backend venv 执行多行源码(-c 传入;args 原样成为子进程的 sys.argv[1:]),
    返回子进程 stdout 的 JSON。子进程非零退出 / 输出不是 JSON → ValueError 点名。"""
    # app.engine.compatibility 的 import 链会读到 app.config(要求 JWT_SECRET_KEY);
    # 这里只查表、不起服务,环境里没有就补一个占位值(只作用于子进程,不写任何文件)
    env = dict(os.environ)
    env.setdefault("JWT_SECRET_KEY", "export-site-programmatic-only")
    try:
        proc = subprocess.run(
            [*backend_python_cmd(), "-c", code, *args],
            capture_output=True, text=True, timeout=120, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"backend venv 调用失败: {e}") from e
    if proc.returncode != 0:
        raise ValueError(f"backend 查表失败: {proc.stderr.strip()[-400:]}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise ValueError(f"backend 返回的不是 JSON({e}):{proc.stdout[:200]!r}") from e


def backend_facts(stem_pairs: list[tuple[str, str]]) -> list[dict]:
    """经 backend venv 查每对的事实:五行、十神双向、日主关系、生克方向。"""
    facts = run_backend(BACKEND_FACTS_CODE % str(BACKEND),
                        json.dumps(stem_pairs, ensure_ascii=False))
    if not isinstance(facts, list) or len(facts) != len(stem_pairs):
        raise ValueError(f"backend 返回结构异常(应 {len(stem_pairs)} 条)")
    return facts


def load_terms() -> dict:
    """terms.json(export_site_terms.py 的产物);读不到 / 解析不了点名,不静默空表。"""
    try:
        return json.loads(TERMS_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"terms.json 读取失败 {e}(先跑 python3 tools/export_site_terms.py)") from e


def build_compat_pairs() -> dict:
    stems = stem_order()
    terms = load_terms()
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


# ---------- zodiac(TASK-46.1):12 生肖 + 生肖年份表 + 年份页数据 ----------

# 生肖年份表的公历年范围(含两端):1924 甲子年起两个甲子,每个生肖 10 行
ZODIAC_YEARS: tuple[int, int] = (1924, 2043)
# 要额外导出「年份页数据」的年份(TASK-46.3:2026 马年 / 2027 羊年页);末年的止点要
# 次年立春,年份本身须落在 ZODIAC_YEARS 内(zodiac_facts 校验)
ZODIAC_YEAR_PAGES: tuple[int, ...] = (2026, 2027)

BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
ELEMENTS = ("wood", "fire", "earth", "metal", "water")
# 两支关系标签全集 = backend branch_relations.PAIR_RELATION_ORDER 的镜像(系统 Python
# import 不了 backend;tools/tests 用 subprocess 调 backend 比对两侧一致)
RELATION_LABELS = ("本命", "六合", "三合", "六冲", "相害", "相刑")
ANIMAL_SLUG_RE = re.compile(r"[a-z]+")

# backend venv 里执行的多行源码。入参全走子进程 argv(sys.argv[1] = 年份表起止 [first, last]、
# [2] = 年份页年份、[3] = backend 路径),不做源码文本替换——正文里有 % 格式化,用不了
# BACKEND_FACTS_CODE 那种 %r 填法。只查表与库,不复制算法;任何不符预期(节气表年份错位 /
# 年柱与立春时刻干支不一致 / 库表缺项 / 春节两种取法不一致)在子进程里抛异常,run_backend
# 转成 ValueError。
ZODIAC_FACTS_CODE = """
import json, sys
from datetime import datetime, timedelta
sys.path.insert(0, sys.argv[3])
from lunar_python import Solar, Lunar, LunarYear
from lunar_python.util.LunarUtil import LunarUtil
from app.engine.pillars import (ZODIAC_NAME, ZODIAC_NAME_ZH, ZODIAC_NAME_ZH_HANT,
                                ZHI_ELEMENT, EN2ZH, year_pillar_ganzhi)
from app.engine.branch_relations import ZHI_ORDER, relations_between
from lunar_python.EightChar import EightChar

first, last = json.loads(sys.argv[1])
page_years = json.loads(sys.argv[2])


def lichun(year):
    # 节气表按公历年编表,键「立春」= 该年 2 月的那个;表取错年份(库行为变化)即报
    solar = Solar.fromYmdHms(year, 2, 4, 12, 0, 0).getLunar().getJieQiTable()["立春"]
    if solar.getYear() != year:
        raise ValueError(f"{year} 年节气表的立春落在 {solar.toYmdHms()}(应在该年内)")
    return solar


def moment(solar):
    # 北京时间墙钟,分钟精度(秒截断不舍入:任务书对照表 04:02 = 04:02:08)
    return solar.toYmdHms()[:16].replace(" ", "T")


def utc_moment(solar):
    t = datetime.strptime(solar.toYmdHms(), "%Y-%m-%d %H:%M:%S") - timedelta(hours=8)
    return t.strftime("%Y-%m-%dT%H:%M")


animals = []
for i, zhi in enumerate(ZHI_ORDER):
    # 时辰 = 以地支序号 i 的中心小时(i * 2,子 = 0 点)为轴前后各 1 小时:子 23:00–01:00(跨午夜)
    hour_start, hour_end = (i * 2 - 1) % 24, (i * 2 + 1) % 24
    animals.append({
        "branch": zhi,
        "en": ZODIAC_NAME[zhi], "zh": ZODIAC_NAME_ZH[zhi], "zhHant": ZODIAC_NAME_ZH_HANT[zhi],
        "element": ZHI_ELEMENT[zhi], "elementZh": EN2ZH[ZHI_ELEMENT[zhi]],
        "polarity": "yang" if i % 2 == 0 else "yin",
        "hideGan": list(LunarUtil.ZHI_HIDE_GAN[zhi]),
        # MONTH_ZHI 首位是空串(1.4.8:['', '寅', …, '丑']),下标即 1 起的月序:寅 = 1 … 丑 = 12;
        # 库若改成 0 起,build_zodiac 的 1 ≤ month ≤ 12 校验会报,不会静默错位
        "month": EightChar.MONTH_ZHI.index(zhi),
        "hourStart": "%02d:00" % hour_start,
        "hourEnd": "%02d:00" % hour_end,
    })

years = []
for year in range(first, last + 1):
    gz = year_pillar_ganzhi(year)
    lc = lichun(year)
    # 对账:年柱(引擎函数)必须等于立春时刻的干支(与 EightChar.getYear() 同一取法)
    exact = lc.getLunar().getYearInGanZhiExact()
    if exact != gz:
        raise ValueError(f"{year} 年柱不一致:year_pillar_ganzhi={gz} 立春时刻干支={exact}(立春 {lc.toYmdHms()})")
    nayin = LunarUtil.NAYIN.get(gz)
    if not nayin:
        raise ValueError(f"lunar_python 纳音表缺 {gz}")
    # 春节 = 农历年 year 正月初一;两种取法互验(LunarMonth 首日儒略日 vs Lunar 正月初一)
    spring = Lunar.fromYmdHms(year, 1, 1, 0, 0, 0).getSolar()
    alt = Solar.fromJulianDay(LunarYear.fromYear(year).getMonth(1).getFirstJulianDay())
    if spring.toYmd() != alt.toYmd():
        raise ValueError(f"{year} 年春节两种取法不一致:{spring.toYmd()} vs {alt.toYmd()}")
    years.append({
        "year": year, "yearPillar": gz, "branch": gz[1], "nayin": nayin,
        "lichun": moment(lc), "lichunUtc": utc_moment(lc),
        "springFestival": spring.toYmd(),
    })

by_year = {row["year"]: row for row in years}
pages = []
for year in page_years:
    if year not in by_year:
        raise ValueError(f"年份页 {year} 不在年份表 {first}–{last} 内")
    row = by_year[year]
    end = lichun(year + 1)
    pages.append({
        "year": year, "yearPillar": row["yearPillar"], "branch": row["branch"], "nayin": row["nayin"],
        "startsAt": row["lichun"], "startsAtUtc": row["lichunUtc"],
        "endsAt": moment(end), "endsAtUtc": utc_moment(end),
        "springFestival": row["springFestival"],
        "relations": [{"branch": z, "relations": relations_between(z, row["branch"])} for z in ZHI_ORDER],
    })

print(json.dumps({"animals": animals, "years": years, "yearPages": pages}, ensure_ascii=False))
"""


def zodiac_facts(years: tuple[int, int], page_years: tuple[int, ...]) -> dict:
    """经 backend venv 取生肖事实:12 条(地支序)+ 年份表 + 年份页骨架(不含 slug / 好朋友)。"""
    if years[0] > years[1]:
        raise ValueError(f"ZODIAC_YEARS 起止颠倒:{years}")
    facts = run_backend(
        ZODIAC_FACTS_CODE,
        json.dumps(list(years)), json.dumps(list(page_years)), str(BACKEND),
    )
    if not isinstance(facts, dict) or set(facts) != {"animals", "years", "yearPages"}:
        got = sorted(facts) if isinstance(facts, dict) else type(facts).__name__
        raise ValueError(f"backend 生肖数据结构异常(应恰含 animals / years / yearPages):{got}")
    if not all(isinstance(part, list) and all(isinstance(r, dict) for r in part) for part in facts.values()):
        raise ValueError("backend 生肖数据里 animals / years / yearPages 应是对象列表")
    rows = facts["years"]
    expected = years[1] - years[0] + 1
    if [r.get("year") for r in rows] != list(range(years[0], years[1] + 1)):
        raise ValueError(f"backend 年份表不是 {years[0]}–{years[1]} 连续 {expected} 行(实得 {len(rows)} 行)")
    if len(facts["animals"]) != len(BRANCHES) or len(facts["yearPages"]) != len(page_years):
        raise ValueError(
            f"backend 生肖条数异常:animals {len(facts['animals'])}(应 12)/ yearPages {len(facts['yearPages'])}(应 {len(page_years)})")
    return facts


def _require_branch(value: object, where: str) -> str:
    if value not in BRANCHES:
        raise ValueError(f"{where}: 未知地支 {value!r}(backend 返回值不在十二地支内)")
    return value  # type: ignore[return-value]


def _zodiac_term_groups(terms: dict) -> tuple[dict, dict, dict, dict]:
    """terms.json 里 zodiac 类用到的四组:branchRelations / nayin / fiveElements / heavenlyStems。

    任一组缺失或形状不对点名(先跑 export_site_terms.py),不静默空表。
    """
    groups = terms.get("groups")
    if not isinstance(groups, dict):
        raise ValueError("terms.json 缺 groups(先跑 python3 tools/export_site_terms.py)")
    relations = groups.get("branchRelations")
    if not isinstance(relations, dict) or set(relations) != set(BRANCHES):
        got = sorted(relations) if isinstance(relations, dict) else relations
        raise ValueError(f"terms.json branchRelations 应恰含 12 地支(实得键:{got})")
    nayin_terms = groups.get("nayin")
    if not isinstance(nayin_terms, dict) or not nayin_terms:
        raise ValueError("terms.json 缺 groups.nayin(年份表的纳音译名靠它)")
    five_elements = groups.get("fiveElements")
    if not isinstance(five_elements, dict) or not five_elements:
        raise ValueError("terms.json 缺 groups.fiveElements")
    stems = groups.get("heavenlyStems")
    if not isinstance(stems, dict) or not stems:
        raise ValueError("terms.json 缺 groups.heavenlyStems(藏干译名靠它)")
    return relations, nayin_terms, five_elements, stems


def _zodiac_animals(facts_animals: list[dict], relations: dict, five_elements: dict, stems: dict) -> list[dict]:
    """animals 段:12 生肖(子→亥各一条)。

    backend 返回逐字段校验(未知地支 / 网址段 / 五行 / 藏干 / 月份 / 时辰),好朋友 / 需磨合
    取 terms.json branchRelations 原值(不重算)。
    """
    animals: list[dict] = []
    seen: set[str] = set()
    for a in facts_animals:
        branch = _require_branch(a.get("branch"), "animals")
        if branch in seen:
            raise ValueError(f"animals 里地支重复:{branch}")
        seen.add(branch)
        rel = relations[branch]
        if not isinstance(rel, dict):
            raise ValueError(f"terms.json branchRelations[{branch}] 结构异常(应是对象):{rel!r}")
        friends, clash = rel.get("friends"), rel.get("clash")
        if (not isinstance(friends, list) or len(friends) != 3
                or any(f not in relations or f == branch for f in friends)
                or not isinstance(clash, str) or clash not in relations or clash == branch):
            raise ValueError(f"terms.json branchRelations[{branch}] 结构异常(应 friends 3 支 + clash 1 支,都不含自身):{rel}")
        slug = str(a.get("en", "")).lower()
        if not ANIMAL_SLUG_RE.fullmatch(slug):
            raise ValueError(f"{branch}: 生肖英文名 {a.get('en')!r} 转不出网址段")
        if any(x["slug"] == slug for x in animals):
            raise ValueError(f"生肖网址段重复:{slug}")
        if a.get("element") not in ELEMENTS or a.get("polarity") not in ("yang", "yin"):
            raise ValueError(f"{branch}: 五行 / 阴阳取值异常:{a.get('element')!r} / {a.get('polarity')!r}")
        element_row = five_elements.get(a.get("elementZh"))
        if not isinstance(element_row, dict) or str(element_row.get("en", "")).lower() != a["element"]:
            raise ValueError(
                f"{branch}: ZHI_ELEMENT {a['element']!r} 与 EN2ZH→terms.json fiveElements {a.get('elementZh')!r} 对不上")
        hide_gan = a.get("hideGan")
        if not isinstance(hide_gan, list) or not hide_gan or any(g not in stems for g in hide_gan):
            raise ValueError(f"{branch}: 藏干异常(应是非空天干列表):{hide_gan!r}")
        month = a.get("month")
        if not isinstance(month, int) or not 1 <= month <= 12:
            raise ValueError(f"{branch}: 月份序号异常:{month!r}")
        for key in ("hourStart", "hourEnd", "zh", "zhHant"):
            if not isinstance(a.get(key), str) or not a[key]:
                raise ValueError(f"{branch}: 字段 {key} 缺失或为空:{a.get(key)!r}")
        animals.append({
            "slug": slug,
            "en": a["en"],
            "zh": a["zh"],
            "zhHant": a["zhHant"],
            "branch": branch,
            "element": a["element"],
            "elementZh": a["elementZh"],
            "polarity": a["polarity"],
            "hideGan": list(hide_gan),
            "month": month,
            "hour": {"start": a["hourStart"], "end": a["hourEnd"]},
            "friends": list(friends),
            "clash": clash,
        })
    if [x["branch"] for x in animals] != list(BRANCHES):
        raise ValueError(f"animals 不是子→亥 12 支各一条:{[x['branch'] for x in animals]}")
    return animals


def _zodiac_years(facts_years: list[dict], by_branch: dict[str, dict], nayin_terms: dict) -> list[dict]:
    """years 段:生肖年份表(公历年升序)。

    每行:年柱地支 ↔ 生肖网址段、纳音须在 terms.json nayin 组(术语表与库漂移即报)、
    立春 / 春节字段齐全。
    """
    years: list[dict] = []
    for fact in facts_years:
        year, pillar = fact.get("year"), fact.get("yearPillar")
        branch = _require_branch(fact.get("branch"), f"{year} 年")
        if not isinstance(pillar, str) or len(pillar) != 2 or pillar[1] != branch:
            raise ValueError(f"{year} 年: 年柱 {pillar!r} 与地支 {branch!r} 对不上")
        if fact.get("nayin") not in nayin_terms:
            raise ValueError(
                f"{year} 年纳音 {fact.get('nayin')!r}({pillar})不在 terms.json nayin 组——术语表与库漂移,禁止静默继续")
        for key in ("lichun", "lichunUtc", "springFestival"):
            if not isinstance(fact.get(key), str) or not fact[key]:
                raise ValueError(f"{year} 年: 字段 {key} 缺失:{fact.get(key)!r}")
        years.append({
            "year": year,
            "animal": by_branch[branch]["slug"],
            "yearPillar": pillar,
            "branch": branch,
            "nayin": fact["nayin"],
            "lichun": fact["lichun"],
            "lichunUtc": fact["lichunUtc"],
            "springFestival": fact["springFestival"],
        })
    return years


def _zodiac_year_pages(facts_pages: list[dict], by_branch: dict[str, dict], nayin_terms: dict) -> list[dict]:
    """yearPages 段:年份页数据(起止时刻 + 12 个生肖与年支的关系)。

    年份须恰为 ZODIAC_YEAR_PAGES;起止不颠倒;关系标签须是 backend PAIR_RELATION_ORDER 的
    镜像序且「本命」只许出现在同支那一条。
    """
    year_pages: list[dict] = []
    for page in facts_pages:
        year, branch = page.get("year"), _require_branch(page.get("branch"), f"年份页 {page.get('year')}")
        animal = by_branch[branch]
        pillar = page.get("yearPillar")
        if not isinstance(pillar, str) or len(pillar) != 2 or pillar[1] != branch \
                or page.get("nayin") not in nayin_terms:
            raise ValueError(f"年份页 {year}: 年柱 / 纳音异常:{pillar!r} / {page.get('nayin')!r}")
        for key in ("startsAt", "startsAtUtc", "endsAt", "endsAtUtc", "springFestival"):
            if not isinstance(page.get(key), str) or not page[key]:
                raise ValueError(f"年份页 {year}: 字段 {key} 缺失:{page.get(key)!r}")
        if page["startsAt"] >= page["endsAt"]:
            raise ValueError(f"年份页 {year}: 起止颠倒 {page['startsAt']} → {page['endsAt']}")
        rel_rows = page.get("relations")
        if (not isinstance(rel_rows, list) or len(rel_rows) != len(BRANCHES)
                or any(not isinstance(r, dict) for r in rel_rows)
                or [r.get("branch") for r in rel_rows] != list(BRANCHES)):
            raise ValueError(f"年份页 {year}: relations 应为子→亥 12 条:{rel_rows!r}")
        relations_out = []
        for r in rel_rows:
            labels = r.get("relations")
            if (not isinstance(labels, list) or any(x not in RELATION_LABELS for x in labels)
                    or labels != [x for x in RELATION_LABELS if x in labels]
                    or (("本命" in labels) != (r["branch"] == branch))):
                raise ValueError(f"年份页 {year}: 生肖 {r.get('branch')!r} 的关系标签异常:{labels!r}")
            relations_out.append(
                {"branch": r["branch"], "animal": by_branch[r["branch"]]["slug"], "relations": labels})
        year_pages.append({
            "year": year,
            "slug": f"year-of-the-{animal['slug']}-{year}",
            "animal": animal["slug"],
            "en": animal["en"],
            "zh": animal["zh"],
            "zhHant": animal["zhHant"],
            "yearPillar": pillar,
            "branch": branch,
            "nayin": page["nayin"],
            "startsAt": page["startsAt"],
            "endsAt": page["endsAt"],
            "startsAtUtc": page["startsAtUtc"],
            "endsAtUtc": page["endsAtUtc"],
            "springFestival": page["springFestival"],
            "relations": relations_out,
        })
    got_years = [p["year"] for p in year_pages]
    if got_years != list(ZODIAC_YEAR_PAGES):
        raise ValueError(
            f"年份页年份应恰为 {list(ZODIAC_YEAR_PAGES)}(实得 {got_years};backend 与本脚本的 ZODIAC_YEAR_PAGES 不同步?)")
    return year_pages


# zodiac.json 的 _meta(来源 / 排序 / 口径 / 字段说明,纯静态文案):页面与内容集作者看这里,
# 不用读导出脚本
ZODIAC_META: dict = {
    "source": "backend app.engine.pillars(ZODIAC_NAME / ZODIAC_NAME_ZH / ZODIAC_NAME_ZH_HANT / ZHI_ELEMENT / EN2ZH / "
              "year_pillar_ganzhi)+ app.engine.branch_relations.relations_between + lunar_python(节气表 / "
              "LunarUtil.NAYIN / ZHI_HIDE_GAN / EightChar.MONTH_ZHI;venv subprocess);"
              "好朋友 / 需磨合自 terms.json branchRelations(不重算)",
    "generator": "tools/export_site_programmatic.py",
    "order": f"animals 按地支顺序子→亥;years 按公历年升序({ZODIAC_YEARS[0]}–{ZODIAC_YEARS[1]},"
             f"{ZODIAC_YEARS[1] - ZODIAC_YEARS[0] + 1} 年,每个生肖 "
             f"{(ZODIAC_YEARS[1] - ZODIAC_YEARS[0] + 1) // 12} 行,筛 animal 即得);"
             "yearPages 按年升序;勿手改,重跑生成器",
    "conventions": {
        "year": "一律按立春换年(与 App / 排盘引擎一致,不按春节):公历年 Y 的年柱 = 当年立春时刻起的干支;"
                "springFestival 是农历年 Y 正月初一的公历日期,只作对照——按春节换年的网站从那天起算下一个生肖",
        "time": "北京时间墙钟 YYYY-MM-DDTHH:mm(与 content.config.ts 的 isoMoment 同格式;lunar_python 节气表,"
                "秒截断不舍入);Utc 字段 = 减 8 小时(立春在 2 月,不在夏时制期间)",
        "relations": "relations = 该生肖地支与年支的全部关系标签,固定序 本命 → 六合 → 三合 → 六冲 → 相害 → 相刑;"
                     "同支记「本命」,三合 / 相刑按成对口径(同属一组即计,与好朋友的三合同口径);"
                     "一个生肖可同时有多种关系(如猴年的虎 = 六冲 + 相刑)",
    },
    "fields": {
        "animals[].slug": "生肖网址段 /{lang}/zodiac/{slug}(ZODIAC_NAME 英文名转小写)",
        "animals[].en / zh / zhHant": "生肖英文名 / 简体名 / 繁体名",
        "animals[].branch": "地支(译名与内链走 terms.json groups.earthlyBranches)",
        "animals[].element / elementZh": "地支五行:英文 key(pillars.ZHI_ELEMENT)与 terms.json fiveElements 键"
                                         "(zodiac 内容集 frontmatter 的 element 填后者)",
        "animals[].polarity": "地支阴阳:地支序号(子 = 0)偶数 yang、奇数 yin",
        "animals[].hideGan": "地支藏干(主气在前;译名走 terms.json heavenlyStems)",
        "animals[].month": "节气月序号:寅 = 1(正月,立春起)… 丑 = 12",
        "animals[].hour": "时辰起止(北京时间墙钟,end 不含;子时 23:00–01:00 跨午夜)",
        "animals[].friends / clash": "好朋友(六合 1 + 三合 2)与需磨合(六冲 1),地支,= terms.json branchRelations 原值;"
                                     "zodiac 内容集的 friends / clash 可整字段省略,手填则须与它相同",
        "years[].animal": "该年年支对应的生肖网址段",
        "years[].yearPillar / nayin": "年柱干支与纳音(纳音译名走 terms.json nayin)",
        "years[].lichun / lichunUtc": "该年立春时刻 = 该生肖年开始(止点 = 下一行的 lichun)",
        "yearPages[].slug": "年份页网址段 year-of-the-{生肖}-{年}",
        "yearPages[].startsAt / endsAt": "当年立春 → 次年立春(zodiac-year 内容集的 yearPillar / startsAt / endsAt 照它填,"
                                          "对应 *Utc 字段是同一时刻的 UTC 写法)",
        "yearPages[].relations[]": "12 个生肖(子→亥)与该年年支的关系;本命年只作说明",
    },
}


def build_zodiac() -> dict:
    """zodiac 类:terms.json 四组 + backend 事实 → animals / years / yearPages 三段(各段自带校验)。"""
    relations, nayin_terms, five_elements, stems = _zodiac_term_groups(load_terms())
    facts = zodiac_facts(ZODIAC_YEARS, ZODIAC_YEAR_PAGES)
    animals = _zodiac_animals(facts["animals"], relations, five_elements, stems)
    by_branch = {a["branch"]: a for a in animals}
    return {
        "_meta": ZODIAC_META,
        "animals": animals,
        "years": _zodiac_years(facts["years"], by_branch, nayin_terms),
        "yearPages": _zodiac_year_pages(facts["yearPages"], by_branch, nayin_terms),
    }


# ---------- zodiac-pairs(TASK-47):生肖配对 78 对 = 66 个不同生肖组合 + 12 个自配对 ----------

# 两支关系标签的输出序(先「相合」后「相摩擦」;一种都没有 = 空列表)。六合 / 三合 / 六冲 /
# 相害 / 相刑 取自 backend relations_between(与 zodiac.json 年份页同一函数);三会读 SANHUI
# 表,组五行读 SANHUI_ELEMENT / SANHE_ELEMENT(46.1 的 relations_between 未收三会,年份页用不到)
ZODIAC_PAIR_RELATION_ORDER: tuple[str, ...] = ("六合", "三合", "三会", "六冲", "相害", "相刑")
# 标题与开头用哪一种关系:引擎 analyze_natal_branch_relations 对「柱两两单标签」的既有优先序
# (六合 → 六冲 → 相害 → 相刑);四者都没有时依次退到 三合 → 三会;一种都没有 → None(页面写
# 「无特殊关系」);自配对恒 None(页面写「同生肖」)
ZODIAC_PAIR_HEADLINE_ORDER: tuple[str, ...] = ("六合", "六冲", "相害", "相刑", "三合", "三会")
ELEMENT_RELATIONS: tuple[str, ...] = ("同气", "相生", "相克")

# backend venv 里执行的多行源码(入参全走 argv:[1] = backend 路径,[2] = [[支A, 支B], …])。
# 只查表、不复制算法:两支关系调 relations_between,三会 / 组五行查 SANHUI / SANHE 表,五行生克
# 查 WO_SHENG / WO_KE(与 BACKEND_FACTS_CODE 同一判定)。自配对时 relations_between 记「本命」
# (本命年口径),这里不采用:同支不算三会,关系留空、由本脚本标 selfPair。任何不符预期(未知
# 地支 / 三合标签与 SANHE 表对不上 / 组缺五行)在子进程里抛异常,run_backend 转成 ValueError。
ZODIAC_PAIR_FACTS_CODE = """
import json, sys
sys.path.insert(0, sys.argv[1])
from app.engine.pillars import (ZODIAC_NAME, ZODIAC_NAME_ZH, ZODIAC_NAME_ZH_HANT,
                                ZHI_ELEMENT, EN2ZH, WO_SHENG, WO_KE)
from app.engine.branch_relations import (ZHI_ORDER, SANHE, SANHE_ELEMENT, SANHUI, SANHUI_ELEMENT,
                                         relations_between)

animals = []
for i, zhi in enumerate(ZHI_ORDER):
    el = ZHI_ELEMENT[zhi]
    animals.append({"branch": zhi, "en": ZODIAC_NAME[zhi], "zh": ZODIAC_NAME_ZH[zhi],
                    "zhHant": ZODIAC_NAME_ZH_HANT[zhi], "element": el, "elementZh": EN2ZH[el],
                    "polarity": "yang" if i % 2 == 0 else "yin"})
by_branch = {a["branch"]: a for a in animals}

pairs = []
for a, b in json.loads(sys.argv[2]):
    for zhi in (a, b):
        if zhi not in ZHI_ORDER:
            raise ValueError(f"未知地支: {zhi!r}")
    if a == b:
        labels, sanhe_el, sanhui_el = [], None, None
    else:
        labels = [x for x in relations_between(a, b) if x != "本命"]
        sanhe = next((g for g in SANHE if a in g and b in g), None)
        if ("三合" in labels) != (sanhe is not None):
            raise ValueError(f"{a}/{b}: relations_between 的三合标签与 SANHE 表对不上: {labels}")
        sanhui = next((g for g in SANHUI if a in g and b in g), None)
        if sanhui is not None:
            labels.append("三会")
        sanhe_el = EN2ZH[SANHE_ELEMENT[sanhe]] if sanhe else None
        sanhui_el = EN2ZH[SANHUI_ELEMENT[sanhui]] if sanhui else None
    ea, eb = ZHI_ELEMENT[a], ZHI_ELEMENT[b]
    if WO_SHENG.get(ea) == eb:
        relation, generates, controls = "相生", "A", None
    elif WO_SHENG.get(eb) == ea:
        relation, generates, controls = "相生", "B", None
    elif WO_KE.get(ea) == eb:
        relation, generates, controls = "相克", None, "A"
    elif WO_KE.get(eb) == ea:
        relation, generates, controls = "相克", None, "B"
    else:
        relation, generates, controls = "同气", None, None
    pairs.append({
        "branchA": a, "branchB": b, "relations": labels,
        "sanheElement": sanhe_el, "sanhuiElement": sanhui_el,
        "elementAZh": by_branch[a]["elementZh"], "elementBZh": by_branch[b]["elementZh"],
        "polarityA": by_branch[a]["polarity"], "polarityB": by_branch[b]["polarity"],
        "elementRelation": relation, "generatingDirection": generates, "controllingDirection": controls,
    })
print(json.dumps({"animals": animals, "pairs": pairs}, ensure_ascii=False))
"""


def zodiac_pair_facts(branch_pairs: list[tuple[str, str]]) -> dict:
    """经 backend venv 取生肖配对事实:12 条生肖(网址段用)+ 每对的关系 / 组五行 / 五行生克。"""
    facts = run_backend(ZODIAC_PAIR_FACTS_CODE, str(BACKEND), json.dumps(branch_pairs, ensure_ascii=False))
    if not isinstance(facts, dict) or set(facts) != {"animals", "pairs"}:
        got = sorted(facts) if isinstance(facts, dict) else type(facts).__name__
        raise ValueError(f"backend 生肖配对数据结构异常(应恰含 animals / pairs):{got}")
    if not isinstance(facts["animals"], list) or len(facts["animals"]) != len(BRANCHES):
        raise ValueError(f"backend 生肖条数异常:animals {len(facts['animals'])}(应 12)")
    if not isinstance(facts["pairs"], list) or len(facts["pairs"]) != len(branch_pairs):
        raise ValueError(f"backend 配对条数异常:pairs {len(facts['pairs'])}(应 {len(branch_pairs)})")
    return facts


def zodiac_pair_slugs(animals: list[dict]) -> list[tuple[str, str, str]]:
    """78 对 (slug, 支A, 支B):地支顺序子→亥 a ≤ b(含 12 个自配对)。animals 须已是子→亥序。"""
    if [a["branch"] for a in animals] != list(BRANCHES):
        raise ValueError(f"animals 不是子→亥 12 支各一条:{[a['branch'] for a in animals]}")
    return [
        (f"{animals[i]['slug']}-and-{animals[j]['slug']}", animals[i]["branch"], animals[j]["branch"])
        for i in range(len(animals)) for j in range(i, len(animals))
    ]


def _zodiac_pair_animals(facts_animals: list[dict], five_elements: dict) -> list[dict]:
    """animals 段:子→亥 12 条,只留配对页要用的字段(网址段 / 三语名 / 五行 / 阴阳)。

    逐字段校验:未知地支、网址段转不出 / 重复、五行与 terms.json fiveElements 对不上、阴阳取值。
    """
    animals: list[dict] = []
    seen: set[str] = set()
    for a in facts_animals:
        branch = _require_branch(a.get("branch"), "zodiac-pairs animals")
        slug = str(a.get("en", "")).lower()
        if not ANIMAL_SLUG_RE.fullmatch(slug):
            raise ValueError(f"{branch}: 生肖英文名 {a.get('en')!r} 转不出网址段")
        if slug in seen:
            raise ValueError(f"生肖网址段重复:{slug}")
        seen.add(slug)
        if a.get("polarity") not in ("yang", "yin"):
            raise ValueError(f"{branch}: 阴阳取值异常:{a.get('polarity')!r}")
        element_row = five_elements.get(a.get("elementZh"))
        if (a.get("element") not in ELEMENTS
                or not isinstance(element_row, dict)
                or str(element_row.get("en", "")).lower() != a["element"]):
            raise ValueError(
                f"{branch}: ZHI_ELEMENT {a.get('element')!r} 与 EN2ZH→terms.json fiveElements "
                f"{a.get('elementZh')!r} 对不上")
        for key in ("zh", "zhHant"):
            if not isinstance(a.get(key), str) or not a[key]:
                raise ValueError(f"{branch}: 字段 {key} 缺失或为空:{a.get(key)!r}")
        animals.append({
            "slug": slug, "en": a["en"], "zh": a["zh"], "zhHant": a["zhHant"], "branch": branch,
            "element": a["element"], "elementZh": a["elementZh"], "polarity": a["polarity"],
        })
    if [x["branch"] for x in animals] != list(BRANCHES):
        raise ValueError(f"animals 不是子→亥 12 支各一条:{[x['branch'] for x in animals]}")
    return animals


def _zodiac_pairs(facts_pairs: list[dict], animals: list[dict], branch_relations: dict,
                  five_elements: dict) -> list[dict]:
    """pairs 段:78 对(子→亥 a ≤ b),每对自带校验。

    校验:与 zodiac_pair_slugs 同序同支;标签须在 ZODIAC_PAIR_RELATION_ORDER 内,输出按该序重排;
    三合 / 三会 标签 ⇔ 组五行给了(且是 terms.json fiveElements 的键);六合 / 三合 / 六冲 须与
    terms.json branchRelations 的好朋友 / 需磨合一致(两份导出读同一张表,分叉即报);五行生克的
    关系与方向自洽;headline 按优先序取;自配对 = 同支 ⇔ 无关系 ⇔ headline 为空。
    """
    by_branch = {a["branch"]: a for a in animals}
    expected = zodiac_pair_slugs(animals)
    pairs: list[dict] = []
    for (slug, a, b), fact in zip(expected, facts_pairs):
        if not isinstance(fact, dict) or fact.get("branchA") != a or fact.get("branchB") != b:
            raise ValueError(
                f"backend 返回的第 {len(pairs) + 1} 对 {fact.get('branchA') if isinstance(fact, dict) else fact!r}"
                f"/{fact.get('branchB') if isinstance(fact, dict) else ''} 与预期的 {a}/{b} 不一致(顺序或条数变了?)")
        labels_in = fact.get("relations")
        if not isinstance(labels_in, list):
            raise ValueError(f"{slug}: relations 应是列表(实得 {labels_in!r})")
        unknown = [x for x in labels_in if x not in ZODIAC_PAIR_RELATION_ORDER]
        if unknown:
            raise ValueError(f"{slug}: backend 返回未知关系标签 {unknown}")
        labels = [x for x in ZODIAC_PAIR_RELATION_ORDER if x in labels_in]
        self_pair = a == b
        if self_pair and labels:
            raise ValueError(f"{slug}: 自配对不应带关系标签(实得 {labels})")
        for label, key in (("三合", "sanheElement"), ("三会", "sanhuiElement")):
            group_el = fact.get(key)
            if (label in labels) != (group_el is not None) or (group_el is not None and group_el not in five_elements):
                raise ValueError(f"{slug}: {label} 标签与 {key}={group_el!r} 对不上(须有标签即有组五行,且是 terms.json fiveElements 的键)")
        animal_a, animal_b = by_branch[a], by_branch[b]
        if not self_pair:
            rel = branch_relations[a]
            if (("六合" in labels) != (rel["friends"][0] == b)
                    or ("三合" in labels) != (b in rel["friends"][1:])
                    or ("六冲" in labels) != (rel["clash"] == b)):
                raise ValueError(
                    f"{slug}: 六合 / 三合 / 六冲 标签 {labels} 与 terms.json branchRelations[{a}]"
                    f"(好朋友 {rel['friends']} / 需磨合 {rel['clash']})不一致——两份导出分叉")
        if (fact.get("elementAZh"), fact.get("polarityA")) != (animal_a["elementZh"], animal_a["polarity"]) \
                or (fact.get("elementBZh"), fact.get("polarityB")) != (animal_b["elementZh"], animal_b["polarity"]):
            raise ValueError(f"{slug}: 两支五行 / 阴阳与 animals 段对不上:{fact}")
        relation = fact.get("elementRelation")
        generates, controls = fact.get("generatingDirection"), fact.get("controllingDirection")
        if relation not in ELEMENT_RELATIONS or generates not in ("A", "B", None) \
                or controls not in ("A", "B", None):
            raise ValueError(f"{slug}: 五行生克取值异常:{relation!r} / {generates!r} / {controls!r}")
        same_element = animal_a["element"] == animal_b["element"]
        consistent = {
            "同气": same_element and generates is None and controls is None,
            "相生": not same_element and generates is not None and controls is None,
            "相克": not same_element and generates is None and controls is not None,
        }[relation]
        if not consistent:
            raise ValueError(f"{slug}: 五行生克 {relation} 与方向 / 两支五行不自洽:{fact}")
        pairs.append({
            "slug": slug,
            "animalA": animal_a["slug"],
            "animalB": animal_b["slug"],
            "branchA": a,
            "branchB": b,
            "selfPair": self_pair,
            "relations": labels,
            "headline": next((x for x in ZODIAC_PAIR_HEADLINE_ORDER if x in labels), None),
            "sanheElement": fact.get("sanheElement"),
            "sanhuiElement": fact.get("sanhuiElement"),
            "elementA": animal_a["element"],
            "elementB": animal_b["element"],
            "elementAZh": animal_a["elementZh"],
            "elementBZh": animal_b["elementZh"],
            "polarityA": animal_a["polarity"],
            "polarityB": animal_b["polarity"],
            "elementRelation": relation,
            "generatingDirection": generates,
            "controllingDirection": controls,
        })
    return pairs


# zodiac-pairs.json 的 _meta(来源 / 排序 / 口径 / 字段说明,纯静态文案):页面与内容集作者看这里
ZODIAC_PAIRS_META: dict = {
    "source": "backend app.engine.branch_relations.relations_between(六合 / 三合 / 六冲 / 相害 / 相刑)"
              " + SANHUI / SANHUI_ELEMENT / SANHE_ELEMENT(三会与组五行)+ app.engine.pillars"
              "(ZODIAC_NAME 三表 / ZHI_ELEMENT / EN2ZH / WO_SHENG / WO_KE;venv subprocess);"
              "好朋友 / 需磨合自 terms.json branchRelations 交叉核对(不重算)",
    "generator": "tools/export_site_programmatic.py",
    "order": "pairs 按地支顺序子→亥 a ≤ b(78 对 = 66 个不同生肖组合 + 12 个自配对;animals 子→亥);勿手改,重跑生成器",
    "conventions": {
        "relations": "两支之间的全部关系标签,固定序 六合 → 三合 → 三会 → 六冲 → 相害 → 相刑,可为空数组;"
                     "一种都没有 = 无特殊关系(照实写,不补白);自配对恒为空",
        "selfPair": "自配对(同生肖;a === b):relations 为空、headline 为 null,页面按「同生肖」写;"
                    "同支不算三会,也不记本命(本命年是年支与年支的概念,不是两个人之间的关系)",
        "headline": "标题与开头用哪一种关系:引擎 analyze_natal_branch_relations 对柱两两单标签的既有优先序 "
                    "六合 → 六冲 → 相害 → 相刑;四者都没有时依次退到 三合 → 三会;一种都没有为 null"
                    "(页面写「无特殊关系」)。其余关系在正文里交代,不藏",
        "sanheElement / sanhuiElement": "三合局 / 三会方的组五行(terms.json fiveElements 的键;申子辰水 / 寅午戌火 / "
                                        "巳酉丑金 / 亥卯未木;亥子丑水 / 寅卯辰木 / 巳午未火 / 申酉戌金),"
                                        "无该关系为 null",
        "elementRelation": "两支地支五行的关系:同气 / 相生 / 相克(与 compat-pairs.json 的 dayMasterRelation 同一判定口径);"
                           "generatingDirection / controllingDirection = 相生 / 相克时谁生谁 / 谁克谁:A / B;否则 null",
        "polarityA / polarityB": "地支阴阳:地支序号(子 = 0)偶数 yang、奇数 yin(与 zodiac.json animals[].polarity 同口径)",
        "pairRelationVsFriends": "六合 = 好朋友名单的第一支、三合 = 好朋友名单的另两支、六冲 = 需磨合(与 App 生肖屏同一张表);"
                                 "相害 / 相刑 / 三会只在配对页讲,App 生肖屏不显示",
    },
    "fields": {
        "pairs[].slug": "配对页网址段 /{lang}/zodiac/compatibility/{slug}({a}-and-{b},a 按地支顺序在前)",
        "pairs[].animalA / animalB": "两个生肖的网址段(/{lang}/zodiac/{slug})",
        "pairs[].branchA / branchB": "两地支(译名与内链走 terms.json groups.earthlyBranches)",
        "animals[].slug / en / zh / zhHant": "生肖网址段 / 英文名 / 简体名 / 繁体名(= zodiac.json animals 同一字段)",
        "animals[].element / elementZh / polarity": "地支五行(英文 key 与 terms.json fiveElements 键)与阴阳",
    },
}


def all_branch_pairs() -> list[tuple[str, str]]:
    """78 对地支 (a, b):子→亥 a ≤ b(66 个不同组合 + 12 个自配对),与 zodiac_pair_slugs 同序。"""
    return [(a, b) for i, a in enumerate(BRANCHES) for b in BRANCHES[i:]]


def build_zodiac_pairs() -> dict:
    """zodiac-pairs 类:backend 事实 → animals / pairs 两段(各段自带校验)。"""
    relations, _nayin, five_elements, _stems = _zodiac_term_groups(load_terms())
    facts = zodiac_pair_facts(all_branch_pairs())
    animals = _zodiac_pair_animals(facts["animals"], five_elements)
    return {
        "_meta": ZODIAC_PAIRS_META,
        "animals": animals,
        "pairs": _zodiac_pairs(facts["pairs"], animals, relations, five_elements),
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
            # 摘要缺项在写文件之前报:报错了就不该留下「已写入一半」的产物
            summary = SUMMARIES.get(name)
            if summary is None:
                raise ValueError(f"类 {name!r} 没登记终端摘要(SUMMARIES 缺项,加类时漏了?)")
            out.write_text(rendered, encoding="utf-8")
            print(f"已写入 {display_path(out)}:{summary(data)}")
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as e:
        print(f"FAIL(脚本错误/backend 结构变化): {e}", file=sys.stderr)
        sys.exit(2)
