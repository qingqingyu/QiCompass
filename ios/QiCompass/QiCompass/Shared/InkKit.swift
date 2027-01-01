import SwiftUI

// MARK: - InkKit · 水墨孤本组件全家桶
//
// 视觉事实源:DESIGN.md §水墨孤本(Signature elements)+ docs/design-ref/shuimo/ 参考屏。
// 六件套:VText 竖排 / BrushEnsoView 与 EnsoView 墨圆 / SealStamp 朱印 / PaperGrain 纸纹 /
//         NumeralBadge 大写数字徽 / PaidTag 付费标。
// 零第三方依赖;除 BrushEnsoView 的笔触是图片外都是纯 SwiftUI。动效三式
// (ink-in / stamp / breathe)均尊重 reduce-motion。

// MARK: 竖排文字

/// 竖排文字(VStack 逐字堆叠)。
///
/// 适用 ≤20 字的标题 / 经文 / 批语 / 加载文案。标点不做字角位修正(v1 取舍:
/// 短句中标点少,竖排逐字已足够古籍感)。长文横排走常规 Text。
///
/// **英文回退(2026-08-26,DESIGN.md Decisions Log)**:拉丁字母逐字竖排不可读,
/// 短语不含 CJK 字符时自动横排 italic。
/// 品牌字(观命/干支)始终中文,不受影响。
struct VText: View {
    let phrase: String
    var size: CGFloat
    /// 字间距(pt,竖排即行进方向间距;横排回退时用作 kerning 近似)。
    var tracking: CGFloat = 6
    var color: Color = BaziTheme.ink

    var body: some View {
        if Self.containsCJK(phrase) {
            VStack(spacing: tracking) {
                ForEach(Array(phrase.enumerated()), id: \.offset) { _, char in
                    Text(String(char))
                        // brush 而非 display:EN 界面下 display 走系统衬线(无汉字),
                        // 会逐字回退成黑体;竖排恒为汉字,跨语言固定宋体(2026-12-25)
                        .font(BaziFont.brush(size: size, weight: .medium))
                        .foregroundStyle(color)
                }
            }
            .fixedSize()
            .accessibilityElement(children: .combine)
            .accessibilityLabel(phrase)
        } else {
            Text(phrase)
                .font(BaziFont.display(size: size, weight: .medium))
                .tracking(min(tracking, size * 0.18))
                .italic()
                .foregroundStyle(color)
                .multilineTextAlignment(.center)
        }
    }

    /// 是否含 CJK 表意字符(汉/扩展 A/兼容表意)。纯拉丁/数字/标点 → false 走横排。
    private static func containsCJK(_ phrase: String) -> Bool {
        phrase.unicodeScalars.contains { scalar in
            (0x4E00...0x9FFF).contains(scalar.value)
                || (0x3400...0x4DBF).contains(scalar.value)
                || (0xF900...0xFAFF).contains(scalar.value)
        }
    }
}

// MARK: 墨圆

/// 毛笔墨圆(2026-12-26):一笔写成的圆,起笔饱墨、收笔飞白。品牌指纹的大尺寸形态,
/// 开机转场 / 欢迎页 / 排盘等待页三处是同一枚,圆心都留空。
///
/// 笔触是图(`BrushEnso` / `BrushEnsoLarge`,黑色 + alpha 的 template 图,颜色由
/// `inkDeep` 给,深色自动反转)——矢量描边画不出飞白,等宽圆头的弧看着像进度条。
/// - 入场:ink-in,沿行笔方向从起笔写到收笔(遮罩 0→1 + blur 7→0,1.2s easeOut)
/// - 常驻:可选 breathe(opacity 1↔0.92,7s 循环,极缓呼吸)
/// - reduce-motion:跳过入场动画与呼吸,静态呈现
struct BrushEnsoView: View {
    var size: CGFloat
    var breathing = false

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var progress: CGFloat = 0
    @State private var breathingOn = false

    /// 遮罩起点(度,三点钟方向为 0,顺时针)。图上起笔在 142° 附近、收笔在 120° 附近,
    /// 取两者之间的缺口:笔头不会被切掉一角。
    private static let maskStart: Double = 138

