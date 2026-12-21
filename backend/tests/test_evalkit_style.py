"""evalkit 风格检测(evalkit/checks/style.py)单测——去 AI 味的「尺子」(plan S1)。

正样本 = 用户截图原文(docs/去AI味-合盘与问事-plan.md §1,一字不改,按
「第一章 基础相处模式」包一层标题);对照 = 用户认可方向的参考稿。锁的不是
阈值(plan D4:检测器只是信号),而是「这把尺子量得出截图里的毛病、量不出参考稿
的毛病」——尺子漂了(词表 / 切分 / 判据改动)这些断言先红。
"""
from __future__ import annotations

import json
import re

import pytest

from evalkit.checks import style
from evalkit.checks.style import (
    CATEGORIES,
    LANGUAGES,
    METRIC_SPECS,
    MetricSpec,
    WORD_TABLE,
    WORDS_PATH,
    Chapter,
    lint_text,
    load_word_table,
    parse_title_line,
    split_chapters,
    split_sentences,
)
from evalkit.style_fixtures import (
    PLAIN,
    REFERENCE,
    SCREENSHOT,
    SCREENSHOT_ZH_HANT,
)

NAMES = ("你", "data啊")

# 正样本 / 对照 / 负样本文本在 evalkit/style_fixtures.py(单一来源:--dry-run 的 lint 演示
# 与本测试共用同一批;plan §1 截图原文一字不改,参考稿不是模板示例 D8)


def _lint(text: str, *, language: str = "zh", module: str = "compatibility_free",
          names: tuple[str, ...] = NAMES) -> style.StyleReport:
    return lint_text(text, language=language, module=module, names=names)


# ===== 词表 =====


def test_word_table_covers_every_language_and_category():
    for language in LANGUAGES:
        for category in CATEGORIES:
            assert WORD_TABLE[(language, category)], f"{language}/{category} 为空"
    # en 条目不区分大小写(正文句首大写的 Try / Don't 也要命中)
    assert WORD_TABLE[("en", "adv")][0].regex.flags & re.IGNORECASE
    assert WORD_TABLE[("zh", "adv")][0].regex.flags & re.IGNORECASE == 0


def test_categories_derive_from_metric_specs():
    """词表类别从 METRIC_SPECS 派生(单一来源),顺序即出现顺序;结构类指标不在其中。"""
    assert CATEGORIES == (
        "adv", "par", "met", "cli", "not", "lead")
    assert CATEGORIES == tuple(dict.fromkeys(
        spec.category for spec in METRIC_SPECS if spec.category is not None))


def test_word_table_zh_hant_mirrors_zh_entry_counts():
    """zh-hant 条目按 zh 逐条手写繁体(plan S1):每个类别条目数相等——漏写一条,
    繁体用户的那一项指标就恒偏低,对比里像「改好了」。"""
    for category in CATEGORIES:
        assert len(WORD_TABLE[("zh-hant", category)]) == len(WORD_TABLE[("zh", category)]), category


def test_word_table_bad_rows_fail_loud(tmp_path):
    def _write(body: str):
        path = tmp_path / "words.tsv"
        path.write_text(body, encoding="utf-8")
        return path

    good = "zh\tcli\t掂量\nzh-hant\tcli\t掂量\nen\tcli\tnavigat\\w*\n"
    with pytest.raises(ValueError, match="language="):
        load_word_table(_write(good + "ja\tcli\tx\n"))
    with pytest.raises(ValueError, match="3 列"):
        load_word_table(_write(good + "zh\tcli\n"))
    with pytest.raises(ValueError, match="category="):
        load_word_table(_write(good + "zh\tbogus\tx\n"))
    with pytest.raises(ValueError, match="无法编译"):
        load_word_table(_write(good + "zh\tcli\t(\n"))
    with pytest.raises(ValueError, match="pattern 为空"):
        load_word_table(_write(good + "zh\tadv\t   \n"))
    # 首尾空白不替它 strip(有的正则有意以空格起头),但尾随空格会让正则永远匹配不到 → 报错
    with pytest.raises(ValueError, match="首尾有空白"):
        load_word_table(_write(good + "zh\tadv\t别 \n"))
    with pytest.raises(ValueError, match="缺 zh / adv"):
        load_word_table(_write(good))   # 只有 cli 列 → 其它格为空
    with pytest.raises(FileNotFoundError):
        load_word_table(tmp_path / "missing.tsv")


