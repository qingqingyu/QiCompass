import Foundation
import SwiftUI

/// 修改合盘名单里的对方时,把「A + 旧对方」上的合盘购买转到新对方(TASK-32.8)。
///
/// 触发条件:`updateTempEntry` 改了输入,且旧对方的盘已解析(`resolvedContentHash` 已知),
/// 且「A + 旧对方」的合盘快照上有有效合盘购买。此时不直接走「改了当前对方就强制重算」,
/// 而是按顺序:
/// 1. 为新输入排 B 盘,按未关联快照存档(`prepare`):按首次排盘不带偏移,只有新输入的
///    日期、时间、时区与旧对方都没改时沿用旧 B 盘存档里的偏移(TASK-33.2)
/// 2. 预检 → 确认框(`RebindConfirmationModel` / `RebindConfirmSheet`)
/// 3. 确认 → 提交改绑 → 删除旧对子的合盘快照 → 名单条目回填新 B 盘 hash → 宿主继续
///    既有的强制重算流程(`onCommitted`)
/// 4. 取消 → 名单还原成修改前的样子,丢弃新排的 B 盘(`onCancelled`)
///
/// 服务端提交之后、本机三步(权益记录 / 旧快照 / 名单)完成之前被杀:本机权益留在旧对子上
/// (新对子显示未购买),窗口只有几毫秒的同步写——不设待完成记录(「修改出生信息」那条
/// 路径的记录在 `BirthEditJournal`)。
@Observable
@MainActor
final class PartnerEditRebindCoordinator {

    /// 一次进行中的修改(确认框在等用户)。
    private struct Pending {
        let old: RosterEntry
        let new: RosterEntry
        /// 新 B 盘的 hash。
        let newHash: String
        /// 旧对子(A + 旧对方)的合盘快照 hash,改绑成功后删除。
        let oldPairHashes: [String]
    }

    /// 等待确认的改绑(nil = 没有)。
    private(set) var confirmation: RebindConfirmationModel?

    /// 改绑完成(本机已落地;参数 = 修改前 / 修改后的条目):宿主继续「改了当前对方就强制重算」。
    var onCommitted: ((RosterEntry, RosterEntry) -> Void)?
    /// 用户取消(名单已还原):宿主回名单页。
    var onCancelled: (() -> Void)?
    /// 改绑流程本身出错(本机已还原 / 确认框留着):宿主给人话提示。
    var onFailure: ((String) -> Void)?

    private let vm: CompatibilityViewModel
    private let apiClient: APIClient
    private let chartStore: ChartSnapshotStore
    private let linkStore: UserSnapshotLinkStore
    private let interpretStore: InterpretationCacheStore
    private let dailyStore: DailyFortuneSnapshotStore
    private let compatibilityStore: CompatibilitySnapshotStore
    private let rebind: EntitlementRebindService
    private var pending: Pending?
    /// 已排好存档、但流程还没走到确认框的新 B 盘(此刻流程出错 / 不继续 → 由本类丢掉)。
    private var preparedChartHash: String?

    init(
        vm: CompatibilityViewModel,
        apiClient: APIClient,
        chartStore: ChartSnapshotStore,
        linkStore: UserSnapshotLinkStore,
        interpretStore: InterpretationCacheStore,
        dailyStore: DailyFortuneSnapshotStore,
        compatibilityStore: CompatibilitySnapshotStore,
        rebind: EntitlementRebindService
    ) {
        self.vm = vm
        self.apiClient = apiClient
        self.chartStore = chartStore
        self.linkStore = linkStore
        self.interpretStore = interpretStore
        self.dailyStore = dailyStore
        self.compatibilityStore = compatibilityStore
        self.rebind = rebind
    }

