"""app/ai_selfcheck.py(部署时 AI 路由鉴权自检,2026-12-20)的单元测试。

不发真实请求:`create_ai_client` 换成按 provider 返回假 client 的工厂(返回文本 /
按脚本抛 AIProviderError / 抛别的异常 / 构造即抛),config 的路由相关常量逐项
monkeypatch(不依赖本机 .env)。锁:路由收集与去重(四个维度缺一不可)/ 判定表
(3xx 不过、「回复不完整」必须带 2xx 状态码才通过、没状态码不编也不放行)/ 探针参数 / 退出码 / 输出不泄漏
key 明文(异常文本与 base_url 里混进 key 也替换、repr 不带 key)/ 不通过时点名
影响模块与排查提示 / 一路崩不遮住另一路 / provider_status 不进 API 响应体 /
deploy.sh 把 AI_SELFCHECK_SKIP 传到服务器段且调用形态与 hash 自检一致。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import pathlib

import pytest

from app import ai_selfcheck, config
from app.config import AIRouteConfig
from app.errors import AIProviderError

_OUTSIDE_ROUTE_TABLE = "路由表之外的模块(如 compatibility_* / daily_fortune / daily_ask / translate)"


class _FakeClient:
    """替身 client:记录调用参数,按脚本返回文本或抛异常。"""

    def __init__(self, outcome):
        self._outcome = outcome
        self.calls: list[tuple] = []
        self.modules: list[str | None] = []

    async def interpret(self, prompt, *, temperature=0.6, max_tokens=None,
                        timeout=None, module=None):
        self.calls.append((prompt, max_tokens, timeout))
        self.modules.append(module)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


@pytest.fixture
def isolated_config(monkeypatch):
    """与进程环境解耦:默认路由走 anthropic,无编号路由。"""
    monkeypatch.setattr(config, "AI_PROVIDER", "anthropic")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "zai-secret-plaintext")
    monkeypatch.setattr(config, "ANTHROPIC_MODEL", "glm-test")
    monkeypatch.setattr(config, "ANTHROPIC_BASE_URL", "https://relay.example/anthropic")
    monkeypatch.setattr(config, "OPENAI_API_KEY", None)
    monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-test")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setattr(config, "AI_ROUTES", [])


@pytest.fixture
def fake_clients(monkeypatch):
    """install(**outcomes_by_provider):按 provider 给假 client;返回 (构造参数记录, 假 client)。"""
    made: dict[str, _FakeClient] = {}
    kwargs_log: list[dict] = []

    def install(**outcomes_by_provider):
        def factory(**kwargs):
            kwargs_log.append(kwargs)
            client = _FakeClient(outcomes_by_provider[kwargs["provider"]])
            made[kwargs["provider"]] = client
            return client
        monkeypatch.setattr(ai_selfcheck, "create_ai_client", factory)
        return kwargs_log, made

    return install


def _route(**changes) -> AIRouteConfig:
    base = dict(index=1, modules=("m0_structure", "m1_talent"), provider="openai",
                model="ds-test", base_url="https://ds.example/v1", api_key="ds-secret")
    base.update(changes)
    return AIRouteConfig(**base)


def _err(reason: str, status: int | None = None) -> AIProviderError:
    return AIProviderError(f"upstream said {status}", reason=reason, provider_status=status)


# ===== 路由收集 =====


def test_collect_routes_default_route_only(isolated_config):
    probes = ai_selfcheck.collect_routes()
    assert len(probes) == 1
    probe = probes[0]
    assert probe.labels == ("默认路由",)
    assert (probe.provider, probe.model, probe.base_url, probe.api_key) == (
        "anthropic", "glm-test", "https://relay.example/anthropic", "zai-secret-plaintext")
    assert probe.key_envs == ("ANTHROPIC_API_KEY",)
    assert probe.modules == ("全部模块",)  # 无编号路由 → 默认路由承载一切


def test_collect_routes_default_openai_uses_openai_env(isolated_config, monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "openai")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "oa-secret")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", "https://oa.example/v1")
    probe = ai_selfcheck.collect_routes()[0]
    assert (probe.provider, probe.model, probe.base_url, probe.api_key) == (
        "openai", "gpt-test", "https://oa.example/v1", "oa-secret")
    assert probe.key_envs == ("OPENAI_API_KEY",)


def test_collect_routes_adds_each_numbered_route_and_names_default_modules(
        isolated_config, monkeypatch):
    monkeypatch.setattr(config, "AI_ROUTES", [_route(), _route(index=2, model="ds-2", api_key="k2")])
    probes = ai_selfcheck.collect_routes()
    assert [p.labels for p in probes] == [("默认路由",), ("AI_ROUTE_1",), ("AI_ROUTE_2",)]
    assert probes[1].key_envs == ("AI_ROUTE_1_API_KEY",)
    assert probes[1].modules == ("m0_structure", "m1_talent")
    assert probes[0].modules == (_OUTSIDE_ROUTE_TABLE,)


def test_collect_routes_merges_equivalent_routes(isolated_config, monkeypatch):
    """编号路由与默认路由同 provider / 端点 / 模型 / key → 只探一次,标签、影响模块、
    变量名合并(不通过时一次说清波及范围)。"""
    same_as_default = _route(
        provider="anthropic", model="glm-test",
        base_url="https://relay.example/anthropic",
        api_key="zai-secret-plaintext", modules=("daily_fortune",))
    monkeypatch.setattr(config, "AI_ROUTES", [same_as_default, _route(index=2)])
    probes = ai_selfcheck.collect_routes()
    assert len(probes) == 2
    merged = probes[0]
    assert merged.labels == ("默认路由", "AI_ROUTE_1")
    assert merged.key_envs == ("ANTHROPIC_API_KEY", "AI_ROUTE_1_API_KEY")
    assert merged.modules == (_OUTSIDE_ROUTE_TABLE, "daily_fortune")


@pytest.mark.parametrize("changes", [
    dict(base_url="https://other.example/v1"),   # 同 key / 模型、不同端点:是两路
    dict(model="ds-other"),                      # 同 key / 端点、不同模型:是两路
    dict(api_key="ds-other-secret"),             # 同端点 / 模型、不同 key:是两路(一把好一把坏很常见)
])
def test_collect_routes_does_not_merge_routes_differing_in_one_dimension(
        isolated_config, monkeypatch, changes):
    """identity 的四个维度缺一不可:任何一维不同,线上就是两个独立的 client,必须各探
    一次——合并了,坏的那一路会跟着好的那一路蒙混过关。"""
    monkeypatch.setattr(config, "AI_ROUTES", [_route(), _route(index=2, **changes)])

    probes = ai_selfcheck.collect_routes()

    assert [p.labels for p in probes] == [("默认路由",), ("AI_ROUTE_1",), ("AI_ROUTE_2",)]
    assert probes[1].identity != probes[2].identity


def test_collect_routes_numbered_openai_route_falls_back_to_official_endpoint(
        isolated_config, monkeypatch):
    """openai 路由不填 base_url → 回落官方端点(与 main._build_ai_router 一致)。"""
    monkeypatch.setattr(config, "AI_ROUTES", [_route(base_url=None)])
    probe = ai_selfcheck.collect_routes()[1]
    assert probe.base_url == "https://api.openai.com/v1"
    assert probe.display_base_url == "https://api.openai.com/v1"


def test_collect_routes_anthropic_route_without_base_url_keeps_official_default(
        isolated_config, monkeypatch):
    monkeypatch.setattr(config, "AI_ROUTES", [_route(
        provider="anthropic", base_url=None, api_key="official-key")])
    probe = ai_selfcheck.collect_routes()[1]
    assert probe.base_url is None
    assert probe.display_base_url == "https://api.anthropic.com"


def test_collect_routes_merges_official_default_with_explicit_official_url(
        isolated_config, monkeypatch):
    """anthropic 路由端点留空(官方默认)与显式写官方地址,实际打的是同一个端点:算同一路,
    只探一次——identity 按「实际端点」比,不按配置原值。合并后沿用先出现那条的原值
    (None)去构造 client,请求 URL 不变。"""
    monkeypatch.setattr(config, "ANTHROPIC_BASE_URL", None)
    monkeypatch.setattr(config, "AI_ROUTES", [_route(
        provider="anthropic", base_url="https://api.anthropic.com",
        model="glm-test", api_key="zai-secret-plaintext")])

    probes = ai_selfcheck.collect_routes()

    assert [p.labels for p in probes] == [("默认路由", "AI_ROUTE_1")]
    assert probes[0].base_url is None


# ===== 判定表 =====


@pytest.mark.parametrize("error,ok,verdict_contains", [
    (None, True, "返回文本"),
    # 「回复不完整」三个分型:带 2xx 状态码才通过,结论里报真实状态码
    (_err("truncated", 200), True, "HTTP 200(truncated"),
    (_err("truncated", 299), True, "HTTP 299(truncated"),
    (_err("bad_response", 200), True, "HTTP 200(bad_response"),
    (_err("content_filter", 201), True, "HTTP 201(content_filter"),
    # 同样三个分型没带状态码:不放行(门不对「未知」放行)
    (_err("truncated"), False, "未归类失败"),
    (_err("bad_response"), False, "未归类失败"),
    (_err("content_filter"), False, "未归类失败"),
    # 3xx 不是「请求已被接受」:真实 httpx 下重定向以 http_error + 状态码到达
    # (raise_for_status 对非 2xx 一律抛错);配「回复不完整」分型这种自相矛盾的组合也不过
    (_err("http_error", 301), False, "HTTP 301:接口地址被重定向"),
    (_err("http_error", 302), False, "HTTP 302:接口地址被重定向"),
    (_err("bad_response", 301), False, "重定向"),
    (_err("auth", 401), False, "401"),
    (_err("http_error", 403), False, "key 无效或未授权"),
    (_err("no_api_key"), False, "key 未配置"),
    (_err("http_error", 404), False, "模型名或接口地址配错"),
    (_err("http_error", 400), False, "模型名或接口地址配错"),
    (_err("rate_limit", 429), False, "限流或余额不足"),
    (_err("http_error", 402), False, "限流或余额不足"),
    (_err("http_error", 503), False, "供应商侧故障"),
    (_err("timeout"), False, "无法确认"),
    (_err("network"), False, "无法确认"),
    (_err("http_error", 405), False, "未归类失败"),
    (_err("http_error"), False, "未归类失败"),   # 只带 reason、没拿到状态码:同样不过
    (ValueError("boom"), False, "未预期异常"),
])
def test_classify_table(error, ok, verdict_contains):
    passed, verdict, _hint = ai_selfcheck.classify(error)
    assert passed is ok
    assert verdict_contains in verdict


@pytest.mark.parametrize("error", [
    _err("truncated", 301), _err("content_filter", 302), _err("bad_response", 500),
    _err("bad_response", 401), _err("truncated", 429),
    _err("http_error", 200), _err("auth", 200), _err("timeout", 200), _err("no_api_key", 200),
])
def test_classify_never_passes_on_a_status_code_alone(error):
    """通过 = reason 属于「回复不完整」且状态码是 2xx,两条缺一不可:
    3xx / 4xx / 5xx 配这些 reason 不过;2xx 配 HTTP 层 / 超时 / 缺 key 这类自相矛盾的
    reason 也不过。"""
    passed, _verdict, _hint = ai_selfcheck.classify(error)
    assert passed is False


def test_classify_pass_set_is_exactly_the_predicate():
    """穷举全部 reason × 状态码:当且仅当「reason 属于回复不完整 且 状态码是 2xx」才通过
    (拿到文本的 None 情况另见上表)。这条锁的是 gate 的核心性质本身,不依赖 classify
    的分支顺序——以后加 reason / 改分支,任何把别的组合放行或把这个组合拦下的改动都会红。"""
    reasons = ["no_api_key", "timeout", "rate_limit", "auth", "http_error", "network",
               "bad_response", "truncated", "content_filter", "unexpected", "unknown",
               "a_reason_added_in_the_future"]
    for reason in reasons:
        for status in [None, *range(100, 600), 999]:
            passed, verdict, hint = ai_selfcheck.classify(
                AIProviderError("m", reason=reason, provider_status=status))
            expected = (reason in ("truncated", "bad_response", "content_filter")
                        and status is not None and 200 <= status < 300)
            assert passed is expected, (reason, status, verdict)
            assert (hint == "") is expected  # 通过不带排查提示;不通过必带一句人话
            if not expected:
                assert verdict  # 不通过必有一句结论


def test_classify_does_not_invent_a_status_code():
    """没拿到供应商状态码(只带 reason 的 raise 点,如 daily_ask 的「明日再来」):
    结论只写 reason,不替它编一个 HTTP 401 / 429。"""
    for error in (_err("auth"), _err("rate_limit")):
        _ok, verdict, _hint = ai_selfcheck.classify(error)
        assert "HTTP" not in verdict and error.reason in verdict


def test_classify_hints_point_at_the_actual_follow_up():
    # .env 是文件挂载,改完不重建不生效(2026-12-19 事故同款坑)
    _ok, _verdict, hint = ai_selfcheck.classify(_err("auth", 401))
    assert "force-recreate" in hint
    # 超时多半是供应商慢 / 临时故障 → 可以显式跳过;网络不通是服务器出网 / 域名配错,
    # 跳过了上线也是 503 → 不给跳过提示,只让先修(与 deploy.sh 头部「仅限供应商侧临时故障」对齐)
    _ok, _verdict, hint = ai_selfcheck.classify(_err("timeout"))
    assert "AI_SELFCHECK_SKIP=1" in hint
    _ok, verdict, hint = ai_selfcheck.classify(_err("network"))
    assert "AI_SELFCHECK_SKIP=1" not in hint and "*_BASE_URL" in hint
    _ok, _verdict, hint = ai_selfcheck.classify(_err("http_error", 429))
    assert "余额" in hint
    _ok, _verdict, hint = ai_selfcheck.classify(ValueError("boom"))
    assert "上方日志" not in hint  # 自检不打日志,别把人引向不存在的东西


# ===== 探针 =====


def test_probe_route_sends_the_minimal_request_with_route_credentials(
        isolated_config, fake_clients):
    kwargs_log, made = fake_clients(anthropic="好")
    probe = ai_selfcheck.collect_routes()[0]

    result = asyncio.run(ai_selfcheck.probe_route(probe))

    assert result.ok and result.verdict == "HTTP 2xx(返回文本)"
    assert made["anthropic"].calls == [
        (ai_selfcheck.PROBE_PROMPT, ai_selfcheck.PROBE_MAX_TOKENS,
         ai_selfcheck.PROBE_TIMEOUT_SECONDS)]
    assert ai_selfcheck.PROBE_MAX_TOKENS <= 16  # 探针就是探针,别烧 token
    # 探针带声明了思考强度的模块名:供应商不认 output_config.effort 要在部署时就暴露
    assert made["anthropic"].modules == [ai_selfcheck.PROBE_MODULE]
    assert ai_selfcheck.config.resolve_effort(ai_selfcheck.PROBE_MODULE) is not None
    assert kwargs_log == [dict(
        provider="anthropic", anthropic_api_key="zai-secret-plaintext",
        anthropic_model="glm-test", anthropic_base_url="https://relay.example/anthropic",
        openai_api_key=None, openai_model="", openai_base_url="https://api.openai.com/v1")]


def test_probe_route_builds_numbered_openai_client_like_production(
        isolated_config, fake_clients, monkeypatch):
    """构造参数镜像 main._build_ai_router:anthropic 侧全空、openai 侧带路由的 key / 模型 /
    端点(缺省回落官方)。"""
    kwargs_log, _made = fake_clients(anthropic="好", openai="好")
    monkeypatch.setattr(config, "AI_ROUTES", [_route(base_url=None)])
    probes = ai_selfcheck.collect_routes()

    assert asyncio.run(ai_selfcheck.probe_route(probes[1])).ok
    assert kwargs_log[-1] == dict(
        provider="openai", anthropic_api_key=None, anthropic_model="",
        anthropic_base_url=None, openai_api_key="ds-secret", openai_model="ds-test",
        openai_base_url="https://api.openai.com/v1")


# create_ai_client 只读「选中那一家」的参数:对账只比这几项
_SELECTED_ARGS = {
    "anthropic": ("provider", "anthropic_api_key", "anthropic_model", "anthropic_base_url"),
    "openai": ("provider", "openai_api_key", "openai_model", "openai_base_url"),
}


@pytest.mark.parametrize("default_provider", ["anthropic", "openai"])
def test_probe_clients_mirror_the_production_builders(
        isolated_config, monkeypatch, default_provider):
    """自检的 client 构造参数必须与生产装配逐字相同——直接拿 main._build_ai_client /
    _build_ai_router 的实参对账,而不是手写期望值:main.py 改了拼法而自检没跟(或反过来),
    这里立刻红。上面两个用例锁的是自检这一侧的字面值,这个用例锁的是两侧不漂移。"""
    from app import main as main_module

    monkeypatch.setattr(config, "AI_PROVIDER", default_provider)
    if default_provider == "openai":  # 默认路由走 openai 自定义端点:两侧都该用 config 的值
        monkeypatch.setattr(config, "OPENAI_API_KEY", "oa-secret")
        monkeypatch.setattr(config, "OPENAI_BASE_URL", "https://oa.example/v1")
    monkeypatch.setattr(config, "AI_ROUTES", [
        # openai 不填端点:缺省回落值在两侧都要对得上(生产写的是字面量,自检也是)
        _route(modules=("m0_structure",), base_url=None),
        _route(index=2, modules=("m1_talent",), model="ds-2", api_key="k2"),  # openai + 自定义端点
        _route(index=3, modules=("m2_high_low",), provider="anthropic", model="glm-test",
               base_url=None, api_key="official-key"),  # anthropic + 官方端点
    ])
    # main.py 把 config 的常量 from-import 成了自己的模块级名字:两边都要 patch
    for name in ("AI_PROVIDER", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ANTHROPIC_BASE_URL",
                 "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL", "AI_ROUTES"):
        monkeypatch.setattr(main_module, name, getattr(config, name))

    def recorder(sink: list[dict]):
        def factory(**kwargs):
            sink.append(kwargs)
            return object()  # 只对账参数,不调 interpret;Metered / Router 只存引用
        return factory

    production_kwargs: list[dict] = []
    selfcheck_kwargs: list[dict] = []
    monkeypatch.setattr(main_module, "create_ai_client", recorder(production_kwargs))
    main_module._build_ai_client()
    main_module._build_ai_router(object(), object())
    monkeypatch.setattr(ai_selfcheck, "create_ai_client", recorder(selfcheck_kwargs))
    for probe in ai_selfcheck.collect_routes():
        ai_selfcheck._build_client(probe)

    def selected(kwargs: dict) -> tuple:
        return tuple(kwargs[name] for name in _SELECTED_ARGS[kwargs["provider"]])

    # 生产侧按模块各建一个 client(同一编号路由下几个模块就几次调用),自检侧等价路由
    # 合并后只建一个:按「选中那家的参数」集合比,两边必须恰好相等
    assert set(map(selected, selfcheck_kwargs)) == set(map(selected, production_kwargs))
    assert len(selfcheck_kwargs) == len(set(map(selected, selfcheck_kwargs)))  # 自检内部无重复


def test_probe_route_treats_truncation_as_accepted(isolated_config, fake_clients):
    """截断发生在 HTTP 200 之后(真 client 在这类报错上带状态码):请求已被接受,通过。"""
    fake_clients(anthropic=AIProviderError("cut", reason="truncated", provider_status=200))
    result = asyncio.run(ai_selfcheck.probe_route(ai_selfcheck.collect_routes()[0]))
    assert result.ok and "HTTP 200(truncated" in result.verdict


def test_probe_route_does_not_pass_on_a_reason_without_status(isolated_config, fake_clients):
    """没带状态码的 truncated / bad_response:放行就是对「未知」放行——落成不通过,
    由退出码拦住部署(两个文本 client 不会这么抛,这里锁的是 gate 的方向)。"""
    fake_clients(anthropic=AIProviderError("cut", reason="truncated"))
    result = asyncio.run(ai_selfcheck.probe_route(ai_selfcheck.collect_routes()[0]))
    assert not result.ok and "未归类失败(truncated:" in result.verdict


def test_probe_route_unexpected_exception_is_a_failure_not_a_crash(isolated_config, fake_clients):
    """不吞:非 AIProviderError 的异常也落成「不通过」并带上异常文本,由退出码拦住部署。"""
    fake_clients(anthropic=ValueError("boom in client"))
    result = asyncio.run(ai_selfcheck.probe_route(ai_selfcheck.collect_routes()[0]))
    assert not result.ok
    assert "未预期异常" in result.verdict and "boom in client" in result.verdict


def test_probe_route_factory_exception_is_a_failure(isolated_config, monkeypatch):
    """构造 client 阶段抛的异常(create_ai_client 的 ValueError 等)发生在 try 里面:
    落成「不通过 + 异常文本」,不让 gather 把它直接抛出去带崩整轮自检。"""
    def factory(**kwargs):
        raise ValueError("model must not be blank")

    monkeypatch.setattr(ai_selfcheck, "create_ai_client", factory)

    result = asyncio.run(ai_selfcheck.probe_route(ai_selfcheck.collect_routes()[0]))

    assert not result.ok
    assert "未预期异常(ValueError: model must not be blank)" in result.verdict


def test_probe_route_missing_key_fails_without_a_request(isolated_config, monkeypatch):
    """走真 client(不装替身):没 key 时零网络往返即 no_api_key → 不通过,提示点名变量。"""
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", None)

    result = asyncio.run(ai_selfcheck.probe_route(ai_selfcheck.collect_routes()[0]))

    assert not result.ok and result.verdict == "key 未配置"
    assert "[ANTHROPIC_API_KEY]" in result.hint


def test_probe_and_result_repr_never_contain_the_key(isolated_config):
    """dataclass 默认 repr 会带出 key 明文:RouteProbe.api_key 标了 repr=False,
    RouteResult(含 probe)的 repr 也就跟着干净——被日志 / 断言消息打印也不泄漏。"""
    probe = ai_selfcheck.collect_routes()[0]
    assert probe.api_key == "zai-secret-plaintext"
    assert "zai-secret-plaintext" not in repr(probe)
    assert "zai-secret-plaintext" not in repr(
        ai_selfcheck.RouteResult(probe=probe, ok=True, verdict="x"))


# ===== main:退出码 / 输出 =====


def test_main_exits_zero_when_every_route_passes(isolated_config, fake_clients, monkeypatch, capsys):
    fake_clients(anthropic="好", openai="好")
    monkeypatch.setattr(config, "AI_ROUTES", [_route()])

    code = ai_selfcheck.main()

    out = capsys.readouterr().out
    assert code == 0
    assert "2/2 路通过" in out
    assert out.count("[通过]") == 2 and "[不通过]" not in out


def test_main_announces_the_probe_count_before_probing(isolated_config, monkeypatch, capsys):
    """先报再探:每路最长等 30s,探测期间运维要看得到「在探几路」,而不是只有步骤标题。"""
    seen: dict[str, str] = {}

    class _PeekingClient(_FakeClient):
        async def interpret(self, prompt, **kwargs):
            seen["out"] = capsys.readouterr().out  # 第一个请求发出之前屏幕上已有的内容
            return "好"

    monkeypatch.setattr(ai_selfcheck, "create_ai_client",
                        lambda **kwargs: _PeekingClient("好"))

    assert ai_selfcheck.main() == 0

    assert "1 路待探" in seen["out"]


def test_main_exits_one_and_names_affected_modules_on_auth_failure(
        isolated_config, fake_clients, monkeypatch, capsys):
    fake_clients(anthropic=_err("auth", 401), openai="好")
    monkeypatch.setattr(config, "AI_ROUTES", [_route(modules=("m0_structure", "m1_talent"))])

    code = ai_selfcheck.main()

    out = capsys.readouterr().out
    assert code == 1
    assert "1/2 路通过,不要上线" in out
    assert "默认路由" in out and "HTTP 401:key 无效或未授权" in out
    assert "ANTHROPIC_API_KEY" in out  # 排查提示点名要去对的变量
    assert _OUTSIDE_ROUTE_TABLE in out  # 这一路挂了会影响哪些功能
    assert "AI_ROUTE_1" in out and "[通过]" in out  # 另一路照常通过,结果逐路可见


def test_main_output_never_prints_key_plaintext(isolated_config, fake_clients, monkeypatch, capsys):
    fake_clients(anthropic=_err("http_error", 500), openai="好")
    monkeypatch.setattr(config, "AI_ROUTES", [_route()])

    ai_selfcheck.main()

    out = capsys.readouterr().out
    assert "zai-secret-plaintext" not in out
    assert "ds-secret" not in out
    # 指纹可用来核对「服务器上到底是哪把 key」
    assert hashlib.sha256(b"zai-secret-plaintext").hexdigest()[:10] in out


def test_key_fingerprint_for_missing_key(isolated_config, monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", None)
    assert ai_selfcheck.collect_routes()[0].key_fingerprint() == "未配置"


def test_main_refuses_to_pass_when_no_route_was_collected(isolated_config, monkeypatch, capsys):
    """零路由(今天不可达:默认路由恒在)不许「0/0 路通过」+ 退出码 0 地空转放行。"""
    monkeypatch.setattr(ai_selfcheck, "collect_routes", list)

    code = ai_selfcheck.main()

    assert code == 1
    assert "没有收集到任何文本 AI 路由" in capsys.readouterr().out


def test_main_one_route_crashing_does_not_hide_the_others(
        isolated_config, fake_clients, monkeypatch, capsys):
    """并发探测里某一路抛未预期异常:另一路的结果照常逐行输出,退出码仍是 1。"""
    fake_clients(anthropic="好", openai=ValueError("boom in openai client"))
    monkeypatch.setattr(config, "AI_ROUTES", [_route()])

    code = ai_selfcheck.main()

    out = capsys.readouterr().out
    assert code == 1
    assert "[通过] 默认路由" in out and "HTTP 2xx(返回文本)" in out
    assert "[不通过] AI_ROUTE_1" in out and "boom in openai client" in out
    assert "1/2 路通过,不要上线" in out


def test_output_redacts_key_plaintext_wherever_it_shows_up(
        isolated_config, fake_clients, monkeypatch, capsys):
    """_redact 要盖住打印出去的每一行:异常文本里混进 key(替身 client / 未来某个
    raise 点),或 key 被写进了 base_url——输出里都只能是 <已隐去>;异常文本本身
    照常带出(不吞),只是 key 不见。"""
    key = config.ANTHROPIC_API_KEY
    fake_clients(anthropic=ValueError(f"client exploded, key={key}"), openai="好")
    monkeypatch.setattr(config, "AI_ROUTES", [
        _route(base_url=f"https://relay.example/v1?key={key}")])

    code = ai_selfcheck.main()

    out = capsys.readouterr().out
    assert code == 1
    assert key not in out
    assert "未预期异常(ValueError: client exploded, key=<已隐去>)" in out
    assert f"https://relay.example/v1?key=<已隐去>" in out


async def test_provider_status_stays_out_of_the_api_error_body():
    """provider_status 是对内诊断信息:AIProviderError 经 bazi_error_handler 变成 503 时,
    响应负载仍只有 code / message / request_id / content_hash 四个键。"""
    from starlette.requests import Request

    from app.main import bazi_error_handler

    request = Request({"type": "http", "method": "POST", "path": "/api/interpret",
                       "query_string": b"", "headers": [], "client": ("1.2.3.4", 50000)})
    error = AIProviderError("Anthropic API key 无效或未授权(HTTP 401)",
                            reason="auth", provider_status=401)

    response = await bazi_error_handler(request, error)

    assert response.status_code == 503
    assert set(json.loads(response.body)["error"]) == {
        "code", "message", "request_id", "content_hash"}


# ===== deploy.sh:跳过开关要真的到得了服务器段 =====


def _deploy_script() -> tuple[str, str]:
    """返回 (整个脚本, 服务器段正文)。"""
    script = (pathlib.Path(__file__).resolve().parents[1] / "deploy.sh").read_text(
        encoding="utf-8")
    # 按整行切:演练模式那段 sed 命令串里也出现了同样的标记文字
    remote = script.split("\n# ===== 服务器段 开始\n", 1)[1].split(
        "\n# ===== 服务器段 结束\n", 1)[0]
    return script, remote


def test_deploy_script_passes_the_skip_flag_to_the_remote_segment():
    """AI_SELFCHECK_SKIP 是本机环境变量,ssh 不转发环境:脚本必须把它显式拼进服务器段
    命令串,远端才读得到——否则文档写的「显式跳过」在真实发版里永远不生效
    (2026-12-20 双 review 发现)。"""
    script, remote = _deploy_script()

    # 本机只认字面量 1,归一成 0 / 1(值只会是 0 或 1,拼进单引号不会劈裂命令串)
    assert ('if [[ "${AI_SELFCHECK_SKIP:-}" == 1 ]]; then AI_SELFCHECK_SKIP=1; '
            'else AI_SELFCHECK_SKIP=0; fi') in script
    # 显式拼进 ssh 命令串(远端 shell 的环境是全新的)
    ssh_line = next(line for line in script.splitlines() if line.startswith('if ssh "$HOST"'))
    assert "AI_SELFCHECK_SKIP='$AI_SELFCHECK_SKIP'" in ssh_line
    # 远端只认字面量 1(0 / 空 / true 不跳过);演练分支在前,两个跳过分支都留提示
    rehearsal_at = remote.index(
        'if [[ "${REHEARSAL:-0}" == 1 ]]; then\n'
        '  echo "演练模式:.env 无真实 key,跳过 AI 路由鉴权自检')
    skip_at = remote.index(
        'elif [[ "${AI_SELFCHECK_SKIP:-0}" == 1 ]]; then\n'
        '  echo "提示:AI_SELFCHECK_SKIP=1')
    assert rehearsal_at < skip_at


def test_deploy_script_runs_the_ai_selfcheck_like_the_hash_selfcheck():
    """调用形态与上一步 hash 自检逐字同款(--no-deps -T;bash -c 里 set -euo pipefail +
    source .env),失败即 die,且排在 hash 自检之后、up -d 之前。"""
    script, remote = _deploy_script()
    prefix = ("docker compose run --rm --no-deps -T api \\\n"
              "    bash -c 'set -euo pipefail; set -a; . ./.env; set +a; python -m app.")
    assert script.count(prefix + "hash_selfcheck'") == 1
    assert script.count(prefix + "ai_selfcheck'") == 1
    order = [remote.index(token) for token in (
        "python -m app.hash_selfcheck", "python -m app.ai_selfcheck",
        "docker compose up -d --force-recreate")]
    assert order == sorted(order)
    # 自检命令之后紧跟 die(不通过不上线),中间没有别的分支
    block = remote.split("python -m app.ai_selfcheck'", 1)[1].split("\nfi\n", 1)[0]
    assert 'die "AI 鉴权自检未通过,不上线' in block
    # 取反不能丢:丢了 `!` 自检通过反而 die、不通过反而放行——两道自检都锁
    assert "elif ! docker compose run --rm --no-deps -T api \\\n    bash -c '" in remote
    assert "if ! docker compose run --rm --no-deps -T api \\\n    bash -c '" in remote
    assert remote.count("docker compose run --rm --no-deps -T api") == 4  # 备份 + 容器内预检 + 两道自检
