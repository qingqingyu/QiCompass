#!/usr/bin/env python3
"""重新生成合盘 prompt 字节快照(tests/fixtures/prompt_snapshots/compat_*.txt)。

什么时候跑:改了合盘模板(compatibility_free / compatibility_paid 的 .md),或改了合盘 prompt
的组装格式,`tests/test_context_assembler.py::test_compat_prompt_bytes_equal_snapshot` 红了、
且确认变化是有意的。渲染路径与那个测试完全相同(resolve_server_context →
_prepare_prompt_and_key,同一个 _compat_request / _FIXED_NOW / _pin_now),只是把结果写回快照
文件而不是比对——快照是合盘 prompt 的唯一字节锚(CLAUDE.md「服务端组装 · hash 即绑定守护栏」),
生成办法必须可复现,所以本脚本进仓库。

用法:
    python3 tools/regen_prompt_snapshots.py              # 三语 × 两模块,共 6 个
    python3 tools/regen_prompt_snapshots.py zh           # 只重生成某种语言(zh / zh-hant / en)

跑完自查(必做):`git diff -- backend/tests/fixtures/prompt_snapshots/` 只许模板文字行变化;
两人命盘数据行、定性评估、流年同步表逐字节不变——变了说明动到了组装格式,回头查。
每日运势快照(daily_*.txt)不在这里:它跟 daily_fortune 模板走,本次没有需要。

不调 AI。退出码:0 = 写回成功;2 = 语言参数非法或 venv 缺失;其余非 0 = 渲染失败等异常原样上抛。
import app 要 backend venv(pydantic / lunar_python),缺失时经 backend_python 重新执行。
JWT_SECRET_KEY:app.config 在 import 期强制要求;渲染用不到鉴权,缺省给占位值(有真值不覆盖,
与 backend/conftest.py 给测试的口径相同)。
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
# backend/ 必须排在 tools/ 之前:两边都有 tests 包,本脚本要的是 backend/tests(test_context_assembler)。
# 先删再插而不是直接 insert:本模块除作脚本运行外,还会被单测 exec_module 加载(pytest 进程里
# backend/ 已在 sys.path 的较后位置)——直接 insert 会堆积重复项,或让 tools/ 抢到 backend/ 前面
for _entry in (str(Path(__file__).resolve().parent), str(BACKEND)):   # 先 tools 后 backend → backend 排最前
    while _entry in sys.path:
        sys.path.remove(_entry)
    sys.path.insert(0, _entry)

from backend_python import ensure_backend_python  # noqa: E402

os.environ.setdefault("JWT_SECRET_KEY", "snapshot-regen-placeholder-not-a-secret")
ensure_backend_python(("pydantic", "lunar_python", "pytest"))

LANGUAGES = ("zh", "zh-hant", "en")
MODULES = ("compatibility_free", "compatibility_paid")


SNAPSHOT_DIR = BACKEND / "tests" / "fixtures" / "prompt_snapshots"


def _check_languages(languages: list[str]) -> None:
    """语言只认 LANGUAGES 三个值。快照文件名由 language 拼出来,所以校验放在写文件的函数里
    (regenerate 自己也调),不只靠命令行入口——绕过 main 直接调用也写不到目录外。"""
    invalid = [lang for lang in languages if lang not in LANGUAGES]
    if invalid:
        raise ValueError(f"非法语言:{invalid}(合法值:{list(LANGUAGES)})")


def regenerate(languages: list[str], *, snap_dir: Path = SNAPSHOT_DIR) -> list[Path]:
    """按 test_context_assembler 的同一固定 now 渲染并写回快照;返回写过的文件。

    单测(tests/test_prompt_snapshot_regen.py)把 snap_dir 指到临时目录,再与仓库里的快照
    逐字节比对——保证本脚本的渲染路径与比对路径不分叉。渲染失败原样上抛。
    """
    _check_languages(languages)
    import pytest

    from tests import test_context_assembler as t

    written: list[Path] = []
    with pytest.MonkeyPatch.context() as mp:
        t._pin_now(mp)
        for language in languages:
            for module in MODULES:
                request = t._compat_request().model_copy(update={"module": module})
                resolved = asyncio.run(t._resolve(request, language))
                prompt = t._render(resolved, language).prompt
                out = snap_dir / f"compat_{language}_{module}.txt"
                out.write_text(prompt, encoding="utf-8")
                written.append(out)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="regen_prompt_snapshots",
        description="重新生成合盘 prompt 字节快照(与 test_context_assembler 同一渲染路径与固定 now)",
    )
    parser.add_argument("languages", nargs="*", default=None,
                        help="只重生成这些语言(默认 zh zh-hant en)")
    args = parser.parse_args(argv)
    languages = args.languages or list(LANGUAGES)
    try:
        _check_languages(languages)
    except ValueError as e:
        # 只接「参数不合法」这一种;渲染期异常原样上抛(pydantic 的 ValidationError 也是
        # ValueError 子类,所以校验单独先做,不把 regenerate 整个包进 try)
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    for path in regenerate(languages):
        print(f"wrote {path.relative_to(ROOT)}")
    print("自查:git diff -- backend/tests/fixtures/prompt_snapshots/ 只许模板文字行变化"
          "(命盘数据行 / 定性评估 / 流年同步表逐字节不变)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
