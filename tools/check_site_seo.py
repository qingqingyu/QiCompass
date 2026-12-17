#!/usr/bin/env python3
"""官网 SEO 产物校验(S06)—— 读 site/dist,构建(npm run build)之后跑。

覆盖规格 README §6 的可机检项:
  1  title:全站唯一(语言腿合并计)且 ≤60 字符
  2  description:140–160 字符(noindex 页跳过)
  3  canonical:绝对 URL、全站唯一、与页面自身干净 URL 一致
  4  hreflang:en / zh-Hant / x-default 三条齐,且双向闭合(A 指 B,B 必指回 A)
  5  JSON-LD:每段 application/ld+json 可解析(不校 schema 语义)
  6  og:image:引用存在、PNG、1200×630(尺寸读 IHDR,不依赖 Pillow)
  7  sitemap:index + shard 都在;shard loc ↔ indexable dist 页互为镜像;
     shard 内 xhtml:link 与页面 hreflang 一致;noindex 页不得进 sitemap
  8  robots.txt(含 Sitemap 行)/ llms.txt / llms-full.txt / 404.html 在位
  9  内链无 404:所有 dist 页(含 noindex 页与 404.html)的站内链接(去
     query/fragment,相对路径按引用页目录归一)能落到 dist 文件
 10  pair 重定向:gen-pair-redirects.mjs 生成段的目标页存在(带 :// 或 * 的
     外链/splat 目标跳过)
 11  og:image 语言腿:文件名 -en/-zh-hant 尾段与页面语言一致
 12  OG 枚举双源:site.ts OG_TYPES ↔ build_site_og.py OG_PAGES 键集相等,
     且 dist/og 文件集 == 类型 × 语言全积(png_size 单源自 build_site_og)
 13  孤页(TASK-22,2026-11-30):每个 indexable 页必须至少有 1 条来自
     「其他页面」的站内入链(<a href>),入链来源排除自身与 hreflang 语言
     兄弟页——语言切换互指不算发现途径(2026-11-30 外评:已发布的日主页
     唯一入链是语言兄弟,搜索引擎只能从 sitemap 发现,规格 §5 内链网状
     结构失效)。以后关分区前须先把该分区已发布页改回 published:false,
     否则本检查拦下(上线手册已写明)
 14  重复 id(TASK-39.2):任一 dist 页(含 noindex 页与 404)出现重复的 id 属性 → FAIL
     (通用规则,同时兜住问答锚点 faq-{id} 与答案框 in-short:同页重复 = 浏览器只滚到
     第一个,链接从此指错)
 15  FAQ 锚点(TASK-39.2,可收录页):每个 <details> 都带 id="faq-…";FAQPage 里每个
     Question.url = 规范网址 + #faq-…,且该锚点在页面上存在;有 FAQPage 的页,可见
     问答的锚点集合 = Question 的锚点集合(一一对应);有 Article 结构化数据的页恰好
     一个 id="in-short"(答案框),任何页不得超过一个
 16  llms.txt / llms-full.txt(TASK-39.4;site/scripts/gen-llms.mjs 按产物生成):两个文件里
     的每个网址都是可收录页的规范绝对网址 https://knowfate.app/…(不得列 noindex 页),
     带锚点的网址锚点在该页存在;每个可收录页都出现在两个文件里

FAIL 语义:任何一项不过 exit 1 并列出全部问题(不静默、不截断)。
用法(仓库根):python3 tools/check_site_seo.py [--dist <dir>]
  --dist 指定 dist 目录(默认 site/dist;site/tests/test_s06.py 负向夹具用)。
"""
from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# png_size 单源:build_site_og.py 的 IHDR 解析(含 <33B 短文件护栏)——两处
# 各写一份会漂移(2026-11-28 review,simplification advisory 落地)。
# 自举 script 目录进 sys.path:python3 -I 隔离模式(测试怎么调就怎么跑得通)。
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_site_og import png_size

REPO = Path(__file__).resolve().parent.parent
DIST = REPO / "site" / "dist"
DOMAIN = "https://knowfate.app"
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
XH_NS = "{http://www.w3.org/1999/xhtml}"

TITLE_MAX = 60
# description 语言分带与 tools/check_site_content.py(S02)同一口径:
# en 140–160 字符 / zh-hant 60–90 字(CJK SERP 摘要截断更早,拉长反而伤展示)
DESC_BAND = {"en": (140, 160), "zh-hant": (60, 90)}


