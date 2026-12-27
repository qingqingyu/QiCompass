import SwiftData
import XCTest
@testable import QiCompass

/// 2026-08-16 深度解析直读存档改造测试:
/// - `DeepAnalysisViewModel.loadArchivedChart`:.ready + lastRequest 就绪 +
///   InterpretState 从 .idle 起步(v1 捌章链与主状态机解耦,InterpretState 不动)+
///   **不触发** onChartArchived
/// - `ChartSnapshot.archivedDisplayRequest`:城市盘 / 自定义地点盘 / 老快照(无时区)三形态映射
/// - upsert → get → decodeResponse → archivedDisplayRequest 往返一致(payload 不丢 identity)
///
/// 2026-09-08 断点续跑套件:loadArchivedChart 后本地缓存回填(.ok cached:true)、
/// v1ChainFields 重建、自动续跑守卫(dayAmbiguous / 日限 / 全完成)、同 hash 重入、
/// 换盘清链标志、hydrate 失败(health 挂)跳过续跑。
@MainActor
final class DeepAnalysisArchiveLoadTests: XCTestCase {

    private var container: ModelContainer!
    private var vm: DeepAnalysisViewModel!
    private var apiClient: MockAPIClient!
    private var chartStore: ChartSnapshotStore!
    private var interpretStore: InterpretationCacheStore!
    private var counter: DailyReadCounter!
    private var entitlementStore: EntitlementStore!

    override func setUpWithError() throws {
        try super.setUpWithError()
        // 2026-10-06 防泄漏加固:全量跑序中更早的类(CompatBatch 等)设 zh-hant
        // 若被 signal kill 掐死,defer 清理不执行 → 启动快照泄漏 zh-hant;而本类
        // seedV1Cache 落 upsert 默认 "zh" 键,restore 按 currentWire 读必 miss
        // (实测 3 条回填用例假红、连锁 1 条 .fetching)。setUp 显式复位两键,
        // 上游语言泄漏不再穿透到本类(本类全部用例均假定设备默认语言 zh)。
        UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        container = try ModelContainerFactory.makeInMemory()
        let context = container.mainContext
        apiClient = MockAPIClient()
        chartStore = ChartSnapshotStore(context: context)
        interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        counter = DailyReadCounter.makeIsolatedForTesting()
        let reader = CachedInterpretationReader(
            identityResolver: identityResolver,
            cacheStore: interpretStore
        )
        let orchestrator = DeepAnalysisOrchestrator(
            apiClient: apiClient,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: counter,
            interpretationReader: reader,
            userLinkStore: UserSnapshotLinkStore(context: context)
        )
        entitlementStore = EntitlementStore(modelContext: context)
        vm = DeepAnalysisViewModel(
            orchestrator: orchestrator,
            entitlementStore: entitlementStore
        )
    }

    override func tearDown() async throws {
        // 自动起链改造(2026-09-08):loadArchivedChart 会留 v1 链后台在飞
        // (含既有 testLoadArchivedChartSetsReadyAndLastRequest)。不等收尾就撤
        // container,后台 interpretStore.upsert 会 flaky crash——对齐 452d8dc
        // 「自动解读收尾等待」修法,先等链落定再撤依赖。
        // (teardown 用 async 变体:XCTest 的 tearDownWithError 无 async 版本)
        if let vm {
            // Bug6(2026-10-06):isHydrating 会被换盘/reset 同步复位,旧 hydrate
            // 仍挂在 await 中——加 inflightHydrateCount 才是「无在飞 hydrate」
            _ = await waitUntil(timeout: 10) {
                !vm.isChainRunning && !vm.isHydrating && vm.inflightHydrateCount == 0
            }
        }
        // L2/F4:M4/M5 持久化按 contentHash 落 UserDefaults——同类用例共用
        // beijing 盘(同 hash),不清会让「无输入」类用例读到别家输入
        DeepUserInputPersistence.clearAll()
        vm = nil
        entitlementStore = nil
        counter = nil
        interpretStore = nil
        chartStore = nil
        apiClient = nil
        container = nil
        try await super.tearDown()
    }

    // MARK: - 测试夹具

    /// D2 / TASK-32.7:发往解读端点的出生信息 = 排盘请求 + 服务端排盘响应里的
    /// UTC 偏移(MockAPIClient 对 Asia/Shanghai 回 28800)。
    static func birthWithServerOffset(_ request: BaziCalculateRequest) -> BaziCalculateRequest {
        var reborn = request
        reborn.utcOffsetSeconds = 28800
        return reborn
    }

    /// 与实现独立的钟面期望值计算(Calendar components,不走 DateFormatter;
    /// 对齐 DeepAnalysisViewModelFormTests.expectedWall 范式)。
    private static func wallString(_ date: Date, timeZone: TimeZone) -> String {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let c = calendar.dateComponents([.year, .month, .day, .hour, .minute, .second], from: date)
        return String(
            format: "%04d-%02d-%02dT%02d:%02d:%02d",
            c.year!, c.month!, c.day!, c.hour!, c.minute!, c.second!
        )
    }

    /// 北京城市盘请求(与 FormTests.beijing 同源字段)。
    private static func beijingRequest() -> BaziCalculateRequest {
        BaziCalculateRequest(
            birthDatetime: "2000-05-20T10:30:00",
            timezone: "Asia/Shanghai",
            gender: "male",
            longitude: 116.4074,
            latitude: 39.9042,
            placeName: "北京",
            geonameId: 1816670,
            ziHourRule: "zi_next_day"
        )
    }

    // MARK: - loadArchivedChart

    func testLoadArchivedChartSetsReadyAndLastRequest() async throws {
        var archivedFired = false
        vm.onChartArchived = { archivedFired = true }

        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        guard case .ready(let ready, let interpret) = vm.state else {
            return XCTFail("loadArchivedChart 后必须 .ready，实际 \(vm.state)")
        }
        XCTAssertEqual(ready.contentHash, response.contentHash)
        XCTAssertEqual(interpret, .idle, "AI 命书必须从 .idle 起步(β 点击触发，决策 #4)")
        XCTAssertEqual(vm.lastRequest, request, "InterpretationSection/付费墙依赖 lastRequest")
        XCTAssertFalse(
            archivedFired,
            "直读存档非新建存档，不应触发 onChartArchived(否则误消费 pendingReturnTab 切 Tab)"
        )
    }

    // MARK: - M4/M5 用户输入持久化(L2/F4,2026-10-01)

    func testDeepUserInputPersistenceRoundtripAndClearAll() {
        let hash = "l2_roundtrip_hash"
        defer { DeepUserInputPersistence.clearAll() }
        // 空 → nil
        XCTAssertNil(DeepUserInputPersistence.loadM4(contentHash: hash))
        XCTAssertNil(DeepUserInputPersistence.loadM5(contentHash: hash))
        // 往返
        DeepUserInputPersistence.saveM4(.init(age: 30, concern: "睡眠"), contentHash: hash)
        DeepUserInputPersistence.saveM5(.init(assets: "工资", preference: "稳"), contentHash: hash)
        XCTAssertEqual(
            DeepUserInputPersistence.loadM4(contentHash: hash),
            .init(age: 30, concern: "睡眠")
        )
        XCTAssertEqual(
            DeepUserInputPersistence.loadM5(contentHash: hash),
            .init(assets: "工资", preference: "稳")
        )
        // 坏数据:解码失败 → nil(显式日志,不拿坏数据冒充输入)
        UserDefaults.standard.set(
            Data([0xFF, 0xFE, 0x00]),
            forKey: DeepUserInputPersistence.m4KeyPrefix + "bad_hash"
        )
        XCTAssertNil(DeepUserInputPersistence.loadM4(contentHash: "bad_hash"))
        // nil hash(状态机错乱防御):不落盘、不 crash
        DeepUserInputPersistence.saveM4(.init(age: 1, concern: "x"), contentHash: nil)
        XCTAssertNil(DeepUserInputPersistence.loadM4(contentHash: "nil_guard"))
        // 前缀全清(resetAllData 路径)
        DeepUserInputPersistence.clearAll()
        XCTAssertNil(DeepUserInputPersistence.loadM4(contentHash: hash))
        XCTAssertNil(DeepUserInputPersistence.loadM5(contentHash: hash))
    }

    /// 重启模拟:上个会话提交过的 M4/M5 输入落了持久化,新 VM(内存为 nil)
    /// 经 loadArchivedChart → hydrate 起手读回——翻译链/续跑不再丢输入。
    func testHydrateRestoresPersistedM4M5Inputs() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        DeepUserInputPersistence.saveM4(
            .init(age: 41, concern: "体力"), contentHash: response.contentHash
        )
        DeepUserInputPersistence.saveM5(
            .init(assets: "存款", preference: "保守"), contentHash: response.contentHash
        )

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        // 等 hydrate 起手的读回落地(不能等 !isHydrating:hydrate Task 未启动时
        // 该值本就为 false,会秒过造成假红)
        _ = await waitUntil(timeout: 10) {
            self.vm.m4UserInput != nil && self.vm.m5UserInput != nil
        }

