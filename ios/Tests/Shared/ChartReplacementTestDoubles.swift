import Foundation
import SwiftData
@testable import QiCompass

// TASK-32.7(iOS 偏移 / 替换本机命盘 / 同步替换 / 429)的测试替身与夹具。

/// `ChartReplacementReporting` 的测试替身:本机替换走真实例程(同一个 ModelContext),
/// 云端上报只录制不联网——不必构造 AccountManager / 碰 Keychain。
@MainActor
final class StubReplacementReporting: ChartReplacementReporting {
    let chartReplacement: ChartReplacementService
    private(set) var reported: [(oldHash: String, newHash: String)] = []

    init(context: ModelContext) {
        chartReplacement = ChartReplacementService(
            linkStore: UserSnapshotLinkStore(context: context),
            interpretStore: InterpretationCacheStore(context: context),
            dailyStore: DailyFortuneSnapshotStore(context: context),
            compatibilityStore: CompatibilitySnapshotStore(context: context)
        )
    }

    func reportReplacement(oldHash: String, newHash: String) async {
        reported.append((oldHash, newHash))
    }
}

/// `SyncAuthentication` 的测试替身:登录态由测试直接拨。
final class SyncAuthStub: SyncAuthentication {
    var isLoggedIn: Bool

    init(isLoggedIn: Bool) {
        self.isLoggedIn = isLoggedIn
    }
}

