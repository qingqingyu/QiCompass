# check_site_content.py 的合盘配对页两条检查(TASK-37)——负向夹具测试。
# 运行:python3 -I site/tests/test_compat_unique.py(与 test_content_future.py 同模式)
#
#   独有正文(S11 验收项):
#     case A:三页 en 各有 ≥300 词独有正文,共用几句导航句 → PASS
#     case B:三页 en 正文是同一篇(只换日主名)→ 三页都 FAIL,报「独有正文 … 词」
#     case C:zh-hant 页独有汉字 < 500 → FAIL,报「个汉字」
#     case D:一句话只在两页出现(未到 3 页门槛)→ 算独有,不剔
#     case E:目标集合之外的集合(day-master)正文再模板化也不受这条检查影响
#     case I(TASK-38.7):zh-hant 页只有 480 个汉字、另加大量顿号标点 → FAIL,
#            报「独有正文 480 个汉字」(标点不再算汉字)
#     case J(TASK-38.7):同一页把同一句重复很多遍 → 只算一次,FAIL 并报「同页重复」
#   配对 slug(TASK-37.2,schema superRefine 的 Python 侧同口径):
#     case F:slug 与 stemA / stemB 正序拼法一致 → PASS
#     case G:stemA 晚于 stemB(反序)→ FAIL,提示写正序
#     case H:slug 与两个天干对不上 → FAIL
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKER = REPO / "tools" / "check_site_content.py"

LINKS = " ".join(f"[l{i}](/en/day-master/jia-wood)" for i in range(8))
# 320 个互不相同的词(每页换一个前缀,得到不同的句子)
FILLER = " ".join(f"word{i}" for i in range(320))


