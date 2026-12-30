import SwiftUI

/// 合盘分享卡预览 sheet(TASK-36.1,2026-12-14 情人节 D4;2026-12-19 改版 P1)。
///
/// 上面是卡片缩略预览(就是渲染好的那张图,等比缩小),中间是「卡上显示称呼」开关
/// (每次打开都默认关,不记忆——D5;对方没有用户自己填的称呼时不显示开关),
/// 下面是 `ShareLink`(SwiftUI `Image` 是 Transferable,带 `SharePreview`)。
/// 拨动开关后重新渲染。
///
/// 渲染:`ImageRenderer` 只在主线程用(同 `Shared/TabIcons.swift`),`scale = 3`。
/// 画布宽恒 360pt:中文 / 繁中 360×640(1080×1920px);英文文案更长,按内容加高
/// (`proposedSize` 高度给 nil),预览固定高度、宽度按图的比例走。内容强制亮色,深色模式下
/// 分享出去的图也是宣纸底。
///
/// **预览只放图,不在 sheet 里再排一遍活的卡面**(2026-12-28):原来预览是卡面视图本身,
/// 用 GeometryReader 量高度 → 写 `@State` → 改缩放 → 再排版。卡面高度落在某些值上时这条回路收不住,
/// 主线程一直在 sheet 弹出的那次排版里打转:点「分享合盘卡」什么都不弹,整个 App 不再响应。
/// 2026-12-29 用旧代码在模拟器里复现:系统「文字大小」调大的中文卡会卡(真机就是这样,当时只有中文字
/// 跟着系统放大);换一份数据,默认字号的英文卡也会卡。整条去掉;渲染也从 `onAppear` 挪到 `task`,
/// 不夹在弹出的那次更新里做。
/// 渲染失败(`renderer.uiImage == nil`)不静默:记日志 + sheet 里一行「合盘卡生成失败,
/// 请重试」,不给分享按钮(没有图可分享)。
struct PairShareSheet: View {
    let input: PairShareCardContent.Input

    /// 「卡上显示称呼」。`@State` 随 sheet 呈现新建,每次打开都从关开始。
    @State private var showNames = false
    /// 渲染好的卡(nil + `renderFailed` = 渲染失败)。
    @State private var rendered: UIImage?
    @State private var renderFailed = false

    /// 输出像素倍率:360×640pt × 3 = 1080×1920px(简 / 繁);英文卡面按内容加高,宽仍 1080px。
    private static let renderScale: CGFloat = 3
    /// 预览高度(pt),宽按图的比例:中文 / 繁中 216×384,英文卡面更高、预览相应更窄。
    /// 375pt 屏宽的 sheet 里放得下。
    private static let previewHeight: CGFloat = 384

    /// 对方有没有用户自己填的称呼(兜底名不算);没有就不显示开关。
    private var canShowNames: Bool {
        PairShareCardContent.normalizedAlias(input.partnerAlias) != nil
    }

    private var content: PairShareCardContent.Output {
        PairShareCardContent.make(input, showNames: showNames && canShowNames)
    }

    var body: some View {
        VStack(spacing: BaziTheme.Spacing.lg) {
            Text(L10n.PairCard.title)
                .font(BaziFont.display(size: 20))
                .tracking(2)
                .foregroundStyle(BaziTheme.ink)
                .padding(.top, BaziTheme.Spacing.md)

            preview

            if canShowNames {
                Toggle(isOn: $showNames) {
                    Text(L10n.PairCard.showNames)
                        .font(BaziFont.body(size: 14))
                        .foregroundStyle(BaziTheme.ink)
                }
                .toggleStyle(InkCheckboxToggleStyle())
            }

            if renderFailed {
                Text(L10n.PairCard.renderFailed)
                    .font(BaziFont.body(size: 14))
                    .foregroundStyle(BaziTheme.destructive)
                    .multilineTextAlignment(.center)
            }

            if let rendered {
                ShareLink(
                    item: Image(uiImage: rendered),
                    preview: SharePreview(L10n.PairCard.title, image: Image(uiImage: rendered))
                ) {
                    HairlineCapsuleChip(text: L10n.PairCard.share)
                }
                .buttonStyle(.plain)
            }

            Spacer(minLength: 0)
        }
        .frame(maxWidth: .infinity)
        .padding(.horizontal, BaziTheme.Spacing.xl)
        .padding(.bottom, BaziTheme.Spacing.lg)
        .background(BaziTheme.cardSurface)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        // 打开时渲染一次,拨动开关再渲染一次
        .task(id: showNames) { render() }
    }

    // MARK: - 预览

    /// 缩略预览:渲染好的那张图等比缩小——看到的就是分享出去的那一张。
    /// 出图前先放一块同样大小的宣纸占位,图到了版面不跳;渲染失败时不放预览,由下方的失败提示说明。
    @ViewBuilder
    private var preview: some View {
        if let rendered {
            Image(uiImage: rendered)
                .resizable()
                .interpolation(.high)
                .scaledToFit()
                .frame(height: Self.previewHeight)
                .accessibilityLabel(L10n.PairCard.title)
        } else if !renderFailed {
            BaziTheme.paper
                .shareCardLightScheme()
                .aspectRatio(PairShareCardView.canvasSize, contentMode: .fit)
                .frame(height: Self.previewHeight)
                .accessibilityHidden(true)
        }
    }

    // MARK: - 渲染

    /// 同步渲染卡面(主线程;画布宽 360pt,高度按内容——中文 / 繁中 640)。失败记日志并显式落到失败态。
    @MainActor
    private func render() {
        let renderer = ImageRenderer(
            content: PairShareCardView(content: content).shareCardLightScheme())
        renderer.proposedSize = ProposedViewSize(width: PairShareCardView.canvasWidth, height: nil)
        renderer.scale = Self.renderScale
        guard let image = renderer.uiImage else {
            AppLogger.app.error(
                "op=pairShareCard.render failed -> renderFailed state (ImageRenderer returned nil)")
            rendered = nil
            renderFailed = true
            return
        }
        renderFailed = false
        rendered = image
    }
}

// MARK: - 强制亮色

extension View {
    /// 分享卡专用:不管系统深浅色,卡面(与出图前的占位)都按亮色宣纸渲染。
    func shareCardLightScheme() -> some View {
        environment(\.colorScheme, .light)
    }
}

// MARK: - 次级 chip

/// hairline capsule chip(浓墨字、细描边、无底色)——与 `HourUnknownGateNotice` 的补时辰
/// CTA 同款样式,用在不该抢主行动的次级入口上(分享入口 / 分享按钮 / 发消息问 TA)。
/// 不用朱红、不用 `PrimaryCTAButton` 实底:合盘结果页的主行动仍是付费解锁。
struct HairlineCapsuleChip: View {
    let text: String

    var body: some View {
        Text(text)
            .font(BaziFont.button(size: 12))
            .tracking(1)
            .foregroundStyle(BaziTheme.ink)
            .padding(.horizontal, 18)
            .padding(.vertical, 8)
            .overlay(Capsule().stroke(BaziTheme.hairline, lineWidth: 0.5))
            .contentShape(Capsule())
    }
}
