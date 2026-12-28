import SwiftUI
import SwiftData

/// Tab 1:深度解析(状态机根,方案 §一 + DESIGN.md §Color)。
///
/// 主状态机:
/// - .empty / .formInvalid → BirthFormView(2026-08-16 起仅**无存档盘**时兜底:
///   有存档则 resolveArchivedChart 直读 → .ready,对齐 2026-08-01 决策 #4
///   「chart 立即可见 + β 点击触发」;表单新建他人的盘走「我的」Tab)
/// - .calculating(stage) → 分阶段加载文案
/// - .ready(response, _) → DeepAnalysisResultView(AI 子状态独立)
/// - .chartFailed(message) → 原始错误 + 重试
///
/// VM 首次 appear 时用 env.deepAnalysisOrchestrator 创建(@State + .task)。
struct DeepAnalysisView: View {
    @EnvironmentObject private var env: AppEnvironment
    @Environment(\.scenePhase) private var scenePhase
    @State private var vm: DeepAnalysisViewModel?
    /// 存档直读只跑一次(.task 在 TabView 下每次切 Tab 重触发)。兼作表单渲染闸门:
    /// resolve 完成前 .empty 显示「准备中…」,避免表单闪一帧再切 .ready。
    @State private var hasResolvedArchive = false
    /// 当前 .chartFailed 是否源于存档读取失败(区别于 calculate 网络失败)。
    /// 决定 errorView 的「重试」语义:存档失败 → 重跑 resolveArchivedChart;
    /// 排盘失败 → vm.retryCalculation。任何离开错误态的动作都清零(返回表单 /
    /// 重新 resolve),避免残留 flag 误劫持后续 calculate 失败的重试。
    @State private var archiveLoadFailed = false

    // S10 补时辰升级闭环(D7):
    /// 补时辰 sheet VM(sheet(item:) 装配;nil = 未打开)。
    @State private var addHourVM: AddHourViewModel?
    /// 补时辰入口装配失败的人话文案(存档缺失/payload 损坏 → alert 显式报错,
    /// 不静默不开)。
    @State private var addHourError: String?

    // 盘面小景 S2:阅读页导航(path 单值替换,章间跳转不叠栈)
    /// 当前阅读的章(nil/空 = 未进阅读页)。开卷/续读/目录行/翻章统一写这里。
    @State private var path: [ModuleID] = []
    /// 付费墙 sheet(挂根上:阅读页 push 中也能从翻章/锁态触发)。
    @State private var showPaywall = false
    /// 付费墙的个人化内容(TASK-38.10):`openPaywall()` 在 `showPaywall = true` **之前**
    /// 算好存这里,sheet 闭包只读。原先写在闭包里现算,父视图每刷新一次就重解析一遍
    /// M0 / M1 并重打日志,而 `PaywallView` 只认第一次的 VM,后面算的都白算。
    /// 不用 `.onChange(of: showPaywall)` 补算:sheet 内容可能在 onChange 之前求值,
    /// 第一次的 VM 会停在 nil(静态预告行)。nil = 打开时不在 .ready 态(sheet 自己会
    /// 记 `state_not_ready`),`PaywallView` 按没有个人内容处理。
    @State private var paywallPersonal: PaywallPersonalLines?

    /// 排盘等待页可收起(2026-09-08):收起 = 回表单 + 顶部横幅,排盘后台继续。
    /// state 离开 .calculating(成功/失败/取消)自动复位,下次提交从全屏等待页起步。
    @State private var isCalcCollapsed = false

