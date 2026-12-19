import SwiftUI

// 今日 tab 视觉改版(2026-12-19 拍板,设计事实源 docs/design-ref/today-v2/
// today-redesign.html;修订 2026-11-21 的数字对开 + 纸上气泡场):五行细条
// (今日五行力量,纯色无渐变)+ 今日信号(单行,原解读区信号行与信号双栏合并)
// + 十二时辰谱(两行:上地支、下十神短词)+ 宜 / 忌 / 明日三栏。判定序
// TodayElementRank 沿用(旧五行条 / 对开同款)。
//
// 判定性文案(信号建议/时辰短词/五行总结/喜忌小标)走本文件静态三语表,不进
// xcstrings(对齐 HeroYiShiShenNotes / HeroYiJiColumns 既定模式);chrome 标题走 L10n。

// MARK: - 五行排名(共享纯函数)

/// 五行力量排名:值降序,并列按木火土金水显示序(后端 ELEMENT_ORDER 锚定,
/// 与旧 DailyElementStrengthSection 同款判定序,改须两侧同步)。
enum TodayElementRank {
    static let displayOrder = ["木", "火", "土", "金", "水"]

    /// 只收显示序内的键,按 (值 desc, 显示序 asc) 排;internal 供测试。
    /// 显示序下标在枚举时预携带进元组,排序闭包零强解包(键集演化时排序器安全)。
    static func ranked(_ strength: [String: Int]) -> [(element: String, value: Int)] {
        displayOrder.enumerated()
            .compactMap { idx, el in strength[el].map { (order: idx, element: el, value: $0) } }
            .sorted { $0.value != $1.value ? $0.value > $1.value : $0.order < $1.order }
            .map { ($0.element, $0.value) }
    }
}

// MARK: - 五行细条(纯逻辑)

/// 今日五行细条(2026-12-19 改版,设计事实源 docs/design-ref/today-v2/
/// today-redesign.html .wx):五行力量一行一条,条长 = 值 / 100。后端
/// `compute_day_element_strength` 已把最高项归一到 100,客户端不再二次归一。
/// guard 沿用旧数字对开:有效键 <2 / 最高值 ≤ 0 / 全相等 → nil(宿主整块隐藏,
/// 没有可比的分布就不画)。internal 供 TodayVizLayoutTests。
struct TodayElementBars: Equatable {
    struct Row: Equatable {
        let element: String
        let value: Int
        /// 条长比例 = 值 / 100,夹到 0…1(0 = 空轨道,诚实呈现「今日无此行」)。
        let fraction: CGFloat
        /// 该五行的今日信号方向 "up" / "down";day_signal 未命中 = nil(不标喜忌,
        /// 不编喜忌语义)。
        let signal: String?
    }

    /// 行序 = TodayElementRank.ranked(值降序,并列按木火土金水显示序)。
    let rows: [Row]

    static func make(strength: [String: Int], daySignal: [DaySignalItemDTO]?) -> TodayElementBars? {
        let ranked = TodayElementRank.ranked(strength)
        guard ranked.count >= 2,
              ranked.first!.value > 0,
              ranked.first!.value != ranked.last!.value else { return nil }
        let rows = ranked.map { entry in
            Row(
                element: entry.element,
                value: entry.value,
                fraction: fraction(for: entry.value),
                signal: (daySignal ?? []).first { $0.element == entry.element }?.direction
            )
        }
        return TodayElementBars(rows: rows)
    }

    /// 条长比例:值 / 100,夹到 0…1(口径 6)。internal 供测试钉夹取。
    static func fraction(for value: Int) -> CGFloat {
        min(max(Double(value) / 100.0, 0), 1)
    }

    /// 一句总结(口径 5):最旺 / 最弱有并列时**全部列出**,并列内部按木火土金水
    /// 显示序排。zh / zh-hant「水最旺，土、金最弱。」(「最旺 / 最弱」繁简同形),
    /// EN「Strongest: Water · Weakest: Earth, Metal」。
    func summary(language: AppLanguage = AppLanguage.current) -> String {
        let values = rows.map(\.value)
        guard let maxValue = values.max(), let minValue = values.min() else { return "" }
        func names(_ items: [Row]) -> String {
            let list = Self.displayOrdered(items).map { BaziTerms.display($0.element, language: language) }
            return list.joined(separator: language.isChinese ? "、" : ", ")
        }
        let strongest = names(rows.filter { $0.value == maxValue })
        let weakest = names(rows.filter { $0.value == minValue })
        switch language {
        case .zh, .zhHant:
            return "\(strongest)最旺，\(weakest)最弱。"
        case .en:
            return "Strongest: \(strongest) · Weakest: \(weakest)"
        }
    }

