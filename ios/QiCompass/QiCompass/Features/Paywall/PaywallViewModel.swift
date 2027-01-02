import Foundation
import StoreKit

/// 付费 module 枚举(M4 抽出):集中管理深度解析 / 合盘两个付费场景的差异字段。
///
/// - productId:Apple StoreKit SKU(M3b PurchaseManager.purchase 用)
/// - entitlementModule:后端 redeem 的 module 字段(bazi_deep / compatibility,不含 _free/_paid 后缀)
/// - title:UI 标题(深度命书 / 合盘解读)
/// - paidChapters:付费章节列表(PaywallView 锁标显示)
/// - fallbackPrice:Product 加载失败时的兜底价格(MONETIZATION.md §商品 SKU 美元基准价)
enum PaywallModule {
    case deepAnalysis
    case compatibility

    /// Apple StoreKit product id
    var productId: String {
        switch self {
        case .deepAnalysis: return AppleProductID.deepAnalysisSingle
        case .compatibility: return AppleProductID.compatibilitySingle
        }
    }

    /// 后端 entitlement module 字段(传 redeem,不含 _free/_paid 后缀)
    var entitlementModule: String {
        switch self {
        case .deepAnalysis: return EntitlementModule.baziDeep
        case .compatibility: return EntitlementModule.compatibility
        }
    }

    /// UI 标题
    var title: String {
        switch self {
        case .deepAnalysis: return String(localized: "深度命书")
        case .compatibility: return String(localized: "合盘解读")
        }
    }

    /// 付费章节列表
    ///
    /// 2026-09-30 S4:深度清单从旧单文本解读的 8 类命名改为
    /// 直接派生自 ModuleID 付费章(M2-M7,6 章)——付费墙展示与目录/阅读页
    /// 同一本书,消灭「墙上一本书、进屋另一本」的脱节(BP 评审 R8)。
    var paidChapters: [String] {
        switch self {
        case .deepAnalysis:
            return ModuleID.allCases
                .filter(\.isPaid)
                .map(\.chapterName)
        // 五行共振改造(S1):第一章「爱情深度」→「五行共振」,与锁标 previewChapters 对齐
        case .compatibility: return ["五行共振", "合作事业", "财运合拍", "流年同步"]
            .map { NSLocalizedString($0, value: $0, comment: "") }
        }
    }

    /// 章节静态预告行(2026-09-27 review:只有标题没信息量)。
    /// 与 paidChapters 平行排列,count 一致性由测试守护
    /// (PaywallContractStepTests);2026-09-30 S4 对齐 M2-M7 新副标题口径,
    /// 短句(≤16 字,PaywallContractStepTests 守护;2026-11-24 捌章 teaser
    /// 换拍板原句后 12→16)、不推销、不绝对化。2026-12-14 付费墙改版:
    /// 价格块退役后字号 9.5 → 11、色 inkMutedSecondary → inkMuted(原约 2:1 太淡)。
    /// 键 = 简中原文(`chapterTeaserKeys`);三语译文齐全由测试按各语言
    /// 的 `Localizable.strings` 守护(TASK-38.9)。
    var chapterTeasers: [String] {
        chapterTeaserKeys.map { NSLocalizedString($0, value: $0, comment: "") }
    }

    /// `chapterTeasers` 的键(与 paidChapters 平行;单测据此逐语言查译文表)。
    var chapterTeaserKeys: [String] {
        switch self {
        case .deepAnalysis: return [
            "如有神助和倒霉透顶，差的不是运气",
            "怎样跑最顺，哪里会失灵",
            "精力的起落与最佳回血法",
            "怎么赚最顺，哪里易漏财",
            "在哪儿使一分力，能得到三分的效果",
            "押注一件事，90天行动",
        ]
        case .compatibility: return [
            "谁滋养谁，谁消耗谁",
            "共事契合与分工",
            "金钱观与共同财运",
            "未来三年的同频窗口",
        ]
        }
    }