    /// `updateTempEntry` 成功后调用。返回 true = 确认框已挂出,宿主先不要重算;
    /// false = 不涉及购买转移(或输入 / hash 没变),宿主按原流程继续。
    /// 抛错 = 排新 B 盘 / 查存档失败,本机名单仍是改后的样子——宿主调 `abort()` 还原。
    func prepare(old: RosterEntry, new: RosterEntry) async throws -> Bool {
        guard
            case .temp(let input, _, _, _) = new,
            let oldBHash = old.resolvedContentHash,
            let aHash = vm.currentPersonAHash,
            new.id != old.id,
            // 称呼进了 id 但不在输入里:只改称呼 = 还是同一个人,没有新盘可转
            old.tempInput != input
        else { return false }
        let oldPairs = try compatibilityStore.list(personAHash: aHash, personBHash: oldBHash)
        var hasPurchase = false
        for pair in oldPairs {
            if try rebind.latestActive(
                module: EntitlementModule.compatibility, contentHash: pair.compatibilityHash) != nil
            {
                hasPurchase = true
            }
        }
        guard hasPurchase else { return false }

        // 1. 为新输入排 B 盘,按未关联快照存档。首次排盘不带偏移——除非新输入的日期、时间、
        //    时区与旧对方都没改(TASK-33.2):那时沿用旧 B 盘存档里的偏移,服务端不会因为 tzdata
        //    更新把「没改时间」算成另一张盘(用掉唯一一次改绑)。偏移只来自服务端的排盘响应
        //    (这里是旧 B 盘存档里的那一次),永远不来自表单
        var bRequest = BaziCalculateRequest.archiveRequest(for: input)
        // 旧 B 盘的存档取不到(快照没了 / payload 解码失败)→ 当作没有存档偏移:退回不带偏移、
        // 记 warning(`archivedOffsetToCarry` 留痕),不让修改对方整个失败——偏移只是「没改时间
        // 时少用一次改绑」的优化,拿不到就按首次排盘走(解码失败 `decodeResponse` 已记 error)
        let oldBRequest: BaziCalculateRequest?
        do {
            oldBRequest = try chartStore.birthRequest(contentHash: oldBHash)
        } catch {
            AppLogger.persistence.error(
                "op=partnerEdit.oldBirthRequest decode_failed hash=\(oldBHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public) — 退回不带偏移"
            )
            oldBRequest = nil
        }
        bRequest.utcOffsetSeconds = EntitlementRebindService.archivedOffsetToCarry(
            formRequest: bRequest, archived: oldBRequest, context: "partnerEdit")
        let bResponse = try await apiClient.calculateBazi(request: bRequest)
        _ = try chartStore.upsert(response: bResponse, request: bRequest)
        // 从这里起这张盘是新排的:流程没走到确认框就要丢掉(否则留一张无关联的孤儿存档)。
        // 确认框挂出后由 `pending.newHash` 接管(取消时丢)
        preparedChartHash = bResponse.contentHash
        // hash 没变:就是旧对方那张盘(已被旧对子引用),不丢、不用转
        guard bResponse.contentHash != oldBHash else {
            preparedChartHash = nil
            return false
        }
        // 时辰未知的新对方合不了盘,也就没有可转的目标(宿主按原流程重算)
        guard bResponse.isHourKnown else { return abortPreparedChart() }
        var target = bRequest
        target.utcOffsetSeconds = bResponse.utcOffsetSeconds

        let purchases = try rebind.affectedByPartnerChange(
            aHash: aHash, oldBHash: oldBHash, newBRequest: target)
        guard !purchases.isEmpty else { return abortPreparedChart() }
        preparedChartHash = nil
        pending = Pending(
            old: old, new: new, newHash: bResponse.contentHash,
            oldPairHashes: oldPairs.map(\.compatibilityHash))
        let model = RebindConfirmationModel(service: rebind, purchases: purchases)
        confirmation = model
        await model.prepare()
        return true
    }

    /// 确认框之前流程不继续:丢掉刚排的 B 盘,返回 false(宿主按原流程继续)。
    private func abortPreparedChart() -> Bool {
        if let hash = preparedChartHash {
            preparedChartHash = nil
            discardNewChart(hash)
        }
        return false
    }

    /// 确认框确认:提交(服务端还没定的话)→ 本机落地 → `onCommitted`。
    func confirm() async {
        guard let model = confirmation, let pending else { return }
        if !model.serverSettled {
            guard let outcome = await model.commit() else { return }
            if case .conflict = outcome { return }
        }
        await land(model: model, pending: pending, results: model.settledResults ?? [])
    }

