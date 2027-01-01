import SwiftUI

/// Tab 3:每日运势。状态机驱动 + AI 解读进入即自动生成 + 下拉刷新 + 子时换日三重触发。
///
/// 主状态:
/// - .empty → 首次进入(等 onAppear 检查命盘)
/// - .loading → 排盘中(阶段 1)
/// - .chartMissing → 空态(命盘存档缺失;首启被 onboarding sheet 盖住、完成即自动重载,重置后重走 onboarding 前可见)
/// - .ready(response, interpretState, businessDate) → 主视图 + AI 子状态
/// - .failed(msg) → 错误态
struct DailyFortuneView: View {
    @EnvironmentObject private var env: AppEnvironment
    @Environment(\.scenePhase) private var scenePhase
    /// onboarding 存档成功(→true)与 Profile 重置命盘(→false)都会改这个 flag,
    /// @AppStorage 跨视图联动。本 Tab 是默认 Tab,onboarding sheet 盖上来时视图
    /// 从未消失,`.task` 在 sheet 弹出前已跑过(当时无命盘 → 卡 .chartMissing),
    /// dismiss 落地也不会重跑 → 靠这个 onChange 补一次重解析(2026-08-16 修复)。
    @AppStorage("hasSeenOnboarding") private var hasSeenOnboarding = false
    @State private var vm: DailyFortuneViewModel?
    @State private var currentChartHash: String?
    @State private var currentZiHourRule: String = "zi_next_day"

    // TASK-49.2:现在看的是哪张盘(`CurrentChartResolver`;顶上一行据此写「正在看 · 妈妈」
    // 或「我自己的命盘」)。取盘不再各自 fetch 最新 link。
    @State private var currentChart: CurrentChart?
    /// 页面在不在屏幕上:收到换盘通知时,只有在屏幕上才立刻重新加载;不在就等下次
    /// 进来的 `.task`——否则用户没点开今日页也会白扣一次当天的解读。
    @State private var isOnScreen = false

    // S10 补时辰升级闭环(D7 触点 2/3):末尾静默行 + 日柱歧义整拦页 CTA 共用。
    /// 补时辰 sheet VM(nil = 未打开)。
    @State private var addHourVM: AddHourViewModel?
    /// 装配失败的人话文案(alert 显式报错,不静默不开)。
    @State private var addHourError: String?

