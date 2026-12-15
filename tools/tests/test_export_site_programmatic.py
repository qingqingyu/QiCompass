"""tools/export_site_programmatic.py 单测(TASK-37.1):55 对、slug、五合 / 相冲表、
与 backend 判定一致、--check 模式。

运行:python3 -m unittest discover -s tools/tests(check-self 同款,cwd=tools)。
与 backend 比对的用例经 tools/backend_python.py 拿 venv 解释器(同 check_sku_sync:
venv 缺失显式 FAIL,不静默跳过)。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import export_site_programmatic as exp

STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]


def _terms() -> dict:
    return json.loads(exp.TERMS_JSON.read_text(encoding="utf-8"))


def _data() -> dict:
    return json.loads((exp.SITE / "src" / "data" / "compat-pairs.json").read_text(encoding="utf-8"))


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


if __name__ == "__main__":
    unittest.main()
