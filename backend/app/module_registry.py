"""模块注册表:每个 prompt 模块的属性只在这里声明一次,其余按模块划分的集合都从
MODULES 派生(各集合保留原名、原位置,定义处只剩一行派生表达式)。

只用标准库、不 import 任何 app 内模块(避免循环依赖:config / models / prompts
都会 import 本文件)。

例外——不派生、留在原处,由 tests/test_module_registry.py 锁定与注册表一致:
- PROMPT_VERSIONS:版本号的唯一来源,留在 ai/prompts.py(bump 流程不变,注册表不重复存)
- REQUIRED_FIELDS / CHAPTER_CHAIN_PRODUCER / _FIELD_CHAR_LIMITS:字段级 prompt 契约,留在 ai/prompts.py
- Module:pydantic 需要静态 Literal,留在 models/interpret.py(须等于 entry == "interpret" 的模块)

加一个模块:在 MODULES 加一行 → 三语模板 + REQUIRED_FIELDS + PROMPT_VERSIONS,其余自动派生
(见 docs/ONBOARDING.md「加一个模块要改哪里」)。
"""

from __future__ import annotations

from dataclasses import dataclass

# 入口(entry)
INTERPRET = "interpret"   # POST /api/interpret(= models.interpret.Module Literal)
ASK = "ask"               # POST /api/bazi/daily-ask(独立端点,自带请求模型)
IMAGE = "image"           # 每日运势插画:无 .md 模板,prompt 由 ai/image_prompt.py 拼装
TRANSLATE = "translate"   # POST /api/interpret/translate 专用模板,不消费 context


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    entry: str                       # 入口,取值见上方常量
    entitlement: str | None          # 付费模块的权益基础名(models.entitlement.EntitlementModule 取值);None = 免费
    family: str | None               # 请求形状族:"chapter"(深度命书 M0-M7)/ "compat" / "daily"(InterpretRequest.birth_shape_check 等按族校验);None = 非入口模块
    temperature: float               # resolve_temperature 取值;插画的值不被消费,只为 MODULE_TEMPERATURES 全覆盖
    translatable: bool               # 是否在翻译端点白名单 TRANSLATE_MODULES(i18n-zh-hant-plan.md D10.1)
    chain_upstream: tuple[str, ...]  # v1 章节上游(拓扑序,含全部祖先——走查到某层要按该层 REQUIRED 重渲染);
                                     # 非 v1 模块与 m0_structure 为空
    effort: str | None = None        # 思考强度("low" / "high" / "max"),resolve_effort 取值,只有 AnthropicClient 会发;
                                     # None = 不发,用供应商默认(z.ai glm-5.3 默认最高档)。取舍见 config.MODULE_EFFORTS

    @property
    def paid(self) -> bool:
        """付费 ⇔ 有权益名(同一个事实:付费模块都由某笔 entitlement 解锁)。"""
        return self.entitlement is not None


MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec(
        name="compatibility_free", entry=INTERPRET, entitlement=None,
        family="compat", temperature=0.6, translatable=True, chain_upstream=(),
        effort="low"),
    ModuleSpec(
        name="compatibility_paid", entry=INTERPRET, entitlement="compatibility",
        family="compat", temperature=0.6, translatable=True, chain_upstream=(),
        effort="low"),
    ModuleSpec(
        name="daily_fortune", entry=INTERPRET, entitlement=None,
        family="daily", temperature=0.6, translatable=True, chain_upstream=(),
        effort="low"),
    ModuleSpec(
        name="daily_ask", entry=ASK, entitlement=None,
        family="daily", temperature=0.6, translatable=False, chain_upstream=(),
        effort="low"),
    ModuleSpec(
        name="daily_fortune_image", entry=IMAGE, entitlement=None,
        family=None, temperature=0.6, translatable=False, chain_upstream=()),
    # v1 prompt 系统:M0-M2 结构层求稳用 0.3,M3-M7 叙述层用 0.6
    ModuleSpec(
        name="m0_structure", entry=INTERPRET, entitlement=None,
        family="chapter", temperature=0.3, translatable=True, chain_upstream=(),
        effort="low"),
    ModuleSpec(
        name="m1_talent", entry=INTERPRET, entitlement=None,
        family="chapter", temperature=0.3, translatable=True,
        chain_upstream=("m0_structure",),
        effort="low"),
    ModuleSpec(
        name="m2_high_low", entry=INTERPRET, entitlement="bazi_deep",
        family="chapter", temperature=0.3, translatable=True,
        chain_upstream=("m0_structure", "m1_talent"),
        effort="low"),
    ModuleSpec(
        name="m3_system", entry=INTERPRET, entitlement="bazi_deep",
        family="chapter", temperature=0.6, translatable=True,
        chain_upstream=("m0_structure", "m1_talent", "m2_high_low"),
        effort="low"),
    ModuleSpec(
        name="m4_health", entry=INTERPRET, entitlement="bazi_deep",
        family="chapter", temperature=0.6, translatable=True,
        chain_upstream=("m0_structure", "m1_talent"),
        effort="low"),
    ModuleSpec(
        name="m5_wealth", entry=INTERPRET, entitlement="bazi_deep",
        family="chapter", temperature=0.6, translatable=True,
        chain_upstream=("m0_structure", "m1_talent", "m2_high_low", "m3_system"),
        effort="low"),
    ModuleSpec(
        name="m6_dynamics", entry=INTERPRET, entitlement="bazi_deep",
        family="chapter", temperature=0.6, translatable=True,
        chain_upstream=("m0_structure", "m1_talent", "m2_high_low"),
        effort="low"),
    ModuleSpec(
        name="m7_manual", entry=INTERPRET, entitlement="bazi_deep",
        family="chapter", temperature=0.6, translatable=True,
        chain_upstream=("m0_structure", "m1_talent", "m2_high_low", "m3_system",
                        "m6_dynamics"),
        effort="low"),
    ModuleSpec(
        name="translate", entry=TRANSLATE, entitlement=None,
        family=None, temperature=0.2, translatable=False, chain_upstream=()),
)
