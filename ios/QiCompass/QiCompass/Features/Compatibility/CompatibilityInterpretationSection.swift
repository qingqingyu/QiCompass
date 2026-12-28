import SwiftUI

/// 合盘 AI 解读段(D9;2026-10-01 Match 重构:自动生成;2026-12-25 改成阅读页排版)。
///
/// **独立 error 态 + 禁词拦截提示**:定性评估 + 流年同步表已就绪即视为合盘成功;
/// AI 子状态独立 error,可单独重试,不污染整体 ready。
///
/// 版面(2026-12-25 用户看对比图拍板,取代 2026-10-01 的圆徽目录行):字阶、行距直接用
/// 命书阅读页那一套(`ChapterType`),三条规矩——
/// 1. **标题大于正文**:段题 34 > 章名 24 > 段首句 19 > 正文 16 > 标签 13
///    (中文 32 / 22.5 / 20 / 16 / 13)。此前章名 16.5 对正文 16,等于没有重点。
/// 2. **一条左边线**:章名、段首句、正文、锁行同一条线起笔(页边 28),已开章不放圆徽
///    和墨点——正文此前为了对齐圆徽后的章名,整体右移 52,一行只剩四十来个字母。
/// 3. **每段首句提成小标题**(`splitLeadSentence`):模板要求「每段先说他们会怎么做」,
///    首句就是这一段的结论;只读这几句也能知道两个人怎么相处。
///
/// 免费前两章与付费后四章是两次生成(见 `CompatibilityViewModel.freeChapters`),在页面上
/// 是连着编号的一份:付费后前两章留在原处,付费章从第三章接着数。
struct CompatibilityInterpretationSection: View {
    let state: InterpretState
    /// 付费后仍留在页面上的免费前两章;`state` 本身是 `.okFree` 时不读。
    let freeChapters: InterpretState
    let remainingReads: Int
    let nextReset: Date
    let onRetry: () -> Void
    let onRetryFreeChapters: () -> Void
    let onShowPaywall: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header

            // 前两章恒在这个位置:付费前后视图身份不变,正文不重新淡入
            if let freeText {
                CompatibilityChapterText(
                    text: freeText, firstPosition: 1, total: totalChapterCount)
            } else if case .okPaid = state, freeChapters != .idle {
                statusBlock(freeChapters, onRetry: onRetryFreeChapters)
            }

            switch state {
            case .okFree:
                lockedChapters
            case .okPaid(let text, _):
                CompatibilityChapterText(
                    text: text, firstPosition: freeChapterCount + 1,
                    total: totalChapterCount,
                    continuesPage: freeText != nil || freeChapters != .idle)
                // 2026-08-01 grill-me 决策 #15:不做"再生成"按钮(任何模块)。
            case .lockedPaid:
                // M4 后 .lockedPaid case 不再使用,保留 case 兼容性
                EmptyView()
            case .offlineLegacy(let text, _):
                // 不可达(offlineLegacy 仅每日运势离线兜底产生,合盘 VM 不构造);
                // 为 InterpretState exhaustive switch 完整性保留,渲染正文。
                CompatibilityChapterText(
                    text: text, firstPosition: 1, total: totalChapterCount)
            case .idle, .fetching, .failed, .dailyLimitReached, .birthInfoUnavailable, .rejected:
                if freeText != nil {
                    Hairline().padding(.top, CompatibilityChapterText.chapterSpacing)
                }
                statusBlock(state, onRetry: onRetry)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        // 页面自带 16,正文左边线与命书阅读页同为 28
        .padding(.horizontal, 12)
        .padding(.top, 16)
    }

    // MARK: - 章数与编号

    /// 页面上的免费正文:主状态就是它,或付费后留下来的那一份。
    private var freeText: String? {
        if case .okFree(let text, _) = state { return text }
        if case .okFree(let text, _) = freeChapters { return text }
        return nil
    }

    private var freeChapterCount: Int {
        freeText.map(Self.freeChapterCount(of:)) ?? Self.defaultFreeChapterCount
    }

    private var totalChapterCount: Int {
        if case .okPaid(let text, _) = state {
            return freeChapterCount + Self.paidChapterCount(of: text)
        }
        return freeChapterCount + Self.paidChapterTitles.count
    }

