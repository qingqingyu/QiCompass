import SwiftUI

/// 生肖反馈屏(onboarding 第 3 屏,终态;提交成功后呈现)。
///
/// 设计事实源:`生肖设计决策.md` Q4-Q21 + `docs/生肖屏节点句设计决策.md`。
///
/// 版式(2026-12-26 改版):
/// - 生肖图在右上,年柱竖排在左(与欢迎页的题字呼应);图的大小随屏高伸缩,常见机型一屏放得下
/// - 标题 → 年份说明 → 过去那一年 → 人格 → 好朋友 / 需磨合两行 → 主按钮钉底
/// - 过去那一年排在人格前面:它只对本人成立,用户能马上对照自己的经历;没有合格节点时人格顶上
/// - 好朋友 / 需磨合是两行陈述,不用胶囊(胶囊像可点的按钮)
///
/// 其余规则:
/// - **动效**(Q15 B):盖章——图 scale 0.8 → 1.05 → 1.0 + 朱砂细环扩散,落定瞬间触感「砰」,
///   随后文字、按钮错峰淡入
/// - **暗色**(Q18 A):生肖图走 Asset Catalog appearance set,系统自动选深浅两版
///   (必须是 PNG:webp 会被 actool 静默丢弃,屏上只剩空白;见 ZodiacRevealTests)
/// - **失败路径**(Q19 A):此 view 不处理错误,数据由调用方保证完整
/// - **立春降级态**(S08,D10):`year_branch_zodiac == null`(立春交界日 + 时辰未知)→
///   `ZodiacRevealMode.yearAmbiguous`:生肖 / 人格 / 好朋友 / 需磨合全部不展示(**不猜**,两侧
///   候选生肖都不给),一句如实告知 + 补时辰提示 + 「继续」。没有盖章仪式,静穆淡入
///
/// **数据来源**:调用方(OnboardingView)从后端 `BaziResponse` 推导。生肖由 `lunar_python` 按
/// 立春算,不按公历年或农历新年。
struct ZodiacRevealView: View {
    /// 过去那一年(后端四规则各取最强 1 个的**过去**节点,D5 纯陈述零交互)。
    struct PastYear: Equatable {
        let year: Int
        /// 大白话一句,用户拿来对照自己的经历
        let lead: String
        /// 约几岁 + 命理依据。规则名必须写出来,任何从业者可复核(D10,与冷读的分界线)
        let basis: String
    }

    /// 本命生肖英文名(如 "Dragon")。asset = "Zodiac_\(zodiac)",人格文案按此取。
    let zodiac: String
    /// 年柱干支(如「庚辰」),竖排在图左侧。
    let yearPillar: String
    /// 大标题(「属龙」/ "Metal Dragon")。
    let title: String
    /// 标题下的年份说明(`OnboardingView.revealYearLine`)。nil → 不渲染,不猜。
    let yearLine: String?
    /// T6/T17:本人的换年口径说明(农历新年差异 / 立春前出生)。非 nil 时年份说明可点,打开排盘
    /// 口径说明页并带上这一行。
    var basisLine: String? = nil
    /// 好朋友英文生肖名(六合 1 + 三合 2 = 3 个,后端算)。
    let friendZodiacs: [String]
    /// 需磨合英文生肖名(六冲 1 个,后端算)。
    let clashZodiac: String
    /// nil = 没有合格节点 / 老响应 / kind 未知 → 整段不渲染,不放宽规则去凑。
    var pastYear: PastYear? = nil
    /// CTA 点击回调(进深度解析 tab,2026-08-31 改)。
    let onComplete: () -> Void
    /// S10 接线:立春降级态补时辰提示点击 → 打开补时辰 sheet(OnboardingView 注入;
    /// nil = 无宿主(测试渲染)→ 纯文本)。
    var onAddHour: (() -> Void)? = nil

    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    /// T6:排盘口径说明页(年份说明的点击入口)。
    @State private var showBasisSheet = false

    // MARK: - 动画 state(初始态 = 入场前)