def test_word_table_rejects_duplicate_pattern(tmp_path):
    """同格重复的 pattern 会让一次命中计两次(指标虚高),import 期就报错而不是静默加载。"""
    path = tmp_path / "words.tsv"
    path.write_text(WORDS_PATH.read_text(encoding="utf-8") + "zh\tcli\t掂量\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match="重复"):
        load_word_table(path)


def test_repository_word_table_loads():
    # 仓库里的词表本身合法(import 期已加载;这里再显式跑一遍加载路径)
    table = load_word_table(WORDS_PATH)
    assert set(table) == {(lang, cat) for lang in LANGUAGES for cat in CATEGORIES}


# ===== 正样本:用户截图(plan §1)=====


def test_screenshot_paragraphs_and_chapter_split():
    report = _lint(SCREENSHOT)
    assert report.paragraph_count == 4
    assert report.chapter_count == 1          # 标题行不计入段落
    assert report.char_count > 0


def test_screenshot_advice_endings():
    """四段里三段以建议收尾(留半天缓冲 / 留一两天再定 / 两人都省力)。"""
    adv = _lint(SCREENSHOT).metric("S-ADV")
    assert adv.applicable
    assert adv.count >= 3 and adv.denominator == 4
    assert adv.value >= 0.75
    assert any("留半天缓冲" in h for h in adv.hits)
    assert any("再定" in h for h in adv.hits)


def test_screenshot_parallelism():
    report = _lint(SCREENSHOT)
    par = report.metric("S-PAR")
    assert par.count >= 1
    assert any("来得快、去得快" in h for h in par.hits)
    assert any("快进快出" in h for h in par.hits)
    assert par.value == pytest.approx(par.count / report.char_count * 1000)


def test_screenshot_symmetric_openings():
    sym = _lint(SCREENSHOT).metric("S-SYM")
    assert sym.count >= 2 and sym.value >= 0.5
    # 「你……；data啊……」「你……；她……」两种都算
    assert sum("data啊" in h for h in sym.hits) >= 1
    assert sum("；她" in h for h in sym.hits) >= 1


def test_screenshot_term_leads():
    lead = _lint(SCREENSHOT).metric("S-LEAD")
    assert lead.count >= 2 and lead.value >= 0.5
    assert any("丁火" in h for h in lead.hits)


def test_screenshot_cliches():
    cli = _lint(SCREENSHOT).metric("S-CLI")
    for word in ("掂量", "倔劲", "拍板"):
        assert any(word in h for h in cli.hits), word
    assert cli.count == 3


def test_screenshot_no_punchline_and_low_cv():
    report = _lint(SCREENSHOT)
    assert report.metric("S-PUNCH").count == 0       # 末句 17 个非空白字符(含逗号),超长
    assert 0 < report.metric("S-CV").value < 0.5     # 四段近乎等长,只报告不判好坏


def test_screenshot_zh_hant_scores_like_zh():
    """繁体转写量出与简体相同的命中数(zh-hant 词表逐条跟上了 zh)。"""
    zh = _lint(SCREENSHOT)
    hant = lint_text(SCREENSHOT_ZH_HANT, language="zh-hant",
                     module="compatibility_free", names=NAMES)
    for code in ("S-ADV", "S-PAR", "S-SYM", "S-LEAD", "S-CLI"):
        assert hant.metric(code).count == zh.metric(code).count, code


def test_advice_hit_on_chapter_closing_paragraph_is_tagged_but_counted():
    """D3 允许合盘「整章至多一句提醒,放章末」——这一句正落在 S-ADV 量的位置(末段末句)。
    计数照 plan §S1 口径不变(基线 run 才可比),只给各章最后一段的命中片段尾部加「 [章末]」,
    读报告的人能把模板允许的那一句和段段教练腔分开看(2026-12-22 总 review 补)。"""
    body = "别催她，越问越缩。\n\n她要时间。\n\n留半天再谈。\n\n大事别当场定。\n"
    titled = lint_text("第一章 相处\n\n别催她，越问越缩。\n\n她要时间。\n\n"
                       "第二章 总览\n\n留半天再谈。\n\n大事别当场定。\n",
                      language="zh", module="compatibility_free", names=())
    adv = titled.metric("S-ADV")
    assert adv.count == 3 and adv.denominator == 4
    assert adv.hits == ("¶1 别催她，越问越缩。", "¶3 留半天再谈。", "¶4 大事别当场定。 [章末]")
    # 同样四段没有标题行(整篇是引言区)→ 没有「章末」:计数不变,都不带标记
    untitled = lint_text(body, language="zh", module="compatibility_free", names=())
    assert untitled.metric("S-ADV").count == 3
    assert not any(h.endswith("[章末]") for h in untitled.metric("S-ADV").hits)


# ===== 对照:用户认可方向的参考稿 =====


def test_reference_draft_reads_clean():
    report = _lint(REFERENCE)
    assert report.paragraph_count == 1
    assert report.metric("S-PAR").count == 0     # 「一个追、一个退」是三字短语,不算对仗
    assert report.metric("S-MET").count == 0
    assert report.metric("S-LEAD").count == 0    # 「丁火旺」在句中,不在段首


# ===== 负样本 / 已知误报 =====


def test_plain_paragraph_scores_zero_everywhere():
    report = _lint(PLAIN, module="daily_ask")
    for m in report.metrics:
        if m.applicable:
            assert m.count == 0, m.code
            assert m.value == 0.0, m.code


def test_metaphor_known_false_positive_is_accepted():
    """有意接受的误报(plan S1):「像」的非比喻用法(像他这种情况)计入 S-MET。
    拆词性代价大、误报可从命中片段一眼看出;改掉这条断言 = 改了这个取舍,须同步改
    style.py 模块 docstring 的「已知误报」一节。"""
    report = _lint("像他这种情况，通常过两年就会缓和。", module="daily_ask")
    assert report.metric("S-MET").count == 1


# ===== 词表负向断言:非目标用法不命中(两语同步)=====


def _advice(text: str, language: str) -> int:
    return lint_text(text, language=language, module="compatibility_free",
                     names=()).metric("S-ADV").count


@pytest.mark.parametrize("language", ["zh", "zh-hant"])
def test_advice_marker_excludes_noun_and_verb_senses_of_bie(language):
    """「别」只留祈使义:别人 / 告别 / 别处 / 别称 是名词 / 动词,不是建议。"""
    others, farewell, elsewhere, alias, urge = {
        "zh": ("换成别人也一样。", "好好告别。", "去别处走走。", "别称先不管。", "先别急。"),
        "zh-hant": ("換成別人也一樣。", "好好告別。", "去別處走走。", "別稱先不管。", "先別急。"),
    }[language]
    for non_advice in (others, farewell, elsewhere, alias):
        assert _advice(non_advice, language) == 0, (language, non_advice)
    assert _advice(urge, language) == 1


@pytest.mark.parametrize("language,text", [
    ("zh", "想像力很丰富。"), ("zh-hant", "想像力很豐富。"),
])
def test_metaphor_marker_excludes_xiangxiang(language, text):
    """「想像」不是比喻;zh-hant 的标准写法就是「想像」,不排除的话繁体必误报。"""
    report = lint_text(text, language=language, module="daily_ask", names=())
    assert report.metric("S-MET").count == 0


def test_parallelism_counts_at_paragraph_end_without_punctuation():
    """对仗落在段末、后面没有标点(只接换行)时也要算。"""
    report = _lint("想到就说\n\n情绪来得快、去得快\n\n风风火火、大大咧咧", module="daily_ask")
    assert report.metric("S-PAR").count == 2


# ===== 入参校验 =====


@pytest.mark.parametrize("language", ["zh_cn", "ja", "ZH", ""])
def test_invalid_language_raises(language):
    with pytest.raises(ValueError, match="language="):
        lint_text(PLAIN, language=language, module="daily_ask")


@pytest.mark.parametrize("module", ["daily_fortune", "m0_structure", "compatibility", ""])
def test_invalid_module_raises(module):
    with pytest.raises(ValueError, match="module="):
        lint_text(PLAIN, language="zh", module=module)


# ===== en 正样本 =====


def test_en_not_pattern():
    report = _lint("It's not about the money, it's about being seen.",
                   language="en", module="daily_ask", names=())
    assert report.metric("S-NOT").count == 1
    report = _lint("This is not just a phase but a pattern.",
                   language="en", module="daily_ask", names=())
    assert report.metric("S-NOT").count == 1


@pytest.mark.parametrize("apostrophe", ["'", "’"])
def test_en_markers_accept_straight_and_curly_apostrophe(apostrophe):
    """模型输出弯引号(Don’t / It’s)很常见,撇号两种都要认。"""
    for text in (f"Don{apostrophe}t wait too long.", f"It{apostrophe}s best to wait."):
        report = _lint(text, language="en", module="compatibility_free", names=("you", "Li"))
        assert report.metric("S-ADV").count == 1, text
    report = _lint(f"It{apostrophe}s not about money, it{apostrophe}s about time.",
                   language="en", module="daily_ask", names=())
    assert report.metric("S-NOT").count == 1


@pytest.mark.parametrize("dash_char", ["—", "–"])
def test_en_dash_per_hundred_words(dash_char):
    """em dash 与 en dash 都算(plan 只点名 em dash;en dash 同属模型爱用的插入语)。"""
    text = (f"You tend to speak first {dash_char} she needs time {dash_char} and that gap repeats. "
            "Neither of you names it out loud.")
    report = _lint(text, language="en", module="daily_ask", names=())
    dash = report.metric("S-DASH")
    assert dash.applicable and dash.count == 2
    assert dash.value == pytest.approx(2 / report.word_count * 100)


def test_en_cliches():
    report = _lint("Together you navigate a shared journey that helps you thrive.",
                   language="en", module="daily_ask", names=())
    cli = report.metric("S-CLI")
    assert cli.count == 3
    assert all(any(w in h for w in ("navigate", "journey", "thrive")) for h in cli.hits)


def test_en_advice_and_symmetric_opening():
    text = ("Chapter 1 Basic Interaction Pattern\n\n"
            "You speak first; Xiao Li holds back.\n\n"
            "Try giving her space.\n")
    report = _lint(text, language="en", module="compatibility_free",
                   names=("you", "Xiao Li"))
    assert report.chapter_count == 1 and report.paragraph_count == 2
    assert report.metric("S-SYM").count == 1
    assert report.metric("S-ADV").count == 1
    # 末句「Try giving her space.」短且无盘面事实——按 plan 定义同时算收尾金句
    assert report.metric("S-PUNCH").count == 1


def _en_advice(last_sentence: str) -> int:
    text = f"Chapter 1 Basics\n\nXiao Li holds back. {last_sentence}\n"
    return lint_text(text, language="en", module="compatibility_free",
                     names=("you", "Xiao Li")).metric("S-ADV").count


@pytest.mark.parametrize("sentence", [
    "You should give her more room.",             # 模板点名的 you should
    "You could try waiting a day.",
    "You might want to let him answer first.",
    "It's better to say it tomorrow.",
    "It’d be best to wait.",
    "Give it a day before you decide.",           # 模板点名的 give it a day before
    "Waiting a day works better than pushing.",   # 模板点名的 works better than(句中)
    "Let her come to you.",
    "Perhaps you could name it first.",
])
def test_en_advice_markers_cover_coaching_forms_named_by_the_template(sentence):
    """en 合盘模板「How to write」点名禁止 you should / give it a day before / works better than,
    词表要量得到(2026-12-22 去 AI 味总 review 补):此前只认句首 Try / Consider / Make sure /
    Don't / Give … space,模板禁了尺子不量。只补 en——zh / zh-hant 的 adv 条目与基线 run 的
    metrics.json 口径绑定,不在这里动。"""
    assert _en_advice(sentence) == 1, sentence


@pytest.mark.parametrize("sentence", [
    "You tend to speak first.",
    "Xiao Li usually answers by the next day.",
    "Give her the same answer and the loop repeats.",
])
def test_en_advice_markers_leave_description_alone(sentence):
    """补条只收指点句式:平铺直叙(含不带 space 的 Give …)不算段尾建议。"""
    assert _en_advice(sentence) == 0, sentence


@pytest.mark.parametrize("clause_a,clause_b", [
    ("Help her out", "she waits"),        # her ≠ he
    ("Hello there", "she waits"),         # hello ≠ he
    ("Hers is louder", "Xiao Li waits"),  # hers ≠ he
    ("Shelly speaks", "she waits"),       # Shelly 不是 she(同一人 ≠ 两人)
    ("They push", "the other yields"),    # 第二分句不以代词起头
])
def test_en_symmetric_opening_requires_whole_word_subjects(clause_a, clause_b):
    """en 主语必须是完整的词:裸 find 会把 her / hello 当成 he、Shelly 当成 she。"""
    assert style._is_symmetric_opening(f"{clause_a}; {clause_b}.", "en", ("you", "Xiao Li")) is False


@pytest.mark.parametrize("language,clause_a,clause_b", [
    ("zh", "你们各忙各的", "他们偶尔聚"),
    ("zh-hant", "你們各忙各的", "他們偶爾聚"),
])
def test_zh_symmetric_opening_rejects_plural_pronouns(language, clause_a, clause_b):
    """「你们…；他们…」是两个人群,不是 plan 写的「(你|她|他|names)…;(你|她|他|names)…」。"""
    assert style._is_symmetric_opening(f"{clause_a}；{clause_b}。", language, ()) is False
    # 单数对照:同一句式换成「你 / 他」就是对称开头
    singular_a = clause_a.replace("们", "").replace("們", "")
    singular_b = clause_b.replace("们", "").replace("們", "")
    assert style._is_symmetric_opening(f"{singular_a}；{singular_b}。", language, ()) is True


def test_en_punchline_detected():
    text = ("Chapter 2 Overview\n\n"
            "Both charts lean toward Metal, so decisions come fast.\n\n"
            "Good luck today.\n")
    report = _lint(text, language="en", module="compatibility_free",
                   names=("you", "Xiao Li"))
    assert report.metric("S-PUNCH").count == 1
    assert report.metric("S-PUNCH").hits == ("Good luck today.",)


# ===== 模块形态:问事 =====


def test_daily_ask_skips_advice_metric_and_splits_by_newline():
    report = _lint("宜午前开口。\n先说结论，\n再谈条件。\n\n今天就到这里。",
                   module="daily_ask", names=())
    assert not report.metric("S-ADV").applicable
    assert report.metric("S-ADV").count == 0
    assert report.paragraph_count == 4          # 按 \n 切,空行只是丢掉,不合并
    assert report.chapter_count == 1
    assert report.metric("S-PUNCH").denominator == 1   # 整个 answer 的最后一句
    assert report.metric("S-PUNCH").count == 1         # 「今天就到这里」6 字、无盘面事实


def test_punchline_requires_no_chart_fact():
    """收尾句里的「盘面事实」= 成组的干支 / 五行 / 十神 / 旺衰术语,**不认单字**。"""
    def punch(text: str) -> int:
        return lint_text(text, language="zh", module="daily_ask", names=()).metric("S-PUNCH").count

    assert punch("今天就到这里。") == 1
    assert punch("今天适合把话说开，先把事情摊在桌面上谈清楚再收尾。") == 0   # 超过 14 字
    for fact in ("今天丁火旺。", "两人卯辰相害。", "他火偏旺。", "水火相克。", "她身弱。", "流日冲日主。",
                 "他身旺。", "她偏弱。", "今年财旺。"):
        assert punch(fact) == 0, fact       # 盘面陈述,再短也不是金句
    # 单字落在日常词里(未来 / 日子 / 中午 / 未必 / 金钱)不是盘面事实——单字判会把问事的
    # 收尾金句整类吞掉,而 S-PUNCH 正是 plan S7 点名要「明显下降」的指标
    for plain in ("未来会更好。", "日子会好起来的。", "未必如愿。", "金钱之外还有别的。", "中午出去走走。"):
        assert punch(plain) == 1, plain


def test_en_punchline_chart_fact_is_proper_noun_and_skips_you():
    """en 盘面事实分两组:短语组(day pillar / Ten Gods / Day Master)大小写不敏感;专名组
    (五行 / 干支拼音)大小写敏感,且不收 You(酉)——它与代词无法区分,收了的话
    「You will be fine.」这类最典型的收尾金句全被当成盘面陈述。"""
    def punch(text: str) -> int:
        return lint_text(text, language="en", module="daily_ask", names=()).metric("S-PUNCH").count

    assert punch("You will be fine.") == 1
    assert punch("Trust the timing.") == 1
    assert punch("Fire is strong today.") == 0          # 五行专名 → 盘面陈述
    assert punch("Your Day Master is strong.") == 0
    # 问事模板自己的术语(day pillar / Ten-Gods)小写也要认:这些搭配只在命理语境出现
    for fact in ("The day pillar favors you.", "Your Ten-Gods relationship helps.",
                 "A strong luck pillar carries the day."):
        assert punch(fact) == 0, fact
    # 小写 fire / water 是日常词,不算盘面事实(宁可多报一条金句,也不吞掉整类)
    assert punch("Don't play with fire.") == 1


@pytest.mark.parametrize("language,opening", [
    ("zh", "**小事你丁火旺**，想到就说。"),
    ("zh-hant", "**小事你丁火旺**，想到就說。"),
])
def test_term_lead_window_strips_bold_markers(language, opening):
    """LLM 违约的加粗小标题不该占掉段首 6 字的窗口:去掉 ``**`` 就是术语开头。"""
    lead = lint_text(opening, language=language, module="compatibility_free", names=()).metric("S-LEAD")
    assert lead.count == 1


def test_paragraph_length_cv():
    equal = _lint("第一段内容长度一致。\n\n第二段内容长度一致。\n\n第三段内容长度一致。")
    varied = _lint("短。\n\n这一段明显长得多，写了两句话，还有第三句。\n\n中等长度的一句。")
    assert equal.metric("S-CV").value == 0.0
    assert varied.metric("S-CV").value > 0.3


def test_empty_text_has_no_division_errors():
    report = _lint("   \n\n ", module="daily_ask")
    assert report.paragraph_count == 0 and report.chapter_count == 0
    assert all(m.value == 0.0 for m in report.metrics)


def test_zh_dash_not_counted():
    assert not _lint(PLAIN).metric("S-DASH").applicable


# ===== 切分 =====


@pytest.mark.parametrize("line,expected", [
    ("第一章 基础相处模式", "第一章 基础相处模式"),
    ("第一章：互补与冲突总览", "第一章 互补与冲突总览"),
    ("第二章互补与冲突总览", "第二章 互补与冲突总览"),
    ("**第一章 五行共振**", "第一章 五行共振"),
    ("  第四章 流年同步  ", "第四章 流年同步"),
    ("Chapter 1 Basic Interaction Pattern", "Chapter 1 Basic Interaction Pattern"),
    ("Chapter 2: Money Rhythm", "Chapter 2 Money Rhythm"),
    ("Chapter 3. Annual Synchronicity", "Chapter 3 Annual Synchronicity"),
    # 词间连续空格:iOS 的 split(omittingEmptySubsequences: true) 会跨过去(swift 实测),
    # 这里镜像;章名只是标识,顺手去首尾空白
    ("Chapter  1  Basic Interaction Pattern", "Chapter 1 Basic Interaction Pattern"),
    ("Chapter 1  Basic Interaction Pattern", "Chapter 1 Basic Interaction Pattern"),
    ("Chapter  1 Basic Interaction Pattern", "Chapter 1 Basic Interaction Pattern"),
])
def test_parse_title_line_tolerates_ios_variants(line, expected):
    assert parse_title_line(line) == expected


@pytest.mark.parametrize("line", [
    "第一章",                 # 没有章名(iOS 同款:rest 为空不算标题)
    "第九章 流年",            # 章号超出 1..8
    "Chapter 9 Too Many",     # 同上
    "Chapter one Words",      # 序号非数字
    "Chapter ² Title",        # 上标数字:isdigit() 为真但 int() 会抛——必须是「非标题行」而不是异常
    "Chapter ① Title",
    "Chapter 0_1 Title",      # 下划线 int() 认、Swift Int() 不认 → 镜像 iOS 拒绝
    "这一章讲沟通。",          # 「章」不在第三位
    "The first chapter is here",
    "",
])
def test_parse_title_line_rejects_non_titles(line):
    assert parse_title_line(line) is None


def test_split_chapters_lead_and_single_newline_paragraphs():
    text = ("以下是解读。\n\n第一章 相处\n\n第一段第一行，\n第一段第二行。\n\n第二段。\n"
            "第二章 总览\n\n只有一段。")
    chapters = split_chapters(text)
    assert [c.title for c in chapters] == ["", "第一章 相处", "第二章 总览"]
    assert chapters[0].paragraphs == ("以下是解读。",)
    # 段内单换行保留为同一段(iOS 渲染同款);空行才是段界
    assert chapters[1].paragraphs == ("第一段第一行，\n第一段第二行。", "第二段。")
    assert chapters[2].paragraphs == ("只有一段。",)


def test_split_chapters_without_title_keeps_everything_as_lead():
    chapters = split_chapters("没有标题的一段。\n\n另一段。")
    assert chapters == [Chapter(title="", paragraphs=("没有标题的一段。", "另一段。"))]


def test_split_sentences_boundaries():
    assert split_sentences("宜午前开口。别拖到下午！可以吗？") == [
        "宜午前开口。", "别拖到下午！", "可以吗？"]
    # 半角句点:后随空白才算句界(3.5 不切);收尾引号归前句;段内换行 = 句界
    assert split_sentences("Leave by 3.5 pm. Don't wait.") == [
        "Leave by 3.5 pm.", "Don't wait."]
    # 缩写**不**豁免(已知取舍,见 style.py 模块 docstring):e.g. / Mr. 后的句点同样后随空白,照切
    assert split_sentences("Talk to them, e.g. tonight. Don't wait.") == [
        "Talk to them, e.g.", "tonight.", "Don't wait."]
    assert split_sentences("她说：“先等等。”然后走了。") == ["她说：“先等等。”", "然后走了。"]
    assert split_sentences("先说结论，\n再谈条件。") == ["先说结论，", "再谈条件。"]
    assert split_sentences("") == []


def test_split_chapters_line_breaks_follow_ios_newlines():
    r"""换行口径对齐 iOS ``components(separatedBy: .newlines)``:U+2028 在 Swift 那边也是
    换行(swift 实测 ``"第一章 A\u{2028}x"`` 切成两行),这里同样把标题行截断。"""
    chapters = split_chapters("第一章 A\u2028x是y。\n\n第二章 B\n\nz。")
    assert chapters == [
        Chapter(title="第一章 A", paragraphs=("x是y。",)),
        Chapter(title="第二章 B", paragraphs=("z。",)),
    ]


# ===== 报告结构 =====


# ===== 内部防御分支 =====


def test_word_metric_rejects_structural_spec_and_unknown_unit():
    """结构类指标误走词表路径、或词表类指标的 unit 不是 per_1k / count → 显式报错
    (而不是 None 当 key 去查词表 / 静默按「次数」算)。"""
    sym_spec = next(s for s in METRIC_SPECS if s.code == "S-SYM")
    with pytest.raises(ValueError, match="不是词表类指标"):
        style._lint_word_metric(sym_spec, "zh", "", 0)
    bogus_unit = MetricSpec("S-X", "bogus", "ratio", category="cli")
    with pytest.raises(ValueError, match="unit='ratio'"):
        style._lint_word_metric(bogus_unit, "zh", "", 0)


def test_report_metric_order_and_lookup():
    report = _lint(SCREENSHOT)
    assert [m.code for m in report.metrics] == [s.code for s in METRIC_SPECS]
    assert report.metric("S-CLI").name == "套话词"
    with pytest.raises(KeyError):
        report.metric("S-XXX")


@pytest.mark.parametrize("module", ["compatibility_free", "daily_ask"])
@pytest.mark.parametrize("language", ["zh", "zh-hant", "en"])
def test_report_metrics_match_their_specs(language, module):
    """每项产出的 code / name / unit 必须与 METRIC_SPECS 逐项相同——三者只在 METRIC_SPECS
    定义一次(Metric.from_spec),结构类与词表类都不手写字面量,改名不会两处漂移。"""
    report = lint_text(SCREENSHOT if language != "en" else "Chapter 1 Basics\n\nYou go first.\n\nShe waits.",
                       language=language, module=module, names=NAMES)
    for metric, spec in zip(report.metrics, METRIC_SPECS):
        assert (metric.code, metric.name, metric.unit) == (spec.code, spec.name, spec.unit)


def test_report_to_dict_is_json_serializable():
    payload = _lint(SCREENSHOT).to_dict()
    assert json.loads(json.dumps(payload, ensure_ascii=False))["paragraph_count"] == 4
    codes = [m["code"] for m in payload["metrics"]]
    assert codes == [s.code for s in METRIC_SPECS]


def test_hits_carry_snippets_for_manual_review():
    """命中片段是给人判断误报用的:每条命中都要能在片段里看到命中的原词。"""
    cli = _lint(SCREENSHOT).metric("S-CLI")
    assert cli.count == len(cli.hits)
    adv = _lint(SCREENSHOT).metric("S-ADV")
    assert all(h.startswith("¶") for h in adv.hits)
