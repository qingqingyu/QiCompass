import SwiftUI

/// 合盘分享卡卡面(TASK-36.1,2026-12-14 情人节 D4)。
///
/// 只排版 `PairShareCardContent.Output`——卡面文字全部来自纯函数,这里不拼任何文案。
/// 9:16,画布 360×640pt(`ImageRenderer` scale 3 → 1080×1920px);宣纸底、墨圆、
/// 一枚「合」印(全卡唯一朱红)、右下竖排落款。动画全关:`ImageRenderer` 快照不保证
/// 跑 `onAppear`(`EnsoView(animated: false)` / `SealStamp(stampDelay: nil)`)。
/// 强制亮色由 `PairShareSheet` 在渲染与预览外层注入(`.environment(\.colorScheme, .light)`),
/// 深色模式下分享出去的图也是宣纸底。
struct PairShareCardView: View {
    let content: PairShareCardContent.Output

    /// 画布尺寸(pt)。
    static let canvasSize = CGSize(width: 360, height: 640)

    /// 左右内边距:右下竖排落款占去右缘约 30pt,正文区让开它(320pt 宽的 12.5pt 解释句
    /// 在 32pt 边距下会压到落款)。
    private static let horizontalPadding: CGFloat = 44

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            VStack(spacing: 0) {
                brand
                Spacer(minLength: 24)
                ensoWithSeal
                Spacer(minLength: 28)
                texts
                Spacer(minLength: 24)
                footer
            }
            .frame(maxWidth: .infinity)
            .padding(.horizontal, Self.horizontalPadding)
            .padding(.top, 36)
            .padding(.bottom, 28)

            // 落款:竖排宋体靠右下(品牌指纹之一),悬在页脚上方
            VText(phrase: content.seasonLine, size: 12, tracking: 5, color: BaziTheme.inkMuted)
                .padding(.trailing, 18)
                .padding(.bottom, 64)
                .accessibilityHidden(true)
        }
        .frame(width: Self.canvasSize.width, height: Self.canvasSize.height)
        .background(BaziTheme.paper)
    }

    // MARK: - 区块

    /// 品牌:始终走品牌层宋体(`brush`,EN 界面也不换字形)。
    private var brand: some View {
        HStack {
            Text(content.brand)
                .font(BaziFont.brush(size: 11))
                .tracking(1.5)
                .foregroundStyle(BaziTheme.inkMuted)
            Spacer()
        }
        .accessibilityHidden(true)
    }

    /// 主视觉:墨圆 + 一枚「合」印落在收笔处(合盘双盘表中轴同一语言,放大成卡面主体)。
    private var ensoWithSeal: some View {
        ZStack {
            EnsoView(size: 168, animated: false)
            SealStamp(character: "合", size: 36, rotation: -3, stampDelay: nil)
                .offset(x: 58, y: 56)
        }
        .accessibilityHidden(true)
    }

    /// 两句正文:称呼(可缺)→ 两人日主 → 日主关系 + 解释 → 五行互补 + 解释。
    /// 可缺的区整块不渲染(五行区为空 / 解释查不到 / 称呼关),不放占位。
    @ViewBuilder
    private var texts: some View {
        VStack(spacing: 0) {
            if let names = content.names {
                Text(names)
                    .font(BaziFont.display(size: 13))
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .lineLimit(1)
                    .padding(.bottom, 14)
            }
            Text(content.dayMasters)
                .font(BaziFont.display(size: 28))
                .tracking(AppLanguage.current.isChinese ? 2 : 0)
                .foregroundStyle(BaziTheme.ink)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .padding(.bottom, 18)

            Text(content.relationLine)
                .font(BaziFont.display(size: 15))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.ink)
                .fixedSize(horizontal: false, vertical: true)
            if let explanation = content.relationExplanation {
                Text(explanation)
                    .font(BaziFont.caption(size: 12.5))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 6)
            }

            if let label = content.elementsLabel {
                Text(label)
                    .font(BaziFont.display(size: 15))
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 20)
                if let explanation = content.elementsExplanation {
                    Text(explanation)
                        .font(BaziFont.caption(size: 12.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.top, 6)
                }
            }
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .combine)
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
