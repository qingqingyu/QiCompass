#!/usr/bin/env python3
"""繁体字体(TC 腿)unicode-range 分片决策 —— 纯标准库。

消费方:tools/build_site_fonts.py(构建 / --verify)与 tools/check_site_glyphs.py
(挂在 npm run build 末尾;部署环境没有 fontTools,只能 import 纯标准库模块)。

背景(TASK-48,2026-12-21):繁中页此前整包下载一个 585KB 的 knowfate-tc.woff2。实测
(Chrome DevTools 协议 CSS.getPlatformFontsForNode,85 个繁中页)该字体在页面上只渲染
**点缀元素**——品牌字 / 朱印 / 大写数字 / 日主字 / 五行字 / 竖排题签 / 干支表 / 释义卡
字头等,即 CSS 里 font-family 指到 var(--f-zh) / var(--f-zh-tc) 的选择器命中的元素;
正文走系统无衬线,标题里的汉字走系统衬线回退(规格 README §6「正文用系统无衬线,
零下载」)。全站实际渲染面并集只有 147 字;其余约 1750 字(正文用字 / 术语表 / 日期
变字)是为「页面每个字都落在字体码位里」这条覆盖规则备着的,浏览器从不用它们渲染,
却让每个访客下载。按字频分片救不了它:每个内容页约 450 个去重字,其中约 270 个只出现
在那一页(TASK-23 实施记录与本任务实测),任何粗细的分片都会被整页触达。

unicode-range 分片的正确性与分法无关:一个字只要落在某一片的 range 里,浏览器就会在
**该字真的用这个字体渲染时**去取那一片;落在所有 range 之外才走下一个 family。所以
分片只是性能决策,本模块把「第 0 片」定为实际渲染面 + 少量保险集(唯一预载),其余字按
码位顺序切成尾片(只有页面上真的用 TC 渲染到其中的字才下载)。

第 0 片的 @font-face **不带** unicode-range(生成器与构建链检查都这样要求):Chrome 对
「family 的首个 face 带 unicode-range」的字体不把它当主字体,行盒的 ascent / descent 取
字体栈里下一个 family 的(实测 1000px:带 range 的面 1.06 / 0.34em = 系统 Songti TC,
不带 range 1.151 / 0.286em = 本字体 hhea;66px 的 OG 标题基线差 13px)。第 0 片本来
每个繁中页都预载,不带 range 不多花字节,却让行高度量与拆片前逐像素相同;尾片带 range。

三样东西:
  1. unicode-range 的唯一实现:format_unicode_range(生成器写 CSS)/ parse_unicode_range
     (构建链检查解析 dist CSS,与 coverage.json 逐码位比对)。尾片的 range **必须精确列举**
     本片码位:试过声明成「本片最小到最大码位」的连续码位带(文本只有几十字节),实测浏览器
     把 17 片尾片全部取走——第 0 片还在下载时,Blink 对每个 TC 字符按「声明顺序找 range
     包含它的 face」继续往后问,区间带把它们全接住了;精确 range 不含第 0 片的字,没有这个
     竞态(85 页 × 2 视口实测 0 尾片请求)。range 清单约 12KB、随主样式表加载:试过把尾片
     @font-face 挪到单独的异步样式表(media=print / load 后注入),Lighthouse 两个口径下
     LCP / Performance 都没有可测差别,却各有竞态或不稳定,所以不动 range 的精确性、也
     不拆样式表(见 TASK-48 实施记录)。
  2. tc_rendered_chars(dist, pages):静态渲染面。取繁中页引用的样式表 + 页内 <style>,
     找出声明里 font-family / font 简写指到 TC 的规则(字面 family 名,或 zh-hant 页面上
     解析到 TC 的 var(--f-zh) / var(--f-zh-tc)),解析其选择器,在 DOM 里匹配元素;
     font-family 可继承,命中元素的全部后代文本都算。另收:行内 style 同款;客户端脚本
     会渲染到页面上的文字——data-zh(enhance.ts 把它渲染进 .pop .zh)与页内
     <script type="application/json"> 数据(首页今日条 / 甲子格的 400 天窗口);CSS content
     字符串(伪元素文字随宿主字体)。
     **宁多勿漏**:伪类一律视为命中、'>' 当后代、属性选择器只认存在性与等值。漏判的
     后果只是那个字落到尾片(晚到,不断字)。遇到推不出的语法——不含任何 class / 属性
     的选择器(渲染面无界)、'+' / '~' 兄弟组合器、标识符转义等——直接抛 ValueError
     点名,不静默退化:那种 CSS 改动意味着渲染面变了,分片策略要人重新看。
  3. partition_tc(tc_codepoints, slice0_codepoints, tail_max_glyphs):第 0 片 + 尾片,
     互不相交、并集等于全集;同输入同输出(只依赖排序后的码位)。第 0 片 = 入参
     slice0_codepoints 原样;尾片按码位升序切块。

用法:被 import;命令行 `python3 tools/tc_font_slices.py` 打印当前 dist 的渲染面统计
(排障用,不进构建链)。
"""
from __future__ import annotations