    var body: some View {
        NavigationStack {
            ZStack {
                // 2026-11-21 今日 tab 试点暖白纸面(仅本 tab,拍板见 DESIGN.md Decisions Log)
                BaziTheme.todayPaper.ignoresSafeArea()
                content
                    // TASK-49.2:顶上一行(看别人「正在看 · 妈妈的命盘 · 换回我的盘」/ 看自己
                    // 「我自己的命盘」)。用 safeAreaInset 而非 VStack:内容从这一行下面开始,
                    // 这一行画在内容之上,背景向上铺到状态栏;没有那一行时布局一字不变
                    .safeAreaInset(edge: .top, spacing: 0) {
                        if let currentChart, showsStrip {
                            ViewedChartStrip(current: currentChart, surface: BaziTheme.todayPaper) {
                                ViewedChartPersistence.returnToOwn()
                            }
                        }
                    }
            }
            // D2(2026-09-29 拍板):四 tab 统一去系统导航标题,防系统字体与水墨
            // 层打架;导航栏本身保留(合盘「编辑名单」toolbar 已随配置页退役,
            // 2026-09-29 P7)。
            // S10:补时辰 sheet。关闭统一刷新——重算换新盘 → resolveCurrentChart
            // 按 hash 变化全量重载(完整版运势);静默态写穿 → refreshHourFlags
            /// 轻量重读判据(末尾行文案降中性),不重跑排盘管线。
            .sheet(item: $addHourVM, onDismiss: { refreshAfterAddHour() }) { vm in
                AddHourSheet(
                    vm: vm,
                    onCancel: { addHourVM = nil },
                    onRecalculated: { _ in }
                )
            }
            // TASK-32.8:当前盘在别的页面被新盘替换 → hash 变化触发全量重载
            .onReceive(NotificationCenter.default.publisher(for: .primaryChartReplaced)) { _ in
                refreshAfterAddHour()
            }
            .alert(
                L10n.AddHour.errorAlertTitle,
                isPresented: Binding(
                    get: { addHourError != nil },
                    set: { if !$0 { addHourError = nil } }
                )
            ) {
                Button(L10n.Common.ok, role: .cancel) {}
            } message: {
                Text(addHourError ?? "")
            }
        }
        .task {
            if vm == nil {
                vm = DailyFortuneViewModel(
                    orchestrator: env.dailyFortuneOrchestrator,
                    chartStore: env.chartSnapshotStore,
                    dailyStore: env.dailyFortuneSnapshotStore,
                )
            }
            await resolveCurrentChart()
        }
        .onAppear { isOnScreen = true }
        .onDisappear { isOnScreen = false }
        // TASK-49.2:换人 / 换回 / 更正后换了 hash / 只改名。顶上那行立刻更新;hash 变了
        // 才清旧管线,页面在屏幕上才重新加载。resolver 自清时会同步再发本通知,放进 Task。
        .onReceive(NotificationCenter.default.publisher(for: .viewedChartChanged)) { _ in
            Task { await handleViewedChartChange() }
        }
        .onChange(of: hasSeenOnboarding) { _, newValue in
            // 命盘存档增删的两个时刻(onboarding 提交成功 / Profile 重置)都落到这里。
            // 重解析会按 hash 是否变化决定是否强制重载(见 resolveCurrentChart)。
            AppLogger.app.info(
                "DailyFortuneView hasSeenOnboarding 变化 →\(newValue, privacy: .public)，重新解析命盘"
            )
            Task { await resolveCurrentChart() }
        }
        .onChange(of: scenePhase) { _, newPhase in
            if newPhase == .active {
                vm?.checkBusinessDateChanged(
                    currentChartHash: currentChartHash,
                    ziHourRule: currentZiHourRule,
                )
            }
        }
        .onReceive(
            NotificationCenter.default.publisher(
                for: .NSCalendarDayChanged
            )
        ) { _ in
            vm?.checkBusinessDateChanged(
                currentChartHash: currentChartHash,
                ziHourRule: currentZiHourRule,
            )
        }
    }

    /// 现在看的是哪张盘(TASK-49.2:经 `CurrentChartResolver`,不再各自取最新 link——
    /// 看别人时取的是别人的盘)→ hash + zi_hour_rule → 触发链路。
    @MainActor
    private func resolveCurrentChart() async {
        do {
            guard let current = try env.currentChartResolver.resolve() else {
                // 没有自己的盘(重置命盘 / 老安装):脱离旧盘的任何状态,显示空态
                currentChart = nil
                currentChartHash = nil
                vm?.resetForChartChange()
                vm?.state = .chartMissing
                return
            }
            currentChart = current
            // 取对应 ChartSnapshot 的 ziHourRule
            let snapshot = try env.chartSnapshotStore.get(contentHash: current.contentHash)
            if let chart = snapshot {
                currentZiHourRule = chart.ziHourRule
            }
            // 命盘身份变化(onboarding 落地 / 重置后重排换盘 / 换人看)时,必须先脱离旧状态并
            // 取消旧盘的在飞管线,否则 VM.onAppear 的「已 ready 就跳过」守卫会让旧盘数据
            // (或过期 .chartMissing)一直挂在屏幕上,旧解读晚到还会写到新盘上。同盘重进则
            // 不动,避免切 Tab 闪 loading。
            let hashChanged = current.contentHash != currentChartHash
            currentChartHash = current.contentHash
            if hashChanged {
                vm?.resetForChartChange()
            }
            vm?.onAppear(
                currentChartHash: currentChartHash,
                ziHourRule: currentZiHourRule,
            )
        } catch {
            AppLogger.persistence.error(
                "op=dailyFortune.resolveChart failed error=\(String(describing: error), privacy: .public)"
            )
            // 不静默吞:把失败传给 UI(人话文案,原始 error 已记上方日志)
            vm?.state = .failed(.generic(message: String(localized: "读取命盘存档失败，请重试")))
        }
    }

