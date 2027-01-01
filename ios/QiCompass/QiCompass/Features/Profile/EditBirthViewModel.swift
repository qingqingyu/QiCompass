import Foundation
import SwiftUI

// MARK: - 错误

/// 「修改出生信息」链路错误。errorDescription = 用户可见人话;hash 等细节留在
/// associated value,由调用点记日志。
enum EditBirthError: Error, LocalizedError {
    /// 当前盘的存档缺失 / payload 损坏(入口不该打开)。
    case snapshotMissing(contentHash: String)
    /// 存档缺出生信息原料(早于 archived_birth_datetime 的老快照)——表单预填不了。
    case birthInfoUnavailable(contentHash: String)

    var errorDescription: String? {
        switch self {
        case .snapshotMissing, .birthInfoUnavailable:
            return L10n.EditBirth.errorPrepare
        }
    }
}

// MARK: - 换盘收尾(VM 与启动重放共用)

/// 换盘的本机收尾(TASK-32.8):权益记录改到新盘 → 替换本机命盘(TASK-32.7 共用例程:
/// 关联 / 名单 / M4·M5 输入 remap / 删旧解读)→ 通知持有旧盘的页面 → 上报云端。
/// 前两步任一失败 throw(调用方重试,幂等);上报在后台(失败进待上报队列)。
///
/// `isViewedOther`(TASK-49.4):更正的是正在看的别人的盘——权益改到新盘照做(别人的盘买过
/// 命书,同样按「转一次、可改回一次」走),之后**不**建 link(alias 恒 nil)、**不**动合盘名单
/// (那不是合盘名单里的人)、**不**发 `primaryChartReplaced`(合盘会以为「我」换了)、**不**上报
/// 云端(别人的盘从没上过云)。页面刷新靠 `replaceLocally` 里 remapHash 发的 `viewedChartChanged`。
@MainActor
enum BirthEditCompletion {
    static func finish(
        oldHash: String,
        newHash: String,
        alias: String?,
        results: [EntitlementRebindItemResult],
        rebind: EntitlementRebindService,
        replacement: any ChartReplacementReporting,
        isViewedOther: Bool = false
    ) async throws {
        try rebind.applyLocalHashes(results)
        if isViewedOther {
            try replacement.chartReplacement.replaceLocally(
                oldHash: oldHash, newHash: newHash, alias: nil, remapRoster: false)
            return
        }
        try replacement.chartReplacement.replaceLocally(
            oldHash: oldHash, newHash: newHash, alias: alias)
        ChartReplacementNotifier.postReplaced(oldHash: oldHash, newHash: newHash)
        // hash 先取成值再进 Task:不在后台任务里碰 SwiftData 模型实例
        Task {
            await replacement.reportReplacement(oldHash: oldHash, newHash: newHash)
        }
    }
}

// MARK: - ViewModel

/// 「修改出生信息」sheet 的 VM(TASK-32.8)。
///
/// 表单复用排盘表单(`DeepAnalysisViewModel` 的字段 / `validateForm` / `buildRequest`),预填
/// 当前盘的存档出生信息。提交流程:
/// 0. 表单选了「不知道出生时间」且当前盘有购买 → 拦下,不排盘(TASK-33.1)
/// 1. 重排新盘并落档:按首次排盘不带偏移;只有日期、时间、时区都没改(且都时辰已知)时
///    沿用存档里的偏移(TASK-33.2)
/// 2. 新旧 hash 相同(只改了地名之类)→ 更新存档,结束
/// 3. 不同 → 收集受影响的购买(登录用户先从服务端刷新权益)→ 预检 → 确认框
///    (`RebindConfirmationModel` / `RebindConfirmSheet`)
/// 4. 确认 → 提交改绑 → 本机收尾(`BirthEditCompletion`);取消 → 不做任何改动,
///    丢弃这次新排的盘
///
/// 待完成记录:改绑请求发出之前写 `BirthEditJournal`,本机收尾完成后删除——App 在两步
/// 之间被杀,下次启动由 `EditBirthRecovery` 重放。
@Observable
@MainActor
final class EditBirthViewModel {

    enum Phase: Equatable {
        case idle
        case submitting
        case failed(String)
    }

