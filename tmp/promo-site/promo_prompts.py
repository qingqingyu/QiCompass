"""promo 加长版 prompt(2026-08-13 用户决策:App 输出太短,宣传物料要长文)。

设计:
- **模板级换写作要求块**,不做"后文覆盖前文"式 suffix 追加:
  backend 老模板都是 `HEADER + 写作要求块`。promo 版 = 同一 HEADER(命主/四柱/
  评估数据)+ 本文件的加长版写作要求。这样 prompt 里**只有一套字数约束**,避免
  "每章 200-300 字"与"每章 1000-1500 字"打架导致 LLM 折中。
  写作要求区锚点默认取字面 `写作要求（`;2026-10-07 起 daily_fortune 随
  backend v4 改 JSON 结构,锚点改 `输出格式（`(见 _MODULE_SPLIT_MARKERS)。
- **不动 backend/app/ai/prompts.py**:App 的 Medium voice(200-300 字/章、
  每日 JSON 五段)是产品决策,只对 promo 调用侧放宽。
- 从格诚实降级 suffix 逻辑与 render_prompt 对齐(bazi_deep 系列复制)。

篇幅(激进 ~5x):
- bazi_deep_paid:**五阶段叙事**(2026-08-15 晚定稿):主线结构 → 天赋能力 →
  高配低配 → 人生系统模式 → 大运流年时间轴 → 关系与婚姻 → 高阶结构动力学 →
  落地手册,每阶段 1000-1500 字,总 8000-12000 字。与 App 的命书 8 章框架
  (backend prompts.py v5)是两条轨道:App 走传统命书章节名,宣传走 v1 结构叙事
- bazi_deep_free:每章 1000-1500 字,3 章(十神结构 + 性格底色 + 事业方向)
- compatibility_free / _paid:每章 1000-1500 字
- daily_fortune:400-600 字

渲染入口:`render_prompt_with_length(module, context, length_tier)`。
"""

from __future__ import annotations

from app.ai.prompts import (
    _StrictFormatDict,
    PROMPT_VERSIONS,
    _load_template,
    render_prompt,
    validate_context,
)

# bazi_deep_free / bazi_deep_paid 已从 backend 删除(TASK-30.6):模板/校验/
# 渲染冻结到 legacy_prompts(基线 e760ec6),其余 module 仍走 backend 现役
from legacy_prompts import (  # noqa: E402
    FREE as LEGACY_FREE,
    PAID as LEGACY_PAID,
    SPECIAL_PATTERN_SUFFIX,
    TEMPLATES as LEGACY_TEMPLATES,
    render_legacy,
    validate_legacy,
)

# 写作要求块在模板中的起始标记(老模板均以此开头,仅出现一次)
_REQUIREMENTS_MARKER = "写作要求（"

# 每 module 的写作要求区起始锚点(2026-10-07:daily_fortune v4 改 JSON 结构,
# 输出格式区从「输出格式（」开始,不再有「写作要求（」标记;HEADER 数据部分保留)
_MODULE_SPLIT_MARKERS: dict[str, str] = {
    "daily_fortune": "输出格式（",
}


def _backend_template(module: str) -> str:
    """取 backend 模板原文(与 backend render_prompt 同一加载路径)。

    2026-08-22 对齐 main:i18n Slice 1 后模板按 (module, language, version)
    寻址。bazi_deep_free/_paid 已从 backend 删除(TASK-30.6),这两个走
    legacy_prompts 冻结副本;其余现役 module 仍走 backend _load_template。
    """
    if module in LEGACY_TEMPLATES:
        return LEGACY_TEMPLATES[module]
    return _load_template(module, "zh", PROMPT_VERSIONS[module])

# length_tier 取值
LENGTH_TIER_APP = "app"
LENGTH_TIER_PROMO = "promo"
LENGTH_TIERS = {LENGTH_TIER_APP, LENGTH_TIER_PROMO}

# 模板展示用标签
LENGTH_TIER_LABELS = {LENGTH_TIER_APP: "App 标准", LENGTH_TIER_PROMO: "加长版"}

