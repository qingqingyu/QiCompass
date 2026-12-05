"""tools/check.py 纯函数单测(不碰真实仓库:被测函数只接收文本 / 列表)。

运行:python3 -m unittest discover -s tools/tests
"""

from __future__ import annotations

import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