    /// 当前盘 hash。
    let oldHash: String
    /// 当前盘的 link 别名(nil = 无 link:新盘同样不建)。
    let oldAlias: String?
    /// 正在更正别人的盘(TASK-49.4):称呼来自本机记录,`oldAlias` 恒 nil(传了称呼就会给别人
    /// 建 link);表单里的称呼用它。nil = 自己的盘。
    let viewedAlias: String?
    /// 表单(复用排盘表单的字段与校验)。
    let form: DeepAnalysisViewModel

    private(set) var phase: Phase = .idle
    /// 非 nil = 确认框在等用户(`RebindConfirmSheet` 挂它)。
    private(set) var confirmation: RebindConfirmationModel?
    /// 弹层正在收起(TASK-49.4):确认框收起后宿主要等约 450 毫秒再关外层弹层(两层 sheet
    /// 同一拍关掉会卡住),这段窗口里表单不能再提交——否则新排的盘没人收尾、新确认框被强行
    /// 关掉。`beginClosing()` 之后 CTA / 取消 / 下滑关闭全部冻结,`submit()` 直接返回。
    private(set) var isClosing = false

    private let apiClient: APIClient
    private let orchestrator: DeepAnalysisOrchestrator
    private let entitlementStore: EntitlementStore
    private let chartStore: ChartSnapshotStore
    private let linkStore: UserSnapshotLinkStore
    private let interpretStore: InterpretationCacheStore
    private let dailyStore: DailyFortuneSnapshotStore
    private let compatibilityStore: CompatibilitySnapshotStore
    private let replacement: any ChartReplacementReporting
    private let rebind: EntitlementRebindService
    private let auth: any SyncAuthentication
    private let defaults: UserDefaults

    /// 正在更正别人的盘(TASK-49.4)。
    var isViewedOther: Bool { viewedAlias != nil }

    /// 当前盘存档里的出生信息请求(`ChartSnapshotStore.birthRequest`,自带服务端当时回的偏移)。
    /// 只用来判断「日期、时间、时区都没改」并沿用那份偏移(TASK-33.2);它的偏移会随新请求
    /// 发给服务端,其余字段不发送。
    let archivedRequest: BaziCalculateRequest
    /// 表单上「不知道出生时间」置灰时显示的说明;nil = 不置灰。打开表单时按**本机**记录判断
    /// 一次(TASK-33.1 第 3 条的提示;以提交时的拦截为准——登录用户的购买可能要刷新服务端才看
    /// 得到),提交被拦下时同步置上,让表单与提交时的判断一致。
    private(set) var hourUnknownDisabledReason: String?

    /// 这次新排出来的盘与它的请求(请求带服务端回的偏移,是改绑的目标)。
    private var newChart: BaziResponse?
    private var newRequest: BaziCalculateRequest?

    /// 「新盘与旧盘相同」回调(sheet 直接关闭,不弹确认框)。
    var onUnchanged: (() -> Void)?
    /// 换盘完成回调(确认框已收起;宿主关 sheet、回到新盘)。
    var onReplaced: (() -> Void)?
    /// 「不是填错,我想看别人的盘」(TASK-49.4):确认框已按取消收尾(清待办记录、丢掉刚排的盘),
    /// 宿主在这里关外层弹层、打开「看别人的盘」(表单带过去、称呼留空)。nil = 不显示该按钮
    /// (更正别人的盘时不传——那本身就是「看别人」)。
    var onNotAMistake: (() async -> Void)?

