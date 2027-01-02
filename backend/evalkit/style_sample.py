"""风格采样:合盘免费 / 付费 + 问事 → 生成 → 风格检测 → 报告 / 对比 / 盲评表。

plan:docs/去AI味-合盘与问事-plan.md S2(尺子 = evalkit/checks/style.py,S1)。用法:

    cd backend
    python -m evalkit.style_sample --dry-run                   # 不调 AI:组装 + 渲染全部 prompt,lint 跑在固定样本上
    set -a; source .env; set +a
    python -m evalkit.style_sample --languages zh              # 真实生成(花钱);可 zh,zh-hant,en
    python -m evalkit.style_sample --compare <run_a> <run_b>   # 两次 run 指标对比
    python -m evalkit.style_sample --blind <run_a> <run_b>     # 生成盲评表

硬约束(plan S2):
1. **只走生产组装路径**:合盘 compat_context → translate_context → validate_context →
   render_prompt(与 /api/interpret 的 _prepare_prompt_and_key 同序);问事 daily_context +
   端点共用的 build_daily_ask_prompt。采样脚本不复制任何一份拼装。
2. **只走生产模型路由**:AIClientRouter.client_for(module) + resolve_temperature(module),
   与线上同一个模型、同一个温度(client 构造复用 ai_selfcheck 的路由清单,那边有测试把它与
   main._build_ai_router 的实参钉成逐字相同)。
3. **问事输出按生产同一套解析**取 answer(_parse_daily_ask_output);解析失败记 error 行,
   不静默跳过,报告里列出。
4. **响应缓存**:键 = 渲染后 prompt 的 sha256(+ provider / model / temperature / effort),存在
   runs/style/.cache/(所有风格 run 共享),同一 prompt 重跑不再花钱;只缓存成功响应。
5. **run 目录** runs/style/<UTC时间戳>_<模块=版本串>/(已被 .gitignore 的 runs/* 覆盖),
   内含 meta.json / outputs.jsonl / metrics.json / report.md / prompts/。
6. --compare:两次 run 的模板版本相同时打印醒目警告(基线没在改模板前跑);用例 hash
   不同 / 模型不同也各有一条警告(前者的逐条对比不成立,后者的变化混着换模型的效果);
   任一侧有合盘输出章数 ≠ 模板要求(免费 2 / 付费 4)的条目,按 A / B 分别点名警告
   (2026-12-22 之前的 run 没有 meta.chapter_anomalies,退回从 metrics.json 的 per_item 现算)。
7. --blind:同一用例的两份输出随机排成甲 / 乙,blind_ab.md 只有正文;答案与随机种子在
   blind_ab_key.json。两个文件写在 runs/style/blind-<时间戳>/(目录名不带版本信息)。
   两次 run 是同一目录、或用例 hash 不同时显式拒绝(配出来的不是「同一用例的两版」)。

错误显式传播:组装 / 渲染失败在花任何钱之前整轮上抛;单条生成的失败(API 异常 / 解析失败)
记进该行的 error,CLI 退出码 1;缓存文件损坏显式报错不当 miss。
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import random
import re
import statistics
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple, Sequence

# 确保从 backend/ 目录运行时能找到 app 包(对齐 evalkit.runner)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import ai_selfcheck
from app.ai.prompts import (
    PROMPT_VERSIONS,
    canonicalize_chain_fields,
    render_prompt,
    validate_context,
)
from app.ai.router import AIClientRouter
from app.api.daily_ask import (
    _build_conversation,
    _parse_daily_ask_output,
    build_daily_ask_prompt,
)
from app.api.interpret.compat_postprocess import _maybe_replace_ab_labels
from app.config import resolve_effort, resolve_temperature
from app.context_assembler import compat_context, compute_chart, daily_context
from app.engine.term_translations import translate_context
from app.errors import AIProviderError

from .checks.style import (
    CHAPTER_CLOSING_TAG,
    COMPAT_MODULES,
    METRIC_SPECS,
    MODULES,
    MetricSpec,
    StyleReport,
    lint_text,
)
from .store import CACHE_DIR_NAME, RUNS_DIR
from .style_fixtures import (
    ASK_INTERPRETATION,
    ASK_TARGET_DATE,
    FIXTURES_HASH,
    LANGUAGES,
    LINT_SAMPLES,
    NAME_A,
    SampleCase,
    birth_request,
    build_cases,
)

logger = logging.getLogger("evalkit.style_sample")

STYLE_RUNS_DIR = RUNS_DIR / "style"
# 采样范围 = 尺子的模块集合(单一来源 checks/style.MODULES):各处只认这一份,
# 尺子加了模块采样不会悄悄少跑一组
STYLE_MODULES: tuple[str, ...] = MODULES
_MODULE_LABEL = {"compatibility_free": "合盘免费", "compatibility_paid": "合盘付费",
                 "daily_ask": "问事"}
# z.ai 开思考后合盘单次 1–5 分钟:串行 24 次要一小时上下;线上请求本就并发在飞,限并发跑
_DEFAULT_CONCURRENCY = 4
# 瞬态失败重试(对齐 evalkit.runner;多加 rate_limit——并发采样更易撞供应商限速;
# 非瞬态错误原样上抛不掩盖)
_TRANSIENT_REASONS: tuple[str, ...] = ("timeout", "network", "rate_limit")
_RETRY_ATTEMPTS = 3
# 重试退避基数(秒):第 n 次失败后等 n × 该值(5s / 10s;测试里改成 0)
_RETRY_BACKOFF_SECONDS = 5
# --compare 的「变差 / 变好」判定:相对变化超过该比例才算(吸收采样抖动;只是提示,不是门禁)
_WORSE_RELATIVE = 0.05
# plan S7 的期望方向:除 S-CV(段长有变化 → 越高越好)外都是越低越好
_HIGHER_IS_BETTER: frozenset[str] = frozenset({"S-CV"})
# report.md 每项指标列出的命中片段条数(plan S2 第 5 条)
_TOP_HITS = 5
# 合盘各模块应有的章数(模板写作要求:免费 2 章 / 付费 4 章)。标题行违约(缺章 / 多章 / 没写成
# 「第X章」标题行)或输出被截断时,切章与章级指标(S-PUNCH)都会失真——report.md、--compare、
# CLI 汇总都醒目警告,不静默;只是提示,不改退出码(2026-12-22 用户要求)
EXPECTED_CHAPTERS: dict[str, int] = {"compatibility_free": 2, "compatibility_paid": 4}
# 对比表 A / B 两列的最小显示宽度;值更宽时按全表最宽的值 + 2 列撑开(_compare_value_width)
_COMPARE_VALUE_MIN_WIDTH = 20
_BLIND_SIDES = ("甲", "乙")
# 段级指标(S-ADV / S-SYM / S-LEAD)的命中片段带「¶N 」段号前缀(checks/style.py 各 _lint_* 的
# 约定);跨条目聚合同一句式时先剥掉段号,出处另行保留——否则条目 1 的 ¶1 与条目 2 的 ¶3
# 会被算成两条不同片段,「命中最多的 5 条」计数偏低又零散
_PARA_PREFIX = re.compile(r"^¶(\d+) ")


# ---------- prompt 组装(只走生产路径)----------


@dataclass(frozen=True)
class PreparedPrompt:
    case: SampleCase
    prompt: str

    @property
    def prompt_sha256(self) -> str:
        return hashlib.sha256(self.prompt.encode("utf-8")).hexdigest()

    @property
    def prompt_version(self) -> int:
        return PROMPT_VERSIONS[self.case.module]


def prepare_prompt(case: SampleCase) -> PreparedPrompt:
    """一条用例 → 渲染后的 prompt。组装 / 渲染失败原样上抛(花任何钱之前整轮停)。"""
    if case.module in COMPAT_MODULES:
        if case.pair is None or case.context is None or case.name_b is None:
            raise ValueError(f"合盘用例字段不全:{case}")
        context, _compat_hash = compat_context(
            req_a=birth_request(case.pair[0]), req_b=birth_request(case.pair[1]),
            context=case.context, name_a=NAME_A[case.language], name_b=case.name_b,
            language=case.language)
        # 与 api/interpret/prompt_prep._prepare_prompt_and_key 同序(canonicalize 对合盘模块
        # 是 no-op,照调是为了那边次序变了这边不会悄悄走样)
        translated = canonicalize_chain_fields(
            case.module, translate_context(context, case.language, case.module))
        validate_context(case.module, translated)
        prompt = render_prompt(case.module, translated, language=case.language)
        return PreparedPrompt(case=case, prompt=prompt)
    if case.module == "daily_ask":
        if case.chart is None or case.question is None:
            raise ValueError(f"问事用例字段不全:{case}")
        texts = ASK_INTERPRETATION.get(case.chart)
        if texts is None:
            # 往 ASK_CHARTS 加了盘却没给固定「今日解读」:点名缺哪一段,不丢一个裸 KeyError
            raise ValueError(
                f"问事盘 CASES[{case.chart}] 没有固定「今日解读」"
                f"(ASK_INTERPRETATION 只给了盘 {sorted(ASK_INTERPRETATION)}):{case}")
        if case.language not in texts:
            raise ValueError(
                f"问事盘 CASES[{case.chart}] 的固定「今日解读」没有 {case.language} 版"
                f"(只给了 {sorted(texts)}):{case}")
        daily_ctx = daily_context(
            result=compute_chart(birth_request(case.chart)), target_date=ASK_TARGET_DATE)
        prompt = build_daily_ask_prompt(
            daily_ctx=daily_ctx, question=case.question,
            daily_interpretation=texts[case.language],
            # 单轮、无上文:注入文本取端点同一个函数的空历史产物(不手抄「（无）」)
            conversation=_build_conversation([]), repeat=False, language=case.language)
        return PreparedPrompt(case=case, prompt=prompt)
    raise ValueError(
        f"module={case.module!r} 不在风格采样范围(合法值:{list(STYLE_MODULES)})")


def build_production_router() -> AIClientRouter:
    """与线上同一套路由:默认路由 + AI_ROUTE_N。

    client 构造直接复用 app/ai_selfcheck 的 collect_routes / _build_client——那边有测试
    (test_ai_selfcheck)把构造实参与 main._build_ai_router 钉成逐字相同,这里不再抄一份
    参数映射。不包 MeteredAIClient(采样不进线上监控)。
    """
    probes = ai_selfcheck.collect_routes()
    default = ai_selfcheck._build_client(probes[0])
    routes: dict[str, Any] = {}
    for probe in probes[1:]:
        client = ai_selfcheck._build_client(probe)
        for module in probe.modules:
            routes[module] = client
    return AIClientRouter(default=default, routes=routes)


# ---------- 响应缓存 ----------


@dataclass(frozen=True)
class CacheKey:
    provider: str
    model: str
    prompt_sha256: str
    temperature: float
    effort: str | None = None    # 思考强度:换档后输出不同,不能命中旧档的缓存

    def digest(self) -> str:
        # None(未声明强度,如问事)不进摘要:这些模块沿用原来的键,旧缓存不作废
        canonical = json.dumps({k: v for k, v in self.__dict__.items() if v is not None},
                               sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cache_path(key: CacheKey, runs_dir: Path) -> Path:
    return runs_dir / CACHE_DIR_NAME / f"{key.digest()}.json"


def cache_get(key: CacheKey, runs_dir: Path) -> str | None:
    """命中返回缓存的原始响应;未命中 None。缓存文件损坏显式 raise(静默当 miss = 重新花钱)。"""
    path = _cache_path(key, runs_dir)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        response = data["response"]
        if not isinstance(response, str):
            raise ValueError(f"response 字段非 str:{type(response).__name__}")
        return response
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        raise RuntimeError(
            f"风格采样响应缓存文件损坏:{path}({type(e).__name__}: {e})。"
            f"排查后删除该文件,不要让它静默当 miss 重新烧钱") from e


def cache_put(key: CacheKey, response: str, runs_dir: Path) -> None:
    path = _cache_path(key, runs_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        {"key": key.__dict__, "response": response}, ensure_ascii=False, indent=2),
        encoding="utf-8")


# ---------- 生成 ----------


@dataclass
class SampleRow:
    """一条用例的生成结果(成功或 error 行;报告 / 对比 / 盲评都读它)。"""

    case: SampleCase
    prepared: PreparedPrompt
    provider: str
    model: str
    temperature: float
    cached: bool = False
    # 是否真烧过 LLM(一条用例计 1,不含重试次数)。缓存命中、或读缓存文件就失败的行
    # 为 False——meta 的 api_calls 按它数,不把「没发出去的调用」算成花钱
    api_called: bool = False
    elapsed_ms: float = 0.0
    raw: str | None = None       # 原始输出(失败为 None)
    text: str | None = None      # 解析后正文:合盘 = 生产后置处理后的全文;问事 = answer
    error: str | None = None
    report: StyleReport | None = None

    @property
    def ok(self) -> bool:
        """成功行(有正文有报告、无 error);「失败」只认这一个判定,meta / 报告 / 退出码共用。"""
        return self.error is None

    def to_dict(self) -> dict[str, Any]:
        case = self.case
        return {
            "case_id": case.case_id, "module": case.module, "language": case.language,
            "label": case.label, "pair": list(case.pair) if case.pair else None,
            "context": case.context, "name_b": case.name_b, "chart": case.chart,
            "question": case.question,
            "prompt_version": self.prepared.prompt_version,
            "prompt_sha256": self.prepared.prompt_sha256,
            "provider": self.provider, "model": self.model,
            "temperature": self.temperature, "effort": resolve_effort(case.module),
            "cached": self.cached, "api_called": self.api_called,
            "elapsed_ms": self.elapsed_ms,
            "raw": self.raw, "text": self.text, "error": self.error,
        }


def compat_names(case: SampleCase) -> tuple[str, str]:
    """合盘用例的两人称呼 (A, B);name_b 缺失显式失败——不用占位称呼掩盖坏用例
    (prepare_prompt 已前置拦截,这里是同一纪律的第二道)。"""
    if case.name_b is None:
        raise ValueError(f"合盘用例字段不全:{case}")
    return NAME_A[case.language], case.name_b


def parsed_text(case: SampleCase, raw: str) -> str:
    """原始输出 → 用户实际看到的正文(生产同一套后置处理 / 解析)。

    合盘:A/B 代号兜底替换(/api/interpret 的 _maybe_replace_ab_labels),其余原样;
    问事:_parse_daily_ask_output 取 answer(违约抛 AIProviderError,由调用方记 error 行)。
    """
    if case.module in COMPAT_MODULES:
        name_a, name_b = compat_names(case)
        return _maybe_replace_ab_labels(raw, name_a, name_b, case.language)
    return _parse_daily_ask_output(raw, language=case.language)["answer"]


def lint_names(case: SampleCase) -> tuple[str, ...]:
    """lint_text 的 names 参数(合盘 = 两人称呼,问事 = 空)。"""
    if case.module not in COMPAT_MODULES:
        return ()
    return compat_names(case)


async def _interpret_with_retry(client: Any, prompt: str, *, temperature: float,
                                module: str) -> str:
    """调 client;timeout / network / rate_limit 线性退避重试(5s / 10s),其余原样上抛。"""
    for attempt in range(_RETRY_ATTEMPTS):
        try:
            return await client.interpret(prompt, temperature=temperature, module=module)
        except AIProviderError as e:
            if e.reason not in _TRANSIENT_REASONS or attempt == _RETRY_ATTEMPTS - 1:
                raise
            wait = _RETRY_BACKOFF_SECONDS * (attempt + 1)
            logger.warning("[%s] 瞬态失败(%s),%ds 后第 %d 次重试", module,
                           e.reason, wait, attempt + 1)
            await asyncio.sleep(wait)
    raise AssertionError("unreachable")  # pragma: no cover


async def _fill_row(row: SampleRow, *, client: Any, use_cache: bool,
                   runs_dir: Path) -> None:
    """一条用例的生成结果原地写进 row(调用方先建好带路由身份的 row)。

    失败以异常上抛,由调用方记进 row.error——row 上已发生的状态(cached / api_called)
    保留,meta 的 api_calls 才数得准:缓存文件损坏在 cache_get 处抛出,此时还没调 API。
    """
    case, prepared = row.case, row.prepared
    key = CacheKey(provider=row.provider, model=row.model,
                   prompt_sha256=prepared.prompt_sha256, temperature=row.temperature,
                   effort=resolve_effort(case.module))
    start = time.perf_counter()
    raw: str | None = None
    if use_cache:
        cached = cache_get(key, runs_dir)
        if cached is not None:
            raw, row.cached = cached, True
    if raw is None:
        row.api_called = True
        raw = await _interpret_with_retry(
            client, prepared.prompt, temperature=row.temperature, module=case.module)
    row.elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    row.raw = raw
    # 解析失败(问事 JSON 违约)抛 AIProviderError → 调用方记 error 行;坏响应不进缓存
    # (毒缓存会让该用例永久 fail 不自愈,对齐 evalkit.runner)
    row.text = parsed_text(case, raw)
    if not row.cached and use_cache:
        cache_put(key, raw, runs_dir)
    row.report = lint_text(row.text, language=case.language, module=case.module,
                           names=lint_names(case))


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _new_dir(root: Path, base: str) -> Path:
    """root 下新建 base 目录;已存在则加 -2 / -3 后缀(不静默复用、不截断旧目录)。"""
    path, suffix = root / base, 1
    while path.exists():
        suffix += 1
        path = root / f"{base}-{suffix}"
    path.mkdir(parents=True)
    return path


def _make_run_dir(root: Path, versions: dict[str, int]) -> Path:
    """<UTC时间戳>_<模块=版本串>(plan S2 第 5 条)。"""
    return _new_dir(root, _utc_stamp() + "_" + ",".join(
        f"{m}={v}" for m, v in versions.items()))


async def run_sample(*, languages: Sequence[str] = ("zh",), dry_run: bool = False,
                     runs_dir: Path | None = None, router: Any = None,
                     concurrency: int = _DEFAULT_CONCURRENCY,
                     no_cache: bool = False) -> dict[str, Any]:
    """跑一轮采样,返回 summary(dry-run 不落盘、不建 router)。

    Args:
        languages: zh / zh-hant / en 的子集(默认 zh)
        dry_run: 不调 AI,只组装 + 渲染全部 prompt,并对固定样本跑 lint
        runs_dir / router: 测试注入(默认 runs/style/ 与按 env 构造的生产路由)
        concurrency: 并发数(1 = 串行)
        no_cache: 绕过响应缓存,强制全量调 API(验证抖动时用)
    """
    root = runs_dir if runs_dir is not None else STYLE_RUNS_DIR
    langs = normalize_languages(languages)
    cases = build_cases(langs)
    prepared = [prepare_prompt(case) for case in cases]   # 组装失败在任何调用前整轮上抛
    versions = {m: PROMPT_VERSIONS[m] for m in STYLE_MODULES}

    if dry_run:
        return {
            "dry_run": True, "languages": list(langs),
            "prompt_count": len(prepared), "prompt_versions": versions,
            "sample_lints": lint_fixed_samples(),
        }

    if concurrency < 1:
        raise ValueError(f"concurrency 须 ≥ 1(得到 {concurrency})")
    active_router = router if router is not None else build_production_router()
    clients = {m: active_router.client_for(m) for m in STYLE_MODULES}
    temperatures = {m: resolve_temperature(m) for m in STYLE_MODULES}
    run_dir = _make_run_dir(root, versions)
    started_at = datetime.now(timezone.utc)
    use_cache = not no_cache
    semaphore = asyncio.Semaphore(concurrency)

    async def run_one(p: PreparedPrompt) -> SampleRow:
        module, case = p.case.module, p.case
        # row 先于调用建好:失败时 run_one 把 error 写回同一个对象,路由身份只在这里取一次
        row = SampleRow(case=case, prepared=p, provider=clients[module].provider,
                        model=clients[module].model, temperature=temperatures[module])
        async with semaphore:
            logger.info("[%s/%s] %s 开始", case.language, module, case.case_id)
            try:
                await _fill_row(row, client=clients[module], use_cache=use_cache,
                                runs_dir=root)
            except AIProviderError as e:
                logger.error("[%s/%s] %s 失败 reason=%s: %s", case.language, module,
                             case.case_id, e.reason, e)
                row.error = _row_error(row, e)
            except Exception as e:  # noqa: BLE001 — 单条失败不毁整轮已付费的 run;错误记行 + 退出码 1
                logger.exception("[%s/%s] %s 未预期异常", case.language, module, case.case_id)
                row.error = _row_error(row, e)
            else:
                logger.info("[%s/%s] %s 完成 %.0fms cached=%s", case.language, module,
                            case.case_id, row.elapsed_ms, row.cached)
            return row

    rows = list(await asyncio.gather(*(run_one(p) for p in prepared)))
    finished_at = datetime.now(timezone.utc)

    # 落盘:prompts/ outputs.jsonl metrics.json meta.json report.md
    for row in rows:
        path = run_dir / "prompts" / row.case.language / f"{row.case.case_id}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(row.prepared.prompt, encoding="utf-8")
    with open(run_dir / "outputs.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
    aggregated = aggregate_by_module_language(rows)
    _write_json(run_dir / "metrics.json", {
        "run_id": run_dir.name,
        "per_item": [
            {"case_id": r.case.case_id, "module": r.case.module,
             "language": r.case.language, "report": r.report.to_dict()}
            for r in rows if r.report is not None],
        "by_module_language": {key: group.to_dict() for key, group in aggregated.items()},
    })
    errors = [r for r in rows if not r.ok]
    anomalies = chapter_anomalies(
        (r.case.case_id, r.case.module, r.case.language, r.report.chapter_count)
        for r in rows if r.report is not None)
    meta = {
        "run_id": run_dir.name, "kind": "style-sample",
        "created_at": started_at.isoformat(), "finished_at": finished_at.isoformat(),
        "languages": list(langs), "prompt_versions": versions,
        "models": {m: {"provider": clients[m].provider, "model": clients[m].model,
                       "temperature": temperatures[m],
                       # 没声明强度的模块不写这一项:--compare 整块比 models,写 None 会让
                       # 新旧 run 的问事被误报成「模型不同」
                       **({"effort": effort} if (effort := resolve_effort(m)) else {})}
                   for m in STYLE_MODULES},
        "fixtures_hash": FIXTURES_HASH, "concurrency": concurrency,
        # 章数与模板要求不符的合盘行(--compare 读它出警告;空 = 全部正常)
        "chapter_anomalies": [asdict(a) for a in anomalies],
        "counts": {
            "total": len(rows), "ok": len(rows) - len(errors), "error": len(errors),
            "cache_hits": sum(1 for r in rows if r.cached),
            # 真烧过 LLM 的条目数(一条计 1,不含重试次数;缓存命中与读缓存即失败的行不计)
            "api_calls": sum(1 for r in rows if r.api_called),
        },
    }
    _write_json(run_dir / "meta.json", meta)
    report_path = write_report(run_dir, meta, rows, aggregated)
    return {
        "dry_run": False, "run_id": run_dir.name, "run_dir": run_dir,
        "languages": list(langs), "prompt_versions": versions,
        "models": meta["models"], **meta["counts"],
        "aggregated": aggregated, "report_path": report_path, "errors": errors,
        "chapter_anomalies": anomalies,
    }


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 汇总 / 报告 ----------


def normalize_languages(languages: Sequence[str]) -> tuple[str, ...]:
    """语言列表去重保序;非法值 / 空列表显式 ValueError(不静默回落)。"""
    ordered: dict[str, None] = {}
    for lang in languages:
        if lang not in LANGUAGES:
            raise ValueError(f"--languages 含非法值:{lang!r}(合法值:{list(LANGUAGES)})")
        ordered.setdefault(lang, None)
    if not ordered:
        raise ValueError("--languages 不能为空")
    return tuple(ordered)


def _metric_value(spec: MetricSpec, count: int, denominator: int) -> float:
    """汇总后的归一化值(口径同单条:ratio 相除 / per_1k 每千 / per_100w 每百 / count 只报次数)。
    cv 不走这里(aggregate_reports 取各条均值);尺子将来加了别的 unit,静默按 count 算会让
    汇总值与单条值口径对不上——显式报错。"""
    if spec.unit == "ratio":
        return count / denominator if denominator else 0.0
    if spec.unit == "per_1k":
        return count / denominator * 1000 if denominator else 0.0
    if spec.unit == "per_100w":
        return count / denominator * 100 if denominator else 0.0
    if spec.unit == "count":
        return float(count)
    raise ValueError(f"指标 {spec.code} 的 unit={spec.unit!r} 没有汇总口径(ratio / per_1k / per_100w / count)")


@dataclass(frozen=True)
class AggregatedMetric:
    code: str
    name: str
    unit: str
    applicable: bool
    count: int          # 汇总后的命中数(cv / 不计指标为 0)
    denominator: int    # 汇总后的分母(段落数 / 字数 / 章数)
    value: float        # 归一化值(口径同单条)
    top_hits: tuple[tuple[str, int, tuple[str, ...]], ...] = ()   # (片段, 次数, 出处:用例 id[¶段号])

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code, "name": self.name, "unit": self.unit,
            "applicable": self.applicable, "count": self.count,
            "denominator": self.denominator, "value": self.value,
            "top_hits": [{"snippet": s, "count": n, "case_ids": list(ids)}
                         for s, n, ids in self.top_hits],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AggregatedMetric:
        return cls(
            code=data["code"], name=data["name"], unit=data["unit"],
            applicable=data["applicable"], count=data["count"],
            denominator=data["denominator"], value=data["value"],
            top_hits=tuple((h["snippet"], h["count"], tuple(h["case_ids"]))
                           for h in data.get("top_hits", [])))


def aggregate_reports(items: Sequence[tuple[str, StyleReport]]) -> list[AggregatedMetric]:
    """若干条 (case_id, StyleReport) → 逐指标汇总。

    比例 / 每千单位按分子分母分别求和后相除(池化,不取各条均值——段落少的条目会被
    等权放大);cv 取各条均值;count 取总和。top_hits = 出现次数最多的 5 条片段:段级
    指标的片段先剥掉「¶N 」段号再计次(同一句式跨条目才聚得起来),出处写成
    「用例 id¶段号」不丢信息。S-ADV 片段尾部的「 [章末]」(checks/style.CHAPTER_CLOSING_TAG,
    plan D3 允许的那一句提醒)同样剥掉再计次——同一句话在一条里是章末、在另一条里不是,
    仍是同一句式;出处里追加「·章末」。
    """
    if not items:
        return []
    reports = [report for _, report in items]
    out: list[AggregatedMetric] = []
    for spec in METRIC_SPECS:
        metrics = [report.metric(spec.code) for report in reports]
        if not all(m.applicable for m in metrics):
            out.append(AggregatedMetric(spec.code, spec.name, spec.unit, False, 0, 0, 0.0))
            continue
        if spec.unit == "cv":
            out.append(AggregatedMetric(spec.code, spec.name, spec.unit, True, 0, 0,
                                        statistics.fmean(m.value for m in metrics)))
            continue
        count = sum(m.count for m in metrics)
        denominator = sum(m.denominator for m in metrics)
        counter: Counter[str] = Counter()
        case_ids: dict[str, list[str]] = {}
        for (case_id, _), metric in zip(items, metrics):
            for hit in metric.hits:
                para = _PARA_PREFIX.match(hit)
                snippet = hit[len(para.group(0)):] if para else hit
                on_closing = snippet.endswith(CHAPTER_CLOSING_TAG)
                if on_closing:
                    snippet = snippet[:-len(CHAPTER_CLOSING_TAG)]
                counter[snippet] += 1
                case_ids.setdefault(snippet, []).append(
                    (f"{case_id}¶{para.group(1)}" if para else case_id)
                    + ("·章末" if on_closing else ""))
        top = tuple((snippet, n, tuple(dict.fromkeys(case_ids[snippet])))
                    for snippet, n in counter.most_common(_TOP_HITS))
        out.append(AggregatedMetric(spec.code, spec.name, spec.unit, True, count,
                                    denominator, _metric_value(spec, count, denominator),
                                    top))
    return out


def _group_key(module: str, language: str) -> str:
    return f"{module}|{language}"


def _split_group_key(key: str) -> tuple[str, str]:
    """'module|language' → (module, language);无分隔符的异常键原样当 module,language 为空
    (不 IndexError——metrics.json 里的键本脚本自己产出,这里只是别让一行表头炸掉整张表)。"""
    module, _, language = key.partition("|")
    return module, language


def group_label(key: str) -> str:
    module, language = _split_group_key(key)
    return f"{_MODULE_LABEL.get(module, module)}·{language}"


@dataclass(frozen=True)
class GroupSummary:
    """一个 模块 × 语言 组的汇总:成功条目数 / error 行数 + 逐指标(空组 metrics 为空)。"""

    items: int
    errors: int
    metrics: list[AggregatedMetric]

    def to_dict(self) -> dict[str, Any]:
        return {"items": self.items, "errors": self.errors,
                "metrics": [agg.to_dict() for agg in self.metrics]}


def aggregate_by_module_language(rows: Sequence[SampleRow]) -> dict[str, GroupSummary]:
    """按 模块 × 语言 汇总(键序 = STYLE_MODULES × LANGUAGES;只列本次跑到的组)。"""
    groups: dict[str, GroupSummary] = {}
    for module in STYLE_MODULES:
        for language in LANGUAGES:
            present = [r for r in rows if r.case.module == module and r.case.language == language]
            if not present:
                continue
            # 成功行 = report 已填(_fill_row 最后一步);与 SampleRow.ok 等价,这里按 report
            # 筛是为了把 r.report 收窄成非 None 交给 aggregate_reports
            ok = [r for r in present if r.report is not None]
            groups[_group_key(module, language)] = GroupSummary(
                items=len(ok), errors=len(present) - len(ok),
                metrics=aggregate_reports([(r.case.case_id, r.report) for r in ok]))
    return groups


def lint_fixed_samples() -> list[dict[str, Any]]:
    """--dry-run 的 lint 演示:固定样本各跑一遍尺子(与单测同一批样本)。"""
    out: list[dict[str, Any]] = []
    for sample in LINT_SAMPLES:
        report = lint_text(sample.text, language=sample.language, module=sample.module,
                           names=sample.names)
        out.append({"name": sample.name, "language": sample.language,
                    "module": sample.module,
                    "hits": {m.code: m.count for m in report.metrics if m.count}})
    return out


def format_metric_value(agg: AggregatedMetric, language: str) -> str:
    if not agg.applicable:
        return "不计"
    if agg.unit == "ratio":
        return f"{agg.value:.2f}({agg.count}/{agg.denominator})"
    if agg.unit == "per_1k":
        unit = "词" if language == "en" else "字"
        return f"{agg.value:.1f}({agg.count} 次 / {agg.denominator} {unit})"
    if agg.unit == "per_100w":
        return f"{agg.value:.1f}({agg.count} 处 / {agg.denominator} 词)"
    if agg.unit == "count":
        return f"{agg.count}"
    return f"{agg.value:.2f}"   # cv


def summary_table(aggregated: dict[str, GroupSummary]) -> str:
    keys = list(aggregated)
    if not keys:
        return "(无条目)"
    lines = ["| 指标 | " + " | ".join(group_label(k) for k in keys) + " |",
             "| --- | " + " | ".join("---" for _ in keys) + " |"]
    for i, spec in enumerate(METRIC_SPECS):
        cells = [
            "无数据(全部失败)" if aggregated[k].items == 0
            else format_metric_value(aggregated[k].metrics[i], _split_group_key(k)[1])
            for k in keys]
        lines.append(f"| {spec.code} {spec.name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _models_line(models: dict[str, Any]) -> str:
    """meta.models → 一行人话(report.md 与对比表头共用)。"""
    return "; ".join(
        f"{m} → {info['provider']} {info['model']}(temperature {info['temperature']}"
        f"{', effort ' + info['effort'] if info.get('effort') else ''})"
        for m, info in models.items())


@dataclass(frozen=True)
class ChapterAnomaly:
    """一条合盘输出解析出的章数与模板要求不符。"""

    case_id: str
    module: str
    language: str
    chapter_count: int
    expected: int

    def describe(self) -> str:
        return (f"`{self.case_id}`({self.language}):{_MODULE_LABEL.get(self.module, self.module)}"
                f"解析出 {self.chapter_count} 章,应为 {self.expected} 章")


def chapter_anomalies(
        items: Iterable[tuple[str, str, str, int]]) -> tuple[ChapterAnomaly, ...]:
    """(case_id, module, language, chapter_count) → 章数不符的合盘行。

    问事没有章(不在 EXPECTED_CHAPTERS 里),一律跳过。"""
    out: list[ChapterAnomaly] = []
    for case_id, module, language, count in items:
        expected = EXPECTED_CHAPTERS.get(module)
        if expected is not None and count != expected:
            out.append(ChapterAnomaly(case_id, module, language, count, expected))
    return tuple(out)


def _expected_chapters_note() -> str:
    """警告块里「合盘免费应 2 章 / 合盘付费应 4 章」一句——从 EXPECTED_CHAPTERS 生成,不另手抄。"""
    return " / ".join(f"{_MODULE_LABEL.get(m, m)}应 {n} 章" for m, n in EXPECTED_CHAPTERS.items())


def chapter_warning_lines(label: str, anomalies: Sequence[ChapterAnomaly]) -> list[str]:
    """醒目警告块(label 写明是哪一侧的 run,如 "A(基线)";空 = 不写);没有异常 → 空列表。

    排版同时照顾终端与 report.md 的 Markdown 渲染:说明行不缩进(CommonMark 把紧跟段落的缩进行
    当惰性续行,整块会塌成一段、逐条不成列表),条目前空一行并从 1 起编号(数字列表与 report.md
    紧随的「- run:」元数据列表不会并成一个)。"""
    if not anomalies:
        return []
    where = f"{label}:" if label else ""
    return [
        f"⚠️  {where}有 {len(anomalies)} 条合盘输出章数不符({_expected_chapters_note()})"
        "——标题行违约或输出被截断,",
        "这些条的切章与章级指标(S-PUNCH)不可信,先看 outputs.jsonl 原文:",
        "",
        *(f"{i}. {a.describe()}" for i, a in enumerate(anomalies, start=1)),
    ]


def _chapter_count(value: Any, where: str) -> int:
    """章数只认 JSON 整数:2.0 / "2" / true 一律显式报错(手改过的文件不静默按别的章数算)。"""
    if type(value) is not int:
        raise RuntimeError(f"{where}:章数不是整数:{value!r}")
    return value


def _anomalies_from_meta(meta: dict[str, Any]) -> tuple[ChapterAnomaly, ...]:
    """meta.json 的 chapter_anomalies(本脚本写的 dict 列表)→ ChapterAnomaly;没有该字段 → 空。
    条目形状不对(不是 dict / 键不齐 / 章数不是整数)显式报错。"""
    raw = meta.get("chapter_anomalies", [])
    if not isinstance(raw, list):
        raise RuntimeError(f"meta.json 的 chapter_anomalies 不是列表:{raw!r}")
    out: list[ChapterAnomaly] = []
    for item in raw:
        try:
            fields = dict(case_id=item["case_id"], module=item["module"], language=item["language"],
                          chapter_count=item["chapter_count"], expected=item["expected"])
        except (KeyError, TypeError) as e:
            raise RuntimeError(f"meta.json 的 chapter_anomalies 条目形状不对:{item!r}({e})") from e
        for key in ("chapter_count", "expected"):
            fields[key] = _chapter_count(fields[key], f"meta.json 的 chapter_anomalies 条目 {item!r} 的 {key}")
        out.append(ChapterAnomaly(**fields))
    return tuple(out)


def _anomalies_of_run(run: LoadedRun) -> tuple[ChapterAnomaly, ...]:
    """一个 run 的章数异常:meta.json 有 chapter_anomalies 就用它;2026-12-22 之前的老 run 没有这个
    字段,退回从 metrics.json 的 per_item 现算(章数不符的警告不该因为 run 跑得早就没有)。
    条目形状不对显式报错,不静默当 0 章。

    预期章数的口径两条路径不同:meta 路径回放 run 当时写下的 `expected`(模板章数以后改了,
    老 run 仍按它自己那版模板判);回退路径只有当前的 EXPECTED_CHAPTERS 可用。"""
    if "chapter_anomalies" in run.meta:
        return _anomalies_from_meta(run.meta)
    items = _run_value(run, "metrics.json", run.metrics, "per_item", expect=list)
    parsed: list[tuple[str, str, str, int]] = []
    for item in items:
        try:
            case_id, module, language = item["case_id"], item["module"], item["language"]
            count = item["report"]["chapter_count"]
        except (KeyError, TypeError) as e:
            raise RuntimeError(
                f"run 的 metrics.json per_item 条目形状不对(run={run.run_id}):{item!r}({e})") from e
        parsed.append((case_id, module, language, _chapter_count(
            count, f"metrics.json per_item[{case_id!r}].report.chapter_count")))
    return chapter_anomalies(parsed)


def write_report(run_dir: Path, meta: dict[str, Any], rows: Sequence[SampleRow],
                 aggregated: dict[str, GroupSummary]) -> Path:
    """人能读的 report.md:(章数警告)+ 汇总表 + 每项指标命中最多的 5 条片段 + 失败条目。

    章数警告紧跟标题、排在汇总表之前(有异常才写;内容与 meta.chapter_anomalies 同一份)。"""
    counts = meta["counts"]
    lines = ["# 去 AI 味风格采样报告"]
    warning = chapter_warning_lines("", _anomalies_from_meta(meta))
    if warning:
        lines += ["", *warning]
    lines += [
        "",
        f"- run:`{meta['run_id']}`",
        f"- 语言:{', '.join(meta['languages'])}",
        "- 模板版本:" + ", ".join(
            f"{m}=v{v}" for m, v in meta["prompt_versions"].items()),
        "- 模型:" + _models_line(meta["models"]),
        f"- 用例 hash:`{meta['fixtures_hash'][:12]}`",
        f"- 条目:{counts['total']}(成功 {counts['ok']} / 失败 {counts['error']};"
        f"缓存命中 {counts['cache_hits']};API 调用 {counts['api_calls']})",
        "", "## 汇总(模块 × 语言)", "", summary_table(aggregated), "",
        f"## 命中最多的片段(每项指标前 {_TOP_HITS})", "",
    ]
    for key, group in aggregated.items():
        language = _split_group_key(key)[1]
        lines.append(f"### {group_label(key)}(成功 {group.items} / 失败 {group.errors})")
        lines.append("")
        for agg in group.metrics:
            if not agg.applicable or not agg.top_hits:
                continue
            lines.append(f"**{agg.code} {agg.name}** — {format_metric_value(agg, language)}")
            for snippet, n, ids in agg.top_hits:
                lines.append(f"- ×{n} 「{snippet}」[{', '.join(ids)}]")
            lines.append("")
    lines += ["## 失败条目", ""]
    failed = [r for r in rows if not r.ok]
    lines += ([f"- `{r.case.case_id}`({r.case.language}):{r.error}" for r in failed]
              if failed else ["无"])
    path = run_dir / "report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------- 读 run / 对比 / 盲评 ----------


@dataclass(frozen=True)
class LoadedRun:
    run_id: str
    run_dir: Path
    meta: dict[str, Any]
    rows: list[dict[str, Any]]
    metrics: dict[str, Any]


def _run_dir_for(run_id: str, runs_dir: Path) -> Path:
    candidate = Path(run_id)
    return candidate if candidate.is_dir() else runs_dir / run_id


def _read_json(path: Path, run_id: str) -> Any:
    if not path.exists():
        raise RuntimeError(f"run 不存在或缺 {path.name}:{run_id}(路径 {path})")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{path.name} 损坏:{path}({e})") from e


def load_run(run_id: str, runs_dir: Path | None = None) -> LoadedRun:
    """读一个 run 的 meta / outputs / metrics;缺失或损坏显式 RuntimeError。"""
    run_dir = _run_dir_for(run_id, runs_dir if runs_dir is not None else STYLE_RUNS_DIR)
    meta = _read_json(run_dir / "meta.json", run_id)
    metrics = _read_json(run_dir / "metrics.json", run_id)
    outputs_path = run_dir / "outputs.jsonl"
    if not outputs_path.exists():
        raise RuntimeError(f"run 不存在或缺 outputs.jsonl:{run_id}(路径 {outputs_path})")
    rows: list[dict[str, Any]] = []
    for lineno, line in enumerate(outputs_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            raise RuntimeError(
                f"outputs.jsonl 第 {lineno} 行损坏(run={run_id}):{e}") from e
        if not isinstance(row, dict):
            # 合法 JSON 但不是对象(手改过的文件):下游按字典取字段会 TypeError,这里点名行号
            raise RuntimeError(
                f"outputs.jsonl 第 {lineno} 行不是 JSON 对象(run={run_id})")
        rows.append(row)
    return LoadedRun(run_id=run_dir.name, run_dir=run_dir, meta=meta, rows=rows,
                     metrics=metrics)


def _run_value(run: LoadedRun, document: str, payload: Any, field: str, *,
               expect: type) -> Any:
    """取 meta.json / metrics.json 里的一个顶层字段并核对其类型;缺了或类型不对显式报错,
    不默认成空——--compare 的「版本相同」警告全靠 prompt_versions,静默当空等于把这道
    警告关掉。"""
    value = payload.get(field) if isinstance(payload, dict) else None
    if not isinstance(value, expect):
        raise RuntimeError(
            f"run 的 {document} 缺 {field}(或不是 {expect.__name__}):{run.run_id}"
            f"(路径 {run.run_dir})")
    return value


def _row_error(row: SampleRow, e: Exception) -> str:
    """error 行文案。响应来自缓存的失败行额外点明:重跑不会自愈(缓存只存成功响应,
    能在缓存命中后失败只可能是解析 / 检测口径变了),要 --no-cache 或删缓存文件——
    对齐 evalkit.runner 对 cached 行解析失败的提示。"""
    kind = f"AIProviderError({e.reason})" if isinstance(e, AIProviderError) else type(e).__name__
    hint = ("(该条响应来自缓存,重跑不会自愈:加 --no-cache,或删除 "
            f"{CACHE_DIR_NAME}/ 下对应文件)") if row.cached else ""
    return f"{kind}: {e}{hint}"


@dataclass(frozen=True)
class MetricDelta:
    spec: MetricSpec
    a: AggregatedMetric | None
    b: AggregatedMetric | None

    @property
    def change(self) -> float | None:
        """(B − A) ÷ A;任一侧缺失 / 不计 / A 为 0 时 None。"""
        if (self.a is None or self.b is None
                or not (self.a.applicable and self.b.applicable) or self.a.value == 0):
            return None
        return (self.b.value - self.a.value) / self.a.value

    @property
    def verdict(self) -> str:
        """按 plan S7 期望方向给的提示(不是门禁):变差 / 变好 / 持平 / 新增 / —。"""
        rel = self.change
        if rel is None:
            if self.a is None or self.b is None or not (self.a.applicable and self.b.applicable):
                return "—"
            # A 为 0(两侧都在、都计):B 也 0 → 持平;B > 0 → 新增(没有可比的基数)
            return "新增" if self.b.value > 0 else "持平"
        if abs(rel) <= _WORSE_RELATIVE:
            return "持平"
        worse = rel < 0 if self.spec.code in _HIGHER_IS_BETTER else rel > 0
        return "变差" if worse else "变好"


@dataclass(frozen=True)
class CompareResult:
    run_a: str
    run_b: str
    versions_a: dict[str, int]
    versions_b: dict[str, int]
    models_a: dict[str, Any]
    models_b: dict[str, Any]
    # 版本相同的模块;三个都相同 = 基线没在改模板前跑(醒目警告)
    same_version_modules: tuple[str, ...]
    # 用例规格(meta.fixtures_hash)是否相同;不同 = 同一 case_id 的 prompt 已不是同一份,
    # 逐条与汇总对比都不成立(用例改过)。模型 / 温度不同则变化里混着换模型的效果
    fixtures_match: bool
    models_match: bool
    groups: dict[str, list[MetricDelta]]     # "module|language" → 逐指标
    only_in_a: tuple[str, ...]               # 只在 A 里有的组
    only_in_b: tuple[str, ...]
    # 章数与模板要求不符的合盘行(--compare 醒目警告:这些条的章级指标不可比)
    chapter_anomalies_a: tuple[ChapterAnomaly, ...] = ()
    chapter_anomalies_b: tuple[ChapterAnomaly, ...] = ()


class RunIdentity(NamedTuple):
    """一个 run 的可比性身份:compare / blind 据此警告或拒绝。"""
    versions: dict[str, int]      # meta.prompt_versions
    models: dict[str, Any]        # meta.models(模块 → provider / model / temperature / effort)
    fixtures: str                 # meta.fixtures_hash


def _run_identity(run: LoadedRun) -> RunIdentity:
    return RunIdentity(
        versions=_run_value(run, "meta.json", run.meta, "prompt_versions", expect=dict),
        models=_run_value(run, "meta.json", run.meta, "models", expect=dict),
        fixtures=_run_value(run, "meta.json", run.meta, "fixtures_hash", expect=str))


def _group_metrics(groups: dict[str, Any], key: str, run: LoadedRun) -> dict[str, AggregatedMetric]:
    """metrics.json 里某一组的逐指标 → code → AggregatedMetric;该组不存在 → 空;
    组在但 metrics 列表缺了 → 显式报错(否则整组静默显示「缺」)。"""
    group = groups.get(key)
    if group is None:
        return {}
    metrics = group.get("metrics") if isinstance(group, dict) else None
    if not isinstance(metrics, list):
        raise RuntimeError(
            f"run 的 metrics.json 里 {key} 组缺 metrics 列表:{run.run_id}(路径 {run.run_dir})")
    return {d["code"]: AggregatedMetric.from_dict(d) for d in metrics}


def compare_runs(run_a: str, run_b: str, runs_dir: Path | None = None) -> CompareResult:
    """两次 run 按 模块 × 语言 × 指标 并排;模板版本相同 / 用例不同 / 模型不同 / 章数不符都点名警告。"""
    a = load_run(run_a, runs_dir)
    b = load_run(run_b, runs_dir)
    id_a, id_b = _run_identity(a), _run_identity(b)
    anom_a, anom_b = _anomalies_of_run(a), _anomalies_of_run(b)
    same = tuple(m for m in STYLE_MODULES
                 if id_a.versions.get(m) is not None and id_a.versions.get(m) == id_b.versions.get(m))
    groups_a = _run_value(a, "metrics.json", a.metrics, "by_module_language", expect=dict)
    groups_b = _run_value(b, "metrics.json", b.metrics, "by_module_language", expect=dict)
    canonical = [_group_key(m, lang) for m in STYLE_MODULES for lang in LANGUAGES]
    extra = [k for k in [*groups_a, *groups_b] if k not in canonical]
    seen: dict[str, None] = {}
    for key in canonical + extra:
        if key in groups_a or key in groups_b:
            seen.setdefault(key, None)
    groups: dict[str, list[MetricDelta]] = {}
    for key in seen:
        by_code_a = _group_metrics(groups_a, key, a)
        by_code_b = _group_metrics(groups_b, key, b)
        groups[key] = [MetricDelta(spec, by_code_a.get(spec.code), by_code_b.get(spec.code))
                       for spec in METRIC_SPECS]
    return CompareResult(
        run_a=a.run_id, run_b=b.run_id,
        versions_a=id_a.versions, versions_b=id_b.versions,
        models_a=id_a.models, models_b=id_b.models, same_version_modules=same,
        fixtures_match=id_a.fixtures == id_b.fixtures, models_match=id_a.models == id_b.models,
        groups=groups,
        only_in_a=tuple(k for k in seen if k not in groups_b),
        only_in_b=tuple(k for k in seen if k not in groups_a),
        chapter_anomalies_a=anom_a, chapter_anomalies_b=anom_b)


def _display_width(text: str) -> int:
    """终端显示宽度:东亚宽 / 全角字符占 2 列,其余 1 列(中文列对齐用;str 的 <N / >N
    按字符数补空格,中文列会比表头窄一半,并排表就歪了)。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text: str, width: int, *, right: bool = False) -> str:
    fill = " " * max(0, width - _display_width(text))
    return fill + text if right else text + fill


