"""tools/check.py 纯函数单测(不碰真实仓库:被测函数只接收文本 / 列表)。

运行:python3 -m unittest discover -s tools/tests
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check as check_mod


class SelectCheckTest(unittest.TestCase):
    """改动文件 → 检查 ID 映射(CHECKS 注册表)。"""

    def test_entitlement_change_selects_sku_sync(self):
        ids = check_mod.select_check_ids(["backend/app/models/entitlement.py"], check_mod.CHECKS)
        self.assertIn("sku-sync", ids)
        self.assertIn("backend-tests", ids)  # backend/** 兜底

    def test_site_content_selects_site_build(self):
        ids = check_mod.select_check_ids(["site/src/content/day-master/zh/wood.md"], check_mod.CHECKS)
        self.assertIn("site-build", ids)
        self.assertIn("site-future", ids)

    def test_compatibility_content_selects_unique_body_check(self):
        # TASK-37:合盘配对页正文与 checker 本体改动 → 跑独有正文 / 配对 slug 的负向夹具
        ids = check_mod.select_check_ids(["site/src/content/compatibility/en/jia-wood-and-ji-earth.md"],
                                         check_mod.CHECKS)
        self.assertIn("site-compat-unique", ids)
        self.assertIn("site-build", ids)
        ids = check_mod.select_check_ids(["tools/check_site_content.py"], check_mod.CHECKS)
        self.assertIn("site-compat-unique", ids)

        # TASK-37.1:compat-pairs.json 的任一输入改了都要重算比对(--check 挂进统一入口);
        # TASK-46.1:项名改通用的 site-programmatic-data,输入加上 zodiac.json 的三类
        # (pillars.py 生肖名表 / branch_relations.py 两支关系 / terms.json);
        # TASK-47:zodiac-pairs.json 同一脚本同一项,输入同上三类
        for changed in ("site/src/data/compat-pairs.json", "site/src/data/zodiac.json",
                        "site/src/data/zodiac-pairs.json",
                        "tools/export_site_programmatic.py",
                        "backend/app/engine/compatibility.py", "backend/app/engine/pillars.py",
                        "backend/app/engine/branch_relations.py",
                        "site/src/lib/daymaster.mjs", "site/src/data/terms.json"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("site-programmatic-data", ids, changed)
        # 旧项名不残留(改名只改一半 = 文档 / 脚本各说各的)
        self.assertNotIn("site-compat-data", {c.check_id for c in check_mod.CHECKS})
        # TASK-47:生肖配对页正文 / checker 本体改动 → 跑生肖配对的负向夹具;夹具的生肖网址段与
        # 正序规则读真实的 zodiac-pairs.json,重导出换了网址段也要跑;TASK-46 × TASK-47 集成后独有正文
        # 的生肖名遮盖取 zodiac.json animals[](case B 只靠它把三页遮成同一篇),只改 zodiac.json 也要跑
        for changed in ("site/src/content/zodiac-compatibility/zh-hant/rat-and-horse.md",
                        "tools/check_site_content.py", "site/src/data/zodiac-pairs.json",
                        "site/src/data/zodiac.json"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("site-zodiac-pair-unique", ids, changed)
        ids = check_mod.select_check_ids(["site/src/content/zodiac-compatibility/zh-hant/rat-and-horse.md"],
                                         check_mod.CHECKS)
        self.assertIn("site-build", ids)

    def test_zodiac_content_selects_zodiac_pages_check(self):
        # TASK-46.2 / 46.4:生肖页 / 年份页正文、zodiac.json、checker 本体改动 → 跑
        # 地支链接口径 + 年份页事实对照 + 生肖页独有正文的负向夹具
        # TASK-46 × TASK-47 集成:夹具走 checker --dir 的完整 main(),生肖配对的正序表 / 规划路由取自
        # zodiac-pairs.json(结构不对 → exit 2,全部用例连带红),只改它也要跑
        for changed in ("site/src/content/zodiac/en/horse.md",
                        "site/src/content/zodiac-year/zh-hant/year-of-the-goat-2027.md",
                        "site/src/data/zodiac.json", "site/src/data/terms.json",
                        "site/src/data/zodiac-pairs.json",
                        "site/tests/test_zodiac_pages.py", "tools/check_site_content.py"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("site-zodiac-pages", ids, changed)
        # 年份页正文也是 site/src/content 的一员:构建 + 规划路由校验照跑
        ids = check_mod.select_check_ids(["site/src/content/zodiac-year/en/year-of-the-horse-2026.md"],
                                         check_mod.CHECKS)
        self.assertIn("site-build", ids)
        self.assertIn("site-future", ids)

    def test_ios_solar_terms_inputs_select_the_check(self):
        # 2026-12-28:iOS 节气表(生成物 SolarTermTable.swift)与导出脚本任一改了都重算比对;
        # 消费它的手写查表代码不触发(不是产物)
        for changed in ("tools/export_ios_solar_terms.py",
                        "ios/QiCompass/QiCompass/Shared/SolarTermTable.swift"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("ios-solar-terms", ids, changed)
        ids = check_mod.select_check_ids(["ios/QiCompass/QiCompass/Features/DeepAnalysis/BirthPillarPreview.swift"],
                                         check_mod.CHECKS)
        self.assertNotIn("ios-solar-terms", ids)

    def test_site_cities_inputs_select_site_cities_data(self):
        # TASK-45.2:官网城市子集(cities.json / site-countries.json)的导出脚本、两份产物、
        # 城市库与四张静态表任一改了都要重算比对(--check 挂进统一入口,纯标准库不需要 venv)
        for changed in ("tools/export_site_cities.py",
                        "site/src/data/cities.json", "site/src/data/site-countries.json",
                        "ios/QiCompass/QiCompass/Resources/cities.sqlite",
                        "tools/city-data/capitals.tsv", "tools/city-data/admin1_en.tsv",
                        "tools/city-data/countries_zh_hant.tsv", "tools/city-data/countries_zh.tsv"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("site-cities-data", ids, changed)
        # 只改搜索逻辑(网页侧 mjs)不触发重导出:那由 site-node-tests 的金标准测试兜
        ids = check_mod.select_check_ids(["site/src/lib/city-search.mjs"], check_mod.CHECKS)
        self.assertNotIn("site-cities-data", ids)
        self.assertIn("site-node-tests", ids)

    def test_pbxproj_only_change_still_selects_pbxproj_check(self):
        # 撞号检查与「有没有新增 .swift」无关:只改 project.pbxproj(解冲突 / 重编号)的
        # 提交也要过(此前只按 ios/**/*.swift 触发,单改 pbxproj 时不选)
        ids = check_mod.select_check_ids(["ios/QiCompass/QiCompass.xcodeproj/project.pbxproj"],
                                         check_mod.CHECKS)
        self.assertIn("pbxproj", ids)

    def test_docs_only_selects_no_code_checks(self):
        ids = check_mod.select_check_ids(["docs/x.md"], check_mod.CHECKS)
        always = {c.check_id for c in check_mod.CHECKS if c.always}
        self.assertLessEqual(set(ids), always)  # 只剩每次都跑的规则/格式检查,无代码检查

    def test_evalkit_runs_dir_excluded_from_backend_tests(self):
        ids = check_mod.select_check_ids(["backend/evalkit/runs/BASELINE/meta.json"], check_mod.CHECKS)
        self.assertNotIn("backend-tests", ids)
        self.assertIn("evalkit-dry", ids)  # backend/evalkit/** 仍触发评测机冒烟

    def test_context_assembler_selects_prompt_sync(self):
        ids = check_mod.select_check_ids(
            ["backend/app/context_assembler.py"], check_mod.CHECKS)
        self.assertIn("prompt-sync", ids)
        self.assertIn("context-assembly", ids)

    def test_template_current_flags_stale_and_missing(self):
        """D2:目录只允许现役版本;旧版本文件与现役文件缺失都要点名。"""
        import tempfile

        text = 'PROMPT_VERSIONS: dict[str, int] = {\n    "compatibility_free": 6,\n    "daily_fortune": 7,\n    "daily_fortune_image": 3,\n    "m0_structure": 13,\n}\n'
        current = check_mod.current_template_names(text)
        self.assertEqual(current, {
            "compatibility_free_v6.md", "daily_fortune_v7.md",
            "daily_fortune_unknown_hour_v7.md", "m0_structure_v13.md"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for lang in ("zh", "zh-hant", "en"):
                (root / lang).mkdir()
            for name in current:
                for lang in ("zh-hant", "en"):
                    (root / lang / name).write_text("x", encoding="utf-8")
            (root / "zh" / "compatibility_free_v6.md").write_text("x", encoding="utf-8")
            (root / "zh" / "compatibility_free_v5.md").write_text("x", encoding="utf-8")
            stale = check_mod.stale_template_files(root, current)
            self.assertEqual(stale, [
                "zh/compatibility_free_v5.md",
                "zh/daily_fortune_unknown_hour_v7.md (现役文件缺失)",
                "zh/daily_fortune_v7.md (现役文件缺失)",
                "zh/m0_structure_v13.md (现役文件缺失)",
            ])
            self.assertEqual(check_mod.stale_template_files(root, current, languages=("en",)), [])

    def test_template_current_parser_is_literal_exact_and_fails_loud(self):
        """解析走 ast:注释里的花括号 / 末项无逗号都不影响;形状变了显式报错(不猜、不静默空集)。"""
        text = (
            "X = 1\n"
            "PROMPT_VERSIONS: dict[str, int] = {  # 注释里有 } 花括号\n"
            '    "m0_structure": 13,\n'
            '    "daily_fortune": 7  # 末项无逗号\n'
            "}\n"
            "PROMPT_VERSIONS_LATER = {}\n")
        self.assertEqual(check_mod.current_template_names(text), {
            "m0_structure_v13.md", "daily_fortune_v7.md", "daily_fortune_unknown_hour_v7.md"})
        with self.assertRaisesRegex(ValueError, "找不到模块级"):
            check_mod.current_template_names("OTHER: dict[str, int] = {}\n")
        with self.assertRaises(ValueError):
            check_mod.current_template_names("PROMPT_VERSIONS = {'daily_fortune': 7}\n")  # 无注解
        with self.assertRaises(ValueError):
            check_mod.current_template_names("PROMPT_VERSIONS: dict[str, int] = {'daily_fortune': 'x'}\n")
        with self.assertRaises(SyntaxError):
            check_mod.current_template_names("def (:\n")

    def test_template_current_selected_by_template_change(self):
        ids = check_mod.select_check_ids(
            ["backend/app/ai/prompts/zh/m0_structure_v14.md"], check_mod.CHECKS)
        self.assertIn("template-current", ids)
        self.assertIn("template-parity", ids)

    def test_style_sample_manual_selected_by_compat_or_ask_template(self):
        """去 AI 味(2026-12-21):合盘 / 问事模板改动 → 人工跑风格采样前后对比 + 盲评。"""
        for path in ("backend/app/ai/prompts/zh/compatibility_free_v7.md",
                     "backend/app/ai/prompts/zh-hant/compatibility_paid_v7.md",
                     "backend/app/ai/prompts/en/daily_ask_v4.md"):
            ids = check_mod.select_check_ids([path], check_mod.CHECKS)
            self.assertIn("style-sample-manual", ids, path)
        self.assertIn("evalkit.style_sample", check_mod.MANUAL_NOTES["style-sample-manual"])
        # 深度 M0–M7 / 每日运势模板不在去 AI 味范围:不提醒
        for path in ("backend/app/ai/prompts/zh/m0_structure_v13.md",
                     "backend/app/ai/prompts/zh/daily_fortune_v7.md",
                     "backend/app/ai/prompts/zh/translate_v4.md"):
            ids = check_mod.select_check_ids([path], check_mod.CHECKS)
            self.assertNotIn("style-sample-manual", ids, path)

    def test_regen_snapshot_tool_selects_backend_tests(self):
        """合盘快照重生成脚本在 tools/ 下,但它的回归(产出 = 仓库快照逐字节)是 backend 用例
        tests/test_prompt_snapshot_regen.py——只改脚本也要把 backend-tests 选出来。"""
        ids = check_mod.select_check_ids(["tools/regen_prompt_snapshots.py"], check_mod.CHECKS)
        self.assertIn("backend-tests", ids)

    def test_tmp_gitignore_whitelist(self):
        """D3:tmp/ 整体忽略,只有 promo-site / app-store-launch / social-seeding 三个白名单放行;
        白名单里的可再生大文件照旧忽略。"""
        import subprocess

        root = Path(check_mod.__file__).resolve().parent.parent

        def ignored(rel: str) -> bool:
            return subprocess.run(
                ["git", "-C", str(root), "check-ignore", "-q", rel]).returncode == 0

        for rel in ("tmp/scratch/notes.md", "tmp/x.png", "tmp/promo-site/data/big.json",
                    "tmp/promo-site/tools/cities500.txt", "tmp/app-store-launch/AuthKey_ABC.p8",
                    "backend/certs/key.pem"):
            self.assertTrue(ignored(rel), rel)
        for rel in ("tmp/promo-site/new_module.py", "tmp/app-store-launch/listing.md",
                    "tmp/social-seeding/post.md"):
            self.assertFalse(ignored(rel), rel)

    def test_swift_contract_sources_select_swift_contracts(self):
        """D6:三个 Swift 文件的生成区 + 各自后端单一来源改动都触发 swift-contracts;
        改生成区本身(手改)也触发(--check 会发现 diff)。"""
        for path in ("ios/QiCompass/QiCompass/L10n/BaziTerms.swift",
                     "ios/QiCompass/QiCompass/Networking/DTOs/EntitlementDTOs.swift",
                     "ios/QiCompass/QiCompass/Models/ModuleDefinitions.swift",
                     "backend/app/engine/term_translations.py",
                     "backend/app/models/entitlement.py",
                     "backend/app/module_registry.py",
                     "backend/app/ai/prompts.py"):
            ids = check_mod.select_check_ids([path], check_mod.CHECKS)
            self.assertIn("swift-contracts", ids, path)
        self.assertIn("check-self", check_mod.select_check_ids(
            ["tools/gen_swift_contracts.py"], check_mod.CHECKS))

    def test_always_checks_always_selected(self):
        ids = check_mod.select_check_ids([], check_mod.CHECKS)
        self.assertIn("rule-version", ids)
        self.assertIn("commit-format", ids)


class RuleVersionTest(unittest.TestCase):
    # 与真实代码同形态(backend/app/models/compatibility.py 的 COMPATIBILITY_RULE_VERSION、
    # ios CompatibilitySnapshotStore.swift 的 expectedEngineRuleVersion,均无类型注解)
    PY = "COMPATIBILITY_RULE_VERSION = 7"
    SWIFT = "static let expectedEngineRuleVersion = 7"
    PROMPTS = '''PROMPT_VERSIONS: Final[dict[str, int]] = {
    "compatibility_free": 4,
    "compatibility_paid": 6,
}'''

    def run_check(self, compat_now=PY, compat_base=PY, swift=SWIFT,
                  prompts_now=PROMPTS, prompts_base=PROMPTS, tpl=None):
        return check_mod.check_rule_version(
            compat_now, compat_base, swift, prompts_now, prompts_base, tpl_exists=tpl)

    def test_versions_equal_pass(self):
        self.assertEqual(self.run_check(), [])

    def test_annotated_forms_also_parse(self):
        problems = self.run_check(
            compat_now="COMPATIBILITY_RULE_VERSION: Final[int] = 7",
            swift="static let expectedEngineRuleVersion: Int = 7")
        self.assertEqual(problems, [])

    def test_ios_mismatch_fails(self):
        problems = self.run_check(swift="static let expectedEngineRuleVersion: Int = 6")
        self.assertTrue(any("≠" in p for p in problems), problems)

    def test_rule_bump_without_prompt_bump_fails(self):
        bumped = self.PY.replace("= 7", "= 8")
        problems = self.run_check(compat_now=bumped, compat_base=self.PY)
        self.assertTrue(
            any("compatibility_paid" in p and "未比 base 大" in p for p in problems), problems)

    def test_rule_bump_with_prompt_bump_and_templates_pass(self):
        bumped = self.PY.replace("= 7", "= 8")
        swift_bumped = self.SWIFT.replace("= 7", "= 8")
        prompts_now = self.PROMPTS.replace('"compatibility_free": 4', '"compatibility_free": 5') \
                                  .replace('"compatibility_paid": 6', '"compatibility_paid": 7')
        problems = self.run_check(compat_now=bumped, compat_base=self.PY, swift=swift_bumped,
                                  prompts_now=prompts_now, prompts_base=self.PROMPTS,
                                  tpl=lambda rel: True)
        self.assertEqual(problems, [])

    def test_rule_bump_missing_template_fails(self):
        bumped = self.PY.replace("= 7", "= 8")
        swift_bumped = self.SWIFT.replace("= 7", "= 8")
        prompts_now = self.PROMPTS.replace('"compatibility_free": 4', '"compatibility_free": 5') \
                                  .replace('"compatibility_paid": 6', '"compatibility_paid": 7')
        problems = self.run_check(compat_now=bumped, compat_base=self.PY, swift=swift_bumped,
                                  prompts_now=prompts_now, prompts_base=self.PROMPTS,
                                  tpl=lambda rel: False)
        self.assertTrue(any("缺三语模板" in p for p in problems), problems)


class PbxprojTest(unittest.TestCase):
    def test_under_registered_fails_and_names_file(self):
        pbx = "Foo.swift\nFoo.swift\nBar.swift\nBar.swift\nBar.swift\nBar.swift\n"
        problems = check_mod.check_pbxproj_registrations(["ios/QiCompass/QiCompass/Foo.swift"], pbx)
        self.assertEqual(len(problems), 1)
        self.assertIn("Foo.swift", problems[0])
        self.assertIn("2 次", problems[0])

    def test_fully_registered_passes(self):
        pbx = "Foo.swift\n" * 4
        self.assertEqual(check_mod.check_pbxproj_registrations(["ios/QiCompass/QiCompass/Foo.swift"], pbx), [])

    def test_duplicate_object_ids_fail_even_without_new_files(self):
        """两个分支各自登记新 .swift、登记脚本从同一号段起算 → 合并后两个对象共用一个 ID,
        文件名出现次数照旧 ≥4,构建却静默丢文件(2026-12-15 TASK-35 × TASK-36 合并实测)。
        撞号与基准下有没有「新增文件」无关,恒查。"""
        pbx = (
            "\t\tAA5600000000000000000106 /* PaywallPersonalLines.swift */ = {isa = PBXFileReference; };\n"
            "\t\tAA5600000000000000000106 /* PairShareCardContent.swift */ = {isa = PBXFileReference; };\n"
        )
        problems = check_mod.check_pbxproj_object_ids(pbx)
        self.assertEqual(len(problems), 1)
        self.assertIn("AA5600000000000000000106", problems[0])
        self.assertIn("PaywallPersonalLines.swift", problems[0])
        self.assertIn("PairShareCardContent.swift", problems[0])
        # 同一 ID 的定义与引用(不是定义)不算;ID 不同不算
        self.assertEqual(check_mod.check_pbxproj_object_ids(
            "\t\tAA5600000000000000000106 /* Foo.swift */ = {isa = PBXFileReference; };\n"
            "\t\t\t\tAA5600000000000000000106 /* Foo.swift */,\n"
            "\t\tAA5600000000000000000107 /* Foo.swift in Sources */ = {isa = PBXBuildFile; };\n"), [])
        # 不是 24 位的对象 ID(仓库里有 Xcode 早期生成的 20 / 23 位;手工重编号也会少一位)
        # 同样要比对——只认 24 位时这些对象撞号查不到
        short = check_mod.check_pbxproj_object_ids(
            "\t\tAA560000000000000300 /* PairShareCardContent.swift */ = {isa = PBXFileReference; };\n"
            "\t\tAA560000000000000300 /* PairShareCardView.swift */ = {isa = PBXFileReference; };\n"
            "\t\tA0000000000000000000020 /* A */ = {isa = PBXFileReference; };\n"
            "\t\tA0000000000000000000020 /* B */ = {isa = PBXFileReference; };\n")
        self.assertEqual(len(short), 2, short)
        self.assertIn("AA560000000000000300", short[0])
        self.assertIn("A0000000000000000000020", short[1])

    def test_lowercase_object_ids_are_checked(self):
        """带小写字母的对象 ID 也参与比对(TASK-38.4:工程里有 16 个这样的 ID,正则只认
        大写时它们之间的撞号查不到);按原字符串比较——只有大小写不同的两个 ID 是两个对象,
        不算撞号。"""
        lower = check_mod.check_pbxproj_object_ids(
            "\t\tAA560000000000000000010a /* PaywallPersonalLines.swift */ = {isa = PBXFileReference; };\n"
            "\t\tAA560000000000000000010a /* PairShareCardContent.swift */ = {isa = PBXFileReference; };\n")
        self.assertEqual(len(lower), 1, lower)
        self.assertIn("AA560000000000000000010a", lower[0])
        self.assertIn("PaywallPersonalLines.swift", lower[0])
        self.assertIn("PairShareCardContent.swift", lower[0])
        # 只有末位大小写不同:两个对象,不报
        self.assertEqual(check_mod.check_pbxproj_object_ids(
            "\t\tAA560000000000000000010a /* PaywallPersonalLines.swift */ = {isa = PBXFileReference; };\n"
            "\t\tAA560000000000000000010A /* PairShareCardContent.swift */ = {isa = PBXFileReference; };\n"
            "\t\tAA560000000000000000010a /* PaywallPersonalLines.swift */,\n"), [])

    def test_same_object_id_same_name_defined_twice_fails(self):
        """同一个 ID、同一个注释名被定义两次(通常是合并冲突时一段定义留了两份):此前
        `first != name` 不成立所以不报(TASK-38.4)。"""
        line = "\t\tAA5600000000000000000106 /* PairShareCardContent.swift */ = {isa = PBXFileReference; };\n"
        problems = check_mod.check_pbxproj_object_ids(line + line)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("AA5600000000000000000106", problems[0])
        self.assertIn("被定义了两次", problems[0])

    def test_untracked_or_staged_new_swift_counts_as_new(self):
        """新增 .swift 不只是已提交的:未跟踪 / 已暂存的新建文件同样要进 pbxproj 检查
        (只看 base..HEAD 的 A = 提交前跑检查恒 PASS,漏登记静默不编译)。"""
        changed = ["ios/QiCompass/QiCompass/Foo.swift", "ios/QiCompass/QiCompass/Bar.swift",
                   "backend/app/main.py"]
        # Foo 未跟踪 / 已暂存:collect_changed 看得到它,added 集里也必须有它
        self.assertEqual(
            check_mod.filter_new_swift_files(changed, {"ios/QiCompass/QiCompass/Foo.swift"}),
            ["ios/QiCompass/QiCompass/Foo.swift"])
        # Bar 只是修改(不在 added 集):不算新增
        self.assertEqual(check_mod.filter_new_swift_files(changed, set()), [])
        # 非 ios 路径即便在 added 集里也不算
        self.assertEqual(check_mod.filter_new_swift_files(changed, {"backend/app/main.py"}), [])


class MappingTest(unittest.TestCase):
    """映射表本身的事实锁定(防改守护栏规则时漏同步)。"""

    def test_term_translations_triggers_both_font_checks(self):
        """term_translations.py 的全部 CJK(含注释)同时进 iOS 宋体与站点 TC 字体的硬性集。"""
        ids = check_mod.select_check_ids(["backend/app/engine/term_translations.py"], check_mod.CHECKS)
        self.assertIn("songti", ids)
        self.assertIn("site-og-fonts", ids)
        self.assertIn("term-sync", ids)

    def test_glyph_and_slice_paths_select_glyph_tests(self):
        """缺字检查 / 分片模块 / 生成的 @font-face / 夹具本身改动 → 跑负向夹具与单元测试(TASK-48)。"""
        for changed in ("tools/check_site_glyphs.py", "tools/tc_font_slices.py", "tools/build_site_fonts.py",
                        "site/public/fonts/knowfate-tc-0.woff2", "site/src/styles/tc-font-faces.generated.css",
                        "site/tests/test_glyphs_tc_slices.py", "site/tests/test_tc_font_slices.py"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("site-glyph-tests", ids, changed)
        # 字体 / 生成的 @font-face / 分片模块本身改动 → 同时触发 --verify(清单与生成物同步)
        for changed in ("tools/tc_font_slices.py", "site/public/fonts/knowfate-tc-0.woff2",
                        "site/src/styles/tc-font-faces.generated.css"):
            ids = check_mod.select_check_ids([changed], check_mod.CHECKS)
            self.assertIn("site-og-fonts", ids, changed)

    def test_interpret_package_triggers_context_assembly(self):
        ids = check_mod.select_check_ids(
            ["backend/app/api/interpret/routes.py", "backend/app/api/interpret/quota.py"],
            check_mod.CHECKS)
        self.assertIn("context-assembly", ids)
        self.assertIn("backend-tests", ids)

    def test_editing_a_checker_script_runs_that_checker(self):
        """改检查脚本本身也要跑它(否则改坏检查器无人发现)。"""
        ids = check_mod.select_check_ids(["tools/check_prompt_sync.py"], check_mod.CHECKS)
        self.assertIn("prompt-sync", ids)
        self.assertIn("check-self", ids)  # tools/tests 有它的覆盖面回归
        ids = check_mod.select_check_ids(["tools/check_term_sync.py", "tools/export_site_terms.py"],
                                         check_mod.CHECKS)
        self.assertIn("term-sync", ids)
        ids = check_mod.select_check_ids(["tools/check_sku_sync.py"], check_mod.CHECKS)
        self.assertIn("sku-sync", ids)

    def test_site_test_files_and_reachability_trigger_their_checks(self):
        """官网三个 Python 站点测试改了自己要跑自己;reachability.mjs(isReachable 单一
        数据层)要触发 site-launch——此前只改 test_s06.py / reachability.mjs 时,
        对应测试不会被统一入口跑到(TASK-38 总 review 补映射)。"""
        def by_id(check_id):
            check = next(c for c in check_mod.CHECKS if c.check_id == check_id)
            return check.triggers
        self.assertIn("site/tests/test_s06.py", by_id("site-seo-tests"))
        self.assertIn("site/tests/test_launch.py", by_id("site-launch"))
        self.assertIn("site/src/data/reachability.mjs", by_id("site-launch"))
        self.assertIn("site/tests/test_content_future.py", by_id("site-future"))
        # TASK-39.4:llms.txt 改为构建时生成,site-seo-tests 的触发清单把已删的
        # site/public/llms.txt 换成生成脚本与分区名表——替换后的两条要真在清单里,
        # 已删路径不许残留(残留 = 改了谁都不跑 test_s06)
        self.assertIn("site/scripts/gen-llms.mjs", by_id("site-seo-tests"))
        self.assertIn("site/src/lib/sections.mjs", by_id("site-seo-tests"))
        self.assertNotIn("site/public/llms.txt", by_id("site-seo-tests"))
        # TASK-42.2:llms 条目顺序规则与两个生成脚本共用的 slug ↔ 天干表,改了要跑 test_s06
        self.assertIn("site/src/lib/section-order.mjs", by_id("site-seo-tests"))
        self.assertIn("site/src/lib/daymaster.mjs", by_id("site-seo-tests"))
        # 端到端:只改这几个文件,对应检查被选中
        self.assertIn("tools/add_faq_ids.py", by_id("site-faq-ids"))
        self.assertIn("site/tests/test_faq_ids.py", by_id("site-faq-ids"))
        # faq id 的正则 / 上限 TS 与 Python 各一份,content.config.ts 改了要跑 parity 锁;
        # 渲染前校验 site/src/lib/faq-anchor.mjs 是第四份(TASK-39.2),改了同样要跑;
        # 首页 / 支持页的问答 id 手写在 pages/*.astro 里,排盘器页 / 日主查询页的在
        # components/{CalculatorPage,DayMasterCalculatorPage}.astro 的 PAGE 表里(TASK-45.3 / 45.4;
        # test_faq_ids.py 的 L' 组读这两个文件),改了要跑双胞胎一致用例——只登记 pages/*.astro
        # 时改这两个组件不触发(2026-12-22 TASK-45 第二轮 review 补映射);
        # 锚点前缀 / 答案框 id 在 check_site_seo.py 是镜像字面量、A–F / I 各组用例全读
        # fixtures/content——两处改了同样要跑(TASK-39 总 review 补映射)
        self.assertIn("site/src/content.config.ts", by_id("site-faq-ids"))
        self.assertIn("site/src/lib/faq-anchor.mjs", by_id("site-faq-ids"))
        self.assertIn("site/src/pages/*.astro", by_id("site-faq-ids"))
        self.assertIn("site/src/components/CalculatorPage.astro", by_id("site-faq-ids"))
        self.assertIn("site/src/components/DayMasterCalculatorPage.astro", by_id("site-faq-ids"))
        self.assertIn("tools/check_site_seo.py", by_id("site-faq-ids"))
        self.assertIn("site/tests/fixtures/content/**", by_id("site-faq-ids"))
        for path, check_id in [
            ("site/tests/test_s06.py", "site-seo-tests"),
            ("site/tests/test_launch.py", "site-launch"),
            ("site/src/data/reachability.mjs", "site-launch"),
            ("site/tests/test_content_future.py", "site-future"),
            ("site/scripts/gen-llms.mjs", "site-seo-tests"),
            ("site/src/lib/sections.mjs", "site-seo-tests"),
            ("site/src/lib/section-order.mjs", "site-seo-tests"),
            ("site/src/lib/daymaster.mjs", "site-seo-tests"),
            ("tools/add_faq_ids.py", "site-faq-ids"),
            ("site/tests/test_faq_ids.py", "site-faq-ids"),
            ("site/src/content.config.ts", "site-faq-ids"),
            ("site/src/lib/faq-anchor.mjs", "site-faq-ids"),
            ("site/src/pages/en/index.astro", "site-faq-ids"),
            ("site/src/components/CalculatorPage.astro", "site-faq-ids"),
            ("site/src/components/DayMasterCalculatorPage.astro", "site-faq-ids"),
            ("tools/check_site_seo.py", "site-faq-ids"),
            ("site/tests/fixtures/content/day-master/en/zz-fixture-a.md", "site-faq-ids"),
        ]:
            with self.subTest(path=path):
                self.assertIn(check_id, check_mod.select_check_ids([path], check_mod.CHECKS))


class CommitFormatTest(unittest.TestCase):
    GOOD = "feat(x): y\n\nWhy: w\nWhat: t\nImpact: i\n"

    def test_good_body_passes(self):
        self.assertEqual(check_mod.check_commit_bodies([("abc123", self.GOOD)]), [])

    def test_fullwidth_colon_passes(self):
        body = self.GOOD.replace("Why:", "Why：").replace("What:", "What：").replace("Impact:", "Impact：")
        self.assertNotEqual(body, self.GOOD)  # 防再次写成同字 no-op
        self.assertEqual(check_mod.check_commit_bodies([("abc123", body)]), [])

    def test_mixed_colons_pass(self):
        body = "feat(x): y\n\nWhy：w\nWhat: t\nImpact：i\n"
        self.assertEqual(check_mod.check_commit_bodies([("abc123", body)]), [])

    def test_missing_impact_fails_with_hash(self):
        bad = "feat(x): y\n\nWhy: w\nWhat: t\n"
        problems = check_mod.check_commit_bodies([("deadbeef1234", bad)])
        self.assertEqual(len(problems), 1)
        self.assertIn("deadbeef1234", problems[0])
        self.assertIn("Impact", problems[0])


class NotRunOnMissingEnvTest(unittest.TestCase):
    """环境缺失一律报 NOT-RUN——不是 FAIL(新人看到莫名的红项),也不是 PASS(什么都没跑,
    TASK-31.5)。run_cmd 一律换成哨兵:前置判断写错时会真的去跑脚本或落成别的状态。"""

    def setUp(self):
        self.ran = mock.Mock(return_value=check_mod.Result(check_mod.PASS, "ran"))
        patcher = mock.patch.object(check_mod, "run_cmd", self.ran)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _root(self, *, node_modules: str, dist: bool) -> Path:
        """node_modules:"missing" / "shell"(只有构建钩子留下的 .astro)/ "installed"。"""
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        (root / "site").mkdir()
        if node_modules != "missing":
            nm = root / "site" / "node_modules"
            (nm / ".astro").mkdir(parents=True)
            if node_modules == "installed":
                (nm / "astro").mkdir()
        if dist:
            (root / "site" / "dist").mkdir()
        return root

    def _under(self, root: Path, fn, *args):
        with mock.patch.object(check_mod, "ROOT", root):
            return fn(*args)

    def _fonttools_probe(self, returncode: int) -> None:
        """run_site_og_fonts 的 fontTools 探针走 subprocess.run(run_cmd 已被哨兵替换,
        该路径上只剩这一个 subprocess 调用)——结果不随本机装没装 fontTools 变。"""
        fake = mock.Mock(return_value=mock.Mock(returncode=returncode))
        patcher = mock.patch.object(check_mod.subprocess, "run", fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_fresh_checkout_reports_not_run_for_site_checks(self):
        """没有 site/node_modules、也没有 site/dist 的仓库:四项都是 NOT-RUN,脚本不执行。"""
        root = self._root(node_modules="missing", dist=False)
        expected = {
            "run_site_build": "site/node_modules",
            "run_site_launch": "site/node_modules",
            "run_site_node_tests": "site/node_modules",
            "run_site_seo_tests": "site/dist",
            "run_site_glyph_tests": "site/dist",
        }
        for name, missing in expected.items():
            with self.subTest(check=name):
                r = self._under(root, getattr(check_mod, name))
                self.assertEqual(r.status, check_mod.NOT_RUN)
                self.assertIn(missing, r.detail)  # 注明缺什么
                self.assertIn("补法", r.detail)       # 注明怎么补
        self.ran.assert_not_called()

    def test_node_modules_shell_without_packages_reports_not_run(self):
        """目录在、包没装(只有 prebuild 钩子留下的 .astro 缓存壳):同样是环境缺失。"""
        root = self._root(node_modules="shell", dist=False)
        for name in ("run_site_build", "run_site_launch", "run_site_node_tests"):
            with self.subTest(check=name):
                r = self._under(root, getattr(check_mod, name))
                self.assertEqual(r.status, check_mod.NOT_RUN)
                self.assertIn("npm ci", r.detail)
        self.ran.assert_not_called()

    def test_missing_dist_reports_not_run_for_og_fonts(self):
        """build_site_fonts --verify 按构建产物取字:dist 不存在时是环境缺失,不是字体检查失败。"""
        root = self._root(node_modules="installed", dist=False)
        self._fonttools_probe(returncode=0)  # fontTools 在:缺的才是 dist(不依赖本机装没装)
        r = self._under(root, check_mod.run_site_og_fonts)
        self.assertEqual(r.status, check_mod.NOT_RUN)
        self.assertIn("site/dist", r.detail)
        self.assertIn("补法", r.detail)
        self.ran.assert_not_called()

    def test_installed_node_modules_runs_build_and_node_tests(self):
        """node_modules 装好:build 与 node 测试照常执行(前置判断不能过度触发)。"""
        root = self._root(node_modules="installed", dist=False)
        r = self._under(root, check_mod.run_site_build)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(self.ran.call_args_list[0].args[0], ["npm", "run", "build"])

        self.ran.reset_mock()
        (root / "site" / "tests").mkdir()
        (root / "site" / "tests" / "b.test.mjs").write_text("", encoding="utf-8")
        (root / "site" / "tests" / "a.test.mjs").write_text("", encoding="utf-8")
        r = self._under(root, check_mod.run_site_node_tests)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(self.ran.call_count, 1)
        # 相对仓库根、按文件名排序,显式展开
        self.assertEqual(self.ran.call_args.args[0],
                         ["node", "--test", "site/tests/a.test.mjs", "site/tests/b.test.mjs"])

    def test_og_fonts_run_when_dist_and_fonttools_present(self):
        root = self._root(node_modules="installed", dist=True)
        self._fonttools_probe(returncode=0)
        r = self._under(root, check_mod.run_site_og_fonts)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(
            [c.args[0] for c in self.ran.call_args_list],
            [[check_mod.sys.executable, "tools/build_site_fonts.py", "--verify"],
             [check_mod.sys.executable, "tools/build_site_og.py", "--check"]],
        )

    def test_og_fonts_without_fonttools_reports_not_run(self):
        """缺 fontTools(与 dist 无关)仍是 NOT-RUN,且排在 dist 判断之前注明的是 fontTools。"""
        root = self._root(node_modules="installed", dist=False)
        self._fonttools_probe(returncode=1)
        r = self._under(root, check_mod.run_site_og_fonts)
        self.assertEqual(r.status, check_mod.NOT_RUN)
        self.assertIn("fontTools", r.detail)
        self.assertIn("补法", r.detail)
        self.ran.assert_not_called()

    def test_seo_tests_run_when_dist_exists(self):
        """dist 在:test_s06.py 照常执行(前置判断不能过度触发,否则又成一个永不执行的检查)。"""
        root = self._root(node_modules="installed", dist=True)
        r = self._under(root, check_mod.run_site_seo_tests)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(self.ran.call_count, 1)
        self.assertIn("site/tests/test_s06.py", self.ran.call_args.args[0])

    def test_glyph_tests_run_when_dist_exists(self):
        """dist 在:test_glyphs_*.py(按文件名排序)+ test_tc_font_slices.py 逐个以 python3 -I 跑;
        任一非 PASS → 整项 FAIL 并点名脚本。"""
        root = self._root(node_modules="installed", dist=True)
        (root / "site" / "tests").mkdir()
        (root / "site" / "tests" / "test_glyphs_z.py").write_text("", encoding="utf-8")
        (root / "site" / "tests" / "test_glyphs_a.py").write_text("", encoding="utf-8")
        (root / "site" / "tests" / "test_tc_font_slices.py").write_text("", encoding="utf-8")
        r = self._under(root, check_mod.run_site_glyph_tests)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual([c.args[0] for c in self.ran.call_args_list],
                         [[check_mod.sys.executable, "-I", "site/tests/test_glyphs_a.py"],
                          [check_mod.sys.executable, "-I", "site/tests/test_glyphs_z.py"],
                          [check_mod.sys.executable, "-I", "site/tests/test_tc_font_slices.py"]])
        # 没有夹具文件 = 测试被删 / 改名,不能悄悄算通过
        (root / "site" / "tests" / "test_tc_font_slices.py").unlink()
        self.ran.reset_mock()
        r = self._under(root, check_mod.run_site_glyph_tests)
        self.assertEqual(r.status, check_mod.FAIL)
        self.assertIn("test_tc_font_slices.py", r.detail)
        self.ran.assert_not_called()

    def test_glyph_tests_fail_names_the_script(self):
        root = self._root(node_modules="installed", dist=True)
        (root / "site" / "tests").mkdir()
        (root / "site" / "tests" / "test_glyphs_a.py").write_text("", encoding="utf-8")
        (root / "site" / "tests" / "test_tc_font_slices.py").write_text("", encoding="utf-8")
        self.ran.side_effect = [check_mod.Result(check_mod.PASS, "ok"),
                                check_mod.Result(check_mod.FAIL, "exit=1", output="1 failed")]
        r = self._under(root, check_mod.run_site_glyph_tests)
        self.assertEqual(r.status, check_mod.FAIL)
        self.assertIn("test_tc_font_slices.py", r.detail)
        self.assertIn("1 failed", r.output)

    def test_site_launch_runs_when_node_modules_exists(self):
        root = self._root(node_modules="installed", dist=False)
        r = self._under(root, check_mod.run_site_launch)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(self.ran.call_count, 2)  # node --test + python test_launch.py

    def test_build_step_not_run_is_returned_not_masked(self):
        """node_modules 在但 npm / node 命令不在 PATH:run_cmd 报 NOT-RUN,检查项原样返回。
        不能接着跑后续步骤——site-build 会拿旧 dist(假 PASS)或没有 dist(假 FAIL)去跑
        check_site_content,site-launch 会把 test_launch.py 的「astro: command not found」
        记成 FAIL。"""
        notrun = check_mod.Result(check_mod.NOT_RUN, "命令不存在:npm")
        root = self._root(node_modules="installed", dist=True)
        self.ran.return_value = notrun
        r = self._under(root, check_mod.run_site_build)
        self.assertEqual(r.status, check_mod.NOT_RUN)
        self.assertEqual(self.ran.call_count, 1)  # 只试了 build,没往下跑 check_site_content
        self.ran.reset_mock()
        r = self._under(root, check_mod.run_site_launch)
        self.assertEqual(r.status, check_mod.NOT_RUN)
        self.assertEqual(self.ran.call_count, 1)  # 只试了 node --test,没往下跑 test_launch.py

    def test_missing_venv_reports_not_run_for_script_checks(self):
        """要 import 后端代码的检查脚本在 venv 缺失时各自非零退出:统一由前置判断报 NOT-RUN。"""
        notrun = check_mod.Result(check_mod.NOT_RUN, "backend venv 不可用(测试桩);补法:建 venv")
        fns = [
            ("run_backend_tests", check_mod.run_backend_tests),
            ("run_template_parity", check_mod.run_template_parity),
            ("run_evalkit_dry", check_mod.run_evalkit_dry),
            ("run_context_assembly", check_mod.run_context_assembly),
            ("run_prompt_sync", check_mod.run_prompt_sync),
            ("run_term_sync", lambda: check_mod.run_term_sync([])),
            ("run_sku_sync", check_mod.run_sku_sync),
            ("run_swift_contracts", check_mod.run_swift_contracts),
        ]
        with mock.patch.object(check_mod, "venv_cmd_or_notrun", return_value=(None, notrun)):
            for name, fn in fns:
                with self.subTest(check=name):
                    r = fn()
                    self.assertEqual(r.status, check_mod.NOT_RUN)
                    self.assertEqual(r.detail, notrun.detail)  # 注明缺什么、怎么补
        self.ran.assert_not_called()

    def test_venv_present_runs_script_checks(self):
        venv = ["/venv/bin/python"]
        with mock.patch.object(check_mod, "venv_cmd_or_notrun", return_value=(venv, None)):
            self.assertEqual(check_mod.run_prompt_sync().status, check_mod.PASS)
            self.assertEqual(check_mod.run_sku_sync().status, check_mod.PASS)
            self.assertEqual(check_mod.run_swift_contracts().status, check_mod.PASS)
            self.assertEqual(check_mod.run_term_sync([]).status, check_mod.PASS)
        self.assertEqual(self.ran.call_count, 4)


class CommitFormatRunTest(unittest.TestCase):
    """run_commit_format 端到端(临时 git 仓库)。

    此前它从 run_cmd 返回值的 output 解析 git log,而 run_cmd 成功时 output 为空,
    于是恒报「无新 commit」——三段式规则从未被 check.py 真正执行过(TASK-31.5)。
    """

    GOOD = "feat(x): y\n\nWhy: w\nWhat: t\nImpact: i\n"
    NO_IMPACT = "feat(x): y\n\nWhy: w\nWhat: t\n"

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self._git("init", "-q")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        self._git("config", "commit.gpgsign", "false")
        self._commit("chore: base")
        self.base = self._git("rev-parse", "HEAD").strip()

    def _git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True,
                              text=True, check=True).stdout

    def _commit(self, message: str) -> None:
        self._git("commit", "-q", "--allow-empty", "-m", message)

    def test_commit_missing_impact_fails(self):
        self._commit(self.NO_IMPACT)
        r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.status, check_mod.FAIL)
        self.assertIn("Impact", r.detail)

    def test_complete_commit_passes_with_count(self):
        self._commit(self.GOOD)
        r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(r.detail, "1 个 commit 三段式齐全")

    def test_no_new_commit(self):
        r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(r.detail, "无新 commit")

    def test_counts_each_non_merge_commit(self):
        self._commit(self.GOOD)
        self._commit(self.GOOD)
        r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.detail, "2 个 commit 三段式齐全")

    def test_merge_commits_are_excluded(self):
        """merge commit 的默认消息没有三段式:--no-merges 必须把它排除,只数分支上的提交。"""
        self._git("checkout", "-q", "-b", "side")
        self._commit(self.GOOD)
        self._git("checkout", "-q", "-")
        self._git("merge", "-q", "--no-ff", "--no-edit", "side")
        r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.status, check_mod.PASS)
        self.assertEqual(r.detail, "1 个 commit 三段式齐全")

    def test_unusable_base_fails(self):
        r = check_mod.run_commit_format("no-such-ref", cwd=self.root)
        self.assertEqual(r.status, check_mod.FAIL)
        self.assertIn("no-such-ref", r.detail)

    def test_missing_git_binary_reports_not_run(self):
        """git 命令不存在是环境缺失(NOT-RUN,与 run_cmd 的 FileNotFoundError 同口径),
        不是「提交格式不合格」;git log 自身出错(权限等)仍是 FAIL。"""
        fake = mock.Mock(side_effect=FileNotFoundError("git"))
        with mock.patch.object(check_mod.subprocess, "run", fake):
            r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.status, check_mod.NOT_RUN)
        self.assertIn("git", r.detail)
        self.assertIn("未检查", r.detail)

        fake = mock.Mock(side_effect=PermissionError("denied"))
        with mock.patch.object(check_mod.subprocess, "run", fake):
            r = check_mod.run_commit_format(self.base, cwd=self.root)
        self.assertEqual(r.status, check_mod.FAIL)

    def test_parse_commit_log_splits_sha_and_body(self):
        sep = chr(1)  # commit 之间的分隔符;sha 与正文以 NUL 分隔
        nul = chr(0)
        out = ("sha1" + nul + "feat: a\n\nWhy: w" + sep + "\n"
               + "sha2" + nul + "fix: b\n\nWhy: w" + sep + "\n")
        self.assertEqual(check_mod.parse_commit_log(out), [
            ("sha1", "feat: a\n\nWhy: w"), ("sha2", "fix: b\n\nWhy: w")])
        self.assertEqual(check_mod.parse_commit_log(""), [])


if __name__ == "__main__":
    unittest.main()
