import SwiftUI

// MARK: - 错误(S10)

/// 补时辰链路错误。errorDescription = 用户可见人话文案(2026-08-16 ErrorCode 清理
/// 口径:技术细节不进 UI);hash 等细节留 associated value,由调用点 AppLogger 记录。
enum AddHourError: Error, LocalizedError {
    /// 触点目标命盘存档缺失(触点状态错乱;上层不应打开 sheet)
    case targetSnapshotMissing(contentHash: String)
    /// 老快照 cityTimezone nil / 非法(S03 之前)——时辰未知盘不可能早于 S03,
    /// 出现即数据损坏,不用设备时区静默兜底
    case timezoneMissing(contentHash: String)
    /// 出生日期 + 新时辰按出生地钟面合成失败(防御性,理论不可达)
    case combineFailed(contentHash: String)
    /// 重算响应 hash 与老盘相同(补时辰未生效 / 后端归一异常)——显式报错,
    /// 不静默接受「假闭环」(付费墙/判据都不会翻转)
    case hashNotChanged(contentHash: String)

    var errorDescription: String? {
        switch self {
        case .targetSnapshotMissing, .timezoneMissing:
            return L10n.AddHour.errorRebuild
        case .combineFailed, .hashNotChanged:
            return L10n.AddHour.errorSubmit
        }
    }
}

// MARK: - ViewModel

/// 补时辰 sheet 的 VM(S10,D7 补时辰升级闭环的单一入口组件)。
///
/// **编辑场景隔离**(生肖决策 Q20:本入口只管补时辰):不重填姓名/性别/地点/日期,
/// 全部从老盘存档原样带过;补的是**确定时辰** → `late_night` 作废清空(D3 二值问题
/// 只为日柱歧义判断,时辰确定后无意义)。提交 = 「原出生日期 + 新时辰 + 原
/// gender/place」重算 → **新 content_hash 新命盘,老三柱盘归档保留**(内容寻址,
/// ChartSnapshot 不删即归档;缓存按新 hash 自然重建 → 付费墙/每日运势判据随
/// payload `hour_known=true` 自然翻转,S07/S11 零额外改动)。
///
/// **link 语义(替换,2026-10-17 拍板)**:老盘有 UserSnapshotLink(命主 / Profile
/// 新建的他人盘)→ 新盘按**原 alias** 写 link 且**删老盘 link**(名字不丢,
/// 「妈妈」还是「妈妈」;旧版本盘不降级进「我的」名册);老盘无 link(合盘临时人
/// 隐式落地的盘)→ 新盘同样不建(D6 红线「临时人不建 link」)。
///
/// **他人盘**:同一入口同样适用于合盘 roster 里的他人命盘;重算后
/// `CompatibilityRosterPersistence.remapHash` 把名单 hash 换新,对级关系自然重算。
@Observable
@MainActor
final class AddHourViewModel {

    enum Phase: Equatable {
        case idle
        case submitting
        case failed(String)
    }

    // MARK: 依赖与目标

    let snapshot: ChartSnapshot
    private let orchestrator: DeepAnalysisOrchestrator
    private let chartStore: ChartSnapshotStore
    private let linkStore: UserSnapshotLinkStore
    /// 替换本机命盘 + 上报云端(TASK-32.7):补时辰换盘走共用例程,旧盘解读删除、云端下云。
    private let replacement: any ChartReplacementReporting

    /// 出生城市时区(老盘存档;make 时已校验非 nil)。wheel/快捷选表盘 = 出生城市
    /// 钟面(WYSIWYG,与 BirthFormView 同语义),换算责任在后端 zoneinfo。
    let placeTimeZone: TimeZone

    // MARK: 状态

    private(set) var phase: Phase = .idle

    /// 时刻绑定(wheel + 时辰快捷选共用;只取钟面时分,与 BirthFormView.birthTime 同语义)。
    var birthTime: Date = DeepAnalysisViewModel.defaultBirthTimeAnchor

