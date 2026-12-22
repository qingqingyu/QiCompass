# check_site_content.py 的 future 链接豁免(S07;TASK-22 规划路由全集口径;
# TASK-27:HTML 链接同规则 + 合盘正序 + 固定页并入规划全集)——负向夹具测试。
# 运行:python3 -I site/tests/test_content_future.py(与 test_launch.py 同模式)。
# 临时目录构造最小 published 内容页,subprocess 跑 checker --dir:
#   case A:未来目标全部带 "future" 标记 → checker PASS(豁免死链)
#   case B:漏标一条 → checker FAIL 且报死链(豁免不是大赦)
#   case C:future 标到已上线分区里的规划外路由(笔误)→ FAIL(豁免不护 typo)
#   case C2:future 标到未上线分区里的规划外路径 → FAIL(TASK-22:未上线分区
#           不再一把豁免,闭区乱造路径同样按笔误拦)
#   case D:分区已上线、目标无任何内容文件、但在 terms.json 规划路由内
#           (临时翻 fiveElements 开关模拟)→ future 合法(TASK-22 核心:
#           开分区后指向尚未编写页面不再是笔误)
#   case E:目标已可达仍标 future → 保持现状不报错(渲染层剥 future 声明)
#   case F(TASK-27):future 标到站点固定页 /en/guides(规划全集已并入
#           KNOWN_STATIC_ROUTES)→ PASS(此前被误判成笔误)
#   case G(TASK-27):手写 HTML 链接拼错 + future → FAIL(HTML 链接同受
#           规划路由校验;此前完全不受检查)
#   case H(TASK-27):手写 HTML 链接不可达、没标 future → FAIL(死链)
#   case I(TASK-27):反序合盘链接(Markdown 与 HTML 各一条)→ FAIL,
#           报错里给出正序网址
#   case J/K(TASK-27):正序合盘 / 自配对 + future → PASS(规划全集含
#           55 对正序 × 双语,自配对含在内)
#   case L(TASK-27 复核):daymaster.mjs STEM_ORDER 与 terms.json 漂移 →
#           checker exit 2(合盘顺序事实源解析失败显式传播,不静默跳过)
# 生肖类 future 目标一律写动物名网址(TASK-46.2:terms.json earthlyBranches.path = /zodiac/{animal};
# 拼音网址不再在规划路由全集内)
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKER = REPO / "tools" / "check_site_content.py"
LAUNCH_JSON = REPO / "site" / "src" / "data" / "launch.json"

DESCRIPTION = (
    "Test Future Page is a scratch fixture used only by the site checker tests "
    "to confirm that links marked future are exempt from dead-link checks."
)

PAGE = """---
title: "Test Future Page"
description: "{desc}"
slug: test-future
lang: en
updated: "2026-11-29"
published: true
reviewedBy:
  date: "2026-11-29"
  reviewer: "test"
vtext: "测试之页"
stem: 甲
element: 木
polarity: yang
inShort: "Test fixture for future link exemption in the content checker."
faq:
  - q: "Fixture question?"
    a: "Fixture answer."
    id: fixture-question
  - q: "Second fixture question?"
    a: "Second fixture answer."
    id: second-fixture-question
---

## 壹|Fixture body

Body with [one]({l1}) and [two]({l2}) and [three](/en/zodiac/rabbit "future")
and [four](/en/zodiac/dragon "future") and [five](/en/zodiac/snake "future")
and [six](/en/zodiac/horse "future") and [seven](/en/zodiac/goat "future")
and [eight](/en/zodiac/monkey "future") links.
"""


