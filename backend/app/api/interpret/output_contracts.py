"""LLM 输出契约:v1 JSON / daily 五键校验,翻译保真校验(与 iOS 渲染层口径对齐)。

本文件由 TASK-30.10 从 api/interpret.py 纯搬移而来(函数体/常量/docstring 未改),
职责边界见包 __init__.py。
"""

from __future__ import annotations

import json
import re
from typing import Final

from ...errors import AIProviderError, InvalidInputError
from ...models.interpret import CHAPTER_MODULES
from ...ai.prompts import CHAPTER_CHAIN_PRODUCER, field_within_char_limit

from .compat_postprocess import _TRANSLATE_COMPAT_MODULES


def _strip_code_fences(text: str) -> str:
    """剥 LLM 违约附加的 ```json 围栏(prompt 已禁,防御性容忍)。

    精确镜像 iOS OrderedJSONParser.stripCodeFences 的算法:去 ```,
    再去语言标记(连续字母),再去空白/换行,最后剥末尾围栏。
    必须逐字符对齐而非「剥首行」:若后端比 iOS 宽(如 "``` json\\n{...}"
    围栏后带空格),后端会放行入缓存,而 iOS drop-letters 遇空格即停、
    留下 "json" 前缀 parse 失败 → 退散文 = 事故形态复发。校验层只能比
    渲染层严或同等,不能更宽。非围栏开头(正常契约输出)原样返回。
    """
    t = text.strip()
    if not t.startswith("```"):
        return t
    t = t[3:]
    i = 0
    while i < len(t) and t[i].isalpha():
        i += 1
    t = t[i:].lstrip()
    fence_end = t.rfind("```")
    if fence_end != -1:
        t = t[:fence_end]
    return t.strip()


def _is_renderable_top_level(value: object) -> bool:
    """顶层值是否可被 iOS ChapterContent.node 渲染(镜像其 nil 规则)。

    iOS 口径:string/number/bool → 节点;object → 恒成节;null → nil;
    array → 仅全 null / 空数组才 nil(arrayNode 的 nonNull 过滤)。
    校验层只能比渲染层严或同等,不能更宽(更宽 = 放行渲染层退散文的
    内容入缓存 = JSON 裸奔事故复发通道)。
    """
    if value is None:
        return False
    if isinstance(value, list):
        return any(item is not None for item in value)
    return True


def canonical_chain_value(value: object) -> str | None:
    """章节输出里的链字段值 → context 字符串形态(生成侧契约校验与链字段选行共用)。

    - str(标量链字段,如 structure_fingerprint / one_leverage):原样
    - dict / list:canonical JSON(sort_keys + 紧凑分隔号 + ensure_ascii=False),
      使 prompt_hash 只取决于字段的**语义内容**
    - 其他标量(数字 / 布尔 / None):None(不进 context)
    """
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"))
    return None


def chain_fields_produced_by(module: str) -> tuple[str, ...]:
    return tuple(n for n, producer in CHAPTER_CHAIN_PRODUCER.items() if producer == module)


def validate_chain_fields(module: str, parsed: dict) -> None:
    """下游要消费的链字段必须齐、非空、不超长度上限(2026-12-05 拍板;D6 起
    评测机写回也走本函数——违约在线上是 503,评测机不能兜底继续)。

    M0 产 structure_fingerprint / main_axis / core_loop,M1 产 innate / defensive /
    one_leverage,M2 / M3 / m6 各产下游 REQUIRED 字段(表 = CHAPTER_CHAIN_PRODUCER)。
    生成侧不查的话,缺字段的行会「成功」入缓存,下游章节全部 409 反复重起链,失败归因
    模糊;在源头按契约失败处理(503;退当天次数,M4 / M5 除外(_REFUND_CONTRACT_EXEMPT_MODULES,
    理由见 quota.py 注释;受每日退款上限约束)),坏输出不入缓存。

    Raises:
        AIProviderError: 缺字段 / 空值 / 类型非法 / 超长
    """
    for name in chain_fields_produced_by(module):
        if name not in parsed:
            raise AIProviderError(
                f"{module} 输出缺下游消费的链字段 {name}(契约要求该字段)")
        value = parsed[name]
        if isinstance(value, (dict, list)) and not value:
            raise AIProviderError(
                f"{module} 输出的链字段 {name} 为空容器(下游章节无法消费)")
        text = canonical_chain_value(value)
        if text is None or not text.strip():
            raise AIProviderError(
                f"{module} 输出的链字段 {name} 为空或类型非法"
                f"(type={type(value).__name__};须为非空字符串 / 对象 / 数组)")
        if not field_within_char_limit(name, text):
            raise AIProviderError(
                f"{module} 输出的链字段 {name} 超长度上限(下游 validate_context "
                f"会 422)")


