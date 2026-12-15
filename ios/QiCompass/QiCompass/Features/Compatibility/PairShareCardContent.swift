import Foundation

/// 合盘分享卡的卡面文案(TASK-36.1,2026-12-14 情人节 D4)——**纯函数**。
///
/// 卡面上的所有文字都由 `make` 产出,视图(`PairShareCardView`)只排版,单测只测这里。
/// 内容边界(任务书「不含」):出生日期 / 时辰 / 地点、四柱、生肖、地支合冲、流年、
/// 解读正文、任何分数 / 百分比 / 星级、hash、兜底名(兜底名含出生日期)。
/// 只上两句:日主关系 + 五行互补;结果照实显示(相克 / 互补较弱 / 信息不足都上卡,
/// 与结果页评估卡同一口径,合盘 D9)。
///
/// 语言:界面语言只经 `AppLanguage.current` 取(CLAUDE.md D9),这里接收 `language`
/// 参数只为可测——调用处恒传 `AppLanguage.current`。`DayMasterRelationPhrase.make` 与
/// `AssessmentCardGrid.explanation(for:)` 内部按进程语言取词,与 `language` 不同时
/// 会混语,所以两处必须同源(生产恒成立)。
///
/// 文案红线(`docs/情人节合盘-plan.md` §5):不打分;不说准 / 灵验 / 预测 / 转运 /
/// 改命 / 化解 / 正缘 / 能不能在一起;不预设关系和性别(用「TA」);不制造紧迫感。
enum PairShareCardContent {

    // MARK: - 输入 / 输出

    struct Input: Equatable {
        /// A 侧(发卡人)日干与五行英文 key(双盘表日柱的 `gan` / `ganElement`)。
        let ganA: String
        let elementA: String
        /// B 侧(对方)日干与五行 key。
        let ganB: String
        let elementB: String
        /// 后端 `qualitativeAssessment.dayMasterRelation` 原值。
        let dayMasterRelation: String
        /// 后端 `qualitativeAssessment.fiveElements` 原值。
        let fiveElements: String
        /// 用户自己填的对方称呼(临时人 alias / 存档盘 link alias);nil 或 trim 后为空 = 没有称呼。
        let partnerAlias: String?
        let language: AppLanguage
        /// 「现在」——落款时令表用;测试注入。
        var now: Date = Date()
        /// 设备本地日历——这里只取它的**时区**;落款窗口一律按设备时区的**公历日**判定
        /// (TASK-38.5:手机日历设成佛历 / 日本年号 / 民国历时,年份与限时表对不上,
        /// 情人节落款永远不出现);测试注入。
        var calendar: Calendar = .current
    }

    struct Output: Equatable {
        /// 品牌(与 `InfoPlist.xcstrings` 的 `CFBundleDisplayName` 同口径:
        /// 「KnowFate · 观命」/「KnowFate · 觀命」/「KnowFate」)。
        let brand: String
        /// 称呼行「我 · 阿杰」;nil = 开关关或没有称呼。
        let names: String?
        /// 两人日主「甲木 · 丁火」。
        let dayMasters: String
        /// 日主关系方向短语(`DayMasterRelationPhrase.make` 的 `text`);
        /// nil = 一致性守卫没过——只显示后端标签,不猜方向。
        let relationPhrase: String?
        /// 后端关系标签(按语言显示),守卫没过时顶上关系行。
        let relationLabel: String
        /// 日主关系的一句解释;nil = 解释表查不到(只显示值,不编)。
        let relationExplanation: String?
        /// 五行区「五行 · 互补佳」;nil = `fiveElements` 为空,整块不显示。
        let elementsLabel: String?
        /// 五行互补的一句解释;nil = 解释表查不到。
        let elementsExplanation: String?
        /// 落款(平时 / 限时窗口)。
        let seasonLine: String
        /// 页脚「不打分 · 只讲清楚」。
        let tagline: String
        /// 页脚域名(不进 xcstrings)。
        let site: String

