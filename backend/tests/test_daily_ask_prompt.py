"""daily_ask 模板注册与渲染(问事窗 S4b-1,2026-10-25)。

覆盖:注册与字段清单共享 / 字段上限锁值 / 三语加载渲染 / unknown_hour
放宽集渲染 / 缺盘面字段 422 / ask 专属字段超长 422 / 缺模板版本显式
FileNotFoundError。

ask 专属字段(daily_interpretation / ask_conversation / ask_mode_note /
user_question)由端点注入、不进 REQUIRED_FIELDS 的设计口径见
prompts.py 注释与 MONETIZATION.md §问事窗。
"""

from __future__ import annotations

import pytest

from app.ai.prompts import (
    _FIELD_CHAR_LIMITS,
    PROMPT_VERSIONS,
    REQUIRED_FIELDS,
    render_prompt,
)
from app.errors import InvalidInputError


def _daily_ask_context(**overrides) -> dict:
    ctx = {
        # 盘面字段(daily_fortune 同款清单)
        "day_master": "辛金", "day_master_element": "金",
        "day_master_strength": "balanced",
        "favorable_elements": "土、金", "unfavorable_elements": "木",
        "date": "2026年10月25日", "lunar_date": "九月十六",
        "day_pillar": "辛未", "day_stem": "辛", "day_stem_element": "金",
        "day_branch": "未", "day_branch_element": "土",
        "day_relation": "比肩", "day_chong": "冲丑",
        "hour_pillars_with_relations": "子时(23-1) 比肩",
        "huangli_yi": "独立、立界", "huangli_ji": "争执、攀比",
        # ask 专属字段(服务端注入)
        "daily_interpretation": '{"headline": "比肩当值\\n同气相扶亦暗藏争夺"}',
        "ask_conversation": "（无）",
        "ask_mode_note": "首次提问，直接作答。",
        "user_question": "今天适合去谈判吗？",
    }
    ctx.update(overrides)
    return ctx


class TestDailyAskRegistration:
    def test_registered_with_current_version(self):
        # v3(F2,2026-11-23):en 加「全文用英文作答」指令 + 端点渲染前翻译上下文;
        # v4(2026-12-21 去 AI 味):去身份包装、删金句收尾、加三条文风条款;
        # v5(2026-12-26 去 AI 味):正文不写术语、语气像熟人回话、不替命主补情况
        assert PROMPT_VERSIONS["daily_ask"] == 5

    def test_required_fields_shares_daily_fortune_list(self):
        # 同一 list 对象:盘面契约与 daily_fortune 永不分叉
        assert (REQUIRED_FIELDS["daily_ask"]
                is REQUIRED_FIELDS["daily_fortune"])

    def test_ask_specific_fields_not_in_required(self):
        # iOS builder 不产这些键,进清单会让 check_prompt_sync 误报
        for field in ("user_question", "daily_interpretation",
                      "ask_conversation", "ask_mode_note"):
            assert field not in REQUIRED_FIELDS["daily_ask"]

    def test_ask_field_char_limits_registered(self):
        # 4 档上限显式锁值:daily_interpretation 恰等于默认 4096,行为测试
        # 区分不了「显式注册」与「碰巧默认」,须直锁字典条目
        for field, limit in (("user_question", 200),
                             ("daily_interpretation", 4096),
                             ("ask_conversation", 12288),
                             ("ask_mode_note", 300)):
            assert _FIELD_CHAR_LIMITS[field] == limit, field

    def test_conversation_limit_covers_inject_window_worst_case(self):
        """档 ≥ 注入窗最坏值:末 6 轮 ×(2000 字/轮 + 2 字前缀)+ 5 换行。

        遵守 history 契约(DailyAskTurn.text ≤2000,注入末 6 轮)的客户端
        拼接结果必须能通过长度档——否则输入契约与档自相矛盾(2026-10-26
        S4b 大 review 修正的回归锚点)。"""
        from app.api.daily_ask import _INJECT_TURNS
        worst = _INJECT_TURNS * (2000 + 2) + (_INJECT_TURNS - 1)
        assert _FIELD_CHAR_LIMITS["ask_conversation"] >= worst


