import SwiftData
import XCTest
@testable import QiCompass

/// 付费墙纯逻辑守护(2026-09-27 匿名购买重构后):
/// - 章节清单/预告行/副题/标题文案一致性(「日主」改名 + teaser 平行守护)
/// - 购买成功后的账号绑定判据(2026-12-14 付费墙改版 D4,`PaywallBindingOffer`)
/// - 恢复购买状态机(restore 状态转移 + 拦截态守卫)
///
/// 人民币大写润金(`ChineseUpperPrice`)随价格块退役删除(2026-12-14 D2,价格只在按钮上)。
final class PaywallContractStepTests: XCTestCase {

    // MARK: - 章节清单(「日元」→「日主」改名 + teaser/副题一致性)

    func test_paidChapters_deep_derivesFromModuleID() {
        // 2026-09-30 S4:付费墙清单与目录/阅读页同一本书——直接派生自
        // ModuleID 付费章(M2-M7),不再维护独立的老 v5 8 类命名
        let expected = ModuleID.allCases
            .filter(\.isPaid)
            .map(\.chapterName)
        XCTAssertEqual(PaywallModule.deepAnalysis.paidChapters, expected,
                       "深度付费清单必须与 ModuleID 付费章一致")
        XCTAssertEqual(expected.count, 6, "付费章 = M2-M7 共 6 章")
        // 「日元」紧挨价格易联想日币(2026-09-27 review)——展示名维度仍然守护
        XCTAssertFalse(PaywallModule.deepAnalysis.paidChapters.contains("日元"),
                       "「日元」不得出现(展示名维度)")
    }