        /// 关系行实际显示的文字:方向短语,守卫没过时退后端标签。
        var relationLine: String { relationPhrase ?? relationLabel }

        /// 卡面上可能出现的全部文字(测试断言用:不含 0–9、不含生辰与兜底名)。
        var allText: [String] {
            [brand, names, dayMasters, relationLine, relationExplanation,
             elementsLabel, elementsExplanation, seasonLine, tagline, site]
                .compactMap { $0 }
        }
    }

    // MARK: - 生成

    /// 产出卡面文案。四个日干 / 五行 key 由调用处保证非空(入口只在两边日柱都读得到时出现)。
    static func make(_ input: Input, showNames: Bool) -> Output {
        let language = input.language
        // EN 卡面干字零汉字(今日页 D4 先例):罗马化后的干字作 ganA / ganB 传给方向短语
        // ——该函数的类别只由五行 key 判定,干字只用于显示和日志。
        let displayGanA = displayGan(input.ganA, language: language)
        let displayGanB = displayGan(input.ganB, language: language)

        let phrase = DayMasterRelationPhrase.make(
            ganA: displayGanA, elementA: input.elementA,
            ganB: displayGanB, elementB: input.elementB,
            backendRelation: input.dayMasterRelation
        )

        var elementsLabel: String?
        var elementsExplanation: String?
        if input.fiveElements.isEmpty {
            AppLogger.app.warning(
                "op=pairShareCard.make five_elements_empty -> elements block omitted")
        } else {
            elementsLabel = "\(L10n.PairCard.elementsPrefix) · \(BaziTerms.display(input.fiveElements, language: language))"
            elementsExplanation = Self.explanationOrNil(input.fiveElements)
        }

        let names: String?
        if showNames, let alias = normalizedAlias(input.partnerAlias) {
            names = "\(L10n.PairCard.selfLabel) · \(alias)"
        } else {
            names = nil
        }

        return Output(
            brand: brandLine(for: language),
            names: names,
            dayMasters: [
                dayMaster(displayGanA, element: input.elementA, language: language),
                dayMaster(displayGanB, element: input.elementB, language: language),
            ].joined(separator: " · "),
            relationPhrase: phrase.text,
            relationLabel: BaziTerms.display(input.dayMasterRelation, language: language),
            relationExplanation: Self.explanationOrNil(input.dayMasterRelation),
            elementsLabel: elementsLabel,
            elementsExplanation: elementsExplanation,
            seasonLine: seasonLine(language: language, now: input.now, calendar: input.calendar),
            tagline: L10n.PairCard.tagline,
            site: site
        )
    }

    /// 干字的卡面写法:en 罗马化(「Jia Wood」),中文界面保留汉字。
    /// 罗马化失败(非干支字)→ 原样显示,由 `DayMasterRelationPhrase.make` 记日志。
    private static func displayGan(_ gan: String, language: AppLanguage) -> String {
        language == .en ? (BaziTerms.romanizedHyphen(gan) ?? gan) : gan
    }

    /// 一个人的日主:「甲木」连写 / 「Jia Wood」空格分隔;五行词取法与方向短语相同。
    private static func dayMaster(_ gan: String, element: String, language: AppLanguage) -> String {
        let elementWord = DayMasterRelationPhrase.elementLabel(element, language: language)
        return gan + (language.isChinese ? "" : " ") + elementWord
    }

    /// 解释表(评估卡同一张)→ 一句解释;查不到返回 nil(只显示值,不编)。
    private static func explanationOrNil(_ value: String) -> String? {
        let text = AssessmentCardGrid.explanation(for: value)
        return text.isEmpty ? nil : text
    }

    // MARK: - 称呼

