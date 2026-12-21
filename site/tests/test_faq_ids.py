#!/usr/bin/env python3
"""faq 固定 id(TASK-39.1)的负向夹具与生成脚本测试(与 test_content_future.py 同模式,
纯 stdlib;运行:python3 -I site/tests/test_faq_ids.py)。

  checker(tools/check_site_content.py 规则 2b),除 F 外都断言 FAIL 并报文件:
    A 缺 id(报该条 `- q:` 行)      B 格式不合法:大写 / 下划线 / 超 48(报 id 行)
    C 同页重复(报重复那条的 id 行)
    D 双胞胎页 id 不一致(两腿文件与行号都报)
    ——以上四类是规格点名的负向夹具,都报到行号;下面是形态 / 条数类,报文件与条序——
    C2/C3 条目不是 q / a / id 三键形态(字符串列表项在前 / 整个 faq 是字符串列表)
      → FAIL,且其后的 dict 条目行号不错位
    C4 faq 是行内标量(不是列表)→ FAIL(此前规则 2b 整段静默跳过)
    E 双胞胎页条数不一致            F 夹具原样 → PASS
  生成脚本(tools/add_faq_ids.py):
    G base_id:去虚词 / en 破折号 / 非 ASCII / 撇号 / 整词截 48 / 全是虚词回退 /
      无 ASCII 词 / 首词超长报错
    H unique_id:-2、-3;后缀放不下时尾部整词让位
    I 端到端:只插 `id:` 行、繁中页按位置沿用、幂等(再跑文件字节不变,--check exit 0)
    I2 同页同题 → 第二条 -2(繁中页按位置沿用);`- a:` 起条时 id 行紧跟 a: 行、
      缩进 = a: 键所在列
    J 报错退出(exit 2,不写文件):繁中页无英文双胞胎页 / 条数不一致 / 条目缺 a: /
      条目缺 q: / 语言目录未登记 / 沿用 id 与本页已有 id 撞车 / faq 块无法识别的行 /
      条目键重复 / 问题没有 ASCII 词(须手写)/ 内容目录不存在;缺 q: 与无 ASCII 词
      两种报错带文件:行号且指明该补什么
    K --check:有缺 id → exit 1 且不写文件
  口径锁:
    L 页面代码里的问答(pages/{en,zh-hant}/{index,support}.astro 手写 id;
      L' 排盘器页 / 日主查询页在 components/{CalculatorPage,DayMasterCalculatorPage}.astro 的 PAGE 表里,
      TASK-45.3 / 45.4 起):
      每条都有、格式合法、同页唯一、en / zh-hant 按位置相等(L' 另与产物锚点集合比对)
    M faq id 的正则与上限四份实现相等:content.config.ts 的 faqId = checker 的
      FAQ_ID_RE / FAQ_ID_MAX = 生成脚本的 MAX_LEN = 渲染前校验 src/lib/faq-anchor.mjs 的
      FAQ_ID_RE / FAQ_ID_MAX(纯标准库脚本不 import checker、组件不 import zod schema,只能锁);
      另锁锚点前缀 FAQ_ANCHOR_PREFIX / 答案框 IN_SHORT_ID:check_site_seo.py 的镜像字面量 =
      faq-anchor.mjs(gen-llms.mjs / enhance.ts 直接 import,不另抄)
"""
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKER = REPO / "tools" / "check_site_content.py"
GEN = REPO / "tools" / "add_faq_ids.py"
FIXTURES = REPO / "site" / "tests" / "fixtures" / "content"

failures: list[str] = []


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(cwd or REPO))


def run_checker(tmp: Path) -> tuple[int, str]:
    proc = run([sys.executable, "-I", str(CHECKER), "--dir", str(tmp)])
    return proc.returncode, proc.stdout + proc.stderr


