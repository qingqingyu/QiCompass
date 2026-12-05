import Foundation
import SwiftData

/// 跨设备命盘同步管理器(PR3.2)。
///
/// **核心职责**:
/// - pull:登录用户拉云端所有命盘 → 合并到本地(本地缺失的 insert,本地已有的 alias 不覆盖)
/// - push:上传本地所有命盘到云端(全量 UPSERT)
///
/// **触发时机**(T3 接入):
/// - 登录后 pull(首次登录拉云端)
/// - 创建/修改命盘后 push
/// - App 启动(若已登录)→ pull(后台静默)
///
/// **合并策略**:
/// - 本地 alias 优先(用户在本地改的 alias 是最新意图)
/// - 云端命盘本地缺失 → 从云端创建 ChartSnapshot + UserSnapshotLink
/// - 同 contentHash 命盘本地已存在 → 不覆盖(ChartSnapshot 字段全相同,UserSnapshotLink.alias 本地优先)
///
/// **错误处理**:
/// 失败不阻断 UI(state.failed + 日志),下次 App 启动重试。
@Observable
@MainActor
final class SyncManager {

    enum State: Equatable {
        case idle
        case pulling
        case pushing
        case ok(lastAction: String)  // "pulled 3" / "pushed 2"
        case failed(String)
    }

    private(set) var state: State = .idle

    private let apiClient: APIClient
    private let accountManager: AccountManager
    private let modelContext: ModelContext

    init(apiClient: APIClient, accountManager: AccountManager, modelContext: ModelContext) {
        self.apiClient = apiClient
        self.accountManager = accountManager
        self.modelContext = modelContext
    }

    // MARK: - pull

    /// 拉云端所有命盘 → 合并到本地(本地缺失的 insert,本地已有的不覆盖)。
    func pull() async {
        guard accountManager.isLoggedIn else {
            AppLogger.app.info("sync.pull.skip reason=not_logged_in")
            return
        }
        state = .pulling
        AppLogger.app.info("sync.pull.start")

        do {
            // Slice 6:pull 前先 backfill 老 link.userId(从 userLocalId 升级到 currentUserId)
            // 确保后续 collectLocalCharts 按 currentUserId 过滤能命中老命盘
            backfillLocalLinks()
            let resp = try await apiClient.syncPull()
            let pulledCount = resp.charts.count
            let insertedCount = await mergeToLocal(resp.charts)
            state = .ok(lastAction: "pulled \(pulledCount) (inserted \(insertedCount))")
            AppLogger.app.info(
                "sync.pull.ok pulled=\(pulledCount, privacy: .public) inserted=\(insertedCount, privacy: .public)"
            )
        } catch {
            AppLogger.app.error(
                "sync.pull.failed error=\(String(describing: error), privacy: .public)"
            )
            state = .failed(String(localized: "同步拉取失败，请稍后重试"))
        }
    }

