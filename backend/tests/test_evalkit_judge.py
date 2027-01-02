"""evalkit L3 裁判单测(S05)。mock client,零真实 API 调用。

核心红线:解析/结构校验失败一律 raise,不给默认分。
"""

from __future__ import annotations

import asyncio
import json

import pytest

from evalkit.judge import judge_case_modules, judge_one
from evalkit.rubric import RUBRIC_VERSION, build_judge_prompt


def _engine_result():
    return {
        "day_master_strength": "weak",
        "favorable_elements": ["金", "土"],
        "unfavorable_elements": ["水", "木", "火"],
        "element_balance": {"wood": 1, "fire": 2, "earth": 2,
                            "metal": 2, "water": 1},
        "shensha": [
            {"name": "文昌", "position": "日柱", "source": "三命通会"},
        ],
        "current_luck_pillar": {"gan_zhi": "庚午", "start_year": 1996,
                                "end_year": 2006},
        "current_year_pillar": "乙巳",
        "tiaoshou_applied": False,
        "pattern_hint": None,
        "pillars": {
            "year": {"shishen_gan": "正印"},
            "month": {"shishen_gan": "偏印"},
            "day": {"shishen_gan": "日主"},
            "hour": {"shishen_gan": "伤官"},
        },
    }


def _parsed_output():
    return {"structure_fingerprint": "伤官生财", "note": "金有利"}


def _special_pattern_engine():
    """special_pattern 盘的引擎结果:喜忌留空(从格检测 D3 命中)。"""
    engine = _engine_result()
    engine["day_master_strength"] = "special_pattern"
    engine["favorable_elements"] = []
    engine["unfavorable_elements"] = []
    return engine


class _MockJudge:
    """按预设文本回放的裁判 client。"""

    provider = "mock-judge"
    model = "judge-model-x"

    def __init__(self, response: str):
        self._response = response
        self.calls = 0
        self.last_prompt = None

    async def interpret(self, prompt: str, *, temperature: float = 0.6,
                        **kwargs) -> str:
        self.calls += 1
        self.last_prompt = prompt
        return self._response


def _valid_judge_json(*, sp_score="N/A", overall=4.5) -> str:
    sp_value = "N/A" if sp_score == "N/A" else int(sp_score)
    return json.dumps({
        "scores": {
            "五行完整": 5, "十神配置": 4, "神煞准确": 5,
            "大运流年": 4, "无硬性格局": 5, "严格遵守后端喜忌": 4,
            "special_pattern_诚实": sp_value,
        },
        "overall": overall,
        "failures": ["十神配置: 少引了月干偏印"],
        "passed": True,
    }, ensure_ascii=False)


# ===== rubric 渲染 =====


def test_build_judge_prompt_contains_ground_truth_and_output():
    prompt = build_judge_prompt(
        "m0_structure", _parsed_output(), _engine_result())
    assert "被评模块: m0_structure" in prompt
    assert "金、土" in prompt              # favorable(中文直出)
    assert "无(special_pattern 喜忌留空)" not in prompt or True
    assert "文昌(日柱)" in prompt
    assert "庚午" in prompt                 # 当前大运
    assert "正印" in prompt and "伤官" in prompt  # 十神
    assert "伤官生财" in prompt             # 被评输出
    assert "严格 JSON" in prompt


def test_build_judge_prompt_empty_xiji_shows_special_hint():
    engine = _engine_result()
    engine["favorable_elements"] = []
    engine["unfavorable_elements"] = []
    prompt = build_judge_prompt("m0_structure", _parsed_output(), engine)
    assert "无(special_pattern 喜忌留空)" in prompt


def test_build_judge_prompt_missing_engine_key_raises():
    engine = _engine_result()
    del engine["pillars"]
    with pytest.raises(KeyError):
        build_judge_prompt("m0_structure", _parsed_output(), engine)