class TestDailyAskRender:
    @pytest.mark.parametrize("language,marker", [
        ("zh", "你根据今天的盘面回答命主的问题"),          # v4(去 AI 味):去掉命理师身份包装
        ("zh-hant", "你根據今天的盤面回答命主的問題"),
        ("en", "You answer the chart holder's question from today's chart"),
    ])
    def test_render_three_languages(self, language, marker):
        rendered = render_prompt(
            "daily_ask", _daily_ask_context(), language=language)
        assert marker in rendered
        assert "今天适合去谈判吗" in rendered          # 问题注入
        assert "{user_question}" not in rendered        # 占位符全部填充
        assert "favorable_elements" not in rendered     # 模板不引用喜忌键名

    @pytest.mark.parametrize("language,acknowledge_marker,scope_marker", [
        ("zh", "不辩解", "不得推翻"),
        ("zh-hant", "不辯解", "不得推翻"),
        ("en", "don't defend the reading", "do not overturn"),
    ])
    def test_render_no_arguing_clause_present(self, language,
                                                 acknowledge_marker,
                                                 scope_marker):
        """T8(2026-11-22)两处改动的渲染锚点:不争辩条款 + 一致性约束改窄。

        行为条款只能源于模板文本——LLM 是否照办无法自动化验证,至少锁
        「条款在场」:防未来 bump 版本时误从 v1 复制基底静默丢条款(版本锁
        与 parity 测试均拦不住,同 test_render_unknown_hour_relaxed_set 的
        锚点思路)。"""
        rendered = render_prompt(
            "daily_ask", _daily_ask_context(), language=language)
        assert acknowledge_marker in rendered
        assert scope_marker in rendered

    @pytest.mark.parametrize("language,stop,metaphor,service_tone,not_but,old_closer", [
        ("zh", "说完就停：不写总结句、祝福句、鼓励句", "- 不用比喻和对仗", "- 不写客服腔",
         "- 不写「不是……而是……」", "最后一句收住"),
        ("zh-hant", "說完就停：不寫總結句、祝福句、鼓勵句", "- 不用比喻和對仗", "- 不寫客服腔",
         "- 不寫「不是……而是……」", "最後一句收住"),
        ("en", "Then stop: no closing summary, no blessing, no encouragement",
         "- No metaphors and no parallel pairings", "- No customer-service tone",
         "- No \"It's not X, it's Y\" / \"not just … but …\"", "close with one short line"),
    ])
    def test_render_deai_clauses_present(self, language, stop, metaphor, service_tone,
                                         not_but, old_closer):
        """v4(2026-12-21 去 AI 味)新增行为条款的渲染锚点(三语;daily_ask 没有字节快照)。

        answer 的「说完就停」+ 通用要求三条(不比喻对仗 / 不客服腔 / 不「不是…而是…」)只能
        源于模板文本,至少锁「条款在场」——理由同 test_render_no_arguing_clause_present。
        同时负向锁 v3 的金句收尾指令已删:它与「说完就停」互斥,留着金句收尾会被要回来。
        测试名与断言文案都不嵌版本号(嵌了每次 bump 都得改,版本钉值测试才是记版本的地方);版本只在本文记。"""
        rendered = render_prompt("daily_ask", _daily_ask_context(), language=language)
        for marker in (stop, metaphor, service_tone, not_but):
            assert marker in rendered, f"{language} daily_ask 缺去 AI 味条款:{marker}"
        assert old_closer not in rendered, f"{language} daily_ask 仍残留金句收尾指令(与「说完就停」互斥)"

    @pytest.mark.parametrize("language,markers", [
        ("zh", ("- **不写术语**", "- 命主没说的情况不替他补")),
        ("zh-hant", ("- **不寫術語**", "- 命主沒說的情況不替他補",
                     "- **全文用繁體中文（台灣慣用語）書寫**")),
        ("en", ("- **No chart vocabulary**", "- Do not fill in what the chart holder did not say",
                "- **Write the entire output in English**")),
    ])
    def test_render_plain_speech_clauses_present(self, language, markers):
        """正文不写术语 / 不替命主补情况 / 语言指令三条在场(2026-12-26)。zh-hant 漏掉语言
        指令时模型会整段写成简体(实测过),所以一起锁。"""
        rendered = render_prompt("daily_ask", _daily_ask_context(), language=language)
        for marker in markers:
            assert marker in rendered, f"{language} daily_ask 缺条款:{marker}"

    def test_render_unknown_hour_relaxed_set(self):
        # unknown_hour:S09 放宽的 3 个字段缺失,同一模板仍可渲染
        ctx = _daily_ask_context(day_master_strength="unknown_hour")
        for field in ("favorable_elements", "unfavorable_elements",
                      "hour_pillars_with_relations"):
            ctx.pop(field)
        rendered = render_prompt("daily_ask", ctx)
        # day_master_strength 值原样进 prompt(渲染层分支控制信号,不翻译);
        # 通用要求里的时辰未知诚实指令同模板在场(单模板设计的兜底约束)
        assert "unknown_hour" in rendered
        assert "出生时辰未知" in rendered

    def test_missing_chart_field_raises_422(self):
        ctx = _daily_ask_context()
        del ctx["day_pillar"]
        with pytest.raises(InvalidInputError, match="day_pillar"):
            render_prompt("daily_ask", ctx)

    @pytest.mark.parametrize("field,limit", [
        ("user_question", 200),
        ("ask_conversation", 12288),
        ("ask_mode_note", 300),
    ])
    def test_ask_field_over_limit_raises_422(self, field, limit):
        ctx = _daily_ask_context(**{field: "长" * (limit + 1)})
        with pytest.raises(InvalidInputError, match=field):
            render_prompt("daily_ask", ctx)
