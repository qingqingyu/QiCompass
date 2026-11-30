#!/usr/bin/env python3
"""check_site_glyphs 规则 6(页面引用脚本缺字检查,TASK-28)的正向/负向测试。

锁三件事:
  1  正向:真实 dist 的脚本覆盖检查 PASS(en/zh-hant 页引用的 _astro/*.js
     CJK ⊆ SC ∪ TC)
  2  负向:往 dist 副本的某个页面引用脚本写入字体里没有的字(㐀 U+3400,
     实测不在 SC ∪ TC 码位)→ FAIL 并点名脚本与该字
  3  负向:dist 副本删掉某个被引用的脚本 → FAIL 点名「脚本不存在」
     (缺文件静默跳过 = 覆盖面静默缩水,同一态度)

dist 变更全部在临时副本上做(真实 dist 只读)。
用法(仓库根):python3 -I site/tests/test_glyphs_script_coverage.py
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
SITE = REPO / "site"
DIST = SITE / "dist"
CHECKER = REPO / "tools" / "check_site_glyphs.py"
# 负向注入字:Ext A 首字,实测不在 SC ∪ TC 码位(is_cjk 范围内,字体子集没有)
INJECT_CHAR = "㐀"  # 㐀

passed: list[str] = []
failed: list[str] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    (passed if ok else failed).append(name)
    print(("PASS" if ok else "FAIL") + f": {name}" + (f" — {detail}" if detail else ""))


def run_checker(dist: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CHECKER), "--dist", str(dist)],
        cwd=REPO, capture_output=True, text=True,
    )


def copy_dist(tmp: Path, name: str) -> Path:
    d = tmp / name
    shutil.copytree(DIST, d)
    return d


def referenced_script(dist: Path) -> str:
    """dist 里任一 en/zh-hant 页引用的第一个 /_astro/*.js(注入宿主)。"""
    src_re = re.compile(r'<script[^>]*\bsrc="(/[^"]+\.js)"')
    for sub in ("en", "zh-hant"):
        for p in sorted((dist / sub).rglob("*.html")):
            m = src_re.search(p.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
    raise AssertionError("fixture: dist 页面没有引用任何 /_astro 脚本")


def main() -> int:
    if not DIST.is_dir():
        print(f"SKIP: dist 不存在({DIST})——先 cd site && npm run build")
        return 0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1 正向:真实 dist PASS(脚本覆盖规则开启后仍绿)
        d = copy_dist(tmp, "dist-ok")
        proc = run_checker(d)
        record(
            "正向:dist 对脚本缺字检查 PASS",
            proc.returncode == 0,
            (proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:160]),
        )

        # 2 负向:脚本里写入字体没有的字 → FAIL 点名脚本与字
        d = copy_dist(tmp, "dist-inject")
        src = referenced_script(d)
        target = d / src.lstrip("/")
        target.write_text(target.read_text(encoding="utf-8") + f'/* {INJECT_CHAR} */',
                          encoding="utf-8")
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        ok = proc.returncode == 1 and src in out and INJECT_CHAR in out and "脚本缺字" in out
        record(
            "负向:引用脚本混入缺字 → FAIL 并点名脚本与该字",
            ok,
            f"exit={proc.returncode} " + (out.strip().splitlines()[0][:150] if out.strip() else ""),
        )

        # 3 负向:被引用脚本文件缺失 → FAIL 点名「脚本不存在」
        d = copy_dist(tmp, "dist-missing")
        src = referenced_script(d)
        (d / src.lstrip("/")).unlink()
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        ok = proc.returncode == 1 and src in out and "脚本不存在" in out
        record(
            "负向:引用脚本文件缺失 → FAIL 并点名",
            ok,
            f"exit={proc.returncode} " + (out.strip().splitlines()[0][:150] if out.strip() else ""),
        )

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
