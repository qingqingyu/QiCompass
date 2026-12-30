import SwiftUI

/// 深度解析主页(2026-12-26 改版):
/// 四柱(年|月|日|时四列等宽,日柱字大一号)→ 钟表时间换成真太阳时的一行 →
/// 一句话说清日主、旺衰与喜忌(`DayMasterVerdict`)→ 捌章目录(大标题 + 已读进度条)→
/// CTA → 盘面细目入口。
///
/// 读查分离:「读」push ChapterReadingView,「查」push ChartDetailView。
/// 长文排版全部在阅读页解决,主页只做索引与仪式感。
///
/// 时辰未知(S07/S10 产品语义,与设计稿 ④ 的差异已按产品事实修正):
/// 日柱确定 → M0/M1 免费章照给;付费章点击 → PaywallView(其内部对
/// hourUnknownDayDetermined 显示「时」印补时辰拦截态,不卖)。时柱空位 = 虚线圆 +
/// 「补时辰 ›」,点击进补时辰 sheet(D7 触点 1,同 PillarsTable)。
struct DeepAnalysisHomeView: View {
    @Environment(\.accessibilityReduceMotion) private var accessibilityReduceMotion
    @Bindable var vm: DeepAnalysisViewModel
    let response: BaziResponse
    let request: BaziCalculateRequest
    /// 补时辰触点(时柱空位点击),宿主 DeepAnalysisView 装配 AddHourSheet。
    var onAddHour: () -> Void
    /// 阅读页跳转唯一入口(开卷/续读/目录行点击):宿主写 navigation path。
    var onOpenChapter: (ModuleID) -> Void
    /// 付费墙触点(解印 CTA / 锁章行):sheet 挂在宿主根上,阅读页 push 中也可触发。
    var onShowPaywall: () -> Void

    /// S5 术语释义:点四柱看十神、点那句话看旺衰 → BaziTermNoteSheet(共享词表)。
    @State private var termNote: TermNoteRequest?

    /// 通知授权状态(横幅副行条件文案,2026-10-11 方案四):每次回主页刷新——
    /// 等待卡里刚授权完回来,横幅要能换上「成书时通知你」变体。
    @State private var notifyAuthorized = false

    /// 落章朱印本视图生命周期已播登记(方案四防重播):离开深度 tab 再回来,
    /// 已 fresh 落定的章不重播「成」印——仪式只属于「刚落定」的那一次,
    /// 重挂载只看 ›(印章落定后由 onSettled 回调登记;冷启动 hydrate 的行
    /// cached=true,由挂载条件另行排除)。
    @State private var stampedModules: Set<ModuleID> = []

    /// 排队章点击轻提示(2026-10-15):底部水墨小卡 ~2.2s 自收;连点撤旧
    /// 计时重起(仿 ChainDoneToast 防叠队列)。
    @State private var queuedHintShown = false
    @State private var queuedHintTask: Task<Void, Never>?

    private var isChinese: Bool { AppLanguage.current.isChinese }

    /// 已读章数(moduleStates 中 .ok 的数量,含免费与付费)。
    private var readCount: Int {
        ModuleID.allCases.filter { vm.moduleStates[$0]?.isOk == true }.count
    }

    /// L3/F1 翻译提示条形态:自动翻译在飞/无提议 → nil(不渲染);失败 → 重试
    /// 入口;离线 → 联网后自动译提示。
    private var translateHintBarMode: TranslateHintBar.Mode? {
        guard let offer = vm.translationOffer,
              let autoState = vm.autoTranslationState
        else { return nil }
        switch autoState {
        case .inProgress:
            return nil
        case .failed:
            // 出生信息缺料(D4 B1):提示条改「重新排盘」指引,不渲染
            // 重试(重试必再缺料,重试即死循环入口)。
            if vm.translationBirthInfoUnavailable {
                return .birthInfoUnavailable(sourceLanguage: offer.sourceLanguage)
            }
            return .failure(
                sourceLanguage: offer.sourceLanguage,
                failureText: String(localized: "部分章节翻译失败")
            )
        case .offlinePending:
            return .offline(targetLanguage: AppLanguage.currentWire)
        }
    }

