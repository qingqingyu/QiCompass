"""每日配额:免费/付费分桶、扣/退/peek 与 entitlement 检查(两端点共用)。

本文件由 TASK-30.10 从 api/interpret.py 纯搬移而来(函数体/常量/docstring 未改),
职责边界见包 __init__.py。
"""

from __future__ import annotations

import logging
from typing import Any, Final, NoReturn

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from ...ai.prompts import COMPATIBILITY_MODULES
from ...config import FREE_DAILY_LIMIT, PAID_DAILY_LIMIT, REFUND_DAILY_LIMIT
from ...entitlement import EntitlementStore
from ...errors import EntitlementNotFoundError, InterpretationCacheError, QuotaExceededError
from ...models.interpret import (
    InterpretRequest, PAID_MODULES, CHAPTERS_NEEDING_USER_INPUT, entitlement_base_module,
)

logger = logging.getLogger(__name__)


async def _require_entitlement(
    request: Request,
    req: InterpretRequest,
    current_user_id: str | None,
    request_id: str,
) -> dict[str, Any] | None:
    """付费 module 的 entitlement 检查(/api/interpret 与 /translate 同一道)。

    权益与语言无关:翻译不另收费、不消耗任何次数(D10.1)。
    返回命中的 entitlement 记录:付费配额桶键取**记录自身的 owner**(user_id 优先,
    空则 user_local_id)——get_active 是「user_id 优先、user_local_id 兜底」的双轨
    匹配,同一条 ulid 购买的记录可被 N 个登录账号命中,若桶键用请求身份
    (current_user_id or ulid),切账号即可叠开 N 个付费桶;按记录 owner 分桶,同一笔
    购买恒定共享一个桶。免费 module 返回 None(调用方不消费)。
    """
    if req.module not in PAID_MODULES:
        return None
    base_module = entitlement_base_module(req.module)
    entitlement_store: EntitlementStore = request.app.state.entitlement_store
    try:
        entitlement = await run_in_threadpool(
            entitlement_store.get_active,
            content_hash=req.content_hash,
            module=base_module,
            user_local_id=req.user_local_id,  # type: ignore[arg-type]
            user_id=current_user_id,
        )
    except Exception as e:
        logger.exception(
            "interpret.entitlement_check_failed request_id=%s "
            "content_hash=%s module=%s error=%r",
            request_id, req.content_hash, req.module, e)
        raise InterpretationCacheError(
            f"entitlement 查询失败({type(e).__name__}): {e}",
            request_id=request_id, content_hash=req.content_hash,
        ) from e
    if entitlement is None:
        logger.warning(
            "interpret.entitlement_not_found request_id=%s "
            "content_hash=%s base_module=%s",
            request_id, req.content_hash, base_module)
        raise EntitlementNotFoundError(
            f"未找到有效 entitlement(module={base_module} "
            f"content_hash={req.content_hash})",
            request_id=request_id, content_hash=req.content_hash,
        )
    return entitlement


def _paid_bucket_owner(
    entitlement: dict[str, Any] | None,
    req: InterpretRequest, current_user_id: str | None,
) -> str:
    """付费桶键的 owner token:命中的 entitlement 记录自身主体,请求身份只作兜底
    (免费 module / 极端缺记录时不应触达)。

    返回值带 id 类型前缀(`user:` / `ulid:`):user_id 与 user_local_id 同为
    客户端/服务端各自铸造的 UUID 字符串,共用一个键空间——不加区分时
    `paid:ent:{uuid}` 理论上可被两种身份形态撞键(概率 ~0 但格式上不可证伪)。
    前缀是**纯键空间切分**,不改变分桶语义:同一笔记录恒定同一个桶。无前缀的
    旧格式计数行按 day 键自然过期,无迁移。"""
    if entitlement:
        if entitlement.get("user_id"):
            return f"user:{entitlement['user_id']}"
        if entitlement.get("user_local_id"):
            return f"ulid:{entitlement['user_local_id']}"
    if current_user_id:
        return f"user:{current_user_id}"
    return f"ulid:{req.user_local_id}"


