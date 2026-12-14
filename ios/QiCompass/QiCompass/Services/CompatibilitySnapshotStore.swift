import Foundation
import SwiftData
import CryptoKit

/// CompatibilitySnapshot upsert 结果(用于日志区分新建/覆盖)。
struct CompatibilitySnapshotUpsertResult {
    let snapshot: CompatibilitySnapshot
    let isNew: Bool
}

/// CompatibilitySnapshot SwiftData CRUD 封装。
///
/// 内容寻址语义(D13):
/// - `compatibilityHash`(主 key)= response.compatibilityHash,由后端用
///   `SHA-256(utf8len(h1):h1|utf8len(h2):h2|utf8len(ctx):ctx)` 规范化生成(h1=min,h2=max,utf8len=UTF-8 字节数),A/B 互换不产生重复快照
/// - `personAHash` / `personBHash` 保留**调用时 UI 顺序**(A=发起方,B=对端),便于展示
/// - `qualitativeAssessment` / `syncedFortune` 编码为 JSON Data 存
/// - `interpretation` 长期命书,默认 nil,AI 阶段写入后覆盖
///
/// 错误显式传播:fetch/encode/save 失败直接 throw,不吞不返回 nil。
@MainActor
final class CompatibilitySnapshotStore {
    private let context: ModelContext

    init(context: ModelContext) {
        self.context = context
    }

    /// upsert 定性评估结果(无 AI 文本,由 AI 阶段单独写入)。
    /// 主 key = `response.compatibilityHash`(后端已规范化)。
    /// personAHash / personBHash 按调用方传入的 UI 顺序记录(展示用)。
    /// engineRuleVersion 随 response 落列(2026-10-07):老快照 nil/旧版本 →
    /// 预查与 openDetail 判失配走重算。
    func upsertQualitative(
        response: CompatibilityResponse,
        personAHash: String,
        personBHash: String,
        context: String
    ) throws -> CompatibilitySnapshotUpsertResult {
        let hash = response.compatibilityHash
        let desc = FetchDescriptor<CompatibilitySnapshot>(
            predicate: #Predicate { $0.compatibilityHash == hash }
        )
        let existing = try self.context.fetch(desc).first

        let assessmentData = try APICoder.encoder.encode(response.qualitativeAssessment)
        let syncedData = try APICoder.encoder.encode(response.syncedFortune)

        if let snapshot = existing {
            // 覆盖定性评估 + 流年(保留 interpretation + createdAt)
            snapshot.personAHash = personAHash
            snapshot.personBHash = personBHash
            snapshot.context = context
            snapshot.qualitativeAssessment = assessmentData
            snapshot.syncedFortune = syncedData
            snapshot.engineRuleVersion = response.ruleVersion
            try self.context.save()
            AppLogger.persistence.info(
                "op=compatibilitySnapshot.upsert hash=\(hash, privacy: .public) result=updated"
            )
            return CompatibilitySnapshotUpsertResult(snapshot: snapshot, isNew: false)
        } else {
            let snapshot = CompatibilitySnapshot(
                compatibilityHash: hash,
                personAHash: personAHash,
                personBHash: personBHash,
                context: context,
                qualitativeAssessment: assessmentData,
                syncedFortune: syncedData,
                interpretation: nil,
                engineRuleVersion: response.ruleVersion
            )
            self.context.insert(snapshot)
            try self.context.save()
            AppLogger.persistence.info(
                "op=compatibilitySnapshot.upsert hash=\(hash, privacy: .public) result=created"
            )
            return CompatibilitySnapshotUpsertResult(snapshot: snapshot, isNew: true)
        }
    }

    /// 按 compatibilityHash 查询(nil = 未找到,非错误)。
    func get(compatibilityHash: String) throws -> CompatibilitySnapshot? {
        let hash = compatibilityHash
        let desc = FetchDescriptor<CompatibilitySnapshot>(
            predicate: #Predicate { $0.compatibilityHash == hash }
        )
        return try context.fetch(desc).first
    }