        XCTAssertEqual(vm.m4UserInput?.age, 41, "hydrate 起手应读回持久化的 M4 输入")
        XCTAssertEqual(vm.m4UserInput?.concern, "体力")
        XCTAssertEqual(vm.m5UserInput?.assets, "存款", "hydrate 起手应读回持久化的 M5 输入")
        XCTAssertEqual(vm.m5UserInput?.preference, "保守")
    }

    // MARK: - archivedDisplayRequest(城市盘)

    func testArchivedDisplayRequestCitySnapshotRoundtrip() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        _ = try chartStore.upsert(response: response, request: request)

        let snapshot = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        let decoded = try chartStore.decodeResponse(from: snapshot)
        XCTAssertEqual(decoded.contentHash, response.contentHash, "payload 往返不得丢 identity")

        let rebuilt = snapshot.archivedDisplayRequest
        XCTAssertEqual(rebuilt.gender, "male")
        XCTAssertEqual(rebuilt.placeName, "北京")
        XCTAssertEqual(rebuilt.timezone, "Asia/Shanghai")
        XCTAssertEqual(rebuilt.longitude, 116.4074, accuracy: 1e-9)
        XCTAssertEqual(rebuilt.latitude ?? 0, 39.9042, accuracy: 1e-9)
        XCTAssertEqual(rebuilt.ziHourRule, "zi_next_day")
        XCTAssertEqual(rebuilt.geonameId, 1816670, "城市 id 随盘存档:英文界面靠它查英文城市名")
        // A2(2026-11-06):birthDatetime 优先取存档的精确钟面 archived_birth_datetime
        //(= 用户当初输入的裸墙钟);老 payload 缺 key 才回退真太阳时派生近似值。
        // 此请求仍绝不回传 /api/bazi/calculate。
        XCTAssertEqual(rebuilt.birthDatetime, request.birthDatetime)
    }

    // MARK: - archivedDisplayRequest(自定义地点盘)

    func testArchivedDisplayRequestCustomPlaceSnapshot() async throws {
        // S05:BirthPlaceResolver 给自定义地点填 placeName="自定义地点"、latitude=nil
        let request = BaziCalculateRequest(
            birthDatetime: "1995-11-03T08:00:00",
            timezone: "Asia/Urumqi",
            gender: "female",
            longitude: 87.62,
            latitude: nil,
            placeName: "自定义地点",
            geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        let response = try await apiClient.calculateBazi(request: request)
        _ = try chartStore.upsert(response: response, request: request)

        let snapshot = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        let rebuilt = snapshot.archivedDisplayRequest
        XCTAssertEqual(rebuilt.placeName, "自定义地点")
        XCTAssertEqual(rebuilt.timezone, "Asia/Urumqi")
        XCTAssertEqual(rebuilt.longitude, 87.62, accuracy: 1e-9)
        XCTAssertNil(rebuilt.latitude)
        // A2:精确钟面优先——自定义地点盘(非 +08 设备时区下真太阳时派生会错位
        // 2h)hero 显示用户输入墙钟 08:00,不再用派生近似 06:00
        XCTAssertEqual(rebuilt.birthDatetime, request.birthDatetime)
    }

    // MARK: - archivedDisplayRequest(老快照:S03 前无时区/城市元数据)

    func testArchivedDisplayRequestLegacySnapshotFallsBackToCurrentTZ() throws {
        // 直接构造 @Model 实例(不入 context):模拟 S03 前老快照三 nil 字段
        let snapshot = ChartSnapshot(
            contentHash: "legacy_snapshot_1",
            schemaVersion: 1,
            birthSolarTime: Date(timeIntervalSince1970: 580_262_400),
            gender: "female",
            cityLongitude: 116.4,
            cityTimezone: nil,
            cityName: nil,
            cityLatitude: nil,
            ziHourRule: "zi_same_day",
            calcRuleSnapshot: Data(),
            payload: Data(),
            createdAt: .now
        )
        let rebuilt = snapshot.archivedDisplayRequest
        XCTAssertEqual(rebuilt.timezone, TimeZone.current.identifier, "老快照无时区 → 兜底设备时区标识符")
        XCTAssertNil(rebuilt.placeName, "城市名缺失 → ChartHeaderView 走「自定义经度」回退展示")
        XCTAssertNil(rebuilt.latitude)
        XCTAssertEqual(rebuilt.gender, "female")
        XCTAssertEqual(rebuilt.ziHourRule, "zi_same_day")
        XCTAssertEqual(
            rebuilt.birthDatetime,
            Self.wallString(snapshot.birthSolarTime, timeZone: .current),
            "老快照钟面派生用设备时区，与 timezone 兜底同源"
        )
    }

    // MARK: - 老盘 token 失效静默重签:已随 D4 B1 退役(深度解析请求不再携带 token,
    // 服务端按出生信息重算绑定;老快照缺出生信息原料走「重新排盘」出口,见
    // ChartSnapshotStore.birthRequest)

    // MARK: - 断点续跑(2026-09-08:冷启动回填 + 自动续跑守卫)

    /// M0 缓存正文:含 structure_fingerprint 的合法 JSON(回填必须能重建链字段)。
    private static let m0CacheJSON =
        "{\"structure_fingerprint\":\"fp-restore-1\",\"main_axis\":{},\"core_loop\":{}}"

    /// M1 缓存正文:v1 契约 = 合法 JSON(2026-10-01 起读取层自愈会清除过不了
    /// ChapterContent.parse 的 M0-M7 行——散文 fixture 会被当 miss 触发续跑,断言失真)。
    private static let m1CacheJSON =
        "{\"innate\":{\"behavior\":\"天生对结构敏感\",\"trained_by\":\"多年复盘\"},\"one_leverage\":\"把敏感变成产出\"}"

    /// M1 链字段夹具(M5 必带 innate;刻意不含 defensive,让 M2 停 .pending
    /// 减少下方案例的自动链噪音)。
    private static let m1ChainCacheJSON =
        "{\"innate\":{\"behavior\":\"对结构敏感\",\"trained_by\":\"复盘\"},\"one_leverage\":\"把敏感变成产出\"}"

    /// M2 链字段夹具(v3 起M3/M6 必带 threshold;switch_actions 供 M7)。
    private static let m2ChainCacheJSON =
        "{\"threshold\":{\"environment\":{\"enables\":\"自主空间\"}},\"switch_actions\":[\"每周复盘\"]}"

    /// M3 链字段夹具(M5 必带 ideal_life_structure)。
    private static let m3ChainCacheJSON =
        "{\"ideal_life_structure\":{\"节奏\":\"上午深活\"}}"

    /// 预置一章节本地缓存(身份对齐 MockAPIClient.health:anthropic / mock-anthropic-model)。
    private func seedV1Cache(
        hash: String, module: ModuleID, text: String, promptVersion: Int = 1
    ) throws {
        try interpretStore.upsert(
            contentHash: hash, module: module.rawValue, promptVersion: promptVersion,
            targetDate: nil,
            provider: "anthropic", model: "mock-anthropic-model",
            interpretation: text, generatedAt: .now
        )
    }

    /// 给盘插入 bazi_deep 全本 entitlement(单 SKU,对齐购买落库形态)。
    private func seedDeepEntitlement(hash: String) throws {
        try entitlementStore.upsert(
            transactionId: "tx-test-\(hash)",
            productId: AppleProductID.deepAnalysisSingle,
            contentHash: hash,
            module: EntitlementModule.baziDeep,
            userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now,
            originalPurchaseDate: .now
        )
    }

    /// 轮询等待 VM 异步 Task 落定(hydrate / chain 都是 Task;
    /// 对齐 DailyFortuneHourUnknownGateTests.waitForState 范式)。
    private func waitUntil(
        timeout: TimeInterval = 8,
        _ condition: () -> Bool
    ) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if condition() { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        return condition()
    }

    // MARK: - 链式字段注入(2026-09-25 修复回归)

    /// 回归(2026-09-25):m1_talent 请求 context 必含 main_axis / core_loop。
    ///
    /// 根因:VM 从 M0 输出提取链式字段进 v1ChainFields 后,从未随请求发送
    /// (orchestrator 只发 chart + structure_fingerprint)→ 真机每次必 422
    /// "prompt 渲染缺字段:['main_axis'，'core_loop']"(backend REQUIRED_FIELDS),
    /// 免费预览 M1 卡永远死卡。修复 = runV1Module(chainFields:) 接线。
    /// 修复前本测试必失败(main_axis/core_loop 为 nil)。
    func testV1ChainSendsBirthAndParentFingerprintInRequest() async throws {
        // D4 B1:链式字段由服务端从自己的缓存行取,客户端只发 birth + parent_fingerprint
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        // 自动起链:M0(mock JSON 含 main_axis/core_loop)→ M1 免费章自动跑
        let bothOk = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m0]?.isOk == true
                && self.vm.moduleStates[.m1]?.isOk == true
        }
        XCTAssertTrue(bothOk, "自动链 M0+M1 必须落定，实际:\(vm.moduleStates)")

        let m0Request = apiClient.recordedInterpretRequests.last(where: { $0.module == "m0_structure" })
        let m1Request = apiClient.recordedInterpretRequests.last(where: { $0.module == "m1_talent" })
        XCTAssertNotNil(m0Request)
        guard let m1Request else {
            return XCTFail("必须发出 m1_talent 请求，实际模块:\(apiClient.recordedInterpretRequests.map(\.module))")
        }
        // birth 与排盘请求同一份输入(服务端据此重算并核对 content_hash)
        XCTAssertEqual(m0Request?.birth, Self.birthWithServerOffset(request), "M0 请求须携带与排盘同一份出生信息")
        XCTAssertEqual(m1Request.birth, Self.birthWithServerOffset(request), "M1 请求须携带与排盘同一份出生信息")
        XCTAssertEqual(m0Request?.parentFingerprint, nil, "M0 不需要 parent_fingerprint")
        XCTAssertEqual(
            m1Request.parentFingerprint, "mock-fp",
            "M1 必须回传 M0 的 structure_fingerprint 作链选择提示(D4b:找不到 → 409 从 M0 重生成)"
        )
        XCTAssertEqual(m1Request.contentHash, response.contentHash)
    }

    // MARK: - D4 B1 / D4b(2026-12-04 S3 review 补):409 重生成 / 出生信息缺料 / birth 编码

    private static func staleSource() -> APIError {
        APIError.backendError(
            code: "STALE_SOURCE",
            message: "上游章节 m0_structure 的缓存行不存在或不属于当前链",
            requestId: nil)
    }

    /// 与 MockAPIClient 默认应答同形(m0 = 可提取链字段的 JSON;其余章 = one_line
    /// 占位)。注入 interpretResponder 后默认应答不可达,测试自带一份。
    private static func mockResponse(for req: InterpretRequest) -> InterpretResponse {
        let interpretation = req.module == ModuleID.m0.rawValue
            ? "{\"structure_fingerprint\":\"mock-fp\",\"main_axis\":{},\"core_loop\":{}}"
            : "{\"one_line\":\"mock 章节占位\"}"
        return InterpretResponse(
            interpretation: interpretation,
            promptVersion: 1, cached: false, generatedAt: .now,
            provider: "anthropic", model: "mock", language: "zh", translatedFrom: nil)
    }

    private func recordedModules() -> [String] {
        apiClient.recordedInterpretRequests.map(\.module)
    }

    /// D4b:M1 收到 409 STALE_SOURCE(服务端缺本链上游缓存行)→ M0 置 .pending、
    /// 链字段清空、取消当前链后从 M0 重新起链,重启链 M0 → M1 落定;重启恰好一次。
    func test409StaleSource_上游置pending_重启一次后落定() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try chartStore.upsert(response: response, request: request)

        var m1Calls = 0
        apiClient.interpretResponder = { req in
            if req.module == ModuleID.m1.rawValue {
                m1Calls += 1
                if m1Calls == 1 { throw Self.staleSource() }
                return Self.mockResponse(for: req)
            }
            // m0:默认应答同形(便于断言「重启后 M0 先于 M1 重发」)
            return Self.mockResponse(for: req)
        }
        vm.loadArchivedChart(response: response, request: request)

        let settled = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m1]?.isOk == true && !self.vm.isChainRunning
        }
        XCTAssertTrue(settled, "重启链必须跑完 M0 → M1，实际:\(vm.moduleStates)")
        XCTAssertEqual(
            recordedModules(), ["m0_structure", "m1_talent", "m0_structure", "m1_talent"],
            "409 → 取消旧链 → 从 M0 重新起链,各章恰好重发一次")
        let m1Requests = apiClient.recordedInterpretRequests.filter { $0.module == ModuleID.m1.rawValue }
        XCTAssertEqual(m1Requests.count, 2)
        XCTAssertEqual(
            m1Requests.last?.parentFingerprint, "mock-fp",
            "重启链 M1 的 parent_fingerprint 须来自重启后重新生成的 M0")
        XCTAssertEqual(m1Requests.last?.birth, Self.birthWithServerOffset(request), "重启链仍走 birth 路径")
    }

    /// D4b:服务端持续 409 → 每次用户动作只自动重启一次;重启链再 409 落通用
    /// .failed(不是「重新排盘」态,也不再第三次起链)。手动重试 = 新的用户动作,
    /// 重启额度重新计一次。
    func test409StaleSource_再次409落failed不再重启_手动重试重新计() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try chartStore.upsert(response: response, request: request)

        apiClient.interpretResponder = { req in
            if req.module == ModuleID.m1.rawValue { throw Self.staleSource() }
            return Self.mockResponse(for: req)
        }
        vm.loadArchivedChart(response: response, request: request)

        let failed = await waitUntil(timeout: 12) {
            if case .failed? = self.vm.moduleStates[.m1] { return !self.vm.isChainRunning }
            return false
        }
        XCTAssertTrue(failed, "重启链再 409 必须落 .failed，实际:\(vm.moduleStates)")
        XCTAssertEqual(recordedModules(), ["m0_structure", "m1_talent", "m0_structure", "m1_talent"],
            "自动重启只一次(第三次 409 不得再起链)")
        XCTAssertEqual(vm.moduleStates[.m0]?.isOk, true, "重启后 M0 已成,保留")

        // 手动重试:新的用户动作 → 重启额度重新计一次(M0 第三次、M1 第三/四次),再 409 仍落 .failed
        vm.retryV1Module(.m1)
        // 重试任务异步起跑:先等它真的发出请求,再等重启链落定(m1 此刻已是 .failed,
        // 不先等请求会把「重试尚未执行」误判成终态)
        let retried = await waitUntil(timeout: 12) {
            self.apiClient.recordedInterpretRequests.count >= 5
        }
        XCTAssertTrue(retried, "手动重试必须发出 M1 请求")
        let failedAgain = await waitUntil(timeout: 12) {
            self.apiClient.recordedInterpretRequests.count >= 7
                && !self.vm.isChainRunning && self.vm.moduleStates[.m1]?.isOk != true
        }
        XCTAssertTrue(failedAgain, "手动重试后再 409 落 .failed，实际:\(vm.moduleStates)")
        guard case .failed? = vm.moduleStates[.m1] else {
            return XCTFail("重启额度用尽后的 409 须落通用 .failed，实际:\(String(describing: vm.moduleStates[.m1]))")
        }
        XCTAssertEqual(
            recordedModules(),
            ["m0_structure", "m1_talent", "m0_structure", "m1_talent",
             "m1_talent", "m0_structure", "m1_talent"],
            "手动重试(第 5 次)409 → 重启一次(M0 第 6 / M1 第 7)→ 再 409 不再重启")
    }

    /// D4b:重启链回炉的章不扣本地次数(服务端清库 / 年漂移非用户过错,镜像
    /// 版本迁移豁免);首次链照常扣。修复前 M0/M1 重跑会再各扣一次。
    func test409StaleSource_重启链回炉章不扣本地次数() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try chartStore.upsert(response: response, request: request)
        let readsBefore = counter.remaining()

        var m1Calls = 0
        apiClient.interpretResponder = { req in
            if req.module == ModuleID.m1.rawValue {
                m1Calls += 1
                if m1Calls == 1 { throw Self.staleSource() }
            }
            return Self.mockResponse(for: req)
        }
        vm.loadArchivedChart(response: response, request: request)

        let settled = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m1]?.isOk == true && !self.vm.isChainRunning
        }
        XCTAssertTrue(settled, "实际:\(vm.moduleStates)")
        XCTAssertEqual(recordedModules().count, 4, "前置:首链 2 次 + 重启链 2 次请求")
        // 首链:M0 扣 1;M1 首发即 409 失败,账本退款(失败不消耗)→ 净 -1。
        // 重启链 M0/M1 回炉豁免:再扣即 -3(修复前行为)
        XCTAssertEqual(
            counter.remaining(), readsBefore - 1,
            "仅首链 M0 净扣 1 次(M1 首发失败已退);重启链回炉章豁免(修复前为 -3)")
    }

    /// D4 B1:存档缺出生信息原料(早于 3695b6a 的老快照,无 archived_birth_datetime)
    /// → 请求发不出去(零 interpret 请求)、不扣次数、章落「重新排盘」态
    /// → 落 UserFacingError.birthInfoUnavailable(「重新排盘」出口)。
    func testBirthUnavailable_章落重新排盘态_零请求不扣次() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try chartStore.upsert(response: response, request: request)

        // 老快照形状:剥掉 archived_birth_datetime
        let stored = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        // archived_birth_datetime 由 upsert 注入**存档 payload**(排盘应答不带)
        var root = try XCTUnwrap(
            JSONSerialization.jsonObject(with: stored.payload) as? [String: Any])
        XCTAssertNotNil(root.removeValue(forKey: "archived_birth_datetime"), "前置:新档确有该字段")
        stored.payload = try JSONSerialization.data(withJSONObject: root)
        let readsBefore = counter.remaining()

        XCTAssertEqual(
            UserFacingError.from(
                ChartSnapshotStore.BirthRequestError.unavailable(contentHash: "h"),
                stage: .interpret),
            .birthInfoUnavailable, "出生信息缺料落「重新排盘」出口")

        vm.loadArchivedChart(response: response, request: request)
        let expired = await waitUntil(timeout: 10) {
            if case .birthInfoUnavailable? = self.vm.moduleStates[.m0] { return !self.vm.isChainRunning }
            return false
        }
        XCTAssertTrue(expired, "M0 须落「重新排盘」态，实际:\(vm.moduleStates)")
        XCTAssertTrue(apiClient.recordedInterpretRequests.isEmpty, "缺料请求不得发出")
        XCTAssertEqual(counter.remaining(), readsBefore, "缺料不得扣次数")
        XCTAssertEqual(
            apiClient.recordedCalculateRequests.count, 1,
            "缺料无自动恢复路径:不得触发重签排盘(仅夹具起手那一次)")
    }

    /// 2026-12-05 拍板:云同步 payload 整包上行——出生信息重建原料
    /// (archived_birth_datetime / archived_geoname_id)不再在推送边界剔除(剔除后新设备
    /// 拉下来的盘落「命盘信息不完整」);payload 非法(非 UTF-8 / 非 JSON / 顶层非对象)
    /// → nil,该盘跳过同步(不上传坏数据)。
    func testSyncPayload_整包上行保留出生信息键_非法payload拒() throws {
        let raw = """
        {"hour_known": true, "archived_birth_datetime": "1990-01-15T08:30:00",\
        "archived_geoname_id": 1816670, "nested": {"a": [1, 2]}}
        """
        let out = SyncManager.syncPayloadJson(
            from: Data(raw.utf8), contentHash: "hash-sync-payload")
        XCTAssertEqual(out, raw, "payload 须逐字节原样上行(不重排 / 不剔键 / 不改写)")
        let decoded = try XCTUnwrap(
            try JSONSerialization.jsonObject(with: Data(try XCTUnwrap(out).utf8)) as? [String: Any])
        XCTAssertEqual(decoded["archived_birth_datetime"] as? String, "1990-01-15T08:30:00")
        XCTAssertEqual(decoded["archived_geoname_id"] as? Int, 1816670)

        XCTAssertNil(SyncManager.syncPayloadJson(from: Data("[1, 2]".utf8), contentHash: "h-array"),
                     "顶层非 JSON 对象须拒(数组装不进 payload 字典)")
        XCTAssertNil(SyncManager.syncPayloadJson(from: Data("{broken".utf8), contentHash: "h-broken"),
                     "非合法 JSON 须拒")
        XCTAssertNil(SyncManager.syncPayloadJson(from: Data([0xFF, 0xFE, 0xFD]), contentHash: "h-utf8"),
                     "非 UTF-8 须拒")
    }

    /// 2026-12-05 拍板:服务端重算 hash 与存档不符(BIRTH_HASH_MISMATCH)→ 与缺出生信息
    /// 同走「重新排盘」出口;其它 422(INVALID_INPUT)→ 终态 `.rejected`(同请求重试必
    /// 再失败,章节页不渲染「重试本章」),链跳过该章、不反复重发。
    func testInterpret422_两档处理_hash不符走重新排盘_其它422落终态() async throws {
        XCTAssertEqual(
            UserFacingError.from(
                APIError.backendError(code: "BIRTH_HASH_MISMATCH", message: "m", requestId: nil),
                stage: .interpret),
            .birthInfoUnavailable, "指纹不符 → 重新排盘出口")
        XCTAssertEqual(
            UserFacingError.from(
                APIError.backendError(code: "INVALID_INPUT", message: "body.x: too long", requestId: nil),
                stage: .interpret),
            .requestRejected, "其它 422 → 终态被拒(无重试)")

        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        apiClient.interpretResponder = { req in
            if req.module == ModuleID.m0.rawValue {
                return InterpretResponse(
                    interpretation: "{\"structure_fingerprint\":\"fp\",\"main_axis\":{},\"core_loop\":{}}",
                    promptVersion: 1, cached: false, generatedAt: .now,
                    provider: "anthropic", model: "mock", language: AppLanguage.currentWire)
            }
            throw APIError.backendError(code: "INVALID_INPUT", message: "body.m4_age: bad", requestId: "t")
        }
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let settled = await waitUntil(timeout: 12) {
            if case .rejected? = self.vm.moduleStates[.m1] { return !self.vm.isChainRunning }
            return false
        }
        XCTAssertTrue(settled, "M1 须落终态 .rejected，实际:\(vm.moduleStates)")
        guard case .rejected? = vm.moduleStates[.m1] else { return XCTFail("M1 态不对:\(vm.moduleStates)") }
        // 同请求只发一次:被拒后不得自动重发 M1
        let m1Requests = apiClient.recordedInterpretRequests.filter { $0.module == ModuleID.m1.rawValue }
        XCTAssertEqual(m1Requests.count, 1, "终态被拒不得反复重发,实际发了 \(m1Requests.count) 次")
    }

    /// D4 B1:请求体编码——带 birth(与排盘同一 schema),不带 context /
    /// context_token;非合盘不带 birth_b / compat_context / name_*;target_date
    /// 为 nil 时编码为 null(后端 `date | None`);往返解码一致。
    func testInterpretRequestEncoding_birthPath() throws {
        let birth = Self.beijingRequest()
        let req = InterpretRequest(
            contentHash: "h-encode", module: ModuleID.m1.rawValue,
            birth: birth, userLocalId: "u1", parentFingerprint: "fp")

        let data = try JSONEncoder().encode(req)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let birthJSON = try XCTUnwrap(json["birth"] as? [String: Any])
        XCTAssertEqual(birthJSON["birth_datetime"] as? String, birth.birthDatetime)
        XCTAssertEqual(birthJSON["timezone"] as? String, "Asia/Shanghai")
        XCTAssertEqual(birthJSON["zi_hour_rule"] as? String, birth.ziHourRule)
        XCTAssertNil(json["context"], "birth 路径不得再带 context(后端二选一,带了 422)")
        XCTAssertNil(json["context_token"], "birth 路径带 token 即 422")
        for key in ["birth_b", "compat_context", "name_a", "name_b"] {
            XCTAssertNil(json[key], "非合盘模块不得携带 \(key)(后端 context_source_exclusive)")
        }
        XCTAssertTrue(json["target_date"] is NSNull, "target_date 为 nil 编码为 null,不是缺键")
        XCTAssertEqual(json["parent_fingerprint"] as? String, "fp")

        let decoded = try JSONDecoder().decode(InterpretRequest.self, from: data)
        XCTAssertEqual(decoded.birth, birth)
        XCTAssertEqual(decoded.contentHash, req.contentHash)
        XCTAssertEqual(decoded.parentFingerprint, "fp")
        XCTAssertNil(decoded.targetDate)
        XCTAssertNil(decoded.birthB)
    }

    /// D4 B1:合盘请求——birth(A)+ birth_b + compat_context + name_a / name_b;
    /// 每日请求 target_date 编码为 yyyy-MM-dd 字符串并按同格式解码。
    func testInterpretRequestEncoding_compatAndDailyFields() throws {
        let birthA = Self.beijingRequest()
        let compat = InterpretRequest(
            contentHash: "c-encode", module: "compatibility_free", birth: birthA,
            userLocalId: "u1", birthB: birthA, compatContext: "marriage",
            nameA: "你", nameB: "对方")
        let compatJSON = try XCTUnwrap(
            JSONSerialization.jsonObject(with: JSONEncoder().encode(compat)) as? [String: Any])
        XCTAssertNotNil(compatJSON["birth_b"])
        XCTAssertEqual(compatJSON["compat_context"] as? String, "marriage")
        XCTAssertEqual(compatJSON["name_a"] as? String, "你")
        XCTAssertEqual(compatJSON["name_b"] as? String, "对方")
        XCTAssertNil(compatJSON["context_token"])

        let day = Calendar.current.date(from: DateComponents(year: 2026, month: 12, day: 4, hour: 12))!
        let daily = InterpretRequest(
            contentHash: "d-encode", module: "daily_fortune", birth: birthA, targetDate: day)
        let dailyJSON = try XCTUnwrap(
            JSONSerialization.jsonObject(with: JSONEncoder().encode(daily)) as? [String: Any])
        XCTAssertEqual(dailyJSON["target_date"] as? String, "2026-12-04")
        let decoded = try JSONDecoder().decode(InterpretRequest.self, from: JSONEncoder().encode(daily))
        XCTAssertEqual(
            Calendar.current.dateComponents([.year, .month, .day], from: try XCTUnwrap(decoded.targetDate)),
            DateComponents(year: 2026, month: 12, day: 4))
    }

    /// 回归(2026-09-25):上游输出缺链式字段时,下游必须拦 .pending 不发请求。
    ///
    /// 场景:M1 mock 返回散文(无可解析 innate/defensive)→ M2(已购)必带
    /// innate/defensive → 守卫拦 .pending,不发注定 422 的请求、不烧次数。
    /// 修复前守卫只查 structure_fingerprint → M2 会白发请求(必 422)。
    func testV1ChainPendsDownstreamWhenChainFieldsMissing() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedDeepEntitlement(hash: response.contentHash)
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        // M0/M1 落定后,M2 因缺 innate/defensive 被 .pending(m3 无链式字段照跑)
        let settled = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m1]?.isOk == true
                && self.vm.moduleStates[.m2] == .pending
        }
        XCTAssertTrue(settled, "M1 ok 后 M2 必须因缺 innate/defensive 标 .pending，实际:\(vm.moduleStates)")
        XCTAssertFalse(
            apiClient.recordedInterpretRequests.contains { $0.module == "m2_high_low" },
            "缺链式字段时不得发出 m2 请求(注定 422，浪费每日次数)"
        )
    }

    /// 2026-10-08 排版批次 P1 回归:M4/M5 输入按模块过滤后随请求发送——
    /// 修复前 runSingleV1Module 无条件直传两份持久化输入,orchestrator 契约
    /// 校验「非 m4 带 m4Input / 非 m5 带 m5Input」即 invalidV1ModuleInput:
    /// 用户先填 M4 再填 M5 后,M4/M5 的断点续跑与单章重试全部被拒
    /// (.failed,请求发不出)。镜像翻译链 1731 的口径。
    func test双输入在场_M4M5续跑不拒_请求只带本模块输入() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedDeepEntitlement(hash: response.contentHash)
        // 链字段就位:M0(fingerprint)+ M1(innate)+ M3(ideal_life_structure)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1ChainCacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m3, text: Self.m3ChainCacheJSON)
        // 双输入都在场(hydrate 起手读回 → m4UserInput/m5UserInput 双非 nil)
        DeepUserInputPersistence.saveM4(
            .init(age: 41, concern: "体力"), contentHash: response.contentHash
        )
        DeepUserInputPersistence.saveM5(
            .init(assets: "存款", preference: "保守"), contentHash: response.contentHash
        )

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        let settled = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m4]?.isOk == true
                && self.vm.moduleStates[.m5]?.isOk == true
        }
        XCTAssertTrue(
            settled,
            "双输入在场时 M4/M5 必须可生成(修复前 invalidV1ModuleInput 全拒)，实际:\(vm.moduleStates)"
        )

        guard let m4Req = apiClient.recordedInterpretRequests.last(where: { $0.module == "m4_health" }) else {
            return XCTFail("必须发出 m4_health 请求，实际模块:\(apiClient.recordedInterpretRequests.map(\.module))")
        }
        XCTAssertEqual(m4Req.m4Age, 41)
        XCTAssertNil(m4Req.m5AssetsSummary, "m4 请求不得携带 m5 输入(修复前无条件直传两份)")

        guard let m5Req = apiClient.recordedInterpretRequests.last(where: { $0.module == "m5_wealth" }) else {
            return XCTFail("必须发出 m5_wealth 请求，实际模块:\(apiClient.recordedInterpretRequests.map(\.module))")
        }
        XCTAssertEqual(m5Req.m5AssetsSummary, "存款")
        XCTAssertNil(m5Req.m4Age, "m5 请求不得携带 m4 输入")
    }

    /// 2026-10-08 外评 #6 回归:服务端免费配额 429(QUOTA_EXCEEDED)与本地
    /// 10 次/日池不同源——修复前落 .failed,「重试本章」+ 回前台自动续跑
    /// 反复撞 429。修复后章节落 .dailyLimitReached(禁重试+UTC 零点倒计时),
    /// 不进自动续跑清单,链在达限章处断(不逐章烧 429)。
    func test服务端429_章节落达限态_自动续跑不重试() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        apiClient.interpretResponder = { _ in
            throw APIError.backendError(
                code: "QUOTA_EXCEEDED",
                message: "今日免费解读次数已用完(服务端配额)",
                requestId: nil
            )
        }
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        let limited = await waitUntil(timeout: 10) {
            if case .dailyLimitReached? = self.vm.moduleStates[.m0] { return true }
            return false
        }
        XCTAssertTrue(limited, "429 必须映射 .dailyLimitReached(禁重试态)，实际:\(vm.moduleStates)")
        XCTAssertEqual(
            ChapterRowModel.resolve(
                module: .m0, state: vm.moduleStates[.m0], hasEntitlement: false),
            .retryable,
            "达限章行视觉可进章(章内渲染倒计时而非重试按钮)"
        )
        // 链在达限章断:下游不发注定 429 的请求
        XCTAssertFalse(
            apiClient.recordedInterpretRequests.contains { $0.module == "m1_talent" },
            "达限断链后不得继续请求下游章(反复 429)"
        )

        // 回前台自动续跑入口(resumeV1ChainIfNeeded)不把达限章当可跑项
        let callsAfterLimit = apiClient.recordedInterpretRequests.count
        vm.resumeV1ChainIfNeeded()
        try? await Task.sleep(nanoseconds: 600_000_000)
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.count, callsAfterLimit,
            "达限章不得进自动续跑清单(重试必再 429)"
        )
    }

    // MARK: - 续跑守卫空转(十八轮外评 #3)

    /// reviewer 复现原形:M0 未完成 + 池耗尽 + 已购付费章待生成 → M0
    /// attempt 必本地抛达限(DeepAnalysisError 落 .failed)并断整链
    /// (m0_failed_breaking_chain)。旧 contains 判据只看「存在免扣可跑章」
    /// (m2-m7 nil 已购即计),守卫放行 → 每次回前台起一次空链,M0 反复
    /// 被翻 .failed、横幅闪,零推进。新判据按链串行语义推演:M0 受阻即拦。
    func testResume本地池耗尽_M0未成_守卫拦截() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedDeepEntitlement(hash: response.contentHash)
        while counter.tryConsume(module: "bazi_deep") {}
        XCTAssertEqual(vm.remainingReads, 0, "前置:本地池必须已耗尽")

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        // 等 hydrate 落定(restore + 探测 + resume 判据都在其中),再断言守卫结果
        _ = await waitUntil(timeout: 8) {
            !self.vm.isHydrating && self.vm.inflightHydrateCount == 0
        }
        try? await Task.sleep(nanoseconds: 300_000_000)

        XCTAssertNil(
            vm.moduleStates[.m0],
            "M0 不得被 attempt 翻 .failed(空转源)，实际:\(vm.moduleStates)"
        )
        XCTAssertFalse(vm.isChainRunning, "守卫应 skip(reason=daily_limit)，不起链")
    }

    /// M1(扣次章)受阻 + M0 已成 + 已购:v3 加粗链条(2026-10-10)后 M3/M4
    /// 也消费 M1/M2 输出,「跳过受阻扣次章继续跑 M3」的旧语义已死——
    /// m2-m7 全部依赖 m1,免扣可跑章集合为空 → 续跑守卫(十八轮 #3 判据)
    /// 直接 skip:链不起、M1 不被 attempt 翻 .failed(零空转)、零请求。
    /// 付费链免扣续跑的存活语义由下一条锁定。
    func testResume本地池耗尽_M1受阻_M3依赖链字段拦pending() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedDeepEntitlement(hash: response.contentHash)
        while counter.tryConsume(module: "bazi_deep") {}

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let settled = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m0]?.isOk == true
                && self.vm.moduleStates[.m1] == nil
                && !self.vm.isChainRunning && !self.vm.isHydrating
                && self.vm.inflightHydrateCount == 0
        }
        XCTAssertTrue(settled, """
        M1 受阻(池耗尽)且全链依赖 M1:守卫 skip、链不起、M1 不被空转 attempt。\
        实际:\(vm.moduleStates) isChainRunning=\(vm.isChainRunning)
        """)
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.filter {
                $0.module != ModuleID.m0.rawValue
            }.isEmpty,
            "M1-M7 零请求(不发注定 422/达限的请求)"
        )
    }

    /// 对照面:M0/M1/M2 已成、池耗尽 → 第一个可跑章本身就是免扣付费章,
    /// 守卫放行,M3 照常生成(m1ChainCacheJSON 刻意不含 defensive,M2 行
    /// 由缓存种子提供 threshold,链字段路径上第一个可跑付费章 = M3;
    /// v3 加粗链条后 M3 消费 main_axis/core_loop/innate/threshold)。
    func testResume本地池耗尽_上游已成_付费链仍续跑() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1ChainCacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m2, text: Self.m2ChainCacheJSON)
        try seedDeepEntitlement(hash: response.contentHash)
        while counter.tryConsume(module: "bazi_deep") {}

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let m3Ok = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m3]?.isOk == true
        }
        XCTAssertTrue(m3Ok, "付费章免扣本地池，上游已成时链必须续跑到 M3，实际:\(vm.moduleStates)")
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.contains { $0.module == "m3_system" },
            "M3 必须发出真实请求(免扣 ≠ 不发)"
        )
    }

    // MARK: - 迁移豁免集逐出(十八轮 houduan #4)

    /// 版本 bump 迁移重算期间,generateV1AllModules 把全链重置 .pending 后,
    /// 后续 hydrate 的查询清单(仅 nil/.failed 态)不再含迁移未完成的章——
    /// 修复前 performRestore 整集替换豁免集把它们逐出,M0 重试成功续跑时
    /// M1 的迁移重算恢复扣本地池(十六轮 #1「升版重算扣满本地池」重开)。
    /// 修复 = derive ∪ 保留非 .ok 既有豁免;锁定:M0 三次 attempt 与 M1
    /// 重算全程零本地消耗。
    func testHydrate不逐出pending迁移章_M1迁移重算仍豁免本地池() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        // 本地 v1 行 × 服务端 m0 已 bump v2:m0 自身缺当前行 + m1 血统被
        // 切断 → 首 hydrate derive 豁免集 = {m0, m1}(m2-m7 无本地行不进集)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1CacheJSON)
        apiClient.healthResponder = {
            HealthResponse(
                status: "ok", lunarPythonVersion: "1.4.8-mock",
                model: "bazi-calculate-v1-mock", aiProvider: "anthropic",
                aiModel: "mock-anthropic-model",
                promptVersions: [
                    "m0_structure": 2, "m1_talent": 1, "m2_high_low": 1,
                    "m3_system": 1, "m4_health": 1, "m5_wealth": 1,
                    "m6_dynamics": 1, "m7_manual": 1,
                ])
        }
        // M0 前两次 attempt 失败(制造 .pending 重置 + 逐出窗口),第三次起成功
        let box = AttemptBox()
        apiClient.interpretResponder = { req in
            if req.module == "m0_structure" {
                box.count += 1
                if box.count <= 2 {
                    throw APIError.backendError(
                        code: "AI_PROVIDER_ERROR", message: "服务暂不可用",
                        requestId: nil)
                }
                return InterpretResponse(
                    interpretation: Self.m0CacheJSON,
                    promptVersion: 2, cached: false, generatedAt: .now,
                    provider: "anthropic", model: "mock-anthropic-model",
                    language: "zh")
            }
            return InterpretResponse(
                interpretation: Self.m1CacheJSON,
                promptVersion: 1, cached: false, generatedAt: .now,
                provider: "anthropic", model: "mock-anthropic-model",
                language: "zh")
        }
        let reads0 = vm.remainingReads

        // load#1:hydrate derive {m0,m1} → 续跑链 M0 attempt#1 失败 → 断链
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let firstFailed = await waitUntil(timeout: 10) {
            if case .failed? = self.vm.moduleStates[.m0] { return true }
            return false
        }
        XCTAssertTrue(firstFailed, "前置:M0 首次迁移重算失败，实际:\(vm.moduleStates)")

        // 用户点开卷:全链重置 .pending → M0 attempt#2 失败 → m1-m7 残留 .pending
        vm.generateV1AllModules()
        let secondFailed = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m1] == .pending
                && (self.vm.moduleStates[.m0].map { if case .failed = $0 { return true }; return false } ?? false)
        }
        XCTAssertTrue(secondFailed, "前置:M0 二连败 + m1 落 .pending(逐出窗口)，实际:\(vm.moduleStates)")

        // load#2:同 hash 重入,hydrate 查询清单只含 m0(.failed)——修复前
        // 整集替换把 m1 逐出豁免集;修复后并集保留 → M0 attempt#3 成功后续跑
        // M1 迁移重算,全程零本地消耗
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let m1Ok = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m1]?.isOk == true
        }
        XCTAssertTrue(m1Ok, "M0 重试成功后 M1 迁移重算必须完成，实际:\(vm.moduleStates)")
        XCTAssertEqual(
            vm.remainingReads, reads0,
            "M0 三次 attempt(豁免)+ M1 迁移重算(并集保留豁免)全程不得扣本地池，"
            + "扣了 \(reads0 - vm.remainingReads) 次 = m1 被整集替换逐出(十六轮 #1 重开)"
        )
    }

    /// responder 闭包内可变的 attempt 计数(mock interpret 与测试不在同 actor,
    /// 用引用类型避免值捕获副本)。
    private final class AttemptBox {
        var count = 0
    }

    func testLoadArchivedChartRestoresCachedModulesAsOkCachedTrue() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1CacheJSON)
        let readsBefore = vm.remainingReads

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        let restored = await waitUntil {
            self.vm.moduleStates[.m0] == .ok(text: Self.m0CacheJSON, cached: true)
                && self.vm.moduleStates[.m1] == .ok(text: Self.m1CacheJSON, cached: true)
        }
        XCTAssertTrue(restored, "冷启动回填:M0/M1 缓存必须瞬时回填为 .ok(cached: true)，实际:\(vm.moduleStates)")
        // 免费盘两章已全成 → 无可跑未完成章 → 不起链、不耗次
        XCTAssertFalse(vm.isChainRunning, "全成盘不得自动起链")
        XCTAssertEqual(vm.remainingReads, readsBefore, "回填零 interpret 调用，次数不得消耗")
    }

    func testRestoreRebuildsChainFieldsForDownstream() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedDeepEntitlement(hash: response.contentHash)
        // 只缓存 M0(带 fingerprint + main_axis + core_loop):M1 起必须靠回填
        // 重建的 v1ChainFields 续跑
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)

        // 已购盘:M0 回填跳过,M1 续跑生成,M4/M5 停在 needsInput;
        // M1 若是 .pending = 上游链字段守卫触发(main_axis/core_loop 没重建——
        // 2026-09-25 起 M1 必带这两个字段,M1 .ok 即证明链字段重建成功)。
        // M2/M3/M6/M7 .pending = 其必带字段(innate/defensive/threshold 等)
        // 来自 M1/M2 输出,而 mock M1 返回占位 JSON 无可解析链字段 → 守卫
        // 拦下不发(旧断言曾期望它们 .ok,这正是"发了注定 422 请求"被 mock
        // 掩盖的 bug 表征,已纠正;v3 加粗链条 2026-10-10 起 M3 同样消费
        // innate+threshold,从"M1 无依赖续跑章"归队为依赖 M1/M2 的下游章)。
        let settled = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m1]?.isOk == true
                && self.vm.moduleStates[.m2] == .pending
                && self.vm.moduleStates[.m3] == .pending
                && self.vm.moduleStates[.m6] == .pending
                && self.vm.moduleStates[.m7] == .pending
                && self.vm.moduleStates[.m4] == .needsInput
                && !self.vm.isChainRunning
        }
        XCTAssertTrue(settled, """
        回填 + 续跑:M0 缓存跳过、M1 续跑(证明链字段重建)、\
        M2/M3/M6/M7 缺上游字段拦 .pending、M4/M5 待输入。\
        实际:\(vm.moduleStates) isChainRunning=\(vm.isChainRunning)
        """)
        XCTAssertEqual(
            vm.moduleStates[.m0], .ok(text: Self.m0CacheJSON, cached: true),
            "M0 必须以缓存命中回填，不重跑(续跑链跳过已 ok 章)"
        )
    }

    func testRestoreWritebackSkipsModulesFlippedDuringAwait() async throws {
        // 写回重检回归锁(2026-09-08):performRestore 的 await 窗口内模块翻非可回填态
        // (模拟用户重试落定 .ok)→ 缓存写回不得覆盖其语义态;未翻转的章正常回填。
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1CacheJSON)

        // health 慢 600ms:撑开 performRestore 的 await 窗口供测试确定性翻转状态
        let slow = SlowHealthAPIClient(base: apiClient, delayNanos: 600_000_000)
        let context = container.mainContext
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: slow),
            cacheStore: InterpretationCacheStore(context: context)
        )
        let orchestrator = DeepAnalysisOrchestrator(
            apiClient: slow,
            chartStore: chartStore,
            interpretStore: InterpretationCacheStore(context: context),
            counter: counter,
            interpretationReader: reader,
            userLinkStore: UserSnapshotLinkStore(context: context)
        )
        let slowVM = DeepAnalysisViewModel(
            orchestrator: orchestrator,
            entitlementStore: entitlementStore
        )

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        slowVM.loadArchivedChart(response: response, request: request)
        // 抓 hydrate 在飞窗口:isHydrating=true 覆盖 performRestore 全程(含写回),
        // 600ms 窗口内 30ms 轮询必然先于写回落定
        let inFlight = await waitUntil(timeout: 5) { slowVM.isHydrating }
        XCTAssertTrue(inFlight, "前置:hydrate 已起，await 窗口打开")

        // 前置:翻转时 M1 必须尚未被写回(否则窗口未撑开,用例未测到重检,
        // 显式失败优于静默假绿——极端调度停滞 >600ms 时这里会红)
        XCTAssertNil(slowVM.moduleStates[.m1], "前置失败:await 窗口未撑开(写回已发生)")

        // 模拟 await 窗口内用户动作:M1 翻 .ok(在飞重试落定,非缓存)
        slowVM.moduleStates[.m1] = .ok(text: "M1 在飞重试落定的新正文", cached: false)

        // 等回填收尾:M0 正常回填 + isHydrating 复位
        let settled = await waitUntil(timeout: 5) {
            !slowVM.isHydrating
                && slowVM.moduleStates[.m0] == .ok(text: Self.m0CacheJSON, cached: true)
        }
        XCTAssertTrue(settled, "前置:M0 缓存回填完成，实际:\(slowVM.moduleStates)")

        XCTAssertEqual(
            slowVM.moduleStates[.m1], .ok(text: "M1 在飞重试落定的新正文", cached: false),
            "写回重检:await 窗口内翻 .ok 的章不得被缓存覆盖(老正文/缓存标记都算回归)"
        )
        XCTAssertFalse(slowVM.isChainRunning, "M0/M1 皆终态、付费章无 entitlement → 无可跑，不起链")
    }

    func testHydrateFailureLogsAndSkipsResume() async throws {
        // health 挂(离线):回填整体失败 → 跳过自动续跑,不静默半填、不崩
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)

        let failing = HealthFailingAPIClient(base: apiClient)
        let context = container.mainContext
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: failing),
            cacheStore: InterpretationCacheStore(context: context)
        )
        let orchestrator = DeepAnalysisOrchestrator(
            apiClient: failing,
            chartStore: chartStore,
            interpretStore: InterpretationCacheStore(context: context),
            counter: counter,
            interpretationReader: reader,
            userLinkStore: UserSnapshotLinkStore(context: context)
        )
        let offlineVM = DeepAnalysisViewModel(
            orchestrator: orchestrator,
            entitlementStore: entitlementStore
        )

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        offlineVM.loadArchivedChart(response: response, request: request)
        // 等 hydrate 失败路径落定(health 超时/失败返回的时间余量)
        try await Task.sleep(nanoseconds: 800_000_000)

        XCTAssertTrue(offlineVM.moduleStates.isEmpty, "health 失败 → 回填跳过，目录保持未读(不半填)")
        XCTAssertFalse(offlineVM.isChainRunning, "回填失败不得自动续跑(离线必失败，不制造满屏 failed)")
        guard case .ready = offlineVM.state else {
            return XCTFail("hydrate 失败不得打断主状态机，实际:\(offlineVM.state)")
        }
    }

    func testHydrateKeepsBirthInfoUnavailableState() async throws {
        // 出生信息缺料态无自动恢复路径:hydrate 重入不得把它降级 .pending(那会
        // 白发一次注定失败的请求,并抹掉「重新排盘」指引);用户重新排盘后走换盘
        // 路径自然清态。
        // 观察点:health 恒失败客户端让 hydrate 走到 performRestore 抛错
        // → 不起链,状态停在 hydrate 的降级结果上,断言确定。
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)

        let failing = HealthFailingAPIClient(base: apiClient)
        let context = container.mainContext
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: failing),
            cacheStore: InterpretationCacheStore(context: context)
        )
        let orchestrator = DeepAnalysisOrchestrator(
            apiClient: failing,
            chartStore: chartStore,
            interpretStore: InterpretationCacheStore(context: context),
            counter: counter,
            interpretationReader: reader,
            userLinkStore: UserSnapshotLinkStore(context: context)
        )
        let offlineVM = DeepAnalysisViewModel(
            orchestrator: orchestrator,
            entitlementStore: entitlementStore
        )
        offlineVM.moduleStates[.m0] = .birthInfoUnavailable
        offlineVM.moduleStates[.m3] = .birthInfoUnavailable

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        offlineVM.loadArchivedChart(response: response, request: request)
        try await Task.sleep(nanoseconds: 800_000_000)

        XCTAssertEqual(
            offlineVM.moduleStates[.m0], .birthInfoUnavailable,
            "缺料态不得被 hydrate 降级,实际:\(String(describing: offlineVM.moduleStates[.m0]))")
        XCTAssertEqual(
            offlineVM.moduleStates[.m3], .birthInfoUnavailable,
            "缺料态不得被 hydrate 降级,实际:\(String(describing: offlineVM.moduleStates[.m3]))")
    }

    func testResumeSkippedWhenDayAmbiguous() async throws {
        // 日柱歧义盘:hydrate/resume 双守卫,零 interpret 请求
        let request = Self.beijingRequest()
        let base = try await apiClient.calculateBazi(request: request)
        let response = Self.dayAmbiguousVariant(of: base)

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        try await Task.sleep(nanoseconds: 800_000_000)

        XCTAssertTrue(vm.moduleStates.isEmpty, "日柱歧义 → 回填与续跑全拦(S07 纵深防御)")
        XCTAssertFalse(vm.isChainRunning)
    }

    func testResumeSkippedWhenDailyLimitExhausted() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        // 耗尽每日池(isolated counter 从零配额起;上限与配置一致,循环到拒绝为止)
        var consumed = 0
        while counter.tryConsume(module: "bazi_deep") && consumed < 50 { consumed += 1 }
        XCTAssertEqual(vm.remainingReads, 0, "前置:次数已耗尽(实际消耗 \(consumed) 次)")

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        try await Task.sleep(nanoseconds: 800_000_000)

        XCTAssertTrue(vm.moduleStates.isEmpty, "次数耗尽 → 自动续跑跳过(CTA limit ghost 承担人话解释)")
        XCTAssertFalse(vm.isChainRunning)
    }

    func testSameHashReloadKeepsExistingStates() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1CacheJSON)

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let restored = await waitUntil {
            self.vm.moduleStates[.m1] == .ok(text: Self.m1CacheJSON, cached: true)
        }
        XCTAssertTrue(restored, "前置:首载已回填")

        // 同 hash 重入(取消补时辰 / Tab 重挂):既有章节态不清洗、不闪回 pending
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        XCTAssertEqual(vm.moduleStates[.m0], .ok(text: Self.m0CacheJSON, cached: true), "同 hash 重入不得清章节态")
        XCTAssertEqual(vm.moduleStates[.m1], .ok(text: Self.m1CacheJSON, cached: true))
    }

    func testChartChangeResetsChainFlag() async throws {
        let requestA = Self.beijingRequest()
        let responseA = try await apiClient.calculateBazi(request: requestA)
        // 只缓存 M0:M1 缺 → 回填后自动续跑 M1(链在跑的窗口)
        try seedV1Cache(hash: responseA.contentHash, module: .m0, text: Self.m0CacheJSON)
        let requestB = BaziCalculateRequest(
            birthDatetime: "1995-11-03T08:00:00",
            timezone: "Asia/Urumqi",
            gender: "female",
            longitude: 87.62,
            latitude: nil,
            placeName: "自定义地点",
            geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        let responseB = try await apiClient.calculateBazi(request: requestB)

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseA, request: requestA)
        vm.loadArchivedChart(response: responseA, request: requestA)
        let chainStarted = await waitUntil { self.vm.isChainRunning }
        XCTAssertTrue(chainStarted, "前置:M1 未完成 → 回填后自动续跑(链在跑)")

        // 换盘:链标志必须**同步**复位(不等取消协作落地),否则新盘 resume 被旧标志拦
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseB, request: requestB)
        vm.loadArchivedChart(response: responseB, request: requestB)
        XCTAssertFalse(vm.isChainRunning, "换盘必须同步清链标志，防新盘续跑被旧标志误拦")
        XCTAssertTrue(vm.moduleStates.isEmpty, "换盘清洗:旧盘章节态不得残留")
    }

    // MARK: - #7(2026-10-02):M4/M5 用户输入按盘隔离 + 补时辰 remap 迁移

    /// 换盘清洗 M4/M5 输入(A 的年龄/关注点不得给 B 用),新盘按自己 hash
    /// 读回已存输入;切回 A 无缝恢复。
    func test换盘清M4输入_新盘按hash读回() async throws {
        let requestA = Self.beijingRequest()
        let responseA = try await apiClient.calculateBazi(request: requestA)
        let requestB = BaziCalculateRequest(
            birthDatetime: "1995-11-03T08:00:00",
            timezone: "Asia/Urumqi",
            gender: "female",
            longitude: 87.62,
            latitude: nil,
            placeName: "自定义地点",
            geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        let responseB = try await apiClient.calculateBazi(request: requestB)
        XCTAssertNotEqual(responseA.contentHash, responseB.contentHash, "前置:必须两张盘")
        // 耗尽配额:压掉自动起链噪音(本用例只看输入态)
        for _ in 0..<DailyReadCounter.ReadLimit.globalDaily {
            _ = counter.tryConsume(module: "bazi_deep")
        }

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseA, request: requestA)
        vm.loadArchivedChart(response: responseA, request: requestA)
        _ = await waitUntil { !self.vm.isHydrating }
        vm.submitM4Input(age: 42, concern: "睡眠")
        XCTAssertEqual(vm.m4UserInput?.age, 42, "前置:A 盘已提交 M4 输入")

        // 换 B:清洗后输入为 nil(不得沿用 A 的),B 无存档输入保持 nil
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseB, request: requestB)
        vm.loadArchivedChart(response: responseB, request: requestB)
        _ = await waitUntil { !self.vm.isHydrating }
        XCTAssertNil(vm.m4UserInput, "换盘后不得沿用 A 盘的 M4 输入(B 用会是别人的关注点)")

        // 切回 A:hydrate 起手按 hash 读回 A 的已存输入
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseA, request: requestA)
        vm.loadArchivedChart(response: responseA, request: requestA)
        let restored = await waitUntil { self.vm.m4UserInput != nil && !self.vm.isHydrating }
        XCTAssertTrue(restored, "切回 A 必须按 hash 读回 A 的输入")
        XCTAssertEqual(vm.m4UserInput?.age, 42)
        XCTAssertEqual(vm.m4UserInput?.concern, "睡眠")
    }

    /// 补时辰 remap:老 hash 下的 M4/M5 输入迁移到新 hash(不覆盖新 hash
    /// 已有输入;老 key 保留可回溯)。
    func test补时辰remap迁移M4M5输入到新hash() {
        let oldHash = "remap-old-hash"
        let newHash = "remap-new-hash"
        let occupiedHash = "remap-occupied-hash"
        defer {
            [oldHash, newHash, occupiedHash].forEach {
                UserDefaults.standard.removeObject(forKey: DeepUserInputPersistence.m4KeyPrefix + $0)
                UserDefaults.standard.removeObject(forKey: DeepUserInputPersistence.m5KeyPrefix + $0)
            }
        }

        // 无迁移可做(老 hash 无输入)→ 不写新键
        DeepUserInputPersistence.remapHash(from: oldHash, to: newHash)
        XCTAssertNil(DeepUserInputPersistence.loadM4(contentHash: newHash))

        // M4+M5 迁移
        DeepUserInputPersistence.saveM4(.init(age: 41, concern: "疲劳"), contentHash: oldHash)
        DeepUserInputPersistence.saveM5(.init(assets: "存款稳定", preference: "保守"), contentHash: oldHash)
        DeepUserInputPersistence.remapHash(from: oldHash, to: newHash)
        XCTAssertEqual(DeepUserInputPersistence.loadM4(contentHash: newHash)?.concern, "疲劳", "M4 输入应迁移到新 hash")
        XCTAssertEqual(DeepUserInputPersistence.loadM5(contentHash: newHash)?.preference, "保守", "M5 输入应迁移到新 hash")
        XCTAssertNotNil(DeepUserInputPersistence.loadM4(contentHash: oldHash), "老 key 保留(可回溯语义)")

        // 新 hash 已有输入 → 不覆盖
        DeepUserInputPersistence.saveM4(.init(age: 20, concern: "新输入"), contentHash: occupiedHash)
        DeepUserInputPersistence.remapHash(from: oldHash, to: occupiedHash)
        XCTAssertEqual(
            DeepUserInputPersistence.loadM4(contentHash: occupiedHash)?.concern, "新输入",
            "目标 hash 已有输入不得被老 hash 的值覆盖"
        )

        // 同 hash(防御位)→ 无操作
        DeepUserInputPersistence.remapHash(from: newHash, to: newHash)
        XCTAssertEqual(DeepUserInputPersistence.loadM4(contentHash: newHash)?.concern, "疲劳")
    }

    // MARK: - R4 换盘 M4/M5 输入分流(bug 分支,2026-10-02 review)

    /// 真换人:A 盘的 M4/M5 输入不得串进 B 盘;B 盘自己持久化的值要能读回。
    /// (L2 改「内存为 nil 才读持久化」后,换盘不清内存 = B 盘永远读不回自己的值。)
    func test换人切换_清M4M5输入_B盘读回自己的值() async throws {
        let requestA = Self.beijingRequest()
        let responseA = try await apiClient.calculateBazi(request: requestA)
        DeepUserInputPersistence.saveM4(
            .init(age: 41, concern: "A的困惑"), contentHash: responseA.contentHash
        )
        let requestB = BaziCalculateRequest(
            birthDatetime: "1995-11-03T08:00:00",
            timezone: "Asia/Urumqi",
            gender: "female",
            longitude: 87.62,
            latitude: nil,
            placeName: "自定义地点",
            geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        let responseB = try await apiClient.calculateBazi(request: requestB)
        DeepUserInputPersistence.saveM4(
            .init(age: 28, concern: "B的困惑"), contentHash: responseB.contentHash
        )

        // A 盘:hydrate 起手读回 A 的输入
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseA, request: requestA)
        vm.loadArchivedChart(response: responseA, request: requestA)
        _ = await waitUntil(timeout: 10) { self.vm.m4UserInput != nil }
        XCTAssertEqual(vm.m4UserInput?.concern, "A的困惑", "前置:A 盘已读回自己的输入")

        // 换 B 盘:内存清空 → hydrate 按新 hash 读回 B 的输入(不是 A 的)
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseB, request: requestB)
        vm.loadArchivedChart(response: responseB, request: requestB)
        XCTAssertNil(vm.m4UserInput, "换人切换必须同步清内存输入(再由 hydrate 读回)")
        _ = await waitUntil(timeout: 10) { self.vm.m4UserInput != nil }
        XCTAssertEqual(vm.m4UserInput?.age, 28, "B 盘必须读回自己的持久化输入")
        XCTAssertEqual(vm.m4UserInput?.concern, "B的困惑", "A 盘输入不得串进 B 盘")
    }

    /// R4 修订(2026-10-06 review 核实):换盘守卫不再做「三柱一致即同人」的
    /// 兜底 remap——同一天出生的两人(无时辰 A → 有时辰 B,年/月/日三柱一致)
    /// 会命中旧判据,把 A 的年龄/健康关注串进 B 的盘并持久化(隐私串盘)。
    /// 同人补时辰的输入沿用只认 AddHourViewModel.submit 的显式 remap
    /// (见 AddHourFlowTests);本用例钉住守卫侧不再发生兜底迁移。
    func test同日生换盘_不得兜底迁移M4M5输入() async throws {
        let requestKnown = Self.beijingRequest()  // 有时柱形态(「另一人」B)
        let responseKnown = try await apiClient.calculateBazi(request: requestKnown)
        let responseSameDayNoHour = Self.hourUnknownVariant(of: responseKnown)
        DeepUserInputPersistence.saveM4(
            .init(age: 41, concern: "A的隐私"), contentHash: responseSameDayNoHour.contentHash
        )
        defer {
            [responseSameDayNoHour.contentHash, responseKnown.contentHash].forEach {
                UserDefaults.standard.removeObject(forKey: DeepUserInputPersistence.m4KeyPrefix + $0)
                UserDefaults.standard.removeObject(forKey: DeepUserInputPersistence.m5KeyPrefix + $0)
            }
        }

        // 无时辰盘:hydrate 读回 A 的输入
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseSameDayNoHour, request: requestKnown)
        vm.loadArchivedChart(response: responseSameDayNoHour, request: requestKnown)
        _ = await waitUntil(timeout: 10) { self.vm.m4UserInput != nil }
        XCTAssertEqual(vm.m4UserInput?.concern, "A的隐私", "前置:无时辰盘已读回输入")

        // 同年月日、时柱从无到有的换盘(修复前 isSamePersonHourAddition 兜底
        // 命中并 remap):不得把 A 的隐私输入迁移到 B 的 hash
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: responseKnown, request: requestKnown)
        vm.loadArchivedChart(response: responseKnown, request: requestKnown)
        XCTAssertNil(
            DeepUserInputPersistence.loadM4(contentHash: responseKnown.contentHash),
            "同日生换盘不得兜底迁移隐私输入(修复前经三柱判据串盘)"
        )
        XCTAssertNil(vm.m4UserInput, "换盘恒清内存输入(#7 统一口径)")
    }

    /// 从既有响应构造时辰未知变体(pillars.hour = nil + 独立 hash;
    /// 年/月/日柱与原盘一致,模拟同人「补时辰前」的形态)。
    private static func hourUnknownVariant(of base: BaziResponse) -> BaziResponse {
        BaziResponse(
            contentHash: base.contentHash + "-nohour",
            trueSolarTime: base.trueSolarTime,
            trueSolarOffsetMinutes: base.trueSolarOffsetMinutes,
            utcOffsetSeconds: base.utcOffsetSeconds,
            pillars: PillarsDTO(
                year: base.pillars.year, month: base.pillars.month,
                day: base.pillars.day, hour: nil
            ),
            mingGong: base.mingGong, shenGong: base.shenGong, taiYuan: base.taiYuan,
            elementBalance: base.elementBalance,
            favorableElements: base.favorableElements,
            unfavorableElements: base.unfavorableElements,
            dayMasterStrength: base.dayMasterStrength,
            tiaoshouApplied: base.tiaoshouApplied,
            xijiMethod: base.xijiMethod, patternHint: base.patternHint,
            shensha: base.shensha, luckPillars: base.luckPillars,
            currentLuckPillar: base.currentLuckPillar,
            currentYearPillar: base.currentYearPillar,
            currentDayPillar: base.currentDayPillar,
            currentHourPillar: base.currentHourPillar,
            calcRuleSnapshot: base.calcRuleSnapshot,
            boundaryWarning: base.boundaryWarning,
            yearBranchZodiac: base.yearBranchZodiac,
            yearBranchFriends: base.yearBranchFriends,
            yearBranchClash: base.yearBranchClash,
            meta: base.meta
        )
    }

    /// 从既有响应构造日柱歧义变体(pillars.day = nil → hourUnknownGate = .dayAmbiguous)。
    private static func dayAmbiguousVariant(of base: BaziResponse) -> BaziResponse {
        BaziResponse(
            contentHash: base.contentHash,
            trueSolarTime: base.trueSolarTime,
            trueSolarOffsetMinutes: base.trueSolarOffsetMinutes,
            utcOffsetSeconds: base.utcOffsetSeconds,
            pillars: PillarsDTO(
                year: base.pillars.year, month: base.pillars.month,
                day: nil, hour: base.pillars.hour
            ),
            mingGong: base.mingGong, shenGong: base.shenGong, taiYuan: base.taiYuan,
            elementBalance: base.elementBalance,
            favorableElements: base.favorableElements,
            unfavorableElements: base.unfavorableElements,
            dayMasterStrength: base.dayMasterStrength,
            tiaoshouApplied: base.tiaoshouApplied,
            xijiMethod: base.xijiMethod, patternHint: base.patternHint,
            shensha: base.shensha, luckPillars: base.luckPillars,
            currentLuckPillar: base.currentLuckPillar,
            currentYearPillar: base.currentYearPillar,
            currentDayPillar: base.currentDayPillar,
            currentHourPillar: base.currentHourPillar,
            calcRuleSnapshot: base.calcRuleSnapshot,
            boundaryWarning: base.boundaryWarning,
            yearBranchZodiac: base.yearBranchZodiac,
            yearBranchFriends: base.yearBranchFriends,
            yearBranchClash: base.yearBranchClash,
            meta: base.meta
        )
    }

    // MARK: - 补购批跑夹具(第二十轮外评 #1-#4)

    /// m2 依赖的链字段齐备版 M1 缓存行(m0CacheJSON 已带 fingerprint/
    /// main_axis/core_loop,此处补 m2 必需的 innate/defensive)。
    private static let m1FullChainJSON =
        "{\"innate\":{\"behavior\":\"稳\"},\"defensive\":{\"habit\":\"慢\"},\"one_leverage\":\"聚焦\"}"

    private static func stubInterpretResponse() -> InterpretResponse {
        // threshold/switch_actions:M2 输出被 extractChainFields 提取供
        // M3/M6/M7(v3 加粗链条起 M3 必带 threshold),纯 {"ok":true} 会把
        // M3 拦在 .pending。
        InterpretResponse(
            interpretation:
                "{\"ok\":true,\"threshold\":{\"environment\":{\"enables\":\"自主\"}},\"switch_actions\":[\"复盘\"]}",
            promptVersion: 1, cached: false,
            generatedAt: .now, provider: "anthropic", model: "mock-anthropic-model",
            language: "zh")
    }

    /// 补购批跑夹具:m0/m1/m4-m7 缓存回填 .ok,m2/m3 置 .locked(付费墙态,
    /// 模拟用户已见锁章、即将补购);快照带出生信息原料(archived_*)。
    /// VM 到 .ready 且链静默后返回。
    private func setUpLockedPaidModules() async throws -> (BaziResponse, BaziCalculateRequest) {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)

        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1FullChainJSON)
        for module in [ModuleID.m4, .m5, .m6, .m7] {
            try seedV1Cache(hash: response.contentHash, module: module, text: "{\"ok\":true}")
        }

        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let settled = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m0]?.isOk == true
                && self.vm.moduleStates[.m1]?.isOk == true
                && !self.vm.isChainRunning && !self.vm.isHydrating
                && self.vm.inflightHydrateCount == 0
        }
        XCTAssertTrue(settled, "前置:免费章回填 .ok 且链静默，实际:\(vm.moduleStates)")
        vm.moduleStates[.m2] = .locked
        vm.moduleStates[.m3] = .locked
        return (response, request)
    }

    /// 🟡#6(第二十轮外评):豁免集「非 .ok」过滤必须后置于本轮回填写回。
    /// 场景:m1 在豁免集(升版迁移中),后续 hydrate 恰把它回填 .ok(上游
    /// m0 已补上当前版本行)——修复前过滤读的是回填前状态,一次性豁免残留,
    /// 之后全链再生成时 m1 不扣本地次数;修复后本轮回填成功的章即时出集。
    /// 锁定:再生成后 m0+m1 各扣 1 次(修复前 m1 豁免残留只扣 1 次)。
    func test豁免章本轮回填ok_即时出集_再生成恢复计费() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        // 本地 v1 行 × 服务端 m0 已 bump v2:m0 缺当前行 + m1 血统被切断 →
        // 首 hydrate derive 豁免集 = {m0, m1}(同 testHydrate不逐出pending迁移章)
        try seedV1Cache(hash: response.contentHash, module: .m0, text: Self.m0CacheJSON)
        try seedV1Cache(hash: response.contentHash, module: .m1, text: Self.m1CacheJSON)
        apiClient.healthResponder = {
            HealthResponse(
                status: "ok", lunarPythonVersion: "1.4.8-mock",
                model: "bazi-calculate-v1-mock", aiProvider: "anthropic",
                aiModel: "mock-anthropic-model",
                promptVersions: [
                    "m0_structure": 2, "m1_talent": 1, "m2_high_low": 1,
                    "m3_system": 1, "m4_health": 1, "m5_wealth": 1,
                    "m6_dynamics": 1, "m7_manual": 1,
                ])
        }
        let box = AttemptBox()
        apiClient.interpretResponder = { req in
            if req.module == "m0_structure" {
                box.count += 1
                if box.count <= 1 {
                    throw APIError.backendError(
                        code: "AI_PROVIDER_ERROR", message: "服务暂不可用",
                        requestId: nil)
                }
                return InterpretResponse(
                    interpretation: Self.m0CacheJSON,
                    promptVersion: 2, cached: false, generatedAt: .now,
                    provider: "anthropic", model: "mock-anthropic-model",
                    language: "zh")
            }
            return InterpretResponse(
                interpretation: Self.m1CacheJSON,
                promptVersion: 1, cached: false, generatedAt: .now,
                provider: "anthropic", model: "mock-anthropic-model",
                language: "zh")
        }

        // load#1:derive 豁免 {m0,m1};M0 attempt#1 失败断链(m1 留在豁免集)
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let firstFailed = await waitUntil(timeout: 10) {
            if case .failed? = self.vm.moduleStates[.m0] { return true }
            return false
        }
        XCTAssertTrue(firstFailed, "前置:M0 首次迁移重算失败，实际:\(vm.moduleStates)")

        // 用户手动重试 M0:attempt#2 成功 → 当前版本行落库 + m0 出集
        vm.retryV1Module(.m0)
        let m0Ok = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m0]?.isOk == true
        }
        XCTAssertTrue(m0Ok, "前置:M0 重试成功，实际:\(vm.moduleStates)")

        // load#2:上游已成 → m1 血统恢复,本轮回填补上 .ok——修复前豁免残留
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let m1Backfilled = await waitUntil(timeout: 10) {
            self.vm.moduleStates[.m1] == .ok(text: Self.m1CacheJSON, cached: true)
        }
        XCTAssertTrue(
            m1Backfilled,
            "前置:m1 本轮回填 .ok(cached)(上游 m0 当前版本行已补)，实际:\(String(describing: vm.moduleStates[.m1]))")
        let idle = await waitUntil(timeout: 10) {
            !self.vm.isChainRunning && !self.vm.isHydrating && self.vm.inflightHydrateCount == 0
        }
        XCTAssertTrue(idle)
        let reads0 = vm.remainingReads

        // 全链再生成:m0(重试成功已出集)+ m1(修复后本轮回填即时出集)各扣
        // 1 次;m2-m7 无 entitlement 落 .locked 不扣
        vm.generateV1AllModules()
        let regenDone = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m0]?.isOk == true
                && self.vm.moduleStates[.m1]?.isOk == true
        }
        XCTAssertTrue(regenDone, "再生成必须完成，实际:\(vm.moduleStates)")
        XCTAssertEqual(
            reads0 - vm.remainingReads, 2,
            "m0 与 m1 再生成各扣 1 次(修复前 m1 一次性豁免残留，只扣 1 次)"
        )
    }

    // MARK: - D1(2026-11-06):Entitlement userId 双轨被 UI 守卫消费

    /// 跨设备/重装场景:entitlement 行挂在 userId 维度(synchronizeFromBackend
    /// 从云端拉回的形态),userLocalId 是新装 UUID。守卫(hasDeepEntitlement)
    /// 必须命中 userId 轨——只传 userLocalId 会把已购内容误判未购。
    func testHasDeepEntitlement_跨设备userId轨道命中() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        let crossDeviceLocalId = "install-uuid-\(UUID().uuidString.prefix(6))"
        let backendUserId = "11111111-2222-3333-4444-555555555555"

        // 登录态:keychain 写 qicompassUserId(UserIdentity.isAuthenticated 判据)
        try KeychainHelper.saveString(backendUserId, for: .qicompassUserId)
        defer { try? KeychainHelper.delete(.qicompassUserId) }

        // 云端同步落档形态:userId 维度 + 旧设备的 userLocalId
        try entitlementStore.upsert(
            transactionId: "tx-crossdevice-\(response.contentHash.prefix(6))",
            productId: AppleProductID.deepAnalysisSingle,
            contentHash: response.contentHash,
            module: EntitlementModule.baziDeep,
            userLocalId: crossDeviceLocalId,
            userId: backendUserId,
            purchasedAt: .now,
            originalPurchaseDate: .now
        )

        XCTAssertTrue(
            vm.hasDeepEntitlement(contentHash: response.contentHash),
            "登录态守卫必须经 userId 轨命中跨设备 entitlement"
        )

        // 退出登录(keychain 清):isAuthenticated=false → 不传 userId 轨,
        // userLocalId 兜底也 miss(行属旧设备)→ 未购。证明命中的确实是 userId 轨。
        try KeychainHelper.delete(.qicompassUserId)
        XCTAssertFalse(
            vm.hasDeepEntitlement(contentHash: response.contentHash),
            "未登录不查 userId 轨;userLocalId 兜底 miss 时须如实未购"
        )
    }

    // MARK: - B4(2026-11-06):本地池达限落达限态(无死重试)+ 拍板① 保持

    /// 本地池耗尽时免费章抛 DeepAnalysisError.dailyLimitReached——原落
    /// .failed 渲染可无限点的「重试本章」死按钮;修复后落 .dailyLimitReached
    /// (禁重试 + 倒计时)。无已购场景链断,m1 不被触碰。
    func testRunV1Chain_本地池达限_落达限态_链断() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let idle0 = await waitUntil(timeout: 10) {
            !self.vm.isChainRunning && !self.vm.isHydrating && self.vm.inflightHydrateCount == 0
        }
        XCTAssertTrue(idle0)

        // 排空本地池(隔离 counter,10 次/日)
        for _ in 0..<DailyReadCounter.ReadLimit.globalDaily {
            _ = counter.tryConsume(module: "test.drainer")
        }
        XCTAssertEqual(vm.remainingReads, 0)

        vm.generateV1AllModules()
        let settled = await waitUntil(timeout: 10) {
            if case .dailyLimitReached = self.vm.moduleStates[.m0] { return true }
            return false
        }
        XCTAssertTrue(
            settled,
            "m0 本地池达限必须落 .dailyLimitReached(禁重试态)，实际:\(String(describing: vm.moduleStates[.m0]))"
        )
        if case .dailyLimitReached(let nextReset) = vm.moduleStates[.m0] {
            XCTAssertGreaterThan(nextReset, Date(), "nextReset = 本地午夜，须在未来")
        }
        let idle = await waitUntil(timeout: 10) { !self.vm.isChainRunning }
        XCTAssertTrue(idle)
        // generateV1AllModules 起手把全部章重置 .pending:链在 m0 处断 →
        // m1 保持 .pending(链若继续,m1 会跑并同样落 .dailyLimitReached)
        XCTAssertEqual(
            vm.moduleStates[.m1], .pending,
            "无已购(quotaFreeAhead=false)断链，m1 不被跑(保持 reset 后的 .pending)"
        )
    }

    /// 拍板①(十七轮):本地池耗尽 + 已购(免扣付费章可跑)→ 链**不**断,
    /// m4/M5 照常落 .needsInput(链继续走到的证据),达限章保留禁重试态。
    func testRunV1Chain_本地池达限_已购链继续_拍板一保持() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        try entitlementStore.upsert(
            transactionId: "tx-quota1-\(response.contentHash.prefix(6))",
            productId: AppleProductID.deepAnalysisSingle,
            contentHash: response.contentHash,
            module: EntitlementModule.baziDeep,
            userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now,
            originalPurchaseDate: .now
        )
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let idle0 = await waitUntil(timeout: 10) {
            !self.vm.isChainRunning && !self.vm.isHydrating && self.vm.inflightHydrateCount == 0
        }
        XCTAssertTrue(idle0)

        // 预排 9 次:m0 消费第 10 次 → m1 本地抛达限(免费章只有 m0/m1)
        for _ in 0..<(DailyReadCounter.ReadLimit.globalDaily - 1) {
            _ = counter.tryConsume(module: "test.drainer")
        }

        vm.generateV1AllModules()
        // 断链判定的行为证据:链继续走到 m4/m5(generateV1AllModules 起手把
        // 全章重置 .pending,m4/m5 再落 .needsInput = 链确实走过了 m0/m1 的
        // 本地池达限;链若在 m0 断,m4/m5 将停留 .pending)
        let settled = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m4] == .needsInput
                && self.vm.moduleStates[.m5] == .needsInput
                && self.vm.moduleStates[.m2] == .pending
                && !self.vm.isChainRunning
        }
        XCTAssertTrue(
            settled,
            "已购 + 本地池在 m1 处耗尽:链须继续走完(m4/m5 落 .needsInput)，实际:\(vm.moduleStates)"
        )
        guard case .dailyLimitReached = vm.moduleStates[.m1] else {
            return XCTFail(
                "m1 本地池达限须落 .dailyLimitReached(禁重试态)，实际:\(String(describing: vm.moduleStates[.m1]))"
            )
        }
        // m2 缺 m1 链字段(innate/defensive)→ 链内标 .pending 不发请求
        XCTAssertEqual(vm.moduleStates[.m2], .pending)
        XCTAssertFalse(
            apiClient.recordedInterpretRequests.contains { $0.module == ModuleID.m2.rawValue },
            "m2 缺上游链字段不得白发请求"
        )
    }

    // MARK: - B1(2026-11-06):断链残留 pending + 链停的续跑入口

    /// 引导态 CTA 的动作是 resumeV1ChainIfNeeded:pending 残留 + 链停时调用
    /// 必须真正起链(渲染分诊的纯模型半边在 DeepAnalysisChapterRowTests)。
    func testResumeV1ChainIfNeeded_断链残留pending链停_续跑起链() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        // D4 B1:loadArchivedChart 契约 = 盘已存档;birth 路径要从存档重建出生信息,先落档
        try chartStore.upsert(response: response, request: request)
        vm.loadArchivedChart(response: response, request: request)
        let idle0 = await waitUntil(timeout: 10) {
            !self.vm.isChainRunning && !self.vm.isHydrating && self.vm.inflightHydrateCount == 0
        }
        XCTAssertTrue(idle0)
        // 自动链已把 m0/m1 跑 ok;人为造断链残留:m1 整体拿掉回 pending 形态
        // (等价「上游断链后残留」),链停。
        vm.moduleStates[.m1] = .pending
        XCTAssertFalse(vm.isChainRunning)

        vm.resumeV1ChainIfNeeded()

        XCTAssertTrue(vm.isChainRunning, "续跑入口必须起链")
        let m1Ran = await waitUntil(timeout: 12) {
            self.apiClient.recordedInterpretRequests.contains {
                $0.module == ModuleID.m1.rawValue
            }
        }
        XCTAssertTrue(m1Ran, "续跑链必须对残留 pending 章发请求")
        let idle = await waitUntil(timeout: 10) { !self.vm.isChainRunning }
        XCTAssertTrue(idle)
    }

    // MARK: - A2(2026-11-06):存档直读 hero 用精确钟面

    /// payload 有 archived_birth_datetime(3695b6a 起注入)→ archivedDisplayRequest
    /// 必须原样用用户输入的裸墙钟(真太阳时近似钟面在 DST 边界会错);
    /// 老 payload 缺 key → 回退真太阳时派生,不崩。
    func testArchivedDisplayRequest_精确钟面优先_老payload回退() async throws {
        let request = Self.beijingRequest()
        let response = try await apiClient.calculateBazi(request: request)
        let result = try chartStore.upsert(response: response, request: request)

        XCTAssertEqual(
            result.snapshot.archivedDisplayRequest.birthDatetime,
            request.birthDatetime,
            "有 archived_birth_datetime 时 hero 钟面 = 用户输入墙钟(非真太阳时近似)"
        )

        // 老 payload:剥掉 archived_birth_datetime key(2026-10-08 之前形状)
        let stored = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        let original = try APICoder.decoder.decode(BaziResponse.self, from: stored.payload)
        XCTAssertNotNil(original.archivedBirthDatetime, "前置:新档确有该字段")
        let data = try APICoder.encoder.encode(response)
        var root = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        root.removeValue(forKey: "archived_birth_datetime")
        stored.payload = try JSONSerialization.data(withJSONObject: root)

        let fallback = stored.archivedDisplayRequest
        XCTAssertEqual(fallback.timezone, "Asia/Shanghai")
        XCTAssertFalse(
            fallback.birthDatetime.isEmpty,
            "老 payload 回退真太阳时派生，不崩且仍出钟面"
        )
    }

    // MARK: - A3(2026-11-06):Profile 出生年份按出生地时区

    /// 跨年钟面(北京 1994-01-01 凌晨 = 纽约 1993-12-31 晚):
    /// Calendar.current 会取到 1993,出生地时区取年必须是 1994。
    func testProfileBirthYear_出生地时区取年_跨年不漂移() throws {
        var beijing = Calendar(identifier: .gregorian)
        beijing.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        let instant = beijing.date(from: DateComponents(
            year: 1994, month: 1, day: 1, hour: 0, minute: 30))!

        let snapshot = ChartSnapshot(
            contentHash: "a3-crossyear",
            birthSolarTime: instant,
            gender: "male",
            cityLongitude: 116.4,
            cityTimezone: "Asia/Shanghai",
            cityName: "北京",
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data()
        )
        XCTAssertEqual(
            ProfileView.birthYear(of: snapshot), 1994,
            "出生年份按出生地钟面取，不随设备时区跨年漂移"
        )

        // 老快照 cityTimezone nil:兜底设备时区,只断言不崩且有值
        let legacy = ChartSnapshot(
            contentHash: "a3-legacy",
            birthSolarTime: instant,
            gender: "male",
            cityLongitude: 116.4,
            cityTimezone: nil,
            cityName: nil,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data()
        )
        _ = ProfileView.birthYear(of: legacy)
    }
}