import html as html_mod
import json
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

TC_FAMILY = "QiSongti Web TC"
# zh-hant 页面(global.css:html[lang="zh-Hant"] { --f-zh: "QiSongti Web TC" … })上
# 解析到 TC 字体的自定义属性;--f-zh 在 en 页面解析到简体腿,但本模块只分析繁中页
TC_FONT_VARS = ("--f-zh", "--f-zh-tc")
TC_SLICE_PREFIX = "knowfate-tc-"
# 片序号不带前导零:knowfate-tc-007 与 knowfate-tc-7 是两个文件名却会解析成同一个序号
# (检查器按序号建字典,后到的片静默遮盖先到的),干脆不认
TC_SLICE_RE = re.compile(r"^knowfate-tc-(0|[1-9]\d*)\.woff2$")


def tc_slice_name(index: int) -> str:
    if index < 0:
        raise ValueError(f"片序号须 ≥ 0:{index}")
    return f"{TC_SLICE_PREFIX}{index}.woff2"


def tc_slice_index(filename: str) -> int | None:
    """繁体片文件名 → 片序号;不是(合法命名的)繁体片返回 None——含 knowfate-tc-007.woff2 这种
    带前导零的(调用方用 is_tc_slice_filename 另行把「像片名却不合法」的点出来)。"""
    m = TC_SLICE_RE.match(filename)
    return int(m.group(1)) if m else None


def is_tc_slice_filename(filename: str) -> bool:
    """文件名长得像繁体片(knowfate-tc-*.woff2)。与 tc_slice_index 配合:像片名却解析不出序号
    = 命名不合法,构建器与检查器都要点名,不能当成普通字体放过。"""
    return filename.startswith(TC_SLICE_PREFIX) and filename.endswith(".woff2")


# ---------------------------------------------------------------- unicode-range


def format_unicode_range(codepoints) -> str:
    """码位集合 → CSS unicode-range 值(连续码位合并成 U+A-B,升序,逗号分隔)。

    码位先去重排序:输入是集合也不能随迭代序漂移(CSS 文本要 byte-identical)。
    空集合是调用方的错(每片至少一个码位),抛 ValueError。"""
    cps = sorted(set(codepoints))
    if not cps:
        raise ValueError("unicode-range 不能为空(每片至少一个码位)")
    if cps[0] < 0 or cps[-1] > 0x10FFFF:
        raise ValueError(f"码位越界:{cps[0]:#x}…{cps[-1]:#x}")
    parts: list[str] = []
    run_start = prev = cps[0]
    for cp in cps[1:] + [None]:
        if cp is not None and cp == prev + 1:
            prev = cp
            continue
        parts.append(f"U+{run_start:X}" if run_start == prev else f"U+{run_start:X}-{prev:X}")
        if cp is not None:
            run_start = prev = cp
    return ",".join(parts)


_RANGE_TOKEN_RE = re.compile(r"^[uU]\+([0-9A-Fa-f]{1,6})(?:-([0-9A-Fa-f]{1,6}))?$")
_RANGE_WILDCARD_RE = re.compile(r"^[uU]\+([0-9A-Fa-f]{1,5})(\?{1,6})$")


def parse_unicode_range(text: str) -> set[int]:
    """CSS unicode-range 值 → 码位集合。支持 U+XXXX / U+XXXX-YYYY / U+XX?(通配)三种
    规范形式;其它写法抛 ValueError(构建链检查对着 dist CSS,解析不出就是 FAIL,
    不猜)。"""
    out: set[int] = set()
    for token in text.split(","):
        token = token.strip()
        if not token:
            raise ValueError(f"unicode-range 有空段:{text!r}")
        m = _RANGE_TOKEN_RE.match(token)
        if m:
            start = int(m.group(1), 16)
            end = int(m.group(2), 16) if m.group(2) else start
            if start > end:
                raise ValueError(f"unicode-range 起点大于终点:{token!r}")
            if end > 0x10FFFF:
                raise ValueError(f"unicode-range 码位越界(> U+10FFFF):{token!r}")
            out.update(range(start, end + 1))
            continue
        m = _RANGE_WILDCARD_RE.match(token)
        if m:
            base = int(m.group(1), 16)
            width = len(m.group(2))
            if len(m.group(1)) + width > 6:
                raise ValueError(f"unicode-range 通配超过 6 位:{token!r}")
            span = 1 << (4 * width)
            if base * span + span - 1 > 0x10FFFF:
                raise ValueError(f"unicode-range 通配码位越界(> U+10FFFF):{token!r}")
            out.update(range(base * span, (base + 1) * span))
            continue
        raise ValueError(f"unicode-range 语法不支持:{token!r}(在 {text!r} 里)")
    return out


