import SwiftData
import SwiftUI
import UIKit
import XCTest
@testable import QiCompass

/// 付费墙 sheet 布局守护(2026-08-31 bug:章节清单首章「壹」不可见)。
///
/// 根因:PaywallView 根 View 是不可滚动的固定 VStack,未登录态内容
/// (印章头 + 8 章清单 + 双登录按钮 + 法律注)理想高度远超
/// `.presentationDetents([.medium])` 的内容区高度。超高内容在 sheet
/// 宿主里被垂直居中,上下两端同时裁掉:顶部丢「解」印 + 标题 +
/// 「壹·命盘」行(用户看到清单从「贰」开始),底部丢 Google 按钮 + 法律注。
///
/// 不变量:内容理想高度若超出 .medium 内容区,层级里必须有 UIScrollView
/// 兜底(ScrollView 顶部锚定,永不居中裁切);未来内容变矮到放得下时,
/// 没有 ScrollView 也合法(断言按 if 分支,不锁死实现)。
///
/// 2026-12-14 付费墙改版:按钮 + 小字 + 恢复 + 条款移进固定底栏
/// (`PaywallPurchaseFooter`,safeAreaInset),清单在上方滚动——按钮在 .medium 下
/// 始终可见由结构保证;本文件另守底栏高度预算(底栏太高会把清单挤没)。
@MainActor
final class PaywallLayoutTests: XCTestCase {
    /// iPhone 16 Pro(393×852)上 .medium detent 的内容区近似高度
    /// (852 / 2 - 底部安全区 34 ≈ 392)。
    private static let mediumContentHeight: CGFloat = 392
    private static let phoneWidth: CGFloat = 393
    /// TASK-49.5:看别人时标题下多一行「这是妈妈的命书,和你自己那份分开购买」——有无这一行
    /// 两种高度都要放得下(.medium 不裁切;有这一行时清单更高,仍须在滚动区里)。归属行只加在
    /// 标题区,底栏(`PaywallPurchaseFooter`)不认识它,底栏预算由 `test_purchaseFooter_fitsMediumDetentBudget` 守。
    func test_ownerLine_StaysInTheTitleAreaAndKeepsMediumScrollable() throws {
        let without = try installPaywallInWindow(
            module: .deepAnalysis, personal: Self.personalFixture(for: .deepAnalysis))
        let heightWithout = without.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude)).height
        without.view.removeFromSuperview()

        let withOwner = try installPaywallInWindow(
            module: .deepAnalysis, personal: Self.personalFixture(for: .deepAnalysis),
            ownerLine: "这是妈妈的命书,和你自己那份分开购买")
        defer { withOwner.view.removeFromSuperview() }
        let ideal = withOwner.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude))
        XCTAssertGreaterThan(ideal.height, heightWithout, "归属行应让标题区变高(在标题区,不在别处)")
        if ideal.height > Self.mediumContentHeight {
            XCTAssertTrue(Self.containsScrollView(withOwner.view), "有归属行时超出 .medium 同样必须可滚动")
        }
        // EN 长句(折两行)同样放得下
        let english = try installPaywallInWindow(
            module: .deepAnalysis, personal: nil,
            ownerLine: "This is Great-Grandmother Zhao's reading, bought separately from yours")
        defer { english.view.removeFromSuperview() }
        let idealEN = english.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude))
        if idealEN.height > Self.mediumContentHeight {
            XCTAssertTrue(Self.containsScrollView(english.view), "EN 长句同样必须可滚动")
        }
    }

    /// 固定底栏(空闲态)高度上限:.medium 392pt 里至少给印章头 + 两章清单
    /// (约 60 + 2 × 54)留出位置。中文约 160pt、英文小字折两行约 175pt。
    private static let footerHeightBudget: CGFloat = 200

    private var container: ModelContainer!

    override func setUpWithError() throws {
        try super.setUpWithError()
        container = try ModelContainerFactory.makeInMemory()
    }

    override func tearDownWithError() throws {
        container = nil
        try super.tearDownWithError()
    }

    // MARK: - 不变量(回归守护)

    func test_deepAnalysisPaywall_mediumDetentNeverClips() throws {
        try assertMediumDetentNeverClips(module: .deepAnalysis)
    }

    func test_compatibilityPaywall_mediumDetentNeverClips() throws {
        try assertMediumDetentNeverClips(module: .compatibility)
    }

    /// 没有个人化内容(宿主没传)的回退形态:清单更矮,同样不能裁切。
    func test_paywallWithoutPersonalLines_mediumDetentNeverClips() throws {
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            let host = try installPaywallInWindow(module: module, personal: nil)
            defer { host.view.removeFromSuperview() }
            let ideal = host.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude))
            if ideal.height > Self.mediumContentHeight {
                XCTAssertTrue(Self.containsScrollView(host.view), "回退形态超出 .medium 时也必须可滚动")
            }
        }
    }

    /// 个人化内容让清单更高:必须仍在滚动区里(顶部不会被 sheet 裁掉),且不改变
    /// 固定底栏的高度(底栏预算用例另测)。
    func test_personalLinesMakeTheListTallerButStayScrollable() throws {
        let withPersonal = try installPaywallInWindow(
            module: .deepAnalysis, personal: Self.personalFixture(for: .deepAnalysis))
        defer { withPersonal.view.removeFromSuperview() }
        let plain = try installPaywallInWindow(module: .deepAnalysis, personal: nil)
        defer { plain.view.removeFromSuperview() }
        let size = CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude)
        let tall = withPersonal.sizeThatFits(in: size).height
        let short = plain.sizeThatFits(in: size).height
        XCTAssertGreaterThan(tall, short, "桥接 + 每章多一行「据」应让清单更高")
        XCTAssertTrue(Self.containsScrollView(withPersonal.view), "带个人化内容的付费墙必须可滚动")
        XCTAssertGreaterThan(tall - short, 60, "至少多出桥接块与六行「据」")
    }

    // MARK: - 布局诊断快照(视觉证据)

    /// 在 .medium 高度约束下渲染深度解析付费墙,快照落盘 + 附到 xcresult。
    /// 布局回归时肉眼核对「壹·命盘」是否可见、内容是否顶部锚定。
    func test_deepAnalysisPaywall_mediumSnapshotForVisualInspection() throws {
        let host = try installPaywallInWindow(
            module: .deepAnalysis, personal: Self.personalFixture(for: .deepAnalysis))
        defer { host.view.removeFromSuperview() }

        let png = try XCTUnwrap(snapshotPng(host.view), "快照渲染失败")
        try png.write(to: URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent("qicompass_paywall_medium_deep.png"))
        let attachment = XCTAttachment(uniformTypeIdentifier: "public.png", name: "paywall-medium-deep.png",
                                       payload: png, userInfo: nil)
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    /// 未登录付费墙**暗色**快照(夜宣纸走查,B 章回分段 2026-09-06)。
    func test_deepAnalysisPaywall_mediumDarkSnapshot() throws {
        let host = try installPaywallInWindow(
            module: .deepAnalysis, interfaceStyle: .dark, personal: Self.personalFixture(for: .deepAnalysis))
        defer { host.view.removeFromSuperview() }

        let png = try XCTUnwrap(snapshotPng(host.view), "快照渲染失败")
        try png.write(to: URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent("qicompass_paywall_medium_deep_dark.png"))
        let attachment = XCTAttachment(uniformTypeIdentifier: "public.png", name: "paywall-medium-deep-dark.png",
                                       payload: png, userInfo: nil)
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    /// 付费墙**全高**快照(走查用:.medium 只露出清单上半段;本快照按内容理想高
    /// 撑满窗口渲染整页,清单全部 + 固定底栏)。
    func test_deepAnalysisPaywall_fullHeightSnapshot() throws {
        let host = try installPaywallInWindow(
            module: .deepAnalysis, personal: Self.personalFixture(for: .deepAnalysis))
        defer { host.view.removeFromSuperview() }

        // 固定窗口(挂载默认 .medium 高)下清单只露出上半段。按 sizeThatFits
        // 无条件把 window 撑到内容理想高再重排(内容更矮时收缩到 ideal 同样无害;
        // 改 frame 不涉 trait 重解析,暗色陷阱只针对 overrideUserInterfaceStyle)。
        // window 用 XCTUnwrap:挂载不变量若被破坏,宁可测试失败也不静默产错误快照。
        let ideal = host.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude))
        let window = try XCTUnwrap(host.view.window, "mountInWindow 后 host 必有 window")
        window.frame = CGRect(origin: .zero, size: CGSize(width: Self.phoneWidth, height: ideal.height))
        host.view.frame = window.bounds
        host.view.layoutIfNeeded()
        window.layoutIfNeeded()

        let png = try XCTUnwrap(snapshotPng(host.view), "快照渲染失败")
        try png.write(to: URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent("qicompass_paywall_full_deep.png"))
        let attachment = XCTAttachment(uniformTypeIdentifier: "public.png", name: "paywall-full-deep.png",
                                       payload: png, userInfo: nil)
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    /// 固定底栏高度预算(2026-12-14 付费墙改版)。底栏在 .medium 内容区里占得越多,
    /// 上方章节清单可见的越少;只量空闲态(无错误行 / 无恢复结果行)。
    func test_purchaseFooter_fitsMediumDetentBudget() throws {
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            let env = makeEnvironment()
            let viewModel = PaywallViewModel(
                module: module,
                contentHash: "layout-test",
                purchaseManager: env.purchaseManager
            )
            let host = mountInWindow(
                rootView: PaywallPurchaseFooter(viewModel: viewModel).environmentObject(env),
                height: Self.mediumContentHeight
            )
            defer { host.view.removeFromSuperview() }

            // 量底栏**内容**的高度,要扣掉测试窗口的安全区:在窗口里的 hosting controller
            // `sizeThatFits` 会把安全区算进去(灵动岛机型顶部 54pt)。真实付费墙的底栏走
            // `safeAreaInset(edge: .bottom)`,内容高度不含安全区。2026-12-15 实测:扣掉前
            // 212.7pt 误报超预算,扣掉后 158.7pt;逐块之和 47.3 + 12.7 + 26.3 + 28.3 + 行距
            // 24 + 上下内边距 20 = 158.7,对得上,中文没有任何一行折行
            let ideal = host.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude))
            let safeArea = host.view.safeAreaInsets
            let contentHeight = ideal.height - safeArea.top - safeArea.bottom
            XCTAssertLessThanOrEqual(
                contentHeight, Self.footerHeightBudget,
                "\(module.title) 固定底栏 \(Int(contentHeight))pt 超出预算 \(Int(Self.footerHeightBudget))pt,"
                    + ".medium 下上方章节清单会被挤没"
            )
        }
    }

    /// 改版后两块新形态的快照走查:购买成功面板(未绑定 → Apple 登录 + 先去读)
    /// 与固定底栏(按钮 + 买断 / 更正小字 + 恢复链接 + 条款)。AccountManager 的
    /// state 是 private(set),登录态注入不进真实链路,面板按测试环境当时的登录态渲染。
    func test_unlockedPanelAndFooterSnapshot() throws {
        let env = makeEnvironment()
        let viewModel = PaywallViewModel(
            module: .deepAnalysis,
            contentHash: "layout-test",
            purchaseManager: env.purchaseManager
        )
        let matrix = VStack(spacing: 30) {
            PaywallUnlockedPanel(module: .deepAnalysis, onRead: {})
                .padding(.horizontal, BaziTheme.Spacing.lg)
            PaywallPurchaseFooter(viewModel: viewModel)
        }
        .padding(.vertical, BaziTheme.Spacing.lg)
        .frame(width: Self.phoneWidth)
        .background(BaziTheme.cardSurface)
        .environmentObject(env)

        let host = mountInWindow(rootView: matrix, height: 720)
        defer { host.view.removeFromSuperview() }

        let png = try XCTUnwrap(snapshotPng(host.view), "快照渲染失败")
        try png.write(to: URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent("qicompass_paywall_unlocked_footer.png"))
        let attachment = XCTAttachment(uniformTypeIdentifier: "public.png", name: "paywall-unlocked-footer.png",
                                       payload: png, userInfo: nil)
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    // MARK: - 实现

    private func assertMediumDetentNeverClips(module: PaywallModule) throws {
        // 带个人化内容(清单最高的形态)验证不裁切
        let host = try installPaywallInWindow(module: module, personal: Self.personalFixture(for: module))
        defer { host.view.removeFromSuperview() }

        let ideal = host.sizeThatFits(in: CGSize(width: Self.phoneWidth, height: .greatestFiniteMagnitude))
        let hasScrollView = Self.containsScrollView(host.view)

        if ideal.height > Self.mediumContentHeight {
            XCTAssertTrue(
                hasScrollView,
                "PaywallView 理想高度 \(Int(ideal.height))pt 超出 .medium 内容区 ~\(Int(Self.mediumContentHeight))pt，"
                    + "但层级中没有 UIScrollView → 超高内容会被 sheet 垂直居中裁掉上下两端"
                    + "(2026-08-31 首章「壹」不可见回归)"
            )
        }
    }

    /// 构造真实 AppEnvironment(Mock 客户端 + 内存容器),把 PaywallView
    /// 装进临时 UIWindow 并按 .medium 内容区尺寸布局(离屏渲染需要
    /// window 参与,否则 SwiftUI 不跑 layout、层级不落地)。全高走查由
    /// 调用方挂载后按 sizeThatFits 撑高 window(fullHeight 快照)。
    private func installPaywallInWindow(
        module: PaywallModule,
        interfaceStyle: UIUserInterfaceStyle = .unspecified,
        personal: PaywallPersonalLines? = nil,
        ownerLine: String? = nil
    ) throws -> UIHostingController<some View> {
        let env = makeEnvironment()
        let viewModel = PaywallViewModel(
            module: module,
            contentHash: "layout-test",
            purchaseManager: env.purchaseManager,
            personal: personal,
            ownerLine: ownerLine
        )
        // 真实的 .medium sheet 顶边在屏幕中段,顶部安全区为 0;测试窗口贴着屏幕顶边,
        // 灵动岛机型的 54pt 安全区会把内容整体往下推(2026-12-15 快照里标题上方多出一大块
        // 空白),这里忽略顶部安全区,让快照与真机一致
        return mountInWindow(
            rootView: PaywallView(viewModel: viewModel)
                .environmentObject(env)
                .ignoresSafeArea(edges: .top),
            height: Self.mediumContentHeight,
            interfaceStyle: interfaceStyle
        )
    }

    /// 带个人化内容的夹具(TASK-35):桥接 + 每章都有「据」行,是清单最高、最该被
    /// 检查不裁切的形态。按模块各给一份(深度用 M0 结论句桥接;合盘没有桥接)。
    static func personalFixture(for module: PaywallModule) -> PaywallPersonalLines {
        if module == .compatibility {
            let response = CompatibilityResponse(
                compatibilityHash: "layout-pair", personAChart: nil, personBChart: nil,
                qualitativeAssessment: QualitativeAssessmentDTO(
                    fiveElements: "互补佳", dayMasterRelation: "相生",
                    zodiacMatch: "三合", branchHarmony: "一冲一合"),
                syncedFortune: (2031...2033).map {
                    SyncedFortuneDTO(year: $0, personA: "甲", personB: "乙", sync: "同步走强")
                },
                calcRuleSnapshot: nil)
            let pillars = [DualPillarSource(
                position: L10n.Compatibility.dualDayPillar,
                ganA: "甲", zhiA: nil, nayinA: nil, ganElementA: "wood", zhiElementA: nil,
                ganB: "丁", zhiB: nil, nayinB: nil, ganElementB: "fire", zhiElementB: nil)]
            return PaywallPersonalLines.compat(response: response, pillars: pillars, module: .compatibility)
        }
        return PaywallPersonalLines.deep(
            response: TestCharts.response(contentHash: "layout-personal"),
            m0: """
            { "main_axis": { "headline": "压力推着你走，你靠「学规矩、攒资历」接住它。",
                             "dominant": "七杀", "secondary": "正印", "latent": "伤官" },
              "core_loop": { "from": "七杀", "to": "正印" } }
            """,
            m1: """
            { "innate": [ { "name": "深度理解与转述" } ],
              "defensive": [ { "name": "凡事亲力亲为" } ] }
            """,
            module: .deepAnalysis)
    }

    /// 真实 AppEnvironment(Mock 客户端 + 内存容器)。
    private func makeEnvironment() -> AppEnvironment {
        AppEnvironment(
            modelContainer: container,
            apiClient: MockAPIClient(),
            useMockClient: true
        )
    }

    /// 通用挂载:UIHostingController + 临时 UIWindow + 强制布局。
    /// interfaceStyle 必须在 makeKeyAndVisible **之前**设在 window 上:
    /// 挂载后再改,BaziTheme 的动态色(traitCollection 闭包)不会重新解析。
    private func mountInWindow<V: View>(
        rootView: V,
        height: CGFloat,
        interfaceStyle: UIUserInterfaceStyle = .unspecified
    ) -> UIHostingController<V> {
        let host = UIHostingController(rootView: rootView)
        host.overrideUserInterfaceStyle = interfaceStyle
        let window = UIWindow(frame: CGRect(origin: .zero, size: CGSize(width: Self.phoneWidth, height: height)))
        window.overrideUserInterfaceStyle = interfaceStyle
        window.rootViewController = host
        window.makeKeyAndVisible()
        host.view.frame = window.bounds
        host.view.layoutIfNeeded()
        window.layoutIfNeeded()
        return host
    }

    private static func containsScrollView(_ view: UIView) -> Bool {
        if view is UIScrollView { return true }
        return view.subviews.contains { containsScrollView($0) }
    }

    private func snapshotPng(_ view: UIView) -> Data? {
        // 「解」印是落印动效:初始透明,0.15 / 0.45 秒后才出现(SealStamp)。挂载后立刻截图
        // 拍不到印(2026-12-15 的四张快照都缺印);先让主循环转 1 秒等动效落定再截
        RunLoop.current.run(until: Date().addingTimeInterval(1.0))
        let renderer = UIGraphicsImageRenderer(bounds: view.bounds)
        return renderer.image { _ in
            view.drawHierarchy(in: view.bounds, afterScreenUpdates: true)
        }.pngData()
    }
}
