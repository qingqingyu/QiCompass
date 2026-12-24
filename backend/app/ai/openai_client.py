"""OpenAI Chat Completions API 同步客户端(httpx)。

支持自定义 base_url,兼容官方 / Azure / 第三方代理(如 clawto.link)。
注意:不用 Responses API(/v1/responses),因为大多数第三方网关不支持。
"""

from __future__ import annotations

import httpx

from ..config import (
    AI_CONNECT_TIMEOUT_SECONDS,
    AI_MAX_OUTPUT_TOKENS,
    AI_TIMEOUT_SECONDS,
    OPENAI_MODEL,
)
from ..errors import AIProviderError


class OpenAIClient:
    """OpenAI Chat Completions API 适配器。"""

    provider = "openai"

    def __init__(
        self,
        api_key: str | None,
        model: str = OPENAI_MODEL,
        base_url: str = "https://api.openai.com/v1",
    ):
        if not model.strip():
            raise ValueError("OpenAI model must not be blank")
        if not base_url.strip():
            raise ValueError("OpenAI base_url must not be blank")
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")

    @property
    def model(self) -> str:
        return self._model

    async def interpret(
        self, prompt: str, *, temperature: float = 0.6,
        max_tokens: int | None = None,
        timeout: float | None = None,
        module: str | None = None,
    ) -> str:
        """调 OpenAI Chat Completions API,返回 choices[0].message.content。

        module: 发起调用的业务 module(监控计数维度,由 MeteredAIClient 包装层读取;
        None 计 "unknown")。本 client 不消费:按模块声明的思考强度(config.resolve_effort)
        只有 AnthropicClient 会发,这一路线上是不产思维链的 DeepSeek。

        Args:
            prompt: 用户 prompt 文本
            temperature: 0.0-2.0(OpenAI 范围,本系统实际只用 0.3 / 0.6 两档);
                v1 prompt 系统按 module 分级,M0-M2 结构层 0.3,M3-M7 叙述层 0.6。
                调用方通过 config.resolve_temperature(module) 取值后传入。
            max_tokens: 输出 token 上限;None 用 config.AI_MAX_OUTPUT_TOKENS(App 16384)。
                长文调用方(如 promo-site 加长版)按需放大。
            timeout: 生成预算秒数(read / write / pool);None 用 config.AI_TIMEOUT_SECONDS
                (App 960s;两家 client 共用这一常量,2026-12-20 随 z.ai 侧保留 thinking 由
                150s 上调)。长 max_tokens 生成耗时更长,调用方应同步放大。建连超时不随
                本值放大,固定取 config.AI_CONNECT_TIMEOUT_SECONDS。
        """
        if not self._api_key:
            raise AIProviderError(
                "OPENAI_API_KEY not configured"
                "(后端未设置 API key,无法调用 OpenAI)",
                reason="no_api_key",
            )
        if max_tokens is not None and max_tokens <= 0:
            raise ValueError(
                f"max_tokens must be a positive integer (got {max_tokens})"
            )
        if timeout is not None and timeout <= 0:
            raise ValueError(
                f"timeout must be a positive number of seconds (got {timeout})"
            )

        url = f"{self._base_url}/chat/completions"
        # httpx.Timeout 与 AnthropicClient 同款:read / write / pool 用生成预算,connect 单独
        # 压短(单值 timeout 会把 connect 也设成同一个数,上游不可达时要空等到预算耗尽;见
        # config.AI_CONNECT_TIMEOUT_SECONDS)。
        budget = timeout if timeout is not None else AI_TIMEOUT_SECONDS
        try:
            # trust_env=False:不读 HTTPS_PROXY/HTTP_PROXY 环境变量。
            # 原因:本地开发用的代理软件(Clash/Surge/V2Ray)TLS-in-TLS 隧道
            # 经常出 SSL EOF,而 clawto.link 这种国内/亚洲 endpoint 本就不需要代理。
            # 部署到生产后,服务器一般也不该走用户级代理。
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(budget, connect=AI_CONNECT_TIMEOUT_SECONDS),
                trust_env=False,
            ) as client:
                resp = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self._model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": max_tokens if max_tokens is not None else AI_MAX_OUTPUT_TOKENS,
                        "temperature": temperature,
                    },
                )
                resp.raise_for_status()
        except httpx.TimeoutException as e:
            raise AIProviderError(
                f"OpenAI API 超时({type(e).__name__}): {e}",
                reason="timeout",
            ) from e
        except httpx.HTTPStatusError as e:
            status_code = e.response.status_code
            if status_code == 429:
                raise AIProviderError(
                    f"OpenAI API 限流({type(e).__name__}): HTTP {status_code}",
                    reason="rate_limit",
                    provider_status=status_code,
                ) from e
            if status_code == 401:
                raise AIProviderError(
                    "OpenAI API key 无效或未授权(HTTP 401),"
                    "请检查 OPENAI_API_KEY 配置",
                    reason="auth",
                    provider_status=status_code,
                ) from e
            raise AIProviderError(
                f"OpenAI API HTTP {status_code}({type(e).__name__})",
                reason="http_error",
                provider_status=status_code,
            ) from e
        except httpx.RequestError as e:
            raise AIProviderError(
                f"OpenAI API 调用失败({type(e).__name__}): {e}",
                reason="network",
            ) from e

        # 以下都是 HTTP 2xx 之后的形状 / 截断判定(非 2xx 一律在上面的 HTTPStatusError
        # 分支:raise_for_status 对 1xx / 3xx / 4xx / 5xx 都抛,重定向 httpx 也不跟随)。
        # 这里也带 provider_status(2026-12-20,恒为 2xx):部署自检(app/ai_selfcheck.py)
        # 据此把「通过 = reason 属于回复不完整 且 状态码是 2xx」写成显式条件,不依赖
        # client 的分支顺序。
        try:
            payload = resp.json()
        except ValueError as e:
            raise AIProviderError(
                f"OpenAI 返回非 JSON 响应({type(e).__name__}): {e}",
                reason="bad_response",
                provider_status=resp.status_code,
            ) from e

        if not isinstance(payload, dict):
            raise AIProviderError(
                "OpenAI 返回 JSON 顶层不是 object"
                f"(type={type(payload).__name__})",
                reason="bad_response",
                provider_status=resp.status_code,
            )

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AIProviderError(
                "OpenAI 返回空 choices(无 message)",
                reason="bad_response",
                provider_status=resp.status_code,
            )

        first = choices[0]
        if not isinstance(first, dict):
            raise AIProviderError(
                f"OpenAI choices[0] 不是 object(type={type(first).__name__})",
                reason="bad_response",
                provider_status=resp.status_code,
            )

        # content_filter 优先抛错(类比 Responses API 的 refusal 处理):
        # 即使有部分文本,只要被 filter 拦截就视为解读不可用,不能展示半截。
        finish_reason = first.get("finish_reason")
        if finish_reason == "content_filter":
            raise AIProviderError(
                "OpenAI 拒绝生成解读(content_filter)",
                reason="content_filter",
                provider_status=resp.status_code,
            )
        # 截断显式报错(2026-09-27):finish_reason=length 时文本必然不完整,
        # v1 模块契约是完整 JSON,半截 JSON 一旦入缓存会被 iOS 当散文渲染
        # (与 anthropic_client 的 stop_reason=max_tokens 拦截同口径)。
        if finish_reason == "length":
            raise AIProviderError(
                f"OpenAI 输出被 max_tokens 截断(finish_reason=length,"
                f"文本不完整,model={self._model})",
                reason="truncated",
                provider_status=resp.status_code,
            )

        message = first.get("message")
        if not isinstance(message, dict):
            raise AIProviderError(
                f"OpenAI message 不是 object(type={type(message).__name__})",
                reason="bad_response",
                provider_status=resp.status_code,
            )

        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content
        # content 可能是 None / 空串 / 非预期类型(如 tool_calls 触发)
        raise AIProviderError(
            "OpenAI 返回 message.content 为空"
            f"(finish_reason={finish_reason!r}, type={type(content).__name__})",
            reason="bad_response",
            provider_status=resp.status_code,
        )
