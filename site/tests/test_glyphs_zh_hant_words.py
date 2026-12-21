#!/usr/bin/env python3
r"""check_site_glyphs 规则 7 繁中误写词表的负向/正向测试(TASK-29,2026-11-30)。

规则 7:zh-hant 页可见文字出现 ZH_HANT_WORD_DENYLIST 词表写法(伙伴/合伙)
→ FAIL,报错写明页面、命中的词、建议写法与上下文片段。本文件锁五件事:
  1  负向:繁中页正文(文本节点)写「伙伴」→ FAIL,点名页面、词与建议写法
  2  负向:写在 data-def(释义卡渲染的可见属性)里 → FAIL
  3  边界:写在 data-q(Library 检索键,不显示,有意排除)里 → 仍 PASS
  4  边界:「伙食」→ 仍 PASS(按词匹配不按单字,不误伤繁体正确写法)
  5  边界:en 页出现「伙伴」→ 仍 PASS(规则 7 只管繁中页;夹具的 SC 码位
     手工补上这两个字——模拟「en 页真用了这两个词时字体重建后」的状态,
     排除规则 2 缺字干扰,只隔离规则 7 的作用域)

dist 变更全部在临时副本上做(真实 dist 只读)。
用法(仓库根):python3 -I site/tests/test_glyphs_zh_hant_words.py
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
SITE = REPO / "site"
DIST = SITE / "dist"
FONTS = SITE / "public" / "fonts"
CHECKER = REPO / "tools" / "check_site_glyphs.py"

# 夹具注入用词:都 Big5 可编码,规则 5 不会抢跑(与本文件第 1 条用例同前提)
WORD = "伙伴"
WORD_OK = "伙食"  # 繁体正确写法,不在词表

passed: list[str] = []
failed: list[str] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    (passed if ok else failed).append(name)
    mark = "PASS" if ok else "FAIL"
    print(f"{mark}: {name}" + (f" — {detail}" if detail else ""))


def run_checker(dist: Path, fonts: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(CHECKER), "--dist", str(dist)]
    if fonts is not None:
        cmd += ["--fonts", str(fonts)]
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)


def copy_dist(tmp: Path, name: str = "dist") -> Path:
    d = tmp / name
    shutil.copytree(DIST, d)
    return d


def copy_fonts_with_codepoints(tmp: Path, name: str, font_file: str, word: str) -> Path:
    """字体目录副本:指定字体条目的码位补上 word 各字(sha256 与 woff2 不动,规则 1 仍过)。

    字体子集按真实用字构建:测试往页面里注入的词只要站点正文没用到,它的字就不在子集里,
    规则 2(缺字)会抢在规则 7 前面报错,测不到规则 7 的作用域。注入哪个腿就补哪个腿:
    en 页 CJK ⊆ SC(knowfate-sc.woff2);繁中页 ⊆ TC ∪ SC,但注入的词只补 TC 腿
    (繁体第 0 片 knowfate-tc-0.woff2,TASK-48 起繁体按片拆;第 0 片不带 unicode-range,
    只补清单码位就能过规则 8 的三方一致)——补 SC 会让「伙」同时进 en 腿的覆盖面,
    与 en 页用例的前提混淆。
    """
    d = tmp / name
    shutil.copytree(FONTS, d)
    cov_path = d / "coverage.json"
    cov = json.loads(cov_path.read_text(encoding="utf-8"))
    extra = sorted({ord(ch) for ch in word})
    patched = 0
    for entry in cov.get("fonts", []):
        if entry.get("file") == font_file:
            cps = set(entry["codepoints"]) | set(extra)
            entry["codepoints"] = sorted(cps)
            patched += 1
    if patched != 1:
        raise RuntimeError(f"coverage.json 里 {font_file} 条目数异常:{patched}")
    cov_path.write_text(json.dumps(cov, ensure_ascii=False), encoding="utf-8")
    return d


def inject_before_close_p(text: str, word: str) -> str:
    """把 word 追加进首个 </p> 前的文本节点末尾(可见文字注入)。"""
    return text.replace("</p>", f"{word}</p>", 1)


def main() -> int:
    if not DIST.is_dir():
        print(f"SKIP: dist 不存在({DIST})——先 cd site && npm run build")
        return 0
    if not FONTS.is_dir():
        print(f"SKIP: fonts 目录不存在({FONTS})")
        return 0
    page = DIST / "zh-hant.html"
    if not page.is_file():
        print(f"SKIP: 夹具宿主页不存在({page})")
        return 0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1 负向:繁中页正文写「伙伴」→ FAIL,点名页面、词与建议写法
        d = copy_dist(tmp, "dist-text")
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = inject_before_close_p(text, WORD)
        if injected == text:
            record("负向:正文注入「伙伴」", False, "注入失败:zh-hant.html 里没有 </p>")
        else:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d)
            out = proc.stdout + proc.stderr
            ok = (
                proc.returncode == 1
                and "zh-hant.html" in out
                and "伙伴" in out
                and "夥伴" in out
                and "误写" in out
            )
            record(
                "负向:繁中页正文写「伙伴」→ FAIL,点名页面/词/建议写法",
                ok,
                f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""),
            )

        # 2 负向:data-def(释义卡可见属性)写「伙伴」→ FAIL
        d = copy_dist(tmp, "dist-datadef")
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = re.sub(r'(data-def="[^"]*?)"', r"\1伙伴\"", text, count=1)
        if injected == text:
            record("负向:data-def 注入「伙伴」", False, "注入失败:data-def 属性没找到")
        else:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d)
            out = proc.stdout + proc.stderr
            ok = proc.returncode == 1 and "伙伴" in out and "夥伴" in out
            record(
                "负向:data-def 写「伙伴」→ FAIL(释义卡属性在可见面)",
                ok,
                f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""),
            )

        # 3 边界:data-q(检索键,不显示,有意排除)写「伙伴」→ 仍 PASS
        # (?=[ >]) 锚定真 <p> 标签,防误中 SVG <path(test_glyphs_visible_attrs 同款)
        # TC 腿码位夹具内补「伙」:TASK-29 把全站 伙伴 改成 夥伴后,TC 子集不再含「伙」,
        # 不补则规则 2 缺字抢跑(2026-12-17 TASK-39 验收时发现本用例在 main 上就是红的)
        d = copy_dist(tmp, "dist-dataq")
        fonts = copy_fonts_with_codepoints(tmp, "fonts-dataq", "knowfate-tc-0.woff2", WORD)
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = text.replace("<p>", f'<p data-q="{WORD}">', 1)
        injected = injected if injected != text else text.replace("<p ", f'<p data-q="{WORD}" ', 1)
        if injected != text:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d, fonts=fonts)
            record(
                "边界:data-q 检索键写「伙伴」→ 仍 PASS(不显示,有意排除)",
                proc.returncode == 0,
                (proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:120]),
            )
        else:
            record(
                "边界:data-q 检索键写「伙伴」→ 仍 PASS(不显示,有意排除)",
                False,
                "注入失败:zh-hant.html 里没有真 <p> 标签",
            )

        # 4 边界:「伙食」(繁体正确写法)→ 仍 PASS(按词匹配,不误伤);TC 腿码位同上补「伙」
        d = copy_dist(tmp, "dist-huoshi")
        fonts = copy_fonts_with_codepoints(tmp, "fonts-huoshi", "knowfate-tc-0.woff2", WORD_OK)
        target = d / "zh-hant.html"
        text = target.read_text(encoding="utf-8")
        injected = inject_before_close_p(text, WORD_OK)
        if injected != text:
            target.write_text(injected, encoding="utf-8")
            proc = run_checker(d, fonts=fonts)
            record(
                "边界:「伙食」→ 仍 PASS(按词匹配不按单字,不误伤繁体正确写法)",
                proc.returncode == 0,
                (proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:120]),
            )
        else:
            record(
                "边界:「伙食」→ 仍 PASS(按词匹配不按单字,不误伤繁体正确写法)",
                False,
                "注入失败:zh-hant.html 里没有 </p>",
            )

        # 5 边界:en 页写「伙伴」→ 仍 PASS(规则 7 只管繁中页;SC 码位夹具内补齐)
        d = copy_dist(tmp, "dist-en")
        fonts = copy_fonts_with_codepoints(tmp, "fonts-en", "knowfate-sc.woff2", WORD)
        en_page = d / "en.html"
        if not en_page.is_file():
            record("边界:en 页写「伙伴」→ 仍 PASS", False, f"en.html 不存在({en_page})")
        else:
            text = en_page.read_text(encoding="utf-8")
            injected = inject_before_close_p(text, WORD)
            if injected == text:
                record("边界:en 页写「伙伴」→ 仍 PASS", False, "注入失败:en.html 里没有 </p>")
            else:
                en_page.write_text(injected, encoding="utf-8")
                proc = run_checker(d, fonts=fonts)
                out = proc.stdout + proc.stderr
                # 断言用规则 7 错误行特征词,不能用「误写」二字——PASS 摘要
                # 行本身含「繁中误写词表 N 词 0 命中」
                ok = proc.returncode == 0 and "含误写" not in out and "应作" not in out
                record(
                    "边界:en 页写「伙伴」→ 仍 PASS(规则 7 只管繁中页)",
                    ok,
                    f"exit={proc.returncode} " + (out.strip().splitlines()[-1] if out.strip() else proc.stderr[:120]),
                )

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
