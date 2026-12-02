"""AI 命书 prompt 模板 + 渲染 + 字段校验。

模板文件化于 prompts/{lang}/:daily_fortune / compatibility_free / _paid 与
v1 prompt 系统 8 个模板(M0-M7,设计源 bazi-prompt-system-v1.md §2-3)。

模板正文只存一份:backend/app/ai/prompts/{zh,zh-hant,en}/{module}_v{version}.md
(本文件不再保留内联副本)。改模板时必须 bump 对应 PROMPT_VERSIONS,否则老用户拿到旧解读
(老 key 永不命中,老条目自然死,不主动删);版本历史见 prompts/CHANGELOG.md。

从格/时辰未知的诚实降级:v1 prompt 系统不走 render-time suffix——从格约束以
静态条款写在模板里(m0 自 v7 数据口径节、m1-m7 自 v13 从格盘条款),从格
命中时 chart_builder 把 useful_god_candidates=[],m1-m6 条款据此触发,m7
不接盘面凭上游结论声明触发(老的 bazi_deep render-time suffix 已随遗留
模块删除,TASK-30.6)。

时辰未知诚实降级(S09,daily_fortune,镜像 S06 换轨思路但走模板变体而非 suffix):
- context day_master_strength == "unknown_hour"(S01 引擎输出)时,daily_fortune
  改载降级模板变体 daily_fortune_unknown_hour_v{version}.md(zh/en 双语):
  日柱×流日十神关系(日主 vs 当日干支)为叙事轴 + 诚实明示「基于日柱推演,
  时辰与喜忌维度需准确出生时刻」;喜忌栏与 12 时辰段**整体删除**(不是靠
  指令压制,数据块不进 prompt);禁止 LLM 自推喜忌
- REQUIRED_FIELDS 按 context 分字段集:unknown_hour context 不再要求
  favorable_elements / unfavorable_elements / hour_pillars_with_relations
  (放宽集与降级模板占位符严格一致);正常 context 语义不变(仍 17 字段)
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

from ..errors import InvalidInputError
from ..models.interpret import V1_MODULES
from ..module_registry import MODULES

logger = logging.getLogger(__name__)

# ---------- 外部模板文件根目录 ----------
# 结构:prompts/{lang}/{module}_v{version}.md
# i18n 决策 4(方案 B):模板/代码分离,加语言只加目录,git diff 清晰。
# 已全部文件化(遗留 alias 模块已删除,TASK-30.6)。
PROMPTS_DIR = Path(__file__).parent / "prompts"


# ---------- prompt 版本号(改模板/换模型时 bump)----------
# 本模块是 PROMPT_VERSIONS 的单一事实源,路由层从此处导入
# 2026-08-01 grill-me 决策:bump 全部 1→2,V2 引入 Medium / Medium-deep voice
# (短句节奏 + 直言 actionable + 每段聚焦一个洞察),老 iOS 本地缓存按
# prompt_version 隔离自动失效。详见 bazi-app-design-doc.md §AI Voice 规范。
#
# 改模板 = 新建三语 prompts/{zh,zh-hant,en}/{module}_v{N+1}.md + bump 下面的版本号
# + 在 prompts/CHANGELOG.md 对应小节记一条。各版本的历史与动机只在 CHANGELOG 里,
# 这里每行只留一句当前版本说明。
PROMPT_VERSIONS: dict[str, int] = {
    "compatibility_free": 6,    # 合盘免费 2 章;与 _paid 共用 header
    "compatibility_paid": 6,    # 合盘付费 4 章
    "daily_fortune": 7,         # 每日运势 JSON 五段;unknown_hour 变体共用此版本号
    "daily_ask": 3,             # 问事(踩盘问答),上下文由端点组装
    "daily_fortune_image": 3,   # 每日运势插画:无 .md 模板(image_prompt.py 拼装),版本只用于缓存键
    "m0_structure": 13,         # 免费:识别主线结构 + 产 structure_fingerprint
    "m1_talent": 7,             # 免费:天赋能力(innate/trained/defensive + one_leverage)
    "m2_high_low": 8,           # 付费:高配/低配 + 阈值(环境/信念/觉察)
    "m3_system": 8,             # 付费:人生系统模式(运行模式/失效环境/理想结构)
    "m4_health": 8,             # 付费:健康续航(需 age + current_concern)
    "m5_wealth": 7,             # 付费:财富结构(需 assets_summary + preference)
    "m6_dynamics": 7,           # 付费:结构动力学高阶(能量路径/杠杆/易损点/升级路径)
    "m7_manual": 7,             # 付费:落地手册(true_leverage + 90 天行动)
    "translate": 4,             # 翻译端点专用:不进 REQUIRED_FIELDS,渲染走 translate 端点自建函数
}


# ---------- 每日运势 ----------
# 模板文件:prompts/zh/daily_fortune_v{version}.md(中文版)与
# prompts/en/daily_fortune_v{version}.md(英文版,术语用 Joey Yap 体系),版本取 PROMPT_VERSIONS
# v4(2026-09-30 BP 评审 S6):输出散文 → JSON 五段(headline/work/relationships/
# energy/reminder,总 90-130 字);模板内 JSON 大括号 {{ }} 转义(format_map 还原)。
# v3(S09):喜忌约束改条件式(喜忌为空——从格/时辰未知——不再声称"喜忌已给出");
# 时辰未知降级变体 daily_fortune_unknown_hour_v{version}.md(zh/en 双语,
# 日柱×流日为轴,数据块无喜忌栏/12 时辰段),由 render_prompt 按 context 切换。
# T1a(2026-09-22)已迁 compatibility_free/paid;alias 4 个遗留模块
#   (bazi_deep×3 + compatibility)已于 TASK-30.6(2026-12-02)删除——
#   App 未上线无外部调用方,promo 侧冻结于 tmp/promo-site/legacy_prompts.py。

# ---------- v1 prompt 系统(Stage 5,设计源 bazi-prompt-system-v1.md)----------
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

# 合盘 module 全集:render_prompt 的 name_* setdefault 兜底与 api/interpret.py 的
# 合盘后置处理(A/B 替换 + 干支观测)共用此单一事实源。= compat token 族的模块
# (两者是同一件事:合盘 context 就是两盘合参、按 compat 族签发 token)。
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

# 每日运势盘面字段清单(daily_fortune 与 daily_ask 共用,S4b 2026-10-25)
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

# 时辰未知降级按 context 分字段集(S09,docs/时辰未知-slices/S09):
# - 降级可用集 = REQUIRED_FIELDS["daily_fortune"] 去掉下面 3 个喜忌类/时柱类字段
#   (日柱×流日叙事只需 day_master / day_pillar / day_relation 等日柱轴心字段)
# - day_master_strength == "unknown_hour"(S01 引擎输出)时,validate_context
#   对这 3 个字段免检——放宽集与降级模板 daily_fortune_unknown_hour 的占位符
#   严格一致(校验放宽的字段恰好是降级模板不引用的字段,不会出现「校验通过
#   但渲染 KeyError」的断链)
# - REQUIRED_FIELDS 注册表本身保持 known-hour 全集不变:check_prompt_sync 以此
#   校验三边 builder 覆盖 known-hour 契约(iOS S05 builder 对缺柱发占位,键全量)
_DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS: tuple[str, ...] = (
    "favorable_elements", "unfavorable_elements", "hour_pillars_with_relations",
)

REQUIRED_FIELDS: dict[str, list[str]] = {
    "compatibility_free": _COMPATIBILITY_REQUIRED_FIELDS,
    "compatibility_paid": _COMPATIBILITY_REQUIRED_FIELDS,
    "daily_fortune": _DAILY_FORTUNE_REQUIRED_FIELDS,
    # daily_ask(S4b 2026-10-25)与 daily_fortune 共用同一份盘面字段清单
    # (同引用同一 list 对象,永不分叉);ask 专属字段(daily_interpretation /
    # ask_conversation / user_question / ask_mode_note)是**服务端注入**的
    # 渲染负载,不进本清单——iOS builder 不产这些键,进清单会让
    # check_prompt_sync 误报 FAIL。端点对 ask 专属字段另行显式校验。
    "daily_ask": _DAILY_FORTUNE_REQUIRED_FIELDS,
    # v1 prompt 系统(Stage 5):链式注入字段都是 JSON 字符串(标量 str),
    # 由客户端从上一级 M 的 JSON 输出里取出后塞进 context。
    # chart = json.dumps(snapshot_dict, ensure_ascii=False, indent=2)
    "m0_structure": ["chart"],
    "m1_talent": ["chart", "structure_fingerprint", "main_axis", "core_loop"],
    # v3(2026-10-10 L1 加粗链条)起 m2/m3/m4 的注入集加厚;iOS 镜像 =
    # ModuleID.requiredChainFields(tools/check_prompt_sync.py ③ 锁相等),
    # interpret.py _V1_SOURCE_WALK_DEPS(translate 走查层序)同步。
    # 兼容性:走查按行自身版本重渲染上游旧 v2 行时,context 恒为超集
    # (旧模板 format_map 忽略多余键),渲染字节不变 → 存量链不因字段集
    # 变化而 409;旧 App 发 v2 形态请求会 422 缺字段,需跟版(发版前无
    # 生产用户,可接受)。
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


# ---------- v1 链式字段规范化(2026-10-07 翻译防伪;2026-10-08 外评 #9 收口进本层) ----------

# 链式字段 → 产出模块(镜像 iOS DeepAnalysisViewModel.extractChainFields 的
# switch 分支与本文件各模板「产 X 供 Y 链式注入」注释)。只登记被下游
# REQUIRED_FIELDS 消费的字段(M1 的 trained 无人消费,不进表)。
V1_CHAIN_PRODUCER: dict[str, str] = {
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


def canonicalize_v1_chain_fields(module: str, context: dict) -> dict:
    """v1 模块 context 的链式字段规范化(dict/list → canonical JSON)。

    非合法 JSON 的链式字段值原样保留(渲染层照常嵌入;其源键将无法重建,
    翻译防伪自然拒绝——宽松生成、严格翻译)。非 v1 模块原样返回。
    规范化是幂等的:canonical 形态再规范化不变。

    2026-10-08 从 app/api/interpret.py 移入本层:prompt_hash 的单一决定点
    是 render_prompt,规范化只做在 API 层时,evalkit/spike 等直调
    render_prompt 的调用方渲染出的 prompt 与线上字节不一致(链字段以
    各自的序列化形态直入模板),prompt 回归守护栏覆盖不到线上真实形态
    ——收口进渲染层后所有调用方自动对齐。
    """
    if module not in V1_MODULES:
        return context
    canonical = dict(context)
    for name in V1_CHAIN_PRODUCER:
        value = canonical.get(name)
        if not isinstance(value, str):
            continue
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, RecursionError):
            # RecursionError:深嵌套值(≤4096 字符即可超解析递归上限)按
            # 「不可解析」同款处理——API 层本函数先于 validate_context 执行,
            # 不捕获会让滥用负载打出 500,绕过 validate_context 的
            # RecursionError→422 加固(2026-10-07 同日收口,勿回退)。
            continue
        if isinstance(parsed, (dict, list)):
            canonical[name] = json.dumps(
                parsed, sort_keys=True, ensure_ascii=False,
                separators=(",", ":"))
    return canonical


class _StrictFormatDict(dict):
    """str.format_map 的字典:缺失 key 时抛清晰 KeyError(不静默填空)。"""

    def __missing__(self, key: str) -> str:  # type: ignore[override]
        raise KeyError(f"prompt 模板占位符 {{{key}}} 在 context 中缺失")


# context 字段长度上限(2026-10-07 滥用收口):context 完全客户端提交,
# 无上限 = 10KB 注入文本照单全收(PoC 实证)+ prompt 膨胀 DoS 面。
# 分档:默认 4096;结构化大字段单独放宽(合法值量级 + 余量)。
_FIELD_CHAR_LIMITS: dict[str, int] = {
    "chart": 65536,                    # v1 完整命盘 JSON(嵌套结构,~10-20 倍余量)
    "synced_fortune_table": 16384,     # 3 行流年同步
    "hour_pillars_with_relations": 16384,  # 12 时辰条
    "shensha_list": 8192,              # ≤20 条神煞
    # daily_ask 专属字段(S4b 2026-10-25;服务端注入,validate_context 的
    # 「额外 key 全量扫描」按此上限拦超长负载)
    "user_question": 200,              # 一条提问,8-16 字候选口径 + 手打余量
    "daily_interpretation": 4096,      # 今日解读五段(v6 JSON 原文或确定性降级文本)
    # 最近几轮问答(端点 _build_conversation 截断后注入):档 = 注入窗最坏值
    # ——末 6 轮 × (2000 字/轮 + 2 字角色前缀) + 5 换行 = 12017,取整 12KB。
    # 低于此值(曾为 8192)会让「完全遵守 history 契约(≤20 轮 × ≤2000 字)」
    # 的客户端在 6 条长轮处撞 422——输入契约与长度档自相矛盾(2026-10-26
    # S4b 大 review 修正;改 _INJECT_TURNS / 轮文本上限须同步重推此值)
    "ask_conversation": 12288,
    "ask_mode_note": 300,              # 首问/重复问指令(端点拼装)
}
_DEFAULT_FIELD_CHAR_LIMIT = 4096
# context 总量上限(含未注册的额外 key:防垃圾键绕过单字段档)
_CONTEXT_TOTAL_CHAR_LIMIT = 131072


def validate_context(module: str, context: dict) -> None:
    """渲染前显式校验必填字段 + 值类型 + 字段长度上限。

    Args:
        module: 注册到 REQUIRED_FIELDS 的任一 module(老 8 + v1 8)
        context: prompt 渲染负载

    Raises:
        InvalidInputError(422): 缺字段或值类型非法(非标量)或超长,
            message 含详情
        ValueError: module 未注册(代码 bug,非用户错误)

    daily_fortune / daily_ask 特例(S09,daily_ask S4b 起共用):
    context.day_master_strength == "unknown_hour" 时喜忌类/时柱类字段
    免检(两模板均不引用;见 _DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS)。
    """
    if module not in REQUIRED_FIELDS:
        raise ValueError(f"未知 module: {module}(代码 bug,需注册到 REQUIRED_FIELDS)")
    required = REQUIRED_FIELDS[module]
    # S09 时辰未知降级:unknown_hour context 不再要求喜忌类/时柱类字段
    # (降级模板无这些占位符;iOS S05 对缺柱发占位,字段在也不会被渲染引用)。
    # daily_ask(S4b)共用同款放宽:模板只引用放宽集内字段,unknown_hour 盘
    # 同一模板可渲染。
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
    # 长度上限(2026-10-07):必填 + 额外 key 全量扫描(额外 key 虽不进
    # prompt,仍占请求体与内存;总量档兜底)。非字符串值(list/dict 等额外
    # key)按 JSON 序列化长度计入总量——否则可塞几 MB 嵌套垃圾字段绕过
    # 总量档(2026-10-07 review)。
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
                # 直接判 422(恶意/滥用负载),不回 500(2026-10-07 double review)。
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
    避免英文 prompt 误用中文模板;遗留 alias 的 zh 内联回落已随模块删除)。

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


def render_prompt(
    module: str, context: dict, language: str = "zh",
    prompt_version: int | None = None,
) -> str:
    """渲染 prompt:先校验必填字段,按 language 加载模板,再 str.format_map 填充。

    prompt_version(可选):覆盖 PROMPT_VERSIONS[module] 的当前值,按**指定
    版本**取模板。翻译防伪的 v1 上游链重建用(interpret.py)——上游缓存行
    可能落在早于当前版本的键下,须按行自身存储的版本重渲染才能逐字复原其
    prompt_hash;默认 None = 当前版本(全部既有调用方行为不变)。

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
        FileNotFoundError: 目标 language 的模板文件缺失(且非 zh 能 fallback)
        InvalidInputError: context 缺字段或值类型非法
        ValueError: module 未注册
    """
    # v1 链式字段规范化收口(2026-10-08 外评 #9):render_prompt 是 prompt_hash
    # 的单一决定点,规范化若只留在 API 层,直调本函数的调用方(evalkit/spike/
    # 翻译防伪链重建)渲染出的 prompt 会与线上字节不一致。幂等,API 层
    # (_prepare_prompt_and_key)先规范化后校验的既有次序不变(长度校验看
    # canonical 形态),此处二次应用是无害 no-op;浅拷贝防污染调用方 dict。
    if module in V1_MODULES:
        context = canonicalize_v1_chain_fields(module, context)
    validate_context(module, context)
    # 合盘名字注入(2026-09-27 A/B 代号修复):name_a/name_b 是**可选扩展字段**,
    # 不进 REQUIRED_FIELDS——老 iOS context 不带名字,此处 setdefault 兜底 "A"/"B",
    # 保证 v4 模板的 {name_a}/{name_b} 占位符在老客户端请求下也能渲染
    # (不兜底 → _StrictFormatDict KeyError → 500,老 App 合盘解读全挂)。
    # check_prompt_sync 口径:REQUIRED 未变,iOS builder 新增的 name_* 属允许的
    # 扩展字段(WARN 不 FAIL)。浅拷贝防污染调用方 dict。
    if module in COMPATIBILITY_MODULES:
        context = dict(context)
        context.setdefault("name_a", "A")
        context.setdefault("name_b", "B")
    version = PROMPT_VERSIONS[module] if prompt_version is None else prompt_version
    # S09 时辰未知降级:daily_fortune 的 unknown_hour context 整体切降级模板变体
    # (日柱×流日十神关系为轴;喜忌栏/12 时辰段数据块不进 prompt)。
    # 变体不在 REQUIRED_FIELDS / _LEGACY_TEMPLATES 注册——它只是主 module 的
    # 另一个渲染面,共用主 module 的版本号与校验契约,缺文件显式抛
    # FileNotFoundError(zh 也无 fallback,变体只有文件这一种载体)。
    if (module == "daily_fortune"
            and context.get("day_master_strength") == "unknown_hour"):
        template = _load_template("daily_fortune_unknown_hour", language, version)
    else:
        template = _load_template(module, language, version)
    # str.format_map 用 _StrictFormatDict:即使 validate_context 漏了某个字段
    # (模板有占位符但 REQUIRED_FIELDS 没列),也会抛清晰 KeyError 而非静默填空
    return template.format_map(_StrictFormatDict(context))