# 加长版调用参数:bazi paid 9 章(自我认知 4 + 生活领域 5)上限 13500 字 → 32768
# token 上限 + 900s 超时(2026-08-14 16384→24576:6 章会截断;2026-08-15 加 3 章
# 后 9 章 × 1500 字 ≈ 20k-27k token,再上调至 32768;超时 420s→900s 同日:非流式
# 调用要整篇生成完才返回,z.ai 中转慢时要 >7 分钟,实测 421s ReadTimeout)。
# App 路径仍是 config 默认 1024 / 90s,不受影响。
PROMO_MAX_OUTPUT_TOKENS = 32768
PROMO_TIMEOUT_SECONDS = 900.0


# ---------- 深度解析 ----------

_BAZI_DEEP_PROMO_COMMON = """通用要求：
- **每章 1000-1500 字（中文字符计），不低于 1000 字**
- 每章分 5-8 段，每段讲透一个洞察；段内可展开推理，不赶节奏
- 章内可用 2-4 个**加粗小标题**组织内容（便于长文阅读）
- 每个判断落到盘面依据（某十神、某五行偏盛、日主旺衰、某步大运），像专业命理师复盘，不空泛
- 直言不绕弯：不用"传统认为..."、"古人云..."；直接"你是..."
- 核心术语直接用（日主 / 十神 / 喜忌 / 大运等），关键处可顺带一句白话点透，不写成科普文
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
- **重要**：格局作为叙事概念模糊处理，用"命局呈现××倾向"，**不得**给出"正官格/偏印格"等硬性分类
- **重要**：喜忌已由后端确定性给出，你必须严格按后端的 favorable/unfavorable 写，不得自行推断或修改
"""

_BAZI_TEN_GOD_CHAPTER = """**第一章：十神结构与命局主线**（1000-1500 字）
从十神结构出发讲这个命局怎么运转。必须覆盖：
- 十神主线：主导 / 次要 / 潜伏三层，各自依据（哪个柱天干透出、哪个藏干潜伏，直接点名）
- 核心循环：哪两个十神形成「A → B → A」的能量循环，这个循环靠什么驱动、在哪里损耗
- 用一句话概括这个结构的运转方式，并用「命局呈现××结构倾向」表述（不得给格局硬分类）
- 这个结构如何决定了后面各章的表现（财运 / 性格 / 事业从这个结构的哪一段长出来）

注意：四柱十神与藏干以开头排盘数据为准，只解释不推算，不得自行改排。

"""

BAZI_DEEP_FREE_PROMO_REQUIREMENTS = """写作要求（免费 3 章 · 长文版，每章 1000-1500 字，总 3000-4500 字）：

""" + _BAZI_TEN_GOD_CHAPTER + """**第二章：性格底色**（1000-1500 字）
围绕日主本质 + 五行倾向 + 十神心性 + 整体命局倾向展开。建议覆盖：
思维方式与决策习惯、能量节奏（什么状态下高效）、人际相处模式、压力下的反应模式、自我修炼方向。
每个维度落到具体场景举例，并给盘面依据（承接第一章的十神主线）。

**第三章：事业方向**（1000-1500 字）
围绕适合的职业领域 + 岗位类型 + 发展节奏展开。建议覆盖：
行业五行属性匹配、岗位类型（管理 / 创作 / 执行 / 技术）、创业 vs 平台、
发展节奏（早发 / 大器晚成）、当前大运给出的时间窗口、需要避开的坑。

""" + _BAZI_DEEP_PROMO_COMMON

