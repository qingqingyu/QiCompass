"""超时链一致性(2026-12-20):一次 LLM 请求从手机到供应商再回来,途经的每一跳都有自己的
上限,最短的那一环决定用户看到的是成功还是失败。这几处分属 Swift / Caddyfile / shell /
compose / Python,编译器帮不上忙,只能靠测试读出来按大小关系锁住——此前 glm-5.3 下 M3 实测
142.5s 已贴 150s 线;2026-12-20 保留 z.ai thinking 后实测 97–295s,整条链一起从 150 调到 960
(输出上限放到 65536 后,按实测 70–93 token/s 把额度用满最慢约 16 分钟,用户要求按最坏情况留足)。

链路(每一项都须 ≥ 右边):
  Caddy response_header_timeout ≥ iOS timeoutIntervalForResource ≥ iOS timeoutIntervalForRequest
  > 后端 AI_TIMEOUT_SECONDS(供应商生成上限;另加 entitlement 校验 / 缓存写 / 序列化)
  ≥ IMAGE_TIMEOUT_SECONDS(生图走 ImageGenClient 自己的超时,不经 AI_TIMEOUT_SECONDS,但同受
    这条反代 / iOS 链约束)
发版重启:run.sh 优雅停机宽限 ≥ AI_TIMEOUT_SECONDS;compose stop_grace_period > 宽限
(SIGKILL 不能抢在宽限期前)。
建连不在这条链上:两个文本 client 的 connect 超时固定取 AI_CONNECT_TIMEOUT_SECONDS(秒级),不随
生成预算放大——上游不可达是秒级就该失败的故障(形状由 test_anthropic_client / test_openai_client 锁)。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app import config

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
_IOS_CLIENT = REPO / "ios/QiCompass/QiCompass/Networking/APIClient.swift"


def _read(name: str) -> str:
    path = BACKEND / name
    if not path.exists():
        pytest.skip(f"{name} 不在本检出里(backend 单独部署的检出),跳过链路一致性检查")
    return path.read_text(encoding="utf-8")


def _strip_comments(text: str, marker: str) -> str:
    """去掉整行注释(行首允许缩进;行尾注释不在匹配面上,不用管)。

    这几份配置的注释都会复述同一个数字(Caddyfile 头部就写着
    「response_header_timeout 1260s」):不剥注释,正则会先命中注释而不是指令——
    指令被改坏、注释没跟上时测试照样绿(静默假通过)。
    """
    return "\n".join(
        line for line in text.splitlines()
        if not line.lstrip().startswith(marker)
    )


def _search_int(text: str, pattern: str, what: str) -> int:
    """取指令行里的整数:找不到显式失败;同一文件里多处取值不一致也显式失败
    (不取第一个蒙混过去)。"""
    values = [int(m.group(1)) for m in re.finditer(pattern, text)]
    assert values, f"没在配置里找到 {what}({pattern!r})——若改了写法请同步本测试"
    assert len(set(values)) == 1, (
        f"{what}在文件里有 {len(values)} 处且取值不一致:{sorted(set(values))}"
        "——只应有一处生效值")
    return values[0]


def ios_timeouts_in(text: str) -> tuple[int, int]:
    code = _strip_comments(text, "//")
    return (
        _search_int(code, r"timeoutIntervalForRequest\s*=\s*(\d+)", "iOS 请求超时"),
        _search_int(code, r"timeoutIntervalForResource\s*=\s*(\d+)", "iOS 资源超时"),
    )


def caddy_header_timeout_in(text: str) -> int:
    return _search_int(_strip_comments(text, "#"), r"response_header_timeout\s+(\d+)s",
                       "Caddy 上游响应超时")


def graceful_shutdown_default_in(text: str) -> int:
    return _search_int(_strip_comments(text, "#"), r"UVICORN_GRACEFUL_SHUTDOWN_SECONDS:-(\d+)",
                       "run.sh 优雅停机宽限默认值")


def compose_stop_grace_in(text: str) -> int:
    return _search_int(_strip_comments(text, "#"), r"stop_grace_period:\s*(\d+)s",
                       "compose stop_grace_period")


def ios_timeouts() -> tuple[int, int]:
    if not _IOS_CLIENT.exists():
        pytest.skip("iOS 源码不在本检出里,跳过 iOS 侧检查")
    return ios_timeouts_in(_IOS_CLIENT.read_text(encoding="utf-8"))


def caddy_header_timeout() -> int:
    return caddy_header_timeout_in(_read("Caddyfile"))


def graceful_shutdown_default() -> int:
    return graceful_shutdown_default_in(_read("run.sh"))


def compose_stop_grace() -> int:
    return compose_stop_grace_in(_read("docker-compose.yml"))


def test_timeout_chain_is_pinned_to_these_values():
    """把整条链的数字钉在一起:改任何一处都会在这里红,提醒把其余几处一起改
    (iOS 侧改值要发版)。要换数字就同时改这里与各处配置。"""
    assert config.AI_TIMEOUT_SECONDS == 960.0
    assert caddy_header_timeout() == 1260
    assert graceful_shutdown_default() == 980
    assert compose_stop_grace() == 990
    # iOS 源码放最后:缺 ios/ 的检出在 ios_timeouts() 处 skip,前面的后端侧钉值已核过
    assert ios_timeouts() == (1020, 1140)


def test_ios_request_timeout_leaves_margin_over_backend_ai_timeout():
    """后端 AI 超时之外还有 entitlement 校验 / 缓存写 / 序列化;手机端若卡得一样紧,
    生成贴线时会在边界先断——把一次后端已成功的生成变成客户端失败(次数已扣)。"""
    request_timeout, _resource_timeout = ios_timeouts()
    assert request_timeout >= config.AI_TIMEOUT_SECONDS + 30


def test_ios_resource_timeout_covers_request_timeout():
    request_timeout, resource_timeout = ios_timeouts()
    assert resource_timeout >= request_timeout


def test_caddy_header_timeout_covers_ios_resource_timeout():
    """反代等后端响应头的上限须不小于手机端整次请求的上限,否则长请求在反代先被掐成 502。"""
    _request_timeout, resource_timeout = ios_timeouts()
    assert caddy_header_timeout() >= resource_timeout


def test_image_generation_fits_inside_the_same_chain():
    """生图走 ImageGenClient 自己的 IMAGE_TIMEOUT_SECONDS(不经 AI_TIMEOUT_SECONDS),但它同样要
    装进这条反代 / iOS 链:须在后端 AI 超时之内,且在反代上限之内。"""
    assert config.IMAGE_TIMEOUT_SECONDS <= config.AI_TIMEOUT_SECONDS
    assert config.IMAGE_TIMEOUT_SECONDS < caddy_header_timeout()


def test_connect_timeout_stays_short_regardless_of_generation_budget():
    """生成预算放大到 16 分钟档,建连超时不能跟着放大:上游不可达 / 丢包黑洞要在秒级失败,
    而不是每个请求空等到 AI_TIMEOUT_SECONDS 才报 ConnectTimeout(单值 httpx timeout 的默认行为)。"""
    assert 0 < config.AI_CONNECT_TIMEOUT_SECONDS <= 30
    assert config.AI_CONNECT_TIMEOUT_SECONDS < config.AI_TIMEOUT_SECONDS


def test_graceful_shutdown_lets_in_flight_requests_finish_on_deploy():
    """发版重启:宽限期须覆盖后端 AI 超时(否则用户已扣次数、还在飞的生成被砍断),
    compose 的 stop_grace_period 须更长(SIGKILL 不能抢在宽限期结束前)。"""
    graceful = graceful_shutdown_default()
    assert graceful >= config.AI_TIMEOUT_SECONDS
    assert compose_stop_grace() > graceful


def test_zai_output_cap_is_separate_from_and_above_the_text_budget():
    """z.ai 的 thinking 计入 max_tokens:输出上限须明显高于文本预算(否则合盘 / 每日解读
    大面积截断);文本预算(DeepSeek 与 translate 原文防滥用上限的基准)保持原值。"""
    assert config.AI_MAX_OUTPUT_TOKENS == 16384
    assert config.ANTHROPIC_MAX_OUTPUT_TOKENS >= 4 * config.AI_MAX_OUTPUT_TOKENS


def test_translate_char_limit_follows_text_budget_not_the_thinking_budget():
    """translate 的原文长度防滥用上限按文本预算折算,有意不跟 z.ai 的 65536 走——
    跟它走会把防滥用上限放宽到 zh 档 98,304 / en 档 262,144 字符(都是正文预算下的 4 倍)。"""
    from app.api.interpret.routes import _SOURCE_INTERPRETATION_CHAR_LIMITS

    assert _SOURCE_INTERPRETATION_CHAR_LIMITS["zh"] == int(config.AI_MAX_OUTPUT_TOKENS * 1.5)
    assert _SOURCE_INTERPRETATION_CHAR_LIMITS["en"] == int(config.AI_MAX_OUTPUT_TOKENS * 4)


def test_parsers_read_the_directive_not_the_comment():
    """注释复述同一个数字是常态(Caddyfile 头部就写着「response_header_timeout 1260s」):
    解析必须只认指令行——否则指令被改坏、注释没跟上时测试照样绿(静默假通过)。"""
    caddy = (
        "# - response_header_timeout 1260s:与 config 联动\n"
        "\treverse_proxy api:8000 {\n"
        "\t\t\tresponse_header_timeout 900s\n"
        "\t\t}\n"
    )
    assert caddy_header_timeout_in(caddy) == 900
    assert graceful_shutdown_default_in(
        '# 默认 980s\nGRACEFUL="${UVICORN_GRACEFUL_SHUTDOWN_SECONDS:-200}"\n') == 200
    assert compose_stop_grace_in(
        "# - stop_grace_period: 990s > 980s\n    stop_grace_period: 15s\n") == 15
    assert ios_timeouts_in(
        "// 原 timeoutIntervalForRequest = 180\n"
        "config.timeoutIntervalForRequest = 60\n"
        "config.timeoutIntervalForResource = 75  // 行尾注释不在匹配面上\n"
    ) == (60, 75)


def test_parser_fails_loudly_when_directive_is_missing_or_ambiguous():
    """只在注释里出现 = 找不到指令;同一文件里两处指令数值不一致——两种都显式失败,
    不取第一个蒙混过去。"""
    with pytest.raises(AssertionError, match="Caddy 上游响应超时"):
        caddy_header_timeout_in("# response_header_timeout 1260s\nreverse_proxy api:8000 {}\n")
    with pytest.raises(AssertionError, match="取值不一致"):
        caddy_header_timeout_in("response_header_timeout 1260s\nresponse_header_timeout 360s\n")
