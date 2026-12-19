import XCTest

@testable import QiCompass

/// 今日 tab 视觉改版的纯逻辑守护。2026-12-19 改版(docs/design-ref/today-v2/
/// today-redesign.html):五行细条 TodayElementBars 取代数字对开 + 气泡场;
/// 判定序 TodayElementRank 沿用(旧五行条 dominant/borrow 语义在此延续钉死)。
final class TodayVizLayoutTests: XCTestCase {

    // MARK: - TodayElementBars(2026-12-19 改版:五行细条)

    /// 截图那天的数据(水 100 / 木 50 / 火 50 / 土 0 / 金 0,火↓ 木↓):行序按值
    /// 降序、并列按木火土金水显示序;条长 = 值 / 100;喜忌小标只在 day_signal
    /// 命中的行出现。
    func testBars_screenshotDayRows() {
        let bars = TodayElementBars.make(
            strength: ["木": 50, "火": 50, "土": 0, "金": 0, "水": 100],
            daySignal: [
                DaySignalItemDTO(element: "火", direction: "down"),
                DaySignalItemDTO(element: "木", direction: "down"),
            ])
        XCTAssertEqual(bars?.rows.map(\.element), ["水", "木", "火", "土", "金"])
        XCTAssertEqual(bars?.rows.map(\.value), [100, 50, 50, 0, 0])
        XCTAssertEqual(bars?.rows.map(\.fraction), [1, 0.5, 0.5, 0, 0])
        XCTAssertEqual(bars?.rows.map(\.signal), [nil, "down", "down", nil, nil])
        XCTAssertEqual(bars?.summary(language: .zh), "水最旺，土、金最弱。")
    }

    /// 条长夹取:-5 → 0,0 → 0,50 → 0.5,100 → 1,1000 → 1(客户端不做二次归一)。
    func testBars_fractionClamps() {
        XCTAssertEqual(TodayElementBars.fraction(for: -5), 0)
        XCTAssertEqual(TodayElementBars.fraction(for: 0), 0)
        XCTAssertEqual(TodayElementBars.fraction(for: 50), 0.5)
        XCTAssertEqual(TodayElementBars.fraction(for: 100), 1)
        XCTAssertEqual(TodayElementBars.fraction(for: 1000), 1)
    }

    /// guard 三种 nil:有效键 <2 / 最高值 ≤ 0 / 全相等(没有可比的分布就不画)。
    func testBars_guards() {
        XCTAssertNil(TodayElementBars.make(strength: ["木": 50], daySignal: nil),
                     "单键没有对比")
        XCTAssertNil(TodayElementBars.make(
            strength: ["木": 0, "火": 0, "土": 0, "金": 0, "水": 0], daySignal: nil),
            "全零")
        XCTAssertNil(TodayElementBars.make(strength: ["木": -3, "火": -8], daySignal: nil),
                     "最高值 ≤ 0")
        XCTAssertNil(TodayElementBars.make(strength: ["木": 60, "火": 60, "土": 60], daySignal: nil),
                     "全值相等")
    }

    /// 喜忌映射:up / down / 未命中 → nil;day_signal 空表 → 全 nil(不编喜忌);
    /// 小标文案三语。
    func testBars_signalMapping() {
        let strength = ["水": 100, "木": 50, "火": 40, "土": 30, "金": 20]
        let bars = TodayElementBars.make(
            strength: strength,
            daySignal: [
                DaySignalItemDTO(element: "水", direction: "up"),
                DaySignalItemDTO(element: "木", direction: "down"),
            ])
        XCTAssertEqual(bars?.rows.map(\.signal), ["up", "down", nil, nil, nil])
        let none = TodayElementBars.make(strength: strength, daySignal: [])
        XCTAssertEqual(none?.rows.map(\.signal), [nil, nil, nil, nil, nil],
                       "空表不编喜忌")

        XCTAssertEqual(TodayElementBars.tagText(direction: "up", language: .zh), "喜")
        XCTAssertEqual(TodayElementBars.tagText(direction: "down", language: .zh), "忌")
        XCTAssertEqual(TodayElementBars.tagText(direction: "down", language: .zhHant), "忌")
        XCTAssertEqual(TodayElementBars.tagText(direction: "up", language: .en), "Fav.")
        XCTAssertEqual(TodayElementBars.tagText(direction: "down", language: .en), "Unfav.")
    }