    var body: some View {
        // 两档图各自接近屏幕像素:约 190pt 用小图,欢迎页 520pt 用大图,不靠运行时大幅缩小
        Image(decorative: size > 240 ? "BrushEnsoLarge" : "BrushEnso")
            .renderingMode(.template)
            .resizable()
            .foregroundStyle(BaziTheme.inkDeep)
            .frame(width: size, height: size)
            .mask {
                // 笔画中线半径 = 0.4 × 边长;遮罩环放宽到 0.29–0.51,盖住笔宽与手写的偏心
                Circle()
                    .inset(by: size * 0.1)
                    .trim(from: 0, to: progress)
                    .stroke(style: StrokeStyle(lineWidth: size * 0.22))
                    .rotationEffect(.degrees(Self.maskStart))
            }
            .blur(radius: (1 - progress) * 7)
            .opacity(breathingOn ? 0.92 : 1)
            .onAppear {
                guard !reduceMotion else {
                    progress = 1
                    return
                }
                withAnimation(.easeOut(duration: 1.2).delay(0.1)) {
                    progress = 1
                }
                if breathing {
                    withAnimation(.easeInOut(duration: 7).repeatForever(autoreverses: true).delay(1.5)) {
                        breathingOn = true
                    }
                }
            }
    }
}

/// 矢量墨圆:小图标级的静态墨圆(今日 tab 图标 / 生肖待定的头像位)。大尺寸用
/// `BrushEnsoView`。双弧笔触(主弧 + 飞白弧)+ 固定位置的枯笔墨点,不依赖 onAppear
/// (ImageRenderer 快照不保证跑 onAppear)。
struct EnsoView: View {
    var size: CGFloat
    /// 主弧笔宽,默认 size × 0.063(参考屏 19/300 比例)。
    var strokeWidth: CGFloat?

    private var stroke: CGFloat { strokeWidth ?? size * 0.063 }

    var body: some View {
        ZStack {
            // 主弧:约 84% 圆周,起收笔留缺口
            Circle()
                .trim(from: 0.05, to: 0.89)
                .stroke(BaziTheme.inkDeep,
                        style: StrokeStyle(lineWidth: stroke, lineCap: .round))
            // 飞白弧:收笔方向的细弧,半透明
            Circle()
                .trim(from: 0.90, to: 0.985)
                .stroke(BaziTheme.inkDeep.opacity(0.55),
                        style: StrokeStyle(lineWidth: stroke * 0.32, lineCap: .round))
            // 枯笔墨点(固定相对坐标,不随布局随机)
            Group {
                ellipseSpeck(relative: CGPoint(x: 0.28, y: 0.70), w: 0.023, h: 0.008, angle: -32)
                ellipseSpeck(relative: CGPoint(x: 0.80, y: 0.65), w: 0.017, h: 0.006, angle: 52)
                ellipseSpeck(relative: CGPoint(x: 0.40, y: 0.25), w: 0.014, h: 0.005, angle: 24)
            }
            .opacity(0.3)
        }
        .frame(width: size, height: size)
        .rotationEffect(.degrees(-8))
        .accessibilityHidden(true)
    }

    private func ellipseSpeck(relative: CGPoint, w: CGFloat, h: CGFloat, angle: Double) -> some View {
        Ellipse()
            .fill(BaziTheme.inkDeep)
            .frame(width: size * w, height: size * h)
            .rotationEffect(.degrees(angle))
            .position(x: size * relative.x, y: size * relative.y)
    }
}

// MARK: 朱印

/// 朱印:朱底方印白字(水墨孤本版,2026-08-26)+ 朱文空心印变体(outlined)。
///
/// 朱红纪律(DESIGN.md §Color):本组件是 cinnabar 实底的**授权场景之一**
/// (SealStamp / PaidTag / 聚焦线 / 当前时辰点 / 在读态),其余场景禁朱底。
/// 入场:stamp(scale 1.9→1 spring 回弹);reduce-motion 直出静态。
///
/// 两种印面:`outlined = false` 实印(朱底白字);`outlined = true` 朱文空心印
/// (朱描边 + 朱字,纸底透出,hepan-h3-detail.html `.vs` 形态),合盘双柱中轴用。
struct SealStamp: View {
    let character: String
    var size: CGFloat = 28
    /// 轻微旋转,印不会盖得太正。
    var rotation: Double = 3
    /// 落印动画延迟(秒)。nil = 不播动画静态呈现。
    var stampDelay: Double? = 0
    /// 印面与字之间是否留白边距(小印留 1pt,大印按比例)。仅实印生效。
    var insetBorder = true
    /// 朱文空心印变体:朱描边(50%)+ 朱字,无底色(纸底透出)。
    var outlined = false

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var stamped = false

