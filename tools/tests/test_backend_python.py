"""tools/backend_python.py 单测(不依赖真实 venv:全部经 QICOMPASS_BACKEND_PYTHON 显式指定)。

运行:python3 -m unittest discover -s tools/tests
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import backend_python  # noqa: E402


class ResolveVenvPythonTest(unittest.TestCase):
    def test_env_override_wins(self):
        with tempfile.NamedTemporaryFile() as f:
            with mock.patch.dict(os.environ, {"QICOMPASS_BACKEND_PYTHON": f.name}):
                self.assertEqual(backend_python.resolve_venv_python(), Path(f.name))

    def test_env_override_missing_file_raises_without_fallback(self):
        """显式指定但文件不存在 → 直接报错(配错时不静默落到另一个 python)。"""
        with mock.patch.dict(os.environ, {"QICOMPASS_BACKEND_PYTHON": "/nonexistent/venv/python"}):
            with self.assertRaises(ValueError) as cm:
                backend_python.resolve_venv_python()
        self.assertIn("/nonexistent/venv/python", str(cm.exception))
        self.assertIn("不回退", str(cm.exception))

    def test_no_candidate_anywhere_raises_listing_paths(self):
        with mock.patch.dict(os.environ, {"QICOMPASS_BACKEND_PYTHON": ""}):
            with mock.patch.object(backend_python, "BACKEND", Path("/nonexistent-repo/backend")), \
                 mock.patch.object(backend_python.subprocess, "run", side_effect=OSError("no git")):
                with self.assertRaises(ValueError) as cm:
                    backend_python.resolve_venv_python()
        self.assertIn("backend venv python 找不到", str(cm.exception))
        self.assertIn("/nonexistent-repo/backend/.venv/bin/python", str(cm.exception))


class BackendPythonCmdTest(unittest.TestCase):
    def test_darwin_prefixes_arch(self):
        with mock.patch.dict(os.environ, {"QICOMPASS_BACKEND_PYTHON": sys.executable}):
            with mock.patch.object(backend_python.sys, "platform", "darwin"):
                self.assertEqual(backend_python.backend_python_cmd(),
                                 ["arch", "-arm64", str(Path(sys.executable))])

    def test_non_darwin_is_plain(self):
        with mock.patch.dict(os.environ, {"QICOMPASS_BACKEND_PYTHON": sys.executable}):
            with mock.patch.object(backend_python.sys, "platform", "linux"):
                self.assertEqual(backend_python.backend_python_cmd(),
                                 [str(Path(sys.executable))])


class EnsureBackendPythonTest(unittest.TestCase):
    def test_probe_satisfied_is_noop(self):
        backend_python.ensure_backend_python(probe=())  # 空探针:无缺失 → 直接返回

    def test_reexec_loop_guard_exits_2(self):
        """已在 venv 里(QICOMPASS_REEXEC=1)仍 import 失败 → 显式退出 2,不死循环。"""
        with mock.patch.dict(os.environ, {"QICOMPASS_REEXEC": "1"}):
            with mock.patch("sys.stderr") as err:
                with self.assertRaises(SystemExit) as cm:
                    backend_python.ensure_backend_python(probe=("definitely_missing_module_xyz",))
        self.assertEqual(cm.exception.code, 2)
        self.assertIn("definitely_missing_module_xyz", "".join(call.args[0] for call in err.write.call_args_list))


if __name__ == "__main__":
    unittest.main()