_BAZI_V1_STRUCTURE_CHAPTERS = """**第二阶段：天赋能力**（1000-1500 字）
最自然、不费力的能力 2-3 项（按自然度排序，每项写具体行为场景，不写形容词）。
区分三类：结构原生的天赋（用起来能量回升）、环境训练出来的能力（被什么压力逼出来的、长期使用的代价）、外人看着像优点的防御/代偿能力（实际消耗能量）。
末段落定：如果只能保留一项当杠杆，是哪一项，为什么。

**第三阶段：高配版与低配版**（1000-1500 字）
同一个结构的两种跑法（不是命定的两条路）。高配版行为画像 + 外部可观察信号；
低配版行为画像 + 可观察信号；分界点按三个变量展开：环境资源匹配度（什么环境让它跑得开/被压制）、内在信念（最易长出的限制性信念及其压低上限的机制）、自我觉察（在什么节点意识到什么就能切换轨道）。
给 3 个低配化早期信号（日常可自查）+ 3 个切回高配的动作（两周内可开始）。

**第四阶段：人生系统模式**（1000-1500 字）
把命局当系统：输入什么 / 怎么加工 / 输出什么 / 靠什么回血（承接第一阶段核心循环）。
最怕的环境要写失效机制（什么导致什么），不写"不适合"三个字。
适合的生活结构：时间节奏 / 协作密度 / 反馈周期 / 收入形态各自展开。
稳定型 vs 高变量型人生的判定 + 理由 + 前提条件。

**第五阶段：大运流年时间轴**（1000-1500 字）
逐段走大运：从当前大运起往后 3-4 步，每步大运给「主题一句话 + 这十年会发生什么 + 该做什么 / 该避什么」。
点名关键流年（结合大运流年干支与十神），时间窗口写具体（如"×运后十年""×× 年前后"），不空泛。
末段点当前所处大运的阶段位置（刚入运 / 运中 / 交运前夜）与节奏提示。

**第六阶段：关系与婚姻**（1000-1500 字）
婚姻方向、配偶画像（配偶星 + 配偶宫，写具体特征不是空话）、婚期窗口、相处模式与磨合点；
六亲缘（父母 / 兄弟 / 子女）以关系视角各展开一段，落到宫位与十神依据，给相处建议。
已有定论的写倾向，不确定的诚实说"需结合对方命盘"。

**高阶：结构动力学**（1000-1500 字）
能量循环完整链路（标注增益段与损耗段，什么导致什么，不用比喻代替机制）；
杠杆优势（投入一分撬动什么，为什么）；易损点（什么条件下这个结构会自我损耗 + 日常自查信号）；
升级路径（分阶段，每阶段进入条件与完成标志）。

**收尾：落地手册**（1000-1500 字）
不复述前文。三件事：① 真正的杠杆是哪一项能力，一句话说清，并说明为什么不是其他几项；
② 怎么用：3 个具体使用场景，每个写清楚该做什么动作；③ 未来 90 天只做一件事来放大杠杆，给可验证的完成标志。
加一段**反直觉提醒**：一个与直觉相反的视角（如"你现在缺的这样东西，可能正是这个阶段该有的状态"），说清为什么。
最后认真回答：什么情况下这份分析应该被推翻（2 个反例信号）——提醒这是参考工具不是判决书。
以一个**向读者的反问**收尾：一个能把分析推进下去的具体问题（如"如果 12 个月只做一件事，你第一反应是哪件？"）。

"""

_BAZI_REALITY_CHECK_STAGE = """**第七阶段：命局×现实对照**（1000-1500 字）
用户现状（如实引用，不自行补写）：{reality_summary}

把用户正在做的事逐项映射到命局结构：每件事对应哪个十神/哪段能量链（如"主业=印星基座、内容输出=伤官出口、产品变现=财星收获"），判断现实配置与命局主线的**匹配度**与**张力点**。
指出当前最大的问题（往往不是"做什么"而是"分配"），给优先级排序（第一/第二/第三/最低，各自理由落到盘面依据）。
给一道"减法判断题"（如"如果未来 3 年只让一件事起来，是哪件"），并给基于结构的取舍建议。
风险点如实点名（哪件事最可能变成消耗），不加安慰话。

"""

BAZI_DEEP_PAID_PROMO_REQUIREMENTS = """写作要求（五阶段叙事 · 长文版，每阶段 1000-1500 字，总 8000-12000 字）：

""" + _BAZI_TEN_GOD_CHAPTER.replace(
    "第一章：十神结构与命局主线", "第一阶段：主线结构",
) + _BAZI_V1_STRUCTURE_CHAPTERS + _BAZI_DEEP_PROMO_COMMON

