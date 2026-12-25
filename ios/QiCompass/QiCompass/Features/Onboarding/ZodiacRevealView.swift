import SwiftUI

/// 生肖反馈屏(onboarding 第 3 屏,终态;提交成功后呈现)。
///
/// 设计事实源:repo 根 `生肖设计决策.md` Q4-Q21 + 2026-08-13 三屏重构 grill。
/// - **时序**(Q4 Z):oneshot 仪式(此屏)+ 低调常驻(ChartHeader 文字 + ProfileView 命主卡)
/// - **布局**(Q11 β → 2026-08-13 Q5 改):hero 压缩 ~140pt + 内容滚动 + CTA 钉底
///   [hero(印章图 + 主/次文字)→ 人格段落 → 好朋友 3 chips → 需磨合 1 chip
///    → 节点句(2026-10-19 替换日主 teaser)→ 收尾 hairline(立场微文案 2026-10-11 删除)]
/// - **主文字**(Q12 iii):`辰 · 龙`(中点分隔,宋体 display——S1b 起经 BaziFont 打包 QiSongti)
/// - **次文字**(Q13 C+ii):`乾造(男) · 庚辰年(2000)`(命理 + 公历双轨)
/// - **好朋友**(2026-08-13 Q3/Q4):六合 1 + 三合 2 = 3 个生肖 chip,墨青 jade(吉神色)
/// - **需磨合**(2026-08-13 Q4):六冲 1 个生肖 chip,中性灰(不用朱砂红,避免恐吓)
/// - **人格**(2026-08-13 Q6):12 生肖静态善意正面画像,1-2 句,ZodiacHelper.personalityText 取
/// - **CTA**(Q14 α,2026-08-31 改文案):手动点击「开始深度解析」→ onComplete(落地深度解析 tab)
/// - **动效**(Q15 B):盖章动效 — scale 0.8 → 1.05 (spring overshoot) → 1.0 + 朱砂光晕扩散
///   + 文字/内容错峰淡入;落定瞬间触发 HapticEngine.medium() 仪式感"砰"
/// - **暗色**(Q18 A):zodiac asset 走 Asset Catalog appearance set,系统自动选 light/dark variant
///   (2026-09-23:webp 被 actool 静默丢弃不进 Assets.car,已转**透明底 PNG**
///   ——「顶部空白 + chip 文字偏右」两个视觉 bug 的共同根因;见 ZodiacRevealTests)
/// - **失败路径**(Q19 A):此 view 不处理错误,数据由调用方保证完整(字段缺失视为开发期 bug)
/// - **2026-09-23 review 修复**:好朋友 chip 单行横排等宽(原 ViewThatFits 在 EN 长名下
///   掉竖排);需磨合 chip 改 hairline 无填充扁平标签(与 jade 淡填充一眼可分);
///   CTA 删过时 a11y hint;EN 副标/teaser 见 `ZodiacHelper.revealSubLabel` /
///   `revealDayMasterDisplay`
/// - **立春降级态**(S08,D10):`year_branch_zodiac == null`(立春交界日 + 时辰未知,
///   S02 年柱歧义)→ `ZodiacRevealMode.yearAmbiguous`:生肖/人格/好朋友/需磨合全部不展示
///   (**不猜**,两侧候选生肖都不给),一句如实告知 + 补时辰轻提示(D7 降级态例外触点,
///   S10 接线)+ CTA「继续」完成 onboarding(四柱页留白表达)。无盖章仪式(哇时刻未发生,
///   不表演),静穆 ink-in。正常路径(含无时辰但年柱确定的 ≈99.7% 用户)零变化。
///
/// **数据来源**:调用方(OnboardingView)从后端 `BaziResponse.yearBranchZodiac`(英文 asset name,
/// 如 `Dragon`)+ `year_branch_friends` / `year_branch_clash`(复用 branch_relations.py)
/// + `pillars.year.ganZhi` + `pillars.year.zhi` 推导参数。
/// 后端 `year_branch_zodiac` 由 `lunar_python` 按立春算,自动修复立春边界 bug。
struct ZodiacRevealView: View {
    /// 本命生肖英文名(如 "Dragon")。asset = "Zodiac_\(zodiac)",人格文案按此取。
    let zodiac: String
    /// 主文字(如 `辰 · 龙`)。
    let mainLabel: String
    /// 次文字(如 `乾造(男) · 庚辰年(2000)`)。
    let subLabel: String
    /// 好朋友英文生肖名(六合 1 + 三合 2 = 3 个,后端算)。
    let friendZodiacs: [String]
    /// 需磨合英文生肖名(六冲 1 个,后端算)。
    let clashZodiac: String
    /// 节点句成品文案(2026-10-19 拍板,替换 2026-09-23 日主 teaser:
    /// docs/生肖屏节点句设计决策.md——后端四规则各取最强 1 个的**过去**节点,
    /// 只属于本人的确定性陈述,D5 纯陈述零交互;OnboardingView 用
    /// `L10n.Onboarding.revealNodeSentenceText` 按拼好传入)。
    /// nil = 空池/规则缺席/老响应/kind 未知,该行诚实不渲染。默认 nil 兼容既有测试直构。
    var nodeSentence: String? = nil
    /// T6/T17(竞品差评对照):生肖口径说明行——K4(农历新年≠立春,优先)或
    /// K5(生于公历年立春前),**同屏最多一条**(任务书第二批 Review 检查点 5);
    /// 已拼好(`OnboardingView.lnyMismatchText` / `beforeLichunText`)。
    /// nil = 两条都不命中 → 不渲染,不猜。点击打开排盘口径说明页(带个性化行)。
    var lnyMismatchLine: String? = nil
    /// CTA 点击回调(进深度解析 tab,2026-08-31 改)。
    let onComplete: () -> Void
    /// S10 接线:立春降级态补时辰轻提示点击 → 打开补时辰 sheet(D7 被迫例外触点,
    /// OnboardingView 注入;nil = 无宿主(测试渲染)→ 纯文本)。
    var onAddHour: (() -> Void)? = nil

    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    /// T6:排盘口径说明页(生肖差异行点击入口)。
    @State private var showBasisSheet = false