    /// 并列组内按显示序(木火土金水)排,不按值序。
    private static func displayOrdered(_ items: [Row]) -> [Row] {
        let order = TodayElementRank.displayOrder
        return items.sorted { a, b in
            let ia = order.firstIndex(of: a.element) ?? order.count
            let ib = order.firstIndex(of: b.element) ?? order.count
            return ia < ib
        }
    }

    /// 右上小注「{十神}主事」:原数字对开小注在干支字匹配不上时的那一支。细条
    /// 不逐行标干支字,统一只显流日十神,不猜。EN「{relation} presides」。
    static func headerNote(dayRelation: String, language: AppLanguage = AppLanguage.current) -> String {
        let relation = BaziTerms.display(dayRelation, language: language)
        switch language {
        case .zh, .zhHant: return "\(relation)主事"
        case .en: return "\(relation) presides"
        }
    }

    /// 喜 / 忌小标(口径 7):↓「忌」/ ↑「喜」;EN「Unfav.」/「Fav.」。
    static func tagText(direction: String, language: AppLanguage = AppLanguage.current) -> String {
        switch (language, direction) {
        case (.en, "up"): return "Fav."
        case (.en, _): return "Unfav."
        case (_, "up"): return "喜"
        case (_, _): return "忌"
        }
    }

    /// 五行取色(今日五行细条的五行字与条填充用;今日信号区按方向取 jade /
    /// cinnabar,不取五行色):HaloColors 主色(2026-11-21 起今日 tab 的五行
    /// 取色源,比 ElementColors 饱和),未知键回落 inkMuted。
    static func elementColor(_ element: String) -> Color {
        ElementColors.fromZh(element).flatMap { HaloColors.main($0) } ?? BaziTheme.inkMuted
    }

    /// a11y 合并朗读(整块一个元素):逐行「水 100」「木 50 忌」,再接总结。
    func accessibilityLabel(language: AppLanguage = AppLanguage.current) -> String {
        let zh = language.isChinese
        let sep = zh ? "、" : ", "
        let lines = rows.map { row -> String in
            var s = "\(BaziTerms.display(row.element, language: language)) \(row.value)"
            if let dir = row.signal {
                if zh {
                    s += dir == "up" ? " 喜" : " 忌"
                } else {
                    s += dir == "up" ? " favorable" : " unfavorable"
                }
            }
            return s
        }
        return lines.joined(separator: sep) + "; " + summary(language: language)
    }
}

// MARK: - 流日干支字匹配(今日信号用)

/// 流日天干/地支字与五行的匹配(纯展示查表,非历法计算):干优先于支
/// (天干是主气)。都不匹配返回 nil。
enum TodayPillarChar {
    static func match(element: String, dayPillar: String) -> Character? {
        guard let key = ElementColors.fromZh(element) else { return nil }
        let chars = Array(dayPillar)
        guard chars.count >= 2 else { return nil }
        if ElementColors.ofGan(String(chars[0])) == key { return chars[0] }
        if ElementColors.ofZhi(String(chars[1])) == key { return chars[1] }
        return nil
    }
}

// MARK: - 五行细条(视图)

/// 今日五行区(HTML .wx):标题行(左「今日五行」小标 + 右「{十神}主事」小注)→
/// 五行细条(每行 28:五行字 | 3pt 纯色条 | 数值 | 喜忌小标,列间距 10)→ 一句总结。
/// 纯色、无渐变、无阴影(DESIGN.md 禁渐变;2026-11-21 气泡场的径向渐变随本次
/// 改版退出)。值 0 不画填充只留空轨道,五行字退 inkMutedSecondary。整块合并为
/// 一个无障碍元素。
struct TodayElementBarsSection: View {
    let bars: TodayElementBars
    let dayRelation: String

