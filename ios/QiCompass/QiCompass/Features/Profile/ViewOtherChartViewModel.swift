import Foundation
import SwiftUI

/// 「看别人的盘」sheet 的 VM(TASK-49.3)。
///
/// 表单复用排盘表单(`DeepAnalysisViewModel` 的字段 / `validateForm` / `buildRequest`),
/// 第一项「怎么称呼」必填(`validateForm()` 不检查称呼,而 `form.alias` 默认「我自己」,
/// 打开时清空)。提交流程:
/// 1. 正在提交 → 直接返回
/// 2. 称呼去空格后为空 → 报错;再接表单本身的校验错
/// 3. 排盘 + 存档:`orchestrator.runAddHourRecalculation`——**只排盘、存档,不建 link、
///    不扣每日次数**。绝对不要用 `form.calculate()` 或 `runCalculation`:它们会给这张盘写
///    `UserSnapshotLink`,妈妈就成了合盘 / 同步 / 深度页眼里的「我」
/// 4. 新 hash 是自己的盘 → 回到自己;否则写本机记录(同一个人再填一次 = 只改称呼)
/// 5. 成功 → 宿主关弹层、跳深度页
/// 失败:弹层留着、可重试,正在看的盘不变
@Observable
@MainActor
final class ViewOtherChartViewModel: Identifiable {

    enum Phase: Equatable {
        case idle
        case submitting
        case failed(String)
    }

    let id = UUID()
    /// 表单(复用排盘表单的字段与校验)。
    let form: DeepAnalysisViewModel
    private(set) var phase: Phase = .idle
    /// 已切换正在看的盘(宿主关弹层、跳深度页)。
    var onSwitched: (() -> Void)?

    private let orchestrator: DeepAnalysisOrchestrator
    private let linkStore: UserSnapshotLinkStore

    init(
        form: DeepAnalysisViewModel,
        orchestrator: DeepAnalysisOrchestrator,
        linkStore: UserSnapshotLinkStore
    ) {
        self.form = form
        self.orchestrator = orchestrator
        self.linkStore = linkStore
        form.alias = ""
    }

    /// 从另一份表单预填(TASK-49.4「不是填错,我想看别人的盘」):性别、日期、时刻、
    /// 是否选过时刻、是否知道时辰、半夜答案、出生地、子时规则;**不拷称呼**(留空让用户填)。
    static func prefill(
        from source: DeepAnalysisViewModel, into form: DeepAnalysisViewModel
    ) {
        form.gender = source.gender
        form.birthDate = source.birthDate
        form.birthTime = source.birthTime
        form.birthTimePicked = source.birthTimePicked
        form.hourKnown = source.hourKnown
        form.lateNightChoice = source.lateNightChoice
        form.selectedPlace = source.selectedPlace
        form.ziHourRule = source.ziHourRule
    }

    /// 称呼规范化:去首尾空格 + 合盘对方同款 20 字 / 码位上限(边输边截用同一个截断函数)。
    static func normalizedAlias(_ raw: String) -> String {
        CompatibilityViewModel.clampedPartnerAlias(
            raw.trimmingCharacters(in: .whitespacesAndNewlines))
    }

    /// 边输边截(表单 `onChange` 用):只截上限,不去空格——输入过程中首尾的空格还是
    /// 用户正在打的一部分,提交时再规范化。
    static func clampedWhileTyping(_ raw: String) -> String {
        CompatibilityViewModel.clampedPartnerAlias(raw)
    }

    func submit() async {
        guard phase != .submitting else {
            AppLogger.app.info("op=viewOther.submit skip reason=already_submitting")
            return
        }
        form.alias = Self.normalizedAlias(form.alias)
        var errors: [String] = []
        if form.alias.isEmpty {
            errors.append(L10n.ViewOther.nameEmpty)
        }
        errors.append(contentsOf: form.validateForm())
        guard errors.isEmpty else {
            form.state = .formInvalid(errors)
            return
        }
        form.state = .empty
        phase = .submitting
        do {
            let request = try form.buildRequest()
            let response = try await orchestrator.runAddHourRecalculation(request: request)
            let ownHash = try linkStore.latestLink()?.snapshotHash
            if ownHash == response.contentHash {
                // 填的就是自己的盘:回到自己(记录清掉 + 发 viewedChartChanged / returnedToOwnChart)
                AppLogger.app.info(
                    "op=viewOther.submit is_own_chart hash=\(response.contentHash.prefix(8), privacy: .public) — 回到自己的盘"
                )
                ViewedChartPersistence.returnToOwn()
            } else {
                try ViewedChartPersistence.save(
                    .init(contentHash: response.contentHash, alias: form.alias))
            }
            phase = .idle
            onSwitched?()
        } catch {
            AppLogger.app.error(
                "op=viewOther.submit failed error=\(String(describing: error), privacy: .public)"
            )
            phase = .failed(L10n.EditBirth.errorSubmit)
        }
    }
}
