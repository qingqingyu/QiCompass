#!/usr/bin/env python3
"""给内容页 frontmatter 的每条 faq 生成固定 id(TASK-39.1)。

渲染出的页内锚点是 `faq-{id}`(FaqList / FaqBlock / 首页),FAQPage 结构化数据的
Question.url 也指向它——外部链接与 AI 引用一旦出现,id 就永不改(规则见
site/CONTENT_GUIDE.md)。本脚本入库,以后写新页也能用。

生成规则:
  - 按 en 页的问题文本生成:去撇号、转小写、按非 ASCII 字母数字切分成词;去掉英文
    虚词(冠词 / 代词 / 助动词 / 介词 / 连接词 / 疑问词,见 STOPWORDS),剩下的实词
    按原序用连字符拼接;再拼一个词就超 48 字符时停在那一个词之前(不截半个词,
    通常 5–8 个词)。问题里只有虚词时退回全部词;没有 ASCII 词(纯中文)时无从取词
    → 报错退出,该条须手写 id(规则见 CONTENT_GUIDE.md;不写 q{序号} 占位——写完
    --check 就绿,没人会再回头看)
  - 同一页撞车:第二条起加 -2、-3…(后缀放不下时先从尾部整词让位)
  - 繁中页按**位置**沿用英文双胞胎页({collection}/en/{slug}.md)的 id,两种语言
    同一个锚点;英文页不存在或问答条数不一致 → 报错退出(不猜)
  - 已有 id 的条目不动(幂等);只插入 `id:` 行(放在该条 `a:` 之后、缩进与 `a:`
    相同),其他一个字节不动——updated / reviewedBy 不动,不需要重新过目

用法(仓库根):
    python3 tools/add_faq_ids.py                 # 写入缺 id 的条目
    python3 tools/add_faq_ids.py --check         # 只检查:有缺 id 的条目 → exit 1,不写
    python3 tools/add_faq_ids.py --dir <dir>     # 内容目录(默认 site/src/content;测试夹具用)
退出码:0 = 无事可做 / 已写入;1 = --check 发现缺失;2 = 脚本自身错误(数据形态不符)。
"""
from __future__ import annotations

import argparse
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "site" / "src" / "content"
LANGS = ("en", "zh-hant")
SOURCE_LANG = "en"  # id 从这一腿的问题文本生成,另一腿按位置沿用

# id 长度上限:与 tools/check_site_content.py 的 FAQ_ID_MAX、content.config.ts 的 faqId、
# site/src/lib/faq-anchor.mjs 的 FAQ_ID_MAX 同一个数(四份实现,site/tests/test_faq_ids.py
# 锁相等——本脚本纯标准库,不 import checker)
MAX_LEN = 48
# 英文虚词:只去这一表里的词,其余(含 one / two / same / have 这类可作实词的)一律保留
STOPWORDS = frozenset("""
a an the and or but if of to in on at for from with by as than is are am be been being was
were do does did done i me my mine you your it its this that these those there here what which
who whom whose how why when where will would can could shall should may might must not no nor
so too very just also such between rather
""".split())

_ITEM_LINE = re.compile(r"\s*- ([A-Za-z][A-Za-z0-9]*):(.*)")
_KEY_LINE = re.compile(r"\s*([A-Za-z][A-Za-z0-9]*):(.*)")


def words_of(question: str) -> list[str]:
    """问题文本 → ASCII 词序列(去撇号、转小写、按非字母数字切分;非 ASCII 字母是分隔符)。"""
    text = question.replace("'", "").replace("’", "").lower()
    return [w for w in re.split(r"[^a-z0-9]+", text) if w]


def base_id(question: str) -> str:
    """问题文本 → 候选 id(未去重):实词按序拼接,按整词截到 MAX_LEN 以内。

    只有虚词 → 退回全部词;没有 ASCII 词 → 空串(调用方报错,该条须手写)。
    首个实词自身就超长 → ValueError(按整词截不出来,须手写,不截半个词)。"""
    words = words_of(question)
    content = [w for w in words if w not in STOPWORDS] or words
    parts: list[str] = []
    for w in content:
        if parts and len("-".join(parts)) + 1 + len(w) > MAX_LEN:
            break
        parts.append(w)
    if parts and len(parts[0]) > MAX_LEN:
        raise ValueError(
            f"问题 {question!r} 的首个实词 {parts[0]!r} 超过 {MAX_LEN} 字符,无法按整词生成 id,请手写")
    return "-".join(parts)