    private var isZh: Bool { AppLanguage.current.isChinese }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .firstTextBaseline, spacing: 0) {
                Text(L10n.DailyFortune.barsTitle)
                    .font(.system(size: 13, weight: .medium))
                    .tracking(isZh ? 1.5 : 0)
                    .foregroundStyle(BaziTheme.inkMuted)
                Spacer(minLength: 12)
                Text(verbatim: TodayElementBars.headerNote(dayRelation: dayRelation))
                    .font(.system(size: 12))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .lineLimit(1)
            }
            .padding(.bottom, 6)
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(bars.rows.enumerated()), id: \.offset) { idx, row in
                    barRow(row, isTop: idx == 0)
                }
            }
            Text(verbatim: bars.summary())
                .font(.system(size: 12))
                .foregroundStyle(BaziTheme.inkMuted)
                .padding(.top, 8)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(verbatim: bars.accessibilityLabel()))
    }

    /// 单行:五行字(宋体 16,五行色;值 0 → inkMutedSecondary)| 轨道 | 数值(首行
    /// 浓墨 semibold,其余 inkMuted)| 喜忌小标(11;↓ 朱红 / ↑ 墨青)。
    private func barRow(_ row: TodayElementBars.Row, isTop: Bool) -> some View {
        let color = TodayElementBars.elementColor(row.element)
        let zero = row.value == 0
        return HStack(spacing: 10) {
            Text(verbatim: BaziTerms.display(row.element))
                .font(BaziFont.songDisplay(size: 16))
                .foregroundStyle(zero ? BaziTheme.inkMutedSecondary : color)
                .lineLimit(1)
                .frame(width: Self.elementColumnWidth, alignment: .leading)
            track(color: color, fraction: row.fraction)
            Text(verbatim: "\(row.value)")
                .font(BaziFont.numeric(size: 13, weight: isTop ? .semibold : .regular))
                .foregroundStyle(isTop ? BaziTheme.ink : BaziTheme.inkMuted)
                .lineLimit(1)
                .frame(width: Self.valueColumnWidth, alignment: .trailing)
            Group {
                if let direction = row.signal {
                    Text(verbatim: TodayElementBars.tagText(direction: direction))
                        .font(.system(size: 11))
                        .foregroundStyle(direction == "up" ? BaziTheme.jade : BaziTheme.cinnabar)
                } else {
                    Color.clear
                }
            }
            .lineLimit(1)
            .frame(width: Self.tagColumnWidth, alignment: .trailing)
        }
        .frame(height: 28)
    }

    /// 轨道:高 3,底 ink @ 7%,纯色填充按 fraction 定长;0 值只留空轨道。
    private func track(color: Color, fraction: CGFloat) -> some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Rectangle().fill(BaziTheme.ink.opacity(0.07))
                if fraction > 0 {
                    Rectangle().fill(color).frame(width: geo.size.width * fraction)
                }
            }
        }
        .frame(height: 3)
    }

    /// 五行字列宽:zh 族单字 22(HTML 网格首列);EN 是整词,系统衬线 16pt 下
    /// 「Water」「Wood」约 50pt(44 会截成「Wat…」,2026-12-20 截图实测),给 60,
    /// 各行轨道起点才对得齐。
    private static var elementColumnWidth: CGFloat { AppLanguage.current.isChinese ? 22 : 60 }

    /// 喜忌小标列宽(口径 7):zh 族 18;EN「Unfav.」11pt 约 30pt,给 44 以不截断为准。
    private static var tagColumnWidth: CGFloat { AppLanguage.current.isChinese ? 18 : 44 }

    /// 数值列宽:HTML 网格第三列 34px,右对齐;tabular 13pt 下三位数约 23pt 装得下
    /// (后端归一后恒 0…100)。
    private static let valueColumnWidth: CGFloat = 34
}

// MARK: - 今日信号(纯逻辑)

/// 今日信号内容(2026-12-19 改版,合并原解读区的「今日信号」行与信号双栏;设计
/// 事实源 docs/design-ref/today-v2/today-redesign.html .signal):第一行 = 逐条
/// 「丁火↓」(↑ 在前、↓ 在后),其后每个出现过的方向一句建议。day_signal 空
/// (时辰未知 / 从格 / 无交集)时第一行只显流日五行、不标箭头,并由宿主给的注释
/// 说明原因。dayElements 与 day_signal 都缺(老后端 / 老快照)→ nil,整块不渲染。
/// internal 供 TodayVizLayoutTests。
struct TodaySignalModel: Equatable {
    struct Item: Equatable {
        /// 展示文本:zh「丁火↓」/「火↓」;EN「Ding Fire ↓」/「Fire ↓」;无方向不带箭头。
        let text: String
        /// 流日五行(后端简体键;a11y「喜用 火 / 忌神 木」用)。
        let element: String
        /// "up" / "down";nil = 无方向(day_signal 空,只显五行)。
        let direction: String?
    }

