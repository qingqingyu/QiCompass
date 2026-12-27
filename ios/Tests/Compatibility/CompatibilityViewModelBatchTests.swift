import SwiftData
import XCTest
@testable import QiCompass

/// 合盘多选改造 S01 — VM 名单管理 + 名单空拦截 + 上限 8 单元测试。
///
/// 覆盖决策:
/// - D1:A 盘保持单选(自己不可入名单)
/// - D2:名单上限 8(存档勾选 + 临时输入合计)
/// - D6:临时人不建 UserSnapshotLink(本测试断言 roster 内 .temp 不依赖 link)
/// - D13:名单空校验拦截
///
/// **不覆盖**(留后续 slice):
/// - 串行批量调用顺序 / i/N 进度:需 mock orchestrator → 后续提取 protocol
/// - 模式 A/B 请求构造正确性:同上
@MainActor
final class CompatibilityViewModelBatchTests: XCTestCase {

    private var container: ModelContainer!
    /// 翻译链测试用(translateResponder 注入 + 请求记录断言;双方合并去重)
    private var apiClient: MockAPIClient!
    private var orchestrator: CompatibilityOrchestrator!
    private var chartStore: ChartSnapshotStore!
    private var compatibilityStore: CompatibilitySnapshotStore!
    private var entitlementStore: EntitlementStore!
    private var vm: CompatibilityViewModel!
    /// #13 自动起链测试用(耗尽/前置断言;隔离 suite,创建即清域)
    private var counter: DailyReadCounter!
    /// #13 缓存命中测试用(预置 24h 内缓存行)
    private var interpretStore: InterpretationCacheStore!

    override func setUpWithError() throws {
        try super.setUpWithError()
        // 防止上个测试的 UserDefaults 持久化污染本测试
        CompatibilityRosterPersistence.clear()
        container = try ModelContainerFactory.makeInMemory()
        let context = container.mainContext
        chartStore = ChartSnapshotStore(context: context)
        compatibilityStore = CompatibilitySnapshotStore(context: context)
        entitlementStore = EntitlementStore(modelContext: context)
        // Orchestrator 依赖 APIClient 等,本测试不触发 compute() 内的 orchestrator.runDeterministic,
        // 所以注入一个最小可用实例。APIClient 用 MockAPIClient(不会被调用)。
        apiClient = MockAPIClient()
        interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        counter = DailyReadCounter.makeIsolatedForTesting()
        let reader = CachedInterpretationReader(
            identityResolver: identityResolver,
            cacheStore: interpretStore
        )
        orchestrator = CompatibilityOrchestrator(
            apiClient: apiClient,
            compatibilityStore: compatibilityStore,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: counter,
            interpretationReader: reader
        )
        vm = CompatibilityViewModel(
            orchestrator: orchestrator,
            chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            entitlementStore: entitlementStore,
            modelContext: context
        )
        // 2026-09-19 性别去默认值:产品默认 nil(未选必选);本套件多数用例聚焦名单机制,
        // 脚手架统一给「已选男」走通添加链路,未选拦截专项用例显式回 nil 验证
        vm.tempGender = "male"
    }

    override func tearDownWithError() throws {
        vm = nil
        orchestrator = nil
        apiClient = nil
        chartStore = nil
        compatibilityStore = nil
        entitlementStore = nil
        container = nil
        // S06 测试会写 UserDefaults.standard,清掉避免污染其他测试
        CompatibilityRosterPersistence.clear()
        super.tearDown()
    }

    // MARK: - D2 名单上限 8

    func testRosterMax_常量等于8() {
        XCTAssertEqual(CompatibilityViewModel.rosterMax, 8, "决策 D2 名单上限 = 8(全局池 10/天 配套)")
    }

    // MARK: - toggleArchived(决策 D1 自己不入名单 / D2 上限 8)

    func testToggleArchived_加入并移除() {
        // 模拟 A 盘 = "hash_a",勾选 hash_b
        vm.archivedCharts = [
            Self.makeChart(hash: "hash_a", alias: "A"),
            Self.makeChart(hash: "hash_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0

        vm.toggleArchived(hash: "hash_b")
        XCTAssertEqual(vm.roster.count, 1)
        XCTAssertTrue(vm.selectedArchivedHashes.contains("hash_b"))

        vm.toggleArchived(hash: "hash_b")
        XCTAssertEqual(vm.roster.count, 0)
        XCTAssertTrue(vm.selectedArchivedHashes.isEmpty)
    }

    func testToggleArchived_排除A盘自己() {
        // 决策 D1 红线:A 盘自己不可入名单
        vm.archivedCharts = [
            Self.makeChart(hash: "hash_a", alias: "A"),
            Self.makeChart(hash: "hash_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0
        XCTAssertEqual(vm.currentPersonAHash, "hash_a")

        vm.toggleArchived(hash: "hash_a")  // 勾 A 盘自己 → 拒绝
        XCTAssertTrue(vm.roster.isEmpty, "A 盘自己不可入名单")
    }

    func testToggleArchived_单选换选_原池行让位移出名单() {
        // 2026-09-07 单选:池行「成员资格 ⇔ 勾选」不变量保留——点选另一位时
        // 原池行随取消勾选移出名单(候选区仍有该行,可再点回)
        vm.archivedCharts = [
            Self.makeChart(hash: "hash_a", alias: "A"),
            Self.makeChart(hash: "hash_b", alias: "B"),
            Self.makeChart(hash: "hash_c", alias: "C"),
        ]
        vm.selectedChartAIndex = 0

        vm.toggleArchived(hash: "hash_b")
        XCTAssertEqual(vm.roster.count, 1)
        XCTAssertEqual(vm.selectedArchivedHashes, ["hash_b"])

        vm.toggleArchived(hash: "hash_c")  // 换选:B 让位(池行)移出名单
        XCTAssertEqual(vm.roster.count, 1, "单选:换选不叠名")
        XCTAssertEqual(vm.selectedArchivedHashes, ["hash_c"])
        XCTAssertFalse(vm.roster.contains { $0.archivedSnapshotHash == "hash_b" },
                       "原池行随取消勾选移出名单")
    }

    func testToggleArchived_名单满_点选池行拒绝() {
        // 2026-09-07 单选改写原「8 池行叠满」用例:池行恒 ≤1 位在名单,
        // 上限场景 = 8 位临时人成员 + 点选池行(第 9 名)→ rosterMax 守卫拒绝
        vm.archivedCharts = [
            Self.makeChart(hash: "h_a", alias: "A"),
            Self.makeChart(hash: "h_pool", alias: "P"),
        ]
        vm.selectedChartAIndex = 0
        for i in 0..<8 {
            vm.tempBirthDate = Date(timeIntervalSince1970: TimeInterval(638_000_000 + i * 86400))
            vm.tempPlace = .city(Self.makePlace(displayName: "城市\(i)", gid: 200 + i))
            try? vm.addTempToRoster()
        }
        XCTAssertEqual(vm.roster.count, 8, "前置:8 位临时人成员")

        vm.toggleArchived(hash: "h_pool")
        XCTAssertEqual(vm.roster.count, 8, "第 9 名必须被拒绝(D2 上限)")
        XCTAssertTrue(vm.selectedEntryIds.isEmpty, "拒绝路径不得留下勾选")
    }

    // MARK: - 测试 fixture(S04:结构化地点)

    /// 构造测试用 CityRecord(默认北京坐标)。
    private static func makePlace(displayName: String, longitude: Double = 116.4074,
                                  timezone: String = "Asia/Shanghai", gid: Int = 1) -> CityRecord {
        CityRecord(
            geonameId: gid, name: displayName, nameZh: displayName, countryCode: "CN",
            admin1Name: nil, countryNameZh: "中国", latitude: 39.9042, longitude: longitude,
            timezone: timezone, population: 1_000_000, isCN: true
        )
    }

    /// wall 钟面串 → Date(测试侧独立实现,不引被测同源函数)。
    /// 与 VM.wallClockDate 同格式:POSIX + "yyyy-MM-dd'T'HH:mm:ss" + 出生地时区。
    private static func wallClockParse(_ wallClock: String, timeZone: TimeZone) -> Date? {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        formatter.timeZone = timeZone
        return formatter.date(from: wallClock)
    }

    // MARK: - addTempToRoster(S01 限 1 条 / 校验不静默吞)

    func testAddTempToRoster_出生时间未来_抛错() {
        // 2026-09-19 拆双字段:「未来」按日期+时刻合成值判定(时分取锚点),近未来日期
        // 可能被锚点时分拉回过去——用远未来日期(2100,镜像深度表单测试手法)确保必拦
        vm.tempBirthDate = Date(timeIntervalSince1970: 4_102_244_000)
        XCTAssertThrowsError(try vm.addTempToRoster()) { error in
            XCTAssertTrue(error.localizedDescription.contains("不能晚于当下"))
        }
        XCTAssertTrue(vm.roster.isEmpty, "校验失败不应入名单")
    }

    func testAddTempToRoster_未选城市_抛错() {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = nil
        XCTAssertThrowsError(try vm.addTempToRoster()) { error in
            XCTAssertTrue(error.localizedDescription.contains("出生城市"))
        }
    }

    func testAddTempToRoster_自定义地点经度越界_抛错() {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .custom(longitude: 999.0, timezone: "Etc/GMT-8")
        XCTAssertThrowsError(try vm.addTempToRoster()) { error in
            XCTAssertTrue(error.localizedDescription.contains("经度"))
        }
    }

    // MARK: - 去默认值校验(2026-09-19:日期/性别未选必选)

    func testAddTempToRoster_出生日期未选_抛错优先级最高() {
        // setUp 脚手架默认 male;此处日期/性别双重置 nil,验产品默认口径 + 错误优先级
        vm.tempBirthDate = nil
        vm.tempGender = nil
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))
        XCTAssertThrowsError(try vm.addTempToRoster()) { error in
            XCTAssertTrue(error.localizedDescription.contains("请选择出生日期"))
        }
        XCTAssertTrue(vm.roster.isEmpty, "校验失败不应入名单")
    }

    func testAddTempToRoster_性别未选_抛错() {
        // setUp 脚手架默认 male,显式回 nil 测「不替用户做决定」的产品默认拦截
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempGender = nil
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))
        XCTAssertThrowsError(try vm.addTempToRoster()) { error in
            XCTAssertTrue(error.localizedDescription.contains("请选择性别"))
        }
        XCTAssertTrue(vm.roster.isEmpty, "校验失败不应入名单")
    }

    // MARK: - 对方日期轮盘「确定」= 确认表盘当前显示的日期(2026-12-19,镜像深度表单)