// MARK: - Test Doubles

/// health 延迟后转发、其余透传 Mock(测 performRestore 写回重检:撑开 await 窗口)。
private final class SlowHealthAPIClient: APIClient {
    private let base: MockAPIClient
    private let delayNanos: UInt64
    init(base: MockAPIClient, delayNanos: UInt64) {
        self.base = base
        self.delayNanos = delayNanos
    }

    func health() async throws -> HealthResponse {
        try await Task.sleep(nanoseconds: delayNanos)
        return try await base.health()
    }
    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse {
        try await base.calculateBazi(request: request)
    }
    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse {
        try await base.compatibility(request: request)
    }
    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        try await base.dailyFortune(request: request)
    }
    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        try await base.interpret(request: request)
    }
    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse {
        try await base.redeem(request: request)
    }
    func entitlementList() async throws -> EntitlementListResponse {
        try await base.entitlementList()
    }
    func signIn(request: SignInRequest) async throws -> SignInResponse {
        try await base.signIn(request: request)
    }
    func syncPull() async throws -> SyncPullResponse { try await base.syncPull() }
    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse {
        try await base.syncPush(request: request)
    }
}

/// health 恒失败、其余转发 Mock(测 hydrate 失败路径:回填跳过 + 自动续跑不发起)。
private final class HealthFailingAPIClient: APIClient {
    private enum HealthFailError: Error {
        case offline
    }

