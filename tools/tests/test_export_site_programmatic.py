"""tools/export_site_programmatic.py 单测(TASK-37.1 合盘配对;TASK-46.1 生肖类):
55 对、slug、五合 / 相冲表、与 backend 判定一致、--check 模式;zodiac.json 的 12 生肖 /
1924–2043 年份表(任务书顶部对照表做金标准)/ 2026 · 2027 年份页数据,以及各类结构异常的报错。

运行:python3 -m unittest discover -s tools/tests(check-self 同款,cwd=tools)。
与 backend 比对的用例经 tools/backend_python.py 拿 venv 解释器(同 check_sku_sync:
venv 缺失显式 FAIL,不静默跳过)。
"""

from __future__ import annotations

import copy
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import export_site_programmatic as exp

STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
SLUGS = ["rat", "ox", "tiger", "rabbit", "dragon", "snake",
         "horse", "goat", "monkey", "rooster", "dog", "pig"]


def _terms() -> dict:
    return json.loads(exp.TERMS_JSON.read_text(encoding="utf-8"))


def _data() -> dict:
    return json.loads((exp.SITE / "src" / "data" / "compat-pairs.json").read_text(encoding="utf-8"))


def _zodiac() -> dict:
    return json.loads((exp.SITE / "src" / "data" / "zodiac.json").read_text(encoding="utf-8"))


def _venv_json(code: str, payload) -> object:
    """经 backend venv 执行一行式查询,走被测的 exp.run_backend(解释器定位 / 报错口径同生产;
    backend 路径按既有写法用 %r 填进源码)。venv 缺失时 run_backend 抛 ValueError = 测试失败,不 skip。"""
    return exp.run_backend(code, json.dumps(payload, ensure_ascii=False))


class PairShapeTest(unittest.TestCase):
    def test_stem_order_matches_canonical_ten(self):
        self.assertEqual(exp.stem_order(), STEMS)

    def test_fifty_five_pairs_unique_slugs_in_stem_order_with_ten_self_pairs(self):
        slugs = exp.stem_slugs(exp.stem_order(), _terms())
        pairs = exp.pair_slugs(exp.stem_order(), slugs)
        self.assertEqual(len(pairs), 55)
        self.assertEqual(len({slug for slug, _, _ in pairs}), 55, "slug 唯一")
        self.assertEqual(sum(1 for _, a, b in pairs if a == b), 10, "10 对自配对")
        for slug, a, b in pairs:
            ia, ib = STEMS.index(a), STEMS.index(b)
            self.assertLessEqual(ia, ib, f"{slug} 不是正序(a 应按天干顺序排在 b 之前)")
            self.assertEqual(slug, f"{slugs[a]}-and-{slugs[b]}")
        self.assertEqual(pairs[0][0], "jia-wood-and-jia-wood")
        self.assertEqual(pairs[9][0], "jia-wood-and-gui-water")

    def test_stem_slugs_rejects_mismatched_terms(self):
        with self.assertRaises(ValueError):
            exp.stem_slugs(STEMS, {"groups": {"heavenlyStems": {s: {"path": "/x"} for s in STEMS[:9]}}})


class StemTablesTest(unittest.TestCase):
    """五合与 site/src/lib/daymaster.mjs 的 STEM_COMBINE 必须是同一张表(两侧单一事实源比对)。"""

    def test_combine_matches_daymaster_mjs(self):
        src = exp.DAYMASTER_MJS.read_text(encoding="utf-8")
        m = re.search(r"STEM_COMBINE\s*=\s*\{([^}]*)\}", src)
        self.assertIsNotNone(m, "daymaster.mjs 里找不到 STEM_COMBINE")
        # mjs 里键不加引号(甲: "己"),值加引号
        site_table = dict(re.findall(r'([甲乙丙丁戊己庚辛壬癸])\s*:\s*"([^"]+)"', m.group(1)))
        self.assertEqual(exp.STEM_COMBINE, site_table)
        self.assertEqual(len(exp.STEM_COMBINE), 10)

    def test_combine_and_clash_are_symmetric_and_disjoint(self):
        for a, b in exp.STEM_COMBINE.items():
            self.assertEqual(exp.STEM_COMBINE[b], a, f"五合不对称:{a}→{b}")
        for a, b in exp.STEM_CLASH.items():
            self.assertEqual(exp.STEM_CLASH[b], a, f"相冲不对称:{a}→{b}")
            self.assertNotEqual(exp.STEM_COMBINE[a], b, f"{a}/{b} 既五合又相冲")
        # 戊己居中无冲;四组相冲
        self.assertNotIn("戊", exp.STEM_CLASH)
        self.assertNotIn("己", exp.STEM_CLASH)
        self.assertEqual(len(exp.STEM_CLASH), 8)