def _compare_value_width(result: CompareResult) -> int:
    """对比表 A / B 两列的宽度:至少 20 列,值更宽时取全表最宽的值 + 2 列。

    定宽 20 时「2.1(13 次 / 6340 字)」这种每千字值正好占满,A、B 两列会贴在一起
    (真实基线的 S-PAR / S-CLI 行就是这样);按最宽的值撑开,单元格之间至少留 2 格。"""
    widest = _COMPARE_VALUE_MIN_WIDTH
    for key, deltas in result.groups.items():
        language = _split_group_key(key)[1]
        for delta in deltas:
            for side in (delta.a, delta.b):
                if side is not None:
                    widest = max(widest, _display_width(format_metric_value(side, language)) + 2)
    return widest


def format_compare(result: CompareResult) -> str:
    lines = ["=" * 72, "去 AI 味风格对比", f"A(基线):{result.run_a}", f"B(改后):{result.run_b}"]
    lines.append("模板版本 A:" + ", ".join(
        f"{m}=v{v}" for m, v in result.versions_a.items()))
    lines.append("模板版本 B:" + ", ".join(
        f"{m}=v{v}" for m, v in result.versions_b.items()))
    lines.append("模型 A:" + _models_line(result.models_a))
    lines.append("模型 B:" + _models_line(result.models_b))
    if len(result.same_version_modules) == len(STYLE_MODULES):
        lines += ["", "⚠️  两次 run 的模板版本完全相同——基线可能没在改模板之前跑,",
                  "    这份对比量到的只是采样抖动,说明不了改动效果。"]
    elif result.same_version_modules:
        lines += ["", "⚠️  以下模块两次 run 的模板版本相同,该列变化只是采样抖动:"
                  + ", ".join(result.same_version_modules)]
    if not result.fixtures_match:
        lines += ["", "⚠️  两次 run 的用例 hash 不同——用例规格改过,同一编号的 prompt 已不是",
                  "    同一份,逐条与汇总对比都不成立(看 meta.fixtures_hash 找改了什么)。"]
    if not result.models_match:
        lines += ["", "⚠️  两次 run 的模型 / 温度不同——变化里混着换模型的效果,不能只算在模板头上。"]
    for label, anomalies in (("A(基线)", result.chapter_anomalies_a),
                             ("B(改后)", result.chapter_anomalies_b)):
        if anomalies:      # 没有异常的那一侧不留空行
            lines += [""] + chapter_warning_lines(label, anomalies)
    if result.only_in_a or result.only_in_b:
        lines += ["", f"只在 A 里有的组:{', '.join(map(group_label, result.only_in_a)) or '无'};"
                  f"只在 B 里有的组:{', '.join(map(group_label, result.only_in_b)) or '无'}"]
    val_w = _compare_value_width(result)
    for key, deltas in result.groups.items():
        language = _split_group_key(key)[1]
        lines += ["", "=" * 72, f"== {group_label(key)} ==",
                  _pad("指标", 22) + _pad("A", val_w, right=True)
                  + _pad("B", val_w, right=True) + _pad("变化", 9, right=True) + "  判定"]
        for delta in deltas:
            left = format_metric_value(delta.a, language) if delta.a else "缺"
            right = format_metric_value(delta.b, language) if delta.b else "缺"
            change = "—" if delta.change is None else f"{delta.change:+.0%}"
            name = f"{delta.spec.code} {delta.spec.name}"
            lines.append(_pad(name, 22) + _pad(left, val_w, right=True)
                         + _pad(right, val_w, right=True) + _pad(change, 9, right=True)
                         + "  " + delta.verdict)
    lines += ["", "判定口径:除 S-CV(越高越好)外都是越低越好;相对变化 ≤ "
              f"{_WORSE_RELATIVE:.0%} 记「持平」。只是提示(plan D4),最终以盲评为准。",
              # 两处判据与模板允许项重叠的地方(2026-12-22 总 review):不解释的话,合规输出会被读成变差
              "读数提示:S-ADV 连各章最后一句一起数——合盘模板允许每章至多一句提醒放章末(plan D3),",
              "    report.md 里出处带「·章末」的就是那一句,只数不带的再和基线比;",
              "    问事 S-PUNCH 分不清金句和短的做法句(新模板把做法放在末句),升降都不作数,以盲评为准。",
              "=" * 72]
    return "\n".join(lines)


