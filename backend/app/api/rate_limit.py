"""限流依赖 `require_rate_limit`(D4 拍板,TASK-32.6;桶实现见 core/rate_limit.py)。

键的口径:
- 登录用户:`user:<user_id>`,走「用户」桶
- 匿名:`ip:<摘要>`,走「IP」桶。摘要经 core/ip_digest(服务端不存明文 IP);归一化
  (IPv6 /64、IPv4 映射地址解包)与每日额度共用 core/client_ip.normalize_client_ip。
- 官网公开排盘端点:`public:<摘要>`,走独立的「公开」桶(TASK-45.1)——官网流量不挤占
  App 排盘的匿名 IP 桶。摘要口径与匿名键相同,只换前缀:桶各自是独立的 limiter
  实例,前缀只为了让共用的超限日志节流表(按键节流)不把两个桶的同一位访客并成一条。

客户端地址只取 `request.client.host`:uvicorn 以 `--proxy-headers
--forwarded-allow-ips` 启动时它就是 Caddy 传来的客户端地址;不自己解析
`X-Forwarded-For`(信任边界由 uvicorn 的 forwarded-allow-ips 把守)。

超限抛 RateLimitedError(429,code RATE_LIMITED,带 Retry-After 头)。错误显式传播:
配置或桶的参数不合法时照常抛错,不放行也不静默降级。

三种依赖(挂在路由的 dependencies=[...] 上):
- rate_limit_strict:给本来就解析 JWT 的路由用(解读 / 翻译 / 问事 / 改绑)。坏 token 照旧 401。
- rate_limit_lenient:给此前不鉴权的路由用(排盘 / 合盘 / 每日)。带上有效 JWT 就按
  「用户」桶计;没带、过期或验不过就按「IP」桶计——这些路由此前不因 token 报错,
  限流不能给它们新添一个 401。这里把验签失败当作「不能确认身份」而不是吞错误:
  确认不了身份的请求落到默认的匿名桶,不比任何匿名请求更宽松。
- rate_limit_public:给官网公开排盘端点用(TASK-45.1)。不看 Authorization——官网没有
  登录态,带了 token(有效 / 过期 / 畸形)也照样按 IP 计进公开桶;任何情况下不返回 401。
"""

from __future__ import annotations

import logging
import math
import time
from collections import OrderedDict
from collections.abc import Mapping

from fastapi import Depends, Header, Request

from ..auth.dependencies import bearer_token, get_current_user_id
from ..auth.jwt_service import JWTError, extract_user_id
from ..config import (
    RATE_LIMIT_IP_BURST,
    RATE_LIMIT_IP_PER_MIN,
    RATE_LIMIT_MAX_KEYS,
    RATE_LIMIT_PUBLIC_BURST,
    RATE_LIMIT_PUBLIC_PER_MIN,
    RATE_LIMIT_USER_BURST,
    RATE_LIMIT_USER_PER_MIN,
)
from ..core.client_ip import normalize_client_ip
from ..core.ip_digest import RATE_LIMIT_IP_PURPOSE, ip_digest
from ..core.rate_limit import TokenBucketLimiter
from ..errors import RateLimitedError

logger = logging.getLogger(__name__)

# 同一个键的超限日志最多每分钟一条:被刷时日志量有上界
_LOG_INTERVAL_SECONDS = 60.0


def build_user_limiter() -> TokenBucketLimiter:
    return TokenBucketLimiter(
        capacity=RATE_LIMIT_USER_BURST,
        refill_per_sec=RATE_LIMIT_USER_PER_MIN / 60.0,
        max_keys=RATE_LIMIT_MAX_KEYS,
    )


def build_ip_limiter() -> TokenBucketLimiter:
    return TokenBucketLimiter(
        capacity=RATE_LIMIT_IP_BURST,
        refill_per_sec=RATE_LIMIT_IP_PER_MIN / 60.0,
        max_keys=RATE_LIMIT_MAX_KEYS,
    )


def build_public_limiter() -> TokenBucketLimiter:
    """官网公开排盘端点的独立桶(TASK-45.1):与用户桶 / IP 桶互不共用令牌。"""
    return TokenBucketLimiter(
        capacity=RATE_LIMIT_PUBLIC_BURST,
        refill_per_sec=RATE_LIMIT_PUBLIC_PER_MIN / 60.0,
        max_keys=RATE_LIMIT_MAX_KEYS,
    )


def check_cost_fits(*, max_cost: int, limiters: Mapping[str, TokenBucketLimiter]) -> None:
    """桶容量必须不小于单请求最大扣数(改绑按项数扣,上限 REBIND_MAX_ITEMS)。

    容量配得比它小时,每个改绑请求都会在 try_acquire 抛 ValueError(500)——
    配置错误在启动时报出来(main.py 导入期调用),不留到用户请求上。
    """
    for name, limiter in limiters.items():
        if limiter.capacity < max_cost:
            raise ValueError(
                f"{name}={limiter.capacity:g} 小于改绑单请求上限 {max_cost} 项"
                "(改绑按项数扣令牌,桶容量必须不小于项数上限)")


