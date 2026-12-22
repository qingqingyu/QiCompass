"""去 AI 味风格检测(信号,不是门禁)。

docs/去AI味-合盘与问事-plan.md S1 的「尺子」:量一段合盘 / 问事生成文本里的 AI 味。
只给数字和命中片段供人判断——**不进生产路径、不拒绝任何线上输出、不设硬阈值**
(plan D4);最终验收是用户盲评(S7)。它存在的意义是让「改后 vs 基线」有可比较的
相对变化,并让「躲词表但换一种 AI 腔」在数字上不至于完全隐形。

输入形态(D6 输出格式不变):
- 合盘(compatibility_free / compatibility_paid):整段生成文本,按「第X章」/「Chapter N」
  标题行切章(镜像 iOS CompatibilityChapterText.parse:空行分段、段内单换行保留、
  容忍 ``**`` 包裹与冒号、跨过标题行里的连续空格),章内按空行切段
- 问事(daily_ask):answer 字段文本,按 ``\\n`` 切段

判据分两类:
- 词表类(S-ADV / S-PAR / S-MET / S-CLI / S-NOT / S-LEAD):正则都在同目录
  style_words.tsv(三列 language / category / pattern),改词表不动代码
- 结构类(S-SYM / S-CV / S-PUNCH / S-DASH):切分与判定写在本文件

相对 plan §S1 指标表的三处放宽(否则 plan 自带的截图单测断言过不了,或截图里肉眼可见的
毛病量不出来;均为「至少」口径之内的补条):
- S-ADV 建议标记补「留 + 数量词」(截图第 1 段收尾「留半天缓冲,她的真实意思才出得来」
  没有「再」)与裸「省力 / 管用」(第 3 段收尾「错峰用劲,两人都省力」没有「比」);
  「比…」一组除 plan 列的 管用 / 有效 / 省力 / 效率高 外还收 更稳 / 更好
- S-LEAD 术语补「五行 + 旺/强/弱」(「你火旺」)、「天干生克合冲天干」(「丁克庚」)与十神名
  (新模板要求十神也不放开头)
- S-SYM 首分句的主语前容许至多 3 字话题前缀(截图第 2 段「小事你凭直觉拍板，…；data啊…」
  不是以主语起头,却是最典型的那种对称段);plan 字面写的是「(你|她|他|names)…」

已知且有意接受的误报:「像」的非比喻用法(「像他这种情况」)计入 S-MET
(test_evalkit_style.py 有用例记录)。句界只认标点:英文缩写(e.g. / Mr.)后的半角句点
照切——合盘 / 问事的 en 正文不出现这类缩写,不为它维护缩写表。

与模板允许项的关系(2026-12-22 总 review 补):plan D3 允许合盘「整章至多一句提醒,只能放在
章末」——这一句正落在 S-ADV 量的位置(末段末句),短且不含盘面事实时还会被 S-PUNCH 计一次。
两项都按 plan §S1 的口径照常计数(基线 run 才可比),S-ADV 落在各章最后一段的命中片段尾部带
「 [章末]」标记:读报告时把带标记的看成模板允许的那一句,只数不带的。
"""
from __future__ import annotations

import re
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

LANGUAGES: tuple[str, ...] = ("zh", "zh-hant", "en")
MODULES: tuple[str, ...] = ("compatibility_free", "compatibility_paid", "daily_ask")
COMPAT_MODULES: tuple[str, ...] = ("compatibility_free", "compatibility_paid")

WORDS_PATH = Path(__file__).with_name("style_words.tsv")


# ---------- 指标定义 ----------

# unit:ratio = count ÷ denominator(段落 / 章节比例);per_1k = 每千字 / 每千词;
#       count = 次数;cv = 段长变异系数;per_100w = 每百词
@dataclass(frozen=True)
class MetricSpec:
    code: str
    name: str
    unit: str
    category: str | None = None   # 词表类别(None = 结构类)


METRIC_SPECS: tuple[MetricSpec, ...] = (
    MetricSpec("S-ADV", "段尾建议率", "ratio", category="adv"),
    MetricSpec("S-PAR", "对仗 / 排比", "per_1k", category="par"),
    MetricSpec("S-MET", "比喻", "per_1k", category="met"),
    MetricSpec("S-CLI", "套话词", "per_1k", category="cli"),
    MetricSpec("S-NOT", "「不是…而是…」", "count", category="not"),
    MetricSpec("S-SYM", "对称开头率", "ratio"),
    MetricSpec("S-LEAD", "术语开头率", "ratio", category="lead"),
    MetricSpec("S-CV", "段长变异系数", "cv"),
    MetricSpec("S-PUNCH", "收尾金句", "ratio"),
    MetricSpec("S-DASH", "破折号", "per_100w"),
)
# 词表类别 = METRIC_SPECS 里带 category 的那几项,单一来源(结构类 S-SYM / S-CV / S-PUNCH /
# S-DASH 不走词表);顺序即出现顺序 adv / par / met / cli / not / lead
CATEGORIES: tuple[str, ...] = tuple(dict.fromkeys(
    spec.category for spec in METRIC_SPECS if spec.category is not None))
