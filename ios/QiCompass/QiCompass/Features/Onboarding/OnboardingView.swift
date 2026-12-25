import SwiftUI

/// 首启动 onboarding sheet(2026-08-13 三屏重构,6 屏压成 3 屏)。
///
/// 2026-08-13 grill-me 重构(用户决策,事实源 `生肖设计决策.md`):
/// 1. **Welcome**(吸引屏,不变:印章「玄」+ 壁画佛手 + 经文)
/// 2. **出生表单**(嵌 TabView 第 2 页:用户直接体验输入出生信息)
/// 3. **生肖反馈**(终态屏:生肖 + 人格 + 好朋友/需磨合 + CTA,无 swipe 回退)
///
/// 结构决策(Q2):TabView 只放 [Welcome, 表单] 两页;提交成功(vm.state → .ready)
/// 整体切换成 ZodiacRevealView 终态屏。反馈屏不可回退,CTA 是唯一出路,
/// 编辑走 Profile 重置命盘(与 2026-08-10 生肖决策 Q20 v1 不开放编辑一致)。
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
    /// 反馈屏 CTA 点击回调(RootTabView:dismiss sheet + 落地 .dailyFortune)。
    let onComplete: () -> Void
    /// 提交成功(chart 已存档)回调(RootTabView:hasSeenOnboarding = true)。
    let onChartArchived: () -> Void

    @EnvironmentObject private var env: AppEnvironment

    @State private var currentPage = 0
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
                // T12:授权复选框块加入后内容 ~600pt,medium(≈334-425pt)任何
                // 机型都装不下且为 VStack 不可滚——复选框/CTA 被截断 = 流程死锁。
                // 选 [.large] 而非包 ScrollView:授权复选框与「确认排盘」必须
                // 同屏可见(合规要求先见披露再同意),ScrollView 在 medium 下首屏
                // 看不到 CTA;且与同批 DataConsentSheet/PrivacyInfoSheet 均
                // [.large] 一致。
                .presentationDetents([.large])
                .presentationDragIndicator(.visible)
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
            // 翻页日志:排查"卡在第 N 页 / 用户中途退出"等问题
            let pageNames = ["Welcome", "BirthForm"]
            let name = newPage < pageNames.count ? pageNames[newPage] : "Unknown"
            AppLogger.app.info("OnboardingView 翻页 currentPage=\(newPage, privacy: .public) name=\(name, privacy: .public)")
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
                // 第 1/2 屏:Welcome + 出生表单(两页 TabView)
                TabView(selection: $currentPage) {
                    WelcomePage().tag(0)
                    formPage(vm: vm).tag(1)
                }
                .tabViewStyle(.page(indexDisplayMode: .always))
                .indexViewStyle(.page(backgroundDisplayMode: .interactive))
                .tint(BaziTheme.cinnabar)
            case .calculating(let stage):
                // 排盘等待页可收起(2026-09-08):收起回表单页 + 横幅,排盘后台继续,
                // 成功后状态机自动翻 ZodiacRevealView;CTA 由 BirthFormView 按
                // vm.isCalculating 置灰防双发。sheet 保持模态(Q7 状态边界不动)。
                if isCalcCollapsed {
                    VStack(spacing: 0) {
                        ChartCalculatingBanner(
                            onExpand: {
                                withAnimation(.easeOut(duration: 0.25)) { isCalcCollapsed = false }
                            },
                            onCancel: { vm.cancelCalculation() }
                        )
                        .padding(.horizontal, BaziTheme.Spacing.xxl)
                        .padding(.top, BaziTheme.Spacing.md)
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
                // 非空。单值提出:subLabel(「…· 1986」)与 K5(「你生于 1986…」)同屏
                // 并列,口径必须恒一致,不各自求值(T17)
                let birthWallYear = vm.birthDate.map {
                    vm.placeCalendar.component(.year, from: $0)
                }
                ZodiacRevealView(
                    zodiac: response.yearBranchZodiac ?? "",
                    mainLabel: mainLabel(from: response),
                    subLabel: subLabel(
                        from: response,
                        gender: vm.gender,
                        birthYear: birthWallYear
                    ),
                    friendZodiacs: response.yearBranchFriends ?? [],
                    clashZodiac: response.yearBranchClash ?? "",
                    nodeSentence: nodeSentenceText(from: response),
                    // T6/T17 优先级:K4(农历新年口径差异)优先,否则 K5(立春前)
                    lnyMismatchLine: Self.lnyMismatchText(
                        lny: response.lunarNewYearYear,
                        lichunGanZhi: response.pillars.year?.ganZhi,
                        lichunZodiac: response.yearBranchZodiac,
                        language: AppLanguage.current)
                        ?? Self.beforeLichunText(
                            bornBeforeLichun: response.bornBeforeLichun,
                            birthYear: birthWallYear,
                            lichunGanZhi: response.pillars.year?.ganZhi,
                            lichunZodiac: response.yearBranchZodiac,
                            language: AppLanguage.current),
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
        } else {
            ProgressView()
                .tint(BaziTheme.ink)
        }
    }

    // MARK: - 第 2 屏:出生表单页

    /// 表单页 = 页标题(固定)+ BirthFormView(自带 ScrollView,弹性)+ 隐私微文案(固定)。
    /// 隐私微文案放这里(Q1 拆分下沉):用户交出生信息那一刻最关心隐私。
    /// 视觉对齐 O2 原型(docs/design-ref/shuimo/onboarding-o2-birthform.html):
    /// 居中大字距标题 + 小副标 + 左上竖排「问命」版心 + 底部隐私微文案。
    /// 2026-09-23 review 修复:标题字距/水平内边距按语言分支(拉丁字母 tracking 6
    /// 会让 "Your birth details" 逼近屏宽并撞「问命」vmark,CJK 不受影响);
    /// 底部隐私微文案留足系统翻页圆点空域(圆点压字修复,与 Welcome 页同批)。
    private func formPage(vm: DeepAnalysisViewModel) -> some View {
        let isChinese = AppLanguage.current.isChinese
        return VStack(alignment: .leading, spacing: 0) {
            VStack(spacing: BaziTheme.Spacing.xs) {
                Text(L10n.Onboarding.formTitle)
                    .font(BaziFont.display(size: 24))
                    .tracking(isChinese ? 6 : 1.5)
                    .foregroundStyle(BaziTheme.ink)
                Text(L10n.Onboarding.formSubtitle)
                    .font(BaziFont.caption(size: 11))
                    .tracking(isChinese ? 3 : 1)
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .frame(maxWidth: .infinity)
            .padding(.horizontal, BaziTheme.Spacing.xl)
            .padding(.top, BaziTheme.Spacing.xl)
            .padding(.bottom, BaziTheme.Spacing.md)
            .riseIn(delay: 0.1)

            // 表单主体:复用 DeepAnalysis 的 BirthFormView(自带 ScrollView)
            BirthFormView(vm: vm, onSubmit: { showSubmitConfirm = true })

            // 隐私微文案(Q1):一行为止,不说教
            Text(L10n.Onboarding.formPrivacyLine)
                .font(BaziFont.caption(size: 10))
                .tracking(2)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
                .frame(maxWidth: .infinity)
                .multilineTextAlignment(.center)
                .padding(.horizontal, BaziTheme.Spacing.xl)
                .padding(.top, BaziTheme.Spacing.md)
                .padding(.bottom, 40)
        }
        // 左上竖排「问命」小标(原型 .vmark:竖排 + leading hairline,版心元素;
        // 2026-09-23 繁「問」→ 简「问」,与主品牌「玄机问道」(简)统一,
        // zh-Hant 落地(T5)时再随语言分流)
        .overlay(alignment: .topLeading) {
            VText(phrase: "问命", size: 13, tracking: 5, color: BaziTheme.inkMuted)
                .padding(.leading, BaziTheme.Spacing.sm)
                .overlay(alignment: .leading) {
                    Rectangle()
                        .fill(BaziTheme.hairline)
                        .frame(width: 0.5)
                }
                .padding(.leading, BaziTheme.Spacing.xl)
                .padding(.top, BaziTheme.Spacing.lg)
                .riseIn(delay: 0.05)
                .allowsHitTesting(false)
        }
    }

    // MARK: - ZodiacRevealView 文案 helper(后端真值推导)

    /// 主文字(生肖决策 Q12 iii):`辰 · 龙`(中点分隔)。
    /// 地支汉字从 `response.pillars.year.zhi`(后端 lunar_python 按立春算),
    /// 生肖汉字从 `ZodiacHelper.animalChar(forZodiac:)`(英文 asset name → 中文)。
    /// S05:年柱歧义(S02/D10)→ 年支/生肖均 null,留白「—」不猜;
    /// `animalChar` 对未知值 fatalError,必须先经 `isKnownZodiac` 判空。
    /// S08:「—」只在降级态产生,而降级态(`ZodiacRevealMode.yearAmbiguous`)
    /// 不渲染主标 —— 该占位值实际不可见,仅作参数完备传入。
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

    private func mainLabel(from response: BaziResponse) -> String {
        guard let zhi = response.pillars.year?.zhi,  // 如 "辰"
              let zodiac = response.yearBranchZodiac,
              ZodiacHelper.isKnownZodiac(zodiac) else {
            AppLogger.app.info("OnboardingView.mainLabel year_pillar_ambiguous(年柱歧义 → ZodiacRevealView 降级态，主标不渲染)")
            return "—"
        }
        // L3:干支字按 §3 保持汉字;生肖名走语言分支(zh 简 / zh-Hant 繁 / en 英文名,
        // 单一事实源 ZodiacHelper 三表)。2026-09-28 修复:原实现非 en 一律
        // animalCharHant,止血期 .zhHant 不可达 → 简体用户首屏看到「龍/馬/雞」。
        let animalLabel: String
        switch AppLanguage.current {
        case .en:
            animalLabel = ZodiacHelper.zodiacName(forZhi: zhi) ?? zodiac
        case .zh:
            animalLabel = ZodiacHelper.animalChar(forZodiac: zodiac)
        case .zhHant:
            animalLabel = ZodiacHelper.animalCharHant(forZodiac: zodiac)
        }
        return "\(zhi) · \(animalLabel)"
    }

    /// 次文字(生肖决策 Q13 C+ii;2026-09-23 EN review:坤造/干支对海外用户是黑话)。
    /// 组合逻辑收拢到 `ZodiacHelper.revealSubLabel`(纯函数,language 显式传参可单测):
    /// - zh / zh-Hant:`乾造(男) · 庚辰年(2000)`(命理 + 公历双轨,行为不变)
    /// - en:`Wood Ox · 1985`(五行 + 生肖 + 公历年)
    /// 年柱干支从 `response.pillars.year.ganZhi`(按立春算,立春前的公历年会显示
    /// 上一年的年柱,这是正确行为不是 bug)。
    private func subLabel(from response: BaziResponse, gender: String?, birthYear: Int?) -> String {
        ZodiacHelper.revealSubLabel(
            zodiac: response.yearBranchZodiac ?? "",
            yearGanZhi: response.pillars.year?.ganZhi ?? "—",
            yearGanElement: response.pillars.year?.ganElement,
            gender: gender,
            birthYear: birthYear,
            language: AppLanguage.current
        )
    }

    /// 节点句(2026-10-19 拍板,docs/生肖屏节点句设计决策.md):后端四规则各取
    /// 最强 1 个的**过去**节点——只属于本人的确定性陈述(D5 纯陈述零交互,
    /// 替换 2026-09-23 日主 teaser)。nil = past_node 缺失(空池/规则缺席/
    /// 老响应)或 kind 未知(未来后端 × 老客户端)→ 不渲染,不猜。
    private func nodeSentenceText(from response: BaziResponse) -> String? {
        guard let node = response.pastNode else { return nil }
        guard let text = L10n.Onboarding.revealNodeSentenceText(
            kind: node.kind, year: node.year, age: node.age
        ) else {
            AppLogger.app.warning(
                "past_node kind 未知，节点句不渲染: \(node.kind, privacy: .public)"
            )
            return nil
        }
        return text
    }

    /// T17(2026-11-23 竞品差评对照):1 月 1 日到立春之间出生的说明句(K5)。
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

// MARK: - Page 1: Welcome(水墨孤本 O1,2026-08-26 重写)
//
// 参考 docs/design-ref/shuimo/onboarding-o1-welcome.html:
// 墨圆居中承接开机转场(圆心留空,2026-12-25 去印)→ 宋体标题 → KNOWFATE 字距标 →
// 副标题 → 竖排经文(版心左 hairline)。壁画佛手背景图退役(与新语言冲突)。
// 错峰时序(承接 splash 后从简):enso 0s → 标题 0.2s → 副标 0.35s →
// 定调/计价句 0.55/0.65s(T13;0.55 与经文同拍,分处上下两域不互扰)。
private struct WelcomePage: View {
    var body: some View {
        ZStack {
            BaziTheme.paper.ignoresSafeArea()

            VStack(spacing: 0) {
                // 顶距 92→80(T13 布局收窄,2026-11-24):T13 加两行 caption 后
                // 全页内容 ≈922pt,Pro Max 可用 860pt → 居中溢出 ±31pt(实测墨圆
                // 被顶高 28pt、滑动提示侵入底部安全区)。80 + 下两处 minLength 20
                // 共收 68pt → 853.7pt ≤ 860(余 6.3pt);宽裕布局零视觉变化。
                Spacer().frame(height: 80)

                // 墨圆居中,圆心留空(2026-12-25 用户拍板去掉「观」印,与开机转场同步;
                // 品牌由下方标题承担)。EnsoView 自带 accessibilityHidden,纯装饰。
                EnsoView(size: 172, breathing: true)

                VStack(spacing: 12) {
                    Text("观命")
                        .font(BaziFont.display(size: 27))
                        .tracking(14) // 2026-11-25 四字→两字,字距 8→14(真机构图待 S06 走查)
                        .foregroundStyle(BaziTheme.ink)
                        .riseIn(delay: 0.2)
                    // 仅中文界面:EN 的「观命」词条本身就是 KNOWFATE,再放小标 = 上下重复两遍
                    if AppLanguage.current.isChinese {
                        Text("KNOWFATE")
                            .font(BaziFont.latinCaps(size: 8.5))
                            .tracking(5)
                            .foregroundStyle(BaziTheme.inkMuted)
                            .riseIn(delay: 0.35)
                    }
                    Text(L10n.Onboarding.welcomeTagline)
                        .font(BaziFont.body(size: 12.5))
                        .tracking(3)
                        .foregroundStyle(BaziTheme.inkMuted)
                        .riseIn(delay: 0.45)
                    // T13(2026-11-23):定调 + 免费/付费边界,各一行
                    // (caption 11 + inkMuted;tracking 对齐仓内 isChinese ? N : 0
                    //  语言分支惯例——PairSummaryCard/BirthFormView 等 8+ 处,
                    //  非 tagline:tagline 是 .tracking(3) 固定无分支)
                    Text(L10n.Onboarding.welcomeStance)
                        .font(BaziFont.caption(size: 11))
                        .tracking(AppLanguage.current.isChinese ? 2 : 0)
                        .foregroundStyle(BaziTheme.inkMuted)
                        .riseIn(delay: 0.55)
                    // EN 文案长、必折两行:居中 + 水平内边距(同 SutraView 非中文分支),
                    // 否则左对齐且贴着屏幕边(2026-12-25 真机截图)
                    Text(L10n.Onboarding.welcomePricing)
                        .font(BaziFont.caption(size: 11))
                        .tracking(AppLanguage.current.isChinese ? 2 : 0)
                        .foregroundStyle(BaziTheme.inkMuted)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, BaziTheme.Spacing.xl)
                        .riseIn(delay: 0.65)
                }
                .padding(.top, 30)

                // 留白拆分(2026-09-23 review #9):原单个 Spacer 让标语与经文之间
                // 空出整段屏高、像内容没加载;拆成上下两段均分,经文上提与品牌块成组。
                // minLength 48→20(T13 布局收窄,2026-11-24):饥饿态下限让位,只在
                // 内容逼近可用高时收窄;宽裕布局 Spacer 自然扩张,视觉零变化。
                Spacer(minLength: 20)

                SutraView()

                Spacer(minLength: 20)

                // 左滑提示(经文之下、系统翻页点之上;bottom 44 留足圆点空域,
                // 修复圆点压字,2026-09-23 review #1)
                Text(L10n.Onboarding.welcomeSwipeHint)
                    .font(BaziFont.caption(size: 10))
                    .tracking(3)
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .riseIn(delay: 0.9)
                    .padding(.bottom, 44)
            }
        }
    }
}

// MARK: - Welcome: 经文区(竖排版心)

/// 论语·尧曰「不知命，无以为君子也」。
/// - 中文系统(zh-*):VText 竖排 + 左侧 hairline(古书版心气质)
/// - 非中文系统:横排整句,italic 加文学感
/// 字符串走 `Localizable.xcstrings` 的 `welcome_sutra` key,不硬编码。
private struct SutraView: View {
    @Environment(\.locale) private var locale

    private var isChinese: Bool {
        locale.language.languageCode?.identifier.hasPrefix("zh") == true
    }

    var body: some View {
        if isChinese {
            VText(phrase: String(localized: "welcome_sutra"), size: 17, tracking: 6)
                .padding(.vertical, 18)
                .padding(.leading, 10)
                .overlay(alignment: .leading) {
                    Rectangle()
                        .fill(BaziTheme.hairline)
                        .frame(width: 0.5)
                }
                .riseIn(delay: 0.55)
        } else {
            // 非中文:横排整句,italic 加文学感(水平内边距防长句顶满屏宽,
            // 2026-09-23 走查发现 EN 译文加长后首行贴边)
            Text("welcome_sutra")
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
                .multilineTextAlignment(.center)
                .italic()
                .padding(.horizontal, BaziTheme.Spacing.xl)
                .riseIn(delay: 0.55)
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
                    EnsoView(size: 190, breathing: true)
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