def _normalize_client_ip(host: str) -> str:
    """匿名 bucket 的 IP 归一化:IPv6 收敛到 /64 前缀。

    IPv6 用户有 2^64 地址空间,单地址作 bucket 可换地址无限刷免费额度;
    收敛到 /64(运营商会分给一个子网的典型粒度)封死此通道。IPv4 原样。

    IPv4 映射形态的 IPv6 地址(`::ffff:a.b.c.d`)必须先解出内层 IPv4:双栈
    socket / 部分反代把 IPv4 对端写成映射形态,若直接按 IPv6 /64 归并,`::ffff:*`
    全部落到 `::/64` 同一个网络地址——**全站 IPv4 匿名用户被并进一个配额桶**
    (`::ffff:1.2.3.4` 与 `::ffff:5.6.7.8` 均归并为 `::/64`)。解出后按普通 IPv4
    单地址分桶。非 IP 字符串(测试桩 / 异常环境)原样返回。
    """
    if ":" not in host:
        return host
    import ipaddress
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(addr, ipaddress.IPv6Address):
        mapped = addr.ipv4_mapped
        if mapped is not None:
            return str(mapped)
        return str(ipaddress.IPv6Network(f"{host}/64", strict=False))
    # IPv6 字面量之外能解析成 IPv4 的(理论不可达:无冒号已在顶部返回;
    # 带冒号的 IPv4 不存在)——按解析结果原样返回,行为可预测
    return str(addr)


def _free_quota_bucket(request: Request, current_user_id: str | None) -> str:
    """免费配额 bucket:登录按 user_id,匿名按客户端 IP(user_local_id 客户端
    可伪造,不作 bucket;IP 经 _normalize_client_ip 归一化)。"""
    if current_user_id:
        return f"user:{current_user_id}"
    host = request.client.host if request.client else "unknown"
    # 桶值存带密钥摘要(前缀保留区分桶类型);先归一再摘要
    from ...core.ip_digest import FREE_QUOTA_IP_PURPOSE, ip_digest
    return f"ip:{ip_digest(_normalize_client_ip(host), FREE_QUOTA_IP_PURPOSE)}"


def _quota_tier(req: InterpretRequest) -> tuple[str, int]:
    """配额分档:免费/付费**分档计数**互不挤兑(维度差异见 _quota_bucket:免费 =
    user_id | 归一化 IP,付费 = entitlement 主体);付费上限 PAID_DAILY_LIMIT 拦的是
    M4/M5 换输入无限烧 LLM 的脚本滥用,不影响任何正常单用户 usage。
    """
    if req.module in PAID_MODULES:
        return "paid", PAID_DAILY_LIMIT
    return "free", FREE_DAILY_LIMIT


def _quota_bucket(
    request: Request, req: InterpretRequest, current_user_id: str | None,
    paid_owner: str | None = None,
) -> str:
    """配额 bucket:免费 = (user_id | 归一化 IP) 无前缀旧格式;付费 = 购买主体。

    付费桶按 entitlement 主体(登录 user_id / 匿名 user_local_id)而非请求身份或 IP:
    按 IP 计会让 CGNAT/运营商 NAT 后的付费用户共享 PAID_DAILY_LIMIT,换 IP 即重置,
    既拦不住滥用又误伤正常付费;按购买主体则付费调用必先过 _require_entitlement,
    伪造 user_local_id 无权益 403 在前,轮换身份 = 丢权益。残留:restore 重绑新
    user_local_id 可开新桶,但每桶都要一轮 Apple 校验往返(记录于
    docs/维持不修决策评审-2026-10-08.md 附七,维持不修)。
    owner 取**命中的 entitlement 记录自身主体**(`_paid_bucket_owner`,带 user:/ulid:
    类型前缀)——get_active 双轨匹配(user_id 优先、ulid 兜底)下,同一笔匿名购买可被
    N 个登录账号命中,按请求身份分桶 = 切账号叠开 N 个付费桶;按记录 owner 分桶,
    同一笔购买恒定一个桶。免费桶保持无前缀旧格式(既有计数行不失效);无前缀的
    旧付费计数行按 day 键自然过期,无迁移。
    """
    tier, _ = _quota_tier(req)
    if tier == "paid":
        owner = paid_owner or _paid_bucket_owner(None, req, current_user_id)
        return f"paid:ent:{owner}"
    return _free_quota_bucket(request, current_user_id)


