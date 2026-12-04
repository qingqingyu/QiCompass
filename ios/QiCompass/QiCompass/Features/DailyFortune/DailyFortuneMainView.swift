import SwiftUI

/// success 态主布局(**2026-11-21 视觉改版**,事实源 docs/design-ref/
/// wuxing-styles/11-merged.html;上一版 2026-10-15 B 稿光晕 hero 已退役):
/// 头部区(大字日 + 三行 meta + chips)→ 数字对开(峰值 vs 谷值,64pt 宋体)
/// → 纸上气泡场(五行力量,五枚淡染色圆)→ AI 解读(导语段,无卡片直接
/// 排纸面,2026-09-07 起进入即自动生成)→ 信号双栏 → 十二时辰谱 →
/// 宜/忌/明日三栏 → 居中页脚 →(时辰未知降级盘)末尾补时辰静默行。
/// 各块 ink-in 错峰入场(0/.08/.12/.16/.18/.20/.22/.24s)。
///
/// 2026-09-07 历史回看拔除(用户拍板「底部日期选择完全没必要」):
/// - 第二屏 7 日日期带 + 「更早」锁框 + 历史回看 sheet + 付费墙接线全部移除,
///   今日 tab 转为纯免费(MONETIZATION.md §每日运势历史回看 同步删节)
/// - `EntitlementStore.hasAnyActivePurchase` 唯一调用方(本文件的
///   refreshUnlockState)已随历史回看代码移除,该方法无存留调用方,同步删除
///
/// 不直接接 state machine,由 DailyFortuneView 切换后传入。
struct DailyFortuneMainView: View {
    @Bindable var vm: DailyFortuneViewModel
    let response: DailyFortuneResponse
    let interpretState: InterpretState
    let businessDate: Date
    let chartHash: String?
    let ziHourRule: String
    let onRefresh: () -> Void
    let onGenerateInterpret: () -> Void
    /// S10 补时辰触点(D7 触点 2):末尾静默行点击 → 打开补时辰 sheet(宿主
    /// DailyFortuneView 注入)。静默行不是弹窗,是可点的一行文字。
    let onAddHour: () -> Void
    /// S4c 问事钱包(AppEnvironment 持有;余额随作答/赎回/首查回写)
    let askWallet: AskWalletModel

    /// Live 作答组装需要 apiClient(PaywallView 同款 EnvironmentObject 取法)
    @EnvironmentObject private var env: AppEnvironment

    /// (2026-11-21 改版退役)光晕衬底 haloTopInset 随 HaloBackdrop 一并退出
    /// 布局;常量删除避免死代码。

    /// 滚动坐标空间名(S4 问事框距底探针用)。
    private static let scrollSpace = "todayScroll"

    // MARK: - 2026-11-21 改版派生值

    /// businessDate 是否「业务今天」(时辰谱当前标记只在今天显;历史缓存回看不标)。
    /// 与**业务日**比而非墙钟日:zi_next_day 规则 23:00 即滚日,23:00–00:00 窗口
    /// 页面已切新盘而墙钟还是昨天,按墙钟判会每小时每晚让当前时辰标记消失
    /// (2026-11-06 双 review「23:00 滚日窗口」同根 bug 类;该窗口本地时辰算出
    /// 早子时 0,对已滚日页面语义恰好正确)。
    private var isToday: Bool {
        let businessToday = BusinessDateCalculator.businessDate(
            now: .now, ziHourRule: ziHourRule)
        return Calendar.current.isDate(businessDate, inSameDayAs: businessToday)
    }

    /// 当前时辰下标(服务端恒 null,客户端按 ziHourRule 本地算;非今天 → nil)。
    private var effectiveCurrentHourIndex: Int? {
        guard isToday else { return nil }
        return response.currentHourIndex
            ?? BusinessDateCalculator.currentHourIndex(now: .now, ziHourRule: ziHourRule)
    }

    // MARK: - S4 问事窗状态(2026-10-25)