    private let base: MockAPIClient
    init(base: MockAPIClient) { self.base = base }

    func health() async throws -> HealthResponse { throw HealthFailError.offline }
    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse {
        try await base.calculateBazi(request: request)
    }
    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse {
        try await base.compatibility(request: request)
    }
    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        try await base.dailyFortune(request: request)
    }
    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        try await base.interpret(request: request)
    }
    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse {
        try await base.redeem(request: request)
    }
    func entitlementList() async throws -> EntitlementListResponse {
        try await base.entitlementList()
    }
    func signIn(request: SignInRequest) async throws -> SignInResponse {
        try await base.signIn(request: request)
    }
    func syncPull() async throws -> SyncPullResponse { try await base.syncPull() }
    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse {
        try await base.syncPush(request: request)
    }
}

// MARK: - T5 钟面出生日期展示(2026-11-22 竞品差评对照;wallBirthDate* + 消费方)

extension DeepAnalysisArchiveLoadTests {
    /// 构造带 archived_birth_datetime 的 payload(用户当初输入的裸墙钟)。
    /// throws + 调用方 try:编码失败走测试失败信息,不裸强解。
    private static func wallPayload(_ wall: String) throws -> Data {
        try JSONSerialization.data(withJSONObject: ["archived_birth_datetime": wall])
    }

