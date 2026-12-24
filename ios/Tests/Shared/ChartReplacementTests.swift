import SwiftData
import XCTest
@testable import QiCompass

/// 替换本机命盘 + 云端替换记录 + 429 限流(TASK-32.7)。
///
/// 背景:用户改出生信息 / 补时辰换盘后,旧盘在本机被新盘取代。本机侧共用一个例程
/// (关联改到新盘 → 名单 / M4·M5 输入 remap → 删旧盘解读 → 旧快照保留);云端侧
/// 登录时先 push 再 `/api/sync/replace`,失败进待上报队列。
@MainActor
final class ChartReplacementTests: XCTestCase {

    private var container: ModelContainer!
    private var context: ModelContext!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var interpretStore: InterpretationCacheStore!
    private var dailyStore: DailyFortuneSnapshotStore!
    private var compatibilityStore: CompatibilitySnapshotStore!
    private var service: ChartReplacementService!

    private let old = String(repeating: "a", count: 64)
    private let newer = String(repeating: "b", count: 64)
    private let other = String(repeating: "c", count: 64)

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        context = container.mainContext
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        interpretStore = InterpretationCacheStore(context: context)
        dailyStore = DailyFortuneSnapshotStore(context: context)
        compatibilityStore = CompatibilitySnapshotStore(context: context)
        service = ChartReplacementService(
            linkStore: linkStore, interpretStore: interpretStore,
            dailyStore: dailyStore, compatibilityStore: compatibilityStore)
        CompatibilityRosterPersistence.clear()  // 名单走 UserDefaults.standard,测试间清干净
    }

    override func tearDownWithError() throws {
        CompatibilityRosterPersistence.clear()
        TestCharts.removeIsolatedSuites()
        service = nil
        container = nil
        try super.tearDown()
    }

    // MARK: - 夹具

    private func seedReadings(chartHash: String, modules: [String]) throws {
        for module in modules {
            try context.insert(InterpretationCache(
                contentHash: chartHash, module: module, promptVersion: 1, language: "zh",
                provider: "anthropic", model: "m", interpretation: "解读-\(module)",
                generatedAt: Date.now))
        }
        try context.insert(DailyFortuneSnapshot(
            chartHash: chartHash, targetDate: Date.now, dayPillar: "甲子", dayRelation: "比肩",
            hourPillars: Data(), huangliYi: ["宜"], huangliJi: ["忌"], cachedUntil: Date.now))
        try context.insert(CompatibilitySnapshot(
            compatibilityHash: "pair_\(chartHash.prefix(8))", personAHash: chartHash,
            personBHash: other, context: "general", qualitativeAssessment: Data(),
            syncedFortune: Data(), interpretation: "合盘解读-\(chartHash.prefix(4))"))
        try context.save()
    }

    private func linkCount(_ hash: String) throws -> Int {
        let pred = #Predicate<UserSnapshotLink> { $0.snapshotHash == hash }
        return try context.fetch(FetchDescriptor<UserSnapshotLink>(predicate: pred)).count
    }

    private func readingCounts(_ hash: String) throws -> (interp: Int, daily: Int, compat: Int) {
        let h = hash
        let interp = try context.fetch(FetchDescriptor<InterpretationCache>(
            predicate: #Predicate { $0.contentHash == h })).count
        let daily = try context.fetch(FetchDescriptor<DailyFortuneSnapshot>(
            predicate: #Predicate { $0.chartHash == h })).count
        let compat = try context.fetch(FetchDescriptor<CompatibilitySnapshot>(
            predicate: #Predicate { $0.personAHash == h })).count
        return (interp, daily, compat)
    }

    // MARK: - 本机例程

    func testReplaceLocallyMovesLinkRemapsAndDeletesOldReadings() throws {
        try TestCharts.archive(old, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(
            userId: UserIdentity.currentUserId, snapshotHash: old, alias: "我自己")
        try seedReadings(chartHash: old, modules: ["m0_structure", "m1_talent"])
        try seedReadings(chartHash: newer, modules: ["m0_structure"])
        CompatibilityRosterPersistence.saveV2(
            personAHash: old, context: "general",
            roster: .init(entries: [.archived(snapshotHash: old)], selectedEntryID: nil))
        let m4 = DeepUserInputPersistence.M4Payload(age: 30, concern: "事业方向")
        let m5 = DeepUserInputPersistence.M5Payload(assets: "存款", preference: "稳妥")
        DeepUserInputPersistence.saveM4(m4, contentHash: old)
        DeepUserInputPersistence.saveM5(m5, contentHash: old)
        defer { DeepUserInputPersistence.clearAll() }

        let outcome = try service.replaceLocally(oldHash: old, newHash: newer, alias: "我自己")

        // 1. 关联改到新盘(alias 继承),老盘 link 删除
        XCTAssertEqual(try linkCount(newer), 1)
        XCTAssertEqual(try linkCount(old), 0)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: newer), "我自己")
        // 2. 名单 remap:A 盘与存档条目都指向新盘
        XCTAssertEqual(CompatibilityRosterPersistence.loadPersonAHash(), newer)
        XCTAssertEqual(CompatibilityRosterPersistence.loadV2()?.entries, [.archived(snapshotHash: newer)])
        //    M4 / M5 输入迁到新盘(老键保留,可回溯)
        XCTAssertEqual(DeepUserInputPersistence.loadM4(contentHash: newer), m4)
        XCTAssertEqual(DeepUserInputPersistence.loadM5(contentHash: newer), m5)
        XCTAssertEqual(DeepUserInputPersistence.loadM4(contentHash: old), m4)
        // 3. 旧盘的三类解读全删;新盘的不动
        let none = try readingCounts(old)
        XCTAssertEqual([none.interp, none.daily, none.compat], [0, 0, 0])
        let kept = try readingCounts(newer)
        XCTAssertEqual([kept.interp, kept.daily, kept.compat], [1, 1, 1])
        XCTAssertTrue(outcome.linkReplaced)
        XCTAssertEqual(outcome.deletedInterpretations, 2)
        XCTAssertEqual(outcome.deletedDailySnapshots, 1)
        XCTAssertEqual(outcome.deletedCompatSnapshots, 1)
        // 4. 旧快照保留为未关联状态(可回溯)
        XCTAssertNotNil(try chartStore.get(contentHash: old))
    }

    func testReplaceLocallyWithoutAliasCreatesNoLinkButStillCleansReadings() throws {
        // 他人盘 / 临时人:老盘无 link → 不给新盘建 link;其余三步照做
        try TestCharts.archive(old, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        try seedReadings(chartHash: old, modules: ["m0_structure"])

        let outcome = try service.replaceLocally(oldHash: old, newHash: newer, alias: nil)

        XCTAssertFalse(outcome.linkReplaced)
        XCTAssertEqual(try linkCount(newer), 0)
        XCTAssertEqual(try linkCount(old), 0)
        let none = try readingCounts(old)
        XCTAssertEqual([none.interp, none.daily, none.compat], [0, 0, 0])
    }

    func testReplaceLocallyWithNoOldReadingsIsANoOp() throws {
        try TestCharts.archive(old, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        let outcome = try service.replaceLocally(oldHash: old, newHash: newer, alias: nil)
        XCTAssertEqual(outcome, .init(linkReplaced: false, deletedInterpretations: 0,
                                    deletedDailySnapshots: 0, deletedCompatSnapshots: 0))
    }

    func testReplaceLocallyRejectsIdenticalHashes() throws {
        XCTAssertThrowsError(try service.replaceLocally(oldHash: old, newHash: old, alias: nil)) {
            XCTAssertEqual($0 as? ChartReplacementError, .sameHash(contentHash: old))
        }
    }

    // MARK: - 云端上报 / 待上报队列

    private func makeSyncManager(
        loggedIn: Bool, client: SyncRecordingAPIClient, account: String? = nil,
        defaults shared: UserDefaults? = nil
    ) -> (SyncManager, UserDefaults) {
        // 多账号用例传同一个 suite:两个 manager 共享同一份队列,才能模拟「换账号」
        let defaults = shared ?? TestCharts.isolatedDefaults()
        let manager = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: loggedIn),
            modelContext: context, defaults: defaults,
            // 账号由测试拨(Keychain 单测构造不出来);闭包模拟「已登录时的
            // UserIdentity.currentUserId」
            currentAccountId: { account })
        return (manager, defaults)
    }

    func testReportReplacementPushesThenReplaces() async throws {
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(
            userId: UserIdentity.currentUserId, snapshotHash: newer, alias: "我")
        let client = SyncRecordingAPIClient()
        let (manager, _) = makeSyncManager(loggedIn: true, client: client)

        await manager.reportReplacement(oldHash: old, newHash: newer)

        let events = await client.events
        XCTAssertEqual(events.first, .push(charts: 1), "先 push(新盘上云)")
        XCTAssertEqual(events.last, .replace(oldHash: old, newHash: newer), "再让旧盘下云")
        XCTAssertEqual(events.count, 2, "新盘正常上云:不多推一次")
    }

    func testReportReplacementReuploadsTheNewChartWhenItWasStillATombstone() async throws {
        // 「改回原盘」:X(= newHash)此前被 X→old 替换过,服务端还把它当「已被替换的盘」。
        // 第一次 push 把它列进 skipped_replaced;替换记录 old→X 上报后 X 才不再是墓碑,
        // 必须补传——否则云端两张盘都没有(old 已下云、X 没传上去),新设备 pull 不到任何盘
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(
            userId: UserIdentity.currentUserId, snapshotHash: newer, alias: "我")
        let client = SyncRecordingAPIClient()
        await client.setPushResponses([
            SyncPushResponse(userId: "u", upsertedCount: 0, totalCount: 0, skippedReplaced: [newer]),
            SyncPushResponse(userId: "u", upsertedCount: 1, totalCount: 1),
        ])
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)

        await manager.reportReplacement(oldHash: old, newHash: newer)

        let events = await client.events
        XCTAssertEqual(events, [
            .push(charts: 1),                            // X 被当作墓碑跳过
            .replace(oldHash: old, newHash: newer),      // X 的墓碑随之清除
            .push(charts: 1),                            // 补传 X
        ])
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
    }

    func testReportReplacementReuploadsEvenWhenTheFlushFails() async throws {
        // 补报失败:这条留在队列,新盘在服务端仍是墓碑,补传被 skipped_replaced 跳过(无害,
        // 服务端不写);下一次补报成功后的 push 再把它传上去
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(
            userId: UserIdentity.currentUserId, snapshotHash: newer, alias: "我")
        let client = SyncRecordingAPIClient()
        await client.setPushResponses([
            SyncPushResponse(userId: "u", upsertedCount: 0, totalCount: 0, skippedReplaced: [newer]),
            SyncPushResponse(userId: "u", upsertedCount: 0, totalCount: 0, skippedReplaced: [newer]),
        ])
        await client.setReplaceError(APIError.networkError(URLError(.notConnectedToInternet)))
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)

        await manager.reportReplacement(oldHash: old, newHash: newer)

        let events = await client.events
        XCTAssertEqual(events, [
            .push(charts: 1), .replace(oldHash: old, newHash: newer), .push(charts: 1)])
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending().count, 1, "留在队列")
    }

    func testReportReplacementQueuesWhenReplaceFailsAndFlushesLater() async throws {
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: newer, alias: "我")
        let client = SyncRecordingAPIClient()
        await client.setReplaceError(APIError.networkError(URLError(.notConnectedToInternet)))
        let defaults = TestCharts.isolatedDefaults()
        let manager = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: true),
            modelContext: context, defaults: defaults,
            // 拨账号为 nil(替代身):本用例只关心队列语义,与账号隔离正交
            currentAccountId: { nil })

        await manager.reportReplacement(oldHash: old, newHash: newer)

        let pending = try ChartReplacementOutbox(defaults: defaults).pending()
        XCTAssertEqual(pending, [.init(oldHash: old, newHash: newer, accountId: nil)],
                       "失败留在待上报队列")

        await client.setReplaceError(nil)
        await manager.flushPending()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 1), .replace(oldHash: old, newHash: newer),
                               .replace(oldHash: old, newHash: newer)])
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
    }

    func testReplacementStaysQueuedWhenPushFailsAndGoesOutAfterNextPush() async throws {
        // 新盘没传上去就不报替换(否则云端两张盘都没有);这条替换留在队列,
        // 下次 push(或 pull,TASK-40 review)先上传、上传成功才补报
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: newer, alias: "我")
        let client = SyncRecordingAPIClient()
        await client.setPushError(APIError.networkError(URLError(.notConnectedToInternet)))
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)

        await manager.reportReplacement(oldHash: old, newHash: newer)

        let eventsAfterFailure = await client.events
        XCTAssertEqual(eventsAfterFailure, [.push(charts: 1)], "push 失败后不再报 replace")
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer)], "替换留在待上报队列")

        await client.setPushError(nil)
        await manager.push()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 1),                                  // 上报时失败的那次
                               .push(charts: 1),                                  // 恢复后的 push 先上传
                               .replace(oldHash: old, newHash: newer)])            // 上传成功才补报
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
    }

    func testReportReplacementQueuesWithoutNetworkWhenNotLoggedIn() async throws {
        // 未登录不发请求,但照样入队:旧盘可能在登出之前就上过云
        let client = SyncRecordingAPIClient()
        let defaults = TestCharts.isolatedDefaults()
        let manager = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: false),
            modelContext: context, defaults: defaults)

        await manager.reportReplacement(oldHash: old, newHash: newer)

        let quietEvents = await client.events
        XCTAssertTrue(quietEvents.isEmpty, "未登录不出网")
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer)], "留在待上报队列")
    }

    func testReplacementQueuedWhileSignedOutIsReportedBeforeFirstPullAfterSignIn() async throws {
        let client = SyncRecordingAPIClient()
        let defaults = TestCharts.isolatedDefaults()
        let signedOut = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: false),
            modelContext: context, defaults: defaults)
        await signedOut.reportReplacement(oldHash: old, newHash: newer)

        // 重新登录:先上传本机的盘,再补报(旧盘下云),最后拉取(TASK-40 review)
        let signedIn = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: true),
            modelContext: context, defaults: defaults)
        await signedIn.pull()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0), .replace(oldHash: old, newHash: newer), .pull])
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
    }

    func testConcurrentFlushesDoNotDropAQueuedReplacement() async throws {
        // 两个 flush 重入时都读到同一条队首:没有守卫的话各自成功后各移除一次队首,
        // 第二条没发就被移除
        let client = SyncRecordingAPIClient()
        await client.setReplaceDelayNanoseconds(200_000_000)
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        let outbox = ChartReplacementOutbox(defaults: defaults)
        try outbox.enqueue(oldHash: old, newHash: newer)      // X→Y
        try outbox.enqueue(oldHash: newer, newHash: other)    // Y→Z

        let first = Task { await manager.flushPending() }
        await manager.flushPending()  // 与第一个并发进入
        await first.value

        let events = await client.events
        XCTAssertEqual(events, [.replace(oldHash: old, newHash: newer),
                               .replace(oldHash: newer, newHash: other)],
                       "两条各报一次,不重复不丢")
        XCTAssertTrue(try outbox.pending().isEmpty)
    }

    func testFlushPendingWaitsForAnInFlightDrainAndReportsWhatWasEnqueuedMeanwhile() async throws {
        // 一个 drain 在飞时又入队一条、再调 flushPending:不跳过(跳过 = 调用方以为自己的
        // 那条报完了,其实还在队列里),而是等在飞的 drain 把它一并报完才返回
        let client = SyncRecordingAPIClient()
        await client.setReplaceDelayNanoseconds(200_000_000)
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        let outbox = ChartReplacementOutbox(defaults: defaults)
        try outbox.enqueue(oldHash: old, newHash: newer)      // X→Y

        let first = Task { await manager.flushPending() }
        // 等第一个 drain 真的在飞(已经向替身发出 X→Y)
        func firstReplacementSent() async -> Bool {
            await client.events.contains(where: { event in
                if case .replace(let oldHash, _) = event { return oldHash == old }
                return false
            })
        }
        var tries = 0
        while tries < 500, await !firstReplacementSent() {
            tries += 1
            await Task.yield()
        }
        try outbox.enqueue(oldHash: newer, newHash: other)    // Y→Z:在第一个 drain 在飞时入队

        await manager.flushPending()
        await first.value

        let events = await client.events
        XCTAssertEqual(events, [
            .replace(oldHash: old, newHash: newer), .replace(oldHash: newer, newHash: other)])
        XCTAssertTrue(try outbox.pending().isEmpty, "后到的 flushPending 返回时队列已清空")
    }

    func testPendingReplacementsFlushInFIFOOrderAndStopAtFailure() async throws {
        let client = SyncRecordingAPIClient()
        let defaults = TestCharts.isolatedDefaults()
        let manager = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: true),
            modelContext: context, defaults: defaults)
        let outbox = ChartReplacementOutbox(defaults: defaults)
        try outbox.enqueue(oldHash: old, newHash: newer)      // X→Y
        try outbox.enqueue(oldHash: newer, newHash: other)    // Y→Z
        await client.setReplaceError(APIError.networkError(URLError(.timedOut)))

        await manager.flushPending()  // 第一条就失败:停下,余下保持原序
        XCTAssertEqual(try outbox.pending(), [.init(oldHash: old, newHash: newer),
                                              .init(oldHash: newer, newHash: other)])

        await client.setReplaceError(nil)
        await manager.flushPending()
        let events = await client.events
        XCTAssertEqual(events, [.replace(oldHash: old, newHash: newer),   // 失败那次
                               .replace(oldHash: old, newHash: newer),   // 补报
                               .replace(oldHash: newer, newHash: other)])
        XCTAssertTrue(try outbox.pending().isEmpty)
    }

    // MARK: - pull 配套

    func testPullUploadsThenFlushesPendingBeforePulling() async throws {
        // TASK-40 review:有当前账号的待补报项 → 先上传本机的盘、再补报、再拉取
        // (旧顺序先补报:新盘没上云时旧盘被下云,云端两张盘都没有)
        let client = SyncRecordingAPIClient()
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.pull()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0), .replace(oldHash: old, newHash: newer), .pull])
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
        if case .ok = manager.state {} else { XCTFail("拉取成功: \(manager.state)") }
    }

    func testPullUploadsTheLocalNewChartBeforeReportingTheReplacement() async throws {
        // 内容级:预先上传的确实是本机关联着的新盘(不只是调用顺序)
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(
            userId: UserIdentity.currentUserId, snapshotHash: newer, alias: "我")
        let client = SyncRecordingAPIClient()
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.pull()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 1), .replace(oldHash: old, newHash: newer), .pull])
    }

    func testPullSkipsFlushAndPullWhenUploadBeforeFlushFails() async throws {
        // 预先上传失败 → 不补报(旧盘留在云端)、也不拉取(拉取会把云端的旧盘经
        // mergeToLocal 塞回本机);队列不变,state 保持上传失败
        let client = SyncRecordingAPIClient()
        await client.setPushError(APIError.networkError(URLError(.notConnectedToInternet)))
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.pull()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0)], "只有一次失败的上传:没有 replace,也没有 pull")
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer, accountId: nil)],
                       "队列不变,等下次上传成功后补报")
        if case .failed = manager.state {} else { XCTFail("上传失败要显式: \(manager.state)") }
    }

    func testPullReuploadsSkippedChartsAfterFlushBeforePulling() async throws {
        // 与 push 同一个 uploadThenFlushPending:上传被 skipped_replaced 跳过的盘
        // (刚改回的原盘)在补报之后再传一次,然后才拉取
        let client = SyncRecordingAPIClient()
        await client.setPushResponses([
            SyncPushResponse(userId: "u", upsertedCount: 0, totalCount: 0, skippedReplaced: [newer]),
            SyncPushResponse(userId: "u", upsertedCount: 0, totalCount: 0, skippedReplaced: []),
        ])
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.pull()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0), .replace(oldHash: old, newHash: newer),
                                .push(charts: 0), .pull])
    }

    func testPullWithOnlyAnotherAccountsPendingDoesNotUploadFirst() async throws {
        // 队列里只有别的账号的项:当前账号没有要补报的,与原来一样直接拉取
        let client = SyncRecordingAPIClient()
        let defaults = TestCharts.isolatedDefaults()
        try ChartReplacementOutbox(defaults: defaults).enqueue(
            oldHash: old, newHash: newer, accountId: "A")
        let (manager, _) = makeSyncManager(loggedIn: true, client: client, account: "B",
                                           defaults: defaults)

        await manager.pull()

        let events = await client.events
        XCTAssertEqual(events, [.pull])
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer, accountId: "A")])
    }

    func testPullAppliesReplacementWhenOldIsLinkedAndNewChartIsLocal() async throws {
        try TestCharts.archive(old, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(
            userId: UserIdentity.currentUserId, snapshotHash: old, alias: "我自己")
        try seedReadings(chartHash: old, modules: ["m1_talent"])
        let client = SyncRecordingAPIClient()
        await client.setPullResponse(SyncPullResponse(
            userId: "u", charts: [],
            replacements: [ChartReplacementData(oldHash: old, newHash: newer, replacedAt: "t")]))
        let (manager, _) = makeSyncManager(loggedIn: true, client: client)
        // 与「修改出生信息」同款:持有旧盘内存状态的页面(深度 / 今日 / 合盘)收到后重新解析
        var notified: [(old: String, new: String)] = []
        let observer = NotificationCenter.default.addObserver(
            forName: .primaryChartReplaced, object: nil, queue: .main
        ) { note in
            if let old = note.userInfo?["old"] as? String, let new = note.userInfo?["new"] as? String {
                notified.append((old, new))
            }
        }
        defer { NotificationCenter.default.removeObserver(observer) }

        await manager.pull()

        XCTAssertEqual(try linkCount(newer), 1)
        XCTAssertEqual(try linkStore.findAlias(snapshotHash: newer), "我自己", "别名沿用旧盘的")
        XCTAssertEqual(try linkCount(old), 0)
        XCTAssertEqual(try readingCounts(old).interp, 0)
        let events = await client.events
        XCTAssertEqual(events, [.pull], "本机应用替换不再向云端上报")
        XCTAssertEqual(notified.map(\.old), [old])
        XCTAssertEqual(notified.map(\.new), [newer])
    }

    func testPullSkipsReplacementWhenNewChartIsNotLocal() async throws {
        try TestCharts.archive(old, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: old, alias: "我")
        try seedReadings(chartHash: old, modules: ["m0_structure"])
        let client = SyncRecordingAPIClient()
        await client.setPullResponse(SyncPullResponse(
            userId: "u", charts: [],
            replacements: [ChartReplacementData(oldHash: old, newHash: newer, replacedAt: "t")]))
        let (manager, _) = makeSyncManager(loggedIn: true, client: client)

        await manager.pull()

        XCTAssertEqual(try linkCount(old), 1, "新盘不在本机:跳过,下次 pull 再处理")
        XCTAssertEqual(try linkCount(newer), 0)
        XCTAssertEqual(try readingCounts(old).interp, 1)
    }

    func testPullIgnoresReplacementWhenOldChartIsNotLinked() async throws {
        try TestCharts.archive(old, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        try seedReadings(chartHash: old, modules: ["m0_structure"])
        let client = SyncRecordingAPIClient()
        await client.setPullResponse(SyncPullResponse(
            userId: "u", charts: [],
            replacements: [ChartReplacementData(oldHash: old, newHash: newer, replacedAt: "t")]))
        let (manager, _) = makeSyncManager(loggedIn: true, client: client)

        await manager.pull()

        XCTAssertEqual(try linkCount(newer), 0, "本机没关联旧盘:不替用户新建关联")
        XCTAssertEqual(try readingCounts(old).interp, 1)
    }

    func testPushUploadsFirstThenFlushesAndReuploadsSkippedReplaced() async throws {
        // TASK-40.3:push 先上传、后补报;被 skipped_replaced 跳过的盘(可能是刚改回
        // 的原盘,墓碑要等替换记录上报后才清除)在补报后再上传一次
        let client = SyncRecordingAPIClient()
        await client.setPushResponse(SyncPushResponse(
            userId: "u", upsertedCount: 0, totalCount: 0, skippedReplaced: [old]))
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.push()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0),                              // ① 先上传
                               .replace(oldHash: old, newHash: newer),        // ② 再补报
                               .push(charts: 0)],                              // ③ 补传被跳过的盘
                       "先上传后补报;skipped_replaced 非空 → 补报后再上传一次")
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
        if case .ok = manager.state {} else { XCTFail("跳过的旧盘只记日志,push 仍成功: \(manager.state)") }
    }

    func testPushUploadsExactlyOnceWhenNothingWasSkipped() async throws {
        // skipped_replaced 为空 → 只上传一次(不空跑第二遍)
        let client = SyncRecordingAPIClient()
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.push()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0), .replace(oldHash: old, newHash: newer)],
                       "上传 → 补报;没有跳过的盘就不补传")
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty)
    }

    func testPushDoesNotFlushWhenUploadFails() async throws {
        // 上传失败 → 不发 replace,队列不变(旧盘不在新盘缺位时被单独下云)
        let client = SyncRecordingAPIClient()
        await client.setPushError(APIError.networkError(URLError(.notConnectedToInternet)))
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.push()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0)], "只发了一次上传,没有 replace")
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer, accountId: nil)],
                       "队列不变,等下次 push")
    }

    func testPushKeepsQueueAndUploadStateWhenFlushFails() async throws {
        // 上传成功、补报失败 → 队列保留,state 保持上传成功的状态
        let client = SyncRecordingAPIClient()
        await client.setReplaceError(APIError.networkError(URLError(.timedOut)))
        let (manager, defaults) = makeSyncManager(loggedIn: true, client: client)
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        await manager.push()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0), .replace(oldHash: old, newHash: newer)],
                       "上传成功后仍尝试补报(那次失败)")
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer, accountId: nil)],
                       "补报失败,队列保留")
        if case .ok = manager.state {} else { XCTFail("state 保持上传成功的状态: \(manager.state)") }
    }

    // MARK: - 待上报队列的持久化

    func testOutboxEnqueueIsIdempotentAndCorruptDataFailsLoud() throws {
        let defaults = TestCharts.isolatedDefaults()
        let outbox = ChartReplacementOutbox(defaults: defaults)
        try outbox.enqueue(oldHash: old, newHash: newer)
        try outbox.enqueue(oldHash: old, newHash: newer)
        XCTAssertEqual(try outbox.pending(), [.init(oldHash: old, newHash: newer)])
        try outbox.remove(.init(oldHash: old, newHash: newer))
        XCTAssertTrue(try outbox.pending().isEmpty)
        // 要移除的项不在队列里 → 显式抛错(漏删会重复上报、队列永不清空)
        XCTAssertThrowsError(try outbox.remove(.init(oldHash: other, newHash: old)))

        // 「重置命盘」整队清空:不留一条对应用户已抹掉的换盘;坏数据也照常清掉
        try outbox.enqueue(oldHash: old, newHash: newer)
        outbox.clear()
        XCTAssertTrue(try outbox.pending().isEmpty)
        defaults.set(Data("not json".utf8), forKey: ChartReplacementOutbox.defaultsKey)
        outbox.clear()
        XCTAssertTrue(try outbox.pending().isEmpty)

        defaults.set(Data("not json".utf8), forKey: ChartReplacementOutbox.defaultsKey)
        XCTAssertThrowsError(try outbox.pending()) { error in
            guard case ChartReplacementOutboxError.corrupted = error else {
                return XCTFail("损坏数据应显式报错,不能当成「没有待上报」: \(error)")
            }
        }
        // 被写坏成非 Data 的值(字符串 / 数组):同样显式报错——`data(forKey:)` 会把它
        // 读成 nil,当成「队列是空的」
        defaults.set("not data", forKey: ChartReplacementOutbox.defaultsKey)
        XCTAssertThrowsError(try outbox.pending()) { error in
            guard case ChartReplacementOutboxError.corrupted = error else {
                return XCTFail("非 Data 的待上报记录应显式报错: \(error)")
            }
        }
        XCTAssertThrowsError(try outbox.enqueue(oldHash: old, newHash: newer)) { error in
            guard case ChartReplacementOutboxError.corrupted = error else {
                return XCTFail("队列损坏时追加也须报错,不能覆盖掉坏数据: \(error)")
            }
        }
        XCTAssertEqual(defaults.string(forKey: ChartReplacementOutbox.defaultsKey), "not data",
                       "坏数据不被静默覆盖")
    }

    // MARK: - 429 限流

    func testRateLimitedMapsToUserFacingErrorForEveryStage() {
        let error = APIError.rateLimited(retryAfterSeconds: 3, requestId: nil)
        for stage in [UserFacingError.Stage.chart, .interpret, .compatibilityDeterministic,
                      .dailyDeterministic] {
            XCTAssertEqual(UserFacingError.from(error, stage: stage), .rateLimited(retryAfterSeconds: 3))
        }
        XCTAssertEqual(UserFacingError.from(error, stage: .chart).errorDescription,
                       L10n.Errors.rateLimitedTitle)
        // APIError 自己的 errorDescription 会被 `(error as? LocalizedError)?.errorDescription`
        // 这类调用点直接显示给用户:不带「Retry-After Ns」(等待秒数只进日志与重试调度)
        XCTAssertEqual(error.errorDescription, L10n.Errors.rateLimitedTitle)
        XCTAssertFalse(error.errorDescription?.contains("Retry-After") ?? true)
        XCTAssertTrue(L10n.Errors.rateLimitedTitle.contains("频繁"))
        XCTAssertFalse(L10n.Errors.rateLimitedSubtitle.isEmpty)
    }

    func testRateLimitedIsRetryableAndDistinctFromQuotaExceeded() {
        let limited = APIError.rateLimited(retryAfterSeconds: 3, requestId: nil)
        XCTAssertTrue(APIError.isRateLimited(limited))
        XCTAssertTrue(APIError.isRetryable503Or429(limited), "生成类请求稍后自动重试")
        XCTAssertFalse(APIError.isQuotaExceeded(limited), "不是今天用完了")
        XCTAssertEqual(UserFacingError.from(limited, stage: .interpret), .rateLimited(retryAfterSeconds: 3))
        XCTAssertNotEqual(UserFacingError.from(limited, stage: .interpret),
                         UserFacingError.from(APIError.backendError(code: "QUOTA_EXCEEDED", message: "", requestId: nil),
                                              stage: .interpret))
    }

    func testRetryAfterDrivesSchedulerInterval() {
        let scheduler = GenerationRetryScheduler(defaults: TestCharts.isolatedDefaults())
        let limited = APIError.rateLimited(retryAfterSeconds: 3, requestId: nil)
        XCTAssertEqual(GenerationRetryScheduler.retryAfter(for: limited), 3)
        // Retry-After 很小:取下限,避免紧循环重试
        XCTAssertEqual(GenerationRetryScheduler.retryAfter(
            for: APIError.rateLimited(retryAfterSeconds: 1, requestId: nil)),
            GenerationRetryScheduler.rateLimitRetryFloor)
        XCTAssertEqual(GenerationRetryScheduler.retryAfter(
            for: APIError.rateLimited(retryAfterSeconds: nil, requestId: nil)),
            GenerationRetryScheduler.rateLimitRetryFloor)
        // 非限流错误:用默认 65 分钟
        XCTAssertNil(GenerationRetryScheduler.retryAfter(
            for: APIError.backendError(code: "QUOTA_EXCEEDED", message: "", requestId: nil)))

        scheduler.schedule(.deepModule, retryAfter: GenerationRetryScheduler.retryAfter(for: limited)
                               ?? GenerationRetryScheduler.retryInterval)
        let due = scheduler.nextRetryAt(.deepModule)
        XCTAssertNotNil(due)
        XCTAssertLessThan(abs(due!.timeIntervalSinceNow - 3), 1.5)
    }

    // MARK: - 待上报队列按账号隔离(TASK-40.2)

    func testReplacementEnqueuedUnderAccountAIsNotReportedToAccountB() async throws {
        // A 登录时入队(网络失败留在队列)→ 换 B 登录:补报只报属于当前账号的项,
        // A 的项留在原位,不把 A 的替换写进 B 的云端
        let client = SyncRecordingAPIClient()
        let defaults = TestCharts.isolatedDefaults()
        await client.setReplaceError(APIError.networkError(URLError(.notConnectedToInternet)))
        let asA = makeSyncManager(loggedIn: true, client: client, account: "A",
                                  defaults: defaults)
        await asA.0.reportReplacement(oldHash: old, newHash: newer)
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer, accountId: "A")],
                       "入队记下当时的账号 A(补报失败留在队列)")

        // 切到 B,push / pull 都不碰 A 的项(共享同一份队列)
        let asB = makeSyncManager(loggedIn: true, client: client, account: "B",
                                  defaults: defaults)
        await asB.0.push()
        await asB.0.pull()

        let events = await client.events
        XCTAssertEqual(events, [.push(charts: 0),
                               .replace(oldHash: old, newHash: newer),
                               .push(charts: 0), .pull],
                       "A 那次上传 + 一次失败的 replace(替身在 throw 前录事件);B 的 push / pull 不再补报")
        XCTAssertEqual(try ChartReplacementOutbox(defaults: defaults).pending(),
                       [.init(oldHash: old, newHash: newer, accountId: "A")],
                       "A 的项留在队列原位")
    }

    func testReplacementQueuedWhileSignedOutIsReportedToTheNextSignedInAccount() async throws {
        // 未登录入队(accountId = nil)→ 谁登录就报给谁
        let defaults = TestCharts.isolatedDefaults()
        try ChartReplacementOutbox(defaults: defaults).enqueue(oldHash: old, newHash: newer)

        let client = SyncRecordingAPIClient()
        let asB = makeSyncManager(loggedIn: true, client: client, account: "B",
                                  defaults: defaults)
        await asB.0.flushPending()

        let events = await client.events
        XCTAssertEqual(events, [.replace(oldHash: old, newHash: newer)],
                       "nil 项报给下一个登录的账号")
        XCTAssertTrue(try ChartReplacementOutbox(defaults: defaults).pending().isEmpty,
                      "nil 项上报成功后删除,不需要先改写成当前账号")
    }

    func testDrainReportsOnlyCurrentAccountsItemsInQueueOrderAndKeepsOthersInPlace() async throws {
        // 队列 [A1, B1, A2],当前 A:按 A1、A2 的顺序上报,B1 留在原位
        let client = SyncRecordingAPIClient()
        let defaults = TestCharts.isolatedDefaults()
        let outbox = ChartReplacementOutbox(defaults: defaults)
        let a1 = ChartReplacementOutbox.Pending(oldHash: "a1old", newHash: "a1new", accountId: "A")
        let b1 = ChartReplacementOutbox.Pending(oldHash: "b1old", newHash: "b1new", accountId: "B")
        let a2 = ChartReplacementOutbox.Pending(oldHash: "a2old", newHash: "a2new", accountId: "A")
        try outbox.enqueue(oldHash: a1.oldHash, newHash: a1.newHash, accountId: "A")
        try outbox.enqueue(oldHash: b1.oldHash, newHash: b1.newHash, accountId: "B")
        try outbox.enqueue(oldHash: a2.oldHash, newHash: a2.newHash, accountId: "A")

        let asA = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: true),
            modelContext: context, defaults: defaults, currentAccountId: { "A" })
        await asA.flushPending()

        let events = await client.events
        XCTAssertEqual(events, [.replace(oldHash: "a1old", newHash: "a1new"),
                               .replace(oldHash: "a2old", newHash: "a2new")],
                       "只报 A 的项,保持队列原顺序")
        XCTAssertEqual(try outbox.pending(), [b1], "B 的项留在原位")
    }

    func testLegacyOutboxDataWithoutAccountIdDecodesAsNil() async throws {
        // 旧格式(Pending 无 accountId 字段)能解码,视为 nil——App 未上线,
        // 只是保护开发机上的旧队列不被解码失败清掉
        let defaults = TestCharts.isolatedDefaults()
        let legacyJSON = """
        [{"oldHash":"\(old)","newHash":"\(newer)"}]
        """
        defaults.set(Data(legacyJSON.utf8), forKey: ChartReplacementOutbox.defaultsKey)
        let outbox = ChartReplacementOutbox(defaults: defaults)
        XCTAssertEqual(try outbox.pending(),
                       [.init(oldHash: old, newHash: newer, accountId: nil)])

        // nil 项照常补报
        let client = SyncRecordingAPIClient()
        let manager = SyncManager(
            apiClient: client, auth: SyncAuthStub(isLoggedIn: true),
            modelContext: context, defaults: defaults, currentAccountId: { "A" })
        await manager.flushPending()
        let events = await client.events
        XCTAssertEqual(events, [.replace(oldHash: old, newHash: newer)])
        XCTAssertTrue(try outbox.pending().isEmpty)
    }

    func testRemoveAllForAccountKeepsNilItems() throws {
        // 删号:该账号的项删除,nil 项(未登录入队)保留
        let defaults = TestCharts.isolatedDefaults()
        let outbox = ChartReplacementOutbox(defaults: defaults)
        try outbox.enqueue(oldHash: "a_old", newHash: "a_new", accountId: "A")
        try outbox.enqueue(oldHash: old, newHash: newer, accountId: nil)
        try outbox.enqueue(oldHash: "a2_old", newHash: "a2_new", accountId: "A")
        try outbox.enqueue(oldHash: "b_old", newHash: "b_new", accountId: "B")

        try outbox.removeAll(accountId: "A")

        XCTAssertEqual(try outbox.pending(),
                       [.init(oldHash: old, newHash: newer, accountId: nil),
                        .init(oldHash: "b_old", newHash: "b_new", accountId: "B")],
                       "A 的两条删除,nil 项与别的账号的项保留")
    }

    func testEnqueueDeduplicatesOnAllThreeFields() throws {
        let defaults = TestCharts.isolatedDefaults()
        let outbox = ChartReplacementOutbox(defaults: defaults)
        try outbox.enqueue(oldHash: old, newHash: newer, accountId: "A")
        try outbox.enqueue(oldHash: old, newHash: newer, accountId: "A")
        XCTAssertEqual(try outbox.pending().count, 1, "同一账号同一对不重复")
        try outbox.enqueue(oldHash: old, newHash: newer, accountId: "B")
        try outbox.enqueue(oldHash: old, newHash: newer, accountId: nil)
        XCTAssertEqual(try outbox.pending().count, 3,
                       "同设备换账号后,同一对替换在不同账号 / 未登录下各算一条")
    }

    func testLiveClientMapsRateLimitedWithRetryAfterHeader() {
        let limited = LiveAPIClient.apiError(
            for: "RATE_LIMITED", message: "请求太频繁", requestId: "rid", retryAfterHeader: "7")
        XCTAssertEqual(APIError.rateLimitRetryAfterSeconds(limited), 7)
        XCTAssertTrue(APIError.isRateLimited(limited))
        // 头缺失 / HTTP-date(非整数)→ nil,不猜一个数
        XCTAssertNil(APIError.rateLimitRetryAfterSeconds(LiveAPIClient.apiError(
            for: "RATE_LIMITED", message: "", requestId: nil, retryAfterHeader: nil)))
        XCTAssertNil(APIError.rateLimitRetryAfterSeconds(LiveAPIClient.apiError(
            for: "RATE_LIMITED", message: "", requestId: nil,
            retryAfterHeader: "Wed, 21 Oct 2015 07:28:00 GMT")))
        // 其它错误码不受影响
        XCTAssertTrue(APIError.isQuotaExceeded(LiveAPIClient.apiError(
            for: "QUOTA_EXCEEDED", message: "", requestId: nil, retryAfterHeader: "7")))
    }
}
