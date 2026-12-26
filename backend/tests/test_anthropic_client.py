"""AnthropicClient 外部请求/响应边界测试。

注:`interpret` 是 async(client 走 httpx.AsyncClient),所有用例需 await。
monkeypatch 策略:替换 `anthropic_module.httpx.AsyncClient` 为 fake 类,
其 `.post()` 直接调测试注入的 handler,不真发网络请求。
"""

from __future__ import annotations

import httpx
import pytest

from app.ai import anthropic_client as anthropic_module
from app.ai.anthropic_client import AnthropicClient
from app.errors import AIProviderError


class _FakeResponse:
    # status_code 固定 200:client 拿到响应后的形状 / 截断报错会读它带 provider_status
    # (2026-12-20)。假响应的 raise_for_status 是空操作,3xx 的真实路径另用 httpx.Response 测
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


def _install_fake_async_client(monkeypatch, handler, *, ctor_sink=None):
    """把 anthropic_module.httpx.AsyncClient 替换成走 handler 的假 client。

    handler: (url, **kwargs) -> _FakeResponse 或 raise 异常
    ctor_sink: 可选 dict;若提供,把 httpx.AsyncClient(...) 的 kwargs 写入
        (用于长文超时测试验证 timeout 透传)。
    """

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            if ctor_sink is not None:
                ctor_sink.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            return handler(url, **kwargs)

    monkeypatch.setattr(anthropic_module.httpx, "AsyncClient", _FakeAsyncClient)


async def test_anthropic_client_request_contract(monkeypatch):
    captured = {}

    def handler(url, **kwargs):
        captured.update(url=url, **kwargs)
        return _FakeResponse({"content": [{"type": "text", "text": "命书"}]})

    _install_fake_async_client(monkeypatch, handler)
    client = AnthropicClient(api_key="secret", model="claude-test")

    assert await client.interpret("prompt") == "命书"
    assert client.provider == "anthropic"
    assert client.model == "claude-test"
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "secret"
    assert captured["json"]["messages"] == [
        {"role": "user", "content": "prompt"}
    ]


async def test_anthropic_client_custom_base_url(monkeypatch):
    """自定义 base_url(Anthropic 协议中转,如 z.ai):/v1/messages 拼在 base 后。

    默认(不传 base_url)仍走官方 endpoint,由
    test_anthropic_client_request_contract 覆盖。
    """
    captured = _capture_request(monkeypatch)
    client = AnthropicClient(
        api_key="secret", model="glm-5.2",
        base_url="https://api.z.ai/api/anthropic/",
    )

    await client.interpret("prompt")

    assert captured["url"] == "https://api.z.ai/api/anthropic/v1/messages"
    assert captured["headers"]["x-api-key"] == "secret"
    assert captured["json"]["model"] == "glm-5.2"


async def test_anthropic_client_blank_base_url_rejected():
    with pytest.raises(ValueError, match="base_url must not be blank"):
        AnthropicClient(api_key="secret", base_url="   ")


@pytest.mark.parametrize("payload,match", [
    ([], "JSON 顶层不是 object"),
    ({"content": {"text": "bad"}}, "空 content"),
    ({"content": [{"type": "text", "text": "   "}]}, "无 text 字段"),
    ({"content": [{"type": "text", "text": 123}]}, "无 text 字段"),
])
async def test_anthropic_client_rejects_malformed_payload(
    monkeypatch, payload, match,
):
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse(payload),
    )
    with pytest.raises(AIProviderError, match=match) as exc_info:
        await AnthropicClient(api_key="test-key").interpret("prompt")
    # 拿到响应后的每个报错都带状态码(2026-12-20;部署自检要求「回复不完整」同时是 2xx 才通过)
    assert exc_info.value.provider_status == 200


async def test_anthropic_client_uses_first_non_empty_text_block(monkeypatch):
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse({
            "content": [
                {"type": "thinking"},
                {"type": "text", "text": "命书文本"},
            ],
        }),
    )
    assert await AnthropicClient(api_key="test-key").interpret("prompt") == "命书文本"


async def test_anthropic_client_missing_key_is_explicit():
    with pytest.raises(AIProviderError, match="ANTHROPIC_API_KEY not configured"):
        await AnthropicClient(api_key=None).interpret("prompt")


