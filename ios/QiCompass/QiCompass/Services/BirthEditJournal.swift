import Foundation

/// 「修改出生信息」的待完成记录(TASK-32.8)。
///
/// 改绑请求发出之后、本机替换完成之前 App 被杀,本机权益记录会与服务端不一致(服务端已把
/// 购买转到新盘,本机还绑在旧盘上 → 旧盘的解读被删、新盘显示未购买)。处理办法:发请求
/// **之前**把这次修改落进 UserDefaults,本机替换完成后删除;启动时发现有待完成的修改,
/// 就重新排盘、以同一目标重放改绑(服务端对同一目标幂等),然后完成替换。
struct PendingBirthEdit: Codable, Equatable {
    /// 旧盘 hash(被替换的那张)。
    let oldHash: String
    /// 新盘 hash(提交改绑时的目标;重放时校验重排结果仍是它)。
    let newHash: String
    /// 新盘的排盘请求,**带**服务端回的 UTC 偏移(重放时 hash 不随 tzdata 修订而变)。
    let newRequest: BaziCalculateRequest
    /// 已经重放失败的次数(每次启动 +1;超过 `BirthEditJournal.maxAttempts` 放弃)。
    var attempts: Int = 0
    /// 用户在提交请求失败后点了取消、当时又核实不了服务端写没写:下次启动预检后按取消收尾
    /// (服务端没写 → 清记录、丢新盘),只有服务端其实已经写了才补完本机。
    var userCancelled: Bool = false
    /// 这次更正的是「正在看的别人的盘」(TASK-49.4):重放收尾按别人走——不建 link、不动合盘
    /// 名单、不发 `primaryChartReplaced`、不上报云端。**必须是可选类型**:自动合成的解码不认
    /// 默认值,写成 `Bool = false` 会让不带这个字段的老记录解不开。
    var isViewedOther: Bool? = nil
}

/// 待完成记录的读写(UserDefaults;key `com.qicompass.pendingBirthEdit`)。
enum BirthEditJournal {
    static let defaultsKey = "com.qicompass.pendingBirthEdit"
    /// 重放失败的上限:超过后清记录并记 error(每次启动都排盘 + 改绑一轮,不能无限重试)。
    static let maxAttempts = 5

    enum JournalError: Error, LocalizedError {
        case corrupted(String)

        var errorDescription: String? {
            switch self {
            case .corrupted(let raw):
                return "待完成的修改记录损坏,无法重放: \(raw.prefix(120))"
            }
        }
    }

    /// 读待完成记录;没有 → nil。数据损坏 → throw(不当作「没有」:那会把一次没做完的
    /// 修改永远悬着,本机权益与服务端对不上却无线索)。
    static func load(from defaults: UserDefaults = .standard) throws -> PendingBirthEdit? {
        guard let data = defaults.data(forKey: defaultsKey) else { return nil }
        do {
            return try JSONDecoder().decode(PendingBirthEdit.self, from: data)
        } catch {
            throw JournalError.corrupted(String(describing: data.prefix(64)))
        }
    }

    /// 写入(编码失败 throw——请求结构是纯值类型,走到这里说明类型被改坏了)。
    static func save(_ edit: PendingBirthEdit, to defaults: UserDefaults = .standard) throws {
        let data = try JSONEncoder().encode(edit)
        defaults.set(data, forKey: defaultsKey)
    }

    static func clear(_ defaults: UserDefaults = .standard) {
        defaults.removeObject(forKey: defaultsKey)
    }
}
