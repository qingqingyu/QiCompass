"""根级 conftest:共享 fixtures。"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

# PR2.5:测试默认设 JWT_SECRET_KEY(必须在 import app.config 之前;
# app.config 模块加载时校验缺失会启动失败)
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-fixed-for-pytest-do-not-use-in-prod")
# 2026-10-07:Mock Apple 默认放行(测试环境;生产缺 env = 锁定 503,
# 见 entitlement/protocol.py)
os.environ.setdefault("QICOMPASS_ALLOW_MOCK_APPLE", "1")
# TASK-32.6:限流阈值设得足够大——全量测试里同一个客户端地址会发上千个请求,
# 默认的 30/60 与 60/120 桶会把无关测试打红;限流自己的测试用注入时钟的小容量实例。
# TASK-45.1:官网公开排盘的独立桶同口径。这里直接覆盖而不是 setdefault:终端 source 过
# .env 且调过阈值时,测试结果不能跟着变
for _name in ("RATE_LIMIT_USER_BURST", "RATE_LIMIT_USER_PER_MIN",
             "RATE_LIMIT_IP_BURST", "RATE_LIMIT_IP_PER_MIN",
             "RATE_LIMIT_PUBLIC_BURST", "RATE_LIMIT_PUBLIC_PER_MIN"):
    os.environ[_name] = "100000000"
# TASK-45.1:公开端点 CORS 白名单钉死为「生产官网 + 本地 dev server」两项——CORS 测试
# 按这两个来源断言放行、按别的来源断言不放行;同样是覆盖而不是 setdefault,防终端里
# source 过的 .env 把白名单换掉
os.environ["PUBLIC_CORS_ALLOWED_ORIGINS"] = "https://knowfate.app,http://localhost:4321"

import pytest  # noqa: E402


async def _legacy_birth_hook(request) -> None:
    """旧 context 形态请求垫片(仅测试环境,见 tests/fixtures/legacy_birth.py)。

    D4 B1 S4 起生产代码只有 birth 路径;存量用合成 content_hash + 手写 context 的
    行为测试经本钩子改写成 birth 形态过 schema,组装结果取登记的 context。
    已是 birth 形态的请求不动。AsyncClient 的 request 钩子须为 async callable。
    """
    try:
        body = json.loads(request.content.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return
    if not isinstance(body, dict):
        return
    from tests.fixtures import legacy_birth

    path = request.url.path
    if path in ("/api/interpret", "/api/interpret/translate"):
        legacy_birth.rewrite_interpret_body(body)
    elif path == "/api/bazi/daily-ask":
        legacy_birth.rewrite_daily_ask_body(body)
    else:
        return
    from httpx._content import ByteStream
    request._content = json.dumps(body).encode("utf-8")
    request.stream = ByteStream(request._content)
    request.headers["content-length"] = str(len(request._content))


@pytest.fixture
def fixed_now() -> datetime:
    """固定「当前时间」(2026-07-12 12:00 +08:00),供 current_*_pillar 测试。

    选 7 月 12 日确保 current_year_pillar = 丙午(2026 立春后)稳定。
    """
    tz = timezone(timedelta(hours=8))
    return datetime(2026, 7, 12, 12, 0, tzinfo=tz)


@pytest.fixture
def request_id() -> str:
    """固定 request_id,便于断言错误响应。"""
    return "test-req-fixed-0001"


@pytest.fixture
def tz8():
    return timezone(timedelta(hours=8))


# ---------- /api/interpret 测试 fixtures ----------

from tests.fixtures.mock_ai import MockAIClient  # noqa: E402


@pytest.fixture
def mock_ai_client() -> MockAIClient:
    """默认 mock:返回固定文本,计数调用次数。"""
    return MockAIClient()


@pytest.fixture
def tmp_cache(tmp_path) -> "InterpretationCache":
    """临时 SQLite 缓存(用 tmp_path,测完即弃)。

    Returns:
        已 init_schema 的 InterpretationCache
    """
    from app.ai.cache import InterpretationCache
    cache = InterpretationCache(str(tmp_path / "test_interpret.db"))
    cache.init_schema()
    return cache


@pytest.fixture
def tmp_entitlement_store(tmp_path) -> "EntitlementStore":
    """临时 EntitlementStore(用 tmp_path,测完即弃)。

    与 tmp_cache 共用同一 tmp_path 目录但不同 db 文件,避免表锁冲突。
    """
    from app.entitlement import EntitlementStore
    store = EntitlementStore(str(tmp_path / "test_entitlement.db"))
    store.init_schema()
    return store


@pytest.fixture
def tmp_free_quota_store(tmp_path):
    """临时 FreeLLMQuotaStore(2026-10-07;每测试独立,互不污染计数)。"""
    from app.quota.store import FreeLLMQuotaStore
    store = FreeLLMQuotaStore(str(tmp_path / "test_free_quota.db"))
    store.init_schema()
    return store


@pytest.fixture(autouse=True)
def _isolated_free_quota_store(tmp_free_quota_store):
    """autouse:免费配额 store 全测试隔离(2026-10-07 review 轮发现)。

    裸 AsyncClient 测试(test_interpret_cache / test_interpret_prompt_version
    等自建 client)不经 interpret_client fixture(请求体改写须自带 `_legacy_birth_hook`
    请求钩子;autouse 的垫片本体已装)——
    若不在此兜底替换,免费 module 请求会打到模块级默认 store
    (data/qicompass.db):计数跨运行累积,当天满 30 后这些测试全量假红
    429,且污染 dev DB。autouse 保证无论测试用哪种 client 都不落真实库;
    显式 fixture(interpret_client 等)随后的替换在其之上,teardown 逆序
    恢复无冲突。
    """
    from app.main import app
    saved = getattr(app.state, "free_quota_store", None)
    app.state.free_quota_store = tmp_free_quota_store
    yield
    app.state.free_quota_store = saved


@pytest.fixture(autouse=True)
def _legacy_birth_shim(monkeypatch):
    """autouse:装旧 context 形态垫片(tests/fixtures/legacy_birth.py)。

    只对「登记过的 (content_hash, module)」生效,birth 路径测试零感知;
    自建 client 的测试(不经 interpret_client)也能用 legacy 形态。
    """
    from tests.fixtures import legacy_birth
    legacy_birth.install(monkeypatch)


@pytest.fixture
async def interpret_client(mock_ai_client, tmp_cache, tmp_entitlement_store,
                           tmp_free_quota_store):
    """FastAPI TestClient(ASGITransport),app.state 替换为 mock + tmp_db。

    同时替换 cache + entitlement_store + free_quota_store + ai_client,
    确保测试隔离。

    用法:
        async with interpret_client as ac:
            resp = await ac.post("/api/interpret", json={...})
    """
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    # 保存原始 state(测试后恢复,避免污染其他测试)
    saved_cache = getattr(app.state, "cache", None)
    saved_ai = getattr(app.state, "ai_client", None)
    saved_entitlement = getattr(app.state, "entitlement_store", None)
    saved_sf = getattr(app.state, "llm_singleflight", None)
    saved_quota = getattr(app.state, "free_quota_store", None)

    # 每个测试用独立 singleflight 实例,避免 inflight 跨测试残留
    from app.ai.singleflight import SingleflightCoalescer
    app.state.cache = tmp_cache
    app.state.ai_client = mock_ai_client
    app.state.entitlement_store = tmp_entitlement_store
    app.state.llm_singleflight = SingleflightCoalescer()
    app.state.free_quota_store = tmp_free_quota_store

    try:
        async with AsyncClient(transport=ASGITransport(app=app),
                               base_url="http://test",
                               event_hooks={"request": [_legacy_birth_hook]}
                               ) as ac:
            yield ac
    finally:
        app.state.cache = saved_cache
        app.state.ai_client = saved_ai
        app.state.entitlement_store = saved_entitlement
        app.state.llm_singleflight = saved_sf
        app.state.free_quota_store = saved_quota
