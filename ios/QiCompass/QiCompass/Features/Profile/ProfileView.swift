import SwiftUI
import SwiftData
import AuthenticationServices
import ObjectiveC
import UIKit

/// "我的" Tab(2026-08-01 grill-me 决策 #17 新增的第 4 个 Tab)。
///
/// 2026-10-01 Me 页合并版(外评「排版回设计稿 + 内容保真机」,spec:
/// `~/.gstack/projects/qingqingyu-QiCompass/designs/review-fix-20261001/me-final-spec.md`):
/// - **字距收敛(F1)**:全页 tracking 只剩 owner kicker 与 footer KNOWFATE
///   两处品牌指纹;区块标题从宽字距小标升级为 `display(17)` 浓墨锚点
///   (EN serif medium / zh 宋体),层级靠字号不靠字距
/// - **头部去徽章(F3)**:落款角标移除(EN 下挤断 metaLine 的 "Day/Master"),
///   登录态唯一落点 = 未登录登录盒(虚线框收组,F2 回归) /
///   已登录轻状态行(朱印「我」·已钤同步中)
/// - **名册(F4 → 2026-10-17 整节拔除)**:App 未上线无存量用户,单人单盘下
///   名册唯一会收集的是自己的历史版本盘(已由替换语义切断),整节 UI 删除
///   (rosterSection/编辑态/删除确认);v2 多人 UI 重做时再恢复。命主块改名
///   (linkToEdit/AliasEditView)保留。
/// - **设置(F5/F6)**:Language 行显示实际生效语言的 endonym;重置行文字回升浓墨。
///   子时换日设置行 2026-10-18 拔除——它是从未接线的死开关(@AppStorage 无消费方,
///   表单硬编码 zi_next_day,后端 Literal 也只收这一个值),二选一 UI 摆设与
///   「专业不忽悠」相悖;规则单一化(setSect(1),23:00 换日),真要支持另一学派
///   应在表单内按盘选择(仅 23:00-24:00 出生时浮现),不走全局默认值
///
/// 2026-09-04 「落款角标 · 一卷到底」重排(design-shotgun A 案拍板,事实源
/// `~/.gstack/projects/qingqingyu-QiCompass/designs/mine-tab-20260903/`):
/// 原生 List 分组 → ScrollView 开放长卷(hairline 分节,卡片让位),四项交互决策:
/// 0. **命主开放块**:生肖印 60 + alias 20pt + 生年·年柱干支·日主 meta,
///    整块可点 → push 盘面细目页(ChartDetailView,读查分离的「查」)
/// 1. **登录引导盒**(未登录/失败态):dashed 未钤印 + 官方 SIWA 按钮
///    (HIG/品牌规范锁样式,浓墨 .black 与 inkDeep 视觉同源)
/// 2. **名册**:UserSnapshotLink 全量存档(≠合盘名单,零联动)——
///    2026-09-05「＋ 新建命盘」入口移除(多人盘建盘归 v2),2026-10-17 整节
///    UI 拔除(替换语义后单人恒空;App 未上线无老用户存量可顾)
/// 3. **已购 / 设置 / 关于**:hairline 分节;已购行两行式——合盘 entitlement 追加
///    「A × B」归属行(compatibilityHash 反查 CompatibilitySnapshot,快照缺失降级单行不猜);
///    退出登录收进设置(弱化);
///    立场三行居中,隐私折叠,版本 + GeoNames 归属收关于节
///
/// 退化态:无 entitlements 时显示 placeholder 文案,不报错(状态显式表达);
/// 零盘态(重置后)本 Tab 只剩登录盒 + 设置/关于,登录入口不依赖命盘存在。
struct ProfileView: View {
    @EnvironmentObject private var env: AppEnvironment
    @Query(sort: \UserSnapshotLink.createdAt, order: .reverse)
    private var snapshotLinks: [UserSnapshotLink]

    @Query(sort: \Entitlement.purchasedAt, order: .reverse)
    private var entitlements: [Entitlement]

    /// 命主卡需要 ChartSnapshot 取 birthSolarTime / payload(生肖·年柱干支·时辰态)。
    @Query
    private var chartSnapshots: [ChartSnapshot]

    /// 已购归属:合盘 entitlement 的 contentHash = compatibilityHash,
    /// 反查 CompatibilitySnapshot 取 personAHash / personBHash 解析对级两端名。
    @Query
    private var compatSnapshots: [CompatibilitySnapshot]

    /// 重置命盘清空所有 SwiftData model(Q20 B)。
    @Environment(\.modelContext) private var context

    /// 重置命盘二次确认 alert 触发。
    @State private var showResetConfirm = false

    /// 重置命盘失败时显示的错误 alert 文案(CLAUDE.md 错误显式传播:不静默吞)。
    @State private var resetError: String?

    // MARK: - 账号删除(2026-11-24,Apple 5.1.1(v) 应用内删账号)
    /// 二次确认 confirmationDialog 触发。
    @State private var showDeleteAccountConfirm = false
    /// 删除流程错误 alert 文案(Apple 重认证取消/失败、后端 401/403/503、网络错)。
    @State private var deleteAccountError: String?
    /// 删除成功提示(登出后行已隐藏,toast 型一次性 alert)。
    @State private var deleteAccountDone = false
    /// TASK-16:删号成功但本机 entitlement 失效未完成(待下次启动重试)。
    @State private var deleteAccountLocalPending = false

    /// 关于节「隐私与数据」折叠态(默认收起,立场三行常驻)。
    @State private var showPrivacy = false
    /// 意见反馈 mailto 打不开(设备未配置邮件账户)时的提示开关。
    @State private var showFeedbackMailFailed = false
    @Environment(\.openURL) private var openURL

    /// 语言覆盖(D6:四档 system/zh/zh-hant/en;key 与 AppLanguage.overrideDefaultsKey
    /// 同字面量)。@AppStorage 直写 UserDefaults 存「用户选了什么」;生效语言读
    /// AppLanguage 启动快照(L1/F2)——重启前 App 保持旧语言,行下方常驻
    /// pending 小注;UI 文案经 AppleLanguages 镜像 + 重启生效(方案 A)。
    @AppStorage(AppLanguage.overrideDefaultsKey) private var languageOverride = "system"
    /// 语言切换后的「重启生效」alert(D6:方案 A 既定 UX,明示而非静默半生效)。
    @State private var showLanguageRestartAlert = false

    // MARK: 改名 state

    /// 待编辑 link(命主块「改名」触发 → 弹 AliasEditView)。
    @State private var linkToEdit: UserSnapshotLink?
    /// 看别人时的改名 sheet(TASK-49.2):别人的盘没有 link,不塞进 `linkToEdit`;
    /// 保存走 `ViewedChartPersistence.rename`,不 push 云端。
    @State private var showViewedAliasEdit = false
    /// 「看别人的盘」sheet VM(TASK-49.3;nil = 未打开)。
    @State private var viewOtherVM: ViewOtherChartViewModel?
    /// 「不是填错,我想看别人的盘」(TASK-49.4):确认框已按取消收尾,记下要带过去的表单;
    /// 外层「更正出生信息」弹层的 onDismiss 据此打开「看别人的盘」。两层弹层同一拍关掉会卡住,
    /// 所以分两拍走。
    @State private var viewOtherPrefill: DeepAnalysisViewModel?

    // MARK: 看别人的盘(TASK-49.2)

    /// 现在看的是哪张盘(`CurrentChartResolver`)。`@Query` 感知不到 UserDefaults,不能指望
    /// 它自动更新:在 onAppear / `viewedChartChanged` / `primaryChartReplaced` / link 集合
    /// 变化时自己刷新。
    @State private var current: CurrentChart?

    /// onboarding flag(RootTabView 用同 key 监听 onboarding sheet 触发)。
    /// 用 @AppStorage 而非 UserDefaults.standard 让 RootTabView 立即响应(避免 1 runloop 同步延迟)。
    @AppStorage("hasSeenOnboarding") private var hasSeenOnboarding = false

    // S10 补时辰升级闭环(D7 常驻入口:静默态下唯一保留的主动入口)
    /// 补时辰 sheet VM(nil = 未打开)。
    @State private var addHourVM: AddHourViewModel?
    /// 装配失败的人话文案(alert 显式报错,不静默不开)。
    @State private var addHourError: String?

    // MARK: 修改出生信息(TASK-32.8;sheet VM,nil = 未打开)
    @State private var editBirthVM: EditBirthViewModel?
    /// 装配失败的人话文案。
    @State private var editBirthError: String?

