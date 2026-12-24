"""Anthropic Messages API 同步客户端(httpx)。

支持自定义 base_url(Anthropic 协议中转,如 z.ai /api/anthropic)。
"""

from __future__ import annotations

import httpx

from ..config import (
    AI_CONNECT_TIMEOUT_SECONDS,
    AI_TIMEOUT_SECONDS,
    ANTHROPIC_MAX_OUTPUT_TOKENS,
    ANTHROPIC_MODEL,
    resolve_effort,
)
from ..errors import AIProviderError


class AnthropicClient:
    """Anthropic Messages API 适配器。"""

    provider = "anthropic"
    _DEFAULT_BASE_URL = "https://api.anthropic.com"

    def __init__(
        self,
        api_key: str | None,
        model: str = ANTHROPIC_MODEL,
        base_url: str | None = None,
    ):
        if not model.strip():
            raise ValueError("Anthropic model must not be blank")
        if base_url is not None and not base_url.strip():
            raise ValueError("Anthropic base_url must not be blank")
        self._api_key = api_key
        self._model = model
        # 中转 endpoint 传根地址(如 https://api.z.ai/api/anthropic),
        # /v1/messages 由本类拼接,与官方 URL 形状保持一致。
        self._base_url = (base_url or self._DEFAULT_BASE_URL).rstrip("/")

    @property
    def model(self) -> str:
        return self._model

    async def interpret(
        self, prompt: str, *, temperature: float = 0.6,
        max_tokens: int | None = None,
        timeout: float | None = None,
        module: str | None = None,
    ) -> str:
        """调 Anthropic Messages API,返回第一个非空文本块。

        Args:
            prompt: 用户 prompt 文本
            temperature: 0.0-1.0(Anthropic 范围);v1 prompt 系统按 module 分级,
                M0-M2 结构层 0.3,M3-M7 叙述层 0.6。调用方通过
                config.resolve_temperature(module) 取值后传入。
            max_tokens: 输出 token 上限;None 用 config.ANTHROPIC_MAX_OUTPUT_TOKENS
                (App 65536,含思维链预算;2026-12-20 起,此前与 openai 侧共用 16384——
                z.ai 的 thinking 默认开启且 reasoning token 计入 max_tokens,16k 下常
                把额度全花在「想」上、正文被截断)。显式传入 max_tokens 的调用方以传入值为准
                (如 promo-site 加长版——它自带的 32768 已低于本默认,走 z.ai 时思维链
                仍可能挤占额度)。
            timeout: 生成预算秒数(read / write / pool);None 用 config.AI_TIMEOUT_SECONDS
                (App 960s)。长 max_tokens 生成耗时更长,调用方应同步放大。建连超时
                不随本值放大,固定取 config.AI_CONNECT_TIMEOUT_SECONDS。
            module: 发起调用的业务 module。两处用它:MeteredAIClient 包装层的监控计数
                维度(None 计 "unknown"),以及本 client 按它取思考强度
                (config.resolve_effort;未声明的模块不发 output_config,用供应商默认)。
        """
        if not self._api_key:
            raise AIProviderError(
                "ANTHROPIC_API_KEY not configured"
                "(后端未设置 API key,无法调用 Anthropic)",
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

        # httpx.Timeout:read / write / pool 用调用方给的(缺省 AI_TIMEOUT_SECONDS)生成预算,
        # connect 单独压短——单值 timeout 会把 connect 也设成同一个数,上游不可达时要空等到
        # 生成预算耗尽才报 ConnectTimeout(见 config.AI_CONNECT_TIMEOUT_SECONDS)。
        budget = timeout if timeout is not None else AI_TIMEOUT_SECONDS
        body: dict = {
            "model": self._model,
            "max_tokens": (
                max_tokens if max_tokens is not None
                else ANTHROPIC_MAX_OUTPUT_TOKENS),
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        effort = resolve_effort(module)
        if effort is not None:
            body["output_config"] = {"effort": effort}
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(budget, connect=AI_CONNECT_TIMEOUT_SECONDS),
            ) as client:
                resp = await client.post(
                    f"{self._base_url}/v1/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json=body,
                )
                resp.raise_for_status()
        except httpx.TimeoutException as e:
            raise AIProviderError(
                f"Anthropic API 超时({type(e).__name__}): {e}",
                reason="timeout",
            ) from e
        except httpx.HTTPStatusError as e:
            status_code = e.response.status_code
            if status_code == 429:
                raise AIProviderError(
                    f"Anthropic API 限流({type(e).__name__}): HTTP {status_code}",
                    reason="rate_limit",
                    provider_status=status_code,
                ) from e
            if status_code == 401:
                raise AIProviderError(
                    "Anthropic API key 无效或未授权(HTTP 401),"
                    "请检查 ANTHROPIC_API_KEY 配置",
                    reason="auth",
                    provider_status=status_code,
                ) from e
            raise AIProviderError(
                f"Anthropic API HTTP {status_code}({type(e).__name__})",
                reason="http_error",
                provider_status=status_code,
            ) from e
        except httpx.RequestError as e:
            raise AIProviderError(
                f"Anthropic API 调用失败({type(e).__name__}): {e}",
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
                f"Anthropic 返回非 JSON 响应({type(e).__name__}): {e}",
                reason="bad_response",
                provider_status=resp.status_code,
            ) from e

        if not isinstance(payload, dict):
            raise AIProviderError(
                "Anthropic 返回 JSON 顶层不是 object"
                f"(type={type(payload).__name__})",
                reason="bad_response",
                provider_status=resp.status_code,
            )

        content = payload.get("content")
        if not isinstance(content, list) or not content:
            raise AIProviderError(
                "Anthropic 返回空 content(无文本块)",
                reason="bad_response",
                provider_status=resp.status_code,
            )

        # 截断显式报错(2026-09-27):stop_reason=max_tokens 时文本必然不完整,
        # v1 模块契约是完整 JSON,半截 JSON 一旦入缓存会被 iOS 当散文渲染
        # (真机 m1_talent 实证)。此处拦截 = 错误显式传播,不静默返回截断文本。
        # 只拦显式 max_tokens;字段缺失/其他值(end_turn 等)照常放行。
        if payload.get("stop_reason") == "max_tokens":
            raise AIProviderError(
                "Anthropic 输出被 max_tokens 截断(stop_reason=max_tokens,"
                f"文本不完整,model={self._model})",
                reason="truncated",
                provider_status=resp.status_code,
            )

        for block in content:
            text = block.get("text") if isinstance(block, dict) else None
            if isinstance(text, str) and text.strip():
                return text

        first = content[0]
        first_type = first.get("type", "?") if isinstance(first, dict) else "?"
        raise AIProviderError(
            "Anthropic 返回 content 无 text 字段"
            f"(first_type={first_type})",
            reason="bad_response",
            provider_status=resp.status_code,
        )