    /// 时刻是否被用户显式选择(2026-09-23 镜像 DeepAnalysisViewModel 时刻去默认值):
    /// false = 未碰 wheel/时辰格的初始态,submit 拦「请选择出生时刻」——锚点只是
    /// 表盘位置非值,不静默按锚点钟面重算成错时柱。wheel 拨动/时辰格置 true;
    /// 「我确实不知道」静默态不受影响(CTA 变「完成」只 dismiss 不重算)。
    /// 与 BirthFormView 时刻 sheet 的差异(2026-12-19):那边头部有「确定」,点确定
    /// = 确认表盘当前值;本 sheet 没有这一步,CTA 直接触发重算,所以**不设**
    /// 「确定即确认」——不拨就是不选(否则一打开就点保存会按锚点 12:00 重算出错时柱)。
    var birthTimePicked = false

    /// 「我确实不知道」静默态(D7 永久无时辰用户):初始自老盘 payload;toggle 即
    /// **写穿存档**(开启 → 三触点降静默;关闭 → 提示恢复)。静默是尊重不是惩罚。
    private(set) var hourUnknownAccepted: Bool

    /// 老盘 link 的展示别名(sheet 标题「为「妈妈」补充出生时辰」);nil = 老盘无
    /// link(临时人)→ 标题退普通版,且提交后不建 link。
    let displayAlias: String?
    /// 只用来显示标题的称呼(TASK-49.4:正在看的别人的盘没有 link,`displayAlias` 为 nil,
    /// 标题仍要写「为「妈妈」补充出生时辰」)。**绝不参与 link / 替换**——把它传给
    /// `displayAlias` 就会给别人建 link。
    let titleAlias: String?

    private init(
        snapshot: ChartSnapshot,
        placeTimeZone: TimeZone,
        displayAlias: String?,
        titleAlias: String?,
        hourUnknownAccepted: Bool,
        orchestrator: DeepAnalysisOrchestrator,
        chartStore: ChartSnapshotStore,
        linkStore: UserSnapshotLinkStore,
        replacement: any ChartReplacementReporting
    ) {
        self.snapshot = snapshot
        self.placeTimeZone = placeTimeZone
        self.displayAlias = displayAlias
        self.titleAlias = titleAlias
        self.hourUnknownAccepted = hourUnknownAccepted
        self.orchestrator = orchestrator
        self.chartStore = chartStore
        self.linkStore = linkStore
        self.replacement = replacement
    }

    /// 四触点共用工厂:按老盘 hash 装配(存档缺失 / payload 损坏 / 时区缺失 →
    /// 显式 throw,宿主 catch 后人话报错,不静默不打开空 sheet)。
    static func make(
        snapshotHash: String,
        orchestrator: DeepAnalysisOrchestrator,
        chartStore: ChartSnapshotStore,
        linkStore: UserSnapshotLinkStore,
        replacement: any ChartReplacementReporting,
        titleAlias: String? = nil
    ) throws -> AddHourViewModel {
        guard let snapshot = try chartStore.get(contentHash: snapshotHash) else {
            throw AddHourError.targetSnapshotMissing(contentHash: snapshotHash)
        }
        let payload = try chartStore.decodeResponse(from: snapshot)
        guard let tzName = snapshot.cityTimezone, let tz = TimeZone(identifier: tzName) else {
            throw AddHourError.timezoneMissing(contentHash: snapshotHash)
        }
        let alias = try linkStore.findAlias(snapshotHash: snapshotHash)
        return AddHourViewModel(
            snapshot: snapshot,
            placeTimeZone: tz,
            displayAlias: alias,
            titleAlias: alias == nil ? titleAlias : nil,
            hourUnknownAccepted: payload.isHourSilenced,
            orchestrator: orchestrator,
            chartStore: chartStore,
            linkStore: linkStore,
            replacement: replacement
        )
    }

