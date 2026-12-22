# check_site_content.py 的生肖配对页检查(TASK-47)——负向夹具测试,写法照 test_compat_unique.py。
# 运行:python3 -I site/tests/test_zodiac_pair_pages.py
#
#   独有正文(集合 zodiac-compatibility,门槛 en ≥300 词 / zh-hant ≥500 汉字):
#     case A:三页 en 各有 ≥300 词独有正文,共用几句导航句 → PASS
#     case B:三页 en 正文是同一篇(只换生肖名)→ 名字遮盖后句子全同,三页都 FAIL 且独有词数为 0
#     case C:zh-hant 页独有汉字 < 500 → FAIL,报「个汉字」
#     case D:一句话只在两页出现(未到 3 页门槛)→ 算独有,不剔
#     case E:目标集合之外的集合(day-master)正文再模板化也不受这条检查影响
#   生肖配对链接(规则 3c,Markdown 与手写 HTML 同一条规则):
#     case K:Markdown 链接反序(horse-and-rat)→ FAIL 并给出正序网址
#     case L:手写 <a href> 反序 → FAIL(与 Markdown 同规则)
#     case M:生肖名认不出(rat-and-zz)→ FAIL 点名
#     case N:正序链接标 future、目标页在夹具里不存在 → PASS(规划路由全集含 78 对)
#     case O:反序网址标 future → 仍 FAIL(反序不在规划路由全集,也不是「目标未发布」)
#   配对 frontmatter(规则 4d,与 content.config.ts superRefine 同口径;4c 是 TASK-46 的年份页事实对照):
#     case P:animalA 晚于 animalB(反序)→ FAIL,提示写正序
#     case Q:slug 与两个生肖对不上 → FAIL
#     case R:animalA 不是 zodiac-pairs.json 的生肖网址段 → FAIL 点名
#     case S:配对总览页 slug 固定 zodiac-compatibility → PASS;写成别的 → FAIL
#     case F:自配对正序 → PASS
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKER = REPO / "tools" / "check_site_content.py"

# 填充链接指向站务页 /en/app(已知静态路由、分区已开):published 夹具页会逐条解析链接,指向内容页会报死链
LINKS = " ".join(f"[l{i}](/en/app)" for i in range(8))
NAV = "Open the app to read the whole pair. The calculator reads your Day Master from a birth date."
ZDIR = "zodiac-compatibility"


def page(slug: str, animal_a: str, animal_b: str, lang: str, body: str,
         title: str = "Fixture zodiac pair page for the site checker tests",
         published: bool = False) -> str:
    desc_en = "Fixture zodiac pair page used only by the site checker tests to confirm that programmatic pages carry unique body text on every page, not one template."
    assert 140 <= len(desc_en) <= 160, f"夹具 description 应在 140–160 字符(当前 {len(desc_en)})"
    desc_hant = "生肖配對夾具頁:只給站點檢查器測試使用,用來確認程序化頁面每一頁都帶有獨有的正文,而不是同一篇模板換個生肖名字而已,長度需符合檢查器的規定。"
    faq_en = ('faq:\n  - q: "Fixture question?"\n    a: "Fixture answer for tests."\n    id: fixture-question\n'
              '  - q: "Second?"\n    a: "Second answer."\n    id: second\n')
    faq_hant = ('faq:\n  - q: "夾具問題?"\n    a: "夾具回答。"\n    id: fixture-question\n'
                '  - q: "第二個?"\n    a: "第二個回答。"\n    id: second\n')
    review = ('reviewedBy:\n  date: "2026-12-21"\n  reviewer: "fixture"\n' if published else "")
    return (
        "---\n"
        f'title: "{title}"\n'
        f'description: "{desc_en if lang == "en" else desc_hant}"\n'
        f"slug: {slug}\nlang: {lang}\nupdated: \"2026-12-21\"\npublished: {'true' if published else 'false'}\n"
        f"animalA: {animal_a}\nanimalB: {animal_b}\n" + review
        + ('inShort: "Fixture zodiac pair page used by the site checker tests only."\n' if lang == "en"
           else 'inShort: "生肖配對夾具頁,只給站點檢查器測試使用。"\n')
        + (faq_en if lang == "en" else faq_hant)
        + "---\n\n## 壹|Fixture body\n\n" + body + "\n"
    )


