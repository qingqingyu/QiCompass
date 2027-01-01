import Foundation

/// 正在看的别人的盘(TASK-49.1)。
///
/// `UserSnapshotLink` 的意思不变——它只代表用户自己的盘。「想看妈妈的盘」不建 link
/// (合盘取最新 link 当「我」、`SyncManager.push()` 会把 link 对应的盘传上云、
/// `runCalculation` 会删掉上一条最新 link:给别人的盘建 link 三处都会出大错),
/// 只在本机 UserDefaults 记一份 (content_hash, 称呼)。没有记录 = 在看自己。
struct ViewedChart: Codable, Equatable {
    let contentHash: String
    var alias: String
}

extension Notification.Name {
    /// 正在看的盘变了:换人 / 换回 / 更正后换了 hash / 只改名。收到后一律重新 resolve
    /// (深度 / 今日 / 我的三页都问 `CurrentChartResolver`,不各自取最新 link)。
    static let viewedChartChanged = Notification.Name("com.qicompass.viewedChartChanged")
    /// 用户换回了自己的盘 → 根视图弹「已换回你自己的盘」提示。
    static let returnedToOwnChart = Notification.Name("com.qicompass.returnedToOwnChart")
}

/// 「正在看的别人的盘」的本机记录(key `com.qicompass.viewedChart`)。
///
/// 纪律:先写存储、后发通知;`save` / `rename` / `remapHash` / `clear` 都发
/// `viewedChartChanged`(`clear` 没有记录时不发)。称呼是隐私——日志只写 hash 前 8 位,
/// 不写称呼(hash 可穷举还原出生信息,与后端同款口径)。
@MainActor
enum ViewedChartPersistence {
    static let key = "com.qicompass.viewedChart"

    /// 读记录;没有 → nil。内容解不开 → error 日志 + 清掉 key + nil:这份记录只是
    /// 「现在看谁」的便利,坏了就回到看自己,重填一次即可,不值得让页面卡住。
    static func load(from defaults: UserDefaults = .standard) -> ViewedChart? {
        guard let data = defaults.data(forKey: key) else { return nil }
        do {
            return try JSONDecoder().decode(ViewedChart.self, from: data)
        } catch {
            AppLogger.persistence.error(
                "op=viewedChart.load decode_failed — 清掉记录,回到看自己 error=\(String(describing: error), privacy: .public)"
            )
            defaults.removeObject(forKey: key)
            return nil
        }
    }

    /// 写记录。编码失败 throw:两字段纯值类型编不出来说明类型被改坏了,不静默。
    /// 写完发 `viewedChartChanged`。
    static func save(_ chart: ViewedChart, to defaults: UserDefaults = .standard) throws {
        let data = try JSONEncoder().encode(chart)
        defaults.set(data, forKey: key)
        AppLogger.persistence.info(
            "op=viewedChart.save hash=\(chart.contentHash.prefix(8), privacy: .public)"
        )
        NotificationCenter.default.post(name: .viewedChartChanged, object: nil)
    }

    /// 只改称呼(看别人时「改名」);没有记录 → 什么都不做。
    static func rename(to alias: String, in defaults: UserDefaults = .standard) throws {
        guard var chart = load(from: defaults) else { return }
        chart.alias = alias
        try save(chart, to: defaults)
    }

    /// 更正出生信息换了 hash:记录从 `old` 跟到 `new`;记录不是 `old` 就什么都不做。
    /// 称呼不变。
    static func remapHash(
        from old: String, to new: String, in defaults: UserDefaults = .standard
    ) throws {
        guard old != new,
              let chart = load(from: defaults),
              chart.contentHash == old else { return }
        try save(ViewedChart(contentHash: new, alias: chart.alias), to: defaults)
    }

    /// 清掉记录(回到看自己)。没有记录时不发通知。
    static func clear(_ defaults: UserDefaults = .standard) {
        guard defaults.data(forKey: key) != nil else { return }
        defaults.removeObject(forKey: key)
        AppLogger.persistence.info("op=viewedChart.clear")
        NotificationCenter.default.post(name: .viewedChartChanged, object: nil)
    }

