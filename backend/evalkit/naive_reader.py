"""命书成品的两种「挑句再改」做法放在一起比,再用人工划线判断谁挑得准。

    python -m evalkit.naive_reader <旧版 run> <新版 run> [--runs-dir DIR]   出盲读表
    python -m evalkit.naive_reader --score <盲读目录>                        划完线后算分

一般不直接跑,用 `backend/chapter_trial.sh`(会读 .env):不带参数一条命令跑完「旧版 → 新版 → 挑句 →
盲读表」,`--score <盲读目录>` 算分。

两种做法:
- 小白(自创):不懂命理的读者通读,挑「看不懂 / 重复 / 空话」,挑中的句子由代码删掉
- 编辑(照外部做法):流程取自 Chakrabarty 等 CHI 2025(arXiv 2409.14509)的「先挑句归类、再按类别
  改写或删除」;类别、改写约束与示例取自 op7418/Humanizer-zh(2026-09-23 版,MIT,Copyright (c) 2026
  歸藏;其上游 blader/humanizer 的模式来自维基百科 Signs of AI writing)。31 条里只取命书会犯的:
  2026-10 的 124 章 GLM 原文实测,破折号 99%、工程腔 97%、「」标签 94%、「不是…而是」92% 的章节
  命中;排版、客服腔、借权威等命书里没有的不取。「多余说明」「句子太绕」两类来自该论文

为什么要人工划线:Shaib 等 COLM 2026(arXiv 2509.19163)让 GPT-5 挑 AI 腔片段,和专业编辑
标的比,精确率与召回率都不到 0.2,模型自己挑的不能直接当真。划线取自内容设计常用的 highlighter
testing(GOV.UK / digital.gov:读者拿笔划出有问题的句子),再和「随便挑」的命中率比。

产物落在 <runs-dir>/blind-<UTC 时间>/,按这个顺序看:
- mark.md    新版逐句清单,先在这里划出有 AI 味的句子
- blind.md   盲读表:每盘三份(新版 / 小白删句 / 编辑改句)随机排成甲乙丙,旧版附在后面
- key.json   答案与两种做法各挑了哪些句子
- edits.md   四样 AI 腔的计数对比 + 每一句挑中的理由与改动(会透露答案,最后看)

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

from app.engine.term_translations import (
    FIVE_ELEMENTS_EN,
    SHENSHA_EN,
    STRENGTH_LABEL_ZH_EN,
    TEN_GODS_EN,
)
from app.errors import AIProviderError

from .judge import create_judge_client
from .llm_json import parse_llm_json
from .store import RUNS_DIR, read_meta

MODULES: tuple[str, ...] = ("m1_talent", "m2_high_low")
MODULE_TITLES = {"m1_talent": "天赋本事", "m2_high_low": "高配 vs 低配"}
READER_TYPES: tuple[str, ...] = ("看不懂", "重复", "空话")
EDITOR_TYPES: tuple[str, ...] = (
    "假对比", "重复收尾", "故作深刻", "强凑并列", "破折号", "生造词", "拔高", "多余说明", "句子太绕")
TEMPERATURE = 0.2  # 挑句要稳,与裁判同档
# 改写后的句子不许多出这些词(命理结论只能来自命盘);单字五行会误拦「水平」之类,误拦只是保留原句
_GUARDED_TERMS = frozenset(
    {*TEN_GODS_EN, *FIVE_ELEMENTS_EN, *STRENGTH_LABEL_ZH_EN, *SHENSHA_EN})
SIDES = ("甲", "乙", "丙")

# 不编号、不删:命理依据(小白也不看)、枚举值、条目名(短语,放在小标题里)
_SKIP_KEYS = frozenset({"evidence", "energy", "name"})
# 盲读表里的小标题,取 iOS ChapterContent.swift 的中文标签;表里没有的键显示原键名
_LABELS = {
    "innate": "天赋能力", "trained": "训练能力", "defensive": "防御性能力",
    "behavior": "平时的样子", "trained_by": "怎么练出来的", "looks_like": "别人眼里的你",
    "actual_cost": "你付出的", "one_leverage": "唯一杠杆",
    "high_config": "高配版", "low_config": "低配版", "portrait": "画像",
    "observable_signals": "可观察信号", "threshold": "分界点",
    "environment": "环境", "enables": "放得开的环境", "suppresses": "压住你的环境",
    "belief": "想法", "limiting_belief": "拖住你的想法", "origin": "怎么来的",
    "ceiling_effect": "信了它会怎样", "awareness": "留意自己", "key_moment": "什么时候",
    "what_to_notice": "留意什么", "early_warnings": "低配早期信号",
    "switch_actions": "切回高配的动作", "trigger": "什么时候容易出现",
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


EDITOR_DETECT_PROMPT = """你是中文编辑。下面是一份命书，每句话前面有编号。挑出需要改的句子，每句归到一类：
- 假对比：「不是 X，而是 Y」里，被否定的那一半没人说过，只用来抬高语气
- 重复收尾：段末用一句话把前面的意思再说一遍，或者总结出一个道理
- 故作深刻：格言、比喻听着深，没说出具体意思
- 强凑并列：并列的几项里有重复的或空的
- 破折号：用破折号硬接两句话，或者制造悬念
- 生造词：自己造的标签，或者拿「通道、输出、闭环、损耗、杠杆」这类工程词说人
- 拔高：给普通的事加上重大意义
- 多余说明：重复前面说过的，或者解释不用解释的事
- 句子太绕：太长，或者层层套「的」，读起来费劲

