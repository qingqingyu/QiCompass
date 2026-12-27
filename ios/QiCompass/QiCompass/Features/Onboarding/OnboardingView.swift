import SwiftUI

/// 首启动 onboarding(全屏呈现;2026-08-13 三屏重构,6 屏压成 3 屏)。
///
/// 2026-08-13 grill-me 重构(用户决策,事实源 `生肖设计决策.md`):
/// 1. **Welcome**(吸引屏:墨圆 + 竖排题字 + 一句大标题 + 「免费」按钮)
/// 2. **出生表单**(点按钮进入,左上返回;提交前再弹确认页)
/// 3. **生肖反馈**(终态屏:生肖 + 过去那一年 + 人格 + 好朋友/需磨合 + CTA,不可回退)
///
/// 结构决策(Q2):提交成功(vm.state → .ready)整体切换成 ZodiacRevealView 终态屏。
/// 反馈屏不可回退,CTA 是唯一出路,编辑走 Profile 重置命盘(与 2026-08-10 生肖决策
/// Q20 v1 不开放编辑一致)。前两屏 2026-12-26 起靠按钮翻页,不再是可左右滑的分页:
/// 分页只有一行「左滑」小字和几乎看不见的页码点,没有明确的下一步。
///
/// 信任文案下沉(Q1):隐私微文案 → 表单页底;完整版立场+隐私 → Profile 关于页。
/// (立场微文案原在反馈屏底,2026-10-11 拍板删除——生硬且无引导作用。)
///
/// 状态边界(Q7):提交成功即回调 onChartArchived(RootTabView 设 hasSeenOnboarding=true),
/// 修复"反馈屏 kill App → 重启重走 onboarding → 重复排盘"bug。
///
/// B2 约束保留(2026-08-01):只触发排盘 + chart 存档,**不**触发深度解析 AI 命书
/// (延后到用户主动进深度解析 Tab,β 点击触发)。
struct OnboardingView: View {
    /// 反馈屏 CTA 点击回调(RootTabView:收起引导 + 切到深度解析)。
    let onComplete: () -> Void
    /// 提交成功(chart 已存档)回调(RootTabView:hasSeenOnboarding = true)。
    let onChartArchived: () -> Void

    @EnvironmentObject private var env: AppEnvironment

    /// 前两屏(排盘开始后由 `vm.state` 接管)。rawValue 进翻页日志。
    private enum Page: String {
        case welcome = "Welcome"
        case birthForm = "BirthForm"
    }

    @State private var currentPage: Page = .welcome
    @State private var vm: DeepAnalysisViewModel?
    /// 防止 ready → 多次触发 onComplete(SwiftUI 重渲染时可重复调用)。
    /// S08 起降级态 CTA「继续」与正常态 CTA 走同一闸门(Q7 状态边界不分态)。
    @State private var completeGate = CompleteOnceGate()
    /// 提交前二次确认 sheet 触发态(生肖阶段 3:防新用户首次输错 → 重置命盘代价大)。
    @State private var showSubmitConfirm = false

    /// 排盘等待页可收起(2026-09-08):收起 = 回表单页 + 顶部横幅,排盘后台继续;
    /// 成功自动翻生肖 reveal 屏(状态机既有流转)。state 离开 .calculating 自动复位。
    @State private var isCalcCollapsed = false

    // S10 补时辰(S08 立春降级态的被迫例外触点,接同一 AddHourSheet):
    /// 补时辰 sheet VM(nil = 未打开)。
    @State private var addHourVM: AddHourViewModel?
    /// 装配失败的人话文案(alert 显式报错,不静默不开)。
    @State private var addHourError: String?

