import SwiftUI

/// 购买弹窗(底部 sheet + grabber)。
///
/// M3c 决策(用户拍板):底部 sheet(默认 .medium)而非全屏
/// (避免与 OnboardingView 视觉重复)。2026-08-31 修 bug 加 .large:
/// 内容入 ScrollView 顶部锚定 + .large 可拉满,超高内容不再被 sheet 居中裁切
/// (当时首章「壹」不可见)。
///
/// 2026-09-27 匿名购买重构(外部 review + 拍板):购买按钮常驻(登录不再是
/// 前置,App Store 审核风险 + 登录步流失)、补恢复购买入口(消耗型语义)、
/// 「日元」→「日主」、章节清单加静态预告行。
///
/// 2026-12-14 付费墙改版(`docs/付费墙改版-plan.md`,D2–D5 拍板):
/// - 价格块(润金 + 大写数字)退役,价格只出现在按钮上(D2);
/// - 按钮固定在 sheet 底部(safeAreaInset),上方章节清单可滚动;按钮下一行小字
///   「一次买断,不含订阅 · 出生信息填错可免费更正一次」——原按钮上方「更正出生
///   信息需重新购买」已被 TASK-32 改绑规则推翻(P0);
/// - 登录移出付费墙(D4):已绑定账号的用户买完直接关;未绑定的原地显示「已解锁 +
///   绑定账号」;恢复购买没找到时提示登录取回(`PaywallBindingOffer`);
/// - 恢复购买降为一行小字链接;sheet 内文字统一固定字号(此前底部几行跟随系统
///   字号,大字号设置下比上方内容大一截);主按钮尾端菱形全局退役(D3)。
///
/// 视觉:DESIGN.md 水墨孤本(焦墨 CTA、hairline、朱红只做印章)。
struct PaywallView: View {
    @State private var viewModel: PaywallViewModel
    @EnvironmentObject private var env: AppEnvironment
    @Environment(\.dismiss) private var dismiss

    /// 购买成功后原地显示「已解锁 + 绑定账号」。成功那一刻按 `PaywallBindingOffer`
    /// 定一次;之后登录态变化只换面板里的文案,不改去留。
    @State private var showsUnlockedPanel = false
    /// sheet 高度档:恢复没找到、底栏多出登录入口时拉到 .large,免得固定底栏
    /// 变高后把章节清单挤没。
    @State private var detent: PresentationDetent = .medium

    init(viewModel: PaywallViewModel) {
        _viewModel = State(initialValue: viewModel)
    }

    var body: some View {
        content
            .presentationBackground(BaziTheme.cardSurface)
            .presentationDetents([.medium, .large], selection: $detent)
            .presentationDragIndicator(.visible)
            .task { await viewModel.loadProduct() }
            .onAppear {
                // 埋点维度直接 switch 付费模块枚举,不字符串反查 SKU
                //(SKU 改名时枚举分支编译期跟随,不会静默错向)
                switch viewModel.module {
                case .compatibility: Analytics.paywallShown(source: .compat)
                case .deepAnalysis: Analytics.paywallShown(source: .deep)
                }
            }
            // 购买成功:付费章已由 onPurchaseSuccess 开始生成;这里只决定 sheet 去留
            .onChange(of: viewModel.state) { _, newState in
                guard newState == .success else { return }
                if bindingOfferNeeded {
                    showsUnlockedPanel = true
                } else {
                    dismiss()
                }
            }
            .onChange(of: viewModel.restoreState) { _, newState in
                switch newState {
                case .restored:
                    dismiss()
                case .nothingFound where bindingOfferNeeded:
                    detent = .large
                default:
                    break
                }
            }
            // 恢复没找到 → 在提示里登录 → 换到自家账号后自动再恢复一次:登录态的
            // 恢复会先从服务端同步权益,别的设备用同一账号买过的就能取回
            // 已买成(.success)就不再自动恢复:顺序「恢复没找到 → 改点按钮买成 → 面板里
            // 登录」时 restoreState 仍停在 .nothingFound,不拦会再恢复一次,命中 .restored
            // 就把面板关掉(D4 要求登录后留在原地显示「已绑定」)并重复触发 onPurchaseSuccess
            .onChange(of: env.accountManager.exchangeState) { _, newState in
                guard newState == .done, viewModel.restoreState == .nothingFound,
                      viewModel.state != .success else { return }
                Task { await viewModel.restore() }
            }
    }

