import Foundation
import SwiftData

// MARK: - 受影响的购买(TASK-32.8)

/// 换盘后可能要跟着走的一笔购买。
///
/// `item` 非 nil = 可以发给服务端(预检 / 提交);`item` 为 nil 时 `reason` 说明为什么
/// 不能转——这类购买不进请求(整批发出去会被 422 整批拒绝),只进确认框告知用户。
struct AffectedPurchase: Identifiable, Equatable {
    /// 不能转移的原因(本机即可判定,不必问服务端)。
    enum UnavailableReason: Equatable {
        /// 新盘时辰未知(含日柱歧义):后端不接受时辰未知的盘做改绑目标。
        case newChartHourUnknown
        /// 对方(B 盘)的存档不在本机,或存档缺出生信息原料,重建不出请求。
        case partnerBirthInfoMissing
        /// 对方(B 盘)时辰未知。
        case partnerHourUnknown
        /// A 盘(用户自己)的存档缺出生信息原料(修改对方时)。
        case selfBirthInfoMissing
        /// A 盘(用户自己)时辰未知(修改对方时;界面上命主无时辰则名单整列置灰,实际到不了)。
        case selfHourUnknown
    }

    /// transactionId。
    let id: String
    let module: String
    let item: EntitlementRebindItem?
    let reason: UnavailableReason?

    /// 改绑后的目标 hash 只在服务端结果里;本机权益行当前绑的 hash(深度 = 旧盘;
    /// 合盘 = 旧对子的 compatibilityHash),测试与日志用。
    let currentHash: String

    init(
        transactionId: String, module: String, currentHash: String,
        item: EntitlementRebindItem?, reason: UnavailableReason?
    ) {
        self.id = transactionId
        self.module = module
        self.currentHash = currentHash
        self.item = item
        self.reason = reason
    }

    /// 可以发给服务端。
    var transferable: Bool { item != nil && reason == nil }
}

/// 一张盘上的一笔有效购买(只按盘查,不依赖任何新盘请求)。`pair` 为 nil = 盘本身的深度解析
/// 购买;非 nil = 以这张盘为己方(A)的某个合盘对子上的合盘购买。
enum ChartPurchase {
    /// 盘本身的深度解析购买。
    case deep(Entitlement)
    /// 以这张盘为己方(A)的 `pair` 对子上的合盘购买。
    case pair(Entitlement, CompatibilitySnapshot)
}

// MARK: - 服务

/// 换盘时的购买改绑(TASK-32.8;服务端 TASK-32.4 `POST /api/entitlement/rebind`)。
///
/// 只做三件事,不含 UI 与流程状态:收集受影响的购买、调改绑接口(dry_run / 提交)、
/// 按响应把本机权益记录的 `contentHash` 改成 `to_hash`。预检 → 确认 → 提交的状态机在
/// `RebindConfirmationModel`。
///
/// 身份口径与 redeem / 服务端一致:按 `UserIdentity.userLocalId` 核对本人(登录用户
/// 服务端再按账号核对)。
@MainActor
final class EntitlementRebindService {

    enum RebindError: Error, LocalizedError {
        /// 响应里有请求没发的交易(服务端契约变化;不拿它改本机权益)。
        case unexpectedTransaction(transactionId: String)
        /// 请求发了、响应里没有这一项(服务端契约变化;不能当「没有状态」)。
        case missingResult(transactionId: String)
        /// 同一笔交易在响应里回了多条。
        case duplicateResult(transactionId: String)
        /// 响应的 `dry_run` 与请求不符。
        case dryRunMismatch(responseDryRun: Bool)
        /// 归因分支都没命中、A 盘请求却为 nil(防御性,理论不可达)。
        case selfBirthRequestMissing(transactionId: String)

        var errorDescription: String? {
            switch self {
            case .unexpectedTransaction(let transactionId):
                return "改绑响应里出现请求以外的交易(\(transactionId.prefix(8)))"
            case .missingResult(let transactionId):
                return "改绑响应里缺了请求过的交易(\(transactionId.prefix(8)))"
            case .duplicateResult(let transactionId):
                return "改绑响应里同一笔交易回了多条(\(transactionId.prefix(8)))"
            case .dryRunMismatch(let responseDryRun):
                return "改绑响应的 dry_run 标志与请求不符(response dry_run=\(responseDryRun))"
            case .selfBirthRequestMissing(let transactionId):
                return "改绑项缺 A 盘出生信息(\(transactionId.prefix(8)))"
            }
        }
    }