    /// 底特律钟面解析 formatter(en_US_POSIX + America/Detroit,ISO 秒精度)。
    private static func detroitWallFormatter() -> DateFormatter {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = TimeZone(identifier: "America/Detroit")
        f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return f
    }

    /// T5 用最小字段集构造快照(底特律固定城市字段,payload 由用例注入)。
    private static func t5Snapshot(
        contentHash: String, solarTime: Date, payload: Data
    ) -> ChartSnapshot {
        ChartSnapshot(
            contentHash: contentHash,
            schemaVersion: 1,
            birthSolarTime: solarTime,
            gender: "male",
            cityLongitude: -83.05,
            cityTimezone: "America/Detroit",
            cityName: "Detroit",
            cityLatitude: 42.33,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: payload,
            createdAt: .now
        )
    }

    /// 底特律夏令时出生快照:钟表 00:30(校正 −98 分 → 真太阳时前一日 22:52)。
    /// birthSolarTime 存的是校正值——现状口径会把出生日期显示成 07-14。
    private static func detroitMidnightSnapshot() throws -> ChartSnapshot {
        let solarTime = try XCTUnwrap(
            Self.detroitWallFormatter().date(from: "1990-07-14T22:52:00"))
        return Self.t5Snapshot(
            contentHash: "t5_detroit",
            solarTime: solarTime,
            payload: try Self.wallPayload("1990-07-15T00:30:00"))
    }