    @ViewBuilder
    private var content: some View {
        if viewModel.isPurchaseIntercepted {
            // S07 时辰未知拦截态(D6):不展示价格、不展示购买按钮、不加载
            // StoreKit product(purchase 在 VM 层另有守卫,纵深防御)。
            // D9 二期正式版文案:为什么拦(双重收费人话版)+ 补时辰引导;
            // S10 接线 CTA → 补时辰 sheet;静默态文案降中性(入口保留)。
            ScrollView {
                HourUnknownGateNotice(
                    title: L10n.PaywallGate.title,
                    reason: L10n.PaywallGate.paywallReason,
                    silenced: viewModel.hourUnknownSilenced,
                    onAddHour: viewModel.onAddHour
                )
                .paywallSheetPadding()
            }
        } else if showsUnlockedPanel {
            ScrollView {
                PaywallUnlockedPanel(module: viewModel.module, onRead: { dismiss() })
                    .paywallSheetPadding()
            }
        } else {
            ScrollView {
                purchaseBody
                    .paywallSheetPadding()
            }
            // 按钮固定在底部:章节清单在上方滚动,按钮在 .medium 高度下也始终可见
            .safeAreaInset(edge: .bottom, spacing: 0) {
                PaywallPurchaseFooter(viewModel: viewModel)
            }
        }
    }

    private var bindingOfferNeeded: Bool {
        PaywallBindingOffer.isNeeded(
            accountState: env.accountManager.state,
            exchangeState: env.accountManager.exchangeState
        )
    }

    // MARK: - 购买前