    private let apiClient: APIClient
    private let chartStore: ChartSnapshotStore
    private let compatibilityStore: CompatibilitySnapshotStore
    private let modelContext: ModelContext

    init(
        apiClient: APIClient,
        chartStore: ChartSnapshotStore,
        compatibilityStore: CompatibilitySnapshotStore,
        modelContext: ModelContext
    ) {
        self.apiClient = apiClient
        self.chartStore = chartStore
        self.compatibilityStore = compatibilityStore
        self.modelContext = modelContext
    }

    // MARK: 收集

    /// 用户自己换盘(old → `newRequest`):受影响的购买 = 旧盘上的深度解析购买 +
    /// 「A 盘 = 旧盘」的每个合盘快照上的合盘购买。
    ///
    /// - `newRequest`:新盘的排盘请求,**已带**服务端回的 UTC 偏移(改绑目标按它重算)。
    /// - 每个 (module, hash) 只取最近一笔有效购买,与服务端 `get_active` 同口径。
    /// - 合盘项的 B 盘请求取自本机存档;B 盘存档不在本机 / 缺原料 / 时辰未知 → 不进请求。
    func affectedByChartChange(
        oldHash: String, newRequest: BaziCalculateRequest
    ) throws -> [AffectedPurchase] {
        var purchases: [AffectedPurchase] = []
        for purchase in try activePurchases(onChart: oldHash) {
            switch purchase {
            case .deep(let entitlement):
                purchases.append(try makePurchase(
                    transactionId: entitlement.transactionId,
                    module: EntitlementModule.baziDeep,
                    currentHash: oldHash, birthA: newRequest, birthB: nil, context: nil,
                    selfIsNewChart: true))
            case .pair(let entitlement, let snapshot):
                let birthB = try chartStore.birthRequest(contentHash: snapshot.personBHash)
                purchases.append(try makePurchase(
                    transactionId: entitlement.transactionId,
                    module: EntitlementModule.compatibility,
                    currentHash: snapshot.compatibilityHash,
                    birthA: newRequest, birthB: birthB, context: snapshot.context, selfIsNewChart: true))
            }
        }
        return purchases
    }

    /// 一张盘上有效的购买,只按这张盘的 hash 查(不依赖新盘请求):盘本身的深度解析购买 +
    /// 以这张盘为己方(A)、且有有效合盘购买的合盘对子。每个 (module, hash) 只取最近一笔。
    /// 「这张盘有没有购买」的唯一口径:`affectedByChartChange` 收集与「修改出生信息不许改成
    /// 时辰未知」的拦截(TASK-33.1)共用,两处不会一个说有、一个说没有。查询失败 throw。
    func activePurchases(onChart hash: String) throws -> [ChartPurchase] {
        var result: [ChartPurchase] = []
        if let deep = try latestActive(module: EntitlementModule.baziDeep, contentHash: hash) {
            result.append(.deep(deep))
        }
        for snapshot in try compatibilityStore.list(personAHash: hash) {
            if let pair = try latestActive(
                module: EntitlementModule.compatibility, contentHash: snapshot.compatibilityHash)
            {
                result.append(.pair(pair, snapshot))
            }
        }
        return result
    }

    /// 修改合盘名单里的对方(oldB → `newBRequest`):受影响的购买 = 「A + 旧对方」在各个
    /// 语境下的合盘快照上的合盘购买。A 盘请求取自本机存档。
    func affectedByPartnerChange(
        aHash: String, oldBHash: String, newBRequest: BaziCalculateRequest
    ) throws -> [AffectedPurchase] {
        let birthA = try chartStore.birthRequest(contentHash: aHash)
        var purchases: [AffectedPurchase] = []
        for snapshot in try compatibilityStore.list(personAHash: aHash, personBHash: oldBHash) {
            guard let pair = try latestActive(
                module: EntitlementModule.compatibility, contentHash: snapshot.compatibilityHash)
            else { continue }
            purchases.append(try makePurchase(
                transactionId: pair.transactionId, module: EntitlementModule.compatibility,
                currentHash: snapshot.compatibilityHash,
                birthA: birthA, birthB: newBRequest, context: snapshot.context, selfIsNewChart: false))
        }
        return purchases
    }

