"""promo-site 的 bazi_deep_free / bazi_deep_paid 遗留 prompt 冻结副本。

冻结自基线 e760ec6(TASK-30.6,2026-12-02):backend 已删除这两个 prompt
模块(App 未上线、当前 iOS 不再请求),本文件不再与 backend 同步,模板正文
以基线 `_load_template(m, "zh", PROMPT_VERSIONS[m])` 的返回值为准逐字冻结。

暴露:
- TEMPLATES:两模块的 zh 模板正文(基线 zh 走 _LEGACY_TEMPLATES 内联)
- REQUIRED_FIELDS:共用必填字段清单(渲染前校验)
- SPECIAL_PATTERN_SUFFIX:从格降级后缀(promo 档口径 = 基线常量,不分版本)
- SPECIAL_PATTERN_SUFFIX_BY_VERSION:从格后缀按版本(app 档口径 = 基线文件)
- UNKNOWN_HOUR_SUFFIX_ZH:时辰未知后缀 zh(基线只挂免费模块)
- validate_legacy / render_legacy:复刻基线 render_prompt(module, context)
  的 zh 行为(必填 + 类型 + 长度校验 → format_map → 按条件追加后缀)
"""

from __future__ import annotations


class LegacyPromptError(Exception):
    """基线为 InvalidInputError(HTTP 422);promo 本地渲染用同义异常。"""