# 各指标的 spec:code / name / unit 只在上面定义一次,构造 Metric 一律经 Metric.from_spec
(_SPEC_ADV, _SPEC_PAR, _SPEC_MET, _SPEC_CLI, _SPEC_NOT,
 _SPEC_SYM, _SPEC_LEAD, _SPEC_CV, _SPEC_PUNCH, _SPEC_DASH) = METRIC_SPECS

# 段首术语的探测窗:zh / zh-hant 看 6 字,en 看 8 词(plan §S1)
_LEAD_CHARS_ZH = 6
_LEAD_WORDS_EN = 8
# 收尾金句的长度上限(去首尾空白与收尾标点后):zh ≤14 字,en ≤10 词(plan §S1)
_PUNCH_CHARS_ZH = 14
_PUNCH_WORDS_EN = 10
# 命中片段最长保留字数(报告用,截断不改变计数)
_SNIPPET_MAX = 60
# S-ADV 命中片段尾部的「章末」标记:plan D3 允许合盘每章至多一句提醒放章末,它正落在 S-ADV
# 量的位置(末段末句);计数不变,只在片段上标出来(style_sample 聚合时剥掉它再按句子计次)
CHAPTER_CLOSING_TAG = " [章末]"
# 对称开头(S-SYM):zh 首分句主语前允许的话题前缀字数(「小事你凭直觉拍板」)、
# 第二分句主语前允许的字数(「；而她…」);en 两分句都须以称呼 / 代词起头。
# PREFIX 而非 LEAD——LEAD 在本文件专指 S-LEAD(术语开头)的探测窗
_SYM_PREFIX_A = 3
_SYM_PREFIX_B = 1


@dataclass(frozen=True)
class Metric:
    """一项指标的结果。applicable=False 表示该指标对此 module / language 不计
    (问事的 S-ADV、中文的 S-DASH),count / value 恒 0——报告照常列出,免得
    对比表里一列凭空消失。"""

    code: str
    name: str
    unit: str
    applicable: bool
    count: int
    value: float
    # 归一化分母(段落数 / 字数 / 章数);count / cv 指标恒 0。指标不适用时也保留其口径值
    # (问事 S-ADV = 段落数、中文 S-DASH = 词数),对比表里同一列的分母含义不随模块 / 语言变
    denominator: int = 0
    hits: tuple[str, ...] = ()    # 命中片段(供人工判断误报)

    @classmethod
    def from_spec(cls, spec: MetricSpec, *, applicable: bool, count: int,
                  value: float, denominator: int = 0,
                  hits: tuple[str, ...] = ()) -> Metric:
        """按 METRIC_SPECS 里的定义取 code / name / unit——各 _lint_* 不再手写这三样,
        免得改名时定义与产出漂移。"""
        return cls(spec.code, spec.name, spec.unit, applicable, count, value,
                   denominator, hits)

    def to_dict(self) -> dict:
        return {
            "code": self.code, "name": self.name, "unit": self.unit,
            "applicable": self.applicable, "count": self.count,
            "value": self.value, "denominator": self.denominator,
            "hits": list(self.hits),
        }


@dataclass(frozen=True)
class StyleReport:
    language: str
    module: str
    char_count: int        # 段落里非空白字符数(标题行不计)
    word_count: int        # 段落里的词数(en 的长度口径;标题行不计)
    paragraph_count: int
    chapter_count: int     # 合盘 = 有标题行的章数;问事 = 有正文则 1
    metrics: tuple[Metric, ...]   # 顺序同 METRIC_SPECS

    def metric(self, code: str) -> Metric:
        for m in self.metrics:
            if m.code == code:
                return m
        raise KeyError(f"未知指标:{code!r}(合法值:{[s.code for s in METRIC_SPECS]})")

    def to_dict(self) -> dict:
        return {
            "language": self.language, "module": self.module,
            "char_count": self.char_count, "word_count": self.word_count,
            "paragraph_count": self.paragraph_count, "chapter_count": self.chapter_count,
            "metrics": [m.to_dict() for m in self.metrics],
        }


# ---------- 词表 ----------

@dataclass(frozen=True)
class WordPattern:
    regex: re.Pattern[str]


