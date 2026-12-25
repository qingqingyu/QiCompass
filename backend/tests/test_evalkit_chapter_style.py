"""命书文风尺子(evalkit/chapter_style.py)单测。不调 AI。

红线:数出来的必须真是那种毛病——规定要重复的声明、依据里的十神、「火气」这类平常话都不能算进去。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.ai.prompts import CHAPTER_MODULES
from evalkit import chapter_style as cs

_PROMPT = '前文。\n输出 JSON：\n{\n  "one_leverage": "",\n  "innate": [{ "name": "", "behavior": "" }]\n}\n\n后文。'


def _find(finder, book: dict[str, dict]) -> cs.Findings:
    found = cs.Findings()
    finder(book, found)
    return found


_LINES = ("先看清楚门路再动手去做。", "跟人谈完当天写下说定的话。", "累了就一个人出门走半小时。", "钱分成几份慢慢地往外放。",
          "没想透的念头先放着不说。", "答应别人之前先问清楚期限。", "手边的旧东西舍不得扔掉它。", "人多的场合更愿意听别人讲。")


def _write_run(run: Path, texts: dict[str, str], *, modules=tuple(sorted(CHAPTER_MODULES))) -> Path:
    """一盘命书;八章各写各的一句,texts 里点名的章换成给定的句子。"""
    for module, line in zip(modules, _LINES):
        d = run / "case_00" / module
        d.mkdir(parents=True)
        body = {"one_leverage": texts.get(module, line) + "话不多。这样省事。",
                "innate": [{"name": "看得准", "behavior": "别人懂。"}]}
        (d / "response.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        (d / "prompt.txt").write_text(_PROMPT, encoding="utf-8")
    return run


# ---------- 重复 ----------

def test_repeats_are_split_into_same_chapter_and_across_chapters():
    found = _find(cs.find_repeats, {
        "m1_talent": {"a": "你会把手上的事列出来再决定先做哪件。", "b": "你会把手上的事列出来再决定后做哪件。"},
        "m7_manual": {"a": "先把手上的事列出来再决定先做哪件。", "b": "跟人谈完当天就把说定的话写给对方。"},
    })
    assert len(found.inner_repeats) == 1
    assert len(found.cross_repeats) == 2
    assert found.cross_repeats[0].startswith("m1 你会把手上的事")


def test_declaration_short_sentences_and_non_prose_fields_are_not_repeats():
    same = {"why": "本盘不入常格，引擎不下喜忌结论。先放一放。", "evidence": "偏印权重十，月干透出，日支也有。"}
    found = _find(cs.find_repeats, {"m1_talent": same, "m2_high_low": same, "m3_system": same})
    assert (found.cross_repeats, found.inner_repeats, found.stock_phrases) == ([], [], [])


def test_phrase_counts_only_when_three_chapters_use_it():
    line = "遇到拿不准的事先放一放。"
    two = {"m1_talent": {"a": line}, "m2_high_low": {"a": line}}
    assert _find(cs.find_repeats, two).stock_phrases == []
    assert "拿不准的事先放" in _find(cs.find_repeats, {**two, "m3_system": {"a": line}}).stock_phrases


# ---------- 命理词 ----------

def test_leaked_terms_found_only_where_they_are_not_allowed():
    found = _find(cs.find_leaked_terms, {
        "m0_structure": {"main_axis": {"body": "最重的是偏印。"},
                         "core_loop": {"leak": "约三十二岁起的那十年（癸酉运），你会慢下来。"}},
        "m5_wealth": {"income_forms": [{"friction": "你财星弱，钱一多就坐不住。", "evidence": "财星权重二。"}],
                      "leaks": [{"rule": "如果说话开始带火气，就先写三五行再开口。"}]},
    })
    assert found.leaked_terms == ["m5.income_forms.friction「财星」你财星弱，钱一多就坐不住。"]


# ---------- 键和层次 ----------

def test_key_mismatches_reach_into_lists_and_nested_objects():
    skeleton = cs.template_skeleton(_PROMPT)
    assert cs.key_mismatches({"one_leverage": "好", "innate": [{"name": "a", "behavior": "b"}]}, skeleton) == []
    wrong = {"one_leverage": {"x": 1}, "innate": [{"name": "a", "energy": "gain"}]}
    assert set(cs.key_mismatches(wrong, skeleton)) == {
        ".one_leverage 应为文字", "多 .innate[0].energy", "缺 .innate[0].behavior"}


def test_missing_skeleton_is_an_error_not_a_pass():
    with pytest.raises(ValueError, match="输出 JSON"):
        cs.template_skeleton("模板换了写法")


@pytest.mark.parametrize("module", sorted(CHAPTER_MODULES))
def test_every_current_template_yields_a_skeleton(module: str):
    """现役简体模板都取得到键:模板换了「输出 JSON：」的写法,这里先红。"""
    from app.ai.prompts import PROMPT_VERSIONS, _load_template
    template = _load_template(module, "zh", PROMPT_VERSIONS[module])
    assert cs.template_skeleton(template.replace("{{", "{").replace("}}", "}"))


# ---------- 句式 ----------

def test_chapter_habits_on_a_known_text():
    habits = cs.chapter_habits({"why": "你先看清楚，再动手。你把话说在前面。别人听得懂、也接得住。"})
    assert habits["「你」开头的句子占比"] == pytest.approx(2 / 3)
    assert habits["相邻两句同一个字开头占比"] == pytest.approx(1 / 2)
    assert habits["一句正好两三个小句占比"] == pytest.approx(2 / 3)
    assert habits["「把」每千字"] == pytest.approx(1000 / 24)
    assert cs.chapter_habits({"why": "只有一句话。"}) is None


# ---------- 命令行 ----------

def test_cli_prints_old_and_new_side_by_side(tmp_path: Path, capsys):
    same = "手上的事一件一件列出来，再决定先做哪件。"
    old = _write_run(tmp_path / "old", {"m2_high_low": same, "m7_manual": same})
    new = _write_run(tmp_path / "new", {})
    assert cs.main([str(old), str(new), "--show", "1"]) == 0
    out = capsys.readouterr().out
    assert "|  | 真人 | 同题 AI | old（1 本） | new（1 本） |" in out
    assert "| 两章之间近似重复的句对 / 本 | – | – | 1.0 | 0.0 |" in out
    assert "## old · 两章之间近似重复的句对 / 本:共 1 条\n- case_00 m2 手上的事" in out


def test_cli_skips_unfinished_books_and_fails_when_none_is_complete(tmp_path: Path, capsys):
    run = _write_run(tmp_path / "half", {}, modules=("m0_structure", "m1_talent"))
    assert cs.main([str(run)]) == 2
    err = capsys.readouterr().err
    assert "跳过 half/case_00:缺 m2_high_low" in err and "没有一本八章齐全的命书" in err
