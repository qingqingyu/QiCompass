import SwiftUI

/// 合盘分享卡预览 sheet(TASK-36.1,2026-12-14 情人节 D4;2026-12-19 改版 P1)。
///
/// 上面是卡片缩略预览(同一个视图按比例缩小),中间是「卡上显示称呼」开关
/// (每次打开都默认关,不记忆——D5;对方没有用户自己填的称呼时不显示开关),
/// 下面是 `ShareLink`(SwiftUI `Image` 是 Transferable,带 `SharePreview`)。
/// 拨动开关后重新渲染。
///
/// 渲染:`ImageRenderer` 只在主线程用(同 `Shared/TabIcons.swift`),`scale = 3`。
/// 画布宽恒 360pt:中文 / 繁中 360×640(1080×1920px);英文文案更长,按内容加高
/// (`proposedSize` 高度给 nil),预览随之按高度封顶缩放。内容强制亮色,深色模式下
/// 分享出去的图也是宣纸底。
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
    /// 预览缩放上限(216×384pt,375pt 屏宽的 sheet 里放得下)。
    private static let previewScaleLimit: CGFloat = 0.6
    /// 预览高度上限(pt):英文卡面更高时改按高度封顶,保持等比。
    private static let previewMaxHeight: CGFloat = 384
    /// 预览用:卡面自然高度(中文 / 繁中 640;英文按内容加高)。nil = 尚未量到,先按 640 占位。
    @State private var previewCanvasHeight: CGFloat?

    /// 实际预览缩放:中文 / 繁中取上限;英文卡面更高时按高度封顶。
    private var previewScale: CGFloat {
        min(Self.previewScaleLimit, Self.previewMaxHeight / (previewCanvasHeight ?? PairShareCardView.canvasMinHeight))
    }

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
        .onAppear(perform: render)
        .onChange(of: showNames) { _, _ in render() }
    }

    // MARK: - 预览

    /// 缩略预览:同一个卡面视图,强制亮色,等比缩小。高度取卡面的自然高度
    /// (`fixedSize` 竖向 + GeometryReader 回传),中文 / 繁中即 640,英文更高时整张等比缩小。
    private var preview: some View {
        let canvas = PairShareCardView.canvasSize
        let height = previewCanvasHeight ?? canvas.height
        let scale = previewScale
        return PairShareCardView(content: content)
            .shareCardLightScheme()
            .fixedSize(horizontal: false, vertical: true)
            .background(
                GeometryReader { proxy in
                    Color.clear.preference(key: PairCardCanvasHeightKey.self, value: proxy.size.height)
                }
            )
            .onPreferenceChange(PairCardCanvasHeightKey.self) { previewCanvasHeight = $0 }
            .scaleEffect(scale)
            .frame(width: canvas.width * scale, height: height * scale)
            // 预览是一张图的缩略:整体一个 VoiceOver 元素(卡面里四柱 / 小字 / 评估卡几十个
            // Text 不逐个成焦点——label 加在非元素容器上会下发到每个子元素,逐格读「合盘卡」)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(L10n.PairCard.title)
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

// MARK: - 卡面自然高度(预览缩放用)

private struct PairCardCanvasHeightKey: PreferenceKey {
    static var defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = max(value, nextValue())
    }
}

// MARK: - 强制亮色

extension View {
    /// 分享卡专用:不管系统深浅色,卡面按亮色宣纸渲染。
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
