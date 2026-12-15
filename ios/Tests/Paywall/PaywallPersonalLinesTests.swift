import XCTest
@testable import QiCompass

/// 付费墙的个人化内容(TASK-35,付费墙改版 D1 = A+B):`PaywallPersonalLines` 纯函数。
///
/// 纪律:只露出**已经存在**的个人内容——M0 结论句、命盘事实、该章 prompt 真正用到的
/// M0 / M1 字段;取不到就不显示「据」行。不出现五行计数、否定句式、付费章才有的字段。
@MainActor
final class PaywallPersonalLinesTests: XCTestCase {

    // MARK: - 夹具

    private static let headline = "压力推着你走，你靠「学规矩、攒资历」接住它。"

    /// M0 v13 形态的最小样例(三层全部识别为十神名 → 产出三栏十神格)。
    private static func m0(
        headline: String? = headline, dominant: String = "七杀", to: String? = "正印"
    ) -> String {
        let headlineJSON = headline.map { "\"headline\": \"\($0)\"," } ?? ""
        let toJSON = to.map { "\"to\": \"\($0)\"," } ?? ""
        return """
        {
          "main_axis": {
            \(headlineJSON)
            "dominant": "\(dominant)", "secondary": "正印", "latent": "伤官",
            "body": "展开段。", "evidence": "据。"
          },
          "core_loop": {
            \(toJSON)
            "from": "七杀", "flow": "流。", "driver": "驱。", "leak": "漏。"
          }
        }
        """
    }

    private static let m1 = """
    {
      "innate": [
        { "name": "深度理解与转述", "behavior": "吃透再讲明白", "evidence": "印星旺", "energy": "gain" }
      ],
      "defensive": [
        { "name": "凡事亲力亲为", "looks_like": "靠谱", "actual_cost": "耗尽自己", "evidence": "比劫" }
      ]
    }
    """

    private func response(
        strength: String? = "weak", favorable: [String] = ["水"], patternHint: String? = nil
    ) -> BaziResponse {
        var r = TestCharts.response(contentHash: "personal-lines")
        // BaziResponse 的字段多为 let:strength / patternHint 经 JSON 往返改写
        var json = try! JSONSerialization.jsonObject(
            with: APICoder.encoder.encode(r)) as! [String: Any]
        json["day_master_strength"] = strength
        json["favorable_elements"] = favorable
        json["pattern_hint"] = patternHint
        if let calc = json["calc_rule_snapshot"] as? [String: Any] { json["calc_rule_snapshot"] = calc }
        r = try! APICoder.decoder.decode(BaziResponse.self, from: JSONSerialization.data(withJSONObject: json))
        return r
    }

    private func deep(m0: String? = nil, m1: String? = nil,
                      response: BaziResponse = TestCharts.response(contentHash: "x")) -> PaywallPersonalLines {
        PaywallPersonalLines.deep(response: response, m0: m0, m1: m1, module: .deepAnalysis)
    }

    // MARK: - 深度:主线桥接

    func test_m0HeadlineBecomesTheBridge() {
        let lines = deep(m0: Self.m0(), m1: Self.m1)
        guard case .headline(let text)? = lines.bridge else {
            return XCTFail("M0 有结论句 → 桥接应是结论句,实际 \(String(describing: lines.bridge))")
        }
        XCTAssertTrue(text.contains(Self.headline), "桥接带出 M0 的结论句")
    }

    func test_withoutM0TheBridgeFallsBackToChartFacts() {
        for m0 in [nil, Self.m0(headline: nil)] as [String?] {
            let lines = deep(m0: m0, m1: Self.m1)
            guard case .chartFacts(let text)? = lines.bridge else {
                return XCTFail("M0 没有 / 无结论句 → 命盘事实,实际 \(String(describing: lines.bridge))")
            }
            XCTAssertTrue(text.contains("甲"), "命盘事实含日主")
            XCTAssertTrue(text.contains("水"), "命盘事实含喜用神")
        }
    }

    func test_specialPatternShowsNoFavorable() {
        let lines = PaywallPersonalLines.deep(
            response: response(strength: "special_pattern", favorable: [], patternHint: "congge"),
            m0: nil, m1: nil, module: .deepAnalysis)
        guard case .chartFacts(let text)? = lines.bridge else {
            return XCTFail("从格 → 命盘事实,实际 \(String(describing: lines.bridge))")
        }
        // 喜忌为空:不写「喜」(格式串里的「喜」字不出现),有日主与格局词
        XCTAssertFalse(text.contains("喜"), "从格不写喜:\(text)")
        XCTAssertTrue(text.contains("甲"))
    }