# ---------------------------------------------------------------- CSS 文本

# 含嵌套样式规则的 at-rule(递归进块);@font-face / @keyframes / @property 等不产出
_NESTED_AT_RULES = frozenset({"media", "supports", "layer", "container", "scope", "document"})
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)


def _matching_brace(text: str, open_idx: int) -> int:
    """open_idx 指向 '{';返回配对 '}' 的下标。字符串里的花括号不计;字符串里的反斜杠
    转义下一个字符(CSS 两种引号都定义转义),所以 \" 不会提前结束字符串。"""
    depth = 0
    quote: str | None = None
    i = open_idx
    while i < len(text):
        c = text[i]
        if quote is not None:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("CSS 文本有 '{' 没有配对的 '}'(截断?)")


def css_style_rules(css_text: str) -> list[tuple[str, str]]:
    """CSS 文本 → [(选择器文本, 声明块)],含 @media / @supports / @layer 等嵌套内的规则;
    @font-face / @keyframes 等不产出;无块的 at 语句(@charset / @import …)跳过。字符串与
    括号里的花括号不计嵌套。有选择器却没有声明块(截断的 CSS)→ ValueError,不静默吞掉
    后半段。"""
    css_text = _CSS_COMMENT_RE.sub("", css_text)
    rules: list[tuple[str, str]] = []

    def parse(segment: str) -> None:
        i = 0
        n = len(segment)
        while i < n:
            j = i
            paren = 0
            quote: str | None = None
            while j < n:
                c = segment[j]
                if quote is not None:
                    if c == "\\":
                        j += 2
                        continue
                    if c == quote:
                        quote = None
                elif c in "\"'":
                    quote = c
                elif c == "(":
                    paren += 1
                elif c == ")":
                    paren -= 1
                elif paren == 0 and c == ";" and segment[i:j].lstrip().startswith("@"):
                    break  # 无块的 at 语句(@charset / @import …)到分号为止
                elif paren == 0 and c in "{}":
                    break
                j += 1
            if j >= n:
                if segment[i:].strip():
                    raise ValueError(f"CSS 文本末尾有选择器 / at-rule 没有声明块:{segment[i:i + 80]!r}")
                return
            if segment[j] == ";":
                i = j + 1  # at 语句没有块:整条跳过(不并进下一条规则的选择器——那会把它吞掉)
                continue
            if segment[j] == "}":
                i = j + 1  # 顶层孤立的 '}'(截断的产物):跳过,后面的完整规则照常解析
                continue
            prelude = segment[i:j].strip()
            end = _matching_brace(segment, j)
            block = segment[j + 1:end]
            i = end + 1
            if prelude.startswith("@"):
                name = re.match(r"@([\w-]+)", prelude)
                if name and name.group(1).lower() in _NESTED_AT_RULES:
                    parse(block)
                continue
            if not prelude:
                raise ValueError(f"CSS 规则缺少选择器(声明块 {block[:60]!r})")
            rules.append((prelude, block))

    parse(css_text)
    return rules


def split_top_level(text: str, sep: str) -> list[str]:
    """按顶层分隔符切分(括号 / 方括号 / 字符串内的不算)。"""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    i = 0
    while i < len(text):
        c = text[i]
        if quote is not None:
            buf.append(c)
            if c == "\\" and i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            buf.append(c)
        elif c in "([":
            depth += 1
            buf.append(c)
        elif c in ")]":
            depth -= 1
            buf.append(c)
        elif depth == 0 and c == sep:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


_RELEVANT_DECL_RE = re.compile(r"(?:^|[;{])\s*(?:font|font-family|content)\s*:", re.I)


