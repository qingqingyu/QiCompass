import SwiftUI

/// 顶上一行(TASK-49.2,规格见任务书 1.5):深度页 / 今日页共用。
/// 看别人:左边「正在看 · 妈妈的命盘」,右边带下划线的「换回我的盘」;看自己:只有一行灰字。
/// 高至少 44,左右边距 28,14pt,下面一条 hairline;按钮可点区域高 44。只占一行——
/// 名字太长截断名字,按钮不许被挤没。背景用页面自己的底色(`surface`)并向上铺到状态栏。
struct ViewedChartStrip: View {
    let current: CurrentChart
    let surface: Color
    let onBack: () -> Void

    var body: some View {
        HStack(alignment: .center, spacing: BaziTheme.Spacing.cmd) {
            Text(label)
                .font(BaziFont.body(size: 14))
                .foregroundStyle(BaziTheme.inkMuted)
                .lineLimit(1)
                .truncationMode(.tail)
            Spacer(minLength: 0)
            if current.otherAlias != nil {
                Button(action: onBack) {
                    Text(L10n.Viewing.back)
                        .font(BaziFont.body(size: 14))
                        .foregroundStyle(BaziTheme.ink)
                        .underline()
                        .frame(minHeight: 44)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .fixedSize(horizontal: true, vertical: false)
                .accessibilityLabel(L10n.Viewing.back)
            }
        }
        .padding(.horizontal, BaziTheme.Spacing.page)
        .frame(minHeight: 44)
        .background(surface.ignoresSafeArea(edges: .top))
        .overlay(alignment: .bottom) {
            Rectangle().fill(BaziTheme.hairline).frame(height: 0.5)
        }
        .accessibilityElement(children: .contain)
    }

    private var label: String {
        if let alias = current.otherAlias {
            return L10n.Viewing.stripOther(alias)
        }
        return L10n.Viewing.stripOwn
    }
}