TEMPLATES: dict[str, str] = {
    "bazi_deep_free": '你是一位精通中国传统四柱八字命理的大师。请基于以下排盘数据进行深度命书解读。\n\n命主：{gender}，出生于 {city}，真太阳时 {true_solar_time}\n\n四柱：\n- 年柱：{year_gan}{year_zhi}（{year_gan_element}/{year_zhi_element}），十神 {year_shishen_gan}，藏干 {year_hide_gan}\n- 月柱：{month_gan}{month_zhi}（{month_gan_element}/{month_zhi_element}），十神 {month_shishen_gan}，藏干 {month_hide_gan}\n- 日柱：{day_gan}{day_zhi}（日主 {day_gan_element}），地支十神 {day_shishen_zhi}，藏干 {day_hide_gan}\n- 时柱：{hour_gan}{hour_zhi}（{hour_gan_element}/{hour_zhi_element}），十神 {hour_shishen_gan}，藏干 {hour_hide_gan}\n\n纳音：年 {year_nayin} / 月 {month_nayin} / 日 {day_nayin} / 时 {hour_nayin}\n命宫：{ming_gong}（{ming_gong_nayin}）\n神煞：{shensha_list}\n五行统计：{element_balance}\n日主旺衰：{day_master_strength}\n喜用五行：{favorable_elements}\n忌讳五行：{unfavorable_elements}\n调候是否触发：{tiaoshou_applied}\n当前大运：{current_luck_pillar}\n当前流年：{current_year_pillar}\n\n写作要求（免费 2 章，每章 200-300 字，总 400-600 字）：\n\n**第一章：性格底色**（200-300 字）\n围绕日主本质 + 五行倾向 + 整体命局倾向，分 3-5 段，每段 2-3 短句。\n每段聚焦一个具体 actionable 洞察。例如：日主心性、五行偏盛带来的行为模式、人际相处倾向。\n\n**第二章：事业方向**（200-300 字）\n围绕适合的职业领域 + 岗位类型 + 发展节奏，分 3-5 段，每段 2-3 短句。\n每段聚焦一个具体方向，不空泛。例如：适合的行业五行属性、岗位类型（管理 / 创作 / 执行）、节奏建议（早发 / 大器晚成）。\n\n通用要求：\n- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语\n- 直言不绕弯：不用"传统认为..."、"古人云..."；直接"你是..."\n- 核心术语保留但不主动解释：日主 / 十神 / 喜忌 等术语直接用\n- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"\n- **重要**：格局作为叙事概念模糊处理，用"命局呈现××倾向"，**不得**给出"正官格/偏印格"等硬性分类\n- **重要**：喜忌只按后端给出的写——上下文喜忌非空时，严格按后端的 favorable/unfavorable 展开，不得自行推断或修改；上下文喜忌为空时，不谈喜忌，改以日主与已知柱位的十神结构为叙事轴\n',
    "bazi_deep_paid": '你是一位精通中国传统四柱八字命理的大师。请基于以下排盘数据进行深度命书解读。\n\n命主：{gender}，出生于 {city}，真太阳时 {true_solar_time}\n\n四柱：\n- 年柱：{year_gan}{year_zhi}（{year_gan_element}/{year_zhi_element}），十神 {year_shishen_gan}，藏干 {year_hide_gan}\n- 月柱：{month_gan}{month_zhi}（{month_gan_element}/{month_zhi_element}），十神 {month_shishen_gan}，藏干 {month_hide_gan}\n- 日柱：{day_gan}{day_zhi}（日主 {day_gan_element}），地支十神 {day_shishen_zhi}，藏干 {day_hide_gan}\n- 时柱：{hour_gan}{hour_zhi}（{hour_gan_element}/{hour_zhi_element}），十神 {hour_shishen_gan}，藏干 {hour_hide_gan}\n\n纳音：年 {year_nayin} / 月 {month_nayin} / 日 {day_nayin} / 时 {hour_nayin}\n命宫：{ming_gong}（{ming_gong_nayin}）\n神煞：{shensha_list}\n五行统计：{element_balance}\n日主旺衰：{day_master_strength}\n喜用五行：{favorable_elements}\n忌讳五行：{unfavorable_elements}\n调候是否触发：{tiaoshou_applied}\n当前大运：{current_luck_pillar}\n当前流年：{current_year_pillar}\n\n写作要求（付费 8 章，每章 200-300 字，总 1600-2400 字）：\n\n**第一章：命盘**（200-300 字）\n以命书口吻总览全局：年月日时四柱与十神透藏的排布格局，十神主线三层（主导 / 次要 / 潜伏，点名柱位与藏干依据），核心循环（哪两个十神 A→B→A，靠什么驱动、在哪里损耗）。分 3-5 段，每段 2-3 短句。\n末段用一句「命局呈现××结构倾向」收束并引出后文（不给格局硬分类）。\n\n**第二章：日元**（200-300 字）\n日主五行的本质与心性（阴阳属性带来的性情底色）+ 旺衰强弱（按排盘数据结论，点到得令 / 得地 / 得势）+ 由此而来的行为习惯与能量节奏。分 3-5 段，落到具体场景，不堆形容词。\n\n**第三章：五行**（200-300 字）\n五行分布（哪个偏旺、哪个偏衰，对应到柱位）+ 喜忌（严格按后端给出的 favorable / unfavorable 写，不得自行推断或修改）+ 调候需求与身心节奏的影响。分 3-5 段，每段 2-3 短句。\n\n**第四章：格局倾向**（200-300 字）\n只做模糊叙事：用结构类型概括命局运转方式（如"流通顺畅型""身强担财型""食伤泄秀型"等倾向表述），点明这种倾向的长处与代价。分 3-5 段。\n**禁止**出现"正官格 / 偏印格 / 七杀格"等硬分类名词，统一用"命局呈现××倾向"。\n\n**第五章：事业与财富**（200-300 字）\n事业方向（行业五行匹配 / 岗位类型 / 发展节奏）+ 正财偏财倾向与求财方式 + 富贵层级 + 关键流年窗口（结合大运流年点名年份）+ 最怕的工作环境（一句失效机制）。末段晚运趋势（哪步大运换轨、晚年安顿方向）。分 3-5 段，每段聚焦一个具体洞察。\n\n**第六章：婚姻感情**（200-300 字）\n婚姻方向 + 配偶特征（配偶星 + 配偶宫）+ 婚期窗口 + 相处模式与磨合点；六亲缘（父母 / 兄弟 / 子女）以关系视角各点到一段，给相处建议。分 3-5 段。\n\n**第七章：学习成长**（200-300 字）\n最自然、不费力的天赋能力（写具体行为场景，区分天生 / 环境训练出来的）+ 同一个自己高低配表现的分界变量（点最关键的一个，如高质量输入 / 自我觉察）+ 可执行的充电方式。这是"怎么变得更好"的一章。分 3-5 段。\n\n**第八章：身体健康**（200-300 字）\n体质倾向（五行偏盛偏衰对应）+ 需要注意的部位 + 调候建议 + 作息与运动方向。写到具体可执行，不停留在"注意身体"。分 3-5 段。\n\n通用要求：\n- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语\n- 直言不绕弯，不堆 5+ 字术语链（"伤官见官" 需拆开或换说法）\n- 核心术语保留但不主动解释\n- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"\n- **重要**：格局作为叙事概念模糊处理，用"命局呈现××倾向"，**不得**给出"正官格/偏印格"等硬性分类\n- **重要**：喜忌已由后端确定性给出，你必须严格按后端的 favorable/unfavorable 写，不得自行推断或修改\n',
}

