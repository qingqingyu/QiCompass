import SwiftData
import XCTest
@testable import QiCompass

/// 修改合盘名单里的对方时的购买转移(TASK-32.8;`PartnerEditRebindCoordinator`)。
@MainActor
final class PartnerEditRebindTests: XCTestCase {

    private var container: ModelContainer!
    private var context: ModelContext!
    private var client: SyncRecordingAPIClient!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var compatibilityStore: CompatibilitySnapshotStore!
    private var vm: CompatibilityViewModel!
    private var coordinator: PartnerEditRebindCoordinator!

    private let selfHash = "partner_edit_self"
    private let oldB = "partner_edit_old_b"
    private let newB = "partner_edit_new_b"
    private let pairHash = "partner_edit_pair"

    private var oldPartner: RosterEntry {
        .temp(
            input: PersonBInput(
                birthDatetime: "1988-05-15T08:00:00", timezone: "Asia/Shanghai",
                gender: "female", longitude: 121.47),
            alias: "阿May", resolvedHash: oldB, place: .custom(longitude: 121.47, timezone: "Asia/Shanghai"))
    }

    private var newPartner: RosterEntry {
        .temp(
            input: PersonBInput(
                birthDatetime: "1988-06-15T08:00:00", timezone: "Asia/Shanghai",
                gender: "female", longitude: 121.47),
            alias: "阿May", resolvedHash: nil, place: .custom(longitude: 121.47, timezone: "Asia/Shanghai"))
    }