    var body: some View {
        NavigationStack(path: $path) {
            ZStack {
                BaziTheme.paper.ignoresSafeArea()
                content
            }
            // D2(2026-09-29 拍板):四 tab 统一去系统导航标题,防系统字体与水墨层打架;
            // 栏本身保留。push 出去的章节阅读页自带标题,不受影响。
            // 盘面小景 S2:章节阅读页(全仓首个 navigationDestination,仅本栈)
            .navigationDestination(for: ModuleID.self) { module in
                if let vm, case .ready(let response, _) = vm.state {
                    ChapterReadingView(
                        vm: vm,
                        module: module,
                        response: response,
                        onShowPaywall: { openPaywall() },
                        onNavigate: { target in path = [target] },
                        // 重新排盘出口(2026-10-08 外评 #7):用户已在深度 tab,
                        // switchTab 无可见效果——清阅读页导航 + reset 回排盘表单
                        onRecalculateChart: {
                            path = []
                            vm.reset()
                        }
                    )
                } else {
                    // 阅读页依赖 .ready;状态机回退时诚实报错不闪空屏
                    ErrorStateView(
                        error: UserFacingError.generic(message: String(localized: "命盘状态已变化，请返回重进")),
                        retry: { path = [] }
                    )
                }
            }
            // 盘面小景 S2:付费墙从 ResultView 迁根上(购买成功 → 重跑 locked 模块)
            .sheet(isPresented: $showPaywall) {
                if let vm, case .ready(let response, _) = vm.state {
                    PaywallView(
                        viewModel: PaywallViewModel(
                            module: .deepAnalysis,
                            contentHash: response.contentHash,
                            purchaseManager: env.purchaseManager,
                            // S07:时辰未知但日柱确定 → 免费照给 + 付费墙拦
                            // (墙内显示补时辰引导);日柱歧义到不了内容页。
                            hourUnknownGate: response.hourUnknownGate,
                            // S10:静默态 → 墙内拦截文案降中性
                            hourUnknownSilenced: response.isHourSilenced,
                            // TASK-35:每章露出已有的个人内容(M0 结论句 / 命盘事实 +
                            // 该章 prompt 真正用到的 M0 / M1 字段)。TASK-38.10:值在
                            // `openPaywall()` 里算好,这里只读
                            personal: paywallPersonal,
                            // D7 触点 3:关付费墙 → 开补时辰 sheet
                            onAddHour: {
                                showPaywall = false
                                openAddHourSheet(hash: response.contentHash)
                            },
                            onPurchaseSuccess: {
                                // 购买 / 恢复成功 → 立即重跑 .locked 模块(守卫重查 entitlement
                                // 放行);阅读页若正开在锁章上,状态流自动翻 fetching/ok,不 pop。
                                // 2026-12-14 付费墙改版 D4:这里不再关 sheet——未绑定账号的用户
                                // 买完要先看到「已解锁 + 绑定账号」,关闭由 PaywallView 自己做
                                vm.retryLockedV1Modules()
                            }
                        )
                    )
                } else {
                    // 理论不可达(showPaywall 只在 .ready 内容层可触发);不静默,显式记录
                    let _ = AppLogger.app.error("deepView.paywallSheet state_not_ready(付费墙在非 .ready 态被请求)")
                    EmptyView()
                }
            }
            // S10:补时辰 sheet(单一入口组件;关闭即重解析最新 link——补时辰换新
            // 盘 → 新 hash 直读 .ready;静默态写穿 → payload 刷新,拦截文案降级)
            .sheet(item: $addHourVM, onDismiss: { refreshAfterAddHour() }) { vm in
                AddHourSheet(
                    vm: vm,
                    onCancel: { addHourVM = nil },
                    onRecalculated: { _ in }
                )
            }
            // TASK-32.8:当前盘在别的页面被新盘替换(「我的」页修改出生信息 / 启动重放)
            // → 与补时辰 sheet 关闭同款重解析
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
            // 断点续跑(2026-09-08):回前台自动续未完成的章。只 resume 不 hydrate
            // (回填收敛在 calculate/loadArchived 两个低频点);后台被掐后链 Task
            // 挂起不死亡,isChainRunning 拦住重复起链,Task 回前台自然恢复。
            // L3/F1:离线类翻译失败也在回前台自动重试一次(至多一次,防循环)。
            .onChange(of: scenePhase) { _, phase in
                if phase == .active {
                    vm?.retryOfflineTranslationIfNeeded()
                    vm?.resumeV1ChainIfNeeded()
                }
            }
            #if DEBUG
            .toolbar {
                NavigationLink {
                    SwiftDataCRUDView()
                } label: {
                    Image(systemName: "ladybug")
                        .foregroundStyle(BaziTheme.cinnabar)
                }
            }
            #endif
        }
        .task {
            if vm == nil {
                let newVM = DeepAnalysisViewModel(
                    orchestrator: env.deepAnalysisOrchestrator,
                    entitlementStore: env.entitlementStore
                )
                // 命盘存档后消费 pendingReturnTab:若有则切回原 Tab + 清零。
                // 用 [weak env] 避免持有 EnvironmentObject 生命周期错乱。
                newVM.onChartArchived = { [weak env] in
                    guard let env else {
                        AppLogger.app.error("deepVM.onChartArchived env 已释放，无法消费 pendingReturnTab")
                        return
                    }
                    guard let returnTab = env.pendingReturnTab else {
                        // nil = 用户从深度解析 Tab 直接触发,无切回需求。打 debug 便于排查。
                        AppLogger.app.debug("deepVM.onChartArchived pendingReturnTab=nil，保持当前 Tab")
                        return
                    }
                    env.pendingReturnTab = nil
                    AppLogger.app.info(
                        "deepVM.onChartArchived switch_back tab=\(returnTab.switchKey, privacy: .public)"
                    )
                    NotificationCenter.default.post(
                        name: .switchTab, object: nil,
                        userInfo: ["tab": returnTab.switchKey]
                    )
                }
                vm = newVM
            }
            await resolveArchivedChart()
        }
        // 排盘收起态复位:state 离开 .calculating 即收起完成,横幅自然隐藏;
        // 复位标志避免「下次提交直接落在收起态」的残留(2026-09-08 可收起改造)。
        .onChange(of: vm?.state) { _, newState in
            if case .calculating = newState {} else {
                isCalcCollapsed = false
            }
        }
    }