    func testWallBirthDate_detroitMidnightNotShifted() throws {
        // 钟面 1990-07-15T00:30 → 展示 1990-07-15 / 年份 1990(现状会显示 07-14)
        let snapshot = try Self.detroitMidnightSnapshot()
        XCTAssertEqual(snapshot.wallBirthDateText, "1990-07-15")
        XCTAssertEqual(ProfileView.birthYear(of: snapshot), 1990)
        let comps = try XCTUnwrap(snapshot.wallBirthDateComponents)
        XCTAssertEqual([comps.year, comps.month, comps.day], [1990, 7, 15])
    }

    func testWallBirthDate_newYearMidnightYearNotShifted() throws {
        // 钟表 1990-01-01T00:20(校正过午夜)→ 年份 1990(现状会显示成 1989)
        let solarTime = try XCTUnwrap(
            Self.detroitWallFormatter().date(from: "1989-12-31T23:05:00"))
        let snapshot = Self.t5Snapshot(
            contentHash: "t5_newyear",
            solarTime: solarTime,
            payload: try Self.wallPayload("1990-01-01T00:20:00"))
        XCTAssertEqual(snapshot.wallBirthDateText, "1990-01-01")
        XCTAssertEqual(ProfileView.birthYear(of: snapshot), 1990)
    }