# 现实对照变体(2026-08-15,用户模板拆解方案 A+C):表单填了「你目前在做什么」时用。
# 在落地手册前插入第七阶段(六阶段+高阶+现实对照+落地手册,总 9 段,上限 13500 字)。
BAZI_DEEP_PAID_REALITY_PROMO_REQUIREMENTS = """写作要求（五阶段叙事+现实对照 · 长文版，每段 1000-1500 字，总 9000-13500 字）：

""" + _BAZI_TEN_GOD_CHAPTER.replace(
    "第一章：十神结构与命局主线", "第一阶段：主线结构",
) + _BAZI_V1_STRUCTURE_CHAPTERS.replace(
    "**收尾：落地手册**", _BAZI_REALITY_CHECK_STAGE + "**收尾：落地手册**",
) + _BAZI_DEEP_PROMO_COMMON

# ---------- 合盘(2026-08-22 对齐 main compatibility v3:五行共振 + 不预设关系类型) ----------

_COMPAT_PROMO_COMMON = """通用要求：
- 叙事用「两人」而非「情侣/夫妻/朋友/合伙人」；不预设关系类型（婚恋/友谊/合作/亲情）
- **每章 1000-1500 字（中文字符计），不低于 1000 字**
- 每章分 5-8 段，每段讲透一个洞察；段内可展开推理，不赶节奏
- 章内可用 2-4 个**加粗小标题**组织内容（便于长文阅读）
- 每个判断落到两人盘面依据（五行互补 / 日主关系 / 地支合冲 / 生肖匹配），像专业命理师复盘
- 直言不绕弯：不用"传统认为..."；直接"你们..."
- 核心术语直接用，关键处可顺带一句白话点透，不写成科普文
- 围绕 {context_label} 维度展开
- **绝对禁忌**：不得给出"必成 / 必分 / 必破财"等绝对结论
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
"""

COMPATIBILITY_FREE_PROMO_REQUIREMENTS = """写作要求（免费 2 章 · 长文版，每章 1000-1500 字，总 2000-3000 字）：

**第一章：基础相处模式**（1000-1500 字）
两人日常互动的基调。建议覆盖：沟通模式（谁主导话锋、误解常发生在哪）、
决策风格（快慢 / 感性理性）、日常节奏契合度（作息 / 社交 / 消费习惯）、
冲突时的降温方式。每个维度给两人盘面依据。
聚焦互动节奏本身，不写同居/伴侣等具体生活场景预设。

**第二章：互补与冲突总览**（1000-1500 字）
五行互补 + 日主关系 + 地支合冲的具体表现。建议覆盖：
互补点给这段关系带来的资源（各自补什么）、冲突点的具体触发场景、
雷区清单（哪些话 / 哪些局面尽量避开）、把互补用起来的具体做法。

""" + _COMPAT_PROMO_COMMON

COMPATIBILITY_PAID_PROMO_REQUIREMENTS = """写作要求（付费 4 章 · 长文版，每章 1000-1500 字，总 4000-6000 字）：

**第一章：五行共振**（1000-1500 字）
两人五行的生克共振：谁给谁补喜神、谁的旺相消耗对方、日主生克链路，
以及这些共振在两人互动中的具体体现。每段聚焦一个共振点展开
（滋养点 / 张力点 / 时间维度的稳定性），落到两人盘面依据。
不预设关系类型（婚恋/友谊/合作），聚焦能量互动本身。

**第二章：合作事业**（1000-1500 字）
事业 / 工作合作的契合度：分工建议（谁适合冲前台、谁适合守后方）、
决策与执行配合、合作中要立的规矩。
聚焦公共目标层面的协作（涵盖夫妻共业/朋友共谋/合伙人共事），不写具体关系预设。

**第三章：财运合拍**（1000-1500 字）
金钱观契合度（储蓄 / 消费 / 投资偏好）、共同财运趋势、财务分工建议。

**第四章：流年同步**（1000-1500 字）
未来 3 年流年同步性，**每年至少一段**，指出同步走强 / 走弱的窗口，
并给每年的共同行动建议（适合一起做什么 / 一起避开什么）。

""" + _COMPAT_PROMO_COMMON

# ---------- 每日运势 ----------

