import Foundation

// MARK: - Request

/// POST /api/entitlement/redeem 请求。对齐 backend/app/models/entitlement.py:EntitlementRedeemRequest
///
/// iOS StoreKit2 完成购买 → 拿到 transactionId → 调此接口写后端 entitlement 表。
struct EntitlementRedeemRequest: Codable, Sendable {
    let transactionId: String
    let productId: String
    let contentHash: String
    let module: String  // 基础名(bazi_deep / compatibility),不含 _free/_paid
    let userLocalId: String

    enum CodingKeys: String, CodingKey {
        case transactionId = "transaction_id"
        case productId = "product_id"
        case contentHash = "content_hash"
        case module
        case userLocalId = "user_local_id"
    }
}

// MARK: - Response

/// POST /api/entitlement/redeem 响应。对齐 backend EntitlementRedeemResponse
///
/// 后端 `entitled: Literal[True]`(永远 True,失败走错误响应),iOS 解为 Bool 兼容。
struct EntitlementRedeemResponse: Codable, Sendable {
    let entitled: Bool
    let transactionId: String
    let purchasedAt: Date
    let originalPurchaseDate: Date

    enum CodingKeys: String, CodingKey {
        case entitled
        case transactionId = "transaction_id"
        case purchasedAt = "purchased_at"
        case originalPurchaseDate = "original_purchase_date"
    }
}

// MARK: - Apple SKU 常量

/// Apple 商品 SKU(对齐 MONETIZATION.md §商品 SKU 列表)。
/// 客户端用这个跟 iOS StoreKit2 Product.products() 拿到的 product.id 对齐。
/// 常量在生成区:由 `tools/gen_swift_contracts.py` 从 backend PRODUCT_MODULE_MAP 写回
/// (加 SKU 改后端,再跑脚本;`tools/check.py` 的 swift-contracts 项校验无 diff)。
enum AppleProductID {
    // BEGIN GENERATED (tools/gen_swift_contracts.py): AppleProductID
    /// 深度解析单次解锁(M3 启用)
    static let deepAnalysisSingle = "com.qicompass.deep_analysis.single"
    /// 合盘单次解锁(M4 启用)
    static let compatibilitySingle = "com.qicompass.compatibility.single"
    // END GENERATED
}

/// Entitlement 表的 module 字段值(基础名,不含 _free/_paid)。
enum EntitlementModule {
    // BEGIN GENERATED (tools/gen_swift_contracts.py): EntitlementModule
    static let baziDeep = "bazi_deep"
    static let compatibility = "compatibility"
    // END GENERATED
}

// MARK: - List(Slice 1 新增,登录后批量同步用)

/// GET /api/entitlement/list 单条记录。
/// 对齐 backend/app/models/entitlement.py:EntitlementListItem
struct EntitlementListItemDTO: Codable, Sendable {
    let transactionId: String
    let productId: String
    let contentHash: String
    let module: String
    let userLocalId: String
    let userId: String?  // 老数据可能 nil;新数据必有值
    let purchasedAt: Date
    let originalPurchaseDate: Date
    let isActive: Bool
    let refundedAt: Date?
    let revokedAt: Date?

    enum CodingKeys: String, CodingKey {
        case transactionId = "transaction_id"
        case productId = "product_id"
        case contentHash = "content_hash"
        case module
        case userLocalId = "user_local_id"
        case userId = "user_id"
        case purchasedAt = "purchased_at"
        case originalPurchaseDate = "original_purchase_date"
        case isActive = "is_active"
        case refundedAt = "refunded_at"
        case revokedAt = "revoked_at"
    }
}

/// GET /api/entitlement/list 响应。
struct EntitlementListResponse: Codable, Sendable {
    let entitlements: [EntitlementListItemDTO]
}

// MARK: - Rebind(TASK-32.8;后端 TASK-32.4 `POST /api/entitlement/rebind`)

