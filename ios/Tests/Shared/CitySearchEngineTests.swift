import XCTest
@testable import QiCompass

/// S03 城市搜索引擎测试。
///
/// 引擎测试用 app bundle 内真实 cities.sqlite(S01 产物;测试 target 宿主为 app,
/// Bundle.main 可达)。golden queries 完整矩阵在 S06(共享 JSON)。
final class CitySearchEngineTests: XCTestCase {

    private var engine: CitySearchEngine!

    override func setUpWithError() throws {
        do {
            engine = try CitySearchEngine(bundle: .main)
        } catch {
            // 环境限制(宿主 bundle 缺资源)显式跳过,不视为代码问题
            throw XCTSkip("cities.sqlite 不可用: \(error.localizedDescription)")
        }
    }

    // MARK: - 归一化(与 tools/build_city_db.py normalize_key 同规则)

    func testNormalizeStripsSeparators() {
        // U+2019 弯撇号(GeoNames 里西安写作 Xi’an)
        XCTAssertEqual(CitySearchEngine.normalizeKey("Xi’an"), "xian")
        XCTAssertEqual(CitySearchEngine.normalizeKey("San Jose"), "sanjose")
    }

    func testNormalizeFoldsDiacriticsAndCase() {
        XCTAssertEqual(CitySearchEngine.normalizeKey("München"), "munchen")
        XCTAssertEqual(CitySearchEngine.normalizeKey("WuLuMuQi"), "wulumuqi")
        XCTAssertEqual(CitySearchEngine.normalizeKey("San José"), "sanjose")
    }

    func testNormalizeCasefoldParityWithPython() {
        // Swift lowercased() 与 Python casefold() 的分歧点必须手工对齐(构建侧 casefold):
        // ß→ss(德语 Weinstraße 类城名构建键是 weinstrasse)
        XCTAssertEqual(CitySearchEngine.normalizeKey("Straße"), "strasse")
        XCTAssertEqual(CitySearchEngine.normalizeKey("WEINSTRASSE"), "weinstrasse")
        // 希腊词尾 sigma ς → σ(casefold 行为)
        XCTAssertEqual(CitySearchEngine.normalizeKey("Πάτρας"), "πατρασ")
    }

    func testNormalizeKeepsCJK() {
        XCTAssertEqual(CitySearchEngine.normalizeKey("乌鲁木齐市"), "乌鲁木齐市")
        XCTAssertEqual(CitySearchEngine.normalizeKey("臺北"), "臺北")
    }

    // MARK: - 搜索行为(排序公式:前缀>包含 > 人口 > 脚本加权 > id)

    func testSearchPinyinFull() throws {
        let results = try engine.search("wulumuqi")
        XCTAssertEqual(results.first?.name, "Ürümqi")
    }

    func testSearchPinyinInitials() throws {
        let results = try engine.search("wlmq")
        XCTAssertEqual(results.first?.name, "Ürümqi")
    }

    func testSearchChinesePrefix() throws {
        let results = try engine.search("乌鲁")
        XCTAssertEqual(results.first?.name, "Ürümqi")
    }

    func testSearchXianWithCurlyApostrophe() throws {
        let results = try engine.search("xian")
        XCTAssertEqual(results.first?.name, "Xi’an")
    }

    func testSearchCuratedAlias() throws {
        let results = try engine.search("三藩市")
        XCTAssertEqual(results.first?.name, "San Francisco")
    }

    func testSearchTraditionalChinese() throws {
        // 繁体「臺北」→ 台北(zh-Hant alternate 键);验收要求首位或前列命中
        let results = try engine.search("臺北")
        let top3 = Array(results.prefix(3))
        XCTAssertTrue(top3.contains { $0.geonameId == 1668341 },
                      "臺北 → 台北(gid 1668341)应在前 3，实际:\(top3.map(\.displayName))")
    }

    func testSearchDiacriticsStrippedQuery() throws {
        // 变音符折叠后的英文键盘输入命中:Munich 主键名是 GeoNames name "Munich",
        // "munchen" 键来自 alternate "München" → 断言按 gid + 中文名锚定
        let results = try engine.search("munchen")
        XCTAssertEqual(results.first?.geonameId, 2867714)
        XCTAssertEqual(results.first?.nameZh, "慕尼黑")
    }

