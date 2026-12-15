import Foundation

/// 付费墙每个付费章的两行(TASK-35,D1 = A+B):「据」是这一章真正会用到的个人内容
/// (只取该章 prompt 实际用到的输入),「交付」是这一章会给出什么。
struct PaywallChapterLines: Equatable {
    /// 「据」行;nil = 这一章没有买前可用的个人内容(如 M7 的输入全部来自付费章)。
    let basis: String?
    /// 「交付」行(静态文案)。
    let delivery: String
}

/// 标题与章节清单之间的主线桥接。
enum PaywallBridge: Equatable {
    /// M0 已生成且取得到结论句:「你的主线:{结论句}」。
    case headline(String)
    /// M0 没有(没生成 / 失败 / 解析不出结论句):命盘事实一行。
    /// text 已拼好(日主 · 旺衰 · 喜用;从格只写日主与格局词)。
    case chartFacts(text: String)
}

/// 付费墙的个人化内容(TASK-35):纯函数,输入 = 命盘响应 + M0 / M1 的模块文本
/// (可空),输出 = 桥接行 + 每个付费章的(据?, 交付)。不碰 SwiftData,不发请求。
///
/// 纪律(付费墙改版 plan「不做的事」):只露出**已经存在**的个人内容——免费章已生成
/// 的结论句、命盘里的确定性事实;不出现任何买前还不存在的内容(付费章的结论、
/// 付费章的输出字段),不出现五行计数(会被读成「缺火」),不出现「你没有财星」之类
/// 的否定句,不出现打码的假文字。
struct PaywallPersonalLines: Equatable {
    /// 主线桥接(合盘没有 M0 → nil)。
    let bridge: PaywallBridge?
    /// 与 `PaywallModule.paidChapters` 平行,数量一致性由测试守护。
    let chapters: [PaywallChapterLines]
}

extension PaywallPersonalLines {

    // MARK: - 深度付费墙

    /// - Parameters:
    ///   - m0: M0 的模块文本(`moduleStates[.m0] == .ok` 时里的 text);没有传 nil
    ///   - m1: M1 的模块文本;没有传 nil
    static func deep(
        response: BaziResponse,
        m0: String?,
        m1: String?,
        module: PaywallModule,
        language: AppLanguage = AppLanguage.current
    ) -> PaywallPersonalLines {
        let teaser = module.chapterTeasers

        // M0:结论句、主导十神、核心循环。解析失败 → 留日志再走缺省显示(不静默吞)
        var headline: String?
        var dominant: ChapterLayer?
        var coreLoop: (from: String, to: String)?
        if let m0 {
            if let content = ChapterContent.parse(m0, for: .m0) {
                headline = content.openingHeadline
                dominant = content.dominantLayer
            } else {
                AppLogger.app.warning(
                    "op=paywallPersonal.m0_unparsable — 付费墙主线桥接退回命盘事实"
                )
            }
            // 起止任一缺失 → 伍 不显示「据」;与 M1 同口径留痕
            if let ends = ChapterContent.coreLoopEnds(ofM0: m0) {
                coreLoop = ends
            } else {
                AppLogger.app.info(
                    "op=paywallPersonal.core_loop_ends_missing — 付费墙「升级路线」不显示据行"
                )
            }
        }

        // M1:天赋与防御各自第一项的名字;取不到 → 壹 不显示「据」
        var m1Names: (innate: String?, defensive: String?) = (nil, nil)
        if let m1 {
            m1Names = ChapterContent.m1FirstNames(of: m1)
            if m1Names.innate == nil || m1Names.defensive == nil {
                AppLogger.app.info(
                    "op=paywallPersonal.m1_names_missing innate=\(m1Names.innate != nil) defensive=\(m1Names.defensive != nil) — 付费墙「高配 vs 低配」不显示据行"
                )
            }
        }

        let bridge = bridgeLine(response: response, headline: headline, language: language)

        var chapters: [PaywallChapterLines] = []
        for (index, moduleID) in ModuleID.allCases.filter(\.isPaid).enumerated() {
            let basis: String?
            switch moduleID {
            case .m2:
                if let innate = m1Names.innate, let defensive = m1Names.defensive {
                    basis = String(
                        format: L10n.PaywallPersonal.basisTalentDefense,
                        innate, defensive)
                } else {
                    basis = nil
                }
            case .m3:
                if let dominant {
                    basis = String(
                        format: L10n.PaywallPersonal.basisDominant,
                        dominantDescription(dominant, language: language))
                } else {
                    basis = nil
                }
            case .m4:
                basis = L10n.PaywallPersonal.basisAskHealth
            case .m5:
                basis = L10n.PaywallPersonal.basisAskWealth
            case .m6:
                if let coreLoop {
                    basis = String(
                        format: L10n.PaywallPersonal.basisCoreLoop,
                        coreLoop.from, coreLoop.to)
                } else {
                    basis = nil
                }
            default:
                // M7 的输入全部来自付费章:没有买前可用的个人内容
                basis = nil
            }
            chapters.append(PaywallChapterLines(
                basis: basis, delivery: delivery(moduleID, teaser: teaser, index: index)))
        }
        return Self(bridge: bridge, chapters: chapters)
    }