/// 改绑的一项:一笔购买 + 它要转到的新盘(按新出生信息)。
/// 对齐 backend/app/models/entitlement.py:RebindItem。目标盘的 hash 由服务端按 birth
/// 重算(客户端不给 hash——hash 即绑定);`birth` 必须带 utc_offset_seconds 且时辰已知。
struct EntitlementRebindItem: Codable, Sendable, Equatable {
    let transactionId: String
    let module: String  // 基础名(bazi_deep / compatibility)
    /// 深度解析 = 新盘;合盘 = A 盘(用户自己)的新出生信息。
    let birth: BaziCalculateRequest
    /// 合盘必填:对方(B 盘)的出生信息;深度解析必须为 nil。
    let birthB: BaziCalculateRequest?
    /// 合盘必填:合盘语境;深度解析必须为 nil。
    let compatContext: String?

    enum CodingKeys: String, CodingKey {
        case transactionId = "transaction_id"
        case module
        case birth
        case birthB = "birth_b"
        case compatContext = "compat_context"
    }

    /// nil 字段不编码(后端按「深度解析必须为空」校验,不传 `"birth_b": null`)。
    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(transactionId, forKey: .transactionId)
        try container.encode(module, forKey: .module)
        try container.encode(birth, forKey: .birth)
        try container.encodeIfPresent(birthB, forKey: .birthB)
        try container.encodeIfPresent(compatContext, forKey: .compatContext)
    }
}

/// POST /api/entitlement/rebind 请求。`dryRun=true` 只返回每项状态、不写库。
struct EntitlementRebindRequest: Codable, Sendable, Equatable {
    /// 本机安装 ID(与 redeem 同口径:匿名请求的本人核对维度)。
    let userLocalId: String
    let dryRun: Bool
    let items: [EntitlementRebindItem]

    enum CodingKeys: String, CodingKey {
        case userLocalId = "user_local_id"
        case dryRun = "dry_run"
        case items
    }
}

/// 改绑结果里一项的状态(后端 `RebindStatus`)。
enum RebindStatus: String, Codable, Sendable {
    /// 首次转移,可以转。
    case movable
    /// 已改绑、尚未改回,目标 = 最初绑定的盘(改回一次)。
    case revertible
    /// 已改绑、目标不是上面两种:不能再转(新盘需要重新购买)。
    case alreadyRebound = "already_rebound"
    /// 已改绑且权益行当前就绑在本次目标上(重试,幂等成功)。
    case rebound
    /// 交易不存在 / 不属于请求方 / 已退款或吊销 / module 不符。
    case notAvailable = "not_available"
    /// 没有改绑记录,目标等于当前绑定。
    case sameChart = "same_chart"
    /// 请求方在目标盘、同一 module 上已有别的有效权益(不需要转)。
    case targetEntitled = "target_entitled"

    /// dry_run=false 时服务端允许提交的状态;其余任何一项出现,整批不写、409。
    var isCommittable: Bool {
        switch self {
        case .movable, .revertible, .rebound: return true
        case .alreadyRebound, .notAvailable, .sameChart, .targetEntitled: return false
        }
    }
}

/// 改绑结果里的一项(对齐 backend RebindItemResult;`rebound_at` / `reverted_at` 客户端不消费)。
struct EntitlementRebindItemResult: Decodable, Sendable, Equatable {
    let transactionId: String
    let module: String
    let status: RebindStatus
    /// 本次目标盘的 hash(服务端算出)——提交成功后本机权益记录的 `contentHash` 改成它。
    let toHash: String

    enum CodingKeys: String, CodingKey {
        case transactionId = "transaction_id"
        case module
        case status
        case toHash = "to_hash"
    }
}

/// POST /api/entitlement/rebind 响应。
struct EntitlementRebindResponse: Decodable, Sendable, Equatable {
    let dryRun: Bool
    let items: [EntitlementRebindItemResult]

    enum CodingKeys: String, CodingKey {
        case dryRun = "dry_run"
        case items
    }
}
