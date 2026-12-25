import Foundation

// MARK: - APIClient Protocol

/// API 客户端协议。协议化便于测试与占位:Mock 让三 Tab 在后端未运行时也有可调用路径。
protocol APIClient: Sendable {
    func health() async throws -> HealthResponse
    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse
    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse
    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse
    func interpret(request: InterpretRequest) async throws -> InterpretResponse
    /// D10(S7):已生成解读的跨语言翻译(目标语言走 X-QiCompass-Lang /
    /// Accept-Language,与 interpret 同口径)。
    func translate(request: TranslateRequest) async throws -> InterpretResponse
    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse
    /// Slice 1:登录后批量拉当前 user 的全部 entitlement(跨设备 / 重装 / 退登回登同步)
    func entitlementList() async throws -> EntitlementListResponse
    /// PR2.5:Apple identity_token 换自家 JWT(后端验签 + upsert User + 发 JWT)
    func signIn(request: SignInRequest) async throws -> SignInResponse
    /// PR3.2:拉云端所有命盘(登录用户,全量)
    func syncPull() async throws -> SyncPullResponse
    /// PR3.2:上传本地命盘到云端(全量 UPSERT)
    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse
    /// TASK-32.7:上报「旧盘被新盘替换」(登录用户;服务端记替换记录并让旧盘下云)
    func syncReplace(request: SyncReplaceRequest) async throws -> SyncReplaceResponse
    /// TASK-32.8:修改出生信息后把购买改绑到新盘(dry_run 预检 / 提交;409 REBIND_CONFLICT)
    func entitlementRebind(request: EntitlementRebindRequest) async throws -> EntitlementRebindResponse
    /// S4c:问事作答(每条用户消息扣 1 次;402 ASK_CREDITS_REQUIRED = 次数尽 → paywall)
    func dailyAsk(request: DailyAskRequest) async throws -> DailyAskResponse
    /// S4c:问事余额(user_local_id / device_token 为 query 参数;首查懒铸造 3 次试用)
    func askBalance(userLocalId: String, deviceToken: String?) async throws -> AskBalanceResponse
    /// S4c:次数包购买入账(Apple transaction id 明文;幂等,重放 credits=0)
    func askRedeem(request: AskRedeemRequest) async throws -> AskRedeemResponse
    /// 章末「准 / 不准」反馈上报(2026-11-15):尽力而为,幂等,失败不重试。
    func chapterFeedback(request: ChapterFeedbackRequest) async throws -> ChapterFeedbackResponse
}

extension APIClient {
    /// `translate` 的默认实现(S7):仅供测试替身兜底——正式实现是
    /// LiveAPIClient / MockAPIClient;不关心翻译路径的测试 double 走到此处
    /// 说明翻译被意外触发,**显式抛错**而非静默路由到 interpret(翻译与
    /// 生成语义不同:次数/缓存键/失败面都不同,误路由会掩盖缺口)。
    func translate(request: TranslateRequest) async throws -> InterpretResponse {
        throw APIError.backendError(
            code: "TRANSLATE_UNSUPPORTED",
            message: "该 APIClient 实现未支持 translate(测试替身默认实现)",
            requestId: nil
        )
    }

    /// `dailyAsk` / `askBalance` / `askRedeem` 的默认实现(S4c):与 translate
    /// 同款测试替身兜底——正式实现是 LiveAPIClient / MockAPIClient;不关心
    /// 问事路径的测试 double 走到此处说明问事被意外触发,**显式抛错**
    /// (问事走次数包钱包计费,静默返值会掩盖计费缺口)。
    func dailyAsk(request: DailyAskRequest) async throws -> DailyAskResponse {
        throw APIError.backendError(
            code: "DAILY_ASK_UNSUPPORTED",
            message: "该 APIClient 实现未支持 dailyAsk(测试替身默认实现)",
            requestId: nil
        )
    }

    func askBalance(userLocalId: String, deviceToken: String?) async throws -> AskBalanceResponse {
        throw APIError.backendError(
            code: "DAILY_ASK_UNSUPPORTED",
            message: "该 APIClient 实现未支持 askBalance(测试替身默认实现)",
            requestId: nil
        )
    }

    func askRedeem(request: AskRedeemRequest) async throws -> AskRedeemResponse {
        throw APIError.backendError(
            code: "DAILY_ASK_UNSUPPORTED",
            message: "该 APIClient 实现未支持 askRedeem(测试替身默认实现)",
            requestId: nil
        )
    }

    /// `syncReplace` 默认实现(TASK-32.7):同款测试替身兜底——正式实现是
    /// LiveAPIClient / MockAPIClient;不关心替换上报的测试 double 走到此处说明替换被
    /// 意外触发,**显式抛错**(静默返成功会让待上报记录被清掉,旧盘在云端下不了)。
    func syncReplace(request: SyncReplaceRequest) async throws -> SyncReplaceResponse {
        throw APIError.backendError(
            code: "SYNC_REPLACE_UNSUPPORTED",
            message: "该 APIClient 实现未支持 syncReplace(测试替身默认实现)",
            requestId: nil
        )
    }

    /// `entitlementRebind` 默认实现(TASK-32.8):同款测试替身兜底——正式实现是
    /// LiveAPIClient / MockAPIClient;不关心改绑的测试 double 走到此处说明改绑被意外
    /// 触发,**显式抛错**(静默返成功会让本机权益被改到新盘而服务端没动)。
    func entitlementRebind(request: EntitlementRebindRequest) async throws -> EntitlementRebindResponse {
        throw APIError.backendError(
            code: "ENTITLEMENT_REBIND_UNSUPPORTED",
            message: "该 APIClient 实现未支持 entitlementRebind(测试替身默认实现)",
            requestId: nil
        )
    }

    /// `chapterFeedback` 默认实现(2026-11-15):同款测试替身兜底——正式实现
    /// 是 LiveAPIClient / MockAPIClient;反馈是 fire-and-forget,测试 double
    /// 走到此处说明反馈被意外触发,显式抛错而非静默成功(掩盖上报缺口)。
    func chapterFeedback(request: ChapterFeedbackRequest) async throws -> ChapterFeedbackResponse {
        throw APIError.backendError(
            code: "CHAPTER_FEEDBACK_UNSUPPORTED",
            message: "该 APIClient 实现未支持 chapterFeedback(测试替身默认实现)",
            requestId: nil
        )
    }
}

// MARK: - Shared JSONCoder

enum APICoder {
    /// 编码:所有 DTO 已有显式 CodingKeys 映射到 snake_case,**不用** convertToSnakeCase
    /// (convertToSnakeCase 会对 CodingKey stringValue 再做一次转换,可能 double-convert)。
    static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        // ISO 8601 只作用于仍为 Date 类型的 DTO 字段(如 trueSolarTime)。
        // birth_datetime 是 S02 裸钟面字符串(yyyy-MM-dd'T'HH:mm:ss,无 offset,
        // 时区走 timezone 字段),不经此策略(S04 review 修正过时注释)。
        e.dateEncodingStrategy = .iso8601
        return e
    }()

    /// 解码:所有 DTO 已有显式 CodingKeys 映射到 snake_case,**不用** convertFromSnakeCase
    /// (convertFromSnakeCase 会把 JSON 的 snake_case key 转成 camelCase 再查 CodingKey,
    ///  与 CodingKey 的 snake_case stringValue 冲突,导致解码失败)。
    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()
}