DAILY_FORTUNE_PROMO_REQUIREMENTS = """写作要求（长文版，**总 400-600 字**）：

- 今日倾向：流日对日主的生克影响（结合后端给出的喜忌），直言会发生什么，展开讲机制
- 行动建议：今日适合 / 不适合做什么，给 3-5 条具体可执行的（不空泛）
- 情绪 / 状态提示：基于流日对日主的关系（如偏官日容易紧绷、印星日适合学习）
- 时段节奏：可从 12 时辰中挑 2-3 个最值得注意的时辰点一句（好的或需避开的），**不要**逐一点评全部 12 时辰
- 通用黄历宜忌可自然融入行文，不输出列表格式

通用要求：
- **总字数 400-600 字**，不低于 400
- 分 4-6 段，可以一行一句，也可以成段展开
- 直言不绕弯：不用"传统认为..."；直接"今日你..."
- 核心术语保留（流日 / 偏官 / 喜忌等），关键处可顺带一句白话点透
- **重要**：喜忌已由后端确定性给出，你必须严格按后端的 favorable/unfavorable 写，不得自行推断或修改
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
"""

# module → 加长版写作要求块(promo 表单实际用到的 module;
# v1 链 M0-M7 有自己的篇幅体系(1500-2500 字),不在此列)
# `*_reality` 后缀 = promo 本地变体(表单带额外输入时用;HEADER/校验取去后缀的 base module)
PROMO_REQUIREMENTS: dict[str, str] = {
    LEGACY_FREE: BAZI_DEEP_FREE_PROMO_REQUIREMENTS,
    LEGACY_PAID: BAZI_DEEP_PAID_PROMO_REQUIREMENTS,
    f"{LEGACY_PAID}_reality": BAZI_DEEP_PAID_REALITY_PROMO_REQUIREMENTS,
    "compatibility_free": COMPATIBILITY_FREE_PROMO_REQUIREMENTS,
    "compatibility_paid": COMPATIBILITY_PAID_PROMO_REQUIREMENTS,
    "daily_fortune": DAILY_FORTUNE_PROMO_REQUIREMENTS,
}


def render_prompt_with_length(
    module: str, context: dict, length_tier: str,
) -> str:
    """按篇幅档渲染 prompt。

    Args:
        module: PROMO_REQUIREMENTS 的 key。backend 注册 module 名,或带
            `_reality` 后缀的 promo 本地变体(HEADER 与字段校验取 base module)
        context: prompt 渲染负载(与 backend render_prompt 同一份;变体额外
            字段如 reality_summary 也走 format_map 注入)
        length_tier: "app"(App 标准,backend 原样) / "promo"(加长版)

    Returns:
        完整 prompt 字符串

    Raises:
        ValueError: length_tier 非法,或该 module 没有加长版(显式报错,不静默降级)
    """
    if module.endswith("_reality") and length_tier != LENGTH_TIER_PROMO:
        raise ValueError(
            f"module {module!r} 是 promo 专属变体,只有加长版"
        )
    base_module = module.removesuffix("_reality")
    if length_tier == LENGTH_TIER_APP:
        if base_module in LEGACY_TEMPLATES:
            return render_legacy(base_module, context)
        return render_prompt(base_module, context)
    if length_tier != LENGTH_TIER_PROMO:
        raise ValueError(
            f"未知 length_tier: {length_tier!r}(必须 {LENGTH_TIER_APP} 或 {LENGTH_TIER_PROMO})"
        )
    if module not in PROMO_REQUIREMENTS:
        raise ValueError(
            f"module {module!r} 没有加长版写作要求"
            f"(可用: {sorted(PROMO_REQUIREMENTS)})"
        )

    template = _backend_template(base_module)
    marker = _MODULE_SPLIT_MARKERS.get(base_module, _REQUIREMENTS_MARKER)
    if template.count(marker) != 1:
        # backend 模板结构变了(split 锚点丢失/重复):split 只会按第一个出现位置
        # 切分,锚点在 HEADER 数据区早现或重复都会渲染出残缺 prompt——显式报错
        # 而不是静默劣化
        raise ValueError(
            f"backend 模板 {base_module!r} 的写作要求区锚点 {marker!r} 出现"
            f"{template.count(marker)} 次(期望恰好 1 次),"
            "promo 换块机制失效,需同步检查 promo_prompts.py"
        )
    header = template.split(marker, 1)[0]
    promo_template = header + PROMO_REQUIREMENTS[module]

    # 与 backend render_prompt 同一套校验(base module 的必填字段)+ 渲染路径
    if base_module in LEGACY_TEMPLATES:
        validate_legacy(base_module, context)
    else:
        validate_context(base_module, context)
    rendered = promo_template.format_map(_StrictFormatDict(context))

    # 从格诚实降级(与基线 backend render_prompt 的 bazi_deep 系列行为对齐;
    # 后缀冻结于 legacy_prompts——实测与基线常量 byte-identical)
    if (base_module in LEGACY_TEMPLATES
            and context.get("day_master_strength") == "special_pattern"):
        rendered += SPECIAL_PATTERN_SUFFIX

    return rendered