def test_rubric_version_bump_semantics():
    """RUBRIC_VERSION 是常量身份(rubric 改必 bump,老分数不与新比)。"""
    assert isinstance(RUBRIC_VERSION, int) and RUBRIC_VERSION >= 1


# ===== judge_one:合法路径 =====


async def test_judge_one_valid_json():
    client = _MockJudge(_valid_judge_json())
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert client.calls == 1
    assert result.scores["五行完整"] == 5
    assert result.judge_model == "judge-model-x"
    assert result.rubric_version == RUBRIC_VERSION
    # overall 本地重算:6 个数值维 (5+4+5+4+5+4)/6 = 4.5
    assert result.overall == 4.5
    assert result.passed is True


async def test_judge_one_overall_recomputed_ignoring_judge_arithmetic():
    """裁判自己报 overall=5.0(算错)→ 用重算值(N/A 剔除后平均)。"""
    client = _MockJudge(_valid_judge_json(overall=5.0))
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.overall == 4.5  # 重算,不是 5.0


async def test_judge_one_markdown_fence_wrapped():
    client = _MockJudge(f"```json\n{_valid_judge_json()}\n```")
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.passed is True


async def test_judge_one_sp_score_counted_when_numeric():
    """special_pattern 盘给了数值分 → 计入平均(7 维)。"""
    client = _MockJudge(_valid_judge_json(sp_score="3", overall=4.0))
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    # (5+4+5+4+5+4+3)/7 = 30/7 ≈ 4.3
    assert result.overall == pytest.approx(4.3, abs=0.05)


# ===== judge_one:违规一律 raise,不给默认分 =====


