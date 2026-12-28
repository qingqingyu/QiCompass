import SwiftUI

/// 3 年流年同步表(D8 + DESIGN.md §Color/§Layout,水墨孤本 hairline 语言)。
///
/// 去卡片化(卡片让位 hairline,同屏 DualPillarsTable/AssessmentCardGrid 同族):
/// kicker 小标 + hairline 行分隔 + 底部 hairline 收边,无容器底色、无圆角描边框,
/// 列头规格与 DualPillarsTable 柱位行一致。DTO 是后端中文真值,显示前经 `rowText` 按语言换写。
///
/// 颜色 + 符号双编码(token 化,不自造颜色;符号不只靠颜色,BP #5 2026-10-01):
/// - 同步走强 → ● jade 文字(吉兆墨青)
/// - 同步承压 → ○ pressureWarning 文字
/// - 运势分化 → ◐ inkMuted
/// - 难以定性 → — inkMuted(从格诚实降级)
struct SyncedFortuneTable: View {
    let synced: [SyncedFortuneDTO]
    /// 对方称呼(2026-09-27 A/B 代号 → 名字;B 列头「{name}的流年」)。
    /// A 列头恒「你的流年/Your cycle」固定文案(命主本人称呼无需注入)。
    let nameB: String

    /// 年份列固定宽(与五行分布区首列同宽),A/B 均分余宽,同步列尾对齐;
    /// 表头与数据行共用同一列框架保证纵向对齐。
    private var yearColumnWidth: CGFloat { ElementBalanceSection.labelColumnWidth }
    private let syncColumnWidth: CGFloat = 78

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(L10n.Compatibility.syncedTitle)
                .font(BaziFont.caption(size: 10))
                .tracking(1.5)
                .foregroundStyle(BaziTheme.inkMutedSecondary)