# ---------- 命盘问答(2026-08-15,用户模板拆解方案 B) ----------

_CHART_QA_REQUIREMENTS = """写作要求（命盘问答 · 直答模式，总 800-1500 字）：

用户针对自己命盘的问题：{question}

回答结构（严格按此顺序）：
1. **先说结论**（2-3 句直接回答，不铺垫不绕弯）
2. **结构根因**：为什么会这样——落到具体柱位 / 十神 / 藏干 / 合冲依据（引用排盘数据，不得自行改排或补算）
3. **现阶段定位**：这个问题在命局结构里处于什么位置（如"某十神的窗口期""某段能量链未激活"），点明用户此刻感受到它说明什么
4. **行动建议**：短期（1-2 年）/ 中期 / 长期三层，每层 1-3 条，可执行、有取舍
5. **反直觉提醒**：一个与直觉相反的视角（如"你现在缺的这样东西，可能正是这个阶段该有的状态"），说清为什么
6. **结尾反问**：向用户提一个能把分析推进下去的具体问题

通用要求：
- 直言不绕弯，第二人称"你"，短句节奏
- 每个判断落到盘面依据；不确定就明说不确定，需对方命盘的明说"需结合对方命盘"
- 不预测具体事件 / 时间点 / 金额；格局模糊叙事（"命局呈现××倾向"），不得给"正官格 / 偏印格"等硬分类
- 喜忌已由后端确定性给出，必须严格按 favorable / unfavorable 写，不得自行推断或修改
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
"""

# 命盘问答调用参数:800-1500 字直答 → 8192 token / 300s(单问体量小,不必用长文参数)
CHART_QA_MAX_OUTPUT_TOKENS = 8192
CHART_QA_TIMEOUT_SECONDS = 300.0


def render_chart_qa_prompt(context: dict, question: str) -> str:
    """命盘问答 prompt(复用 bazi_deep HEADER + 直答要求块)。

    与 render_prompt_with_length 同一套校验/渲染路径;question 经 format_map
    注入,排盘字段校验走 bazi_deep_paid 的 REQUIRED_FIELDS。

    Raises:
        ValueError: question 为空(显式拒绝空问题,不生成万能废话)
    """
    q = question.strip()
    if not q:
        raise ValueError("question 不能为空(空问题的回答没有价值,拒绝生成)")
    template = _backend_template(LEGACY_PAID)
    if template.count(_REQUIREMENTS_MARKER) != 1:
        # 与 render_prompt_with_length 同一收紧口径:锚点早现/重复 → split 取
        # 首次出现会切出残缺 HEADER,显式报错不静默劣化
        raise ValueError(
            f"backend 模板 bazi_deep_paid 的写作要求标记 {_REQUIREMENTS_MARKER!r} "
            f"出现 {template.count(_REQUIREMENTS_MARKER)} 次(期望恰好 1 次),"
            "promo 换块机制失效,需同步检查 promo_prompts.py"
        )
    header = template.split(_REQUIREMENTS_MARKER, 1)[0]
    validate_legacy(LEGACY_PAID, context)
    ctx = dict(context)
    ctx["question"] = q
    return (header + _CHART_QA_REQUIREMENTS).format_map(_StrictFormatDict(ctx))
