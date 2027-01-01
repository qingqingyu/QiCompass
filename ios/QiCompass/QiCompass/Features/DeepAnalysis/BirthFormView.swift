import SwiftUI

/// 出生信息表单。引导流程第 2 页、深度解析无存档兜底、「修改出生信息」三处共用。
///
/// 顺序(2026-12-26 改版):(别名)→ 日期 → 时刻 → 出生地 → 真太阳时说明 → 性别。出生地紧跟
/// 时刻:它是用来换算时刻的,一句说明就能把两栏讲清楚。主按钮固定在底部,任何机型都不会被
/// 截断;改版前按钮随内容滚动,首屏只露出上半截。
///
/// - 每栏一行(`InkFieldRow`):标签在上、值在下、底部 hairline,整行可点
/// - 日期 / 时刻未选都显占位、`validateForm` 拦截。弹层开即见表盘(2026-12-28 起时刻弹层
///   与日期弹层一致,不再先留白);未选时表盘的位置只是位置,不是值——不拨动点「确定」
///   = 确认所见,下滑关闭仍未选。日期弹层表盘上方实时读出三柱与生肖(`BirthPillarPreview`)
/// - **轮盘「确定」= 确认表盘当前显示的值**(2026-12-19):此前只有拨动才写回,表盘恰好停在
///   用户要的值上时点确定等于没选。不开轮盘 / 下滑关闭(没点确定)仍是未选
/// - 时刻弹层三种填法:精确时间 / 只知道时辰(取中点小时)/ 不知道(时辰未知降级路径,半夜
///   三态问在表单展开)。「不知道」另在时刻行右侧直接可点,不必先打开弹层才发现有这条路
/// - 性别双 chip 未选时都是空底,没有默认值
///
/// M4/M5 专属定制不在本视图做(独立任务)。
struct BirthFormView: View {
    @Bindable var vm: DeepAnalysisViewModel
    let onSubmit: () -> Void
    /// 页标题,随内容滚动(nil = 宿主自己有页头)。
    var heading: String?
    /// 是否显示命盘别名输入。引导流程与「修改出生信息」不显示:前者默认叫「我自己」,后者改名
    /// 有独立入口。
    var showsAlias = true
    /// CTA 文案(nil = 排盘表单默认「开始排盘」)。
    var ctaTitle: String?
    /// 主按钮下的一行小字(引导流程的隐私说明)。
    var footnote: String?
    /// 固定底栏的底色,须与宿主背景一致(内容会从它下面滚过)。
    var surface: Color = BaziTheme.paper
    /// 排盘中置灰的覆盖值(nil = 跟随 `vm.isCalculating`;复用表单但不走 `vm.calculate()` 的
    /// 调用方——如修改出生信息——传自己的在飞标记)。
    var isLoading: Bool?
    /// 「不知道出生时间」不可选时显示的说明(TASK-33.1:这张盘有已购内容,改成时辰未知购买
    /// 就悬空了);非 nil → 时刻弹层里该模式 chip 置灰 + 下方显示这行字,时刻行右侧也不给
    /// 「不知道」。nil = 行为不变。
    var hourUnknownDisabledReason: String?
    /// 称呼那一行的定制(TASK-49.3「看别人的盘」:标签「怎么称呼」、提示字、快捷小胶囊、
    /// 20 字边输边截);nil = 排盘表单默认的「命主名」行,行为不变。
    var aliasField: BirthFormAliasField?

    /// 键盘聚焦域(仅别名是真键盘输入框;聚焦下划线转朱红)。
    private enum Field: Hashable {
        case alias
    }

    /// 时刻 sheet 模式(2026-09-23 三入口合并)。
    private enum TimeMode {
        case exact
        case shichen
        case unknown
    }

    @FocusState private var focusedField: Field?
    @State private var showDatePicker = false
    @State private var showTimePicker = false
    @State private var timeMode: TimeMode = .exact

    /// 表单是否在飞(排盘中 / 宿主自定义的在飞标记)。
    private var busy: Bool { isLoading ?? vm.isCalculating }

