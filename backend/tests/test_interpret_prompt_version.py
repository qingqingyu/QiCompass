"""POST /api/interpret prompt_version 失效 + 请求校验测试。

验收用例(最终方案 §10):
2. test_prompt_version_invalidation(主验收):bump version → 老缓存失效重调 provider
8. test_target_date_module_mismatch:compatibility_free + target_date 非空 → 422
9. test_context_missing_fields:context 缺字段 → 422,错误信息含字段名
10. test_api_key_not_configured:api_key=None → 503
"""

from __future__ import annotations

from conftest import _legacy_birth_hook
from httpx import ASGITransport, AsyncClient

from app.ai.prompts import PROMPT_VERSIONS
from app.main import app
from app.models.interpret import InterpretRequest
from tests.fixtures.legacy_birth import legacy
from tests.fixtures.interpret_cases import COMPATIBILITY_CONTEXT


async def _post_interpret(ac: AsyncClient, payload: dict) -> tuple[int, dict]:
    resp = await ac.post("/api/interpret", json=payload)
    return resp.status_code, resp.json()


# ===== 2. 主验收:prompt_version 失效 =====


async def test_prompt_version_invalidation(interpret_client, mock_ai_client,
                                            monkeypatch):
    """bump prompt_version → 老缓存失效重调 provider;新版本再请求命中。

    注:TASK-30.6 例子迁到 compatibility_free(现版本 10,2027-01-02);
    本测试模拟 10→11 的进一步 bump,验证失效机制(bump 时同步改这里的数字与映射)。
    """
    payload = {
        "content_hash": "test-hash-version-001",
        "module": "compatibility_free",
        "context": COMPATIBILITY_CONTEXT,
        "target_date": None,
    }

    # 第一次:当前版本 miss → 调 provider
    assert PROMPT_VERSIONS["compatibility_free"] == 10
    code1, b1 = await _post_interpret(interpret_client, payload)
    assert code1 == 200, b1
    assert b1["cached"] is False
    assert b1["prompt_version"] == 10
    assert mock_ai_client.call_count == 1

    # bump version 10 → 11(模拟未来再 bump)。compatibility_free 已文件化,
    # v11 模板尚不存在——bump 时真实流程会 git mv 到三语 v11 文件;这里 monkeypatch
    # _load_template 让 v11 复用 v10 正文,专测「缓存键含版本 → miss」机制
    import app.ai.prompts as prompts_mod
    _orig_load = prompts_mod._load_template
    monkeypatch.setitem(PROMPT_VERSIONS, "compatibility_free", 11)
    monkeypatch.setattr(
        prompts_mod, "_load_template",
        lambda m, lang, v: _orig_load(
            m, lang, 10 if (m == "compatibility_free" and v == 11) else v))

    # 同 content_hash 再请求:v11 miss(老 v10 缓存不命中)→ 重调 provider
    code2, b2 = await _post_interpret(interpret_client, payload)
    assert code2 == 200, b2
    assert b2["cached"] is False
    assert b2["prompt_version"] == 11
    assert mock_ai_client.call_count == 2

    # 再请求一次:v11 hit
    code3, b3 = await _post_interpret(interpret_client, payload)
    assert code3 == 200, b3
    assert b3["cached"] is True
    assert b3["prompt_version"] == 11
    assert mock_ai_client.call_count == 2, "v11 缓存命中不应再调 provider"


# ===== 8. target_date 与 module 不匹配 → 422 =====


async def test_target_date_module_mismatch(interpret_client):
    """module=compatibility_free + target_date 非空 → 422。"""
    payload = {
        "content_hash": "test-hash-mismatch",
        "module": "compatibility_free",
        "context": COMPATIBILITY_CONTEXT,
        "target_date": "2026-07-12",  # compatibility_free 不应有 target_date
    }
    code, body = await _post_interpret(interpret_client, payload)
    assert code == 422, body
    assert body["error"]["code"] == "INVALID_INPUT"


