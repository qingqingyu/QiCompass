import SwiftUI

/// 合盘空态:无已存档命盘 → 引导去深度解析 Tab(DESIGN.md §Color)。
///
/// 决策 D3:CTA 触发 `.switchTab` Notification,RootTabView 监听切到深度解析。
struct CompatibilityEmptyView: View {
    let onSwitchToDeepAnalysis: () -> Void

    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "person.2")
                .font(.system(size: 48))
                .foregroundStyle(BaziTheme.ink.opacity(0.4))
            Text("双人合盘")
                .font(BaziFont.fixed(.title2).weight(.semibold))
                .foregroundStyle(BaziTheme.ink)
            Text("需先在深度解析中创建命盘，才能选择 A/B 盘合盘。")
                .font(BaziFont.fixed(.subheadline))
                .foregroundStyle(BaziTheme.inkMuted)
                .multilineTextAlignment(.center)
                .padding(.horizontal)
            Button(action: onSwitchToDeepAnalysis) {
                HStack {
                    Image(systemName: "arrow.right.circle")
                    Text("去深度解析")
                }
                .font(BaziFont.fixed(.body).weight(.semibold))
                .foregroundStyle(BaziTheme.onInkDeep)
                .padding(.horizontal, 24)
                .padding(.vertical, 10)
                .background(BaziTheme.inkDeep, in: RoundedRectangle(cornerRadius: 5))
            }
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
