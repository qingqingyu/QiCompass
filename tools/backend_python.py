#!/usr/bin/env python3
"""backend venv 统一定位(单一入口)。

为什么存在:要 import 后端代码的工具脚本(check_* / export_*)都需要 backend venv;
此前各脚本各写一套调用方式,还残留写死的本机绝对路径,在别的机器或 Linux 容器上
直接失败。本模块只做「定位 + 必要时重新执行」,不含任何检查逻辑。

对外三个入口:
- resolve_venv_python() -> Path:找 venv python;找不到抛 ValueError(消息含试过的路径)
- backend_python_cmd() -> list[str]:可直接 subprocess.run 的命令(macOS 上带 arch -arm64)
- ensure_backend_python(probe):当前解释器 import 不了 probe 模块时,用 venv
  重新执行当前脚本(os.execv,参数原样);已在 venv 里仍失败则报错退出 2

环境变量:
- QICOMPASS_BACKEND_PYTHON:显式指定 venv python;设了但文件不存在 → 直接报错,
  不再回退其它候选(配错时不静默落到另一个 python)
- QICOMPASS_REEXEC=1:ensure_backend_python 的防死循环标记(内部使用)

命令行:
- python3 tools/backend_python.py            打印解析出的命令(shlex 引号形态,给人看 / 复制用)
- python3 tools/backend_python.py -- <参数…> 用 backend venv python 执行参数(透传,cwd 不变)
  例:cd backend && python3 ../tools/backend_python.py -- -m pytest tests/test_context_assembler.py
  打印的命令在仓库路径含非 ASCII 时带引号,直接写 $(python3 tools/backend_python.py) 会让
  arch / python 收到带引号的字面路径而失败——脚本里要消费请用透传形态或 import 本模块。

其它脚本 import 本模块前先
  sys.path.insert(0, str(Path(__file__).resolve().parent))
(python3 -I 不会把脚本所在目录放进 sys.path,不能依赖当前目录)。
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"


def resolve_venv_python() -> Path:
    """backend venv python:环境变量 > 本仓 > worktree 回退主仓(venv 不进 git,常只在主仓存在)。"""
    env_override = os.environ.get("QICOMPASS_BACKEND_PYTHON", "").strip()
    if env_override:
        p = Path(env_override).expanduser()
        if p.exists():
            return p
        raise ValueError(
            f"QICOMPASS_BACKEND_PYTHON 指向的文件不存在: {p}"
            "(该变量存在时不回退其它候选,请修正或 unset)"
        )
    candidates = [BACKEND / ".venv" / "bin" / "python"]
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()
        candidates.append(Path(common).parent / "backend" / ".venv" / "bin" / "python")
    except (subprocess.SubprocessError, OSError):
        pass  # 非 git 环境只看本仓
    for c in candidates:
        if c.exists():
            return c
    raise ValueError(
        "backend venv python 找不到(试过 " + "; ".join(str(c) for c in candidates) + ");"
        "可设 QICOMPASS_BACKEND_PYTHON 显式指定,或 cd backend && python3 -m venv .venv"
    )


def backend_python_cmd() -> list[str]:
    """可直接执行的 python 命令;macOS 的 venv 是 arm64,系统 python3 可能是 x86_64,
    须 arch -arm64 强制切片(CLAUDE.md「evalkit 要领」,2026-11-25 实测 dlopen 失败)。"""
    venv = resolve_venv_python()
    if sys.platform == "darwin":
        return ["arch", "-arm64", str(venv)]
    return [str(venv)]


def _missing(probe: tuple[str, ...]) -> list[str]:
    missing = []
    for name in probe:
        try:
            __import__(name)
        except ImportError:
            missing.append(name)
    return missing


def ensure_backend_python(probe: tuple[str, ...] = ("pydantic", "lunar_python")) -> None:
    """当前解释器 import 不了 probe 模块 → 用 backend venv 重新执行本脚本。

    QICOMPASS_REEXEC=1 防死循环:重新执行后仍 import 失败 = venv 缺依赖,
    显式报错并退出 2,不吞异常也不用默认值掩盖。
    """
    if not _missing(probe):
        return
    if os.environ.get("QICOMPASS_REEXEC") == "1":
        print(
            "FAIL(脚本自身错误):backend venv 重新执行后仍无法 import: "
            + ", ".join(_missing(probe))
            + ";venv 可能缺依赖:cd backend && .venv/bin/pip install -r requirements.txt",
            file=sys.stderr,
        )
        sys.exit(2)
    cmd = backend_python_cmd()  # venv 缺失时在此显式抛 ValueError
    print(f"改用 backend venv 重新执行: {shlex.join([*cmd, *sys.argv])}", file=sys.stderr)
    os.environ["QICOMPASS_REEXEC"] = "1"
    os.execvp(cmd[0], [*cmd, *sys.argv])  # execvp 查 PATH(execv 不查,arch 会 FileNotFoundError)


def main() -> int:
    args = sys.argv[1:]
    try:
        cmd = backend_python_cmd()
    except ValueError as e:
        print(f"FAIL(脚本自身错误):{e}", file=sys.stderr)
        return 2
    if not args:
        print(shlex.join(cmd))
        return 0
    # 透传执行:python3 tools/backend_python.py [--] <venv python 的参数…>(cwd 不变)
    if args[0] == "--":
        args = args[1:]
    if not args:
        print("FAIL(脚本自身错误):-- 后没有要交给 venv python 的参数", file=sys.stderr)
        return 2
    try:
        os.execvp(cmd[0], [*cmd, *args])  # execvp 查 PATH(execv 不查,arch 会 FileNotFoundError)
    except OSError as e:
        print(f"FAIL(脚本自身错误):无法执行 {shlex.join(cmd)}:{e}", file=sys.stderr)
        return 2
    return 2  # pragma: no cover(execvp 成功后不返回)


if __name__ == "__main__":
    sys.exit(main())