    private var isChinese: Bool { AppLanguage.current.isChinese }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let heading {
                    Text(heading)
                        .font(BaziFont.display(size: isChinese ? 32 : 28, weight: .semibold))
                        .tracking(isChinese ? 0 : -0.5)
                        .foregroundStyle(BaziTheme.ink)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.bottom, 18)
                        .accessibilityAddTraits(.isHeader)
                        .riseIn(delay: 0.05)
                }

                VStack(spacing: BaziTheme.Spacing.xs) {
                    if showsAlias {
                        aliasRow
                            .riseIn(delay: 0.10)
                    }
                    dateRow
                        .riseIn(delay: 0.14)
                    timeRow
                        .riseIn(delay: 0.20)
                    if !vm.hourKnown {
                        lateNightSection
                            .padding(.vertical, BaziTheme.Spacing.cmd)
                            .transition(.opacity)
                    }
                    CityPickerField(selection: $vm.selectedPlace, style: .underlined)
                        .riseIn(delay: 0.26)
                }

                placeNote
                    .padding(.top, 18)
                    .riseIn(delay: 0.34)
                genderSection
                    .padding(.top, BaziTheme.Spacing.xl)
                    .riseIn(delay: 0.42)
            }
            // 切到 / 切出「不知道」:半夜问与说明纯淡入(DESIGN.md 动效约束,无弹簧无位移)
            .animation(.easeOut(duration: 0.25), value: vm.hourKnown)
            // 排盘中冻结编辑(2026-09-08 收起态数据一致性):收起回表单时排盘仍按
            // 提交快照在飞,若放行编辑,落定后自动流转的盘(.ready/生肖 reveal)与
            // 表单当前输入不一致,且 onboarding 无重排入口。冻结后「改输入」的唯一
            // 路径是横幅「×」取消——与「取消保留输入、改完再发」流程自洽。未收起
            // 时表单不显示,该值恒 false 无行为变化。
            // 挂点在内层 VStack 而非 ScrollView:disabled 禁的是表单控件的 interaction,
            // 滚动手势必须保留——收起态顶部多一条横幅,小屏表单超屏依赖滚动可达底部。
            .disabled(busy)
            .padding(.horizontal, BaziTheme.Spacing.page)
            .padding(.top, heading == nil ? BaziTheme.Spacing.md : 2)
            .padding(.bottom, BaziTheme.Spacing.lg)
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            submitBar
        }
        // 称呼输入限 20 字且不超后端 40 个码位(TASK-49.3,合盘对方表单同款):超出的
        // 输入直接打不进去,用户在源头就知道;只截上限不去空格,提交时再规范化。
        // 只在定制了称呼行的表单生效(引导流程的命主名不设上限)
        .onChange(of: vm.alias) { _, newValue in
            guard aliasField != nil else { return }
            let clamped = ViewOtherChartViewModel.clampedWhileTyping(newValue)
            if clamped != newValue {
                vm.alias = clamped
            }
        }
    }

    /// 固定底栏:校验错误 → 主按钮 → 一行小字。错误贴着按钮显示:点下按钮时眼睛就在这里。
    private var submitBar: some View {
        VStack(spacing: 0) {
            formErrorBlock
            PrimaryCTAButton(
                title: ctaTitle ?? L10n.BirthForm.ctaStart,
                loadingTitle: L10n.BirthForm.ctaLoading,
                // 排盘中置灰防双发(2026-09-08 收起态:排盘后台继续,CTA 不可再点;
                // 未收起时表单不显示,该值恒 false 无行为变化)
                isLoading: busy,
                isLarge: true,
                action: onSubmit
            )
            if let footnote {
                Text(footnote)
                    .font(BaziFont.body(size: isChinese ? 13 : 12.5))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 11)
            }
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
        .padding(.top, BaziTheme.Spacing.cmd)
        .padding(.bottom, BaziTheme.Spacing.md)
        .background(surface)
        .riseIn(delay: 0.5)
    }

    // MARK: - 命盘别名

    private var aliasRow: some View {
        VStack(alignment: .leading, spacing: 0) {
            InkFieldRow(
                label: aliasField?.label ?? L10n.BirthForm.aliasLabel,
                isFocused: focusedField == .alias
            ) {
                TextField(
                    aliasField?.label ?? L10n.BirthForm.aliasLabel,
                    text: $vm.alias,
                    prompt: Text(aliasField?.placeholder ?? L10n.BirthForm.aliasPlaceholder)
                        .foregroundStyle(BaziTheme.ink.opacity(0.64))
                )
                .inkFieldValue()
                .focused($focusedField, equals: .alias)
                .submitLabel(.next)
            }
            // 「妈妈」「爸爸」小胶囊(TASK-49.3):点了只是把字填进去,不是选项——
            // 按内容宽、不撑满(`InkOptionChip` 会撑满,不能直接用)
            if let picks = aliasField?.quickPicks, !picks.isEmpty {
                HStack(spacing: 10) {
                    ForEach(picks, id: \.self) { pick in
                        AliasQuickPickChip(title: pick, isSelected: vm.alias == pick) {
                            vm.alias = pick
                        }
                    }
                }
                .padding(.top, BaziTheme.Spacing.sm)
            }
        }
    }

    // MARK: - 出生日期与时刻(S03 拆双 picker + 2026-09-23 三入口合并)

    /// 二值半夜问题(D3):「你是否在半夜(约 11 点之后)出生?」三态 是/否/不确定。
    /// 默认未选,**必须选一个才可提交**(不把「不确定」设默认——避免又一层默认假答案)。
    /// 选中值走 LateNightChoice,提交时映射 Bool?。
    private var lateNightSection: some View {
        VStack(alignment: .leading, spacing: 9) {
            fieldLabel(L10n.BirthForm.lateNightQuestion)
            HStack(spacing: 10) {
                lateNightChip(L10n.BirthForm.lateNightYes, choice: .yes)
                lateNightChip(L10n.BirthForm.lateNightNo, choice: .no)
                lateNightChip(L10n.BirthForm.lateNightUnsure, choice: .unsure)
            }
            // D3「用途对用户可见」:这一问只为确认日柱(换日边界),不做别的
            note(L10n.BirthForm.lateNightHint)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func lateNightChip(_ title: String, choice: LateNightChoice) -> some View {
        InkOptionChip(title: title, isSelected: vm.lateNightChoice == choice, isLarge: true) {
            vm.lateNightChoice = choice
        }
    }

    /// 整行都是按钮(2026-12-26):此前只有文字是 label,`.plain` 样式下空白不响应,用户点行
    /// 中间没反应。
    private var dateRow: some View {
        Button {
            HapticEngine.light()
            showDatePicker = true
        } label: {
            InkFieldRow(label: L10n.BirthForm.birthDateLabel) {
                Text(birthDateText)
                    .inkFieldValue(isPlaceholder: vm.birthDate == nil)
            }
        }
        .buttonStyle(.plain)
        .accessibilityLabel(L10n.BirthForm.datePickerTitleDate)
        .accessibilityValue(birthDateText)
        .sheet(isPresented: $showDatePicker) {
            datePickerSheet
        }
    }

    /// 时刻行,三态:已选(时刻 + 右侧时辰名)/ 未选(占位 + 右侧「不知道」)/ 未知(「不知道
    /// 时刻」,下方展开半夜问)。
    private var timeRow: some View {
        Button {
            HapticEngine.light()
            // 打开 sheet 落在当前态对应的模式(未知态重开 → unknown 模式 + 提示行)
            timeMode = vm.hourKnown ? .exact : .unknown
            // 2026-12-28 起表盘直接出现(去掉 09-23 的留白空态):未选时先把表盘放到
            // 出生城市钟面正午——只是位置不是值,不拨动点「确定」= 确认所见(2026-12-19),
            // 下滑关闭仍未选,「不被默认值」的保护不变
            seedNoonIfUnpicked()
            showTimePicker = true
        } label: {
            InkFieldRow(label: L10n.BirthForm.birthTimeLabel) {
                HStack(alignment: .firstTextBaseline, spacing: BaziTheme.Spacing.sm) {
                    Text(timeRowValue)
                        .inkFieldValue(isPlaceholder: isTimeRowPlaceholder)
                    Spacer(minLength: 0)
                    if vm.hourKnown, vm.birthTimePicked {
                        Text(currentShichenTag)
                            .font(BaziFont.body(size: 14))
                            .foregroundStyle(BaziTheme.inkMuted)
                    }
                }
            }
        }
        .buttonStyle(.plain)
        .accessibilityLabel(L10n.BirthForm.datePickerTitleTime)
        .accessibilityValue(timeRowAccessibilityValue)
        .overlay(alignment: .bottomTrailing) {
            if isTimeRowPlaceholder, hourUnknownDisabledReason == nil {
                unknownTimeButton
            }
        }
        .sheet(isPresented: $showTimePicker) {
            timePickerSheet
        }
    }

    /// 时刻行右侧的「不知道」:与弹层里的「不知道」同一条路径(`selectTimeMode`)。
    private var unknownTimeButton: some View {
        Button {
            HapticEngine.light()
            selectTimeMode(.unknown)
        } label: {
            Text(L10n.BirthForm.timeModeUnknown)
                .font(BaziFont.label(size: 14))
                .foregroundStyle(BaziTheme.ink)
                .padding(.bottom, 1)
                .overlay(alignment: .bottom) {
                    Rectangle()
                        .fill(BaziTheme.ink.opacity(0.45))
                        .frame(height: 1)
                }
                .padding(.leading, BaziTheme.Spacing.lg)
                .frame(minHeight: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .padding(.bottom, 2)
    }

    /// 时刻行值:未知 →「不知道时刻」;已知未选 → 灰占位;已知已选 → 时刻。
    private var timeRowValue: String {
        if !vm.hourKnown { return L10n.BirthForm.timeRowUnknown }
        return vm.birthTimePicked ? vm.birthTimeText() : L10n.BirthForm.birthTimePlaceholder
    }

    /// 已知未选态走弱墨占位色(对齐日期行未选处理);未知态「不知道时刻」是
    /// 用户的显式答案,走全墨与「未选」区分。
    private var isTimeRowPlaceholder: Bool {
        vm.hourKnown && !vm.birthTimePicked
    }

    private var timeRowAccessibilityValue: String {
        guard vm.hourKnown, vm.birthTimePicked else { return timeRowValue }
        return "\(timeRowValue) \(currentShichenTag)"
    }

    /// 日期 wheel sheet:date-only,必选(未选择初始态;seed 是表盘初始位置,点「确定」
    /// 才成为值)。
    /// 头部带「确定」(2026-09-07):live 绑定拨动即写回;下滑手势同样保留已拨动的值。
    /// **确定 = 确认表盘当前显示的日期**(2026-12-19,`confirmDateWheelSelection`):
    /// 拨过 → 幂等;没拨 → 表盘初始位置即被选中(此前确定只收起、未拨动保持 nil,
    /// 表盘恰好是用户要的日期时「确定点不下去」)。下滑(没点确定)仍是未选。
    /// 头部下方是实时读数(2026-12-28,学 Lapse「滚轮一动上方出结果」):滚到哪一天,年 / 月 / 日
    /// 三柱和生肖跟着换——原副题「日期决定年柱、月柱、日柱和生肖」从一句说明变成看得见的结果。
    /// 读数按表盘当前显示的日期查节气表(`BirthPillarPreview`,只预览,排盘仍走后端)。
    private var datePickerSheet: some View {
        FittedWheelSheet(maxWheelHeight: 240, estimatedHeaderHeight: 116) {
            WheelSheetHeader(
                title: L10n.BirthForm.datePickerTitleDate,
                confirm: {
                    // 确认表盘当前读数(未拨动 = 初始位置);须在收起前——收起后
                    // 表盘不再可见,「你看到的就是你选的」只在这一刻成立
                    vm.confirmDateWheelSelection(datePickerBinding.wrappedValue)
                    showDatePicker = false
                }
            )
            dateLiveReadout
        } wheel: { height in
            DatePicker(
                "",
                selection: datePickerBinding,
                in: ...Date(),
                displayedComponents: [.date]
            )
            .datePickerStyle(.wheel)
            .labelsHidden()
            // 表盘高度由 FittedWheelSheet 按剩余空间给(240 封顶):medium sheet 里
            // 加了读数块后,固定 240 在矮机型(SE)会裁掉表盘下沿;显式高度仍防压缩
            // (iOS 26 medium detent 内默认表盘被压到 ~170pt,实测)
            .frame(height: height)
            // WYSIWYG:表盘按出生城市时区显示(S03;换算责任在后端 zoneinfo)
            .environment(\.calendar, vm.placeCalendar)
        }
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
        .presentationBackground(BaziTheme.paper)
    }

    /// 表盘当前显示的日期(未拨动 = 初始位置的日期)→ 实时读数;时辰未知时不带时刻。
    @ViewBuilder
    private var dateLiveReadout: some View {
        let shown = vm.placeCalendar.dateComponents([.year, .month, .day], from: vm.birthDate ?? Self.unselectedDateSeed)
        if let year = shown.year, let month = shown.month, let day = shown.day,
           let preview = BirthPillarPreview.resolve(
               year: year, month: month, day: day,
               time: knownBirthTime(in: vm.placeCalendar), in: vm.placeCalendar) {
            BirthPillarLiveView(preview: preview, year: year, month: month, day: day)
                .padding(.top, BaziTheme.Spacing.md)
        }
    }

    /// 已选时刻(出生地钟面时分);时辰未知或未选 → nil。
    private func knownBirthTime(in calendar: Calendar) -> (hour: Int, minute: Int)? {
        guard vm.hourKnown, vm.birthTimePicked else { return nil }
        let components = calendar.dateComponents([.hour, .minute], from: vm.birthTime)
        guard let hour = components.hour, let minute = components.minute else {
            AppLogger.app.error("op=birthForm.knownBirthTime 缺时分 birthTime=\(vm.birthTime, privacy: .private)")
            return nil
        }
        return (hour, minute)
    }

    /// 时刻 sheet(2026-09-23 三入口合并):三枚模式 chip + 对应内容。
    /// - 精确时间:**表盘直接出现**(2026-12-28 起去掉 09-23 的留白空态,学 Lapse——和日期弹层
    ///   一致,少一击);未选时开 sheet 先播种出生城市钟面正午(位置非值),表盘上方一行
    ///   「时刻 · 时辰」实时更新。拨动 live 写回 + 置 birthTimePicked;**确定 = 确认表盘
    ///   当前显示的时刻**(2026-12-19,`confirmTimeWheelSelection`:不拨也能选上正午);
    ///   下滑关闭仍未选,「不被默认值」的保护只剩这一条
    /// - 只知道时辰:12 圆格(setShichenHour 中点小时)
    /// - 不知道:点选即走 D1 降级路径(setHourKnown(false))并收起 sheet,
    ///   半夜三态问(D3)在表单展开;重开 sheet 停留 unknown 模式显提示行
    /// 无「不晚于当下」范围——单时刻无从与当下比较,未来校验落在日期+时刻合成值上(VM.validateForm)。
    private var timePickerSheet: some View {
        FittedWheelSheet(maxWheelHeight: 216, estimatedHeaderHeight: 190) {
            WheelSheetHeader(
                title: L10n.BirthForm.datePickerTitleTime,
                // T14(2026-11-23):exact 模式头部带「填钟表时间」提示,选时场景
                // 再钉一次;shichen/unknown 不显示(没有钟表时刻)
                subtitle: isExactMode ? L10n.BirthForm.timeClockHint : nil,
                confirm: {
                    // 只有精确模式(表盘在屏)才算「看到了表盘」(与下方渲染判据同源);
                    // 时辰格 / 未知模式点确定只是收起
                    vm.confirmTimeWheelSelection(wheelShown: isExactMode)
                    showTimePicker = false
                }
            )
            HStack(spacing: 10) {
                modeChip(L10n.BirthForm.timeModeExact, mode: .exact)
                modeChip(L10n.BirthForm.timeModeShichen, mode: .shichen)
                modeChip(L10n.BirthForm.timeModeUnknown, mode: .unknown)
            }
            // 置灰的「不知道」要说清为什么(常驻在 chip 行下,不只在 unknown 模式显示:
            // 该模式选不中,用户永远停在 unknown 模式的话反而看不到)
            if let hourUnknownDisabledReason {
                Text(hourUnknownDisabledReason)
                    .font(BaziFont.caption(size: 11))
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.top, BaziTheme.Spacing.xs)
            }
            if isExactMode {
                timeLiveReadout
            }
        } wheel: { height in
            switch timeMode {
            case .exact:
                DatePicker(
                    "",
                    selection: timePickerBinding,
                    displayedComponents: [.hourAndMinute]
                )
                .datePickerStyle(.wheel)
                .labelsHidden()
                .frame(height: height)
                // WYSIWYG:表盘按出生城市时区显示(S03;换算责任在后端 zoneinfo)
                .environment(\.calendar, vm.placeCalendar)
            case .shichen:
                shichenGrid
            case .unknown:
                Text(L10n.BirthForm.timeModeUnknownHint)
                    .font(BaziFont.caption(size: 11))
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .frame(maxWidth: .infinity)
                    .padding(.top, BaziTheme.Spacing.sm)
            }
        }
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
        .presentationBackground(BaziTheme.paper)
    }

    /// 精确时间模式且时刻已知 = 表盘在屏(渲染与头部「确定」同一判据,2026-12-19:确定 = 确认所见)。
    private var isExactMode: Bool {
        vm.hourKnown && timeMode == .exact
    }

    /// 表盘上方的「时刻 · 时辰」一行:表盘所示时刻 + 它落在哪个时辰(未拨动时 = 正午种子)。
    private var timeLiveReadout: some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            Text(vm.birthTimeText())
                .font(BaziFont.body(size: 16))
                .foregroundStyle(BaziTheme.ink)
            Text(currentShichenTag)
                .font(BaziFont.body(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
        }
        .contentTransition(.opacity)
        .animation(.easeOut(duration: 0.2), value: vm.birthTime)
        .accessibilityElement(children: .combine)
    }

    /// 模式 chip(GenderChipRow 同款 hairline/墨底样式;三枚等宽)。
    private func modeChip(_ title: String, mode: TimeMode) -> some View {
        let isSelected = timeMode == mode
        // 「不知道」被锁(TASK-33.1):dashed hairline 锁框 + 弱墨字(DESIGN.md:dashed 专用于
        // 锁框 / 不可选),不可点、VoiceOver 读得出原因
        let isLocked = mode == .unknown && hourUnknownDisabledReason != nil
        return Button {
            HapticEngine.light()
            selectTimeMode(mode)
        } label: {
            Text(title)
                .font(BaziFont.body(size: 14))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 9)
                .foregroundStyle(isSelected ? BaziTheme.paper : (isLocked ? BaziTheme.inkMutedSecondary : BaziTheme.inkMuted))
                .background(
                    RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                        .fill(isSelected ? BaziTheme.ink : Color.clear)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                        .stroke(
                            isLocked ? BaziTheme.hairlineDashed : BaziTheme.ink.opacity(isSelected ? 0 : 0.3),
                            style: StrokeStyle(lineWidth: 1, dash: isLocked ? [4, 3] : [])
                        )
                )
        }
        .buttonStyle(.plain)
        .disabled(isLocked)
        .accessibilityAddTraits(isSelected ? [.isSelected] : [])
        .accessibilityHint(isLocked ? hourUnknownDisabledReason ?? "" : "")
    }

    /// 模式切换语义(单一职责在 VM 既有 API 上):
    /// - 选「不知道」→ setHourKnown(false)(三态问表单展开)+ 收起 sheet
    /// - 从不知道切回精确/时辰 → setHourKnown(true)(三态答案重置,既有语义)
    /// - sheet 内停留展示对应选择器;头部「确定」(2026-12-19)= 精确模式且表盘在屏时
    ///   确认所见时刻(`confirmTimeWheelSelection`),时辰格 / 未知模式只是收起
    /// 「不知道」被锁时 chip 已 disabled;这里的守卫是第二道(不依赖按钮的 disabled 状态)
    private func selectTimeMode(_ mode: TimeMode) {
        if mode == .unknown {
            guard hourUnknownDisabledReason == nil else { return }
            if vm.hourKnown {
                withAnimation(.easeOut(duration: 0.25)) {
                    vm.setHourKnown(false)
                }
            }
            timeMode = .unknown
            showTimePicker = false
        } else {
            if !vm.hourKnown {
                withAnimation(.easeOut(duration: 0.25)) {
                    vm.setHourKnown(true)
                }
            }
            // 表盘在任何路径出现都先落到正午(从「不知道」/「只知道时辰」切回来也一样),
            // 不让 1990 锚点在非 +08 时区露出一个不是正午的初始位置
            if mode == .exact {
                seedNoonIfUnpicked()
            }
            timeMode = mode
        }
    }

    /// 未选时刻时把表盘放到出生城市钟面正午——只是位置不是值(2026-09-23 二段;2026-12-28 起开 sheet /
    /// 切到精确模式都播种,表盘直接出现)。
    private func seedNoonIfUnpicked() {
        guard vm.hourKnown, !vm.birthTimePicked else { return }
        vm.birthTime = vm.placeCalendar.date(bySettingHour: 12, minute: 0, second: 0, of: Date()) ?? vm.birthTime
    }

    /// 时刻 wheel 桥:拨动即写回并置 `birthTimePicked`(2026-09-23 时刻去默认值)。
    /// 开 sheet 时播种的正午只是位置,系统 wheel 无法空白表盘——「未选」由 `birthTimePicked`
    /// 仍为 false 承担(时刻行显占位、validateForm 拦);不拨动时的选中入口是头部「确定」
    /// (2026-12-19,`confirmTimeWheelSelection`),下滑关闭不算选。
    private var timePickerBinding: Binding<Date> {
        Binding(
            get: { vm.birthTime },
            set: { newValue in
                vm.birthTime = newValue
                vm.birthTimePicked = true
            }
        )
    }

    /// Optional date 的 DatePicker 桥:未选择时以 `unselectedDateSeed` 作表盘初始位置
    /// (仅位置,非值);用户拨动触发 set 写回 birthDate,或点「确定」时把本桥的
    /// 当前读数交给 `confirmDateWheelSelection`(2026-12-19);两者都没发生保持 nil
    /// (提交被 validateForm 拦)。
    private var datePickerBinding: Binding<Date> {
        Binding(
            get: { vm.birthDate ?? Self.unselectedDateSeed },
            set: { vm.birthDate = $0 }
        )
    }

    /// 日期表盘初始位置锚(638_000_000 = +08 钟面 1990-03-21 14:13:20,旧时刻锚点
    /// 同一 instant;2026-09-23 二段起与 `defaultBirthTimeAnchor` 正午是不同 instant,
    /// 见 PartnerBirthForm.tempDateOnlyBinding 注释。不点「确定」不成为提交值)。
    private static let unselectedDateSeed = Date(timeIntervalSince1970: 638_000_000)

    /// 日期行文案(未选择 → 占位)。
    private var birthDateText: String {
        vm.birthDateText() ?? L10n.BirthForm.birthDatePlaceholder
    }

    // MARK: - 时辰圆格(2026-09-23 从表单 DisclosureGroup 移入时刻 sheet)

    /// 12 时辰圆格(sheet「只知道时辰」模式)。zh 单地支字;EN 拼音 + 时段小字
    /// (ShichenDisplay 单一事实源,review #6:EN 不再裸显「子丑寅卯」)。
    private var shichenGrid: some View {
        // 未选态不显锚点选中圈(与时刻行灰占位同语义:锚点只是表盘位置非值,
        // 圆格按锚点朱红高亮 = 谎报已选)
        let selectedHour = vm.birthTimePicked ? currentShichenHour() : nil
        let isChinese = AppLanguage.current.isChinese
        return LazyVGrid(
            columns: Array(repeating: GridItem(.flexible()), count: 6),
            spacing: 8
        ) {
            ForEach(Self.shichenHours, id: \.self) { hour in
                let isSelected = selectedHour == hour
                Button {
                    HapticEngine.light()
                    vm.setShichenHour(hour)
                } label: {
                    Group {
                        if isChinese {
                            Text(ShichenDisplay.name(forMidHour: hour))
                                .font(BaziFont.fixed(.body).weight(.medium))
                        } else {
                            VStack(spacing: 1) {
                                Text(ShichenDisplay.name(forMidHour: hour))
                                    .font(BaziFont.fixed(.footnote).weight(.medium))
                                Text(ShichenDisplay.range(forMidHour: hour))
                                    .font(BaziFont.caption(size: 7))
                                    .lineLimit(1)
                                    .minimumScaleFactor(0.8)
                            }
                        }
                    }
                    // 44 宽:统一 AddHourSheet 同款,375pt 窄屏(SE/mini)6×44+40=304
                    // 恰容不挤压;EN 两行内容 footnote+caption(7)+minScale 0.8 可容纳
                    .frame(width: 44, height: 44)
                    .foregroundStyle(isSelected ? BaziTheme.paper : BaziTheme.ink)
                    .background {
                        Circle().fill(isSelected ? BaziTheme.cinnabar : Color.clear)
                    }
                    .overlay(
                        Circle().stroke(BaziTheme.hairline, lineWidth: isSelected ? 0 : 0.5)
                    )
                }
                // 同文件 chip 惯例:VoiceOver 可感知选中(朱红填充仅视觉)
                .accessibilityAddTraits(isSelected ? [.isSelected] : [])
            }
        }
    }

    /// 12 时辰中点小时表(表内顺序;选中态与时刻行 tag 共用 currentShichenHour 同源。
    /// 显示名走 ShichenDisplay 单一事实源,本表只管 hour 映射,不存名字防漂移;
    /// internal 供测试与 AddHourSheet.shichenHours 钉死同值)。
    static let shichenHours: [Int] = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]

    /// 时刻行右侧的时辰名(zh「未时」/ en "Wei (1–3 PM)",ShichenDisplay 单一事实源);
    /// 边界规则与 grid 选中态一致(23 归子时)。
    private var currentShichenTag: String {
        ShichenDisplay.tag(forMidHour: currentShichenHour())
    }

    /// 从 vm.birthTime 的当前 hour 反推用户选了哪个时辰(用于圆圈选中态与时刻行 tag)。
    /// 时辰边界:[23,0,1]→子(0),[2,3]→丑(2),[4,5]→寅(4)... 奇数 hour 向下取偶到中点。
    /// 23 点归子时跨日(对齐后端 setSect(1) 规则)。
    /// hour 按出生城市时区取(S03 WYSIWYG,不随设备时区漂移)。
    private func currentShichenHour() -> Int {
        let hour = vm.placeCalendar.component(.hour, from: vm.birthTime)
        if hour == 23 { return 0 }
        return (hour / 2) * 2
    }

    // MARK: - 性别

    private var genderSection: some View {
        VStack(alignment: .leading, spacing: 9) {
            fieldLabel(L10n.BirthForm.genderLabel)
            // 去默认值(2026-09-19):vm.gender nil = 两 chip 均未选的初始态,提交被 validateForm 拦
            GenderChipRow(selection: $vm.gender, isLarge: true)
            // T14(2026-11-23,P1):为什么必选——大运顺逆的引擎输入,不是隐私问卷
            note(L10n.BirthForm.genderHint)
        }
    }

    // MARK: - 出生地说明

    /// 为什么要填出生地:有时刻 → 真太阳时那一段(同时防用户自算夏令时 / 真太阳时再填,与我们
    /// 的换算叠加);时辰未知没有时刻可换算,只说它定时区。
    @ViewBuilder
    private var placeNote: some View {
        if vm.hourKnown {
            HStack(alignment: .top, spacing: BaziTheme.Spacing.md) {
                SunArcMark()
                    .padding(.top, 2)
                VStack(alignment: .leading, spacing: 3) {
                    Text(L10n.BirthForm.sunTimeTitle)
                        .font(BaziFont.display(size: isChinese ? 17 : 15, weight: .semibold))
                        .foregroundStyle(BaziTheme.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                    Text(L10n.BirthForm.sunTimeBody)
                        .font(BaziFont.body(size: isChinese ? 14 : 13))
                        .lineSpacing(isChinese ? 1 : 3)
                        .foregroundStyle(BaziTheme.ink.opacity(0.76))
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .transition(.opacity)
        } else {
            note(L10n.BirthForm.placeHint)
                .transition(.opacity)
        }
    }

    // MARK: - 校验错误(内联,卡片底让位纯文字)

    @ViewBuilder
    private var formErrorBlock: some View {
        if case .formInvalid(let errors) = vm.state {
            VStack(alignment: .leading, spacing: BaziTheme.Spacing.xs) {
                ForEach(errors, id: \.self) { err in
                    Text("• \(err)")
                        .font(BaziFont.body(size: 13))
                        .foregroundStyle(BaziTheme.destructive)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.bottom, BaziTheme.Spacing.cmd)
        }
    }

    // MARK: - 小字

    private func fieldLabel(_ title: String) -> some View {
        Text(title)
            .font(BaziFont.label(size: 13))
            .foregroundStyle(BaziTheme.inkMuted)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func note(_ text: String) -> some View {
        Text(text)
            .font(BaziFont.body(size: 13))
            .lineSpacing(isChinese ? 0 : 2.5)
            .foregroundStyle(BaziTheme.inkMuted)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// 真太阳时说明的小图:太阳走过的弧线、地平线与正午刻度,一点朱红是还没到正午的太阳。
private struct SunArcMark: View {
    var body: some View {
        ZStack {
            Path { path in
                path.addArc(
                    center: CGPoint(x: 23, y: 34), radius: 20,
                    startAngle: .degrees(180), endAngle: .degrees(360), clockwise: false)
            }
            .stroke(BaziTheme.ink, style: StrokeStyle(lineWidth: 1.1, dash: [2.2, 3]))
            Path { path in
                path.move(to: CGPoint(x: 1, y: 34.5))
                path.addLine(to: CGPoint(x: 45, y: 34.5))
                path.move(to: CGPoint(x: 23, y: 10))
                path.addLine(to: CGPoint(x: 23, y: 15))
                path.move(to: CGPoint(x: 23, y: 34.5))
                path.addLine(to: CGPoint(x: 23, y: 38.5))
            }
            .stroke(BaziTheme.ink, lineWidth: 1.1)
            Circle()
                .fill(BaziTheme.cinnabar)
                .frame(width: 9.2, height: 9.2)
                .position(x: 14.2, y: 16.1)
        }
        .frame(width: 46, height: 46)
        .accessibilityHidden(true)
    }
}

// MARK: - 称呼行定制(TASK-49.3)

/// `BirthFormView.aliasField`:把默认的「命主名」行换成「怎么称呼」(「看别人的盘」弹层)。
/// - `quickPicks`:输入框下面的小胶囊,点了只是把字填进去(不是选项);空 = 不显示
struct BirthFormAliasField {
    let label: String
    let placeholder: String
    var quickPicks: [String] = []
}