// MARK: - LiveAPIClient

/// 真实 API 客户端:async/await + URLSession,请求超时 1020s / 资源超时 1140s
/// (取值与依据见 init 内注释),显式 throws。
///
/// 请求 timeout 取后端 AI_TIMEOUT_SECONDS + 余量(2026-09-28 修正:后端在 LLM
/// 超时之外还有 entitlement 校验/缓存写/序列化,生成贴线时客户端若卡得一样紧
/// 会在边界先断——后端已写缓存但用户看到的是失败且次数已扣)。余量沿革:
/// 180s = 150 + 30 → 2026-12-20 随后端保留 z.ai thinking、AI 超时 150→960 一起
/// 调到 1020 = 960 + 60。max_tokens 放开到 8192 后深度模块长文实际生成
/// ~3000-4000 token(当时预计 40-90s);保留 thinking 后实测合盘 97–295s、每日运势
/// 66–191s(逐模块依据见 L10n.swift 三个带时长的词条),输出额度用满最慢约 16 分钟。
/// 不重试(脚手架阶段,重试策略留待各模块 slice)。
/// 返回 DTO,不直接返回 SwiftData @Model;DTO 与 @Model 转换由调用方显式映射。

extension APIClient {
    /// 2026-11-24 账号删除(Apple 5.1.1(v))。默认实现显式抛错——
    /// Live/Mock 各自覆盖;不关心删号路径的测试替身走到此处 = 契约缺口
    /// 被测试捕获(不静默返回假成功)。
    func deleteAccount(appleAuthorizationCode: String?) async throws -> DeleteAccountResponse {
        throw UserFacingError.generic(
            message: "此 APIClient 实现未提供账号删除(仅 Live/Mock 实现;测试替身不应触达)")
    }
}

final class LiveAPIClient: APIClient {
    private let session: URLSession
    private let baseURL: URL
    // v2 PR2:AccountManager weak 引用,避免 retain cycle(AppEnvironment 持两者)
    // 后端 PR2.5 已接 JWT 验签:Authorization 存在但验签失败会硬 401
    // (无 header 才走 user_local_id 兜底),所以只发自家 JWT,见 AccountManager token 策略
    weak var accountManager: AccountManager?

    init(baseURL: URL) {
        let config = URLSessionConfiguration.default
        // 后端 AI_TIMEOUT_SECONDS=960(2026-12-20:用户拍板保留 z.ai thinking,实测
        // 97–295s,且 65536 输出额度用满最慢约 16 分钟;原 150s 不够)之外还有
        // entitlement 校验/缓存写/序列化,客户端若卡得一样紧,生成贴线时会在边界先断
        // ——把一次后端已成功的生成变成客户端失败(次数已扣)。请求超时留 60s 余量
        // (1020);resource timeout 1140s 容错(重定向/慢网络叠加生成时长)。
        // Caddy response_header_timeout(1260s)须 ≥ 本值。
        // 本文件这两个数要与后端 config.AI_TIMEOUT_SECONDS、Caddyfile 那两处一起改;
        // iOS 侧改值要发版(backend/tests/test_timeout_chain.py 读取本文件锁一致性)。
        config.timeoutIntervalForRequest = 1020
        config.timeoutIntervalForResource = 1140
        self.session = URLSession(configuration: config)
        self.baseURL = baseURL
    }

    /// AppEnvironment 装配 AccountManager 后注入(运行时取 lastKnownJwtToken 加 Authorization header)。
    func setAccountManager(_ manager: AccountManager) {
        accountManager = manager
        AppLogger.networking.info("api.live.accountManager_injected")
    }