    @State private var stampOpacity: Double = 0
    @State private var stampScale: CGFloat = 0.8
    @State private var haloOpacity: Double = 0
    @State private var haloScale: CGFloat = 0.85
    @State private var textOpacity: Double = 0
    @State private var ctaOpacity: Double = 0

    // MARK: - 视觉尺寸

    /// 生肖图边长:屏高够就撑到 250,不够先缩图;再放不下(小屏 / 大字号)整页滚动,图固定 200。
    private static let artRange: ClosedRange<CGFloat> = 130...250
    private static let artRangeScrolling: ClosedRange<CGFloat> = 200...200
    /// 「2016」与「好朋友」所在的左列。英文三个生肖名最长的一组(Rooster / Rat / Monkey)
    /// 在 393pt 宽的机型上正好排得下。
    private static let labelColumn: CGFloat = 102
    /// 生肖小图边长,须与 `tools/build_zodiac_chip_icons.py` 的 `POINT_SIZE` 一致
    /// (小图与屏幕像素 1:1)。
    private static let chipImageSize: CGFloat = 24

    private var isChinese: Bool { AppLanguage.current.isChinese }

    /// S08,D10:判据单一事实源在 `ZodiacRevealMode.resolve`(纯函数,三分支测试覆盖)。
    private var isAmbiguous: Bool {
        ZodiacRevealMode.resolve(zodiac: zodiac) == .yearAmbiguous
    }

    var body: some View {
        VStack(spacing: 0) {
            ViewThatFits(in: .vertical) {
                content(artRange: Self.artRange)
                    .frame(maxHeight: .infinity, alignment: .top)
                ScrollView {
                    content(artRange: Self.artRangeScrolling)
                }
            }
            ctaButton
        }
        .background(BaziTheme.paper.ignoresSafeArea())
        .sheet(isPresented: $showBasisSheet) {
            ChartBasisSheet(lnyMismatchLine: basisLine)
        }
        .task {
            if isAmbiguous {
                await playDegradedAnimation()
            } else {
                await playStampAnimation()
            }
        }
    }

    @ViewBuilder
    private func content(artRange: ClosedRange<CGFloat>) -> some View {
        if isAmbiguous {
            degradedContent(artRange: artRange)
        } else {
            fullContent(artRange: artRange)
        }
    }

    // MARK: - 正常态

    private func fullContent(artRange: ClosedRange<CGFloat>) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            hero(artRange: artRange) {
                stampArt
            } caption: {
                yearPillarColumn
            }

