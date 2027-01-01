import Foundation
import SwiftData
import XCTest
@testable import QiCompass

/// TASK-49.1:正在看的别人的盘(本机记录)+ 「现在看的是哪张盘」判定。
///
/// `UserSnapshotLink` 只代表用户自己的盘;看别人只在本机 UserDefaults 记一份
/// (content_hash, 称呼),三页都经 `CurrentChartResolver` 取当前盘。
@MainActor
final class ViewedChartTests: XCTestCase {

    private var container: ModelContainer!
    private var context: ModelContext!
    private var chartStore: ChartSnapshotStore!
    private var linkStore: UserSnapshotLinkStore!
    private var service: ChartReplacementService!
    /// 隔离 suite(本类型自己的存取 / 判定用例)
    private var defaults: UserDefaults!

    private let own = String(repeating: "a", count: 64)
    private let mom = String(repeating: "b", count: 64)
    private let newer = String(repeating: "c", count: 64)

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        context = container.mainContext
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        let interpretStore = InterpretationCacheStore(context: context)
        let dailyStore = DailyFortuneSnapshotStore(context: context)
        let compatibilityStore = CompatibilitySnapshotStore(context: context)
        service = ChartReplacementService(
            linkStore: linkStore, interpretStore: interpretStore,
            dailyStore: dailyStore, compatibilityStore: compatibilityStore)
        defaults = TestCharts.isolatedDefaults()
        // `replaceLocally` 内部的 remap 一律走 .standard(与合盘名单 / M4·M5 同款):
        // 测试前后清干净,不与其它用例串扰
        clearStandardDomains()
    }

    override func tearDownWithError() throws {
        clearStandardDomains()
        TestCharts.removeIsolatedSuites()
        service = nil
        container = nil
        super.tearDown()
    }

    /// tearDown 直接删 key 不走 `clear()`:那会发 viewedChartChanged,测试宿主里
    /// 还挂着的页面会白跑一轮 resolve。
    private func clearStandardDomains() {
        UserDefaults.standard.removeObject(forKey: ViewedChartPersistence.key)
        PurchasedChartNames.clear(.standard)
        CompatibilityRosterPersistence.clear()
        DeepUserInputPersistence.clearAll()
    }

    // MARK: - 夹具

    private func makeResolver() -> CurrentChartResolver {
        CurrentChartResolver(linkStore: linkStore, chartStore: chartStore, defaults: defaults)
    }

    /// 建自己的盘(有 link)+ 妈妈的盘(无 link),记录指向妈妈。
    private func seedOwnAndMom() throws {
        try TestCharts.archive(own, in: chartStore)
        try TestCharts.archive(mom, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
    }

    /// 数 viewedChartChanged 发了几次(退出作用域时移除观察者)。
    private func countChartChangedNotifications(_ body: () throws -> Void) rethrows -> Int {
        let counter = NotificationCounter()
        let token = NotificationCenter.default.addObserver(
            forName: .viewedChartChanged, object: nil, queue: nil
        ) { _ in counter.count += 1 }
        defer { NotificationCenter.default.removeObserver(token) }
        try body()
        return counter.count
    }

    /// 观察者闭包是 @Sendable:计数器按 unchecked Sendable 标注(只在主线程同步回调里写)
    private final class NotificationCounter: @unchecked Sendable {
        var count = 0
    }

    // MARK: - 存取

    func testSaveLoadRoundTrip() throws {
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
        let chart = ViewedChart(contentHash: mom, alias: "妈妈")
        try ViewedChartPersistence.save(chart, to: defaults)
        XCTAssertEqual(ViewedChartPersistence.load(from: defaults), chart)
    }

    func testLoadCorruptedDataClearsRecordAndReturnsNil() {
        defaults.set(Data("not json".utf8), forKey: ViewedChartPersistence.key)
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
        XCTAssertNil(defaults.data(forKey: ViewedChartPersistence.key), "损坏的记录要清掉,不能每次读都再报一遍")
    }

    func testClearWithoutRecordPostsNoNotification() {
        let posts = countChartChangedNotifications {
            ViewedChartPersistence.clear(defaults)
        }
        XCTAssertEqual(posts, 0)
    }

    func testClearWithRecordPostsNotification() throws {
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        let posts = countChartChangedNotifications {
            ViewedChartPersistence.clear(defaults)
        }
        XCTAssertEqual(posts, 1)
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
    }

    func testReturnToOwnClearsRecordAndPostsReturnedNotification() throws {
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        let returned = NotificationCounter()
        let token = NotificationCenter.default.addObserver(
            forName: .returnedToOwnChart, object: nil, queue: nil
        ) { _ in returned.count += 1 }
        defer { NotificationCenter.default.removeObserver(token) }
        ViewedChartPersistence.returnToOwn(defaults)
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
        XCTAssertEqual(returned.count, 1)
    }

    func testRenameOnlyAliasStillPostsNotification() throws {
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        let posts = try countChartChangedNotifications {
            try ViewedChartPersistence.rename(to: "母亲", in: defaults)
        }
        XCTAssertEqual(ViewedChartPersistence.load(from: defaults), .init(contentHash: mom, alias: "母亲"))
        XCTAssertEqual(posts, 1, "只改名也要通知:页面顶上那行写的是称呼")
    }

    func testRenameWithoutRecordDoesNothing() throws {
        let posts = try countChartChangedNotifications {
            try ViewedChartPersistence.rename(to: "母亲", in: defaults)
        }
        XCTAssertEqual(posts, 0)
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
    }

    func testRemapHashFollowsOnlyWhenRecordMatches() throws {
        // 没有记录:什么都不做
        var posts = try countChartChangedNotifications {
            try ViewedChartPersistence.remapHash(from: mom, to: newer, in: defaults)
        }
        XCTAssertEqual(posts, 0)
        // 记录是别的盘:不动
        try ViewedChartPersistence.save(.init(contentHash: own, alias: "我自己"), to: defaults)
        posts = try countChartChangedNotifications {
            try ViewedChartPersistence.remapHash(from: mom, to: newer, in: defaults)
        }
        XCTAssertEqual(posts, 0)
        XCTAssertEqual(ViewedChartPersistence.load(from: defaults)?.contentHash, own)
        // 记录就是老盘:跟到新 hash,称呼不变,发通知
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        posts = try countChartChangedNotifications {
            try ViewedChartPersistence.remapHash(from: mom, to: newer, in: defaults)
        }
        XCTAssertEqual(posts, 1)
        XCTAssertEqual(ViewedChartPersistence.load(from: defaults), .init(contentHash: newer, alias: "妈妈"))
    }

    // MARK: - 判定(2.3 表逐行)

    func testResolveReturnsNilAndClearsRecordWhenThereIsNoOwnChart() throws {
        try TestCharts.archive(mom, in: chartStore)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)

        XCTAssertNil(try makeResolver().resolve())
        XCTAssertNil(ViewedChartPersistence.load(from: defaults), "没有自己的盘时记录要清掉")
    }

    func testResolveReturnsOwnWhenThereIsNoRecord() throws {
        try TestCharts.archive(own, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")

        let current = try makeResolver().resolve()
        XCTAssertEqual(current, CurrentChart(contentHash: own, owner: .own, ownHash: own))
        XCTAssertNil(current?.otherAlias)
    }

    func testResolveReturnsOwnAndClearsRecordWhenRecordIsOwnChart() throws {
        try TestCharts.archive(own, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
        try ViewedChartPersistence.save(.init(contentHash: own, alias: "妈妈"), to: defaults)

        let current = try makeResolver().resolve()
        XCTAssertEqual(current?.owner, .own)
        XCTAssertEqual(current?.ownHash, own)
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
    }

    func testResolveReturnsOwnAndClearsRecordWhenViewedChartIsMissing() throws {
        try TestCharts.archive(own, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
        // 记录指向一张本机没有的盘(不存档)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)

        let current = try makeResolver().resolve()
        XCTAssertEqual(current, CurrentChart(contentHash: own, owner: .own, ownHash: own))
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
    }

    func testResolveReturnsOwnAndClearsRecordWhenViewedChartPayloadIsUndecodable() throws {
        try TestCharts.archive(own, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
        // 存档在,但 payload 不是 BaziResponse
        context.insert(ChartSnapshot(
            contentHash: mom, birthSolarTime: .now, gender: "female", cityLongitude: 116.4,
            ziHourRule: "zi_next_day", calcRuleSnapshot: Data(), payload: Data("garbage".utf8)))
        try context.save()
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)

        let current = try makeResolver().resolve()
        XCTAssertEqual(current?.owner, .own)
        XCTAssertNil(ViewedChartPersistence.load(from: defaults))
    }

    func testResolveThrowsWhenTheStoreQueryFails() throws {
        // SwiftData 查询失败在内存容器里造不出来(实体不在 schema 里只返回空、不抛),
        // 用抛错替身锁契约:必须原样上抛——当成「找不到」会把存储故障显示成
        // 「还没有命盘」,清记录的副作用还会把正在看的人抹掉。
        // link 查询出错
        let linkFails = CurrentChartResolver(
            linkStore: ThrowingOwnLinkProvider(error: TestStoreFailure(site: "link")),
            chartStore: chartStore, defaults: defaults)
        XCTAssertThrowsError(try linkFails.resolve()) {
            XCTAssertEqual($0 as? TestStoreFailure, TestStoreFailure(site: "link"))
        }
        // 盘查询出错(记录指向妈妈,查她的盘时抛)
        try TestCharts.archive(own, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        let chartFails = CurrentChartResolver(
            linkStore: linkStore,
            chartStore: ThrowingChartProvider(error: TestStoreFailure(site: "chart")),
            defaults: defaults)
        XCTAssertThrowsError(try chartFails.resolve()) {
            XCTAssertEqual($0 as? TestStoreFailure, TestStoreFailure(site: "chart"))
        }
        XCTAssertEqual(ViewedChartPersistence.load(from: defaults)?.contentHash, mom,
                       "查询出错不清记录:那是「找不到」才做的事")
    }

    func testResolveReturnsOtherWhenRecordPointsToAnotherArchivedChart() throws {
        try seedOwnAndMom()

        let current = try makeResolver().resolve()
        XCTAssertEqual(current?.contentHash, mom)
        XCTAssertEqual(current?.owner, .other(alias: "妈妈"))
        XCTAssertEqual(current?.otherAlias, "妈妈")
        XCTAssertEqual(current?.ownHash, own, "看别人时也带着自己的盘,「已购」归属要用")
        XCTAssertEqual(ViewedChartPersistence.load(from: defaults)?.contentHash, mom, "正常看别人:记录留着")
    }

    func testCurrentChartOtherAliasIsNilForOwn() {
        let own = CurrentChart(contentHash: own, owner: .own, ownHash: own)
        XCTAssertNil(own.otherAlias)
    }

    // MARK: - replaceLocally 跟到新 hash

    func testReplaceLocallyMovesViewedRecordToNewHash() throws {
        try TestCharts.archive(mom, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        // replaceLocally 内部 remap 走 .standard
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))

        _ = try service.replaceLocally(oldHash: mom, newHash: newer, alias: nil)

        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: newer, alias: "妈妈"), "正在看的记录要跟到新 hash,称呼不变")
    }

    func testReplaceLocallyLeavesViewedRecordAloneWhenItIsAnotherChart() throws {
        try TestCharts.archive(own, in: chartStore)
        try TestCharts.archive(mom, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        _ = try linkStore.upsert(userId: UserIdentity.currentUserId, snapshotHash: own, alias: "我自己")
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))

        // 更正自己的出生信息:正在看的妈妈不受影响
        _ = try service.replaceLocally(oldHash: own, newHash: newer, alias: "我自己")

        XCTAssertEqual(ViewedChartPersistence.load(from: .standard)?.contentHash, mom)
    }

    func testReplaceLocallyWithoutRosterRemapKeepsRosterButM4M5AndViewedStillFollow() throws {
        try TestCharts.archive(mom, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        CompatibilityRosterPersistence.saveV2(
            personAHash: mom, context: "general",
            roster: .init(entries: [.archived(snapshotHash: mom), .archived(snapshotHash: newer)],
                          selectedEntryID: nil))
        let m4 = DeepUserInputPersistence.M4Payload(age: 30, concern: "事业方向")
        let m5 = DeepUserInputPersistence.M5Payload(assets: "存款", preference: "稳妥")
        DeepUserInputPersistence.saveM4(m4, contentHash: mom)
        DeepUserInputPersistence.saveM5(m5, contentHash: mom)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))

        _ = try service.replaceLocally(oldHash: mom, newHash: newer, alias: nil, remapRoster: false)

        // 合盘名单不动(更正「看别人的盘」里的人,不是合盘名单里那个人)
        XCTAssertEqual(CompatibilityRosterPersistence.loadPersonAHash(), mom)
        XCTAssertEqual(
            CompatibilityRosterPersistence.loadV2()?.entries,
            [.archived(snapshotHash: mom), .archived(snapshotHash: newer)])
        // M4 / M5 输入照旧跟随;正在看的记录跟到新 hash
        XCTAssertEqual(DeepUserInputPersistence.loadM4(contentHash: newer), m4)
        XCTAssertEqual(DeepUserInputPersistence.loadM5(contentHash: newer), m5)
        XCTAssertEqual(
            ViewedChartPersistence.load(from: .standard),
            .init(contentHash: newer, alias: "妈妈"))
    }

    /// 更正别人的盘(`replaceLocally`)时名字表要**复制**到新 hash(「已购」归属行才认得新盘),
    /// 旧条目留着——购买可能转不走,仍在旧盘上。
    func testReplaceLocallyCopiesPurchasedNameToNewHash() throws {
        try TestCharts.archive(mom, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        PurchasedChartNames.set("妈妈", for: mom)   // 名字表走 .standard(生产路径同款)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"))

        _ = try service.replaceLocally(oldHash: mom, newHash: newer, alias: nil)

        XCTAssertEqual(
            PurchasedChartNames.all(), [mom: "妈妈", newer: "妈妈"],
            "replaceLocally 要把旧 hash 的名字复制到新 hash,旧条目不删")
    }

    // MARK: - deleteIfUnreferenced 把正在看的盘 / 买过命书的别人的盘当「被引用」

    func testDeleteIfUnreferencedKeepsViewedChartAndPurchasedNameCharts() throws {
        try TestCharts.archive(mom, in: chartStore)  // 无 link、无解读
        let interpretStore = InterpretationCacheStore(context: context)
        let dailyStore = DailyFortuneSnapshotStore(context: context)
        let compatibilityStore = CompatibilitySnapshotStore(context: context)

        // 正在看妈妈:不删
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        XCTAssertFalse(try chartStore.deleteIfUnreferenced(
            contentHash: mom, linkStore: linkStore, interpretStore: interpretStore,
            dailyStore: dailyStore, compatibilityStore: compatibilityStore, defaults: defaults))
        XCTAssertNotNil(try chartStore.get(contentHash: mom))

        // 不在看她了,但她买过命书(名字在表里):仍不删
        ViewedChartPersistence.clear(defaults)
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)
        XCTAssertFalse(try chartStore.deleteIfUnreferenced(
            contentHash: mom, linkStore: linkStore, interpretStore: interpretStore,
            dailyStore: dailyStore, compatibilityStore: compatibilityStore, defaults: defaults))
        XCTAssertNotNil(try chartStore.get(contentHash: mom))

        // 两处都没有了:回到原来的规则,删
        PurchasedChartNames.clear(defaults)
        XCTAssertTrue(try chartStore.deleteIfUnreferenced(
            contentHash: mom, linkStore: linkStore, interpretStore: interpretStore,
            dailyStore: dailyStore, compatibilityStore: compatibilityStore, defaults: defaults))
        XCTAssertNil(try chartStore.get(contentHash: mom))
    }

    func testDeleteIfUnreferencedIgnoresRecordsForOtherCharts() throws {
        try TestCharts.archive(mom, in: chartStore)
        try TestCharts.archive(newer, in: chartStore)
        try ViewedChartPersistence.save(.init(contentHash: mom, alias: "妈妈"), to: defaults)
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)

        // 记录与名字都是妈妈的,删另一张没引用的盘照删
        XCTAssertTrue(try chartStore.deleteIfUnreferenced(
            contentHash: newer, linkStore: linkStore,
            interpretStore: InterpretationCacheStore(context: context),
            dailyStore: DailyFortuneSnapshotStore(context: context),
            compatibilityStore: CompatibilitySnapshotStore(context: context),
            defaults: defaults))
    }

    // MARK: - 名字表

    func testPurchasedChartNamesCopyKeepsBothOldAndNewHash() {
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)
        PurchasedChartNames.copyName(from: mom, to: newer, in: defaults)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [mom: "妈妈", newer: "妈妈"])
    }

    func testPurchasedChartNamesCopyDoesNothingWithoutSource() {
        PurchasedChartNames.copyName(from: mom, to: newer, in: defaults)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [:])
    }

    func testPurchasedChartNamesRenameIfPresentOnlyTouchesKnownCharts() {
        PurchasedChartNames.renameIfPresent("母亲", for: mom, in: defaults)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [:], "不在表里的盘不往里加")
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)
        PurchasedChartNames.renameIfPresent("母亲", for: mom, in: defaults)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [mom: "母亲"])
    }

    func testPurchasedChartNamesSetIsIdempotent() {
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [mom: "妈妈"])
    }

    func testPurchasedChartNamesCorruptedDataClearsAndReturnsEmpty() {
        defaults.set(Data("[1,2".utf8), forKey: PurchasedChartNames.key)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [:])
        XCTAssertNil(defaults.data(forKey: PurchasedChartNames.key))
    }

    func testPurchasedChartNamesClear() {
        PurchasedChartNames.set("妈妈", for: mom, in: defaults)
        PurchasedChartNames.clear(defaults)
        XCTAssertEqual(PurchasedChartNames.all(defaults), [:])
    }
}

// MARK: - 抛错替身(制造 SwiftData 查询失败;内存容器造不出这种失败)

private struct TestStoreFailure: Error, Equatable {
    let site: String
}

@MainActor
private final class ThrowingOwnLinkProvider: OwnLinkProviding {
    private let error: TestStoreFailure
    init(error: TestStoreFailure) { self.error = error }
    func latestLink() throws -> UserSnapshotLink? { throw error }
}

@MainActor
private final class ThrowingChartProvider: ArchivedChartProviding {
    private let error: TestStoreFailure
    init(error: TestStoreFailure) { self.error = error }
    func get(contentHash: String) throws -> ChartSnapshot? { throw error }
    func decodeResponse(from snapshot: ChartSnapshot) throws -> BaziResponse { throw error }
}
