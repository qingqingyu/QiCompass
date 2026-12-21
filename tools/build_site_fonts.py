#!/usr/bin/env python3
"""构建 KnowFate 官网 Web 字体子集(woff2)—— S01。

来源:
  中文:复用 iOS 已提交的 QiSongti-Regular.otf(SC)/ QiSongtiTC-Regular.otf(TC)
       (思源宋体子集,tools/build_songti_fonts.py 的产物),按站点实际用字二次子集,只读不改。
  英文标题:Newsreader(OFL 1.1),google/fonts commit 8b0a1d0f5983 下载留档于
       tools/site-fonts-src/(SHA256 校验,防输入漂移破坏确定性);instancer 钉 wght,
       **保留 opsz 轴**,浏览器 font-optical-sizing:auto 与设计稿(Google Fonts 可变版)表现一致。

输出(site/public/fonts/,全部进 git,构建机无需 Python 环境):
  knowfate-sc.woff2          family "QiSongti Web"    — en 页面 .zh 元素
  knowfate-tc-0.woff2        family "QiSongti Web TC" — zh-hant 页面(html lang="zh-Hant" 整页换用)
  knowfate-tc-1.woff2 …      同上,尾片(TASK-48,2026-12-21 起按 unicode-range 拆片)
  newsreader-400.woff2       family "Newsreader" 400(全站唯一 preload)
  newsreader-300.woff2       300
  newsreader-italic-300.woff2  italic 300

字表(中文,规格 S01 #4 + §6「按页面实际用字做子集」,按语言腿拆分):
  SC = en 页面产物扫描 CJK ∪ 品牌字 ∪ 天干点缀 ∪ 日期变字(节气名/干支,
       2026-11-28:产物只含构建当天的值,随日期变化的字从 calendar.json 整体收);
  TC = zh-hant 页面产物扫描 CJK(剥 HTML 注释;TASK-23,2026-11-30 改扫产物,
       此前扫源码会把中文注释/报错文案当"正文用字",每写一句带新汉字的注释
       字体校验就变红)+ zh-hant 页引用的 dist/_astro/*.js 的 CJK
       ∪ 术语表全部 CJK ∪ 日期变字 ∪ 品牌字(繁)。
  硬性要求字符缺失 → FAIL(错误显式传播;TC 腿沿用 build_songti_fonts 的 hant_subset 口径:
  Big5 外字符多为简体,由 SC 腿渲染,不算 TC 缺字)。

繁体腿分片(TASK-48,2026-12-21;决策与工具函数在 tools/tc_font_slices.py):
  TC 字集不变(上面那套硬性集合一个不少),只是切成多片、同一个 font-family、各带
  unicode-range。浏览器只下载页面上真的用 TC 渲染到的字所在的片——所以:
  第 0 片 = **实际渲染面**(点缀元素:品牌字 / 朱印 / 大写数字 / 日主字 / 五行字 / 竖排
            题签 / 干支表……按 dist 的 CSS + DOM 静态推出)∪ 保险集(品牌字 / 日期变字 /
            zh-hant 页脚本 CJK),唯一预载(BaseHead.astro),预算 ≤ TC_SLICE0_BUDGET_KB;
  尾片  = 其余字按码位顺序切块(每片 ≤ TC_TAIL_MAX_GLYPHS 个码位),按需加载,预算
          ≤ TC_TAIL_BUDGET_KB;unicode-range 精确列举本片码位(约 12KB 文本——曾试过声明成
          连续码位带以省体积,实测第 0 片下载期间 Blink 按区间把 17 片尾片全取走,否决)。
          正文用字 / 术语表几乎从不被 TC 渲染(正文走系统无衬线),留在尾片只为「页面每个字
          都落在字体码位里」的覆盖规则。
  之前整包 585KB 时每个繁中页都整包下载;实测渲染面并集只有三百来字(第 0 片约 85KB)。
  第 0 片的 @font-face 不带 unicode-range、尾片带:Chrome 对「首个 face 带 unicode-range」
  的 family 不把它当主字体,行高度量会改取字体栈里下一个 family 的(基线差十几像素);
  第 0 片本来就每页预载,不带 range 不多花字节,行高度量与拆片前逐像素相同
  (见 tools/tc_font_slices.py 模块说明)。

重建时额外写出:
  site/public/fonts/coverage.json(每个 woff2 的文件名、sha256、覆盖码位;繁体尾片另带片序号
    slice 与 unicode-range 文本,与生成的 CSS 同一份),--verify 校验清单与实际产物一致;纯标准库的
    tools/check_site_glyphs.py 消费同一清单,挂在构建链末尾拦截页面缺字(部署环境没有
    fontTools 也能跑),并核对 dist CSS 里的 @font-face 与清单逐码位一致。
  site/src/styles/tc-font-faces.generated.css(繁体各片的 @font-face,unicode-range 取自清单;
    Base.astro import,随主样式表加载;约 12KB 的 range 清单也在里面——试过三种不进主样式表
    的写法,Lighthouse 两个口径下都没有可测收益,见 Base.astro 注释与 TASK-48 实施记录)。
    生成物,勿手改:--verify 逐字节校验它与清单同步。

确定性:同输入 → byte-identical(构建时双跑比对 SHA256,不一致即 FAIL;码位排序后喂
subsetter,与 PYTHONHASHSEED 无关)。

用法(仓库根):
  python3 tools/build_site_fonts.py            # 构建并写入 site/public/fonts + 生成 CSS + 自检
  python3 tools/build_site_fonts.py --verify   # 只校验已提交产物(守护栏:动站点内容后必跑)
依赖:fontTools ≥ 4.39(instancer)+ brotli(woff2 压缩;2026-11-25 用户批准)。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tc_font_slices import (  # noqa: E402  纯标准库;check_site_glyphs.py 消费同一模块
    TC_FAMILY,
    format_unicode_range,
    is_tc_slice_filename,
    partition_tc,
    parse_unicode_range,
    tc_rendered_chars,
    tc_slice_index,
    tc_slice_name,
)

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "site"
DIST = SITE / "dist"
IOS_RESOURCES = REPO / "ios" / "QiCompass" / "QiCompass" / "Resources"
SC_SOURCE = IOS_RESOURCES / "QiSongti-Regular.otf"
TC_SOURCE = IOS_RESOURCES / "QiSongtiTC-Regular.otf"
NEWSREADER_DIR = REPO / "tools" / "site-fonts-src"
NEWSREADER_VAR = NEWSREADER_DIR / "Newsreader-var.ttf"
NEWSREADER_ITALIC_VAR = NEWSREADER_DIR / "Newsreader-Italic-var.ttf"
TERM_TRANSLATIONS = REPO / "backend" / "app" / "engine" / "term_translations.py"
TERMS_JSON = SITE / "src" / "data" / "terms.json"

FONTS_OUT = SITE / "public" / "fonts"
COVERAGE_JSON = FONTS_OUT / "coverage.json"
# 繁体各片 @font-face 的生成物(Base.astro import;--verify 校验与清单同步)
TC_FACES_CSS = SITE / "src" / "styles" / "tc-font-faces.generated.css"

FAMILY_SC = "QiSongti Web"
FAMILY_TC = TC_FAMILY
FAMILY_NR = "Newsreader"

SC_FILE = "knowfate-sc.woff2"
LEGACY_TC_FILE = "knowfate-tc.woff2"   # TASK-48 之前的整包文件名(构建模式见到即清掉)

# 渲染层可能用到的中文标点/符号(区间外逐个补;Web 版比 iOS 精简)
WEB_SYMBOLS = "·—–…‘’“”‹›«»※「」『』《》〈〉〇°×÷±↑↓←→"

# Newsreader 源 SHA256(与 tools/site-fonts-src/README.md 一致;换源须两处同改)
NEWSREADER_SHA256 = {
    NEWSREADER_VAR.name: "8a08d13f8a6c0d51be379a60af84f945f65369a67e509ee3c3bdcc421254d7c1",
    NEWSREADER_ITALIC_VAR.name: "796668611f80b64d5adf182fde3b6f29ed83b4e7cbec7b96937e84ac01364792",
}

# Newsreader 实例:(输出文件名, 源文件, wght, style);style 用 OS/2 nameID 2 惯例写法
NEWSREADER_INSTANCES = [
    ("newsreader-400.woff2", NEWSREADER_VAR, 400, "Regular"),
    ("newsreader-300.woff2", NEWSREADER_VAR, 300, "Regular"),
    ("newsreader-italic-300.woff2", NEWSREADER_ITALIC_VAR, 300, "Italic"),
]

# Newsreader Latin 子集:ASCII + Latin-1 Supplement + 常用排版标点
NR_UNICODES = (
    set(range(0x20, 0x7F))
    | set(range(0xA0, 0x100))
    | {0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2039, 0x203A, 0x2022, 0x00D7, 0x00F7}
)

BIG5_ONLY_NOTE = "(Big5 外字符由 SC 腿渲染,不计 TC 硬性要求)"


def is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x3000 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0xFF00 <= cp <= 0xFFEF
        or ch in WEB_SYMBOLS
    )


def codec_chars(codec: str, hi_range, lo_range) -> set[str]:
    chars: set[str] = set()
    for hi in hi_range:
        for lo in lo_range:
            if lo == 0x7F:
                continue
            try:
                chars.add(bytes([hi, lo]).decode(codec))
            except UnicodeDecodeError:
                pass
    return chars


def big5_chars() -> set[str]:
    # 与 build_songti_fonts.py 同口径:lead 0xA1-0xF9 全扫
    return codec_chars("big5", range(0xA1, 0xFA), range(0x40, 0xFF))


def collect_pages() -> tuple[list[tuple[str, Path]], set[Path]]:
    """繁中 / en 页面产物清单 [(语言腿, 路径)] + 繁中页引用的 dist/_astro/*.js。

    产物两种布局都要扫:dist/<lang>/**.html 与顶层 dist/<lang>.html
    (首页是 en.html 文件而非 en/index.html——2026-11-28 实测漏扫首页,
    品牌字兜底巧合盖住,不靠巧合)。dist 不存在 → RuntimeError:两条腿都按构建产物
    取字,不静默回落源码扫描。"""
    if not DIST.is_dir():
        raise RuntimeError(
            f"site/dist 不存在:{DIST}。两条腿都按构建产物取字"
            f"(SC 2026-11-28 / TC 2026-11-30),先 `cd site && npm run build` "
            f"再跑本脚本(--verify 同样要求)——不静默回落源码扫描,那正是"
            f"要消灭的口径。")
    pages: list[tuple[str, Path]] = []
    for sub in ("en", "zh-hant"):
        base = DIST / sub
        if base.is_dir():
            pages += [(sub, p) for p in sorted(base.rglob("*.html"))]
        top = DIST / f"{sub}.html"
        if top.is_file():
            pages.append((sub, top))
    zh_scripts: set[Path] = set()
    for sub, path in pages:
        if sub != "zh-hant":
            continue
        text = path.read_text(encoding="utf-8")
        for src in re.findall(r'src="(/_astro/[^"]+\.js)"', text):
            zh_scripts.add(DIST / src.lstrip("/"))
    return pages, zh_scripts


def scan_site_chars() -> tuple[set[str], set[str]]:
    """扫描构建产物,按语言腿拆分(规格 §6:Web 端按页面实际用字做子集)。

    两条腿都按产物取字:SC 腿 2026-11-28 改,T C 腿 2026-11-30(TASK-23)改。
    扫源码时中文注释/报错文案会被当"正文用字"收进字体——SC 曾实显 113 字
    vs 收 795 字(en 访客白背 ~100KB);TC 则每写一句带新汉字的注释,
    --verify 就变红(2026-11-30 第三次在全 main 上不通过,根因即此)。
    产物是渲染面的真值。

    返回 (sc_chars, tc_chars):
      sc_chars = en 页面产物 CJK;zh-hant 页 Big5 外字符也由 SC 腿兜底渲染
                 (hant_subset 同口径);
      tc_chars = zh-hant 页面产物 CJK(HTML 注释两条腿都剥——属性值与内联
                 数据会被前端脚本渲染,不能只取可见文本,但注释不是渲染面)
                 + zh-hant 页引用的 dist/_astro/*.js 的 CJK(构建后脚本已
                 压缩不含注释;客户端脚本会往页面写中文,html 字面量只是
                 其中一部分)。
    """
    pages, zh_scripts = collect_pages()
    sc: set[str] = set()
    tc: set[str] = set()
    big5 = big5_chars() | set(WEB_SYMBOLS)
    for sub, path in pages:
        text = path.read_text(encoding="utf-8")
        # HTML 注释两条腿都剥(Astro 会把模板注释原样渲进产物,但注释不是
        # 渲染面——TASK-23 实测:含新汉字的模板注释会经 SC 腿漏进字体集)
        stripped = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        chars = {ch for ch in stripped if is_cjk(ch)}
        if sub == "en":
            sc |= chars
        else:
            sc |= {ch for ch in chars if ch not in big5}
            tc |= chars
    for js in sorted(zh_scripts):
        if not js.is_file():
            raise RuntimeError(f"产物脚本缺失:{js}(dist html 引用与实际文件不一致)")
        tc |= {ch for ch in js.read_text(encoding="utf-8") if is_cjk(ch)}
    return sc, tc


def en_rendered_term_chars() -> set[str]:
    """en 页实际渲染的 terms.json 派生 CJK —— 十天干 zhHant(Footer 共享组件
    的 zh-l 点缀,terms 数据只进 TC 腿后这是唯一落在 en 页上的术语字面)。
    2026-11-27 复核:terms.json 改道只进 TC 后,丁/辛曾实际缺字(其余 8 干靠
    别的共享文件巧合覆盖)——SC 硬性集合必须显式收录,不靠巧合。
    后续共享组件若在 en 页渲染更多 terms 派生 CJK(如五行字),须同步扩这里;
    读取/解析失败直接抛(错误显式传播,不静默降级)。"""
    data = json.loads(TERMS_JSON.read_text(encoding="utf-8"))
    chars: set[str] = set()
    for entry in data["groups"]["heavenlyStems"].values():
        # 严格取键:导出条目缺 zhHant 直接 KeyError 炸出,不静默空集
        chars |= {ch for ch in entry["zhHant"] if is_cjk(ch)}
    return chars


CALENDAR_JSON = SITE / "src" / "data" / "calendar.json"
SOLAR_TERM_COUNT = 24  # 二十四节气
GANZHI_CHAR_COUNT = 22  # 十天干 + 十二地支(干支组合的字元全集)


def date_varying_chars() -> set[str]:
    """首页「今日」条随日期变化的 CJK —— 年/月/日三柱干支 + 当前/下一节气名。

    两条腿都按构建产物取字,而产物只含**构建当天**的值:2026-11-28 外评发现
    24 个节气名缺 20 个字(12-21「冬至」会掉系统字体),每天重建也抓不到
    (重建只换页面不换字体,verify 也只看当天)。修法与 en_rendered_term_chars
    同思路:从 calendar.json(后端引擎导出的确定性数据)整体收全部可能值。
    TC 腿改扫产物后(TASK-23,2026-11-30)同样只含当天值,calendar.json
    一并整体收进 TC 硬性集合。
    断言节气 24 个 / 干支字 22 个——导出窗缩短导致覆盖不全时 FAIL,
    不静默产出缺字字体(错误显式传播)。"""
    data = json.loads(CALENDAR_JSON.read_text(encoding="utf-8"))
    days = data["days"] if isinstance(data, dict) else data
    if not days:
        raise RuntimeError(f"{CALENDAR_JSON} 无任何日条目,en 首页「今日」条将渲染空")
    jieqi = {d["jieqi"] for d in days} | {d["nextJieqi"] for d in days}
    jieqi.discard(None)
    if len(jieqi) != SOLAR_TERM_COUNT:
        raise RuntimeError(
            f"{CALENDAR_JSON} 只覆盖 {len(jieqi)} 个节气(期望 {SOLAR_TERM_COUNT}),"
            f"导出窗须含完整一年;缺:{sorted(jieqi)}")
    ganzhi: set[str] = set()
    for d in days:
        for k in ("y", "m", "d"):
            for ch in d[k]:
                if is_cjk(ch):
                    ganzhi.add(ch)
    if len(ganzhi) != GANZHI_CHAR_COUNT:
        raise RuntimeError(
            f"{CALENDAR_JSON} 干支字只出现 {len(ganzhi)} 个(期望 {GANZHI_CHAR_COUNT} = "
            f"十干+十二支),导出窗须 ≥60 天;缺字集合见:'{''.join(sorted(ganzhi))}'")
    chars = set("".join(jieqi)) | ganzhi
    return {ch for ch in chars if is_cjk(ch)}


def scan_hard_chars(sc_chars: set[str], tc_chars: set[str]) -> tuple[set[str], set[str]]:
    """返回 (SC 硬性要求, TC 硬性要求)。

    SC = en 页实际用字 ∪ en 页渲染的天干点缀 ∪ 日期变字(节气/干支)∪ 品牌字(简体);
    TC = zh-hant 页实际用字(TASK-23 起按产物)∪ 术语表全部 CJK(术语单一事实源,
    为后续内容批次预备——页面未显示的术语字也须备好)∪ 日期变字 ∪ 品牌字(繁体)。
    术语表不整体进 SC:简中站「以后再做」,SC 在站内只服务 en 页点缀,
    全量术语字表曾把 SC 撑到 1179 字形(304KB),en 页为此背 300KB + 364ms 的
    一次性 CFF 应用开销(S01 trace 实测),与规格 §6「按页面实际用字做子集」冲突;
    但 en 页**确实渲染**的天干 zh-l 点缀必须收录(en_rendered_term_chars)。
    """
    term = {ch for ch in TERM_TRANSLATIONS.read_text(encoding="utf-8") if is_cjk(ch)}
    brand = set("观觀命")
    # OG 分享图用字(tools/build_site_og.py 的 OG 表是单一事实源,这里导入消费):
    # 图上是 PNG 渲染,不进 dist 扫描,必须在硬性集合显式收,否则掉系统字体
    from build_site_og import og_image_chars
    og_sc, og_tc = og_image_chars()
    # 日期变字(节气名/干支)进两条腿的硬性集合:产物只含构建当天的值,
    # TC 腿改扫产物后(TASK-23,2026-11-30)同样如此,calendar.json 整体收
    date_chars = date_varying_chars()
    return (sc_chars | brand | en_rendered_term_chars() | date_chars | og_sc,
            tc_chars | term | brand | date_chars | og_tc)


# ---------------------------------------------------------------- 繁体腿分片(TASK-48)

# 尾片每片码位上限:实测本字体 100 码位 ≈ 25–45KB(每字 0.2–0.45KB,文件头约 1.6KB),
# 尾片只在页面上真的用 TC 渲染到其中的字时才下载;取 100 是「片数不过多」与
# 「万一漏判一个字,不要连带拖下太多」的折中(见 TASK-48 实施记录)。
TC_TAIL_MAX_GLYPHS = 100
# 体积预算,verify() 超过只打警告、不 FAIL(验收允许,须在交付报告写实测值和原因)。
# TASK-48(2026-12-21)起按片计:第 0 片是繁中页唯一预载的 TC 片;尾片按需;简体腿
# 单文件同第 0 片预算。(此前整包预算 400 → 600KB 是 TASK-38.13 放宽的,拆片后取消。)
TC_SLICE0_BUDGET_KB = 120
TC_TAIL_BUDGET_KB = 100
SC_BUDGET_KB = 120


SHICHEN_DIAL = SITE / "src" / "components" / "ShichenDial.astro"
_SHICHEN_ANIMAL_RE = re.compile(r'an:\s*tc\s*\?\s*"([^"]+)"')
SHICHEN_COUNT = 12  # 十二时辰


def shichen_animal_chars() -> set[str]:
    """十二时辰表盘的生肖字(鼠牛虎兔龍蛇馬羊猴雞狗豬)。ShichenDial.astro 的脚本按访客时钟
    把「支時 · 时段 · 生肖」写进 .dial-cap b(TC 字体)——静态产物里只有构建时那一个默认值,
    按时段变的字从组件源取(单一来源 = 组件里的 an 表;条目数不是 12 = 模板改了,FAIL,
    不静默少收——少收的字在对应时段会去拉尾片)。"""
    found = _SHICHEN_ANIMAL_RE.findall(SHICHEN_DIAL.read_text(encoding="utf-8"))
    if len(found) != SHICHEN_COUNT:
        raise RuntimeError(f"{SHICHEN_DIAL.relative_to(REPO)} 里 an: tc ? \"…\" 条目有 {len(found)} 个"
                           f"(期望 {SHICHEN_COUNT})——模板改了?同步更新 shichen_animal_chars")
    return set("".join(found))


def tc_slice0_codepoints(hard_tc: set[str]) -> tuple[set[int], dict]:
    """第 0 片码位 = TC 实际渲染面 ∪ 保险集,限定在 TC 字体字集(Big5 ∪ 符号)内。

    渲染面由 tools/tc_font_slices.tc_rendered_chars 按 dist 的 CSS + DOM 静态推出(点缀
    元素 + 客户端脚本渲染的文字 + CSS content);保险集 = 品牌字 ∪ 日期变字(今日条的值
    随访客日期变,产物只含构建当天的)∪ 十二时辰生肖字(随时段变)∪ zh-hant 页引用脚本的 CJK。
    渲染面里 Big5 外的字(简体字等)不在 TC 字体里、历来由 SC 腿 / 系统字体渲染,照旧
    不收;非 CJK 字符(拉丁 / 数字)TC 字体本来就没有,记录个数供排查。
    返回 (码位集合, 统计信息)。"""
    pages, zh_scripts = collect_pages()
    rendered, info = tc_rendered_chars(DIST, [p for sub, p in pages if sub == "zh-hant"])
    surface: set[str] = (set(rendered) | set("观觀命") | date_varying_chars()
                         | shichen_animal_chars())
    for js in sorted(zh_scripts):
        surface |= {ch for ch in js.read_text(encoding="utf-8") if is_cjk(ch)}
    allowed = hant_subset(hard_tc)
    kept = {ch for ch in surface if ch in allowed}
    outside_big5 = {ch for ch in surface if is_cjk(ch) and ch not in allowed}
    non_cjk = {ch for ch in surface if not is_cjk(ch) and not ch.isspace()}
    info = dict(
        info,
        rendered=len(rendered),
        kept=len(kept),
        outside_big5="".join(sorted(outside_big5)),
        non_cjk="".join(sorted(non_cjk)),
    )
    return {ord(ch) for ch in kept}, info


def rename_family(font: TTFont, family: str, style: str) -> None:
    """与 build_songti_fonts.py 同口径:nameID 1/2/3/4/6 对全部语言记录覆写,删 16/17 残留。"""
    ps = f"{family.replace(' ', '')}-{style}"
    override = {1: family, 2: style, 3: f"{ps};KnowFate", 4: f"{family} {style}", 6: ps}
    for record in list(font["name"].names):
        if record.nameID in override:
            record.string = override[record.nameID]
    font["name"].names = [r for r in font["name"].names if r.nameID not in (16, 17)]


def subset_unicodes(source: Path, out: Path, unicodes: set[int], family: str, style: str) -> None:
    opts = subset.Options()
    opts.name_IDs = list(range(0, 32))
    opts.name_languages = ["*"]
    opts.glyph_names = False
    opts.recalc_bounds = True
    opts.layout_features = ["*"]  # 保留 vert/vrt2(竖排题签)
    font = subset.load_font(str(source), opts)
    subsetter = subset.Subsetter(options=opts)
    # sorted:populate 的码位集合若按 set 迭代序喂入,子集的 glyph 闭包顺序
    # 随 PYTHONHASHSEED 漂移 → 同输入跨进程字节不同(TASK-23 实测 knowfate-tc
    # 两种 hash seed 两种产物;进程内双跑检查抓不到——同进程同 seed)。
    # 排序后喂列表,字节与 hash seed 无关。
    subsetter.populate(unicodes=sorted(unicodes))
    subsetter.subset(font)
    # cmap 收回到请求的码位(TASK-48):subsetter 做 GSUB/GPOS 闭包时会把成对的字(如
    # 全角括号「(」「)」的另一半、竖排替换形)一起带进来,并给它们保留 cmap 条目——整包
    # 时代无害,拆片后两片的 cmap 就重叠了(实测尾片 16 / 17 都带 U+FF08-FF09)。字形留在
    # 文件里(闭包要它),只删掉没请求的码位映射:这样每片的 cmap 恰等于分片给它的码位,
    # 片间不相交,unicode-range 与 cmap 可以逐码位画等号。
    for table in font["cmap"].tables:
        if hasattr(table, "cmap"):
            table.cmap = {cp: g for cp, g in table.cmap.items() if cp in unicodes}
    rename_family(font, family, style)
    font.flavor = "woff2"
    font.save(str(out))


def _newsreader_from_instance(font: TTFont, out: Path, style: str) -> None:
    """Newsreader 走独立子集流程:实例化后的可变字体(opsz 轴保留)直接 subset+rename+save,
    不能复用 subset_unicodes(它会从源文件重读、丢掉 instancer 结果)。"""
    opts = subset.Options()
    opts.name_IDs = list(range(0, 32))
    opts.name_languages = ["*"]
    opts.glyph_names = False
    opts.recalc_bounds = True
    opts.layout_features = ["*"]
    subsetter = subset.Subsetter(options=opts)
    subsetter.populate(unicodes=sorted(NR_UNICODES))  # sorted:同 subset_unicodes 的 hash seed 漂移修复
    subsetter.subset(font)
    rename_family(font, FAMILY_NR, style)
    font.flavor = "woff2"
    font.save(str(out))


def hant_subset(chars: set[str]) -> set[str]:
    """TC 腿硬性要求 = 硬字符 ∩ (Big5 ∪ 符号);口径与 build_songti_fonts.py 一致。"""
    allowed = big5_chars() | set(WEB_SYMBOLS)
    return {ch for ch in chars if ch in allowed}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tc_partition(hard_tc: set[str]) -> tuple[list[set[int]], dict]:
    """TC 全集 → [第 0 片码位, 尾片…](partition_tc 的包装)。"""
    slice0, info = tc_slice0_codepoints(hard_tc)
    tc_all = {ord(ch) for ch in hant_subset(hard_tc)}
    return partition_tc(tc_all, slice0, TC_TAIL_MAX_GLYPHS), info


def build_all(hard_sc: set[str], tc_parts: list[set[int]]) -> list[Path]:
    FONTS_OUT.mkdir(parents=True, exist_ok=True)

    # 中文:从 iOS 已子集的 QiSongti 再按字表二次子集;繁体腿逐片
    zh_jobs = [(SC_SOURCE, FONTS_OUT / SC_FILE, FAMILY_SC, {ord(c) for c in hard_sc})]
    zh_jobs += [
        (TC_SOURCE, FONTS_OUT / tc_slice_name(i), FAMILY_TC, codepoints)
        for i, codepoints in enumerate(tc_parts)
    ]

    def build_once(target_dir: Path) -> list[Path]:
        made: list[Path] = []
        for source, out, family, unicodes in zh_jobs:
            dest = target_dir / out.name
            subset_unicodes(source, dest, unicodes, family, "Regular")
            made.append(dest)
        for name, src, wght, style in NEWSREADER_INSTANCES:
            # recalcTimestamp=False:TTFont 默认保存时刷新 head.modified(当前时间),
            # 是 instancer 路径非确定性的来源;中文路径走 subset.load_font 无此问题。
            font = TTFont(str(src), recalcTimestamp=False)
            instancer.instantiateVariableFont(font, {"wght": wght}, inplace=True)
            dest = target_dir / name
            _newsreader_from_instance(font, dest, style)
            made.append(dest)
        return made

    # 确定性自检:全部产物双跑比对字节;不一致 → FAIL(不静默写入)
    outputs: list[Path] = []
    with tempfile.TemporaryDirectory() as td:
        run1, run2 = Path(td) / "run1", Path(td) / "run2"
        run1.mkdir()
        run2.mkdir()
        made1 = build_once(run1)
        made2 = build_once(run2)
        for a, b in zip(made1, made2):
            if sha256(a) != sha256(b):
                raise RuntimeError(f"字体构建非确定性:{a.name} 两次产出字节不同")
        remove_stale_tc_outputs({f.name for f in made1})
        for f in made1:
            dest = FONTS_OUT / f.name
            dest.write_bytes(f.read_bytes())
            outputs.append(dest)
    return outputs


def remove_stale_tc_outputs(keep: set[str]) -> None:
    """清掉不在本次分片里的繁体产物:TASK-48 之前的整包 knowfate-tc.woff2,与片数变少后
    多出来的尾片。留着会被 coverage.json 的文件集合镜像核对报「清单多出 / 缺登记」,
    生成器自己收口,不靠人记得删。只认这两种文件名,别的文件不碰。"""
    stale = [FONTS_OUT / LEGACY_TC_FILE]
    stale += [p for p in sorted(FONTS_OUT.glob("knowfate-tc-*.woff2")) if p.name not in keep]
    for p in stale:
        if p.exists():
            p.unlink()
            print(f"已删除过期繁体产物:{p.relative_to(REPO)}")


def coverage_entries(outputs: list[Path]) -> list[dict]:
    """每个 woff2 一条:文件名、sha256、覆盖码位(升序,取自实际 cmap);繁体尾片另带片序号
    与 unicode-range 文本(精确列举,与生成的 @font-face CSS 同一份;第 0 片只带片序号、
    不带 range)。顺序 = 产出顺序(简体 → 繁体第 0 片起 → Newsreader),固定不排序,清单
    byte-identical。"""
    entries = []
    for out in outputs:
        cmap = TTFont(str(out)).getBestCmap()
        codepoints = sorted(cmap.keys())
        entry = {"file": out.name, "sha256": sha256(out), "codepoints": codepoints}
        index = tc_slice_index(out.name)
        if index == 0:
            entry["slice"] = 0   # 主字体面:不带 unicode-range(见模块说明)
        elif index is not None:
            entry["slice"] = index
            entry["unicodeRange"] = format_unicode_range(codepoints)  # 精确列举,= codepoints
        entries.append(entry)
    return entries


def write_coverage(outputs: list[Path]) -> Path:
    """写出 coverage.json(TASK-23,2026-11-30):每个 woff2 的文件名、sha256、
    覆盖码位(升序),繁体片另有 slice / unicodeRange(TASK-48)。字体产物 byte-identical
    ⇒ 清单 byte-identical(键序与列表序都固定)。消费方:--verify(防清单过期)、纯标准库的
    tools/check_site_glyphs.py(构建链缺字检查——部署环境没有 fontTools,靠这份清单拿到
    码位集,不直接读字体)与 tools/build_site_og.py(OG 渲染按片取字形)。"""
    COVERAGE_JSON.write_text(json.dumps({"fonts": coverage_entries(outputs)}, indent=2) + "\n",
                             encoding="utf-8")
    return COVERAGE_JSON


TC_FACES_CSS_HEADER = """/* 本文件由 tools/build_site_fonts.py 生成——勿手改(--verify 逐字节校验它与
   site/public/fonts/coverage.json 同步;要改就重跑字体构建)。
   繁体腿按 unicode-range 拆片(TASK-48):同一个 font-family,浏览器只下载页面上真的用
   "QiSongti Web TC" 渲染到的字所在的片;繁中页只预载第 0 片(BaseHead.astro),其余按需。
   第 0 片 = 实际渲染面(点缀元素)+ 保险集,不带 unicode-range(它是 family 的主字体,
   Chrome 对首面带 range 的 family 会改用下一个 family 的行高度量);尾片带 range、精确列举
   本片码位(连续码位带会让浏览器在第 0 片下载期间把所有尾片都取走,实测否决)。
   分片规则与渲染面分析见 tools/tc_font_slices.py。 */