async def test_daily_fortune_without_target_date_returns_422(interpret_client):
    """module=daily_fortune + target_date=null → 422。"""
    from tests.fixtures.interpret_cases import DAILY_FORTUNE_CONTEXT
    payload = {
        "content_hash": "test-hash-no-date",
        "module": "daily_fortune",
        "context": DAILY_FORTUNE_CONTEXT,
        "target_date": None,  # daily_fortune 必须有 target_date
    }
    code, body = await _post_interpret(interpret_client, payload)
    assert code == 422, body
    assert body["error"]["code"] == "INVALID_INPUT"


# ===== 9. context 缺字段 → 422,错误信息含字段名 =====


async def test_context_missing_fields(interpret_client):
    """compatibility_free context 缺 context_label → 422,message 含缺失字段名。"""
    incomplete_context = {k: v for k, v in COMPATIBILITY_CONTEXT.items()
                         if k != "context_label"}
    payload = {
        "content_hash": "test-hash-missing-fields",
        "module": "compatibility_free",
        "context": incomplete_context,
        "target_date": None,
    }
    code, body = await _post_interpret(interpret_client, payload)
    assert code == 422, body
    assert body["error"]["code"] == "INVALID_INPUT"
    assert "context_label" in body["error"]["message"], \
        "错误信息必须含缺失字段名"


async def test_blank_content_hash_returns_422(interpret_client):
    """content_hash 不能为空白,否则缓存键无意义。"""
    payload = {
        "content_hash": "   ",
        "module": "compatibility_free",
        "context": COMPATIBILITY_CONTEXT,
        "target_date": None,
    }
    code, body = await _post_interpret(interpret_client, payload)
    assert code == 422, body
    assert body["error"]["code"] == "INVALID_INPUT"
    assert "content_hash" in body["error"]["message"]


def test_content_hash_is_stripped_before_cache_key():
    """content_hash 首尾空白应规范化,避免无意义缓存键差异。"""
    req = legacy(InterpretRequest,
        content_hash="  test-hash-strip  ",
        module="compatibility_free",
        context=COMPATIBILITY_CONTEXT,
        target_date=None,
    )
    assert req.content_hash == "test-hash-strip"


# ===== 10. ANTHROPIC_API_KEY 未配置 → 503 =====


async def test_api_key_not_configured(tmp_cache):
    """AnthropicClient(api_key=None) → 调 /api/interpret 返回 503。"""
    from app.ai.anthropic_client import AnthropicClient

    no_key_client = AnthropicClient(api_key=None)
    saved_cache = getattr(app.state, "cache", None)
    saved_ai = getattr(app.state, "ai_client", None)
    app.state.cache = tmp_cache
    app.state.ai_client = no_key_client

    try:
        async with AsyncClient(transport=ASGITransport(app=app),
                               base_url="http://test",
                               event_hooks={"request": [_legacy_birth_hook]}) as ac:
            payload = {
                "content_hash": "test-hash-no-key",
                "module": "compatibility_free",
                "context": COMPATIBILITY_CONTEXT,
                "target_date": None,
            }
            code, body = await _post_interpret(ac, payload)
        assert code == 503, body
        assert body["error"]["code"] == "AI_PROVIDER_ERROR"
        assert "ANTHROPIC_API_KEY not configured" in body["error"]["message"]
    finally:
        app.state.cache = saved_cache
        app.state.ai_client = saved_ai


async def test_interpret_generated_at_no_microseconds(interpret_client,
                                                       mock_ai_client):
    """generated_at 序列化不含微秒(iOS .iso8601 dateDecodingStrategy 不支持小数秒)。"""
    payload = {
        "content_hash": "test-hash-no-microseconds",
        "module": "compatibility_free",
        "context": COMPATIBILITY_CONTEXT,
        "target_date": None,
    }
    code, body = await _post_interpret(interpret_client, payload)
    assert code == 200, body
    ga = body["generated_at"]
    assert "." not in ga, f"generated_at 含微秒(iOS 解码会失败): {ga}"
