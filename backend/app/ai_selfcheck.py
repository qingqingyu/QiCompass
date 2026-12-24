"""AI 路由鉴权自检——部署时在新镜像里跑,任何一路不过就不上线。

为什么需要(2026-12-19 事故):线上 `.env` 里的 z.ai key 是旧的(401),合盘解读 /
每日运势解读 / 今日问事全部 503,而八章命书走 DeepSeek 一切正常——没人发现,
直到用户手测。部署脚本的验证只覆盖排盘(不走 AI)与 /api/health(不碰供应商),
`/api/health/llm` 只读已有调用的指标、不做探测:key 坏了要等第一个真实请求
才暴露。本命令把「发版时每一家文本 AI 都真的能调通」变成上线前的硬门槛。

做什么:对配置里的每一路文本 AI(默认路由 AI_PROVIDER + ANTHROPIC_* / OPENAI_*,
以及 AI_ROUTE_1..8 每条)各发一个 max_tokens=8 的最小请求——走生产同一个
client 工厂(create_ai_client),key / 模型 / 端点的拼法与线上一字不差。
同 (provider, 端点, 模型, key) 的路由只探一次。

判定(通过 = 供应商接受了请求,HTTP 2xx):
- 返回文本 → 通过;探针回复被 max_tokens 截断 / 形状不符(truncated / bad_response /
  content_filter)也通过,但必须同时带 2xx 状态码(请求已被接受,只是 8 个 token 的
  回复不完整);没带状态码一律不过——这道门不对「未知」放行
- 401 / 403 → key 无效或未授权(对照本地 backend/.env 同名变量)
- 3xx → 接口地址被重定向,不过(httpx 不跟随重定向,raise_for_status 对非 2xx 一律
  抛错,所以它以 http_error + 状态码到达;base_url 误写 http:// 就是这样)
- 404 / 400 → 模型名或接口地址配错
- 402 / 429 → 限流或余额不足
- 5xx → 供应商侧故障(稍后重跑;确认是供应商故障可 AI_SELFCHECK_SKIP=1 跳过)
- 超时 / 网络不通 → 无法确认,同样不过(宁可多跑一次部署,不带没验证的 key 上线)
- key 未配置 → 不过(启动不拦,但该路调用必 503)

不覆盖:每日运势插画走的 IMAGE_API_*(独立中转与 key,按张计费,发探测请求就是
真花钱;缺配在调用时显式 503)。

何时跑:只在发版步骤里跑(`backend/deploy.sh` 在 up -d 之前、新镜像里),不接进
服务启动(同 app/hash_selfcheck.py,TASK-31 D3);演练模式自动跳过。
退出码:0 全部通过;1 有不通过(或没收集到任何路由——配置异常,同样不上线)。

输出不打印 key 明文,只打印 sha256 前 10 位与长度。
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass, field

from app import config
from app.ai.client import create_ai_client
from app.errors import AIProviderError

PROBE_PROMPT = "回复:好"
PROBE_MAX_TOKENS = 8
PROBE_TIMEOUT_SECONDS = 30.0
# 探针带一个声明了思考强度的模块名:Anthropic 一路的请求体因此与线上合盘 / 命书同形
# (含 output_config.effort),供应商不认这个字段会在部署这一步就 400,而不是上线后全部 503。
PROBE_MODULE = "compatibility_free"
_ANTHROPIC_DEFAULT_BASE_URL = "https://api.anthropic.com"
_OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_SKIP_NOTE = "确认是供应商侧临时故障、必须先上线时,可 AI_SELFCHECK_SKIP=1 跳过本步重跑部署"


@dataclass(frozen=True)
class RouteProbe:
    """一路待探测的文本 AI 路由(默认路由,或一条 AI_ROUTE_N)。"""

    labels: tuple[str, ...]      # 对应的配置名;等价路由(同 key / 模型 / 端点)合并后不止一个
    provider: str                # anthropic | openai
    model: str
    base_url: str | None         # None = 该协议官方端点
    # repr=False:dataclass 默认 repr 会带出 key 明文——本对象的 repr / RouteResult
    # 的 repr 一旦被日志或断言消息打印就是泄漏,从字段上掐掉
    api_key: str | None = field(repr=False)
    key_envs: tuple[str, ...]    # 该路 key 对应的环境变量名(排查提示用)
    modules: tuple[str, ...]     # 该路承载的模块(不通过时告诉运维哪些功能会挂)

    @property
    def identity(self) -> tuple[str, str, str, str | None]:
        # 端点按「实际会打到的地址」比,不按配置原值:anthropic 路由留空(None)与
        # 显式写官方地址是同一个端点(client 里 base_url or 默认值),算同一路
        return (self.provider, self.display_base_url, self.model, self.api_key)

    @property
    def display_base_url(self) -> str:
        if self.base_url:
            return self.base_url
        return (_ANTHROPIC_DEFAULT_BASE_URL if self.provider == "anthropic"
                else _OPENAI_DEFAULT_BASE_URL)

    def key_fingerprint(self) -> str:
        if not self.api_key:
            return "未配置"
        digest = hashlib.sha256(self.api_key.encode()).hexdigest()[:10]
        return f"sha256:{digest}(长度 {len(self.api_key)})"


@dataclass(frozen=True)
class RouteResult:
    probe: RouteProbe
    ok: bool
    verdict: str                 # 一句话结论(带供应商 HTTP 状态)
    hint: str = ""               # 排查提示(不通过时)


def collect_routes() -> list[RouteProbe]:
    """默认路由 + AI_ROUTE_N → 去重后的探测清单。

    默认路由的取值与 main.py `_build_ai_client` 同源(主 env 名);编号路由与
    `_build_ai_router` 同源(AI_ROUTE_N_*)。两路若同 provider / 端点 / 模型 / key,
    探一次即可,标签与影响模块合并(不通过时一次说清波及范围)。端点按实际会打到
    的地址比(见 RouteProbe.identity),合并后沿用先出现那条的配置原值去构造 client。
    """
    provider = config.AI_PROVIDER
    default = RouteProbe(
        labels=("默认路由",),
        provider=provider,
        model=(config.ANTHROPIC_MODEL if provider == "anthropic"
               else config.OPENAI_MODEL),
        base_url=(config.ANTHROPIC_BASE_URL if provider == "anthropic"
                  else config.OPENAI_BASE_URL),
        api_key=(config.ANTHROPIC_API_KEY if provider == "anthropic"
                 else config.OPENAI_API_KEY),
        key_envs=("ANTHROPIC_API_KEY" if provider == "anthropic"
                  else "OPENAI_API_KEY",),
        modules=(("路由表之外的模块(如 compatibility_* / daily_fortune / daily_ask / translate)"
                  if config.AI_ROUTES else "全部模块"),),
    )
    probes: list[RouteProbe] = [default]
    for route in config.AI_ROUTES:
        candidate = RouteProbe(
            labels=(f"AI_ROUTE_{route.index}",),
            provider=route.provider,
            model=route.model,
            # openai 路由的 base_url 缺省回落官方端点(与 _build_ai_router 一致);
            # anthropic 的 None 保持 None(官方端点由 client 拼)
            base_url=((route.base_url or _OPENAI_DEFAULT_BASE_URL)
                      if route.provider == "openai" else route.base_url),
            api_key=route.api_key,
            key_envs=(f"AI_ROUTE_{route.index}_API_KEY",),
            modules=route.modules,
        )
        for i, existing in enumerate(probes):
            if existing.identity == candidate.identity:
                probes[i] = RouteProbe(
                    labels=existing.labels + candidate.labels,
                    provider=existing.provider, model=existing.model,
                    base_url=existing.base_url, api_key=existing.api_key,
                    key_envs=existing.key_envs + candidate.key_envs,
                    modules=existing.modules + candidate.modules,
                )
                break
        else:
            probes.append(candidate)
    return probes


def _build_client(probe: RouteProbe):
    """与线上装配同一个工厂、同一组参数(镜像 main.py 的两处构造)。

    选中那一家的 key / 模型 / 端点与 main.py 逐字相同;没选中的那一家
    create_ai_client 根本不读,这里给占位默认值(main.py 的默认路由传的是
    config.OPENAI_BASE_URL,与占位值可能不同,但没有任何行为差异)。
    """
    return create_ai_client(
        provider=probe.provider,
        anthropic_api_key=(
            probe.api_key if probe.provider == "anthropic" else None),
        anthropic_model=probe.model if probe.provider == "anthropic" else "",
        anthropic_base_url=(
            probe.base_url if probe.provider == "anthropic" else None),
        openai_api_key=probe.api_key if probe.provider == "openai" else None,
        openai_model=probe.model if probe.provider == "openai" else "",
        openai_base_url=((probe.base_url or _OPENAI_DEFAULT_BASE_URL)
                         if probe.provider == "openai"
                         else _OPENAI_DEFAULT_BASE_URL),
    )


# 「请求已被接受、只是 8 个 token 的回复不完整」的分型——状态码必须真的带在错误上
# 且是 2xx 才算通过(两个文本 client 在这些 reason 上都带状态码,且恒为 2xx:非 2xx
# 在它们那里一律走 HTTPStatusError 分支)
_ACCEPTED_REPLY_INCOMPLETE = ("truncated", "bad_response", "content_filter")


def classify(error: Exception | None) -> tuple[bool, str, str]:
    """探针结果 → (是否通过, 一句话结论, 排查提示)。

    通过 = 供应商接受了请求(HTTP 2xx):拿到文本,或请求被接受后只是 8 个 token
    的回复不完整(truncated / bad_response / content_filter)且错误上带着 2xx
    状态码。状态码没带(None)按不过:这道门的方向是「不带没验证过的 key 上线」,
    未知不放行——两个文本 client 在这些 reason 上都带状态码,None 只可能来自没接
    状态码的新 raise 点或替身,那正是该被看见的情况。3xx 单独给人话提示:httpx
    不跟随重定向,raise_for_status 对非 2xx 一律抛错,所以重定向以 http_error +
    状态码到达这里。其余一律不过——含「无法确认」(超时 / 网络不通)。
    """
    if error is None:
        return True, "HTTP 2xx(返回文本)", ""
    if not isinstance(error, AIProviderError):
        return False, f"未预期异常({type(error).__name__}: {error})", (
            "结论行带异常文本(自检不另打日志):把这一行连同该路配置发给开发,"
            "并对照本地 backend/.env 的同名变量")
    reason, status = error.reason, error.provider_status
    # 结论只报真实拿到的状态码;没带就只写 reason,不替它编一个
    # (仓库里有只带 reason 的 raise 点,如 daily_ask 的「明日再来」)
    seen = f"HTTP {status}" if status is not None else reason
    if reason == "no_api_key":
        return False, "key 未配置", (
            "对照 production.env.example 补上对应的 *_API_KEY(启动不拦,但该路调用必 503)")
    if status is not None and 300 <= status < 400:
        return False, f"{seen}:接口地址被重定向(httpx 不跟随),不是 2xx", (
            "核对对应的 *_BASE_URL(如误写 http://、路径多一段或少一段);"
            "对照本地 backend/.env 的同名变量")
    if (reason in _ACCEPTED_REPLY_INCOMPLETE
            and status is not None and 200 <= status < 300):
        return True, f"HTTP {status}({reason}:探针回复不完整属预期)", ""
    if status in (401, 403) or reason == "auth":
        return False, f"{seen}:key 无效或未授权", (
            "对照本地 backend/.env 的同名变量,把有效 key 同步到服务器 .env;"
            ".env 是文件挂载,改完必须 docker compose up -d --force-recreate 才生效")
    if status in (400, 404):
        return False, f"{seen}:模型名或接口地址配错", (
            "核对对应的 *_MODEL / *_BASE_URL;两者都对的话,可能是该模型不接受探针的"
            " max_tokens=8(查供应商文档),确认后可 AI_SELFCHECK_SKIP=1")
    if status in (402, 429) or reason == "rate_limit":
        return False, f"{seen}:限流或余额不足", (
            "到供应商控制台看余额与限流;余额不足须充值或换 key")
    if status is not None and status >= 500:
        return False, f"{seen}:供应商侧故障", f"稍后重跑部署;{_SKIP_NOTE}"
    if reason == "timeout":
        return False, "超时,无法确认", (
            f"多半是供应商响应慢或临时故障(也可能出网受限);稍后重跑部署;{_SKIP_NOTE}")
    if reason == "network":
        return False, "网络不通,无法确认", (
            "查服务器出网(防火墙 / DNS / 代理),并核对对应的 *_BASE_URL(域名写错的"
            "表现就是网络不通);出网没修好之前上线也是 503,先修再重跑部署")
    detail = f"{reason},HTTP {status}" if status is not None else reason
    return False, f"未归类失败({detail}:{error})", (
        "把这一行(reason 与状态码)连同该路配置发给开发排查")


def _redact(text: str, secrets: list[str]) -> str:
    """输出前把 key 明文替换掉(异常文本理论上不含 key,这里兜底)。"""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "<已隐去>")
    return text


async def probe_route(probe: RouteProbe) -> RouteResult:
    """对一路发最小请求并判定。任何异常都落成一条带人话的结果,不静默吞、不向外抛
    (是否通过由 classify 判:截断等「请求已被接受」的情况算通过,其余不过)。"""
    error: Exception | None = None
    try:
        await _build_client(probe).interpret(
            PROBE_PROMPT, max_tokens=PROBE_MAX_TOKENS,
            timeout=PROBE_TIMEOUT_SECONDS, module=PROBE_MODULE)
    except Exception as e:  # noqa: BLE001 — 有意全捕:自检的职责是把任何异常变成一条带人话的
    # 结果(该不过的不过 → 非零退出),而不是让它带崩整轮探测;没有任何路径把它变成「通过」
        error = e
    ok, verdict, hint = classify(error)
    if not ok and hint:
        # 点名这一路 key 对应的环境变量:排查提示要能直接照着去对(哪把 key、在哪个变量里)
        hint = f"[{' / '.join(probe.key_envs)}] {hint}"
    return RouteResult(probe=probe, ok=ok, verdict=verdict, hint=hint)


async def run_probes(probes: list[RouteProbe]) -> list[RouteResult]:
    """并发探测(总耗时 ≈ 最慢一路);结果顺序与入参一致。"""
    return list(await asyncio.gather(*(probe_route(p) for p in probes)))


def main() -> int:
    probes = collect_routes()
    if not probes:
        # 今天不可达(默认路由恒在);但门不许「0/0 路通过」+ 退出码 0 这种空转放行
        print("AI 路由鉴权自检:没有收集到任何文本 AI 路由(配置异常),不要上线。")
        return 1
    secrets = [p.api_key for p in probes if p.api_key]
    # 先报再探:每路最长等 30s,这段时间运维得看得到「在探几路」,而不是只有步骤标题
    print(f"AI 路由鉴权自检:{len(probes)} 路待探"
          f"(每路 max_tokens={PROBE_MAX_TOKENS},超时 {PROBE_TIMEOUT_SECONDS:.0f}s)")
    results = asyncio.run(run_probes(probes))
    failed = [r for r in results if not r.ok]
    for r in results:
        mark = "通过" if r.ok else "不通过"
        # 打印出去的每一行都过 _redact,不只结论与提示:模型名 / 端点来自 .env,
        # 理论上也可能夹带 key(如把 key 写进 URL 的中转写法)
        print(_redact(
            f"[{mark}] {' + '.join(r.probe.labels)} · {r.probe.provider} "
            f"{r.probe.model} @ {r.probe.display_base_url} · "
            f"key {r.probe.key_fingerprint()} → {r.verdict}", secrets))
        if not r.ok:
            print(_redact(f"         影响模块:{', '.join(r.probe.modules) or '—'}",
                          secrets))
            if r.hint:
                print(_redact(f"         排查:{r.hint}", secrets))
    if not failed:
        print(f"结果:{len(results)}/{len(results)} 路通过")
        return 0
    print(f"结果:{len(results) - len(failed)}/{len(results)} 路通过,不要上线。"
          "最常见的原因是服务器 .env 的 key 没跟上本地(2026-12-19 事故:本地换了新 "
          "z.ai key,部署时没同步,线上 401 三天没人发现)。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