    /// 修改出生信息 / 修改对方时,新请求要不要**沿用存档里的偏移**(TASK-33.2)。
    ///
    /// 日期、时间(精确到分钟)、时区都没改,而且新旧都是时辰已知 → 沿用:否则服务端会用
    /// *当前的* tzdata 重新求偏移,tzdata 更新过的话,没改时间的用户也会得到不同的 hash,
    /// 被当成换了一张盘——每笔购买唯一的一次改绑被用掉、旧解读被删。其余情况(任一变了,
    /// 或时辰已知与否变了)返回 nil,按首次排盘处理(不带偏移)。
    ///
    /// 偏移仍然只来自服务端的排盘响应(这里是存档里的那一次),永远不来自表单。
    /// - `archived`: 存档的出生信息请求(`ChartSnapshotStore.birthRequest`,自带偏移);取不到传 nil。
    /// - `onOffsetMissing`: 该沿用却拿不到时的留痕(默认记 warning;退回不带偏移,按首次排盘)——
    ///   存档请求取不到,或存档里没有偏移,都走这里;条件本来就不满足(改了时间等)不留痕。
    static func archivedOffsetToCarry(
        formRequest: BaziCalculateRequest,
        archived: BaziCalculateRequest?,
        onOffsetMissing: (String) -> Void = { context in
            AppLogger.app.warning(
                "op=birthEdit.archivedOffsetMissing context=\(context, privacy: .public) — 退回不带偏移,按首次排盘"
            )
        },
        context: String
    ) -> Int? {
        // 存档的出生信息请求都取不到:无从判断改没改,只能按首次排盘
        guard let archived else {
            onOffsetMissing(context)
            return nil
        }
        // 有任一改动,或时辰已知与否变了(补时辰 / 改成未知):按首次排盘,不留痕。
        // 钟面精确到分钟:表单与存档的秒恒为 0(D1),仍按去掉秒比较,不依赖这一点
        guard formRequest.hourKnown, archived.hourKnown,
              String(formRequest.birthDatetime.dropLast(3)) == String(archived.birthDatetime.dropLast(3)),
              formRequest.timezone == archived.timezone
        else { return nil }
        guard let offset = archived.utcOffsetSeconds else {
            onOffsetMissing(context)
            return nil
        }
        return offset
    }

    /// (module, hash) 上最近的一笔有效购买;没有 → nil。查询失败 throw(不当作「没买过」)。
    func latestActive(module: String, contentHash: String) throws -> Entitlement? {
        var desc = FetchDescriptor<Entitlement>(
            predicate: #Predicate { $0.module == module && $0.contentHash == contentHash && $0.isActive == true },
            sortBy: [SortDescriptor(\.purchasedAt, order: .reverse)]
        )
        desc.fetchLimit = 1
        return try modelContext.fetch(desc).first
    }

    /// 组装一项:能发就带 `item`,不能发只带原因。`birthA` 为 nil = A 盘(自己)的存档缺
    /// 出生信息原料——修改对方时才会出现(用户自己换盘时 `birthA` 就是表单请求)。
    private func makePurchase(
        transactionId: String,
        module: String,
        currentHash: String,
        birthA: BaziCalculateRequest?,
        birthB: BaziCalculateRequest?,
        context: String?,
        selfIsNewChart: Bool
    ) throws -> AffectedPurchase {
        let reason: AffectedPurchase.UnavailableReason?
        if module == EntitlementModule.compatibility, birthB == nil {
            reason = .partnerBirthInfoMissing
        } else if birthA == nil {
            // 只在「修改对方」时出现(用户自己换盘时 birthA 就是表单请求)
            reason = .selfBirthInfoMissing
        } else if birthA?.hourKnown == false {
            // 用户自己换盘:新盘就是 A;修改对方:A 是存档里的自己
            if selfIsNewChart {
                // TASK-33.1 起「有购买时不允许改成时辰未知」在排盘之前就拦下,这里到不了;
                // 到达 = 拦截被绕过(流程被改坏),记 error 留痕,行为照旧(不进请求)
                AppLogger.app.error(
                    "op=entitlementRebind.hour_unknown_new_chart tx=\(transactionId.prefix(8), privacy: .public) — 33.1 的提交拦截没生效"
                )
                reason = .newChartHourUnknown
            } else {
                reason = .selfHourUnknown
            }
        } else if birthB?.hourKnown == false {
            reason = .partnerHourUnknown
        } else {
            reason = nil
        }
        if let reason {
            return AffectedPurchase(
                transactionId: transactionId, module: module, currentHash: currentHash,
                item: nil, reason: reason)
        }
        guard let birthA else {
            throw EntitlementRebindService.RebindError.selfBirthRequestMissing(transactionId: transactionId)
        }
        return AffectedPurchase(
            transactionId: transactionId, module: module, currentHash: currentHash,
            item: EntitlementRebindItem(
                transactionId: transactionId, module: module,
                birth: birthA, birthB: birthB, compatContext: context),
            reason: nil)
    }