def strip_nested_blocks(block: str) -> str:
    """声明块 → 只留顶层声明文本:CSS 原生嵌套的子规则(& .x { … }、@media … { … })连同它的
    选择器一起剥掉。被剥掉的块里若出现 font / font-family / content 声明 → ValueError:嵌套
    选择器(&、相对选择器)本模块不解析,静默跳过等于漏判渲染面——把规则摊平到顶层再来。"""
    out: list[str] = []
    depth = 0
    quote: str | None = None
    nested_start = -1
    last_sep = 0  # out 里最后一个顶层 ';' 之后的位置:嵌套规则的选择器从这里起算,要一起剥掉
    i = 0
    n = len(block)
    while i < n:
        c = block[i]
        if quote is not None:
            if c == "\\" and i + 1 < n:  # 转义对原样保留(顶层声明里的 "\"" 不能被剥掉)
                if depth == 0:
                    out.append(block[i:i + 2])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "{":
            if depth == 0:
                del out[last_sep:]  # 嵌套规则的选择器文本不属于顶层声明
                nested_start = i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                nested = block[nested_start:i + 1]
                if _RELEVANT_DECL_RE.search(nested):
                    raise ValueError(f"CSS 原生嵌套规则里有 font / font-family / content 声明,本模块不解析"
                                     f"嵌套选择器——请摊平到顶层:{nested[:80]!r}")
        if depth == 0 and (quote is not None or c not in "{}"):  # 字符串里的花括号是普通字符
            out.append(c)
            if c == ";" and quote is None:
                last_sep = len(out)
        i += 1
    if depth != 0:
        raise ValueError("声明块里的嵌套花括号不配对(截断?)")
    if quote is not None:
        raise ValueError("声明块里的字符串引号不配对(截断?)")
    return "".join(out)


def css_declarations(block: str) -> list[tuple[str, str]]:
    """声明块 → [(属性, 值)](顶层分号切分;属性小写、值去首尾空白)。
    CSS 原生嵌套的子规则不属本块声明,整块剥掉(strip_nested_blocks;里面有 font / content
    声明会抛错,不静默跳过)。"""
    out: list[tuple[str, str]] = []
    for decl in split_top_level(strip_nested_blocks(block), ";"):
        decl = decl.strip()
        if not decl or decl.startswith("@"):
            continue
        prop, sep, value = decl.partition(":")
        if not sep or not value.strip():
            raise ValueError(f"CSS 声明缺少冒号或值:{decl!r}")
        out.append((prop.strip().lower(), value.strip()))
    return out


def is_tc_font_value(value: str) -> bool:
    """font-family / font 简写的值是否指到 TC 字体:字面 family 名,或 zh-hant 页面上
    解析到 TC 的 var(--f-zh) / var(--f-zh-tc)(含带回退值的 var(--f-zh, serif))。
    只做子串判定(去空白、小写):多判只是渲染面变大,不会漏。"""
    v = re.sub(r"\s+", "", value).lower()
    return "qisongtiwebtc" in v or any(f"var({name}" in v for name in TC_FONT_VARS)


# ---------------------------------------------------------------- 选择器


@dataclass(frozen=True)
class Compound:
    """复合选择器:标签 + 类 + 属性(存在性 / 等值)+ 伪元素。伪类不记(一律视为命中)。"""
    tag: str | None                              # 小写标签名;'*' / 无 → None
    classes: tuple[str, ...]
    attrs: tuple[tuple[str, str | None], ...]    # (属性名小写, 等值或 None=只看存在)
    pseudo_element: str | None                   # 'after' / 'before' / …;无则 None


@dataclass(frozen=True)
class ComplexSelector:
    """复杂选择器:从左(祖先侧)到右(主体)。组合器只记「有」——'>' 与后代同处理(宁多勿漏)。"""
    text: str
    compounds: tuple[Compound, ...]


class _SelectorError(ValueError):
    pass


_IDENT_RE = re.compile(r"-?[_a-zA-Z][_a-zA-Z0-9-]*")