    /// 出生地时区 Calendar(wheel / 时辰快捷选挂它)。
    var placeCalendar: Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = placeTimeZone
        return calendar
    }

    // MARK: - 时辰快捷选(与 BirthFormView 同语义:写时刻绑定,中点小时)

    func setShichenHour(_ hour: Int) {
        if let newTime = placeCalendar.date(
            bySettingHour: hour,
            minute: 0,
            second: 0,
            of: birthTime
        ) {
            birthTime = newTime
            birthTimePicked = true
        }
    }

    // MARK: - 静默态(D7「我确实不知道」)

    /// 静默态开关,toggle 即写穿老盘 payload(开/关都立即落档;消费方每次现读
    /// payload,无需通知)。写失败 → phase 显式报错,不吞不留 UI 假状态。
    func setHourUnknownAccepted(_ accepted: Bool) {
        do {
            try chartStore.setHourUnknownAccepted(
                contentHash: snapshot.contentHash,
                accepted: accepted
            )
            hourUnknownAccepted = accepted
            // 成功的模式切换清旧失败文案(门控拦「请选择出生时刻」后用户转投
            // 「不知道」,旧错误悬在「完成」CTA 上方自相矛盾);只清 .failed,
            // 不动在飞 .submitting(避免 mid-submit 解除 CTA loading)
            if case .failed = phase { phase = .idle }
        } catch {
            AppLogger.persistence.error(
                "op=addHour.setHourUnknownAccepted failed hash=\(self.snapshot.contentHash, privacy: .public) accepted=\(accepted, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed(L10n.AddHour.errorSilenceSave)
        }
    }

    // MARK: - 提交(hash 重建闭环)

    /// 重建请求 → 重算 → 断言新 hash → 替换本机命盘(共用例程 `ChartReplacementService`,
    /// TASK-32.7:link 改到新盘(有则原 alias / 无则不建)→ 名单 / M4·M5 输入 remap →
    /// 删旧盘解读)→ 上报云端。返回新响应(nil = 失败,phase 已置 .failed 人话文案)。
    @discardableResult
    func submit() async -> BaziResponse? {
        // 时刻去默认值(镜像 DeepAnalysisViewModel.validateForm):未显式选择不重算,
        // phase 显式置人话文案(错误显式传播,不静默用锚点钟面)
        guard birthTimePicked else {
            phase = .failed(L10n.BirthForm.errorTimeRequired)
            return nil
        }
        phase = .submitting
        do {
            let calendar = placeCalendar
            let request = try snapshot.addHourRequest(
                hour: calendar.component(.hour, from: birthTime),
                minute: calendar.component(.minute, from: birthTime)
            )
            let response = try await orchestrator.runAddHourRecalculation(request: request)
            // 闭环断言:补时辰后 content_hash 必须变(出生时间精确到分钟参与 hash,
            // TASK-32.3 / D1)。同 hash = 补时辰没生效(归一 / 契约异常),显式报错不假闭环。
            guard response.contentHash != snapshot.contentHash else {
                throw AddHourError.hashNotChanged(contentHash: snapshot.contentHash)
            }
            // 替换本机命盘(TASK-32.7,共用例程 ChartReplacementService):关联改到新盘
            // (仅老盘有 link 时,alias 继承;临时人不建)→ 名单 / M4·M5 输入 remap →
            // 删旧盘的本机解读(拍板「改绑 · 旧解读」)→ 旧快照保留为未关联状态。
            // 与此前内联写法的差异:link 改写失败由「只记日志」改为显式失败(旧盘
            // 仍被关联着就上报云端,会让还在用的旧盘从云端消失,所以失败不报到云端);
            // roster / 输入 remap 不 throw(各自记日志,与之前一致)。
            // 失败时用户只看人话(SwiftData 错误是代码性信息,不进用户 UI,2026-08-16),
            // 详情进日志;盘已落库,再按一次 CTA 重算得同一 hash、例程幂等,自愈。
            do {
                try replacement.chartReplacement.replaceLocally(
                    oldHash: snapshot.contentHash,
                    newHash: response.contentHash,
                    alias: displayAlias
                )
            } catch {
                AppLogger.app.error(
                    "op=addHour.replaceLocally.failed oldHash=\(self.snapshot.contentHash, privacy: .public) newHash=\(response.contentHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
                phase = .failed(L10n.AddHour.errorSubmit)
                return nil
            }
            // 上报云端放后台(登录:先 push 新盘,再让旧盘下云;失败或未登录 → 待上报
            // 队列,下次 pull / push 前补报)。替换记录在本机替换成功之后才入队,
            // 换盘的完成反馈不等这两次网络请求。hash 先取成值再进 Task:不在后台
            // 任务里碰 SwiftData 模型实例(调用方释放容器后再读会崩)
            let replacedHash = snapshot.contentHash
            let replacementHash = response.contentHash
            Task {
                await replacement.reportReplacement(
                    oldHash: replacedHash, newHash: replacementHash)
            }
            AppLogger.app.info(
                "op=addHour.submit ok oldHash=\(self.snapshot.contentHash, privacy: .public) newHash=\(response.contentHash, privacy: .public) hasLink=\(self.displayAlias != nil, privacy: .public)"
            )
            phase = .idle
            return response
        } catch {
            AppLogger.app.error(
                "op=addHour.submit failed oldHash=\(self.snapshot.contentHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed((error as? LocalizedError)?.errorDescription ?? L10n.AddHour.errorSubmit)
            return nil
        }
    }
}

// MARK: - Identifiable(sheet(item:) 装配用;老盘 hash 即身份)

extension AddHourViewModel: Identifiable {
    var id: String { snapshot.contentHash }
}

// MARK: - Sheet 视图

/// 补时辰 sheet(单一入口组件,D7 四触点全部指向这里)。
///
/// 只含时辰输入(wheel + 时辰快捷选,控件形态复用 BirthFormView 的时刻语言)+
/// 「我确实不知道」静默态确认。不重填姓名/性别/地点(编辑场景隔离,Q20)。
/// 顶部展示老盘锚点(别名 + 出生日期 + 出生地)让用户确认补的是哪张盘。
struct AddHourSheet: View {
    @Bindable var vm: AddHourViewModel
    /// 关闭(sheet dismiss;取消按钮与重算成功后都走这里,宿主在 onDismiss 统一刷新)。
    let onCancel: () -> Void
    /// 重算成功(新盘已存档 + link 已补写 + roster 已 remap;新响应透传给宿主,
    /// onboarding 生肖屏翻转完整 reveal 用)。
    let onRecalculated: (BaziResponse) -> Void
    /// TASK-36.2:这一对缺的是谁的时辰。`.partnerMissing`(对方的盘缺、自己有)时多一行
    /// 「不知道 TA 的时辰？发消息问 TA」(TASK-38.6 起放在时刻区与「我确实不知道」之间,
    /// 时刻区收起时也显示)。nil = 不显示——深度解析 / 「我的」页调用处不改;自己缺时辰
    /// 也不显示(该问的是家里人,不是 TA)。
    var hourGap: PairHourGap? = nil

    /// 「发消息问 TA」显不显示(TASK-38.6,纯函数,视图与单测共用)。
    ///
    /// 只看 `hourGap == .partnerMissing`;**不看** `hourUnknownAccepted`——点了「我确实
    /// 不知道」、或打开一张以前就标过「不知道」的对方命盘,正是最需要问对方的人,这一行
    /// 不能跟着时刻区一起收起。参数收进来只为把「不看它」写进契约(单测钉四种组合)。
    static func showsAskPartnerRow(hourGap: PairHourGap?, hourUnknownAccepted: Bool) -> Bool {
        hourGap == .partnerMissing
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: BaziTheme.Spacing.lg) {
                header
                anchorRow
                    .riseIn(delay: 0.10)
                if !vm.hourUnknownAccepted {
                    timeSection
                        .riseIn(delay: 0.18)
                }
                if Self.showsAskPartnerRow(hourGap: hourGap, hourUnknownAccepted: vm.hourUnknownAccepted) {
                    askPartnerRow
                        // 落在场内其他区块的入场序列里(时刻区 0.18 / 「我确实不知道」0.26)
                        .riseIn(delay: 0.22)
                }
                giveUpSection
                    .riseIn(delay: 0.26)

                if case .failed(let message) = vm.phase {
                    Text("• \(message)")
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.destructive)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }

                PrimaryCTAButton(
                    title: vm.hourUnknownAccepted ? L10n.AddHour.doneCta : L10n.AddHour.cta,
                    loadingTitle: L10n.AddHour.ctaLoading,
                    isLoading: vm.phase == .submitting,
                    action: submitOrDismiss
                )
                .padding(.top, BaziTheme.Spacing.md)
            }
            .padding(.horizontal, BaziTheme.Spacing.xxl)
            .padding(.vertical, BaziTheme.Spacing.lg)
        }
        .background(BaziTheme.cardSurface)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .animation(.easeOut(duration: 0.25), value: vm.hourUnknownAccepted)
    }

    // MARK: - 章头

    private var header: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            Text(vm.displayAlias.map { L10n.AddHour.forAlias($0) }
                    ?? vm.titleAlias.map { L10n.AddHour.forAlias($0) }
                    ?? L10n.AddHour.title)
                .font(BaziFont.display(size: 20))
                .tracking(2)
                .foregroundStyle(BaziTheme.ink)
            Text(L10n.AddHour.subtitle)
                .font(BaziFont.caption(size: 11))
                .tracking(1)
                .foregroundStyle(BaziTheme.inkMuted)
        }
    }

    /// 老盘锚点行:出生日期 · 出生地(只读;让用户确认补的是哪张盘,不提供编辑)。
    private var anchorRow: some View {
        HStack(spacing: 10) {
            Text(anchorText)
                .font(BaziFont.numeric(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
            Spacer()
        }
        .padding(.bottom, 9)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(alignment: .bottom) {
            Rectangle().fill(BaziTheme.hairline).frame(height: 1)
        }
    }

    /// 锚点串:「1990-02-04 · 北京」(出生城市钟面日期;无城市名 → 只日期)。
    /// T5 注:此处可用 birthSolarTime——本 sheet 只服务时辰未知盘,其
    /// birthSolarTime 是 12:00 占位钟面(日期即用户输入的原值),不是
    /// 真太阳时校正值,不存在「校正推过午夜差一天」问题;不换 wallBirthDateText。
    private var anchorText: String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd"
        formatter.timeZone = vm.placeTimeZone
        let date = formatter.string(from: vm.snapshot.birthSolarTime)
        if let city = BirthPlaceName.display(
            placeName: vm.snapshot.cityName, geonameId: vm.snapshot.archivedGeonameId) {
            return "\(date) · \(city)"
        }
        return date
    }

    // MARK: - 时辰输入(wheel + 快捷选,BirthFormView 同款形态)

    private var timeSection: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.md) {
            fieldLabel(L10n.BirthForm.birthTimeLabel)
            DatePicker(
                "",
                selection: timePickerBinding,
                displayedComponents: [.hourAndMinute]
            )
            .datePickerStyle(.wheel)
            .labelsHidden()
            // WYSIWYG:表盘按出生城市时区(换算责任在后端 zoneinfo)
            .environment(\.calendar, vm.placeCalendar)
            // 去预填感(文案沿用 2026-09-19 的 dateUnselectedHint;主表单日期弹层
            // 2026-12-19 起点确定即确认表盘所见,已不再显示它;本页没有「确定」步,
            // 不拨就是不选,故保留):系统 wheel 无法空白表盘,锚点只是位置非值——
            // 本 sheet 无表单行可显灰占位,未拨动/未点圆格时在表盘下明示「未选择」,
            // 否则 wheel 形似已选值,用户直到提交才被拦截文案兜头(主表单 a50d13e
            // 已修的预填感在此复发)。
            if !vm.birthTimePicked {
                Text(L10n.BirthForm.dateUnselectedHint)
                    .font(BaziFont.caption(size: 10))
                    .tracking(AppLanguage.current.isChinese ? 1 : 0)
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }

            fieldLabel(L10n.BirthForm.hourQuickPickLabel)
            shichenGrid
        }
    }

    /// 「不知道 TA 的时辰？发消息问 TA」(TASK-36.2):对方缺时辰时,发一段不带链接的
    /// 文字去问;按钮样式与补时辰 CTA 相同(hairline capsule)。显不显示走
    /// `showsAskPartnerRow(hourGap:hourUnknownAccepted:)`。
    private var askPartnerRow: some View {
        HStack(alignment: .center, spacing: BaziTheme.Spacing.sm) {
            Text(L10n.PairCard.askPrompt)
                .font(BaziFont.caption(size: 12))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMuted)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: BaziTheme.Spacing.sm)
            PartnerHourAskLink()
        }
        .padding(.top, BaziTheme.Spacing.sm)
    }

    /// 时刻 wheel 桥:拨动即写回并置 `birthTimePicked`(2026-09-23 镜像
    /// BirthFormView 时刻去默认值——系统 wheel 无法空白表盘,锚点只是位置非值,
    /// 用户拨过才算选,否则 submit 拦截;本 sheet 无「确定即确认」,差异见
    /// `birthTimePicked` 注释)。
    private var timePickerBinding: Binding<Date> {
        Binding(
            get: { vm.birthTime },
            set: { newValue in
                vm.birthTime = newValue
                vm.birthTimePicked = true
            }
        )
    }

    /// 12 时辰快捷选(圆圈选中态,BirthFormView.shichenGrid 同款;
    /// 选中值取时辰中点小时,23 归子时跨日规则由后端 setSect(1) 契约承接)。
    /// 显示名走 ShichenDisplay(2026-09-23:EN 显拼音+时段小字,不再裸显地支字;
    /// 与 BirthFormView 圆格同款,EN 用户可把拼音映射到钟点)。
    private var shichenGrid: some View {
        // 未选态不显锚点选中圈(与 wheel 下「未选择」提示同语义:锚点只是表盘
        // 位置非值,圆格按锚点朱红高亮 = 谎报已选,用户直提才被拦自相矛盾)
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
                    // 44 宽:与 BirthFormView 圆格统一(该处在 xl padding 的时刻 sheet
                    // 内 375pt 有 311pt,6×44+40=304 恰容);本 sheet 主体 xxl(48×2)
                    // padding 下 375pt 内容区仅 279pt<304,单元格 (279-40)/6≈40pt,
                    // 44pt 内容居中每侧溢出 ~2pt(圆间视觉间隙收窄至 ~4pt,不裁切;
                    // 44 为本 sheet 既有几何,48 会溢出加剧)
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

    /// 12 时辰中点小时(与 BirthFormView.shichenHours 同值,测试钉死;显示名走
    /// ShichenDisplay 单一事实源,本表只管 hour 映射,不存名字防漂移)。
    static let shichenHours: [Int] = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]

    /// 从 birthTime 反推当前时辰中点小时(奇数 hour 向下取偶;23 归子时)。
    private func currentShichenHour() -> Int {
        let hour = vm.placeCalendar.component(.hour, from: vm.birthTime)
        if hour == 23 { return 0 }
        return (hour / 2) * 2
    }

    // MARK: - 「我确实不知道」静默态(D7)

    /// checkbox 形态(hairline 空圈 → 选中墨点;原 BirthFormView.hourUnknownToggle
    /// 同款,该表单入口 2026-09-23 合并进时刻 sheet 后仅此处在用);
    /// toggle 即写穿存档(开 → 三触点降静默;关 → 提示恢复)。
    private var giveUpSection: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            Button {
                HapticEngine.light()
                vm.setHourUnknownAccepted(!vm.hourUnknownAccepted)
            } label: {
                HStack(spacing: 10) {
                    ZStack {
                        Circle()
                            .stroke(BaziTheme.hairline, lineWidth: 1)
                        if vm.hourUnknownAccepted {
                            Circle()
                                .fill(BaziTheme.ink)
                                .frame(width: 8, height: 8)
                        }
                    }
                    .frame(width: 18, height: 18)
                    Text(L10n.AddHour.giveUpToggle)
                        .font(BaziFont.body(size: 14))
                        .foregroundStyle(vm.hourUnknownAccepted ? BaziTheme.ink : BaziTheme.inkMuted)
                    Spacer()
                }
            }
            .buttonStyle(.plain)
            .accessibilityLabel(L10n.AddHour.giveUpToggle)
            .accessibilityAddTraits(vm.hourUnknownAccepted ? [.isSelected] : [])

            Text(L10n.AddHour.giveUpHint)
                .font(BaziFont.caption(size: 10))
                .tracking(1)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
    }

    // MARK: - 提交

    /// 静默态开启时 CTA = 完成(无重算可做);否则 = 保存并重算。
    private func submitOrDismiss() {
        guard !vm.hourUnknownAccepted else {
            onCancel()
            return
        }
        Task { @MainActor in
            if let newResponse = await vm.submit() {
                onRecalculated(newResponse)
                onCancel()
            }
        }
    }

    /// 字段 Micro 标签(BirthFormView.fieldLabel 同款形态)。
    private func fieldLabel(_ title: String) -> some View {
        Text(title)
            .font(BaziFont.caption(size: 10.5))
            .tracking(3)
            .foregroundStyle(BaziTheme.inkMuted)
    }
}