    // MARK: 预检 / 提交

    /// 预检(dry_run=true):只发可以发的项,拿到每项状态。网络 / 业务错误原样上抛。
    func dryRun(_ purchases: [AffectedPurchase]) async throws -> [EntitlementRebindItemResult] {
        let items = purchases.compactMap(\.item)
        guard !items.isEmpty else { return [] }
        let response = try await apiClient.entitlementRebind(request: EntitlementRebindRequest(
            userLocalId: UserIdentity.userLocalId, dryRun: true, items: items))
        try Self.validate(response, against: items, dryRun: true)
        return response.items
    }

    /// 提交(dry_run=false):只发预检里可提交的项(movable / revertible / rebound)。
    /// 没有可提交的项 → 不发请求,返回空(服务端全有或全无,发一个必然 409 的请求没有意义)。
    /// 状态在预检之后又变 → 服务端 409 `REBIND_CONFLICT`(调用方据 `APIError.isRebindConflict`
    /// 重新预检),本机此时尚未做任何改动。
    func commit(_ purchases: [AffectedPurchase]) async throws -> [EntitlementRebindItemResult] {
        let items = purchases.compactMap(\.item)
        guard !items.isEmpty else { return [] }
        let response = try await apiClient.entitlementRebind(request: EntitlementRebindRequest(
            userLocalId: UserIdentity.userLocalId, dryRun: false, items: items))
        try Self.validate(response, against: items, dryRun: false)
        return response.items
    }

    /// 响应必须与请求逐项对应(服务端契约:每一项都回一条状态)。多出来的交易不拿去改
    /// 本机权益;少了的项不能当「没有状态」——确认框那一行会一直停在「正在核对购买…」,
    /// 而且被静默排除出提交;重复的项同样不对。三种都显式报错。`dry_run` 标志须与请求
    /// 一致(预检应答冒充提交结果时,本机会把没写的购买当成已转移)。
    private static func validate(
        _ response: EntitlementRebindResponse, against items: [EntitlementRebindItem], dryRun: Bool
    ) throws {
        let requested = Set(items.map(\.transactionId))
        let returned = Dictionary(grouping: response.items, by: \.transactionId)
        for result in response.items where !requested.contains(result.transactionId) {
            throw RebindError.unexpectedTransaction(transactionId: result.transactionId)
        }
        for (transactionId, results) in returned where results.count > 1 {
            throw RebindError.duplicateResult(transactionId: transactionId)
        }
        for transactionId in requested where returned[transactionId] == nil {
            throw RebindError.missingResult(transactionId: transactionId)
        }
        guard response.dryRun == dryRun else {
            throw RebindError.dryRunMismatch(responseDryRun: response.dryRun)
        }
    }

    // MARK: 本机落地

    /// 按响应把本机权益记录的 `contentHash` 改成 `to_hash`(深度 = 新盘;合盘 = 新对子)。
    /// 本机没有这笔交易 → 记日志跳过(购买在别的设备 / 已被删号流程清掉),不报错:
    /// 服务端已是事实源,下次登录同步会补回。保存失败 throw(调用方重试,幂等)。
    func applyLocalHashes(_ results: [EntitlementRebindItemResult]) throws {
        var updated = 0
        for result in results {
            let transactionId = result.transactionId
            let rows = try modelContext.fetch(FetchDescriptor<Entitlement>(
                predicate: #Predicate { $0.transactionId == transactionId }))
            if rows.isEmpty {
                AppLogger.app.info(
                    "op=entitlementRebind.local_skip tx_not_found tx=\(transactionId, privacy: .public)"
                )
                continue
            }
            for row in rows where row.contentHash != result.toHash {
                row.contentHash = result.toHash
                updated += 1
            }
        }
        try modelContext.save()
        AppLogger.app.info("op=entitlementRebind.local_applied results=\(results.count) updated=\(updated)")
    }
}
