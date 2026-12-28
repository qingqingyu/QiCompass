import SwiftUI

// MARK: - 章节结构化正文排版(2026-12-25 用户看对比图拍板的一版;此前版本见
// DESIGN.md 决策表 2026-09-02 / 10-09 / 10-21 A′ / 11-28)
//
// ChapterContent 节点树的视觉层,版面语言对齐 DESIGN.md(水墨孤本)。两条规矩:
// 1. **一条左边线**:标题 / 标签 / 正文 / 表格全部从同一条线起笔,标题前不放横线
//    (横线把标题推离正文线,折行后又浮在两行之间,像汉字「一」)。
// 2. **标题一定大于正文**:章名 28 > 节标题 20 > 条目题 17 > 正文 15 > 标签 12
//    (中文 32 / 22.5 / 20 / 16 / 13),数值只在 `ChapterType` 一处。
//
// 节点 → 版式:
// - 小节题:没有结论句的章,问句本身就是节标题(20);有结论句的章(M0 v9+)
//   结论句当节标题,节名降为句上短标签;首节直接以结论句开头,不放标签
// - 正文:15 · 行高约 24.5 · 不缩进,段间 14(文内换行经 `leadParagraphs` 拆段)
// - 键值行:标签 12 灰 + 值按正文排
// - 十神分层表:三行,层名 | 白话短释 | 十神名(看得懂的在前、最大)
// - 条目卡:题 17 + 正文 / 键值 / 条目列,卡间 hairline
// - 「据」:全部收在章末折叠
// 无卡片底 / 无渐变 / 朱红不进。纯展示,数据源单一(ChapterContent)。

/// 命书阅读页字阶与行距(ChapterContentView 与 ChapterReadingView 共用;合盘解读段
/// CompatibilityInterpretationSection 用同一套)。
///
/// 中英分档的原因:打包宋体自带行高 1.437 倍,系统西文约 1.19 倍——同一个
/// lineSpacing 在两种字体上出来的行高不同。英文整体比中文小一档:英文标题长、
/// 容易折行,同字号在真机上看着偏大(2026-12-28 用户真机反馈)。
enum ChapterType {
    private static var isChinese: Bool { AppLanguage.current.isChinese }

    /// 字距只给中文:英文小写拉开字距会散。
    static func tracking(_ chinese: CGFloat) -> CGFloat { isChinese ? chinese : 0 }

    static var chapterTitleSize: CGFloat { isChinese ? 32 : 28 }
    static var sectionTitleSize: CGFloat { isChinese ? 22.5 : 20 }
    static var sectionTitleLineSpacing: CGFloat { isChinese ? 0 : 1.5 }
    static var itemTitleSize: CGFloat { isChinese ? 20 : 17 }
    static var itemTitleLineSpacing: CGFloat { isChinese ? 0 : 2 }
    static var bodySize: CGFloat { isChinese ? 16 : 15 }
    /// 行高:英文约 24.5、中文 27。
    static var bodyLineSpacing: CGFloat { isChinese ? 4 : 6.5 }
    static let paragraphSpacing: CGFloat = 14
    static var guideSize: CGFloat { isChinese ? 15 : 14 }
    static var guideLineSpacing: CGFloat { isChinese ? 1 : 4 }
    static var labelSize: CGFloat { isChinese ? 13 : 12 }
    /// 阅读页末「下一章」行。
    static var pagerSize: CGFloat { isChinese ? 18 : 16 }
    /// 小节与小节之间。
    static let sectionSpacing: CGFloat = 48
}

extension Text {
    /// 节标题(问句或结论句)。
    func chapterSectionTitleStyle() -> some View {
        font(BaziFont.display(size: ChapterType.sectionTitleSize))
            .foregroundStyle(BaziTheme.ink)
            .lineSpacing(ChapterType.sectionTitleLineSpacing)
            .fixedSize(horizontal: false, vertical: true)
    }

    /// 条目题 / 嵌套小节题。
    func chapterItemTitleStyle() -> some View {
        font(BaziFont.display(size: ChapterType.itemTitleSize))
            .foregroundStyle(BaziTheme.ink)
            .lineSpacing(ChapterType.itemTitleLineSpacing)
            .fixedSize(horizontal: false, vertical: true)
    }

    /// 正文(全页只有这一种正文行距)。合盘解读的正文传浅一档的墨色。
    func chapterBodyStyle(_ ink: Color = BaziTheme.ink) -> some View {
        font(BaziFont.body(size: ChapterType.bodySize))
            .foregroundStyle(ink)
            .lineSpacing(ChapterType.bodyLineSpacing)
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
    }

