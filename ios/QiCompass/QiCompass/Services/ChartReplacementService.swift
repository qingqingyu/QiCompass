import Foundation

/// 「替换本机命盘」的共用例程(TASK-32.7,D2 / D1 补充)。
///
/// 适用场景:用户改出生信息、补时辰——排盘得到新 hash,旧盘在本机被新盘取代。
/// 此前只有补时辰有这条流程(AddHourSheet 内联),且不通知云端:旧盘留在云端,别的
/// 设备拉取后新旧两张盘都被关联,下次 push 还会把旧盘推回去。
///
/// 本类型只做**本机**的四步(同步、可测、不碰网络):
/// 1. 当前用户的关联改到新盘(`UserSnapshotLinkStore.replaceLink`;仅老盘有 link 时——
///    临时人 / 他人盘本就无 link,不建)
/// 2. 名单与 M4/M5 输入 remap(与补时辰同款)
/// 3. 删除旧盘的本机解读:章节解读缓存(该 hash 的全部模块)、每日运势快照、
///    A 盘为旧 hash 的合盘快照(连同其解读)——拍板「改绑 · 旧解读」:改绑视为
///    「更正出生信息」,同时堵住「买一次,先看自己的,再改成别人的」
///    (TASK-49.1:三个删除之后,正在看的别人的盘记录与「买过命书的别人」名字表
///    跟到新 hash——`remapRoster: false` 时只跳过合盘名单那一行)
/// 4. 旧快照保留为未关联状态(可回溯,与补时辰相同)
///
/// 上报云端(登录时先 push 再 `/api/sync/replace`)在 `SyncManager`——它持有网络与
/// 登录态;本类型由 SyncManager 持有并对外暴露。
@MainActor
final class ChartReplacementService {

    /// 一次本机替换删掉了什么(日志与测试用)。
    struct Outcome: Equatable {
        let linkReplaced: Bool
        let deletedInterpretations: Int
        let deletedDailySnapshots: Int
        let deletedCompatSnapshots: Int
    }

    private let linkStore: UserSnapshotLinkStore
    private let interpretStore: InterpretationCacheStore
    private let dailyStore: DailyFortuneSnapshotStore
    private let compatibilityStore: CompatibilitySnapshotStore

    init(
        linkStore: UserSnapshotLinkStore,
        interpretStore: InterpretationCacheStore,
        dailyStore: DailyFortuneSnapshotStore,
        compatibilityStore: CompatibilitySnapshotStore
    ) {
        self.linkStore = linkStore
        self.interpretStore = interpretStore
        self.dailyStore = dailyStore
        self.compatibilityStore = compatibilityStore
    }

    /// 执行本机四步。新盘须已存档(调用方排盘后由 orchestrator 落库)。
    ///
    /// - Parameters:
    ///   - alias: 老盘的 link 别名(nil = 老盘无 link:不建新 link,其余三步照做)
    ///   - remapRoster: false 时跳过合盘名单那一行(TASK-49.4:更正「看别人的盘」里的人
    ///     不是更正合盘名单里那个人,名单不动);M4 / M5 输入照旧跟随
    /// - Throws: 任一步的 SwiftData 错误(显式上抛,不吞——本机替换是「旧盘解读删除」
    ///   与「关联改到新盘」的组合,半途失败必须让调用方知道)
    func replaceLocally(
        oldHash: String, newHash: String, alias: String?, remapRoster: Bool = true
    ) throws -> Outcome {
        guard oldHash != newHash else {
            throw ChartReplacementError.sameHash(contentHash: oldHash)
        }
        let userId = UserIdentity.currentUserId

        // 1. 关联改到新盘(仅老盘有 link 时;replaceLink 先写后删)
        var linkReplaced = false
        if let alias {
            try linkStore.replaceLink(
                userId: userId,
                newSnapshotHash: newHash,
                alias: alias,
                oldSnapshotHash: oldHash
            )
            linkReplaced = true
        }

        // 2. 名单 / M4·M5 输入 remap(两个 remapHash 都不 throw:写不进去时各自记日志)
        if remapRoster {
            CompatibilityRosterPersistence.remapHash(from: oldHash, to: newHash)
        }
        DeepUserInputPersistence.remapHash(from: oldHash, to: newHash)

        // 3. 删旧盘的本机解读
        let deletedInterpretations = try interpretStore.deleteAll(contentHash: oldHash)
        let deletedDaily = try dailyStore.deleteAll(chartHash: oldHash)
        let deletedCompat = try compatibilityStore.deleteAll(personAHash: oldHash)

        // 3b. TASK-49.1:正在看的别人的盘与「买过命书的别人叫什么」跟到新 hash。
        //    放在这里(三个删除都成功之后)是为了从合盘给妈妈补时辰时,正在看的记录
        //    也能跟到新盘——那条路只经过本例程。名字是复制不是搬:购买可能转不走,
        //    旧盘上仍有,旧条目留着。remapHash 只在记录就是 oldHash 时才写并发通知。
        try ViewedChartPersistence.remapHash(from: oldHash, to: newHash)
        PurchasedChartNames.copyName(from: oldHash, to: newHash)

        // 4. 旧快照保留为未关联状态(不删 ChartSnapshot)
        let outcome = Outcome(
            linkReplaced: linkReplaced,
            deletedInterpretations: deletedInterpretations,
            deletedDailySnapshots: deletedDaily,
            deletedCompatSnapshots: deletedCompat
        )
        // hash 可穷举还原出生信息(后端同款口径):日志只记前 8 位
        AppLogger.app.info(
            "op=chartReplacement.replaceLocally oldHash=\(oldHash.prefix(8), privacy: .public) newHash=\(newHash.prefix(8), privacy: .public) linkReplaced=\(linkReplaced) deletedInterpretations=\(deletedInterpretations) deletedDaily=\(deletedDaily) deletedCompat=\(deletedCompat)"
        )
        return outcome
    }
}

/// 补时辰等调用方只依赖这两个能力(由 SyncManager 实现;测试可换轻量替身,
/// 不必构造 AccountManager / 碰 Keychain)。
@MainActor
protocol ChartReplacementReporting: AnyObject {
    var chartReplacement: ChartReplacementService { get }
    func reportReplacement(oldHash: String, newHash: String) async
}

enum ChartReplacementError: Error, LocalizedError, Equatable {
    case sameHash(contentHash: String)

    var errorDescription: String? {
        switch self {
        case .sameHash(let hash):
            return "替换本机命盘:新旧 hash 相同(\(hash.prefix(8))),没有可替换的盘"
        }
    }
}
