"""只属于合盘的后置处理:A/B 代号确定性替换 + 章标题复原 + 干支接地违约观测。

A/B 替换与干支观测由 TASK-30.10 从 api/interpret.py 纯搬移而来,职责边界见包 __init__.py。
"""

from __future__ import annotations

import logging
import re
from typing import Final

from ...ai import prompts
from ...ai.prompts import COMPATIBILITY_MODULES

logger = logging.getLogger(__name__)


# ---------- 合盘后置处理(名字化 + 干支接地观测)----------

# A/B 代号替换覆盖的 module(M4 拆分;请求无名字 → setdefault 兜底
# "A"/"B",替换退化为恒等,无害)。
# 单一事实源 = prompts.COMPATIBILITY_MODULES,与 render_prompt 名字兜底共用。
_COMPAT_POSTPROCESS_MODULES: frozenset[str] = COMPATIBILITY_MODULES

# standalone「A」/「B」:前后都不是 ASCII 字母数字(误伤 Amanda / H1B / A4 这类词
# ——测试实证:H1B 的 B 前是数字,只挡字母挡不住);
# 吞掉代号后的一个半角空格(「A 倾向于」→「你倾向于」,中文排版无残留空格)
_STANDALONE_AB = re.compile(r"(?<![A-Za-z0-9])([AB])\s?(?![A-Za-z0-9])")

# 两人称呼遮罩占位符:核心是 NUL 包夹控制字符,LLM 正文不会出现。
# 边缘哨兵:非 A/B 的 ASCII 字母数字(具体字符按对方名字避让,见候选常量)——
# 代号轮 ([AB]) 永不命中,只在名字边缘字符是 ASCII 字母数字时**同侧**出现,复现
# 该边缘给邻接正文字母的环视保护(「小 A」遮罩成全控制符后,「小 AB」的 B 会因前邻
# 变非字母数字而裸露成 standalone 被吃)。
_AB_SHIELD_CORE_A = "\x00\x01\x00"

_AB_SHIELD_CORE_B = "\x00\x02\x00"

# 哨兵候选:ASCII 字母数字但**非 A/B**(代号轮 ([AB]) 永不命中)。取首个不与对方名字
# 首/末字符相同的——对方名字跨哨兵伪命中时哨兵只能落在其首或末字符(更深的重叠须含
# 控制符核心,用户别名不含控制符),避让两条边后伪命中在两个方向都不可能发生,遮罩互不
# 吞边(固定 'x' 时 "A.2"/"x A" 名字对会互吞,还原失配后控制符裸漏正文)。
_AB_SHIELD_SENTINEL_CANDIDATES = ("x", "y", "z", "u", "v", "w")

# 与 _STANDALONE_AB 的环视类逐字符同源([A-Za-z0-9]),判定边性用
_ASCII_ALNUM = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
)


def _shield_for(name: str, other: str, core: str) -> str:
    """按名字边缘字符的 ASCII 字母数字性给占位符配边。

    名字首/尾是 ASCII 字母数字(即 standalone 判定的"保护边")时,占位符
    同侧带哨兵——紧贴名字的邻接正文字母(「AB」「BA」里的另一个字母)
    的环视结论与名字在场时一致,不被遮罩拆掉保护;名字边缘非 ASCII 字母
    数字则保持控制字符裸边,邻接字母原本可替换的语义同样不变。

    哨兵按 ``other``(另一轴名字)的首/末字符避让,防跨名吞边:后遮的
    名字若在已遮罩文本里跨哨兵伪命中,会把前一遮罩的哨兵吞进自己的
    替换区间,还原失配 → 控制符裸漏。环视保护只要求哨兵是字母数字,
    具体取哪个字符不影响保护语义,避让零代价。"""
    avoid = {other[0], other[-1]} if other else set()
    sentinel = next(
        c for c in _AB_SHIELD_SENTINEL_CANDIDATES if c not in avoid)
    head = sentinel if name[0] in _ASCII_ALNUM else ""
    tail = sentinel if name[-1] in _ASCII_ALNUM else ""
    return f"{head}{core}{tail}"


