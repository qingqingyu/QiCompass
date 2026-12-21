#!/usr/bin/env python3
"""官网构建产物缺字检查(TASK-23,2026-11-30)——挂在 npm run build 末尾。

数据源是 site/public/fonts/coverage.json(tools/build_site_fonts.py 重建字体
时写出:每个 woff2 的 sha256 与码位清单;繁体片另带片序号 slice 与 unicode-range
文本)。本脚本纯标准库——部署环境(Cloudflare Pages 构建镜像)不一定有
fontTools/brotli,--verify 挂不进构建链正是「字体校验红着也能合并」的根因之一;
这份清单让缺字检查摆脱 fontTools(唯一 import 的兄弟模块 tools/tc_font_slices.py
同样纯标准库:unicode-range 的解析与生成器同一份实现)。

规则:
  1  coverage.json ↔ site/public/fonts/*.woff2:文件集合互为镜像,逐文件核对
     sha256(清单过期 = FAIL,不静默跳过——清单与字体不同步,后面的码位比对
     就是对着旧账本查新账)
  2  en 页面(dist/en.html + dist/en/**.html)的全部 CJK ⊆ 简体字体码位
  3  zh-hant 页面(dist/zh-hant.html + dist/zh-hant/**.html)的全部 CJK
     ⊆ 繁体 ∪ 简体字体码位(繁体 = 各片码位并集;Big5 外的字由简体字体兜底渲染,
     hant_subset 同口径)
  4  dist/404.html 跳过:该页不引用站点字体(自带极简内联样式,实测
     grep 不到 fonts/*.woff2 引用),扫了只会误报
  5  zh-hant 页面的**可见文字**里的汉字必须能 ch.encode("big5") 编码
     (TASK-24,2026-11-30:简体字对繁体读者是错字,且同一套思源宋体两套
     子集让 SC 兜底渲染后肉眼无感——2026-11-30 外评实测全站唯一漏网是
     「叁」×6)。可见面 = 剥 <script>/<style>/HTML 注释后的文本 +
     title/alt/aria-label/placeholder 属性值 + data-zh/data-title/data-def
     (enhance.ts 会把这三个属性渲染进悬停释义卡,是读者看得到的文字,
     TASK-26 补入)+ meta description / og:title / og:description 的 content
     (出现在搜索结果与分享卡里)。data-q 是 Library 检索键,有意含简体
     方便简体输入检索,不显示,继续排除;白名单从空开始,确有必要的
     非 Big5 用字才加并写明原因
  6  en 与 zh-hant 页面 <script src> 引用的站内绝对 .js 脚本(实现按
     `<script … src="/…​.js">` 匹配任意站内绝对路径,不限于 /_astro/),
     其 CJK ⊆ 简体 ∪ 繁体字体码位(TASK-28,2026-11-30)。用并集:同一个脚本
     同时被 en 与 zh-hant 页引用(如 Base 脚本里的「閱讀完整條目」只在
     繁中页显示),按引用页语言分腿会让同一文件两套口径。build_site_fonts
     的繁体腿收录这些脚本,本检查此前只扫 HTML——前端脚本新增中文文案
     而字体没重建时构建链拦不住。页面引用的脚本文件不存在 = FAIL,
     与 build_site_fonts 同一态度(缺文件静默跳过 = 覆盖面静默缩水)
  7  zh-hant 页面的**可见文字**(范围与规则 5 相同)不得出现繁中误写词表
     ZH_HANT_WORD_DENYLIST 里的写法(TASK-29,2026-11-30:第六轮复核发现
     繁中内容写成了简体习惯的「伙伴 / 合伙」共 13 处——「伙」本身在 Big5
     里,规则 5 的非 Big5 检查对它无效;台湾教育部标准字形是「夥伴 / 合夥」)。
     按**词**匹配不按单字:「伙食」「伙房」在繁体里是对的,按单字必误报。
     命中 = FAIL,报错写明页面、命中的词、建议写法与上下文片段(方便作者
     回源文件搜索);发现新误写就往词表里加,每条注明来源(哪次复核、
     哪个页面)
  8  繁体分片三方一致(TASK-48,2026-12-21;繁体字体拆成 knowfate-tc-0.woff2 / -1 /
     …,同一个 font-family,尾片各带 unicode-range——精确列举本片码位):coverage.json ↔
     dist/fonts/*.woff2 ↔ dist 里的 CSS。片序号连续 0…N-1;尾片 unicodeRange
     解析出的码位 = 该片 codepoints,第 0 片不得带 unicodeRange;片间码位不相交
     (同一码位出现在两片,浏览器只认先声明的那片);dist/fonts 的拷贝与清单
     sha256 一致(public 更新后没重新 build);dist 全部 *.css + 页内 <style> 里 font-family 为
     "QiSongti Web TC" 的
     @font-face:src 须是清单里的繁体片;尾片必须带 unicode-range 且 range 解析出的码位与
     清单逐码位相等(没有 range 的尾片等于整包按需,拆片白做);第 0 片恰恰相反、必须**不**带
     range——它是 family 的主字体面,Chrome 对首面带 range 的 family 会改用下一个 family 的
     行高度量(拆片前后的行盒必须逐像素相同);第 0 片先于所有尾片声明、各片都在同一张样式表里
     (行高度量取 family 首个 face 的);每片恰好声明一次。unicode-range 的解析与生成器是
     同一份实现(tc_font_slices.parse_unicode_range / format_unicode_range),不可能漂移
  9  繁中页只 preload 繁体第 0 片(<link rel="preload" as="font"
     href="/fonts/knowfate-tc-0.woff2">),不多不少;en 页不 preload 任何繁体片
     (第 0 片是唯一预载的 TC 片——见 BaseHead.astro;这条锁住「只预载第 0 片」)
CJK 判定与 build_site_fonts.py 的 is_cjk 同口径(区间 + WEB_SYMBOLS)。两处
各写一份是刻意的:本脚本不能 import build_site_fonts(模块级 import
fontTools),部署环境跑不了;漂移风险由 coverage.json 锚定——build 侧改了
判定口径,重建后清单随之更新,本检查消费同一清单。

页面取字面与 build 侧一致:整份 HTML 文本(属性值/内联数据会被前端脚本
渲染,不能只取可见文本);HTML 注释两条腿都先剥(build 侧同款——Astro 会
把模板注释原样渲进产物,但注释不是渲染面)。

用法(仓库根):python3 tools/check_site_glyphs.py [--dist <dir>] [--fonts <dir>]
  --dist / --fonts 供负向夹具测试指定副本。
退出码:0 = PASS;1 = FAIL(列出全部问题,不截断)。
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_mod
import json
import re
import sys
from pathlib import Path

# 纯标准库的兄弟模块(unicode-range 解析 / 繁体片文件名);显式进 sys.path,
# python3 -I 跑本脚本时不依赖「脚本目录自动在 sys.path[0]」
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tc_font_slices import (  # noqa: E402
    css_declarations,
    is_tc_font_value,
    is_tc_slice_filename,
    parse_unicode_range,
    tc_slice_index,
    tc_slice_name,
)

REPO = Path(__file__).resolve().parent.parent
DIST_DEFAULT = REPO / "site" / "dist"
FONTS_DEFAULT = REPO / "site" / "public" / "fonts"

SC_FONT = "knowfate-sc.woff2"
# 繁体腿 2026-12-21(TASK-48)起是 knowfate-tc-<片序号>.woff2 多片,码位 = 各片并集;
# 第 0 片 = TC 实际渲染面,繁中页唯一预载的片(规则 9)
TC_SLICE0 = tc_slice_name(0)

# 与 build_site_fonts.py 的 WEB_SYMBOLS 逐字同步(改一侧须同改另一侧;
# 见模块 docstring「两处各写一份是刻意的」)
WEB_SYMBOLS = "·—–…‘’“”‹›«»※「」『』《》〈〉〇°×÷±↑↓←→"

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
# 规则 8:@font-face 块与 src 里的 url();规则 9:<link> 标签
FONT_FACE_RE = re.compile(r"@font-face\s*\{([^{}]*)\}", re.S)
CSS_URL_RE = re.compile(r"url\(\s*[\"']?([^\"')]+)[\"']?\s*\)")
LINK_RE = re.compile(r"<link\b[^>]*>", re.I)
INLINE_STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.I | re.S)

# ---- zh-hant 可见文字的 Big5 检查(TASK-24)----
# 汉字区间(扩展 A + 基本 + 兼容):只查汉字,标点/符号不在列(Big5 符号面
# 与站内排版符号的交集复杂,误报无收益——错字风险在汉字)
HAN_RE = re.compile("[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# 不可见面:<script>/<style> 块(内联 JSON-LD、检索数据、前端逻辑都住这里,
# 含简体检索键是设计而非错字)+ HTML 注释
INVISIBLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
# 可见属性值:渲染给用户的属性。data-* 里只有 data-zh/data-title/data-def 可见
# (enhance.ts 渲染进释义卡,TASK-26),在此逐一点名(白名单语义:data-q 是
# 检索键,有意含简体、不显示,不在此列)。属性名起点锚必须用 (?<![\w-]) 而非
# \b:\b 在连字符后照样成立,本表没点名的 data-* 名(data-placeholder 等)
# 会被 title/alt/placeholder 备选从属性名中段误吸进可见面;备选枚举顺序则
# 不影响取值(正则从属性名起点原子消费整个属性)
TAG_RE = re.compile(r"<[^>]+>")
# 上面 INVISIBLE_RE 已剥块级不可见面;本式剥剩余标签,只留文本节点
VISIBLE_ATTR_RE = re.compile(
    r'(?<![\w-])(?:data-zh|data-title|data-def|placeholder|title|alt|aria-label)="([^"]*)"'
)
# meta description / og:title / og:description 的 content:进搜索结果与分享卡的文字
# (content 与 name/property 的先后两种属性序都接受;锚点用 (?<![\w-]),理由同上)
META_DESC_RE = re.compile(
    r'<meta\b[^>]*(?<![\w-])(?:name|property)="(?:description|og:title|og:description)"[^>]*(?<![\w-])content="([^"]*)"'
    r'|<meta\b[^>]*(?<![\w-])content="([^"]*)"[^>]*(?<![\w-])(?:name|property)="(?:description|og:title|og:description)"'
)

# 非 Big5 白名单:从空开始;确有必要的字才加(键=字,值=原因)。当前为零——
# 2026-11-30 全站繁中页可见文字实测除「叁」(本次修复)外无非 Big5 汉字。
ZH_HANT_BIG5_WHITELIST: dict[str, str] = {}

# 繁中误写词表(TASK-29,2026-11-30;docstring 规则 7):键 = 繁中页不得出现的
# 简体习惯写法,值 = 台湾教育部标准写法(报错时给作者)。按词匹配——「伙食」
# 「伙房」在繁体里是对的,按单字必误报。来源:2026-11-30 第六轮复核,
# companion / indirect-wealth / rob-wealth 三个繁中十神页 + term-defs 比肩释义
# 共 13 处。发现新误写就往里加,并在注释里注明来源(哪次复核、哪个页面)。
ZH_HANT_WORD_DENYLIST: dict[str, str] = {
    "伙伴": "夥伴",
    "合伙": "合夥",
}


def is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x3000 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0xFF00 <= cp <= 0xFFEF
        or ch in WEB_SYMBOLS
    )


def fail(errors: list[str]) -> int:
    for e in errors:
        print(f"FAIL: {e}")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", type=Path, default=DIST_DEFAULT,
                    help="dist 目录(默认 site/dist;负向夹具用)")
    ap.add_argument("--fonts", type=Path, default=FONTS_DEFAULT,
                    help="字体目录(默认 site/public/fonts;负向夹具用)")
    args = ap.parse_args()
    dist: Path = args.dist.resolve()
    fonts_dir: Path = args.fonts.resolve()

    if not dist.is_dir():
        return fail([f"dist 不存在:{dist}——先 `cd site && npm run build`"])
    coverage_path = fonts_dir / "coverage.json"
    if not coverage_path.is_file():
        return fail([f"coverage.json 不存在:{coverage_path}——跑 `python3 tools/build_site_fonts.py` 生成"
                     "(build_site_fonts 重建时写出;本脚本与 check_site_seo 同为构建链闸门,不静默跳过)"])
    try:
        cov = json.loads(coverage_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return fail([f"coverage.json 解析失败:{e}"])

    errors: list[str] = []

    # ---- 1 清单 ↔ 字体文件 ----
    fonts = cov.get("fonts") if isinstance(cov, dict) else None
    if not isinstance(fonts, list) or not fonts:
        return fail([f"coverage.json 结构不符:须为 {{\"fonts\": [{{file, sha256, codepoints}}, …]}}({coverage_path})"])
    listed: dict[str, dict] = {}
    for e in fonts:
        if isinstance(e, dict) and isinstance(e.get("file"), str):
            listed[e["file"]] = e
        else:
            errors.append(f"coverage.json 条目结构不符:{e!r}")
    actual = {p.name: p for p in sorted(fonts_dir.glob("*.woff2"))}
    for name in sorted(set(actual) - set(listed)):
        errors.append(f"coverage.json 缺 {name} 的登记(字体与清单不同步)")
    for name in sorted(set(listed) - set(actual)):
        errors.append(f"coverage.json 多出 {name}(产物已不在,清单过期)")
    codepoints: dict[str, set[int]] = {}
    for name, entry in sorted(listed.items()):
        f = actual.get(name)
        if f is None:
            continue  # 文件缺失已报
        digest = entry.get("sha256")
        cps = entry.get("codepoints")
        if not isinstance(digest, str) or not isinstance(cps, list) \
                or not all(isinstance(c, int) for c in cps):
            errors.append(f"coverage.json:{name} 条目结构不符(sha256 须字符串,codepoints 须整数码位列表)")
            continue
        actual_digest = hashlib.sha256(f.read_bytes()).hexdigest()
        if actual_digest != digest:
            errors.append(f"{name} 与 coverage.json 的 sha256 不符(实际 {actual_digest},清单 {digest})"
                          "——字体重建后清单未更新,先跑 tools/build_site_fonts.py")
            continue
        codepoints[name] = set(cps)
    if errors:
        return fail(errors)  # 清单不可信时码位比对无意义,先收口

    if SC_FONT not in codepoints:
        errors.append(f"coverage.json 缺 {SC_FONT} 的登记(简体腿码位无从取得)")

    # ---- 8a 繁体分片·清单侧:片序号连续 / unicodeRange 与码位一致 / 片间不相交 / dist 拷贝同步 ----
    tc_entries: dict[int, str] = {}  # 片序号 → 文件名
    for name in sorted(codepoints):
        if is_tc_slice_filename(name) and tc_slice_index(name) is None:
            # 像片名却解析不出序号(knowfate-tc-007.woff2):不能当普通字体放过——按序号建字典时它会
            # 静默遮盖同序号的合法片
            errors.append(f"coverage.json:{name} 片文件名不合法(须为 knowfate-tc-<不带前导零的序号>.woff2)")
            continue
        index = tc_slice_index(name)
        if index is not None:
            tc_entries[index] = name
    if not tc_entries:
        errors.append("coverage.json 没有任何繁体片(knowfate-tc-*.woff2)的登记"
                      "(繁体腿按 unicode-range 拆片,至少要有第 0 片;TC 腿码位无从取得)")
    elif sorted(tc_entries) != list(range(len(tc_entries))):
        errors.append(f"繁体片序号不连续:{sorted(tc_entries)}(须为 0…{len(tc_entries) - 1};"
                      "跑 python3 tools/build_site_fonts.py 会按当前分片重建并清掉旧片)")
    owned: dict[int, str] = {}  # 码位 → 首个登记它的片(cmap 精确、片间不相交)
    for index in sorted(tc_entries):
        name = tc_entries[index]
        rng = listed[name].get("unicodeRange")
        if index == 0:
            if rng is not None:
                errors.append(f"coverage.json:{name} 是第 0 片却带 unicodeRange"
                              "(第 0 片是 family 的主字体面,不得带 range——否则行高度量变)")
            continue
        if not isinstance(rng, str):
            errors.append(f"coverage.json:{name} 繁体尾片缺 unicodeRange 字符串(清单结构过期?)")
            continue
        try:
            parsed = parse_unicode_range(rng)
        except ValueError as e:
            errors.append(f"coverage.json:{name} 的 unicodeRange 解析失败:{e}")
            continue
        if parsed != codepoints[name]:
            errors.append(f"coverage.json:{name} 的 unicodeRange 与 codepoints 不一致"
                          f"(多 {len(parsed - codepoints[name])} / 少 {len(codepoints[name] - parsed)} 个码位;清单结构坏了)")
        dup = sorted(cp for cp in codepoints[name] if cp in owned)
        if dup:
            errors.append(f"{name} 与更小编号的片重复登记码位 {' '.join(f'U+{c:X}' for c in dup[:8])}"
                          f"(共 {len(dup)} 个;浏览器只认先声明的片,后面的片里这些字永远用不到)")
        for cp in codepoints[name]:
            owned.setdefault(cp, name)
    for name in sorted(listed):
        copy = dist / "fonts" / name
        if not copy.is_file():
            errors.append(f"dist/fonts 缺 {name}(public/fonts 的拷贝落后于清单:字体更新后要重新 npm run build)")
        elif hashlib.sha256(copy.read_bytes()).hexdigest() != listed[name]["sha256"]:
            errors.append(f"dist/fonts/{name} 与 coverage.json 的 sha256 不符"
                          "(public/fonts 的字体更新后没有重新 npm run build)")

    # ---- 2/3 页面 CJK ⊆ 字体码位(繁体 = 各片并集)----
    if not errors:
        sc_cp = codepoints[SC_FONT]
        tc_cp: set[int] = set()
        for _index, name in sorted(tc_entries.items()):
            tc_cp |= codepoints[name]
        pages: list[tuple[str, Path]] = []
        for sub in ("en", "zh-hant"):
            base = dist / sub
            if base.is_dir():
                pages += [(sub, p) for p in sorted(base.rglob("*.html"))]
            top = dist / f"{sub}.html"
            if top.is_file():
                pages.append((sub, top))
        if not pages:
            errors.append(f"dist 中没有任何语言腿页面(checked {dist})")
        # 页面引用的本地脚本(规则 6;src → 引用页,供缺文件报错点名来源)
        SCRIPT_SRC_RE = re.compile(r'<script[^>]*\bsrc="(/[^"]+\.js)"')
        script_refs: dict[str, list[str]] = {}
        for _sub, path in pages:
            rel = path.relative_to(dist).as_posix()
            for src in SCRIPT_SRC_RE.findall(path.read_text(encoding="utf-8", errors="replace")):
                script_refs.setdefault(src, []).append(rel)
        inline_styles: list[tuple[str, str]] = []  # 规则 8b:页内 <style> 也是 @font-face 的容身处
        for sub, path in pages:
            raw = path.read_text(encoding="utf-8", errors="replace")
            rel = path.relative_to(dist).as_posix()
            inline_styles += [(f"{rel}#inline-style-{n}", css)
                              for n, css in enumerate(INLINE_STYLE_BLOCK_RE.findall(raw))]
            # HTML 注释两条腿都剥(与 build 侧同口径:注释不是渲染面)
            text = COMMENT_RE.sub("", raw)
            # ---- 9 繁中页只 preload 繁体第 0 片;en 页不 preload 繁体片 ----
            tc_preloads: set[str] = set()
            for tag in LINK_RE.findall(text):
                tag_rel = re.search(r'\brel="([^"]*)"', tag, re.I)
                tag_as = re.search(r'\bas="([^"]*)"', tag, re.I)
                tag_href = re.search(r'\bhref="([^"]*)"', tag, re.I)
                if not (tag_rel and tag_rel.group(1).lower() == "preload"
                        and tag_as and tag_as.group(1).lower() == "font" and tag_href):
                    continue
                if tag_href.group(1).startswith("/fonts/knowfate-tc"):
                    tc_preloads.add(tag_href.group(1))
            if sub == "zh-hant":
                if tc_preloads != {f"/fonts/{TC_SLICE0}"}:
                    errors.append(f"{rel}: 繁中页 preload 的繁体片应只有 /fonts/{TC_SLICE0} 一个"
                                  f"(实际 {sorted(tc_preloads) or '无'}——第 0 片是唯一预载的 TC 片,"
                                  "见 BaseHead.astro 与本脚本规则 9)")
            elif tc_preloads:
                errors.append(f"{rel}: en 页不应 preload 繁体片(实际 {sorted(tc_preloads)})")
            cjk = {ch for ch in text if is_cjk(ch)}
            allowed = sc_cp if sub == "en" else sc_cp | tc_cp
            # cjk 是字符集合,allowed 是码位(int)集合——经 ord 换算后比对
            missing = sorted(ch for ch in cjk if ord(ch) not in allowed)
            if missing:
                leg = "SC" if sub == "en" else "TC ∪ SC"
                errors.append(f"{rel}: 缺字 {''.join(missing[:60])}"
                              f"(共 {len(missing)} 个,不在 {leg} 字体码位;"
                              f"跑 `python3 tools/build_site_fonts.py` 重建子集)")
            # ---- 5 zh-hant 可见文字非 Big5 汉字(TASK-24;TASK-26 补释义卡属性)----
            # 可见面 = 剥 <script>/<style>(上面已剥注释)后的文本 +
            # 可见属性值(data-zh/data-title/data-def/placeholder/title/alt/
            # aria-label)+ meta description / og:title / og:description 的
            # content(实体先还原);白名单外不可编码即 FAIL
            if sub == "zh-hant":
                # 文本节点 = 剥 script/style/注释后再剥全部标签;可见属性另取
                # (data-zh/data-title/data-def 会渲染进释义卡,data-q 是检索键
                # 不显示、有意含简体,故排除)
                visible = html_mod.unescape(TAG_RE.sub("", INVISIBLE_RE.sub("", text)))
                attr_text = "".join(
                    html_mod.unescape(m)
                    for m in VISIBLE_ATTR_RE.findall(text)
                    + [a or b for a, b in META_DESC_RE.findall(text)]
                )
                bad = set()
                for ch in HAN_RE.findall(visible + attr_text):
                    if ch in ZH_HANT_BIG5_WHITELIST:
                        continue
                    try:
                        ch.encode("big5")
                    except UnicodeEncodeError:
                        bad.add(ch)
                if bad:
                    errors.append(f"{rel}: 繁中页可见文字含非 Big5 汉字 {''.join(sorted(bad))}"
                                  f"(共 {len(bad)} 个——对繁体读者是错字;确有必要入"
                                  f"ZH_HANT_BIG5_WHITELIST 须写明原因)")
                # ---- 7 繁中误写词表(TASK-29;docstring 规则 7)----
                # 与规则 5 同一可见面(visible / attr_text 分开查,避免两段拼接
                # 边界上的假匹配);按词匹配,命中即 FAIL 并给建议写法与片段
                for word, fix in ZH_HANT_WORD_DENYLIST.items():
                    for piece in (visible, attr_text):
                        hits = [m.start() for m in re.finditer(re.escape(word), piece)]
                        if not hits:
                            continue
                        first = hits[0]
                        snippet = piece[max(0, first - 6): first + len(word) + 6]
                        errors.append(
                            f"{rel}: 繁中页可见文字含误写「{word}」(共 {len(hits)} 处)"
                            f"→ 应作「{fix}」(片段:…{snippet}…;词表"
                            f"ZH_HANT_WORD_DENYLIST,发现新误写就加进去)"
                        )
        # ---- 6 页面引用脚本的 CJK ⊆ SC ∪ TC(TASK-28)----
        # en 与 zh-hant 页面引用的 /_astro/*.js;并集口径(docstring 规则 6):
        # 同一脚本被两腿页面共用(如 Base 的「閱讀完整條目」只在繁中页显示),
        # 按引用页语言分腿会让同一文件两套口径
        for src in sorted(script_refs):
            f = dist / src.lstrip("/")
            if not f.is_file():
                refs = "、".join(sorted(set(script_refs[src]))[:5])
                more = "…" if len(set(script_refs[src])) > 5 else ""
                errors.append(f"页面引用的脚本不存在:{src}(引用页 {refs}{more})"
                              "——缺文件静默跳过会让覆盖面静默缩水,FAIL")
                continue
            script_cjk = {ch for ch in f.read_text(encoding="utf-8", errors="replace") if is_cjk(ch)}
            missing = sorted(ch for ch in script_cjk if ord(ch) not in sc_cp | tc_cp)
            if missing:
                errors.append(f"{src}: 脚本缺字 {''.join(missing[:60])}(共 {len(missing)} 个,"
                              "不在 SC ∪ TC 字体码位;脚本由页面引用渲染给用户,"
                              "跑 `python3 tools/build_site_fonts.py` 重建子集)")
        # ---- 8b 繁体分片·dist 里的 CSS ↔ 清单 ----
        # dist 全部 *.css(页面引用的 /_astro/*.css 都在内)+ 页内 <style> 里
        # font-family 为 TC 的 @font-face:src 必须是清单里的繁体片;尾片必须带 unicode-range
        # 且解析出的码位与清单逐码位相等;每片恰好声明一次
        # 第 0 片还必须是 family 的**首个** face(行高度量取首个 face 的;排到尾片后面就变回
        # 下一个 family 的度量),所以记下每条 face 在样式表里的位置,后面比顺序
        faces: dict[str, tuple[set[int] | None, str, int]] = {}  # 文件名 → (range 码位;第 0 片为 None, 来源, 位置)
        css_sources: list[tuple[str, str]] = [
            (p.relative_to(dist).as_posix(), p.read_text(encoding="utf-8", errors="replace"))
            for p in sorted(dist.rglob("*.css"))
        ] + inline_styles
        for source, css in css_sources:
            for face in FONT_FACE_RE.finditer(css):
                block = face.group(1)  # 花括号里的声明;group(0) 含 "@font-face {" 外壳
                try:
                    decls = css_declarations(block)
                except ValueError as e:  # 畸形声明:列进 FAIL 清单点名来源,不让 traceback 代替结论
                    errors.append(f"{source}: 繁体 @font-face 的声明解析失败:{e}(块:{block[:60]!r})")
                    continue
                family = next((v for k, v in decls if k == "font-family"), "")
                if not is_tc_font_value(family):
                    continue
                src_value = next((v for k, v in decls if k == "src"), "")
                url = CSS_URL_RE.search(src_value)
                if not url or not url.group(1).startswith("/fonts/"):
                    errors.append(f"{source}: 繁体 @font-face 的 src 不是站内 /fonts/ 路径:{src_value[:80]!r}")
                    continue
                name = url.group(1).rsplit("/", 1)[-1]
                if name in faces:
                    errors.append(f"{source}: 繁体 @font-face({name}) 重复声明(上一处 {faces[name][1]})")
                    continue
                rng = next((v for k, v in decls if k == "unicode-range"), None)
                try:
                    faces[name] = (None if rng is None else parse_unicode_range(rng), source, face.start())
                except ValueError as e:
                    errors.append(f"{source}: 繁体 @font-face({name}) 的 unicode-range 解析失败:{e}")
        for index in sorted(tc_entries):
            name = tc_entries[index]
            if name not in faces:
                errors.append(f"dist CSS 里没有繁体片 {name} 的 @font-face"
                              "(生成的 site/src/styles/tc-font-faces.generated.css 没进构建?)")
                continue
            cps, source, _pos = faces[name]
            if index == 0:
                if cps is not None:
                    errors.append(f"{source}: 繁体第 0 片 {name} 的 @font-face 不得带 unicode-range"
                                  "(它是 family 的主字体面:Chrome 对首面带 range 的 family 会改用"
                                  "下一个 family 的行高度量,拆片前后的行盒就不一样了)")
                continue
            if cps is None:
                errors.append(f"{source}: 繁体尾片 {name} 的 @font-face 缺 unicode-range"
                              "(没有 range 的尾片等于整包按需,拆片白做)")
                continue
            if cps != codepoints[name]:
                errors.append(f"{source}: @font-face({name}) 的 unicode-range 与 coverage.json 不一致"
                              f"(多 {len(cps - codepoints[name])} / 少 {len(codepoints[name] - cps)} 个码位)"
                              "——字体重建后没有重新 npm run build,或生成的 CSS 被手改")
        for name in sorted(set(faces) - set(listed)):
            errors.append(f"{faces[name][1]}: dist CSS 引用了 coverage.json 没登记的繁体片 {name}"
                          "(CSS 与字体不同步)")
        # 第 0 片先于所有尾片声明,且各片都在同一张样式表里(跨样式表的先后取决于 <link> 顺序,
        # 不在这里推;生成物是单独一个文件,散到多处本身就是漂移)
        declared = {name: faces[name] for name in tc_entries.values() if name in faces}
        sources = {v[1] for v in declared.values()}
        if 0 in tc_entries and len(sources) > 1:
            errors.append(f"繁体各片的 @font-face 散在多张样式表里:{sorted(sources)}"
                          "(须都在生成的 tc-font-faces.generated.css 里——声明顺序决定谁是 family 的主字体面)")
        elif 0 in tc_entries and tc_entries[0] in declared:
            first = declared[tc_entries[0]]
            after = sorted(name for name, v in declared.items() if v[1] == first[1] and name != tc_entries[0]
                           and v[2] < first[2])
            if after:
                errors.append(f"{first[1]}: 繁体第 0 片 {tc_entries[0]} 的 @font-face 排在了尾片 {after} 之后"
                              "(第 0 片须是 family 的首个 face:行高度量取首个 face 的,排到后面就变回"
                              "下一个 family 的度量,拆片前后的行盒就不一样了)")

    if errors:
        return fail(errors)
    print(f"check_site_glyphs: PASS(清单 {len(listed)} 字体 sha256 全符,繁体 {len(tc_entries)} 片"
          "清单 / dist / CSS 三方一致;en/zh-hant 页面 CJK 全部在字体码位内;繁中页只预载第 0 片;"
          f"引用脚本 {len(script_refs)} 个 CJK ⊆ SC ∪ TC;繁中误写词表 {len(ZH_HANT_WORD_DENYLIST)} 词 0 命中;"
          "404 跳过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