class ExportedDataTest(unittest.TestCase):
    def test_json_shape_and_flags(self):
        data = _data()
        self.assertEqual(data["stemOrder"], STEMS)
        pairs = data["pairs"]
        self.assertEqual(len(pairs), 55)
        for p in pairs:
            self.assertEqual(set(p), {
                "slug", "stemA", "stemB", "elementA", "elementB", "tenGodAtoB", "tenGodBtoA",
                "dayMasterRelation", "generatingDirection", "controllingDirection", "stemCombine", "stemClash"})
            self.assertIn(p["dayMasterRelation"], ("同气", "相生", "相克"))
            same = p["dayMasterRelation"] == "同气"
            self.assertEqual(p["generatingDirection"] is None, same or p["dayMasterRelation"] == "相克")
            self.assertEqual(p["controllingDirection"] is None, same or p["dayMasterRelation"] == "相生")
            if p["stemA"] == p["stemB"]:
                self.assertFalse(p["stemCombine"] and p["stemClash"], "自配对既不合也不冲")
                self.assertEqual(p["tenGodAtoB"], "比肩")

    def test_five_combinations_and_four_clashes_present(self):
        pairs = _data()["pairs"]
        combined = {frozenset((p["stemA"], p["stemB"])) for p in pairs if p["stemCombine"]}
        clashed = {frozenset((p["stemA"], p["stemB"])) for p in pairs if p["stemClash"]}
        self.assertEqual(len(combined), 5)
        self.assertEqual(len(clashed), 4)
        self.assertIn(frozenset("甲己"), combined)
        self.assertIn(frozenset("甲庚"), clashed)

    def test_relation_matches_backend_function(self):
        """compat-pairs.json 的 dayMasterRelation 与 backend _assess_day_master 逐对一致。"""
        pairs = _data()["pairs"]
        code = (
            "import json,sys; sys.path.insert(0, %r); "
            "from app.engine.compatibility import _assess_day_master; "
            "print(json.dumps([_assess_day_master(a,b) for a,b in json.loads(sys.argv[1])], ensure_ascii=False))"
        ) % str(exp.BACKEND)
        env = {"JWT_SECRET_KEY": "unit-test-only", "PATH": "/usr/bin:/bin"}
        proc = subprocess.run(
            [*exp.backend_python_cmd(), "-c", code,
             json.dumps([[p["stemA"], p["stemB"]] for p in pairs], ensure_ascii=False)],
            capture_output=True, text=True, timeout=120, env=env)
        self.assertEqual(proc.returncode, 0, f"backend venv 不可用或查表失败:{proc.stderr[-400:]}")
        self.assertEqual(json.loads(proc.stdout), [p["dayMasterRelation"] for p in pairs])

    def test_render_is_deterministic_and_trailing_newline(self):
        """重算两次字节相同(排序 / 缩进 / 字典序都不得随进程漂移),且等于入库文件。"""
        first = exp.render(exp.build_compat_pairs())
        second = exp.render(exp.build_compat_pairs())
        self.assertEqual(first, second)
        self.assertEqual(first, (exp.SITE / "src" / "data" / "compat-pairs.json").read_text(encoding="utf-8"))
        self.assertTrue(first.endswith("\n"))

    def test_unknown_ten_god_from_backend_is_rejected(self):
        """backend 返回的十神不在 terms.json tenGods 内 → 导出直接抛错(不等 Astro 构建才炸)。"""
        stems = exp.stem_order()
        slugs = exp.stem_slugs(stems, _terms())
        bogus = {"elementA": "木", "elementB": "土", "tenGodAtoB": "偏财星", "tenGodBtoA": "正官",
                 "dayMasterRelation": "相克", "generatingDirection": None, "controllingDirection": "A"}
        with mock.patch.object(exp, "backend_facts", return_value=[dict(bogus) for _ in range(55)]):
            with self.assertRaisesRegex(ValueError, "偏财星"):
                exp.build_compat_pairs()