def die(errors: list[str]) -> None:
    for e in errors:
        print(f"FAIL: {e}")
    sys.exit(1)


# robots meta 单源:is_indexable / is_nofollow 必须解析同一个 meta,正则
# 各写一份会单侧演化出语义漂移(nofollow 认得的形态 indexable 不认得)
ROBOTS_META_RE = re.compile(r'<meta name="robots" content="([^"]*)"')


def robots_content(html: str) -> str | None:
    m = ROBOTS_META_RE.search(html)
    return m.group(1) if m else None


def is_indexable(html: str) -> bool:
    c = robots_content(html)
    return not (c and "noindex" in c)


def is_nofollow(html: str) -> bool:
    """robots meta 含 nofollow(TASK-28 规则 13:这类页的出链不算入链来源)。"""
    c = robots_content(html)
    return bool(c and "nofollow" in c)


# id 属性:前面不能是单词字符或连字符——`\bid=` 会把 data-xxx-id="…" 一并当成 id
# (规则 14 误报重复、规则 15 把锚点误判为存在)。Astro 产物的属性一律双引号。
ID_ATTR_RE = re.compile(r'(?<![\w-])id="([^"]*)"')
DETAILS_TAG_RE = re.compile(r"<details\b([^>]*)>")
# HTML 注释不是 DOM:作者注释掉的旧标记(<!-- <details id="faq-x"> -->)不算 id、不算可见
# 问答。注释原样进 dist(404.html / library 页都有);代码块里展示的 <!-- 已转义成 &lt;!--,
# 不会被误剥
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
# 与 site/src/lib/faq-anchor.mjs 的 FAQ_ANCHOR_PREFIX / IN_SHORT_ID 同值(纯 stdlib 脚本不能
# import mjs;两边漂移 = 全站问答锚点检查红,不会静默放行)
IN_SHORT_ID = "in-short"
FAQ_ANCHOR_PREFIX = "faq-"


def live_markup(raw: str) -> str:
    """去掉 HTML 注释的标记(规则 14 / 15 只看真正进 DOM 的部分)。"""
    return HTML_COMMENT_RE.sub("", raw)


def page_ids(raw: str) -> list[str]:
    """页面全部 id 属性值(按出现顺序;规则 14 的重复检测与规则 15 的锚点存在性共用)。
    参数名避开 html 模块(同 main 的约定)。"""
    return ID_ATTR_RE.findall(raw)


def details_ids(raw: str) -> list[str | None]:
    """每个 <details> 的 id(缺 id 为 None)。"""
    out: list[str | None] = []
    for attrs in DETAILS_TAG_RE.findall(raw):
        m = ID_ATTR_RE.search(attrs)
        out.append(m.group(1) if m else None)
    return out


def as_list(value) -> list:
    """schema.org 的 @type / mainEntity 单值与数组两种写法都合法,统一成列表再看
    (只认数组形态 = `@type: ["WebPage", "FAQPage"]` 的页整段静默不查)。"""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def jsonld_nodes(data) -> list[dict]:
    """一段**已解析**的 JSON-LD 里的全部节点对象(顶层数组 / @graph 展开;非 dict 项跳过)。"""
    if isinstance(data, dict):
        graph = data.get("@graph")
        return [n for n in (graph if isinstance(graph, list) else [data]) if isinstance(n, dict)]
    return [n for n in data if isinstance(n, dict)] if isinstance(data, list) else []


