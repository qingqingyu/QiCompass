import SwiftData
import SwiftUI
import UIKit
import XCTest
@testable import QiCompass

/// TASK-49.2:三页改用 `CurrentChartResolver` 取盘 + 顶上一行 + 换回我的盘。
///
/// - 今日 VM:换盘后旧管线 / 旧解读 / 静默重试的结果都不落地,也不扣次数
/// - 今日页:不在屏幕上时换盘不发请求,再进页面才发;只改名不重新加载
/// - 深度页:从失败态换到另一张盘不残留上一张盘的章节;看别人时出口回到自己的盘,
///   用户自己的 link 不变;重置命盘后不停在旧盘
/// - 「我的」页:命主块信息的判定(看别人用记录里的盘、不建 link;找不到不拿自己的冒充)
///
/// 页面用例真的加载整页,取盘与配额走 `UserDefaults.standard`:setUp / tearDown 清掉。
@MainActor
final class ViewedChartPageTests: XCTestCase {

    private var container: ModelContainer!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var api: GatedDailyAPIClient!
    private var counter: DailyReadCounter!
    private var dailyVM: DailyFortuneViewModel!
    private var window: UIWindow?
    private var savedOnboarding: Bool = false

    private let own = String(repeating: "a", count: 64)
    private let mom = String(repeating: "b", count: 64)
    private let dad = String(repeating: "d", count: 64)

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        let context = container.mainContext
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        api = GatedDailyAPIClient()
        let interpretStore = InterpretationCacheStore(context: context)
        let dailyStore = DailyFortuneSnapshotStore(context: context)
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: api),
            cacheStore: interpretStore
        )
        // 每用例只建一个 counter(工厂约束);整页用例用的是 AppEnvironment 自己的 .standard 池
        counter = DailyReadCounter.makeIsolatedForTesting()
        let orchestrator = DailyFortuneOrchestrator(
            apiClient: api, dailyStore: dailyStore, interpretStore: interpretStore,
            chartStore: chartStore, counter: counter, interpretationReader: reader)
        dailyVM = DailyFortuneViewModel(
            orchestrator: orchestrator, chartStore: chartStore, dailyStore: dailyStore)
        clearStandardState()
        savedOnboarding = UserDefaults.standard.bool(forKey: "hasSeenOnboarding")
    }

    override func tearDownWithError() throws {
        // 挂起的 interpret 按取消放行(深度页冷启动回填会起 M0 链);actor 方法要 await,
        // 用例已结束,fire-and-forget 即可,替身被任务强持有
        if let api {
            Task { await api.releaseInterpret(with: CancellationError()) }
        }
        window?.isHidden = true
        window = nil
        dailyVM = nil
        UserDefaults.standard.set(savedOnboarding, forKey: "hasSeenOnboarding")
        clearStandardState()
        api = nil
        counter = nil
        // 容器不在 tearDown 立刻释放:页面用例的 VM 可能还有挂起的 hydrate / 链任务,容器先死
        // 它们恢复时在已释放的 ModelContext 上 fetch → SIGTRAP(SwiftData 容器保活坑)。
        // 下一个用例的 setUp 替换它时才释放,那时早已跑完
        try super.tearDownWithError()
    }

    /// 页面用例的记录与配额走 .standard(与其它用例 / 真机状态互不串扰)。
    private func clearStandardState() {
        UserDefaults.standard.removeObject(forKey: ViewedChartPersistence.key)
        PurchasedChartNames.clear()
        // 整页用例经 AppEnvironment 扣的是 .standard 的每日次数池(10 次/天,按日期 key),
        // 不清的话一天跑三轮页面用例就达限、自动解读不再发起 → 假红
        let day = Self.counterDayKey(Date())
        let suffix = "_read_count_\(day)"
        for key in UserDefaults.standard.dictionaryRepresentation().keys
        where key == "daily_read_count_\(day)" || key.hasSuffix(suffix) {
            UserDefaults.standard.removeObject(forKey: key)
        }
    }

    /// 与 `DailyReadCounter.dayKey` 同口径(本地日期 yyyy-MM-dd)。
    private static func counterDayKey(_ date: Date) -> String {
        let c = Calendar.autoupdatingCurrent.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", c.year ?? 0, c.month ?? 0, c.day ?? 0)
    }

    // MARK: - 夹具

    /// 自己的盘(有 link)+ 妈妈的盘(无 link)。
    private func seedOwnAndMom() throws {
        try TestCharts.archive(own, in: chartStore)
        try TestCharts.archive(mom, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
    }

    private func makeEnv() -> AppEnvironment {
        AppEnvironment(modelContainer: container, apiClient: api, useMockClient: false)
    }

    /// 挂到一个 393×852 的窗口上。
    private func host<V: View>(_ view: V, env: AppEnvironment) {
        let host = UIHostingController(
            rootView: view.environmentObject(env).modelContainer(container))
        let window = UIWindow(frame: CGRect(origin: .zero, size: CGSize(width: 393, height: 852)))
        self.window = window
        window.rootViewController = host
        window.makeKeyAndVisible()
        host.view.frame = window.bounds
        host.view.layoutIfNeeded()
    }

    /// 让页面离开屏幕(换掉根控制器 → onDisappear / .task 取消),再回来。
    private func leaveScreen() async {
        window?.rootViewController = UIViewController()
        try? await Task.sleep(nanoseconds: 200_000_000)
    }
    private func returnToScreen<V: View>(_ view: V, env: AppEnvironment) {
        let host = UIHostingController(
            rootView: view.environmentObject(env).modelContainer(container))
        window?.rootViewController = host
        host.view.frame = window?.bounds ?? .zero
        host.view.layoutIfNeeded()
    }

    /// 轮询等待条件成立(页面 .task / 管线落地都是异步的);超时返回 false 由用例断言。
    private func waitUntil(
        timeout: TimeInterval = 3, _ condition: @MainActor () async -> Bool
    ) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if await condition() { return true }
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
        return await condition()
    }

    /// 深度页用例收尾:作废在飞的链 / hydrate(推进世代号),放行闸住的 interpret,等它们
    /// 按世代失配自弃——必须在容器还活着时做完(见 tearDown 注释)。
    private func windDown(_ vm: DeepAnalysisViewModel) async {
        vm.reset()
        await api.releaseInterpret(with: CancellationError())
        try? await Task.sleep(nanoseconds: 400_000_000)
    }

    private func interpretCount() async -> Int { await api.interpretCallCount() }
    private func dailyCount() async -> Int { await api.dailyFortuneCallCount() }
    private func displayBirthDatetime(_ hash: String) throws -> String? {
        try chartStore.get(contentHash: hash)?.archivedDisplayRequest.birthDatetime
    }
    /// 整页用例的配额读 AppEnvironment 自己的 counter。
    private func pageConsumed(_ env: AppEnvironment) -> Int {
        env.dailyReadCounter.moduleConsumed("daily_fortune")
    }

    private func allCharts() throws -> [ChartSnapshot] {
        try container.mainContext.fetch(FetchDescriptor<ChartSnapshot>())
    }
    private func ownLinks() throws -> [UserSnapshotLink] {
        try linkStore.list(userId: UserIdentity.currentUserId)
    }

    // MARK: - 今日 VM:换盘

    func testResetForChartChange_CancelsInFlightInterpretationAndRefundsTheRead() async throws {
        try seedOwnAndMom()
        await api.holdInterpret()
        dailyVM.onAppear(currentChartHash: own, ziHourRule: "zi_next_day")
        // 阶段 1 本地即完成,自动解读在飞(扣了 1 次)
        let inFlight = await waitUntil { await self.interpretCount() == 1 }
        XCTAssertTrue(inFlight, "自动解读应已发起")
        XCTAssertEqual(counter.moduleConsumed("daily_fortune"), 1, "解读在飞 = 次数已扣")

        dailyVM.resetForChartChange()

        // 取消在飞的解读:不落地、不写快照、次数退回
        let settled = await waitUntil { self.counter.moduleConsumed("daily_fortune") == 0 }
        XCTAssertTrue(settled, "取消的解读要退次数")
        XCTAssertEqual(dailyVM.state, .empty, "换盘后旧盘的解读结果不得写到当前盘")
        XCTAssertNil(dailyVM.askChartPayload)
        let stored = try container.mainContext.fetch(FetchDescriptor<DailyFortuneSnapshot>())
        XCTAssertTrue(stored.allSatisfy { $0.interpretation.isEmpty }, "旧盘的解读不得落进快照")

        // 新盘正常加载(新的管线重新扣次数)
        dailyVM.onAppear(currentChartHash: mom, ziHourRule: "zi_next_day")
        let landed = await waitUntil { self.dailyVM.isReady }
        XCTAssertTrue(landed)
        XCTAssertEqual(counter.moduleConsumed("daily_fortune"), 1)
        let afterMom = await interpretCount()
        XCTAssertEqual(afterMom, 2, "新盘自己发了一次解读")
    }

    func testResetForChartChange_DropsAResultThatArrivesDespiteCancellation() async throws {
        // 竞态另一头:响应已经回来、取消没拦住——VM 侧按 Task.isCancelled 自弃,页面不写旧盘内容
        try seedOwnAndMom()
        await api.holdInterpret()
        dailyVM.onAppear(currentChartHash: own, ziHourRule: "zi_next_day")
        _ = await waitUntil { await self.interpretCount() == 1 }
        dailyVM.resetForChartChange()
        await api.releaseInterpret(with: nil)   // 成功结果照样回来
        try await Task.sleep(nanoseconds: 400_000_000)
        XCTAssertEqual(dailyVM.state, .empty, "取消后的迟到结果不得落到页面上")
        XCTAssertNil(dailyVM.askChartPayload)
    }

    func testResetForChartChange_CancelsScheduledSilentRetry() async throws {
        try seedOwnAndMom()
        dailyVM.silentRetryDelay = 0.15
        // 第一次解读失败 → 自动安排一次静默重试
        await api.setNextInterpretError(APIError.backendError(code: "TEST", message: "boom", requestId: nil))
        dailyVM.onAppear(currentChartHash: own, ziHourRule: "zi_next_day")
        let failed = await waitUntil { self.dailyVM.isSilentRetrying }
        XCTAssertTrue(failed, "自动解读失败后应进入静默重试")
        let afterFailure = await interpretCount()
        XCTAssertEqual(afterFailure, 1)

        // 重试还没发出就换盘:调度作废
        dailyVM.resetForChartChange()
        XCTAssertFalse(dailyVM.isSilentRetrying)
        try await Task.sleep(nanoseconds: 500_000_000)
        let afterSwitch = await interpretCount()
        XCTAssertEqual(afterSwitch, 1, "换盘后旧盘的静默重试不得再发请求")
        XCTAssertEqual(dailyVM.state, .empty)
    }

    func testResetForChartChange_ClearsStaleFlagsWithoutRequests() async throws {
        try seedOwnAndMom()
        dailyVM.isOffline = true
        dailyVM.state = .ready(GatedDailyAPIClient.dailyFixture, .okFree(text: "旧", cached: false), .now)
        dailyVM.resetForChartChange()
        XCTAssertEqual(dailyVM.state, .empty)
        XCTAssertFalse(dailyVM.isOffline)
        XCTAssertNil(dailyVM.askChartPayload)
        let daily = await dailyCount(), interpret = await interpretCount()
        XCTAssertEqual([daily, interpret], [0, 0], "resetForChartChange 自己不发请求")
    }

    // MARK: - 今日页:不在屏幕上换盘 / 只改名

    func testDailyPage_ChangeWhileOffScreenDoesNotReloadUntilReappear() async throws {
        try seedOwnAndMom()
        let env = makeEnv()
        host(DailyFortuneView(), env: env)
        let firstLoad = await waitUntil { await self.interpretCount() == 1 }
        XCTAssertTrue(firstLoad, "进页面应加载自己的盘并发起解读")
        let firstHashes = await api.dailyChartHashes()
        XCTAssertEqual(firstHashes, [own])
        XCTAssertEqual(pageConsumed(env), 1)

        // 离开屏幕,然后换成看妈妈
        await leaveScreen()
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        try await Task.sleep(nanoseconds: 600_000_000)
        let offScreenDaily = await dailyCount(), offScreenInterpret = await interpretCount()
        XCTAssertEqual([offScreenDaily, offScreenInterpret], [1, 1],
                       "页面不在屏幕上换盘不得发请求(否则白扣一次解读)")

        // 回到屏幕:这时才加载,而且加载的是妈妈的盘
        returnToScreen(DailyFortuneView(), env: env)
        let reloaded = await waitUntil { await self.interpretCount() == 2 }
        XCTAssertTrue(reloaded, "再进页面应加载新盘")
        let hashesAfter = await api.dailyChartHashes()
        XCTAssertEqual(hashesAfter.last, mom)
        XCTAssertEqual(pageConsumed(env), 2, "两次加载各扣一次,离屏那次不扣")
    }

    /// 上一条把 rootViewController 换掉 = 销毁页面(状态与 onReceive 订阅一起没了,通知
    /// 根本收不到),锁不住 `isOnScreen` 守卫。真实场景是 TabView 切页签:视图保留、
    /// `.task` 取消、onDisappear 触发、通知照收——重载必须由守卫挡住,回到页签才发。
    func testDailyPage_ChangeWhileOnAnotherTabDoesNotReloadUntilBack() async throws {
        try seedOwnAndMom()
        let env = makeEnv()
        let selection = TabSelection()
        host(TabHost(selection: selection), env: env)
        let firstLoad = await waitUntil { await self.interpretCount() == 1 }
        XCTAssertTrue(firstLoad, "进今日页签应加载自己的盘并发起解读")

        // 切到别的页签:页面实例还在,只是离开屏幕;然后换成看妈妈
        selection.tab = 1
        try await Task.sleep(nanoseconds: 400_000_000)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        try await Task.sleep(nanoseconds: 600_000_000)
        let offTabDaily = await dailyCount(), offTabInterpret = await interpretCount()
        XCTAssertEqual([offTabDaily, offTabInterpret], [1, 1],
                       "视图还在、只是不在屏幕上:换盘不得发请求(否则白扣一次解读)")

        // 切回今日页签:.task 重跑,这时才加载,而且加载的是妈妈的盘
        selection.tab = 0
        let reloaded = await waitUntil { await self.interpretCount() == 2 }
        XCTAssertTrue(reloaded, "回到页签应加载新盘")
        let hashes = await api.dailyChartHashes()
        XCTAssertEqual(hashes.last, mom)
        XCTAssertEqual(pageConsumed(env), 2, "两次加载各扣一次,离开页签那次不扣")
    }

    func testDailyPage_RenameOnlyUpdatesWithoutReload() async throws {
        try seedOwnAndMom()
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        let env = makeEnv()
        host(DailyFortuneView(), env: env)
        let loaded = await waitUntil { await self.interpretCount() == 1 }
        XCTAssertTrue(loaded)
        let momHashes = await api.dailyChartHashes()
        XCTAssertEqual(momHashes, [mom], "看别人时加载的是别人的盘")

        try ViewedChartPersistence.rename(to: "母亲")
        try await Task.sleep(nanoseconds: 600_000_000)
        let daily = await dailyCount(), interpret = await interpretCount()
        XCTAssertEqual([daily, interpret], [1, 1], "只改名不重新加载")
    }

    /// 深度页只改名(hash 不变):顶上一行跟着改,但不重跑 `loadArchivedChart`——那会
    /// 触发 hydrate(health 往返 + 回填)与自动续链,改个称呼不该让命书在后台接着写、
    /// 扣当日次数(任务书 49.2 深度页第 4 条)。hydrate 的回填必打 health,拿它当探针。
    func testDeepPage_RenameOnlyUpdatesIdentityWithoutReload() async throws {
        try seedOwnAndMom()
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        await api.holdInterpret()   // 冷启动回填收尾后自动起链:闸在 interpret 上
        let env = makeEnv()
        let vm = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        host(DeepAnalysisView(vm: vm), env: env)
        // 第一次 interpret 发出 = 冷启动 hydrate 已收尾并起了链
        let chained = await waitUntil { await self.interpretCount() == 1 }
        XCTAssertTrue(chained, "冷启动回填后应自动起链")
        let healthBefore = await api.healthCallCount()

        try ViewedChartPersistence.rename(to: "母亲")
        try await Task.sleep(nanoseconds: 600_000_000)
        let healthAfter = await api.healthCallCount()
        XCTAssertEqual(healthAfter, healthBefore,
                       "只改名不得重跑 loadArchivedChart(hydrate 会再打 health)")
        XCTAssertEqual(vm.lastRequest?.birthDatetime, try displayBirthDatetime(mom), "盘没变")
        await windDown(vm)
    }

    // MARK: - 深度页(注入 VM,拿同一个 VM 断状态)

    func testDeepPage_FromFailedStateToAnotherChartKeepsNoOldChapters() async throws {
        // 失败态只在自己的盘出问题时出现:记录指向坏盘时 resolver 会自清回到自己,
        // 页面到不了失败态;自己的盘 payload 损坏则是页面自己 decode 失败
        try seedOwnAndMom()
        try TestCharts.archive(dad, in: chartStore)
        await api.holdInterpret()   // 冷启动回填会起 M0 链:闸住,不让章节解析噪音进来
        let env = makeEnv()
        let vm = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        host(DeepAnalysisView(vm: vm), env: env)
        let ready = await waitUntil { vm.isReady }
        XCTAssertTrue(ready)
        // 上一张盘的章节(看过之后留下的;hydrate 回填后手工种一片)
        vm.moduleStates[.m0] = .ok(text: "旧正文", cached: false)

        // 自己的盘存档损坏 → 页面重取 → 失败态;失败时必须先 reset(旧章节随之清掉)
        try XCTUnwrap(chartStore.get(contentHash: own)).payload = Data("garbage".utf8)
        try container.mainContext.save()
        NotificationCenter.default.post(name: .primaryChartReplaced, object: nil)
        let failed = await waitUntil { vm.isChartFailed }
        XCTAssertTrue(failed, "自己的盘解不开应落失败态")
        XCTAssertTrue(vm.moduleStates.isEmpty, "失败态不得留着上一张盘的章节")

        // 换到爸爸:页面经通知重新取盘,显示的是爸爸,章节从零开始
        try ViewedChartPersistence.save(.init(contentHash: dad, alias: "爸爸"))
        let dadReady = await waitUntil { vm.isReady }
        XCTAssertTrue(dadReady)
        XCTAssertEqual(vm.lastRequest?.birthDatetime, try displayBirthDatetime(dad))
        XCTAssertFalse(vm.moduleStates.values.contains(.ok(text: "旧正文", cached: false)),
                       "换盘后不得残留上一张盘的章节正文")
        await windDown(vm)
    }

    func testDeepPage_ViewingOtherThenBackToOwnLoadsOwnAndKeepsLink() async throws {
        try seedOwnAndMom()
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        await api.holdInterpret()
        let env = makeEnv()
        let vm = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        host(DeepAnalysisView(vm: vm), env: env)
        let momReady = await waitUntil { vm.isReady }
        XCTAssertTrue(momReady)
        XCTAssertEqual(vm.lastRequest?.birthDatetime, try displayBirthDatetime(mom))

        // 出口(四个出口同一个函数):回到自己的盘
        let current = try XCTUnwrap(env.currentChartResolver.resolve())
        XCTAssertEqual(current.otherAlias, "妈妈")
        let returned = NotificationCounter()
        let token = NotificationCenter.default.addObserver(
            forName: .returnedToOwnChart, object: nil, queue: nil
        ) { _ in returned.count += 1 }
        defer { NotificationCenter.default.removeObserver(token) }
        DeepAnalysisView.backToOwnOrForm(vm: vm, currentChart: current)
        XCTAssertEqual(returned.count, 1)
        XCTAssertNil(ViewedChartPersistence.load(from: .standard))

        let ownBirth = try displayBirthDatetime(own)
        let ownReady = await waitUntil { vm.isReady && vm.lastRequest?.birthDatetime == ownBirth }
        XCTAssertTrue(ownReady, "换回后页面显示自己的盘")
        XCTAssertEqual(try linkStore.latestLink()?.snapshotHash, own, "用户自己的 link 不变")
        XCTAssertEqual(try ownLinks().map(\.snapshotHash), [own])
        await windDown(vm)
    }

    func testBackToOwnOrForm_OwnChartResetsVMAndDoesNotPostReturned() async throws {
        try seedOwnAndMom()
        await api.holdInterpret()
        let env = makeEnv()
        let vm = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        host(DeepAnalysisView(vm: vm), env: env)
        let loaded = await waitUntil { vm.isReady }
        XCTAssertTrue(loaded)

        let posted = NotificationCounter()
        let token = NotificationCenter.default.addObserver(
            forName: .returnedToOwnChart, object: nil, queue: nil
        ) { _ in posted.count += 1 }
        defer { NotificationCenter.default.removeObserver(token) }
        let current = try XCTUnwrap(env.currentChartResolver.resolve())
        XCTAssertEqual(current.owner, .own)
        DeepAnalysisView.backToOwnOrForm(vm: vm, currentChart: current)

        XCTAssertEqual(posted.count, 0, "看自己时出口是回表单,不是「换回」")
        XCTAssertEqual(vm.state, .empty, "看自己时回排盘表单(原来的 vm.reset())")
        await windDown(vm)
    }

    func testDeepPage_ResetClearsTheOldChartInsteadOfShowingIt() async throws {
        try seedOwnAndMom()
        await api.holdInterpret()
        UserDefaults.standard.set(true, forKey: "hasSeenOnboarding")
        let env = makeEnv()
        let vm = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        host(DeepAnalysisView(vm: vm), env: env)
        let loaded = await waitUntil { vm.isReady }
        XCTAssertTrue(loaded)

        UserDefaults.standard.set(false, forKey: "hasSeenOnboarding")
        let cleared = await waitUntil { vm.state == .empty }
        XCTAssertTrue(cleared, "重置命盘后深度页不得停在旧盘上")
        await windDown(vm)
    }

    // MARK: - 已购归属(TASK-49.5)

    private func seedDeepPurchase(_ hash: String) throws {
        container.mainContext.insert(Entitlement(
            transactionId: "deep_tx", productId: "sku", contentHash: hash,
            module: EntitlementModule.baziDeep, userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now, isActive: true))
        try container.mainContext.save()
    }

    func testDeepPage_RecordsTheNameWhenTheViewedChartAlreadyHasADeepPurchase() async throws {
        try seedOwnAndMom()
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))
        try seedDeepPurchase(mom)
        await api.holdInterpret()
        let env = makeEnv()
        let vm = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        host(DeepAnalysisView(vm: vm), env: env)
        let loaded = await waitUntil { vm.isReady }
        XCTAssertTrue(loaded)
        let recorded = await waitUntil { PurchasedChartNames.all()[self.mom] == "妈妈" }
        XCTAssertTrue(recorded, "打开已购的别人的盘要记下称呼(「已购」归属行用)")
        await windDown(vm)
    }

    func testRecordViewedAlias_OnlyForTheChartBeingViewed() {
        PurchasedChartNames.recordViewedAlias(nil, for: mom)
        XCTAssertNil(PurchasedChartNames.all()[mom], "没在看别人:不记")
        PurchasedChartNames.recordViewedAlias(
            CurrentChart(contentHash: mom, owner: .own, ownHash: mom), for: mom)
        XCTAssertNil(PurchasedChartNames.all()[mom], "看自己:不记")
        PurchasedChartNames.recordViewedAlias(
            CurrentChart(contentHash: mom, owner: .other(alias: "妈妈"), ownHash: own), for: dad)
        XCTAssertNil(PurchasedChartNames.all()[dad], "hash 对不上正在看的盘:不记")
        PurchasedChartNames.recordViewedAlias(
            CurrentChart(contentHash: mom, owner: .other(alias: "妈妈"), ownHash: own), for: mom)
        XCTAssertEqual(PurchasedChartNames.all()[mom], "妈妈")
    }

    func testPurchaseOwner_FourCasesInOrder() throws {
        try seedOwnAndMom()
        try TestCharts.archive(dad, in: chartStore)
        let links = try ownLinks()
        let charts = try allCharts()
        let viewingMom = CurrentChart(contentHash: mom, owner: .other(alias: "妈妈"), ownHash: own)
        // ① 自己的盘(有 link)
        XCTAssertEqual(ProfileView.purchaseOwner(
            contentHash: own, module: EntitlementModule.baziDeep, current: viewingMom,
            snapshotLinks: links, chartSnapshots: charts, names: [:]), .own)
        // ② 正在看的人
        XCTAssertEqual(ProfileView.purchaseOwner(
            contentHash: mom, module: EntitlementModule.baziDeep, current: viewingMom,
            snapshotLinks: links, chartSnapshots: charts, names: [:]), .named(alias: "妈妈"))
        // ② 名字表里有的别人(现在没在看)
        XCTAssertEqual(ProfileView.purchaseOwner(
            contentHash: dad, module: EntitlementModule.baziDeep, current: viewingMom,
            snapshotLinks: links, chartSnapshots: charts, names: [dad: "爸爸"]), .named(alias: "爸爸"))
        // ③ 本机有盘、没名字 → 出生日期
        let dated = ProfileView.purchaseOwner(
            contentHash: dad, module: EntitlementModule.baziDeep, current: viewingMom,
            snapshotLinks: links, chartSnapshots: charts, names: [:])
        guard case .dated(let text) = dated else { return XCTFail("应为按出生日期,实际 \(dated)") }
        // 走的是钟面日期主路径(`fallbackBirthDate(for:)` 在 `wallBirthDateText` 为 nil 时会
        // 回退真太阳时格式化):先显式确认夹具有钟面串,再比对——否则 nil 期望值锁不住主路径
        let wallDate = try XCTUnwrap(
            chartStore.get(contentHash: dad)?.wallBirthDateText,
            "夹具快照应有钟面日期串(老快照形态才会 nil)")
        XCTAssertEqual(wallDate, "1990-03-15", "夹具出生 1990-03-15,钟面日期应一致")
        XCTAssertEqual(text, wallDate)
        // ④ 都没有
        let stranger = String(repeating: "e", count: 64)
        XCTAssertEqual(ProfileView.purchaseOwner(
            contentHash: stranger, module: EntitlementModule.baziDeep, current: viewingMom,
            snapshotLinks: links, chartSnapshots: charts, names: [:]), .missing)
        // 合盘购买那一行不变
        XCTAssertNil(ProfileView.purchaseOwner(
            contentHash: mom, module: EntitlementModule.compatibility, current: viewingMom,
            snapshotLinks: links, chartSnapshots: charts, names: [:]))
    }

    /// 判断顺序真的按「link → 名字」:同一张盘既有 link 又在名字表里(老安装名册入口建的
    /// 他人存量 link,后来又以「看别人的盘」看过并买过命书)时,按 link 判为自己——上一条
    /// 用例的四例互不重叠,锁不住顺序。
    func testPurchaseOwnChartLinkWinsOverARecordedName() throws {
        try seedOwnAndMom()
        // 老安装的他人存量 link(09-05 前名册入口):妈妈的盘也有 link
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: mom, alias: "妈妈")
        let links = try ownLinks()
        let charts = try allCharts()
        XCTAssertEqual(
            ProfileView.purchaseOwner(
                contentHash: mom, module: EntitlementModule.baziDeep, current: nil,
                snapshotLinks: links, chartSnapshots: charts, names: [mom: "母亲"]),
            .own, "有 link 的盘先判为自己,名字表不参与")
    }

    func testPurchaseOwnerAction_BackToOwnOrSwitchOnlyWhenNamedAndPresent() throws {
        try seedOwnAndMom()
        try TestCharts.archive(dad, in: chartStore)
        let charts = try allCharts()
        let viewingMom = CurrentChart(contentHash: mom, owner: .other(alias: "妈妈"), ownHash: own)
        // 看别人时自己那笔 = 换回我的盘
        XCTAssertEqual(ProfileView.purchaseOwnerAction(
            .own, hash: own, current: viewingMom, chartSnapshots: charts), .backToOwn)
        // 看自己时自己那笔不可点
        XCTAssertNil(ProfileView.purchaseOwnerAction(
            .own, hash: own, current: nil, chartSnapshots: charts))
        // 正在看的那个人:不可点(已经在看)
        XCTAssertNil(ProfileView.purchaseOwnerAction(
            .named(alias: "妈妈"), hash: mom, current: viewingMom, chartSnapshots: charts))
        // 名字和盘都在本机、不是正在看的:可点,换过去
        XCTAssertEqual(ProfileView.purchaseOwnerAction(
            .named(alias: "爸爸"), hash: dad, current: viewingMom, chartSnapshots: charts),
            .switchTo(.init(contentHash: dad, alias: "爸爸")))
        // 盘不在本机:不可点
        let stranger = String(repeating: "e", count: 64)
        XCTAssertNil(ProfileView.purchaseOwnerAction(
            .named(alias: "陌生人"), hash: stranger, current: viewingMom, chartSnapshots: charts))
        // 按出生日期 / 不在手机上:不可点
        XCTAssertNil(ProfileView.purchaseOwnerAction(
            .dated(birthDate: "1990-01-01"), hash: dad, current: viewingMom, chartSnapshots: charts))
        XCTAssertNil(ProfileView.purchaseOwnerAction(
            .missing, hash: stranger, current: viewingMom, chartSnapshots: charts))
    }

    // MARK: - 「我的」页:命主块信息判定

    func testPrimaryInfo_ViewingOtherUsesTheViewedChartAndHasNoLink() throws {
        try seedOwnAndMom()
        let current = CurrentChart(contentHash: mom, owner: .other(alias: "妈妈"), ownHash: own)
        let info = try XCTUnwrap(ProfileView.primaryInfo(
            current: current, snapshotLinks: try ownLinks(), chartSnapshots: try allCharts(),
            decode: { try chartStore.decodeResponse(from: $0) }))
        XCTAssertTrue(info.isOther)
        XCTAssertNil(info.link, "别人的盘没有 link")
        XCTAssertEqual(info.alias, "妈妈")
        XCTAssertEqual(info.snapshot.contentHash, mom)
    }

    func testPrimaryInfo_ViewingOwnKeepsTheLinkPath() throws {
        try seedOwnAndMom()
        let info = try XCTUnwrap(ProfileView.primaryInfo(
            current: nil, snapshotLinks: try ownLinks(), chartSnapshots: try allCharts(),
            decode: { try chartStore.decodeResponse(from: $0) }))
        XCTAssertFalse(info.isOther)
        XCTAssertNotNil(info.link)
        XCTAssertEqual(info.alias, "我自己")
        XCTAssertEqual(info.snapshot.contentHash, own)
    }

    func testPrimaryInfo_OtherChartNotRenderableIsNilNotOwnChart() throws {
        // 记录指向一张本机没有的盘:不能拿自己的盘冒充正在看的人
        try seedOwnAndMom()
        let current = CurrentChart(contentHash: dad, owner: .other(alias: "爸爸"), ownHash: own)
        XCTAssertNil(ProfileView.primaryInfo(
            current: current, snapshotLinks: try ownLinks(), chartSnapshots: try allCharts(),
            decode: { try chartStore.decodeResponse(from: $0) }))
    }
}

