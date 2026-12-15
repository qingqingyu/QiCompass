# check_site_content.py 的合盘配对页两条检查(TASK-37)——负向夹具测试。
# 运行:python3 -I site/tests/test_compat_unique.py(与 test_content_future.py 同模式)
#
#   独有正文(S11 验收项):
#     case A:三页 en 各有 ≥300 词独有正文,共用几句导航句 → PASS
#     case B:三页 en 正文是同一篇(只换日主名)→ 三页都 FAIL,报「独有正文 … 词」
#     case C:zh-hant 页独有汉字 < 500 → FAIL,报「个汉字」
#     case D:一句话只在两页出现(未到 3 页门槛)→ 算独有,不剔
#     case E:目标集合之外的集合(day-master)正文再模板化也不受这条检查影响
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
    faq_en = 'faq:\n  - q: "Fixture question?"\n    a: "Fixture answer for tests."\n  - q: "Second?"\n    a: "Second answer."\n'
    faq_hant = 'faq:\n  - q: "夾具問題?"\n    a: "夾具回答。"\n  - q: "第二個?"\n    a: "第二個回答。"\n'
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

    # ---- case B:三页正文完全相同 → 三页都 FAIL ----
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        same = f"{NAV} {LINKS} {FILLER}"
        for slug, a, b in [("jia-wood-and-ji-earth", "甲", "己"),
                           ("jia-wood-and-bing-fire", "甲", "丙"),
                           ("yi-wood-and-geng-metal", "乙", "庚")]:
            write(tmp, f"{en_dir}/{slug}.md", page(slug, a, b, "en", same))
        code, out = run_checker(tmp)
        hits = re.findall(r"(compatibility/en/[^\s:]+): 独有正文 (\d+) 词\s*< 300", out)
        if code != 1 or len(hits) != 3:
            failures.append(f"case B 应三页都 FAIL 且点名独有词数:exit={code} hits={hits}\n{out}")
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
    print("test_compat_unique: 8 用例全过(独有正文 A–E + 配对 slug F–H)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