    /// 免费章数的产品契约值(正文没有标题行、或前两章还没取到时用)。
    static let defaultFreeChapterCount = 2

    /// 免费文实际章数(标题行解析产物;老缓存无标题行按产品契约取 2,
    /// clamp 1...6 防 LLM 超发/欠发)。口径行与后面各章的编号共用同一值。
    static func freeChapterCount(of freeText: String) -> Int {
        min(max(CompatibilityChapterText.parse(freeText)?.chapters.count
                ?? defaultFreeChapterCount, 1), 6)
    }

    /// 付费文实际章数(同上;无标题行按产品契约取 4)。
    static func paidChapterCount(of paidText: String) -> Int {
        CompatibilityChapterText.parse(paidText)?.chapters.count ?? paidChapterTitles.count
    }

    /// 「共 N 章 · 前 M 章免费」:M = 免费文实际解析出的章数,N = M + 付费 4 章。
    static func freeScopeText(freeText: String) -> String {
        let freeCount = Self.freeChapterCount(of: freeText)
        return String(
            format: String(localized: "共 %lld 章 · 前 %lld 章免费"),
            freeCount + Self.paidChapterTitles.count, freeCount
        )
    }

    /// 付费章名(M4 五行共振改造起的第一章「爱情深度」→「五行共振」,
    /// 与后端 compatibility_paid 模板章名对齐)。
    static let paidChapterTitles = ["五行共振", "合作事业", "财运合拍", "流年同步"]
        .map { String(localized: String.LocalizationValue(stringLiteral: $0)) }

    // MARK: - 段题

    /// 段题 → 免费口径(只在免费态)→ 朱红短线,与命书阅读页章首同一写法。
    private var header: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("合盘解读")
                .font(BaziFont.display(size: ChapterType.chapterTitleSize))
                .tracking(AppLanguage.current.isChinese ? 1 : -0.2)
                .foregroundStyle(BaziTheme.ink)
                // 英文段题(Compatibility reading)在窄屏上略缩,不折成两行
                .lineLimit(1)
                .minimumScaleFactor(0.6)
                .accessibilityAddTraits(.isHeader)
            if case .okFree(let text, _) = state {
                Text(Self.freeScopeText(freeText: text))
                    .chapterLabelStyle()
                    .padding(.top, 5)
            }
            Rectangle()
                .fill(BaziTheme.cinnabar)
                .frame(width: 28, height: 2)
                .padding(.top, 19)
                .accessibilityHidden(true)
        }
    }

    // MARK: - 付费章锁行 + CTA

    private var lockedChapters: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(Self.paidChapterTitles.enumerated()), id: \.offset) { idx, title in
                Hairline()
                lockedRow(index: freeChapterCount + 1 + idx, title: title)
            }

            PrimaryCTAButton(
                title: String(localized: "解锁合盘解读"),
                loadingTitle: String(localized: "处理中…"),
                isLoading: false,
                action: onShowPaywall
            )
            .padding(.top, 18)
        }
        .padding(.top, CompatibilityChapterText.chapterSpacing)
    }

    /// 付费章行:虚线圆徽 + 弱墨章名 + 朱红付费标(对齐深度解析目录行语言)。
    private func lockedRow(index: Int, title: String) -> some View {
        HStack(spacing: 14) {
            NumeralBadge(index: index, locked: true, size: 38)
            Text(title)
                .font(BaziFont.display(size: AppLanguage.current.isChinese ? 17 : 16))
                .foregroundStyle(BaziTheme.inkMuted)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 8)
            PaidTag()
        }
        .padding(.vertical, 14)
    }

    // MARK: - 没有正文时的各态(主状态与「付费后的前两章」共用)

    @ViewBuilder
    private func statusBlock(
        _ status: InterpretState, onRetry: @escaping () -> Void
    ) -> some View {
        switch status {
        case .idle:
            // 次数耗尽保持 .idle(VM 不自动起链);否则 idle 是自动起链的
            // 瞬态,与 .fetching 同呈推演态
            if remainingReads <= 0 {
                DailyLimitReachedView(nextReset: nextReset)
            } else {
                GeneratingDots()
            }
        case .fetching:
            GeneratingDots()
        case .failed(let message):
            failedBlock(message, onRetry: onRetry)
        case .dailyLimitReached(let nextReset, let serverPool):
            DailyLimitReachedView(nextReset: nextReset, suggestsLogin: serverPool)
        case .birthInfoUnavailable:
            // 出生信息缺料(D4 B1):重试无意义,「重新排盘」出口
            BirthInfoUnavailableView()
        case .rejected:
            // 请求被拒绝(422):重试必再失败,只给说明
            RequestRejectedView()
        case .okFree, .okPaid, .lockedPaid, .offlineLegacy:
            // 有正文的态由上面的正文分支渲染,到不了这里
            EmptyView()
        }
    }

    /// 失败态(独立 error,单独重试)
    private func failedBlock(_ message: String, onRetry: @escaping () -> Void) -> some View {
        VStack(spacing: 8) {
            Text(message)
                .font(BaziFont.fixed(.subheadline))
                .foregroundStyle(BaziTheme.shenshaInauspicious)
            Button("重试", action: onRetry)
                .font(BaziFont.fixed(.caption).weight(.semibold))
                .foregroundStyle(BaziTheme.cinnabar)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 16)
    }
}

