import XCTest
@testable import QiCompass

/// 捌章目录行 + 主页 CTA 状态派生测试(盘面小景 S4,仿 PillarSlotModel 范式:
/// 视图分支经纯模型断言,不依赖 ViewInspector)。
final class DeepAnalysisChapterRowTests: XCTestCase {

    // MARK: - ChapterRowModel.resolve

    func test_row_nilState_freeModule_isUnreadFree() {
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m0, state: nil, hasEntitlement: false),
            .unreadFree
        )
    }

    func test_row_nilState_paidModuleWithoutEntitlement_isLockedPaid() {
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m2, state: nil, hasEntitlement: false),
            .lockedPaid
        )
    }

    func test_row_nilState_paidModuleWithEntitlement_isUnreadFree() {
        // 已购但未开始:实线徽可开卷,不是锁
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m7, state: nil, hasEntitlement: true),
            .unreadFree
        )
    }

    func test_row_ok_isRead() {
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m1, state: .ok(text: "x", cached: false), hasEntitlement: false),
            .read
        )
        // 付费章 ok 后即使无 entitlement 查询值也保持已读(购后退款回退不在 UI 语义内)
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m3, state: .ok(text: "x", cached: true), hasEntitlement: false),
            .read
        )
    }

    func test_row_fetching_failed_needsInput_locked() {
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m0, state: .fetching, hasEntitlement: false),
            .generating
        )
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m2, state: .failed(message: "网络不稳"), hasEntitlement: true),
            .retryable
        )
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m4, state: .needsInput, hasEntitlement: true),
            .needsInput
        )
        // VM 付费守卫显式置 locked(如购买回退):保持锁态,不被 entitlement 覆盖
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m5, state: .locked, hasEntitlement: true),
            .lockedPaid
        )
    }

    func test_row_pending_fallsBackToAccessSemantics() {
        // 链上游 pending 且链未跑(断链/达限残留):免费章视觉同未读,
        // 付费未购同锁——恢复主路径是 CTA 续读/回前台自动续跑,不在目录行
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m1, state: .pending, hasEntitlement: false),
            .unreadFree
        )
        XCTAssertEqual(
            ChapterRowModel.resolve(module: .m6, state: .pending, hasEntitlement: false),
            .lockedPaid
        )
    }

    func test_row_pending_chainRunningFree_isQueued() {
        // 2026-10-15:链在跑 + 免费章排队 → 排队中(行尾静态小字,
        // 点击不进章只提示——等待页「约半分钟」对排队章是虚假承诺)
        XCTAssertEqual(
            ChapterRowModel.resolve(
                module: .m1, state: .pending, hasEntitlement: false,
                chainRunning: true),
            .queued
        )
    }

    func test_row_pending_chainRunningPaidUnpaid_staysLockedPaid() {
        // 付费未购章排队中不给「会自动生成」承诺:链走到它只会落 .locked,
        // 维持付费锁视觉(PaidTag + 点击付费墙)
        XCTAssertEqual(
            ChapterRowModel.resolve(
                module: .m2, state: .pending, hasEntitlement: false,
                chainRunning: true),
            .lockedPaid
        )
    }

    func test_row_pending_chainRunningPaidEntitled_isQueued() {
        // 已购付费章:链会自动生成它,排队承诺成立
        XCTAssertEqual(
            ChapterRowModel.resolve(
                module: .m7, state: .pending, hasEntitlement: true,
                chainRunning: true),
            .queued
        )
    }

    // MARK: - HomeCTAModel.resolve

    func test_cta_coldStart_isOpenFirstM0() {
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: [:], remainingReads: 3, hasEntitlement: false),
            .openFirst(.m0)
        )
    }

    func test_cta_freeRead_resumesNextUnread() {
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
        ]
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 2, hasEntitlement: false),
            .resume(.m1)
        )
    }

    /// 2026-12-05 拍板:终态被拒章(422)没有可续读内容,CTA 跳过它指向下一个未读章。
    func test_cta_skipsRejectedChapter() {
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
            .m1: .rejected,
        ]
        // 未付费:m2 起是锁章 → 解印全本(不是「续读 · m1」)
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 2, hasEntitlement: false),
            .unlockAll
        )
        // 已付费:续读指向 m2,不卡在被拒的 m1
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 0, hasEntitlement: true),
            .resume(.m2)
        )
    }

    func test_cta_freeExhausted_noEntitlement_isUnlockAll() {
        // 免费两章已读,无 entitlement:下一可读章不存在(付费全锁)→ 解印
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
            .m1: .ok(text: "b", cached: true),
        ]
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 5, hasEntitlement: false),
            .unlockAll
        )
    }

    func test_cta_entitled_continuesIntoPaidChapters() {
        // 已购:付费章是合法续读对象,不弹解印
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
            .m1: .ok(text: "b", cached: true),
        ]
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 5, hasEntitlement: true),
            .resume(.m2)
        )
    }

    func test_cta_limitReached_blocksNextUnread() {
        // 免费章未读完 + 次数耗尽 → ghost(已读章仍可从目录行重读)
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
        ]
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 0, hasEntitlement: false),
            .limitReached
        )
    }

    func test_cta_allRead_isReread() {
        var states: [ModuleID: ModuleState] = [:]
        for module in ModuleID.allCases {
            states[module] = .ok(text: "t", cached: true)
        }
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 0, hasEntitlement: true),
            .reread
        )
    }

    func test_cta_limitReached_passesEntitledPaidResume() {
        // 次数耗尽但下一章是**已购付费章**(拍板①:付费 m2-m7 不扣本地池,
        // 本地池 = 免费体验配额,付费护栏在服务端 paid 桶)→ 开卷不拦;
        // 修复前 remaining≤0 一刀切 .limitReached,已购内容被 CTA 谎报拦死
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
            .m1: .ok(text: "b", cached: true),
        ]
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 0, hasEntitlement: true),
            .resume(.m2)
        )
    }

    func test_cta_limitReached_stillBlocksFreeNext() {
        // 次数耗尽且下一章是免费章(要扣本地池)→ 仍 .limitReached
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
        ]
        XCTAssertEqual(
            HomeCTAModel.resolve(moduleStates: states, remainingReads: 0, hasEntitlement: true),
            .limitReached
        )
    }

    // MARK: - ChainProgress(2026-09-08 断点续跑:主页进度横幅纯派生)

    func test_chainProgress_freeUser_runnableIsTwo() {
        // 免费盘:runnable = M0/M1(付费未购不计、M4/M5 无输入不计),全未生成
        let progress = ChainProgress.resolve(
            moduleStates: [:], hasEntitlement: false, hasM4Input: false, hasM5Input: false
        )
        XCTAssertEqual(progress.total, 2)
        XCTAssertEqual(progress.done, 0)
        XCTAssertEqual(progress.remaining, 2)
        XCTAssertEqual(progress.estimatedMinutes, 2, "2 章 × 45s = 90s → 向上取整 2 分钟")
    }

    func test_chainProgress_entitled_excludesUnfilledM4M5_includesWhenFilled() {
        let states: [ModuleID: ModuleState] = [.m0: .ok(text: "a", cached: true)]
        // 已购但 M4/M5 未填输入:runnable = M0-M3 + M6 + M7 = 6(等用户动作的章不占预计耗时)
        let unfilled = ChainProgress.resolve(
            moduleStates: states, hasEntitlement: true, hasM4Input: false, hasM5Input: false
        )
        XCTAssertEqual(unfilled.total, 6)
        XCTAssertEqual(unfilled.done, 1)
        XCTAssertEqual(unfilled.remaining, 5)
        XCTAssertEqual(unfilled.estimatedMinutes, 4, "5 章 × 45s = 225s → ceil = 4 分钟")
        // 填了输入:捌章全计
        let filled = ChainProgress.resolve(
            moduleStates: states, hasEntitlement: true, hasM4Input: true, hasM5Input: true
        )
        XCTAssertEqual(filled.total, 8)
        XCTAssertEqual(filled.done, 1)
        XCTAssertEqual(filled.remaining, 7)
    }

    func test_chainProgress_estimateMinutesCeiling() {
        XCTAssertEqual(ChainProgress.estimatedMinutes(remaining: 0), 0)
        XCTAssertEqual(ChainProgress.estimatedMinutes(remaining: 1), 1, "45s → 1 分钟")
        XCTAssertEqual(ChainProgress.estimatedMinutes(remaining: 2), 2, "90s → 2 分钟")
        XCTAssertEqual(ChainProgress.estimatedMinutes(remaining: 8), 6, "360s → 6 分钟")
    }

    func test_chainProgress_doneCountsOnlyRunnableOks() {
        // 付费未购时付费章的 ok 不进 done/total(购买回退等极端场景下横幅口径不膨胀)
        let states: [ModuleID: ModuleState] = [
            .m0: .ok(text: "a", cached: true),
            .m2: .ok(text: "b", cached: true),
        ]
        let progress = ChainProgress.resolve(
            moduleStates: states, hasEntitlement: false, hasM4Input: false, hasM5Input: false
        )
        XCTAssertEqual(progress.total, 2)
        XCTAssertEqual(progress.done, 1)
        XCTAssertEqual(progress.remaining, 1)
    }

    // MARK: - B1(2026-11-06):阅读页 pending 态分诊

    func test_pendingChapterBody_链在跑_排队等待() {
        XCTAssertEqual(
            PendingChapterBody.resolve(state: .pending, chainRunning: true),
            .calculating,
            "链在跑的 pending = 排队章，维持三墨点等待观感"
        )
    }

    func test_pendingChapterBody_链已停_断链残留引导() {
        XCTAssertEqual(
            PendingChapterBody.resolve(state: .pending, chainRunning: false),
            .stalledGuide,
            "链停 + pending = 无人生成的残留，必须渲染引导态(说明 + 继续生成 CTA)，不得再演布算中"
        )
    }

    func test_pendingChapterBody_非pending防御_等待观感() {
        XCTAssertEqual(
            PendingChapterBody.resolve(state: .fetching, chainRunning: false),
            .calculating,
            "非 pending 态不经本模型;防御性按等待观感(不误报可续跑)"
        )
        XCTAssertEqual(
            PendingChapterBody.resolve(state: nil, chainRunning: false),
            .calculating
        )
    }

    // MARK: - A4(2026-11-06):大运「当前」高亮比 startYear

    func test_luckPillar_isCurrent_比startYear_六十甲子回绕不双高亮() {
        // 60 年前后两步同干支大运(ganZhi 相同,startYear 不同)
        let early = LuckPillarDTO(ganZhi: "甲子", startYear: 1990, endYear: 1999, startAge: 1, endAge: 10)
        let late = LuckPillarDTO(ganZhi: "甲子", startYear: 2050, endYear: 2059, startAge: 61, endAge: 70)
        let current = CurrentPillarDTO(ganZhi: "甲子", startYear: 2050, endYear: 2059)

        XCTAssertFalse(
            LuckPillarsTimeline.isCurrent(early, current: current),
            "ganZhi 同但 startYear 不同:早柱不得高亮(旧 ganZhi 比较会双高亮)"
        )
        XCTAssertTrue(
            LuckPillarsTimeline.isCurrent(late, current: current),
            "startYear 对齐的当前柱必须高亮"
        )
        XCTAssertFalse(
            LuckPillarsTimeline.isCurrent(late, current: nil),
            "无当前柱(nil)全不高亮"
        )
    }

    // MARK: - A1(2026-11-06):真太阳时按出生地时区渲染

    /// 北京出生盘的钟面必须按 +08 渲染,与设备时区无关(美东设备此前
    /// 会把钟面/日期错位)。
    func test_trueSolarTimeText_按出生地时区渲染() throws {
        var beijing = Calendar(identifier: .gregorian)
        beijing.timeZone = try XCTUnwrap(TimeZone(identifier: "Asia/Shanghai"))
        let instant = beijing.date(from: DateComponents(
            year: 1993, month: 5, day: 21, hour: 2, minute: 30))!

        // meta 行消费点(ChartHeaderView)
        XCTAssertEqual(
            ChartHeaderView.trueSolarTimeText(instant, timezoneID: "Asia/Shanghai"),
            "1993-05-21 02:30",
            "真太阳时钟面按出生地时区(+08)渲染，设备时区无关"
        )
        // 老快照 tzID nil:兜底设备时区(与既有行为一致,只断言可渲染)
        XCTAssertFalse(ChartHeaderView.trueSolarTimeText(instant, timezoneID: nil).isEmpty)
        // 非法标识符同兜底,不崩
        XCTAssertFalse(ChartHeaderView.trueSolarTimeText(instant, timezoneID: "Not/AZone").isEmpty)
    }
}