@pytest.mark.parametrize("status,reason,match", [
    (401, "auth", "ANTHROPIC_API_KEY"),
    (429, "rate_limit", "限流"),
    (404, "http_error", "HTTP 404"),
    (503, "http_error", "HTTP 503"),
])
async def test_anthropic_client_http_errors_carry_provider_status(monkeypatch, status, reason, match):
    """上游回 HTTP 错误时:reason 分型照旧,另带供应商状态码 provider_status
    (2026-12-20,供部署自检 app/ai_selfcheck.py 按「对方回了什么」给人话提示);
    对客户端的 http_status 仍是 503,对外契约不变。"""
    request = httpx.Request("POST", "https://api.z.ai/api/anthropic/v1/messages")
    response = httpx.Response(status, request=request)

    def handler(*args, **kwargs):
        raise httpx.HTTPStatusError("upstream", request=request, response=response)

    _install_fake_async_client(monkeypatch, handler)
    with pytest.raises(AIProviderError, match=match) as exc_info:
        await AnthropicClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.reason == reason
    assert exc_info.value.provider_status == status
    assert exc_info.value.http_status == 503


async def test_anthropic_client_truncation_on_2xx_carries_status(monkeypatch):
    """8 个 token 的探针被截断:HTTP 200 之后的 truncated 也带 provider_status
    (2026-12-20)——部署自检要求「回复不完整」同时是 2xx 才通过。"""
    def handler(*args, **kwargs):
        return _FakeResponse(
            {"stop_reason": "max_tokens", "content": [{"type": "text", "text": "半截"}]})

    _install_fake_async_client(monkeypatch, handler)
    with pytest.raises(AIProviderError) as exc_info:
        await AnthropicClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.reason == "truncated"
    assert exc_info.value.provider_status == 200


@pytest.mark.parametrize("status", [301, 302, 307, 308])
async def test_anthropic_client_unfollowed_redirect_is_http_error_with_status(monkeypatch, status):
    """httpx 不跟随重定向,且它的 raise_for_status 对一切非 2xx(含 3xx)都抛
    HTTPStatusError:重定向走 HTTP 层分支,reason=http_error、provider_status=3xx——
    部署自检据此判「接口地址被重定向」不过(base_url 误写 http:// 就是这样)。这里用真
    httpx.Response 走 client 自己的 raise_for_status;_FakeResponse 的 raise_for_status
    是空操作,测不到这条真实路径。"""
    request = httpx.Request("POST", "https://api.z.ai/api/anthropic/v1/messages")
    redirect = httpx.Response(status, request=request,
                              headers={"location": "https://example.invalid/"})

    def handler(*args, **kwargs):
        return redirect

    _install_fake_async_client(monkeypatch, handler)
    with pytest.raises(AIProviderError) as exc_info:
        await AnthropicClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.reason == "http_error"
    assert exc_info.value.provider_status == status


# ===== v1 prompt 系统:temperature 分级 =====


async def test_anthropic_client_default_temperature_is_0_6(monkeypatch):
    """默认 temperature=0.6(老模块向后兼容,不传 temperature 时走 0.6)。"""
    captured = _capture_request(monkeypatch)
    client = AnthropicClient(api_key="test-key")
    await client.interpret("prompt")
    assert captured["json"]["temperature"] == 0.6


async def test_anthropic_client_passes_temperature_to_payload(monkeypatch):
    """显式 temperature=0.3(M0-M2 结构层)被正确传入 json payload。"""
    captured = _capture_request(monkeypatch)
    client = AnthropicClient(api_key="test-key")
    await client.interpret("prompt", temperature=0.3)
    assert captured["json"]["temperature"] == 0.3


# ===== 思考强度(2026-12-24):按 module 声明,只有声明了的才发 output_config =====


@pytest.mark.parametrize("module", ["compatibility_free", "compatibility_paid", "m0_structure", "m7_manual",
                                    "daily_fortune", "daily_ask"])
async def test_anthropic_client_sends_low_effort_when_module_declares_it(monkeypatch, module):
    """合盘 / 命书 / 每日 / 问事用低思考强度:z.ai 不传就是最高档,慢且把句子磨得短碎(config.MODULE_EFFORTS)。"""
    captured = _capture_request(monkeypatch)
    await AnthropicClient(api_key="test-key").interpret("prompt", module=module)
    assert captured["json"]["output_config"] == {"effort": "low"}


@pytest.mark.parametrize("module", [None, "translate", "translate:compatibility_free"])
async def test_anthropic_client_omits_effort_when_module_declares_none(monkeypatch, module):
    """没有声明强度的模块(翻译 / 不带 module 的调用)不发该字段,用供应商默认。"""
    captured = _capture_request(monkeypatch)
    await AnthropicClient(api_key="test-key").interpret("prompt", module=module)
    assert "output_config" not in captured["json"]


def _capture_request(monkeypatch, *, ctor_sink=None):
    """安装 fake client 并返回 captured dict,handler 写入请求字段。

    ctor_sink: 可选 dict;若提供,同时捕获 httpx.AsyncClient 构造 kwargs。
    """
    captured: dict = {}

    def handler(url, **kwargs):
        captured.update(url=url, **kwargs)
        return _FakeResponse({"content": [{"type": "text", "text": "命书"}]})

    _install_fake_async_client(monkeypatch, handler, ctor_sink=ctor_sink)
    return captured