    /// 卡面用的称呼:trim、换行折叠成空格、去掉数字(全角也算)。
    /// 结果为空 → nil。去掉数字是为了守住「卡面不出现阿拉伯数字」——称呼是用户随手填的,
    /// 带数字会被读成日期或分数。称呼落库时已截到 20 字,溢出由视图 `lineLimit(1)` 兜。
    static func normalizedAlias(_ alias: String?) -> String? {
        guard let alias else { return nil }
        let asciiDigits: ClosedRange<UInt32> = 0x30...0x39
        let fullwidthDigits: ClosedRange<UInt32> = 0xFF10...0xFF19
        let kept = alias.unicodeScalars.filter { scalar in
            !asciiDigits.contains(scalar.value) && !fullwidthDigits.contains(scalar.value)
        }
        let noDigits = String(String.UnicodeScalarView(kept))
        let words = noDigits.split(whereSeparator: Self.isBlank)
        guard !words.isEmpty else { return nil }
        return words.joined(separator: " ")
    }

    /// 空白 / 换行都算分隔(称呼里的换行折叠成空格)。
    private static func isBlank(_ character: Character) -> Bool {
        character.isWhitespace || character.isNewline
    }

    // MARK: - 品牌 / 页脚

    static let site = "knowfate.app"

    /// 品牌行:与 `InfoPlist.xcstrings` 的 `CFBundleDisplayName` 一致
    /// (`PairShareCardContentTests` 读各语言 InfoPlist.strings 锁定)。
    static func brandLine(for language: AppLanguage) -> String {
        switch language {
        case .zh: return "KnowFate · 观命"
        case .zhHant: return "KnowFate · 觀命"
        case .en: return "KnowFate"
        }
    }

    // MARK: - 落款时令表

    /// 一行时令落款:窗口按设备本地日历的「日」判定,首尾两天都算。
    struct Season: Equatable {
        let year: Int
        let startMonth: Int
        let startDay: Int
        let endMonth: Int
        let endDay: Int
        let zh: String
        let zhHant: String
        let en: String

        func text(for language: AppLanguage) -> String {
            switch language {
            case .zh: return zh
            case .zhHant: return zhHant
            case .en: return en
            }
        }

        /// 公历日(yyyy×10000 + mm×100 + dd)是否落在窗口内(首尾两天都算)。
        func contains(dayOrdinal: Int) -> Bool {
            let start = year * 10_000 + startMonth * 100 + startDay
            let end = year * 10_000 + endMonth * 100 + endDay
            return (start...end).contains(dayOrdinal)
        }
    }

    /// 平时落款(不在任何窗口内)。
    private static let offSeason = Season(
        year: 0, startMonth: 0, startDay: 0, endMonth: 0, endDay: 0,
        zh: "两个人的盘", zhHant: "兩個人的盤", en: "A chart for two")

    /// 限时落款表——以后 520 / 七夕加一行即可(同时命中取第一行)。
    /// 繁中「新春 · 情人節」是 D3(春节 2/6 叠加情人节)的决定,简中保持计划原文。
    private static let seasons: [Season] = [
        Season(
            year: 2027, startMonth: 2, startDay: 1, endMonth: 2, endDay: 15,
            zh: "二〇二七 · 情人节", zhHant: "新春 · 情人節", en: "Valentine's Day"),
    ]

    /// 落款行。日期判定只用 `calendar` 的时区,日历本身一律换成公历(`Input.calendar`
    /// 的文档注释);公历分量取不到时记日志并回退平时落款。
    static func seasonLine(language: AppLanguage, now: Date, calendar: Calendar) -> String {
        var gregorian = Calendar(identifier: .gregorian)
        gregorian.timeZone = calendar.timeZone
        let parts = gregorian.dateComponents([.year, .month, .day], from: now)
        guard let year = parts.year, let month = parts.month, let day = parts.day else {
            AppLogger.app.error(
                "op=pairShareCard.seasonLine calendar_parts_missing -> off-season line")
            return offSeason.text(for: language)
        }
        let ordinal = year * 10_000 + month * 100 + day
        if let season = seasons.first(where: { $0.contains(dayOrdinal: ordinal) }) {
            return season.text(for: language)
        }
        return offSeason.text(for: language)
    }
}