    var body: some View {
        ZStack {
            BaziTheme.paper.ignoresSafeArea()
            content
        }
        .sheet(isPresented: $showSubmitConfirm) {
            if let vm {
                BirthInfoConfirmSheet(
                    vm: vm,
                    onConfirm: {
                        showSubmitConfirm = false
                        AppLogger.app.info("OnboardingView 二次确认 → 触发 vm.calculate")
                        vm.calculate()
                    },
                    onCancel: {
                        showSubmitConfirm = false
                    }
                )
                // T12:medium(≈334-425pt)任何机型都装不下「核对 + 授权 + 按钮」,
                // 授权复选框与主按钮又必须同屏,故 large
                .presentationDetents([.large])
                .presentationDragIndicator(.visible)
                // 缺了它,内容盖不到的上下两截露出系统白底
                .presentationBackground(BaziTheme.paper)
            }
        }
        // S10:补时辰 sheet(嵌套 sheet;重算成功在 onRecalculated 里翻转 reveal)。
        .sheet(item: $addHourVM) { vm in
            AddHourSheet(
                vm: vm,
                onCancel: { addHourVM = nil },
                onRecalculated: { handleAddHourRecalculated($0) }
            )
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
        .onAppear {
            // 首启 onboarding 呈现的入口日志,用于排查"没弹"问题
            AppLogger.app.info("OnboardingView.onAppear 首启动引导呈现")
            Analytics.onboardingStepCompleted(.welcome)
        }
        .onChange(of: currentPage) { _, newPage in
            // 翻页日志:排查"卡在哪一页 / 用户中途退出"等问题
            AppLogger.app.info("OnboardingView 翻页 page=\(newPage.rawValue, privacy: .public)")
        }
        // 排盘收起态复位(2026-09-08):state 离开 .calculating(成功翻 reveal / 失败 /
        // 取消)即收起完成;不复位会让下次提交直接落在收起态。
        .onChange(of: vm?.state) { _, newState in
            if case .calculating = newState {
                // TASK-06:表单提交瞬间(进入排盘中)——hourKnown 取 VM 表单态
                Analytics.birthFormSubmitted(hourKnown: vm?.hourKnown ?? true)
                Analytics.onboardingStepCompleted(.birthForm)
            } else {
                isCalcCollapsed = false
            }
        }
        .task {
            if vm == nil {
                let newVM = DeepAnalysisViewModel(
                    orchestrator: env.deepAnalysisOrchestrator,
                    entitlementStore: env.entitlementStore
                )
                // 提交成功 → RootTabView 设 hasSeenOnboarding=true(Q7 状态边界)
                newVM.onChartArchived = { onChartArchived() }
                vm = newVM
                AppLogger.app.info("OnboardingView VM 创建完成")
            }
        }
    }

    // MARK: - 状态机内容

    @ViewBuilder
    @MainActor
    private var content: some View {
        if let vm {
            switch vm.state {
            case .empty, .formInvalid:
                // 第 1/2 屏:Welcome → 出生表单
                switch currentPage {
                case .welcome:
                    WelcomePage(onStart: { turn(to: .birthForm) })
                        .transition(.opacity)
                case .birthForm:
                    formPage(vm: vm)
                        .transition(.opacity)
                }
            case .calculating(let stage):
                // 排盘等待页可收起(2026-09-08):收起回表单页 + 横幅,排盘后台继续,
                // 成功后状态机自动翻 ZodiacRevealView;CTA 由 BirthFormView 按
                // vm.isCalculating 置灰防双发。引导保持模态(Q7 状态边界不动)。
                if isCalcCollapsed {
                    VStack(spacing: 0) {
                        ChartCalculatingBanner(
                            onExpand: {
                                withAnimation(.easeOut(duration: 0.25)) { isCalcCollapsed = false }
                            },
                            onCancel: { vm.cancelCalculation() }
                        )
                        .padding(.horizontal, BaziTheme.Spacing.page)
                        .padding(.vertical, BaziTheme.Spacing.md)
                        formPage(vm: vm)
                    }
                } else {
                    InkCalculatingView(title: stage.text) {
                        withAnimation(.easeOut(duration: 0.25)) { isCalcCollapsed = true }
                    }
                }
            case .ready(let response, _):
                // 第 3 屏:生肖反馈终态屏(提交成功 → 整体切换,无 swipe 回退)
                // S05:年柱歧义(S02/D10)→ 生肖系字段 null,传空串/chip 空数组(不 crash)
                // S08:`ZodiacRevealMode.resolve` 判空串 → 立春降级态(不展示生肖内容、
                // 不猜;CTA「继续」照常走 onComplete → CompleteOnceGate 状态边界不变,
                // 降级态完成 onboarding 不重复触发,Q7 onChartArchived 在提交成功即回调)
                // S10:.id(contentHash) —— 补时辰换新盘后 reveal 换身份重建:
                // 降级态翻转为完整 reveal(哇时刻补上),盖章动效随新身份重放。
                // 出生年按出生城市钟面取(S03 WYSIWYG;Calendar.current 会跨年漂移)。
                // birthDate 已 Optional 化(S03 日期必选):.ready 前置 validateForm 已保证
                // 非空。单值提出:年份行与说明页的 K5 说的是同一个出生年,不各自求值(T17)
                let birthWallYear = vm.birthDate.map {
                    vm.placeCalendar.component(.year, from: $0)
                }
                let lnyMismatch = Self.lnyMismatchText(
                    lny: response.lunarNewYearYear,
                    lichunGanZhi: response.pillars.year?.ganZhi,
                    lichunZodiac: response.yearBranchZodiac,
                    language: AppLanguage.current)
                ZodiacRevealView(
                    zodiac: response.yearBranchZodiac ?? "",
                    yearPillar: response.pillars.year?.ganZhi ?? "",
                    title: ZodiacHelper.revealTitle(
                        zodiac: response.yearBranchZodiac,
                        yearGanElement: response.pillars.year?.ganElement,
                        language: AppLanguage.current) ?? "",
                    yearLine: Self.revealYearLine(
                        lnyMismatch: lnyMismatch,
                        bornBeforeLichun: response.bornBeforeLichun,
                        birthYear: birthWallYear),
                    // T6/T17 优先级:K4(农历新年口径差异)优先,否则 K5(立春前)
                    basisLine: lnyMismatch ?? Self.beforeLichunText(
                        bornBeforeLichun: response.bornBeforeLichun,
                        birthYear: birthWallYear,
                        lichunGanZhi: response.pillars.year?.ganZhi,
                        lichunZodiac: response.yearBranchZodiac,
                        language: AppLanguage.current),
                    friendZodiacs: response.yearBranchFriends ?? [],
                    clashZodiac: response.yearBranchClash ?? "",
                    pastYear: pastYear(from: response),
                    onComplete: {
                        // Q7 闸门:降级态「继续」与正常态 CTA 同一放行逻辑,只放行第一次
                        if completeGate.fire(onComplete) {
                            AppLogger.app.info("ZodiacRevealView CTA 点击 → 触发 onComplete")
                            Analytics.onboardingStepCompleted(.done)
                        } else {
                            AppLogger.app.warning("ZodiacRevealView onComplete 已触发过，跳过重复调用")
                        }
                    },
                    // S10:立春降级态补时辰轻提示 → 补时辰 sheet(D7 被迫例外触点)
                    onAddHour: { openAddHourSheet(hash: response.contentHash) }
                )
                .id(response.contentHash)
                .onAppear { Analytics.onboardingStepCompleted(.zodiacReveal) }
            case .chartFailed(let userError):
                ErrorStateView(error: userError, retry: vm.retryCalculation)
            }
        }
        // vm 由 `.task` 在首帧后立刻建好:这一帧只有纸底,不放转圈
    }

    private func turn(to page: Page) {
        withAnimation(.easeInOut(duration: 0.3)) { currentPage = page }
    }

    // MARK: - 第 2 屏:出生表单页

    /// 返回 + 表单。标题与隐私小字交给 `BirthFormView`:标题随内容滚动,隐私小字跟主按钮一起
    /// 固定在底部(Q1 拆分下沉:用户交出生信息那一刻最关心隐私)。
    private func formPage(vm: DeepAnalysisViewModel) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            // 排盘在飞(收起态)没有上一页可退
            if !vm.isCalculating {
                Button {
                    HapticEngine.light()
                    turn(to: .welcome)
                } label: {
                    Image(systemName: "chevron.left")
                        .font(.system(size: 19, weight: .medium))
                        .foregroundStyle(BaziTheme.ink)
                        .padding(.leading, BaziTheme.Spacing.page)
                        .frame(width: 76, height: 44, alignment: .leading)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(L10n.Onboarding.formBack)
            }
            BirthFormView(
                vm: vm,
                onSubmit: { if vm.checkForm() { showSubmitConfirm = true } },
                heading: L10n.Onboarding.formTitle,
                showsAlias: false,
                footnote: L10n.Onboarding.formPrivacyLine
            )
        }
    }

