#!/usr/bin/env python3
r"""check_site_glyphs 规则 5 可见属性集的负向/正向测试(TASK-26,2026-11-30)。

TASK-26 把释义卡属性(data-zh/data-title/data-def)、placeholder 与
meta description / og:title / og:description 的 content 纳入繁中页可见文字
检查。本文件锁五件事:
  1  正向:真实 dist 对扩展后的可见属性集 PASS
  2  负向:繁中页 data-def(释义卡会渲染的文字)混入简体字 → FAIL,
     且报错点名页面与该字(TASK-26 复核发现的「七杀/偏财」漏网回归锁)
  3  边界:data-q(Library 检索键,有意含简体、不显示)混入简体字 → 仍 PASS
  4  边界:data-placeholder(未点名的 data-* 变体)混入简体字 → 仍 PASS
     (属性名起点锚 (?<![\w-]) 拦中段误吸的回归锁)
  5  正向:裸 placeholder(可见面)混入简体字 → FAIL 并点名
     (与 4 互为镜像:加固不许把真可见属性漏出去)

dist 变更全部在临时副本上做(真实 dist 只读)。
用法(仓库根):python3 -I site/tests/test_glyphs_visible_attrs.py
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

passed: list[str] = []
failed: list[str] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    (passed if ok else failed).append(name)
    mark = "PASS" if ok else "FAIL"
    print(f"{mark}: {name}" + (f" — {detail}" if detail else ""))


def run_checker(dist: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CHECKER), "--dist", str(dist)],
        cwd=REPO,
        capture_output=True,
        text=True,
    )


def copy_dist(tmp: Path, name: str = "dist") -> Path:
    d = tmp / name
    shutil.copytree(DIST, d)
    return d


def main() -> int:
    if not DIST.is_dir():
        print(f"SKIP: dist 不存在({DIST})——先 cd site && npm run build")
        return 0
    page = DIST / "zh-hant.html"  # 手写释义卡(日主/十神)宿主;十神页的 data-def 随 zhHant 落地才出现
    if not page.is_file():
        print(f"SKIP: 夹具宿主页不存在({page})")
        return 0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1 正向:真实 dist 对扩展后可见属性集 PASS
        proc = run_checker(copy_dist(tmp))
        record(
            "正向:dist 对含释义卡属性的可见面检查 PASS",
            proc.returncode == 0,
            proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:200],
        )

        # 2 负向:data-def 混入简体字 → FAIL 并点名页面与字
        d = copy_dist(tmp, "dist-inject")
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = re.sub(r'(data-def="[^"]*?)"', r"\1杀\"", text, count=1)
        if injected == text:
            record("负向:data-def 注入简体字", False, "注入失败:data-def 属性没找到")
        else:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d)
            out = proc.stdout + proc.stderr
            ok = (
                proc.returncode == 1
                and "zh-hant.html" in out
                and "杀" in out
                and "非 Big5" in out
            )
            record(
                "负向:data-def 混入简体字 → FAIL 并点名页面与该字",
                ok,
                f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""),
            )

        # 3 边界:data-q 检索键混入简体字 → 不算可见文字,仍 PASS
        # (?=[ >]) 锚定真 <p> 标签:裸 "<p" 前缀会命中 <path(SVG),把属性
        # 注进 path 标签损坏夹具——测的还是 data-q 排除,但损坏标签依赖
        # path d 值不含 > 才不炸 TAG_RE,勿回退成裸前缀替换
        d = copy_dist(tmp, "dist-dataq")
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = re.sub(r"<p(?=[ >])", '<p data-q="杀财"', text, count=1)
        if injected != text:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d)
            record(
                "边界:data-q 检索键含简体字 → 仍 PASS(不显示,有意排除)",
                proc.returncode == 0,
                (proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:120]),
            )
        else:
            record(
                "边界:data-q 检索键含简体字 → 仍 PASS(不显示,有意排除)",
                False,
                "注入失败:zh-hant.html 里没有真 <p> 标签",
            )

        # 4 边界:data-placeholder(检查器没点名的前缀变体)混入简体字 → 仍 PASS
        # 属性名起点锚 (?<![\w-]) 必须拦住从 data- 连字符后中段起扫的误吸
        d = copy_dist(tmp, "dist-dataph")
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = re.sub(r"<p(?=[ >])", '<p data-placeholder="杀"', text, count=1)
        if injected != text:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d)
            record(
                "边界:data-placeholder 前缀变体含简体字 → 仍 PASS(不在可见属性点名表)",
                proc.returncode == 0,
                (proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:120]),
            )
        else:
            record(
                "边界:data-placeholder 前缀变体含简体字 → 仍 PASS(不在可见属性点名表)",
                False,
                "注入失败:zh-hant.html 里没有真 <p> 标签",
            )

        # 5 正向(placeholder 是可见面):裸 placeholder 混入简体字 → FAIL 并点名
        # 与 4 互为镜像:锚点加固只许拦 data-* 变体,不许把真 placeholder 漏出可见面
        d = copy_dist(tmp, "dist-ph")
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = re.sub(r"<p(?=[ >])", '<p placeholder="杀"', text, count=1)
        if injected != text:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d)
            out = proc.stdout + proc.stderr
            record(
                "正向:裸 placeholder 混入简体字 → FAIL 并点名(placeholder 是可见面)",
                proc.returncode == 1 and "zh-hant.html" in out and "杀" in out,
                f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""),
            )
        else:
            record(
                "正向:裸 placeholder 混入简体字 → FAIL 并点名(placeholder 是可见面)",
                False,
                "注入失败:zh-hant.html 里没有真 <p> 标签",
            )

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
