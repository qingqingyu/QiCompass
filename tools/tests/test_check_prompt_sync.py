"""tools/check_prompt_sync.py 的覆盖面回归(① 组必须真的比对合盘组)。

背景:TASK-30.6 删掉 alias "compatibility" 后,① 的循环按 module 名直接查
builders,合盘组悄悄退出比对(只剩 daily_fortune),脚本仍报 PASS。
本测试跑真实脚本,断言 ① 的输出里合盘组与每日组都在。

运行:python3 -m unittest discover -s tools/tests(backend venv 缺失时 SKIP)
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "tools" / "check_prompt_sync.py"


class CheckPromptSyncCoverageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=str(ROOT),
                                  capture_output=True, text=True, timeout=600)
        if cls.proc.returncode == 2 and "backend venv" in (cls.proc.stderr + cls.proc.stdout):
            raise unittest.SkipTest("backend venv 不可用,check_prompt_sync 无法运行")

    def test_group_one_compares_both_compat_and_daily(self):
        out = self.proc.stdout
        self.assertIn("compatibility_free     assembler", out, "① 未比对合盘组(builder 组映射丢失)")
        self.assertIn("compatibility_free     promo", out, "① 未比对合盘组(promo 侧)")
        self.assertIn("daily_fortune          assembler", out, "① 未比对每日组(组装器侧)")
        self.assertIn("daily_fortune          promo", out, "① 未比对每日组(promo 侧)")

    def test_overall_pass(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout[-800:] + self.proc.stderr[-400:])


if __name__ == "__main__":
    unittest.main()
