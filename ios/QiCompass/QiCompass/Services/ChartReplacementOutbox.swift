import Foundation

/// 待上报的「旧盘 → 新盘」替换(TASK-32.7)。
///
/// 本机替换做完后要告诉服务端(`/api/sync/replace`,让旧盘下云)。网络失败 / 未登录时
/// 不丢:记进 UserDefaults,下次上传成功之后补报——push 与 pull 都先上传本机的盘、
/// 上传成功才补报(SyncManager.flushPending;顺序见 SyncManager.push 文档 TASK-40.3,
/// pull 见 SyncManager.pull 文档 TASK-40 review)。
/// 读取时数据损坏、编码失败都显式抛错,不当成「没有待上报」——丢了旧盘就永远留在
/// 云端。(`UserDefaults.set` 本身不报错,落盘失败无从探测,不在承诺之内。)
struct ChartReplacementOutbox: Equatable {
    struct Pending: Codable, Equatable {
        let oldHash: String
        let newHash: String
        /// 入队时已登录的账号(`UserIdentity.currentUserId`;nil = 未登录时入队,
        /// 报给下一个登录的账号)。TASK-40.2 账号隔离:补报只报给同一账号,
        /// 不再把 A 账号的替换写进 B 账号的云端。旧数据(无此字段)解码为 nil。
        let accountId: String?

        init(oldHash: String, newHash: String, accountId: String? = nil) {
            self.oldHash = oldHash
            self.newHash = newHash
            self.accountId = accountId
        }
    }

    static let defaultsKey = "sync.pendingChartReplacements"

    private let defaults: UserDefaults

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    /// 当前列表(先入先出;数据损坏 → 显式抛错,不当成「没有待上报」)。
    /// 用 `object(forKey:)` 而不是 `data(forKey:)`:后者对非 Data 的值(被写坏的
    /// 字符串 / 数组)直接返 nil,会被当成「队列是空的」——旧盘就这样永远留在云端。
    func pending() throws -> [Pending] {
        guard let stored = defaults.object(forKey: Self.defaultsKey) else { return [] }
        guard let data = stored as? Data else {
            throw ChartReplacementOutboxError.corrupted(
                NSError(
                    domain: String(describing: ChartReplacementOutbox.self),
                    code: 1,
                    userInfo: [NSLocalizedDescriptionKey: "待上报队列不是 Data(实际类型 \(type(of: stored)))"]
                ))
        }
        do {
            return try JSONDecoder().decode([Pending].self, from: data)
        } catch {
            throw ChartReplacementOutboxError.corrupted(error)
        }
    }

    /// 追加一条(同一对已在队列里则不重复;去重按 oldHash + newHash + accountId
    /// 三个字段——同设备换账号后,同一对替换在两个账号下各算一条)。
    func enqueue(oldHash: String, newHash: String, accountId: String? = nil) throws {
        var items = try pending()
        let item = Pending(oldHash: oldHash, newHash: newHash, accountId: accountId)
        guard !items.contains(item) else { return }
        items.append(item)
        try save(items)
    }

    /// 移除第一个相等的元素(补报成功后按值调用;队列里混着其他账号的项,
    /// 不能再按位删队首——TASK-40.2)。找不到相等的元素抛 `itemNotFound`
    /// (要删的这条上报已成功,漏删会导致重复上报;服务端幂等,但队列永不清空)。
    /// 除编程错误外,上报飞行期间队列被并发 `clear()` / `removeAll(accountId:)`
    /// 有意清掉也会走到这里——属正常竞态,调用方按 `itemNotFound` 识别并以
    /// info 级记日志返回。
    func remove(_ item: Pending) throws {
        var items = try pending()
        guard let index = items.firstIndex(of: item) else {
            throw ChartReplacementOutboxError.itemNotFound(item)
        }
        items.remove(at: index)
        try save(items)
    }

    /// 删号后清掉该账号的项,`accountId == nil` 的项保留(未登录时入队的替换
    /// 与账号无关,报给下一个登录的账号——TASK-40.2)。
    func removeAll(accountId: String) throws {
        var items = try pending()
        items.removeAll { $0.accountId == accountId }
        try save(items)
    }

    /// 整队清空(「重置命盘」:命盘域数据全删,待上报的替换是命盘域状态——留着的话
    /// 下次 pull / push 会把一条对应用户已抹掉的换盘报上去,云端旧盘下云)。
    /// 不读队列:数据损坏也照常清掉,不让一条坏数据挡住重置。
    func clear() {
        defaults.removeObject(forKey: Self.defaultsKey)
    }

    private func save(_ items: [Pending]) throws {
        do {
            let data = try JSONEncoder().encode(items)
            defaults.set(data, forKey: Self.defaultsKey)
        } catch {
            throw ChartReplacementOutboxError.writeFailed(error)
        }
    }
}

enum ChartReplacementOutboxError: Error, LocalizedError {
    case corrupted(Error)
    case writeFailed(Error)
    /// 要移除的替换记录不在队列里。除编程错误外,上报飞行期间队列被并发
    /// `clear()` / `removeAll(accountId:)` 有意清掉也会走到这里(正常竞态)
    case itemNotFound(ChartReplacementOutbox.Pending)

    var errorDescription: String? {
        switch self {
        case .corrupted(let error):
            return "待上报的命盘替换记录损坏,无法读取(\(error.localizedDescription))"
        case .writeFailed(let error):
            return "待上报的命盘替换记录写入失败(\(error.localizedDescription))"
        case .itemNotFound(let item):
            return "待上报队列里找不到要移除的替换记录(\(item.oldHash.prefix(8)) → \(item.newHash.prefix(8)))"
        }
    }
}