/// 章与章、锁行之间的发丝线。
private struct Hairline: View {
    var body: some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(height: 0.5)
    }
}

// MARK: - 推演态(三墨点 breathe;reduce-motion 静态)

private struct GeneratingDots: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var breathing = false

    private static let dotsBreathing: [Double] = [0.35, 0.65, 1.0]
    private static let dotsStatic: [Double] = [1.0, 0.5, 0.22]

    var body: some View {
        VStack(spacing: 14) {
            HStack(spacing: 12) {
                ForEach(0..<3, id: \.self) { idx in
                    Circle()
                        .fill(BaziTheme.inkDeep)
                        .frame(width: 8, height: 8)
                        .opacity(breathing ? Self.dotsBreathing[idx] : Self.dotsStatic[idx])
                }
            }
            // 2026-12-20:带时长预期(用户拍板「让用户知道大概需要多少分钟」)——
            // 这一步走 z.ai GLM 且保留 thinking,实测 1.6–4.9 分钟,光「推演中…」
            // 会让用户以为卡死;分钟数的依据见 L10n.Compatibility.interpretGenerating
            Text(L10n.Compatibility.interpretGenerating)
                .font(BaziFont.caption(size: ChapterType.labelSize))
                .tracking(ChapterType.tracking(1))
                .multilineTextAlignment(.center)
                .foregroundStyle(BaziTheme.inkMuted)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 30)
        .onAppear {
            guard !reduceMotion else { return }
            withAnimation(.easeInOut(duration: 1.6).repeatForever(autoreverses: true)) {
                breathing = true
            }
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel(L10n.Compatibility.interpretGenerating)
    }
}

// MARK: - 分章渲染(2026-09-27「章节标题与正文挤同段」修复;2026-12-25 阅读页排版)

/// 合盘解读分章排版:后端 prompt 要求每章标题独立成行(「第一章 基础相处模式」/
/// "Chapter 1 …"),本视图按行解析出标题,每章 = 「第几章,共几章」+ 章名 + 右侧淡墨
/// 大写章号,正文每段首句提成小标题。
///
/// 容错:标题行带全/半角冒号或 `**` 包裹(v3 时代输出习惯)同样解析;
/// 解析不到任何标题行(老缓存散文本)→ `parse` 返回 nil,只按段落排,不丢内容。
/// internal 供 Tests 直测 parse / splitLeadSentence(视图本身仅本文件渲染用)。
struct CompatibilityChapterText: View {
    let text: String
    /// 首章在整份解读里的位置(付费文自己从第一章编起,页面上接着免费章往下数)。
    let firstPosition: Int
    /// 整份解读的总章数。
    let total: Int
    /// 上面已有别的章(或它们的占位):首章前也要隔一条线。
    var continuesPage = false