def write_blind(run_a: str, run_b: str, runs_dir: Path | None = None,
                seed: int | None = None) -> tuple[Path, Path]:
    """同一用例两份输出随机排成甲 / 乙 → (blind_ab.md 路径, blind_ab_key.json 路径)。

    盲评表只有标签与正文(不含 run 名 / 版本 / 模型);答案与种子写 key 文件。
    任一侧缺失或失败的用例跳过,并在 key 文件的 skipped 里列出(不静默丢)。
    两次 run 是同一目录、或用例 hash 不同(同一编号已不是同一个问题 / 同一对盘)时
    显式 ValueError——这两种情况配出来的甲 / 乙不是「同一用例的两版」,表白读。
    """
    root = runs_dir if runs_dir is not None else STYLE_RUNS_DIR
    a = load_run(run_a, runs_dir)
    b = load_run(run_b, runs_dir)
    if a.run_dir.resolve() == b.run_dir.resolve():
        # 同一个 run 传两次(多半是复制粘贴漏改):甲乙会是同一份正文,整张表白读
        raise ValueError(
            f"--blind 的两次 run 是同一个目录({a.run_dir});请传基线与改后两个不同的 run")
    # 盲评配对只依赖用例规格(版本 / 模型是 key 文件里的事,不在这里要求)
    fixtures_a = _run_value(a, "meta.json", a.meta, "fixtures_hash", expect=str)
    fixtures_b = _run_value(b, "meta.json", b.meta, "fixtures_hash", expect=str)
    if fixtures_a != fixtures_b:
        raise ValueError(
            f"--blind 的两次 run 用例 hash 不同({fixtures_a[:12]} ≠ {fixtures_b[:12]}):"
            "用例规格改过,同一编号配不上对;要盲评请用同一份用例重跑")

    def _usable(run: LoadedRun) -> dict[tuple[str, str], dict[str, Any]]:
        return {(r["case_id"], r["language"]): r for r in run.rows
                if r.get("error") is None and r.get("text")}

    rows_a, rows_b = _usable(a), _usable(b)
    seed = seed if seed is not None else random.SystemRandom().getrandbits(32)
    rng = random.Random(seed)
    out_dir = _new_dir(root, f"blind-{_utc_stamp()}")

    lines = [
        "# 合盘 / 问事 文风盲评", "",
        "每条读甲、乙两份,在「我的选择」后填 甲 / 乙 / 分不出。",
        "两份的来源与随机种子在 blind_ab_key.json,**全部读完再对**。", "",
    ]
    order: dict[str, dict[str, str]] = {}
    skipped: list[dict[str, str]] = []
    number = 0
    for key, row_a in rows_a.items():
        row_b = rows_b.get(key)
        if row_b is None:
            skipped.append({"case": "|".join(key), "reason": "B 缺失或失败"})
            continue
        number += 1
        # 每条独立抛硬币决定甲 / 乙谁先;两侧标签与来源的对应只记进 key 文件
        first_is_a = rng.random() < 0.5
        sides = (("a", row_a), ("b", row_b)) if first_is_a else (("b", row_b), ("a", row_a))
        lines += [f"## {number}. {row_a['label']}({row_a['language']})", ""]
        mapping: dict[str, str] = {}
        for side, (which, row) in zip(_BLIND_SIDES, sides):
            lines += [f"### {side}", "", row["text"].strip(), ""]
            mapping[side] = which
        lines += ["我的选择:", "", "---", ""]
        order["|".join(key)] = mapping
    for key in rows_b:
        if key not in rows_a:
            skipped.append({"case": "|".join(key), "reason": "A 缺失或失败"})

    md_path = out_dir / "blind_ab.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    key_path = out_dir / "blind_ab_key.json"
    _write_json(key_path, {"seed": seed, "run_a": a.run_id, "run_b": b.run_id,
                           "order": order, "skipped": skipped})
    return md_path, key_path