    /// 总结三语 × 并列:单个最弱 / 两个并列最弱 / 两个并列最旺——并列全部列出,
    /// 组内按木火土金水显示序排。
    func testBars_summaryTies() {
        // 单个最旺、单个最弱
        let single = TodayElementBars.make(
            strength: ["水": 100, "木": 60, "火": 40, "土": 20, "金": 10], daySignal: nil)
        XCTAssertEqual(single?.summary(language: .zh), "水最旺，金最弱。")
        XCTAssertEqual(single?.summary(language: .zhHant), "水最旺，金最弱。")
        XCTAssertEqual(single?.summary(language: .en), "Strongest: Water · Weakest: Metal")

        // 两个并列最弱(截图那天:土、金都是 0,不能只写「金最弱」)
        let tieWeak = TodayElementBars.make(
            strength: ["水": 100, "木": 50, "火": 50, "土": 0, "金": 0], daySignal: nil)
        XCTAssertEqual(tieWeak?.summary(language: .zh), "水最旺，土、金最弱。")
        XCTAssertEqual(tieWeak?.summary(language: .zhHant), "水最旺，土、金最弱。")
        XCTAssertEqual(tieWeak?.summary(language: .en),
                       "Strongest: Water · Weakest: Earth, Metal")

        // 两个并列最旺(显示序:木在土前)
        let tieStrong = TodayElementBars.make(
            strength: ["木": 100, "火": 10, "土": 100, "金": 20, "水": 30], daySignal: nil)
        XCTAssertEqual(tieStrong?.summary(language: .zh), "木、土最旺，火最弱。")
        XCTAssertEqual(tieStrong?.summary(language: .en),
                       "Strongest: Wood, Earth · Weakest: Fire")
    }

    /// 右上小注三语:流日十神 +「主事」/「 presides」;EN 零汉字。
    func testBars_headerNote() {
        XCTAssertEqual(TodayElementBars.headerNote(dayRelation: "比肩", language: .zh), "比肩主事")
        XCTAssertEqual(TodayElementBars.headerNote(dayRelation: "伤官", language: .zhHant), "傷官主事")
        let en = TodayElementBars.headerNote(dayRelation: "比肩", language: .en)
        XCTAssertEqual(en, "Companion presides")
        XCTAssertNil(Self.firstCJKScalar(in: en))
    }

    /// a11y 合并朗读:逐行「五行 数值 [+ 喜/忌]」+ 总结,三语。
    func testBars_accessibilityLabel() {
        let bars = TodayElementBars.make(
            strength: ["水": 100, "木": 50, "火": 50, "土": 0, "金": 0],
            daySignal: [
                DaySignalItemDTO(element: "火", direction: "down"),
                DaySignalItemDTO(element: "木", direction: "down"),
            ])
        XCTAssertEqual(
            bars?.accessibilityLabel(language: .zh),
            "水 100、木 50 忌、火 50 忌、土 0、金 0; 水最旺，土、金最弱。")
        XCTAssertEqual(
            bars?.accessibilityLabel(language: .en),
            "Water 100, Wood 50 unfavorable, Fire 50 unfavorable, Earth 0, Metal 0; "
                + "Strongest: Water · Weakest: Earth, Metal")
        let up = TodayElementBars.make(
            strength: ["水": 100, "木": 50, "火": 40, "土": 30, "金": 20],
            daySignal: [DaySignalItemDTO(element: "水", direction: "up")])
        XCTAssertEqual(up?.accessibilityLabel(language: .zh).hasPrefix("水 100 喜、"), true)
    }

    // MARK: - HourRelationShort / 静态三语表

    /// 键集合 == BaziTerms.tenGods zh 键(11,含偏官);zh/hant 两表键一致。
    func testHourRelationShortKeysMatchTenGods() {
        let expected = Set(BaziTerms.tenGods.map(\.zh))
        XCTAssertEqual(Set(HourRelationShort.zh.keys), expected,
                       "新增十神须同步时辰谱短词表(与 HeroShiShenNotes 同款守护)")
        XCTAssertEqual(Set(HourRelationShort.zh.keys), Set(HourRelationShort.hant.keys),
                       "zh/hant 表键必须一致(键为后端简体十神,决策 7)")
        // 未知键 → nil(调用方省略短词,不静默猜)
        XCTAssertNil(HourRelationShort.short("未知星"))
        XCTAssertEqual(HourRelationShort.short("食神"), "食")
        XCTAssertEqual(HourRelationShort.short("伤官", language: .zhHant), "傷")
    }

    /// 信号建议 EN 零汉字(D4 基座纪律延续)。
    func testSignalAdviceEnNoCJK() {
        for isUp in [true, false] {
            let en = TodaySignalAdvice.text(isUp: isUp, language: .en)
            XCTAssertNil(Self.firstCJKScalar(in: en), en)
        }
    }

    /// 底部三栏未知关系 → fallback + 不崩(防御路径)。
    func testBottomColumnsUnknownRelationFallsBack() {
        let pair = TodayBottomColumnsSection.yiJiPair("不存在的星")
        XCTAssertFalse(pair.yi.isEmpty)
        XCTAssertFalse(pair.ji.isEmpty)
    }

    // MARK: 辅助

    private static func firstCJKScalar(in s: String) -> Character? {
        s.first { ch in
            guard let scalar = ch.unicodeScalars.first else { return false }
            return (0x4E00...0x9FFF).contains(scalar.value)
                || (0x3400...0x4DBF).contains(scalar.value)
                || (0xF900...0xFAFF).contains(scalar.value)
                || (0x3000...0x303F).contains(scalar.value)
        }
    }
}
