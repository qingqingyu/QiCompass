import SwiftUI

/// 根 TabView:四 Tab(今日运势 / 深度解析 / 合盘 / 我的)。
/// 视觉 token(DESIGN.md §现代东方极简 · 宋瓷气质):主背景极浅暖白 `#FDFCFA`,主强调朱砂 `#C33B3B`。
///
/// 2026-08-01 grill-me 决策:
/// - 默认 Tab 改为 `.dailyFortune`(原 `.deepAnalysis`)。今日运势是视觉入口 + 高频回访。
/// - Tab 顺序:今日运势在最左(默认选中位置),深度解析第二,合盘第三,**"我的"第四**(决策 #17)。
///
/// 2026-08-13 onboarding 三屏重构:
/// - 6 屏压成 3 屏:Welcome → 出生表单 → 生肖反馈(终态屏)。
/// - showOnboarding 与 hasSeenOnboarding 解耦:hasSeenOnboarding 只做「下次启动还弹不弹」
///   gate;引导的显示由 showOnboarding 独立控制。提交成功 → hasSeenOnboarding=true(修复
///   "反馈屏 kill App → 重启重走 onboarding → 重复排盘" bug);CTA 点击 → dismiss + 落地深度解析(2026-08-31 改,原今日运势)。
///
/// 监听 `.switchTab` Notification(决策 D3):合盘空态 CTA → 切到深度解析。
struct RootTabView: View {
    @EnvironmentObject private var env: AppEnvironment
    @State private var selectedTab: Tab = RootTabView.defaultTab

    /// 冷启动默认落地 Tab(2026-08-01 决策 #17:今日运势 = 视觉入口 + 高频回访)。
    /// 提为常量供测试钉死契约——时辰未知 S07 每日运势拦截的整个前提就是
    /// 「无时辰用户落地默认 Tab 第一屏不能白屏/422/crash」(onboarding CTA
    /// 2026-08-31 拍板改落 .deepAnalysis,但冷启动默认仍在此,见 onComplete 注释)。
    static let defaultTab: Tab = .dailyFortune
    @AppStorage("hasSeenOnboarding") private var hasSeenOnboarding = false

    /// onboarding 显示状态(2026-08-13 与 hasSeenOnboarding 解耦)。
    /// 启动时 !hasSeenOnboarding → true;反馈屏 CTA 点击 → false。
    @State private var showOnboarding = false

    /// 冷启动品牌转场(水墨孤本开机页,DESIGN.md §Motion)。每次冷启动播放,1.6s 内淡出。
    @State private var showSplash = true

    /// T12 + P1 修复(2026-11-24 外评):补授权未完成时**不挂载 TabView**——
    /// 此前 .sheet 悬浮时 Today tab 已 onAppear 自动起链生成解读,出生数据
    /// 先于同意外发到 AI。改为根级条件渲染:gate=true 只渲染 DataConsentSheet
    /// (全屏,无主 UI 可交互),同意后落盘翻 false 才挂载主界面。初始化直读
    /// UserDefaults(@AppStorage 包装属性在同类属性初始化时不可引用)。
    /// 单元测试宿主里不挂 tab 页(TASK-49 合入 main 后主仓全量实测):tab 页监听
    /// `viewedChartChanged` 后拿宿主自己的库 resolve,「没有自己的盘 → 清掉记录」会把测试刚写进
    /// `.standard` 的「正在看的别人的盘」记录清掉(每次 save 后 3ms 一条 clear,12 条假红)。
    /// 宿主式单元测试进程带 `XCTestConfigurationFilePath`,生产进程没有(`simctl launch`、
    /// XCUITest 启动的目标 App 进程 Xcode 26.6 实测都没有),行为不变。**只判键在不在**:
    /// 本机实测值是空串,改成判非空 / 判文件存在会让假红回来。测试都自己建视图,不依赖宿主的
    /// tab 页与它们的 onAppear 副作用。
    @State private var dataConsentGate = ProcessInfo.processInfo.environment["XCTestConfigurationFilePath"] != nil
        || (UserDefaults.standard.bool(forKey: "hasSeenOnboarding") && !DataConsent.isCurrent())

