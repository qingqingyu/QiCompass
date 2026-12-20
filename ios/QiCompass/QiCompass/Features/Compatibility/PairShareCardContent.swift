import Foundation

/// 合盘分享卡的卡面文案(TASK-36.1,2026-12-14 情人节 D4;2026-12-19 改版「P1 · 四柱全上」)——**纯函数**。
///
/// 卡面上的所有文字都由 `make` 产出,视图(`PairShareCardView`)只排版,单测只测这里。
///
/// 2026-12-19 改版(用户看过对比板后拍板,`docs/design-ref/hepan-card/board-v2.html`):
/// 卡面照合盘结果页顶部的样子——双盘对比(四柱 + 纳音 + 中轴「合」印与日主方向短语)
/// + 四张评估卡(五行互补 / 日主关系 / 生肖匹配 / 地支合冲)。**内容边界随之修订**:
/// 四柱、生肖、地支上卡(取代 2026-12-14 的「不含四柱 / 生肖 / 地支」)。仍然**不含**:
/// 出生日期 / 时辰 / 地点(双盘表的行标签不带生日)、流年、解读正文、任何分数 / 百分比 /
/// 星级、hash、兜底名(兜底名含出生日期)。结果照实显示(相克 / 互补较弱 / 信息不足都上卡,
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

    // MARK: - 评估卡标题(与 AssessmentCardGrid 同一组词条,卡面按标题取卡)

    static let fiveElementsTitle = String(localized: "五行互补")
    static let dayMasterTitle = String(localized: "日主关系")
    static let zodiacTitle = String(localized: "生肖匹配")
    static let branchTitle = String(localized: "地支合冲")
    /// 评估卡区 kicker(同结果页)。
    static let gridTitleLine = String(localized: "合拍定性 · 无评分")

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
        /// 双盘对比源(`CompatibilityViewModel.makeDualPillars()` 的产物,年 / 月 / 日 / 时 4 条)。
        /// nil / 空 = 双盘源缺失 → 卡面不放双盘表,退回「甲木 · 丁火」标题行(记日志,不放占位)。
        var pillars: [DualPillarSource]? = nil
        /// 用户自己填的对方称呼(临时人 alias / 存档盘 link alias);nil 或 trim 后为空 = 没有称呼。
        let partnerAlias: String?
        /// 后端 `qualitativeAssessment.zodiacMatch` 原值;nil / 空 = 生肖卡不上卡
        /// (空串与 nil 同义:DTO 是非可选 String,「后端没给」只会以空串形态出现)。
        var zodiacMatch: String? = nil
        /// 后端 `qualitativeAssessment.branchHarmony` 原值;nil / 空 = 地支卡不上卡(同上)。
        var branchHarmony: String? = nil
        /// 生肖卡点名(`CompatibilityRelationDetailBuilder.make(pillars:)` 的 `zodiac`,年支动物);
        /// nil 回落 `zodiacMatch` 的枚举值。地支卡的点名串太长,卡面恒用枚举值。
        var zodiacDetail: String? = nil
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
        /// 双盘表 A 行标签:发卡人「我」(不用结果页的 selfDisplay「你」——卡是用户发出去的,
        /// 收卡人读到的「你」会读反)。
        let selfLabel: String
        /// 双盘表 B 行标签:对方称呼(开关开且用户填过称呼),否则「对方」(不带出生日期)。
        let partnerLabel: String
        /// 双盘对比区 kicker(同结果页 `DualPillarsTable`)。
        let dualTitle: String
        /// 双盘对比 4 条(年 / 月 / 日 / 时);空 = 双盘源缺失,视图改放 `dayMasters` 标题行。
        let pillars: [Pillar]
        /// 「甲木 · 丁火」——只在双盘表缺失时作退路标题。
        let dayMasters: String
        /// 中轴方向短语(`DayMasterRelationPhrase.make` 的 `text`);
        /// nil = 一致性守卫没过——只显示后端标签,不猜方向。
        let relationPhrase: String?
        /// 后端关系标签(按语言显示),守卫没过时顶上中轴。
        let relationLabel: String
        /// 评估卡区 kicker(同结果页)。
        let gridTitle: String
        /// 评估卡,顺序同结果页:五行互补 / 日主关系 / 生肖匹配 / 地支合冲;缺料的卡不出现
        /// (五行值为空 → 五行卡不上;后端没给生肖 / 地支(nil / 空串)→ 那两张不上)。
        let cards: [Card]
        /// 落款(平时 / 限时窗口)。
        let seasonLine: String
        /// 页脚「不打分 · 只讲清楚」。
        let tagline: String
        /// 页脚域名(不进 xcstrings)。
        let site: String

        /// 一柱(两人各一格)。
        struct Pillar: Equatable, Identifiable {
            let position: String
            /// 日柱列(`position == L10n.Compatibility.dualDayPillar`):柱头实墨、格子 hairline 描边。
            let isDay: Bool
            let a: Side
            let b: Side
            var id: String { position }
        }

        struct Side: Equatable {
            /// 干支缺失(时辰未知 / 柱歧义)为 nil——视图走 dashed 圆位留白,不渲染占位干支。
            let gan: String?
            let zhi: String?
            /// 五行英文 key(着色用)。
            let ganElement: String?
            let zhiElement: String?
            /// 干支下的小字:中文 / 繁中 = 纳音;英文 = 带调拼音 + 纳音英文释义
            /// (EN 界面干支保留汉字、须带拼音,`i18n-display-layer-handoff.md` §3)。
            let notes: [String]
        }

        struct Card: Equatable, Identifiable {
            let title: String
            let value: String
            /// 解释表(`AssessmentCardGrid.explanation(for:)`)的一句话;nil = 查不到,只显示值,不编。
            let explanation: String?
            var id: String { title }
        }

        /// 中轴实际显示的文字:方向短语,守卫没过时退后端标签。
        var relationLine: String { relationPhrase ?? relationLabel }

        /// 按标题取评估卡(测试断言用)。
        func card(titled title: String) -> Card? {
            cards.first { $0.title == title }
        }

        /// 卡面上可能出现的全部文字(测试断言用:不含 0–9、不含生辰与兜底名)。
        var allText: [String] {
            var pillarText: [String] = []
            for pillar in pillars {
                for side in [pillar.a, pillar.b] {
                    pillarText.append(contentsOf: [side.gan, side.zhi].compactMap { $0 })
                    pillarText.append(contentsOf: side.notes)
                }
                pillarText.append(pillar.position)
            }
            var cardText: [String] = []
            for card in cards {
                cardText.append(contentsOf: [card.title, card.value, card.explanation].compactMap { $0 })
            }
            return [brand, selfLabel, partnerLabel, dualTitle, dayMasters, relationLine, gridTitle,
                    seasonLine, tagline, site]
                + pillarText + cardText
        }
    }

    // MARK: - 生成

    /// 产出卡面文案。日干 / 五行 key 由调用处保证非空(入口只在两边日柱都读得到时出现)。
    static func make(_ input: Input, showNames: Bool) -> Output {
        let language = input.language
        // EN 卡面中轴短语零汉字(今日页 D4 先例):罗马化后的干字作 ganA / ganB 传给方向短语
        // ——该函数的类别只由五行 key 判定,干字只用于显示和日志。双盘表里的干支仍是汉字
        // (§3 决策),小字补带调拼音。
        let displayGanA = displayGan(input.ganA, language: language)
        let displayGanB = displayGan(input.ganB, language: language)

        let phrase = DayMasterRelationPhrase.make(
            ganA: displayGanA, elementA: input.elementA,
            ganB: displayGanB, elementB: input.elementB,
            backendRelation: input.dayMasterRelation
        )

        let sources = input.pillars ?? []
        if sources.isEmpty {
            AppLogger.app.warning(
                "op=pairShareCard.make pillars_missing -> dual table omitted, dayMasters headline only")
        }

        // B 行标签:开关开且有称呼 → 称呼;否则「对方」。发卡人一侧恒「我」。
        let partnerLabel = (showNames ? normalizedAlias(input.partnerAlias) : nil)
            ?? String(localized: "对方")

        return Output(
            brand: brandLine(for: language),
            selfLabel: L10n.PairCard.selfLabel,
            partnerLabel: partnerLabel,
            dualTitle: L10n.Compatibility.dualTitle,
            pillars: sources.map { source in
                Output.Pillar(
                    position: source.position,
                    isDay: source.position == L10n.Compatibility.dualDayPillar,
                    a: side(gan: source.ganA, zhi: source.zhiA,
                            ganElement: source.ganElementA, zhiElement: source.zhiElementA,
                            nayin: source.nayinA, language: language),
                    b: side(gan: source.ganB, zhi: source.zhiB,
                            ganElement: source.ganElementB, zhiElement: source.zhiElementB,
                            nayin: source.nayinB, language: language)
                )
            },
            dayMasters: [
                dayMaster(displayGanA, element: input.elementA, language: language),
                dayMaster(displayGanB, element: input.elementB, language: language),
            ].joined(separator: " · "),
            relationPhrase: phrase.text,
            relationLabel: BaziTerms.display(input.dayMasterRelation, language: language),
            gridTitle: gridTitleLine,
            cards: assessmentCards(input, language: language),
            seasonLine: seasonLine(language: language, now: input.now, calendar: input.calendar),
            tagline: L10n.PairCard.tagline,
            site: site
        )
    }

    /// 一格:干支 + 小字。纳音走 `BaziTerms.display`(繁中取繁体字形,不直接用后端简体串)。
    private static func side(
        gan: String?, zhi: String?, ganElement: String?, zhiElement: String?,
        nayin: String?, language: AppLanguage
    ) -> Output.Side {
        var notes: [String] = []
        if language == .en, let gan, let zhi, let pinyin = BaziTerms.romanized(gan + zhi) {
            notes.append(pinyin)
        }
        if let nayin {
            notes.append(BaziTerms.display(nayin, language: language))
        }
        return Output.Side(gan: gan, zhi: zhi, ganElement: ganElement, zhiElement: zhiElement, notes: notes)
    }

    /// 四张评估卡,顺序同结果页 `AssessmentCardGrid`。五行卡与地支卡用枚举值
    /// (页面上的点名串「对方多 土 · 你多 木」在卡宽下要折行;地支点名串更长),
    /// 生肖卡用点名(「鼠 · 蛇」短)。
    private static func assessmentCards(_ input: Input, language: AppLanguage) -> [Output.Card] {
        var cards: [Output.Card] = []
        if input.fiveElements.isEmpty {
            AppLogger.app.warning(
                "op=pairShareCard.make five_elements_empty -> card omitted")
        } else {
            cards.append(Output.Card(
                title: fiveElementsTitle,
                value: BaziTerms.display(input.fiveElements, language: language),
                explanation: explanationOrNil(input.fiveElements)
            ))
        }
        cards.append(Output.Card(
            title: dayMasterTitle,
            value: BaziTerms.display(input.dayMasterRelation, language: language),
            explanation: explanationOrNil(input.dayMasterRelation)
        ))
        // 生肖 / 地支:缺料(nil / 空串)整张卡不上,与五行卡同一口径——不留「有标题、值空白」的卡
        if let zodiac = input.zodiacMatch, !zodiac.isEmpty {
            cards.append(Output.Card(
                title: zodiacTitle,
                value: input.zodiacDetail ?? BaziTerms.display(zodiac, language: language),
                explanation: explanationOrNil(zodiac)
            ))
        }
        if let branch = input.branchHarmony, !branch.isEmpty {
            cards.append(Output.Card(
                title: branchTitle,
                value: BaziTerms.display(branch, language: language),
                explanation: explanationOrNil(branch)
            ))
        }
        return cards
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
