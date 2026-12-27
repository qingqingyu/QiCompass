import Foundation
import SQLite3

// MARK: - 城市记录

/// cities 表一行(countries/timezones join 后的展示视图)。
/// Parent 决策: docs/城市搜索设计决策.md Q4(客户端发物理真值)/ Q7(显示命名)。
/// Codable:合盘 TempDraftState 持久化 UserDefaults 需要(S04)。
struct CityRecord: Identifiable, Equatable, Sendable, Codable {
    let geonameId: Int
    /// GeoNames 主名(原文,如 "Xi'an" / "Corvallis")
    let name: String
    /// 中文名;缺失显原文(不强行音译,Q7)
    let nameZh: String?
    let countryCode: String
    /// 州/省显示名(中文优先,英文兜底)
    let admin1Name: String?
    let countryNameZh: String
    let latitude: Double
    let longitude: Double
    /// IANA 时区名(如 "Asia/Shanghai"),后端 zoneinfo 解释
    let timezone: String
    let population: Int
    let isCN: Bool
    /// 国家英文名(英文界面用)。改版前存下的草稿 / 合盘名册里没有 → nil
    var countryNameEn: String? = nil
    /// 一级行政区代码(英文界面查州 / 省名用,见 `Admin1EnglishNames`);新加坡、摩纳哥等没有
    var admin1Code: String? = nil

    var id: Int { geonameId }
    /// 存档与请求里的地名。**不随界面语言变**:合盘名册拿它拼条目 id,跟着语言变会把
    /// 同一个人认成两个人。
    var archiveName: String { nameZh ?? name }
    /// 结果行主名,用界面语言
    var displayName: String { displayName(language: AppLanguage.current) }
    /// 结果行副标题:「行政区， 国家」/ "Region, Country"
    var subtitle: String { subtitle(language: AppLanguage.current) }
    /// 表单与确认页回显。中文「城市， 国家」(Q8;逗号全角 B1);英文带上州 / 省
    var displayLabel: String { displayLabel(language: AppLanguage.current) }

    /// 中文界面中文优先(Q7);英文界面用 GeoNames 主名。
    func displayName(language: AppLanguage) -> String {
        language.isChinese ? archiveName : name
    }

    /// 英文界面可能为空串(Singapore、Monaco 没有更多可说),调用方不渲染空行。
    func subtitle(language: AppLanguage) -> String {
        guard language.isChinese else {
            return englishParts.dropFirst().joined(separator: ", ")
        }
        if let admin = admin1Name, !admin.isEmpty {
            return "\(admin)， \(countryNameZh)"
        }
        return countryNameZh
    }

    /// 英文带州 / 省:美国有 20 座 Springfield,只写 "Springfield, United States" 用户没法
    /// 确认自己选对了。
    func displayLabel(language: AppLanguage) -> String {
        language.isChinese
            ? "\(archiveName)， \(countryNameZh)"
            : englishParts.joined(separator: ", ")
    }

    /// 英文地名的各段(城市 → 州 / 省 → 国家),与前面重复的段去掉:
    /// "Singapore, Singapore" → "Singapore","Beijing, Beijing, China" → "Beijing, China"。
    private var englishParts: [String] {
        func isSame(_ lhs: String, _ rhs: String) -> Bool {
            lhs.compare(rhs, options: [.caseInsensitive, .diacriticInsensitive]) == .orderedSame
        }
        // GeoNames 把城市写作 Macau、地区写作 Macao,并排看像拼写错误
        let country = countryCode == "MO" ? "Macau" : countryNameEn
        var region = Admin1EnglishNames.name(countryCode: countryCode, admin1Code: admin1Code)
        // 城邦:Monaco 的区划叫 "Municipality of Monaco",写出来没有新信息
        if let country, isSame(name, country), region?.contains(name) == true { region = nil }
        var parts = [name]
        for part in [region, country].compactMap({ $0 }) where !part.isEmpty {
            if !parts.contains(where: { isSame($0, part) }) { parts.append(part) }
        }
        return parts
    }
}

// MARK: - 一级行政区英文名

/// 州 / 省的英文名(`tools/city-data/admin1_en.tsv`,与官网城市子集同一张表,按引用打包进
/// App)。城市库的 `admin1_name` 是中文优先,英文界面用不上。第一次用到才加载。
enum Admin1EnglishNames {
    private static let table: [String: String] = load()