    func testConfirmTempDateWheel_未拨动_确认表盘读数() {
        // 全新草稿 + 地点已选:不拨动点「确定」→ 表盘初始位置(defaultBirthTimeAnchor,
        // 1990-03-21)即被选中,提交不再拦「请选择出生日期」——修「确定点不下去」
        vm.tempBirthDate = nil
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))

        vm.confirmTempDateWheelSelection(DeepAnalysisViewModel.defaultBirthTimeAnchor)

        XCTAssertEqual(vm.tempBirthDate, DeepAnalysisViewModel.defaultBirthTimeAnchor)
        XCTAssertNoThrow(try vm.addTempToRoster(), "确认后日期已选,应能入名单")
        XCTAssertEqual(vm.roster.count, 1)
    }

    func testConfirmTempDateWheel_已拨动_不覆盖拨到的值() {
        let scrolled = Date(timeIntervalSince1970: 689_040_000) // 1991-10 前后,≠ 锚点
        vm.tempBirthDate = scrolled

        vm.confirmTempDateWheelSelection(DeepAnalysisViewModel.defaultBirthTimeAnchor)

        XCTAssertEqual(vm.tempBirthDate, scrolled, "已拨到的值不得被确认覆盖")
    }

    func testAddTempToRoster_多条独立_不替换_S04改造() {
        // S04 改造:不再替换,而是 append 多条
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempGender = "male"
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1816670))

        try? vm.addTempToRoster()
        XCTAssertEqual(vm.roster.filter(\.isTemp).count, 1)

        // S04:再加一次,出生时间不同 → 名单内 2 条独立 temp
        vm.tempBirthDate = Date(timeIntervalSince1970: 700_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236))
        try? vm.addTempToRoster()
        XCTAssertEqual(vm.roster.filter(\.isTemp).count, 2, "S04 改造:多条独立 temp，不再替换")
    }

    func testAddTempToRoster_相同临时人_去重拒绝() {
        // review 修复 1:两个完全相同 input(同时间/性别/城市/alias)→ 同 entry.id → 第二次抛错
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempGender = "male"
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1816670))
        vm.tempAlias = "相亲对象甲"
        try? vm.addTempToRoster()
        XCTAssertEqual(vm.roster.count, 1)

        // 同输入再调一次 → 应抛错(文案 2026-08-14 去「临时」)
        XCTAssertThrowsError(try vm.addTempToRoster(), "相同 entry.id 必须拒绝") { error in
            XCTAssertTrue(error.localizedDescription.contains("已存在相同的对方"))
        }
        XCTAssertEqual(vm.roster.count, 1, "去重:roster 不应增加重复条目")
    }

    // MARK: - S04 多临时人 + 称呼 + resolvedHash 回填

    func testAddTempToRoster_多条不重复_直到上限8() {
        vm.archivedCharts = [Self.makeChart(hash: "h_a", alias: "A")]
        vm.selectedChartAIndex = 0

        // 加 7 个不同 temp(配合 1 个存档 = 8 满员)
        for i in 0..<7 {
            vm.tempBirthDate = Date(timeIntervalSince1970: TimeInterval(638_000_000 + i * 86400))
            vm.tempPlace = .city(Self.makePlace(displayName: "城市\(i)", gid: 100 + i))
            try? vm.addTempToRoster()
        }
        XCTAssertEqual(vm.tempCountInRoster, 7)
        XCTAssertEqual(vm.roster.count, 7)

        // 第 8 个 temp(总第 8 名额,可加入)
        vm.tempBirthDate = Date(timeIntervalSince1970: 1_000_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "城市8", gid: 108))
        try? vm.addTempToRoster()
        XCTAssertEqual(vm.roster.count, 8)

        // 第 9 个 temp 触发上限
        vm.tempBirthDate = Date(timeIntervalSince1970: 1_100_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "城市9", gid: 109))
        XCTAssertThrowsError(try vm.addTempToRoster(), "上限 8 必须拦截第 9 个 temp")
    }

    func testAddTempToRoster_自定义地点显式时区() throws {
        // S05:自定义地点 timezone 显式(不再默认设备时区);place_name=自定义地点
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .custom(longitude: 87.62, timezone: "Asia/Urumqi")

        try vm.addTempToRoster()

        let input = try XCTUnwrap(vm.roster.first?.tempInput)
        XCTAssertEqual(input.timezone, "Asia/Urumqi")
        XCTAssertEqual(input.longitude, 87.62, accuracy: 1e-9)
        XCTAssertNil(input.latitude)
        XCTAssertEqual(input.placeName, "自定义地点")
        XCTAssertNil(input.geonameId)
    }

    func testTempPlaceCalendar_自定义地点用显式时区() {
        // WYSIWYG:表盘时区必须与请求 timezone 同源(城市 / 自定义地点两分支)
        vm.tempPlace = .custom(longitude: 87.62, timezone: "Asia/Urumqi")
        XCTAssertEqual(vm.tempPlaceCalendar.timeZone.identifier, "Asia/Urumqi")
        vm.tempPlace = .city(Self.makePlace(displayName: "洛杉矶", longitude: -118.2437,
                                             timezone: "America/Los_Angeles", gid: 5368361))
        XCTAssertEqual(vm.tempPlaceCalendar.timeZone.identifier, "America/Los_Angeles")
    }

    func testAddTempToRoster_称呼字段_空字符串视为nil() {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        vm.tempAlias = "   "  // 全空白
        try? vm.addTempToRoster()

        if case .temp(_, let alias, _, _) = vm.roster.first(where: { $0.isTemp }) {
            XCTAssertNil(alias, "空白 alias 应被 trim 为 nil(走兜底名策略)")
        } else {
            XCTFail("roster 应有一个 temp")
        }
    }

    func testAddTempToRoster_称呼字段_保留非空值() {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        vm.tempAlias = "  相亲对象甲  "  // 带空格
        try? vm.addTempToRoster()

        if case .temp(_, let alias, _, _) = vm.roster.first(where: { $0.isTemp }) {
            XCTAssertEqual(alias, "相亲对象甲", "alias 应被 trim 保留非空值")
        }
    }

    func testResetTempDraftForm_字段全部重置() {
        // 先污染字段
        vm.tempBirthDate = Date(timeIntervalSince1970: 999_999_999)
        vm.tempGender = "female"
        vm.tempPlace = .city(Self.makePlace(displayName: "测试城市", gid: 999))
        vm.tempAlias = "测试"

        vm.resetTempDraftForm()

        // setUp 已 clear persistence → loadTempDraft 返回 default
        // (2026-09-19 去默认值:日期/性别不再预填,全 nil 未选必选)
        XCTAssertNil(vm.tempBirthDate, "默认草稿无日期(去预填 1990-03-15)")
        XCTAssertNil(vm.tempGender, "默认草稿无性别(去默认 male)")
        XCTAssertEqual(vm.tempBirthTime, DeepAnalysisViewModel.defaultBirthTimeAnchor,
                       "时刻独立绑定恒有锚点(镜像深度表单 S03)")
        XCTAssertNil(vm.tempPlace, "默认草稿无地点(S04 砍默认，必选)")
        XCTAssertEqual(vm.tempAlias, "")  // alias 永远清空(不持久化)
    }

    // MARK: - 修改临时人(2026-09-05:行尾「修改」→ 表单回填 → 原位替换)

    func testBeginEditTempEntry_回填表单字段() throws {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempGender = "male"
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1816670))
        vm.tempAlias = "相亲对象甲"
        try vm.addTempToRoster()

        // 污染表单(模拟添加草稿残留),回填必须整体覆盖
        vm.tempAlias = "别的草稿"
        vm.tempGender = "female"
        vm.tempPlace = nil
        vm.tempBirthDate = Date(timeIntervalSince1970: 999_999_999)
        vm.tempBirthTime = Date(timeIntervalSince1970: 999_000_000)

        let entry = try XCTUnwrap(vm.roster.first { $0.isTemp })
        XCTAssertTrue(vm.beginEditTempEntry(entry))

        XCTAssertEqual(vm.tempAlias, "相亲对象甲")
        XCTAssertEqual(vm.tempGender, "male")
        XCTAssertEqual(vm.tempPlace, .city(Self.makePlace(displayName: "北京", gid: 1816670)))
        // 钟面回填(2026-09-19 拆双字段):两绑定同一 instant 双写;回填值 =
        // entry input 钟面串按出生地时区反解析(与 tempWallTimeString 互逆,不漂移)。
        // 注意合成口径:时分取锚点钟面、秒归 0 ≠ 添加时塞进表单的裸 instant
        guard case .temp(let input, _, _, _) = entry else {
            return XCTFail("前置:roster 内应为 temp entry")
        }
        let expected = try XCTUnwrap(
            Self.wallClockParse(input.birthDatetime, timeZone: XCTUnwrap(TimeZone(identifier: input.timezone)))
        )
        XCTAssertEqual(vm.tempBirthDate, expected)
        XCTAssertEqual(vm.tempBirthTime, expected)
    }

    func testBeginEditTempEntry_非本地时区_钟面不错位() throws {
        // 洛杉矶时区:反解析必须用出生地时区,不得退回设备时区错位
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "洛杉矶", longitude: -118.2437,
                                             timezone: "America/Los_Angeles", gid: 5368361))
        try vm.addTempToRoster()

        let entry = try XCTUnwrap(vm.roster.first { $0.isTemp })
        XCTAssertTrue(vm.beginEditTempEntry(entry))
        guard case .temp(let input, _, _, _) = entry else {
            return XCTFail("前置:roster 内应为 temp entry")
        }
        let expected = try XCTUnwrap(
            Self.wallClockParse(input.birthDatetime, timeZone: XCTUnwrap(TimeZone(identifier: input.timezone)))
        )
        XCTAssertEqual(vm.tempBirthDate, expected,
                       "出生地时区互逆解析，round-trip 不漂移")
    }

    func testBeginEditTempEntry_非tempEntry_返回false表单不动() {
        // 失败契约(View 依赖):false = 不开修改 sheet,且表单字段不被部分污染
        vm.tempAlias = "草稿"
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempGender = "female"
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))

        XCTAssertFalse(vm.beginEditTempEntry(.archived(snapshotHash: "h_x")),
                       "存档 entry 不可进修改态")
        XCTAssertEqual(vm.tempAlias, "草稿", "失败路径表单不动")
        XCTAssertEqual(vm.tempGender, "female")
        XCTAssertEqual(vm.tempPlace, .city(Self.makePlace(displayName: "北京", gid: 1)))
    }

    func testBeginEditTempEntry_钟面串损坏_返回false表单不动() {
        // birthDatetime 非自产格式(数据被破坏)→ 显式 false,不静默兜底设备时区
        let entry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "不是钟面串", timezone: "Asia/Shanghai",
                gender: "male", longitude: 116.4074
            ),
            alias: "坏数据", resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )
        vm.tempAlias = "草稿"
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)

        XCTAssertFalse(vm.beginEditTempEntry(entry), "钟面串解析失败必须返回 false")
        XCTAssertEqual(vm.tempAlias, "草稿", "失败路径表单不动")
        XCTAssertEqual(vm.tempBirthDate, Date(timeIntervalSince1970: 638_000_000))
    }

    func testBeginEditTempEntry_时区名无效_返回false表单不动() {
        // 时区名无效:不得静默顶替设备时区(错位回填比失败更糟)
        let entry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1991-06-06T09:30:00", timezone: "Not/AZone",
                gender: "male", longitude: 116.4074
            ),
            alias: nil, resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Not/AZone")
        )
        vm.tempAlias = "草稿"
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)

        XCTAssertFalse(vm.beginEditTempEntry(entry), "无效时区名必须返回 false")
        XCTAssertEqual(vm.tempAlias, "草稿", "失败路径表单不动")
        XCTAssertEqual(vm.tempBirthDate, Date(timeIntervalSince1970: 638_000_000))
    }

    func testUpdateTempEntry_改信息_原位替换_勾选随迁_hash作废() throws {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))
        vm.tempAlias = "甲"
        try vm.addTempToRoster()
        let original = try XCTUnwrap(vm.roster.first { $0.isTemp })

        // 再加一位(乙)垫后:验证「原位替换」保位置——改甲后甲仍在 index 0,不掉到队尾
        vm.tempBirthDate = Date(timeIntervalSince1970: 900_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 2))
        vm.tempAlias = "乙"
        try vm.addTempToRoster()
        XCTAssertEqual(vm.roster.count, 2)

        vm.toggleEntrySelection(original)
        XCTAssertTrue(vm.selectedEntryIds.contains(original.id))

        vm.beginEditTempEntry(original)
        vm.tempBirthDate = Date(timeIntervalSince1970: 700_000_000)
        vm.tempAlias = "甲改"
        try vm.updateTempEntry(original)

        XCTAssertEqual(vm.roster.count, 2, "原位替换，不新增条目")
        XCTAssertFalse(vm.roster.contains { $0.id == original.id }, "旧 id 不复存在(输入变了)")
        XCTAssertEqual(vm.roster[0].tempAlias, "甲改", "原位替换保位置(仍在 index 0，不挪队尾)")
        XCTAssertEqual(vm.roster[1].tempAlias, "乙", "其他成员不受影响")
        let updated = vm.roster[0]
        XCTAssertTrue(vm.selectedEntryIds.contains(updated.id), "勾选态随迁(改字不请出本次合盘)")
        XCTAssertNil(updated.resolvedContentHash, "输入变了 → resolvedHash 作废(旧 hash 是别人)")
    }

    func testUpdateTempEntry_输入未变_保留resolvedHash_id不变() throws {
        // input 与 place 字段成对(真实流程由 resolver 产出:custom → placeName=「自定义地点」,
        // 否则 id 的地点段不一致,会误判「输入变了」)
        let input = PersonBInput(
            birthDatetime: "1991-06-06T09:30:00",
            timezone: "Asia/Shanghai",
            gender: "female",
            longitude: 116.4074,
            placeName: "自定义地点"
        )
        let entry: RosterEntry = .temp(
            input: input, alias: "乙", resolvedHash: "hash_b1",
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )
        vm.roster = [entry]

        vm.beginEditTempEntry(entry)
        try vm.updateTempEntry(entry)  // 什么都不改直接保存

        XCTAssertEqual(vm.roster.count, 1)
        XCTAssertEqual(vm.roster[0].id, entry.id, "输入未变 → id 不变(ForEach 不重建)")
        XCTAssertEqual(vm.roster[0].resolvedContentHash, "hash_b1",
                       "输入未变 → 保留已算 hash(S05 增量预查继续命中)")
    }

    func testUpdateTempEntry_改成与其他临时人相同_抛错() throws {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))
        vm.tempAlias = "甲"
        try vm.addTempToRoster()
        vm.tempBirthDate = Date(timeIntervalSince1970: 700_000_000)
        vm.tempAlias = "乙"
        try vm.addTempToRoster()
        let second = try XCTUnwrap(vm.roster.last)

        // 把乙改成与甲完全一致 → 撞别人(去重排除自身,但这里撞的是甲)
        vm.beginEditTempEntry(second)
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempAlias = "甲"
        XCTAssertThrowsError(try vm.updateTempEntry(second)) { error in
            XCTAssertTrue(error.localizedDescription.contains("已存在相同的对方"))
        }
        XCTAssertEqual(vm.roster.count, 2, "失败不改 roster")
        XCTAssertEqual(vm.roster.last?.tempAlias, "乙", "失败保留原值")
    }

    func testUpdateTempEntry_表单校验沿用_未来时间抛错() throws {
        let entry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1991-06-06T09:30:00",
                timezone: "Asia/Shanghai",
                gender: "female",
                longitude: 116.4074,
                placeName: "自定义地点"
            ),
            alias: nil, resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )
        vm.roster = [entry]

        vm.beginEditTempEntry(entry)
        // 远未来日期(2100):合成值(日期+锚点时分)必然晚于当下(近未来会被锚点时分拉回)
        vm.tempBirthDate = Date(timeIntervalSince1970: 4_102_244_000)
        XCTAssertThrowsError(try vm.updateTempEntry(entry)) { error in
            XCTAssertTrue(error.localizedDescription.contains("不能晚于当下"))
        }
        XCTAssertEqual(vm.roster.count, 1, "校验失败不改 roster")
    }

    func testUpdateTempEntry_修改不落添加草稿持久化() throws {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京", gid: 1))
        try vm.addTempToRoster()
        let draftAfterAdd = CompatibilityRosterPersistence.loadTempDraft()
        let entry = try XCTUnwrap(vm.roster.first { $0.isTemp })

        // 改成与添加时不同的数据后保存 → 持久化草稿仍是添加时的
        vm.beginEditTempEntry(entry)
        vm.tempBirthDate = Date(timeIntervalSince1970: 700_000_000)
        vm.tempAlias = "改过"
        try vm.updateTempEntry(entry)

        XCTAssertEqual(CompatibilityRosterPersistence.loadTempDraft(), draftAfterAdd,
                       "修改 ≠ 添加习惯，不写 tempDraft 持久化")
    }

    // MARK: - tempDraft 持久化(下次添加默认值用上次填过的)

    func testTempDraft_roundTrip_save后load一致() {
        CompatibilityRosterPersistence.clear()
        let state = CompatibilityRosterPersistence.TempDraftState(
            birthDate: Date(timeIntervalSince1970: 700_000_000),
            birthTime: Date(timeIntervalSince1970: 700_123),
            gender: "female",
            place: .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236))
        )
        CompatibilityRosterPersistence.saveTempDraft(state)
        let loaded = CompatibilityRosterPersistence.loadTempDraft()
        XCTAssertEqual(loaded, state)
    }

    func testTempDraft_roundTrip_自定义地点_place编码形状钉死() {
        // S05:PlaceSelection.custom 的 Codable 是编译器合成,round-trip 钉住编码形状
        // (合成行为变化不应静默走「日志+草稿丢失」降级路径)
        CompatibilityRosterPersistence.clear()
        let state = CompatibilityRosterPersistence.TempDraftState(
            birthDate: Date(timeIntervalSince1970: 700_000_000),
            birthTime: Date(timeIntervalSince1970: 700_123),
            gender: "female",
            place: .custom(longitude: 87.62, timezone: "Asia/Urumqi")
        )
        CompatibilityRosterPersistence.saveTempDraft(state)
        let loaded = CompatibilityRosterPersistence.loadTempDraft()
        XCTAssertEqual(loaded, state)
        XCTAssertEqual(loaded.place?.displayLabel, "\(L10n.CitySearch.customPlace) · GMT+6")
    }

    func testTempDraft_无持久化时_load返回default() {
        CompatibilityRosterPersistence.clear()
        let loaded = CompatibilityRosterPersistence.loadTempDraft()
        XCTAssertEqual(loaded, CompatibilityRosterPersistence.defaultTempDraft)
        XCTAssertNil(loaded.birthDate, "默认草稿无日期(2026-09-19 去预填 1990-03-15)")
        XCTAssertNil(loaded.gender, "默认草稿无性别(2026-09-19 去默认 male)")
        XCTAssertNil(loaded.place, "默认草稿无城市(S04 砍默认)")
    }

    func testTempDraft_旧版单字段JSON_decode兼容_birthTime得nil() {
        // 2026-09-19 schema 演化:老草稿(无 birthTime key)灌入 UserDefaults——字段全
        // Optional → 旧值照常解出(草稿=「上次填过的」语义保留),birthTime 缺 key 得 nil
        // (JSONEncoder 默认 Date 策略 = 距 2001 参考时刻秒数,手写 JSON 需同口径)
        let legacyJSON = """
        {"birthDate":\(Date(timeIntervalSince1970: 700_000_000).timeIntervalSinceReferenceDate),"gender":"female","place":null}
        """
        UserDefaults.standard.set(Data(legacyJSON.utf8), forKey: "compat.tempDraft")
        let loaded = CompatibilityRosterPersistence.loadTempDraft()
        XCTAssertEqual(loaded.birthDate, Date(timeIntervalSince1970: 700_000_000))
        XCTAssertEqual(loaded.gender, "female")
        XCTAssertNil(loaded.birthTime, "旧 JSON 无 birthTime key → nil(VM 侧回落链见 testVMInit_旧版单字段草稿)")
    }

    func testAddTempToRoster_成功后草稿持久化_下次读到上次值() throws {
        CompatibilityRosterPersistence.clear()
        // 模拟用户改字段后添加
        vm.tempBirthDate = Date(timeIntervalSince1970: 700_000_000)
        vm.tempGender = "female"
        vm.tempPlace = .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236))
        vm.tempAlias = "相亲对象甲"

        try vm.addTempToRoster()  // 成功 → saveTempDraft

        // 重新 load 草稿:应得到上面的字段值
        let loaded = CompatibilityRosterPersistence.loadTempDraft()
        XCTAssertEqual(loaded.birthDate, Date(timeIntervalSince1970: 700_000_000))
        XCTAssertEqual(loaded.gender, "female")
        XCTAssertEqual(
            loaded.place, .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236)))
    }

    @MainActor
    func testVMInit_从持久化加载草稿字段() throws {
        CompatibilityRosterPersistence.clear()
        // 先存一个草稿
        CompatibilityRosterPersistence.saveTempDraft(.init(
            birthDate: Date(timeIntervalSince1970: 800_000_000),
            birthTime: Date(timeIntervalSince1970: 800_123),
            gender: "female",
            place: .city(Self.makePlace(displayName: "广州", longitude: 113.2644, gid: 1809858))
        ))
        // 新建 VM(init body 会 loadTempDraft)
        let newVM = CompatibilityViewModel(
            orchestrator: orchestrator,
            chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            entitlementStore: entitlementStore,
            modelContext: container.mainContext
        )
        XCTAssertEqual(newVM.tempBirthDate, Date(timeIntervalSince1970: 800_000_000))
        XCTAssertEqual(newVM.tempBirthTime, Date(timeIntervalSince1970: 800_123))
        XCTAssertEqual(newVM.tempGender, "female")
        XCTAssertEqual(
            newVM.tempPlace, .city(Self.makePlace(displayName: "广州", longitude: 113.2644, gid: 1809858)))
        XCTAssertEqual(newVM.tempAlias, "", "alias 不持久化，VM init 后默认空")
    }

    @MainActor
    func testVMInit_旧版单字段草稿_birthTime承接birthDate时分() throws {
        // 2026-09-19 拆双字段迁移回归:旧单字段草稿(无 birthTime key)的时分编码在
        // birthDate 完整 instant 里——applyTempDraft 回落链必须承接 birthDate,
        // 不回落锚点静默替换用户上次选的时刻(草稿=「上次填过的」语义,升级不降级)
        CompatibilityRosterPersistence.clear()
        let legacyJSON = """
        {"birthDate":\(Date(timeIntervalSince1970: 700_000_000).timeIntervalSinceReferenceDate),"gender":"female","place":null}
        """
        UserDefaults.standard.set(Data(legacyJSON.utf8), forKey: "compat.tempDraft")

        let newVM = CompatibilityViewModel(
            orchestrator: orchestrator,
            chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            entitlementStore: entitlementStore,
            modelContext: container.mainContext
        )
        XCTAssertEqual(newVM.tempBirthDate, Date(timeIntervalSince1970: 700_000_000))
        XCTAssertEqual(newVM.tempBirthTime, Date(timeIntervalSince1970: 700_000_000),
                       "旧草稿无 birthTime → 承接 birthDate 同一 instant(保住上次时分)，不是锚点")
    }

    @MainActor
    func testVMInit_全空默认草稿_birthTime回落深度表单锚点() {
        // 回落链末位:全空草稿(无任何持久化)→ 深度表单同款锚点(setUp 已 clear,
        // 再显式 clear 防同套件先序用例残留)
        CompatibilityRosterPersistence.clear()
        let newVM = CompatibilityViewModel(
            orchestrator: orchestrator,
            chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            entitlementStore: entitlementStore,
            modelContext: container.mainContext
        )
        XCTAssertNil(newVM.tempBirthDate)
        XCTAssertNil(newVM.tempGender)
        XCTAssertEqual(newVM.tempBirthTime, DeepAnalysisViewModel.defaultBirthTimeAnchor,
                       "全空草稿 → 深度表单同款锚点(单一事实源)")
    }

    func testResetTempDraftForm_添加成功后_读到本次填过的字段() throws {
        CompatibilityRosterPersistence.clear()
        vm.tempBirthDate = Date(timeIntervalSince1970: 750_000_000)
        vm.tempGender = "female"
        vm.tempPlace = .city(Self.makePlace(displayName: "深圳", longitude: 114.0579, gid: 1795565))
        vm.tempAlias = "对象A"

        try vm.addTempToRoster()
        vm.resetTempDraftForm()  // View 在 addTemp 成功后会调

        // reset 后字段应回填本次保存的草稿值(不是硬编码默认)
        XCTAssertEqual(vm.tempBirthDate, Date(timeIntervalSince1970: 750_000_000))
        XCTAssertEqual(vm.tempGender, "female")
        XCTAssertEqual(
            vm.tempPlace, .city(Self.makePlace(displayName: "深圳", longitude: 114.0579, gid: 1795565)))
        XCTAssertEqual(vm.tempAlias, "", "alias 永远清空")
    }

    func testRosterEntry_resolvedHash_默认nil_符合S04契约() {
        // 验证 entry 字段语义,不依赖计算回填(mock orchestrator 留后续)
        let entry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1990-03-15T14:30:00",
                timezone: "Asia/Shanghai",
                gender: "male",
                longitude: 116.4074
            ),
            alias: nil,
            resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )
        XCTAssertNil(entry.resolvedContentHash, "首次输入 resolvedHash 必须为 nil，等计算后回填")
        XCTAssertEqual(entry.tempAlias, nil)
        XCTAssertNotNil(entry.tempInput)
    }

    func testRosterEntry_archived_resolvedHash等于snapshotHash() {
        let entry: RosterEntry = .archived(snapshotHash: "abc123")
        XCTAssertEqual(entry.resolvedContentHash, "abc123", "archived 的 resolvedHash 就是 snapshotHash")
        XCTAssertEqual(entry.archivedSnapshotHash, "abc123")
        XCTAssertNil(entry.tempAlias)
    }

    // MARK: - S06 跨启动恢复与名单持久化(R1-R5 修订后:V2 全量格式)

    func testRosterPersistence_roundTrip_saveV2后loadV2一致() throws {
        CompatibilityRosterPersistence.clear()
        CompatibilityRosterPersistence.saveV2(
            personAHash: "hash_a",
            context: "general",
            roster: .init(
                entries: [
                    .archived(snapshotHash: "h1"),
                    .temp(
                        input: PersonBInput(
                            birthDatetime: "1991-06-18T08:30:00",
                            timezone: "Asia/Shanghai",
                            gender: "female",
                            longitude: 121.4737
                        ),
                        alias: "妈妈",
                        resolvedHash: "h_temp",
                        place: .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236))
                    ),
                ],
                selectedEntryID: "archived:h1"
            )
        )
        let loaded = CompatibilityRosterPersistence.loadV2()
        XCTAssertEqual(loaded?.selectedEntryID, "archived:h1", "选中持久化(R3)")
        XCTAssertEqual(loaded?.entries.first, .archived(snapshotHash: "h1"))
        guard case .temp(let input, let alias, let resolved, let place)? = loaded?.entries.last else {
            return XCTFail("第二条应为 .temp，实际:\(String(describing: loaded?.entries.last))")
        }
        XCTAssertEqual(input.birthDatetime, "1991-06-18T08:30:00", "临时对方完整出生信息持久化(R1)")
        XCTAssertEqual(input.timezone, "Asia/Shanghai")
        XCTAssertEqual(alias, "妈妈", "称呼持久化(R1)")
        XCTAssertEqual(resolved, "h_temp")
        XCTAssertEqual(place, .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236)),
                       "出生地持久化(R1)")
        XCTAssertEqual(CompatibilityRosterPersistence.loadPersonAHash(), "hash_a")
    }

    func testRosterPersistence_无数据时_loadV2返回nil() {
        CompatibilityRosterPersistence.clear()
        XCTAssertNil(CompatibilityRosterPersistence.loadV2())
        XCTAssertNil(CompatibilityRosterPersistence.loadPersonAHash())
    }

    @MainActor
    func testRestoreRosterStateIfAvailable_持久化context被忽略_Ahash和名单预填() throws {
        CompatibilityRosterPersistence.clear()
        // 构造存档 + 同步 insert ChartSnapshot 到 SwiftData(让 chartStore.get 能找到)
        let hashes = ["a_real", "b_real", "c_real"]
        var archived: [ArchivedChart] = []
        for hash in hashes {
            let snapshot = ChartSnapshot(
                contentHash: hash,
                birthSolarTime: Date(timeIntervalSince1970: 638_000_000),
                gender: "male",
                cityLongitude: 116.41,
                ziHourRule: "zi_next_day",
                calcRuleSnapshot: Data(),
                payload: Data()
            )
            container.mainContext.insert(snapshot)
            archived.append(ArchivedChart(
                snapshotHash: hash, alias: hash.uppercased(),
                birthDate: snapshot.birthSolarTime, gender: "male",
                dayMaster: "甲", snapshot: snapshot
            ))
        }
        try container.mainContext.save()
        vm.archivedCharts = archived

        // 持久化设置 a_real 为 A,context = marriage,名单 [b_real, c_real]
        CompatibilityRosterPersistence.saveV2(
            personAHash: "a_real",
            context: "marriage",
            roster: .init(
                entries: [.archived(snapshotHash: "b_real"), .archived(snapshotHash: "c_real")],
                selectedEntryID: nil
            )
        )

        vm.restoreRosterStateIfAvailable()

        // 2026-08-16 维度 picker 移除:context 固定 "general",持久化的 marriage 被忽略
        XCTAssertEqual(vm.context, "general")
        XCTAssertEqual(vm.currentPersonAHash, "a_real")
        XCTAssertEqual(vm.roster.count, 2)
        // 2026-09-07 单选:本用例无 CompatibilitySnapshot → 不预勾
        // (勾「上次那位」的直达行为由专用用例覆盖)
        XCTAssertTrue(vm.selectedEntryIds.isEmpty)
    }

    @MainActor
    func testHandleChartDomainReset_内存名单清空且不写回复活() throws {
        // 域定义收口(2026-10-17)回归锁:ProfileView.resetAllData 清完命盘域
        //(含合盘 5 keys)后,活 VM 的内存名单/临时表单镜像必须同步丢弃——
        // 否则后续任何名单交互经 persistRoster 把内存名单整份写回复活
        //(写穿复活,镜像 DeepStaleM0MarkerPersistence 2026-10-07 教训)。
        CompatibilityRosterPersistence.clear()
        // 常态前置:磁盘 V2 名单 1 个临时人 + 活 VM 已恢复接管名单
        CompatibilityRosterPersistence.saveV2(
            personAHash: "a_rst",
            context: "general",
            roster: .init(
                entries: [.temp(
                    input: PersonBInput(
                        birthDatetime: "1991-06-06T09:30:00",
                        timezone: "Asia/Shanghai",
                        gender: "female",
                        longitude: 116.4074,
                        placeName: "自定义地点"
                    ),
                    alias: "乙", resolvedHash: nil,
                    place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
                )],
                selectedEntryID: nil
            )
        )
        let chartA = try insertChart(hash: "a_rst", alias: "A", hourKnown: true)
        vm.archivedCharts = [chartA]
        vm.restoreRosterStateIfAvailable()
        XCTAssertEqual(vm.roster.count, 1, "前置:恢复后活 VM 持有名单")

        // 模拟 resetAllData 的 UserDefaults 侧清扫(SwiftData 侧由内存容器
        // 天然为空;此处只需证明内存镜像不再落回)
        CompatibilityRosterPersistence.clear()

        vm.handleChartDomainReset()
        XCTAssertTrue(vm.roster.isEmpty, "内存名单必须清空")
        XCTAssertTrue(vm.summaries.isEmpty)
        XCTAssertTrue(vm.archivedCharts.isEmpty)
        if case .empty = vm.state {} else {
            XCTFail("重置后应落 .empty(存档已全删)，实际:\(vm.state)")
        }
        XCTAssertNil(vm.tempBirthDate, "临时表单内存镜像对齐 defaultTempDraft")

        // 反向锁:模拟重排后新盘(A=自己,B=新对方)+ 名单交互,
        // persistRoster 不得把旧临时人写回(D1:勾 A 自己被拒,须用 B)
        let chartNew = try insertChart(hash: "a_new", alias: "新A", hourKnown: true)
        let chartB = try insertChart(hash: "b_new", alias: "新B", hourKnown: true)
        vm.archivedCharts = [chartNew, chartB]
        vm.toggleArchived(hash: "b_new")
        let persisted = try XCTUnwrap(CompatibilityRosterPersistence.loadV2())
        XCTAssertEqual(persisted.entries.count, 1, "只含新勾选;旧临时人(完整出生输入)不得复活")
        if case .archived(let hash) = persisted.entries.first {
            XCTAssertEqual(hash, "b_new")
        } else {
            XCTFail("唯一成员应为 .archived(b_new)，实际:\(persisted.entries)")
        }
    }

    @MainActor
    func testRestoreRosterStateIfAvailable_无合盘快照_不预勾_不进detail() throws {
        // R3(2026-09-30):勾选由持久化 selectedEntryID 承载——seed 无选中 +
        // 只有 ChartSnapshot 无合盘快照(如拦截对,从未算过)→ 不预勾,
        // 留在配置态由用户自点
        CompatibilityRosterPersistence.clear()
        let aSnapshot = ChartSnapshot(
            contentHash: "a_sel",
            birthSolarTime: Date(timeIntervalSince1970: 638_000_000),
            gender: "male",
            cityLongitude: 116.41,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data()
        )
        let bSnapshot = ChartSnapshot(
            contentHash: "b_sel",
            birthSolarTime: Date(timeIntervalSince1970: 638_000_000),
            gender: "female",
            cityLongitude: 116.41,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data()
        )
        container.mainContext.insert(aSnapshot)
        container.mainContext.insert(bSnapshot)
        try container.mainContext.save()
        vm.archivedCharts = [ArchivedChart(
            snapshotHash: "a_sel", alias: "A",
            birthDate: aSnapshot.birthSolarTime, gender: "male",
            dayMaster: "甲", snapshot: aSnapshot
        )]
        CompatibilityRosterPersistence.saveV2(
            personAHash: "a_sel", context: "general",
            roster: .init(entries: [.archived(snapshotHash: "b_sel")], selectedEntryID: nil)
        )

        vm.restoreRosterStateIfAvailable()

        XCTAssertEqual(vm.roster.count, 1)
        XCTAssertTrue(vm.selectedEntryIds.isEmpty, "无合盘快照 → 不预勾")
        XCTAssertTrue(vm.selectedArchivedHashes.isEmpty)
        if case .detail = vm.state {
            XCTFail("无快照不得直达 detail，实际:\(vm.state)")
        }
    }

    @MainActor
    func testRestoreRosterStateIfAvailable_R5迁移_createdAt最新定选中直达detail() async throws {
        // R5(2026-09-30):老 key(compat.roster 的 [String])迁移——转成 .archived
        // 成员写入 V2、老 key 删除、无选中记录时按 createdAt 最新定一次「上次那位」
        // 并直达其 detail(此后 V2 有显式 selectedEntryID,不再猜)。
        // B 盘用 insertChart(真 payload)——rebuildSummaryFromCache 要 decode B 快照,
        // 空 payload 会走 decode_failed 分支(留在配置态)
        CompatibilityRosterPersistence.clear()
        let chartA = try insertChart(hash: "a_r2", alias: "A", hourKnown: true)
        _ = try insertChart(hash: "b_old", alias: "旧那位", hourKnown: true)
        _ = try insertChart(hash: "b_new", alias: "新那位", hourKnown: true)
        vm.archivedCharts = [chartA]

        func makeResponse(aHash: String, bHash: String) -> CompatibilityResponse {
            CompatibilityResponse(
                compatibilityHash: CompatibilitySnapshotStore.canonicalKey(
                    aHash: aHash, bHash: bHash, context: "general"),
                personAChart: nil,
                personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "互补", dayMasterRelation: "同气",
                    zodiacMatch: "六合", branchHarmony: "无冲无刑"
                ),
                syncedFortune: [],
                calcRuleSnapshot: nil,
                // 规则版本带期望值:本用例测恢复直达,快照须按"当前规则"算出
                // (nil/旧版本 = 预查判过期走重算,2026-10-07)
                ruleVersion: CompatibilitySnapshotStore.expectedEngineRuleVersion
            )
        }
        // R3 恢复走 canonicalKey 直查(computePair 预查同源),fixture 快照的
        // compatibilityHash 必须用 canonicalKey(生产 orchestrator 落档即此键)
        let oldSnap = try insertCompatibilitySnapshot(
            response: makeResponse(aHash: "a_r2", bHash: "b_old"), aHash: "a_r2", bHash: "b_old", context: "general"
        )
        oldSnap.createdAt = Date(timeIntervalSince1970: 700_000_000)
        let newSnap = try insertCompatibilitySnapshot(
            response: makeResponse(aHash: "a_r2", bHash: "b_new"), aHash: "a_r2", bHash: "b_new", context: "general"
        )
        newSnap.createdAt = Date(timeIntervalSince1970: 900_000_000)
        try container.mainContext.save()

        // 种老格式:compat.roster = [String],compat.lastPersonAHash 独立 key
        UserDefaults.standard.set(try JSONEncoder().encode(["b_old", "b_new"]),
                                  forKey: "compat.roster")
        UserDefaults.standard.set("a_r2", forKey: "compat.lastPersonAHash")

        vm.restoreRosterStateIfAvailable()

        XCTAssertEqual(vm.roster.count, 2, "老多选数据:名单成员全保留")
        XCTAssertEqual(vm.selectedEntryIds, ["archived:b_new"], "迁移兜底勾「上次那位」= createdAt 最新")
        if case .detail(let summary, _, _) = vm.state {
            XCTAssertEqual(summary.personBHash, "b_new", "直达最新一对的 detail")
        } else {
            XCTFail("有快照应直达 .detail，实际:\(vm.state)")
        }
        XCTAssertEqual(vm.summaries.count, 1, "恢复只装「上次那位」单条 summary")
        // 迁移落 V2 + 老 key 删除(一次性)
        XCTAssertNil(UserDefaults.standard.data(forKey: "compat.roster"), "老 key 迁移后删除")
        XCTAssertEqual(CompatibilityRosterPersistence.loadV2()?.selectedEntryID, "archived:b_new",
                       "迁移结果含选中，写回 V2")
        await drainDetailBackgroundTasks()
    }

    @MainActor
    func testRestoreRosterStateIfAvailable_Ahash失效_fallback最新link() {
        CompatibilityRosterPersistence.clear()
        // 构造存档:archivedCharts 已是 createdAt DESC(模拟 loadArchivedCharts 行为)
        // A hash 失效 fallback 不需要 ChartSnapshot 存在,因为名单空,不会触发 isValid 校验
        vm.archivedCharts = [
            Self.makeChart(hash: "new_link", alias: "New"),
            Self.makeChart(hash: "old_link", alias: "Old"),
        ]
        // 持久化一个失效的 A hash
        CompatibilityRosterPersistence.saveV2(
            personAHash: "deleted_link",
            context: "general",
            roster: .init(entries: [], selectedEntryID: nil)
        )

        vm.restoreRosterStateIfAvailable()

        // 失效 → fallback 最新 link = new_link(archivedCharts 首位)
        XCTAssertEqual(vm.currentPersonAHash, "new_link")
    }

    @MainActor
    func testRestoreRosterStateIfAvailable_名单含无效hash_静默剔除() throws {
        CompatibilityRosterPersistence.clear()
        // 真存档:把 a_real ChartSnapshot 插入(让 aHash 有效),不插 ghost_hash
        let aSnapshot = ChartSnapshot(
            contentHash: "a_real",
            birthSolarTime: Date(timeIntervalSince1970: 638_000_000),
            gender: "male",
            cityLongitude: 116.41,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data()
        )
        container.mainContext.insert(aSnapshot)
        try container.mainContext.save()
        vm.archivedCharts = [ArchivedChart(
            snapshotHash: "a_real", alias: "A",
            birthDate: aSnapshot.birthSolarTime, gender: "male",
            dayMaster: "甲", snapshot: aSnapshot
        )]

        // 持久化名单含无效 hash(无 ChartSnapshot 对应)
        CompatibilityRosterPersistence.saveV2(
            personAHash: "a_real",
            context: "general",
            roster: .init(entries: [.archived(snapshotHash: "ghost_hash")], selectedEntryID: nil)
            // ghost_hash 没有 ChartSnapshot,校验失败
        )

        vm.restoreRosterStateIfAvailable()

        XCTAssertEqual(vm.roster.count, 0, "无效 hash 应剔除，名单变空")
        XCTAssertTrue(vm.selectedArchivedHashes.isEmpty)

        // 持久化名单也应已写回干净(V2 entries 空)
        let reloaded = CompatibilityRosterPersistence.loadV2()
        XCTAssertTrue(reloaded?.entries.isEmpty ?? false)
    }

    @MainActor
    func testRestoreRosterStateIfAvailable_0存档_不恢复() {
        CompatibilityRosterPersistence.clear()
        CompatibilityRosterPersistence.saveV2(
            personAHash: "x", context: "general",
            roster: .init(entries: [.archived(snapshotHash: "y")], selectedEntryID: nil)
        )
        vm.archivedCharts = []  // 0 存档
        vm.restoreRosterStateIfAvailable()
        // 应跳过(走 .empty 流程)
        XCTAssertEqual(vm.context, "general")  // context 仍是 VM 默认
        XCTAssertTrue(vm.roster.isEmpty)
    }

    func testAddTempToRoster_存档加临时_混合名单() {
        // 决策 D2 混合名单 = 存档 + 临时
        vm.archivedCharts = [
            Self.makeChart(hash: "h_a", alias: "A"),
            Self.makeChart(hash: "h_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "h_b")

        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236))
        try? vm.addTempToRoster()

        XCTAssertEqual(vm.roster.count, 2, "混合名单 = 1 存档 + 1 临时")
        XCTAssertEqual(vm.roster.filter { !$0.isTemp }.count, 1)
        XCTAssertEqual(vm.roster.filter(\.isTemp).count, 1)
    }

    // MARK: - removeRosterEntry

    func testRemoveRosterEntry_存档和临时都可移除() {
        vm.archivedCharts = [Self.makeChart(hash: "h_a", alias: "A"), Self.makeChart(hash: "h_b", alias: "B")]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "h_b")
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try? vm.addTempToRoster()
        XCTAssertEqual(vm.roster.count, 2)

        if let archivedEntry = vm.roster.first(where: { !$0.isTemp }) {
            vm.removeRosterEntry(archivedEntry)
        }
        XCTAssertEqual(vm.roster.count, 1)

        if let tempEntry = vm.roster.first(where: { $0.isTemp }) {
            vm.removeRosterEntry(tempEntry)
        }
        XCTAssertTrue(vm.roster.isEmpty)
    }

    // MARK: - 2026-09-03 添加/勾选解耦(roster 成员资格 ≠ 本次勾选)

    func testAddTempToRoster_加入名单_不自动勾选() {
        // 解耦核心断言:添加 = 入册,不等于选入本次合盘
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try? vm.addTempToRoster()

        XCTAssertEqual(vm.roster.count, 1, "添加 = 入名单")
        XCTAssertTrue(vm.selectedEntryIds.isEmpty, "添加不得隐含勾选(2026-09-03 解耦)")
        XCTAssertTrue(vm.selectedRosterEntries.isEmpty, "未勾选不进 compute/CTA 消费源")
    }

    func testToggleEntrySelection_临时人_切换勾选_不移出名单() throws {
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try vm.addTempToRoster()
        let entry = try XCTUnwrap(vm.roster.first)

        vm.toggleEntrySelection(entry)
        XCTAssertEqual(vm.selectedEntryIds, [entry.id])
        XCTAssertEqual(vm.selectedRosterEntries.map(\.id), [entry.id])
        XCTAssertEqual(vm.roster.count, 1, "勾选切换不改变名单成员资格")

        vm.toggleEntrySelection(entry)
        XCTAssertTrue(vm.selectedEntryIds.isEmpty)
        XCTAssertEqual(vm.roster.count, 1, "取消勾选保留在名单(移出必须走 removeRosterEntry)")
    }

    func testToggleEntrySelection_存档池行_路由回toggleArchived() {
        // 存档池行成员资格即勾选:经此入口也必须走移除语义,维持不变量
        vm.archivedCharts = [
            Self.makeChart(hash: "hash_a", alias: "A"),
            Self.makeChart(hash: "hash_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0

        vm.toggleEntrySelection(.archived(snapshotHash: "hash_b"))
        XCTAssertEqual(vm.roster.count, 1)
        XCTAssertTrue(vm.selectedEntryIds.contains("archived:hash_b"))

        vm.toggleEntrySelection(.archived(snapshotHash: "hash_b"))
        XCTAssertTrue(vm.roster.isEmpty, "存档池行取消勾选 = 移出名单(池行本身仍可见)")
        XCTAssertTrue(vm.selectedEntryIds.isEmpty)
    }

    // MARK: - 2026-09-07 单选改造(勾第二位自动让位第一位)

    func testToggleEntrySelection_单选换选_临时人让位保留名单() throws {
        // 点第二位临时人 → 第一位自动取消勾选,但两位都留在名单(对方池语义)
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try vm.addTempToRoster()
        vm.tempBirthDate = Date(timeIntervalSince1970: 700_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "上海", longitude: 121.4737, gid: 1796236))
        try vm.addTempToRoster()
        let first = try XCTUnwrap(vm.roster.first)
        let second = try XCTUnwrap(vm.roster.last)

        vm.toggleEntrySelection(first)
        XCTAssertEqual(vm.selectedEntryIds, [first.id])

        vm.toggleEntrySelection(second)  // 换选
        XCTAssertEqual(vm.selectedEntryIds, [second.id], "单选:点第二位自动取消第一位")
        XCTAssertEqual(vm.roster.count, 2, "让位 ≠ 移出:临时人取消勾选保留名单成员资格")
    }

    func testToggleEntrySelection_点选池行_原临时人只清勾选() throws {
        // 临时人已选 → 点存档池行:临时人让位但留名单,池行入名单即唯一勾选
        vm.archivedCharts = [
            Self.makeChart(hash: "h_a", alias: "A"),
            Self.makeChart(hash: "h_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try vm.addTempToRoster()
        let tempEntry = try XCTUnwrap(vm.roster.first { $0.isTemp })

        vm.toggleEntrySelection(tempEntry)
        vm.toggleEntrySelection(.archived(snapshotHash: "h_b"))

        XCTAssertEqual(vm.selectedEntryIds, ["archived:h_b"], "池行成为唯一勾选")
        XCTAssertEqual(vm.roster.count, 2, "临时人让位不移出 + 池行入名单")
        XCTAssertEqual(vm.roster.filter(\.isTemp).count, 1)
    }

    func testToggleEntrySelection_点选临时人_原池行让位移出() throws {
        // 池行已选 → 点临时人:池行随取消勾选移出名单(资格⇔勾选不变量),临时人唯一勾选
        vm.archivedCharts = [
            Self.makeChart(hash: "h_a", alias: "A"),
            Self.makeChart(hash: "h_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "h_b")
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try vm.addTempToRoster()
        let tempEntry = try XCTUnwrap(vm.roster.first { $0.isTemp })

        vm.toggleEntrySelection(tempEntry)

        XCTAssertEqual(vm.selectedEntryIds, [tempEntry.id])
        XCTAssertFalse(vm.roster.contains { $0.archivedSnapshotHash == "h_b" },
                       "原池行让位移出名单")
        XCTAssertEqual(vm.roster.count, 1, "名单只剩临时人")
    }

    func testToggleArchived_成员资格与勾选同步() {
        vm.archivedCharts = [
            Self.makeChart(hash: "hash_a", alias: "A"),
            Self.makeChart(hash: "hash_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0

        vm.toggleArchived(hash: "hash_b")
        XCTAssertEqual(vm.selectedEntryIds, ["archived:hash_b"], "勾入即选中")
        XCTAssertEqual(vm.selectedRosterEntries.count, 1)

        vm.toggleArchived(hash: "hash_b")
        XCTAssertTrue(vm.selectedEntryIds.isEmpty, "移出即取消勾选，不留悬空 id")
    }

    func testRemoveRosterEntry_勾选id一并清理() {
        vm.archivedCharts = [
            Self.makeChart(hash: "hash_a", alias: "A"),
            Self.makeChart(hash: "hash_b", alias: "B"),
        ]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "hash_b")

        vm.removeRosterEntry(.archived(snapshotHash: "hash_b"))

        XCTAssertTrue(vm.roster.isEmpty)
        XCTAssertTrue(vm.selectedEntryIds.isEmpty, "移出名单须同步清勾选 id")
    }

    func testSelectedArchivedHashes_未勾选恢复行_不计入() {
        // 跨启动恢复行(.archived hash 无对应存档):未勾选时不得计入勾选 hash 集
        let orphan = RosterEntry.archived(snapshotHash: "ghost_orphan")
        vm.roster = [orphan]

        XCTAssertTrue(vm.selectedArchivedHashes.isEmpty, "未勾选的恢复行不计入")

        vm.toggleEntrySelection(orphan)  // 无存档池行 → 走勾选切换
        XCTAssertEqual(vm.selectedArchivedHashes, ["ghost_orphan"])
        XCTAssertEqual(vm.selectedRosterEntries.count, 1)
    }

    func testCompute_名单非空_零勾选_D13拦截() {
        // 解耦后新增拦截形态:名单有成员但没人勾选 → 与空名单同拦截
        vm.archivedCharts = [Self.makeChart(hash: "h_a", alias: "A")]
        vm.selectedChartAIndex = 0
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try? vm.addTempToRoster()
        XCTAssertEqual(vm.roster.count, 1, "前置:名单非空")

        vm.compute()

        if case .failed(let userError) = vm.state {
            XCTAssertTrue(userError.errorDescription?.contains("先点选一位对方") == true,
                          "零勾选拦截文案")
        } else {
            XCTFail("名单非空零勾选应进入 .failed 态，实际:\(vm.state)")
        }
    }

    func testCompute_混合名单_只消费勾选子集() async throws {
        // 解耦核心路径:名单 2 人(存档池行已勾 + 临时人未勾)→ compute 只算勾选的 1 对
        let chartA = try insertChart(hash: "dec_a_known", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "dec_b_known", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "dec_b_known")  // 池行:入名单即勾选(资格⇔勾选不变量)
        vm.tempBirthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.tempPlace = .city(Self.makePlace(displayName: "北京"))
        try vm.addTempToRoster()  // 临时人:入册未勾(2026-09-03 解耦)
        XCTAssertEqual(vm.roster.count, 2, "前置:名单 2 位成员")
        XCTAssertEqual(vm.selectedRosterEntries.count, 1, "前置:仅勾选 1 位")

        vm.compute()

        // computing 进度同步可断言(compute 返回时 Task 尚未上 MainActor)
        if case .computing(_, let total) = vm.state {
            XCTAssertEqual(total, 1, "computing total 按勾选子集计，不按名单成员计")
        } else {
            XCTFail("应进入 .computing 态，实际:\(vm.state)")
            return
        }

        let reached = await waitForDetailState()
        XCTAssertTrue(reached, "单选算成应直达 .detail，实际:\(vm.state)")
        XCTAssertEqual(vm.summaries.count, 1, "未点选的名单成员不得排盘")
        XCTAssertEqual(vm.summaries.first?.displayName, "B", "只算已点选的存档对方")
        if case .detail(let summary, _, _) = vm.state {
            XCTAssertEqual(summary.displayName, "B", "detail 态携带同一对")
        }
        await drainDetailBackgroundTasks()
    }

    // MARK: - compute() 名单空拦截(决策 D13)

    func testCompute_名单空_进入failed态_不调orchestrator() {
        vm.archivedCharts = [Self.makeChart(hash: "h_a", alias: "A")]
        vm.selectedChartAIndex = 0
        vm.roster = []  // 空名单
        vm.selectedEntryIds = []

        vm.compute()

        if case .failed(let userError) = vm.state {
            XCTAssertTrue(userError.errorDescription?.contains("先点选一位对方") == true, "零勾选拦截文案")
        } else {
            XCTFail("空名单应进入 .failed 态，实际:\(vm.state)")
        }
    }

    func testCompute_0存档_进入empty态() {
        vm.archivedCharts = []
        vm.roster = [.archived(snapshotHash: "h_b")]
        vm.compute()
        if case .empty = vm.state {
            // 期望
        } else {
            XCTFail("0 存档应进入 .empty 态，实际:\(vm.state)")
        }
    }

    // MARK: - S02 detail 态(openDetail / clearDetailKeepRoster / paywall 按对绑定)

    func testLastCompatibilityHashForPaywall_非detail态_返回nil() {
        // S02 红线:paywall 按对绑定 → 非 detail 态无 hash
        vm.state = .configuring
        XCTAssertNil(vm.lastCompatibilityHashForPaywall)
        vm.state = .list
        XCTAssertNil(vm.lastCompatibilityHashForPaywall)
    }

    func testOpenDetail_快照缺失_进入detailFailed态_不静默吞() throws {
        // 不构造 CompatibilitySnapshot → openDetail 走 fallback response + .failed interpretState
        let summary = PairSummary(
            id: "compat_hash_1",
            entry: .archived(snapshotHash: "h_b"),
            personBHash: "h_b",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补",
            dayMasterRelation: "同气",
            compatibilityHash: "compat_hash_1",
            isInterpreted: false,
            status: .computed
        )

        vm.openDetail(summary)

        if case .detail(let s, _, let interpret) = vm.state {
            XCTAssertEqual(s.id, "compat_hash_1")
            if case .failed(let msg) = interpret {
                XCTAssertTrue(msg.contains("合盘"), "detail 快照缺失应显式 .failed interpretState")
            } else {
                XCTFail("快照缺失应进入 .failed interpretState，实际:\(interpret)")
            }
        } else {
            XCTFail("openDetail 应进入 .detail 态，实际:\(vm.state)")
        }
    }

    func testOpenDetail_有快照_进入detailIdle态() async throws {
        // 构造 CompatibilitySnapshot
        let response = CompatibilityResponse(
            compatibilityHash: "compat_hash_2",
            personAChart: nil,
            personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "互补佳", dayMasterRelation: "同气",
                zodiacMatch: "六合", branchHarmony: "无冲无刑"
            ),
            syncedFortune: [],
            calcRuleSnapshot: nil,
            ruleVersion: CompatibilitySnapshotStore.expectedEngineRuleVersion
        )
        let snapshot = try insertCompatibilitySnapshot(response: response, aHash: "h_a", bHash: "h_b", context: "general")

        let summary = PairSummary(
            id: snapshot.compatibilityHash,
            entry: .archived(snapshotHash: "h_b"),
            personBHash: "h_b",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补佳",
            dayMasterRelation: "同气",
            compatibilityHash: snapshot.compatibilityHash,
            isInterpreted: false,
            status: .computed
        )

        vm.openDetail(summary)

        if case .detail(let s, _, let interpret) = vm.state {
            XCTAssertEqual(s.id, snapshot.compatibilityHash)
            if case .idle = interpret {
                // 期望 idle(后台 cache 查询是 async,本同步断言只看 idle 初始)
            } else {
                XCTFail("快照存在但无 24h cache 时应进入 .idle，实际:\(interpret)")
            }
        } else {
            XCTFail("openDetail 应进入 .detail 态，实际:\(vm.state)")
        }

        // paywall hash 按对化:detail 态返回该对 hash
        XCTAssertEqual(vm.lastCompatibilityHashForPaywall, snapshot.compatibilityHash)

        // #13(2026-10-01):缓存未命中后 cacheReadTask 会自动起链(本夹具无 A 盘
        // 存档 → interpret 态转 .failed);同步断言已完成,drain 防 teardown 竞态
        await drainDetailBackgroundTasks()
    }

    // MARK: - #13 免费章自动生成(2026-10-01 拍板「免费章节直接展开」)

    /// #13 完整夹具:A/B 双盘有时辰 + 合盘快照已落,openDetail 即走自动链。
    @discardableResult
    private func makeAutoGenFixture(tag: String) throws -> PairSummary {
        let chartA = try insertChart(hash: "ag_a_\(tag)", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "ag_b_\(tag)", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0

        let response = CompatibilityResponse(
            compatibilityHash: "ag_compat_\(tag)",
            personAChart: nil,
            personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "互补佳", dayMasterRelation: "同气",
                zodiacMatch: "六合", branchHarmony: "无冲无刑"
            ),
            syncedFortune: [],
            calcRuleSnapshot: nil,
            // 带期望版本:本夹具走 openDetail 自动链,nil 会触发规则版本
            // 过期的后台重算分支(多余 API 调用,2026-10-07)
            ruleVersion: CompatibilitySnapshotStore.expectedEngineRuleVersion
        )
        let snapshot = try insertCompatibilitySnapshot(
            response: response,
            aHash: chartA.snapshotHash, bHash: chartB.snapshotHash, context: "general"
        )
        return PairSummary(
            id: snapshot.compatibilityHash,
            entry: .archived(snapshotHash: chartB.snapshotHash),
            personBHash: chartB.snapshotHash,
            displayName: "B",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补佳",
            dayMasterRelation: "同气",
            compatibilityHash: snapshot.compatibilityHash,
            isInterpreted: false,
            status: .computed
        )
    }

    /// 轮询等待 detail 态的 interpretState 满足条件。
    private func waitForInterpretState(
        timeout: TimeInterval = 8, _ match: (InterpretState) -> Bool
    ) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if case .detail(_, _, let interpret) = vm.state, match(interpret) { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        if case .detail(_, _, let interpret) = vm.state { return match(interpret) }
        return false
    }

    /// 引擎规则门系列共用夹具(2026-10-07 第七轮):旧引擎规则版本
    /// (ruleVersion 1)的合盘快照 + 对应 PairSummary——openDetail 渲染旧值,
    /// 重算/门走 API(mock 应答键 = "mock_compat_<tag>_a_<tag>_b_general",
    /// 重算成功后 upsert 落同键,门的 store 复验可见)。
    @discardableResult
    private func makeStaleEngineRuleFixture(tag: String) throws -> PairSummary {
        let chartA = try insertChart(hash: "\(tag)_a", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "\(tag)_b", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        let mockKey = "mock_compat_\(tag)_a_\(tag)_b_general"
        _ = try insertCompatibilitySnapshot(
            response: CompatibilityResponse(
                compatibilityHash: mockKey,
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "旧版五行", dayMasterRelation: "旧版关系",
                    zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
                ),
                syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
            ),
            aHash: "\(tag)_a", bHash: "\(tag)_b", context: "general"
        )
        return PairSummary(
            id: mockKey,
            entry: .archived(snapshotHash: "\(tag)_b"),
            personBHash: "\(tag)_b",
            displayName: "B",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "旧版五行",
            dayMasterRelation: "旧版关系",
            compatibilityHash: mockKey,
            isInterpreted: false,
            status: .computed
        )
    }

    /// 轮询等待任意条件(F3 用例,对齐 waitForInterpretState 范式)。
    private static func waitUntil(
        timeout: TimeInterval = 8, _ condition: @escaping () -> Bool
    ) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if condition() { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        return condition()
    }

    func testOpenDetail_缓存未命中_自动起链免费解读() async throws {
        let summary = try makeAutoGenFixture(tag: "miss")
        let readsBefore = vm.remainingReads
        XCTAssertEqual(readsBefore, 10, "前置:隔离计数器满额")

        vm.openDetail(summary)

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "缓存未命中 + 次数充足 → 自动起链直达 .okFree，实际:\(vm.state)")
        if case .detail(_, _, .okFree(let text, let cached)) = vm.state {
            XCTAssertFalse(text.isEmpty, "应有解读正文")
            XCTAssertFalse(cached, "首次生成非缓存命中")
        }
        XCTAssertEqual(vm.remainingReads, readsBefore - 1, "自动起链消耗 1 次全局池配额")
        await drainDetailBackgroundTasks()
    }

    func testOpenDetail_次数耗尽_保持idle不自动起链() async throws {
        let summary = try makeAutoGenFixture(tag: "quota")
        for _ in 0..<10 { _ = counter.tryConsume(module: "compatibility_free") }
        XCTAssertEqual(vm.remainingReads, 0, "前置:全局池已耗尽")

        vm.openDetail(summary)
        // 让 cache 查询 + 自动守卫跑完(无网络调用应发生)
        try? await Task.sleep(nanoseconds: 800_000_000)

        if case .detail(_, _, let interpret) = vm.state {
            if case .idle = interpret {
                // 期望:次数耗尽保持 .idle(UI 按 remainingReads 渲染达限卡)
            } else {
                XCTFail("次数耗尽应保持 .idle，实际:\(interpret)")
            }
        } else {
            XCTFail("应保持 .detail 态，实际:\(vm.state)")
        }
        await drainDetailBackgroundTasks()
    }

    /// D1(2026-12-05 拍板):预查改读现役键——24h 内的免费层行 × 未付费 → 瞬显
    /// `.okFree(cached: true)`,零请求、零净消耗(此前读已退役的 alias 键永不命中,
    /// 靠自动起链「先扣再退」兜底)。
    func testOpenDetail_24h缓存命中_预查瞬显_零请求零消耗() async throws {
        let summary = try makeAutoGenFixture(tag: "cached")
        // 预置 24h 内缓存行(identity 对齐 MockAPIClient.health:anthropic / mock-anthropic-model)
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: AppLanguage.currentWire,
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n预置缓存正文。",
            generatedAt: .now
        )
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)

        let ok = await waitForInterpretState { state in
            if case .okFree(_, true) = state { return true }
            return false
        }
        XCTAssertTrue(ok, "24h 缓存行应由预查瞬显为 cached=true，实际:\(vm.state)")
        XCTAssertTrue(apiClient.recordedInterpretRequests.isEmpty,
                      "预查命中不起链:不得发任何 interpret 请求,实际发了 \(apiClient.recordedInterpretRequests.map(\.module))")
        XCTAssertEqual(vm.remainingReads, readsBefore, "零净消耗(连 tryConsume / refund 都不发生)")
        await drainDetailBackgroundTasks()
        XCTAssertTrue(apiClient.recordedInterpretRequests.isEmpty, "后台任务落定后同样零请求")
    }

    /// D1 层级口径(镜像跨语言分支):免费层行 × 已付费 → 不把免费 2 章固化成终态,
    /// 落到自动起链按付费层生成;付费层行 × 已付费 → 瞬显 .okPaid。
    func testOpenDetail_预查层级口径_免费行已购不固化_付费行瞬显() async throws {
        // 场景 1:只有免费层行 + 已付费 → 起链生成付费层
        let s1 = try makeAutoGenFixture(tag: "d1_free_ent")
        try entitlementStore.upsert(
            transactionId: "tx-d1-\(s1.compatibilityHash.prefix(6))",
            productId: AppleProductID.compatibilitySingle,
            contentHash: s1.compatibilityHash,
            module: EntitlementModule.compatibility,
            userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now
        )
        try interpretStore.upsert(
            contentHash: s1.compatibilityHash, module: "compatibility_free",
            promptVersion: 1, targetDate: nil, language: AppLanguage.currentWire,
            provider: "anthropic", model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n免费层正文。", generatedAt: .now
        )
        vm.openDetail(s1)
        let paid = await waitForInterpretState { state in
            if case .okPaid = state { return true }
            return false
        }
        XCTAssertTrue(paid, "已付费应落到付费层(免费行不固化),实际:\(vm.state)")
        await drainDetailBackgroundTasks()
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.map(\.module), ["compatibility_paid"],
            "只生成付费层(免费行已在手,不重取)")
        // 场景 2:两层的行都有 × 已付费 → 瞬显 .okPaid,零请求
        let s2 = try makeAutoGenFixture(tag: "d1_paid_ent")
        try entitlementStore.upsert(
            transactionId: "tx-d1-\(s2.compatibilityHash.prefix(6))",
            productId: AppleProductID.compatibilitySingle,
            contentHash: s2.compatibilityHash,
            module: EntitlementModule.compatibility,
            userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now
        )
        try interpretStore.upsert(
            contentHash: s2.compatibilityHash, module: "compatibility_paid",
            promptVersion: 1, targetDate: nil, language: AppLanguage.currentWire,
            provider: "anthropic", model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\\n小丽。\\n\\n第二章 互补与冲突总览\\n付费层正文。",
            generatedAt: .now
        )
        try presetInterpretation(s2, module: "compatibility_free", text: Self.freeText)
        let requestsBefore = apiClient.recordedInterpretRequests.count
        vm.openDetail(s2)
        var instant = false
        for _ in 0..<40 {
            if case .detail(_, _, .okPaid(_, true)) = vm.state { instant = true; break }
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        XCTAssertTrue(instant, "付费层行应由预查瞬显为 .okPaid(cached: true),实际:\(vm.state)")
        let after = apiClient.recordedInterpretRequests.dropFirst(requestsBefore).map(\.module)
        XCTAssertTrue(after.isEmpty, "付费层预查命中不起链,实际:\(after)")
        await drainDetailBackgroundTasks()
        let afterSettled = apiClient.recordedInterpretRequests.dropFirst(requestsBefore).map(\.module)
        XCTAssertTrue(afterSettled.isEmpty, "后台任务落定后同样零请求,实际:\(afterSettled)")
    }

    // MARK: - 付费后免费前两章仍在页面上(2026-12-25)

    private static let freeText = "第一章 基础相处模式\n免费正文。\n\n第二章 互补与冲突总览\n免费正文。"
    private static let paidText = "第一章 五行共振\n付费正文。"

    private static func isFree(_ state: InterpretState) -> Bool {
        if case .okFree = state { return true }
        return false
    }

    private static func isPaid(_ state: InterpretState) -> Bool {
        if case .okPaid = state { return true }
        return false
    }

    /// 预置 24h 内的缓存行(identity 对齐 MockAPIClient.health)。
    private func presetInterpretation(
        _ summary: PairSummary, module: String, text: String,
        language: String = AppLanguage.currentWire
    ) throws {
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash, module: module,
            promptVersion: 1, targetDate: nil, language: language,
            provider: "anthropic", model: "mock-anthropic-model",
            interpretation: text, generatedAt: .now
        )
    }

    private func grantEntitlement(_ summary: PairSummary) throws {
        try entitlementStore.upsert(
            transactionId: "tx-\(summary.compatibilityHash)",
            productId: AppleProductID.compatibilitySingle,
            contentHash: summary.compatibilityHash,
            module: EntitlementModule.compatibility,
            userLocalId: UserIdentity.userLocalId,
            purchasedAt: .now, originalPurchaseDate: .now
        )
    }

    /// 生效语言换成 zh-hant(注入启动快照,L1/F2 口径),zh 行才会成为跨语言源。
    private func useTraditionalChinese() {
        let keys = [AppLanguage.overrideDefaultsKey, AppLanguage.launchSnapshotDefaultsKey]
        let previous = keys.map { UserDefaults.standard.object(forKey: $0) }
        keys.forEach { UserDefaults.standard.set("zh-hant", forKey: $0) }
        addTeardownBlock {
            zip(keys, previous).forEach { UserDefaults.standard.set($1, forKey: $0) }
        }
    }

    /// 免费(前两章)与付费(后四章)是两次生成。买完等付费正文的几分钟里、以及它落地之后,
    /// 前两章都要在——此前主状态一离开 `.okFree` 它们就从页面上消失。
    func test付费后_前两章一直留在页面上_不重取() async throws {
        let summary = try makeAutoGenFixture(tag: "keepfree")
        try presetInterpretation(summary, module: "compatibility_free", text: Self.freeText)
        vm.openDetail(summary)
        let shown = await waitForInterpretState(Self.isFree)
        XCTAssertTrue(shown, "前置:免费前两章已显示，实际:\(vm.state)")

        try grantEntitlement(summary)
        vm.generateInterpretationAfterPurchase()
        let fetching = await waitForInterpretState { $0 == .fetching }
        XCTAssertTrue(fetching, "前置:付费正文生成中，实际:\(vm.state)")
        XCTAssertEqual(vm.freeChapters, .okFree(text: Self.freeText, cached: true), "生成期间")

        let paid = await waitForInterpretState(Self.isPaid)
        XCTAssertTrue(paid, "付费正文须落地，实际:\(vm.state)")
        XCTAssertEqual(vm.freeChapters, .okFree(text: Self.freeText, cached: true), "落地之后")
        await drainDetailBackgroundTasks()
        XCTAssertEqual(apiClient.recordedInterpretRequests.map(\.module), ["compatibility_paid"])
    }

    /// 本机只有付费行(换设备 / 免费行过期):补取一份前两章,不扣每日次数,
    /// 也不覆写命书里存的付费正文。
    func test已付费_本机没有前两章_补取一份_不扣次数() async throws {
        let summary = try makeAutoGenFixture(tag: "fetchfree")
        try grantEntitlement(summary)
        try presetInterpretation(summary, module: "compatibility_paid", text: Self.paidText)
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)
        let fetched = await Self.waitUntil { Self.isFree(self.vm.freeChapters) }
        XCTAssertTrue(fetched, "须补取前两章，实际:\(vm.freeChapters)")
        let paid = await waitForInterpretState(Self.isPaid)
        XCTAssertTrue(paid, "付费正文照常显示，实际:\(vm.state)")
        XCTAssertEqual(apiClient.recordedInterpretRequests.map(\.module), ["compatibility_free"])
        XCTAssertEqual(vm.remainingReads, readsBefore)
        XCTAssertEqual(
            try compatibilityStore.get(compatibilityHash: summary.compatibilityHash)?.interpretation,
            Self.paidText)
        await drainDetailBackgroundTasks()
    }

    func test已付费_前两章取失败_后四章照常_重试能恢复() async throws {
        defer { GenerationRetryScheduler.shared.clear(.compatibility) }
        GenerationRetryScheduler.shared.clear(.compatibility)
        let summary = try makeAutoGenFixture(tag: "freefail")
        try grantEntitlement(summary)
        try presetInterpretation(summary, module: "compatibility_paid", text: Self.paidText)
        apiClient.interpretResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }

        vm.openDetail(summary)
        let failed = await Self.waitUntil {
            if case .failed = self.vm.freeChapters { return true }
            return false
        }
        XCTAssertTrue(failed, "前两章那一段须显式失败，实际:\(vm.freeChapters)")
        let paid = await waitForInterpretState(Self.isPaid)
        XCTAssertTrue(paid, "后四章不受影响，实际:\(vm.state)")
        XCTAssertNil(
            GenerationRetryScheduler.shared.nextRetryAt(.compatibility),
            "只缺前两章不排 65 分钟自动重试")

        apiClient.interpretResponder = nil
        vm.loadFreeChaptersIfNeeded()
        let recovered = await Self.waitUntil { Self.isFree(self.vm.freeChapters) }
        XCTAssertTrue(recovered, "重试须恢复，实际:\(vm.freeChapters)")
        await drainDetailBackgroundTasks()
    }

    func test换对_上一对的前两章立刻清掉() async throws {
        let first = try makeAutoGenFixture(tag: "swap1")
        try presetInterpretation(first, module: "compatibility_free", text: Self.freeText)
        vm.openDetail(first)
        let shown = await Self.waitUntil { Self.isFree(self.vm.freeChapters) }
        XCTAssertTrue(shown, "前置:第一对的前两章在手，实际:\(vm.freeChapters)")

        vm.openDetail(try makeAutoGenFixture(tag: "swap2"))
        XCTAssertEqual(vm.freeChapters, .idle)
        await drainDetailBackgroundTasks()
    }

    /// D10:切语言翻原文,不另写一份——付费读者的前两章同口径。
    func test已付费_前两章只有别的语言_走翻译不另写() async throws {
        useTraditionalChinese()
        let summary = try makeAutoGenFixture(tag: "freecross")
        try grantEntitlement(summary)
        try presetInterpretation(summary, module: "compatibility_paid", text: Self.paidText)
        try presetInterpretation(
            summary, module: "compatibility_free", text: Self.freeText, language: "zh")
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)
        let translated = await Self.waitUntil { Self.isFree(self.vm.freeChapters) }
        XCTAssertTrue(translated, "实际:\(vm.freeChapters)")
        XCTAssertEqual(
            apiClient.recordedTranslateRequests.map(\.base.module), ["compatibility_free"])
        XCTAssertTrue(apiClient.recordedInterpretRequests.isEmpty)
        XCTAssertEqual(vm.remainingReads, readsBefore)
        await drainDetailBackgroundTasks()
    }

    func test已付费_前两章原文版本过期_转正常生成_不扣次数() async throws {
        useTraditionalChinese()
        let summary = try makeAutoGenFixture(tag: "freestale")
        try grantEntitlement(summary)
        try presetInterpretation(summary, module: "compatibility_paid", text: Self.paidText)
        try presetInterpretation(
            summary, module: "compatibility_free", text: Self.freeText, language: "zh")
        apiClient.translateResponder = { _ in
            throw APIError.backendError(
                code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)
        let generated = await Self.waitUntil { Self.isFree(self.vm.freeChapters) }
        XCTAssertTrue(generated, "实际:\(vm.freeChapters)")
        XCTAssertEqual(apiClient.recordedInterpretRequests.map(\.module), ["compatibility_free"])
        XCTAssertEqual(vm.remainingReads, readsBefore)
        await drainDetailBackgroundTasks()
    }

    /// 免费原文的译文在飞时刚好买了:译文仍是前两章。此前按落地那一刻的付费身份标成
    /// `.okPaid`,页面会把它当后四章接着编号。
    func test译文在飞时购买_前两章不标成付费正文() async throws {
        useTraditionalChinese()
        let summary = try makeAutoGenFixture(tag: "buyintr")
        try presetInterpretation(
            summary, module: "compatibility_free", text: Self.freeText, language: "zh")
        let translated = "第一章 基礎相處模式\n譯文。"
        apiClient.translateResponder = { _ in
            InterpretResponse(
                interpretation: translated, promptVersion: 1, cached: false, generatedAt: .now,
                provider: "anthropic", model: "mock-anthropic-model",
                language: AppLanguage.currentWire)
        }

        vm.openDetail(summary)
        let inFlight = await Self.waitUntil { !self.apiClient.recordedTranslateRequests.isEmpty }
        XCTAssertTrue(inFlight, "前置:翻译已发出")
        try grantEntitlement(summary)

        let landed = await waitForInterpretState { state in
            switch state {
            case .okFree(let text, _), .okPaid(let text, _): return text == translated
            default: return false
            }
        }
        XCTAssertTrue(landed, "译文须落地，实际:\(vm.state)")
        let isFree = await waitForInterpretState(timeout: 0, Self.isFree)
        XCTAssertTrue(isFree, "译的是免费那份，实际:\(vm.state)")
        await drainDetailBackgroundTasks()
    }

    /// 2026-12-05 拍板:其余 422(INVALID_INPUT,如称呼超长)→ 终态 .rejected:同一请求重试
    /// 必再失败——不排 65 分钟自动重试、失败退次数、后台任务落定后同请求只发过一次。
    func testOpenDetail_自动链422_落终态rejected_不排65分钟_同请求只发一次() async throws {
        defer { GenerationRetryScheduler.shared.clear(.compatibility) }
        GenerationRetryScheduler.shared.clear(.compatibility)
        let summary = try makeAutoGenFixture(tag: "rejected422")
        apiClient.interpretResponder = { _ in
            throw APIError.backendError(
                code: "INVALID_INPUT", message: "body.name_b: too long", requestId: nil)
        }
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)
        let rejected = await waitForInterpretState { state in
            if case .rejected = state { return true }
            return false
        }
        XCTAssertTrue(rejected, "422 必须落终态 .rejected，实际:\(vm.state)")
        XCTAssertEqual(vm.remainingReads, readsBefore, "失败退次数(422 未到 LLM,不得净扣)")
        XCTAssertNil(GenerationRetryScheduler.shared.nextRetryAt(.compatibility),
                     "终态被拒不得排 65 分钟自动重试")
        await drainDetailBackgroundTasks()
        let modules = apiClient.recordedInterpretRequests.map(\.module)
        XCTAssertEqual(modules.count, 1, "同请求只发一次,实际:\(modules)")
        if case .detail(_, _, let interpret) = vm.state {
            guard case .rejected = interpret else { return XCTFail("落定后须保持 .rejected:\(interpret)") }
        }
        apiClient.interpretResponder = nil
    }
    // MARK: - 503/429 长周期自动重试(2026-11-26 Compat 接入)

    /// 构造带期望引擎规则版本的 detail 态 response(镜像 makeAutoGenFixture
    /// 的 response 形态;不经 openDetail,避免自动起链与后台任务干扰注入态)。
    private func expectedRuleVersionResponse(for summary: PairSummary)
        -> CompatibilityResponse {
        CompatibilityResponse(
            compatibilityHash: summary.compatibilityHash,
            personAChart: nil, personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "互补佳", dayMasterRelation: "同气",
                zodiacMatch: "六合", branchHarmony: "无冲无刑"
            ),
            syncedFortune: [], calcRuleSnapshot: nil,
            ruleVersion: CompatibilitySnapshotStore.expectedEngineRuleVersion
        )
    }

    /// 到期通知(kind=compatibility)在 .failed 态 → 重发链走通:
    /// observer kind 过滤 → handleRetryDue 状态门 → retryInterpretation
    /// 门内生成 → .okFree;且重发前先顺延(条目重置,防在飞杀 App 丢轮)。
    /// 用通知驱动(而非直调私有 handleRetryDue),同时锁定 observer 注册与
    /// userInfo kind 载荷的消费端契约。
    func testRetryDue_FailedState_RefiresThroughGate() async throws {
        defer { GenerationRetryScheduler.shared.clear(.compatibility) }
        let summary = try makeAutoGenFixture(tag: "dueretry")
        GenerationRetryScheduler.shared.clear(.compatibility)
        // 直接注入 503 落态形态(general catch 的 .failed),不经 openDetail
        vm.state = .detail(summary, expectedRuleVersionResponse(for: summary), .failed(message: "服务暂不可用"))
        let readsBefore = vm.remainingReads

        NotificationCenter.default.post(
            name: GenerationRetryScheduler.dueNotification, object: nil,
            userInfo: [GenerationRetryScheduler.kindUserInfoKey:
                        GenerationRetryScheduler.Kind.compatibility.rawValue]
        )

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true } else { return false }
        }
        XCTAssertTrue(ok, "到期重发应经 retryInterpretation 门内重新生成直达 .okFree，实际:\(vm.state)")
        XCTAssertNotNil(
            GenerationRetryScheduler.shared.nextRetryAt(.compatibility),
            "到期命中应先顺延一轮(handleRetryDue 先 schedule 再重发)"
        )
        XCTAssertEqual(
            vm.remainingReads, readsBefore - 1,
            "重发经正常计费链消耗 1 次(无豁免标记,非豁免透传)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 到期通知在 .idle 态(次数耗尽的达限卡形态)→ 清条目自愈、不重发
    /// (购买语义,2026-11-26 拍板);异 kind(dailyFortune)通知被 observer
    /// 过滤,条目与状态都不动。
    func testRetryDue_IdleState_ClearsEntryWithoutRefire() async throws {
        defer { GenerationRetryScheduler.shared.clear(.compatibility) }
        let summary = try makeAutoGenFixture(tag: "dueidle")
        GenerationRetryScheduler.shared.clear(.compatibility)
        vm.state = .detail(summary, expectedRuleVersionResponse(for: summary), .idle)
        let readsBefore = vm.remainingReads
        GenerationRetryScheduler.shared.schedule(.compatibility, retryAfter: 3900)

        // 异 kind:compat observer 必须忽略(不.Clear 不重发)
        NotificationCenter.default.post(
            name: GenerationRetryScheduler.dueNotification, object: nil,
            userInfo: [GenerationRetryScheduler.kindUserInfoKey:
                        GenerationRetryScheduler.Kind.dailyFortune.rawValue]
        )
        try? await Task.sleep(nanoseconds: 400_000_000)
        XCTAssertNotNil(
            GenerationRetryScheduler.shared.nextRetryAt(.compatibility),
            "异 kind 通知不得触发 compat 清条目"
        )
        guard case .detail(_, _, let afterForeignKind) = vm.state,
              case .idle = afterForeignKind else {
            XCTFail("异 kind 不得引起状态变化,实际:\(vm.state)"); return
        }

        // 本 kind + .idle → 清条目、仍不重发
        NotificationCenter.default.post(
            name: GenerationRetryScheduler.dueNotification, object: nil,
            userInfo: [GenerationRetryScheduler.kindUserInfoKey:
                        GenerationRetryScheduler.Kind.compatibility.rawValue]
        )
        let cleared = await Self.waitUntil {
            GenerationRetryScheduler.shared.nextRetryAt(.compatibility) == nil
        }
        XCTAssertTrue(cleared, ".idle 态到期应清条目自愈(购买语义,不自动重试)")
        guard case .detail(_, _, let afterIdle) = vm.state,
              case .idle = afterIdle else {
            XCTFail(".idle 达限卡形态不得自动重发,实际:\(vm.state)"); return
        }
        XCTAssertEqual(vm.remainingReads, readsBefore, ".idle 态不得发起生成(零消耗)")
        await drainDetailBackgroundTasks()
    }

    func testOpenDetail_跨语言付费原文无权限_不早退卡死_自动起链免费层() async throws {
        // 2026-10-01 合并语义修复(match #13 自动起链 × yuyan D10.5 跨语言守卫):
        // 仅有其它语言(en)的付费层缓存 + 无 entitlement → 不展示付费原文(越权)、
        // 不提示翻译,也**不早退**——#13 已拔除手动生成入口,早退会让 UI 停在
        // 无人触发的推演态死路;应落到自动起链按免费层生成。
        // 语言健壮:en 设备下该行变成当前语言命中(cross 返回 nil),殊途同归
        // .okFree + 消耗 1 次,断言不变。
        let summary = try makeAutoGenFixture(tag: "crosspaid")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_paid",
            promptVersion: 1,
            targetDate: nil,
            language: "en",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "Chapter 1 Cross-language paid original.",
            generatedAt: .now
        )
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "paid 锁定路径应落到自动起链免费层，不停在 idle 死路，实际:\(vm.state)")
        XCTAssertNil(vm.translationOffer, "无权限的付费原文不得触发翻译提议")
        XCTAssertEqual(vm.remainingReads, readsBefore - 1, "免费层生成消耗 1 次全局池")
        await drainDetailBackgroundTasks()
    }

    /// F3(2026-10-02):自动翻译失败 → 返回列表 → 重开同一对不得死路。
    /// openDetail 会清 translationFailed 并重建 offer,会话去重不让自动
    /// 翻译再起——去重命中必须恢复 translationFailed=true(提示条以手动
    /// 重试形态出现);修复前停在旧语言原文,无重试、无生成,重启前无出路。
    func testOpenDetail_自动翻译失败后重开同对_恢复失败提示条不自动重试() async throws {
        // 生效语言锁定 zh-hant(注入启动快照,L1/F2 口径),zh 免费原文才会
        // 成为跨语言源
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }
        let summary = try makeAutoGenFixture(tag: "f3reopen")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n跨语言原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "AI_PROVIDER_ERROR", message: "同构校验失败", requestId: nil)
        }

        // 第一次打开:自动翻译失败 → translationFailed = true(提示条出现)
        vm.openDetail(summary)
        let firstFailed = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(firstFailed, "跨语言命中应先展示原文 .okFree，实际:\(vm.state)")
        let failedShown = await Self.waitUntil(timeout: 8) { self.vm.translationFailed }
        XCTAssertTrue(failedShown, "自动翻译失败必须置 translationFailed(提示条重试入口)，实际 offer=\(String(describing: vm.translationOffer)) failed=\(vm.translationFailed)")
        let translateCountAfterFirst = apiClient.recordedTranslateRequests.count
        XCTAssertGreaterThan(translateCountAfterFirst, 0)

        // 重开同一对:openDetail 清 failed + 重建 offer → 去重命中 → 必须恢复
        // failed(修复前 false 恒 false:提示条永不出现 = 死路)
        vm.openDetail(summary)
        let restored = await Self.waitUntil(timeout: 8) {
            self.vm.translationOffer != nil && self.vm.translationFailed
        }
        XCTAssertTrue(restored, "重开后必须有 offer + translationFailed(提示条手动重试形态)，实际 offer=\(String(describing: vm.translationOffer)) failed=\(vm.translationFailed)")
        XCTAssertEqual(
            apiClient.recordedTranslateRequests.count, translateCountAfterFirst,
            "去重命中不得新增翻译请求(自动不重试语义不变)"
        )
        await drainDetailBackgroundTasks()
    }

    /// #2(2026-10-07 review):豁免重生成在飞时重进同对 → 不得再起翻译。
    /// 修复前:重进 → 跨语言命中 → 续译 → 再收 STALE → generateInterpretation
    /// 取消**在飞且后端已扣费**的重生成 → 再起新重生成(同对双花 LLM);
    /// 若用户不在页面时重生成失败,结局键停留 .interrupted,每次重进重复
    /// 「翻译→409→重生成」整圈。修复:在飞守卫 + 失败落定不依赖 UI 态。
    func testOpenDetail_豁免重生成在飞_重进不再翻译不重复起链() async throws {
        // 生效语言 zh-hant(zh 原文行 → 跨语言命中 + 自动翻译;L1/F2 双写)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }
        let summary = try makeAutoGenFixture(tag: "inflight")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n跨语言原文。",
            generatedAt: .now
        )
        // 翻译恒 409(触发豁免重生成);重生成成功
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        apiClient.interpretResponder = { _ in
            InterpretResponse(
                interpretation: "第一章 基础相处模式\n\n豁免重生成正文。",
                promptVersion: 1, cached: false, generatedAt: .now,
                provider: "anthropic", model: "mock-anthropic-model",
                language: AppLanguage.currentWire
            )
        }
        let readsBefore = vm.remainingReads

        // 第一次打开:跨语言命中 → 自动翻译 → 409 → 豁免重生成起跑(mock
        // interpret 400ms 窗口 = 在飞期)
        vm.openDetail(summary)
        let inFlight = await Self.waitUntil(timeout: 8) {
            !self.apiClient.recordedInterpretRequests.isEmpty
        }
        XCTAssertTrue(inFlight, "前置:豁免重生成必须已发起(interpret 在飞)")
        let translateAfterFirst = apiClient.recordedTranslateRequests.count
        XCTAssertEqual(translateAfterFirst, 1, "前置:恰好一次翻译尝试(收到 409 后转降级)")

        // 在飞窗口内重进:跨语言探测命中也不得续译/重复起链(修复点)
        vm.openDetail(summary)
        let settled = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(settled, "在飞豁免重生成落定后应写 .okFree，实际:\(vm.state)")
        try? await Task.sleep(nanoseconds: 600_000_000)

        XCTAssertEqual(
            apiClient.recordedTranslateRequests.count, 1,
            "重进不得再起翻译(在飞重生成会落当前语言内容;再译=再 409=双花)"
        )
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.count, 1,
            "重生成恰好一次(不得取消在飞再起新链)"
        )
        XCTAssertEqual(vm.remainingReads, readsBefore, "豁免重生成全程不扣次数")
        await drainDetailBackgroundTasks()
    }

    /// #1(2026-10-07 review):引擎规则版本过期的快照,computePair 预查不得
    /// 复用(旧合冲标签与新版刑害点名同屏自相矛盾)——必须落穿 API 重算,
    /// 新档携带当前引擎版本。CLAUDE.md「同一输入同一输出(含规则快照)」。
    func testCompute_规则版本过期的快照_预查落穿API重算() async throws {
        let chartA = try insertChart(hash: "rv_a", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "rv_b", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "rv_b")

        // 旧规则快照(canonicalKey 命中键,ruleVersion 1 < 期望值)
        let canonicalKey = CompatibilitySnapshotStore.canonicalKey(
            aHash: "rv_a", bHash: "rv_b", context: "general"
        )
        _ = try insertCompatibilitySnapshot(
            response: CompatibilityResponse(
                compatibilityHash: canonicalKey,
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "互补佳", dayMasterRelation: "同气",
                    zodiacMatch: "六合", branchHarmony: "多合少冲"  // 旧标签
                ),
                syncedFortune: [], calcRuleSnapshot: nil,
                ruleVersion: 1
            ),
            aHash: "rv_a", bHash: "rv_b", context: "general"
        )

        vm.compute()
        // 单对算成直达 detail;预查判过期 → 走 API,summary hash = mock 落档键
        let done = await Self.waitUntil(timeout: 8) {
            if case .detail = self.vm.state { return true }
            return self.vm.state == .list
        }
        XCTAssertTrue(done, "compute 应落成，实际:\(vm.state)")

        let usedHash = vm.summaries.first?.compatibilityHash
        XCTAssertNotEqual(usedHash, canonicalKey, "规则版本过期的快照不得复用(必须落穿 API 重算)")
        if case .detail(let s, _, _) = vm.state {
            XCTAssertEqual(s.compatibilityHash, usedHash, "detail 展示的必须是重算结果")
        }
        // 重算落档携带当前引擎版本(mock 响应镜像 expectedEngineRuleVersion)
        let recomputed = try compatibilityStore.get(compatibilityHash: usedHash ?? "")
        XCTAssertEqual(
            recomputed?.engineRuleVersion, CompatibilitySnapshotStore.expectedEngineRuleVersion,
            "重算快照必须带当前引擎版本(下次预查可复用)"
        )
        await drainDetailBackgroundTasks()
    }

    /// #1(2026-10-07 review)openDetail 侧:规则版本过期快照先渲染旧值,后台
    /// refreshStaleEngineAssessment 重算须真实发生且原位刷新——锁「openDetail 内
    /// cancel 块与刷新任务创建的顺序」:修复前 refresh 任务创建后立即被同函数
    /// 尾部的 engineRefreshTask?.cancel() 取消,请求静默死掉(快照停留旧版本,
    /// 断言超时)。快照落库键取 mock compatibility 响应键公式
    /// (mock_compat_{aHash}_{bHash}_{context}),重算 upsert 同键 → store 轮询可见。
    func testOpenDetail_规则版本过期_渲染旧值后台重算原位刷新() async throws {
        let chartA = try insertChart(hash: "odr_a", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "odr_b", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        // mock compatibility(mode A)的落档键 —— 后台重算 upsert 同键,自愈可见
        let mockKey = "mock_compat_odr_a_odr_b_general"
        _ = try insertCompatibilitySnapshot(
            response: CompatibilityResponse(
                compatibilityHash: mockKey,
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "旧版五行结论", dayMasterRelation: "旧版日主关系",
                    zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
                ),
                syncedFortune: [], calcRuleSnapshot: nil,
                ruleVersion: 1
            ),
            aHash: "odr_a", bHash: "odr_b", context: "general"
        )
        let summary = PairSummary(
            id: mockKey,
            entry: .archived(snapshotHash: "odr_b"),
            personBHash: "odr_b",
            displayName: "B",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "旧版五行结论",
            dayMasterRelation: "旧版日主关系",
            compatibilityHash: mockKey,
            isInterpreted: false,
            status: .computed
        )

        vm.openDetail(summary)

        // 先渲染旧值(同步):detail 态 + 旧标签,不得因过期而拒绝渲染
        guard case .detail(let s0, let r0, _) = vm.state else {
            XCTFail("过期快照也应先渲染 detail 旧值，实际:\(vm.state)")
            return
        }
        XCTAssertEqual(s0.id, mockKey)
        XCTAssertEqual(r0.qualitativeAssessment.fiveElements, "旧版五行结论", "首屏渲染旧值(离线也有内容)")

        // 后台重算真实发生:store 同键快照被 mock 响应覆盖(engine 版本刷新)
        let recomputed = await Self.waitUntil(timeout: 8) {
            let snap = try? self.compatibilityStore.get(compatibilityHash: mockKey)
            return snap?.engineRuleVersion == CompatibilitySnapshotStore.expectedEngineRuleVersion
        }
        XCTAssertTrue(recomputed, "后台重算必须落库自愈(修复前任务被取消，快照停留旧版本)")

        // 原位刷新:仍在本对 detail,评估卡换成新标签(mock 标签 ≠ 旧版标签)
        let refreshed = await Self.waitUntil(timeout: 8) {
            if case .detail(let s, let r, _) = self.vm.state {
                return s.id == mockKey && r.qualitativeAssessment.fiveElements == "互补佳"
            }
            return false
        }
        XCTAssertTrue(refreshed, "重算落定后应原位刷新评估卡，实际:\(vm.state)")
        await drainDetailBackgroundTasks()
    }

    /// R3(2026-10-02 review,bug 分支):翻译遇 409 STALE_SOURCE(原文版本
    /// 过期)→ 不停失败态等用户手动重试(旧路径手动重试还会照常扣合盘次数,
    /// 与深度解析 L4 豁免口径不一致);必须**自动**落穿重新生成且豁免次数。
    func testOpenDetail_翻译STALE_SOURCE_自动免费重生成不扣次数() async throws {
        // 目标语言 zh-hant(与 zh 原文行不同 → 跨语言命中 + 自动翻译;
        // 生效语言读启动快照,双写 = 模拟「重启后 zh-hant 生效」)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        let summary = try makeAutoGenFixture(tag: "stale")
        // zh 原文行(身份与 MockAPIClient.health 一致)
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)

        // STALE → 自动落穿生成 → .okFree(mock 生成占位文案,非 zh 原文)
        let ok = await waitForInterpretState { state in
            if case .okFree(let text, _) = state {
                return text.contains("Mock 命书占位")
            }
            return false
        }
        XCTAssertTrue(ok, "STALE 必须自动转重新生成，不停在失败态，实际:\(vm.state)")
        XCTAssertEqual(
            apiClient.recordedTranslateRequests.count, 1,
            "必须先尝试过一次翻译(收到 409)"
        )
        let generatedModules = apiClient.recordedInterpretRequests.map(\.module)
        XCTAssertTrue(
            generatedModules.contains("compatibility_free"),
            "STALE 后必须落穿网络生成，实际:\(generatedModules)"
        )
        XCTAssertEqual(
            vm.remainingReads, readsBefore,
            "降级重生成必须豁免合盘次数(R3:语言切换引起，非用户过错)"
        )
        XCTAssertNil(vm.translationOffer, "重新生成已取代翻译提议")
        await drainDetailBackgroundTasks()
    }

    /// Bug5(2026-10-06 review 核实):STALE 降级重生成失败后落 .failed,重试
    /// (retryInterpretation)必须透传豁免——不得把语言切换成本转嫁用户配额
    /// (修复前重试恒走 generateInterpretation() 默认 false:正常扣次数;次数
    /// 耗尽用户则直接卡 dailyLimitReached;与深度解析「重试再降级仍豁免」不一致)。
    func testSTALE降级重生成失败_重试透传豁免不扣次数() async throws {
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        let summary = try makeAutoGenFixture(tag: "stalefail")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        // 降级重生成第一击失败(网络);重试时恢复默认应答
        apiClient.interpretResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }
        let readsBefore = vm.remainingReads

        vm.openDetail(summary)
        let failed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(failed, "STALE 降级重生成失败必须落 .failed，实际:\(vm.state)")
        XCTAssertEqual(vm.remainingReads, readsBefore, "豁免路径失败不得动配额(没扣不退)")

        // 重试:透传豁免(修复前走默认 false 正常扣次数)
        apiClient.interpretResponder = nil
        vm.retryInterpretation()
        let ok = await waitForInterpretState { state in
            if case .okFree(let text, _) = state { return text.contains("Mock 命书占位") }
            return false
        }
        XCTAssertTrue(ok, "重试必须落穿生成成功，实际:\(vm.state)")
        XCTAssertEqual(
            vm.remainingReads, readsBefore,
            "STALE 降级链的重试必须透传豁免(语言切换成本不转嫁用户配额)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 新#1(2026-10-07 review):STALE 降级重生成**成功**后豁免标记必须清除。
    /// 修复前 exemptAttemptCompatHash 成功不清——本对后续任何非豁免来源的
    /// 重试经 retryInterpretation 都蹭到免配额。鉴别:成功后耗尽共享池 +
    /// 清掉缓存行,再 retryInterpretation——标记已清 → 正常扣次 →
    /// dailyLimitReached 拦截;标记残留(修复前)→ 透传豁免 → 照常生成成功。
    func testSTALE降级成功后_豁免标记清除_耗尽后的重试不再蹭免配额() async throws {
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        let summary = try makeAutoGenFixture(tag: "staleok")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        vm.openDetail(summary)
        let ok = await waitForInterpretState { state in
            if case .okFree(let text, _) = state { return text.contains("Mock 命书占位") }
            return false
        }
        XCTAssertTrue(ok, "前置:STALE 降级重生成必须成功，实际:\(vm.state)")

        // 耗尽共享池 + 清掉本对全部解读缓存行(否则重试命中缓存,鉴别失效)
        while counter.tryConsume(module: "test_drain") {}
        XCTAssertEqual(vm.remainingReads, 0, "前置:共享池已耗尽")
        let allRows = try container.mainContext.fetch(FetchDescriptor<InterpretationCache>())
        for row in allRows { try interpretStore.delete(row) }

        let interpretCalls = apiClient.recordedInterpretRequests.count
        vm.retryInterpretation()
        let limitReached = await waitForInterpretState { state in
            if case .dailyLimitReached = state { return true }
            return false
        }
        XCTAssertTrue(limitReached, "豁免标记成功已清:耗尽后的重试必须走正常扣次 → 达限拦截，实际:\(vm.state)")
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.count, interpretCalls,
            "不得再发 interpret(豁免不透传，修复前会免配额照常生成)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 上轮#4(2026-10-07 review):STALE 降级重生成**还没跑就先记 .failed** 是
    /// 把「进行中」谎报成「已失败」——中途退出 detail 再进来会看到假失败提示条,
    /// 而非自动续跑。修复后 STALE 分支记 .interrupted,重开自动续译;真失败
    /// 才由 generateInterpretation 落 .failed。
    func testSTALE降级重生成被中断_重开自动续跑不现假失败() async throws {
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        let summary = try makeAutoGenFixture(tag: "staleint")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        // 第一次翻译:STALE(触发降级);第二次(重开续译):译文透传成功
        apiClient.translateResponder = { [weak apiClient] request in
            if apiClient?.recordedTranslateRequests.count ?? 0 <= 1 {
                throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
            }
            return InterpretResponse(
                interpretation: request.sourceInterpretation,
                promptVersion: 1, cached: false, generatedAt: .now,
                provider: "anthropic", model: "mock-anthropic-model",
                language: "zh-hant", translatedFrom: request.sourceLanguage
            )
        }
        vm.openDetail(summary)
        // STALE → 自动落穿重生成:等 interpret 真实发出(mock 400ms 窗口内)
        let regenStarted = await Self.waitUntil {
            self.apiClient.recordedInterpretRequests.contains { $0.module == "compatibility_free" }
        }
        XCTAssertTrue(regenStarted, "前置:STALE 降级重生成必须已发起")
        // 重生成在飞时退出 detail(取消三任务)= 用户中途退出
        vm.clearDetailKeepRoster()
        try? await Task.sleep(nanoseconds: 300_000_000)

        // 重开同对:结局 .interrupted(非 .failed)→ 自动续译而非恢复假失败提示条。
        // 注意先等翻译请求真实发出:openDetail 会先落 .okFree(原文展示态)再
        // 异步起翻译,只等状态会在翻译发出前就通过。
        vm.openDetail(summary)
        let translateResumed = await Self.waitUntil(timeout: 10) {
            self.apiClient.recordedTranslateRequests.count >= 2 && !self.vm.isTranslating
        }
        XCTAssertTrue(translateResumed, "重开必须自动重发翻译并译完(修复前 .failed 拦住自动续译，停在 1 次)，实际 count=\(apiClient.recordedTranslateRequests.count) translating=\(vm.isTranslating)")
        XCTAssertFalse(vm.translationFailed, "不得出现假失败提示条(修复前 .failed 提前落定，重开恢复失败态)")
        let translated = await waitForInterpretState { state in
            if case .okFree(let text, _) = state { return text.contains("简体原文") }
            return false
        }
        XCTAssertTrue(translated, "续译必须落 .okFree(译文透传)，实际:\(vm.state)")
        await drainDetailBackgroundTasks()
    }

    // MARK: - 2026-10-07 第七轮外评(取消分诊 / 引擎规则门 / 回落收窄 / 按对豁免)

    /// 🔴#1:请求被取消但 Task 未取消(session 失效等基建性取消)→ 按真失败
    /// 落 .failed(重试入口在)。修复前该分支静默 return:状态机停在 .fetching
    /// 且 interpretInFlight 已被 defer 清掉——页面死转圈,而手动生成入口已
    /// 拔除(#13),用户无出路。
    func test自动生成_请求取消但Task未取消_落failed不死转圈() async throws {
        let summary = try makeAutoGenFixture(tag: "urlcancel")
        apiClient.interpretResponder = { _ in
            throw APIError.networkError(URLError(.cancelled))
        }

        vm.openDetail(summary)
        let failed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(failed, "基建性取消必须落 .failed(修复前静默 return 死转圈)，实际:\(vm.state)")

        // 重试入口必须可用:恢复默认应答 → 重试成功
        apiClient.interpretResponder = nil
        vm.retryInterpretation()
        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "失败态重试必须可达 .okFree，实际:\(vm.state)")
        await drainDetailBackgroundTasks()
    }

    /// D4 B1:任一盘存档缺出生信息原料(早于 3695b6a 的老快照,无
    /// archived_birth_datetime)→ 自动生成链落「请重新排盘」态:零 interpret 请求,
    /// 不排 65 分钟自动重试(重试必再缺料)。
    func test出生信息缺料_落重新排盘态_零请求() async throws {
        let summary = try makeAutoGenFixture(tag: "birthMissing")
        // B 盘剥掉 archived_birth_datetime(upsert 注入存档 payload 的键)
        let chartB = try XCTUnwrap(vm.archivedCharts.last)
        let stored = try XCTUnwrap(chartStore.get(contentHash: chartB.snapshotHash))
        var root = try XCTUnwrap(
            JSONSerialization.jsonObject(with: stored.payload) as? [String: Any])
        XCTAssertNotNil(
            root.removeValue(forKey: "archived_birth_datetime"), "前置:新档确有该字段")
        stored.payload = try JSONSerialization.data(withJSONObject: root)
        try container.mainContext.save()

        vm.openDetail(summary)
        let expired = await waitForInterpretState { state in
            if case .birthInfoUnavailable = state { return true }
            return false
        }
        XCTAssertTrue(expired, "出生信息缺料必须落「重新排盘」态，实际:\(vm.state)")
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "缺料请求不得发出(后端无法重算绑定)")
        await drainDetailBackgroundTasks()
    }

    /// 🟠#2:引擎规则门——重算失败(离线)时不得起自动生成(旧标签会随
    /// prompt 写进正文并落双层缓存,重算成功后正文滞后 24h 与评估卡矛盾);
    /// 门未过在 .idle 形态下显式失败给重试入口(不写失败 =「推演中」死转圈)。
    func testOpenDetail_重算失败_不起自动生成_显式失败() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gate2")
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }

        vm.openDetail(summary)

        let failed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(failed, "门未过必须显式失败(重试入口)，实际:\(vm.state)")
        // 门拦下自动生成:零 interpret 请求(旧标签不得进生成 prompt)
        try? await Task.sleep(nanoseconds: 800_000_000)
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "重算失败时不得自动生成(旧标签进 prompt = 正文按旧规则缓存 24h)，实际 interpret=\(apiClient.recordedInterpretRequests.count)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🟠#3:翻译 409 STALE_SOURCE 的豁免重生成同样过引擎规则门——本对规则
    /// 过期且重算未成时暂缓重生成:恢复失败提示条走手动(网络恢复重算成功
    /// 后手动重试自愈),原文展示态不动,零 interpret 请求。
    func testTranslate_STALE_SOURCE_引擎规则过期_暂缓重生成() async throws {
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        let summary = try makeStaleEngineRuleFixture(tag: "gate3")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }

        vm.openDetail(summary)

        let bannerShown = await Self.waitUntil {
            self.vm.translationOffer != nil && self.vm.translationFailed
        }
        XCTAssertTrue(
            bannerShown,
            "门未过恢复失败提示条(手动重试入口)，实际 offer=\(String(describing: vm.translationOffer)) failed=\(vm.translationFailed)"
        )
        // 原文展示态保持(门失败不得覆盖跨语言原文)
        if case .detail(_, _, let interpret) = vm.state {
            guard case .okFree(let text, _) = interpret, text.contains("简体原文") else {
                XCTFail("原文展示态不得被门失败覆盖，实际:\(interpret)")
                return
            }
        } else {
            XCTFail("应保持 detail 态，实际:\(vm.state)")
            return
        }
        try? await Task.sleep(nanoseconds: 800_000_000)
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "规则过期未重算成时不得重生成(旧标签不得进 prompt)，实际 interpret=\(apiClient.recordedInterpretRequests.count)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🟠#3 补充(三查 R1 回归):门失败恢复提示条后网络恢复再点重试——门
    /// 不得被已落定的**死重算任务**钉死(engineRefreshTask 从不置 nil,修复前
    /// 门只等死任务、复验恒过期,提示条死循环):复用任务验旧后须补发一次
    /// 重算,门过 → 豁免重生成落地,原文态被新正文取代。
    func testTranslate_STALE_SOURCE_重试时死任务复用_补发重算自愈() async throws {
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        let summary = try makeStaleEngineRuleFixture(tag: "gate3r")
        try interpretStore.upsert(
            contentHash: summary.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }

        vm.openDetail(summary)
        let bannerShown = await Self.waitUntil {
            self.vm.translationOffer != nil && self.vm.translationFailed
        }
        XCTAssertTrue(
            bannerShown,
            "前置:首进门失败恢复失败提示条，实际 offer=\(String(describing: vm.translationOffer)) failed=\(vm.translationFailed)"
        )

        // 网络恢复:重算回落默认 mock(ruleVersion = expected,upsert 覆盖旧快照)
        apiClient.compatibilityResponder = nil
        vm.acceptTranslation()

        let regenerated = await waitForInterpretState { state in
            if case .okFree(let text, _) = state { return text.contains("Mock 命书占位") }
            return false
        }
        XCTAssertTrue(
            regenerated,
            "重试必须自愈:复用死任务验旧后补发重算过门，豁免重生成落地，实际:\(vm.state)"
        )
        XCTAssertNil(vm.translationOffer, "重生成落地后翻译提议收口")
        await drainDetailBackgroundTasks()
    }

    /// 🟠 购买路径补漏(2026-10-07 外评,第七轮只修了 409 半边):门等待期(.idle)购买完成时,
    /// 购买回调直调 generateInterpretation 会把旧标签写进已购正文并落
    /// (hash, compatibility_paid) 缓存(后端缓存活过 24h,错配长期存在)。
    /// 修复后购买回调过引擎规则门——重算未成时零 interpret 请求 + .failed
    /// 透真根因(付费后网络恢复手动重试自愈,重试入口不走门)。
    func test购买回调_引擎规则过期重算失败_不生成旧标签已购正文() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gateP1")
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }
        // 直构 detail 态(购买回调前置 = 门等待期的 .idle 形态;不经
        // openDetail——那是另一条已被门保护的自动链路径)
        vm.state = .detail(summary, CompatibilityResponse(
            compatibilityHash: summary.compatibilityHash,
            personAChart: nil, personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "旧版五行", dayMasterRelation: "旧版关系",
                zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
            ),
            syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
        ), .idle)

        vm.generateInterpretationAfterPurchase()

        let failed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(failed, "门未过必须显式失败(已付款用户有重试入口)，实际:\(vm.state)")
        try? await Task.sleep(nanoseconds: 800_000_000)
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "规则过期未重算成时购买回调不得生成(旧标签不得进已购 prompt)，实际 interpret=\(apiClient.recordedInterpretRequests.count)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🟠 购买路径补漏(外评续):重算成功过门后,购买回调按**当前**(重算已原位
    /// 刷新的)标签生成——prompt 必须携带新标签,旧标签不得混入。
    func test购买回调_重算成功过门_按新标签生成() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gateP2")
        vm.state = .detail(summary, CompatibilityResponse(
            compatibilityHash: summary.compatibilityHash,
            personAChart: nil, personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "旧版五行", dayMasterRelation: "旧版关系",
                zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
            ),
            syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
        ), .idle)
        let readsBefore = vm.remainingReads

        vm.generateInterpretationAfterPurchase()

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "重算过门后购买回调必须落地生成，实际:\(vm.state)")
        XCTAssertEqual(apiClient.recordedInterpretRequests.count, 1, "恰好一次 interpret 请求")
        if let req = apiClient.recordedInterpretRequests.first {
            // D4 B1:标签由服务端从两盘出生信息重算(引擎确定性),客户端不再组装 prompt——
            // 这里锁「请求携带两盘出生信息 + 语境」,标签正确性由后端 test_context_assembler 锁定
            XCTAssertNotNil(req.birthB, "合盘请求须携带 B 盘出生信息")
            XCTAssertNotNil(req.compatContext, "合盘请求须携带语境")
            XCTAssertFalse(req.contentHash.isEmpty, "content_hash = 重算后的 compatibility_hash")
        }
        XCTAssertEqual(vm.remainingReads, readsBefore - 1, "购买回调生成消耗 1 次全局池配额")
        await drainDetailBackgroundTasks()
    }

    /// 🔴 第九轮 #1(重试绕过门):门失败(.failed)恰好把用户推向重试入口,
    /// 修复前 retryInterpretation 直调 generateInterpretation——旧标签照样进
    /// prompt。修复后重试过门:重算仍失败时零 interpret 请求 + .failed 透按对
    /// 根因(离线 → 网络不可用文案);网络恢复后重试自愈(门内补发重算)。
    func test重试_引擎规则过期_过门拦截不生成旧标签_网络恢复后自愈() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gateR1")
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }
        vm.openDetail(summary)
        let gateFailed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(gateFailed, "前置:自动链过门失败落 .failed(重试入口出现)，实际:\(vm.state)")

        // 重试:门拦截(重算仍离线),旧标签不得进 prompt
        vm.retryInterpretation()
        try? await Task.sleep(nanoseconds: 800_000_000)
        if case .detail(_, _, .failed(let message)) = vm.state {
            XCTAssertEqual(
                message, L10n.Errors.networkTitle,
                "门失败文案按对透根因(离线 → 网络不可用)，实际:\(message)"
            )
        } else {
            XCTFail("重试过门失败应保持 .failed，实际:\(vm.state)")
        }
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "重试同样受门限:重算未成不得生成(旧标签不进 prompt)，实际 interpret=\(apiClient.recordedInterpretRequests.count)"
        )

        // 网络恢复:重试自愈(门内补发重算 → 过门 → 生成落地)
        apiClient.compatibilityResponder = nil
        vm.retryInterpretation()
        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "网络恢复后重试必须自愈(重算成功过门生成)，实际:\(vm.state)")
        await drainDetailBackgroundTasks()
    }

    /// 🔴 第九轮 #2(版本号不收敛不得拦死):重算**成功**但服务端版本仍落后
    /// (部署倒挂 / 旧后端不回 rule_version)——标签已是服务端当前口径,门必须
    /// 放行生成。修复前:verify 恒 false → 所有对(含购买回调)永久「未知错误」
    /// 且不能自愈。三查追加断言:放行链的 prompt 与评估卡都必须携带**重算后**
    /// 的服务端标签(state 原位刷新不以版本新鲜度为前置——否则放行论据
    /// 「标签已是服务端当前口径」落空,旧本地标签照样进双层缓存)。
    func test引擎门_重算成功但版本落后_放行生成不卡死() async throws {
        let tag = "gateVL"
        let summary = try makeStaleEngineRuleFixture(tag: tag)
        // 重算成功但 ruleVersion 仍 1(< expected):模拟服务端版本落后
        apiClient.compatibilityResponder = { _ in
            CompatibilityResponse(
                compatibilityHash: "mock_compat_\(tag)_a_\(tag)_b_general",
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "倒挂新版五行", dayMasterRelation: "倒挂新版关系",
                    zodiacMatch: "倒挂六合", branchHarmony: "倒挂无冲"
                ),
                syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
            )
        }

        vm.openDetail(summary)

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(
            ok,
            "重算成功 + 版本落后(服务端当前口径)必须放行生成，不得永久拦截，实际:\(vm.state)"
        )
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.count, 1,
            "恰好一次 interpret(放行后正常生成)"
        )
        // 放行链生成的 prompt 必须携带重算后的服务端标签(镜像 gateP2 断言)
        if let req = apiClient.recordedInterpretRequests.first {
            // D4 B1:标签由服务端从两盘出生信息重算(引擎确定性),客户端不再组装 prompt——
            // 这里锁「请求携带两盘出生信息 + 语境」,标签正确性由后端 test_context_assembler 锁定
            XCTAssertNotNil(req.birthB, "合盘请求须携带 B 盘出生信息")
            XCTAssertNotNil(req.compatContext, "合盘请求须携带语境")
            XCTAssertFalse(req.contentHash.isEmpty, "content_hash = 重算后的 compatibility_hash")
        }
        // 评估卡同样随重算原位刷新(卡与正文同源,不再 24h 错配)
        if case .detail(_, let response, _) = vm.state {
            XCTAssertEqual(
                response.qualitativeAssessment.fiveElements, "倒挂新版五行",
                "重算成功后评估卡必须原位刷新为服务端当前标签，实际:\(response.qualitativeAssessment.fiveElements)"
            )
        }
        await drainDetailBackgroundTasks()
    }

    /// 🟠 第九轮 #3(达限卡被门失败覆盖):次数耗尽 + 规则过期时,门不看剩余
    /// 次数直接写 .failed 会把「达限 + 购买」卡换掉。修复后耗尽维持 .idle
    /// (UI 按 remainingReads 渲染达限卡),不过门、不写失败、零 interpret。
    func test自动链_次数耗尽_维持idle达限卡不被门失败覆盖() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gateQ")
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }
        while counter.tryConsume(module: "test_drain") {}
        XCTAssertEqual(vm.remainingReads, 0, "前置:共享池已耗尽")

        vm.openDetail(summary)
        // 等待自动链走完(缓存 miss → 形态/门判定)
        try? await Task.sleep(nanoseconds: 800_000_000)

        if case .detail(_, _, let interpret) = vm.state {
            guard case .idle = interpret else {
                XCTFail("次数耗尽必须维持 .idle(UI 渲染达限卡)，不得被门失败盖 .failed，实际:\(interpret)")
                return
            }
        } else {
            XCTFail("应保持 detail 态，实际:\(vm.state)")
            return
        }
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "耗尽时不得发注定 dailyLimitReached 的生成，实际 interpret=\(apiClient.recordedInterpretRequests.count)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🟠 第九轮 #4(购买后生成任务无人管):购买回调的门 Task 不持有——门
    /// 等待期退出再重进同对,自动链已起生成,旧购买门任务随后落定又调
    /// generateInterpretation = 双 LLM + 双扣次数。修复后 interpretGateTask 被
    /// clearDetail/openDetail 取消,只自动链一次生成。
    func test购买回调_门等待期退出重进_不双起生成() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gateD")
        // 直构 detail(购买回调形态;默认 mock 重算 300ms → 门处于等待期)
        vm.state = .detail(summary, CompatibilityResponse(
            compatibilityHash: summary.compatibilityHash,
            personAChart: nil, personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "旧版五行", dayMasterRelation: "旧版关系",
                zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
            ),
            syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
        ), .idle)

        vm.generateInterpretationAfterPurchase()
        // 门等待重算中(mock 300ms)→ 退出 detail(取消门任务)→ 重进同对
        try? await Task.sleep(nanoseconds: 80_000_000)
        vm.clearDetailKeepRoster()
        vm.openDetail(summary)

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "重进后自动链正常生成，实际:\(vm.state)")
        // 让旧购买门任务的收尾窗口(等被取消的重算落定)跑完再断言
        try? await Task.sleep(nanoseconds: 600_000_000)
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.count, 1,
            "旧购买门任务必须被取消:只自动链一次生成(修复前=双 LLM+双扣次)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🟠 第九轮 #4(在飞守卫):门等待期/购买时自动链已为本对起链(重进场景)
    /// → 门过后的生成让位,不取消在飞链再扣一次配额。快照已新鲜时门读 store
    /// 即短路,购买回调直达在飞守卫分支。
    func test购买回调_自动链在飞_让位不重复起链() async throws {
        let summary = try makeAutoGenFixture(tag: "gateF")
        let readsBefore = vm.remainingReads
        vm.openDetail(summary)
        // 等自动链进入生成中(mock interpret 400ms 在飞窗口)
        let fetching = await waitForInterpretState { state in
            if case .fetching = state { return true }
            return false
        }
        XCTAssertTrue(fetching, "前置:自动链已起生成(.fetching 在飞)，实际:\(vm.state)")

        vm.generateInterpretationAfterPurchase()

        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "在飞链落地即内容，实际:\(vm.state)")
        XCTAssertEqual(
            apiClient.recordedInterpretRequests.count, 1,
            "购买回调让位在飞链:不得取消再起(修复前=双请求)"
        )
        XCTAssertEqual(
            vm.remainingReads, readsBefore - 1,
            "全程只消耗自动链那一次配额(购买回调不得再扣)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🔴(2026-10-07 外评再修,bug3 会话并入):门失败态的**重试**不得绕过
    /// 引擎规则门——修复前 retryInterpretation 直连生成,离线打开的过期对在
    /// 网络恢复后重试会用旧标签生成正文并落双层缓存(正是这道门要防的)。
    /// 鉴别:离线时重试仍被拦(补发重算照旧失败,零 interpret);网络恢复后
    /// 重试复用死任务验旧 → 补发重算 → 门过 → 按重算后的新标签生成(镜像
    /// 购买回调过门用例)。
    func test重试_引擎规则门不被绕过_补发重算后按新标签生成() async throws {
        let summary = try makeStaleEngineRuleFixture(tag: "gateRetry")
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }

        vm.openDetail(summary)
        let failed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(failed, "前置:门未过显式失败(重试入口)，实际:\(vm.state)")

        // 仍离线时重试:门再拦(复用死任务验旧 + 补发重算照旧失败),不得生成。
        // 等 800ms 让重试链的重算落定(mock 300ms 窗口)——状态本就 .failed,
        // 轮询会瞬时返回,不等会在飞窗口误判/与下一步翻网络竞态。
        vm.retryInterpretation()
        try? await Task.sleep(nanoseconds: 800_000_000)
        if case .detail(_, _, let interpret) = vm.state {
            guard case .failed = interpret else {
                XCTFail("离线时重试必须仍被门拦下(维持 .failed)，实际:\(interpret)")
                return
            }
        } else {
            XCTFail("应保持 detail 态，实际:\(vm.state)")
            return
        }
        XCTAssertTrue(
            apiClient.recordedInterpretRequests.isEmpty,
            "重试不得绕过门直连生成(旧标签进 prompt = 正文按旧规则缓存 24h)，实际 interpret=\(apiClient.recordedInterpretRequests.count)"
        )

        // 网络恢复:重试补发重算 → 门过 → 按重算后的新标签生成
        apiClient.compatibilityResponder = nil
        let readsBefore = vm.remainingReads
        vm.retryInterpretation()
        let ok = await waitForInterpretState { state in
            if case .okFree = state { return true }
            return false
        }
        XCTAssertTrue(ok, "网络恢复后重试必须自愈过门生成，实际:\(vm.state)")
        XCTAssertEqual(apiClient.recordedInterpretRequests.count, 1, "恰好一次 interpret 请求")
        if let req = apiClient.recordedInterpretRequests.first {
            // D4 B1:标签由服务端从两盘出生信息重算(引擎确定性),客户端不再组装 prompt——
            // 这里锁「请求携带两盘出生信息 + 语境」,标签正确性由后端 test_context_assembler 锁定
            XCTAssertNotNil(req.birthB, "合盘请求须携带 B 盘出生信息")
            XCTAssertNotNil(req.compatContext, "合盘请求须携带语境")
            XCTAssertFalse(req.contentHash.isEmpty, "content_hash = 重算后的 compatibility_hash")
        }
        XCTAssertEqual(vm.remainingReads, readsBefore - 1, "重试生成消耗 1 次全局池配额(非豁免来源)")
        await drainDetailBackgroundTasks()
    }

    /// 🟠#4:非豁免生成只清**本对**豁免标记——X 对生成(含快照缺失提前
    /// return)不得把 Y 对待重试的豁免语义一并抹掉(修复前无条件置 nil,
    /// Y 的 .failed 重试退回扣次数)。
    func test非豁免生成_不清别对豁免标记() async throws {
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.overrideDefaultsKey)
        UserDefaults.standard.set("zh-hant", forKey: AppLanguage.launchSnapshotDefaultsKey)
        defer {
            UserDefaults.standard.removeObject(forKey: AppLanguage.overrideDefaultsKey)
            UserDefaults.standard.removeObject(forKey: AppLanguage.launchSnapshotDefaultsKey)
        }

        // Y 对:STALE 降级重生成失败 → .failed,豁免标记 = Y
        let y = try makeAutoGenFixture(tag: "markY")
        try interpretStore.upsert(
            contentHash: y.compatibilityHash,
            module: "compatibility_free",
            promptVersion: 1,
            targetDate: nil,
            language: "zh",
            provider: "anthropic",
            model: "mock-anthropic-model",
            interpretation: "第一章 基础相处模式\n\n简体原文。",
            generatedAt: .now
        )
        apiClient.translateResponder = { _ in
            throw APIError.backendError(code: "STALE_SOURCE", message: "原文 prompt_version 已过期", requestId: nil)
        }
        apiClient.interpretResponder = { _ in
            throw APIError.networkError(URLError(.timedOut))
        }
        vm.openDetail(y)
        let yFailed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(yFailed, "前置:Y 豁免链失败落 .failed，实际:\(vm.state)")
        XCTAssertEqual(vm.exemptAttemptCompatHash, y.compatibilityHash, "前置:豁免标记指向 Y")

        // X 对:非豁免自动生成在「B 快照缺失」守卫处提前 return——标记赋值
        // 发生在守卫之前,修复前会把 Y 的标记一并清掉。openDetail 只需 A 盘
        // 与合盘快照,B ChartSnapshot 缺失正是提前 return 的触发条件。
        let xA = try insertChart(hash: "mk_x_a", alias: "A", hourKnown: true)
        vm.archivedCharts = [xA]
        vm.selectedChartAIndex = 0
        let xKey = CompatibilitySnapshotStore.canonicalKey(
            aHash: "mk_x_a", bHash: "mk_x_b", context: "general"
        )
        _ = try insertCompatibilitySnapshot(
            response: CompatibilityResponse(
                compatibilityHash: xKey,
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "互补佳", dayMasterRelation: "同气",
                    zodiacMatch: "六合", branchHarmony: "无冲无刑"
                ),
                syncedFortune: [], calcRuleSnapshot: nil,
                ruleVersion: CompatibilitySnapshotStore.expectedEngineRuleVersion
            ),
            aHash: "mk_x_a", bHash: "mk_x_b", context: "general"
        )
        // personBHash 指向不存在的 ChartSnapshot → generateInterpretation 快照
        // 守卫提前失败(openDetail 本身不需要 B 快照)
        let xSummary = PairSummary(
            id: xKey,
            entry: .archived(snapshotHash: "mk_x_b"),
            personBHash: "mk_x_b_missing",
            displayName: "B",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补佳",
            dayMasterRelation: "同气",
            compatibilityHash: xKey,
            isInterpreted: false,
            status: .computed
        )
        apiClient.interpretResponder = nil
        vm.openDetail(xSummary)
        let xFailed = await waitForInterpretState { state in
            if case .failed = state { return true }
            return false
        }
        XCTAssertTrue(xFailed, "X 快照缺失提前失败应显式 .failed，实际:\(vm.state)")
        XCTAssertEqual(
            vm.exemptAttemptCompatHash, y.compatibilityHash,
            "X 的非豁免生成不得清 Y 的豁免标记(修复前无条件置 nil)"
        )
        await drainDetailBackgroundTasks()
    }

    /// 🟠#5a:重算失败**离线**回落旧快照——显示旧标签(openDetail 后台重算 +
    /// 下轮 compute 预查联网自愈),优于整对失败卡。
    func testCompute_重算失败_离线回落旧快照() async throws {
        let chartA = try insertChart(hash: "fb_a", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "fb_b", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "fb_b")
        let canonicalKey = CompatibilitySnapshotStore.canonicalKey(
            aHash: "fb_a", bHash: "fb_b", context: "general"
        )
        _ = try insertCompatibilitySnapshot(
            response: CompatibilityResponse(
                compatibilityHash: canonicalKey,
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "旧版五行", dayMasterRelation: "旧版关系",
                    zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
                ),
                syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
            ),
            aHash: "fb_a", bHash: "fb_b", context: "general"
        )
        apiClient.compatibilityResponder = { _ in
            throw APIError.networkError(URLError(.notConnectedToInternet))
        }

        vm.compute()
        let done = await waitForDetailState()
        XCTAssertTrue(done, "离线回落应直达 detail(旧标签渲染)，实际:\(vm.state)")
        XCTAssertEqual(vm.summaries.first?.compatibilityHash, canonicalKey, "离线回落旧规则快照")
        if case .detail(_, let r, _) = vm.state {
            XCTAssertEqual(r.qualitativeAssessment.fiveElements, "旧版五行", "回落渲染旧标签(联网后自愈)")
        }
        await drainDetailBackgroundTasks()
    }

    /// 🟠#5b:后端 5xx **不回落**——真错误显式失败卡,旧标签不得掩盖失败
    /// (修复前所有非取消错误都回落)。
    func testCompute_重算失败_后端5xx不回落显式失败() async throws {
        let chartA = try insertChart(hash: "fb5_a", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "fb5_b", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        vm.toggleArchived(hash: "fb5_b")
        let canonicalKey = CompatibilitySnapshotStore.canonicalKey(
            aHash: "fb5_a", bHash: "fb5_b", context: "general"
        )
        _ = try insertCompatibilitySnapshot(
            response: CompatibilityResponse(
                compatibilityHash: canonicalKey,
                personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "旧版五行", dayMasterRelation: "旧版关系",
                    zodiacMatch: "旧版生肖", branchHarmony: "旧版合冲"
                ),
                syncedFortune: [], calcRuleSnapshot: nil, ruleVersion: 1
            ),
            aHash: "fb5_a", bHash: "fb5_b", context: "general"
        )
        apiClient.compatibilityResponder = { _ in
            throw APIError.httpError(statusCode: 500, body: nil)
        }

        vm.compute()
        let listed = await waitForListState()
        XCTAssertTrue(listed, "5xx 必须走对级失败(list 兜底)，实际:\(vm.state)")
        guard case .failed? = vm.summaries.first?.status else {
            XCTFail("5xx 不得回落旧快照(修复前所有非取消错误都回落)，实际:\(String(describing: vm.summaries.first?.status))")
            return
        }
        await drainDetailBackgroundTasks()
    }

    func testBackToConfig_detail态_一步回配置态_保留summaries() {
        // 2026-09-07 单选直达:closeDetail 退役,detail「编辑名单」toolbar 直达
        // 配置态(clearDetailKeepRoster 兼任 list 兜底态返回)
        let summary = PairSummary(
            id: "compat_hash_3",
            entry: .archived(snapshotHash: "h_b"),
            personBHash: "h_b",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补",
            dayMasterRelation: "同气",
            compatibilityHash: "compat_hash_3",
            isInterpreted: false,
            status: .computed
        )
        vm.summaries = [summary]
        vm.state = .list

        vm.openDetail(summary)
        if case .detail = vm.state {
            // 期望进入 detail
        } else {
            XCTFail("应进入 detail 态")
        }

        vm.clearDetailKeepRoster()
        if case .configuring = vm.state {
            // 期望一步回配置态
        } else {
            XCTFail("clearDetailKeepRoster 应回 .configuring 态，实际:\(vm.state)")
        }
        XCTAssertEqual(vm.summaries.count, 1, "clearDetailKeepRoster 后 summaries 应保留")
    }

    // MARK: - S03 对级错误隔离

    func testRetryPair_非failed态_拒绝重试() {
        // computed 态调 retryPair 应跳过
        let summary = PairSummary(
            id: "compat_ok",
            entry: .archived(snapshotHash: "h_b"),
            personBHash: "h_b",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补",
            dayMasterRelation: "同气",
            compatibilityHash: "compat_ok",
            isInterpreted: false,
            status: .computed
        )
        vm.summaries = [summary]
        vm.state = .list

        vm.retryPair(summary: summary)
        XCTAssertTrue(vm.retryingIds.isEmpty, "computed 态不应进入重试")
    }

    func testRetryPair_非list态_拒绝重试() {
        let summary = PairSummary(
            id: "failed:h_b",
            entry: .archived(snapshotHash: "h_b"),
            personBHash: "",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "—",
            fiveElements: "",
            dayMasterRelation: "",
            compatibilityHash: "",
            isInterpreted: false,
            status: .failed(.generic(message: "test"))
        )
        vm.state = .configuring  // 非 list
        vm.retryPair(summary: summary)
        XCTAssertTrue(vm.retryingIds.isEmpty, "非 list 态不应进入重试")
    }

    /// C3(2026-11-06):retryPair Task 持有 + 域重置取消。修复前 fire-and-forget,
    /// 域重置后旧重试照常落定(观察不到取消);修复后句柄入 retryPairTasks,
    /// handleChartDomainReset 的 cancel 传导进在飞重试(CancellationError)。
    func testRetryPair_域重置取消在飞重试() async throws {
        // 可解码 A 盘(mock 排盘 + upsert 落档,hour_known=true)
        let request = BaziCalculateRequest(
            birthDatetime: "1990-06-15T10:00:00",
            timezone: "Asia/Shanghai",
            gender: "male",
            longitude: 116.4074,
            latitude: 39.9,
            placeName: "北京",
            geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        let aResponse = try await apiClient.calculateBazi(request: request)
        let upserted = try chartStore.upsert(response: aResponse, request: request)
        vm.archivedCharts = [ArchivedChart(
            snapshotHash: aResponse.contentHash,
            alias: "我",
            birthDate: upserted.snapshot.birthSolarTime,
            gender: "male",
            dayMaster: "甲",
            snapshot: upserted.snapshot
        )]

        // 观察盒:responder 进入标记 + 在飞窗口(Thread.sleep 阻塞 400ms,
        // 制造「重试在飞」窗口)+ 取消观察
        final class CancelProbe: @unchecked Sendable {
            private let lock = NSLock()
            private var _entered = false
            private var _finished = false
            var sawCancellation = false
            var entered: Bool { lock.lock(); defer { lock.unlock() }; return _entered }
            var finished: Bool { lock.lock(); defer { lock.unlock() }; return _finished }
            func markEntered() { lock.lock(); _entered = true; lock.unlock() }
            func markFinished(cancelled: Bool) {
                lock.lock(); sawCancellation = cancelled; _finished = true; lock.unlock()
            }
        }
        let probe = CancelProbe()
        apiClient.compatibilityResponder = { _ in
            probe.markEntered()
            Thread.sleep(forTimeInterval: 0.4)  // 在飞窗口
            let cancelled = Task.isCancelled
            probe.markFinished(cancelled: cancelled)
            if cancelled { throw CancellationError() }
            // 未被取消的路径(修复前形态):抛错走失败回写——由断言甄别
            throw UserFacingError.generic(message: "responder completed uncancelled")
        }

        let entry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1991-06-06T09:30:00", timezone: "Asia/Shanghai",
                gender: "female", longitude: 116.4074
            ),
            alias: nil, resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )
        let summary = PairSummary(
            id: "failed:temp",
            entry: entry,
            personBHash: "",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "—",
            fiveElements: "",
            dayMasterRelation: "",
            compatibilityHash: "",
            isInterpreted: false,
            status: .failed(.generic(message: "first failure"))
        )
        vm.summaries = [summary]
        vm.state = .list

        vm.retryPair(summary: summary)
        let entered = await Self.waitUntil(timeout: 5) { probe.entered }
        XCTAssertTrue(entered, "前置:重试请求已进入在飞窗口")

        // 域重置(Profile 重置命盘时刻):句柄已持有 → cancel 传导
        vm.handleChartDomainReset()

        let finished = await Self.waitUntil(timeout: 5) { probe.finished }
        XCTAssertTrue(finished)
        XCTAssertTrue(
            probe.sawCancellation,
            "修复:retryPair Task 被持有，域重置 cancel 必须传导进在飞重试(修复前 fire-and-forget 观察不到取消)"
        )
        XCTAssertTrue(vm.retryingIds.isEmpty, "defer 清理重试标记")
        XCTAssertTrue(vm.summaries.isEmpty, "域已清空，无孤儿 summary 回写")
    }

    func testMakeFailedSummary_可以通过构造验证字段() {
        // 间接测:retryPair 在非 list 态会失败,但 makeFailedSummary 字段对失败卡片展示是关键
        // 这里直接构造一个 failed summary 验证字段语义
        let entry: RosterEntry = .archived(snapshotHash: "h_b")
        let summary = PairSummary(
            id: "failed:h_b",
            entry: entry,
            personBHash: "",
            displayName: "对方",
            birthDate: nil,
            dayMaster: "—",
            fiveElements: "",
            dayMasterRelation: "",
            compatibilityHash: "",
            isInterpreted: false,
            status: .failed(.networkUnavailable)
        )
        XCTAssertEqual(summary.id, "failed:h_b")
        XCTAssertTrue(summary.isComputed == false)
        if case .failed(let err) = summary.status {
            XCTAssertEqual(err, .networkUnavailable)
        } else {
            XCTFail("status 应为 .failed")
        }
    }

    func testGenerateInterpretation_非detail态_不静默吞() {
        // 状态机错乱调用 → 不静默吞,显式日志(此测试断言不崩)
        vm.state = .configuring
        vm.generateInterpretation()
        // state 不变(避免误进 fetching)
        if case .configuring = vm.state {
            // 期望
        } else {
            XCTFail("非 detail 态调用 generateInterpretation 不应改变 state")
        }
    }

    // MARK: - 辅助

    /// 构造最小 ArchivedChart(只含 hash + alias,够 toggleArchived 用)。
    /// snapshot 字段为 force-unwrap,因 roster 管理测试不触 decode。
    private static func makeChart(hash: String, alias: String) -> ArchivedChart {
        // 用占位 ChartSnapshot(snapshot 不被 roster 管理路径解)
        let placeholder = ChartSnapshot(
            contentHash: hash,
            birthSolarTime: Date(timeIntervalSince1970: 638_000_000),
            gender: "male",
            cityLongitude: 116.41,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data()
        )
        return ArchivedChart(
            snapshotHash: hash,
            alias: alias,
            birthDate: placeholder.birthSolarTime,
            gender: "male",
            dayMaster: "甲",
            snapshot: placeholder
        )
    }

    /// 插入一个 CompatibilitySnapshot(S02 detail 测试用)。
    @discardableResult
    private func insertCompatibilitySnapshot(
        response: CompatibilityResponse,
        aHash: String,
        bHash: String,
        context: String
    ) throws -> CompatibilitySnapshot {
        let result = try compatibilityStore.upsertQualitative(
            response: response,
            personAHash: aHash,
            personBHash: bHash,
            context: context
        )
        return result.snapshot
    }

    // MARK: - S07 时辰未知对级拦截(任一方无时辰 → 整对拦,免费亦拦)

    /// 构造指定时辰状态的命盘并落档,返回可直接喂 VM 的 ArchivedChart。
    /// hourKnown=false 时柱缺失(时辰未知);dayPresent=false 再叠加日柱歧义。
    @discardableResult
    private func insertChart(
        hash: String,
        alias: String,
        hourKnown: Bool,
        dayPresent: Bool = true
    ) throws -> ArchivedChart {
        let pillar = PillarDTO(
            ganZhi: "甲子", gan: "甲", zhi: "子",
            ganElement: "wood", zhiElement: "water",
            hideGan: ["癸"], shishenGan: "比肩", shishenZhi: ["正印"],
            nayin: "海中金", dishi: "沐浴", xunkong: "戌亥"
        )
        let ganzhi = GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金")
        let request = BaziCalculateRequest(
            birthDatetime: "1990-03-15T12:00:00",
            timezone: "Asia/Shanghai",
            gender: "male",
            longitude: 116.4074,
            latitude: 39.9042,
            placeName: "北京",
            geonameId: 1816670,
            ziHourRule: "zi_next_day",
            hourKnown: hourKnown
        )
        let response = BaziResponse(
            contentHash: hash,
            trueSolarTime: nil,
            trueSolarOffsetMinutes: 0,
            utcOffsetSeconds: 28800,
            pillars: PillarsDTO(
                year: pillar, month: pillar,
                day: dayPresent ? pillar : nil,
                hour: hourKnown ? pillar : nil
            ),
            mingGong: ganzhi, shenGong: ganzhi, taiYuan: ganzhi,
            elementBalance: ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3),
            favorableElements: ["木", "水"], unfavorableElements: ["土"],
            dayMasterStrength: dayPresent ? "balanced" : "unknown_hour",
            tiaoshouApplied: false,
            xijiMethod: "扶抑+调候", patternHint: nil,
            shensha: [], luckPillars: [],
            currentLuckPillar: nil, currentYearPillar: nil,
            currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: CalcRuleSnapshotDTO(
                library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
                trueSolarLongitude: 116.4, trueSolarOffsetMinutes: 0,
                schemaVersion: 1, birthTimezone: "Asia/Shanghai",
                hourKnown: hourKnown,
                pillarAmbiguity: dayPresent ? nil : PillarAmbiguityDTO(day: true)
            ),
            boundaryWarning: nil,
            yearBranchZodiac: "Rat",
            yearBranchFriends: ["Ox"], yearBranchClash: "Horse"
        )
        let result = try chartStore.upsert(response: response, request: request)
        return ArchivedChart(
            snapshotHash: hash,
            alias: alias,
            birthDate: result.snapshot.birthSolarTime,
            gender: "male",
            dayMaster: dayPresent ? "甲" : "—",
            snapshot: result.snapshot
        )
    }

    /// 轮询等待 compute() 的 Task 落到 .list(compute 是 async Task,断言需等待)。
    private func waitForListState(timeout: TimeInterval = 8) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if vm.state == .list { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        return vm.state == .list
    }

    /// teardown 竞态防护(2026-09-07 单选直达引入:compute/恢复路径也开始 openDetail):
    /// openDetail 的 cacheReadTask 在后台查 24h 缓存,测试结束释放 ModelContainer 时
    /// 它可能仍在途 → SwiftData EXC_BREAKPOINT(生产无此问题,容器随 App 长寿)。
    /// 断言后取消全部 VM 任务 + 让步执行器等在途查询退出。
    private func drainDetailBackgroundTasks() async {
        vm.clearDetailKeepRoster()
        try? await Task.sleep(nanoseconds: 500_000_000)
    }

    /// 轮询等待 compute() 的 Task 落到 .detail(2026-09-07 单选直达)。
    private func waitForDetailState(timeout: TimeInterval = 8) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if case .detail = vm.state { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        if case .detail = vm.state { return true }
        return false
    }

    func testCompute_A盘无时辰_全部对拦截态_零合盘快照() async throws {
        let chartA = try insertChart(hash: "s07_a_unknown", alias: "A", hourKnown: false)
        let chartB = try insertChart(hash: "s07_b_known", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        vm.roster = [.archived(snapshotHash: "s07_b_known")]
        vm.selectedEntryIds = Set(vm.roster.map(\.id))  // 直塞名单模拟已勾选

        vm.compute()
        let reached = await waitForListState()
        XCTAssertTrue(reached, "compute 应正常进入 .list，实际:\(vm.state)")

        let summary = try XCTUnwrap(vm.summaries.first)
        XCTAssertTrue(summary.isHourUnknownBlocked, "A 盘无时辰 → 该对整对拦截(免费亦拦)，实际:\(summary.status)")
        XCTAssertEqual(summary.personBHash, "s07_b_known", "拦截对保留存档对方 hash(roster 持久化需要)")

        // 零 API 调用证明:没有产生任何 CompatibilitySnapshot(阶段 1 从未发起)
        let snapshots = try compatibilityStore.list(personAHash: "s07_a_unknown", context: "general")
        XCTAssertTrue(snapshots.isEmpty, "拦截对不得发起确定性合盘(后端契约必 422)")

        // 拦截对的存档 hash 保留在持久化名单(该人仍在名单,补时辰后重算;
        // R2 起持久化 = 全量 V2,拦截对照常落盘)
        let persisted = CompatibilityRosterPersistence.loadV2()
        XCTAssertEqual(persisted?.entries, [.archived(snapshotHash: "s07_b_known")])
    }

    func testCompute_B盘无时辰_仅该对拦截_其余照算() async throws {
        let chartA = try insertChart(hash: "s07_a2_known", alias: "A", hourKnown: true)
        let chartBUnknown = try insertChart(hash: "s07_b2_unknown", alias: "B无时辰", hourKnown: false)
        vm.archivedCharts = [chartA, chartBUnknown]
        vm.selectedChartAIndex = 0
        vm.roster = [
            .archived(snapshotHash: "s07_b2_unknown"),
            .temp(
                input: PersonBInput(
                    birthDatetime: "1992-08-08T10:00:00",
                    timezone: "Asia/Shanghai",
                    gender: "female",
                    longitude: 116.4074
                ),
                alias: "临时人",
                resolvedHash: nil,
                place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
            ),
        ]
        vm.selectedEntryIds = Set(vm.roster.map(\.id))  // 直塞名单模拟已勾选

        vm.compute()
        let reached = await waitForListState()
        XCTAssertTrue(reached, "compute 应正常进入 .list，实际:\(vm.state)")
        XCTAssertEqual(vm.summaries.count, 2)

        let blocked = vm.summaries.first { $0.displayName == "B无时辰" }
        XCTAssertTrue(blocked?.isHourUnknownBlocked == true, "存档 B 无时辰 → 该对拦截(对级隔离)")

        let tempPair = vm.summaries.first { $0.displayName == "临时人" }
        XCTAssertTrue(tempPair?.isComputed == true, "双方有时辰的临时对照常计算(回归)")

        // 只有临时对产生快照;拦截对零阶段 1 调用
        let snapshots = try compatibilityStore.list(personAHash: "s07_a2_known", context: "general")
        XCTAssertEqual(snapshots.count, 1, "仅临时对落快照")
    }

    func testCompute_双方有时辰_回归照算() async throws {
        let chartA = try insertChart(hash: "s07_a3_known", alias: "A", hourKnown: true)
        let chartB = try insertChart(hash: "s07_b3_known", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0
        vm.roster = [.archived(snapshotHash: "s07_b3_known")]
        vm.selectedEntryIds = Set(vm.roster.map(\.id))  // 直塞名单模拟已勾选

        vm.compute()
        let reached = await waitForDetailState()
        XCTAssertTrue(reached, "单选算成应直达 .detail，实际:\(vm.state)")

        let summary = try XCTUnwrap(vm.summaries.first)
        XCTAssertTrue(summary.isComputed, "双方有时辰 → 行为与现状完全一致，实际:\(summary.status)")
        await drainDetailBackgroundTasks()
    }

    func testGenerateInterpretation_任一方无时辰_阶段2拦截_不消耗次数() async throws {
        // A 无时辰 + B 有时辰的 detail 态(正常路径拦截对进不了 detail,此处直构状态机)
        let chartA = try insertChart(hash: "s07_a4_unknown", alias: "A", hourKnown: false)
        let chartB = try insertChart(hash: "s07_b4_known", alias: "B", hourKnown: true)
        vm.archivedCharts = [chartA, chartB]
        vm.selectedChartAIndex = 0

        let summary = PairSummary(
            id: "s07_compat_hash",
            entry: .archived(snapshotHash: "s07_b4_known"),
            personBHash: "s07_b4_known",
            displayName: "B",
            birthDate: nil,
            dayMaster: "甲",
            fiveElements: "互补",
            dayMasterRelation: "同气",
            compatibilityHash: "s07_compat_hash",
            isInterpreted: false,
            status: .computed
        )
        let response = CompatibilityResponse(
            compatibilityHash: "s07_compat_hash",
            personAChart: nil,
            personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "互补", dayMasterRelation: "同气",
                zodiacMatch: "六合", branchHarmony: "无冲无刑"
            ),
            syncedFortune: [],
            calcRuleSnapshot: nil
        )
        vm.state = .detail(summary, response, .idle)

        let readsBefore = vm.remainingReads
        vm.generateInterpretation()

        // 阶段 2 拦截:interpretState 显式 .failed(免费亦拦,不静默吞)
        let deadline = Date().addingTimeInterval(5)
        var blocked = false
        while Date() < deadline {
            if case .detail(_, _, .failed) = vm.state { blocked = true; break }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        XCTAssertTrue(blocked, "任一方无时辰 → 阶段 2(AI 解读)拦截态，实际:\(vm.state)")
        if case .detail(_, _, .failed(let message)) = vm.state {
            // 文案走 L10n(zh「时辰」/ en「hour」),断言按 locale 双语兼容
            XCTAssertTrue(
                message.contains("时辰") || message.lowercased().contains("hour"),
                "拦截文案须指向补时辰，实际:\(message)"
            )
        }
        XCTAssertEqual(vm.remainingReads, readsBefore, "拦截发生在次数检查之前，不得消耗每日配额")
    }

    // MARK: - S11 roster 不可合盘标记(判据 = 本地 payload,零网络;与 S07 拦截同源)

    func testToggleArchived_他人无时辰_拒绝入名单() throws {
        // S11 发起前最早层拦截:无时辰他人不可勾入名单(点击轻提示在 View 层)
        let chartA = try insertChart(hash: "s11_a_known", alias: "A", hourKnown: true)
        let chartBUnknown = try insertChart(hash: "s11_b_unknown", alias: "B无时辰", hourKnown: false)
        vm.archivedCharts = [chartA, chartBUnknown]
        vm.selectedChartAIndex = 0

        vm.toggleArchived(hash: "s11_b_unknown")
        XCTAssertTrue(vm.roster.isEmpty, "他人无时辰 → 不可入名单(VM 守卫兜住所有调用路径)")
    }

    func testToggleArchived_他人无时辰_已在名单_移除照常() throws {
        // 跨启动恢复的拦截对:hash 保留在名单(S07 语义),移除语义必须照常
        let chartA = try insertChart(hash: "s11_a2_known", alias: "A", hourKnown: true)
        let chartBUnknown = try insertChart(hash: "s11_b2_unknown", alias: "B无时辰", hourKnown: false)
        vm.archivedCharts = [chartA, chartBUnknown]
        vm.selectedChartAIndex = 0
        vm.roster = [.archived(snapshotHash: "s11_b2_unknown")]

        vm.toggleArchived(hash: "s11_b2_unknown")
        XCTAssertTrue(vm.roster.isEmpty, "已在名单的无时辰对方，移除照常(toggle 前半段不受 S11 守卫影响)")
    }

    func testIsPairHourUnknownBlocked_分支覆盖_对方无时辰_双方有时辰_临时人() throws {
        let chartA = try insertChart(hash: "s11_a3_known", alias: "A", hourKnown: true)
        let chartBKnown = try insertChart(hash: "s11_b3_known", alias: "B有时辰", hourKnown: true)
        let chartBUnknown = try insertChart(hash: "s11_b3_unknown", alias: "C无时辰", hourKnown: false)
        vm.archivedCharts = [chartA, chartBKnown, chartBUnknown]
        vm.selectedChartAIndex = 0

        let tempEntry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1992-08-08T10:00:00",
                timezone: "Asia/Shanghai",
                gender: "female",
                longitude: 116.4074
            ),
            alias: nil,
            resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )

        XCTAssertFalse(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "s11_b3_known")),
                       "双方有时辰 → 不标记(行为与现状完全一致)")
        XCTAssertTrue(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "s11_b3_unknown")),
                      "他人无时辰 → 该对标记")
        XCTAssertFalse(vm.isPairHourUnknownBlocked(entry: tempEntry),
                       "临时人 PersonBInput 恒带完整钟面，无时辰语义不存在 → 不标记")
    }

    func testIsSelfHourUnknown_自己无时辰_全部对不可用_切换A盘翻转() throws {
        let chartAUnknown = try insertChart(hash: "s11_a4_unknown", alias: "A无时辰", hourKnown: false)
        let chartBKnown = try insertChart(hash: "s11_b4_known", alias: "B有时辰", hourKnown: true)
        let chartAKnown = try insertChart(hash: "s11_a4b_known", alias: "A2有时辰", hourKnown: true)
        vm.archivedCharts = [chartAUnknown, chartBKnown, chartAKnown]
        vm.selectedChartAIndex = 0

        XCTAssertTrue(vm.isSelfHourUnknown, "自己无时辰 → 名单整体标记数据源(解释行 + CTA 不可发起)")
        XCTAssertTrue(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "s11_b4_known")),
                      "自己无时辰 → 对方有时辰的该对也不可用")
        let tempEntry: RosterEntry = .temp(
            input: PersonBInput(
                birthDatetime: "1993-01-01T09:00:00",
                timezone: "Asia/Shanghai",
                gender: "male",
                longitude: 116.4074
            ),
            alias: nil,
            resolvedHash: nil,
            place: .custom(longitude: 116.4074, timezone: "Asia/Shanghai")
        )
        XCTAssertTrue(vm.isPairHourUnknownBlocked(entry: tempEntry), "自己无时辰 → 全部对不可用(含临时人)")

        // 切到有时辰的 A 盘 → 整体标记消失(判据随选中盘翻转)
        vm.selectedChartAIndex = 2
        XCTAssertFalse(vm.isSelfHourUnknown)
        XCTAssertFalse(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "s11_b4_known")))
        XCTAssertFalse(vm.isPairHourUnknownBlocked(entry: tempEntry))
    }

    func testS11_补时辰翻转_标记消失_可发起() throws {
        // S10 他人盘补时辰 → payload 替换 → 标记翻转(此处以同 hash 重 upsert 模拟;
        // 实际 S10 是新 hash 新盘,判据同为「现读 payload」,翻转行为一致)
        let chartA = try insertChart(hash: "s11_a5_known", alias: "A", hourKnown: true)
        let chartBUnknown = try insertChart(hash: "s11_b5_unknown", alias: "B", hourKnown: false)
        vm.archivedCharts = [chartA, chartBUnknown]
        vm.selectedChartAIndex = 0

        XCTAssertTrue(vm.isArchivedHourUnknown(hash: "s11_b5_unknown"), "补时辰前:该对标记")
        vm.toggleArchived(hash: "s11_b5_unknown")
        XCTAssertTrue(vm.roster.isEmpty, "补时辰前:不可入名单")

        // 模拟补时辰:同 hash 重新 upsert 带时辰 payload(upsert 按 contentHash 原地更新)
        _ = try insertChart(hash: "s11_b5_unknown", alias: "B", hourKnown: true)

        XCTAssertFalse(vm.isArchivedHourUnknown(hash: "s11_b5_unknown"), "补时辰后:标记消失")
        XCTAssertFalse(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "s11_b5_unknown")),
                       "补时辰后:该对可发起")
        vm.toggleArchived(hash: "s11_b5_unknown")
        XCTAssertEqual(vm.roster.count, 1, "补时辰后:可入名单(按新盘走)")
    }

    func testIsPairHourUnknownBlocked_跨启动恢复entry_不在archivedCharts_走chartStore判据() throws {
        // S06 恢复路径:临时人持久化为 .archived hash,无 link 不进 archivedCharts
        let chartA = try insertChart(hash: "s11_a6_known", alias: "A", hourKnown: true)
        _ = try insertChart(hash: "s11_b6_unknown", alias: "恢复的无时辰盘", hourKnown: false)
        vm.archivedCharts = [chartA]
        vm.selectedChartAIndex = 0

        XCTAssertTrue(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "s11_b6_unknown")),
                      "不在 archivedCharts 的 hash → 走 chartStore payload 判据")
        XCTAssertFalse(vm.isPairHourUnknownBlocked(entry: .archived(snapshotHash: "ghost_hash_s11")),
                       "快照缺失 → 放行不误标(真正错误由 computePair 对级隔离呈现)")
    }

    func testArchivedHourGate_payload解码失败_放行不误标() throws {
        // 直接插一个 payload 为垃圾字节的 ChartSnapshot(不经 upsert)
        let bad = ChartSnapshot(
            contentHash: "s11_bad_payload",
            birthSolarTime: Date(timeIntervalSince1970: 638_000_000),
            gender: "male",
            cityLongitude: 116.41,
            ziHourRule: "zi_next_day",
            calcRuleSnapshot: Data(),
            payload: Data("not-json".utf8)
        )
        container.mainContext.insert(bad)
        try container.mainContext.save()

        let chartA = try insertChart(hash: "s11_a7_known", alias: "A", hourKnown: true)
        vm.archivedCharts = [chartA]
        vm.selectedChartAIndex = 0

        // decode 失败显式记日志后按 .hourKnown 放行(对齐 S07 currentDetailHourUnknownGate
        // 先例:标记层不用拦截态掩盖解码故障,发起路径会再 decode 并对级传播错误)
        XCTAssertFalse(vm.isArchivedHourUnknown(hash: "s11_bad_payload"),
                       "decode 失败 → 放行(日志显式记录，不静默吞)")
    }

    // MARK: - S11 发起前拦截 = 唯一防线(2026-09-01 review:S01 已放开 ChartPayload Literal,
    // 后端不再是 422 兜底,VM 层拦截必须真正拦住)

    /// 用记录型客户端装配第二个 VM(绕过 UI 直调发起的零请求断言用)。
    private func makeRecordingVM(api: APIClient) -> CompatibilityViewModel {
        let context = container.mainContext
        let interpretStore = InterpretationCacheStore(context: context)
        let reader = CachedInterpretationReader(
            identityResolver: AIIdentityResolver(apiClient: api),
            cacheStore: interpretStore
        )
        let recordingOrchestrator = CompatibilityOrchestrator(
            apiClient: api,
            compatibilityStore: compatibilityStore,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: DailyReadCounter.makeIsolatedForTesting(),
            interpretationReader: reader
        )
        return CompatibilityViewModel(
            orchestrator: recordingOrchestrator,
            chartStore: chartStore,
            compatibilityStore: compatibilityStore,
            entitlementStore: entitlementStore,
            modelContext: context
        )
    }

    /// 轮询等待指定 VM 的 compute() Task 落到 .list(param 版,绕过 UI 用例的第二个 VM 用)。
    private func waitForListState(
        of target: CompatibilityViewModel, timeout: TimeInterval = 8
    ) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if target.state == .list { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        return target.state == .list
    }

    func testS11_绕过UI直调compute_无时辰对_VM层先拦_零网络请求_错误不外溢() async throws {
        // 录制双打模拟 S01 已放开 Literal 的后端:拦截失效时请求会被放行并记录,
        // 计数 > 0 即防线失守(不再有 422 兜底,2026-09-01 review 更正)
        let recording = S11RecordingAPIClient()
        let rvm = makeRecordingVM(api: recording)

        let chartA = try insertChart(hash: "s11_v_a_known", alias: "A", hourKnown: true)
        let bUnknown = try insertChart(hash: "s11_v_b_unknown", alias: "B无时辰", hourKnown: false)
        let bAmbiguous = try insertChart(hash: "s11_v_b_ambiguous", alias: "C日柱歧义", hourKnown: false, dayPresent: false)
        rvm.archivedCharts = [chartA, bUnknown, bAmbiguous]
        rvm.selectedChartAIndex = 0
        // 绕过 UI:toggleArchived 的 S11 守卫被跳过,名单直塞后发起
        rvm.roster = [
            .archived(snapshotHash: "s11_v_b_unknown"),
            .archived(snapshotHash: "s11_v_b_ambiguous"),
        ]
        rvm.selectedEntryIds = Set(rvm.roster.map(\.id))  // 直塞名单模拟已勾选

        rvm.compute()
        let reached = await waitForListState(of: rvm)
        XCTAssertTrue(reached, "拦截对不炸整体:compute 照常落 .list，实际:\(rvm.state)")

        XCTAssertEqual(rvm.summaries.count, 2)
        for summary in rvm.summaries {
            XCTAssertTrue(summary.isHourUnknownBlocked,
                          "VM 层先拦:无时辰对产拦截卡(免费亦拦)，实际:\(summary.status)")
        }
        // 错误不外溢:无对级 .failed、无整体 .failed 态
        XCTAssertFalse(rvm.summaries.contains { summary in
            if case .failed = summary.status { return true }
            return false
        }, "拦截是设计态不是错误，不得以 .failed 外溢")
        if case .failed = rvm.state {
            XCTFail("整体状态不得因拦截对进入 .failed，实际:\(rvm.state)")
        }

        let compatCalls = await recording.compatibilityCallCount()
        let interpretCalls = await recording.interpretCallCount()
        XCTAssertEqual(compatCalls, 0, "发起前拦截 = 唯一防线:零 compatibility 请求(不依赖后端 422)")
        XCTAssertEqual(interpretCalls, 0, "拦截对连 interpret 也不发起")
        XCTAssertTrue(
            try compatibilityStore.list(personAHash: "s11_v_a_known", context: "general").isEmpty,
            "零网络请求佐证:无任何 CompatibilitySnapshot 落库"
        )
    }

    func testS11_绕过UI直调generateInterpretation_无时辰对_零interpret请求() async throws {
        let recording = S11RecordingAPIClient()
        let rvm = makeRecordingVM(api: recording)

        let chartA = try insertChart(hash: "s11_v2_a_known", alias: "A", hourKnown: true)
        let chartBUnknown = try insertChart(hash: "s11_v2_b_unknown", alias: "B无时辰", hourKnown: false)
        rvm.archivedCharts = [chartA, chartBUnknown]
        rvm.selectedChartAIndex = 0

        // 直构 detail 态:拦截对正常进不了 detail(computePair 已拦)——
        // 这正是「绕过 UI」的模拟(购买回调 / 状态机错乱同款路径)
        let summary = PairSummary(
            id: "s11_v2_compat",
            entry: .archived(snapshotHash: "s11_v2_b_unknown"),
            personBHash: "s11_v2_b_unknown",
            displayName: "B无时辰",
            birthDate: nil,
            dayMaster: "—",
            fiveElements: "",
            dayMasterRelation: "",
            compatibilityHash: "s11_v2_compat",
            isInterpreted: false,
            status: .computed
        )
        let response = CompatibilityResponse(
            compatibilityHash: "s11_v2_compat",
            personAChart: nil,
            personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "互补", dayMasterRelation: "同气",
                zodiacMatch: "六合", branchHarmony: "无冲无刑"
            ),
            syncedFortune: [],
            calcRuleSnapshot: nil
        )
        rvm.state = .detail(summary, response, .idle)

        rvm.generateInterpretation()

        // 阶段 2 拦截:interpretState 显式 .failed(不静默吞,也不外溢为 crash/整体态)
        let deadline = Date().addingTimeInterval(5)
        var blocked = false
        while Date() < deadline {
            if case .detail(_, _, .failed) = rvm.state { blocked = true; break }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        XCTAssertTrue(blocked, "无时辰对直调 generateInterpretation → 阶段 2 拦截态，实际:\(rvm.state)")

        let interpretCalls = await recording.interpretCallCount()
        let compatCalls = await recording.compatibilityCallCount()
        XCTAssertEqual(interpretCalls, 0, "发起前拦截 = 唯一防线:零 interpret 请求")
        XCTAssertEqual(compatCalls, 0)
    }
}

