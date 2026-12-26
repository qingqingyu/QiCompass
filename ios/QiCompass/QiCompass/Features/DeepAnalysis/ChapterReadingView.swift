import SwiftUI

/// 章节沉浸阅读页(盘面小景 ⑤-⑧):长文排版的唯一去处。
///
/// 结构(2026-12-25 用户看对比图拍板,修订 2026-11-28「章名只在顶 bar」):
/// 自定义顶 bar(‹ + 目录)+ 页内章首(第 N 章 · 共八章 / 大字章名 / 右侧淡墨
/// 大写章号 / 朱红短线)+ 正文 + 文末「下一章」行(Tab 栏在阅读页隐藏)+ 全屏
/// 右滑回目录手势(2026-10-13)。章名滚出视口后才出现在顶 bar 中央,同一屏不
/// 重复;没有页内章首的态(布算中 / 失败 / 表单…)顶 bar 一直显示章名。
///
/// 正文排版见 ChapterContentView(字阶单源 `ChapterType`);章末 closing hairline
/// (「批」印 2026-12-19 退役,见 chapterClosing)。
///
/// 四态(同一页原地切换,不 pop):
/// - .ok:正文 + 章末收笔线(JSON 形态但解析失败 → 显式异常态 + 重生成 CTA,不裸奔)
/// - .fetching / .pending:三墨点 breathe + 竖排「布算中」+ 小注(reduce-motion 静态)
/// - .failed:人话错误 + 原地重试 CTA + 「重试不消耗今日次数」
/// - .needsInput:M4/M5 页内两问表单(ChapterReadingInputForm,原地作答)
/// - .locked:防御态(目录不推锁章,但购买回退/状态错乱时诚实呈现解锁 CTA)
struct ChapterReadingView: View {
    @Bindable var vm: DeepAnalysisViewModel
    let module: ModuleID
    let response: BaziResponse
    /// 付费墙触点(下一章锁 / 防御 locked 态 CTA):上抛宿主弹 PaywallView sheet。
    var onShowPaywall: () -> Void
    /// 章间跳转(上一章/下一章):宿主替换 navigation path,单destination不叠栈。
    var onNavigate: (ModuleID) -> Void
    /// 「重新排盘」出口(2026-10-08 外评 #7):深度 tab 内的 RecalculateChartButton
    /// 传宿主动作——清阅读页导航 + vm.reset() 落回排盘表单。用户已在深度 tab,
    /// 按钮默认的 switchTab 在此无可见效果(点了没反应),必须显式换动作。
    var onRecalculateChart: () -> Void

    @Environment(\.dismiss) private var dismiss
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    /// 页内章名是否已滚出视口上缘(顶 bar 章名与分隔线的开关)。
    @State private var titleScrolledAway = false
    private static let scrollSpace = "chapterReading.scroll"

    /// 通知授权状态(等待卡条件文案「成书后将通知你」用):等待卡 onAppear
    /// 与「成书时通知我」按钮回执后刷新(T19)。
    @State private var notifyAuthorized = false
    /// T19(2026-11-23):未决定态 → 显示「成书时通知我」按钮(用户点了才弹
    /// 系统框);已授权 → 现有 waitNotifyOn 行;已拒绝 → 都不显示(不引导
    /// 去设置)。@State 的初值在属性初始化时求值,onAppear 里刷新。
    @State private var notifyUndetermined = false

    /// 本地 entitlement 查询:VM 单源方法(与付费守卫/主页目录行同口径),只读。
    /// 翻章条 🔒 判定用——已购用户的付费章翻章不弹墙,进章布算/原地重试。
    private var hasEntitlementForPaid: Bool {
        vm.hasDeepEntitlement(contentHash: response.contentHash)
    }

    /// 章序原始下标(0-7,仅作数组运算;展示章号用 chapterNumeral,见下)。
    private var chapterIndex: Int {
        ModuleID.allCases.firstIndex(of: module) ?? 0
    }

    /// 展示章号:M0=壹 … M7=捌(设计稿⑤口径;2026-09-02 修 off-by-one,
    /// 原 numeral(chapterIndex) 显示零-柒)。
    private var chapterNumeral: String {
        NumeralBadge.numeral(chapterIndex + 1)
    }