def run_checker(tmp: Path) -> tuple[int, str]:
    # -I 隔离模式与守护栏命令一致;checker 纯 stdlib
    proc = subprocess.run(
        [sys.executable, "-I", str(CHECKER), "--dir", str(tmp)],
        capture_output=True, text=True, timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def write_page(tmp: Path, l1: str, l2: str, extra_html: str = "") -> None:
    d = tmp / "day-master" / "en"
    d.mkdir(parents=True)
    (d / "test-future.md").write_text(
        PAGE.format(desc=DESCRIPTION, l1=l1, l2=l2) + extra_html, encoding="utf-8",
    )


def flip_section(section: str, enabled: bool) -> str:
    """翻 launch.json 某分区开关(测试期间临时改动,调用方负责还原)。返回原文。"""
    orig = LAUNCH_JSON.read_text(encoding="utf-8")
    data = json.loads(orig)
    assert section in data["sections"], f"fixture: launch.json 缺分区 {section}"
    data["sections"][section]["enabled"] = enabled
    LAUNCH_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return orig


def main() -> int:
    assert 140 <= len(DESCRIPTION) <= 160, f"fixture description 长度 {len(DESCRIPTION)} 不在 en 档 140–160"

    # case A:两条未来链接都带 future 标记 → 全豁免 → PASS
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/zodiac/tiger "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code == 0, f"case A 应 PASS(豁免生效),退出码 {code}:\n{out}"

    # case B:漏标一条(指向不存在路由)→ FAIL 且报死链
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, "/en/zodiac/tiger", '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code != 0, "case B 应 FAIL(漏标死链必须拦)"
        assert re.search(r"死链 /en/zodiac/tiger", out), f"报错应点名死链:\n{out}"
        assert "future" in out, f"报错应提示 future 标记:\n{out}"

    # case C:future 标到已上线分区(app)里的规划外路由 = 疑似笔误 → FAIL。
    # 合法的 future 目标必须落在「规划路由全集」(KNOWN_STATIC_ROUTES ∪ 内容
    # 路由(含草稿)∪ terms.json path × 双语)——typo + future 是永久灰链
    # (渲染层降级后产物扫描也看不见),必须源级拦。
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/app/typo-page "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code != 0, "case C 应 FAIL(future 不能豁免笔误)"
        assert "app/typo-page" in out, f"报错应点名笔误目标:\n{out}"
        assert "不在规划路由全集" in out, f"报错应说明 future 合法性:\n{out}"

    # case C2(TASK-22 收紧):未上线分区里的规划外路径 → FAIL。
    # 旧规则「落在未上线分区即可豁免」会放行闭区乱造路径(/en/zodiac/typo-branch);
    # 新规则下 zodiac/tiger 等真实规划路由(terms.json earthlyBranches,2026-12-21 起挂动物名)合法,
    # 而规划外路径按笔误拦。
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/zodiac/typo-branch "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code != 0, "case C2 应 FAIL(未上线分区不再一把豁免,规划外路径仍拦)"
        assert "zodiac/typo-branch" in out, f"报错应点名规划外目标:\n{out}"

    # case D(TASK-22 核心语义):分区已上线、目标无任何内容文件、但在
    # terms.json 规划路由内(/en/five-elements/wood 来自 fiveElements 组
    # path × 双语)→ future 合法。临时翻 fiveElements 开关模拟「分区已开、
    # 内容未写」的发布批次中间态(真实状态属仓库数据,测试不落盘改动)。
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/five-elements/wood "future"', '/en/zodiac/pig "future"')
        orig = flip_section("fiveElements", True)
        try:
            code, out = run_checker(tmp)
            assert code == 0, f"case D 应 PASS(开分区后规划路由内的未写页面是合法 future),退出码 {code}:\n{out}"
        finally:
            LAUNCH_JSON.write_text(orig, encoding="utf-8")

    # case E:目标已可达仍标 future → 保持现状不报错(渲染层剥 future 声明,
    # checker 不拦;锚定这一既有行为,TASK-22 未改它)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/about "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code == 0, f"case E 应 PASS(已可达目标标 future 保持现状不报错),退出码 {code}:\n{out}"

    # case F(TASK-27):future 标到站点固定页 /en/guides——KNOWN_STATIC_ROUTES
    # 已并入规划全集(此前漏并,固定页 future 被误判笔误)→ PASS
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/guides "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code == 0, f"case F 应 PASS(固定页在规划全集内),退出码 {code}:\n{out}"

    # case G(TASK-27):手写 HTML 链接拼错 + future → FAIL(HTML 链接同受
    # 规划路由校验;拼错分区名 compatibilty + 拼错 slug jia-wod 都不在全集)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/zodiac/tiger "future"', '/en/zodiac/pig "future"',
                   extra_html='\n<a href="/en/compatibilty/jia-wod-and-yi-wood" title="future">pair</a>\n')
        code, out = run_checker(tmp)
        assert code != 0, "case G 应 FAIL(HTML 链接的 future 也要落在规划路由全集)"
        assert "compatibilty/jia-wod-and-yi-wood" in out, f"报错应点名笔误目标:\n{out}"
        assert "不在规划路由全集" in out, f"报错应说明 future 合法性:\n{out}"

    # case H(TASK-27):手写 HTML 链接不可达、没标 future → FAIL(死链)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/zodiac/tiger "future"', '/en/zodiac/pig "future"',
                   extra_html='\n<a href="/en/zodiac/typo-h">branch</a>\n')
        code, out = run_checker(tmp)
        assert code != 0, "case H 应 FAIL(HTML 死链必须拦)"
        assert re.search(r"死链 /en/zodiac/typo-h", out), f"报错应点名死链:\n{out}"

    # case I(TASK-27):反序合盘链接(Markdown 与 HTML 各一条)→ FAIL,
    # 报错里给出正序网址(bing(丙)排在 yi(乙)之后,应写 yi-wood-and-…)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/compatibility/yi-wood-and-jia-wood "future"', '/en/zodiac/pig "future"',
                   extra_html='\n<a href="/en/compatibility/bing-fire-and-yi-wood">pair</a>\n')
        code, out = run_checker(tmp)
        assert code != 0, "case I 应 FAIL(反序合盘链接必须拦)"
        assert "合盘链接反序" in out, f"报错应点名反序:\n{out}"
        assert "/en/compatibility/jia-wood-and-yi-wood" in out, f"Markdown 反序应给出正序网址:\n{out}"
        assert "/en/compatibility/yi-wood-and-bing-fire" in out, f"HTML 反序应给出正序网址:\n{out}"

    # case I2(TASK-27):报错行号指向真正写错的那一行(此前 line_of 按子串
    # 找第一处,前缀同名的长链接会遮蔽真实行)。坏链接独占文件最后一行,
    # 报错行号必须等于该行;同页还有一条前缀同名的合法 future 链接作遮蔽源。
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shadow = '[shadow](/en/compatibility/yi-wood-and-jia-wood "future")'
        bad_html = '<a href="/en/compatibility/bing-fire-and-yi-wood">pair</a>'
        write_page(tmp, shadow, '/en/zodiac/pig "future"', extra_html=f"\n{bad_html}\n")
        text = (Path(td) / "day-master" / "en" / "test-future.md").read_text(encoding="utf-8")
        expected_line = len(text.splitlines())
        code, out = run_checker(tmp)
        assert code != 0, "case I2 应 FAIL(反序必须拦)"
        assert f"day-master/en/test-future.md:{expected_line}:" in out, (
            f"报错行号应指向最后一行({expected_line},HTML 反序所在行):\n{out}"
        )

    # case J(TASK-27):正序合盘链接 + future → PASS(规划全集含 55 对正序 × 双语)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/compatibility/jia-wood-and-yi-wood "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code == 0, f"case J 应 PASS(正序合盘在规划全集),退出码 {code}:\n{out}"

    # case K(TASK-27):自配对 + future → PASS(55 对含 10 个自配对)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/compatibility/wu-earth-and-wu-earth "future"', '/en/zodiac/pig "future"')
        code, out = run_checker(tmp)
        assert code == 0, f"case K 应 PASS(自配对在规划全集),退出码 {code}:\n{out}"

    # case L(TASK-27 复核):daymaster.mjs STEM_ORDER 缺一个天干(与
    # terms.json heavenlyStems 漂移)→ checker 必须以退出码 2(脚本自身错误,
    # 区别于内容 FAIL 的 1)显式失败,不得静默跳过合盘正序校验全绿
    dm_path = REPO / "site" / "src" / "lib" / "daymaster.mjs"
    orig_dm = dm_path.read_text(encoding="utf-8")
    assert orig_dm.count('", "癸"') == 1, "fixture:daymaster.mjs STEM_ORDER 模式变化,改用例的漂移注入方式"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/zodiac/tiger "future"', '/en/zodiac/pig "future"')
        try:
            dm_path.write_text(orig_dm.replace('", "癸"', '"'), encoding="utf-8")
            code, out = run_checker(tmp)
            assert code == 2, f"case L 应 exit 2(顺序事实源漂移属脚本自身错误),实际 {code}:\n{out}"
            assert "STEM_ORDER 解析异常" in out, f"报错应点名 STEM_ORDER 漂移:\n{out}"
        finally:
            dm_path.write_text(orig_dm, encoding="utf-8")

    print("test_content_future: 12 用例全过(豁免生效 + 漏标死链拦 + 笔误拦 ×2 + 开分区规划路由合法 "
          "+ 已可达保持现状 + 固定页合法 + HTML 拼错/死链拦 + 反序合盘拦×2 + 正序/自配对合法 "
          "+ STEM_ORDER 漂移 exit 2)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
