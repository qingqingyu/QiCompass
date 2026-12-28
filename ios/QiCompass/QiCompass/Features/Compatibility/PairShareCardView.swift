import SwiftUI

/// 合盘分享卡卡面(TASK-36.1,2026-12-14 情人节 D4;2026-12-19 改版「P1 · 四柱全上」)。
///
/// 只排版 `PairShareCardContent.Output`——卡面文字全部来自纯函数,这里不拼任何文案。
/// 版式照合盘结果页顶部的样子(`DualPillarsTable` / `AssessmentCardGrid` 同款字号、细线、
/// 五行着色):双盘对比(中轴一枚「合」印,全卡唯一朱红)→ 四张评估卡;右上竖排落款。
/// 对比板:`docs/design-ref/hepan-card/board-v2.html`。
///
/// 画布宽恒 360pt。中文 / 繁中内容恒装进 640(9:16);英文文案更长(评估卡标题是全大写
/// 长词、解释 50–75 字符),在 `minHeight` 640 之上按内容加高——`PairShareSheet` 以
/// `proposedSize(width: 360, height: nil)` 渲染,预览直接缩放渲染好的图。
/// 动画全关:`ImageRenderer` 快照不保证跑 `onAppear`(`SealStamp(stampDelay: nil)`)。
/// 强制亮色由 `PairShareSheet` 在渲染与预览外层注入(`.environment(\.colorScheme, .light)`),
/// 深色模式下分享出去的图也是宣纸底。
struct PairShareCardView: View {
    let content: PairShareCardContent.Output

    /// 画布宽(pt),恒定。
    static let canvasWidth: CGFloat = 360
    /// 画布最小高(pt):中文 / 繁中即最终高度;英文按内容加高。
    static let canvasMinHeight: CGFloat = 640
    /// 中文 / 繁中的画布尺寸(360×640,`ImageRenderer` scale 3 → 1080×1920px)。英文卡面可能更高,
    /// 实际高度以渲染产物为准。
    static var canvasSize: CGSize { CGSize(width: canvasWidth, height: canvasMinHeight) }

    private enum Metrics {
        /// 左右内边距(品牌行与页脚)。
        static let sideInset: CGFloat = 28
        /// 正文区右缘比左缘多让出的量:右上竖排落款占去右缘约 12pt 字宽 + 两侧余量。
        static let signatureInset: CGFloat = 16
        static let topInset: CGFloat = 72
        static let bottomInset: CGFloat = 28
        /// 评估卡解释句字号(页面上是 12;卡宽 115pt 一列,12pt 三行变四行会顶到页脚)。
        static let explanationSize: CGFloat = 11
        /// 中轴短语的最大宽:英文短语长,不设上限会把两侧细线挤没。
        static let axisTextMaxWidth: CGFloat = 220
    }

    var body: some View {
        VStack(spacing: 0) {
            if content.pillars.isEmpty {
                headlineFallback
            } else {
                dualTable
            }
            assessmentGrid
                .padding(.top, BaziTheme.Spacing.lg)
            Spacer(minLength: 20)
            footer
        }
        .padding(.top, Metrics.topInset)
        .padding(.bottom, Metrics.bottomInset)
        .padding(.horizontal, Metrics.sideInset)
        .frame(width: Self.canvasWidth)
        .frame(minHeight: Self.canvasMinHeight)
        .overlay(alignment: .topLeading) {
            brand
        }
        .overlay(alignment: .topTrailing) {
            signature
        }
        .background(BaziTheme.paper)
    }

    // MARK: - 区块

    /// 品牌:始终走品牌层宋体(`brush`,EN 界面也不换字形)。
    private var brand: some View {
        Text(content.brand)
            .font(BaziFont.brush(size: 11))
            .tracking(1.5)
            .foregroundStyle(BaziTheme.inkMuted)
            .padding(.top, 36)
            .padding(.leading, Metrics.sideInset)
            .accessibilityHidden(true)
    }

    /// 落款:竖排宋体靠右上,悬在双盘表右缘外(正文区已让开 `signatureInset`)。
    private var signature: some View {
        VText(phrase: content.seasonLine, size: 12, tracking: 5, color: BaziTheme.inkMuted)
            .padding(.top, Metrics.topInset + 4)
            .padding(.trailing, 23)
            .accessibilityHidden(true)
    }

    /// 双盘对比:柱位行 → A 行 → 中轴(「合」印 + 方向短语)→ B 行 → 底部收边(同 `DualPillarsTable`)。
    private var dualTable: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(content.dualTitle)
                .font(BaziFont.caption(size: 10))
                .tracking(1.5)
                .foregroundStyle(BaziTheme.inkMutedSecondary)

