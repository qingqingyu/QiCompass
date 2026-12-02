"""tools/check.py 纯函数单测(不碰真实仓库:被测函数只接收文本 / 列表)。

运行:python3 -m unittest discover -s tools/tests
"""

from __future__ import annotations

import unittest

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

    def test_prompt_builder_swift_selects_prompt_sync_and_binding(self):
        ids = check_mod.select_check_ids(
            ["ios/QiCompass/QiCompass/Services/PromptContextBuilder.swift"], check_mod.CHECKS)
        self.assertIn("prompt-sync", ids)
        self.assertIn("context-binding", ids)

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


class CommitFormatTest(unittest.TestCase):
    GOOD = "feat(x): y\n\nWhy: w\nWhat: t\nImpact: i\n"

    def test_good_body_passes(self):
        self.assertEqual(check_mod.check_commit_bodies([("abc123", self.GOOD)]), [])

    def test_fullwidth_colon_passes(self):
        body = self.GOOD.replace("Why:", "Why:").replace("What:", "What:").replace("Impact:", "Impact:")
        self.assertEqual(check_mod.check_commit_bodies([("abc123", body)]), [])

    def test_missing_impact_fails_with_hash(self):
        bad = "feat(x): y\n\nWhy: w\nWhat: t\n"
        problems = check_mod.check_commit_bodies([("deadbeef1234", bad)])
        self.assertEqual(len(problems), 1)
        self.assertIn("deadbeef1234", problems[0])
        self.assertIn("Impact", problems[0])


if __name__ == "__main__":
    unittest.main()