# ===== 长文调用方(promo-site 加长版):max_tokens / timeout 透传 =====


async def test_anthropic_client_defaults_are_config_values(monkeypatch):
    """不传 max_tokens/timeout 时用 config 默认(App 路径行为不变)。

    2026-09-27 默认 1024→8192 / 90→150(对齐 v1 模板 1500-2500 字篇幅契约,
    详见 config.py 注释);断言对 config 真值而非字面量,防再次漂移。
    2026-12-20:max_tokens 改用 z.ai 侧专用的 ANTHROPIC_MAX_OUTPUT_TOKENS(含思维链
    预算),不再与 openai 侧共用 AI_MAX_OUTPUT_TOKENS;timeout 默认随 config 150→960。
    """
    from app.config import (
        AI_CONNECT_TIMEOUT_SECONDS,
        AI_MAX_OUTPUT_TOKENS,
        AI_TIMEOUT_SECONDS,
        ANTHROPIC_MAX_OUTPUT_TOKENS,
    )
    ctor: dict = {}
    captured = _capture_request(monkeypatch, ctor_sink=ctor)
    await AnthropicClient(api_key="test-key").interpret("prompt")
    assert captured["json"]["max_tokens"] == ANTHROPIC_MAX_OUTPUT_TOKENS
    # 锁住「两侧上限已分家」这件事本身:z.ai 的 thinking 计入 max_tokens,回到 16384
    # 会让合盘 / 每日解读重新大面积截断(2026-12-20 实测 8 次中 3 次答案只剩 3 字)
    assert ANTHROPIC_MAX_OUTPUT_TOKENS > AI_MAX_OUTPUT_TOKENS
    # 生成预算落在 read / write / pool 上;connect 单独压短(单值 timeout 会把 connect 也
    # 设成 960s,上游不可达时要空等 16 分钟才报 ConnectTimeout——2026-12-20 review)
    assert ctor["timeout"] == httpx.Timeout(
        AI_TIMEOUT_SECONDS, connect=AI_CONNECT_TIMEOUT_SECONDS)
    assert ctor["timeout"].connect < ctor["timeout"].read


async def test_anthropic_client_passes_max_tokens_and_timeout(monkeypatch):
    """显式 max_tokens/timeout 透传到 payload 与 httpx 超时(promo 长文用)。"""
    from app.config import AI_CONNECT_TIMEOUT_SECONDS
    ctor: dict = {}
    captured = _capture_request(monkeypatch, ctor_sink=ctor)
    await AnthropicClient(api_key="test-key").interpret(
        "prompt", max_tokens=16384, timeout=420.0,
    )
    assert captured["json"]["max_tokens"] == 16384
    # 显式 timeout 仍是 read / write / pool 的预算;connect 不随它放大
    assert ctor["timeout"] == httpx.Timeout(
        420.0, connect=AI_CONNECT_TIMEOUT_SECONDS)


async def test_anthropic_client_rejects_non_positive_max_tokens():
    """max_tokens <= 0 显式报错,不静默发畸形 payload。"""
    with pytest.raises(ValueError, match="max_tokens"):
        await AnthropicClient(api_key="test-key").interpret("prompt", max_tokens=0)


async def test_anthropic_client_rejects_non_positive_timeout():
    """timeout <= 0 显式报错,不立即超时。"""
    with pytest.raises(ValueError, match="timeout"):
        await AnthropicClient(api_key="test-key").interpret("prompt", timeout=-1.0)


# ===== 截断显式报错(2026-09-27:max_tokens 截断不再静默成功)=====


async def test_anthropic_client_max_tokens_truncation_is_explicit_error(monkeypatch):
    """stop_reason=max_tokens(截断)→ AIProviderError,不返回半截文本。

    真机 m1_talent 实证(2026-09-26):z.ai 中转 glm-5.2 输出在 1024 token
    截断,半截 JSON 入缓存,iOS ChapterContent.parse 失败退回散文 =
    正文 JSON 裸奔。截断必须显式失败(错误显式传播)。
    """
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse({
            "stop_reason": "max_tokens",
            "content": [{"type": "text", "text": '{"innate": [{"name": "半截'}],
        }),
    )
    with pytest.raises(AIProviderError, match="max_tokens 截断") as exc_info:
        await AnthropicClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.provider_status == 200  # 截断发生在 HTTP 200 之后,状态码照带


async def test_anthropic_client_end_turn_returns_text(monkeypatch):
    """stop_reason=end_turn(正常完稿)照常返回文本(拦截只针对截断)。"""
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse({
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "命书完稿"}],
        }),
    )
    assert await AnthropicClient(api_key="test-key").interpret("prompt") == "命书完稿"
