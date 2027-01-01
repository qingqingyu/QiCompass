import SwiftUI

/// 换盘时的购买转移确认框(TASK-32.8;`RebindConfirmationModel` 的唯一视图)。
///
/// 「修改出生信息」与「修改合盘对方」共用:逐项写明每笔购买的去向(可转 / 可改回 /
/// 已转过不能再转 / 无法转移),两句话说明规则(每笔只能转一次、转错可改回一次;确认后旧
/// 解读删除)。有可转的项时按钮写「确认转移」,没有时只写「确认」。
/// 提交中不许关(避免「服务端已写、本机没落地」的半途离场——那条路由待完成记录兜底,
/// 但能不触发就不触发)。
///
/// TASK-49.4(三个可选参数,默认值 = 现状,合盘修改对方不传):没有购买时不显示引导句和
/// 清单(标题 `titleWhenEmpty`,如「确认更正」);主按钮可换成 `confirmTitle`(「是我填错了,
/// 转移」);`onNotAMistake` 非 nil 时主按钮下面多一颗描边按钮「不是填错,我想看别人的盘」——
/// **只在更正自己的盘时传**,主按钮按下去以后(`commitAttempted`)不再显示。
struct RebindConfirmSheet: View {
    @Bindable var model: RebindConfirmationModel
    /// 用户确认:宿主负责「提交(如服务端还没定)+ 本机收尾 + 关闭」;本机收尾失败时
    /// 宿主调 `model.fail(_:)`,确认框留在原地可重试。
    let onConfirm: () async -> Void
    /// 用户取消:宿主负责收尾(核实 / 丢弃新盘 / 还原名单),完成后自行关闭。
    let onCancel: () async -> Void
    /// 没有购买时的标题(nil = 恒「转移已购内容」)。
    var titleWhenEmpty: String? = nil
    /// 有可转的项时主按钮的文案(nil = 现状「确认转移」)。
    var confirmTitle: String? = nil
    /// 「不是填错,我想看别人的盘」(nil = 不显示)。
    var onNotAMistake: (() async -> Void)? = nil

    /// 没有购买:引导句与清单都不显示(此前会留一段空白和一条线)。
    private var hasPurchases: Bool { !model.purchases.isEmpty }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: BaziTheme.Spacing.lg) {
                header
                    .riseIn(delay: 0.10)
                if hasPurchases {
                    purchasesSection
                        .riseIn(delay: 0.18)
                }
                rulesSection
                    .riseIn(delay: 0.26)

                if let message = model.errorMessage {
                    Text("• \(message)")
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.destructive)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }

                PrimaryCTAButton(
                    title: model.needsServer && model.committableCount > 0
                        ? (confirmTitle ?? L10n.Rebind.actionConfirm) : L10n.Rebind.actionConfirmNone,
                    loadingTitle: L10n.Rebind.committing,
                    isLoading: model.isBusy,
                    action: { Task { @MainActor in await onConfirm() } }
                )
                .padding(.top, BaziTheme.Spacing.md)
                // 描边按钮(TASK-49.4):高 52 / 1pt inkDeep / 圆角 5 / 16pt,主按钮下 10pt;
                // 请求发出后就不再显示
                if let onNotAMistake, !model.commitAttempted {
                    InkOutlinedButton(
                        title: L10n.Rebind.actionViewOther, height: 52, fontSize: 16,
                        isEnabled: !model.isBusy
                    ) {
                        Task { @MainActor in await onNotAMistake() }
                    }
                    .padding(.top, 10)
                }
                Button {
                    HapticEngine.light()
                    Task { @MainActor in await onCancel() }
                } label: {
                    Text(L10n.Common.cancel)
                        .font(BaziFont.body(size: 15))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, BaziTheme.Spacing.sm)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                // 提交在飞时不许取消(请求已发出,结果未定)
                .disabled(model.phase == .committing)
            }
            .padding(.horizontal, BaziTheme.Spacing.xxl)
            .padding(.vertical, BaziTheme.Spacing.lg)
        }
        .background(BaziTheme.cardSurface)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .interactiveDismissDisabled(true)
    }

    // MARK: - 章头

    private var header: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            Text(hasPurchases ? L10n.Rebind.title : (titleWhenEmpty ?? L10n.Rebind.title))
                .font(BaziFont.display(size: 20))
                .tracking(2)
                .foregroundStyle(BaziTheme.ink)
            // 没有购买时没有引导句(也没有「正在核对购买…」——没有要核对的)
            if hasPurchases {
                Text(model.phase == .checking ? L10n.Rebind.checking : L10n.Rebind.intro)
                    .font(BaziFont.caption(size: 11))
                    .tracking(1)
                    .foregroundStyle(BaziTheme.inkMuted)
            }
        }
    }

    // MARK: - 逐项

    private var purchasesSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(model.rows) { row in
                HStack(alignment: .firstTextBaseline) {
                    Text(moduleTitle(row.purchase.module))
                        .font(BaziFont.body(size: 14))
                        .foregroundStyle(BaziTheme.ink)
                    Spacer(minLength: BaziTheme.Spacing.md)
                    Text(statusText(row))
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .multilineTextAlignment(.trailing)
                }
                .padding(.vertical, BaziTheme.Spacing.sm)
                if row.id != model.rows.last?.id {
                    Rectangle().fill(BaziTheme.hairline).frame(height: 1)
                }
            }
        }
        .padding(.bottom, 9)
        .overlay(alignment: .bottom) {
            Rectangle().fill(BaziTheme.hairline).frame(height: 1)
        }
    }

    private func moduleTitle(_ module: String) -> String {
        module == EntitlementModule.compatibility ? L10n.Rebind.moduleCompatibility : L10n.Rebind.moduleDeep
    }

    private func statusText(_ row: RebindConfirmationModel.Row) -> String {
        if let reason = row.purchase.reason {
            return L10n.Rebind.unavailable(reason)
        }
        guard let status = row.status else { return L10n.Rebind.checking }
        return L10n.Rebind.status(status)
    }

    // MARK: - 规则两句话

    private var rulesSection: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.xs) {
            if model.needsServer {
                Text(L10n.Rebind.ruleOnce)
            }
            Text(L10n.Rebind.ruleDeleteReadings)
        }
        .font(BaziFont.caption(size: 11))
        .tracking(AppLanguage.current.isChinese ? 1 : 0)
        .foregroundStyle(BaziTheme.inkMutedSecondary)
    }
}