// MARK: - 日主那句话(DayMasterVerdict,2026-12-26)

/// 四柱下的那句话:英文界面此前直接显示后端的中文整句。语言与模板都显式传参,断言不随
/// 测试设备的语言变;译文从编译产物里按语言取,锁的是真正上屏的那句。
@MainActor
final class DayMasterVerdictTests: XCTestCase {

    private func strings(_ language: AppLanguage) throws -> [String: String] {
        let folder = [AppLanguage.zh: "zh-Hans", .zhHant: "zh-Hant", .en: "en"][language]
        let path = try XCTUnwrap(
            Bundle.main.path(
                forResource: "Localizable", ofType: "strings", inDirectory: nil, forLocalization: folder),
            "\(language) 编译产物缺 Localizable.strings")
        return try XCTUnwrap(NSDictionary(contentsOfFile: path) as? [String: String])
    }

    private func verdict(
        _ language: AppLanguage, strength: String?,
        favorable: [String] = [], unfavorable: [String] = [], hasDayPillar: Bool = true
    ) throws -> DayMasterVerdict? {
        let table = try strings(language)
        let pillar = PillarDTO(
            ganZhi: "丙午", gan: "丙", zhi: "午", ganElement: "fire", zhiElement: "fire",
            hideGan: ["丁", "己"], shishenGan: "日主", shishenZhi: ["劫财", "伤官"],
            nayin: "天河水", dishi: "帝旺", xunkong: "寅卯")
        return DayMasterVerdict(
            response: TestCharts.response(
                contentHash: "verdict", strength: strength, day: hasDayPillar ? pillar : nil,
                favorable: favorable, unfavorable: unfavorable),
            language: language,
            localized: { table[$0.rawValue] ?? "缺译文 \($0.rawValue)" })
    }

