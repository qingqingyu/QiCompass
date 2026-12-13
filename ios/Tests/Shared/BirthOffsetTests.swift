import SwiftData
import XCTest
@testable import QiCompass

/// 出生时刻的 UTC 偏移(D2 / TASK-32.7):偏移只来自服务端的排盘响应,存进快照 payload,
/// 之后带出生信息的请求原样回传;iOS 不自己算。另锁 D1 的「秒必须为 0」在各构造点成立。
@MainActor
final class BirthOffsetTests: XCTestCase {

    private var container: ModelContainer!
    private var chartStore: ChartSnapshotStore!

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        chartStore = ChartSnapshotStore(context: container.mainContext)
    }

    override func tearDownWithError() throws {
        chartStore = nil
        container = nil
        try super.tearDown()
    }

    // MARK: - 重建请求带偏移

    func testRebuiltRequestCarriesServerOffset() throws {
        try TestCharts.archive("offset_28800", in: chartStore, utcOffsetSeconds: 28800)
        let request = try XCTUnwrap(chartStore.birthRequest(contentHash: "offset_28800"))
        XCTAssertEqual(request.utcOffsetSeconds, 28800)
        XCTAssertEqual(request.birthDatetime, "1990-03-15T14:30:00")
    }

    func testRebuiltRequestPreservesNonRoundOffset() throws {
        // 战时 / 历史地方平时偏移不是整分钟;原样回传,不舍入不改写
        for offset in [-18_000, 19_800, 3_600, -900] {
            let hash = "offset_\(offset)"
            try TestCharts.archive(hash, in: chartStore, utcOffsetSeconds: offset)
            let request = try XCTUnwrap(chartStore.birthRequest(contentHash: hash))
            XCTAssertEqual(request.utcOffsetSeconds, offset)
        }
    }

    func testOffsetRoundTripsThroughArchivedPayload() throws {
        try TestCharts.archive("offset_roundtrip", in: chartStore, utcOffsetSeconds: 19_800)
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: "offset_roundtrip"))
        let payload = try JSONSerialization.jsonObject(with: snapshot.payload) as? [String: Any]
        XCTAssertEqual(payload?["utc_offset_seconds"] as? Int, 19_800, "偏移随 payload 原样存档")
        XCTAssertEqual(chartStore.utcOffsetSeconds(contentHash: "offset_roundtrip"), 19_800)
    }

    func testOffsetLookupReturnsNilForMissingOrUndecodableSnapshot() throws {
        XCTAssertNil(chartStore.utcOffsetSeconds(contentHash: "no_such_chart"))
        let snapshot = try XCTUnwrap(TestCharts.response(contentHash: "offset_broken"))
        _ = try chartStore.upsert(response: snapshot, request: TestCharts.request())
        let stored = try XCTUnwrap(chartStore.get(contentHash: "offset_broken"))
        stored.payload = Data("not json".utf8)
        try container.mainContext.save()
        XCTAssertNil(chartStore.utcOffsetSeconds(contentHash: "offset_broken"))
    }

    // MARK: - 首次排盘不带偏移

    func testNewEntryRequestOmitsOffsetOnTheWire() throws {
        let request = TestCharts.request()  // 未带偏移 = 新录入 / 修改出生信息的首次排盘
        XCTAssertNil(request.utcOffsetSeconds)
        let json = try APICoder.encoder.encode(request)
        let object = try JSONSerialization.jsonObject(with: json) as? [String: Any]
        XCTAssertNil(object?["utc_offset_seconds"], "nil 不发送这个键(后端按 tzdata 解析)")
    }

    func testAddHourRequestDoesNotCarryOffset() throws {
        // 补时辰是首次排盘:不带偏移(此前那张是时辰未知盘,占位时刻的偏移对新盘无意义)
        try TestCharts.archive("addhour_base", in: chartStore)
        let snapshot = try XCTUnwrap(chartStore.get(contentHash: "addhour_base"))
        let request = try XCTUnwrap(snapshot.addHourRequest(hour: 14, minute: 30))
        XCTAssertNil(request.utcOffsetSeconds)
        XCTAssertTrue(request.birthDatetime.hasSuffix("14:30:00"))
        XCTAssertTrue(request.hourKnown)
    }

    // MARK: - 合盘 B 盘

    func testPersonBCarriesOffsetOnlyWhenResolvedChartExists() throws {
        try TestCharts.archive("partner_b", in: chartStore, utcOffsetSeconds: 32_400)
        let input = PersonBInput(
            birthDatetime: "1988-05-15T08:00:00", timezone: "Asia/Shanghai",
            gender: "female", longitude: 121.47)

        // 名单条目有已解析的盘:从那张盘的快照里取偏移带上,其余字段原样
        let carried = CompatibilityViewModel.personBInputCarryingOffset(
            input, resolvedContentHash: "partner_b", chartStore: chartStore)
        XCTAssertEqual(carried, input.withUtcOffsetSeconds(32_400))
        XCTAssertEqual(carried.birthDatetime, input.birthDatetime)
        XCTAssertEqual(carried.timezone, input.timezone)

        // 没有 resolvedContentHash(首次输入):不带
        let firstTime = CompatibilityViewModel.personBInputCarryingOffset(
            input, resolvedContentHash: nil, chartStore: chartStore)
        XCTAssertNil(firstTime.utcOffsetSeconds)
        XCTAssertEqual(firstTime, input)

        // 有 resolvedContentHash 但那张盘在本机取不到偏移(快照缺失 / 损坏):不带
        let missing = CompatibilityViewModel.personBInputCarryingOffset(
            input, resolvedContentHash: "no_such_chart", chartStore: chartStore)
        XCTAssertNil(missing.utcOffsetSeconds)

        // 入参已带偏移:原样返回,不用快照里的值改写
        let alreadyCarried = input.withUtcOffsetSeconds(0)
        XCTAssertEqual(
            CompatibilityViewModel.personBInputCarryingOffset(
                alreadyCarried, resolvedContentHash: "partner_b", chartStore: chartStore),
            alreadyCarried)
    }

    func testCompatibilityRequestEncodesPersonBOffsetOnTheWire() throws {
        // 解析过的对方(B 盘)上线路:person_b 里带 utc_offset_seconds
        let personB = PersonBInput(
            birthDatetime: "1988-05-15T08:00:00", timezone: "Asia/Shanghai",
            gender: "female", longitude: 121.47, utcOffsetSeconds: 32_400)
        let request = CompatibilityRequest(
            personAHash: "a", personB: personB,
            chartPayloadA: ChartPayloadDTO.compatibilityPayload(
                from: TestCharts.response(contentHash: "a")),
            context: "general")
        let object = try JSONSerialization.jsonObject(with: APICoder.encoder.encode(request)) as? [String: Any]
        let personBJSON = try XCTUnwrap(object?["person_b"] as? [String: Any])
        XCTAssertEqual(personBJSON["utc_offset_seconds"] as? Int, 32_400)
    }

    func testPersonBInputEncodesOffsetOnlyWhenPresent() throws {
        let plain = PersonBInput(
            birthDatetime: "1988-05-15T08:00:00", timezone: "Asia/Shanghai",
            gender: "female", longitude: 121.47)
        let withOffset = plain.withUtcOffsetSeconds(-14_400)

        let plainJSON = try JSONSerialization.jsonObject(with: APICoder.encoder.encode(plain)) as? [String: Any]
        XCTAssertNil(plainJSON?["utc_offset_seconds"])
        let offsetJSON = try JSONSerialization.jsonObject(with: APICoder.encoder.encode(withOffset)) as? [String: Any]
        XCTAssertEqual(offsetJSON?["utc_offset_seconds"] as? Int, -14_400)
    }

    // MARK: - 响应解码:偏移必有,缺 key 即失败

    func testResponseRoundTripsOffset() throws {
        let decoded = try APICoder.decoder.decode(
            BaziResponse.self,
            from: APICoder.encoder.encode(TestCharts.response(contentHash: "rt", utcOffsetSeconds: -18_000)))
        XCTAssertEqual(decoded.utcOffsetSeconds, -18_000)
    }

    func testResponseWithoutOffsetFailsToDecode() throws {
        // 旧快照(没有 utc_offset_seconds):hash 公式已变,对不上任何盘 → 解码失败,
        // 调用方走「请重新排盘」出口。不给默认值兜底(0 会静默算出别的 hash)。
        let full = try APICoder.encoder.encode(TestCharts.response(contentHash: "legacy"))
        var object = try XCTUnwrap(JSONSerialization.jsonObject(with: full) as? [String: Any])
        object.removeValue(forKey: "utc_offset_seconds")
        let stripped = try JSONSerialization.data(withJSONObject: object)
        XCTAssertThrowsError(try APICoder.decoder.decode(BaziResponse.self, from: stripped))
    }
}