    // MARK: - 动画 state(初始态 = 入场前)

    @State private var stampOpacity: Double = 0
    @State private var stampScale: CGFloat = 0.8
    @State private var haloOpacity: Double = 0
    @State private var haloScale: CGFloat = 0.85
    @State private var textOpacity: Double = 0
    @State private var ctaOpacity: Double = 0

    // MARK: - 视觉尺寸(2026-08-13 Q5:hero 压缩 ~140pt,内容滚动,CTA 钉底)

    /// 印章图尺寸。2026-08-13 从 280pt 压缩到 140pt(为下方人格/好友内容让出空间)。
    private let stampSize: CGFloat = 140
    /// 光晕直径,比印章大一圈让扩散可见。
    private let haloSize: CGFloat = 160
    /// chip 内生肖小图尺寸(2026-09-23 从 28 收到 20 给 EN 长名 "Rooster" 留字宽;
    /// 2026-12-25 用专用小图 `ZodiacChip_*` 并回调到 24,375pt 宽屏仍放得下)。
    /// 须与 `tools/build_zodiac_chip_icons.py` 的 `POINT_SIZE` 一致(小图与屏幕像素 1:1)。
    private let chipImageSize: CGFloat = 24

    // MARK: - 展示模式(S08,D10 年柱歧义降级)

    /// `year_branch_zodiac == null` → 立春降级态;判据单一事实源在
    /// `ZodiacRevealMode.resolve`(纯函数,三分支测试覆盖)。
    private var revealMode: ZodiacRevealMode {
        ZodiacRevealMode.resolve(zodiac: zodiac)
    }

    var body: some View {
        ZStack {
            BaziTheme.paper.ignoresSafeArea()

            VStack(spacing: 0) {
                ScrollView {
                    if revealMode == .yearAmbiguous {
                        degradedContent
                    } else {
                        fullContent
                    }
                }

                // MARK: CTA(Q14 α,焦墨手动按钮,钉底部不进滚动;
                // S08 降级态换「继续」文案,完成 onboarding 进 App。
                // 2026-09-23 review:删过时 accessibilityHint「查看你的今日运势」——
                // CTA 08-31 起落地深度解析,且硬编码中文对 EN VoiceOver 是噪音)
                ctaButton
            }
        }
        .task {
            if revealMode == .yearAmbiguous {
                await playDegradedAnimation()
            } else {
                await playStampAnimation()
            }
        }
    }

    // MARK: - 正常态内容(与 S08 之前逐字不变;S05 人格留白分支随降级态整体迁走)

