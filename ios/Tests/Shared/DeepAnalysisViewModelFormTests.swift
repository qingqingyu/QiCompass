import SwiftData
import SwiftUI
import XCTest
@testable import QiCompass

/// S03 深度解析表单 VM 测试:必选城市校验 + 请求构造(裸钟面 / timezone / 经纬度)。
/// S04 追加:时辰未知入口状态机(D1)+ 二值半夜三态(D3)+ hour_known 契约字段
/// + payload 存档(decodeIfPresent 老盘兼容)。
///
/// 对应 S03/S05 验收:
/// - 未选出生地提交 → 「请选择出生城市」;无任何默认城市
/// - 选中城市后 `birthDatetime` 为出生城市裸钟面(WYSIWYG),timezone/经纬度来自城市记录
/// - S05 自定义地点:timezone 显式必选(城市/自定义地点两分支)
@MainActor
final class DeepAnalysisViewModelFormTests: XCTestCase {

    private var container: ModelContainer!
    private var vm: DeepAnalysisViewModel!
    private var apiClient: MockAPIClient!
    private var chartStore: ChartSnapshotStore!
    /// 补时辰链路测试用(2026-09-23 AddHourViewModel 同款锚点洞回归)。
    private var linkStore: UserSnapshotLinkStore!
    private var orchestrator: DeepAnalysisOrchestrator!

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
        let context = container.mainContext
        apiClient = MockAPIClient()
        chartStore = ChartSnapshotStore(context: context)
        linkStore = UserSnapshotLinkStore(context: context)
        let interpretStore = InterpretationCacheStore(context: context)
        let identityResolver = AIIdentityResolver(apiClient: apiClient)
        let counter = DailyReadCounter.makeIsolatedForTesting()
        let reader = CachedInterpretationReader(
            identityResolver: identityResolver,
            cacheStore: interpretStore
        )
        orchestrator = DeepAnalysisOrchestrator(
            apiClient: apiClient,
            chartStore: chartStore,
            interpretStore: interpretStore,
            counter: counter,
            interpretationReader: reader,
            userLinkStore: linkStore
        )
        let entitlementStore = EntitlementStore(modelContext: context)
        vm = DeepAnalysisViewModel(
            orchestrator: orchestrator,
            entitlementStore: entitlementStore
        )
        // 2026-09-19 性别去默认值:产品默认 nil(未选必选);本套件聚焦表单/排盘链路,
        // 脚手架统一给「已选男」,性别校验专项断言见 testValidateRequiresGenderWhenUnselected
        vm.gender = "male"
        // 2026-09-23 时刻去默认值:锚点只是表盘位置非值,未选被 validateForm 拦;
        // 脚手架统一「已选时刻(巳时中点 10:00)」,时刻未选拦截专项见
        // testUntouchedTimeBlockedAndNoRequest(显式回 false 验证「不替用户做决定」)
        vm.setShichenHour(10)
    }

    override func tearDown() async throws {
        // 自动起链改造(2026-09-08):calculate 成功会留 v1 链后台在飞(testGenerate
        // 幂等用例在链中途返回)。不等收尾就撤 container,后台 interpretStore.upsert
        // 会 flaky crash——对齐 452d8dc「自动解读收尾等待」修法。
        // (teardown 用 async 变体:XCTest 的 tearDownWithError 无 async 版本)
        if let vm {
            _ = await waitUntil(timeout: 10) { !vm.isChainRunning && !vm.isHydrating }
        }
        vm = nil
        chartStore = nil
        linkStore = nil
        orchestrator = nil
        apiClient = nil
        container = nil
        try await super.tearDown()
    }

    // MARK: - 测试夹具

    /// 洛杉矶(GeoNames 5368361 字段的测试替身;id 用真实值便于追溯)
    private static let losAngeles = CityRecord(
        geonameId: 5368361,
        name: "Los Angeles",
        nameZh: "洛杉矶",
        countryCode: "US",
        admin1Name: "加利福尼亚",
        countryNameZh: "美国",
        latitude: 34.0522,
        longitude: -118.2437,
        timezone: "America/Los_Angeles",
        population: 3_898_747,
        isCN: false
    )

    /// 北京(GeoNames 1816670)
    private static let beijing = CityRecord(
        geonameId: 1816670,
        name: "Beijing",
        nameZh: "北京",
        countryCode: "CN",
        admin1Name: nil,
        countryNameZh: "中国",
        latitude: 39.9042,
        longitude: 116.4074,
        timezone: "Asia/Shanghai",
        population: 11_716_620,
        isCN: true
    )

    /// 与 VM 提取逻辑独立的钟面期望值计算(Calendar components,不走 DateFormatter)。
    private static func expectedWall(_ date: Date, timeZone: TimeZone) -> String {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let c = calendar.dateComponents([.year, .month, .day, .hour, .minute, .second], from: date)
        return String(
            format: "%04d-%02d-%02dT%02d:%02d:%02d",
            c.year!, c.month!, c.day!, c.hour!, c.minute!, c.second!
        )
    }

    // MARK: - 必选校验(砍「北京」默认)

    func testValidateNoPlaceRequiresCity() {
        vm.selectedPlace = nil
        let errors = vm.validateForm()
        XCTAssertTrue(errors.contains("请选择出生城市"), "未选出生地 → 必须拦截: \(errors)")
        XCTAssertTrue(vm.selectedPlace == nil, "无任何默认城市(初始态必须 nil)")
    }

    func testValidatePlaceSelectedPasses() {
        vm.selectedPlace = .city(Self.losAngeles)
        vm.birthDate = Date(timeIntervalSince1970: 580_262_400) // 1988-05-15 前后,早于当下
        let errors = vm.validateForm()
        XCTAssertFalse(errors.contains("请选择出生城市"), errors.description)
    }

    func testValidateCustomPlaceSkipsCityRequirement() {
        vm.selectedPlace = .custom(longitude: 116.41, timezone: "Asia/Shanghai")
        XCTAssertFalse(vm.validateForm().contains("请选择出生城市"))
        // 越界经度仍拦截
        vm.selectedPlace = .custom(longitude: 200, timezone: "Asia/Shanghai")
        XCTAssertTrue(vm.validateForm().contains("经度需在 -180 到 180 之间"))
    }

    // MARK: - 请求构造(S02 契约:裸钟面 + timezone + 物理真值)

    func testBuildRequestExtractsWallClockInPlaceTimezone() throws {
        let birth = Date(timeIntervalSince1970: 580_262_400)
        vm.birthDate = birth
        // S03 拆双绑定:时分取 birthTime;令其= birth 以便断言完整合成钟面(日期+时分同源)
        vm.birthTime = birth
        vm.selectedPlace = .city(Self.losAngeles)

        let request = try vm.buildRequest()

        let laTZ = try XCTUnwrap(TimeZone(identifier: "America/Los_Angeles"))
        XCTAssertEqual(request.birthDatetime, Self.expectedWall(birth, timeZone: laTZ),
                       "birthDatetime 必须是洛杉矶裸钟面(WYSIWYG)，非设备时区钟面")
        XCTAssertEqual(request.timezone, "America/Los_Angeles")
        XCTAssertEqual(request.longitude, Self.losAngeles.longitude, accuracy: 1e-9)
        XCTAssertEqual(request.latitude ?? 0, Self.losAngeles.latitude, accuracy: 1e-9)
        XCTAssertEqual(request.placeName, "洛杉矶")
        XCTAssertEqual(request.geonameId, 5368361)
    }

    func testBuildRequestWallClockDiffersAcrossTimezones() throws {
        // 同一绝对时刻,北京与洛杉矶钟面必须不同(防「钟面提取其实用了设备时区」的假绿)
        let birth = Date(timeIntervalSince1970: 580_262_400)
        vm.birthDate = birth
        vm.birthTime = birth // S03:时分锚同源,断言完整合成钟面

        vm.selectedPlace = .city(Self.losAngeles)
        let laWall = try vm.buildRequest().birthDatetime
        vm.selectedPlace = .city(Self.beijing)
        let bjWall = try vm.buildRequest().birthDatetime

        let laTZ = try XCTUnwrap(TimeZone(identifier: "America/Los_Angeles"))
        let bjTZ = try XCTUnwrap(TimeZone(identifier: "Asia/Shanghai"))
        XCTAssertEqual(laWall, Self.expectedWall(birth, timeZone: laTZ))
        XCTAssertEqual(bjWall, Self.expectedWall(birth, timeZone: bjTZ))
        XCTAssertNotEqual(laWall, bjWall)
    }

    func testBuildRequestCustomPlaceUsesExplicitTimezone() throws {
        // S05 自定义地点:timezone 显式必选(不再默认设备时区),物理值=手输经度
        vm.birthDate = Date(timeIntervalSince1970: 580_262_400) // S03 日期必选:buildRequest 前置非空
        vm.selectedPlace = .custom(longitude: 87.62, timezone: "Asia/Urumqi")
        let request = try vm.buildRequest()
        XCTAssertEqual(request.timezone, "Asia/Urumqi")
        XCTAssertEqual(request.longitude, 87.62, accuracy: 1e-9)
        XCTAssertNil(request.latitude)
        XCTAssertEqual(request.placeName, "自定义地点")
        XCTAssertNil(request.geonameId)
    }

    func testBuildRequestCustomPlaceExplicitFields() throws {
        // S05:自定义地点回显 / 时区简写(Etc/GMT-8 = UTC+8 反符号)
        let custom = PlaceSelection.custom(longitude: 117.3, timezone: "Etc/GMT-8")
        XCTAssertEqual(custom.displayLabel, "\(L10n.CitySearch.customPlace) · GMT+8")
        XCTAssertEqual(custom.timezone, "Etc/GMT-8")
        XCTAssertTrue(custom.isCustomLongitudeValid)
        XCTAssertFalse(PlaceSelection.custom(longitude: 200, timezone: "Etc/GMT-8").isCustomLongitudeValid)
        vm.birthDate = Date(timeIntervalSince1970: 580_262_400) // S03 日期必选:buildRequest 前置非空
        vm.selectedPlace = custom
        let request = try vm.buildRequest()
        XCTAssertEqual(request.timezone, "Etc/GMT-8")
        XCTAssertEqual(request.longitude, 117.3, accuracy: 1e-9)
    }

    func testBuildRequestWallClockIsWholeMinuteAndCarriesNoOffset() throws {
        // D1(TASK-32.3):hash 按墙钟分钟算,时辰已知时秒必须为 0,否则后端 422。
        // 时刻 picker 即使带着非零秒,合成时也归零(combinedBirthDate second: 0)。
        let birth = Date(timeIntervalSince1970: 580_262_437)  // 末尾 37 秒
        vm.birthDate = birth
        vm.birthTime = birth
        vm.selectedPlace = .city(Self.beijing)

        let request = try vm.buildRequest()

        XCTAssertTrue(request.birthDatetime.hasSuffix(":00"),
                      "秒必须为 0:\(request.birthDatetime)")
        // 首次排盘不带偏移(D2):偏移只来自服务端响应,不从表单来
        XCTAssertNil(request.utcOffsetSeconds)
    }

    func testHourUnknownRequestIgnoresClockSeconds() throws {
        // 时辰未知:钟面只取日期(12:00 占位),秒无所谓——后端对时辰未知不校验秒
        let birth = Date(timeIntervalSince1970: 580_262_437)
        vm.birthDate = birth
        vm.setHourKnown(false)
        vm.lateNightChoice = .no
        vm.selectedPlace = .city(Self.beijing)

        let request = try vm.buildRequest()

        XCTAssertFalse(request.hourKnown)
        XCTAssertNil(request.utcOffsetSeconds)
        XCTAssertTrue(request.birthDatetime.hasSuffix("T12:00:00"),
                      "时辰未知走 12:00 占位钟面,不带表盘上的秒:\(request.birthDatetime)")
    }

    func testPlaceCalendarUsesCustomPlaceTimezone() {
        // WYSIWYG 同源:自定义地点表盘 = 其显式时区(与 buildRequest 的 timezone 一致)
        vm.selectedPlace = .custom(longitude: 87.62, timezone: "Asia/Urumqi")
        XCTAssertEqual(vm.placeCalendar.timeZone.identifier, "Asia/Urumqi",
                       "自定义地点表盘必须用显式时区")
    }

    // MARK: - 时辰快捷选挂城市时区(WYSIWYG;S03 起改写时刻绑定)

    func testSetShichenHourWritesTimeBindingOnly() throws {
        vm.selectedPlace = .city(Self.losAngeles)
        vm.setShichenHour(10)
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = try XCTUnwrap(TimeZone(identifier: "America/Los_Angeles"))
        XCTAssertEqual(calendar.component(.hour, from: vm.birthTime), 10,
                       "setShichenHour 后洛杉矶钟面小时必须是指定值(中点小时)")
        XCTAssertEqual(calendar.component(.minute, from: vm.birthTime), 0)
        XCTAssertNil(vm.birthDate, "时辰快捷选只改时刻绑定;日期未选态不得被伪造(S03 拆双绑定)")
    }

    func testPlaceCalendarFallsBackToCurrentWhenNoPlace() {
        vm.selectedPlace = nil
        XCTAssertEqual(vm.placeCalendar.timeZone.identifier, Calendar.current.timeZone.identifier)
    }

    // MARK: - S03 日期必选(D8 默认日期洞修复)

    func testValidateRequiresBirthDateWhenUnselected() {
        // 全新表单不碰日期:日期错误出现;城市未选时两条错误并列展示
        vm.selectedPlace = nil
        let errors = vm.validateForm()
        XCTAssertTrue(errors.contains(L10n.BirthForm.errorDateRequired),
                      "未选择出生日期 → 必须拦截: \(errors)")
        XCTAssertTrue(errors.contains("请选择出生城市"),
                      "日期与城市错误须并列展示: \(errors)")
        XCTAssertEqual(errors.count, 2, "未选日期 + 未选城市 = 恰两条，不混入其他错误: \(errors)")
    }

    func testValidateRequiresGenderWhenUnselected() {
        // 2026-09-19 去默认值:性别 nil(产品默认态)必须拦截;setUp 脚手架已选男,
        // 此处显式回 nil 验证「不替用户做决定」
        vm.selectedPlace = .city(Self.beijing)
        vm.birthDate = Date(timeIntervalSince1970: 638_000_000)
        vm.gender = nil
        let errors = vm.validateForm()
        XCTAssertTrue(errors.contains(L10n.BirthForm.errorGenderRequired),
                      "性别未选 → 必须拦截: \(errors)")
        vm.gender = "female"
        XCTAssertFalse(vm.validateForm().contains(L10n.BirthForm.errorGenderRequired),
                       "选女后不再拦截")
    }

    func testCalculateWithoutDateBlockedAndNoRequest() {
        // 不碰日期直接提交 → formInvalid,不发起网络请求(lastRequest 不落)
        vm.selectedPlace = .city(Self.losAngeles)
        vm.calculate()
        guard case .formInvalid(let errors) = vm.state else {
            return XCTFail("未选日期提交必须停在 formInvalid，实际: \(vm.state)")
        }
        XCTAssertTrue(errors.contains(L10n.BirthForm.errorDateRequired), errors.description)
        XCTAssertNil(vm.lastRequest, "校验失败不得构造/发出请求")
    }

    func testBuildRequestThrowsWhenDateMissing() {
        // 显式抛错,不静默兜底(错误显式传播)
        vm.selectedPlace = .city(Self.losAngeles)
        XCTAssertThrowsError(try vm.buildRequest(), "birthDate 未选择时 buildRequest 必须抛错")
    }

    func testValidateFutureCombinedDateTimeStillBlocked() {
        // 「不晚于当下」校验保留:按日期+时刻合成值判定
        vm.selectedPlace = .city(Self.beijing)
        vm.birthDate = Date(timeIntervalSince1970: 4_102_244_000) // 2100-01-01 前后,远晚于当下
        vm.setShichenHour(10)
        XCTAssertTrue(vm.validateForm().contains("出生时间不能晚于当下"))
    }

    func testUntouchedTimeBlockedAndNoRequest() {
        // 2026-09-23 时刻去默认值(替换旧 testUntouchedTimeKeepsDefaultTimeSemantics
        // ——旧用例钉死「未碰时刻按锚点 14:13 静默提交」正是本次要修的数据质量洞):
        // 日期已选 + 时刻未碰(setUp 脚手架显式回未选)→ validateForm 拦截,
        // calculate 停 formInvalid 且不构造/发出请求
        filledForm()
        vm.birthTimePicked = false
        let errors = vm.validateForm()
        XCTAssertTrue(errors.contains(L10n.BirthForm.errorTimeRequired),
                      "时刻未选 → 必须拦截: \(errors)")

        vm.calculate()
        guard case .formInvalid(let calcErrors) = vm.state else {
            return XCTFail("时刻未选提交必须停在 formInvalid，实际: \(vm.state)")
        }
        XCTAssertTrue(calcErrors.contains(L10n.BirthForm.errorTimeRequired), calcErrors.description)
        XCTAssertNil(vm.lastRequest, "校验失败不得构造/发出请求")
    }

    func testSetShichenHourMarksTimePicked() {
        // 2026-09-23:显式选择(时辰格/表单 wheel 拨动)才置 picked;初始态必须未选
        // (锚点只是表盘位置非值)。此用例在 setUp 已选后显式重建初始态验证。
        vm.birthTimePicked = false
        vm.setShichenHour(10)
        XCTAssertTrue(vm.birthTimePicked, "时辰格显式选择 → 已选")
        // 未知 ↔ 已知来回切不重置 picked(birthTime 保留,恢复时刻行所见即所得)
        vm.setHourKnown(false)
        vm.setHourKnown(true)
        XCTAssertTrue(vm.birthTimePicked, "切换时辰未知路径不得谎报回未选")
    }

    // MARK: - 轮盘「确定」= 确认表盘当前显示的值(2026-12-19)

    /// 日期轮盘没拨动就点「确定」(表盘停在初始位置,恰好是用户要的日期):
    /// 确认后该日期即被选中,不再拦「请选择出生日期」——修「确定点不下去」
    /// (此前确定只收起、值只在拨动时写回)。提交串的日期分量 = 表盘所示出生地钟面日期。
    func testConfirmDateWheelAcceptsShownDateWhenUntouched() throws {
        vm.selectedPlace = .city(Self.beijing)
        XCTAssertNil(vm.birthDate, "前置:全新表单未选日期")
        // BirthFormView.unselectedDateSeed 同值(1990-03-21 14:13:20 +08),表盘 date-only
        // 所示即 1990-03-21
        let shown = Date(timeIntervalSince1970: 638_000_000)

        vm.confirmDateWheelSelection(shown)

        XCTAssertEqual(vm.birthDate, shown, "未拨动点确定 → 表盘当前读数即被选中")
        XCTAssertFalse(vm.validateForm().contains(L10n.BirthForm.errorDateRequired),
                       "确认后不得再拦「请选择出生日期」: \(vm.validateForm())")
        XCTAssertEqual(
            vm.birthDateText(locale: Self.britishEnglish), "21 March 1990", "行文案 = 表盘所示日期")
        let request = try vm.buildRequest()
        XCTAssertTrue(request.birthDatetime.hasPrefix("1990-03-21T"), request.birthDatetime)
    }

    /// 拨过再点「确定」:live 绑定已写回拨到的值,确认幂等——不得拿表盘初始位置覆盖。
    func testConfirmDateWheelDoesNotOverrideScrolledValue() {
        let scrolled = Date(timeIntervalSince1970: 689_040_000) // 1991-10 前后,≠ 种子
        vm.birthDate = scrolled

        vm.confirmDateWheelSelection(Date(timeIntervalSince1970: 638_000_000))

        XCTAssertEqual(vm.birthDate, scrolled, "已拨到的值不得被确认覆盖")
    }

    /// 时刻轮盘:表盘不在屏(时辰格 / 未知模式)点「确定」不算选——没看到表盘,确定只是收起。
    /// 不点「确定」就不会被正午种子代选(「不被默认值」的保护只剩这一条,锁住)。
    func testConfirmTimeWheelKeepsUnselectedWhenWheelNotShown() {
        filledForm()
        vm.birthTimePicked = false

        vm.confirmTimeWheelSelection(wheelShown: false)

        XCTAssertFalse(vm.birthTimePicked, "表盘没揭示,确定只是收起")
        XCTAssertTrue(vm.validateForm().contains(L10n.BirthForm.errorTimeRequired),
                      "仍须拦「请选择出生时刻」")
    }

    /// 时刻轮盘:表盘在屏(开 sheet 时播种正午 12:00)不拨动直接点「确定」→ 选中所见的正午,
    /// 提交串时分 = 12:00(所见即所选)。
    func testConfirmTimeWheelMarksPickedWhenShown() throws {
        filledForm()
        vm.birthTimePicked = false
        // 镜像 BirthFormView.seedNoonIfUnpicked 的播种写法(出生城市钟面正午)
        let seededNoon = try XCTUnwrap(
            vm.placeCalendar.date(bySettingHour: 12, minute: 0, second: 0, of: Date()))
        vm.birthTime = seededNoon

        vm.confirmTimeWheelSelection(wheelShown: true)

        XCTAssertTrue(vm.birthTimePicked, "表盘在屏点确定 → 已选")
        XCTAssertFalse(vm.validateForm().contains(L10n.BirthForm.errorTimeRequired),
                       "确认后不得再拦「请选择出生时刻」: \(vm.validateForm())")
        XCTAssertEqual(vm.birthTimeText(locale: Self.britishEnglish), "12:00", "时刻行 = 表盘所示正午")
        let request = try vm.buildRequest()
        XCTAssertTrue(request.birthDatetime.hasSuffix("T12:00:00"), request.birthDatetime)
    }

    /// 已选过(时辰格 / 之前拨过)再点确定:幂等,时刻值不动。
    func testConfirmTimeWheelIsIdempotentWhenAlreadyPicked() {
        filledForm()
        vm.setShichenHour(14) // 未时中点
        let picked = vm.birthTime

        vm.confirmTimeWheelSelection(wheelShown: true)

        XCTAssertEqual(vm.birthTime, picked, "已选的时刻不得被确认改动")
        XCTAssertTrue(vm.birthTimePicked)
    }

    /// 时辰未知态下时刻不参与提交:确认不得置选中(否则切回已知会凭空多出一个时刻)。
    func testConfirmTimeWheelIgnoredWhenHourUnknown() {
        filledForm()
        vm.birthTimePicked = false
        vm.setHourKnown(false)

        vm.confirmTimeWheelSelection(wheelShown: true)

        XCTAssertFalse(vm.birthTimePicked, "时辰未知态不得被轮盘确认置选中")
    }

    // MARK: - ShichenDisplay 单一事实源(2026-09-23;语言无关不变量)

    func testShichenDisplayInvariants() {
        // 12 中点小时:name 非空;tag 与 name/range 同源拼装(zh「X时」/en "X (range)");
        // 非中点小时(奇数/越界)→ 一律空串,不猜
        let midHours = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]
        for hour in midHours {
            let name = ShichenDisplay.name(forMidHour: hour)
            let tag = ShichenDisplay.tag(forMidHour: hour)
            XCTAssertFalse(name.isEmpty, "中点小时 \(hour) 必须有名")
            XCTAssertFalse(tag.isEmpty, "中点小时 \(hour) 必须有 tag")
            if AppLanguage.current.isChinese {
                XCTAssertEqual(tag, "\(name)时")
            } else {
                XCTAssertEqual(tag, "\(name) (\(ShichenDisplay.range(forMidHour: hour)))")
            }
        }
        for stray in [1, 3, 13, 23, -2, 25] {
            XCTAssertEqual(ShichenDisplay.name(forMidHour: stray), "", "非中点小时不猜")
            XCTAssertEqual(ShichenDisplay.tag(forMidHour: stray), "")
            XCTAssertEqual(ShichenDisplay.range(forMidHour: stray), "")
        }
        // 圆格表与名表逐小时对齐,防两表漂移;两处视图 hour 表(BirthFormView /
        // AddHourSheet)互相钉死同值,单边改动即红
        XCTAssertEqual(AddHourSheet.shichenHours.count, 12)
        XCTAssertEqual(BirthFormView.shichenHours, AddHourSheet.shichenHours,
                       "两处圆格 hour 表必须同值")
        for hour in AddHourSheet.shichenHours {
            XCTAssertFalse(ShichenDisplay.name(forMidHour: hour).isEmpty,
                           "时辰表 hour=\(hour) 在 ShichenDisplay 名表必须对齐")
        }
    }

    // MARK: - 补时辰 sheet 时刻去默认值(2026-09-23 镜像修复)

    func testAddHourSubmitBlockedWhenTimeUntouched() async throws {
        // AddHourViewModel 同款锚点洞修复:未碰 wheel/时辰格直接提交 → 拦截
        // (phase .failed 人话文案),不构造/发出重算请求
        let response = Self.makeResponse(
            pillars: PillarsDTO(year: Self.fixturePillar, month: Self.fixturePillar,
                                day: Self.fixturePillar, hour: nil),
            trueSolarTime: nil, hourKnown: false
        )
        _ = try chartStore.upsert(response: response, request: Self.fixtureRequest)
        let addHourVM = try AddHourViewModel.make(
            snapshotHash: response.contentHash,
            orchestrator: orchestrator,
            chartStore: chartStore,
            linkStore: linkStore,
            replacement: StubReplacementReporting(context: container.mainContext)
        )
        XCTAssertFalse(addHourVM.birthTimePicked, "初始态必须未选(锚点只是表盘位置)")

        let result = await addHourVM.submit()
        XCTAssertNil(result, "时刻未选 → submit 必须失败返回 nil")
        guard case .failed(let message) = addHourVM.phase else {
            return XCTFail("时刻未选必须停 .failed，实际: \(addHourVM.phase)")
        }
        XCTAssertEqual(message, L10n.BirthForm.errorTimeRequired, "拦截文案复用时刻必选错误")

        // 拦截后转投「不知道」:成功的静默 toggle 必须清掉旧门控错误——否则
        // 「请选择出生时刻」悬在「完成」CTA 上方自相矛盾(只清 .failed 的钉子)
        addHourVM.setHourUnknownAccepted(true)
        XCTAssertEqual(addHourVM.phase, .idle,
                       "静默 toggle 成功必须清 .failed(矛盾 UI 修复回归)")

        // 显式选择(时辰格)后标记翻已选(放行路径由 AddHourFlowTests 既有
        // 「先 setShichenHour 再 submit」全量用例覆盖)
        addHourVM.setShichenHour(10)
        XCTAssertTrue(addHourVM.birthTimePicked, "时辰格显式选择 → 已选")
    }

    // MARK: - S03 确认页 / 表单两行的数值一致性(birthDateText / birthTimeText)

    /// 日期、时刻的写法跟随系统地区;测试钉住一个 24 小时制地区,断言不随模拟器设置变。
    private static let britishEnglish = Locale(identifier: "en_GB")

    /// 把屏上两行按同一写法读回去,与提交串逐字相同——任一侧用错时区(设备时区 / 出生地时区)
    /// 都会差出几小时甚至一天。
    func testBirthLinesMatchRequestValues() throws {
        vm.birthDate = Date(timeIntervalSince1970: 580_262_400)
        vm.selectedPlace = .city(Self.losAngeles)
        vm.setShichenHour(10) // 时辰快捷选生效 → 10:00

        let request = try vm.buildRequest()
        let date = try XCTUnwrap(vm.birthDateText(locale: Self.britishEnglish), "已选日期 → 展示串非 nil")
        let time = vm.birthTimeText(locale: Self.britishEnglish)
        XCTAssertEqual(time, "10:00", "时辰快捷选中点小时须体现在时刻串")

        let shown = DateFormatter()
        shown.locale = Self.britishEnglish
        shown.timeZone = TimeZone(secondsFromGMT: 0)
        shown.dateFormat = "d MMMM yyyy HH:mm"
        let submitted = DateFormatter()
        submitted.locale = Locale(identifier: "en_US_POSIX")
        submitted.timeZone = TimeZone(secondsFromGMT: 0)
        submitted.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        XCTAssertEqual(
            submitted.string(from: try XCTUnwrap(shown.date(from: "\(date) \(time)"), "\(date) \(time)")),
            request.birthDatetime,
            "屏上的日期时刻与提交值同源")
    }

    func testBirthDateTextNilWhenUnselected() {
        XCTAssertNil(vm.birthDateText(), "未选择日期 → nil(调用方展示占位，不伪造默认日期)")
        XCTAssertFalse(vm.birthTimeText().isEmpty, "时刻串始终有默认值(默认锚点)")
    }

    /// 历法锁公历:系统设成佛历 / 和历的手机上,出生年份也必须是公历年。
    func testBirthDateTextIsGregorianWhateverTheSystemCalendar() throws {
        vm.selectedPlace = .city(Self.beijing)
        vm.birthDate = Date(timeIntervalSince1970: 638_000_000) // 1990-03-21 +08
        for identifier in ["th_TH", "ja_JP@calendar=japanese"] {
            let text = try XCTUnwrap(vm.birthDateText(locale: Locale(identifier: identifier)))
            XCTAssertTrue(text.contains("1990"), "\(identifier): \(text)")
        }
    }

    // MARK: - 先校验再弹确认页(checkForm)

    func testCheckFormShowsErrorsWithoutSubmitting() {
        // 空表单:错误落到页面、返回 false(调用方不弹确认页),不发请求
        XCTAssertFalse(vm.checkForm())
        guard case .formInvalid(let errors) = vm.state else {
            return XCTFail("校验不过须停在 formInvalid,实际: \(vm.state)")
        }
        XCTAssertEqual(errors, vm.validateForm(), "与提交时的校验同一份")
        XCTAssertNil(vm.lastRequest, "只校验,不发请求")
    }

    func testCheckFormPassesAndClearsOldErrors() {
        XCTAssertFalse(vm.checkForm(), "前置:先留下一次错误")
        filledForm()
        vm.gender = "female"
        vm.setShichenHour(10)
        XCTAssertTrue(vm.checkForm(), "\(vm.validateForm())")
        XCTAssertEqual(vm.state, .empty, "通过后上一次的错误须清掉,不留在表单上")
        XCTAssertNil(vm.lastRequest, "通过也不提交:还要经过确认页")
    }

    // MARK: - S04 时辰未知入口(D1 单一入口)+ 二值半夜问题(D3)

    /// S04 夹具:合法日期 + 洛杉矶城市(两行都齐,只剩时辰未知维度可变)。
    private func filledForm() {
        vm.birthDate = Date(timeIntervalSince1970: 580_262_400) // 1988-05-15 前后,早于当下
        vm.selectedPlace = .city(Self.losAngeles)
    }

    func testHourKnownDefaultsToOldPath() throws {
        // 默认 = 老路径:hourKnown true、lateNight 不传(既有盘行为逐字段不变)
        filledForm()
        XCTAssertTrue(vm.hourKnown, "默认必须 true(老路径)，否则存量表单语义漂移")
        XCTAssertNil(vm.lateNightChoice)
        let request = try vm.buildRequest()
        XCTAssertTrue(request.hourKnown)
        XCTAssertNil(request.lateNight)
    }

    func testHourUnknownWithoutChoiceBlockedAndNoRequest() {
        // 勾选「不知道」但三态未选 → formInvalid,不发起请求(不默认「不确定」)
        filledForm()
        vm.setHourKnown(false)
        vm.calculate()
        guard case .formInvalid(let errors) = vm.state else {
            return XCTFail("三态未选提交必须停在 formInvalid，实际: \(vm.state)")
        }
        XCTAssertTrue(errors.contains(L10n.BirthForm.errorLateNightRequired), errors.description)
        XCTAssertNil(vm.lastRequest, "三态未选不得构造/发出请求")
    }

    func testHourUnknownChoiceNoSendsFalseAndNoonPlaceholder() throws {
        // 三态「否」→ hour_known=false + late_night=false;时辰显式 12:00 占位(忽略 birthTime)
        filledForm()
        vm.setShichenHour(10) // 时刻绑定设为 10:00 —— 必须被 flag 否定
        vm.setHourKnown(false)
        vm.lateNightChoice = .no
        let request = try vm.buildRequest()
        XCTAssertFalse(request.hourKnown)
        XCTAssertEqual(request.lateNight, false)
        XCTAssertTrue(request.birthDatetime.hasSuffix("T12:00:00"),
                      "hour_known=false 时时辰部分必须显式 12:00(后端归一同值)，实际: \(request.birthDatetime)")
    }

    func testHourUnknownChoiceYesSendsTrue() throws {
        filledForm()
        vm.setHourKnown(false)
        vm.lateNightChoice = .yes
        let request = try vm.buildRequest()
        XCTAssertFalse(request.hourKnown)
        XCTAssertEqual(request.lateNight, true)
        XCTAssertTrue(request.birthDatetime.hasSuffix("T12:00:00"))
    }

    func testHourUnknownChoiceUnsureOmitsLateNightKey() throws {
        // 三态「不确定」→ wire 值 nil 且编码省略 key(encodeIfPresent,契约两可取不传)
        filledForm()
        vm.setHourKnown(false)
        vm.lateNightChoice = .unsure
        let request = try vm.buildRequest()
        XCTAssertNil(request.lateNight)
        let json = try APICoder.encoder.encode(request)
        let jsonStr = String(data: json, encoding: .utf8) ?? ""
        XCTAssertFalse(jsonStr.contains("late_night"),
                       "不确定 → late_night key 必须整体省略，不是显式 null: \(jsonStr)")
        XCTAssertTrue(jsonStr.contains("\"hour_known\":false"), "hour_known 恒显式传: \(jsonStr)")
    }

    func testUncheckHourUnknownRestoresTimeAndResetsChoice() throws {
        // 取消勾选 → 时刻行恢复(birthTime 语义回来)+ 三态答案作废 + 走 hour_known=true 原路径
        filledForm()
        vm.setShichenHour(10)
        vm.setHourKnown(false)
        vm.lateNightChoice = .yes
        vm.setHourKnown(true)
        XCTAssertNil(vm.lateNightChoice, "取消勾选必须重置三态(答案不跨态残留)")
        XCTAssertNil(vm.lateNight)
        let request = try vm.buildRequest()
        XCTAssertTrue(request.hourKnown)
        XCTAssertNil(request.lateNight)
        XCTAssertTrue(request.birthDatetime.hasSuffix("T10:00:00"),
                      "恢复已知路径后时分必须取 birthTime(10:00)，实际: \(request.birthDatetime)")
    }

    func testHourUnknownFutureCheckUsesDateGranularity() {
        // 时辰未知时「不晚于当下」按日期粒度:未来日拦截;当日不因 12:00 占位误拦
        filledForm()
        vm.setHourKnown(false)
        vm.lateNightChoice = .no
        vm.birthDate = Date(timeIntervalSince1970: 4_102_244_000) // 2100-01-01 前后
        XCTAssertTrue(vm.validateForm().contains("出生时间不能晚于当下"))

        vm.birthDate = Date() // 当下:时辰未知,当日出生合法(不能拿 12:00 占位当真实时刻比)
        XCTAssertFalse(vm.validateForm().contains("出生时间不能晚于当下"))
    }

    func testConfirmBirthTimeTextCoversAllStates() {
        // 已知未选 → 诚实展示「未选择时刻」(2026-09-23,提交被 formInvalid 拦);
        // 已知已选 → HH:mm;未知+已答 → 未知(半夜:是/否/不确定);未知未答 → 诚实展示未答
        // 期望值用 L10n 组合(与实现同源不同路:一个走 VM、一个走格式函数),不写死语言字面量
        filledForm()
        vm.birthTimePicked = false
        XCTAssertEqual(vm.confirmBirthTimeText, L10n.BirthForm.confirmTimeUnpicked, "已知未选 → 未选择时刻")
        vm.setShichenHour(10)
        XCTAssertEqual(vm.confirmBirthTimeText, vm.birthTimeText(), "已知路径 = 表单那一行的写法")

        vm.setHourKnown(false)
        vm.lateNightChoice = .yes
        XCTAssertEqual(vm.confirmBirthTimeText, L10n.BirthForm.confirmTimeUnknown(L10n.BirthForm.lateNightYes))

        vm.lateNightChoice = .unsure
        XCTAssertEqual(vm.confirmBirthTimeText, L10n.BirthForm.confirmTimeUnknown(L10n.BirthForm.lateNightUnsure))

        vm.lateNightChoice = nil // 防御:校验会先拦下,真走到也照实写
        XCTAssertEqual(vm.confirmBirthTimeText, L10n.BirthForm.confirmTimeUnknownNoAnswer)
    }

    // MARK: - S04 ChartSnapshot 存档(hour_known / late_night 入 payload)

    func testUpsertArchivesHourKnownAndLateNight() async throws {
        // 全链路:hour_known=false 请求 → mock 响应(calcRule 回显)→ upsert 注入 late_night
        filledForm()
        vm.setHourKnown(false)
        vm.lateNightChoice = .no
        let request = try vm.buildRequest()

        let response = try await apiClient.calculateBazi(request: request)
        _ = try chartStore.upsert(response: response, request: request)

        let snapshot = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        let decoded = try chartStore.decodeResponse(from: snapshot)
        XCTAssertFalse(decoded.isHourKnown, "payload 的 calc_rule_snapshot.hour_known 必须存档 false")
        XCTAssertEqual(decoded.calcRuleSnapshot.hourKnown, false)
        XCTAssertEqual(decoded.lateNight, false, "late_night(后端不回显)必须由 upsert 从 request 注入存档")
    }

    func testLegacyPayloadWithoutNewKeysDecodesAsHourKnown() async throws {
        // 2026-08-15 教训回归:老盘 payload 缺 hour_known/late_night key → 解码不 crash,
        // 且按 hour_known=true 处理(decodeIfPresent ?? true,非 keyNotFound)
        filledForm()
        let request = try vm.buildRequest()
        let response = try await apiClient.calculateBazi(request: request)

        var json = try JSONSerialization.jsonObject(with: APICoder.encoder.encode(response)) as? [String: Any]
        json?.removeValue(forKey: "late_night")
        var calcRule = json?["calc_rule_snapshot"] as? [String: Any]
        calcRule?.removeValue(forKey: "hour_known")
        json?["calc_rule_snapshot"] = calcRule
        let legacyData = try JSONSerialization.data(withJSONObject: XCTUnwrap(json, "mock 响应必须是可变 JSON 对象"))

        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: legacyData)
        XCTAssertTrue(decoded.isHourKnown, "老盘缺 hour_known key → 视为 true")
        XCTAssertNil(decoded.lateNight, "老盘缺 late_night key → nil 不 crash")
    }

    // MARK: - S05 DTO Optional 化(null / 缺字段 / 正常 三态解码)

    /// 单柱 JSON 夹具(zhi=子,供 legacy 生肖兜底断言复用)
    private static let pillarJSON: [String: Any] = [
        "gan_zhi": "甲子", "gan": "甲", "zhi": "子",
        "gan_element": "wood", "zhi_element": "water",
        "hide_gan": ["癸"], "shishen_gan": "比肩", "shishen_zhi": ["正印"],
        "nayin": "海中金", "dishi": "沐浴", "xunkong": "戌亥",
    ]

    /// S02 终态契约形状的响应 JSON(时辰未知 + 年/日柱歧义,显式 null 全量出现)
    private static func hourUnknownResponseJSON(pillars: [String: Any],
                                                includeZodiacKeys: Bool = true) throws -> Data {
        var json: [String: Any] = [
            "content_hash": "s05_hour_unknown",
            "true_solar_time": NSNull(),  // S01:占位真太阳时不漏响应
            "true_solar_offset_minutes": -14.4,
            "utc_offset_seconds": 28800,
            "pillars": pillars,
            "ming_gong": ["gan_zhi": "甲子", "nayin": "海中金"],
            "shen_gong": ["gan_zhi": "甲子", "nayin": "海中金"],
            "tai_yuan": ["gan_zhi": "甲子", "nayin": "海中金"],
            "element_balance": ["wood": 2, "fire": 1, "earth": 1, "metal": 1, "water": 3],
            "favorable_elements": [],
            "unfavorable_elements": [],
            "day_master_strength": "unknown_hour",
            "tiaoshou_applied": false,
            "shensha": [],
            "shensha_incomplete": true,
            "pillar_ambiguity": ["year": true, "month": false, "day": true],
            "luck_pillars": [],
            "calc_rule_snapshot": [
                "library": "lunar_python", "sect": 1, "zi_hour_rule": "zi_next_day",
                "true_solar_longitude": 116.4, "true_solar_offset_minutes": -14.4,
                "schema_version": 1, "hour_known": false,
                "pillar_ambiguity": ["year": true, "month": false, "day": true],
            ] as [String: Any],
            "ten_god_weights": [String: Any](),
            "useful_god_candidates": [String](),
        ]
        if includeZodiacKeys {
            // S02:年柱歧义 → 生肖系显式 null(不是缺 key)
            json["year_branch_zodiac"] = NSNull()
            json["year_branch_friends"] = NSNull()
            json["year_branch_clash"] = NSNull()
        }
        return try JSONSerialization.data(withJSONObject: json)
    }

    func testHourUnknownResponseDecodesExplicitNulls() throws {
        // 显式 null 全量:hour/day/year 柱 null + 真太阳时 null + 生肖系 null +
        // 歧义标记 + 神煞不完整标注(不变量:pillar_ambiguity.<pos>=true ⟺ 柱 null)
        let data = try Self.hourUnknownResponseJSON(pillars: [
            "year": NSNull(), "month": Self.pillarJSON,
            "day": NSNull(), "hour": NSNull(),
        ])
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)

        XCTAssertNil(decoded.pillars.hour, "hour_known=false → 时柱 null")
        XCTAssertNil(decoded.pillars.day, "日柱歧义 → 日柱 null")
        XCTAssertNil(decoded.pillars.year, "年柱歧义 → 年柱 null")
        XCTAssertEqual(decoded.pillars.month?.ganZhi, "甲子", "无歧义月柱照常解码")
        XCTAssertNil(decoded.trueSolarTime, "时辰未知 → 真太阳时 null(占位一致性)")
        // 显式 null ≠ 缺 key:生肖系原样透传 nil,不被 legacy 兜底覆盖(不猜)
        XCTAssertNil(decoded.yearBranchZodiac)
        XCTAssertNil(decoded.yearBranchFriends)
        XCTAssertNil(decoded.yearBranchClash)
        XCTAssertTrue(decoded.shenshaIncomplete, "神煞按三柱查的完整性标注")
        XCTAssertEqual(decoded.pillarAmbiguity, PillarAmbiguityDTO(year: true, month: false, day: true))
        XCTAssertEqual(decoded.calcRuleSnapshot.pillarAmbiguity, decoded.pillarAmbiguity,
                       "歧义标记进 calc_rule_snapshot(同 hash 可审计)")
        XCTAssertFalse(decoded.isHourKnown)
    }

    func testHourPillarKeyOmittedDecodesAsNil() throws {
        // 缺字段(非显式 null)路径:decodeIfPresent 不 crash
        let data = try Self.hourUnknownResponseJSON(pillars: [
            "year": Self.pillarJSON, "month": Self.pillarJSON, "day": Self.pillarJSON,
            // "hour" key 整体省略
        ])
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)
        XCTAssertNil(decoded.pillars.hour, "缺 hour key → nil(decodeIfPresent)")
        XCTAssertEqual(decoded.pillars.day?.zhi, "子")
    }

    func testLegacyPayloadMissingZodiacKeysFallsBackToYearZhi() throws {
        // 2026-08-15 教训回归:老缓存缺生肖三 key → pillars.year.zhi 查表兜底,
        // 行为与 S05 之前一致(含部分 key 的中间缓存按字段独立兜底)
        let data = try Self.hourUnknownResponseJSON(
            pillars: ["year": Self.pillarJSON, "month": Self.pillarJSON,
                      "day": Self.pillarJSON, "hour": Self.pillarJSON],
            includeZodiacKeys: false
        )
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)
        XCTAssertEqual(decoded.yearBranchZodiac, "Rat", "子 → Rat")
        XCTAssertEqual(decoded.yearBranchFriends, ["Ox", "Dragon", "Monkey"],
                       "六合丑 + 三合辰申(按地支序)")
        XCTAssertEqual(decoded.yearBranchClash, "Horse", "子午冲")
    }

    func testLegacyPayloadPartialZodiacKeysFallbackOnlyMissingOnes() throws {
        // 中间缓存:zodiac 有 key、friends/clash 缺 → 只兜底缺失的两个
        var json = try XCTUnwrap(
            JSONSerialization.jsonObject(with: Self.hourUnknownResponseJSON(
                pillars: ["year": Self.pillarJSON, "month": Self.pillarJSON,
                          "day": Self.pillarJSON, "hour": Self.pillarJSON],
                includeZodiacKeys: false
            )) as? [String: Any]
        )
        json["year_branch_zodiac"] = "Rat"  // 只补回 zodiac key
        let data = try JSONSerialization.data(withJSONObject: json)
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)
        XCTAssertEqual(decoded.yearBranchZodiac, "Rat")
        XCTAssertEqual(decoded.yearBranchFriends, ["Ox", "Dragon", "Monkey"], "缺失 key 走兜底")
        XCTAssertEqual(decoded.yearBranchClash, "Horse")
    }

    // MARK: - S05 存档形状夹具(unknown 分支)

    private static let fixturePillar = PillarDTO(
        ganZhi: "甲子", gan: "甲", zhi: "子",
        ganElement: "wood", zhiElement: "water",
        hideGan: ["癸"], shishenGan: "比肩", shishenZhi: ["正印"],
        nayin: "海中金", dishi: "沐浴", xunkong: "戌亥"
    )

    private static func makeResponse(
        pillars: PillarsDTO,
        dayMasterStrength: String? = "balanced",
        trueSolarTime: Date? = Date(timeIntervalSince1970: 580_262_400),
        meta: MetaBlockDTO? = nil,
        hourKnown: Bool = true,
        clockTimePillars: [String: String]? = nil,
        dstFlags: [String] = []
    ) -> BaziResponse {
        BaziResponse(
            contentHash: "s05_ctx",
            trueSolarTime: trueSolarTime,
            trueSolarOffsetMinutes: -14.4,
            utcOffsetSeconds: 28800,
            pillars: pillars,
            mingGong: GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金"),
            shenGong: GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金"),
            taiYuan: GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金"),
            elementBalance: ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3),
            favorableElements: ["水"], unfavorableElements: ["土"],
            dayMasterStrength: dayMasterStrength,
            tiaoshouApplied: false,
            xijiMethod: "扶抑+调候", patternHint: nil,
            shensha: [],
            luckPillars: [],
            currentLuckPillar: nil,
            currentYearPillar: "甲子",
            currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: CalcRuleSnapshotDTO(
                library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
                trueSolarLongitude: 116.4, trueSolarOffsetMinutes: -14.4,
                schemaVersion: 1, hourKnown: hourKnown
            ),
            boundaryWarning: nil,
            yearBranchZodiac: "Rat",
            yearBranchFriends: ["Ox", "Dragon", "Monkey"],
            yearBranchClash: "Horse",
            meta: meta,
            clockTimePillars: clockTimePillars,
            dstFlags: dstFlags
        )
    }

    private static let fixtureRequest = BaziCalculateRequest(
        birthDatetime: "1988-05-15T12:00:00",
        timezone: "Asia/Shanghai",
        gender: "male",
        longitude: 116.4,
        latitude: 39.9,
        placeName: "北京",
        geonameId: nil,
        ziHourRule: "zi_next_day"
    )

    // MARK: - S05 表格渲染分支(PillarSlotModel / DualPillarSource 纯数据)

    func testPillarSlotModelResolve() {
        // 渲染分支单一事实源:nil → unknown(留白),有值 → known(照常)
        XCTAssertEqual(PillarSlotModel.resolve(nil), .unknown)
        XCTAssertEqual(PillarSlotModel.resolve(Self.fixturePillar), .known(Self.fixturePillar))
    }

    // MARK: - 盘面细目页头日期解析(ChartHeaderView,2026-10-14 仿 HTML 目标稿)

    func testChartHeaderHeroDateParts() throws {
        // 钟面原值解析:UTC 锁定,年月日时分与字符串逐项相等(不随测试机时区漂移)
        let date = try XCTUnwrap(ChartHeaderView.heroDate(fromBirthDatetime: "1993-03-21T19:28:00"))
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = try XCTUnwrap(TimeZone(identifier: "UTC"))
        let comps = cal.dateComponents([.year, .month, .day, .hour, .minute], from: date)
        XCTAssertEqual([comps.year, comps.month, comps.day, comps.hour, comps.minute],
                       [1993, 3, 21, 19, 28])
    }

    func testChartHeaderHeroDateTextLocale() throws {
        // 日期大字 locale 感知(zh 年月日 / en 月日, 年);时刻恒为钟面 HH:mm
        XCTAssertEqual(
            ChartHeaderView.heroDateText(fromBirthDatetime: "1993-03-21T19:28:00",
                                         locale: Locale(identifier: "zh_CN")),
            "1993年3月21日"
        )
        XCTAssertEqual(
            ChartHeaderView.heroDateText(fromBirthDatetime: "1993-03-21T19:28:00",
                                         locale: Locale(identifier: "en_US")),
            "March 21, 1993"
        )
        XCTAssertEqual(ChartHeaderView.heroTimeText(fromBirthDatetime: "1993-03-21T09:05:00"), "09:05")
    }

    func testChartHeaderHeroDateInvalidReturnsNil() {
        // 非法/缺时刻字符串 → nil(页头不渲染日期行,不猜;解析失败已在函数内记日志)
        XCTAssertNil(ChartHeaderView.heroDate(fromBirthDatetime: "not-a-date"))
        XCTAssertNil(ChartHeaderView.heroDateText(fromBirthDatetime: ""))
        XCTAssertNil(ChartHeaderView.heroTimeText(fromBirthDatetime: "1993-03-21"))
    }

    // MARK: - T2 真太阳时对照说明(2026-11-21 竞品差评对照;solarAdjustNotes 纯函数)

    /// 四柱全甲子的对照柱(fixture 同款):柱全同 → 零说明(无事可说)
    private static let allSameClock: [String: String] = [
        "year": "甲子", "month": "甲子", "day": "甲子", "hour": "甲子",
    ]

    // MARK: - T7 yearTagText(2026-11-22 竞品差评对照;en 不再裸露无元素干支)

    func testYearTagTextThreeLanguages() {
        // zh:两段结构 + 干支原值进段 + 简体生肖字(language 参数驱动 animalChar;
        // 「%@年」「属%@」format 译文随 bundle,不硬编码断言——2026-09-23 假红
        // 教训,同 DST 用例纪律,三个语言的 format 都是 %@ 收尾故 hasSuffix 稳定)
        let zh = ChartHeaderView.yearTagText(
            ganZhi: "乙丑", zodiac: "Ox", ganElement: "wood", language: .zh)
        XCTAssertEqual(zh?.components(separatedBy: " · ").count, 2, "两段: \(zh ?? "nil")")
        XCTAssertTrue(zh?.contains("乙丑") == true, "干支原值进段: \(zh ?? "nil")")
        XCTAssertTrue(zh?.hasSuffix("牛") == true, "zh 简体生肖字: \(zh ?? "nil")")
        // zh-Hant:生肖字走 animalCharHant(language 参数驱动,不随 bundle)——
        // 龙/龍 简繁异形,足以锁定分支(屬/属 译文字符随 bundle,不硬编码断言)
        let hant = ChartHeaderView.yearTagText(
            ganZhi: "甲辰", zodiac: "Dragon", ganElement: "wood", language: .zhHant)
        XCTAssertTrue(hant?.hasSuffix("龍") == true, "zh-Hant 繁体生肖字: \(hant ?? "nil")")
        // en:「Wood Ox · 乙丑 (Yǐ Chǒu)」(元素+生肖 + 干支拼音括注,全代码拼装)
        XCTAssertEqual(
            ChartHeaderView.yearTagText(
                ganZhi: "乙丑", zodiac: "Ox", ganElement: "wood", language: .en),
            "Wood Ox · 乙丑 (Yǐ Chǒu)")
    }

    func testYearTagTextDegradations() {
        // 年柱歧义(干支与生肖皆 nil)→ 整枚省略
        XCTAssertNil(ChartHeaderView.yearTagText(
            ganZhi: nil, zodiac: nil, ganElement: nil, language: .zh))
        XCTAssertNil(ChartHeaderView.yearTagText(
            ganZhi: nil, zodiac: nil, ganElement: nil, language: .en))
        // en 元素缺失(理论不可达)→ 裸生肖兜底,干支段照常
        XCTAssertEqual(
            ChartHeaderView.yearTagText(
                ganZhi: "乙丑", zodiac: "Ox", ganElement: nil, language: .en),
            "Ox · 乙丑 (Yǐ Chǒu)")
        // en 生肖缺失(理论不可达,防御)→ 干支段照常,单段
        XCTAssertEqual(
            ChartHeaderView.yearTagText(
                ganZhi: "乙丑", zodiac: nil, ganElement: "wood", language: .en),
            "乙丑 (Yǐ Chǒu)")
        // zh 部分降级态(重构等价锁:行为零变化承诺覆盖部分态,非仅全有/全无):
        // 仅干支 → 单段且含干支原值;仅生肖 → 单段且以参数驱动生肖字收尾
        let zhGzOnly = ChartHeaderView.yearTagText(
            ganZhi: "乙丑", zodiac: nil, ganElement: nil, language: .zh)
        XCTAssertEqual(zhGzOnly?.components(separatedBy: " · ").count, 1, "单段: \(zhGzOnly ?? "nil")")
        XCTAssertTrue(zhGzOnly?.contains("乙丑") == true, "干支原值进段: \(zhGzOnly ?? "nil")")
        let zhZodiacOnly = ChartHeaderView.yearTagText(
            ganZhi: nil, zodiac: "Ox", ganElement: "wood", language: .zh)
        XCTAssertEqual(zhZodiacOnly?.components(separatedBy: " · ").count, 1, "单段: \(zhZodiacOnly ?? "nil")")
        XCTAssertTrue(zhZodiacOnly?.hasSuffix("牛") == true, "生肖字收尾: \(zhZodiacOnly ?? "nil")")
    }

    func testSolarAdjustNotesHourPillarDiffersZh() {
        // 时柱不同:一条 K1(zh 柱名 + 汉字干支);年/月/日同 → 只有这一条
        let pillars = PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar, day: Self.fixturePillar,
            hour: PillarDTO(
                ganZhi: "乙丑", gan: "乙", zhi: "丑",
                ganElement: "wood", zhiElement: "earth",
                hideGan: ["癸", "辛", "己"], shishenGan: "劫财", shishenZhi: ["正印"],
                nayin: "海中金", dishi: "沐浴", xunkong: "戌亥"))
        let response = Self.makeResponse(
            pillars: pillars,
            clockTimePillars: ["year": "甲子", "month": "甲子", "day": "甲子", "hour": "丙寅"])
        let notes = ChartHeaderView.solarAdjustNotes(response: response, language: .zh)
        XCTAssertEqual(notes.count, 1)
        XCTAssertTrue(notes[0].contains("时柱"), "zh 柱名: \(notes[0])")
        XCTAssertTrue(notes[0].contains("丙寅"), "钟表柱: \(notes[0])")
        XCTAssertTrue(notes[0].contains("乙丑"), "本盘柱: \(notes[0])")
        XCTAssertFalse(notes[0].contains("Yin"), "zh 不带拼音括注")
    }

    func testSolarAdjustNotesHourPillarDiffersEn() {
        // en:柱名小写 + 汉字干支 + 带调拼音括注
        let pillars = PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar, day: Self.fixturePillar, hour: Self.fixturePillar)
        let response = Self.makeResponse(
            pillars: pillars,
            clockTimePillars: ["year": "甲子", "month": "甲子", "day": "甲子", "hour": "丁卯"])
        let notes = ChartHeaderView.solarAdjustNotes(response: response, language: .en)
        XCTAssertEqual(notes.count, 1)
        XCTAssertTrue(notes[0].contains("hour pillar"), "en 柱名小写: \(notes[0])")
        XCTAssertTrue(notes[0].contains("丁卯 (Dīng Mǎo)"), "拼音括注: \(notes[0])")
    }

    func testSolarAdjustNotesDayPillarAndDayMasterDiffers() {
        // 日柱不同且日干不同 → K1 + K2(zh 日主「乙木」vs「甲木」式对照)
        let pillars = PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar, day: Self.fixturePillar, hour: Self.fixturePillar)
        let response = Self.makeResponse(
            pillars: pillars,
            clockTimePillars: ["year": "甲子", "month": "甲子", "day": "乙丑", "hour": "甲子"])
        let notesZh = ChartHeaderView.solarAdjustNotes(response: response, language: .zh)
        XCTAssertEqual(notesZh.count, 2, "K1 + K2: \(notesZh)")
        XCTAssertTrue(notesZh[0].contains("日柱"))
        XCTAssertTrue(notesZh[1].contains("甲木"), "本盘日主: \(notesZh[1])")
        XCTAssertTrue(notesZh[1].contains("乙木"), "钟表口径日主: \(notesZh[1])")
        // en:丁火式「Ding Fire」(revealDayMasterDisplay 同款)
        let notesEn = ChartHeaderView.solarAdjustNotes(response: response, language: .en)
        XCTAssertEqual(notesEn.count, 2)
        XCTAssertTrue(notesEn[1].contains("Jia Wood"), "en 本盘日主: \(notesEn[1])")
        XCTAssertTrue(notesEn[1].contains("Yi Wood"), "en 钟表口径日主: \(notesEn[1])")
    }

    func testSolarAdjustNotesAllSameReturnsEmpty() {
        // 四柱全同 + 无 dst → 零说明(字段在但不渲染)
        let pillars = PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar, day: Self.fixturePillar, hour: Self.fixturePillar)
        let response = Self.makeResponse(
            pillars: pillars, clockTimePillars: Self.allSameClock)
        XCTAssertEqual(ChartHeaderView.solarAdjustNotes(response: response, language: .zh), [])
        XCTAssertEqual(ChartHeaderView.solarAdjustNotes(response: response, language: .en), [])
    }

    func testSolarAdjustNotesDstFlagsThreeLines() {
        // 三个 DST 码 → 三条;断言只做逻辑层(单旗单行 / 组合有序 / 互异)——
        // 译文值断言会跟 bundle 语言分叉假红(2026-09-23 教训),译文归
        // xcstrings 管,三语齐全由 review checkpoint 把关
        let pillars = PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar, day: Self.fixturePillar, hour: Self.fixturePillar)
        func oneFlag(_ flag: String) -> String {
            let r = Self.makeResponse(
                pillars: pillars, clockTimePillars: Self.allSameClock, dstFlags: [flag])
            let notes = ChartHeaderView.solarAdjustNotes(response: r, language: .zhHant)
            XCTAssertEqual(notes.count, 1, "单旗单行: \(flag)")
            return notes[0]
        }
        let a = oneFlag("dst_ambiguous")
        let b = oneFlag("dst_nonexistent")
        let c = oneFlag("dst_transition")
        // 未知码:留痕留白,不产行(后端值域关死,防御层)
        XCTAssertEqual(
            ChartHeaderView.solarAdjustNotes(
                response: Self.makeResponse(
                    pillars: pillars, clockTimePillars: Self.allSameClock,
                    dstFlags: ["dst_future"]),
                language: .zhHant).count, 0)
        // 组合:三条,顺序与后端稳定排序一致(a/b/c),互不相同
        let combined = Self.makeResponse(
            pillars: pillars, clockTimePillars: Self.allSameClock,
            dstFlags: ["dst_ambiguous", "dst_nonexistent", "dst_transition"])
        let notes = ChartHeaderView.solarAdjustNotes(response: combined, language: .zhHant)
        XCTAssertEqual(notes, [a, b, c], "组合有序:ambiguous → nonexistent → transition")
    }

    func testSolarAdjustNotesLegacyPayloadReturnsEmpty() {
        // 老 payload(clockTimePillars nil + dstFlags 空 + boundaryWarning 非 nil)
        // → notes 空,渲染走旧 boundaryWarning 分支(视图层分支条件是字段存在性)
        let pillars = PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar, day: Self.fixturePillar, hour: Self.fixturePillar)
        let legacy = BaziResponse(
            contentHash: "legacy",
            trueSolarTime: nil,
            trueSolarOffsetMinutes: -14.4,
            utcOffsetSeconds: 28800,
            pillars: pillars,
            mingGong: GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金"),
            shenGong: GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金"),
            taiYuan: GanZhiNaYinDTO(ganZhi: "甲子", nayin: "海中金"),
            elementBalance: ElementBalanceDTO(wood: 2, fire: 1, earth: 1, metal: 1, water: 3),
            favorableElements: [], unfavorableElements: [],
            dayMasterStrength: nil,
            tiaoshouApplied: false,
            xijiMethod: nil, patternHint: nil,
            shensha: [],
            luckPillars: [],
            currentLuckPillar: nil,
            currentYearPillar: nil, currentDayPillar: nil, currentHourPillar: nil,
            calcRuleSnapshot: CalcRuleSnapshotDTO(
                library: "lunar_python", sect: 1, ziHourRule: "zi_next_day",
                trueSolarLongitude: 116.4, trueSolarOffsetMinutes: -14.4, schemaVersion: 1),
            boundaryWarning: "真太阳时调整导致跨越边界:时辰",
            yearBranchZodiac: "Rat",
            yearBranchFriends: nil,
            yearBranchClash: nil)
        XCTAssertTrue(legacy.boundaryWarning != nil)
        XCTAssertNil(legacy.clockTimePillars)
        XCTAssertEqual(ChartHeaderView.solarAdjustNotes(response: legacy, language: .zh), [])
    }

    func testClockTimePillarsAndDstFlagsDecodeContract() throws {
        // T2 解码契约:生产走自定义 init(from:),memberwise 用例拦不住 CodingKeys
        // 拼写/类型错——错拼症状是新 payload 永远解 nil,对照说明静默消失回旧
        // 警告路径(2026-08-15「payload 加字段必 decodeIfPresent」教训同类)。
        // 夹具按形状用 hourUnknownResponseJSON(decode 不依赖 hour_known,
        // 语义一致性归 solarAdjustNotes 用例管):有 key 解出 / 缺 key → nil+[]
        let fullPillars: [String: Any] = [
            "year": Self.pillarJSON, "month": Self.pillarJSON,
            "day": Self.pillarJSON, "hour": Self.pillarJSON,
        ]
        // 新 payload:对照柱 + dst_flags(后端 _DST_FLAG_ORDER 稳定排序)
        var json = try JSONSerialization.jsonObject(
            with: Self.hourUnknownResponseJSON(pillars: fullPillars)) as? [String: Any]
        json?["clock_time_pillars"] = ["year": "甲子", "month": "甲子", "day": "甲子", "hour": "乙丑"]
        json?["dst_flags"] = ["dst_ambiguous", "dst_transition"]
        let newData = try JSONSerialization.data(withJSONObject: XCTUnwrap(json))
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: newData)
        XCTAssertEqual(decoded.clockTimePillars?["hour"], "乙丑", "snake_case key 必须解进 clockTimePillars")
        XCTAssertEqual(decoded.dstFlags, ["dst_ambiguous", "dst_transition"])

        // 老 payload(T1 之前):两 key 整体缺失 → nil / [],不 crash(decodeIfPresent)
        let legacyData = try Self.hourUnknownResponseJSON(pillars: fullPillars)
        let legacy = try APICoder.decoder.decode(BaziResponse.self, from: legacyData)
        XCTAssertNil(legacy.clockTimePillars)
        XCTAssertEqual(legacy.dstFlags, [])
    }

    func testDualPillarSourceFromHourUnknownPair() throws {
        // A 盘无时柱、B 盘四柱全:时柱行 ganA nil(留白)、ganB 有值;其余行两侧完整
        let a = Self.makeResponse(pillars: PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar,
            day: Self.fixturePillar, hour: nil
        ), hourKnown: false)
        let b = Self.makeResponse(pillars: PillarsDTO(
            year: Self.fixturePillar, month: Self.fixturePillar,
            day: Self.fixturePillar, hour: Self.fixturePillar
        ))
        let sources = DualPillarSource.from(a: a, b: b)

        XCTAssertEqual(sources.count, 4)
        let hourRow = try XCTUnwrap(sources.first { $0.position == L10n.Compatibility.dualHourPillar })
        XCTAssertNil(hourRow.ganA, "A 盘时柱未知 → ganA nil(渲染层留白)")
        XCTAssertNil(hourRow.nayinA)
        XCTAssertEqual(hourRow.ganB, "甲", "B 盘照常")
        let dayRow = try XCTUnwrap(sources.first { $0.position == L10n.Compatibility.dualDayPillar })
        XCTAssertEqual(dayRow.ganA, "甲")
        XCTAssertEqual(dayRow.ganB, "甲")
    }

    // MARK: - S05 时辰未知存档(birthSolarTime 回退出生日期锚点)

    func testUpsertHourUnknownArchivesWallClockBirthDate() throws {
        // 真太阳时 null → birthSolarTime 回退 request.birthDatetime 按出生地时区解析
        // (存档字段承载「出生日期」锚点,不存假精度真太阳时,也不存垃圾时间)
        let response = Self.makeResponse(
            pillars: PillarsDTO(year: Self.fixturePillar, month: Self.fixturePillar,
                                day: Self.fixturePillar, hour: nil),
            trueSolarTime: nil, hourKnown: false
        )
        let request = BaziCalculateRequest(
            birthDatetime: "1990-02-04T12:00:00",  // 立春日(节气边界)+ 12:00 占位
            timezone: "Asia/Shanghai",
            gender: "female", longitude: 116.4,
            latitude: nil, placeName: nil, geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        _ = try chartStore.upsert(response: response, request: request)

        let snapshot = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        let c = cal.dateComponents([.year, .month, .day, .hour], from: snapshot.birthSolarTime)
        XCTAssertEqual(c.year, 1990)
        XCTAssertEqual(c.month, 2)
        XCTAssertEqual(c.day, 4)
        XCTAssertEqual(c.hour, 12, "占位 12:00 钟面如实存档(日期锚点)")

        // payload 回读:hour_known=false + true_solar_time 缺省(decodeIfPresent)
        let decoded = try chartStore.decodeResponse(from: snapshot)
        XCTAssertFalse(decoded.isHourKnown)
        XCTAssertNil(decoded.trueSolarTime)
    }

    // MARK: - S08 生肖屏立春降级路径(D10 年柱歧义 → ZodiacRevealMode 降级不猜)
    //
    // 测试 target 无 ViewInspector:视图分支(ZodiacRevealView 降级态 vs 正常态、
    // Profile 头像三态)单一事实源在 `ZodiacRevealMode.resolve` /
    // `ZodiacAvatarMode.resolve` 纯函数,对齐 `PillarSlotModel` 范式;
    // Q7 完成态边界在 `CompleteOnceGate`(S08 从 view 内联 guard 提取为可测类型)。
    // 降级态 body 求值用 UIHostingController 渲染冒烟兜底 fatalError 路径。

    /// S08 夹具:在 hour_unknown 响应骨架上改写生肖系三 key + hour_known
    /// (三种业务情形共用同一骨架,只差生肖 key 与时柱)。
    private static func s08ResponseJSON(
        pillars: [String: Any],
        zodiac: Any,
        friends: Any,
        clash: Any,
        hourKnown: Bool
    ) throws -> Data {
        var json = try XCTUnwrap(
            JSONSerialization.jsonObject(with: Self.hourUnknownResponseJSON(
                pillars: pillars, includeZodiacKeys: false
            )) as? [String: Any]
        )
        json["year_branch_zodiac"] = zodiac
        json["year_branch_friends"] = friends
        json["year_branch_clash"] = clash
        var calcRule = try XCTUnwrap(json["calc_rule_snapshot"] as? [String: Any])
        calcRule["hour_known"] = hourKnown
        json["calc_rule_snapshot"] = calcRule
        return try JSONSerialization.data(withJSONObject: json)
    }

    func testS08RevealModeDegradesOnYearAmbiguousNull() throws {
        // 分支 1/3:立春交界日 + hour_known=false → S02 显式 null 全量(年柱 null +
        // 生肖系 null)→ 降级态。判据用 OnboardingView 传参的同一表达式
        // (`yearBranchZodiac ?? ""`),保证视图路由与测试断言同源。
        let data = try Self.hourUnknownResponseJSON(pillars: [
            "year": NSNull(), "month": Self.pillarJSON,
            "day": NSNull(), "hour": NSNull(),
        ])
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)

        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: decoded.yearBranchZodiac ?? ""),
                       .yearAmbiguous,
                       "zodiac null → 立春降级态(不展示生肖/人格/好朋友/需磨合)")
        XCTAssertFalse(decoded.isHourKnown)
        // 降级态无生肖内容来源:friends/clash null → 空数组/空串传参,chip 行无从渲染
        XCTAssertEqual(decoded.yearBranchFriends ?? [], [])
        XCTAssertEqual(decoded.yearBranchClash ?? "", "")
        // 有告知句:三 key 中英均已落 xcstrings,当前语言下解析非空
        XCTAssertFalse(L10n.Onboarding.revealYearAmbiguousNotice.isEmpty,
                       "降级态必须有如实告知句(立春交界 + 需时辰)")
        XCTAssertFalse(L10n.Onboarding.revealYearAmbiguousHint.isEmpty,
                       "降级态必须有补时辰轻提示(D7 被迫告知触点)")
        XCTAssertNotEqual(L10n.Onboarding.revealCTADegraded, L10n.Onboarding.revealCTA,
                          "降级态 CTA「继续」必须与正常态 CTA 区分(完成 onboarding 进 App)")
    }

    func testS08RevealModeFullWhenHourUnknownButYearDetermined() throws {
        // 分支 2/3:普通日 + hour_known=false(时柱 null)但年柱确定 → 后端照给生肖
        // (≈99.7% 时辰未知用户)→ 生肖屏照常「哇」时刻(正常路径零变化)。
        let data = try Self.s08ResponseJSON(
            pillars: [
                "year": Self.pillarJSON, "month": Self.pillarJSON,
                "day": Self.pillarJSON, "hour": NSNull(),
            ],
            zodiac: "Rat", friends: ["Ox", "Dragon", "Monkey"], clash: "Horse",
            hourKnown: false
        )
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)

        XCTAssertNil(decoded.pillars.hour, "前置:时辰未知 → 时柱 null")
        XCTAssertFalse(decoded.isHourKnown)
        XCTAssertEqual(decoded.yearBranchZodiac, "Rat", "年柱确定 → 生肖照给(不歧义)")
        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: decoded.yearBranchZodiac ?? ""),
                       .full,
                       "无时辰但年柱确定 → 生肖屏照常(好朋友/需磨合照常)")
    }

    func testS08RevealModeFullForHourKnownLichunDay() throws {
        // 分支 3/3:立春交界日 + hour_known=true → 时辰可判侧,后端恒给生肖
        // → 完全现状行为(四柱全 + 生肖照给,与 S08 之前逐字段一致)。
        let data = try Self.s08ResponseJSON(
            pillars: [
                "year": Self.pillarJSON, "month": Self.pillarJSON,
                "day": Self.pillarJSON, "hour": Self.pillarJSON,
            ],
            zodiac: "Snake", friends: ["Ox", "Rooster"], clash: "Pig",
            hourKnown: true
        )
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)

        XCTAssertEqual(decoded.pillars.hour?.ganZhi, "甲子", "前置:有时辰 → 四柱全")
        XCTAssertTrue(decoded.isHourKnown)
        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: decoded.yearBranchZodiac ?? ""),
                       .full,
                       "有时辰用户(含立春日)生肖屏完全现状行为")
    }

    func testS08RevealModeResolveKnownZodiacsFullAndUnknownNeverFull() {
        // resolve 边界:12 生肖全部 → full;nil/空串/未知名 → yearAmbiguous
        // (未知名不进 full 态是安全不变量:full 态直接调 personalityText/animalChar,
        // 未知值 fatalError,降级态必须先拦)。未知串 → 降级 = 不猜也不 crash。
        let allZodiacs = ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
                          "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]
        for zodiac in allZodiacs {
            XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: zodiac), .full, "\(zodiac) → full")
        }
        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: nil), .yearAmbiguous)
        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: ""), .yearAmbiguous,
                       "OnboardingView 对 null 的传参是空串 → 必须降级")
        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: "Unicorn"), .yearAmbiguous,
                       "表外生肖名 → 降级不猜，绝不进 full 触发 fatalError")
    }

    func testS08AvatarModeThreeStates() {
        // Profile 命主卡/账号头像三态(纯函数判定,不 crash 不猜):
        // hidden = 无命盘/decode 失败;inkDot = 有盘但年柱歧义 → 通用墨点;
        // zodiac = 正常生肖印章图。
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: false, zodiac: nil), .hidden)
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: false, zodiac: "Rat"), .hidden,
                       "无命盘 → 不因生肖字段残值复活头像(头像位留空)")
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: true, zodiac: nil), .inkDot,
                       "立春歧义 → 墨点(不猜属相，命主卡不再整体隐藏)")
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: true, zodiac: ""), .inkDot)
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: true, zodiac: "Unicorn"), .inkDot,
                       "表外名 → 墨点，不拼 asset 名猜图")
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: true, zodiac: "Rat"),
                       .zodiac("Zodiac_Rat"), "正常态 asset 名拼接(与 ZodiacRevealView 同族)")
    }

    func testS08ProfileInkDotSurvivesArchiveRoundtrip() throws {
        // Profile 降级数据链:立春歧义响应 → upsert 存档 → 回读 payload,
        // 生肖必须仍为 nil(存档往返不得经 legacy 年支兜底把 null 洗成猜测生肖——
        // 年柱同 null,兜底不可达),resolve → inkDot(墨点表达,不 crash 不猜)。
        let data = try Self.hourUnknownResponseJSON(pillars: [
            "year": NSNull(), "month": Self.pillarJSON,
            "day": NSNull(), "hour": NSNull(),
        ])
        let response = try APICoder.decoder.decode(BaziResponse.self, from: data)
        let request = BaziCalculateRequest(
            birthDatetime: "1990-02-04T12:00:00",  // 立春日 + 12:00 占位
            timezone: "Asia/Shanghai",
            gender: "female", longitude: 116.4,
            latitude: nil, placeName: nil, geonameId: nil,
            ziHourRule: "zi_next_day"
        )
        _ = try chartStore.upsert(response: response, request: request)

        let snapshot = try XCTUnwrap(chartStore.get(contentHash: response.contentHash))
        let decoded = try chartStore.decodeResponse(from: snapshot)
        XCTAssertNil(decoded.yearBranchZodiac,
                     "存档往返后歧义 null 必须保持 nil(兜底只对「缺 key 且年支在」生效)")
        XCTAssertEqual(ZodiacAvatarMode.resolve(hasChart: true, zodiac: decoded.yearBranchZodiac),
                       .inkDot,
                       "Profile 对 zodiac=null → 通用墨点(不猜不 crash)")
    }

    func testS08CompleteOnceGateSingleShot() {
        // Q7 状态边界:降级态 CTA「继续」与正常态 CTA 走同一闸门——
        // 首次点击放行 onComplete,重渲染/重复点击不再触发(不因降级态重复触发)。
        var gate = CompleteOnceGate()
        var fired = 0
        XCTAssertTrue(gate.fire { fired += 1 }, "首次放行返回 true")
        XCTAssertEqual(fired, 1)
        XCTAssertFalse(gate.fire { fired += 1 }, "已落闩 → 拦截返回 false")
        XCTAssertFalse(gate.fire { fired += 1 })
        XCTAssertEqual(fired, 1, "onComplete 恰好触发一次(hasSeenOnboarding 不重复置位)")
        XCTAssertTrue(gate.hasTriggered, "落闩状态可读(断言/日志用)")
    }

    func testS08ZodiacKeysOmittedWithNullYearPillarDecodesAsNil() throws {
        // S08 往返缺口回归:生肖 key 缺失 + 年柱 null(encodeIfPresent 存档往返产物)
        // → 三字段解为 nil(年柱歧义透传,不猜),**不抛错**——否则立春歧义盘存档后
        // Profile/深度解析回读全部 decode 失败(修复前该形状抛 dataCorrupted)。
        let data = try Self.hourUnknownResponseJSON(pillars: [
            "year": NSNull(), "month": Self.pillarJSON,
            "day": NSNull(), "hour": NSNull(),
        ], includeZodiacKeys: false)
        let decoded = try APICoder.decoder.decode(BaziResponse.self, from: data)
        XCTAssertNil(decoded.yearBranchZodiac)
        XCTAssertNil(decoded.yearBranchFriends)
        XCTAssertNil(decoded.yearBranchClash)
        XCTAssertEqual(ZodiacRevealMode.resolve(zodiac: decoded.yearBranchZodiac ?? ""),
                       .yearAmbiguous)
    }

    func testS08ZodiacKeysMissingWithUnknownYearZhiStillThrows() throws {
        // 真 corruption 仍显式抛错:年柱在但年支不在兜底表(非法地支),
        // 不静默给 nil 掩盖(CLAUDE.md 错误显式传播)。
        var pillar = Self.pillarJSON
        pillar["zhi"] = "奇"  // 表外地支
        let data = try Self.hourUnknownResponseJSON(pillars: [
            "year": pillar, "month": Self.pillarJSON,
            "day": Self.pillarJSON, "hour": Self.pillarJSON,
        ], includeZodiacKeys: false)
        XCTAssertThrowsError(try APICoder.decoder.decode(BaziResponse.self, from: data)) { error in
            XCTAssertTrue(error is DecodingError, "兜底不可达 = 显式 DecodingError，实际: \(error)")
        }
    }

    func testS08DegradedRevealViewRendersWithoutCrash() {
        // 渲染冒烟:zodiac 空串 → 降级分支 body 求值不触发 fatalError
        // (animalChar/personalityText 对未知值 fatalError,降级态必须根本不走不到;
        // 正常态渲染已有主路径兜底,此处只兜 S08 新增分支)。
        let vc = UIHostingController(rootView: ZodiacRevealView(
            zodiac: "",
            yearPillar: "—",
            title: "",
            yearLine: nil,
            friendZodiacs: [],
            clashZodiac: "",
            onComplete: {}
        ))
        let size = vc.view.sizeThatFits(CGSize(width: 390, height: 844))
        XCTAssertGreaterThan(size.height, 0, "降级态 body 求值须产出可布局内容(不 crash)")
    }

    func testS08InkDotAvatarEnsoRenderSmoke() {
        // 墨点头像渲染冒烟:inkDot 态用 EnsoView(恒静态,不依赖 onAppear)。
        let vc = UIHostingController(rootView: EnsoView(size: 64))
        let size = vc.view.sizeThatFits(CGSize(width: 100, height: 100))
        XCTAssertGreaterThan(size.height, 0, "EnsoView 静态渲染须可布局(不 crash)")
    }

    // MARK: - 自动起链(2026-09-08:排盘成功即自动开始,推翻 08-01「β 点击触发」)

    /// 轮询等待 VM 异步 Task 落定(calculate/hydrate/chain 都是 Task;
    /// 对齐 DailyFortuneHourUnknownGateTests.waitForState 范式)。
    private func waitUntil(
        timeout: TimeInterval = 8,
        _ condition: () -> Bool
    ) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if condition() { return true }
            try? await Task.sleep(nanoseconds: 30_000_000)
        }
        return condition()
    }

    func testCalculateSuccessAutoStartsChain() async throws {
        // 排盘成功 → 自动起链:免费盘 M0/M1 生成完成、M2-M7 付费锁
        // (locked 优先于 M4/M5 needsInput:未付费先引导解锁)、链落定
        filledForm()
        vm.calculate()

        let settled = await waitUntil(timeout: 12) {
            self.vm.moduleStates[.m0]?.isOk == true
                && self.vm.moduleStates[.m1]?.isOk == true
                && self.vm.moduleStates[.m2] == .locked
                && self.vm.moduleStates[.m4] == .locked
                && !self.vm.isChainRunning
        }
        XCTAssertTrue(settled, """
        排盘成功必须自动起链并跑完免费链。实际:\(vm.moduleStates) \
        isChainRunning=\(vm.isChainRunning) state=\(vm.state)
        """)
    }

    func testGenerateV1AllModulesIdempotentWhileChainRunning() async throws {
        // 链在跑时再调全链入口:幂等守卫必须拦下(同步 reset 会把 M0 打回 .pending)
        filledForm()
        vm.calculate()

        let fetching = await waitUntil { self.vm.moduleStates[.m0] == .fetching }
        XCTAssertTrue(fetching, "自动起链后 M0 应进入 fetching 窗口，实际:\(String(describing: vm.moduleStates[.m0]))")

        vm.generateV1AllModules()

        XCTAssertEqual(vm.moduleStates[.m0], .fetching, "幂等守卫未生效:链在跑时被 reset 回 .pending")
        XCTAssertTrue(vm.isChainRunning, "幂等守卫不应误清链标志")
    }

    func testChainRunningClearsAfterChainFinishes() async throws {
        // 链生命周期:起链置 true → 免费链完成自动复位(横幅据此隐藏)
        filledForm()
        vm.calculate()

        let started = await waitUntil { self.vm.isChainRunning }
        XCTAssertTrue(started, "排盘成功后链必须起跑(标志置 true)")

        let finished = await waitUntil(timeout: 12) {
            !self.vm.isChainRunning && self.vm.moduleStates[.m1]?.isOk == true
        }
        XCTAssertTrue(finished, "链完成后标志必须复位，实际 isChainRunning=\(vm.isChainRunning) m1=\(String(describing: vm.moduleStates[.m1]))")
    }

    // MARK: - 排盘等待页可收起(2026-09-08:收起回表单 + 横幅,排盘后台继续)

    func testIsCalculatingTracksStateTransitions() async throws {
        // 收起态 CTA 置灰 / 横幅显隐的判定源:提交瞬间 true,成功落定 false
        filledForm()
        XCTAssertFalse(vm.isCalculating)
        vm.calculate()
        XCTAssertTrue(vm.isCalculating, "提交后立即进入排盘中(收起态 CTA 置灰依据)")
        let settled = await waitUntil(timeout: 12) {
            if case .ready = self.vm.state { return true }
            return false
        }
        XCTAssertTrue(settled, "排盘必须成功落 ready(mock 链路)，实际: \(vm.state)")
        XCTAssertFalse(vm.isCalculating, "落 ready 后排盘中判定必须翻 false")
    }

    func testCancelCalculationResetsToEmptyAndLateResultDoesNotOverride() async throws {
        // 横幅「×」取消:state 同步复位 .empty(CTA 恢复);被取消任务即使稍后
        // 返回(mock 的 try? sleep 吞取消照常回响应)也不得把 .empty 翻回
        // .ready——否则用户取消后界面突然自己跳生肖屏。
        filledForm()
        vm.calculate()
        XCTAssertTrue(vm.isCalculating)
        vm.cancelCalculation()
        XCTAssertEqual(vm.state, .empty, "取消必须同步复位表单态")
        XCTAssertFalse(vm.isCalculating)

        try await Task.sleep(nanoseconds: 1_200_000_000)
        XCTAssertEqual(vm.state, .empty, "迟到结果不得覆盖取消后的 .empty，实际: \(vm.state)")

        // 取消守卫(orchestrator checkCancellation):用户取消 → 不落档。
        // 本用例容器为新建,取消路径存了任何 ChartSnapshot = 守卫失效。
        let archived = try container.mainContext.fetch(FetchDescriptor<ChartSnapshot>())
        XCTAssertTrue(archived.isEmpty, "取消排盘不得落档，实际存了 \(archived.count) 张")
    }

    func testCancelCalculationPreservesFormInput() async throws {
        // 取消 ≠ reset:表单输入保留(输错一个字取消改完就能再发;reset 才整页重来)
        filledForm()
        vm.alias = "取消保留"
        vm.calculate()
        vm.cancelCalculation()
        XCTAssertEqual(vm.state, .empty)
        XCTAssertEqual(vm.alias, "取消保留", "取消不得清表单输入(reset 语义)")
        XCTAssertNotNil(vm.birthDate, "已选日期保留")
        XCTAssertNotNil(vm.selectedPlace, "已选出生地保留")
    }

    func testRecalculateAfterCancelSucceeds() async throws {
        // 核心承诺端到端:「取消 → 改输入 → 再发」必须畅通——取消只取消在飞
        // 请求,不得让 calculateTask/状态复位阻碍新排盘;取消的那次不落档,
        // 再发的那次恰好落 1 张(验取消守卫不误伤新任务)。
        filledForm()
        vm.calculate()
        XCTAssertTrue(vm.isCalculating)
        vm.cancelCalculation()

        vm.calculate()  // 再发(表单未变,mock 同输入)
        let settled = await waitUntil(timeout: 12) {
            if case .ready = self.vm.state { return true }
            return false
        }
        XCTAssertTrue(settled, "取消后再提交必须成功落 ready，实际: \(vm.state)")

        // 等取消的旧任务彻底收尾(mock sleep 吞取消后会迟到苏醒)再数档,
        // 避免旧任务在断言窗口外落档造成 flaky 计数。
        try await Task.sleep(nanoseconds: 1_200_000_000)
        let archived = try container.mainContext.fetch(FetchDescriptor<ChartSnapshot>())
        XCTAssertEqual(archived.count, 1, "取消的不落档、再发的恰落 1 张，实际 \(archived.count) 张")
    }

    func testCancelCalculationNoopWhenNotCalculating() {
        // guard:非排盘中调用(防御,理论不可达)不误动状态
        XCTAssertEqual(vm.state, .empty)
        vm.cancelCalculation()
        XCTAssertEqual(vm.state, .empty, "非排盘中取消必须是 no-op")
    }

    func testChartCalculatingBannerRenderSmoke() {
        // 收起态横幅渲染冒烟(对齐 S08 降级 reveal 冒烟范式:body 求值不 crash)
        let vc = UIHostingController(rootView: ChartCalculatingBanner(onExpand: {}, onCancel: {}))
        let size = vc.view.sizeThatFits(CGSize(width: 390, height: 200))
        XCTAssertGreaterThan(size.height, 0, "横幅 body 求值须产出可布局内容")
        XCTAssertGreaterThan(size.width, 0)
    }

    // MARK: - 阅读页换章从头读(2026-12-26)

    func testReadingNextChapterStartsAtTop() throws {
        // 第一章读到末尾 → 点「下一章」→ 第二章须从头开始。按真实 App 的路径驱动:
        // NavigationStack + `path = [target]`(DeepAnalysisView.onNavigate 同一写法)。
        // 2026-12-28 改:原写法直接换 `host.rootView`,实测 UIHostingController 不会把新内容
        // 挂进 UIKit 层(contentSize 原样不变、新建的 representable 不进窗口),测不到东西。
        let longText = Array(repeating: "这一段用来把正文撑到超过一屏。", count: 80)
            .joined(separator: "\n")
        vm.moduleStates[.m0] = .ok(text: longText, cached: true)
        vm.moduleStates[.m1] = .ok(text: longText, cached: true)
        @Bindable var model = ReadingPathModel()
        let root = NavigationStack(path: $model.path) {
            Color.clear
                .navigationDestination(for: ModuleID.self) { module in
                    self.readingView(module: module)
                }
        }
        let host = UIHostingController(rootView: root)
        let window = UIWindow(frame: CGRect(x: 0, y: 0, width: 393, height: 852))
        window.rootViewController = host
        window.makeKeyAndVisible()
        defer { window.isHidden = true }
        model.path = [.m0]
        settleLayout(host)

        let first = try XCTUnwrap(Self.firstScrollView(in: host.view), "第一章须有滚动区")
        let firstTop = -first.adjustedContentInset.top
        let firstEnd = first.contentSize.height + first.adjustedContentInset.bottom
            - first.bounds.height
        XCTAssertGreaterThan(firstEnd, firstTop + 200, "夹具正文须超过一屏,否则本用例测不到东西")
        first.setContentOffset(CGPoint(x: 0, y: firstEnd), animated: false)
        settleLayout(host)
        XCTAssertEqual(first.contentOffset.y, firstEnd, accuracy: 1, "前提:第一章已滚到末尾")

        model.path = [.m1]
        settleLayout(host)

        // 换 path 后旧的那一页在导航容器的视图层级里还会留一会儿(UINavigationController 的
        // 过场;2026-12-28 实测两页并存),深度优先找到的第一个滚动区是它——要断言的是**新**
        // 那一页:取最后一个。旧页若已被回收就只剩一个,取到的是同一页。
        let scrolls = Self.allScrollViews(in: host.view)
        let second = try XCTUnwrap(scrolls.last, "第二章须有滚动区")
        XCTAssertEqual(
            second.contentOffset.y, -second.adjustedContentInset.top, accuracy: 1,
            "换章后须停在最上面,不能沿用上一章的滚动位置")
    }

    /// 导航路径盒子(`NavigationStack(path:)` 要 Binding,测试里用 Observable 持有)。
    @Observable
    final class ReadingPathModel {
        var path: [ModuleID] = []
    }

    private func readingView(module: ModuleID) -> ChapterReadingView {
        ChapterReadingView(
            vm: vm,
            module: module,
            response: Self.makeResponse(pillars: PillarsDTO(
                year: Self.fixturePillar, month: Self.fixturePillar,
                day: Self.fixturePillar, hour: Self.fixturePillar)),
            onShowPaywall: {},
            onNavigate: { _ in },
            onRecalculateChart: {}
        )
    }

    /// 让 SwiftUI 把状态变化落到 UIKit 层级上。
    private func settleLayout(_ host: UIViewController) {
        host.view.layoutIfNeeded()
        RunLoop.current.run(until: Date().addingTimeInterval(0.3))
        host.view.layoutIfNeeded()
    }

    private static func allScrollViews(in view: UIView) -> [UIScrollView] {
        var found: [UIScrollView] = []
        if let scrollView = view as? UIScrollView { found.append(scrollView) }
        for subview in view.subviews { found += allScrollViews(in: subview) }
        return found
    }

    private static func firstScrollView(in view: UIView) -> UIScrollView? {
        if let scrollView = view as? UIScrollView { return scrollView }
        for subview in view.subviews {
            if let found = firstScrollView(in: subview) { return found }
        }
        return nil
    }
}