def unique_id(base: str, taken: set[str]) -> str:
    """base 未被占用 → base;否则 -2、-3…;后缀放不下时先从尾部整词让位。"""
    if base not in taken:
        return base
    n = 2
    while True:
        stem = base
        while len(stem) + len(f"-{n}") > MAX_LEN:
            if "-" not in stem:
                stem = ""  # 单个词让无可让(rsplit 不会缩短无连字符的串)
                break
            stem = stem.rsplit("-", 1)[0]
        if not stem:
            raise ValueError(f"id {base!r} 加去重后缀后无法在 {MAX_LEN} 字符内整词让位,请手写")
        candidate = f"{stem}-{n}"
        if candidate not in taken:
            return candidate
        n += 1


def _scalar(raw: str, path: Path, line_no: int) -> str:
    """faq 条目的行内值:双引号串去引号(`\\"` 还原),裸串原样;空值 → ValueError。"""
    raw = raw.strip()
    if not raw:
        raise ValueError(f"{path}:{line_no}: faq 条目的键没有行内值")
    if raw.startswith('"'):
        if not raw.endswith('"') or len(raw) < 2:
            raise ValueError(f"{path}:{line_no}: faq 条目的引号字符串未闭合: {raw[:40]!r}")
        return raw[1:-1].replace('\\"', '"')
    return raw


@dataclass
class FaqItem:
    """frontmatter faq 列表的一条:各键的行内值与所在行号(1 起)。"""
    start_line: int                                  # `- ` 起始行
    values: dict[str, str] = field(default_factory=dict)
    lines: dict[str, int] = field(default_factory=dict)


def _key_indent(line: str) -> int:
    """键所在列:`- a:` 起条时键在 `- ` 之后(列表项缩进 + 2),否则就是行首缩进。"""
    col = len(line) - len(line.lstrip(" "))
    return col + 2 if line.lstrip(" ").startswith("- ") else col


def _frontmatter_end(lines: list[str], path: Path) -> int:
    """返回结束围栏 `---` 的下标;形态不符 → ValueError。"""
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path}: 第 1 行必须是 ---")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return i
    raise ValueError(f"{path}: frontmatter 未闭合(缺结束 ---)")


def scan_faq(text: str, path: Path) -> list[FaqItem]:
    """扫出 frontmatter `faq:` 块的条目。只认 CONTENT_GUIDE.md 约定的形态:
    `- q:` 起条、续行键、值全在行内;越界 → ValueError。没有 faq 块 → 空列表。"""
    lines = text.split("\n")
    end = _frontmatter_end(lines, path)
    start = next((i for i in range(1, end) if re.fullmatch(r"faq:\s*(?:#.*)?", lines[i])), None)
    if start is None:
        return []
    items: list[FaqItem] = []
    cur: FaqItem | None = None
    for i in range(start + 1, end):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line.startswith(" "):
            break
        m = _ITEM_LINE.fullmatch(line)
        if m:
            cur = FaqItem(start_line=i + 1)
            items.append(cur)
        else:
            m = _KEY_LINE.fullmatch(line)
            if not m or cur is None:
                raise ValueError(f"{path}:{i + 1}: faq 块里无法识别的行: {stripped[:50]!r}")
        key = m.group(1)
        if key in cur.lines:
            raise ValueError(f"{path}:{i + 1}: faq 条目键 {key} 重复")
        cur.lines[key] = i + 1
        cur.values[key] = _scalar(m.group(2), path, i + 1)
    return items


def plan_page(text: str, path: Path, twin_ids: list[str] | None) -> tuple[str, list[str], list[str]]:
    """一页的插入计划 → (新文本, 本页全部 id 按位置的列表, 将插入的 id 列表)。

    twin_ids 非空时(繁中腿)缺 id 的条目按位置取英文腿的 id;条数不一致、或沿用的 id
    与本页已有 id 撞车 → ValueError(不猜、不改英文腿的 id)。英文腿(en)的条目缺 q:、
    或问题没有 ASCII 词 → ValueError(后者须手写 id)。"""
    items = scan_faq(text, path)
    if twin_ids is not None and len(items) != len(twin_ids):
        raise ValueError(
            f"{path}: faq {len(items)} 条,与英文双胞胎页 {len(twin_ids)} 条不一致,"
            "id 无法按位置沿用(两种语言的问答须一一对应)")
    lines = text.split("\n")
    ids: list[str] = []
    inserted: list[str] = []
    inserts: list[tuple[int, str]] = []  # (插在这个行号之后, 行文本)
    taken = {it.values["id"] for it in items if "id" in it.values}
    for pos, it in enumerate(items):
        if "id" in it.values:
            ids.append(it.values["id"])
            continue
        if "a" not in it.lines:
            raise ValueError(f"{path}:{it.start_line}: faq 条目没有 a: 行,id 无处安放")
        if twin_ids is not None:
            new_id = twin_ids[pos]
            if new_id in taken:
                raise ValueError(f"{path}:{it.start_line}: 沿用英文腿的 id {new_id!r} 与本页已有 id 重复")
        else:
            if "q" not in it.lines:
                raise ValueError(f"{path}:{it.start_line}: faq 条目没有 q: 行,id 无从按问题文本生成")
            try:
                base = base_id(it.values["q"])
            except ValueError as e:  # 首个实词超长:补上 文件:行号,与其余报错同一口径
                raise ValueError(f"{path}:{it.lines['q']}: {e}") from e
            if not base:
                raise ValueError(
                    f"{path}:{it.lines['q']}: 问题里没有 ASCII 词,无从生成 id,"
                    "请手写该条的 id(规则见 CONTENT_GUIDE.md)")
            new_id = unique_id(base, taken)
        taken.add(new_id)
        ids.append(new_id)
        inserted.append(new_id)
        # 缩进与该条 a: 键同列(规格 39.1.1),不取别的键——`- a:` 起条时 a 在 `- ` 之后
        inserts.append((it.lines["a"], " " * _key_indent(lines[it.lines["a"] - 1]) + f"id: {new_id}"))
    for line_no, line_text in sorted(inserts, reverse=True):
        lines.insert(line_no, line_text)
    return "\n".join(lines), ids, inserted