def _split_compounds(complex_sel: str) -> list[str]:
    """按顶层空白 / '>' 切成复合选择器文本(括号 / 方括号 / 字符串内不切);
    '+' / '~' 兄弟组合器不支持(渲染面要往前看兄弟,抛错点名)。"""
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    i = 0
    while i < len(complex_sel):
        c = complex_sel[i]
        if quote is not None:
            buf.append(c)
            if c == "\\" and i + 1 < len(complex_sel):
                buf.append(complex_sel[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            buf.append(c)
        elif c in "([":
            depth += 1
            buf.append(c)
        elif c in ")]":
            depth -= 1
            buf.append(c)
        elif depth == 0 and c in "+~":
            raise _SelectorError(f"不支持的兄弟组合器 {c!r}")
        elif depth == 0 and (c.isspace() or c == ">"):
            if buf:
                out.append("".join(buf))
                buf = []
        else:
            buf.append(c)
        i += 1
    if buf:
        out.append("".join(buf))
    if not out:
        raise _SelectorError("选择器为空")
    if complex_sel.rstrip().endswith(">"):
        raise _SelectorError("选择器以组合器 '>' 结尾(不完整)")
    return out


def _parse_compound(text: str) -> Compound:
    tag: str | None = None
    classes: list[str] = []
    attrs: list[tuple[str, str | None]] = []
    pseudo_element: str | None = None
    i = 0
    n = len(text)
    if i < n and text[i] == "*":
        i += 1
    elif i < n and text[i].isalpha():
        m = _IDENT_RE.match(text, i)
        if not m:
            raise _SelectorError(f"标签名解析失败:{text!r}")
        tag = m.group(0).lower()
        i = m.end()
    while i < n:
        c = text[i]
        if c in ".#":
            m = _IDENT_RE.match(text, i + 1)
            if not m:
                raise _SelectorError(f"{'类名' if c == '.' else 'id'}解析失败:{text!r}")
            if c == ".":
                classes.append(m.group(0))
            else:
                attrs.append(("id", m.group(0)))
            i = m.end()
        elif c == "[":
            end = text.find("]", i)
            if end < 0:
                raise _SelectorError(f"属性选择器缺少 ']':{text!r}")
            inner = text[i + 1:end].strip()
            m = re.match(r"^([\w-]+)\s*(?:=\s*(\"[^\"]*\"|'[^']*'|[\w.-]+)\s*)?$", inner)
            if not m:
                raise _SelectorError(f"属性选择器只支持存在性与等值:{inner!r}(在 {text!r} 里)")
            value = m.group(2)
            if value is not None and value[0] in "\"'":
                value = value[1:-1]
            attrs.append((m.group(1).lower(), value))
            i = end + 1
        elif c == ":":
            if i + 1 < n and text[i + 1] == ":":
                m = _IDENT_RE.match(text, i + 2)
                if not m:
                    raise _SelectorError(f"伪元素解析失败:{text!r}")
                pseudo_element = m.group(0).lower()
                i = m.end()
                continue
            m = _IDENT_RE.match(text, i + 1)
            if not m:
                raise _SelectorError(f"伪类解析失败:{text!r}")
            i = m.end()
            if i < n and text[i] == "(":
                # 伪类参数整体跳过(括号配对,字符串里的括号不计):参数内容不影响「宁多勿漏」的判定
                depth = 0
                quote: str | None = None
                while i < n:
                    c = text[i]
                    if quote is not None:
                        if c == "\\":
                            i += 2
                            continue
                        if c == quote:
                            quote = None
                    elif c in "\"'":
                        quote = c
                    elif c == "(":
                        depth += 1
                    elif c == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    i += 1
                if depth != 0:
                    raise _SelectorError(f"伪类参数括号不配对:{text!r}")
                i += 1
        else:
            raise _SelectorError(f"不支持的字符 {c!r}(在 {text!r} 里)")
    return Compound(tag=tag, classes=tuple(classes), attrs=tuple(attrs), pseudo_element=pseudo_element)


def parse_selector(selector_text: str) -> ComplexSelector:
    try:
        compounds = tuple(_parse_compound(c) for c in _split_compounds(selector_text))
    except _SelectorError as e:
        raise ValueError(f"选择器语法不支持:{selector_text!r} —— {e}") from None
    return ComplexSelector(text=selector_text, compounds=compounds)


def compound_matches(c: Compound, element: "Element") -> bool:
    if c.tag is not None and element.tag != c.tag:
        return False
    if any(cl not in element.classes for cl in c.classes):
        return False
    for name, value in c.attrs:
        actual = element.attrs.get(name)
        if actual is None:
            return False
        if value is not None and actual != value:
            return False
    return True


def selector_matches(sel: ComplexSelector, element: "Element") -> bool:
    """元素是否命中(宁多勿漏版):主体复合选择器命中元素,其余复合选择器按顺序在祖先链上
    各找到一个命中即可('>' 不区分)。"""
    compounds = sel.compounds
    if not compound_matches(compounds[-1], element):
        return False
    node = element.parent
    k = len(compounds) - 2
    while k >= 0 and node is not None:
        if compound_matches(compounds[k], node):
            k -= 1
        node = node.parent
    return k < 0


def tc_font_selectors(css_text: str) -> list[ComplexSelector]:
    """CSS 文本里「声明把字体指到 TC」的规则 → 解析好的选择器(逗号列表逐个展开)。
    整条选择器不含任何 class / 属性(只有标签 / 通配 / 伪类)→ 渲染面无界,抛 ValueError
    点名;主体是标签但祖先带 class 的(`.dial-svg .b text`)圈得住,照常匹配。"""
    out: list[ComplexSelector] = []
    for prelude, block in css_style_rules(css_text):
        if not any(prop in ("font", "font-family") and is_tc_font_value(value)
                   for prop, value in css_declarations(block)):
            continue
        for sel_text in split_top_level(prelude, ","):
            sel_text = " ".join(sel_text.split())
            if not sel_text:
                raise ValueError(f"TC 字体规则的选择器列表有空项:{prelude!r}")
            sel = parse_selector(sel_text)
            if not any(c.classes or c.attrs for c in sel.compounds):
                # 只有标签 / 通配 / 伪类的选择器(body、h1 span、*)圈不出范围:渲染面无界
                raise ValueError(
                    f"TC 字体规则的选择器 {sel_text!r} 不含任何 class / 属性,渲染面无界"
                    f"(zh-hant 正文若改用 TC 渲染,unicode-range 分片的第 0 片定义要重新设计;"
                    f"见 tools/tc_font_slices.py 模块说明)")
            out.append(sel)
    return out


_CSS_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'', re.S)
_CSS_ESCAPE_RE = re.compile(r"\\([0-9A-Fa-f]{1,6})[ \t\r\n\f]?|\\(.)", re.S)


def _css_unescape(token: str) -> str:
    def repl(m: re.Match) -> str:
        if m.group(1) is not None:
            return chr(int(m.group(1), 16))
        return m.group(2)
    return _CSS_ESCAPE_RE.sub(repl, token)


def css_content_chars(css_text: str) -> set[str]:
    """所有 content: 声明里字符串字面量的字符(伪元素文字随宿主元素的字体渲染,不在
    DOM 文本里;是否 TC 元素不细分,全部收进第 0 片——只有几个字)。"""
    out: set[str] = set()
    for _prelude, block in css_style_rules(css_text):
        for prop, value in css_declarations(block):
            if prop != "content":
                continue
            for m in _CSS_STRING_RE.finditer(value):
                out.update(_css_unescape(m.group(0)[1:-1]))
    return out


# ---------------------------------------------------------------- DOM

VOID_TAGS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input",
                       "link", "meta", "param", "source", "track", "wbr"})