    /// 从存档直读当前命盘(2026-08-16 改造,落地 2026-08-01 决策 #4 前半句
    /// 「chart 立即可见」):最新 UserSnapshotLink → ChartSnapshot → decode payload
    /// → .ready,免去 onboarding 后重复填表。取盘语义与 DailyFortuneView
    /// .resolveCurrentChart 一致(createdAt 倒序第一条 = 最近一张)。
    ///
    /// 分支:
    /// - 无任何 link → 保持 .empty(BirthFormView 兜底;合盘空态 / 今日运势
    ///   chartMissing CTA 引流都只在无盘时发生,走表单路径不受影响)
    /// - link 有但 ChartSnapshot 缺失 / payload decode 失败 → .chartFailed 显式
    ///   报错(错误显式传播,不静默回落表单;现有 UI 带「返回表单」逃生口)
    @MainActor
    private func resolveArchivedChart() async {
        guard !hasResolvedArchive else { return }
        guard let vm else {
            // 不先置 hasResolvedArchive:vm 缺失时保持闸门开启,下次 .task 重试,
            // 避免 UI 永久卡「准备中…」(防御性顺序,理论不可达)
            AppLogger.app.error("deepView.resolveArchive vm_missing(理论不可达，.task 先建 VM)")
            return
        }
        hasResolvedArchive = true
        archiveLoadFailed = false
        let ctx = env.modelContainer.mainContext
        do {
            // links 取盘刻意与 DailyFortuneView.resolveCurrentChart 同款裸 fetch
            // (createdAt 倒序第一条),不走 UserSnapshotLinkStore.list(userId:):
            // 单方面按 userId 过滤会在登录迁移中间态(link.userId 从 userLocalId
            // 迁到 user_id)与今日运势的取盘语义分叉,两 Tab 判定不一致。
            let links = try ctx.fetch(FetchDescriptor<UserSnapshotLink>(
                sortBy: [SortDescriptor(\.createdAt, order: .reverse)]
            ))
            guard let link = links.first else {
                AppLogger.app.info("deepView.resolveArchive no_links → 表单兜底")
                return
            }
            // snapshot 查询走 store 抽象(规则 2 hit/miss 日志 + 与 decodeResponse
            // 同源;不裸写 FetchDescriptor 造成一半 store 一半裸查的割裂)
            let snapshotHash = link.snapshotHash
            guard let snapshot = try env.chartSnapshotStore.get(contentHash: snapshotHash) else {
                AppLogger.persistence.error(
                    "op=deepView.resolveArchive snapshot_missing hash=\(snapshotHash, privacy: .public) alias=\(link.alias, privacy: .private)"
                )
                archiveLoadFailed = true
                vm.state = .chartFailed(.generic(message: String(localized: "命盘存档读取失败，请重新排盘")))
                return
            }
            // 直接 decode 进页;存档缺出生信息原料(D4 B1,老快照)由生成链 /
            // 翻译链落「重新排盘」出口
            let response = try env.chartSnapshotStore.decodeResponse(from: snapshot)
            vm.loadArchivedChart(response: response, request: snapshot.archivedDisplayRequest)
        } catch {
            AppLogger.persistence.error(
                "op=deepView.resolveArchive failed error=\(String(describing: error), privacy: .public)"
            )
            archiveLoadFailed = true
            vm.state = .chartFailed(.generic(message: String(localized: "命盘存档读取失败，请重新排盘")))
        }
    }