    /// 十个模板 × 三语都有译文,且恰好一个 `%@`——多一个或少一个都会丢词。
    func test_templates_haveOneSlotInEveryLanguage() throws {
        for language in AppLanguage.allCases {
            let table = try strings(language)
            for template in DayMasterVerdict.Template.allCases {
                let text = try XCTUnwrap(table[template.rawValue], "\(language) 缺 \(template.rawValue)")
                XCTAssertEqual(text.components(separatedBy: "%@").count, 2, "\(language) \(text)")
            }
        }
    }

    func test_english_isEnglishOnly() throws {
        let text = try XCTUnwrap(verdict(
            .en, strength: "strong", favorable: ["金", "水", "土"], unfavorable: ["木", "火"])).text
        XCTAssertEqual(
            text,
            "Your Day Master is Bǐng Fire, on the strong side. "
                + "Metal, Water and Earth support you. Wood and Fire support you less.")
        for strength in ["strong", "weak", "balanced", "special_pattern", "unknown_hour", "new_value"] {
            let text = try XCTUnwrap(verdict(.en, strength: strength, favorable: ["水"], unfavorable: ["火"])).text
            XCTAssertNil(
                text.range(of: "\\p{Han}", options: .regularExpression), "英文界面漏出中文(\(strength)): \(text)")
        }
    }