    /// 查不到 → nil(马耳他等地的区划代码不在表里),调用方少写一段,不猜。
    static func name(countryCode: String, admin1Code: String?) -> String? {
        guard let admin1Code, !admin1Code.isEmpty else { return nil }
        return table["\(countryCode).\(admin1Code)"]
    }

    /// 表缺失 / 读不出:记 error 后退回「没有州 / 省名」,不挡用户选城市。
    /// `CitySearchEngineTests` 锁它确实打进了包。
    private static func load() -> [String: String] {
        guard let url = Bundle.main.url(forResource: "admin1_en", withExtension: "tsv") else {
            AppLogger.app.error("op=admin1EnglishNames.load missing_resource admin1_en.tsv")
            return [:]
        }
        do {
            // 每行:代码 <TAB> 名称 <TAB> ascii 名 <TAB> geonameId;# 开头是注释
            let lines = try String(contentsOf: url, encoding: .utf8).split(separator: "\n")
            return lines.reduce(into: [:]) { table, line in
                let columns = line.split(separator: "\t", omittingEmptySubsequences: false)
                guard !line.hasPrefix("#"), columns.count >= 2 else { return }
                table[String(columns[0])] = String(columns[1])
            }
        } catch {
            AppLogger.app.error(
                "op=admin1EnglishNames.load failed error=\(String(describing: error), privacy: .public)")
            return [:]
        }
    }
}

// MARK: - 出生地选择(城市 / 自定义地点,S05)

/// 出生地统一模型:全球城市 或 自定义地点(经度 + IANA 时区必填)。
/// 三入口(深度解析/合盘快速添加/onboarding)共用;Codable 供 TempDraftState 持久化。
enum PlaceSelection: Equatable, Codable, Sendable {
    /// 城市库选择(cities.sqlite 记录)
    case city(CityRecord)
    /// 自定义地点(冷门出生地逃生舱;时区显式必填,不再默认设备时区)
    case custom(longitude: Double, timezone: String)

    /// IANA 时区名(请求 timezone 字段)。
    var timezone: String {
        switch self {
        case .city(let record): return record.timezone
        case .custom(_, let timezone): return timezone
        }
    }

    /// 经度(东正西负)。
    var longitude: Double {
        switch self {
        case .city(let record): return record.longitude
        case .custom(let longitude, _): return longitude
        }
    }

    /// 表单回显:城市「北京， 中国」/ 自定义「自定义地点 · GMT+8」。
    var displayLabel: String {
        switch self {
        case .city(let record): return record.displayLabel
        case .custom(_, let timezone):
            return "\(L10n.CitySearch.customPlace) · \(Self.gmtLabel(timezone))"
        }
    }

    /// 句子里的写法:城市名;自定义地点写「出生地」(「自定义地点的真太阳时」读不通)。
    var nameInSentence: String {
        switch self {
        case .city(let record): return record.displayName
        case .custom: return L10n.CitySearch.placeInSentence
        }
    }

    /// IANA 名 → GMT 简称(Etc/GMT-X 按反符号解析;其余按系统 TimeZone 解析的
    /// UTC 偏移计算;解析失败原样返回输入,不吞不猜)。
    static func gmtLabel(_ iana: String) -> String {
        if iana.hasPrefix("Etc/GMT-") || iana.hasPrefix("Etc/GMT+") {
            // Etc/GMT-8 → "+8";Etc/GMT+5 → "-5"(IANA 反符号)
            let raw = iana.replacingOccurrences(of: "Etc/GMT", with: "")
            let sign = raw.hasPrefix("-") ? "+" : "-"
            let hours = raw.replacingOccurrences(of: "-", with: "")
                .replacingOccurrences(of: "+", with: "")
            return "GMT\(sign)\(hours)"
        }
        if let tz = TimeZone(identifier: iana) {
            let seconds = tz.secondsFromGMT(for: Date(timeIntervalSince1970: 0))
            let hours = Double(seconds) / 3600.0
            let sign = hours >= 0 ? "+" : "-"
            let absH = abs(hours)
            if absH.truncatingRemainder(dividingBy: 1) == 0 {
                return String(format: "GMT%@%.0f", sign, absH)
            }
            if absH.truncatingRemainder(dividingBy: 1) == 0.5 {
                // 半时区(印度 +5:30 / 伊朗 +3:30):对齐 picker 文案的 :30 写法。
                // 小时用 Int() 截断——%.0f 会把 5.5 四舍五入成 6(got GMT+6:30 的实测教训)
                return "GMT\(sign)\(Int(absH)):30"
            }
            return String(format: "GMT%@%.2f", sign, absH)
        }
        return iana
    }