def page(slug: str, stem_a: str, stem_b: str, lang: str, body: str,
         title: str = "Fixture pair page for the site checker tests") -> str:
    desc_en = "Fixture pair page used only by the site checker tests to confirm that programmatic pages carry unique body text on every page instead of one shared template."
    desc_hant = "合盤配對夾具頁:只給站點檢查器測試使用,用來確認程序化頁面每一頁都帶有獨有的正文,而不是同一篇模板換個日主名字而已,長度需符合檢查器的規定。"
    faq_en = ('faq:\n  - q: "Fixture question?"\n    a: "Fixture answer for tests."\n    id: fixture-question\n'
              '  - q: "Second?"\n    a: "Second answer."\n    id: second\n')
    faq_hant = ('faq:\n  - q: "夾具問題?"\n    a: "夾具回答。"\n    id: fixture-question\n'
                '  - q: "第二個?"\n    a: "第二個回答。"\n    id: second\n')
    return (
        "---\n"
        f'title: "{title}"\n'
        f'description: "{desc_en if lang == "en" else desc_hant}"\n'
        f"slug: {slug}\nlang: {lang}\nupdated: \"2026-12-15\"\npublished: false\n"
        f"stemA: {stem_a}\nstemB: {stem_b}\n"
        + ('inShort: "Fixture pair page used by the site checker tests only."\n' if lang == "en"
           else 'inShort: "合盤配對夾具頁,只給站點檢查器測試使用。"\n')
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


NAV = "Open the app to read the whole pair. The calculator reads your Day Master from a birth date."


def main() -> int:
    failures: list[str] = []
    en_dir = "compatibility/en"

    # ---- case A:三页各自独有 + 共用两句导航句 → PASS ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i, (slug, a, b) in enumerate([("jia-wood-and-ji-earth", "甲", "己"),
                                          ("jia-wood-and-bing-fire", "甲", "丙"),
                                          ("yi-wood-and-geng-metal", "乙", "庚")]):
            body = (f"{NAV} {LINKS} Page {i} unique prose begins here. "
                    + " ".join(f"page{i}token{n}" for n in range(320)))
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", body))
        code, out = run_checker(tmp)
        if code != 0 or "独有正文" in "".join(re.findall(r"✗.*", out)):
            failures.append(f"case A 应 PASS(三页各自独有,共用导航句不算正文):exit={code}\n{out}")

    # ---- case B:三页正文是同一篇模板、只换了两个日主的名字(逐字并不相同)
    #      → 遮盖名字后三页句子全部相同,按模板文字剔除,三页都 FAIL 且独有词数为 0 ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        def templated(a: str, b: str) -> str:
            return (f"{NAV} {LINKS} {a} reads {b} as a steady pressure rather than a verdict. "
                    + " ".join(f"{a} and {b} share token{n} when the two charts are read side by side."
                               for n in range(320)))

        pairs = [("jia-wood-and-ji-earth", "甲", "己", "Jia", "Ji"),
                 ("jia-wood-and-bing-fire", "甲", "丙", "Jia", "Bing"),
                 ("yi-wood-and-geng-metal", "乙", "庚", "Yi", "Geng")]
        bodies = {slug: templated(a_en, b_en) for slug, _, _, a_en, b_en in pairs}
        if len(set(bodies.values())) != 3:
            failures.append("case B 夹具自检失败:三页正文应当逐字不同(只换名字)")
        for slug, a, b, _, _ in pairs:
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", bodies[slug]))
        code, out = run_checker(tmp)
        hits = re.findall(r"(compatibility/en/[^\s:]+): 独有正文 (\d+) 词\s*< 300", out)
        if code != 1 or len(hits) != 3 or any(n != "0" for _, n in hits):
            failures.append(f"case B 应三页都 FAIL 且独有词数为 0:exit={code} hits={hits}\n{out}")
        if not re.search(r"已按模板文字不计入", out):
            failures.append(f"case B 报错应说明模板句已不计入:\n{out}")

    # ---- case C:zh-hant 独有汉字不足 → FAIL ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        body = "這一頁的獨有正文太短了。" + " ".join(f"[連結{i}](/zh-hant/day-master/jia-wood)" for i in range(8))
        write(tmp, "compatibility/zh-hant/jia-wood-and-ji-earth.md",
              page("jia-wood-and-ji-earth", "甲", "己", "zh-hant", body))
        code, out = run_checker(tmp)
        if code != 1 or not re.search(r"compatibility/zh-hant/jia-wood-and-ji-earth\.md: 独有正文 \d+ 个汉字\s*< 500", out):
            failures.append(f"case C 应 FAIL 并报个汉字:exit={code}\n{out}")

    # ---- case D:同一句只出现在两页 → 仍算独有,两页都 PASS ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shared = "This longer sentence appears on two pages only and must still count."
        for i, (slug, a, b) in enumerate([("jia-wood-and-ji-earth", "甲", "己"),
                                          ("jia-wood-and-bing-fire", "甲", "丙")]):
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
            body = f"{LINKS} Same short body on every page."
            write(tmp, f"day-master/en/fixture{i}.md", page(
                f"fixture{i}", "甲", "己", "en", body, title="Fixture day master page for tests")
                .replace("stemA: 甲\nstemB: 己\n", "stem: 甲\nelement: 木\npolarity: yang\n"))
        code, out = run_checker(tmp)
        if code != 0:
            failures.append(f"case E 应 PASS(独有正文只管 compatibility 集合):exit={code}\n{out}")

    # ---- case I(TASK-38.7):zh-hant 页恰好 480 个汉字,另加 160 个顿号 + 句号 ----
    #      此前用 CJK_RE 计数,标点也算「汉字」(480 + 176 ≥ 500)→ 误 PASS;
    #      HAN_RE 只数汉字 → FAIL,且点名 480
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        links = " ".join(f"[連結{i}](/zh-hant/day-master/jia-wood)" for i in range(8))
        # 标题「壹」1 字 + 链接锚文本 16 字 = 17 字;正文句子凑 463 字:
        # 15 句 × 29 字 + 1 句 × 28 字(「第n句」2 字 + 填充),每句后跟 10 个顿号再句号
        filler = "這一頁的獨有正文確實太短" * 4
        sizes = [29] * 15 + [28]
        sentences = "".join(
            f"第{n}句{filler[:size - 2]}" + "、" * 10 + "。" for n, size in enumerate(sizes))
        body = f"{links}。{sentences}"
        write(tmp, "compatibility/zh-hant/jia-wood-and-ji-earth.md",
              page("jia-wood-and-ji-earth", "甲", "己", "zh-hant", body))
        code, out = run_checker(tmp)
        if code != 1 or not re.search(
                r"compatibility/zh-hant/jia-wood-and-ji-earth\.md: 独有正文 480 个汉字\s*< 500", out):
            failures.append(f"case I 应 FAIL 并报 480 个汉字(标点不算):exit={code}\n{out}")

    # ---- case J(TASK-38.7):同一页把同一句重复 320 遍 → 只算一次,FAIL ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        repeat = "This exact sentence is repeated on the same page many times over."
        body = f"{LINKS} " + " ".join([repeat] * 320)
        write(tmp, f"{en_dir}/jia-wood-and-ji-earth.md",
              page("jia-wood-and-ji-earth", "甲", "己", "en", body))
        code, out = run_checker(tmp)
        hits = re.findall(r"(compatibility/en/[^\s:]+): 独有正文 (\d+) 词\s*< 300", out)
        # 320 遍只有 2 句进计数(标题 + 链接锚文本 + 第一遍合成一句、句子本身一句),约 34 词
        if code != 1 or len(hits) != 1 or int(hits[0][1]) > 60 or "同页重复" not in out:
            failures.append(f"case J 应 FAIL、同页重复只算一次:exit={code} hits={hits}\n{out}")

    # ---- case F / G / H:配对 slug ----
    def one(slug: str, a: str, b: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", f"{NAV} {LINKS} {FILLER}"))
            return run_checker(tmp)

    code, out = one("jia-wood-and-jia-wood", "甲", "甲")
    if code != 0:
        failures.append(f"case F 自配对正序应 PASS:exit={code}\n{out}")
    code, out = one("yi-wood-and-jia-wood", "甲", "乙")   # slug 反了,stemA 早于 stemB:slug 规则报
    if code != 1 or "应等于两干正序拼成的" not in out:
        failures.append(f"case H slug 与天干对不上应 FAIL:exit={code}\n{out}")
    code, out = one("jia-wood-and-yi-wood", "乙", "甲")   # stemA 晚于 stemB
    if code != 1 or "配对反序" not in out:
        failures.append(f"case G 反序应 FAIL 并提示:exit={code}\n{out}")

    if failures:
        print("FAIL: test_compat_unique")
        for f in failures:
            print(" -", f)
        return 1
    print("test_compat_unique: 10 用例全过(独有正文 A–E / I / J + 配对 slug F–H)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
