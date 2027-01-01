import SwiftUI

/// 「看别人的盘」sheet(TASK-49.3;「我的」页入口)。
///
/// 结构照 `EditBirthSheet`:页头 + 复用排盘表单(`BirthFormView`:字段 / 校验 / 提交同一份
/// 实现)。表单第一项换成「怎么称呼」(必填、提示字「妈妈 / 爸爸 / 朋友」、下面两个只是把
/// 字填进去的小胶囊),其余(日期 / 时刻 / 出生地 / 性别)与排盘表单一样;CTA「开始排盘」
/// 用表单默认。失败提示固定在最底。
struct ViewOtherChartSheet: View {
    @Bindable var vm: ViewOtherChartViewModel
    /// 用户关闭 sheet(未提交 / 提交失败后关闭)。
    let onCancel: () -> Void

    var body: some View {
        // 页头固定 + 表单(`BirthFormView` 自带 ScrollView 与固定底栏)+ 失败提示固定在最底
        VStack(alignment: .leading, spacing: 0) {
            header
                .riseIn(delay: 0.05)
            BirthFormView(
                vm: vm.form,
                onSubmit: { Task { @MainActor in await vm.submit() } },
                showsAlias: true,
                ctaTitle: nil,
                surface: BaziTheme.cardSurface,
                isLoading: vm.phase == .submitting,
                aliasField: BirthFormAliasField(
                    label: L10n.ViewOther.nameLabel,
                    placeholder: L10n.ViewOther.namePlaceholder,
                    quickPicks: [L10n.ViewOther.nameMom, L10n.ViewOther.nameDad]
                )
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
        // 排盘在飞不许划走(半途离场 = 盘已落档却没切过去)
        .interactiveDismissDisabled(vm.phase == .submitting)
    }

    // MARK: - 章头

    private var header: some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            HStack(alignment: .firstTextBaseline) {
                Text(L10n.ViewOther.title)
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
            // 比修改出生信息的副题长,允许折行;字距只在中文(EN 小字加字距会挤)
            Text(L10n.ViewOther.subtitle)
                .font(BaziFont.caption(size: 11))
                .tracking(AppLanguage.current.isChinese ? 1 : 0)
                .foregroundStyle(BaziTheme.inkMuted)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
    }
}
