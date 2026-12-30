import XCTest
import SwiftUI
@testable import QiCompass

/// 合盘分享卡卡面文案(`PairShareCardContent`)单测(TASK-36.1,2026-12-14;
/// 2026-12-19 改版「P1 · 四柱全上」后重写)。
///
/// 覆盖:
/// - 3 种日主关系 × 4 种五行值 × 3 种语言:卡面齐全(双盘表四柱 / 四张评估卡 / 中轴短语 / 落款)
/// - 卡面所有文本不含 0–9、不含出生日期和兜底名;不含文案红线的断言词
/// - 双盘表小字:中文 / 繁中 = 纳音(繁中取繁体字形),英文 = 带调拼音 + 纳音英文释义;干支本体恒汉字
/// - 称呼:开关关时对方行标是「对方」,开时是称呼;没有称呼时开关打开也回落「对方」;发卡人恒「我」
/// - 回退:守卫没过 → 中轴只显后端标签;解释表查不到 → 只显值;五行值为空 → 五行卡不上;
///   双盘源缺失 → 不放表、退回「甲木 · 丁火」标题行;后端没给生肖 / 地支 → 那两张卡不上
/// - 时令表边界:1/31 23:59 平时、2/1 00:00 情人节、2/15 23:59 情人节、2/16 00:00 平时
/// - TASK-38.5:设备日历是佛历 / 日本年号 / 民国历时,落款仍按公历日判定
/// - 渲染:简体 / 繁体 ImageRenderer 出图都是 360×640、强制亮色(外层深色也宣纸底)、「合」印在快照里可见
/// - 预览页:三语 × 两档系统字号都真的弹出来跑一遍,不卡死、看得到卡面(2026-12-28 真机卡死)
@MainActor
final class PairShareCardContentTests: XCTestCase {

    /// 日主组合:关系标签 + A 日干 / 五行 + B 日干 / 五行 + B 日柱的支与纳音(干支须和五行 key 对得上)。
    private struct Relation {
        let label: String
        let ganA: String
        let elemA: String
        let ganB: String
        let elemB: String
        let zhiB: String
        let zhiElementB: String
        let nayinB: String
    }

    /// 日主组合——类别与标签一致,守卫应过。
    private static let relations: [Relation] = [
        Relation(label: "同气", ganA: "甲", elemA: "wood", ganB: "乙", elemB: "wood",
                 zhiB: "卯", zhiElementB: "wood", nayinB: "大溪水"),
        Relation(label: "相生", ganA: "甲", elemA: "wood", ganB: "丙", elemB: "fire",
                 zhiB: "寅", zhiElementB: "wood", nayinB: "炉中火"),
        Relation(label: "相克", ganA: "甲", elemA: "wood", ganB: "戊", elemB: "earth",
                 zhiB: "辰", zhiElementB: "earth", nayinB: "大林木"),
    ]

    private static let fiveElements = ["互补佳", "有一定互补", "互补较弱", "信息不足"]

    private static let languages: [AppLanguage] = [.zh, .zhHant, .en]

    /// 计划 §5 文案红线里能机械匹配的词(「不打分」含「分」,不扫单字)。
    private static let redLineWords = [
        "灵验", "靈驗", "预测", "預測", "转运", "轉運", "改命", "化解", "正缘", "正緣",
        "能不能在一起", "男友", "女友", "命中注定",
    ]

