"""应用内令牌桶限流(D4 拍板,TASK-32.6)。

入口 Caddy 不限流;每日额度只数真烧 LLM 的请求。排盘一次约 55–80 ms,2 核机器每秒
几十个纯计算请求就能占满 CPU。这里锁:桶的语义(补充 / 容量 / 淘汰)、键的口径
(登录按用户、匿名按 IP、IPv6 /64)、八条路由都挂上了且没挂的不受影响、429 的形状
(错误码 + Retry-After)、改绑按项数扣、超限日志的节流与脱敏、配置校验、官网公开排盘
端点的独立桶(TASK-45.1:与 App 的 IP 桶互不挤占、不看 Authorization、永不 401)。
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from starlette.requests import Request

from app import config
from app.api import rate_limit as rl
from app.api.interpret.quota import _free_quota_bucket
from app.auth.jwt_service import create_access_token
from app.core.client_ip import normalize_client_ip
from app.core.ip_digest import FREE_QUOTA_IP_PURPOSE, RATE_LIMIT_IP_PURPOSE, ip_digest
from app.core.rate_limit import TokenBucketLimiter
from app.errors import InvalidInputError, QuotaExceededError, RateLimitedError
# 复用 redeem 测试的夹具(redeem_client = interpret_client + JWT 用户播种)
from tests.test_entitlement_redeem import (  # noqa: F401
    TEST_USER_ID,
    auth_headers,
    mock_apple,
    redeem_client,
)
from tests.test_interpret_server_context import BIRTH_A, M0_JSON, _hash

BIRTH = dict(BIRTH_A)  # 可直接 JSON 化的排盘请求体
# 公开端点请求体:与 BIRTH 同盘,去掉 utc_offset_seconds(公开端点禁带,偏移由服务端解析)
PUBLIC_BIRTH = {k: v for k, v in BIRTH_A.items() if k != "utc_offset_seconds"}
_LIMITER_STATE_ATTRS = ("rate_limit_user", "rate_limit_ip", "rate_limit_public",
                        "rate_limit_log_throttle")


def _expired_token(user_id: str) -> str:
    """手动构造已过期的 token(create_access_token 不接受过期参数;对齐 tests/test_jwt_service)。"""
    import jwt as pyjwt

    from app.auth.jwt_service import JWT_ALGORITHM
    from app.config import JWT_SECRET_KEY

    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": int((now - timedelta(days=2)).timestamp()),
        "exp": int((now - timedelta(days=1)).timestamp()),
        "iss": "qicompass-backend",
    }
    return pyjwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


class _Clock:
    """可拨动的时钟(令牌桶按它算补充)。"""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


# ---------- 令牌桶 ----------

def test_bucket_allows_up_to_capacity_then_refills_over_time():
    clock = _Clock()
    bucket = TokenBucketLimiter(capacity=3, refill_per_sec=2.0, max_keys=10, clock=clock)
    assert [bucket.try_acquire("k") for _ in range(3)] == [None, None, None]
    assert bucket.try_acquire("k") == pytest.approx(0.5)  # 还差 1 个令牌 = 0.5 秒
    clock.now += 0.25
    assert bucket.try_acquire("k") == pytest.approx(0.25)  # 被拒不扣令牌,只推进时钟
    clock.now += 0.25
    assert bucket.try_acquire("k") is None


def test_bucket_tokens_never_exceed_capacity():
    clock = _Clock()
    bucket = TokenBucketLimiter(capacity=2, refill_per_sec=10.0, max_keys=10, clock=clock)
    clock.now += 1000  # 很久没用:也只攒到容量
    assert [bucket.try_acquire("k") for _ in range(2)] == [None, None]
    assert bucket.try_acquire("k") == pytest.approx(0.1)


def test_bucket_cost_and_rejected_request_does_not_deduct():
    clock = _Clock()
    bucket = TokenBucketLimiter(capacity=5, refill_per_sec=1.0, max_keys=10, clock=clock)
    assert bucket.try_acquire("k", cost=4) is None
    assert bucket.try_acquire("k", cost=2) == pytest.approx(1.0)  # 只剩 1 个
    assert bucket.try_acquire("k") is None  # 被拒的那次没有再扣


def test_bucket_evicts_least_recently_used_key_and_it_starts_full():
    bucket = TokenBucketLimiter(capacity=1, refill_per_sec=0.001, max_keys=3, clock=_Clock())
    assert [bucket.try_acquire(k) for k in "abc"] == [None, None, None]
    assert bucket.try_acquire("d") is None          # 超过 max_keys:淘汰最久未用的 a
    assert len(bucket) == 3
    assert "a" not in bucket._buckets and "b" in bucket._buckets
    assert bucket.try_acquire("a") is None          # a 被淘汰后按满桶算(宁可放行)
    assert "b" not in bucket._buckets              # a 回来又把最久未用的 b 挤了出去
    assert bucket.try_acquire("c") is not None      # c 还在表里,令牌没补回来 → 被拒


def test_bucket_rejects_invalid_parameters():
    with pytest.raises(ValueError, match="capacity"):
        TokenBucketLimiter(capacity=0, refill_per_sec=1, max_keys=1)
    with pytest.raises(ValueError, match="refill_per_sec"):
        TokenBucketLimiter(capacity=1, refill_per_sec=0, max_keys=1)
    with pytest.raises(ValueError, match="max_keys"):
        TokenBucketLimiter(capacity=1, refill_per_sec=1, max_keys=0)
    bucket = TokenBucketLimiter(capacity=2, refill_per_sec=1, max_keys=1, clock=_Clock())
    with pytest.raises(ValueError, match="cost"):
        bucket.try_acquire("k", cost=0)
    with pytest.raises(ValueError, match="超过桶容量"):
        bucket.try_acquire("k", cost=3)  # 永远等不到:按配置错误抛,不返回看似有效的等待时间


def test_bucket_is_thread_safe():
    bucket = TokenBucketLimiter(capacity=200, refill_per_sec=0.0001, max_keys=10, clock=_Clock())
    allowed: list[object | None] = []
    lock = threading.Lock()

    def worker() -> None:
        for _ in range(50):
            result = bucket.try_acquire("shared")
            with lock:
                allowed.append(result)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(allowed) == 400
    assert allowed.count(None) == 200  # 恰好放行容量那么多,不多不少


# ---------- 配置 ----------

@pytest.mark.parametrize("name, default", [
    ("RATE_LIMIT_USER_BURST", 30), ("RATE_LIMIT_USER_PER_MIN", 60),
    ("RATE_LIMIT_IP_BURST", 60), ("RATE_LIMIT_IP_PER_MIN", 120),
    ("RATE_LIMIT_MAX_KEYS", 50000),
    # 官网公开排盘端点的独立桶(TASK-45.1):沿用 S09 规格的 30 次 / 分钟
    ("RATE_LIMIT_PUBLIC_PER_MIN", 30),
])
def test_rate_limit_config_defaults(monkeypatch, name, default):
    monkeypatch.delenv(name, raising=False)
    assert config._positive_int_env(name, default) == default
    monkeypatch.setenv(name, "7")
    assert config._positive_int_env(name, default) == 7


@pytest.mark.parametrize("bad", ["0", "-5", "abc", "3.5", " "])
def test_rate_limit_config_rejects_non_positive_integers(monkeypatch, bad):
    monkeypatch.setenv("RATE_LIMIT_IP_BURST", bad)
    with pytest.raises(ValueError, match="RATE_LIMIT_IP_BURST 必须是正整数"):
        config._positive_int_env("RATE_LIMIT_IP_BURST", 60)


def test_public_bucket_capacity_defaults_to_30_with_a_floor_of_ten(monkeypatch):
    """公开桶容量:缺省 30;下限 10(任务书 45.1 第 4 条,与 App 两个桶同口径)——配 9 不是
    「抬到 10」而是启动失败。它不参与改绑按项数扣,所以下限在 config 里直接校验
    (不借 check_cost_fits 那条讲改绑的报错文案)。"""
    monkeypatch.delenv("RATE_LIMIT_PUBLIC_BURST", raising=False)
    assert config._int_env_at_least("RATE_LIMIT_PUBLIC_BURST", 30, minimum=10) == 30
    monkeypatch.setenv("RATE_LIMIT_PUBLIC_BURST", "10")
    assert config._int_env_at_least("RATE_LIMIT_PUBLIC_BURST", 30, minimum=10) == 10
    monkeypatch.setenv("RATE_LIMIT_PUBLIC_BURST", "9")
    with pytest.raises(ValueError, match="RATE_LIMIT_PUBLIC_BURST 必须 ≥ 10"):
        config._int_env_at_least("RATE_LIMIT_PUBLIC_BURST", 30, minimum=10)
    monkeypatch.setenv("RATE_LIMIT_PUBLIC_BURST", "abc")
    with pytest.raises(ValueError, match="RATE_LIMIT_PUBLIC_BURST 必须是正整数"):
        config._int_env_at_least("RATE_LIMIT_PUBLIC_BURST", 30, minimum=10)


# ---------- 依赖:键的口径(直接构造 Request)----------

def _request(path: str = "/api/bazi/calculate", host: str = "1.2.3.4") -> Request:
    return Request({
        "type": "http", "method": "POST", "path": path, "query_string": b"",
        "headers": [], "client": (host, 50000) if host else None,
    })


def _install_small_limiters() -> tuple[dict, _Clock]:
    """把 app.state 上的三个桶 + 日志节流表换成小容量 + 固定时钟(每秒补 1 个)的实例。

    返回 (原值, 时钟)。用完必须 `_restore_limiters(原值)` 还原——固定时钟的实例
    漏给后面的测试,会让它们的令牌永远不补充。
    """
    from app.main import app

    saved = {k: getattr(app.state, k) for k in _LIMITER_STATE_ATTRS}
    clock = _Clock()
    app.state.rate_limit_user = TokenBucketLimiter(
        capacity=2, refill_per_sec=1.0, max_keys=50, clock=clock)
    app.state.rate_limit_ip = TokenBucketLimiter(
        capacity=2, refill_per_sec=1.0, max_keys=50, clock=clock)
    app.state.rate_limit_public = TokenBucketLimiter(
        capacity=2, refill_per_sec=1.0, max_keys=50, clock=clock)
    app.state.rate_limit_log_throttle = rl._LogThrottle(50, clock=clock)
    return saved, clock


def _restore_limiters(saved: dict) -> None:
    from app.main import app

    for k, v in saved.items():
        setattr(app.state, k, v)


@pytest.fixture
def small_limiters() -> _Clock:
    """小容量限流器(每桶 2 个,固定时钟不补充);产出可拨动的时钟。"""
    saved, clock = _install_small_limiters()
    try:
        yield clock
    finally:
        _restore_limiters(saved)


def _attach_app(request: Request) -> Request:
    """把 Request 挂到 app 上(require_rate_limit 从 request.app.state 取限流器)。"""
    from app.main import app

    request.scope["app"] = app
    return request


async def test_logged_in_and_anonymous_are_separate_buckets(small_limiters):
    from app.main import app

    request = _request()
    _attach_app(request)
    for _ in range(2):  # 匿名桶(2 个)用尽
        await rl.require_rate_limit(request)
    with pytest.raises(RateLimitedError):
        await rl.require_rate_limit(request)
    # 用户桶独立:登录用户还有自己的 2 个
    assert await rl.require_rate_limit(request, current_user_id="u1") is None
    assert await rl.require_rate_limit(request, current_user_id="u1") is None
    with pytest.raises(RateLimitedError):
        await rl.require_rate_limit(request, current_user_id="u1")
    assert len(app.state.rate_limit_user) == 1 and len(app.state.rate_limit_ip) == 1


async def test_anonymous_key_is_digest_of_normalized_ip(small_limiters):
    """匿名键 = 带密钥摘要(服务端不存明文 IP):桶里不出现明文地址。"""
    from app.main import app

    request = _request(host="2001:db8:1:2:3:4:5:6")
    _attach_app(request)
    await rl.require_rate_limit(request)
    expected = "ip:" + ip_digest("2001:db8:1:2::/64", RATE_LIMIT_IP_PURPOSE)
    assert list(app.state.rate_limit_ip._buckets) == [expected]
    assert "2001:db8" not in expected


@pytest.mark.parametrize("host, same_bucket_as", [
    ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2:ffff::1"),  # 同一 /64(前四组相同)
    ("::ffff:5.6.7.8", "5.6.7.8"),                    # IPv4 映射地址 = 裸 IPv4
], ids=["ipv6_same_64", "ipv4_mapped"])
async def test_ipv6_slash_64_and_mapped_ipv4_share_a_bucket(small_limiters, host, same_bucket_as):
    request = _request(host=host)
    _attach_app(request)
    await rl.require_rate_limit(request)
    await rl.require_rate_limit(request)
    # 换成同段的另一个地址:归一化后是同一个键,桶已用尽
    other = _attach_app(_request(host=same_bucket_as))
    with pytest.raises(RateLimitedError):
        await rl.require_rate_limit(other)


def test_normalize_client_ip_cases():
    assert normalize_client_ip("1.2.3.4") == "1.2.3.4"
    assert normalize_client_ip("::ffff:1.2.3.4") == "1.2.3.4"
    assert normalize_client_ip("2001:db8:1:2:3:4:5:6") == "2001:db8:1:2::/64"
    assert normalize_client_ip("not-an-ip") == "not-an-ip"


async def test_retry_after_is_ceil_of_wait_and_at_least_one_second(small_limiters):
    request = _attach_app(_request())
    await rl.require_rate_limit(request)
    await rl.require_rate_limit(request)
    with pytest.raises(RateLimitedError) as ei:
        await rl.require_rate_limit(request)
    # 还差 1 个令牌、每秒补 1 个 = 1.0 秒
    assert ei.value.retry_after_seconds == 1
    assert ei.value.headers == {"Retry-After": "1"}
    assert ei.value.code == "RATE_LIMITED" and ei.value.http_status == 429

    small_limiters.now += 0.5  # 补回半个:还差 0.5 个令牌 = 0.5 秒
    with pytest.raises(RateLimitedError) as ei2:
        await rl.require_rate_limit(request)
    assert ei2.value.retry_after_seconds == 1  # 不足 1 秒按 1 秒
    assert ei2.value.headers == {"Retry-After": "1"}

    assert await rl.require_rate_limit(request, current_user_id="u2", cost=2) is None
    with pytest.raises(RateLimitedError) as ei3:  # 用户桶空了:一次扣 2 个 = 还差 2 秒
        await rl.require_rate_limit(request, current_user_id="u2", cost=2)
    assert ei3.value.retry_after_seconds == 2
    assert ei3.value.headers == {"Retry-After": "2"}


async def test_bucket_without_peer_address_keys_on_unknown(small_limiters):
    """取不到对端地址:与每日额度同一口径记 "unknown"(所有这类请求共用一个匿名桶)。"""
    from app.main import app

    request = _attach_app(_request(host=None))
    await rl.require_rate_limit(request)
    assert request.client is None
    assert list(app.state.rate_limit_ip._buckets) == [
        "ip:" + ip_digest("unknown", RATE_LIMIT_IP_PURPOSE)]


@pytest.mark.parametrize("host", [
    "1.2.3.4", "::ffff:5.6.7.8", "2001:db8:1:2:3:4:5:6", "not-an-ip",
], ids=["ipv4", "ipv4_mapped", "ipv6", "non_ip"])
async def test_anonymous_key_shares_ip_normalization_with_daily_quota(small_limiters, host):
    """匿名键与免费额度桶都先过 core/client_ip.normalize_client_ip 再摘要,只差 purpose。"""
    from app.main import app

    request = _attach_app(_request(host=host))
    await rl.require_rate_limit(request)
    normalized = normalize_client_ip(host)
    assert list(app.state.rate_limit_ip._buckets) == [
        "ip:" + ip_digest(normalized, RATE_LIMIT_IP_PURPOSE)]
    assert _free_quota_bucket(request, None) == "ip:" + ip_digest(normalized, FREE_QUOTA_IP_PURPOSE)


def test_check_cost_fits_rejects_bucket_smaller_than_largest_request_cost():
    """改绑按项数扣:桶容量配得比单请求项数上限还小是配置错误,启动时就报。"""
    def limiter(capacity: int) -> TokenBucketLimiter:
        return TokenBucketLimiter(capacity=capacity, refill_per_sec=1, max_keys=5, clock=_Clock())

    rl.check_cost_fits(max_cost=10, limiters={"U": limiter(30), "I": limiter(10)})  # 等于上限也行
    with pytest.raises(ValueError, match="I=5 小于改绑单请求上限 10"):
        rl.check_cost_fits(max_cost=10, limiters={"U": limiter(30), "I": limiter(5)})


async def test_only_rate_limited_errors_carry_response_headers():
    """headers 默认 None:其它 BaziError 的响应一个头都不多——每日额度的 429 不带 Retry-After。"""
    from app.main import bazi_error_handler

    request = _request()
    quota = await bazi_error_handler(request, QuotaExceededError("今日免费解读生成次数已达上限"))
    assert quota.status_code == 429 and json.loads(quota.body)["error"]["code"] == "QUOTA_EXCEEDED"
    assert "retry-after" not in quota.headers
    invalid = await bazi_error_handler(request, InvalidInputError("参数不合法"))
    assert invalid.status_code == 422 and "retry-after" not in invalid.headers
    limited = await bazi_error_handler(request, RateLimitedError("请求太频繁", retry_after_seconds=7))
    assert limited.status_code == 429 and limited.headers["retry-after"] == "7"
    assert json.loads(limited.body)["error"]["code"] == "RATE_LIMITED"


def test_rate_limited_error_requires_positive_retry_after():
    with pytest.raises(ValueError, match="≥ 1"):
        RateLimitedError("x", retry_after_seconds=0)
    with pytest.raises(ValueError, match="整数"):  # 小数会被 int() 悄悄截短,直接拒
        RateLimitedError("x", retry_after_seconds=1.5)


def test_lenient_and_strict_agree_on_what_counts_as_a_bearer_token():
    """两个依赖共用 bearer_token:同一个 Authorization 要么都认为带了 token,要么都不带。

    分叉的后果是「宽松路由按用户桶计、严格路由却当没带 token 按匿名计」这类难查的错账。
    """
    from app.auth.dependencies import bearer_token

    for header, token in [("Bearer abc", "abc"), ("bearer   abc  ", "abc"),
                          ("Bearer", None), ("Basic abc", None), ("", None), (None, None)]:
        assert bearer_token(header) == token, header


# ---------- 接口层 ----------

@pytest.fixture
async def limited_client(redeem_client):  # noqa: F811
    """客户端 + 小容量限流器(每桶 2 个,固定时钟);产出 (client, 可拨动的时钟)。"""
    saved, clock = _install_small_limiters()
    try:
        yield redeem_client, clock
    finally:
        _restore_limiters(saved)


async def _drain(client, path: str) -> None:
    for _ in range(2):
        resp = await client.post(path, json={})
        assert resp.status_code != 429, resp.text  # 用尽匿名桶之前的两次不被限流


RATE_LIMITED_ROUTES = [
    "/api/bazi/calculate", "/api/bazi/compatibility", "/api/bazi/daily-fortune",
    "/api/bazi/daily-ask", "/api/interpret", "/api/interpret/translate",
    # 官网公开排盘端点(TASK-45.1):独立桶 rate_limit_public,按 IP、不鉴权
    "/api/public/chart",
]
UNTHROTTLED_ROUTES = [
    "/api/health", "/api/entitlement/redeem", "/api/interpret/feedback",
    # 同步三件套本轮不挂(docs/后端部署设计决策.md §3.1);replace 是 TASK-32.5 新增的路由,
    # 登录后 pull / push 前都会补报,挂上限流会让补报自己把自己限住
    "/api/sync/pull", "/api/sync/push", "/api/sync/replace",
]


@pytest.mark.parametrize("path", RATE_LIMITED_ROUTES)
async def test_rate_limited_routes_return_429_with_retry_after(limited_client, path):
    client, _ = limited_client
    await _drain(client, path)
    resp = await client.post(path, json={})
    assert resp.status_code == 429, resp.text
    assert resp.json()["error"]["code"] == "RATE_LIMITED"
    assert resp.headers["Retry-After"].isdigit() and int(resp.headers["Retry-After"]) >= 1
    assert resp.json()["error"]["request_id"]


@pytest.mark.parametrize("path", UNTHROTTLED_ROUTES)
async def test_unthrottled_routes_are_not_affected(limited_client, path):
    """本轮不挂限流的路由:匿名桶用尽之后照常按自己的逻辑响应,不会 429。"""
    client, _ = limited_client
    await _drain(client, "/api/bazi/calculate")
    for _ in range(3):
        resp = await client.post(path, json={})
        assert resp.status_code != 429, resp.text


async def test_signed_in_request_not_blocked_by_exhausted_anonymous_bucket(limited_client, auth_headers):
    client, _ = limited_client
    await _drain(client, "/api/bazi/calculate")
    blocked = await client.post("/api/bazi/calculate", json={})
    assert blocked.status_code == 429
    resp = await client.post("/api/bazi/calculate", json=BIRTH, headers=auth_headers)
    assert resp.status_code == 200, resp.text  # 登录用户走自己的桶


async def test_valid_jwt_on_chart_endpoint_uses_user_bucket(limited_client, auth_headers):
    """排盘此前不鉴权:带有效 JWT 按用户桶计;用户桶用尽后同一个 JWT 被限,匿名请求仍可过。"""
    client, _ = limited_client
    for _ in range(2):
        resp = await client.post("/api/bazi/calculate", json=BIRTH, headers=auth_headers)
        assert resp.status_code == 200, resp.text
    assert (await client.post("/api/bazi/calculate", json=BIRTH, headers=auth_headers)).status_code == 429
    assert (await client.post("/api/bazi/calculate", json=BIRTH)).status_code == 200


@pytest.mark.parametrize("bad_token", ["expired", "garbage"], ids=["expired", "malformed"])
async def test_bad_token_on_chart_endpoint_falls_to_ip_bucket_not_401(limited_client, bad_token, auth_headers):
    """宽松依赖:过期 / 畸形 token 不给排盘新增 401,也进不了用户桶——落到匿名 IP 桶。

    验签不过 = 不能确认身份,按匿名请求计(与不带 token 的请求同额,不比匿名更宽松)。
    """
    client, _ = limited_client
    if bad_token == "garbage":
        headers = {"Authorization": "Bearer not-a-jwt"}
    else:
        headers = {"Authorization": "Bearer " + _expired_token(TEST_USER_ID)}
    await _drain(client, "/api/bazi/calculate")  # 匿名桶用尽
    resp = await client.post("/api/bazi/calculate", json=BIRTH, headers=headers)
    assert resp.status_code == 429, resp.text  # 不是 401;和匿名请求共用一个桶
    assert resp.json()["error"]["code"] == "RATE_LIMITED"
    # 用户桶没被带坏 token 的请求动过:同一个用户的**有效** JWT 照常放行
    resp = await client.post("/api/bazi/calculate", json=BIRTH, headers=auth_headers)
    assert resp.status_code == 200, resp.text


# ---------- 官网公开排盘端点的独立桶(TASK-45.1)----------

async def _drain_public(client) -> None:
    for _ in range(2):
        resp = await client.post("/api/public/chart", json=PUBLIC_BIRTH)
        assert resp.status_code == 200, resp.text  # 用尽公开桶之前的两次不被限流


async def test_public_chart_bucket_is_independent_of_the_app_ip_bucket(limited_client):
    """官网流量不挤占 App 排盘的匿名 IP 桶,反过来也一样:两个桶各自 2 个令牌。"""
    client, clock = limited_client
    await _drain(client, "/api/bazi/calculate")       # App 匿名桶用尽
    assert (await client.post("/api/bazi/calculate", json={})).status_code == 429
    await _drain_public(client)                        # 公开桶原封未动:照常放行 2 次
    assert (await client.post("/api/public/chart", json=PUBLIC_BIRTH)).status_code == 429

    clock.now += 60  # 两个桶都补满;这次先用光公开桶
    await _drain_public(client)
    assert (await client.post("/api/public/chart", json=PUBLIC_BIRTH)).status_code == 429
    resp = await client.post("/api/bazi/calculate", json=BIRTH)   # App 匿名桶没被官网动过
    assert resp.status_code == 200, resp.text


async def test_public_chart_never_returns_401_whatever_the_token(limited_client, auth_headers):
    """不鉴权:不带 / 畸形 / 过期 / 有效 JWT 都按 IP 计进公开桶——前两次放行 200,桶用尽后过期 /
    有效 JWT 的请求拿到的是 429 而不是 401;永不进用户桶(同一个有效 JWT 打 App 端点照常放行)。"""
    client, _ = limited_client
    tokens = [
        {},                                                      # 不带
        {"Authorization": "Bearer not-a-jwt"},                    # 畸形
        {"Authorization": "Bearer " + _expired_token(TEST_USER_ID)},  # 过期
        auth_headers,                                            # 有效 JWT:官网没有登录态,照样按 IP 计
    ]
    for headers in tokens[:2]:
        resp = await client.post("/api/public/chart", json=PUBLIC_BIRTH, headers=headers)
        assert resp.status_code == 200, resp.text
    for headers in tokens[2:]:
        resp = await client.post("/api/public/chart", json=PUBLIC_BIRTH, headers=headers)
        assert resp.status_code == 429, resp.text   # 公开桶已被前两次用尽;不是 401
        assert resp.json()["error"]["code"] == "RATE_LIMITED"
    # 公开请求没碰用户桶:同一个用户的**有效** JWT 打 App 端点照常放行
    resp = await client.post("/api/bazi/calculate", json=BIRTH, headers=auth_headers)
    assert resp.status_code == 200, resp.text


async def test_public_chart_bucket_key_is_the_ip_digest_with_public_prefix(small_limiters):
    """键 = public:<带密钥摘要>(IP 归一化口径与匿名桶相同,只换前缀:共用的超限日志节流表按键节流,
    不把同一位访客在两个桶里的超限并成一条)。桶里不出现明文 IP。"""
    from app.main import app

    request = _attach_app(_request(path="/api/public/chart", host="2001:db8:1:2:3:4:5:6"))
    await rl._rate_limit_public(request)
    expected = "public:" + ip_digest("2001:db8:1:2::/64", RATE_LIMIT_IP_PURPOSE)
    assert list(app.state.rate_limit_public._buckets) == [expected]
    assert "2001:db8" not in expected
    assert len(app.state.rate_limit_ip) == 0 and len(app.state.rate_limit_user) == 0


async def test_public_chart_exceeded_log_names_the_public_bucket(limited_client, caplog):
    client, clock = limited_client
    await _drain_public(client)
    with caplog.at_level(logging.WARNING, logger="app.api.rate_limit"):
        resp = await client.post("/api/public/chart", json=PUBLIC_BIRTH)
    assert resp.status_code == 429
    assert resp.headers["Retry-After"].isdigit() and int(resp.headers["Retry-After"]) >= 1
    exceeded = [r.getMessage() for r in caplog.records if "rate_limit.exceeded" in r.getMessage()]
    assert len(exceeded) == 1
    line = exceeded[0]
    assert "bucket=public" in line and "path=/api/public/chart" in line
    assert line.split("key=")[1].split()[0].startswith("public:")
    assert len(line.split("key=")[1].split()[0]) == 12  # 只记键的前 12 位
    clock.now += 60
    assert (await client.post("/api/public/chart", json=PUBLIC_BIRTH)).status_code == 200


async def test_public_chart_rate_limited_request_does_not_compute(limited_client, monkeypatch):
    """被限流的请求不进端点:不排盘(限流是路由依赖,排在端点之前)。"""
    import app.api.public_chart as public_chart

    calls = []
    real = public_chart.compute_chart

    def counting(req, **kw):
        calls.append(1)
        return real(req, **kw)

    monkeypatch.setattr(public_chart, "compute_chart", counting)
    client, _ = limited_client
    await _drain_public(client)
    assert (await client.post("/api/public/chart", json=PUBLIC_BIRTH)).status_code == 429
    assert len(calls) == 2  # 只算了放行的那两次


def _every_api_route():
    """app.api 下所有路由(含子包):逐个模块取 router.routes。"""
    import importlib
    import pkgutil

    import app.api

    routes = []
    for info in pkgutil.walk_packages(app.api.__path__, "app.api."):
        router = getattr(importlib.import_module(info.name), "router", None)
        if router is not None:
            routes.extend(router.routes)
    return routes


def test_limiter_is_never_mounted_directly_as_a_dependency():
    """限流只能经三个包装依赖挂到路由上(用户 / 匿名两桶的两个 + 公开桶的一个)。

    直接挂 `Depends(require_rate_limit)` 时 FastAPI 把 cost / current_user_id 当 query
    参数:`?cost=0` → 500,`?current_user_id=x` → 客户端自己挑桶(换个值就是新的满桶)。
    任务书原文写的是 `dependencies=[Depends(require_rate_limit)]`,照抄会踩到——这里锁住。
    """
    from app.api import entitlement

    allowed = {rl._rate_limit_strict, rl._rate_limit_lenient, rl._rate_limit_public,
               entitlement._rebind_rate_limit}
    mounted = [dep.dependency for route in _every_api_route() for dep in route.dependencies]
    assert rl.require_rate_limit not in mounted
    assert set(mounted) == allowed  # 新增包装依赖时在这里登记,并同步文档 §3.1


async def test_query_parameters_cannot_pick_the_bucket_or_the_cost(limited_client):
    client, _ = limited_client
    await _drain(client, "/api/bazi/calculate")  # 匿名桶用尽
    resp = await client.post(
        "/api/bazi/calculate?cost=0&current_user_id=someone-else", json=BIRTH)
    assert resp.status_code == 429, resp.text  # 仍是匿名桶;参数没被当成依赖入参


async def test_strict_route_keeps_401_for_bad_token(limited_client):
    client, _ = limited_client
    resp = await client.post("/api/interpret", json={},
                             headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401, resp.text


async def test_rebind_costs_one_token_per_item(limited_client, auth_headers):
    """改绑按项数扣:容量 2 → 两项的请求过一次后桶空;一项的请求拨 1 秒后才能过。"""
    client, clock = limited_client
    item = {"transaction_id": "tx-1", "module": "bazi_deep",
            "birth": {**BIRTH, "utc_offset_seconds": 28800}}
    two = {"user_local_id": "u", "items": [item, {**item, "transaction_id": "tx-2"}]}
    one = {"user_local_id": "u", "items": [item]}

    first = await client.post("/api/entitlement/rebind", json=two, headers=auth_headers)
    assert first.status_code == 409, first.text  # 过了限流;交易不存在是 409
    again = await client.post("/api/entitlement/rebind", json=two, headers=auth_headers)
    assert again.status_code == 429 and again.headers["Retry-After"] == "2"  # 还差 2 个令牌
    # 一项的请求此刻也过不了(桶是空的);拨 1 秒补回 1 个令牌就能过
    assert (await client.post("/api/entitlement/rebind", json=one, headers=auth_headers)).status_code == 429
    clock.now += 1
    assert (await client.post("/api/entitlement/rebind", json=one, headers=auth_headers)).status_code == 409
    assert (await client.post("/api/entitlement/rebind", json=one, headers=auth_headers)).status_code == 429


async def test_rate_limited_interpret_neither_burns_llm_nor_consumes_daily_quota(limited_client):
    """限流在每日额度之前:被限流的 /api/interpret 不进端点,不烧 LLM、不扣额度、不退款。
    过了限流之后同一个请求照常烧 1 次、扣 1 次——证明上面的 0 不是请求本身不成立。"""
    from app.main import app

    client, clock = limited_client
    body = {"content_hash": _hash(BIRTH), "module": "m0_structure",
            "birth": BIRTH, "target_date": None}  # BIRTH 自带偏移(TASK-32.9 起必填)
    app.state.ai_client.set_response(M0_JSON)
    day = datetime.now(timezone.utc).date().isoformat()
    quota_bucket = "ip:" + ip_digest("127.0.0.1", FREE_QUOTA_IP_PURPOSE)  # ASGITransport 的客户端地址
    await _drain(client, "/api/bazi/calculate")  # 匿名桶用尽

    resp = await client.post("/api/interpret", json=body)
    assert resp.status_code == 429 and resp.json()["error"]["code"] == "RATE_LIMITED"
    assert app.state.ai_client.call_count == 0
    assert app.state.free_quota_store.get_count(bucket=quota_bucket, day=day) == 0

    clock.now += 60  # 桶补满
    resp = await client.post("/api/interpret", json=body)
    assert resp.status_code == 200, resp.text
    assert app.state.ai_client.call_count == 1
    assert app.state.free_quota_store.get_count(bucket=quota_bucket, day=day) == 1


async def test_unparseable_json_body_is_not_rate_limited(limited_client):
    """已知边界:FastAPI 先读并解析请求体,再解路由依赖。

    JSON 解析失败的请求直接 422,到不了限流依赖,也就不扣令牌(实测这条路径
    约 0.6 ms / 请求,排盘约 58 ms;不排盘、不烧 LLM)。要把它也挡住得改成中间件,
    不在本任务口径内——这条测试锁的是现状,行为变了要同步改 docs/后端部署设计决策.md §3.1。
    """
    client, _ = limited_client
    await _drain(client, "/api/bazi/calculate")
    resp = await client.post("/api/bazi/calculate", content=b"{not json",
                             headers={"content-type": "application/json"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_INPUT"
    # 桶没有变化:能通过 JSON 解析、只是 schema 不对的请求体仍然被限流
    assert (await client.post("/api/bazi/calculate", json={})).status_code == 429


async def test_rebind_with_invalid_body_is_rejected_before_rate_limit(limited_client, auth_headers):
    """改绑的限流依赖要读请求体算扣几个令牌:请求体不合法时依赖不执行,直接 422、不扣令牌。"""
    client, _ = limited_client
    item = {"transaction_id": "tx-1", "module": "bazi_deep",
            "birth": {**BIRTH, "utc_offset_seconds": 28800}}
    resp = await client.post("/api/entitlement/rebind",
                             json={"user_local_id": "u", "items": "not-a-list"}, headers=auth_headers)
    assert resp.status_code == 422
    two = [item, {**item, "transaction_id": "tx-2"}]
    resp = await client.post("/api/entitlement/rebind",
                             json={"user_local_id": "u", "items": two}, headers=auth_headers)
    assert resp.status_code == 409, resp.text  # 用户桶 2 个令牌一分没动:两项的请求照样过限流
    resp = await client.post("/api/entitlement/rebind",
                             json={"user_local_id": "u", "items": two}, headers=auth_headers)
    assert resp.status_code == 429  # 上一条把桶扣空了


async def test_tokens_come_back_after_retry_after(limited_client):
    client, clock = limited_client
    await _drain(client, "/api/bazi/calculate")
    assert (await client.post("/api/bazi/calculate", json={})).status_code == 429
    clock.now += 60  # 每秒补 1 个:一分钟后桶是满的
    resp = await client.post("/api/bazi/calculate", json=BIRTH)
    assert resp.status_code == 200, resp.text


async def test_exceeded_log_is_throttled_and_masked(limited_client, caplog):
    client, clock = limited_client
    await _drain(client, "/api/bazi/calculate")
    with caplog.at_level(logging.WARNING, logger="app.api.rate_limit"):
        for _ in range(5):
            await client.post("/api/bazi/calculate", json={})
    exceeded = [r.getMessage() for r in caplog.records if "rate_limit.exceeded" in r.getMessage()]
    assert len(exceeded) == 1  # 同一个键每分钟最多一条
    line = exceeded[0]
    assert "bucket=ip" in line and "path=/api/bazi/calculate" in line
    assert "key=ip:" in line
    key_field = line.split("key=")[1].split()[0]
    assert len(key_field) == 12  # 只记键的前 12 位(不含明文 IP)
    clock.now += 61  # 过了节流窗口,桶也补满了:再打满一次才会记第二条
    await _drain(client, "/api/bazi/calculate")
    with caplog.at_level(logging.WARNING, logger="app.api.rate_limit"):
        await client.post("/api/bazi/calculate", json={})
    assert len([r for r in caplog.records if "rate_limit.exceeded" in r.getMessage()]) == 2


def test_log_throttle_one_line_per_key_per_minute():
    """窗口从上一次**实际记录**算起:持续被刷的键每分钟一条,而不是只记第一条。"""
    clock = _Clock()
    throttle = rl._LogThrottle(50, clock=clock)
    logged = []
    for minute_step in range(0, 240, 30):  # 每 30 秒超限一次,持续 4 分钟
        clock.now = 1000.0 + minute_step
        if throttle.should_log("a"):
            logged.append(minute_step)
    assert logged == [0, 60, 120, 180]  # 恰好每分钟一条


def test_log_throttle_bounds_its_keys():
    """记「上次记录时间」的表也有上界:超过 max_keys 淘汰最久没出现的键。"""
    clock = _Clock()
    throttle = rl._LogThrottle(3, clock=clock)
    for key in ("a", "b", "c", "d"):
        assert throttle.should_log(key) is True
    assert len(throttle) == 3
    assert "a" not in throttle._last           # 最久没出现的 a 被淘汰
    clock.now += 1
    assert throttle.should_log("b") is False   # b 还在,仍在节流窗内
    # b 在窗口内又出现了:它比 c / d 更「新」,下一次淘汰轮不到它
    clock.now += 61
    assert throttle.should_log("e") is True and throttle.should_log("f") is True
    assert "b" in throttle._last and "c" not in throttle._last
