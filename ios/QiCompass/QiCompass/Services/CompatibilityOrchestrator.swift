import Foundation

/// 合盘编排器:组合 apiClient + compatibilityStore + chartStore + interpretStore + counter。
///
/// 分两阶段(决策 §D9 AI 失败隔离):
/// - 阶段 1 `runDeterministic`:构造请求 → POST /api/bazi/compatibility →
///   模式 B 隐式落地 B 盘 ChartSnapshot(无 UserSnapshotLink)→ upsert CompatibilitySnapshot
/// - 阶段 2 `runInterpretation`:禁词预检 / 缓存查询 → 次数检查 →
///   POST /api/interpret → **禁词扫描**(命中即拦截 + 日志 + 抛错,不展示原文)→
///   写 InterpretationCache + 更新 CompatibilitySnapshot.interpretation
///
/// 关键解耦:
/// - 定性评估成功 ≠ AI 成功;AI 子状态独立 error,不影响 ready
/// - 命中后端缓存 cached=True → refund;失败 → refund
/// - 禁词拦截显式失败(D10):不做正则替换,直接抛错让 UI 进入 error 态
@MainActor
final class CompatibilityOrchestrator {
    private let apiClient: APIClient
    private let compatibilityStore: CompatibilitySnapshotStore
    private let chartStore: ChartSnapshotStore
    private let interpretStore: InterpretationCacheStore
    private let counter: DailyReadCounter
    private let interpretationReader: CachedInterpretationReader

    init(
        apiClient: APIClient,
        compatibilityStore: CompatibilitySnapshotStore,
        chartStore: ChartSnapshotStore,
        interpretStore: InterpretationCacheStore,
        counter: DailyReadCounter,
        interpretationReader: CachedInterpretationReader
    ) {
        self.apiClient = apiClient
        self.compatibilityStore = compatibilityStore
        self.chartStore = chartStore
        self.interpretStore = interpretStore
        self.counter = counter
        self.interpretationReader = interpretationReader
    }

    /// 存档 decode 入口(合盘组 chart_payload 前统一经此);decode 失败上抛。
    func decodeChartResponse(snapshot: ChartSnapshot) throws -> BaziResponse {
        try chartStore.decodeResponse(from: snapshot)
    }

    // MARK: - 阶段 1:确定性合盘

    /// 调用 /api/bazi/compatibility 并 upsert CompatibilitySnapshot。
    ///
    /// - Parameters:
    ///   - request:已构造的 CompatibilityRequest(模式 A 或 B)
    ///   - personAHash:A 盘 contentHash(UI 顺序记录用)
    ///   - bChartSnapshotForUI:模式 A 传 B 的 ChartSnapshot(用于 UI 渲染);模式 B 传 nil,
    ///     此方法会用后端返回的 personBChart 隐式落地后回填
    /// - Returns:(response, personBHashFinal, bChartSnapshot)
    ///   - personBHashFinal:模式 A = request.personBHash;模式 B = 隐式落地后的 B contentHash
    ///   - bChartSnapshot:B 盘快照(模式 A 是已有的;模式 B 是新隐式落地的)
    func runDeterministic(
        request: CompatibilityRequest,
        personAHash: String
    ) async throws -> DeterministicResult {
        AppLogger.app.info(
            "compat.start a_hash=\(personAHash, privacy: .public) b_mode=\(request.personBHash == nil ? "B" : "A", privacy: .public) context=\(request.context, privacy: .public)"
        )

        let response = try await AppLogger.measure(
            AppLogger.networking,
            operation: "compatibility",
            context: [
                "a_hash": personAHash,
                "b_mode": request.personBHash == nil ? "B" : "A",
                "context": request.context,
            ]
        ) {
            try await self.apiClient.compatibility(request: request)
        }

        // 模式 B:把后端返回的 person_b_chart 隐式落地为 ChartSnapshot(无 UserSnapshotLink)
        var personBHashFinal: String
        if let bModeBHash = request.personBHash {
            // 模式 A:B hash 来自请求
            personBHashFinal = bModeBHash
        } else if let bResponse = response.personBChart {
            // 模式 B:隐式落地。后端 model_validator 已强制 mode B 下 person_b 非空,
            // 此处用 guard 显式解包,违反 invariant 即抛错(不静默用默认 gender/ziHourRule)。
            guard let personB = request.personB else {
                AppLogger.app.error(
                    "compat.mode_b_missing_person_b_input a_hash=\(personAHash, privacy: .public)"
                )
                throw CompatibilityError.modeBMissingPersonBInput
            }
            personBHashFinal = bResponse.contentHash
            // S04:PersonBInput 已迁 S02 契约(裸钟面+timezone+物理真值),直传存档。
            // D2(TASK-32.7):名单里已解析过的对方带着偏移来,存档请求同样带上
            let bRequest = BaziCalculateRequest.archiveRequest(for: personB)
            _ = try chartStore.upsert(response: bResponse, request: bRequest)
            AppLogger.persistence.info(
                "op=compatibility.bImplicitArchive b_content_hash=\(bResponse.contentHash, privacy: .public) user_link=false"
            )
        } else {
            // 不该发生:模式 B 必返 person_b_chart。显式抛错不静默。
            AppLogger.app.error(
                "compat.mode_b_missing_person_b_chart a_hash=\(personAHash, privacy: .public)"
            )
            throw CompatibilityError.modeBMissingPersonBChart
        }

        // upsert CompatibilitySnapshot(personAHash/personBHash 保留 UI 顺序)
        let upsertResult = try compatibilityStore.upsertQualitative(
            response: response,
            personAHash: personAHash,
            personBHash: personBHashFinal,
            context: request.context
        )

        AppLogger.app.info(
            "compat.ok compatibility_hash=\(response.compatibilityHash, privacy: .public) b_hash=\(personBHashFinal, privacy: .public) created=\(upsertResult.isNew)"
        )

        return DeterministicResult(
            response: response,
            personAHash: personAHash,
            personBHash: personBHashFinal,
            isSnapshotNew: upsertResult.isNew
        )
    }