    let items: [Item]
    /// 建议句(逐行):↑ 一句、↓ 一句,只有一个方向就一句;无方向 → 空。
    let adviceLines: [String]
    /// 降级注释(仅 day_signal 空且宿主给出时)。
    let note: String?

    static func make(
        dayElements: DayElementsDTO?,
        daySignal: [DaySignalItemDTO]?,
        dayPillar: String,
        signalNote: String?,
        language: AppLanguage = AppLanguage.current
    ) -> TodaySignalModel? {
        let signal = daySignal ?? []
        if signal.isEmpty {
            guard let elements = dayElements else { return nil }
            let items = uniqueElements(elements).map {
                Item(text: BaziTerms.display($0, language: language), element: $0, direction: nil)
            }
            return TodaySignalModel(items: items, adviceLines: [], note: signalNote)
        }
        // ↑ 在前、↓ 在后;方向非 "up" 一律按 "down"(与旧双栏 isUp 判定同口径)
        let ordered = signal.filter { $0.direction == "up" } + signal.filter { $0.direction != "up" }
        let items = ordered.map { item in
            Item(
                text: itemText(item, dayPillar: dayPillar, language: language),
                element: item.element,
                direction: item.direction == "up" ? "up" : "down"
            )
        }
        var adviceLines: [String] = []
        if ordered.contains(where: { $0.direction == "up" }) {
            adviceLines.append(TodaySignalAdvice.text(isUp: true, language: language))
        }
        if ordered.contains(where: { $0.direction != "up" }) {
            adviceLines.append(TodaySignalAdvice.text(isUp: false, language: language))
        }
        return TodaySignalModel(items: items, adviceLines: adviceLines, note: nil)
    }

    /// 单条文本:流日干支字匹配得上 →「丁火↓」(干优先于支,主气);匹配不上只显
    /// 五行「火↓」。EN = 干支字拼音 + 五行英文名「Ding Fire ↓」(零汉字)。
    static func itemText(
        _ item: DaySignalItemDTO, dayPillar: String, language: AppLanguage = AppLanguage.current
    ) -> String {
        let arrow = item.direction == "up" ? "↑" : "↓"
        let element = BaziTerms.display(item.element, language: language)
        guard let char = TodayPillarChar.match(element: item.element, dayPillar: dayPillar) else {
            return language == .en ? "\(element) \(arrow)" : "\(element)\(arrow)"
        }
        switch language {
        case .zh, .zhHant:
            return "\(char)\(item.element)\(arrow)"
        case .en:
            guard let latin = BaziTerms.romanizedHyphen(String(char)) else {
                return "\(element) \(arrow)"
            }
            return "\(latin) \(element) \(arrow)"
        }
    }

    /// 流日五行去重(天干五行、地支五行;同五行只列一次)。
    static func uniqueElements(_ elements: DayElementsDTO) -> [String] {
        var seen: Set<String> = []
        var out: [String] = []
        for elem in [elements.stemElement, elements.branchElement] where !seen.contains(elem) {
            seen.insert(elem)
            out.append(elem)
        }
        return out
    }
}

// MARK: - 今日信号(视图)

/// 今日信号区(HTML .signal):与解读区三行同构的「标签列 + 值列」。标签列沿用
/// 「今日信号」小标与解读区标签列宽,与值列**首行基线对齐**(同解读区领域行
/// `.firstTextBaseline`;HTML `.signal .label` 的 padding-top:4px 是配 15px/1.7
/// 行盒的目测对齐——首行是独立 HStack 自然行高,字面搬 4pt 会让标签比首行低
/// 4pt,2026-12-20 review 截图实测后改基线对齐);值列第一行逐条方向短语
/// (sans 13 semibold,↑ 墨青 / ↓ 朱红;无方向时浓墨),其后每个出现过的方向
/// 一句建议(宋体 15);day_signal 空时第二行起是降级注释(12、inkMuted)。
/// 确定性数据——不随 AI 解读状态隐现(推演中 / 失败降级时照常显示)。
struct TodaySignalSection: View {
    let model: TodaySignalModel