    private var fullContent: some View {
        VStack(spacing: BaziTheme.Spacing.lg) {
            stampComposition
                .padding(.top, BaziTheme.Spacing.xxl)

            // MARK: 主/次文字(Q12 iii + Q13 C+ii)
            VStack(spacing: BaziTheme.Spacing.xs) {
                Text(mainLabel)
                    .font(BaziFont.display(size: 40))
                    .foregroundStyle(BaziTheme.ink)
                Text(subLabel)
                    .font(BaziFont.body(size: 15))
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            .opacity(textOpacity)

            // MARK: T6 农历新年口径对照(K4;subLabel 下、人格段落上)
            // 出生在立春与正月初一之间的人,大众生肖网站的生肖与本盘差一年——
            // 一句对照说清「口径不同,不是算错」,点击打开排盘口径说明页
            // (个性化行挂在「为什么生肖和其他网站不一样?」一节正文后)
            if let lnyMismatchLine {
                Button {
                    HapticEngine.light()
                    showBasisSheet = true
                } label: {
                    Text(lnyMismatchLine)
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.horizontal, BaziTheme.Spacing.md)
                }
                .buttonStyle(.plain)
                .opacity(textOpacity)
                .sheet(isPresented: $showBasisSheet) {
                    ChartBasisSheet(lnyMismatchLine: lnyMismatchLine)
                }
            }

            // MARK: 人格段落(2026-08-13 Q6:无标题,紧接主标)
            // S08:full 态由 `ZodiacRevealMode.resolve` 保证 zodiac 已知,
            // `personalityText` 不会触发 fatalError(判空谓词同源)
            Text(ZodiacHelper.personalityText(forZodiac: zodiac))
                .font(BaziFont.body(size: 15))
                .foregroundStyle(BaziTheme.ink)
                .lineSpacing(6)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .opacity(textOpacity)

            // MARK: 好朋友(2026-08-13 Q3/Q4:六合+三合,jade 吉神色)
            section(
                title: L10n.Onboarding.revealFriendsTitle,
                content: {
                    chipRow(friendZodiacs, tint: BaziTheme.jade)
                }
            )
            .opacity(textOpacity)

            // MARK: 需磨合(2026-08-13 Q4:六冲,中性灰不恐吓;2026-09-23 review:
            // 与好朋友仅 8% 透明度底色之差肉眼难辨,改 hairline 描边无填充的扁平标签)
            section(
                title: L10n.Onboarding.revealClashTitle,
                content: {
                    zodiacChip(clashZodiac, tint: BaziTheme.inkMuted)
                }
            )
            .opacity(textOpacity)

            // MARK: 节点句(2026-10-19 拍板,替换 2026-09-23 日主 teaser:
            // 只属于本人的确定性过去节点,规则名进文案=任何从业者可复核,
            // 这是与冷读的分界线;2026-10-20 拍板样式升 body 13 宋体——
            // 内容从引流提示升级为命局事实,字号同步升半档。nil = 诚实不渲染)
            if let nodeSentence {
                Text(nodeSentence)
                    .font(BaziFont.body(size: 13))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.horizontal, BaziTheme.Spacing.md)
                    .opacity(textOpacity)
            }

            // MARK: 收尾 hairline(2026-10-11 拍板:立场微文案整行删除——原文案
            // 工程视角直译"喜忌由规则判，AI 只润色",生硬且无引导作用;立场完整版
            // 三条仍在 Profile 关于页「为什么可信」,此屏只留分隔线收尾)
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
                .opacity(textOpacity)
                .padding(.top, BaziTheme.Spacing.sm)
        }
        .padding(.horizontal, BaziTheme.Spacing.xl)
        .padding(.bottom, BaziTheme.Spacing.lg)
    }

    // MARK: - 立春降级态内容(S08,D10 年柱歧义;一句告知 + 一个动作)

    /// 降级态 = 印章之位空着(dashed hairline 圆位,与 PillarsTable 未知柱同语义:
    /// 留白是水墨表达**不是错误提示**)+ 一句如实告知 + 补时辰轻提示。
    /// 生肖/人格/好朋友/需磨合(全部从年支出)一律不渲染,两侧候选生肖都不给(不猜);
    /// 无朱砂光晕、无盖章动效、无 haptic——哇时刻未发生,不表演(降级文案克制)。
    private var degradedContent: some View {
        VStack(spacing: BaziTheme.Spacing.lg) {
            // 留白圆位:dashed 圆环 = 印章之位空着(VoiceOver 由下方告知句负责朗读)
            Circle()
                .stroke(
                    BaziTheme.hairlineDashed,
                    style: StrokeStyle(lineWidth: 1, dash: [4, 3])
                )
                .frame(width: stampSize, height: stampSize)
                .padding(.top, BaziTheme.Spacing.xxl)
                .opacity(stampOpacity)
                .accessibilityHidden(true)

            // 告知句(一句,如实;主/次文字不再渲染——主标即生肖本身,年干支亦歧义)
            Text(L10n.Onboarding.revealYearAmbiguousNotice)
                .font(BaziFont.display(size: 20))
                .foregroundStyle(BaziTheme.ink)
                .lineSpacing(8)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, BaziTheme.Spacing.md)
                .opacity(textOpacity)

            // 补时辰轻提示(D7 降级态例外触点——被迫告知;「一个动作」)
            // S10 已接线:点击进补时辰 sheet(只补时辰,不重填全表;onAddHour 由
            // OnboardingView 注入。nil = 无宿主(测试渲染)→ 纯文本,无操作不 crash)
            Group {
                if let onAddHour {
                    Button {
                        HapticEngine.light()
                        onAddHour()
                    } label: {
                        Text(L10n.Onboarding.revealYearAmbiguousHint)
                            .font(BaziFont.caption(size: 12))
                            .foregroundStyle(BaziTheme.inkMuted)
                            .multilineTextAlignment(.center)
                    }
                    .buttonStyle(.plain)
                } else {
                    Text(L10n.Onboarding.revealYearAmbiguousHint)
                        .font(BaziFont.caption(size: 12))
                        .foregroundStyle(BaziTheme.inkMuted)
                        .multilineTextAlignment(.center)
                }
            }
            .contentShape(Rectangle())
            .opacity(textOpacity)

            // 收尾 hairline(与正常态同一收尾;2026-10-11 立场微文案删除,同上)
            Rectangle()
                .fill(BaziTheme.hairline)
                .frame(height: 0.5)
                .opacity(textOpacity)
                .padding(.top, BaziTheme.Spacing.sm)
        }
        .padding(.horizontal, BaziTheme.Spacing.xl)
        .padding(.bottom, BaziTheme.Spacing.lg)
    }

    // MARK: - CTA(钉底部不进滚动;正常态「开始深度解析」/ 降级态「继续」)

    private var ctaButton: some View {
        Button(action: {
            HapticEngine.medium()
            onComplete()
        }) {
            Text(
                revealMode == .yearAmbiguous
                    ? L10n.Onboarding.revealCTADegraded
                    : L10n.Onboarding.revealCTA
            )
            .font(BaziFont.button())
            .foregroundStyle(BaziTheme.onInkDeep)
            .frame(maxWidth: .infinity)
            .padding(.vertical, BaziTheme.Spacing.md)
            .background(BaziTheme.inkDeep, in: RoundedRectangle(cornerRadius: 5))
        }
        .opacity(ctaOpacity)
        .padding(.horizontal, BaziTheme.Spacing.xl)
        .padding(.top, BaziTheme.Spacing.sm)
        .padding(.bottom, 24)
    }

    // MARK: - 印章组合(圆环生肖图 + 朱砂光晕)

    /// 印章 = 圆环生肖图 + 朱砂光晕。光晕在印章落定时从中心扩散消散,
    /// 呼应中国传统印章的"盖戳"物理动作。
    private var stampComposition: some View {
        ZStack {
            // 朱砂光晕(Q15:Circle stroke + scale 扩散 + opacity 消散)
            Circle()
                .stroke(BaziTheme.cinnabar.opacity(0.5), lineWidth: 1)
                .frame(width: haloSize, height: haloSize)
                .scaleEffect(haloScale)
                .opacity(haloOpacity)

            // 圆环生肖图(Q8/Q18:细线 stroke + 圆环外框,asset 已含外观)
            // accessibilityLabel 不加在图上:下方 Text(mainLabel) 已被 VoiceOver 读出,
            // 图再贴同名 label 会"辰 龙"读两次。整个组合对 VoiceOver 隐藏,主/次文字负责朗读。
            Image("Zodiac_\(zodiac)")
                .resizable()
                .scaledToFit()
                .frame(width: stampSize, height: stampSize)
                .scaleEffect(stampScale)
                .opacity(stampOpacity)
        }
        .accessibilityElement(children: .ignore)
        .frame(width: haloSize + 40, height: haloSize + 40)
    }

    // MARK: - 区块(chip 行标题)

    /// 小标题 + 内容。标题 caption semibold inkMuted,低调不抢主标。
    private func section<Content: View>(
        title: String,
        @ViewBuilder content: () -> Content
    ) -> some View {
        VStack(spacing: BaziTheme.Spacing.sm) {
            Text(title)
                .font(BaziFont.caption(size: 12))
                .fontWeight(.semibold)
                .foregroundStyle(BaziTheme.inkMuted)
            content()
        }
    }

    // MARK: - 生肖 chip(小图 + 名)

    /// chip 行(2026-09-23 review 改):**单行横排等宽**——原 ViewThatFits 在 EN
    /// 长名(Rooster + 28pt 图)下量宽失败掉竖排,三个胶囊竖排且宽度各异显乱;
    /// 等宽 flex 行保证稳定一行,`minimumScaleFactor` 兜最窄屏(SE)文字溢出。
    private func chipRow(_ names: [String], tint: Color) -> some View {
        HStack(spacing: BaziTheme.Spacing.sm) {
            ForEach(names, id: \.self) { zodiacChip($0, tint: tint, expanded: true) }
        }
    }

    /// Capsule chip(设计系统:Capsule 只留给 chip)。
    /// - 好朋友(expanded = true):jade 淡填充 + 描边,整行等宽(2026-08-13 Q3/Q4)
    /// - 需磨合(expanded = false):hairline 描边**无填充**的扁平标签
    ///   (2026-09-23 review:原 jade@8% vs inkMuted@8% 底色差异肉眼难辨;
    ///   无填充 + hairline 一眼可分,同时降低「像可点击按钮」的误读)
    private func zodiacChip(_ name: String, tint: Color, expanded: Bool = false) -> some View {
        HStack(spacing: 6) {
            // 专用小图:512px 细线原图直接缩到这里,线条会断成碎点(2026-12-25 真机截图)。
            // template 图,颜色随 ink token,暗色自动反转。
            Image("ZodiacChip_\(name)")
                .renderingMode(.template)
                .resizable()
                .scaledToFit()
                .frame(width: chipImageSize, height: chipImageSize)
                .foregroundStyle(BaziTheme.ink)
            Text(ZodiacHelper.displayName(forZodiac: name))
                .font(BaziFont.body(size: 14))
                .fontWeight(.medium)
                .foregroundStyle(expanded ? BaziTheme.ink : BaziTheme.inkMuted)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .padding(.horizontal, expanded ? BaziTheme.Spacing.sm : BaziTheme.Spacing.md)
        .padding(.vertical, BaziTheme.Spacing.sm)
        // frame 在 background 之前:expanded 时胶囊跟着拉满整格,而非居中窄条
        .frame(maxWidth: expanded ? .infinity : nil)
        .background {
            if expanded {
                Capsule().fill(tint.opacity(0.08))
            }
        }
        .overlay {
            Capsule().stroke(
                expanded ? tint.opacity(0.35) : BaziTheme.hairline,
                lineWidth: 0.5
            )
        }
        .accessibilityElement(children: .combine)
    }

    // MARK: - 降级态动效(S08)

    /// 降级态动效(S08):静穆 ink-in,三拍错峰(圆位 → 告知句 → CTA)。
    /// **无**盖章 spring、**无**朱砂光晕、**无** haptic「砰」——哇时刻未发生不表演;
    /// 取消语义与 `playStampAnimation` 一致(`.task` disappear 取消,后续 phase 不执行)。
    /// Reduce Motion:全部直出。
    private func playDegradedAnimation() async {
        guard !reduceMotion else {
            stampOpacity = 1
            textOpacity = 1
            ctaOpacity = 1
            return
        }
        withAnimation(.easeOut(duration: 0.4)) {
            stampOpacity = 1
        }
        if await !sleepOrCancel(.milliseconds(350)) { return }
        withAnimation(.easeOut(duration: 0.3)) {
            textOpacity = 1
        }
        if await !sleepOrCancel(.milliseconds(350)) { return }
        withAnimation(.easeOut(duration: 0.3)) {
            ctaOpacity = 1
        }
    }

    // MARK: - 盖章动效(Q15 B)

    /// 时序(总 ~1.15s):
    /// 1. t=0      — 印章 scale 0.8 + opacity 0;光晕 scale 0.85 + opacity 0
    /// 2. t=0-0.25s — 印章 spring 入场到 scale 1.05(dampingFraction=0.55 自然 overshoot)+ opacity 1;
    ///                光晕 opacity 0.6 显现
    /// 3. t=0.25s   — HapticEngine.medium() 仪式感"砰" + 印章开始落定到 1.0;
    ///                光晕开始扩散 scale 1.4 + 消散 opacity 0
    /// 4. t=0.55-0.85s — 主/次文字 + 内容区(人格/好友/微文案)淡入
    /// 5. t=0.85-1.15s — CTA 淡入
    ///
    /// **取消语义**:`.task` 在 view disappear 时被取消,`Task.sleep` 抛 `CancellationError`。
    /// 用 `sleepOrCancel` 显式捕获:返回 false 表示被取消,直接 return 后续 phase 不执行。
    /// 此时 view 已 disappear,state 停在中间态无视觉影响(避免静默吞异常,符合 CLAUDE.md)。
    ///
    /// **Reduce Motion**:跳过 spring / 错峰,所有元素直接显示(duration 压到 0.15s 仅做 opacity 过渡)。
    private func playStampAnimation() async {
        guard !reduceMotion else {
            // Reduce Motion:直接可见,无动效
            stampOpacity = 1
            stampScale = 1
            textOpacity = 1
            ctaOpacity = 1
            // 光晕仍然闪一下作为印章语义提示,但极短
            withAnimation(.easeInOut(duration: 0.15)) {
                haloOpacity = 0.6
            }
            if await !sleepOrCancel(.milliseconds(150)) { return }
            withAnimation(.easeInOut(duration: 0.15)) {
                haloOpacity = 0
            }
            return
        }

        // Phase 1:印章 spring 入场(0.8 → 1.05 overshoot)+ 光晕显现
        withAnimation(.spring(response: 0.25, dampingFraction: 0.55)) {
            stampScale = 1.05
            stampOpacity = 1.0
        }
        withAnimation(.easeOut(duration: 0.2)) {
            haloOpacity = 0.6
        }

        if await !sleepOrCancel(.milliseconds(280)) { return }

        // Phase 2:落定 + 仪式触感 + 光晕扩散消散
        HapticEngine.medium()
        withAnimation(.easeOut(duration: 0.15)) {
            stampScale = 1.0
        }
        withAnimation(.easeOut(duration: 0.3)) {
            haloScale = 1.4
            haloOpacity = 0
        }

        if await !sleepOrCancel(.milliseconds(300)) { return }

        // Phase 3:主/次文字 + 内容区(人格/好友/微文案)淡入
        withAnimation(.easeOut(duration: 0.3)) {
            textOpacity = 1.0
        }

        if await !sleepOrCancel(.milliseconds(300)) { return }

        // Phase 4:CTA 淡入
        withAnimation(.easeOut(duration: 0.3)) {
            ctaOpacity = 1.0
        }
    }

    /// 显式处理 `Task.sleep` 的 `CancellationError`。
    /// 返回 true = 正常睡完,false = 被取消(CLAUDE.md "错误显式传播":不静默吞,由调用方决策)。
    private func sleepOrCancel(_ duration: Duration) async -> Bool {
        do {
            try await Task.sleep(for: duration)
            return true
        } catch {
            // 唯一抛出的是 CancellationError(.task 被 view disappear 取消)
            return false
        }
    }
}

