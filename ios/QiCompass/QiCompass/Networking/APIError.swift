import Foundation

/// API 错误枚举(错误显式传播:不吞异常,该报错就报错)。
///
/// 对齐后端 `{error:{code,message,request_id,content_hash}}` 结构化错误响应。
enum APIError: Error, LocalizedError {
    case networkError(URLError)
    case httpError(statusCode: Int, body: String?)
    case decodingError(Error)
    case encodingError(Error)
    case backendError(code: String, message: String, requestId: String?)
    /// 应用内令牌桶限流(TASK-32.7;后端 code `RATE_LIMITED`,429)。独立于 `.backendError`
    /// 的 case:要带上 `Retry-After` 头的秒数(后端给整数秒,已向上取整 ≥ 1;客户端原样
    /// 解析,头缺失 / 不是整数 → nil)。
    /// 与每日额度的 429(QUOTA_EXCEEDED,落在 `.backendError`)是两个语义:限流是
    /// 「这一会儿太快了」,稍后重试即可,不是今天用完了。
    case rateLimited(retryAfterSeconds: Int?, requestId: String?)

    var errorDescription: String? {
        switch self {
        case .rateLimited:
            // 技术细节(等待秒数)不进文案:errorDescription 会被
            // `(error as? LocalizedError)?.errorDescription` 这类调用点直接显示给用户
            // (补时辰 sheet 的失败态等),带「(Retry-After 3s)」就把 HTTP 头写到了界面上;
            // 等待秒数由 `rateLimitRetryAfterSeconds(_:)` 取,只进日志与重试调度
            return L10n.Errors.rateLimitedTitle
        case .networkError(let e):
            return String(format: String(localized: "网络错误: %@"), e.localizedDescription)
        case .httpError(let code, let body):
            return "HTTP \(code)\(body.map { ": \($0)" } ?? "")"
        case .decodingError(let e):
            return String(format: String(localized: "解码失败: %@"), e.localizedDescription)
        case .encodingError(let e):
            return String(format: String(localized: "编码失败: %@"), e.localizedDescription)
        case .backendError(let code, let msg, let reqId):
            // 2026-09-28 修复:code 是 String(如 ENTITLEMENT_ERROR),%lld 会把
            // 指针当 Int64 读出乱码数字;改 %@。
            return String(format: String(localized: "后端错误[%@]: %@%@"), code, msg, reqId.map { "(request_id=\($0))" } ?? "")
        }
    }
}

extension APIError {
    /// `APIError.backendError` 的错误码(非该形态 / 被别的 Error 包装 → nil):
    /// 下方各 `isXxx` 判定的单一取码点(2026-12-05 收口——同款 guard-case 已抄到五份)。
    private static func backendCode(_ error: Error) -> String? {
        switch error as? APIError {
        case .backendError(let code, _, _)?:
            return code
        case .rateLimited?:
            return "RATE_LIMITED"
        default:
            return nil
        }
    }

    /// 后端 409 STALE_SOURCE 判定(翻译链 L4/F5/F4 降级入口)。
    ///
    /// 2026-10-07 review 收口:此前 DeepAnalysisViewModel /
    /// DailyFortuneOrchestrator / CompatibilityViewModel 三处各写一份同款
    /// 判定(其中 compat 是内联 if-case)——同一错误语义三种表述,漂移只是
    /// 时间问题。收口到错误类型的单一事实源,三处消费方全部改走这里。
    static func isStaleSource(_ error: Error) -> Bool {
        backendCode(error) == "STALE_SOURCE"
    }

    /// 后端 422 BIRTH_HASH_MISMATCH 判定(2026-12-05 拍板):出生信息重算出的 hash 与
    /// 请求的 content_hash 不符(服务端时区库 / 引擎规则演化后的老存档)。同一请求重试
    /// 必再失败——须走「重新排盘」出口,不得当通用失败给重试。
    static func isBirthHashMismatch(_ error: Error) -> Bool {
        backendCode(error) == "BIRTH_HASH_MISMATCH"
    }