    private var chapterState: ModuleState {
        vm.moduleStates[module] ?? .pending
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            // 换章从头读:点「下一章」只是把 path 里的章换掉,SwiftUI 会接着用同一个
            // 页面——不按章重建,滚动位置就停在上一章末尾,「据」的展开态、章末反馈
            // 的「已提交」也会带到下一章。
            contentArea
                .id(module)
        }
        // 页内章名的滚出标记存在本视图上,不随上面的重建清零
        .onChange(of: module) { titleScrolledAway = false }
        .background(BaziTheme.paper.ignoresSafeArea())
        .toolbar(.hidden, for: .navigationBar)
        // 2026-11-28:二级阅读页不显示 Tab 栏(沉浸阅读;出口 = ‹ / 目录 /
        // 右滑 / 文末下一章)。
        .toolbar(.hidden, for: .tabBar)
        // 右滑回目录(2026-10-13):导航栏隐藏后系统左缘右滑返回失效,全屏
        // 右滑补同等出口,动作与「‹ / 目录」一致(dismiss())。挂
        // simultaneousGesture 不截获正文纵向滚动;起手 25pt 后才开始跟踪,
        // 收手时横向位移 >60pt 且水平主导(|dx|>|dy|)才触发——斜向/纵向
        // 滚动不误触。全页各态(ok/布算中/失败/表单)统一生效;离开丢的是
        // M4/M5 表单**未提交**的在填值(本地 @State,与点「目录」按钮同口径,
        // 已提交值才存 VM);「目录」按钮保留,无障碍路径不受影响。
        .simultaneousGesture(
            DragGesture(minimumDistance: 25)
                .onEnded { value in
                    let dx = value.translation.width
                    guard dx > 60, abs(dx) > abs(value.translation.height) else { return }
                    dismiss()
                }
        )
    }

    // MARK: - 顶 bar(自定义,系统导航栏隐藏)

    private var topBar: some View {
        HStack(spacing: 8) {
            Button {
                dismiss()
            } label: {
                Image(systemName: "chevron.left")
                    .font(.system(size: 14, weight: .medium))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(6)
            }
            Spacer()
            Button {
                dismiss()
            } label: {
                Text("目录")
                    .font(BaziFont.caption(size: 13))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(6)
            }
        }
        .padding(.horizontal, 12)
        .frame(height: 44)
        // 中央章名:页内章首还看得见时不显示(同一屏不重复章名)。绝对居中
        // (overlay),不随左右按钮宽度漂移;两侧各留 64pt 防长章名压到按钮。
        .overlay {
            Text(chapterTitle)
                .font(BaziFont.display(size: 15))
                .tracking(ChapterType.tracking(1))
                .foregroundStyle(BaziTheme.ink)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
                .padding(.horizontal, 64)
                .opacity(showsTitleInBar ? 1 : 0)
                .allowsHitTesting(false)
                .accessibilityHidden(!showsTitleInBar)
                .accessibilityAddTraits(.isHeader)
        }
        // 正文滚到 bar 下面时补一条线,和章名同时出现
        .overlay(alignment: .bottom) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
                .opacity(hasInPageTitle && titleScrolledAway ? 1 : 0)
        }
        .animation(reduceMotion ? nil : .easeOut(duration: 0.2), value: showsTitleInBar)
    }

    /// 页内有没有章首(只有正文态有)。
    private var hasInPageTitle: Bool {
        if case .ok = chapterState { return true }
        return false
    }

    private var showsTitleInBar: Bool {
        !hasInPageTitle || titleScrolledAway
    }

    /// 章名(displayName 去「M{N} · 」前缀;S4 收敛到 ModuleID.chapterName)。
    private var chapterTitle: String {
        module.chapterName
    }

    // MARK: - 正文区(四态)

    @ViewBuilder
    private var contentArea: some View {
        ScrollView {
            VStack(spacing: 0) {
                switch chapterState {
                case .ok(let text, _):
                    chapterBody(text: text)
                case .fetching:
                    calculatingBody
                case .pending:
                    // B1(断链残留死页):pending + 链停 = 无人生成的残留(上游断链/
                    // 达限后),三墨点「布算中」是虚假承诺且无 CTA 无自愈。改渲染
                    // 引导态(状态说明 + 「继续生成」,复用 resumeV1ChainIfNeeded
                    // 既有续跑入口);链在跑(排队章)维持等待观感。
                    switch PendingChapterBody.resolve(
                        state: chapterState, chainRunning: vm.isChainRunning) {
                    case .calculating:
                        calculatingBody
                    case .stalledGuide:
                        stalledPendingBody
                    }
                case .failed(let message):
                    failedBody(message: message)
                case .rejected:
                    // 请求被拒绝(422):重试必再失败,只给说明、无「重试本章」
                    requestRejectedBody
                case .birthInfoUnavailable:
                    birthInfoUnavailableBody
                case .dailyLimitReached(let nextReset):
                    dailyLimitReachedBody(nextReset: nextReset)
                case .locked:
                    lockedBody
                case .needsInput:
                    needsInputBody
                }
                // 文末下一章(2026-11-28,取代底部固定翻章条):各态都在内容末尾
                // 给出口,失败/布算中态也能直接翻章(与旧翻章条同语义)。
                nextChapterRow
            }
        }
        .coordinateSpace(name: Self.scrollSpace)
        // 滚动时每帧都会报新位置,只在跨过上缘的那一下改状态(同今日页距底探针)
        .onPreferenceChange(ChapterTitleBottomKey.self) { bottom in
            let scrolledAway = bottom <= 0
            if scrolledAway != titleScrolledAway { titleScrolledAway = scrolledAway }
        }
        .frame(maxWidth: .infinity)
    }

    /// 页内章首(2026-12-25):第 N 章 · 共八章 → 大字章名 → 朱红短线,右侧
    /// 淡墨大写章号。章号走 `brush`(品牌字层):`display` 在英文界面是西文衬线,
    /// 没有汉字,会落到系统黑体(原 220pt 水印与顶 bar 章号都是这个毛病)。
    private var chapterHeader: some View {
        let isChinese = AppLanguage.current.isChinese
        return VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .bottom, spacing: 0) {
                VStack(alignment: .leading, spacing: isChinese ? 2 : 4) {
                    Text(L10n.DeepChain.chapterPosition(
                        chapterIndex + 1, of: ModuleID.allCases.count))
                        .chapterLabelStyle()
                    Text(chapterTitle)
                        .font(BaziFont.display(size: ChapterType.chapterTitleSize))
                        .tracking(isChinese ? 1 : -0.2)
                        .foregroundStyle(BaziTheme.ink)
                        // 英文长章名(Best vs worst case)在窄屏上略缩,不折成两行
                        .lineLimit(1)
                        .minimumScaleFactor(0.6)
                        .accessibilityAddTraits(.isHeader)
                }
                .layoutPriority(1)
                Spacer(minLength: 8)
                // 宋体自带行高 1.437 倍(60pt 字占 86pt),压回 60 高的框里,免得把
                // 整个章首撑高;字形本身不超框。框固定,字也锁默认字号档
                Text(chapterNumeral)
                    .font(BaziFont.brush(size: 60))
                    .dynamicTypeSize(.large)
                    .foregroundStyle(BaziTheme.ink.opacity(0.16))
                    .fixedSize()
                    .frame(height: 60)
                    .padding(.bottom, -4)
                    .accessibilityHidden(true)
            }
            // 顶 bar 章名的开关:章名底边在滚动坐标系里的 y
            .background {
                GeometryReader { geo in
                    Color.clear.preference(
                        key: ChapterTitleBottomKey.self,
                        value: geo.frame(in: .named(Self.scrollSpace)).maxY
                    )
                }
            }
            Rectangle()
                .fill(BaziTheme.cinnabar)
                .frame(width: 28, height: 2)
                .padding(.top, isChinese ? 16 : 18)
                .accessibilityHidden(true)
        }
    }

    /// 正文态:章首 → 正文 → 章末收笔线。
    /// 正文 = 模块 JSON → ChapterContentView 结构化排版;散文退回按换行拆段;
    /// JSON 形态但解析失败 → 显式异常态。章首到正文:以结论句开头的章 28,其余 36。
    private func chapterBody(text: String) -> some View {
        let content = ChapterContent.parse(text, for: module)
        // 开篇判定走 ChapterContent.openingHeadline(与 ChapterContentView 同一条)
        let opensWithHeadline = content?.openingHeadline != nil
        return VStack(alignment: .leading, spacing: 0) {
            chapterHeader
            // L3/F1:本章仍是待译原文且翻译链在飞 → 章首小注(原文照常展示,
            // 译完整章替换)。视觉:hairline ink@18% 级弱提示,不用朱红。
            if vm.isChapterTranslationPending(module) {
                HStack(spacing: 6) {
                    ProgressView()
                        .scaleEffect(0.7)
                    Text(String(
                        format: String(localized: "正在译为%@…"),
                        AppLanguage.displayName(forWire: AppLanguage.currentWire)
                    ))
                    .font(BaziFont.caption(size: 12))
                    .tracking(ChapterType.tracking(1))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
                .padding(.top, 14)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            // R2(2026-10-02 review):本章翻译失败 → 原文照常展示,章首小注
            // 「翻译失败 · 重试」;点击 = 重试翻译(不扣次数)。视觉与
            // 「正在译为」同款弱提示。
            else if vm.isChapterTranslationFailed(module) {
                Button {
                    vm.acceptTranslation()
                } label: {
                    Text(String(localized: "翻译失败 · 重试"))
                        .font(BaziFont.caption(size: 12))
                        .tracking(ChapterType.tracking(1))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .underline()
                }
                .buttonStyle(.plain)
                .padding(.top, 14)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            // 正文(2026-09-02):模块输出是 JSON(v1 链式契约)→ 结构化排版;
            // 解析失败(非 JSON/非法 JSON,如老缓存散文或 LLM 违约)退回散文并记日志。
            // 2026-10-01 加固:parse 失败且内容呈 JSON 形态(截断半截/契约破坏)→
            // 显式异常态,不再把 JSON 原文当散文排版(裸奔)。
            if let content {
                ChapterContentView(content: content)
                    .padding(.top, opensWithHeadline ? 28 : 36)
                    .padding(.bottom, 18)
                chapterClosing
            } else if ChapterContent.looksLikeJSON(text) {
                // 读缓存层自愈(CachedInterpretationReader.purgeIfPoisoned)已在冷启动
                // 拦截存量中毒行;到达此处 = 新破损绕过了上游校验,error 级留痕。
                // 异常态不挂章末收笔线(线 = 章成落款,与 .failed 态同口径不收笔)。
                let _ = AppLogger.app.error(
                    "chapterReading.contentUnrenderableJSON module=\(module.rawValue, privacy: .public) len=\(text.count) — 显示异常态，不裸奔 JSON"
                )
                corruptedBody
            } else {
                let _ = AppLogger.app.warning(
                    "chapterReading.contentParseMiss module=\(module.rawValue, privacy: .public) — 退回散文排版"
                )
                // 散文回退:拆段与正文样式同结构化 .lead(ChapterParagraphs)
                ChapterParagraphs(text: text)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.top, 36)
                    .padding(.bottom, 18)
                chapterClosing
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.top, 28)
        .padding(.horizontal, 28)
    }

    /// 章末收笔:上缘 closing hairline(2026-10-09 目标稿:章成收笔的视觉句号)。
    /// **右侧朱批「批」印已退役(2026-12-19 用户拍板)**:它挨着「准 / 不准」读起来
    /// 像「批准 / 不批准」的结果章,而不管点哪个它都在——删印,只留这条线。
    /// 2026-11-15:线下挂「准 / 不准」反馈(拍板 B6×B9)——只在本章正常成文
    /// (chapterClosing 仅 .ok 态被引用)且未反馈过(ChapterFeedbackStore,反馈
    /// 一次性)时出现;反馈走完三拍后整组退场,章末只剩这条 hairline。
    /// 对齐须显式 `.leading`:原先撑满宽度的是落款行 HStack 里的 Spacer,
    /// 删印后 VStack 只剩 hairline + hug 宽度的反馈控件,默认 .center 会把
    /// 控件摆到章末正中。
    private var chapterClosing: some View {
        VStack(alignment: .leading, spacing: 0) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
            if !ChapterFeedbackStore.hasFeedback(
                contentHash: response.contentHash, module: module)
            {
                ChapterFeedbackControl(
                    sections: module.feedbackSectionKeys,
                    onSubmit: { verdict, section in
                        vm.submitChapterFeedback(
                            module: module,
                            verdict: verdict,
                            section: section)
                    })
                .padding(.top, 22)
            }
        }
        .padding(.top, 28)
        // 2026-10-08 external review: last section of the main text was hard-cut against the chapter navigation bar; add 8pt of breathing room at the end of the chapter
        .padding(.bottom, 32)
    }

    /// 内容异常态(parse 失败且内容呈 JSON 形态,2026-10-01):人话说明 + 原地重生成。
    /// CTA 与 .failed 态同一重试路径(`vm.retryV1Module`,生成失败退款不耗次数;
    /// 点击后 moduleStates 翻 .fetching,整页自动切换布算中态)。
    /// R2(2026-10-02 review):本章还有跨语言原文行时,重试语义是**重译**
    /// (转发 acceptTranslation,不扣次数)——原文行被消费前走重生成,
    /// STALE/翻译重试会把本章按旧原文再处理,白烧次数。
    private var corruptedBody: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(String(localized: "本章内容生成时出现异常，重新生成即可恢复"))
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
                .lineSpacing(5)
            PrimaryCTAButton(
                title: String(localized: "重新生成本章"),
                loadingTitle: String(localized: "生成中…"),
                isLoading: false,
                action: retryCurrentChapter
            )
        }
        .padding(.top, 28)
        .padding(.bottom, 18)
    }

    /// 生成中:三墨点 breathe + 竖排「布算中」 + 等待卡(方案一,2026-10-11)。
    /// 等待卡把三件事说显性:①后台正在生成(全本进度行,仅链在跑时显示——
    /// 单章重试时其余章不在生成,报全本 ETA 是虚诺);②可以先走(可离开说明
    /// + 「先去逛逛」CTA 回目录,横幅继续报进度);③成书会通知(仅已授权时
    /// 显示——未授权不虚诺)。权限申请 T19 改走「成书时通知我」按钮:等待卡
    /// onAppear 只读状态,用户点了才弹系统框(先解释再申请)。
    private var calculatingBody: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 90)
            HStack(spacing: 14) {
                ForEach(Array([1.0, 0.55, 0.22].enumerated()), id: \.offset) { _, opacity in
                    Circle()
                        .fill(BaziTheme.inkDeep)
                        .opacity(opacity)
                        .frame(width: 9, height: 9)
                }
            }
            .breathe()
            Text(L10n.DeepChain.readingTitle)
                .font(BaziFont.display(size: 15))
                .tracking(8)
                .foregroundStyle(BaziTheme.ink)
                .padding(.top, 22)
            VStack(spacing: 8) {
                waitCaption(L10n.DeepChain.readingGenerating)
                if vm.isChainRunning, chainProgress.remaining > 0 {
                    waitCaption(L10n.DeepChain.waitChainStatus(
                        done: chainProgress.done,
                        total: chainProgress.total,
                        minutes: chainProgress.estimatedMinutes
                    ))
                }
                waitCaption(L10n.DeepChain.waitLeaveHint)
                if notifyAuthorized {
                    waitCaption(L10n.DeepChain.waitNotifyOn)
                }
            }
            .padding(.top, 14)
            // T19:未决定 + 链在跑 → 「成书时通知我」(样式与「先去逛逛」
            // 同款 dashed ghost,临时态语言);点击 → 申请权限 → 刷新状态:
            // 已授权 → 按钮隐藏、显示 waitNotifyOn;已拒绝 → 按钮隐藏不再出现
            if notifyUndetermined && vm.isChainRunning {
                Button {
                    Task { @MainActor in
                        await ChainCompletionNotifier.shared.requestAuthorizationOnce()
                        await refreshNotifyState()
                    }
                } label: {
                    Text(L10n.DeepChain.waitNotifyAsk)
                        .font(BaziFont.caption(size: 11))
                        .tracking(2)
                        .foregroundStyle(BaziTheme.inkMuted)
                        .padding(.horizontal, 26)
                        .padding(.vertical, 10)
                        .overlay(
                            RoundedRectangle(cornerRadius: 5)
                                .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                        )
                }
                .buttonStyle(.plain)
                .padding(.top, 24)
            }
            // 「先去逛逛」:dashed ghost(临时态语言,DESIGN.md §Layout);
            // 「留在本页等待」是默认行为,不做无动作的对称按钮
            Button {
                dismiss()
            } label: {
                Text(L10n.DeepChain.waitBrowse)
                    .font(BaziFont.caption(size: 11))
                    .tracking(2)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(.horizontal, 26)
                    .padding(.vertical, 10)
                    .overlay(
                        RoundedRectangle(cornerRadius: 5)
                            .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                    )
            }
            .buttonStyle(.plain)
            .padding(.top, 24)
            Spacer(minLength: 90)
        }
        .frame(maxWidth: .infinity)
        .onAppear { refreshNotifyStateIfChainRunning() }
        // P3(2026-11-24 外评):页面已打开、链稍后才启动 → onAppear 时
        // isChainRunning=false 没刷新状态,按钮永不出现。监听链状态翻转补刷。
        .onChange(of: vm.isChainRunning) { _, running in
            if running {
                Task { @MainActor in
                    await refreshNotifyState()
                }
            }
        }
    }

    /// T19(2026-11-23)改:等待卡出现时**只读状态不申请**——系统框盖住
    /// 卡片,用户还没读到「生成在后台继续」。申请移到「成书时通知我」
    /// 按钮点击。链没在跑不读(单章重试半分钟即成,与通知无关)。
    private func refreshNotifyStateIfChainRunning() {
        guard vm.isChainRunning else { return }
        Task { @MainActor in
            await refreshNotifyState()
        }
    }

    /// 读完整授权状态并刷新两态:notifyAuthorized(已授权行)/
    /// notifyUndetermined(未决定按钮)。三态矩阵由 ChainNotifyUI.resolve
    /// 单点收口(ChainCompletionNotifierTests.test_notifyButtonVisibilityMatrix
    /// 直接断言该生产函数):已拒绝 → 双 false(都不显示)。
    private func refreshNotifyState() async {
        let status = await ChainCompletionNotifier.shared.authorizationStatus()
        let ui = ChainNotifyUI.resolve(status: status)
        notifyAuthorized = ui.showsAuthorizedRow
        notifyUndetermined = ui.showsAskButton
    }

    /// 等待卡说明行统一样式(4 行同款,单点收口防漂移)。
    private func waitCaption(_ text: String) -> some View {
        Text(text)
            .font(BaziFont.caption(size: 10.5))
            .tracking(ChapterType.tracking(1))
            .foregroundStyle(BaziTheme.inkMutedSecondary)
    }

    /// 全本链进度(等待卡进度行;口径与主页 chainBanner 一致)。
    private var chainProgress: (done: Int, total: Int, remaining: Int, estimatedMinutes: Int) {
        ChainProgress.resolve(
            moduleStates: vm.moduleStates,
            hasEntitlement: hasEntitlementForPaid,
            hasM4Input: vm.m4UserInput != nil,
            hasM5Input: vm.m5UserInput != nil
        )
    }

    /// 断链残留引导态(B1,2026-11-06):链已停而本章 pending——生成中断在
    /// 上游,本章从未被生成也无人会再来生成。一句状态说明 + 「继续生成」
    /// CTA(动作 = vm.resumeV1ChainIfNeeded 既有续跑入口,守卫链在 VM 侧
    /// 幂等;不新写生成逻辑)。视觉与 .failed 态同构(说明 + CTA)。
    private var stalledPendingBody: some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            Text(L10n.DeepChain.stalledPendingNote)
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
                .lineSpacing(5)
            PrimaryCTAButton(
                title: L10n.DeepChain.stalledPendingResume,
                loadingTitle: L10n.DeepChain.stalledPendingResuming,
                isLoading: false,
                action: { vm.resumeV1ChainIfNeeded() }
            )
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 请求被拒绝(422,2026-12-05 拍板):同一请求重试必再失败——只显示说明,
    /// 不渲染「重试本章」;技术细节在后端 message,已进日志。无出口动作(同
    /// 请求重试必再拒);版式同 birthInfoUnavailableBody(终态说明,非失败卡)。
    private var requestRejectedBody: some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            Text(L10n.Errors.rejectedTitle)
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.destructive)
                .lineSpacing(5)
            Text(L10n.Errors.rejectedSubtitle)
                .font(BaziFont.caption(size: 10.5))
                .tracking(ChapterType.tracking(1))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 失败:人话错误 + 原地重试(失败 refund,重试不耗次数)。
    private func failedBody(message: String) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            Text(message)
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.destructive)
                .lineSpacing(5)
            PrimaryCTAButton(
                title: String(localized: "重试本章"),
                loadingTitle: String(localized: "重试中…"),
                isLoading: false,
                action: retryCurrentChapter
            )
            Text("重试不消耗今日次数")
                .font(BaziFont.caption(size: 10.5))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 出生信息缺料(D4 B1):存档快照重建不出出生信息,章节生成/翻译必失败——
    /// 说明 + 「重新排盘」出口(无「重试本章」,点了必然再失败)。
    /// 出口动作 = onRecalculateChart(清导航 + reset 回表单,外评 #7:
    /// 用户已在深度 tab,switchTab 无可见效果);重排后新 chart 快照带原料,
    /// 链自动恢复。
    private var birthInfoUnavailableBody: some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            Text(L10n.Errors.birthInfoTitle)
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.destructive)
                .lineSpacing(5)
            Text(L10n.Errors.birthInfoSubtitle)
                .font(BaziFont.caption(size: 10.5))
                .tracking(ChapterType.tracking(1))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            RecalculateChartButton(action: onRecalculateChart)
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 服务端免费配额达限(2026-10-08 外评 #6):章题 + 达限文案(b3c76d8 双池
    /// 口径中立版)+ UTC 零点倒计时。**禁重试**——重试本章/回前台自动续跑
    /// 只会反复 429(服务端池与本地 10 次/日池不同源,共享 IP/多设备会先耗尽
    /// 服务端池);nextReset 取下一个 UTC 零点(后端 bucket 按 UTC 日)。
    private func dailyLimitReachedBody(nextReset: Date) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            Text(L10n.Errors.limitTitle)
                .font(BaziFont.caption(size: 13))
                .foregroundStyle(BaziTheme.destructive)
                .lineSpacing(5)
            Text(L10n.Errors.limitSubtitle)
                .font(BaziFont.caption(size: 10.5))
                .tracking(ChapterType.tracking(1))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            CountdownResetLabel(nextReset: nextReset)
                .padding(.top, 2)
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 章节级「重试」分流(R2,2026-10-02 review):本章有未消费的跨语言
    /// 原文行(STALE 降级重生成失败保留原行的场景)→ 重译(免次数);
    /// 否则才是正常重新生成。
    private func retryCurrentChapter() {
        if vm.hasCrossLanguageOriginal(for: module) {
            vm.acceptTranslation()
        } else {
            vm.retryV1Module(module)
        }
    }

    /// 防御 locked 态(目录不推锁章;购买回退/状态错乱时诚实呈现)。
    private var lockedBody: some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            HStack(spacing: 8) {
                Image(systemName: "lock.fill")
                    .font(.caption)
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                Text("付费内容，解锁后可生成")
                    .font(BaziFont.caption(size: 12))
                    .tracking(ChapterType.tracking(1))
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 12)
            .overlay(
                RoundedRectangle(cornerRadius: 4)
                    .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
            )
            PrimaryCTAButton(
                title: String(localized: "解锁深度命书"),
                loadingTitle: String(localized: "处理中…"),
                isLoading: false,
                action: onShowPaywall
            )
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    // MARK: - M4/M5 needsInput(页内两问表单,定稿 ⑧)

    /// 章题 + 副题 + 亮纸框两问表单:原地作答,提交走 VM.submitM4/M5Input
    /// (内部自动重试,状态流翻到 fetching→ok,不离开阅读页)。
    @ViewBuilder
    private var needsInputBody: some View {
        VStack(alignment: .leading, spacing: 14) {
            // 章名在顶 bar(2026-11-28),此处不再重复 30pt 章题
            Color.clear.frame(height: 28)
            Text(module.subtitle)
                .font(BaziFont.caption(size: 13))
                .tracking(ChapterType.tracking(1))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            if module.needsUserInput {
                ChapterReadingInputForm(
                    module: module,
                    initialM4: vm.m4UserInput,
                    initialM5: vm.m5UserInput,
                    onSubmitM4: { age, concern in
                        vm.submitM4Input(age: age, concern: concern)
                    },
                    onSubmitM5: { assets, preference in
                        vm.submitM5Input(assets: assets, preference: preference)
                    }
                )
            } else {
                // 目录/CTA 不推 needsInput 态的章;到这说明状态机错乱,显式记录
                let _ = AppLogger.app.error("chapterReading.needsInputBody unexpected module=\(module.rawValue, privacy: .public)")
            }
            Spacer()
        }
        .padding(.horizontal, 28)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    // MARK: - 文末下一章(2026-11-28,取代底部固定翻章条)

    /// 文末出口行:上 hairline +「下一章 / 贰 · 天赋本事」+ ›。
    /// - 下一章未购付费章 → 锁 icon,点击弹付费墙(🔒 判定走 ChapterRowModel
    ///   单一事实源,与主页目录行同语义:已购用户的付费章不锁)
    /// - 末章(捌)→「回到目录」(dismiss)
    /// 上一章入口随固定翻章条退役:回看走「目录」/ 右滑(用户选定稿只保留下一章)。
    private var nextChapterRow: some View {
        let next = chapterIndex < ModuleID.allCases.count - 1
            ? ModuleID.allCases[chapterIndex + 1] : nil
        let nextLocked = next.map { target in
            ChapterRowModel.resolve(
                module: target,
                state: vm.moduleStates[target],
                hasEntitlement: hasEntitlementForPaid
            ) == .lockedPaid
        } ?? false
        return Button {
            if let next {
                if nextLocked { onShowPaywall() } else { onNavigate(next) }
            } else {
                dismiss()
            }
        } label: {
            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(next == nil ? String(localized: "读完了") : String(localized: "下一章"))
                        .chapterLabelStyle()
                    (next.map { pagerTitle($0) } ?? Text(String(localized: "回到目录"))
                        .font(BaziFont.display(size: 18)))
                        .tracking(ChapterType.tracking(0.5))
                        // 英文章名是固定字号,章号(打包宋体)会随系统字号放大 → 锁默认档;
                        // 中文两者同族,一起放大
                        .dynamicTypeSize(AppLanguage.current.isChinese
                            ? ...DynamicTypeSize.accessibility5 : ...DynamicTypeSize.large)
                        .foregroundStyle(nextLocked ? BaziTheme.inkMuted : BaziTheme.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                }
                Spacer(minLength: 8)
                // 2026-09-25 暗色走查 #11:锁用单色 SF Symbol(不用彩色 emoji)
                Image(systemName: nextLocked ? "lock.fill" : "chevron.right")
                    .font(.system(size: nextLocked ? 12 : 14, weight: .medium))
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .padding(.vertical, 22)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .overlay(alignment: .top) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
        }
        .padding(.horizontal, 28)
        .padding(.top, 12)
        .padding(.bottom, 28)
    }

    /// 下一章标题:「贰 · 天赋本事」(M0=壹 … M7=捌,与章号同口径 +1)。章号单独
    /// 走 `brush`,理由同 chapterHeader(整串走 display 时英文界面章号是黑体)。
    private func pagerTitle(_ module: ModuleID) -> Text {
        let idx = ModuleID.allCases.firstIndex(of: module) ?? 0
        return Text(verbatim: NumeralBadge.numeral(idx + 1))
            .font(BaziFont.brush(size: 18))
        + Text(verbatim: " · \(module.chapterName)")
            .font(BaziFont.display(size: 18))
    }
}

// MARK: - 章名滚动探针

/// 页内章名底边在滚动坐标系里的 y;没有页内章首的态报「无穷远」(= 没滚出去)。
private struct ChapterTitleBottomKey: PreferenceKey {
    static var defaultValue: CGFloat = .greatestFiniteMagnitude

    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = min(value, nextValue())
    }
}
