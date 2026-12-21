"""POST /api/public/chart 的请求 / 响应模型(官网免费排盘器,TASK-45.1;规格 S09)。

请求复用 App 排盘请求的全部校验(`BaziCalculateRequest`:裸钟面 + IANA 时区 + 物理真值,
未知字段 422);响应是引擎结果的白名单裁剪——只留官网展示要用的字段,`extra="forbid"` +
`from_engine_result` 的显式挑字段,保证 content_hash / prompt 字段 / App 专用字段不可能
「顺手」漏出去(加字段只能改这个文件,tests/test_public_chart.py 锁了字段集合)。
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel, ConfigDict, PlainSerializer, field_validator,
)

from .bazi import (
    BaziCalculateRequest, CalcRuleSnapshot, ElementBalance, LuckPillar, LunarNewYearYear,
    PillarAmbiguity, Pillars, ShenshaItem,
)


class PublicChartRequest(BaziCalculateRequest):
    """官网公开排盘请求:与 App 排盘请求同一套校验,另禁 `utc_offset_seconds`。

    D2(TASK-32.2):偏移永远来自服务端响应,不从表单来。官网表单没有「存档偏移」可回传,
    这条端点又只排一次盘、没有后续请求——所以偏移恒由服务端按 `timezone` 解析;请求带
    了偏移就 422(否则任何访客都能拿任意偏移排出一张与 tzdata 无关的盘)。
    """

    @field_validator("utc_offset_seconds")
    @classmethod
    def _no_client_supplied_offset(cls, v: int | None) -> int | None:
        if v is not None:
            raise ValueError(
                "utc_offset_seconds 不适用于公开排盘端点:偏移由服务端按 timezone 解析"
                "(D2:偏移永远来自服务端响应,不从表单来)")
        return v


def _isoformat_whole_second(value: datetime | None) -> str | None:
    """真太阳时去微秒:与 BaziCalculateResponse 的序列化同口径,两端点的 true_solar_time 逐字段相等
    (App 侧这样做是因为 iOS 解码器不支持小数秒;这里只为「同盘」的字符串级一致)。"""
    if value is None:
        return None
    return value.replace(microsecond=0).isoformat()


class PublicChartResponse(BaseModel):
    """POST /api/public/chart 响应:引擎结果的白名单裁剪(S09 第 3 条 + 任务书 45.1 第 3 条)。

    与 `/api/bazi/calculate` **同盘**:下面每个字段都与该端点同名同值(逐字段相等的回归在
    tests/test_public_chart.py)。这里**没有**的:content_hash、utc_offset_seconds、命宫 /
    身宫 / 胎元、anchor_sentence、meta / ten_god_weights / useful_god_candidates(prompt 注入
    字段)、生肖关系 / born_before_lichun / past_node(App 生肖屏专用)、current_*(随「现在」
    变)、boundary_warning(中文自由文本;结构化等价物是 dst_flags + clock_time_pillars)。

    字段分组:
    - 四柱 / 五行计数 / 旺衰与喜忌(引擎 compute_xiji 的输出整块透出)/ 神煞 / 大运
    - 真太阳时:修正量 + 修正后的钟面(时辰未知 → null)/ 钟表时间对照柱(设计稿「still 巳时」
      那句对照的就是它;真太阳时跨时辰 / 跨日的唯一结构化信号)/ dst_flags(时制边角码)
    - 生肖(TASK-46 生肖查询用):年支生肖、农历新年口径年柱(与立春不一致时才有)、柱歧义标记
      (立春日 + 时辰未知 → 年柱 null,不猜)
    - 使用的规则:calc_rule_snapshot 原样(sect / zi_hour_rule / 库版本 / 喜忌规则版本等)
    """

    model_config = ConfigDict(extra="forbid")

    true_solar_time: Annotated[
        datetime | None,
        PlainSerializer(_isoformat_whole_second, return_type=str | None, when_used="json"),
    ]
    true_solar_offset_minutes: float

    pillars: Pillars
    element_balance: ElementBalance

    # 决策 1 喜忌 —— 扶抑+调候+从格检测(D3):从格 → 列表留空 + strength=special_pattern
    favorable_elements: list[str]
    unfavorable_elements: list[str]
    day_master_strength: (Literal[
        "strong", "weak", "balanced", "special_pattern", "unknown_hour"
    ] | None)
    tiaoshou_applied: bool
    xiji_method: str | None
    pattern_hint: Literal["zhuanwang", "cong"] | None

    # 决策 2 神煞(《三命通会》20 个;时辰未知按可用柱查 → shensha_incomplete=True)
    shensha: list[ShenshaItem]
    shensha_incomplete: bool

    # 大运(引擎已跳过 index=0 童限;月柱歧义 → 空列表)
    luck_pillars: list[LuckPillar]

    # 生肖(TASK-46 生肖查询):年支生肖 / 农历新年口径对照 / 柱歧义标记
    year_branch_zodiac: str | None
    lunar_new_year_year: LunarNewYearYear | None
    pillar_ambiguity: PillarAmbiguity | None

    # 钟表时间对照柱(时辰未知 → null)+ 时制边角结构化码
    clock_time_pillars: dict[str, str] | None
    dst_flags: list[str]

    # 使用的规则(sect=1 / zi_hour_rule / 库版本 / 喜忌规则版本 / 时辰未知与歧义状态)
    calc_rule_snapshot: CalcRuleSnapshot

    @classmethod
    def from_engine_result(cls, result: Mapping[str, Any]) -> "PublicChartResponse":
        """从引擎结果 dict 里**只**挑本模型声明的字段(白名单裁剪)。

        引擎结果还带 content_hash / utc_offset_seconds / meta 等 App 与 prompt 专用字段,
        这里一律不读;模型 extra="forbid",直接 `cls(**result)` 会校验失败——裁剪必须经此
        函数。引擎不再提供某个字段时这里 KeyError(= 契约漂移,由路由层转成 500,不静默)。
        """
        return cls.model_validate({name: result[name] for name in cls.model_fields})