RAW_TEXT_TAGS = frozenset({"script", "style", "template"})  # 内容不渲染


class Element:
    __slots__ = ("tag", "attrs", "parent", "children", "texts")

    def __init__(self, tag: str, attrs: dict[str, str], parent: "Element | None") -> None:
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list[Element] = []
        self.texts: list[str] = []

    @property
    def classes(self) -> frozenset[str]:
        return frozenset((self.attrs.get("class") or "").split())


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("#root", {}, None)
        self._stack: list[Element] = [self.root]
        self._raw_depth = 0

    def _append(self, tag: str, attrs: list[tuple[str, str | None]]) -> Element:
        el = Element(tag, {k: (v if v is not None else "") for k, v in attrs}, self._stack[-1])
        self._stack[-1].children.append(el)
        return el

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._append(tag, attrs)
        if tag in VOID_TAGS:
            return
        self._stack.append(self._stack[-1].children[-1])
        if tag in RAW_TEXT_TAGS:
            self._raw_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._append(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS:
            return
        for i in range(len(self._stack) - 1, 0, -1):
            if self._stack[i].tag == tag:
                for j in range(i, len(self._stack)):
                    if self._stack[j].tag in RAW_TEXT_TAGS:
                        self._raw_depth -= 1
                del self._stack[i:]
                return
        # 没有配对开标签的闭标签:浏览器也忽略,不抛

    def handle_data(self, data: str) -> None:
        if self._raw_depth:
            return
        self._stack[-1].texts.append(data)


_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_STYLESHEET_LINK_RE = re.compile(r"<link\b[^>]*>", re.I)
_HREF_RE = re.compile(r'\bhref="([^"]+)"')
_REL_RE = re.compile(r'\brel="([^"]+)"', re.I)
_INLINE_STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.I | re.S)
_DATA_ZH_RE = re.compile(r"(?<![\w-])data-zh=([\"'])(.*?)\1")
# 页内 JSON 数据块:客户端脚本把它渲染到页面上(今日条 / 甲子格的日期窗口),文字不在 DOM 文本里
_JSON_DATA_RE = re.compile(r'<script\b[^>]*\btype=([\"\'])application/json\1[^>]*>(.*?)</script>', re.I | re.S)


