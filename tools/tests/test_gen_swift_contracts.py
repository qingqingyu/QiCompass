"""tools/gen_swift_contracts.py 生成区机制单元测试(D6,2026-12-04)。

只测纯 stdlib 的生成区机制(render / _extent / _collect / 常量名派生 / 源文件读取):
用临时文件 + 内存文本,不 import backend、不需要 venv。「真实 Swift 文件 + 真实后端表」
的一致性由 `gen_swift_contracts.py --check` 本身守(tools/check.py 的 swift-contracts 项)。

锁定的行为:
1. 首次建区:既有条目被包进 BEGIN/END,条目文本无损;夹在生成条目之间的手写条目挪到
   END 之后(连同其上方注释)
2. 已有区:重跑幂等;条目文本以后端为准(手改生成区会被改回);条目上下的注释按条目保留
3. 行尾逗号:数组尾(区后一行即 `]`)最后一条不带逗号,其余都带;注释行不参与
4. 显式失败(退出 2 的来源,不静默):BEGIN 不唯一 / END 缺失(区内出现下一区 BEGIN)/
   区内不认识的行 / 注释悬空 / 条目在后端消失后其注释无处安放 / 键重复 / 派生名冲突 /
   源文件含 CR
5. 行尾注释切分只认字符串字面量之外的 `//`
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import gen_swift_contracts as gen

BEGIN, END = gen.BEGIN, gen.END


def _term_zone(path: Path, name: str = "demo", generated_keys=None):
    return gen.Zone(
        path, name, anchor=f"    static let {name}: [Term] = [", stop_pattern=gen._TERM_STOP,
        key_pattern=gen._TERM_KEY, indent=gen._TERM_INDENT,
        generated_keys=generated_keys, commas=True)


def _terms(*pairs):
    return [(k, f".init(zh: {gen.swift_str(k)}, zhHant: {gen.swift_str(h)}, en: {gen.swift_str(e)})")
            for k, h, e in pairs]


class RenderCreateZoneTest(unittest.TestCase):
    """首次建区(文件里还没有 BEGIN 标记)。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "BaziTerms.swift"

    def test_existing_entries_wrapped_losslessly(self):
        src = (
            "enum BaziTerms {\n"
            "    static let demo: [Term] = [\n"
            "        // 分组甲\n"
            "        .init(zh: \"甲\", zhHant: \"甲\", en: \"Jia\"),\n"
            "        .init(zh: \"乙\", zhHant: \"乙\", en: \"Yi\"),\n"
            "        .init(zh: \"丙\", zhHant: \"丙\", en: \"Bing\"),\n"
            "    ]\n"
            "}\n")
        self.path.write_text(src, encoding="utf-8")
        entries = [("甲", ".init(zh: \"甲\", zhHant: \"甲\", en: \"Jia\")"),
                   ("乙", ".init(zh: \"乙\", zhHant: \"乙\", en: \"Yi\")"),
                   ("丙", ".init(zh: \"丙\", zhHant: \"丙\", en: \"Bing\")")]
        out = gen.render(src, _term_zone(self.path), entries)
        self.assertEqual(out, (
            "enum BaziTerms {\n"
            "    static let demo: [Term] = [\n"
            f"        {BEGIN}: demo\n"
            "        // 分组甲\n"
            "        .init(zh: \"甲\", zhHant: \"甲\", en: \"Jia\"),\n"
            "        .init(zh: \"乙\", zhHant: \"乙\", en: \"Yi\"),\n"
            "        .init(zh: \"丙\", zhHant: \"丙\", en: \"Bing\")\n"
            f"        {END}\n"
            "    ]\n"
            "}\n"))
        # 条目文本(非注释、非标记行)逐字不变
        got = [ln.strip() for ln in out.split("\n")
               if ".init(" in ln and not ln.lstrip().startswith("//")]
        want = [ln.strip().rstrip(",") for ln in src.split("\n") if ".init(" in ln]
        self.assertEqual([g.rstrip(",") for g in got], want)

    def test_handwritten_entries_between_generated_move_after_end(self):
        """iOS 超集表(strengthLabels 形态):后端只注册部分键,夹在中间的手写条目连同其
        上方注释挪到 END 之后;生成区只含后端键,顺序按后端。"""
        src = (
            "    static let demo: [Term] = [\n"
            "        // UI 词汇\n"
            "        .init(zh: \"身强\", zhHant: \"身強\", en: \"Strong\"),\n"
            "        .init(zh: \"偏旺\", zhHant: \"偏旺\", en: \"Slightly Strong\"),\n"
            "        // 夹在中间的手写条目\n"
            "        .init(zh: \"中和\", zhHant: \"中和\", en: \"Balanced\"),\n"
            "        .init(zh: \"未判定\", zhHant: \"未判定\", en: \"Undetermined\"),\n"
            "    ]\n")
        self.path.write_text(src, encoding="utf-8")
        zone = _term_zone(self.path, generated_keys=frozenset({"偏旺", "未判定"}))
        entries = _terms(("偏旺", "偏旺", "Slightly Strong"), ("未判定", "未判定", "Undetermined"))
        out = gen.render(src, zone, entries)
        self.assertEqual(out, (
            "    static let demo: [Term] = [\n"
            "        // UI 词汇\n"
            "        .init(zh: \"身强\", zhHant: \"身強\", en: \"Strong\"),\n"
            f"        {BEGIN}: demo\n"
            "        .init(zh: \"偏旺\", zhHant: \"偏旺\", en: \"Slightly Strong\"),\n"
            "        .init(zh: \"未判定\", zhHant: \"未判定\", en: \"Undetermined\"),\n"
            f"        {END}\n"
            "        // 夹在中间的手写条目\n"
            "        .init(zh: \"中和\", zhHant: \"中和\", en: \"Balanced\"),\n"
            "    ]\n"))

    def test_zone_at_array_tail_last_entry_has_no_comma(self):
        src = (
            "    static let demo: [Term] = [\n"
            "        .init(zh: \"甲\", zhHant: \"甲\", en: \"Jia\"),\n"
            "        .init(zh: \"乙\", zhHant: \"乙\", en: \"Yi\"),\n"
            "    ]\n")
        self.path.write_text(src, encoding="utf-8")
        out = gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia"), ("乙", "乙", "Yi")))
        self.assertIn('en: "Jia"),\n', out)
        self.assertIn('en: "Yi")\n', out)   # 区后一行即 `]`:最后一条不带逗号
        self.assertNotIn('en: "Yi"),\n', out)

    def test_trailing_comment_on_entry_is_kept(self):
        src = (
            "    static let demo: [Term] = [\n"
            "        .init(zh: \"甲\", zhHant: \"甲\", en: \"Jia\"),  // 行尾注\n"
            "    ]\n")
        self.path.write_text(src, encoding="utf-8")
        out = gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))
        self.assertIn('.init(zh: "甲", zhHant: "甲", en: "Jia")  // 行尾注\n', out)

    def test_anchor_must_be_unique(self):
        src = "    static let demo: [Term] = [\n    ]\n" * 2
        self.path.write_text(src, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "命中 2 处"):
            gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))


