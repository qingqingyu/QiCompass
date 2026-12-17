import SwiftUI
import XCTest
@testable import QiCompass

/// TASK-36.1 合盘分享卡:`PairShareCardContent` 纯函数 + 卡面渲染。
///
/// 覆盖任务书「测试」节:
/// - 3 种日主关系 × 4 种五行值 × 3 种语言
/// - 卡面所有文本不含 0–9、不含出生日期和兜底名;不含文案红线的断言词
/// - 开关关时没有称呼;开时有「我 · {称呼}」;没有称呼时给不出称呼行
/// - 时令表边界:1/31 23:59 平时、2/1 00:00 情人节、2/15 23:59 情人节、2/16 00:00 平时
/// - TASK-38.5:设备日历是佛历 / 日本年号 / 民国历时,落款仍按公历日判定
/// - 一致性守卫没过时回退后端标签
/// - 渲染:ImageRenderer 出图、强制亮色(外层深色也宣纸底)、「合」印在快照里可见
@MainActor
final class PairShareCardContentTests: XCTestCase {

    /// 日主组合:(关系标签, A 日干, A 五行, B 日干, B 五行)——类别与标签一致,守卫应过。
    private static let relations: [(label: String, ganA: String, elemA: String, ganB: String, elemB: String)] = [
        ("同气", "甲", "wood", "乙", "wood"),
        ("相生", "甲", "wood", "丙", "fire"),
        ("相克", "甲", "wood", "戊", "earth"),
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

    private func input(
        relation: (label: String, ganA: String, elemA: String, ganB: String, elemB: String),
        fiveElements: String,
        alias: String? = nil,
        language: AppLanguage,
        now: Date = Date(timeIntervalSince1970: 1_800_000_000),
        calendar: Calendar = PairShareCardContentTests.shanghaiCalendar
    ) -> PairShareCardContent.Input {
        PairShareCardContent.Input(
            ganA: relation.ganA, elementA: relation.elemA,
            ganB: relation.ganB, elementB: relation.elemB,
            dayMasterRelation: relation.label,
            fiveElements: fiveElements,
            partnerAlias: alias,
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
                    XCTAssertNil(out.names, "\(context) 开关关时没有称呼")
                    XCTAssertFalse(out.dayMasters.isEmpty, context)
                    XCTAssertNotNil(out.relationPhrase, "\(context) 类别与标签一致,方向短语应派生")
                    XCTAssertEqual(out.relationLine, out.relationPhrase, context)
                    XCTAssertEqual(out.relationLabel, BaziTerms.display(relation.label, language: language), context)
                    XCTAssertNotNil(out.relationExplanation, "\(context) 已知关系值应有一句解释")
                    XCTAssertNotNil(out.elementsLabel, context)
                    XCTAssertTrue(
                        out.elementsLabel?.hasSuffix(BaziTerms.display(five, language: language)) == true,
                        "\(context) 五行区应照实显示后端值,实际 \(out.elementsLabel ?? "nil")")
                    XCTAssertNotNil(out.elementsExplanation, "\(context) 已知五行值应有一句解释")
                    XCTAssertEqual(out.site, "knowfate.app", context)

                    assertNoDigits(out.allText.joined(separator: "|"), context)
                    assertNoRedLineWords(out.allText, context)
                }
            }
        }
    }

    func test日主行与方向短语_按语言取词() {
        let relation = Self.relations[1]  // 甲木生丙火
        for language in Self.languages {
            freezeLanguage(language)
            let out = PairShareCardContent.make(
                input(relation: relation, fiveElements: "互补佳", language: language), showNames: false)
            switch language {
            case .zh, .zhHant:
                XCTAssertEqual(out.dayMasters, "甲木 · 丙火")
                // 方向短语的格式串走 Bundle(测试宿主为简中);中文三语干字与五行词一致
                XCTAssertEqual(out.relationPhrase, "日主 甲木生丙火")
            case .en:
                // EN 卡面干字零汉字(今日页 D4 先例)
                XCTAssertEqual(out.dayMasters, "Jia Wood · Bing Fire")
                // 方向短语的格式串走 Bundle(测试宿主为简中,五行词与干字已按 en 取):
                // 只断言罗马化干字进了短语
                XCTAssertTrue(out.relationPhrase?.contains("Jia") == true
                              && out.relationPhrase?.contains("Bing") == true,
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

    func test称呼_开关关时没有_开时有我和称呼() {
        freezeLanguage(.zh)
        let base = input(relation: Self.relations[0], fiveElements: "互补佳", alias: "阿杰", language: .zh)
        XCTAssertNil(PairShareCardContent.make(base, showNames: false).names)
        // 「我」是发卡人(测试宿主 Bundle 为简中;en 词条「Me」由三语收口用例锁定)
        XCTAssertEqual(PairShareCardContent.make(base, showNames: true).names, "我 · 阿杰")
    }

    func test称呼_没有称呼时开关打开也给不出称呼行() {
        freezeLanguage(.zh)
        for alias in [String?.none, "", "   ", "\n"] {
            let out = PairShareCardContent.make(
                input(relation: Self.relations[0], fiveElements: "互补佳", alias: alias, language: .zh),
                showNames: true)
            XCTAssertNil(out.names, "alias=\(String(describing: alias))")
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
        XCTAssertEqual(out.relationExplanation, "一方的日主容易压住另一方，摩擦来得快。")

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
        XCTAssertEqual(out.elementsLabel, "五行 · 从未见过的档位")
        XCTAssertNil(out.elementsExplanation)
    }

    func test五行值为空_五行区整块不显示() {
        freezeLanguage(.zh)
        let out = PairShareCardContent.make(
            input(relation: Self.relations[0], fiveElements: "", language: .zh), showNames: false)
        XCTAssertNil(out.elementsLabel)
        XCTAssertNil(out.elementsExplanation)
        XCTAssertNotNil(out.relationPhrase, "日主关系区不受影响")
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
                "hepan.paircard.elementsPrefix": "Elements",
                "hepan.paircard.tagline": "No scores — just clarity",
                "hepan.paircard.renderFailed": "Couldn't make the card. Please try again.",
            ],
            "zh-Hans": [
                "hepan.paircard.cta": "分享合盘卡",
                "hepan.paircard.title": "合盘卡",
                "hepan.paircard.showNames": "卡上显示称呼",
                "hepan.paircard.share": "分享",
                "hepan.paircard.self": "我",
                "hepan.paircard.elementsPrefix": "五行",
                "hepan.paircard.tagline": "不打分 · 只讲清楚",
                "hepan.paircard.renderFailed": "合盘卡生成失败，请重试",
            ],
            "zh-Hant": [
                "hepan.paircard.cta": "分享合盤卡",
                "hepan.paircard.title": "合盤卡",
                "hepan.paircard.showNames": "卡上顯示稱呼",
                "hepan.paircard.share": "分享",
                "hepan.paircard.self": "我",
                "hepan.paircard.elementsPrefix": "五行",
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

    func test卡面渲染_强制亮色_合印可见() throws {
        freezeLanguage(.zh)
        let content = PairShareCardContent.make(
            input(relation: Self.relations[1], fiveElements: "互补佳", alias: "阿杰", language: .zh),
            showNames: true)
        // 外层深色:模拟深色模式下分享,卡面仍须是亮色宣纸
        let renderer = ImageRenderer(
            content: PairShareCardView(content: content)
                .shareCardLightScheme()
                .environment(\.colorScheme, .dark))
        renderer.proposedSize = ProposedViewSize(
            width: PairShareCardView.canvasSize.width, height: PairShareCardView.canvasSize.height)
        renderer.scale = 1
        let image = try XCTUnwrap(renderer.uiImage, "ImageRenderer 渲染失败(卡面内容非空)")

        let pixels = try PixelReader(image: image)
        XCTAssertEqual(pixels.width, 360)
        XCTAssertEqual(pixels.height, 640)
        // 四角与中心偏上(墨圆外的留白)都应是亮色宣纸 #E7E2D5,不是夜宣纸 #171412
        for (x, y) in [(3, 3), (356, 3), (3, 636), (356, 636), (180, 70)] {
            let rgba = pixels.rgba(x: x, y: y)
            XCTAssertTrue(
                abs(rgba.0 - 0xE7) <= 3 && abs(rgba.1 - 0xE2) <= 3 && abs(rgba.2 - 0xD5) <= 3,
                "(\(x),\(y)) 应为亮色宣纸,实际 \(rgba)")
        }
        // 「合」印:快照不依赖 onAppear,朱红必须在图里
        XCTAssertTrue(pixels.containsColorNear((0xA8, 0x32, 0x26), tolerance: 40),
                      "快照里找不到朱红——「合」印没渲染出来")
        // 墨圆:焦墨 #17161A 的笔触。沿圆心所在行(y≈194)自左向右找第一段连续焦墨——
        // 应是墨圆左侧的笔触(宽约 10pt),不是更靠内的文字
        XCTAssertTrue(pixels.containsColorNear((0x17, 0x16, 0x1A), tolerance: 30),
                      "快照里找不到焦墨——墨圆没渲染出来")
        let run = pixels.firstDarkRunInRow(y: 194, xRange: 40..<360)
        XCTAssertNotNil(run.start, "圆心行上找不到焦墨笔触")
        XCTAssertGreaterThanOrEqual(run.length, 6, "墨圆笔触应有一段连续焦墨,实际长度 \(run.length)")
        XCTAssertLessThan(run.length, 20, "第一段焦墨应是墨圆笔触(~10pt)而非文字,实际长度 \(run.length)")
    }

    func test缺区块的卡面也能渲染() throws {
        freezeLanguage(.zh)
        let content = PairShareCardContent.make(
            input(relation: Self.relations[2], fiveElements: "", language: .zh),
            showNames: false)
        let renderer = ImageRenderer(
            content: PairShareCardView(content: content).shareCardLightScheme())
        renderer.proposedSize = ProposedViewSize(
            width: PairShareCardView.canvasSize.width, height: PairShareCardView.canvasSize.height)
        renderer.scale = 1
        XCTAssertNotNil(renderer.uiImage)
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
        for i in stride(from: 0, to: buffer.count, by: 4) {
            if abs(Int(buffer[i]) - target.0) <= tolerance,
               abs(Int(buffer[i + 1]) - target.1) <= tolerance,
               abs(Int(buffer[i + 2]) - target.2) <= tolerance {
                return true
            }
        }
        return false
    }

    /// 某一行上自 `xRange` 下界起第一段连续焦墨(R+G+B < 200)的起点与长度;找不到时 start 为 nil。
    func firstDarkRunInRow(y: Int, xRange: Range<Int>) -> (start: Int?, length: Int) {
        var start: Int?
        var length = 0
        for x in xRange {
            let p = rgba(x: x, y: y)
            if p.0 + p.1 + p.2 < 200 {
                if start == nil { start = x }
                length += 1
            } else if start != nil {
                break
            }
        }
        return (start, length)
    }
}
