#!/usr/bin/env python3
r"""check_site_glyphs 规则 8 / 9(繁体分片三方一致 + 只预载第 0 片,TASK-48)的负向 / 正向测试。

规则 8:coverage.json ↔ dist/fonts/*.woff2 ↔ dist 里的 CSS 对繁体各片逐码位一致;
规则 9:繁中页只 preload knowfate-tc-0.woff2,en 页不 preload 繁体片。本文件锁:

  1  正向:真实 dist PASS
  2  负向:尾片 @font-face 的 unicode-range 少一个码位 → FAIL 点名样式表与片
  3  负向:尾片 @font-face 被去掉 unicode-range → FAIL(没有 range 的尾片 = 整包按需)
  4  负向:第 0 片被加上 unicode-range → FAIL(主字体面不得带 range,行高度量会变)
  5  负向:dist CSS 引用清单里没有的繁体片(改 src 文件名)→ FAIL
  6  负向:coverage.json 里尾片的 unicodeRange 与 codepoints 不一致 → FAIL
  7  负向:dist/fonts 少一片(拷贝落后)→ FAIL
  8  负向:繁中页多 preload 一个尾片 / 去掉第 0 片 preload → FAIL;en 页 preload 繁体片 → FAIL
  9  负向:繁体 @font-face 的声明畸形(src 没有值)→ FAIL 清单点名样式表,不是 traceback
 10 负向:字体目录里混进 knowfate-tc-01.woff2 这种带前导零的片名(清单也登记了)→ FAIL 点名
     (不能当普通字体放过:按序号建字典时它会遮盖同序号的合法片)
 11 负向:第 0 片的 @font-face 被挪到最后一个尾片之后 → FAIL(第 0 片须是 family 的首个 face,
     行高度量取它的)

dist / fonts 变更全部在临时副本上做(真实产物只读)。
用法(仓库根):python3 -I site/tests/test_glyphs_tc_slices.py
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
sys.path.insert(0, str(REPO / "tools"))
from tc_font_slices import format_unicode_range, parse_unicode_range  # noqa: E402

passed: list[str] = []
failed: list[str] = []
TAIL = "knowfate-tc-1.woff2"   # 夹具里当替身的尾片(真实分片下第 0 片之外至少还有一片)


def record(name: str, ok: bool, detail: str = "") -> None:
    (passed if ok else failed).append(name)
    print(("PASS" if ok else "FAIL") + f": {name}" + (f" — {detail}" if detail else ""))


def run_checker(dist: Path, fonts: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(CHECKER), "--dist", str(dist)]
    if fonts is not None:
        cmd += ["--fonts", str(fonts)]
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)


def copy_dist(tmp: Path, name: str) -> Path:
    d = tmp / name
    shutil.copytree(DIST, d)
    return d


def copy_fonts(tmp: Path, name: str) -> Path:
    d = tmp / name
    shutil.copytree(FONTS, d)
    return d


def tc_css(dist: Path, filename: str) -> Path:
    """dist 里声明了指定繁体片 @font-face 的样式表(真实产物里各片都在主样式表,每片只在一处声明)。"""
    hits = [p for p in sorted(dist.rglob("*.css")) if f"/fonts/{filename}" in p.read_text(encoding="utf-8")]
    if len(hits) != 1:
        raise AssertionError(f"fixture: 期望恰有一个样式表声明 {filename} 的 @font-face,实际 {hits}")
    return hits[0]


def rewrite_face(css_path: Path, filename: str, mutate) -> None:
    """对 src 为 filename 的 @font-face 块套用 mutate(块文本 → 新块文本);找不到即夹具失败。"""
    text = css_path.read_text(encoding="utf-8")
    pattern = re.compile(r"@font-face\s*\{[^{}]*\}")
    for m in pattern.finditer(text):
        if f"/fonts/{filename}" in m.group(0):
            new = mutate(m.group(0))
            if new == m.group(0):
                raise AssertionError(f"fixture: mutate 没有改动 {filename} 的块")
            css_path.write_text(text[:m.start()] + new + text[m.end():], encoding="utf-8")
            return
    raise AssertionError(f"fixture: dist CSS 里没有 {filename} 的 @font-face")


def main() -> int:
    if not DIST.is_dir():
        print(f"SKIP: dist 不存在({DIST})——先 cd site && npm run build")
        return 0
    if not (FONTS / TAIL).exists():
        print(f"SKIP: 夹具尾片 {TAIL} 不存在(分片数变了?改本文件的 TAIL)")
        return 0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1 正向
        proc = run_checker(copy_dist(tmp, "dist-ok"))
        record("正向:真实 dist 繁体分片三方一致 + 只预载第 0 片 PASS", proc.returncode == 0,
               proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[:200])

        # 2 尾片 range 少一个码位
        d = copy_dist(tmp, "dist-range-missing")
        css = tc_css(d, TAIL)
        def drop_last(block: str) -> str:
            # 把该片的 range 换成「少最后一个码位」的等价写法(用生成器同一套格式化,排除写法差异的干扰);
            # 压缩后的 CSS 里 range 是块内最后一个声明,后面没有分号直接接 '}'
            cps = parse_unicode_range(re.search(r"unicode-range:([^;}]*?)[;}]", block).group(1))
            return re.sub(r"unicode-range:[^;}]*", f"unicode-range:{format_unicode_range(cps - {max(cps)})}", block)
        rewrite_face(css, TAIL, drop_last)
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:尾片 unicode-range 少一个码位 → FAIL 点名片与样式表",
               proc.returncode == 1 and TAIL in out and "unicode-range 与 coverage.json 不一致" in out and css.name in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 3 尾片去掉 unicode-range
        d = copy_dist(tmp, "dist-range-stripped")
        css = tc_css(d, TAIL)
        rewrite_face(css, TAIL, lambda b: re.sub(r"unicode-range:[^;}]*;?", "", b))  # 连同分号一起拿掉
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:尾片 @font-face 缺 unicode-range → FAIL",
               proc.returncode == 1 and TAIL in out and "缺 unicode-range" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 4 第 0 片被加上 unicode-range
        d = copy_dist(tmp, "dist-slice0-ranged")
        css = tc_css(d, "knowfate-tc-0.woff2")
        # 压缩 CSS 里块内最后一个声明没有分号:先补分号再追加
        rewrite_face(css, "knowfate-tc-0.woff2", lambda b: b.rstrip()[:-1].rstrip(";") + ";unicode-range:U+0-10FFFF}")
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:第 0 片 @font-face 带 unicode-range → FAIL",
               proc.returncode == 1 and "knowfate-tc-0.woff2" in out and "不得带 unicode-range" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 5 CSS 引用清单外的繁体片
        d = copy_dist(tmp, "dist-unknown-slice")
        css = tc_css(d, TAIL)
        rewrite_face(css, TAIL, lambda b: b.replace(f"/fonts/{TAIL}", "/fonts/knowfate-tc-99.woff2"))
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:dist CSS 引用清单外的繁体片 → FAIL",
               proc.returncode == 1 and "knowfate-tc-99.woff2" in out and "没有繁体片 knowfate-tc-1" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 6 coverage.json 尾片 unicodeRange 与 codepoints 不一致
        d = copy_dist(tmp, "dist-cov-range")
        fonts = copy_fonts(tmp, "fonts-cov-range")
        cov_path = fonts / "coverage.json"
        cov = json.loads(cov_path.read_text(encoding="utf-8"))
        entry = next(e for e in cov["fonts"] if e["file"] == TAIL)
        cps = set(entry["codepoints"])
        entry["unicodeRange"] = format_unicode_range(cps - {min(cps)})
        cov_path.write_text(json.dumps(cov), encoding="utf-8")
        proc = run_checker(d, fonts)
        out = proc.stdout + proc.stderr
        record("负向:coverage.json 尾片 unicodeRange 与 codepoints 不一致 → FAIL",
               proc.returncode == 1 and TAIL in out and "unicodeRange 与 codepoints 不一致" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 7 dist/fonts 少一片
        d = copy_dist(tmp, "dist-missing-file")
        (d / "fonts" / TAIL).unlink()
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:dist/fonts 少一个繁体片 → FAIL 点名",
               proc.returncode == 1 and f"dist/fonts 缺 {TAIL}" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 8 preload 规则
        slice0_preload = '<link rel="preload" href="/fonts/knowfate-tc-0.woff2" as="font" type="font/woff2" crossorigin>'
        d = copy_dist(tmp, "dist-preload-tail")
        page = d / "zh-hant.html"
        text = page.read_text(encoding="utf-8")
        if slice0_preload not in text:
            record("负向:繁中页多 preload 一个尾片 → FAIL", False, "夹具:zh-hant.html 里找不到第 0 片 preload 标签")
        else:
            page.write_text(text.replace(slice0_preload, slice0_preload +
                                         '<link rel="preload" href="/fonts/knowfate-tc-1.woff2" as="font" type="font/woff2" crossorigin>', 1),
                            encoding="utf-8")
            proc = run_checker(d)
            out = proc.stdout + proc.stderr
            record("负向:繁中页多 preload 一个尾片 → FAIL 点名页面",
                   proc.returncode == 1 and "zh-hant.html" in out and "preload 的繁体片" in out,
                   f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        d = copy_dist(tmp, "dist-preload-none")
        page = d / "zh-hant.html"
        page.write_text(page.read_text(encoding="utf-8").replace(slice0_preload, "", 1), encoding="utf-8")
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:繁中页去掉第 0 片 preload → FAIL",
               proc.returncode == 1 and "zh-hant.html" in out and "preload 的繁体片" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        d = copy_dist(tmp, "dist-preload-en")
        page = d / "en.html"
        text = page.read_text(encoding="utf-8")
        anchor = '<link rel="preload" href="/fonts/newsreader-400.woff2" as="font" type="font/woff2" crossorigin>'
        if anchor not in text:
            record("负向:en 页 preload 繁体片 → FAIL", False, "夹具:en.html 里找不到 Newsreader preload 标签")
        else:
            page.write_text(text.replace(anchor, anchor + slice0_preload, 1), encoding="utf-8")
            proc = run_checker(d)
            out = proc.stdout + proc.stderr
            record("负向:en 页 preload 繁体片 → FAIL",
                   proc.returncode == 1 and "en.html" in out and "en 页不应 preload 繁体片" in out,
                   f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 11 第 0 片的 face 挪到最后一个尾片之后 → FAIL 点名顺序
        d = copy_dist(tmp, "dist-slice0-last")
        css = tc_css(d, "knowfate-tc-0.woff2")
        text = css.read_text(encoding="utf-8")
        m0 = re.search(r"@font-face\s*\{[^{}]*knowfate-tc-0\.woff2[^{}]*\}", text)
        assert m0, "fixture: 找不到第 0 片的 @font-face"
        # 最后一片尾片按清单取(片数随内容变:生肖页上线后会到 19–20 片),不写死序号
        cov = json.loads((FONTS / "coverage.json").read_text(encoding="utf-8"))
        tails = [e["file"] for e in cov["fonts"] if isinstance(e, dict) and e.get("slice", 0) > 0]
        assert tails, "fixture: coverage.json 里没有尾片"
        last_name = max(tails, key=lambda n: int(re.search(r"knowfate-tc-(\d+)\.woff2", n).group(1)))
        last_tail = re.search(r"@font-face\s*\{[^{}]*" + re.escape(last_name) + r"[^{}]*\}", text)
        assert last_tail, f"fixture: 找不到最后一片尾片 {last_name} 的 @font-face"
        moved = text[:m0.start()] + text[m0.end():]
        insert_at = moved.index(last_tail.group(0)) + len(last_tail.group(0))
        css.write_text(moved[:insert_at] + m0.group(0) + moved[insert_at:], encoding="utf-8")
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:第 0 片的 @font-face 排在尾片之后 → FAIL 点名顺序",
               proc.returncode == 1 and "排在了尾片" in out and "knowfate-tc-0.woff2" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 10 带前导零的片名 → FAIL 点名(字体目录、dist 拷贝、清单三处都放上,模拟手改 / 旧文件残留)
        d = copy_dist(tmp, "dist-zero-padded")
        fonts = copy_fonts(tmp, "fonts-zero-padded")
        cov_path = fonts / "coverage.json"
        cov = json.loads(cov_path.read_text(encoding="utf-8"))
        # 以夹具尾片 TAIL(第 1 片)为底做一个带前导零的同名片(片数再变第 1 片也在)
        stray_name = TAIL.replace("knowfate-tc-1.", "knowfate-tc-01.")
        src_entry = next(e for e in cov["fonts"] if e["file"] == TAIL)
        stray = {k: v for k, v in src_entry.items() if k not in ("slice", "unicodeRange")}
        stray["file"] = stray_name
        cov["fonts"].append(stray)
        cov_path.write_text(json.dumps(cov), encoding="utf-8")
        for base in (fonts, d / "fonts"):
            shutil.copyfile(base / TAIL, base / stray_name)
        proc = run_checker(d, fonts)
        out = proc.stdout + proc.stderr
        record(f"负向:带前导零的片名 {stray_name} → FAIL 点名",
               proc.returncode == 1 and stray_name in out and "片文件名不合法" in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

        # 9 畸形的繁体 @font-face 声明 → 列进 FAIL 清单(点名样式表),退出码 1,stderr 没有 traceback
        d = copy_dist(tmp, "dist-malformed-face")
        css = tc_css(d, "knowfate-tc-0.woff2")
        rewrite_face(css, "knowfate-tc-0.woff2", lambda b: b.replace("src:url(", "src:;x(", 1))
        proc = run_checker(d)
        out = proc.stdout + proc.stderr
        record("负向:繁体 @font-face 声明畸形 → FAIL 点名样式表,无 traceback",
               proc.returncode == 1 and "声明解析失败" in out and css.name in out and "Traceback" not in out,
               f"exit={proc.returncode} " + (out.strip().splitlines()[0][:160] if out.strip() else ""))

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
