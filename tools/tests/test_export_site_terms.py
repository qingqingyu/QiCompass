"""tools/export_site_terms.py 的地支网址段单测(TASK-46.2)。

earthlyBranches.path 自 TASK-46.2 起挂生肖动物名(/zodiac/{animal}),来源是 backend
pillars.py::ZODIAC_NAME 英文名转小写;此前挂拼音(/zodiac/yin)。这里锁:
  - 推导结果 = 12 地支按子→亥对应 rat … pig,且与 zodiac.json animals[].slug 逐支相等
    (两支导出脚本同一张表、同一条小写规则,不许各写一份)
  - 入库的 terms.json 每条 earthlyBranches.path 都是 /zodiac/{animal},没有拼音残留
  - ZODIAC_NAME 缺地支 / 含非字母字符 / 与地支表键集合不等 → ValueError(不回落拼音)
运行:python3 -m unittest discover -s tools/tests(check-self 同款,cwd=tools)。
纯 stdlib + AST,不需要 backend venv。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import export_site_terms as est

BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
ANIMALS = ["rat", "ox", "tiger", "rabbit", "dragon", "snake",
           "horse", "goat", "monkey", "rooster", "dog", "pig"]


class BranchAnimalSlugTest(unittest.TestCase):
    def test_slugs_follow_backend_zodiac_name_table(self):
        slugs = est.branch_animal_slugs()
        self.assertEqual(list(slugs), list(BRANCHES), "键序 = backend 表序(子→亥)")
        self.assertEqual(list(slugs.values()), ANIMALS)

    def test_terms_json_paths_are_animal_slugs(self):
        terms = json.loads(est.OUT.read_text(encoding="utf-8"))
        group = terms["groups"]["earthlyBranches"]
        for branch, slug in est.branch_animal_slugs().items():
            self.assertEqual(group[branch]["path"], f"/zodiac/{slug}", branch)
        pinyin = {est.slugify(v["en"]) for v in group.values()} - set(ANIMALS)
        self.assertEqual(pinyin, {"zi", "chou", "yin", "mao", "chen", "si", "wu", "wei", "shen", "you", "xu", "hai"})
        for v in group.values():
            self.assertNotIn(f"/zodiac/{est.slugify(v['en'])}", {v["path"]}, "拼音网址不得残留")

    def test_zodiac_json_animals_agree_with_terms_paths(self):
        zodiac = json.loads((est.ROOT / "site" / "src" / "data" / "zodiac.json").read_text(encoding="utf-8"))
        by_branch = {a["branch"]: a["slug"] for a in zodiac["animals"]}
        self.assertEqual(by_branch, est.branch_animal_slugs(), "terms.json 与 zodiac.json 的生肖网址段须逐支相等")

    def test_bad_zodiac_table_raises(self):
        branches_src = est.TERM_TRANS.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "term_translations.py").write_text(branches_src, encoding="utf-8")
            (d / "pillars.py").write_text(
                'ZODIAC_NAME: dict[str, str] = {\n'
                + "".join(f'    "{b}": "{a.capitalize()}",\n' for b, a in zip(BRANCHES, ANIMALS))
                + "}\n", encoding="utf-8")
            self.assertEqual(est.branch_animal_slugs(d / "pillars.py", d / "term_translations.py"),
                             dict(zip(BRANCHES, ANIMALS)))
            # 缺一个地支 → 键集合不等
            (d / "pillars.py").write_text(
                'ZODIAC_NAME: dict[str, str] = {\n'
                + "".join(f'    "{b}": "{a.capitalize()}",\n' for b, a in list(zip(BRANCHES, ANIMALS))[:11])
                + "}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "键集合不等"):
                est.branch_animal_slugs(d / "pillars.py", d / "term_translations.py")
            # 名字含数字 → 转不出纯字母网址段
            (d / "pillars.py").write_text(
                'ZODIAC_NAME: dict[str, str] = {\n'
                + "".join(f'    "{b}": "{a.capitalize()}",\n' for b, a in zip(BRANCHES, ANIMALS))
                .replace('"Horse"', '"Horse 2"')
                + "}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "转不出纯小写字母"):
                est.branch_animal_slugs(d / "pillars.py", d / "term_translations.py")
            # 两个地支同一个名字 → 网址段重复
            (d / "pillars.py").write_text(
                'ZODIAC_NAME: dict[str, str] = {\n'
                + "".join(f'    "{b}": "{a.capitalize()}",\n' for b, a in zip(BRANCHES, ANIMALS))
                .replace('"Ox"', '"Rat"')
                + "}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "网址段重复"):
                est.branch_animal_slugs(d / "pillars.py", d / "term_translations.py")


if __name__ == "__main__":
    unittest.main()