def _parse_word_row(line: str, lineno: int, name: str) -> tuple[str, str, str]:
    """词表一行的三列校验 → (language, category, pattern)。

    恰好 3 列;language / category 合法;pattern 非空且首尾无空白——不替它 strip:有的正则
    有意以空格起头(匹配前导空格),而首尾空白多半是编辑器加的尾随空格,正则照常编译、
    却永远匹配不到,指标静默恒 0。"""
    cols = line.split("\t")
    if len(cols) != 3:
        raise ValueError(f"{name} 第 {lineno} 行须恰好 3 列(得到 {len(cols)})")
    language, category, pattern = cols
    if language not in LANGUAGES:
        raise ValueError(
            f"{name} 第 {lineno} 行 language={language!r} 非法(合法值:{list(LANGUAGES)})")
    if category not in CATEGORIES:
        raise ValueError(
            f"{name} 第 {lineno} 行 category={category!r} 非法(合法值:{list(CATEGORIES)})")
    if not pattern.strip():
        raise ValueError(f"{name} 第 {lineno} 行 pattern 为空")
    if pattern != pattern.strip():
        raise ValueError(
            f"{name} 第 {lineno} 行 pattern 首尾有空白:{pattern!r}(要匹配空格请写 \\x20)")
    return language, category, pattern


def _compile_word_pattern(pattern: str, language: str, lineno: int,
                          name: str) -> re.Pattern[str]:
    """编译一条词表正则;en 条目不区分大小写(正文句首大写的 Try / Don't 也要命中)。"""
    flags = re.IGNORECASE if language == "en" else 0
    try:
        return re.compile(pattern, flags)
    except re.error as e:
        raise ValueError(
            f"{name} 第 {lineno} 行正则无法编译:{pattern!r}({e})") from e


def load_word_table(path: Path = WORDS_PATH) -> dict[tuple[str, str], tuple[WordPattern, ...]]:
    """读词表 language\\tcategory\\tpattern → 已编译正则(import 期一次)。

    坏行显式 ValueError,不静默跳过——词表坏了比没有词表更糟(某个指标恒 0 会被
    当成「改好了」):
    - 行级校验见 _parse_word_row(3 列 / 合法 language 与 category / pattern 非空、首尾无空白)
    - 同一 language × category 下 pattern 不得重复(同一条命中两次 = 计数翻倍)
    - 每种 language × category 至少 1 条(三语尺子必须同宽)
    """
    if not path.exists():
        raise FileNotFoundError(f"风格词表缺失:{path}")
    table: dict[tuple[str, str], list[WordPattern]] = {}
    first_seen: dict[tuple[str, str, str], int] = {}   # (language, category, pattern) → 首次出现的行号
    for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        language, category, pattern = _parse_word_row(line, lineno, path.name)
        key = (language, category, pattern)
        if key in first_seen:
            raise ValueError(
                f"{path.name} 第 {lineno} 行与第 {first_seen[key]} 行重复"
                f"({language} / {category} / {pattern!r};同一命中会被计两次)")
        first_seen[key] = lineno
        table.setdefault((language, category), []).append(WordPattern(
            regex=_compile_word_pattern(pattern, language, lineno, path.name)))
    for language in LANGUAGES:
        for category in CATEGORIES:
            if not table.get((language, category)):
                raise ValueError(
                    f"{path.name} 缺 {language} / {category} 条目"
                    f"(三语尺子须同宽:该格为空会让指标恒 0)")
    return {key: tuple(items) for key, items in table.items()}


WORD_TABLE: dict[tuple[str, str], tuple[WordPattern, ...]] = load_word_table()


# ---------- 切分:章 / 段 / 句 ----------

_ZH_NUMERALS = "一二三四五六七八"
_TITLE_TRIM = " \t：:"        # zh 章名前的分隔(iOS 同款)
_EN_TITLE_TRIM = ".：:"          # en 序号 / 章名前的分隔(iOS 同款)
_BOLD = "**"


@dataclass(frozen=True)
class Chapter:
    title: str                      # 规范化标题行;引言区(首个标题行之前)为 ""
    paragraphs: tuple[str, ...]


def _swift_split(body: str, max_splits: int = 2) -> list[str]:
    """镜像 iOS 的 ``split(separator: " ", maxSplits: 2, omittingEmptySubsequences: true)``。

    连续空格只算一次分割(空片段丢弃),所以 ``Chapter  1  Title`` 仍是 3 段——
    Python 的 ``str.split(" ", 2)`` 会把第二个空格切成空串,解不出标题。分满 max_splits
    次后,余下原文整体作最后一段,只跳过眼前这一个空格。实测口径(swift 5,2026-12-21):
        "Chapter  1  Basic Pattern" → ["Chapter", "1", " Basic Pattern"]
        "Chapter 1 Basic Pattern "  → ["Chapter", "1", "Basic Pattern "]
    max_splits 须 ≥ 1(标题行解析只用 2)。
    """
    tokens = list(re.finditer(r"[^ ]+", body))
    if len(tokens) <= max_splits:
        return [m.group() for m in tokens]
    head = [m.group() for m in tokens[:max_splits]]
    rest_start = tokens[max_splits - 1].end() + 1   # 跳过恰好一个空格
    return head + [body[rest_start:]]


