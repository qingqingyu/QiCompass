"""小白读者(evalkit/naive_reader.py)单测。假 client,零真实 API 调用。

核心红线:小白只能让句子消失,不能让任何一句话变样;小白答错格式要报错,不能当成「没毛病」。
"""

from __future__ import annotations

import json

import pytest

from evalkit import naive_reader as nr


def _outputs() -> dict:
    return {
        "m1_talent": {
            "innate": [{
                "name": "埋头钻研", "energy": "gain", "evidence": "偏印权重 10。",
                "behavior": "你学东西很深。别人问「有人做过吗？」，你会自己去查。\n这是你的底色。",
            }],
            "trained": [], "defensive": [],
            "one_leverage": "你学东西很深。",
        },
        "m2_high_low": {
            "high_config": {"portrait": "你会把学到的说出来。", "observable_signals": ["有人来问你。"]},
            "low_config": {"portrait": "你学到了但不说", "observable_signals": []},
            "early_warnings": ["a。", "b。", "c。"], "switch_actions": ["d。", "e。", "f。"],
        },
    }


def _flag(sid: int, kind: str = "空话") -> nr.Flag:
    return nr.Flag(sid, kind, "这是什么意思？")


class _FakeClient:
    provider, model = "fake", "fake-reader"

    def __init__(self, response: str):
        self.response, self.prompts = response, []

    async def interpret(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.response


# ---------- 切句 / 删句 ----------


@pytest.mark.parametrize("text", [
    "一句。两句！三句？", "没有标点", "一段。\n\n二段。", "\n开头换行。",
    "他问「真的吗？」，你没答。", "引号没闭合「就这样。然后呢。", "(括号里。)后面。",
])
def test_split_sentences_joins_back_to_original(text: str):
    assert "".join(nr.split_sentences(text)) == text


def test_period_inside_quotes_does_not_end_the_sentence():
    assert nr.split_sentences("他问「真的吗？」，你没答。走了。") == ["他问「真的吗？」，你没答。", "走了。"]


def test_numbering_skips_evidence_energy_and_name():
    texts = [s.text for s in nr.number_sentences(_outputs())]
    assert texts[:4] == ["你学东西很深。", "别人问「有人做过吗？」，你会自己去查。\n",
                         "这是你的底色。", "你学东西很深。"]
    assert not any("权重" in t or "埋头" in t or "gain" in t for t in texts)


def test_trim_only_removes_flagged_sentences_and_leaves_input_untouched():
    outputs = _outputs()
    trimmed, kept = nr.trim(outputs, nr.number_sentences(outputs), [_flag(3)])
    assert trimmed["m1_talent"]["innate"][0]["behavior"] == (
        "你学东西很深。别人问「有人做过吗？」，你会自己去查。")
    assert trimmed["m1_talent"]["innate"][0]["evidence"] == "偏印权重 10。"
    assert trimmed["m2_high_low"] == outputs["m2_high_low"]
    assert kept == set()
    assert outputs == _outputs()


def test_trim_keeps_first_sentence_when_whole_field_is_flagged():
    outputs = _outputs()
    trimmed, kept = nr.trim(outputs, nr.number_sentences(outputs), [_flag(1), _flag(2), _flag(3)])
    assert trimmed["m1_talent"]["innate"][0]["behavior"] == "你学东西很深。"
    assert kept == {1}


# ---------- 小白的输入与输出 ----------


def test_reader_sees_finished_text_only():
    """小白看到的是成品:有小标题和编号,没有命理依据。"""
    outputs = _outputs()
    prompt = nr.build_reader_prompt(outputs, nr.number_sentences(outputs))
    assert "【天赋能力 1 埋头钻研 · 行为表现】" in prompt
    assert "1. 你学东西很深。" in prompt
    assert "偏印权重" not in prompt


def test_parse_flags_accepts_empty_list_and_string_ids():
    sentences = nr.number_sentences(_outputs())
    assert nr.parse_flags('{"flags": []}', sentences) == []
    raw = json.dumps({"flags": [{"id": "4", "type": "重复", "question": "不是说过了吗"},
                                {"id": 4, "type": "空话", "question": "又挑一次"}]})
    assert nr.parse_flags(raw, sentences) == [nr.Flag(4, "重复", "不是说过了吗")]


@pytest.mark.parametrize("raw", [
    "我觉得都挺好",
    "{}",
    '{"flags": ["3"]}',
    '{"flags": [{"id": 999, "type": "重复", "question": "x"}]}',
    '{"flags": [{"id": true, "type": "重复", "question": "x"}]}',
    '{"flags": [{"id": 1, "type": "太长", "question": "x"}]}',
    '{"flags": [{"id": 1, "type": "重复", "question": " "}]}',
])
def test_parse_flags_rejects_malformed_output(raw: str):
    with pytest.raises(ValueError):
        nr.parse_flags(raw, nr.number_sentences(_outputs()))


# ---------- 整轮 ----------


def _write_run(runs_dir, run_id: str, versions: tuple[int, int], *, cases=("case_00",),
               dry_run: bool = False, model: str = "glm") -> None:
    run_dir = runs_dir / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "meta.json").write_text(json.dumps({
        "run_id": run_id, "dry_run": dry_run,
        "identity": {"prompt_versions": dict(zip(nr.MODULES, versions)),
                     "cases_hash": "h", "provider": "p", "model": model}}), encoding="utf-8")
    for case in cases:
        for module, output in _outputs().items():
            path = run_dir / case / module
            path.mkdir(parents=True)
            if module == "m1_talent":
                output["one_leverage"] = f"{run_id} 的正文。"
            (path / "response.json").write_text(
                json.dumps(output, ensure_ascii=False), encoding="utf-8")