    /// 英文谓语跟着单复数变。
    func test_english_singularVerb() throws {
        XCTAssertEqual(
            try verdict(.en, strength: "weak", favorable: ["水"], unfavorable: ["火"])?.text,
            "Your Day Master is Bǐng Fire, on the weak side. Water supports you. Fire supports you less.")
    }

    func test_chinese_joinsFavorableAndUnfavorable() throws {
        XCTAssertEqual(
            try verdict(.zh, strength: "strong", favorable: ["金", "水", "土"], unfavorable: ["木", "火"])?.text,
            "日主丙火，身强。\n喜金、水、土，忌木、火。")
        XCTAssertEqual(
            try verdict(.zhHant, strength: "weak", favorable: ["水"], unfavorable: ["火"])?.text,
            "日主丙火，身弱。\n喜水，忌火。")
        // 只有一侧:不留半句,也不多标点
        XCTAssertEqual(
            try verdict(.zh, strength: "balanced", favorable: ["水"])?.text, "日主丙火，命局中和。\n喜水。")
        XCTAssertEqual(try verdict(.zh, strength: "balanced")?.text, "日主丙火，命局中和。")
    }

    /// 从格与时辰未知:后端把喜忌留空;就算响应里带了,也不说。
    func test_specialPatternAndUnknownHour_neverNameElements() throws {
        for language in AppLanguage.allCases {
            for strength in ["special_pattern", "unknown_hour"] {
                XCTAssertEqual(
                    try verdict(language, strength: strength, favorable: ["水"], unfavorable: ["火"]),
                    try verdict(language, strength: strength), "\(language) \(strength)")
            }
        }
    }