def parse_title_line(line: str) -> str | None:
    """标题行解析,镜像 iOS CompatibilityChapterText.parseTitleLine。

    zh「第X章 章名」(容错 :/:/无分隔)/ en "Chapter N Title"(N ∈ 1..8);容忍
    LLM 违约的 ``**`` 包裹、行首缩进与词间连续空格。非标题行 → None。
    """
    body = line.strip()
    if body.startswith(_BOLD):
        body = body[len(_BOLD):]
    if body.endswith(_BOLD):
        body = body[:-len(_BOLD)]
    body = body.strip()
    if (body.startswith("第") and len(body) >= 4
            and body[1] in _ZH_NUMERALS and body[2] == "章"):
        rest = body[3:].lstrip(_TITLE_TRIM)
        if rest:
            return f"第{body[1]}章 {rest}"
    parts = _swift_split(body, max_splits=2)
    if len(parts) == 3 and parts[0] == "Chapter":
        number = parts[1].strip(_EN_TITLE_TRIM)
        # 镜像 Swift Int(_:):只认 ASCII 数字、允许正负号。不用 isdigit() 预判——
        # 上标 / 圈号数字 isdigit() 为真但 int() 会抛,那就成了未捕获异常而不是「非标题行」
        if not number.isascii() or "_" in number:
            return None
        try:
            n = int(number)
        except ValueError:
            return None
        if not 1 <= n <= 8:
            return None
        # 章名只是标识、不进正文:去掉分隔符后再去首尾空白(iOS 那边会原样显示前导空格,
        # 这里不复制这个小毛病)
        rest = parts[2].strip(_EN_TITLE_TRIM).strip()
        if rest:
            return f"Chapter {n} {rest}"
    return None


def _flush_paragraph(current: list[str], sink: list[str]) -> None:
    if current:
        sink.append("\n".join(current).strip())
        current.clear()


def _split_newlines(text: str) -> list[str]:
    r"""按换行切行,口径对齐 iOS ``components(separatedBy: .newlines)``:除 ``\n`` /
    ``\r\n`` / ``\r`` 外,U+2028 / U+2029 / U+0085 / ``\v`` / ``\f`` 在 Swift 那边也是换行
    (实测 ``"第一章 A\u{2028}x"`` 会切出两行),用 ``str.splitlines`` 近似。"""
    return text.splitlines()


def split_chapters(text: str) -> list[Chapter]:
    """合盘整段文本 → 章节(空行分段,段内单换行保留——与 iOS 渲染口径一致)。

    首个标题行之前的正文归入 title="" 的引言区,同样按空行分段(iOS 把引言整块
    呈现,这里保留段界是为了段级指标不失真;v4 起模板要求首行即标题,引言通常为空);
    解析不到任何标题行时整篇就是一个引言区,不丢内容。
    """
    chapters: list[Chapter] = []
    title = ""
    paragraphs: list[str] = []
    current: list[str] = []
    for raw_line in _split_newlines(text):
        hit = parse_title_line(raw_line)
        if hit is not None:
            _flush_paragraph(current, paragraphs)
            if title or paragraphs:
                chapters.append(Chapter(title=title, paragraphs=tuple(paragraphs)))
            paragraphs, title = [], hit
            continue
        if not raw_line.strip():
            _flush_paragraph(current, paragraphs)
        else:
            current.append(raw_line)
    _flush_paragraph(current, paragraphs)
    if title or paragraphs:
        chapters.append(Chapter(title=title, paragraphs=tuple(paragraphs)))
    return chapters


def split_lines(text: str) -> list[str]:
    r"""问事 answer → 段落:按 ``\n`` 切(plan S1;换行口径同 _split_newlines),去首尾空白,丢空行。"""
    return [line.strip() for line in _split_newlines(text) if line.strip()]


_TERMINATORS = "。！？!?…"
_CLOSERS = "”’」』\"'"


def split_sentences(paragraph: str) -> list[str]:
    """段落 → 句。终止符 。！？!?…;半角句点只在后随空白 / 行尾时算(避开 3.5 这类小数,
    **不**识别 e.g. / Mr. 这类缩写——它们后面的句点同样后随空白,照切;见模块 docstring);
    段内单换行视为句界(iOS 段内保留换行,读起来就是断句)。收尾引号归前句。"""
    sentences: list[str] = []
    buffer: list[str] = []
    n = len(paragraph)
    i = 0
    while i < n:
        ch = paragraph[i]
        i += 1
        if ch in _TERMINATORS or (ch == "." and (i >= n or paragraph[i].isspace())):
            buffer.append(ch)
            while i < n and paragraph[i] in _TERMINATORS:
                buffer.append(paragraph[i])
                i += 1
            while i < n and paragraph[i] in _CLOSERS:
                buffer.append(paragraph[i])
                i += 1
            sentences.append("".join(buffer).strip())
            buffer = []
        elif ch == "\n":
            sentences.append("".join(buffer).strip())
            buffer = []
        else:
            buffer.append(ch)
    tail = "".join(buffer).strip()
    if tail:
        sentences.append(tail)
    return [s for s in sentences if s]


def last_sentence(paragraph: str) -> str:
    sentences = split_sentences(paragraph)
    return sentences[-1] if sentences else ""