    /// 交付行:壹 / 肆 是这次的新句,其余沿用静态预告(与 paidChapters 平行)。
    private static func delivery(_ moduleID: ModuleID, teaser: [String], index: Int) -> String {
        switch moduleID {
        case .m2: return L10n.PaywallPersonal.deliveryHighLow
        case .m5: return L10n.PaywallPersonal.deliveryWealth
        default: return teaserLine(teaser, module: moduleID.rawValue, index: index)
        }
    }

    /// 静态预告行按章下标取(TASK-38.9):预告数组装配时与 `PaywallModule.paidChapters`
    /// 平行(条数一致性由测试守护),下标越界 = 两者漂移——记 error 日志后显示空行
    /// (这一章只显示章名),不静默吞。`module` 只进日志。
    static func teaserLine(_ teaser: [String], module: String, index: Int) -> String {
        guard teaser.indices.contains(index) else {
            AppLogger.app.error(
                "op=paywallPersonal.teaserMissing module=\(module, privacy: .public) index=\(index) — 交付行缺失,该章只显示章名")
            return ""
        }
        return teaser[index]
    }

    /// 主线桥接:M0 结论句优先;没有 → 命盘事实;日柱读不出(日柱歧义盘理论到不了
    /// 付费墙)→ nil(不显示桥接,记日志)。
    private static func bridgeLine(
        response: BaziResponse,
        headline: String?,
        language: AppLanguage
    ) -> PaywallBridge? {
        if let headline {
            return .headline(String(format: L10n.PaywallPersonal.bridgeHeadline, headline))
        }
        guard let dayMaster = ZodiacHelper.revealDayMasterDisplay(
            gan: response.pillars.day?.gan,
            ganElement: response.pillars.day?.ganElement,
            language: language) else {
            AppLogger.app.warning(
                "op=paywallPersonal.day_master_unreadable — 付费墙不显示主线桥接"
            )
            return nil
        }
        // 从格(喜忌为空):只写日主和格局词,不写「喜」
        if response.dayMasterStrength == "special_pattern" {
            let pattern = BaziTerms.display(
                response.patternHint == "zhuanwang" ? "专旺" : "从格", language: language)
            return .chartFacts(text: String(
                format: L10n.PaywallPersonal.bridgeFactsTwoParts, dayMaster, pattern))
        }
        guard let rawStrength = response.dayMasterStrength,
              let strength = strengthTerm(rawStrength) else {
            // 未知旺衰枚举:只写日主(与主页 hero 同款 nil 不渲染的口径)
            AppLogger.app.warning(
                "op=paywallPersonal.strength_unknown strength=\(String(describing: response.dayMasterStrength), privacy: .public) — 付费墙桥接只写日主"
            )
            return .chartFacts(text: dayMaster)
        }
        let favorable = response.favorableElements.map { BaziTerms.display($0, language: language) }
        let text: String
        if favorable.isEmpty {
            text = String(
                format: L10n.PaywallPersonal.bridgeFactsTwoParts,
                dayMaster, BaziTerms.display(strength, language: language))
        } else {
            text = String(
                format: L10n.PaywallPersonal.bridgeFacts,
                dayMaster, BaziTerms.display(strength, language: language),
                favorable.joined(separator: " "))
        }
        return .chartFacts(text: text)
    }

    /// 旺衰 zh key(取值与主页 hero `dayStrengthTerm` 同一张映射;hero 另把
    /// `special_pattern` 映成「从格」,这里从格在 `bridgeLine` 里先行分流、
    /// 走不到这里;未知值 → nil)。
    private static func strengthTerm(_ raw: String) -> String? {
        switch raw {
        case "strong": return "身强"
        case "weak": return "身弱"
        case "balanced": return "中和"
        default: return nil
        }
    }

