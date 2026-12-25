import XCTest
@testable import QiCompass

/// 合盘「无运」+ A/B 代号修复回归测试(2026-09-27)。
///
/// 覆盖:
/// - `ChartPayloadDTO.compatibilityPayload`:luck_pillars + calc_rule_snapshot
///   必须随 payload 下发(「无运」根因:此前复用 daily 构造器两字段恒 nil)
/// - `CompatibilityChapterText.parse`:第X章/Chapter N 标题行解析 +
///   老散文本容错(nil 退整段)
final class CompatibilityNamesAndChaptersTests: XCTestCase {

    // MARK: - 夹具

    private func makeBaziResponse() -> BaziResponse {
        let pillar = PillarDTO(
            ganZhi: "甲子",
            gan: "甲", zhi: "子",
            ganElement: "wood", zhiElement: "water",
            hideGan: ["癸"],
            shishenGan: "比肩", shishenZhi: ["正印"],
            nayin: "海中金",
            dishi: "", xunkong: "戌亥"
        )
        let ganzhi = GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金")
        return BaziResponse(
            contentHash: "compat_payload_fix_001",
            trueSolarTime: nil,
            trueSolarOffsetMinutes: 0,
            utcOffsetSeconds: 28800,
            pillars: PillarsDTO(year: pillar, month: pillar, day: pillar, hour: pillar),
            mingGong: ganzhi, shenGong: ganzhi, taiYuan: ganzhi,
            elementBalance: ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3),
            favorableElements: ["木", "水"],
            unfavorableElements: ["土"],
            dayMasterStrength: "balanced",
            tiaoshouApplied: false,
            xijiMethod: "扶抑+调候", patternHint: nil,
            shensha: [],
            luckPillars: [
                LuckPillarDTO(ganZhi: "乙亥", startYear: 2027, endYear: 2036, startAge: 43, endAge: 52),
            ],
            currentLuckPillar: nil, currentYearPillar: nil,
            currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: CalcRuleSnapshotDTO(
                library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
                trueSolarLongitude: 116.4, trueSolarOffsetMinutes: 0,
                schemaVersion: 1, birthTimezone: "Asia/Shanghai",
                hourKnown: true, pillarAmbiguity: nil
            ),
            boundaryWarning: nil,
            yearBranchZodiac: "Rat",
            yearBranchFriends: ["Ox"], yearBranchClash: "Horse"
        )
    }

    // MARK: - compatibilityPayload(「无运」修复)

    func test_compatibilityPayload_带大运与规则快照() throws {
        let payload = ChartPayloadDTO.compatibilityPayload(from: makeBaziResponse())

        XCTAssertEqual(payload.luckPillars?.count, 1,
                       "luck_pillars 必须随合盘 payload 下发(「无运」根因:恒 nil → 后端空表)")
        XCTAssertEqual(payload.luckPillars?.first?.ganZhi, "乙亥")
        XCTAssertNotNil(payload.calcRuleSnapshot, "calc_rule_snapshot 同为合盘必带扩展字段")

        // wire 格式:snake_case 键名对齐后端 ChartPayload
        let data = try APICoder.encoder.encode(payload)
        let obj = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let luck = try XCTUnwrap(obj["luck_pillars"] as? [[String: Any]])
        XCTAssertEqual(luck.first?["gan_zhi"] as? String, "乙亥")
        XCTAssertEqual(luck.first?["start_year"] as? Int, 2027)
        XCTAssertNotNil(obj["calc_rule_snapshot"])
    }

    /// 2026-12-05 拍板:对方称呼上限 20 字;TASK-31.6 起同时不超过后端 40 个码位
    /// (Pydantic 按码位计),截断按字符簇、不切坏 emoji。
    func test_对方称呼_超20字截断_短的原样() {
        XCTAssertEqual(CompatibilityViewModel.partnerAliasMaxLength, 20)
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias("小丽"), "小丽")
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias(""), "")
        let long = String(repeating: "名", count: 45)
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias(long).count, 20)
        XCTAssertEqual(CompatibilityViewModel.partnerAliasMaxScalars, 40)
        let emoji = String(repeating: "👨‍👩‍👧", count: 25)  // 每个 1 个字符簇、5 个码位
        // 20 个字符 = 100 个码位,超后端上限:按码位上限截到 8 个(40 个码位),字符数用不满
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias(emoji), String(repeating: "👨‍👩‍👧", count: 8))
    }

    func test_daily路径from_不带扩展字段_行为不变() throws {
        // daily-fortune 主构造器语义不变(luck/calc 恒 nil,字段不编码)
        let payload = ChartPayloadDTO.from(baziResponse: makeBaziResponse())
        XCTAssertNil(payload.luckPillars)
        XCTAssertNil(payload.calcRuleSnapshot)
        let data = try APICoder.encoder.encode(payload)
        let json = try XCTUnwrap(String(data: data, encoding: .utf8))
        XCTAssertFalse(json.contains("luck_pillars"))
    }

    // MARK: - buildCompatibility 名字注入

    // MARK: - 章节标题行解析

    func test_章节解析_标准v4标题行() throws {
        let text = """
        第一章 基础相处模式

        你倾向于先说结论，小林习惯先想清楚。

        两人的节奏一个快一个稳。

        第二章 互补与冲突总览

        五行互补落在实处。
        """
        let parsed = try XCTUnwrap(CompatibilityChapterText.parse(text))
        XCTAssertNil(parsed.lead)
        XCTAssertEqual(parsed.chapters.count, 2)
        XCTAssertEqual(parsed.chapters[0].numeral, "壹")
        XCTAssertEqual(parsed.chapters[0].title, "基础相处模式")
        XCTAssertEqual(parsed.chapters[0].paragraphs.count, 2, "空行分段")
        XCTAssertEqual(parsed.chapters[1].numeral, "贰")
        XCTAssertEqual(parsed.chapters[1].title, "互补与冲突总览")
        XCTAssertEqual(parsed.chapters[1].paragraphs, ["五行互补落在实处。"])
    }

    func test_章节解析_容错v3冒号与加粗包裹() throws {
        let text = "**第一章：基础相处模式**\n老缓存风格正文一行。"
        let parsed = try XCTUnwrap(CompatibilityChapterText.parse(text))
        XCTAssertEqual(parsed.chapters[0].numeral, "壹")
        XCTAssertEqual(parsed.chapters[0].title, "基础相处模式")
        XCTAssertEqual(parsed.chapters[0].paragraphs, ["老缓存风格正文一行。"])
    }

    func test_章节解析_英文Chapter标题() throws {
        let text = "Chapter 1 Basic Interaction Pattern\n\nBody line one.\n"
        let parsed = try XCTUnwrap(CompatibilityChapterText.parse(text))
        XCTAssertEqual(parsed.chapters[0].numeral, "壹")
        XCTAssertEqual(parsed.chapters[0].title, "Basic Interaction Pattern")
        XCTAssertEqual(parsed.chapters[0].paragraphs, ["Body line one."])
    }

    func test_章节解析_标题前引言归lead() throws {
        let text = "开篇引言一句。\n\n第一章 基础相处模式\n\n正文。"
        let parsed = try XCTUnwrap(CompatibilityChapterText.parse(text))
        XCTAssertEqual(parsed.lead, "开篇引言一句。")
        XCTAssertEqual(parsed.chapters.count, 1)
    }

    func test_章节解析_无标题行返回nil_调用方退整段() {
        XCTAssertNil(CompatibilityChapterText.parse("整段散文，没有任何章节标题行。"))
        XCTAssertNil(CompatibilityChapterText.parse(""))
    }

    // MARK: - 章数(免费两章 + 付费四章在页面上连着编号)

    func test_章数_按正文解析_老散文取产品契约值() {
        typealias Section = CompatibilityInterpretationSection
        let free = "第一章 甲\n正文。\n\n第二章 乙\n正文。"
        let paid = "Chapter 1 A\nBody.\n\nChapter 2 B\nBody.\n\nChapter 3 C\nBody."
        XCTAssertEqual(Section.freeChapterCount(of: free), 2)
        XCTAssertEqual(Section.paidChapterCount(of: paid), 3)
        XCTAssertEqual(Section.freeChapterCount(of: "没有标题行的老散文。"), 2)
        XCTAssertEqual(Section.paidChapterCount(of: "没有标题行的老散文。"), 4)
    }

    // MARK: - 段首句提成小标题(2026-12-25)

    private func lead(_ paragraph: String) -> String? {
        CompatibilityChapterText.splitLeadSentence(paragraph)?.lead
    }

    func test_段首句_按第一句拆_一字不改() throws {
        let zh = try XCTUnwrap(CompatibilityChapterText.splitLeadSentence(
            "说话多半是你先开口。小林常常先停一下。这一停让你慢下来。"))
        XCTAssertEqual(zh.lead, "说话多半是你先开口。")
        XCTAssertEqual(zh.rest, "小林常常先停一下。这一停让你慢下来。")
        let en = try XCTUnwrap(CompatibilityChapterText.splitLeadSentence(
            "You usually speak first. He answers after a pause! It slows you down."))
        XCTAssertEqual(en.lead, "You usually speak first.")
        XCTAssertEqual(en.rest, "He answers after a pause! It slows you down.")
    }

    /// 引号括号里的句号、小数点、编号、缩写、名字首字母都不是句末。
    func test_段首句_不把一句话切成两半() {
        for (paragraph, expected) in [
            ("你常说「算了。」然后先走开。小林会追上来。", "你常说「算了。」然后先走开。"),
            ("小林问：“真的吗？”然后笑了。你也笑。", "小林问：“真的吗？”然后笑了。"),
            ("You said \"Wait.\" and he did. It passed.", "You said \"Wait.\" and he did."),
            ("Dr. Wang speaks first. You listen.", "Dr. Wang speaks first."),
            ("You ask J. Smith first. He waits.", "You ask J. Smith first."),
            ("He gives 2.5 days to a decision. You give one.", "He gives 2.5 days to a decision."),
            ("1. You speak first. He waits.", "1. You speak first."),
            ("He is as quiet as I. You are not.", "He is as quiet as I."),
        ] {
            XCTAssertEqual(lead(paragraph), expected, paragraph)
        }
    }

    func test_段首句_加粗标记成对才拆() {
        XCTAssertEqual(lead("**说话多半是你先开口。**小林常常先停一下。"), "**说话多半是你先开口。**")
        XCTAssertNil(lead("**说话多半是你先开口。小林常常先停一下。**之后再说。"), "拆开后两半都会露出标记")
    }

    func test_段首句_只有一句或太长_整段照正文排() {
        XCTAssertNil(lead("全段只有这一句。"))
        XCTAssertNil(lead("Only one sentence here."))
        XCTAssertNil(lead("没有句号的一段"))
        // 上限按显示宽度 140:70 个汉字(含句号)刚好拆,多一个字就不拆
        XCTAssertNotNil(lead(String(repeating: "长", count: 69) + "。后面还有一句。"))
        XCTAssertNil(lead(String(repeating: "长", count: 70) + "。后面还有一句。"))
    }
}