def run_checker(tmp: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-I", str(CHECKER), "--dir", str(tmp)],
        capture_output=True, text=True, timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def write(tmp: Path, rel: str, text: str) -> None:
    path = tmp / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    failures: list[str] = []
    en_dir = f"{ZDIR}/en"

    # ---- case A:三页各自独有 + 共用两句导航句 → PASS ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i, (slug, a, b) in enumerate([("rat-and-ox", "rat", "ox"), ("rat-and-horse", "rat", "horse"),
                                          ("ox-and-goat", "ox", "goat")]):
            body = (f"{NAV} {LINKS} Page {i} unique prose begins here. "
                    + " ".join(f"page{i}token{n}" for n in range(320)))
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", body))
        code, out = run_checker(tmp)
        if code != 0 or "独有正文" in "".join(re.findall(r"✗.*", out)):
            failures.append(f"case A 应 PASS(三页各自独有,共用导航句不算正文):exit={code}\n{out}")

    # ---- case B:三页正文是同一篇模板、只换了生肖名(含中文写法)→ 遮盖后句子全同,三页都 FAIL 且独有词数 0 ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        def templated(a: str, b: str) -> str:
            return (f"{NAV} {LINKS} The {a} keeps its own counsel while the {b} covers the open ground. "
                    + " ".join(f"{a} and {b} share token{n} when the two charts are read side by side."
                               for n in range(320)))

        triples = [("rat-and-ox", "rat", "ox", "Rat", "Ox"), ("rat-and-horse", "rat", "horse", "Rat", "Horse"),
                   ("ox-and-goat", "ox", "goat", "Ox", "Goat")]
        bodies = {slug: templated(a_en, b_en) for slug, _, _, a_en, b_en in triples}
        if len(set(bodies.values())) != 3:
            failures.append("case B 夹具自检失败:三页正文应当逐字不同(只换名字)")
        for slug, a, b, _, _ in triples:
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", bodies[slug]))
        code, out = run_checker(tmp)
        hits = re.findall(r"(zodiac-compatibility/en/[^\s:]+): 独有正文 (\d+) 词\s*< 300", out)
        if code != 1 or len(hits) != 3 or any(n != "0" for _, n in hits):
            failures.append(f"case B 应三页都 FAIL 且独有词数为 0:exit={code} hits={hits}\n{out}")

    # ---- case C:zh-hant 独有汉字不足 → FAIL ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        body = "這一頁的獨有正文太短了。" + " ".join(f"[連結{i}](/zh-hant/app)" for i in range(8))
        write(tmp, f"{ZDIR}/zh-hant/rat-and-ox.md", page("rat-and-ox", "rat", "ox", "zh-hant", body))
        code, out = run_checker(tmp)
        if code != 1 or not re.search(r"zodiac-compatibility/zh-hant/rat-and-ox\.md: 独有正文 \d+ 个汉字\s*< 500", out):
            failures.append(f"case C 应 FAIL 并报个汉字:exit={code}\n{out}")

    # ---- case D:同一句只出现在两页 → 仍算独有,两页都 PASS ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shared = "This longer sentence appears on two pages only and must still count as unique prose."
        for i, (slug, a, b) in enumerate([("rat-and-ox", "rat", "ox"), ("rat-and-horse", "rat", "horse")]):
            body = (f"{shared} {LINKS} Page {i} prose here. "
                    + " ".join(f"page{i}token{n}" for n in range(300)))
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", body))
        code, out = run_checker(tmp)
        if code != 0:
            failures.append(f"case D 应 PASS(两页重复未到 3 页门槛):exit={code}\n{out}")

    # ---- case E:非目标集合不受影响 ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i in range(3):
            write(tmp, f"day-master/en/fixture{i}.md", page(
                f"fixture{i}", "rat", "ox", "en", f"{LINKS} Same short body on every page.",
                title="Fixture day master page for tests")
                .replace("animalA: rat\nanimalB: ox\n", "stem: 甲\nelement: 木\npolarity: yang\n"))
        code, out = run_checker(tmp)
        if code != 0:
            failures.append(f"case E 应 PASS(独有正文只管 compatibility / zodiac / zodiac-compatibility 三个集合):exit={code}\n{out}")

    # ---- case K–O:生肖配对链接(规则 3c;夹具页 published: true 才会逐条解析链接) ----
    def one_link(slug: str, a: str, b: str, link_markup: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            body = f"{NAV} {LINKS} {link_markup} " + " ".join(f"token{n}" for n in range(320))
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", body, published=True))
            return run_checker(tmp)

    code, out = one_link("rat-and-horse", "rat", "horse", "[reversed](/en/zodiac/compatibility/horse-and-rat)")
    if code != 1 or "生肖配对链接反序 /en/zodiac/compatibility/horse-and-rat" not in out \
            or "应写 /en/zodiac/compatibility/rat-and-horse" not in out:
        failures.append(f"case K Markdown 反序应 FAIL 并给正序:exit={code}\n{out}")
    code, out = one_link("rat-and-horse", "rat", "horse", '<a href="/en/zodiac/compatibility/horse-and-rat">reversed</a>')
    if code != 1 or "生肖配对链接反序 /en/zodiac/compatibility/horse-and-rat" not in out:
        failures.append(f"case L 手写 HTML 反序应 FAIL(同一条规则):exit={code}\n{out}")
    code, out = one_link("rat-and-horse", "rat", "horse", "[unknown](/en/zodiac/compatibility/rat-and-zz)")
    if code != 1 or "['zz'] 不在 zodiac-pairs.json 内" not in out:
        failures.append(f"case M 未知生肖应 FAIL 点名:exit={code}\n{out}")
    code, out = one_link("rat-and-horse", "rat", "horse", '[rev](/en/zodiac/compatibility/horse-and-rat "future")')
    if code != 1 or "生肖配对链接反序 /en/zodiac/compatibility/horse-and-rat" not in out \
            or "future 标记的 /en/zodiac/compatibility/horse-and-rat 不在规划路由全集" not in out:
        failures.append(f"case O 反序网址标 future 仍应 FAIL 反序:exit={code}\n{out}")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        body = (f"{NAV} {LINKS} [straight](/en/zodiac/compatibility/ox-and-pig \"future\") "
                + " ".join(f"token{n}" for n in range(320)))
        write(tmp, f"{en_dir}/rat-and-horse.md", page("rat-and-horse", "rat", "horse", "en", body, published=True))
        code, out = run_checker(tmp)
        # 单页不与他人比对 → 独有正文够;链接正序 + future + 目标在规划路由全集(78 对,夹具里没有该页)→ 只剩别处不应有 FAIL
        if code != 0:
            failures.append(f"case N 正序 future 链接应 PASS(规划路由全集含 78 对):exit={code}\n{out}")

    # ---- case F / P / Q / R / S:配对 frontmatter(规则 4d) ----
    def one(slug: str, a: str, b: str, collection: str = ZDIR, title: str = "Fixture zodiac pair page for the site checker tests") -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            text = page(slug, a, b, "en", f"{NAV} {LINKS} " + " ".join(f"token{n}" for n in range(320)), title=title)
            if collection != ZDIR:
                text = text.replace("animalA:", "xanimalA:").replace("animalB:", "xanimalB:")
            write(tmp, f"{collection}/en/{slug}.md", text)
            return run_checker(tmp)

    code, out = one("rat-and-rat", "rat", "rat")
    if code != 0:
        failures.append(f"case F 自配对正序应 PASS:exit={code}\n{out}")
    code, out = one("horse-and-rat", "rat", "horse")   # slug 反了,animalA 早于 animalB:slug 规则报
    if code != 1 or "应等于两生肖正序拼成的 rat-and-horse" not in out:
        failures.append(f"case Q slug 与生肖对不上应 FAIL:exit={code}\n{out}")
    code, out = one("rat-and-horse", "horse", "rat")   # animalA 晚于 animalB
    if code != 1 or "配对反序" not in out:
        failures.append(f"case P 反序应 FAIL 并提示:exit={code}\n{out}")
    code, out = one("rat-and-zz", "rat", "zz")
    if code != 1 or "须是 zodiac-pairs.json 的生肖网址段" not in out:
        failures.append(f"case R 未知生肖应 FAIL 点名:exit={code}\n{out}")
    code, out = one("zodiac-compatibility", "rat", "ox", collection="zodiac-compatibility-overview",
                    title="Fixture zodiac overview for the site checker")
    if code != 0:
        failures.append(f"case S 总览页 slug 固定应 PASS:exit={code}\n{out}")
    code, out = one("overview-typo", "rat", "ox", collection="zodiac-compatibility-overview")
    if code != 1 or "配对总览页 slug 须为 zodiac-compatibility" not in out:
        failures.append(f"case S 总览页 slug 写错应 FAIL:exit={code}\n{out}")

    if failures:
        print("FAIL: test_zodiac_pair_pages")
        for f in failures:
            print(" -", f)
        return 1
    print("test_zodiac_pair_pages: 16 用例全过(独有正文 A–E + 链接 K–O + frontmatter F / P–S)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
