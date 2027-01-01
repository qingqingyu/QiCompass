import SwiftData
import XCTest
@testable import QiCompass

/// TASK-49.3「看别人的盘」弹层:排盘 + 存档,只换正在看的盘。
///
/// - 换到别人后:没有新 link;自己的 link / 解读 / 权益都没变;没有改绑请求
/// - 称呼为空:拦下,没有网络请求;超过 20 字被截断
/// - 填的就是自己的盘:回到自己;填的是正在看的人:只改称呼
/// - 排盘失败:正在看的盘不变,弹层留着可重试
/// - 看别人时跑一次 `SyncManager.push()`:上传内容里没有这张盘
@MainActor
final class ViewOtherChartFlowTests: XCTestCase {

    private var container: ModelContainer!
    private var context: ModelContext!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var interpretStore: InterpretationCacheStore!
    private var entitlementStore: EntitlementStore!
    private var api: SyncRecordingAPIClient!
    private var orchestrator: DeepAnalysisOrchestrator!

    private let own = String(repeating: "a", count: 64)
    private let mom = String(repeating: "b", count: 64)
    private let dad = String(repeating: "d", count: 64)

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        context = container.mainContext
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        interpretStore = InterpretationCacheStore(context: context)
        entitlementStore = EntitlementStore(modelContext: context)
        api = SyncRecordingAPIClient()
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: api), cacheStore: interpretStore)
        orchestrator = DeepAnalysisOrchestrator(
            apiClient: api, chartStore: chartStore, interpretStore: interpretStore,
            counter: DailyReadCounter.makeIsolatedForTesting(), interpretationReader: reader,
            userLinkStore: linkStore)
        // VM 写记录走 .standard(页面同款)
        UserDefaults.standard.removeObject(forKey: ViewedChartPersistence.key)
        PurchasedChartNames.clear()
    }

    override func tearDownWithError() throws {
        UserDefaults.standard.removeObject(forKey: ViewedChartPersistence.key)
        PurchasedChartNames.clear()
        TestCharts.removeIsolatedSuites()
        orchestrator = nil
        api = nil
        entitlementStore = nil
        interpretStore = nil
        linkStore = nil
        chartStore = nil
        // 容器留到下一个 setUp 替换(挂起任务恢复时在已释放的 context 上 fetch 会 SIGTRAP)
        try super.tearDownWithError()
    }

    // MARK: - 夹具

    private func seedOwnChart() throws {
        try TestCharts.archive(own, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
    }

    /// 自己的盘上有一笔深度解析购买(断言「看别人不动权益」用;与 BirthEditFlowTests 同款夹具)。
    private func seedOwnDeepPurchase() throws {
        context.insert(Entitlement(
            transactionId: "deep_tx", productId: "sku", contentHash: own,
            module: EntitlementModule.baziDeep, userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now, isActive: true))
        try context.save()
    }

    private func entitlementHashes() throws -> [String: String] {
        let rows = try context.fetch(FetchDescriptor<Entitlement>())
        return Dictionary(rows.map { ($0.transactionId, $0.contentHash) },
                          uniquingKeysWith: { first, _ in first })
    }

    /// 填好的表单(自定义地点,不依赖城市库)。
    private func makeForm(alias: String) -> DeepAnalysisViewModel {
        let form = DeepAnalysisViewModel(orchestrator: orchestrator, entitlementStore: entitlementStore)
        form.alias = alias
        form.gender = "female"
        form.birthDate = Date(timeIntervalSince1970: 0)
        form.birthTime = Date(timeIntervalSince1970: 14 * 3600 + 30 * 60)
        form.birthTimePicked = true
        form.hourKnown = true
        form.selectedPlace = .custom(longitude: 116.4, timezone: "Asia/Shanghai")
        return form
    }

    /// VM 的 init 会把 `form.alias` 清空(`validateForm()` 不检查称呼,而表单默认「我自己」),
    /// 称呼要在建好 VM 之后再填——与页面一致(用户在弹层里输入)。
    private func makeVM(alias: String) -> ViewOtherChartViewModel {
        let vm = ViewOtherChartViewModel(
            form: makeForm(alias: ""), orchestrator: orchestrator, linkStore: linkStore)
        vm.form.alias = alias
        return vm
    }

    private func allLinks() throws -> [UserSnapshotLink] {
        try context.fetch(FetchDescriptor<UserSnapshotLink>())
    }
    private func ownReadingCount() throws -> Int {
        try interpretStore.count(contentHash: own)
    }

    /// 跑一次提交并断言成功回调被调用了一次。
    private func submitExpectingSwitch(_ vm: ViewOtherChartViewModel) async {
        var switched = 0
        vm.onSwitched = { switched += 1 }
        await vm.submit()
        XCTAssertEqual(vm.phase, .idle, "提交应成功")
        XCTAssertEqual(switched, 1, "成功应通知宿主关弹层跳深度页")
    }

    // MARK: - 换到别人

    func testSubmitToAnotherPerson_RecordsLocallyAndNeverCreatesALink() async throws {
        try seedOwnChart()
        context.insert(InterpretationCache(
            contentHash: own, module: "m0_structure", promptVersion: 1, language: "zh",
            provider: "anthropic", model: "m", interpretation: "自己的 M0", generatedAt: .now))
        try seedOwnDeepPurchase()
        await api.setCalculateResponses([TestCharts.response(contentHash: mom)])

        let vm = makeVM(alias: "妈妈")
        await submitExpectingSwitch(vm)

        // 正在看妈妈(本机记录),她的盘已存档
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: mom, alias: "妈妈"))
        XCTAssertNotNil(try chartStore.get(contentHash: mom))
        // 没有新 link;自己的 link / 解读 / 权益都没变;没有改绑请求
        XCTAssertEqual(try allLinks().map(\.snapshotHash), [own])
        XCTAssertEqual(try ownReadingCount(), 1)
        XCTAssertEqual(try entitlementHashes(), ["deep_tx": own], "自己买过的命书还挂在自己的盘上")
        let rebindEvents = await api.rebindEvents
        XCTAssertTrue(rebindEvents.allSatisfy { if case .calculate = $0 { return true }; return false },
                      "只排一次盘,不发任何改绑请求: \(rebindEvents)")
    }

    func testSubmitToAnotherPerson_DoesNotPushTheChartToTheCloud() async throws {
        try seedOwnChart()
        await api.setCalculateResponses([TestCharts.response(contentHash: mom)])
        let vm = makeVM(alias: "妈妈")
        await submitExpectingSwitch(vm)

        let defaults = TestCharts.isolatedDefaults()
        let manager = SyncManager(
            apiClient: api, auth: SyncAuthStub(isLoggedIn: true),
            modelContext: context, defaults: defaults, currentAccountId: { "u" })
        await manager.push()

        let events = await api.events
        XCTAssertEqual(events, [.push(charts: 1)], "只上传自己的一张盘;别人的盘不上云")
    }

    // MARK: - 称呼

    func testEmptyAlias_IsBlockedBeforeAnyNetworkRequest() async throws {
        try seedOwnChart()
        let vm = makeVM(alias: "   ")
        var switched = 0
        vm.onSwitched = { switched += 1 }
        await vm.submit()

        XCTAssertEqual(vm.phase, .idle)
        XCTAssertEqual(switched, 0)
        guard case .formInvalid(let errors) = vm.form.state else {
            return XCTFail("称呼为空应落在表单错误态,实际 \(vm.form.state)")
        }
        XCTAssertEqual(errors.first, L10n.ViewOther.nameEmpty)
        let events = await api.rebindEvents
        XCTAssertTrue(events.isEmpty, "称呼为空不得排盘")
        XCTAssertNil(ViewedChartPersistence.load(from: .standard), "正在看的盘不变")
    }

    func testAlias_IsTrimmedAndClampedToTwentyCharacters() async throws {
        try seedOwnChart()
        await api.setCalculateResponses([TestCharts.response(contentHash: mom)])
        XCTAssertEqual(ViewOtherChartViewModel.normalizedAlias("  妈妈 "), "妈妈")
        let twenty = String(repeating: "妈", count: 20)
        XCTAssertEqual(ViewOtherChartViewModel.normalizedAlias("  " + String(repeating: "妈", count: 25) + " "), twenty)
        XCTAssertEqual(ViewOtherChartViewModel.clampedWhileTyping(String(repeating: "妈", count: 21)), twenty)

        let vm = makeVM(alias: String(repeating: "妈", count: 25))
        await submitExpectingSwitch(vm)
        XCTAssertEqual(ViewedChartPersistence.load(from: .standard)?.alias.count, 20, "落库的称呼被截到 20 字")
    }

    // MARK: - 自己的盘 / 正在看的人

    func testSubmittingYourOwnChart_ReturnsToYourOwnChart() async throws {
        try seedOwnChart()
        try ViewedChartPersistence.save(.init(contentHash: dad, alias: "爸爸"))
        try TestCharts.archive(dad, in: chartStore)
        await api.setCalculateResponses([TestCharts.response(contentHash: own)])
        let returned = NotificationCounter()
        let token = NotificationCenter.default.addObserver(
            forName: .returnedToOwnChart, object: nil, queue: nil
        ) { _ in returned.count += 1 }
        defer { NotificationCenter.default.removeObserver(token) }

        let vm = makeVM(alias: "我自己")
        await submitExpectingSwitch(vm)

        XCTAssertNil(ViewedChartPersistence.load(from: .standard), "填的就是自己 → 回到自己")
        XCTAssertEqual(returned.count, 1)
        XCTAssertEqual(try allLinks().map(\.snapshotHash), [own])
    }

    func testSubmittingThePersonAlreadyViewed_OnlyRenames() async throws {
        try seedOwnChart()
        try TestCharts.archive(mom, in: chartStore)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        await api.setCalculateResponses([TestCharts.response(contentHash: mom)])

        let vm = makeVM(alias: "母亲")
        await submitExpectingSwitch(vm)

        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: mom, alias: "母亲"), "同一个人再填一次 = 只改称呼")
        XCTAssertEqual(try allLinks().map(\.snapshotHash), [own])
    }

    // MARK: - 失败

    func testCalculateFailure_KeepsTheCurrentChartAndLeavesTheSheetRetryable() async throws {
        try seedOwnChart()
        try TestCharts.archive(dad, in: chartStore)
        try ViewedChartPersistence.save(.init(contentHash: dad, alias: "爸爸"))
        // 没有脚本化应答:排盘端点抛错
        let vm = makeVM(alias: "妈妈")
        var switched = 0
        vm.onSwitched = { switched += 1 }
        await vm.submit()

        XCTAssertEqual(vm.phase, .failed(L10n.EditBirth.errorSubmit), "弹层留着、可重试")
        XCTAssertEqual(switched, 0)
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: dad, alias: "爸爸"), "正在看的盘不变")
        XCTAssertNil(try chartStore.get(contentHash: mom), "失败的排盘不落档")
        XCTAssertNotNil(try chartStore.get(contentHash: dad), "正在看的盘还在")
        XCTAssertEqual(try allLinks().map(\.snapshotHash), [own])

        // 可重试:同一个弹层再点一次排盘,这次排盘端点有应答 → 成功换过去
        await api.setCalculateResponses([TestCharts.response(contentHash: mom)])
        await submitExpectingSwitch(vm)
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: mom, alias: "妈妈"))
        XCTAssertEqual(try allLinks().map(\.snapshotHash), [own])
    }

    func testInit_ClearsTheFormDefaultAlias() {
        // 新建 VM 时表单称呼被清空(夹具 makeVM 在 init 后才填回,页面也是用户后输入)
        let vm = ViewOtherChartViewModel(
            form: makeForm(alias: "我自己"), orchestrator: orchestrator, linkStore: linkStore)
        XCTAssertEqual(vm.form.alias, "", "打开弹层时称呼必须为空,否则 validateForm 放行一个叫「我自己」的别人")
    }

    // MARK: - 预填(49.4「不是填错」用)

    func testPrefill_CopiesBirthDetailsButNotTheAlias() {
        let source = makeForm(alias: "填错的称呼")
        source.hourKnown = false
        source.lateNightChoice = .yes
        let target = makeForm(alias: "旧称呼")
        ViewOtherChartViewModel.prefill(from: source, into: target)
        XCTAssertEqual(target.gender, source.gender)
        XCTAssertEqual(target.birthDate, source.birthDate)
        XCTAssertEqual(target.birthTime, source.birthTime)
        XCTAssertEqual(target.birthTimePicked, source.birthTimePicked)
        XCTAssertEqual(target.hourKnown, false)
        XCTAssertEqual(target.lateNightChoice, .yes)
        XCTAssertEqual(target.selectedPlace, source.selectedPlace)
        XCTAssertEqual(target.ziHourRule, source.ziHourRule)
        XCTAssertEqual(target.alias, "旧称呼", "称呼不拷")
    }
}

private final class NotificationCounter: @unchecked Sendable {
    var count = 0
}