def _validate_chapter_json(module: str, interpretation: str) -> None:
    """v1 深度模块(M0-M7)输出契约 = 完整 JSON 对象 + 下游消费的链字段齐备。

    背景:LLM 输出在 max_tokens 截断 → 半截 JSON 通过禁词扫描入缓存 → iOS
    ChapterContent.parse 失败退回散文,正文 JSON 裸奔(真机 m1_talent 实证)。
    此校验把「非合法 JSON」从「静默成功」改为显式 AIProviderError,截断/违约
    内容不写缓存、不返回。

    口径与 iOS 渲染层对齐:容忍围栏(剥后校验),顶层必须是对象
    (iOS `guard case .object` 同款),且至少一个顶层值可渲染
    (iOS `nodes.isEmpty → nil` 退散文的同款规则,空对象/全 null 同样拒绝)。

    下游要消费的链字段(M0/M1/M2/M3/m6 的产出,表 = CHAPTER_CHAIN_PRODUCER)另须
    齐备、非空、不超长度上限(2026-12-05 拍板,见 validate_chain_fields):缺了
    下游章节必 409,源头拦下归因清楚。

    Raises:
        AIProviderError: 非 JSON / 顶层非对象 / 顶层无可渲染值
            (疑似截断或违约)/ 链字段缺失、为空或超长
    """
    if module not in CHAPTER_MODULES:
        return
    text = _strip_code_fences(interpretation)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as e:
        raise AIProviderError(
            f"v1 模块 {module} 输出非合法 JSON(疑似 max_tokens 截断或"
            f"格式违约):{e}"
        ) from e
    if not isinstance(parsed, dict):
        raise AIProviderError(
            f"v1 模块 {module} 输出 JSON 顶层非对象"
            f"(type={type(parsed).__name__},契约要求对象)"
        )
    if not any(_is_renderable_top_level(v) for v in parsed.values()):
        raise AIProviderError(
            f"v1 模块 {module} 输出 JSON 顶层无可渲染值"
            f"(空对象或全 null,iOS 渲染层会退回散文导致 JSON 裸奔)"
        )
    validate_chain_fields(module, parsed)

# daily_fortune 五段契约键。镜像 iOS DailyInsight.parse:
# 五键全为非空字符串;多余键宽容(前向演进);缺失/null/空串 → 拒绝。
_DAILY_FORTUNE_INSIGHT_KEYS: tuple[str, ...] = (
    "headline", "work", "relationships", "energy", "reminder",
)


def _validate_daily_fortune_json(module: str, interpretation: str) -> None:
    """daily_fortune 输出契约 = JSON 五键非空字符串。

    背景:daily_fortune 改 JSON 输出后若无契约校验,违约输出会进双层缓存;
    iOS 渲染层 DailyInsight.parse 失败走引擎模板降级,且本地 24h 缓存先于一切
    读取,Retry 只会拿回同一段坏文本(缓存毒化,静默卡到次日)。此校验把违约从
    静默成功改为显式 AIProviderError(503):不写缓存、不返回;缓存命中路径同样
    校验,坏行删除后落穿重新生成(与 v1 契约自愈同理)。

    口径与 iOS 渲染层对齐(DailyInsight.parse):容忍围栏;五键必须为
    非空字符串(strip 后非空——比 iOS 的 isEmpty 略严,校验层只严不宽);
    多余键宽容。

    Raises:
        AIProviderError: 非 JSON / 顶层非对象 / 五键缺失或非字符串或空白
    """
    if module != "daily_fortune":
        return
    text = _strip_code_fences(interpretation)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as e:
        raise AIProviderError(
            f"daily_fortune v4 输出非合法 JSON(疑似 max_tokens 截断或"
            f"格式违约):{e}"
        ) from e
    if not isinstance(parsed, dict):
        raise AIProviderError(
            f"daily_fortune v4 输出 JSON 顶层非对象"
            f"(type={type(parsed).__name__},契约要求五键对象)"
        )
    bad = [
        k for k in _DAILY_FORTUNE_INSIGHT_KEYS
        if not isinstance(parsed.get(k), str) or not parsed[k].strip()
    ]
    if bad:
        raise AIProviderError(
            f"daily_fortune v4 输出五键残缺或非字符串"
            f"(缺失/空值: {', '.join(bad)};"
            f"iOS 渲染层会整体降级,不进缓存)"
        )