    /// 标题副题:点名免费两章(消灭「余下」无上下文)+ 撤掉旧的
    /// 「全设备同步」承诺(匿名购买语义下同步需绑定账号,购买成功后的绑定提示承载)。
    /// 2026-09-30 S4:深度付费章数随清单重排 8 → 6(捌 → 陆),与目录一致。
    var freeChaptersHint: String {
        switch self {
        case .deepAnalysis: return String(localized: "人生主线与天赋本事两章已免费 · 余下陆章一次解锁")
        case .compatibility: return String(localized: "基础相处与互补总览两章已免费 · 余下肆章一次解锁")
        }
    }

    /// 付费墙标题。2026-12-14 改为按模块的整句词条:原「解锁余下%@章」把
    /// 大写数字插进句子,英文界面读作「Unlock the remaining 陆 chapters」。
    /// 章数与 paidChapters 一致由测试守护(同 freeChaptersHint)。
    var headerTitle: String {
        switch self {
        case .deepAnalysis: return String(localized: "paywall.header.deep")
        case .compatibility: return String(localized: "paywall.header.compat")
        }
    }

    /// 购买成功页标题(2026-12-14 付费墙改版 D4:未绑定账号的用户买完原地看到)。
    var unlockedTitle: String {
        switch self {
        case .deepAnalysis: return String(localized: "paywall.unlocked.title.deep")
        case .compatibility: return String(localized: "paywall.unlocked.title.compat")
        }
    }

    /// 购买成功页的绑定理由:匿名购买只认这台设备,绑定账号后换手机也能找回
    /// (登录时后端按安装 ID 把匿名购买补绑到账号,见 backend auth sign-in backfill)。
    var bindingPitch: String {
        switch self {
        case .deepAnalysis: return String(localized: "paywall.unlocked.pitch.deep")
        case .compatibility: return String(localized: "paywall.unlocked.pitch.compat")
        }
    }

    /// 价格加载中 / 失败时的 fallback:美元基准价(MONETIZATION.md §商品 SKU;v1 不上中国大陆,
    /// 不用人民币)。改基准价时同步改这里;各区域真价以 StoreKit displayPrice 为准
    var fallbackPrice: String {
        switch self {
        case .deepAnalysis: return "$17.99"
        case .compatibility: return "$12.99"
        }
    }
}

/// PaywallView 的状态机(M3c)。
///
/// 流程:
/// - idle → 用户点 CTA
/// - purchasing → PurchaseManager.purchase() 进行中(CTA disabled + spinner)
/// - success → 写入 entitlement 成功 → onPurchaseSuccess 触发(宿主立即开始生成付费章);
///   sheet 去留由 PaywallView 按账号绑定态决定(`PaywallBindingOffer`,2026-12-14 D4)
/// - failed(message) → 失败(message 显示给用户)
///
/// M3a/c Mock 模式:PurchaseManager.purchase() 不真调 StoreKit,
/// 直接写本地 SwiftData → 几乎不可能失败(除非 SwiftData 写入异常)。
/// M3b 接真 StoreKit 后,failed 可能来自 Apple 网络故障 / 用户取消 / 后端 redeem 失败。
@Observable
@MainActor
final class PaywallViewModel {
    enum State: Equatable {
        case idle
        case purchasing
        case success
        case failed(String)
    }

    /// 恢复购买状态机(2026-09-27):
    /// - idle → restoring → restored(恢复成功,内容将解锁)
    /// - restoring → nothingFound(扫描完成无可恢复——消耗型 + 未绑账号的诚实结果)
    /// - restoring → failed(AppStore.sync 网络失败 / redeem 失败;用户取消静默回 idle)
    enum RestoreState: Equatable {
        case idle
        case restoring
        case restored
        case nothingFound
        case failed(String)
    }

    var restoreState: RestoreState = .idle

    /// Product 加载状态(T3):sheet 弹出即触发 loadProduct,加载完成刷新价格文案。
    /// 加载失败仍允许 purchase(用 AppleProductID 硬编码 id 兜底,真购买时再让 StoreKit 自己报错)。
    enum ProductState: Equatable {
        case loading
        case loaded(displayPrice: String)  // Product.displayPrice 已本地化(按用户 App Store 区域)
        case failed  // 加载失败,UI 走 fallback
    }

    var state: State = .idle
    var productState: ProductState = .loading

