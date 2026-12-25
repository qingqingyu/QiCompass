"""命书八章的文风尺子:拿 evalkit 跑出来的整本命书,量哪里像 AI 写的。只量简体中文。

    cd backend
    python -m evalkit.runner --skip-judge                      # 改模板前、改模板后各跑一次(花钱)
    python -m evalkit.chapter_style <旧 run> <新 run>           # 不调 AI,打印对比表
    python -m evalkit.chapter_style <新 run> --show 20          # 顺带列出命中的原文

用法跟着做法走(思路来自开源项目 Lieflat Less AI Tone;它的许可证不许商用,这里没有用它的代码、
词表和语料,判据与数字都是自己写、自己量的):

1. 先量再改。直觉说「AI 味」的地方,量出来未必比真人多;只改量得出差距的。
2. 看一个数之前先 --show 读 20 条原文,确认数到的真是那种毛病。
3. 改完用同一把尺子再量一次,同时看别的行有没有变坏。
4. 数字是信号,不是门禁:不进生产路径,也不为了凑真人的数硬改句子。

「真人」一列:HC3-Plus 里 240 条真人中文长回答(150–450 字、至少 5 个「你」、讲心情 / 性格 / 相处的);
「同题 AI」一列:让线上同款 DeepSeek 把同样的内容重写一遍。两列只有统计数字,原文没有进仓库。
体裁不同(问答 vs 一两句一格的命书),看方向,别当目标值。
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

# 确保从 backend/ 目录运行时能找到 app 包(对齐 evalkit.runner)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ai.prompts import CHAPTER_MODULES

_CHAPTERS = tuple(sorted(CHAPTER_MODULES))    # m0_… 到 m7_…,按章序
# 不算正文的字段:依据、枚举值、几个字的名字和标题、固定用途的提醒
_NOT_PROSE = frozenset({
    "evidence", "energy", "dominant", "secondary", "latent", "from", "to", "driver", "type", "cost",
    "gain_or_loss", "rank", "day", "name", "point", "stage", "phase", "idea", "form", "system",
    "focus", "env", "scene", "disclaimer", "medical_note", "structure_fingerprint", "headline",
})
_HAN = re.compile(r"[一-鿿]")
# 命理词只该出现在依据里。火气、三五行是平常话,不算
_TERM = re.compile(
    r"比肩|劫财|食神|伤官|偏财|正财|七杀|正官|偏印|正印|比劫|食伤|财星|官杀|印星|日主|十神|喜用|身强|身弱|身旺"
    r"|(?<![一两三几])五行|(?!火气)[木火土金水][旺弱多少重气运]|命盘|盘里|这张盘|流年|本命")
_LUCK_PILLAR = re.compile(r"约[^（]{1,12}（[^）]*运）")   # M0 规定的大运写法「约 X 岁起的那十年（某某运）」
_DECLARATION = "不入常格"                              # 从格盘每章都要说的那句声明,重复是规定
_REPEAT_MIN_CHARS = 8      # 太短的句子天然容易像
_REPEAT_OVERLAP = 0.5      # 4 字片段重合过半算近似重复
_PHRASE_CHARS = 7
_PHRASE_CHAPTERS = 3


def _han(text: str) -> str:
    return "".join(_HAN.findall(text))


def _prose(node: object, path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], str]]:
    """逐个吐出给对方看的正文字段(路径, 文字)。"""
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            if key not in _NOT_PROSE:
                yield from _prose(value, (*path, key))
    elif isinstance(node, list):
        for item in node:
            yield from _prose(item, path)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[。！？!?…；;\n])", text) if len(_han(s)) >= 2]


def _clauses(sentence: str) -> list[str]:
    return [c for c in re.split(r"[，,、：:]", sentence.rstrip("。！？!?；;…\n ")) if _HAN.search(c)]


def _grams(text: str, n: int) -> set[str]:
    han = _han(text)
    return {han[i:i + n] for i in range(len(han) - n + 1)}


# ---------- 一章一章看的句式 ----------

def _opening(sentence: str) -> str:
    return sentence.lstrip("“”「『 -·0123456789.、")[:1]


def _share(hits: list[bool]) -> float:
    return sum(hits) / len(hits) if hits else 0.0


def _length_cv(text: str, sents: list[str]) -> float:
    sizes = [len(_han(s)) for s in sents]
    return statistics.pstdev(sizes) / statistics.mean(sizes)


def _per_thousand(pattern: str) -> Callable[[str, list[str]], float]:
    return lambda text, sents: len(re.findall(pattern, text)) * 1000 / len(_han(text))


@dataclass(frozen=True)
class Habit:
    """一项句式习惯:真人 / 同题 AI 的参照值 + 对一章正文的算法。"""
    name: str
    human: float
    same_topic_ai: float
    measure: Callable[[str, list[str]], float]


HABITS: tuple[Habit, ...] = (
    Habit("「你」开头的句子占比", 0.15, 0.27, lambda t, s: _share([_opening(x) == "你" for x in s])),
    Habit("相邻两句同一个字开头占比", 0.06, 0.12,
          lambda t, s: _share([_opening(a) == _opening(b) for a, b in zip(s, s[1:])])),
    Habit("一句正好两三个小句占比", 0.44, 0.64, lambda t, s: _share([len(_clauses(x)) in (2, 3) for x in s])),
    Habit("「容易 / 往往 / 多半」每千字", 0.65, 1.08, _per_thousand(r"容易|往往|多半")),
    # 下面三行模板里写规则压不动(2026-12-25 试过),只作记录
    Habit("句子长短变化(变异系数)", 0.58, 0.39, _length_cv),
    Habit("「把」每千字", 1.11, 1.68, _per_thousand("把")),
    Habit("顿号每千字", 1.24, 8.84, _per_thousand("、")),
)


def chapter_habits(output: dict) -> dict[str, float] | None:
    """一章的句式习惯;不足三句的章没法算占比,返回 None。"""
    text = "\n".join(t for _, t in _prose(output) if len(_han(t)) >= 6)
    sents = _sentences(text)
    if len(sents) < 3:
        return None
    return {h.name: h.measure(text, sents) for h in HABITS}


# ---------- 整本一起看的毛病 ----------

@dataclass
class Findings:
    """一本命书的命中原文;表里的数是各列表的长度。"""
    cross_repeats: list[str] = field(default_factory=list)
    inner_repeats: list[str] = field(default_factory=list)
    stock_phrases: list[str] = field(default_factory=list)
    leaked_terms: list[str] = field(default_factory=list)
    wrong_keys: list[str] = field(default_factory=list)


FINDING_ROWS: tuple[tuple[str, str], ...] = (
    ("cross_repeats", "两章之间近似重复的句对 / 本"),
    ("inner_repeats", "同一章里近似重复的句对 / 本"),
    ("stock_phrases", "三章以上都出现的 7 字片段 / 本"),
    ("leaked_terms", "命理词漏进正文 / 本"),
    ("wrong_keys", "键或层次跟模板不一致 / 本"),
)


def find_repeats(book: dict[str, dict], found: Findings) -> None:
    rows = [(module, sent, _grams(sent, 4))
            for module, output in book.items()
            for _, text in _prose(output)
            for sent in _sentences(text)
            if len(_han(sent)) >= _REPEAT_MIN_CHARS and _DECLARATION not in sent]
    for i, (mod_a, sent_a, grams_a) in enumerate(rows):
        for mod_b, sent_b, grams_b in rows[i + 1:]:
            if len(grams_a & grams_b) < _REPEAT_OVERLAP * min(len(grams_a), len(grams_b)):
                continue
            hit = f"{mod_a[:2]} {sent_a} ↔ {mod_b[:2]} {sent_b}"
            (found.inner_repeats if mod_a == mod_b else found.cross_repeats).append(hit)
    chapters: dict[str, set[str]] = defaultdict(set)
    for module, sent, _ in rows:
        for phrase in _grams(sent, _PHRASE_CHARS):
            chapters[phrase].add(module)
    found.stock_phrases += sorted(p for p, mods in chapters.items() if len(mods) >= _PHRASE_CHAPTERS)


def find_leaked_terms(book: dict[str, dict], found: Findings) -> None:
    for module, output in book.items():
        for path, text in _prose(output):
            if (module, path) == ("m0_structure", ("main_axis", "body")):
                continue    # 模板规定这一段要点出十神
            for sent in _sentences(_LUCK_PILLAR.sub("", text)):
                if _DECLARATION not in sent:
                    found.leaked_terms += [f"{module[:2]}.{'.'.join(path)}「{term}」{sent}"
                                           for term in _TERM.findall(sent)]


def template_skeleton(prompt: str) -> dict:
    """从渲染好的 prompt 里取「输出 JSON：」后面那份样子。找不到就报错:模板换了写法,这里要跟着改。"""
    _, marker, tail = prompt.partition("输出 JSON：\n")
    if not marker:
        raise ValueError("prompt 里没有「输出 JSON：」这一行,取不到模板的键")
    return json.loads(tail.split("\n\n", 1)[0])


def key_mismatches(node: object, skeleton: object, path: str = "") -> list[str]:
    """输出与模板样子逐层比键;只看键和层次,不看写了什么。"""
    if isinstance(skeleton, dict):
        if not isinstance(node, dict):
            return [f"{path or '顶层'} 应为对象"]
        out = [f"缺 {path}.{k}" for k in skeleton if k not in node]
        out += [f"多 {path}.{k}" for k in node if k not in skeleton]
        for key in skeleton.keys() & node.keys():
            out += key_mismatches(node[key], skeleton[key], f"{path}.{key}")
        return out
    if isinstance(skeleton, list):
        if not isinstance(node, list):
            return [f"{path} 应为数组"]
        item = skeleton[0] if skeleton else ""
        return [m for i, value in enumerate(node) for m in key_mismatches(value, item, f"{path}[{i}]")]
    return [f"{path} 应为文字"] if isinstance(node, (dict, list)) else []


# ---------- 读 run、出表 ----------

def measure_run(run: Path) -> tuple[dict[str, float], list[tuple[str, Findings]]]:
    """量一个 run。只算八章齐全的书:缺章的书跨章重复天然少,混进来会让数字变好看。"""
    books: list[tuple[str, Findings]] = []
    habits: dict[str, list[float]] = defaultdict(list)
    for case_dir in sorted(run.glob("case_*")):
        files = {m: case_dir / m / "response.json" for m in _CHAPTERS}
        missing = [m for m, f in files.items() if not f.exists()]
        if missing:
            print(f"跳过 {run.name}/{case_dir.name}:缺 {'、'.join(missing)}", file=sys.stderr)
            continue
        book = {m: json.loads(f.read_text(encoding="utf-8")) for m, f in files.items()}
        found = Findings()
        find_repeats(book, found)
        find_leaked_terms(book, found)
        for module, output in book.items():
            skeleton = template_skeleton((case_dir / module / "prompt.txt").read_text(encoding="utf-8"))
            found.wrong_keys += [f"{module[:2]} {m}" for m in key_mismatches(output, skeleton)]
            for name, value in (chapter_habits(output) or {}).items():
                habits[name].append(value)
        books.append((case_dir.name, found))
    if not books:
        raise ValueError(f"{run} 里没有一本八章齐全的命书")
    values = {label: statistics.mean(len(getattr(f, key)) for _, f in books) for key, label in FINDING_ROWS}
    values |= {name: statistics.mean(v) for name, v in habits.items()}
    return values, books


def format_table(runs: list[tuple[str, dict[str, float], int]]) -> str:
    head = ["", "真人", "同题 AI", *(f"{name}（{n} 本）" for name, _, n in runs)]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for _, label in FINDING_ROWS:
        lines.append(f"| {label} | – | – | " + " | ".join(f"{v[label]:.1f}" for _, v, _ in runs) + " |")
    for h in HABITS:
        cells = " | ".join(f"{v[h.name]:.2f}" for _, v, _ in runs)
        lines.append(f"| {h.name} | {h.human:.2f} | {h.same_topic_ai:.2f} | {cells} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalkit.chapter_style", description="命书八章的文风尺子(不调 AI)")
    parser.add_argument("runs", nargs="+", type=Path, help="evalkit run 目录,旧的写在前面")
    parser.add_argument("--show", type=int, default=0, metavar="N", help="每个 run 每种毛病列出前 N 条原文")
    args = parser.parse_args(argv)
    try:
        measured = [(run, *measure_run(run)) for run in args.runs]
    except (OSError, ValueError) as e:    # JSONDecodeError 是 ValueError
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(format_table([(run.resolve().name, values, len(books)) for run, values, books in measured]))
    for run, _, books in measured if args.show else ():
        for key, label in FINDING_ROWS:
            hits = [f"{case} {hit}" for case, found in books for hit in getattr(found, key)]
            print(f"\n## {run.resolve().name} · {label}:共 {len(hits)} 条")
            print("\n".join(f"- {hit}" for hit in hits[:args.show]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
