import SwiftUI
import UIKit

/// 「已换回你自己的盘」底部提示(TASK-49.2):`ViewedChartPersistence.returnToOwn()` 发
/// `returnedToOwnChart` → 底部浮出,~2.6s 后淡出。样子照 `QueuedChapterHintToast`
/// (深度页那条灰字提示:cardSurface 底 + hairline 描边 + 13pt 灰墨),不用黑底;结构照
/// `ChainDoneToast`(可取消的计时、VoiceOver 播报、减弱动态效果时只淡入淡出)。
/// 纯提示:不接收点击(`allowsHitTesting(false)`),点「换回我的盘」不切页签。
struct ReturnedToOwnToast: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var isShown = false
    @State private var dismissTask: Task<Void, Never>?

    var body: some View {
        Group {
            if isShown {
                toastCard
                    .transition(
                        reduceMotion ? .opacity : .opacity.combined(with: .move(edge: .bottom))
                    )
            }
        }
        .allowsHitTesting(false)
        .onReceive(NotificationCenter.default.publisher(for: .returnedToOwnChart)) { _ in
            // 连续换回不叠队列:撤旧计时重起
            dismissTask?.cancel()
            withAnimation(.easeOut(duration: reduceMotion ? 0.3 : 0.4)) {
                isShown = true
            }
            // VoiceOver:瞬态浮层焦点不落上去,不播报盲用户就错过这次反馈
            UIAccessibility.post(notification: .announcement, argument: L10n.Viewing.toastReturned)
            dismissTask = Task { @MainActor in
                try? await Task.sleep(nanoseconds: 2_600_000_000)
                guard !Task.isCancelled else { return }
                withAnimation(.easeOut(duration: 0.3)) {
                    isShown = false
                }
            }
        }
    }

    private var toastCard: some View {
        Text(L10n.Viewing.toastReturned)
            .font(BaziFont.label(size: 13))
            .foregroundStyle(BaziTheme.inkMuted)
            .lineLimit(1)
            .minimumScaleFactor(0.9)
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(
                RoundedRectangle(cornerRadius: 5)
                    .fill(BaziTheme.cardSurface)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 5)
                    .stroke(BaziTheme.hairline, lineWidth: 0.5)
            )
            .shadow(color: BaziTheme.ink.opacity(0.10), radius: 8, y: 2)
            .padding(.bottom, 96)
    }
}