    /// 自定义地点经度合法性(范围 + 非 NaN)。
    var isCustomLongitudeValid: Bool {
        switch self {
        case .city: return true
        case .custom(let longitude, _):
            return longitude.isFinite && (-180.0...180.0).contains(longitude)
        }
    }
}

// MARK: - 出生地解析(单一事实源)

/// 出生地 → S02 契约字段组(S04 review 抽出;S05 手动经度开关整体替换为
/// PlaceSelection.custom——时区显式必填,消灭「设备时区静默顶替」的过渡语义)。
enum BirthPlaceResolver {

    /// 自定义地点写进存档与请求的固定名(不随界面语言变;界面显示走 `BirthPlaceName`)。
    static let customPlaceName = "自定义地点"

    /// 解析结果(S02 契约五字段,timezone/longitude 必填,余为存档展示元数据)。
    struct Resolved {
        let timezone: String
        let longitude: Double
        let latitude: Double?
        let placeName: String?
        let geonameId: Int?
    }

    static func resolve(_ selection: PlaceSelection) -> Resolved {
        switch selection {
        case .city(let record):
            return Resolved(
                timezone: record.timezone,
                longitude: record.longitude,
                latitude: record.latitude,
                placeName: record.archiveName,
                geonameId: record.geonameId
            )
        case .custom(let longitude, let timezone):
            return Resolved(
                timezone: timezone,
                longitude: longitude,
                latitude: nil,
                placeName: customPlaceName,
                geonameId: nil
            )
        }
    }

    /// 表盘 / 请求共用的 IANA 时区名(未选 → nil,调用方回退设备时区)。
    /// WYSIWYG:DatePicker 表盘时区必须与请求 timezone 同源,防「表盘城市时区 /
    /// 请求设备时区」分裂(钟面提取会错时辰)。
    static func effectiveTimezoneName(_ selection: PlaceSelection?) -> String? {
        selection?.timezone
    }
}

// MARK: - 存档地名的界面显示

/// 存档 / 请求里的地名 → 界面语言的城市名。存档名是中文优先的固定串(见
/// `CityRecord.archiveName`),英文界面直接显示就会冒出「紐約市」,要按城市 id 换成英文名。
enum BirthPlaceName {
    /// 城市 id → 英文名(视图每次重绘都会取,不重复开库)。
    private static let englishNames = NSCache<NSNumber, NSString>()

    /// 句子里的写法(「纽约 14:30，真太阳时是 13:47」);自定义地点与没有地名的老快照写「出生地」。
    static func inSentence(placeName: String?, geonameId: Int?) -> String {
        guard placeName != BirthPlaceResolver.customPlaceName,
              let name = display(placeName: placeName, geonameId: geonameId)
        else { return L10n.CitySearch.placeInSentence }
        return name
    }

    /// placeName 缺失(老快照)→ nil,调用方自选回退(「自定义经度 …」)。
    static func display(
        placeName: String?, geonameId: Int?, language: AppLanguage = AppLanguage.current
    ) -> String? {
        guard let placeName, !placeName.isEmpty else { return nil }
        if placeName == BirthPlaceResolver.customPlaceName { return L10n.CitySearch.customPlace }
        guard !language.isChinese, let geonameId else { return placeName }
        if let cached = englishNames.object(forKey: NSNumber(value: geonameId)) {
            return cached as String
        }
        do {
            guard let record = try CitySearchEngine().records(ids: [geonameId]).first else {
                AppLogger.app.warning("op=birthPlaceName.display unknown_city geoname_id=\(geonameId)")
                return placeName
            }
            englishNames.setObject(record.name as NSString, forKey: NSNumber(value: geonameId))
            return record.name
        } catch {
            AppLogger.app.error(
                "op=birthPlaceName.display lookup_failed geoname_id=\(geonameId) error=\(String(describing: error), privacy: .public)")
            return placeName
        }
    }
}

// MARK: - 搜索引擎