    /// 存档读取失败的「重试」:重跑 resolveArchivedChart(而非 vm.retryCalculation —
    /// 存档直读路径下表单字段从未填充,calculate 只会撞 validateForm 落 formInvalid,
    /// 对用户是驴唇不对马嘴的报错)。先 reset 回 .empty + 关闸门,resolve 期间显示
    /// 「准备中…」,重跑结果覆盖状态(成功 → .ready;再失败 → .chartFailed)。
    @MainActor
    private func retryArchiveResolve() {
        archiveLoadFailed = false
        hasResolvedArchive = false
        vm?.reset()
        Task { await resolveArchivedChart() }
    }

    // MARK: - S10 补时辰(装配 + 关闭刷新)

    /// 已落定模块的文本(`.ok` 里的 text);其余状态(未生成 / 失败 / 锁定)→ nil。
    /// TASK-35:付费墙的主线桥接与「据」行只用**已生成**的免费章内容。
    private static func moduleText(_ state: ModuleState?) -> String? {
        if case .ok(let text, _)? = state { return text }
        return nil
    }

    /// 打开付费墙(TASK-38.10):两处 `onShowPaywall`(阅读页锁章 / 主页 CTA)都走这里。
    /// 个人化内容只在这一处算一次,先写 `paywallPersonal` 再置 `showPaywall`,sheet 闭包
    /// 里不再现算。模块文本是用户当前语言的(切语言后 VM 已翻译),直接用;不在 .ready
    /// 态时个人内容留 nil,`showPaywall` 照置(该路径理论不可达,sheet 内记 error)。
    @MainActor
    private func openPaywall() {
        if let vm, case .ready(let response, _) = vm.state {
            paywallPersonal = PaywallPersonalLines.deep(
                response: response,
                m0: Self.moduleText(vm.moduleStates[.m0]),
                m1: Self.moduleText(vm.moduleStates[.m1]),
                module: .deepAnalysis)
        } else {
            paywallPersonal = nil
        }
        showPaywall = true
    }