    func test_unparsableM0FallsBackToChartFactsWithoutCrashing() {
        let lines = deep(m0: "不是 JSON", m1: nil)
        guard case .chartFacts(let text)? = lines.bridge else {
            return XCTFail("M0 解析失败 → 命盘事实,实际 \(String(describing: lines.bridge))")
        }
        XCTAssertTrue(text.contains("甲"))
        XCTAssertNil(lines.chapters[4].basis, "解析不出核心循环 → 伍 不显示据行")
    }

    // MARK: - 深度:每章的「据 / 交付」

    func test_sixChaptersParallelToPaidChaptersWithBothM0AndM1() {
        let lines = deep(m0: Self.m0(), m1: Self.m1)
        XCTAssertEqual(lines.chapters.count, PaywallModule.deepAnalysis.paidChapters.count)
        let basis = lines.chapters.map(\.basis)
        // 壹:M1 天赋与防御各自第一项的名字
        XCTAssertTrue(basis[0]?.contains("深度理解与转述") == true)
        XCTAssertTrue(basis[0]?.contains("凡事亲力亲为") == true)
        // 贰:主导十神 + 短释(名字与短释都已是用户语言)
        XCTAssertTrue(basis[1]?.contains("七杀") == true)
        XCTAssertTrue(basis[1]?.contains(BaziTermNotes.shortGloss(for: "七杀") ?? "∅") == true)
        // 叁 / 肆:静态的两问
        XCTAssertNotNil(basis[2])
        XCTAssertNotNil(basis[3])
        // 伍:核心循环起止
        XCTAssertTrue(basis[4]?.contains("七杀") == true && basis[4]?.contains("正印") == true)
        // 陆:输入全部来自付费章,不显示据
        XCTAssertNil(basis[5])
        // 交付:壹 / 肆 是新句,其余沿用静态预告
        XCTAssertEqual(lines.chapters.map(\.delivery), [
            L10n.PaywallPersonal.deliveryHighLow,
            PaywallModule.deepAnalysis.chapterTeasers[1],
            PaywallModule.deepAnalysis.chapterTeasers[2],
            L10n.PaywallPersonal.deliveryWealth,
            PaywallModule.deepAnalysis.chapterTeasers[4],
            PaywallModule.deepAnalysis.chapterTeasers[5],
        ])
    }

    func test_onlyM0HidesTalentDefenseButKeepsDominantAndCoreLoop() {
        let basis = deep(m0: Self.m0(), m1: nil).chapters.map(\.basis)
        XCTAssertNil(basis[0], "没有 M1 → 壹 不显示据")
        XCTAssertNotNil(basis[1])
        XCTAssertNotNil(basis[4])
    }

    func test_onlyM1HidesDominantAndCoreLoop() {
        let basis = deep(m0: nil, m1: Self.m1).chapters.map(\.basis)
        XCTAssertNotNil(basis[0])
        XCTAssertNil(basis[1], "没有 M0 → 贰 不显示据")
        XCTAssertNil(basis[4])
    }

    func test_neitherM0NorM1LeavesOnlyTheTwoStaticQuestions() {
        let lines = deep(m0: nil, m1: nil)
        XCTAssertEqual(lines.chapters.map(\.basis), [nil, nil, L10n.PaywallPersonal.basisAskHealth,
                                                   L10n.PaywallPersonal.basisAskWealth, nil, nil])
        // 交付行不依赖 M0 / M1:壹 / 肆 的新句照常,其余沿用静态预告
        XCTAssertEqual(lines.chapters.map(\.delivery), [
            L10n.PaywallPersonal.deliveryHighLow,
            PaywallModule.deepAnalysis.chapterTeasers[1],
            PaywallModule.deepAnalysis.chapterTeasers[2],
            L10n.PaywallPersonal.deliveryWealth,
            PaywallModule.deepAnalysis.chapterTeasers[4],
            PaywallModule.deepAnalysis.chapterTeasers[5],
        ])
    }

    func test_tiedDominantLayerListsEveryName() {
        let lines = deep(m0: Self.m0(dominant: "七杀、劫财(并列最重)"), m1: nil)
        let text = lines.chapters[1].basis ?? ""
        XCTAssertTrue(text.contains("七杀") && text.contains("劫财"), "并列最重显示全部名字:\(text)")
    }

