#!/usr/bin/env python3
r"""tools/tc_font_slices.py 的单元测试(TASK-48,2026-12-21;纯标准库,不需要 dist / 字体产物)。

被测模块是繁体字体分片的决策与工具实现:unicode-range 的格式化 / 解析、CSS 规则与
选择器解析、TC 实际渲染面的静态推导、分片。构建器(build_site_fonts.py)、构建链检查
(check_site_glyphs.py)、OG 渲染(build_site_og.py)都消费它,所以这里锁住:

  1  unicode-range:format 升序合并连续段、与 parse 互为逆运算(尾片的 range 必须精确
     列举本片码位:连续码位带会让浏览器在第 0 片下载期间把所有尾片都取走,实测否决)、
     通配形式可解析、空集合 / 越界 / 起点大于终点 / 不认识的写法都抛 ValueError
  2  CSS 文本:@media / @supports 嵌套内的规则递归产出,@font-face / @keyframes 不产出,
     字符串里的花括号不计嵌套,注释先剥,截断的文本抛 ValueError
  3  选择器:标签 / 类 / 属性 / 伪类 / '>' / 后代,兄弟组合器与不认识的字符抛 ValueError
  4  TC 字体规则:var(--f-zh) / var(--f-zh-tc) / 字面 family 名三种写法都算;
     不含任何 class / 属性的选择器(渲染面无界)抛 ValueError 点名
  5  渲染面:font-family 继承(命中元素的后代都算)、行内 style、data-zh、页内 JSON 数据、
     CSS content(含转义)、HTML 注释不算、script / style 内容不算;样式表缺失 / JSON 坏
     抛 RuntimeError 点名页面
  6  partition_tc:互不相交、并集等于全集、尾片按码位升序切块;第 0 片为空 / 越界 / 上限 < 1
     抛 ValueError

用法(仓库根):python3 -I site/tests/test_tc_font_slices.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "tools"))
import tc_font_slices as tcs  # noqa: E402


class UnicodeRangeTest(unittest.TestCase):
    def test_format_sorts_and_merges_runs(self):
        self.assertEqual(tcs.format_unicode_range({0x4E01, 0x4E00, 0x3002, 0x4E03}), "U+3002,U+4E00-4E01,U+4E03")
        self.assertEqual(tcs.format_unicode_range([0xFF]), "U+FF")

    def test_format_rejects_empty_and_out_of_range(self):
        with self.assertRaises(ValueError):
            tcs.format_unicode_range(set())
        with self.assertRaises(ValueError):
            tcs.format_unicode_range({0x110000})
        with self.assertRaises(ValueError):
            tcs.format_unicode_range({-1})

    def test_format_dedupes(self):
        # 传入带重复的序列也不能产出重复段(CSS 里重复的 range 段虽不致命,但文本要与集合语义一致)
        self.assertEqual(tcs.format_unicode_range([0x4E00, 0x4E00, 0x4E01, 0x3002]), "U+3002,U+4E00-4E01")

    def test_round_trip(self):
        for cps in ({0x4E00}, {0x4E00, 0x4E01, 0x4E05}, set(range(0x3000, 0x3040)), {0x10FFFF, 0x0, 0xFF}):
            self.assertEqual(tcs.parse_unicode_range(tcs.format_unicode_range(cps)), cps)

    def test_parse_forms(self):
        self.assertEqual(tcs.parse_unicode_range("u+4e00"), {0x4E00})
        self.assertEqual(tcs.parse_unicode_range("U+4E00-4E01, U+3002"), {0x4E00, 0x4E01, 0x3002})
        self.assertEqual(tcs.parse_unicode_range("U+4E0?"), set(range(0x4E00, 0x4E10)))
        self.assertEqual(tcs.parse_unicode_range("U+3??"), set(range(0x300, 0x400)))
        self.assertEqual(tcs.parse_unicode_range("U+30??"), set(range(0x3000, 0x3100)))

    def test_parse_rejects_bad_input(self):
        for bad in ("", "U+", "U+4E01-4E00", "4E00", "U+4E00,,U+4E01", "U+1234567", "U+4E?0", "U+4E00 U+4E01",
                    "U+110000", "U+10FFFE-110000", "U+FFFFF??", "U+110000-110001"):  # 越界 / 通配越界
            with self.assertRaises(ValueError, msg=bad):
                tcs.parse_unicode_range(bad)
        self.assertEqual(tcs.parse_unicode_range("U+10FFFF,U+FF??"), {0x10FFFF} | set(range(0xFF00, 0x10000)))


class CssTextTest(unittest.TestCase):
    def test_style_rules_flatten_nested_at_rules_and_skip_font_face(self):
        css = """
        @font-face { font-family: "QiSongti Web TC"; src: url(/fonts/x.woff2) format("woff2"); }
        @media (max-width: 640px) { .a { color: red } .b { font: 15px/1 var(--f-zh) } }
        @supports (display: grid) { @layer x { .c > d { color: blue } } }
        @keyframes fade { 0% { opacity: 0 } 100% { opacity: 1 } }
        .e::after { content: "}{" }
        """
        rules = tcs.css_style_rules(css)
        self.assertEqual([prelude for prelude, _ in rules],
                         [".a", ".b", ".c > d", '.e::after'])
        self.assertEqual(dict(tcs.css_declarations(rules[1][1])), {"font": "15px/1 var(--f-zh)"})

    def test_style_rules_skip_blockless_at_statements(self):
        # @charset / @import 这类没有块的 at 语句到分号为止:不能并进下一条规则的选择器把它吞掉
        # (2026-12-21 双 review 实测:吞掉后紧随其后的 TC 字体规则静默消失)
        rules = tcs.css_style_rules('@charset "utf-8";.a{color:red}@import url(x.css);.b{color:blue}\n.c{color:green}')
        self.assertEqual([p for p, _ in rules], [".a", ".b", ".c"])
        sels = tcs.tc_font_selectors('@charset "utf-8"; .zh{font-family:var(--f-zh)} @import u; .tc{font-family:var(--f-zh-tc)}')
        self.assertEqual(sorted(s.text for s in sels), [".tc", ".zh"])

    def test_declarations_strip_irrelevant_nested_rules_but_refuse_relevant_ones(self):
        # CSS 原生嵌套:与字体 / content 无关的子规则连同选择器一起剥掉;有关的不静默跳过,抛错
        self.assertEqual(tcs.css_declarations("color: red; & .b { color: blue } font-weight:400"),
                         [("color", "red"), ("font-weight", "400")])
        self.assertEqual(tcs.css_declarations(r'content: "a\"b{}"; color: red'),
                         [("content", '"a\\"b{}"'), ("color", "red")])
        for nested in ("color: red; & .b { font-family: var(--f-zh) }", "color: red; & .b::after { content: \"x\" }"):
            with self.assertRaises(ValueError, msg=nested) as cm:
                tcs.css_declarations(nested)
            self.assertIn("原生嵌套", str(cm.exception))
        with self.assertRaises(ValueError):
            tcs.css_declarations("color: red; & .x { color: blue")  # 截断:花括号不配对
        with self.assertRaises(ValueError):
            tcs.css_declarations('content: "abc')  # 截断:引号不配对

    def test_style_rules_reject_truncated_css(self):
        with self.assertRaises(ValueError):
            tcs.css_style_rules(".a { color: red } .b { color: blue")
        with self.assertRaises(ValueError):
            tcs.css_style_rules(".a { color: red; ")

    def test_declarations_reject_missing_colon(self):
        with self.assertRaises(ValueError):
            tcs.css_declarations("color red")

    def test_split_top_level(self):
        self.assertEqual(tcs.split_top_level('a, .b:not(.c, .d), [x="y,z"]', ","), ['a', ' .b:not(.c, .d)', ' [x="y,z"]'])
        self.assertEqual(tcs.split_top_level('url("a;b"); color: red', ";"), ['url("a;b")', ' color: red'])

    def test_is_tc_font_value(self):
        self.assertTrue(tcs.is_tc_font_value('var(--f-zh)'))
        self.assertTrue(tcs.is_tc_font_value('var( --f-zh-tc , serif)'))
        self.assertTrue(tcs.is_tc_font_value('"QiSongti Web TC", serif'))
        self.assertTrue(tcs.is_tc_font_value("15px/1 var(--f-zh)"))
        self.assertFalse(tcs.is_tc_font_value('var(--f-serif)'))
        self.assertFalse(tcs.is_tc_font_value('"QiSongti Web", serif'))
        self.assertFalse(tcs.is_tc_font_value("var(--f-sans)"))


class SelectorTest(unittest.TestCase):
    def el(self, tag, classes="", parent=None, **attrs):
        a = {"class": classes}
        a.update(attrs)
        e = tcs.Element(tag, a, parent)
        if parent is not None:
            parent.children.append(e)
        return e

    def test_parse_compounds(self):
        sel = tcs.parse_selector(".prose[data-astro-cid-x] td span.not-launched:hover::before")
        self.assertEqual([c.tag for c in sel.compounds], [None, "td", "span"])
        self.assertEqual(sel.compounds[0].classes, ("prose",))
        self.assertEqual(sel.compounds[0].attrs, (("data-astro-cid-x", None),))
        self.assertEqual(sel.compounds[2].classes, ("not-launched",))
        self.assertEqual(sel.compounds[2].pseudo_element, "before")
        self.assertEqual(tcs.parse_selector("*").compounds[0].tag, None)
        self.assertEqual(tcs.parse_selector("svg.dial-svg .b text").compounds[-1].tag, "text")
        # 伪类参数里的字符串可以带括号 / 转义引号
        tricky = tcs.parse_selector(r'.a:not([href*="("]):nth-child(2n + 1)::after')
        self.assertEqual(tricky.compounds[0].pseudo_element, "after")
        self.assertEqual(tricky.compounds[0].classes, ("a",))

    def test_parse_rejects_unsupported(self):
        for bad in (".a + .b", ".a ~ .b", ".a\\:b", ".a:bogus(", ".a >", "[data-x~=y]", ".a::"):
            with self.assertRaises(ValueError, msg=bad):
                tcs.parse_selector(bad)

    def test_matches_descendant_child_and_overrides(self):
        root = self.el("#root")
        div = self.el("div", "prose", root)
        table = self.el("table", "", div)
        td = self.el("td", "", table)
        a = self.el("a", "", td)
        span = self.el("span", "not-launched", td)
        outside = self.el("a", "", root)
        sel = tcs.parse_selector(".prose td a")
        self.assertTrue(tcs.selector_matches(sel, a))
        self.assertFalse(tcs.selector_matches(sel, outside))
        self.assertFalse(tcs.selector_matches(sel, span))
        child = tcs.parse_selector(".prose > a")  # '>' 当后代处理(宁多勿漏)
        self.assertTrue(tcs.selector_matches(child, a))
        attr_sel = tcs.parse_selector('[lang="zh-Hant"]')
        self.assertFalse(tcs.selector_matches(attr_sel, div))
        div.attrs["lang"] = "zh-Hant"
        self.assertTrue(tcs.selector_matches(attr_sel, div))


class TcFontRulesTest(unittest.TestCase):
    def test_tc_font_selectors_three_spellings(self):
        css = ('.zh { font-family: var(--f-zh) } .tc { font-family: var(--f-zh-tc) } '
               '.numeral { font: 15px/1 var(--f-zh) } .x { font-family: "QiSongti Web TC", serif } '
               '.y { font-family: var(--f-serif) } @font-face { font-family: "QiSongti Web TC" }')
        self.assertEqual(sorted(s.text for s in tcs.tc_font_selectors(css)), [".numeral", ".tc", ".x", ".zh"])

    def test_unbounded_selector_raises(self):
        for bad in ("body { font-family: var(--f-zh) }", "h1 span { font-family: var(--f-zh-tc) }",
                    "* { font: 1em var(--f-zh) }", "@media print { p { font-family: var(--f-zh) } }"):
            with self.assertRaises(ValueError, msg=bad) as cm:
                tcs.tc_font_selectors(bad)
            self.assertIn("渲染面无界", str(cm.exception))

    def test_tag_subject_with_class_ancestor_is_bounded(self):
        sels = tcs.tc_font_selectors(".dial-svg .b text { font: 400 19px var(--f-zh) }")
        self.assertEqual(sels[0].text, ".dial-svg .b text")

    def test_css_content_chars_with_escapes(self):
        css = r'.a::after { content: "今日" } .b::before { content: "\89C0 \547D" } .c { content: "x" attr(data-y) "z" }'
        self.assertEqual(tcs.css_content_chars(css), set("今日觀命xz"))


class SurfaceTest(unittest.TestCase):
    def make_dist(self, tmp: Path, html: str, css: str = "", css_name: str = "a.css"):
        dist = tmp / "dist"
        (dist / "_astro").mkdir(parents=True, exist_ok=True)
        (dist / "_astro" / css_name).write_text(css, encoding="utf-8")
        page = dist / "zh-hant.html"
        page.write_text(html, encoding="utf-8")
        return dist, page

    def test_rendered_surface_composition(self):
        html = """<!doctype html><html lang="zh-Hant"><head>
        <link rel="stylesheet" href="/_astro/a.css">
        <style>.q { font-family: var(--f-zh) }</style></head><body>
        <!-- <span class="zh">注释裡的字</span> -->
        <h1 class="serif">標題不算</h1>
        <span class="zh el-wood">木<span class="num">123</span></span>
        <div class="pillars"><span class="gz">甲子</span><b>不繼承</b></div>
        <p class="q">行內樣式前的類</p>
        <p style="font-family:var(--f-zh)">行內樣式算</p>
        <script>var s = "腳本裡的不算";</script>
        <svg class="dial-svg"><g class="b"><text>丑</text><title>提示不算</title></g></svg>
        <a data-zh="七殺" data-title="偏財">術語</a>
        <script type="application/json" data-today-window="strip">[["週日, 12月20日","丙午","\\u6096\\u967d"]]</script>
        <span class="cell today"></span>
        </body></html>"""
        css = ('.zh { font-family: var(--f-zh) } .pillars .gz { font: 500 40px/1 var(--f-zh) } '
               '.dial-svg .b text { font: 400 19px var(--f-zh) } '
               ':lang(zh-Hant) .cell.today::after { content: "今日" }')
        with tempfile.TemporaryDirectory() as td:
            dist, page = self.make_dist(Path(td), html, css)
            chars, info = tcs.tc_rendered_chars(dist, [page])
        self.assertTrue(set("木123") <= chars, chars)   # 命中元素的后代文本都算(继承)
        self.assertTrue(set("甲子") <= chars)
        self.assertIn("丑", chars)
        self.assertNotIn("提", chars)          # <title> 是 text 的兄弟,不算
        self.assertTrue(set("行內樣式算") <= chars)
        self.assertTrue(set("七殺") <= chars)  # data-zh(enhance.ts 渲染进 .pop .zh);data-title 不算
        self.assertNotIn("財", chars)
        self.assertTrue(set("丙午") <= chars)  # 页内 JSON 数据
        self.assertTrue(set("悖陽") <= chars)  # JSON 的 \uXXXX 转义
        self.assertTrue(set("今日") <= chars)  # CSS content
        self.assertNotIn("標", chars)          # 无 TC 字体规则的标题不算
        self.assertNotIn("繼", chars)          # .pillars .gz 只命中 .gz,兄弟 <b> 不算
        self.assertNotIn("腳", chars)          # <script> 内容不渲染
        self.assertNotIn("註", chars)          # HTML 注释不是渲染面
        self.assertEqual(info["pages"], 1)
        self.assertEqual(sorted(info["selectors"]), [".dial-svg .b text", ".pillars .gz", ".q", ".zh"])
        self.assertEqual(info["content_chars"], 2)

    def test_missing_stylesheet_and_bad_json_raise(self):
        with tempfile.TemporaryDirectory() as td:
            dist, page = self.make_dist(Path(td), '<link rel="stylesheet" href="/_astro/missing.css">')
            with self.assertRaises(RuntimeError) as cm:
                tcs.tc_rendered_chars(dist, [page])
            self.assertIn("missing.css", str(cm.exception))
            dist, page = self.make_dist(Path(td), '<link rel="stylesheet" href="/_astro/a.css">'
                                        '<script type="application/json">{"s":</script>')
            with self.assertRaises(RuntimeError) as cm:
                tcs.tc_rendered_chars(dist, [page])
            self.assertIn("zh-hant.html", str(cm.exception))
            self.assertIn("JSON", str(cm.exception))

    def test_page_without_any_css_raises(self):
        # 既没引用样式表也没有页内 <style>:Astro 产物不会这样;样式改由脚本注入时渲染面会静默缩水 → 显式报错
        with tempfile.TemporaryDirectory() as td:
            dist, page = self.make_dist(Path(td), "<html><body>文字</body></html>")
            with self.assertRaises(RuntimeError) as cm:
                tcs.tc_rendered_chars(dist, [page])
            self.assertIn("没有引用样式表", str(cm.exception))

    def test_single_quoted_attributes_and_entities(self):
        html = """<html><head><link rel="stylesheet" href="/_astro/a.css"></head><body><span class="zh">&#35264;</span><a data-zh='七&#x6BBA;'>x</a>
        <script type='application/json' data-w>["\u6096\u967D"]</script></body></html>"""
        css = ".zh { font-family: var(--f-zh) }"
        with tempfile.TemporaryDirectory() as td:
            dist, page = self.make_dist(Path(td), html, css)
            chars, _info = tcs.tc_rendered_chars(dist, [page])
        self.assertTrue({"觀", "七", "殺", "悖", "陽"} <= chars, chars)  # data-zh 的实体引用已还原;单引号属性也认

    def test_stylesheet_href_escaping_dist_raises(self):
        # 样式表地址虽然以 / 开头,但带 .. 逃出 dist:不能去读 dist 外的文件
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "outside.css").write_text(".zh{font-family:var(--f-zh)}", encoding="utf-8")
            dist, page = self.make_dist(root, '<link rel="stylesheet" href="/../outside.css">')
            with self.assertRaises(RuntimeError) as cm:
                tcs.tc_rendered_chars(dist, [page])
            self.assertIn("逃出 dist 目录", str(cm.exception))

    def test_page_outside_dist_raises(self):
        with tempfile.TemporaryDirectory() as td:
            dist, page = self.make_dist(Path(td), '<link rel="stylesheet" href="/_astro/a.css">')
            other = Path(td) / "elsewhere.html"
            other.write_text("<html></html>", encoding="utf-8")
            with self.assertRaises(RuntimeError) as cm:
                tcs.tc_rendered_chars(dist, [other])
            self.assertIn("不在 dist 目录下", str(cm.exception))

    def test_unbounded_css_raises_value_error(self):
        with tempfile.TemporaryDirectory() as td:
            dist, page = self.make_dist(Path(td), '<link rel="stylesheet" href="/_astro/a.css">',
                                        "body { font-family: var(--f-zh) }")
            with self.assertRaises(ValueError):
                tcs.tc_rendered_chars(dist, [page])


class PartitionTest(unittest.TestCase):
    def test_partition_disjoint_union_and_chunking(self):
        tc = set(range(0x4E00, 0x4E00 + 25))
        parts = tcs.partition_tc(tc, {0x4E05, 0x4E00}, 10)
        self.assertEqual(parts[0], {0x4E00, 0x4E05})
        self.assertEqual([len(p) for p in parts[1:]], [10, 10, 3])
        self.assertEqual(sorted(parts[1]), list(range(0x4E01, 0x4E05)) + list(range(0x4E06, 0x4E0C)))
        union = set().union(*parts)
        self.assertEqual(union, tc)
        total = sum(len(p) for p in parts)
        self.assertEqual(total, len(tc))  # 互不相交

    def test_partition_only_slice0(self):
        self.assertEqual(tcs.partition_tc({1, 2}, {1, 2}, 10), [{1, 2}])

    def test_partition_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            tcs.partition_tc({1, 2}, set(), 10)
        with self.assertRaises(ValueError):
            tcs.partition_tc({1, 2}, {3}, 10)
        with self.assertRaises(ValueError):
            tcs.partition_tc({1, 2}, {1}, 0)

    def test_slice_name_round_trip(self):
        self.assertEqual(tcs.tc_slice_name(0), "knowfate-tc-0.woff2")
        self.assertEqual(tcs.tc_slice_index("knowfate-tc-17.woff2"), 17)
        self.assertIsNone(tcs.tc_slice_index("knowfate-tc.woff2"))
        self.assertIsNone(tcs.tc_slice_index("knowfate-sc.woff2"))
        with self.assertRaises(ValueError):
            tcs.tc_slice_name(-1)
        # 带前导零的片名不认(否则 knowfate-tc-007 与 knowfate-tc-7 解析成同一个序号,互相遮盖),
        # 但「像片名」要能被识别出来点名
        for bad in ("knowfate-tc-007.woff2", "knowfate-tc-00.woff2", "knowfate-tc-01.woff2"):
            self.assertIsNone(tcs.tc_slice_index(bad), bad)
            self.assertTrue(tcs.is_tc_slice_filename(bad), bad)
        self.assertFalse(tcs.is_tc_slice_filename("knowfate-sc.woff2"))
        self.assertFalse(tcs.is_tc_slice_filename("knowfate-tc.woff2"))
        self.assertTrue(tcs.is_tc_slice_filename("knowfate-tc-3.woff2"))
        # 全部合法片名都该被认成片名(否则 verify / 检查器会把它们当普通字体)
        for i in range(0, 40):
            self.assertEqual(tcs.tc_slice_index(tcs.tc_slice_name(i)), i)


if __name__ == "__main__":
    unittest.main(verbosity=2)