def _json_strings(value) -> list[str]:
    """JSON 数据里的全部字符串值(嵌套数组 / 对象递归)。"""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _json_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _json_strings(v)]
    return []


def page_json_data_chars(html_text: str, page_rel: str) -> set[str]:
    """页内 <script type="application/json"> 数据块里字符串值的字符(客户端脚本渲染到页面
    上的文字)。JSON 解析失败 → RuntimeError 点名页面(模板坏了,不静默跳过)。"""
    out: set[str] = set()
    for _q, blob in _JSON_DATA_RE.findall(html_text):
        try:
            data = json.loads(blob)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"页面 {page_rel} 的内联 JSON 数据块解析失败:{e}") from None
        out.update(ch for s in _json_strings(data) for ch in s)
    return out


def parse_html_tree(html_text: str) -> Element:
    builder = _TreeBuilder()
    builder.feed(html_text)
    builder.close()
    return builder.root


def _inline_style_is_tc(element: Element) -> bool:
    for decl in split_top_level(element.attrs.get("style") or "", ";"):
        prop, sep, value = decl.partition(":")
        if sep and prop.strip().lower() in ("font", "font-family") and is_tc_font_value(value):
            return True
    return False


def collect_tc_element_chars(root: Element, selectors: list[ComplexSelector]) -> tuple[set[str], int]:
    """DOM 树里命中 TC 选择器(或行内 style 指到 TC)的元素及其全部后代的文本字符。
    返回 (字符集合, 命中元素个数)。"""
    out: set[str] = set()
    hits = 0
    stack: list[tuple[Element, bool]] = [(root, False)]  # 迭代而非递归:深嵌套页面不碰递归上限
    while stack:
        el, inherited = stack.pop()
        tc = inherited or _inline_style_is_tc(el) or any(selector_matches(s, el) for s in selectors)
        if tc:
            hits += 1
            out.update("".join(el.texts))
        stack.extend((child, tc) for child in el.children)
    return out, hits


# ---------------------------------------------------------------- 渲染面


def page_css_sources(html_text: str, dist: Path, page_rel: str) -> list[tuple[str, str]]:
    """页面引用的站内样式表(来源标识, 文本)+ 页内 <style>(来源标识 = "inline#n")。
    样式表文件不存在直接抛(与脚本同一态度:缺文件不静默跳过 = 覆盖面静默缩水)。
    调用方须传已剥 HTML 注释的文本(注释不是渲染面)。"""
    out: list[tuple[str, str]] = []
    for link in _STYLESHEET_LINK_RE.findall(html_text):
        rel = _REL_RE.search(link)
        if not rel or "stylesheet" not in rel.group(1).lower().split():
            continue
        href = _HREF_RE.search(link)
        if not href:
            continue
        if not href.group(1).startswith("/"):
            raise RuntimeError(
                f"页面 {page_rel} 的样式表地址不是站内根绝对路径:{href.group(1)!r}"
                f"(本构建 Astro 一律输出 /_astro/*.css;出现相对路径说明构建配置变了,本模块不会解析)")
        css_path = (dist / href.group(1).lstrip("/")).resolve()
        if not css_path.is_relative_to(dist.resolve()):
            raise RuntimeError(f"页面 {page_rel} 的样式表地址逃出 dist 目录:{href.group(1)!r}")
        if not css_path.is_file():
            raise RuntimeError(
                f"页面 {page_rel} 引用的样式表不存在:{href.group(1)}(dist 与引用不一致)")
        out.append((href.group(1), css_path.read_text(encoding="utf-8")))
    for n, text in enumerate(_INLINE_STYLE_BLOCK_RE.findall(html_text)):
        out.append((f"{page_rel}#inline-style-{n}", text))
    if not out:
        raise RuntimeError(f"页面 {page_rel} 既没有引用样式表也没有页内 <style>(Astro 产物不会这样;"
                           f"样式改由脚本注入的话本模块看不到,渲染面会静默缩水)")
    return out


