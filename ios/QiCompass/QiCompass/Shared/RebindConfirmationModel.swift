import Foundation
import SwiftUI

/// 「预检 → 确认 → 提交」的流程状态(TASK-32.8),「修改出生信息」与「修改合盘对方」
/// 两个入口共用(`RebindConfirmSheet` 只认这个模型)。
///
/// 状态机:
/// - `prepare()`:dry_run,把每项状态填进 `rows`;没有要转的项时不发请求
/// - `commit()`:只提交可提交的项(movable / revertible / rebound);409 → 服务端整批
///   没写 → 自动重新 `prepare()` 刷新确认框;其它错误 → `.failed`(留在确认框,可重试——
///   服务端对同一目标幂等,上次其实成功了的话这次每项返回 `rebound`)
/// - 提交成功(或本就没有要转的项)→ `settledResults` 非 nil,宿主据此做本机收尾
///
/// 本类型不碰本机数据;「服务端已定、本机还没落地」的收尾由宿主完成(失败调 `fail(_:)`
/// 留在确认框,再按一次确认只重做本机这一步)。
@Observable
@MainActor
final class RebindConfirmationModel {

    /// 确认框的一行:一笔购买 + 它的状态(`nil` = 本机判定无法转移,没发给服务端)。
    struct Row: Identifiable, Equatable {
        let purchase: AffectedPurchase
        let status: RebindStatus?
        var id: String { purchase.id }
    }

    enum Phase: Equatable {
        case checking
        case ready
        case committing
        case failed(String)
    }

    enum CommitOutcome {
        /// 服务端已写入(或本就没有要转的项);results 用于本机落地。
        case committed([EntitlementRebindItemResult])
        /// 预检之后状态又变(409 REBIND_CONFLICT):已重新预检、确认框已刷新,宿主什么都不做。
        case conflict
    }

    /// 提交请求发出后失败、用户又点了取消时,服务端到底写没写的核实结果。
    enum CancelResolution {
        /// 服务端没写(预检里没有任何一项是 `rebound`):按普通取消处理。
        case nothingHappened
        /// 服务端已经写了(上次只是响应没回来):宿主按成功收尾。
        case alreadyCommitted([EntitlementRebindItemResult])
        /// 核实不了(网络仍不通):宿主保留待完成记录,下次启动重放。
        case unknown
    }

    let service: EntitlementRebindService
    let purchases: [AffectedPurchase]

    private(set) var phase: Phase = .checking
    private(set) var rows: [Row] = []
    /// 服务端已定的结果(提交成功,或本就没有要转的项 → 空)。nil = 还没定。
    private(set) var settledResults: [EntitlementRebindItemResult]?
    /// 是否发过提交请求(取消时据此判断要不要向服务端核实)。
    private(set) var commitAttempted = false

    init(service: EntitlementRebindService, purchases: [AffectedPurchase]) {
        self.service = service
        self.purchases = purchases
    }

    var serverSettled: Bool { settledResults != nil }

    /// 有可以发给服务端的项。
    var needsServer: Bool { purchases.contains { $0.transferable } }

    /// 预检里服务端允许提交的项数(确认按钮文案用:0 时按钮只写「确认」)。
    var committableCount: Int {
        rows.filter { $0.status?.isCommittable == true }.count
    }

    var isBusy: Bool { phase == .checking || phase == .committing }

    var errorMessage: String? {
        if case .failed(let message) = phase { return message }
        return nil
    }

    func status(of purchaseID: String) -> RebindStatus? {
        rows.first { $0.id == purchaseID }?.status
    }

    // MARK: 流程

    /// 预检。没有要转的项 → 直接就绪(确认框只写「旧解读会删除」那句)。
    func prepare() async {
        phase = .checking
        settledResults = nil
        guard needsServer else {
            rows = purchases.map { Row(purchase: $0, status: nil) }
            settledResults = []
            phase = .ready
            return
        }
        do {
            let results = try await service.dryRun(purchases)
            apply(results)
            phase = .ready
        } catch {
            AppLogger.app.error(
                "op=entitlementRebind.dryRun failed error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed(Self.message(for: error))
        }
    }

    /// 提交。预检 / 提交在飞 → nil(防重入);预检失败过的(没有状态行)先重新预检,
    /// 拿到逐项状态后**停在确认框**返回 nil——用户还没看过每项的去向(可转 / 不能转),
    /// 不能这一次按键就直接提交;再按一次确认才提交。
    /// 提交失败落 `.failed` 返回 nil,宿主什么都不做——再按一次确认走这里重试。
    func commit() async -> CommitOutcome? {
        if phase == .checking || phase == .committing { return nil }
        if rows.isEmpty, needsServer {
            await prepare()
            return nil
        }
        let committable = purchases.filter { status(of: $0.id)?.isCommittable == true }
        guard !committable.isEmpty else {
            // 预检里每一项都不可提交:服务端没什么可写的,按「已定、零项」收尾
            settledResults = []
            return .committed([])
        }
        phase = .committing
        commitAttempted = true
        do {
            let results = try await service.commit(committable)
            apply(results)
            settledResults = results
            phase = .ready
            return .committed(results)
        } catch let error as APIError where APIError.isRebindConflict(error) {
            // 服务端整批未写入:本机不动,重新预检刷新确认框
            AppLogger.app.warning(
                "op=entitlementRebind.conflict items=\(committable.count) — 重新预检"
            )
            commitAttempted = false
            await prepare()
            return .conflict
        } catch {
            AppLogger.app.error(
                "op=entitlementRebind.commit failed error=\(String(describing: error), privacy: .public)"
            )
            // 网络类失败不确定服务端写没写:commitAttempted 保持 true,取消时核实
            phase = .failed(Self.message(for: error))
            return nil
        }
    }

    /// 宿主的本机收尾失败:留在确认框显示原因;再按一次确认只重做本机这一步
    /// (`serverSettled` 已为 true,宿主不再调 `commit()`)。
    func fail(_ message: String) {
        phase = .failed(message)
    }

    /// 提交请求失败后用户取消:向服务端核实上一次写没写。
    func resolveAfterUncertainCommit() async -> CancelResolution {
        guard commitAttempted, !serverSettled, needsServer else { return .nothingHappened }
        do {
            let results = try await service.dryRun(purchases)
            let moved = results.filter { $0.status == .rebound }
            return moved.isEmpty ? .nothingHappened : .alreadyCommitted(moved)
        } catch {
            AppLogger.app.error(
                "op=entitlementRebind.resolveCancel failed error=\(String(describing: error), privacy: .public)"
            )
            return .unknown
        }
    }

    // MARK: 工具

    private func apply(_ results: [EntitlementRebindItemResult]) {
        let byID = Dictionary(results.map { ($0.transactionId, $0.status) }, uniquingKeysWith: { first, _ in first })
        rows = purchases.map { Row(purchase: $0, status: byID[$0.id]) }
    }

    private static func message(for error: Error) -> String {
        // 限流(429 RATE_LIMITED):说「稍后再试」而不是「检查网络」——重试按钮还在
        if APIError.isRateLimited(error) { return L10n.Errors.rateLimitedSubtitle }
        // 请求本身被拒(422:出生信息对不上 / 不合契约):同一请求重试必再失败,不是网络问题
        if APIError.isRequestRejected(error) || APIError.isBirthHashMismatch(error) {
            return L10n.Rebind.errorRejected
        }
        return L10n.Rebind.errorNetwork
    }
}

extension RebindConfirmationModel: Identifiable {
    var id: ObjectIdentifier { ObjectIdentifier(self) }
}
