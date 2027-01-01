import Foundation
import SwiftUI
import SwiftData

/// App 级依赖注入容器。
/// 持有 ModelContainer + APIClient + 深度解析编排链路(store/counter/orchestrator),
/// 通过 EnvironmentKey 注入 View 树。
@MainActor
final class AppEnvironment: ObservableObject {
    let modelContainer: ModelContainer
    let apiClient: APIClient
    let useMockClient: Bool

    // 深度解析编排链路(方案 §六 步骤 13 装配)
    let chartSnapshotStore: ChartSnapshotStore
    let userSnapshotLinkStore: UserSnapshotLinkStore
    let interpretationCacheStore: InterpretationCacheStore
    let cachedInterpretationReader: CachedInterpretationReader
    let dailyReadCounter: DailyReadCounter
    let deepAnalysisOrchestrator: DeepAnalysisOrchestrator

    /// 用户从哪个 Tab 的 CTA 切到深度解析,完成后自动切回该 Tab(nil = 不切回)。
    /// 当前仅合盘空态 CTA 触发时设值;DeepAnalysisViewModel 完成后消费并清零。
    /// 每日运势空态 v1 无 CTA,故未接入(后续若加 CTA 在 DailyFortuneView 设值即可)。
    var pendingReturnTab: RootTabView.Tab?

    // 每日运势编排链路(slice 6 装配,与深度解析共享 chartStore/interpretStore/counter)
    let dailyFortuneSnapshotStore: DailyFortuneSnapshotStore
    let dailyFortuneOrchestrator: DailyFortuneOrchestrator

    // 合盘编排链路(slice 7 装配,共享 chartStore/interpretStore/counter)
    let compatibilitySnapshotStore: CompatibilitySnapshotStore
    let compatibilityOrchestrator: CompatibilityOrchestrator

    // M3a 新增:付费授权链路
    let entitlementStore: EntitlementStore
    let purchaseManager: PurchaseManager

    // S4c 新增:问事钱包(试用 + 次数包全局余额)
    let askWallet: AskWalletModel

    // v2 PR2 新增:Apple 账号系统
    let accountManager: AccountManager

    // v2 PR3.2 新增:跨设备命盘同步
    let syncManager: SyncManager

    // TASK-32.8:换盘时的购买改绑(「修改出生信息」/ 修改合盘对方 + 启动重放)
    let entitlementRebindService: EntitlementRebindService

    /// TASK-49.1:「现在看的是哪张盘」的唯一答案(自己的盘 = 最新 link;正在看的
    /// 别人的盘是本机 UserDefaults 记录)。深度 / 今日 / 我的三页都问它,不再各自
    /// 取最新 link;合盘、同步、排盘仍然用 link(它们要的就是用户自己)。
    let currentChartResolver: CurrentChartResolver