    /// 固定时区(Asia/Shanghai)日历:时令表边界用例按该时区的公历日构造(落款判定只取时区)。
    private nonisolated static let shanghaiCalendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        return calendar
    }()

    override func setUp() async throws {
        try await super.setUp()
        UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
    }

    override func tearDown() async throws {
        UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
        try await super.tearDown()
    }

    // MARK: - 工具

    /// 双盘表夹具:A = 设计稿例盘 1984 甲子 / 丁卯 / 甲寅 / 庚午(与合盘页测试夹具同一份数据);
    /// B 的年月时固定(己巳 / 庚午 / 辛丑),日柱随关系换。
    private func pillars(for relation: Relation) -> [DualPillarSource] {
        func source(
            _ position: String,
            _ a: (String, String, String, String, String),
            _ b: (String, String, String, String, String)
        ) -> DualPillarSource {
            DualPillarSource(
                position: position,
                ganA: a.0, zhiA: a.1, nayinA: a.2, ganElementA: a.3, zhiElementA: a.4,
                ganB: b.0, zhiB: b.1, nayinB: b.2, ganElementB: b.3, zhiElementB: b.4
            )
        }
        return [
            source(L10n.Compatibility.dualYearPillar,
                   ("甲", "子", "海中金", "wood", "water"), ("己", "巳", "大林木", "earth", "fire")),
            source(L10n.Compatibility.dualMonthPillar,
                   ("丁", "卯", "炉中火", "fire", "wood"), ("庚", "午", "路旁土", "metal", "fire")),
            source(L10n.Compatibility.dualDayPillar,
                   ("甲", "寅", "大溪水", "wood", "wood"),
                   (relation.ganB, relation.zhiB, relation.nayinB, relation.elemB, relation.zhiElementB)),
            source(L10n.Compatibility.dualHourPillar,
                   ("庚", "午", "路旁土", "metal", "fire"), ("辛", "丑", "壁上土", "metal", "earth")),
        ]
    }

    private func input(
        relation: Relation,
        fiveElements: String,
        alias: String? = nil,
        language: AppLanguage,
        withPillars: Bool = true,
        withZodiacAndBranch: Bool = true,
        zodiacDetail: String? = nil,
        now: Date = Date(timeIntervalSince1970: 1_800_000_000),
        calendar: Calendar = PairShareCardContentTests.shanghaiCalendar
    ) -> PairShareCardContent.Input {
        PairShareCardContent.Input(
            ganA: relation.ganA, elementA: relation.elemA,
            ganB: relation.ganB, elementB: relation.elemB,
            dayMasterRelation: relation.label,
            fiveElements: fiveElements,
            pillars: withPillars ? pillars(for: relation) : nil,
            partnerAlias: alias,
            zodiacMatch: withZodiacAndBranch ? "无特殊合冲" : nil,
            branchHarmony: withZodiacAndBranch ? "一冲一合" : nil,
            zodiacDetail: zodiacDetail,
            language: language,
            now: now,
            calendar: calendar
        )
    }

    /// 让进程生效语言 = 用例语言(`DayMasterRelationPhrase` 内部按 AppLanguage.current 取词)。
    private func freezeLanguage(_ language: AppLanguage) {
        UserDefaults.standard.set(language.rawValue, forKey: AppLanguage.launchSnapshotDefaultsKey)
        UserDefaults.standard.set(language.rawValue, forKey: AppLanguage.overrideDefaultsKey)
    }

    private func date(_ year: Int, _ month: Int, _ day: Int, _ hour: Int = 0, _ minute: Int = 0) -> Date {
        PairShareCardContentTests.shanghaiCalendar.date(
            from: DateComponents(year: year, month: month, day: day, hour: hour, minute: minute)
        )!
    }

    private func assertNoDigits(_ text: String, _ context: String) {
        XCTAssertNil(
            text.rangeOfCharacter(from: .decimalDigits),
            "\(context):卡面文本不得含 0–9,实际「\(text)」")
    }

    private func assertNoRedLineWords(_ texts: [String], _ context: String) {
        for text in texts {
            for word in Self.redLineWords {
                XCTAssertFalse(text.contains(word), "\(context):卡面出现红线词「\(word)」:「\(text)」")
            }
            XCTAssertTrue(ForbiddenWords.scan(text).isEmpty, "\(context):禁词扫描命中「\(text)」")
        }
    }

    // MARK: - 3 关系 × 4 五行 × 3 语言

    func test三种关系乘四种五行乘三种语言_卡面齐全且无数字无红线词() {
        for language in Self.languages {
            freezeLanguage(language)
            for relation in Self.relations {
                for five in Self.fiveElements {
                    let out = PairShareCardContent.make(
                        input(relation: relation, fiveElements: five, language: language),
                        showNames: false)
                    let context = "[\(language.rawValue) \(relation.label) \(five)]"

                    XCTAssertEqual(out.brand, PairShareCardContent.brandLine(for: language), context)
                    XCTAssertEqual(out.pillars.count, 4, "\(context) 双盘表四柱")
                    XCTAssertNotNil(out.relationPhrase, "\(context) 类别与标签一致,方向短语应派生")
                    XCTAssertEqual(out.relationLine, out.relationPhrase, context)
                    XCTAssertEqual(out.relationLabel, BaziTerms.display(relation.label, language: language), context)
                    XCTAssertEqual(out.cards.count, 4, "\(context) 四张评估卡")
                    XCTAssertEqual(
                        out.card(titled: PairShareCardContent.fiveElementsTitle)?.value,
                        BaziTerms.display(five, language: language),
                        "\(context) 五行卡应照实显示后端值")
                    XCTAssertNotNil(
                        out.card(titled: PairShareCardContent.fiveElementsTitle)?.explanation,
                        "\(context) 已知五行值应有一句解释")
                    XCTAssertNotNil(
                        out.card(titled: PairShareCardContent.dayMasterTitle)?.explanation,
                        "\(context) 已知关系值应有一句解释")
                    XCTAssertEqual(out.site, "knowfate.app", context)

                    assertNoDigits(out.allText.joined(separator: "|"), context)
                    assertNoRedLineWords(out.allText, context)
                }
            }
        }
    }

    // MARK: - 双盘表(P1:四柱上卡)

    func test双盘表_四柱齐全_只有日柱带标记() {
        freezeLanguage(.zh)
        let relation = Self.relations[1]
        let out = PairShareCardContent.make(
            input(relation: relation, fiveElements: "互补佳", language: .zh), showNames: false)
        XCTAssertEqual(
            out.pillars.map(\.position),
            [L10n.Compatibility.dualYearPillar, L10n.Compatibility.dualMonthPillar,
             L10n.Compatibility.dualDayPillar, L10n.Compatibility.dualHourPillar])
        XCTAssertEqual(out.pillars.filter(\.isDay).map(\.position), [L10n.Compatibility.dualDayPillar])
        let year = out.pillars[0]
        XCTAssertEqual(year.a.gan, "甲")
        XCTAssertEqual(year.a.zhi, "子")
        XCTAssertEqual(year.a.ganElement, "wood")
        XCTAssertEqual(year.a.zhiElement, "water")
        XCTAssertEqual(year.b.gan, "己")
        XCTAssertEqual(year.b.zhi, "巳")
        let day = out.pillars[2]
        XCTAssertEqual(day.a.gan, relation.ganA, "A 日柱天干 = 方向短语的 ganA")
        XCTAssertEqual(day.b.gan, relation.ganB, "B 日柱天干 = 方向短语的 ganB")
        XCTAssertEqual(out.dualTitle, "双盘对比")
        XCTAssertEqual(out.gridTitle, "合拍定性 · 无评分")
    }

    func test双盘表小字_中文纳音_繁中繁体_英文拼音加纳音释义_干支恒汉字() {
        let relation = Self.relations[1]
        for language in Self.languages {
            freezeLanguage(language)
            let out = PairShareCardContent.make(
                input(relation: relation, fiveElements: "互补佳", language: language), showNames: false)
            let context = language.rawValue
            let year = out.pillars[0]
            // 干支本体三语都是汉字(§3 决策:en 干支不转写,小字补拼音)
            XCTAssertEqual(year.a.gan, "甲", context)
            XCTAssertEqual(year.a.zhi, "子", context)
            switch language {
            case .zh:
                XCTAssertEqual(year.a.notes, ["海中金"], context)
            case .zhHant:
                // 繁中取繁体字形:后端给的是简体「炉中火」,卡面须显示「爐中火」
                XCTAssertEqual(out.pillars[1].a.notes, ["爐中火"], context)
            case .en:
                XCTAssertEqual(year.a.notes, ["Jiǎ Zǐ", "Sea Metal"], context)
            }
        }
    }

    func test中轴短语与日主标题_按语言取词() {
        let relation = Self.relations[1]  // 甲木生丙火
        for language in Self.languages {
            freezeLanguage(language)
            let out = PairShareCardContent.make(
                input(relation: relation, fiveElements: "互补佳", language: language), showNames: false)
            switch language {
            case .zh, .zhHant:
                // 方向短语的格式串走 Bundle(测试宿主为简中);中文三语干字与五行词一致
                XCTAssertEqual(out.relationPhrase, "日主 甲木生丙火")
                XCTAssertEqual(out.dayMasters, "甲木 · 丙火")
            case .en:
                // EN 卡面中轴短语零汉字(今日页 D4 先例);双盘表里的干支仍是汉字 + 拼音
                XCTAssertEqual(out.dayMasters, "Jia Wood · Bing Fire")
                XCTAssertTrue(
                    out.relationPhrase?.contains("Jia") == true && out.relationPhrase?.contains("Bing") == true,
                    "EN 方向短语用罗马化干字,实际 \(out.relationPhrase ?? "nil")")
            }
        }
    }

    func test卡面不含出生日期与兜底名() {
        freezeLanguage(.zh)
        let out = PairShareCardContent.make(
            input(relation: Self.relations[1], fiveElements: "互补佳", alias: "阿杰", language: .zh),
            showNames: true)
        let all = out.allText.joined(separator: "|")
        assertNoDigits(all, "带称呼的卡面")
        XCTAssertFalse(all.contains("对方 · "), "兜底名前缀不得上卡")
        XCTAssertFalse(all.contains("1990"), "出生日期不得上卡")
        XCTAssertFalse(all.contains("contentHash"), "hash 不得上卡")
        // 兜底名本身(含日期)当称呼传入也不行:数字被去掉,日期残字不上卡
        let dirty = PairShareCardContent.make(
            input(relation: Self.relations[1], fiveElements: "互补佳",
                  alias: L10n.CompatibilityPartner.fallbackName("1990-03-15"), language: .zh),
            showNames: true)
        assertNoDigits(dirty.allText.joined(separator: "|"), "称呼含日期")
    }

    // MARK: - 称呼(D5)

    func test称呼_开关关时对方行标是对方_开时是称呼_发卡人恒是我() {
        freezeLanguage(.zh)
        let base = input(relation: Self.relations[0], fiveElements: "互补佳", alias: "阿杰", language: .zh)
        let off = PairShareCardContent.make(base, showNames: false)
        XCTAssertEqual(off.partnerLabel, "对方", "开关关:对方行不带称呼,也不带兜底名里的日期")
        XCTAssertEqual(off.selfLabel, "我", "「我」是发卡人(en 词条「Me」由三语收口用例锁定)")
        XCTAssertEqual(PairShareCardContent.make(base, showNames: true).partnerLabel, "阿杰")
    }

    func test称呼_没有称呼时开关打开也回落对方() {
        freezeLanguage(.zh)
        for alias in [String?.none, "", "   ", "\n"] {
            let out = PairShareCardContent.make(
                input(relation: Self.relations[0], fiveElements: "互补佳", alias: alias, language: .zh),
                showNames: true)
            XCTAssertEqual(out.partnerLabel, "对方", "alias=\(String(describing: alias))")
        }
        XCTAssertEqual(PairShareCardContent.normalizedAlias(nil), nil)
        XCTAssertEqual(PairShareCardContent.normalizedAlias("  "), nil)
    }

    func test称呼_去数字并折叠换行() {
        XCTAssertEqual(PairShareCardContent.normalizedAlias(" 小宝2 "), "小宝")
        XCTAssertEqual(PairShareCardContent.normalizedAlias("小３宝"), "小宝")
        XCTAssertEqual(PairShareCardContent.normalizedAlias("阿\n杰  王"), "阿 杰 王", "换行折叠成空格")
        XCTAssertEqual(PairShareCardContent.normalizedAlias("2024"), nil)
    }

    // MARK: - 落款时令表

    func test时令表_四个边界() {
        let cases: [(date: Date, valentine: Bool, label: String)] = [
            (date(2027, 1, 31, 23, 59), false, "1/31 23:59"),
            (date(2027, 2, 1), true, "2/1 00:00"),
            (date(2027, 2, 15, 23, 59), true, "2/15 23:59"),
            (date(2027, 2, 16), false, "2/16 00:00"),
        ]
        for entry in cases {
            let out = PairShareCardContent.make(
                input(relation: Self.relations[0], fiveElements: "互补佳", language: .zh,
                      now: entry.date, calendar: Self.shanghaiCalendar),
                showNames: false)
            XCTAssertEqual(
                out.seasonLine, entry.valentine ? "二〇二七 · 情人节" : "两个人的盘",
                "zh \(entry.label)")
            assertNoDigits(out.seasonLine, "zh \(entry.label)")
        }
    }

    func test时令表_三语文案与年份绑定() {
        let valentine = date(2027, 2, 14)
        let off = date(2027, 3, 1)
        let expected: [(AppLanguage, String, String)] = [
            (.zh, "二〇二七 · 情人节", "两个人的盘"),
            (.zhHant, "新春 · 情人節", "兩個人的盤"),
            (.en, "Valentine's Day", "A chart for two"),
        ]
        for (language, onText, offText) in expected {
            XCTAssertEqual(
                PairShareCardContent.seasonLine(
                    language: language, now: valentine, calendar: Self.shanghaiCalendar),
                onText)
            XCTAssertEqual(
                PairShareCardContent.seasonLine(
                    language: language, now: off, calendar: Self.shanghaiCalendar),
                offText)
        }
        // 窗口绑定 2027 年:2026-02-14 是平时
        XCTAssertEqual(
            PairShareCardContent.seasonLine(
                language: .zh, now: date(2026, 2, 14), calendar: Self.shanghaiCalendar),
            "两个人的盘")
        // 卡面在任何语言、任何日期都不出现阿拉伯数字
        for language in Self.languages {
            for now in [valentine, off] {
                let out = PairShareCardContent.make(
                    input(relation: Self.relations[0], fiveElements: "互补佳", language: language,
                          now: now, calendar: Self.shanghaiCalendar),
                    showNames: false)
                assertNoDigits(out.allText.joined(separator: "|"), "\(language.rawValue)")
            }
        }
    }

    // MARK: - TASK-38.5 非公历设备日历

    /// 固定 UTC+8 时区的公历日历——构造「台北本地时间」的日期(TASK-38.5 用例)。
    private nonisolated static let taipeiGregorian: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Asia/Taipei")!
        return calendar
    }()

    func test时令表_设备日历非公历_仍按公历日判定() {
        let deviceCalendars: [(Calendar.Identifier, String)] = [
            (.buddhist, "佛历"), (.japanese, "日本年号"), (.republicOfChina, "民国历"),
        ]
        let expected: [(AppLanguage, String, String)] = [
            (.zh, "二〇二七 · 情人节", "两个人的盘"),
            (.zhHant, "新春 · 情人節", "兩個人的盤"),
            (.en, "Valentine's Day", "A chart for two"),
        ]
        let cases: [(at: (Int, Int, Int, Int, Int), valentine: Bool, label: String)] = [
            ((2027, 2, 14, 12, 0), true, "02-14 中午"),
            ((2027, 2, 15, 23, 59), true, "02-15 23:59"),
            ((2027, 2, 16, 0, 0), false, "02-16 00:00"),
        ]
        for (identifier, calendarLabel) in deviceCalendars {
            var device = Calendar(identifier: identifier)
            device.timeZone = Self.taipeiGregorian.timeZone

            for entry in cases {
                let (y, mo, d, h, mi) = entry.at
                // 日期按公历日历构造(台北本地时间)
                let now = Self.taipeiGregorian.date(
                    from: DateComponents(year: y, month: mo, day: d, hour: h, minute: mi))!
                // 前提:设备日历给出的年份确实不是 2027(否则这个用例测不出回归)
                XCTAssertNotEqual(
                    device.dateComponents([.year], from: now).year, 2027,
                    "\(calendarLabel):注入日历的年份应与公历不同")

                for (language, onText, offText) in expected {
                    let line = PairShareCardContent.seasonLine(
                        language: language, now: now, calendar: device)
                    XCTAssertEqual(
                        line, entry.valentine ? onText : offText,
                        "\(calendarLabel) \(language.rawValue) \(entry.label)")
                }
            }
        }
    }

    // MARK: - 回退规则

    func test一致性守卫没过_回退后端标签和该标签的解释() {
        freezeLanguage(.zh)
        // 五行实为相生(木生火),后端标「相克」→ 不猜方向
        let mismatched = PairShareCardContent.Input(
            ganA: "甲", elementA: "wood", ganB: "丙", elementB: "fire",
            dayMasterRelation: "相克", fiveElements: "互补佳",
            partnerAlias: nil, language: .zh)
        let out = PairShareCardContent.make(mismatched, showNames: false)
        XCTAssertNil(out.relationPhrase)
        XCTAssertEqual(out.relationLine, "相克")
        XCTAssertEqual(
            out.card(titled: PairShareCardContent.dayMasterTitle)?.explanation,
            "一方的日主容易压住另一方，摩擦来得快。")

        // 日柱字段缺失(空串日干)同样回退
        let missingGan = PairShareCardContent.Input(
            ganA: "", elementA: "wood", ganB: "丙", elementB: "fire",
            dayMasterRelation: "相生", fiveElements: "互补佳",
            partnerAlias: nil, language: .zh)
        let out2 = PairShareCardContent.make(missingGan, showNames: false)
        XCTAssertNil(out2.relationPhrase)
        XCTAssertEqual(out2.relationLine, "相生")
    }

    func test解释表查不到_只显示值不显示解释() {
        freezeLanguage(.zh)
        let unknown = PairShareCardContent.Input(
            ganA: "甲", elementA: "wood", ganB: "乙", elementB: "wood",
            dayMasterRelation: "同气", fiveElements: "从未见过的档位",
            partnerAlias: nil, language: .zh)
        let out = PairShareCardContent.make(unknown, showNames: false)
        let card = out.card(titled: PairShareCardContent.fiveElementsTitle)
        XCTAssertEqual(card?.value, "从未见过的档位")
        XCTAssertNil(card?.explanation)
    }

    func test五行值为空_五行卡不上卡() {
        freezeLanguage(.zh)
        let out = PairShareCardContent.make(
            input(relation: Self.relations[0], fiveElements: "", language: .zh), showNames: false)
        XCTAssertNil(out.card(titled: PairShareCardContent.fiveElementsTitle))
        XCTAssertEqual(out.cards.count, 3, "其余三张不受影响")
        XCTAssertNotNil(out.relationPhrase, "中轴短语不受影响")
    }

    func test双盘源缺失_不放表退回日主标题行() {
        freezeLanguage(.zh)
        let out = PairShareCardContent.make(
            input(relation: Self.relations[1], fiveElements: "互补佳", language: .zh, withPillars: false),
            showNames: false)
        XCTAssertTrue(out.pillars.isEmpty)
        XCTAssertEqual(out.dayMasters, "甲木 · 丙火")
        XCTAssertEqual(out.cards.count, 4, "评估卡不依赖双盘表")
    }

    func test后端没给生肖地支_那两张卡不上() {
        freezeLanguage(.zh)
        let expected = [PairShareCardContent.fiveElementsTitle, PairShareCardContent.dayMasterTitle]
        let out = PairShareCardContent.make(
            input(relation: Self.relations[1], fiveElements: "互补佳", language: .zh,
                  withZodiacAndBranch: false),
            showNames: false)
        XCTAssertEqual(out.cards.map(\.title), expected)

        // 空串同 nil(DTO 是非可选 String,「没给」只会以空串形态出现):
        // 不得留「有标题、值空白」的卡,也不得因为拿得到生肖点名就单上一张
        let blank = PairShareCardContent.Input(
            ganA: "甲", elementA: "wood", ganB: "丙", elementB: "fire",
            dayMasterRelation: "相生", fiveElements: "互补佳",
            partnerAlias: nil, zodiacMatch: "", branchHarmony: "", zodiacDetail: "鼠 · 蛇",
            language: .zh)
        XCTAssertEqual(PairShareCardContent.make(blank, showNames: false).cards.map(\.title), expected)
    }

    func test生肖卡用点名_地支卡用枚举_卡序同结果页() {
        freezeLanguage(.zh)
        let out = PairShareCardContent.make(
            input(relation: Self.relations[1], fiveElements: "互补佳", language: .zh, zodiacDetail: "鼠 · 蛇"),
            showNames: false)
        XCTAssertEqual(out.card(titled: PairShareCardContent.zodiacTitle)?.value, "鼠 · 蛇")
        // 地支点名串太长,卡面恒用枚举值
        XCTAssertEqual(out.card(titled: PairShareCardContent.branchTitle)?.value, "一冲一合")
        XCTAssertNotNil(out.card(titled: PairShareCardContent.branchTitle)?.explanation)
        XCTAssertEqual(
            out.cards.map(\.title),
            [PairShareCardContent.fiveElementsTitle, PairShareCardContent.dayMasterTitle,
             PairShareCardContent.zodiacTitle, PairShareCardContent.branchTitle])
    }

    // MARK: - 品牌与三语词条

    func test品牌行与CFBundleDisplayName一致() throws {
        let cases: [(AppLanguage, String)] = [(.zh, "zh-Hans"), (.zhHant, "zh-Hant"), (.en, "en")]
        for (language, localization) in cases {
            let path = try XCTUnwrap(
                Bundle.main.path(
                    forResource: "InfoPlist", ofType: "strings",
                    inDirectory: nil, forLocalization: localization),
                "\(localization).lproj/InfoPlist.strings 不在 app bundle")
            let table = try XCTUnwrap(
                NSDictionary(contentsOfFile: path) as? [String: String],
                "\(localization) InfoPlist.strings 解析失败:\(path)")
            let displayName = try XCTUnwrap(table["CFBundleDisplayName"], "\(localization) 缺 CFBundleDisplayName")
            let expected = language == .en ? displayName : "KnowFate · \(displayName)"
            XCTAssertEqual(PairShareCardContent.brandLine(for: language), expected, localization)
        }
        XCTAssertEqual(PairShareCardContent.brandLine(for: .zhHant), "KnowFate · 觀命")
    }

    func test新增词条三语收口() throws {
        // 读编译产物(app bundle 各 lproj 的 Localizable.strings):验证的是真正随包发布的目录
        let expected: [String: [String: String]] = [
            "en": [
                "hepan.paircard.cta": "Share pair card",
                "hepan.paircard.title": "Pair card",
                "hepan.paircard.showNames": "Show names on the card",
                "hepan.paircard.share": "Share",
                "hepan.paircard.self": "Me",
                "hepan.paircard.tagline": "No scores — just clarity",
                "hepan.paircard.renderFailed": "Couldn't make the card. Please try again.",
            ],
            "zh-Hans": [
                "hepan.paircard.cta": "分享合盘卡",
                "hepan.paircard.title": "合盘卡",
                "hepan.paircard.showNames": "卡上显示称呼",
                "hepan.paircard.share": "分享",
                "hepan.paircard.self": "我",
                "hepan.paircard.tagline": "不打分 · 只讲清楚",
                "hepan.paircard.renderFailed": "合盘卡生成失败，请重试",
            ],
            "zh-Hant": [
                "hepan.paircard.cta": "分享合盤卡",
                "hepan.paircard.title": "合盤卡",
                "hepan.paircard.showNames": "卡上顯示稱呼",
                "hepan.paircard.share": "分享",
                "hepan.paircard.self": "我",
                "hepan.paircard.tagline": "不打分 · 只講清楚",
                "hepan.paircard.renderFailed": "合盤卡生成失敗，請重試",
            ],
        ]
        XCTAssertEqual(expected.count, 3, "三语都要有")
        for (localization, values) in expected {
            let path = try XCTUnwrap(
                Bundle.main.path(
                    forResource: "Localizable", ofType: "strings",
                    inDirectory: nil, forLocalization: localization),
                "\(localization).lproj/Localizable.strings 不在 app bundle")
            let table = try XCTUnwrap(
                NSDictionary(contentsOfFile: path) as? [String: String],
                "\(localization) Localizable.strings 解析失败:\(path)")
            for (key, value) in values {
                XCTAssertEqual(table[key], value, "\(localization) 词条 \(key)")
                XCTAssertNil(value.rangeOfCharacter(from: .decimalDigits), "\(localization) \(key) 不得含数字")
            }
        }
    }

    // MARK: - 渲染

    func test卡面渲染_中文恒9比16_强制亮色_合印可见() throws {
        // 中文 = 简体 + 繁体(DESIGN.md 2026-12-19:中文 / 繁中 360×640),两种都要自己装进 640
        for language in [AppLanguage.zh, .zhHant] {
            freezeLanguage(language)
            let context = language.rawValue
            let content = PairShareCardContent.make(
                input(relation: Self.relations[1], fiveElements: "互补佳", alias: "阿杰", language: language),
                showNames: true)
            // 外层深色:模拟深色模式下分享,卡面仍须是亮色宣纸
            let renderer = ImageRenderer(
                content: PairShareCardView(content: content)
                    .shareCardLightScheme()
                    .environment(\.colorScheme, .dark))
            // 高度给 nil = 生产口径(PairShareSheet):中文内容须自己装进 640
            renderer.proposedSize = ProposedViewSize(width: PairShareCardView.canvasWidth, height: nil)
            renderer.scale = 1
            let image = try XCTUnwrap(renderer.uiImage, "\(context) ImageRenderer 渲染失败(卡面内容非空)")

            let pixels = try PixelReader(image: image)
            XCTAssertEqual(pixels.width, 360, context)
            XCTAssertEqual(pixels.height, 640, "\(context) 中文卡面内容应恰好装进 9:16;更高说明排版溢出")
            // 四角与品牌行下方、双盘表上方的留白都应是亮色宣纸 #E7E2D5,不是夜宣纸 #171412
            for (x, y) in [(3, 3), (356, 3), (3, 636), (356, 636), (180, 62)] {
                let rgba = pixels.rgba(x: x, y: y)
                XCTAssertTrue(
                    abs(rgba.0 - 0xE7) <= 3 && abs(rgba.1 - 0xE2) <= 3 && abs(rgba.2 - 0xD5) <= 3,
                    "\(context) (\(x),\(y)) 应为亮色宣纸,实际 \(rgba)")
            }
            // 「合」印:认一整块朱红(22pt 见方的印面,实测约 300 像素)。火行字 #A85A42 离朱红只差 40,
            // 容差给到 40 会把它也算进来。这里直接出图时 onAppear 会跑,App 里出的图缺过印、这里却看不出来;
            // 下面的预览页用例走 App 同一条出图路径,那里也查印
            let sealPixels = pixels.count(near: (0xA8, 0x32, 0x26), tolerance: 20)
            XCTAssertGreaterThanOrEqual(sealPixels, 150,
                                        "\(context) 快照里的朱红只有 \(sealPixels) 像素——「合」印没渲染出来")
            // 双盘表的干支(墨 / 五行色)与中轴细线
            XCTAssertTrue(pixels.containsColorNear((0x1C, 0x1B, 0x1E), tolerance: 30),
                          "\(context) 快照里找不到墨字——评估卡的值没渲染出来")
        }
    }

    func test缺区块的卡面也能渲染() throws {
        freezeLanguage(.zh)
        // 双盘源缺失 + 五行值为空 + 没有生肖 / 地支:退路标题行 + 日主关系一张卡
        let content = PairShareCardContent.make(
            input(relation: Self.relations[2], fiveElements: "", language: .zh,
                  withPillars: false, withZodiacAndBranch: false),
            showNames: false)
        let renderer = ImageRenderer(
            content: PairShareCardView(content: content).shareCardLightScheme())
        renderer.proposedSize = ProposedViewSize(width: PairShareCardView.canvasWidth, height: nil)
        renderer.scale = 1
        let image = try XCTUnwrap(renderer.uiImage, "缺区块的卡面渲染失败")
        XCTAssertEqual(image.cgImage?.width, 360)
        XCTAssertGreaterThanOrEqual(image.cgImage?.height ?? 0, 640)
    }

    // MARK: - 预览页

    /// 2026-12-28 真机:中文界面点「分享合盘卡」后整个 App 不再响应。2026-12-29 在模拟器里用旧代码复现:
    /// 旧预览页弹出时自己量卡面高度、改状态、再排版,高度落在某些值上就停不下来——调大系统「文字大小」的
    /// 中文卡会卡;换成本用例的数据,是默认字号的英文卡会卡。
    /// 上面的出图用例只走 `ImageRenderer`,不经过预览页,一直是绿的。这里照合盘页的样子把预览页真的弹出来
    /// (两档系统字号 × 三语),弹得出来、看得到卡面(含「合」印)才算过。
    func test预览页弹出_三语两档系统字号都不卡死并显示卡面() async throws {
        let scene = try await Self.hostWindowScene()
        for textSize in [UIContentSizeCategory.large, .extraExtraExtraLarge] {
            for language in Self.languages {
                freezeLanguage(language)
                let context = "\(language.rawValue) 系统字号 \(textSize.rawValue)"
                let presenter = UIHostingController(rootView: PreviewSheetPresenter(
                    input: input(relation: Self.relations[1], fiveElements: "互补佳", alias: "阿杰", language: language)))
                let window = UIWindow(windowScene: scene)
                window.traitOverrides.preferredContentSizeCategory = textSize
                window.rootViewController = presenter
                let watchdog = Self.startWatchdog(context)
                window.makeKeyAndVisible()
                defer {
                    watchdog.cancel()
                    window.isHidden = true
                    window.rootViewController = nil
                }

                // 等预览页弹出来、卡面渲染完(渲染在 `task` 里做)。朱红「合」印 + 宣纸底都在才算看到卡面:
                // 渲染失败的提示字也是朱红,出图前的占位也是宣纸底,只认一种会误判通过。
                // 预览是 0.6 倍的卡,印面约 13pt 见方;容差 30 以内没有火行字
                var snapshot = UIImage()
                var isCardVisible = false
                let deadline = Date().addingTimeInterval(10)
                while isCardVisible == false, Date() < deadline {
                    try await Task.sleep(for: .milliseconds(300))
                    snapshot = Self.snapshot(of: window)
                    let pixels = try PixelReader(image: snapshot)
                    isCardVisible = pixels.count(near: (0xA8, 0x32, 0x26), tolerance: 30) >= 30
                        && pixels.containsColorNear((0xE7, 0xE2, 0xD5), tolerance: 3)
                }
                XCTAssertEqual(
                    presenter.presentedViewController?.traitCollection.preferredContentSizeCategory, textSize,
                    "\(context) 预览页没有弹出来,或没有用上这一档系统字号")
                if isCardVisible == false {
                    let attachment = XCTAttachment(image: snapshot)
                    attachment.name = "pair-share-preview-\(language.rawValue)-\(textSize.rawValue)"
                    attachment.lifetime = .keepAlways
                    add(attachment)
                    XCTFail("\(context) 预览页上看不到卡面(要同时有朱红「合」印和宣纸底),截图见附件")
                }
            }
        }
    }

    /// 测试宿主 App 的窗口场景。窗口要挂在场景上才会真的显示,弹出预览页、截图都靠它。
    private static func hostWindowScene() async throws -> UIWindowScene {
        func current() -> UIWindowScene? {
            UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first
        }
        let deadline = Date().addingTimeInterval(10)
        while current() == nil, Date() < deadline {
            try await Task.sleep(for: .milliseconds(100))
        }
        return try XCTUnwrap(current(), "测试宿主 App 一直没有窗口场景")
    }

    private static func snapshot(of window: UIWindow) -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in
            _ = window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
        }
    }

    /// 主线程卡死时,用例里的等待都不会返回,整轮测试会停在这一条。后台计时,到点还没取消就带着原因崩掉:
    /// Xcode 把这一条记成失败,接着跑后面的用例。
    private nonisolated static func startWatchdog(_ context: String, seconds: Int = 60) -> DispatchWorkItem {
        let item = DispatchWorkItem {
            fatalError("\(context) 弹出预览页后 \(seconds) 秒主线程没有回来:排版卡死")
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + .seconds(seconds), execute: item)
        return item
    }
}

