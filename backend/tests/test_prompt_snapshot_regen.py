"""tools/regen_prompt_snapshots.py 的产出 = 仓库里的合盘 prompt 快照(逐字节)。

合盘快照是 prompt 的唯一字节锚(test_context_assembler.test_compat_prompt_bytes_equal_snapshot
比对),生成脚本进仓库后由本测试保证「脚本的渲染路径」与「比对路径」不分叉——分叉意味着下次
有人照脚本重新生成,命盘数据行会被悄悄换掉而人只在 diff 里看见一片模板文字。
不调 AI;跑三语 × 两模块。
"""
from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from types import ModuleType

import pytest

_TOOL = Path(__file__).resolve().parents[2] / "tools" / "regen_prompt_snapshots.py"
_COMMITTED = Path(__file__).parent / "fixtures" / "prompt_snapshots"


@lru_cache(maxsize=1)
def _load_tool() -> ModuleType:
    """只加载一次:工具模块顶层有 sys.path 调整与 JWT 占位等副作用(已做成幂等),没必要每个用例重跑。"""
    spec = importlib.util.spec_from_file_location("regen_prompt_snapshots", _TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)   # 模块顶部的 ensure_backend_python 在 venv 里是 no-op
    return module


def test_regen_tool_reproduces_committed_snapshots(tmp_path):
    tool = _load_tool()
    written = tool.regenerate(["zh", "zh-hant", "en"], snap_dir=tmp_path)
    assert len(written) == 6
    for path in written:
        assert path.read_bytes() == (_COMMITTED / path.name).read_bytes(), (
            f"{path.name}:脚本重生成结果与仓库快照不一致——要么模板改了没重生成快照,"
            f"要么脚本的渲染路径与 test_context_assembler 分叉了")


def test_regen_tool_rejects_unknown_language(tmp_path, capsys):
    tool = _load_tool()
    assert tool.main(["ja"]) == 2
    assert "非法语言" in capsys.readouterr().err
    # 校验在写文件的函数里,不只靠命令行入口:绕过 main 直接调用(含目录穿越形态)也写不出去
    # (用独立子目录:conftest 会在 tmp_path 根下放自己的 quota db,不能断言根目录为空)
    snap = tmp_path / "snap"
    snap.mkdir()
    with pytest.raises(ValueError, match="非法语言"):
        tool.regenerate(["../escape"], snap_dir=snap)
    assert list(snap.iterdir()) == []