    func health() async throws -> HealthResponse {
        // GET 无 body
        let (data, _) = try await send(
            .health,
            body: nil as EmptyBody?,
            cachePolicy: .reloadIgnoringLocalCacheData
        )
        return try decode(data, as: HealthResponse.self, endpoint: .health)
    }

    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse {
        let (data, _) = try await send(.baziCalculate, body: request)
        return try decode(data, as: BaziResponse.self, endpoint: .baziCalculate)
    }

    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse {
        let (data, _) = try await send(.compatibility, body: request)
        return try decode(data, as: CompatibilityResponse.self, endpoint: .compatibility)
    }

    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        let (data, _) = try await send(.dailyFortune, body: request)
        return try decode(data, as: DailyFortuneResponse.self, endpoint: .dailyFortune)
    }


    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        let (data, _) = try await send(.interpret, body: request)
        return try decode(data, as: InterpretResponse.self, endpoint: .interpret)
    }

    func translate(request: TranslateRequest) async throws -> InterpretResponse {
        let (data, _) = try await send(.interpretTranslate, body: request)
        return try decode(data, as: InterpretResponse.self, endpoint: .interpretTranslate)
    }

    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse {
        let (data, _) = try await send(.entitlementRedeem, body: request)
        return try decode(data, as: EntitlementRedeemResponse.self, endpoint: .entitlementRedeem)
    }

    // Slice 1:GET /api/entitlement/list — 登录后批量拉 entitlement,跨设备同步用
    func entitlementList() async throws -> EntitlementListResponse {
        let (data, _) = try await send(.entitlementList, body: nil as EmptyBody?)
        return try decode(data, as: EntitlementListResponse.self, endpoint: .entitlementList)
    }

    // PR2.5:Apple identity_token → 自家 JWT(后端验签 + upsert User + 发 access_token)
    func signIn(request: SignInRequest) async throws -> SignInResponse {
        let (data, _) = try await send(.authSignIn, body: request)
        return try decode(data, as: SignInResponse.self, endpoint: .authSignIn)
    }

    // PR3.2:拉云端命盘
    func syncPull() async throws -> SyncPullResponse {
        let (data, _) = try await send(.syncPull, body: EmptyBody())
        return try decode(data, as: SyncPullResponse.self, endpoint: .syncPull)
    }

    // PR3.2:上传本地命盘到云端
    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse {
        let (data, _) = try await send(.syncPush, body: request)
        return try decode(data, as: SyncPushResponse.self, endpoint: .syncPush)
    }

    // TASK-32.7:上报「旧盘被新盘替换」
    func syncReplace(request: SyncReplaceRequest) async throws -> SyncReplaceResponse {
        let (data, _) = try await send(.syncReplace, body: request)
        return try decode(data, as: SyncReplaceResponse.self, endpoint: .syncReplace)
    }

    // TASK-32.8:购买改绑(dry_run 预检 / 提交;全有或全无)
    func entitlementRebind(request: EntitlementRebindRequest) async throws -> EntitlementRebindResponse {
        let (data, _) = try await send(.entitlementRebind, body: request)
        return try decode(data, as: EntitlementRebindResponse.self, endpoint: .entitlementRebind)
    }

    // S4c:问事作答(计费/防刷/缓存全在服务端;客户端只传问题与上下文)
    func dailyAsk(request: DailyAskRequest) async throws -> DailyAskResponse {
        let (data, _) = try await send(.dailyAsk, body: request)
        return try decode(data, as: DailyAskResponse.self, endpoint: .dailyAsk)
    }

    // S4c:问事余额(GET;user_local_id / device_token 为 query 参数——
    // 端点层维持纯 path,query 在 send 统一拼接)
    func askBalance(userLocalId: String, deviceToken: String?) async throws -> AskBalanceResponse {
        var items = [URLQueryItem(name: "user_local_id", value: userLocalId)]
        if let deviceToken {
            items.append(URLQueryItem(name: "device_token", value: deviceToken))
        }
        let (data, _) = try await send(.askBalance, body: nil as EmptyBody?, queryItems: items)
        return try decode(data, as: AskBalanceResponse.self, endpoint: .askBalance)
    }

    // S4c:次数包赎回(服务端自验 App Store Server API;幂等)
    func askRedeem(request: AskRedeemRequest) async throws -> AskRedeemResponse {
        let (data, _) = try await send(.askRedeem, body: request)
        return try decode(data, as: AskRedeemResponse.self, endpoint: .askRedeem)
    }

    // 2026-11-24 账号删除(Apple 5.1.1(v)):Apple 账号须先重认证拿新鲜
    // authorizationCode(后端换 token 验归属后吊销再删);Google 账号 code 传 nil
    func deleteAccount(appleAuthorizationCode: String?) async throws -> DeleteAccountResponse {
        let (data, _) = try await send(
            .accountDelete,
            body: DeleteAccountRequest(appleAuthorizationCode: appleAuthorizationCode))
        return try decode(data, as: DeleteAccountResponse.self, endpoint: .accountDelete)
    }

    // 章末「准 / 不准」反馈(2026-11-15):调用方 fire-and-forget,失败记日志不重试
    func chapterFeedback(request: ChapterFeedbackRequest) async throws -> ChapterFeedbackResponse {
        let (data, _) = try await send(.chapterFeedback, body: request)
        return try decode(data, as: ChapterFeedbackResponse.self, endpoint: .chapterFeedback)
    }

    // MARK: - Internal

    private struct EmptyBody: Codable {}

    /// S4c:query 串编码(含 `+` 补丁)。`URLComponents.queryItems` 不编码
    /// RFC 合法的裸 `+`,而后端(starlette)按 `parse_qsl` 语义把裸 `+`
    /// 解码为空格——base64 的 DeviceCheck token ≈必然含 `+`,不补 %2B 则
    /// 令牌在服务端被静默腐蚀,DeviceCheck 防重装层整体失效(grant 流程
    /// 「查询失败→放行」,限铸闸兜底,零报错)。internal 供测试锁定。
    static func percentEscapedQuery(_ items: [URLQueryItem]) -> String? {
        var comps = URLComponents()
        comps.queryItems = items
        guard let encoded = comps.percentEncodedQuery else { return nil }
        return encoded.replacingOccurrences(of: "+", with: "%2B")
    }

    /// 统一发送:编码 body → 构造 URLRequest → 发送 → 检查 HTTP 状态。
    /// 错误显式传播:网络错误 / HTTP 错误 / 后端结构化错误 全部 throw,不吞。
    ///
    /// 日志策略(用户规则 2 + 3):start/ok 都打 info,所有 fail 打 error。
    /// 一个 send 调用对应一对 start/ok 或 start/fail,不会缺漏。
    ///
    /// queryItems(S4c 新增,默认 nil = 纯 path 端点不变):GET query 拼接
    /// 收口在此(askBalance 的 user_local_id/device_token);值由调用方保证
    /// 非 nil——URLQueryItem(name:value:) 对 nil value 会崩,空串合法。
    private func send<Body: Codable>(
        _ endpoint: APIEndpoint,
        body: Body?,
        queryItems: [URLQueryItem]? = nil,
        cachePolicy: URLRequest.CachePolicy = .useProtocolCachePolicy
    ) async throws -> (Data, HTTPURLResponse) {
        let url: URL
        if let queryItems, !queryItems.isEmpty {
            var comps = URLComponents(
                url: endpoint.url(base: baseURL),
                resolvingAgainstBaseURL: false
            )
            comps?.percentEncodedQuery = Self.percentEscapedQuery(queryItems)
            guard let resolved = comps?.url else {
                // 非预期:端点 URL 与 query 拼不出合法 URL(编码非法字符等)
                AppLogger.networking.error("api.url_build_failed endpoint=\(endpoint.path, privacy: .public) queryItems=\(queryItems.count, privacy: .public)")
                throw APIError.httpError(statusCode: -1, body: nil)
            }
            url = resolved
        } else {
            url = endpoint.url(base: baseURL)
        }
        var req = URLRequest(url: url)
        req.cachePolicy = cachePolicy
        req.httpMethod = endpoint.method
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        // D6 语言切换(S4):显式覆盖(≠ 跟随系统)时发 X-QiCompass-Lang,
        // 后端 resolve_language 优先读它;跟随系统时不发,让 Accept-Language
        // 说话(与后端 D4 zh 变体解析对齐)。单一入口取值,不在此读 UserDefaults。
        if let lang = AppLanguage.activeOverrideWire {
            req.setValue(lang, forHTTPHeaderField: "X-QiCompass-Lang")
        }
        // v2 PR2:从 AccountManager 取 lastKnownJwtToken(只承载自家 JWT,已登录且 exchange 成功时注入)
        // 用 nonisolated(unsafe) 属性避免 main actor 切换(APIClient.send 可能在 background 线程)
        // 后端会验签:过期 / 非法 token 硬 401,无 header 才走 user_local_id 兜底
        if let token = accountManager?.lastKnownJwtToken {
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        if let body {
            do {
                req.httpBody = try APICoder.encoder.encode(body)
            } catch {
                AppLogger.networking.error("encode failed endpoint=\(endpoint.path, privacy: .public) error=\(String(describing: error), privacy: .public)")
                throw APIError.encodingError(error)
            }
        }

        let start = ContinuousClock().now
        // 规则 3:第三方接口调起日志(每个 endpoint 进入网络栈前打)
        AppLogger.networking.info("api.call.start endpoint=\(endpoint.path, privacy: .public) method=\(endpoint.method, privacy: .public)")

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: req)
        } catch let urlError as URLError {
            let elapsed = start.duration(to: .now)
            let elapsedMs = elapsed.components.seconds * 1000 + elapsed.components.attoseconds / 1_000_000_000_000_000
            AppLogger.networking.error("network failed endpoint=\(endpoint.path, privacy: .public) elapsed_ms=\(elapsedMs, privacy: .public) error=\(String(describing: urlError), privacy: .public)")
            throw APIError.networkError(urlError)
        }

        guard let http = response as? HTTPURLResponse else {
            // 非预期:URLSession 返回非 HTTP 响应(理论上不会发生,但显式报错)
            AppLogger.networking.error("api.cast_http_failed endpoint=\(endpoint.path, privacy: .public) response_type=\(String(describing: type(of: response)), privacy: .public)")
            throw APIError.httpError(statusCode: -1, body: nil)
        }

        if !(200..<300).contains(http.statusCode) {
            // 尝试解码后端 {error:{...}} 结构,失败则原样返回 body 字符串
            if let errorResponse = try? APICoder.decoder.decode(ErrorResponseDTO.self, from: data) {
                let body = errorResponse.error
                AppLogger.networking.error("backend error endpoint=\(endpoint.path, privacy: .public) status=\(http.statusCode) code=\(body.code, privacy: .public) request_id=\(body.requestId ?? "nil", privacy: .public)")
                throw Self.apiError(
                    for: body.code, message: body.message, requestId: body.requestId,
                    retryAfterHeader: http.value(forHTTPHeaderField: "Retry-After"))
            }
            let bodyString = String(data: data, encoding: .utf8)
            AppLogger.networking.error("http error endpoint=\(endpoint.path, privacy: .public) status=\(http.statusCode) body=\(bodyString?.prefix(200) ?? "nil", privacy: .public)")
            throw APIError.httpError(statusCode: http.statusCode, body: bodyString)
        }

        let elapsed = start.duration(to: .now)
        let elapsedMs = elapsed.components.seconds * 1000 + elapsed.components.attoseconds / 1_000_000_000_000_000
        // 规则 3:第三方接口成功返回日志(含 elapsed 便于排查慢请求)
        AppLogger.networking.info("api.call.ok endpoint=\(endpoint.path, privacy: .public) status=\(http.statusCode) elapsed_ms=\(elapsedMs, privacy: .public)")
        return (data, http)
    }

    /// 结构化错误响应 → APIError(纯函数,可测)。限流(RATE_LIMITED,TASK-32.7)单独成 case
    /// 并带上 Retry-After 头里的秒数(后端给整数秒,原样解析);头缺失 / 不是整数(如
    /// HTTP-date)→ nil,调用方按「稍后再试」处理,不猜一个数。
    static func apiError(
        for code: String, message: String, requestId: String?, retryAfterHeader: String?
    ) -> APIError {
        if code == "RATE_LIMITED" {
            return .rateLimited(
                retryAfterSeconds: retryAfterHeader.flatMap(Int.init), requestId: requestId)
        }
        return .backendError(code: code, message: message, requestId: requestId)
    }

    /// 统一解码:失败 throw .decodingError,携带原始 error。
    private func decode<T: Decodable>(_ data: Data, as type: T.Type, endpoint: APIEndpoint) throws -> T {
        do {
            return try APICoder.decoder.decode(T.self, from: data)
        } catch {
            AppLogger.networking.error("decode failed endpoint=\(endpoint.path, privacy: .public) error=\(String(describing: error), privacy: .public)")
            throw APIError.decodingError(error)
        }
    }
}