    enum Tab: Hashable {
        case dailyFortune
        case deepAnalysis
        case compatibility
        case profile

        /// 对应 .switchTab Notification 的 userInfo["tab"] 字符串。
        /// 集中映射,避免字符串散落在 post / 监听两侧。
        var switchKey: String {
            switch self {
            case .dailyFortune:  return "dailyFortune"
            case .deepAnalysis:  return "deepAnalysis"
            case .compatibility: return "compatibility"
            case .profile:       return "profile"
            }
        }
    }

    var body: some View {
        if dataConsentGate {
            // P1(2026-11-24):同意门——补授权完成前不挂载任何 tab/AI 链路。
            // DataConsentSheet 自带不可拒绝语义(原 sheet 形态 interactiveDismissDisabled),
            // 全屏渲染等价;背景铺 paper(Sheet 内部底色是 cardSurface)。
            ZStack {
                BaziTheme.paper.ignoresSafeArea()
                DataConsentSheet {
                    DataConsent.recordConsent()
                    dataConsentGate = false
                    AppLogger.app.info("DataConsentSheet 同意 → 记录落盘 version=\(DataConsent.currentVersion, privacy: .public),挂载主界面")
                }
            }
        } else {
            rootTabs
        }
    }

    private var rootTabs: some View {
        TabView(selection: $selectedTab) {
            DailyFortuneView()
                .tag(Tab.dailyFortune)
                .tabItem {
                    // 墨物线描四枚矢量图标(TabIcons.swift,2026-08-30 定稿),
                    // 模板渲染交系统着色:tint=ink 选中/系统次级灰未选中,深浅色自动反转
                    Label { Text(L10n.Tab.today) } icon: {
                        Image(uiImage: TabIcons.cachedToday).renderingMode(.template)
                    }
                }

            DeepAnalysisView()
                .tag(Tab.deepAnalysis)
                .tabItem {
                    Label { Text(L10n.Tab.deep) } icon: {
                        Image(uiImage: TabIcons.cachedDeep).renderingMode(.template)
                    }
                }

            CompatibilityView()
                .tag(Tab.compatibility)
                .tabItem {
                    Label { Text(L10n.Tab.hepan) } icon: {
                        Image(uiImage: TabIcons.cachedHepan).renderingMode(.template)
                    }
                }

            ProfileView()
                .tag(Tab.profile)
                .tabItem {
                    Label { Text(L10n.Tab.mine) } icon: {
                        Image(uiImage: TabIcons.cachedMe).renderingMode(.template)
                    }
                }
        }
        .tint(BaziTheme.ink)
        // 纸纹:全 App 一次,overlay 在内容上(multiply 混合,不挡交互)
        .overlay(PaperGrain())
        // 命书整链完成 toast(方案二,2026-10-11):前台完成时顶部浮现,
        // 点按跳深度解析;后台完成走系统通知(ChainCompletionNotifier)
        .overlay(alignment: .top) {
            ChainDoneToast()
        }
        // TASK-49.2:「已换回你自己的盘」底部提示(点「换回我的盘」不切页签,
        // 停在原来那一页,由根视图统一弹)
        .overlay(alignment: .bottom) {
            ReturnedToOwnToast()
        }
        // 冷启动品牌转场(DESIGN.md §Motion 三式:ink-in + stamp,1.6s 内淡出不阻塞)
        .overlay {
            if showSplash {
                SplashTransitionView(onFinished: { showSplash = false })
            }
        }
        .onAppear {
            // TASK-16(2026-11-27):删号时本机 entitlement 失效未完成的启动
            // 补偿——成功清标记,失败保留下次再试(删号后用户已是匿名态,
            // synchronizeFromBackend 不会再跑,不补偿则错误状态永久留存;
            // 标记带失败瞬间 txIds 快照,精确失效不误伤删号后的新购买)。
            env.entitlementStore.retryPendingLocalDeactivation()
            // TASK-32.8:上一次「修改出生信息」在改绑请求发出后没做完 → 重放
            // (重新排盘 + 以同一目标重放改绑 + 完成本机替换;失败保留下次再试)
            Task { await EditBirthRecovery.resumePending(environment: env) }
            // 首启 / 后续启动分流日志,便于定位"onboarding 没弹 / 反复弹"等异常
            AppLogger.app.info("RootTabView.onAppear hasSeenOnboarding=\(hasSeenOnboarding, privacy: .public) selectedTab=\(selectedTab.switchKey, privacy: .public)")
            // 2026-08-13:首启(未看过 onboarding)呈现三屏 onboarding。
            // showOnboarding 独立于 hasSeenOnboarding,提交成功不再自动 dismiss(否则反馈屏没机会展示)。
            // 不带转场直接铺满:首启第一眼就是欢迎页,由它画出墨圆,不先露出底下的主界面
            if !hasSeenOnboarding {
                var transaction = Transaction()
                transaction.disablesAnimations = true
                withTransaction(transaction) { showOnboarding = true }
            }
            // T12 + P1(2026-11-24):补授权分流已上移到 body 根级
            // (dataConsentGate 条件渲染)——sheet 形态挡不住 Today tab
            // 的自动起链,数据先于同意外发。此处仅留日志锚点。
            if dataConsentGate {
                AppLogger.app.warning("RootTabView.onAppear dataConsentGate=true 但主界面已挂载(理论不可达,检查 gate 初始化)")
            }
            // PR3.2:App 启动(若已登录)→ 后台静默 pull(同步云端命盘)
            Task { await env.syncManager.pull() }
            // D1 冷启动补同步:keychain 恢复登录态的路径不触发 onSignedIn
            //(该回调只挂在 exchange 成功链上),换设备/重装首启的云端
            // entitlement 无人拉回——已购内容锁死到下次登录。与命盘 pull 同款
            // 启动语义;失败由 synchronizeFromBackend 内部记日志(启动路径
            // 既定降级口径,不打扰启动,下次启动/登录再试)。
            if UserIdentity.isAuthenticated {
                Task { await env.entitlementStore.synchronizeFromBackend(apiClient: env.apiClient) }
            }
        }
        // 全屏而不是 sheet(2026-12-26):sheet 顶上会露出一条灰底,也压掉一截高度
        .fullScreenCover(isPresented: $showOnboarding) {
            OnboardingView(
                onComplete: {
                    // 反馈屏 CTA 点击 → chart 已存档。收起引导 + 落地深度解析
                    // (2026-08-31 用户拍板:新用户首落深度解析跑第一次解读;
                    //  冷启动默认 tab 仍为 .dailyFortune,2026-08-01 决策只动这一支)。
                    AppLogger.app.info("OnboardingView onComplete 触发 → 收起引导 + 落地 .deepAnalysis")
                    showOnboarding = false
                    selectedTab = .deepAnalysis
                },
                onChartArchived: {
                    // 提交成功(chart 已存档)即设 true:kill 重启后不再重走 onboarding,
                    // 避免重复排盘存档两张盘。反馈屏中途退出 = 错过 reveal 但可接受(盘已在)。
                    AppLogger.app.info("OnboardingView onChartArchived 触发 → hasSeenOnboarding=true")
                    hasSeenOnboarding = true
                }
            )
            .environmentObject(env)
        }
        .onReceive(NotificationCenter.default.publisher(for: .switchTab)) { note in
            // guard 失败也要打日志:之前 silent return,出问题排查无据
            guard let raw = note.userInfo?["tab"] as? String else {
                AppLogger.app.error("收到 .switchTab 通知但 userInfo 无 tab 字段，忽略 userInfoKeys=\(String(describing: note.userInfo?.keys), privacy: .public)")
                return
            }
            AppLogger.app.info("收到 .switchTab tab=\(raw, privacy: .public)")
            switch raw {
            case Tab.dailyFortune.switchKey:  selectedTab = .dailyFortune
            case Tab.deepAnalysis.switchKey:  selectedTab = .deepAnalysis
            case Tab.compatibility.switchKey: selectedTab = .compatibility
            case Tab.profile.switchKey:       selectedTab = .profile
            default:
                AppLogger.app.error(".switchTab 收到未知 tab=\(raw, privacy: .public)，忽略")
            }
        }
    }
}