    private init(
        oldHash: String,
        oldAlias: String?,
        viewedAlias: String?,
        archivedRequest: BaziCalculateRequest,
        hourUnknownDisabledReason: String?,
        form: DeepAnalysisViewModel,
        apiClient: APIClient,
        orchestrator: DeepAnalysisOrchestrator,
        entitlementStore: EntitlementStore,
        chartStore: ChartSnapshotStore,
        linkStore: UserSnapshotLinkStore,
        interpretStore: InterpretationCacheStore,
        dailyStore: DailyFortuneSnapshotStore,
        compatibilityStore: CompatibilitySnapshotStore,
        replacement: any ChartReplacementReporting,
        rebind: EntitlementRebindService,
        auth: any SyncAuthentication,
        defaults: UserDefaults
    ) {
        self.oldHash = oldHash
        self.oldAlias = oldAlias
        self.viewedAlias = viewedAlias
        self.archivedRequest = archivedRequest
        self.hourUnknownDisabledReason = hourUnknownDisabledReason
        self.form = form
        self.apiClient = apiClient
        self.orchestrator = orchestrator
        self.entitlementStore = entitlementStore
        self.chartStore = chartStore
        self.linkStore = linkStore
        self.interpretStore = interpretStore
        self.dailyStore = dailyStore
        self.compatibilityStore = compatibilityStore
        self.replacement = replacement
        self.rebind = rebind
        self.auth = auth
        self.defaults = defaults
    }

    /// 按当前盘装配:存档缺失 / 缺出生信息原料 → 显式 throw(宿主人话报错,不开空表单)。
    /// - `cityLookup`:按 geonameId 查城市库记录(预填 出生地,让表单显示与当初一致);
    ///   查不到时用存档字段拼一条等价记录,请求字段不变。
    /// - `viewedAlias`(TASK-49.4):正在更正别人的盘时传那个人的称呼——`oldAlias` 强制 nil
    ///   (别人的盘没有 link,新盘同样不建),表单称呼用它;nil = 自己的盘,行为不变。
    static func make(
        snapshotHash: String,
        apiClient: APIClient,
        orchestrator: DeepAnalysisOrchestrator,
        entitlementStore: EntitlementStore,
        chartStore: ChartSnapshotStore,
        linkStore: UserSnapshotLinkStore,
        interpretStore: InterpretationCacheStore,
        dailyStore: DailyFortuneSnapshotStore,
        compatibilityStore: CompatibilitySnapshotStore,
        replacement: any ChartReplacementReporting,
        rebind: EntitlementRebindService,
        auth: any SyncAuthentication,
        defaults: UserDefaults = .standard,
        cityLookup: (Int) throws -> CityRecord? = EditBirthViewModel.lookupCity,
        viewedAlias: String? = nil
    ) throws -> EditBirthViewModel {
        guard try chartStore.get(contentHash: snapshotHash) != nil else {
            throw EditBirthError.snapshotMissing(contentHash: snapshotHash)
        }
        guard let request = try chartStore.birthRequest(contentHash: snapshotHash) else {
            throw EditBirthError.birthInfoUnavailable(contentHash: snapshotHash)
        }
        // 别人的盘:alias 强制 nil(哪怕哪天它有了 link,也不能让更正给它续上 / 建上 link)
        let alias = viewedAlias != nil ? nil : try linkStore.findAlias(snapshotHash: snapshotHash)
        let form = DeepAnalysisViewModel(
            orchestrator: orchestrator, entitlementStore: entitlementStore)
        try Self.seed(form: form, from: request,
                      alias: viewedAlias ?? alias ?? L10n.BirthForm.aliasDefault,
                      contentHash: snapshotHash, cityLookup: cityLookup)
        return EditBirthViewModel(
            oldHash: snapshotHash, oldAlias: alias, viewedAlias: viewedAlias,
            archivedRequest: request,
            hourUnknownDisabledReason: Self.hourUnknownHint(snapshotHash: snapshotHash, rebind: rebind),
            form: form,
            apiClient: apiClient, orchestrator: orchestrator,
            entitlementStore: entitlementStore, chartStore: chartStore, linkStore: linkStore,
            interpretStore: interpretStore, dailyStore: dailyStore,
            compatibilityStore: compatibilityStore, replacement: replacement,
            rebind: rebind, auth: auth, defaults: defaults)
    }