    // 间距(2026-12-25 按用户批准的对比图逐段量过)。SwiftUI 的行距只加在行与行之间,
    // 段首段尾不留;英文行距大,少的那半行要在这里补上,否则比对比图挤。
    private static var isChinese: Bool { AppLanguage.current.isChinese }
    /// 上一章末行到分隔线;分隔线到下一章;页首短线到第一章。
    static let chapterSpacing: CGFloat = 47
    private static let chapterTopSpacing: CGFloat = 37
    private static let firstChapterSpacing: CGFloat = 41
    /// 「第几章」到章名;章名到第一段;段与段;段首句到正文。
    private static var labelToTitle: CGFloat { isChinese ? 3 : 6 }
    private static var titleToText: CGFloat { isChinese ? 28 : 30 }
    private static var paragraphSpacing: CGFloat { isChinese ? 32 : 35 }
    private static var leadToBody: CGFloat { isChinese ? 8 : 13 }

    /// 章节:大写数字编号 + 章名 + 正文段落(空行分段)。
    struct Chapter: Equatable {
        let numeral: String
        let title: String
        let paragraphs: [String]
    }

    /// 标题行解析产物;nil = 全文无标题行(调用方退整段)。
    /// lead = 首个标题行之前的正文(引言,v4 契约下通常为空,防御保留)。
    static func parse(_ text: String) -> (lead: String?, chapters: [Chapter])? {
        var leadLines: [String] = []
        var chapters: [Chapter] = []
        var numeral = ""
        var title = ""
        var paragraph: [String] = []
        var paragraphs: [String] = []

        func flushParagraph() {
            if !paragraph.isEmpty {
                // 段内保留原始换行(en 单词间距/中文完整性都保真,不拼接),
                // 空行才是段落边界
                paragraphs.append(paragraph.joined(separator: "\n"))
                paragraph = []
            }
        }

        func flushChapter() {
            flushParagraph()
            if !title.isEmpty {
                chapters.append(Chapter(numeral: numeral, title: title, paragraphs: paragraphs))
                numeral = ""
                title = ""
                paragraphs = []
            }
        }

        for line in text.components(separatedBy: .newlines) {
            if let hit = Self.parseTitleLine(line) {
                flushChapter()
                numeral = hit.numeral
                title = hit.title
                continue
            }
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty {
                if title.isEmpty && chapters.isEmpty {
                    // 引言区空行:跳过(lead 单段呈现,不保留空行)
                } else {
                    flushParagraph()
                }
            } else {
                if title.isEmpty && chapters.isEmpty {
                    leadLines.append(line)
                } else {
                    paragraph.append(line)
                }
            }
        }
        flushChapter()

        guard !chapters.isEmpty else { return nil }
        let lead = leadLines.filter { !$0.isEmpty }.isEmpty
            ? nil
            : leadLines.joined(separator: "\n")
        return (lead, chapters)
    }

    /// 单行标题解析:zh「第X章 章名」(容错 :/:/无分隔)/ en "Chapter N Title"。
    /// 容忍 LLM 违约的 `**` 包裹与行首缩进。
    private static func parseTitleLine(_ line: String) -> (numeral: String, title: String)? {
        let zhNumeral: [Character: String] = [
            "一": "壹", "二": "贰", "三": "叁", "四": "肆",
            "五": "伍", "六": "陆", "七": "柒", "八": "捌",
        ]
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        // 去 ** 包裹(v3 时代模型习惯,防御)
        var body = trimmed
        if body.hasPrefix("**") { body = String(body.dropFirst(2)) }
        if body.hasSuffix("**") { body = String(body.dropLast(2)) }
        body = body.trimmingCharacters(in: .whitespaces)

        // zh:第X章[ ::]?章名
        if body.hasPrefix("第"), body.count >= 4 {
            let indexAfter = body.index(body.startIndex, offsetBy: 1)
            let zhangIndex = body.index(indexAfter, offsetBy: 1)
            if let numeral = zhNumeral[body[indexAfter]],
               body[zhangIndex] == "章" {
                let rest = String(body[body.index(after: zhangIndex)...])
                    .trimmingCharacters(in: CharacterSet(charactersIn: " \t：:"))
                if !rest.isEmpty {
                    return (numeral, rest)
                }
            }
        }

        // en:Chapter N[.::]? Title
        // 2026-09-28 修复:序号后粘着分隔符("Chapter 1: Title" 的 "1:"、"Chapter 1. Title"
        // 的 "1.")原实现 Int(parts[1]) 恒 nil → 整篇退化成无分章单块;trim 作用于
        // 序号而非标题(zh 分支同款字符集)。
        let parts = body.split(separator: " ", maxSplits: 2, omittingEmptySubsequences: true)
        if parts.count == 3, parts[0] == "Chapter",
           let n = Int(parts[1].trimmingCharacters(in: CharacterSet(charactersIn: ".：:"))),
           (1...8).contains(n) {
            let numeralEn = ["壹", "贰", "叁", "肆", "伍", "陆", "柒", "捌"][n - 1]
            let rest = parts[2].trimmingCharacters(in: CharacterSet(charactersIn: ".：:"))
            if !rest.isEmpty {
                return (numeralEn, rest)
            }
        }
        return nil
    }