# ---------- 结构类判据 ----------

_ZH_PRONOUNS: tuple[str, ...] = ("你", "妳", "她", "他", "对方", "對方", "TA")
_EN_PRONOUNS: tuple[str, ...] = ("you", "he", "she", "they")
_EN_WHILE = re.compile(r",\s+while\s+", re.IGNORECASE)


# 主语边界判定:(分句, 命中起点, 命中终点) → 这个位置上的命中算不算一个完整的主语
_SubjectBoundary = Callable[[str, int, int], bool]


def _subject_at_start(clause: str, subjects: tuple[str, ...], max_lead: int,
                      boundary_ok: _SubjectBoundary) -> str | None:
    """分句里、主语前至多 max_lead 个字(即称呼 / 代词的起点在前 max_lead + 1 个位置内)
    最先出现的称呼 / 代词;没有 → None。max_lead=0 即分句必须以称呼 / 代词起头。

    boundary_ok(clause, start, end) 判定这个位置上的命中是不是一个完整的主语——
    裸 find 会把「Help her」里的 her 当成 he、「你们」当成你,见下面两个判定函数。"""
    best: str | None = None
    best_pos = max_lead + 1
    for subject in subjects:
        pos = 0
        while True:
            pos = clause.find(subject, pos)
            if pos == -1 or pos >= best_pos:
                break
            if boundary_ok(clause, pos, pos + len(subject)):
                best, best_pos = subject, pos
                break
            pos += 1
    return best


def _is_whole_word(clause: str, start: int, end: int) -> bool:
    """en:前后都不是字母数字——「Help her」里的 her 不是 he,「Shelly」也不是 she。"""
    before = clause[start - 1] if start else ""
    after = clause[end] if end < len(clause) else ""
    return not (before.isalnum() or after.isalnum())


def _is_singular_pronoun(clause: str, start: int, end: int) -> bool:
    """zh / zh-hant:后面不跟「们 / 們」——「你们…；他们…」是两个人群,不是两人各领一句。"""
    return not clause.startswith(("们", "們"), end)


def _two_subjects(clause_a: str, clause_b: str, subjects: tuple[str, ...],
                  lead_a: int, lead_b: int,
                  boundary_ok: _SubjectBoundary) -> bool:
    """两个分句各由**不同**的称呼 / 代词领起(lead_a / lead_b = 各自主语前容许的字数)。"""
    found_a = _subject_at_start(clause_a, subjects, lead_a, boundary_ok)
    found_b = _subject_at_start(clause_b, subjects, lead_b, boundary_ok)
    return bool(found_a and found_b and found_a != found_b)


def _subjects(names: tuple[str, ...], pronouns: tuple[str, ...],
              *, lower: bool = False) -> tuple[str, ...]:
    """称呼 + 代词,去重保序(en 侧统一小写,与分句同一口径);空称呼丢弃。"""
    return tuple(dict.fromkeys(
        [n.lower() if lower else n for n in names if n] + list(pronouns)))


def _symmetric_zh(sentence: str, names: tuple[str, ...]) -> bool:
    """zh / zh-hant:按「；」切(容忍半角 ;),首分句主语前容许话题前缀
    (_SYM_PREFIX_A,「小事你凭直觉拍板」),第二分句容许 1 字(「而她…」)。"""
    cut = sentence.find("；")
    if cut == -1:
        cut = sentence.find(";")
    if cut == -1:
        return False
    subjects = _subjects(names, _ZH_PRONOUNS)
    return _two_subjects(sentence[:cut], sentence[cut + 1:], subjects,
                         _SYM_PREFIX_A, _SYM_PREFIX_B, _is_singular_pronoun)


def _symmetric_en(sentence: str, names: tuple[str, ...]) -> bool:
    """en:按「;」或「, while 」切(取先出现的),两分句都必须以完整的称呼 / 代词起头
    (不区分大小写)。"""
    while_hit = _EN_WHILE.search(sentence)
    semi = sentence.find(";")
    if semi != -1 and (while_hit is None or semi < while_hit.start()):
        cut, width = semi, 1
    elif while_hit is not None:
        cut, width = while_hit.start(), while_hit.end() - while_hit.start()
    else:
        return False
    clause_a = sentence[:cut].strip().lower()
    clause_b = sentence[cut + width:].strip().lower()
    return _two_subjects(clause_a, clause_b, _subjects(names, _EN_PRONOUNS, lower=True),
                         0, 0, _is_whole_word)


def _is_symmetric_opening(sentence: str, language: str,
                          names: tuple[str, ...]) -> bool:
    """首分句「(你|她|他|names)…」+ 第二分句「(你|她|他|names)…」,两人各领一句(plan S-SYM)。"""
    if language == "en":
        return _symmetric_en(sentence, names)
    return _symmetric_zh(sentence, names)


_PUNCH_TAIL = "。！？!?…." + _CLOSERS
_EN_WORD = re.compile(r"[A-Za-z0-9'’\-]+")