    /// 打开补时辰 sheet(装配失败显式 alert,不静默不开)。
    @MainActor
    private func openAddHourSheet(hash: String) {
        do {
            addHourVM = try AddHourViewModel.make(
                snapshotHash: hash,
                orchestrator: env.deepAnalysisOrchestrator,
                chartStore: env.chartSnapshotStore,
                linkStore: env.userSnapshotLinkStore,
                replacement: env.syncManager
            )
        } catch {
            AppLogger.app.error(
                "op=deepView.openAddHour failed hash=\(hash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            addHourError = (error as? LocalizedError)?.errorDescription ?? L10n.AddHour.errorRebuild
        }
    }

    /// sheet 关闭(重算换新盘 / 静默态写穿 / 取消)统一重解析最新 link:
    /// 新盘 → loadArchivedChart 直读 .ready(判据/缓存/付费墙自然翻到新 hash);
    /// 静默态 → payload 重读,拦截文案刷新;取消 → 幂等无副作用。
    @MainActor
    private func refreshAfterAddHour() {
        hasResolvedArchive = false
        Task { await resolveArchivedChart() }
    }

    @ViewBuilder
    @MainActor
    private var content: some View {
        if let vm {
            switch vm.state {
            case .empty, .formInvalid:
                // 存档 resolve 完成前显示加载态;resolve 后无盘才落到表单(兜底)
                if hasResolvedArchive {
                    BirthFormView(vm: vm, onSubmit: vm.calculate)
                } else {
                    LoadingStateView(title: String(localized: "准备中…"))
                }
            case .calculating(let stage):
                // 收起 = 回表单 + 横幅(排盘后台继续);CTA 由 BirthFormView 按
                // vm.isCalculating 置灰防双发。未收起 = 全屏等待页(带收起入口)。
                if isCalcCollapsed {
                    VStack(spacing: 0) {
                        ChartCalculatingBanner(
                            onExpand: {
                                withAnimation(.easeOut(duration: 0.25)) { isCalcCollapsed = false }
                            },
                            onCancel: { vm.cancelCalculation() }
                        )
                        .padding(.horizontal, BaziTheme.Spacing.page)
                        .padding(.top, BaziTheme.Spacing.md)
                        BirthFormView(vm: vm, onSubmit: vm.calculate)
                    }
                } else {
                    calculatingView(stage: stage) {
                        withAnimation(.easeOut(duration: 0.25)) { isCalcCollapsed = true }
                    }
                }
            case .ready(let response, _):
                // S07:日柱歧义(late_night 是/不确定或节气边界比对命中)→ 不进内容页,
                // 免费 2 章亦拦(没有日主,S06 降级叙事轴不存在),直接拦截态
                // (与付费墙拦截同款表达)。判据单一事实源 = payload(D5 终态语义)。
                // S10:拦截页 CTA → 补时辰 sheet(补上确定时辰即解日柱歧义)。
                if response.hourUnknownGate == .dayAmbiguous {
                    VStack(spacing: 24) {
                        HourUnknownGateNotice(
                            title: L10n.PaywallGate.dayAmbiguousTitle,
                            reason: L10n.PaywallGate.dayAmbiguousReason,
                            silenced: response.isHourSilenced,
                            onAddHour: { openAddHourSheet(hash: response.contentHash) }
                        )
                        Button(L10n.PaywallGate.backToForm) {
                            vm.reset()
                        }
                        .font(BaziFont.fixed(.caption))
                        .foregroundStyle(BaziTheme.cinnabar)
                    }
                    .padding()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                } else if let request = vm.lastRequest {
                    // 盘面小景 S2:主页(hero + 捌章目录 + CTA);细目/阅读页走 push
                    DeepAnalysisHomeView(
                        vm: vm,
                        response: response,
                        request: request,
                        onAddHour: { openAddHourSheet(hash: response.contentHash) },
                        onOpenChapter: { module in path = [module] },
                        onShowPaywall: { openPaywall() }
                    )
                    // 换盘守卫(three-check R2):补时辰重算/存档切换 → 新 hash 时
                    // VM 已清洗 moduleStates,旧阅读页若还压在栈里会拿到清洗后的
                    // 空 .pending(「布算中」无人触发)——清 path 弹回主页从新盘开卷
                    .onChange(of: response.contentHash) { _, _ in
                        if !path.isEmpty {
                            path = []
                            AppLogger.app.info("deepView.chart_changed_clear_reading_path")
                        }
                    }
                } else {
                    VStack {
                        Text("数据异常:无请求记录")
                            .foregroundStyle(.red)
                        Button("返回表单") { vm.reset() }
                            .foregroundStyle(BaziTheme.cinnabar)
                    }
                }
            case .chartFailed(let userError):
                // 重试语义按失败来源分派:存档读取失败 → 重跑 resolve;
                // 排盘(calculate)失败 → 重跑网络计算。返回表单时清残留 flag。
                errorView(
                    error: userError,
                    retry: archiveLoadFailed ? retryArchiveResolve : vm.retryCalculation,
                    onBack: {
                        archiveLoadFailed = false
                        vm.reset()
                    }
                )
            }
        } else {
            ProgressView()
                .tint(BaziTheme.cinnabar)
        }
    }

    private func calculatingView(stage: LoadingStage, onCollapse: @escaping () -> Void) -> some View {
        VStack(spacing: 16) {
            ProgressView()
                .tint(BaziTheme.cinnabar)
            Text(stage.text)
                .font(BaziFont.fixed(.body))
                .foregroundStyle(BaziTheme.inkMuted)
            // 排盘等待页可收起(2026-09-08):收起回表单,排盘后台继续
            Button(action: onCollapse) {
                Text(L10n.ChartCalc.collapse)
                    .font(BaziFont.caption(size: 12))
                    .tracking(2)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 10)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .padding(.top, 8)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private func errorView(
        error: UserFacingError,
        retry: @escaping () -> Void,
        onBack: @escaping () -> Void
    ) -> some View {
        VStack(spacing: 16) {
            ErrorStateView(error: error, retry: retry)
            Button("返回表单", action: onBack)
                .font(BaziFont.fixed(.caption))
                .foregroundStyle(BaziTheme.cinnabar)
                .padding(.top, 8)
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// MARK: - Shared State Views(四态共用,被 Compatibility/DailyFortune/CRUDView 复用)

/// 排盘中收起态横幅(2026-09-08 排盘等待页可收起):dashed hairline 临时态盒
/// (DESIGN.md §Layout:虚线专用于临时态)。主行「排盘中」+ 副行「点击返回等待页」,
/// 点横幅主体回全屏等待页;右侧「×」取消排盘(state 复位,表单可改可再发)。
/// Onboarding 表单页与深度 Tab 表单两处复用。
struct ChartCalculatingBanner: View {
    /// 点击横幅主体:回全屏等待页。
    let onExpand: () -> Void
    /// 「×」:取消排盘。
    let onCancel: () -> Void

    var body: some View {
        HStack(spacing: 12) {
            ProgressView()
                .controlSize(.small)
                .tint(BaziTheme.inkMuted)
            VStack(alignment: .leading, spacing: 3) {
                Text(L10n.ChartCalc.bannerTitle)
                    .font(BaziFont.caption(size: 11))
                    .tracking(1)
                    .foregroundStyle(BaziTheme.inkMuted)
                Text(L10n.ChartCalc.bannerExpandHint)
                    .font(BaziFont.caption(size: 10))
                    .tracking(1)
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }
            Spacer()
            Button(action: onCancel) {
                Image(systemName: "xmark")
                    .font(BaziFont.caption(size: 11))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(6)
                    // 44pt 最小命中区(HIG):取消是横幅上的破坏性意图,命中区过小
                    // 会落到外层 onTapGesture(误触=回全屏等待页,取消落空无反馈)
                    .frame(minWidth: 44, minHeight: 44)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(L10n.ChartCalc.cancel)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .overlay(
            RoundedRectangle(cornerRadius: 5)
                .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
        )
        .contentShape(Rectangle())
        .onTapGesture(perform: onExpand)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(L10n.ChartCalc.bannerTitle)
        .accessibilityHint(L10n.ChartCalc.bannerExpandHint)
        .accessibilityAddTraits(.isButton)
    }
}

/// 四态共用:加载中
struct LoadingStateView: View {
    let title: String
    var body: some View {
        VStack(spacing: 16) {
            ProgressView()
                .tint(BaziTheme.cinnabar)
            Text(title)
                .font(BaziFont.fixed(.body))
                .foregroundStyle(BaziTheme.inkMuted)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// 四态共用:空态
struct EmptyStateView: View {
    let title: String
    let subtitle: String
    let ctaTitle: String
    let action: () -> Void

    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "wind")
                .font(.system(size: 48))
                .foregroundStyle(BaziTheme.ink.opacity(0.4))
            Text(title)
                .font(BaziFont.fixed(.title2).weight(.semibold))
                .foregroundStyle(BaziTheme.ink)
            Text(subtitle)
                .font(BaziFont.fixed(.subheadline))
                .foregroundStyle(BaziTheme.inkMuted)
                .multilineTextAlignment(.center)
            Button(action: action) {
                Text(ctaTitle)
                    .font(BaziFont.fixed(.body).weight(.semibold))
                    .foregroundStyle(BaziTheme.onInkDeep)
                    .padding(.horizontal, 32)
                    .padding(.vertical, 12)
                    .background(BaziTheme.inkDeep, in: RoundedRectangle(cornerRadius: 5))
            }
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// 四态共用:成功态卡片
struct SuccessCardView: View {
    let title: String
    let bodyText: String
    let ctaTitle: String?
    let action: (() -> Void)?

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "checkmark.seal")
                .font(.system(size: 40))
                .foregroundStyle(BaziTheme.jade)
            Text(title)
                .font(BaziFont.fixed(.title2).weight(.semibold))
                .foregroundStyle(BaziTheme.ink)
            Text(bodyText)
                .font(BaziFont.fixed(.subheadline))
                .foregroundStyle(BaziTheme.ink)
                .multilineTextAlignment(.center)
            if let ctaTitle, let action {
                Button(action: action) {
                    Text(ctaTitle)
                        .font(BaziFont.fixed(.body).weight(.semibold))
                        .foregroundStyle(BaziTheme.onInkDeep)
                        .padding(.horizontal, 32)
                        .padding(.vertical, 12)
                        .background(BaziTheme.inkDeep, in: RoundedRectangle(cornerRadius: 5))
                }
            }
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