class CheckModeTest(unittest.TestCase):
    def test_check_passes_on_committed_file(self):
        proc = subprocess.run(
            [sys.executable, str(Path(exp.__file__)), "--check"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_check_fails_on_tampered_file(self):
        with tempfile.TemporaryDirectory() as td:
            site = Path(td)
            (site / "src" / "data").mkdir(parents=True)
            out = site / "src" / "data" / "compat-pairs.json"
            data = _data()
            data["pairs"][0]["dayMasterRelation"] = "相克"
            out.write_text(exp.render(data), encoding="utf-8")
            with mock.patch.object(exp, "SITE", site), mock.patch.object(sys, "argv", ["x", "--check"]):
                self.assertEqual(exp.main(), 1, "被手改过的文件 --check 必须非零退出")

    def test_check_fails_when_output_missing(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "src" / "data").mkdir(parents=True)
            with mock.patch.object(exp, "SITE", Path(td)), mock.patch.object(sys, "argv", ["x", "--check"]):
                self.assertEqual(exp.main(), 1, "输出文件不存在时 --check 必须非零退出(不能当成一致)")

    def test_bad_args_is_script_error(self):
        with mock.patch.object(sys, "argv", ["x", "--bogus"]):
            self.assertEqual(exp.main(), 2)


# ===== zodiac 类(TASK-46.1)=====

# 任务书 docs/tasks/TASK-46-site-zodiac-pages.md 顶部「按立春换年」对照表(按引擎实算,
# 页面里的这类数字一律来自导出数据;对不上先怀疑算法,不改金标准)
GOLDEN_YEARS = {
    2026: ("丙午", "horse", "天河水", "2026-02-04T04:02", "2026-02-03T20:02", "2026-02-17"),
    2027: ("丁未", "goat", "天河水", "2027-02-04T09:46", "2027-02-04T01:46", "2027-02-06"),
    2028: ("戊申", "monkey", "大驿土", "2028-02-04T15:31", "2028-02-04T07:31", "2028-01-26"),
}
ANIMAL_FIELDS = {"slug", "en", "zh", "zhHant", "branch", "element", "elementZh", "polarity",
                 "hideGan", "month", "hour", "friends", "clash"}


class ZodiacAnimalsTest(unittest.TestCase):
    def test_twelve_animals_in_zhi_order(self):
        animals = _zodiac()["animals"]
        self.assertEqual([a["slug"] for a in animals], SLUGS)
        self.assertEqual([a["en"] for a in animals], [s.capitalize() for s in SLUGS])
        self.assertEqual([a["branch"] for a in animals], list(BRANCHES))
        self.assertEqual([a["zh"] for a in animals], list("鼠牛虎兔龙蛇马羊猴鸡狗猪"))
        self.assertEqual([a["zhHant"] for a in animals], list("鼠牛虎兔龍蛇馬羊猴雞狗豬"))
        for a in animals:
            self.assertEqual(set(a), ANIMAL_FIELDS, a["slug"])

    def test_element_polarity_hidden_stems_month_hour(self):
        by = {a["branch"]: a for a in _zodiac()["animals"]}
        self.assertEqual(
            (by["子"]["element"], by["子"]["elementZh"], by["子"]["polarity"], by["子"]["hideGan"],
             by["子"]["month"], by["子"]["hour"]),
            ("water", "水", "yang", ["癸"], 11, {"start": "23:00", "end": "01:00"}))
        self.assertEqual(
            (by["寅"]["element"], by["寅"]["elementZh"], by["寅"]["polarity"], by["寅"]["hideGan"],
             by["寅"]["month"], by["寅"]["hour"]),
            ("wood", "木", "yang", ["甲", "丙", "戊"], 1, {"start": "03:00", "end": "05:00"}))
        self.assertEqual(
            (by["未"]["element"], by["未"]["elementZh"], by["未"]["polarity"], by["未"]["hideGan"],
             by["未"]["month"], by["未"]["hour"]),
            ("earth", "土", "yin", ["己", "丁", "乙"], 6, {"start": "13:00", "end": "15:00"}))
        # 阴阳 = 地支序号奇偶;月份 寅 = 1 … 丑 = 12;时辰两小时一档、子时跨午夜
        self.assertEqual([a["polarity"] for a in by.values()], ["yang", "yin"] * 6)
        self.assertEqual([by[z]["month"] for z in BRANCHES], [11, 12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        for i, z in enumerate(BRANCHES):
            start = (i * 2 + 23) % 24
            self.assertEqual(by[z]["hour"], {"start": f"{start:02d}:00", "end": f"{(start + 2) % 24:02d}:00"}, z)
        # 五行键与 terms.json fiveElements 对得上(elementZh 是术语键,en 小写 = element)
        five = _terms()["groups"]["fiveElements"]
        for a in by.values():
            self.assertEqual(five[a["elementZh"]]["en"].lower(), a["element"], a["slug"])

    def test_friends_and_clash_are_terms_branch_relations_verbatim(self):
        """好朋友(六合 1 + 三合 2)/ 需磨合(六冲 1)直接取 terms.json branchRelations,不重算。"""
        rel = _terms()["groups"]["branchRelations"]
        for a in _zodiac()["animals"]:
            self.assertEqual(a["friends"], rel[a["branch"]]["friends"], a["slug"])
            self.assertEqual(a["clash"], rel[a["branch"]]["clash"], a["slug"])
            self.assertEqual(len(a["friends"]), 3)
            self.assertNotIn(a["branch"], a["friends"])

    def test_backend_name_tables_reach_the_export(self):
        """三张生肖名表来自 backend pillars(表改名 / 改字而没重导出,这里就报)。"""
        code = ("import json,sys; sys.path.insert(0, %r); "
                "from app.engine.pillars import ZODIAC_NAME, ZODIAC_NAME_ZH, ZODIAC_NAME_ZH_HANT; "
                "print(json.dumps({z: [ZODIAC_NAME[z], ZODIAC_NAME_ZH[z], ZODIAC_NAME_ZH_HANT[z]] "
                "for z in '子丑寅卯辰巳午未申酉戌亥'}, ensure_ascii=False))") % str(exp.BACKEND)
        backend = _venv_json(code, None)
        for a in _zodiac()["animals"]:
            self.assertEqual([a["en"], a["zh"], a["zhHant"]], backend[a["branch"]], a["slug"])


class ZodiacYearsTest(unittest.TestCase):
    def test_year_table_shape(self):
        years = _zodiac()["years"]
        self.assertEqual([y["year"] for y in years], list(range(1924, 2044)), "120 年连续")
        self.assertEqual((years[0]["yearPillar"], years[-1]["yearPillar"]), ("甲子", "癸亥"))
        counts = Counter(y["animal"] for y in years)
        self.assertEqual(set(counts.values()), {10}, "每个生肖 10 行")
        self.assertEqual(set(counts), set(SLUGS))
        nayin_terms = _terms()["groups"]["nayin"]
        for y in years:
            self.assertEqual(set(y), {"year", "animal", "yearPillar", "branch", "nayin",
                                      "lichun", "lichunUtc", "springFestival"}, y["year"])
            self.assertEqual(SLUGS.index(y["animal"]), BRANCHES.index(y["branch"]), y)
            self.assertEqual(y["yearPillar"][1], y["branch"], y)
            self.assertIn(y["nayin"], nayin_terms, y)
            self.assertRegex(y["lichun"], r"^\d{4}-02-0[3-5]T\d{2}:\d{2}$", y)
            self.assertRegex(y["springFestival"], r"^\d{4}-0[12]-\d{2}$", y)
        for a, b in zip(years, years[1:]):
            self.assertLess(a["lichun"], b["lichun"])
            self.assertLess(a["springFestival"], b["springFestival"])

    def test_year_table_golden_values_from_task_book(self):
        """任务书顶部对照表:2026 / 2027 / 2028 的立春(北京时间)与春节;UTC = 减 8 小时。"""
        by = {y["year"]: y for y in _zodiac()["years"]}
        for year, (gz, animal, nayin, lichun, utc, spring) in GOLDEN_YEARS.items():
            row = by[year]
            self.assertEqual(
                (row["yearPillar"], row["animal"], row["nayin"], row["lichun"], row["lichunUtc"],
                 row["springFestival"]),
                (gz, animal, nayin, lichun, utc, spring), year)
        # 立春落在 2 月 5 日的年份(1924 / 1980):年柱不许再偏一年(旧 year_pillar_ganzhi 锚点的坑)
        self.assertEqual((by[1924]["yearPillar"], by[1924]["lichun"]), ("甲子", "1924-02-05T09:49"))
        self.assertEqual((by[1980]["yearPillar"], by[1980]["lichun"]), ("庚申", "1980-02-05T00:09"))

    def test_year_pillars_match_backend_function(self):
        """years[].yearPillar 与 backend pillars.year_pillar_ganzhi 逐年一致。"""
        code = ("import json,sys; sys.path.insert(0, %r); "
                "from app.engine.pillars import year_pillar_ganzhi; "
                "print(json.dumps([year_pillar_ganzhi(y) for y in json.loads(sys.argv[1])]))") % str(exp.BACKEND)
        years = [y["year"] for y in _zodiac()["years"]]
        self.assertEqual(_venv_json(code, years), [y["yearPillar"] for y in _zodiac()["years"]])


class ZodiacYearPagesTest(unittest.TestCase):
    REL_2026 = {"rat": ["六冲"], "ox": ["相害"], "tiger": ["三合"], "rabbit": [], "dragon": [],
                "snake": [], "horse": ["本命"], "goat": ["六合"], "monkey": [], "rooster": [],
                "dog": ["三合"], "pig": []}
    REL_2027 = {"rat": ["相害"], "ox": ["六冲", "相刑"], "tiger": [], "rabbit": ["三合"],
                "dragon": [], "snake": [], "horse": ["六合"], "goat": ["本命"], "monkey": [],
                "rooster": [], "dog": ["相刑"], "pig": ["三合"]}

    def test_golden_start_end_and_slugs(self):
        pages = {p["year"]: p for p in _zodiac()["yearPages"]}
        self.assertEqual(sorted(pages), [2026, 2027])
        p26, p27 = pages[2026], pages[2027]
        self.assertEqual(p26["slug"], "year-of-the-horse-2026")
        self.assertEqual((p26["yearPillar"], p26["nayin"], p26["startsAt"], p26["endsAt"]),
                         ("丙午", "天河水", "2026-02-04T04:02", "2027-02-04T09:46"))
        self.assertEqual((p26["startsAtUtc"], p26["endsAtUtc"]), ("2026-02-03T20:02", "2027-02-04T01:46"))
        self.assertEqual(p27["slug"], "year-of-the-goat-2027")
        self.assertEqual((p27["yearPillar"], p27["startsAt"], p27["endsAt"]),
                         ("丁未", "2027-02-04T09:46", "2028-02-04T15:31"))
        self.assertEqual((p26["en"], p26["zh"], p26["zhHant"], p26["springFestival"]),
                         ("Horse", "马", "馬", "2026-02-17"))

    def test_relations_of_each_animal_with_the_year_branch(self):
        pages = {p["year"]: p for p in _zodiac()["yearPages"]}
        for year, expected in ((2026, self.REL_2026), (2027, self.REL_2027)):
            rows = pages[year]["relations"]
            self.assertEqual([r["branch"] for r in rows], list(BRANCHES), year)
            self.assertEqual([r["animal"] for r in rows], SLUGS, year)
            self.assertEqual({r["animal"]: r["relations"] for r in rows}, expected, year)
            for r in rows:
                self.assertEqual(set(r), {"branch", "animal", "relations"})

    def test_relations_match_backend_relations_between(self):
        code = ("import json,sys; sys.path.insert(0, %r); "
                "from app.engine.branch_relations import relations_between; "
                "print(json.dumps([[relations_between(z, yb) for z in '子丑寅卯辰巳午未申酉戌亥'] "
                "for yb in json.loads(sys.argv[1])], ensure_ascii=False))") % str(exp.BACKEND)
        pages = _zodiac()["yearPages"]
        self.assertEqual(_venv_json(code, [p["branch"] for p in pages]),
                         [[r["relations"] for r in p["relations"]] for p in pages])

    def test_year_pages_consistent_with_year_table(self):
        years = {y["year"]: y for y in _zodiac()["years"]}
        for p in _zodiac()["yearPages"]:
            row = years[p["year"]]
            self.assertEqual((p["startsAt"], p["yearPillar"], p["nayin"], p["springFestival"]),
                             (row["lichun"], row["yearPillar"], row["nayin"], row["springFestival"]))
            self.assertEqual(years[p["year"] + 1]["lichun"], p["endsAt"], "止点 = 次年立春")


class ZodiacBuildTest(unittest.TestCase):
    """build_zodiac 的确定性与各类结构异常:查表失败 / 未知地支 / backend 结构不符 → 报错点名,
    不用默认值兜底。异常用例在真实 backend 返回值上改一处,不手造整份数据。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = exp.zodiac_facts(exp.ZODIAC_YEARS, exp.ZODIAC_YEAR_PAGES)
        cls.terms = _terms()

    def _build(self, facts=None, terms=None):
        # is None 判断而不是 or:传 {} 这类假值就是要测「空结构」,不能被真数据顶替
        facts = self.facts if facts is None else facts
        terms = self.terms if terms is None else terms
        with mock.patch.object(exp, "zodiac_facts", return_value=facts), \
                mock.patch.object(exp, "load_terms", return_value=terms):
            return exp.build_zodiac()

    def _mutated(self, part: str, index: int, **changes):
        facts = copy.deepcopy(self.facts)
        facts[part][index].update(changes)
        return facts

    def test_render_is_deterministic_and_trailing_newline(self):
        first = exp.render(exp.build_zodiac())
        second = exp.render(exp.build_zodiac())
        self.assertEqual(first, second)
        self.assertEqual(first, (exp.SITE / "src" / "data" / "zodiac.json").read_text(encoding="utf-8"))
        self.assertTrue(first.endswith("\n"))
        self.assertEqual(list(json.loads(first)), ["_meta", "animals", "years", "yearPages"])

    def test_unknown_branch_from_backend_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "未知地支"):
            self._build(self._mutated("animals", 0, branch="X"))
        with self.assertRaisesRegex(ValueError, "未知地支"):
            self._build(self._mutated("years", 0, branch="X", yearPillar="甲X"))
        with self.assertRaisesRegex(ValueError, "未知地支"):
            self._build(self._mutated("yearPages", 0, branch="X", yearPillar="丙X"))

    def test_year_pillar_branch_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "年柱"):
            self._build(self._mutated("years", 0, yearPillar="甲丑"))

    def test_nayin_missing_from_terms_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "不在 terms.json nayin"):
            self._build(self._mutated("years", 0, nayin="不存在音"))

    def test_animal_count_and_year_range_from_backend_are_checked(self):
        """zodiac_facts 对 backend 返回的条数 / 年份范围逐项把关(少一条、少一年都点名)。"""
        def facts_from(run_backend_return):
            return mock.patch.object(exp, "run_backend", return_value=run_backend_return)

        facts = copy.deepcopy(self.facts)
        facts["animals"].pop()
        with facts_from(facts), self.assertRaisesRegex(ValueError, "生肖条数"):
            exp.zodiac_facts(exp.ZODIAC_YEARS, exp.ZODIAC_YEAR_PAGES)
        facts = copy.deepcopy(self.facts)
        facts["years"].pop()
        with facts_from(facts), self.assertRaisesRegex(ValueError, "连续 120 行"):
            exp.zodiac_facts(exp.ZODIAC_YEARS, exp.ZODIAC_YEAR_PAGES)
        facts = copy.deepcopy(self.facts)
        facts["years"][0]["year"] = 1925
        with facts_from(facts), self.assertRaisesRegex(ValueError, "连续 120 行"):
            exp.zodiac_facts(exp.ZODIAC_YEARS, exp.ZODIAC_YEAR_PAGES)
        facts = copy.deepcopy(self.facts)
        facts["yearPages"][0]["year"] = 2024  # 不在登记的年份页年份里
        with self.assertRaisesRegex(ValueError, "年份页年份应恰为"):
            self._build(facts)
        with self.assertRaisesRegex(ValueError, "起止颠倒"):
            exp.zodiac_facts((2043, 1924), ())  # 起止颠倒:不发子进程就报
        with facts_from({"animals": [], "years": [], "yearPages": []}):
            with self.assertRaisesRegex(ValueError, "连续 1 行"):
                exp.zodiac_facts((1924, 1924), (1924,))
        with facts_from({"animals": [], "years": []}):  # 缺 yearPages 键
            with self.assertRaisesRegex(ValueError, "结构异常"):
                exp.zodiac_facts((1924, 1924), (1924,))
        with facts_from({"animals": ["x"], "years": [1], "yearPages": [None]}):
            with self.assertRaisesRegex(ValueError, "对象列表"):
                exp.zodiac_facts((1924, 1924), (1924,))

    def test_backend_failure_propagates_as_value_error(self):
        """backend 子进程非零退出(如 pillars 表改坏)→ ValueError,不吞、不出半份数据。"""
        fake = subprocess.CompletedProcess(["x"], 1, stdout="", stderr="Traceback… ValueError: 未知年柱地支: 'X'")
        with mock.patch.object(exp, "backend_python_cmd", return_value=["/venv/bin/python"]), \
                mock.patch.object(exp.subprocess, "run", return_value=fake):
            with self.assertRaisesRegex(ValueError, "未知年柱地支"):
                exp.zodiac_facts(exp.ZODIAC_YEARS, exp.ZODIAC_YEAR_PAGES)
            with mock.patch.object(exp.subprocess, "run", return_value=subprocess.CompletedProcess(["x"], 0, stdout="not json", stderr="")):
                with self.assertRaisesRegex(ValueError, "不是 JSON"):
                    exp.zodiac_facts(exp.ZODIAC_YEARS, exp.ZODIAC_YEAR_PAGES)

    def test_terms_without_branch_relations_or_nayin_is_rejected(self):
        terms = copy.deepcopy(self.terms)
        del terms["groups"]["branchRelations"]["子"]
        with self.assertRaisesRegex(ValueError, "branchRelations"):
            self._build(terms=terms)
        terms = copy.deepcopy(self.terms)
        terms["groups"]["branchRelations"]["子"]["friends"] = ["丑", "辰"]
        with self.assertRaisesRegex(ValueError, "结构异常"):
            self._build(terms=terms)
        terms = copy.deepcopy(self.terms)
        del terms["groups"]["nayin"]
        with self.assertRaisesRegex(ValueError, "groups.nayin"):
            self._build(terms=terms)
        terms = copy.deepcopy(self.terms)
        terms["groups"]["branchRelations"]["子"] = "丑辰申"  # 不是对象:不能等到 .get 才 AttributeError
        with self.assertRaisesRegex(ValueError, "结构异常"):
            self._build(terms=terms)
        terms = copy.deepcopy(self.terms)
        terms["groups"]["branchRelations"]["子"]["clash"] = ["午"]  # 需磨合应是单个地支
        with self.assertRaisesRegex(ValueError, "结构异常"):
            self._build(terms=terms)

    def test_relation_labels_must_be_canonical(self):
        facts = copy.deepcopy(self.facts)
        facts["yearPages"][0]["relations"][0]["relations"] = ["相刑", "六冲"]  # 顺序不对
        with self.assertRaisesRegex(ValueError, "关系标签异常"):
            self._build(facts)
        facts = copy.deepcopy(self.facts)
        facts["yearPages"][0]["relations"][1]["relations"] = ["自刑"]  # 未登记的标签
        with self.assertRaisesRegex(ValueError, "关系标签异常"):
            self._build(facts)
        facts = copy.deepcopy(self.facts)
        facts["yearPages"][0]["relations"][0]["relations"] = ["本命"]  # 非同支却标本命
        with self.assertRaisesRegex(ValueError, "关系标签异常"):
            self._build(facts)
        facts = copy.deepcopy(self.facts)
        facts["yearPages"][0]["relations"][0] = "子"  # 条目不是对象:点名,不是 AttributeError 裸栈
        with self.assertRaisesRegex(ValueError, "relations 应为子→亥 12 条"):
            self._build(facts)

    def test_mirrored_relation_labels_match_backend(self):
        """导出脚本里的 RELATION_LABELS 是 backend PAIR_RELATION_ORDER 的镜像,两侧须相等。"""
        code = ("import json,sys; sys.path.insert(0, %r); "
                "from app.engine.branch_relations import PAIR_RELATION_ORDER; "
                "print(json.dumps(list(PAIR_RELATION_ORDER), ensure_ascii=False))") % str(exp.BACKEND)
        self.assertEqual(list(exp.RELATION_LABELS), _venv_json(code, None))

    def test_summary_registered_for_every_category(self):
        self.assertEqual(set(exp.SUMMARIES), set(exp.CATEGORIES))
        for name, fn_name in exp.CATEGORIES.items():
            self.assertTrue(callable(getattr(exp, fn_name, None)), fn_name)
        data = _zodiac()
        self.assertEqual(exp.SUMMARIES["zodiac"](data), "12 生肖 / 120 年 / 2 个年份页")


class ZodiacCheckModeTest(unittest.TestCase):
    def test_check_fails_on_tampered_zodiac_json(self):
        data = _zodiac()
        data["years"][0]["yearPillar"] = "癸亥"  # 手改回旧锚点的错值
        with tempfile.TemporaryDirectory() as td:
            site = Path(td)
            (site / "src" / "data").mkdir(parents=True)
            (site / "src" / "data" / "compat-pairs.json").write_text(
                (exp.SITE / "src" / "data" / "compat-pairs.json").read_text(encoding="utf-8"), encoding="utf-8")
            (site / "src" / "data" / "zodiac.json").write_text(exp.render(data), encoding="utf-8")
            with mock.patch.object(exp, "SITE", site), mock.patch.object(sys, "argv", ["x", "--check"]):
                stderr = io.StringIO()
                with mock.patch.object(sys, "stderr", stderr):
                    self.assertEqual(exp.main(), 1, "被手改过的 zodiac.json --check 必须非零退出")
            self.assertIn("zodiac.json 与重算结果不一致", stderr.getvalue())

    def test_check_fails_when_zodiac_json_missing(self):
        with tempfile.TemporaryDirectory() as td:
            site = Path(td)
            (site / "src" / "data").mkdir(parents=True)
            (site / "src" / "data" / "compat-pairs.json").write_text(
                (exp.SITE / "src" / "data" / "compat-pairs.json").read_text(encoding="utf-8"), encoding="utf-8")
            with mock.patch.object(exp, "SITE", site), mock.patch.object(sys, "argv", ["x", "--check"]):
                stderr = io.StringIO()
                with mock.patch.object(sys, "stderr", stderr):
                    self.assertEqual(exp.main(), 1)
            self.assertIn("zodiac.json 不存在", stderr.getvalue())
            self.assertNotIn("compat-pairs.json 不存在", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