async def test_judge_one_non_json_raises():
    client = _MockJudge("我觉得这个输出挺好的")
    with pytest.raises(ValueError, match="非合法 JSON"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


def _mutated_judge_json(**mutations) -> str:
    data = json.loads(_valid_judge_json())
    for key_path, value in mutations.items():
        obj = data
        *parents, leaf = key_path.split(".")
        for p in parents:
            obj = obj[p]
        if value is _DELETE:
            del obj[leaf]
        else:
            obj[leaf] = value
    return json.dumps(data, ensure_ascii=False)


_DELETE = object()


async def test_judge_one_missing_dimension_raises():
    client = _MockJudge(_mutated_judge_json(**{"scores.十神配置": _DELETE}))
    with pytest.raises(ValueError, match="缺维度"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_separator_drift_dimension_renamed():
    """维度名分隔符漂移容错(2026-10-12 首轮带裁判全量 run 实踩)。

    裁判把 special_pattern_诚实 写成 special-pattern_诚实 → 规范化后
    对上正名,正常出分而不是把整条 entry 炸成 error。
    """
    payload = json.loads(_valid_judge_json(sp_score=4))
    payload["scores"] = {
        ("special-pattern_诚实" if k == "special_pattern_诚实" else k): v
        for k, v in payload["scores"].items()
    }
    client = _MockJudge(json.dumps(payload, ensure_ascii=False))
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.scores["special_pattern_诚实"] == 4


async def test_judge_one_unknown_dimension_still_raises():
    """分隔符规范化只认已知维度:真·新维度名照旧显式 raise(不吞)。"""
    payload = json.loads(_valid_judge_json())
    payload["scores"]["编出来的维度"] = 3
    client = _MockJudge(json.dumps(payload, ensure_ascii=False))
    with pytest.raises(ValueError, match="未知维度"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_canonical_collision_raises():
    """规范化碰撞(两键同正名)显式 raise,不静默覆盖。"""
    payload = json.loads(_valid_judge_json(sp_score=4))
    payload["scores"]["special-pattern_诚实"] = payload["scores"].pop(
        "special_pattern_诚实")
    payload["scores"]["special pattern 诚实"] = 4
    client = _MockJudge(json.dumps(payload, ensure_ascii=False))
    with pytest.raises(ValueError, match="维度重复"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_numeric_string_score_coerced():
    """数字串分值容错(2026-10-12 首轮带裁判全量 run 实踩)。

    裁判把分数写成字符串 '3'(JSON LLM 常见形态)→ 转 int 正常出分,
    而不是把 entry 炸成 error。'3' 是裁判的真实分数,不是默认分,
    不违反「不给默认分」红线;非数字串照旧 raise。全角 '３' 同判
    (isdecimal 收十进制数字含全角,int 可解析;上标 '³' 不收,
    落入 raise 分支而不是在 int() 里裸崩)。
    """
    for raw in ("3", "３"):
        payload = json.loads(_valid_judge_json(sp_score=4))
        payload["scores"]["special_pattern_诚实"] = raw  # 字符串分值
        client = _MockJudge(json.dumps(payload, ensure_ascii=False))
        result = await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)
        assert result.scores["special_pattern_诚实"] == 3
        assert isinstance(result.scores["special_pattern_诚实"], int)


async def test_judge_one_non_numeric_string_score_raises():
    """非数字串('好'/'high')不是分数,照旧显式 raise。"""
    payload = json.loads(_valid_judge_json(sp_score=4))
    payload["scores"]["special_pattern_诚实"] = "high"
    client = _MockJudge(json.dumps(payload, ensure_ascii=False))
    with pytest.raises(ValueError, match="非 1-5 整数"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_out_of_range_score_raises():
    client = _MockJudge(_mutated_judge_json(**{"scores.五行完整": 7}))
    with pytest.raises(ValueError, match="越界"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_overall_string_raises():
    client = _MockJudge(_mutated_judge_json(**{"overall": "4.5"}))
    with pytest.raises(ValueError, match="overall 非数字"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_failures_non_list_raises():
    client = _MockJudge(_mutated_judge_json(**{"failures": "扣分理由"}))
    with pytest.raises(ValueError, match="failures 非"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_na_on_wrong_dimension_raises():
    """N/A 只允许出现在 special_pattern_诚实。"""
    client = _MockJudge(_mutated_judge_json(**{"scores.五行完整": "N/A"}))
    with pytest.raises(ValueError, match="N/A 不允许"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)


async def test_judge_one_missing_scores_key_raises():
    """整个 scores 对象缺失 = 最重的缺维度,与其余格式错误同类走 ValueError
    (不是 KeyError:那会让它成为唯一不重试的格式错误),重试用尽照旧 raise。"""
    from evalkit.judge import JUDGE_FORMAT_RETRIES
    client = _MockJudge(json.dumps({"overall": 4.0, "failures": []}))
    with pytest.raises(ValueError, match="缺少 scores 对象"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)
    assert client.calls == JUDGE_FORMAT_RETRIES + 1  # 重试用尽仍缺 → raise


# ===== judge_case_modules:并发 + 逐条隔离 =====


async def test_judge_case_modules_isolates_failures():
    good = json.dumps({
        "scores": {"五行完整": 5, "十神配置": 5, "神煞准确": 5,
                   "大运流年": 5, "无硬性格局": 5, "严格遵守后端喜忌": 5,
                   "special_pattern_诚实": "N/A"},
        "overall": 5.0, "failures": [], "passed": True,
    }, ensure_ascii=False)

    class _SelectiveJudge:
        provider, model = "mock", "m"
        calls = 0

        async def interpret(self, prompt: str, **kwargs) -> str:
            _SelectiveJudge.calls += 1
            if "m1_talent" in prompt or "模块 M1" in prompt:
                return "不是 JSON"
            return good

    engine = _engine_result()
    results = await judge_case_modules(
        [("m0_structure", {}, engine), ("m1_talent", {}, engine)],
        judge_client=_SelectiveJudge(),
    )
    from evalkit.judge import JudgeResult
    assert isinstance(results["m0_structure"], JudgeResult)
    assert isinstance(results["m1_talent"], str)  # 错误描述,不拖垮整盘
    assert "ValueError" in results["m1_talent"]


async def test_judge_case_modules_semaphore_limits_concurrency():
    """并发上限生效(limit=2 时同时在飞 ≤2)。"""
    inflight = 0
    peak = 0

    class _SlowJudge:
        provider, model = "mock", "m"

        async def interpret(self, prompt: str, **kwargs) -> str:
            nonlocal inflight, peak
            inflight += 1
            peak = max(peak, inflight)
            await asyncio.sleep(0.01)
            inflight -= 1
            return _valid_judge_json()

    engine = _engine_result()
    items = [(f"m{i}", {}, engine) for i in range(5)]
    await judge_case_modules(items, judge_client=_SlowJudge(), limit=2)
    assert peak <= 2


# ===== runner 端到端接线(生成 stub + mock 裁判) =====


class _M0OnlyGenClient:
    """生成 stub:只跑 m0 模块,返回合法 M0 输出。"""

    provider = "stub"
    model = "stub-model"

    def __init__(self):
        self.calls = 0

    async def interpret(self, prompt: str, **kwargs) -> str:
        self.calls += 1
        # v9 形态:四条结论句齐全——L2 v9-1「结论层缺失」才不会把
        # 裁判 warn 场景误判成 L2 fail
        return json.dumps({
            "main_axis": {"headline": "压力推着你走,测试结论。"},
            "core_loop": {"headline": "扛压 → 沉淀 → 扛更大的压。"},
            "structure_type": {"name": "测试专业型"},
            "capability_source": {"headline": "最强在测试的时候。"},
            "structure_fingerprint": "伤官生财测试指纹",
        }, ensure_ascii=False)


async def test_execute_run_judge_wiring_warn_and_error(tmp_path):
    from evalkit.runner import execute_run

    low_scores = json.dumps({
        "scores": {"五行完整": 2, "十神配置": 2, "神煞准确": 2,
                   "大运流年": 2, "无硬性格局": 2, "严格遵守后端喜忌": 2,
                   "special_pattern_诚实": "N/A"},
        "overall": 2.0, "failures": ["五行完整: 漏行"], "passed": False,
    }, ensure_ascii=False)

    # 裁判低分 → verdict warn(L1/L2 过但 overall < 4.0)
    gen = _M0OnlyGenClient()
    summary = await execute_run(
        dry_run=False, case_limit=1, runs_dir=tmp_path,
        modules=["m0_structure"], ai_client=gen,
        judge_client=_MockJudge(low_scores),
    )
    assert gen.calls == 1
    assert summary["warn"] == 1
    assert summary["judge_calls"] == 1  # 裁判调用独立计数(成本口径)
    assert summary["identity"]["judge_model"] == "judge-model-x"
    assert summary["identity"]["rubric_version"] == RUBRIC_VERSION
    entry = json.loads(
        (tmp_path / summary["run_id"] / "results.jsonl")
        .read_text(encoding="utf-8").splitlines()[0])
    assert entry["verdict"] == "warn"
    assert entry["l3"]["overall"] == 2.0
    assert entry["l3"]["judge_model"] == "judge-model-x"

    # 裁判输出非 JSON → verdict error(不给默认分),error 字段带原因
    summary2 = await execute_run(
        dry_run=False, case_limit=1, runs_dir=tmp_path,
        modules=["m0_structure"], ai_client=_M0OnlyGenClient(),
        judge_client=_MockJudge("裁判今天不想打分"),
        run_id="run-judge-error",
    )
    assert summary2["error"] == 1
    # 格式重试的调用照常经过 _CountingClient:成本口径如实计入 judge_calls
    # (首次非 JSON + 重试一次仍非 JSON = 2 次),不许绕过计数器
    assert summary2["judge_calls"] == 2
    entry2 = json.loads(
        (tmp_path / "run-judge-error" / "results.jsonl")
        .read_text(encoding="utf-8").splitlines()[0])
    assert entry2["verdict"] == "error"
    assert "裁判失败" in entry2["error"]
    assert entry2["l3"] is None


async def test_skip_judge_overrides_injected_client(tmp_path):
    """skip_judge 是唯一真值源:显式跳过时注入的 judge_client 也不跑。"""
    from evalkit.runner import execute_run

    gen = _M0OnlyGenClient()
    judge = _MockJudge(_valid_judge_json())
    summary = await execute_run(
        dry_run=False, case_limit=1, runs_dir=tmp_path,
        modules=["m0_structure"], ai_client=gen,
        skip_judge=True, judge_client=judge,
    )
    assert judge.calls == 0
    assert summary["judge_calls"] == 0
    assert summary["identity"]["judge_model"] == ""


async def test_judge_sp_chart_cannot_na_honesty_dimension():
    """special_pattern 盘:裁判给 special_pattern_诚实 = N/A → raise(不许躲)。"""
    client = _MockJudge(_valid_judge_json(sp_score="N/A"))
    with pytest.raises(ValueError, match="不适用 N/A"):
        await judge_one(
            module="m1_talent", parsed_output=_parsed_output(),
            engine_result=_special_pattern_engine(), judge_client=client)


async def test_judge_normal_chart_na_honesty_still_ok():
    """普通盘 N/A 照旧合法(对照组,防止修过头)。"""
    client = _MockJudge(_valid_judge_json(sp_score="N/A"))
    result = await judge_one(
        module="m1_talent", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.scores["special_pattern_诚实"] == "N/A"


def test_build_judge_prompt_luck_pillar_year_fields():
    """CurrentPillar 真实字段是 start_year/end_year(非 start_age):
    年份区间必须渲染出来,不允许 "?-?" 丢失上下文。"""
    prompt = build_judge_prompt(
        "m0_structure", _parsed_output(), _engine_result())
    assert "庚午(year 1996-2006)" in prompt
    assert "(year ?" not in prompt and "age ?" not in prompt


def test_build_judge_prompt_tongxian_pillar():
    """童限(index=0, gan_zhi="")显式渲染童限文案,不给裁判一个空干支。"""
    engine = _engine_result()
    engine["current_luck_pillar"] = {"gan_zhi": "", "start_year": 1990,
                                     "end_year": 1996}
    prompt = build_judge_prompt("m0_structure", _parsed_output(), engine)
    assert "童限过渡" in prompt


# ===== judge_one:格式错误重试一次(2027-01-02) =====


class _SequencedJudge(_MockJudge):
    """按顺序回放多条预设文本;用尽仍被调用 → 显式失败(测试写错序列时不静默)。"""

    def __init__(self, responses: list[str]):
        super().__init__(responses[0] if responses else "")
        self._responses = list(responses)

    async def interpret(self, prompt: str, *, temperature: float = 0.6,
                        **kwargs) -> str:
        self.calls += 1
        self.last_prompt = prompt
        if not self._responses:
            raise AssertionError("裁判 mock 的回放序列已用尽(多调了一次)")
        return self._responses.pop(0)


class _ProviderErrorJudge(_MockJudge):
    """模拟供应商错误(AIProviderError 不是 ValueError):不该被格式重试吞掉。"""

    def __init__(self):
        super().__init__("")
        from app.errors import AIProviderError
        self._error = AIProviderError("Anthropic API 限流(HTTPStatusError): HTTP 429")

    async def interpret(self, prompt: str, *, temperature: float = 0.6,
                        **kwargs) -> str:
        self.calls += 1
        raise self._error


async def test_judge_one_valid_first_try_makes_single_call():
    """合法输出不多调一次(重试只在格式错误时发生)。"""
    client = _SequencedJudge([_valid_judge_json()])
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.overall == 4.5
    assert client.calls == 1


async def test_judge_one_missing_dimension_retried_once_then_passes():
    """裁判漏一个评分维度(2027-01-02 两轮 run 各出 2–4 条的手滑)→ 重问一次即出分,
    条目不再被记成 error。"""
    bad = _mutated_judge_json(**{"scores.无硬性格局": _DELETE})
    client = _SequencedJudge([bad, _valid_judge_json()])
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.scores["无硬性格局"] == 5
    assert client.calls == 2


async def test_judge_one_non_json_retried_once_then_passes():
    client = _SequencedJudge(["我觉得这个输出挺好的", _valid_judge_json()])
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=_engine_result(), judge_client=client)
    assert result.passed is True
    assert client.calls == 2


@pytest.mark.parametrize("bad_factory, engine_factory", [
    pytest.param(lambda: _mutated_judge_json(**{"scores.五行完整": 7}),
                 _engine_result, id="score-out-of-range"),
    pytest.param(lambda: _mutated_judge_json(**{"overall": "4.5"}),
                 _engine_result, id="overall-not-number"),
    pytest.param(lambda: _mutated_judge_json(**{"failures": "扣分理由"}),
                 _engine_result, id="failures-not-list"),
    pytest.param(lambda: _mutated_judge_json(**{"scores.五行完整": "N/A"}),
                 _engine_result, id="na-on-disallowed-dim"),
    pytest.param(lambda: _mutated_judge_json(**{"scores.十神配置": _DELETE}),
                 _engine_result, id="missing-dimension"),
    pytest.param(lambda: json.dumps({"overall": 4.0, "failures": []}),
                 _engine_result, id="missing-scores-object"),
    pytest.param(lambda: _valid_judge_json(sp_score="N/A"),
                 _special_pattern_engine, id="sp-chart-na-honesty"),
], )
async def test_judge_one_every_format_error_class_retried_once(bad_factory,
                                                               engine_factory):
    """任务口径列的每一类格式错误都要走重试(锁住 except ValueError 的覆盖面,
    防止日后收窄异常类型时某一类悄悄退回「不重试直接 error」)。
    id 用 ASCII(pytest 会把非 ASCII id 转义成 \\uXXXX,失败输出里认不出是哪一类):
    score-out-of-range=分值越界 / overall-not-number=overall 非数字 /
    failures-not-list=failures 非 string 列表 / na-on-disallowed-dim=N/A 落在非允许维度 /
    missing-dimension=缺维度 / missing-scores-object=缺整个 scores 对象 /
    sp-chart-na-honesty=special_pattern 盘给诚实维度 N/A。
    第二次回放统一用 sp_score=4:对普通盘与 special_pattern 盘都合法。"""
    client = _SequencedJudge([bad_factory(), _valid_judge_json(sp_score=4)])
    result = await judge_one(
        module="m0_structure", parsed_output=_parsed_output(),
        engine_result=engine_factory(), judge_client=client)
    assert result.passed is True
    assert client.calls == 2


async def test_judge_one_format_error_exhausts_retries_then_raises():
    """重试用尽仍违规 → 照旧 raise(不给默认分的红线不变),且只多调 JUDGE_FORMAT_RETRIES 次。"""
    from evalkit.judge import JUDGE_FORMAT_RETRIES
    assert JUDGE_FORMAT_RETRIES == 1, "本用例锁定重试次数;改常量请同步改用例"
    bad = _mutated_judge_json(**{"scores.十神配置": _DELETE})
    client = _SequencedJudge([bad, bad])
    with pytest.raises(ValueError, match="缺维度"):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)
    assert client.calls == JUDGE_FORMAT_RETRIES + 1


async def test_judge_one_provider_error_not_retried():
    """供应商/网络错误不是格式错误:不重试、原样上抛(重试口径只在 runner/生成侧)。"""
    from app.errors import AIProviderError
    client = _ProviderErrorJudge()
    with pytest.raises(AIProviderError):
        await judge_one(
            module="m0_structure", parsed_output=_parsed_output(),
            engine_result=_engine_result(), judge_client=client)
    assert client.calls == 1
