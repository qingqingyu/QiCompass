import SwiftUI

/// 全局主 CTA 按钮(网络类操作专用)。
///
/// 视觉事实源(DESIGN.md §水墨孤本,2026-08-26 换轨):
/// - 背景:BaziTheme.inkDeep 实心(焦墨;朱红已退出 CTA,降为印章级点缀)
/// - 圆角:5pt(略大于默认 4pt,CTA 专属)
/// - 文字:BaziFont.button()(系统 Semibold)+ BaziTheme.onInkDeep(与 inkDeep 成对,暗色反转)
/// - 无尾端装饰:原 7pt 朱色菱形印点 2026-12-14 全局退役(付费墙改版 D3——初次
///   看到的人读不出意思,在付费墙价格后面还像个警示符号);朱红回到印章本身
/// - 触感:HapticEngine.medium()(Reduce Motion 兼容已在 HapticEngine 内处理)
/// - `isLarge`:引导流程(欢迎 → 填写 → 确认 → 生肖)和命盘主页的整页主按钮,高 54pt、
///   字大一档;中文走宋体加字距(18pt 起笔画够重)。其余页面用默认尺寸
///
/// isLoading 态:
/// - .disabled(true)(防重复点击,系统级拦截)
/// - 内嵌 ProgressView().tint(BaziTheme.onInkDeep)
/// - 文字换 loadingTitle
/// - opacity 0.6(视觉禁用暗示)
///
/// 设计意图:点击后按钮自身进入 loading 态(不消失、不换内容),
/// 因果链清晰:我点了 → 按钮在响应 → 等待结果。
struct PrimaryCTAButton: View {
    let title: String
    var loadingTitle: String
    let isLoading: Bool
    var isEnabled: Bool = true
    var isLarge = false
    let action: () -> Void

    private var isLargeChinese: Bool { isLarge && AppLanguage.current.isChinese }

    var body: some View {
        Button {
            guard !isLoading, isEnabled else { return }
            HapticEngine.medium()
            action()
        } label: {
            HStack(spacing: BaziTheme.Spacing.sm) {
                if isLoading {
                    ProgressView()
                        .tint(BaziTheme.onInkDeep)
                        .controlSize(.small)
                }
                Text(isLoading ? loadingTitle : title)
                    .font(isLargeChinese ? BaziFont.display(size: 18) : BaziFont.button(size: isLarge ? 17 : 16))
                    .tracking(isLargeChinese ? 3 : 0)
                    .foregroundStyle(BaziTheme.onInkDeep)
            }
            .frame(maxWidth: .infinity, minHeight: isLarge ? 54 : nil)
            .padding(.vertical, isLarge ? 0 : 14)
            .background(BaziTheme.inkDeep, in: RoundedRectangle(cornerRadius: 5))
            .opacity(isLoading || !isEnabled ? 0.6 : 1.0)
        }
        .disabled(isLoading || !isEnabled)
    }
}
