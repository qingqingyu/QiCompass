"""OpenAIClient Chat Completions API 请求/响应边界测试。

注:`interpret` 是 async(client 走 httpx.AsyncClient),所有用例需 await。
monkeypatch 策略:替换 `openai_module.httpx.AsyncClient` 为 fake 类,
其 `.post()` 直接调测试注入的 handler,不真发网络请求。
"""

from __future__ import annotations

import httpx
import pytest

from app.ai import openai_client as openai_module
from app.ai.openai_client import OpenAIClient
from app.config import (
    AI_CONNECT_TIMEOUT_SECONDS,
    AI_MAX_OUTPUT_TOKENS,
    AI_TIMEOUT_SECONDS,
)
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
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def _completed(text: object = "命书文本") -> dict:
    return {
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": text},
            "finish_reason": "stop",
        }],
    }


def _install_fake_async_client(monkeypatch, handler, *, ctor_sink=None):
    """把 openai_module.httpx.AsyncClient 替换成走 handler 的假 client。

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

    monkeypatch.setattr(openai_module.httpx, "AsyncClient", _FakeAsyncClient)


async def test_openai_client_request_contract(monkeypatch):
    captured = {}

    def handler(url, **kwargs):
        captured.update(url=url, **kwargs)
        return _FakeResponse(_completed())

    _install_fake_async_client(monkeypatch, handler)
    client = OpenAIClient(
        api_key="secret",
        model="gpt-test",
        base_url="https://api.example.com/v1",
    )

    assert await client.interpret("完整 prompt") == "命书文本"
    assert client.provider == "openai"
    assert client.model == "gpt-test"
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer secret"
    assert captured["json"] == {
        "model": "gpt-test",
        "messages": [{"role": "user", "content": "完整 prompt"}],
        "max_tokens": AI_MAX_OUTPUT_TOKENS,
        "temperature": 0.6,  # v1 prompt 系统默认值(老模块向后兼容)
    }


async def test_openai_client_strips_trailing_slash_from_base_url(monkeypatch):
    captured = {}

    def handler(url, **kwargs):
        captured.update(url=url)
        return _FakeResponse(_completed())

    _install_fake_async_client(monkeypatch, handler)
    client = OpenAIClient(
        api_key="k",
        model="m",
        base_url="https://api.example.com/v1/",
    )
    await client.interpret("p")
    # 末尾斜杠必须被去掉,避免 //chat/completions
    assert captured["url"] == "https://api.example.com/v1/chat/completions"


@pytest.mark.parametrize("payload,match", [
    ([], "JSON 顶层不是 object"),
    ({}, "空 choices"),
    ({"choices": []}, "空 choices"),
    ({"choices": ["x"]}, r"choices\[0\] 不是 object"),  # match 是正则:方括号要转义
    ({"choices": [{}]}, "message 不是 object"),  # message 默认 None
    ({"choices": [{"message": {}}]}, "message.content 为空"),
    (_completed("   "), "message.content 为空"),
    (_completed(123), "message.content 为空"),
    ({"choices": [{
        "index": 0,
        "message": {"role": "assistant", "content": "部分文本"},
        "finish_reason": "content_filter",
    }]}, "content_filter"),
])
async def test_openai_client_rejects_non_success_payload(monkeypatch, payload, match):
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse(payload),
    )
    with pytest.raises(AIProviderError, match=match) as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    # 拿到响应后的每个报错都带状态码(2026-12-20;部署自检要求「回复不完整」同时是 2xx 才通过)
    assert exc_info.value.provider_status == 200


async def test_openai_client_length_truncation_is_explicit_error(monkeypatch):
    """finish_reason=length(max_tokens 截断)→ AIProviderError,不返回半截文本。

    2026-09-27 反转旧决策(原测试断言「已有文本应正常返回」):真机 m1_talent
    实证——截断的半截 JSON 入缓存,iOS ChapterContent.parse 失败退回散文 =
    正文 JSON 裸奔。截断文本对 JSON 契约模块必然不可用,且对散文模块也是
    破相内容;显式报错让客户端重试(失败 refund),对齐错误显式传播。
    与 anthropic_client 的 stop_reason=max_tokens 拦截同口径。
    """
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse({
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": "截断的部分命书"},
                "finish_reason": "length",
            }],
        }),
    )
    with pytest.raises(AIProviderError, match="max_tokens 截断") as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.provider_status == 200  # 截断发生在 HTTP 200 之后,状态码照带


async def test_openai_client_rejects_non_json(monkeypatch):
    _install_fake_async_client(
        monkeypatch,
        lambda url, **kwargs: _FakeResponse(ValueError("bad json")),
    )
    with pytest.raises(AIProviderError, match="非 JSON") as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.provider_status == 200


@pytest.mark.parametrize("status,reason,match", [
    (401, "auth", "OPENAI_API_KEY"),
    (429, "rate_limit", "限流"),
    (500, "http_error", "HTTP 500"),
])
async def test_openai_client_maps_http_errors(monkeypatch, status, reason, match):
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    response = httpx.Response(status, request=request)

    def handler(*args, **kwargs):
        raise httpx.HTTPStatusError("upstream", request=request, response=response)

    _install_fake_async_client(monkeypatch, handler)
    with pytest.raises(AIProviderError, match=match) as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    # 2026-12-20:另带供应商状态码 provider_status(供部署自检给人话提示);
    # 对客户端的 http_status 仍是 503,对外契约不变
    assert exc_info.value.reason == reason
    assert exc_info.value.provider_status == status
    assert exc_info.value.http_status == 503


async def test_openai_client_truncation_on_2xx_carries_status(monkeypatch):
    """8 个 token 的探针被截断(reasoning 模型先吐思维链同理):HTTP 200 之后的 truncated
    也带 provider_status(2026-12-20)——部署自检要求「回复不完整」同时是 2xx 才通过。"""
    def handler(*args, **kwargs):
        return _FakeResponse({"choices": [{"index": 0, "message": {"role": "assistant",
                                          "content": "半截"}, "finish_reason": "length"}]})

    _install_fake_async_client(monkeypatch, handler)
    with pytest.raises(AIProviderError) as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.reason == "truncated"
    assert exc_info.value.provider_status == 200


@pytest.mark.parametrize("status", [301, 302, 307, 308])
async def test_openai_client_unfollowed_redirect_is_http_error_with_status(monkeypatch, status):
    """httpx 不跟随重定向,且它的 raise_for_status 对一切非 2xx(含 3xx)都抛
    HTTPStatusError:重定向走 HTTP 层分支,reason=http_error、provider_status=3xx——
    部署自检据此判「接口地址被重定向」不过(base_url 误写 http:// 就是这样)。这里用真
    httpx.Response 走 client 自己的 raise_for_status;_FakeResponse 的 raise_for_status
    是空操作,测不到这条真实路径。"""
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    redirect = httpx.Response(status, request=request,
                              headers={"location": "https://example.invalid/"})

    def handler(*args, **kwargs):
        return redirect

    _install_fake_async_client(monkeypatch, handler)
    with pytest.raises(AIProviderError) as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.reason == "http_error"
    assert exc_info.value.provider_status == status


async def test_openai_client_maps_timeout_and_preserves_cause(monkeypatch):
    timeout = httpx.ReadTimeout("slow")
    _install_fake_async_client(
        monkeypatch,
        lambda *args, **kwargs: (_ for _ in ()).throw(timeout),
    )
    with pytest.raises(AIProviderError, match="超时") as exc_info:
        await OpenAIClient(api_key="test-key").interpret("prompt")
    assert exc_info.value.__cause__ is timeout


async def test_openai_client_missing_key_is_explicit():
    with pytest.raises(AIProviderError, match="OPENAI_API_KEY not configured"):
        await OpenAIClient(api_key=None).interpret("prompt")


def test_openai_client_rejects_blank_base_url():
    with pytest.raises(ValueError, match="base_url"):
        OpenAIClient(api_key="k", model="m", base_url="   ")


# ===== v1 prompt 系统:temperature 分级 =====


async def test_openai_client_default_temperature_is_0_6(monkeypatch):
    """默认 temperature=0.6(老模块向后兼容)。"""
    captured = _capture_request(monkeypatch)
    client = OpenAIClient(api_key="test-key")
    await client.interpret("prompt")
    assert captured["json"]["temperature"] == 0.6


async def test_openai_client_passes_temperature_to_payload(monkeypatch):
    """显式 temperature=0.3(M0-M2 结构层)被正确传入 json payload。"""
    captured = _capture_request(monkeypatch)
    client = OpenAIClient(api_key="test-key")
    await client.interpret("prompt", temperature=0.3)
    assert captured["json"]["temperature"] == 0.3


def _capture_request(monkeypatch, *, ctor_sink=None):
    """安装 fake client 并返回 captured dict,handler 写入请求字段。

    ctor_sink: 可选 dict;若提供,同时捕获 httpx.AsyncClient 构造 kwargs。
    """
    captured: dict = {}

    def handler(url, **kwargs):
        captured.update(url=url, **kwargs)
        return _FakeResponse(_completed())

    _install_fake_async_client(monkeypatch, handler, ctor_sink=ctor_sink)
    return captured


# ===== 长文调用方(promo-site 加长版):max_tokens / timeout 透传 =====


async def test_openai_client_defaults_are_config_values(monkeypatch):
    """不传 max_tokens/timeout 时用 config 默认(App 路径行为不变)。

    2026-09-27 默认 1024→8192 / 90→150(对齐 v1 模板 1500-2500 字篇幅契约);
    断言对 config 真值而非字面量,防再次漂移。
    """
    ctor: dict = {}
    captured = _capture_request(monkeypatch, ctor_sink=ctor)
    await OpenAIClient(api_key="test-key").interpret("prompt")
    assert captured["json"]["max_tokens"] == AI_MAX_OUTPUT_TOKENS
    # 与 AnthropicClient 同款:read / write / pool 用生成预算,connect 单独压短
    assert ctor["timeout"] == httpx.Timeout(
        AI_TIMEOUT_SECONDS, connect=AI_CONNECT_TIMEOUT_SECONDS)
    assert ctor["trust_env"] is False


async def test_openai_client_passes_max_tokens_and_timeout(monkeypatch):
    """显式 max_tokens/timeout 透传到 payload 与 httpx 超时(promo 长文用)。"""
    ctor: dict = {}
    captured = _capture_request(monkeypatch, ctor_sink=ctor)
    await OpenAIClient(api_key="test-key").interpret(
        "prompt", max_tokens=16384, timeout=420.0,
    )
    assert captured["json"]["max_tokens"] == 16384
    assert ctor["timeout"] == httpx.Timeout(
        420.0, connect=AI_CONNECT_TIMEOUT_SECONDS)
    assert ctor["trust_env"] is False


async def test_openai_client_rejects_non_positive_max_tokens():
    """max_tokens <= 0 显式报错,不静默发畸形 payload。"""
    with pytest.raises(ValueError, match="max_tokens"):
        await OpenAIClient(api_key="test-key").interpret("prompt", max_tokens=0)


async def test_openai_client_rejects_non_positive_timeout():
    """timeout <= 0 显式报错,不立即超时。"""
    with pytest.raises(ValueError, match="timeout"):
        await OpenAIClient(api_key="test-key").interpret("prompt", timeout=-1.0)