"""


def _tc_face_rule(entry: dict) -> str:
    lines = [
        "@font-face {\n",
        f'  font-family: "{FAMILY_TC}";\n',
        f'  src: url("/fonts/{entry["file"]}") format("woff2");\n',
        "  font-weight: 400;\n",
        "  font-style: normal;\n",
        "  font-display: swap;\n",
    ]
    if entry["slice"] != 0:
        lines.append(f'  unicode-range: {entry["unicodeRange"]};\n')
    lines.append("}\n")
    return "".join(lines)


def render_tc_faces_css(entries: list[dict]) -> str:
    """繁体各片的 @font-face(属性顺序同 global.css 里的简体腿 / Newsreader):
    第 0 片不带 unicode-range(主字体面),尾片带。"""
    slices = sorted((e for e in entries if tc_slice_index(e["file"]) is not None),
                    key=lambda e: e["slice"])
    if not slices:
        raise ValueError("coverage.json 里没有任何繁体片(knowfate-tc-*.woff2),生成不了 @font-face")
    return TC_FACES_CSS_HEADER + "".join(_tc_face_rule(e) for e in slices)


def write_tc_faces_css(outputs: list[Path]) -> Path:
    """写出 site/src/styles/tc-font-faces.generated.css(与 coverage.json 同一次构建、同一份
    cmap → 天然同步;--verify 再逐字节核一遍,防只提交了一半)。"""
    TC_FACES_CSS.parent.mkdir(parents=True, exist_ok=True)
    TC_FACES_CSS.write_text(render_tc_faces_css(coverage_entries(outputs)), encoding="utf-8")
    return TC_FACES_CSS


def load_coverage() -> tuple[dict | None, list[str]]:
    """读并粗验 coverage.json:返回 (解析后的对象或 None, 问题清单)。"""
    if not COVERAGE_JSON.exists():
        return None, [f"coverage.json 不存在:{COVERAGE_JSON}(跑构建模式生成;"
                      f"check_site_glyphs.py 依赖它,清单缺失不静默跳过)"]
    try:
        cov = json.loads(COVERAGE_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return None, [f"coverage.json 解析失败:{e}"]
    fonts = cov.get("fonts") if isinstance(cov, dict) else None
    if not isinstance(fonts, list) or not fonts:
        return None, ["coverage.json 结构不符:须为 {\"fonts\": [{file, sha256, codepoints}, …]}(至少一个字体)"]
    problems: list[str] = []
    for e in fonts:
        if not (isinstance(e, dict) and isinstance(e.get("file"), str)):
            problems.append(f"coverage.json 条目结构不符:{e!r}")
    return cov, problems


def coverage_problems() -> list[str]:
    """--verify 的清单核对:coverage.json 存在、结构合法、与实际 woff2 一致
    (文件集合互为镜像 + 每个文件 sha256 相符 + 码位集与 cmap 相符 + 繁体片的
    slice / unicodeRange 结构与码位一致),且生成的 @font-face CSS 与清单同步。"""
    cov, problems = load_coverage()
    if cov is None:
        return problems
    fonts = [e for e in cov["fonts"] if isinstance(e, dict)]
    actual = {p.name: p for p in sorted(FONTS_OUT.glob("*.woff2"))}
    listed: dict[str, dict] = {}
    for e in fonts:
        if isinstance(e.get("file"), str):
            listed[e["file"]] = e
    for name in sorted(set(actual) - set(listed)):
        problems.append(f"coverage.json 缺 {name} 的登记(字体重建后清单未更新)")
    for name in sorted(set(listed) - set(actual)):
        problems.append(f"coverage.json 多出 {name}(产物已不在,清单过期)")
    for name, entry in sorted(listed.items()):
        f = actual.get(name)
        if f is None:
            continue  # 文件缺失已在上面报
        digest = entry.get("sha256")
        codepoints = entry.get("codepoints")
        if not isinstance(digest, str) or not isinstance(codepoints, list) \
                or not all(isinstance(c, int) for c in codepoints):
            problems.append(f"coverage.json:{name} 条目结构不符(sha256 须字符串,codepoints 须整数码位列表)")
            continue
        if digest != sha256(f):
            problems.append(f"coverage.json:{name} sha256 与实际文件不符(字体重建后清单未更新)")
            continue
        if sorted(TTFont(str(f)).getBestCmap().keys()) != codepoints:
            problems.append(f"coverage.json:{name} 码位集与实际 cmap 不符(清单过期)")
            continue
        index = tc_slice_index(name)
        if index is not None:
            problems += tc_slice_entry_problems(name, entry, set(codepoints))
        elif "slice" in entry or "unicodeRange" in entry:
            problems.append(f"coverage.json:{name} 不是繁体片却带 slice / unicodeRange 字段")
    if not problems:
        problems += tc_faces_css_problems(fonts)
    return problems


def tc_slice_entry_problems(name: str, entry: dict, codepoints: set[int]) -> list[str]:
    """繁体片条目:slice 须为非负整数;第 0 片不得带 unicodeRange(主字体面,不带 range),
    尾片的 unicodeRange 须能解析且与码位集相等(精确列举)。"""
    problems: list[str] = []
    index = entry.get("slice")
    rng = entry.get("unicodeRange")
    if not isinstance(index, int) or isinstance(index, bool) or index < 0:
        problems.append(f"coverage.json:{name} 的 slice 须为非负整数(实际 {index!r})")
        return problems
    if index == 0:
        if rng is not None:
            problems.append(f"coverage.json:{name} 是第 0 片却带 unicodeRange"
                            "(第 0 片是 family 的主字体面,不得带 range——否则行高度量变)")
        return problems
    if not isinstance(rng, str):
        problems.append(f"coverage.json:{name} 缺 unicodeRange 字符串")
        return problems
    try:
        parsed = parse_unicode_range(rng)
    except ValueError as e:
        return problems + [f"coverage.json:{name} 的 unicodeRange 解析失败:{e}"]
    if parsed != codepoints:
        problems.append(f"coverage.json:{name} 的 unicodeRange 与 codepoints 不一致"
                        f"(多 {len(parsed - codepoints)} / 少 {len(codepoints - parsed)} 个码位)")
    return problems


def tc_faces_css_problems(fonts: list[dict]) -> list[str]:
    """生成的 @font-face CSS 须与清单同步(按清单重新渲染,逐字节比对)。"""
    if not TC_FACES_CSS.exists():
        return [f"{TC_FACES_CSS.relative_to(REPO)} 不存在:跑构建模式生成(Base.astro import 它)"]
    try:
        expected = render_tc_faces_css(fonts)
    except ValueError as e:
        return [f"{TC_FACES_CSS.relative_to(REPO)} 无法按清单生成:{e}"]
    if TC_FACES_CSS.read_text(encoding="utf-8") != expected:
        return [f"{TC_FACES_CSS.relative_to(REPO)} 与 coverage.json 不同步(字体重建后没写回,"
                f"或被手改)——跑 python3 tools/build_site_fonts.py 重新生成"]
    return []


def font_budget_kb(name: str) -> int | None:
    """按片预算(TASK-48):繁体第 0 片 120KB、尾片 100KB、简体腿 120KB;其它字体不设。"""
    index = tc_slice_index(name)
    if index == 0:
        return TC_SLICE0_BUDGET_KB
    if index is not None:
        return TC_TAIL_BUDGET_KB
    if name == SC_FILE:
        return SC_BUDGET_KB
    return None


def verify(hard_sc: set[str], hard_tc: set[str], expected_slice0: set[int] | None = None) -> list[str]:
    problems: list[str] = []

    def check_names(font: TTFont, family: str, style: str, label: str) -> None:
        families = {r.toUnicode() for r in font["name"].names if r.nameID == 1}
        styles = {r.toUnicode() for r in font["name"].names if r.nameID == 2}
        if families != {family}:
            problems.append(f"{label}: nameID 1 = {families},应为 {{'{family}'}}")
        if styles != {style}:
            problems.append(f"{label}: nameID 2 = {styles},应为 {{'{style}'}}")

    def check_font(out: Path, family: str, style: str, need: set[str], label: str) -> None:
        if not out.exists():
            problems.append(f"{label}: 产物不存在 {out}(先跑构建模式)")
            return
        font = TTFont(str(out))
        cmap = font.getBestCmap()
        check_names(font, family, style, label)
        missing = sorted(ch for ch in need if ord(ch) not in cmap)
        if missing:
            problems.append(f"{label}: 硬性字符缺失 {len(missing)} 个: {''.join(missing[:50])}")
        kb = out.stat().st_size / 1024
        print(f"{label}: {font['maxp'].numGlyphs} glyphs, {kb:.1f} KB, "
              f"覆盖硬性字符 {len(need) - len(missing)}/{len(need)}")

    check_font(FONTS_OUT / SC_FILE, FAMILY_SC, "Regular", hard_sc, "SC(knowfate-sc)")
    problems += check_tc_slices(hard_tc, expected_slice0)
    nr_need = {chr(c) for c in NR_UNICODES}
    check_font(FONTS_OUT / "newsreader-400.woff2", FAMILY_NR, "Regular", nr_need, "Newsreader 400")
    check_font(FONTS_OUT / "newsreader-300.woff2", FAMILY_NR, "Regular", nr_need, "Newsreader 300")
    check_font(FONTS_OUT / "newsreader-italic-300.woff2", FAMILY_NR, "Italic", nr_need, "Newsreader italic 300")

    for out in sorted(FONTS_OUT.glob("*.woff2")):
        budget = font_budget_kb(out.name)
        if budget is None:
            continue
        kb = out.stat().st_size / 1024
        if kb > budget:
            label = f"繁体第 0 片" if tc_slice_index(out.name) == 0 else (
                f"繁体尾片" if tc_slice_index(out.name) is not None else "简体腿")
            print(f"⚠ {out.name}({label}){kb:.1f} KB 超过 {budget}KB 预算(验收允许,须在交付报告写实测值和原因)")
    problems += coverage_problems()
    return problems


def check_tc_slices(hard_tc: set[str], expected_slice0: set[int] | None) -> list[str]:
    """繁体腿按片核对:片序号连续 0…N-1;每片 nameID 1/2 对;片间码位不相交;并集覆盖
    硬性字符;第 0 片 ⊇ 当前 dist 推出的实际渲染面(页面 / 样式变了而字体没重建 → FAIL)。"""
    problems: list[str] = []
    found = sorted(FONTS_OUT.glob("knowfate-tc-*.woff2"))
    misnamed = [p.name for p in found if is_tc_slice_filename(p.name) and tc_slice_index(p.name) is None]
    if misnamed:
        return [f"TC: 片文件名不合法(须为 knowfate-tc-<不带前导零的序号>.woff2):{misnamed}"
                f"(跑构建模式会按当前分片重建并清掉不在分片里的文件)"]
    # 按片序号排序(不是字典序:knowfate-tc-10 会排在 knowfate-tc-2 前面,"更小编号的片"就不对了)
    slices = sorted(found, key=lambda p: tc_slice_index(p.name))
    indices = sorted(tc_slice_index(p.name) for p in slices)
    if not slices:
        return ["TC(knowfate-tc-*): 没有任何繁体片产物(先跑构建模式)"]
    if indices != list(range(len(slices))):
        return [f"TC(knowfate-tc-*): 片序号不连续 {indices}(须为 0…{len(slices) - 1};"
                f"片数变少后旧片没清?跑构建模式会自动清)"]
    need = hant_subset(hard_tc)
    union: set[int] = set()
    total_glyphs = 0
    total_bytes = 0
    for p in slices:
        font = TTFont(str(p))
        cmap = font.getBestCmap()
        families = {r.toUnicode() for r in font["name"].names if r.nameID == 1}
        styles = {r.toUnicode() for r in font["name"].names if r.nameID == 2}
        label = f"TC 第 {tc_slice_index(p.name)} 片({p.name})"
        if families != {FAMILY_TC}:
            problems.append(f"{label}: nameID 1 = {families},应为 {{'{FAMILY_TC}'}}")
        if styles != {"Regular"}:
            problems.append(f"{label}: nameID 2 = {styles},应为 {{'Regular'}}")
        overlap = sorted(set(cmap) & union)
        if overlap:
            problems.append(f"{label}: 有 {len(overlap)} 个码位同时出现在更小编号的片里"
                            f"(浏览器只认第一个命中的片,后面的片里这些字永远用不到):"
                            f"{' '.join(f'U+{c:X}' for c in overlap[:10])}")
        union |= set(cmap)
        total_glyphs += font["maxp"].numGlyphs
        total_bytes += p.stat().st_size
    missing = sorted(ch for ch in need if ord(ch) not in union)
    if missing:
        problems.append(f"TC(knowfate-tc-*): 硬性字符缺失 {len(missing)} 个: {''.join(missing[:50])}")
    print(f"TC(knowfate-tc-*): {len(slices)} 片, {total_glyphs} glyphs, {total_bytes / 1024:.1f} KB, "
          f"覆盖硬性字符 {len(need) - len(missing)}/{len(need)} {BIG5_ONLY_NOTE}")
    for p in slices:
        print(f"  {p.name}: {(p.stat().st_size) / 1024:.1f} KB")
    if expected_slice0 is None:
        try:
            expected_slice0, _info = tc_slice0_codepoints(hard_tc)
        except (ValueError, RuntimeError, json.JSONDecodeError, OSError) as e:
            return problems + [f"TC 第 0 片渲染面分析失败:{e}"]
    slice0_cmap = set(TTFont(str(slices[0])).getBestCmap())
    stale = sorted(cp for cp in expected_slice0 if cp not in slice0_cmap)
    if stale:
        problems.append(f"TC 第 0 片缺 {len(stale)} 个实际渲染字({''.join(chr(c) for c in stale[:40])})"
                        f"——页面 / 样式变了而字体没重建,跑 python3 tools/build_site_fonts.py")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true", help="只校验 site/public/fonts 已有产物")
    args = parser.parse_args()

    # Newsreader 源完整性(SHA256 漂移 → 构建产物不可复现,直接 FAIL)
    for name, expected in NEWSREADER_SHA256.items():
        p = NEWSREADER_DIR / name
        if not p.exists():
            print(f"FAIL: Newsreader 源缺失 {p}(见 tools/site-fonts-src/README.md 下载地址)", file=sys.stderr)
            return 1
        actual = sha256(p)
        if actual != expected:
            print(f"FAIL: {name} SHA256 与登记不符(实际 {actual},登记 {expected});"
                  f"若确要换源,tools/site-fonts-src/README.md 与本脚本须同改", file=sys.stderr)
            return 1

    try:
        sc_chars, tc_chars = scan_site_chars()
        hard_sc, hard_tc = scan_hard_chars(sc_chars, tc_chars)
    except (RuntimeError, ValueError, KeyError, json.JSONDecodeError, OSError) as e:
        print(f"FAIL: 字集扫描失败:{e}", file=sys.stderr)
        return 1
    print(f"站点扫描 CJK:en/共享 {len(sc_chars)} 字,zh-hant/共享 {len(tc_chars)} 字;"
          f"硬性要求 SC {len(hard_sc)} 字 / TC {len(hard_tc)} 字")

    expected_slice0: set[int] | None = None
    if not args.verify:
        for src, label in [(SC_SOURCE, "SC 源(iOS QiSongti)"), (TC_SOURCE, "TC 源(iOS QiSongtiTC)")]:
            if not src.exists():
                print(f"FAIL: {label}不存在:{src}", file=sys.stderr)
                return 1
        sc_cmap = TTFont(str(SC_SOURCE)).getBestCmap()
        missing_sc = sorted(c for c in hard_sc if ord(c) not in sc_cmap)
        if missing_sc:
            print(f"FAIL: SC 源缺硬性字符 {len(missing_sc)} 个:{''.join(missing_sc[:50])}", file=sys.stderr)
            return 1
        try:
            tc_parts, info = tc_partition(hard_tc)
        except (ValueError, RuntimeError, OSError) as e:
            print(f"FAIL: 繁体腿分片失败:{e}", file=sys.stderr)
            return 1
        expected_slice0 = set(tc_parts[0])
        print(f"TC 实际渲染面:{info['pages']} 个繁中页,{len(info['selectors'])} 条 TC 字体选择器,"
              f"命中元素 {info['elements']} 个;渲染面 {info['rendered']} 字符 → 第 0 片 "
              f"{info['kept']} 码位(Big5 外不计:{info['outside_big5'] or '无'};"
              f"非 CJK 由系统字体渲染:{info['non_cjk'] or '无'});尾片 {len(tc_parts) - 1} 片"
              f"(每片 ≤ {TC_TAIL_MAX_GLYPHS} 码位)")
        outputs = build_all(hard_sc, tc_parts)
        coverage = write_coverage(outputs)
        faces = write_tc_faces_css(outputs)
        print("已写入:" + ", ".join(f.name for f in outputs) + f" + {coverage.name} + {faces.relative_to(REPO)}")

    problems = verify(hard_sc, hard_tc, expected_slice0)
    if problems:
        print("FAIL:", file=sys.stderr)
        for p in problems:
            print(" -", p, file=sys.stderr)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