    let module: PaywallModule
    /// 个人化内容(TASK-35,付费墙改版 D1 = A+B):主线桥接 + 每章的「据 / 交付」。
    /// 由宿主在弹出付费墙前用 `PaywallPersonalLines` 算好传入;nil(测试 / 拿不到
    /// 命盘或模块文本)→ 付费墙退回静态预告行,行为与改版前一致。
    let personal: PaywallPersonalLines?
    private let contentHash: String
    private let purchaseManager: PurchaseManager

    /// S07 时辰未知拦截判据(单一事实源 = chart 存档 payload,由调用方从
    /// `BaziResponse.hourUnknownGate` 传入,VM/View 不重复推断)。默认 `.hourKnown`
    /// = 老调用点(每日运势历史解锁等)零改动,行为与现状完全一致。
    let hourUnknownGate: HourUnknownGate

    /// S10「我确实不知道」静默态(单一事实源 = 存档 payload `isHourSilenced`,
    /// 由调用方传入;默认 false = 老调用点零改动)。拦截页文案降中性(D7 第 4 条:
    /// 不再主动提示,入口保留)。
    let hourUnknownSilenced: Bool

    /// S10 补时辰触点(D7 触点 3,转化最高位置):拦截态 CTA → 打开补时辰 sheet。
    /// 由宿主注入(典型:dismiss 付费墙 + 打开 AddHourSheet);nil = 无宿主注入
    /// → CTA 不渲染(不可完成动作不展示按钮)。
    let onAddHour: (() -> Void)?

    /// 购买 / 恢复成功回调(由调用方注入:解锁后**立即**开始生成付费内容)。
    ///
    /// 2026-12-14 付费墙改版(D4)起不再负责关 sheet:未绑定账号的用户买完要
    /// 在原地看到「已解锁 + 绑定账号」,生成不能等用户关掉这一页才开始。
    /// 关闭由 PaywallView 自己做(`@Environment(\.dismiss)`):已绑定账号 /
    /// 恢复成功直接关,未绑定先显示绑定提示、点「先去读」再关。
    var onPurchaseSuccess: (() -> Void)?

    /// S07:付费墙是否处于拦截态(无时辰用户——不展示价格/不触发 purchase)。
    /// 日柱确定与日柱歧义的无时辰用户在此同形态(后者正常到不了付费墙,
    /// 传入只是防御;两类用户的分层拦截在内容页闸门完成,见 slice 文档)。
    var isPurchaseIntercepted: Bool {
        hourUnknownGate != .hourKnown
    }

    /// 标题下面的一行小字(TASK-49.5):看别人时打开付费墙写「这是妈妈的命书,和你自己那份
    /// 分开购买」;看自己时 nil、不显示。只加在标题区——底部购买区的高度有 `PaywallLayoutTests`
    /// 量着,不碰。
    let ownerLine: String?

    init(
        module: PaywallModule,
        contentHash: String,
        purchaseManager: PurchaseManager,
        hourUnknownGate: HourUnknownGate = .hourKnown,
        hourUnknownSilenced: Bool = false,
        personal: PaywallPersonalLines? = nil,
        onAddHour: (() -> Void)? = nil,
        onPurchaseSuccess: (() -> Void)? = nil,
        ownerLine: String? = nil
    ) {
        self.module = module
        self.personal = personal
        self.contentHash = contentHash
        self.purchaseManager = purchaseManager
        self.hourUnknownGate = hourUnknownGate
        self.hourUnknownSilenced = hourUnknownSilenced
        self.onAddHour = onAddHour
        self.onPurchaseSuccess = onPurchaseSuccess
        self.ownerLine = ownerLine
    }