    func test_chapterTeasers_countMatchesPaidChapters_perModule() {
        // teaser 与章名平行排列,PaywallView 按 index 取——count 必须一致
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            XCTAssertEqual(
                module.chapterTeasers.count, module.paidChapters.count,
                "\(module.title) teaser 与章名 count 不一致"
            )
        }
    }

    func test_chapterTeasers_countMatchesPaidChapters_inAllLanguages() throws {
        // TASK-38.9:逐语言核对编译产物里的译文表——每个预告键在 zh-Hans / zh-Hant / en
        // 都有非空译文,条数与付费章数一致(缺译文时 NSLocalizedString 回落简中原文,
        // 条数看着没少,英文界面上却是一行中文;`PaywallPersonalLines` 按下标取,越界会
        // 记 `op=paywallPersonal.teaserMissing` 后显示空行)
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            XCTAssertEqual(
                module.chapterTeaserKeys.count, module.paidChapters.count,
                "\(module.title) 预告键与付费章 count 不一致")
            XCTAssertEqual(
                module.chapterTeasers.count, module.paidChapters.count,
                "\(module.title) 当前语言下预告条数与付费章 count 不一致")
            for lang in ["zh-Hans", "zh-Hant", "en"] {
                let path = try XCTUnwrap(
                    Bundle.main.path(
                        forResource: "Localizable", ofType: "strings",
                        inDirectory: nil, forLocalization: lang),
                    "\(lang).lproj/Localizable.strings 不在 app bundle")
                let table = try XCTUnwrap(
                    NSDictionary(contentsOfFile: path) as? [String: String],
                    "\(lang) Localizable.strings 解析失败:\(path)")
                for key in module.chapterTeaserKeys {
                    let value = try XCTUnwrap(table[key], "\(lang) 缺预告词条「\(key)」")
                    XCTAssertFalse(
                        value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                        "\(lang) 预告词条「\(key)」译文为空")
                }
            }
        }
    }

    func test_chapterTeasers_nonEmpty_andShort() {
        // 静态预告行是 caption 单行——空串或超长都会破版式;≤16 字
        // (2026-11-24 捌章 teaser 换拍板原句:M2 副题/ M6 改写句各 16 字;
        // 2026-12-14 字号 9.5 → 11 后单行约 176pt,仍小于 393 宽屏去掉边距、
        // 徽章后的约 270pt——阈值随拍板对齐)。TASK-35 起这只管「没有个人化内容」
        // 的回退形态;有个人化内容时的两行见下一个用例
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            for teaser in module.chapterTeasers {
                XCTAssertFalse(teaser.isEmpty, "teaser 不得为空")
                XCTAssertLessThanOrEqual(teaser.count, 16, "teaser 过长:\(teaser)")
            }
        }
    }

    /// TASK-35 新口径:每章两行——「交付」行 ≤16 字(caption 单行,同静态预告);
    /// 「据」行是 12.5pt 浓墨,只约束**模板部分**(用户内容置空后)≤22 字——
    /// 最长的是 M5 的两问「会先问你两件事:资产 / 收入概况、风险偏好」(22 字,
    /// 12.5pt 下约 240pt,接近清单列约 270pt 的单行上限;再长就折行,视图用
    /// fixedSize 兜住不截断)。用户内容(M1 名字 / 十神名 / 核心循环)是已生成内容
    /// 的原样摘录,长度不由这里定。
    func test_personalLines_deliveryShort_andBasisTemplateShort() {
        let chart = TestCharts.response(contentHash: "contract-step")
        let deep = PaywallPersonalLines.deep(response: chart, m0: nil, m1: nil, module: .deepAnalysis)
        for chapter in deep.chapters {
            XCTAssertFalse(chapter.delivery.isEmpty)
            XCTAssertLessThanOrEqual(chapter.delivery.count, 16, "交付行过长:\(chapter.delivery)")
        }
        for chapter in PaywallModule.compatibility.chapterTeasers {
            XCTAssertLessThanOrEqual(chapter.count, 16)
        }
        // 「据」行的模板部分(叁 / 肆 是整句静态文案,没有用户内容)
        let empty = ""
        let templates = [
            String(format: L10n.PaywallPersonal.basisTalentDefense, empty, empty),
            String(format: L10n.PaywallPersonal.basisDominant, empty),
            L10n.PaywallPersonal.basisAskHealth,
            L10n.PaywallPersonal.basisAskWealth,
            String(format: L10n.PaywallPersonal.basisCoreLoop, empty, empty),
            String(format: L10n.PaywallPersonal.compatBasisFiveElements, empty),
            String(format: L10n.PaywallPersonal.compatBasisRelation, empty),
            String(format: L10n.PaywallPersonal.compatBasisYears, 0, 0),
        ]
        for template in templates {
            XCTAssertLessThanOrEqual(template.count, 22, "据行的模板部分过长:\(template)")
        }
    }

    func test_freeChaptersHint_namesFreeChapters_andPaidCount() {
        // 副题点名免费两章(消灭「余下」无上下文)+ 不再承诺「全设备同步」
        // (匿名购买语义下同步需绑定账号,由绑定行承载)
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            XCTAssertTrue(module.freeChaptersHint.contains("免费"),
                          "\(module.title) 副题必须点名免费章节")
            XCTAssertFalse(module.freeChaptersHint.contains("全设备同步"),
                           "\(module.title) 副题不得再承诺全设备同步")
        }
        // 2026-09-30 S4:深度付费章 8 → 6(清单对齐 ModuleID),副题章数随之;
        // 从 paidChapters.count 派生大写数字,不再硬编码(与清单永远一致)
        XCTAssertTrue(PaywallModule.deepAnalysis.freeChaptersHint
            .contains(NumeralBadge.numeral(PaywallModule.deepAnalysis.paidChapters.count)),
            "副题章数必须与付费清单一致")
        XCTAssertTrue(PaywallModule.compatibility.freeChaptersHint
            .contains(NumeralBadge.numeral(PaywallModule.compatibility.paidChapters.count)),
            "副题章数必须与付费清单一致")
    }

    // MARK: - 标题 / 购买成功页文案(2026-12-14 付费墙改版)

    func test_headerAndUnlockedTitle_paidCountMatchesPaidChapters() {
        // 标题与成功页标题按模块写整句(不再把大写数字插进句子——英文界面曾读作
        // 「Unlock the remaining 陆 chapters」);章数必须与付费清单一致
        for module in [PaywallModule.deepAnalysis, .compatibility] {
            let numeral = NumeralBadge.numeral(module.paidChapters.count)
            XCTAssertTrue(module.headerTitle.contains(numeral),
                          "\(module.title) 标题章数必须与付费清单一致:\(module.headerTitle)")
            XCTAssertTrue(module.unlockedTitle.contains(numeral),
                          "\(module.title) 成功页标题章数必须与付费清单一致:\(module.unlockedTitle)")
        }
    }

    func test_bindingPitch_perModule_nonEmptyAndDistinct() {
        // 词条漏录时 String(localized:) 原样返回键名——键名不得漏到界面上
        let deep = PaywallModule.deepAnalysis.bindingPitch
        let compat = PaywallModule.compatibility.bindingPitch
        for pitch in [deep, compat] {
            XCTAssertFalse(pitch.isEmpty)
            XCTAssertFalse(pitch.hasPrefix("paywall."), "词条未落 xcstrings:\(pitch)")
        }
        XCTAssertNotEqual(deep, compat, "深度说「这份命书」、合盘说「这对合盘」,不能共用一句")
        for text in [L10n.PaywallUnlocked.bound, L10n.PaywallUnlocked.readFirst,
                     L10n.PaywallUnlocked.read, L10n.PaywallUnlocked.signInToRecover,
                     L10n.PaywallLegal.bindingNotice,
                     PaywallModule.deepAnalysis.headerTitle, PaywallModule.compatibility.headerTitle,
                     PaywallModule.deepAnalysis.unlockedTitle, PaywallModule.compatibility.unlockedTitle] {
            XCTAssertFalse(text.hasPrefix("paywall."), "词条未落 xcstrings:\(text)")
        }
    }

    func test_bindingNotice_promisesFreeCorrection_notRepurchase() {
        // P0(2026-12-14):TASK-32 改绑规则下「更正出生信息需重新购买」是错的;
        // 新口径 = 买断 + 可免费更正一次,不写时限
        let notice = L10n.PaywallLegal.bindingNotice
        XCTAssertFalse(notice.contains("重新购买"), "改绑已上线,不得再说更正需重新购买:\(notice)")
        XCTAssertTrue(notice.contains("免费更正一次"), "按钮下小字须写明可免费更正一次:\(notice)")
        XCTAssertFalse(notice.contains("7 天") || notice.contains("7天"), "改绑规则没有时限:\(notice)")
    }

    // MARK: - 购买成功后的账号绑定判据(PaywallBindingOffer,D4)

    func test_bindingOffer_neededOnlyWhenBindingControlsHaveAnAction() {
        let user = AccountUser(
            provider: .apple, providerUserId: "u1", email: nil, fullName: nil, identityToken: "t"
        )
        // 未登录 / 登录失败 → 要给绑定入口(买完原地提示;恢复没找到提示登录取回)
        XCTAssertTrue(PaywallBindingOffer.isNeeded(accountState: .signedOut, exchangeState: .idle))
        XCTAssertTrue(PaywallBindingOffer.isNeeded(accountState: .failed("x"), exchangeState: .idle))
        // provider 已登录但还没换到自家账号(进行中 / 失败)→ 购买仍未绑账号,要给
        XCTAssertTrue(PaywallBindingOffer.isNeeded(accountState: .signedIn(user), exchangeState: .inFlight))
        XCTAssertTrue(PaywallBindingOffer.isNeeded(accountState: .signedIn(user), exchangeState: .failed("x")))
        // 已绑定 → 买完直接关,不打扰
        XCTAssertFalse(PaywallBindingOffer.isNeeded(accountState: .signedIn(user), exchangeState: .done))
        // 启动恢复登录态中 / 不变量破坏(signedIn + idle)→ 不打扰(旧绑定行同样隐藏)
        XCTAssertFalse(PaywallBindingOffer.isNeeded(accountState: .loading, exchangeState: .idle))
        XCTAssertFalse(PaywallBindingOffer.isNeeded(accountState: .signedIn(user), exchangeState: .idle))
    }

    // MARK: - 恢复购买状态机(RestoreState 转移 + 拦截态守卫)

    @MainActor
    func test_restore_拦截态_守卫与purchase同构() async {
        // S07:拦截态 restore 全程不可达(restoreState 纹丝不动)
        let container = try! ModelContainerFactory.makeInMemory()
        let apiClient = MockAPIClient()
        let purchaseManager = PurchaseManager(
            entitlementStore: EntitlementStore(modelContext: container.mainContext),
            apiClient: apiClient
        )
        let vm = PaywallViewModel(
            module: .deepAnalysis,
            contentHash: "blocked_restore",
            purchaseManager: purchaseManager,
            hourUnknownGate: .hourUnknownDayDetermined
        )
        XCTAssertTrue(vm.isPurchaseIntercepted)

        await vm.restore()

        XCTAssertEqual(vm.restoreState, .idle, "拦截态 restore 必须是 no-op")
    }

    @MainActor
    func test_restore_mock本地无entitlement_nothingFound() async {
        // Mock 路径:本地无当前盘 entitlement → 未找到(消耗型诚实语义)
        try? KeychainHelper.delete(.qicompassUserId)
        let container = try! ModelContainerFactory.makeInMemory()
        let apiClient = MockAPIClient()
        let purchaseManager = PurchaseManager(
            entitlementStore: EntitlementStore(modelContext: container.mainContext),
            apiClient: apiClient
        )
        let vm = PaywallViewModel(
            module: .deepAnalysis,
            contentHash: "no_entitlement_hash",
            purchaseManager: purchaseManager
        )

        await vm.restore()

        XCTAssertEqual(vm.restoreState, .nothingFound)
    }

    @MainActor
    func test_restore_先购买再恢复_restored() async {
        // Mock 路径:匿名购买成功 → 本地已有 → 恢复返回 restored(消耗型同机找回)
        try? KeychainHelper.delete(.qicompassUserId)
        let container = try! ModelContainerFactory.makeInMemory()
        let apiClient = MockAPIClient()
        let purchaseManager = PurchaseManager(
            entitlementStore: EntitlementStore(modelContext: container.mainContext),
            apiClient: apiClient
        )
        let vm = PaywallViewModel(
            module: .deepAnalysis,
            contentHash: "restore_after_buy",
            purchaseManager: purchaseManager
        )

        await vm.purchase()
        XCTAssertEqual(vm.state, .success)

        await vm.restore()
        XCTAssertEqual(vm.restoreState, .restored)
    }

    /// D1(2026-11-06):restore 计数兜底补传 userId 轨——重装/换设备登录用户的
    /// entitlement 行挂在 userId 维度(userLocalId 是新装 UUID),只查
    /// userLocalId 会误报 nothingFound → 诱导对消耗型重复购买(双扣款)。
    @MainActor
    func test_restore_跨设备userId轨道计数_restored() async throws {
        let backendUserId = "99999999-8888-7777-6666-555555555555"
        let crossDeviceLocalId = "old-install-\(UUID().uuidString.prefix(6))"
        let container = try ModelContainerFactory.makeInMemory()
        let entitlementStore = EntitlementStore(modelContext: container.mainContext)
        let apiClient = MockAPIClient()
        let purchaseManager = PurchaseManager(
            entitlementStore: entitlementStore,
            apiClient: apiClient
        )
        // 云端同步落档形态(synchronizeFromBackend 拉回):userId 维度 + 旧设备 localId
        try entitlementStore.upsert(
            transactionId: "tx-restore-crossdevice",
            productId: AppleProductID.deepAnalysisSingle,
            contentHash: "cross_device_hash",
            module: EntitlementModule.baziDeep,
            userLocalId: crossDeviceLocalId,
            userId: backendUserId,
            purchasedAt: .now,
            originalPurchaseDate: .now
        )
        try KeychainHelper.saveString(backendUserId, for: .qicompassUserId)
        defer { try? KeychainHelper.delete(.qicompassUserId) }

        let vm = PaywallViewModel(
            module: .deepAnalysis,
            contentHash: "cross_device_hash",
            purchaseManager: purchaseManager
        )
        await vm.restore()

        XCTAssertEqual(
            vm.restoreState, .restored,
            "登录态 restore 计数兜底必须命中 userId 轨(修复前误报 nothingFound → 诱导重复购买)"
        )
    }

    // MARK: - 防漏单 pending 记录(2026-09-29 listener 续接闭环)

    /// PendingRedeemStore 是购买失败时点的资损关键持久化:listener 续接
    /// redeem 靠它拿回 content_hash/module(消耗型交易本体不带)。round-trip
    /// 与清记录语义在此锁定;显式清理防模拟器容器跨轮残留(DailyReadCounter 教训)。
    func test_pendingRedeemStore_roundTrip_andRemove() {
        UserDefaults.standard.removeObject(forKey: "qicompass.pending_redeems.v1")
        defer { UserDefaults.standard.removeObject(forKey: "qicompass.pending_redeems.v1") }

        // 空 → nil
        XCTAssertNil(PendingRedeemStore.get(txId: "tx_missing"))

        // set → get 按字段还原
        PendingRedeemStore.set(
            txId: "tx_001",
            .init(
                productId: "com.qicompass.deep_analysis.single",
                contentHash: "hash_abc",
                module: EntitlementModule.baziDeep
            )
        )
        let record = PendingRedeemStore.get(txId: "tx_001")
        XCTAssertEqual(record?.productId, "com.qicompass.deep_analysis.single")
        XCTAssertEqual(record?.contentHash, "hash_abc")
        XCTAssertEqual(record?.module, EntitlementModule.baziDeep)

        // 同 txId 不同上下文 → 保留首条不覆盖(2026-09-30 keep-first 语义:
        // 首条 redeem 可能已在他处兑现到一半[客户端超时但后端已提交],被顶掉后
        // listener 拿新 hash 续接会撞 ENTITLEMENT_ERROR 清档收尾,首条对应的
        // 本地 entitlement 从此无人补写)
        PendingRedeemStore.set(
            txId: "tx_001",
            .init(
                productId: "com.qicompass.compatibility.single",
                contentHash: "hash_xyz",
                module: EntitlementModule.compatibility
            )
        )
        let kept = PendingRedeemStore.get(txId: "tx_001")
        XCTAssertEqual(kept?.contentHash, "hash_abc", "冲突不覆盖，保留首条")
        XCTAssertEqual(kept?.module, EntitlementModule.baziDeep)

        // 同上下文重写 = 幂等照常落(不误伤正常路径)
        PendingRedeemStore.set(
            txId: "tx_001",
            .init(
                productId: "com.qicompass.deep_analysis.single",
                contentHash: "hash_abc",
                module: EntitlementModule.baziDeep
            )
        )
        XCTAssertEqual(PendingRedeemStore.get(txId: "tx_001")?.contentHash, "hash_abc")

        // remove → 消失;重复 remove 幂等
        PendingRedeemStore.remove(txId: "tx_001")
        XCTAssertNil(PendingRedeemStore.get(txId: "tx_001"))
        PendingRedeemStore.remove(txId: "tx_001")  // 不 crash 不写坏存储
        XCTAssertNil(PendingRedeemStore.get(txId: "tx_001"))

        // 多笔互不干扰
        PendingRedeemStore.set(
            txId: "tx_a",
            .init(productId: "p1", contentHash: "h1", module: "m1")
        )
        PendingRedeemStore.set(
            txId: "tx_b",
            .init(productId: "p2", contentHash: "h2", module: "m2")
        )
        PendingRedeemStore.remove(txId: "tx_a")
        XCTAssertEqual(PendingRedeemStore.get(txId: "tx_b")?.contentHash, "h2")
    }
}