PROMPT_VERSIONS: dict[str, int] = {"bazi_deep_free": 3, "bazi_deep_paid": 6}

# 名字常量(消费方用它们组装 key / 判分支,不在自身文件重复字面量)
FREE = "bazi_deep_free"
PAID = "bazi_deep_paid"

REQUIRED_FIELDS: dict[str, list[str]] = {
    "bazi_deep_free": ['gender', 'city', 'true_solar_time', 'year_gan', 'year_zhi', 'year_gan_element', 'year_zhi_element', 'year_shishen_gan', 'year_hide_gan', 'month_gan', 'month_zhi', 'month_gan_element', 'month_zhi_element', 'month_shishen_gan', 'month_hide_gan', 'day_gan', 'day_zhi', 'day_gan_element', 'day_shishen_zhi', 'day_hide_gan', 'hour_gan', 'hour_zhi', 'hour_gan_element', 'hour_zhi_element', 'hour_shishen_gan', 'hour_hide_gan', 'year_nayin', 'month_nayin', 'day_nayin', 'hour_nayin', 'ming_gong', 'ming_gong_nayin', 'shensha_list', 'element_balance', 'day_master_strength', 'favorable_elements', 'unfavorable_elements', 'tiaoshou_applied', 'current_luck_pillar', 'current_year_pillar'],
    "bazi_deep_paid": ['gender', 'city', 'true_solar_time', 'year_gan', 'year_zhi', 'year_gan_element', 'year_zhi_element', 'year_shishen_gan', 'year_hide_gan', 'month_gan', 'month_zhi', 'month_gan_element', 'month_zhi_element', 'month_shishen_gan', 'month_hide_gan', 'day_gan', 'day_zhi', 'day_gan_element', 'day_shishen_zhi', 'day_hide_gan', 'hour_gan', 'hour_zhi', 'hour_gan_element', 'hour_zhi_element', 'hour_shishen_gan', 'hour_hide_gan', 'year_nayin', 'month_nayin', 'day_nayin', 'hour_nayin', 'ming_gong', 'ming_gong_nayin', 'shensha_list', 'element_balance', 'day_master_strength', 'favorable_elements', 'unfavorable_elements', 'tiaoshou_applied', 'current_luck_pillar', 'current_year_pillar'],
}

# promo 档(promo_prompts.render_prompt_with_length)的从格后缀用常量口径
SPECIAL_PATTERN_SUFFIX: str = '\n**本命盘呈现从格特征，喜忌结论留空。请诚实告知用户：当前未下硬性喜忌结论，避免编造扶抑法喜忌。\n可围绕命局呈现的从格倾向（如专旺/从强/从弱等）做叙事性描述，但不得给出确定性的"宜×忌×"结论。**\n'

# app 档(render_legacy,对齐基线 render_prompt)按模块版本取文件口径
SPECIAL_PATTERN_SUFFIX_BY_VERSION: dict[int, str] = {
    3: '\n**本命盘呈现从格特征，喜忌结论留空。请诚实告知用户：当前未下硬性喜忌结论，避免编造扶抑法喜忌。\n可围绕命局呈现的从格倾向（如专旺/从强/从弱等）做叙事性描述，但不得给出确定性的"宜×忌×"结论。**\n',
    6: '\n**本命盘呈现从格特征，喜忌结论留空。请诚实告知用户：当前未下硬性喜忌结论，避免编造扶抑法喜忌。\n可围绕命局呈现的从格倾向（如专旺/从强/从弱等）做叙事性描述，但不得给出确定性的"宜×忌×"结论。**\n',
}