    /// 恢复购买(「恢复购买」按钮;拦截态守卫与 purchase() 同构——
    /// S07 拦截态不渲染按钮,这里保证 restorePurchases 全程不可达)。
    func restore() async {
        // 技术坑(对齐 purchase() 既有模式):OSLogMessage 字符串插值是 lazy
        // capture,instance property 必须先提到 local
        let entitlementModule = module.entitlementModule
        guard !isPurchaseIntercepted else {
            AppLogger.app.warning(
                "paywall.restore.skip reason=hour_unknown_intercepted module=\(entitlementModule, privacy: .public)"
            )
            return
        }
        guard restoreState != .restoring else {
            AppLogger.app.info("paywall.restore.skip reason=already_restoring")
            return
        }
        AppLogger.app.info("paywall.restore.start module=\(entitlementModule, privacy: .public)")
        restoreState = .restoring
        do {
            let outcome = try await purchaseManager.restorePurchases(
                contentHash: contentHash,
                module: entitlementModule
            )
            switch outcome {
            case .restored:
                AppLogger.app.info("paywall.restore.ok module=\(entitlementModule, privacy: .public)")
                restoreState = .restored
                onPurchaseSuccess?()  // 恢复成功等同解锁,触发宿主重查 entitlement
            case .nothingFound:
                AppLogger.app.info("paywall.restore.nothing_found module=\(entitlementModule, privacy: .public)")
                restoreState = .nothingFound
            }
        } catch let error as PurchaseError {
            if error.isSilent {
                // 用户取消 Apple ID 认证:静默回 idle(HIG 同 purchase 取消)
                AppLogger.app.info("paywall.restore.silent_cancel")
                restoreState = .idle
            } else {
                AppLogger.app.error(
                    "paywall.restore.failed error=\(String(describing: error), privacy: .public)"
                )
                restoreState = .failed(error.localizedDescription)
            }
        } catch {
            AppLogger.app.error(
                "paywall.restore.unknown_error error=\(String(describing: error), privacy: .public)"
            )
            restoreState = .failed(String(localized: "恢复失败，请稍后重试"))
        }
    }

    /// 加载 Product(显示动态价格)。sheet onAppear 时调,失败时走 fallback。
    ///
    /// S07:拦截态**不加载 StoreKit product**(D6 拦购买三件套之一)——
    /// productState 停留 `.loading`(拦截态 UI 不消费价格,恒走占位布局)。
    func loadProduct() async {
        guard !isPurchaseIntercepted else {
            let entitlementModule = module.entitlementModule
            AppLogger.app.info(
                "paywall.product.skip reason=hour_unknown_intercepted module=\(entitlementModule, privacy: .public)"
            )
            return
        }
        guard productState == .loading else { return }
        // 闭包捕获 instance property 需先提到 local(对齐 purchase() 风格)
        let productId = module.productId
        do {
            let products = try await Product.products(for: [productId])
            if let product = products.first {
                productState = .loaded(displayPrice: product.displayPrice)
                AppLogger.app.info("paywall.product.loaded id=\(productId, privacy: .public) price=\(product.displayPrice, privacy: .public)")
            } else {
                productState = .failed
                AppLogger.app.error("paywall.product.not_found id=\(productId, privacy: .public)")
            }
        } catch {
            productState = .failed
            AppLogger.app.error("paywall.product.load_failed id=\(productId, privacy: .public) error=\(String(describing: error), privacy: .public)")
        }
    }

    /// CTA 文案(加载完显示真价,加载中/失败 fallback,文案随 module 切换)。
    var displayPriceText: String {
        String(format: String(localized: "解锁%@(%@)"), module.title, rawPriceText)
    }

    /// 裸价格文案(loaded 真价 / loading+failed fallback)。
    /// 2026-12-14 付费墙改版(D2):价格块(润金)退役,价格只出现在按钮上,
    /// 本属性只供 displayPriceText 取值。
    var rawPriceText: String {
        switch productState {
        case .loaded(let displayPrice):
            return displayPrice
        case .loading, .failed:
            return module.fallbackPrice
        }
    }

