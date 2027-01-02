"""禁词守卫(Python 版,与客户端 ForbiddenWords 同步)。

设计理由(D10):**不做文本替换**,替换会掩盖 AI 故障,违反"错误显式传播"。
命中即拦截 + 日志 + 错误态,不返回文本。

与客户端 `ios/.../Services/CompatibilityOrchestrator.swift:ForbiddenWords` 保持词表同步。
演化时两边一起改(词表 / 扫描逻辑)。

US-COMP-04 验收标准 4:后端拦截"百分百/一定"等绝对化用语。
客户端保留二次扫描作防御性兜底,但后端是最终防线(客户端可被绕过)。
"""

from __future__ import annotations

import logging
import re

from ..errors import InterpretationForbiddenError

logger = logging.getLogger(__name__)

# 禁词清单:绝对结论类。LLM 必须用"倾向 / 较易 / 较难"等模糊叙事。
# 与客户端 ForbiddenWords.absoluteConclusions 保持一致。
# T9(2026-11-22 竞品差评对照):补繁体形(zh-Hant 输出的「一定會/絕對」等
# 此前不拦截)。review 发现任务书「其余词简繁同形」前提对 必破财 不成立
# (繁体作「必破財」),按任务意图一并补列(缓存全量扫描 0 命中,零翻转风险);
# 「註定」(台湾偶见异写,LLM 跟随概率低)未列,留拍板。
ABSOLUTE_CONCLUSIONS: list[str] = [
    "必成", "必分", "必破财", "必定", "一定会", "一定不会",
    "必然", "绝对", "百分之百", "铁定", "注定",
    "一定會", "一定不會", "鐵定", "絕對", "必破財", "註定",
]

# 否定写法不算绝对结论(2027-01-02)。此前只看字连没连在一起:「未必分歧」命中
# 「必分」、「不一定会」命中「一定会」,说的明明是「不一定」,整篇却被拦掉。现在
# 紧挨着禁词前面是下列否定词时不算命中;同一个词在别处不带否定地出现照样拦。
# 与客户端 ForbiddenWords.negators 保持一致。
NEGATORS: tuple[str, ...] = (
    "不", "未", "未必", "没", "没有", "无", "沒", "沒有", "無",
    "不是", "并非", "並非", "绝非", "絕非",
    "不代表", "不意味着", "不意味著", "不等于", "不等於", "不见得", "不見得",
)
# 「要不一定会吵」是「否则一定会」,不是否定
_NOT_A_NEGATION = "要不"
# 这几个词否定写法也不放行:宿命腔本身就要拦(「你们不是注定在一起的人」)
NEVER_EXEMPT: frozenset[str] = frozenset({"注定", "註定", "destined to"})

# D2(2026-11-22 拍板「上,先测误杀率」):英文绝对结论短语,整词匹配
# (大小写不敏感,空格弹性 \s+)——中文式子串匹配对英文会误杀("will" 命中
# "willing")。误杀率已实测:evalkit en 全量输出 + 本地缓存 0 命中 0 误杀。
# 与客户端 ForbiddenWords.absoluteEnglishPhrases 保持一致。
ABSOLUTE_ENGLISH_PHRASES: list[str] = [
    "destined to", "doomed", "guaranteed to", "will definitely",
    "will certainly", "without a doubt", "100%",
]

# 英文短语预编译正则(模块级一次编译;词边界防误杀;空格弹性 \s+;分词
# re.escape——未来短语含正则元字符也不会改变语义,转义后恒可编译;
# 镜像 iOS 侧 escapedPattern(for:) 的逐词转义)。纯符号项("100%")
# 无词边界语义,单独走字面子串。
_EN_PHRASE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        p_,
        re.compile(
            r"\b" + r"\s+".join(re.escape(chunk) for chunk in p_.split(" ")) + r"\b",
            re.IGNORECASE,
        ),
    )
    for p_ in ABSOLUTE_ENGLISH_PHRASES if any(c.isalpha() for c in p_)
]
_EN_SUBSTRING_PHRASES: list[str] = [
    p_ for p_ in ABSOLUTE_ENGLISH_PHRASES if not any(c.isalpha() for c in p_)
]
# 英文同理:not / never / cannot / n't / nothing is … 紧挨着短语(中间最多两个副词
# 或 be / a)不算命中。隔着逗号或别的词不算,「or not you will definitely」照拦。
_EN_NEGATION = re.compile(
    r"(?:(?:\b(?:not|never|cannot)|n['’]t)"
    r"|\b(?:nothing|nobody|none\s+of\s+(?:this|that|it|these)|no\s+[a-z]+)"
    r"(?:\s+(?:here|there))?\s+(?:is|are|was|were))"
    r"(?:\s+(?:necessarily|actually|really|automatically|always|be|a)){0,2}\s+$",
    re.IGNORECASE,
)


def _negated_chinese(before: str) -> bool:
    return before.endswith(NEGATORS) and not before.endswith(_NOT_A_NEGATION)


def _negated_english(before: str) -> bool:
    return _EN_NEGATION.search(before) is not None


def _occurs_unnegated(text: str, word: str, *negations) -> bool:
    """word 在 text 里是否至少有一处不带否定(NEVER_EXEMPT 的词出现即算)。"""
    start = text.find(word)
    while start != -1:
        if word in NEVER_EXEMPT or not any(f(text[:start]) for f in negations):
            return True
        start = text.find(word, start + 1)
    return False


def scan(text: str) -> list[str]:
    """扫描文本,返回所有命中禁词(去重保序)。

    空列表 = 通过;非空 = 拦截。

    与客户端 ForbiddenWords.scan 逻辑一致:中文词子串匹配,英文短语(D2)整词
    正则匹配(词边界防误杀);两者都放过紧挨着否定词的那一处(见 NEGATORS)。
    """
    hits: list[str] = []
    for word in ABSOLUTE_CONCLUSIONS:
        if word not in hits and _occurs_unnegated(text, word, _negated_chinese):
            hits.append(word)
    # 英文短语:整词匹配(词边界防误杀,"willing" 不命中任何词表项);
    # 纯符号项("100%")无词边界语义,子串匹配。命中返回原词表串。
    for phrase, pattern in _EN_PHRASE_PATTERNS:
        if phrase not in hits and any(
            phrase in NEVER_EXEMPT or not _negated_english(text[:m.start()])
            for m in pattern.finditer(text)
        ):
            hits.append(phrase)
    for phrase in _EN_SUBSTRING_PHRASES:
        # "100%" 中英文里都会出现,两套否定词都认
        if phrase not in hits and _occurs_unnegated(
                text, phrase, _negated_chinese, _negated_english):
            hits.append(phrase)
    return hits


def validate_interpretation(
    text: str,
    *,
    request_id: str | None = None,
    content_hash: str | None = None,
    log_ctx: dict | None = None,
) -> None:
    """扫描文本,命中禁词则 raise InterpretationForbiddenError。

    纯逻辑(只读 text + 写日志 + raise),无 HTTP/缓存副作用。
    用于 interpret.py 两处禁词检查(缓存命中后 + provider 返回后)。

    可独立单元测试:``validate_interpretation("注定分手")`` → assert raises。
    """
    hits = scan(text)
    if hits:
        if log_ctx:
            logger.warning("forbidden_words.validate hits=%s %s", hits, log_ctx)
        raise InterpretationForbiddenError(
            f"AI 解读包含禁词,已拦截(命中: {', '.join(hits)})",
            request_id=request_id,
            content_hash=content_hash,
        )