    private var isZh: Bool { AppLanguage.current.isChinese }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(L10n.DailyFortune.insightSignal)
                .font(.system(size: 13, weight: .medium))
                // tracking 1.5 仅 zh 族(EN 列宽预算,同解读区领域行标签注释)
                .tracking(isZh ? 1.5 : 0)
                .foregroundStyle(BaziTheme.inkMuted)
                .lineLimit(1)
                .minimumScaleFactor(0.85)
                .frame(width: DailyInterpretationSection.labelColumnWidth(), alignment: .leading)
            VStack(alignment: .leading, spacing: 6) {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    ForEach(Array(model.items.enumerated()), id: \.offset) { _, item in
                        itemText(item)
                    }
                }
                ForEach(Array(model.adviceLines.enumerated()), id: \.offset) { _, advice in
                    Text(verbatim: advice)
                        .font(BaziFont.songDisplay(size: 15))
                        .foregroundStyle(BaziTheme.ink)
                        .lineSpacing(6)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if let note = model.note {
                    Text(note)
                        .font(.system(size: 12))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    /// 单条:无方向的裸 ↑↓ 对 VoiceOver 只是「上/下箭头」字符——合成
    /// 「喜用 火 / 忌神 木」语义朗读(先例 = 解读区旧信号行 / XijiCard chip)。
    private func itemText(_ item: TodaySignalModel.Item) -> some View {
        let color: Color = switch item.direction {
        case "up": BaziTheme.jade
        case "down": BaziTheme.cinnabar
        default: BaziTheme.ink
        }
        let label: String = switch item.direction {
        case "up": "\(L10n.DeepChart.xijiFavorableA11y) \(BaziTerms.display(item.element))"
        case "down": "\(L10n.DeepChart.xijiUnfavorableA11y) \(BaziTerms.display(item.element))"
        default: BaziTerms.display(item.element)
        }
        return Text(verbatim: item.text)
            .font(.system(size: 13, weight: .semibold))
            .foregroundStyle(color)
            .fixedSize()
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(label)
    }
}

/// 信号建议短句(方向级,三语静态表;LLM 不参与——判断性内容查表)。
enum TodaySignalAdvice {
    static func text(isUp: Bool, language: AppLanguage = AppLanguage.current) -> String {
        switch (language, isUp) {
        case (.zh, true): return "顺势而行，重要的事放今天。"
        case (.zhHant, true): return "順勢而行，重要的事放今天。"
        case (.en, true): return "Go with it — save the big moves for today."
        case (.zh, false): return "精力折损快，日程留白。"
        case (.zhHant, false): return "精力折損快，日程留白。"
        case (.en, false): return "Energy drains fast — keep the day light."
        }
    }
}

// MARK: - 十二时辰谱

/// 十二时辰谱(11-merged .hours-line;**2026-12-19 改两行**,today-v2 .hours):
/// 上下 1pt ink 线,12 格均分,每格上地支、下十神短词——「子 / 同、丑 / 劫 …」,
/// 比挤在一行好认;当前时辰两行同为 cinnabar + semibold(朱红「当前时辰点」是
/// BaziTheme 注释明准的用途;两行同色已够指认,不再加 ◂)。仅 businessDate =
/// 今天才标当前;EN 维持单行地支拼音(十神全名一行放不下,且解读段已有;基座
/// 零汉字)。
struct TodayHourLineSection: View {
    let hourPillars: [HourPillarDTO]
    /// 服务端恒 null;客户端本地算(businessDate 为今天时)。
    var currentHourIndex: Int?
    var isToday: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Rectangle().fill(BaziTheme.ink).frame(height: 1)
            HStack(alignment: .top, spacing: 0) {
                ForEach(Array(hourPillars.enumerated()), id: \.offset) { idx, pillar in
                    cell(pillar, isCurrent: idx == resolvedCurrentIndex)
                }
            }
            .padding(.vertical, 12)
            Rectangle().fill(BaziTheme.ink).frame(height: 1)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(verbatim: a11yLabel))
    }

