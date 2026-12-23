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
    private let auth: any SyncAuthentication
    private let modelContext: ModelContext
    /// 当前账号(已登录 = `UserIdentity.currentUserId`,即后端 user id;只在
    /// `auth.isLoggedIn` 时读取)。TASK-40.2:待上报替换按账号隔离,补报只报
    /// 属于当前账号的项。闭包注入,测试替身拨账号(Keychain 单测构造不出来)。
    private let currentAccountId: () -> String?

    /// 「替换本机命盘」例程(TASK-32.7):补时辰 / 改出生信息换盘时调用;pull 拉到
    /// 云端替换记录时也在本机执行同一步(不再上报)。
    let chartReplacement: ChartReplacementService
    /// 待上报的替换(网络失败 / 未登录时留下,下次 pull / push 前补报)。
    private let outbox: ChartReplacementOutbox

    init(
        apiClient: APIClient,
        auth: any SyncAuthentication,
        modelContext: ModelContext,
        defaults: UserDefaults = .standard,
        currentAccountId: @escaping () -> String? = { UserIdentity.currentUserId }
    ) {
        self.apiClient = apiClient
        self.auth = auth
        self.modelContext = modelContext
        self.currentAccountId = currentAccountId
        // 同一个 ModelContext 建四个 store 封装(与 AppEnvironment 的装配同款:
        // store 只是 context 的薄封装,共享 context 即共享同一份持久化)
        self.chartReplacement = ChartReplacementService(
            linkStore: UserSnapshotLinkStore(context: modelContext),
            interpretStore: InterpretationCacheStore(context: modelContext),
            dailyStore: DailyFortuneSnapshotStore(context: modelContext),
            compatibilityStore: CompatibilitySnapshotStore(context: modelContext)
        )
        self.outbox = ChartReplacementOutbox(defaults: defaults)
    }

    // MARK: - 替换本机命盘(TASK-32.7)

    /// 本机替换做完后上报云端:先 push(新盘上云),再调 `/api/sync/replace`(旧盘下云 +
    /// 记替换记录)。顺序不能反——先 replace 再 push 的话,push 一失败云端就两张盘都没有。
    ///
    /// 步骤:①**先同步落待上报队列**(不依赖网络;之后任何一步失败、进程被杀,这条替换
    /// 都不会丢)→ ②未登录就此打住:不发任何请求——旧盘可能在这个账号登出之前就上过云
    /// (登录时 push 过),不入队的话重新登录后旧盘永远留在云端,新设备会拉到新旧两张盘;
    /// 登录则 ③上传新盘(`uploadLocalCharts`,**不带** push 的预补报——刚入队的这一条
    /// 要等新盘上云之后才能报)→ ④补报(`flushPending`,连同上一次没报上去的)→
    /// ⑤新盘在 ③ 被当作「已被替换的盘」跳过时(改回原盘)补传一次,见函数体。
    /// 网络失败只记日志,队列里的留在下次 pull / push 前补报。
    ///
    /// 调用方(补时辰 / 改出生信息)不必等本方法返回:本机替换已在此前完成,这里的
    /// 两次网络请求(单请求超时见 `LiveAPIClient.init`,2026-12-20 起 1020 秒,此前 180 秒)
    /// 不该挡住「换盘成功」的反馈,用 `Task { await ... }` 放后台跑。
    func reportReplacement(oldHash: String, newHash: String) async {
        do {
            // 入队时记下账号(TASK-40.2):已登录记当前账号,未登录记 nil
            // (报给下一个登录的账号)
            try outbox.enqueue(
                oldHash: oldHash, newHash: newHash,
                accountId: auth.isLoggedIn ? currentAccountId() : nil)
        } catch {
            AppLogger.persistence.error(
                "sync.replace.enqueue_failed oldHash=\(oldHash.prefix(8), privacy: .public) newHash=\(newHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            return
        }
        guard auth.isLoggedIn else {
            AppLogger.app.info(
                "sync.replace.queued reason=not_logged_in oldHash=\(oldHash.prefix(8), privacy: .public) newHash=\(newHash.prefix(8), privacy: .public)"
            )
            return
        }
        guard let skippedByPush = await uploadLocalCharts() else {
            // 新盘没上云就不报替换(否则云端两张盘都没有);留在队列,下次 push 成功后补报
            AppLogger.app.info(
                "sync.replace.queued reason=push_failed oldHash=\(oldHash.prefix(8), privacy: .public) newHash=\(newHash.prefix(8), privacy: .public)"
            )
            return
        }
        await flushPending()
        if skippedByPush.contains(newHash) {
            // 「改回原盘」(X→Y 之后又改回 X):新盘 X 在服务端还是「已被替换的盘」,③ 的上传
            // 被 skipped_replaced 挡掉了。④ 的替换记录 Y→X 上报之后 X 才不再是墓碑——补传
            // 一次;不补的话云端两张盘都没有(Y 已下云、X 没传上去),要等下一次登录 /
            // 改名触发的 push 才回来,新设备在这期间 pull 不到任何盘。补报失败时这条
            // 留在队列,墓碑还在,补传仍被跳过(无害),下次补报成功后的 push 再传上去
            _ = await uploadLocalCharts()
        }
    }

    /// 在飞的补报(pull / push / reportReplacement 可能并发进入)。同一时刻只跑一个
    /// `drainOutbox`:两个 drain 并发会各自读到同一条待报项、都上报成功后各移除一次,
    /// **第二条没发就被移除**(旧盘永远留在云端)。后到的不跳过而是**等它跑完**——drain
    /// 每轮重读队列,后到者入队的替换会被它一并报上去;跳过的话 `reportReplacement` 会在
    /// 自己那条还没报出去时就当补报完了(它据此决定要不要补传「改回原盘」的新盘)。
    /// 清标记放在 drain 自己的收尾里(与「读到队列为空」同一个同步段),后到者不会等到
    /// 一个已经跑完、却没带上它那条的 drain。
    private var inFlightFlush: Task<Void, Never>?

    /// 补报待上报的替换(只报属于当前账号的项,保持它们在队列里的原顺序;
    /// 遇失败停下,余下的保持原序等下次)。
    /// 顺序是必须的:先 X→Y 后 Y→Z 才折得出 X→Z;倒序补报会让服务端把
    /// Y→Z 当「改回来」删掉。返回 = 队列已清空(或只剩别的账号的项),
    /// 或在某一条上失败停下。
    func flushPending() async {
        if let running = inFlightFlush {
            AppLogger.app.info("sync.replace.flush.wait reason=already_flushing")
            await running.value
            return
        }
        let task = Task { @MainActor [weak self] in
            guard let self else { return }
            await self.drainOutbox()
        }
        inFlightFlush = task
        await task.value
    }

    private func drainOutbox() async {
        defer { inFlightFlush = nil }
        while true {
            // 未登录不补报(现有行为;账号也无法确定,连 nil 项都不报)
            guard auth.isLoggedIn else { return }
            // 每轮重读:队列可能在上一次上报期间被追加。只挑属于当前账号的项
            // (accountId == 当前账号),以及未登录时入队的 nil 项——它们报给
            // 「下一个登录的账号」,即当前这个。其他账号的项保持原位
            let item: ChartReplacementOutbox.Pending
            do {
                guard let next = try nextReportablePending() else { return }
                item = next
            } catch {
                AppLogger.persistence.error(
                    "sync.replace.outbox_read_failed error=\(String(describing: error), privacy: .public)"
                )
                return
            }
            do {
                _ = try await apiClient.syncReplace(
                    request: SyncReplaceRequest(oldHash: item.oldHash, newHash: item.newHash))
            } catch {
                AppLogger.app.error(
                    "sync.replace.failed oldHash=\(item.oldHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public) — 留在待上报队列,下次 pull / push 前补报"
                )
                return
            }
            // 上报已成功;按值移除(TASK-40.2:队列里混着其他账号的项,不能按位
            // 删队首)。移除失败(存储故障)时这一条留在队列,下次重发——
            // 服务端对同一请求幂等
            do {
                try outbox.remove(item)
            } catch ChartReplacementOutboxError.itemNotFound(let missed) {
                // 上报飞行期间队列被并发 clear()(重置命盘)/ removeAll(accountId:)
                // (删号)有意清掉:那条已上报成功、项已被有意丢弃,不再补
                AppLogger.app.info(
                    "sync.replace.outbox_remove_skipped reason=cleared_concurrently oldHash=\(missed.oldHash.prefix(8), privacy: .public)"
                )
                return
            } catch {
                AppLogger.persistence.error(
                    "sync.replace.outbox_remove_failed oldHash=\(item.oldHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public) — 服务端已记下这一条,本机队列未清,下次重发"
                )
                return
            }
            AppLogger.app.info(
                "sync.replace.ok oldHash=\(item.oldHash.prefix(8), privacy: .public) newHash=\(item.newHash.prefix(8), privacy: .public)"
            )
        }
    }

    /// 队列里下一条该由当前账号补报的项:accountId == 当前账号,或未登录时入队的 nil 项
    /// (报给「下一个登录的账号」,即当前这个)。其他账号的项不算。`drainOutbox` 挑项与
    /// `pull` 判断「要不要先上传」共用这一份口径(TASK-40.2 / TASK-40 review)。
    private func nextReportablePending() throws -> ChartReplacementOutbox.Pending? {
        let account = currentAccountId()
        return try outbox.pending().first(where: {
            $0.accountId == nil || $0.accountId == account
        })
    }

    /// pull 带回来的替换记录在**合并新盘之后**处理:当前用户关联着 oldHash 且新盘快照
    /// 在本机 → 本机做同样的替换(不再上报);新盘不在本机 → 跳过,记日志,下次 pull
    /// 再处理(新盘会在某次 pull 的 charts 里到本机)。
    func applyRemoteReplacements(_ replacements: [ChartReplacementData]) -> Int {
        var applied = 0
        for item in replacements {
            let oldHash = item.oldHash
            let currentUserId = UserIdentity.currentUserId
            let linkDesc = FetchDescriptor<UserSnapshotLink>(
                predicate: #Predicate {
                    $0.snapshotHash == oldHash && $0.userId == currentUserId
                }
            )
            let links: [UserSnapshotLink]
            do {
                links = try modelContext.fetch(linkDesc)
            } catch {
                AppLogger.persistence.error(
                    "sync.replace.apply_failed reason=link_fetch_failed oldHash=\(oldHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
                continue
            }
            guard let link = links.first else { continue }  // 本机没关联旧盘:无事可做
            let newHash = item.newHash
            let snapDesc = FetchDescriptor<ChartSnapshot>(
                predicate: #Predicate { $0.contentHash == newHash })
            let newChartExists: Bool
            do {
                newChartExists = !(try modelContext.fetch(snapDesc)).isEmpty
            } catch {
                AppLogger.persistence.error(
                    "sync.replace.apply_failed reason=snapshot_fetch_failed newHash=\(newHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
                continue
            }
            guard newChartExists else {
                AppLogger.app.info(
                    "sync.replace.apply_skipped reason=new_chart_not_local oldHash=\(oldHash.prefix(8), privacy: .public) newHash=\(newHash.prefix(8), privacy: .public)"
                )
                continue
            }
            do {
                _ = try chartReplacement.replaceLocally(
                    oldHash: oldHash, newHash: newHash, alias: link.alias)
                applied += 1
                // 与「修改出生信息」同款通知:三个页面各自持有旧盘的内存状态(已加载的
                // 解读、旧对子的合盘快照),不通知的话它们停在旧盘上——旧盘的合盘快照
                // 刚被删、购买已在新盘,接着在旧状态上点付费章节只会撞 403 / 409
                ChartReplacementNotifier.postReplaced(oldHash: oldHash, newHash: newHash)
            } catch {
                AppLogger.persistence.error(
                    "sync.replace.apply_failed oldHash=\(oldHash.prefix(8), privacy: .public) newHash=\(newHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
            }
        }
        return applied
    }

    // MARK: - pull

    /// 拉云端所有命盘 → 合并到本地(本地缺失的 insert,本地已有的不覆盖)。
    ///
    /// 有属于当前账号的待补报替换时,拉取前**先上传、后补报**(与 `push` 同一个
    /// `uploadThenFlushPending`;TASK-40 review,2026-12-23):旧顺序「先补报再拉取」在
    /// 新盘没传上去时(改出生信息那次上传失败,替换留在队列)让服务端把旧盘下云——
    /// 云端新旧两张盘都没有,而 App 启动只 pull 不 push,要等下次改名 / 换盘 / 重新登录
    /// 才补上,期间新设备登录拉不到这张盘。本机的盘没有全部传上去时**连拉取一起跳过**
    /// (state 保持上传失败):首次上传失败时旧盘还在云端,拉取会经 `mergeToLocal`
    /// 把它重新塞回本机。没有待补报项时与原来一样直接拉取,不多一次上传。
    func pull() async {
        guard auth.isLoggedIn else {
            AppLogger.app.info("sync.pull.skip reason=not_logged_in")
            return
        }
        state = .pulling
        AppLogger.app.info("sync.pull.start")

        do {
            // Slice 6:pull 前先 backfill 老 link.userId(从 userLocalId 升级到 currentUserId)
            // 确保后续 collectLocalCharts 按 currentUserId 过滤能命中老命盘——
            // 下面的预先上传同样依赖它,必须在它之后
            backfillLocalLinks()
            if hasReportablePendingBeforePull() {
                guard await uploadThenFlushPending() else {
                    AppLogger.app.info("sync.pull.skip reason=upload_failed_before_flush")
                    return
                }
                state = .pulling
            }
            let resp = try await apiClient.syncPull()
            let pulledCount = resp.charts.count
            let insertedCount = await mergeToLocal(resp.charts)
            // 替换记录在合并新盘之后处理(新盘可能正是这一批拉下来的)
            let appliedReplacements = applyRemoteReplacements(resp.replacements)
            state = .ok(lastAction: "pulled \(pulledCount) (inserted \(insertedCount))")
            AppLogger.app.info(
                "sync.pull.ok pulled=\(pulledCount, privacy: .public) inserted=\(insertedCount, privacy: .public) replacements=\(resp.replacements.count) applied=\(appliedReplacements)"
            )
        } catch {
            AppLogger.app.error(
                "sync.pull.failed error=\(String(describing: error), privacy: .public)"
            )
            state = .failed(String(localized: "同步拉取失败，请稍后重试"))
        }
    }

    /// pull 前的预检:队列里有没有该由当前账号补报的项。读队列失败时记 error 并按「没有」
    /// 处理——补报读的是同一份队列,同样读不到、什么都发不出去,服务端不会因此把旧盘
    /// 下云,照常拉取即可;若按拉取失败处理,队列存储一坏 pull 就永远失败。
    private func hasReportablePendingBeforePull() -> Bool {
        do {
            return try nextReportablePending() != nil
        } catch {
            AppLogger.persistence.error(
                "sync.pull.outbox_read_failed error=\(String(describing: error), privacy: .public) — 补报同样读不到队列,照常拉取"
            )
            return false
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

    /// 上传本地所有命盘到云端(全量 UPSERT),**先上传、后补报**(TASK-40.3)。
    ///
    /// 顺序理由:旧顺序(先补报再上传)在「补报成功、上传失败」时,服务端已把旧盘
    /// 下云而新盘没传上去——云端短暂新旧两张盘都没有,期间新设备登录拉不到这张盘。
    /// 新顺序:①上传失败直接返回、不补报(云端至少保有现有盘,旧盘也不会在
    /// 新盘缺位时被单独下云);②上传成功才补报;③被服务端 `skipped_replaced` 跳过
    /// 的盘可能是刚改回的原盘(它的墓碑要等 ② 的替换记录上报后才清除),补报后
    /// 再上传一次——与 `reportReplacement` 处理「改回原盘」的方式一致(TASK-40 口径 6)。
    /// 注意:③ 的补传失败会把 state 覆写成 .failed(尽管 ①② 都成功了)——诚实信号,
    /// 重试即愈,与 `reportReplacement` 的行为一致。
    func push() async {
        guard auth.isLoggedIn else {
            AppLogger.app.info("sync.push.skip reason=not_logged_in")
            return
        }
        await uploadThenFlushPending()
    }

    /// `push` 的「①上传 → ②补报 → ③补传被跳过的盘」,`pull` 在有待补报项时拉取前也走
    /// 这里(TASK-40 review)。返回 = 本机的盘是否都已上云:① 失败 → false(没有补报,
    /// 本机已替换的旧盘仍留在待上报队列,下次上传成功后报);③ 补传失败 → false
    /// (② 已做,state 为 .failed);否则 true。② 的补报失败不影响返回值——上传已成功,
    /// 补报失败只是旧盘晚一点下云,队列保留等下次。
    @discardableResult
    private func uploadThenFlushPending() async -> Bool {
        guard let skipped = await uploadLocalCharts() else { return false }
        await flushPending()
        if !skipped.isEmpty {
            return await uploadLocalCharts() != nil
        }
        return true
    }

    /// 只做上传,不补报(`push` 的后半段;`reportReplacement` 在「刚入队的替换要等
    /// 新盘上云之后才报」时直接调这里)。失败不 throw(记日志 + state.failed,与 push
    /// 一致),以返回值告知成败与被服务端跳过的盘:失败 / 未登录 → nil;成功 → 服务端
    /// `skipped_replaced` 里的 contentHash(该用户已被替换、这次没写入的盘)。
    @discardableResult
    private func uploadLocalCharts() async -> [String]? {
        guard auth.isLoggedIn else {
            AppLogger.app.info("sync.push.skip reason=not_logged_in")
            return nil
        }
        state = .pushing
        AppLogger.app.info("sync.push.start")

        do {
            let charts = collectLocalCharts()
            AppLogger.app.info(
                "sync.push.collect count=\(charts.count, privacy: .public)"
            )
            let resp = try await apiClient.syncPush(request: SyncPushRequest(charts: charts))
            if !resp.skippedReplaced.isEmpty {
                // 老设备把已被新盘替换的旧盘推回来:服务端跳过了(旧盘已下云),只记日志
                AppLogger.app.info(
                    "sync.push.skipped_replaced count=\(resp.skippedReplaced.count, privacy: .public)"
                )
            }
            state = .ok(lastAction: "pushed \(resp.upsertedCount) (total \(resp.totalCount))")
            AppLogger.app.info(
                "sync.push.ok upserted=\(resp.upsertedCount, privacy: .public) total=\(resp.totalCount, privacy: .public)"
            )
            return resp.skippedReplaced
        } catch {
            AppLogger.app.error(
                "sync.push.failed error=\(String(describing: error), privacy: .public)"
            )
            state = .failed(String(localized: "同步上传失败，请稍后重试"))
            return nil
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

// MARK: - 协议隔离(TASK-32.7)

extension SyncManager: ChartReplacementReporting {}

/// 同步 / 替换上报的登录判据:SyncManager 只关心「是否已登录」。AccountManager 实现;
/// 测试用替身(真 AccountManager 的登录态来自 Keychain,单测里构造不出来)。
protocol SyncAuthentication: AnyObject {
    var isLoggedIn: Bool { get }
}

extension AccountManager: SyncAuthentication {}