class _LogThrottle:
    """按键节流日志:同一个键每 `interval` 秒最多记一条。

    窗口从**上一次实际记录**算起,被节流的调用不续期——否则一个持续被刷的键
    (每 30 秒超限一次)只会记第一条、之后再不记录。键数有上界(与桶共用
    max_keys),超了淘汰最久没出现的键:还在出现的键每来一次就挪到最新,所以
    被淘汰的是久没超限的冷键;冷键被淘汰后再出现会立刻再记一条——需要一分钟内
    有 max_keys 个别的键各自超限才会发生,那时日志早已被那批键占满。

    不加锁:只在事件循环线程里被 `require_rate_limit` 调用(依赖是 async def,
    `should_log` 内无 await),不与别的线程共享。换到线程池里调用前先加锁。
    """

    def __init__(self, max_keys: int, *, clock=time.monotonic,
                 interval: float = _LOG_INTERVAL_SECONDS) -> None:
        self._max_keys = max_keys
        self._clock = clock
        self._interval = interval
        self._last: "OrderedDict[str, float]" = OrderedDict()

    def should_log(self, key: str) -> bool:
        now = self._clock()
        last = self._last.get(key)
        if last is not None and now - last < self._interval:
            self._last.move_to_end(key)  # 仍在出现:不被当成「最久没用」淘汰
            return False
        self._last[key] = now
        self._last.move_to_end(key)
        if len(self._last) > self._max_keys:
            self._last.popitem(last=False)
        return True

    def __len__(self) -> int:
        return len(self._last)


def _anonymous_key(request: Request, *, bucket: str) -> str:
    """匿名键 `<bucket>:<带密钥摘要>`:IP 先归一化(IPv6 /64、IPv4 映射地址解包)再摘要。

    取不到对端地址时与每日额度(quota._free_quota_bucket)同一口径记 "unknown"。
    """
    host = request.client.host if request.client else "unknown"
    return f"{bucket}:" + ip_digest(normalize_client_ip(host), RATE_LIMIT_IP_PURPOSE)


async def _acquire_or_raise(request: Request, *, bucket_type: str, key: str,
                            limiter: TokenBucketLimiter, cost: int) -> None:
    """取令牌:放行返回 None;超限记一条(按键节流的)warning 并抛 RateLimitedError。"""
    wait = limiter.try_acquire(key, cost)
    if wait is None:
        return
    retry_after = max(1, math.ceil(wait))
    # 节流表由三个桶共用;键自带 user: / ip: / public: 前缀,不会撞
    if request.app.state.rate_limit_log_throttle.should_log(key):
        logger.warning(
            "rate_limit.exceeded bucket=%s key=%s path=%s retry_after=%ds cost=%d",
            bucket_type, key[:12], request.url.path, retry_after, cost)
    raise RateLimitedError(
        "请求太频繁,请稍后再试",
        retry_after_seconds=retry_after,
    )


async def require_rate_limit(
    request: Request,
    cost: int = 1,
    current_user_id: str | None = None,
) -> None:
    """限流依赖的公共部分:放行返回 None;超限抛 RateLimitedError。

    **不要直接挂成路由依赖**(`Depends(require_rate_limit)`):FastAPI 会把 `cost` 和
    `current_user_id` 当成 query 参数从请求里取——`?cost=0` 是 500,`?current_user_id=x`
    等于让客户端自己挑桶(换一个值就是一个新的满桶,限流形同虚设)。路由只挂本文件末尾的
    rate_limit_strict / rate_limit_lenient / rate_limit_public,或像 _rebind_rate_limit
    那样包一层再挂(tests/test_rate_limit.py 锁了这一条)。

    Args:
        cost: 本次请求扣几个令牌(改绑按项数扣;默认 1)
        current_user_id: 登录用户 id(JWT);None = 匿名,按 IP。路由用
            `Depends(get_current_user_id)` 取——同一个请求里同一个依赖只会解析一次
    """
    if current_user_id:
        await _acquire_or_raise(
            request, bucket_type="user", key=f"user:{current_user_id}",
            limiter=request.app.state.rate_limit_user, cost=cost)
    else:
        await _acquire_or_raise(
            request, bucket_type="ip", key=_anonymous_key(request, bucket="ip"),
            limiter=request.app.state.rate_limit_ip, cost=cost)


async def _lenient_user_id(authorization: str | None) -> str | None:
    """能从 Authorization 验出 user_id 就返回;没带 / 格式不对 / 过期 / 验不过 → None。

    Bearer 的拆法与 get_current_user_id 共用 bearer_token;两处的差别只在验签失败时
    这里返回 None(按匿名计),不抛 401。
    """
    token = bearer_token(authorization)
    if token is None:
        return None
    try:
        return extract_user_id(token)
    except JWTError:
        return None


async def _rate_limit_strict(
    request: Request,
    current_user_id: str | None = Depends(get_current_user_id),
) -> None:
    """本就解析 JWT 的路由:与端点共用同一个 get_current_user_id 结果(每请求只解析一次)。"""
    await require_rate_limit(request, cost=1, current_user_id=current_user_id)


async def _rate_limit_lenient(
    request: Request,
    authorization: str | None = Header(default=None),
) -> None:
    """此前不鉴权的路由:有效 JWT 走用户桶,否则走 IP 桶;不因 token 报错。"""
    await require_rate_limit(
        request, cost=1, current_user_id=await _lenient_user_id(authorization))


async def _rate_limit_public(request: Request) -> None:
    """官网公开排盘端点(TASK-45.1):恒按匿名 IP 计,走独立的公开桶。

    不读 Authorization:官网没有登录态,带了 token 也照样按 IP 计——既不会因 token
    返回 401,也进不了用户桶(用户桶是 App 登录用户的额度,不与官网访客共用)。
    """
    await _acquire_or_raise(
        request, bucket_type="public", key=_anonymous_key(request, bucket="public"),
        limiter=request.app.state.rate_limit_public, cost=1)


rate_limit_strict = Depends(_rate_limit_strict)
rate_limit_lenient = Depends(_rate_limit_lenient)
rate_limit_public = Depends(_rate_limit_public)
