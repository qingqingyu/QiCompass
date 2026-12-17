import Foundation

/// 待上报的「旧盘 → 新盘」替换(TASK-32.7)。
///
/// 本机替换做完后要告诉服务端(`/api/sync/replace`,让旧盘下云)。网络失败 / 未登录时
/// 不丢:记进 UserDefaults,下次 pull / push 之前先补报(SyncManager.flushPending)。
/// 读取时数据损坏、编码失败都显式抛错,不当成「没有待上报」——丢了旧盘就永远留在
/// 云端。(`UserDefaults.set` 本身不报错,落盘失败无从探测,不在承诺之内。)
struct ChartReplacementOutbox: Equatable {
    struct Pending: Codable, Equatable {
        let oldHash: String
        let newHash: String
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

    /// 追加一条(同一对已在队列里则不重复)。
    func enqueue(oldHash: String, newHash: String) throws {
        var items = try pending()
        let item = Pending(oldHash: oldHash, newHash: newHash)
        guard !items.contains(item) else { return }
        items.append(item)
        try save(items)
    }

    /// 移除队首(补报成功后调用;只认队首——顺序上报,链条才折得对)。
    func removeFirst() throws {
        var items = try pending()
        guard !items.isEmpty else { return }
        items.removeFirst()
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

    var errorDescription: String? {
        switch self {
        case .corrupted(let error):
            return "待上报的命盘替换记录损坏,无法读取(\(error.localizedDescription))"
        case .writeFailed(let error):
            return "待上报的命盘替换记录写入失败(\(error.localizedDescription))"
        }
    }
}