            VStack(spacing: 0) {
                header

                ForEach(Array(synced.enumerated()), id: \.element.year) { _, sf in
                    Rectangle()
                        .fill(BaziTheme.hairline)
                        .frame(height: 0.5)
                    row(sf)
                }
            }
            .padding(.bottom, 16)
            .overlay(alignment: .bottom) {
                // 段落收边 hairline(与 DualPillarsTable 底部收边同一语言)
                Rectangle()
                    .fill(BaziTheme.hairline)
                    .frame(height: 0.5)
            }
        }
        .fadeIn()
    }

    /// 列头:年份 / 你的流年(A 固定文案) / {B 名}的流年 / 同步(caption2 弱墨,
    /// 同 DualPillarsTable 柱位行;2026-09-27 A/B 代号 → 名字)。
    private var header: some View {
        HStack(spacing: 8) {
            Text(L10n.Compatibility.syncedYear)
                .frame(width: yearColumnWidth, alignment: .leading)
            Text(L10n.Compatibility.syncedYourYear)
                .lineLimit(1)
                .frame(maxWidth: .infinity, alignment: .leading)
            Text(L10n.Compatibility.syncedPersonYear(nameB))
                .lineLimit(1)
                // 兜底名(「对方 · 1990-03-15」)过长时缩字号而非截断
                // (与 DualPillarsTable 行标同款处理)
                .minimumScaleFactor(0.7)
                .frame(maxWidth: .infinity, alignment: .leading)
            Text(L10n.Compatibility.syncedSync)
                .frame(width: syncColumnWidth, alignment: .trailing)
        }
        .font(BaziFont.fixed(.caption2))
        .foregroundStyle(BaziTheme.inkMuted)
        .padding(.top, 2)
        .padding(.bottom, 8)
    }

    /// 单行:年份(SF tabular 数字)+ A + B + 同步状态(符号 + 文字双编码,
    /// 不只靠颜色——BP #5,2026-10-01;色觉无碍与 VoiceOver 都可读)。
    private func row(_ sf: SyncedFortuneDTO) -> some View {
        let mark = SyncMark.syncMark(for: sf.sync)
        let text = Self.rowText(sf)

        return HStack(alignment: .firstTextBaseline, spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                Text(String(sf.year))
                    .font(BaziFont.numeric(size: 13, weight: .medium))
                    .foregroundStyle(BaziTheme.ink)
                if let yearSign = text.yearSign {
                    Text(yearSign)
                        .font(BaziFont.caption(size: 10))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                }
            }
            .frame(width: yearColumnWidth, alignment: .leading)

            Text(text.personA)
                .font(BaziFont.fixed(.caption))
                .foregroundStyle(BaziTheme.ink.opacity(0.85))
                .frame(maxWidth: .infinity, alignment: .leading)

            Text(text.personB)
                .font(BaziFont.fixed(.caption))
                .foregroundStyle(BaziTheme.ink.opacity(0.85))
                .frame(maxWidth: .infinity, alignment: .leading)

            HStack(alignment: .firstTextBaseline, spacing: 4) {
                if let mark {
                    Text(mark.glyph)
                        .font(.system(size: 10, weight: .medium))
                        .foregroundStyle(mark.color)
                }
                Text(text.sync)
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(mark?.color ?? BaziTheme.inkMuted)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .frame(width: syncColumnWidth, alignment: .trailing)
        }
        .padding(.vertical, 10)
    }

    // MARK: 行内文字(中文真值 → 当前语言)

    struct RowText: Equatable {
        /// 流年名("Fire Goat"),写在年份下面。只有英文有:中文「丙子运 丁未年」在两人
        /// 各自的格子里各写一遍,英文词长写不下,而两人的流年本来就是同一个。
        let yearSign: String?
        let personA: String
        let personB: String
        let sync: String
    }

    /// `language` 参数供测试断言;认不出的写法照原文显示并记日志,不猜。
    static func rowText(
        _ sf: SyncedFortuneDTO, language: AppLanguage = AppLanguage.current
    ) -> RowText {
        let sync = BaziTerms.display(sf.sync, language: language)
        switch language {
        case .zh:
            return RowText(yearSign: nil, personA: sf.personA, personB: sf.personB, sync: sync)
        case .zhHant:
            let hant = { (raw: String) in
                raw.replacingOccurrences(of: "运", with: "運")
                    .replacingOccurrences(of: "无", with: "無")
            }
            return RowText(
                yearSign: nil, personA: hant(sf.personA), personB: hant(sf.personB), sync: sync)
        case .en:
            guard let a = englishSigns(sf.personA), let b = englishSigns(sf.personB) else {
                AppLogger.app.warning(
                    "op=compat.synced.unparsed a=\(sf.personA, privacy: .public) b=\(sf.personB, privacy: .public) -> raw"
                )
                return RowText(yearSign: nil, personA: sf.personA, personB: sf.personB, sync: sync)
            }
            return RowText(yearSign: a.year, personA: a.cycle, personB: b.cycle, sync: sync)
        }
    }

    /// 「丙子运 丁未年」→ ("Fire Rat", "Fire Goat");大运未起(「无运 丁未年」)→ "Not started"。
    private static func englishSigns(_ raw: String) -> (cycle: String, year: String)? {
        let parts = raw.split(separator: " ")
        guard parts.count == 2, parts[0].last == "运", parts[1].last == "年",
              let year = sign(parts[1].dropLast()) else { return nil }
        if parts[0] == "无运" { return ("Not started", year) }
        guard let cycle = sign(parts[0].dropLast()) else { return nil }
        return (cycle, year)
    }

    /// 干支 → 天干五行 + 生肖(「丙子」→ "Fire Rat")。
    private static func sign(_ ganzhi: Substring) -> String? {
        let chars = ganzhi.map(String.init)
        guard chars.count == 2, let zodiac = ZodiacHelper.zodiacName(forZhi: chars[1]) else {
            return nil
        }
        return ZodiacHelper.yearSignLabel(
            yearGanElement: ElementColors.ofGan(chars[0]), zodiac: zodiac)
    }

    // MARK: 同步四态符号(iOS 侧映射,后端枚举不动)

    /// 四态:走强 ● / 承压 ○ / 分化 ◐ / 难以定性 —(从格诚实降级态,
    /// 设计稿未画但产品决策必须有)。未知标签 → nil 无符号纯文字
    /// (yuyan 后端结构化 synced 字段时,分化可再拆 ◐/◑ 方向——方向判据
    /// a_good/b_good 后端现成,客户端 DTO 没有,不在本层猜)。
    enum SyncMark {
        case strong
        case pressure
        case diverged
        case unclear

        var glyph: String {
            switch self {
            case .strong: return "●"
            case .pressure: return "○"
            case .diverged: return "◐"
            case .unclear: return "—"
            }
        }

        var color: Color {
            switch self {
            case .strong: return BaziTheme.jade
            case .pressure: return BaziTheme.pressureWarning
            case .diverged, .unclear: return BaziTheme.inkMuted
            }
        }

        static func syncMark(for label: String) -> SyncMark? {
            switch label {
            case "同步走强": return .strong
            case "同步承压": return .pressure
            case "运势分化": return .diverged
            case "难以定性": return .unclear
            default: return nil
            }
        }
    }
}