    /// 「主导十神」的显示:「名字 · 短释」。名字与短释都已是用户语言(短释取
    /// BaziTermNotes);并列最重时显示全部名字;短释查不到就只写名字。
    private static func dominantDescription(
        _ layer: ChapterLayer, language: AppLanguage
    ) -> String {
        let separator = language.isChinese ? "、" : ", "
        let names = layer.names.joined(separator: separator)
        var glosses: [String] = []
        for key in layer.termKeys {
            if let gloss = BaziTermNotes.shortGloss(for: key, language: language),
               !glosses.contains(gloss) {
                glosses.append(gloss)
            }
        }
        guard !glosses.isEmpty else { return names }
        return "\(names) · \(glosses.joined(separator: separator))"
    }

    // MARK: - 合盘付费墙

    /// 用两人的确定性评估(引擎结果,不依赖 AI 解读)。合盘没有 M0,不做主线桥接。
    /// - Parameters:
    ///   - pillars: 双盘源(`vm.makeDualPillars`),日柱行用来派生日主关系方向;
    ///     传 nil 或派生不出 → 用后端标签(该类型已有的回退规则)
    static func compat(
        response: CompatibilityResponse,
        pillars: [DualPillarSource]?,
        module: PaywallModule,
        language: AppLanguage = AppLanguage.current
    ) -> PaywallPersonalLines {
        let teaser = module.chapterTeasers
        let assessment = response.qualitativeAssessment

        // 壹 五行共振:五行互补的结论值(显示值与 AssessmentCardGrid 同一取法)。
        // 空值 → 整行不显示并留日志(与合盘分享卡 `PairShareCardContent.make` 同一口径:
        // 那边 fiveElements 为空整块不上卡;这里不拦会拼出「据 · 五行互补:」的空尾巴)
        let fiveElements: String?
        if assessment.fiveElements.isEmpty {
            AppLogger.app.warning(
                "op=paywallPersonal.compat five_elements_empty — 付费墙「五行共振」不显示据行")
            fiveElements = nil
        } else {
            fiveElements = String(
                format: L10n.PaywallPersonal.compatBasisFiveElements,
                BaziTerms.display(assessment.fiveElements, language: language))
        }

        // 贰 合作事业:日主关系方向短语(复用 DayMasterRelationPhrase;一致性
        // 守卫没过时它自己回后端标签)。回退标签走 BaziTerms 显示词(与
        // AssessmentCardGrid 同一取法)——英文界面不把中文原值「相生」拼进英文模板;
        // 派生用的 backendRelation 仍传原值(一致性守卫按原值归一)。
        // 后端标签为空 → 方向短语派生不出(守卫按原值归一,空值归一不了)、回退标签
        // 也是空 → 整行不显示并留日志,不拼「据 · 」的空尾巴
        let relationLabel = BaziTerms.display(assessment.dayMasterRelation, language: language)
        let relation: String?
        if let day = pillars?.first(where: { $0.position == L10n.Compatibility.dualDayPillar }) {
            let phrase = DayMasterRelationPhrase.make(
                ganA: day.ganA, elementA: day.ganElementA,
                ganB: day.ganB, elementB: day.ganElementB,
                backendRelation: assessment.dayMasterRelation)
            relation = phrase.text ?? (relationLabel.isEmpty ? nil : relationLabel)
        } else {
            relation = relationLabel.isEmpty ? nil : relationLabel
        }
        if relation == nil {
            AppLogger.app.warning(
                "op=paywallPersonal.compat relation_label_empty — 付费墙「合作事业」不显示据行")
        }
        let cooperation = relation.map {
            String(format: L10n.PaywallPersonal.compatBasisRelation, $0)
        }

        // 肆 流年同步:快照里实际的三个年份(引擎从下一年起算三年,不能写「今年」)。
        // 文案写死「三年」,所以只在快照恰好三年时显示——两年 / 四年时拼出
        // 「2031–2032 三年」是假话,不如不显示
        let years = response.syncedFortune.map(\.year)
        let sync: String?
        if years.count == 3, let first = years.first, let last = years.last {
            sync = String(
                format: L10n.PaywallPersonal.compatBasisYears, first, last)
        } else {
            sync = nil
        }

        return Self(bridge: nil, chapters: [
            PaywallChapterLines(
                basis: fiveElements, delivery: teaserLine(teaser, module: "compatibility", index: 0)),
            PaywallChapterLines(
                basis: cooperation, delivery: teaserLine(teaser, module: "compatibility", index: 1)),
            // 叁 财运合拍:没有买前可用的确定性个人内容
            PaywallChapterLines(
                basis: nil, delivery: teaserLine(teaser, module: "compatibility", index: 2)),
            PaywallChapterLines(
                basis: sync, delivery: teaserLine(teaser, module: "compatibility", index: 3)),
        ])
    }
}