    /// 收到 `viewedChartChanged`(TASK-49.2):顶上那行立刻跟着新记录走;hash 变了才清旧
    /// 管线(`resetForChartChange`:取消三个在飞任务,旧盘的解读不再落地、也不再扣次数),
    /// **页面在屏幕上才重新加载**,不在就等下次进来的 `.task`。
    @MainActor
    private func handleViewedChartChange() async {
        let previousHash = currentChartHash
        do {
            let resolved = try env.currentChartResolver.resolve()
            currentChart = resolved
            guard resolved?.contentHash != previousHash else { return }
            vm?.resetForChartChange()
            currentChartHash = nil
            if isOnScreen {
                await resolveCurrentChart()
            }
        } catch {
            AppLogger.persistence.error(
                "op=dailyFortune.viewedChartChanged resolve failed error=\(String(describing: error), privacy: .public)"
            )
            // 不知道现在看的是谁:旧管线同样作废,页面上的人由下次取盘决定
            currentChart = nil
            vm?.resetForChartChange()
            currentChartHash = nil
            if isOnScreen {
                await resolveCurrentChart()
            }
        }
    }

    /// 顶上一行只在有盘可看的态显示(与深度页 .ready / .chartFailed 同口径;日柱歧义拦截页
    /// 是深度页 dayAmbiguous 的对应态,也显示——否则看别人时在这一页没有「换回」出口)。
    /// 排盘等待 / 空态不显示。
    private var showsStrip: Bool {
        guard let vm else { return false }
        switch vm.state {
        case .ready, .failed, .hourAmbiguousBlocked:
            return true
        default:
            return false
        }
    }

    @ViewBuilder
    @MainActor
    private var content: some View {
        if let vm {
            switch vm.state {
            case .empty:
                LoadingStateView(title: String(localized: "准备中…"))
            case .loading:
                // S6(2026-09-30 BP 评审 R2):不再整屏空白占位——日期/星期本地
                // 可得先出,hero 位置 hairline 骨架,AI 区自带 .fetching 指示;
                // 确定性部分(流日柱等)回来即切换 .ready。
                DailyLoadingSkeletonView()
            case .chartMissing:
                DailyFortuneEmptyView()
            case .hourAmbiguousBlocked:
                // S09 日柱歧义全拦(D5):没有日主 → 免费降级不成立,VM 已拦在
                // 阶段 1 之前(两类请求都不发起)。拦截表达复用 S07 组件;
                // S10 接线:CTA → 补时辰 sheet(补上确定时辰即解日柱歧义),
                // 静默态文案降中性。
                HourUnknownGateNotice(
                    title: L10n.PaywallGate.dailyFortuneTitle,
                    reason: L10n.PaywallGate.dailyFortuneReason,
                    silenced: vm.isHourUnknownAccepted,
                    onAddHour: { openAddHourSheet() }
                )
                .padding(.horizontal, 32)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            case .ready(let response, let interpretState, let businessDate):
                DailyFortuneMainView(
                    vm: vm,
                    response: response,
                    interpretState: interpretState,
                    businessDate: businessDate,
                    chartHash: currentChartHash,
                    ziHourRule: currentZiHourRule,
                    onRefresh: { handleRefresh() },
                    onGenerateInterpret: {
                        vm.generateInterpretation(currentChartHash: currentChartHash)
                    },
                    // S10:D7 触点 2(末尾静默行)→ 补时辰 sheet
                    onAddHour: { openAddHourSheet() },
                    // S4c 问事钱包(AppEnvironment 持有,换盘/换日不重建)
                    askWallet: env.askWallet,
                )
            case .failed(let userError):
                ErrorStateView(
                    userFacingError: userError,
                    retry: {
                        // TASK-49.2:取盘本身失败(hash 还不知道)→ 重跑取盘;直接
                        // onAppear(nil) 会显示「还没有命盘」
                        if currentChartHash == nil {
                            Task { await resolveCurrentChart() }
                        } else {
                            vm.onAppear(
                                currentChartHash: currentChartHash,
                                ziHourRule: currentZiHourRule,
                            )
                        }
                    }
                )
            }
        } else {
            ProgressView().tint(BaziTheme.cinnabar)
        }
    }

