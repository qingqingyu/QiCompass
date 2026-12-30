import SwiftUI

/// 提交前的确认页(引导流程用)。
///
/// 为什么要有:新用户首次排盘输错只能「重置命盘」全部重来(生肖设计决策 Q20),提交前逐条核对
/// 一遍代价小得多。表单先过校验再弹本页(`DeepAnalysisViewModel.checkForm`),各行都有值;
/// 「—」只是防御性占位。
///
/// 授权复选框与主按钮必须同屏(合规:先见披露再同意)。常见机型整页放得下;小屏放不下时只有
/// 上半的核对部分滚动,授权与按钮固定在底部。
struct BirthInfoConfirmSheet: View {
    @Bindable var vm: DeepAnalysisViewModel
    let onConfirm: () -> Void
    let onCancel: () -> Void

    /// T12(D4=B 拍板:必勾复选框):未勾选时主按钮置灰。
    @State private var consentChecked = false
    @State private var showPrivacySheet = false

    private var isChinese: Bool { AppLanguage.current.isChinese }

    var body: some View {
        ViewThatFits(in: .vertical) {
            VStack(alignment: .leading, spacing: 0) {
                details
                consent
                    .padding(.top, 28)
                Spacer(minLength: BaziTheme.Spacing.md)
                actions
            }
            ScrollView {
                details
                    .padding(.bottom, BaziTheme.Spacing.lg)
            }
            .safeAreaInset(edge: .bottom, spacing: 0) {
                VStack(alignment: .leading, spacing: BaziTheme.Spacing.md) {
                    consent
                    actions
                }
                .padding(.top, BaziTheme.Spacing.cmd)
                .background(BaziTheme.paper)
            }
        }
        .sheet(isPresented: $showPrivacySheet) {
            PrivacyInfoSheet()
        }
        .onAppear {
            // 规则 1:用户主动触发的入口日志(便于排查"sheet 没弹 / 反复弹")
            AppLogger.app.info("BirthInfoConfirmSheet.shown birth=\(vm.birthDateText() ?? "nil") time=\(vm.confirmBirthTimeText, privacy: .public) gender=\(vm.gender ?? "nil", privacy: .public) place=\(vm.selectedPlace?.displayLabel ?? "nil", privacy: .public)")
            if timeZoneText == nil {
                AppLogger.app.warning(
                    "op=birthConfirm.tzRow missing_timezone_or_date place=\(vm.selectedPlace?.displayLabel ?? "nil", privacy: .public)")
            }
        }
    }

    // MARK: - 核对部分

    private var details: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("确认出生信息")
                .font(BaziFont.display(size: isChinese ? 30 : 28, weight: .semibold))
                .tracking(isChinese ? 0 : -0.5)
                .foregroundStyle(BaziTheme.ink)
                .lineLimit(1)
                .minimumScaleFactor(0.75)
                .accessibilityAddTraits(.isHeader)

            VStack(spacing: 0) {
                hairline
                ForEach(rows, id: \.label) { row in
                    infoRow(row)
                    hairline
                }
            }
            .padding(.top, 20)

