import Foundation
import SwiftData

/// InterpretationCache SwiftData CRUD 封装(D2 客户端一级缓存 + i18n 第 8 维度 language)。
///
/// 缓存键:`(contentHash, module, promptVersion, language, targetDate, provider, model)`。
/// SwiftData 不支持复合 unique index,查询按 Predicate + Swift 侧过滤。
/// bazi_deep/compatibility 的 targetDate == nil;daily_fortune 带 targetDate。
///
/// i18n language 维度:
/// - 老缓存 `language == nil` 视为 "zh"(对齐 Q13 决策:v1 之前所有缓存都是中文)
/// - 新缓存必填 language;查询时 cache.language ?? "zh" 与目标 language 比较
///
/// 错误显式传播:fetch/save 失败直接 throw。
@MainActor
final class InterpretationCacheStore {
    private let context: ModelContext

    init(context: ModelContext) {
        self.context = context
    }

    /// 只查询当前 provider/model/language 的最新缓存;legacy nil 身份永不命中。
    /// language 参数:目标语言代码("zh" / "en")。nil 视为 "zh"(向后兼容老调用,
    /// 后续 Orchestrator/Reader 应传入 AppLanguage.current)。
    /// 版本维度(2026-10-08 外评 #4):identity.promptVersions 含该 module 的
    /// 服务端当前版本时,本地行**只认该版本**——prompt bump 后 24h 内的旧版行
    /// 不再命中(否则旧解读照常展示并被写进新合盘快照,bump 在客户端失防)。
    /// 版本未知(空表/老后端)不设过滤,维持旧行为;`max(by: promptVersion)`
    /// 在过滤后是同版本行集的稳定序,保留。
    /// includeStaleVersions(十四轮外评 #5):跨语言探测专用旁路——prompt bump
    /// 后旧语言原文行只在旧版本下,bump 当下既无可翻译的新版源,又因版本过滤
    /// 探测不到旧版源 → 切语言直落普通生成(扣次数/额度),设计的「翻译 →
    /// 409 STALE → quotaExempt 重生成」降级路径整条旁路。探测侧传 true 放行
    /// 旧版行;展示/回填路径(默认 false)维持只认当前版本的防毒口径。
    func getLatest(
        contentHash: String,
        module: String,
        targetDate: Date?,
        language: String? = nil,
        identity: AIIdentity,
        includeStaleVersions: Bool = false
    ) throws -> InterpretationCache? {
        let desc = FetchDescriptor<InterpretationCache>(
            predicate: #Predicate {
                $0.contentHash == contentHash && $0.module == module
            }
        )
        let results = try context.fetch(desc)
        let normalizedLanguage = language ?? "zh"
        let serverPromptVersion = identity.promptVersions[module]
        let hit = results
            .filter { cache in
                let targetMatches: Bool
                if targetDate == nil && cache.targetDate == nil {
                    targetMatches = true
                } else if let targetDate, let cachedDate = cache.targetDate {
                    targetMatches = targetDate == cachedDate
                } else {
                    targetMatches = false
                }
                // language 维度:nil 老缓存视为 "zh"(i18n Q13 决策)
                let cacheLanguage = cache.language ?? "zh"
                let languageMatches = cacheLanguage == normalizedLanguage
                // 版本维度:服务端已知当前版本时只认该版本(见函数注释);
                // includeStaleVersions 旁路只服务跨语言探测(旧版源行)
                let versionMatches: Bool
                if let current = serverPromptVersion,
                   !includeStaleVersions {
                    versionMatches = cache.promptVersion == current
                } else {
                    versionMatches = true
                }
                return targetMatches
                    && languageMatches
                    && versionMatches
                    && cache.provider == identity.provider
                    && cache.model == identity.model
            }
            .max(by: { $0.promptVersion < $1.promptVersion })
        // 规则 2:hit/miss 业务分支日志
        AppLogger.persistence.info("op=interpretationCache.getLatest hash=\(contentHash, privacy: .public) module=\(module, privacy: .public) language=\(normalizedLanguage, privacy: .public) hit=\(hit != nil, privacy: .public) pv=\(hit?.promptVersion ?? -1)")
        return hit
    }

    /// 删除单条缓存行(中毒缓存自愈,2026-10-01)。
    ///
    /// 调用方是读缓存唯一入口 CachedInterpretationReader:V1 模块(M0-M7)命中行
    /// 过不了渲染层 JSON 校验(契约破坏,如 max_tokens 截断的半截 JSON)时删行,
    /// 让调用方按 miss 落穿重新生成——镜像后端 `_invalidate_poisoned_cache` 语义。
    /// 行必须来自本 store 的 context(getLatest/upsert 产物)。
    /// 错误显式传播:删除/保存失败直接 throw,不静默吞。
    func delete(_ cache: InterpretationCache) throws {
        // 先取字段再 delete:@Model 实例删除后访问属性行为未定义
        let contentHash = cache.contentHash
        let module = cache.module
        let promptVersion = cache.promptVersion
        context.delete(cache)
        try context.save()
        AppLogger.persistence.warning(
            "op=interpretationCache.poisonedPurge hash=\(contentHash, privacy: .public) module=\(module, privacy: .public) pv=\(promptVersion) — 命中行过不了渲染层校验，删行落穿重新生成"
        )
    }

    /// upsert:同完整缓存键存在则更新 interpretation/generatedAt,不存在则新建。
    /// targetDate 用 nil-safe 比较(SwiftData #Predicate 对 Optional == Optional 不稳定,改 Swift 侧过滤)。
    /// language 参数:目标语言代码("zh" / "en")。nil 视为 "zh"(向后兼容老调用,
    /// 后续 Orchestrator 应传入 response.language 或 AppLanguage.current)。
    func upsert(
        contentHash: String,
        module: String,
        promptVersion: Int,
        targetDate: Date?,
        language: String? = nil,
        provider: String,
        model: String,
        interpretation: String,
        generatedAt: Date
    ) throws {
        let normalizedProvider = provider.trimmingCharacters(in: .whitespacesAndNewlines)
        let normalizedModel = model.trimmingCharacters(in: .whitespacesAndNewlines)
        guard ["anthropic", "openai"].contains(normalizedProvider),
              !normalizedModel.isEmpty else {
            throw AIIdentityError.invalidHealthIdentity(
                provider: provider,
                model: model
            )
        }
        let normalizedLanguage = language ?? "zh"
        let desc = FetchDescriptor<InterpretationCache>(
            predicate: #Predicate {
                $0.contentHash == contentHash
                && $0.module == module
                && $0.promptVersion == promptVersion
            }
        )
        let candidates = try context.fetch(desc)
        let existing = candidates.first { cache in
            guard cache.provider == normalizedProvider,
                  cache.model == normalizedModel else { return false }
            // language 维度:nil 老缓存视为 "zh"
            let cacheLanguage = cache.language ?? "zh"
            guard cacheLanguage == normalizedLanguage else { return false }
            if targetDate == nil && cache.targetDate == nil { return true }
            if let td = targetDate, let cd = cache.targetDate { return td == cd }
            return false
        }

        if let cache = existing {
            cache.interpretation = interpretation
            cache.generatedAt = generatedAt
            cache.provider = normalizedProvider
            cache.model = normalizedModel
            cache.language = normalizedLanguage
        } else {
            let cache = InterpretationCache(
                contentHash: contentHash,
                module: module,
                promptVersion: promptVersion,
                language: normalizedLanguage,
                targetDate: targetDate,
                provider: normalizedProvider,
                model: normalizedModel,
                interpretation: interpretation,
                generatedAt: generatedAt
            )
            context.insert(cache)
        }
        try context.save()
        AppLogger.persistence.info(
            "op=interpretationCache.upsert hash=\(contentHash, privacy: .public) module=\(module, privacy: .public) pv=\(promptVersion) language=\(normalizedLanguage, privacy: .public) provider=\(normalizedProvider, privacy: .public) model=\(normalizedModel, privacy: .public) targetDate=\(targetDate.map { String(describing: $0) } ?? "nil", privacy: .public)"
        )
    }

    // MARK: - 替换本机命盘(TASK-32.7)

    /// 该盘的章节数解读行数(引用计数;丢弃未被引用的新盘时用,TASK-32.8)。
    /// 错误显式传播:fetch 失败直接 throw。
    func count(contentHash: String) throws -> Int {
        let hash = contentHash
        return try context.fetch(FetchDescriptor<InterpretationCache>(
            predicate: #Predicate { $0.contentHash == hash })).count
    }

    /// 删除某张盘在本机的**全部**解读缓存(章节 M0–M7 与每日解读,不分版本 / 语言 /
    /// 模型身份)。用户改出生信息 / 补时辰换新盘后,旧盘在 App 里已没有入口,留着
    /// 也看不到——换盘时一并清掉(拍板「改绑 · 旧解读」)。返回删除的行数。
    /// 错误显式传播:fetch / save 失败直接 throw。
    func deleteAll(contentHash: String) throws -> Int {
        let hash = contentHash
        let desc = FetchDescriptor<InterpretationCache>(
            predicate: #Predicate { $0.contentHash == hash }
        )
        let rows = try context.fetch(desc)
        guard !rows.isEmpty else { return 0 }
        for row in rows {
            context.delete(row)
        }
        try context.save()
        AppLogger.persistence.info(
            "op=interpretationCache.deleteAll hash=\(hash, privacy: .public) count=\(rows.count)"
        )
        return rows.count
    }
}