    /// S05 新增:按 A hash + context 查询全部 CompatibilitySnapshot(createdAt DESC)。
    /// 供 S06 跨启动恢复使用(恢复列表 = list 结果 ∩ 持久化名单)。
    /// personAHash 是调用时 UI 顺序的 A(决策 D8:context 作用域;per-pair context 不做,v2)。
    func list(personAHash: String, context: String) throws -> [CompatibilitySnapshot] {
        let pred = #Predicate<CompatibilitySnapshot> {
            $0.personAHash == personAHash && $0.context == context
        }
        let desc = FetchDescriptor<CompatibilitySnapshot>(
            predicate: pred,
            sortBy: [SortDescriptor(\.createdAt, order: .reverse)]
        )
        return try self.context.fetch(desc)
    }

    /// 把 `contentHash` 当作 A 盘或 B 盘的合盘快照行数(引用计数;丢弃未被引用的新盘时用)。
    func count(referencing contentHash: String) throws -> Int {
        let hash = contentHash
        return try context.fetch(FetchDescriptor<CompatibilitySnapshot>(
            predicate: #Predicate { $0.personAHash == hash || $0.personBHash == hash })).count
    }

    /// A 盘为 `personAHash` 的全部合盘快照,不限语境(TASK-32.8:修改出生信息时收集受影响的
    /// 合盘购买——语境虽然固定 general,收集侧不依赖这个前提)。
    func list(personAHash: String) throws -> [CompatibilitySnapshot] {
        let pred = #Predicate<CompatibilitySnapshot> { $0.personAHash == personAHash }
        let desc = FetchDescriptor<CompatibilitySnapshot>(
            predicate: pred,
            sortBy: [SortDescriptor(\.createdAt, order: .reverse)]
        )
        return try context.fetch(desc)
    }

    /// 「A 盘 + B 盘」这一对在各个语境下的合盘快照(TASK-32.8:修改对方时收集)。
    func list(personAHash: String, personBHash: String) throws -> [CompatibilitySnapshot] {
        let pred = #Predicate<CompatibilitySnapshot> {
            $0.personAHash == personAHash && $0.personBHash == personBHash
        }
        let desc = FetchDescriptor<CompatibilitySnapshot>(
            predicate: pred,
            sortBy: [SortDescriptor(\.createdAt, order: .reverse)]
        )
        return try context.fetch(desc)
    }

    /// 删除单个合盘快照(连同其解读)。快照不存在 → 返回 false(幂等,非错误)。
    /// 调用方保证该快照已不再被引用(修改对方成功改绑后删旧对子)。
    func delete(compatibilityHash: String) throws -> Bool {
        guard let snapshot = try get(compatibilityHash: compatibilityHash) else { return false }
        context.delete(snapshot)
        try context.save()
        return true
    }

    /// 删除「A 盘 = personAHash」的全部合盘快照,**连同其解读**(替换本机命盘时清旧盘,
    /// TASK-32.7;拍板「改绑 · 旧解读」)。A = 发起方 = 用户自己,所以用户换盘时
    /// 以 TA 为 A 的对子全部失效。返回删除的行数。错误显式传播:fetch / save 失败 throw。
    func deleteAll(personAHash: String) throws -> Int {
        let hash = personAHash
        let pred = #Predicate<CompatibilitySnapshot> { $0.personAHash == hash }
        let desc = FetchDescriptor<CompatibilitySnapshot>(predicate: pred)
        let rows = try context.fetch(desc)
        guard !rows.isEmpty else { return 0 }
        for row in rows {
            context.delete(row)
        }
        try context.save()
        AppLogger.persistence.info(
            "op=compatibilitySnapshot.deleteAll personAHash=\(hash, privacy: .public) count=\(rows.count)"
        )
        return rows.count
    }

    /// 同步更新 AI 解读文本(长期命书)。
    /// 不静默吞:快照缺失时 throw(让调用方知道 interpretation 未持久化)。
    func updateInterpretation(
        _ interpretation: String,
        forCompatibilityHash compatibilityHash: String,
        provider: String,
        model: String
    ) throws {
        guard let snapshot = try get(compatibilityHash: compatibilityHash) else {
            AppLogger.persistence.error(
                "op=compatibilitySnapshot.updateInterpretation hash=\(compatibilityHash, privacy: .public) reason=snapshot_missing"
            )
            throw CompatibilitySnapshotError.snapshotMissing(compatibilityHash: compatibilityHash)
        }
        snapshot.interpretation = interpretation
        snapshot.interpretationProvider = provider
        snapshot.interpretationModel = model
        try context.save()
    }

    /// decode 定性评估(用于 View 展示)。
    func decodeQualitative(
        from snapshot: CompatibilitySnapshot
    ) throws -> QualitativeAssessmentDTO {
        do {
            return try APICoder.decoder.decode(
                QualitativeAssessmentDTO.self,
                from: snapshot.qualitativeAssessment
            )
        } catch {
            AppLogger.persistence.error(
                "op=compatibilitySnapshot.decodeQualitative hash=\(snapshot.compatibilityHash, privacy: .public) failed error=\(String(describing: error), privacy: .public)"
            )
            throw error
        }
    }

    /// decode 3 年流年同步(用于 View 展示)。
    func decodeSyncedFortune(
        from snapshot: CompatibilitySnapshot
    ) throws -> [SyncedFortuneDTO] {
        do {
            return try APICoder.decoder.decode(
                [SyncedFortuneDTO].self,
                from: snapshot.syncedFortune
            )
        } catch {
            AppLogger.persistence.error(
                "op=compatibilitySnapshot.decodeSyncedFortune hash=\(snapshot.compatibilityHash, privacy: .public) failed error=\(String(describing: error), privacy: .public)"
            )
            throw error
        }
    }

    // MARK: - 工具:规范化 hash(测试用 / 预查场景)

    /// 本客户端期待的引擎规则版本(镜像 backend
    /// `app/models/compatibility.py::COMPATIBILITY_RULE_VERSION`;3 = 2026-11-09
    /// xiji v2 旺衰公式上线,2 = 2026-10-07 合冲判定序修复)。
    /// **backend bump 判定规则时此处必须同步 bump**;
    /// 漏 bump 最坏 = 老快照多活一版(不崩溃),提前 bump = 部署窗口期多一次重算。
    /// 用途:快照 `engineRuleVersion` 失配(含老快照 nil)→ 判定按旧规则算出,
    /// 预查/openDetail 不得直接复用,须走后端重算(upsert 覆盖自愈)。
    static let expectedEngineRuleVersion = 3

    /// 快照是否仍按当前引擎规则算出(规则版本失配 = 旧标签,须重算)。
    /// 比较语义(2026-10-07 review 修复):**`>=` 而非 `==`**——后端先 bump
    /// (正常部署序)时,新规则快照(version 3)对未更新的在野客户端
    /// (expected 2)必须判新鲜;`==` 会让全部在野客户端对该快照每开必重算、
    /// 永不收敛(离线时全打不开)。老快照 nil / version < expected → 判旧。
    static func isFreshEngineRule(_ snapshot: CompatibilitySnapshot) -> Bool {
        guard let version = snapshot.engineRuleVersion else { return false }
        return version >= expectedEngineRuleVersion
    }

    /// 快照是否可直接复用:引擎规则新鲜即可(解读请求的盘身由服务端从两盘出生
    /// 信息重算对账,快照不再承载 token)。
    static func isReusable(_ snapshot: CompatibilitySnapshot) -> Bool {
        isFreshEngineRule(snapshot)
    }

    /// 客户端 SHA-256 复刻后端 `compute_compatibility_hash`。
    /// 用于 A/B 已知但 API 未调用时预查(D13 对称性验证测试亦用)。
    /// 公式:`SHA-256(utf8len(h1):h1|utf8len(h2):h2|utf8len(ctx):ctx)`(h1=min,h2=max)。
    /// **长度必须按 UTF-8 字节数**(`.utf8.count`),与后端 `len(s.encode("utf-8"))` 对齐;
    /// 不能用 `.count`(字形簇数),否则 ZWJ emoji / 肤色调修饰等场景与 Python `len()`
    /// 不一致 → hash 分歧 → 预查 cache miss。
    static func canonicalKey(aHash: String, bHash: String, context: String) -> String {
        let h1 = aHash < bHash ? aHash : bHash
        let h2 = aHash < bHash ? bHash : aHash
        let payload = "\(h1.utf8.count):\(h1)|\(h2.utf8.count):\(h2)|\(context.utf8.count):\(context)"
        let digest = SHA256.hash(data: Data(payload.utf8))
        return digest.map { String(format: "%02x", $0) }.joined()
    }
}

/// CompatibilitySnapshotStore 领域错误。
/// errorDescription 是**用户可见文案**(2026-08-16:代码性错误不进 UI);
/// hash 留在 associated value,调用方 catch 已记 String(describing: error) 日志。
enum CompatibilitySnapshotError: Error, LocalizedError {
    case snapshotMissing(compatibilityHash: String)

    var errorDescription: String? {
        switch self {
        case .snapshotMissing:
            return "合盘数据未找到，请重新计算"
        }
    }
}