    func test_layersNotAllTenGodsHidesDominantBasis() {
        // 三层里有一层不是纯十神名(老缓存长句)→ 阅读页不产出三栏十神格,付费墙同样不显示
        let legacy = Self.m0().replacingOccurrences(of: "\"latent\": \"伤官\"", with: "\"latent\": \"伤官偏财都偏弱\"")
        let lines = deep(m0: legacy, m1: nil)
        XCTAssertNil(lines.chapters[1].basis)
        XCTAssertNotNil(lines.chapters[4].basis, "核心循环不受分层影响")
    }

    func test_coreLoopMissingEndHidesCoreLoopBasis() {
        let lines = deep(m0: Self.m0(to: nil), m1: nil)
        XCTAssertNil(lines.chapters[4].basis)
    }

    // MARK: - 纪律

    func test_outputsContainNothingThatOnlyExistsAfterPurchase() {
        let lines = deep(m0: Self.m0(), m1: Self.m1)
        let texts = lines.chapters.compactMap(\.basis) + lines.chapters.map(\.delivery)
            + [lines.bridge.map { if case .headline(let t) = $0 { return t } else { return "" } } ?? ""]
        for text in texts {
            // 付费章的输出字段不出现
            for paidOnly in ["strategies", "next_90_days", "threshold", "ideal_life_structure",
                             "assets_summary", "current_concern"] {
                XCTAssertFalse(text.contains(paidOnly), "买前不存在的内容不得出现:\(paidOnly) in \(text)")
            }
            // 五行计数(会被读成「缺火」)
            XCTAssertNil(
                text.range(of: #"[木火土金水]\s?[0-9]"#, options: .regularExpression),
                "不出现五行计数:\(text)")
            // 否定句式的断言
            XCTAssertFalse(text.contains("没有") && text.contains("星"), "不写「你没有…星」:\(text)")
        }
    }

    // MARK: - 三语

    func test_termsFollowTheLanguageParameter() {
        let chart = response()
        for language in AppLanguage.allCases {
            let lines = PaywallPersonalLines.deep(
                response: chart, m0: Self.m0(), m1: Self.m1, module: .deepAnalysis, language: language)
            guard case .chartFacts? = PaywallPersonalLines.deep(
                response: chart, m0: nil, m1: nil, module: .deepAnalysis, language: language).bridge,
                case .chartFacts(let facts) = PaywallPersonalLines.deep(
                    response: chart, m0: nil, m1: nil, module: .deepAnalysis, language: language).bridge!
            else { return XCTFail("没有 M0 → 命盘事实") }
            _ = lines
            XCTAssertTrue(facts.contains(BaziTerms.display("水", language: language)), "喜用神按语言:\(language)")
            XCTAssertTrue(facts.contains(BaziTerms.display("身弱", language: language)), "旺衰按语言:\(language)")
            XCTAssertFalse(facts.contains("火 0"))
        }
    }

    func test_dominantBasisUsesTheGlossOfTheRequestedLanguage() {
        let lines = PaywallPersonalLines.deep(
            response: response(), m0: Self.m0(), m1: nil, module: .deepAnalysis, language: .en)
        XCTAssertTrue(lines.chapters[1].basis?.contains("Outside pressure") == true)
    }

    func test_everyLanguageTableCarriesTheNewStrings() throws {
        let keys = [
            "paywall.personal.bridge.headline", "paywall.personal.bridge.note",
            "paywall.personal.bridge.facts", "paywall.personal.bridge.facts.twoParts",
            "paywall.personal.basis.talentDefense", "paywall.personal.basis.dominant",
            "paywall.personal.basis.askHealth", "paywall.personal.basis.askWealth",
            "paywall.personal.basis.coreLoop", "paywall.personal.delivery.highLow",
            "paywall.personal.delivery.wealth", "paywall.personal.compat.basis.fiveElements",
            "paywall.personal.compat.basis.relation", "paywall.personal.compat.basis.years",
        ]
        for lang in ["en", "zh-Hans", "zh-Hant"] {
            let path = try XCTUnwrap(
                Bundle.main.path(forResource: "Localizable", ofType: "strings",
                                 inDirectory: nil, forLocalization: lang))
            let table = try XCTUnwrap(NSDictionary(contentsOfFile: path) as? [String: String])
            for key in keys {
                XCTAssertNotNil(table[key], "\(lang) 缺词条:\(key)")
                XCTAssertFalse((table[key] ?? "").isEmpty, "\(lang) 的 \(key) 译文不得为空")
            }
        }
    }

    // MARK: - 合盘

    private func compat(
        fiveElements: String, relation: String, years: [Int]? = [2031, 2032, 2033],
        sameDayMaster: Bool = false, withPillars: Bool = true
    ) -> PaywallPersonalLines {
        let response = CompatibilityResponse(
            compatibilityHash: "pair", personAChart: nil, personBChart: nil,
            qualitativeAssessment: QualitativeAssessmentDTO(
                fiveElements: fiveElements, dayMasterRelation: relation,
                zodiacMatch: "三合", branchHarmony: "一冲一合"),
            syncedFortune: (years ?? []).map {
                SyncedFortuneDTO(year: $0, personA: "甲", personB: "乙", sync: "同步")
            },
            calcRuleSnapshot: nil)
        var pillars: [DualPillarSource]? = nil
        if withPillars {
            // 日柱行:A 甲木 / B 丁火(木生火);其余柱位留空(本函数只用日柱行)
            pillars = [DualPillarSource(
                position: L10n.Compatibility.dualDayPillar,
                ganA: "甲", zhiA: nil, nayinA: nil, ganElementA: "wood", zhiElementA: nil,
                ganB: sameDayMaster ? "甲" : "丁", zhiB: nil, nayinB: nil,
                ganElementB: sameDayMaster ? "wood" : "fire", zhiElementB: nil)]
        }
        return PaywallPersonalLines.compat(
            response: response, pillars: pillars, module: .compatibility)
    }

    func test_compatFiveElementsValueAppearsInFirstChapter() {
        for value in ["互补佳", "有一定互补", "互补较弱", "信息不足"] {
            let basis = compat(fiveElements: value, relation: "相生").chapters[0].basis
            XCTAssertTrue(basis?.contains(BaziTerms.display(value)) == true, "\(value) 的显示值进据行")
        }
    }

    func test_compatDayMasterRelationUsesDirectionPhrase() {
        // 木生火:方向短语「甲木生丁火」;同气走同一函数;相剋时派生与后端一致
        let generating = compat(fiveElements: "互补佳", relation: "相生").chapters[1].basis
        XCTAssertTrue(generating?.contains("甲") == true && generating?.contains("丁") == true,
                      "日主关系方向短语进据行:\(generating ?? "nil")")
        let same = compat(fiveElements: "互补佳", relation: "同气", sameDayMaster: true).chapters[1].basis
        XCTAssertNotNil(same)
        // 后端说相克、盘面却相生 → 一致性守卫:只显后端标签,不猜方向
        let mismatch = compat(fiveElements: "互补佳", relation: "相克").chapters[1].basis
        XCTAssertEqual(mismatch, String(format: L10n.PaywallPersonal.compatBasisRelation, "相克"))
    }

    func test_compatWithoutPillarsFallsBackToBackendLabel() {
        let basis = compat(fiveElements: "互补佳", relation: "相生", withPillars: false).chapters[1].basis
        XCTAssertEqual(basis, String(format: L10n.PaywallPersonal.compatBasisRelation, "相生"))
    }

    func test_compatYearsComeFromTheSnapshotNotFromToday() {
        let lines = compat(fiveElements: "互补佳", relation: "相生", years: [2031, 2032, 2033])
        let sync = lines.chapters[3].basis ?? ""
        XCTAssertTrue(sync.contains("2031") && sync.contains("2033"), "取快照里的起止年份:\(sync)")
        XCTAssertFalse(sync.contains(String(Calendar.current.component(.year, from: Date()))),
                       "不写「今年」:\(sync)")
        // 快照不足两年 → 不显示
        XCTAssertNil(compat(fiveElements: "互补佳", relation: "相生", years: [2031]).chapters[3].basis)
        XCTAssertNil(compat(fiveElements: "互补佳", relation: "相生", years: nil).chapters[3].basis)
    }

    func test_compatThirdChapterHasNoBasisAndNoBridge() {
        let lines = compat(fiveElements: "互补佳", relation: "相生")
        XCTAssertNil(lines.bridge, "合盘没有 M0,不做主线桥接")
        XCTAssertNil(lines.chapters[2].basis, "财运合拍:没有买前可用的确定性个人内容")
        XCTAssertEqual(lines.chapters.map(\.delivery), PaywallModule.compatibility.chapterTeasers)
    }
}