    /// 问事对话模型。换日/换盘重建(对话随旧盘走);解读仍在生成时先以
    /// 确定性候选兜底,解读落地且用户尚未开口(pristine)则刷新开场与候选,
    /// 开口后不再重置(见 syncAskModel)。
    @State private var askModel: DailyAskModel?
    /// S多会话(2026-11-04)协调器:会话簿记 + 抽屉列表 + 今日键(只读判定
    /// 单一事实源)。懒建——需 env.modelContainer.mainContext,属性 init 时
    /// 不可得;nil 只存活到首轮 syncAskModel。
    @State private var askStore: AskConversationStore?
    /// askModel 的数据身份(chartHash + dayPillar + businessDate):与现值
    /// 不符 = 换盘/换日。chartHash 必入键——日柱是日期的属性而非命盘的,
    /// 同日换盘 dayPillar/businessDate 都不变,缺它则旧盘对话残留。
    @State private var askDayKey: String?
    /// 聊天页是否拉起(fullScreenCover;拉起期间问事框强制不可见)。
    @State private var chatPresented = false
    /// S4c 问事框 0 次态的购买墙 sheet(C3 换真墙)。
    @State private var showAskPaywall = false
    /// 距底探针原始值 + 过阈布尔。原始几何放引用型 probe(属性写入不触发
    /// 视图失效),@State 只存过阈结果——探针值随滚动逐帧变化,直写 @State
    /// 会让整页 body 随滚动帧率重算(2026-10-27 实现审查 P1 修复);过阈
    /// (64pt 阈值两侧)才写 askAtBottom,body 只在跨越时失效一次。
    @State private var probe = TodayScrollProbe()
    @State private var askAtBottom = false

    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    /// 问事框可见性 = 几何过阈布尔(探针回传时已算好,含 viewport>0 首帧
    /// 守卫,见 TodayScrollProbe.atBottom)× 聊天页拉起强制收起
    /// (chatPresented 是离散事件,body 侧合并即随动)。
    private var askComposerVisible: Bool {
        askAtBottom && !chatPresented
    }

    /// 探针原始值更新后的过阈判定:只在跨越阈值时写 @State。
    private func updateAskAtBottom() {
        let atBottom = probe.atBottom()
        if atBottom != askAtBottom {
            askAtBottom = atBottom
        }
    }

    /// 同步问事模型:首建 / 换盘换日重建 / 同盘且未开口时随解读态刷新。
    /// 只在事件上下文调用(task/onChange/按钮回调),不在 body 里改 @State。
    /// S4c:上下文齐备(阶段 1 已完成 + chartHash + 出生信息原料)→ 组装
    /// LiveDailyAskAnswerer;缺 → ServicePending 降级(离线兜底路径)。
    @MainActor
    private func syncAskModel() {
        // S多会话:协调器懒建(需 env.modelContainer,属性 init 时不可得)
        if askStore == nil {
            askStore = AskConversationStore(context: env.modelContainer.mainContext)
        }
        let key = "\(chartHash ?? "nil")-\(response.dayPillar)-\(businessDate.timeIntervalSince1970)"
        if askModel == nil || askDayKey != key {
            askDayKey = key
            // 换盘/换日:store 侧重置活跃选择(旧盘旧日的选择不作数)
            askStore?.syncDay(chartHash: chartHash ?? "", dateKey: AskDayKey.of(businessDate))
            askModel = makeAskModel()
        } else if askModel?.isPristine == true {
            // 解读态变化(fetching → okFree 等):用户尚未开口,开场/候选/作答
            // 上下文可安全刷新;已开口则保对话不重置(作答与开口时所见一致)。
            // 已打的草稿随行保留——刷新的是盘面文案,不该吃掉用户输入。
            let draft = askModel?.draft ?? ""
            askModel = makeAskModel()
            if !draft.isEmpty { askModel?.draft = draft }
        }
    }

    /// 抽屉选择变化(切换 / 新开 / strip 重置)→ 按新选择重建当前模型。
    /// **守卫**(对抗审查 F1,multi-confirmed):新选择解析出的记录与当前
    /// 模型一致时不重建——否则首问落盘回告(register)或在飞期间 strip 重开
    /// 会把正在作答的模型换掉,回复气泡落不进用户眼前(记录里有、屏上没有)。
    /// 已知边缘:作答在飞时用户主动切到别的线再切回,新模型种入时回复未落
    /// 记录,气泡要重开该线才见——v1 接受(记录不丢),注释留痕。
    /// 草稿随行保留(镜像 syncAskModel pristine 分支:刷新的是选择,不该
    /// 吃掉用户输入;只读线不回填——回填了也发不出)。
    @MainActor
    private func rebuildAskModelForSelection() {
        let resolved = askStore?.resolveRecord()
        if let current = askModel {
            let sameRecord = current.record?.id == resolved?.id
            let bothTransient = current.record == nil && resolved == nil
            if sameRecord || bothTransient {
                return
            }
        }
        let draft = askModel?.draft ?? ""
        askModel = makeAskModel()
        if !draft.isEmpty, askModel?.isReadOnly != true {
            askModel?.draft = draft
        }
    }

