import Foundation
import SwiftData

/// ChartSnapshot upsert 结果(用于日志区分新建/覆盖)。
struct ChartSnapshotUpsertResult {
    let snapshot: ChartSnapshot
    let isNew: Bool
}

/// ChartSnapshotStore 错误(显式传播,不静默吞)。
enum ChartSnapshotStoreError: Error, LocalizedError {
    /// 时辰未知存档回退路径:请求钟面字符串按出生地时区解析失败(上游 bug,须暴露)
    case birthDatetimeUnparsable(birthDatetime: String, timezone: String)

    var errorDescription: String? {
        switch self {
        case .birthDatetimeUnparsable(let wall, let tz):
            return "出生钟面字符串按时区解析失败(存档回退路径): \(wall) @ \(tz)"
        }
    }
}

/// ChartSnapshot SwiftData CRUD 封装。
///
/// 内容寻址语义(D1):同一 contentHash 的 upsert 覆盖 payload/schemaVersion,
/// 保留 createdAt(快照首次创建时间)。
///
/// 错误显式传播:fetch/encode/save 失败直接 throw,不吞不返回 nil。
/// 日志:记录 contentHash / schemaVersion / 新建或覆盖标记。
@MainActor
final class ChartSnapshotStore {
    private let context: ModelContext

    init(context: ModelContext) {
        self.context = context
    }

    /// upsert:存在则覆盖 payload + schemaVersion(保留 createdAt),不存在则新建。
    ///
    /// - contentHash 来自 response(@Attribute(.unique) 自动去重)
    /// - cityLongitude 来自 response.calcRuleSnapshot.trueSolarLongitude(物理真值回填)
    /// - cityTimezone/cityName/cityLatitude 来自 request(S03:出生地存档元数据)
    /// - birthSolarTime = response.trueSolarTime(字段语义即「真太阳时出生时间」,
    ///   S03 起不再存输入墙钟——request.birthDatetime 已是 naive 字符串)。
    ///   S05 时辰未知:后端 true_solar_time=null(12:00 占位属假精度不漏响应)→
    ///   回退 request.birthDatetime(时辰未知时是 12:00 占位钟面)按出生地时区解析
    ///   ——存档字段承载的是「出生日期」锚点(合盘兜底名/Profile 年份),不是假精度
    ///   真太阳时;解析失败显式 throw(不存垃圾时间)
    /// - payload = 整个 BaziResponse JSON(重建 UI 只需 decode BaziResponse)
    ///   时辰未知存档(S04):hour_known 随后端 calc_rule_snapshot.hour_known 落 payload;
    ///   late_night 是用户输入、后端响应不回显 → 编码前从 request 注入(var lateNight,
    ///   nil 时 encodeIfPresent 省 key,老盘形状不变)
    ///   排盘入参存档(G 条 2026-10-08):archived_birth_datetime(钟面)/
    ///   archived_geoname_id 同款从 request 注入——重建出生信息请求的原料
    ///   (D4 B1),老 payload 缺 key → nil(decodeIfPresent)
    func upsert(response: BaziResponse, request: BaziCalculateRequest) throws -> ChartSnapshotUpsertResult {
        let hash = response.contentHash
        let desc = FetchDescriptor<ChartSnapshot>(
            predicate: #Predicate { $0.contentHash == hash }
        )
        let existing = try context.fetch(desc).first

        var archivableResponse = response
        archivableResponse.lateNight = request.lateNight
        // 排盘入参存档(G 条 2026-10-08 拍板「只补存字段,行为不变」):钟面
        // birth_datetime + geoname_id 注入 payload——重建出生信息请求的原料
        // (真太阳时不可逆推钟面,见 BaziResponse.archived* 注释)
        archivableResponse.archivedBirthDatetime = request.birthDatetime
        archivableResponse.archivedGeonameId = request.geonameId
        let payloadData = try APICoder.encoder.encode(archivableResponse)
        let calcRuleData = try APICoder.encoder.encode(response.calcRuleSnapshot)
        let cityLongitude = response.calcRuleSnapshot.trueSolarLongitude
        // S05:真太阳时 null(时辰未知)→ 出生日期锚点回退(见 docstring)
        let birthDate = try response.trueSolarTime ?? Self.parseBirthDate(from: request)

        if let snapshot = existing {
            // 覆盖:保留 createdAt
            snapshot.schemaVersion = response.calcRuleSnapshot.schemaVersion
            snapshot.birthSolarTime = birthDate
            snapshot.gender = request.gender
            snapshot.cityLongitude = cityLongitude
            snapshot.cityTimezone = request.timezone
            snapshot.cityName = request.placeName
            snapshot.cityLatitude = request.latitude
            snapshot.ziHourRule = request.ziHourRule
            snapshot.calcRuleSnapshot = calcRuleData
            snapshot.payload = payloadData
            try context.save()
            AppLogger.persistence.info(
                "op=chartSnapshot.upsert hash=\(hash, privacy: .public) result=updated schemaVersion=\(snapshot.schemaVersion)"
            )
            return ChartSnapshotUpsertResult(snapshot: snapshot, isNew: false)
        } else {
            let snapshot = ChartSnapshot(
                contentHash: hash,
                schemaVersion: response.calcRuleSnapshot.schemaVersion,
                birthSolarTime: birthDate,
                gender: request.gender,
                cityLongitude: cityLongitude,
                cityTimezone: request.timezone,
                cityName: request.placeName,
                cityLatitude: request.latitude,
                ziHourRule: request.ziHourRule,
                calcRuleSnapshot: calcRuleData,
                payload: payloadData
            )
            context.insert(snapshot)
            try context.save()
            AppLogger.persistence.info(
                "op=chartSnapshot.upsert hash=\(hash, privacy: .public) result=created schemaVersion=\(snapshot.schemaVersion)"
            )
            return ChartSnapshotUpsertResult(snapshot: snapshot, isNew: true)
        }
    }