这份清单是线索，不是黑名单：两半都有信息的对比、各说一件事的并列、有解释作用的破折号都不用改。
一句只归一类。没有问题的句子不要挑。

{text}

只输出 JSON，不加任何其他文字：
{{"flags": [{{"id": 编号, "type": "上面九类之一"}}]}}"""

EDITOR_REWRITE_PROMPT = """你是中文编辑。下面是一份命书，每句话前面有编号。文末列出了要改的句子和毛病，请逐句改好，或者整句删掉。

改的时候：
1. 不加原文没有的事实、场景、数字和命理词。原文没有细节，改完也可以笼统，不要编细节让它显得具体
2. 保留否定、条件、程度和原来的判断，「可能」不能改成「会」
3. 去掉毛病就停，不要换一种漂亮话。只剩空话的句子整句删掉
4. 放回原处要和前后文接得上

示例（只学改法，不要用里面的内容）：
- 假对比：「这不仅是一个导出按钮，更是通往高效工作的全新入口。它可以导出 CSV。」→「这个按钮可以导出 CSV。」
- 破折号：「结果终于出现了——答案揭晓了——文件无法导出。」→「结果是文件无法导出。」
- 生造词：「我们采用“文稿-校对-发布一体化”机制，也就是在同一个页面完成写稿、校对和发布。」→「我们在同一个页面完成写稿、校对和发布。」
- 拔高：「页面提供全文搜索，彰显了团队对创新的不懈追求。」→「页面提供全文搜索。」

{text}

要改的句子：
{targets}