    /// 组装问事模型(上下文快照在此时点定版):
    /// - birth 与 daily_fortune interpret 同源(服务端据此重算盘面,D4 B1)
    /// - daily_interpretation = 屏上所渲染五段正文的确定性重建
    /// - 任一要素缺失 → ServicePending 降级,不伪造作答
    @MainActor
    private func makeAskModel() -> DailyAskModel {
        let answerer: DailyAskAnswering
        var birth: BaziCalculateRequest?
        if let chartHash, vm.askChartPayload != nil {
            do {
                birth = try vm.askBirthRequest(chartHash: chartHash)
            } catch is ChartSnapshotStore.BirthRequestError {
                // 老快照缺出生信息原料(解读态此时已是「重新排盘」出口):预期态,
                // info 留痕,问事降级占位
                AppLogger.app.info(
                    "op=syncAskModel.birth_unavailable hash=\(chartHash, privacy: .public) — 老快照缺排盘入参，问事降级占位"
                )
            } catch {
                // payload 损坏等非预期失败:问事降级占位,错误留日志不吞
                AppLogger.app.error(
                    "op=syncAskModel.birth_unavailable hash=\(chartHash, privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
            }
        }
        if let chartHash, let birth {
            let context = DailyAskContext(
                contentHash: chartHash,
                birth: birth,
                targetDate: businessDate,
                dailyInterpretation: DailyAskContext.interpretationText(
                    for: interpretState,
                    relation: response.dayRelationToDayMaster
                )
            )
            answerer = LiveDailyAskAnswerer(apiClient: env.apiClient, context: context)
        } else {
            AppLogger.app.info(
                "op=syncAskModel.pending_fallback chartHash=\(chartHash != nil, privacy: .public) stage1=\(vm.askChartPayload != nil, privacy: .public) birth=\(birth != nil, privacy: .public)"
            )
            answerer = ServicePendingAskAnswerer()
        }
        // S多会话落盘材料:盘身份齐备(chartHash + store)才落盘;离线兜底
        // 缺盘身份 = 纯内存会话(现行为不变)。记录由 store 解析:显式选中
        // 优先(含往日只读回看),否则最近一条今日会话(strip 打开语义)。
        // **归属日用记录自己的 dateKey**(对抗审查 F2:往日线打开必须只读,
        // 传今天会让昨天的线可写、今天的作答写进昨天的记录);临时新线才
        // 用页面日刻章。
        let persistence: AskPersistence?
        let todayKeyProvider: () -> String
        if let askStore, let chartHash {
            let record = askStore.resolveRecord()
            let dateKey = record?.dateKey ?? AskDayKey.of(businessDate)
            persistence = AskPersistence(
                record: record,
                context: env.modelContainer.mainContext,
                chartHash: chartHash,
                dateKey: dateKey,
                onFirstTurn: { [weak askStore] registered in
                    askStore?.register(registered)
                },
                onTurn: { [weak askStore] in
                    askStore?.reload()
                }
            )
            // store 短暂缺位(视图重建窗口)不误判只读:回落 = 构建时归属日
            todayKeyProvider = { [weak askStore] in askStore?.todayKey ?? dateKey }
        } else {
            persistence = nil
            todayKeyProvider = { AskDayKey.of(Date()) }
        }
        return DailyAskModel.make(
            response: response,
            interpretState: interpretState,
            answerer: answerer,
            wallet: askWallet,
            persistence: persistence,
            todayKeyProvider: todayKeyProvider
        )
    }

    init(
        vm: DailyFortuneViewModel,
        response: DailyFortuneResponse,
        interpretState: InterpretState,
        businessDate: Date,
        chartHash: String?,
        ziHourRule: String,
        onRefresh: @escaping () -> Void,
        onGenerateInterpret: @escaping () -> Void,
        onAddHour: @escaping () -> Void,
        askWallet: AskWalletModel,
    ) {
        self._vm = Bindable(wrappedValue: vm)
        self.response = response
        self.interpretState = interpretState
        self.businessDate = businessDate
        self.chartHash = chartHash
        self.ziHourRule = ziHourRule
        self.onRefresh = onRefresh
        self.onGenerateInterpret = onGenerateInterpret
        self.onAddHour = onAddHour
        self.askWallet = askWallet
    }

    var body: some View {
        ScrollView {
            // alignment .leading(2026-10-01 真机截图修复):头部区是本列唯一的
            // 收缩包裹子视图(其余区块都有 maxWidth .infinity 贪宽),VStack 默认
            // .center 会把日期行+chips 整块水平居中(mockup 与 hero 都是左缘对齐)。
            VStack(alignment: .leading, spacing: 0) {
                // 离线查看角标(方案 step 6):网络失败 fallback 到本地缓存时显示。
                if vm.isOffline {
                    HStack(spacing: 6) {
                        Image(systemName: "wifi.slash")
                        Text(L10n.DailyFortune.mainOffline)
                    }
                    .font(.caption2)
                    .foregroundStyle(BaziTheme.inkMuted)
                    .frame(maxWidth: .infinity, alignment: .center)
                    .padding(.vertical, 6)
                    .padding(.bottom, 10)
                    .background(BaziTheme.ink.opacity(0.05), in: Capsule())
                }

                // ===== 头部区(D3 定稿:大字日 + 三行 meta + chips;2026-11-21
                // 改版:光晕衬底与 hero 宜忌退役出布局——宜忌随底部三栏走,
                // 对开数字紧随头部,见 DESIGN.md Decisions Log 2026-11-21)=====
                DailyHeaderSection(
                    businessDate: businessDate,
                    lunarDate: response.lunarDate,
                    dayPillar: response.dayPillar,
                    dayRelation: response.dayRelationToDayMaster,
                    dayChong: response.dayChong,
                    dayChongTargets: response.dayChongTargets,
                )
                .padding(.horizontal, 24)
                .padding(.top, 6)
                .inkIn()

                // ===== 数字对开 + 纸上气泡场(2026-11-21 改版,11-merged.html
                // .duel/.field):确定性力量分布(后端 day_element_strength,纯
                // 历法推算)+ 喜/忌小标(day_signal 规则引擎产物)。老后端/老
                // 快照缺键 → duel nil → 对开与气泡场一起隐藏(2026-08-15 教训:
                // payload 加字段必须可缺省)。=====
                if let strength = response.dayElementStrength,
                   !strength.isEmpty,
                   let duel = TodayStrengthDuel.make(strength: strength, daySignal: response.daySignal) {
                    TodayDuelSection(
                        duel: duel,
                        dayPillar: response.dayPillar,
                        dayRelation: response.dayRelationToDayMaster,
                    )
                    .padding(.horizontal, 24)
                    .padding(.top, 34)
                    .inkIn(delay: 0.08)

                    TodayBubbleFieldSection(
                        bubbles: TodayBubbleLayout.make(strength: strength, daySignal: response.daySignal),
                    )
                    .padding(.horizontal, 24)
                    .padding(.top, 30)
                    .inkIn(delay: 0.12)
                }

                // AI 解读(D5 定稿:无卡片底直接排纸面,页边距 24、hero 下 40
                // (2026-10-18 S3 纵向节奏,原 24);
                // S6 结构化今日洞察:v4 JSON 五段 + 确定性今日信号;2026-09-07 起
                // 进入即自动生成;2026-09-24 失败降级:AI 失败 → 引擎模板文案 +
                // 后台静默重试——降级小注维持现状,Retry 按钮 2026-10-06 拍板移除)。
                DailyInterpretationSection(
                    state: interpretState,
                    dayRelation: response.dayRelationToDayMaster,
                    dayElements: response.dayElements,
                    daySignal: response.daySignal,
                    signalNote: signalNote,
                    isSilentRetrying: vm.isSilentRetrying,
                    remainingReads: vm.remainingReads,
                    nextReset: vm.nextDailyReset,
                    onGenerate: onGenerateInterpret,
                )
                .padding(.horizontal, 24)
                .padding(.top, 40)
                .inkIn(delay: 0.16)

                // ===== 编辑导语下半(2026-11-21 改版,11-merged.html 下半):
                // 信号双栏 → 十二时辰谱 → 宜/忌/明日三栏。day_signal 空
                // (时辰未知/从格)→ 信号区不渲染(喜忌语义不编造);时辰谱与
                // 三栏是确定性数据,常驻。=====
                if let daySignal = response.daySignal, !daySignal.isEmpty {
                    TodaySignalColumnsSection(
                        daySignal: daySignal,
                        dayPillar: response.dayPillar,
                    )
                    .padding(.horizontal, 24)
                    .padding(.top, 32)
                    .inkIn(delay: 0.18)
                }

                if !response.hourPillars.isEmpty {
                    TodayHourLineSection(
                        hourPillars: response.hourPillars,
                        currentHourIndex: effectiveCurrentHourIndex,
                        isToday: isToday,
                    )
                    .padding(.horizontal, 24)
                    .padding(.top, 30)
                    .inkIn(delay: 0.20)
                }

                TodayBottomColumnsSection(
                    dayRelation: response.dayRelationToDayMaster,
                    tomorrow: response.tomorrowPreview,
                )
                .padding(.horizontal, 24)
                .padding(.top, 30)
                .inkIn(delay: 0.22)

                // 页脚免责声明(2026-10-18 S6 只留「解读仅供参照」——
                // 「乙丑日 · 偏财 · …」与头部信息重复,外评 L;居中、ink-faint)
                heroFootnote
                    .padding(.horizontal, 24)
                    .padding(.top, 36)
                    .inkIn(delay: 0.24)

                // S10 接线(D7 触点 2,「一行文字,不是弹窗」):仅时辰未知·日柱
                // 确定的降级版展示(判据 = vm.hourGate,单一事实源),点击进补时辰
                // sheet。静默态(「我确实不知道」)行保留可点击、文案降中性——
                // 入口在,提示不在。
                if vm.hourGate == .hourUnknownDayDetermined {
                    Button {
                        HapticEngine.light()
                        onAddHour()
                    } label: {
                        Text(vm.isHourUnknownAccepted
                             ? L10n.DailyFortune.degradedHintSilent
                             : L10n.DailyFortune.degradedHint)
                            .font(BaziFont.caption(size: 10.5))
                            .tracking(1)
                            .multilineTextAlignment(.center)
                            .foregroundStyle(BaziTheme.inkMutedSecondary)
                            .frame(maxWidth: .infinity)
                            .padding(.horizontal, 24)
                            .padding(.top, 26)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(L10n.DailyFortune.degradedHint)
                }
            }
            // D7:页脚滚动到底完整可见——tab 栏由系统 safe area 承担
            // (iOS 26 浮动 tab 实测参与 safe area,2026-09-19 验证),
            // 此处 32pt 为 tab 栏上方的呼吸留白。
            .padding(.bottom, 32)
            // S4 距底探针:0 高探针贴在内容底(含呼吸留白),报内容底在
            // 滚动坐标系里的 y;allowsHitTesting 防探针吃滚动子视图的手势。
            .overlay(alignment: .bottom) {
                GeometryReader { geo in
                    Color.clear.preference(
                        key: TodayContentBottomKey.self,
                        value: geo.frame(in: .named(Self.scrollSpace)).maxY
                    )
                }
                .frame(height: 0)
                .allowsHitTesting(false)
            }
        }
        .onAppear { Analytics.dailyFortuneViewed() }
        .coordinateSpace(name: Self.scrollSpace)
        .onPreferenceChange(TodayContentBottomKey.self) {
            probe.contentBottom = $0
            updateAskAtBottom()
        }
        // S多会话:抽屉选择变化(切换/新开/strip 重置/首问落盘回告)→
        // 按新选择重建当前模型(onChange 归一驱动,与消息流 onChange 同挂法)
        .onChange(of: askStore?.selection) { _, _ in
            rebuildAskModelForSelection()
        }
        // S4 视口高:距底剩余 = 内容底 − 视口高;尺寸变化(旋转/分屏)同步。
        // allowsHitTesting(false) 同底部探针——本层铺满 ScrollView 正面且
        // 纯测量,Color.clear 可命中,不关会截走全部内容点按(全仓前层
        // overlay 惯例:InkKit/Splash 等无一例外)。
        .overlay(
            GeometryReader { geo in
                Color.clear
                    .onAppear {
                        probe.viewportHeight = geo.size.height
                        updateAskAtBottom()
                    }
                    .onChange(of: geo.size.height) { _, height in
                        probe.viewportHeight = height
                        updateAskAtBottom()
                    }
            }
            .allowsHitTesting(false)
        )
        // S4 ① 问事窄条(2026-11-03 窄条化):滚到最底(< 64pt)从 tab 栏上方
        // 滑出,收在顶部不可见。出现/离开均走 spring(HTML transition .45s
        // cubic-bezier 的近似);reduce-motion 降级为纯淡入淡出(动效三式纪律)。
        .overlay(alignment: .bottom) {
            Group {
                if askComposerVisible {
                    DailyAskComposerStrip(
                        model: askModel ?? fallbackAskModel,
                        wallet: askWallet,
                        onOpen: {
                            HapticEngine.light()
                            // strip 打开语义 = 最近一条今日会话(回看完往日
                            // 线后重开不粘旧线)
                            askStore?.resetSelection()
                            syncAskModel()
                            chatPresented = true
                        },
                        // S4c 0 次加购形态:点条弹次数包购买墙(C3 真墙)
                        onBuyPack: { showAskPaywall = true }
                    )
                    .padding(.horizontal, 14)
                    .padding(.bottom, 12)
                    .transition(
                        reduceMotion ? .opacity : .opacity.combined(with: .move(edge: .bottom))
                    )
                }
            }
            .animation(
                .spring(response: 0.45, dampingFraction: 0.9),
                value: askComposerVisible
            )
        }
        // S4c 问事窄条 0 次态购买墙(AskPaywallView 真墙;买成功 dismiss,
        // 余额经 wallet 回写 → 问事框自动退出加购形态)
        .sheet(isPresented: $showAskPaywall) {
            AskPaywallView(
                viewModel: AskPaywallViewModel(
                    purchaseManager: env.purchaseManager,
                    onPurchaseSuccess: { showAskPaywall = false }
                )
            )
        }
        // S4 ② 聊天页:整页拉起,无 tab 栏;关闭后在底部则问事框重新滑出
        // (可见性计算含 chatPresented,fullScreenCover dismiss 自然重算)。
        .fullScreenCover(isPresented: $chatPresented) {
            if let model = askModel, let store = askStore {
                DailyAskChatView(
                    model: model,
                    wallet: askWallet,
                    store: store,
                    onClose: { chatPresented = false }
                )
            } else {
                // 防御:model 为 nil 时不可呈现空白整页(fullScreenCover 无
                // 下滑 dismiss,空内容 = 用户被困)。理论不可达(.task 先于
                // 任何交互),真发生则立即自愈收回。
                Color.clear.onAppear { chatPresented = false }
            }
        }
        .modifier(TodayScrollEdge())
        .refreshable { onRefresh() }
        .task {
            syncAskModel()
            // S4c 首查余额(懒铸造 3 次试用;失败显式日志,不阻断页面)
            await askWallet.refresh()
        }
        .onChange(of: interpretState) { _, _ in
            // 解读态落地/变化 → 未开口时刷新开场与候选(已开口保对话)
            syncAskModel()
        }
        .onChange(of: response.dayPillar) { _, _ in
            // 换日:整模型重建(含对话历史——旧盘的对话不留到新盘)
            syncAskModel()
        }
        .onChange(of: chartHash) { _, _ in
            // 换盘:同日换盘 dayPillar/日期都不变,直接监听 chartHash 触发
            // 重建——否则依赖 interpretState 变化间接触发,存在状态值巧合
            // 相等(如双盘都 dailyLimitReached 且 nextReset 相同)不 fire 的
            // 残余路径。key 仍是唯一裁决,这里只是敲门。
            syncAskModel()
        }
        .background(
            TimelineView(.periodic(from: .now, by: 60)) { _ in
                Color.clear.onAppear {
                    vm.checkBusinessDateChanged(
                        currentChartHash: chartHash,
                        ziHourRule: ziHourRule,
                    )
                    // C1(前台跨午夜):businessDate 连续不变时无键变/无 scenePhase
                    // 可乘,store 今日键会滞留昨日——昨日线仍可聊且被 auto 命中,
                    // 违反「不跨天续聊」。tick 顺手推键(store 只前进、幂等;
                    // 23:00 滚日窗口的墙钟回退由 store 内部只前进语义拦)。
                    askStore?.refreshTodayKey()
                }
            }
        )
    }

    /// 渲染兜底:task 尚未跑过(理论不可达——.task 在首帧后即刻执行)时
    /// 问事框也要有内容可画;只读不落 @State,随后 task 的真模型即刻接管。
    private var fallbackAskModel: DailyAskModel {
        makeAskModel()
    }

    // MARK: - hero 小注

    /// 今日信号降级注释(S6):信号空表 = 喜忌不可用时才注释。时辰未知盘
    /// (日柱确定)说「喜忌待补时辰」;hourKnown 且喜忌双空(从格)说
    /// 「特殊格局不下结论」;hourKnown 且喜忌非空但流日五行未命中 = 正常
    /// 无交集(后端 `_day_signal` 对无交集同样返回空表),不编注释只显五行。
    /// dayElements 为 nil(老后端/老快照)时信号行整体隐藏,注释无意义 → nil。
    private var signalNote: String? {
        guard response.dayElements != nil else { return nil }
        guard (response.daySignal ?? []).isEmpty else { return nil }
        if vm.hourGate == .hourUnknownDayDetermined {
            return L10n.DailyFortune.insightNoteHourUnknown
        }
        // 喜忌可用却无交集 → 不是降级,不显示;payload 缺失不臆断从格,同样不显示
        if vm.hasAvailableXiji == false {
            return L10n.DailyFortune.insightNoteSpecialPattern
        }
        return nil
    }

    /// 页脚免责声明(2026-10-18 S6 修订 10-01 D4):只显示
    /// L10n.DailyFortune.disclaimer(「解读仅供参照」)——「乙丑日 · 偏财 · …」
    /// 前两段与头部信息重复,拔除;居中、ink-faint 10.5、无字距。
    private var heroFootnote: some View {
        Text(L10n.DailyFortune.disclaimer)
            .font(BaziFont.caption(size: 10.5))
            .foregroundStyle(BaziTheme.inkMutedSecondary)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity, alignment: .center)
    }
}

// MARK: - iOS 26 底缘滚动边缘效果(2026-10-02 留白修复 §4)

/// Tab 栏下透出正文(2026-10-02 外评「透字显得脏」):iOS 26 浮动 Liquid
/// Glass tab 栏下正文透视属系统默认行为,改用系统滚动边缘效果收底——
/// **不手写 LinearGradient 盖 tab 栏**(DESIGN.md 禁渐变背景,且暗色易穿帮)。
/// 2026-10-18 S5:`.hard` → `.soft`(方案 §4 预留的回退分支已执行——真机
/// 外评 I:hard 在 tab 栏上方形成一条硬色带,与水墨纸面冲突,用户拍板)。
/// 部署目标 17.2:#available 之下 17/18 行为不变。其余三个 tab 同病,
/// 本轮只改今日页,另开任务(方案 §4)。
/// Bug7(2026-10-06 review 核实):`scrollEdgeEffectStyle` 是 iOS 26 SDK 独有
/// 符号,`#available` 只有运行时效果——Xcode 26 之前编译直接失败。外包
/// `#if compiler(>=6.2)`(Xcode 26 = Swift 6.2)做编译期门槛,老工具链
/// 走无效果分支,新工具链行为与原先完全一致。
private struct TodayScrollEdge: ViewModifier {
    func body(content: Content) -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26.0, *) {
            content.scrollEdgeEffectStyle(.soft, for: .bottom)
        } else {
            content
        }
        #else
        content
        #endif
    }
}

// MARK: - S4 距底探针原始值持有者(2026-10-27 审查 P1 修复)

/// 引用类型持有探针原始几何:属性写入不触发视图失效,过阈布尔才进 @State。
/// atBottom 内含 viewport>0 守卫——几何未回传前(remaining 按 0−0 算成
/// 0 < 64)不假判「在底部」,进页首帧在顶部不闪问事框(原 @State 版口径
/// 原样保留)。isChatPresented 由 body 侧合并,此处恒传 false(纯几何判定)。
@MainActor
private final class TodayScrollProbe {
    var contentBottom: CGFloat = 0
    var viewportHeight: CGFloat = 0

    func atBottom() -> Bool {
        viewportHeight > 0
            && DailyAskPresentation.composerVisible(
                remainingToBottom: contentBottom - viewportHeight,
                isChatPresented: false
            )
    }
}

// MARK: - S4 距底探针 PreferenceKey

/// 内容底在滚动坐标系里的 y(单探针,max 归并只为防御多探针形态)。
private struct TodayContentBottomKey: PreferenceKey {
    static var defaultValue: CGFloat = 0

    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = max(value, nextValue())
    }
}
