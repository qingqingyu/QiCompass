import SwiftUI
import XCTest
@testable import QiCompass

/// 日期弹层实时读数(`BirthPillarPreview`):查节气表推出的三柱与 lunar_python 直排一致
/// (夹具值由 backend venv 的 lunar_python 1.4.8 `Solar…getEightChar()` + `setSect(1)` 算出,
/// 与 `tools/export_ios_solar_terms.py` 的自检同源)。
final class BirthPillarPreviewTests: XCTestCase {

    /// 出生地日历(只借时区):中国 UTC+8、纽约、以及 1988 年夏令时期间仍按 IANA 规则的上海。
    private static var china: Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        return calendar
    }

    private static var newYork: Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "America/New_York")!
        return calendar
    }


    private func ganzhi(_ pillar: BirthPillarPreview.Pillar?) -> String? {
        pillar?.ganzhi
    }

    // MARK: - 生成表

    func testGeneratedTableCovers1900To2100WithTwelveTermsPerYear() throws {
        XCTAssertEqual(SolarTermTable.firstYear, 1900)
        XCTAssertEqual(SolarTermTable.lastYear, 2100)
        XCTAssertEqual(SolarTermTable.ganzhi60.count, 60)
        XCTAssertEqual(SolarTermTable.ganzhi60.first, "甲子")
        XCTAssertEqual(SolarTermTable.ganzhi60[11], "乙亥")
        XCTAssertEqual(SolarTermTable.ganzhi60.last, "癸亥")
        let rows = try XCTUnwrap(SolarTermTable.yearRows, "生成表解析失败(格式坏了会先记 error 日志)")
        XCTAssertEqual(rows.count, 201)
        XCTAssertEqual(rows[1995 - 1900].yearIndex, 11, "1995 立春后 = 乙亥")
        XCTAssertEqual(rows[1995 - 1900].jie[1].month, 2, "下标 1 = 立春")
        XCTAssertEqual(rows[1995 - 1900].jie[1].day, 4)
        XCTAssertEqual(rows[1995 - 1900].jie[1].hour, 15)
        XCTAssertEqual(rows[1995 - 1900].jie[1].monthIndex, 14, "立春后 = 戊寅月")
    }

    // MARK: - 定值日期(与 lunar_python 直排逐柱相等)

    func testAppFixtureChart_1995_02_18() {
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 18, time: (9, 40), in: Self.china)
        XCTAssertEqual(preview?.year, .fixed(index: 11), "乙亥")
        XCTAssertEqual(preview?.month, .fixed(index: 14), "戊寅")
        XCTAssertEqual(preview?.day, .fixed(index: 16), "庚辰")
        XCTAssertEqual(preview?.zodiac, "Pig")
        XCTAssertEqual(preview?.yearGanElement, "wood")
    }

    func testReferenceDates() {
        // (日期, 时刻, 年, 月, 日)——lunar_python 直排
        let cases: [(Int, Int, Int, (Int, Int)?, String, String, String)] = [
            (1988, 5, 21, (12, 0), "戊辰", "丁巳", "丙子"),
            (2000, 1, 1, (12, 0), "己卯", "丙子", "戊午"),
            (1990, 3, 21, (12, 0), "庚午", "己卯", "乙酉"),     // 表盘初始位置的日期
            (1995, 1, 15, (12, 0), "甲戌", "丁丑", "丙午"),     // 小寒后、立春前:年仍算上一年
            (1995, 3, 6, (20, 0), "乙亥", "己卯", "丙申"),     // 惊蛰当天,交节 10 小时后
            (1986, 2, 5, (12, 0), "丙寅", "庚寅", "庚辰"),
            (2100, 12, 31, (12, 0), "庚申", "戊子", "丁未"),   // 表尾
        ]
        for (y, m, d, time, year, month, day) in cases {
            let preview = BirthPillarPreview.resolve(year: y, month: m, day: d, time: time, in: Self.china)
            XCTAssertEqual(ganzhi(preview?.year), year, "\(y)-\(m)-\(d) 年柱")
            XCTAssertEqual(ganzhi(preview?.month), month, "\(y)-\(m)-\(d) 月柱")
            XCTAssertEqual(ganzhi(preview?.day), day, "\(y)-\(m)-\(d) 日柱")
        }
    }

    func testTimeUnknownUsesNoonSideOfTermBoundaries() {
        // 时辰未知:交节日整日按交界处理;非交节日与正午排盘一致
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 18, time: nil, in: Self.china)
        XCTAssertEqual(preview?.year, .fixed(index: 11))
        XCTAssertEqual(preview?.day, .fixed(index: 16))
    }

    // MARK: - 交界

    func testLichunDayWithUnknownHourGivesBothCandidates() {
        // 1995-02-04 15:12 立春:时辰未知 → 年、月都给两侧候选,生肖不猜
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: nil, in: Self.china)
        XCTAssertEqual(preview?.year, .boundary(before: 10, after: 11), "甲戌 / 乙亥")
        XCTAssertEqual(preview?.month, .boundary(before: 13, after: 14), "丁丑 / 戊寅")
        XCTAssertNil(preview?.zodiac, "交界日不猜生肖(与 S08 降级态同纪律)")
        XCTAssertNil(preview?.yearGanElement)
        XCTAssertEqual(preview?.day, .fixed(index: 2), "日柱不受交节影响:丙寅")
    }

    func testLichunDayWithinWindowStillBoundary() {
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: (17, 0), in: Self.china)
        XCTAssertEqual(preview?.year, .boundary(before: 10, after: 11), "离交节 1h48m < 3h,按交界")
    }

    func testLichunDayAfterWindowResolves() {
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: (20, 0), in: Self.china)
        XCTAssertEqual(preview?.year, .fixed(index: 11), "乙亥")
        XCTAssertEqual(preview?.month, .fixed(index: 14), "戊寅")
        XCTAssertEqual(preview?.month, .fixed(index: 14, termDay: false), "过了半宽不算节气日")
        XCTAssertEqual(preview?.zodiac, "Pig")
    }

    func testLichunDayBeforeWindowResolvesPreviousYear() {
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: (9, 0), in: Self.china)
        XCTAssertEqual(preview?.year, .fixed(index: 10), "甲戌")
        XCTAssertEqual(preview?.month, .fixed(index: 13), "丁丑")
        XCTAssertEqual(preview?.zodiac, "Dog")
    }

    func testNonLichunTermDayShowsPostTermPillarFlagged() {
        // 惊蛰 1995-03-06 09:16:时辰未知 / 交节前 20 分钟 → 取交节后的月柱并标节气日;晚上则定值
        let unknown = BirthPillarPreview.resolve(year: 1995, month: 3, day: 6, time: nil, in: Self.china)
        XCTAssertEqual(unknown?.month, .fixed(index: 15, termDay: true), "己卯 · 节气日")
        XCTAssertEqual(unknown?.year, .fixed(index: 11), "年柱不受影响")
        let morning = BirthPillarPreview.resolve(year: 1995, month: 3, day: 6, time: (9, 0), in: Self.china)
        XCTAssertEqual(morning?.month, .fixed(index: 15, termDay: true))
        let evening = BirthPillarPreview.resolve(year: 1995, month: 3, day: 6, time: (20, 0), in: Self.china)
        XCTAssertEqual(evening?.month, .fixed(index: 15, termDay: false))
    }

    // MARK: - 日柱

    func testDayPillarMovesToNextDayAfter23() {
        // 2024-05-20:00:00–22:59 = 甲申,23:00 后 = 乙酉(setSect(1);docs/时辰未知-slices/S02 同例)
        let before = BirthPillarPreview.resolve(year: 2024, month: 5, day: 20, time: (22, 59), in: Self.china)
        XCTAssertEqual(before?.day, .fixed(index: 20), "甲申")
        let after = BirthPillarPreview.resolve(year: 2024, month: 5, day: 20, time: (23, 30), in: Self.china)
        XCTAssertEqual(after?.day, .fixed(index: 21), "乙酉")
    }

    func testDayIndexArithmetic() {
        XCTAssertEqual(SolarTermTable.dayIndex(year: 1900, month: 1, day: 1, lateNight: false), SolarTermTable.dayAnchor)
        XCTAssertEqual(SolarTermTable.dayIndex(year: 1900, month: 1, day: 2, lateNight: false),
                       (SolarTermTable.dayAnchor + 1) % 60)
        XCTAssertEqual(SolarTermTable.dayIndex(year: 1900, month: 1, day: 1, lateNight: true),
                       (SolarTermTable.dayAnchor + 1) % 60)
        // 闰年:2000-02-29 存在
        XCTAssertEqual(SolarTermTable.dayIndex(year: 2000, month: 2, day: 29, lateNight: false), 53, "丁巳(闰日)")
        // 输入来自系统日期表盘,总是合法日期;Calendar 对非法组件会顺延而不是失败,这里不替它校验
        XCTAssertEqual(SolarTermTable.dayIndex(year: 2001, month: 3, day: 1, lateNight: false),
                       SolarTermTable.dayIndex(year: 2001, month: 2, day: 29, lateNight: false))
    }

    // MARK: - 出表

    func testOutOfRangeReturnsNil() {
        XCTAssertNil(BirthPillarPreview.resolve(year: 1899, month: 6, day: 1, time: nil, in: Self.china))
        XCTAssertNil(BirthPillarPreview.resolve(year: 2101, month: 6, day: 1, time: nil, in: Self.china))
        XCTAssertNil(BirthPillarPreview.resolve(year: 1900, month: 1, day: 15, time: nil, in: Self.china), "1900 年立春前,上一年不在表里")
        XCTAssertNotNil(BirthPillarPreview.resolve(year: 1900, month: 6, day: 1, time: nil, in: Self.china))
        XCTAssertNil(BirthPillarPreview.resolve(year: 1995, month: 13, day: 1, time: nil, in: Self.china))
        XCTAssertNil(BirthPillarPreview.resolve(year: 1995, month: 0, day: 1, time: nil, in: Self.china))
    }

    // MARK: - 海外 / 夏令时:年 / 月柱按绝对时刻(与后端 core/term_clock.py 同口径)

    func testNewYorkLichunDayFollowsAbsoluteInstant() {
        // 纽约 1995-02-04 10:00 = 北京 23:00,立春 15:12 已过 → 乙亥 / 戊寅(按当地钟面直接比会读成甲戌 / 丁丑)
        let after = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: (10, 0), in: Self.newYork)
        XCTAssertEqual(after?.year, .fixed(index: 11), "乙亥")
        XCTAssertEqual(after?.month, .fixed(index: 14), "戊寅")
        XCTAssertEqual(after?.zodiac, "Pig")
        XCTAssertEqual(after?.day, .fixed(index: 2), "日柱仍按当地日期:丙寅")
        // 纽约 1995-02-03 10:00 = 北京 02-03 23:00,立春前整天 → 甲戌 / 丁丑
        let before = BirthPillarPreview.resolve(year: 1995, month: 2, day: 3, time: (10, 0), in: Self.newYork)
        XCTAssertEqual(before?.year, .fixed(index: 10), "甲戌")
        XCTAssertEqual(before?.zodiac, "Dog")
    }

    func testNewYorkWithinBoundaryWindowStillBoundary() {
        // 纽约 02:00 = 北京 15:00,离立春 15:12 不足 3 小时 → 交界(真太阳时修正客户端不算)
        let preview = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: (2, 0), in: Self.newYork)
        XCTAssertEqual(preview?.year, .boundary(before: 10, after: 11))
        XCTAssertEqual(preview?.month, .boundary(before: 13, after: 14))
        XCTAssertNil(preview?.zodiac)
    }

    func testNewYorkJingzheDayMonthFollowsAbsoluteInstant() {
        // 纽约 1995-03-06 08:00 = 北京 21:00,惊蛰 09:16 已过 → 己卯
        let preview = BirthPillarPreview.resolve(year: 1995, month: 3, day: 6, time: (8, 0), in: Self.newYork)
        XCTAssertEqual(preview?.month, .fixed(index: 15), "己卯")
        // 纽约 1995-03-05 20:00 = 北京 03-06 09:00,惊蛰前 16 分钟 → 交界窗内,标节气日
        let edge = BirthPillarPreview.resolve(year: 1995, month: 3, day: 5, time: (20, 0), in: Self.newYork)
        XCTAssertEqual(edge?.month, .fixed(index: 15, termDay: true))
    }

    func testNewYorkUnknownHourUsesLocalDayRange() {
        // 纽约 02-04 整天(北京 13:00 → 次日 12:59)跨过立春 → 年 / 月两侧候选
        let lichunDay = BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: nil, in: Self.newYork)
        XCTAssertEqual(lichunDay?.year, .boundary(before: 10, after: 11))
        XCTAssertEqual(lichunDay?.month, .boundary(before: 13, after: 14))
        // 纽约 02-05 整天已过立春 → 定值
        let nextDay = BirthPillarPreview.resolve(year: 1995, month: 2, day: 5, time: nil, in: Self.newYork)
        XCTAssertEqual(nextDay?.year, .fixed(index: 11))
        XCTAssertEqual(nextDay?.month, .fixed(index: 14))
        // 纽约 02-03 整天在立春前 → 定值到上一年
        let previous = BirthPillarPreview.resolve(year: 1995, month: 2, day: 3, time: nil, in: Self.newYork)
        XCTAssertEqual(previous?.year, .fixed(index: 10))
    }

    func testDSTEraChinaClockIsConvertedToStandardTime() {
        // 上海 1988-07-07 07:20 是夏令时钟面(+09)= 北京标准时间 06:20,小暑 05:32 已过;离交节 48 分钟 → 节气日
        var shanghai = Calendar(identifier: .gregorian)
        shanghai.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        let preview = BirthPillarPreview.resolve(year: 1988, month: 7, day: 7, time: (7, 20), in: shanghai)
        XCTAssertEqual(preview?.month, .fixed(index: 55, termDay: true), "己未 · 节气日(真太阳时修正后排盘后才能定)")
        // 同一天 20:00 夏令时钟面 = 标准 19:00,离交节远 → 定值己未
        let evening = BirthPillarPreview.resolve(year: 1988, month: 7, day: 7, time: (20, 0), in: shanghai)
        XCTAssertEqual(evening?.month, .fixed(index: 55))
    }

    // MARK: - 人格前半句

    func testPersonalityLeadIsFirstHalfOfPersonalityText() {
        for zodiac in ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
                      "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"] {
            let full = ZodiacHelper.personalityText(forZodiac: zodiac)
            let lead = BirthPillarPreview.personalityLead(forZodiac: zodiac)
            XCTAssertFalse(lead.isEmpty, zodiac)
            XCTAssertTrue(full.hasPrefix(lead), "\(zodiac):前半句须是全文的前缀")
            XCTAssertLessThan(lead.count, full.count, "\(zodiac):人格句都分两半,前半句应短于全文")
            XCTAssertFalse(lead.contains("；") || lead.contains("; "), "\(zodiac):前半句不带分号")
        }
    }

    // MARK: - 日期行

    func testDateLinePerLanguage() {
        XCTAssertEqual(BirthPillarLiveView.dateLine(year: 1995, month: 2, day: 18, language: .zh), "1995 年 2 月 18 日")
        XCTAssertEqual(BirthPillarLiveView.dateLine(year: 1995, month: 2, day: 18, language: .zhHant), "1995 年 2 月 18 日")
        XCTAssertEqual(BirthPillarLiveView.dateLine(year: 1995, month: 12, day: 25, language: .en), "Dec 25, 1995")
    }

    // MARK: - 视图冒烟

    func testLiveViewRenderSmoke() throws {
        let preview = try XCTUnwrap(BirthPillarPreview.resolve(year: 1995, month: 2, day: 18, time: (9, 40), in: Self.china))
        let vc = UIHostingController(rootView: BirthPillarLiveView(preview: preview, year: 1995, month: 2, day: 18))
        let size = vc.view.sizeThatFits(CGSize(width: 329, height: 200))
        XCTAssertGreaterThan(size.height, 40, "读数块须产出可布局内容")
        XCTAssertLessThanOrEqual(size.height, 160, "读数块要留在 medium sheet 的高度预算内")
    }

    func testLiveViewBoundaryRenderSmoke() throws {
        let preview = try XCTUnwrap(BirthPillarPreview.resolve(year: 1995, month: 2, day: 4, time: nil, in: Self.china))
        let vc = UIHostingController(rootView: BirthPillarLiveView(preview: preview, year: 1995, month: 2, day: 4))
        let size = vc.view.sizeThatFits(CGSize(width: 329, height: 200))
        XCTAssertGreaterThan(size.height, 40)
    }
}