/// 同步接口的录制替身:按调用顺序记 `pull` / `push` / `replace`,可注入失败。
/// 只实现同步三件套;其余端点被意外调用时显式抛错(不静默返回占位数据)。
actor SyncRecordingAPIClient: APIClient {
    enum Event: Equatable {
        case pull
        case push(charts: Int)
        case replace(oldHash: String, newHash: String)
    }

    private(set) var events: [Event] = []
    private var pullResponse = SyncPullResponse(userId: "u", charts: [])
    private var pushResponse = SyncPushResponse(userId: "u", upsertedCount: 0, totalCount: 0)
    /// push 应答脚本(逐次弹出;用完回落 `pushResponse`)——测「同一次上报里 push 两次、
    /// 应答不同」。
    private var pushResponses: [SyncPushResponse] = []
    /// 非 nil → syncReplace 抛这个错(模拟网络失败)。
    private var replaceError: Error?
    /// 非 nil → syncPush 抛这个错(模拟上传失败)。
    private var pushError: Error?
    /// syncReplace 应答前的人为延迟(制造并发 flush;默认不延迟)。
    private var replaceDelayNanoseconds: UInt64 = 0

    // TASK-32.8:排盘 + 购买改绑的脚本化应答
    enum RebindEvent: Equatable {
        case calculate(birthDatetime: String, utcOffsetSeconds: Int?)
        case rebind(dryRun: Bool, transactions: [String])
    }
    private(set) var rebindEvents: [RebindEvent] = []
    private(set) var rebindRequests: [EntitlementRebindRequest] = []
    private var calculateResponses: [BaziResponse] = []
    /// 按请求决定排盘应答的路由(TASK-33.2:带存档偏移 → 同一张盘;不带 → 服务端按现在的
    /// tzdata 算出另一张盘)。
    private var calculateRouter: (@Sendable (BaziCalculateRequest) -> BaziResponse)?

    func setCalculateRouter(_ router: @escaping @Sendable (BaziCalculateRequest) -> BaziResponse) {
        calculateRouter = router
    }
    /// 排盘请求依次带没带偏移(每次排盘事件的 `utcOffsetSeconds`;nil = 按首次排盘不带)。
    var calculateOffsets: [Int?] {
        var offsets: [Int?] = []
        for event in rebindEvents {
            if case .calculate(_, let offset) = event { offsets.append(offset) }
        }
        return offsets
    }
    /// 预检 / 提交每项的状态(按 transactionId;缺省:预检 movable、提交 rebound)。
    private var rebindStatuses: [String: RebindStatus] = [:]
    /// 预检状态脚本(逐次弹出;用完回落 `rebindStatuses`)——测「409 后重新预检状态变了」。
    private var dryRunSequence: [[String: RebindStatus]] = []
    /// 非 nil → 提交(dry_run=false)抛这个错(模拟 409 / 网络失败)。
    private var commitError: Error?
    /// 非 nil → 预检也抛这个错。
    private var dryRunError: Error?
    /// 非 nil → 响应里多出一项请求以外的交易。
    private var extraResult: (transactionId: String, module: String)?
    /// 非 nil → 响应里少回这一项(测契约校验:少了的项不能当「没有状态」)。
    private var droppedResult: String?
    /// 提交请求到达时调用(测「请求发出前记录已落盘」的顺序),返回值按次录制。
    private var commitProbe: (@Sendable () -> Bool)?
    private(set) var commitProbeResults: [Bool] = []
    private var entitlementListItems: [EntitlementListItemDTO] = []
    /// 权益列表请求挂起开关(`holdEntitlementList` 后请求停在半途,`releaseEntitlementList` 放行):
    /// 测「等网络期间表单在飞、再点不重复提交」。
    private var entitlementListHeld = false
    private var entitlementListWaiters: [CheckedContinuation<Void, Never>] = []
    private(set) var entitlementListCalls = 0

    func holdEntitlementList() { entitlementListHeld = true }
    func releaseEntitlementList() {
        entitlementListHeld = false
        let waiters = entitlementListWaiters
        entitlementListWaiters = []
        waiters.forEach { $0.resume() }
    }

    func setCalculateResponses(_ responses: [BaziResponse]) { calculateResponses = responses }
    func setRebindStatuses(_ statuses: [String: RebindStatus]) { rebindStatuses = statuses }
    func setDryRunStatusSequence(_ sequence: [[String: RebindStatus]]) { dryRunSequence = sequence }
    func setCommitError(_ error: Error?) { commitError = error }
    func setDryRunError(_ error: Error?) { dryRunError = error }
    func setEntitlementListItems(_ items: [EntitlementListItemDTO]) { entitlementListItems = items }
    /// 非 nil → 响应里多出一项请求以外的交易(测契约校验)。
    func setExtraResultTransaction(transactionId: String, module: String) {
        extraResult = (transactionId, module)
    }
    func setCommitProbe(_ probe: @escaping @Sendable () -> Bool) { commitProbe = probe }
    func setDroppedResultTransaction(transactionId: String) { droppedResult = transactionId }

    func setPullResponse(_ response: SyncPullResponse) { pullResponse = response }
    func setPushResponse(_ response: SyncPushResponse) { pushResponse = response }
    func setPushResponses(_ responses: [SyncPushResponse]) { pushResponses = responses }
    func setReplaceError(_ error: Error?) { replaceError = error }
    func setPushError(_ error: Error?) { pushError = error }
    func setReplaceDelayNanoseconds(_ nanoseconds: UInt64) { replaceDelayNanoseconds = nanoseconds }

    func syncPull() async throws -> SyncPullResponse {
        events.append(.pull)
        return pullResponse
    }

    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse {
        events.append(.push(charts: request.charts.count))
        if let pushError { throw pushError }
        return pushResponses.isEmpty ? pushResponse : pushResponses.removeFirst()
    }

    func syncReplace(request: SyncReplaceRequest) async throws -> SyncReplaceResponse {
        events.append(.replace(oldHash: request.oldHash, newHash: request.newHash))
        if replaceDelayNanoseconds > 0 {
            // 测试替身:延迟只为让出执行权,取消不构成失败
            try? await Task.sleep(nanoseconds: replaceDelayNanoseconds)
        }
        if let replaceError { throw replaceError }
        return SyncReplaceResponse(
            userId: "u", oldHash: request.oldHash, newHash: request.newHash,
            replacedAt: "2026-12-13T00:00:00+00:00")
    }

    /// 排盘:按 `setCalculateResponses` 的顺序逐个返回;设了路由(`setCalculateRouter`)则由路由按
    /// 请求决定应答(测「带不带偏移 → 同一张盘还是另一张盘」);都没有 → 显式抛错。
    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse {
        if calculateResponses.isEmpty, calculateRouter == nil { throw unsupported("calculateBazi") }
        rebindEvents.append(.calculate(
            birthDatetime: request.birthDatetime, utcOffsetSeconds: request.utcOffsetSeconds))
        if let calculateRouter { return calculateRouter(request) }
        return calculateResponses.removeFirst()
    }

    /// 购买改绑:录制请求;预检 / 提交各自的状态可脚本化,提交可注入失败。
    func entitlementRebind(request: EntitlementRebindRequest) async throws -> EntitlementRebindResponse {
        rebindRequests.append(request)
        rebindEvents.append(.rebind(
            dryRun: request.dryRun, transactions: request.items.map(\.transactionId)))
        if request.dryRun, let dryRunError { throw dryRunError }
        if request.dryRun, !dryRunSequence.isEmpty { rebindStatuses = dryRunSequence.removeFirst() }
        if !request.dryRun, let commitProbe { commitProbeResults.append(commitProbe()) }
        if !request.dryRun, let commitError { throw commitError }
        var results = request.items
            .filter { $0.transactionId != droppedResult }
            .map {
                EntitlementRebindItemResult(
                    transactionId: $0.transactionId, module: $0.module,
                    // 与服务端一致:提交成功每项都是 rebound;脚本化的状态只作用于预检
                    status: request.dryRun ? (rebindStatuses[$0.transactionId] ?? .movable) : .rebound,
                    toHash: "to_\($0.module)_\($0.transactionId)")
            }
        if let extraResult {
            results.append(EntitlementRebindItemResult(
                transactionId: extraResult.transactionId, module: extraResult.module,
                status: .rebound, toHash: "to_stranger"))
        }
        return EntitlementRebindResponse(dryRun: request.dryRun, items: results)
    }

    func entitlementList() async throws -> EntitlementListResponse {
        entitlementListCalls += 1
        if entitlementListHeld {
            await withCheckedContinuation { continuation in
                entitlementListWaiters.append(continuation)
            }
        }
        return EntitlementListResponse(entitlements: entitlementListItems)
    }

    private func unsupported(_ name: String) -> APIError {
        APIError.backendError(code: "UNSUPPORTED", message: "测试替身未支持 \(name)", requestId: nil)
    }

    func health() async throws -> HealthResponse { throw unsupported("health") }
    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse {
        throw unsupported("compatibility")
    }
    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        throw unsupported("dailyFortune")
    }
    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        throw unsupported("interpret")
    }
    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse {
        throw unsupported("redeem")
    }
    func signIn(request: SignInRequest) async throws -> SignInResponse { throw unsupported("signIn") }
}