    func testWallBirthDate_legacyPayloadFallsBack() throws {
        // 老 payload(无 archived_birth_datetime,解码成功缺 key)→ nil,消费方回退真太阳时口径
        let snapshot = Self.t5Snapshot(
            contentHash: "t5_legacy",
            solarTime: Date(timeIntervalSince1970: 580_262_400),
            payload: Data("{}".utf8))
        XCTAssertNil(snapshot.wallBirthDateText)
        XCTAssertNil(snapshot.wallBirthDateComponents)
        // 损坏 payload(整体非 JSON)走 catch 分支:error 日志 + nil,不 crash 不产出垃圾
        let corrupt = Self.t5Snapshot(
            contentHash: "t5_corrupt",
            solarTime: Date(timeIntervalSince1970: 580_262_400),
            payload: Data())
        XCTAssertNil(corrupt.wallBirthDateText)
        XCTAssertNil(corrupt.wallBirthDateComponents)
        // 回退路径:真太阳时按出生地时区格式化(现状口径零变化)
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd"
        f.timeZone = TimeZone(identifier: "America/Detroit")
        XCTAssertEqual(
            CompatibilityViewModel.fallbackDateString(for: snapshot),
            f.string(from: snapshot.birthSolarTime))
    }

    func testFallbackDateString_prefersWallClock() throws {
        // 有钟面 → 直接返回钟面串(零时区换算)
        let snapshot = try Self.detroitMidnightSnapshot()
        XCTAssertEqual(CompatibilityViewModel.fallbackDateString(for: snapshot), "1990-07-15")
    }