    /// 标签与小字注。
    func chapterLabelStyle() -> some View {
        font(BaziFont.caption(size: ChapterType.labelSize))
            .foregroundStyle(BaziTheme.inkMuted)
            .lineSpacing(3)
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// 散文段落:按换行拆段,段间 14(`.lead` 节点与阅读页散文回退态共用)。
struct ChapterParagraphs: View {
    let text: String

    var body: some View {
        VStack(alignment: .leading, spacing: ChapterType.paragraphSpacing) {
            ForEach(
                Array(ChapterContent.leadParagraphs(text).enumerated()),
                id: \.offset
            ) { _, paragraph in
                Text(paragraph).chapterBodyStyle()
            }
        }
    }
}

struct ChapterContentView: View {
    let content: ChapterContent

    var body: some View {
        VStack(alignment: .leading, spacing: ChapterType.sectionSpacing) {
            ForEach(Array(content.nodes.enumerated()), id: \.offset) { index, node in
                NodeView(
                    node: node,
                    depth: 0,
                    chapterHasHeadline: content.containsHeadline,
                    // 开篇判定 = `ChapterContent.openingHeadline`(2026-12-15 收口为
                    // 单一实现:首节以结论句开头且章内含结论句);付费墙的主线桥接
                    // 从同一处取那句话,两处不会读到不同的结论
                    isOpening: index == 0 && content.openingHeadline != nil)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// 节点排版(递归;depth 控制嵌套小节的降级样式;chapterHasHeadline 是
/// 整章级结论句标记)。
private struct NodeView: View {
    let node: ChapterNode
    let depth: Int
    let chapterHasHeadline: Bool
    /// 含结论句章的首节:章名下面直接是结论句,不再放节名标签。
    var isOpening: Bool = false

    var body: some View {
        switch node {
        case .section(let title, let children):
            sectionView(title: title, children: children)
        case .lead(let text):
            ChapterParagraphs(text: text)
        case .note(let label, let text):
            Text("\(label) · \(text)").chapterLabelStyle()
        case .fields(let fields):
            fieldList(fields)
        case .bullets(let items):
            bulletList(items)
        case .items(let items):
            itemList(items)
        case .inlineLabel(let label, let text):
            inlineLabelParagraph(label: label, text: text)
        case .headline(let text):
            Text(ChapterContent.headlineDisplayText(text))
                .chapterSectionTitleStyle()
                .accessibilityAddTraits(.isHeader)
        case .loopFromTo(let from, let to):
            loopFromToLine(from: from, to: to)
        case .evidenceFold(let notes):
            EvidenceFoldView(notes: notes)
        case .layers(let layers):
            layersTable(layers)
        }
    }

    // MARK: - 小节

    private func sectionView(title: String, children: [ChapterNode]) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            if !isOpening {
                sectionHeader(title, opensWithHeadline: Self.isHeadline(children.first))
                // S4 M1 三层引导句(R12:天赋/训练/防御三层内容已具备,差一句
                // 「这一节是什么」;静态映射,只挂天赋章三节,其余章节不受影响)
                if let guide = Self.sectionGuide(forSectionTitle: title) {
                    Text(guide)
                        .font(BaziFont.caption(size: ChapterType.guideSize))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .lineSpacing(ChapterType.guideLineSpacing)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.top, 8)
                }
            }
            ForEach(Array(children.enumerated()), id: \.offset) { index, child in
                NodeView(node: child, depth: depth + 1, chapterHasHeadline: chapterHasHeadline)
                    .padding(.top, gap(
                        before: child, after: index > 0 ? children[index - 1] : nil))
            }
        }
    }

    /// 小节题。章内含结论句时**整章**的节名统一降为短标签——不按节判定:模型
    /// 偶发漏写某节 headline(v10 实测漏过 capability_source.headline),按节判定
    /// 会让该节回到大标题,同章两种样式混排(2026-10-21 review)。
    @ViewBuilder
    private func sectionHeader(_ title: String, opensWithHeadline: Bool) -> some View {
        if chapterHasHeadline {
            Text(title)
                .chapterLabelStyle()
                .accessibilityAddTraits(opensWithHeadline ? [] : .isHeader)
        } else if depth == 0 {
            Text(title)
                .chapterSectionTitleStyle()
                .accessibilityAddTraits(.isHeader)
        } else {
            Text(title)
                .chapterItemTitleStyle()
                .accessibilityAddTraits(.isHeader)
        }
    }

    /// 小节内相邻两块的间距(previous 为 nil = 紧跟节题;开篇首块贴顶)。
    private func gap(before node: ChapterNode, after previous: ChapterNode?) -> CGFloat {
        guard let previous else {
            if isOpening { return 0 }
            switch node {
            case .headline: return 6
            case .items: return 30
            case .section: return 24
            default: return chapterHasHeadline ? 8 : ChapterType.paragraphSpacing
            }
        }
        if case .layers = node { return 26 }
        if case .layers = previous { return 24 }
        if case .section = node { return 30 }
        if case .section = previous { return 30 }
        if case .items = node { return 24 }
        if case .items = previous { return 24 }
        return ChapterType.paragraphSpacing
    }

    private static func isHeadline(_ node: ChapterNode?) -> Bool {
        if case .headline? = node { return true }
        return false
    }

    // MARK: - 十神分层表

    /// 三行表:层名 | 白话短释 | 十神名,上下与行间 hairline。
    private func layersTable(_ layers: [ChapterLayer]) -> some View {
        VStack(spacing: 0) {
            hairline
            ForEach(Array(layers.enumerated()), id: \.offset) { _, layer in
                layerRow(layer)
                hairline
            }
        }
    }

    /// 单行。并列多名时一名一行叠在同一格里,层名下注「并列最重」。
    private func layerRow(_ layer: ChapterLayer) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 0) {
            VStack(alignment: .leading, spacing: 2) {
                Text(layer.role).chapterLabelStyle()
                if layer.tied {
                    Text(String(localized: "并列最重"))
                        .font(BaziFont.caption(size: 11))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .frame(width: 74, alignment: .leading)
            VStack(alignment: .leading, spacing: 8) {
                ForEach(Array(zip(layer.names, layer.termKeys).enumerated()), id: \.offset) { _, pair in
                    layerNameLine(name: pair.0, gloss: BaziTermNotes.shortGloss(for: pair.1))
                }
            }
        }
        .padding(.vertical, 6)
        .frame(minHeight: 44)
        .accessibilityElement(children: .combine)
    }

    /// 白话短释在左、十神名在右;查不到短释时十神名顶到左侧,不留空格子。
    private func layerNameLine(name: String, gloss: String?) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 0) {
            Text(gloss ?? name)
                .font(BaziFont.display(size: AppLanguage.current.isChinese ? 18 : 15))
                .foregroundStyle(BaziTheme.ink)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 6)
            if gloss != nil {
                Text(name)
                    .font(BaziFont.caption(size: 12.5))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .lineLimit(1)
                    .layoutPriority(1)
            }
        }
    }