def _nonspace_len(text: str) -> int:
    """非空白字符数(zh / zh-hant 的字数口径:char_count、S-CV 段长、每千字的分母、收尾句长度)。"""
    return len(re.sub(r"\s+", "", text))


# 「具体盘面事实」(plan S1 的 S-PUNCH 判据):成组的干支 / 五行 / 十神 / 旺衰 / 柱位 / 大运流年
# ——收尾句里有这些就不是金句。干支与五行**不认单字**:未 / 子 / 午 / 水 / 火 在日常词里
# 太常见(未来 / 日子 / 中午 / 金钱 / 上火),单字判会把「未来会更好。」当成盘面陈述而漏报,
# 而问事 S-PUNCH 正是 plan S7 点名要「明显下降」的指标。
_ZH_CHART_FACT = re.compile(
    "[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥木火土金水]"      # 丁火 / 庚金 / 甲子
    "|[子丑寅卯辰巳午未申酉戌亥][木火土金水合冲沖刑害破]"               # 子水 / 午火 / 寅刑 / 子冲
    "|[子丑寅卯辰巳午未申酉戌亥]{2}"                                     # 卯辰(相害)/ 子午(冲)
    "|[木火土金水](?:偏?[旺弱強强]|盛|衰|缺|重|[多少])"                  # 火旺 / 水偏弱 / 木多 / 金缺
    "|[木火土金水](?:相|互)[生剋克]|[木火土金水][生剋克][木火土金水]"     # 水火相克 / 火生土
    "|身[旺弱強强]|偏[旺弱]|[财財]旺"                                    # 旺衰:身旺 / 偏弱 / 财旺
    "|日主|喜用|用神|十神|[傷伤]官|食神|[正偏七][官殺杀]"
    "|[正偏][財财印]|比肩|劫[財财]|大[运運]|流年|流日|[年月日時时][柱]")
# en 分两组。短语组大小写不敏感:这些搭配(day pillar、Ten Gods、Hurting Officer…)只在命理
# 语境里出现,模板自己就写成小写("the day pillar's Ten-Gods relationship"),句首大写与否
# 不该改变判定。
_EN_CHART_FACT_PHRASES = re.compile(
    r"\bDay Master\b|\b(?:day|month|year|hour) pillars?\b|\bTen[- ]Gods?\b"
    r"|\b(?:Luck|Annual) Pillars?\b"
    r"|\b(?:Hurting Officer|Eating God|Seven Killings|Direct Officer"
    r"|Indirect Resource|Direct Resource|Rob Wealth|Indirect Wealth|Direct Wealth)\b",
    re.IGNORECASE)
# 专名组大小写敏感:五行在这套模板里是专名写法(Day Master Ding (Fire)),小写 fire / water
# 是日常词。地支拼音里的 You(酉)与代词 You 无法区分,一律不收——否则「You will be fine.」
# 这类最典型的收尾金句全被当成盘面陈述。
_EN_CHART_FACT_NAMES = re.compile(
    r"\b(?:Wood|Fire|Earth|Metal|Water)\b"
    r"|\b(?:Jia|Yi|Bing|Ding|Wu|Ji|Geng|Xin|Ren|Gui"
    r"|Zi|Chou|Yin|Mao|Chen|Si|Wei|Shen|Xu|Hai)\b")


def _is_punchline(sentence: str, language: str) -> bool:
    """章末(问事:全文末)最后一句短且不含具体盘面事实 → 收尾金句。"""
    core = sentence.strip().rstrip(_PUNCH_TAIL)
    if language == "en":
        words = _EN_WORD.findall(core)
        short = 0 < len(words) <= _PUNCH_WORDS_EN
        facts = (_EN_CHART_FACT_PHRASES, _EN_CHART_FACT_NAMES)
    else:
        short = 0 < _nonspace_len(core) <= _PUNCH_CHARS_ZH
        facts = (_ZH_CHART_FACT,)
    if not short:
        return False
    return all(fact.search(core) is None for fact in facts)


# ---------- 统计 ----------

_EN_DASH = re.compile("[—–]")   # em dash — / en dash –(plan 只点名 em dash,en dash 同属模型爱用的插入语)


def _length_units(paragraph: str, language: str) -> int:
    """段落长度口径:zh / zh-hant 非空白字符数;en 词数。"""
    if language == "en":
        return len(_EN_WORD.findall(paragraph))
    return _nonspace_len(paragraph)


def _snippet(text: str) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= _SNIPPET_MAX else text[:_SNIPPET_MAX] + "…"


def _context_snippet(text: str, start: int, end: int, radius: int = 12) -> str:
    lo, hi = max(0, start - radius), min(len(text), end + radius)
    prefix = "…" if lo > 0 else ""
    suffix = "…" if hi < len(text) else ""
    return _snippet(prefix + text[lo:hi] + suffix)