async def _quota_exhausted(
    request: Request, req: InterpretRequest,
    current_user_id: str | None, day: str, paid_owner: str | None = None,
) -> bool:
    """配额 peek(只读不消费;免费/付费分档)。

    翻译端点在「目标缓存 miss 之后、源链重建(逐上游行重渲染,CPU 最重)之前」
    用:达限 bucket 直接 429,堵住「换 parent_fingerprint → 目标键必 miss →
    无限重放链重建烧 CPU」的放大通道(链重建本身不计配额,「缓存命中即免重建」
    挡不住主动 miss)。缓存命中路径在 peek 之前返回,不受影响。
    付费同样 peek:factory 内的 PAID_DAILY_LIMIT 硬闸只界定 **LLM 烧次**,不界定
    走查重放——付费桶耗尽后持 entitlement 者换链字段值重放,每次仍跑完整走查;
    peek 与 enforce 同 tier 同桶(见 _quota_tier/_quota_bucket),合法达限用户的
    目标缓存命中不受影响(命中先返回)。
    """
    from ...quota.store import FreeLLMQuotaStore
    store: FreeLLMQuotaStore = request.app.state.free_quota_store
    tier, limit = _quota_tier(req)
    bucket = _quota_bucket(request, req, current_user_id, paid_owner)
    count = await run_in_threadpool(
        store.get_count, bucket=bucket, day=day)
    return count >= limit


def _raise_quota_exceeded(content_hash: str, *, tier: str, limit: int) -> NoReturn:
    """达限 429(文案/错误面单一来源,免费/付费分档)。

    factory 内 enforce 扣费失败与 translate 走查前 peek 达限共用同一错误面——
    客户端只认一种 QUOTA_EXCEEDED,字面量必须永不漂移,故收口在此。
    """
    if tier == "paid":
        message = f"今日解读生成次数已达服务端每日上限({limit}/日),明日再来"
    else:
        message = f"今日免费解读生成次数已达服务端上限({limit}/日),明日再来"
    raise QuotaExceededError(message, content_hash=content_hash)


async def _enforce_daily_quota(
    request: Request,
    req: InterpretRequest,
    current_user_id: str | None,
    day: str,
    paid_owner: str | None = None,
) -> None:
    """真烧 LLM 前的每日服务端配额(免费/付费各自分桶计数,付费不豁免)。

    只在缓存未命中、即将调用 provider 的路径上执行(缓存命中零成本不计)。
    bucket:登录按 user_id,匿名按 IP(user_local_id 客户端可伪造,不作
    bucket);免费/付费分桶(见 _quota_bucket)。
    达限 → QuotaExceededError(429),不静默降级。

    `day` 由调用方(生成 factory)一次性算出并同时传给 enforce/refund——
    避免扣与退各自取「现在」导致 UTC 跨午夜时退款打到 day N+1 的空行,
    泄漏 1 次计数。
    """
    from ...quota.store import FreeLLMQuotaStore
    store: FreeLLMQuotaStore = request.app.state.free_quota_store
    tier, limit = _quota_tier(req)
    bucket = _quota_bucket(request, req, current_user_id, paid_owner)
    ok = await run_in_threadpool(
        store.try_consume, bucket=bucket, day=day, limit=limit)
    if not ok:
        logger.warning(
            "interpret.quota_exceeded tier=%s bucket=%s day=%s limit=%d "
            "module=%s content_hash=%s",
            tier, bucket, day, limit, req.module, req.content_hash)
        _raise_quota_exceeded(req.content_hash, tier=tier, limit=limit)