def _replace_ab_labels(text: str, name_a: str, name_b: str) -> str:
    """合盘解读里残留的 A/B 代号 → 两人称呼(确定性替换,prompt 之外的兜底)。

    prompt v4 已要求全文用 name_a/name_b 称呼,但 LLM 违约时叙述里仍可能冒出
    「A 倾向于先说结论」。用户要求不只依赖 prompt,此处后置替换。

    两类替换事故同源——**名字本身含 standalone 代号字母**(「A先生」「小B」;
    输入提示「如相亲对象甲」下「对象B」类称呼很自然):
    ① 同轴自伤:正文里合规写出的「A先生」其 A 被再替换 →「A先生先生」;
    ② 交叉轴污染:name_a 含 standalone B 时,A 轮注入的「小B」被 B 轮吃掉 →
      A 的称呼变成对方的名字——命理用户一处错即怀疑整篇。
    解法两步走:
    - **遮罩**:先把正文里出现的两人称呼整体换成控制符核心占位符——名字内的
      字母彻底退出代号轮视野,①②连同「合规名字写在原文里被吃」一并消除;
      长名先遮,防双遮罩前缀对(短名 ⊂ 长名前缀)被短名剥壳后长名内露出的
      代号字母遭代号轮吃。附带收益:名字含代号字母时裸代号也照替。
      遮罩只施于**含 standalone 代号字母的名字**:Bella/Amy 类(内部字母全
      非 standalone)不遮——遮了反而拆掉其首尾字母给邻接字母提供的环视
      保护(「AmyB」的 B 前邻 'y' 换成控制符后被当 standalone 吃掉),不遮则
      与无遮罩实现逐字节平价。
      **被遮名字的同款保护由占位符边缘哨兵复现**(`_shield_for`):「小 A」
      「对象B」类名字的边缘字母本身是 standalone,遮罩后其给邻接正文字母
      (「AB 同频」里的 B)提供的环视保护会随控制符裸边消失——B 被当 standalone
      吃成「小 A丽同频」。占位符在名字边缘为 ASCII 字母数字的同侧带哨兵
      (非 A/B 的字母数字,代号轮永不命中),环视结论与名字在场时逐字节一致;
      边缘非字母数字则裸边,不额外制造保护。哨兵字符按对方名字首/末字符
      避让——固定字符会被边缘恰为该字符的对方名字跨吞(遮罩互吞 → 还原
      失配 → 控制符裸漏正文),避让后伪命中几何上不可能。
    - **单遍替换**:一轮 re.sub 只扫原文、不回扫替换结果,注入名字里的字母
      天然不会被再吃(两轮先后跑则 B 轮重扫 A 轮产物,即②根因)。
    名字内部的非 standalone 字母(Bella/Amy)由环视天然保护,无需遮罩介入。
    替换与遮罩还原均按字面进行:代号轮用函数式替换(lambda)——字符串 repl
    会解析 \\ 转义(别名以 \\ 结尾抛 re.error bad escape、\\1/\\g 错插组引用,
    用户输入可触发 interpret 500);遮罩/还原走 str.replace,同样零转义解析。
    """
    # 遮罩:长名先遮(前缀名防残根);空名不遮(str.replace("",…) 会在每个字符间
    # 插占位符,且空名无称呼可保护);无 standalone 代号字母的名字不遮(环视天然
    # 保护,遮了反拆邻接字母的保护,见 docstring);占位符边缘按名字边缘字母数字性
    # 配哨兵(护住紧贴名字的邻接代号字母,哨兵避让对方名字首/末字符,防跨名吞边)
    shields: list[tuple[str, str]] = []
    for name, other, core in sorted(
        (
            (name_a, name_b, _AB_SHIELD_CORE_A),
            (name_b, name_a, _AB_SHIELD_CORE_B),
        ),
        key=lambda triple: len(triple[0]), reverse=True,
    ):
        if name and _STANDALONE_AB.search(name):
            shield = _shield_for(name, other, core)
            text = text.replace(name, shield)
            shields.append((shield, name))

    names = {"A": name_a, "B": name_b}

    def _repl(m: re.Match) -> str:
        # 空名(防御,契约上 setdefault 后不会出现):该代号原样保留
        return names[m.group(1)] or m.group(0)

    text = _STANDALONE_AB.sub(_repl, text)
    for shield, name in shields:
        text = text.replace(shield, name)
    return text

# A/B 代号兜底替换的适用语言:仅中文。en 模板明令禁用 A/B 代号("never use labels
# like A, B"),英文里 standalone "A" 首先是冠词——"A steady rhythm" 会被替换成
# 「小美 steady rhythm」并写进跨用户共享缓存;中文里独立 A/B 才是无歧义的代号违约信号。
_AB_LABEL_REPLACE_LANGUAGES: Final[frozenset[str]] = frozenset({"zh", "zh-hant"})


