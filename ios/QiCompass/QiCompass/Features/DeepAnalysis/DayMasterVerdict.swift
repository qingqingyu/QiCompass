import Foundation

/// 命盘首页四柱下的那句话:「日主丙火，身强。喜金、水、土，忌木、火。」
/// / "Your Day Master is Bǐng Fire, on the strong side. Metal, Water and Earth support you. …"
///
/// 只复述排盘结果,不经 AI。分段给出,五行词由界面着色。
/// 后端 `anchor_sentence` 说的是同一件事,但只有中文,英文界面会冒出整句中文,所以界面不用它。
struct DayMasterVerdict: Equatable {
    struct Segment: Equatable {
        let text: String
        /// 五行词 → 该行;nil = 正文
        var element: ElementColors? = nil
    }

    /// 句子模板(rawValue = Localizable.xcstrings 的键;`%@` = 日主或五行名单)。
    enum Template: String, CaseIterable {
        case strong = "deepanalysis.verdict.strong"
        case weak = "deepanalysis.verdict.weak"
        case balanced = "deepanalysis.verdict.balanced"
        /// 从格:喜忌留空,如实说明
        case special = "deepanalysis.verdict.special"
        case hourUnknown = "deepanalysis.verdict.hourUnknown"
        /// 旺衰取值未登记:只说日主
        case plain = "deepanalysis.verdict.plain"
        /// 英文谓语随单复数变,喜忌各两条;中文两条相同
        case favorableOne = "deepanalysis.verdict.favorable.one"
        case favorableMany = "deepanalysis.verdict.favorable.many"
        case unfavorableOne = "deepanalysis.verdict.unfavorable.one"
        case unfavorableMany = "deepanalysis.verdict.unfavorable.many"
    }

    let segments: [Segment]

    var text: String { segments.map(\.text).joined() }

    /// 日柱歧义(没有日主)→ nil,调用方不渲染,不猜。
    /// `language` / `localized` 供单测逐语言断言,界面走默认值。
    init?(
        response: BaziResponse,
        language: AppLanguage = AppLanguage.current,
        localized: (Template) -> String = { NSLocalizedString($0.rawValue, comment: "") }
    ) {
        guard let day = response.pillars.day else { return nil }

        let opening: Template
        switch response.dayMasterStrength {
        case "strong":          opening = .strong
        case "weak":            opening = .weak
        case "balanced":        opening = .balanced
        case "special_pattern": opening = .special
        case "unknown_hour":    opening = .hourUnknown
        default:
            AppLogger.app.warning(
                "DayMasterVerdict unknown_strength=\(response.dayMasterStrength ?? "nil", privacy: .public)")
            opening = .plain
        }
        var result = Self.fill(localized(opening), with: [Self.dayMaster(day, language: language)])

        // 从格与时辰未知:喜忌留空,开头那句已经说明
        if opening != .special, opening != .hourUnknown {
            let favorable = Self.names(response.favorableElements, language: language)
            let unfavorable = Self.names(response.unfavorableElements, language: language)
            var clauses: [[Segment]] = []
            if !favorable.isEmpty {
                clauses.append(Self.fill(
                    localized(response.favorableElements.count == 1 ? .favorableOne : .favorableMany),
                    with: favorable))
            }
            if !unfavorable.isEmpty {
                clauses.append(Self.fill(
                    localized(response.unfavorableElements.count == 1 ? .unfavorableOne : .unfavorableMany),
                    with: unfavorable))
            }
            // 中文喜忌合成一句、另起一行;英文各自成句,接着往下写
            for (index, clause) in clauses.enumerated() {
                let lead = language.isChinese ? (index == 0 ? "\n" : "，") : " "
                result.append(Segment(text: lead))
                result += clause
            }
            if language.isChinese, !clauses.isEmpty {
                result.append(Segment(text: "。"))
            }
        }
        segments = result
    }

    /// 「丙火」/ "Bǐng Fire"(注音带调,与上方四柱的注音一致)。
    private static func dayMaster(_ day: PillarDTO, language: AppLanguage) -> Segment {
        let element = ElementColors.from(day.ganElement)
        let text: String
        if language.isChinese {
            text = day.gan + (element?.label ?? "")
        } else {
            text = [BaziTerms.romanized(day.gan) ?? day.gan, element?.englishLabel]
                .compactMap { $0 }
                .joined(separator: " ")
        }
        return Segment(text: text, element: element)
    }

    /// 五行名单:「金、水、土」/ "Metal, Water and Earth"。
    private static func names(_ elements: [String], language: AppLanguage) -> [Segment] {
        elements.enumerated().flatMap { index, zh -> [Segment] in
            let name = Segment(
                text: BaziTerms.display(zh, language: language),
                element: ElementColors.fromZh(zh).flatMap(ElementColors.from))
            guard index > 0 else { return [name] }
            let isLast = index == elements.count - 1
            return [Segment(text: language.isChinese ? "、" : isLast ? " and " : ", "), name]
        }
    }

    /// 把 `inserted` 放进模板的 `%@`。
    private static func fill(_ template: String, with inserted: [Segment]) -> [Segment] {
        guard let slot = template.range(of: "%@") else {
            AppLogger.app.error("DayMasterVerdict template_without_slot=\(template, privacy: .public)")
            return [Segment(text: template)]
        }
        let head = Segment(text: String(template[..<slot.lowerBound]))
        let tail = Segment(text: String(template[slot.upperBound...]))
        return ([head] + inserted + [tail]).filter { !$0.text.isEmpty }
    }
}