    func purchase() async {
        // S07 拦截态守卫(纵深防御):拦截态 UI 不渲染购买按钮,此处保证
        // `PurchaseManager.purchase` 全程不可达(路径断言见 PaywallHourUnknownGateTests)。
        // 拦截发生在 purchase 之前,entitlement/purchase 判据零改动(D6)。
        guard !isPurchaseIntercepted else {
            let entitlementModule = module.entitlementModule
            let contentHash = self.contentHash
            AppLogger.app.warning(
                "paywall.purchase.skip reason=hour_unknown_intercepted module=\(entitlementModule, privacy: .public) content_hash=\(contentHash, privacy: .public)"
            )
            return
        }
        guard state != .purchasing else {
            // 规则 1:防重复点击的 silent return 改成 info 日志(便于排查 UI 双击)
            AppLogger.app.info("paywall.purchase.skip reason=already_purchasing")
            return
        }
        // 规则 2:函数入口日志(付费关键路径,Console 必须可追溯)
        // 技术坑:OSLogMessage 字符串插值是 lazy capture,instance property 必须先提到 local
        let productId = module.productId
        let entitlementModule = module.entitlementModule
        let contentHash = self.contentHash
        AppLogger.app.info("paywall.purchase.start product=\(productId, privacy: .public) content_hash=\(contentHash, privacy: .public) module=\(entitlementModule, privacy: .public)")
        // 埋点商品直接取付费模块枚举(不字符串反查 SKU,枚举分支编译期跟随)
        let analyticsProduct: Analytics.PurchaseProduct = (
            module == .compatibility ? .compatSingle : .deepSingle
        )
        Analytics.purchaseStarted(product: analyticsProduct)
        state = .purchasing
        do {
            _ = try await purchaseManager.purchase(
                productId: productId,
                contentHash: contentHash,
                module: entitlementModule
            )
            AppLogger.app.info("paywall.purchase.ok product=\(productId, privacy: .public)")
            Analytics.purchaseSucceeded(product: analyticsProduct)
            state = .success
            onPurchaseSuccess?()
        } catch let error as PurchaseError {
            // PurchaseError 分类:userCancelled 静默回 .idle(Apple HIG 建议取消不打扰);
            // 其他显式显错(.networkFailed / .verificationFailed / .productNotFound / .pending /
            // .backendRedeemFailed / .entitlementStoreFailed)。
            if error.isSilent {
                AppLogger.app.info("paywall.purchase.silent_cancel product=\(productId, privacy: .public)")
                Analytics.purchaseFailed(reason: .cancelled)
                state = .idle
            } else {
                AppLogger.app.error(
                    "paywall.purchase.failed product=\(productId, privacy: .public) error=\(String(describing: error), privacy: .public)"
                )
                let failureReason: Analytics.PurchaseFailureReason
                switch error {
                case .networkFailed: failureReason = .paymentFailed
                case .verificationFailed: failureReason = .verificationFailed
                case .backendRedeemFailed, .entitlementStoreFailed: failureReason = .backendRejected
                default: failureReason = .unknown
                }
                Analytics.purchaseFailed(reason: failureReason)
                // PurchaseError.localizedDescription 由 errorDescription 提供,isSilent=false 时一定有值
                state = .failed(error.localizedDescription)
            }
        } catch {
            // 非 PurchaseError 系统级错误兜底:人话文案(原始 error 已记日志,不进 UI)
            AppLogger.app.error(
                "paywall.purchase.unknown_error product=\(productId, privacy: .public) error=\(String(describing: error), privacy: .public)"
            )
            Analytics.purchaseFailed(reason: .unknown)
            state = .failed(String(localized: "购买未完成，请重试"))
        }
    }
}

// MARK: - 购买成功后的账号绑定提示(2026-12-14 付费墙改版 D4)

/// 付费墙要不要给出「绑定账号」入口(购买成功后的去留 + 恢复没找到时的登录取回,同一判据)。
///
/// 登录不再出现在付费墙上(D4:匿名购买是 2026-09-27 拍板,登录不是前置):
/// - 购买成功:需要 → 原地显示「已解锁 + 绑定账号」;不需要 → 直接关 sheet;
/// - 恢复购买没找到:需要 → 提示「在别的设备用账号买过?登录同一账号即可取回」。
///
/// 「需要」= 账号绑定控件此刻有可做的动作:未登录、登录失败、换取自家账号进行中或失败。
/// 已绑定(signedIn + done)不需要;启动恢复登录态中(loading)与 signedIn + idle
/// (不变量破坏,旧绑定行同样隐藏)也不打扰——绑定入口在「我的」页常在。
enum PaywallBindingOffer {
    static func isNeeded(
        accountState: AccountManager.State,
        exchangeState: AccountManager.ExchangeState
    ) -> Bool {
        switch accountState {
        case .signedOut, .failed:
            return true
        case .signedIn:
            switch exchangeState {
            case .inFlight, .failed: return true
            case .done, .idle: return false
            }
        case .loading:
            return false
        }
    }
}
