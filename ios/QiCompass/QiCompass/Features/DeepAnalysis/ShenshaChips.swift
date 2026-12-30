import SwiftUI

/// 神煞 chip 列表(DESIGN.md §Color 吉 jade / 凶 cinnabar + 方案 §一 ShenshaChips)。
///
/// 吉凶两色:吉神 jade(墨青,ElementColors.shenshaAuspicious)/ 凶煞暗朱砂(shenshaInauspicious)。
/// 空时显式 empty 状态。吉凶分类与后端 `backend/app/engine/shensha.py:AUSPICIOUS` 同步(11 吉 + 9 凶)。
struct ShenshaChips: View {
    let shensha: [ShenshaItemDTO]

    var body: some View {
        // 盘面小景 S1 卸卡:节标「神煞」移入 HairlineSection,外层卡壳移除
        VStack(alignment: .leading, spacing: 10) {
            if shensha.isEmpty {
                Text("本命盘未命中神煞")
                    .font(BaziFont.fixed(.caption))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .frame(maxWidth: .infinity, alignment: .center)
                    .padding(BaziTheme.Spacing.md)
            } else {
                LazyVGrid(
                    columns: [GridItem(.adaptive(minimum: 90), spacing: 8)],
                    spacing: 8
                ) {
                    ForEach(Array(shensha.enumerated()), id: \.offset) { _, item in
                        chip(item)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 单个神煞 chip(Capsule 留给 chip):吉 jade / 凶 暗朱砂。
    private func chip(_ item: ShenshaItemDTO) -> some View {
        let isAuspicious = ShenshaPolarity.isAuspicious(item.name)
        let color = isAuspicious ? BaziTheme.shenshaAuspicious : BaziTheme.shenshaInauspicious
        return HStack(spacing: 4) {
            // L3 术语:i18n-display-layer-handoff §3——神煞 en = 意译 + 汉字括注(chip 主标)
            // 单行不换行(2026-10-17:「天罗地网 时柱」换行比同排 chip 高,对齐问题)
            Text(BaziTerms.shenshaChipText(item.name))
                .font(BaziFont.fixed(.caption).weight(.medium))
                .lineLimit(1)
                .minimumScaleFactor(0.75)
            Text(BaziTerms.display(item.position))
                .font(BaziFont.fixed(.caption2))
                .foregroundStyle(BaziTheme.inkMuted)
                .lineLimit(1)
                .fixedSize()
        }
        .foregroundStyle(color)
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(color.opacity(0.15), in: Capsule())
        .overlay(Capsule().stroke(color.opacity(0.4), lineWidth: 0.5))
    }
}

/// 神煞吉凶分类(与后端 `SHENSHA_NAMES` / `AUSPICIOUS` 同步)。
enum ShenshaPolarity {
    private static let auspiciousSet: Set<String> = [
        "天乙贵人", "太极贵人", "文昌", "天德", "月德",
        "驿马", "桃花", "将星", "华盖", "金舆", "禄神",
    ]

    static func isAuspicious(_ name: String) -> Bool {
        auspiciousSet.contains(name)
    }
}
