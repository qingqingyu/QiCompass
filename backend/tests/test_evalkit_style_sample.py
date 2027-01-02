"""evalkit 风格采样(evalkit/style_sample.py)单测——去 AI 味的「采样」(plan S2)。

锁六件事(plan S2 硬约束):① prompt 与线上逐字节相同(合盘走 /api/interpret 的组装链、
问事走端点实际发给 LLM 的那份);② 生成 → 检测 → 落盘的整条路在假 client 下跑通,
响应缓存命中不重烧、解析失败记 error 行不静默;③ --compare 版本相同告警;④ --blind 不泄露
版本 / run 信息且种子可复现;⑤ 问事固定「今日解读」按盘给的十神 = daily_context 的 day_relation,
且只写盘面倾向、不含建议句;⑥ 合盘输出章数 ≠ 模板要求(免费 2 / 付费 4)时 report.md /
meta.json / CLI / --compare 都醒目警告(不改退出码),预期章数钉到模板文件。全程零 API 调用。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from evalkit import style_sample
from evalkit.checks.style import COMPAT_MODULES, LANGUAGES, lint_text
from evalkit.style_fixtures import (
    ASK_CHARTS,
    ASK_INTERPRETATION,
    ASK_QUESTIONS,
    ASK_TARGET_DATE,
    COMPAT_PAIRS,
    FIXTURES_HASH,
    NAME_A,
    NAME_B,
    build_cases,
    birth_request,
)
from evalkit.style_sample import (
    STYLE_MODULES,
    CompareResult,
    compare_runs,
    format_compare,
    lint_fixed_samples,
    load_run,
    main,
    normalize_languages,
    prepare_prompt,
    run_sample,
    write_blind,
)
from app.ai.prompts import PROMPT_VERSIONS
from app.config import resolve_temperature
from app.context_assembler import chart_payload, compute_chart
from app.core.tz_resolution import resolve_wall_time
from app.engine.compatibility import compute_compatibility
from app.errors import AIProviderError
from app.models.compatibility import CompatibilityRequest, PersonBInput

@pytest.fixture(scope="module", autouse=True)
def _memoized_prompts():
    """整个文件共用同一份已组装的 prompt:排盘约 0.3s / 条,二十来轮 run_sample 各自重组装
    会把这个单测文件拖到两分半;同一会话内 prompt 是确定的,组装一次就够。要让组装失败的
    用例自行 monkeypatch 覆盖 prepare_prompt。"""
    real = style_sample.prepare_prompt
    cache: dict = {}

    def cached(case):
        if case not in cache:
            cache[case] = real(case)
        return cache[case]

    style_sample.prepare_prompt = cached
    yield
    style_sample.prepare_prompt = real


# ---------- 假 client / 假 router(零 API)----------

_COMPAT_TEXT = (
    "第一章 基础相处模式\n\n"
    "你丁火旺，表达直接；阿青庚金弱，话到嘴边先掂量。留半天缓冲，她的真实意思才出得来。\n\n"
    "第二章 互补与冲突总览\n\n"
    "五行互补佳。\n"
)
_COMPAT_TEXT_B = (
    "第一章 基础相处模式\n\n"
    "两个人平时各忙各的，周末才会一起吃饭。她习惯先把话说完，再听他的意见。\n\n"
    "第二章 互补与冲突总览\n\n"
    "日主相生。\n"
)
# 付费假文本 4 章(与模板章数一致;章数不符会被 chapter_anomalies 点名)
_COMPAT_TEXT_PAID = (
    "第一章 五行共振\n\n"
    "你丁火旺，表达直接；阿青庚金弱，话到嘴边先掂量。留半天缓冲，她的真实意思才出得来。\n\n"
    "第二章 合作事业\n\n分工自然。\n\n"
    "第三章 财运合拍\n\n账目清楚。\n\n"
    "第四章 流年同步\n\n同步走强。\n"
)
# 只有 1 章:免费 / 付费都判章数不符
_ONE_CHAPTER_TEXT = "第一章 基础相处模式\n\n五行互补佳。\n"
_ASK_JSON = json.dumps({
    "answer": "宜午前开口。先说结论，再谈条件。",
    "follow_up_suggestions": ["几点开口最稳？"]}, ensure_ascii=False)


class _FakeClient:
    def __init__(self, responses: dict[str, str], *, error_for: dict[str, Exception] | None = None,
                 provider: str = "fake", model: str = "fake-model"):
        self.responses = responses
        self.error_for = error_for or {}
        self.provider = provider
        self.model = model
        self.calls: list[tuple[str, float, str | None]] = []

    async def interpret(self, prompt: str, *, temperature: float = 0.6,
                        module: str | None = None) -> str:
        self.calls.append((prompt, temperature, module))
        if module in self.error_for:
            raise self.error_for[module]
        return self.responses[module]


class _FakeRouter:
    def __init__(self, client: _FakeClient):
        self.client = client
        self.requested: list[str] = []

    def client_for(self, module: str):
        self.requested.append(module)
        return self.client


def _fake_router(*, compat: str = _COMPAT_TEXT, compat_paid: str = _COMPAT_TEXT_PAID,
                 ask: str = _ASK_JSON,
                 error_for: dict[str, Exception] | None = None) -> _FakeRouter:
    return _FakeRouter(_FakeClient(
        {"compatibility_free": compat, "compatibility_paid": compat_paid, "daily_ask": ask},
        error_for=error_for))


async def _run(tmp_path: Path, router, **overrides) -> dict:
    return await run_sample(languages=["zh"], runs_dir=tmp_path, router=router, **overrides)


_RUN_DIR_RE = re.compile(r"^\d{8}T\d{6}Z_compatibility_free=\d+,compatibility_paid=\d+,daily_ask=\d+$")


# ===== 用例(style_fixtures)=====


def test_build_cases_zh_is_24_calls_with_stable_ids():
    cases = build_cases(["zh"])
    assert len(cases) == 24
    assert [c.case_id for c in cases] == (
        [f"compat_{tier}_{i:02d}" for i in range(1, 7) for tier in ("free", "paid")]
        + [f"ask_{n:02d}" for n in range(1, 13)])
    assert sum(c.module == "compatibility_free" for c in cases) == 6
    assert sum(c.module == "compatibility_paid" for c in cases) == 6
    assert sum(c.module == "daily_ask" for c in cases) == 12
    # context 轮流 general / marriage / business;化名与对数一一对应
    assert [c.context for c in cases if c.module == "compatibility_free"] == [
        p[2] for p in COMPAT_PAIRS]
    assert [c.name_b for c in cases if c.module == "compatibility_paid"] == list(NAME_B)
    # 三语用例一一对应(只换语言)
    ids = {lang: [c.case_id for c in build_cases([lang])] for lang in ("zh", "zh-hant", "en")}
    assert ids["zh"] == ids["zh-hant"] == ids["en"]
    assert len(build_cases(["zh", "zh-hant", "en"])) == 72
    assert len({c.question for c in cases if c.module == "daily_ask"}) == len(ASK_QUESTIONS["zh"])


def test_fixtures_hash_is_stable_and_tracks_spec():
    from evalkit import style_fixtures

    assert re.fullmatch(r"[0-9a-f]{64}", FIXTURES_HASH)
    assert FIXTURES_HASH == style_sample.FIXTURES_HASH
    # 凡会改变 prompt 的规格都进 hash:改任何一项 → hash 变(排盘时区也在内)
    spec = dict(style_fixtures._SPEC, birth_timezone="Asia/Tokyo")
    canonical = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() != FIXTURES_HASH
    assert style_fixtures._SPEC["birth_timezone"] == style_fixtures.BIRTH_TIMEZONE
    assert style_fixtures.birth_request(0).timezone == style_fixtures.BIRTH_TIMEZONE
    # 「今日解读」按盘三段都在 hash 里(JSON 键转字符串):改任何一段文案 = 换用例,
    # --blind 拒绝与旧 run 配对、--compare 报「用例 hash 不同」
    interpretations = style_fixtures._SPEC["ask_interpretation"]
    assert interpretations == {str(c): ASK_INTERPRETATION[c] for c in ASK_CHARTS}
    for chart in ASK_CHARTS:
        tweaked = dict(style_fixtures._SPEC, ask_interpretation={
            **interpretations, str(chart): {**interpretations[str(chart)], "zh": "改了一段"}})
        canonical = json.dumps(tweaked, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() != FIXTURES_HASH, chart


def test_scope_is_single_sourced_from_the_ruler():
    """采样范围 = 尺子的模块 / 语言集合(各处只认 checks.style 那一份)。"""
    from evalkit.checks.style import LANGUAGES as RULER_LANGUAGES, MODULES as RULER_MODULES
    from evalkit.style_fixtures import LANGUAGES as FIXTURE_LANGUAGES

    assert STYLE_MODULES == RULER_MODULES == ("compatibility_free", "compatibility_paid", "daily_ask")
    assert FIXTURE_LANGUAGES is RULER_LANGUAGES


def test_build_cases_and_birth_request_reject_bad_input():
    with pytest.raises(ValueError, match="非法值"):
        build_cases(["zh", "ja"])
    with pytest.raises(ValueError, match="不是普通盘"):
        birth_request(15)   # cases.CASES[15] 起是专旺 / 从格盘


# 十神名(zh;与 engine 的 day_relation 取值同字面)
_TEN_GODS_ZH = ("比肩", "劫财", "食神", "伤官", "偏财", "正财", "七杀", "正官", "偏印", "正印")


def _advice_markers(text: str, language: str) -> list[str]:
    """固定文本逐句过尺子的 S-ADV 词表(句首锚定的条目按句生效;尺子本身只看段末句,
    这里看每一句——固定文本任何位置都不该出现尺子认的建议标记)。

    只认词表:不带标记的祈使句(「一件件做完」这种)机器认不出来,靠人读——2026-12-22 用变异
    验证过:把它放回文案,这个扫描不红。"""
    from evalkit.checks.style import WORD_TABLE, split_sentences

    hits = []
    for sentence in split_sentences(text):
        hits += [m.group(0) for pattern in WORD_TABLE[(language, "adv")]
                 for m in pattern.regex.finditer(sentence)]
    return hits


@pytest.mark.parametrize("chart", ASK_CHARTS)
def test_ask_interpretation_matches_day_relation(chart):
    """固定「今日解读」开头的十神 = daily_context 对 ASK_TARGET_DATE 算出的 day_relation(三语)。

    此前写死「比肩当值」,而三盘实际是 正财 / 正财 / 七杀——同一份 prompt 里「流日对日主关系:正财」
    与「今日解读:比肩当值」自相矛盾(prompt 还规定解读里的盘面判断不得推翻),模型两头都引用。
    换日期 / 换盘 / 改文案任一处,这里直接红;那时按新算出的 day_relation 重写 fixtures 里的
    那几段,别改断言。"""
    from app.context_assembler import daily_context
    from app.engine.term_translations import TERM_TRANSLATIONS

    ctx = daily_context(result=compute_chart(birth_request(chart)), target_date=ASK_TARGET_DATE)
    relation = ctx["day_relation"]
    texts = ASK_INTERPRETATION[chart]
    assert texts["zh"].startswith(f"{relation}当值"), (chart, relation, texts["zh"])
    assert texts["zh-hant"].startswith(f"{TERM_TRANSLATIONS['zh-hant'][relation]}當值")
    assert texts["en"].startswith(f"{TERM_TRANSLATIONS['en'][relation]} leads today")
    assert set(texts) == set(LANGUAGES)
    # 文案里不得混进别的十神(否则模型又多了一个可引用的「今日关系」)——三语都查,
    # zh-hant / en 按 prompt 里实际渲染的译名(「流日對日主關係：正財」/ "Relationship to Day Master: Direct Wealth")
    tables = {"zh": {name: name for name in _TEN_GODS_ZH},
              "zh-hant": TERM_TRANSLATIONS["zh-hant"], "en": TERM_TRANSLATIONS["en"]}
    for language, text in texts.items():
        others = [name for name in _TEN_GODS_ZH if name != relation and tables[language][name] in text]
        assert not others, f"chart {chart} 的 {language} 文案含其它十神 {others}(day_relation={relation})"


@pytest.mark.parametrize("chart", ASK_CHARTS)
def test_ask_interpretation_is_plain_descriptive_text(chart):
    """固定「今日解读」只写盘面倾向(style_fixtures.ASK_INTERPRETATION 的注释):不示范建议句、不带对仗、
    不以短句收尾、zh-hant 槽不含简体专属字形——它进 prompt,模型会跟着它的措辞走。十神是否正确由
    test_ask_interpretation_matches_day_relation 管;这里红了是文风,不是 day_relation 算错。"""
    from tests.test_i18n import _SIMPLIFIED_ONLY_SAMPLE     # 抽样集与模板守护同一份

    texts = ASK_INTERPRETATION[chart]
    for language, text in texts.items():
        # 任何一句都不得命中尺子的建议词(尺子的 S-ADV 指标只看段末句,这里逐句扫更严;
        # 不带标记的祈使句机器认不出,改文案时人读一遍)
        assert not _advice_markers(text, language), (chart, language, _advice_markers(text, language))
        # 不带对仗、不以短句收尾:S-PAR / S-PUNCH 对问事同样计(「精力偏稳，午前最顺」这种 4+4 会中 S-PAR)
        report = lint_text(text, language=language, module="daily_ask")
        assert report.metric("S-PAR").count == 0, (chart, language, text, report.metric("S-PAR").hits)
        assert report.metric("S-PUNCH").count == 0, (chart, language, text, report.metric("S-PUNCH").hits)
    # zh-hant 槽里不得敲进简体专属字形(换日期重写文案时最常见的错:把「正財」写成「正财」)
    assert not set(texts["zh-hant"]) & _SIMPLIFIED_ONLY_SAMPLE, (
        chart, sorted(set(texts["zh-hant"]) & _SIMPLIFIED_ONLY_SAMPLE))


async def test_chapter_count_mismatch_warns_everywhere(tmp_path, capsys):
    """合盘输出章数 ≠ 模板要求(免费 2 / 付费 4)→ report.md 顶部、meta.json、CLI 汇总都醒目警告。"""
    summary = await _run(tmp_path, _fake_router(compat=_ONE_CHAPTER_TEXT,
                                                compat_paid=_ONE_CHAPTER_TEXT))
    assert summary["error"] == 0, "章数不符只是警告,不算失败"
    anomalous = {(a.case_id, a.module, a.chapter_count, a.expected)
                 for a in summary["chapter_anomalies"]}
    assert anomalous == {
        *{(f"compat_free_{i:02d}", "compatibility_free", 1, 2) for i in range(1, 7)},
        *{(f"compat_paid_{i:02d}", "compatibility_paid", 1, 4) for i in range(1, 7)},
    }
    run_dir = tmp_path / summary["run_id"]
    report = (run_dir / "report.md").read_text(encoding="utf-8")
    # 警告块紧跟标题(在「## 汇总」之前),点名每一条
    assert report.index("章数不符") < report.index("## 汇总") and report.index("章数不符") < 400
    assert "有 12 条合盘输出章数不符" in report
    assert "`compat_free_01`(zh):合盘免费解析出 1 章,应为 2 章" in report
    assert "`compat_paid_06`(zh):合盘付费解析出 1 章,应为 4 章" in report
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    assert len(meta["chapter_anomalies"]) == 12
    assert style_sample._print_summary(summary) == 0
    out = capsys.readouterr().out
    assert "⚠️" in out and "有 12 条合盘输出章数不符" in out and "compat_paid_06" in out
    assert out.index("章数不符") < out.index("| 指标 |"), "CLI 警告须在汇总表之前(与 report.md 同口径)"


def test_chapter_anomalies_both_directions_and_skips_ask():
    """章数少 / 多都算不符;问事没有章一律跳过;预期章数只认尺子的合盘模块集合。"""
    items = [("compat_free_01", "compatibility_free", "zh", 1),     # 少
             ("compat_free_02", "compatibility_free", "zh", 2),     # 对
             ("compat_paid_01", "compatibility_paid", "en", 5),     # 多
             ("compat_paid_02", "compatibility_paid", "en", 4),     # 对
             ("ask_01", "daily_ask", "zh", 0), ("ask_02", "daily_ask", "zh", 1)]
    anomalies = style_sample.chapter_anomalies(items)
    assert [(a.case_id, a.module, a.language, a.chapter_count, a.expected) for a in anomalies] == [
        ("compat_free_01", "compatibility_free", "zh", 1, 2),
        ("compat_paid_01", "compatibility_paid", "en", 5, 4)]
    assert anomalies[0].describe() == "`compat_free_01`(zh):合盘免费解析出 1 章,应为 2 章"
    assert style_sample.chapter_anomalies([]) == ()
    assert set(style_sample.EXPECTED_CHAPTERS) == set(COMPAT_MODULES)


def test_expected_chapters_match_templates():
    """EXPECTED_CHAPTERS(免费 2 / 付费 4)手抄自模板的写作要求——钉到三语现役模板「格式」一节里
    单独成行的章标题,模板 bump 改了章数而这里没跟上,先红(否则整列合盘都会被误报章数不符)。"""
    from app.ai.prompts import PROMPTS_DIR, PROMPT_VERSIONS

    heading = re.compile(r"^(?:第[一二三四五六七八九十]+章|Chapter \d+) [^：:\n]+$", re.M)
    for module, expected in style_sample.EXPECTED_CHAPTERS.items():
        for language in ("zh", "zh-hant", "en"):
            path = PROMPTS_DIR / language / f"{module}_v{PROMPT_VERSIONS[module]}.md"
            titles = heading.findall(path.read_text(encoding="utf-8"))
            assert len(titles) == expected, (module, language, path, titles)


async def test_no_chapter_warning_when_counts_match(tmp_path, capsys):
    summary = await _run(tmp_path, _fake_router())
    assert summary["chapter_anomalies"] == ()
    run_dir = tmp_path / summary["run_id"]
    report = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "章数不符" not in report and "⚠️" not in report
    assert report.startswith("# 去 AI 味风格采样报告\n\n- run:")      # 没有警告块时不多出空行
    assert json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))["chapter_anomalies"] == []
    out = capsys.readouterr().out
    assert "章数不符" not in out and "⚠️" not in out


async def test_compare_warns_on_chapter_count_mismatch(tmp_path):
    run_a = await _run(tmp_path, _fake_router())
    run_b = await _run(tmp_path, _fake_router(compat=_ONE_CHAPTER_TEXT,
                                               compat_paid=_ONE_CHAPTER_TEXT), no_cache=True)
    result = compare_runs(run_a["run_id"], run_b["run_id"], runs_dir=tmp_path)
    assert result.chapter_anomalies_a == () and len(result.chapter_anomalies_b) == 12
    text = format_compare(result)
    assert "B(改后):有 12 条合盘输出章数不符" in text and "A(基线):有" not in text
    assert "compat_free_01" in text and "应为 2 章" in text
    assert "(合盘免费应 2 章 / 合盘付费应 4 章)" in text      # 预期章数从 EXPECTED_CHAPTERS 来
    assert text.index("章数不符") < text.index("== 合盘免费·zh =="), "警告须在指标表之前"
    # 反向:A 是坏的那一侧
    reversed_text = format_compare(compare_runs(run_b["run_id"], run_a["run_id"], runs_dir=tmp_path))
    assert "A(基线):有 12 条合盘输出章数不符" in reversed_text and "B(改后):有" not in reversed_text
    # 2026-12-22 之前的老 run 没有 meta.chapter_anomalies:退回从 metrics.json 的 per_item 现算,照样警告
    meta_path = tmp_path / run_b["run_id"] / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    del meta["chapter_anomalies"]
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    legacy = compare_runs(run_a["run_id"], run_b["run_id"], runs_dir=tmp_path)
    assert len(legacy.chapter_anomalies_b) == 12
    assert legacy.chapter_anomalies_b[0].describe() == result.chapter_anomalies_b[0].describe()


async def test_compare_warns_both_sides_separately(tmp_path):
    """两侧都有章数不符 → A / B 各一块、各点各的条目;多章(免费出 4 章)同样算不符。"""
    over = _fake_router(compat=_COMPAT_TEXT_PAID)       # 免费 4 章(应 2);付费正常
    run_a = await _run(tmp_path, over)
    run_b = await _run(tmp_path, _fake_router(compat=_ONE_CHAPTER_TEXT,
                                               compat_paid=_ONE_CHAPTER_TEXT), no_cache=True)
    result = compare_runs(run_a["run_id"], run_b["run_id"], runs_dir=tmp_path)
    assert {(a.case_id, a.chapter_count, a.expected) for a in result.chapter_anomalies_a} == {
        (f"compat_free_{i:02d}", 4, 2) for i in range(1, 7)}
    assert len(result.chapter_anomalies_b) == 12
    text = format_compare(result)
    assert "A(基线):有 6 条合盘输出章数不符" in text and "B(改后):有 12 条合盘输出章数不符" in text
    assert "合盘免费解析出 4 章,应为 2 章" in text
    assert text.index("A(基线):有") < text.index("B(改后):有") < text.index("== 合盘免费·zh ==")
    # A 侧的 6 条逐条列出,且不含付费条目
    block_a = text[text.index("A(基线):有"):text.index("B(改后):有")]
    assert block_a.count("`compat_free_") == 6 and "compat_paid" not in block_a
    assert "\n\n\n" not in text                                   # 有警告时也没有多余空行


async def test_compare_clean_runs_have_no_blank_warning_slot(tmp_path):
    """两侧章数都正常:对比输出里没有章数警告块,也不留「空的一块」
    (2026-12-22 真实基线对比实测多出两个空行);唯一的 ⚠️ 是「模板版本完全相同」。"""
    run_a, run_b = await _two_runs(tmp_path)
    text = format_compare(compare_runs(run_a, run_b, runs_dir=tmp_path))
    assert "章数不符" not in text
    assert "\n\n\n" not in text
    assert text.count("⚠️") == 1 and "模板版本完全相同" in text


async def test_anomaly_readers_fail_loud_on_bad_shapes(tmp_path, capsys):
    """章数异常的两条读路径形状不对都显式 RuntimeError(不静默当 0 条 / 0 章),CLI 退出码 2:
    meta.chapter_anomalies 不是列表 / 条目不是 dict / 章数不是整数;
    老 run 退回 per_item 时条目缺 report.chapter_count / 章数是字符串。"""
    run_a = await _run(tmp_path, _fake_router())
    run_b = await _run(tmp_path, _fake_router(), no_cache=True)
    run_dir = tmp_path / run_b["run_id"]

    def compare() -> CompareResult:
        return compare_runs(run_a["run_id"], run_b["run_id"], runs_dir=tmp_path)

    _rewrite_meta(run_dir, chapter_anomalies={"not": "a list"})
    with pytest.raises(RuntimeError, match="chapter_anomalies 不是列表"):
        compare()
    _rewrite_meta(run_dir, chapter_anomalies=["compat_free_01"])
    with pytest.raises(RuntimeError, match="条目形状不对"):
        compare()
    _rewrite_meta(run_dir, chapter_anomalies=[{
        "case_id": "compat_free_01", "module": "compatibility_free", "language": "zh",
        "chapter_count": "1", "expected": 2}])
    with pytest.raises(RuntimeError, match="chapter_count:章数不是整数:'1'"):
        compare()
    # 老 run(没有 meta.chapter_anomalies)退回 metrics.json 的 per_item
    _rewrite_meta(run_dir, chapter_anomalies=None)
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    missing = json.loads(json.dumps(metrics))
    del missing["per_item"][0]["report"]["chapter_count"]
    (run_dir / "metrics.json").write_text(json.dumps(missing, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RuntimeError, match="per_item 条目形状不对"):
        compare()
    string_count = json.loads(json.dumps(metrics))
    string_count["per_item"][0]["report"]["chapter_count"] = "2"
    (run_dir / "metrics.json").write_text(json.dumps(string_count, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"per_item\['compat_free_01'\]\.report\.chapter_count:章数不是整数"):
        compare()
    assert _main(["--compare", run_a["run_id"], run_b["run_id"], "--runs-dir", str(tmp_path)]) == 2
    assert "章数不是整数" in capsys.readouterr().out


def test_prepare_prompt_names_the_chart_missing_interpretation():
    """往 ASK_CHARTS 加盘却没给固定「今日解读」:点名缺哪一段(不丢裸 KeyError),花钱前整轮停。"""
    from evalkit.style_fixtures import SampleCase

    case = SampleCase("ask_x", "daily_ask", "zh", "坏用例", chart=7, question="？")
    with pytest.raises(ValueError, match=r"CASES\[7\] 没有固定「今日解读」.*只给了盘 \[2, 9, 11\]"):
        style_sample.prepare_prompt(case)
    # 有这段但没有该语言版:同样点名
    with pytest.raises(ValueError, match=r"CASES\[2\] 的固定「今日解读」没有 ja 版.*只给了 \['en', 'zh', 'zh-hant'\]"):
        style_sample.prepare_prompt(SampleCase("ask_x", "daily_ask", "ja", "坏用例", chart=2, question="？"))


def test_normalize_languages_dedupes_and_rejects():
    assert normalize_languages(["zh", "en", "zh"]) == ("zh", "en")
    with pytest.raises(ValueError, match="非法值"):
        normalize_languages(["zh_cn"])
    with pytest.raises(ValueError, match="不能为空"):
        normalize_languages([])


# ===== ① prompt 与线上逐字节相同 =====


def _with_offset(req):
    offset = resolve_wall_time(req.birth_datetime, req.timezone).utc_offset_seconds
    return req.model_copy(update={"utc_offset_seconds": offset})


async def test_compat_prompt_equals_production_interpret_path():
    """采样脚本渲染的合盘 prompt = /api/interpret 走 resolve_server_context +
    _prepare_prompt_and_key 发给 LLM 的那一份(三语各抽一对)。"""
    from app.api.interpret.prompt_prep import _prepare_prompt_and_key
    from app.api.interpret.server_context import resolve_server_context
    from app.models.interpret import InterpretRequest

    class _Client:
        provider, model = "mock", "mock-model"

    for language in ("zh", "zh-hant", "en"):
        case = next(c for c in build_cases([language]) if c.case_id == "compat_paid_03")
        req_a, req_b = (birth_request(i) for i in case.pair)
        comp = compute_compatibility(req=CompatibilityRequest(
            person_a_hash=compute_chart(req_a)["content_hash"],
            person_b=PersonBInput(**req_b.model_dump(include={
                "birth_datetime", "timezone", "gender", "longitude", "latitude",
                "place_name", "geoname_id", "zi_hour_rule"})),
            chart_payload_a=chart_payload(compute_chart(req_a)), context=case.context))
        request = InterpretRequest(
            content_hash=comp.compatibility_hash, module=case.module,
            birth=_with_offset(req_a), birth_b=_with_offset(req_b),
            compat_context=case.context, name_a=NAME_A[language],
            name_b=case.name_b, user_local_id="u")
        resolved = await resolve_server_context(request, language, None)
        production = _prepare_prompt_and_key(resolved, language, "rid", 0.0, _Client())
        prepared = prepare_prompt(case)
        assert prepared.prompt == production.prompt, language
        assert prepared.prompt_version == PROMPT_VERSIONS[case.module]
        assert re.fullmatch(r"[0-9a-f]{64}", prepared.prompt_sha256)


@pytest.fixture
async def ask_client(tmp_path):
    """镜像 test_daily_ask_api.ask_client:替换 ask 全家桶 state 的 ASGI client。"""
    from httpx import ASGITransport, AsyncClient

    from app.ask.service import AskGrantService
    from app.ask.store import AskCreditsStore
    from app.main import app
    from tests.fixtures.mock_ai import MockAIClient

    ask_store = AskCreditsStore(str(tmp_path / "test_ask.db"))
    ask_store.init_schema()
    ai = MockAIClient(_ASK_JSON)
    saved = {k: getattr(app.state, k, None) for k in (
        "ask_store", "ask_grant_service", "devicecheck_client", "ai_client")}
    app.state.ask_store = ask_store
    app.state.ask_grant_service = AskGrantService(ask_store, None)
    app.state.devicecheck_client = None
    app.state.ai_client = ai
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac, ai
    finally:
        for k, v in saved.items():
            setattr(app.state, k, v)


async def test_ask_prompt_equals_what_the_endpoint_sends(ask_client):
    """端点实际发给 LLM 的 prompt = prepare_prompt 对同一用例渲染的那一份。"""
    ac, ai = ask_client
    case = next(c for c in build_cases(["zh"]) if c.case_id == "ask_01")
    req = _with_offset(birth_request(case.chart))
    resp = await ac.post("/api/bazi/daily-ask", json={
        "content_hash": compute_chart(birth_request(case.chart))["content_hash"],
        "birth": json.loads(req.model_dump_json()),
        "target_date": ASK_TARGET_DATE.isoformat(), "user_local_id": "ulid-style-1",
        "question": case.question, "history": [],
        "daily_interpretation": ASK_INTERPRETATION[case.chart]["zh"],
    })
    assert resp.status_code == 200, resp.text
    assert ai.last_prompt == prepare_prompt(case).prompt
    assert "（无）" in ai.last_prompt            # 单轮无上文:端点同一个函数的产物
    assert ASK_INTERPRETATION[case.chart]["zh"] in ai.last_prompt
    # 端点实际发出的温度 = 采样传的 resolve_temperature("daily_ask")(端点不传、吃协议默认值)
    assert ai.last_temperature == resolve_temperature("daily_ask")


def test_prepare_prompt_rejects_incomplete_case():
    from evalkit.style_fixtures import SampleCase

    with pytest.raises(ValueError, match="字段不全"):
        prepare_prompt(SampleCase("x", "compatibility_free", "zh", "坏用例"))
    with pytest.raises(ValueError, match="字段不全"):
        prepare_prompt(SampleCase("x", "daily_ask", "zh", "坏用例"))
    with pytest.raises(ValueError, match="不在风格采样范围"):
        prepare_prompt(SampleCase("x", "daily_fortune", "zh", "坏用例"))
    # 合盘缺 name_b:后置处理 / lint 两处都显式失败,不用占位称呼掩盖坏用例
    bad = SampleCase("x", "compatibility_free", "zh", "坏用例", pair=(0, 7), context="general")
    with pytest.raises(ValueError, match="字段不全"):
        style_sample.parsed_text(bad, "正文")
    with pytest.raises(ValueError, match="字段不全"):
        style_sample.lint_names(bad)


def test_sampling_temperature_is_what_production_sends():
    """plan 硬约束 2「与线上同一个温度」的锚点。

    合盘:线上 routes.py 与采样都传 resolve_temperature(module)(run 路径另有断言)。
    问事:线上端点那次 interpret **不传** temperature,吃 AIClient.interpret 协议的默认值;
    采样按 plan 传 resolve_temperature("daily_ask")。今天两者都是 0.6——哪天注册表改了
    问事温度而端点没跟着传,这条会红:届时要么端点补传,要么知道采样与线上不同温
    (端点实际发出的温度另由 test_ask_prompt_equals_what_the_endpoint_sends 直接抓)。
    """
    import inspect

    from app.ai.client import AIClient

    default_temperature = inspect.signature(AIClient.interpret).parameters["temperature"].default
    assert resolve_temperature("daily_ask") == default_temperature


def test_build_production_router_mirrors_production_routes(monkeypatch):
    """路由清单复用 ai_selfcheck:默认路由兜底、AI_ROUTE_N 的模块精确映射、翻译跟源模块。"""
    from app import ai_selfcheck
    from app.ai.router import AIClientRouter

    class _Client:
        def __init__(self, tag: str):
            self.provider, self.model = "fake", tag

    def fake_build(probe):
        return _Client(f"{probe.provider}/{probe.model}")

    monkeypatch.setattr(ai_selfcheck, "collect_routes", lambda: [
        ai_selfcheck.RouteProbe(
            labels=("默认路由",), provider="openai", model="default", base_url=None,
            api_key="k", key_envs=("OPENAI_API_KEY",), modules=("全部模块",)),
        ai_selfcheck.RouteProbe(
            labels=("AI_ROUTE_1",), provider="openai", model="route1", base_url=None,
            api_key="k1", key_envs=("AI_ROUTE_1_API_KEY",),
            modules=("compatibility_paid", "daily_ask")),
    ])
    monkeypatch.setattr(ai_selfcheck, "_build_client", fake_build)
    router = style_sample.build_production_router()
    assert isinstance(router, AIClientRouter)
    assert router.client_for("compatibility_free").model == "openai/default"   # 未分配 → 默认路由
    assert router.client_for("compatibility_paid").model == "openai/route1"
    assert router.client_for("daily_ask").model == "openai/route1"
    assert router.client_for("translate:compatibility_paid").model == "openai/route1"   # 翻译跟源模块
    assert router.provider == "fake" and router.model == "openai/default"     # 默认路由身份


def test_parsed_text_applies_production_ab_label_replacement():
    """合盘正文 = 生产 _maybe_replace_ab_labels 之后的全文(中文替换 A/B 代号;en 原样)。"""
    from app.api.interpret.compat_postprocess import _maybe_replace_ab_labels

    raw = "第一章 基础相处模式\n\nA 想到就说；B 先掂量。AB 同频。H1B 不动。"
    zh = next(c for c in build_cases(["zh"]) if c.case_id == "compat_free_01")
    en = next(c for c in build_cases(["en"]) if c.case_id == "compat_free_01")
    assert style_sample.parsed_text(zh, raw) == _maybe_replace_ab_labels(raw, "你", zh.name_b, "zh")
    assert "你想到就说" in style_sample.parsed_text(zh, raw)
    assert f"{zh.name_b}先掂量" in style_sample.parsed_text(zh, raw)
    assert "AB 同频" in style_sample.parsed_text(zh, raw)                 # 非独立代号不动
    assert style_sample.parsed_text(en, raw) == raw                       # en 不做代号替换
    assert style_sample.lint_names(zh) == ("你", zh.name_b)
    ask = next(c for c in build_cases(["zh"]) if c.case_id == "ask_01")
    assert style_sample.lint_names(ask) == ()


# ===== ② 生成 → 检测 → 落盘 =====


async def test_dry_run_renders_all_prompts_without_ai(tmp_path, monkeypatch):
    monkeypatch.setattr(style_sample, "build_production_router",
                        lambda: pytest.fail("dry-run 不得构造真实路由"))
    summary = await run_sample(languages=["zh"], dry_run=True, runs_dir=tmp_path)
    assert summary["dry_run"] and summary["prompt_count"] == 24
    assert summary["prompt_versions"] == {m: PROMPT_VERSIONS[m] for m in STYLE_MODULES}
    names = {item["name"] for item in summary["sample_lints"]}
    assert any("截图原文" in n for n in names)
    assert not any(p.is_dir() for p in tmp_path.iterdir())      # dry-run 不落盘
    assert (await run_sample(dry_run=True, runs_dir=tmp_path,
                             languages=["zh", "zh-hant", "en"]))["prompt_count"] == 72


def test_lint_fixed_samples_screenshot_hits_and_clean_controls():
    hits = {item["name"]: item["hits"] for item in lint_fixed_samples()}
    assert hits["截图原文(用户提供的合盘免费第一章)"]["S-ADV"] >= 3
    assert hits["参考稿(用户认可方向)"] == {}
    assert hits["平实叙述(负样本)"] == {}


async def test_real_run_writes_run_dir_and_lints(tmp_path):
    router = _fake_router()
    summary = await _run(tmp_path, router)
    run_dir = tmp_path / summary["run_id"]
    assert _RUN_DIR_RE.match(summary["run_id"])
    assert summary["total"] == 24 and summary["ok"] == 24 and summary["error"] == 0
    assert summary["api_calls"] == 24 and summary["cache_hits"] == 0
    for name in ("meta.json", "outputs.jsonl", "metrics.json", "report.md"):
        assert (run_dir / name).exists(), name
    assert len(list((run_dir / "prompts" / "zh").glob("*.txt"))) == 24
    # 生产路由口径:按模块取 client、按模块取温度、带 module 调用
    assert set(router.requested) == set(STYLE_MODULES)
    assert all(temp == resolve_temperature(module) for _, temp, module in router.client.calls)
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["prompt_versions"] == {m: PROMPT_VERSIONS[m] for m in STYLE_MODULES}
    assert meta["fixtures_hash"] == FIXTURES_HASH
    assert set(meta["models"]) == set(STYLE_MODULES)
    assert meta["models"]["daily_ask"]["temperature"] == resolve_temperature("daily_ask")
    assert meta["models"]["compatibility_free"]["effort"] == "low"
    assert meta["models"]["daily_ask"]["effort"] == "low"
    rows = [json.loads(line) for line in
            (run_dir / "outputs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 24
    ask_rows = [r for r in rows if r["module"] == "daily_ask"]
    assert all(r["text"] == "宜午前开口。先说结论，再谈条件。" for r in ask_rows)   # 取 answer
    assert all(r["raw"] == _COMPAT_TEXT and r["text"] == _COMPAT_TEXT
               for r in rows if r["module"] == "compatibility_free")
    assert all(r["raw"] == _COMPAT_TEXT_PAID and r["text"] == _COMPAT_TEXT_PAID
               for r in rows if r["module"] == "compatibility_paid")
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    assert set(metrics["by_module_language"]) == {
        "compatibility_free|zh", "compatibility_paid|zh", "daily_ask|zh"}
    free = metrics["by_module_language"]["compatibility_free|zh"]
    assert free["items"] == 6 and free["errors"] == 0
    adv = next(m for m in free["metrics"] if m["code"] == "S-ADV")
    # 6 条 × 2 段,每条 1 段建议收尾 → 6/12
    assert adv["count"] == 6 and adv["denominator"] == 12
    ask_adv = next(m for m in metrics["by_module_language"]["daily_ask|zh"]["metrics"]
                   if m["code"] == "S-ADV")
    assert ask_adv["applicable"] is False
    report = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "合盘免费·zh" in report and "留半天缓冲" in report and "## 失败条目" in report


async def test_response_cache_makes_rerun_free(tmp_path):
    router = _fake_router()
    first = await _run(tmp_path, router)
    assert len(router.client.calls) == 24
    second = await _run(tmp_path, router)
    assert second["cache_hits"] == 24 and second["api_calls"] == 0
    assert len(router.client.calls) == 24             # 一个 prompt 没重烧
    assert (tmp_path / first["run_id"]).exists() and (tmp_path / second["run_id"]).exists()
    assert first["run_id"] != second["run_id"]
    third = await _run(tmp_path, router, no_cache=True)
    assert third["cache_hits"] == 0 and len(router.client.calls) == 48


def test_cache_key_covers_provider_model_and_temperature(tmp_path):
    """同一 prompt 换供应商 / 模型 / 温度 → 不命中(重烧),不只看 prompt sha256。"""
    from evalkit.style_sample import CacheKey, cache_get, cache_put

    cache_put(CacheKey("fake", "fake-model", "x", 0.6), "r", tmp_path)
    assert cache_get(CacheKey("fake", "fake-model", "x", 0.6), tmp_path) == "r"
    assert cache_get(CacheKey("fake", "other-model", "x", 0.6), tmp_path) is None
    assert cache_get(CacheKey("fake", "fake-model", "x", 0.7), tmp_path) is None
    assert cache_get(CacheKey("anthropic", "fake-model", "x", 0.6), tmp_path) is None
    assert cache_get(CacheKey("fake", "fake-model", "y", 0.6), tmp_path) is None
    # 换思考强度 = 另一份输出,不能命中旧档;没声明强度(None)的键与加这个字段之前相同
    assert cache_get(CacheKey("fake", "fake-model", "x", 0.6, "low"), tmp_path) is None
    assert CacheKey("fake", "fake-model", "x", 0.6).digest() == hashlib.sha256(json.dumps(
        {"provider": "fake", "model": "fake-model", "prompt_sha256": "x", "temperature": 0.6},
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_corrupt_cache_file_fails_loud(tmp_path):
    from evalkit.style_sample import CacheKey, cache_get

    cache_dir = tmp_path / ".cache"
    cache_dir.mkdir()
    bad = cache_dir / f"{CacheKey('fake', 'fake-model', 'x', 0.6).digest()}.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="缓存文件损坏"):
        cache_get(CacheKey("fake", "fake-model", "x", 0.6), tmp_path)
    bad.write_text(json.dumps({"response": 42}), encoding="utf-8")   # response 非 str 同样算损坏
    with pytest.raises(RuntimeError, match="缓存文件损坏"):
        cache_get(CacheKey("fake", "fake-model", "x", 0.6), tmp_path)


async def test_api_calls_counts_only_rows_that_reached_the_provider(tmp_path):
    """缓存文件损坏的 error 行在调 API 之前就失败:不重烧、不计进 api_calls。"""
    router = _fake_router()
    await _run(tmp_path, router)
    for path in (tmp_path / ".cache").glob("*.json"):
        path.write_text("{not json", encoding="utf-8")
    summary = await _run(tmp_path, router)
    assert summary["error"] == 24 and summary["cache_hits"] == 0
    assert summary["api_calls"] == 0                    # 24 行都没发出去
    assert len(router.client.calls) == 24               # 坏缓存没被当 miss 重烧
    rows = [json.loads(line) for line in
            (tmp_path / summary["run_id"] / "outputs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(r["error"] and r["api_called"] is False for r in rows)


async def test_cached_row_that_fails_later_says_so(tmp_path, monkeypatch):
    """缓存命中后解析失败(解析口径变了):error 行点明「来自缓存、重跑不自愈」,不重烧。"""
    def stricter(text: str, *, language: str) -> dict:
        raise AIProviderError("口径变了", reason="bad_response")

    router = _fake_router()
    assert (await _run(tmp_path, router))["error"] == 0        # 先把缓存落好
    monkeypatch.setattr(style_sample, "_parse_daily_ask_output", stricter)
    summary = await _run(tmp_path, router)
    assert summary["error"] == 12 and summary["cache_hits"] == 24 and summary["api_calls"] == 0
    assert len(router.client.calls) == 24
    assert all("来自缓存" in r.error and "--no-cache" in r.error for r in summary["errors"])


async def test_three_language_run_groups_every_module_language(tmp_path):
    summary = await run_sample(languages=["zh", "zh-hant", "en"], runs_dir=tmp_path,
                               router=_fake_router())
    assert summary["total"] == 72 and summary["error"] == 0 and summary["api_calls"] == 72
    assert list(summary["aggregated"]) == [
        f"{m}|{l}" for m in STYLE_MODULES for l in ("zh", "zh-hant", "en")]
    per_module = {"compatibility_free": 6, "compatibility_paid": 6, "daily_ask": 12}
    assert all(g.items == per_module[k.split("|")[0]] and g.errors == 0
               for k, g in summary["aggregated"].items())
    en = next(a for a in summary["aggregated"]["compatibility_free|en"].metrics
              if a.code == "S-DASH")
    zh = next(a for a in summary["aggregated"]["compatibility_free|zh"].metrics
              if a.code == "S-DASH")
    assert en.applicable and not zh.applicable            # 破折号只在 en 计
    report = (tmp_path / summary["run_id"] / "report.md").read_text(encoding="utf-8")
    assert "合盘付费·en" in report and "问事·zh-hant" in report


def test_aggregate_top_hits_merge_same_snippet_across_items():
    """同一句式出现在不同条目的不同段位 → 聚成一条 ×2,出处带「用例¶段号」;
    落在章末的那一处(「 [章末]」标记,plan D3 允许的那一句提醒)照样并入同一句,出处追加「·章末」。"""
    from evalkit.checks.style import MetricSpec

    text_a = ("第一章 A\n\n留半天缓冲，她的真实意思才出得来。\n\n她先说。\n\n"
              "记得先问。\n\n第二章 B\n\n日主相生。")
    text_b = "第一章 A\n\n她先说。\n\n留半天缓冲，她的真实意思才出得来。"
    items = [("compat_free_01", lint_text(text_a, language="zh", module="compatibility_free")),
             ("compat_free_02", lint_text(text_b, language="zh", module="compatibility_free"))]
    # text_b 里那一段是该章最后一段 → 单条命中片段带「 [章末]」;text_a 里同一句不在章末
    assert items[0][1].metric("S-ADV").hits[0] == "¶1 留半天缓冲，她的真实意思才出得来。"
    assert items[1][1].metric("S-ADV").hits[0] == "¶2 留半天缓冲，她的真实意思才出得来。 [章末]"
    adv = next(a for a in style_sample.aggregate_reports(items) if a.code == "S-ADV")
    assert adv.count == 3 and adv.denominator == 6
    assert adv.top_hits[0] == ("留半天缓冲，她的真实意思才出得来。", 2,
                               ("compat_free_01¶1", "compat_free_02¶2·章末"))
    assert adv.top_hits[1][:2] == ("记得先问。", 1)
    assert style_sample.aggregate_reports([]) == []
    # 汇总口径只有 ratio / per_1k / per_100w / count:尺子加了别的 unit 要显式报错,
    # 不能静默按次数算(汇总值与单条值口径会对不上)
    assert style_sample._metric_value(MetricSpec("S-NOT", "", "count"), 3, 0) == 3.0
    with pytest.raises(ValueError, match="没有汇总口径"):
        style_sample._metric_value(MetricSpec("S-X", "", "cv"), 1, 1)
    with pytest.raises(ValueError, match="没有汇总口径"):
        style_sample._metric_value(MetricSpec("S-X", "", "per_100"), 1, 1)


async def test_provider_failure_becomes_error_rows(tmp_path, capsys):
    error = AIProviderError("boom", reason="mock_failure")
    router = _fake_router(error_for={"daily_ask": error})
    summary = await _run(tmp_path, router)
    assert summary["error"] == 12 and summary["ok"] == 12
    assert {r.case.case_id for r in summary["errors"]} == {f"ask_{n:02d}" for n in range(1, 13)}
    assert all(not r.ok for r in summary["errors"])       # 「失败」只认 SampleRow.ok
    # 非瞬态错误不重试:12 条合盘成功 + 12 条问事各调一次
    assert len(router.client.calls) == 24
    assert summary["api_calls"] == 24                   # 失败的那 12 条也真发出去了
    rows = [json.loads(line) for line in
            (tmp_path / summary["run_id"] / "outputs.jsonl").read_text(encoding="utf-8").splitlines()]
    failed = [r for r in rows if r["error"]]
    assert len(failed) == 12 and all("AIProviderError" in r["error"] for r in failed)
    report = (tmp_path / summary["run_id"] / "report.md").read_text(encoding="utf-8")
    assert "ask_01" in report
    assert style_sample._print_summary(summary) == 1      # CLI 退出码 1
    assert "ERROR" in capsys.readouterr().out


async def test_transient_failure_is_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(style_sample, "_RETRY_BACKOFF_SECONDS", 0)
    error = AIProviderError("slow", reason="timeout")
    client = _FakeClient({"compatibility_free": _COMPAT_TEXT,
                          "compatibility_paid": _COMPAT_TEXT_PAID, "daily_ask": _ASK_JSON})
    ask_attempts = {"n": 0}

    async def flaky(prompt, *, temperature=0.6, module=None):
        if module == "daily_ask":
            ask_attempts["n"] += 1
            if ask_attempts["n"] == 1:          # 只有问事的第 1 次调用超时
                raise error
        return await _FakeClient.interpret(client, prompt, temperature=temperature, module=module)

    client.interpret = flaky   # type: ignore[method-assign]
    summary = await _run(tmp_path, _FakeRouter(client))
    assert summary["error"] == 0 and summary["ok"] == 24
    assert ask_attempts["n"] == 13               # 12 条 + 1 次重试


async def test_parse_failure_is_error_row_and_not_cached(tmp_path):
    router = _fake_router(ask="这不是 JSON")
    summary = await _run(tmp_path, router)
    assert summary["error"] == 12
    assert all("bad_response" in r.error for r in summary["errors"])
    # 坏响应不进缓存:重跑照样真烧(可自愈)
    assert not list((tmp_path / ".cache").glob("*.json")) or all(
        json.loads(p.read_text(encoding="utf-8"))["response"] != "这不是 JSON"
        for p in (tmp_path / ".cache").glob("*.json"))


async def test_assembly_error_stops_before_spending(tmp_path, monkeypatch):
    def boom(case):
        raise RuntimeError("模板坏了")

    monkeypatch.setattr(style_sample, "prepare_prompt", boom)
    with pytest.raises(RuntimeError, match="模板坏了"):
        await _run(tmp_path, _fake_router())
    assert not any(p.is_dir() for p in tmp_path.iterdir())   # 没建 run 目录、没调 AI


async def test_run_sample_rejects_bad_concurrency_and_language(tmp_path):
    with pytest.raises(ValueError, match="concurrency"):
        await _run(tmp_path, _fake_router(), concurrency=0)
    with pytest.raises(ValueError, match="非法值"):
        await run_sample(languages=["ja"], runs_dir=tmp_path, router=_fake_router())


def test_run_dir_same_second_collision_gets_suffix(tmp_path, monkeypatch):
    fixed = datetime(2026, 12, 21, 3, 0, 0)

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed

    monkeypatch.setattr(style_sample, "datetime", _FixedDatetime)
    versions = {m: 1 for m in STYLE_MODULES}
    first = style_sample._make_run_dir(tmp_path, versions)
    second = style_sample._make_run_dir(tmp_path, versions)
    third = style_sample._make_run_dir(tmp_path, versions)
    assert first.name == "20261221T030000Z_compatibility_free=1,compatibility_paid=1,daily_ask=1"
    assert second.name == first.name + "-2" and third.name == first.name + "-3"
    assert all(d.is_dir() for d in (first, second, third))   # 旧 run 不被复用 / 截断


# ===== ③ --compare =====


async def _two_runs(tmp_path: Path) -> tuple[str, str]:
    """同一秒内两轮:目录名撞上时加 -2 后缀(_make_run_dir),A / B 正文不同。"""
    a = await _run(tmp_path, _fake_router())
    # B 绕过响应缓存:同模板同 prompt 会命中 A 的缓存(设计如此),这里要的是不同正文
    b = await _run(tmp_path, _fake_router(compat=_COMPAT_TEXT_B), no_cache=True)
    return a["run_id"], b["run_id"]


def _patch_versions(run_dir: Path, **versions: int) -> None:
    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["prompt_versions"].update(versions)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def _rewrite_meta(run_dir: Path, **changes) -> None:
    """改写 meta.json 的若干顶层键;值为 None 表示删掉该键。"""
    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if value is None:
            meta.pop(key, None)
        else:
            meta[key] = value
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def _bare_run(run_dir: Path, meta: dict) -> None:
    """只有一个 meta.json(外加空的 metrics / outputs)的最小 run 目录。"""
    run_dir.mkdir()
    (run_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (run_dir / "metrics.json").write_text("{}", encoding="utf-8")
    (run_dir / "outputs.jsonl").write_text("", encoding="utf-8")


async def test_compare_warns_loudly_when_template_versions_identical(tmp_path, capsys):
    run_a, run_b = await _two_runs(tmp_path)
    result = compare_runs(run_a, run_b, runs_dir=tmp_path)
    assert isinstance(result, CompareResult)
    assert result.same_version_modules == STYLE_MODULES
    text = format_compare(result)
    assert "完全相同" in text and "基线可能没在改模板之前跑" in text
    assert run_a in text and run_b in text
    assert _main(["--compare", run_a, run_b, "--runs-dir", str(tmp_path)]) == 0
    assert "完全相同" in capsys.readouterr().out


async def test_compare_names_only_the_unchanged_modules(tmp_path):
    run_a, run_b = await _two_runs(tmp_path)
    _patch_versions(tmp_path / run_b, compatibility_free=99, compatibility_paid=99)
    result = compare_runs(run_a, run_b, runs_dir=tmp_path)
    assert result.same_version_modules == ("daily_ask",)
    text = format_compare(result)
    assert "完全相同" not in text
    assert "以下模块两次 run 的模板版本相同" in text and "daily_ask" in text


async def test_compare_deltas_and_verdicts(tmp_path):
    run_a, run_b = await _two_runs(tmp_path)
    _patch_versions(tmp_path / run_b, compatibility_free=99, compatibility_paid=99, daily_ask=99)
    result = compare_runs(run_a, run_b, runs_dir=tmp_path)
    deltas = {d.spec.code: d for d in result.groups["compatibility_free|zh"]}
    # A 每条 2 段 1 段建议收尾(6/12),B 全平实(0/12)
    assert deltas["S-ADV"].a.value == pytest.approx(0.5) and deltas["S-ADV"].b.value == 0.0
    assert deltas["S-ADV"].verdict == "变好" and deltas["S-ADV"].change == pytest.approx(-1.0)
    assert deltas["S-CLI"].verdict == "变好"          # 掂量 → 0
    assert deltas["S-CV"].a.value > 0                  # A 两段不等长
    # 反向:B 比 A 高 → 变差;A 为 0、B > 0 → 新增
    reversed_result = compare_runs(run_b, run_a, runs_dir=tmp_path)
    rev = {d.spec.code: d for d in reversed_result.groups["compatibility_free|zh"]}
    assert rev["S-ADV"].verdict == "新增" and rev["S-CLI"].verdict == "新增"
    # 问事 S-ADV 不计 → 「—」;问事 S-PUNCH 两次都是 12/12(末句「先说结论，再谈条件。」
    # 10 字且无盘面事实)→ 持平
    ask = {d.spec.code: d for d in result.groups["daily_ask|zh"]}
    assert ask["S-ADV"].verdict == "—"
    assert ask["S-PUNCH"].verdict == "持平"


def test_metric_delta_verdicts_cover_both_directions():
    """判定方向:越低越好 vs S-CV 越高越好;±5% 持平;A 为 0 → 新增 / 持平;不计 / 缺失 → —。"""
    from evalkit.checks.style import METRIC_SPECS
    from evalkit.style_sample import AggregatedMetric, MetricDelta

    spec = {s.code: s for s in METRIC_SPECS}

    def metric(code: str, value: float, *, applicable: bool = True) -> AggregatedMetric:
        return AggregatedMetric(code, "", "", applicable, 0, 0, value)

    def delta(code: str, a: float, b: float) -> MetricDelta:
        return MetricDelta(spec[code], metric(code, a), metric(code, b))

    def low(a: float, b: float) -> MetricDelta:     # 越低越好
        return delta("S-ADV", a, b)

    assert low(0.5, 0.6).verdict == "变差" and low(0.5, 0.6).change == pytest.approx(0.2)
    assert low(0.5, 0.4).verdict == "变好" and low(0.5, 0.4).change == pytest.approx(-0.2)
    assert low(0.5, 0.52).verdict == "持平"                 # +4% 在容差内
    assert low(0.5, 0.53).verdict == "变差"                 # +6% 超出容差
    assert delta("S-CV", 0.2, 0.5).verdict == "变好"        # 越高越好
    assert delta("S-CV", 0.5, 0.2).verdict == "变差"
    assert delta("S-CV", 0.5, 0.52).verdict == "持平"
    assert delta("S-NOT", 0.0, 0.0).verdict == "持平"       # A 为 0:B 也 0 → 持平
    assert delta("S-NOT", 0.0, 0.0).change is None
    assert delta("S-NOT", 0.0, 2.0).verdict == "新增"       # A 为 0、B > 0 → 新增(无基数)
    assert delta("S-NOT", 0.0, 2.0).change is None
    assert MetricDelta(spec["S-ADV"], None, metric("S-ADV", 0.3)).verdict == "—"
    assert MetricDelta(spec["S-ADV"], metric("S-ADV", 0.3), None).change is None
    na = MetricDelta(spec["S-ADV"], metric("S-ADV", 0.0, applicable=False),
                     metric("S-ADV", 0.0, applicable=False))
    assert na.verdict == "—" and na.change is None


def _split_display(line: str, widths: tuple[int, ...]) -> list[str]:
    """按终端显示宽度把一行切成若干列(验证对比表对齐用)。"""
    cols, start = [], 0
    for width in widths:
        chunk, w, i = [], 0, start
        while i < len(line) and w < width:
            chunk.append(line[i])
            w += style_sample._display_width(line[i])
            i += 1
        cols.append("".join(chunk))
        start = i
    return cols + [line[start:]]


async def test_compare_table_pads_columns_by_display_width(tmp_path):
    """对比表按终端显示宽度对齐(中文占 2 列):按列宽切出来的每格恰是预期内容;异常组键不炸表。"""
    assert style_sample._display_width("指标") == 4 and style_sample._display_width("S-ADV") == 5
    assert style_sample._pad("指标", 6) == "指标  " and style_sample._pad("7", 3, right=True) == "  7"
    run_a, run_b = await _two_runs(tmp_path)
    result = compare_runs(run_a, run_b, runs_dir=tmp_path)
    lines = format_compare(result).splitlines()
    val_w = style_sample._compare_value_width(result)
    assert val_w >= style_sample._COMPARE_VALUE_MIN_WIDTH      # 值不超宽时就是最小列宽;超宽按值撑开
    widths = (22, val_w, val_w, 9)
    header = next(line for line in lines if line.startswith("指标"))
    assert [c.strip() for c in _split_display(header, widths)[:4]] == ["指标", "A", "B", "变化"]
    rows = [line for line in lines if line.startswith("S-")]
    assert len(rows) == len(result.groups) * len(style_sample.METRIC_SPECS)
    cells = [tuple(c.strip() for c in _split_display(line, widths)[:4]) for line in rows]
    expected = [
        (f"{d.spec.code} {d.spec.name}",
         style_sample.format_metric_value(d.a, "zh"), style_sample.format_metric_value(d.b, "zh"),
         "—" if d.change is None else f"{d.change:+.0%}")
        for deltas in result.groups.values() for d in deltas]
    assert cells == expected
    assert style_sample.group_label("compatibility_free|zh") == "合盘免费·zh"
    assert style_sample.group_label("weird") == "weird·"     # 无分隔符的键不 IndexError


def test_compare_table_widens_value_columns_when_a_cell_is_wide():
    """「2.1(13 次 / 6340 字)」这种每千字值的显示宽度正好是定宽的 20 列,A、B 两列会贴在一起
    (真实基线的 S-PAR / S-CLI 行就是这样,2026-12-22 总 review 发现):列宽按全表最宽的值
    + 2 列撑开,每格仍按显示宽度切得出来。"""
    def per_1k(count: int, denominator: int) -> style_sample.AggregatedMetric:
        return style_sample.AggregatedMetric(
            "S-PAR", "对仗 / 排比", "per_1k", True, count, denominator,
            count / denominator * 1000)

    long_a, short_b = per_1k(123, 12345), per_1k(1, 100)
    assert style_sample.format_metric_value(long_a, "zh") == "10.0(123 次 / 12345 字)"
    groups = {"compatibility_paid|zh": [
        style_sample.MetricDelta(spec, long_a, short_b) for spec in style_sample.METRIC_SPECS]}
    result = CompareResult(
        run_a="a", run_b="b", versions_a={}, versions_b={}, models_a={}, models_b={},
        same_version_modules=(), fixtures_match=True, models_match=True,
        groups=groups, only_in_a=(), only_in_b=())
    val_w = style_sample._compare_value_width(result)
    assert val_w == style_sample._display_width("10.0(123 次 / 12345 字)") + 2
    assert val_w > style_sample._COMPARE_VALUE_MIN_WIDTH
    widths = (22, val_w, val_w, 9)
    lines = format_compare(result).splitlines()
    header = next(line for line in lines if line.startswith("指标"))
    assert [c.strip() for c in _split_display(header, widths)[:4]] == ["指标", "A", "B", "变化"]
    row = next(line for line in lines if line.startswith("S-PAR"))
    assert tuple(c.strip() for c in _split_display(row, widths)[:4]) == (
        "S-PAR 对仗 / 排比", "10.0(123 次 / 12345 字)", "10.0(1 次 / 100 字)", "+0%")


def test_compare_missing_run_fails_loud(tmp_path):
    with pytest.raises(RuntimeError, match="run 不存在"):
        compare_runs("nope", "nope2", runs_dir=tmp_path)
    assert _main(["--compare", "nope", "nope2", "--runs-dir", str(tmp_path)]) == 2


def test_load_run_rejects_corrupt_outputs(tmp_path):
    run_dir = tmp_path / "broken"
    run_dir.mkdir()
    (run_dir / "meta.json").write_text("{}", encoding="utf-8")
    (run_dir / "metrics.json").write_text("{}", encoding="utf-8")
    (run_dir / "outputs.jsonl").write_text("{not json\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="outputs.jsonl 第 1 行损坏"):
        load_run("broken", runs_dir=tmp_path)
    # 合法 JSON 但不是对象:同样点名行号,不留给下游 TypeError
    (run_dir / "outputs.jsonl").write_text('{"case_id": "a"}\n[1, 2]\n', encoding="utf-8")
    with pytest.raises(RuntimeError, match="第 2 行不是 JSON 对象"):
        load_run("broken", runs_dir=tmp_path)


async def test_compare_rejects_run_with_missing_meta_or_metrics_fields(tmp_path, capsys):
    """--compare 读的每个字段(meta 的 prompt_versions / models / fixtures_hash,metrics 的
    by_module_language 与各组 metrics 列表)缺了都显式报错,不静默当空。"""
    run_a, run_b = await _two_runs(tmp_path)
    meta_path = tmp_path / run_b / "meta.json"
    original_meta = meta_path.read_text(encoding="utf-8")
    meta_path.write_text(json.dumps({"run_id": run_b}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="缺 prompt_versions"):
        compare_runs(run_a, run_b, runs_dir=tmp_path)
    assert _main(["--compare", run_a, run_b, "--runs-dir", str(tmp_path)]) == 2
    assert "缺 prompt_versions" in capsys.readouterr().out
    meta_path.write_text(original_meta, encoding="utf-8")          # 还原
    (tmp_path / run_b / "metrics.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="缺 by_module_language"):
        compare_runs(run_a, run_b, runs_dir=tmp_path)
    (tmp_path / run_b / "metrics.json").write_text(
        json.dumps({"by_module_language": {}}), encoding="utf-8")
    _rewrite_meta(tmp_path / run_b, fixtures_hash=None, models=None)   # 两个键都删掉
    with pytest.raises(RuntimeError, match="缺 models"):
        compare_runs(run_a, run_b, runs_dir=tmp_path)
    _rewrite_meta(tmp_path / run_b, models={"daily_ask": {}})
    with pytest.raises(RuntimeError, match="缺 fixtures_hash"):
        compare_runs(run_a, run_b, runs_dir=tmp_path)
    # 组在、metrics 列表缺了:不能让整组静默显示「缺」(先把 meta 的用例 hash 还原,走到读 metrics 那步)
    _rewrite_meta(tmp_path / run_b, fixtures_hash=FIXTURES_HASH)
    (tmp_path / run_b / "metrics.json").write_text(
        json.dumps({"by_module_language": {"daily_ask|zh": {"items": 0, "errors": 12}}}),
        encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"daily_ask\|zh 组缺 metrics 列表"):
        compare_runs(run_a, run_b, runs_dir=tmp_path)


async def test_compare_warns_on_fixture_or_model_mismatch(tmp_path):
    """用例 hash 不同 / 模型不同都醒目警告:同一编号的 prompt 已不是同一份,或变化混着换模型的效果。"""
    run_a, run_b = await _two_runs(tmp_path)
    clean = compare_runs(run_a, run_b, runs_dir=tmp_path)
    assert clean.fixtures_match and clean.models_match
    text = format_compare(clean)
    assert "用例 hash 不同" not in text and "模型 / 温度不同" not in text
    assert "模型 A:" in text and "fake fake-model" in text
    _rewrite_meta(tmp_path / run_b, fixtures_hash="f" * 64,
                  models={"compatibility_free": {"provider": "fake", "model": "other",
                                                 "temperature": 0.6}})
    mixed = compare_runs(run_a, run_b, runs_dir=tmp_path)
    assert not mixed.fixtures_match and not mixed.models_match
    text = format_compare(mixed)
    assert "用例 hash 不同" in text and "模型 / 温度不同" in text
    assert "other" in text


def test_blind_rejects_different_fixtures(tmp_path):
    """用例 hash 不同的两次 run 配不上对(同一编号不是同一个问题):显式拒绝,不写表。"""
    _bare_run(tmp_path / "run", {"fixtures_hash": "a" * 64})
    _bare_run(tmp_path / "other", {})
    with pytest.raises(RuntimeError, match="缺 fixtures_hash"):
        write_blind("run", "other", runs_dir=tmp_path, seed=1)
    (tmp_path / "other" / "meta.json").write_text(
        json.dumps({"fixtures_hash": "b" * 64}), encoding="utf-8")
    with pytest.raises(ValueError, match="用例 hash 不同"):
        write_blind("run", "other", runs_dir=tmp_path, seed=1)
    assert not any(p.name.startswith("blind-") for p in tmp_path.iterdir())


# ===== ④ --blind =====


async def test_blind_sheet_leaks_no_version_or_run_info_and_is_reproducible(tmp_path):
    run_a, run_b = await _two_runs(tmp_path)
    md, key = write_blind(run_a, run_b, runs_dir=tmp_path, seed=7)
    assert md.name == "blind_ab.md" and key.name == "blind_ab_key.json"
    assert md.parent.name.startswith("blind-") and "=" not in md.parent.name
    text = md.read_text(encoding="utf-8")
    for forbidden in (run_a, run_b, "fake-model", "=6", "=v", "compatibility_", "daily_ask",
                      "prompt_version"):
        assert forbidden not in text, forbidden
    # 两份正文都在,24 条,每条有甲 / 乙 与「我的选择」
    assert _COMPAT_TEXT.split("\n\n")[1] in text and _COMPAT_TEXT_B.split("\n\n")[1] in text
    assert text.count("### 甲") == 24 and text.count("### 乙") == 24
    assert text.count("我的选择:") == 24
    assert "合盘付费 · 第 2 对 · marriage" in text and ASK_QUESTIONS["zh"][0] in text
    data = json.loads(key.read_text(encoding="utf-8"))
    assert data["seed"] == 7 and data["run_a"] == run_a and data["run_b"] == run_b
    assert len(data["order"]) == 24 and data["skipped"] == []
    assert all(set(v) == {"甲", "乙"} and set(v.values()) == {"a", "b"}
               for v in data["order"].values())
    # 同种子可复现;甲乙确有随机(24 条不可能全同向)
    md2, _ = write_blind(run_a, run_b, runs_dir=tmp_path, seed=7)
    assert md2.read_text(encoding="utf-8") == text
    firsts = [v["甲"] for v in data["order"].values()]
    assert len(set(firsts)) == 2
    # 用 key 还原:每条「甲」的正文确实来自 key 说的那个 run
    rows = {rid: {(r["case_id"], r["language"]): r["text"] for r in load_run(rid, tmp_path).rows}
            for rid in (run_a, run_b)}
    sections = re.split(r"^## \d+\. ", text, flags=re.M)[1:]
    for section, (case_key, mapping) in zip(sections, data["order"].items()):
        jia = re.search(r"### 甲\n\n(.*?)\n\n### 乙", section, re.S).group(1)
        cid, lang = case_key.split("|")
        assert jia == rows[run_a if mapping["甲"] == "a" else run_b][(cid, lang)].strip()


async def test_blind_skips_failed_or_missing_cases(tmp_path):
    run_a, run_b = await _two_runs(tmp_path)
    outputs = tmp_path / run_b / "outputs.jsonl"
    rows = [json.loads(line) for line in outputs.read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if r["case_id"] != "ask_12"]
    rows[0]["error"] = "boom"
    outputs.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                       encoding="utf-8")
    md, key = write_blind(run_a, run_b, runs_dir=tmp_path, seed=1)
    text = md.read_text(encoding="utf-8")
    assert text.count("我的选择:") == 22
    skipped = {s["case"] for s in json.loads(key.read_text(encoding="utf-8"))["skipped"]}
    assert skipped == {"ask_12|zh", "compat_free_01|zh"}


def test_blind_rejects_the_same_run_twice(tmp_path):
    """同一个 run 传两次 → 甲乙是同一份正文,整张表白读:显式拒绝。"""
    run_dir = tmp_path / "solo"
    _bare_run(run_dir, {})
    with pytest.raises(ValueError, match="同一个目录"):
        write_blind("solo", str(run_dir), runs_dir=tmp_path, seed=1)   # 名字与路径指向同一目录
    assert not any(p.name.startswith("blind-") for p in tmp_path.iterdir())   # 没留下空表


async def test_blind_cli_prints_item_and_skip_counts(tmp_path, capsys):
    """CLI 把条数 / 跳过数打出来:两次 run 对不上时表是空的,别等用户打开才发现。"""
    run_a, run_b = await _two_runs(tmp_path)
    outputs = tmp_path / run_b / "outputs.jsonl"
    rows = [json.loads(line) for line in outputs.read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if r["case_id"] != "ask_12"]
    outputs.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                       encoding="utf-8")
    assert _main(["--blind", run_a, run_b, "--runs-dir", str(tmp_path), "--seed", "3"]) == 0
    assert "23 条;跳过 1 条" in capsys.readouterr().out


# ===== CLI =====


def _main(argv: list[str]) -> int:
    """main() 会把 app.* 的日志器压到 WARNING(采样 CLI 口径);测试进程里跑完还原。"""
    import logging

    app_logger = logging.getLogger("app")
    level = app_logger.level
    try:
        return main(argv)
    finally:
        app_logger.setLevel(level)


def test_cli_dry_run_and_bad_language(tmp_path, capsys):
    assert _main(["--dry-run", "--runs-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "24 条 prompt 全部组装 + 渲染成功" in out
    assert _main(["--dry-run", "--languages", "ja", "--runs-dir", str(tmp_path)]) == 2
    assert "非法值" in capsys.readouterr().out
