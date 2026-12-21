# check_site_content.py 的生肖类检查(TASK-46.2 / 46.4)——负向夹具测试。
# 运行:python3 -I site/tests/test_zodiac_pages.py(与 test_compat_unique.py 同模式)
#
#   地支链接口径(TASK-46.2,规则 11:全站源码与构建产物没有 /{lang}/zodiac/{拼音} 链接):
#     case P1:源码目录里 Markdown 链接写拼音 /en/zodiac/yin → FAIL,报文件:行号与网址
#     case P2:dist 产物里 <a href="/zh-hant/zodiac/hai"> → FAIL;同目录的动物名网址、
#             带后续段的伪前缀(/en/zodiac/yinx)、非扫描后缀文件(.png)都不报
#     case P3:全部是动物名网址 → 无 FAIL;拼音表取自真实 terms.json(不手写表)
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKER = REPO / "tools" / "check_site_content.py"
TERMS_JSON = REPO / "site" / "src" / "data" / "terms.json"


def load_checker():
    """按路径加载 tools/check_site_content.py,直接测生产函数(不另写镜像)。"""
    spec = importlib.util.spec_from_file_location("check_site_content", CHECKER)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    failures: list[str] = []
    checker = load_checker()
    import json
    terms = json.loads(TERMS_JSON.read_text(encoding="utf-8"))

    # 拼音表不手写:由真实 terms.json 推导(earthlyBranches 的 en 译名 slugify,去掉动物名)
    pinyins = checker.branch_pinyin_slugs(terms)
    expected = {"zi", "chou", "yin", "mao", "chen", "si", "wu", "wei", "shen", "you", "xu", "hai"}
    if pinyins != expected:
        failures.append(f"拼音表应为 12 地支的拼音 {sorted(expected)},实得 {sorted(pinyins)}")
    if "horse" in pinyins or "rat" in pinyins:
        failures.append("拼音表不得含动物名(动物名是合法网址段)")

    # ---- case P1:源码目录里 Markdown 链接写拼音 → FAIL,带文件:行号 ----
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src"
        write(src, "content/day-master/en/jia-wood.md",
              "---\ntitle: x\n---\n\n| Spring | [寅](/en/zodiac/yin \"future\") |\n")
        out = checker.pinyin_zodiac_link_failures([("site/src", src)], terms)
        if len(out) != 1 or not re.search(
                r"site/src/content/day-master/en/jia-wood\.md:5: 地支链接仍是拼音网址 /en/zodiac/yin", "\n".join(out)):
            failures.append(f"case P1 应 FAIL 并报文件:行号与网址:{out}")

    # ---- case P2:dist 产物里的 HTML 链接 → FAIL;动物名 / 伪前缀 / 非扫描后缀不报 ----
    with tempfile.TemporaryDirectory() as td:
        dist = Path(td) / "dist"
        write(dist, "en/day-master/jia-wood.html",
              '<p><a href="/en/zodiac/tiger">寅</a> <a href="/en/zodiac/yinx">not a pinyin link</a>'
              '<a href="/zh-hant/zodiac/hai/">亥</a></p>')
        write(dist, "en/og/page-en.png", "binary-ish /en/zodiac/wu")
        write(dist, "_redirects", "/en/zodiac/xu /en/zodiac/dog 301\n")
        out = checker.pinyin_zodiac_link_failures([("site/dist", dist)], terms)
        hits = sorted(re.findall(r"/(?:en|zh-hant)/zodiac/[a-z]+", " ".join(out)))
        if hits != ["/en/zodiac/xu", "/zh-hant/zodiac/hai"]:
            failures.append(f"case P2 应只报 亥(HTML)与 戌(_redirects)两条拼音网址,实得 {hits}:{out}")
        if not any("en/day-master/jia-wood.html:1:" in line for line in out):
            failures.append(f"case P2 报错应带 dist 相对路径与行号:{out}")

    # ---- case P3:全部动物名 → 无 FAIL ----
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src"
        write(src, "content/zodiac/en/horse.md",
              "[Rat](/en/zodiac/rat \"future\") [Pig](/en/zodiac/pig) [年](/en/zodiac/year-of-the-horse-2026)\n")
        out = checker.pinyin_zodiac_link_failures([("site/src", src)], terms)
        if out:
            failures.append(f"case P3 应无 FAIL(全是动物名与年份页网址):{out}")

    if failures:
        print("FAIL: test_zodiac_pages")
        for f in failures:
            print(" -", f)
        return 1
    print("test_zodiac_pages: 4 用例全过(地支链接口径 P1–P3 + 拼音表取自 terms.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