// MARK: - S11 记录型 API 双打(发起前拦截 = 唯一防线断言)

private enum S11TestError: Error {
    case unexpectedCall
}

/// compatibility / interpret 记录并返回合法夹具——模拟 S01 已放开 Literal 的
/// 后端(VM 拦截失效时请求会被放行并记录,计数 > 0 即防线失守);其余端点
/// 被调即抛错(负向哨兵,对齐 RecordingDailyAPIClient 手法)。
private actor S11RecordingAPIClient: APIClient {
    private var compatibilityRequests: [CompatibilityRequest] = []
    private var interpretRequests: [InterpretRequest] = []

    func compatibilityCallCount() -> Int { compatibilityRequests.count }
    func interpretCallCount() -> Int { interpretRequests.count }

    func health() async throws -> HealthResponse {
        HealthResponse(
            status: "ok",
            lunarPythonVersion: "1.4.8",
            model: "s11-recording-test",
            aiProvider: "anthropic",
            aiModel: "claude-test"
        )
    }

    func compatibility(request: CompatibilityRequest) async throws -> CompatibilityResponse {
        compatibilityRequests.append(request)
        return CompatibilityResponse(
            compatibilityHash: "s11_leaked_pair",
            personAChart: nil,
            personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: "互补", dayMasterRelation: "同气",
                zodiacMatch: "六合", branchHarmony: "无冲无刑"
            ),
            syncedFortune: [],
            calcRuleSnapshot: nil
        )
    }

    func interpret(request: InterpretRequest) async throws -> InterpretResponse {
        interpretRequests.append(request)
        return InterpretResponse(
            interpretation: "拦截失效哨兵:此解读不应出现",
            promptVersion: 1,
            cached: false,
            generatedAt: .now,
            provider: "anthropic",
            model: "claude-test",
            language: AppLanguage.currentWire
        )
    }

    func calculateBazi(request: BaziCalculateRequest) async throws -> BaziResponse {
        throw S11TestError.unexpectedCall
    }
    func dailyFortune(request: DailyFortuneRequest) async throws -> DailyFortuneResponse {
        throw S11TestError.unexpectedCall
    }
            func redeem(request: EntitlementRedeemRequest) async throws -> EntitlementRedeemResponse {
        throw S11TestError.unexpectedCall
    }
    func entitlementList() async throws -> EntitlementListResponse {
        throw S11TestError.unexpectedCall
    }
    func signIn(request: SignInRequest) async throws -> SignInResponse {
        throw S11TestError.unexpectedCall
    }
    func syncPull() async throws -> SyncPullResponse {
        throw S11TestError.unexpectedCall
    }
    func syncPush(request: SyncPushRequest) async throws -> SyncPushResponse {
        throw S11TestError.unexpectedCall
    }
}