def faq_anchor_errors(rel: str, raw: str, canonical: str | None, jsonld: list) -> list[str]:
    """规则 15(逐页):details 锚点 / Question.url / 可见问答与 FAQPage 一一对应 / 答案框
    in-short。raw = 去掉 HTML 注释的页面标记(live_markup);jsonld = 本页**解析成功**的
    JSON-LD 段,解析失败的段由规则 5 点名,不在这里重复报,也不能让它把其余问题带崩
    (2026-12-17 双 review 轮 1:此前这里对每段再 json.loads 一遍,坏段直接 traceback 退出,
    「列出全部问题」的约定失效)。"""
    out: list[str] = []
    ids = page_ids(raw)
    anchors = set(ids)
    d_ids = details_ids(raw)
    for d in d_ids:
        if d is None or not d.startswith(FAQ_ANCHOR_PREFIX):
            out.append(f"{rel}: <details> 缺 id=\"{FAQ_ANCHOR_PREFIX}…\" 锚点(每条问答都要能被单独链接)")
    visible = {d for d in d_ids if d}
    nodes = [n for data in jsonld for n in jsonld_nodes(data)]
    faq_pages = [n for n in nodes if "FAQPage" in as_list(n.get("@type"))]
    questions = [q for n in faq_pages for q in as_list(n.get("mainEntity")) if isinstance(q, dict)]
    declared: set[str] = set()
    for q in questions:
        url = q.get("url")
        frag = url.rsplit("#", 1)[1] if isinstance(url, str) and "#" in url else None
        well_formed = (canonical is not None and frag is not None
                       and url == f"{canonical}#{frag}" and frag.startswith(FAQ_ANCHOR_PREFIX))
        if not well_formed:
            out.append(f"{rel}: FAQPage 的 Question.url {url!r} 须为 规范网址#{FAQ_ANCHOR_PREFIX}{{id}}"
                       f"(规范网址 {canonical})")
            continue
        if frag in declared:
            out.append(f"{rel}: FAQPage 的 Question.url 重复:{url}")
            continue
        declared.add(frag)  # 形态合法就计入声明集(锚点在不在是下一句的事),集合比对才有意义
        if frag not in anchors:
            out.append(f"{rel}: FAQPage 的 Question.url 指向不存在的锚点 #{frag}")
    # 门是「本页有 FAQPage 节点」而不是「questions 非空」:mainEntity 为空而页面有可见问答,
    # 同样是一一对应被破坏(按 questions 取门会静默放行)
    if faq_pages and visible != declared:
        out.append(f"{rel}: 可见问答锚点与 FAQPage 不一一对应"
                   f"(页面 {sorted(visible)} vs 结构化数据 {sorted(declared)})")
    in_short = ids.count(IN_SHORT_ID)
    if in_short > 1:
        out.append(f"{rel}: id=\"{IN_SHORT_ID}\" 出现 {in_short} 次(答案框全页只能一个)")
    elif in_short == 0 and any("Article" in as_list(n.get("@type")) for n in nodes):
        out.append(f"{rel}: 文章页缺答案框锚点 id=\"{IN_SHORT_ID}\"(AnswerBox 没渲染或 id 被改)")
    return out


# llms 文件里的站内网址:到空白 / 括号 / 引号 / 反引号为止(markdown 链接 `(url)`、
# `URL: url` 行、行内 `url)` 三种写法都覆盖)。协议可缺、http / https 都先抓进来,再在下面要求
# 规范形态——只认 `https://knowfate.app` 前缀的话,`http://knowfate.app/…` 这类网址就成了
# 规则看不见的盲区(2026-12-17 双 review 轮 1)。主机名取自 DOMAIN,不在正则里另抄一份
LLMS_URL_RE = re.compile(rf"(?:https?:)?//{re.escape(DOMAIN.split('://', 1)[1])}[^\s<>\"'`)\]]*")


def llms_errors(indexable: dict, files: tuple) -> list[str]:
    """规则 16:两个 llms 文件里的每个网址 = 可收录页的规范绝对网址(不得列 noindex 页),带锚点时
    锚点存在;每个可收录页都出现在两个文件里。指向 llms 文件自身的网址只要求文件在 dist。"""
    out: list[str] = []
    live_by_url = {i["canonical"].rstrip("/"): i["live"] for i in indexable.values()}
    rel_by_url = {i["canonical"].rstrip("/"): p.relative_to(DIST).as_posix() for p, i in indexable.items()}
    self_urls = {f"{DOMAIN}/{f.name}" for f in files}
    # 锚点存在性逐条查,但同一页的 id 集合只扫一次:几百条问答锚点落在同一批页上,
    # 每条都重扫整页占掉 checker 约四分之一的耗时(2026-12-17 双 review 轮 1 实测 0.4s)
    id_sets: dict[str, set[str]] = {}
    for f in files:
        if not f.is_file():
            continue  # 在位检查已报
        listed: set[str] = set()
        for url in LLMS_URL_RE.findall(f.read_text(encoding="utf-8")):
            if not url.startswith(f"{DOMAIN}/"):
                out.append(f"{f.name}: 网址 {url} 不是规范绝对网址(须以 {DOMAIN}/ 开头)")
                continue
            base, _, frag = url.partition("#")
            if base in self_urls:
                if not (DIST / base.rsplit("/", 1)[-1]).is_file():
                    out.append(f"{f.name}: 指向的 {base} 不在 dist")
                continue
            if base not in live_by_url:
                out.append(f"{f.name}: 网址 {base} 不是 dist 里的可收录页(死链或 noindex 页)")
                continue
            if frag:
                if base not in id_sets:
                    id_sets[base] = set(page_ids(live_by_url[base]))
                if frag not in id_sets[base]:
                    out.append(f"{f.name}: {url} 的锚点 #{frag} 在 {rel_by_url[base]} 不存在")
            listed.add(base)
        for u in sorted(set(live_by_url) - listed):
            out.append(f"{f.name}: 可收录页 {u} 未列出({rel_by_url[u]})")
    return out