def plan_tree(content_dir: Path, files: list[Path]) -> list[tuple[Path, str, list[str]]]:
    """全部内容文件的插入计划:(路径, 新文本, 插入的 id)。先 en 腿(生成),再另一腿(沿用)。"""
    pages: dict[tuple[str, str], dict[str, Path]] = {}
    for p in files:
        collection, lang, filename = p.relative_to(content_dir).parts
        if lang not in LANGS:
            raise ValueError(f"{p}: 语言目录 {lang!r} 未登记(只认 {' / '.join(LANGS)})")
        pages.setdefault((collection, filename[:-3]), {})[lang] = p
    plans: list[tuple[Path, str, list[str]]] = []
    for (collection, slug), by_lang in sorted(pages.items()):
        source = by_lang.get(SOURCE_LANG)
        source_ids: list[str] | None = None
        if source is not None:
            new_text, source_ids, inserted = plan_page(source.read_text(encoding="utf-8"), source, None)
            plans.append((source, new_text, inserted))
        for lang, path in sorted(by_lang.items()):
            if lang == SOURCE_LANG:
                continue
            if source_ids is None:
                twin = content_dir / collection / SOURCE_LANG / f"{slug}.md"
                raise ValueError(f"{path}: 没有英文双胞胎页 {twin},id 无从沿用")
            new_text, _, inserted = plan_page(path.read_text(encoding="utf-8"), path, source_ids)
            plans.append((path, new_text, inserted))
    return plans


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default=str(CONTENT), help="内容目录(默认 site/src/content)")
    parser.add_argument("--check", action="store_true", help="只检查不写入:有缺 id 的条目则 exit 1")
    args = parser.parse_args()

    content_dir = Path(args.dir)
    if not content_dir.is_dir():
        print(f"脚本自身错误: 内容目录不存在 {content_dir}", file=sys.stderr)
        return 2
    files = sorted(p for p in content_dir.glob("*/*/*.md") if not p.name.startswith("."))
    try:
        plans = plan_tree(content_dir, files)
    except (ValueError, OSError) as e:
        print(f"脚本自身错误(exit 2): {e}", file=sys.stderr)
        return 2

    changed = [(path, new_text, inserted) for path, new_text, inserted in plans if inserted]
    for path, _, inserted in changed:
        shown = f"({'、'.join(inserted)})" if len(inserted) <= 3 else ""
        print(f"{path.relative_to(content_dir)}: {'缺' if args.check else '插入'} {len(inserted)} 条 id{shown}")
    if not changed:
        print(f"结果: PASS({len(files)} 个文件的 faq 都已有 id,规则见 CONTENT_GUIDE.md)")
        return 0
    if args.check:
        print(f"结果: FAIL({len(changed)} 个文件的 faq 缺 id;跑 python3 tools/add_faq_ids.py 补齐)")
        return 1
    for path, new_text, _ in changed:
        path.write_text(new_text, encoding="utf-8")
    print(f"结果: 已写入 {len(changed)} 个文件")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as e:  # 写文件失败等 main() 没包到的数据 / IO 错误 → exit 2
        print(f"脚本自身错误(exit 2): {e}", file=sys.stderr)
        sys.exit(2)
    except Exception:  # noqa: BLE001  顶层兜底:脚本自身的 bug 也走 exit 2,但保留 traceback
        print("脚本自身错误(exit 2): 未预期的异常", file=sys.stderr)
        traceback.print_exc()
        sys.exit(2)