    /// 空行分段(无标题行的整篇、标题前的引言用;章内正文由 `parse` 分好)。
    private static func paragraphs(in text: String) -> [String] {
        text.components(separatedBy: .newlines)
            .split(whereSeparator: { $0.trimmingCharacters(in: .whitespaces).isEmpty })
            .map { $0.joined(separator: "\n") }
    }

    // MARK: - 段首句

    /// 首句提成小标题的长度上限,按显示宽度计(汉字 2、其余 1),约四行。
    private static let leadWidthLimit = 140
    /// 后面带句点却不是句末的缩写(称呼是用户自己填的,可能是 "Dr. Wang")。
    private static let abbreviations: Set<String> = [
        "mr", "mrs", "ms", "dr", "st", "prof", "jr", "sr", "vs", "e.g", "i.e",
    ]

    /// 一段拆成「首句 + 其余」:首句排成小标题,其余排正文。纯排版,一个字不改。
    ///
    /// nil = 不拆,整段照正文排:全段只有一句 / 首句太长(排成小标题会压过章名)/
    /// 首句里的 `**`、`*`、`` ` `` 不成对(拆开后两半都会露出标记)。
    static func splitLeadSentence(_ paragraph: String) -> (lead: String, rest: String)? {
        let chars = Array(paragraph.trimmingCharacters(in: .whitespacesAndNewlines))
        guard let end = firstSentenceEnd(in: chars) else { return nil }
        let lead = String(chars[..<end])
        let rest = String(chars[end...]).trimmingCharacters(in: .whitespacesAndNewlines)
        let width = lead.unicodeScalars.reduce(0) { $0 + ($1.value >= 0x2E80 ? 2 : 1) }
        guard !rest.isEmpty, width <= leadWidthLimit, !hasUnpairedMarkup(lead) else { return nil }
        return (lead, rest)
    }

    /// 首句结尾的后一位(句末符连同收尾的引号、括号、加粗标记都归首句);nil = 没有句末。
    /// 引号、括号里的句号不算;西文句点另看 `endsLatinSentence`。
    private static func firstSentenceEnd(in chars: [Character]) -> Int? {
        var openPairs = 0
        var index = 0
        while index < chars.count {
            let char = chars[index]
            index += 1
            if "「『“（《(".contains(char) {
                openPairs += 1
            } else if "」』”）》)".contains(char) {
                openPairs = max(0, openPairs - 1)
            } else if openPairs == 0, "。！？.!?".contains(char) {
                while index < chars.count, "。！？.!?”’」』）)\"'".contains(chars[index]) {
                    index += 1
                }
                // 只收「关」标记:中文句间没有空格,紧跟着的 ** 可能是下一句的「开」
                while index < chars.count, "*`".contains(chars[index]),
                      hasUnpairedMarkup(String(chars[..<index])) {
                    index += 1
                }
                if "。！？".contains(char) || endsLatinSentence(chars, at: index) {
                    return index
                }
            }
        }
        return nil
    }