    /// 按 contentHash 查询快照(nil = 未找到,非错误)。
    func get(contentHash: String) throws -> ChartSnapshot? {
        let hash = contentHash
        let desc = FetchDescriptor<ChartSnapshot>(
            predicate: #Predicate { $0.contentHash == hash }
        )
        let result = try context.fetch(desc).first
        // 规则 2:hit/miss 业务分支日志(排查"snapshot 找不到"问题)
        AppLogger.persistence.info("op=chartSnapshot.get hash=\(hash, privacy: .public) hit=\(result != nil, privacy: .public)")
        return result
    }

    /// request.birthDatetime(裸钟面 yyyy-MM-dd'T'HH:mm:ss,时辰未知时 12:00 占位)
    /// 按出生地时区解析为 Date(S05 时辰未知存档回退路径)。
    /// 字符串/时区非法 → 显式 throw(上游 bug,不静默存垃圾时间)。
    private static func parseBirthDate(from request: BaziCalculateRequest) throws -> Date {
        guard let tz = TimeZone(identifier: request.timezone) else {
            throw ChartSnapshotStoreError.birthDatetimeUnparsable(
                birthDatetime: request.birthDatetime,
                timezone: request.timezone
            )
        }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        formatter.timeZone = tz
        guard let date = formatter.date(from: request.birthDatetime) else {
            throw ChartSnapshotStoreError.birthDatetimeUnparsable(
                birthDatetime: request.birthDatetime,
                timezone: request.timezone
            )
        }
        return date
    }