    override func setUpWithError() throws {
        try super.setUpWithError()
        CompatibilityRosterPersistence.clear()
        container = try ModelContainerFactory.makeInMemory()
        context = container.mainContext
        client = SyncRecordingAPIClient()
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        compatibilityStore = CompatibilitySnapshotStore(context: context)
        let interpretStore = InterpretationCacheStore(context: context)
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: client), cacheStore: interpretStore)
        let orchestrator = CompatibilityOrchestrator(
            apiClient: client, compatibilityStore: compatibilityStore, chartStore: chartStore,
            interpretStore: interpretStore, counter: DailyReadCounter.makeIsolatedForTesting(),
            interpretationReader: reader)
        vm = CompatibilityViewModel(
            orchestrator: orchestrator, chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            entitlementStore: EntitlementStore(modelContext: context), modelContext: context)
        try TestCharts.archive(selfHash, in: chartStore)
        let selfSnapshot = try XCTUnwrap(chartStore.get(contentHash: selfHash))
        vm.archivedCharts = [ArchivedChart(
            snapshotHash: selfHash, alias: "我自己", birthDate: selfSnapshot.birthSolarTime,
            gender: "male", dayMaster: "甲", snapshot: selfSnapshot)]
        vm.state = .configuring
        // 与真实流程一致:updateTempEntry 已把名单换成新条目(输入变了 → resolvedHash 为 nil)
        vm.roster = [newPartner]
        vm.selectedEntryIds = [newPartner.id]
        coordinator = PartnerEditRebindCoordinator(
            vm: vm, apiClient: client, chartStore: chartStore, linkStore: linkStore,
            interpretStore: interpretStore, dailyStore: DailyFortuneSnapshotStore(context: context),
            compatibilityStore: compatibilityStore,
            rebind: EntitlementRebindService(
                apiClient: client, chartStore: chartStore,
                compatibilityStore: compatibilityStore, modelContext: context))
    }

    override func tearDownWithError() throws {
        CompatibilityRosterPersistence.clear()
        coordinator = nil
        vm = nil
        client = nil
        container = nil
        try super.tearDown()
    }

    // MARK: - 夹具

    private func seedPair(_ compatHash: String = "partner_edit_pair") throws {
        context.insert(CompatibilitySnapshot(
            compatibilityHash: compatHash, personAHash: selfHash, personBHash: oldB,
            context: "general", qualitativeAssessment: Data(),
            syncedFortune: Data(), interpretation: "合盘解读"))
        try context.save()
    }

    private func seedPairPurchase(_ transactionId: String = "pair_tx", pairHash: String = "partner_edit_pair") throws {
        context.insert(Entitlement(
            transactionId: transactionId, productId: "sku", contentHash: pairHash,
            module: EntitlementModule.compatibility, userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now, isActive: true))
        try context.save()
    }

    private func pairHashes() throws -> [String: String] {
        let rows = try context.fetch(FetchDescriptor<Entitlement>())
        return Dictionary(rows.map { ($0.transactionId, $0.contentHash) }, uniquingKeysWith: { a, _ in a })
    }

    /// 回调计数(引用类型:闭包里改,测试里读)。
    private final class CallbackCounts {
        var committed = 0
        var cancelled = 0
        var failed: [String] = []
        var lastCommitted: (old: RosterEntry, new: RosterEntry)?
    }

    private func wireCallbacks() -> CallbackCounts {
        let counts = CallbackCounts()
        coordinator.onCommitted = { old, new in
            counts.committed += 1
            counts.lastCommitted = (old, new)
        }
        coordinator.onCancelled = { counts.cancelled += 1 }
        coordinator.onFailure = { counts.failed.append($0) }
        return counts
    }

    // MARK: - prepare:什么时候需要确认框

    func testPrepareIsSkippedWhenOldPartnerHasNoResolvedChart() async throws {
        var fresh = oldPartner
        if case .temp(let input, let alias, _, let place) = fresh {
            fresh = .temp(input: input, alias: alias, resolvedHash: nil, place: place)
        }
        vm.roster = [fresh]

        _ = try await coordinator.prepare(old: fresh, new: newPartner)

        XCTAssertNil(coordinator.confirmation)
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    func testPrepareIsSkippedWhenTheOldPairHasNoPurchase() async throws {
        try seedPair()

        let pending = try await coordinator.prepare(old: oldPartner, new: newPartner)

        XCTAssertFalse(pending, "没有合盘购买:与改动前行为相同(下次合盘直接重算)")
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty, "不为「看看要不要转」先排一张 B 盘")
    }

    func testPrepareIsSkippedWhenOnlyTheAliasChanged() async throws {
        try seedPair()
        try seedPairPurchase()
        let renamed = RosterEntry.temp(
            input: oldPartner.tempInput!, alias: "小May", resolvedHash: nil,
            place: .custom(longitude: 121.47, timezone: "Asia/Shanghai"))

        let pending = try await coordinator.prepare(old: oldPartner, new: renamed)

        XCTAssertFalse(pending)
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    func testPrepareCalculatesNewPartnerChartAndShowsPrecheck() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])

        let pending = try await coordinator.prepare(old: oldPartner, new: newPartner)

        XCTAssertTrue(pending)
        let model = try XCTUnwrap(coordinator.confirmation)
        XCTAssertEqual(model.rows.map(\.status), [.movable])
        XCTAssertEqual(model.rows.first?.purchase.module, EntitlementModule.compatibility)
        let events = await client.rebindEvents
        XCTAssertEqual(events, [
            .calculate(birthDatetime: "1988-06-15T08:00:00", utcOffsetSeconds: nil),
            .rebind(dryRun: true, transactions: ["pair_tx"]),
        ])
        let item = await client.rebindRequests.first?.items.first
        XCTAssertEqual(item?.birth.utcOffsetSeconds, 28800, "A 盘请求取自存档(带偏移)")
        XCTAssertEqual(item?.birthB?.utcOffsetSeconds, 28800, "新 B 盘请求带排盘响应的偏移")
        XCTAssertEqual(item?.birthB?.birthDatetime, "1988-06-15T08:00:00")
        XCTAssertEqual(item?.compatContext, "general")
        // 新 B 盘按未关联快照存档;名单在用户确认之前不动
        XCTAssertNotNil(try chartStore.get(contentHash: newB))
        XCTAssertNil(try linkStore.findAlias(snapshotHash: newB), "临时人不建 link")
        XCTAssertEqual(vm.roster.map(\.id), [newPartner.id], "条目仍是 updateTempEntry 的结果")
        XCTAssertNil(vm.roster.first?.resolvedContentHash, "确认之前不回填")
    }

    func testPrepareIsSkippedWhenNewPartnerChartHasUnknownHour() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB, hourKnown: false)])

        let pending = try await coordinator.prepare(old: oldPartner, new: newPartner)

        XCTAssertFalse(pending, "时辰未知的新对方合不了盘,没有可转的目标")
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只排了 B 盘,不预检")
        XCTAssertNil(try chartStore.get(contentHash: newB), "没走到确认框:刚排的 B 盘不留下孤儿存档")
    }

    // MARK: - 确认 / 取消

    func testConfirmMovesPurchaseDeletesOldPairAndBackfillsRoster() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])
        let counts = wireCallbacks()
        _ = try await coordinator.prepare(old: oldPartner, new: newPartner)

        await coordinator.confirm()

        XCTAssertEqual(try pairHashes()["pair_tx"], "to_compatibility_pair_tx", "本机权益改到新对子")
        XCTAssertNil(try compatibilityStore.get(compatibilityHash: pairHash), "旧对子的合盘快照删除")
        XCTAssertEqual(vm.roster.first?.id, newPartner.id)
        XCTAssertEqual(vm.roster.first?.resolvedContentHash, newB, "名单条目回填新 B 盘 hash")
        XCTAssertEqual(vm.selectedEntryIds, [newPartner.id], "勾选不动")
        XCTAssertNil(coordinator.confirmation)
        XCTAssertEqual(counts.committed, 1)
        XCTAssertEqual(counts.lastCommitted?.old.id, oldPartner.id)
        XCTAssertEqual(counts.lastCommitted?.new.resolvedContentHash, newB)
    }

    func testCancelRestoresTheRosterAndDiscardsTheNewPartnerChart() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])
        let counts = wireCallbacks()
        _ = try await coordinator.prepare(old: oldPartner, new: newPartner)

        await coordinator.cancel()

        XCTAssertEqual(vm.roster, [oldPartner], "名单还原成修改前的样子")
        XCTAssertEqual(vm.selectedEntryIds, [oldPartner.id], "勾选 id 一并换回")
        XCTAssertEqual(vm.roster.first?.resolvedContentHash, oldB)
        XCTAssertNil(try chartStore.get(contentHash: newB), "丢弃新排的 B 盘")
        XCTAssertEqual(try pairHashes()["pair_tx"], pairHash, "购买没动")
        XCTAssertNotNil(try compatibilityStore.get(compatibilityHash: pairHash), "旧对子快照还在")
        XCTAssertNil(coordinator.confirmation)
        XCTAssertEqual(counts.cancelled, 1)
        XCTAssertEqual(counts.committed, 0)
    }

    func testCommitFailureLeavesLocalStateUntouchedAndStaysOnConfirm() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])
        await client.setCommitError(APIError.networkError(URLError(.notConnectedToInternet)))
        let counts = wireCallbacks()
        _ = try await coordinator.prepare(old: oldPartner, new: newPartner)

        await coordinator.confirm()

        XCTAssertEqual(try pairHashes()["pair_tx"], pairHash)
        XCTAssertNotNil(try compatibilityStore.get(compatibilityHash: pairHash))
        XCTAssertNil(vm.roster.first?.resolvedContentHash)
        XCTAssertEqual(coordinator.confirmation?.phase, .failed(L10n.Rebind.errorNetwork))
        XCTAssertEqual(counts.committed, 0)

        // 重试(服务端对同一目标幂等)
        await client.setCommitError(nil)
        await coordinator.confirm()
        XCTAssertEqual(try pairHashes()["pair_tx"], "to_compatibility_pair_tx")
        XCTAssertEqual(counts.committed, 1)
    }

    func testConflictRefreshesTheConfirmSheetWithoutLocalChanges() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])
        await client.setCommitError(APIError.backendError(
            code: "REBIND_CONFLICT", message: "整批未写入", requestId: nil))
        await client.setDryRunStatusSequence([["pair_tx": .movable], ["pair_tx": .alreadyRebound]])
        let counts = wireCallbacks()
        _ = try await coordinator.prepare(old: oldPartner, new: newPartner)

        await coordinator.confirm()

        XCTAssertEqual(coordinator.confirmation?.rows.map(\.status), [.alreadyRebound])
        XCTAssertEqual(try pairHashes()["pair_tx"], pairHash)
        XCTAssertEqual(counts.committed, 0)
    }

    func testCancelAfterFailedCommitChecksServerBeforeRestoring() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])
        await client.setCommitError(APIError.networkError(URLError(.timedOut)))
        let counts = wireCallbacks()
        _ = try await coordinator.prepare(old: oldPartner, new: newPartner)
        await coordinator.confirm()
        await client.setRebindStatuses(["pair_tx": .rebound])  // 上次其实成功了

        await coordinator.cancel()

        XCTAssertEqual(try pairHashes()["pair_tx"], "to_compatibility_pair_tx", "服务端已写:按成功收尾")
        XCTAssertEqual(vm.roster.first?.resolvedContentHash, newB)
        XCTAssertEqual(counts.committed, 1)
        XCTAssertEqual(counts.cancelled, 0)
    }

    // MARK: - Abort(确认框之前出错)

    func testAbortRestoresTheRosterAfterAPrepareFailure() async throws {
        try seedPair()
        try seedPairPurchase()
        let counts = wireCallbacks()

        do {
            _ = try await coordinator.prepare(old: oldPartner, new: newPartner)  // 排盘没有应答
            XCTFail("排新 B 盘失败应抛错")
        } catch {
            coordinator.abort(old: oldPartner, new: newPartner)
        }

        XCTAssertEqual(vm.roster, [oldPartner])
        XCTAssertEqual(vm.selectedEntryIds, [oldPartner.id])
        XCTAssertNil(coordinator.confirmation)
        XCTAssertTrue(counts.failed.isEmpty)
    }

    func testAbortDiscardsTheNewPartnerChartWhenCollectingFailsAfterArchiving() async throws {
        try seedPair()
        try seedPairPurchase()
        await client.setCalculateResponses([TestCharts.response(contentHash: newB)])
        // B 盘已排好存档之后才出错:A 盘存档的 payload 损坏,重建不出 A 盘请求
        let selfSnapshot = try XCTUnwrap(chartStore.get(contentHash: selfHash))
        selfSnapshot.payload = Data("junk".utf8)
        try context.save()

        do {
            _ = try await coordinator.prepare(old: oldPartner, new: newPartner)
            XCTFail("A 盘出生信息读不出应抛错")
        } catch {
            coordinator.abort(old: oldPartner, new: newPartner)
        }

        XCTAssertEqual(vm.roster, [oldPartner])
        XCTAssertNil(try chartStore.get(contentHash: newB), "排好但没走到确认框的 B 盘随 abort 丢弃")
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只排了 B 盘,没走到预检")
    }

    // MARK: - 日期、时间、时区都没改时沿用旧 B 盘存档里的偏移(TASK-33.2)

    /// 旧对方的盘:1988-05-15 08:00 上海,存档偏移 +8。
    private static let oldPartnerBirth = "1988-05-15T08:00:00"

    private func partnerInput(
        birthDatetime: String = PartnerEditRebindTests.oldPartnerBirth,
        timezone: String = "Asia/Shanghai",
        placeName: String = "上海"
    ) -> PersonBInput {
        PersonBInput(
            birthDatetime: birthDatetime, timezone: timezone, gender: "female",
            longitude: 121.47, latitude: 31.2, placeName: placeName)
    }

    private func entry(_ input: PersonBInput, resolvedHash: String?) -> RosterEntry {
        .temp(input: input, alias: "阿May", resolvedHash: resolvedHash,
              place: .custom(longitude: 121.47, timezone: input.timezone))
    }

    /// 旧 B 盘存档(偏移 28800)+ 旧对子 + 对子上的合盘购买。
    private func seedOldPartnerChart() throws {
        try TestCharts.archive(oldB, in: chartStore, request: BaziCalculateRequest(
            birthDatetime: Self.oldPartnerBirth, timezone: "Asia/Shanghai", gender: "female",
            longitude: 121.47, latitude: 31.2, placeName: "上海", geonameId: nil,
            ziHourRule: "zi_next_day"))
        try seedPair()
        try seedPairPurchase()
    }

    /// 存档偏移 +8;模拟服务端 tzdata 更新后同一时刻给 +9。
    private func installServerWithUpdatedTzdata() async {
        let oldB = self.oldB, newB = self.newB
        await client.setCalculateRouter { request in
            TestCharts.response(
                contentHash: request.utcOffsetSeconds == 28800 ? oldB : newB,
                utcOffsetSeconds: request.utcOffsetSeconds ?? 32400)
        }
    }

    private func prepareRenamedPartner(
        _ input: PersonBInput = PartnerEditRebindTests.renamedInput
    ) async throws -> Bool {
        let previous = entry(partnerInput(placeName: "上海"), resolvedHash: oldB)
        let updated = entry(input, resolvedHash: nil)
        vm.roster = [updated]
        return try await coordinator.prepare(old: previous, new: updated)
    }

    /// 只改地名(坐标、时间、时区不变)的新对方。
    private static let renamedInput = PersonBInput(
        birthDatetime: PartnerEditRebindTests.oldPartnerBirth, timezone: "Asia/Shanghai",
        gender: "female", longitude: 121.47, latitude: 31.2, placeName: "Shanghai")

    func testUnchangedPartnerBirthCarriesTheArchivedOffsetSoThePairStaysTheSame() async throws {
        try seedOldPartnerChart()
        await installServerWithUpdatedTzdata()

        let pending = try await prepareRenamedPartner()

        XCTAssertFalse(pending, "还是原来那位:不弹确认框")
        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [28800], "沿用旧 B 盘存档里的偏移,不用服务端现在的 +9")
        XCTAssertNil(coordinator.confirmation, "还是原来那位:不弹确认框")
        XCTAssertEqual(try pairHashes()["pair_tx"], pairHash, "唯一一次改绑没被用掉")
        XCTAssertNotNil(try compatibilityStore.get(compatibilityHash: pairHash), "旧对子还在")
    }

    func testChangedPartnerTimeDoesNotCarryTheArchivedOffset() async throws {
        try seedOldPartnerChart()
        await installServerWithUpdatedTzdata()

        _ = try await prepareRenamedPartner(
            partnerInput(birthDatetime: "1988-05-15T09:00:00", placeName: "Shanghai"))

        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "改了时间:按首次排盘,不带偏移")
    }

    func testChangedPartnerTimezoneDoesNotCarryTheArchivedOffset() async throws {
        try seedOldPartnerChart()
        await installServerWithUpdatedTzdata()

        _ = try await prepareRenamedPartner(
            partnerInput(timezone: "Asia/Tokyo", placeName: "Shanghai"))

        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "改了时区:按首次排盘,不带偏移")
    }

    func testMissingOldPartnerArchiveFallsBackToFirstTimeCalculation() async throws {
        try seedOldPartnerChart()
        await installServerWithUpdatedTzdata()
        // 旧 B 盘的存档没了(只剩名单上的 hash):存档偏移取不到
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: oldB))
        context.delete(snapshot)
        try context.save()

        _ = try await prepareRenamedPartner()

        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "存档偏移取不到:退回不带偏移(记 warning)")
    }

    func testCorruptOldPartnerArchiveFallsBackToFirstTimeCalculation() async throws {
        try seedOldPartnerChart()
        await installServerWithUpdatedTzdata()
        // 旧 B 盘的存档还在,但 payload 解码失败:同样退回不带偏移,不让修改对方整个失败
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: oldB))
        snapshot.payload = Data("not json".utf8)
        try context.save()

        let pending = try await prepareRenamedPartner()

        XCTAssertTrue(pending, "偏移取不到 → 服务端算出另一张盘:照常进确认框,不抛错")
        let offsets = await client.calculateOffsets
        XCTAssertEqual(offsets, [nil], "存档读不出来:退回不带偏移")
        await coordinator.cancel()
    }

    // MARK: - VM 名单原语

    func testApplyResolvedHashReplacesInPlaceAndPersists() throws {
        vm.roster = [newPartner]

        try vm.applyResolvedHash(entryID: newPartner.id, resolvedHash: newB)

        XCTAssertEqual(vm.roster.first?.id, newPartner.id, "id 不变")
        XCTAssertEqual(vm.roster.first?.resolvedContentHash, newB)
        XCTAssertEqual(CompatibilityRosterPersistence.loadV2()?.entries, [
            .temp(input: newPartner.tempInput!, alias: "阿May", resolvedHash: newB,
                  place: .custom(longitude: 121.47, timezone: "Asia/Shanghai")),
        ])
    }

    func testRosterPrimitivesThrowWhenTheEntryIsGone() {
        vm.roster = []
        XCTAssertThrowsError(try vm.applyResolvedHash(entryID: "ghost", resolvedHash: newB)) { error in
            guard case CompatibilityViewModelError.rosterEntryNotFound(let entryID) = error else {
                return XCTFail("实际 \(error)")
            }
            XCTAssertEqual(entryID, "ghost")
        }
        XCTAssertThrowsError(try vm.restoreRosterEntry(oldPartner, replacing: "ghost")) { error in
            guard case CompatibilityViewModelError.rosterEntryNotFound = error else {
                return XCTFail("实际 \(error)")
            }
        }
    }
}