def _patterns_for(spec: MetricSpec, language: str) -> tuple[WordPattern, ...]:
    """某词表类指标在 language 下的词表条目;结构类指标误走这里 → 显式报错(而不是拿
    None 当 key 去查,得一个看不出所以然的 KeyError)。"""
    if spec.category is None:
        raise ValueError(f"{spec.code} 不是词表类指标,不走词表")
    return WORD_TABLE[(language, spec.category)]


def _search_all(text: str, patterns: tuple[WordPattern, ...]) -> list[tuple[int, int]]:
    """词表各条在 text 上的全部命中区间(按位置排序;片段展示用)。"""
    spans: list[tuple[int, int]] = []
    for wp in patterns:
        spans.extend(m.span() for m in wp.regex.finditer(text))
    return sorted(spans)


def _ratio(count: int, denominator: int) -> float:
    return count / denominator if denominator else 0.0


def _per_thousand(count: int, length: int) -> float:
    return count / length * 1000 if length else 0.0


def _lint_advice(language: str, module: str, paragraphs: list[str],
                 chapter_closing: frozenset[int] = frozenset()) -> Metric:
    """S-ADV:段落末句命中建议标记的段落数 ÷ 段落数;问事不计(plan D3,给做法是对的)。

    chapter_closing = 各章最后一段在 paragraphs 里的下标(0 起)。plan D3 允许合盘「整章至多
    一句提醒,只能放在章末」——这一句正落在末段末句,也就是本指标量到的位置。它**照常计数**
    (plan §S1 的口径不改,基线 run 才可比),只在命中片段尾部加「 [章末]」:读报告的人据此把
    模板允许的那一句和段段教练腔分开看,不至于把合规输出读成「没改好」(见模块 docstring)。"""
    applicable = module in COMPAT_MODULES
    hits: list[str] = []
    if applicable:
        patterns = _patterns_for(_SPEC_ADV, language)
        for i, paragraph in enumerate(paragraphs, start=1):
            last = last_sentence(paragraph)
            if last and any(wp.regex.search(last) for wp in patterns):
                tag = CHAPTER_CLOSING_TAG if i - 1 in chapter_closing else ""
                hits.append(f"¶{i} {_snippet(last)}{tag}")
    count = len(hits)
    return Metric.from_spec(
        _SPEC_ADV, applicable=applicable, count=count,
        value=_ratio(count, len(paragraphs)) if applicable else 0.0,
        denominator=len(paragraphs), hits=tuple(hits))


def _lint_word_metric(spec: MetricSpec, language: str, body: str,
                      length: int) -> Metric:
    """词表类全文指标(S-PAR / S-MET / S-CLI / S-NOT):在拼接后的正文上数命中次数,
    归一化按 spec.unit——per_1k 每千字 / 每千词,count 只报次数;别的 unit 是定义写错了。"""
    if spec.unit not in ("per_1k", "count"):
        raise ValueError(
            f"{spec.code} 的 unit={spec.unit!r} 不是词表类指标的口径(per_1k / count)")
    spans = _search_all(body, _patterns_for(spec, language))
    hits = tuple(_context_snippet(body, s, e) for s, e in spans)
    if spec.unit == "per_1k":
        value, denominator = _per_thousand(len(spans), length), length
    else:
        value, denominator = float(len(spans)), 0
    return Metric.from_spec(spec, applicable=True, count=len(spans), value=value,
                            denominator=denominator, hits=hits)


def _lint_symmetric(language: str, names: tuple[str, ...],
                    paragraphs: list[str]) -> Metric:
    """S-SYM:首句是「(你|她|他|names)…;(你|她|他|names)…」的段落比例。"""
    hits: list[str] = []
    for i, paragraph in enumerate(paragraphs, start=1):
        sentences = split_sentences(paragraph)
        if sentences and _is_symmetric_opening(sentences[0], language, names):
            hits.append(f"¶{i} {_snippet(sentences[0])}")
    count = len(hits)
    return Metric.from_spec(
        _SPEC_SYM, applicable=True, count=count,
        value=_ratio(count, len(paragraphs)),
        denominator=len(paragraphs), hits=tuple(hits))


def _lint_term_lead(language: str, paragraphs: list[str]) -> Metric:
    """S-LEAD:段首探测窗内出现干支 / 五行 / 十神 / 旺衰术语的段落比例。

    zh 窗口取段首 6 个字,先剥掉引号与 ``*``:LLM 违约的加粗小标题(``**小事你丁火旺**``)
    不该让 ``**`` 占掉窗口的两个位置(与 parse_title_line 容忍 ``**`` 同一口径)。
    """
    patterns = _patterns_for(_SPEC_LEAD, language)
    hits: list[str] = []
    for i, paragraph in enumerate(paragraphs, start=1):
        head = (" ".join(_EN_WORD.findall(paragraph)[:_LEAD_WORDS_EN])
                if language == "en"
                else paragraph.lstrip(" \t“\"'「『*")[:_LEAD_CHARS_ZH])
        if any(wp.regex.search(head) for wp in patterns):
            hits.append(f"¶{i} {head.strip()}")
    count = len(hits)
    return Metric.from_spec(
        _SPEC_LEAD, applicable=True, count=count,
        value=_ratio(count, len(paragraphs)),
        denominator=len(paragraphs), hits=tuple(hits))