    // MARK: - S10 补时辰(S08 立春降级态例外触点)

    /// 打开补时辰 sheet(目标 = 刚存档的命盘;装配失败显式 alert,不静默不开)。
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
                "op=onboarding.openAddHour failed hash=\(hash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            addHourError = (error as? LocalizedError)?.errorDescription ?? L10n.AddHour.errorRebuild
        }
    }

    /// 补时辰重算成功 → 反馈屏翻转为完整 reveal:新盘四柱全、年柱确定 → 生肖照给,
    /// 「哇时刻」补上(.id(contentHash) 让 reveal 换身份重放盖章动效)。
    /// 存档取回失败显式记日志并保持降级 reveal(新盘已落档,用户完成 onboarding
    /// 后在任何 Tab 都能看到;此处不 crash 不吞错)。
    @MainActor
    private func handleAddHourRecalculated(_ newResponse: BaziResponse) {
        guard let vm else { return }
        do {
            guard let snapshot = try env.chartSnapshotStore.get(contentHash: newResponse.contentHash) else {
                throw AddHourError.targetSnapshotMissing(contentHash: newResponse.contentHash)
            }
            vm.loadArchivedChart(response: newResponse, request: snapshot.archivedDisplayRequest)
            AppLogger.app.info(
                "op=onboarding.addHourRecalculated reveal_flip newHash=\(newResponse.contentHash, privacy: .public)"
            )
        } catch {
            AppLogger.persistence.error(
                "op=onboarding.handleAddHourRecalculated failed hash=\(newResponse.contentHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    // MARK: - ZodiacRevealView 文案 helper(后端真值推导)

    /// 过去那一年(docs/生肖屏节点句设计决策.md):后端四规则各取最强 1 个的**过去**节点。
    /// nil = past_node 缺失(没有合格节点 / 老响应)或 kind 未知(未来后端 × 老客户端)
    /// → 不渲染,不猜。
    private func pastYear(from response: BaziResponse) -> ZodiacRevealView.PastYear? {
        guard let node = response.pastNode else { return nil }
        guard let text = L10n.Onboarding.revealPastYear(kind: node.kind, age: node.age) else {
            AppLogger.app.warning(
                "past_node kind 未知，过去那一年不渲染: \(node.kind, privacy: .public)"
            )
            return nil
        }
        return .init(year: node.year, lead: text.lead, basis: text.basis)
    }

    /// 标题下的年份行。讲换年的话同屏只有这一行:
    /// - K4(农历新年与立春给出不同生肖)优先,整句对照
    /// - 立春前出生:写八字年(公历年减一)和它到哪天为止。直接写公历年会自相矛盾——1986 年
    ///   1 月出生是木牛,写成「Wood Ox · 1986」,而 1986 是虎年
    /// - 其余:只写年份
    ///
    /// 立春前后不确定(老响应 / 年柱歧义)→ nil,不猜。
    static func revealYearLine(
        lnyMismatch: String?,
        bornBeforeLichun: Bool?,
        birthYear: Int?
    ) -> String? {
        if let lnyMismatch { return lnyMismatch }
        guard let bornBeforeLichun, let birthYear else { return nil }
        return bornBeforeLichun
            ? L10n.Onboarding.revealYearBeforeLichun(baziYear: birthYear - 1)
            : L10n.Onboarding.revealYear(birthYear)
    }

    /// T17(2026-11-23 竞品差评对照):1 月 1 日到立春之间出生的说明句(K5),排盘口径说明页用。
    /// %2$@:zh/zh-Hant = 干支 + 生肖「乙丑（牛）」,全角括号(对齐 K4);en = "Wood Ox"(yearSignLabel)。
    static func beforeLichunText(
        bornBeforeLichun: Bool?,
        birthYear: Int?,
        lichunGanZhi: String?,
        lichunZodiac: String?,
        language: AppLanguage
    ) -> String? {
        guard bornBeforeLichun == true, let birthYear,
              let lichunGanZhi, !lichunGanZhi.isEmpty,
              let lichunZodiac, ZodiacHelper.isKnownZodiac(lichunZodiac)
        else { return nil }
        let yearPillar: String
        switch language {
        case .zh, .zhHant:
            let animal = (language == .zhHant
                          ? ZodiacHelper.animalCharHant(forZodiac: lichunZodiac)
                          : ZodiacHelper.animalChar(forZodiac: lichunZodiac))
            yearPillar = "\(lichunGanZhi)（\(animal)）"
        case .en:
            let gan = String(lichunGanZhi.prefix(1))
            guard let label = ZodiacHelper.yearSignLabel(
                yearGanElement: ElementColors.ofGan(gan), zodiac: lichunZodiac)
            else { return nil }
            yearPillar = label
        }
        return L10n.Onboarding.beforeLichun(birthYear, yearPillar: yearPillar)
    }

    /// T6(2026-11-22 竞品差评对照):农历新年 vs 立春生肖不一致对照句(K4)。
    /// 两口径年柱相同 / 老响应无字段 / 任一生肖未知 → nil(不渲染,不猜)。
    /// 拼装纯函数,language 显式传参可单测:
    /// - zh / zh-Hant:%1$@ = 生肖字(「牛」),%2$@ = 干支 + 生肖(「丙寅（虎）」,全角括号)
    /// - en:两者均为元素 + 动物(「Wood Ox」/「Fire Tiger」,复用 T7 yearSignLabel,
    ///   五行自干支天干查 ElementColors.ofGan)
    static func lnyMismatchText(
        lny: LunarNewYearYearDTO?,
        lichunGanZhi: String?,
        lichunZodiac: String?,
        language: AppLanguage
    ) -> String? {
        guard let lny, let lichunGanZhi, !lichunGanZhi.isEmpty,
              let lichunZodiac,
              ZodiacHelper.isKnownZodiac(lny.zodiac),
              ZodiacHelper.isKnownZodiac(lichunZodiac)
        else { return nil }
        switch language {
        case .zh, .zhHant:
            let animal = { (z: String) in
                language == .zhHant
                    ? ZodiacHelper.animalCharHant(forZodiac: z)
                    : ZodiacHelper.animalChar(forZodiac: z)
            }
            return L10n.Onboarding.lnyMismatch(
                animal(lny.zodiac),
                yearPillar: "\(lichunGanZhi)（\(animal(lichunZodiac))）")
        case .en:
            let lnyGan = String(lny.ganZhi.prefix(1))
            let lichunGan = String(lichunGanZhi.prefix(1))
            guard let lnyLabel = ZodiacHelper.yearSignLabel(
                      yearGanElement: ElementColors.ofGan(lnyGan), zodiac: lny.zodiac),
                  let lichunLabel = ZodiacHelper.yearSignLabel(
                      yearGanElement: ElementColors.ofGan(lichunGan), zodiac: lichunZodiac)
            else { return nil }
            return L10n.Onboarding.lnyMismatch(lnyLabel, yearPillar: lichunLabel)
        }
    }
}

// MARK: - onComplete 一次性闸门(Q7 状态边界,可单测)

/// ZodiacRevealView CTA → onComplete 的防重闸门(Q7):SwiftUI 重渲染 / 重复点击
/// 可能令 onComplete 被多次调用,闸门保证只放行第一次。
/// S08 起降级态 CTA「继续」与正常态 CTA 走同一闸门——降级态完成 onboarding
/// 的状态边界与正常态完全一致,不因降级态重复触发(重复触发会让
/// RootTabView 二次 dismiss/落地)。独立类型而非 view 内联 guard:测试 target
/// 无 ViewInspector,@State 内联边界不可断言,提取后语义可单测
/// (对齐 `ZodiacRevealMode` 纯函数范式)。
struct CompleteOnceGate {
    /// 是否已放行过(落闩后后续调用全部拦截)。
    private(set) var hasTriggered = false

    /// 首次调用落闩并执行 action(返回 true);已落闩则静默拦截(返回 false)。
    @discardableResult
    mutating func fire(_ action: () -> Void) -> Bool {
        guard !hasTriggered else { return false }
        hasTriggered = true
        action()
        return true
    }
}

// MARK: - 第 1 屏:Welcome(2026-12-26 改版)

/// 欢迎页:大墨圆向右出血,左侧竖排题字落朱印,文字与按钮压在下半屏。
///
/// 主次只有三档:一句大标题 → 一段说明 → 一个按钮(「免费」写在按钮上),价格边界作
/// 小字收尾。改版前五句小字几乎同一种灰、没有按钮,看不出先读哪句、下一步点哪里。
/// 墨圆与开机转场、排盘等待页是同一枚,圆心留空(2026-12-25 用户拍板)。
private struct WelcomePage: View {
    let onStart: () -> Void

    private var isChinese: Bool { AppLanguage.current.isChinese }

    var body: some View {
        // 常规字号一屏放下;系统字号调得很大、一屏放不下时改成可滚动
        ViewThatFits(in: .vertical) {
            page
            ScrollView { page }
        }
    }

    private var page: some View {
        VStack(alignment: .leading, spacing: 0) {
            artwork
                .frame(minHeight: 260)
            copy
                .padding(.horizontal, BaziTheme.Spacing.page)
        }
    }

    /// 画面区:墨圆按可用高度定大小、右侧出血、顶部伸进状态栏;左上竖排题字 + 朱印。
    private var artwork: some View {
        GeometryReader { geo in
            let ring = min(geo.size.height * 1.18, 520)
            BrushEnsoView(size: ring, breathing: true)
                .offset(x: geo.size.width - ring * 0.692, y: -ring * 0.08)

            VStack(spacing: 0) {
                VText(phrase: BrandMark.inscription.0, size: 16, tracking: 0)
                VText(phrase: BrandMark.inscription.1, size: 16, tracking: 0)
                    .padding(.top, BaziTheme.Spacing.cmd)
                SealStamp(character: BrandMark.sealCharacter, size: 23, rotation: -3, stampDelay: 1.2)
                    .padding(.top, 10)
            }
            // 题字是画面的一部分,不随系统字号放大(同 SealStamp)
            .dynamicTypeSize(.large)
            .padding(.leading, 25)
            // 小屏(SE)画面区矮,题字上提,不压到下方文字
            .padding(.top, geo.size.height < 320 ? BaziTheme.Spacing.sm : 30)
            .fadeIn(delay: 0.5)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(Text("welcome_sutra"))
        }
    }

    private var copy: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                if isChinese {
                    Text(BrandMark.chineseName)
                        .font(BaziFont.display(size: 16))
                        .tracking(5)
                }
                Text("KNOWFATE")
                    .font(BaziFont.latinCaps(size: isChinese ? 10.5 : 11, weight: .semibold))
                    .tracking(isChinese ? 3.6 : 4.4)
            }
            .foregroundStyle(BaziTheme.inkMuted)
            .riseIn(delay: 0.2)

            Text(L10n.Onboarding.welcomeTagline)
                .font(BaziFont.display(size: isChinese ? 46 : 40, weight: .semibold))
                .tracking(isChinese ? 1 : -0.6)
                .foregroundStyle(BaziTheme.ink)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.top, 6)
                .accessibilityAddTraits(.isHeader)
                .riseIn(delay: 0.3)

            Text(L10n.Onboarding.welcomeStance)
                .font(BaziFont.body(size: isChinese ? 16.5 : 16))
                .lineSpacing(isChinese ? 4 : 5)
                .foregroundStyle(BaziTheme.ink.opacity(0.82))
                .fixedSize(horizontal: false, vertical: true)
                .padding(.top, BaziTheme.Spacing.md)
                .riseIn(delay: 0.4)

            PrimaryCTAButton(
                title: L10n.Onboarding.welcomeCTA,
                loadingTitle: L10n.Onboarding.welcomeCTA,
                isLoading: false,
                isLarge: true,
                action: onStart
            )
            .padding(.top, BaziTheme.Spacing.xl)
            .riseIn(delay: 0.5)

            Text(L10n.Onboarding.welcomePricing)
                .font(isChinese ? BaziFont.body(size: 13) : BaziFont.caption(size: 12.5))
                .lineSpacing(isChinese ? 1 : 3)
                .foregroundStyle(BaziTheme.inkMuted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity)
                .padding(.top, BaziTheme.Spacing.cmd)
                .padding(.bottom, BaziTheme.Spacing.sm)
                .riseIn(delay: 0.6)
        }
    }
}