    var body: some View {
        NavigationStack {
            ZStack {
                BaziTheme.paper.ignoresSafeArea()
                ScrollView {
                    // 单次求值:命主信息(每次访问都 decode payload JSON,提取为局部
                    // let 避免 body 内多处 computed 反复 decode——沿袭旧 zodiacMode 注释的教训)。
                    let profile = profileModel
                    VStack(alignment: .leading, spacing: 0) {
                        if let primary = profile {
                            identityBlock(primary)
                            if primary.isOther {
                                // 看别人:描边「换回我的盘」放在原来那条细线的位置(TASK-49.2,
                                // 任务书 1.1:高 48 / 1pt inkDeep / 圆角 5 / 15pt / 左右 14)
                                InkOutlinedButton(title: L10n.Viewing.back, trailingChevron: true) {
                                    ViewedChartPersistence.returnToOwn()
                                }
                                .padding(.top, 6)
                                .padding(.bottom, 10)
                            } else {
                                sectionDivider
                            }
                            if primary.needsHour {
                                addHourRow(
                                    silenced: primary.isSilenced,
                                    hash: primary.snapshot.contentHash
                                )
                            }
                            editBirthRow(primary)
                            // 看别人的盘(TASK-49.3):有自己的盘才出现——本块只在有命主信息时渲染
                            viewOtherRow(primary)
                        }
                        // S2(2026-09-30 BP 评审 R4/R5):账号信息在命盘之后——
                        // 信息优先级 = 我的命盘 → 账号。F3(2026-10-01):
                        // 登录态唯一落点收口到这里——未登录 = 登录盒(虚线钤印 +
                        // Unsealed 说明),已登录 = 轻状态行(朱印「我」·已钤同步中),
                        // 状态永不挤头部。零盘态约束不变:登录盒不依赖命盘存在,
                        // 名盘全删空/重置后的未登录用户在本 Tab 仍要有登录入口
                        //(PaywallView 入口需先有命盘才可达,救不了零盘态)。
                        switch env.accountManager.state {
                        case .signedIn:
                            sealedStatusRow
                        case .signedOut:
                            loginBox(failedMessage: nil)
                        case .failed(let message):
                            loginBox(failedMessage: message)
                        case .loading:
                            EmptyView()
                        }
                        entitlementsSection
                        settingsSection
                        aboutSection
                        footer
                    }
                    .padding(.horizontal, 34)
                    .padding(.top, 6)
                    // 底 padding ≥96(2026-10-01 spec §三):浮动 tab 栏高度 + 间距,
                    // 保证 footer 在 tab 栏上方完整可见
                    .padding(.bottom, 96)
                }
            }
            // D2(2026-09-29 拍板):四 tab 统一去系统导航标题,防系统字体与水墨层打架;
            // 栏本身保留。sheet 内二级页自带标题,不受影响。
            // S10:补时辰 sheet(本 Tab 是仓库不是钩子,但静默态用户唯一主动入口在这)。
            // 关闭无额外刷新:@Query 自动响应存档/link 变化(补时辰 = 新 snapshot + 新 link)。
            .sheet(item: $addHourVM) { vm in
                AddHourSheet(
                    vm: vm,
                    onCancel: { addHourVM = nil },
                    onRecalculated: { _ in }
                )
            }
            // TASK-32.8:修改出生信息(排新盘 → 购买转移确认 → 替换当前盘 → 回到新盘)
            .sheet(item: $editBirthVM, onDismiss: {
                // 「不是填错」的第二拍:更正弹层收起后再开「看别人的盘」(表单带过去、称呼留空)
                if let prefill = viewOtherPrefill {
                    viewOtherPrefill = nil
                    openViewOtherSheet(prefillFrom: prefill)
                }
            }) { vm in
                EditBirthSheet(
                    vm: vm,
                    onCancel: { editBirthVM = nil },
                    onUnchanged: { editBirthVM = nil }
                )
            }
            .alert(
                L10n.EditBirth.errorAlertTitle,
                isPresented: Binding(
                    get: { editBirthError != nil },
                    set: { if !$0 { editBirthError = nil } }
                )
            ) {
                Button(L10n.Common.ok, role: .cancel) {}
            } message: {
                Text(editBirthError ?? "")
            }
            .alert(
                L10n.AddHour.errorAlertTitle,
                isPresented: Binding(
                    get: { addHourError != nil },
                    set: { if !$0 { addHourError = nil } }
                )
            ) {
                Button(L10n.Common.ok, role: .cancel) {}
            } message: {
                Text(addHourError ?? "")
            }
            .sheet(item: $linkToEdit) { link in
                AliasEditView(initialAlias: link.alias) { newAlias in
                    saveAlias(linkId: link.id, newAlias: newAlias)
                }
            }
            // TASK-49.3:看别人的盘(排盘 → 只换正在看的盘;不建 link、命书不动)
            .sheet(item: $viewOtherVM) { vm in
                ViewOtherChartSheet(vm: vm, onCancel: { viewOtherVM = nil })
            }
            // TASK-49.2:看别人时改名——改的是本机记录里的称呼,不动 link、不上云
            .sheet(isPresented: $showViewedAliasEdit) {
                AliasEditView(initialAlias: current?.otherAlias ?? "") { newAlias in
                    saveViewedAlias(newAlias)
                }
            }
            // TASK-49.2:现在看的是谁——`@Query` 感知不到 UserDefaults,四个刷新点自己挂。
            // resolver 自清时会同步再发 viewedChartChanged,第二次 resolve 已无记录即收敛
            .onAppear { refreshCurrentChart() }
            .onReceive(NotificationCenter.default.publisher(for: .viewedChartChanged)) { _ in
                refreshCurrentChart()
            }
            .onReceive(NotificationCenter.default.publisher(for: .primaryChartReplaced)) { _ in
                refreshCurrentChart()
            }
            .onChange(of: snapshotLinks.map(\.snapshotHash)) { _, _ in
                refreshCurrentChart()
            }
            // 双 .alert 修饰符:iOS 17.2+ 原生支持(部署目标满足)。
            // showResetConfirm 与 resetError 不会同时为 true(确认 alert dismiss 后才同步执行 resetAllData)。
            // resetError 赋值用 Task { @MainActor } 延迟一帧(见 resetAllData catch 分支),
            // 规避 iOS 17 连续两个 alert 在同一 runloop 内呈现被吞掉(经验性 workaround,非契约保证)。
            .alert(L10n.Profile.resetConfirmTitle, isPresented: $showResetConfirm) {
                Button(L10n.Common.cancel, role: .cancel) {}
                Button(L10n.Profile.resetConfirmAction, role: .destructive) { resetAllData() }
            } message: {
                // 域定义收口(2026-10-17):文案与 resetAllData 行为逐项对齐——
                // 合盘含名单;明示 登录/设置/购买 不受影响;同生辰重排已购自动恢复
                //(Entitlement 本地副本保留,匿名用户也能直接解锁)。
                // D2(2026-11-06):标题/长文案迁 L10n(en/zh-hant 此前漏收,裸中文
                // 直出)。按钮沿用既有通用键(cancel/下方 resetConfirmAction)。
                Text(L10n.Profile.resetConfirmMessage)
            }
            // 账号删除三 alert(同区双 alert iOS 17.2+ 支持,对齐 reset 系)
            .confirmationDialog(
                L10n.AccountDelete.confirmTitle,
                isPresented: $showDeleteAccountConfirm,
                titleVisibility: .visible
            ) {
                Button(L10n.AccountDelete.confirmButton, role: .destructive) {
                    Task { @MainActor in await performAccountDeletion() }
                }
                Button(L10n.AccountDelete.cancel, role: .cancel) {}
            } message: {
                Text(L10n.AccountDelete.confirmBody)
            }
            .alert(L10n.AccountDelete.failed, isPresented: Binding(
                get: { deleteAccountError != nil },
                set: { newValue in if !newValue { deleteAccountError = nil } }
            )) {
                Button(L10n.Common.ok, role: .cancel) {}
            } message: {
                Text(deleteAccountError ?? "")
            }
            // TASK-16:本机失效未完成时整句「改用」doneLocalPending 文案
            // (任务书语义 = 替换,不是叠加 message——否则「账号已删除。」读两遍)
            .alert(
                deleteAccountLocalPending
                    ? L10n.AccountDelete.doneLocalPending : L10n.AccountDelete.done,
                isPresented: $deleteAccountDone
            ) {
                Button(L10n.Common.ok, role: .cancel) {}
            }
            .alert(L10n.Profile.resetFailedTitle, isPresented: Binding(
                get: { resetError != nil },
                set: { newValue in if !newValue { resetError = nil } }
            )) {
                Button(L10n.Common.ok, role: .cancel) {}
            } message: {
                Text(resetError ?? "")
            }
        }
    }

    // MARK: - 命主开放块(可点 → 盘面细目页)

