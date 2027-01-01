import SwiftData
import SwiftUI
import XCTest
@testable import QiCompass

/// S10 补时辰升级闭环测试(docs/时辰未知-slices/S10)。
///
/// 覆盖 slice 验收:
/// - **hash 重建**:submit → 新 content_hash ≠ 老盘;老盘 ChartSnapshot 归档保留
///   (2026-10-17 起 link 走**替换语义**——旧 link 删除,不降级进名册);
///   请求 = 「原出生日期 + 新时辰 + 原 gender/place」,`hour_known=true` + `late_night` 清空
/// - **补后判据翻转**:新 payload `hour_known=true` → `hourUnknownGate == .hourKnown`,
///   付费墙拦截判据 `isPurchaseIntercepted` 翻回 false(价格与购买恢复)
/// - **静默态开关**:`hour_unknown_accepted` 写穿 payload(decodeIfPresent 老盘兼容);
///   开 → 三触点判据翻静默;关 → 恢复提示
/// - **触点路由**:合盘拦截卡目标盘路由(`addHourTargetHash(forBlockedPair:)`)/
///   每日运势静默判据(`refreshHourFlags`)/ roster hash remap / 渲染冒烟
@MainActor
final class AddHourFlowTests: XCTestCase {

    private var container: ModelContainer!
    private var apiClient: MockAPIClient!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var orchestrator: DeepAnalysisOrchestrator!
    /// TASK-32.7:补时辰走共用的「替换本机命盘」例程;云端上报由替身录制。
    private var replacement: StubReplacementReporting!

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        let context = container.mainContext
        apiClient = MockAPIClient()
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        let interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        let counter = DailyReadCounter.makeIsolatedForTesting()
        let reader = CachedInterpretationReader(
            identityResolver: identityResolver,
            cacheStore: interpretStore
        )
        orchestrator = DeepAnalysisOrchestrator(
            apiClient: apiClient,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: counter,
            interpretationReader: reader,
            userLinkStore: linkStore
        )
        replacement = StubReplacementReporting(context: context)
        // roster 持久化走 UserDefaults.standard(进程级),测试间清干净防串扰
        CompatibilityRosterPersistence.clear()
        // TASK-49.4:给正在看的别人补时辰,记录经 replaceLocally remap(走 .standard)
        clearViewedRecords()
    }

    override func tearDownWithError() throws {
        CompatibilityRosterPersistence.clear()
        clearViewedRecords()
        replacement = nil
        orchestrator = nil
        linkStore = nil
        chartStore = nil
        apiClient = nil
        container = nil
        try super.tearDown()
    }

    // MARK: - 测试夹具

    private static let pillar = PillarDTO(
        ganZhi: "甲子", gan: "甲", zhi: "子",
        ganElement: "wood", zhiElement: "water",
        hideGan: ["癸"], shishenGan: "比肩", shishenZhi: ["正印"],
        nayin: "海中金", dishi: "沐浴", xunkong: "戌亥"
    )

    /// 时辰未知老盘请求(S04 契约:12:00 占位 + late_night=true)。
    private static func oldRequest() -> BaziCalculateRequest {
        BaziCalculateRequest(
            birthDatetime: "1988-05-15T12:00:00",
            timezone: "Asia/Shanghai",
            gender: "female",
            longitude: 116.4,
            latitude: 39.9,
            placeName: "北京",
            geonameId: nil,
            ziHourRule: "zi_next_day",
            hourKnown: false,
            lateNight: true
        )
    }

    /// 时辰未知老盘响应(手构,不走 mock:mock trueSolarTime 恒非 null 会把
    /// birthSolarTime 挂到设备时区,污染「原出生日期」锚点;真实后端对
    /// hour_known=false 恒回 true_solar_time=null → 走 S05 存档回退路径)。
    private static func oldResponse(contentHash: String) -> BaziResponse {
        makeResponse(contentHash: contentHash, hourKnown: false, hourPillar: nil, trueSolarTime: nil)
    }

    /// 四柱全盘响应(判据 .hourKnown,路由测试的 A 盘夹具)。
    private static func knownResponse(contentHash: String) -> BaziResponse {
        makeResponse(
            contentHash: contentHash,
            hourKnown: true,
            hourPillar: pillar,
            trueSolarTime: Date(timeIntervalSince1970: 580_262_400)
        )
    }

    private static func makeResponse(
        contentHash: String,
        hourKnown: Bool,
        hourPillar: PillarDTO?,
        trueSolarTime: Date?
    ) -> BaziResponse {
        let ganzhi = GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金")
        return BaziResponse(
            contentHash: contentHash,
            trueSolarTime: trueSolarTime,
            trueSolarOffsetMinutes: -14.4,
            utcOffsetSeconds: 28800,
            pillars: PillarsDTO(year: pillar, month: pillar, day: pillar, hour: hourPillar),
            mingGong: ganzhi, shenGong: ganzhi, taiYuan: ganzhi,
            elementBalance: ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3),
            favorableElements: [], unfavorableElements: [],
            dayMasterStrength: hourKnown ? "balanced" : "unknown_hour",
            tiaoshouApplied: false,
            xijiMethod: nil, patternHint: nil,
            shensha: [],
            luckPillars: [],
            currentLuckPillar: nil, currentYearPillar: nil,
            currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: CalcRuleSnapshotDTO(
                library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
                trueSolarLongitude: 116.4, trueSolarOffsetMinutes: -14.4,
                schemaVersion: 1, birthTimezone: "Asia/Shanghai", hourKnown: hourKnown
            ),
            boundaryWarning: nil,
            yearBranchZodiac: "Rat",
            yearBranchFriends: ["Ox"], yearBranchClash: "Horse"
        )
    }

    /// 存档一张时辰未知老盘(可选建 link);返回存档后的 snapshot。
    @discardableResult
    private func archiveOldChart(
        contentHash: String = "s10_old_three_pillar",
        alias: String? = "我自己"
    ) throws -> ChartSnapshot {
        let request = Self.oldRequest()
        let response = Self.oldResponse(contentHash: contentHash)
        _ = try chartStore.upsert(response: response, request: request)
        if let alias {
            _ = try linkStore.upsert(
                userId: UserIdentity.userLocalId,
                snapshotHash: response.contentHash,
                alias: alias
            )
        }
        return try XCTUnwrap(chartStore.get(contentHash: contentHash))
    }

    private func makeVM(hash: String) throws -> AddHourViewModel {
        try AddHourViewModel.make(
            snapshotHash: hash,
            orchestrator: orchestrator,
            chartStore: chartStore,
            linkStore: linkStore,
            replacement: replacement
        )
    }

    // MARK: - 替换本机命盘 + 云端上报(TASK-32.7)

    func testAddHourSubmitDeletesOldReadingsAndReportsReplacement() async throws {
        let old = try archiveOldChart()  // 老盘有 link(编辑场景)
        let context = container.mainContext
        context.insert(InterpretationCache(
            contentHash: old.contentHash, module: "daily_fortune", promptVersion: 1,
            language: "zh", provider: "anthropic", model: "m",
            interpretation: "旧盘解读", generatedAt: .now))
        context.insert(DailyFortuneSnapshot(
            chartHash: old.contentHash, targetDate: .now, dayPillar: "甲子", dayRelation: "比肩",
            hourPillars: Data(), huangliYi: [], huangliJi: [], cachedUntil: .now))
        try context.save()
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(14)
        let oldHash = old.contentHash

        let submitted = await vm.submit()
        let response = try XCTUnwrap(submitted)
        let newHash = response.contentHash

        // 关联改到新盘(alias 继承),老盘 link 没了
        let links = try context.fetch(FetchDescriptor<UserSnapshotLink>())
        XCTAssertEqual(links.map(\.snapshotHash), [newHash])
        XCTAssertEqual(links.first?.alias, "我自己")
        // 旧盘的本机解读(章节 / 每日)删除;旧快照仍归档
        let oldReadings = try context.fetch(FetchDescriptor<InterpretationCache>(
            predicate: #Predicate { $0.contentHash == oldHash }))
        let oldDaily = try context.fetch(FetchDescriptor<DailyFortuneSnapshot>(
            predicate: #Predicate { $0.chartHash == oldHash }))
        XCTAssertTrue(oldReadings.isEmpty)
        XCTAssertTrue(oldDaily.isEmpty)
        XCTAssertNotNil(try chartStore.get(contentHash: old.contentHash))
        // 向云端上报替换放后台(登录时先 push 再 replace;未登录入队、登录后补报)
        for _ in 0..<50 where replacement.reported.isEmpty {
            await Task.yield()  // MainActor 上的后台 Task,让出执行权后即落地
        }
        XCTAssertEqual(replacement.reported.map(\.oldHash), [old.contentHash])
        XCTAssertEqual(replacement.reported.map(\.newHash), [newHash])
    }

    func testAddHourRequestCarriesNoUtcOffset() async throws {
        // 补时辰是首次排盘:不带偏移(此前那张是时辰未知盘,占位时刻的偏移对新盘无意义)
        let old = try archiveOldChart(alias: nil)
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: old.contentHash))
        let request = try XCTUnwrap(snapshot.addHourRequest(hour: 14, minute: 30))
        XCTAssertNil(request.utcOffsetSeconds)
        XCTAssertNotNil(try chartStore.birthRequest(contentHash: old.contentHash)?.utcOffsetSeconds,
                       "解读 / 每日 / 问事用的重建请求带偏移(来自排盘响应)")
    }

    // MARK: - hash 重建 + 编辑场景隔离

    func testSubmit_RebuildsRequestFromArchive_HourKnownTrueLateNightCleared() async throws {
        let old = try archiveOldChart()
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10) // 巳时中点 10:00

        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        // 新 hash ≠ 老 hash(2h 时辰桶参与计算;mock hash 内嵌钟面串,
        // 可反查请求 = 原出生日期 1988-05-15 + 新时辰 10:00,即编辑场景隔离)
        XCTAssertNotEqual(newResponse.contentHash, old.contentHash)
        XCTAssertTrue(newResponse.contentHash.contains("1988-05-15T10:00:00"),
                      "请求必须是「原出生日期+新时辰」的出生地裸钟面: \(newResponse.contentHash)")
        XCTAssertTrue(newResponse.contentHash.contains("Asia/Shanghai"))
        // 新 payload:hour_known=true(mock 回显请求 flag)+ late_night 作废清空
        let newSnapshot = try XCTUnwrap(chartStore.get(contentHash: newResponse.contentHash))
        let decoded = try chartStore.decodeResponse(from: newSnapshot)
        XCTAssertTrue(decoded.isHourKnown, "补后 hour_known 必须翻 true")
        XCTAssertNil(decoded.lateNight, "补的是确定时辰 → late_night 作废清空")
        XCTAssertEqual(decoded.calcRuleSnapshot.hourKnown, true)
    }

    func testSubmit_OldChartArchived_LinkReplaced() async throws {
        // 2026-10-17 替换语义:老三柱盘 **ChartSnapshot 归档保留**(内容寻址可回溯),
        // 但**link 被删除**——旧版本盘不再降级进「我的」名册
        let old = try archiveOldChart()
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10)

        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        XCTAssertNotNil(try chartStore.get(contentHash: old.contentHash), "老盘快照必须保留(归档可查)")
        XCTAssertNotNil(try chartStore.get(contentHash: newResponse.contentHash))
        XCTAssertNil(try linkStore.findAlias(snapshotHash: old.contentHash),
                     "老盘 link 必须删除(替换语义，防名册残留旧版本盘)")
        XCTAssertEqual(try linkStore.list(userId: UserIdentity.userLocalId).count, 1,
                       "补时辰后单人名册恒一条 link(新盘)")
    }

    func testSubmit_InheritsAliasToNewLink() async throws {
        let old = try archiveOldChart(alias: "妈妈")
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10)

        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        XCTAssertEqual(try linkStore.findAlias(snapshotHash: newResponse.contentHash), "妈妈",
                       "新盘 link 继承原 alias(编辑场景隔离，名字不丢)")
    }

    func testSubmit_TempChartWithoutLink_CreatesNoLink() async throws {
        // 合盘临时人盘(无 link,D6 红线):重算后同样不建 link
        let old = try archiveOldChart(alias: nil)
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10)

        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        XCTAssertNil(try linkStore.findAlias(snapshotHash: newResponse.contentHash),
                     "老盘无 link → 新盘不得建 link(临时人不洗成正式命盘)")
    }

    // MARK: - 替换语义(2026-10-17 拍板):runCalculation 换 hash 删旧命主 link

    /// 改生辰后的同源请求(只改 birthDatetime,其余字段不动)。
    private static func changedRequest() -> BaziCalculateRequest {
        BaziCalculateRequest(
            birthDatetime: "1990-08-20T12:00:00",
            timezone: "Asia/Shanghai",
            gender: "female",
            longitude: 116.4,
            latitude: 39.9,
            placeName: "北京",
            geonameId: nil,
            ziHourRule: "zi_next_day",
            hourKnown: false,
            lateNight: true
        )
    }

    func testRunCalculation_HashChanged_ReplacesOldPrimaryLink() async throws {
        // 首盘(onboarding 路径):写 link,无旧可删
        let first = try await orchestrator.runCalculation(request: Self.oldRequest(), alias: "我自己")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: first.contentHash), "我自己")

        // 改生辰重排(mock hash 内嵌 birthDatetime → 必换 hash):
        // 旧命主 link 被删,新 link 顶上——旧版本盘不降级进「我的」名册
        let second = try await orchestrator.runCalculation(request: Self.changedRequest(), alias: "我自己")
        XCTAssertNotEqual(second.contentHash, first.contentHash)
        XCTAssertNil(try linkStore.findAlias(snapshotHash: first.contentHash),
                     "旧命主 link 必须删除(替换语义)")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: second.contentHash), "我自己")
        XCTAssertEqual(try linkStore.list(userId: UserIdentity.userLocalId).count, 1,
                       "单人单盘:不残留历史版本 link")
        // ChartSnapshot 归档保留(内容寻址,历史解读缓存仍可回溯)
        XCTAssertNotNil(try chartStore.get(contentHash: first.contentHash))
    }

    func testRunCalculation_SameHash_UpdatesAliasKeepsSingleLink() async throws {
        // 同盘重排(出生信息缺料「重新排盘」出口常见路径):hash 相同 → 原位更新
        // alias,不删不重建
        let first = try await orchestrator.runCalculation(request: Self.oldRequest(), alias: "我自己")
        let second = try await orchestrator.runCalculation(request: Self.oldRequest(), alias: "阿宇")
        XCTAssertEqual(second.contentHash, first.contentHash)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: first.contentHash), "阿宇",
                       "同 hash 重排只更新 alias")
        XCTAssertEqual(try linkStore.list(userId: UserIdentity.userLocalId).count, 1)
    }

    func testSubmit_HashNotChanged_GuardsExplicitly() async throws {
        // 闭环守卫:老盘 hash 恰与重算响应同值(此处令老盘 hash = mock 会产出的
        // 同钟面 hash)→ 显式报错,不静默接受「假闭环」(判据不会翻转)
        let oldHash = "mock_1988-05-15T12:00:00_Asia/Shanghai_116.4"
        let old = try archiveOldChart(contentHash: oldHash)
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(12) // 午时 → 12:00,与老盘占位钟面同串

        let result = await vm.submit()

        XCTAssertNil(result, "hash 未变 → submit 必须失败返回 nil")
        guard case .failed(let message) = vm.phase else {
            return XCTFail("hash 未变必须显式 failed，实际: \(vm.phase)")
        }
        XCTAssertFalse(message.isEmpty, "失败文案必须是人话(非空)")
    }

    // MARK: - 补后判据翻转(付费墙恢复)

    func testSubmit_GateFlipsToHourKnown_AndPaywallUnlocks() async throws {
        let old = try archiveOldChart()
        // 前置:老盘判据 = 时辰未知·日柱确定(付费墙拦截态)
        let oldDecoded = try chartStore.decodeResponse(from: old)
        XCTAssertEqual(oldDecoded.hourUnknownGate, .hourUnknownDayDetermined)

        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10)
        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        // S07 判据单一事实源 = payload:新盘翻 .hourKnown → 付费墙自然恢复
        XCTAssertEqual(newResponse.hourUnknownGate, .hourKnown)
        let entitlementStore = EntitlementStore(modelContext: container.mainContext)
        let purchaseManager = PurchaseManager(
            entitlementStore: entitlementStore, apiClient: apiClient
        )
        let paywallVM = PaywallViewModel(
            module: .deepAnalysis,
            contentHash: newResponse.contentHash,
            purchaseManager: purchaseManager
        )
        XCTAssertFalse(paywallVM.isPurchaseIntercepted,
                       "补后付费墙拦截判据必须翻 false(价格与购买恢复)")
    }

    // MARK: - 静默态开关(D7「我确实不知道」)

    func testSilenceToggle_WritesThroughAndRoundTrips() throws {
        let old = try archiveOldChart()
        let vm = try makeVM(hash: old.contentHash)
        XCTAssertFalse(vm.hourUnknownAccepted, "初始 = 老盘 payload(未静默)")

        // 开启 → 写穿 payload
        vm.setHourUnknownAccepted(true)
        let silenced = try chartStore.decodeResponse(from: old)
        XCTAssertTrue(silenced.isHourSilenced, "开启必须落档 hour_unknown_accepted=true")

        // 关闭 → 提示恢复(false 写 nil,回到老盘 payload 形状)
        vm.setHourUnknownAccepted(false)
        let restored = try chartStore.decodeResponse(from: old)
        XCTAssertFalse(restored.isHourSilenced)
        XCTAssertNil(restored.hourUnknownAccepted, "关闭写 nil(encodeIfPresent 省 key)")
        XCTAssertEqual(vm.phase, .idle, "开关写档成功不留错误态")
    }

    func testLegacyPayloadWithoutAcceptedKey_DecodesAsNotSilenced() throws {
        // 2026-08-15 教训回归:S10 之前的老盘缺 key → 不 crash、不静默
        let old = try archiveOldChart()
        let decoded = try chartStore.decodeResponse(from: old)
        XCTAssertNil(decoded.hourUnknownAccepted)
        XCTAssertFalse(decoded.isHourSilenced, "缺 key → 未静默(decodeIfPresent)")
    }

    // MARK: - 触点路由

    func testMake_ThrowsWhenTargetSnapshotMissing() {
        XCTAssertThrowsError(try makeVM(hash: "no_such_hash")) { error in
            XCTAssertTrue(error is AddHourError, "目标盘缺失必须显式抛错，实际: \(error)")
        }
    }

    func testRosterPersistence_RemapsHashAfterRecalc() async throws {
        let old = try archiveOldChart()
        CompatibilityRosterPersistence.saveV2(
            personAHash: "a_hash", context: "general",
            roster: .init(
                entries: [
                    .archived(snapshotHash: "other_hash"),
                    .archived(snapshotHash: old.contentHash),
                ],
                selectedEntryID: "archived:\(old.contentHash)"
            )
        )
        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10)
        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        let persisted = CompatibilityRosterPersistence.loadV2()
        XCTAssertEqual(persisted?.entries,
                       [.archived(snapshotHash: "other_hash"),
                        .archived(snapshotHash: newResponse.contentHash)],
                       "他人盘补时辰换新盘 → 名单 hash 原地换新(该人留在名单，对级关系自然重算)")
        XCTAssertEqual(persisted?.selectedEntryID, "archived:\(newResponse.contentHash)",
                       "选中 id 内嵌的 archived:<hash> 同步换新")
        XCTAssertEqual(CompatibilityRosterPersistence.loadPersonAHash(), "a_hash", "无关 A 盘不动")

        // 自己盘:A hash 同样 remap
        CompatibilityRosterPersistence.saveV2(
            personAHash: old.contentHash, context: "general",
            roster: .init(entries: [], selectedEntryID: nil)
        )
        CompatibilityRosterPersistence.remapHash(from: old.contentHash, to: newResponse.contentHash)
        XCTAssertEqual(CompatibilityRosterPersistence.loadPersonAHash(), newResponse.contentHash)
    }

    /// R4 修订配套(2026-10-06 review 核实):loadArchivedChart 的「三柱一致
    /// 即同人」兜底 remap 已拔除(同日生两人会串隐私输入),同人补时辰的
    /// M4/M5 输入沿用收敛到 submit 的显式 remap 单点——此处钉住该接线。
    func testSubmit_RemapsDeepUserInputToNewHash() async throws {
        let old = try archiveOldChart()
        DeepUserInputPersistence.saveM4(.init(age: 41, concern: "体力"), contentHash: old.contentHash)
        DeepUserInputPersistence.saveM5(.init(assets: "存款稳定", preference: "保守"), contentHash: old.contentHash)
        var newHashForCleanup: String?
        defer {
            [old.contentHash, newHashForCleanup].compactMap { $0 }.forEach {
                UserDefaults.standard.removeObject(forKey: DeepUserInputPersistence.m4KeyPrefix + $0)
                UserDefaults.standard.removeObject(forKey: DeepUserInputPersistence.m5KeyPrefix + $0)
            }
        }

        let vm = try makeVM(hash: old.contentHash)
        vm.setShichenHour(10)
        let newResponse = try await XCTUnwrapAsync(await vm.submit())
        newHashForCleanup = newResponse.contentHash

        XCTAssertEqual(
            DeepUserInputPersistence.loadM4(contentHash: newResponse.contentHash),
            .init(age: 41, concern: "体力"),
            "补时辰换新 hash:M4 输入必须随 submit 迁移(兜底 remap 拔除后的唯一沿用路径)"
        )
        XCTAssertEqual(
            DeepUserInputPersistence.loadM5(contentHash: newResponse.contentHash)?.preference,
            "保守",
            "M5 输入同样迁移"
        )
        XCTAssertNotNil(
            DeepUserInputPersistence.loadM4(contentHash: old.contentHash),
            "老 key 保留(可回溯语义，与 remapHash 契约一致)"
        )
    }

    func testCompatibilityRouting_BlockedPairTargetHash() throws {
        // 合盘拦截卡 CTA 路由:自己无时辰 → 自己盘;他人无时辰 → 对方盘;临时人 → nil
        let context = container.mainContext
        let interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        let reader = CachedInterpretationReader(identityResolver: identityResolver, cacheStore: interpretStore)
        let compatOrchestrator = CompatibilityOrchestrator(
            apiClient: apiClient,
            compatibilityStore: CompatibilitySnapshotStore(context: context),
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: DailyReadCounter.makeIsolatedForTesting(),
            interpretationReader: reader
        )
        let compatVM = CompatibilityViewModel(
            orchestrator: compatOrchestrator,
            chartStore: chartStore,
            compatibilityStore: CompatibilitySnapshotStore(context: context),
            entitlementStore: EntitlementStore(modelContext: context),
            modelContext: context
        )

        // 夹具:自己盘无时辰 + 他人盘四柱全
        let selfOld = try archiveOldChart(contentHash: "s10_self_unknown", alias: "我自己")
        let otherSnapshot = try archiveOldChart(contentHash: "s10_other_full", alias: "朋友")
        compatVM.archivedCharts = [
            ArchivedChart(snapshotHash: selfOld.contentHash, alias: "我自己",
                          birthDate: selfOld.birthSolarTime, gender: "female",
                          dayMaster: "甲", snapshot: selfOld),
            ArchivedChart(snapshotHash: otherSnapshot.contentHash, alias: "朋友",
                          birthDate: otherSnapshot.birthSolarTime, gender: "male",
                          dayMaster: "甲", snapshot: otherSnapshot),
        ]
        compatVM.selectedChartAIndex = 0

        func blockedSummary(entry: RosterEntry, personBHash: String) -> PairSummary {
            PairSummary(
                id: "hour_unknown:\(entry.id)", entry: entry, personBHash: personBHash,
                displayName: "对方", birthDate: nil, dayMaster: "—", fiveElements: "",
                dayMasterRelation: "", compatibilityHash: "", isInterpreted: false,
                status: .hourUnknownBlocked
            )
        }

        // ① 自己无时辰 → 全部对的路由都指向自己盘(根因在 A)
        XCTAssertTrue(compatVM.isSelfHourUnknown, "前置:A 盘判据 = 无时辰")
        let pairOther = blockedSummary(entry: .archived(snapshotHash: otherSnapshot.contentHash),
                                       personBHash: otherSnapshot.contentHash)
        XCTAssertEqual(compatVM.addHourTargetHash(forBlockedPair: pairOther), selfOld.contentHash)
        // TASK-36.2:自己缺时辰 → 「发消息问 TA」不出(自己优先)
        XCTAssertEqual(compatVM.hourGap(forBlockedPair: pairOther), .selfMissing)

        // ② A 盘正常 → 他人存档盘无时辰 → 路由到对方盘(personBHash)
        let knownUpset = try chartStore.upsert(
            response: Self.knownResponse(contentHash: "s10_self_known"),
            request: BaziCalculateRequest(
                birthDatetime: "1985-01-01T08:00:00", timezone: "Asia/Shanghai",
                gender: "male", longitude: 116.4, latitude: 39.9, placeName: "北京",
                geonameId: nil, ziHourRule: "zi_next_day"
            )
        )
        let knownSnapshot = knownUpset.snapshot
        compatVM.archivedCharts[0] = ArchivedChart(
            snapshotHash: knownSnapshot.contentHash, alias: "我自己",
            birthDate: knownSnapshot.birthSolarTime, gender: "male",
            dayMaster: "甲", snapshot: knownSnapshot
        )
        XCTAssertFalse(compatVM.isSelfHourUnknown)
        XCTAssertEqual(compatVM.addHourTargetHash(forBlockedPair: pairOther),
                       otherSnapshot.contentHash, "他人盘无时辰 → 该对路由到对方盘")
        // TASK-36.2:路由到对方盘 → 缺的是对方,出「发消息问 TA」
        XCTAssertEqual(compatVM.hourGap(forBlockedPair: pairOther), .partnerMissing)

        // ③ 临时对方(personBHash 空串)→ nil(CTA 不渲染)
        let tempEntry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1990-01-01T10:00:00", timezone: "Asia/Shanghai",
                gender: "male", longitude: 116.4
            ),
            alias: nil, resolvedHash: nil,
            place: .custom(longitude: 116.4, timezone: "Asia/Shanghai")
        )
        let pairTemp = blockedSummary(entry: tempEntry, personBHash: "")
        XCTAssertNil(compatVM.addHourTargetHash(forBlockedPair: pairTemp),
                     "临时对方无存档 hash → 无路由(CTA 不渲染)")
        XCTAssertEqual(compatVM.hourGap(forBlockedPair: pairTemp), .bothKnown,
                       "临时对方不涉及(36.2b 等用户确认)")
    }

    func testDailyFortune_RefreshHourFlags_ReadsSilenceFlag() throws {
        // 运势末尾行判据:静默态写穿后轻量刷新(hash 不变,不重跑排盘管线)
        let old = try archiveOldChart()
        let context = container.mainContext
        let interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        let reader = CachedInterpretationReader(identityResolver: identityResolver, cacheStore: interpretStore)
        let vm = DailyFortuneViewModel(
            orchestrator: DailyFortuneOrchestrator(
                apiClient: apiClient,
                dailyStore: DailyFortuneSnapshotStore(context: context),
                interpretStore: interpretStore,
                chartStore: chartStore,
                counter: DailyReadCounter.makeIsolatedForTesting(),
                interpretationReader: reader
            ),
            chartStore: chartStore,
            dailyStore: DailyFortuneSnapshotStore(context: context)
        )

        vm.refreshHourFlags(chartHash: old.contentHash)
        XCTAssertEqual(vm.hourGate, .hourUnknownDayDetermined, "判据 = 老盘 payload")
        XCTAssertFalse(vm.isHourUnknownAccepted, "初始未静默 → 末尾行用主动提示文案")

        try chartStore.setHourUnknownAccepted(contentHash: old.contentHash, accepted: true)
        vm.refreshHourFlags(chartHash: old.contentHash)
        XCTAssertTrue(vm.isHourUnknownAccepted, "静默写穿后轻量刷新即可见面(文案降中性)")

        vm.refreshHourFlags(chartHash: nil)
        // nil → no-op,不 crash(防御路径)
    }

    // MARK: - 渲染冒烟(测试 target 无 ViewInspector,对齐 S08 范式)

    func testAddHourSheetRendersWithoutCrash() throws {
        let old = try archiveOldChart()
        let vm = try makeVM(hash: old.contentHash)
        let vc = UIHostingController(rootView: AddHourSheet(
            vm: vm, onCancel: {}, onRecalculated: { _ in }
        ))
        let size = vc.view.sizeThatFits(CGSize(width: 390, height: 844))
        XCTAssertGreaterThan(size.height, 0, "sheet body 求值须产出可布局内容(不 crash)")

        // 静默态分支也须可渲染(toggle 后时辰输入收起)
        vm.setHourUnknownAccepted(true)
        let vc2 = UIHostingController(rootView: AddHourSheet(
            vm: vm, onCancel: {}, onRecalculated: { _ in }
        ))
        XCTAssertGreaterThan(vc2.view.sizeThatFits(CGSize(width: 390, height: 844)).height, 0)
    }

    func testAddHourSheetAskPartnerRowVariantsRenderWithoutCrash() throws {
        // TASK-36.2:缺的是对方时辰(`.partnerMissing`)时多一行「不知道 TA 的
        // 时辰？发消息问 TA」(ShareLink)。出不出由 `PairHourGap.resolve` 决定(自有单测);
        // sheet 是 ScrollView,sizeThatFits 恒等于提议尺寸,量不出行高,这里只做渲染冒烟——
        // 三种取值的分支都能求值不 crash
        let old = try archiveOldChart()
        let vm = try makeVM(hash: old.contentHash)
        // 首项是可选的 nil(深度解析 / 「我的」页不传),不是 `PairHourGap` 的某个 case
        for hourGap in [PairHourGap?.none, .some(.bothKnown), .some(.selfMissing), .some(.partnerMissing)] {
            let vc = UIHostingController(rootView: AddHourSheet(
                vm: vm, onCancel: {}, onRecalculated: { _ in }, hourGap: hourGap
            ))
            XCTAssertGreaterThan(
                vc.view.sizeThatFits(CGSize(width: 390, height: 844)).height, 0,
                "hourGap=\(String(describing: hourGap)) 分支须可渲染(不 crash)")
        }
        let link = UIHostingController(rootView: PartnerHourAskLink(message: "测试消息"))
        XCTAssertGreaterThan(link.view.sizeThatFits(CGSize(width: 390, height: 100)).height, 0,
                             "「发消息问 TA」chip 须可渲染")
    }

    func test发消息问TA_显不显示_只看对方缺不看是否已接受不知道() {
        // TASK-38.6:partnerMissing × 是否已接受「不知道」四种组合——只有对方缺时辰才显示,
        // 与 `hourUnknownAccepted` 无关(点「我确实不知道」后 / 老盘本来就标过「不知道」都还在)
        XCTAssertTrue(
            AddHourSheet.showsAskPartnerRow(hourGap: .partnerMissing, hourUnknownAccepted: false),
            "对方缺 + 未接受「不知道」→ 显示")
        XCTAssertTrue(
            AddHourSheet.showsAskPartnerRow(hourGap: .partnerMissing, hourUnknownAccepted: true),
            "对方缺 + 已接受「不知道」→ 仍显示(最需要问对方的人)")
        XCTAssertFalse(
            AddHourSheet.showsAskPartnerRow(hourGap: .selfMissing, hourUnknownAccepted: false),
            "自己缺 → 不显示(该问家里人,不是 TA)")
        XCTAssertFalse(
            AddHourSheet.showsAskPartnerRow(hourGap: .selfMissing, hourUnknownAccepted: true))
        XCTAssertFalse(
            AddHourSheet.showsAskPartnerRow(hourGap: nil, hourUnknownAccepted: false),
            "深度解析 / 「我的」页调用处不传 → 不显示")
        XCTAssertFalse(
            AddHourSheet.showsAskPartnerRow(hourGap: nil, hourUnknownAccepted: true))
    }

    func testAddHourSheetAskPartnerRow_已接受不知道_静默态分支也可渲染() throws {
        // TASK-38.6:行挪出 `timeSection` 后,时刻区收起(已接受「不知道」)的分支也要能求值
        let old = try archiveOldChart()
        let vm = try makeVM(hash: old.contentHash)
        vm.setHourUnknownAccepted(true)
        XCTAssertTrue(vm.hourUnknownAccepted)
        XCTAssertTrue(
            AddHourSheet.showsAskPartnerRow(
                hourGap: .partnerMissing, hourUnknownAccepted: vm.hourUnknownAccepted),
            "已接受「不知道」的对方盘,这一行仍应显示")
        let vc = UIHostingController(rootView: AddHourSheet(
            vm: vm, onCancel: {}, onRecalculated: { _ in }, hourGap: .partnerMissing
        ))
        XCTAssertGreaterThan(
            vc.view.sizeThatFits(CGSize(width: 390, height: 844)).height, 0,
            "静默态 + 对方缺时辰 分支须可渲染(不 crash)")
    }

    func testGateNoticeRendersWithWiredCTA() {
        let vc = UIHostingController(rootView: HourUnknownGateNotice(
            title: L10n.PaywallGate.title,
            reason: L10n.PaywallGate.paywallReason,
            silenced: true,
            onAddHour: {}
        ))
        XCTAssertGreaterThan(
            vc.view.sizeThatFits(CGSize(width: 390, height: 400)).height, 0,
            "静默态 + 已接线 CTA 分支须可渲染(不 crash)"
        )
    }

    /// async 版 XCTUnwrap(项目无该 helper,本地定义)。
    // MARK: - 排盘入参存档(G 条 2026-10-08 拍板:只补存字段,行为不变)

    func testUpsert_排盘入参存档字段随Payload往返_老形状缺key不崩() throws {
        // 带全字段的请求:钟面 birth_datetime + geoname_id 必须落 payload 并可解回
        let request = BaziCalculateRequest(
            birthDatetime: "1990-03-15T14:30:00",
            timezone: "Asia/Shanghai",
            gender: "male",
            longitude: 116.4,
            latitude: 39.9,
            placeName: "北京",
            geonameId: 1816670,
            ziHourRule: "zi_next_day",
            hourKnown: true,
            lateNight: nil
        )
        let response = Self.knownResponse(contentHash: "g_archive_roundtrip")
        _ = try chartStore.upsert(response: response, request: request)
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: "g_archive_roundtrip"))
        let decoded = try chartStore.decodeResponse(from: snapshot)
        XCTAssertEqual(
            decoded.archivedBirthDatetime, "1990-03-15T14:30:00",
            "钟面 birth_datetime 必须原样存档(未来自动重签的原料)")
        XCTAssertEqual(decoded.archivedGeonameId, 1816670)

        // 老快照形状(payload 无 archived_* key)必须照常解码为 nil
        // (2026-08-15 keyNotFound 教训:payload 加字段必须 decodeIfPresent)
        let json = try JSONSerialization.jsonObject(with: snapshot.payload)
        guard var dict = json as? [String: Any] else {
            return XCTFail("payload 应为 JSON 对象")
        }
        XCTAssertNotNil(dict.removeValue(forKey: "archived_birth_datetime"),
                        "前置:新存档 payload 应含 archived_birth_datetime")
        XCTAssertNotNil(dict.removeValue(forKey: "archived_geoname_id"))
        let strippedData = try JSONSerialization.data(withJSONObject: dict)
        let legacy = try APICoder.decoder.decode(BaziResponse.self, from: strippedData)
        XCTAssertNil(legacy.archivedBirthDatetime, "老 payload 缺 key → nil(不得 keyNotFound)")
        XCTAssertNil(legacy.archivedGeonameId)
    }

    private func XCTUnwrapAsync<T>(_ expression: @autoclosure () async throws -> T?,
                                   _ message: String = "") async throws -> T {
        let value = try await expression()
        return try XCTUnwrap(value, message)
    }

    // MARK: - 给正在看的别人补时辰(TASK-49.4)

    private func clearViewedRecords() {
        UserDefaults.standard.removeObject(forKey: ViewedChartPersistence.key)
        PurchasedChartNames.clear()
    }

    func testAddHourForTheViewedPerson_UsesTheNameInTheTitleOnlyAndCreatesNoLink() async throws {
        let old = try archiveOldChart(alias: nil)   // 别人的盘:无 link
        try ViewedChartPersistence.save(.init(contentHash: old.contentHash, alias: "妈妈"))
        let vm = try AddHourViewModel.make(
            snapshotHash: old.contentHash, orchestrator: orchestrator, chartStore: chartStore,
            linkStore: linkStore, replacement: replacement, titleAlias: "妈妈")
        XCTAssertEqual(vm.titleAlias, "妈妈")
        XCTAssertNil(vm.displayAlias, "称呼只用于标题;传给 displayAlias 就会给别人建 link")
        vm.setShichenHour(10)

        let newResponse = try await XCTUnwrapAsync(await vm.submit())

        XCTAssertNil(try linkStore.findAlias(snapshotHash: newResponse.contentHash), "不建 link")
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard)?.contentHash, newResponse.contentHash,
            "正在看的记录跟到新 hash,补完还在看妈妈")
        // 有 link 的盘:titleAlias 让位给 displayAlias(本来就有称呼)
        _ = try archiveOldChart(contentHash: "s10_with_link", alias: "我自己")
        let linked = try AddHourViewModel.make(
            snapshotHash: "s10_with_link", orchestrator: orchestrator, chartStore: chartStore,
            linkStore: linkStore, replacement: replacement, titleAlias: "妈妈")
        XCTAssertEqual(linked.displayAlias, "我自己")
        XCTAssertNil(linked.titleAlias)
    }
}