    init(modelContainer: ModelContainer, apiClient: APIClient, useMockClient: Bool) {
        // 规则 2:函数入口日志。AppEnvironment 装配是启动关键路径,失败会让整个 App 不可用。
        AppLogger.app.info("AppEnvironment.init 开始 useMockClient=\(useMockClient, privacy: .public)")
        self.modelContainer = modelContainer
        self.apiClient = apiClient
        self.useMockClient = useMockClient

        let context = modelContainer.mainContext
        let chartStore = ChartSnapshotStore(context: context)
        let userLinkStore = UserSnapshotLinkStore(context: context)
        let interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        let interpretationReader = CachedInterpretationReader(
            identityResolver: identityResolver,
            cacheStore: interpretStore
        )
        let counter = DailyReadCounter()
        self.chartSnapshotStore = chartStore
        self.userSnapshotLinkStore = userLinkStore
        self.interpretationCacheStore = interpretStore
        self.cachedInterpretationReader = interpretationReader
        self.dailyReadCounter = counter
        self.deepAnalysisOrchestrator = DeepAnalysisOrchestrator(
            apiClient: apiClient,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: counter,
            interpretationReader: interpretationReader,
            userLinkStore: userLinkStore
        )
        // slice 6 装配:每日运势复用 chartStore/interpretStore/counter(决策 §3.8)
        let dailyStore = DailyFortuneSnapshotStore(context: context)
        self.dailyFortuneSnapshotStore = dailyStore
        self.dailyFortuneOrchestrator = DailyFortuneOrchestrator(
            apiClient: apiClient,
            dailyStore: dailyStore,
            interpretStore: interpretStore,
            chartStore: chartStore,
            counter: counter,
            interpretationReader: interpretationReader
        )
        // slice 7 装配:合盘独享 compatibilityStore,共享 chartStore(隐式落地 B)/
        // interpretStore/counter。三模块共用 DailyReadCounter 的每日 10 次全局池。
        let compatibilityStore = CompatibilitySnapshotStore(context: context)
        self.compatibilitySnapshotStore = compatibilityStore
        self.compatibilityOrchestrator = CompatibilityOrchestrator(
            apiClient: apiClient,
            compatibilityStore: compatibilityStore,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: counter,
            interpretationReader: interpretationReader
        )
        // M3a 装配:EntitlementStore(共享 modelContext)+ PurchaseManager(Mock 模式)
        let entitlementStore = EntitlementStore(modelContext: context)
        self.entitlementStore = entitlementStore
        self.purchaseManager = PurchaseManager(
            entitlementStore: entitlementStore,
            apiClient: apiClient
        )
        // S4c 装配:问事钱包(全局余额,server 单一事实源;AppEnvironment
        // 级持有——今日页换盘/换日重建不丢;PurchaseManager 反向注入引用,
        // 购买/续接/恢复三路径的余额回写单一口径)
        let askWallet = AskWalletModel(apiClient: apiClient)
        self.askWallet = askWallet
        purchaseManager.askWallet = askWallet
        // M3b:启动 Transaction.updates listener(退款同步 + unfinished 续接)
        // Mock 模式下 Transaction.updates 不会有事件,但 listener 启动无害
        purchaseManager.startTransactionListener()
        // v2 PR2:装配 AccountManager(init 自动从 Keychain 恢复登录态)
        let accountManager = AccountManager()
        self.accountManager = accountManager
        // LiveAPIClient 注入 accountManager(运行时取 lastKnownJwtToken 加 Authorization header)
        if let liveClient = apiClient as? LiveAPIClient {
            liveClient.setAccountManager(accountManager)
        }
        // PR2.5:AccountManager 反向注入 APIClient(调 /api/auth/sign-in 换自家 JWT)
        // 双向 weak(LiveAPIClient.accountManager ↔ AccountManager.apiClient)避免循环
        accountManager.setAPIClient(apiClient)
        // PR3.2:装配 SyncManager + 登录后触发 pull
        let syncManager = SyncManager(
            apiClient: apiClient,
            auth: accountManager,
            modelContext: context
        )
        self.syncManager = syncManager
        // TASK-32.8 装配:购买改绑服务(共享 mainContext 查 / 改本机权益记录)
        self.entitlementRebindService = EntitlementRebindService(
            apiClient: apiClient,
            chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            modelContext: context
        )
        // TASK-49.1 装配:当前盘判定(共享 userLinkStore / chartStore;记录走 .standard)
        self.currentChartResolver = CurrentChartResolver(
            linkStore: userLinkStore, chartStore: chartStore)
        accountManager.onSignedIn = { [weak syncManager, weak entitlementStore] in
            // Slice 6:登录成功后链式同步:
            // 1. pull:拉云端所有命盘到本地(SyncManager 内部触发 backfillLocalLinks 迁移老 link)
            // 2. entitlementStore.synchronizeFromBackend:拉云端 entitlement 写本地 SwiftData
            //    (跨设备 / 重装 / 退登回登场景的购买找回)
            // 3. push:把本地 backfill 过的命盘 + 新建命盘推回云端(让其他设备能拉到)
            // 各步内部自行 catch,失败记日志不阻断后续(对齐 SyncManager 错误处理风格)
            await syncManager?.pull()
            await entitlementStore?.synchronizeFromBackend(apiClient: apiClient)
            await syncManager?.push()
        }
        AppLogger.app.info("AppEnvironment.init 完成(orchestrator + store + account + sync 全部装配)")
    }

    /// 从 Info.plist 读取是否使用 MockAPIClient(默认 NO = 连真后端)。
    /// Debug/Release 均可通过 build setting USE_MOCK_API_CLIENT 覆盖为 YES 切回 Mock。
    static func useMockAPIClient() -> Bool {
        let raw = Bundle.main.object(forInfoDictionaryKey: "UseMockAPIClient") as? String ?? "NO"
        return raw.uppercased() == "YES"
    }

    /// 从 Info.plist 读取 BackendBaseURL(Debug: Mac 的 .local 域名 HTTP / Release: 生产域名)。
    /// Debug 用 Bonjour 域名(真机上 localhost 指手机自己,连不上 Mac 的 uvicorn;
    /// 2026-09-07 起)。后端须 `--host 0.0.0.0` 启动,ATS 已配 NSAllowsLocalNetworking。
    static func backendBaseURL() -> URL {
        let raw = Bundle.main.object(forInfoDictionaryKey: "BackendBaseURL") as? String
            ?? "http://localhost:8000"
        guard let url = URL(string: raw) else {
            // 不吞错:配置非法时 fatal,暴露问题而非静默用默认值
            // fatal 前打 error 日志(fatalError 只输出 stderr,无 subsystem 不便过滤)
            AppLogger.app.error("BackendBaseURL 非法 raw=\(raw, privacy: .public)")
            fatalError("BackendBaseURL 非法: \(raw)")
        }
        return url
    }
}
