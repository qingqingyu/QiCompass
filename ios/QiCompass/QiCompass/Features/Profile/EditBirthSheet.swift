import SwiftUI

/// 「修改出生信息」sheet(TASK-32.8;「我的」页入口)。
///
/// 表单整段复用排盘表单(`BirthFormView`:字段 / 校验 / 提交同一份实现),预填当前盘的存档
/// 出生信息;不显示别名(改名有独立入口),CTA 改「保存并重排」。换盘且涉及购买时,在其上
/// 再挂 `RebindConfirmSheet`。
struct EditBirthSheet: View {
    @Bindable var vm: EditBirthViewModel
    /// 用户关闭 sheet(未提交 / 提交被确认框取消后关闭)。
    let onCancel: () -> Void
    /// 新盘与旧盘相同(只改了地名等):存档已更新,直接关闭。
    let onUnchanged: () -> Void

    var body: some View {
        // 页头固定 + 表单(`BirthFormView` 自带 ScrollView 与固定底栏,弹性撑满)+ 失败提示
        // 固定在最底——不在外面再套一层 ScrollView
        VStack(alignment: .leading, spacing: 0) {
            header
                .riseIn(delay: 0.05)
            BirthFormView(
                vm: vm.form,
                onSubmit: { Task { @MainActor in await vm.submit() } },
                showsAlias: false,
                ctaTitle: L10n.EditBirth.cta,
                surface: BaziTheme.cardSurface,
                isLoading: vm.phase == .submitting,
                // 当前盘有已购内容时「不知道出生时间」置灰(TASK-33.1)
                hourUnknownDisabledReason: vm.hourUnknownDisabledReason
            )
            if case .failed(let message) = vm.phase {
                Text("• \(message)")
                    .font(BaziFont.caption(size: 12))
                    .foregroundStyle(BaziTheme.destructive)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, BaziTheme.Spacing.page)
                    .padding(.vertical, BaziTheme.Spacing.sm)
            }
        }
        .background(BaziTheme.cardSurface)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        // 排盘在飞不许划走(半途离场 = 盘已落档却没人收尾)
        .interactiveDismissDisabled(vm.phase == .submitting)
        .sheet(item: confirmationBinding) { model in
            RebindConfirmSheet(
                model: model,
                onConfirm: { await vm.confirmReplacement() },
                onCancel: { await vm.cancelConfirmation() }
            )
        }
        .onAppear { vm.onUnchanged = onUnchanged }
    }

    /// 确认框的挂载绑定(`confirmation` 只由 VM 流程置空;SwiftUI 收起时同步清掉)。
    private var confirmationBinding: Binding<RebindConfirmationModel?> {
        Binding(
            get: { vm.confirmation },
            set: { if $0 == nil { vm.clearConfirmation() } }
        )
    }

    // MARK: - 章头

    private var header: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            HStack(alignment: .firstTextBaseline) {
                Text(L10n.EditBirth.title)
                    .font(BaziFont.display(size: 20))
                    .tracking(2)
                    .foregroundStyle(BaziTheme.ink)
                Spacer()
                Button {
                    HapticEngine.light()
                    onCancel()
                } label: {
                    Text(L10n.Common.cancel)
                        .font(BaziFont.body(size: 15))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .frame(minWidth: 44, minHeight: 36, alignment: .trailing)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(vm.phase == .submitting)
            }
            Text(L10n.EditBirth.subtitle)
                .font(BaziFont.caption(size: 11))
                .tracking(1)
                .foregroundStyle(BaziTheme.inkMuted)
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
    }
}