    /// 印已落定。不播动画(`stampDelay == nil`)时从第一帧就是落定的样子,不等 `onAppear`:
    /// `ImageRenderer` 出图不保证跑 `onAppear`,2026-12-29 前 App 里出的合盘分享卡图一直缺「合」印
    /// (单元测试里直接出图时它会跑,所以测试是绿的)。
    private var isSettled: Bool { stamped || stampDelay == nil }

    /// 内衬细框:数值与颜色先拆成显式常量再组视图。原先嵌在 `.overlay` 三目里的四个表达式
    /// 让 Xcode 报「unable to type-check in reasonable time」(44e81533 只在 Linux 存根下编过);
    /// 取值与原写法逐项相同——实印 = 纸色细框留边,空心印 = 朱描边贴框,其余不显示。
    private var sealInsetBorder: some View {
        let lineW: CGFloat = outlined ? 1 : max(1, size * 0.045)
        let inset: CGFloat = outlined ? 0 : max(1, size * 0.06)
        let shown: Double = (outlined || insetBorder) ? 1 : 0
        let color = outlined ? BaziTheme.cinnabar.opacity(0.5) : BaziTheme.paper.opacity(0.35)
        return RoundedRectangle(cornerRadius: size * 0.07)
            .strokeBorder(color, lineWidth: lineW)
            .padding(inset)
            .opacity(shown)
    }

    var body: some View {
        Text(character)
            // brush 而非 display:EN 界面下 display 走系统衬线(无汉字),印字会回退成黑体
            // (2026-12-25 真机截图)
            .font(BaziFont.brush(size: size * 0.52, weight: .medium))
            .foregroundStyle(outlined ? BaziTheme.cinnabar : BaziTheme.paper)
            .frame(width: size, height: size)
            .background(
                RoundedRectangle(cornerRadius: size * 0.07)
                    .fill(outlined ? Color.clear : BaziTheme.cinnabar)
            )
            .overlay(
                // 实印:纸色内衬细框(留白边);空心印:朱描边(50%)即印面本体,1pt 贴框。
                sealInsetBorder
            )
            .rotationEffect(.degrees(rotation))
            .scaleEffect(isSettled ? 1 : 1.9)
            .opacity(isSettled ? 0.94 : 0)
            .onAppear {
                guard let delay = stampDelay, stamped == false else {
                    stamped = true
                    return
                }
                if reduceMotion {
                    stamped = true
                } else {
                    withAnimation(.spring(response: 0.38, dampingFraction: 0.62).delay(delay)) {
                        stamped = true
                    }
                }
            }
            .accessibilityElement(children: .combine)
            .accessibilityLabel("印章\(character)")
    }
}

// MARK: 纸纹

/// 纸纹:确定性噪点 Canvas,冷宣纸的颗粒底。
///
/// 全 App 只在 RootTabView 背景级挂一次(overlay + allowsHitTesting(false)),
/// 不逐屏叠加。seed 固定 → 无逐帧闪烁;drawingGroup 离屏缓存,开销一次性。
/// multiply 混合让噪点"长在纸上"而不是"浮在内容上";暗色下噪点自然衰减。
struct PaperGrain: View {
    var opacity: Double = 0.05

    /// SplitMix64 — 稳定 PRNG,同一 seed 全设备同噪点。
    private struct SeededRandom {
        var state: UInt64
        mutating func next() -> CGFloat {
            state &+= 0x9E3779B97F4A7C15
            var z = state
            z = (z ^ (z >> 30)) &* 0xBF58476D1CE4E5B9
            z = (z ^ (z >> 27)) &* 0x94D049BB133111EB
            return CGFloat(z &* 2685821657736338717 >> 11) / CGFloat(9007199254740992)
        }
    }