            VStack(spacing: 10) {
                HStack(alignment: .top, spacing: 8) {
                    ForEach(content.pillars) { pillar in
                        Text(pillar.position)
                            .font(BaziFont.fixed(.caption2))
                            .foregroundStyle(pillar.isDay ? BaziTheme.ink : BaziTheme.inkMuted)
                            .lineLimit(1)
                            .minimumScaleFactor(0.7)
                            .frame(maxWidth: .infinity)
                    }
                }
                personRow(label: content.selfLabel, side: \.a)
                axis
                personRow(label: content.partnerLabel, side: \.b)
            }
            .padding(.bottom, 16)
            .overlay(alignment: .bottom) {
                Rectangle()
                    .fill(BaziTheme.hairline)
                    .frame(height: 0.5)
            }
        }
        .padding(.trailing, Metrics.signatureInset)
    }

    /// 双盘源缺失时的退路:kicker + 「甲木 · 丁火」标题行(不放空表、不放占位格)。
    private var headlineFallback: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(content.dualTitle)
                .font(BaziFont.caption(size: 10))
                .tracking(1.5)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Text(content.dayMasters)
                .font(BaziFont.display(size: 28))
                .tracking(AppLanguage.current.isChinese ? 2 : 0)
                .foregroundStyle(BaziTheme.ink)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        }
        .padding(.trailing, Metrics.signatureInset)
    }

    /// 一人的行:行首称呼一行 + 四格(日柱格 hairline 描边强调)。
    private func personRow(
        label: String, side: KeyPath<PairShareCardContent.Output.Pillar, PairShareCardContent.Output.Side>
    ) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label)
                .font(.system(size: 9, weight: .semibold))
                .foregroundStyle(BaziTheme.inkMuted)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            HStack(alignment: .top, spacing: 8) {
                ForEach(content.pillars) { pillar in
                    pillarCell(pillar[keyPath: side])
                        .frame(maxWidth: .infinity)
                        .dayColumnEmphasis(isDay: pillar.isDay)
                }
            }
        }
    }

    /// 单人柱单元格:干支(宋体,逐字五行着色)+ 小字(中文纳音 / 英文拼音 + 纳音释义)。
    /// 干支缺失 → dashed 圆位留白,不渲染占位干支(同 `DualPillarsTable` 语义)。
    private func pillarCell(_ side: PairShareCardContent.Output.Side) -> some View {
        VStack(spacing: 2) {
            if let gan = side.gan, let zhi = side.zhi {
                HStack(spacing: 2) {
                    Text(gan)
                        .foregroundStyle(BaziTheme.elementColor(side.ganElement ?? ""))
                    Text(zhi)
                        .foregroundStyle(BaziTheme.elementColor(side.zhiElement ?? ""))
                }
                .font(BaziFont.ganzhi(size: 16))
            } else {
                Circle()
                    .stroke(
                        BaziTheme.hairlineDashed,
                        style: StrokeStyle(lineWidth: 1, dash: [4, 3])
                    )
                    .frame(width: 18, height: 18)
            }
            ForEach(side.notes, id: \.self) { note in
                Text(note)
                    .font(.system(size: 9))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
        }
    }

    /// 中轴:细线 —「合」印 + 日主方向短语 — 细线。短语块提高布局优先级:
    /// 否则 HStack 把三份等分,英文长短语会被压成窄条折三行。
    private var axis: some View {
        HStack(spacing: 10) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
            VStack(spacing: 3) {
                SealStamp(character: "合", size: 22, rotation: -3, stampDelay: nil)
                Text(content.relationLine)
                    .font(BaziFont.caption(size: 10))
                    // EN 混排句不带字距(大字距只留给全大写,DESIGN.md 09-28;同 DualPillarsTable 中轴)
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: Metrics.axisTextMaxWidth)
            }
            .layoutPriority(1)
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
        }
    }

    /// 四张评估卡 2×2(同 `AssessmentCardGrid`:hairline 左线格,无卡片底)。
    /// 用 HStack 逐行排,不用 LazyVGrid:懒加载网格是给滚动列表用的,高度靠估算、可能随
    /// 可见范围变;这里最多四张卡,出图又按内容定高,要一次排定(2026-12-28)。
    private var assessmentGrid: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(content.gridTitle)
                .font(BaziFont.caption(size: 10))
                .tracking(1.5)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            VStack(spacing: 10) {
                ForEach(Array(stride(from: 0, to: content.cards.count, by: 2)), id: \.self) { index in
                    HStack(alignment: .top, spacing: 10) {
                        assessmentCard(content.cards[index])
                        if index + 1 < content.cards.count {
                            assessmentCard(content.cards[index + 1])
                        } else {
                            // 单数张:右边空着,左边那张仍占半宽
                            Color.clear.frame(maxWidth: .infinity, maxHeight: 0)
                        }
                    }
                }
            }
        }
        .padding(.trailing, Metrics.signatureInset)
    }

    private func assessmentCard(_ card: PairShareCardContent.Output.Card) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(card.title)
                .font(BaziFont.caption(size: 10))
                .tracking(2)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Text(card.value)
                .font(BaziFont.display(size: 14))
                .foregroundStyle(BaziTheme.ink)
            if let explanation = card.explanation {
                Text(explanation)
                    .font(BaziFont.caption(size: Metrics.explanationSize))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .overlay(alignment: .leading) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(width: 0.5)
        }
    }

    /// 页脚:「不打分 · 只讲清楚」+ 域名,上缘 hairline 收边。
    private var footer: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(content.tagline)
                .font(BaziFont.caption(size: 10))
                .tracking(1)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Spacer()
            Text(content.site)
                .font(BaziFont.latinCaps(size: 9.5))
                .tracking(1)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
        .padding(.top, 12)
        .overlay(alignment: .top) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
        }
        .accessibilityHidden(true)
    }
}