// MARK: - T12 AI 数据授权(D4=B 复选框拍板)

final class DataConsentRecordTests: XCTestCase {
    override func tearDown() {
        let suite = UserDefaults(suiteName: "test-data-consent")!
        suite.removePersistentDomain(forName: "test-data-consent")
        super.tearDown()
    }

    private func makeDefaults() -> UserDefaults {
        let suite = UserDefaults(suiteName: "test-data-consent")!
        suite.removePersistentDomain(forName: "test-data-consent")
        return suite
    }

    func test_recordConsent_writesBothKeys() throws {
        let d = makeDefaults()
        XCTAssertFalse(DataConsent.isCurrent(defaults: d), "未同意 → 非当前")
        DataConsent.recordConsent(defaults: d)
        XCTAssertTrue(DataConsent.isCurrent(defaults: d))
        XCTAssertEqual(d.integer(forKey: DataConsent.versionKey), 1)
        let at = try XCTUnwrap(d.string(forKey: DataConsent.atKey))
        XCTAssertNotNil(ISO8601DateFormatter().date(from: at), "at 键为 ISO 8601:\(at)")
    }

    func test_clear_removesBothKeys() {
        let d = makeDefaults()
        DataConsent.recordConsent(defaults: d)
        DataConsent.clear(defaults: d)
        XCTAssertFalse(DataConsent.isCurrent(defaults: d))
        XCTAssertNil(d.string(forKey: DataConsent.atKey))
    }