# 合盘章节标题行(iOS CompatibilityInterpretationSection 同款口径:zh/zh-hant
# 「第X章 …」/ en "Chapter N …";X 为汉字数字)
_CHAPTER_TITLE_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:第[一二三四五六七八九十]+章|Chapter\s+\d+)", re.MULTILINE)


def _count_chapter_titles(text: str) -> int:
    """合盘正文的章标题行数(zh「第X章」/ en "Chapter N" 合计)。"""
    return len(_CHAPTER_TITLE_RE.findall(text))


def _assert_json_structural_identity(
    source: object, translated: object, path: str = "$",
) -> None:
    """v1 模块译文与原文 JSON 的递归同构校验(D10.3 #1)。

    规则:dict 键集合相同(递归);list 长度相同(递归);非字符串标量
    (数字/布尔/null)逐值相等;字符串可不同(那正是翻译的部分)。

    Raises:
        AIProviderError: 任一层不同构(译文疑似增删改了结构/数字/枚举)
    """
    if isinstance(source, dict) and isinstance(translated, dict):
        src_keys, tgt_keys = set(source), set(translated)
        if src_keys != tgt_keys:
            raise AIProviderError(
                f"译文 JSON 与原文不同构({path}: 键集合漂移,"
                f"仅原文={sorted(src_keys - tgt_keys)} "
                f"仅译文={sorted(tgt_keys - src_keys)})")
        for key in source:
            _assert_json_structural_identity(
                source[key], translated[key], f"{path}.{key}")
        return
    if isinstance(source, list) and isinstance(translated, list):
        if len(source) != len(translated):
            raise AIProviderError(
                f"译文 JSON 与原文不同构({path}: 数组长度 "
                f"{len(source)} → {len(translated)},禁止增删条目)")
        for i, (s, t) in enumerate(zip(source, translated)):
            _assert_json_structural_identity(s, t, f"{path}[{i}]")
        return
    if isinstance(source, str) and isinstance(translated, str):
        return  # 字符串值:翻译目标本身,允许不同
    if source is None or translated is None:
        if source is not translated:
            raise AIProviderError(
                f"译文 JSON 与原文不同构({path}: null 漂移"
                f" {source!r} → {translated!r})")
        return
    if isinstance(source, (bool, int, float)) and isinstance(
            translated, (bool, int, float)):
        if source != translated:
            raise AIProviderError(
                f"译文 JSON 与原文不同构({path}: 非字符串值被改动 "
                f"{source!r} → {translated!r},禁止改数字/布尔)")
        return
    raise AIProviderError(
        f"译文 JSON 与原文不同构({path}: 值类型漂移 "
        f"{type(source).__name__} → {type(translated).__name__})")


def _parse_chapter_source_interpretation(
    module: str, source_interpretation: str,
) -> dict:
    """v1 模块客户端原文的形状校验(InvalidInputError = 422,客户端输入错误)。

    端点在烧 LLM **之前**调用(客户端 bug / 滥用请求不该产生 provider 成本),
    `_assert_translation_fidelity` 复用同一解析(与译文同构比对)。
    """
    try:
        parsed = json.loads(_strip_code_fences(source_interpretation))
    except json.JSONDecodeError as e:
        raise InvalidInputError(
            f"source_interpretation 不是 {module} 形状的合法 JSON"
            f"({e};v1 模块原文应为完整 JSON 对象)") from e
    if not isinstance(parsed, dict):
        raise InvalidInputError(
            f"source_interpretation JSON 顶层非对象(module={module},"
            f"v1 契约要求对象)")
    return parsed