// MARK: - 状态速查

private extension DailyFortuneViewModel {
    var isReady: Bool { if case .ready = state { return true }; return false }
}

private extension DeepAnalysisViewModel {
    var isReady: Bool { if case .ready = state { return true }; return false }
    var isChartFailed: Bool { if case .chartFailed = state { return true }; return false }
}

private final class NotificationCounter: @unchecked Sendable {
    var count = 0
}

// MARK: - TabView 宿主(切页签 = 视图保留、只离开屏幕)

/// 页签选择:测试直接改,SwiftUI 跟着切。
@MainActor
@Observable
private final class TabSelection {
    var tab = 0
}

/// 今日页 + 占位页两个页签。
private struct TabHost: View {
    @Bindable var selection: TabSelection

    var body: some View {
        TabView(selection: $selection.tab) {
            DailyFortuneView()
                .tag(0)
                .tabItem { Text("today") }
            Color.red
                .tag(1)
                .tabItem { Text("other") }
        }
    }
}

// MARK: - 可闸控的 API 替身(每日运势链路 + 深度链路都会打 interpret)

/// 只实现本类用例会碰的三个端点(health / dailyFortune / interpret),其余被调即抛错。
/// `interpret` 可以闸住(`holdInterpret`)直到放行——测「在飞的解读换盘后不落地」;
/// 闸住期间任务被取消 = 请求作废(抛 CancellationError,与真实 URLSession 一致);
/// 也可以脚本化下一次抛错——测静默重试。
private actor GatedDailyAPIClient: APIClient {
    private var dailyRequests: [DailyFortuneRequest] = []
    private var interpretRequests: [InterpretRequest] = []
    private var interpretHeld = false
    private var interpretWaiters: [CheckedContinuation<InterpretResponse, Error>] = []
    private var nextInterpretError: Error?
    private var healthRequests = 0

    func dailyFortuneCallCount() -> Int { dailyRequests.count }
    func interpretCallCount() -> Int { interpretRequests.count }
    /// health 往返计数:深度页每次 hydrate 回填前必打一次,拿它探「有没有重跑 loadArchivedChart」。
    func healthCallCount() -> Int { healthRequests }
    func dailyChartHashes() -> [String] { dailyRequests.map(\.chartHash) }
    func holdInterpret() { interpretHeld = true }
    func setNextInterpretError(_ error: Error?) { nextInterpretError = error }
    /// 放行全部挂起的 interpret:`error` 非 nil 时按抛错放行。
    func releaseInterpret(with error: Error?) {
        interpretHeld = false
        let waiters = interpretWaiters
        interpretWaiters = []
        if let error {
            waiters.forEach { $0.resume(throwing: error) }
        } else {
            waiters.forEach { $0.resume(returning: Self.interpretFixture) }
        }
    }

    private func cancelOneInterpret() {
        guard !interpretWaiters.isEmpty else { return }
        interpretWaiters.removeFirst().resume(throwing: CancellationError())
    }

    func health() async throws -> HealthResponse {
        healthRequests += 1
        return HealthResponse(
            status: "ok", lunarPythonVersion: "1.4.8", model: "bazi-calculate-v1",
            aiProvider: "anthropic", aiModel: "claude-test")
    }

    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        dailyRequests.append(request)
        return Self.dailyFixture
    }

    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        interpretRequests.append(request)
        if let error = nextInterpretError {
            nextInterpretError = nil
            throw error
        }
        if interpretHeld {
            return try await withTaskCancellationHandler {
                try await withCheckedThrowingContinuation { interpretWaiters.append($0) }
            } onCancel: {
                Task { await self.cancelOneInterpret() }
            }
        }
        return Self.interpretFixture
    }

    static let interpretFixture = InterpretResponse(
        interpretation: "降级版运势解读(mock):今日流日与你的日主呈偏印关系。",
        promptVersion: 3, cached: false, generatedAt: .now,
        provider: "anthropic", model: "claude-test", language: AppLanguage.currentWire)

    /// 确定性日粒度响应(与 DailyFortuneHourUnknownGateTests 的夹具同形)。
    static let dailyFixture = DailyFortuneResponse(
        dayPillar: "丙子", dayRelationToDayMaster: "偏印", dayChong: nil, dayChongTargets: [],
        hourPillars: [
            HourPillarDTO(
                hour: "子", timeRange: "23:00-01:00",
                pillar: "甲子", relation: "偏印", chong: nil, chongTargets: [])
        ],
        currentHourIndex: nil, lunarDate: "七月初十",
        huangliYi: ["出行"], huangliJi: ["动土"],
        tomorrowPreview: TomorrowPreviewDTO(dayPillar: "丁丑", dayRelation: "正印", dayChong: nil),
        calcRuleSnapshot: CalcRuleSnapshotDTO(
            library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
            trueSolarLongitude: 116.4, trueSolarOffsetMinutes: 0, schemaVersion: 1)
    )

    private func unsupported(_ name: String) -> APIError {
        APIError.backendError(code: "UNSUPPORTED", message: "测试替身未支持 \(name)", requestId: nil)
    }

    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse { throw unsupported("calculateBazi") }
    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse { throw unsupported("compatibility") }
    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse { throw unsupported("redeem") }
    func entitlementList() async throws -> EntitlementListResponse { throw unsupported("entitlementList") }
    func signIn(request: SignInRequest) async throws -> SignInResponse { throw unsupported("signIn") }
    func syncPull() async throws -> SyncPullResponse { throw unsupported("syncPull") }
    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse { throw unsupported("syncPush") }
}