// MARK: - BaziTheme

/// 命理主题视觉 token(DESIGN.md §水墨孤本 · 全局唯一色值事实源,2026-08-26 换轨)。
///
/// 所有 token 直接映射 DESIGN.md §Color 色板。五行色走 `ElementColors`。
/// Capsule 只留给 chip;其余圆角默认 4pt(见 `BaziTheme.Radius.sm`)。
/// **朱红纪律**:`cinnabar` 为印章级专用(SealStamp / 付费标 / 聚焦线 / 当前时辰点 / 在读态),
/// 禁止 CTA 与大面积底色;CTA 一律 `inkDeep` 底 + `onInkDeep` 字(成对使用,暗色反转)。
enum BaziTheme {
    // MARK: - DESIGN.md §Color 主事实源(Light + Dark 双值,夜宣纸配色)

    /// 动态色 helper:traitCollection 切换时自动 Light/Dark 反转。
    /// 色值仍集中在 RootTabView.swift 单文件,与 DESIGN.md §Color 一一对应(单一事实源)。
    /// internal:ElementColors.swift 等处的 BaziTheme 扩展共用同一实现,避免 dyn 散两份。
    static func dyn(_ light: Color, _ dark: Color) -> Color {
        Color(uiColor: UIColor { tc in
            tc.userInterfaceStyle == .dark ? UIColor(dark) : UIColor(light)
        })
    }

