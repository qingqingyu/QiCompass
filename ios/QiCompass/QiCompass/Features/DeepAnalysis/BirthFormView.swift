import SwiftUI

/// 出生信息表单(水墨孤本 O2 无框下划线语言,2026-08-29 重排)。
///
/// 参考 `docs/design-ref/shuimo/onboarding-o2-birthform.html`:
/// - 输入项去卡片化:Micro 标签(大字距)+ 无框输入 + 底部 hairline 下划线
/// - 聚焦态下划线转朱红加粗(DESIGN.md §Color:cinnabar 授权场景「聚焦线」,禁止 CTA/大面积)
/// - 性别双 chip:未选(含初始态,2026-09-19 去默认 male)hairline 描边空底,
///   选中浓墨实底(对齐原型 .gchip;组件在 InkKit.GenderChipRow 共享,合盘同款)
/// - 日期行 + 时刻行 = 两个数值行(S03 拆双 picker;2026-09-23 时刻去默认值:
///   两者未选均显灰占位、validateForm 拦截;时刻 sheet 未选显 dashed 留白空态,
///   轻触才出表盘——正午种子只是位置,「空值」不依赖用户读懂这条注释)。
///   **2026-12-19:轮盘「确定」= 确认表盘当前显示的值**——此前只有拨动才写回,
///   表盘恰好停在用户要的值上时不拨点确定等于没选(「确定点不下去」);现在不拨
///   也能选上。不开轮盘 / 下滑关闭(没点确定)仍是未选,「不被默认值」的保护不变。
/// - **时刻三入口合并(2026-09-23,原 S04 toggle + 时辰快选 DisclosureGroup 退役)**:
///   表单常驻单一时刻行,三态显示(已选/未选/未知);点开 sheet 内三枚模式 chip
///   选「精确时间 wheel / 只知道时辰圆格 / 不知道」。「不知道」= D1 时辰未知降级
///   路径(点选即收起 sheet,半夜三态问 D3 在表单展开);D1「单一入口系统分流」
///   精神不变——入口比原 toggle 方案更单一,且不引入「猜/接受不准」元选择
/// - 出生地 = CityPickerField 下划线变体(城市搜索引擎与排序不动)
/// - CTA 换 PrimaryCTAButton(inkDeep 底 + onInkDeep 字,radius 5;尾端朱色菱形 2026-12-14 全局退役)
///
/// 语义不变(重排不是重构):字段绑定 / 校验逻辑 / 时辰快捷选(取时辰中点)/
/// setSect(1) 子时归子规则全部保留。
/// 共享组件:onboarding O2(OnboardingView formPage)/ 深度解析无存档兜底(DeepAnalysisView)
/// 两处复用;M4/M5 专属定制不在本视图做(独立任务)。
struct BirthFormView: View {
    @Bindable var vm: DeepAnalysisViewModel
    let onSubmit: () -> Void
    /// 是否显示命盘别名输入(TASK-32.8:「修改出生信息」不改名,默认显示)。
    var showsAlias = true
    /// CTA 文案(nil = 排盘表单默认「开始排盘」)。
    var ctaTitle: String?
    /// 排盘中置灰的覆盖值(nil = 跟随 `vm.isCalculating`;复用表单但不走 `vm.calculate()` 的
    /// 调用方——如修改出生信息——传自己的在飞标记)。
    var isLoading: Bool?
    /// 「不知道出生时间」不可选时显示的说明(TASK-33.1:这张盘有已购内容,改成时辰未知购买
    /// 就悬空了);非 nil → 时刻 sheet 里该模式 chip 置灰 + 下方显示这行字。nil = 行为不变。
    var hourUnknownDisabledReason: String?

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
    /// 时刻 wheel 是否已揭示(2026-09-23 二段「空值」):未选时 sheet 不渲染表盘,
    /// 显 dashed 留白空态,轻触才换出 wheel——系统表盘无法空白,空态是「无默认值」
    /// 的诚实表达。开 sheet 时重置为 `vm.birthTimePicked`(已选直达表盘)。
    @State private var timeWheelRevealed = false