    var body: some View {
        Canvas { context, size in
            var rng = SeededRandom(state: 2_026_082_6)
            let count = max(240, Int(size.width * size.height / 1_100))
            for _ in 0..<count {
                let x = rng.next() * size.width
                let y = rng.next() * size.height
                let r = 0.4 + rng.next() * 0.9
                let gray = 0.08 + rng.next() * 0.26
                context.fill(
                    Path(ellipseIn: CGRect(x: x, y: y, width: r, height: r)),
                    with: .color(Color(red: gray, green: gray, blue: gray, opacity: opacity))
                )
            }
        }
        .blendMode(.multiply)
        .allowsHitTesting(false)
        .drawingGroup()
        .ignoresSafeArea()
        .accessibilityHidden(true)
    }
}

// MARK: 大写数字徽

/// 章节大写数字圆徽(捌章卷轴编号):实线圆 = 可读,虚线圆 = 锁定。
struct NumeralBadge: View {
    let index: Int
    var locked = false
    var size: CGFloat = 40

    /// 大写数字查表(零-拾);越界回退阿拉伯数字,不静默错位。
    /// 繁体界面用繁体字形(貳 / 參 / 陸):繁体宋体子集里没有简体「贰 / 陆」,
    /// 用简体字形会落到系统黑体(2026-12-25)。
    static func numeral(_ i: Int) -> String {
        let table = AppLanguage.current == .zhHant
            ? ["零", "壹", "貳", "參", "肆", "伍", "陸", "柒", "捌", "玖", "拾"]
            : ["零", "壹", "贰", "叁", "肆", "伍", "陆", "柒", "捌", "玖", "拾"]
        guard table.indices.contains(i) else { return String(i) }
        return table[i]
    }

    var body: some View {
        Circle()
            .stroke(
                BaziTheme.ink.opacity(0.4),
                style: StrokeStyle(
                    lineWidth: 1,
                    dash: locked ? [4, 3] : []
                )
            )
            .frame(width: size, height: size)
            .overlay {
                Text(Self.numeral(index))
                    // brush 不是 display:display 在英文界面是西文衬线,汉字会落到黑体
                    .font(BaziFont.brush(size: size * 0.4, weight: .medium))
                    .foregroundStyle(BaziTheme.ink)
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(L10n.Common.chapterNumber(index, locked: locked))
    }
}

// MARK: 流式换行布局

/// 流式换行布局(chip 按内容宽逐个排,放不下换行;水墨两问输入的 chip 组用)。
///
/// SwiftUI 原生 `Layout` 协议(iOS 16+),零依赖。参考屏
/// deep-p4-input.html `.chips` 的 flex-wrap 行为:行内/行间同一 spacing,
/// 不做行末对齐拉伸(chip 保持内容宽,留白驱动)。
struct FlowLayout: Layout {
    /// 行内与行间间距(同一值,对齐原型 gap: 10px)。
    var spacing: CGFloat = 10

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let maxWidth = proposal.width ?? .infinity
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowHeight: CGFloat = 0
        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if x > 0, x + size.width > maxWidth {
                x = 0
                y += rowHeight + spacing
                rowHeight = 0
            }
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
        }
        return CGSize(
            width: proposal.width ?? max(0, x - spacing),
            height: subviews.isEmpty ? 0 : y + rowHeight
        )
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX
        var y = bounds.minY
        var rowHeight: CGFloat = 0
        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if x > bounds.minX, x + size.width > bounds.maxX {
                x = bounds.minX
                y += rowHeight + spacing
                rowHeight = 0
            }
            subview.place(at: CGPoint(x: x, y: y), anchor: .topLeading, proposal: ProposedViewSize(size))
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
        }
    }
}

// MARK: 付费标

/// 朱底小方标「付费」/ "Locked",旋转 -3°(朱底块只有两处,另一处是 SealStamp)。英文不写
/// "Paid":容易读成「已付款」。
struct PaidTag: View {
    var text = String(localized: "付费")

    var body: some View {
        Text(text)
            .font(AppLanguage.current.isChinese
                ? BaziFont.body(size: 11.5) : .system(size: 11, weight: .semibold))
            .foregroundStyle(BaziTheme.paper)
            .lineLimit(1)
            .padding(.horizontal, 7)
            .padding(.vertical, AppLanguage.current.isChinese ? 1 : 2.5)
            .background(
                RoundedRectangle(cornerRadius: 2.5)
                    .fill(BaziTheme.cinnabar)
            )
            .fixedSize()
            .rotationEffect(.degrees(-3))
            .accessibilityLabel("\(text)内容")
    }
}

