import SwiftData
import XCTest
@testable import QiCompass

/// 购买改绑(TASK-32.8):收集受影响的购买 / 预检 / 提交 / 本机落地(`EntitlementRebindService`),
/// 以及「预检 → 确认 → 提交」的流程状态(`RebindConfirmationModel`)。
@MainActor
final class EntitlementRebindTests: XCTestCase {

    private var container: ModelContainer!
    private var context: ModelContext!
    private var chartStore: ChartSnapshotStore!
    private var compatibilityStore: CompatibilitySnapshotStore!
    private var client: SyncRecordingAPIClient!
    private var service: EntitlementRebindService!

    private let old = String(repeating: "a", count: 64)
    private let new = String(repeating: "b", count: 64)
    private let partner = String(repeating: "c", count: 64)

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        context = container.mainContext
        chartStore = ChartSnapshotStore(context: context)
        compatibilityStore = CompatibilitySnapshotStore(context: context)
        client = SyncRecordingAPIClient()
        service = EntitlementRebindService(
            apiClient: client, chartStore: chartStore,
            compatibilityStore: compatibilityStore, modelContext: context)
    }

    override func tearDownWithError() throws {
        service = nil
        client = nil
        compatibilityStore = nil
        chartStore = nil
        container = nil
        try super.tearDown()
    }

    // MARK: - 夹具

    private func seedEntitlement(
        _ transactionId: String, module: String, contentHash: String,
        isActive: Bool = true, daysAgo: Double = 0
    ) throws {
        context.insert(Entitlement(
            transactionId: transactionId, productId: "sku", contentHash: contentHash,
            module: module, userLocalId: UserIdentity.userLocalId,
            purchasedAt: Date.now.addingTimeInterval(-daysAgo * 86_400),
            originalPurchaseDate: .now, isActive: isActive))
        try context.save()
    }

    private func seedPair(aHash: String, bHash: String, compatHash: String) throws {
        context.insert(CompatibilitySnapshot(
            compatibilityHash: compatHash, personAHash: aHash, personBHash: bHash,
            context: "general", qualitativeAssessment: Data(),
            syncedFortune: Data(), interpretation: "合盘解读"))
        try context.save()
    }

    /// 新盘请求(带服务端回的偏移,是改绑的目标)。
    private var newRequest: BaziCalculateRequest {
        var request = TestCharts.request(birthDatetime: "1991-07-01T08:00:00")
        request.utcOffsetSeconds = 28800
        return request
    }

    // MARK: 收集:用户自己换盘

    func testCollectDeepTakesLatestActivePurchaseOnOldChartOnly() throws {
        try seedEntitlement("older", module: "bazi_deep", contentHash: old, daysAgo: 10)
        try seedEntitlement("newest", module: "bazi_deep", contentHash: old, daysAgo: 1)
        try seedEntitlement("inactive", module: "bazi_deep", contentHash: old, isActive: false)
        try seedEntitlement("other_chart", module: "bazi_deep", contentHash: new)

        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)

        XCTAssertEqual(purchases.map(\.id), ["newest"], "每个 module 只取旧盘上最近一笔有效购买")
        let item = try XCTUnwrap(purchases[0].item)
        XCTAssertEqual(item.module, EntitlementModule.baziDeep)
        XCTAssertEqual(item.birth, newRequest, "目标 = 新盘请求(带偏移)")
        XCTAssertNil(item.birthB)
        XCTAssertNil(item.compatContext)
        XCTAssertTrue(purchases[0].transferable)
    }

    func testActivePurchasesListsDeepAndPairPurchasesOnAChart() throws {
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        try seedEntitlement("inactive", module: "bazi_deep", contentHash: old, isActive: false)
        try seedPair(aHash: old, bHash: partner, compatHash: "pair_1")
        try seedPair(aHash: old, bHash: "other", compatHash: "pair_2")  // 对子上没有购买
        try seedEntitlement("pair_tx", module: "compatibility", contentHash: "pair_1")
        try seedPair(aHash: new, bHash: partner, compatHash: "pair_other_a")  // A 不是这张盘
        try seedEntitlement("other_tx", module: "compatibility", contentHash: "pair_other_a")

        let purchases = try service.activePurchases(onChart: old)

        XCTAssertEqual(purchases.count, 2, "盘本身的深度解析购买 + 以这张盘为己方、且有有效合盘购买的合盘对子;别的盘的不算")
        guard case .deep(let deep) = purchases[0] else { return XCTFail("第一笔应是盘本身的深度解析购买") }
        guard case .pair(let pair, let snapshot) = purchases[1] else { return XCTFail("第二笔应是合盘对子上的购买") }
        XCTAssertEqual(deep.transactionId, "deep_tx")
        XCTAssertEqual(pair.transactionId, "pair_tx")
        XCTAssertEqual(snapshot.compatibilityHash, "pair_1")
        XCTAssertTrue(try service.activePurchases(onChart: "no_such_chart").isEmpty)
    }

    func testCollectWithoutPurchasesIsEmpty() throws {
        try seedEntitlement("compat_only", module: "compatibility", contentHash: old)
        XCTAssertTrue(try service.affectedByChartChange(oldHash: old, newRequest: newRequest).isEmpty)
    }

    func testCollectCompatibilityUsesPairPurchasesAndArchivedPartnerBirth() throws {
        try TestCharts.archive(partner, in: chartStore, utcOffsetSeconds: 32_400)
        try seedPair(aHash: old, bHash: partner, compatHash: "pair_1")
        try seedPair(aHash: old, bHash: "not_archived", compatHash: "pair_2")
        try seedEntitlement("pair_tx", module: "compatibility", contentHash: "pair_1")
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)

        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)

        XCTAssertEqual(purchases.count, 2, "pair_2 上没有购买,不进列表")
        let pair = try XCTUnwrap(purchases.first { $0.module == EntitlementModule.compatibility })
        let item = try XCTUnwrap(pair.item)
        XCTAssertEqual(item.birth, newRequest)
        let archivedPartner = try chartStore.birthRequest(contentHash: partner)
        XCTAssertEqual(item.birthB, archivedPartner, "B 盘请求取自本机存档(带那张盘的偏移)")
        XCTAssertEqual(item.birthB?.utcOffsetSeconds, 32_400)
        XCTAssertEqual(item.compatContext, "general")
        XCTAssertEqual(pair.currentHash, "pair_1")
    }

    func testPartnerSnapshotMissingIsUntransferableAndStaysOutOfRequest() async throws {
        try seedPair(aHash: old, bHash: "gone", compatHash: "pair_gone")
        try seedEntitlement("tx", module: "compatibility", contentHash: "pair_gone")

        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)
        let results = try await service.dryRun(purchases)

        XCTAssertEqual(purchases.map(\.reason), [.partnerBirthInfoMissing])
        XCTAssertNil(purchases[0].item)
        XCTAssertFalse(purchases[0].transferable)
        XCTAssertTrue(results.isEmpty, "不能发的项不进请求")
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty, "没有可发的项 → 不发请求")
    }

    func testNewChartHourUnknownMakesEveryPurchaseUntransferable() throws {
        try TestCharts.archive(partner, in: chartStore)
        try seedPair(aHash: old, bHash: partner, compatHash: "pair_1")
        try seedEntitlement("pair_tx", module: "compatibility", contentHash: "pair_1")
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        var unknown = TestCharts.request()
        unknown.hourKnown = false

        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: unknown)

        XCTAssertEqual(Set(purchases.map(\.reason)), [.newChartHourUnknown])
        XCTAssertTrue(purchases.allSatisfy { $0.item == nil && !$0.transferable })
    }

    // MARK: 收集:修改对方

    func testCollectPartnerChangeUsesSelfBirthRequestAndNewPartnerRequest() throws {
        try TestCharts.archive(old, in: chartStore)
        try seedPair(aHash: old, bHash: partner, compatHash: "pair_1")
        try seedPair(aHash: old, bHash: "someone_else", compatHash: "pair_other")
        try seedEntitlement("tx", module: "compatibility", contentHash: "pair_1")
        try seedEntitlement("tx_other", module: "compatibility", contentHash: "pair_other")

        let purchases = try service.affectedByPartnerChange(
            aHash: old, oldBHash: partner, newBRequest: newRequest)

        XCTAssertEqual(purchases.map(\.id), ["tx"], "只收「A + 旧对方」的对子")
        let item = try XCTUnwrap(purchases[0].item)
        let archivedSelf = try chartStore.birthRequest(contentHash: old)
        XCTAssertEqual(item.birth, archivedSelf, "A 盘请求取自存档")
        XCTAssertEqual(item.birth.utcOffsetSeconds, 28800)
        XCTAssertEqual(item.birthB, newRequest)
    }

    func testCollectPartnerChangeFlagsHourUnknownPartnerAndMissingSelfBirth() throws {
        // 自己的存档缺出生信息 → 不能发
        try seedPair(aHash: old, bHash: partner, compatHash: "pair_1")
        try seedEntitlement("tx", module: "compatibility", contentHash: "pair_1")
        let missing = try service.affectedByPartnerChange(
            aHash: old, oldBHash: partner, newBRequest: newRequest)
        XCTAssertEqual(missing.map(\.reason), [.selfBirthInfoMissing])

        // 新对方时辰未知 → 不能发
        try TestCharts.archive(old, in: chartStore)
        var unknownPartner = TestCharts.request()
        unknownPartner.hourKnown = false
        let unknown = try service.affectedByPartnerChange(
            aHash: old, oldBHash: partner, newBRequest: unknownPartner)
        XCTAssertEqual(unknown.map(\.reason), [.partnerHourUnknown])

        // 自己的盘时辰未知(界面上命主无时辰则名单整列置灰,实际到不了):归因写「自己」,
        // 不与「用户自己换盘、新盘时辰未知」混用同一个原因
        try TestCharts.archive("self_unknown_hour", in: chartStore, request: TestCharts.hourUnknownRequest())
        try seedPair(aHash: "self_unknown_hour", bHash: partner, compatHash: "pair_su")
        try seedEntitlement("tx_su", module: "compatibility", contentHash: "pair_su")
        let selfUnknown = try service.affectedByPartnerChange(
            aHash: "self_unknown_hour", oldBHash: partner, newBRequest: newRequest)
        XCTAssertEqual(selfUnknown.map(\.reason), [.selfHourUnknown])
    }

    // MARK: 预检 / 提交

    func testDryRunAndCommitSendOnlyTransferableItemsWithInstallID() async throws {
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        try seedPair(aHash: old, bHash: "gone", compatHash: "pair_gone")
        try seedEntitlement("pair_tx", module: "compatibility", contentHash: "pair_gone")
        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)

        let dry = try await service.dryRun(purchases)
        let committed = try await service.commit(purchases)

        XCTAssertEqual(dry.map(\.transactionId), ["deep_tx"])
        XCTAssertEqual(committed.map(\.status), [.rebound])
        let requests = await client.rebindRequests
        XCTAssertEqual(requests.map(\.dryRun), [true, false])
        XCTAssertEqual(requests.map { $0.userLocalId }, [UserIdentity.userLocalId, UserIdentity.userLocalId])
        XCTAssertEqual(requests.map { $0.items.map(\.transactionId) }, [["deep_tx"], ["deep_tx"]],
                       "无法转移的 pair_tx 两次都不进请求")
    }

    func testWireEncodingCarriesSnakeCaseKeysAndOmitsEmptyPartnerFields() async throws {
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)
        _ = try await service.dryRun(purchases)
        let firstRequest = await client.rebindRequests.first
        let request = try XCTUnwrap(firstRequest)
        let json = try XCTUnwrap(
            JSONSerialization.jsonObject(with: APICoder.encoder.encode(request)) as? [String: Any])
        XCTAssertEqual(json["dry_run"] as? Bool, true)
        XCTAssertEqual(json["user_local_id"] as? String, UserIdentity.userLocalId)
        let item = try XCTUnwrap((json["items"] as? [[String: Any]])?.first)
        XCTAssertEqual(item["transaction_id"] as? String, "deep_tx")
        XCTAssertEqual(item["module"] as? String, "bazi_deep")
        XCTAssertNil(item["birth_b"], "深度解析项不传 birth_b(后端按「必须为空」校验)")
        XCTAssertNil(item["compat_context"])
        let birth = try XCTUnwrap(item["birth"] as? [String: Any])
        XCTAssertEqual(birth["utc_offset_seconds"] as? Int, 28800, "目标盘请求带偏移")
        XCTAssertEqual(birth["birth_datetime"] as? String, "1991-07-01T08:00:00")
    }

    func testResponseWithUnexpectedTransactionIsRejected() async throws {
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        await client.setExtraResultTransaction(transactionId: "stranger", module: "bazi_deep")
        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)

        do {
            _ = try await service.dryRun(purchases)
            XCTFail("响应里出现请求以外的交易应显式报错")
        } catch let error as EntitlementRebindService.RebindError {
            guard case .unexpectedTransaction(let transactionId) = error else {
                return XCTFail("错误的错误类型: \(error)")
            }
            XCTAssertEqual(transactionId, "stranger")
        }
    }

    func testResponseMissingARequestedTransactionIsRejected() async throws {
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        try seedPair(aHash: old, bHash: partner, compatHash: "pair_1")
        try TestCharts.archive(partner, in: chartStore)
        try seedEntitlement("pair_tx", module: "compatibility", contentHash: "pair_1")
        await client.setDroppedResultTransaction(transactionId: "pair_tx")
        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)

        // 少回一项不能当「没有状态」:那一行会一直停在核对中,还会被静默排除出提交
        do {
            _ = try await service.dryRun(purchases)
            XCTFail("响应缺项应显式报错")
        } catch let error as EntitlementRebindService.RebindError {
            guard case .missingResult(let transactionId) = error else {
                return XCTFail("错误的错误类型: \(error)")
            }
            XCTAssertEqual(transactionId, "pair_tx")
        }
    }

    func testCommitWithNothingTransferableMakesNoRequest() async throws {
        try seedPair(aHash: old, bHash: "gone", compatHash: "pair_gone")
        try seedEntitlement("pair_tx", module: "compatibility", contentHash: "pair_gone")
        let purchases = try service.affectedByChartChange(oldHash: old, newRequest: newRequest)

        let results = try await service.commit(purchases)

        XCTAssertTrue(results.isEmpty)
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    // MARK: 本机落地

    func testApplyLocalHashesMovesMatchingRowsAndSkipsUnknownTransactions() throws {
        try seedEntitlement("deep_tx", module: "bazi_deep", contentHash: old)
        try seedEntitlement("other", module: "bazi_deep", contentHash: "elsewhere")

        try service.applyLocalHashes([
            EntitlementRebindItemResult(
                transactionId: "deep_tx", module: "bazi_deep", status: .rebound, toHash: new),
            EntitlementRebindItemResult(
                transactionId: "not_local", module: "compatibility", status: .rebound, toHash: "x"),
        ])

        let rows = try context.fetch(FetchDescriptor<Entitlement>())
            .sorted { $0.transactionId < $1.transactionId }  // deep_tx, other
        XCTAssertEqual(rows.map(\.contentHash), [new, "elsewhere"])
    }
}

