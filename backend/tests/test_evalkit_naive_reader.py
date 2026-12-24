"""小白读者(evalkit/naive_reader.py)单测。假 client,零真实 API 调用。

核心红线:没被挑中的句子一个字都不能变;改写不能多出命理词和数字;模型答错格式要报错,不能当成
「没毛病」。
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


class _FakeClient:
    """按 prompt 认出是小白 / 编辑挑句 / 编辑改句,各回一段固定文字。"""
    provider, model = "fake", "fake-checker"

    def __init__(self, reader: str = '{"flags": []}', detect: str = '{"flags": []}',
                 rewrite: str = '{"edits": []}'):
        self.replies = {"第一次付钱看命书": reader, "挑出需要改的句子": detect, "要改的句子：": rewrite}
        self.prompts: list[str] = []

    async def interpret(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return next(reply for mark, reply in self.replies.items() if mark in prompt)


# ---------- 切句 / 改句 ----------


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


def test_apply_changes_touches_only_the_listed_sentences():
    outputs = _outputs()
    changed, kept = nr.apply_changes(
        outputs, nr.number_sentences(outputs), {2: "别人没做过的，你自己查。", 3: ""})
    behavior = changed["m1_talent"]["innate"][0]["behavior"]
    assert behavior == "你学东西很深。别人没做过的，你自己查。"
    assert changed["m1_talent"]["innate"][0]["evidence"] == "偏印权重 10。"
    assert changed["m2_high_low"] == outputs["m2_high_low"]
    assert kept == set()
    assert outputs == _outputs()


def test_apply_changes_keeps_the_line_break_after_a_rewritten_sentence():
    outputs = _outputs()
    changed, _ = nr.apply_changes(outputs, nr.number_sentences(outputs), {2: "你自己查。"})
    assert changed["m1_talent"]["innate"][0]["behavior"] == "你学东西很深。你自己查。\n这是你的底色。"


def test_apply_changes_never_empties_a_field():
    outputs = _outputs()
    changed, kept = nr.apply_changes(outputs, nr.number_sentences(outputs), {1: "", 2: "", 3: ""})
    assert changed["m1_talent"]["innate"][0]["behavior"] == "你学东西很深。"
    assert kept == {1}


@pytest.mark.parametrize("new, added", [
    ("你学得深。", []), ("你偏印重。", ["偏印"]), ("你 38 岁学得深。", ["38"]), ("你缺水。", ["水"]),
])
def test_added_facts_catches_new_terms_and_numbers(new, added):
    assert nr.added_facts("你学东西很深。", new) == added


# ---------- 小白与编辑 ----------


def test_checkers_see_finished_text_only():
    """看到的是成品:有小标题和编号,没有命理依据。"""
    outputs = _outputs()
    text = nr.numbered_text(outputs, nr.number_sentences(outputs))
    assert "【天赋能力 1 埋头钻研 · 平时的样子】" in text
    assert "1. 你学东西很深。" in text
    assert "偏印权重" not in text


def test_parse_flags_accepts_empty_list_string_ids_and_repeats():
    sentences = nr.number_sentences(_outputs())
    assert nr.parse_flags('{"flags": []}', sentences, nr.READER_TYPES) == []
    raw = json.dumps({"flags": [{"id": "4", "type": "重复", "question": "不是说过了吗"},
                                {"id": 4, "type": "空话", "question": "又挑一次"}]})
    assert nr.parse_flags(raw, sentences, nr.READER_TYPES, need_question=True) == [
        nr.Flag(4, "重复", "不是说过了吗")]


@pytest.mark.parametrize("raw", [
    "我觉得都挺好",
    "{}",
    '{"flags": ["3"]}',
    '{"flags": [{"id": 999, "type": "重复", "question": "x"}]}',
    '{"flags": [{"id": true, "type": "重复", "question": "x"}]}',
    '{"flags": [{"id": 1, "type": "套话", "question": "x"}]}',
    '{"flags": [{"id": 1, "type": "重复", "question": " "}]}',
])
def test_parse_flags_rejects_malformed_output(raw: str):
    with pytest.raises(ValueError):
        nr.parse_flags(raw, nr.number_sentences(_outputs()), nr.READER_TYPES, need_question=True)


async def test_editor_rewrites_deletes_and_reports_what_it_refused():
    outputs = _outputs()
    client = _FakeClient(
        detect='{"flags": [{"id": 1, "type": "拔高"}, {"id": 2, "type": "句子太绕"},'
               ' {"id": 3, "type": "故作深刻"}, {"id": 4, "type": "多余说明"}]}',
        rewrite='{"edits": [{"id": 1, "text": "你偏印重，学得深。"}, {"id": 2, "text": "你自己查。"},'
                ' {"id": 3, "text": ""}]}')
    review = await nr.ask_editor(outputs, nr.number_sentences(outputs), client)
    assert review.changes == {2: "你自己查。", 3: ""}
    assert "偏印" in review.rejected[1] and "没给改法" in review.rejected[4]
    assert "1（拔高）" in client.prompts[1]


async def test_editor_skips_the_rewrite_call_when_nothing_is_flagged():
    outputs, client = _outputs(), _FakeClient()
    assert await nr.ask_editor(outputs, nr.number_sentences(outputs), client) == nr.Review([], {}, {})
    assert len(client.prompts) == 1


async def test_editor_may_not_touch_sentences_it_did_not_flag():
    client = _FakeClient(detect='{"flags": [{"id": 3, "type": "故作深刻"}]}',
                         rewrite='{"edits": [{"id": 1, "text": "改"}, {"id": 3, "text": ""}]}')
    with pytest.raises(ValueError, match="编号不存在"):
        await nr.ask_editor(_outputs(), nr.number_sentences(_outputs()), client)


def test_tell_rates_counts_per_thousand_characters():
    output = {"m1_talent": {"one_leverage": "你不是慢，而是很稳——这条「钻研通道」最粗。"}, "m2_high_low": {}}
    assert nr.body_chars(output) == 16
    assert nr.tell_rates([output, output]) == {
        "破折号": 62.5, "「」标签": 62.5, "工程腔": 62.5, "不是…而是": 62.5}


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


async def _trial(tmp_path):
    _write_run(tmp_path, "old", (7, 8))
    _write_run(tmp_path, "new", (8, 9))
    client = _FakeClient(
        reader='{"flags": [{"id": 3, "type": "空话", "question": "底色是什么"}]}',
        detect='{"flags": [{"id": 2, "type": "句子太绕"}, {"id": 3, "type": "故作深刻"}]}',
        rewrite='{"edits": [{"id": 2, "text": "你自己查。"}, {"id": 3, "text": ""}]}')
    summary = await nr.run("old", "new", runs_dir=tmp_path, client=client, seed=1)
    return summary, client


async def test_run_writes_blind_sheet_without_leaking_the_answer(tmp_path):
    summary, client = await _trial(tmp_path)
    assert len(client.prompts) == 3 and not any("old 的正文" in p for p in client.prompts)
    assert summary["same_model"] is False
    read = {n: (summary["out_dir"] / n).read_text(encoding="utf-8")
            for n in ("blind.md", "mark.md", "edits.md", "key.json")}

    choices, old_part = read["blind.md"].split("## case_00")[1].split("### 旧版")
    assert all(f"### {side}" in choices for side in nr.SIDES)
    assert not any(word in choices for word in ("旧版", "新版", "小白", "编辑"))
    assert "old 的正文" in old_part and "old 的正文" not in choices
    assert "- [ ] 3. 这是你的底色。" in read["mark.md"] and "小白" not in read["mark.md"]

    case = json.loads(read["key.json"])["cases"]["case_00"]
    assert sorted(case["order"].values()) == sorted(["新版", "小白删句", "编辑改句"])
    assert case["flagged"] == {"小白删句": [3], "编辑改句": [2, 3]}
    assert case["chars"]["小白删句"] == case["chars"]["新版"] - len("这是你的底色")
    assert "小白问：底色是什么" in read["edits.md"] and "改成：你自己查。" in read["edits.md"]
    assert "| 旧版 |" in read["edits.md"] and "| 编辑改句 |" in read["edits.md"]


async def test_score_compares_both_methods_with_human_marks(tmp_path):
    summary, _ = await _trial(tmp_path)
    mark = summary["out_dir"] / "mark.md"
    with pytest.raises(ValueError, match="还没有划"):
        nr.score(summary["out_dir"])

    text = mark.read_text(encoding="utf-8")
    mark.write_text(text.replace("- [ ] 3.", "- [x] 3.").replace("- [ ] 4.", "- [x] 4."),
                    encoding="utf-8")
    table = nr.score(summary["out_dir"])
    total = summary["cases"]["case_00"]["sentences"]
    assert f"{total} 句里你划了 2 句" in table and f"{2 / total:.0%}" in table
    assert "| 小白删句 | 1 | 100% | 50% |" in table
    assert "| 编辑改句 | 2 | 50% | 50% |" in table

    mark.write_text(text.replace("- [ ] 3. 这是你的底色。\n", ""), encoding="utf-8")
    with pytest.raises(ValueError, match="对不上"):
        nr.score(summary["out_dir"])


async def test_run_reports_cases_it_could_not_compare(tmp_path):
    _write_run(tmp_path, "old", (7, 8), cases=("case_00",))
    _write_run(tmp_path, "new", (8, 9), cases=("case_00", "case_01"))
    summary = await nr.run("old", "new", runs_dir=tmp_path, client=_FakeClient(reader="不是 JSON"))
    assert summary["cases"] == {}
    assert "挑句或改句失败" in summary["skipped"]["case_00"]
    assert summary["skipped"]["case_01"].startswith("旧版缺")


@pytest.mark.parametrize("new_kwargs, message", [
    ({"versions": (7, 8)}, "模板版本相同"),
    ({"versions": (8, 9), "model": "other"}, "model 不同"),
    ({"versions": (8, 9), "dry_run": True}, "dry-run"),
])
async def test_run_refuses_runs_that_are_not_comparable(tmp_path, new_kwargs, message):
    _write_run(tmp_path, "old", (7, 8))
    _write_run(tmp_path, "new", **new_kwargs)
    client = _FakeClient()
    with pytest.raises(ValueError, match=message):
        await nr.run("old", "new", runs_dir=tmp_path, client=client)
    assert client.prompts == []
