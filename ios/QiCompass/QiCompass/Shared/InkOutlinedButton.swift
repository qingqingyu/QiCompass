import SwiftUI

/// 描边按钮(TASK-49):1pt `inkDeep` 描边、圆角 5、无底色、整块可点。DESIGN.md 没有这
/// 一式——它介于 hairline 行与主 CTA 之间:要像按钮一样可点,但不能与浓墨主按钮抢
/// 「每页只有一个主按钮」。两处规格(任务书 1.1 / 1.4):
/// - 「我的」页「换回我的盘」:高 48、15pt、左右内边距 14,文字靠左 + 右缘 ›(`trailingChevron`)
/// - 更正确认框「不是填错,我想看别人的盘」:高 52、16pt,文字居中
/// 动效不在三式之内(DESIGN.md §Motion),不加。
struct InkOutlinedButton: View {
    let title: String
    var height: CGFloat = 48
    var fontSize: CGFloat = 15
    var isEnabled = true
    /// 文字靠左 + 右缘 ›(「我的」页那颗);默认居中。
    var trailingChevron = false
    let action: () -> Void

    var body: some View {
        Button {
            guard isEnabled else { return }
            HapticEngine.light()
            action()
        } label: {
            HStack(spacing: BaziTheme.Spacing.sm) {
                if trailingChevron {
                    Text(title)
                    Spacer(minLength: BaziTheme.Spacing.md)
                    Text("›")
                        .font(BaziFont.body(size: fontSize))
                        .foregroundStyle(BaziTheme.inkMuted)
                } else {
                    Text(title)
                }
            }
            .font(BaziFont.body(size: fontSize))
            .foregroundStyle(BaziTheme.ink)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity, minHeight: height)
            .padding(.horizontal, 14)
            .overlay(
                RoundedRectangle(cornerRadius: 5)
                    .stroke(BaziTheme.inkDeep, lineWidth: 1)
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!isEnabled)
    }
}