def main() -> int:
    global DIST
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", type=Path, default=None,
                    help="dist 目录(默认 site/dist;负向测试夹具用)")
    args = ap.parse_args()
    if args.dist is not None:
        DIST = args.dist.resolve()

    errors: list[str] = []
    if not DIST.is_dir():
        die([f"dist 不存在:{DIST}——先 `cd site && npm run build`"])

    # ---- 收页(404.html 靠自身 noindex meta 落到 indexable 之外,无代码豁免;
    #      它无 canonical/title,若 meta 被删,下面逐页检查会点名它)----
    files = sorted(p for p in DIST.rglob("*.html"))
    pages: dict[Path, dict] = {}
    for p in files:
        # 局部变量命名避开 html 模块名——函数内任何赋值都会让 html.unescape
        # 解析成字符串属性(首跑即 AttributeError),此处统一用 raw。
        raw = p.read_text(encoding="utf-8")
        info = {
            "html": raw,
            # 去 HTML 注释的标记:规则 14 / 15 只看进 DOM 的部分(注释里的 id / details 不算)
            "live": live_markup(raw),
            "indexable": is_indexable(raw),
            # nofollow 来源页标记(规则 13 入链来源排除;TASK-28)
            "nofollow": is_nofollow(raw),
            "title": (re.search(r"<title>(.*?)</title>", raw, re.S) or [None, ""])[1],
            "desc": (re.search(r'<meta name="description" content="([^"]*)"', raw) or [None, None])[1],
            "canonical": (re.search(r'<link rel="canonical" href="([^"]*)"', raw) or [None, None])[1],
            "hreflang": re.findall(r'<link rel="alternate" hreflang="([^"]*)" href="([^"]*)"', raw),
            "og": (re.search(r'<meta property="og:image" content="([^"]*)"', raw) or [None, None])[1],
            "jsonld": re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', raw, re.S),
        }
        pages[p] = info

    indexable = {p: i for p, i in pages.items() if i["indexable"]}
    if not indexable:
        die(["dist 中没有任何 indexable 页"])

    # ---- 14 重复 id(全部页面,含 noindex 页与 404;TASK-39.2)----
    for p, i in sorted(pages.items()):
        seen: dict[str, int] = {}
        for value in page_ids(i["live"]):
            seen[value] = seen.get(value, 0) + 1
        for value, count in seen.items():
            if count > 1:
                errors.append(f"{p.relative_to(DIST).as_posix()}: id \"{value}\" 重复出现 {count} 次(同页 id 须唯一)")

    # ---- 1/2/3/5/6:逐页 ----
    seen_titles: dict[str, str] = {}
    seen_canonicals: dict[str, str] = {}
    for p, i in sorted(indexable.items()):
        rel = p.relative_to(DIST).as_posix()
        # 实体按渲染口径计数(&amp; 渲染为 1 字符);语言腿取自路径前缀
        lang = "zh-hant" if rel.startswith("zh-hant") else "en"
        dmin, dmax = DESC_BAND[lang]
        title = html.unescape(i["title"]).strip()
        if not title:
            errors.append(f"{rel}: 无 <title>")
        elif len(title) > TITLE_MAX:
            errors.append(f"{rel}: title {len(title)} 字符 > {TITLE_MAX}:{title[:70]}…")
        if title in seen_titles:
            errors.append(f"{rel}: title 与 {seen_titles[title]} 重复:{title}")
        elif title:
            seen_titles[title] = rel

        desc = html.unescape(i["desc"]) if i["desc"] is not None else None
        if desc is None:
            errors.append(f"{rel}: 无 meta description")
        elif not (dmin <= len(desc.strip()) <= dmax):
            errors.append(f"{rel}: description {len(desc.strip())} 字符,{lang} 须 {dmin}–{dmax}")

        can = i["canonical"]
        if not can:
            errors.append(f"{rel}: 无 canonical")
        else:
            if not can.startswith(DOMAIN):
                errors.append(f"{rel}: canonical 非绝对 URL:{can}")
            if can in seen_canonicals:
                errors.append(f"{rel}: canonical 与 {seen_canonicals[can]} 重复:{can}")
            else:
                seen_canonicals[can] = rel
            # canonical 必须指向自身干净 URL(dist 相对路径去 .html 即 URL path)
            expect = f"{DOMAIN}/{rel[:-5]}"
            if can.rstrip("/") != expect.rstrip("/"):
                errors.append(f"{rel}: canonical({can})与自身 URL({expect})不一致")

        # 解析一次、结果留给规则 15:失败的段在此点名后不进 jsonld(规则 15 只看解析得出的
        # 节点,其余问题照常列全——不能让一段坏 JSON 把整个 checker 带崩)
        jsonld: list = []
        for n, blob in enumerate(i["jsonld"]):
            try:
                jsonld.append(json.loads(blob))
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: JSON-LD #{n + 1} 解析失败:{exc}")

        # ---- 15 FAQ 锚点 / 答案框(TASK-39.2)----
        errors.extend(faq_anchor_errors(rel, i["live"], can, jsonld))

        og = i["og"]
        if not og:
            errors.append(f"{rel}: 无 og:image")
        else:
            m = re.match(rf"{re.escape(DOMAIN)}/og/([\w-]+\.png)$", og)
            if not m:
                errors.append(f"{rel}: og:image 非站内 /og/ PNG:{og}")
            else:
                stem = m.group(1)[:-4]
                # 语言腿:文件名 -en/-zh-hant 尾缀与页面语言一致(2026-11-28
                # review RT5——en 页引 zh-hant 图此前照样 PASS)。腿取尾缀匹配
                # 而非最后一个连字符段:zh-hant 自带连字符,rsplit 只会拆出
                # hant,真实 dist 上 7 张 zh-hant 页全误报(首轮构建实测);
                # 负向夹具用 en 图恰好无连字符才没暴露。长尾缀先试。
                leg = next((s[1:] for s in ("-zh-hant", "-en") if stem.endswith(s)),
                           stem.rsplit("-", 1)[-1])
                if leg != lang:
                    errors.append(f"{rel}: og:image {m.group(1)} 语言腿 {leg} 与页面语言 {lang} 不符")
                f = DIST / "og" / m.group(1)
                if not f.is_file():
                    errors.append(f"{rel}: og:image 文件缺失:{m.group(1)}(跑 tools/build_site_og.py)")
                else:
                    try:
                        w, h = png_size(f)
                        if (w, h) != (1200, 630):
                            errors.append(f"{rel}: og:image {m.group(1)} 尺寸 {w}x{h}(期望 1200x630)")
                    except (ValueError, RuntimeError) as exc:
                        errors.append(f"{rel}: {exc}")

    # ---- 4 hreflang 闭合 ----
    url_to_file: dict[str, Path] = {}
    for p, i in indexable.items():
        if i["canonical"]:
            url_to_file[i["canonical"].rstrip("/")] = p
    for p, i in sorted(indexable.items()):
        rel = p.relative_to(DIST).as_posix()
        langs = sorted(h[0] for h in i["hreflang"])
        if langs != ["en", "x-default", "zh-Hant"]:
            errors.append(f"{rel}: hreflang 集为 {langs}(期望 en/zh-Hant/x-default)")
            continue
        for lh, lurl in i["hreflang"]:
            target = url_to_file.get(lurl.rstrip("/"))
            if target is None:
                errors.append(f"{rel}: hreflang {lh} 指向不存在/未收录页:{lurl}")
                continue
            back = {h: u for h, u in indexable[target]["hreflang"]}
            mine = {h: u for h, u in i["hreflang"]}
            # 双向:对方在对应语言腿上必须指回本页(en↔zh-Hant 对称;x-default=en 侧)
            self_urls = {u.rstrip("/") for u in mine.values()}
            back_urls = {u.rstrip("/") for u in back.values()}
            if not self_urls <= back_urls:
                errors.append(f"{rel}: hreflang 不闭合——{lurl} 的 alternates {sorted(back_urls)} 未指回 {sorted(self_urls)}")

    # ---- 4b hreflang 语言映射(2026-11-28 review,Codex #3)----
    # 闭合只保证 A↔B 互指,不保证语言对位(en 页的 hreflang en 可以错指
    # zh-hant 腿照样闭合过检)。按「同名异语言腿文件」推导期望值:
    # en/x.html ↔ zh-hant/x.html 互为期望,x-default 恒等于 en 腿。
    # 首页产物是根级 en.html/zh-hant.html(无斜杠前缀),同样要查——
    # 只靠闭合检查抓不住首页语言腿互换(2026-11-28 双 review 轮 1:两页
    # startswith("en/") 均不命中被 continue,恰好是流量最高的盲区)。
    for p, i in sorted(indexable.items()):
        rel = p.relative_to(DIST).as_posix()
        if rel.startswith("en/"):
            alt_rel = "zh-hant/" + rel[len("en/"):]
        elif rel.startswith("zh-hant/"):
            alt_rel = "en/" + rel[len("zh-hant/"):]
        elif rel == "en.html":
            alt_rel = "zh-hant.html"
        elif rel == "zh-hant.html":
            alt_rel = "en.html"
        else:
            continue  # 无语言前缀的页(如根 index),映射无从推导
        sibling = DIST / alt_rel
        if sibling not in indexable:
            continue  # 无异语言腿(闭合检查已覆盖其指向合法性)
        own = (i["canonical"] or "").rstrip("/")
        sib = (indexable[sibling]["canonical"] or "").rstrip("/")
        if rel.startswith("en/") or rel == "en.html":
            want = {"en": own, "x-default": own, "zh-Hant": sib}
        else:
            want = {"en": sib, "x-default": sib, "zh-Hant": own}
        for lh, lurl in i["hreflang"]:
            if lh in want and lurl.rstrip("/") != want[lh]:
                errors.append(
                    f"{rel}: hreflang {lh} 语言映射错位:{lurl}(期望同内容 {lh} 腿 {want[lh]})")

    # ---- 7 sitemap ↔ dist 镜像 ----
    idx = DIST / "sitemap-index.xml"
    robots_txt = DIST / "robots.txt"
    llms = DIST / "llms.txt"
    llms_full = DIST / "llms-full.txt"
    f404 = DIST / "404.html"
    for f, what in ((idx, "sitemap-index.xml"), (robots_txt, "robots.txt"), (llms, "llms.txt"),
                    (llms_full, "llms-full.txt"), (f404, "404.html")):
        if not f.is_file():
            errors.append(f"dist 缺 {what}")
    if errors:
        die(errors)  # 以下检查依赖这些文件,先收口

    robots_body = robots_txt.read_text(encoding="utf-8")
    if f"Sitemap: {DOMAIN}/sitemap-index.xml" not in robots_body:
        errors.append("robots.txt 缺 Sitemap 行(指向 /sitemap-index.xml)")

    try:
        tree = ET.parse(idx)
    except ET.ParseError as exc:
        die([f"sitemap-index.xml 解析失败:{exc}"])
    shard_locs = [e.text for e in tree.getroot().findall(f"{SM_NS}sitemap/{SM_NS}loc") if e.text]
    sitemap_urls: set[str] = set()
    shard_alts: dict[str, dict[str, set[str]]] = {}
    for sloc in shard_locs:
        name = sloc.rsplit("/", 1)[-1]
        f = DIST / name
        if not f.is_file():
            errors.append(f"sitemap-index 引用的 {name} 不在 dist")
            continue
        try:
            st = ET.parse(f)
        except ET.ParseError as exc:
            errors.append(f"{name} 解析失败:{exc}")
            continue
        for url in st.getroot().findall(f"{SM_NS}url"):
            loc = url.find(f"{SM_NS}loc")
            if loc is None or not loc.text:
                errors.append(f"{name}: 有 <url> 无 <loc>")
                continue
            u = loc.text.rstrip("/")
            sitemap_urls.add(u)
            shard_alts.setdefault(u, {})
            for alt in url.findall(f"{XH_NS}link"):
                hl = alt.get("hreflang")
                if hl:
                    shard_alts[u][hl] = alt.get("href", "").rstrip("/")
    expect_urls = {i["canonical"].rstrip("/") for i in indexable.values()}
    for u in sorted(expect_urls - sitemap_urls):
        errors.append(f"indexable 页不在任何 sitemap shard:{u}")
    for u in sorted(sitemap_urls - expect_urls):
        errors.append(f"sitemap 收了不存在/noindex 的页:{u}")
    # shard 内 alternates 与页面 hreflang 一致
    for p, i in indexable.items():
        can = i["canonical"].rstrip("/")
        if can not in shard_alts:
            continue
        page_alts = {h: u.rstrip("/") for h, u in i["hreflang"]}
        if shard_alts[can] != page_alts:
            errors.append(f"{p.relative_to(DIST).as_posix()}: shard alternates 与页面 hreflang 不一致")

    # ---- 8 已并入上节(robots/llms/404 在位)----

    # ---- 16 llms.txt / llms-full.txt ↔ dist 可收录页(TASK-39.4)----
    errors.extend(llms_errors(indexable, (llms, llms_full)))

    # ---- 9 内链无 404 ----
    def resolve(url: str, page_rel: str = "") -> Path | None:
        """站内 URL → dist 文件(去 query/fragment;format:'file' 布局)。

        相对路径按引用页所在目录归一后解(2026-11-28 review,Codex #8——
        此前直接跳过 = 相对形态的内链 404 盲区);page_rel 为引用页的 dist
        相对 posix 路径,_redirects 等无页面上下文的调用留空则跳过。"""
        if url.startswith("#") or url.startswith(("mailto:", "tel:", "javascript:")):
            return None
        if url.startswith("//"):
            return None  # 协议相对外链(//host/…):startswith("/") 会误判站内,先排除
        if url.startswith("http"):
            if not url.startswith(DOMAIN):
                return None  # 外链
            url = url[len(DOMAIN):]
        if not url.startswith("/"):
            if not page_rel or url == "":
                return None
            joined = posixpath.normpath(posixpath.join(posixpath.dirname(page_rel), url))
            url = "/" + joined
        url = url.split("#")[0].split("?")[0]
        if url == "/" or url == "":
            return None  # 根路径由 _redirects 302 到 /en,不落文件
        clean = url.rstrip("/")
        for cand in (DIST / (clean.lstrip("/") + ".html"), DIST / (clean.lstrip("/") + "/index.html")):
            if cand.is_file():
                return cand
        return DIST / (clean.lstrip("/") + ".html")  # 返回期望路径供报错

    # 全部 dist 页都扫(含 noindex 示例页与 404.html)——404 页恰是用户踩到
    # 死链后的落点,它自己的链接腐烂同样不能无人把关(2026-11-28 双 review 轮 2)。
    for p, i in sorted(pages.items()):
        rel = p.relative_to(DIST).as_posix()
        for href in re.findall(r'<a[^>]+href="([^"]+)"', i["html"]):
            target = resolve(href, rel)
            if target is None:
                continue
            if not target.is_file():
                errors.append(f"{rel}: 内链 404:{href}")

    # ---- 13 孤页检查(TASK-22,S08 前必修;TASK-28 收紧 nofollow 来源)----
    # 每个 indexable 页 ≥1 条来自其他页面的站内入链;来源排除自身与 hreflang
    # 语言兄弟页(en/x.html ↔ zh-hant/x.html、根级 en.html ↔ zh-hant.html,
    # 4b 同款映射)——语言切换的互指不是发现途径。来源页取全部 dist 页,但
    # robots meta 含 nofollow 的页不算(TASK-28,2026-11-30:nofollow 的意思正是
    # 「不跟随本页出链」——kitchen-sink 组件演示页与 404 都是 noindex,nofollow,
    # 只靠它们撑着的入链爬虫根本不会走)。noindex 但不带 nofollow 的页,链接
    # 照样会被跟随,继续算入链(此前「noindex 页链接照样可被跟随」的说法
    # 只对不带 nofollow 的 noindex 成立)。
    def lang_sibling(p: Path) -> Path | None:
        rel = p.relative_to(DIST).as_posix()
        if rel.startswith("en/"):
            alt = DIST / ("zh-hant/" + rel[len("en/"):])
        elif rel.startswith("zh-hant/"):
            alt = DIST / ("en/" + rel[len("zh-hant/"):])
        elif rel == "en.html":
            alt = DIST / "zh-hant.html"
        elif rel == "zh-hant.html":
            alt = DIST / "en.html"
        else:
            return None
        return alt if alt in pages else None

    lang_sib: dict[Path, Path] = {}
    for p in indexable:
        sib = lang_sibling(p)
        if sib is not None:
            lang_sib[p] = sib

    inbound: dict[Path, int] = {p: 0 for p in indexable}
    for src in sorted(pages):
        if pages[src]["nofollow"]:
            continue  # nofollow 页的出链爬虫不会跟随,不算入链来源(TASK-28)
        src_rel = src.relative_to(DIST).as_posix()
        for href in re.findall(r'<a[^>]+href="([^"]+)"', pages[src]["html"]):
            target = resolve(href, src_rel)
            if target is None or target not in inbound:
                continue
            if src == target or lang_sib.get(target) == src:
                continue  # 自指与语言兄弟互指都不算发现途径
            inbound[target] += 1

    for p in sorted(indexable):
        if inbound[p] == 0:
            rel = p.relative_to(DIST).as_posix()
            sib = lang_sib.get(p)
            note = f"(唯一入链疑为语言兄弟页 {sib.relative_to(DIST).as_posix()},已排除)" if sib else ""
            errors.append(
                f"{rel}: 孤页——站内入链 0 条(排除自身与语言兄弟页{note};"
                "已发布页须有至少 1 条其他页面的 <a> 入链:补页头/页脚/矩阵/"
                "Library 等站内入口,或把该页改回 published: false 再关分区)")

    # ---- 10 pair 重定向目标存在(外链/带通配目标跳过)----
    redirs = DIST / "_redirects"
    if redirs.is_file():
        for line in redirs.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2 and parts[1].startswith("/"):
                # splat/占位目标(*/:param)与协议外链无法落到静态文件,跳过
                if ":" in parts[1] or "*" in parts[1]:
                    continue
                target = resolve(parts[1])
                if target is not None and not target.is_file():
                    errors.append(f"_redirects 目标不存在:{line}")

    # ---- 11/12 OG 枚举双源 + dist og 文件全积(2026-11-28 review A8/RT3)----
    site_ts = REPO / "site" / "src" / "data" / "site.ts"
    og_py = REPO / "tools" / "build_site_og.py"
    ts_m = re.search(r"OG_TYPES\s*=\s*\[([^\]]*)\]", site_ts.read_text(encoding="utf-8"))
    py_m = re.search(r"OG_PAGES[^=]*=\s*\{(.*?)\n\}", og_py.read_text(encoding="utf-8"), re.S)
    if not ts_m:
        die([f"{site_ts.relative_to(REPO)}: 解析不出 OG_TYPES(静态提取失配,检查写法)"])
    if not py_m:
        die([f"{og_py.relative_to(REPO)}: 解析不出 OG_PAGES(静态提取失配,检查写法)"])
    ts_types = set(re.findall(r"'([\w-]+)'", ts_m.group(1)))
    py_types = set(re.findall(r'^\s{4}"([\w-]+)":', py_m.group(1), re.M))
    if ts_types != py_types:
        errors.append(f"OG 枚举双源漂移:site.ts OG_TYPES {sorted(ts_types)} ≠ "
                      f"build_site_og.py OG_PAGES {sorted(py_types)}(两处必须同步改)")
    expect_og = {f"{t}-{l}.png" for t in (ts_types | py_types) for l in ("en", "zh-hant")}
    actual_og = {p.name for p in (DIST / "og").glob("*.png")} if (DIST / "og").is_dir() else set()
    for name in sorted(expect_og - actual_og):
        errors.append(f"dist/og 缺 {name}(跑 python3 tools/build_site_og.py)")
    for name in sorted(actual_og - expect_og):
        errors.append(f"dist/og 多出孤儿图 {name}(不在 OG_PAGES × 语言全积里)")

    if errors:
        die(errors)
    faq_anchors = sum(1 for i in indexable.values() for d in details_ids(i["live"]) if d)
    print(f"check_site_seo: PASS({len(indexable)} indexable 页 / {len(sitemap_urls)} sitemap URL / "
          f"{len(shard_locs)} shard / {len(indexable)} og:image 全 1200x630 / {faq_anchors} 条问答锚点)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