            VStack(alignment: .leading, spacing: 0) {
                heading
                    .padding(.bottom, BaziTheme.Spacing.md)
                if let pastYear {
                    hairline
                    pastYearRow(pastYear)
                }
                hairline
                // full 态由 `ZodiacRevealMode.resolve` 保证 zodiac 已知,不会触发 fatalError
                Text(ZodiacHelper.personalityText(forZodiac: zodiac))
                    .font(BaziFont.body(size: isChinese ? 16.5 : 16))
                    .lineSpacing(isChinese ? 3 : 5)
                    .foregroundStyle(BaziTheme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.vertical, 15)
                hairline
                zodiacRow(L10n.Onboarding.revealFriendsTitle, friendZodiacs)
                hairline
                zodiacRow(L10n.Onboarding.revealClashTitle, [clashZodiac])
                hairline
            }
            .padding(.horizontal, BaziTheme.Spacing.page)
            .opacity(textOpacity)
        }
    }

    /// 年柱竖排 + 小注(英文注音 / 中文「年柱」)。
    private var yearPillarColumn: some View {
        let label = BaziTerms.display("年柱")
        let pinyin = BaziTerms.romanized(yearPillar)
        return VStack(alignment: .leading, spacing: 7) {
            VText(phrase: yearPillar, size: 38, tracking: -8)
            if isChinese {
                Text(label)
                    .font(BaziFont.body(size: 13))
            } else if let pinyin {
                Text(pinyin)
                    .font(BaziFont.display(size: 13, weight: .regular).italic())
            }
        }
        .foregroundStyle(BaziTheme.inkMuted)
        .opacity(textOpacity)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(verbatim: "\(label) \(isChinese ? yearPillar : pinyin ?? yearPillar)"))
    }

    private var heading: some View {
        VStack(alignment: .leading, spacing: isChinese ? 2 : 5) {
            Text(title)
                .font(BaziFont.display(size: isChinese ? 42 : 40, weight: .semibold))
                .tracking(isChinese ? 2 : -0.6)
                .foregroundStyle(BaziTheme.ink)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            if let yearLine {
                if basisLine != nil {
                    Button {
                        HapticEngine.light()
                        showBasisSheet = true
                    } label: {
                        // ⓘ 与命盘页头同一入口图标,跟在句尾
                        yearLineText(Text(yearLine) + Text(verbatim: " ") + Text(Image(systemName: "info.circle")))
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(Text(yearLine))
                } else {
                    yearLineText(Text(yearLine))
                }
            }
        }
        .padding(.top, isChinese ? BaziTheme.Spacing.sm : 14)
    }

    private func yearLineText(_ text: Text) -> some View {
        text
            .font(BaziFont.body(size: isChinese ? 14 : 13.5))
            .lineSpacing(isChinese ? 1 : 4)
            .foregroundStyle(BaziTheme.inkMuted)
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func pastYearRow(_ past: PastYear) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 0) {
            // 先转成 String:插值字面量会按地区加千位分隔,显示成「2,016」
            Text(String(past.year))
                .font(BaziFont.display(size: 27, weight: .semibold))
                .tracking(-0.3)
                .foregroundStyle(BaziTheme.ink)
                .frame(width: Self.labelColumn, alignment: .leading)
            VStack(alignment: .leading, spacing: isChinese ? 2 : 5) {
                Text(past.lead)
                    .font(BaziFont.display(size: 18))
                    .lineSpacing(2)
                    .foregroundStyle(BaziTheme.ink)
                Text(past.basis)
                    .font(BaziFont.body(size: isChinese ? 14 : 13.5))
                    .lineSpacing(isChinese ? 1 : 3)
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.vertical, 14)
        .accessibilityElement(children: .combine)
    }

    private func zodiacRow(_ label: String, _ names: [String]) -> some View {
        HStack(spacing: 0) {
            Text(label)
                .font(BaziFont.label(size: isChinese ? 14 : 13))
                .foregroundStyle(BaziTheme.inkMuted)
                .frame(width: Self.labelColumn, alignment: .leading)
            HStack(spacing: isChinese ? 20 : 8) {
                ForEach(names, id: \.self) { name in
                    HStack(spacing: 5) {
                        // 专用小图:512px 细线原图直接缩到这里,线条会断成碎点(2026-12-25)。
                        // template 图,颜色随 ink token,暗色自动反转
                        Image("ZodiacChip_\(name)")
                            .renderingMode(.template)
                            .resizable()
                            .scaledToFit()
                            .frame(width: Self.chipImageSize, height: Self.chipImageSize)
                        Text(ZodiacHelper.displayName(forZodiac: name))
                            .font(BaziFont.label(size: isChinese ? 16 : 14.5))
                            .lineLimit(1)
                            .minimumScaleFactor(0.75)
                    }
                    .foregroundStyle(BaziTheme.ink)
                }
            }
            Spacer(minLength: 0)
        }
        .frame(minHeight: 44)
        .accessibilityElement(children: .combine)
    }

    private var hairline: some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(height: 1)
    }

    // MARK: - 立春降级态(S08,D10 年柱歧义;一句告知 + 一个动作)

    /// 与正常态同一版式:印章之位空着(虚线圆,与四柱表的未知柱同一写法——是留白,不是报错),
    /// 下面一句如实告知 + 补时辰提示。
    private func degradedContent(artRange: ClosedRange<CGFloat>) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            hero(artRange: artRange) {
                Circle()
                    .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                    .padding(9)
                    .opacity(stampOpacity)
            } caption: {
                EmptyView()
            }

            VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
                Text(L10n.Onboarding.revealYearAmbiguousNotice)
                    .font(BaziFont.display(size: 24))
                    .lineSpacing(isChinese ? 4 : 6)
                    .foregroundStyle(BaziTheme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)
                if let onAddHour {
                    Button {
                        HapticEngine.light()
                        onAddHour()
                    } label: {
                        ambiguousHint
                            .frame(minHeight: 44, alignment: .leading)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                } else {
                    ambiguousHint
                }
            }
            .padding(.top, BaziTheme.Spacing.md)
            .padding(.horizontal, BaziTheme.Spacing.page)
            .opacity(textOpacity)
        }
    }

    private var ambiguousHint: some View {
        Text(L10n.Onboarding.revealYearAmbiguousHint)
            .font(BaziFont.body(size: 14))
            .foregroundStyle(BaziTheme.inkMuted)
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
    }

    // MARK: - 画面区

    /// 图靠右(资产四周约 9pt 留白,外圈正好落在版心右缘),左侧竖排年柱。
    private func hero<Art: View, Caption: View>(
        artRange: ClosedRange<CGFloat>,
        @ViewBuilder art: @escaping () -> Art,
        @ViewBuilder caption: @escaping () -> Caption
    ) -> some View {
        GeometryReader { geo in
            let side = geo.size.height
            art()
                .frame(width: side, height: side)
                // 紧接着的标题会读出生肖,图不再重复朗读
                .accessibilityHidden(true)
                .frame(maxWidth: .infinity, alignment: .trailing)
                .padding(.trailing, 19)
            caption()
                // 年柱是画面的一部分,不随系统字号放大(同欢迎页题字)
                .dynamicTypeSize(.large)
                .padding(.leading, 26)
                .padding(.top, (side - 110) * 0.14)
        }
        .frame(minHeight: artRange.lowerBound, idealHeight: artRange.lowerBound, maxHeight: artRange.upperBound)
        .padding(.top, 2)
    }

    /// 生肖图 + 朱砂细环(落定时从图缘扩散消散,呼应盖戳)。
    private var stampArt: some View {
        ZStack {
            Circle()
                .stroke(BaziTheme.cinnabar.opacity(0.5), lineWidth: 1)
                .scaleEffect(haloScale)
                .opacity(haloOpacity)
            Image("Zodiac_\(zodiac)")
                .resizable()
                .scaledToFit()
                .scaleEffect(stampScale)
                .opacity(stampOpacity)
        }
    }

    // MARK: - CTA(钉底部不进滚动;正常态「看我的命盘」/ 降级态「继续」)

    private var ctaButton: some View {
        let label = isAmbiguous ? L10n.Onboarding.revealCTADegraded : L10n.Onboarding.revealCTA
        return PrimaryCTAButton(
            title: label,
            loadingTitle: label,
            isLoading: false,
            isLarge: true,
            action: onComplete
        )
        .opacity(ctaOpacity)
        .padding(.horizontal, BaziTheme.Spacing.page)
        .padding(.top, 14)
        .padding(.bottom, BaziTheme.Spacing.md)
    }

    // MARK: - 降级态动效(S08)

    /// 静穆 ink-in,三拍错峰(圆位 → 告知句 → CTA)。**无**盖章 spring、**无**朱砂环、**无**触感:
    /// 哇时刻未发生,不表演。取消语义与 `playStampAnimation` 一致。Reduce Motion:全部直出。
    private func playDegradedAnimation() async {
        guard !reduceMotion else {
            stampOpacity = 1
            textOpacity = 1
            ctaOpacity = 1
            return
        }
        withAnimation(.easeOut(duration: 0.4)) {
            stampOpacity = 1
        }
        if await !sleepOrCancel(.milliseconds(350)) { return }
        withAnimation(.easeOut(duration: 0.3)) {
            textOpacity = 1
        }
        if await !sleepOrCancel(.milliseconds(350)) { return }
        withAnimation(.easeOut(duration: 0.3)) {
            ctaOpacity = 1
        }
    }

    // MARK: - 盖章动效(Q15 B)

    /// 时序(总 ~1.15s):
    /// 1. t=0-0.25s — 图 spring 入场到 scale 1.05(dampingFraction=0.55 自然 overshoot),朱砂环显现
    /// 2. t=0.28s   — 触感「砰」+ 图落定到 1.0;朱砂环扩散到 1.12 并消散
    /// 3. t=0.58s   — 年柱与文字淡入
    /// 4. t=0.88s   — CTA 淡入
    ///
    /// **取消语义**:`.task` 在 view disappear 时被取消,`Task.sleep` 抛 `CancellationError`。
    /// 用 `sleepOrCancel` 显式捕获:返回 false 表示被取消,直接 return 后续 phase 不执行。
    /// 此时 view 已 disappear,state 停在中间态无视觉影响(避免静默吞异常,符合 CLAUDE.md)。
    ///
    /// **Reduce Motion**:跳过 spring / 错峰,所有元素直接显示,朱砂环只闪一下(0.15s 透明度过渡)。
    private func playStampAnimation() async {
        guard !reduceMotion else {
            stampOpacity = 1
            stampScale = 1
            haloScale = 1
            textOpacity = 1
            ctaOpacity = 1
            withAnimation(.easeInOut(duration: 0.15)) {
                haloOpacity = 0.6
            }
            if await !sleepOrCancel(.milliseconds(150)) { return }
            withAnimation(.easeInOut(duration: 0.15)) {
                haloOpacity = 0
            }
            return
        }

        withAnimation(.spring(response: 0.25, dampingFraction: 0.55)) {
            stampScale = 1.05
            stampOpacity = 1.0
        }
        withAnimation(.easeOut(duration: 0.2)) {
            haloOpacity = 0.6
        }

        if await !sleepOrCancel(.milliseconds(280)) { return }

        HapticEngine.medium()
        withAnimation(.easeOut(duration: 0.15)) {
            stampScale = 1.0
        }
        withAnimation(.easeOut(duration: 0.3)) {
            haloScale = 1.12
            haloOpacity = 0
        }

        if await !sleepOrCancel(.milliseconds(300)) { return }

        withAnimation(.easeOut(duration: 0.3)) {
            textOpacity = 1.0
        }

        if await !sleepOrCancel(.milliseconds(300)) { return }

        withAnimation(.easeOut(duration: 0.3)) {
            ctaOpacity = 1.0
        }
    }

    /// 显式处理 `Task.sleep` 的 `CancellationError`。
    /// 返回 true = 正常睡完,false = 被取消(CLAUDE.md "错误显式传播":不静默吞,由调用方决策)。
    private func sleepOrCancel(_ duration: Duration) async -> Bool {
        do {
            try await Task.sleep(for: duration)
            return true
        } catch {
            // 唯一抛出的是 CancellationError(.task 被 view disappear 取消)
            return false
        }
    }
}