/// 与合盘页同样的弹法:先有一页,再用 `.sheet` 弹出预览页。
private struct PreviewSheetPresenter: View {
    let input: PairShareCardContent.Input
    @State private var isPresented = false

    var body: some View {
        Color.white
            .onAppear { isPresented = true }
            .sheet(isPresented: $isPresented) { PairShareSheet(input: input) }
    }
}

// MARK: - 像素读取辅助

/// 把 UIImage 画进 RGBA8 缓冲,按点取色(测试专用,scale 1 下 1 点 = 1 像素)。
@MainActor
private struct PixelReader {
    let width: Int
    let height: Int
    private let buffer: [UInt8]

    init(image: UIImage) throws {
        let cg = try XCTUnwrap(image.cgImage)
        let w = cg.width
        let h = cg.height
        var data = [UInt8](repeating: 0, count: w * h * 4)
        let drawn: Bool = data.withUnsafeMutableBytes { raw in
            guard let context = CGContext(
                data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8,
                bytesPerRow: w * 4, space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
            else { return false }
            context.draw(cg, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        XCTAssertTrue(drawn, "CGContext 创建失败")
        width = w
        height = h
        buffer = data
    }

    func rgba(x: Int, y: Int) -> (Int, Int, Int, Int) {
        // 位图内存第 0 行就是图的最上一行:`draw(in:)` 的翻转与位图行序相抵,直接按 (x, y) 取
        let i = (y * width + x) * 4
        return (Int(buffer[i]), Int(buffer[i + 1]), Int(buffer[i + 2]), Int(buffer[i + 3]))
    }

    func containsColorNear(_ target: (Int, Int, Int), tolerance: Int) -> Bool {
        count(near: target, tolerance: tolerance) > 0
    }

    /// 与目标色每个通道都差不超过 `tolerance` 的像素有多少。
    func count(near target: (Int, Int, Int), tolerance: Int) -> Int {
        stride(from: 0, to: buffer.count, by: 4).reduce(into: 0) { total, i in
            if abs(Int(buffer[i]) - target.0) <= tolerance,
               abs(Int(buffer[i + 1]) - target.1) <= tolerance,
               abs(Int(buffer[i + 2]) - target.2) <= tolerance {
                total += 1
            }
        }
    }
}