    /// 删除一张**未被引用**的存档(TASK-32.8:用户在改绑确认框点了取消,丢弃这次新排的盘)。
    ///
    /// 只在「没有任何东西引用它」时删:有关联(`UserSnapshotLink`)、被合盘快照当作 A / B 盘、
    /// 有章节解读或每日快照、正在被人看(TASK-49.1:`viewedChart` 记录)、买过命书的别人
    /// (`purchasedChartNames` 名字表)→ 不删并返回 false(这些引用各有归属,不在这里
    /// 级联删)。后两条不加有个少见的坑:正在看妈妈、她的解读还没生成出来时,在合盘里
    /// 把某个对方改成和妈妈一样的生日又取消,妈妈的盘会被当成没人用的删掉。
    /// 快照本就不存在 → false(幂等)。SwiftData 错误显式上抛。
    func deleteIfUnreferenced(
        contentHash: String,
        linkStore: UserSnapshotLinkStore,
        interpretStore: InterpretationCacheStore,
        dailyStore: DailyFortuneSnapshotStore,
        compatibilityStore: CompatibilitySnapshotStore,
        defaults: UserDefaults = .standard
    ) throws -> Bool {
        guard try get(contentHash: contentHash) != nil else { return false }
        if try linkStore.findAlias(snapshotHash: contentHash) != nil { return false }
        if try interpretStore.count(contentHash: contentHash) > 0 { return false }
        if try dailyStore.count(chartHash: contentHash) > 0 { return false }
        if try compatibilityStore.count(referencing: contentHash) > 0 { return false }
        if ViewedChartPersistence.load(from: defaults)?.contentHash == contentHash { return false }
        if PurchasedChartNames.all(defaults)[contentHash] != nil { return false }
        let hash = contentHash
        let rows = try context.fetch(FetchDescriptor<ChartSnapshot>(
            predicate: #Predicate { $0.contentHash == hash }))
        for row in rows { context.delete(row) }
        try context.save()
        AppLogger.persistence.info(
            "op=chartSnapshot.deleteIfUnreferenced hash=\(hash, privacy: .public) deleted=\(rows.count)"
        )
        return !rows.isEmpty
    }

    /// 出生信息不可用(快照不存在 / 老快照缺 archived_birth_datetime / 时区不可
    /// 解析):只能重新排盘。UserFacingError 映射到「请重新排盘后继续」态。
    enum BirthRequestError: Error {
        case unavailable(contentHash: String)
    }

    /// D4 B1:从存档快照重建「与 /api/bazi/calculate 同一输入」的出生信息请求,供
    /// /api/interpret 与 /translate 走服务端组装路径(后端重算
    /// 命盘并核对 content_hash 相等)。快照缺失或原料缺失(早于 3695b6a 的老快照没有
    /// archived_birth_datetime)→ nil,调用方走「请重新排盘」出口(显式暴露不静默)。
    /// payload 损坏照 decodeResponse 原样上抛。
    func birthRequest(contentHash: String) throws -> BaziCalculateRequest? {
        guard let snapshot = try get(contentHash: contentHash) else { return nil }
        let response = try decodeResponse(from: snapshot)
        return Self.rebuiltBirthRequest(snapshot: snapshot, response: response)
    }

    /// 快照 payload 里服务端给的出生时刻 UTC 偏移(秒,D2 / TASK-32.7)。合盘 B 盘
    /// 「对方在名单里已有解析出的盘」时用它回传。快照不存在 / payload 解码失败 → nil
    /// (失败记日志:调用方退回首次排盘口径,不带偏移;偏移与当时 tzdata 不同的话后端
    /// 会按 BIRTH_HASH_MISMATCH 拒绝,不会静默排成别的盘)。
    func utcOffsetSeconds(contentHash: String) -> Int? {
        do {
            guard let snapshot = try get(contentHash: contentHash) else { return nil }
            return try decodeResponse(from: snapshot).utcOffsetSeconds
        } catch {
            AppLogger.persistence.error(
                "op=chartSnapshot.utcOffsetSeconds decode_failed hash=\(contentHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            return nil
        }
    }

    /// decode payload 回 BaziResponse(用于从快照重建 UI)。
    /// payload 损坏时 throw(老快照 schema 不兼容,由调用方决定重算策略)。
    func decodeResponse(from snapshot: ChartSnapshot) throws -> BaziResponse {
        do {
            return try APICoder.decoder.decode(BaziResponse.self, from: snapshot.payload)
        } catch {
            AppLogger.persistence.error(
                "op=chartSnapshot.decode hash=\(snapshot.contentHash, privacy: .public) failed error=\(String(describing: error), privacy: .public)"
            )
            throw error
        }
    }

    /// S10 静默态 flag 写回 payload(`hour_unknown_accepted`,D7「我确实不知道」)。
    ///
    /// payload 是内容寻址数据,本字段是**纯 UI 提示偏好**(不参与排盘/喜忌/content_hash,
    /// 见 `BaziResponse.hourUnknownAccepted` 注),覆盖写不破坏「同一输入同一输出」——
    /// 排盘字段逐字节不动,decode→改 flag→encode 往返保持其余 payload 原样
    /// (生肖 null 透传等往返语义已有 S08 回归测试兜底)。
    /// 关闭静默(accepted=false)写 nil:encodeIfPresent 省 key,回到老盘 payload 形状。
    /// snapshot 缺失 → throw(触点状态错乱,显式暴露不静默)。
    func setHourUnknownAccepted(contentHash: String, accepted: Bool) throws {
        let desc = FetchDescriptor<ChartSnapshot>(
            predicate: #Predicate { $0.contentHash == contentHash }
        )
        guard let snapshot = try context.fetch(desc).first else {
            throw AddHourError.targetSnapshotMissing(contentHash: contentHash)
        }
        var response = try decodeResponse(from: snapshot)
        response.hourUnknownAccepted = accepted ? true : nil
        snapshot.payload = try APICoder.encoder.encode(response)
        try context.save()
        AppLogger.persistence.info(
            "op=chartSnapshot.setHourUnknownAccepted hash=\(contentHash, privacy: .public) accepted=\(accepted, privacy: .public)"
        )
    }

    // MARK: - 出生信息请求重建(D4 B1)

    /// 出生信息请求重建(与 `archivedDisplayRequest` 的关键差异:本请求会
    /// 回传后端 /api/interpret,服务端据此重算命盘并核对 content_hash)。
    /// birthDatetime 用存档的原钟面(archived_birth_datetime,3695b6a 起 upsert
    /// 注入;真太阳时派生的近似钟面在 DST 边界不可靠,不用),geonameId 用
    /// archived_geoname_id;hourKnown/lateNight 从 payload 回读(时辰未知盘的
    /// 12:00 占位钟面 + hourKnown=false + lateNight 同输入必同 hash)。
    /// 原料缺失 → nil(更早快照,调用方走「请重新排盘」出口)。
    /// 静态重建本体(与实例方法 `birthRequest(contentHash:)` 区分命名:那个负责查档 + decode)。
    private static func rebuiltBirthRequest(
        snapshot: ChartSnapshot, response: BaziResponse
    ) -> BaziCalculateRequest? {
        guard let wall = response.archivedBirthDatetime,
              let tzName = snapshot.cityTimezone,
              TimeZone(identifier: tzName) != nil
        else { return nil }
        return BaziCalculateRequest(
            birthDatetime: wall,
            timezone: tzName,
            gender: snapshot.gender,
            longitude: snapshot.cityLongitude,
            latitude: snapshot.cityLatitude,
            placeName: snapshot.cityName,
            geonameId: response.archivedGeonameId,
            ziHourRule: snapshot.ziHourRule,
            hourKnown: response.isHourKnown,
            lateNight: response.lateNight,
            // D2:偏移只来自服务端的排盘响应(payload 原样存档),这里原样回传——
            // 同一张盘的 hash 与命盘不再随服务端 tzdata 修订而变
            utcOffsetSeconds: response.utcOffsetSeconds
        )
    }
}

// MARK: - 存档请求重建(2026-08-16 深度解析直读存档)

extension ChartSnapshot {

    /// 只解存档注入的两个键(出生钟面 / 城市 id)的最小 payload 视图(A2):键名映射与
    /// BaziResponse 的 CodingKeys 同款(显式 snake_case),缺 key → nil(decodeIfPresent
    /// 语义由 Optional 承载)。
    private struct ArchivedBirth: Decodable {
        let archivedBirthDatetime: String?
        let archivedGeonameId: Int?
        enum CodingKeys: String, CodingKey {
            case archivedBirthDatetime = "archived_birth_datetime"
            case archivedGeonameId = "archived_geoname_id"
        }
    }

    /// 出生地的城市库 id(自定义地点 / 老快照 / payload 损坏 → nil)。展示用:英文界面
    /// 按它把存档的中文地名换成英文名(`BirthPlaceName`)。
    var archivedGeonameId: Int? {
        do {
            return try APICoder.decoder.decode(ArchivedBirth.self, from: payload).archivedGeonameId
        } catch {
            AppLogger.persistence.error(
                "op=chartSnapshot.archivedGeonameId payload_decode_failed hash=\(self.contentHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            return nil
        }
    }

    /// 从存档字段重建 BaziCalculateRequest(与 `decodeResponse(from:)` 配对,
    /// 共同支撑「深度解析 Tab 直读存档,不重复填表」)。
    ///
    /// **用途边界(重要)**:此请求只喂给展示层——下游只读出生钟面 / 性别 / 地名 /
    /// 城市 id / 经度(ChartHeaderView、深度主页);发往后端的重算请求另走
    /// `birthRequest(contentHash:)`(D4 B1)。**绝不回传 /api/bazi/calculate**:
    /// birthDatetime 老快照由真太阳时(birthSolarTime)在出生城市时区下派生,
    /// 是近似钟面,不是用户当初输入的裸墙钟(S02 契约),用它重排会得到错误的
    /// contentHash。
    ///
    /// 字段映射:cityLongitude→longitude、cityLatitude→latitude、cityName→placeName、
    /// cityTimezone→timezone(老快照 nil 兜底设备时区)、payload 的 archived_geoname_id→
    /// geonameId(英文界面查英文城市名用,不参与任何计算)。
    /// 时辰未知存档字段(hour_known / late_night)**不在此重建**——它们只活在
    /// payload(decodeResponse 可读,BaziResponse.isHourKnown / lateNight);
    /// display request 的 hourKnown 保持默认 true,不参与任何计算(见上用途边界)。
    var archivedDisplayRequest: BaziCalculateRequest {
        // 标识符只解析一次,timezone 字段与 formatter 共用同一结果:
        // cityTimezone 为 nil(老快照)或非法标识符(损坏数据)时统一兜底设备
        // 时区,避免「timezone 声明 X、birthDatetime 却按设备时区渲染」的自相矛盾。
        let resolvedTZ = cityTimezone.flatMap(TimeZone.init(identifier:)) ?? .current
        let tzName = resolvedTZ.identifier
        // A2(2026-11-06):hero「出生时刻」优先取存档 payload 的**精确钟面**
        // archived_birth_datetime(3695b6a 起随 upsert 注入,就是用户当初输入的
        // 裸墙钟);仅老 payload 缺 key 时回退真太阳时近似派生(现状)。
        // 只解用到的键(镜像 BaziResponse 的 CodingKeys 映射):无关字段损坏不牵连
        // 本请求误回退,解码也无需扫全量;老 payload 缺 key 解码为 nil 不 crash,
        // payload 整体非 JSON(损坏)显式记日志后回退派生值——展示层兜底,不断头。
        var archived: ArchivedBirth? = nil
        do {
            archived = try APICoder.decoder.decode(ArchivedBirth.self, from: payload)
        } catch {
            AppLogger.persistence.error(
                "op=chartSnapshot.archivedDisplayRequest payload_decode_failed hash=\(self.contentHash, privacy: .public) error=\(String(describing: error), privacy: .public) — 回退真太阳时近似钟面"
            )
        }
        if let archivedWall = archived?.archivedBirthDatetime, !archivedWall.isEmpty {
            return BaziCalculateRequest(
                birthDatetime: archivedWall,
                timezone: tzName,
                gender: gender,
                longitude: cityLongitude,
                latitude: cityLatitude,
                placeName: cityName,
                geonameId: archived?.archivedGeonameId,
                ziHourRule: ziHourRule
            )
        }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        formatter.timeZone = resolvedTZ
        return BaziCalculateRequest(
            birthDatetime: formatter.string(from: birthSolarTime),
            timezone: tzName,
            gender: gender,
            longitude: cityLongitude,
            latitude: cityLatitude,
            placeName: cityName,
            geonameId: archived?.archivedGeonameId,
            ziHourRule: ziHourRule
        )
    }

    /// T5(2026-11-22 竞品差评对照):出生**钟面**日期组件(年/月/日/时/分)。
    /// 复用 ArchivedBirth 读 archived_birth_datetime(用户当初输入的裸墙钟),
    /// **UTC 锁定**解析(与 ChartHeaderView.heroDate 同口径,不做任何时区换算)。
    /// 老 payload 缺 key / 字符串非法 → 记日志后 nil(调用方回退 birthSolarTime +
    /// 出生地时区的现状口径,回退处打 info 日志)。**只作展示用途**(命主行年份 /
    /// 合盘名单日期),不参与任何计算——birthSolarTime 在校正推过午夜时日期会
    /// 偏一天(美国夏令时下钟表 00:00–01:40 出生很常见),拿它当「出生日期」
    /// 显示正是竞品「把我的出生时间改了」差评的同类症状。
    var wallBirthDateComponents: DateComponents? {
        var wall: String? = nil
        do {
            wall = try APICoder.decoder
                .decode(ArchivedBirth.self, from: payload).archivedBirthDatetime
        } catch {
            // 对齐 archivedDisplayRequest 写法:带上 error 详情,区分非 JSON/类型不符
            AppLogger.persistence.error(
                "op=chartSnapshot.wallBirthDateComponents payload_decode_failed hash=\(self.contentHash, privacy: .public) error=\(String(describing: error), privacy: .public) — 调用方回退真太阳时口径"
            )
            return nil
        }
        // 缺 key/空串 → 静默 nil(老快照常态,消费方 info 日志留痕);
        // 字符串非法 → heroDate 内部已记 parse_failed(raw=),此处不重复
        guard let wall, !wall.isEmpty,
              let date = ChartHeaderView.heroDate(fromBirthDatetime: wall) else {
            return nil
        }
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(identifier: "UTC")!
        return cal.dateComponents([.year, .month, .day, .hour, .minute], from: date)
    }

    /// T5 便捷形态:「yyyy-MM-dd」钟面日期串(nil = 老快照,调用方自选回退)。
    var wallBirthDateText: String? {
        guard let c = wallBirthDateComponents,
              let y = c.year, let m = c.month, let d = c.day else { return nil }
        return String(format: "%04d-%02d-%02d", y, m, d)
    }

    /// S10 补时辰重算请求(编辑场景隔离,生肖决策 Q20:本入口只管补时辰)。
    ///
    /// 「原出生日期 + 新时辰 + 原 gender/place」→ `hourKnown=true`、`lateNight`
    /// 作废清 nil(补的是确定时辰,D3 二值问题只为日柱歧义判断,时辰确定后无意义)。
    ///
    /// **日期来源**(与 `archivedDisplayRequest` 的用途边界关键差异):本请求**会**
    /// 回传 /api/bazi/calculate,日期必须精确——时辰未知盘的 `birthSolarTime` 是
    /// request 的 12:00 占位钟面按出生地时区解析的「出生日期锚点」(S05 存档回退
    /// 路径),取其**日期分量**(出生地钟面)即用户当初输入的真实日期,不经真太阳时
    /// 近似。时辰分量由调用方传入(wheel/时辰快捷选的出生地钟面时分)。
    /// T5 注:与展示点的 `wallBirthDateText` 无关——时辰未知盘的 birthSolarTime
    /// 是占位钟面而非校正值,日期即用户输入原值,此处**有意**继续用它。
    ///
    /// `cityTimezone` nil / 非法标识符 → 显式 throw:时辰未知盘不可能早于 S03
    /// (timezone 自 S03 起必存档),出现即数据损坏,不用设备时区静默兜底
    /// (CLAUDE.md 错误显式传播)。
    ///
    /// `geonameId` 随新盘带下去(展示元数据,不参与 content_hash):丢了的话,补完时辰的
    /// 新盘在英文界面查不到英文城市名。
    func addHourRequest(hour: Int, minute: Int) throws -> BaziCalculateRequest {
        guard let tzName = cityTimezone, let tz = TimeZone(identifier: tzName) else {
            throw AddHourError.timezoneMissing(contentHash: contentHash)
        }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = tz
        var comps = calendar.dateComponents([.year, .month, .day], from: birthSolarTime)
        comps.hour = hour
        comps.minute = minute
        comps.second = 0
        guard let combined = calendar.date(from: comps) else {
            throw AddHourError.combineFailed(contentHash: contentHash)
        }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        formatter.timeZone = tz
        return BaziCalculateRequest(
            birthDatetime: formatter.string(from: combined),
            timezone: tzName,
            gender: gender,
            longitude: cityLongitude,
            latitude: cityLatitude,
            placeName: cityName,
            geonameId: archivedGeonameId,
            ziHourRule: ziHourRule,
            hourKnown: true,
            lateNight: nil
        )
    }
}