    func test_versionBelowCurrent_isNotCurrent() {
        // 老版本同意(文案实质变化 bump 后):必须重新弹补授权
        let d = makeDefaults()
        d.set(0, forKey: DataConsent.versionKey)
        XCTAssertFalse(DataConsent.isCurrent(defaults: d))
        DataConsent.recordConsent(defaults: d)
        XCTAssertTrue(DataConsent.isCurrent(defaults: d))
    }

    // MARK: 启动分流判据(needsRetroConsent,对齐 CompleteOnceGate 纯函数范式;
    // 测试 target 无 ViewInspector,RootTabView @State 分流本身待真机走查)。
    // 任务书护栏四场景在判据层的映射:
    // ① 未授权老用户启动弹 sheet ② 同意后不再弹
    // ③ 新用户走 onboarding 确认后不弹 ④ 重置后需重新授权

    func test_needsRetroConsent_legacyUserWithoutConsent_isTrue() {
        // ① 老用户(hasSeenOnboarding=true)无同意记录 → 需要补授权
        let d = makeDefaults()
        XCTAssertTrue(DataConsent.needsRetroConsent(hasSeenOnboarding: true, defaults: d))
    }

    func test_needsRetroConsent_afterConsent_isFalse() {
        // ② 同意(写入两键)后 → 不再弹
        let d = makeDefaults()
        DataConsent.recordConsent(defaults: d)
        XCTAssertFalse(DataConsent.needsRetroConsent(hasSeenOnboarding: true, defaults: d))
    }