    func testBirthDateDisplay_prefersWallClock() throws {
        // ArchivedChart 展示:优先快照钟面串;老快照回退 birthDate 设备时区口径
        let snapshot = try Self.detroitMidnightSnapshot()
        let chart = ArchivedChart(
            snapshotHash: snapshot.contentHash,
            alias: "对方",
            birthDate: snapshot.birthSolarTime,
            gender: "male",
            dayMaster: "甲",
            snapshot: snapshot
        )
        XCTAssertEqual(CompatibilityViewModel.birthDateDisplay(of: chart), "1990-07-15")
        // 老快照回退 = 设备时区格式化 birthDate(ArchivedChart 现状口径)
        let legacySnapshot = Self.t5Snapshot(
            contentHash: "t5_legacy_display",
            solarTime: Date(timeIntervalSince1970: 580_262_400),
            payload: Data("{}".utf8))
        let legacyChart = ArchivedChart(
            snapshotHash: legacySnapshot.contentHash,
            alias: "对方",
            birthDate: legacySnapshot.birthSolarTime,
            gender: "male",
            dayMaster: "甲",
            snapshot: legacySnapshot
        )
        let deviceFmt = DateFormatter()
        deviceFmt.dateFormat = "yyyy-MM-dd"
        deviceFmt.timeZone = .current
        XCTAssertEqual(
            CompatibilityViewModel.birthDateDisplay(of: legacyChart),
            deviceFmt.string(from: legacyChart.birthDate))
    }
}
