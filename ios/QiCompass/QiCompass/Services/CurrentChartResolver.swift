import Foundation

/// 「现在看的是哪张盘」(TASK-49.1):深度 / 今日 / 我的三页都从这里取,不再各自去取
/// 最新 link。合盘、同步、排盘仍然用 link——它们要的就是用户自己。
struct CurrentChart: Equatable {
    enum Owner: Equatable {
        case own
        case other(alias: String)
    }

    let contentHash: String
    let owner: Owner
    /// 看别人时也带着自己的盘 hash(「已购」归属要用)。
    let ownHash: String

    var otherAlias: String? {
        if case .other(let alias) = owner { return alias }
        return nil
    }
}

/// resolver 只依赖这两个能力;真实实现是 `UserSnapshotLinkStore` / `ChartSnapshotStore`
/// (AppEnvironment 装配)。抽成协议只为可测:SwiftData 查询失败在内存容器里造不出来
/// (把实体从 schema 里拿掉也不抛,只返回空),要锁「查询出错原样上抛」得靠替身。
@MainActor
protocol OwnLinkProviding: AnyObject {
    func latestLink() throws -> UserSnapshotLink?
}

@MainActor
protocol ArchivedChartProviding: AnyObject {
    func get(contentHash: String) throws -> ChartSnapshot?
    func decodeResponse(from snapshot: ChartSnapshot) throws -> BaziResponse
}

extension UserSnapshotLinkStore: OwnLinkProviding {}
extension ChartSnapshotStore: ArchivedChartProviding {}

/// 判定规则(只有这一份实现):
///
/// | 情况 | 结果 |
/// |---|---|
/// | 没有自己的盘 | 清掉记录,返回 nil |
/// | 没有记录 | 自己 |
/// | 记录的 hash 就是自己的盘 | 清掉记录,返回自己 |
/// | 记录的盘在本机找不到,或内容解不开 | 记 error 日志 + 清掉记录,返回自己 |
/// | 查询 SwiftData 出错 | 往上抛,不能当成「找不到」 |
/// | 其余 | 别人 |
///
/// 自清时会同步发 `viewedChartChanged`(`ViewedChartPersistence.clear`):页面侧把这个
/// 调用放进 `Task` 里做,别在通知回调里同步重入。
@MainActor
struct CurrentChartResolver {
    let linkStore: any OwnLinkProviding
    let chartStore: any ArchivedChartProviding
    var defaults: UserDefaults = .standard

    func resolve() throws -> CurrentChart? {
        guard let own = try linkStore.latestLink() else {
            // 没有自己的盘(重置命盘 / 老安装):记录没有意义,清掉
            ViewedChartPersistence.clear(defaults)
            return nil
        }
        let ownHash = own.snapshotHash
        guard let viewed = ViewedChartPersistence.load(from: defaults) else {
            return CurrentChart(contentHash: ownHash, owner: .own, ownHash: ownHash)
        }
        if viewed.contentHash == ownHash {
            // 记录指向自己的盘(填的就是自己 → 回到自己):当作在看自己
            ViewedChartPersistence.clear(defaults)
            return CurrentChart(contentHash: ownHash, owner: .own, ownHash: ownHash)
        }
        // 往上抛:SwiftData 查询失败不是「找不到」,让页面走失败态
        guard let snapshot = try chartStore.get(contentHash: viewed.contentHash) else {
            AppLogger.app.error(
                "op=currentChart.resolve viewed_chart_missing hash=\(viewed.contentHash.prefix(8), privacy: .public) — 清掉记录,回到看自己"
            )
            ViewedChartPersistence.clear(defaults)
            return CurrentChart(contentHash: ownHash, owner: .own, ownHash: ownHash)
        }
        do {
            _ = try chartStore.decodeResponse(from: snapshot)
        } catch {
            // 老快照 schema 不兼容 / payload 损坏:这张盘打不开,回到看自己
            // (decodeResponse 已记 error 日志,这里只补一句去向)
            AppLogger.app.error(
                "op=currentChart.resolve viewed_chart_undecodable hash=\(viewed.contentHash.prefix(8), privacy: .public) — 清掉记录,回到看自己"
            )
            ViewedChartPersistence.clear(defaults)
            return CurrentChart(contentHash: ownHash, owner: .own, ownHash: ownHash)
        }
        return CurrentChart(
            contentHash: viewed.contentHash,
            owner: .other(alias: viewed.alias),
            ownHash: ownHash
        )
    }
}