def _maybe_replace_ab_labels(
    text: str, name_a: str, name_b: str, language: str,
) -> str:
    """语言门控的 A/B 代号兜底替换(见 _AB_LABEL_REPLACE_LANGUAGES 注释)。"""
    if language not in _AB_LABEL_REPLACE_LANGUAGES:
        return text
    return _replace_ab_labels(text, name_a, name_b)


# 成品里的章标题行:允许 # / * / 空格包裹和错漏字;带句末标点的是正文,不认
_CHAPTER_TITLE_LINE = re.compile(
    r"(?m)^[ \t#*]*(?:第\s*([一二三四])\s*章|Chapter\s+([1-4])(?!\d)[.:]?)"
    r"[^\n。！？.!?]{0,60}$")

# 模板【格式】一节里单独成行的章标题(章标题的唯一出处)
_TEMPLATE_TITLE_LINE = re.compile(r"(?m)^(?:第[一二三四]章|Chapter [1-4]) [^：:\n]+$")


def _tidy_chapters(text: str, module: str, language: str, log_ctx: dict) -> str:
    """章标题照模板复原,第一个标题之前的话去掉。

    App 按标题行分章(CompatibilityChapterText):标题带 # 就整篇不分章,错漏一个字会直接
    显示给用户。标题本就是固定的几个,低思考强度下实测仍偶尔抄错或带 #、也有一份在开头
    漏出一句英文指令——代码改回来即可,不值得让用户重生成。没有第一章标题的原样返回。
    """
    titles = _TEMPLATE_TITLE_LINE.findall(prompts._load_template(
        module, language, prompts.PROMPT_VERSIONS[module]))

    def _canonical(m: re.Match) -> str:
        n = "一二三四".index(m.group(1)) if m.group(1) else int(m.group(2)) - 1
        return titles[n] if n < len(titles) else m.group(0)

    tidy = _CHAPTER_TITLE_LINE.sub(_canonical, text)
    start = tidy.find(titles[0])
    if start > 0:
        tidy = tidy[start:]
    if tidy != text:
        logger.info("interpret.compat_chapters_tidied %s dropped_lead_chars=%d",
                    log_ctx, max(start, 0))
    return tidy


# 天干地支全集(干支接地观测用;与 engine/pillars.py 的表同源字符集)
_TIANGAN_CHARS = frozenset("甲乙丙丁戊己庚辛壬癸")

_DIZHI_CHARS = frozenset("子丑寅卯辰巳午未申酉戌亥")

_GANZHI_CHARS = _TIANGAN_CHARS | _DIZHI_CHARS

# 允许引用的干支来源字段:两人四柱(合盘 v9 起 prompt 不再给大运流年干支,提到即是编的)
_COMPAT_GANZHI_SOURCE_FIELDS: tuple[str, ...] = (
    "year_a", "month_a", "day_a", "hour_a",
    "year_b", "month_b", "day_b", "hour_b",
)


def _log_offchart_ganzhi(
    interpretation: str, context: dict, log_ctx: dict,
) -> None:
    """观测:输出提及了输入数据里不存在的干支字符(prompt 接地违约信号)。

    **log-only 不拦截**:「子时」「申金」等泛指说明也会命中字符集,硬拦误伤
    正常生成;先收集违规率,高频再谈强校验。
    """
    allowed: set[str] = set()
    for field in _COMPAT_GANZHI_SOURCE_FIELDS:
        value = context.get(field)
        if isinstance(value, str):
            allowed |= {c for c in value if c in _GANZHI_CHARS}
    mentioned = {c for c in interpretation if c in _GANZHI_CHARS}
    # 两人称呼已由 _replace_ab_labels 注入正文;名字里恰含干支字(如「陈寅」「丁一」)
    # 属称呼本身而非 LLM 引用盘外干支,从观测集合剔除,提升违约率统计的准确性。
    name_chars = {
        c for c in (context.get("name_a") or "") + (context.get("name_b") or "")
        if c in _GANZHI_CHARS
    }
    offchart = mentioned - name_chars - allowed
    if offchart:
        logger.warning(
            "interpret.compat_offchart_ganzhi %s offchart=%s "
            "(输出提及但两盘四柱中不存在的干支字符,"
            "prompt 接地违约观测,不拦截)",
            log_ctx, sorted(offchart),
        )

# 翻译端点的合盘后置处理范围 = 合盘模块(白名单 TRANSLATE_MODULES 已排除其余)
_TRANSLATE_COMPAT_MODULES: Final[frozenset[str]] = COMPATIBILITY_MODULES