    private var resolvedCurrentIndex: Int? {
        isToday ? currentHourIndex : nil
    }

    /// 单格:zh 族两行(上地支 12、下十神短词 10、行距 3),当前时辰两行同为朱红
    /// semibold;EN 单行拼音与改版前一致。十神短词查不到(未知关系,HourRelationShort
    /// 会记日志)时以空格占位,保持 12 格等高。
    @ViewBuilder
    private func cell(_ pillar: HourPillarDTO, isCurrent: Bool) -> some View {
        let mainFont = Font.system(size: 12, weight: isCurrent ? .semibold : .regular)
        let mainColor = isCurrent ? BaziTheme.cinnabar : BaziTheme.inkMuted
        if AppLanguage.current == .en {
            Text(verbatim: BaziTerms.romanizedHyphen(pillar.hour) ?? pillar.hour)
                .font(mainFont)
                .foregroundStyle(mainColor)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .frame(maxWidth: .infinity)
        } else {
            VStack(spacing: 3) {
                Text(verbatim: pillar.hour)
                    .font(mainFont)
                    .foregroundStyle(mainColor)
                Text(verbatim: HourRelationShort.short(pillar.relation) ?? " ")
                    .font(.system(size: 10, weight: isCurrent ? .semibold : .regular))
                    .foregroundStyle(isCurrent ? BaziTheme.cinnabar : BaziTheme.inkMutedSecondary)
            }
            .lineLimit(1)
            .minimumScaleFactor(0.7)
            .frame(maxWidth: .infinity)
        }
    }

    private var a11yLabel: String {
        let isEn = AppLanguage.current == .en
        let sep = AppLanguage.current.isChinese ? "、" : ", "
        // EN 与可见 cell 同口径:地支走拼音(D4 基座零汉字),十神走 EN 词表
        let parts = hourPillars.map { p -> String in
            let hour = isEn ? (BaziTerms.romanizedHyphen(p.hour) ?? p.hour) : p.hour
            return "\(hour) \(BaziTerms.display(p.relation))"
        }
        var out = parts.joined(separator: sep)
        if let idx = resolvedCurrentIndex, hourPillars.indices.contains(idx) {
            let hour = isEn ? (BaziTerms.romanizedHyphen(hourPillars[idx].hour)
                ?? hourPillars[idx].hour) : hourPillars[idx].hour
            out += isEn ? ", now \(hour)" : ",当前 \(hour)时"
        }
        return out
    }
}

/// 十神单字短词(时辰谱密度用;键集合 == BaziTerms.tenGods zh 键(11),
/// 由 TodayVizLayoutTests 守护;两表键都是后端简体十神(决策 7 不翻译),
/// 只有值转繁——对齐 HeroYiJiColumns mappingZh/mappingHant 先例)。
enum HourRelationShort {
    static let zh: [String: String] = [
        "比肩": "同", "劫财": "劫", "食神": "食", "伤官": "伤",
        "偏财": "财", "正财": "才", "七杀": "杀", "偏官": "杀",
        "正官": "官", "正印": "印", "偏印": "枭",
    ]
    static let hant: [String: String] = [
        "比肩": "同", "劫财": "劫", "食神": "食", "伤官": "傷",
        "偏财": "財", "正财": "才", "七杀": "殺", "偏官": "殺",
        "正官": "官", "正印": "印", "偏印": "梟",
    ]

    static func short(_ relation: String, language: AppLanguage = AppLanguage.current) -> String? {
        let table = language == .zhHant ? hant : zh
        if let hit = table[relation] { return hit }
        AppLogger.app.warning(
            "op=hourRelationShort.lookupMiss relation=\(relation, privacy: .public) -> omit"
        )
        return nil
    }
}

// MARK: - 宜/忌/明日 三栏

/// 底部三栏(11-merged .bottom):宜/忌复用 HeroYiJiColumns 静态十神查表
/// (2026-11-21 拍板:不换后端黄历),第三栏 = tomorrowPreview(日柱 + 十神 + 冲)。
struct TodayBottomColumnsSection: View {
    let dayRelation: String
    let tomorrow: TomorrowPreviewDTO

    private var isEn: Bool { AppLanguage.current == .en }