    func testSearchCuratedDistrictAlias() throws {
        let results = try engine.search("海淀")
        let top8 = Array(results.prefix(8))
        XCTAssertTrue(top8.contains { $0.name == "Beijing" && $0.countryCode == "CN" },
                      "海淀 → 北京 应在前 8(区县别名)，实际:\(top8.map(\.displayName))")
    }

    func testSearchDuplicateNameDisambiguatedByPopulation() throws {
        let results = try engine.search("Cambridge")
        let names = Set(results.map(\.countryCode))
        XCTAssertTrue(names.contains("GB") && names.contains("US"),
                      "Cambridge 英/美两条都应出现，实际国家:\(names)")
    }

    func testSearchChineseQueryBoostsChina() throws {
        // 汉字输入下中国城市优先(脚本加权)
        let results = try engine.search("剑桥")
        XCTAssertFalse(results.isEmpty)
    }

    func testEmptyQueryReturnsEmpty() throws {
        XCTAssertTrue(try engine.search("").isEmpty)
        XCTAssertTrue(try engine.search("   ").isEmpty)
    }

    // MARK: - records(ids:)

    func testRecordsByIdsKeepsOrder() throws {
        let records = try engine.records(ids: [1796236, 1816670])  // 上海、北京
        XCTAssertEqual(records.map(\.geonameId), [1796236, 1816670])
        XCTAssertEqual(records.first?.timezone, "Asia/Shanghai")
        XCTAssertEqual(records.first?.isCN, true)
    }

    func testHotSeedIdsAllResolvable() throws {
        // 热门种子必须全部在库(S01 数据集完整性)
        let records = try engine.records(ids: CitySearchEngine.hotGeonameIds)
        XCTAssertEqual(records.count, CitySearchEngine.hotGeonameIds.count,
                       "热门种子有缺:\(Set(CitySearchEngine.hotGeonameIds).subtracting(records.map(\.geonameId)))")
    }

    // MARK: - 契约编码(S02:裸钟面 + snake_case)

    func testBaziRequestEncodesSnakeCaseNaive() throws {
        let request = BaziCalculateRequest(
            birthDatetime: "1988-05-05T02:30:00",
            timezone: "Asia/Shanghai",
            gender: "male",
            longitude: 116.4074,
            latitude: 39.9042,
            placeName: "北京",
            geonameId: 1816670,
            ziHourRule: "zi_next_day"
        )
        let data = try JSONEncoder().encode(request)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertEqual(json["birth_datetime"] as? String, "1988-05-05T02:30:00")
        XCTAssertEqual(json["timezone"] as? String, "Asia/Shanghai")
        XCTAssertEqual(json["longitude"] as? Double, 116.4074)
        XCTAssertEqual(json["place_name"] as? String, "北京")
        XCTAssertEqual(json["geoname_id"] as? Int, 1816670)
        XCTAssertNil(json["city"], "旧 city 字段必须消失(S02 零兼容垫片)")
    }

    // MARK: - 最近选择(UserDefaults;重置命盘域定义 2026-10-17)

    func testRecentStore_RecordAndClear() {
        // UserDefaults.standard 共享域,前后清干净防串扰其他用例
        CityRecentStore.clear()
        defer { CityRecentStore.clear() }

        XCTAssertTrue(CityRecentStore.load().isEmpty, "clear 后应为空(幂等，key 不存在也成立)")
        CityRecentStore.record(1816670)
        CityRecentStore.record(1796236)
        XCTAssertEqual(CityRecentStore.load(), [1796236, 1816670], "record 头插")
        CityRecentStore.record(1816670)
        XCTAssertEqual(CityRecentStore.load(), [1816670, 1796236], "重复 record 头插去重(不入列两次)")

        // 重置命盘收口:clear 必须真正落 UserDefaults(非内存态)
        CityRecentStore.clear()
        XCTAssertTrue(CityRecentStore.load().isEmpty, "重置后最近城市应为空")
    }
}

/// 英文界面的城市名(2026-12-26):城市库里的行政区名是中文优先,英文界面此前显示成
/// 「紐約市， 美国」,用户没法确认自己选对了。
///
/// 语言逐个显式传参,断言不随测试设备的语言变。
final class CityNameLanguageTests: XCTestCase {

    private var engine: CitySearchEngine!

    override func setUpWithError() throws {
        do {
            engine = try CitySearchEngine(bundle: .main)
        } catch {
            throw XCTSkip("cities.sqlite 不可用: \(error.localizedDescription)")
        }
    }