// MARK: - O3: 排盘布算(水墨 loading)

/// 排盘布算中:墨圆缓呼吸 + 竖排「排盘布算中」+ 真实阶段文案。
/// 参考 docs/design-ref/shuimo/onboarding-o3-calculating.html(墨滴涟漪的水墨等价物)。
/// 2026-09-08 可收起:右上「收起」入口,收起回表单页 + 横幅,排盘后台继续。
private struct InkCalculatingView: View {
    let title: String
    let onCollapse: () -> Void

    var body: some View {
        ZStack {
            BaziTheme.paper.ignoresSafeArea()

            VStack(spacing: 0) {
                Spacer()

                // 主体:墨圆 + 右侧竖排题(非对称,呼应开机页构图;英文 VText 自动横排回退)
                HStack(alignment: .center, spacing: 26) {
                    BrushEnsoView(size: 190, breathing: true)
                    VText(phrase: L10n.Onboarding.calculatingTitle, size: 19, tracking: 8)
                        .padding(.leading, 12)
                        .overlay(alignment: .leading) {
                            Rectangle()
                                .fill(BaziTheme.hairline)
                                .frame(width: 0.5)
                        }
                }

                Spacer()

                // 阶段文案(真实后端阶段,横排小字)+ 推演条目
                VStack(spacing: 14) {
                    Text(title)
                        .font(BaziFont.body(size: 12))
                        .tracking(4)
                        .foregroundStyle(BaziTheme.inkMuted)
                    Text(L10n.Onboarding.calculatingSteps)
                        .font(BaziFont.caption(size: 11))
                        .tracking(4)
                        .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
                .padding(.bottom, 90)
            }
        }
        .overlay(alignment: .topTrailing) {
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
    }
}