/// bundle 内 cities.sqlite 只读搜索(S01 产物)。
///
/// 归一化必须与构建侧 `tools/build_city_db.py: normalize_key` **完全同规则**
/// (NFC → NFKD → 去组合变音符 → 小写折叠 → 去非字母数字);两平台实现漂移由
/// S06 golden queries(XCTest 读同一份 JSON)兜底。
///
/// 排序公式(决策 Q6,与文档逐层一致;确定性 tiebreak 用 geonameId):
/// `匹配质量(前缀 > 包含) > 人口 > 输入脚本加权(汉字→中国优先,英文/拼音平等)`
/// 公式末层「最近选择」不参与结果排序,经空态「最近选择」区呈现(设计取舍:
/// 引擎保持纯函数,不耦合 UserDefaults)。
/// 归一化步骤: NFC → NFKD → 去组合变音符 → 只留字母数字 → 小写 + casefold 对齐(ß/ς)。
///
/// 错误显式传播:sqlite 打不开/查询失败 → throw,由 UI 显式报错态,不静默空列表。
final class CitySearchEngine {

    /// 热门城市种子(空态网格;id 来自 cities.sqlite,与 S01 check 脚本抽查同源)。
    static let hotGeonameIds: [Int] = [
        1816670, // 北京
        1796236, // 上海
        1809858, // 广州
        1795565, // 深圳
        1815286, // 成都
        1814906, // 重庆
        1808926, // 杭州
        1791247, // 武汉
        1790630, // 西安
        1799962, // 南京
        1792947, // 天津
        1886760, // 苏州
        1880252, // 新加坡
        1850147, // 东京
        1835848, // 首尔
        1819729, // 香港
        1668341, // 台北
        1821274, // 澳门
        5128581, // 纽约
        5368361, // 洛杉矶
        5391959, // 旧金山
        2643743, // 伦敦
        2988507, // 巴黎
        6167865, // 多伦多
        6173331, // 温哥华
        2147714, // 悉尼
        2158177, // 墨尔本
    ]

    private var db: OpaquePointer?

    // MARK: 生命周期

    /// bundle 内 cities.sqlite 打开(只读)。文件缺失/损坏 → throw(显式)。
    init(bundle: Bundle = .main) throws {
        guard let path = bundle.path(forResource: "cities", ofType: "sqlite") else {
            throw CitySearchError.databaseMissing
        }
        var handle: OpaquePointer?
        let rc = sqlite3_open_v2(path, &handle, SQLITE_OPEN_READONLY, nil)
        guard rc == SQLITE_OK, let handle else {
            if let handle { sqlite3_close_v2(handle) }
            throw CitySearchError.databaseOpenFailed(code: rc)
        }
        self.db = handle
    }

    deinit {
        if let db { sqlite3_close_v2(db) }
    }

    // MARK: 归一化(与 build_city_db.py 同规则)

    /// NFC → NFKD → 去组合变音符(ü→u)→ 小写 → 只留字母数字(去空格/撇号/连字符)。
    static func normalizeKey(_ raw: String) -> String {
        let nfc = raw.precomposedStringWithCanonicalMapping
        let nfkd = nfc.decomposedStringWithCompatibilityMapping
        var scalars = String.UnicodeScalarView()
        for scalar in nfkd.unicodeScalars {
            // 组合变音符(combining class ≠ notReordered)= unicodedata.combining(c) != 0
            if scalar.properties.canonicalCombiningClass != .notReordered { continue }
            if CharacterSet.alphanumerics.contains(scalar) {
                scalars.append(scalar)
            }
        }
        // Swift lowercased() 与 Python casefold() 的两处分歧需手工对齐:
        // ß→ss(德语 Weinstrasse 类城名)、ς→σ(希腊词尾 sigma)
        let lowered = String(scalars).lowercased()
        return lowered
            .replacingOccurrences(of: "ß", with: "ss")
            .replacingOccurrences(of: "ς", with: "σ")
    }

    /// 查询是否命中「中国优先」加权:含汉字 → 是;纯 ASCII(拼音/英文)→ 否。
    /// 拼音与英文归一化后无法区分,ASCII 输入统一不加权(英文输入者可能
    /// 就是在搜海外城市)。
    static func prefersChina(_ normalizedQuery: String) -> Bool {
        normalizedQuery.unicodeScalars.contains { isCJKIdeograph($0) }
    }

    private static func isCJKIdeograph(_ scalar: Unicode.Scalar) -> Bool {
        // 基本区 CJK 统一表意文字(U+4E00-U+9FFF);扩展区出生地场景极少,
        // 归一化键主要来自简体/繁体名
        (0x4E00...0x9FFF).contains(scalar.value)
    }