只输出 JSON，不加任何其他文字，每个要改的编号都要给；整句删掉就给空字符串：
{{"edits": [{{"id": 编号, "text": "改好的句子"}}]}}"""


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
    note: str = ""      # 小白想问作者的话;编辑没有


@dataclass(frozen=True)
class Review:
    """一种做法对一盘的处理:挑了哪些句子、各改成什么(空串 = 删)、哪些改动没采用。"""
    flags: list[Flag]
    changes: dict[int, str]
    rejected: dict[int, str]


# ---------- 切句 / 改句 ----------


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


def apply_changes(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                  changes: dict[int, str]) -> tuple[dict[str, dict[str, Any]], set[int]]:
    """按编号换句子(空串 = 删)→ (改后的输出, 本该删但留下的句子编号)。没点到的句子逐字不变。

    整段都被删时留第一句原文:空字段会让 App 少一栏、下游章节缺链字段。这种段落说明模板
    本来就不该要这个字段,编号返回给报告单独标出。
    """
    result = copy.deepcopy(outputs)
    kept: set[int] = set()
    by_field: dict[tuple[str, FieldPath], list[Sentence]] = {}
    for s in sentences:
        by_field.setdefault((s.module, s.path), []).append(s)
    for (module, path), group in by_field.items():
        if not any(s.id in changes for s in group):
            continue
        parts: list[str] = []
        for s in group:
            new = changes.get(s.id, s.text)
            if new and s.id in changes:
                new += s.text[len(s.text.rstrip()):]  # 保留原句后面的换行
            parts.append(new)
        text = "".join(parts).strip()
        if not text:
            text = group[0].text.strip()
            kept.add(group[0].id)
        _set_at(result[module], path, text)
    return result, kept


def added_facts(original: str, new: str) -> list[str]:
    """改写后多出来的命理词与阿拉伯数字;非空就不采用这次改写。拦不住「会」改成「不会」这类反转。"""
    terms = [t for t in sorted(_GUARDED_TERMS) if t in new and t not in original]
    numbers = set(re.findall(r"\d+", new)) - set(re.findall(r"\d+", original))
    return terms + sorted(numbers)


# ---------- 小白与编辑 ----------


def _heading(output: dict[str, Any], path: FieldPath) -> str:
    """路径 → 小标题;列表条目有名字就带上名字,没有就编号(「天赋能力 1 埋头钻研 · 平时的样子」)。"""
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


def numbered_text(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                  prefix: str = "") -> str:
    """带小标题的逐句编号正文(给模型看,也给人划线用)。"""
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
        lines.append(f"{prefix}{s.id}. {s.text.strip()}")
    return "\n".join(lines).strip()


def _items(response: str, key: str, valid: set[int]) -> dict[int, dict[str, Any]]:
    """取出 {key: [{id, …}]} 并核对编号;结构不对一律 ValueError,不当成「没挑出问题」。
    同一个编号出现两次只记第一次。"""
    items = parse_llm_json(response).get(key)
    if not isinstance(items, list):
        raise ValueError(f"输出缺 {key} 列表(得到 {type(items).__name__})")
    result: dict[int, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"条目不是对象: {item!r}")
        raw_id = item.get("id")
        if isinstance(raw_id, str) and raw_id.strip().isdecimal():
            raw_id = int(raw_id)
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id not in valid:
            raise ValueError(f"编号不存在: {item!r}")
        result.setdefault(raw_id, item)
    return dict(sorted(result.items()))


def parse_flags(response: str, sentences: Sequence[Sentence], types: tuple[str, ...],
                *, need_question: bool = False) -> list[Flag]:
    flags: list[Flag] = []
    for sid, item in _items(response, "flags", {s.id for s in sentences}).items():
        kind, question = item.get("type"), item.get("question", "")
        if kind not in types:
            raise ValueError(f"类型不在 {types}: {item!r}")
        if need_question and not (isinstance(question, str) and question.strip()):
            raise ValueError(f"小白没写想问的话: {item!r}")
        flags.append(Flag(sid, kind, question.strip() if need_question else ""))
    return flags


def parse_edits(response: str, sentences: Sequence[Sentence],
                flags: Sequence[Flag]) -> tuple[dict[int, str], dict[int, str]]:
    """→ (采用的改动, 没采用的改动及原因);没给改法的句子保留原句并记进原因。"""
    wanted = {f.id for f in flags}
    items = _items(response, "edits", wanted)
    originals = {s.id: s.text for s in sentences}
    changes: dict[int, str] = {}
    rejected = {sid: "编辑没给改法,保留原句" for sid in sorted(wanted - set(items))}
    for sid, item in items.items():
        text = item.get("text")
        if not isinstance(text, str):
            raise ValueError(f"改法不是文字: {item!r}")
        if added := added_facts(originals[sid], text):
            rejected[sid] = f"多出了原句没有的 {'、'.join(added)},保留原句:{text.strip()}"
        else:
            changes[sid] = text.strip()
    return changes, rejected


async def _call(client: Any, prompt: str) -> str:
    """一次全新的调用:只给成品文字,不给命盘和写作 prompt。瞬断重试口径同 runner。"""
    for attempt in range(3):
        try:
            return await client.interpret(prompt, temperature=TEMPERATURE)
        except AIProviderError as e:
            if e.reason not in ("timeout", "network") or attempt == 2:
                raise
            await asyncio.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")  # pragma: no cover


async def ask_reader(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                     client: Any) -> Review:
    prompt = READER_PROMPT.format(text=numbered_text(outputs, sentences))
    flags = parse_flags(await _call(client, prompt), sentences, READER_TYPES, need_question=True)
    return Review(flags, {f.id: "" for f in flags}, {})


async def ask_editor(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                     client: Any) -> Review:
    text = numbered_text(outputs, sentences)
    flags = parse_flags(
        await _call(client, EDITOR_DETECT_PROMPT.format(text=text)), sentences, EDITOR_TYPES)
    if not flags:
        return Review([], {}, {})
    targets = "\n".join(f"{f.id}（{f.type}）" for f in flags)
    response = await _call(client, EDITOR_REWRITE_PROMPT.format(text=text, targets=targets))
    return Review(flags, *parse_edits(response, sentences, flags))


METHODS = {"小白删句": ask_reader, "编辑改句": ask_editor}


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

# 数得准的四样 AI 腔,不调 AI,四个版本直接比;其余毛病靠人工划线判断
TELLS: dict[str, re.Pattern[str]] = {
    "破折号": re.compile(r"——"),
    "「」标签": re.compile(r"「[^」]{2,12}」"),
    "工程腔": re.compile(
        r"通道|输出|闭环|损耗|杠杆|循环|机制|收口|外化|复利|对冲|底盘|窗口|路径|载体|变现|可见度"),
    "不是…而是": re.compile(r"不是[^。；！？]{1,30}(?:而是|，是)|不仅[^。；]{1,30}(?:更|还|也)|而不是"),
}


def tell_rates(versions: Sequence[dict[str, dict[str, Any]]]) -> dict[str, float]:
    """几盘合计,每千字命中几次。"""
    text = "\n".join(t for v in versions for m in MODULES for _, t in iter_fields(v[m]))
    chars = sum(body_chars(v) for v in versions)
    return {name: round(len(p.findall(text)) * 1000 / chars, 1) for name, p in TELLS.items()}


def render_tells(versions: dict[str, list[dict[str, dict[str, Any]]]]) -> str:
    lines = ["每千字命中次数(机器数的,越低越好;只说明这四样多不多,不代表整体好坏):", "",
             f"| 版本 | 平均字数 | {' | '.join(TELLS)} |", "|---" * (len(TELLS) + 2) + "|"]
    for name, outputs in versions.items():
        average = sum(body_chars(o) for o in outputs) // len(outputs)
        rates = " | ".join(str(r) for r in tell_rates(outputs).values())
        lines.append(f"| {name} | {average} | {rates} |")
    return "\n".join(lines)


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


def render_review(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                  method: str, review: Review, kept: set[int]) -> str:
    by_id = {s.id: s for s in sentences}
    lines = [f"### {method}(共 {len(sentences)} 句,挑出 {len(review.flags)} 句)", ""]
    for f in review.flags:
        s = by_id[f.id]
        if f.id in kept:
            result = "整段都该删,留了这一句"
        elif f.id in review.rejected:
            result = f"没改:{review.rejected[f.id]}"
        else:
            result = review.changes[f.id] or "删掉"
        lines += [f"- {f.id}. **{f.type}** {MODULE_TITLES[s.module]} · "
                  f"{_heading(outputs[s.module], s.path)}",
                  f"  - 原句：{s.text.strip()}", f"  - 改成：{result}"]
        if f.note:
            lines.append(f"  - 小白问：{f.note}")
    return "\n".join([*lines, ""])


async def _review_case(outputs: dict[str, dict[str, Any]], sentences: Sequence[Sentence],
                       client: Any) -> dict[str, Review]:
    reviews = await asyncio.gather(*(ask(outputs, sentences, client) for ask in METHODS.values()))
    return dict(zip(METHODS, reviews))


async def run(old_id: str, new_id: str, *, runs_dir: Path, client: Any,
              seed: int | None = None) -> dict[str, Any]:
    """读两次 run → 两种做法各处理一遍新版 → 写四份产物,返回 {out_dir, cases, skipped, …}。"""
    old_meta, new_meta = read_meta(old_id, runs_dir), read_meta(new_id, runs_dir)
    check_runs(old_meta, new_meta)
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
        *(_review_case(pairs[c][1], numbered[c], client) for c in pairs), return_exceptions=True)

    seed = seed if seed is not None else random.SystemRandom().getrandbits(32)
    rng = random.Random(seed)
    mark = ["# 第一步:划出有 AI 味的句子", "",
            "凭感觉划,把 [ ] 改成 [x]。先划完再看 blind.md,至少划一张盘;一句都没划的盘不计分。", ""]
    blind = ["# 第二步:盲读", "",
             "每盘三份,内容来自同一张命盘。在「我的选择」后写最像人写的那份(甲 / 乙 / 丙 / 都不行)。",
             "有两份一模一样也正常(没挑出问题)。全部读完再打开 key.json 和 edits.md。", ""]
    report = ["# 两种做法各改了什么", ""]
    cases: dict[str, Any] = {}
    by_version: dict[str, list[dict[str, dict[str, Any]]]] = {}
    for case_id, answer in zip(pairs, answers):
        if isinstance(answer, BaseException):
            if not isinstance(answer, (AIProviderError, ValueError)):
                raise answer
            skipped[case_id] = f"挑句或改句失败: {type(answer).__name__}: {answer}"
            continue
        old, new = pairs[case_id]
        sentences = numbered[case_id]
        versions = {"新版": new}
        report += [f"## {case_id}", ""]
        for method, review in answer.items():
            versions[method], kept = apply_changes(new, sentences, review.changes)
            report.append(render_review(new, sentences, method, review, kept))
        for name, output in {"旧版": old, **versions}.items():
            by_version.setdefault(name, []).append(output)
        order = list(versions)
        rng.shuffle(order)
        blind += [f"## {case_id}", ""]
        for side, version in zip(SIDES, order):
            blind += [f"### {side}", "", render_body(versions[version]), ""]
        blind += ["我的选择:", "", "### 旧版(不参加盲选,长度一看就知道)", "", render_body(old), "",
                  "你选的那份比旧版好吗:", "", "---", ""]
        mark += [f"## {case_id}", "", numbered_text(new, sentences, prefix="- [ ] "), ""]
        cases[case_id] = {
            "order": dict(zip(SIDES, order)),
            "chars": {k: body_chars(v) for k, v in {"旧版": old, **versions}.items()},
            "sentences": len(sentences),
            "flagged": {m: [f.id for f in r.flags] for m, r in answer.items()}}

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out_dir = runs_dir / f"blind-{stamp}"
    out_dir.mkdir(parents=True)
    if by_version:
        report.insert(1, "\n" + render_tells(by_version) + "\n")
    for name, lines in (("mark.md", mark), ("blind.md", blind), ("edits.md", report)):
        (out_dir / name).write_text("\n".join(lines), encoding="utf-8")
    writer_model = new_meta["identity"]["model"]
    (out_dir / "key.json").write_text(json.dumps(
        {"seed": seed, "old_run": old_id, "new_run": new_id, "writer_model": writer_model,
         "checker_model": client.model, "cases": cases, "skipped": skipped},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return {"out_dir": out_dir, "cases": cases, "skipped": skipped,
            "same_model": client.model == writer_model}


# ---------- 人工划线对照 ----------


def read_marks(text: str) -> dict[str, tuple[set[int], int]]:
    """mark.md → {盘: (划中的编号, 总句数)}。"""
    marks: dict[str, tuple[set[int], int]] = {}
    case_id = ""
    for line in text.splitlines():
        if line.startswith("## "):
            case_id = line[3:].strip()
            marks[case_id] = (set(), 0)
        elif m := re.match(r"- \[(.*?)\] (\d+)\. ", line):
            chosen, total = marks[case_id]
            if m[1].strip():
                chosen.add(int(m[2]))
            marks[case_id] = (chosen, total + 1)
    return marks


def score(blind_dir: Path) -> str:
    """两种做法挑的句子 vs 人划的句子。划过线的盘合并计算。"""
    key = json.loads((blind_dir / "key.json").read_text(encoding="utf-8"))
    marks = read_marks((blind_dir / "mark.md").read_text(encoding="utf-8"))
    for case_id, case in key["cases"].items():
        if marks.get(case_id, (set(), 0))[1] != case["sentences"]:
            raise ValueError(f"mark.md 里 {case_id} 的句数和 key.json 对不上,只改 [ ],别增删句子")
    scored = [c for c in key["cases"] if marks[c][0]]
    if not scored:
        raise ValueError("mark.md 里还没有划任何句子(把 [ ] 改成 [x])")
    human = sum(len(marks[c][0]) for c in scored)
    total = sum(key["cases"][c]["sentences"] for c in scored)
    lines = [f"划了 {len(scored)} 张盘:{total} 句里你划了 {human} 句。随便挑,命中率也有 {human / total:.0%}。",
             "", "| 做法 | 挑了几句 | 命中率(挑的里面你也划了) | 找全率(你划的里面它挑到) |", "|---|---|---|---|"]
    for method in METHODS:
        picked = sum(len(key["cases"][c]["flagged"][method]) for c in scored)
        hit = sum(len(marks[c][0] & set(key["cases"][c]["flagged"][method])) for c in scored)
        precision = f"{hit / picked:.0%}" if picked else "—"
        lines.append(f"| {method} | {picked} | {precision} | {hit / human:.0%} |")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="evalkit.naive_reader", description="两种挑句改句的做法 + 盲读表 + 人工划线对照")
    parser.add_argument("runs", nargs="*", metavar="RUN", help="旧版 run 新版 run(目录名)")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    parser.add_argument("--score", type=Path, metavar="DIR", help="划完 mark.md 后对这个盲读目录算分")
    args = parser.parse_args(argv)
    if len(args.runs) != (0 if args.score else 2):
        parser.error("给两个 run(旧版 新版),或者只给 --score 目录")
    try:
        if args.score:
            print(score(args.score))
            return 0
        summary = asyncio.run(run(*args.runs, runs_dir=args.runs_dir, client=create_judge_client()))
    except (OSError, RuntimeError, ValueError) as e:
        print(f"ERROR: {e}")
        return 2
    for case_id, reason in summary["skipped"].items():
        print(f"⚠️ 跳过 {case_id}: {reason}")
    if summary["same_model"]:
        print("⚠️ 挑句的和写命书的是同一个模型,容易放过自己写的毛病。"
              "在 .env 里设 JUDGE_PROVIDER / JUDGE_MODEL / JUDGE_API_KEY 换一家更可信")
    out_dir = summary["out_dir"]
    print(f"{len(summary['cases'])} 盘已就绪:{out_dir}")
    print("1. mark.md 划出有 AI 味的句子  2. blind.md 盲选  3. 再看 key.json 和 edits.md")
    print(f"划完线算分:./chapter_trial.sh --score {out_dir}")
    return 1 if summary["skipped"] or not summary["cases"] else 0


if __name__ == "__main__":
    sys.exit(main())