# ---------- CLI ----------


def _print_dry_run(summary: dict[str, Any]) -> None:
    print("=" * 64)
    print(f"dry-run:{summary['prompt_count']} 条 prompt 全部组装 + 渲染成功"
          f"(语言:{', '.join(summary['languages'])};不调 AI)")
    print("模板版本:" + ", ".join(
        f"{m}=v{v}" for m, v in summary["prompt_versions"].items()))
    print("-" * 64)
    print("固定样本 lint(证明尺子能跑;数字见单测):")
    for item in summary["sample_lints"]:
        hits = ", ".join(f"{code}×{n}" for code, n in item["hits"].items()) or "全零"
        print(f"  [{item['language']}/{item['module']}] {item['name']}:{hits}")
    print("=" * 64)


def _print_summary(summary: dict[str, Any]) -> int:
    if summary["dry_run"]:
        _print_dry_run(summary)
        return 0
    print("=" * 64)
    print(f"run: {summary['run_id']}")
    print(f"目录: {summary['run_dir']}")
    print(f"条目: {summary['total']}(成功 {summary['ok']} / 失败 {summary['error']};"
          f"缓存命中 {summary['cache_hits']};API 调用 {summary['api_calls']})")
    print(f"报告: {summary['report_path']}")
    # 章数警告排在汇总表之前(与 report.md / --compare 同一口径:表很宽,放表后等于埋掉)
    for line in chapter_warning_lines("", summary["chapter_anomalies"]):
        print(line)
    print("-" * 64)
    print(summary_table(summary["aggregated"]))
    for row in summary["errors"]:
        print(f"  ERROR  {row.case.case_id}({row.case.language}): {row.error}")
    print("=" * 64)
    return 1 if summary["errors"] else 0


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )
    # 排盘 / 每日引擎的 INFO 日志对采样没用(每条 prompt 刷 3 行),压到 WARNING;
    # 采样自己的进度日志(evalkit.style_sample)仍是 INFO
    logging.getLogger("app").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(
        prog="evalkit.style_sample",
        description="去 AI 味风格采样:合盘免费 / 付费 + 问事(生成 → 检测 → 报告 / 对比 / 盲评)",
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="不调 AI:组装 + 渲染全部 prompt,lint 跑在固定样本上")
    parser.add_argument("--languages", default="zh",
                        help="逗号分隔的语言列表:zh,zh-hant,en(默认 zh)")
    parser.add_argument("--compare", nargs=2, metavar=("RUN_A", "RUN_B"),
                        help="对比两次 run 的指标(A 基线 / B 改后),不生成")
    parser.add_argument("--blind", nargs=2, metavar=("RUN_A", "RUN_B"),
                        help="用两次 run 生成盲评表 blind_ab.md(+ key 文件)")
    parser.add_argument("--seed", type=int, default=None,
                        help="--blind 的随机种子(不传则随机生成并写进 key 文件)")
    parser.add_argument("--concurrency", type=int, default=_DEFAULT_CONCURRENCY,
                        help=f"并发调用数(默认 {_DEFAULT_CONCURRENCY};1 = 串行)")
    parser.add_argument("--no-cache", action="store_true",
                        help="绕过响应缓存,强制全量调 API")
    parser.add_argument("--runs-dir", type=Path, default=None,
                        help="风格 run 根目录(默认 evalkit/runs/style)")
    args = parser.parse_args(argv)

    runs_dir = args.runs_dir if args.runs_dir is not None else STYLE_RUNS_DIR
    try:
        if args.compare:
            print(format_compare(compare_runs(args.compare[0], args.compare[1], runs_dir)))
        if args.blind:
            md_path, key_path = write_blind(
                args.blind[0], args.blind[1], runs_dir, seed=args.seed)
            key = json.loads(key_path.read_text(encoding="utf-8"))
            # 条数打出来:两次 run 的语言 / 用例对不上时表会是空的,别让用户打开才发现
            print(f"盲评表:{md_path}({len(key['order'])} 条;跳过 {len(key['skipped'])} 条,"
                  f"明细见 key 文件)")
            print(f"答案(读完再看):{key_path}")
        if args.compare or args.blind:
            return 0
        if not args.dry_run:
            print("真实生成:将按生产路由调用 AI(花钱);Ctrl-C 中断。", flush=True)
        languages = [s.strip() for s in args.languages.split(",") if s.strip()]
        summary = asyncio.run(run_sample(
            languages=languages, dry_run=args.dry_run, runs_dir=runs_dir,
            concurrency=args.concurrency, no_cache=args.no_cache))
    except (ValueError, RuntimeError) as e:
        print(f"ERROR: {type(e).__name__}: {e}")
        return 2
    return _print_summary(summary)


if __name__ == "__main__":
    sys.exit(main())