async def test_run_writes_blind_sheet_without_leaking_the_answer(tmp_path):
    _write_run(tmp_path, "old", (7, 8))
    _write_run(tmp_path, "new", (8, 9))
    client = _FakeClient('{"flags": [{"id": 3, "type": "空话", "question": "底色是什么"}]}')
    summary = await nr.run("old", "new", runs_dir=tmp_path, client=client, seed=1)

    assert len(client.prompts) == 1 and "old 的正文" not in client.prompts[0]
    blind = (summary["out_dir"] / "blind.md").read_text(encoding="utf-8")
    assert all(f"### {side}" in blind for side in nr.SIDES)
    assert "旧版" not in blind and "新版" not in blind and "小白" not in blind.split("## case_00")[1]
    key = json.loads((summary["out_dir"] / "key.json").read_text(encoding="utf-8"))
    case = key["cases"]["case_00"]
    assert sorted(case["order"].values()) == ["新版", "新版+小白", "旧版"]
    assert case["chars"]["新版+小白"] == case["chars"]["新版"] - len("这是你的底色")
    report = (summary["out_dir"] / "xiaobai.md").read_text(encoding="utf-8")
    assert "原句：这是你的底色。" in report and "小白问：底色是什么" in report


async def test_run_reports_cases_it_could_not_compare(tmp_path):
    _write_run(tmp_path, "old", (7, 8), cases=("case_00",))
    _write_run(tmp_path, "new", (8, 9), cases=("case_00", "case_01"))
    summary = await nr.run("old", "new", runs_dir=tmp_path, client=_FakeClient("不是 JSON"))
    assert summary["cases"] == {}
    assert "小白调用失败" in summary["skipped"]["case_00"]
    assert summary["skipped"]["case_01"].startswith("旧版缺")


@pytest.mark.parametrize("new_kwargs, message", [
    ({"versions": (7, 8)}, "模板版本相同"),
    ({"versions": (8, 9), "model": "other"}, "model 不同"),
    ({"versions": (8, 9), "dry_run": True}, "dry-run"),
])
async def test_run_refuses_runs_that_are_not_comparable(tmp_path, new_kwargs, message):
    _write_run(tmp_path, "old", (7, 8))
    _write_run(tmp_path, "new", **new_kwargs)
    client = _FakeClient('{"flags": []}')
    with pytest.raises(ValueError, match=message):
        await nr.run("old", "new", runs_dir=tmp_path, client=client)
    assert client.prompts == []
