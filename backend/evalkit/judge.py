"""evalkit L3 裁判 client(S05)。

复用 app/ai/client.create_ai_client()(只喂 JUDGE_* 参数,不新写 HTTP
client);严格 JSON 解析——解析/结构校验失败**显式 raise,不给默认分**:
给个默认 3 分会让坏掉的裁判看起来在正常工作,提供虚假安全感。格式类
失败(非供应商错误)先重试 JUDGE_FORMAT_RETRIES 次,仍失败才 raise。

overall 由本地重算而非采信裁判算术:scores 是唯一事实源,N/A 维剔除后
取平均(保留 1 位小数);裁判自己的 overall 字段仍要求存在且为数字
(校验其结构完整性),但展示与 verdict 判定用重算值。
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

from app.ai.client import AIClient, create_ai_client
from app.config import (
    ANTHROPIC_BASE_URL,
    JUDGE_API_KEY,
    JUDGE_BASE_URL,
    JUDGE_MODEL,
    JUDGE_PROVIDER,
)

from .llm_json import parse_llm_json
from .rubric import RUBRIC_VERSION, build_judge_prompt, judge_score_keys

JUDGE_TEMPERATURE = 0.2  # 评分要稳,低温
PASS_THRESHOLD = 4.0
# 裁判输出格式错误(非法 JSON / 缺维度 / 分值越界 / overall·failures 字段类型不对)的
# 重试次数。2027-01-02 发版前两轮全量 run 实测:每 160 条有 3–4 条裁判漏一个评分维度
# (「无硬性格局」),两轮出错的盘互不重叠、同条目重跑即过——是裁判模型的手滑,不是内容退化;
# 原样 raise 会把这类噪音记成 error、让 runner 退出码为 1、与基线 diff 出假「退化」。
# 只重试解析/结构类的 ValueError;供应商/网络错误(AIProviderError 非 ValueError)不在这里
# 重试,照旧向上抛。重试用尽仍 raise,「不给默认分」的红线不变。重试的调用照常经过
# runner 的 _CountingClient,成本口径如实计入 judge_calls。
JUDGE_FORMAT_RETRIES = 1

_logger = logging.getLogger(__name__)

_SCORE_KEYS = judge_score_keys()
_NA_ALLOWED_KEYS = ("special_pattern_诚实",)


@dataclass
class JudgeResult:
    scores: dict[str, int | str]  # 7 键;special_pattern_诚实 可为 "N/A"
    overall: float                # 本地重算(N/A 剔除)
    failures: list[str]
    passed: bool                  # overall >= 4.0
    judge_provider: str
    judge_model: str
    rubric_version: int


def create_judge_client() -> AIClient:
    """按 JUDGE_* env 构造裁判 client(默认回落生成侧 AI_*)。

    openai 裁判走 JUDGE_BASE_URL(独立网关覆盖)。anthropic 裁判 2026-10-08 起
    同样支持 base_url:优先**显式设置**的 JUDGE_BASE_URL env(跨网关交叉验证
    场景),否则回落生成侧 ANTHROPIC_BASE_URL(z.ai 中转部署下直打官方
    endpoint 会 401)。注意不能直接用 config.JUDGE_BASE_URL——它无脑回落
    OPENAI_BASE_URL,anthropic 裁判会被指向 openai 网关 → /v1/v1/messages 404
    (2026-10-08 首轮真实 run 128 error 的根因)。
    """
    explicit_judge_base = os.environ.get("JUDGE_BASE_URL", "").strip() or None
    return create_ai_client(
        provider=JUDGE_PROVIDER,
        anthropic_api_key=JUDGE_API_KEY if JUDGE_PROVIDER == "anthropic" else None,
        anthropic_model=JUDGE_MODEL,
        anthropic_base_url=(
            (explicit_judge_base or ANTHROPIC_BASE_URL)
            if JUDGE_PROVIDER == "anthropic" else None
        ),
        openai_api_key=JUDGE_API_KEY if JUDGE_PROVIDER == "openai" else None,
        openai_model=JUDGE_MODEL,
        openai_base_url=JUDGE_BASE_URL,
    )


def _canonical_dim(key: str) -> str:
    """维度名规范化:剔除分隔符。裁判 LLM 抄维度名时会连字符/下划线漂移
    (2026-10-12 首轮带裁判全量 run 实踩:special_pattern_诚实 被写成
    special-pattern_诚实,严格 unknown 检查把整条 entry 炸成 error——
    裁判输出格式漂移不该毁掉生成侧已完成的结论)。只做分隔符级规范化
    (空格/下划线/连字符/间隔号),规范化后仍未知的照旧 raise(真·新
    维度要暴露,不是吞掉)。"""
    return re.sub(r"[\s_\-·]", "", key)


def _validate_scores(scores: Any) -> dict[str, int | str]:
    if not isinstance(scores, dict):
        raise ValueError(f"裁判输出 scores 非 object(type={type(scores).__name__})")
    # 维度名漂移容错(见 _canonical_dim):规范化后能对上已知维度就改回
    # 正名。规范化碰撞(两个原始键落到同一正名)显式 raise,不静默覆盖。
    # 必须在 N/A 缺省补键**之前**做——补键会写入正名,先补后改名会把
    # 漂移键与补出来的正名键判成碰撞。
    canonical = {_canonical_dim(k): k for k in _SCORE_KEYS}
    renamed: dict[str, int | str] = {}
    first_raw: dict[str, str] = {}
    for raw_key, value in scores.items():
        key = canonical.get(_canonical_dim(raw_key), raw_key)
        if key in renamed:
            raise ValueError(
                f"裁判输出 scores 维度重复(规范化后同键):"
                f"{first_raw[key]!r} 与 {raw_key!r} 都落到 {key!r}")
        first_raw[key] = raw_key
        renamed[key] = value
    scores = renamed
    # special_pattern_诚实 缺键视为 N/A(2026-10-08 首轮真实 run:46 条裁判 error
    # 全因普通盘上裁判合理省略该维度——rubric 本就允许 N/A,缺键与显式 N/A
    # 同义;其余维度缺键仍是 error)。
    scores = {**scores, **{k: scores.get(k, "N/A") for k in _NA_ALLOWED_KEYS}}
    missing = [k for k in _SCORE_KEYS if k not in scores]
    if missing:
        raise ValueError(f"裁判输出 scores 缺维度: {missing}")
    unknown = [k for k in scores if k not in _SCORE_KEYS]
    if unknown:
        raise ValueError(f"裁判输出 scores 有未知维度: {unknown}")
    for key, value in scores.items():
        if value == "N/A":
            if key not in _NA_ALLOWED_KEYS:
                raise ValueError(
                    f"裁判输出 scores[{key!r}] = N/A 不允许"
                    f"(仅 {_NA_ALLOWED_KEYS} 可 N/A)"
                )
            continue
        # 数字串容错(2026-10-12 首轮带裁判全量 run 实踩:裁判把分数写成
        # 字符串 '3',严格 int 检查把 entry 炸成 error)。'3'→3 是裁判的
        # 真实分数不是默认分,转了不违反「不给默认分」红线;非数字串
        # ('好'/'high' 等)照旧 raise。谓词用 isdecimal 而非 isdigit:
        # isdigit 连上标数字('³')也放行,int() 解析不了会以裸 ValueError
        # 崩掉、丢失「非 1-5 整数」报错语境;isdecimal 只收十进制数字
        # (全角 '３' 仍在,int 可解析),上标落入下方 raise 分支。
        if isinstance(value, str) and value.strip().isdecimal():
            scores[key] = value = int(value.strip())
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"裁判输出 scores[{key!r}] 非 1-5 整数(值 {value!r})")
        if not 1 <= value <= 5:
            raise ValueError(
                f"裁判输出 scores[{key!r}] 越界(值 {value!r},期望 1-5)")
    return scores


def _recompute_overall(scores: dict[str, int | str]) -> float:
    numeric = [v for v in scores.values() if isinstance(v, int)]
    if not numeric:
        raise ValueError("裁判输出全部维度为 N/A,无法计算 overall")
    return round(sum(numeric) / len(numeric), 1)


async def judge_one(
    *,
    module: str,
    parsed_output: dict[str, Any],
    engine_result: dict[str, Any],
    judge_client: Any,
) -> JudgeResult:
    """单条裁判。解析/结构违规重试 JUDGE_FORMAT_RETRIES 次后仍违规则 raise,不给默认分。"""
    prompt = build_judge_prompt(module, parsed_output, engine_result)
    for attempt in range(JUDGE_FORMAT_RETRIES + 1):
        response = await judge_client.interpret(
            prompt, temperature=JUDGE_TEMPERATURE)
        try:
            return _score_judge_response(
                response, engine_result=engine_result, judge_client=judge_client)
        except ValueError as error:
            if attempt >= JUDGE_FORMAT_RETRIES:
                raise
            _logger.warning(
                "裁判输出格式错误,重试 module=%s attempt=%d error=%s",
                module, attempt + 1, error)
    # 循环内要么 return 要么 raise,到这里说明常量被改成负数
    raise RuntimeError(f"JUDGE_FORMAT_RETRIES 非法: {JUDGE_FORMAT_RETRIES!r}")


def _score_judge_response(
    response: str,
    *,
    engine_result: dict[str, Any],
    judge_client: Any,
) -> JudgeResult:
    """解析并校验一次裁判输出;任何格式/结构违规 raise ValueError(供上层决定是否重试)。

    只抛 ValueError:裁判输出是外部不可信输入,缺 scores 对象也走 ValueError 而非
    KeyError——evalkit 里 KeyError 的语义是「引擎/上游缺键」(rubric),且 judge_one
    只按 ValueError 重试,抛 KeyError 会让「整个 scores 没了」这种最重的缺维度反而
    成为唯一不重试的格式错误。
    """
    parsed = parse_llm_json(response)

    if "scores" not in parsed:
        raise ValueError(f"裁判输出缺少 scores 对象(顶层键: {sorted(parsed)})")
    scores = _validate_scores(parsed["scores"])
    # special_pattern 盘的诚实维度是红线,不允许裁判用 N/A 躲掉
    # (N/A 是给普通盘的;L2 虽兜底,但裁判侧也不应留下逃逸口)
    if (engine_result.get("day_master_strength") == "special_pattern"
            and scores["special_pattern_诚实"] == "N/A"):
        raise ValueError(
            "special_pattern 盘的「special_pattern_诚实」维度不适用 N/A"
            "(该盘必须评诚实度)")

    overall_reported = parsed.get("overall")
    if isinstance(overall_reported, bool) or not isinstance(
            overall_reported, (int, float)):
        raise ValueError(
            f"裁判输出 overall 非数字(值 {overall_reported!r})")

    failures = parsed.get("failures")
    if not isinstance(failures, list) or not all(
            isinstance(f, str) for f in failures):
        raise ValueError(
            f"裁判输出 failures 非 string 列表(值 {failures!r})")

    overall = _recompute_overall(scores)
    return JudgeResult(
        scores=scores,
        overall=overall,
        failures=failures,
        passed=overall >= PASS_THRESHOLD,
        judge_provider=judge_client.provider,
        judge_model=judge_client.model,
        rubric_version=RUBRIC_VERSION,
    )


async def judge_case_modules(
    items: list[tuple[str, dict[str, Any], dict[str, Any]]],
    *,
    judge_client: Any,
    limit: int = 4,
) -> dict[str, JudgeResult | str]:
    """同一盘的多个模块并发裁判(裁判之间无依赖,不同于生成阶段链式约束)。

    Args:
        items: [(module, parsed_output, engine_result), ...]
        limit: 信号量并发上限

    Returns:
        {module: JudgeResult} 或 {module: "错误描述"}(逐条隔离,
        单条裁判失败不拖垮整盘;runner 把失败条目的 verdict 记 error)
    """
    semaphore = asyncio.Semaphore(limit)

    async def _one(module: str, parsed: dict, engine: dict):
        async with semaphore:
            return await judge_one(
                module=module, parsed_output=parsed,
                engine_result=engine, judge_client=judge_client)

    raw = await asyncio.gather(
        *(_one(m, p, e) for m, p, e in items), return_exceptions=True)
    results: dict[str, JudgeResult | str] = {}
    for (module, _, _), outcome in zip(items, raw):
        if isinstance(outcome, Exception):
            results[module] = f"{type(outcome).__name__}: {outcome}"
        elif isinstance(outcome, BaseException):
            # CancelledError / KeyboardInterrupt 传播,不吞成"裁判失败"
            raise outcome
        else:
            results[module] = outcome
    return results