    var body: some View {
        ZStack {
            BaziTheme.paper.ignoresSafeArea()
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    pillars
                    sunLine
                    verdict
                    chainBanner
                    // L3/F1(修订 D10.5):打开即自动翻译——翻译中不显示提示条
                    // (进度走章首小注 + 模块 loading),只在失败/离线时出现
                    if let barMode = translateHintBarMode {
                        TranslateHintBar(mode: barMode, onRetry: { vm.acceptTranslation() })
                            .padding(.horizontal, BaziTheme.Spacing.page)
                            .padding(.top, 18)
                    }
                    tocHeader
                    tocRows
                    ctaArea
                }
            }
        }
        // 本页没有导航栏:用宣纸盖住状态栏那一条,滚动时内容不与时间、信号叠字
        .overlay(alignment: .top) {
            BaziTheme.paper
                .ignoresSafeArea(edges: .top)
                .frame(height: 0)
        }
        // 排队章点击轻提示:页内底部浮层(不与顶部的整链完成 toast 抢位)
        .overlay(alignment: .bottom) {
            if queuedHintShown {
                QueuedChapterHintToast(text: L10n.DeepChain.tocQueuedHint)
                    .padding(.bottom, 96)
                    .transition(
                        accessibilityReduceMotion
                            ? .opacity
                            : .opacity.combined(with: .move(edge: .bottom))
                    )
            }
        }
        // S5 术语释义(交互先例 = 今日页 HeroShiShenNoteSheet,2026-09-29 D3)
        .sheet(item: $termNote) { req in
            BaziTermNoteSheet(term: req.term)
                .presentationDetents([.height(250), .large])
                .presentationBackground(BaziTheme.paper)
        }
        .onAppear { refreshNotifyAuthorized() }
    }

    /// 排队章轻提示显隐(~2.2s 自收;连点撤旧计时重起)。
    private func showQueuedHint() {
        queuedHintTask?.cancel()
        withAnimation(.easeOut(duration: 0.3)) {
            queuedHintShown = true
        }
        // VoiceOver:2.2s 瞬态浮层焦点不落上去,主动播报(与 ChainDoneToast 同纪律)
        UIAccessibility.post(
            notification: .announcement,
            argument: L10n.DeepChain.tocQueuedHint
        )
        queuedHintTask = Task { @MainActor in
            try? await Task.sleep(nanoseconds: 2_200_000_000)
            guard !Task.isCancelled else { return }
            withAnimation(.easeOut(duration: 0.3)) {
                queuedHintShown = false
            }
        }
    }

    /// 横幅副行的通知承诺只在已授权时给(未授权不虚诺)。
    private func refreshNotifyAuthorized() {
        Task { @MainActor in
            notifyAuthorized = await ChainCompletionNotifier.shared.isAuthorized()
        }
    }

    // MARK: - 四柱

    /// 干支槽位高:日柱两字各 44,其余各 38,槽底对齐——注音与十神四列同一起点。
    private static let glyphSlot: CGFloat = 88

    /// 四列等宽,高度由内容决定。原版写死 185pt 又垫了一个 300pt 的淡墨圆,四柱被顶进
    /// 状态栏(2026-12-26 真机截图);淡墨圆一并去掉。
    private var pillars: some View {
        HStack(alignment: .top, spacing: 0) {
            pillarColumn(L10n.DeepChart.pillarYear, response.pillars.year)
            pillarColumn(L10n.DeepChart.pillarMonth, response.pillars.month)
            pillarColumn(L10n.DeepChart.pillarDay, response.pillars.day, isDay: true)
            pillarColumn(L10n.DeepChart.pillarHour, response.pillars.hour)
        }
        .padding(.horizontal, 20)
        .padding(.top, BaziTheme.Spacing.cmd)
    }

    /// 单柱:柱标 → 干支(五行着色)→ 英文注音 → 十神(日柱写「日主」,朱红)。整列可点,
    /// 看这个十神的一句人话(S5;词表未收录 → 不可点)。
    /// 柱未知(时辰未知 / 节气歧义)→ 虚线圆占干支之位,点击补时辰(补上时辰,年 / 月柱的
    /// 歧义也一并解开)。
    @ViewBuilder
    private func pillarColumn(_ label: String, _ pillar: PillarDTO?, isDay: Bool = false) -> some View {
        if let pillar {
            let god = isDay ? "日主" : pillar.shishenGan
            let pinyin = isChinese ? nil : BaziTerms.romanized(pillar.ganZhi)
            let column = columnBody(
                label, pinyin: pinyin, foot: BaziTerms.display(god),
                footColor: isDay ? BaziTheme.cinnabar : BaziTheme.ink
            ) {
                VStack(spacing: 0) {
                    glyph(pillar.gan, elementKey: pillar.ganElement, isDay: isDay)
                    glyph(pillar.zhi, elementKey: pillar.zhiElement, isDay: isDay)
                }
            }
            let spoken = Text(verbatim: "\(label) \(pinyin ?? pillar.ganZhi) \(BaziTerms.display(god))")
            if BaziTermNotes.note(for: god) != nil {
                Button {
                    HapticEngine.light()
                    termNote = TermNoteRequest(term: god)
                } label: {
                    column
                }
                .buttonStyle(.plain)
                .accessibilityLabel(spoken)
                .accessibilityHint(String(localized: "查看释义"))
            } else {
                column
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel(spoken)
            }
        } else {
            Button {
                HapticEngine.light()
                onAddHour()
            } label: {
                columnBody(
                    label, pinyin: isChinese ? nil : " ", foot: String(localized: "补时辰 ›"),
                    footColor: BaziTheme.inkMuted
                ) {
                    Circle()
                        .stroke(
                            BaziTheme.hairlineDashed,
                            style: StrokeStyle(lineWidth: 1, dash: [4, 3])
                        )
                        .frame(width: 38, height: 38)
                        .frame(height: 76)
                }
            }
            .buttonStyle(.plain)
            .accessibilityLabel(label == L10n.DeepChart.pillarHour
                ? L10n.Common.hourUnknown : L10n.DeepChart.pillarUndetermined(label))
        }
    }

    private func columnBody(
        _ label: String, pinyin: String?, foot: String, footColor: Color,
        @ViewBuilder glyphs: () -> some View
    ) -> some View {
        VStack(spacing: 0) {
            Text(label)
                .font(BaziFont.label(size: isChinese ? 13 : 12))
                .foregroundStyle(BaziTheme.inkMuted)
            glyphs()
                .frame(height: Self.glyphSlot, alignment: .bottom)
                .padding(.top, 4)
            if let pinyin {
                Text(verbatim: pinyin)
                    .font(BaziFont.display(size: 13, weight: .regular).italic())
                    .foregroundStyle(BaziTheme.inkMuted)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                    .padding(.top, 4)
            }
            Text(verbatim: foot)
                .font(BaziFont.label(size: isChinese ? 14 : 11.5))
                .foregroundStyle(footColor)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 6)
                .padding(.top, isChinese ? 6 : 3)
        }
        .frame(maxWidth: .infinity)
        .contentShape(Rectangle())
    }

    /// 干支单字。宋体自带约 1.44 倍行高,两字叠排用固定行高收紧(框只定位,不裁字)。
    private func glyph(_ character: String, elementKey: String, isDay: Bool) -> some View {
        Text(verbatim: character)
            .font(BaziFont.ganzhi(size: isDay ? 41 : 32))
            .foregroundStyle(ElementColors.from(elementKey)?.textColor ?? BaziTheme.ink)
            .fixedSize()
            .frame(height: isDay ? 44 : 38)
    }

    // MARK: - 真太阳时

    /// 出生地填了有什么用,在这里看得到。朱红圆点代表太阳,印章级小元素。
    @ViewBuilder
    private var sunLine: some View {
        if let line = Self.sunTimeLine(response: response, request: request) {
            HStack(alignment: .firstTextBaseline, spacing: BaziTheme.Spacing.sm) {
                Circle()
                    .fill(BaziTheme.cinnabar)
                    .frame(width: 8, height: 8)
                    .alignmentGuide(.firstTextBaseline) { $0[.bottom] + 1 }
                    .accessibilityHidden(true)
                Text(line)
                    .font(BaziFont.body(size: isChinese ? 14 : 13))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, BaziTheme.Spacing.page)
            .padding(.top, BaziTheme.Spacing.cmd)
        }
    }

    /// 「纽约 14:30，真太阳时是 13:47」/ "2:30 PM in New York is 1:47 PM by the sun";换算后跨了
    /// 日子就写明前一天 / 后一天。时辰未知(后端不给真太阳时)或缺出生地时区 → nil,不猜。
    static func sunTimeLine(
        response: BaziResponse, request: BaziCalculateRequest, locale: Locale = .current
    ) -> String? {
        guard let solar = response.trueSolarTime,
              let zoneID = response.calcRuleSnapshot.birthTimezone,
              let zone = TimeZone(identifier: zoneID),
              let clock = ChartHeaderView.heroDate(fromBirthDatetime: request.birthDatetime)
        else { return nil }
        // 两边都是出生地的日期,格式 yyyy-MM-dd,可直接比大小
        let clockDay = String(request.birthDatetime.prefix(10))
        let solarDay = String(ChartHeaderView.trueSolarTimeText(solar, timezoneID: zoneID).prefix(10))
        return L10n.DeepChart.sunTime(
            place: BirthPlaceName.inSentence(placeName: request.placeName, geonameId: request.geonameId),
            clock: BaziDateFormatter.clockTime(clock, timeZone: ChartHeaderView.utc, locale: locale),
            solar: BaziDateFormatter.clockTime(solar, timeZone: zone, locale: locale),
            solarDayOffset: solarDay == clockDay ? 0 : solarDay < clockDay ? -1 : 1)
    }

    // MARK: - 日主那句话

    private static var verdictSize: CGFloat { AppLanguage.current.isChinese ? 22 : 19 }

    /// 点击看旺衰的一句人话(S5;时辰未知没有旺衰 → 不可点)。
    @ViewBuilder
    private var verdict: some View {
        if let verdict = DayMasterVerdict(response: response) {
            let text = verdictText(verdict)
                .font(BaziFont.display(size: Self.verdictSize))
                .tracking(isChinese ? 0.3 : -0.25)
                .lineSpacing(isChinese ? 3 : 4)
                .foregroundStyle(BaziTheme.ink)
                .multilineTextAlignment(.leading)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
            Group {
                if let strength = dayStrengthTerm, BaziTermNotes.note(for: strength) != nil {
                    Button {
                        HapticEngine.light()
                        termNote = TermNoteRequest(term: strength)
                    } label: {
                        text.contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint(String(localized: "查看释义"))
                } else {
                    text
                }
            }
            .padding(.leading, BaziTheme.Spacing.page)
            .padding(.trailing, BaziTheme.Spacing.lg)
            .padding(.top, 18)
        }
    }

    /// 五行词着色;英文再加粗一档(打包宋体只有一档字重,中文只靠颜色)。
    private func verdictText(_ verdict: DayMasterVerdict) -> Text {
        verdict.segments.reduce(Text(verbatim: "")) { text, segment in
            guard let element = segment.element else { return text + Text(verbatim: segment.text) }
            return text + Text(verbatim: segment.text)
                .font(BaziFont.display(size: Self.verdictSize, weight: .semibold))
                .foregroundStyle(element.textColor)
        }
    }

    /// 旺衰 → 释义词表的键(时辰未知 / 未登记取值 → nil)。
    private var dayStrengthTerm: String? {
        switch response.dayMasterStrength {
        case "strong":          return "身强"
        case "weak":            return "身弱"
        case "balanced":        return "中和"
        case "special_pattern": return "从格"
        default:                return nil
        }
    }

    // MARK: - 命书链进度横幅(2026-09-08 自动起链 + 断点续跑)

    /// 链在跑期间的进度横幅(临时态,dashed hairline 盒,DESIGN.md §Layout;
    /// 禁渐变禁大卡片):主行 = 已成 i/N 章 + 预计耗时(`ChainProgress` 纯派生),
    /// 副行 = 可离开提示(收起心智:不必守着,回来续读)。
    /// 链结束(完成/中断)自动隐藏;收尾一瞬 remaining 归 0 也不再显示
    /// (避免「约需 0 分钟」的傻文案闪现)。章节逐章点亮由目录行状态自行呈现。
    /// 注意 CTA 不挂 isLoading——`PrimaryCTAButton` 的 isLoading 会整体禁点,
    /// 而链跑中恰要允许点「开卷/续读」进章观看生成。
    @ViewBuilder
    private var chainBanner: some View {
        if vm.isChainRunning {
            let progress = ChainProgress.resolve(
                moduleStates: vm.moduleStates,
                hasEntitlement: hasEntitlementForPaid,
                hasM4Input: vm.m4UserInput != nil,
                hasM5Input: vm.m5UserInput != nil
            )
            if progress.remaining > 0 {
                VStack(alignment: .leading, spacing: 2) {
                    Text(L10n.DeepChain.bannerProgress(
                        done: progress.done,
                        total: progress.total,
                        minutes: progress.estimatedMinutes,
                        isOwned: hasEntitlementForPaid
                    ))
                        .font(BaziFont.label(size: isChinese ? 14 : 13))
                        .foregroundStyle(BaziTheme.ink)
                    // 2026-10-11 方案四:已授权通知 → 副行加「成书时通知你」承诺
                    Text(notifyAuthorized ? L10n.DeepChain.bannerLeaveHintNotified : L10n.DeepChain.bannerLeaveHint)
                        .font(BaziFont.body(size: isChinese ? 13 : 12.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.vertical, BaziTheme.Spacing.cmd)
                .padding(.horizontal, 14)
                .overlay(
                    RoundedRectangle(cornerRadius: 5)
                        .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                )
                .padding(.horizontal, BaziTheme.Spacing.page)
                .padding(.top, 18)
            }
        }
    }

    // MARK: - 命书目录(大标题 + 进度条)

    private var tocHeader: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            HStack(alignment: .lastTextBaseline, spacing: BaziTheme.Spacing.cmd) {
                Text(L10n.DeepChart.tocTitle)
                    .font(BaziFont.display(size: isChinese ? 30 : 24, weight: .semibold))
                    .tracking(isChinese ? 2 : -0.4)
                    .foregroundStyle(BaziTheme.ink)
                    // 右侧状态字再长也不挤标题
                    .fixedSize()
                    .accessibilityAddTraits(.isHeader)
                Spacer(minLength: 0)
                Text(tocStatusText)
                    .font(BaziFont.label(size: isChinese ? 14 : 13))
                    .foregroundStyle(tocStatusIsLimit ? BaziTheme.cinnabar : BaziTheme.inkMuted)
                    .multilineTextAlignment(.trailing)
            }
            // 已读进度条(2pt 线,已读比例填焦墨)
            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    Rectangle()
                        .fill(BaziTheme.hairline)
                    Rectangle()
                        .fill(BaziTheme.inkDeep)
                        .frame(width: geo.size.width * CGFloat(readCount) / CGFloat(ModuleID.allCases.count))
                }
            }
            .frame(height: 2)
            .accessibilityElement()
            .accessibilityLabel(L10n.DeepChart.readProgressA11y)
            .accessibilityValue("\(readCount) / \(ModuleID.allCases.count)")
        }
        .padding(.top, 20)
        .overlay(alignment: .top) { hairline }
        .padding(.top, 20)
        .padding(.horizontal, BaziTheme.Spacing.page)
    }

    /// 目录右侧状态:已读 x/8;一章没读就用完当天次数 → 达上限(cinnabar)。
    private var tocStatusText: String {
        if tocStatusIsLimit {
            let f = DateFormatter()
            f.dateFormat = "HH:mm"
            return String(format: String(localized: "今日次数已用尽 · 明日 %@ 重置"), f.string(from: vm.nextDailyReset))
        }
        return String(format: String(localized: "已读 %lld / %lld"), readCount, ModuleID.allCases.count)
    }

    /// 达上限判定:一次未读且次数耗尽(已读过 → 缓存命中不耗次,不吓用户)。
    private var tocStatusIsLimit: Bool {
        readCount == 0 && vm.remainingReads <= 0
    }

    private var tocRows: some View {
        VStack(spacing: 0) {
            ForEach(Array(ModuleID.allCases.enumerated()), id: \.element) { idx, module in
                tocRow(index: idx, module: module)
                hairline
            }
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
    }

    private var hairline: some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(height: 1)
    }

    @ViewBuilder
    private func tocRow(index: Int, module: ModuleID) -> some View {
        let state = vm.moduleStates[module]
        let row = ChapterRowModel.resolve(
            module: module,
            state: state,
            hasEntitlement: hasEntitlementForPaid,
            chainRunning: vm.isChainRunning
        )

        Button {
            HapticEngine.light()
            AppLogger.app.info(
                "deepHome.tocRow.tap module=\(module.rawValue, privacy: .public) row=\(row, privacy: .public)"
            )
            switch row {
            case .lockedPaid:
                // 付费未解锁 → 付费墙(时辰未知时墙内自动转补时辰拦截态,S07)
                onShowPaywall()
            case .read, .generating, .retryable, .needsInput:
                // 已生成/生成中/失败/需输入 → 进阅读页(四态自呈现)
                onOpenChapter(module)
            case .queued:
                // 排队中:不进章(等待页「约半分钟」对排队章是虚假承诺),
                // 页内轻提示告知排队语义,~2.2s 自收
                showQueuedHint()
            case .unreadFree:
                if state == nil {
                    // 一章未开始 → 开卷语义:起链;链未跑的 pending 残留
                    // (断链/达限)只进章——链在跑的 pending 走 .queued 分支
                    vm.generateV1AllModules()
                }
                onOpenChapter(module)
            }
        } label: {
            HStack(spacing: BaziTheme.Spacing.md) {
                // 章号 M0=壹 … M7=捌(2026-09-02 修 off-by-one,对齐设计稿①与 PaywallView 口径)
                NumeralBadge(index: index + 1, locked: row.isBadgeLocked, size: 38)
                VStack(alignment: .leading, spacing: 2) {
                    // 付费标 / 生成中 / 排队中与章名同一行,副题占满整宽
                    HStack(spacing: BaziTheme.Spacing.sm) {
                        Text(module.chapterName)
                            .font(BaziFont.display(size: isChinese ? 20 : 17, weight: .semibold))
                            .tracking(isChinese ? 1 : -0.2)
                            .foregroundStyle(BaziTheme.ink)
                        Spacer(minLength: 0)
                        rowStatus(row)
                    }
                    Text(module.subtitle)
                        .font(BaziFont.body(size: isChinese ? 14 : 13))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true)
                }
                rowTrailing(row, module: module)
            }
            .padding(.vertical, 15)
            .frame(minHeight: 77)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        // VoiceOver(2026-10-15):生成中/排队中的行尾语义靠视觉(呼吸墨点/
        // › 缺席)传达,读屏拿不到——accessibilityValue 报状态,与「据」
        // 折叠按钮同纪律
        .accessibilityValue(
            Text(rowAccessibilityValue(row))
        )
    }

    /// 目录行状态播报文案(空串 = 无附加状态,accessibilityValue 不播)。
    private func rowAccessibilityValue(_ row: ChapterRowModel) -> String {
        switch row {
        case .generating: return L10n.DeepChain.tocGenerating
        case .queued: return L10n.DeepChain.tocQueued
        default: return ""
        }
    }

    /// 章名右侧的状态;已读 / 未读等可进的行没有(右缘 › 已表意)。
    @ViewBuilder
    private func rowStatus(_ row: ChapterRowModel) -> some View {
        switch row {
        case .lockedPaid:
            PaidTag()
        case .generating:
            // 2026-10-11 方案四:呼吸墨点 + 文字,与阅读页布算中同语言(行级状态可见即知后台在跑)
            HStack(spacing: 6) {
                HStack(spacing: 4) {
                    ForEach(Array([0.9, 0.5, 0.25].enumerated()), id: \.offset) { _, opacity in
                        Circle()
                            .fill(BaziTheme.inkMuted)
                            .opacity(opacity)
                            .frame(width: 4, height: 4)
                    }
                }
                .breathe()
                rowStatusText(L10n.DeepChain.tocGenerating)
            }
        case .queued:
            // 排队中(2026-10-15):静态小字,无 ›(不可进)、无动画——呼吸墨点专属「生成中」
            rowStatusText(L10n.DeepChain.tocQueued)
        case .read, .unreadFree, .retryable, .needsInput:
            EmptyView()
        }
    }

    private func rowStatusText(_ text: String) -> some View {
        Text(text)
            .font(BaziFont.body(size: isChinese ? 14 : 13))
            .foregroundStyle(BaziTheme.inkMuted)
    }

    /// 可进的行:右缘 ›。刚落定的章(fresh ok,非缓存回填)先盖一枚小「成」印再回落 ›
    /// (2026-10-11 方案四)。挂载条件**不含** vm.isChainRunning(三查修复):最后一章 ok 写入
    /// 与链 defer 清 isChainRunning 之间无挂起点,两次状态变更被合并渲染,条件带上它会让完成章
    /// (仪式的高潮)永不盖印。重播防护由 stampedModules 登记(onSettled)+ cached 排除承担:
    /// 本视图生命周期内每章只播一次,缓存回填 / 冷启动 hydrate(cached)不播。
    @ViewBuilder
    private func rowTrailing(_ row: ChapterRowModel, module: ModuleID) -> some View {
        switch row {
        case .read:
            if case .ok(_, let cached)? = vm.moduleStates[module], !cached,
               !stampedModules.contains(module) {
                ChapterRowDoneStamp {
                    stampedModules.insert(module)
                }
            } else {
                RowChevron()
            }
        case .unreadFree, .retryable, .needsInput:
            RowChevron()
        case .lockedPaid, .generating, .queued:
            EmptyView()
        }
    }

    // MARK: - 沉底 CTA

    @ViewBuilder
    private var ctaArea: some View {
        VStack(spacing: 6) {
            ctaButton
            NavigationLink {
                ChartDetailView(response: response, request: request, onAddHour: onAddHour)
            } label: {
                HStack(spacing: 7) {
                    Text(L10n.DeepChart.fullChart)
                        .font(BaziFont.label(size: isChinese ? 14 : 13))
                    Image(systemName: "chevron.right")
                        .font(.system(size: 10, weight: .semibold))
                        .accessibilityHidden(true)
                }
                .foregroundStyle(BaziTheme.inkMuted)
                .frame(maxWidth: .infinity, minHeight: 44)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            // 「重新排盘」入口已拔(2026-10-17 用户拍板):生辰一经确定不可改——
            // 改生辰 = 另一张盘,排盘/解读/缓存全作废。改错的真实兜底是「我的」
            // Tab 重置命盘;出生信息缺料/日柱歧义等**错误恢复**出口
            // (ErrorStateView 的 RecalculateChartButton、拦截页「返回表单」)
            // 不是编辑入口,保留不动。勿因「主页少了编辑入口」重新加回。
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
        .padding(.top, 28)
        .padding(.bottom, 20)
    }

    /// 主 CTA(状态派生在 HomeCTAModel,视图只渲染):开卷 / 续读 /
    /// 解印全本 / 次数用尽 ghost / 重读 ghost。
    @ViewBuilder
    private var ctaButton: some View {
        switch HomeCTAModel.resolve(
            moduleStates: vm.moduleStates,
            remainingReads: vm.remainingReads,
            hasEntitlement: hasEntitlementForPaid
        ) {
        case .openFirst(let next):
            // 开卷:起全链 + 进首章
            PrimaryCTAButton(
                title: String(format: String(localized: "开卷 · %@"), next.chapterName),
                loadingTitle: String(localized: "生成中…"),
                isLoading: false,
                isLarge: true,
                action: {
                    vm.generateV1AllModules()
                    onOpenChapter(next)
                }
            )
        case .resume(let next):
            // 续读:单章触发(不重置整链——已 ok 章保持,缓存不闪 pending);
            // 链正在跑该章(.fetching)时只进章观看,不重复发请求
            PrimaryCTAButton(
                title: String(format: String(localized: "续读 · %@"), next.chapterName),
                loadingTitle: String(localized: "生成中…"),
                isLoading: false,
                isLarge: true,
                action: {
                    if vm.moduleStates[next] != .fetching {
                        vm.retryV1Module(next)
                    }
                    onOpenChapter(next)
                }
            )
        case .unlockAll:
            PrimaryCTAButton(
                title: String(localized: "解印全本 · 叁至捌章"),
                loadingTitle: String(localized: "处理中…"),
                isLoading: false,
                isLarge: true,
                action: onShowPaywall
            )
        case .reread:
            ghostButton(L10n.DeepChart.reread(ModuleID.m0.chapterName)) {
                onOpenChapter(.m0)
            }
        case .limitReached:
            // 次数用尽(已读章走缓存不耗次,仍可从目录行点入)
            ghostButton(String(localized: "今日免费次数已用尽 · 已读章节仍可重读"), action: nil)
        }
    }

    /// dashed ghost 形态(锁定/临时态语义,DESIGN.md §Layout)。
    @ViewBuilder
    private func ghostButton(_ title: String, action: (() -> Void)?) -> some View {
        let label = Text(title)
            .font(BaziFont.label(size: isChinese ? 15 : 13.5))
            .foregroundStyle(BaziTheme.inkMuted)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 16)
            .padding(.horizontal, 18)
            .overlay(
                RoundedRectangle(cornerRadius: 5)
                    .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
            )
            .contentShape(Rectangle())
        if let action {
            Button(action: action) { label }
                .buttonStyle(.plain)
        } else {
            label
        }
    }

    /// 本地 entitlement 查询:VM 单源方法(与付费守卫/阅读页翻章同口径),只读。
    private var hasEntitlementForPaid: Bool {
        vm.hasDeepEntitlement(contentHash: response.contentHash)
    }
}