// MARK: - MockAPIClient

/// Mock API 客户端:返回占位数据,让三 Tab 在后端未运行时有可调用路径。
/// 默认 Live(AppEnvironment.useMockAPIClient:UseMockAPIClient 默认 NO);
/// build setting USE_MOCK_API_CLIENT=YES 时切换到 Mock 走查,测试亦直接注入。
final class MockAPIClient: APIClient {
    /// 测试支持:记录 interpret 调用的请求(链式字段回归断言用;Mock 路径无副作用)。
    /// 线程安全(three-check B1):interpret 是 nonisolated async(跑全局并发
    /// 执行器),VM 的 fire-and-forget 重试可与 v1 链重叠 → 并发 append 同一
    /// Array 是数据竞争;NSLock 保护读写(录制不能崩 mock 走查/并发测试)。
    private let recordLock = NSLock()
    private var _recordedInterpretRequests: [InterpretRequest] = []
    var recordedInterpretRequests: [InterpretRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedInterpretRequests
    }
    /// 匿名购买改造(2026-09-27):redeem 请求录制,测试断言 user_local_id
    /// 维度(必须 = 安装 UUID,与后端 backfill/claim 匹配维度一致)。
    private var _recordedRedeemRequests: [EntitlementRedeemRequest] = []
    var recordedRedeemRequests: [EntitlementRedeemRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedRedeemRequests
    }
    /// D10(S7):translate 请求录制(链式翻译回归断言用——译后 M0 字段
    /// 驱动 M1 请求 / 翻译不触发 interpret 等)。
    private var _recordedTranslateRequests: [TranslateRequest] = []
    var recordedTranslateRequests: [TranslateRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedTranslateRequests
    }
    /// D10(S7):translate 应答注入钩子。nil = 默认应答(译文 = 原文标记
    /// 译后语言);测试注入以模拟译后 M0 JSON / STALE_SOURCE 409 / 同构失败。
    var translateResponder: ((TranslateRequest) throws -> InterpretResponse)?
    /// 测试钩子(2026-10-07):compatibility 应答注入——模拟确定性合盘/规则
    /// 重算的离线与后端失败(回落收窄、引擎规则门回归用)。nil = 默认 mock
    /// 应答;录制钩子不适用本端点(断言走 store 落档状态)。
    var compatibilityResponder: ((CompatibilityRequest) throws -> CompatibilityResponse)?
    /// 测试钩子(2026-10-07):translate 挂起点门,按调用序号(0-based,
    /// 录制序)回调——交错回归用:让第 N 个 translate 在 A→B→A 换盘窗口内
    /// 保持挂起,验证旧世代链的收尾守卫。nil = 无门(不影响既有测试)。
    var translateDelayGate: (@Sendable (_ callIndex: Int) async -> Void)?
    /// interpret 应答注入钩子(F1 计费回归,2026-10-02):nil = 默认应答
    /// (cached: false);测试注入以模拟后端缓存命中(cached: true)/按模块
    /// 分级失败。录制在钩子之前完成,断言不受影响。
    var interpretResponder: ((InterpretRequest) throws -> InterpretResponse)?
    /// health 应答注入钩子(十八轮 #4 迁移豁免回归,2026-10-09):nil = 默认
    /// mock(无 prompt_versions,版本未知 → 迁移判定守卫关闭);测试注入以
    /// 模拟「服务端已 bump m0 版本」驱动 hydrate 的迁移重生成 derive。
    var healthResponder: (() throws -> HealthResponse)?
    /// S4c:dailyAsk 应答注入钩子。nil = 默认应答(固定答案 + 2 条追问,
    /// 内部余额自减);测试注入以模拟 402 ASK_CREDITS_REQUIRED / 网络失败。
    /// 录制在钩子之前完成,断言不受影响。
    var dailyAskResponder: ((DailyAskRequest) throws -> DailyAskResponse)?
    /// S4c:askBalance 应答注入钩子。nil = 默认(返回内部 mock 余额)。
    var askBalanceResponder: ((String, String?) throws -> AskBalanceResponse)?
    /// S4c:askRedeem 应答注入钩子。nil = 默认(+15 幂等入账)。
    var askRedeemResponder: ((AskRedeemRequest) throws -> AskRedeemResponse)?
    /// S4c:问事 mock 钱包余额(recordLock 保护——dailyAsk 自减与 askRedeem
    /// 入账可并发;默认 3 = 装机试用)。测试可置 0 模拟耗尽。
    private var _mockAskBalance = 3
    /// TASK-12:mock 侧试用账(与后端两本账同构——试用先扣;askRedeem
    /// 只入购买)。chargedFrom 归因据此返回,购买后不再错标 trial。
    private var _mockAskTrialBalance = 3
    var mockAskBalance: Int {
        recordLock.lock(); defer { recordLock.unlock() }
        return _mockAskBalance
    }
    /// S4c:重置 mock 钱包(测试间隔离用;recordLock 保护,线程安全)。
    /// 试用账随总余额收敛(不超总数)——置 0 模拟耗尽即试用亦空。
    func setMockAskBalance(_ value: Int) {
        recordLock.lock(); defer { recordLock.unlock() }
        _mockAskBalance = value
        _mockAskTrialBalance = min(_mockAskTrialBalance, value)
    }
    /// S4c:askBalance 调用记录——C2「AskWalletModel 首查带 device_token
    /// 置 flag」的断言面(device_token 是否真的发出去了只能在此验)。
    struct RecordedAskBalanceCall: Equatable, Sendable {
        let userLocalId: String
        let deviceToken: String?
    }
    private var _recordedAskBalanceCalls: [RecordedAskBalanceCall] = []
    var recordedAskBalanceCalls: [RecordedAskBalanceCall] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedAskBalanceCalls
    }
    private var _recordedDailyAskRequests: [DailyAskRequest] = []
    var recordedDailyAskRequests: [DailyAskRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedDailyAskRequests
    }
    private var _recordedAskRedeemRequests: [AskRedeemRequest] = []
    var recordedAskRedeemRequests: [AskRedeemRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedAskRedeemRequests
    }
    /// 章末反馈录制(2026-11-15):测试断言上报的 verdict / section 用
    private var _recordedChapterFeedbackRequests: [ChapterFeedbackRequest] = []
    var recordedChapterFeedbackRequests: [ChapterFeedbackRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedChapterFeedbackRequests
    }
    /// S4c:mock 已赎回 tx 集合(幂等判定,recordLock 保护)
    private var _redeemedMockTxIds: Set<String> = []
    private var _recordedCalculateRequests: [BaziCalculateRequest] = []
    var recordedCalculateRequests: [BaziCalculateRequest] {
        recordLock.lock(); defer { recordLock.unlock() }
        return _recordedCalculateRequests
    }
    func health() async throws -> HealthResponse {
        AppLogger.networking.debug("mock.health 调起")
        try? await Task.sleep(nanoseconds: 200_000_000)
        if let healthResponder {
            return try healthResponder()
        }
        return HealthResponse(
            status: "ok",
            lunarPythonVersion: "1.4.8-mock",
            model: "bazi-calculate-v1-mock",
            aiProvider: "anthropic",
            aiModel: "mock-anthropic-model"
        )
    }

    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse {
        AppLogger.networking.debug("mock.calculateBazi 调起 birth_datetime=\(request.birthDatetime, privacy: .public) tz=\(request.timezone, privacy: .public)")
        recordLock.lock()
        _recordedCalculateRequests.append(request)
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 300_000_000)
        return try Self.mockBaziResponse(for: request)
    }

    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse {
        AppLogger.networking.debug("mock.compatibility 调起 personAHash=\(request.personAHash.prefix(12), privacy: .public) personBProvided=\(String(describing: request.personB != nil), privacy: .public)")
        try? await Task.sleep(nanoseconds: 300_000_000)
        if let compatibilityResponder {
            return try compatibilityResponder(request)
        }
        return try Self.mockCompatibilityResponse(for: request)
    }

    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        AppLogger.networking.debug("mock.dailyFortune 调起 chart_hash=\(request.chartHash.prefix(12), privacy: .public) target_date=\(request.targetDate.description, privacy: .public)")
        try? await Task.sleep(nanoseconds: 300_000_000)
        return Self.mockDailyFortuneResponse(for: request)
    }



    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        AppLogger.networking.debug("mock.interpret 调起 content_hash=\(request.contentHash.prefix(12), privacy: .public) module=\(request.module, privacy: .public)")
        recordLock.lock()
        _recordedInterpretRequests.append(request)
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 400_000_000)
        // 对齐真实 URLSession 取消语义(2026-10-07):请求在飞时任务被取消,
        // 网络层抛 CancellationError 而非吞掉后照常返回——否则被取消的
        // interpret 仍会走完 orchestrator 落缓存,「中断什么都不写」的语义
        // 在 mock 下不可测(合盘中断续跑回归依赖此行为)。
        if Task.isCancelled { throw CancellationError() }
        if let interpretResponder {
            return try interpretResponder(request)
        }
        // M0 返回含 structure_fingerprint 的 JSON(对齐后端 m0 模板输出契约:
        // 下游 M1-M7 的 parent_fingerprint 客户端守卫依赖它)。
        // M1-M7 同为 JSON 契约(2026-10-01 mock 保真对齐:读取层中毒自愈上线后,
        // 散文 mock 行会在下次冷启动被判中毒清除 → 自动续跑反复烧每日次数);
        // 刻意不含 innate/defensive——保留「M1 输出缺链式字段 → 下游守卫拦
        // .pending」的既有测试场景(testRestoreRebuildsChainFieldsForDownstream)。
        // daily_fortune v4(S6)起同为 JSON 五段契约,mock 同步(orchestrator
        // 缓存嗅探 DailyInsight.parse 会把散文行当毒化绕过);compatibility
        // 是散文契约,维持占位散文。
        let interpretation: String
        if request.module == "m0_structure" {
            interpretation = "{\"structure_fingerprint\":\"mock-fp\",\"main_axis\":{},\"core_loop\":{}}"
        } else if ModuleID(rawValue: request.module) != nil {
            interpretation = "{\"one_line\":\"mock 章节占位:正式解读由后端 AI provider 生成\"}"
        } else if request.module == "daily_fortune" {
            interpretation = "{\"headline\":\"静心开局的一天\",\"work\":\"先做要紧的事。\",\"relationships\":\"话留三分。\",\"energy\":\"按自己的节奏来。\",\"reminder\":\"量力而行。\"}"
        } else {
            interpretation = "[Mock 命书占位] 此命造五行流转，日主得令，喜忌已由后端确定性规则引擎判定。此为脚手架阶段 Mock 文本，正式解读由后端 AI provider 生成。"
        }
        return InterpretResponse(
            interpretation: interpretation,
            promptVersion: 1,
            cached: false,
            generatedAt: .now,
            provider: "anthropic",
            model: "mock-anthropic-model",
            language: AppLanguage.currentWire  // i18n:mock 跟随系统语言,演示双语能力
        )
    }

    /// D10(S7):mock 翻译。默认应答 = 原文透传(结构上必与原文同构——
    /// 深度链路 extractChainFields 可直接从译文重建链字段);测试注入
    /// translateResponder 模拟译后 JSON / 后端 409 / 保真失败。
    func translate(request: TranslateRequest) async throws -> InterpretResponse {
        AppLogger.networking.debug("mock.translate 调起 content_hash=\(request.base.contentHash.prefix(12), privacy: .public) module=\(request.base.module, privacy: .public) source=\(request.sourceLanguage, privacy: .public)")
        recordLock.lock()
        _recordedTranslateRequests.append(request)
        let callIndex = _recordedTranslateRequests.count - 1
        recordLock.unlock()
        if let translateDelayGate {
            await translateDelayGate(callIndex)
        }
        try? await Task.sleep(nanoseconds: 100_000_000)
        if let translateResponder {
            return try translateResponder(request)
        }
        return InterpretResponse(
            interpretation: request.sourceInterpretation,
            promptVersion: 1,
            cached: false,
            generatedAt: .now,
            provider: "anthropic",
            model: "mock-anthropic-model",
            language: AppLanguage.currentWire,
            translatedFrom: request.sourceLanguage
        )
    }

    func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse {
        AppLogger.networking.debug("mock.redeem 调起 tx=\(request.transactionId, privacy: .public) product=\(request.productId, privacy: .public)")
        recordLock.lock()
        _recordedRedeemRequests.append(request)
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 300_000_000)
        // Mock 永远返回成功(M3b 接真 SDK 时,真实流程在 PurchaseManager 里实现)
        return EntitlementRedeemResponse(
            entitled: true,
            transactionId: request.transactionId,
            purchasedAt: .now,
            originalPurchaseDate: .now
        )
    }

    // TASK-32.8:Mock 改绑——dry_run 每项回 movable,提交每项回 rebound(Mock 模式后端
    // 不存在;让「修改出生信息」走查能走通确认流程)。to_hash 取 birth 的 placeName 拼
    // 占位串:Mock 的 contentHash 也是按出生串拼的,与真 hash 同为「按盘区分」用途。
    func entitlementRebind(request: EntitlementRebindRequest) async throws -> EntitlementRebindResponse {
        AppLogger.networking.debug("mock.entitlementRebind dry_run=\(request.dryRun) items=\(request.items.count)")
        try? await Task.sleep(nanoseconds: 100_000_000)
        return EntitlementRebindResponse(
            dryRun: request.dryRun,
            items: request.items.map {
                EntitlementRebindItemResult(
                    transactionId: $0.transactionId, module: $0.module,
                    status: request.dryRun ? .movable : .rebound,
                    toHash: Self.mockRebindTargetHash($0))
            })
    }

    /// Mock 改绑的目标盘占位 hash。
    static func mockRebindTargetHash(_ item: EntitlementRebindItem) -> String {
        "mock_rebind_\(item.birth.birthDatetime)_\(item.birthB?.birthDatetime ?? "self")"
    }

    // Slice 1:Mock 返空列表(Mock 模式后端不存在,SyncManager 跳过同步)
    func entitlementList() async throws -> EntitlementListResponse {
        AppLogger.networking.debug("mock.entitlementList 返空")
        try? await Task.sleep(nanoseconds: 100_000_000)
        return EntitlementListResponse(entitlements: [])
    }

    // 2026-11-24:Mock 删号返成功(Mock 模式后端不存在,本地登出照常)
    func deleteAccount(appleAuthorizationCode: String?) async throws -> DeleteAccountResponse {
        AppLogger.networking.debug("mock.deleteAccount code_present=\(appleAuthorizationCode != nil)")
        try? await Task.sleep(nanoseconds: 150_000_000)
        return DeleteAccountResponse(deleted: true, userIdPrefix: "mockuser", tables: [:])
    }

    // PR2.5:Mock sign-in 返 fake JWT(测试用,不真调后端 /api/auth/sign-in)
    func signIn(request: SignInRequest) async throws -> SignInResponse {
        AppLogger.networking.debug("mock.signIn 调起 token_prefix=\(request.identityToken.prefix(20), privacy: .public)")
        try? await Task.sleep(nanoseconds: 200_000_000)
        return SignInResponse(
            accessToken: "mock.jwt.\(UUID().uuidString.prefix(8))",
            tokenType: "Bearer",
            userId: "mock-user-\(UUID().uuidString.prefix(8))",
            expiresAt: "2099-12-31T00:00:00+00:00"
        )
    }

    // PR3.2:Mock sync 返空(Mock 模式下后端不存在,返空让 SyncManager 跳过合并)
    func syncPull() async throws -> SyncPullResponse {
        AppLogger.networking.debug("mock.syncPull 返空 charts")
        try? await Task.sleep(nanoseconds: 100_000_000)
        return SyncPullResponse(userId: "mock-user", charts: [])
    }

    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse {
        AppLogger.networking.debug("mock.syncPush 调起 count=\(request.charts.count, privacy: .public)")
        try? await Task.sleep(nanoseconds: 100_000_000)
        return SyncPushResponse(
            userId: "mock-user",
            upsertedCount: request.charts.count,
            totalCount: request.charts.count
        )
    }

    /// TASK-32.7:Mock 替换上报——回与请求一致的响应(不记调用:替换上报在后台跑,
    /// 断言走测试替身 `ChartReplacementTestDoubles` 的录制客户端)。
    func syncReplace(request: SyncReplaceRequest) async throws -> SyncReplaceResponse {
        AppLogger.networking.debug(
            "mock.syncReplace 调起 old=\(request.oldHash.prefix(8), privacy: .public) new=\(request.newHash.prefix(8), privacy: .public)")
        try? await Task.sleep(nanoseconds: 100_000_000)
        return SyncReplaceResponse(
            userId: "mock-user",
            oldHash: request.oldHash,
            newHash: request.newHash,
            replacedAt: SyncDateFormatter.format(.now)
        )
    }

    // S4c:问事作答(计费/防刷/缓存全在服务端;客户端只传问题与上下文)
    /// =0 抛 402 ASK_CREDITS_REQUIRED(与真后端同一 code,问事窗 402 →
    /// 内嵌购买卡片的分型链路在 mock 走查下同样可验)。
    func dailyAsk(request: DailyAskRequest) async throws -> DailyAskResponse {
        AppLogger.networking.debug("mock.dailyAsk 调起 question=\(request.question.prefix(20), privacy: .public) history=\(request.history.count, privacy: .public)")
        recordLock.lock()
        _recordedDailyAskRequests.append(request)
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 300_000_000)
        if let dailyAskResponder {
            return try dailyAskResponder(request)
        }
        recordLock.lock()
        let exhausted = _mockAskBalance <= 0
        // TASK-12:与后端同构——试用先扣(总余额恒随扣),归因按本次实扣来源
        var chargedFrom = "purchased"
        if !exhausted {
            if _mockAskTrialBalance >= 1 {
                _mockAskTrialBalance -= 1
                chargedFrom = "trial"
            }
            _mockAskBalance -= 1
        }
        let balance = _mockAskBalance
        recordLock.unlock()
        if exhausted {
            throw APIError.backendError(
                code: "ASK_CREDITS_REQUIRED",
                message: "问事次数已用完",
                requestId: "mock-ask"
            )
        }
        return DailyAskResponse(
            answer: "宜先静后动:上午稳住手头事，午后看准再开口。此为脚手架阶段 Mock 文本，正式作答由后端 AI provider 生成。",
            followUps: ["几点开口最稳?", "对方不让步怎么办?"],
            cached: false,
            balance: balance,
            chargedFrom: chargedFrom
        )
    }

    /// S4c:mock 问事余额(默认返回内部 mock 钱包当前值;首查铸造语义
    /// 不在 mock 里模拟——mock 钱包初始即 3)。
    func askBalance(userLocalId: String, deviceToken: String?) async throws -> AskBalanceResponse {
        AppLogger.networking.debug("mock.askBalance 调起 user=\(userLocalId.prefix(8), privacy: .public) deviceToken=\(deviceToken != nil, privacy: .public)")
        recordLock.lock()
        _recordedAskBalanceCalls.append(
            RecordedAskBalanceCall(userLocalId: userLocalId, deviceToken: deviceToken))
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 100_000_000)
        if let askBalanceResponder {
            return try askBalanceResponder(userLocalId, deviceToken)
        }
        recordLock.lock(); defer { recordLock.unlock() }
        return AskBalanceResponse(balance: _mockAskBalance)
    }

    /// 章末反馈(2026-11-15):默认恒成功(反馈尽力而为,mock 不模拟失败面)。
    func chapterFeedback(request: ChapterFeedbackRequest) async throws -> ChapterFeedbackResponse {
        AppLogger.networking.debug(
            "mock.chapterFeedback 调起 module=\(request.module, privacy: .public) verdict=\(request.verdict.rawValue, privacy: .public)")
        recordLock.lock()
        _recordedChapterFeedbackRequests.append(request)
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 100_000_000)
        return ChapterFeedbackResponse(status: "ok")
    }

    /// S4c:mock 次数包赎回(默认 +15 幂等入账:同 tx 重放 credits=0,
    /// 对齐后端 ask_purchases 幂等语义)。
    func askRedeem(request: AskRedeemRequest) async throws -> AskRedeemResponse {
        AppLogger.networking.debug("mock.askRedeem 调起 tx=\(request.transactionId, privacy: .public) product=\(request.productId, privacy: .public)")
        recordLock.lock()
        _recordedAskRedeemRequests.append(request)
        recordLock.unlock()
        try? await Task.sleep(nanoseconds: 200_000_000)
        if let askRedeemResponder {
            return try askRedeemResponder(request)
        }
        recordLock.lock()
        let isFirst = !_redeemedMockTxIds.contains(request.transactionId)
        if isFirst {
            _redeemedMockTxIds.insert(request.transactionId)
            _mockAskBalance += 15
        }
        let balance = _mockAskBalance
        recordLock.unlock()
        return AskRedeemResponse(
            credits: isFirst ? 15 : 0,
            balance: balance,
            transactionId: request.transactionId,
            purchasedAt: "2026-10-26T00:00:00Z"
        )
    }

    /// mock helper:裸钟面字符串 → Date(设备时区解释;仅 mock 展示,
    /// 真实钟面→绝对时刻解释在后端 zoneinfo,S02 契约)。
    private static func mockWallDate(_ wall: String) -> Date? {
        let fmt = DateFormatter()
        fmt.locale = Locale(identifier: "en_US_POSIX")
        fmt.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return fmt.date(from: wall)
    }

    /// S03 起 throws:钟面字符串解析失败显式抛错(错误显式传播),不再 `?? .now` 静默兜底——
    /// birthDate Optional 化后字符串由 VM combinedBirthDate 保证非空合成,解析失败=上游 bug,须暴露。
    private static func mockBaziResponse(for req: BaziCalculateRequest) throws -> BaziResponse {
        let pillar = PillarDTO(
            ganZhi: "甲子", gan: "甲", zhi: "子",
            ganElement: "wood", zhiElement: "water",
            hideGan: ["癸"], shishenGan: "比肩", shishenZhi: ["正印"],
            nayin: "海中金", dishi: "沐浴", xunkong: "戌亥"
        )
        let pillars = PillarsDTO(year: pillar, month: pillar, day: pillar, hour: pillar)
        let ganzhi = GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金")
        let balance = ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3)
        let calcRule = CalcRuleSnapshotDTO(
            library: "lunar_python", sect: 1, ziHourRule: req.ziHourRule,
            trueSolarLongitude: req.longitude, trueSolarOffsetMinutes: -14.4,
            schemaVersion: 1, birthTimezone: req.timezone,
            // S04 契约镜像:后端 calc_rule_snapshot 恒回 hour_known,mock 同步回显
            hourKnown: req.hourKnown
        )
        // mock 真太阳时 = 钟面字符串解析回 Date(naive → 设备时区解释,仅 mock 展示用);
        // 解析失败显式抛错(错误显式传播,禁止 .now 静默兜底)
        guard let mockSolarDate = Self.mockWallDate(req.birthDatetime) else {
            throw UserFacingError.generic(message: "mock 真太阳时解析失败(钟面字符串非法): \(req.birthDatetime)")
        }
        // contentHash 用确定性输入拼 itself(String.hashValue 每进程随机种子,跨启动会变)
        return BaziResponse(
            contentHash: "mock_\(req.birthDatetime)_\(req.timezone)_\(req.longitude)",
            trueSolarTime: mockSolarDate,
            trueSolarOffsetMinutes: -14.4,
            utcOffsetSeconds: req.utcOffsetSeconds ?? 28800,
            pillars: pillars,
            mingGong: ganzhi, shenGong: ganzhi, taiYuan: ganzhi,
            elementBalance: balance,
            favorableElements: ["木", "水"], unfavorableElements: ["土"],
            dayMasterStrength: "balanced", tiaoshouApplied: false,
            xijiMethod: "扶抑+调候", patternHint: nil,
            shensha: [],
            luckPillars: [LuckPillarDTO(ganZhi: "甲子", startYear: 1990, endYear: 1999, startAge: 1, endAge: 10)],
            // currentYearPillar 非空(对齐后端语义 + buildV1ChartJSON 的
            // missingCurrentYear 守卫;v1 链 M0-M7 每章都走这个 guard)
            currentLuckPillar: nil, currentYearPillar: "甲子",
            currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: calcRule,
            boundaryWarning: nil,
            yearBranchZodiac: "Rat",  // mock 主盘 pillar.zhi=子 → Rat(对齐 mock 数据)
            yearBranchFriends: ["Ox", "Dragon", "Monkey"],  // 子:六合丑 + 三合申辰
            yearBranchClash: "Horse",  // 子午冲
            // meta 块(2026-09-08 补):真实后端 Stage 1+ 恒回 meta;v1 链每章
            // chart 镜像构建首行 guard meta——此前 mock 缺
            // meta,深度解析自动链在 mock 环境全链 missingMetaBlock 抛错
            meta: MetaBlockDTO(
                locale: "zh-CN",
                gender: req.gender,
                birthLocal: req.birthDatetime,
                trueSolarTime: req.birthDatetime,  // mock 不做真太阳时换算,直接回显钟面
                lateZishiRule: "day_change_at_23",  // 对齐产品默认 zi_next_day(23:00 换日)
                solarTermBoundary: "立夏后"  // mock 占位;真实值由后端节气比对产出
            ),
            // 节点句示意(2026-10-19):mock 四柱全甲子(日支子→午年冲),
            // 2014 甲午冲日支为形状保真示例;真实值由后端规则引擎按盘选出
            pastNode: PastNodeDTO(kind: "chong_day_zhi", year: 2014, age: 30),
            // T2 保真:后端 hour_known=true 恒回对照柱;mock 四柱全甲子 → 柱全同,
            // 页头对照说明区零行(与 mock 不做真太阳时换算的口径一致)
            clockTimePillars: req.hourKnown
                ? ["year": "甲子", "month": "甲子", "day": "甲子", "hour": "甲子"]
                : nil
        )
    }

    /// 合盘 mock:模式 A 不返 personBChart(B 从本地存档渲染);模式 B 返 personBChart(后端现排)。
    /// 双盘定性评估固定为「互补佳 / 同气 / 六合 / 无冲无刑」,3 年流年同步表固定。
    /// S03 起 throws:personB 钟面解析失败显式抛错(对齐 mockBaziResponse,禁止 .now 静默兜底)。
    private static func mockCompatibilityResponse(
        for req: CompatibilityRequest
    ) throws -> CompatibilityResponse {
        let calcRule = CalcRuleSnapshotDTO(
            library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
            trueSolarLongitude: 116.4, trueSolarOffsetMinutes: -14.4, schemaVersion: 1
        )

        // 模式 B:构造一个独立的 B 盘响应(供客户端隐式落地 + UI 渲染)
        let personBChart: BaziResponse?
        if let personB = req.personB {
            // 钟面字符串解析失败显式抛错(错误显式传播,禁止 .now 静默兜底)
            guard let personBSolarTime = Self.mockWallDate(personB.birthDatetime) else {
                throw UserFacingError.generic(message: "mock 合盘 B 盘真太阳时解析失败(钟面字符串非法): \(personB.birthDatetime)")
            }
            let pillar = PillarDTO(
                ganZhi: "丙午", gan: "丙", zhi: "午",
                ganElement: "fire", zhiElement: "fire",
                hideGan: ["丁", "己"], shishenGan: "食神", shishenZhi: ["劫财", "伤官"],
                nayin: "天河水", dishi: "帝旺", xunkong: "寅卯"
            )
            let pillars = PillarsDTO(year: pillar, month: pillar, day: pillar, hour: pillar)
            let ganzhi = GanZhiNaYinDTO(ganZhi: "丙午", nayin: "天河水")
            let balance = ElementBalanceDTO(wood: 1, fire: 3, earth: 1, metal: 1, water: 2)
            personBChart = BaziResponse(
                contentHash: "mock_b_\(req.personB?.birthDatetime ?? "nil")_\(req.personB?.timezone ?? "")",
                trueSolarTime: personBSolarTime,
                trueSolarOffsetMinutes: -14.4,
                utcOffsetSeconds: req.personB?.utcOffsetSeconds ?? 28800,
                pillars: pillars,
                mingGong: ganzhi, shenGong: ganzhi, taiYuan: ganzhi,
                elementBalance: balance,
                favorableElements: ["火", "土"], unfavorableElements: ["水"],
                dayMasterStrength: "strong", tiaoshouApplied: false,
                xijiMethod: "扶抑", patternHint: nil,
                shensha: [],
                luckPillars: [LuckPillarDTO(ganZhi: "丙午", startYear: 2000, endYear: 2009, startAge: 10, endAge: 19)],
                currentLuckPillar: nil, currentYearPillar: nil, currentDayPillar: nil, currentHourPillar: nil,
                calcRuleSnapshot: calcRule,
                boundaryWarning: nil,
                yearBranchZodiac: "Horse",  // mock B 盘 pillar.zhi=午 → Horse(对齐 mock 数据)
                yearBranchFriends: ["Goat", "Tiger", "Dog"],  // 午:六合未 + 三合寅戌
                yearBranchClash: "Rat"  // 子午冲
            )
        } else {
            personBChart = nil
        }

        let assessment = QualitativeAssessmentDTO(
            fiveElements: "互补佳",
            dayMasterRelation: "同气",
            zodiacMatch: "六合",
            branchHarmony: "无冲无刑"
        )

        let currentYear = Calendar.current.component(.year, from: .now)
        let yearPillars = ["丙午", "丁未", "戊申"]  // mock 固定值,格式同后端「甲子运 丙午年」
        let synced: [SyncedFortuneDTO] = (0..<3).map { offset in
            SyncedFortuneDTO(
                year: currentYear + offset,
                personA: "甲子运 \(yearPillars[offset])年",
                personB: "丙午运 \(yearPillars[offset])年",
                sync: offset == 0 ? "同步走强" : (offset == 1 ? "运势分化" : "难以定性")
            )
        }

        // 合盘 hash:简单用 personAHash + (personBHash ?? personB?.birthDatetime) + context 拼接
        let bKey = req.personBHash ?? "tmp_\(req.personB?.birthDatetime ?? "nil")"
        let compatibilityHash = "mock_compat_\(req.personAHash)_\(bKey)_\(req.context)"

        return CompatibilityResponse(
            compatibilityHash: compatibilityHash,
            personAChart: nil,
            personBChart: personBChart,
            qualitativeAssessment: assessment,
            syncedFortune: synced,
            calcRuleSnapshot: calcRule,
            // 镜像后端当前 COMPATIBILITY_RULE_VERSION(mock 保真:快照重算
            // 门控在 mock 链路下同样工作)
            ruleVersion: CompatibilitySnapshotStore.expectedEngineRuleVersion
        )
    }

    /// 每日运势 mock:生成 12 时辰固定数据 + 当日柱。
    /// 用 Calendar 算 target_date 对应的日柱(避免依赖后端 mock 数据完整)。
    private static func mockDailyFortuneResponse(
        for req: DailyFortuneRequest
    ) -> DailyFortuneResponse {
        let dayStem = "甲"
        let dayBranch = "子"
        let dayPillar = "\(dayStem)\(dayBranch)"

        let hourNames = ["子", "丑", "寅", "卯", "辰", "巳",
                          "午", "未", "申", "酉", "戌", "亥"]
        let timeRanges = ["23:00-01:00", "01:00-03:00", "03:00-05:00",
                           "05:00-07:00", "07:00-09:00", "09:00-11:00",
                           "11:00-13:00", "13:00-15:00", "15:00-17:00",
                           "17:00-19:00", "19:00-21:00", "21:00-23:00"]
        let relations = ["比肩", "劫财", "食神", "伤官", "偏财", "正财",
                          "七杀", "正官", "偏印", "正印", "比肩", "劫财"]
        let stems = ["甲", "乙", "丙", "丁", "戊", "己",
                      "庚", "辛", "壬", "癸", "甲", "乙"]

        let hourPillars: [HourPillarDTO] = (0..<12).map { idx in
            HourPillarDTO(
                hour: hourNames[idx],
                timeRange: timeRanges[idx],
                pillar: "\(stems[idx])\(hourNames[idx])",
                relation: relations[idx],
                chong: nil,
                chongTargets: [],
            )
        }

        let tomorrow = TomorrowPreviewDTO(
            dayPillar: "乙丑", dayRelation: "劫财", dayChong: nil,
        )
        let calcRule = CalcRuleSnapshotDTO(
            library: "lunar_python 1.4.8 (mock)", sect: 1,
            ziHourRule: "client_decided",
            trueSolarLongitude: 0, trueSolarOffsetMinutes: 0,
            schemaVersion: 1,
        )
        return DailyFortuneResponse(
            dayPillar: dayPillar,
            dayRelationToDayMaster: "比肩",
            dayChong: "午",
            dayChongTargets: [],
            hourPillars: hourPillars,
            currentHourIndex: nil,
            // S6 今日信号(mock 保真,2026-10-01 review 补齐):主 mock 盘喜忌 =
            // 喜[木,水]/忌[土],mock 流日柱甲子(甲=木/子=水)→ 与真引擎
            // `_day_signal` 同口径的自洽信号 = 木↑ 水↑;缺省 nil 会让 mock 模式
            // 信号区走「老后端」隐藏路径,今日信号在预览/脚手架里不可见。
            dayElements: DayElementsDTO(stemElement: "木", branchElement: "水"),
            daySignal: [
                DaySignalItemDTO(element: "木", direction: "up"),
                DaySignalItemDTO(element: "水", direction: "up"),
            ],
            // 今日五行力量(2026-11-21 改版补齐,mock 保真):与 mock 流日柱
            // 甲子(甲=木/子=水)及 daySignal 木↑水↑ 自洽——子水当令 100、
            // 甲木透干 78;数值沿用 2026-11-21 设计稿 11-merged.html(现由五行细条
            // TodayElementBarsSection 呈现),缺省 nil 会让今日五行细条在 mock 模式
            // (预览/脚手架)走「老后端」隐藏路径不可见。
            dayElementStrength: ["木": 78, "火": 35, "土": 52, "金": 64, "水": 100],
            lunarDate: "六月廿八(mock)",
            huangliYi: ["祭祀", "祈福", "求嗣", "开光"],
            huangliJi: ["嫁娶", "栽种"],
            tomorrowPreview: tomorrow,
            calcRuleSnapshot: calcRule,
        )
    }
}
