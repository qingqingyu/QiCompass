"""小白读者:找一个不懂命理、没见过 prompt 的读者通读命书,逐句挑毛病,代码再把挑中的句子删掉。

    python -m evalkit.naive_reader <旧版 run> <新版 run> [--runs-dir DIR]

一般不直接跑,用 `backend/chapter_trial.sh` 一条命令跑完「旧版 → 新版 → 小白 → 盲读表」。

小白只挑句子(看不懂 / 重复 / 空话)并写下想问作者的话,**不改写**:原文没有的信息,改写只能
现编,还可能改动五行与喜忌。删哪句由小白定,怎么删由代码做,留下的每一句都与原文逐字相同。

产物落在 <runs-dir>/blind-<UTC 时间>/:
- blind.md    盲读表:每盘三份(旧版 / 新版 / 新版 + 小白删句)随机排成甲乙丙
- key.json    答案:甲乙丙各是哪一份、字数、跳过的盘
- xiaobai.md  小白挑了哪些句子、想问什么(会透露哪份是删过的,读完盲读表再看)

只支持中文、只看 M1 / M2(2026-12-23 去 AI 味试改的两章)。评测工具,不进线上请求。
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import random
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.errors import AIProviderError

from .judge import create_judge_client
from .llm_json import parse_llm_json
from .store import RUNS_DIR, read_meta

MODULES: tuple[str, ...] = ("m1_talent", "m2_high_low")
MODULE_TITLES = {"m1_talent": "天赋本事", "m2_high_low": "高配 vs 低配"}
FLAG_TYPES: tuple[str, ...] = ("看不懂", "重复", "空话")
READER_TEMPERATURE = 0.2  # 挑句要稳,与裁判同档
SIDES = ("甲", "乙", "丙")

# 不编号、不删:命理依据(小白也不看)、枚举值、条目名(短语,放在小标题里)
_SKIP_KEYS = frozenset({"evidence", "energy", "name"})
# 盲读表里的小标题,取 iOS ChapterContent.swift 的中文标签;表里没有的键显示原键名
_LABELS = {
    "innate": "天赋能力", "trained": "训练能力", "defensive": "防御性能力",
    "behavior": "行为表现", "trained_by": "训练来源", "looks_like": "看起来像",
    "actual_cost": "实际代价", "one_leverage": "唯一杠杆",
    "high_config": "高配版", "low_config": "低配版", "portrait": "画像",
    "observable_signals": "可观察信号", "threshold": "分界点",
    "environment": "环境资源", "enables": "跑得开的环境", "suppresses": "压制它的环境",
    "belief": "限制性信念", "limiting_belief": "信念", "origin": "来源",
    "ceiling_effect": "上限效应", "awareness": "自我觉察", "key_moment": "关键节点",
    "what_to_notice": "该看见什么", "early_warnings": "低配早期信号",
    "switch_actions": "切回高配的动作", "trigger": "触发条件",
}

# 一句 = 到句末标点 / 换行 / 文末为止。引号里的内容整体算一段,里面的句号不断句——
# 「别人问「有人做过吗？」，你……」从引号处断开,删掉前半句会剩一个逗号开头的残句
_SENTENCE_RE = re.compile(
    r"(?:「[^」]*」|『[^』]*』|“[^”]*”|[^。！？!?\n])*(?:[。！？!?]+[）)]*\n*|\n+|$)")

FieldPath = tuple[str | int, ...]

READER_PROMPT = """你是一个普通人，第一次付钱看命书。你不懂命理，也不知道这份命书是怎么写出来的。

下面是写给你的内容，每句话前面有编号。从头到尾读一遍，挑出让你有这三种反应的句子：
- 看不懂：读完不知道在说什么，或者要懂命理才明白
- 重复：前面已经说过这个意思，换了个说法又说一遍（第一次说的那句不挑）
- 空话：放在谁身上都成立，或者删掉它你什么都没少知道

每挑一句，写下你想当面问作者的一句话。没有问题的句子不要挑，一句都不挑也可以。不要改写，不要提修改建议。

{text}