// MARK: 表单字段行

/// 表单里的一栏(2026-12-26):标签在上、值在下、底部一条线,至少 66pt 高。生辰表单的别名 /
/// 日期 / 时刻 / 出生地共用,保证同高同字号。值用 `.inkFieldValue()`。
/// 聚焦态的线转朱红 2pt(DESIGN.md §Color「聚焦线」授权场景)。
struct InkFieldRow<Content: View>: View {
    let label: String
    var isFocused = false
    @ViewBuilder let content: Content

    var body: some View {
        // 宋体自带行高比系统字大,两种字体各给一档间距,整栏同高
        VStack(alignment: .leading, spacing: AppLanguage.current.isChinese ? 2 : 6) {
            Text(label)
                .font(BaziFont.label(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
            content
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.vertical, BaziTheme.Spacing.sm)
        .frame(maxWidth: .infinity, minHeight: 66, alignment: .leading)
        .overlay(alignment: .bottom) {
            Rectangle()
                .fill(isFocused ? BaziTheme.cinnabar : BaziTheme.ink.opacity(0.22))
                .frame(height: isFocused ? 2 : 1)
                .animation(.easeOut(duration: 0.25), value: isFocused)
        }
        // 作按钮 label 时整栏可点(`.plain` 样式下空白默认不响应)
        .contentShape(Rectangle())
    }
}

extension View {
    /// 字段行里的值。未填的占位淡一档,对比度仍过 AA。
    func inkFieldValue(isPlaceholder: Bool = false) -> some View {
        font(BaziFont.body(size: AppLanguage.current.isChinese ? 19 : 17))
            .foregroundStyle(isPlaceholder ? BaziTheme.ink.opacity(0.64) : BaziTheme.ink)
            .multilineTextAlignment(.leading)
    }
}

// MARK: wheel sheet 头部

/// 日期/时刻 wheel sheet 头部:标题居左 + 「确定」居右(2026-09-07 弹窗显式收起入口)。
///
/// 用于 live WYSIWYG 绑定的 wheel sheet(拨动即写回):「确定」的语义由调用方的
/// `confirm` 决定——生辰表单的日期 / 时刻弹层与合盘对方表单的日期弹层自 2026-12-19
/// 起是「确认表盘当前显示的值」(没拨动也能选上,见
/// DeepAnalysisViewModel.confirmDateWheelSelection);合盘对方表单的时刻弹层仍只是
/// 收起。本组件不碰选择状态,只负责触发回调。下滑手势不经这里。标题由调用方传入——
/// 生辰表单(BirthFormView)传 L10n key,合盘 PartnerBirthForm 表单键亦走 L10n
/// (2026-09-29 S2 收编);「确定」文案走 L10n 单一事实源(与生辰表单共用)。
/// 确定按钮无 accessibilityLabel——label 已是同一 Text,SwiftUI 自动派生。
struct WheelSheetHeader: View {
    let title: String
    /// 可选副题(nil 不渲染)。现役一处:生辰表单时刻弹层「填钟表时间」(T14)。生辰表单日期弹层
    /// 2026-12-28 起副题位换成实时读数(`BirthPillarLiveView`,挂在头部下方)。「未选择,拨动表盘
    /// 完成选择」一类的提示不放这里:与 2026-12-19「确定 = 确认所见」矛盾(用户拍板删除)。
    var subtitle: String? = nil
    let confirm: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(title)
                    .font(BaziFont.body(size: 15))
                    .foregroundStyle(BaziTheme.ink)
                Spacer(minLength: BaziTheme.Spacing.sm)
                Button {
                    HapticEngine.light()
                    confirm()
                } label: {
                    // 命中区 ≥44pt(2026-09-23):裸 15pt 文本热区仅 ~52×34,
                    // 略高的误触落到 sheet 上方遮罩直接整层 dismiss,用户以为
                    // 「点了确认却没选中」。padding 只扩热区不改视觉。
                    Text(L10n.BirthForm.pickerConfirm)
                        .font(BaziFont.body(size: 15))
                        .foregroundStyle(BaziTheme.ink)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 12)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            if let subtitle {
                Text(subtitle)
                    .font(BaziFont.body(size: 12))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

// MARK: wheel sheet 版式

/// 中高度 sheet 的版式容器(2026-12-28,日期 / 时刻弹层共用):头部区(标题 / 读数 / 模式 chip)
/// 按内容高,表盘吃掉剩余高度并夹在 120…`maxWheelHeight` 之间,整体在 sheet 里垂直居中。
/// 为什么不是固定表盘高:sheet 高度随机型变(SE 667pt 到 Pro Max 932pt),头部又随时长
/// (日期弹层加了实时读数、英文更会折行),写死表盘高在矮机型上会把表盘下沿裁掉。
/// `estimatedHeaderHeight` 只是首帧的估值(避免首帧表盘先高后矮跳一下),随后按实测值重排。
struct FittedWheelSheet<Header: View, Wheel: View>: View {
    var maxWheelHeight: CGFloat
    var estimatedHeaderHeight: CGFloat
    @ViewBuilder var header: () -> Header
    @ViewBuilder var wheel: (CGFloat) -> Wheel

    @State private var headerHeight: CGFloat?

    var body: some View {
        GeometryReader { geo in
            let fixed = FittedWheelSheetMetrics.verticalPadding * 2 + (headerHeight ?? estimatedHeaderHeight) + BaziTheme.Spacing.md
            let wheelHeight = min(maxWheelHeight, max(FittedWheelSheetMetrics.minWheelHeight, geo.size.height - fixed))
            VStack(alignment: .leading, spacing: BaziTheme.Spacing.md) {
                header()
                    .background {
                        GeometryReader { probe in
                            Color.clear.preference(key: WheelSheetHeaderHeightKey.self, value: probe.size.height)
                        }
                    }
                wheel(wheelHeight)
            }
            .padding(.horizontal, BaziTheme.Spacing.xl)
            .padding(.vertical, FittedWheelSheetMetrics.verticalPadding)
            .frame(width: geo.size.width, height: geo.size.height, alignment: .center)
        }
        .onPreferenceChange(WheelSheetHeaderHeightKey.self) { headerHeight = $0 }
    }
}

/// `FittedWheelSheet` 的常量(泛型类型里不能放 static 存储属性,放文件级命名空间)。
private enum FittedWheelSheetMetrics {
    static let verticalPadding: CGFloat = BaziTheme.Spacing.lg
    static let minWheelHeight: CGFloat = 120
}

/// 头部区实测高度。
private struct WheelSheetHeaderHeightKey: PreferenceKey {
    static var defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = max(value, nextValue())
    }
}

// MARK: 性别双 chip 行

/// 性别双 chip(2026-09-19 从 BirthFormView.genderChip 抽取共享,去默认值改造:
/// selection 是 String?,nil = 两 chip 均未选的合法初始态,必选拦截在表单校验层)。
/// 不含外层字段标签——生辰表单标签竖排在上、合盘 PartnerBirthForm 行式标签,由调用方
/// 各自包裹。tag 值 "male"/"female" 是后端契约,不本地化。
struct GenderChipRow: View {
    @Binding var selection: String?
    /// 尺寸档,见 `InkOptionChip`。
    var isLarge = false

    var body: some View {
        HStack(spacing: isLarge ? 12 : 14) {
            chip(L10n.BirthForm.genderMale, value: "male")
            chip(L10n.BirthForm.genderFemale, value: "female")
        }
    }

    private func chip(_ title: String, value: String) -> some View {
        InkOptionChip(title: title, isSelected: selection == value, isLarge: isLarge) {
            selection = value
        }
    }
}

/// 单选项:未选 hairline 描边空底,选中浓墨实底 + 纸色字(原型 .gchip)。
/// - `isLarge`:生辰表单的整宽选项,48pt 高、浓墨字(弱墨字像是不能选)
/// - 默认:合盘对方表单,与行内标签并排的小号
struct InkOptionChip: View {
    let title: String
    let isSelected: Bool
    var isLarge = false
    let action: () -> Void

    private var cornerRadius: CGFloat { isLarge ? 5 : BaziTheme.Radius.sm }

    var body: some View {
        Button {
            HapticEngine.light()
            action()
        } label: {
            Text(title)
                .font(isLarge ? BaziFont.label(size: AppLanguage.current.isChinese ? 16 : 15) : BaziFont.body(size: 15))
                .frame(maxWidth: .infinity, minHeight: isLarge ? 48 : nil)
                .padding(.vertical, isLarge ? 0 : 11)
                .foregroundStyle(isSelected ? BaziTheme.paper : (isLarge ? BaziTheme.ink : BaziTheme.inkMuted))
                .background(
                    RoundedRectangle(cornerRadius: cornerRadius)
                        .fill(isSelected ? BaziTheme.ink : Color.clear)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: cornerRadius)
                        .stroke(BaziTheme.ink.opacity(isSelected ? 0 : 0.34), lineWidth: 1)
                )
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isSelected ? [.isSelected] : [])
    }
}

/// 称呼快捷小胶囊(TASK-49.3「看别人的盘」):与 `InkOptionChip` 小号同一套视觉
/// (未选 hairline 描边空底、选中浓墨实底 + 纸色字),差异只有两点——**按内容宽,不撑满
/// 整行**,高 44。它不是选项:选中态只反映输入框里的字此刻等于它,点了把字填进去。
struct AliasQuickPickChip: View {
    let title: String
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button {
            HapticEngine.light()
            action()
        } label: {
            Text(title)
                .font(BaziFont.body(size: 15))
                .foregroundStyle(isSelected ? BaziTheme.paper : BaziTheme.inkMuted)
                .padding(.horizontal, 18)
                .frame(minHeight: 44)
                .background(
                    RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                        .fill(isSelected ? BaziTheme.ink : Color.clear)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: BaziTheme.Radius.sm)
                        .stroke(BaziTheme.ink.opacity(isSelected ? 0 : 0.34), lineWidth: 1)
                )
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .fixedSize(horizontal: true, vertical: false)
        .accessibilityAddTraits(isSelected ? [.isSelected] : [])
    }
}

// MARK: - breathe 修饰符(常驻微呼吸,DESIGN.md §Motion 7-8s 档)

/// 极缓呼吸(不透明度 1 ↔ 0.92):布算中三墨点 / 目录行生成中指示的常驻
/// 微动效。reduce-motion 静态降级。原为 ChapterReadingView 私有实现,
/// 2026-10-11 方案四目录行也要用,上移至 InkKit 共享。
struct BreatheModifier: ViewModifier {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var breathing = false