    /// 整块 NavigationLink(design-shotgun A 案:命主卡点击去向已拍板 = ChartDetailView)。
    /// request 由 `ChartSnapshot.archivedDisplayRequest` 重建(存档直读同源,仅展示用)。
    /// F3(2026-10-01):右上落款角标移除——EN 下角标挤占文字列宽,metaLine 断在
    /// "Day/Master" 中间,且「未封存」状态与登录盒重复;登录态唯一落点 = sealedStatusRow。
    private func identityBlock(_ primary: PrimaryProfileInfo) -> some View {
        HStack(alignment: .center, spacing: BaziTheme.Spacing.sm) {
            NavigationLink {
                ChartDetailView(
                    response: primary.response,
                    request: primary.snapshot.archivedDisplayRequest,
                    onAddHour: { openAddHourSheet(hash: primary.snapshot.contentHash) }
                )
            } label: {
                HStack(spacing: BaziTheme.Spacing.md) {
                    ZodiacAvatarMark(mode: primary.zodiacMode, size: 60)

                    VStack(alignment: .leading, spacing: 4) {
                        // F1(2026-10-01)tracking 豁免之一:owner kicker 品牌指纹保留字距
                        //(全页仅此处与 footer KNOWFATE 两处)。看别人时换成「正在看 · 他人的命盘」
                        //(TASK-49.2:页面要写明正在看的是谁的盘)
                        Text(primary.isOther ? L10n.Profile.identityOther : "我的命盘 · 命主")
                            .font(BaziFont.caption(size: 10.5))
                            .tracking(3)
                            .foregroundStyle(BaziTheme.inkMutedSecondary)
                        Text(primary.alias)
                            .font(BaziFont.display(size: 20))
                            .foregroundStyle(BaziTheme.ink)
                        Text(primary.metaLine)
                            .font(BaziFont.caption(size: 11))
                            .foregroundStyle(BaziTheme.inkMuted)
                        // M2(2026-10-01 外评「右上偏挤」):入口下沉到身份信息同列,
                        // 13pt 全称不变(S2 口径,命主块是本 Tab 第一入口)。
                        Text("查看完整命盘 ›")
                            .font(BaziFont.caption(size: 13))
                            .foregroundStyle(BaziTheme.inkMuted)
                            .padding(.top, 2)
                    }
                }
                .padding(.vertical, BaziTheme.Spacing.sm)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("查看盘面细目")

            // #9(2026-10-02,用户拍板):命主块改名触点(名册整节拔除后全 App
            // 唯一改名入口;放 NavigationLink 外侧防嵌套按钮吞导航点击;
            // 删除主命盘不做,语义 v2 再说)。与 M2「右上偏挤」教训区分:
            // 单个 10.5pt 弱字,垂直居中尾随,不与 kicker/标题抢第一行。
            Button {
                // 看别人时改的是本机记录里的称呼(TASK-49.2),没有 link 可编辑
                if let link = primary.link {
                    linkToEdit = link
                } else {
                    showViewedAliasEdit = true
                }
            } label: {
                Text("改名")
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .frame(minWidth: 34, minHeight: 36)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("修改命盘名称")
        }
    }

    /// 已登录轻状态行(F3 2026-10-01):朱印「我」+ 已钤 · 同步中。
    /// 登录态的唯一展示位(原命主块右上角标的已钤分支迁来)——状态永不挤头部。
    private var sealedStatusRow: some View {
        HStack(spacing: 12) {
            // 装饰印:登录态由相邻文本「已钤 · 同步中」承载,印本身不进 VoiceOver
            //(与未登录分支 UnstampedSeal 的 accessibilityHidden 对齐,两分支读法一致)。
            SealStamp(character: "我", size: 26, rotation: -3, stampDelay: nil)
                .accessibilityHidden(true)
            Text("已钤 · 同步中")
                .font(BaziFont.caption(size: 11))
                .foregroundStyle(BaziTheme.inkMuted)
        }
        .padding(.top, BaziTheme.Spacing.cmd)
    }

    // MARK: - 登录引导节(未登录 / 失败;S2 紧随命盘信息之后)

    /// 未登录/失败态登录盒。S2(2026-09-30 BP 评审 R5)曾去虚线框收轻;
    /// 2026-10-01 外评 F2 拍板回归**虚线框收组**(Seal 印 + 说明 + 按钮一组,
    /// 视觉事实源 me-final.html 的 .login-card)——区块标题升为 serif 锚点后,
    /// 登录盒需要一组边界与页面对话;同时按钮降权:Apple 按钮 44pt 标准高度
    /// (全页最重元素是区块标题,不是登录按钮;付费墙侧维持 50,经 buttonHeight
    /// 注入,不动共用组件默认值)。失败态在按钮上方显式示错(不吞);
    /// 按钮对与接线收敛在 LoginGateButtons(2026-09-06,与付费墙同源)。
    private func loginBox(failedMessage: String?) -> some View {
        VStack(alignment: .leading, spacing: BaziTheme.Spacing.sm) {
            HStack(spacing: 12) {
                UnstampedSeal(character: "钤", size: 26)
                VStack(alignment: .leading, spacing: 3) {
                    Text("钤印为凭 · 登录")
                        .font(BaziFont.display(size: 15.5))
                        .foregroundStyle(BaziTheme.ink)
                    Text("命盘与已购跨设备同步 · 不收集出生信息之外的任何资料")
                        .font(BaziFont.caption(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMuted)
                }
            }
            LoginGateButtons(errorMessage: failedMessage, buttonHeight: 44)
        }
        .padding(BaziTheme.Spacing.md)
        .overlay(
            RoundedRectangle(cornerRadius: BaziTheme.Radius.md)
                .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1.2, dash: [4, 3]))
        )
        .padding(.top, BaziTheme.Spacing.cmd)
    }

    // MARK: - 数据装配(单次 decode)

    /// 出生年份(T5,2026-11-22 竞品差评对照):优先存档**钟面**年份
    /// (archived_birth_datetime,用户当初输入;真太阳时校正推过午夜时年份会
    /// 偏一年,1 月 1 日凌晨出生在美国夏令时下会显示成前一年)。老 payload
    /// 缺 key → 回退 birthSolarTime 按出生地时区取(A3 纯函数现状口径):
    /// birthSolarTime 是绝对时刻,`Calendar.current` 会在跨年钟面漂移——年份
    /// 属出生地钟面语义,与 OnboardingView placeCalendar 同口径;cityTimezone
    /// nil/非法(老快照)兜底设备时区。
    static func birthYear(of snapshot: ChartSnapshot) -> Int {
        if let year = snapshot.wallBirthDateComponents?.year {
            return year
        }
        AppLogger.app.info(
            "op=profile.birthYear fallback_to_solar_time hash=\(snapshot.contentHash, privacy: .public) — 钟面不可用(老快照缺 key/解析失败),回退真太阳时口径")
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = snapshot.cityTimezone
            .flatMap(TimeZone.init(identifier:)) ?? .current
        return calendar.component(.year, from: snapshot.birthSolarTime)
    }

    /// 命主行年柱段(T7,2026-11-22):zh / zh-Hant = 干支原值;en = "Wood Ox"
    /// (年干五行 + 生肖,ZodiacHelper.yearSignLabel)。生肖未知/元素缺失 →
    /// 退干支(信息不丢;裸干支配 "Day Master …" 会拼出「水牛」,故元素可用
    /// 时优先标签)。language 显式传参:纯函数可单测。
    static func yearPillarSegment(
        ganZhi: String,
        ganElement: String?,
        zodiac: String?,
        language: AppLanguage
    ) -> String {
        // displayName(forZodiac:) 绑定设备语言,en 分支直接用英文名原值
        guard case .en = language,
              let zodiac,
              ZodiacHelper.isKnownZodiac(zodiac),
              let label = ZodiacHelper.yearSignLabel(
                  yearGanElement: ganElement, zodiac: zodiac)
        else { return ganZhi }
        return label
    }

    /// 命主块信息(首条可解码 link;decode 失败 → nil,身份块整体不展示,
    /// 具体 error 已由 `ChartSnapshotStore.decodeResponse` 内 Logger.error 记录)。
    /// TASK-49.2:看别人时盘来自本机记录(没有 link),`link` 为 nil、`isOther` 为 true。
    struct PrimaryProfileInfo {
        /// #9:命主块改名入口需要完整 link(sheet(item:) 用);看别人时 nil。
        let link: UserSnapshotLink?
        /// 正在看别人的盘:小字 / 改名去向 / 「换回我的盘」据此切换。
        let isOther: Bool
        let alias: String
        let zodiacMode: ZodiacAvatarMode
        let snapshot: ChartSnapshot
        let response: BaziResponse
        let needsHour: Bool
        let isSilenced: Bool

        /// 「1995 年生 · 乙亥 · 日主丁火 · 时辰待补」(年柱/日柱歧义 → 对应段省略,不猜;
        /// en 年柱段 = "Wood Ox",T7)。
        var metaLine: String {
            var parts: [String] = []
            let year = ProfileView.birthYear(of: snapshot)
            // 2026-09-28 修复:i18n 改写时漏了 append,名册行从「1995 年生 · 乙亥」
            // 退化成「乙亥」(unused-result 警告不拦 CI)。
            parts.append(String(format: String(localized: "%lld 年生"), year))
            if let ygz = response.pillars.year?.ganZhi {
                parts.append(ProfileView.yearPillarSegment(
                    ganZhi: ygz,
                    ganElement: response.pillars.year?.ganElement,
                    zodiac: response.yearBranchZodiac,
                    language: AppLanguage.current))
            }
            // S2(2026-09-30 BP 评审 R4):补日主段——命主块只说年份/年柱太浅,
            // 日主是"这是谁"的第一事实。revealDayMasterDisplay 内部判日柱歧义
            //(gan/ganElement 任一 nil → nil),时辰未知不影响日柱,照常显示。
            if let dayMaster = ZodiacHelper.revealDayMasterDisplay(
                gan: response.pillars.day?.gan,
                ganElement: response.pillars.day?.ganElement,
                language: AppLanguage.current
            ) {
                parts.append(String(format: String(localized: "日主%@"), dayMaster))
            }
            if needsHour {
                parts.append(String(localized: "时辰待补"))
            }
            return parts.joined(separator: " · ")
        }
    }

    /// body 内单次求值的命主信息(见 `primaryInfo` 的规则)。
    private var profileModel: PrimaryProfileInfo? {
        Self.primaryInfo(
            current: current,
            snapshotLinks: snapshotLinks,
            chartSnapshots: chartSnapshots,
            decode: { try env.chartSnapshotStore.decodeResponse(from: $0) })
    }

    /// 命主块信息的判定(纯函数,可单测):
    /// - 看别人(TASK-49.2):用 `current` 的 hash 去存档里找盘;找不到 / 解不开 → nil
    ///   (身份块不展示——不能拿自己的盘冒充正在看的人;resolver 取盘时已校验过存在且可解,
    ///   走到这里说明两次刷新之间存档变了,下次任一刷新点会自清记录回到自己)
    /// - 看自己:createdAt 倒序首条**可解码** link。缺 snapshot / decode 失败的 link 跳过
    ///   取下一条(单人多 link 残留的兜底;decode 失败的具体 error 已由 store 内
    ///   Logger.error 记录,不在此重复)
    static func primaryInfo(
        current: CurrentChart?,
        snapshotLinks: [UserSnapshotLink],
        chartSnapshots: [ChartSnapshot],
        decode: (ChartSnapshot) throws -> BaziResponse
    ) -> PrimaryProfileInfo? {
        if let current, let alias = current.otherAlias {
            guard
                let snap = chartSnapshots.first(where: { $0.contentHash == current.contentHash }),
                let response = try? decode(snap)
            else { return nil }
            return PrimaryProfileInfo(
                link: nil,
                isOther: true,
                alias: alias,
                zodiacMode: ZodiacAvatarMode.resolve(hasChart: true, zodiac: response.yearBranchZodiac),
                snapshot: snap,
                response: response,
                needsHour: response.hourUnknownGate != .hourKnown,
                isSilenced: response.isHourSilenced
            )
        }
        for link in snapshotLinks {
            guard
                let snap = chartSnapshots.first(where: { $0.contentHash == link.snapshotHash }),
                let response = try? decode(snap)
            else { continue }
            return PrimaryProfileInfo(
                link: link,
                isOther: false,
                alias: link.alias,
                zodiacMode: ZodiacAvatarMode.resolve(hasChart: true, zodiac: response.yearBranchZodiac),
                snapshot: snap,
                response: response,
                needsHour: response.hourUnknownGate != .hourKnown,
                isSilenced: response.isHourSilenced
            )
        }
        return nil
    }

    /// 重新取「现在看的是谁」(TASK-49.2)。SwiftData 出错往上抛不了(视图回调):记 error
    /// 日志、保留旧值,下次任一刷新点再取——不拿 nil 冒充「在看自己」。
    private func refreshCurrentChart() {
        do {
            current = try env.currentChartResolver.resolve()
        } catch {
            AppLogger.persistence.error(
                "op=profile.refreshCurrentChart failed error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    // MARK: - S10 补时辰常驻入口(D7)

    /// 命主块下「补充出生时刻」入口行(命盘时辰未知时显示)。
    /// 静默态如实标注(入口保留;D7:静默是尊重不是惩罚)。字号与另两行入口一致
    /// (TASK-49.2:13pt 标题 / 10pt 小注),三行才整齐。
    private func addHourRow(silenced: Bool, hash: String) -> some View {
        entryRow(
            title: L10n.Profile.addHourEntry,
            subtitle: silenced ? L10n.Profile.addHourSilentNote : nil,
            hint: nil,
            dashed: true
        ) {
            openAddHourSheet(hash: hash)
        }
    }

    /// 「修改出生信息」入口行(有当前盘时显示;TASK-32.8)。实线细圈——不是临时态,
    /// 不用补时辰那行的虚线圈。看别人时标题写「修改妈妈的出生信息」(TASK-49.2),
    /// 右侧小字两态相同。
    private func editBirthRow(_ primary: PrimaryProfileInfo) -> some View {
        entryRow(
            title: primary.isOther
                ? L10n.Profile.editBirthEntryOther(primary.alias) : L10n.Profile.editBirthEntry,
            subtitle: nil,
            hint: L10n.Profile.editBirthHint,
            dashed: false
        ) {
            openEditBirthSheet()
        }
    }

    /// 「看别人的盘」入口行(TASK-49.3):正在看别人时写「再换一个人看」;右侧小字两态相同。
    /// 实线细圈(不是临时态)。
    private func viewOtherRow(_ primary: PrimaryProfileInfo) -> some View {
        entryRow(
            title: primary.isOther ? L10n.Profile.viewOtherAgain : L10n.Profile.viewOtherEntry,
            subtitle: nil,
            hint: L10n.Profile.viewOtherHint,
            dashed: false
        ) {
            openViewOtherSheet()
        }
    }

    /// 打开「看别人的盘」。`prefillFrom`:从另一份表单把出生信息带过去、称呼留空
    /// (TASK-49.4「不是填错,我想看别人的盘」)。成功 → 关弹层、跳深度页(那里的
    /// `viewedChartChanged` 会把新盘取出来)。
    private func openViewOtherSheet(prefillFrom: DeepAnalysisViewModel? = nil) {
        let form = DeepAnalysisViewModel(
            orchestrator: env.deepAnalysisOrchestrator, entitlementStore: env.entitlementStore)
        if let prefillFrom {
            ViewOtherChartViewModel.prefill(from: prefillFrom, into: form)
        }
        let vm = ViewOtherChartViewModel(
            form: form, orchestrator: env.deepAnalysisOrchestrator, linkStore: env.userSnapshotLinkStore)
        vm.onSwitched = {
            viewOtherVM = nil
            NotificationCenter.default.post(
                name: .switchTab, object: nil,
                userInfo: ["tab": RootTabView.Tab.deepAnalysis.switchKey])
        }
        viewOtherVM = vm
    }

    // MARK: - 入口行骨架(TASK-49.2,任务书 1.1)

    /// 入口行:行高至少 44,左边 13pt `inkMuted`,右边 11.5pt `inkMutedSecondary` 小字 + ›。
    /// 英文放不下时右边小字先缩到 0.85,再不行换到第二行,不截断——SwiftUI 纯布局做不出
    /// 「先缩再换行」两段(`ViewThatFits` 按理想宽度判断),这里实际是「放得下一行 /
    /// 放不下换行」,缩放留着兜边缘情况。`dashed` = 补时辰那行的虚线圈(临时态)。
    private func entryRow(
        title: String,
        subtitle: String?,
        hint: String?,
        dashed: Bool,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            HStack(spacing: 9) {
                Circle()
                    .stroke(
                        dashed ? BaziTheme.hairlineDashed : BaziTheme.hairline,
                        style: StrokeStyle(lineWidth: 1.2, dash: dashed ? [2.5, 2] : [])
                    )
                    .frame(width: 5, height: 5)
                ViewThatFits(in: .horizontal) {
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        entryTitle(title, subtitle: subtitle)
                        Spacer(minLength: 0)
                        entryHint(hint)
                        entryChevron
                    }
                    VStack(alignment: .leading, spacing: 3) {
                        entryTitle(title, subtitle: subtitle)
                        HStack(spacing: 6) {
                            entryHint(hint)
                            entryChevron
                        }
                    }
                }
            }
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    private func entryTitle(_ title: String, subtitle: String?) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title)
                .font(BaziFont.body(size: 13))
                .foregroundStyle(BaziTheme.inkMuted)
            if let subtitle {
                Text(subtitle)
                    .font(BaziFont.body(size: 10))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }
        }
    }

    @ViewBuilder
    private func entryHint(_ hint: String?) -> some View {
        if let hint {
            Text(hint)
                .font(BaziFont.body(size: 11.5))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
                .lineLimit(1)
                .minimumScaleFactor(0.85)
                .multilineTextAlignment(.leading)
        }
    }

    private var entryChevron: some View {
        Text("›")
            .font(BaziFont.body(size: 12))
            .foregroundStyle(BaziTheme.inkMutedSecondary)
    }

    private var accountManagerSignedIn: Bool {
        if case .signedIn = env.accountManager.state { return true }
        return false
    }

    // MARK: - 已购

    private var entitlementsSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            sectionHeader(String(localized: "已 购"), trailing: String(localized: "凭 App Store 账号"))
            let activeEntitlements = entitlements.filter { $0.isActive }
            if activeEntitlements.isEmpty {
                Text("还没有购买")
                    .font(BaziFont.caption(size: 13))
                    .foregroundStyle(BaziTheme.inkMuted)
                    .padding(.vertical, BaziTheme.Spacing.md)
            } else {
                ForEach(Array(activeEntitlements.enumerated()), id: \.element.id) { index, ent in
                    purchaseRow(ent, isLast: index == activeEntitlements.count - 1)
                }
            }
        }
        .padding(.top, BaziTheme.Spacing.cmd)
    }

    private func purchaseRow(_ ent: Entitlement, isLast: Bool) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 10) {
                Text(displayName(for: ent.module))
                    .font(BaziFont.display(size: 13.5))
                    .foregroundStyle(BaziTheme.ink)
                Text("已解锁")
                    .font(BaziFont.caption(size: 9.5))
                    .foregroundStyle(BaziTheme.jade)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 1)
                    .overlay(Capsule().stroke(BaziTheme.jade.opacity(0.45)))
                Spacer()
                Text("购买于 \(ent.originalPurchaseDate, format: .dateTime.year().month().day())")
                    .font(BaziFont.caption(size: 10))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }
            // 深度解析归属行(TASK-49.5):这笔命书属于哪张盘
            if let owner = Self.purchaseOwner(
                contentHash: ent.contentHash, module: ent.module, current: current,
                snapshotLinks: snapshotLinks, chartSnapshots: chartSnapshots,
                names: PurchasedChartNames.all())
            {
                purchaseOwnerRow(owner, hash: ent.contentHash)
            }
            // 合盘归属行:「A × B」(与命主块 title+metaLine 同构)
            if let pair = pairLine(for: ent) {
                Text(pair)
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }
        }
        .padding(.vertical, 10)
        .overlay(alignment: .bottom) {
            if !isLast { sectionDivider }
        }
    }

    // MARK: - 已购归属(TASK-49.5)

    /// 一笔深度解析购买属于哪张盘,按顺序判断:有自己的 link → 自己;是正在看的人,或名字表
    /// 里有 → 那个人;本机有这张盘 → 按出生日期;都没有 → 不在这台手机上。
    enum PurchaseOwner: Equatable {
        case own
        case named(alias: String)
        case dated(birthDate: String)
        case missing
    }

    static func purchaseOwner(
        contentHash: String,
        module: String,
        current: CurrentChart?,
        snapshotLinks: [UserSnapshotLink],
        chartSnapshots: [ChartSnapshot],
        names: [String: String]
    ) -> PurchaseOwner? {
        // 合盘购买那一行不变(有它自己的「A × B」归属)
        guard module == EntitlementModule.baziDeep else { return nil }
        if snapshotLinks.contains(where: { $0.snapshotHash == contentHash }) {
            return .own
        }
        if current?.contentHash == contentHash, let alias = current?.otherAlias {
            return .named(alias: alias)
        }
        if let name = names[contentHash] {
            return .named(alias: name)
        }
        if let chart = chartSnapshots.first(where: { $0.contentHash == contentHash }) {
            return .dated(birthDate: fallbackBirthDate(for: chart))
        }
        return .missing
    }

    /// 归属行文字。
    static func purchaseOwnerText(_ owner: PurchaseOwner) -> String {
        switch owner {
        case .own: return L10n.Profile.purchaseOwnerOwn
        case .named(let alias): return L10n.Profile.purchaseOwnerOther(alias)
        case .dated(let birthDate): return L10n.Profile.purchaseOwnerBirthDate(birthDate)
        case .missing: return L10n.Profile.purchaseOwnerMissing
        }
    }

    /// 归属行能不能点(任务书 49.5 第 4 条):名字和盘都在本机、且不是正在看的那张时行尾加 ›,
    /// 点了换过去;自己那笔在看别人时 = 换回我的盘。看过妈妈、给她买了命书,再换成爸爸以后,
    /// 妈妈就没有入口了——只能重新填一遍她的出生信息,差一分钟都打不开那本命书。
    enum PurchaseOwnerAction: Equatable {
        case backToOwn
        case switchTo(ViewedChart)
    }

    static func purchaseOwnerAction(
        _ owner: PurchaseOwner, hash: String, current: CurrentChart?, chartSnapshots: [ChartSnapshot]
    ) -> PurchaseOwnerAction? {
        switch owner {
        case .own:
            // 正在看自己:没什么可换;看别人:这一笔就是「换回我的盘」
            return current?.otherAlias != nil ? .backToOwn : nil
        case .named(let alias):
            guard current?.contentHash != hash,
                  chartSnapshots.contains(where: { $0.contentHash == hash }) else { return nil }
            return .switchTo(.init(contentHash: hash, alias: alias))
        case .dated, .missing:
            return nil
        }
    }

    private func purchaseOwnerRow(_ owner: PurchaseOwner, hash: String) -> some View {
        let action = Self.purchaseOwnerAction(
            owner, hash: hash, current: current, chartSnapshots: chartSnapshots)
        return Group {
            if let action {
                Button {
                    HapticEngine.light()
                    func switchToDeepPage() {
                        NotificationCenter.default.post(
                            name: .switchTab, object: nil,
                            userInfo: ["tab": RootTabView.Tab.deepAnalysis.switchKey])
                    }
                    switch action {
                    case .backToOwn:
                        ViewedChartPersistence.returnToOwn()
                        switchToDeepPage()
                    case .switchTo(let target):
                        do {
                            try ViewedChartPersistence.save(target)
                        } catch {
                            // 记录没写成就不切页:切过去深度页拿到的还是旧盘,用户只看到「点了没反应」。
                            // 与 saveViewedAlias 同款——出错留痕、不做成功路径的后续动作
                            AppLogger.persistence.error(
                                "op=profile.purchaseOwnerSwitch failed hash=\(hash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
                            )
                            return
                        }
                        switchToDeepPage()
                    }
                } label: {
                    HStack(spacing: 6) {
                        Text(Self.purchaseOwnerText(owner))
                            .font(BaziFont.caption(size: 10.5))
                            .foregroundStyle(BaziTheme.inkMutedSecondary)
                        Text("›")
                            .font(BaziFont.caption(size: 11))
                            .foregroundStyle(BaziTheme.inkMutedSecondary)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            } else {
                Text(Self.purchaseOwnerText(owner))
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
            }
        }
    }

    // MARK: - 已购归属(合盘对级解析)

    /// 合盘 entitlement 的归属行「发起方 × 对端」。
    /// - CompatibilitySnapshot.personAHash / personBHash 保留购买时的 UI 顺序
    ///   (A=发起方,B=对端;A 盘可在配置页切换,故两端都显示,不默认「你×对方」)
    /// - 快照不随账号同步(SyncManager 只拉命盘,合盘快照仅本机):新设备 entitlement
    ///   回得来、对级快照回不来 → 返回 nil,行降级为单行,不猜归属
    /// - 深度解析 entitlement 不走此解析(单命盘场景,无需归属)
    private func pairLine(for ent: Entitlement) -> String? {
        guard ent.module == EntitlementModule.compatibility,
              let snap = compatSnapshots.first(where: { $0.compatibilityHash == ent.contentHash })
        else { return nil }
        return "\(sideName(for: snap.personAHash)) × \(sideName(for: snap.personBHash))"
    }

    /// 对级单端显示名:link alias → 「对方 · 出生日期」→ 「对方」。
    /// 临时人不建 link(D6:alias 不持久化),兜底名对齐合盘名单惯例「对方+出生日期」
    /// (CompatibilityRosterPersistence 文档注释同一约定);
    /// 连 ChartSnapshot 都缺(理论不可达)→ 纯「对方」,信息不足以命名时不猜。
    /// A 侧(发起方)link 被用户删除后同样走兜底——罕见路径,不猜名。
    private func sideName(for hash: String) -> String {
        if let link = snapshotLinks.first(where: { $0.snapshotHash == hash }) {
            return link.alias
        }
        if let chart = chartSnapshots.first(where: { $0.contentHash == hash }) {
            return L10n.CompatibilityPartner.fallbackName(Self.fallbackBirthDate(for: chart))
        }
        return String(localized: "对方")
    }

    /// 兜底名出生日期:按**出生城市时区**格式化 "yyyy-MM-dd"
    /// (与 CompatibilityViewModel.fallbackDateString 同约定:birthSolarTime 以出生地
    /// 钟面语义存储,设备时区渲染会在远时区城市错一天;老快照 cityTimezone nil → 设备时区)。
    private static func fallbackBirthDate(_ date: Date, timezoneName: String?) -> String {
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd"
        f.timeZone = timezoneName.flatMap(TimeZone.init(identifier:)) ?? .current
        return f.string(from: date)
    }

    /// T5:合盘对象兜底名里的出生日期——优先存档**钟面**日期串(用户当初输入,
    /// 零时区换算);老 payload 缺 key → 回退真太阳时按出生地时区格式化(现状
    /// 口径,校正推过午夜时会差一天)。info 日志对齐 birthYear 回退口径。
    private static func fallbackBirthDate(for snapshot: ChartSnapshot) -> String {
        if let wall = snapshot.wallBirthDateText {
            return wall
        }
        AppLogger.app.info(
            "op=profile.fallbackBirthDate fallback_to_solar_time hash=\(snapshot.contentHash, privacy: .public) — 钟面不可用(老快照缺 key/解析失败),回退真太阳时口径")
        return fallbackBirthDate(snapshot.birthSolarTime, timezoneName: snapshot.cityTimezone)
    }

    // MARK: - 设置

    private var settingsSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            sectionHeader(String(localized: "设 置"))
            // 语言(D6/S4):唯一语言开关——UI 文案 / 命盘术语 / AI 解读共用
            // (D9 不做独立「解读语言」)。Menu + Picker 开放布局等价物。
            Menu {
                Picker("语言", selection: $languageOverride) {
                    ForEach(AppLanguage.Override.allCases, id: \.rawValue) { override in
                        Text(override.displayLabel).tag(override.rawValue)
                    }
                }
            } label: {
                HStack {
                    Text("语言")
                        .font(BaziFont.caption(size: 13))
                        .foregroundStyle(BaziTheme.ink)
                    Spacer()
                    // F6(2026-10-01):显示**实际生效语言**的 endonym,与界面语言
                    // 永不脱节——原 override 档名(跟随系统/简体中文/…)是 xcstrings
                    // 翻译名,EN 界面下会与显示值错位;endonym 是语言自己的名字,
                    // 「跟随系统」也经 AppLanguage.current 解析到具体语言。
                    Text("\(AppLanguage.current.endonym) ›")
                        .font(BaziFont.caption(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
                .padding(.vertical, 11)
                .contentShape(Rectangle())
            }
            .onChange(of: languageOverride) { _, newValue in
                applyLanguageOverride(newValue)
                // TASK-06:显式选语言才记(跟随系统档不记);Override 档位值
                // (zh/zh-hant/en)与上报 Language 值(zh-Hans/zh-Hant/en)显式映射
                switch AppLanguage.Override(rawValue: newValue) {
                case .zh: Analytics.languageSwitched(to: .zhHans)
                case .zhHant: Analytics.languageSwitched(to: .zhHant)
                case .en: Analytics.languageSwitched(to: .en)
                case .system, nil: break
                }
            }
            .alert(
                String(localized: "重启后生效"),
                isPresented: $showLanguageRestartAlert
            ) {
                Button(String(localized: "好")) {}
            } message: {
                Text(languageRestartAlertMessage)
            }
            .overlay(alignment: .bottom) { sectionDivider }

            // 账号删除(2026-11-24,Apple 5.1.1(v)):登录态才显示——无账号
            // 即无 App 内删除义务。行样式对齐语言/重置行(caption 13 ink);
            // destructive 语义用 shenshaInauspicious(暗朱,非大面积朱红)
            if UserIdentity.isAuthenticated {
                Button {
                    showDeleteAccountConfirm = true
                } label: {
                    HStack {
                        Text(L10n.AccountDelete.row)
                            .font(BaziFont.caption(size: 13))
                            .foregroundStyle(BaziTheme.shenshaInauspicious)
                        Spacer()
                    }
                    .padding(.vertical, 11)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .overlay(alignment: .bottom) { sectionDivider }
            }

            // L1/F2:选择已存、快照未变(未重启)→ 行下常驻小注,直到重启生效
            if languageRestartPending {
                Text(languageRestartPendingNote)
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .padding(.bottom, 11)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }

            // Q20 B:重置命盘 fallback。用户输错生日时清空所有数据重新 onboarding。
            Button {
                showResetConfirm = true
            } label: {
                HStack {
                    // F6(2026-10-01):label 回升浓墨——原 inkMuted 灰字让重置行
                    // 看起来像禁用;与 Language 行同权重,trailing 值保持弱色
                    Text("重置命盘")
                        .font(BaziFont.caption(size: 13))
                        .foregroundStyle(BaziTheme.ink)
                    Spacer()
                    Text("清空全部数据 ›")
                        .font(BaziFont.caption(size: 10.5))
                        .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
                .padding(.vertical, 11)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .overlay(alignment: .bottom) {
                if accountManagerSignedIn { sectionDivider }
            }

            // 退出登录(已登录态显示;收进设置,弱化处理)
            if accountManagerSignedIn {
                Button {
                    env.accountManager.signOut()
                } label: {
                    HStack {
                        Text("退出登录")
                            .font(BaziFont.caption(size: 13))
                            .foregroundStyle(BaziTheme.inkMuted)
                        Spacer()
                        if case .signedIn(let user) = env.accountManager.state {
                            Text("\(user.provider.displayName) ›")
                                .font(BaziFont.caption(size: 10.5))
                                .foregroundStyle(BaziTheme.inkMutedSecondary)
                        }
                    }
                    .padding(.vertical, 11)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.top, BaziTheme.Spacing.cmd)
    }

    // MARK: - 语言切换(D6/S4 + L1/F2 启动冻结)

    /// 语言**存储值**(用户选了什么;坏存储值防御回落 system,与 AppLanguage
    /// 口径一致)。非生效值——生效值重启才变(L1/F2)。
    /// 消费面:languageRestartPending 判定 + pending 小注/重启 alert 文案
    /// (设置行右侧显示的是**生效语言** endonym,由 launchOverride 驱动,
    /// 不在本属性——R9,2026-10-02 review 修正陈旧注释)。
    private var currentLanguageOverride: AppLanguage.Override {
        AppLanguage.overrideValue ?? .system
    }

    /// 是否存在未重启的语言变更(存储值 ≠ 启动快照)。
    /// L1/F2:重启前 App 冻结旧语言,这里为 true 时行下常驻 pending 小注;
    /// 重启后 freezeLaunchSnapshot 重写快照 → 两者相等 → 小注消失。
    private var languageRestartPending: Bool {
        currentLanguageOverride != AppLanguage.launchOverride
    }

    /// pending 小注文案(目标语言名跟随存储档;system 档单独措辞)。
    private var languageRestartPendingNote: String {
        if currentLanguageOverride == .system {
            return String(localized: "重启 App 后恢复跟随系统")
        }
        return String(
            format: String(localized: "重启 App 后切换为%@"),
            currentLanguageOverride.displayLabel
        )
    }

    /// 重启 alert 文案(L1/F2:明确「上滑关闭再打开」操作指引——iOS 的「重启」
    /// 需从多任务上滑杀进程,仅切后台不算;旧文案未讲清,用户以为已重启)。
    private var languageRestartAlertMessage: String {
        if currentLanguageOverride == .system {
            return String(localized: "请从后台上滑关闭 观命 后重新打开，界面与命书、合盘、每日运势将恢复跟随系统语言。")
        }
        return String(
            format: String(localized: "请从后台上滑关闭 观命 后重新打开，界面与命书、合盘、每日运势将全部切换为%@。"),
            currentLanguageOverride.displayLabel
        )
    }

    /// 应用语言覆盖:双轨写入(D6 方案 A)。
    /// ① appLanguageOverride(已由 @AppStorage 写入)→ 存储值,启动快照不动
    ///    (L1/F2:生效语言 / 缓存键 / X-QiCompass-Lang 冻结到重启,不再半生效);
    /// ② AppleLanguages 镜像 → String Catalog 走 Bundle 解析,重启后 UI 文案生效。
    /// system 档删除 AppleLanguages 恢复跟随系统。切换即弹重启提示(方案 A 既定 UX)。
    private func applyLanguageOverride(_ raw: String) {
        guard let override = AppLanguage.Override(rawValue: raw) else {
            // 坏值防御:不写 AppleLanguages,@AppStorage 已存原值,AppLanguage
            // 读取侧同样回落 system——显式留日志,不静默
            AppLogger.app.warning("op=profile.languageOverride.invalid raw=\(raw, privacy: .public)")
            return
        }
        let defaults = UserDefaults.standard
        switch override {
        case .system:
            defaults.removeObject(forKey: "AppleLanguages")
        case .zh:
            defaults.set(["zh-Hans"], forKey: "AppleLanguages")
        case .zhHant:
            defaults.set(["zh-Hant"], forKey: "AppleLanguages")
        case .en:
            defaults.set(["en"], forKey: "AppleLanguages")
        }
        // 延迟呈现 alert:Menu 内 Picker 选择的 onChange 与菜单收起动画同 runloop,
        // 同步置位会被静默吞掉(2026-10-01 走查实测:选简体中文后零反馈,用户不知道
        // 要重启)。与 resetAllData 的 resetError workaround 同因(见彼处注释);
        // 但菜单收起是上下文菜单 presentation,比 confirmationDialog 收起慢,
        // runloop 一跳不够,再让出收起动画时长(500ms)。经验性 workaround,
        // 非 SwiftUI 契约保证。
        Task { @MainActor in
            try? await Task.sleep(nanoseconds: 500_000_000)
            showLanguageRestartAlert = true
        }
    }

    // MARK: - 关于(2026-08-13 onboarding 三屏重构:完整版立场/隐私下沉到此)

    private var aboutSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            sectionHeader(String(localized: "关 于"))

            // 立场(为什么可信 — Memorable Thing "专业不忽悠"的完整落点)
            VStack(spacing: 4) {
                Text(L10n.Profile.aboutStanceTitle)
                    .font(BaziFont.caption(size: 10))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .padding(.bottom, 2)
                Text(L10n.Profile.aboutStance1)
                Text(L10n.Profile.aboutStance2)
                Text(L10n.Profile.aboutStance3)
            }
            .font(BaziFont.caption(size: 11.5))
            .foregroundStyle(BaziTheme.ink)
            .lineSpacing(4)
            .frame(maxWidth: .infinity)
            .multilineTextAlignment(.center)
            .padding(.vertical, BaziTheme.Spacing.md)

            // 隐私与数据(折叠;点开展开四行,T11 起 privacy1-4)
            Button {
                withAnimation { showPrivacy.toggle() }
            } label: {
                HStack {
                    Text(L10n.Profile.aboutPrivacyTitle)
                        .font(BaziFont.caption(size: 11))
                        .foregroundStyle(BaziTheme.inkMuted)
                    Spacer()
                    Text(showPrivacy ? "⌃" : "⌄")
                        .font(BaziFont.caption(size: 11))
                        .foregroundStyle(BaziTheme.inkMutedSecondary)
                }
                .padding(.vertical, 9)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            // 箭头字符对 VoiceOver 是噪音,统一读按钮语义(T11:裸中文改 key,
            // 三语同源)
            .accessibilityLabel(L10n.Profile.aboutPrivacyTitle)

            if showPrivacy {
                // T11(2026-11-23):第四条(合盘称呼与问事原文也发给 AI)——
                // 与 PrivacyInfoSheet 共用同一组 key,不复制文案
                VStack(spacing: 3) {
                    Text(L10n.Profile.aboutPrivacy1)
                    Text(L10n.Profile.aboutPrivacy2)
                    Text(L10n.Profile.aboutPrivacy3)
                    Text(L10n.Profile.aboutPrivacy4)
                }
                .font(BaziFont.caption(size: 11))
                .foregroundStyle(BaziTheme.ink)
                .frame(maxWidth: .infinity)
                .multilineTextAlignment(.center)
                .padding(.bottom, 8)
            }

            // 隐私政策 / 使用条款 / 意见反馈(2026-12-18 上架前补:Apple 5.1.1(i)
            // 要求 App 内可直达隐私政策;URL 与付费墙 footer 同源 LegalLinks)。
            // 行样式对齐上方「隐私与数据」折叠行(caption 11 inkMuted)。
            Link(destination: LegalLinks.privacyURL) {
                aboutLinkRow(L10n.PaywallLegal.privacy)
            }
            .buttonStyle(.plain)
            Link(destination: LegalLinks.eulaURL) {
                aboutLinkRow(L10n.PaywallLegal.terms)
            }
            .buttonStyle(.plain)
            Button {
                openFeedbackMail()
            } label: {
                aboutLinkRow(L10n.Profile.aboutFeedback)
            }
            .buttonStyle(.plain)
            .alert(L10n.Profile.feedbackMailFailedTitle, isPresented: $showFeedbackMailFailed) {
                Button(String(localized: "好")) {}
            } message: {
                Text(L10n.Profile.feedbackMailFailedBody(LegalLinks.supportEmail))
            }

            HStack {
                Text("版本")
                Spacer()
                Text("\(appVersion) (\(buildNumber))")
            }
            .font(BaziFont.caption(size: 11))
            .foregroundStyle(BaziTheme.inkMutedSecondary)
            .padding(.vertical, 9)

            // S03:GeoNames CC-BY 4.0 attribution(决策 Q2,关于页一行)
            Text(String(localized: "city.about.geonames"))
                .font(BaziFont.caption(size: 9.5))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
        .padding(.top, BaziTheme.Spacing.cmd)
    }

    // MARK: - 页脚

    private var footer: some View {
        VStack(spacing: 3) {
            // F1(2026-10-01)tracking 豁免之二:KNOWFATE 品牌字 LatinCaps
            // 大字距是 DESIGN.md 指纹(全页仅此处与 owner kicker 保留)
            Text("KNOWFATE")
                .font(BaziFont.latinCaps(size: 8))
                .tracking(4.5)
                .foregroundStyle(BaziTheme.inkMutedSecondary)
            Text("观命 · 专业不忽悠")
                .font(BaziFont.caption(size: 9.5))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, BaziTheme.Spacing.xl)
    }

    // MARK: - 小组件

    /// 分节内行间 hairline(0.5pt,随内容宽度)。
    private var sectionDivider: some View {
        Rectangle()
            .fill(BaziTheme.hairline)
            .frame(height: 0.5)
    }

    /// 分节标题(F1 2026-10-01):`display(17)` 浓墨锚点(EN serif medium /
    /// zh 宋体)——区块标题是整页层级锚点,不再靠字距撑;trailing 尾注
    /// caption(10.5) 无 tracking。
    /// 样式单点:字符串尾注版委托下方 @ViewBuilder 重载,改标题样式只改一处
    /// (对齐 profileModel zodiacMode 的单点求值原则)。
    private func sectionHeader(_ title: String, trailing: String? = nil) -> some View {
        sectionHeader(title) {
            if let trailing {
                Text(trailing)
                    .font(BaziFont.caption(size: 10.5))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .lineLimit(1)
            }
        }
    }

    /// sectionHeader 的 @ViewBuilder 尾注重载(字符串尾注版的实现底座;
    /// 名册节的「同步尾注 + Edit 按钮」组合尾注随 2026-10-17 名册拔除退役,
    /// 重载保留供将来组合尾注复用)。
    private func sectionHeader<Trailing: View>(
        _ title: String,
        @ViewBuilder trailing: () -> Trailing
    ) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(title)
                .font(BaziFont.display(size: 17))
                .foregroundStyle(BaziTheme.ink)
            Spacer(minLength: 12)
            trailing()
        }
        .padding(.bottom, 2)
    }

    // MARK: - 改名 / 补时辰

    /// 打开补时辰 sheet(装配失败显式 alert,不静默不开)。
    private func openAddHourSheet(hash: String) {
        do {
            addHourVM = try AddHourViewModel.make(
                snapshotHash: hash,
                orchestrator: env.deepAnalysisOrchestrator,
                chartStore: env.chartSnapshotStore,
                linkStore: env.userSnapshotLinkStore,
                replacement: env.syncManager,
                // 正在看别人时标题写那个人的称呼(TASK-49.4;只用于显示,不建 link)
                titleAlias: current?.contentHash == hash ? current?.otherAlias : nil
            )
        } catch {
            AppLogger.app.error(
                "op=profile.openAddHour failed hash=\(hash, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            addHourError = (error as? LocalizedError)?.errorDescription ?? L10n.AddHour.errorRebuild
        }
    }

    /// 打开「修改出生信息」sheet(装配失败显式 alert,不静默不开)。
    private func openEditBirthSheet() {
        guard let primary = profileModel else { return }
        do {
            let vm = try EditBirthViewModel.make(
                snapshotHash: primary.snapshot.contentHash,
                apiClient: env.apiClient,
                orchestrator: env.deepAnalysisOrchestrator,
                entitlementStore: env.entitlementStore,
                chartStore: env.chartSnapshotStore,
                linkStore: env.userSnapshotLinkStore,
                interpretStore: env.interpretationCacheStore,
                dailyStore: env.dailyFortuneSnapshotStore,
                compatibilityStore: env.compatibilitySnapshotStore,
                replacement: env.syncManager,
                rebind: env.entitlementRebindService,
                auth: env.accountManager,
                // 正在看别人:更正的是那个人(TASK-49.4)——不建 link、称呼不变、命书不动
                viewedAlias: primary.isOther ? primary.alias : nil
            )
            if !primary.isOther {
                // 「不是填错,我想看别人的盘」只在更正自己的盘时有:这次更正作废(确认框那头已按
                // 取消收尾),等确认框收起后再关外层弹层;onDismiss 打开「看别人的盘」。
                // vm 弱捕获(只要它活着就能冻结表单;VM ↔ 闭包不成环),表单按值捕获
                let form = vm.form
                vm.onNotAMistake = { [weak vm] in
                    // 先冻结表单再等:窗口里再点「保存并重排」会排出一张没人收尾的盘
                    vm?.beginClosing()
                    viewOtherPrefill = form
                    Task { @MainActor in
                        try? await Task.sleep(for: .milliseconds(450))
                        editBirthVM = nil
                    }
                }
            }
            vm.onReplaced = { [weak vm] in
                // 先冻结表单,等确认框收起后再关外层 sheet(两层 sheet 同一拍关闭会卡住),然后回到新盘
                vm?.beginClosing()
                Task { @MainActor in
                    try? await Task.sleep(for: .milliseconds(450))
                    editBirthVM = nil
                    NotificationCenter.default.post(
                        name: .switchTab, object: nil,
                        userInfo: ["tab": RootTabView.Tab.deepAnalysis.switchKey])
                }
            }
            editBirthVM = vm
        } catch {
            AppLogger.app.error(
                "op=profile.openEditBirth failed hash=\(primary.snapshot.contentHash.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            editBirthError = (error as? LocalizedError)?.errorDescription ?? L10n.EditBirth.errorPrepare
        }
    }

    private func saveAlias(linkId: UUID, newAlias: String) {
        do {
            try env.userSnapshotLinkStore.updateAlias(linkId: linkId, newAlias: newAlias)
            // @Query 自动刷新 list
            // PR3.2:改名后 push(同步到云端)
            Task { await env.syncManager.push() }
        } catch {
            AppLogger.persistence.error(
                "op=profile.saveAlias failed linkId=\(linkId, privacy: .public) newAlias=\(newAlias, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    /// 看别人时改名(TASK-49.2):去首尾空格 + 合盘对方同款 20 字 / 码位上限截断,写回本机
    /// 记录;名字表里有的话一并改。**不调 `syncManager.push()`**:别人的盘不上云。
    private func saveViewedAlias(_ raw: String) {
        let alias = CompatibilityViewModel.clampedPartnerAlias(
            raw.trimmingCharacters(in: .whitespacesAndNewlines))
        guard !alias.isEmpty, current?.otherAlias != nil else {
            // AliasEditView 已拦空;走到这里说明记录已不在(改名 sheet 开着时别人被换掉),
            // 没有可改的对象——留痕不写
            AppLogger.app.warning("op=profile.saveViewedAlias skip reason=no_viewed_chart alias_empty=\(alias.isEmpty, privacy: .public)")
            return
        }
        do {
            try ViewedChartPersistence.rename(to: alias)
            if let hash = current?.contentHash {
                PurchasedChartNames.renameIfPresent(alias, for: hash)
            }
        } catch {
            AppLogger.persistence.error(
                "op=profile.saveViewedAlias failed hash=\(current?.contentHash.prefix(8) ?? "-", privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
    }

    // MARK: - Helpers

    /// 关于节的外链行:标题左,› 右,样式同「隐私与数据」折叠行。
    private func aboutLinkRow(_ title: String) -> some View {
        HStack {
            Text(title)
                .font(BaziFont.caption(size: 11))
                .foregroundStyle(BaziTheme.inkMuted)
            Spacer()
            Text("›")
                .font(BaziFont.caption(size: 11))
                .foregroundStyle(BaziTheme.inkMutedSecondary)
        }
        .padding(.vertical, 9)
        .contentShape(Rectangle())
    }

    /// 打开系统邮件写反馈:自动附版本 / 系统 / 语言,**不附任何出生信息**
    /// (2026-10-28 上架清单 #9)。打不开(未配置邮件账户)→ 弹窗给出邮箱,
    /// 不静默失败。
    private func openFeedbackMail() {
        var components = URLComponents()
        components.scheme = "mailto"
        components.path = LegalLinks.supportEmail
        let diagnostics = """


        ---
        App: \(appVersion) (\(buildNumber))
        iOS: \(ProcessInfo.processInfo.operatingSystemVersionString)
        Language: \(AppLanguage.currentWire)
        """
        components.queryItems = [
            URLQueryItem(name: "subject", value: L10n.Profile.feedbackMailSubject),
            URLQueryItem(name: "body", value: diagnostics),
        ]
        guard let url = components.url else {
            AppLogger.app.error("op=profile.feedbackMail build_url_failed")
            showFeedbackMailFailed = true
            return
        }
        openURL(url) { accepted in
            if !accepted {
                AppLogger.app.info("op=profile.feedbackMail open_rejected -> show address")
                showFeedbackMailFailed = true
            }
        }
    }

    private var appVersion: String {
        Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "unknown"
    }

    private var buildNumber: String {
        Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "unknown"
    }

    private func displayName(for module: String) -> String {
        switch module {
        case "bazi_deep":     return String(localized: "深度解析")
        case "compatibility": return String(localized: "合盘")
        default:              return module
        }
    }

    /// Q20 B:重置命盘 — **域定义收口(2026-10-17 拍板):清「命盘域」,保留
    /// 「身份 / 设置 / 钱 / 防刷」四域。**用户重新打开 app 走 onboarding 流程。
    ///
    /// | 域 | 项目 | 处置 |
    /// |---|---|---|
    /// | 命盘域·SwiftData | ChartSnapshot / UserSnapshotLink / CompatibilitySnapshot / DailyFortuneSnapshot / InterpretationCache | 删 |
    /// | 命盘域·UserDefaults | deep M4/M5 输入 + M0 降级标记 + **合盘 5 keys(名单V2/A盘/context/legacy/临时草稿)** + **最近城市选择** | 清 |
    /// | 钱域 | **本地 Entitlement(购买凭证镜像)——保留**:匿名用户同生辰(content_hash 按 出生日+2h时辰桶+时区偏移+性别+经度 6 位小数(≈0.1m)+子时规则 寻址,见 backend `app/core/content_hash.py`)重排后付费章直接解锁,堵「匿名+重置+恢复不了→Apple 双扣款」洞;后端 entitlement 行本就不动;在飞购买续接记录(pending_redeems)同样保留(购买完整性>重置) | 留 |
    /// | 防刷域 | 每日免费次数池(daily_read_count_*)——重置**不回满**当日额度(午夜自然重置) | 留 |
    /// | 身份域 | user_local_id + Keychain 登录全套(重置 ≠ 登出 ≠ 换设备身份) | 留 |
    /// | 设置域 | 语言(子时规则设置行 2026-10-18 拔除,不再有此 UserDefaults 键);hasSeenOnboarding 清(重走引导) | 语言留,onboarding 清 |
    ///
    /// InterpretState 是 ViewModel UI enum(非 PersistentModel),不在删除范围。
    /// 用 fetch + loop delete 范式(与 UserSnapshotLinkStore / DailyFortuneSnapshotStore 一致,
    /// SwiftData batch `delete(T.self)` 在当前 Swift 编译器推断失败)。
    ///
    /// **失败处理**(CLAUDE.md 错误显式传播):catch 回滚 pending changes,
    /// 不设 hasSeenOnboarding,弹错误 alert 让用户知道操作没成功。
    ///
    /// **已知 sync 缺口**:已登录用户重置后重新走完 onboarding,下次 App 启动时
    /// RootTabView.onAppear 的 syncManager.pull() 会从云端拉回老命盘。
    /// 后端 sync_push 是 UPSERT-only(无 delete endpoint),客户端无法单方面清空云端。
    /// TODO(后端):加 DELETE /api/sync 或 sync_push 改 diff 语义。
    /// 暂不阻断本功能:v1 sync 后端尚未上线生产,且重置是低频操作。
    // MARK: - 账号删除(2026-11-24)

    /// 删除流程(确认 dialog 的 destructive 按钮):重认证 → DELETE →
    /// 本地清理 → 成功提示。TASK-15 起按 AccountManager.state 的 provider
    /// 分流:Apple → 弹系统认证框拿新鲜 authorizationCode(一次性,10 分钟
    /// 有效,吊销链路用);其他 provider(Google 登录 UI 已只留 SIWA,休眠态)
    /// 后端不要求重认证,直接 code=nil 删除;取不到当前用户 = 状态异常,
    /// 显式报错(不默认当 Apple 处理)。
    enum DeleteReauthDecision {
        case needsAppleReauth
        case skipReauth
    }

    static func deleteReauthDecision(
        provider: AuthProvider?
    ) throws -> DeleteReauthDecision {
        guard let provider else {
            throw AccountDeleteStateError.noSignedInUser
        }
        return provider == .apple ? .needsAppleReauth : .skipReauth
    }

    /// 删号流程状态错误(TASK-15):纯函数抛给调用方转 failed 弹窗。
    enum AccountDeleteStateError: LocalizedError {
        case noSignedInUser

        var errorDescription: String? {
            switch self {
            case .noSignedInUser:
                return L10n.AccountDelete.failed
            }
        }
    }

    private func performAccountDeletion() async {
        // 0. TASK-15:按 provider 分流(Apple → 重认证;其他 → 直接删)
        let provider: AuthProvider?
        if case .signedIn(let user) = env.accountManager.state {
            provider = user.provider
        } else {
            provider = nil
        }
        let authCode: String?
        do {
            switch try Self.deleteReauthDecision(provider: provider) {
            case .needsAppleReauth:
                // 1. Apple 重认证拿新鲜 authorizationCode(一次性,10 分钟有效)
                authCode = try await requestFreshAppleAuthorizationCode()
            case .skipReauth:
                authCode = nil
            }
        } catch is CancellationError {
            // 用户取消系统认证框 = 放弃删除,不算错误
            AppLogger.app.info("account.delete.apple_reauth_cancelled")
            return
        } catch let e as AccountDeleteStateError {
            deleteAccountError = e.errorDescription
            return
        } catch {
            deleteAccountError = String(
                format: L10n.AccountDelete.appleAuthFailedFormat,
                error.localizedDescription)
            return
        }

        // 2. DELETE(强登录路由:Keychain JWT 注入由 APIClient send 统一处理)
        do {
            _ = try await env.apiClient.deleteAccount(appleAuthorizationCode: authCode)
        } catch {
            deleteAccountError = (error as? LocalizedError)?.errorDescription
                ?? L10n.AccountDelete.networkFailed
            return
        }

        // 3. 本地清理(外评 3.4 三条件:登出清 Keychain / 本地 entitlement
        //    失效 / 本机命盘保留——文案已明示)。TASK-16:失效不再静默——
        //    失败写待办标记(含命中行 txIds 快照,精确补偿)下次启动重试;
        //    身份先取局部(登出后取不到)。
        let userId = UserIdentity.currentUserId
        let userLocalId = UserIdentity.userLocalId
        var localDeactivationPending = false
        do {
            try env.entitlementStore.deactivateAllForAccount(
                userId: userId, userLocalId: userLocalId)
        } catch {
            localDeactivationPending = true
            env.entitlementStore.markPendingLocalDeactivation(
                userId: userId, userLocalId: userLocalId)
            AppLogger.persistence.error(
                "op=profile.deleteAccount.localDeactivation_failed pendingMarked error=\(String(describing: error), privacy: .public)"
            )
        }
        env.accountManager.signOut()
        // TASK-40.2:删号后清掉该账号在待上报队列里的替换记录(nil 项保留——
        // 未登录时入队的替换与账号无关,报给下一个登录的账号)。失败只记日志,
        // 不做补偿标记:云端账号已删,残留项只是本机 UserDefaults 里几条永远
        // 报不出去的 JSON,不会报错账号也不构成资损(对比上面的 entitlement
        // 清理要打 pending 标记,是因为 entitlement 关联真金白银)
        do {
            try ChartReplacementOutbox().removeAll(accountId: userId)
        } catch {
            AppLogger.persistence.error(
                "op=profile.deleteAccount.outbox_clean_failed userId=\(userId.prefix(8), privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
        }
        Analytics.accountDeleted()

        // 4. 成功提示(一帧延迟,对齐 resetError 的 iOS 17 alert workaround;
        //    本机失效未完成时换「下次打开时更新」文案 TASK-16)
        let pending = localDeactivationPending
        Task { @MainActor in
            deleteAccountLocalPending = pending
            deleteAccountDone = true
        }
    }

    /// 重新 Sign in with Apple 拿新鲜 authorizationCode(删号前重认证,
    /// Apple 5.1.1(v) + 后端吊销链路的客户端半边)。
    ///
    /// 抛 CancellationError = 用户取消;其他错误原样抛(调用方区分展示)。
    private func requestFreshAppleAuthorizationCode() async throws -> String? {
        try await withCheckedThrowingContinuation { continuation in
            let provider = ASAuthorizationAppleIDProvider()
            let request = provider.createRequest()
            request.requestedScopes = []  // 删号重认证不需要 fullName/email
            let controller = ASAuthorizationController(authorizationRequests: [request])
            let delegate = ReauthDelegate(continuation: continuation)
            // delegate 必须挂上(controller.delegate / presentationContextProvider
            // 都是 weak 引用)——漏挂 delegate = 回调永不送达,continuation 泄漏
            controller.delegate = delegate
            controller.presentationContextProvider = delegate
            // framework 不保证在请求飞行期间持有 controller(局部变量出作用域
            // 即可能释放,系统认证框照常弹但回调丢失)——静态槽位强引用保活,
            // 回调首达时清空(单值槽,重入覆盖,不累积)
            ReauthDelegate.activeController = controller
            controller.performRequests()
            // delegate 保活:挂在 controller 上的 objc 关联 RETAIN(controller
            // 由静态槽保活 → delegate 随之存活到回调)
            objc_setAssociatedObject(controller, &ReauthDelegate.associationKey,
                                     delegate, .OBJC_ASSOCIATION_RETAIN)
        }
    }

    /// ASAuthorizationController 回调桥(一次性,删号重认证专用)。
    private final class ReauthDelegate: NSObject,
        ASAuthorizationControllerDelegate, ASAuthorizationControllerPresentationContextProviding {
        nonisolated(unsafe) static var associationKey: UInt8 = 0
        /// 回调前对 controller 的强引用(见 requestFreshAppleAuthorizationCode)。
        nonisolated(unsafe) static var activeController: ASAuthorizationController?
        private let continuation: CheckedContinuation<String?, Error>
        private var hasResumed = false  // 防双回调(理论一次,防御)

        init(continuation: CheckedContinuation<String?, Error>) {
            self.continuation = continuation
        }

        /// 首达回调统一收口:清保活槽 + 只 resume 一次。
        private func resumeOnce(_ body: () -> Void) {
            guard !hasResumed else { return }
            hasResumed = true
            Self.activeController = nil
            body()
        }

        func authorizationController(
            controller: ASAuthorizationController,
            didCompleteWithAuthorization authorization: ASAuthorization
        ) {
            resumeOnce {
                guard let credential = authorization.credential
                        as? ASAuthorizationAppleIDCredential,
                      let codeData = credential.authorizationCode,
                      let code = String(data: codeData, encoding: .utf8),
                      !code.isEmpty else {
                    continuation.resume(throwing: AccountDeleteError.missingAuthorizationCode)
                    return
                }
                continuation.resume(returning: code)
            }
        }

        func authorizationController(
            controller: ASAuthorizationController, didCompleteWithError error: Error
        ) {
            resumeOnce {
                if let authError = error as? ASAuthorizationError,
                   authError.code == .canceled {
                    // 用户取消系统认证框:Apple 侧是 ASAuthorizationError.canceled,
                    // 统一翻译成 CancellationError(调用方按「放弃删除」处理,
                    // 不弹错误 alert)
                    continuation.resume(throwing: CancellationError())
                } else {
                    continuation.resume(throwing: error)
                }
            }
        }

        func presentationAnchor(
            for controller: ASAuthorizationController
        ) -> ASPresentationAnchor {
            // 前台 scene 的 key window——ASPresentationAnchor() 空构造是不挂
            // scene 的隐藏窗口,锚点语境不完整;取不到时才回退空构造
            UIApplication.shared.connectedScenes
                .compactMap { ($0 as? UIWindowScene)?.keyWindow }
                .first ?? ASPresentationAnchor()
        }
    }

    private enum AccountDeleteError: LocalizedError {
        case missingAuthorizationCode

        var errorDescription: String? {
            switch self {
            case .missingAuthorizationCode:
                return L10n.AccountDelete.noAuthCode
            }
        }
    }

    private func resetAllData() {
        do {
            // 显式逐类型 fetch + delete(对齐项目其他 Store 范式)。
            // Entitlement 刻意不在清单(钱域,见上方域定义表)——删了会让匿名用户
            // 的已购内容在重排同盘后无法解锁(消耗型已 finish 不进 Transaction.all,
            // 匿名又调不了后端列表端点),重新购买 = Apple 真扣第二次款。
            try fetchAndDeleteAll(UserSnapshotLink.self)
            try fetchAndDeleteAll(ChartSnapshot.self)
            try fetchAndDeleteAll(CompatibilitySnapshot.self)
            try fetchAndDeleteAll(DailyFortuneSnapshot.self)
            try fetchAndDeleteAll(InterpretationCache.self)
            // S多会话(2026-11-05 red-team 补):问事会话簿是命盘域数据
            // (chartHash 软引用 + 用户私问自由文本)——漏删会让重排同盘后
            // 旧问答在新盘复活,或成永不清理的隐私残骸
            try fetchAndDeleteAll(AskConversation.self)
            try context.save()
            // L2/F4:M4/M5 用户输入按盘存 UserDefaults(不在 SwiftData),随全量
            // 数据一并前缀清扫(隐私口径与命盘数据同级)
            DeepUserInputPersistence.clearAll()
            // F5(2026-10-06):M0 STALE 降级标记同存 UserDefaults,同批清扫
            // (命盘数据已全删,标记无主即噪音)
            DeepStaleM0MarkerPersistence.clearAll()
            // 域定义收口(2026-10-17):合盘 5 keys(名单 V2/A 盘/context/legacy/
            // 临时草稿)与最近城市选择都属命盘域——对齐确认文案「合盘记录(含
            // 名单)都会被清空」;CityRecentStore 是表单便利,"从零开始"一并清。
            CompatibilityRosterPersistence.clear()
            CityRecentStore.clear()
            // TASK-32.7 / 32.8:待完成的「修改出生信息」(记录里带完整出生信息)与待上报的
            // 命盘替换同属命盘域。前者不清的话下次启动会重放——把用户刚抹掉的出生信息
            // 重新排盘写回本机、再发给服务端改绑;后者不清的话下次 pull / push 前会把一条
            // 对应「本机已无此盘」的换盘报上去,云端旧盘下云
            BirthEditJournal.clear()
            ChartReplacementOutbox().clear()
            // TASK-49.1:正在看的别人的盘与「买过命书的别人叫什么」同属命盘域(都由
            // 出生信息派生的 hash + 称呼组成),一并清掉。必须在 hasSeenOnboarding = false
            // **之前**:那一句会触发各页按「没有自己的盘」重新取盘,此时记录得已经没了
            ViewedChartPersistence.clear()
            PurchasedChartNames.clear()
            // T12(2026-11-23):AI 数据授权记录归入设置域清除——重走 onboarding
            // 时确认 sheet 重新要求勾选(Apple 5.1.2(i) 审计口径:重置 = 撤回)
            DataConsent.clear()
            // 用 @AppStorage 写,RootTabView 的 @AppStorage("hasSeenOnboarding") 立即响应触发 onboarding sheet
            hasSeenOnboarding = false
            AppLogger.app.info("重置命盘完成，hasSeenOnboarding=false，RootTabView 应立即弹 onboarding sheet")
            // 不调 syncManager.push():本地命盘已全删,push 收集到空列表。
            // 后端 sync_push 是 UPSERT-only(无 delete endpoint),空 push 是 no-op,不会清云端。
            // 已知缺口见上方注释,TODO(后端):加 DELETE /api/sync 或 sync_push 改 diff 语义后,
            // 在此处(以及 pull 逻辑)补 push 调用。
        } catch {
            // 失败回滚 pending changes,避免部分 delete 标记残留导致脏状态
            context.rollback()
            AppLogger.app.error("重置命盘失败 error=\(String(describing: error), privacy: .public)")
            // 向用户显式报错,不静默吞。人话文案(2026-08-16 ErrorCode 清理:
            // SwiftData 原始 localizedDescription 是英文技术细节,不进 UI;
            // 原始 error 已记上方日志)。
            // 延迟一帧赋值:iOS 17 在同一 runloop 内连续呈现两个 alert(确认 alert dismiss → 错误 alert present)
            // 可能被吞掉。Task { @MainActor in } 让出当前 runloop,经实证可规避此问题。
            // 注意:这不是 SwiftUI 契约保证,而是 iOS 17 实测有效的经验性 workaround。
            let msg = String(localized: "重置未完成，数据未变更，请重试")
            Task { @MainActor in
                resetError = msg
            }
        }
    }

    /// 通用 helper:fetch 所有 instance + 逐个 delete。
    /// 对齐项目其他 Store(UserSnapshotLinkStore / DailyFortuneSnapshotStore)的 instance-based 删除范式。
    private func fetchAndDeleteAll<T: PersistentModel>(_ type: T.Type) throws {
        let instances = try context.fetch(FetchDescriptor<T>())
        for instance in instances {
            context.delete(instance)
        }
    }
}

// MARK: - UnstampedSeal(未钤虚线印,落款角标/登录引导盒)

/// 虚线空心印:登录前的「未钤」态(与 SealStamp 朱印互为阴阳,「我的」tab 图标同款语义)。
/// dashed hairline 专用于临时态(DESIGN.md),登录后由 SealStamp「我」替换。
private struct UnstampedSeal: View {
    let character: String
    var size: CGFloat

    var body: some View {
        RoundedRectangle(cornerRadius: size * 0.12)
            .stroke(BaziTheme.hairlineDashed, style: StrokeStyle(lineWidth: 1.4, dash: [4, 3]))
            .frame(width: size, height: size)
            .overlay(
                Text(character)
                    .font(BaziFont.display(size: size * 0.48))
                    .foregroundStyle(BaziTheme.inkMuted)
            )
            .rotationEffect(.degrees(-3))
            .accessibilityHidden(true)
    }
}

// MARK: - ZodiacAvatarMark(生肖头像位三态表达,S08)
// 2026-09-25 暗色走查 #11:本组件迁至 Shared/ZodiacHelper.swift(internal),
// 合盘命主行与「我的」tab 命主块共用同一头像语言(原合盘为 inkDeep 圆底首字,
// 暗色下反转成亮白圆,与生肖线稿体系割裂)。