// MARK: - Preview

#Preview {
    ZodiacRevealView(
        zodiac: "Dragon",
        mainLabel: "辰 · 龙",
        subLabel: "乾造(男) · 庚辰年(2000)",
        friendZodiacs: ["Rooster", "Rat", "Monkey"],
        clashZodiac: "Dog",
        nodeSentence: "2016 年（约 16 岁），流年冲你的日支——命理中标记个人变动的一年。",
        onComplete: { print("onComplete") }
    )
}

#Preview("Dark Mode") {
    ZodiacRevealView(
        zodiac: "Dragon",
        mainLabel: "辰 · 龙",
        subLabel: "乾造(男) · 庚辰年(2000)",
        friendZodiacs: ["Rooster", "Rat", "Monkey"],
        clashZodiac: "Dog",
        nodeSentence: "2016 年（约 16 岁），流年冲你的日支——命理中标记个人变动的一年。",
        onComplete: { print("onComplete") }
    )
    .preferredColorScheme(.dark)
}

// S08 立春降级态:zodiac 空串(OnboardingView 对 null 的传参)→ 不展示生肖内容
#Preview("Year Ambiguous (S08)") {
    ZodiacRevealView(
        zodiac: "",
        mainLabel: "—",
        subLabel: "坤造(女) · —年(1990)",
        friendZodiacs: [],
        clashZodiac: "",
        onComplete: { print("onComplete") }
    )
}