    /// 主背景。Light 国画旧宣纸(2026-08-31 换轨,原冷灰宣纸 #F3F1EC;今日运势 V1 画布拍板,
    /// 浮框结构依赖「底暗框亮」的层次)/ Dark 夜宣纸(2026-09-25 暗色走查拍板:冷调
    /// #141317 → 暖墨黑 #171412,与朱红/宣纸暖色系统一,见 DESIGN.md Decisions Log)。
    static let paper         = dyn(Color(red: 0xE7/255, green: 0xE2/255, blue: 0xD5/255),
                                   Color(red: 0x17/255, green: 0x14/255, blue: 0x12/255))
    /// sheet 底 / 残留卡底。水墨语言下卡片让位 hairline,此 token 逐步收缩到 sheet 与锁框。
    static let cardSurface   = dyn(Color(red: 0xF7/255, green: 0xF5/255, blue: 0xF0/255),
                                   Color(red: 0x21/255, green: 0x1E/255, blue: 0x1B/255))
    /// 今日 tab 专用暖白纸面(2026-11-21 试点,docs/design-ref/wuxing-styles/11-merged.html;
    /// 用户拍板仅今日 tab 生效——主页面 + 其 sheet,其余三 tab 维持全局 `paper` 不变;
    /// Dark 仍夜宣纸,与全局暗色一致。试点验收后再决定是否推全局)。
    static let todayPaper    = dyn(Color(red: 0xFA/255, green: 0xF8/255, blue: 0xF2/255),
                                   Color(red: 0x17/255, green: 0x14/255, blue: 0x12/255))
    /// 主文字。Light 浓墨(冷黑)/ Dark 米白(2026-09-25 随暖墨黑同步微暖,#E9E7E2 → #EAE6DF)。
    static let ink           = dyn(Color(red: 0x1C/255, green: 0x1B/255, blue: 0x1E/255),
                                   Color(red: 0xEA/255, green: 0xE6/255, blue: 0xDF/255))
    /// 弱说明文字。Light 2026-12-25 调深 #77726A → #5F5A52(宣纸上 3.7:1 → 5.3:1;
    /// 原值达不到小字 4.5:1 的可读线)。
    static let inkMuted      = dyn(Color(red: 0x5F/255, green: 0x5A/255, blue: 0x52/255),
                                   Color(red: 0x9B/255, green: 0x96/255, blue: 0x8C/255))
    /// 二级弱注(比 inkMuted 更弱的标签 / 元信息)。Dark 2026-09-25 提亮 #6E6A62 → #8E897F
    /// (原值对夜宣纸仅 ≈3.7:1,信息性文案夜里费力;新值 paper 上 ≈5.3:1 / cardSurface 上
    /// ≈4.8:1,与 inkMuted 仍拉开一档)。Light 2026-12-25 调深 #A5A098 → #68635B
    /// (宣纸上 2.0:1 → 4.6:1,刚过可读线;修订 10-28 b「维持 2.0:1」)。两档灰从此
    /// 靠得很近,主次靠字号,不靠再淡一档。
    static let inkMutedSecondary = dyn(Color(red: 0x68/255, green: 0x63/255, blue: 0x5B/255),
                                       Color(red: 0x8E/255, green: 0x89/255, blue: 0x7F/255))
    /// 焦墨 CTA 底 / enso 笔触。Dark 反转为米白底(与 onInkDeep 成对使用;2026-09-25 微暖)。
    static let inkDeep       = dyn(Color(red: 0x17/255, green: 0x16/255, blue: 0x1A/255),
                                   Color(red: 0xEA/255, green: 0xE6/255, blue: 0xDF/255))
    /// CTA 前景(inkDeep 的反色伴生 token;Dark 暖墨黑,与 paper 同源)。
    static let onInkDeep     = dyn(Color(red: 0xF3/255, green: 0xF1/255, blue: 0xEC/255),
                                   Color(red: 0x17/255, green: 0x14/255, blue: 0x12/255))
    /// 印章朱红。**印章级专用,禁止 CTA / 大面积底色**(DESIGN.md §Color)。Dark 提亮保持识别。
    static let cinnabar      = dyn(Color(red: 0xA8/255, green: 0x32/255, blue: 0x26/255),
                                   Color(red: 0xC2/255, green: 0x51/255, blue: 0x43/255))
    /// 朱砂淡(选中态底色,极少量场景)。opacity 跟随 cinnabar 自动反转。
    static let cinnabarSoft  = cinnabar.opacity(0.10)
    /// 次强调 / 吉向 / 好朋友 chip / 宜(墨青)。Dark 提亮保持识别。
    static let jade          = dyn(Color(red: 0x2F/255, green: 0x5E/255, blue: 0x4A/255),
                                   Color(red: 0x6F/255, green: 0xA0/255, blue: 0x8A/255))
    /// 三强调 / 水行 / 链接(黛墨蓝,降饱和)。Dark 提亮保持识别。
    static let daiBlue       = dyn(Color(red: 0x3D/255, green: 0x4A/255, blue: 0x5C/255),
                                   Color(red: 0x7E/255, green: 0x93/255, blue: 0xAC/255))
    /// 0.5-1pt hairline。opacity 跟随 ink 自动反转。
    static let hairline      = ink.opacity(0.18)
    /// 虚线 hairline(锁定框 / 临时态 / 未登录框,dash [4,3])。
    static let hairlineDashed = inkMuted.opacity(0.35)
    /// 错误 / 破坏性操作(iOS `.destructive` 习惯,与 cinnabar 同值,语义独立便于未来调色)。
    static let destructive   = dyn(Color(red: 0xA8/255, green: 0x32/255, blue: 0x26/255),
                                   Color(red: 0xC2/255, green: 0x51/255, blue: 0x43/255))
}

// MARK: - BaziTheme.Spacing / Radius

extension BaziTheme {
    /// 8pt 基准 spacing 网格(DESIGN.md §Spacing)。
    enum Spacing {
        static let xs: CGFloat = 4
        static let sm: CGFloat = 8
        /// compact-md,表格高密度场景专用(非标准 8pt 网格值,实测期批准)。
        static let cmd: CGFloat = 12
        static let md: CGFloat = 16
        static let lg: CGFloat = 24
        /// 引导流程各页与生辰表单的左右边距(非 8pt 网格值,2026-12-26 定稿)。
        static let page: CGFloat = 28
        static let xl: CGFloat = 32
        static let xxl: CGFloat = 48
    }
    /// 圆角克制层级(DESIGN.md §Layout)。
    enum Radius {
        /// 按钮 / 卡片默认。
        static let sm: CGFloat = 4
        /// 大卡片 / sheet。
        static let md: CGFloat = 8
        /// Modal。
        static let lg: CGFloat = 12
    }
}