def fresh(tmp: Path) -> Path:
    """夹具副本(去掉全部 id: 行 = 全部缺 id 的起点)。"""
    content = tmp / "content"
    shutil.copytree(FIXTURES, content)
    for p in content.rglob("*.md"):
        p.write_text(re.sub(r"^ +id: .*\n", "", p.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
    return content


def line_of(path: Path, needle: str) -> int:
    """needle 所在行号(1 起;须恰好出现一次)。"""
    hits = [i + 1 for i, ln in enumerate(path.read_text(encoding="utf-8").split("\n")) if needle in ln]
    assert len(hits) == 1, f"夹具自检失败:{needle!r} 在 {path} 出现 {len(hits)} 次"
    return hits[0]


def expect(name: str, ok: bool, detail: str = "") -> None:
    if not ok:
        failures.append(f"{name}{(' — ' + detail) if detail else ''}")
    print(("  ✓ " if ok else "  ✗ ") + name + (f" — {detail}" if detail and not ok else ""))


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------------- checker ----------------

def checker_cases() -> None:
    # A 缺 id:报的是该条 `- q:` 行
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        a = content / "day-master" / "en" / "zz-fixture-a.md"
        a.write_text(a.read_text(encoding="utf-8").replace("    id: day-master\n", ""), encoding="utf-8")
        code, out = run_checker(content)
        m = re.search(r"day-master/en/zz-fixture-a\.md:(\d+): faq 第 1 条缺 id", out)
        ok = code == 1 and m is not None and int(m.group(1)) == line_of(a, "What is a Day Master?")
        expect("A 缺 id → FAIL,报该条 - q: 行", ok, f"exit={code} out={out[-300:]}")

    # B 格式不合法:三种形态各报 id 行
    for label, bad in (("大写", "Read-More"), ("下划线", "read_more"), ("超 48", "a" * 49)):
        with tempfile.TemporaryDirectory() as td:
            content = shutil.copytree(FIXTURES, Path(td) / "content")
            b = content / "day-master" / "en" / "zz-fixture-b.md"
            b.write_text(b.read_text(encoding="utf-8").replace("    id: read-more", f"    id: {bad}"), encoding="utf-8")
            code, out = run_checker(content)
            m = re.search(r"day-master/en/zz-fixture-b\.md:(\d+): faq 第 2 条 id=.* 格式不合法", out)
            ok = code == 1 and m is not None and int(m.group(1)) == line_of(b, f"id: {bad}")
            expect(f"B 格式不合法({label})→ FAIL,报 id 行", ok, f"exit={code} out={out[-300:]}")

    # C 同页重复:报的是重复那条(第 2 条)的 id 行
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        b = content / "day-master" / "en" / "zz-fixture-b.md"
        b.write_text(b.read_text(encoding="utf-8").replace("    id: read-more", "    id: yi-wood-weaker-jia-wood"), encoding="utf-8")
        code, out = run_checker(content)
        m = re.search(r"day-master/en/zz-fixture-b\.md:(\d+): faq id 'yi-wood-weaker-jia-wood' 与第 1 条重复", out)
        ok = (code == 1 and m is not None
              and int(m.group(1)) == line_of(b, "The library collects every entry in one place.") + 1)
        expect("C 同页重复 → FAIL,报重复那条的 id 行", ok, f"exit={code} out={out[-300:]}")

    # C2 条目不是 q / a / id 三键形态:字符串列表项排在前(faq_lines 只登记 dict 条目,
    #    后面的 dict 条目行号不能因此错位)→ 两处 FAIL、行号对得上
    first_item_b = ('  - q: "Is Yi Wood weaker than Jia Wood?"\n'
                    '    a: "Yin and Yang describe flavor, not strength; season decides strength."\n'
                    '    id: yi-wood-weaker-jia-wood\n')
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        b = content / "day-master" / "en" / "zz-fixture-b.md"
        b.write_text(b.read_text(encoding="utf-8").replace(first_item_b, '  - "just a string"\n')
                     .replace("    id: read-more\n", ""), encoding="utf-8")
        code, out = run_checker(content)
        m = re.search(r"day-master/en/zz-fixture-b\.md:(\d+): faq 第 2 条缺 id", out)
        ok = (code == 1 and "day-master/en/zz-fixture-b.md: faq 第 1 条不是 q / a / id 三键形态" in out
              and m is not None and int(m.group(1)) == line_of(b, "Where do I read more?"))
        expect("C2 字符串列表项 → FAIL,其后 dict 条目行号不错位", ok, f"exit={code} out={out[-300:]}")

    # C3 整个 faq 是字符串列表:每条都 FAIL(此前 checker 放行,zod 才在构建期报)
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        b = content / "day-master" / "en" / "zz-fixture-b.md"
        text = b.read_text(encoding="utf-8")
        start, end = text.index("faq:\n"), text.index("stem:")
        b.write_text(text[:start] + 'faq:\n  - "just a string"\n  - "another string"\n' + text[end:], encoding="utf-8")
        code, out = run_checker(content)
        ok = (code == 1 and "day-master/en/zz-fixture-b.md: faq 第 1 条不是 q / a / id 三键形态" in out
              and "day-master/en/zz-fixture-b.md: faq 第 2 条不是 q / a / id 三键形态" in out)
        expect("C3 faq 整个是字符串列表 → FAIL", ok, f"exit={code} out={out[-300:]}")

    # C4 faq 是行内标量(mini-YAML 解析成字符串,不是列表)→ FAIL;此前规则 2b 整段静默跳过
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        b = content / "day-master" / "en" / "zz-fixture-b.md"
        text = b.read_text(encoding="utf-8")
        start, end = text.index("faq:\n"), text.index("stem:")
        b.write_text(text[:start] + 'faq: "oops"\n' + text[end:], encoding="utf-8")
        code, out = run_checker(content)
        ok = code == 1 and "day-master/en/zz-fixture-b.md: faq 必须是 q / a / id 条的列表(2–4 条),不是 str" in out
        expect("C4 faq 不是列表 → FAIL", ok, f"exit={code} out={out[-300:]}")

    # D 双胞胎页 id 不一致:两腿文件与行号都报
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        h = content / "day-master" / "zh-hant" / "zz-fixture-a.md"
        h.write_text(h.read_text(encoding="utf-8").replace("    id: describe-fate", "    id: other"), encoding="utf-8")
        code, out = run_checker(content)
        m = re.search(r"day-master/en/zz-fixture-a\.md:(\d+) / day-master/zh-hant/zz-fixture-a\.md:(\d+): 第 2 条 faq id 不一致", out)
        a = content / "day-master" / "en" / "zz-fixture-a.md"
        ok = (code == 1 and m is not None
              and int(m.group(1)) == line_of(a, "id: describe-fate")
              and int(m.group(2)) == line_of(h, "id: other"))
        expect("D 双胞胎页 id 不一致 → FAIL,两腿文件与行号都报", ok, f"exit={code} out={out[-300:]}")

    # E 双胞胎页条数不一致
    with tempfile.TemporaryDirectory() as td:
        content = shutil.copytree(FIXTURES, Path(td) / "content")
        h = content / "day-master" / "zh-hant" / "zz-fixture-a.md"
        h.write_text(h.read_text(encoding="utf-8").replace(
            "    id: describe-fate\n", "    id: describe-fate\n  - q: \"多出來的問題?\"\n    a: \"多出來的回答。\"\n    id: extra\n"), encoding="utf-8")
        code, out = run_checker(content)
        ok = code == 1 and re.search(r"day-master/en/zz-fixture-a\.md / day-master/zh-hant/zz-fixture-a\.md: faq 条数 2 vs 3", out)
        expect("E 双胞胎页条数不一致 → FAIL", ok, f"exit={code} out={out[-300:]}")

    # F 夹具原样 → PASS
    code, out = run_checker(FIXTURES)
    expect("F 合规夹具 → PASS", code == 0, f"exit={code} out={out[-300:]}")


# ---------------- 生成脚本 ----------------

def load_gen():
    spec = importlib.util.spec_from_file_location("add_faq_ids", GEN)
    mod = importlib.util.module_from_spec(spec)
    # 先登记再 exec:@dataclass 配合 `from __future__ import annotations` 会回查
    # sys.modules[类所在模块],没登记就 AttributeError
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def generator_unit_cases() -> None:
    gen = load_gen()
    cases = [
        ("Is Geng Metal a good Day Master?", "geng-metal-good-day-master"),
        ("What is the Bing–Xin combination?", "bing-xin-combination"),          # en 破折号是分隔符
        ("What does 伤官见官 actually mean?", "actually-mean"),                 # 非 ASCII 字母丢弃
        ("Is Indirect Wealth 'easy money'?", "indirect-wealth-easy-money"),     # 撇号
        ("My Companion is the same stem as my Day Master — is that right?",
         "companion-same-stem-day-master-right"),
        ("Why does Geng Metal see Wu Earth as Indirect Resource rather than Direct Resource?",
         "geng-metal-see-wu-earth-indirect-resource-direct"),                    # 48 字符整词截断
        ("What is it?", "what-is-it"),                                          # 全是虚词 → 回退全部词
        ("什麼是日主?", ""),                                                     # 无 ASCII 词
    ]
    for q, want in cases:
        got = gen.base_id(q)
        expect(f"G base_id {q[:40]!r}", got == want and len(got) <= 48, f"got={got!r} want={want!r}")
    try:
        gen.base_id("a" * 49)
    except ValueError:
        expect("G base_id 首词超 48 → ValueError", True)
    else:
        expect("G base_id 首词超 48 → ValueError", False, "未抛错")

    expect("H unique_id 未占用", gen.unique_id("x", set()) == "x")
    expect("H unique_id -2 / -3", gen.unique_id("x", {"x"}) == "x-2" and gen.unique_id("x", {"x", "x-2"}) == "x-3")
    long_base = "-".join(["word"] * 9 + ["ab"])          # 47 字符;加 -2 超限 → 尾部整词让位
    got = gen.unique_id(long_base, {long_base})
    expect("H unique_id 后缀放不下 → 尾部整词让位", got == "-".join(["word"] * 9) + "-2" and len(got) <= 48, f"got={got!r}")
    try:
        gen.unique_id("a" * 48, {"a" * 48})
    except ValueError:
        expect("H unique_id 让无可让 → ValueError", True)
    else:
        expect("H unique_id 让无可让 → ValueError", False, "未抛错")


def generator_e2e_cases() -> None:
    # I 端到端:全部缺 id 的夹具 → 只插 id: 行;繁中页按位置沿用;幂等
    with tempfile.TemporaryDirectory() as td:
        content = fresh(Path(td))
        before = {p: p.read_bytes() for p in content.rglob("*.md")}
        r = run([sys.executable, str(GEN), "--dir", str(content)])
        expect("I 生成 exit 0", r.returncode == 0, f"exit={r.returncode} {r.stderr[-200:]}")
        only_id_lines = True
        for p, old in before.items():
            old_lines, new_lines = old.decode("utf-8").split("\n"), p.read_text(encoding="utf-8").split("\n")
            added = [l for l in new_lines if l not in old_lines]
            removed = [l for l in old_lines if l not in new_lines]
            # 删掉的行数应为 0;新增行全是 id: 行,且去掉后与原文逐行相同
            only_id_lines &= not removed and all(re.fullmatch(r" +id: [a-z0-9-]+", l) for l in added) \
                and [l for l in new_lines if not re.fullmatch(r" +id: [a-z0-9-]+", l)] == old_lines
        expect("I 只插入 `id:` 行(其余逐行不变)", only_id_lines)
        ids = {}
        for p in content.rglob("*.md"):
            key = (p.parts[-3], p.stem)
            ids.setdefault(key, {})[p.parts[-2]] = re.findall(r"^ +id: (.+)$", p.read_text(encoding="utf-8"), re.M)
        twins_equal = all(len(v) == 2 and v["en"] == v["zh-hant"] for v in ids.values()) and len(ids) == 2
        expect("I 繁中页按位置沿用英文页 id", twins_equal, f"ids={ids}")
        # 生成的每一条都过 checker 的格式与上限(生成器漂移在这里红,不用等真实内容)
        checker = load_checker()
        all_ids = [i for v in ids.values() for i in v["en"]]
        expect("I 生成的 id 全部符合 checker 的格式与上限",
               all(checker.FAQ_ID_RE.fullmatch(i) and len(i) <= checker.FAQ_ID_MAX for i in all_ids), f"ids={all_ids}")
        expect("I 生成的 id 与入库夹具一致", all(
            re.findall(r"^ +id: (.+)$", p.read_text(encoding="utf-8"), re.M)
            == re.findall(r"^ +id: (.+)$", (FIXTURES / p.relative_to(content)).read_text(encoding="utf-8"), re.M)
            for p in content.rglob("*.md")))
        snapshot = {p: p.read_bytes() for p in content.rglob("*.md")}
        r2 = run([sys.executable, str(GEN), "--dir", str(content)])
        r3 = run([sys.executable, str(GEN), "--check", "--dir", str(content)])
        expect("I 幂等:再跑字节不变,--check exit 0",
               r2.returncode == 0 and r3.returncode == 0 and {p: p.read_bytes() for p in snapshot} == snapshot)

    # I2 同页同题 → 第二条加 -2(繁中页按位置沿用);`- a:` 起条时 id 行紧跟 a: 行、
    #    缩进 = a: 键所在列(列表项缩进 + 2),不是别的键的缩进
    with tempfile.TemporaryDirectory() as td:
        content = Path(td) / "content"
        dup = ("---\n"
               'title: "T"\n'
               'faq:\n'
               '  - q: "Is this page real?"\n    a: "A."\n'
               '  - q: "Second question here?"\n    a: "B."\n'
               '  - a: "C."\n    q: "Is this page real?"\n'
               # a: 之后的键缩进不同:id 仍取 a: 键所在列,不跟最后一个键走
               '  - q: "Fourth question here?"\n    a: "D."\n      note: "x"\n'
               "---\n\n## 壹|Body\n")
        twin = (dup.replace('q: "Is this page real?"', 'q: "這一頁是真的嗎?"')
                   .replace('q: "Second question here?"', 'q: "第二個問題?"')
                   .replace('q: "Fourth question here?"', 'q: "第四個問題?"')
                   .replace('\n      note: "x"', ''))
        write(content / "day-master/en/dup.md", dup)
        write(content / "day-master/zh-hant/dup.md", twin)
        r = run([sys.executable, str(GEN), "--dir", str(content)])
        en = (content / "day-master/en/dup.md").read_text(encoding="utf-8")
        hant = (content / "day-master/zh-hant/dup.md").read_text(encoding="utf-8")
        want = ["page-real", "second-question", "page-real-2", "fourth-question"]
        expect("I2 同页同题 → 第二条 -2,繁中页按位置沿用",
               r.returncode == 0 and re.findall(r"^ +id: (.+)$", en, re.M) == want
               == re.findall(r"^ +id: (.+)$", hant, re.M), f"exit={r.returncode} {en[:200]!r}")
        expect("I2 `- a:` 起条:id 行紧跟 a: 行、缩进同 a: 键",
               '  - a: "C."\n    id: page-real-2\n    q: "Is this page real?"\n' in en
               and '  - a: "C."\n    id: page-real-2\n    q: "這一頁是真的嗎?"\n' in hant, f"en={en[:200]!r}")
        expect("I2 a: 后的键缩进不同:id 行仍与 a: 同列",
               '    a: "D."\n    id: fourth-question\n      note: "x"\n' in en, f"en={en[:200]!r}")

    # K --check:有缺 id → exit 1 且不写文件
    with tempfile.TemporaryDirectory() as td:
        content = fresh(Path(td))
        before = {p: p.read_bytes() for p in content.rglob("*.md")}
        r = run([sys.executable, str(GEN), "--check", "--dir", str(content)])
        expect("K --check 有缺 id → exit 1 且不写",
               r.returncode == 1 and {p: p.read_bytes() for p in before} == before, f"exit={r.returncode}")

    # J 报错退出(exit 2,不写文件)
    page = ("---\n"
            'title: "T"\n'
            'faq:\n  - q: "Why does this page exist?"\n    a: "A."\n  - q: "Second question here?"\n    a: "B."\n'
            "---\n\n## 壹|Body\n")
    hant = page.replace('q: "Why does this page exist?"', 'q: "這一頁為何存在?"').replace('q: "Second question here?"', 'q: "第二個問題?"')
    variants = {
        "繁中页无英文双胞胎页": {"day-master/zh-hant/solo.md": hant},
        "双胞胎页条数不一致": {"day-master/en/pair.md": page,
                              "day-master/zh-hant/pair.md": hant.replace('  - q: "第二個問題?"\n    a: "B."\n', "")},
        "条目缺 a:": {"day-master/en/no-a.md": page.replace('    a: "A."\n', "")},
        "条目缺 q:": {"day-master/en/no-q.md": page.replace('  - q: "Why does this page exist?"\n    a: "A."\n', '  - a: "A."\n')},
        "语言目录未登记": {"day-master/zh/x.md": page},
        # 繁中页第 1 条已有 id 恰好等于英文腿第 2 条的 id → 第 2 条沿用即撞车,不猜不改
        "沿用 id 与本页已有 id 撞车": {"day-master/en/pair.md": page,
                                    "day-master/zh-hant/pair.md": hant.replace('    a: "A."\n', '    a: "A."\n    id: second-question\n')},
        "faq 块无法识别的行": {"day-master/en/odd.md": page.replace('    a: "A."\n', '    a: "A."\n    ???\n')},
        "faq 条目键重复": {"day-master/en/twice.md": page.replace('    a: "A."\n', '    a: "A."\n    a: "A again."\n')},
        # 英文腿的问题没有 ASCII 词:不写 q{序号} 占位,报错让作者手写(CONTENT_GUIDE.md)
        "问题没有 ASCII 词": {"day-master/en/cjk.md": page.replace('q: "Why does this page exist?"', 'q: "這一頁為何存在?"')},
    }
    for label, tree in variants.items():
        with tempfile.TemporaryDirectory() as td:
            content = Path(td) / "content"
            for rel, text in tree.items():
                write(content / rel, text)
            before = {p: p.read_bytes() for p in content.rglob("*.md")}
            r = run([sys.executable, str(GEN), "--dir", str(content)])
            expect(f"J {label} → exit 2 且不写",
                   r.returncode == 2 and "脚本自身错误" in r.stderr and {p: p.read_bytes() for p in before} == before,
                   f"exit={r.returncode} stderr={r.stderr[-160:]}")
    with tempfile.TemporaryDirectory() as td:
        r = run([sys.executable, str(GEN), "--dir", str(Path(td) / "nope")])
        expect("J 内容目录不存在 → exit 2", r.returncode == 2 and "内容目录不存在" in r.stderr, f"exit={r.returncode}")
    # 两种「无从生成」要分得清:缺 q: 报缺 q:,有 q: 但没有 ASCII 词才报「请手写 id」
    long_q = "a" * 49
    for label, text, snippet in (
        ("条目缺 q:", page.replace('  - q: "Why does this page exist?"\n    a: "A."\n', '  - a: "A."\n'),
         "x.md:4: faq 条目没有 q: 行"),
        ("问题没有 ASCII 词", page.replace('q: "Why does this page exist?"', 'q: "這一頁為何存在?"'),
         "x.md:4: 问题里没有 ASCII 词,无从生成 id,请手写该条的 id"),
        ("首个实词超 48", page.replace('q: "Why does this page exist?"', f'q: "{long_q}?"'),
         f"x.md:4: 问题 '{long_q}?' 的首个实词 '{long_q}' 超过 48 字符,无法按整词生成 id,请手写"),
    ):
        with tempfile.TemporaryDirectory() as td:
            content = Path(td) / "content"
            write(content / "day-master/en/x.md", text)
            r = run([sys.executable, str(GEN), "--dir", str(content)])
            expect(f"J {label} → 报错带文件与行号、指明该补什么",
                   r.returncode == 2 and snippet in r.stderr, f"exit={r.returncode} stderr={r.stderr[-300:]}")


# ---------------- 口径锁 ----------------

_CHECKER_MOD = None


def load_checker():
    """进程内导入 checker(取 FAQ_ID_RE / FAQ_ID_MAX;模块级只 import backend 的纯词表扫描)。"""
    global _CHECKER_MOD
    if _CHECKER_MOD is None:
        spec = importlib.util.spec_from_file_location("check_site_content", CHECKER)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _CHECKER_MOD = mod
    return _CHECKER_MOD


def page_code_cases() -> None:
    # L 页面代码里的问答(规格 39.1.3 手写 id):每条都有、格式合法、同页唯一、双胞胎按位置相等
    checker = load_checker()
    # TASK-45.3 / 45.4 起排盘器页与日主查询页的问答数组在 components/{CalculatorPage,DayMasterCalculatorPage}.astro
    # (PAGE 表里按语言各一份,单行写法),pages/{lang}/*.astro 只是传语言的壳——这两页由 L' 组单独锁
    page_code_component_cases(checker, "CalculatorPage.astro", "bazi-calculator")
    page_code_component_cases(checker, "DayMasterCalculatorPage.astro", "day-master-calculator")
    for name in ("index", "support"):
        ids: dict[str, list[str]] = {}
        every_item_has_id = True
        for lang in ("en", "zh-hant"):
            src = (REPO / "site" / "src" / "pages" / lang / f"{name}.astro").read_text(encoding="utf-8")
            m = re.search(r"^const faq = \[\n(.*?)^\];", src, re.S | re.M)
            assert m is not None, f"夹具自检失败:{lang}/{name}.astro 的 faq 数组形态变了,测试同步改"
            ids[lang] = re.findall(r'^\s+id: "([^"]*)",?$', m.group(1), re.M)
            every_item_has_id &= len(ids[lang]) == len(re.findall(r'^\s+q: "', m.group(1), re.M))
        expect(f"L {name}: 每条都有 id", every_item_has_id and len(ids["en"]) >= 2, f"ids={ids}")
        expect(f"L {name}: 格式合法且同页唯一",
               all(checker.FAQ_ID_RE.fullmatch(i) and len(i) <= checker.FAQ_ID_MAX for i in ids["en"])
               and len(set(ids["en"])) == len(ids["en"]), f"ids={ids}")
        expect(f"L {name}: en / zh-hant 按位置同 id", ids["en"] == ids["zh-hant"], f"ids={ids}")


def page_code_component_cases(checker, component: str, route: str) -> None:
    # L' 组件里的双份问答(TASK-45.3 / 45.4:components/{CalculatorPage,DayMasterCalculatorPage}.astro 的
    #    PAGE.en / PAGE["zh-hant"] 各一组 faq,单行对象写法 `{ q: …, a: …, id: "…" },`):
    #    位置一一对应、id 相同;与产物对得上
    src = (REPO / "site" / "src" / "components" / component).read_text(encoding="utf-8")
    ids: dict[str, list[str]] = {}
    for lang in ("en", '"zh-hant"'):
        block = re.search(rf"^  {re.escape(lang)}: \{{\n(.*?)^  \}},", src, re.S | re.M)
        assert block is not None, f"夹具自检失败:{component} 的 {lang} 页面文案块形态变了,测试同步改"
        faq_block = re.search(r"    faq: \[\n(.*?)^    \],", block.group(1), re.S | re.M)
        assert faq_block is not None, f"夹具自检失败:{component} 的 {lang} faq 数组形态变了,测试同步改"
        ids[lang] = re.findall(r'^\s+\{ q: ".*?", a: ".*?", id: "([^"]*)" \},?$', faq_block.group(1), re.M)
        n_q = len(re.findall(r"^\s+\{ q: ", faq_block.group(1), re.M))
        expect(f"L' {route}({lang}): 每条都有 id", len(ids[lang]) == n_q and n_q >= 2, f"ids={ids[lang]} q={n_q}")
    expect(f"L' {route}({component}): 格式合法且同页唯一",
           all(checker.FAQ_ID_RE.fullmatch(i) and len(i) <= checker.FAQ_ID_MAX for i in ids["en"])
           and len(set(ids["en"])) == len(ids["en"]), f"ids={ids}")
    expect(f"L' {route}({component}): en / zh-hant 按位置同 id",
           ids["en"] == ids['"zh-hant"'], f"ids={ids}")
    # 与构建产物对得上(两腿页面的问答锚点集合 = 字面量 id;dist 不存在时跳过)
    for lang in ("en", "zh-hant"):
        page = REPO / "site" / "dist" / lang / f"{route}.html"
        if not page.exists():
            continue
        found = set(re.findall(r'<details\b[^>]*\bid="(faq-[^"]+)"', page.read_text(encoding="utf-8")))
        expect(f"L' {lang}/{route}.html 的问答锚点 = 字面量 id",
               found == {f"faq-{i}" for i in ids["en"]}, f"dist={sorted(found)} literal={ids['en']}")


def ts_contract_cases() -> None:
    # M 四份实现的口径锁:content.config.ts 的 faqId、checker 的 FAQ_ID_RE / FAQ_ID_MAX、
    #   生成脚本的 MAX_LEN(算法只保证长度 ≤ MAX_LEN,词元全是 [a-z0-9])、渲染前校验
    #   site/src/lib/faq-anchor.mjs 的 FAQ_ID_RE / FAQ_ID_MAX(TASK-39.2)
    checker = load_checker()
    src = (REPO / "site" / "src" / "content.config.ts").read_text(encoding="utf-8")
    m = re.search(r"const faqId = z\.string\(\)\s*\.regex\(/\^(.+?)\$/, '[^']*'\)\s*\.max\((\d+),", src)
    assert m is not None, "夹具自检失败:content.config.ts 的 faqId 形态变了,测试同步改"
    expect("M faq id 正则:content.config.ts = checker",
           "^" + m.group(1) + "$" == checker.FAQ_ID_RE.pattern, f"ts=^{m.group(1)}$ py={checker.FAQ_ID_RE.pattern}")
    expect("M faq id 上限:content.config.ts = checker",
           int(m.group(2)) == checker.FAQ_ID_MAX, f"ts={m.group(2)} py={checker.FAQ_ID_MAX}")
    expect("M faq id 在 content.config.ts 是必填(非 optional)",
           re.search(r"faq: z\.array\(z\.object\(\{[^}]*\bid: faqId[^}]*\}\)\)", src) is not None
           and "id: faqId.optional()" not in src)
    # 生成脚本的 MAX_LEN 是同一上限的第三份拷贝(脚本纯标准库,不 import checker)
    expect("M faq id 上限:add_faq_ids.py MAX_LEN = checker",
           load_gen().MAX_LEN == checker.FAQ_ID_MAX, f"gen={load_gen().MAX_LEN} py={checker.FAQ_ID_MAX}")
    # 第四份:页面代码里的问答没有 schema,渲染前由 faq-anchor.mjs 校验(Astro 组件不能
    # import content.config.ts 的 zod schema);同 TS 一样静态提取写法(测试不依赖 node)
    mjs = (REPO / "site" / "src" / "lib" / "faq-anchor.mjs").read_text(encoding="utf-8")
    mm = re.search(r"^export const FAQ_ID_RE = /\^(.+)\$/;$", mjs, re.M)
    mm_max = re.search(r"^export const FAQ_ID_MAX = (\d+);$", mjs, re.M)
    assert mm is not None and mm_max is not None, \
        "夹具自检失败:faq-anchor.mjs 的 FAQ_ID_RE / FAQ_ID_MAX 形态变了,测试同步改"
    expect("M faq id 正则:faq-anchor.mjs = checker",
           "^" + mm.group(1) + "$" == checker.FAQ_ID_RE.pattern,
           f"mjs=^{mm.group(1)}$ py={checker.FAQ_ID_RE.pattern}")
    expect("M faq id 上限:faq-anchor.mjs FAQ_ID_MAX = checker",
           int(mm_max.group(1)) == checker.FAQ_ID_MAX, f"mjs={mm_max.group(1)} py={checker.FAQ_ID_MAX}")
    # 锚点前缀 / 答案框 id:唯一实现在 faq-anchor.mjs;tools/check_site_seo.py 是纯标准库脚本
    # (import 不了 mjs),只能镜像一份字面量。两侧漂移虽然会在构建末尾以「全站问答缺锚点 /
    # 文章页缺答案框」报红,但那是在 dist 已落盘之后、也不点名根因——这里静态提取两侧常量锁相等
    # (gen-llms.mjs / enhance.ts 直接 import 常量,不另抄,无需锁;TASK-39 总 review 补)
    seo = (REPO / "tools" / "check_site_seo.py").read_text(encoding="utf-8")
    for const in ("FAQ_ANCHOR_PREFIX", "IN_SHORT_ID"):
        pm = re.search(rf'^{const} = "([^"]*)"$', seo, re.M)
        mm_const = re.search(rf'^export const {const} = "([^"]*)";$', mjs, re.M)
        assert pm is not None and mm_const is not None, \
            f"夹具自检失败:{const} 的写法变了(check_site_seo.py / faq-anchor.mjs),测试同步改"
        expect(f"M 锚点常量 {const}:check_site_seo.py = faq-anchor.mjs",
               pm.group(1) == mm_const.group(1), f"py={pm.group(1)!r} mjs={mm_const.group(1)!r}")


def main() -> int:
    print("=== faq id(TASK-39.1)测试 ===")
    checker_cases()
    generator_unit_cases()
    generator_e2e_cases()
    page_code_cases()
    ts_contract_cases()
    print(f"=== {len(failures)} 项失败 ===")
    for f in failures:
        print(f"  FAILED: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