// MARK: - 流程状态

@MainActor
final class RebindConfirmationModelTests: XCTestCase {

    private var container: ModelContainer!
    private var chartStore: ChartSnapshotStore!
    private var compatibilityStore: CompatibilitySnapshotStore!
    private var client: SyncRecordingAPIClient!
    private var service: EntitlementRebindService!

    private func purchase(
        _ id: String, module: String = EntitlementModule.baziDeep
    ) -> AffectedPurchase {
        AffectedPurchase(
            transactionId: id, module: module, currentHash: "old",
            item: EntitlementRebindItem(
                transactionId: id, module: module, birth: TestCharts.request(),
                birthB: nil, compatContext: nil),
            reason: nil)
    }

    private func blocked(_ id: String, reason: AffectedPurchase.UnavailableReason) -> AffectedPurchase {
        AffectedPurchase(
            transactionId: id, module: EntitlementModule.baziDeep, currentHash: "old",
            item: nil, reason: reason)
    }

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        chartStore = ChartSnapshotStore(context: container.mainContext)
        compatibilityStore = CompatibilitySnapshotStore(context: container.mainContext)
        client = SyncRecordingAPIClient()
        service = EntitlementRebindService(
            apiClient: client, chartStore: chartStore,
            compatibilityStore: compatibilityStore, modelContext: container.mainContext)
    }

    override func tearDownWithError() throws {
        service = nil
        client = nil
        compatibilityStore = nil
        chartStore = nil
        container = nil
        try super.tearDown()
    }

    func testPrepareWithoutServerPurchasesSettlesImmediately() async {
        let model = RebindConfirmationModel(
            service: service, purchases: [blocked("b1", reason: .newChartHourUnknown)])

        await model.prepare()

        XCTAssertFalse(model.needsServer)
        XCTAssertTrue(model.serverSettled, "没有要转的项:确认框只写「旧解读会删除」")
        XCTAssertEqual(model.settledResults?.count, 0)
        XCTAssertEqual(model.rows.count, 1)
        XCTAssertNil(model.rows[0].status, "没发给服务端 → 没有服务端状态")
        XCTAssertEqual(model.phase, .ready)
        let events = await client.rebindEvents
        XCTAssertTrue(events.isEmpty)
    }

    func testPrepareMapsDryRunStatusesOntoRows() async {
        await client.setRebindStatuses(["p1": .movable, "p2": .alreadyRebound, "p3": .targetEntitled])
        let model = RebindConfirmationModel(
            service: service, purchases: [purchase("p1"), purchase("p2"), blocked("p4", reason: .partnerBirthInfoMissing), purchase("p3")])

        await model.prepare()

        XCTAssertEqual(model.phase, .ready)
        let expectedStatuses: [RebindStatus?] = [.movable, .alreadyRebound, nil, .targetEntitled]
        XCTAssertEqual(model.rows.map(\.status), expectedStatuses)
        XCTAssertEqual(model.committableCount, 1)
        XCTAssertFalse(model.serverSettled, "预检不等于已定")
        XCTAssertFalse(model.commitAttempted)
    }

    func testCommitSendsOnlyCommittableItemsAndSettles() async {
        await client.setRebindStatuses(["p1": .movable, "p2": .alreadyRebound])
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1"), purchase("p2")])
        await model.prepare()

        let outcome = await model.commit()

        guard case .committed(let results)? = outcome else {
            return XCTFail("应提交成功,实际 \(String(describing: outcome))")
        }
        XCTAssertEqual(results.map(\.status), [.rebound])
        XCTAssertTrue(model.serverSettled)
        XCTAssertEqual(model.settledResults?.map(\.transactionId), ["p1"])
        let commits = await client.rebindRequests.filter { !$0.dryRun }
        XCTAssertEqual(commits.map { $0.items.map(\.transactionId) }, [["p1"]],
                       "已经转过、不能再转的项不进提交(服务端全有或全无)")
    }

    func testCommitConflictRefreshesConfirmationAndResetsAttempt() async {
        await client.setCommitError(APIError.backendError(
            code: "REBIND_CONFLICT", message: "整批未写入", requestId: nil))
        await client.setDryRunStatusSequence([["p1": .movable], ["p1": .notAvailable]])
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()

        let outcome = await model.commit()

        guard case .conflict? = outcome else {
            return XCTFail("409 应返回 .conflict,实际 \(String(describing: outcome))")
        }
        XCTAssertEqual(model.phase, .ready, "重新预检后确认框仍在,等用户再看一遍")
        XCTAssertEqual(model.rows.map(\.status), [.notAvailable], "状态已刷新")
        XCTAssertFalse(model.serverSettled)
        XCTAssertFalse(model.commitAttempted, "409 = 服务端整批没写,取消不需要再核实")
        let dryRuns = await client.rebindRequests.filter(\.dryRun)
        XCTAssertEqual(dryRuns.count, 2)
    }

    func testCommitAfterAFailedPrecheckRefreshesAndWaitsForASecondConfirm() async {
        await client.setDryRunError(APIError.networkError(URLError(.notConnectedToInternet)))
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()
        XCTAssertEqual(model.phase, .failed(L10n.Rebind.errorNetwork))

        await client.setDryRunError(nil)
        let outcome = await model.commit()

        XCTAssertNil(outcome, "预检失败后按确认:只重新预检,不直接提交")
        XCTAssertEqual(model.phase, .ready)
        XCTAssertEqual(model.rows.map(\.status), [.movable], "逐项状态先给用户看")
        XCTAssertFalse(model.commitAttempted)
        var commits = await client.rebindRequests.filter { !$0.dryRun }
        XCTAssertTrue(commits.isEmpty, "用户看过每项去向之前不发提交")

        // 再按一次确认才提交
        guard case .committed(let results)? = await model.commit() else {
            return XCTFail("第二次确认应提交成功")
        }
        XCTAssertEqual(results.map(\.status), [.rebound])
        commits = await client.rebindRequests.filter { !$0.dryRun }
        XCTAssertEqual(commits.count, 1)
    }

    func testCommitNetworkFailureStaysRetryableAndRetrySettles() async {
        await client.setCommitError(APIError.networkError(URLError(.notConnectedToInternet)))
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()

        let first = await model.commit()

        XCTAssertNil(first, "失败:宿主什么都不做")
        XCTAssertEqual(model.phase, .failed(L10n.Rebind.errorNetwork))
        XCTAssertTrue(model.commitAttempted, "服务端写没写未知:取消时要核实")
        XCTAssertFalse(model.serverSettled)

        // 重试:服务端对同一目标幂等(上次其实成功了 → 每项 rebound)
        await client.setCommitError(nil)
        await client.setRebindStatuses(["p1": .rebound])
        let second = await model.commit()
        guard case .committed(let results)? = second else {
            return XCTFail("重试应成功,实际 \(String(describing: second))")
        }
        XCTAssertEqual(results.map(\.status), [.rebound])
        XCTAssertTrue(model.serverSettled)
    }

    func testCommitWhenNothingIsCommittableSettlesWithNoResults() async {
        await client.setRebindStatuses(["p1": .alreadyRebound])
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()

        let outcome = await model.commit()

        guard case .committed(let results)? = outcome else {
            return XCTFail("应按「已定、零项」收尾,实际 \(String(describing: outcome))")
        }
        XCTAssertTrue(results.isEmpty)
        XCTAssertTrue(model.serverSettled)
        XCTAssertFalse(model.commitAttempted, "没发请求就不算尝试过")
        let commits = await client.rebindRequests.filter { !$0.dryRun }
        XCTAssertTrue(commits.isEmpty, "发一个必然 409 的请求没有意义")
    }

    func testResolveAfterUncertainCommitDistinguishesWrittenFromNotWritten() async {
        await client.setCommitError(APIError.networkError(URLError(.timedOut)))
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()
        _ = await model.commit()

        // 服务端没写:预检里没有 rebound
        var resolution = await model.resolveAfterUncertainCommit()
        guard case .nothingHappened = resolution else {
            return XCTFail("实际 \(resolution)")
        }
        // 服务端其实写了
        await client.setRebindStatuses(["p1": .rebound])
        resolution = await model.resolveAfterUncertainCommit()
        guard case .alreadyCommitted(let moved) = resolution else {
            return XCTFail("实际 \(resolution)")
        }
        XCTAssertEqual(moved.map(\.transactionId), ["p1"])
        // 核实不了
        await client.setDryRunError(APIError.networkError(URLError(.notConnectedToInternet)))
        resolution = await model.resolveAfterUncertainCommit()
        guard case .unknown = resolution else {
            return XCTFail("实际 \(resolution)")
        }
    }

    func testResolveIsPlainCancelWhenNoRequestWasSent() async {
        let model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()

        let resolution = await model.resolveAfterUncertainCommit()

        guard case .nothingHappened = resolution else {
            return XCTFail("没发过提交请求 → 普通取消,实际 \(resolution)")
        }
        let events = await client.rebindEvents
        XCTAssertEqual(events.count, 1, "只为预检发过一次请求,取消不额外核实")
    }

    func testPrepareFailureShowsHumanMessageIncludingRateLimit() async {
        await client.setDryRunError(APIError.networkError(URLError(.notConnectedToInternet)))
        var model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()
        XCTAssertEqual(model.phase, .failed(L10n.Rebind.errorNetwork))

        await client.setDryRunError(APIError.rateLimited(retryAfterSeconds: 3, requestId: nil))
        model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()
        XCTAssertEqual(model.phase, .failed(L10n.Errors.rateLimitedSubtitle), "限流说「稍后再试」,不是「检查网络」")

        // 请求本身被拒(422):同一请求重试必再失败,不能说成「检查网络」
        await client.setDryRunError(APIError.backendError(code: "INVALID_INPUT", message: "", requestId: nil))
        model = RebindConfirmationModel(service: service, purchases: [purchase("p1")])
        await model.prepare()
        XCTAssertEqual(model.phase, .failed(L10n.Rebind.errorRejected))
    }

    // MARK: 沿用存档偏移的判定(TASK-33.2)

    private func request(
        _ wall: String = "1990-03-15T14:30:00", tz: String = "Asia/Shanghai", hourKnown: Bool = true,
        offset: Int? = 28800
    ) -> BaziCalculateRequest {
        var request = BaziCalculateRequest(
            birthDatetime: wall, timezone: tz, gender: "male", longitude: 116.4, latitude: 39.9,
            placeName: "北京", geonameId: 1816670, ziHourRule: "zi_next_day")
        request.utcOffsetSeconds = offset
        request.hourKnown = hourKnown
        return request
    }

    func testArchivedOffsetIsCarriedOnlyWhenDateAndTimeAreUnchanged() {
        var warnings: [String] = []
        func carry(_ form: BaziCalculateRequest, _ archived: BaziCalculateRequest?) -> Int? {
            EntitlementRebindService.archivedOffsetToCarry(
                formRequest: form, archived: archived,
                onOffsetMissing: { warnings.append($0) }, context: "test")
        }
        let archived = request()
        XCTAssertEqual(carry(request(), archived), 28800)
        // 改了时间 / 日期 / 时区,或时辰已知与否变了:不沿用,也不留痕(本来就该按首次排盘)
        XCTAssertEqual(carry(request("1990-03-15T14:31:00"), archived), nil)
        XCTAssertEqual(carry(request("1990-03-16T14:30:00"), archived), nil)
        XCTAssertEqual(carry(request(tz: "Asia/Tokyo"), archived), nil)
        XCTAssertEqual(carry(request(hourKnown: false, offset: nil), archived), nil, "已知 → 未知")
        XCTAssertEqual(carry(request(), request(hourKnown: false, offset: nil)), nil, "未知 → 已知(补时辰)")
        XCTAssertTrue(warnings.isEmpty)
    }

    func testCarryFallsBackAndWarnsWhenTheArchivedOffsetIsUnavailable() {
        var warnings: [String] = []
        func carry(_ archived: BaziCalculateRequest?) -> Int? {
            EntitlementRebindService.archivedOffsetToCarry(
                formRequest: request(), archived: archived,
                onOffsetMissing: { warnings.append($0) }, context: "ctx")
        }

        XCTAssertNil(carry(request(offset: nil)), "存档里没有偏移")
        XCTAssertNil(carry(nil), "存档请求都取不到")
        XCTAssertEqual(warnings, ["ctx", "ctx"], "该沿用却拿不到:每次都留痕")
    }

    func testStatusCommittabilityFollowsServerContract() {
        XCTAssertTrue(RebindStatus.movable.isCommittable)
        XCTAssertTrue(RebindStatus.revertible.isCommittable)
        XCTAssertTrue(RebindStatus.rebound.isCommittable)
        for blocked in [RebindStatus.alreadyRebound, .notAvailable, .sameChart, .targetEntitled] {
            XCTAssertFalse(blocked.isCommittable, "\(blocked) 不可提交")
        }
    }
}