    /// 西文句末:后面是空白或段末、下一句不以小写起头,且前面不是编号、缩写或名字首字母。
    private static func endsLatinSentence(_ chars: [Character], at end: Int) -> Bool {
        guard end < chars.count else { return true }
        guard chars[end].isWhitespace else { return false }
        if let next = chars[end...].first(where: { !$0.isWhitespace }), next.isLowercase {
            return false
        }
        let words = chars[..<end].split(whereSeparator: \.isWhitespace)
        guard words.count > 1, let last = words.last else { return false }
        let bare = String(last).trimmingCharacters(in: .punctuationCharacters)
        let isInitial = bare.count == 1 && bare != "I" && bare.first?.isUppercase == true
        return !isInitial && !abbreviations.contains(bare.lowercased())
    }

    private static func hasUnpairedMarkup(_ text: String) -> Bool {
        let bold = text.components(separatedBy: "**").count - 1
        let asterisks = text.filter { $0 == "*" }.count - bold * 2
        let ticks = text.filter { $0 == "`" }.count
        return bold % 2 != 0 || asterisks % 2 != 0 || ticks % 2 != 0
    }

    // MARK: - 版面

    /// 正文比标题浅一档:首句先被看到,其余退后。
    private static let bodyInk = BaziTheme.ink.opacity(0.78)

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let (lead, chapters) = Self.parse(text) {
                if let lead, !lead.isEmpty {
                    paragraphStack(Self.paragraphs(in: lead))
                        .padding(.top, Self.firstChapterSpacing)
                }
                ForEach(Array(chapters.enumerated()), id: \.offset) { idx, chapter in
                    chapterView(
                        chapter, position: firstPosition + idx,
                        opensPage: idx == 0 && !continuesPage)
                }
            } else {
                // 老缓存/违约输出无标题行:没有章首可放,只按段落排,不丢内容
                paragraphStack(Self.paragraphs(in: text))
                    .padding(.top, Self.firstChapterSpacing)
            }
        }
        .fadeIn()
    }

    private func chapterView(
        _ chapter: Chapter, position: Int, opensPage: Bool
    ) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            if !opensPage {
                Hairline().padding(.top, Self.chapterSpacing)
            }
            chapterHeader(title: chapter.title, position: position)
                .padding(.top, opensPage ? Self.firstChapterSpacing : Self.chapterTopSpacing)
            paragraphStack(chapter.paragraphs)
                .padding(.top, Self.titleToText)
        }
    }

    /// 章首:「第一章 · 共六章」→ 章名,右侧淡墨大写章号(同命书阅读页章首,小一号)。
    private func chapterHeader(title: String, position: Int) -> some View {
        HStack(alignment: .top, spacing: 12) {
            VStack(alignment: .leading, spacing: Self.labelToTitle) {
                Text(L10n.DeepChain.chapterPosition(position, of: total))
                    .chapterLabelStyle()
                Text(title)
                    .chapterSectionTitleStyle()
                    .accessibilityAddTraits(.isHeader)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            // 宋体自带行高 1.437 倍,压回 46 高的框里
            Text(NumeralBadge.numeral(position))
                .font(BaziFont.brush(size: 46))
                .foregroundStyle(BaziTheme.ink.opacity(0.16))
                .fixedSize()
                .frame(height: 46)
                .padding(.trailing, -2)
                .accessibilityHidden(true)
        }
    }

    private func paragraphStack(_ paragraphs: [String]) -> some View {
        VStack(alignment: .leading, spacing: Self.paragraphSpacing) {
            ForEach(Array(paragraphs.enumerated()), id: \.offset) { _, paragraph in
                paragraphView(paragraph)
            }
        }
    }

    @ViewBuilder
    private func paragraphView(_ paragraph: String) -> some View {
        if let (lead, rest) = Self.splitLeadSentence(paragraph) {
            VStack(alignment: .leading, spacing: Self.leadToBody) {
                Text(MarkdownSanitizer.rendered(lead))
                    .chapterItemTitleStyle()
                    .multilineTextAlignment(.leading)
                    .accessibilityAddTraits(.isHeader)
                Text(MarkdownSanitizer.rendered(rest))
                    .chapterBodyStyle(Self.bodyInk)
            }
        } else {
            Text(MarkdownSanitizer.rendered(paragraph))
                .chapterBodyStyle(Self.bodyInk)
        }
    }
}
