"""去 AI 味风格采样的固定用例(plan:docs/去AI味-合盘与问事-plan.md S2)。

全部固定、匿名:合盘 6 对(取自 evalkit/cases.py 的普通盘,时辰已知)+ 问事 3 盘 × 4 问。
一轮 zh = 6 对 × 2 模块 + 3 × 4 = **24 次调用**;zh-hant / en 用例一一对应(同 case_id,
只换语言)。

FIXTURES_HASH 是对用例规格的规范化 JSON 求 sha256(对齐 cases.CASES_HASH 的做法):
用例任何变动 → hash 变,写进每次 run 的 meta.json,两次 run 的 meta 里可对照。
进 hash 的是所有会改变 prompt 的规格:配对 / 称呼 / 问事盘与问题 / target_date /
「今日解读」/ 排盘时区。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Sequence

from app.models.bazi import BaziCalculateRequest

from .cases import CASES
# 采样的语言集合 = 尺子的语言集合(单一来源;lint_text 对别的语言会直接拒绝)
from .checks.style import LANGUAGES

# ---------- 合盘:6 对,context 轮流 general / marriage / business ----------

# (A 盘在 cases.CASES 的下标, B 盘下标, context);全部取普通盘(时辰已知),
# 强弱 / 四季 / 性别搭配有意错开,婚姻语境的两对都是异性搭配
COMPAT_PAIRS: tuple[tuple[int, int, str], ...] = (
    (0, 7, "general"),      # 女弱·初春 × 男强·仲秋
    (2, 9, "marriage"),     # 男强·仲春 × 女弱·深秋
    (4, 13, "business"),    # 男强·初夏 × 女弱·仲冬
    (6, 12, "general"),     # 女强·仲夏 × 男弱·深冬
    (3, 10, "marriage"),    # 女中和·暮春 × 男弱·初秋
    (11, 1, "business"),    # 女强·仲冬 × 男弱·仲春
)

# B 方化名(与 COMPAT_PAIRS 同序):刻意选简繁同形的字,zh-hant 用例不必另起一套
NAME_B: tuple[str, ...] = ("阿青", "小林", "老周", "小棠", "阿哲", "小阮")

# A 方称呼 = 用户自己:沿用 iOS 的 L10n 键 hepan.names.self(en 小写 you,prompt 必须小写)
NAME_A: dict[str, str] = {"zh": "你", "zh-hant": "你", "en": "you"}

# ---------- 问事:3 盘 × 4 问,单轮、无上文、固定 target_date ----------

ASK_CHARTS: tuple[int, ...] = (2, 9, 11)     # 男强·仲春 / 女弱·深秋 / 女强·仲冬
ASK_TARGET_DATE = date(2026, 12, 21)

ASK_QUESTIONS: dict[str, tuple[str, ...]] = {
    "zh": (
        "今天适合跟老板提加薪吗？",
        "今晚要不要主动联系他？",
        "下午签合同合适吗？",
        "今天心情很差，怎么调？",
    ),
    "zh-hant": (
        "今天適合跟老闆提加薪嗎？",
        "今晚要不要主動聯絡他？",
        "下午簽合約合適嗎？",
        "今天心情很差，怎麼調？",
    ),
    "en": (
        "Is today a good day to ask my boss for a raise?",
        "Should I reach out to him tonight?",
        "Is this afternoon a good time to sign the contract?",
        "I'm feeling low today, how can I turn it around?",
    ),
}

# 「今日解读」固定文本,**按盘给**(键 = ASK_CHARTS 的盘下标,值 = 三语)。目的:隔离问事本身的
# 文风——线上这里回传的是当日 AI 解读(随模型 / 模板 / 盘变化),不固定的话问事回答会跟着它的
# 措辞走,量出来的就不是 daily_ask 模板的效果。只写盘面倾向的陈述句:不含建议句 / 金句,**祈使句
# 也不行**(「一件件做完」这种是在给模型示范「建议句」),也不带对仗(S-PAR 对问事同样计,
# 「精力偏稳，午前最顺」这种 4+4 就是它的判据)。tests/test_evalkit_style_sample.py 里
# test_ask_interpretation_is_plain_descriptive_text 逐句扫尺子的 S-ADV 词表(比 S-ADV 指标本身严
# ——指标只看段末句)并用问事口径量 S-PAR / S-PUNCH,锁住三段都 0 命中;**不带建议标记的祈使句
# 机器认不出**(变异验证过),改文案时人读一遍。
#
# 每段开头的十神**必须**等于 daily_context 对 ASK_TARGET_DATE 算出的 day_relation(同盘的
# prompt 里就有「流日对日主关系:{day_relation}」这一行,prompt 还规定解读里的盘面判断不得推翻):
# 2026-12-21 三盘实测是 正财 / 正财 / 七杀。此前这里写死「比肩当值」,与 prompt 里的流日关系
# 自相矛盾,模型两头都引用(「正财……只是比肩当值」)——test_ask_interpretation_matches_day_relation
# 锁定,换日期 / 换盘 / 改文案任一处都会红;那时按新算出的 day_relation 重写这几段,别改测试。
ASK_INTERPRETATION: dict[int, dict[str, str]] = {
    2: {
        "zh": "正财当值。工作上以务实的事务为主；关系上界限分明，对错看得淡；"
              "精力偏稳，上午比下午顺。",
        "zh-hant": "正財當值。工作上以務實的事務為主；關係上界限分明，對錯看得淡；"
                   "精力偏穩，上午比下午順。",
        "en": "Direct Wealth leads today. Work centers on practical matters; "
              "boundaries stay clear in relationships, and who is right matters less; "
              "energy is steady and best before noon.",
    },
    9: {
        "zh": "正财当值。工作上以务实的事务为主；关系上界限分明，对错看得淡；"
              "精力偏稳，上午比下午顺。",
        "zh-hant": "正財當值。工作上以務實的事務為主；關係上界限分明，對錯看得淡；"
                   "精力偏穩，上午比下午順。",
        "en": "Direct Wealth leads today. Work centers on practical matters; "
              "boundaries stay clear in relationships, and who is right matters less; "
              "energy is steady and best before noon.",
    },
    11: {
        "zh": "七杀当值。工作上事情多、压力偏重，节奏比平时紧；关系上界限分明，对错看得淡；"
              "精力偏稳，上午比下午顺。",
        "zh-hant": "七殺當值。工作上事情多、壓力偏重，節奏比平時緊；關係上界限分明，對錯看得淡；"
                   "精力偏穩，上午比下午順。",
        "en": "Seven Killings leads today. Work brings more tasks and heavier pressure than usual; "
              "boundaries stay clear in relationships, and who is right matters less; "
              "energy is steady and best before noon.",
    },
}


@dataclass(frozen=True)
class SampleCase:
    """一条采样用例 = 一次生成(case_id 在三语间一一对应,只换 language)。"""

    case_id: str             # compat_free_01..06 / compat_paid_01..06 / ask_01..12
    module: str              # compatibility_free / compatibility_paid / daily_ask
    language: str
    label: str               # 人读标签(盲评表用;不含模板版本 / 模型信息)
    pair: tuple[int, int] | None = None     # 合盘:两盘在 cases.CASES 的下标
    context: str | None = None             # 合盘语境
    name_b: str | None = None              # 合盘 B 方化名
    chart: int | None = None               # 问事:盘在 cases.CASES 的下标
    question: str | None = None            # 问事:本轮提问


# ---------- 用例 hash ----------

# 排盘时区:cases.py 的 20 盘匿名化后只保留 +08:00 偏移、无出生地,取偏移一致的真实时区
# (evalkit.runner 同款);它参与排盘 → 进 prompt,所以也在 _SPEC 里
BIRTH_TIMEZONE = "Asia/Shanghai"

_SPEC: dict[str, Any] = {
    "compat_pairs": [list(p) for p in COMPAT_PAIRS],
    "name_a": NAME_A,
    "name_b": list(NAME_B),
    "ask_charts": list(ASK_CHARTS),
    "ask_target_date": ASK_TARGET_DATE.isoformat(),
    "ask_questions": {k: list(v) for k, v in ASK_QUESTIONS.items()},
    "ask_interpretation": {str(chart): texts for chart, texts in ASK_INTERPRETATION.items()},
    "birth_timezone": BIRTH_TIMEZONE,
}


def _fixtures_hash() -> str:
    canonical = json.dumps(_SPEC, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


FIXTURES_HASH: str = _fixtures_hash()


# ---------- 构造 ----------

def birth_request(case_index: int) -> BaziCalculateRequest:
    """cases.CASES 的普通盘 → 排盘请求(裸钟面 + BIRTH_TIMEZONE;首次排盘不带偏移)。

    非普通盘(专旺 / 从格)显式拒绝——本采样只要时辰已知的普通盘。
    """
    case = CASES[case_index]
    if case["category"] != "normal":
        raise ValueError(f"cases.CASES[{case_index}] 不是普通盘(category={case['category']})")
    birth = datetime.fromisoformat(case["birth_datetime"]).replace(tzinfo=None)
    return BaziCalculateRequest(
        birth_datetime=birth, timezone=BIRTH_TIMEZONE, gender=case["gender"],
        longitude=case["longitude"], zi_hour_rule=case["zi_hour_rule"])


def build_cases(languages: Sequence[str]) -> list[SampleCase]:
    """按语言展开全部用例(顺序固定:每种语言先合盘免费 6、合盘付费 6,再问事 12)。"""
    unknown = [lang for lang in languages if lang not in LANGUAGES]
    if unknown:
        raise ValueError(f"--languages 含非法值:{unknown}(合法值:{list(LANGUAGES)})")
    cases: list[SampleCase] = []
    for language in languages:
        for i, (a, b, context) in enumerate(COMPAT_PAIRS, start=1):
            for module, short, tier in (
                    ("compatibility_free", "free", "免费"),
                    ("compatibility_paid", "paid", "付费")):
                cases.append(SampleCase(
                    case_id=f"compat_{short}_{i:02d}", module=module, language=language,
                    label=f"合盘{tier} · 第 {i} 对 · {context}",
                    pair=(a, b), context=context, name_b=NAME_B[i - 1]))
        n = 0
        for chart_no, chart in enumerate(ASK_CHARTS, start=1):
            for question in ASK_QUESTIONS[language]:
                n += 1
                cases.append(SampleCase(
                    case_id=f"ask_{n:02d}", module="daily_ask", language=language,
                    label=f"问事 · 第 {chart_no} 盘 · {question}", chart=chart, question=question))
    return cases


# ---------- 检测器固定样本(--dry-run 的 lint 演示;与 test_evalkit_style.py 共用)----------
# 样本原在 test_evalkit_style.py 里,S2 抽到这里做单一来源;来源说明照搬,文本别改——
# SCREENSHOT 是 plan §1 的正样本,「一字不改」是单测断言成立的前提。

# 用户截图原文(合盘免费版第一章四段),plan §1 正样本,一字不改
SCREENSHOT = (
    "第一章 基础相处模式\n"
    "\n"
    "你丁火旺，表达直接、热度高，想到就说；data啊庚金弱，话到嘴边先掂量。"
    "你越追问，她越容易缩回去。留半天缓冲，她的真实意思才出得来。\n"
    "\n"
    "小事你凭直觉拍板，快进快出；data啊要攒够信息才动，定下就不轻易改。"
    "硬催她，庚金的倔劲容易顶回来。大事留一两天再定，比当面争效率高。\n"
    "\n"
    "你火旺，情绪来得快、去得快；她身弱，耗久了才缓得过来。"
    "你冲劲足时多推进，她想安静时别硬拉着同步。错峰用劲，两人都省力。\n"
    "\n"
    "丁克庚，你在互动里天然占主动位，她多半默认配合。她盘中卯辰相害，有意见容易闷着不说。"
)

# 同一段截图的繁体转写(手写,按 zh-hant 词表的用字);zh 与 zh-hant 尺子须量出同样的数
SCREENSHOT_ZH_HANT = (
    "第一章 基礎相處模式\n"
    "\n"
    "你丁火旺，表達直接、熱度高，想到就說；data啊庚金弱，話到嘴邊先掂量。"
    "你越追問，她越容易縮回去。留半天緩衝，她的真實意思才出得來。\n"
    "\n"
    "小事你憑直覺拍板，快進快出；data啊要攢夠資訊才動，定下就不輕易改。"
    "硬催她，庚金的倔勁容易頂回來。大事留一兩天再定，比當面爭效率高。\n"
    "\n"
    "你火旺，情緒來得快、去得快；她身弱，耗久了才緩得過來。"
    "你衝勁足時多推進，她想安靜時別硬拉著同步。錯峰用勁，兩人都省力。\n"
    "\n"
    "丁剋庚，你在互動裡天然佔主動位，她多半默認配合。她盤中卯辰相害，有意見容易悶著不說。"
)

# 用户认可方向的参考稿(plan §1,AI 味较轻;不是模板示例,D8)
REFERENCE = (
    '你们在沟通上很容易形成"一个追、一个退"的循环。丁火旺的人想到就会说，'
    "没说完也想先倒出来；庚金弱的一方习惯把话留在心里过一遍，越是被追问，"
    "越容易直接闭嘴。真想听到她的真实想法，往往是在对话暂停半天之后。"
)

# 负样本:不含任何标记的平实叙述
PLAIN = (
    "两个人平时各忙各的，周末才会一起吃饭。她习惯先把话说完，再听他的意见。"
    "遇到分歧的时候，他们会分开冷静一会儿，等情绪过去再继续谈。"
)
# en 演示样本:只给 --dry-run 的 lint 演示用(对称开头 / 段尾建议 / 收尾金句各中一处),
# en 判据本身的单测样本在 test_evalkit_style.py
EN_SAMPLE = (
    "Chapter 1 Basic Interaction Pattern\n\n"
    "You speak first; Xiao Li holds back. That is the loop.\n\n"
    "Try giving her space.\n"
)


@dataclass(frozen=True)
class LintSample:
    name: str
    language: str
    module: str
    names: tuple[str, ...]
    text: str


LINT_SAMPLES: tuple[LintSample, ...] = (
    LintSample("截图原文(用户提供的合盘免费第一章)", "zh", "compatibility_free",
               ("你", "data啊"), SCREENSHOT),
    LintSample("参考稿(用户认可方向)", "zh", "compatibility_free", ("你", "data啊"), REFERENCE),
    LintSample("截图繁体转写", "zh-hant", "compatibility_free", ("你", "data啊"),
               SCREENSHOT_ZH_HANT),
    LintSample("平实叙述(负样本)", "zh", "daily_ask", (), PLAIN),
    LintSample("en 样本", "en", "compatibility_free", ("you", "Xiao Li"), EN_SAMPLE),
)