    var body: some View {
        let pair = Self.yiJiPair(dayRelation)
        HStack(alignment: .top, spacing: 14) {
            yiJiColumn(header: isEn ? "Do" : "宜", isYi: true, items: pair.yi)
            yiJiColumn(header: isEn ? "Don't" : "忌", isYi: false, items: pair.ji)
            tomorrowColumn
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(verbatim: a11yLabel(pair: pair)))
    }

    /// 查表(HeroYiJiColumns 同款防御:miss 记日志 fallback,不静默)。
    static func yiJiPair(_ dayRelation: String) -> (yi: [String], ji: [String]) {
        if let matched = HeroYiJiColumns.mapping[dayRelation] {
            return matched
        }
        AppLogger.app.warning(
            "op=todayBottomColumns.lookupMiss day_relation=\(dayRelation, privacy: .public) -> fallback"
        )
        return HeroYiJiColumns.fallback
    }

    private func yiJiColumn(header: String, isYi: Bool, items: [String]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            columnHeader(header, tint: isYi ? BaziTheme.jade : BaziTheme.cinnabar)
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                    Text(item)
                        .font(BaziFont.songDisplay(size: isEn ? 11 : 12))
                        .foregroundStyle(BaziTheme.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.85)
                        .padding(.vertical, 3)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    /// 三栏表头(11-merged .bt .k):统一小标 + 表头下 hairline(标签与词条分家,
    /// 同旧 HeroYiJiColumns 表头下线先例)。
    private func columnHeader(_ text: String, tint: Color) -> some View {
        Text(text)
            .font(.system(size: 13, weight: .medium))
            .tracking(1.5)
            .foregroundStyle(tint)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.bottom, 4)
            .overlay(alignment: .bottom) {
                Rectangle().fill(BaziTheme.hairline).frame(height: 1)
            }
    }

    /// 明日栏:日柱(宋体)+ 十神 + 冲(chong nil → 只显十神,tomorrowPreview
    /// DTO 非可选,无栏级空态)。
    private var tomorrowColumn: some View {
        VStack(alignment: .leading, spacing: 8) {
            columnHeader(L10n.DailyFortune.tomorrowTitle, tint: BaziTheme.inkMuted)
            VStack(alignment: .leading, spacing: 4) {
                if isEn {
                    Text(verbatim: BaziTerms.romanizedHyphen(tomorrow.dayPillar) ?? tomorrow.dayPillar)
                        .font(BaziFont.songDisplay(size: 13))
                        .foregroundStyle(BaziTheme.ink)
                    Text(verbatim: BaziTerms.display(tomorrow.dayRelation, language: .en))
                        .font(.system(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                } else {
                    Text(verbatim: tomorrow.dayPillar)
                        .font(BaziFont.songDisplay(size: 13))
                        .foregroundStyle(BaziTheme.ink)
                    Text(verbatim: BaziTerms.display(tomorrow.dayRelation))
                        .font(.system(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
                if let chong = tomorrow.dayChong {
                    Text(verbatim: chongText(chong))
                        .font(.system(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
            }
        }
    }

    private func chongText(_ chong: String) -> String {
        switch AppLanguage.current {
        case .zh: return "冲\(chong)"
        case .zhHant: return "沖\(chong)"
        case .en:
            let zodiac = ZodiacHelper.zodiacName(forZhi: chong)
            return zodiac.map { "clashes \($0)" } ?? "clashes \(chong)"
        }
    }

    private func a11yLabel(pair: (yi: [String], ji: [String])) -> String {
        let sep = AppLanguage.current.isChinese ? "、" : ", "
        // EN 干支走拼音(D4 基座零汉字,与明日栏可见层/时辰谱 a11y 同口径)
        let pillar = isEn
            ? (BaziTerms.romanizedHyphen(tomorrow.dayPillar) ?? tomorrow.dayPillar)
            : tomorrow.dayPillar
        return "\(L10n.DailyFortune.yiLabel) \(pair.yi.joined(separator: sep))\(sep)"
            + "\(L10n.DailyFortune.jiLabel) \(pair.ji.joined(separator: sep))\(sep)"
            + "\(L10n.DailyFortune.tomorrowTitle) \(pillar) "
            + BaziTerms.display(tomorrow.dayRelation)
            + (tomorrow.dayChong.map { " " + chongText($0) } ?? "")
    }
}
