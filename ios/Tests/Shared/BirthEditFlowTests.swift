import SwiftData
import XCTest
@testable import QiCompass

/// 「修改出生信息」(TASK-32.8):表单预填 / 提交分流 / 确认框收尾 / 取消 / 待完成记录与启动重放。
@MainActor
final class BirthEditFlowTests: XCTestCase {

    private var container: ModelContainer!
    private var context: ModelContext!
    private var client: SyncRecordingAPIClient!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var interpretStore: InterpretationCacheStore!
    private var dailyStore: DailyFortuneSnapshotStore!
    private var compatibilityStore: CompatibilitySnapshotStore!
    private var entitlementStore: EntitlementStore!
    private var orchestrator: DeepAnalysisOrchestrator!
    private var replacement: StubReplacementReporting!
    private var rebind: EntitlementRebindService!
    /// 每个用例各自一套隔离的 UserDefaults suite(待完成记录落在这里)。
    private var defaults: UserDefaults = TestCharts.isolatedDefaults()

    private let old = "edit_old_chart"
    private let new = "edit_new_chart"

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        context = container.mainContext
        client = SyncRecordingAPIClient()
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        interpretStore = InterpretationCacheStore(context: context)
        dailyStore = DailyFortuneSnapshotStore(context: context)
        compatibilityStore = CompatibilitySnapshotStore(context: context)
        entitlementStore = EntitlementStore(modelContext: context)
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: client), cacheStore: interpretStore)
        orchestrator = DeepAnalysisOrchestrator(
            apiClient: client, chartStore: chartStore, interpretStore: interpretStore,
            counter: DailyReadCounter.makeIsolatedForTesting(),
            interpretationReader: reader, userLinkStore: linkStore)
        replacement = StubReplacementReporting(context: context)
        rebind = EntitlementRebindService(
            apiClient: client, chartStore: chartStore,
            compatibilityStore: compatibilityStore, modelContext: context)
        CompatibilityRosterPersistence.clear()
        BirthEditJournal.clear()
        UserDefaults.standard.removeObject(forKey: ChartReplacementOutbox.defaultsKey)
        // TASK-49.4:更正别人的盘收尾经 replaceLocally remap 正在看的记录(走 .standard)
        clearViewedRecords()
    }

    override func tearDownWithError() throws {
        BirthEditJournal.clear()
        UserDefaults.standard.removeObject(forKey: ChartReplacementOutbox.defaultsKey)
        CompatibilityRosterPersistence.clear()
        clearViewedRecords()
        replacement = nil
        orchestrator = nil
        container = nil
        try super.tearDown()
    }

    // MARK: - 夹具

    /// 存档当前盘 + 关联(别名「我自己」)+ 一条旧盘解读。
    private func seedCurrentChart(alias: String? = "我自己") throws {
        try TestCharts.archive(old, in: chartStore)
        if let alias {
            _ = try linkStore.upsert(
                userId: UserIdentity.currentUserId, snapshotHash: old, alias: alias)
        }
        try seedReading(chartHash: old, module: "m0_structure")
    }

    private func seedReading(chartHash: String, module: String) throws {
        context.insert(InterpretationCache(
            contentHash: chartHash, module: module, promptVersion: 1, language: "zh",
            provider: "anthropic", model: "m", interpretation: "解读", generatedAt: .now))
        try context.save()
    }

    private func seedDeepPurchase(_ transactionId: String = "deep_tx", contentHash: String) throws {
        context.insert(Entitlement(
            transactionId: transactionId, productId: "sku", contentHash: contentHash,
            module: EntitlementModule.baziDeep, userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now, isActive: true))
        try context.save()
    }

    private func entitlementHashes() throws -> [String: String] {
        let rows = try context.fetch(FetchDescriptor<Entitlement>())
        return Dictionary(rows.map { ($0.transactionId, $0.contentHash) }, uniquingKeysWith: { a, _ in a })
    }

    private func makeVM(loggedIn: Bool = false) throws -> EditBirthViewModel {
        try EditBirthViewModel.make(
            snapshotHash: old, apiClient: client, orchestrator: orchestrator,
            entitlementStore: entitlementStore, chartStore: chartStore, linkStore: linkStore,
            interpretStore: interpretStore, dailyStore: dailyStore,
            compatibilityStore: compatibilityStore, replacement: replacement, rebind: rebind,
            auth: SyncAuthStub(isLoggedIn: loggedIn), defaults: defaults,
            cityLookup: { _ in nil })
    }

    /// 把表单改成另一张盘(改出生日期)。
    private func changeBirthDate(_ vm: EditBirthViewModel, to wall: String) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd"
        formatter.timeZone = calendar.timeZone
        let day = formatter.date(from: wall)!
        vm.form.birthDate = calendar.date(from: calendar.dateComponents([.year, .month, .day], from: day))
    }

    private func waitForReport() async {
        for _ in 0..<200 where replacement.reported.isEmpty {
            await Task.yield()
        }
    }

    // MARK: - 表单预填

    func testSeedRebuildsTheArchivedRequestWhenFormIsUntouched() throws {
        try seedCurrentChart(alias: nil)
        let vm = try makeVM()

        XCTAssertTrue(vm.form.validateForm().isEmpty, "预填后表单直接可提交")
        XCTAssertEqual(try vm.form.buildRequest(), TestCharts.request(),
                       "没改任何字段 → 请求与当初排盘的请求逐字段相同")
        XCTAssertEqual(vm.form.hourKnown, true)
        XCTAssertNil(vm.form.lateNightChoice)
        XCTAssertEqual(vm.form.alias, L10n.BirthForm.aliasDefault, "无 link 的盘别名取默认值")
    }

    func testSeedHourUnknownChartKeepsPlaceholderAndLateNightAnswer() throws {
        try TestCharts.archive(old, in: chartStore, request: TestCharts.hourUnknownRequest())
        let vm = try makeVM()

        XCTAssertFalse(vm.form.hourKnown)
        XCTAssertEqual(vm.form.lateNightChoice, .yes)
        XCTAssertTrue(vm.form.validateForm().isEmpty)
        let rebuilt = try vm.form.buildRequest()
        XCTAssertEqual(rebuilt.birthDatetime, "1990-03-15T12:00:00", "12:00 占位钟面原样")
        XCTAssertFalse(rebuilt.hourKnown)
        XCTAssertEqual(rebuilt.lateNight, true)
    }

    func testSeedCustomPlaceWithoutCityRecord() throws {
        let custom = BaziCalculateRequest(
            birthDatetime: "1990-03-15T14:30:00", timezone: "Asia/Shanghai", gender: "male",
            longitude: 116.4, latitude: nil, placeName: nil, geonameId: nil, ziHourRule: "zi_next_day")
        try TestCharts.archive(old, in: chartStore, request: custom)
        let vm = try makeVM()

        XCTAssertEqual(vm.form.selectedPlace, .custom(longitude: 116.4, timezone: "Asia/Shanghai"))
    }

    func testSeedCityLookupIsUsedAndFallsBackToArchivedFields() throws {
        try seedCurrentChart(alias: nil)
        let record = CityRecord(
            geonameId: 1816670, name: "Beijing", nameZh: "北京", countryCode: "CN",
            admin1Name: "北京", countryNameZh: "中国", latitude: 39.9, longitude: 116.4,
            timezone: "Asia/Shanghai", population: 1, isCN: true)
        let looked = try EditBirthViewModel.make(
            snapshotHash: old, apiClient: client, orchestrator: orchestrator,
            entitlementStore: entitlementStore, chartStore: chartStore, linkStore: linkStore,
            interpretStore: interpretStore, dailyStore: dailyStore,
            compatibilityStore: compatibilityStore, replacement: replacement, rebind: rebind,
            auth: SyncAuthStub(isLoggedIn: false), defaults: defaults, cityLookup: { _ in record })
        XCTAssertEqual(looked.form.selectedPlace, .city(record))

        // 城市库读不了:用存档字段拼等价记录,请求不变(错误记日志,不阻断打开表单)
        let fallback = try EditBirthViewModel.make(
            snapshotHash: old, apiClient: client, orchestrator: orchestrator,
            entitlementStore: entitlementStore, chartStore: chartStore, linkStore: linkStore,
            interpretStore: interpretStore, dailyStore: dailyStore,
            compatibilityStore: compatibilityStore, replacement: replacement, rebind: rebind,
            auth: SyncAuthStub(isLoggedIn: false), defaults: defaults,
            cityLookup: { _ in throw APIError.decodingError(URLError(.cannotOpenFile)) })
        XCTAssertEqual(try fallback.form.buildRequest(), TestCharts.request())
    }

    func testMakeFailsLoudWhenSnapshotOrBirthInfoIsMissing() throws {
        XCTAssertThrowsError(try makeVM()) { error in
            guard case EditBirthError.snapshotMissing? = error as? EditBirthError else {
                return XCTFail("存档缺失应显式报错,实际 \(error)")
            }
        }

        try TestCharts.archive(old, in: chartStore)
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: old))
        snapshot.payload = try APICoder.encoder.encode(TestCharts.response(contentHash: old))
        try context.save()  // 覆盖掉 upsert 注入的 archived_birth_datetime
        XCTAssertThrowsError(try makeVM()) { error in
            guard case EditBirthError.birthInfoUnavailable? = error as? EditBirthError else {
                return XCTFail("缺出生信息原料应显式报错,实际 \(error)")
            }
        }
    }

    func testMakeFailsLoudWhenTheArchivedWallClockIsUnparsable() throws {
        try TestCharts.archive(old, in: chartStore)
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: old))
        // 存档钟面是垃圾串:预填不了日期 → 显式报错,不留一张空表单让用户重填
        var json = try XCTUnwrap(
            JSONSerialization.jsonObject(with: snapshot.payload) as? [String: Any])
        json["archived_birth_datetime"] = "not-a-wall-clock"
        snapshot.payload = try JSONSerialization.data(withJSONObject: json)
        try context.save()

        XCTAssertThrowsError(try makeVM()) { error in
            guard case EditBirthError.birthInfoUnavailable? = error as? EditBirthError else {
                return XCTFail("钟面解析不出应显式报错,实际 \(error)")
            }
        }
    }

    func testStatusCopyResolvesEveryServerStatus() {
        // 键是驼峰(与 rawValue 的蛇形不同):7 个状态逐一查得到文案,不把键名当文案显示
        let rawKey = "rebind.sheet.status."
        for status in [RebindStatus.movable, .revertible, .alreadyRebound, .rebound,
                       .notAvailable, .sameChart, .targetEntitled] {
            let copy = L10n.Rebind.status(status)
            XCTAssertFalse(copy.hasPrefix(rawKey), "\(status) 没有文案,显示了键名 \(copy)")
        }
    }

    func testUnavailableCopyResolvesEveryReasonDistinctly() {
        let reasons: [AffectedPurchase.UnavailableReason] = [
            .newChartHourUnknown, .partnerBirthInfoMissing, .partnerHourUnknown,
            .selfBirthInfoMissing, .selfHourUnknown,
        ]
        var seen: [String] = []
        for reason in reasons {
            let copy = L10n.Rebind.unavailable(reason)
            XCTAssertFalse(copy.hasPrefix("rebind."), "\(reason) 没有文案,显示了键名 \(copy)")
            XCTAssertFalse(seen.contains(copy), "\(reason) 的文案与别的原因相同: \(copy)")
            seen.append(copy)
        }
    }

    // MARK: - 提交分流

    func testSubmitToTheSameChartEndsRightThere() async throws {
        try seedCurrentChart()
        await client.setCalculateResponses([TestCharts.response(contentHash: old)])
        let vm = try makeVM()
        var unchanged = 0
        vm.onUnchanged = { unchanged += 1 }

        await vm.submit()

        XCTAssertEqual(unchanged, 1, "hash 相同(只改了不参与 hash 的字段):不弹确认框")
        XCTAssertNil(vm.confirmation)
        XCTAssertEqual(vm.phase, .idle)
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只排盘,不预检")
        XCTAssertEqual(events.first, .calculate(birthDatetime: "1990-03-15T14:30:00", utcOffsetSeconds: 28800),
                       "日期、时间、时区都没改:沿用存档里的偏移(TASK-33.2),不随服务端 tzdata 变")
    }

    func testSubmitInvalidFormShowsErrorsWithoutCalculating() async throws {
        try seedCurrentChart()
        let vm = try makeVM()
        vm.form.gender = nil

        await vm.submit()

        XCTAssertEqual(vm.form.validateForm().count, 1)
        guard case .formInvalid(let errors) = vm.form.state else {
            return XCTFail("表单错误应留在表单上,实际 \(vm.form.state)")
        }
        XCTAssertEqual(errors.count, 1)
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    func testSubmitToANewChartWithoutPurchasesShowsConfirmWithoutServer() async throws {
        try seedCurrentChart()
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")

        await vm.submit()

        let model = try XCTUnwrap(vm.confirmation)
        XCTAssertTrue(model.serverSettled, "没有受影响的购买:确认框只写「旧解读会删除」")
        XCTAssertTrue(model.rows.isEmpty)
        XCTAssertFalse(model.needsServer)
        XCTAssertEqual(model.phase, .ready)
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只排盘,不预检")
        XCTAssertNil(try BirthEditJournal.load(from: defaults), "没发过提交请求:没有待完成记录")
    }

    func testSubmitCollectsPurchasesAndPrechecksWithOffsetCarryingTarget() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")

        await vm.submit()

        let model = try XCTUnwrap(vm.confirmation)
        XCTAssertEqual(model.rows.map(\.status), [.movable])
        XCTAssertFalse(model.serverSettled)
        let events = await client.rebindEvents
        XCTAssertEqual(events, [
            .calculate(birthDatetime: "1991-07-01T14:30:00", utcOffsetSeconds: nil),
            .rebind(dryRun: true, transactions: ["deep_tx"]),
        ])
        let item = await client.rebindRequests.first?.items.first
        XCTAssertEqual(item?.birth.utcOffsetSeconds, 28800, "改绑目标带服务端回的偏移")
        XCTAssertEqual(item?.birth.birthDatetime, "1991-07-01T14:30:00")
    }

    func testLoggedInSubmitRefreshesPurchasesFromTheServerFirst() async throws {
        try seedCurrentChart()  // 本机没有任何购买
        await client.setEntitlementListItems([EntitlementListItemDTO(
            transactionId: "remote_tx", productId: "sku", contentHash: old,
            module: EntitlementModule.baziDeep, userLocalId: "another-device", userId: "u1",
            purchasedAt: .now, originalPurchaseDate: .now,
            isActive: true, refundedAt: nil, revokedAt: nil)])
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM(loggedIn: true)
        changeBirthDate(vm, to: "1991-07-01")

        await vm.submit()

        let model = try XCTUnwrap(vm.confirmation)
        XCTAssertEqual(model.rows.map(\.purchase.id), ["remote_tx"],
                       "别的设备上买的购买:登录用户先从服务端刷新权益,再收集受影响的项")
        XCTAssertTrue(model.needsServer)
    }

    func testAnonymousSubmitDoesNotFetchTheServerEntitlementList() async throws {
        try seedCurrentChart()
        await client.setEntitlementListItems([EntitlementListItemDTO(
            transactionId: "remote_tx", productId: "sku", contentHash: old,
            module: EntitlementModule.baziDeep, userLocalId: "another-device", userId: "u1",
            purchasedAt: .now, originalPurchaseDate: .now,
            isActive: true, refundedAt: nil, revokedAt: nil)])
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM(loggedIn: false)
        changeBirthDate(vm, to: "1991-07-01")

        await vm.submit()

        let model = try XCTUnwrap(vm.confirmation)
        XCTAssertTrue(model.rows.isEmpty, "匿名用户不拉服务端权益列表,只看本机记录")
        XCTAssertTrue(model.serverSettled)
    }

    // MARK: - 有购买时不允许改成「不知道出生时间」(TASK-33.1)

    private func chooseHourUnknown(_ vm: EditBirthViewModel) {
        vm.form.setHourKnown(false)
        vm.form.lateNightChoice = .no
    }

    private func seedPair(aHash: String, bHash: String, pairHash: String) throws {
        context.insert(CompatibilitySnapshot(
            compatibilityHash: pairHash, personAHash: aHash, personBHash: bHash,
            context: "general", qualitativeAssessment: Data(), syncedFortune: Data()))
        try context.save()
    }

    private func formErrors(_ vm: EditBirthViewModel) -> [String]? {
        if case .formInvalid(let errors) = vm.form.state { return errors }
        return nil
    }

    func testHourUnknownIsBlockedWhenTheChartHasADeepPurchase() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new, hourKnown: false)])
        let vm = try makeVM()
        var unchanged = 0, replaced = 0
        vm.onUnchanged = { unchanged += 1 }
        vm.onReplaced = { replaced += 1 }
        chooseHourUnknown(vm)

        await vm.submit()

        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty, "排新盘之前就拦下:不调排盘接口")
        XCTAssertNil(vm.confirmation)
        XCTAssertEqual(vm.phase, .idle, "不是提交失败:表单保持打开等用户改")
        XCTAssertEqual(formErrors(vm), [L10n.EditBirth.hourUnknownPurchased], "错误显示在表单上")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
        XCTAssertEqual(try interpretStore.count(contentHash: old), 1, "旧解读不删")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old, "购买没动")
        XCTAssertEqual(unchanged, 0)
        XCTAssertEqual(replaced, 0)
    }

    func testHourUnknownIsBlockedWhenTheChartOnlyHasACompatibilityPurchase() async throws {
        try seedCurrentChart()
        try TestCharts.archive("partner_b", in: chartStore)
        try seedPair(aHash: old, bHash: "partner_b", pairHash: "pair_1")
        context.insert(Entitlement(
            transactionId: "pair_tx", productId: "sku", contentHash: "pair_1",
            module: EntitlementModule.compatibility, userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now, isActive: true))
        try context.save()
        await client.setCalculateResponses([TestCharts.response(contentHash: new, hourKnown: false)])
        let vm = try makeVM()
        chooseHourUnknown(vm)

        await vm.submit()

        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty, "A 盘是当前盘的合盘购买同样算「有购买」")
        XCTAssertEqual(formErrors(vm), [L10n.EditBirth.hourUnknownPurchased])
        XCTAssertNil(try chartStore.get(contentHash: new))
    }

    func testHourUnknownIsStillAllowedWithoutPurchases() async throws {
        try seedCurrentChart()
        await client.setCalculateResponses([TestCharts.response(contentHash: new, hourKnown: false)])
        let vm = try makeVM()
        chooseHourUnknown(vm)

        await vm.submit()

        let model = try XCTUnwrap(vm.confirmation, "没有购买:与改动前行为相同,进确认框")
        XCTAssertTrue(model.serverSettled, "时辰未知的盘不能做改绑目标:不问服务端")
        XCTAssertTrue(model.rows.isEmpty, "没有受影响的购买")
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只排盘,不预检")
    }

    func testHourUnknownGuardSeesPurchasesThatOnlyTheServerHas() async throws {
        try seedCurrentChart()
        XCTAssertNil(try makeVM().hourUnknownDisabledReason, "本机没有记录:表单提示不置灰")
        await client.setEntitlementListItems([EntitlementListItemDTO(
            transactionId: "remote_tx", productId: "sku", contentHash: old,
            module: EntitlementModule.baziDeep, userLocalId: UserIdentity.userLocalId, userId: "u1",
            purchasedAt: .now, originalPurchaseDate: .now,
            isActive: true, refundedAt: nil, revokedAt: nil)])
        await client.setCalculateResponses([TestCharts.response(contentHash: new, hourKnown: false)])
        let vm = try makeVM(loggedIn: true)
        chooseHourUnknown(vm)

        await vm.submit()

        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty, "登录用户先从服务端刷新权益:别处设备上的购买同样拦住")
        XCTAssertEqual(formErrors(vm), [L10n.EditBirth.hourUnknownPurchased])
        XCTAssertEqual(try entitlementHashes()["remote_tx"], old, "服务端的购买已拉到本机")
        XCTAssertEqual(vm.hourUnknownDisabledReason, L10n.EditBirth.hourUnknownPurchased,
                       "拦下之后表单同步置灰:与提交时的判断一致")
    }

    func testSecondSubmitIsIgnoredWhileTheHourUnknownGuardWaitsForTheServer() async throws {
        try seedCurrentChart()
        await client.setCalculateResponses([TestCharts.response(contentHash: new, hourKnown: false)])
        let vm = try makeVM(loggedIn: true)
        chooseHourUnknown(vm)
        await client.holdEntitlementList()

        let first = Task { await vm.submit() }
        for _ in 0..<2_000 where await client.entitlementListCalls == 0 { await Task.yield() }
        let calls = await client.entitlementListCalls
        XCTAssertEqual(calls, 1, "权益列表请求已发出并停在半途")
        XCTAssertEqual(vm.phase, .submitting, "等网络期间就置在飞:CTA 置灰、sheet 不许划走")
        await vm.submit()  // 等待期间的第二次点击
        let callsAfterSecondTap = await client.entitlementListCalls
        XCTAssertEqual(callsAfterSecondTap, calls, "第二次提交不发第二个请求")
        await client.releaseEntitlementList()
        await first.value

        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只排了一次盘")
        XCTAssertNotNil(vm.confirmation, "没有购买:第一次提交照常走到确认框")
    }

    func testHourUnknownHintFollowsLocalPurchases() throws {
        try seedCurrentChart()
        XCTAssertNil(try makeVM().hourUnknownDisabledReason, "没有购买:不置灰")

        try seedDeepPurchase(contentHash: old)
        XCTAssertEqual(try makeVM().hourUnknownDisabledReason, L10n.EditBirth.hourUnknownPurchased)
        XCTAssertFalse(L10n.EditBirth.hourUnknownPurchased.hasPrefix("editbirth."), "有文案,不显示键名")
    }

    // MARK: - 日期、时间、时区都没改时沿用存档偏移(TASK-33.2)

    /// 存档偏移 +8(28800);模拟服务端 tzdata 更新之后同一时刻会给 +9(32400):带存档偏移
    /// 排出来还是原来那张盘,不带就被算成另一张盘。
    private func installServerWithUpdatedTzdata() async {
        let old = self.old, new = self.new
        await client.setCalculateRouter { request in
            TestCharts.response(
                contentHash: request.utcOffsetSeconds == 28800 ? old : new,
                utcOffsetSeconds: request.utcOffsetSeconds ?? 32400)
        }
    }

    func testUnchangedDateAndTimeCarriesTheArchivedOffsetSoTheChartStaysTheSame() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await installServerWithUpdatedTzdata()
        let vm = try makeVM()
        var unchanged = 0, replaced = 0
        vm.onUnchanged = { unchanged += 1 }
        vm.onReplaced = { replaced += 1 }
        // 只改地名:坐标、时间、时区都不变
        vm.form.selectedPlace = .city(CityRecord(
            geonameId: 1816670, name: "Beijing", nameZh: "北平", countryCode: "CN",
            admin1Name: nil, countryNameZh: "中国", latitude: 39.9, longitude: 116.4,
            timezone: "Asia/Shanghai", population: 0, isCN: true))

        await vm.submit()

        let events = await client.rebindEvents
        XCTAssertEqual(events, [.calculate(birthDatetime: "1990-03-15T14:30:00", utcOffsetSeconds: 28800)],
                       "沿用存档偏移,不用服务端现在的 +9")
        XCTAssertEqual(unchanged, 1, "还是原来那张盘:走「没换盘」分支")
        XCTAssertEqual(replaced, 0)
        XCTAssertNil(vm.confirmation, "不弹确认框")
        XCTAssertEqual(try interpretStore.count(contentHash: old), 1, "旧解读不删")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old, "唯一一次改绑没被用掉")
    }

    func testChangedTimeDoesNotCarryTheArchivedOffset() async throws {
        try seedCurrentChart()
        await installServerWithUpdatedTzdata()
        let vm = try makeVM()
        vm.form.setShichenHour(16)

        await vm.submit()

        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "改了时间:按首次排盘,不带偏移")
    }

    func testChangedTimezoneDoesNotCarryTheArchivedOffset() async throws {
        try seedCurrentChart()
        await installServerWithUpdatedTzdata()
        let vm = try makeVM()
        vm.form.selectedPlace = .custom(longitude: 116.4, timezone: "Asia/Tokyo")

        await vm.submit()

        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "改了时区:按首次排盘,不带偏移")
    }

    func testFillingInTheHourDoesNotCarryTheArchivedOffset() async throws {
        try TestCharts.archive(old, in: chartStore, request: TestCharts.hourUnknownRequest())
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: old, alias: "我自己")
        await installServerWithUpdatedTzdata()
        let vm = try makeVM()
        vm.form.setHourKnown(true)  // 时辰未知 → 已知(相当于补时辰)
        vm.form.setShichenHour(14)

        await vm.submit()

        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "时辰已知与否变了:按首次排盘,不带偏移")
    }

    func testSubmitDiscardsTheNewChartWhenCollectingPurchasesFails() async throws {
        try seedCurrentChart()
        // 「A + 对方」的合盘快照在,但对方盘的存档 payload 损坏 → 收集受影响购买时抛错
        try TestCharts.archive("partner", in: chartStore)
        let partnerSnapshot = try XCTUnwrap(chartStore.get(contentHash: "partner"))
        partnerSnapshot.payload = Data("junk".utf8)
        context.insert(CompatibilitySnapshot(
            compatibilityHash: "pair", personAHash: old, personBHash: "partner",
            context: "general", qualitativeAssessment: Data(),
            syncedFortune: Data(), interpretation: "合盘解读"))
        context.insert(Entitlement(
            transactionId: "pair_tx", productId: "sku", contentHash: "pair",
            module: EntitlementModule.compatibility, userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now, isActive: true))
        try context.save()
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")

        await vm.submit()

        XCTAssertEqual(vm.phase, .failed(L10n.EditBirth.errorSubmit))
        XCTAssertNil(vm.confirmation)
        XCTAssertNil(try chartStore.get(contentHash: new), "没走到确认框:新排的盘不留下孤儿存档")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
    }

    func testSubmitCalculationFailureIsReportedAndLeavesCurrentChart() async throws {
        try seedCurrentChart()
        let vm = try makeVM()  // 替身没有排盘应答 → 显式抛错
        changeBirthDate(vm, to: "1991-07-01")

        await vm.submit()

        XCTAssertEqual(vm.phase, .failed(L10n.EditBirth.errorSubmit))
        XCTAssertNil(vm.confirmation)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
    }

    // MARK: - 确认 / 取消

    func testConfirmMovesPurchaseReplacesChartAndClearsJournal() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM()
        var replaced = 0
        vm.onReplaced = { replaced += 1 }
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()

        await vm.confirmReplacement()
        await waitForReport()

        XCTAssertEqual(try entitlementHashes()["deep_tx"], "to_bazi_deep_deep_tx", "本机权益改到新盘")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: new), "我自己", "关联改到新盘,别名沿用")
        XCTAssertNil(try linkStore.findAlias(snapshotHash: old))
        XCTAssertEqual(try interpretStore.count(contentHash: old), 0, "旧盘解读删除")
        XCTAssertNotNil(try chartStore.get(contentHash: old), "旧快照保留")
        XCTAssertNil(try BirthEditJournal.load(from: defaults), "收尾完成后删待完成记录")
        XCTAssertNil(vm.confirmation)
        XCTAssertEqual(replaced, 1)
        XCTAssertEqual(replacement.reported.map(\.oldHash), [old], "向云端上报替换")
    }

    func testJournalIsWrittenBeforeTheCommitRequestAndKeptOnFailure() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        await client.setCommitError(APIError.networkError(URLError(.notConnectedToInternet)))
        let defaults = self.defaults
        await client.setCommitProbe {
            guard let data = defaults.data(forKey: BirthEditJournal.defaultsKey) else { return false }
            return (try? JSONDecoder().decode(PendingBirthEdit.self, from: data)) != nil
        }
        let vm = try makeVM()
        var replaced = 0
        vm.onReplaced = { replaced += 1 }
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()

        await vm.confirmReplacement()

        let requests = await client.rebindRequests
        XCTAssertEqual(requests.map(\.dryRun), [true, false], "提交请求确实发出过")
        let probes = await client.commitProbeResults
        XCTAssertEqual(probes, [true], "改绑请求发出之前,待完成记录已经落盘")
        let pending = try XCTUnwrap(BirthEditJournal.load(from: defaults), "失败后记录保留:下次启动重放")
        XCTAssertEqual(pending.oldHash, old)
        XCTAssertEqual(pending.newHash, new)
        XCTAssertEqual(pending.newRequest.utcOffsetSeconds, 28800, "记录里的新盘请求带偏移")
        XCTAssertEqual(pending.newRequest.birthDatetime, "1991-07-01T14:30:00")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old, "本机权益没动")
        XCTAssertEqual(replaced, 0)
        XCTAssertNotNil(vm.confirmation, "留在确认框等重试")
        XCTAssertEqual(vm.confirmation?.phase, .failed(L10n.Rebind.errorNetwork))
    }

    func testJournalIsNotLeftBehindWhenNoCommitRequestWasSent() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        await client.setDryRunError(APIError.networkError(URLError(.notConnectedToInternet)))
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()  // 预检失败,留在确认框
        await vm.confirmReplacement()  // 只重新预检,不发提交

        let requests = await client.rebindRequests
        XCTAssertFalse(requests.contains { !$0.dryRun }, "没有发出提交请求")
        XCTAssertNil(try BirthEditJournal.load(from: defaults),
                     "没发过提交请求:不留待完成记录(留着下次启动会重放用户没确认完的修改)")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
    }

    func testCancelAfterPlainPreviewChangesNothingAndDiscardsNewChart() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        XCTAssertNotNil(try chartStore.get(contentHash: new))

        await vm.cancelConfirmation()

        XCTAssertNil(vm.confirmation)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
        XCTAssertNil(try linkStore.findAlias(snapshotHash: new))
        XCTAssertEqual(try interpretStore.count(contentHash: old), 1, "旧解读还在")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old)
        XCTAssertNil(try chartStore.get(contentHash: new), "取消 → 丢弃这次新排的盘")
        XCTAssertNil(try BirthEditJournal.load(from: defaults))
        XCTAssertTrue(replacement.reported.isEmpty)
    }

    func testCancelAfterFailedCommitChecksServerAndTreatsNothingWrittenAsCancel() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        await client.setCommitError(APIError.networkError(URLError(.timedOut)))
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        await vm.confirmReplacement()
        XCTAssertNotNil(try BirthEditJournal.load(from: defaults))

        await vm.cancelConfirmation()  // 核实:预检里没有 rebound → 服务端没写

        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old)
        XCTAssertNil(try BirthEditJournal.load(from: defaults))
        let dryRuns = await client.rebindRequests.filter(\.dryRun)
        XCTAssertEqual(dryRuns.count, 2, "取消时多预检一次来核实")
    }

    func testCancelAfterFailedCommitFinishesWhenServerActuallyWrote() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        await client.setCommitError(APIError.networkError(URLError(.timedOut)))
        let vm = try makeVM()
        var replaced = 0
        vm.onReplaced = { replaced += 1 }
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        await vm.confirmReplacement()
        await client.setRebindStatuses(["deep_tx": .rebound])

        await vm.cancelConfirmation()  // 核实:购买已经在目标上 → 按成功收尾
        await waitForReport()

        XCTAssertEqual(try entitlementHashes()["deep_tx"], "to_bazi_deep_deep_tx")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: new), "我自己")
        XCTAssertNil(try BirthEditJournal.load(from: defaults))
        XCTAssertEqual(replaced, 1)
    }

    func testConflictLeavesEverythingUntouchedAndClearsJournal() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        await client.setCommitError(APIError.backendError(
            code: "REBIND_CONFLICT", message: "整批未写入", requestId: nil))
        await client.setDryRunStatusSequence([["deep_tx": .movable], ["deep_tx": .notAvailable]])
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()

        await vm.confirmReplacement()

        let model = try XCTUnwrap(vm.confirmation)
        XCTAssertEqual(model.rows.map(\.status), [.notAvailable], "409 后重新预检,确认框刷新")
        XCTAssertEqual(model.phase, .ready)
        XCTAssertNil(try BirthEditJournal.load(from: defaults), "409 = 服务端整批没写,没有待完成的修改")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
    }

    // MARK: - 待完成记录

    func testJournalRoundTripsAndCorruptDataFailsLoud() throws {
        XCTAssertNil(try BirthEditJournal.load(from: defaults))
        var request = TestCharts.request()
        request.utcOffsetSeconds = 19_800
        let edit = PendingBirthEdit(oldHash: old, newHash: new, newRequest: request)
        try BirthEditJournal.save(edit, to: defaults)

        XCTAssertEqual(try BirthEditJournal.load(from: defaults), edit)

        defaults.set(Data("not json".utf8), forKey: BirthEditJournal.defaultsKey)
        XCTAssertThrowsError(try BirthEditJournal.load(from: defaults)) { error in
            guard case BirthEditJournal.JournalError.corrupted = error else {
                return XCTFail("损坏数据应显式报错,实际 \(error)")
            }
        }
    }

    func testRecoveryReplaysPendingEditEndToEnd() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        var request = TestCharts.request(birthDatetime: "1991-07-01T14:30:00")
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(oldHash: old, newHash: new, newRequest: request), to: UserDefaults.standard)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        await EditBirthRecovery.resumePending(environment: env)

        let events = await client.rebindEvents
        XCTAssertEqual(events, [
            .calculate(birthDatetime: "1991-07-01T14:30:00", utcOffsetSeconds: 28800),
            .rebind(dryRun: true, transactions: ["deep_tx"]),
            .rebind(dryRun: false, transactions: ["deep_tx"]),
        ], "重排(带记录里的偏移)→ 以同一目标重放改绑")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], "to_bazi_deep_deep_tx")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: new), "我自己")
        XCTAssertEqual(try interpretStore.count(contentHash: old), 0)
        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard))
    }

    func testRecoveryKeepsJournalWhenReplayFailsAndCountsAttempts() async throws {
        try seedCurrentChart()
        var request = TestCharts.request()
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(oldHash: old, newHash: new, newRequest: request), to: UserDefaults.standard)
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        await EditBirthRecovery.resumePending(environment: env)  // 排盘没有应答 → 抛错

        let pending = try XCTUnwrap(BirthEditJournal.load(from: UserDefaults.standard))
        XCTAssertEqual(pending.attempts, 1)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己", "重放失败:本机不动")
    }

    func testRecoveryDoesNotReplayTheSameJournalConcurrently() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        var request = TestCharts.request(birthDatetime: "1991-07-01T14:30:00")
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(oldHash: old, newHash: new, newRequest: request), to: UserDefaults.standard)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        // onAppear 重入:两次重放同时发起,只有一条真的跑
        let first = Task { await EditBirthRecovery.resumePending(environment: env) }
        let second = Task { await EditBirthRecovery.resumePending(environment: env) }
        _ = await first.value
        _ = await second.value

        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 3, "排盘 + 预检 + 提交各一次,没有第二遍")
        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard))
    }

    func testRecoveryRejectsARecalculatedChartThatIsNotTheRecordedOne() async throws {
        try seedCurrentChart()
        var request = TestCharts.request()
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(oldHash: old, newHash: new, newRequest: request), to: UserDefaults.standard)
        await client.setCalculateResponses([TestCharts.response(contentHash: "some_other_chart")])
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        await EditBirthRecovery.resumePending(environment: env)

        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
        XCTAssertNotNil(try BirthEditJournal.load(from: UserDefaults.standard))
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "hash 对不上:不重放改绑")
    }

    func testRecoveryGivesUpAfterMaxAttemptsAndDropsCorruptJournal() async throws {
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)
        try BirthEditJournal.save(
            PendingBirthEdit(
                oldHash: old, newHash: new, newRequest: TestCharts.request(),
                attempts: BirthEditJournal.maxAttempts),
            to: UserDefaults.standard)

        await EditBirthRecovery.resumePending(environment: env)

        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard), "连续失败到上限:放弃并清记录")

        UserDefaults.standard.set(Data("junk".utf8), forKey: BirthEditJournal.defaultsKey)
        await EditBirthRecovery.resumePending(environment: env)
        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard), "损坏的记录没法重放:清掉")
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    func testRecoveryTreatsACancelledUnverifiedEditAsCancelledWhenServerNeverWrote() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        var request = TestCharts.request(birthDatetime: "1991-07-01T14:30:00")
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(oldHash: old, newHash: new, newRequest: request, userCancelled: true),
            to: UserDefaults.standard)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])  // 预检 movable = 服务端没写
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        await EditBirthRecovery.resumePending(environment: env)

        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己", "用户点过取消:不换盘")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old)
        XCTAssertEqual(try interpretStore.count(contentHash: old), 1, "旧解读还在")
        XCTAssertNil(try chartStore.get(contentHash: new), "新盘丢弃")
        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard))
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 2, "排盘 + 预检,不提交")
    }

    func testRecoveryCompletesACancelledEditOnlyWhenServerActuallyWrote() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        var request = TestCharts.request(birthDatetime: "1991-07-01T14:30:00")
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(oldHash: old, newHash: new, newRequest: request, userCancelled: true),
            to: UserDefaults.standard)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        await client.setRebindStatuses(["deep_tx": .rebound])  // 上次的提交其实成功了
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        await EditBirthRecovery.resumePending(environment: env)

        XCTAssertEqual(try entitlementHashes()["deep_tx"], "to_bazi_deep_deep_tx", "购买已在目标上:补回本机")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: new), "我自己")
        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard))
        let events = await client.rebindEvents
        XCTAssertEqual(events.map { if case .rebind(let dryRun, _) = $0 { return dryRun ? "dry" : "commit" } else { return "calc" } },
                       ["calc", "dry", "commit"])
    }

    func testRecoveryDoesNothingWithoutJournal() async throws {
        try seedCurrentChart()
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)

        await EditBirthRecovery.resumePending(environment: env)

        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    // MARK: - 更正别人的盘(TASK-49.4)

    private func clearViewedRecords() {
        UserDefaults.standard.removeObject(forKey: ViewedChartPersistence.key)
        PurchasedChartNames.clear()
    }

    /// 正在看妈妈(无 link 的盘 + 本机记录);自己的盘是 `old`。
    private func seedViewedMom() throws {
        try seedCurrentChart()
        try TestCharts.archive(mom, in: chartStore)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
    }
    private let mom = "edit_mom_chart"
    private let momNew = "edit_mom_new_chart"

    private func makeViewedVM(alias: String) throws -> EditBirthViewModel {
        try EditBirthViewModel.make(
            snapshotHash: mom, apiClient: client, orchestrator: orchestrator,
            entitlementStore: entitlementStore, chartStore: chartStore, linkStore: linkStore,
            interpretStore: interpretStore, dailyStore: dailyStore,
            compatibilityStore: compatibilityStore, replacement: replacement, rebind: rebind,
            auth: SyncAuthStub(isLoggedIn: false), defaults: defaults,
            cityLookup: { _ in nil }, viewedAlias: alias)
    }

    func testCorrectingAnotherPerson_NeverCreatesALinkAndFollowsTheViewedRecord() async throws {
        try seedViewedMom()
        CompatibilityRosterPersistence.saveV2(
            personAHash: old, context: "general",
            roster: .init(entries: [.archived(snapshotHash: mom)], selectedEntryID: nil))
        var replacedNotices = 0
        let token = NotificationCenter.default.addObserver(
            forName: .primaryChartReplaced, object: nil, queue: nil
        ) { _ in replacedNotices += 1 }
        defer { NotificationCenter.default.removeObserver(token) }
        await client.setCalculateResponses([TestCharts.response(contentHash: momNew)])

        let vm = try makeViewedVM(alias: "妈妈")
        XCTAssertTrue(vm.isViewedOther)
        XCTAssertNil(vm.oldAlias, "别人的盘 oldAlias 必须是 nil——传了称呼就会给它建 link")
        XCTAssertEqual(vm.form.alias, "妈妈", "表单称呼用记录里的")
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        await vm.confirmReplacement()
        await waitForReport()

        // 没有新 link;自己的 link 不变;记录与称呼跟到新 hash
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: momNew), nil, "别人的盘不建 link")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己", "自己的 link 不变")
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: momNew, alias: "妈妈"))
        // 不上报、不发 primaryChartReplaced、不动合盘名单(那不是名单里的人)
        XCTAssertTrue(replacement.reported.isEmpty, "别人的盘从没上过云,不上报替换")
        XCTAssertEqual(replacedNotices, 0, "合盘会以为「我」换了——不发")
        XCTAssertEqual(CompatibilityRosterPersistence.loadV2()?.entries, [.archived(snapshotHash: mom)])
        XCTAssertNil(vm.confirmation)
    }

    func testCorrectingAnotherPerson_WithAPurchaseMovesItOnce() async throws {
        try seedViewedMom()
        try seedDeepPurchase(contentHash: mom)
        await client.setCalculateResponses([TestCharts.response(contentHash: momNew)])

        let vm = try makeViewedVM(alias: "妈妈")
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        await vm.confirmReplacement()

        // 别人的盘买过命书:同样按「转一次」走,权益到新 hash
        XCTAssertEqual(try entitlementHashes()["deep_tx"], "to_bazi_deep_deep_tx")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: momNew), nil)
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard)?.contentHash, momNew)
        XCTAssertNil(try BirthEditJournal.load(from: defaults))
    }

    func testRecoveryFinishesAnotherPersonsCorrectionAsTheirs() async throws {
        try seedViewedMom()
        try seedDeepPurchase(contentHash: mom)
        var request = TestCharts.request(birthDatetime: "1991-07-01T14:30:00")
        request.utcOffsetSeconds = 28800
        try BirthEditJournal.save(
            PendingBirthEdit(
                oldHash: mom, newHash: momNew, newRequest: request, isViewedOther: true),
            to: UserDefaults.standard)
        await client.setCalculateResponses([TestCharts.response(contentHash: momNew)])
        let env = AppEnvironment(modelContainer: container, apiClient: client, useMockClient: false)
        var replacedNotices = 0
        let token = NotificationCenter.default.addObserver(
            forName: .primaryChartReplaced, object: nil, queue: nil
        ) { _ in replacedNotices += 1 }
        defer { NotificationCenter.default.removeObserver(token) }

        await EditBirthRecovery.resumePending(environment: env)

        XCTAssertEqual(try entitlementHashes()["deep_tx"], "to_bazi_deep_deep_tx")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: momNew), nil, "重放同样不建 link")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己")
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: momNew, alias: "妈妈"), "重放收尾正在看的记录跟到新 hash")
        let events = await client.events
        XCTAssertTrue(events.isEmpty, "不上报云端替换: \(events)")
        // 重放收尾同样按「别人」走:不发 primaryChartReplaced(合盘会以为「我」换了)
        XCTAssertEqual(replacedNotices, 0)
        XCTAssertNil(try BirthEditJournal.load(from: UserDefaults.standard))
    }

    func testPendingEditWithoutTheNewFieldStillDecodes() throws {
        // 49.4 之前写下的记录没有 isViewedOther 键:自动合成的解码不认默认值(缺 key 直接
        // keyNotFound),字段必须是可选类型——写成 `Bool = false` 老记录就解不开了
        // (nil 的可选字段编码时本来就省 key;这里故意置 true 让 key 出现,再模拟老版本把它删掉)
        var json = try XCTUnwrap(
            JSONSerialization.jsonObject(with: JSONEncoder().encode(
                PendingBirthEdit(oldHash: old, newHash: new, newRequest: TestCharts.request(),
                                 isViewedOther: true)))
                as? [String: Any])
        XCTAssertNotNil(json.removeValue(forKey: "isViewedOther"), "编码带上了新字段")
        let data = try JSONSerialization.data(withJSONObject: json)
        // 老记录必须解得开,且 isViewedOther 为 nil——`EditBirthRecovery` 按 `== true` 判断,
        // nil 即按「自己」收尾。(字段若写成非可选 + 默认值,这一步 decode 直接 keyNotFound)
        let decoded = try JSONDecoder().decode(PendingBirthEdit.self, from: data)
        XCTAssertNil(decoded.isViewedOther)
        XCTAssertEqual(decoded.oldHash, old)
    }

    func testNotAMistake_CancelsWithoutCommittingAndKeepsEverythingForTheViewOtherForm() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        await client.setCalculateResponses([TestCharts.response(contentHash: new)])
        let vm = try makeVM()
        XCTAssertFalse(vm.isViewedOther)
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        XCTAssertNotNil(vm.confirmation, "有购买 → 先预检再确认")

        // 「不是填错」= 确认框那头按取消收尾(RebindConfirmSheet 的 onNotAMistake 闭包做的事)
        await vm.cancelConfirmation()

        let events = await client.rebindEvents
        XCTAssertFalse(events.contains { if case .rebind(false, _) = $0 { return true }; return false },
                       "没有发出提交请求")
        XCTAssertEqual(try entitlementHashes()["deep_tx"], old, "权益不动")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己", "自己的盘不动")
        XCTAssertNil(try chartStore.get(contentHash: new), "刚排的盘丢掉")
        XCTAssertNil(try BirthEditJournal.load(from: defaults))

        // 表单带过去(49.3 的预填),称呼留空
        let form = DeepAnalysisViewModel(orchestrator: orchestrator, entitlementStore: entitlementStore)
        ViewOtherChartViewModel.prefill(from: vm.form, into: form)
        _ = ViewOtherChartViewModel(form: form, orchestrator: orchestrator, linkStore: linkStore)
        XCTAssertEqual(form.alias, "", "称呼留空")
        XCTAssertEqual(form.birthDate, vm.form.birthDate, "刚填错的出生信息带过去")
    }

    /// 宿主开始关弹层(`beginClosing`:「不是填错」/ 换盘完成后等确认框收起的 450 毫秒窗口)
    /// 期间表单冻结:`submit()` 不再排盘、不发请求。
    func testBeginClosing_FreezesTheFormSoNothingIsSubmittedDuringTheDismissWindow() async throws {
        try seedCurrentChart()
        try seedDeepPurchase(contentHash: old)
        let vm = try makeVM()
        changeBirthDate(vm, to: "1991-07-01")
        vm.beginClosing()
        XCTAssertTrue(vm.isClosing)

        await vm.submit()

        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty, "收起窗口里不排盘、不发任何请求: \(events)")
        XCTAssertNil(vm.confirmation)
        XCTAssertNil(try chartStore.get(contentHash: new), "没有排出新盘")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己", "自己的盘不动")
    }

    /// 别人的盘带着老安装的存量 link(09-05 前名册入口建的「妈妈」)时同样不能给它续 link:
    /// `make(viewedAlias:)` 强制 `oldAlias` 为 nil,收尾走 alias nil。上面的用例里妈妈的盘
    /// 本就没有 link,`findAlias` 返 nil 是天然的,锁不住这道强制。
    func testCorrectingAnotherPerson_OldAliasStaysNilEvenWithALegacyLink() async throws {
        try seedViewedMom()
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: mom, alias: "妈妈")
        await client.setCalculateResponses([TestCharts.response(contentHash: momNew)])

        let vm = try makeViewedVM(alias: "妈妈")
        XCTAssertNil(vm.oldAlias, "哪怕这张盘有 link,更正别人也不拿它续 link")
        changeBirthDate(vm, to: "1991-07-01")
        await vm.submit()
        await vm.confirmReplacement()

        XCTAssertNil(try linkStore.findAlias(snapshotHash: momNew), "新盘不建 link")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: mom), "妈妈", "存量 link 原样留着(清它不是本任务的事)")
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: old), "我自己", "自己的 link 不变")
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard)?.contentHash, momNew,
            "正在看的记录仍跟到新 hash")
    }
}
