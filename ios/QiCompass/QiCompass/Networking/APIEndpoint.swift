import Foundation

/// API 端点路由。
///
/// 后端已实现:`/api/health`、`/api/bazi/calculate`、`/api/bazi/compatibility`、
/// `/api/bazi/daily-fortune`、`/api/interpret`、`/api/entitlement/redeem`(M2b)、
/// `/api/entitlement/list`(Slice 1 新增,登录后批量同步用)、
/// `/api/auth/sign-in`(PR2.5)、
/// `/api/bazi/daily-ask` + `/api/ask/balance` + `/api/ask/redeem`(S4c 问事窗)、
/// `/api/webhooks/appstore`(M2c,Apple 调,iOS 不调)
///
/// 历史:每日运势插画端点(`/daily-fortune/image*`)随 2026-09-01「单张固定图」
/// 拍板从客户端移除(后端端点保留休眠);恢复动态生图时连 APIClient 一起还原。
enum APIEndpoint: Sendable {
    case health
    case baziCalculate
    case compatibility
    case dailyFortune
    case interpret
    case interpretTranslate  // D10(S7):已生成解读的跨语言翻译
    case entitlementRedeem  // M3a 新增
    case entitlementList    // Slice 1 新增(登录后批量同步 entitlement)
    case entitlementRebind  // TASK-32.8:修改出生信息后把购买改绑到新盘
    case authSignIn          // PR2.5 新增(Apple identity_token → 自家 JWT)
    case syncPull            // PR3.2 新增(拉云端命盘)
    case syncPush            // PR3.2 新增(上传本地命盘)
    case syncReplace          // TASK-32.7:旧盘被新盘替换(服务端记替换记录 + 旧盘下云)
    case dailyAsk            // S4c 新增(问事作答,次数包/试用钱包计费)
    case askBalance          // S4c 新增(问事余额;首查懒铸造 3 次试用)
    case askRedeem           // S4c 新增(次数包购买入账,幂等)
    case chapterFeedback     // 章末「准 / 不准」反馈(2026-11-15 拍板,尽力而为,幂等)
    case accountDelete       // 账号删除(2026-11-24,Apple 5.1.1(v);DELETE)

    var path: String {
        switch self {
        case .health:            return "/api/health"
        case .baziCalculate:     return "/api/bazi/calculate"
        case .compatibility:     return "/api/bazi/compatibility"
        case .dailyFortune:      return "/api/bazi/daily-fortune"
        case .interpret:         return "/api/interpret"
        case .interpretTranslate: return "/api/interpret/translate"
        case .entitlementRedeem: return "/api/entitlement/redeem"
        case .entitlementList:   return "/api/entitlement/list"
        case .entitlementRebind: return "/api/entitlement/rebind"
        case .authSignIn:        return "/api/auth/sign-in"
        case .syncPull:          return "/api/sync/pull"
        case .syncPush:          return "/api/sync/push"
        case .syncReplace:      return "/api/sync/replace"
        case .dailyAsk:          return "/api/bazi/daily-ask"
        case .askBalance:        return "/api/ask/balance"
        case .askRedeem:         return "/api/ask/redeem"
        case .chapterFeedback:   return "/api/interpret/feedback"
        case .accountDelete:     return "/api/auth/account"
        }
    }

    var method: String {
        switch self {
        case .health:            return "GET"
        case .entitlementList:   return "GET"
        case .askBalance:        return "GET"
        case .accountDelete:     return "DELETE"
        default:                 return "POST"
        }
    }

    /// 完整 URL(现有端点均为无 query 的纯 path 拼接)。
    func url(base: URL) -> URL {
        base.appendingPathComponent(path)
    }
}