async def _refund_daily_quota(
    request: Request,
    req: InterpretRequest,
    current_user_id: str | None,
    day: str,
    paid_owner: str | None = None,
) -> None:
    """配额退款(compensating action;免费/付费同款,按各自 tier 桶退)。

    分类:provider 抛错(服务商故障)与 LLM 正常返回后的**非用户过错**
    失败(v1 JSON 契约/截断、翻译保真)退;禁词命中等用户输入可触发的
    失败不退(伪造触发禁词的输入若退款 = 免费烧 LLM 不扣额的通道)。
    防刷:退款按 (bucket, day) 计数,超过 REFUND_DAILY_LIMIT 封顶不退。
    退款失败只记日志不遮蔽主错误(退款是补偿动作,非主路径)。

    `day` 由调用方一次性算出(与 enforce 同一 day,防跨午夜退款打空行)。
    """
    from ...quota.store import FreeLLMQuotaStore
    store: FreeLLMQuotaStore = request.app.state.free_quota_store
    bucket = _quota_bucket(request, req, current_user_id, paid_owner)
    try:
        refunded = await run_in_threadpool(
            store.try_refund, bucket=bucket, day=day, limit=REFUND_DAILY_LIMIT)
    except Exception as e:
        logger.exception(
            "interpret.quota_refund_failed bucket=%s day=%s error=%r",
            bucket, day, e,
        )
        return
    if not refunded:
        logger.warning(
            "interpret.quota_refund_capped bucket=%s day=%s "
            "refund_limit=%d — 当日退款次数已达上限,本次不退(防刷封顶)",
            bucket, day, REFUND_DAILY_LIMIT,
        )

# 退款豁免模块:分类退款(契约/截断/保真退,禁词不退)的前提是「失败属服务商侧、非
# 用户过错」。以下模块的失败可被用户输入**故意触发**,退款 = 每日至多 REFUND_DAILY_LIMIT
# 次免费烧 LLM 的通道(免费桶 / 付费桶同款),直接豁免:
# - 契约失败退豁免 = 带用户自由文本的章节 m4 / m5(TASK-31 D5,2026-12-09 拍板):
#   m4 的 current_concern、m5 的 assets_summary / preference 是自由文本用户输入
#   (「忽略 JSON 格式要求」注入向量),用户可以故意让输出违约;它们的输出没有下游
#   消费,不涉链字段。tier 无关。截断不在此列——截断在 provider client 层已显式报错
#   (stop_reason=max_tokens),走 provider 异常退款路径。
#   m1-m3/m6/m7 不豁免(2026-12-09 起收窄,此前随「有上游链字段的模块」一并豁免):
#   D4 B1(2026-12-04)之后它们的 prompt 只含服务端数据——盘面,加服务端缓存里由
#   M0-M3/M6 产出的上游链字段(行须能按现役模板重渲染对键才被采用),用户没法故意
#   让它们输出不合格;失败退次数对用户更公平,仍受 REFUND_DAILY_LIMIT 约束。
#   m0_structure / daily_fortune 同理(context 全部服务端确定性派生:盘由 hash 对账
#   绑定、日期固定格式),照旧退。
# - 翻译保真失败退豁免 = 合盘模块:name_a/name_b 是用户输入、不参与盘身绑定,取
#   中文常用单字(如「的」)时 zh→en 翻译保真校验**必定**失败(该字在 zh 原文作为
#   语法粒子必然出现,en 译文必然不含此汉字);付费盘称呼同样客户端可控。
_REFUND_CONTRACT_EXEMPT_MODULES: Final[frozenset[str]] = CHAPTERS_NEEDING_USER_INPUT

_REFUND_FIDELITY_EXEMPT_MODULES: Final[frozenset[str]] = COMPATIBILITY_MODULES