    /// 换回自己的盘:`clear` + 发 `returnedToOwnChart`(根视图弹提示)。
    static func returnToOwn(_ defaults: UserDefaults = .standard) {
        clear(defaults)
        NotificationCenter.default.post(name: .returnedToOwnChart, object: nil)
    }
}

/// 「买过命书的别人叫什么」(key `com.qicompass.purchasedChartNames`,`[content_hash: 称呼]`)。
///
/// 只给「我的」页「已购」那一行显示归属用。写入只有两处:看别人时购买 / 恢复成功、
/// 深度页打开别人的盘时发现这张盘已有深度权益(覆盖换手机、延迟到账)。
/// 改名时同步;更正出生信息换了 hash 时**复制**到新 hash(旧条目留着——购买可能转不走,
/// 仍在旧盘上);重置命盘时清掉。
@MainActor
enum PurchasedChartNames {
    static let key = "com.qicompass.purchasedChartNames"

    /// 全表;没有 → 空。内容解不开 → error 日志 + 清掉 key + 空(显示层按「没有名字」
    /// 走其它归属分支,不拿坏数据冒充)。
    static func all(_ defaults: UserDefaults = .standard) -> [String: String] {
        guard let data = defaults.data(forKey: key) else { return [:] }
        do {
            return try JSONDecoder().decode([String: String].self, from: data)
        } catch {
            // 只记错误类型:`[String: String]` 的 DecodingError 路径会带出完整的 64 位
            // hash key,与「日志只写 hash 前 8 位」的纪律冲突
            AppLogger.persistence.error(
                "op=purchasedChartNames.all decode_failed — 清掉名字表 error_type=\(String(describing: type(of: error)), privacy: .public)"
            )
            defaults.removeObject(forKey: key)
            return [:]
        }
    }

    /// 记下「这张盘叫什么」;已经是这个名字 → 不写。
    static func set(_ name: String, for hash: String, in defaults: UserDefaults = .standard) {
        var names = all(defaults)
        guard names[hash] != name else { return }
        names[hash] = name
        write(names, to: defaults)
    }

    /// 改名:只有这张盘已在表里才改(看自己时改名不往表里加自己的盘)。
    static func renameIfPresent(
        _ name: String, for hash: String, in defaults: UserDefaults = .standard
    ) {
        var names = all(defaults)
        guard let current = names[hash], current != name else { return }
        names[hash] = name
        write(names, to: defaults)
    }

    /// 更正出生信息换了 hash:把旧 hash 的名字复制到新 hash,旧条目留着。
    static func copyName(
        from old: String, to new: String, in defaults: UserDefaults = .standard
    ) {
        guard old != new, let name = all(defaults)[old] else { return }
        set(name, for: new, in: defaults)
    }

    /// 深度页两处写入(TASK-49.5):看别人时购买 / 恢复成功、打开别人的盘时发现这张盘已有
    /// 深度权益(覆盖换手机、延迟到账)。只在**正在看的就是这张盘**时记——hash 对不上不记,
    /// 别把别人的名字写到别的盘上。
    static func recordViewedAlias(
        _ current: CurrentChart?, for contentHash: String, in defaults: UserDefaults = .standard
    ) {
        guard let current, current.contentHash == contentHash,
              let alias = current.otherAlias else { return }
        set(alias, for: contentHash, in: defaults)
    }

    /// 重置命盘:清掉。
    static func clear(_ defaults: UserDefaults = .standard) {
        defaults.removeObject(forKey: key)
    }

    /// 落盘。`[String: String]` 的 JSON 编码实际不可能失败;真失败了 error 日志留痕、
    /// 不写(表里保持旧值,不用空表掩盖)。
    private static func write(_ names: [String: String], to defaults: UserDefaults) {
        do {
            defaults.set(try JSONEncoder().encode(names), forKey: key)
        } catch {
            AppLogger.persistence.error(
                "op=purchasedChartNames.write encode_failed — 跳过写入 error=\(String(describing: error), privacy: .public)"
            )
        }
    }
}