    /// Slice 6 backfill:把本地 UserSnapshotLink.userId 从 userLocalId 升级到 currentUserId(后端 user_id)。
    ///
    /// 触发时机:登录后 pull 前调一次。让匿名时期建的 link 跟随账号迁移,后续
    /// collectLocalCharts 按 currentUserId 过滤能命中。
    ///
    /// 幂等:currentUserId == userLocalId(未登录)时直接 return,不做无意义写入。
    /// 已迁移过的 link(currentUserId)不会被再匹配 WHERE userId == userLocalId,自动跳过。
    private func backfillLocalLinks() {
        let currentUserId = UserIdentity.currentUserId
        let userLocalId = UserIdentity.userLocalId
        guard currentUserId != userLocalId else {
            // 未登录或 Keychain 数据缺失,currentUserId 兜底返 userLocalId → 无需迁移
            return
        }

        let pred = #Predicate<UserSnapshotLink> { $0.userId == userLocalId }
        let desc = FetchDescriptor<UserSnapshotLink>(predicate: pred)
        let legacyLinks: [UserSnapshotLink]
        do {
            legacyLinks = try modelContext.fetch(desc)
        } catch {
            AppLogger.persistence.error(
                "sync.backfillLocalLinks.fetch_failed error=\(String(describing: error), privacy: .public)"
            )
            return
        }
        guard !legacyLinks.isEmpty else {
            AppLogger.app.info("sync.backfillLocalLinks.skip reason=no_legacy_links")
            return
        }
        for link in legacyLinks {
            link.userId = currentUserId
        }
        do {
            try modelContext.save()
            AppLogger.app.info(
                "sync.backfillLocalLinks.ok migrated=\(legacyLinks.count, privacy: .public) from=userLocalId to=backendUserId"
            )
        } catch {
            AppLogger.persistence.error(
                "sync.backfillLocalLinks.save_failed error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    /// 合并云端命盘到本地 SwiftData。
    /// 仅当本地缺失(contentHash 不存在)时 insert;已有的不动(本地 alias 优先)。
    private func mergeToLocal(_ remoteCharts: [ChartSyncData]) async -> Int {
        var inserted = 0
        for remote in remoteCharts {
            // 查本地是否已有此 contentHash
            let hash = remote.contentHash
            let pred = #Predicate<ChartSnapshot> { $0.contentHash == hash }
            let desc = FetchDescriptor<ChartSnapshot>(predicate: pred)
            let existing = (try? modelContext.fetch(desc)) ?? []
            if !existing.isEmpty {
                // 本地已有 → 不覆盖(本地 alias 优先,ChartSnapshot 字段确定性相同)
                continue
            }

            // 本地缺失 → 从云端创建 ChartSnapshot + UserSnapshotLink
            guard let snapshot = buildChartSnapshot(from: remote) else {
                AppLogger.app.warning(
                    "sync.pull.skip_chart reason=decode_failed hash=\(remote.contentHash.prefix(8), privacy: .public)"
                )
                continue
            }
            modelContext.insert(snapshot)

            let link = UserSnapshotLink(
                userId: UserIdentity.currentUserId,
                snapshotHash: remote.contentHash,
                alias: remote.alias
            )
            modelContext.insert(link)
            inserted += 1
        }

        if inserted > 0 {
            do {
                try modelContext.save()
                AppLogger.app.info("sync.pull.merge_saved inserted=\(inserted, privacy: .public)")
            } catch {
                AppLogger.persistence.error(
                    "sync.pull.merge_save_failed error=\(String(describing: error), privacy: .public)"
                )
            }
        }
        return inserted
    }

    /// ChartSyncData → ChartSnapshot(仅确定性字段)。
    /// 失败返 nil(Base64 解码失败 / ISO 8601 解析失败)。
    private func buildChartSnapshot(from data: ChartSyncData) -> ChartSnapshot? {
        guard let birthDate = SyncDateFormatter.parse(data.birthSolarTime),
              let createdAt = SyncDateFormatter.parse(data.createdAt),
              let calcRule = Data(base64Encoded: data.calcRuleSnapshotBase64),
              let payload = data.payloadJson.data(using: .utf8) else {
            return nil
        }
        return ChartSnapshot(
            contentHash: data.contentHash,
            schemaVersion: data.schemaVersion,
            birthSolarTime: birthDate,
            gender: data.gender,
            cityLongitude: data.cityLongitude,
            cityTimezone: data.cityTimezone,
            ziHourRule: data.ziHourRule,
            calcRuleSnapshot: calcRule,
            payload: payload,
            createdAt: createdAt
        )
    }

    // MARK: - push

    /// 上传本地所有命盘到云端(全量 UPSERT)。
    func push() async {
        guard accountManager.isLoggedIn else {
            AppLogger.app.info("sync.push.skip reason=not_logged_in")
            return
        }
        state = .pushing
        AppLogger.app.info("sync.push.start")

        do {
            let charts = collectLocalCharts()
            AppLogger.app.info(
                "sync.push.collect count=\(charts.count, privacy: .public)"
            )
            let resp = try await apiClient.syncPush(request: SyncPushRequest(charts: charts))
            state = .ok(lastAction: "pushed \(resp.upsertedCount) (total \(resp.totalCount))")
            AppLogger.app.info(
                "sync.push.ok upserted=\(resp.upsertedCount, privacy: .public) total=\(resp.totalCount, privacy: .public)"
            )
        } catch {
            AppLogger.app.error(
                "sync.push.failed error=\(String(describing: error), privacy: .public)"
            )
            state = .failed(String(localized: "同步上传失败，请稍后重试"))
        }
    }

    /// 收集本地所有命盘(UserSnapshotLink + 对应 ChartSnapshot)→ [ChartSyncData]。
    ///
    /// **Slice 6 修复隐藏 bug**:按 `link.userId == UserIdentity.currentUserId` 严格过滤,
    /// 不返其他用户的命盘(老代码无 filter,若同设备多用户会推送错数据 — v1 单账号不暴露,
    /// 但账号系统接通后必须修)。
    /// 缺失 ChartSnapshot 的 link 跳过(数据异常,不阻断同步)。
    private func collectLocalCharts() -> [ChartSyncData] {
        let currentUserId = UserIdentity.currentUserId
        let linkDesc = FetchDescriptor<UserSnapshotLink>(
            predicate: #Predicate { $0.userId == currentUserId },
            sortBy: [SortDescriptor(\.createdAt, order: .forward)]
        )
        let links = (try? modelContext.fetch(linkDesc)) ?? []
        var result: [ChartSyncData] = []
        for link in links {
            let hash = link.snapshotHash
            let pred = #Predicate<ChartSnapshot> { $0.contentHash == hash }
            let snapDesc = FetchDescriptor<ChartSnapshot>(predicate: pred)
            guard let snapshot = (try? modelContext.fetch(snapDesc))?.first else {
                AppLogger.persistence.warning(
                    "sync.push.skip_link reason=no_snapshot hash=\(hash.prefix(8), privacy: .public)"
                )
                continue
            }
            guard let data = toSyncData(link: link, snapshot: snapshot) else {
                continue
            }
            result.append(data)
        }
        return result
    }

    /// ChartSnapshot + UserSnapshotLink → ChartSyncData。
    /// 2026-12-05 拍板:payload 整包上传,**不再剔除** `archived_birth_datetime` /
    /// `archived_geoname_id`——它们是解读请求重建出生信息的原料(D4 B1),剔除后新设备
    /// 拉下来的盘落「命盘信息不完整」;同步包本就含出生真太阳时与出生地经纬度,精确
    /// 钟面时间的边际隐私增量很小,已写入隐私政策「云同步」条。编码异常返 nil(调用方
    /// 跳过该盘,失败详情进日志)。
    private func toSyncData(link: UserSnapshotLink, snapshot: ChartSnapshot) -> ChartSyncData? {
        guard let payloadJson = Self.syncPayloadJson(
            from: snapshot.payload, contentHash: snapshot.contentHash
        ) else {
            return nil  // 失败详情已由 syncPayloadJson 记日志
        }
        return ChartSyncData(
            contentHash: snapshot.contentHash,
            alias: link.alias,
            schemaVersion: snapshot.schemaVersion,
            birthSolarTime: SyncDateFormatter.format(snapshot.birthSolarTime),
            gender: snapshot.gender,
            cityLongitude: snapshot.cityLongitude,
            cityTimezone: snapshot.cityTimezone,
            ziHourRule: snapshot.ziHourRule,
            calcRuleSnapshotBase64: snapshot.calcRuleSnapshot.base64EncodedString(),
            payloadJson: payloadJson,
            createdAt: SyncDateFormatter.format(link.createdAt)
        )
    }

    /// ChartSnapshot.payload → 同步包 `payloadJson`(纯函数,可测)。payload **整包**
    /// 原样上行(含 archived_birth_datetime / archived_geoname_id,2026-12-05 拍板),
    /// 逐键不改写——改写会让新设备拉下来的盘与发送端存档漂移。
    ///
    /// - Returns: 合法 UTF-8 且顶层为 JSON 对象 → 原始字节对应的字符串;否则 nil
    ///   (调用方跳过该盘,失败原因记日志——不静默推坏数据,也不吞错误类别)
    static func syncPayloadJson(from payload: Data, contentHash: String) -> String? {
        guard let payloadJson = String(data: payload, encoding: .utf8) else {
            AppLogger.persistence.error(
                "op=sync.toSyncData.encode_failed hash=\(contentHash, privacy: .public) — payload 非合法 UTF-8,该盘跳过同步")
            return nil
        }
        do {
            guard try JSONSerialization.jsonObject(with: payload) is [String: Any] else {
                AppLogger.persistence.error(
                    "op=sync.toSyncData.encode_failed hash=\(contentHash, privacy: .public) — payload 顶层不是 JSON 对象,该盘跳过同步")
                return nil
            }
        } catch {
            AppLogger.persistence.error(
                "op=sync.toSyncData.encode_failed hash=\(contentHash, privacy: .public) error=\(String(describing: error), privacy: .public) — payload 不是合法 JSON,该盘跳过同步")
            return nil
        }
        return payloadJson
    }
}
