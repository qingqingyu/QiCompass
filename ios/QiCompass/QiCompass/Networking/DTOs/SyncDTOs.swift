import Foundation

/// 跨设备同步的命盘数据(PR3.2,对齐后端 backend/app/models/sync.py ChartSyncData)。
///
/// 合并 ChartSnapshot + UserSnapshotLink 字段(同步一次往返,避免 join)。
/// Data 字段序列化:
/// - calcRuleSnapshot(Data)→ Base64 字符串
/// - payload(Data,本身是 JSON)→ UTF-8 字符串
/// - birthSolarTime / createdAt(Date)→ ISO 8601 字符串
struct ChartSyncData: Codable, Sendable, Equatable {
    let contentHash: String
    let alias: String
    let schemaVersion: Int
    let birthSolarTime: String       // ISO 8601
    let gender: String
    let cityLongitude: Double
    /// 出生地 IANA 时区(S03;老数据 nil → 后端可空)
    var cityTimezone: String? = nil
    let ziHourRule: String
    let calcRuleSnapshotBase64: String
    let payloadJson: String
    let createdAt: String            // ISO 8601

    enum CodingKeys: String, CodingKey {
        case contentHash = "content_hash"
        case alias
        case schemaVersion = "schema_version"
        case birthSolarTime = "birth_solar_time"
        case gender
        case cityLongitude = "city_longitude"
        case cityTimezone = "city_timezone"
        case ziHourRule = "zi_hour_rule"
        case calcRuleSnapshotBase64 = "calc_rule_snapshot_base64"
        case payloadJson = "payload_json"
        case createdAt = "created_at"
    }
}

/// 一条替换记录:某张旧盘已被新盘替换(TASK-32.5 / 32.7;对齐后端 ChartReplacementData)。
struct ChartReplacementData: Codable, Sendable, Equatable {
    let oldHash: String
    let newHash: String
    let replacedAt: String          // ISO 8601,服务端写入时间

    enum CodingKeys: String, CodingKey {
        case oldHash = "old_hash"
        case newHash = "new_hash"
        case replacedAt = "replaced_at"
    }
}

/// POST /api/sync/pull 响应(PR3.2)。
struct SyncPullResponse: Codable, Sendable {
    let userId: String
    let charts: [ChartSyncData]
    /// 该用户的替换记录(旧盘 → 新盘;TASK-32.7)。在合并新盘**之后**处理:当前用户
    /// 关联着 oldHash 且新盘快照在本机 → 本机做同样的替换;新盘不在本机 → 跳过,下次
    /// pull 再处理。老服务端不返回该字段 → 空(decodeIfPresent)。
    let replacements: [ChartReplacementData]

    enum CodingKeys: String, CodingKey {
        case userId = "user_id"
        case charts
        case replacements
    }

    init(userId: String, charts: [ChartSyncData],
         replacements: [ChartReplacementData] = []) {
        self.userId = userId
        self.charts = charts
        self.replacements = replacements
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        userId = try c.decode(String.self, forKey: .userId)
        charts = try c.decode([ChartSyncData].self, forKey: .charts)
        replacements = try c.decodeIfPresent([ChartReplacementData].self, forKey: .replacements) ?? []
    }
}

/// POST /api/sync/push 请求(PR3.2)。
struct SyncPushRequest: Codable, Sendable {
    let charts: [ChartSyncData]
}

/// POST /api/sync/push 响应(PR3.2)。
struct SyncPushResponse: Codable, Sendable {
    let userId: String
    let upsertedCount: Int
    let totalCount: Int
    /// 本次因「已被新盘替换」而跳过、没有写入的 contentHash(TASK-32.7;老设备把旧盘
    /// 推回来时出现)。只记日志。老服务端不返回 → 空。
    let skippedReplaced: [String]

    enum CodingKeys: String, CodingKey {
        case userId = "user_id"
        case upsertedCount = "upserted_count"
        case totalCount = "total_count"
        case skippedReplaced = "skipped_replaced"
    }

    init(userId: String, upsertedCount: Int, totalCount: Int,
         skippedReplaced: [String] = []) {
        self.userId = userId
        self.upsertedCount = upsertedCount
        self.totalCount = totalCount
        self.skippedReplaced = skippedReplaced
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        userId = try c.decode(String.self, forKey: .userId)
        upsertedCount = try c.decode(Int.self, forKey: .upsertedCount)
        totalCount = try c.decode(Int.self, forKey: .totalCount)
        skippedReplaced = try c.decodeIfPresent([String].self, forKey: .skippedReplaced) ?? []
    }
}

/// POST /api/sync/replace 请求(TASK-32.5 / 32.7):旧盘被新盘替换。两个 hash 都是 64 位
/// 小写十六进制且不相同(后端校验;客户端只回传服务端给过的 contentHash)。
struct SyncReplaceRequest: Codable, Sendable, Equatable {
    let oldHash: String
    let newHash: String

    enum CodingKeys: String, CodingKey {
        case oldHash = "old_hash"
        case newHash = "new_hash"
    }
}

/// POST /api/sync/replace 响应。
struct SyncReplaceResponse: Codable, Sendable {
    let userId: String
    let oldHash: String
    let newHash: String
    let replacedAt: String          // ISO 8601,服务端写入时间

    enum CodingKeys: String, CodingKey {
        case userId = "user_id"
        case oldHash = "old_hash"
        case newHash = "new_hash"
        case replacedAt = "replaced_at"
    }
}

// MARK: - ISO 8601 日期编解码 helper(对齐后端 Python datetime.isoformat)

/// iOS 端 ISO 8601 编解码统一入口(对齐后端 backend datetime.isoformat())。
/// Python isoformat() 含时区偏移(+00:00),iOS ISO8601DateFormatter 默认 [.withInternetDateTime]
/// 解析 RFC 3339(2026-08-09T12:00:00Z)和带偏移的 ISO 8601(2026-08-09T12:00:00+00:00)。
enum SyncDateFormatter {
    /// 解析 ISO 8601 字符串 → Date(支持 Z 后缀和 +HH:MM 偏移)。
    static func parse(_ iso: String) -> Date? {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withDashSeparatorInDate,
                                   .withColonSeparatorInTime, .withTimeZone]
        return formatter.date(from: iso)
    }

    /// Date → ISO 8601 字符串(RFC 3339 格式,带 Z 后缀)。
    static func format(_ date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withDashSeparatorInDate,
                                   .withColonSeparatorInTime, .withTimeZone]
        return formatter.string(from: date)
    }
}
