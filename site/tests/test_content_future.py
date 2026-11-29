# check_site_content.py 的 future 链接豁免(S07)——负向夹具测试。
# 运行:python3 -I site/tests/test_content_future.py(与 test_launch.py 同模式)。
# 临时目录构造最小 published 内容页,subprocess 跑 checker --dir:
#   case A:未来目标全部带 "future" 标记 → checker PASS(豁免死链)
#   case B:漏标一条 → checker FAIL 且报死链(豁免不是大赦)
#   case C:future 标在已上线分区里的不存在路由(笔误)→ FAIL(豁免不护 typo)
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKER = REPO / "tools" / "check_site_content.py"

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
  - q: "Second fixture question?"
    a: "Second fixture answer."
---

## 壹|Fixture body

Body with [one]({l1}) and [two]({l2}) and [three](/en/zodiac/mao "future")
and [four](/en/zodiac/chen "future") and [five](/en/zodiac/si "future")
and [six](/en/zodiac/wu "future") and [seven](/en/zodiac/wei "future")
and [eight](/en/zodiac/shen "future") links.
"""


def run_checker(tmp: Path) -> tuple[int, str]:
    # -I 隔离模式与守护栏命令一致;checker 纯 stdlib
    proc = subprocess.run(
        [sys.executable, "-I", str(CHECKER), "--dir", str(tmp)],
        capture_output=True, text=True, timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def write_page(tmp: Path, l1: str, l2: str) -> None:
    d = tmp / "day-master" / "en"
    d.mkdir(parents=True)
    (d / "test-future.md").write_text(PAGE.format(desc=DESCRIPTION, l1=l1, l2=l2), encoding="utf-8")


def main() -> int:
    assert 140 <= len(DESCRIPTION) <= 160, f"fixture description 长度 {len(DESCRIPTION)} 不在 en 档 140–160"

    # case A:两条未来链接都带 future 标记 → 全豁免 → PASS
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/zodiac/yin "future"', '/en/zodiac/hai "future"')
        code, out = run_checker(tmp)
        assert code == 0, f"case A 应 PASS(豁免生效),退出码 {code}:\n{out}"

    # case B:漏标一条(指向不存在路由)→ FAIL 且报死链
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, "/en/zodiac/yin", '/en/zodiac/hai "future"')
        code, out = run_checker(tmp)
        assert code != 0, "case B 应 FAIL(漏标死链必须拦)"
        assert re.search(r"死链 /en/zodiac/yin", out), f"报错应点名死链:\n{out}"
        assert "future" in out, f"报错应提示 future 标记:\n{out}"

    # case C:future 标到已上线分区(app)里的不存在路由 = 疑似笔误 → FAIL。
    # 合法的 future 目标只有「草稿内容路由」或「未上线分区」——typo + future
    # 是永久灰链(渲染层降级后产物扫描也看不见),必须源级拦。
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        write_page(tmp, '/en/app/typo-page "future"', '/en/zodiac/hai "future"')
        code, out = run_checker(tmp)
        assert code != 0, "case C 应 FAIL(future 不能豁免笔误)"
        assert "app/typo-page" in out, f"报错应点名笔误目标:\n{out}"
        assert "既非草稿路由也不在" in out, f"报错应说明 future 合法性:\n{out}"

    print("test_content_future: 3 用例全过(future 豁免生效 + 漏标死链仍拦 + 笔误 future 仍拦)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
