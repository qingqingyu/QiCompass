# check_site_content.py 的生肖类检查(TASK-46.2 / 46.4)——负向夹具测试。
# 运行:python3 -I site/tests/test_zodiac_pages.py(与 test_compat_unique.py 同模式)
#
#   独有正文(TASK-46.4,UNIQUE_BODY_COLLECTIONS 含 zodiac;生肖名 / 地支 / 五行都遮盖):
#     case U-A:三页 en 各有 ≥300 词独有正文 → PASS
#     case U-B:三页正文只换了生肖名 / 地支 / 五行(逐字不同)→ 遮盖后全部相同,三页都 FAIL 且独有词数 0
#     case U-C:zh-hant 页独有汉字 < 500 → FAIL,报「个汉字」
#   年份页事实对照(TASK-46.4,规则 4c:yearPillar / startsAt / endsAt / slug 与 zodiac.json 一致):
#     case Y-A:照 zodiac.json 填 → PASS;case Y-B:改一个字段 / 缺字段 / 年份不在 yearPages / slug 不对 → FAIL 点名
#   路由口径(TASK-46.3):checker 的 content_route() 与 site/src/data/reachability.mjs 的 contentRoute()
#     对每个内容文件推出的路由必须一致(overview / zodiac-year 两个特例两处不得分叉;此前只有注释
#     没有锁,S07 批次五总览页漏特例就是这类分叉)——case R:临时打开 zodiac 区块(finally 还原),
#     预览模式下让 reachability 吐出全部内容路由(分区全开,免得被开关过滤),逐文件比对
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

    # ---- case P2:dist 产物里的 HTML / _redirects / 编译 .js / .css 链接 → FAIL;动物名 / 伪前缀 / 非扫描后缀不报 ----
    with tempfile.TemporaryDirectory() as td:
        dist = Path(td) / "dist"
        write(dist, "en/day-master/jia-wood.html",
              '<p><a href="/en/zodiac/tiger">寅</a> <a href="/en/zodiac/yinx">not a pinyin link</a>'
              '<a href="/zh-hant/zodiac/hai/">亥</a></p>')
        write(dist, "en/og/page-en.png", "binary-ish /en/zodiac/wu")
        write(dist, "_redirects", "/en/zodiac/xu /en/zodiac/dog 301\n")
        write(dist, "_astro/rail.js", 'const h="/en/zodiac/shen";const ok="/en/zodiac/monkey";')
        write(dist, "_astro/page.css", ".x{background:url(/en/zodiac/you)}")
        out = checker.pinyin_zodiac_link_failures([("site/dist", dist)], terms)
        hits = sorted(re.findall(r"/(?:en|zh-hant)/zodiac/[a-z]+", " ".join(out)))
        # HTML 的 亥、_redirects 的 戌、编译脚本里的 申、CSS 里的 酉 都要报;动物名(monkey)与非扫描后缀(png)不报
        if hits != ["/en/zodiac/shen", "/en/zodiac/xu", "/en/zodiac/you", "/zh-hant/zodiac/hai"]:
            failures.append(f"case P2 应报 亥(HTML)/ 戌(_redirects)/ 申(.js)/ 酉(.css)四条拼音网址,实得 {hits}:{out}")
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

    # ---------- 独有正文(生肖页)与年份页事实对照:走 checker --dir 的完整流程 ----------
    import subprocess
    LINKS = " ".join(f"[l{i}](/en/day-master/jia-wood)" for i in range(8))

    def zpage(slug: str, animal: str, branch: str, element: str, lang: str, body: str) -> str:
        desc_en = "Zodiac fixture page used only by the site checker tests to confirm that every zodiac page carries unique body text of its own instead of one shared template."
        desc_hant = "生肖夾具頁:只給站點檢查器測試使用,用來確認程序化的生肖頁每一頁都帶有獨有的正文,而不是同一篇模板換個生肖名字而已,長度需符合檢查器的規定。"
        faq_en = ('faq:\n  - q: "Fixture question?"\n    a: "Fixture answer for tests."\n    id: fixture-question\n'
                  '  - q: "Second?"\n    a: "Second answer."\n    id: second\n')
        faq_hant = faq_en.replace("Fixture question?", "夾具問題?").replace("Fixture answer for tests.", "夾具回答。").replace("Second?", "第二個?").replace("Second answer.", "第二個回答。")
        return (
            "---\n"
            f'title: "Fixture zodiac page for the site checker tests"\n'
            f'description: "{desc_en if lang == "en" else desc_hant}"\n'
            f"slug: {slug}\nlang: {lang}\nupdated: \"2026-12-21\"\npublished: false\n"
            f"animal: {animal}\nbranch: {branch}\nelement: {element}\n"
            + ('inShort: "Fixture zodiac page used by the site checker tests only."\n' if lang == "en"
               else 'inShort: "生肖夾具頁,只給站點檢查器測試使用。"\n')
            + (faq_en if lang == "en" else faq_hant)
            + "---\n\n## 壹|Fixture body\n\n" + body + "\n")

    def ypage(year: int, pillar: str, starts: str, ends: str, slug: str) -> str:
        return (
            "---\n"
            'title: "Fixture zodiac-year page for the site checker tests"\n'
            'description: "Zodiac-year fixture page for the site checker tests only: it checks that the year pillar and both Lichun moments match the exported zodiac data."\n'
            f"slug: {slug}\nlang: en\nupdated: \"2026-12-21\"\npublished: false\n"
            f"year: {year}\nyearPillar: {pillar}\nstartsAt: \"{starts}\"\nendsAt: \"{ends}\"\n"
            'inShort: "Zodiac-year fixture page for the site checker tests only."\n'
            'faq:\n  - q: "Fixture question?"\n    a: "Fixture answer."\n    id: fixture-question\n'
            '  - q: "Second fixture question?"\n    a: "Second fixture answer."\n    id: second-fixture-question\n'
            "---\n\n## 壹|Fixture body\n\n" + " ".join(f"[l{i}](/en/day-master/jia-wood)" for i in range(8)) + "\n")

    def run_dir(tmp: Path) -> tuple[int, str]:
        proc = subprocess.run([sys.executable, "-I", str(CHECKER), "--dir", str(tmp)],
                              capture_output=True, text=True, timeout=120)
        return proc.returncode, proc.stdout + proc.stderr

    # U-A:三页各自独有 + 共用两句导航句 → PASS
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        nav = "Open the app to read the whole chart. The calculator reads your year branch from a birth date."
        for i, (slug, animal, branch, element) in enumerate([("horse", "Horse", "午", "火"), ("rat", "Rat", "子", "水"), ("ox", "Ox", "丑", "土")]):
            body = (f"{nav} {LINKS} Page {i} unique prose begins here. "
                    + " ".join(f"page{i}token{n}" for n in range(320)))
            write(tmp, f"zodiac/en/{slug}.md", zpage(slug, animal, branch, element, "en", body))
        code, out = run_dir(tmp)
        if code != 0 or "独有正文" in "".join(re.findall(r"✗.*", out)):
            failures.append(f"case U-A 应 PASS(三页各自独有,共用导航句不算正文):exit={code}\n{out}")

    # U-B:三页正文是同一篇模板、只换了生肖名 / 地支 / 五行 → 遮盖后全部相同,三页都 FAIL 且独有词数 0
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for slug, animal, branch, element, el_en in [("horse", "Horse", "午", "火", "Fire"), ("rat", "Rat", "子", "水", "Water"), ("ox", "Ox", "丑", "土", "Earth")]:
            body = (f"{LINKS} The {animal} sits on {branch} with {el_en} and the {animal.lower()} year begins at Lichun. "
                    + " ".join(f"The {animal} reads token{n} with {el_en} when the whole chart is read side by side." for n in range(320)))
            write(tmp, f"zodiac/en/{slug}.md", zpage(slug, animal, branch, element, "en", body))
        code, out = run_dir(tmp)
        hits = re.findall(r"(zodiac/en/[^\s:]+): 独有正文 (\d+) 词\s*< 300", out)
        if code != 1 or len(hits) != 3 or any(n != "0" for _, n in hits):
            failures.append(f"case U-B 应三页都 FAIL 且独有词数为 0(生肖名 / 地支 / 五行都遮盖):exit={code} hits={hits}\n{out}")

    # U-C:zh-hant 独有汉字不足 → FAIL 并报个汉字
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        body = "這一頁的獨有正文太短了。" + " ".join(f"[連結{i}](/zh-hant/day-master/jia-wood)" for i in range(8))
        write(tmp, "zodiac/zh-hant/horse.md", zpage("horse", "Horse", "午", "火", "zh-hant", body))
        code, out = run_dir(tmp)
        if code != 1 or not re.search(r"zodiac/zh-hant/horse\.md: 独有正文 \d+ 个汉字\s*< 500", out):
            failures.append(f"case U-C 应 FAIL 并报个汉字:exit={code}\n{out}")

    # Y-A:照 zodiac.json yearPages 的 2026 条填 → 无 4c 报错
    good = dict(year=2026, pillar="丙午", starts="2026-02-04T04:02", ends="2027-02-04T09:46", slug="year-of-the-horse-2026")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write(tmp, "zodiac-year/en/year-of-the-horse-2026.md", ypage(**good))
        code, out = run_dir(tmp)
        if code != 0 or "zodiac-year" in "".join(re.findall(r"✗.*", out)):
            failures.append(f"case Y-A 应 PASS(照 zodiac.json 填):exit={code}\n{out}")

    # Y-B:改一个字段 / 缺字段 / 年份不在 yearPages / slug 不对 → FAIL 并点名字段
    bad_cases = [
        ("startsAt 改一分钟", dict(good, starts="2026-02-04T04:03"), r"year-of-the-horse-2026\.md: zodiac-year: startsAt='2026-02-04T04:03' ≠ zodiac-json '2026-02-04T04:02'".replace("zodiac-json", r"zodiac\.json")),
        ("yearPillar 写错", dict(good, pillar="丁未"), r"zodiac-year: yearPillar='丁未' ≠ zodiac\.json '丙午'"),
        ("年份不在 yearPages", dict(good, year=2030), r"zodiac-year: year=2030 不在 zodiac\.json yearPages 里"),
        ("slug 与导出不同", dict(good, slug="year-of-horse-2026"), r"zodiac-year: slug='year-of-horse-2026' ≠ zodiac\.json 'year-of-the-horse-2026'"),
    ]
    for label, kwargs, pattern in bad_cases:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            write(tmp, f"zodiac-year/en/{kwargs['slug']}.md", ypage(**kwargs))
            code, out = run_dir(tmp)
            if code != 1 or not re.search(pattern, out):
                failures.append(f"case Y-B({label})应 FAIL 并点名:{pattern}:exit={code}\n{out}")
    with tempfile.TemporaryDirectory() as td:
        # 缺 yearPillar / startsAt / endsAt:直接删掉三行
        tmp = Path(td)
        text = ypage(**good)
        for line in ('yearPillar: 丙午\n', 'startsAt: "2026-02-04T04:02"\n', 'endsAt: "2027-02-04T09:46"\n'):
            text = text.replace(line, "")
        write(tmp, "zodiac-year/en/year-of-the-horse-2026.md", text)
        code, out = run_dir(tmp)
        if code != 1 or not all(f in out for f in ("yearPillar=None", "startsAt=None", "endsAt=None")):
            failures.append(f"case Y-B(缺三个字段)应 FAIL 并点名三个字段:exit={code}\n{out}")

    # ---- case R:content_route()(Python)↔ contentRoute()(mjs)逐文件一致 ----
    import os
    SITE = REPO / "site"
    LAUNCH_JSON = SITE / "src" / "data" / "launch.json"
    original = LAUNCH_JSON.read_text(encoding="utf-8")
    try:
        data = json.loads(original)
        # 全部分区临时打开:这里比的是 contentRoute 的推导,不该被分区开关过滤掉(guides / five-elements 关着)
        for sec in data["sections"].values():
            sec["enabled"] = True
        LAUNCH_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        proc = subprocess.run(
            ["node", "--input-type=module", "-e",
             f"import({json.dumps(str(SITE / 'src' / 'data' / 'reachability.mjs'))})"
             ".then((m) => console.log(JSON.stringify([...m.knownReachableRoutes()])))"],
            cwd=str(SITE), capture_output=True, text=True, timeout=120,
            env={**os.environ, "SITE_PREVIEW_DRAFTS": "1"},
        )
        if proc.returncode != 0:
            failures.append(f"case R reachability.mjs 在 node 里跑不起来:exit={proc.returncode}\n{proc.stderr[-400:]}")
        else:
            routes = set(json.loads(proc.stdout))
            content = SITE / "src" / "content"
            missing = []
            checked = 0
            for path in sorted(content.rglob("*.md")):
                parts = path.relative_to(content).parts
                if len(parts) != 3:
                    continue
                checked += 1
                route = checker.content_route(parts[0], parts[1], parts[2][:-3])
                if route not in routes:
                    missing.append(f"{'/'.join(parts)} → {route}")
            expected_specials = ["/en/zodiac", "/zh-hant/zodiac", "/en/zodiac/year-of-the-horse-2026", "/zh-hant/zodiac/year-of-the-goat-2027"]
            special_missing = [r for r in expected_specials if r not in routes]
            if missing or special_missing or checked < 180:
                failures.append(f"case R 两侧路由口径分叉(比对 {checked} 个文件):checker 推得出、reachability 不认的 {missing};"
                                f"特例路由缺失 {special_missing}")
    finally:
        LAUNCH_JSON.write_text(original, encoding="utf-8")

    if failures:
        print("FAIL: test_zodiac_pages")
        for f in failures:
            print(" -", f)
        return 1
    print("test_zodiac_pages: 13 用例全过(地支链接口径 P1–P3 + 拼音表取自 terms.json + 生肖页独有正文 U-A–C + 年份页事实对照 Y-A/B + 路由口径两侧一致 R)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