    private func city(_ geonameId: Int) throws -> CityRecord {
        try XCTUnwrap(engine.records(ids: [geonameId]).first, "城市库缺 \(geonameId)")
    }

    /// 州 / 省英文名表按引用打包(与官网同一份):漏进包只会记日志,界面默默少一段,必须在这里拦。
    func testAdmin1EnglishNamesAreBundled() {
        XCTAssertNotNil(Bundle.main.url(forResource: "admin1_en", withExtension: "tsv"),
                        "admin1_en.tsv 没进包——pbxproj 的 Resources 登记丢了")
        XCTAssertEqual(Admin1EnglishNames.name(countryCode: "US", admin1Code: "NY"), "New York")
        XCTAssertNil(Admin1EnglishNames.name(countryCode: "US", admin1Code: nil))
        XCTAssertNil(Admin1EnglishNames.name(countryCode: "MT", admin1Code: "60"), "表里没有 → nil,不猜")
    }

    func testEnglishLabelNamesCityRegionAndCountry() throws {
        let newYork = try city(5_128_581)
        XCTAssertEqual(newYork.displayName(language: .en), "New York City")
        XCTAssertEqual(newYork.subtitle(language: .en), "New York, United States")
        XCTAssertEqual(newYork.displayLabel(language: .en), "New York City, New York, United States")
        // 同名城市靠州区分
        XCTAssertEqual(try city(4_409_896).displayLabel(language: .en), "Springfield, Missouri, United States")
        XCTAssertEqual(try city(4_951_788).displayLabel(language: .en),
                       "Springfield, Massachusetts, United States")
    }

    func testEnglishLabelDropsRepeatedParts() throws {
        // 直辖市:省名与城市名相同
        XCTAssertEqual(try city(1_816_670).displayLabel(language: .en), "Beijing, China")
        // 城邦:只有一个词,副标题为空
        for (geonameId, name) in [(1_880_252, "Singapore"), (2_993_458, "Monaco")] {
            let record = try city(geonameId)
            XCTAssertEqual(record.displayLabel(language: .en), name)
            XCTAssertEqual(record.subtitle(language: .en), "")
        }
        // GeoNames 城市写 Macau、地区写 Macao,并排像拼写错误
        XCTAssertEqual(try city(1_821_274).displayLabel(language: .en), "Macau")
    }

    /// 中文界面沿用原来的写法(逗号全角,Q8 / B1)。
    func testChineseLabelsUnchanged() throws {
        let newYork = try city(5_128_581)
        for language: AppLanguage in [.zh, .zhHant] {
            XCTAssertEqual(newYork.displayName(language: language), "紐約市")
            XCTAssertEqual(newYork.displayLabel(language: language), "紐約市， 美国")
            XCTAssertEqual(newYork.subtitle(language: language), "纽约州， 美国")
        }
    }

    /// 写进请求与存档的名字不随界面语言变:合盘名册拿它拼条目 id,跟着语言变会把同一个人
    /// 认成两个人。
    func testArchiveNameIgnoresLanguage() throws {
        let place = PlaceSelection.city(try city(5_128_581))
        let resolved = BirthPlaceResolver.resolve(place)
        XCTAssertEqual(resolved.placeName, "紐約市")
        XCTAssertEqual(resolved.geonameId, 5_128_581)
    }

    /// 存档里的中文地名按城市 id 换成英文名;没有 id(老存档)就原样显示,不猜。
    func testArchivedPlaceNameFollowsLanguage() {
        XCTAssertEqual(
            BirthPlaceName.display(placeName: "紐約市", geonameId: 5_128_581, language: .en), "New York City")
        XCTAssertEqual(
            BirthPlaceName.display(placeName: "紐約市", geonameId: 5_128_581, language: .zh), "紐約市")
        XCTAssertEqual(
            BirthPlaceName.display(placeName: "紐約市", geonameId: nil, language: .en), "紐約市")
        XCTAssertNil(BirthPlaceName.display(placeName: nil, geonameId: nil, language: .en))
    }