    /// 表单提示用:当前盘按本机记录有购买 → 「不知道出生时间」置灰并显示说明。
    /// 查不出来时只是不显示提示(记 error),不放行——提交时的拦截才是准的。
    private static func hourUnknownHint(
        snapshotHash: String, rebind: EntitlementRebindService
    ) -> String? {
        do {
            return try rebind.activePurchases(onChart: snapshotHash).isEmpty
                ? nil : L10n.EditBirth.hourUnknownPurchased
        } catch {
            AppLogger.persistence.error(
                "op=editBirth.hourUnknownHint query_failed hash=\(snapshotHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            return nil
        }
    }

    /// 城市库默认查法:库读不了(集成环境缺 db)时退回存档字段拼的记录,不阻断打开表单。
    static func lookupCity(_ geonameId: Int) throws -> CityRecord? {
        try CitySearchEngine().records(ids: [geonameId]).first
    }

    /// 把存档的出生信息填进表单(表单未改动时 `buildRequest()` 与存档请求逐字段相同)。
    /// 存档钟面 / 时区解析不出属数据损坏 → throw(不静默留一张空表单让用户重填:
    /// 那会把「读不出生日」伪装成「用户没选」)。
    static func seed(
        form: DeepAnalysisViewModel,
        from request: BaziCalculateRequest,
        alias: String,
        contentHash: String,
        cityLookup: (Int) throws -> CityRecord?
    ) throws {
        form.gender = request.gender
        form.ziHourRule = request.ziHourRule
        form.alias = alias
        form.hourKnown = request.hourKnown
        form.lateNightChoice = request.hourKnown ? nil : Self.lateNightChoice(from: request.lateNight)
        form.birthTimePicked = request.hourKnown
        form.selectedPlace = archivedPlace(from: request, cityLookup: cityLookup)

        guard let birthTimeZone = TimeZone(identifier: request.timezone) else {
            AppLogger.persistence.error(
                "op=editBirth.seed timezone_unparsable tz=\(request.timezone, privacy: .public)"
            )
            throw EditBirthError.birthInfoUnavailable(contentHash: contentHash)
        }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = birthTimeZone
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        formatter.timeZone = calendar.timeZone
        // archived_birth_datetime 是 upsert 时注入的裸钟面(S02 契约,固定 19 字符)
        guard let instant = formatter.date(from: request.birthDatetime) else {
            AppLogger.persistence.error(
                "op=editBirth.seed wall_clock_unparsable raw=\(request.birthDatetime, privacy: .public) tz=\(request.timezone, privacy: .public)"
            )
            throw EditBirthError.birthInfoUnavailable(contentHash: contentHash)
        }
        let day = calendar.dateComponents([.year, .month, .day], from: instant)
        form.birthDate = calendar.date(from: day)
        form.birthTime = instant  // 只取钟面时分
    }

    /// 出生地回填:有 geonameId → 城市库记录(库查不到用存档字段拼等价记录,请求不变);
    /// 没有 → 自定义地点。
    static func archivedPlace(
        from request: BaziCalculateRequest, cityLookup: (Int) throws -> CityRecord?
    ) -> PlaceSelection {
        guard let geonameId = request.geonameId else {
            return .custom(longitude: request.longitude, timezone: request.timezone)
        }
        do {
            if let record = try cityLookup(geonameId) { return .city(record) }
        } catch {
            AppLogger.persistence.error(
                "op=editBirth.seed city_lookup_failed geoname_id=\(geonameId) error=\(String(describing: error), privacy: .public) — 用存档字段拼城市记录"
            )
        }
        return .city(CityRecord(
            geonameId: geonameId, name: request.placeName ?? "", nameZh: nil,
            countryCode: "", admin1Name: nil, countryNameZh: "",
            latitude: request.latitude ?? 0, longitude: request.longitude,
            timezone: request.timezone, population: 0, isCN: false))
    }

    /// late_night 三态回填:是 → yes / 否 → no / 不确定或未答 → unsure。
    static func lateNightChoice(from lateNight: Bool?) -> LateNightChoice {
        switch lateNight {
        case .some(true): return .yes
        case .some(false): return .no
        case .none: return .unsure
        }
    }

    // MARK: - 提交

    /// 宿主决定关弹层(`onReplaced` / `onNotAMistake` 两条路):只置标志,让表单在等待确认框
    /// 收起的那段窗口里冻结(CTA loading、取消不可点、不许下滑关闭、`submit()` 直接返回)。
    func beginClosing() {
        isClosing = true
    }

    /// 表单提交:校验 → 重排新盘 → 同盘直接结束 / 换盘进确认框。
    /// 在飞(`phase == .submitting`)或正在收起(`isClosing`)时再点不重复提交:流程里第一个
    /// 网络等待之前就置在飞标记(CTA 靠它置灰),等待期间不会有两个 submit 并发。
    func submit() async {
        guard phase != .submitting, !isClosing else {
            let reason = isClosing ? "closing" : "already_submitting"
            AppLogger.app.info("op=editBirth.submit skip reason=\(reason, privacy: .public)")
            return
        }
        let errors = form.validateForm()
        guard errors.isEmpty else {
            form.state = .formInvalid(errors)
            return
        }
        form.state = .empty
        // 有购买时不允许改成「不知道出生时间」(TASK-33.1):在排新盘之前拦下——时辰未知的盘
        // 带不走购买,旧盘一被替换这笔购买就没有入口了。登录用户先从服务端刷新权益列表
        // (别处设备上的购买);这次提交后面收集受影响购买时就不再刷第二遍。刷新要等网络,
        // 先置在飞标记;拦下 / 查询失败时由 `allowsHourUnknownChange` 改回 idle / failed
        var entitlementsRefreshed = false
        if auth.isLoggedIn && !form.hourKnown {
            phase = .submitting
            await entitlementStore.synchronizeFromBackend(apiClient: apiClient)
            entitlementsRefreshed = true
        }
        guard allowsHourUnknownChange() else { return }
        var request: BaziCalculateRequest
        do {
            request = try form.buildRequest()  // 首次排盘:不带偏移……
            // ……除非日期、时间、时区都没改:那时沿用存档里的偏移(TASK-33.2),服务端不再用
            // 当前 tzdata 重求,「没改时间」不会因为 tzdata 更新被当成换了一张盘。偏移只来自
            // 服务端的排盘响应(存档里的那一次),永远不来自表单
            request.utcOffsetSeconds = EntitlementRebindService.archivedOffsetToCarry(
                formRequest: request, archived: archivedRequest, context: "editBirth")
        } catch {
            AppLogger.app.error(
                "op=editBirth.buildRequest failed error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed(L10n.EditBirth.errorSubmit)
            return
        }
        phase = .submitting
        let response: BaziResponse
        do {
            response = try await orchestrator.runAddHourRecalculation(request: request)
        } catch {
            AppLogger.app.error(
                "op=editBirth.calculate failed oldHash=\(self.oldHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed(L10n.EditBirth.errorSubmit)
            return
        }
        if response.contentHash == oldHash {
            // 只改了不参与 hash 的字段(地名等):存档已刷新,购买与解读都不用动
            AppLogger.app.info("op=editBirth.submit unchanged hash=\(self.oldHash.prefix(8), privacy: .public)")
            phase = .idle
            onUnchanged?()
            return
        }
        // 登录用户先从服务端刷新权益列表(别处设备上的购买 / 退款状态);时辰未知的新盘在
        // 拦截之前已经刷过,不重复请求
        if auth.isLoggedIn && !entitlementsRefreshed {
            await entitlementStore.synchronizeFromBackend(apiClient: apiClient)
        }
        var target = request
        target.utcOffsetSeconds = response.utcOffsetSeconds
        let purchases: [AffectedPurchase]
        do {
            purchases = try rebind.affectedByChartChange(oldHash: oldHash, newRequest: target)
        } catch {
            AppLogger.persistence.error(
                "op=editBirth.collect failed oldHash=\(self.oldHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            // 流程没走到确认框:这次新排的盘没人接手,按取消同款丢掉(不留孤儿存档)
            discard(response)
            phase = .failed(L10n.EditBirth.errorSubmit)
            return
        }
        newChart = response
        newRequest = target
        let model = RebindConfirmationModel(service: rebind, purchases: purchases)
        confirmation = model
        phase = .idle
        await model.prepare()
    }

    /// 表单选了「不知道出生时间」且当前盘有购买 → 拦下:不排盘、不改任何东西,错误显示在
    /// 表单上(TASK-33.1)。登录用户的权益列表刷新在 `submit()` 里、调本方法之前做
    /// (别处设备上的购买)。
    /// 「有购买」的口径与收集受影响购买相同(`activePurchases(onChart:)`)。查询失败 → 同样
    /// 不放行(查不出有没有购买时不能冒险让购买悬空),显示提交失败。
    private func allowsHourUnknownChange() -> Bool {
        guard !form.hourKnown else { return true }
        let hasPurchase: Bool
        do {
            hasPurchase = try !rebind.activePurchases(onChart: oldHash).isEmpty
        } catch {
            AppLogger.persistence.error(
                "op=editBirth.hourUnknownGuard query_failed hash=\(self.oldHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed(L10n.EditBirth.errorSubmit)
            return false
        }
        guard hasPurchase else { return true }
        AppLogger.app.warning(
            "op=editBirth.hourUnknownBlocked hash=\(self.oldHash.prefix(8), privacy: .public) — 当前盘有购买,不许改成时辰未知"
        )
        form.state = .formInvalid([L10n.EditBirth.hourUnknownPurchased])
        // 此时才知道这张盘有购买(本机记录打开表单时还没有):表单同步置灰,与提交时的判断一致
        hourUnknownDisabledReason = L10n.EditBirth.hourUnknownPurchased
        phase = .idle
        return false
    }

    // MARK: - 确认框

    /// 用户确认:服务端还没定就先提交改绑,然后本机收尾。任何一步失败留在确认框(可重试)。
    func confirmReplacement() async {
        guard let model = confirmation, let response = newChart, let request = newRequest else {
            return
        }
        if !model.serverSettled {
            // 发请求之前落待完成记录:App 在「服务端已写、本机没落地」之间被杀,
            // 下次启动重放
            do {
                try BirthEditJournal.save(
                    PendingBirthEdit(
                        oldHash: oldHash, newHash: response.contentHash, newRequest: request,
                        isViewedOther: isViewedOther),
                    to: defaults)
            } catch {
                AppLogger.persistence.error(
                    "op=editBirth.journalSave failed error=\(String(describing: error), privacy: .public)"
                )
                model.fail(L10n.EditBirth.errorFinish)
                return
            }
            guard let outcome = await model.commit() else {
                // 这次没有发出提交请求(在飞 / 预检没过 / 刚重新预检等用户再看一遍):
                // 没有待完成的修改——记录留着的话,下次启动会把用户还没确认的修改重放出来
                if !model.commitAttempted { BirthEditJournal.clear(defaults) }
                return
            }
            if case .conflict = outcome {
                // 服务端整批没写:确认框已刷新,这次没有待完成的修改
                BirthEditJournal.clear(defaults)
                return
            }
        }
        await finish(model: model, response: response)
    }

    /// 确认框被系统收起(流程之外):只清挂载,不做任何事——下一次提交 / 取消走完整流程。
    func clearConfirmation() {
        confirmation = nil
    }

    /// 用户取消:不做任何改动。例外——上一次提交请求发出去后失败了(服务端写没写
    /// 未知),先向服务端核实:没写 → 普通取消;已写 → 按成功收尾;核实不了 → 记录标上
    /// 「用户已取消」留给下次启动(那时能联网了再预检:服务端没写就按取消丢弃,写了才补完)。
    func cancelConfirmation() async {
        guard let model = confirmation else { return }
        if model.commitAttempted, !model.serverSettled {
            switch await model.resolveAfterUncertainCommit() {
            case .alreadyCommitted(let results):
                if let response = newChart {
                    await finish(model: model, response: response, overridingResults: results)
                }
                return
            case .unknown:
                // 核实不了:记录留着并标上「用户已取消」——下次启动预检,服务端没写就按
                // 取消丢弃;写了才补完本机(否则购买留在用户看不到的新盘上)
                AppLogger.app.warning(
                    "op=editBirth.cancel commit_unverified — 记录标 userCancelled,下次启动核实"
                )
                markJournalUserCancelled()
                confirmation = nil
                phase = .idle
                return
            case .nothingHappened:
                break
            }
        }
        BirthEditJournal.clear(defaults)
        if let response = newChart {
            discard(response)
        }
        confirmation = nil
        phase = .idle
    }

    private func markJournalUserCancelled() {
        do {
            guard var pending = try BirthEditJournal.load(from: defaults) else { return }
            pending.userCancelled = true
            try BirthEditJournal.save(pending, to: defaults)
        } catch {
            AppLogger.persistence.error(
                "op=editBirth.cancel markUserCancelled failed error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    private func finish(
        model: RebindConfirmationModel,
        response: BaziResponse,
        overridingResults: [EntitlementRebindItemResult]? = nil
    ) async {
        let results = overridingResults ?? model.settledResults ?? []
        do {
            try await BirthEditCompletion.finish(
                oldHash: oldHash, newHash: response.contentHash, alias: oldAlias,
                results: results, rebind: rebind, replacement: replacement,
                isViewedOther: isViewedOther)
        } catch {
            // 服务端已定、本机没落地:记录还在(确认路径写过),留在确认框重试
            AppLogger.persistence.error(
                "op=editBirth.finish failed oldHash=\(self.oldHash.prefix(8), privacy: .public) newHash=\(response.contentHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            model.fail(L10n.EditBirth.errorFinish)
            return
        }
        BirthEditJournal.clear(defaults)
        AppLogger.app.info(
            "op=editBirth.done oldHash=\(self.oldHash.prefix(8), privacy: .public) newHash=\(response.contentHash.prefix(8), privacy: .public) rebound=\(results.count)"
        )
        confirmation = nil
        phase = .idle
        onReplaced?()
    }

    /// 丢弃取消前新排的盘(只删未被引用的;有关联 / 解读 / 合盘引用的留着)。
    private func discard(_ response: BaziResponse) {
        do {
            try chartStore.deleteIfUnreferenced(
                contentHash: response.contentHash, linkStore: linkStore,
                interpretStore: interpretStore, dailyStore: dailyStore,
                compatibilityStore: compatibilityStore)
        } catch {
            // 留下的只是一张无关联的存档,不影响任何页面;记日志即可
            AppLogger.persistence.error(
                "op=editBirth.discard failed hash=\(response.contentHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
    }
}

extension EditBirthViewModel: Identifiable {
    var id: String { oldHash }
}

// MARK: - 启动重放

/// 启动时发现待完成的「修改出生信息」(`BirthEditJournal`)→ 重放(TASK-32.8 第 3.7 条):
/// 重新排盘 → 收集受影响的购买 → 以同一目标重放改绑(服务端幂等,每项返回 `rebound`)→
/// 完成本机替换 → 删记录。记录带「用户已取消」时先预检:服务端没写 → 按取消收尾(清记录、
/// 丢新盘);写了 → 只把已转移的项补回本机再完成替换。任何一步失败:记日志、保留记录,
/// 下次启动再试;连续失败超过
/// `BirthEditJournal.maxAttempts` 次放弃并清记录(本机权益留在旧盘,与服务端不一致——
/// 下次登录的权益同步会按服务端补回)。
@MainActor
enum EditBirthRecovery {

    enum RecoveryError: Error, LocalizedError {
        /// 重排得到的不是记录里的新盘(hash 公式或排盘规则变了,改绑目标对不上)。
        case chartMismatch(expected: String, actual: String)

        var errorDescription: String? {
            switch self {
            case .chartMismatch(let expected, let actual):
                return "重放修改出生信息:重排结果不是记录里的新盘(\(expected.prefix(8)) ≠ \(actual.prefix(8)))"
            }
        }
    }

    /// 重放在飞标记:`RootTabView.onAppear` 可能不止触发一次,同一条记录被并发重放会
    /// 多计 `attempts`、重复排盘与改绑(服务端幂等,但本机替换会跑两遍)。
    private static var isReplaying = false

    static func resumePending(environment env: AppEnvironment) async {
        guard !Self.isReplaying else {
            AppLogger.app.info("op=editBirth.recovery skip reason=already_replaying")
            return
        }
        Self.isReplaying = true
        defer { Self.isReplaying = false }
        let defaults = UserDefaults.standard
        let pending: PendingBirthEdit
        do {
            guard let stored = try BirthEditJournal.load(from: defaults) else { return }
            pending = stored
        } catch {
            // 损坏的记录没法重放:清掉并留痕(权益以服务端为准,登录同步会补回)
            AppLogger.persistence.error(
                "op=editBirth.recovery journal_corrupted error=\(String(describing: error), privacy: .public) — 清记录"
            )
            BirthEditJournal.clear(defaults)
            return
        }
        guard pending.attempts < BirthEditJournal.maxAttempts else {
            AppLogger.persistence.error(
                "op=editBirth.recovery give_up attempts=\(pending.attempts) oldHash=\(pending.oldHash.prefix(8), privacy: .public) — 清记录"
            )
            BirthEditJournal.clear(defaults)
            return
        }
        var retried = pending
        retried.attempts += 1
        do {
            try BirthEditJournal.save(retried, to: defaults)
        } catch {
            AppLogger.persistence.error(
                "op=editBirth.recovery journalSave failed error=\(String(describing: error), privacy: .public)"
            )
            return
        }
        do {
            let response = try await env.deepAnalysisOrchestrator.runAddHourRecalculation(
                request: pending.newRequest)
            guard response.contentHash == pending.newHash else {
                throw RecoveryError.chartMismatch(expected: pending.newHash, actual: response.contentHash)
            }
            let rebind = env.entitlementRebindService
            let purchases = try rebind.affectedByChartChange(
                oldHash: pending.oldHash, newRequest: pending.newRequest)
            var results: [EntitlementRebindItemResult] = []
            let transferable = purchases.filter(\.transferable)
            if !transferable.isEmpty {
                let dry = try await rebind.dryRun(transferable)
                if pending.userCancelled {
                    // 用户点过取消:只有服务端其实已经写了才值得补完,否则按取消丢弃
                    let movedIDs = Set(dry.filter { $0.status == .rebound }.map(\.transactionId))
                    guard !movedIDs.isEmpty else {
                        // 先丢新盘、后清记录(顺序与其它收尾一致):删快照抛错时记录还在,
                        // 下次启动再走一遍;反过来的话记录已清、catch 却记「保留记录,下次
                        // 启动再试」——实际再也不会来了
                        try env.chartSnapshotStore.deleteIfUnreferenced(
                            contentHash: response.contentHash, linkStore: env.userSnapshotLinkStore,
                            interpretStore: env.interpretationCacheStore,
                            dailyStore: env.dailyFortuneSnapshotStore,
                            compatibilityStore: env.compatibilitySnapshotStore)
                        BirthEditJournal.clear(defaults)
                        AppLogger.app.info(
                            "op=editBirth.recovery cancelled_by_user server_not_written — 清记录、丢新盘"
                        )
                        return
                    }
                    let moved = transferable.filter { movedIDs.contains($0.id) }
                    results = try await rebind.commit(moved)
                } else {
                    let committable = transferable.filter { purchase in
                        dry.first { $0.transactionId == purchase.id }?.status.isCommittable == true
                    }
                    if !committable.isEmpty {
                        results = try await rebind.commit(committable)
                    }
                }
            }
            try await BirthEditCompletion.finish(
                oldHash: pending.oldHash, newHash: response.contentHash,
                alias: try env.userSnapshotLinkStore.findAlias(snapshotHash: pending.oldHash),
                results: results, rebind: rebind, replacement: env.syncManager,
                isViewedOther: pending.isViewedOther == true)
            BirthEditJournal.clear(defaults)
            AppLogger.app.notice(
                "op=editBirth.recovery done oldHash=\(pending.oldHash.prefix(8), privacy: .public) rebound=\(results.count)"
            )
        } catch {
            // 保留记录,下次启动再试
            AppLogger.persistence.error(
                "op=editBirth.recovery failed attempt=\(pending.attempts + 1) error=\(String(describing: error), privacy: .public)"
            )
        }
    }
}

// MARK: - 换盘通知

/// 「当前用户的盘被新盘替换」通知(`ChartReplacementNotifier.postReplaced`):深度 / 今日 /
/// 合盘三个页面各自持有旧盘的内存状态,收到后重新解析最新关联。
enum ChartReplacementNotifier {
    static func postReplaced(oldHash: String, newHash: String) {
        NotificationCenter.default.post(
            name: .primaryChartReplaced, object: nil,
            userInfo: ["old": oldHash, "new": newHash])
    }
}

extension Notification.Name {
    static let primaryChartReplaced = Notification.Name("com.qicompass.primaryChartReplaced")
}
