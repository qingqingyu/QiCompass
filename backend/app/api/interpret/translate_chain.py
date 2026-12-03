"""翻译防伪的 v1 章节链回溯:从缓存重建源键并精确比对。

本文件由 TASK-30.10 从 api/interpret.py 纯搬移而来(函数体/常量/docstring 未改),
职责边界见包 __init__.py。
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Final

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from ...ai.cache import InterpretationCache
from ...ai.cache_key import CacheKey
from ...ai.prompts import REQUIRED_FIELDS, V1_CHAIN_PRODUCER, render_prompt
from ...ai.router import resolve_ai_client
from ...engine.term_translations import translate_context
from ...errors import InterpretationCacheError, InvalidInputError
from ...models.interpret import TranslateRequest
from ...module_registry import MODULES

from .output_contracts import _strip_code_fences
from .prompt_prep import _hash_parent_fingerprint, _prepare_prompt_and_key

logger = logging.getLogger(__name__)


# ---------- v1 链式字段:上游链映射 ----------

# 链式字段 → 产出模块的映射表(V1_CHAIN_PRODUCER)与字段规范化
# (canonicalize_v1_chain_fields)都在 app/ai/prompts.py(render_prompt 内联规范化,
# 直调渲染的 evalkit 与线上字节对齐),本文件经 import 消费。

# M1-M7 的源键重建依赖(拓扑序:被依赖者在前),取自注册表的 chain_upstream
# (含全部祖先:m5 自身只消费 m1/m3 的输出,但走到 m3 层要按 m3 的 REQUIRED 重渲染,
# 故 m2 必须排在 m3 前——guard ③ 拓扑序锁定)。镜像 iOS
# ModuleDefinitions.swift dependencies;m7 模板不读 chart 但其请求仍带
# chart(DeepAnalysisOrchestrator.buildV1Request 恒注入)且 parent_fingerprint
# 取自 M0 产出,故 m0 也在依赖内。
_V1_SOURCE_WALK_DEPS: Final[dict[str, tuple[str, ...]]] = {m.name: m.chain_upstream for m in MODULES if m.chain_upstream}


def _canonical_chain_value(value: object) -> str | None:
    """上游输出值 → context 字符串形态(与 iOS 序列化口径对齐)。

    - str(标量链字段,如 structure_fingerprint / one_leverage):原样
      (iOS `as? String` 直取)
    - dict / list:canonical JSON(sort_keys + 紧凑分隔符 + ensure_ascii=False)
      ——iOS 侧是 JSONSerialization 的紧凑输出,键序/空白与 dict 内部顺序
      相关;服务端统一 canonical 形态,使 prompt_hash 只取决于字段的
      **语义内容**,与两端序列化字节形式解耦(这是源键重建的前提)
    - 其他标量(数字/布尔):iOS 端 JSONSerialization 顶层非容器会抛错、
      字段不会被设置,此处返回 None 跳过,镜像之
    """
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"))
    return None

# ---------- v1 M1-M7 翻译防伪:源语言上游链重建 ----------


def _extract_v1_output(text: str) -> dict | None:
    """缓存行原文 → 解析后的 JSON 对象(v1 输出契约;坏行/非对象 → None)。

    坏行(截断时代遗留)对链重建不可用,返回 None 由调用方跳过该行——
    这不是吞错:行级可用性是搜索空间剪枝,最终核验失败仍显式 409。
    """
    try:
        parsed = json.loads(_strip_code_fences(text))
    except (json.JSONDecodeError, RecursionError):
        # RecursionError 与 JSONDecodeError 同款按坏行剪枝(行是服务端
        # 生成,现实风险低;不捕获会 500,防御与 _canonicalize 一致)。
        return None
    return parsed if isinstance(parsed, dict) else None


def _render_v1_upstream_prompt_hash(
    module: str, chart: str, verified_fields: dict[str, str],
    language: str, prompt_version: int,
) -> str | None:
    """按已核验上游字段 + 请求 chart 重渲染上游模块 prompt,返回 prompt_hash。

    与行生成路径(_prepare_prompt_and_key)同序:先 translate_context(源语言非 zh
    时 chart 会被 _translate_deep_context 翻译——跳过它则重渲染 hash 与 en/zh-hant
    行的生成 hash 永不相等,合法翻译恒 409),再渲染。链字段规范化由 render_prompt
    内联完成(单一决定点),本函数不再显式规范化,避免走查热路径双重规范化。
    context = REQUIRED_FIELDS[module] 中可由链提供的字段 + chart(上游 m1/m2/m3/m6
    的模板只消费这两类;用户输入字段 m4/m5 不在链上)。
    字段缺失(上游输出缺 key)/渲染失败 → None(该行不可核验,剪枝)。
    """
    required = REQUIRED_FIELDS[module]
    context: dict[str, str] = {}
    for name in required:
        if name == "chart":
            context["chart"] = chart
        elif name in verified_fields:
            context[name] = verified_fields[name]
        else:
            return None
    try:
        translated = translate_context(context, language, module)
        rendered = render_prompt(
            module, translated, language=language,
            prompt_version=prompt_version)
    except (InvalidInputError, KeyError, FileNotFoundError, ValueError):
        # ChartJSONDecodeError(ValueError 子类,chart 非法 JSON)/术语
        # KeyError(翻译表缺)等:行生成时同样会失败、行不存在,此处按
        # 「该行不可核验」剪枝(→ 409),不伪装成基础设施故障。
        return None
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()

# 走查重渲染总预算:provider/model 变体回溯会让重渲染按分支数相乘,预算给全函数单次
# 请求封顶(**非 M0 版本渲染 × 分支前缀 + 叶子源键渲染**各 -1,耗尽即停,走查按 False
# 落 409 → STALE 自愈)。M0 根渲染**不进预算**:按行集版本每请求每版本至多一次、
# 不受分支数放大,由 _V1_CHAIN_MAX_VERSION_PROBES 封顶(见 _verify_v1_chain_translation_source
# 内「M0 根渲染不进渲染预算」注释)。
# 2048 高于任何合法链需求(≤5 层 × 个位数版本 × 个位数变体 + 分支叶子渲染)。预算边界
# 语义:耗尽时刚枚举完的分支叶子核验被跳过(先查后退,不赊账)——硬预算必须切掉某人,
# 只影响变体洪水下的 409 落点,合法链(预算用量个位数)不可达。
_V1_CHAIN_WALK_RENDER_BUDGET: Final[int] = 2048

# 走查版本探查上限:每层候选枚举按「行集内 distinct prompt_version」降序逐版本算期望
# hash,渲染次数与行数解耦——同版本量产的变体行既挤不掉真行(无窗口),也放大不了
# 重渲染 CPU。上限是防御性封顶:行版本 ∈ PROMPT_VERSIONS 历史,攻击者造不出新版本号
# (生成只按当前版本写行)。
_V1_CHAIN_MAX_VERSION_PROBES: Final[int] = 8


def _match_exact_v1_rows(
    rows: list[tuple[CacheKey, str, str]], version: int,
    expected_hash: str, parent_hash: str,
) -> list[tuple[CacheKey, str, str]]:
    """(prompt_version, prompt_hash, parent_hash, user_input_hash="") 四元精确匹配行集,
    按 generated_at 降序返回(分支首序 = 首匹配序)。

    匹配与行序/行数/落库时间无关:同版本量产的异 hash 变体行(注入形态)期望 hash
    对不上,自然出局——不存在「窗口 + 逐行比对」下注入行靠落库时间挤掉真行的形态;
    同 (版本, hash) 的 provider/model 变体行(缓存主键十维含 provider/model,同键
    异文本并存)**全收集**,交由 `_iter_v1_chain_branches` 按链字段贡献去重回溯。
    """
    matched = [
        item for item in rows
        if item[0].prompt_version == version
        and item[0].prompt_hash == expected_hash
        and item[0].parent_hash == parent_hash
        and item[0].user_input_hash == ""
    ]
    matched.sort(key=lambda item: item[2], reverse=True)
    return matched


async def _iter_v1_chain_branches(
    upstreams: tuple[str, ...],
    rows_by_module: dict[str, list[tuple[CacheKey, str, str]]],
    chart: str,
    source_language: str,
    parent_hash: str,
    base_verified: dict[str, str],
    render_budget: list[int],
) -> AsyncIterator[dict[str, str]]:
    """非 M0 上游链的核验分支惰性枚举(变体回溯;边生成边核验)。

    缓存主键十维含 provider/model:换 provider/模型重生成后,同(版本,
    parent_hash, prompt_hash)的新旧行**并存**——prompt 相同 → prompt_hash
    相同,LLM 文本不同 → 提取的链字段不同。若每层只提交首个 hash 匹配行
    (恒先提交新变体),链在中段分叉时,分叉点之下的行/叶子按新变体字段重渲染
    的键与旧链行对不上 → 持旧文翻译的合法用户恒 409;M0 根层回溯救不了中段
    分叉——两条链共享同一根。

    本函数逐层枚举**全部** hash 匹配行,按「该行贡献的链字段(canonical
    形态)」去重后 DFS 展开;分支首序 = 逐层首匹配序(无变体并存时行为不变)。
    组合爆炸由 render_budget 封顶——注入行要进分支必须先产出合法 JSON 落库
    (真烧 LLM),真实变体每层 ≤2-3,合法链远触不到预算。

    **异步生成器(边生成边核验)**:调用方对每条分支立即做叶子源键精确
    比对、首条通过即停止迭代——①无变体请求只枚举首条路径(每层 ~1 次
    重渲染,不吃「先列完全部分支」的每层 ≤8 版本探查);②后段分支的枚举渲染
    不先于首条核验消耗预算(「列完全部才核验」形态下,首条合法分支可能被枚举
    阶段饿死在预算外 → 409)。

    候选枚举 = 按行集 distinct 版本降序逐版本重渲染期望 hash,
    `_match_exact_v1_rows` 四元精确匹配**全收集**:渲染次数 = 版本数(与行数
    解耦,变体刷行不再放大重渲染 CPU、也不再能挤掉真行);同 (版本, hash) 的
    provider/model 变体行全数进入(回溯语义不变)。每次版本渲染 -1
    render_budget。坏行(输出不可解析)剪枝但不阻断同层其它变体。
    """
    # parent/user_input 预过滤 + 版本清单:版本枚举前剪掉必不匹配的行。按
    # (upstream, parent_hash) 记忆化:parent_hash 在单根内恒定(= sha256(M0 fp)),
    # 若每个分支前缀都重跑一遍全行集过滤/排序,变体洪水下 O(n) 列表推导会占事件
    # 循环;记忆化后每 (层, 根) 只算一次,且计算本身放线程池(与
    # _match_exact_v1_rows 同款,不占事件循环)。
    prefilter_cache: dict[
        tuple[str, str],
        tuple[list[tuple[CacheKey, str, str]], list[int]],
    ] = {}

    def _prefilter_rows(
        module_rows: list[tuple[CacheKey, str, str]], parent: str,
    ) -> tuple[list[tuple[CacheKey, str, str]], list[int]]:
        up_rows = [
            item for item in module_rows
            if item[0].parent_hash == parent
            and item[0].user_input_hash == ""
        ]
        up_versions = sorted(
            {key.prompt_version for key, _, _ in up_rows}, reverse=True)
        return up_rows, up_versions

    async def collect(
        idx: int, verified: dict[str, str],
    ) -> AsyncIterator[dict[str, str]]:
        if idx == len(upstreams):
            yield verified
            return
        upstream = upstreams[idx]
        seen_contributions: set[str] = set()
        prefilter_key = (upstream, parent_hash)
        if prefilter_key not in prefilter_cache:
            prefilter_cache[prefilter_key] = await run_in_threadpool(
                _prefilter_rows,
                rows_by_module.get(upstream) or [], parent_hash)
        up_rows, up_versions = prefilter_cache[prefilter_key]
        for up_version in up_versions[:_V1_CHAIN_MAX_VERSION_PROBES]:
            if render_budget[0] <= 0:
                break
            render_budget[0] -= 1
            # 渲染是纯 CPU(translate_context + 模板 format + sha256),放线程池防阻塞
            # 事件循环。期望 hash 按分支前缀的 verified 字段计算,分支间 verified 不同
            # → 渲染次数 = 版本数 × 分支前缀数,由 render_budget 统一封顶。
            expected_hash = await run_in_threadpool(
                _render_v1_upstream_prompt_hash,
                upstream, chart, verified, source_language, up_version)
            if expected_hash is None:
                continue
            # 行集匹配(过滤+排序)放线程池:flooded 行集下不让 O(n)
            # 比较占事件循环(匹配行 ≤ 变体数,JSON 解析留循环内)
            for _, text, _ in await run_in_threadpool(
                    _match_exact_v1_rows,
                    up_rows, up_version, expected_hash, parent_hash):
                upstream_out = _extract_v1_output(text)
                if upstream_out is None:
                    continue  # 坏行剪枝:不产生字段,不阻断同层其它候选
                contribution: dict[str, str] = {}
                for name, producer in V1_CHAIN_PRODUCER.items():
                    if producer == upstream and name in upstream_out:
                        value = _canonical_chain_value(
                            upstream_out.get(name))
                        if value is not None:
                            contribution[name] = value
                signature = json.dumps(
                    contribution, sort_keys=True, ensure_ascii=False)
                if signature in seen_contributions:
                    continue  # 同贡献变体(重生成输出巧合一致)不重复展开
                seen_contributions.add(signature)
                merged = dict(verified)
                merged.update(contribution)
                # 内层递归生成器显式 aclosing:顶层消费方在首叶命中后 break 时,
                # GeneratorExit 只打到最外层 yield,内层生成器靠 GC 异步回收——现在无
                # finally 无实害,后续在 collect 内加清理逻辑(如预算回滚 finally)时会
                # 静默不执行。确定性关闭与顶层(调用方 aclosing)同款。
                async with aclosing(collect(idx + 1, merged)) as inner:
                    async for branch in inner:
                        yield branch

    async for branch in collect(0, base_verified):
        yield branch


async def _verify_v1_chain_translation_source(
    request: Request,
    req: TranslateRequest,
    source_language: str,
    source_interpretation: str,
    target_date_iso: str | None,
    current_version: int,
    request_id: str,
    start: float,
) -> bool:
    """v1 M1-M7 翻译原文防伪:源语言上游链递归核验 + 完整源键精确比对。

    背景:iOS 翻译 M1-M7 时携带**目标语言**链式字段(译后上游输出即时覆盖
    v1ChainFields),原文却由源语言链字段生成——按请求 context 源语言重渲染算出的
    prompt_hash / parent_hash 永远对不上,合法翻译恒 409。故从缓存**重建**源键:

    1. 按 (content_hash, module, source_language) 枚举上游行。M0 行作链根,
       且须先过**根行核验**:行自身 prompt_hash 与「请求 chart 按行自身版本重渲染」
       逐字相等——token 验签保证解析内容等价(重复键已拒),根行核验保证序列化
       字节一致,「行恒真」双层成立,变体刷行(解析等价、字节不同的 chart)在此出局。
    2. 逐个非 M0 上游行:parent_hash 须等于 sha256(M0 fp) + user_input_hash
       须为空,且用「已核验上游字段 + 请求 chart」按**行自身版本**重渲染的
       prompt_hash 与行实际键逐字相等——注入链字段(如伪造 main_axis)生成
       的行落在注入键上,与真实链重建的键永不相等,在此被排除。按版本精确匹配、
       无行窗口,不存在「截断/窗口随机砍掉合法行」的形态。同
       (版本, parent, prompt_hash) 的 provider/model 变体行(换模型重生成
       后并存,文本不同)逐层**全收集**并按链字段贡献去重回溯——只取首匹配会把
       新变体字段提交给旧链叶子,合法翻译恒 409;组合由走查渲染总预算封顶
       (_V1_CHAIN_WALK_RENDER_BUDGET);分支惰性流出 + 单分支叶子校验失败仅跳过
       该分支(详见 _iter_v1_chain_branches docstring 与叶子循环注释)。
    3. 全链核验后,以「源语言上游字段(canonical 形态)+ 请求 chart + 请求
       用户输入(m4/m5,随请求回传保键对齐)」构建源 context,经
       _prepare_prompt_and_key(与生成同一代码路径,含链字段规范化)算出
       完整源键,has_interpretation_exact 逐字核验原文。

    上游行缺失/坏行(清库、换环境、旧序列化形态行)→ False → 409
    STALE_SOURCE(iOS 既有降级路径:该章转目标语言重新生成,不卡死)。

    已知取舍(接受不修):重渲染用的是**当前请求**的 chart,而 chart 含
    current_luck / current_year 等时变字段(build_v1_chart)——用户跨年(或重排盘
    刷新时点)后,既有 M1-M7 行的键由旧 chart 驱动,与当前 chart 重建的键不相等
    → 409 → 该章按目标语言重新生成。影响每年至多一次/每次重排一次,且重排后
    iOS 链本就重算;按「宁可重生成不可放松防伪」接受。
    """
    # 分模块路由:源键重建用「按源模块路由」的 client——与 translate 端点生成侧
    # 同一对象,译后内容落同一缓存键
    ai_client = resolve_ai_client(request.app.state.ai_client, req.module)
    cache: InterpretationCache = request.app.state.cache
    deps = _V1_SOURCE_WALK_DEPS[req.module]
    chart = req.context.get("chart")
    if not isinstance(chart, str):
        # m1-m6 的 chart 是 REQUIRED(schema 422 已拦);m7 的 chart 由 iOS
        # 恒注入但契约上可选——缺失即无法重渲染上游,不可核验。
        return False

    rows_by_module: dict[str, list[tuple[CacheKey, str, str]]] = {}
    for m in deps:
        try:
            rows = await run_in_threadpool(
                cache.get_module_rows, req.content_hash, m, source_language)
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "interpret.translate.chain_walk_rows_failed elapsed_ms=%.1f "
                "request_id=%s module=%s upstream=%s error=%r",
                elapsed_ms, request_id, req.module, m, e,
            )
            raise InterpretationCacheError(
                f"后端原文核验读失败({type(e).__name__}): {e}") from e
        # 全量行入库,parent 过滤 + 偏好序推迟到知晓 parent_hash 的循环内做(若取行
        # 时就截断,fetch 序随机 = 注入行可凭 hash 运气占满窗口挤掉真行)。取行后一次性
        # 按 generated_at 降序预排:下游消费方(M0 根循环 / _iter_v1_chain_branches 的
        # _prefilter_rows / _match_exact_v1_rows)共享同一有序输入,递归内每次调用的重排序
        # 退化为 Timsort 已序快路径;偏好序语义不变(排序键与消费方契约一致)。
        rows_by_module[m] = sorted(
            rows, key=lambda item: item[2], reverse=True)

    # M0 根腿(精确主键查找,无行数探查上限)——期望 hash 按「行集 distinct 版本降序」
    # 逐版本重渲染一次,行集内四元精确匹配(_match_exact_v1_rows;M0 无 parent 维度,
    # parent_hash="")。
    # 「M0 行恒真」= token 验签(内容等价,重复键已拒)+ 字节核验(行键与
    # 重渲染逐字相等)双层成立:变体行期望 hash 对不上自然出局,真根与
    # 行数/行序无关(按版本精确匹配、无行数窗口,大量同版本变体行也压不出真根);
    # 同 (版本, hash) 的 provider/model 变体根行全收集(不同文本 → 不同 fingerprint,
    # 逐个作根尝试)。走查总量由 _V1_CHAIN_WALK_RENDER_BUDGET 统一封顶。
    m0_rows = rows_by_module.get("m0_structure") or []
    render_budget = [_V1_CHAIN_WALK_RENDER_BUDGET]
    non_m0_deps = tuple(
        m for m in deps if m != "m0_structure")
    m0_versions = sorted(
        {key.prompt_version for key, _, _ in m0_rows}, reverse=True)
    # M0 根渲染**不进渲染预算**:根渲染按版本每请求至多一次、不受分支数放大,
    # 由 _V1_CHAIN_MAX_VERSION_PROBES 封顶;预算只盖「分支乘法」面(非 M0 版本渲染 ×
    # 分支前缀 + 叶子渲染)
    for m0_version in m0_versions[:_V1_CHAIN_MAX_VERSION_PROBES]:
        m0_expected = await run_in_threadpool(
            _render_v1_upstream_prompt_hash,
            "m0_structure", chart, {}, source_language, m0_version,
        )
        if m0_expected is None:
            continue
        for _, m0_text, _ in await run_in_threadpool(
                _match_exact_v1_rows,
                m0_rows, m0_version, m0_expected, ""):
            m0_out = _extract_v1_output(m0_text)
            fingerprint = (
                m0_out.get("structure_fingerprint") if m0_out else None)
            if not isinstance(fingerprint, str) or not fingerprint:
                continue  # 坏根行剪枝(M0 输出缺 fingerprint)
            parent_hash = _hash_parent_fingerprint(fingerprint)
            verified: dict[str, str] = {"structure_fingerprint": fingerprint}
            for name in ("main_axis", "core_loop"):
                value = _canonical_chain_value(
                    m0_out.get(name)) if m0_out else None
                if value is not None:
                    verified[name] = value

            # 非 M0 上游:逐层枚举全部 hash 匹配行(变体回溯),**异步生成器边生成边
            # 核验**——首条通过即停止迭代(aclosing 显式关闭挂起的生成器):无变体时只
            # 枚举首条路径,后段分支的枚举渲染不先于首条核验吃预算。
            # 每条核验分支各做一次完整源键精确比对;首分支 = 逐层首匹配序,无变体并存
            # 的链行为不变。叶子源键渲染与枚举重渲染同级别 CPU(translate_context +
            # render + sha256),进同一渲染预算——分支数最坏 8^4 量级,不封顶则预算只盖
            # 住枚举半边。
            async with aclosing(_iter_v1_chain_branches(
                    non_m0_deps, rows_by_module, chart, source_language,
                    parent_hash, verified, render_budget)) as branches:
                async for branch_verified in branches:
                    if render_budget[0] <= 0:
                        break
                    render_budget[0] -= 1
                    # 源键 = 与生成同一代码路径(_prepare_prompt_and_key,含规范化 +
                    # user_input_hash),链字段/parent_fingerprint 换成源语言已核验值。
                    source_context = dict(req.context)
                    for name in V1_CHAIN_PRODUCER:
                        if name in branch_verified:
                            source_context[name] = branch_verified[name]
                    source_req = req.model_copy(update={
                        "context": source_context,
                        "parent_fingerprint": fingerprint,
                    })
                    # 纯 CPU(校验 + 渲染 + hash),放线程池(与行读取/版本重渲染同款;
                    # 源键渲染是本函数最重的一步)。
                    try:
                        source_prepared = await run_in_threadpool(
                            _prepare_prompt_and_key,
                            source_req, source_language, request_id, start,
                            ai_client)
                    except InvalidInputError as e:
                        # 该分支的链字段值过不了 context 校验:输出字段长度在**生成侧**
                        # 从不校验(上限只拦下游模块的 context),变体 LLM 输出的超长字段
                        # (如 5000 字 one_leverage)可随分支进叶子的 validate_context(对额外
                        # key 全量长度扫描)抛 InvalidInputError——该分支不可能重建出任何
                        # 真实生成键,跳过续试下一分支(→ 409 自愈路径保留;否则单个毒化
                        # 变体把整个走查钉死在 42x,且回溯走不到后面的合法分支)。其它异常
                        # 族(KeyError/FileNotFoundError 等基建/配置错)与分支内容无关,仍
                        # 上抛——伪装成 409 会掩盖真故障。
                        elapsed_ms = (time.perf_counter() - start) * 1000
                        logger.warning(
                            "interpret.translate.chain_branch_invalid "
                            "elapsed_ms=%.1f request_id=%s module=%s error=%r",
                            elapsed_ms, request_id, req.module, e,
                        )
                        continue
                    try:
                        source_verified = await run_in_threadpool(
                            cache.has_interpretation_exact,
                            req.content_hash, req.module, current_version,
                            source_language, source_interpretation,
                            source_prepared.cache_key.prompt_hash,
                            parent_hash,
                            source_prepared.cache_key.user_input_hash,
                            target_date_iso,
                        )
                    except Exception as e:
                        elapsed_ms = (time.perf_counter() - start) * 1000
                        logger.exception(
                            "interpret.translate.source_verify_failed elapsed_ms=%.1f "
                            "%s error=%r", elapsed_ms, source_prepared.log_ctx, e,
                        )
                        raise InterpretationCacheError(
                            f"后端原文核验读失败({type(e).__name__}): {e}") from e
                    if source_verified:
                        return True
    return False