    private func handleRefresh() {
        Task {
            await vm?.refresh(
                currentChartHash: currentChartHash,
                ziHourRule: currentZiHourRule,
            )
        }
    }

    // MARK: - S10 补时辰(装配 + 关闭刷新)

    /// 打开补时辰 sheet(目标 = 当前命盘;装配失败显式 alert,不静默不开)。
    @MainActor
    private func openAddHourSheet() {
        guard let hash = currentChartHash else {
            AppLogger.app.warning("op=dailyFortune.openAddHour skip reason=no_chart_hash")
            return
        }
        do {
            addHourVM = try AddHourViewModel.make(
                snapshotHash: hash,
                orchestrator: env.deepAnalysisOrchestrator,
                chartStore: env.chartSnapshotStore,
                linkStore: env.userSnapshotLinkStore,
                replacement: env.syncManager,
                // 正在看别人时标题写那个人的称呼(TASK-49.4;只用于显示,不建 link)
                titleAlias: currentChart?.contentHash == hash ? currentChart?.otherAlias : nil
            )
        } catch {
            AppLogger.app.error(
                "op=dailyFortune.openAddHour failed hash=\(hash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            addHourError = (error as? LocalizedError)?.errorDescription ?? L10n.AddHour.errorRebuild
        }
    }

    /// sheet 关闭统一刷新:重算换新盘 → hash 变化触发全量重载(完整版运势 +
    /// 判据翻转);静默态写穿 → 轻量重读判据。取消 → 幂等。
    @MainActor
    private func refreshAfterAddHour() {
        Task {
            await resolveCurrentChart()
            vm?.refreshHourFlags(chartHash: currentChartHash)
        }
    }
}

// MARK: - S6 加载骨架(日期先行,2026-09-30 BP 评审 R2)

/// `.loading` 态骨架:日期/星期本地即时可得先出(呼应 hero 日期区的
/// 大数字日 + 星期,字号/布局刻意更轻——骨架是占位不是复刻),
/// 流日柱/解读位用 hairline 骨架条占位,
/// 底部一行「正在读取今天与你命盘的关系…」+ 微指示器。
/// 排版语言对齐 DESIGN.md:hairline 而非灰块,dashed 专用于锁框不用于骨架。
private struct DailyLoadingSkeletonView: View {
    var body: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 60)

            VStack(spacing: 6) {
                Text(verbatim: "\(Calendar.current.component(.day, from: Date()))")
                    .font(BaziFont.display(size: 44))
                    .foregroundStyle(BaziTheme.ink)
                Text(BaziDateFormatter.weekdayShort.string(from: Date()))
                    .font(BaziFont.caption(size: 11))
                    .tracking(2)
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }

            VStack(spacing: 10) {
                skeletonBar(width: 150)
                skeletonBar(width: 220)
                skeletonBar(width: 180)
            }
            .padding(.top, 34)

            HStack(spacing: 8) {
                ProgressView()
                    .controlSize(.mini)
                    .tint(BaziTheme.inkMuted)
                Text(L10n.DailyFortune.loadingReading)
                    .font(BaziFont.caption(size: 11))
                    .tracking(1.5)
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .padding(.top, 28)

            Spacer()
        }
        .frame(maxWidth: .infinity)
        .padding(.horizontal, 34)
    }

    private func skeletonBar(width: CGFloat) -> some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(width: width, height: 8)
    }
}