    /// 印章头 + 付费章清单(可滚动区;按钮与小字在固定底栏 `PaywallPurchaseFooter`)。
    private var purchaseBody: some View {
        VStack(spacing: BaziTheme.Spacing.md) {
            // 水墨孤本(deep-p3):「解」印 + 标题 + 副题
            HStack(spacing: 14) {
                SealStamp(character: "解", size: 34, rotation: -4, stampDelay: 0.45)
                VStack(alignment: .leading, spacing: 5) {
                    Text(viewModel.module.headerTitle)
                        .font(BaziFont.display(size: 19))
                        .tracking(2)
                        .foregroundStyle(BaziTheme.ink)
                    // 2026-12-14 外评 5a:原 10.5pt + 字距 2,长句读着费劲
                    Text(viewModel.module.freeChaptersHint)
                        .font(BaziFont.caption(size: 11.5))
                        .tracking(0.5)
                        .foregroundStyle(BaziTheme.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                    // TASK-49.5:看别人时多一行——这是谁的命书、和自己那份分开买
                    if let ownerLine = viewModel.ownerLine {
                        Text(ownerLine)
                            .font(BaziFont.caption(size: 11.5))
                            .tracking(0.5)
                            .foregroundStyle(BaziTheme.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                Spacer(minLength: 0)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.top, BaziTheme.Spacing.xs)

            // 主线桥接(TASK-35,付费墙改版 D1):M0 的结论句,或命盘事实一行——
            // 让用户在买之前就看到「这本书是接着我的主线写的」。上下 hairline 分隔,
            // 无卡片底、不用朱红(DESIGN.md:卡片让位 hairline)
            if let bridge = viewModel.personal?.bridge {
                bridgeBlock(bridge)
            }

            // 章节清单:大写数字徽(锁定虚线圆)+ 章名 + 两行(TASK-35):
            // 「据」= 这一章真正会用到的个人内容(12.5pt 浓墨,是主角);
            // 「交付」= 这一章会给出什么(11pt 灰墨,沿用静态预告)。
            // 没有个人化内容(宿主没传)→ 退回只有静态预告一行。dashed hairline 分隔
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(viewModel.module.paidChapters.enumerated()), id: \.element) { idx, chapter in
                    let personal = viewModel.personal.flatMap {
                        $0.chapters.indices.contains(idx) ? $0.chapters[idx] : nil
                    }
                    HStack(spacing: 12) {
                        NumeralBadge(index: idx + 1, locked: true, size: 28)
                        VStack(alignment: .leading, spacing: 3) {
                            Text(chapter)
                                .font(BaziFont.body(size: 14))
                                .foregroundStyle(BaziTheme.ink)
                            if let personal {
                                if let basis = personal.basis {
                                    Text(basis)
                                        .font(BaziFont.body(size: 12.5))
                                        .foregroundStyle(BaziTheme.ink)
                                        .fixedSize(horizontal: false, vertical: true)
                                }
                                Text(personal.delivery)
                                    .font(BaziFont.caption(size: 11))
                                    .foregroundStyle(BaziTheme.inkMuted)
                                    .fixedSize(horizontal: false, vertical: true)
                            } else if idx < viewModel.module.chapterTeasers.count {
                                // 2026-12-14:价格块退役后预告行 9.5 → 11、淡灰 → 灰墨(原约 2:1 太淡)
                                Text(viewModel.module.chapterTeasers[idx])
                                    .font(BaziFont.caption(size: 11))
                                    .foregroundStyle(BaziTheme.inkMuted)
                            }
                        }
                        Spacer()
                    }
                    .padding(.vertical, 9)
                    if idx < viewModel.module.paidChapters.count - 1 {
                        Rectangle()
                            .fill(BaziTheme.hairlineDashed)
                            .frame(height: 0.5)
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    /// 主线桥接块:结论句宋体 15pt 浓墨 + 一行小字(「后面陆章都接着这条主线写」);
    /// 命盘事实形态只有一行 15pt 浓墨。字号固定(不跟系统字号)。
    private func bridgeBlock(_ bridge: PaywallBridge) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            switch bridge {
            case .headline(let text):
                Text(text)
                    .font(BaziFont.body(size: 15))
                    .foregroundStyle(BaziTheme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                Text(L10n.PaywallPersonal.bridgeNote)
                    .font(BaziFont.caption(size: 11))
                    .foregroundStyle(BaziTheme.inkMuted)
            case .chartFacts(let text):
                Text(text)
                    .font(BaziFont.body(size: 15))
                    .foregroundStyle(BaziTheme.ink)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.vertical, BaziTheme.Spacing.md)
        .overlay(alignment: .top) {
            Rectangle().fill(BaziTheme.hairline).frame(height: 1)
        }
        .overlay(alignment: .bottom) {
            Rectangle().fill(BaziTheme.hairline).frame(height: 1)
        }
    }
}

// MARK: - 购买成功(未绑定账号)

/// 未绑定账号的用户买完原地看到的面板(2026-12-14 付费墙改版 D4)。付费章在成功
/// 那一刻已开始生成(onPurchaseSuccess),这里只做一件事:请他绑定账号,换手机也能
/// 找回;不绑也能直接去读。绑定完成后换成确认行,不自动关(给一个看得见的结果)。
/// internal:`PaywallLayoutTests` 直接渲染它做快照走查。
struct PaywallUnlockedPanel: View {
    let module: PaywallModule
    /// 离开面板(宿主关 sheet)
    let onRead: () -> Void
    @EnvironmentObject private var env: AppEnvironment

    /// 已绑定账号(登录成功且已换到自家账号)。
    private var isAccountBound: Bool {
        if case .signedIn = env.accountManager.state, env.accountManager.exchangeState == .done {
            return true
        }
        return false
    }

    var body: some View {
        VStack(spacing: BaziTheme.Spacing.lg) {
            HStack(spacing: 14) {
                // 「解」印再落一次 = 已解锁(stamp 动效,DESIGN.md 动效三式)
                SealStamp(character: "解", size: 34, rotation: -4, stampDelay: 0.15)
                Text(module.unlockedTitle)
                    .font(BaziFont.display(size: 19))
                    .tracking(2)
                    .foregroundStyle(BaziTheme.ink)
                Spacer(minLength: 0)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.top, BaziTheme.Spacing.xs)

            VStack(spacing: BaziTheme.Spacing.md) {
                Text(isAccountBound ? L10n.PaywallUnlocked.bound : module.bindingPitch)
                    .font(BaziFont.body(size: 14))
                    .foregroundStyle(isAccountBound ? BaziTheme.inkMuted : BaziTheme.ink)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                PaywallAccountBindingControls()
            }
            .frame(maxWidth: .infinity)

            Button {
                HapticEngine.light()
                onRead()
            } label: {
                Text(isAccountBound ? L10n.PaywallUnlocked.read : L10n.PaywallUnlocked.readFirst)
                    .font(BaziFont.caption(size: 12.5))
                    .tracking(1)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(.vertical, 8)
                    .padding(.horizontal, 16)
                    // 可点区域 ≥44pt(HIG 最小点按目标);文字位置不变,只向外扩
                    .frame(minHeight: 44)
                    .contentShape(Rectangle())
            }
        }
    }
}

// MARK: - 固定底栏(按钮 + 小字 + 恢复购买 + 免责与条款)

/// 付费墙固定底栏(2026-12-14 付费墙改版:按钮固定在 sheet 底部)。
/// internal:`PaywallLayoutTests` 单独量它的高度,守护 .medium 下上方清单仍有位置。
struct PaywallPurchaseFooter: View {
    let viewModel: PaywallViewModel
    @EnvironmentObject private var env: AppEnvironment

    var body: some View {
        VStack(spacing: BaziTheme.Spacing.sm) {
            // 失败时显示错误文案(避免按钮恢复 idle 让用户以为"没反应")
            if case .failed(let message) = viewModel.state {
                PaywallErrorCaption(message: message)
            }

            // CTA:常驻(登录与否都可买)。购买判据在 PurchaseManager 内部
            // (StoreKit 验签 + 后端 redeem),与登录态解耦。
            PrimaryCTAButton(
                title: viewModel.displayPriceText,
                loadingTitle: String(localized: "处理中…"),
                isLoading: viewModel.state == .purchasing,
                action: { Task { await viewModel.purchase() } }
            )

            // P0(2026-12-14):买断 + 改绑承诺,正面说法放在按钮下(原按钮上方
            // 「更正需重新购买」已被 TASK-32 推翻)。不能转的情形由改绑确认框说明。
            Text(L10n.PaywallLegal.bindingNotice)
                .font(BaziFont.caption(size: 10.5))
                .foregroundStyle(BaziTheme.inkMuted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)

            restoreSection

            // 法律免责 + 使用条款(EULA)链接(TASK-04:审核要求付费条款可见)。
            PaywallLegalFooter()
        }
        .padding(.horizontal, BaziTheme.Spacing.lg)
        .padding(.top, BaziTheme.Spacing.cmd)
        .padding(.bottom, BaziTheme.Spacing.sm)
        .frame(maxWidth: .infinity)
        .background(BaziTheme.cardSurface)
        .overlay(alignment: .top) {
            Rectangle().fill(BaziTheme.hairline).frame(height: 0.5)
        }
    }

    /// 恢复购买:一行小字链接(2026-12-14 外评 5c,原胶囊描边 + 粗体太显眼)+ 状态行。
    /// 消耗型语义:同机未完成交易 + 登录态后端同步;匿名重装 / 换机诚实返回
    /// 「未找到」,此时对未绑定账号的用户给登录取回入口(D4)。
    @ViewBuilder
    private var restoreSection: some View {
        VStack(spacing: BaziTheme.Spacing.xs) {
            Button {
                HapticEngine.light()
                Analytics.restoreTapped()
                Task { await viewModel.restore() }
            } label: {
                Text(viewModel.restoreState == .restoring ? String(localized: "恢复中…") : String(localized: "恢复购买"))
                    .font(BaziFont.caption(size: 12))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(.vertical, 6)
                    .padding(.horizontal, 12)
                    .contentShape(Rectangle())
            }
            .disabled(viewModel.state == .purchasing || viewModel.restoreState == .restoring)

            switch viewModel.restoreState {
            case .restored:
                Text("已恢复购买")
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMuted)
            case .nothingFound:
                if PaywallBindingOffer.isNeeded(
                    accountState: env.accountManager.state,
                    exchangeState: env.accountManager.exchangeState
                ) {
                    VStack(spacing: BaziTheme.Spacing.sm) {
                        Text(L10n.PaywallUnlocked.signInToRecover)
                            .font(BaziFont.caption(size: 11.5))
                            .foregroundStyle(BaziTheme.inkMuted)
                            .multilineTextAlignment(.center)
                            .fixedSize(horizontal: false, vertical: true)
                        PaywallAccountBindingControls()
                    }
                } else {
                    Text("未找到可恢复的购买")
                        .font(BaziFont.caption(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
            case .failed(let message):
                PaywallErrorCaption(message: message)
            case .idle, .restoring:
                EmptyView()
            }
        }
        .frame(maxWidth: .infinity)
    }
}

// MARK: - 账号绑定控件(购买成功面板 + 恢复没找到提示共用)

/// 未登录 → Apple 登录;换取自家账号中 → 墨点 +「绑定中」;失败 → 显错 + 可重试
/// (登录失败显错由 LoginGateButtons 承载,Fix#1 不吞)。已绑定 / 启动恢复登录态中
/// 不渲染——已绑定时说什么由调用处决定。
private struct PaywallAccountBindingControls: View {
    @EnvironmentObject private var env: AppEnvironment

    var body: some View {
        switch env.accountManager.state {
        case .signedIn:
            switch env.accountManager.exchangeState {
            case .inFlight:
                VStack(spacing: BaziTheme.Spacing.sm) {
                    SealingDots()
                    Text("绑定中 · 正在完成登录…")
                        .font(BaziFont.caption(size: 11.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
                .frame(maxWidth: .infinity)
                // 与 AppleSignInButton 同高,绑定态切换时布局不跳
                .frame(height: 50)
            case .failed(let message):
                // exchange 失败:显错 + 重新登录重试(SIWA 已授权过,重登通常无感)
                LoginGateButtons(errorMessage: message, errorColor: BaziTheme.shenshaInauspicious)
            case .idle, .done:
                // done = 已绑定;idle = 不变量破坏(signedIn 但无 exchange),同旧绑定行隐藏
                EmptyView()
            }
        case .signedOut:
            LoginGateButtons()
        case .failed(let message):
            LoginGateButtons(errorMessage: message, errorColor: BaziTheme.shenshaInauspicious)
        case .loading:
            // 启动 Keychain 恢复中:未知登录态,不闪登录按钮
            EmptyView()
        }
    }
}

/// 错误文案(购买失败 / 恢复失败;登录失败收敛在 LoginGateButtons,同一规格):
/// 10.5 caption + 凶色 + 居中。颜色用 shenshaInauspicious(与 ProfileView 的
/// destructive 不同,沿用本 sheet 既有错误色)。
private struct PaywallErrorCaption: View {
    let message: String

    var body: some View {
        Text(message)
            .font(BaziFont.caption(size: 10.5))
            .foregroundStyle(BaziTheme.shenshaInauspicious)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
    }
}

private extension View {
    /// sheet 内容区统一边距(顶部给系统 drag indicator 让位)。
    func paywallSheetPadding() -> some View {
        self
            .padding(.top, BaziTheme.Spacing.md)
            .padding(.horizontal, BaziTheme.Spacing.lg)
            .padding(.bottom, BaziTheme.Spacing.lg)
    }
}

/// 三墨点 breathe(绑定进行中;DESIGN 动效三式 breathe 的加载变奏——墨的呼吸,不是转圈)。
private struct SealingDots: View {
    var body: some View {
        HStack(spacing: 9) {
            ForEach(0..<3, id: \.self) { index in
                BreathingDot(delay: Double(index) * 0.4)
            }
        }
        .frame(maxWidth: .infinity)
        // 「钤印中 · 正在完成登录…」文案已承载语义,墨点纯装饰不进读屏
        .accessibilityHidden(true)
    }
}

private struct BreathingDot: View {
    let delay: Double
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var dimmed = false

    var body: some View {
        Circle()
            .fill(BaziTheme.inkDeep)
            .frame(width: 6, height: 6)
            .opacity(dimmed ? 0.25 : 1)
            // reduce-motion 全降级(DESIGN.md 动效三式强制项):静态墨点,不驱动呼吸
            .animation(
                reduceMotion ? nil : .easeInOut(duration: 1.2).repeatForever().delay(delay),
                value: dimmed
            )
            .onAppear {
                guard !reduceMotion else { return }
                dimmed = true
            }
    }
}

// MARK: - S07 时辰未知拦截态组件(付费墙 / 深度解析整拦页 / 合盘对卡 / 每日运势整拦页共用)

/// 水墨克制拦截表达(DESIGN.md:一句话 + 入口,无红色警示)。
///
/// 四处复用,文案由调用方按场景传入(`L10n.PaywallGate`):
/// - `PaywallView` 拦截态(无时辰·日柱确定 → 付费墙位置)
/// - `DeepAnalysisView` 日柱歧义整拦页(免费 2 章亦拦,不进内容页)
/// - `PairSummaryCard` 对级拦截卡(任一方无时辰 → 整对拦,免费亦拦)
/// - `DailyFortuneView` 日柱歧义整拦页(S09)
///
/// S10:`onAddHour` 接线补时辰 sheet(D7);`silenced` = 「我确实不知道」静默态,
/// 文案切换中性版(不再主动提示,入口保留可点击)。
struct HourUnknownGateNotice: View {
    let title: String
    let reason: String
    /// S10 静默态(D7 第 4 条):标题/为什么/CTA 切中性文案(通用一组,不分场景)。
    var silenced: Bool = false
    /// S10 接线:CTA 打开补时辰 sheet。nil = 无宿主注入(测试渲染)→ CTA 不渲染
    /// (不可完成动作不展示按钮)。
    var onAddHour: (() -> Void)? = nil

    private var effectiveTitle: String {
        silenced ? L10n.PaywallGate.silentTitle : title
    }

    private var effectiveReason: String {
        silenced ? L10n.PaywallGate.silentReason : reason
    }

    private var effectiveCTA: String {
        silenced ? L10n.PaywallGate.silentCta : L10n.PaywallGate.cta
    }

    var body: some View {
        VStack(spacing: BaziTheme.Spacing.md) {
            // 「时」印:缺的不是钱,是时辰(朱印仅印章级小元素,符合 DESIGN.md 约束)
            SealStamp(character: "时", size: 34, rotation: -4, stampDelay: 0.2)
            Text(effectiveTitle)
                .font(BaziFont.display(size: 17))
                .tracking(2)
                .foregroundStyle(BaziTheme.ink)
                .multilineTextAlignment(.center)
            Text(effectiveReason)
                .font(BaziFont.caption(size: 11.5))
                .tracking(1)
                .foregroundStyle(BaziTheme.inkMuted)
                .multilineTextAlignment(.center)

            // CTA(S10 已接线):capsule hairline chip 形态(引导不是强卖,不做实底 CTA)
            if let onAddHour {
                Button {
                    HapticEngine.light()
                    onAddHour()
                } label: {
                    // 固定字号(2026-12-14 付费墙改版:原 .caption 跟随系统字号,与
                    // 2026-10-28「Dynamic Type 全 App 不跟随」口径不一致)
                    Text(effectiveCTA)
                        .font(BaziFont.button(size: 12))
                        .tracking(1)
                        .foregroundStyle(BaziTheme.ink)
                        .padding(.horizontal, 18)
                        .padding(.vertical, 8)
                        .overlay(Capsule().stroke(BaziTheme.hairline, lineWidth: 0.5))
                }
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.top, BaziTheme.Spacing.md)
    }
}

/// 对外法律 / 联系入口的唯一来源(付费墙 footer 与「我的 · 关于」共用,
/// Apple 5.1.1(i) 要求 App 内可直达隐私政策)。
/// 字面量 URL 合法性由构造保证;若未来改成拼接来源,须改为可失败
/// 初始化并显式处理(禁止 force unwrap 扩散)。
enum LegalLinks {
    /// Apple 标准最终用户许可协议(App Store 惯例条款页)。
    static let eulaURL = URL(
        string: "https://www.apple.com/legal/internet-services/itunes/dev/stdeula/")!

    /// 官网隐私政策。官网只有 en / zh-hant 两种语言:简体界面落繁中页
    /// (同为中文,优于英文页);新增官网语言时在这里加分支。
    static var privacyURL: URL {
        switch AppLanguage.current {
        case .en:
            return URL(string: "https://knowfate.app/en/privacy")!
        case .zh, .zhHant:
            return URL(string: "https://knowfate.app/zh-hant/privacy")!
        }
    }

    /// 公开联系邮箱(与官网隐私政策 / 支持页同一个)。
    static let supportEmail = "hello@knowfate.app"
}

/// 付费墙法律注(TASK-04,PaywallView / AskPaywallView 共用):
/// 免责一行 + 使用条款(EULA)· 隐私政策两条链接。样式遵循 DESIGN.md——10.5pt 次级
/// 文字、居中、非 CTA、不用朱红;链接用 inkMuted + 下划线示意可点。
/// 2026-12-14 起固定字号(原 .caption2 跟随系统字号,大字号设置下比上方内容大一截)。
struct PaywallLegalFooter: View {
    var body: some View {
        VStack(spacing: 3) {
            Text(L10n.PaywallLegal.disclaimer)
                .font(BaziFont.caption(size: 10.5))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
                .multilineTextAlignment(.center)
                .tracking(1)
            HStack(spacing: 6) {
                legalLink(L10n.PaywallLegal.terms, LegalLinks.eulaURL)
                Text("·")
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                legalLink(L10n.PaywallLegal.privacy, LegalLinks.privacyURL)
            }
        }
    }

    private func legalLink(_ title: String, _ url: URL) -> some View {
        Link(destination: url) {
            Text(title)
                .font(BaziFont.caption(size: 10.5))
                .foregroundStyle(BaziTheme.inkMuted)
                .tracking(1)
                .underline()
        }
    }
}