def _parse_daily_source_interpretation(source_interpretation: str) -> dict:
    """daily_fortune 客户端原文的形状校验(翻译白名单含 daily_fortune)。

    与 `_parse_chapter_source_interpretation` 同定位:端点在烧 LLM 之前调用,
    非五键 JSON 对象 → 422(客户端输入错误);`_assert_translation_fidelity`
    的 daily 分支复用本解析(与译文同构比对)。
    """
    try:
        parsed = json.loads(_strip_code_fences(source_interpretation))
    except json.JSONDecodeError as e:
        raise InvalidInputError(
            f"source_interpretation 不是 daily_fortune 形状的合法 JSON"
            f"({e};v4 契约为五键对象)") from e
    if not isinstance(parsed, dict):
        raise InvalidInputError(
            "source_interpretation JSON 顶层非对象(module=daily_fortune,"
            "v4 契约为五键对象)")
    bad = [
        k for k in _DAILY_FORTUNE_INSIGHT_KEYS
        if not isinstance(parsed.get(k), str) or not parsed[k].strip()
    ]
    if bad:
        raise InvalidInputError(
            f"source_interpretation 五键残缺或非字符串"
            f"(缺失/空值: {', '.join(bad)})")
    return parsed


def _assert_translation_fidelity(
    module: str,
    source_interpretation: str,
    translated: str,
    name_a: str | None,
    name_b: str | None,
) -> None:
    """译文保真校验(D10.3;失败 = 显式错误,不写缓存)。

    - v1 模块:剥围栏 json.loads 后递归同构(键集合/数组长度/非字符串值)
    - 合盘:章节数与原文相同;两人名字在原文出现过的,译文里必须出现
    - 禁词扫描由调用方走共享 validate_interpretation(同一道)

    Raises:
        InvalidInputError: 原文自身不是该模块形状(v1 原文非 JSON 对象;
            端点在 LLM 前已前置校验,此处兜底复检)
        AIProviderError: 译文与原文不同构 / 章节数漂移 / 名字丢失
    """
    if module in CHAPTER_MODULES:
        source_parsed = _parse_chapter_source_interpretation(
            module, source_interpretation)
        try:
            translated_parsed = json.loads(_strip_code_fences(translated))
        except json.JSONDecodeError as e:
            raise AIProviderError(
                f"译文非合法 JSON(module={module},疑似截断或格式违约):{e}"
            ) from e
        if not isinstance(translated_parsed, dict):
            raise AIProviderError(
                f"译文 JSON 顶层非对象(module={module};翻译指令要求同构 JSON)")
        _assert_json_structural_identity(source_parsed, translated_parsed)
        return
    if module in _TRANSLATE_COMPAT_MODULES:
        src_chapters = _count_chapter_titles(source_interpretation)
        tgt_chapters = _count_chapter_titles(translated)
        if src_chapters != tgt_chapters:
            raise AIProviderError(
                f"合盘译文章节数漂移(原文 {src_chapters} 章 → 译文 "
                f"{tgt_chapters} 章;翻译指令要求章数不变)")
        for name in (name_a, name_b):
            if name and name in source_interpretation and name not in translated:
                raise AIProviderError(
                    f"合盘译文丢失两人称呼({name!r} 在原文出现,译文中缺失;"
                    f"翻译指令要求名字原样保留)")
        return
    if module == "daily_fortune":
        # daily 五键 JSON 同构(键集合相等,字符串值允许变——翻译本体);同构之外再跑
        # 五键非空校验(防空串译文,与 /api/interpret 的 _validate_daily_fortune_json 同口径)。
        source_parsed = _parse_daily_source_interpretation(source_interpretation)
        try:
            translated_parsed = json.loads(_strip_code_fences(translated))
        except json.JSONDecodeError as e:
            raise AIProviderError(
                f"译文非合法 JSON(module=daily_fortune,疑似截断或格式违约):{e}"
            ) from e
        if not isinstance(translated_parsed, dict):
            raise AIProviderError(
                "译文 JSON 顶层非对象(module=daily_fortune;"
                "翻译指令要求同构 JSON)")
        _assert_json_structural_identity(source_parsed, translated_parsed)
        _validate_daily_fortune_json(module, translated)
        return
    # 白名单(schema TRANSLATE_MODULES)外的 module 到不了这里;显式暴露而非静默跳过
    raise RuntimeError(
        f"_assert_translation_fidelity: module={module!r} 不在已实现的翻译"
        f"保真校验范围(需补实现,TRANSLATE_MODULES 与本函数失同步)")