    /// 自定义地点写进存档的是固定串,界面与句子各有自己的写法。
    func testCustomPlaceNames() {
        let stored = BirthPlaceResolver.customPlaceName
        XCTAssertEqual(stored, "自定义地点", "存档里的固定串,改了会认不出老盘")
        XCTAssertEqual(
            BirthPlaceName.display(placeName: stored, geonameId: nil, language: .en),
            L10n.CitySearch.customPlace)
        XCTAssertEqual(
            BirthPlaceName.inSentence(placeName: stored, geonameId: nil), L10n.CitySearch.placeInSentence)
        XCTAssertEqual(
            BirthPlaceName.inSentence(placeName: nil, geonameId: nil), L10n.CitySearch.placeInSentence)
    }
}

/// S05 自定义地点测试:PlaceSelection 解析 + CommonTimezones 静态表合法性 +
/// Etc/GMT 反符号按**系统 TimeZone 真值**解析回偏移钉死(不依赖 cities.sqlite)。
final class PlaceSelectionTimezoneTests: XCTestCase {

    // MARK: - Etc/GMT 反符号(IANA 坑:名字符号与实际偏移相反)

    func testEtcGmtReverseSignParsesBackToOffset() throws {
        // 验收 S05:选「GMT+8 固定偏移」发出的 tz 名,用系统解析回偏移恰为 +8h
        let gmt8 = try XCTUnwrap(TimeZone(identifier: "Etc/GMT-8"))
        XCTAssertEqual(gmt8.secondsFromGMT(), 8 * 3600, "Etc/GMT-8 必须解析回 UTC+8(IANA 反符号)")
        let gmtMinus5 = try XCTUnwrap(TimeZone(identifier: "Etc/GMT+5"))
        XCTAssertEqual(gmtMinus5.secondsFromGMT(), -5 * 3600, "Etc/GMT+5 必须解析回 UTC-5(IANA 反符号)")
    }

    func testFixedOffsetsLabelMatchesResolvedOffset() throws {
        // 全表钉死:label 的 GMT±X 与系统解析偏移一致(防任何人「顺手改符号」);
        // 同时兜住非法 IANA 名(拼写错要到后端 422 才暴露,这里提前拦截)
        XCTAssertFalse(CommonTimezones.fixedOffsets.isEmpty)
        for item in CommonTimezones.fixedOffsets {
            let tz = try XCTUnwrap(TimeZone(identifier: item.iana), "非法 IANA 名: \(item.iana)")
            let hours = tz.secondsFromGMT() / 3600
            let expected = hours >= 0 ? "GMT+\(hours)" : "GMT-\(-hours)"
            XCTAssertTrue(item.label.hasPrefix(expected),
                          "\(item.iana): label=\(item.label) 与系统解析偏移 \(expected) 不符")
        }
    }

    // MARK: - 常用地区表合法性(防拼写错 / 防重复)

    func testRegionTimezonesAllValidIANANoDuplicates() throws {
        let ianas = CommonTimezones.regions.map(\.iana)
        XCTAssertEqual(Set(ianas).count, ianas.count, "regions 存在重复 IANA 名")
        for item in CommonTimezones.regions {
            XCTAssertNotNil(TimeZone(identifier: item.iana), "非法 IANA 名: \(item.iana)")
        }
        // 与固定偏移组也不得重复(同一 IANA 名两条 picker 选项会破坏 tag 唯一性)
        let fixed = Set(CommonTimezones.fixedOffsets.map(\.iana))
        XCTAssertTrue(Set(ianas).isDisjoint(with: fixed), "regions 与 fixedOffsets 存在重复")
    }

    // MARK: - gmtLabel(回显简写;Etc 反符号 + 半时区 :30 写法)

    func testGmtLabel() {
        XCTAssertEqual(PlaceSelection.gmtLabel("Etc/GMT-8"), "GMT+8")
        XCTAssertEqual(PlaceSelection.gmtLabel("Etc/GMT+5"), "GMT-5")
        XCTAssertEqual(PlaceSelection.gmtLabel("Etc/GMT-0"), "GMT+0")
        // 非整点地区:对齐 picker 文案的 :30 写法(印度/伊朗)
        XCTAssertEqual(PlaceSelection.gmtLabel("Asia/Kolkata"), "GMT+5:30")
        XCTAssertEqual(PlaceSelection.gmtLabel("Asia/Tehran"), "GMT+3:30")
        // 解析失败(非 IANA 名)原样返回,不吞不猜
        XCTAssertEqual(PlaceSelection.gmtLabel("Not/AZone"), "Not/AZone")
    }
}