// MARK: - Preview

#Preview {
    ZodiacRevealView(
        zodiac: "Dragon",
        yearPillar: "庚辰",
        title: "属龙",
        yearLine: "2000 年生",
        friendZodiacs: ["Rooster", "Rat", "Monkey"],
        clashZodiac: "Dog",
        pastYear: .init(
            year: 2016,
            lead: "自己的生活容易变动的一年",
            basis: "那年你约 16 岁。命理上叫流年冲日支。"),
        onComplete: { print("onComplete") }
    )
}

#Preview("Dark Mode") {
    ZodiacRevealView(
        zodiac: "Dragon",
        yearPillar: "庚辰",
        title: "属龙",
        yearLine: "2000 年生",
        friendZodiacs: ["Rooster", "Rat", "Monkey"],
        clashZodiac: "Dog",
        onComplete: { print("onComplete") }
    )
    .preferredColorScheme(.dark)
}

// S08 立春降级态:zodiac 空串(OnboardingView 对 null 的传参)→ 不展示生肖内容
#Preview("Year Ambiguous (S08)") {
    ZodiacRevealView(
        zodiac: "",
        yearPillar: "",
        title: "",
        yearLine: nil,
        friendZodiacs: [],
        clashZodiac: "",
        onComplete: { print("onComplete") },
        onAddHour: { print("onAddHour") }
    )
}