只输出 JSON，不加任何其他文字：
{{"flags": [{{"id": 编号, "type": "看不懂 / 重复 / 空话 三选一", "question": "你想问作者的话"}}]}}"""


@dataclass(frozen=True)
class Sentence:
    id: int
    module: str
    path: FieldPath
    text: str


@dataclass(frozen=True)
class Flag:
    id: int
    type: str
    question: str


# ---------- 切句 / 删句 ----------


def iter_fields(node: Any, path: FieldPath = ()) -> Iterator[tuple[FieldPath, str]]:
    """逐个给出正文字段(路径, 文本);跳过 _SKIP_KEYS 与空串。"""
    if isinstance(node, str):
        if node.strip():
            yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            if key not in _SKIP_KEYS:
                yield from iter_fields(value, (*path, key))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from iter_fields(value, (*path, i))


def split_sentences(text: str) -> list[str]:
    """切句;拼回去与原文逐字相同。"""
    return [s for s in _SENTENCE_RE.findall(text) if s]


def number_sentences(outputs: dict[str, dict[str, Any]]) -> list[Sentence]:
    """按阅读顺序给全部正文句子编号(从 1 起,跨章连续——M2 重复 M1 也要能挑出来)。"""
    result: list[Sentence] = []
    for module in MODULES:
        for path, text in iter_fields(outputs[module]):
            for sentence in split_sentences(text):
                if sentence.strip():
                    result.append(Sentence(len(result) + 1, module, path, sentence))
    return result


def _set_at(node: Any, path: FieldPath, value: str) -> None:
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def trim(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
         flags: Sequence[Flag]) -> tuple[dict[str, dict[str, Any]], set[int]]:
    """删掉被挑中的句子 → (删后的输出, 被挑中但留下的句子编号)。

    整段都被挑中时留第一句:空字段会让 App 少一栏、下游章节缺链字段。这种段落说明模板
    本来就不该要这个字段,编号返回给报告单独标出。
    """
    flagged = {f.id for f in flags}
    result = copy.deepcopy(outputs)
    kept: set[int] = set()
    by_field: dict[tuple[str, FieldPath], list[Sentence]] = {}
    for s in sentences:
        by_field.setdefault((s.module, s.path), []).append(s)
    for (module, path), group in by_field.items():
        remaining = [s for s in group if s.id not in flagged]
        if len(remaining) == len(group):
            continue
        if not remaining:
            remaining = group[:1]
            kept.add(group[0].id)
        _set_at(result[module], path, "".join(s.text for s in remaining).strip())
    return result, kept


# ---------- 小白 ----------


def _heading(output: dict[str, Any], path: FieldPath) -> str:
    """路径 → 小标题;列表条目有名字就带上名字,没有就编号(「天赋能力 1 埋头钻研 · 行为表现」)。"""
    parts: list[str] = []
    node: Any = output
    for key in path:
        node = node[key]
        if isinstance(key, int):
            name = node.get("name") if isinstance(node, dict) else None
            parts[-1] += f" {key + 1}" + (f" {name}" if name else "")
        else:
            parts.append(_LABELS.get(key, key))
    return " · ".join(parts)


def build_reader_prompt(outputs: dict[str, dict[str, Any]],
                        sentences: Sequence[Sentence]) -> str:
    lines: list[str] = []
    module: str | None = None
    path: FieldPath | None = None
    for s in sentences:
        if s.module != module:
            lines += ["", f"# {MODULE_TITLES[s.module]}"]
            module, path = s.module, None
        if s.path != path:
            lines += ["", f"【{_heading(outputs[s.module], s.path)}】"]
            path = s.path
        lines.append(f"{s.id}. {s.text.strip()}")
    return READER_PROMPT.format(text="\n".join(lines).strip())


def parse_flags(response: str, sentences: Sequence[Sentence]) -> list[Flag]:
    """解析小白的回复;结构不对一律 ValueError,不当成「没挑出问题」。"""
    items = parse_llm_json(response).get("flags")
    if not isinstance(items, list):
        raise ValueError(f"小白输出缺 flags 列表(得到 {type(items).__name__})")
    valid = {s.id for s in sentences}
    flags: dict[int, Flag] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"小白输出的条目不是对象: {item!r}")
        raw_id, kind, question = item.get("id"), item.get("type"), item.get("question")
        if isinstance(raw_id, str) and raw_id.strip().isdecimal():
            raw_id = int(raw_id)
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id not in valid:
            raise ValueError(f"小白挑了不存在的编号: {item!r}")
        if kind not in FLAG_TYPES:
            raise ValueError(f"小白给的类型不在 {FLAG_TYPES}: {item!r}")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"小白没写想问的话: {item!r}")
        # 同一句被挑两次(两种反应都有)只记第一次
        flags.setdefault(raw_id, Flag(raw_id, kind, question.strip()))
    return [flags[i] for i in sorted(flags)]


async def ask_reader(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                     client: Any) -> list[Flag]:
    """一次全新的调用:只给成品文字,不给命盘和写作 prompt。瞬断重试口径同 runner。"""
    prompt = build_reader_prompt(outputs, sentences)
    for attempt in range(3):
        try:
            response = await client.interpret(prompt, temperature=READER_TEMPERATURE)
            return parse_flags(response, sentences)
        except AIProviderError as e:
            if e.reason not in ("timeout", "network") or attempt == 2:
                raise
            await asyncio.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")  # pragma: no cover


# ---------- 读 run ----------


def check_runs(old: dict[str, Any], new: dict[str, Any]) -> None:
    """两次 run 只该差 M1 / M2 的模板版本;别的不同就不是「同一张盘的新旧两版」。"""
    for label, meta in (("旧版", old), ("新版", new)):
        if meta["dry_run"]:
            raise ValueError(f"{label} run {meta['run_id']} 是 dry-run,没有正文")
    a, b = old["identity"], new["identity"]
    for dim in ("cases_hash", "provider", "model"):
        if a[dim] != b[dim]:
            raise ValueError(f"两次 run 的 {dim} 不同({a[dim]} / {b[dim]}),没法比模板")
    same = [m for m in MODULES if a["prompt_versions"].get(m) == b["prompt_versions"].get(m)]
    if same:
        raise ValueError(
            f"两次 run 的 {'、'.join(same)} 模板版本相同,比的是同一份模板"
            "(旧版要用改模板之前的提交跑)")


def load_case(run_dir: Path, case_id: str) -> dict[str, dict[str, Any]] | None:
    """一盘的 M1 + M2 输出;任一章没生成出来 → None。"""
    outputs: dict[str, dict[str, Any]] = {}
    for module in MODULES:
        path = run_dir / case_id / module / "response.json"
        if not path.exists():
            return None
        outputs[module] = json.loads(path.read_text(encoding="utf-8"))
    return outputs


# ---------- 产物 ----------


def body_chars(outputs: dict[str, dict[str, Any]]) -> int:
    """正文汉字数(不含命理依据)。"""
    return sum(len(re.findall(r"[一-鿿]", text))
               for module in MODULES for _, text in iter_fields(outputs[module]))


def render_body(outputs: dict[str, dict[str, Any]]) -> str:
    lines: list[str] = []
    for module in MODULES:
        lines += [f"**{MODULE_TITLES[module]}**", ""]
        for path, text in iter_fields(outputs[module]):
            lines += [f"{_heading(outputs[module], path)}：{text.strip()}", ""]
    return "\n".join(lines).rstrip()


def render_flags(case_id: str, outputs: dict[str, dict[str, Any]],
                 sentences: Sequence[Sentence], flags: Sequence[Flag],
                 kept: set[int]) -> str:
    by_id = {s.id: s for s in sentences}
    lines = [f"## {case_id}(共 {len(sentences)} 句,挑出 {len(flags)} 句)", ""]
    for f in flags:
        s = by_id[f.id]
        note = "(整段都被挑中,留了这一句)" if f.id in kept else ""
        lines += [f"- **{f.type}**{note} {MODULE_TITLES[s.module]} · {_heading(outputs[s.module], s.path)}",
                  f"  - 原句：{s.text.strip()}", f"  - 小白问：{f.question}"]
    return "\n".join([*lines, ""])


async def run(old_id: str, new_id: str, *, runs_dir: Path, client: Any,
              seed: int | None = None) -> dict[str, Any]:
    """读两次 run → 小白挑句 → 写三份产物,返回 {out_dir, cases, skipped}。"""
    check_runs(read_meta(old_id, runs_dir), read_meta(new_id, runs_dir))
    case_ids = sorted(p.name for p in (runs_dir / new_id).glob("case_*") if p.is_dir())
    skipped: dict[str, str] = {}
    pairs: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for case_id in case_ids:
        old, new = (load_case(runs_dir / r, case_id) for r in (old_id, new_id))
        if old is None or new is None:
            side = "旧版" if old is None else "新版"
            skipped[case_id] = f"{side}缺 M1 或 M2 的输出(生成失败,见该 run 的 results.jsonl)"
        else:
            pairs[case_id] = (old, new)

    numbered = {c: number_sentences(new) for c, (_, new) in pairs.items()}
    answers = await asyncio.gather(
        *(ask_reader(pairs[c][1], numbered[c], client) for c in pairs), return_exceptions=True)

    seed = seed if seed is not None else random.SystemRandom().getrandbits(32)
    rng = random.Random(seed)
    blind = ["# 命书盲读", "",
             "每盘三份,内容来自同一张命盘。读完在「我的选择」后写最像人写的那份(甲 / 乙 / 丙 / 都不行)。",
             "全部读完再打开 key.json 和 xiaobai.md。", ""]
    report = ["# 小白挑出的句子", ""]
    cases: dict[str, Any] = {}
    for case_id, answer in zip(pairs, answers):
        if isinstance(answer, BaseException):
            if not isinstance(answer, (AIProviderError, ValueError)):
                raise answer
            skipped[case_id] = f"小白调用失败: {type(answer).__name__}: {answer}"
            continue
        old, new = pairs[case_id]
        trimmed, kept = trim(new, numbered[case_id], answer)
        versions = {"旧版": old, "新版": new, "新版+小白": trimmed}
        order = list(versions)
        rng.shuffle(order)
        blind += [f"## {case_id}", ""]
        for side, version in zip(SIDES, order):
            blind += [f"### {side}", "", render_body(versions[version]), ""]
        blind += ["我的选择:", "", "---", ""]
        report.append(render_flags(case_id, new, numbered[case_id], answer, kept))
        cases[case_id] = {"order": dict(zip(SIDES, order)),
                          "chars": {k: body_chars(v) for k, v in versions.items()},
                          "flagged": len(answer), "sentences": len(numbered[case_id])}

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out_dir = runs_dir / f"blind-{stamp}"
    out_dir.mkdir(parents=True)
    (out_dir / "blind.md").write_text("\n".join(blind), encoding="utf-8")
    (out_dir / "xiaobai.md").write_text("\n".join(report), encoding="utf-8")
    (out_dir / "key.json").write_text(json.dumps(
        {"seed": seed, "old_run": old_id, "new_run": new_id, "reader_model": client.model,
         "cases": cases, "skipped": skipped}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"out_dir": out_dir, "cases": cases, "skipped": skipped}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="evalkit.naive_reader", description="小白读者挑句 + 新旧三版盲读表")
    parser.add_argument("old_run", help="改模板之前的 run 目录名")
    parser.add_argument("new_run", help="改模板之后的 run 目录名")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = parser.parse_args(argv)
    try:
        summary = asyncio.run(run(args.old_run, args.new_run, runs_dir=args.runs_dir,
                                  client=create_judge_client()))
    except (RuntimeError, ValueError) as e:
        print(f"ERROR: {e}")
        return 2
    for case_id, reason in summary["skipped"].items():
        print(f"⚠️ 跳过 {case_id}: {reason}")
    print(f"盲读表: {summary['out_dir'] / 'blind.md'}({len(summary['cases'])} 盘)")
    print("读完再看同目录的 key.json(答案)和 xiaobai.md(小白挑的句子)")
    return 1 if summary["skipped"] or not summary["cases"] else 0


if __name__ == "__main__":
    sys.exit(main())
