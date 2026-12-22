#!/usr/bin/env python3
"""官网内容校验(S02 #5)——内容生产闸门,每次动 site/src/content 后必跑。

规则(规格 README §8 内容红线 + S02):
  1. 禁词:backend forbidden_words.scan(绝对化结论)+ 额外英文禁词
     (accurate / predict 家族 / guarantee / lucky charm / cure / remedy /
     change your fate)+ 格局硬分类(十神/五行 en 名 + "structure" 结论式;
     中文「正官格 / 偏印格 / ……格」。从格/专旺是 App 诚实降级概念,**不**禁)
  2. frontmatter:必填字段、长度规则(title ≤60 / description 分语言
     en 140–160 字符、zh-hant 60–90 字 / inShort en ≤60 词或中文 ≤120 字 /
     faq 2–4)、lang 与目录一致、
     slug 与文件名一致且唯一、reviewedBy 非空才可 published: true
  2b. faq id(TASK-39.1,页内锚点 faq-{id} 的依据):每条都有 id、格式合法(小写字母
     数字加连字符,≤48 字符)、同页唯一;条目须是 q / a / id 三键形态(字符串列表项
     同样 FAIL,不放过「这条没有 id」);en / zh-hant 双胞胎页按位置一一相等
     (两种语言同一个锚点)。违反 → FAIL 并报文件与行号。缺 id 可跑
     python3 tools/add_faq_ids.py 补齐(幂等,只插 id: 行)
  3. 内链:每页正文站内链接 ≥ 8 条(计数只算 Markdown 语法);published: true
     的页面逐条解析路由(内容页路由由 content/** 中 published: true 的文件推导,
     经 launch.json 上线开关过滤;固定路由 = 站点骨架页清单,同样过开关过滤);
     **Markdown 与正文手写 HTML(<a href>)两种语法同一条规则**(TASK-27,
     2026-11-30:此前 HTML 链接完全不受校验,200 条合盘链接的反序+拼错都看不见);
     指向未发布/未上线目标的链接以 `"future"`(title 位)标记豁免死链
     (豁免不是大赦:future 目标必须落在「规划路由全集」= KNOWN_STATIC_ROUTES
     ∪ 全部内容路由(含草稿)∪ terms.json 各组条目 path × 双语(TASK-22,
     2026-11-30;此前「草稿路由或未上线分区」的规则在分区打开后会把指向
     尚未编写页面的合法 future 误判成笔误)∪ 合盘 55 对正序 slug × 双语
     (TASK-27,2026-11-30)∪ 生肖配对 78 对正序 slug × 双语(TASK-47),
     不在全集内 = 疑似笔误 FAIL——
     typo + future = 永久灰链,渲染层与产物扫描都看不见);
     published: false 的草稿豁免逐条解析(草稿区块可能整段未上线,
     2026-11-27 S03 拍板),但草稿绝不进 dist(规则 8)
  3b. 合盘链接必须正序(TASK-27,S11 前必修):正文里任何
     /{lang}/compatibility/{a}-and-{b} 链接(Markdown 或 HTML)若 a 排在
     b 之后 = FAIL 并给出正序网址——配对页只按天干顺序建页(55 对含
     10 个自配对),反序网址只做 301,反序链接上线后目标页不存在、永远灰链
  3c. 生肖配对链接必须正序、生肖名已知(TASK-47):/{lang}/zodiac/compatibility/
     {a}-and-{b}(Markdown 或 HTML)里 a 须按地支顺序(子→亥)排在 b 之前,且两个
     都是 zodiac-pairs.json 的生肖网址段;反序 = FAIL 并给出正序网址,未知生肖 = FAIL
  4. zodiac 的 friends/clash 若手填,必须与 terms.json branchRelations 一致
  4c. zodiac-year 的 year / yearPillar / startsAt / endsAt / slug 必须与 zodiac.json yearPages[]
     一致(TASK-46.4:schema 注释写「引擎导出,不手填」,此前只有注释没有检查;三个字段缺一
     不可,zodiac.json 读不到按脚本自身错误 exit 2)
  4d. 生肖配对页(TASK-47):animalA / animalB 必须是 zodiac-pairs.json 里的生肖网址段、
     按地支顺序(子→亥)A 不晚于 B,slug 必须等于 {a}-and-{b}(与 content.config.ts 同口径);
     配对总览页 slug 固定为 zodiac-compatibility
  5. 关键字段取值必须在 terms.json 对应组内(stem/god/star/element/branch)
  8. 草稿不进 dist:published: false 的页面路由出现在 dist = FAIL
     (SITE_PREVIEW_DRAFTS=1 预览构建后忘了重跑默认 build 的兜底)
  9. overview 分区总览页必须有对应页面文件 pages/[lang]/{slug}.astro,生肖配对总览页
     (zodiac-compatibility-overview,TASK-47)必须有 pages/[lang]/zodiac/compatibility.astro:
     这两个集合由页面文件硬映射驱动(见 content.config.ts 注释),漏建 = 页面静默不构建
     (发布态也不进 dist),任何其他闸门都不拦
  11. 地支链接口径(TASK-46.2,2026-12-21):site/src 源码与 dist 产物里不得有
     /{lang}/zodiac/{拼音} 链接——地支与生肖合一,地支页就是生肖页
     /{lang}/zodiac/{animal}(terms.json earthlyBranches.path 挂动物名)。拼音网址
     不在规划路由全集,留一条 = 永久灰链(future 声明豁免死链,却豁免不了「目标
     不存在」);正文 markdown 由规则 7 的 future 合理性校验兜,组件 / 数据文件 /
     产物由本规则兜。只在真实内容目录模式下扫(site/src + site/dist),--dir 夹具
     模式下由 site/tests/test_zodiac_pages.py 直调本函数

用法(仓库根):
    python3 tools/check_site_content.py                 # 校验 site/src/content
    python3 tools/check_site_content.py --dir <dir>     # 校验测试 fixtures
退出码:0 = PASS;1 = 内容 FAIL;2 = 脚本自身错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
CONTENT = ROOT / "site" / "src" / "content"
TERMS_JSON = ROOT / "site" / "src" / "data" / "terms.json"
ZODIAC_JSON = ROOT / "site" / "src" / "data" / "zodiac.json"
COLLECTIONS = ("day-master", "ten-gods", "five-elements", "stars", "guides", "zodiac", "zodiac-year",
               # overview = 分区总览页:slug 即路由段(/{lang}/{slug},无集合段,
               # 见 content_route() 特例),路由由 pages/[lang]/{section}.astro 出
               "overview",
               # 合盘配对页(TASK-37):/{lang}/compatibility/{a}-and-{b},55 对 × 双语;
               # 事实从 compat-pairs.json 取,frontmatter 只有 stemA / stemB
               "compatibility",
               # 生肖配对页(TASK-47):/{lang}/zodiac/compatibility/{a}-and-{b},78 对 × 双语;
               # 事实从 zodiac-pairs.json 取,frontmatter 只有 animalA / animalB。总览页
               # zodiac-compatibility-overview 一页两腿 → /{lang}/zodiac/compatibility
               # (两者的 URL 都走 content_route() 特例)
               "zodiac-compatibility", "zodiac-compatibility-overview")
CJK_RE = re.compile(r"[　-鿿豈-﫿]")
# faq 条目固定 id(TASK-39.1):与 content.config.ts 的 faqId 同一正则 / 上限;渲染锚点
# faq-{id} 是页内 DOM id,同页唯一,双胞胎页按位置相等(两种语言同一个锚点)
FAQ_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FAQ_ID_MAX = 48


# URL 不走默认 /{lang}/{collection}/{slug} 的集合(TASK-47 生肖配对:配对页与总览页都挂在
# /zodiac 前缀下)。新增特例只在这里登记一行;与 site/src/data/reachability.mjs 的
# contentRoute / CONTENT_ROUTE_RULES 同口径,两侧不得分叉
CONTENT_ROUTE_RULES: dict[str, Callable[[str, str], str]] = {
    # 年份页(TASK-46.3):/{lang}/zodiac/year-of-…,与生肖页同一个动态路由 pages/[lang]/zodiac/[slug].astro
    "zodiac-year": lambda lang, slug: f"/{lang}/zodiac/{slug}",
    # 78 对配对页:/{lang}/zodiac/compatibility/{a}-and-{b}
    "zodiac-compatibility": lambda lang, slug: f"/{lang}/zodiac/compatibility/{slug}",
    # 配对总览:/{lang}/zodiac/compatibility(URL 无 slug 段,页面在 pages/[lang]/zodiac/compatibility.astro)
    "zodiac-compatibility-overview": lambda lang, slug: f"/{lang}/zodiac/compatibility",
}
# 由页面文件硬映射驱动、页面文件名不从 slug 推的集合 → 页面文件(规则 9 的存在性检查)
HARD_MAPPED_PAGE_FILES: dict[str, str] = {
    "zodiac-compatibility-overview": "zodiac/compatibility.astro",
}


def content_route(collection: str, lang: str, slug: str) -> str:
    """内容文件 → 站点路由。普通集合 /{lang}/{collection}/{slug};overview 集合是
    分区总览页,slug 即路由段(/{lang}/{slug},URL 无集合段,页面在
    pages/[lang]/{section}.astro);其余特例(年份页归 /zodiac、生肖配对页与配对总览)见
    CONTENT_ROUTE_RULES——main() 的路由推导与
    check_file 的草稿登记共用本函数,两处口径不得分叉。"""
    if collection == "overview":
        return f"/{lang}/{slug}"
    rule = CONTENT_ROUTE_RULES.get(collection)
    return rule(lang, slug) if rule else f"/{lang}/{collection}/{slug}"

sys.path.insert(0, str(BACKEND))
from app.ai.forbidden_words import scan as backend_scan  # noqa: E402  (纯词表扫描,无 pydantic 依赖)

# ---------- 额外禁词(S02 规格明文;英文整词边界,大小写不敏感) ----------
EXTRA_EN_BANNED = [
    (r"\baccurate\b", "accurate"),
    (r"\bpredict(?:ion|ions|ive|able|ably|s|ed|ing)?\b", "predict(ion)"),
    (r"\bguarantee(?:d|s)?\b", "guarantee"),
    (r"\blucky\s+charms?\b", "lucky charm"),
    (r"\bcure(?:d|s)?\b", "cure"),
    (r"\bremed(?:y|ies)\b", "remedy"),
    (r"\bchange\s+your\s+fate\b", "change your fate"),
]
# 格局硬分类:十神/五行 en 名 + "structure" 作为结论式;从格/专旺(诚实降级)不在列
_TEN_GOD_EN = [
    "Companion", "Rob Wealth", "Eating God", "Hurting Officer",
    "Indirect Wealth", "Direct Wealth", "Direct Officer", "Seven Killings",
    "Direct Resource", "Indirect Resource",
]
_STRUCTURE_BANNED = re.compile(
    r"\b(?:" + "|".join(re.escape(n) for n in _TEN_GOD_EN)
    + r"|Wood|Fire|Earth|Metal|Water)\s+structure\b"
)
# 中文格局硬分类(十神格 + 常见外格;「从格」「专旺」是 App 诚实降级概念,不禁)
GE_ZH_BANNED = re.compile(
    r"(?:正官|偏官|七杀|七殺|正财|正財|偏财|偏財|正印|偏印|食神|伤官|傷官|比肩|劫财|劫財|"
    r"建禄|建祿|羊刃|魁罡|曲直|炎上|稼穑|稼穡|从革|從革|润下|潤下|从儿|從兒|从旺|從旺|化气|化氣)格"
)

# 上线开关(TASK-18,2026-11-27):唯一事实源是 site/src/data/launch.json——
# 翻开关只改那一个文件。本脚本与 TS 侧(site/src/data/launch.mjs 的
# matchSection,经 site.ts isLaunched 消费)按同一匹配规则各有一份实现:
#   命中 prefix ⇔ rest === prefix 或 rest.startsWith(prefix + "/"),
#   多条命中取最长 prefix 所属区块,未命中视为已上线;
# 行为一致性由两侧共读的 site/tests/fixtures/launch-cases.json 锁定
# (site/tests/launch.test.mjs × site/tests/test_launch.py)。
# 内容校验感知上线状态:未上线区块的目标页不算「存在的路由」——否则
# 第一批内容链到未上线页,校验能过、上线即死链(2026-11-27 外评修复)。
LAUNCH_JSON = ROOT / "site" / "src" / "data" / "launch.json"


def load_launch_sections() -> dict[str, dict]:
    """读取并结构校验 launch.json(读取失败或结构不符 → RuntimeError,上层 exit 2)。"""
    try:
        data = json.loads(LAUNCH_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"launch.json 读取失败: {e}") from e
    sections = data.get("sections") if isinstance(data, dict) else None
    if not isinstance(sections, dict) or not sections:
        raise RuntimeError(
            f"{LAUNCH_JSON} 结构不符:须为 {{\"sections\": {{<区块名>: "
            "{{enabled: bool, prefixes: […]}}}}}}(至少一个区块)")
    seen_prefixes: dict[str, str] = {}
    for name, sec in sections.items():
        ok = (
            isinstance(sec, dict)
            and isinstance(sec.get("enabled"), bool)
            and isinstance(sec.get("prefixes"), list)
            and len(sec["prefixes"]) > 0
            and all(isinstance(p, str) and p.startswith("/") and len(p) > 1
                    for p in sec["prefixes"])
        )
        if not ok:
            raise RuntimeError(
                f"launch.json 区块 {name!r} 结构不符:"
                "enabled 须为 bool,prefixes 须为非空列表且每项是 \"/…\" 形态的字符串")
        for p in sec["prefixes"]:
            # 尾斜杠前缀(如 "/guides/")永远不会被匹配规则命中(rest==p 不成立、
            # rest 也不会以 "/guides//" 开头)→ 区块静默变 no-op,必须显式拒绝
            if p.endswith("/"):
                raise RuntimeError(f"launch.json 区块 {name!r} 前缀 {p!r} 以 / 结尾——匹配规则永远不命中(静默 no-op),去掉尾斜杠")
            # 跨区块重复前缀会让「最长前缀胜出」按 JSON 键序静默仲裁,须显式拒绝
            if p in seen_prefixes:
                raise RuntimeError(
                    f"launch.json 前缀 {p!r} 重复登记于区块 {seen_prefixes[p]!r} 与 {name!r}"
                    "——一个路由前缀只能归属一个区块")
            seen_prefixes[p] = name
    return sections


def is_launched(rest: str, sections: dict[str, dict]) -> bool:
    """TS 侧 matchSection(launch.mjs)的 Python 镜像(匹配规则见 LAUNCH_JSON 注释)。"""
    launched = True
    best_len = -1
    for sec in sections.values():
        for p in sec["prefixes"]:
            if (rest == p or rest.startswith(p + "/")) and len(p) > best_len:
                launched = bool(sec["enabled"])
                best_len = len(p)
    return launched


def _route_launched(route: str, sections: dict[str, dict]) -> bool:
    """路由形如 /<lang>/<rest…>(或 /<lang>);rest 过 is_launched,无语言前缀视为已上线。"""
    parts = route.split("/", 2)
    if len(parts) < 2 or parts[1] not in ("en", "zh-hant"):
        return True
    rest = "/" + (parts[2] if len(parts) > 2 else "")
    return is_launched(rest, sections)


# 站点骨架固定路由(与 Header/Footer/nav 常量同步;内容页只许链这些 + 其他内容页)
KNOWN_STATIC_ROUTES = {
    "/", "/en", "/zh-hant",
    "/en/bazi-calculator", "/zh-hant/bazi-calculator",
    "/en/day-master-calculator", "/zh-hant/day-master-calculator",
    "/en/library", "/zh-hant/library",
    "/en/guides", "/zh-hant/guides",
    "/en/today", "/zh-hant/today",
    "/en/app", "/zh-hant/app",
    "/en/about", "/zh-hant/about",
    "/en/privacy", "/zh-hant/privacy",
    "/en/support", "/zh-hant/support",
    "/en/kitchen-sink", "/zh-hant/kitchen-sink",
}

# terms.json 路由的两条语言腿(规划路由全集用;组键是简体,path 语言无关)
PLANNED_LANGS = ("en", "zh-hant")


def planned_route_set(terms: dict) -> set[str]:
    """terms.json 各组条目的 path × 双语(TASK-22 future 校验的规划面来源)。

    组结构异质(branchRelations 的值是 {friends, clash} 无 path;nayin 等
    可能不是 dict)——逐层 isinstance 守卫,只收「dict 条目且 path 是 / 开头
    字符串」的条目;结构异常不静默吞(path 缺失的条目本来就没有路由可登记)。"""
    out: set[str] = set()
    groups = terms.get("groups")
    if not isinstance(groups, dict):
        return out
    for entries in groups.values():
        if not isinstance(entries, dict):
            continue
        for entry in entries.values():
            if not isinstance(entry, dict):
                continue
            path = entry.get("path")
            if not isinstance(path, str) or not path.startswith("/"):
                continue
            for lang in PLANNED_LANGS:
                out.add(f"/{lang}{path}")
    return out


def stem_order() -> list[str]:
    """天干顺序:解析 site/src/lib/daymaster.mjs 的 STEM_ORDER(单一事实源,不在
    Python 里另写天干表)。解析失败 → 抛 RuntimeError(main() 转 exit 2)。"""
    dm_path = ROOT / "site" / "src" / "lib" / "daymaster.mjs"
    m = re.search(r"STEM_ORDER\s*=\s*\[([^\]]*)\]", dm_path.read_text(encoding="utf-8"))
    if not m:
        raise RuntimeError(f"daymaster.mjs 里解析不出 STEM_ORDER({dm_path})")
    stems = re.findall(r'"([^"]+)"', m.group(1))
    if len(stems) != 10 or len(set(stems)) != 10:
        raise RuntimeError(f"STEM_ORDER 解析异常:{stems}(须 10 个互异天干)")
    return stems


def compat_stem_slugs(terms: dict) -> list[str]:
    """10 个天干 slug,按 STEM_ORDER 排序(TASK-27:合盘正序校验与规划路由
    共用的顺序事实源)。天干顺序取 stem_order();slug 取 terms.json
    heavenlyStems 各条 path 末段。两侧集合对不上 → 抛 RuntimeError(main() 转
    exit 2),不静默跳过。"""
    stems = stem_order()
    entries = terms.get("groups", {}).get("heavenlyStems")
    if not isinstance(entries, dict):
        raise RuntimeError("terms.json 缺 groups.heavenlyStems(合盘路由无从推导)")
    slug_by_stem: dict[str, str] = {}
    for stem, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        if not (isinstance(path, str) and path.startswith("/")):
            raise RuntimeError(f"terms.json heavenlyStems「{stem}」缺合法 path(合盘路由无从推导)")
        slug_by_stem[stem] = path.rstrip("/").split("/")[-1]
    if set(slug_by_stem) != set(stems):
        raise RuntimeError(
            f"terms.json heavenlyStems 与 daymaster.mjs STEM_ORDER 集合不一致:"
            f"{sorted(slug_by_stem)} vs {stems}"
        )
    slugs = [slug_by_stem[s] for s in stems]
    if len(set(slugs)) != 10:
        raise RuntimeError(f"heavenlyStems path 末段重复:{slugs}")
    return slugs


def compatibility_pair_routes(ordered_slugs: list[str]) -> set[str]:
    """合盘规划路由:55 对(45 个不同天干组合 + 10 个自配对)正序 slug × 双语
    (TASK-27)。配对页只按天干顺序建页(S11),反序网址只做 301、没有页面,
    故规划全集只收正序;j 从 i 起(含 i == j 的自配对)。"""
    out: set[str] = set()
    for i in range(len(ordered_slugs)):
        for j in range(i, len(ordered_slugs)):
            pair = f"{ordered_slugs[i]}-and-{ordered_slugs[j]}"
            for lang in PLANNED_LANGS:
                out.add(f"/{lang}/compatibility/{pair}")
    return out


ZODIAC_PAIRS_JSON = ROOT / "site" / "src" / "data" / "zodiac-pairs.json"


def zodiac_pairs_animals() -> list[dict]:
    """zodiac-pairs.json 的 animals 段(TASK-47;export_site_programmatic.py 导出):12 条、子→亥序。
    本 checker 只消费每条的 slug(生肖配对的顺序事实源:规则 3c 链接正序 / 规则 4d frontmatter 正序,
    以及规划路由推导);独有正文的生肖名遮盖另取 zodiac.json 的 animals[](TASK-46 × TASK-47 集成统一到
    那一份,见 zodiac_animal_names),所以这里不再校验 en / zh / zhHant——那几个字段的形状由
    export_site_programmatic.py --check(逐字节比对导出结果)兜。读不到 / 结构不符 → 抛 RuntimeError
    (main() 转 exit 2),不静默跳过。"""
    try:
        data = json.loads(ZODIAC_PAIRS_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"zodiac-pairs.json 读取失败 {e}(先跑 python3 tools/export_site_programmatic.py)") from e
    animals = data.get("animals") if isinstance(data, dict) else None
    if not isinstance(animals, list) or len(animals) != 12 or any(not isinstance(a, dict) for a in animals):
        raise RuntimeError(
            f"zodiac-pairs.json animals 应是 12 条生肖(实得 {len(animals) if isinstance(animals, list) else type(animals).__name__});"
            "生肖配对的路由 / 正序校验无从推导")
    for a in animals:
        if not isinstance(a.get("slug"), str) or not a["slug"]:
            raise RuntimeError(f"zodiac-pairs.json animals 条目缺 slug 或为空:{a}(生肖配对的正序校验 / 规划路由无从推导)")
    slugs = [a["slug"] for a in animals]
    if len(set(slugs)) != 12:
        raise RuntimeError(f"zodiac-pairs.json animals 的 slug 须互异(实得 {slugs})")
    return animals


def zodiac_animal_slugs(animals: list[dict]) -> list[str]:
    """12 个生肖网址段,按地支顺序子→亥(animals = zodiac_pairs_animals() 的返回,主流程只加载一次)。"""
    return [a["slug"] for a in animals]


def zodiac_pair_routes(ordered_slugs: list[str]) -> set[str]:
    """生肖配对规划路由:78 对(66 个不同生肖组合 + 12 个自配对)正序 slug × 双语(TASK-47)。
    配对页只按地支顺序建页,反序网址只做 301、没有页面,故规划全集只收正序;j 从 i 起。"""
    out: set[str] = set()
    for i in range(len(ordered_slugs)):
        for j in range(i, len(ordered_slugs)):
            pair = f"{ordered_slugs[i]}-and-{ordered_slugs[j]}"
            for lang in PLANNED_LANGS:
                out.add(f"/{lang}/zodiac/compatibility/{pair}")
    return out


# ---------- 独有正文检查(S11 验收项;TASK-37 起对 compatibility 集合生效,TASK-46.4 加 zodiac,
# TASK-47 加 zodiac-compatibility) ----------
# 程序化内容(55 对 × 两种语言)最容易写成「换个名词的同一篇」:每页看着有字,
# 读者翻三页发现是同一篇。这条检查只看**这一页独有的正文**:
#   - 正文 = md body(不含 frontmatter,frontmatter 由 parse_frontmatter 按行切);
#     链接只留锚文本、HTML 标签剥掉
#   - 按句切;在**同一集合、同一语言**里有 3 页以上出现的句子视为模板文字,不计入
#     (导航句、免责句、章节引导句可以复用,但撑不起一页)。比对前先把天干 / 五行 /
#     十神 / 地支与生肖(TASK-46.4 / TASK-47:zodiac.json animals[] 的 en / en 小写 / zh / zhHant,
#     三个目标集合同一张遮盖表;配对页的正序校验另取 zodiac-pairs.json 的 animals)
#     的名字遮盖成同一个占位符(TASK-38.7:只认逐字相同的话,「X 把 Y 看作七杀」
#     换个名字每页都算独有);**计数仍按原句文字**
#   - 同一页里遮盖后相同的句子只算一次(TASK-38.7)
#   - 剩下的独有句:en ≥300 词;zh-hant ≥500 个汉字(HAN_RE 只数汉字,句号、顿号、
#     引号等标点不算;建议值,按中文一词约 1.5–2 字折算)
# 不达标 → FAIL,点名页面与实际数量。不达标的页面多,说明写作模板化,该改模板或
# 写作规范,不是逐页补字。
UNIQUE_BODY_COLLECTIONS = ("compatibility", "zodiac", "zodiac-compatibility")
UNIQUE_MIN_WORDS = {"en": 300, "zh-hant": 500}
TEMPLATE_SENTENCE_MIN_PAGES = 3
# 汉字(U+3400–U+4DBF 扩展 A / U+4E00–U+9FFF 基本区 / U+F900–U+FAFF 兼容区)。
# CJK_RE(U+3000 起)仍是 en 页 inShort「中英混排」判定用的宽区间,把句号、顿号、
# 引号等标点也算了进去;两者口径不同,不要合并,也不要拿 CJK_RE 数汉字(TASK-38.7)
HAN_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
# 遮盖名字用的占位符:不是汉字、不是字母数字,不会与正文撞车;它只出现在「比对用」
# 的遮盖句里,计数一律用原句
_NAME_PLACEHOLDER = "〓"
# 名字来源:terms.json 四组的 键 / en / zhHant 三种写法(earthlyBranches 自 TASK-46.4 / TASK-47
# 加入:生肖页与生肖配对页正文里的地支名也遮盖,只认逐字相同的话换个地支每页都算独有),另加
# zodiac.json animals[] 的生肖名(en / en 小写 / zh / zhHant;英文正文里 "Horse" 与 "horse" 都常见,
# 两种写法都遮盖——否则「The horse year begins …」换个动物每页都算独有)
_NAME_GROUPS = ("heavenlyStems", "fiveElements", "tenGods", "earthlyBranches")
# 句末标点(半角 / 全角)之后零宽切,换行处也切:中文句号后没有空格,标题与列表项
# 各自成句。小数、缩写会被切碎,但碎片段(<12 字符)本来就丢掉,不影响按词 / 字计数
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s*|\n+")
_MIN_SENTENCE_CHARS = 12


def zodiac_animal_names(zodiac: dict | None) -> set[str]:
    """zodiac.json animals[] 的生肖名(en / en 小写 / zh / zhHant);zodiac 为 None(调用方没给)→ 空集。
    结构不对(animals 不是列表 / 条目缺字段)→ RuntimeError,不静默少遮一半名字。"""
    if zodiac is None:
        return set()
    animals = zodiac.get("animals") if isinstance(zodiac, dict) else None
    if not isinstance(animals, list):
        raise RuntimeError("zodiac.json 结构异常(缺 animals 列表),生肖名无从取")
    names: set[str] = set()
    for a in animals:
        if not isinstance(a, dict) or not all(isinstance(a.get(k), str) and a[k] for k in ("en", "zh", "zhHant")):
            raise RuntimeError(f"zodiac.json animals 条目缺 en / zh / zhHant:{a!r}")
        names.update((a["en"], a["en"].lower(), a["zh"], a["zhHant"]))
    return names


def _name_mask_re(terms: dict, extra_names: frozenset[str] | set[str] = frozenset()) -> re.Pattern[str]:
    """天干 / 地支 / 五行 / 十神名字(terms.json 四组)+ 生肖名(extra_names,来自 zodiac.json animals[];
    对 compatibility / zodiac / zodiac-compatibility 三个集合的正文同样生效)的遮盖正则
    (长的先替换;ASCII 名字按整词匹配,免得 `Ji` 吃掉 `Jin` 这类词的一部分)。"""
    names: set[str] = set(extra_names)
    for group in _NAME_GROUPS:
        for key, entry in terms["groups"][group].items():
            names.update((key, entry["en"], entry["zhHant"]))
    parts = []
    for name in sorted(names, key=lambda n: (-len(n), n)):
        escaped = re.escape(name)
        parts.append(rf"\b{escaped}\b" if name.isascii() else escaped)
    return re.compile("|".join(parts))


def _body_sentences(body: str) -> list[str]:
    """正文 → 句子列表:Markdown 链接只留锚文本、HTML 标签与标题井号剥掉,
    按句末标点或换行切;过短的碎片(<12 字符)不是句子,丢掉。"""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", body)      # [锚](目标 "future") → 锚
    text = re.sub(r"<[^>]+>", "", text)                             # HTML 标签 / 注释
    text = re.sub(r"^#+\s*", "", text, flags=re.M)                 # 标题井号
    text = re.sub(r"[*_`>|-]", "", text)                            # 强调 / 引用 / 表格符号
    out: list[str] = []
    for raw in _SENTENCE_SPLIT_RE.split(text):
        sentence = re.sub(r"\s+", " ", raw).strip()
        if len(sentence) >= _MIN_SENTENCE_CHARS:
            out.append(sentence)
    return out


def unique_body_failures(content_dir: Path, files: list[Path], terms: dict, zodiac: dict | None = None) -> list[str]:
    """逐页统计独有正文;不达标的返回 FAIL 行。非目标集合的文件不看。

    terms = terms.json 解析结果,名字遮盖表取自它的 heavenlyStems / earthlyBranches / fiveElements /
    tenGods;zodiac = zodiac.json 解析结果(生肖名也遮盖——zodiac / zodiac-compatibility 两个生肖类集合的正文
    里换个动物名不算独有;None = 不遮生肖名,只有 compatibility 目标时够用)。"""
    by_lang: dict[tuple[str, str], list[tuple[Path, str]]] = {}
    for path in files:
        rel = path.relative_to(content_dir)
        if len(rel.parts) != 3 or rel.parts[0] not in UNIQUE_BODY_COLLECTIONS:
            continue
        by_lang.setdefault((rel.parts[0], rel.parts[1]), []).append((rel, path.read_text(encoding="utf-8")))

    mask_re = _name_mask_re(terms, zodiac_animal_names(zodiac))
    failures: list[str] = []
    for (collection, lang), pages in sorted(by_lang.items()):
        minimum = UNIQUE_MIN_WORDS.get(lang)
        if minimum is None:
            failures.append(f"{collection}/{lang}: 独有正文门槛未登记(UNIQUE_MIN_WORDS 缺 {lang})")
            continue
        # 每页:句子按「遮盖名字后的文本」去重(同页重复只算一次),保留第一次出现的原句
        # 用于计数;frontmatter 解析不了的文件跳过——check_file 已对同一文件报过解析 FAIL
        page_sentences: list[tuple[Path, dict[str, str], int]] = []
        for rel, text in pages:
            try:
                _, body = parse_frontmatter(text)
            except YamlError:
                continue
            sentences = _body_sentences(body)
            first_by_masked: dict[str, str] = {}
            for sentence in sentences:
                first_by_masked.setdefault(mask_re.sub(_NAME_PLACEHOLDER, sentence), sentence)
            page_sentences.append((rel, first_by_masked, len(sentences)))
        pages_with: dict[str, set[str]] = {}
        for rel, first_by_masked, _ in page_sentences:
            for masked in first_by_masked:
                pages_with.setdefault(masked, set()).add(str(rel))
        template = {masked for masked, owners in pages_with.items()
                    if len(owners) >= TEMPLATE_SENTENCE_MIN_PAGES}
        for rel, first_by_masked, total in page_sentences:
            unique = [sentence for masked, sentence in first_by_masked.items() if masked not in template]
            text = " ".join(unique)
            amount = (len(HAN_RE.findall(text)) if lang == "zh-hant"
                      else len(re.sub(CJK_RE, " ", text).split()))
            if amount < minimum:
                in_page_dupes = total - len(first_by_masked)
                failures.append(
                    f"{rel}: 独有正文 {amount} {'个汉字' if lang == 'zh-hant' else '词'}"
                    f"< {minimum}(另有 {len(first_by_masked) - len(unique)} 句在 "
                    f"{TEMPLATE_SENTENCE_MIN_PAGES} 页以上重复、已按模板文字不计入"
                    + (f";同页重复 {in_page_dupes} 句只算一次)" if in_page_dupes else ")"))
    return failures


# ---------- 地支链接口径(TASK-46.2):全站不得有 /{lang}/zodiac/{拼音} 链接 ----------
# 地支与生肖合一(规格 README §3):地支页就是生肖页 /{lang}/zodiac/{animal}。terms.json
# earthlyBranches.path 自 TASK-46.2 起挂动物名;此前挂拼音(/zodiac/yin),已发布的 20 个
# 日主页季节表手写过这批链接(2026-12-21 用一次性脚本统一换掉)。拼音网址不在规划路由
# 全集,留一条就是永久灰链,渲染层降级与产物死链扫描都看不见——所以源码与产物都扫。
# 拼音表 = terms.json earthlyBranches 各条 en 译名 slugify(与 tools/export_site_terms.py
# 的 slugify 同一规则;标准库脚本不 import 它),与动物名相同的拼法不算(那是合法网址)。
# .js 必须在列:组件里的链接会编进 dist/_astro/*.js,只扫 .html 看不见它们
PINYIN_LINK_SCAN_EXTS = (".md", ".astro", ".mjs", ".mts", ".ts", ".js", ".json", ".css", ".html", ".txt", ".xml")
PINYIN_LINK_SCAN_NAMES = ("_redirects",)
PINYIN_LINK_SKIP_DIRS = ("node_modules",)


def _slugify(en: str) -> str:
    """英文译名 → URL slug(与 export_site_terms.py 的 slugify 同一规则)。"""
    return re.sub(r"[^a-z0-9]+", "-", en.lower()).strip("-")


def branch_pinyin_slugs(terms: dict) -> set[str]:
    """曾用作地支网址段的拼音(earthlyBranches 的 en 译名小写),剔掉与动物名相同的。"""
    group = terms.get("groups", {}).get("earthlyBranches")
    if not isinstance(group, dict) or not group:
        raise RuntimeError("terms.json 缺 groups.earthlyBranches(地支拼音表无从推导)")
    animals = set()
    pinyins = set()
    for entry in group.values():
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise RuntimeError("terms.json earthlyBranches 条目结构异常(缺 path,动物名网址段无从取)")
        animals.add(entry["path"].rstrip("/").split("/")[-1])
    for entry in group.values():
        slug = _slugify(entry.get("en", "") if isinstance(entry.get("en"), str) else "")
        if slug and slug not in animals:
            pinyins.add(slug)
    if not pinyins:
        raise RuntimeError("地支拼音表为空(terms.json earthlyBranches 的 en 译名与动物名全部相同?)")
    return pinyins


def pinyin_zodiac_link_failures(roots, terms: dict) -> list[str]:
    """扫描若干目录里的文本文件,报出每条 /{en|zh-hant}/zodiac/{拼音} 链接。

    roots = [(标签, 目录), …]:标签进报错前缀(如 site/src、site/dist)。跳过 node_modules;
    只看 PINYIN_LINK_SCAN_EXTS 后缀与 PINYIN_LINK_SCAN_NAMES 文件名。拼音表为空或
    terms.json 结构异常 → RuntimeError(main() 转 exit 2),不静默放行。"""
    pinyins = branch_pinyin_slugs(terms)
    pattern = re.compile(
        r"/(?:en|zh-hant)/zodiac/(" + "|".join(re.escape(p) for p in sorted(pinyins)) + r")(?![a-z0-9-])")
    out: list[str] = []
    for label, root in roots:
        for path in sorted(Path(root).rglob("*")):
            if not path.is_file() or any(part in PINYIN_LINK_SKIP_DIRS for part in path.parts):
                continue
            if path.suffix not in PINYIN_LINK_SCAN_EXTS and path.name not in PINYIN_LINK_SCAN_NAMES:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for m in pattern.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                out.append(
                    f"{label}/{path.relative_to(root).as_posix()}:{line}: 地支链接仍是拼音网址 {m.group(0)}"
                    "(地支与生肖合一,应写生肖网址 /{lang}/zodiac/{animal};拼音网址不在规划路由,"
                    "上线后永远灰链)")
    return out


# ---------- 迷你 YAML 解析(只支持 CONTENT_GUIDE.md 约定的形态;越界即报错) ----------


class YamlError(Exception):
    pass


def _parse_scalar(raw: str, line_no: int):
    raw = raw.strip()
    if raw == "":
        raise YamlError(f"行 {line_no}: 期望值,得到空")
    if raw == "[]":
        return []
    if raw.startswith('"'):
        if not raw.endswith('"') or len(raw) < 2:
            raise YamlError(f"行 {line_no}: 引号字符串未闭合: {raw[:40]!r}")
        return raw[1:-1].replace('\\"', '"')
    if raw in ("true", "false"):
        return raw == "true"
    if re.fullmatch(r"-?\d+", raw):
        return int(raw)
    return raw  # 裸字符串(日期 / slug / 汉字)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """解析 `--- … ---` frontmatter;返回 (数据, 正文)。

    只支持指南约定形态:标量 / 一层嵌套 dict / 字符串列表 / dict 列表(faq 的
    q / a / id 三键)。其他形态 → YamlError(调用方按内容 FAIL 报出)。
    """
    data, body, _ = _parse_frontmatter(text)
    return data, body


def parse_frontmatter_with_lines(text: str) -> tuple[dict, str, dict[str, list[dict[str, int]]]]:
    """同 parse_frontmatter,另返回 dict 列表各条目的键 → 行号(1 起;形如
    {"faq": [{"q": 18, "a": 19, "id": 20}, …]})——报错定位用,只有 dict 列表的键有。"""
    return _parse_frontmatter(text)


def _parse_frontmatter(text: str) -> tuple[dict, str, dict[str, list[dict[str, int]]]]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise YamlError("第 1 行必须是 ---")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise YamlError("frontmatter 未闭合(缺结束 ---)") from None

    data: dict = {}
    item_lines: dict[str, list[dict[str, int]]] = {}
    i = 1
    while i < end:
        line = lines[i]
        line_no = i + 1
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if line.startswith((" ", "\t")):
            raise YamlError(f"行 {line_no}: 意外缩进(顶层键必须顶格)")
        m = re.match(r"^([A-Za-z][A-Za-z0-9]*):\s*(.*)$", stripped)
        if not m:
            raise YamlError(f"行 {line_no}: 无法解析的行: {stripped[:50]!r}")
        key, inline = m.group(1), m.group(2)
        if key in data:
            raise YamlError(f"行 {line_no}: 顶层键重复: {key}")
        if inline:
            data[key] = _parse_scalar(inline, line_no)
            i += 1
            continue
        # 块值:一层 dict / 字符串列表 / dict 列表
        j = i + 1
        child: list | dict | None = None
        list_item: dict | None = None
        list_item_lines: dict[str, int] | None = None
        block_item_lines: list[dict[str, int]] = []
        while j < end:
            cl = lines[j]
            cstripped = cl.strip()
            if not cstripped:
                j += 1
                continue
            cind = len(cl) - len(cl.lstrip(" "))
            if cind == 0:
                break
            cno = j + 1
            if cstripped.startswith("- "):
                if child is None:
                    child = []
                elif not isinstance(child, list):
                    raise YamlError(f"行 {cno}: 混合 list/dict 块")
                item_body = cstripped[2:]
                if re.match(r"^[A-Za-z][A-Za-z0-9]*:", item_body):
                    km = re.match(r"^([A-Za-z][A-Za-z0-9]*):\s*(.*)$", item_body)
                    assert km is not None
                    if not km.group(2):
                        raise YamlError(f"行 {cno}: 列表项键必须有行内值")
                    list_item = {km.group(1): _parse_scalar(km.group(2), cno)}
                    child.append(list_item)
                    list_item_lines = {km.group(1): cno}
                    block_item_lines.append(list_item_lines)
                else:
                    if list_item is not None:
                        raise YamlError(f"行 {cno}: dict 列表与字符串列表混用")
                    child.append(_parse_scalar(item_body, cno))
            else:
                km = re.match(r"^([A-Za-z][A-Za-z0-9]*):\s*(.*)$", cstripped)
                if not km:
                    raise YamlError(f"行 {cno}: 无法解析的缩进行: {cstripped[:50]!r}")
                if isinstance(child, list):
                    if list_item is None:
                        raise YamlError(f"行 {cno}: 缩进键缺少 `- ` 列表引导")
                    assert list_item_lines is not None  # 与 list_item 同时赋值
                    if not km.group(2):
                        raise YamlError(f"行 {cno}: 列表项键必须有行内值")
                    list_item[km.group(1)] = _parse_scalar(km.group(2), cno)
                    list_item_lines[km.group(1)] = cno
                else:
                    if child is None:
                        child = {}
                    if not km.group(2):
                        raise YamlError(f"行 {cno}: 嵌套 dict 的键必须有行内值(两层以上不支持)")
                    child[km.group(1)] = _parse_scalar(km.group(2), cno)
            j += 1
        if child is None:
            raise YamlError(f"行 {line_no}: 块值 {key}: 为空(直接写行内值或删除该键)")
        data[key] = child
        if block_item_lines:
            item_lines[key] = block_item_lines
        i = j
    body = "\n".join(lines[end + 1:])
    return data, body, item_lines


# ---------- 各项检查 ----------


def _fm_published(path: Path) -> bool:
    """文件 frontmatter 的 published 取值(解析失败按未发布——该文件会由
    check_file 报解析 FAIL,路由推导侧保守跳过)。"""
    try:
        fm, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    except YamlError:
        return False
    return fm.get("published") is True


def check_file(path: Path, content_dir: Path, terms: dict, routes: set[str],
               slugs_seen: dict, failures: list[str], draft_routes: set[str],
               all_content_routes: set[str], planned_routes: set[str], *,
               pair_slugs: list[str], zodiac_slugs: list[str], faq_ids: dict,
               zodiac: dict | None = None) -> None:
    """单个内容文件的全部规则;失败项追加到 failures。

    pair_slugs = 天干 slug(STEM_ORDER 序),zodiac_slugs = 生肖网址段(子→亥序;zodiac-pairs.json);
    两者分别供合盘 / 生肖配对链接的正序校验与 slug 规则使用,类型相同、只差顺序——所以从 pair_slugs
    起一律关键字传参(2026-12-22 TASK-46 × TASK-47 集成:两张表在同一次合并里凑到一起,按位置传
    调换了也不报 TypeError)。

    faq_ids:跨文件共享,(collection, slug) → {lang: (相对路径, [(id, 行号), …])},
    只登记 id 全部合法的页面,供 main() 做双胞胎页按位置比对。"""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    def line_of(needle: str) -> list[int]:
        """报错行号:优先按链接语法定位(`](目标` / `href="目标"`,目标后随
        闭引号/右括号/#/?/空白/行尾才算命中,避免 /en/guides 被
        /en/guides/day-master-strength 的前缀遮蔽);同一目标出现多处时
        全部列出。链接语法找不到(禁词等非 URL 场景)退回子串扫描(前 24 字符)。"""
        probe = needle if len(needle) <= 24 else needle[:24]
        esc = re.escape(needle)
        hits: list[int] = []
        for pat in (re.compile(r"\]\(" + esc + r"(?=[\"'#?)\s]|$)"),
                    re.compile(r'href="' + esc + r'"')):
            for idx, ln in enumerate(lines, start=1):
                if pat.search(ln) and idx not in hits:
                    hits.append(idx)
        if hits:
            return sorted(hits)
        return [idx for idx, ln in enumerate(lines, start=1) if probe in ln]

    def fmt(idx: list[int]) -> str:
        return ",".join(map(str, idx)) if idx else "?"

    try:
        fm, body, item_lines = parse_frontmatter_with_lines(text)
    except YamlError as e:
        failures.append(f"{path.relative_to(content_dir)}: frontmatter 解析失败: {e}")
        return

    title = fm.get("title")
    description = fm.get("description")
    slug = fm.get("slug")
    lang = fm.get("lang")
    in_short = fm.get("inShort")
    faq = fm.get("faq")
    reviewed = fm.get("reviewedBy")
    published = fm.get("published", False)
    rel = path.relative_to(content_dir)

    # 1. 必填字段
    for required in ("title", "description", "slug", "lang", "inShort", "updated", "faq"):
        if required not in fm:
            failures.append(f"{rel}: 缺必填 frontmatter 字段 {required}")

    # 2. 长度与取值规则
    if isinstance(title, str) and len(title) > 60:
        failures.append(f"{rel}: title 超 60 字符({len(title)})")
    if isinstance(description, str):
        # 分语言分档(与 content.config.ts refineBase 同口径;2026-11-27 外评修订)
        if lang == "zh-hant":
            if not (60 <= len(description) <= 90):
                failures.append(f"{rel}: description 长度 {len(description)},zh-hant 要求 60–90 字")
        elif not (140 <= len(description) <= 160):
            failures.append(f"{rel}: description 长度 {len(description)},en 要求 140–160 字符")
    if isinstance(in_short, str):
        if CJK_RE.search(in_short):
            if len(in_short) > 120:
                failures.append(f"{rel}: inShort 中文超 120 字({len(in_short)})")
        elif len(in_short.split()) > 60:
            failures.append(f"{rel}: inShort 英文超 60 词({len(in_short.split())})")
    if isinstance(faq, list) and not (2 <= len(faq) <= 4):
        failures.append(f"{rel}: faq 必须 2–4 条(实际 {len(faq)})")
    elif "faq" in fm and not isinstance(faq, list):
        # 行内标量(`faq: "x"` / `faq: # 注释` 被 mini-YAML 解析成字符串):下面 2b 以列表为前提,
        # 不报就等于整段跳过;留到 zod 才报太晚
        failures.append(f"{rel}: faq 必须是 q / a / id 条的列表(2–4 条),不是 {type(faq).__name__}")
    if published and not (isinstance(reviewed, dict) and reviewed.get("date") and reviewed.get("reviewer")):
        failures.append(f"{rel}: published: true 但 reviewedBy 缺失/不完整(人工过目是发布前置)")

    # 2b. faq id(TASK-39.1):每条都有、格式合法、同页唯一;行号有 id 报 id 行、缺 id 报
    #     该条 `- q:` 行;不是 q / a / id 三键形态的条目(如字符串列表项)同样 FAIL——
    #     跳过它就等于放过「这条没有 id」。双胞胎页按位置比对是跨文件的事,放在 main()。
    page_ids: list[tuple[str, int]] = []  # [(id, 行号)] 按位置;只在全部合法时登记
    faq_lines = item_lines.get("faq", []) if isinstance(faq, list) else []
    if isinstance(faq, list):
        seen_ids: dict[str, int] = {}
        dict_no = -1  # dict 条目的出现序(faq_lines 只登记 dict 条目,与 idx 不一定同步)
        for idx, item in enumerate(faq):
            if not isinstance(item, dict):
                failures.append(f"{rel}: faq 第 {idx + 1} 条不是 q / a / id 三键形态(每条都要有 id)")
                continue
            dict_no += 1
            key_lines = faq_lines[dict_no] if dict_no < len(faq_lines) else {}
            where = f"{rel}:{key_lines.get('id') or key_lines.get('q', '?')}"
            value = item.get("id")
            if "id" not in item:
                failures.append(
                    f"{where}: faq 第 {idx + 1} 条缺 id(页内锚点 faq-{{id}} 的依据;"
                    "跑 python3 tools/add_faq_ids.py 补齐)")
                continue
            if not isinstance(value, str) or len(value) > FAQ_ID_MAX or not FAQ_ID_RE.fullmatch(value):
                failures.append(
                    f"{where}: faq 第 {idx + 1} 条 id={value!r} 格式不合法"
                    f"(小写字母数字加连字符,≤{FAQ_ID_MAX} 字符)")
                continue
            if value in seen_ids:
                failures.append(f"{where}: faq id {value!r} 与第 {seen_ids[value] + 1} 条重复(同页唯一)")
                continue
            seen_ids[value] = idx
            page_ids.append((value, key_lines.get("id", 0)))

    # 3. 目录/文件名一致性 + slug 唯一
    parts = rel.parts  # {collection}/{lang}/{file}
    if len(parts) != 3 or parts[0] not in COLLECTIONS:
        failures.append(f"{rel}: 路径必须是 {{collection}}/{{lang}}/{{slug}}.md 形态(collection ∈ {', '.join(COLLECTIONS)})")
    else:
        collection, dir_lang, filename = parts
        if lang != dir_lang:
            failures.append(f"{rel}: frontmatter lang={lang!r} 与目录段 {dir_lang!r} 不一致")
        if isinstance(slug, str) and slug != filename[:-3]:
            failures.append(f"{rel}: slug={slug!r} 与文件名 {filename[:-3]!r} 不一致")
        key = (collection, dir_lang, slug)
        if key in slugs_seen:
            failures.append(f"{rel}: slug 重复(同 {collection}/{dir_lang} 已有 {slugs_seen[key]})")
        slugs_seen[key] = rel
        # 2b 的跨文件比对数据:本页 faq id 全部合法才登记(缺 / 不合法的已逐条 FAIL)
        if isinstance(slug, str) and len(page_ids) == len(faq):
            faq_ids.setdefault((collection, slug), {})[dir_lang] = (rel, page_ids)
        # 规则 8 的数据源:草稿路由登记(页面层 getStaticPaths 按 published 正向过滤,
        # 这里登记给 main() 对 dist 反向兜底)
        if not published and isinstance(slug, str) and isinstance(lang, str):
            draft_routes.add(content_route(collection, lang, slug))

    # 4. 术语键取值必须在 terms.json 对应组内(非字符串取值同样 FAIL,不靠异常兜底)
    field_groups = {"stem": "heavenlyStems", "stemA": "heavenlyStems", "stemB": "heavenlyStems",
                    "god": "tenGods", "star": "shensha",
                    "element": "fiveElements", "branch": "earthlyBranches"}
    for field, group in field_groups.items():
        value = fm.get(field)
        if value is not None and (not isinstance(value, str) or value not in terms["groups"].get(group, {})):
            failures.append(
                f"{rel}: {field}={value!r} 不在 terms.json 组 {group} 内(译名/键必须来自单一事实源,且为字符串)"
            )

    # 4b. 合盘配对页(TASK-37):slug 必须等于 stemA / stemB 两个天干 slug 按正序拼成的
    #     {a}-and-{b}(与 content.config.ts 的 superRefine 同口径;自配对 a == b 合法)。
    #     stemA / stemB 不在天干表内的由规则 4 报过,这里只在天干表查得到时才比。
    if len(parts) == 3 and parts[0] == "compatibility":
        a, b = fm.get("stemA"), fm.get("stemB")
        stems = terms["groups"]["heavenlyStems"]
        if isinstance(a, str) and isinstance(b, str) and a in stems and b in stems:
            order = stem_order()
            expected = f"{pair_slugs[order.index(a)]}-and-{pair_slugs[order.index(b)]}" \
                if order.index(a) <= order.index(b) else None
            if expected is None:
                failures.append(
                    f"{rel}: 配对反序 stemA={a!r} 应不晚于 stemB={b!r}"
                    f"(应写 {b}-and-{a} 对应的正序 slug;反序网址只做 301,没有页面)")
            elif slug != expected:
                failures.append(f"{rel}: slug={slug!r} 应等于两干正序拼成的 {expected!r}")

    # 4c. 年份页(TASK-46.4):year / yearPillar / startsAt / endsAt / slug 必须与 zodiac.json yearPages[]
    #     一致(引擎导出,不手填)。缺任一字段 / 年份不在 yearPages / 任一值不同 → FAIL 点名字段与两边的值;
    #     zodiac.json 缺失或结构异常由 main() 转 exit 2(zodiac=None 时这里报「无从比对」,不放行)。
    if len(parts) == 3 and parts[0] == "zodiac-year":
        where = f"{rel}: zodiac-year"
        if zodiac is None:
            failures.append(f"{where}: zodiac.json 不可用,yearPillar / startsAt / endsAt 无从比对")
        else:
            pages = zodiac.get("yearPages") if isinstance(zodiac, dict) else None
            if not isinstance(pages, list):
                raise RuntimeError("zodiac.json 结构异常(缺 yearPages 列表)")
            year = fm.get("year")
            hit = next((p for p in pages if isinstance(p, dict) and p.get("year") == year), None)
            if not isinstance(year, int) or isinstance(year, bool) or hit is None:
                failures.append(f"{where}: year={year!r} 不在 zodiac.json yearPages 里(年份页只建导出过的年份,先跑 export_site_programmatic.py)")
            else:
                for field in ("yearPillar", "startsAt", "endsAt"):
                    got = fm.get(field)
                    if got != hit.get(field):
                        failures.append(
                            f"{where}: {field}={got!r} ≠ zodiac.json {hit.get(field)!r}(引擎导出,不手填;"
                            f"照 zodiac.json yearPages[] 的 {year} 条填)")
                if slug != hit.get("slug"):
                    failures.append(f"{where}: slug={slug!r} ≠ zodiac.json {hit.get('slug')!r}(年份页网址段由导出决定)")
    # 4d. 生肖配对页(TASK-47):animalA / animalB 须是 zodiac-pairs.json 的生肖网址段(子→亥序)、
    #     A 不晚于 B,slug = {a}-and-{b}(与 content.config.ts 的 superRefine 同口径;自配对合法);
    #     配对总览页 slug 固定(zodiac-compatibility-overview 一页两腿,URL 不带 slug)
    if len(parts) == 3 and parts[0] == "zodiac-compatibility":
        a, b = fm.get("animalA"), fm.get("animalB")
        animals = zodiac_slugs
        if isinstance(a, str) and isinstance(b, str) and a in animals and b in animals:
            ia, ib = animals.index(a), animals.index(b)
            if ia > ib:
                failures.append(
                    f"{rel}: 配对反序 animalA={a!r} 应不晚于 animalB={b!r}"
                    f"(应写 {b}-and-{a} 对应的正序 slug;反序网址只做 301,没有页面)")
            elif slug != f"{a}-and-{b}":
                failures.append(f"{rel}: slug={slug!r} 应等于两生肖正序拼成的 {a}-and-{b}")
        else:
            failures.append(
                f"{rel}: animalA / animalB={a!r} / {b!r} 须是 zodiac-pairs.json 的生肖网址段"
                f"({' / '.join(animals)})")
    if len(parts) == 3 and parts[0] == "zodiac-compatibility-overview" and slug != "zodiac-compatibility":
        failures.append(f"{rel}: 配对总览页 slug 须为 zodiac-compatibility(当前 {slug!r};URL 不带 slug 段)")

    # 5. zodiac friends/clash 手填值必须与导出一致(字段只要出现就比对;
    #    mini-YAML 只支持块状 `- ` 列表,行内 [丑, 辰] 会解析成裸字符串,同样要拦)
    if "friends" in fm or "clash" in fm:
        branch = fm.get("branch")
        exported = terms["groups"]["branchRelations"].get(branch) if isinstance(branch, str) else None
        if exported is None:
            failures.append(f"{rel}: friends/clash 手填但 branch={branch!r} 无导出关系可比对")
        else:
            friends_val = fm.get("friends")
            if friends_val is not None and not isinstance(friends_val, list):
                failures.append(
                    f"{rel}: friends 手填值解析成 {type(friends_val).__name__}"
                    f"(应为块状 `- ` 字符串列表),无法比对导出 {exported['friends']!r}"
                )
            elif friends_val is not None and friends_val != exported["friends"]:
                failures.append(f"{rel}: friends 手填 {friends_val!r} ≠ 导出 {exported['friends']!r}(关系字段由构建期导出,不手填)")
            clash_val = fm.get("clash")
            if clash_val is not None and not isinstance(clash_val, str):
                failures.append(
                    f"{rel}: clash 手填值解析成 {type(clash_val).__name__}(应为字符串),无法比对导出"
                )
            elif clash_val is not None and clash_val != exported["clash"]:
                failures.append(f"{rel}: clash 手填 {clash_val!r} ≠ 导出 {exported['clash']!r}(关系字段由构建期导出,不手填)")

    # 6. 禁词(backend scan + 额外英文 + 格局),命中报 文件:行
    #    行号按「命中原文」定位;词类标签随行展示(标签不是原文,直接拿它回查会丢行号)
    scan_targets = [x for x in (title, description, in_short, body) if isinstance(x, str)]
    if isinstance(faq, list):
        scan_targets += [f"{item.get('q', '')} {item.get('a', '')}" for item in faq if isinstance(item, dict)]
    word_hits: list[tuple[str, str]] = []  # (命中原文——用于行定位, 词类标签)
    for target in scan_targets:
        word_hits.extend((w, w) for w in backend_scan(target))
    for pattern, label in EXTRA_EN_BANNED:
        for target in scan_targets:
            m2 = re.search(pattern, target, re.IGNORECASE)
            if m2:
                word_hits.append((m2.group(0), label))
    for target in scan_targets:
        m2 = _STRUCTURE_BANNED.search(target)
        if m2:
            word_hits.append((m2.group(0), "…+structure(格局硬分类)"))
        m3 = GE_ZH_BANNED.search(target)
        if m3:
            word_hits.append((m3.group(0), "中文「……格」(格局硬分类)"))
    seen: set[tuple[str, str]] = set()
    for locate, label in word_hits:
        if (locate, label) in seen:  # 去重保序
            continue
        seen.add((locate, label))
        failures.append(f"{rel}:{fmt(line_of(locate))}: 禁词命中 {label}(原文 {locate!r})")

    # 7. 内链 ≥ 8;published: true 逐条解析路由,草稿豁免解析(见 docstring 规则 3)。
    #    链接两种语法都认(TASK-27):Markdown [文字](/路径) 与正文手写 HTML
    #    <a href="/路径">——死链 / future / 规划路由 / 合盘正序同一条规则;
    #    此前 HTML 链接完全不受校验(200 条合盘链接的反序+拼错都看不见)。
    #    链接可带 `"future"` 标记(title 位)声明「目标页未发布/分区未上线」:
    #    豁免死链——渲染层(rehype-gray-links)负责把不可达目标降级为灰 span,
    #    目标就绪后自动恢复链接,无需回改源文件。「≥ 8 条」计数口径不变,
    #    仍只算 Markdown 链接。
    links: list[tuple[str, bool]] = []  # (url, 是否带 future 声明)
    md_count = 0  # ≥8 计数口径:只算 Markdown 链接(与既有行为一致)
    for l in re.findall(r"(?<!\!)\[[^\]]*\]\((/[^)]+)\)", body):
        if l.startswith(("http://", "https://", "mailto:", "#")):
            continue
        url, _sep, title = l.partition(' "')
        links.append((url, title == 'future"'))
        md_count += 1
    for tag_s in re.findall(r"<a\b[^>]*>", body):
        m_href = re.search(r'(?<![\w-])href="(/[^"]*)"', tag_s)
        if not m_href:
            continue
        url = m_href.group(1)
        if url.startswith(("http://", "https://", "mailto:", "#")):
            continue
        m_title = re.search(r'(?<![\w-])title="([^"]*)"', tag_s)
        links.append((url, m_title is not None and m_title.group(1) == "future"))
    future: set[str] = set()
    for url, is_future in links:
        if is_future:
            future.add(url.split("#")[0].rstrip("/") or "/")
    # 合盘链接必须正序(docstring 规则 3b,TASK-27)。slug 未知(拼错)不在此拦,
    # 交死链 / future 合理性校验点名;本规则只管「两个已知天干且写反了」。
    for url, _is_future in links:
        m_pair = re.match(r"^/(en|zh-hant)/compatibility/([a-z0-9-]+)-and-([a-z0-9-]+)(?:[?#].*)?$", url)
        if not m_pair:
            continue
        slug_a, slug_b = m_pair.group(2), m_pair.group(3)
        if slug_a not in pair_slugs or slug_b not in pair_slugs:
            continue
        ia, ib = pair_slugs.index(slug_a), pair_slugs.index(slug_b)
        if ia <= ib:
            continue
        fixed = f"/{m_pair.group(1)}/compatibility/{pair_slugs[ib]}-and-{pair_slugs[ia]}"
        failures.append(
            f"{rel}:{fmt(line_of(url))}: 合盘链接反序 {url}(应写 {fixed}——"
            "S11 配对页只按天干顺序建页(55 对含 10 自配对),反序网址只做 301,"
            "反序链接的目标页不存在、上线后永远灰链)"
        )
    # 3c. 生肖配对链接必须正序、生肖名已知(TASK-47,docstring 规则 3c)。与 3b 同一条规则:
    #     页面只按地支顺序(子→亥 = zodiac-pairs.json animals 的序)建正序,反序网址只做 301;
    #     生肖名认不出同样 FAIL(拼错的生肖上线后永远灰链,死链 / future 校验都看不见)。
    for url, _is_future in links:
        m_zpair = re.match(r"^/(en|zh-hant)/zodiac/compatibility/([a-z0-9]+)-and-([a-z0-9]+)(?:[?#].*)?$", url)
        if not m_zpair:
            continue
        slug_a, slug_b = m_zpair.group(2), m_zpair.group(3)
        unknown = [x for x in (slug_a, slug_b) if x not in zodiac_slugs]
        if unknown:
            failures.append(
                f"{rel}:{fmt(line_of(url))}: 生肖配对链接 {url} 的生肖 {unknown} 不在 zodiac-pairs.json 内"
                f"(生肖网址段:{' / '.join(zodiac_slugs)})")
            continue
        if zodiac_slugs.index(slug_a) > zodiac_slugs.index(slug_b):
            fixed = f"/{m_zpair.group(1)}/zodiac/compatibility/{slug_b}-and-{slug_a}"
            failures.append(
                f"{rel}:{fmt(line_of(url))}: 生肖配对链接反序 {url}(应写 {fixed}——"
                "TASK-47 配对页只按地支顺序建页(78 对含 12 自配对),反序网址只做 301,"
                "反序链接的目标页不存在、上线后永远灰链)")
    if md_count < 8:
        failures.append(f"{rel}: 站内链接(Markdown 口径,HTML 链接同规则但不计入 ≥8){md_count} 条,要求 ≥ 8")
    if not published:
        return
    for link, _is_future in links:
        clean = link.split("#")[0].rstrip("/") or "/"
        if clean not in routes and clean not in future:
            failures.append(
                f"{rel}:{fmt(line_of(link))}: 死链 {link}(路由不存在;"
                f"若目标页尚未发布/分区未上线,链接标 title=\"future\" 声明灰链)"
            )
    # future 合理性校验(TASK-22 规划路由全集口径,2026-11-30;TASK-27 补合盘):
    # 豁免不是大赦。future 合法 ⇔ 目标不可达 ∧ 目标在「规划路由全集」内
    # (KNOWN_STATIC_ROUTES ∪ 全部内容路由(含草稿)∪ terms.json 各组 path × 双语
    # ∪ 合盘 55 对正序 slug × 双语)——分区打开后,指向该分区尚未编写页面的
    # future(如日主邻页指向未写的干)不再是笔误,反过来分区关闭时指向闭区
    # 乱造路径也不再被「未上线分区」一把豁免。已可达目标仍标 future 不报错
    # (保持现状:渲染层会剥掉 future 声明)。
    for target in sorted(future):
        if target in routes or target in planned_routes:
            continue
        failures.append(
            f"{rel}:{fmt(line_of(target))}: future 标记的 {target} 不在规划路由全集"
            "(KNOWN_STATIC_ROUTES ∪ 内容路由(含草稿)∪ terms.json 各组 path × 双语"
            "∪ 合盘 55 对正序 × 双语 ∪ 生肖配对 78 对正序 × 双语;"
            "疑似笔误——future 只能声明「目标页未发布/分区未上线」且目标必须是规划中的路由)"
        )


def faq_twin_failures(faq_ids: dict) -> list[str]:
    """en / zh-hant 双胞胎页(同 collection + slug)的 faq id 按位置一一相等(规则 2b)。
    条数不等或某位不同 → FAIL,两腿的文件与行号都报。只登记了一腿的不比(另一腿
    没有文件,或它的 id 已逐条 FAIL 报过)。"""
    out: list[str] = []
    for (_, _), by_lang in sorted(faq_ids.items()):
        if set(by_lang) != {"en", "zh-hant"}:
            continue
        (rel_en, ids_en), (rel_hant, ids_hant) = by_lang["en"], by_lang["zh-hant"]
        if len(ids_en) != len(ids_hant):
            out.append(
                f"{rel_en} / {rel_hant}: faq 条数 {len(ids_en)} vs {len(ids_hant)},双胞胎页须一一对应"
                "(繁中页的 id 按位置沿用英文页)")
            continue
        for pos, ((a, line_a), (b, line_b)) in enumerate(zip(ids_en, ids_hant)):
            if a != b:
                out.append(
                    f"{rel_en}:{line_a} / {rel_hant}:{line_b}: 第 {pos + 1} 条 faq id 不一致"
                    f"({a!r} vs {b!r};两种语言同一个锚点)")
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=str(CONTENT), help="内容目录(默认 site/src/content)")
    args = parser.parse_args()

    try:
        terms = json.loads(TERMS_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"脚本自身错误: terms.json 读取失败 {e}(先跑 python3 tools/export_site_terms.py)", file=sys.stderr)
        return 2

    content_dir = Path(args.dir)
    if not content_dir.exists():
        print(f"脚本自身错误: 内容目录不存在 {content_dir}", file=sys.stderr)
        return 2

    # zodiac.json(年份页事实对照 + 生肖名遮盖;TASK-46.4):缺失 / 解析失败 = 脚本自身错误,不静默放行
    try:
        zodiac = json.loads(ZODIAC_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"脚本自身错误: zodiac.json 读取失败 {e}(先跑 python3 tools/export_site_programmatic.py)", file=sys.stderr)
        return 2

    try:
        sections = load_launch_sections()
    except RuntimeError as e:
        print(f"脚本自身错误: {e}", file=sys.stderr)
        return 2

    files = sorted(p for p in content_dir.rglob("*.md") if not p.name.startswith("."))
    routes = set(KNOWN_STATIC_ROUTES)
    # 内容路由全部登记(all_content_routes,供 check_file 的 future 合理性
    # 校验用「草稿也算存在的目标」);可达集只收已发布页面(TASK-18 外评
    # 第 5 条:published:false 的草稿不算「存在的路由」,发布页链到草稿 = 死链)。
    # frontmatter 解析失败的文件跳过推导——check_file 会把它报成 FAIL,不静默。
    all_content_routes: set[str] = set()
    for p in files:
        parts = p.relative_to(content_dir).parts
        if len(parts) != 3:
            continue
        route = content_route(parts[0], parts[1], parts[2][:-3])
        all_content_routes.add(route)
        if _fm_published(p):
            routes.add(route)
    # 上线开关感知:未上线区块的路由不算存在,内容内链到它们 = 死链;
    # KNOWN_STATIC_ROUTES 一并过滤(/support 等随之受开关约束)。
    routes = {r for r in routes if _route_launched(r, sections)}

    # 合盘正序表(TASK-27):STEM_ORDER × terms.json heavenlyStems 推导;
    # 顺序事实源解析失败/两侧对不上 → exit 2(错误显式传播,不静默跳过)。
    try:
        pair_slugs = compat_stem_slugs(terms)
        compat_routes = compatibility_pair_routes(pair_slugs)
        zodiac_animals = zodiac_pairs_animals()
        zodiac_slugs = zodiac_animal_slugs(zodiac_animals)
        zodiac_pair_route_set = zodiac_pair_routes(zodiac_slugs)
    except RuntimeError as e:
        print(f"脚本自身错误: {e}", file=sys.stderr)
        return 2

    # 规划路由全集(future 合理性校验的合法性边界,TASK-22;TASK-27 补两项):
    # 「这页将来会存在」的全集 = 站点骨架固定路由(KNOWN_STATIC_ROUTES——
    # 文件头/规则注释/报错文案历来都说包含它,2026-11-30 复核发现实际漏并,
    # 指向 /en/guides 等规划中固定页的 future 被误判成笔误)∪ 全部内容路由
    # (含草稿)∪ terms.json 各组条目的 path × 双语(日主/十神/五行/神煞/
    # 生肖等术语页是规划中的路由,即使内容文件尚未编写)∪ 合盘 55 对正序
    # slug × 双语(45 组合 + 10 自配对;反序网址只做 301,不在全集)∪ 生肖配对 78 对正序
    # slug × 双语(TASK-47;顺序事实源 = zodiac-pairs.json animals)。
    # 不按上线开关过滤——future 声明的正是「现在不可达、将来有」。
    planned_routes = (planned_route_set(terms) | all_content_routes
                      | set(KNOWN_STATIC_ROUTES) | compat_routes | zodiac_pair_route_set)

    failures: list[str] = []
    slugs_seen: dict = {}
    draft_routes: set[str] = set()
    faq_ids: dict = {}
    for path in files:
        check_file(path, content_dir, terms, routes, slugs_seen, failures, draft_routes,
                   all_content_routes, planned_routes,
                   pair_slugs=pair_slugs, zodiac_slugs=zodiac_slugs, faq_ids=faq_ids, zodiac=zodiac)
    failures.extend(faq_twin_failures(faq_ids))

    # 产物死链扫描 + 草稿 dist 兜底只在真实内容目录运行时执行(2026-11-27
    # TASK-18 修:此前 dist 路径按 content_dir 相对推导,--dir 指到 fixtures
    # 时算出 site/tests/dist → 恒「dist 不存在」FAIL,test_s02 合规用例被误红)。
    # 测试模式显式打印跳过,不静默。
    if content_dir.resolve() != CONTENT.resolve():
        print("--dir 测试模式:跳过产物死链扫描与草稿 dist 兜底(仅真实内容目录执行)")
    else:
        # 产物死链扫描(2026-11-28 外评修复:此前「死链为 0」只是手工验证,
        # 未进守护栏;现扫 dist 全部 html 的站内 href,目标不存在 = FAIL)
        dist = content_dir.parent.parent / "dist"
        if not dist.is_dir():
            print(f"FAIL: site/dist 不存在({dist})——先 `cd site && npm run build`,"
                  f"产物死链校验是本脚本的一部分,不静默跳过", file=sys.stderr)
            return 1

        # 9. overview 页面文件存在性(2026-11-29 S07 批次五):overview 集合由
        #    pages/[lang]/{slug}.astro 硬映射驱动,漏建页面文件 = 页面静默不
        #    构建且无任何报错(显式传播纪律)。只在真实内容目录模式下检查
        #    (fixtures 不模拟 pages 树,同 dist 扫描的闸门口径)。放在 dist
        #    存在性早退之后——failures 收集了就必须走到末尾打印,不被吞。
        overview_pages = ROOT / "site" / "src" / "pages" / "[lang]"
        for p in files:
            rel = p.relative_to(content_dir)
            if len(rel.parts) != 3:
                continue
            if rel.parts[0] == "overview":
                page_file = overview_pages / f"{rel.parts[2][:-3]}.astro"
                if not page_file.is_file():
                    failures.append(
                        f"{rel}: overview 页面文件缺失 site/src/pages/[lang]/{rel.parts[2][:-3]}.astro"
                        "(集合由页面文件硬映射驱动,漏建 = 页面静默不构建)"
                    )
            elif rel.parts[0] in HARD_MAPPED_PAGE_FILES:
                page_file = overview_pages / HARD_MAPPED_PAGE_FILES[rel.parts[0]]
                if not page_file.is_file():
                    failures.append(
                        f"{rel}: 页面文件缺失 site/src/pages/[lang]/{HARD_MAPPED_PAGE_FILES[rel.parts[0]]}"
                        "(集合由页面文件硬映射驱动,漏建 = 页面静默不构建)"
                    )
        static_exts = (".css", ".js", ".ico", ".svg", ".png", ".jpg", ".webp",
                       ".woff2", ".txt", ".xml", ".webmanifest", ".map", ".json")
        for page in sorted(dist.rglob("*.html")):
            html = page.read_text(encoding="utf-8", errors="replace")
            for href in re.findall(r'href="(/[^"#?]*)', html):
                if href.endswith(static_exts):
                    continue
                target = dist / href.lstrip("/")
                if not (target.exists() or target.with_suffix(".html").exists()
                        or (target / "index.html").exists()):
                    failures.append(f"{page.relative_to(dist)} -> {href}(产物死链)")

        # 11. 地支链接口径(TASK-46.2):源码 + 产物都不得有 /{lang}/zodiac/{拼音}
        try:
            failures.extend(pinyin_zodiac_link_failures(
                (("site/src", ROOT / "site" / "src"), ("site/dist", dist)), terms))
        except RuntimeError as e:
            print(f"脚本自身错误: {e}", file=sys.stderr)
            return 2

        # 8. 草稿不进 dist(S03 草稿豁免的前提,2026-11-27):published:false 的页面
        #    内链未按路由解析,进 dist 就是上线死链。getStaticPaths 按 published 过滤是
        #    正向防线;这里反向兜底——dist 出现草稿路由 = 过滤失效(典型现场:本地
        #    SITE_PREVIEW_DRAFTS=1 预览构建后忘了重跑默认 build 就交校验)。
        for dr in sorted(draft_routes):
            draft_html = dr.lstrip("/") + ".html"
            if (dist / draft_html).exists():
                failures.append(
                    f"{draft_html}: 草稿页(published:false)进了 dist —— "
                    f"预览构建(SITE_PREVIEW_DRAFTS=1)后须重跑默认 build 再过校验"
                )

    # 10. 独有正文(S11 验收项;TASK-37):程序化内容每页的独有句要够量。
    #     --dir 夹具模式同样执行(负向夹具测试靠它),目标集合之外的内容不受影响;生肖名
    #     (TASK-46.4 / TASK-47)自 zodiac.json animals[] 取,一并遮盖(与上面同一次加载)。
    failures.extend(unique_body_failures(content_dir, files, terms, zodiac))

    print("=" * 64)
    print(f"内容校验:{len(files)} 个文件({content_dir})")
    print("=" * 64)
    if failures:
        print(f"结果: FAIL({len(failures)} 项)")
        for f in failures:
            print(f"  ✗ {f}")
        return 1
    if not files:
        print("结果: PASS(空目录 —— S03 起才有真实内容页)")
        return 0
    print(f"结果: PASS({len(files)} 个文件全过:禁词/长度/frontmatter/faq id/内链/术语取值/年份页事实对照/独有正文)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001  顶层兜底:脚本错误(exit 2)与内容 FAIL(exit 1)分开
        print(f"脚本自身错误(exit 2): {e}", file=sys.stderr)
        sys.exit(2)