// MARK: - T15 当地时制行(localTimeRuleText 纯函数,2026-11-23)

extension DeepAnalysisViewModelFormTests {
    func testLocalTimeRuleNewYorkSummerDST() {
        // 纽约 1990-07-15 10:00 当地 → UTC−4 · 夏令时
        let tz = TimeZone(identifier: "America/New_York")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = tz
        let date = cal.date(from: DateComponents(year: 1990, month: 7, day: 15, hour: 10))!
        let text = DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: tz, hourKnown: true)
        XCTAssertTrue(text.unicodeScalars.contains(UnicodeScalar(0x2212)!), "负号须为 U+2212:\(text)")
        XCTAssertTrue(text.contains("UTC\u{2212}4"), "整点负偏移不带分钟:\(text)")
        XCTAssertTrue(text.contains("夏令时"), text)
        // dst/std 译文走 bundle(不设 language 参数,见 VM 注释)——
        // 结构断言:带分隔符的完整形态而非裸偏移
        XCTAssertTrue(text.contains(" · "), text)
    }

    func testLocalTimeRuleNewYorkWinterSTD() {
        // 纽约 1990-01-15 → UTC−5 · 标准时间
        let tz = TimeZone(identifier: "America/New_York")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = tz
        let date = cal.date(from: DateComponents(year: 1990, month: 1, day: 15, hour: 10))!
        let text = DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: tz, hourKnown: true)
        XCTAssertTrue(text.contains("UTC\u{2212}5"), text)
        XCTAssertTrue(text.contains("标准时间"), text)
    }

    func testLocalTimeRuleShanghai1988ChinaDST() {
        // 上海 1988-07-15(中国 1986-91 夏令时)→ UTC+9 · 夏令时
        let tz = TimeZone(identifier: "Asia/Shanghai")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = tz
        let date = cal.date(from: DateComponents(year: 1988, month: 7, day: 15, hour: 10))!
        let text = DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: tz, hourKnown: true)
        XCTAssertTrue(text.contains("UTC+9"), text)
        XCTAssertTrue(text.contains("夏令时"), text)
    }

    func testLocalTimeRuleKolkataHalfHour() {
        // 加尔各答 → UTC+5:30(半点带分钟)
        let tz = TimeZone(identifier: "Asia/Kolkata")!
        let date = Date(timeIntervalSince1970: 600_000_000)
        let text = DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: tz, hourKnown: true)
        XCTAssertTrue(text.contains("UTC+5:30"), text)
    }

    func testLocalTimeRuleStJohnsNegativeHalfHour() {
        // 负半点偏移专项(T15 review):St_Johns 1988-01-15 标准时间 −3:30。
        // Swift `/` 向零截断 → hours=-3、minutes=30 → UTC−3:30;
        // 若被重构成 floor 语义会得 −4:30,本用例拦截
        let tz = TimeZone(identifier: "America/St_Johns")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = tz
        let date = cal.date(from: DateComponents(year: 1988, month: 1, day: 15, hour: 10))!
        let text = DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: tz, hourKnown: true)
        XCTAssertTrue(text.contains("UTC\u{2212}3:30"), "负半点:符号在小时、分钟按绝对值:\(text)")
        XCTAssertTrue(text.contains("标准时间"), text)
    }

    func testLocalTimeRuleHourUnknownOffsetOnly() {
        // 时辰未知 → 只有偏移,不声称夏令时与否
        let tz = TimeZone(identifier: "America/New_York")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = tz
        let date = cal.date(from: DateComponents(year: 1990, month: 7, day: 15, hour: 12))!
        let text = DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: tz, hourKnown: false)
        XCTAssertTrue(text.hasPrefix("UTC"), text)
        XCTAssertTrue(text.contains("UTC\u{2212}4"), text)
        XCTAssertFalse(text.contains("夏令时"), text)
        XCTAssertFalse(text.contains("标准"), text)
    }

    func testCombinedBirthDateForDisplay() {
        // 日期已选 → 合成时刻(与提交口径一致);未选 → nil。
        // 同文件 extension 可见类内 private vm(Swift 4 起),复用 setUp 脚手架
        vm.birthDate = Date(timeIntervalSince1970: 600_000_000)
        XCTAssertNotNil(vm.combinedBirthDateForDisplay)
        vm.birthDate = nil
        XCTAssertNil(vm.combinedBirthDateForDisplay)
    }
}

