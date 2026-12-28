import SwiftUI

/// 老用户 AI 数据授权补授权 sheet(T12,2026-11-23;D4=B 必勾复选框)。
///
/// 触发:RootTabView 启动时 `hasSeenOnboarding == true` 且
/// `DataConsent.isCurrent == false`(从未同意,或口径版本落后)。
/// **不可下滑关闭**(interactiveDismissDisabled):App 核心功能离不开
/// 服务器排盘,不提供「拒绝但继续用」的出口——这是任务书拍板的行为,
/// 不同意的用户只能退出 App。同意 → `DataConsent.recordConsent()` → 关闭。
/// D4=B 复选框的水墨形态(iOS 无内置 .checkbox):墨线方框,选中填焦墨 + 纸色勾;
/// 命中区含标签整行(tap 整行切换)。
struct InkCheckboxToggleStyle: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        Button {
            configuration.isOn.toggle()
        } label: {
            HStack(alignment: .top, spacing: BaziTheme.Spacing.cmd) {
                // 未勾选的方框用 45% 墨线(hairline 太淡,看不出是个可点的框)
                RoundedRectangle(cornerRadius: 2)
                    .fill(configuration.isOn ? BaziTheme.inkDeep : Color.clear)
                    .overlay(
                        RoundedRectangle(cornerRadius: 2)
                            .strokeBorder(BaziTheme.ink.opacity(configuration.isOn ? 0 : 0.45), lineWidth: 1)
                    )
                    .overlay {
                        if configuration.isOn {
                            Image(systemName: "checkmark")
                                .font(.system(size: 12, weight: .semibold))
                                .foregroundStyle(BaziTheme.onInkDeep)
                        }
                    }
                    .frame(width: 20, height: 20)
                configuration.label
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        // a11y:复选框选中语义用 .isSelected trait(VoiceOver 播报「已选择」)。
        // 不用 accessibilityValue("1"/"0")——读屏会念「一/零」非选中态;
        // 也不设 hint:label 即授权全文,自描述,hint 会让长句被读两遍。
        .accessibilityAddTraits(configuration.isOn ? .isSelected : [])
    }
}

struct DataConsentSheet: View {
    let onAgree: () -> Void

    @State private var consentChecked = false
    @State private var showPrivacySheet = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: BaziTheme.Spacing.lg) {
                Text(L10n.DataConsentCopy.sheetTitle)
                    .font(BaziFont.display(size: 20))
                    .tracking(2)
                    .foregroundStyle(BaziTheme.ink)

                Text(L10n.DataConsentCopy.body)
                    .font(BaziFont.caption(size: 13))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)

                DataConsentBlock(isOn: $consentChecked) {
                    showPrivacySheet = true
                }

                Button {
                    guard consentChecked else { return }
                    HapticEngine.medium()
                    onAgree()
                } label: {
                    Text(L10n.DataConsentCopy.agree)
                        .font(BaziFont.button())
                        .foregroundStyle(BaziTheme.onInkDeep)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, BaziTheme.Spacing.md)
                        .background(
                            consentChecked ? BaziTheme.inkDeep : BaziTheme.inkDeep.opacity(0.3),
                            in: RoundedRectangle(cornerRadius: 5))
                }
                .disabled(!consentChecked)
                .padding(.top, BaziTheme.Spacing.md)
            }
            .padding(BaziTheme.Spacing.lg)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(BaziTheme.cardSurface)
        .presentationDetents([.large])
        .interactiveDismissDisabled()
        .sheet(isPresented: $showPrivacySheet) {
            PrivacyInfoSheet()
        }
        .onAppear {
            AppLogger.app.info("DataConsentSheet.shown version=\(DataConsent.currentVersion, privacy: .public)")
        }
    }
}

/// T12(D4=B)授权块:必勾复选框 +「隐私说明」链接。
/// 确认排盘 sheet(新用户)与老用户补授权 sheet 共用——合规关键 UI 单一
/// 实现,披露文案的字体/颜色/间距改动只落一处,防两处漂移呈现不一致。
/// 隐私 sheet 的呈现由宿主持有(各 sheet 自己挂 .sheet)。
/// 链接单独一行、与正文左对齐:整段授权文字都是复选框的点击区,链接嵌在句子里会点成勾选。
struct DataConsentBlock: View {
    @Binding var isOn: Bool
    let onOpenPrivacy: () -> Void

    private var isChinese: Bool { AppLanguage.current.isChinese }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Toggle(isOn: $isOn) {
                Text(L10n.BirthForm.dataConsentText)
                    .font(BaziFont.body(size: isChinese ? 13.5 : 13))
                    .lineSpacing(isChinese ? 1 : 3)
                    .foregroundStyle(BaziTheme.ink.opacity(0.78))
                    .fixedSize(horizontal: false, vertical: true)
                    .multilineTextAlignment(.leading)
            }
            .toggleStyle(InkCheckboxToggleStyle())
            Button(action: onOpenPrivacy) {
                Text(L10n.BirthForm.privacyLink)
                    .font(BaziFont.body(size: isChinese ? 13.5 : 13))
                    .underline()
                    .foregroundStyle(BaziTheme.ink)
                    .padding(.vertical, BaziTheme.Spacing.xs)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .padding(.leading, 20 + BaziTheme.Spacing.cmd)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