/// 可进的行右缘的 ›。
private struct RowChevron: View {
    var body: some View {
        Image(systemName: "chevron.right")
            .font(.system(size: 15, weight: .medium))
            .foregroundStyle(BaziTheme.inkMuted)
            .accessibilityHidden(true)
    }
}

// MARK: - 落章朱印(方案四,2026-10-11)

/// 目录行「刚成章」仪式:章 fresh ok(非缓存回填)→ 行尾盖一枚小「成」印
/// (stamp 动效,印章级小元素符合朱红纪律),约 1.8s 后回落 ›。缓存回填
/// (cached=true)由调用方排除;`onSettled` 在回落完成时回调,调用方登记后
/// 重挂载(离开再回主页)只看 ›——回看不重播仪式。
private struct ChapterRowDoneStamp: View {
    /// 印章回落完成回调(登记已播;取消离场不回调,重挂载可补播)。
    var onSettled: (() -> Void)?
    @State private var showChevron = false

    var body: some View {
        Group {
            if showChevron {
                RowChevron()
            } else {
                SealStamp(character: "成", size: 17, rotation: -4, stampDelay: 0)
            }
        }
        .task {
            // 印章落定后的回落等待;Task.sleep 的 CancellationError 是
            // 视图离场的正常控制流,吞掉无碍(非业务错误)
            try? await Task.sleep(nanoseconds: 1_800_000_000)
            guard !Task.isCancelled else { return }
            withAnimation(.easeOut(duration: 0.35)) {
                showChevron = true
            }
            onSettled?()
        }
    }
}

