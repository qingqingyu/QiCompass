import SwiftUI

/// 合盘结果态主布局:双盘对比 + 4 张评估卡 + 流年同步表 + AI 解读段。
///
/// 不直接接 state machine,由 CompatibilityView 切换后传入。
/// 顶部「返回修改」toolbar 切回配置态(D1)。
struct CompatibilityMainView: View {
    @Bindable var vm: CompatibilityViewModel
    let response: CompatibilityResponse
    let interpretState: InterpretState
    let chartASnapshot: ChartSnapshot
    let chartBSnapshot: ChartSnapshot
    /// 两人称呼(2026-09-27 A/B 代号修复):A 恒命主本人「你/you」,B 为对方
    /// alias/兜底名(与 prompt context 同源,UI 与正文称呼一致)。
    let nameA: String
    let nameB: String
    let onBackToConfig: () -> Void
    /// 失败态重试 + 付费成功回调共用(VM generateInterpretation)。
    let onGenerateInterpret: () -> Void
    let onShowPaywall: () -> Void

    /// 合盘分享卡预览 sheet(TASK-36.1)。
    @State private var showShareCard = false

    var body: some View {
        let dualPillars = makeDualPillars()
        // 评估卡的确定性点名(生肖「鼠 · 蛇」等):结果页评估卡与分享卡同一份派生
        let relationDetail = dualPillars.map { CompatibilityRelationDetailBuilder.make(pillars: $0) }
        let shareCardInput = shareCardInput(dualPillars: dualPillars, detail: relationDetail)
        return ScrollView {
            VStack(spacing: BaziTheme.Spacing.lg) {
                // 双盘对比(D6;S4 中轴带日主方向短语,后端关系标签作守卫回退)
                if let dualPillars {
                    DualPillarsTable(
                        pillars: dualPillars, labelA: nameA, labelB: nameB,
                        dayMasterRelation: response.qualitativeAssessment.dayMasterRelation)
                } else {
                    Text("双盘数据读取失败")
                        .font(BaziFont.fixed(.caption))
                        .foregroundStyle(BaziTheme.shenshaInauspicious)
                }

                // 4 张评估卡(D7;点名干支详情从同一双盘源确定性派生,BP #2;
                // 双盘源缺失时仍给枚举值 + 解释,不空屏)
                AssessmentCardGrid(
                    assessment: response.qualitativeAssessment,
                    detail: relationDetail
                )

                // 五行分布(BP #4:让「互补」有盘面事实可查;需双盘源,缺失时整段不渲染)
                if let dualPillars {
                    ElementBalanceSection(pillars: dualPillars, nameB: nameB)
                }

                // 流年同步表(D8;A 列头固定「你的流年」,只注入 B 称呼)
                SyncedFortuneTable(
                    synced: response.syncedFortune, nameB: nameB)

                // AI 解读段(D9;2026-10-01 #13:免费章自动生成,手动 CTA 拔除)
                CompatibilityInterpretationSection(
                    state: interpretState,
                    freeChapters: vm.freeChapters,
                    remainingReads: vm.remainingReads,
                    nextReset: vm.nextDailyReset,
                    onRetry: onGenerateInterpret,
                    onRetryFreeChapters: { vm.loadFreeChaptersIfNeeded() },
                    onShowPaywall: onShowPaywall
                )

                // L3/F1(修订 D10.5):打开即自动翻译——翻译中不显示提示条,
                // 只在失败时出现(重试入口)。出生信息缺料(D4 B1):
                // 改渲染「重新排盘」指引,不渲染重试(重试必再缺料)。
                if let offer = vm.translationOffer, vm.translationFailed {
                    TranslateHintBar(
                        mode: vm.translationBirthInfoUnavailable
                            ? .birthInfoUnavailable(sourceLanguage: offer.sourceLanguage)
                            : .failure(
                                sourceLanguage: offer.sourceLanguage,
                                failureText: String(localized: "翻译失败")
                            ),
                        onRetry: { vm.acceptTranslation() }
                    )
                    .padding(.top, 4)
                }

                // 分享合盘卡(TASK-36.1,情人节 D4):次级 hairline chip 入口,只在两边日柱
                // 都读得到时出现(读不到不放占位,见 shareCardInput(dualPillars:detail:))。
                // 主行动仍是付费解锁——不用 PrimaryCTAButton、不用朱红。
                if shareCardInput != nil {
                    Button {
                        // 先记埋点(TASK-36.3;ShareLink 拿不到是否真的发出,别当发送量)
                        Analytics.shareCardTapped(module: .compat)
                        showShareCard = true
                    } label: {
                        HairlineCapsuleChip(text: L10n.PairCard.cta)
                    }
                    .buttonStyle(.plain)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 4)
                }
            }
            .padding(.horizontal)
            .padding(.bottom, 32)
        }
        .sheet(isPresented: $showShareCard) {
            if let shareCardInput {
                PairShareSheet(input: shareCardInput)
            }
        }
    }

    /// 分享卡输入(TASK-36.1):两边日柱都读得到(双盘表非 nil 且日柱 `gan` /
    /// `ganElement` 四个值齐全)才给;读不到 → nil(入口不出现),记一条日志。
    /// 称呼只用用户自己填的(VM `currentDetailPartnerAlias`),兜底名含出生日期不进卡。
    private func shareCardInput(
        dualPillars: [DualPillarSource]?, detail: CompatibilityRelationDetail?
    ) -> PairShareCardContent.Input? {
        guard let day = dualPillars?.first(where: { $0.position == L10n.Compatibility.dualDayPillar })
        else {
            // 双盘表本身解码失败已由 makeDualPillars 记 error;这里只兜「有表但没有日柱行」
            if dualPillars != nil {
                AppLogger.app.warning(
                    "op=compatibility.shareCardInput day_pillar_row_missing -> share entry hidden")
            }
            return nil
        }
        guard let ganA = day.ganA, !ganA.isEmpty,
              let elementA = day.ganElementA, !elementA.isEmpty,
              let ganB = day.ganB, !ganB.isEmpty,
              let elementB = day.ganElementB, !elementB.isEmpty
        else {
            AppLogger.app.warning(
                "op=compatibility.shareCardInput day_pillar_fields_missing -> share entry hidden ganA=\(day.ganA ?? "nil", privacy: .public) ganB=\(day.ganB ?? "nil", privacy: .public)")
            return nil
        }
        return PairShareCardContent.Input(
            ganA: ganA, elementA: elementA, ganB: ganB, elementB: elementB,
            dayMasterRelation: response.qualitativeAssessment.dayMasterRelation,
            fiveElements: response.qualitativeAssessment.fiveElements,
            pillars: dualPillars,
            partnerAlias: vm.currentDetailPartnerAlias,
            zodiacMatch: response.qualitativeAssessment.zodiacMatch,
            branchHarmony: response.qualitativeAssessment.branchHarmony,
            zodiacDetail: detail?.zodiac,
            language: AppLanguage.current
        )
    }

    /// 从两个 ChartSnapshot 解码 BaziResponse,构造双盘对比源。
    /// 解码失败显式返回 nil(由 UI 提示),不静默用占位。
    /// 走 VM 暴露的窄方法,避免 View 直访 SwiftData payload/store。
    private func makeDualPillars() -> [DualPillarSource]? {
        do {
            return try vm.makeDualPillars(
                chartASnapshot: chartASnapshot,
                chartBSnapshot: chartBSnapshot
            )
        } catch {
            AppLogger.persistence.error(
                "op=compatibility.makeDualPillars failed error=\(String(describing: error), privacy: .public)"
            )
            return nil
        }
    }
}