    /// 确认框取消:名单还原、丢弃新 B 盘 → `onCancelled`。上一次提交发出去后失败了
    /// (服务端写没写未知)→ 先核实:已写 → 按确认收尾;核实不了 → 不还原(名单已是新对方,
    /// 权益按未转移处理,下次登录同步会按服务端补回)。
    func cancel() async {
        guard let model = confirmation, let pending else { return }
        if model.commitAttempted, !model.serverSettled {
            switch await model.resolveAfterUncertainCommit() {
            case .alreadyCommitted(let results):
                await land(model: model, pending: pending, results: results)
                return
            case .unknown:
                AppLogger.app.warning(
                    "op=partnerEdit.cancel commit_unverified — 名单保持新对方,权益按未转移处理"
                )
                do {
                    try vm.applyResolvedHash(entryID: pending.new.id, resolvedHash: pending.newHash)
                } catch {
                    onFailure?(error.localizedDescription)
                    return
                }
                self.pending = nil
                confirmation = nil
                onCommitted?(pending.old, pending.new)
                return
            case .nothingHappened:
                break
            }
        }
        confirmation = nil
        do {
            try vm.restoreRosterEntry(pending.old, replacing: pending.new.id)
        } catch {
            // 还原不了(条目已被并发移走):名单已是别的样子,只提示
            AppLogger.persistence.error(
                "op=partnerEdit.cancel restore_failed entry_id=\(pending.new.id, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            onFailure?(error.localizedDescription)
            return
        }
        discardNewChart(pending.newHash)
        self.pending = nil
        onCancelled?()
    }

    /// 流程在确认框之前出错(排 B 盘 / 查存档失败):把名单还原成修改前,丢弃已排出的新 B 盘。
    func abort(old: RosterEntry, new: RosterEntry) {
        _ = abortPreparedChart()
        do {
            try vm.restoreRosterEntry(old, replacing: new.id)
        } catch {
            onFailure?(L10n.Rebind.errorRestore)
            AppLogger.persistence.error(
                "op=partnerEdit.abort restore_failed entry_id=\(new.id, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    /// 本机三步:权益记录改到新对子 → 删旧对子快照 → 名单条目回填新 B 盘 hash。
    /// 任一步失败留在确认框(服务端已定,再按一次确认只重做这三步)。
    private func land(
        model: RebindConfirmationModel, pending: Pending, results: [EntitlementRebindItemResult]
    ) async {
        do {
            try rebind.applyLocalHashes(results)
            for hash in pending.oldPairHashes {
                _ = try compatibilityStore.delete(compatibilityHash: hash)
            }
            try vm.applyResolvedHash(entryID: pending.new.id, resolvedHash: pending.newHash)
        } catch {
            AppLogger.persistence.error(
                "op=partnerEdit.land failed old_b=\(pending.old.resolvedContentHash?.prefix(8) ?? "nil", privacy: .public) new_b=\(pending.newHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            model.fail(L10n.Rebind.errorFinish)
            return
        }
        AppLogger.app.info(
            "op=partnerEdit.done old_b=\(pending.old.resolvedContentHash?.prefix(8) ?? "nil", privacy: .public) new_b=\(pending.newHash.prefix(8), privacy: .public) rebound=\(results.count) deleted_pairs=\(pending.oldPairHashes.count)"
        )
        // 回传名单里**现在**的那一条(已回填新 B 盘 hash),宿主据此续接强制重算
        let landed = vm.roster.first { $0.id == pending.new.id } ?? pending.new
        self.pending = nil
        confirmation = nil
        onCommitted?(pending.old, landed)
    }

    private func discardNewChart(_ hash: String) {
        do {
            try chartStore.deleteIfUnreferenced(
                contentHash: hash, linkStore: linkStore, interpretStore: interpretStore,
                dailyStore: dailyStore, compatibilityStore: compatibilityStore)
        } catch {
            AppLogger.persistence.error(
                "op=partnerEdit.discard failed hash=\(hash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
    }
}