    // MARK: 查询

    /// 搜索:前缀匹配优先,不足再补包含匹配;排序见类注释。空查询 → 空结果。
    func search(_ rawQuery: String, limit: Int = 30) throws -> [CityRecord] {
        let key = Self.normalizeKey(rawQuery)
        guard !key.isEmpty else { return [] }

        // 归一化键只含字母数字 → LIKE 通配符(%/_)不可能出现在 key 中,
        // 无需转义(SQL 参数化绑定防注入)
        let prefixRows = try fetch(keyLike: key + "%", limit: 150)
        let prefixIds = Set(prefixRows.map(\.geonameId))
        var ranked = rank(prefixRows, isPrefixMatch: true, query: key)

        if ranked.count < limit {
            let containsRows = try fetch(keyLike: "%" + key + "%", limit: 150)
                .filter { !prefixIds.contains($0.geonameId) }
            ranked += rank(containsRows, isPrefixMatch: false, query: key)
        }

        return ranked.sorted().prefix(limit).map(\.record)
    }

    /// 按 geonameId 批量取记录(热门网格 / 最近选择用);保持入参顺序。
    func records(ids: [Int]) throws -> [CityRecord] {
        guard !ids.isEmpty else { return [] }
        let byId = try fetch(byIds: ids)
        return ids.compactMap { byId[$0] }
    }

    // MARK: 排序(确定性)

    private struct RankedRecord: Comparable {
        let record: CityRecord
        let matchQuality: Int   // 0 = 前缀,1 = 包含
        let chinaBoost: Int     // 0 = 优先,1 = 平常

        static func < (lhs: RankedRecord, rhs: RankedRecord) -> Bool {
            // 层序严格对齐 Q6 公式:匹配质量 > 人口 > 脚本加权 > id(确定性)
            if lhs.matchQuality != rhs.matchQuality { return lhs.matchQuality < rhs.matchQuality }
            if lhs.record.population != rhs.record.population {
                return lhs.record.population > rhs.record.population
            }
            if lhs.chinaBoost != rhs.chinaBoost { return lhs.chinaBoost < rhs.chinaBoost }
            return lhs.record.geonameId < rhs.record.geonameId
        }
    }

    private func rank(_ rows: [CityRecord], isPrefixMatch: Bool, query: String) -> [RankedRecord] {
        let boostChina = Self.prefersChina(query)
        return rows.map { record in
            RankedRecord(
                record: record,
                matchQuality: isPrefixMatch ? 0 : 1,
                chinaBoost: (boostChina && !record.isCN) ? 1 : 0
            )
        }
    }

    // MARK: SQLite 访问(系统 SQLite3,零第三方依赖)

    /// SQLITE_TRANSIENT(让 sqlite 在 bind 后自己拷贝字符串;Swift 侧无此常量)
    private let SQLITE_TRANSIENT = unsafeBitCast(-1, to: sqlite3_destructor_type.self)

    private static let baseSelect = """
        SELECT c.geoname_id, c.name, c.name_zh, c.country_code, c.admin1_name,
               co.name_zh, c.lat, c.lon, t.iana_name, c.population, c.is_cn,
               co.name_en, c.admin1_code
        FROM cities c
        JOIN timezones t ON t.tz_id = c.tz_id
        JOIN countries co ON co.country_code = c.country_code
        """

    private func fetch(keyLike: String, limit: Int) throws -> [CityRecord] {
        // 候选集按人口降序截断:宽前缀(如 new/san 数百命中)下若按 rowid 任意截断,
        // Q6 排序公式的「人口」优先级在内存归并前就失效(高人口城市整行出局)。
        // geoname_id 作次序保证确定性;匹配质量(前缀/包含)分层在内存 rank 完成。
        let sql = """
            \(Self.baseSelect)
            WHERE c.geoname_id IN (
                SELECT k.geoname_id
                FROM search_keys k JOIN cities pc ON pc.geoname_id = k.geoname_id
                WHERE k.key LIKE ?
                ORDER BY pc.population DESC, k.geoname_id ASC
                LIMIT ?
            )
            """
        return try sqliteStep(sql: sql, bind: { stmt in
            sqlite3_bind_text(stmt, 1, keyLike, -1, SQLITE_TRANSIENT)
            sqlite3_bind_int(stmt, 2, Int32(limit))
        })
    }

