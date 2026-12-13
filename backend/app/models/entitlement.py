"""POST /api/entitlement/redeem Pydantic v2 schema(M2b)。

iOS StoreKit2 完成购买 → 拿到 transactionId → 调此接口写后端 entitlement 表。
后端调 Apple 验证 + 写表 + 返回 entitled=true。

契约对齐 MONETIZATION.md §购买+校验流程 / §商品 SKU 列表。
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_serializer, field_validator, model_validator

from .bazi import BaziCalculateRequest
from .compatibility import Context


# Apple 商品 SKU(对齐 MONETIZATION.md §商品 SKU 列表)
# 客户端用这个跟 iOS StoreKit2 Product.products() 拿到的 product.id 对齐
ProductId = Literal[
    "com.qicompass.deep_analysis.single",  # 深度解析单次解锁
    "com.qicompass.compatibility.single",  # 合盘单次解锁(M4 启用)
]

# Entitlement 表的 module 字段(基础名,不含 _free/_paid 后缀)
EntitlementModule = Literal[
    "bazi_deep",
    "compatibility",
]

# product_id ↔ module 固定映射(2026-09-28 恢复购买跨 SKU 修复)。
# redeem 的 module 由客户端上报,历史上有两类错配:
# ① iOS restorePurchases 用付费墙 ambient module redeem 其他 SKU 的
#    未 finish 交易——消耗型一经 finish 绑定不可逆,深度解析的钱会被
#    永久兑成合盘权益;
# ② 任意客户端拿便宜 SKU 的交易按贵 module redeem(提权)。
# 后端按 Apple 验证返回的 product_id 反查 module,与 req.module 不一致
# 即拒绝,不再信任客户端声明的 module。
# 双端各一份(iOS 侧 PurchaseManager.module(forProductID:) + PaywallModule 配对,
# 常量 EntitlementDTOs.swift):同一 SKU 两边 module 值不同会走「客户端 guard
# 放行 → 后端 403 → 客户端终态 finish()」销毁已付款交易。改此表必须同步改
# iOS 侧并跑 `python3 tools/check_sku_sync.py` PASS(2026-09-30 起为守护栏)。
PRODUCT_MODULE_MAP: dict[str, str] = {
    "com.qicompass.deep_analysis.single": "bazi_deep",
    "com.qicompass.compatibility.single": "compatibility",
}


class EntitlementRedeemRequest(BaseModel):
    """POST /api/entitlement/redeem 请求。

    iOS StoreKit2 完成购买后立即调用,把 transactionId 同步到后端。
    后端调 Apple 验证 → 写表 → 返回 entitled=true。
    """

    transaction_id: str = Field(
        ..., description="Apple JWS transactionId(全局唯一 PK)",
        min_length=1)
    product_id: ProductId = Field(
        ..., description="Apple product_id,必须匹配后端 SKU 注册")
    content_hash: str = Field(
        ..., description="命盘 hash(深度解析)或 compatibility_hash(合盘)")
    module: EntitlementModule = Field(
        ..., description="基础 module 名(bazi_deep / compatibility),不含 _free/_paid")
    user_local_id: str = Field(
        ..., description="客户端生成的 UUID(未登录购买兜底维度;登录后跟 user_id 共存用于历史溯源)",
        min_length=1)

    @field_validator("transaction_id", "content_hash", "user_local_id")
    @classmethod
    def _strip_and_nonblank(cls, v: str) -> str:
        """strip + 非空校验(避免 "   " 通过)。"""
        normalized = v.strip()
        if not normalized:
            raise ValueError("字段不能为空或纯空白")
        return normalized


class EntitlementRedeemResponse(BaseModel):
    """POST /api/entitlement/redeem 响应。

    失败时不返回此 schema(直接 raise → 错误响应);
    成功时 entitled 永远为 True(类型层面用 Literal[True] 强制)。
    """

    entitled: Literal[True] = Field(
        ..., description="成功标志(永远 True;失败走错误响应)")
    transaction_id: str = Field(
        ..., description="Apple JWS transactionId(回显)")
    purchased_at: datetime = Field(
        ..., description="ISO 8601 UTC,后端写表的时间")
    original_purchase_date: datetime = Field(
        ..., description="ISO 8601 UTC,Apple 返回的原始购买时间")

    @field_serializer("purchased_at")
    def _serialize_purchased_at(self, dt: datetime) -> str:
        """去微秒(对齐 InterpretResponse 的 generated_at 序列化风格)。"""
        return dt.replace(microsecond=0).isoformat()

    @field_serializer("original_purchase_date")
    def _serialize_original_purchase_date(self, dt: datetime) -> str:
        return dt.replace(microsecond=0).isoformat()


class EntitlementListItem(BaseModel):
    """GET /api/entitlement/list 单条记录。

    iOS 登录后批量同步用:把当前 user_id 下所有 entitlement 拉回本地 SwiftData,
    支持跨设备 / 重装 / 退登回登场景的购买找回。
    """

    transaction_id: str = Field(..., description="Apple JWS transactionId(全局唯一 PK)")
    product_id: ProductId = Field(..., description="Apple product_id")
    content_hash: str = Field(..., description="命盘 hash(深度解析)或 compatibility_hash(合盘)")
    module: EntitlementModule = Field(..., description="基础 module 名")
    user_local_id: str = Field(..., description="客户端 UUID(老数据;新数据也有,留作历史溯源)")
    user_id: str | None = Field(default=None, description="后端 qicompass_user.id(新数据填,老数据可能为 None)")
    purchased_at: datetime = Field(..., description="ISO 8601 UTC,后端写表时间")
    original_purchase_date: datetime = Field(..., description="ISO 8601 UTC,Apple 返回的原始购买时间")
    is_active: bool = Field(..., description="true=有效;false=已退款/撤销")
    refunded_at: datetime | None = Field(default=None, description="退款时间(仅 is_active=false 且 reason=refund)")
    revoked_at: datetime | None = Field(default=None, description="撤销时间(仅 is_active=false 且 reason=revoke)")

    @field_serializer("purchased_at")
    def _serialize_purchased_at(self, dt: datetime) -> str:
        return dt.replace(microsecond=0).isoformat()

    @field_serializer("original_purchase_date")
    def _serialize_original_purchase_date(self, dt: datetime) -> str:
        return dt.replace(microsecond=0).isoformat()

    @field_serializer("refunded_at")
    def _serialize_refunded_at(self, dt: datetime | None) -> str | None:
        return dt.replace(microsecond=0).isoformat() if dt else None

    @field_serializer("revoked_at")
    def _serialize_revoked_at(self, dt: datetime | None) -> str | None:
        return dt.replace(microsecond=0).isoformat() if dt else None


class EntitlementListResponse(BaseModel):
    """GET /api/entitlement/list 响应。"""

    entitlements: list[EntitlementListItem] = Field(
        default_factory=list,
        description="当前 user_id 下的全部 entitlement(含 inactive,客户端自行筛选)",
    )


# ---------- 权益改绑(TASK-32.4 / D1 补充,2026-12-13)----------

RebindStatus = Literal[
    "not_available", "rebound", "revertible", "already_rebound",
    "same_chart", "target_entitled", "movable",
]

REBIND_MAX_ITEMS = 10


class RebindItem(BaseModel):
    """改绑的一项:一笔购买 + 它要转到的新盘(按新出生信息)。

    目标盘的 hash 由服务端按 birth(合盘再加 birth_b 与 compat_context)重算,
    客户端不给 hash——hash 即绑定,客户端给的值不作数。
    """

    transaction_id: str = Field(..., min_length=1, description="要改绑的那笔购买")
    module: EntitlementModule = Field(
        ..., description="深度解析 = bazi_deep;合盘 = compatibility")
    birth: BaziCalculateRequest = Field(
        ..., description="新盘的出生信息(深度解析 = 新盘;合盘 = A 盘,即用户自己)。"
        "必须带 utc_offset_seconds(取自排盘响应)且时辰已知")
    birth_b: BaziCalculateRequest | None = Field(
        None, description="合盘必填:对方(B 盘)的新出生信息;深度解析必须为空")
    compat_context: Context | None = Field(
        None, description="合盘必填:合盘语境;深度解析必须为空")

    @field_validator("transaction_id")
    @classmethod
    def _strip_and_nonblank(cls, v: str) -> str:
        normalized = v.strip()
        if not normalized:
            raise ValueError("字段不能为空或纯空白")
        return normalized

    @model_validator(mode="after")
    def shape_matches_module(self) -> "RebindItem":
        """字段形状与 module 一致;出生信息必须是「之后回传偏移」的形态。"""
        is_compat = self.module == "compatibility"
        if is_compat and (self.birth_b is None or self.compat_context is None):
            raise ValueError("module=compatibility 时 birth_b 与 compat_context 必填")
        if not is_compat and (self.birth_b is not None or self.compat_context is not None):
            raise ValueError("module=bazi_deep 时 birth_b 与 compat_context 必须为空")
        for label, birth in (("birth", self.birth), ("birth_b", self.birth_b)):
            if birth is None:
                continue
            if birth.utc_offset_seconds is None:
                raise ValueError(f"{label} 必须带 utc_offset_seconds(取自排盘响应)")
            if not birth.hour_known:
                raise ValueError(f"{label} 必须是时辰已知的盘(时辰未知 / 日柱歧义盘不可改绑)")
        return self


class EntitlementRebindRequest(BaseModel):
    """POST /api/entitlement/rebind 请求:批量、全有或全无。"""

    user_local_id: str = Field(
        ..., description="本机安装 ID(与 redeem 同口径:匿名请求的本人核对维度)",
        min_length=1)
    dry_run: bool = Field(False, description="true = 只返回每项状态,不写库")
    items: list[RebindItem] = Field(
        ..., min_length=1, max_length=REBIND_MAX_ITEMS,
        description="要改绑的购买;一次 1–10 项,transaction_id 不得重复")

    @field_validator("user_local_id")
    @classmethod
    def _strip_and_nonblank(cls, v: str) -> str:
        normalized = v.strip()
        if not normalized:
            raise ValueError("字段不能为空或纯空白")
        return normalized

    @model_validator(mode="after")
    def transaction_ids_unique(self) -> "EntitlementRebindRequest":
        seen: set[str] = set()
        for item in self.items:
            if item.transaction_id in seen:
                raise ValueError(f"items 里 transaction_id 重复:{item.transaction_id}")
            seen.add(item.transaction_id)
        return self


class RebindItemResult(BaseModel):
    """改绑结果里的一项。"""

    transaction_id: str
    module: EntitlementModule
    status: RebindStatus = Field(
        ..., description="not_available / rebound / revertible / already_rebound / "
        "same_chart / target_entitled / movable;提交成功时每项都是 rebound")
    to_hash: str = Field(..., description="本次目标盘的 hash(服务端算出)")
    rebound_at: datetime | None = Field(
        None, description="首次改绑的时间(ISO 8601 UTC);没有改绑记录时为 null")
    reverted_at: datetime | None = Field(
        None, description="改回最初那张盘的时间;未改回为 null")

    @field_serializer("rebound_at", "reverted_at")
    def _serialize(self, dt: datetime | None) -> str | None:
        return dt.replace(microsecond=0).isoformat() if dt else None


class EntitlementRebindResponse(BaseModel):
    """POST /api/entitlement/rebind 响应。"""

    dry_run: bool
    items: list[RebindItemResult]