    struct DeterministicResult {
        let response: CompatibilityResponse
        let personAHash: String
        let personBHash: String
        let isSnapshotNew: Bool
    }

    // MARK: - 阶段 2:AI 合盘解读

    /// AI 合盘解读:本地 24h 缓存查询 → 次数检查 → POST /api/interpret → 禁词扫描 → 缓存写入。
    ///
    /// 禁词扫描(D10):命中即拦截,**不展示原文**,抛 `CompatibilityError.forbiddenWordsHit`,
    /// 由 VM 转 interpretState = .failed。AI 失败不影响已成功的定性结果。
    ///
    /// - Parameter birthA/birthB: 两盘出生信息(与 /api/bazi/calculate 同一输入,
    ///   D4 B1:prompt context 由服务端重算组装——定性评估 / 流年同步由引擎确定性
    ///   算出,客户端不再随请求发送;重算 compatibility_hash 不等 → 后端 422)
    /// - Parameter context: 合盘语境(general / marriage / business)
    /// - Parameter module: `compatibility_free` / `compatibility_paid`(必填,VM 按
    ///   entitlement 状态传入;后端已不接受旧 alias `compatibility`)
    /// - Parameter nameA/nameB: 两人称呼(2026-09-27 A/B 代号修复,A 恒「你/you」,
    ///   B 为对方 alias/兜底名;随请求发给服务端组装 prompt,供后端 v4 模板称呼全文)
    /// - Parameter quotaExempt: STALE_SOURCE 降级重生成豁免——语言切换引起,非用户
    ///   过错(与深度解析同口径);豁免路径无消费故同样跳过 refund(退未消费的额度
    ///   = 白送配额)。
    /// - Parameter forPaidReader: 只由 `freeChaptersForPaidReader` 传 true——给已付费的
    ///   读者补免费前两章:不覆写 `CompatibilitySnapshot.interpretation`(那里存的是
    ///   付费正文),也不计 `free_chapters_generated` 漏斗事件。
    func runInterpretation(
        compatibilityHash: String,
        birthA: BaziCalculateRequest,
        birthB: BaziCalculateRequest,
        context: String,
        nameA: String,
        nameB: String,
        module: String,
        quotaExempt: Bool = false,
        forPaidReader: Bool = false
    ) async throws -> InterpretResponse {
        // 规则 2:函数入口日志
        AppLogger.app.info("compat.runInterpretation.start compatibilityHash=\(compatibilityHash, privacy: .public) context=\(context, privacy: .public) module=\(module, privacy: .public)")

        // 1. 查本地 24h AI 缓存(命中不消耗次数)
        if let cached = try await interpretationReader.read(
            contentHash: compatibilityHash,
            module: module,
            maxAge: 24 * 3600
        ) {
            // reader 契约:命中行的 provider/model 必与当前 identity 严格匹配且非 legacy nil
            // (InterpretationCacheStore.getLatest 用 `==` 过滤,legacy nil 行被排除)。
            // SwiftData schema 保留 Optional 是为兼容旧迁移行,逻辑上此处不会命中 nil;
            // 若 nil 出现说明 reader 契约被破坏,降级空串避免崩溃,但日志已可定位。
            let provider = cached.provider ?? ""
            let model = cached.model ?? ""
            // 二次禁词扫描(防止老缓存被污染)
            let hits = ForbiddenWords.scan(cached.interpretation)
            if !hits.isEmpty {
                AppLogger.app.error(
                    "compat.interpret.cache_forbidden compatibility_hash=\(compatibilityHash, privacy: .public) hits=\(hits.joined(separator: ","), privacy: .public)"
                )
                throw CompatibilityError.forbiddenWordsHit(words: hits)
            }
            let resp = InterpretResponse(
                interpretation: cached.interpretation,
                promptVersion: cached.promptVersion,
                cached: true,
                generatedAt: cached.generatedAt,
                provider: provider,
                model: model,
                language: cached.language ?? AppLanguage.currentWire  // i18n:老缓存行 nil 视为当前 locale(对齐 Q13)
            )
            if !forPaidReader {
                try syncCompatibilityInterpretation(
                    cached.interpretation,
                    compatibilityHash: compatibilityHash,
                    source: "cache_hit",
                    provider: provider,
                    model: model
                )
            }
            AppLogger.app.info(
                "compat.interpret.cache_hit compatibility_hash=\(compatibilityHash, privacy: .public)"
            )
            return resp
        }

        // 2. 次数检查(全局池口径,方案 §D1;quotaExempt 见函数注释)。
        // 扣/退逻辑收口 InterpretQuotaLedger(2026-10-07 review:三 orchestrator
        // 手写同款已开始漂移——本函数禁词退款原写 !quotaExempt、cached/失败
        // 退款写 shouldRefundOnFailure,两种表述并存)。
        var ledger = InterpretQuotaLedger(
            counter: counter, module: module, hashForLog: compatibilityHash
        )
        try ledger.consume(quotaExempt: quotaExempt, logLabel: "compat.runInterpretation")

        do {
            // D4 B1:prompt context 由服务端从两盘出生信息重算组装(定性评估 / 流年同步
            // 由引擎确定性算出);compatibility_hash 须与后端重算结果相等(不等 422)
            let req = InterpretRequest(
                contentHash: compatibilityHash,
                module: module,
                birth: birthA,
                targetDate: nil,
                question: nil,
                // 2026-08-23:compatibility_paid 进后端 PAID_MODULES 后 user_local_id
                // 必填(entitlement 查询维度);免费 module 统一传无副作用,
                // 对齐 DeepAnalysisOrchestrator 的做法
                userLocalId: UserIdentity.userLocalId,
                birthB: birthB,
                compatContext: context,
                nameA: nameA,
                nameB: nameB
            )
            let resp = try await AppLogger.measure(
                AppLogger.networking,
                operation: "compatInterpret",
                context: [
                    "compatibility_hash": compatibilityHash,
                    "module": module,
                ]
            ) {
                try await self.apiClient.interpret(request: req)
            }
            // TASK-06:免费章生成成功(compat 免费链 = compatibility_free;给付费读者
            // 补前两章不算——那不是漏斗里「看到免费章」的人)
            if module == "compatibility_free", !forPaidReader {
                Analytics.freeChaptersGenerated(module: .compat)
            }

            // 3. 禁词扫描(D10 显式失败,不做替换)
            let hits = ForbiddenWords.scan(resp.interpretation)
            if !hits.isEmpty {
                AppLogger.app.error(
                    "compat.interpret.forbidden compatibility_hash=\(compatibilityHash, privacy: .public) context=\(context, privacy: .public) pv=\(resp.promptVersion) hits=\(hits.joined(separator: ","), privacy: .public)"
                )
                // refund(用户不应为后端 LLM 失控买单);quotaExempt 路径未消费
                // 不退——退未消费的额度 = 白送配额(与 cached 分支同款守卫;
                // 原两套表述 !quotaExempt / shouldRefundOnFailure 已收口账本)
                ledger.refundOnFailure()
                throw CompatibilityError.forbiddenWordsHit(words: hits)
            }

            AppLogger.app.info(
                "compat.interpret.ok compatibility_hash=\(compatibilityHash, privacy: .public) pv=\(resp.promptVersion) cached=\(resp.cached) words=\(resp.interpretation.count)"
            )

            // 4. 命中后端缓存 → refund(仅实际扣过才退;quotaExempt 路径
            // 没扣不退——退未消费的额度 = 白送配额)。后续失败不能再次
            // refund,避免双退款。与 Daily/Deep orchestrator 同款(账本收口)。
            ledger.settleCacheHit(cached: resp.cached)

            // 5. 写本地 24h AI 缓存。失败必须传导到 UI,避免返回假成功。
            do {
                try interpretStore.upsert(
                    contentHash: compatibilityHash,
                    module: module,
                    promptVersion: resp.promptVersion,
                    targetDate: nil,
                    // i18n(trilingual T1,2026-09-22):compatibility_free/paid 的 en
                    // 模板与翻译层已落地(后端 prompts/en/ + translate_context),
                    // 缓存改存 resp.language(后端实际渲染语言,事实源)——
                    // 否则 en 用户读按 currentWire="en" 查、写恒落 "zh",
                    // 24h 客户端缓存永不命中。alias `compatibility` 无 en 模板,
                    // en 请求在模板加载处 500,到不了此写入,不受影响。
                    language: resp.language,
                    provider: resp.provider,
                    model: resp.model,
                    interpretation: resp.interpretation,
                    generatedAt: resp.generatedAt
                )
            } catch {
                AppLogger.persistence.error(
                    "compat.interpret.cacheWrite_failed compatibility_hash=\(compatibilityHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
                throw error
            }

            // 6. 同步更新 CompatibilitySnapshot.interpretation(长期命书)。
            // 失败必须传导到 UI,避免本地状态与成功提示不一致。
            if !forPaidReader {
                try syncCompatibilityInterpretation(
                    resp.interpretation,
                    compatibilityHash: compatibilityHash,
                    source: "network",
                    provider: resp.provider,
                    model: resp.model
                )
            }

            return resp
        } catch let error as CompatibilityError {
            throw error
        } catch let error as DeepAnalysisError {
            throw error
        } catch {
            ledger.refundOnFailure()
            AppLogger.app.error(
                "compat.interpret.failed compatibility_hash=\(compatibilityHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            throw error
        }
    }

    /// 剩余次数(全局池,VM 用于 UI 展示)。
    func remainingReads() -> Int {
        counter.remaining()
    }

    /// 下次重置时间(本地午夜,达上限时用于倒计时)。
    func nextDailyReset() -> Date {
        counter.nextResetDate()
    }

    /// 查询本地 24h AI 缓存(现役写键 compatibility_paid / compatibility_free,先 paid 后
    /// free;2026-12-05 D1 拍板——此前读已退役的 alias 键 "compatibility",永远不命中,
    /// 瞬显等于没有,每次都靠自动起链「先扣次数再退还」兜底)。命中时同步长期
    /// CompatibilitySnapshot 后返回,并带上命中的 module 供 VM 按 entitlement 定层级。
    /// 用于阶段 1 完成后立即显示已缓存解读。
    ///
    /// `freeText` = 同一趟读到的免费行正文(没有 → nil):付费读者的页面除了后四章还要
    /// 前两章,两行本来就一起读,顺手带回,免得再为它多跑一趟 `/api/health`。
    ///
    /// 同步失败必须上抛给 VM 转成解读错误态,避免 UI 显示“缓存成功”但长期命书
    /// 没有实际落地。缓存读取本身(`interpretStore.getLatest`)失败也上抛。
    func cachedInterpretationIfFresh(
        compatibilityHash: String
    ) async throws -> (module: String, text: String, promptVersion: Int, freeText: String?)? {
        // readAll 单次批量(identity 只 resolve 一次);模块顺序即偏好序(paid 先)
        let hits = try await interpretationReader.readAll(
            contentHash: compatibilityHash,
            modules: ["compatibility_paid", "compatibility_free"],
            language: AppLanguage.currentWire,
            maxAge: 24 * 3600
        )
        let module = hits["compatibility_paid"] != nil ? "compatibility_paid" : "compatibility_free"
        guard let cached = hits[module] else {
            return nil
        }
        // reader 契约:provider/model 非 legacy nil(同上 cache_hit 分支)。降级空串仅为防崩溃。
        try syncCompatibilityInterpretation(
            cached.interpretation,
            compatibilityHash: compatibilityHash,
            source: "prefetch_cache",
            provider: cached.provider ?? "",
            model: cached.model ?? ""
        )
        return (
            module, cached.interpretation, cached.promptVersion,
            hits["compatibility_free"]?.interpretation
        )
    }

    /// 付费读者页面上的免费前两章(2026-12-25)。免费解读(前两章)与付费解读(后四章)
    /// 是两次独立生成、两行缓存,付费正文落地后前两章要靠这里取。
    ///
    /// 顺序:其它语言已有原文 → 翻过来(D10:切语言翻原文,不另写一份);否则正常生成
    /// (服务端多半有缓存)。两条路自己都先查当前语言的 24h 本地行,这里不重复查——
    /// 每查一次都是一趟 `/api/health`。不扣每日次数;其余两点见 `forPaidReader`。
    func freeChaptersForPaidReader(
        compatibilityHash: String,
        birthA: BaziCalculateRequest,
        birthB: BaziCalculateRequest,
        context: String,
        nameA: String,
        nameB: String
    ) async throws -> String {
        if let source = try await interpretationReader.readCrossLanguageByModulePriority(
            contentHash: compatibilityHash,
            modules: ["compatibility_free"],
            maxAge: 24 * 3600
        ) {
            do {
                return try await translateInterpretation(
                    compatibilityHash: compatibilityHash,
                    birthA: birthA,
                    birthB: birthB,
                    context: context,
                    nameA: nameA,
                    nameB: nameB,
                    module: "compatibility_free",
                    sourceLanguage: source.language,
                    sourcePromptVersion: source.row.promptVersion,
                    sourceInterpretation: source.row.interpretation,
                    forPaidReader: true
                ).interpretation
            } catch let error where APIError.isStaleSource(error) {
                // 原文版本过期:与主链(acceptTranslation)同口径,转正常生成
                AppLogger.app.warning(
                    "compat.freeForPaidReader.stale_source compatibility_hash=\(compatibilityHash, privacy: .public) source=\(source.language, privacy: .public) — 转正常生成"
                )
            }
        }
        return try await runInterpretation(
            compatibilityHash: compatibilityHash,
            birthA: birthA,
            birthB: birthB,
            context: context,
            nameA: nameA,
            nameB: nameB,
            module: "compatibility_free",
            quotaExempt: true,
            forPaidReader: true
        ).interpretation
    }

    // MARK: - 跨语言翻译(D10.4/D10.5,S7)

    /// 跨语言查 24h AI 缓存:当前语言 miss 时探测其它语言的既有解读。
    ///
    /// 探测 `compatibility_paid` / `compatibility_free` 两键(现役生成写键;
    /// alias `compatibility` 是老 App 兼容路径不投入),先 paid 后 free——与 VM 按
    /// entitlement 选 module 的顺序一致,命中的 module 即翻译请求该用的 module。
    ///
    /// 前置守卫:目标语言 free/paid 任一键已有行时**不跨语言**(返回 nil)——
    /// 历史背景:`cachedInterpretationIfFresh` 曾只读 legacy alias 键、看不到现役写键
    /// (D1,2026-12-05 起同读现役键),本守卫保留作纵深:跨语言探测不得越过当前
    /// 语言已有行。
    func cachedCrossLanguageInterpretationIfFresh(
        compatibilityHash: String
    ) async throws -> (module: String, language: String, text: String, promptVersion: Int)? {
        // readAll 单次批量(identity 只 resolve 一次;read 逐 module 各 resolve
        // 一次 = 多两次 health 网络往返)
        let currentLanguageModules = ["compatibility_paid", "compatibility_free"]
        let currentLanguageHits = try await interpretationReader.readAll(
            contentHash: compatibilityHash,
            modules: currentLanguageModules,
            language: AppLanguage.currentWire,
            maxAge: 24 * 3600
        )
        if !currentLanguageHits.isEmpty {
            AppLogger.app.info(
                "compat.crossLanguage.skip_current_language_hit compatibility_hash=\(compatibilityHash, privacy: .public)"
            )
            return nil
        }
        // 跨语言探测走模块优先批量版(paid 先于 free;identity 单次 resolve——
        // 2026-10-02 修复:此前逐模块调 readAllCrossLanguage,每次内部逐语言
        // 再各 resolve 一次 identity,一次 detail 打开最多 5 次 health 往返)
        if let hit = try await interpretationReader.readCrossLanguageByModulePriority(
            contentHash: compatibilityHash,
            modules: currentLanguageModules,
            maxAge: 24 * 3600
        ) {
            return (hit.module, hit.language, hit.row.interpretation, hit.row.promptVersion)
        }
        return nil
    }

    /// 翻译合盘解读(D10.4/D10.5):原文 → 目标语言,译文写入目标语言缓存键。
    ///
    /// 与 `runInterpretation` 共享请求构建口径(同一份 `InterpretRequest`
    /// (birth + birth_b + compat_context + 称呼),入参签名一致;D4 B1 起 context
    /// 由服务端组装)——D10.1 缓存键对齐:译文落键后
    /// 任何设备以目标语言正常生成都会命中。**不消耗每日次数**(D10.1 翻译
    /// 不另收费;本地 counter 是生成配额,翻译绕过,无 refund 语义)。
    /// 失败显式抛错:409 STALE_SOURCE(原文版本过期,走正常重新生成)/
    /// 503 保真校验失败(可重试),不回退原文、不静默改走生成。
    /// `forPaidReader` 同 `runInterpretation`。
    func translateInterpretation(
        compatibilityHash: String,
        birthA: BaziCalculateRequest,
        birthB: BaziCalculateRequest,
        context: String,
        nameA: String,
        nameB: String,
        module: String,
        sourceLanguage: String,
        sourcePromptVersion: Int,
        sourceInterpretation: String,
        forPaidReader: Bool = false
    ) async throws -> InterpretResponse {
        // 先查后译(D10.1):目标语言已有缓存(他设备生成/先前翻译)直接返回
        if let cached = try await interpretationReader.read(
            contentHash: compatibilityHash,
            module: module,
            maxAge: 24 * 3600
        ) {
            AppLogger.app.info(
                "compat.translate.cache_hit compatibility_hash=\(compatibilityHash, privacy: .public) module=\(module, privacy: .public)"
            )
            return InterpretResponse(
                interpretation: cached.interpretation,
                promptVersion: cached.promptVersion,
                cached: true,
                generatedAt: cached.generatedAt,
                provider: cached.provider ?? "",
                model: cached.model ?? "",
                language: cached.language ?? AppLanguage.currentWire
            )
        }

        // D4 B1:prompt context 由服务端从两盘出生信息重算组装(定性评估 / 流年同步
        // 由引擎确定性算出);compatibility_hash 须与后端重算结果相等(不等 422)
        let req = InterpretRequest(
            contentHash: compatibilityHash,
            module: module,
            birth: birthA,
            targetDate: nil,
            question: nil,
            userLocalId: UserIdentity.userLocalId,
            birthB: birthB,
            compatContext: context,
            nameA: nameA,
            nameB: nameB
        )
        let translateReq = TranslateRequest(
            base: req,
            sourceLanguage: sourceLanguage,
            sourcePromptVersion: sourcePromptVersion,
            sourceInterpretation: sourceInterpretation
        )
        AppLogger.app.info(
            "compat.translate.start compatibility_hash=\(compatibilityHash, privacy: .public) module=\(module, privacy: .public) source=\(sourceLanguage, privacy: .public)"
        )
        let resp = try await AppLogger.measure(
            AppLogger.networking,
            operation: "compatTranslate",
            context: [
                "compatibility_hash": compatibilityHash,
                "module": module,
            ]
        ) {
            try await self.apiClient.translate(request: translateReq)
        }

        // 禁词扫描(镜像 runInterpretation 第 3 步;后端同扫,纵深防御)
        let hits = ForbiddenWords.scan(resp.interpretation)
        if !hits.isEmpty {
            AppLogger.app.error(
                "compat.translate.forbidden compatibility_hash=\(compatibilityHash, privacy: .public) hits=\(hits.joined(separator: ","), privacy: .public)"
            )
            throw CompatibilityError.forbiddenWordsHit(words: hits)
        }

        // 写本地缓存(译文落目标语言键,与 runInterpretation 写入口径一致)
        try interpretStore.upsert(
            contentHash: compatibilityHash,
            module: module,
            promptVersion: resp.promptVersion,
            targetDate: nil,
            language: resp.language,
            provider: resp.provider,
            model: resp.model,
            interpretation: resp.interpretation,
            generatedAt: resp.generatedAt
        )
        if !forPaidReader {
            try syncCompatibilityInterpretation(
                resp.interpretation,
                compatibilityHash: compatibilityHash,
                source: "translate",
                provider: resp.provider,
                model: resp.model
            )
        }
        AppLogger.app.info(
            "compat.translate.ok compatibility_hash=\(compatibilityHash, privacy: .public) module=\(module, privacy: .public) source=\(sourceLanguage, privacy: .public) target=\(resp.language, privacy: .public)"
        )
        return resp
    }

    private func syncCompatibilityInterpretation(
        _ interpretation: String,
        compatibilityHash: String,
        source: String,
        provider: String,
        model: String
    ) throws {
        do {
            try compatibilityStore.updateInterpretation(
                interpretation,
                forCompatibilityHash: compatibilityHash,
                provider: provider,
                model: model
            )
        } catch {
            AppLogger.persistence.error(
                "compat.interpret.snapshotSync_failed compatibility_hash=\(compatibilityHash, privacy: .public) source=\(source, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            throw error
        }
    }

}

// MARK: - CompatibilityError

/// 合盘领域错误。
enum CompatibilityError: Error, LocalizedError {
    /// 模式 B 后端未返回 person_b_chart(理论不应发生)
    case modeBMissingPersonBChart
    /// 模式 B 请求构造时缺 person_b 字段(invariant 违反,后端 model_validator 应已拦截)
    case modeBMissingPersonBInput
    /// AI 解读包含禁词(D10 拦截)
    case forbiddenWordsHit(words: [String])

    /// errorDescription 是**用户可见文案**(2026-08-16:代码性错误不进 UI)。
    /// 「模式 B」等内部架构术语只进日志(orchestrator 各 throw 点已记
    /// compat.mode_b_missing_* 日志,含 a_hash)。
    var errorDescription: String? {
        switch self {
        case .modeBMissingPersonBChart:
            return String(localized: "合盘数据异常，请重试")
        case .modeBMissingPersonBInput:
            return String(localized: "合盘数据异常，请重试")
        case .forbiddenWordsHit:
            return String(localized: "解读包含不合规绝对结论，请重试")
        }
    }
}

// MARK: - ForbiddenWords(D10 禁忌词守卫)

/// 禁词集中管理(与本文件同住,演化时同步后端 ai/forbidden_words.py)。
///
/// 设计理由:**不做文本替换**,替换会掩盖 AI 故障,违反"错误显式传播"。
/// 命中即拦截 + 日志 + 错误态,定性卡片本身不含禁词风险。
enum ForbiddenWords {
    /// 禁词清单:绝对结论类。LLM 必须用"倾向 / 较易 / 较难"等模糊叙事。
    /// 简繁分别列(「必破财」繁体作「必破財」,简繁不同形),含「註定」台湾异写;
    /// 与后端 forbidden_words.py 保持同步。
    static let absoluteConclusions: [String] = [
        "必成", "必分", "必破财", "必定", "一定会", "一定不会",
        "必然", "绝对", "百分之百", "铁定", "注定",
        "一定會", "一定不會", "鐵定", "絕對", "必破財", "註定",
    ]

    /// D2(2026-11-22 拍板「上,先测误杀率」):英文绝对结论短语,整词匹配
    /// (大小写不敏感,空格弹性)——中文式子串匹配对英文会误杀("will" 命中
    /// "willing")。误杀率已实测:evalkit en 全量输出 + 本地缓存 0 命中 0 误杀。
    /// 与后端 forbidden_words.ABSOLUTE_ENGLISH_PHRASES 保持一致。
    static let absoluteEnglishPhrases: [String] = [
        "destined to", "doomed", "guaranteed to", "will definitely",
        "will certainly", "without a doubt", "100%",
    ]

    /// 否定写法不算绝对结论(与后端 forbidden_words.NEGATORS 保持一致):紧挨着禁词
    /// 前面是这些词时不算命中,同一个词在别处不带否定地出现照拦。此前只看字连没连
    /// 在一起,「未必分歧」命中「必分」,整篇解读被丢掉。
    static let negators: [String] = [
        "不", "未", "未必", "没", "没有", "无", "沒", "沒有", "無",
        "不是", "并非", "並非", "绝非", "絕非",
        "不代表", "不意味着", "不意味著", "不等于", "不等於", "不见得", "不見得",
    ]
    /// 「要不一定会吵」是「否则一定会」,不是否定
    private static let notANegation = "要不"
    /// 这几个词否定写法也不放行:宿命腔本身就要拦(「你们不是注定在一起的人」)
    static let neverExempt: Set<String> = ["注定", "註定", "destined to"]

    /// 英文否定(镜像 backend _EN_NEGATION):紧挨着短语,中间最多两个副词或 be / a。
    /// 静态正则编译失败理论不可达;失败则一律不放行(偏严)并留痕。
    private static let englishNegation: NSRegularExpression? = {
        let pattern = #"(?:(?:\b(?:not|never|cannot)|n['’]t)"#
            + #"|\b(?:nothing|nobody|none\s+of\s+(?:this|that|it|these)|no\s+[a-z]+)"#
            + #"(?:\s+(?:here|there))?\s+(?:is|are|was|were))"#
            + #"(?:\s+(?:necessarily|actually|really|automatically|always|be|a)){0,2}\s+$"#
        do {
            return try NSRegularExpression(pattern: pattern, options: [.caseInsensitive])
        } catch {
            AppLogger.app.error("ForbiddenWords.english_negation_compile_failed error=\(String(describing: error), privacy: .public)")
            return nil
        }
    }()

    private static func negatedChinese(_ before: Substring) -> Bool {
        negators.contains { before.hasSuffix($0) } && !before.hasSuffix(notANegation)
    }

    private static func negatedEnglish(_ before: Substring) -> Bool {
        guard let regex = englishNegation else { return false }
        let text = String(before)
        return regex.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil
    }

    /// word 在 text 里是否至少有一处不带否定(neverExempt 的词出现即算)。
    private static func occursUnnegated(
        _ word: String, in text: String, negations: [(Substring) -> Bool]
    ) -> Bool {
        var searchStart = text.startIndex
        while let found = text.range(of: word, range: searchStart..<text.endIndex) {
            let before = text[..<found.lowerBound]
            if neverExempt.contains(word) || !negations.contains(where: { $0(before) }) {
                return true
            }
            searchStart = text.index(after: found.lowerBound)
        }
        return false
    }

    /// 英文短语预编译匹配器(镜像 backend 模块级一次编译;静态词表编译失败
    /// 理论不可达,回退字面子串并留痕)。
    private enum EnglishMatcher {
        case regex(NSRegularExpression)
        case literal
    }
    private static let englishMatchers: [(phrase: String, matcher: EnglishMatcher)] =
        absoluteEnglishPhrases.map { phrase in
            if !phrase.contains(where: { $0.isLetter }) {
                return (phrase, .literal)
            }
            let chunks = phrase.split(separator: " ")
                .map { NSRegularExpression.escapedPattern(for: String($0)) }
            let pattern = "\\b" + chunks.joined(separator: "\\s+") + "\\b"
            if let regex = try? NSRegularExpression(
                pattern: pattern, options: [.caseInsensitive]) {
                return (phrase, .regex(regex))
            }
            AppLogger.app.error("ForbiddenWords.english_matcher_compile_failed phrase=\(phrase, privacy: .public)")
            return (phrase, .literal)
        }

    /// 扫描文本,返回所有命中禁词(去重保序)。
    /// 空列表 = 通过;非空 = 拦截。
    /// 中文词子串匹配,英文短语(D2)整词匹配(词边界防误杀);两者都放过紧挨着
    /// 否定词的那一处(见 negators)。
    static func scan(_ text: String) -> [String] {
        var hits: [String] = []
        for word in absoluteConclusions
        where occursUnnegated(word, in: text, negations: [negatedChinese]) {
            if !hits.contains(word) { hits.append(word) }
        }
        let range = NSRange(text.startIndex..., in: text)
        for (phrase, matcher) in englishMatchers where !hits.contains(phrase) {
            switch matcher {
            case .regex(let regex):
                let unnegated = regex.matches(in: text, range: range).contains { match in
                    guard let matched = Range(match.range, in: text) else { return true }
                    return neverExempt.contains(phrase)
                        || !negatedEnglish(text[..<matched.lowerBound])
                }
                if unnegated {
                    hits.append(phrase)
                }
            case .literal:
                // "100%" 中英文里都会出现,两套否定词都认
                if occursUnnegated(
                    phrase, in: text, negations: [negatedChinese, negatedEnglish]) {
                    hits.append(phrase)
                }
            }
        }
        return hits
    }
}
