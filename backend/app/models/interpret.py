"""POST /api/interpret Pydantic v2 schema。

契约对齐最终方案 §3 + MONETIZATION.md(M2 拆分)+ v1 prompt 系统(M0-M7):
- content_hash 提升为顶层必填(设计文档 :209 未显式列出,D2 缓存键需要)
- module ∈ 非 v1 三值 + v1 新八值
  - compatibility_free / compatibility_paid / daily_fortune
    (daily_ask 走独立端点 /api/bazi/daily-ask、daily_fortune_image 走插画生成,都不在本 Literal)
  - v1 新:m0_structure(免费)~ m7_manual(付费),按 v1 prompt 系统模块化
- target_date 与 module 交叉校验(daily_fortune 必填,其他必须 null)
- user_local_id 与 module 交叉校验(PAID_MODULES 必填,其他可选)
- parent_fingerprint 与 module 交叉校验(M1-M7 必填,M0 自身不需要)
- m4_age + m4_current_concern 与 m4_health 交叉校验(必填)
- m5_assets_summary + m5_preference 与 m5_wealth 交叉校验(必填)
- birth 必填(D4 B1,2026-12-03 拍板):prompt 上下文由服务端从出生信息重算命盘后组装,
  客户端不再发 context / context_token;重算 hash 须等于 content_hash(hash 即绑定)
- prompt_version 不在 Request 中(必须来自后端 config.PROMPT_VERSIONS,禁止客户端决定)
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_serializer, field_validator, model_validator

from ..core.tz_resolution import require_utc_offset
from ..module_registry import MODULES
from .bazi import BaziCalculateRequest
from .compatibility import Context


# 静态 Literal(pydantic / 类型检查需要,不能派生);须等于注册表里 entry == "interpret"
# 的模块名,由 tests/test_module_registry.py 锁定。
Module = Literal[
    # 老 module(M2 拆分 + alias + 合盘 M4 拆分 + 每日)
    "compatibility_free", # M4 拆分:2 章免费
    "compatibility_paid", # M4 拆分:4 章付费(需 entitlement)
    "daily_fortune",
    # v1 prompt 系统新 8 个 module(M0 主线 → M7 落地手册)
    # Stage 4 加 Literal + 部分接入;Stage 5 加 PROMPT_VERSIONS + 模板后真正可用
    "m0_structure",       # 免费:识别主线结构,产出 structure_fingerprint
    "m1_talent",          # 免费:天赋能力(innate/trained/defensive)
    "m2_high_low",        # 付费:高配/低配(环境/信念/觉察)
    "m3_system",          # 付费:人生系统模式
    "m4_health",          # 付费:健康续航(需 age + current_concern)
    "m5_wealth",          # 付费:财富结构(需 assets_summary + preference)
    "m6_dynamics",        # 付费:结构动力学(高阶)
    "m7_manual",          # 付费:落地手册
]

# 深度命书章节模块(M0-M7)= 注册表 family="chapter" 的模块(请求 birth = 本命盘,context 以 chart JSON 起头)
CHAPTER_MODULES: frozenset[str] = frozenset(m.name for m in MODULES if m.family == "chapter")

# 付费 module 白名单(替代老 endswith("_paid") 判定;v1 新模块无 _paid 后缀)
# 用 frozenset 作 O(1) 查找;= 注册表里带权益名的模块
PAID_MODULES: frozenset[str] = frozenset(m.name for m in MODULES if m.entitlement is not None)

# 付费 module → entitlement 表存的 base module 名(单一映射,路由层消费)。
# 设计依据 MONETIZATION.md §商品 SKU:单 SKU(deep_analysis.single ¥128)解锁
# 该 content_hash 的**全部**深度付费内容——v1 M2-M7 模块共享同一笔 entitlement
# (MONETIZATION 08-14/08-15 两次章节演化均写明「付费结构(entitlement 校验)不变」)。
# 合盘同理(compatibility.single ¥88)。
_ENTITLEMENT_BASE_MODULE: dict[str, str] = {m.name: m.entitlement for m in MODULES if m.entitlement}


def entitlement_base_module(module: str) -> str:
    """付费 module → entitlement 查询用的 base module 名。

    仅对 PAID_MODULES 内的 module 有意义(路由层保证);键域与 PAID_MODULES
    严格一致(测试断言 set 相等)。传入未知付费 module → RuntimeError 显式暴露
    (说明 PAID_MODULES 加了新值但漏配映射,代码 bug 不静默兜底,对齐
    CLAUDE.md 错误显式传播)。
    """
    try:
        return _ENTITLEMENT_BASE_MODULE[module]
    except KeyError:
        raise RuntimeError(
            f"module={module!r} 在 PAID_MODULES 但不在 _ENTITLEMENT_BASE_MODULE,"
            f"需同步补映射(entitlement 查询无法确定 base module 名)") from None

# 需要 parent_fingerprint(M0 输出)的 module:M1-M7(M0 自身不需要)
# = 有章节上游的模块(同一件事:要注入上游字段的正是这些模块)
CHAPTERS_WITH_UPSTREAM: frozenset[str] = frozenset(m.name for m in MODULES if m.chain_upstream)

# 需要用户输入(M4/M5)的 module
CHAPTERS_NEEDING_USER_INPUT: frozenset[str] = frozenset({"m4_health", "m5_wealth"})

# 合盘模块 = 注册表 family="compat" 的模块(与 prompts.COMPATIBILITY_MODULES 同一派生;这里不经
# prompts import 以免 models → ai.prompts → models 的环)
_COMPAT_MODULES: frozenset[str] = frozenset(m.name for m in MODULES if m.family == "compat")


class InterpretRequest(BaseModel):
    """POST /api/interpret 请求。"""

    content_hash: str = Field(
        ..., max_length=128,
        description="缓存键:深度/每日用命盘 hash,compatibility 用 compatibility_hash,"
                    "daily_fortune 用命盘 hash")
    module: Module
    target_date: date | None = Field(
        None, description="daily_fortune 必填(ISO date),其他 module 必须为 null")
    user_local_id: str | None = Field(
        None, max_length=128,
        description="付费 module 必填(PAID_MODULES),其他可选;"
                    "用于 entitlement 查询(MONETIZATION.md);日志脱敏只留前 8 位")
    question: Any | None = Field(
        None, description="保留字段,MVP 忽略")

    # v1 prompt 系统新字段(M0-M7 链式调用 + 按需模块)
    # max_length 防御:客户端理论上不会超,但 422 比 OOM 优雅(M0 的
    # structure_fingerprint 是 LLM 产出的短语,模板要求短;用户输入也应合理短)
    parent_fingerprint: str | None = Field(
        None, max_length=256,
        description="M0 产出的 structure_fingerprint;M1-M7 必填"
                    "(M0 自身不需要)。用于链式调用缓存隔离 parent_hash 维度。")
    m4_age: int | None = Field(
        None, description="M4(m4_health)必填:年龄", ge=0, le=150)
    m4_current_concern: str | None = Field(
        None, max_length=500,
        description="M4(m4_health)必填:当前困扰(睡眠/疲劳/体重/情绪 等)")
    m5_assets_summary: str | None = Field(
        None, max_length=500,
        description="M5(m5_wealth)必填:资产/收入概况(可粗略)")
    m5_preference: str | None = Field(
        None, max_length=100,
        description="M5(m5_wealth)必填:偏好(保守/平衡/进攻)")

    # D4 B1(2026-12-03 拍板):服务端组装——客户端只发出生信息,后端重算命盘并核对
    # content_hash 相等(hash 即绑定);链字段取自后端缓存行。见 birth_shape_check。
    birth: BaziCalculateRequest = Field(
        ..., description="本命盘出生信息(v1 / daily_fortune;合盘 = A 盘),"
                        "与 /api/bazi/calculate 同一 schema;重算 hash 须等于 content_hash(不等 → 422)")
    birth_b: BaziCalculateRequest | None = Field(
        None, description="服务端组装:合盘 B 盘出生信息(仅 compatibility_* 模块)")
    compat_context: Context | None = Field(
        None, description="服务端组装:合盘语境(仅 compatibility_* 模块)")
    name_a: str | None = Field(None, max_length=40, description="合盘 A 盘称呼(用户输入)")
    name_b: str | None = Field(None, max_length=40, description="合盘 B 盘称呼(用户输入)")

    # 服务端内部承载:resolve_server_context 用组装结果覆写(客户端发了也一律丢弃),
    # 后续「翻译 → 校验 → 渲染 → 算键」只读本字段;不进响应 / 日志。
    context: dict[str, Any] | None = Field(None, exclude=True, repr=False)

    @field_validator("content_hash")
    @classmethod
    def content_hash_not_blank(cls, v: str) -> str:
        normalized = v.strip()
        if not normalized:
            raise ValueError("content_hash 不能为空")
        return normalized

    @field_validator("user_local_id")
    @classmethod
    def user_local_id_stripped(cls, v: str | None) -> str | None:
        """strip 后非空校验(传入 "  " 视为 None,避免 is not None 误判)。"""
        if v is None:
            return None
        normalized = v.strip()
        return normalized or None

    @field_validator("parent_fingerprint")
    @classmethod
    def parent_fingerprint_stripped(cls, v: str | None) -> str | None:
        """strip 后非空校验(同 user_local_id 策略)。"""
        if v is None:
            return None
        normalized = v.strip()
        return normalized or None

    @field_validator("m4_current_concern")
    @classmethod
    def m4_current_concern_stripped(cls, v: str | None) -> str | None:
        if v is None:
            return None
        normalized = v.strip()
        return normalized or None

    @field_validator("m5_assets_summary")
    @classmethod
    def m5_assets_summary_stripped(cls, v: str | None) -> str | None:
        if v is None:
            return None
        normalized = v.strip()
        return normalized or None

    @field_validator("m5_preference")
    @classmethod
    def m5_preference_stripped(cls, v: str | None) -> str | None:
        if v is None:
            return None
        normalized = v.strip()
        return normalized or None

    @model_validator(mode="after")
    def birth_shape_check(self) -> "InterpretRequest":
        """合盘模块须带 birth_b + compat_context,非合盘模块不得带合盘专属字段(显式 422)。"""
        compat_only = [n for n, v in (
            ("birth_b", self.birth_b), ("compat_context", self.compat_context),
            ("name_a", self.name_a), ("name_b", self.name_b)) if v is not None]
        if self.module in _COMPAT_MODULES:
            if self.birth_b is None or self.compat_context is None:
                raise ValueError(
                    "合盘模块须同时提供 birth_b 与 compat_context")
        elif compat_only:
            raise ValueError(
                f"非合盘模块不得携带 {' / '.join(compat_only)}(仅 compatibility_* 模块使用)")
        return self

    @model_validator(mode="after")
    def birth_requires_utc_offset(self) -> "InterpretRequest":
        """birth / birth_b 必须带 utc_offset_seconds(D2 / TASK-32.9)。

        偏移取自排盘响应,客户端只回传:带上它,同一张盘的 hash 与命盘才不随服务端
        tzdata 修订而变。首次排盘(/api/bazi/calculate、合盘的 person_b)保持可选,
        因为那时还没有偏移。缺 → 422。
        """
        require_utc_offset("birth", self.birth)
        if self.birth_b is not None:
            require_utc_offset("birth_b", self.birth_b)
        return self

    @model_validator(mode="after")
    def target_date_matches_module(self) -> "InterpretRequest":
        if self.module == "daily_fortune":
            if self.target_date is None:
                raise ValueError(
                    "module=daily_fortune 时 target_date 必填(ISO date)")
        else:
            if self.target_date is not None:
                raise ValueError(
                    f"module={self.module} 时 target_date 必须为 null"
                    f"(仅 daily_fortune 使用 target_date)")
        return self

    @model_validator(mode="after")
    def paid_module_requires_user_local_id(self) -> "InterpretRequest":
        """付费 module 必须带 user_local_id(entitlement 查询需要)。

        路由层(/api/interpret)会用 (content_hash, module, user_local_id) 查
        entitlement,缺一不可;这里在 schema 层先拦,返 422 比 403 更准确。
        付费判定走 PAID_MODULES 白名单而非 _paid 后缀(v1 模块无后缀但付费)。
        """
        if self.module in PAID_MODULES and not self.user_local_id:
            raise ValueError(
                f"module={self.module} 时 user_local_id 必填"
                f"(付费内容需要 entitlement 校验)")
        return self

    @model_validator(mode="after")
    def chapter_children_require_parent_fingerprint(self) -> "InterpretRequest":
        """章节 prompt:M1-M7 必须带 parent_fingerprint(M0 输出)。

        M0 自身不需要 parent(它是 fingerprint 的产生者)。
        章节之外的模块(daily/compat)不需要 parent。
        链式调用:M0 先跑 → 客户端解析 structure_fingerprint → 注入 M1-M7 请求。
        """
        if self.module in CHAPTERS_WITH_UPSTREAM and not self.parent_fingerprint:
            raise ValueError(
                f"module={self.module} 时 parent_fingerprint 必填"
                f"(M0 产出的 structure_fingerprint,链式调用必需)")
        return self

    @model_validator(mode="after")
    def m4_health_requires_user_inputs(self) -> "InterpretRequest":
        """M4 健康模块必填 age + current_concern(v1 按需模块设计)。

        反向校验:非 m4_health 时 m4_age / m4_current_concern 必须为 null,
        防止客户端对无关 module 塞字段(语义严谨 + 未来扩展不埋雷)。
        """
        if self.module == "m4_health":
            if self.m4_age is None:
                raise ValueError(
                    "module=m4_health 时 m4_age 必填(年龄)")
            if not self.m4_current_concern:
                raise ValueError(
                    "module=m4_health 时 m4_current_concern 必填"
                    "(睡眠/疲劳/体重/情绪 等)")
        else:
            if self.m4_age is not None:
                raise ValueError(
                    f"module={self.module} 时 m4_age 必须为 null"
                    f"(仅 m4_health 使用)")
            if self.m4_current_concern is not None:
                raise ValueError(
                    f"module={self.module} 时 m4_current_concern 必须为 null"
                    f"(仅 m4_health 使用)")
        return self

    @model_validator(mode="after")
    def m5_wealth_requires_user_inputs(self) -> "InterpretRequest":
        """M5 财富模块必填 assets_summary + preference(v1 按需模块设计)。

        反向校验:非 m5_wealth 时 m5_* 必须为 null(同 m4 策略)。
        """
        if self.module == "m5_wealth":
            if not self.m5_assets_summary:
                raise ValueError(
                    "module=m5_wealth 时 m5_assets_summary 必填"
                    "(资产/收入概况,可粗略)")
            if not self.m5_preference:
                raise ValueError(
                    "module=m5_wealth 时 m5_preference 必填"
                    "(保守/平衡/进攻)")
        else:
            if self.m5_assets_summary is not None:
                raise ValueError(
                    f"module={self.module} 时 m5_assets_summary 必须为 null"
                    f"(仅 m5_wealth 使用)")
            if self.m5_preference is not None:
                raise ValueError(
                    f"module={self.module} 时 m5_preference 必须为 null"
                    f"(仅 m5_wealth 使用)")
        return self


class InterpretResponse(BaseModel):
    """POST /api/interpret 响应。"""

    interpretation: str
    prompt_version: int = Field(
        ..., description="后端本次用的版本号(客户端存本地 SwiftData 缓存键对齐用)")
    cached: bool = Field(
        ..., description="是否命中后端缓存(调试/验收用)")
    generated_at: datetime = Field(
        ..., description="ISO 8601 UTC,解读生成时间(缓存命中时为原生成时间)")
    provider: Literal["anthropic", "openai"] = Field(
        ..., description="本次解读实际使用的 AI provider")
    model: str = Field(
        ..., min_length=1, description="本次解读实际使用的模型")
    language: str = Field(
        ...,
        description="本次解读实际使用的语言代码(规范化:zh / zh-hant / en,未来扩展 ja / es)。"
                   "从 X-QiCompass-Lang / Accept-Language header 解析(zh 变体按 D4 展开);"
                   "客户端存入 SwiftData 缓存键对齐用"
                   "(i18n 决策 10 方案 3:后端是 language 事实源)")
    translated_from: str | None = Field(
        None,
        description="D10:译文来源语言(zh / zh-hant / en)。/api/interpret 恒为 null;"
                   "/api/interpret/translate 新翻出译文时 = source_language;"
                   "翻译端点命中缓存时为 null(缓存行可能是任意同语言来源:"
                   "他设备正常生成 / 先前翻译,内容同键等价,不区分)。"
                   "仅埋点/调试用,不进 SQLite(来源只打日志)")

    @field_serializer("generated_at")
    def _serialize_generated_at(self, dt: datetime) -> str:
        """去微秒:iOS .iso8601 dateDecodingStrategy 不支持小数秒。"""
        return dt.replace(microsecond=0).isoformat()


# ---------- D10:翻译端点(POST /api/interpret/translate) ----------

# 支持翻译的 module 白名单 = 注册表 translatable 标记(v1 八模块 + 合盘两件 + 每日运势)。
# 每日运势在列(拍板,i18n-zh-hant-plan.md D10):切语言直接重新生成会扣
# 每日次数,改为「当天已有其它语言解读则翻译(不扣次数、结论不变),无则生成」。
TRANSLATE_MODULES: frozenset[str] = frozenset(m.name for m in MODULES if m.translatable)


class TranslateRequest(InterpretRequest):
    """POST /api/interpret/translate 请求(D10.1)。

    基础字段 = InterpretRequest 全量(**内容按目标语言请求 /api/interpret 时
    会发的那份**——缓存键对齐的前提:两个端点共用「校验→翻译→渲染→算 key」
    共享函数,译文写入的键与目标语言正常生成的键逐字段相等)。

    新增三字段:
    - source_language:原文语言(客户端 SwiftData 缓存行的 language)
    - source_prompt_version:原文缓存行的 prompt_version(≠ 当前版本 → 409
      STALE_SOURCE,原文来自旧 prompt 本来就该重新生成)
    - source_interpretation:原文全文(客户端本地缓存里那份;长度上限由
      路由层按 AI_MAX_OUTPUT_TOKENS 折算,防免费通用翻译器滥用)。
      **服务端防伪**:译文落跨用户共享键,路由层要求该文本逐字存在于后端
      为 (content_hash, module, 当前版本, source_language) 生成过的缓存行,
      不可核验 → 409 STALE_SOURCE(防客户端伪造文本投毒共享缓存)
    """

    source_language: Literal["zh", "zh-hant", "en"] = Field(
        ..., description="原文语言(目标语言从 X-QiCompass-Lang / Accept-Language 解析,"
                        "与 source_language 相同 → 422)")
    source_prompt_version: int = Field(
        ..., ge=1,
        description="原文的 prompt_version(客户端缓存行携带;过期 → 409 STALE_SOURCE)")
    source_interpretation: str = Field(
        ..., description="原文全文(客户端 SwiftData 缓存里的 interpretation)")

    @field_validator("source_interpretation")
    @classmethod
    def source_interpretation_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("source_interpretation 不能为空")
        # 原样返回(不 strip):防伪比对是逐字相等(cache.has_interpretation_text 的
        # SQL `interpretation=?`),客户端回传的原文 = 后端生成返回的原样文本;若在此
        # 去首尾空白,LLM 输出带围栏前导换行/尾随空白的真实原文会永远核验失败 →
        # 409 死路,客户端反复重试并重复扣次数。空白判定只做门,不做改写。
        return v

    @model_validator(mode="after")
    def module_must_support_translation(self) -> "TranslateRequest":
        """白名单(TRANSLATE_MODULES)外的 module → 422(D10.1)。"""
        if self.module not in TRANSLATE_MODULES:
            raise ValueError(
                f"module={self.module} 不支持翻译(白名单: v1 M0-M7 + "
                f"compatibility_free/paid + daily_fortune;alias 老模块"
                f"不投入,见 i18n-zh-hant-plan.md D10)")
        return self


# ---------- 章末反馈(POST /api/interpret/feedback) ----------
# 客户端只报展示层事实(章末「准 / 不准」),prompt_version / provider / model 由后端从
# interpretation_cache 同 (content_hash, module) 最新行 best-effort 反查(用户读的是
# 本地缓存,后端行可能已被清 → 反查 miss 落 NULL,不拒绝)。
# 幂等尽力而为:同 (content_hash, module, client_ip, 日) 重复上报 / 达 IP 日限都回 200,
# 差异只在日志与落表与否(见 ai/feedback_store.py)。


class ChapterFeedbackRequest(BaseModel):
    """章末反馈上报(iOS ChapterFeedbackRequest 镜像,snake_case 同名)。"""

    content_hash: str = Field(
        ..., min_length=8, max_length=64,
        description="命盘内容指纹(与 interpret 同一口径)")
    module: str = Field(
        ..., description="v1 模块 ID(m0_structure 等;CHAPTER_MODULES 外 → 422)")
    verdict: Literal["accurate", "inaccurate"] = Field(
        ..., description="总评:准 / 不准")
    section: str | None = Field(
        None, max_length=64, pattern=r"^[a-z][a-z0-9_]*$",
        description="「不准」时选中的小节 key(snake_case,与模板 JSON 契约同词);"
                    "None = 只记总评(「准」或未选小节的「不准」)")
    app_language: str = Field(
        "zh", pattern=r"^(zh|zh-hant|en)$",
        description="展示语言 wire 值(分析时按语言切的辅助维度)")

    @field_validator("module")
    @classmethod
    def module_must_be_chapter(cls, v: str) -> str:
        """反馈只对章节(M0-M7)有意义;其它 module → 422。"""
        if v not in CHAPTER_MODULES:
            raise ValueError(
                f"module={v} 不在 v1 模块集(反馈只收 M0-M7)")
        return v


class ChapterFeedbackResponse(BaseModel):
    """章末反馈响应:恒 ok(幂等;重复 / 达限与首次回应相同)。"""

    status: Literal["ok"] = "ok"