def tc_rendered_chars(dist: Path, pages: list[Path]) -> tuple[set[str], dict]:
    """繁中页产物 → (TC 实际渲染面的字符集合, 统计信息)。

    pages = 繁中页 HTML 路径列表(dist/zh-hant.html + dist/zh-hant/**.html)。HTML 注释先剥
    (与字集扫描同口径)。同一来源的样式表只解析一次。
    统计信息:{"pages": 页数, "selectors": 去重后的 TC 选择器文本列表, "elements": 命中元素总数,
              "content_chars": CSS content 字符数}——给构建日志与报告用。
    CSS 解析不出 / 选择器语法不支持 → ValueError;样式表缺失 / JSON 数据坏 → RuntimeError。"""
    dist = Path(dist).absolute()  # 不 resolve:symlink 解开后与调用方给的页面路径不同前缀(临时目录 /var → /private/var)
    all_chars: set[str] = set()
    selectors_seen: dict[str, ComplexSelector] = {}
    content_chars: set[str] = set()
    elements = 0
    cache: dict[str, tuple[list[ComplexSelector], set[str]]] = {}
    for page in pages:
        page = Path(page).absolute()
        if not page.is_relative_to(dist):
            raise RuntimeError(f"页面不在 dist 目录下:{page}(dist={dist})")
        html_text = _HTML_COMMENT_RE.sub("", page.read_text(encoding="utf-8"))
        page_rel = page.relative_to(dist).as_posix()
        selectors: list[ComplexSelector] = []
        for source, css_text in page_css_sources(html_text, dist, page_rel):
            parsed = cache.get(source)
            if parsed is None:
                sels = tc_font_selectors(css_text)
                parsed = (sels, css_content_chars(css_text))
                cache[source] = parsed
                for s in sels:
                    selectors_seen.setdefault(s.text, s)
                content_chars |= parsed[1]
            selectors.extend(parsed[0])
        root = parse_html_tree(html_text)
        chars, hits = collect_tc_element_chars(root, selectors)
        elements += hits
        all_chars |= chars
        # 客户端脚本渲染到页面上的文字:enhance.ts 把术语链接的 data-zh 渲染进 .pop .zh
        # (TC 字体);今日条 / 甲子格脚本把内联 JSON 窗口的文案写进 .today-gz .p 等节点
        for _q, value in _DATA_ZH_RE.findall(html_text):
            all_chars.update(html_mod.unescape(value))  # 属性值里的实体引用先还原
        all_chars |= page_json_data_chars(html_text, page_rel)
    all_chars |= content_chars
    info = {
        "pages": len(pages),
        "selectors": sorted(selectors_seen),
        "elements": elements,
        "content_chars": len(content_chars),
    }
    return all_chars, info


# ---------------------------------------------------------------- 分片


def partition_tc(tc_codepoints: set[int], slice0_codepoints: set[int], tail_max_glyphs: int) -> list[set[int]]:
    """TC 全部码位 → [第 0 片码位, 尾片 1 码位, …]:互不相交、并集 = tc_codepoints。
    尾片按码位升序切块(每片 ≤ tail_max_glyphs 个)。同输入同输出。
    第 0 片为空 / 含 TC 全集之外的码位 / 每片上限 < 1 → ValueError(调用方的错,不兜底)。"""
    if not slice0_codepoints:
        raise ValueError("第 0 片为空:TC 实际渲染面推不出来(样式表或页面扫描有问题)")
    stray = set(slice0_codepoints) - set(tc_codepoints)
    if stray:
        shown = ", ".join(f"U+{c:X}" for c in sorted(stray)[:10])
        raise ValueError(f"第 0 片有 {len(stray)} 个码位不在 TC 全集里:{shown}")
    if tail_max_glyphs < 1:
        raise ValueError(f"尾片每片码位上限须 ≥ 1:{tail_max_glyphs}")
    rest = sorted(set(tc_codepoints) - set(slice0_codepoints))
    tails = [set(rest[i:i + tail_max_glyphs]) for i in range(0, len(rest), tail_max_glyphs)]
    return [set(slice0_codepoints)] + tails


def main() -> int:
    """排障入口:打印当前 site/dist 繁中页的 TC 渲染面统计(不进构建链)。"""
    dist = REPO / "site" / "dist"
    if not dist.is_dir():
        print(f"dist 不存在:{dist}(先 cd site && npm run build)", file=sys.stderr)
        return 1
    pages = [p for p in [dist / "zh-hant.html", *sorted((dist / "zh-hant").rglob("*.html"))] if p.is_file()]
    chars, info = tc_rendered_chars(dist, pages)
    print(f"繁中页 {info['pages']} 个;TC 字体选择器 {len(info['selectors'])} 条,命中元素 {info['elements']} 个")
    for s in info["selectors"]:
        print(f"  {s}")
    print(f"渲染面并集 {len(chars)} 字;CSS content 字符 {info['content_chars']} 个")
    print("".join(sorted(chars)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