// MARK: - 排队章轻提示(2026-10-15)

/// 排队章点击的页内底部轻提示:纯文字水墨小卡(~2.2s 自收,显隐由宿主
/// `showQueuedHint()` 管)。视觉与 ChainDoneToast 同语言但更轻——无朱印、
/// 单行 caption;DESIGN.md 纪律:cardSurface 底 + hairline 描边 + radius 5,
/// 无渐变、朱红不做大色块。
private struct QueuedChapterHintToast: View {
    let text: String

    var body: some View {
        Text(text)
            .font(BaziFont.label(size: 13))
            .foregroundStyle(BaziTheme.inkMuted)
            // 三查修复:EN 长文案 + 单行在 375pt 机型截断——文案已收短,
            // 再挂 0.9 缩放兜底(与合盘日主行同款手段)
            .lineLimit(1)
            .minimumScaleFactor(0.9)
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(
                RoundedRectangle(cornerRadius: 5)
                    .fill(BaziTheme.cardSurface)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 5)
                    .stroke(BaziTheme.hairline, lineWidth: 0.5)
            )
            // 极轻投影与内容分离(与 ChainDoneToast 同款,不做深阴影)
            .shadow(color: BaziTheme.ink.opacity(0.10), radius: 8, y: 2)
    }
}