            // T4(2026-11-22 竞品差评对照):真太阳时预告——第一次看到排盘时间与输入不同前先
            // 铺认知。时辰未知没有时刻可换算,不显示
            if vm.hourKnown {
                solarNote
                    .padding(.top, BaziTheme.Spacing.md)
            }
        }
        .padding(.top, 44)
        .padding(.horizontal, BaziTheme.Spacing.page)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private struct Row {
        let label: String
        let value: String
    }

    private var rows: [Row] {
        var rows = [
            Row(label: L10n.BirthForm.birthDateLabel, value: vm.birthDateText() ?? "—"),
            // 时辰未知明示「未知(半夜:是/否/不确定)」,防误提交(S04)
            Row(label: L10n.BirthForm.birthTimeLabel, value: vm.confirmBirthTimeText),
            Row(label: L10n.BirthForm.birthplaceLabel, value: vm.selectedPlace?.displayLabel ?? "—"),
        ]
        if let timeZoneText {
            rows.append(Row(label: L10n.BirthForm.tzLabel, value: timeZoneText))
        }
        rows.append(Row(label: L10n.BirthForm.genderLabel, value: genderText))
        return rows
    }

    /// T15(2026-11-23):出生当时的 UTC 偏移与夏令时 / 标准时间(时辰未知只写偏移:12:00 占位
    /// 不足以断定是不是夏令时)。取不到时区 → nil,整行不显示,不猜设备时区。
    private var timeZoneText: String? {
        guard let name = BirthPlaceResolver.effectiveTimezoneName(vm.selectedPlace),
              let timeZone = TimeZone(identifier: name),
              let date = vm.combinedBirthDateForDisplay
        else { return nil }
        return DeepAnalysisViewModel.localTimeRuleText(
            date: date, timeZone: timeZone, hourKnown: vm.hourKnown)
    }

    private var genderText: String {
        switch vm.gender {
        case "male": return L10n.BirthForm.genderMale
        case "female": return L10n.BirthForm.genderFemale
        default: return "—"
        }
    }

    private func infoRow(_ row: Row) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 0) {
            Text(row.label)
                .font(BaziFont.body(size: isChinese ? 14.5 : 13.5))
                .foregroundStyle(BaziTheme.inkMuted)
                .frame(width: 112, alignment: .leading)
            Text(row.value)
                .font(BaziFont.label(size: isChinese ? 17 : 15.5))
                .foregroundStyle(BaziTheme.ink)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.vertical, 10)
        .frame(minHeight: 52)
        .accessibilityElement(children: .combine)
    }

    private var hairline: some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(height: 1)
    }

    /// 点名换算哪个时刻、按哪座城市。英文前半句加粗;宋体只有一档字重,中文靠墨色深浅分主次。
    private var solarNote: some View {
        let lead = Text(L10n.BirthForm.confirmSolarLead(
            time: vm.birthTimeText(),
            place: vm.selectedPlace?.nameInSentence ?? L10n.CitySearch.placeInSentence))
            .foregroundStyle(BaziTheme.ink)
        let rest = Text(L10n.BirthForm.confirmSolarRest)
            .foregroundStyle(BaziTheme.ink.opacity(0.78))
        return (isChinese ? lead + rest : lead.fontWeight(.semibold) + Text(verbatim: " ") + rest)
            .font(BaziFont.body(size: isChinese ? 14 : 13.5))
            .lineSpacing(isChinese ? 1 : 4)
            .fixedSize(horizontal: false, vertical: true)
    }

    // MARK: - 授权与按钮

    /// T12(2026-11-23,D4=B 拍板):AI 数据授权(与老用户补授权 sheet 共用 `DataConsentBlock`)。
    /// Apple 5.1.2(i):交第三方 AI 前明确披露 + 明确许可。
    private var consent: some View {
        DataConsentBlock(isOn: $consentChecked) {
            showPrivacySheet = true
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
    }

    private var actions: some View {
        VStack(spacing: BaziTheme.Spacing.xs) {
            PrimaryCTAButton(
                title: String(localized: "确认排盘"),
                loadingTitle: L10n.BirthForm.ctaLoading,
                isLoading: false,
                isEnabled: consentChecked,
                isLarge: true,
                action: {
                    // 先写同意记录再排盘
                    DataConsent.recordConsent()
                    onConfirm()
                }
            )
            Button(action: onCancel) {
                Text("返回修改")
                    .font(BaziFont.label(size: isChinese ? 16 : 15))
                    .foregroundStyle(BaziTheme.ink)
                    .frame(maxWidth: .infinity, minHeight: 44)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("回到表单修改出生信息")
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
        .padding(.bottom, BaziTheme.Spacing.xs)
    }
}