    func body(content: Content) -> some View {
        content
            .opacity(breathing ? 0.92 : 1)
            .onAppear {
                guard !reduceMotion else { return }
                withAnimation(.easeInOut(duration: 3.6).repeatForever(autoreverses: true)) {
                    breathing = true
                }
            }
    }
}

extension View {
    func breathe() -> some View {
        modifier(BreatheModifier())
    }
}

// MARK: 品牌字

/// 品牌字单一入口(2026-11-25 改名 KnowFate · 观命,见 docs/App改名KnowFate设计决策.md)。
///
/// - 品牌印与中文名**不翻译**:en 界面同样显示中文(与原「玄」印 / 竖排题字口径一致)
/// - 繁体界面必须用繁体字形:`SealStamp` / `VText` 经 `BaziFont` 在 zhHant 下切到
///   QiSongtiTC(Big5 子集),该字体**不含简体「观」**,传简体会回落系统字体
/// - 语言只经 `AppLanguage.current` 取(D9 全仓唯一入口)
/// - 走 xcstrings 的 `Text("观命")` / `Text("KNOWFATE")` 等不经此处(词条里已配三语值)
enum BrandMark {
    /// 品牌印字:繁体界面「觀」,简体与英文界面「观」。
    static var sealCharacter: String {
        AppLanguage.current == .zhHant ? "觀" : "观"
    }

    /// 中文品牌名(竖排题字等非 xcstrings 场景):繁体「觀命」,其余「观命」。
    static var chineseName: String {
        AppLanguage.current == .zhHant ? "觀命" : "观命"
    }

    /// 欢迎页竖排题字(《论语·尧曰》),在逗号处断成两截,竖排不画标点。英文界面同样显示
    /// 中文,译文给读屏(`welcome_sutra`)。
    static var inscription: (String, String) {
        AppLanguage.current == .zhHant
            ? ("不知命", "無以為君子也")
            : ("不知命", "无以为君子也")
    }
}