    /// 表单是否在飞(排盘中 / 宿主自定义的在飞标记)。
    private var busy: Bool { isLoading ?? vm.isCalculating }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: BaziTheme.Spacing.lg) {
                if showsAlias {
                    aliasSection
                        .riseIn(delay: 0.10)
                }
                dateSection
                    .riseIn(delay: 0.18)
                genderSection
                    .riseIn(delay: 0.34)
                placeSection
                    .riseIn(delay: 0.42)

                formErrorBlock

                PrimaryCTAButton(
                    title: ctaTitle ?? L10n.BirthForm.ctaStart,
                    loadingTitle: L10n.BirthForm.ctaLoading,
                    // 排盘中置灰防双发(2026-09-08 收起态:排盘后台继续,CTA 不可再点;
                    // 未收起时表单不显示,该值恒 false 无行为变化)
                    isLoading: busy,
                    action: onSubmit
                )
                .padding(.top, BaziTheme.Spacing.md)
                .riseIn(delay: 0.5)
            }
            // 排盘中冻结编辑(2026-09-08 收起态数据一致性):收起回表单时排盘仍按
            // 提交快照在飞,若放行编辑,落定后自动流转的盘(.ready/生肖 reveal)与
            // 表单当前输入不一致,且 onboarding 无重排入口。冻结后「改输入」的唯一
            // 路径是横幅「×」取消——与「取消保留输入、改完再发」流程自洽。未收起
            // 时表单不显示,该值恒 false 无行为变化。
            // 挂点在内层 VStack 而非 ScrollView:disabled 禁的是表单控件的 interaction,
            // 滚动手势必须保留——收起态顶部多一条横幅,小屏表单超屏依赖滚动可达底部。
            .disabled(busy)
            .padding(.horizontal, BaziTheme.Spacing.xxl)
            .padding(.vertical, BaziTheme.Spacing.lg)
        }
    }

    // MARK: - 命盘别名

    private var aliasSection: some View {
        fieldSection(title: L10n.BirthForm.aliasLabel, focused: focusedField == .alias) {
            TextField(
                L10n.BirthForm.aliasLabel,
                text: $vm.alias,
                prompt: Text(L10n.BirthForm.aliasPlaceholder)
                    .font(BaziFont.body(size: 16))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            )
            .font(BaziFont.body(size: 16))
            .foregroundStyle(BaziTheme.ink)
            .focused($focusedField, equals: .alias)
            .submitLabel(.next)
        }
    }

    // MARK: - 出生日期与时刻(S03 拆双 picker + 2026-09-23 三入口合并)

    /// 日期区 = 日期行(date-only wheel sheet)+ 常驻时刻行(点开 sheet 选模式:
    /// 精确 wheel / 时辰圆格 / 不知道)+ 半夜三态问题(「不知道」后展开,D3)
    /// + 教育微文案(D8)。
    /// 收起/展开动画:easeOut 0.25s 纯淡入(DESIGN.md 动效约束,无弹簧无位移)。
    private var dateSection: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            dateRow
            timeRow
            if !vm.hourKnown {
                lateNightSection
                    .transition(.opacity)
            }
            // D8 把矛盾变成教育:日期为什么必填、时刻为什么可跳过。
            // 字距语言分支(2026-09-23 review #8):拉丁长句正常字距,CJK 保留微字距。
            Text(L10n.BirthForm.dateEducationHint)
                .font(BaziFont.caption(size: 10))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            // T14(2026-11-23,P0):时间栏防重复校正——用户自算夏令时/真太阳时
            // 再填会与我们的换算叠加(竞品「出生时间被改」差评同类根因)。
            // 时辰未知不显示(没有钟表时刻可谈)
            if vm.hourKnown {
                Text(L10n.BirthForm.timeClockHint)
                    .font(BaziFont.caption(size: 10))
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }
        }
        .animation(.easeOut(duration: 0.25), value: vm.hourKnown)
    }

    /// 二值半夜问题(D3):「你是否在半夜(约 11 点之后)出生?」三态 是/否/不确定。
    /// 默认未选,**必须选一个才可提交**(不把「不确定」设默认——避免又一层默认假答案)。
    /// chip 形态对齐性别 chip(未选 hairline 描边,选中浓墨实底)。
    private var lateNightSection: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            fieldLabel(L10n.BirthForm.lateNightQuestion)
            HStack(spacing: 10) {
                lateNightChip(L10n.BirthForm.lateNightYes, choice: .yes)
                lateNightChip(L10n.BirthForm.lateNightNo, choice: .no)
                lateNightChip(L10n.BirthForm.lateNightUnsure, choice: .unsure)
            }
            // D3「用途对用户可见」:这一问只为确认日柱(换日边界),不做别的
            Text(L10n.BirthForm.lateNightHint)
                .font(BaziFont.caption(size: 10))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
    }

    /// 半夜三态 chip(选中态语义与性别 chip 同构;选中值走 LateNightChoice,提交时映射 Bool?)。
    private func lateNightChip(_ title: String, choice: LateNightChoice) -> some View {
        let isSelected = vm.lateNightChoice == choice
        return Button {
            HapticEngine.light()
            vm.lateNightChoice = choice
        } label: {
            Text(title)
                .font(BaziFont.body(size: 15))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 11)
                .foregroundStyle(isSelected ? BaziTheme.paper : BaziTheme.inkMuted)
                .background(
                    RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                        .fill(isSelected ? BaziTheme.ink : Color.clear)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                        .stroke(BaziTheme.ink.opacity(isSelected ? 0 : 0.3), lineWidth: 1)
                )
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isSelected ? [.isSelected] : [])
    }

    /// 整块字段(标签 + 值 + 空白 + 下划线)都是按钮(2026-12-26):此前只有 HStack 是
    /// label,`.plain` 样式下 Spacer 那段空白不响应,用户点行中间没反应、只能去点「›」。
    private var dateRow: some View {
        Button {
            HapticEngine.light()
            showDatePicker = true
        } label: {
            fieldSection(title: L10n.BirthForm.birthDateLabel) {
                HStack(alignment: .firstTextBaseline) {
                    Text(birthDateText)
                        .font(BaziFont.numeric(size: 15))
                        .foregroundStyle(vm.birthDate == nil ? BaziTheme.inkMutedSecondary : BaziTheme.ink)
                    Spacer(minLength: BaziTheme.Spacing.sm)
                    Text("›")
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(L10n.BirthForm.datePickerTitleDate)
        .accessibilityValue(birthDateText)
        .sheet(isPresented: $showDatePicker) {
            datePickerSheet
        }
    }

    /// 时刻行(2026-09-23 三入口合并后常驻),三态:
    /// 已选(黑字 HH:mm + 时辰 tag)/ 未选(灰占位,镜像日期行)/ 未知(「不知道时刻」,
    /// 下方展开半夜问)。trailing 一律显式 String 拼接——不用 `Text("\(x)时 ›")`
    /// 的 LocalizedStringKey 插值(EN 会漏中文「时」,xcstrings 无该格式 key 翻译)。
    /// 整块字段可点,同日期行。
    private var timeRow: some View {
        Button {
            HapticEngine.light()
            // 打开 sheet 落在当前态对应的模式(未知态重开 → unknown 模式 + 提示行);
            // 空态重置:未选过时刻 → 重新从留白空态开始(不携带上次的表盘位置)
            timeMode = vm.hourKnown ? .exact : .unknown
            timeWheelRevealed = vm.birthTimePicked
            showTimePicker = true
        } label: {
            fieldSection(title: L10n.BirthForm.birthTimeLabel) {
                HStack(alignment: .firstTextBaseline) {
                    Text(timeRowValue)
                        .font(BaziFont.numeric(size: 15))
                        .foregroundStyle(isTimeRowPlaceholder ? BaziTheme.inkMutedSecondary : BaziTheme.ink)
                    Spacer(minLength: BaziTheme.Spacing.sm)
                    Text(timeTrailingTag)
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(L10n.BirthForm.datePickerTitleTime)
        .accessibilityValue(timeRowAccessibilityValue)
        .sheet(isPresented: $showTimePicker) {
            timePickerSheet
        }
    }

    /// 时刻行值:未知 →「不知道时刻」;已知未选 → 灰占位;已知已选 → HH:mm。
    private var timeRowValue: String {
        if !vm.hourKnown { return L10n.BirthForm.timeRowUnknown }
        return vm.birthTimePicked ? vm.wallBirthTimeString : L10n.BirthForm.birthTimePlaceholder
    }

    /// 已知未选态走弱墨占位色(对齐日期行未选处理);未知态「不知道时刻」是
    /// 用户的显式答案,走全墨与「未选」区分。
    private var isTimeRowPlaceholder: Bool {
        vm.hourKnown && !vm.birthTimePicked
    }

    /// 时刻行右侧 tag:已选才显时辰名(zh「未时」/ en "Wei (1–3 PM)",ShichenDisplay
    /// 单一事实源);未选/未知只显 ›。
    private var timeTrailingTag: String {
        guard vm.hourKnown, vm.birthTimePicked else { return "›" }
        return "\(currentShichenTag) ›"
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
    /// 头部无副题:2026-09-19 加过「未选择,拨动表盘完成选择」提示(当时不拨不算
    /// 选);2026-12-19 起点确定即确认所见,该提示与行为矛盾,用户拍板删除——
    /// 不拨直接点确定会选中表盘初始位置,日期行随即显示所选日期。
    private var datePickerSheet: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.md) {
            WheelSheetHeader(
                title: L10n.BirthForm.datePickerTitleDate,
                confirm: {
                    // 确认表盘当前读数(未拨动 = 初始位置);须在收起前——收起后
                    // 表盘不再可见,「你看到的就是你选的」只在这一刻成立
                    vm.confirmDateWheelSelection(datePickerBinding.wrappedValue)
                    showDatePicker = false
                }
            )
            DatePicker(
                "",
                selection: datePickerBinding,
                in: ...Date(),
                displayedComponents: [.date]
            )
            .datePickerStyle(.wheel)
            .labelsHidden()
            // 滚轮加高(2026-09-23):iOS 26 medium detent 内默认表盘被压到
            // ~170pt(实测),拨动带过窄难精准落位;显式高度防压缩,18.3 上
            // 与默认(~216)基本持平。
            .frame(height: 240)
            // WYSIWYG:表盘按出生城市时区显示(S03;换算责任在后端 zoneinfo)
            .environment(\.calendar, vm.placeCalendar)
        }
        .padding(.horizontal, BaziTheme.Spacing.xl)
        .padding(.vertical, BaziTheme.Spacing.lg)
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
        .presentationBackground(BaziTheme.paper)
    }

    /// 时刻 sheet(2026-09-23 三入口合并):三枚模式 chip + 对应内容。
    /// - 精确时间:未选时**留白空态**(系统表盘无法空白,「空值」= 不渲染表盘,
    ///   轻触揭示 + 正午种子锚,见 timeEmptyState);揭示后 hourAndMinute wheel
    ///   live 写回 + 置 birthTimePicked;**确定 = 确认表盘当前显示的时刻**
    ///   (2026-12-19,`confirmTimeWheelSelection`:不拨也能选上正午种子;留白
    ///   空态下点确定仍不算选——空态明示「未选择」)
    /// - 只知道时辰:12 圆格(setShichenHour 中点小时)
    /// - 不知道:点选即走 D1 降级路径(setHourKnown(false))并收起 sheet,
    ///   半夜三态问(D3)在表单展开;重开 sheet 停留 unknown 模式显提示行
    /// 无「不晚于当下」范围——单时刻无从与当下比较,未来校验落在日期+时刻合成值上(VM.validateForm)。
    private var timePickerSheet: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.md) {
            WheelSheetHeader(
                title: L10n.BirthForm.datePickerTitleTime,
                // T14(2026-11-23):exact 模式头部带「填钟表时间」提示(与
                // 表单行同文,选时场景再钉一次);二段化后 exact 无空态副题
                // 可叠。shichen/unknown 不显示(没有钟表时刻)
                subtitle: timeMode == .exact ? L10n.BirthForm.timeClockHint : nil,
                confirm: {
                    // 只有 exact 模式且表盘在屏才算「看到了表盘」(与下方渲染判据
                    // 同源);留白空态、时辰格模式、未知模式点确定只是收起
                    vm.confirmTimeWheelSelection(
                        wheelShown: timeMode == .exact && isTimeWheelOnScreen)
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
            switch timeMode {
            case .exact:
                if isTimeWheelOnScreen {
                    DatePicker(
                        "",
                        selection: timePickerBinding,
                        displayedComponents: [.hourAndMinute]
                    )
                    .datePickerStyle(.wheel)
                    .labelsHidden()
                    // WYSIWYG:表盘按出生城市时区显示(S03;换算责任在后端 zoneinfo)
                    .environment(\.calendar, vm.placeCalendar)
                    // 揭示/收起纯淡入(镜像 lateNightSection 惯例,配 timeEmptyState
                    // 的 withAnimation;无 transition 时该动画包装无效)
                    .transition(.opacity)
                } else {
                    timeEmptyState
                        .transition(.opacity)
                }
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
        .padding(.horizontal, BaziTheme.Spacing.xl)
        .padding(.vertical, BaziTheme.Spacing.lg)
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
        .presentationBackground(BaziTheme.paper)
    }

    /// 精确时间模式下时刻表盘是否在屏(揭示过,或之前已选——开 sheet 即直达表盘)。
    /// 渲染与头部「确定」共用同一判据(2026-12-19):确定 = 确认所见,所见以在屏为准。
    private var isTimeWheelOnScreen: Bool {
        vm.birthTimePicked || timeWheelRevealed
    }

    /// 时刻留白空态(2026-09-23 二段「空值」):dashed hairline 框 = 未选临时态语义
    /// (DESIGN.md:dashed 专用于锁框/临时态,与 PillarsTable 未知柱同语言)。
    /// 轻触揭示表盘并播种正午 12:00(出生城市钟面)——空态下点确定仍是未选
    /// (validateForm 拦截);揭示后表盘所见即所选:拨动写回,或点确定确认
    /// 所播种的正午(2026-12-19,confirmTimeWheelSelection)。
    private var timeEmptyState: some View {
        Button {
            HapticEngine.light()
            if !vm.birthTimePicked {
                vm.birthTime = vm.placeCalendar.date(
                    bySettingHour: 12, minute: 0, second: 0, of: Date()
                ) ?? vm.birthTime
            }
            withAnimation(.easeOut(duration: 0.2)) { timeWheelRevealed = true }
        } label: {
            VStack(spacing: BaziTheme.Spacing.sm) {
                Text(L10n.BirthForm.birthTimePlaceholder)
                    .font(BaziFont.body(size: 15))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                Text(L10n.BirthForm.timeWheelStartHint)
                    .font(BaziFont.caption(size: 11))
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .frame(maxWidth: .infinity)
            .frame(height: 200)
            .contentShape(Rectangle())
            .overlay(
                RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                    .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
            )
        }
        .buttonStyle(.plain)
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
            timeMode = mode
        }
    }

    /// 时刻 wheel 桥:拨动即写回并置 `birthTimePicked`(2026-09-23 时刻去默认值,
    /// 表盘揭示时的正午种子只是位置,系统 wheel 无法空白表盘,未选态由
    /// timeEmptyState 承担「空值」;不拨动时的选中入口是头部「确定」,
    /// 2026-12-19)。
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

    /// 日期行文案:公历长日期,按出生城市钟面取(S03 WYSIWYG);未选择 → 占位。
    private var birthDateText: String {
        guard let birthDate = vm.birthDate else {
            return L10n.BirthForm.birthDatePlaceholder
        }
        let dateFormatter = DateFormatter()
        dateFormatter.calendar = vm.placeCalendar
        dateFormatter.timeZone = vm.placeCalendar.timeZone
        dateFormatter.locale = .current
        dateFormatter.dateStyle = .long
        return dateFormatter.string(from: birthDate)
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
                                .font(.body.weight(.medium))
                        } else {
                            VStack(spacing: 1) {
                                Text(ShichenDisplay.name(forMidHour: hour))
                                    .font(.footnote.weight(.medium))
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

    /// 时刻行右侧时辰 tag(zh「未时」/ en "Wei (1–3 PM)",ShichenDisplay 单一事实源);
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
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            fieldLabel(L10n.BirthForm.genderLabel)
            // 2026-09-19:换共享 GenderChipRow(原私有 genderChip 抽取)+ 性别去默认值
            // ——vm.gender 改 String?,nil = 两 chip 均未选的初始态,提交被 validateForm 拦
            GenderChipRow(selection: $vm.gender)
            // T14(2026-11-23,P1):为什么必选——大运顺逆的引擎输入,不是隐私问卷
            Text(L10n.BirthForm.genderHint)
                .font(BaziFont.caption(size: 10))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
    }

    // MARK: - 出生地

    private var placeSection: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            fieldLabel(L10n.BirthForm.birthplaceLabel)
            // S05:全球城市搜索 + sheet 内「自定义地点」(经度+时区必填)
            CityPickerField(selection: $vm.selectedPlace, style: .underlined)
            // T14(2026-11-23,P1):出生地为什么必填——时区/夏令时/真太阳时的
            // 引擎输入(竞品「出生地错=全盘错」差评的预防针)
            Text(L10n.BirthForm.placeHint)
                .font(BaziFont.caption(size: 10))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Text(L10n.CitySearch.customEntryHint)
                .font(BaziFont.caption(size: 10))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
    }

    // MARK: - 校验错误(内联,卡片底让位纯文字)

    @ViewBuilder
    private var formErrorBlock: some View {
        if case .formInvalid(let errors) = vm.state {
            VStack(alignment: .leading, spacing: 4) {
                ForEach(errors, id: \.self) { err in
                    Text("• \(err)")
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.destructive)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.top, BaziTheme.Spacing.xs)
        }
    }

    // MARK: - O2 无框下划线 section

    /// 下划线字段 section(原型 .field):Micro 标签 + 无框输入行 + 底部 hairline;
    /// 聚焦转朱红 2pt(DESIGN.md §Color「聚焦线」授权场景)。
    private func fieldSection<Content: View>(
        title: String,
        focused: Bool = false,
        @ViewBuilder content: () -> Content
    ) -> some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            fieldLabel(title)
            content()
                .padding(.bottom, 9)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay(alignment: .bottom) {
                    Rectangle()
                        .fill(focused ? BaziTheme.cinnabar : BaziTheme.hairline)
                        .frame(height: focused ? 2 : 1)
                }
                .animation(.easeOut(duration: 0.25), value: focused)
        }
    }

    /// 字段 Micro 标签(原型 .label:10.5pt + .3em 字距 + 弱墨)。
    private func fieldLabel(_ title: String) -> some View {
        Text(title)
            .font(BaziFont.caption(size: 10.5))
            .tracking(3)
            .foregroundStyle(BaziTheme.inkMuted)
    }
}