    private var hairline: some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(height: 0.5)
    }

    // MARK: - M1 引导句

    /// M1 三节引导句(schema key → 一句人话)。第二人称、不带吉凶,对齐
    /// §AI Voice 语言层级。
    ///
    /// 查找在 body 侧经 `sectionGuideTitle` 完成:key 必须用与节题渲染**完全
    /// 相同的本地化查找**生成——节题经 `ChapterContent.localizedSectionTitle`
    /// (M1 四键 2026-11-07 起为问句,`deepanalysis.chapter.q.<key>`;无问句
    /// 的键回落 `label(_:)` 短名词),静态 zh 硬编码 key 会永不命中(引导句在
    /// EN 整体静默缺失)。两侧同源后,改译文/加语言都不会漂移。
    private static let sectionGuides: [String: String] = [
        "innate": String(localized: "用起来不累，反而回血的能力。"),
        "trained": String(localized: "环境逼出来的本事，好用但有代价。"),
        "defensive": String(localized: "看着像优点，其实在消耗你。"),
    ]

    /// 引导句 key → 节题本地化值(委托 `ChapterContent.localizedSectionTitle`,
    /// 与节题渲染同一实现——两侧永不漂移;2026-11-07 起 M1 门头为问句,
    /// 引导句挂在问句之下,问句给钩子、引导句给口径)。
    private static func sectionGuideTitle(_ key: String) -> String {
        ChapterContent.localizedSectionTitle(key)
    }

    /// 节题(已本地化)→ 引导句。节题必须经 `sectionGuideTitle` 反查而非
    /// 硬编码 zh 字面量(见 `sectionGuides` 注释)。
    private static func sectionGuide(forSectionTitle title: String) -> String? {
        for key in sectionGuides.keys where sectionGuideTitle(key) == title {
            return sectionGuides[key]
        }
        return nil
    }

    // MARK: - 键值 / 条目

    private func fieldList(_ fields: [ChapterField]) -> some View {
        VStack(alignment: .leading, spacing: ChapterType.paragraphSpacing) {
            ForEach(Array(fields.enumerated()), id: \.offset) { _, field in
                fieldRow(field)
            }
        }
    }

    /// 键值行:标签 13 灰 + 值按正文排;「注」类压成一行小字注。
    @ViewBuilder
    private func fieldRow(_ field: ChapterField) -> some View {
        if field.isNote {
            Text("\(field.label) · \(field.value)").chapterLabelStyle()
        } else {
            VStack(alignment: .leading, spacing: 4) {
                Text(field.label).chapterLabelStyle()
                Text(field.value).chapterBodyStyle()
            }
        }
    }

    private func bulletList(_ items: [String]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                Text("· \(item)").chapterBodyStyle()
            }
        }
    }

    /// 条目卡列:卡间 hairline,线上下各 22;首尾不另加边距(与节题、下一节的
    /// 距离由小节间距管)。
    private func itemList(_ items: [ChapterItem]) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            ForEach(Array(items.enumerated()), id: \.offset) { index, item in
                if index > 0 { hairline }
                itemView(item)
            }
        }
    }

    /// 单张条目卡:题 → 无标签正文(M1)→ 键值组 → 条目列。
    private func itemView(_ item: ChapterItem) -> some View {
        VStack(alignment: .leading, spacing: ChapterType.paragraphSpacing) {
            if item.title != nil || !item.prose.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    if let title = item.title {
                        Text(title)
                            .chapterItemTitleStyle()
                            .accessibilityAddTraits(.isHeader)
                    }
                    ForEach(Array(item.prose.enumerated()), id: \.offset) { _, text in
                        ChapterParagraphs(text: text)
                    }
                }
            }
            if !item.fields.isEmpty {
                fieldList(item.fields)
            }
            if !item.bullets.isEmpty {
                bulletList(item.bullets)
            }
        }
    }

    // MARK: - M0 v7 / v8 老缓存的两种行

    /// 行内标签段(M0,2026-10-12 S4-A):段首小标签 + 「 · 」+ 正文连排,
    /// 取代 caption 标签行 + 值的上下两行结构——读感像书页段落不像表单。
    /// 换行续行回全文宽(标签只在段首),与「据 · 」小字注同一符号语言。
    /// 拼接只可用 Text 级 modifier(font/foregroundStyle 返回 Text;
    /// bodySerifText 返回 View 不能进拼接,lineSpacing 挂整段)。
    private func inlineLabelParagraph(label: String, text: String) -> some View {
        (Text(verbatim: "\(label) · ")
            .font(BaziFont.caption(size: ChapterType.labelSize))
            .foregroundStyle(BaziTheme.inkMuted)
        + Text(text)
            .font(BaziFont.body(size: ChapterType.bodySize))
            .foregroundStyle(BaziTheme.ink))
            .lineSpacing(ChapterType.bodyLineSpacing)
            .fixedSize(horizontal: false, vertical: true)
    }

    /// 循环起止一行小字(M0):from/to 两个孤立标签行合成的弱化信息行。
    /// 标签走既有 dot-key 本地化(起点/终点),值是十神名(输出口径已本地)。
    private func loopFromToLine(from: String, to: String) -> some View {
        (Text(ChapterContent.localizedLabel("from"))
            .foregroundStyle(BaziTheme.inkMuted)
        + Text(" \(from)　")
            .foregroundStyle(BaziTheme.ink)
        + Text(ChapterContent.localizedLabel("to"))
            .foregroundStyle(BaziTheme.inkMuted)
        + Text(" \(to)")
            .foregroundStyle(BaziTheme.ink))
            .font(BaziFont.caption(size: ChapterType.labelSize))
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// 章末「据」折叠区(M0 2026-10-12 S4-A;2026-12-25 起八章同款):各小节的
/// evidence 从正文里抽出收拢,默认收起、轻触展开——依据要可查但不打断阅读。
/// 视觉沿用小字注语言(hairline 分隔 + 13 号灰),无卡片无渐变(DESIGN.md)。
private struct EvidenceFoldView: View {
    let notes: [ChapterNote]

    @State private var expanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
            Button {
                expanded.toggle()
            } label: {
                HStack(spacing: 6) {
                    Text(ChapterContent.localizedLabel("evidence")).chapterLabelStyle()
                    Image(systemName: expanded ? "chevron.down" : "chevron.right")
                        .font(BaziFont.caption(size: 10))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
                // 整行 44 高都可点(原先只有两个小字大小的热区)
                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            // VoiceOver:展开/收起状态须可闻(2026-10-13 review 修复——
            // 视觉靠 chevron 方向传达,读屏拿不到;Apple 折叠控件惯例用
            // value 报状态)
            .accessibilityLabel(Text(ChapterContent.localizedLabel("evidence")))
            .accessibilityValue(
                expanded ? String(localized: "已展开") : String(localized: "已收起"))
            if expanded {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(Array(notes.enumerated()), id: \.offset) { _, note in
                        Text("\(note.label) · \(note.text)").chapterLabelStyle()
                    }
                }
                .padding(.top, 2)
            }
        }
    }
}