    /// 旺衰取值不认识(老响应 / 未来后端新值)→ 只说日主,不猜强弱。
    func test_unknownStrength_onlyNamesDayMaster() throws {
        for strength in [nil, "new_value"] {
            XCTAssertEqual(try verdict(.zh, strength: strength)?.text, "日主丙火。")
            XCTAssertEqual(try verdict(.en, strength: strength)?.text, "Your Day Master is Bǐng Fire.")
        }
    }

    func test_ambiguousDayPillar_isNil() throws {
        XCTAssertNil(try verdict(.en, strength: "strong", favorable: ["水"], hasDayPillar: false))
    }

    /// 日主与五行词单独成段(界面按它着色),其余是正文。
    func test_elementWordsAreSeparateSegments() throws {
        let verdict = try XCTUnwrap(
            verdict(.en, strength: "strong", favorable: ["金", "水"], unfavorable: ["木"]))
        XCTAssertEqual(
            verdict.segments.filter { $0.element != nil }.map(\.text), ["Bǐng Fire", "Metal", "Water", "Wood"])
        XCTAssertEqual(verdict.segments.compactMap(\.element), [.fire, .metal, .water, .wood])
    }
}

// MARK: - 真太阳时一行(DeepAnalysisHomeView.sunTimeLine,2026-12-26)

/// 换算结果全部来自后端的 `true_solar_time`,客户端只负责写出来。
@MainActor
final class SunTimeLineTests: XCTestCase {

    /// 24 小时制地区,断言不随模拟器设置变。
    private static let locale = Locale(identifier: "en_GB")

    private func line(
        birth: String, solar: String?, zone: String? = "America/New_York", place: String? = "Testville"
    ) throws -> String? {
        var solarDate: Date?
        if let solar, let zone {
            let formatter = DateFormatter()
            formatter.locale = Locale(identifier: "en_US_POSIX")
            formatter.timeZone = TimeZone(identifier: zone)
            formatter.dateFormat = "yyyy-MM-dd HH:mm"
            solarDate = try XCTUnwrap(formatter.date(from: solar))
        }
        return DeepAnalysisHomeView.sunTimeLine(
            response: TestCharts.response(contentHash: "sun", trueSolarTime: solarDate, birthTimezone: zone),
            request: TestCharts.request(birthDatetime: birth, placeName: place, geonameId: nil),
            locale: Self.locale)
    }

    private func expected(_ solar: String, clock: String, dayOffset: Int) -> String {
        L10n.DeepChart.sunTime(place: "Testville", clock: clock, solar: solar, solarDayOffset: dayOffset)
    }

    func test_sameDay() throws {
        XCTAssertEqual(
            try line(birth: "1990-07-15T14:30:00", solar: "1990-07-15 13:28"),
            expected("13:28", clock: "14:30", dayOffset: 0))
    }

    /// 午夜前后出生:换算后落到前一天 / 后一天,必须写明,不能只给一个钟点。
    func test_crossesMidnight() throws {
        XCTAssertEqual(
            try line(birth: "1990-03-01T00:20:00", solar: "1990-02-28 23:24"),
            expected("23:24", clock: "00:20", dayOffset: -1))
        XCTAssertEqual(
            try line(birth: "1990-12-31T23:50:00", solar: "1991-01-01 00:10"),
            expected("00:10", clock: "23:50", dayOffset: 1))
        XCTAssertEqual(
            Set([-1, 0, 1].map { expected("00:10", clock: "23:50", dayOffset: $0) }).count, 3,
            "三种情况各有各的句子")
    }

    /// 时辰未知(后端不给真太阳时)、缺出生地时区(老快照)→ 不写,不猜。
    func test_missingInputs_areNil() throws {
        XCTAssertNil(try line(birth: "1990-07-15T12:00:00", solar: nil))
        XCTAssertNil(try line(birth: "1990-07-15T14:30:00", solar: nil, zone: nil))
        XCTAssertNil(try line(birth: "not-a-date", solar: "1990-07-15 13:28"))
    }

    /// 没有地名(老快照)也读得通:写「出生地」。
    func test_missingPlace_usesBirthplace() throws {
        let text = try XCTUnwrap(line(birth: "1990-07-15T14:30:00", solar: "1990-07-15 13:28", place: nil))
        XCTAssertTrue(text.contains(L10n.CitySearch.placeInSentence), text)
    }
}