class RenderExistingZoneTest(unittest.TestCase):
    """已有生成区(正常写回路径)。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "BaziTerms.swift"

    def _src(self, body: str, tail: bool = True) -> str:
        after = "    ]\n" if tail else '        .init(zh: "手写", zhHant: "手寫", en: "Hand")\n    ]\n'
        return ("    static let demo: [Term] = [\n"
                f"        {BEGIN}: demo\n{body}"
                f"        {END}\n{after}")

    def test_idempotent_and_comments_anchored_to_entries(self):
        entries = _terms(("甲", "甲", "Jia"), ("乙", "乙", "Yi"))
        once = gen.render(self._src(""), _term_zone(self.path), entries)
        twice = gen.render(once, _term_zone(self.path), entries)
        self.assertEqual(once, twice)
        self.assertEqual(once.count(BEGIN), 1)
        self.assertEqual(once.count(END), 1)

    def test_entry_text_follows_backend_and_comments_survive(self):
        """手改生成区的条目值会被改回后端值;条目上方 / 行尾注释按条目键保留。"""
        src = self._src(
            "        // 分组甲\n"
            '        .init(zh: "甲", zhHant: "手改", en: "Hand-edited"),  // 行尾注\n'
            '        .init(zh: "乙", zhHant: "乙", en: "Yi")\n'
            "        // 区尾悬空注释(跟在最后一条目之后)\n")
        out = gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia"), ("乙", "乙", "Yi")))
        self.assertIn('        // 分组甲\n        .init(zh: "甲", zhHant: "甲", en: "Jia"),  // 行尾注\n', out)
        self.assertNotIn("手改", out)
        self.assertNotIn("Hand-edited", out)
        self.assertTrue(out.endswith(
            '        .init(zh: "乙", zhHant: "乙", en: "Yi")\n'
            "        // 区尾悬空注释(跟在最后一条目之后)\n"
            f"        {END}\n    ]\n"), out)

    def test_backend_order_wins(self):
        src = self._src(
            '.init(zh: "甲", zhHant: "甲", en: "Jia"),\n'
            '        .init(zh: "乙", zhHant: "乙", en: "Yi")\n')
        out = gen.render(src, _term_zone(self.path), _terms(("乙", "乙", "Yi"), ("甲", "甲", "Jia")))
        self.assertLess(out.index('zh: "乙"'), out.index('zh: "甲"'))

    def test_zone_followed_by_handwritten_entry_keeps_commas(self):
        src = self._src(
            '.init(zh: "甲", zhHant: "甲", en: "Jia"),\n'
            '        .init(zh: "乙", zhHant: "乙", en: "Yi")\n', tail=False)
        out = gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia"), ("乙", "乙", "Yi")))
        self.assertIn('en: "Yi"),\n' + f"        {END}\n", out)   # 区后不是 `]`:每条都带逗号
        self.assertIn('en: "Hand")\n    ]\n', out)                # 手写区一字不动

    def test_blank_lines_in_zone_are_not_kept(self):
        src = self._src('.init(zh: "甲", zhHant: "甲", en: "Jia"),\n\n')
        out = gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))
        self.assertNotIn("\n\n", out)

    def test_unknown_line_in_zone_fails(self):
        src = self._src("        let stray = 1\n")
        with self.assertRaisesRegex(ValueError, "不认识的行"):
            gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))

    def test_dangling_comment_before_any_entry_fails(self):
        src = self._src("        // 上面没有条目可锚定\n")
        with self.assertRaisesRegex(ValueError, "注释悬空"):
            gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))

    def test_entry_absent_from_backend_fails_even_without_comment(self):
        """生成区里的条目在后端表已不存在(后端删词 / 有人手写进生成区):写回会抹掉这行 →
        显式报错,不静默删。"""
        src = self._src(
            '.init(zh: "甲", zhHant: "甲", en: "Jia"),\n'
            '        .init(zh: "手写", zhHant: "手寫", en: "Hand")\n')
        with self.assertRaisesRegex(ValueError, "后端表已不存在的条目.*手写"):
            gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))

    def test_comment_of_entry_dropped_from_backend_fails(self):
        """条目从后端消失且带注释:同样报错(不静默丢注释 / 不静默删行)。"""
        src = self._src('        // 即将消失\n        .init(zh: "乙", zhHant: "乙", en: "Yi")\n')
        with self.assertRaisesRegex(ValueError, "后端表已不存在的条目.*乙"):
            gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))

    def test_duplicate_generated_keys_fail(self):
        with self.assertRaisesRegex(ValueError, "键重复"):
            gen.render(self._src(""), _term_zone(self.path),
                       _terms(("甲", "甲", "Jia"), ("甲", "甲", "Jia")))

    def test_begin_not_unique_fails(self):
        src = self._src("")
        with self.assertRaisesRegex(ValueError, "BEGIN 不唯一"):
            gen.render(src + src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))

    def test_missing_end_does_not_swallow_next_zone_begin(self):
        """END 标记不带区名:本区 END 被删时首个 END 其实是下一区的——必须报错,
        不能把下一区的 BEGIN 行当注释吞掉后照常写回。"""
        src = ("    static let demo: [Term] = [\n"
               f"        {BEGIN}: demo\n"
               '        .init(zh: "甲", zhHant: "甲", en: "Jia")\n'
               "    ]\n"
               "    static let other: [Term] = [\n"
               f"        {BEGIN}: other\n"
               '        .init(zh: "乙", zhHant: "乙", en: "Yi")\n'
               f"        {END}\n"
               "    ]\n")
        with self.assertRaisesRegex(ValueError, "END 缺失"):
            gen.render(src, _term_zone(self.path), _terms(("甲", "甲", "Jia")))


class SplitTrailingTest(unittest.TestCase):
    def test_splits_comment_outside_string(self):
        self.assertEqual(gen._split_trailing('        .init(zh: "甲")  // 注'),
                         ('        .init(zh: "甲")', "  // 注"))

    def test_double_slash_inside_string_is_not_a_comment(self):
        line = '        .init(zh: "甲", zhHant: "甲", en: "a // b")'
        self.assertEqual(gen._split_trailing(line), (line, None))

    def test_escaped_quote_does_not_end_string(self):
        line = '        static let x = "a\\"b // c"  // 真注释'
        code, trailing = gen._split_trailing(line)
        self.assertEqual(code, '        static let x = "a\\"b // c"')
        self.assertEqual(trailing, "  // 真注释")

    def test_no_whitespace_before_slashes_is_not_a_comment(self):
        line = "        static let x = a//b"
        self.assertEqual(gen._split_trailing(line), (line, None))


class ConstNameTest(unittest.TestCase):
    def test_product_const_name(self):
        self.assertEqual(gen._product_const_name("com.qicompass.deep_analysis.single"), "deepAnalysisSingle")
        self.assertEqual(gen._product_const_name("com.qicompass.compatibility.single"), "compatibilitySingle")

    def test_product_const_name_rejects_other_prefix(self):
        with self.assertRaisesRegex(ValueError, "不以 'com.qicompass.' 开头"):
            gen._product_const_name("com.other.deep.single")

    def test_camel(self):
        self.assertEqual(gen._camel("bazi_deep"), "baziDeep")
        self.assertEqual(gen._camel("compatibility"), "compatibility")
        self.assertEqual(gen._camel("ask5_pack.v2"), "ask5PackV2")
        for bad in ("deep..single", "deep_.single", "2024_pack", "Deep_Single", "_deep", "deep_"):
            with self.assertRaises(ValueError, msg=bad):
                gen._camel(bad)


class ReadSwiftSourceTest(unittest.TestCase):
    def test_rejects_cr(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "X.swift"
            p.write_bytes(b"a\r\nb\r\n")
            with self.assertRaisesRegex(ValueError, "含 CR"):
                gen.read_swift_source(p)

    def test_plain_lf_passes_through(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "X.swift"
            p.write_text("a\nb\n", encoding="utf-8")
            self.assertEqual(gen.read_swift_source(p), "a\nb\n")


class ModuleImportSideEffectTest(unittest.TestCase):
    def test_importing_module_does_not_load_backend(self):
        """生成区机制是纯 stdlib:import 本模块不切 venv、不加载 backend 的 `app` 包
        (否则无 venv 的环境连单测都跑不了——2026-12-04 双 review 前它确实在 import 期加载)。"""
        self.assertFalse(any(m == "app" or m.startswith("app.") for m in sys.modules),
                         sorted(m for m in sys.modules if m == "app" or m.startswith("app.")))


if __name__ == "__main__":
    unittest.main()