// MARK: - T16 排盘等待文案(LoadingStage,2026-11-23)

extension DeepAnalysisViewModelFormTests {
    func testLoadingStageChartSolarByHourKnown() {
        // 已知时辰 → 真太阳时文案;时辰未知 → 原「排盘」文案(bundle 结构断言:
        // 两态不等即证分流;恒等文案下退化为弱断言——当前两文案确实不同)。
        // 裸 key 断言:String(localized:) 缺 key 时回退返回 key 本身,不加这条
        // 则「xcstrings 漏录/键名笔误」在两条断言下仍全绿(语言无关,任意 host 语言成立)
        let known = LoadingStage.calculatingChart(hourKnown: true).text
        let unknown = LoadingStage.calculatingChart(hourKnown: false).text
        XCTAssertNotEqual(known, unknown, "两态文案应分流")
        XCTAssertFalse(known.isEmpty)
        XCTAssertFalse(unknown.isEmpty)
        XCTAssertNotEqual(known, "chartcalc.stage.chartSolar", "key 应在 catalog 解析,不得回退裸 key")
        XCTAssertNotEqual(unknown, "chartcalc.stage.chart", "key 应在 catalog 解析,不得回退裸 key")
        // Equatable:同 case 同关联值相等;不同关联值不等(状态机安全前提)
        XCTAssertEqual(
            LoadingStage.calculatingChart(hourKnown: true),
            LoadingStage.calculatingChart(hourKnown: true))
        XCTAssertNotEqual(
            LoadingStage.calculatingChart(hourKnown: true),
            LoadingStage.calculatingChart(hourKnown: false))
    }
}