/// 测试用命盘夹具(四柱齐全、时辰已知)。
enum TestCharts {
    static let pillar = PillarDTO(
        ganZhi: "甲子", gan: "甲", zhi: "子",
        ganElement: "wood", zhiElement: "water",
        hideGan: ["癸"], shishenGan: "比肩", shishenZhi: ["正印"],
        nayin: "海中金", dishi: "沐浴", xunkong: "戌亥"
    )

    static let ganzhi = GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金")

    static func request(
        birthDatetime: String = "1990-03-15T14:30:00",
        utcOffsetSeconds: Int? = nil,
        placeName: String? = "北京",
        geonameId: Int? = 1816670
    ) -> BaziCalculateRequest {
        BaziCalculateRequest(
            birthDatetime: birthDatetime,
            timezone: "Asia/Shanghai",
            gender: "male",
            longitude: 116.4,
            latitude: 39.9,
            placeName: placeName,
            geonameId: geonameId,
            ziHourRule: "zi_next_day",
            utcOffsetSeconds: utcOffsetSeconds
        )
    }

    /// 时辰未知的存档请求(12:00 占位 + late_night=true)。
    static func hourUnknownRequest(birthDatetime: String = "1990-03-15T12:00:00") -> BaziCalculateRequest {
        var request = request(birthDatetime: birthDatetime)
        request.hourKnown = false
        request.lateNight = true
        return request
    }

    static func response(
        contentHash: String, utcOffsetSeconds: Int = 28800, hourKnown: Bool = true,
        strength: String? = "weak", day: PillarDTO? = pillar,
        favorable: [String] = ["水"], unfavorable: [String] = ["火"],
        trueSolarTime: Date? = Date(timeIntervalSince1970: 637_719_300),
        birthTimezone: String? = "Asia/Shanghai"
    ) -> BaziResponse {
        BaziResponse(
            contentHash: contentHash,
            trueSolarTime: hourKnown ? trueSolarTime : nil,
            trueSolarOffsetMinutes: -14.4,
            utcOffsetSeconds: utcOffsetSeconds,
            pillars: PillarsDTO(year: pillar, month: pillar, day: day, hour: hourKnown ? pillar : nil),
            mingGong: ganzhi, shenGong: ganzhi, taiYuan: ganzhi,
            elementBalance: ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3),
            favorableElements: favorable, unfavorableElements: unfavorable,
            dayMasterStrength: strength,
            tiaoshouApplied: false,
            xijiMethod: nil, patternHint: nil,
            shensha: [],
            luckPillars: [],
            currentLuckPillar: nil, currentYearPillar: nil,
            currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: CalcRuleSnapshotDTO(
                library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
                trueSolarLongitude: 116.4, trueSolarOffsetMinutes: -14.4,
                schemaVersion: 1, birthTimezone: birthTimezone, hourKnown: hourKnown
            ),
            boundaryWarning: nil,
            yearBranchZodiac: "Rat",
            yearBranchFriends: ["Ox"], yearBranchClash: "Horse"
        )
    }

    /// 存档一张盘(不建 link)。
    @MainActor
    static func archive(
        _ contentHash: String, in chartStore: ChartSnapshotStore,
        utcOffsetSeconds: Int = 28800, request: BaziCalculateRequest = request()
    ) throws {
        _ = try chartStore.upsert(
            response: response(
                contentHash: contentHash, utcOffsetSeconds: utcOffsetSeconds,
                hourKnown: request.hourKnown),
            request: request)
    }

    private static var isolatedSuiteNames: [String] = []

    /// 隔离的 UserDefaults suite(待上报队列 / 重试表都走 UserDefaults,测试间不串扰)。
    /// 每次一个新 suite;用例结束时调 `removeIsolatedSuites()` 清掉落盘的 plist。
    static func isolatedDefaults(_ name: String = #function) -> UserDefaults {
        let suiteName = "test-chart-replacement-\(name)-\(UUID().uuidString)"
        guard let defaults = UserDefaults(suiteName: suiteName) else {
            fatalError("UserDefaults(suiteName: \(suiteName)) 创建失败(理论不可达)")
        }
        defaults.removePersistentDomain(forName: suiteName)
        isolatedSuiteNames.append(suiteName)
        return defaults
    }

    /// tearDown 调:移除本用例建的全部隔离 suite。
    static func removeIsolatedSuites() {
        for suiteName in isolatedSuiteNames {
            UserDefaults.standard.removePersistentDomain(forName: suiteName)
        }
        isolatedSuiteNames.removeAll()
    }
}