    /// 后端 422 INVALID_INPUT 判定(2026-12-05 拍板,不含 BIRTH_HASH_MISMATCH):
    /// 请求本身不合契约(schema / 语义校验),同一请求重试必再 422——客户端当终态
    /// 失败,不显示重试按钮。
    static func isRequestRejected(_ error: Error) -> Bool {
        backendCode(error) == "INVALID_INPUT"
    }

    /// 后端 409 REBIND_CONFLICT 判定(TASK-32.8):预检之后状态又变(并发改绑 / 退款),
    /// 整批未写入——调用方重新 dry_run 刷新确认框,本机不做任何改动。
    static func isRebindConflict(_ error: Error) -> Bool {
        backendCode(error) == "REBIND_CONFLICT"
    }

    /// 后端 429 QUOTA_EXCEEDED 判定(2026-10-08):服务端免费生成配额
    /// (登录按 user_id / 匿名按 IP 的共享池,与本地 10 次/日池独立维度)。
    /// 达限时不得走通用「解读失败 + 重试」——重试必再 429,应显示达限态。
    static func isQuotaExceeded(_ error: Error) -> Bool {
        backendCode(error) == "QUOTA_EXCEEDED"
    }

    /// 后端 402 ASK_CREDITS_REQUIRED 判定(S4c,2026-10-26):问事次数尽
    /// (试用 3 次 + 钱包余额皆空;新身份被 DeviceCheck / IP 限铸拦同码)。
    /// 后端把三种触发共用一个 code,iOS 只需一个分支:聊天内嵌「次数已
    /// 用完」购买卡片,**不得**走通用失败气泡(重试必再 402,无意义)。
    /// 购买次数包不铸造新身份,买后即解锁——402 仍是对的出口。
    static func isAskCreditsRequired(_ error: Error) -> Bool {
        backendCode(error) == "ASK_CREDITS_REQUIRED"
    }

    /// 后端 429 RATE_LIMITED 判定(TASK-32.7):应用内令牌桶限流——「这一会儿太快了」,
    /// 不是每日额度用完。生成类请求走自动重试(按 Retry-After);非生成类请求
    /// (排盘 / 合盘确定性部分 / 改绑)映射到 `UserFacingError.rateLimited`,带重试按钮。
    static func isRateLimited(_ error: Error) -> Bool {
        if case .rateLimited? = error as? APIError { return true }
        return false
    }

    /// 限流响应里 `Retry-After` 的秒数(后端给的整数);非限流错误或头缺失 → nil。
    static func rateLimitRetryAfterSeconds(_ error: Error) -> Int? {
        guard case .rateLimited(let seconds, _)? = error as? APIError else { return nil }
        return seconds
    }

    /// 503/429 自动重试判定(2026-11-26 拍板:生成类请求 65 分钟前台自动重试,
    /// GenerationRetryScheduler 消费)。
    ///
    /// 覆盖两种形态:
    /// - 裸 `.httpError(503/429)`:反代/网关层(服务重启瞬间、上游不可达),
    ///   无结构化 body 时 APIClient 落到这条分支
    /// - 结构化 `.backendError(QUOTA_EXCEEDED)`:服务端免费/付费每日配额
    ///   (2026-10-08 的「达限不重试」口径由本判定演化为「达限挂 65 分钟
    ///   自动重试」——每日桶 UTC 重置,65 分钟轮询自然跨过重置窗恢复)
    ///
    /// 其余错误不参与:409 STALE_SOURCE / 422 出生信息对账不过 / 402 各有
    /// 专属语义与恢复路径(重新排盘 / 购买),自动重试只会掩盖真实动作。
    static func isRetryable503Or429(_ error: Error) -> Bool {
        if case .httpError(let status, _)? = error as? APIError {
            return status == 503 || status == 429
        }
        // 限流(TASK-32.7):生成类请求稍后自动重试——令牌桶按秒补充,等到点即可
        if isRateLimited(error) { return true }
        // QUOTA_EXCEEDED 复用 isQuotaExceeded(单一事实源,字面量不留两份)
        return isQuotaExceeded(error)
    }
}