    func test_needsRetroConsent_newUser_isFalse_onboardingCoversIt() {
        // ③ 新用户(hasSeenOnboarding=false):不走补授权路径——由确认 sheet
        // 的必勾复选框覆盖(分流条件互斥,补授权 sheet 不与 onboarding 冲突)
        let d = makeDefaults()
        XCTAssertFalse(DataConsent.needsRetroConsent(hasSeenOnboarding: false, defaults: d))
    }

    func test_needsRetroConsent_afterReset_goesOnboardingNotRetroSheet() {
        // ④ 重置全部数据:两键被清 + hasSeenOnboarding=false → 判据 false,
        // 走 onboarding(确认 sheet 重新要求勾选),不直接弹补授权 sheet
        let d = makeDefaults()
        DataConsent.recordConsent(defaults: d)
        DataConsent.clear(defaults: d)
        XCTAssertFalse(DataConsent.isCurrent(defaults: d))
        XCTAssertFalse(DataConsent.needsRetroConsent(hasSeenOnboarding: false, defaults: d))
        // 对照:若只清键而 hasSeenOnboarding 仍为 true(异常态),判据 true
        // 会弹补授权——不产生「无授权可用 AI」的漏洞
        XCTAssertTrue(DataConsent.needsRetroConsent(hasSeenOnboarding: true, defaults: d))
    }
}