def _lint_cv(language: str, paragraphs: list[str]) -> Metric:
    """S-CV:各段长度的 标准差 ÷ 均值——只报告不判好坏(plan);段段等长 → 偏低。"""
    lengths = [_length_units(p, language) for p in paragraphs]
    mean = statistics.fmean(lengths) if lengths else 0.0
    cv = statistics.pstdev(lengths) / mean if mean else 0.0
    # cv 指标没有「命中数」:count 恒 0,段数看 StyleReport.paragraph_count
    return Metric.from_spec(_SPEC_CV, applicable=True, count=0, value=cv)


def _lint_punchline(language: str, closing_paragraphs: list[str]) -> Metric:
    """S-PUNCH:每个章末句(问事:全文末句)短且无盘面事实 → 计 1,÷ 有末句的章数。"""
    closers = [c for c in (last_sentence(p) for p in closing_paragraphs) if c]
    hits = tuple(_snippet(c) for c in closers if _is_punchline(c, language))
    return Metric.from_spec(
        _SPEC_PUNCH, applicable=True, count=len(hits),
        value=_ratio(len(hits), len(closers)),
        denominator=len(closers), hits=hits)


def _lint_dash(language: str, body: str, word_count: int) -> Metric:
    """S-DASH:破折号(— / –)每百词;zh / zh-hant 不计(plan)。"""
    applicable = language == "en"
    hits: tuple[str, ...] = ()
    if applicable:
        hits = tuple(_context_snippet(body, *m.span()) for m in _EN_DASH.finditer(body))
    count = len(hits)
    return Metric.from_spec(
        _SPEC_DASH, applicable=applicable, count=count,
        value=count / word_count * 100 if applicable and word_count else 0.0,
        denominator=word_count, hits=hits)


def lint_text(text: str, *, language: str, module: str,
              names: tuple[str, ...] = ()) -> StyleReport:
    """量一段生成文本的 AI 味(纯函数,无 IO;language / module 非法显式 ValueError)。

    Args:
        text: 合盘 = 整段生成文本(含标题行);问事 = answer 字段文本
        language: zh / zh-hant / en
        module: compatibility_free / compatibility_paid / daily_ask
        names: 两人称呼(合盘),识别对称开头用;问事传空
    """
    if language not in LANGUAGES:
        raise ValueError(f"language={language!r} 非法(合法值:{list(LANGUAGES)})")
    if module not in MODULES:
        raise ValueError(f"module={module!r} 非法(合法值:{list(MODULES)})")

    if module in COMPAT_MODULES:
        chapters = split_chapters(text)
        titled = [c for c in chapters if c.title]
        paragraphs = [p for c in chapters for p in c.paragraphs]
        closing_paragraphs = [c.paragraphs[-1] for c in titled if c.paragraphs]
        # 各章最后一段在 paragraphs 里的下标(与 closing_paragraphs 同一组,S-ADV 的「章末」标记用)
        closing_indices: set[int] = set()
        offset = 0
        for c in chapters:
            offset += len(c.paragraphs)
            if c.title and c.paragraphs:
                closing_indices.add(offset - 1)
        chapter_count = len(titled)
    else:
        paragraphs = split_lines(text)
        closing_paragraphs = paragraphs[-1:]
        closing_indices = set()      # 问事没有章,S-ADV 也不计
        chapter_count = 1 if paragraphs else 0
    body = "\n".join(paragraphs)
    char_count = _nonspace_len(body)
    word_count = len(_EN_WORD.findall(body))
    length = word_count if language == "en" else char_count

    metrics = [
        # S-ADV 虽用词表,但只查每段末句、按段落计比例,单独走 _lint_advice;
        # 下面四个词表类指标在全文上数命中
        _lint_advice(language, module, paragraphs, frozenset(closing_indices)),
        *(_lint_word_metric(spec, language, body, length)
          for spec in (_SPEC_PAR, _SPEC_MET, _SPEC_CLI, _SPEC_NOT)),
        _lint_symmetric(language, names, paragraphs),
        _lint_term_lead(language, paragraphs),
        _lint_cv(language, paragraphs),
        _lint_punchline(language, closing_paragraphs),
        _lint_dash(language, body, word_count),
    ]
    by_code = {m.code: m for m in metrics}
    # 按 METRIC_SPECS 的顺序输出;漏组装某项在这里 KeyError,不会静默少一列
    ordered = tuple(by_code[spec.code] for spec in METRIC_SPECS)
    return StyleReport(
        language=language, module=module,
        char_count=char_count, word_count=word_count,
        paragraph_count=len(paragraphs), chapter_count=chapter_count,
        metrics=ordered)
