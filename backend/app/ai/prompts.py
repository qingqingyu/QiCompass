"""AI 命书 prompt 模板 + 渲染 + 字段校验。

模板文件化于 prompts/{lang}/:daily_fortune / compatibility_free / _paid 与
v1 prompt 系统 8 个模板(M0-M7,设计源 bazi-prompt-system-v1.md §2-3)。

模板正文只存一份:backend/app/ai/prompts/{zh,zh-hant,en}/{module}_v{version}.md
(本文件不再保留内联副本)。改模板时必须 bump 对应 PROMPT_VERSIONS,否则老用户拿到旧解读
(老 key 永不命中,老条目自然死,不主动删);版本历史见 prompts/CHANGELOG.md。

诚实降级不走 render-time suffix:从格约束以静态条款写在 v1 模板里(从格命中时
chart_builder 把 useful_god_candidates=[],m1-m6 条款据此触发,m7 不接盘面、凭上游结论
声明触发);时辰未知走 daily_fortune 的模板变体(见 render_prompt 与
_DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS),设计见 docs/时辰未知-slices/S09。
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

from ..errors import InvalidInputError
from ..models.interpret import CHAPTER_MODULES
from ..module_registry import MODULES

logger = logging.getLogger(__name__)

# ---------- 外部模板文件根目录 ----------
# 结构:prompts/{lang}/{module}_v{version}.md
# i18n 决策 4(方案 B):模板/代码分离,加语言只加目录,git diff 清晰。
# 已全部文件化(遗留 alias 模块已删除,TASK-30.6)。
PROMPTS_DIR = Path(__file__).parent / "prompts"


# ---------- prompt 版本号(改模板/换模型时 bump)----------
# 本模块是 PROMPT_VERSIONS 的单一事实源,路由层从此处导入;bump 后客户端本地缓存按
# prompt_version 隔离自动失效。voice 规范见 bazi-app-design-doc.md §AI Voice。
#
# 改模板 = git mv 三语 prompts/{zh,zh-hant,en}/{module}_v{N}.md → _v{N+1}.md 后改正文 + bump 下面的版本号
# + 在 prompts/CHANGELOG.md 对应小节记一条。各版本的历史与动机只在 CHANGELOG 里,
# 这里每行只留一句当前版本说明。
PROMPT_VERSIONS: dict[str, int] = {
    "compatibility_free": 9,    # 合盘免费 2 章;写法与 _paid 同一份;v9 整份重写成平常话(先说人会怎么做,五行点到)
    "compatibility_paid": 9,    # 合盘付费 4 章;v9 同上,未来三年直接给「谁顺谁费力」
    "daily_fortune": 8,         # 每日运势 JSON 五段;v8 去 AI 味(主句与各段不写术语);unknown_hour 变体共用此版本号
    "daily_ask": 5,             # 问事(踩盘问答),上下文由端点组装;v5 去 AI 味(写给不懂命理的人,正文不写术语)
    "daily_fortune_image": 3,   # 每日运势插画:无 .md 模板(image_prompt.py 拼装),版本只用于缓存键
    # M0–M7:2026-12-24 八章一起重写成「写给熟人的信」,共用同一份开头(写法 / 不能写 / 格式);
    # 2026-12-25 按实测再改一轮:上游只传名字与依据(condense_chain_fields),句式不再一律「你怎么做」
    "m0_structure": 15,         # 免费:识别主线结构 + 产 structure_fingerprint
    "m1_talent": 10,            # 免费:天赋能力(innate/trained/defensive + one_leverage)
    "m2_high_low": 11,          # 付费:高配/低配 + 阈值(环境/信念/觉察)
    "m3_system": 10,            # 付费:人生系统模式(运行模式/失效环境/理想结构)
    "m4_health": 10,            # 付费:健康续航(需 age + current_concern)
    "m5_wealth": 9,             # 付费:财富结构(需 assets_summary + preference)
    "m6_dynamics": 9,           # 付费:结构动力学高阶(能量路径/杠杆/易损点/升级路径)
    "m7_manual": 9,             # 付费:落地手册(true_leverage + 90 天行动)
    "translate": 4,             # 翻译端点专用:不进 REQUIRED_FIELDS,渲染走 translate 端点自建函数
}


# ---------- 每日运势 ----------
# 模板文件:prompts/zh/daily_fortune_v{version}.md(中文版)与
# prompts/en/daily_fortune_v{version}.md(英文版,术语用 Joey Yap 体系),版本取 PROMPT_VERSIONS。
# 输出 JSON 五段(headline/work/relationships/energy/reminder);模板内 JSON 大括号 {{ }}
# 转义(format_map 还原);喜忌约束为条件式(喜忌为空——从格/时辰未知——不再声称
# "喜忌已给出")。时辰未知降级变体 daily_fortune_unknown_hour_v{version}.md 由
# render_prompt 按 context 切换(见其 docstring)。

# ---------- v1 prompt 系统(设计源 bazi-prompt-system-v1.md)----------
# 8 个模块(m0_structure … m7_manual)的模板只存 .md 文件;链式调用:M0 产
# structure_fingerprint → M1-M7 各自带 parent_fingerprint 注入。
# 注:v1 模板里 JSON schema 的大括号全部用 {{ }} 转义,str.format_map 会
# 自动还原为单花括号。占位符({chart}/{structure_fingerprint} 等)走老路径,
# render_prompt 不需要分流,_StrictFormatDict 已覆盖缺失守卫。

# M0 v9 示例句防抄袭清单(evalkit L2 check_example_plagiarism 消费)。
# 来源:m0_structure_v9 模板【写法示范】的独特短语 + 共享 header ✓ 示例句
# (v10 写法示范 leak 句加「某某运」括注占位,占位短语照抄=照抄示例,故
# 一并登记);三语各列(输出语言与示例语言同文即命中)。**模板改示例时
# 必须同步改本表**——漏登记 = 抄袭检测漏报;多登记 = 把正常措辞误判成
# 抄袭。(v11 leak 示例改三段结构但短语未变,本表不动。)(v13 示范句占位符
# 化,「能跑的版本/从零到一的时刻/路线和餐厅」等短语已不在模板中——保留
# 用于检出既有缓存与旧版本输出的照抄,勿删;【】骨架不是示例句,不登记。)
M0_V9_EXAMPLE_PHRASES: tuple[str, ...] = (
    # zh / zh-hant 共享 header ✓ 示例(「先做出一个能跑的版本」)
    "能跑的版本",
    # zh 写法示范(zh-hant 同形条目不再重复列)
    "想到就做的作品型", "做完才换", "路线和餐厅", "从零到一的时刻",
    "某某运",
    # zh-hant 写法示范(繁体字形变体)
    "做完才換", "路線和餐廳", "從零到一的時刻", "某某運",
    # en 写法示范 + 共享 header ✓ 示例
    "a working version running", "act-first maker",
    "finish before switching", "the route and the restaurant",
    "color inside the lines", "such-and-such pillar",
)


# ---------- 模板注册表 ----------

# 合盘 module 全集:render_prompt 的 name_* setdefault 兜底与 api/interpret/compat_postprocess.py 的
# 合盘后置处理(A/B 替换 + 干支观测)共用此单一事实源。= 注册表 family="compat" 的模块
# (合盘 context 是两盘合参,请求须带 birth_b / compat_context)。
COMPATIBILITY_MODULES: frozenset[str] = frozenset(m.name for m in MODULES if m.family == "compat")


# 注:compatibility_free / compatibility_paid 共用同一份字段清单(共享 header)
_COMPATIBILITY_REQUIRED_FIELDS = [
    "context_label",
    "gender_a", "city_a", "birth_a", "day_master_a",
    "day_master_strength_a", "favorable_a",
    "year_a", "month_a", "day_a", "hour_a", "element_balance_a",
    "gender_b", "city_b", "birth_b", "day_master_b",
    "day_master_strength_b", "favorable_b",
    "year_b", "month_b", "day_b", "hour_b", "element_balance_b",
    "five_elements_assessment", "day_master_relation",
    "zodiac_match", "branch_harmony",
    "synced_fortune_table",
]

# 每日运势盘面字段清单(daily_fortune 与 daily_ask 共用)
_DAILY_FORTUNE_REQUIRED_FIELDS = [
    "day_master", "day_master_element", "day_master_strength",
    "favorable_elements", "unfavorable_elements",
    "date", "lunar_date",
    "day_pillar", "day_stem", "day_stem_element",
    "day_branch", "day_branch_element",
    "day_relation", "day_chong",
    "hour_pillars_with_relations",
    "huangli_yi", "huangli_ji",
]

# 时辰未知降级按 context 分字段集(docs/时辰未知-slices/S09):
# - day_master_strength == "unknown_hour"(引擎输出)时,validate_context 对这 3 个喜忌类/时柱类
#   字段免检——放宽集与降级模板 daily_fortune_unknown_hour 的占位符严格一致(校验放宽的字段
#   恰好是降级模板不引用的字段,不会出现「校验通过但渲染 KeyError」的断链)
# - REQUIRED_FIELDS 注册表本身保持 known-hour 全集不变:check_prompt_sync 以此校验三边 builder
#   覆盖 known-hour 契约(iOS builder 对缺柱发占位,键全量)
_DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS: tuple[str, ...] = (
    "favorable_elements", "unfavorable_elements", "hour_pillars_with_relations",
)

REQUIRED_FIELDS: dict[str, list[str]] = {
    "compatibility_free": _COMPATIBILITY_REQUIRED_FIELDS,
    "compatibility_paid": _COMPATIBILITY_REQUIRED_FIELDS,
    "daily_fortune": _DAILY_FORTUNE_REQUIRED_FIELDS,
    # daily_ask 与 daily_fortune 共用同一份盘面字段清单(同引用同一 list 对象,永不分叉);
    # ask 专属字段(daily_interpretation / ask_conversation / user_question / ask_mode_note)是
    # **服务端注入**的渲染负载,不进本清单——iOS builder 不产这些键,进清单会让
    # check_prompt_sync 误报 FAIL。端点对 ask 专属字段另行显式校验。
    "daily_ask": _DAILY_FORTUNE_REQUIRED_FIELDS,
    # v1 prompt 系统:链式注入字段都是 JSON 字符串(标量 str),由服务端从上一级 M 的
    # 缓存行 JSON 输出里取出后塞进 context(D4 B1;客户端只回传 parent_fingerprint 提示);
    # chart = json.dumps(snapshot_dict, ensure_ascii=False, indent=2)。
    # 各模块注入集的演化见 prompts/CHANGELOG.md;iOS 镜像 = ModuleID.requiredChainFields
    # (tools/check_prompt_sync.py ③ 锁相等),上游全集见 api/interpret/server_context.py 的
    # _CHAPTER_UPSTREAMS。
    "m0_structure": ["chart"],
    "m1_talent": ["chart", "structure_fingerprint", "main_axis", "core_loop"],
    # 走查按现役模板重渲染上游行时,context 恒为超集(模板 format_map 忽略多余键),
    # 渲染字节不变 → 存量链不因字段集变化而 409(旧版本行不重渲染,直接排除,见 D2)。
    "m2_high_low": ["chart", "structure_fingerprint", "core_loop",
                     "innate", "defensive"],
    "m3_system": ["chart", "structure_fingerprint", "main_axis",
                   "core_loop", "innate", "threshold"],
    "m4_health": ["chart", "structure_fingerprint", "innate",
                   "age", "current_concern"],
    "m5_wealth": [
        "chart", "structure_fingerprint", "innate", "ideal_life_structure",
        "assets_summary", "preference",
    ],
    "m6_dynamics": [
        "chart", "structure_fingerprint", "core_loop",
        "innate", "defensive", "threshold",
    ],
    # M7 不传 chart:基于 M1-M6 结论的总结,不再读盘
    "m7_manual": [
        "one_leverage", "switch_actions",
        "environment_checklist", "leverage",
    ],
}


# ---------- v1 链式字段规范化 ----------

# 链式字段 → 产出模块(镜像 iOS DeepAnalysisViewModel.extractChainFields 的
# switch 分支与各模板「产 X 供 Y 链式注入」注释)。只登记被下游
# REQUIRED_FIELDS 消费的字段(M1 的 trained 无人消费,不进表)。
CHAPTER_CHAIN_PRODUCER: dict[str, str] = {
    "structure_fingerprint": "m0_structure",
    "main_axis": "m0_structure",
    "core_loop": "m0_structure",
    "innate": "m1_talent",
    "defensive": "m1_talent",
    "one_leverage": "m1_talent",
    "threshold": "m2_high_low",
    "switch_actions": "m2_high_low",
    "ideal_life_structure": "m3_system",
    "environment_checklist": "m3_system",
    "leverage": "m6_dynamics",
}


def canonicalize_chain_fields(module: str, context: dict) -> dict:
    """v1 模块 context 的链式字段规范化(dict/list → canonical JSON)。

    非合法 JSON 的链式字段值原样保留(渲染层照常嵌入;其源键将无法重建,
    翻译防伪自然拒绝——宽松生成、严格翻译)。非 v1 模块原样返回。
    规范化是幂等的:canonical 形态再规范化不变。

    放在渲染层而非 API 层:prompt_hash 的单一决定点是 render_prompt,只做在
    API 层时,evalkit 等直调 render_prompt 的调用方渲染出的 prompt 会与线上字节
    不一致(链字段以各自的序列化形态直入模板),prompt 回归守护栏覆盖不到线上
    真实形态。
    """
    if module not in CHAPTER_MODULES:
        return context
    canonical = dict(context)
    for name in CHAPTER_CHAIN_PRODUCER:
        value = canonical.get(name)
        if not isinstance(value, str):
            continue
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, RecursionError):
            # RecursionError:深嵌套值(≤4096 字符即可超解析递归上限)按「不可解析」
            # 同款处理——本函数先于 validate_context 执行,不捕获会让滥用负载打出 500。
            continue
        if isinstance(parsed, (dict, list)):
            canonical[name] = json.dumps(
                parsed, sort_keys=True, ensure_ascii=False,
                separators=(",", ":"))
    return canonical


# 上游章节的链字段进下游 prompt 时只留哪些键(去 AI 味,2026-12-25)。
#
# 原来整份塞给下游,里面有写给收信人的成句正文。DeepSeek 照着抄:现行模板 20 盘实测,每本书
# 平均 16 对跨章近似重复句、24 个在三章以上反复出现的长短语,模板里写「别照抄」压不住。只给
# 下游「叫什么名字、依据是什么」,没有句子可抄,跨章重复降了八成以上(数字与做法见
# prompts/CHANGELOG.md 共享一节)。
#
# 值 = 要留的键;嵌套对象再写一层;列表逐项应用。没登记的链字段原样给下游:
# - structure_fingerprint 本来就只给后面的章节当依据,不给对方看
# - one_leverage 是一段字符串,M7 的从格条款要看里面那句「本盘不入常格」
# - switch_actions / environment_checklist 给 M7 是为了避开已经说过的事,要看原文才避得开
# - ideal_life_structure 只有四句正文,没有名字可留,M5 要跟它对得上
_CHAIN_PROMPT_KEYS: dict[str, tuple[str, ...] | dict[str, tuple[str, ...]]] = {
    "main_axis": ("dominant", "secondary", "latent", "evidence"),
    "core_loop": ("from", "to", "driver"),
    "innate": ("name", "evidence"),
    "defensive": ("name", "evidence"),
    "threshold": {"belief": ("limiting_belief",)},
    "leverage": ("point", "output"),
}


def _pick_keys(node: object, keep: tuple[str, ...] | dict[str, tuple[str, ...]]) -> object:
    """按 keep 只留指定键;列表逐项处理,标量原样返回。"""
    if isinstance(node, list):
        return [_pick_keys(item, keep) for item in node]
    if not isinstance(node, dict):
        return node
    if isinstance(keep, dict):
        return {k: _pick_keys(node[k], sub) for k, sub in keep.items() if k in node}
    return {k: node[k] for k in keep if k in node}


def condense_chain_fields(context: dict) -> dict:
    """链字段只留 _CHAIN_PROMPT_KEYS 登记的键(结论名与依据),返回新 dict。

    只影响进 prompt 的文字:缓存行、下发给客户端的正文、长度校验看的都还是完整字段。
    形态不合契约的值原样给下游,不悄悄丢内容:不是 JSON 的字符串、登记的键一个都不在的对象。
    幂等:精简过的值再精简不变。
    """
    condensed = dict(context)
    for name, keep in _CHAIN_PROMPT_KEYS.items():
        value = condensed.get(name)
        if not isinstance(value, str):
            continue
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, RecursionError):
            continue    # 与 canonicalize_chain_fields 同一口径:不可解析的值原样嵌入
        if not isinstance(parsed, (dict, list)):
            continue
        picked = _pick_keys(parsed, keep)
        if any(picked) if isinstance(picked, list) else picked:
            condensed[name] = json.dumps(
                picked, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return condensed


class _StrictFormatDict(dict):
    """str.format_map 的字典:缺失 key 时抛清晰 KeyError(不静默填空)。"""

    def __missing__(self, key: str) -> str:  # type: ignore[override]
        raise KeyError(f"prompt 模板占位符 {{{key}}} 在 context 中缺失")


# context 字段长度上限。context 的盘面部分自 D4 B1 起由服务端组装,但链字段(LLM 输出
# 缓存行)、M4/M5 用户输入、合盘称呼仍是外部文本进 prompt——无上限 = 10KB 注入文本
# 照单全收(客户端组装时代 PoC 实证)+ prompt 膨胀 DoS 面,上限表照旧把关。
# 分档:默认 4096;结构化大字段单独放宽(合法值量级 + 余量)。
_FIELD_CHAR_LIMITS: dict[str, int] = {
    "chart": 65536,                    # v1 完整命盘 JSON(嵌套结构,~10-20 倍余量)
    "synced_fortune_table": 16384,     # 3 行流年同步
    "hour_pillars_with_relations": 16384,  # 12 时辰条
    "shensha_list": 8192,              # ≤20 条神煞
    # daily_ask 专属字段(服务端注入;validate_context 的「额外 key 全量扫描」按此上限拦超长负载)
    "user_question": 200,              # 一条提问,8-16 字候选口径 + 手打余量
    "daily_interpretation": 4096,      # 今日解读五段(JSON 原文或确定性降级文本)
    # 最近几轮问答(端点 _build_conversation 截断后注入):档 = 注入窗最坏值——
    # 末 6 轮 × (2000 字/轮 + 2 字角色前缀) + 5 换行 = 12017,取整 12KB;低于此值会让
    # 完全遵守 history 契约的客户端撞 422(输入契约与长度档自相矛盾)。
    # 改 _INJECT_TURNS / 轮文本上限须同步重推此值。
    "ask_conversation": 12288,
    "ask_mode_note": 300,              # 首问/重复问指令(端点拼装)
}
_DEFAULT_FIELD_CHAR_LIMIT = 4096
# context 总量上限(含未注册的额外 key:防垃圾键绕过单字段档)
_CONTEXT_TOTAL_CHAR_LIMIT = 131072


def field_within_char_limit(field: str, value: str) -> bool:
    """单字段长度预检,与 validate_context 同一张上限表(链行选行时的坏行剪枝用)。"""
    return len(value) <= _FIELD_CHAR_LIMITS.get(field, _DEFAULT_FIELD_CHAR_LIMIT)


def validate_context(module: str, context: dict) -> None:
    """渲染前显式校验必填字段 + 值类型 + 字段长度上限。

    Args:
        module: 注册到 REQUIRED_FIELDS 的任一 module
        context: prompt 渲染负载

    Raises:
        InvalidInputError(422): 缺字段或值类型非法(非标量)或超长,
            message 含详情
        ValueError: module 未注册(代码 bug,非用户错误)

    daily_fortune / daily_ask 特例:
    context.day_master_strength == "unknown_hour" 时喜忌类/时柱类字段
    免检(两模板均不引用;见 _DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS)。
    """
    if module not in REQUIRED_FIELDS:
        raise ValueError(f"未知 module: {module}(代码 bug,需注册到 REQUIRED_FIELDS)")
    required = REQUIRED_FIELDS[module]
    # 时辰未知降级:unknown_hour context 不再要求喜忌类/时柱类字段(降级模板无这些占位符;
    # iOS 对缺柱发占位,字段在也不会被渲染引用)。daily_ask 共用同款放宽:模板只引用放宽集
    # 内字段,unknown_hour 盘同一模板可渲染。
    if (module in ("daily_fortune", "daily_ask")
            and context.get("day_master_strength") == "unknown_hour"):
        required = [f for f in required
                    if f not in _DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS]
    missing = [f for f in required if f not in context]
    if missing:
        raise InvalidInputError(
            f"prompt 渲染缺字段:{missing}(module={module})")
    # 值类型校验:str.format_map 会对非字符串值调 str(),dict/list 会污染 prompt
    # (如 ["a","b"] → "['a', 'b']")。只允许标量类型。
    for field in required:
        value = context[field]
        if not isinstance(value, (str, int, float, bool)):
            raise InvalidInputError(
                f"prompt 渲染字段 {field} 类型非法:{type(value).__name__},"
                f"期望 str/int/float/bool(module={module})")
    # 长度上限:必填 + 额外 key 全量扫描(额外 key 虽不进 prompt,仍占请求体与内存;总量档兜底)。
    # 非字符串值(list/dict 等额外 key)按 JSON 序列化长度计入总量——否则可塞几 MB 嵌套垃圾
    # 字段绕过总量档。
    total = 0
    for field, value in context.items():
        if isinstance(value, str):
            total += len(value)
            limit = _FIELD_CHAR_LIMITS.get(field, _DEFAULT_FIELD_CHAR_LIMIT)
            if len(value) > limit:
                raise InvalidInputError(
                    f"context 字段 {field} 长度 {len(value)} 超上限 {limit}"
                    f"(module={module};疑似注入/滥用负载)")
        elif isinstance(value, (list, dict)):
            try:
                total += len(json.dumps(value, ensure_ascii=False))
            except RecursionError:
                # 嵌套过深:json.dumps 触 Python 递归上限,量长度必然再递归;
                # 直接判 422(恶意/滥用负载),不回 500。
                raise InvalidInputError(
                    f"context 字段 {field} 嵌套过深(module={module};"
                    f"疑似注入/滥用负载)")
            except (TypeError, ValueError):
                # 不可序列化值按 str 长度计(请求体 JSON 通常到不了这里)
                total += len(str(value))
        else:
            total += len(str(value))
    if total > _CONTEXT_TOTAL_CHAR_LIMIT:
        raise InvalidInputError(
            f"context 总长度 {total} 超上限 {_CONTEXT_TOTAL_CHAR_LIMIT}"
            f"(module={module})")


@lru_cache(maxsize=None)
def _load_template(module: str, language: str, version: int) -> str:
    """加载模板并内存缓存。

    i18n 决策 4(方案 B):模板存外部 Markdown 文件,按 (module, language, version) 寻址。

    文件不存在时**显式抛 FileNotFoundError**(绝不静默 fallback 到另一语言,
    避免英文 prompt 误用中文模板)。

    Args:
        module: 注册到 PROMPT_VERSIONS 的任一 module
        language: "zh" / "zh-hant" / "en"
        version: prompt_version 数字

    Returns:
        模板字符串(含 {xxx} 占位符,由 str.format_map 填充)

    Raises:
        FileNotFoundError: 模板文件缺失
    """
    primary_path = PROMPTS_DIR / language / f"{module}_v{version}.md"
    if primary_path.exists():
        return primary_path.read_text(encoding="utf-8")
    raise FileNotFoundError(
        f"prompt 模板缺失: module={module!r} language={language!r} version=v{version}"
        f"(需在 prompts/{language}/{module}_v{version}.md 补齐)"
    )


def render_prompt(module: str, context: dict, language: str = "zh") -> str:
    """渲染 prompt:先校验必填字段,按 language 加载模板,再 str.format_map 填充。

    模板只取 PROMPT_VERSIONS[module] 的现役版本(目录里也只保留现役文件,D2,
    2026-12-04):旧版本缓存行无从重渲染,链字段选行时直接排除。

    daily_fortune 命中 "unknown_hour" 时**整体切换**到降级模板变体
    daily_fortune_unknown_hour_v{version}.md(S09:日柱×流日为轴,数据块
    无喜忌栏/12 时辰段——数据不进 prompt,不是靠指令压制;变体与主模板
    共用 PROMPT_VERSIONS["daily_fortune"] 版本号,缓存按 prompt_hash 分叉)。

    v1 prompt 系统(M0-M7)模板内含 JSON schema 大括号,已用 {{ }} 转义,
    format_map 会自动还原为单花括号;占位符({chart} / {structure_fingerprint}
    等)与老模板共用同一渲染路径,无需分流。

    Args:
        module: 注册到 PROMPT_VERSIONS 的任一 module(模板文件化于
            prompts/{language}/)
        context: prompt 渲染负载(必须含 REQUIRED_FIELDS[module] 所有字段)
        language: 目标语言代码(默认 "zh" 向后兼容;i18n 决策 9)

    Returns:
        完整 provider-neutral prompt 字符串(目标语言)

    Raises:
        FileNotFoundError: 目标 language 的模板文件缺失(无 fallback)
        InvalidInputError: context 缺字段或值类型非法
        ValueError: module 未注册
    """
    # v1 链式字段规范化收口:render_prompt 是 prompt_hash 的单一决定点,规范化若只留在
    # API 层,直调本函数的调用方(evalkit / 翻译防伪链重建)渲染出的 prompt 会与线上字节
    # 不一致。幂等;API 层(_prepare_prompt_and_key)先规范化后校验的既有次序不变(长度校验看
    # canonical 形态),此处二次应用是无害 no-op;浅拷贝防污染调用方 dict。
    if module in CHAPTER_MODULES:
        context = canonicalize_chain_fields(module, context)
    validate_context(module, context)
    # 精简放在校验之后(校验看完整字段),也收在本函数里:线上生成、翻译源链重建与评测机都从
    # 这里渲染,三处的 prompt 字节才一致。
    if module in CHAPTER_MODULES:
        context = condense_chain_fields(context)
    # 合盘名字注入:name_a/name_b 是**可选扩展字段**,不进 REQUIRED_FIELDS;缺失时 setdefault
    # 兜底 "A"/"B",保证模板的 {name_a}/{name_b} 占位符总能渲染(不兜底 → _StrictFormatDict
    # KeyError → 500)。check_prompt_sync 口径:iOS builder 发的 name_* 属允许的扩展字段
    # (WARN 不 FAIL)。浅拷贝防污染调用方 dict。
    if module in COMPATIBILITY_MODULES:
        context = dict(context)
        context.setdefault("name_a", "A")
        context.setdefault("name_b", "B")
    version = PROMPT_VERSIONS[module]
    # 时辰未知降级:daily_fortune 的 unknown_hour context 整体切降级模板变体
    # (日柱×流日十神关系为轴;喜忌栏/12 时辰段数据块不进 prompt)。
    # 变体不在 REQUIRED_FIELDS 注册——它只是主 module 的另一个渲染面,共用主 module 的
    # 版本号与校验契约;缺文件显式抛 FileNotFoundError(无 fallback,变体只有文件这一种载体)。
    if (module == "daily_fortune"
            and context.get("day_master_strength") == "unknown_hour"):
        template = _load_template("daily_fortune_unknown_hour", language, version)
    else:
        template = _load_template(module, language, version)
    # str.format_map 用 _StrictFormatDict:即使 validate_context 漏了某个字段
    # (模板有占位符但 REQUIRED_FIELDS 没列),也会抛清晰 KeyError 而非静默填空
    return template.format_map(_StrictFormatDict(context))