    private func fetch(byIds ids: [Int]) throws -> [Int: CityRecord] {
        let placeholders = ids.map { _ in "?" }.joined(separator: ",")
        let sql = "\(Self.baseSelect) WHERE c.geoname_id IN (\(placeholders))"
        let out: [CityRecord] = try sqliteStep(sql: sql, bind: { stmt in
            for (idx, id) in ids.enumerated() {
                sqlite3_bind_int(stmt, Int32(idx + 1), Int32(id))
            }
        })
        return Dictionary(out.map { ($0.geonameId, $0) }, uniquingKeysWith: { first, _ in first })
    }

    /// 通用执行:bind → step 循环 → [CityRecord]。sqlite 错误 → throw(显式)。
    private func sqliteStep(sql: String, bind: (OpaquePointer) -> Void) throws -> [CityRecord] {
        guard let db else { throw CitySearchError.databaseMissing }
        var stmt: OpaquePointer?
        guard sqlite3_prepare_v2(db, sql, -1, &stmt, nil) == SQLITE_OK, let stmt else {
            throw CitySearchError.queryFailed(message: String(cString: sqlite3_errmsg(db)))
        }
        defer { sqlite3_finalize(stmt) }
        bind(stmt)

        var rows: [CityRecord] = []
        while true {
            let rc = sqlite3_step(stmt)
            if rc == SQLITE_DONE { break }
            guard rc == SQLITE_ROW else {
                // 中途错误(非 DONE 非 ROW)显式抛错,不静默返回部分行
                throw CitySearchError.queryFailed(message: String(cString: sqlite3_errmsg(db)))
            }
            func text(_ i: Int32) -> String {
                guard let cstr = sqlite3_column_text(stmt, i) else { return "" }
                return String(cString: cstr)
            }
            let nameZh = sqlite3_column_type(stmt, 2) == SQLITE_NULL ? nil : text(2)
            let admin1 = sqlite3_column_type(stmt, 4) == SQLITE_NULL ? nil : text(4)
            let admin1Code = sqlite3_column_type(stmt, 12) == SQLITE_NULL ? nil : text(12)
            rows.append(CityRecord(
                geonameId: Int(sqlite3_column_int64(stmt, 0)),
                name: text(1),
                nameZh: nameZh,
                countryCode: text(3),
                admin1Name: admin1,
                countryNameZh: text(5),
                latitude: Double(sqlite3_column_int64(stmt, 6)) / 10_000.0,
                longitude: Double(sqlite3_column_int64(stmt, 7)) / 10_000.0,
                timezone: text(8),
                population: Int(sqlite3_column_int64(stmt, 9)),
                isCN: sqlite3_column_int(stmt, 10) == 1,
                countryNameEn: text(11),
                admin1Code: admin1Code
            ))
        }
        return rows
    }
}

// MARK: - 错误

/// errorDescription 是**用户可见文案**(2026-08-16:代码性错误不进 UI)。
/// sqlite code / 原始 message 留在 associated value,由调用方 catch 记
/// String(describing: error) 日志(CitySearchSheet 各 catch 已补)。
enum CitySearchError: LocalizedError {
    case databaseMissing
    case databaseOpenFailed(code: Int32)
    case queryFailed(message: String)

    var errorDescription: String? {
        switch self {
        case .databaseMissing:
            return String(localized: "city.error.databaseMissing")
        case .databaseOpenFailed:
            return String(localized: "city.error.queryFailed")
        case .queryFailed:
            return String(localized: "city.error.queryFailed")
        }
    }
}

// MARK: - 最近选择(UserDefaults,上限 8)

enum CityRecentStore {
    private static let key = "citySearch.recentGeonameIds"
    private static let maxCount = 8

    static func load() -> [Int] {
        UserDefaults.standard.array(forKey: key) as? [Int] ?? []
    }

    static func record(_ geonameId: Int) {
        var ids = load().filter { $0 != geonameId }
        ids.insert(geonameId, at: 0)
        if ids.count > maxCount { ids = Array(ids.prefix(maxCount)) }
        UserDefaults.standard.set(ids, forKey: key)
    }

    /// 重置命盘用(2026-10-17 域定义):最近城市选择属命盘域表单便利,
    /// 随重置一并清空;幂等(key 不存在时 no-op)。
    static func clear() {
        UserDefaults.standard.removeObject(forKey: key)
    }
}