UNKNOWN_HOUR_SUFFIX_ZH: str = '\n**本命盘出生时辰未知，时柱与喜忌均不可用。请诚实告知用户：时辰未知，喜忌与时柱分析需要准确出生时刻。**\n叙事一律以日主为轴，围绕年柱 / 月柱 / 日柱三柱的十神结构与五行分布如实展开；\n排盘数据中的时柱一栏（干支 / 十神 / 藏干 / 纳音）一律不作为叙事依据，**不得**编造或暗示任何时柱影响；\n喜忌未判定，**不得**推断或编造喜忌结论（不出现"宜×忌×"类表述）。\n'

# 长度上限(冻结基线 _FIELD_CHAR_LIMITS 对 bazi_deep 系列的口径)
_FIELD_CHAR_LIMITS = {"shensha_list": 8192}
_DEFAULT_FIELD_CHAR_LIMIT = 4096
_CONTEXT_TOTAL_CHAR_LIMIT = 131072


class _StrictFormatDict(dict):
    """str.format_map 的字典:缺失 key 时抛清晰 KeyError(不静默填空)。"""

    def __missing__(self, key: str) -> str:  # type: ignore[override]
        raise KeyError(f"prompt 模板占位符 {{key}} 在 context 中缺失")


def validate_legacy(module: str, context: dict) -> None:
    """复刻基线 validate_context 对 bazi_deep 系列的行为。

    必填 + 标量类型 + 字段长度 + 总量校验,缺一即 raise LegacyPromptError;
    module 不是冻结的两个之一 raise ValueError(代码 bug,非数据错误)。
    """
    if module not in REQUIRED_FIELDS:
        raise ValueError(f"未知 module: {module}(legacy 只冻结 bazi_deep_free/_paid)")
    required = REQUIRED_FIELDS[module]
    missing = [f for f in required if f not in context]
    if missing:
        raise LegacyPromptError(f"prompt 渲染缺字段:{missing}(module={module})")
    for field in required:
        if not isinstance(context[field], (str, int, float, bool)):
            raise LegacyPromptError(
                f"prompt 渲染字段 {field} 类型非法:{type(context[field]).__name__}(module={module})")
    total = 0
    for field, value in context.items():
        if isinstance(value, str):
            total += len(value)
            limit = _FIELD_CHAR_LIMITS.get(field, _DEFAULT_FIELD_CHAR_LIMIT)
            if len(value) > limit:
                raise LegacyPromptError(
                    f"context 字段 {field} 长度 {len(value)} 超上限 {limit}(module={module})")
        elif isinstance(value, (list, dict)):
            import json
            total += len(json.dumps(value, ensure_ascii=False))
        else:
            total += len(str(value))
    if total > _CONTEXT_TOTAL_CHAR_LIMIT:
        raise LegacyPromptError(
            f"context 总长度 {total} 超上限 {_CONTEXT_TOTAL_CHAR_LIMIT}(module={module})")


def render_legacy(module: str, context: dict) -> str:
    """复刻基线 render_prompt(module, context)(zh)对 bazi_deep 系列的行为。

    顺序与条件照抄基线:validate → format_map(_StrictFormatDict)→
    special_pattern 追加**版本对应**的 suffix 文件内容 → unknown_hour 只对
    bazi_deep_free 追加 zh 常量后缀(bazi_deep_paid 不挂,基线 slice 拍板)。
    """
    validate_legacy(module, context)
    rendered = TEMPLATES[module].format_map(_StrictFormatDict(dict(context)))
    if context.get("day_master_strength") == "special_pattern":
        rendered += SPECIAL_PATTERN_SUFFIX_BY_VERSION[PROMPT_VERSIONS[module]]
    if (module == "bazi_deep_free"
            and context.get("day_master_strength") == "unknown_hour"):
        rendered += UNKNOWN_HOUR_SUFFIX_ZH
    return rendered
