import Foundation

/// 捌章目录行渲染模型(盘面小景 S4,仿 PillarSlotModel 范式):
/// 从 (module, moduleState, hasEntitlement, chainRunning) 纯派生行视觉与
/// 点击动作,视图层零分支判断——测试 target 无 ViewInspector,行状态经此
/// 模型断言。
enum ChapterRowModel: Equatable {
    /// 已读:实线圆徽 + 右缘墨点,点击进阅读页
    case read
    /// 免费未读:实线圆徽,点击开卷(起链 + 进章)
    case unreadFree
    /// 付费未解锁:虚线圆徽 + 章名弱化 + 付费标,点击付费墙
    /// (时辰未知时墙内自动转补时辰拦截态,S07)
    case lockedPaid
    /// 生成中:实线圆徽 + 右缘「生成中…」
    case generating
    /// 排队中(2026-10-15):链在跑但未轮到本章——右缘「排队中」静态小字,
    /// 无 ›;点击不进章,只给页内轻提示(等待页「约半分钟」文案对排队章
    /// 是虚假承诺,拦截进章)
    case queued
    /// 失败:进阅读页原地重试
    case retryable
    /// M4/M5 待输入:进阅读页页内两问表单
    case needsInput

    static func resolve(
        module: ModuleID,
        state: ModuleState?,
        hasEntitlement: Bool,
        chainRunning: Bool = false
    ) -> ChapterRowModel {
        if let state {
            switch state {
            case .ok:
                return .read
            case .fetching:
                return .generating
            case .failed, .birthInfoUnavailable, .rejected, .dailyLimitReached:
                // 出生信息缺料/请求被拒/服务端达限同走 retryable(可进章):章内渲染的是
                // 「重新排盘」出口/达限倒计时而非重试按钮,
                // 这里只管圆徽/行视觉
                return .retryable
            case .needsInput:
                return .needsInput
            case .locked:
                return .lockedPaid
            case .pending:
                // 2026-10-15(推翻 09-19「视觉同未读」口径,用户反馈排队章
                // 无标识且点进是虚假承诺的等待页):链在跑 + 本章确定会自动
                // 生成 → 排队中。付费未购章除外——链走到它只会落 .locked,
                // 「会自动生成」对它是谎言,走下方回退维持付费锁视觉;
                // 链未跑(断链/达限残留)也维持未读回退——该场景的恢复
                // 主路径是 CTA 续读/回前台自动续跑,不在目录行触发(防烧配额)
                if chainRunning, !(module.isPaid && !hasEntitlement) {
                    return .queued
                }
                break
            }
        }
        if module.isPaid && !hasEntitlement {
            return .lockedPaid
        }
        return .unreadFree
    }

    /// 圆徽锁定视觉(虚线):付费未解锁章。
    var isBadgeLocked: Bool {
        self == .lockedPaid
    }

    /// 章名弱化(灰墨):付费未解锁。
    var isDim: Bool {
        self == .lockedPaid
    }
}

// OSLog 插值需要 CustomStringConvertible(带关联值的 enum 自动合成
// description 不满足 os_log 约束,显式提供稳定短名便于日志检索)
extension ChapterRowModel: CustomStringConvertible {
    var description: String {
        switch self {
        case .read: return "read"
        case .unreadFree: return "unreadFree"
        case .lockedPaid: return "lockedPaid"
        case .generating: return "generating"
        case .queued: return "queued"
        case .retryable: return "retryable"
        case .needsInput: return "needsInput"
        }
    }
}

// MARK: - 章节页 pending 态分诊(B1,2026-11-06)

/// 阅读页 `.pending` 态的正文分诊(纯派生可测,与 ChapterRowModel 同范式):
/// 链在跑 → 排队章,维持三墨点「布算中」等待观感;链已停 → 断链残留死页,
/// 改渲染引导态(状态说明 + 「继续生成」CTA,复用 resumeV1ChainIfNeeded)。
/// 其余 ModuleState 不经本模型(各走既有 body)。
enum PendingChapterBody: Equatable {
    /// 链在跑:本章排队中,等待观感(三墨点 + 等待卡)。
    case calculating
    /// 链已停:断链残留,引导续跑。
    case stalledGuide

    static func resolve(state: ModuleState?, chainRunning: Bool) -> PendingChapterBody {
        switch state {
        case .pending:
            return chainRunning ? .calculating : .stalledGuide
        default:
            // 调用方只在 .pending 分支进入本模型;其余态防御性按等待观感
            //(状态机错乱时宁可多等一拍,不误报「可续跑」)
            return .calculating
        }
    }
}

/// 主页沉底 CTA 模型(盘面小景 S4):从模块状态 / 次数 / entitlement 纯派生,
/// 覆盖定稿 ①②③⑪ 四态 + 重读态。视图层只管渲染,不重复判定。
enum HomeCTAModel: Equatable {
    /// 开卷(一章未读):起链 + 进首章
    case openFirst(ModuleID)
    /// 续读(有已读,进首个未读章)
    case resume(ModuleID)
    /// 解印全本(免费尽 + 有付费未解锁)
    case unlockAll
    /// 重读(捌章全 ok;ghost)
    case reread
    /// 次数用尽(免费未读完 + remaining ≤ 0;ghost,已读章仍可重读)
    case limitReached

    static func resolve(
        moduleStates: [ModuleID: ModuleState],
        remainingReads: Int,
        hasEntitlement: Bool
    ) -> HomeCTAModel {
        let readCount = ModuleID.allCases.filter { moduleStates[$0]?.isOk == true }.count
        let hasLocked = ModuleID.allCases.contains { module in
            module.isPaid && moduleStates[module]?.isOk != true
        }

        // 捌章全 ok → 重读
        if readCount == ModuleID.allCases.count {
            return .reread
        }

        // 首个未读章(付费未解锁跳过——那是 unlockAll 的事;终态被拒章也跳过——
        // 它没有可续读的内容,CTA 指过去只会落到一页说明并卡住后续章的入口)
        let next = ModuleID.allCases.first { module in
            if case .rejected? = moduleStates[module] { return false }
            return moduleStates[module]?.isOk != true && !(module.isPaid && !hasEntitlement)
        }

        if let next {
            // 次数耗尽只拦「要扣本地次数」的章(2026-10-09 拍板①:付费章
            // m2-m7 不扣本地池——本地池语义 = 免费体验配额,付费护栏在
            // 服务端 paid 桶;next 的查找已排除未购付费章,故 next 为付费
            // = 已购,池空仍可开卷)。版本迁移豁免的免费章理论上也免扣,
            // 但该集合是 VM 瞬态、CTA 纯模型不感知,不在本层展开。
            if remainingReads <= 0, !next.isPaid {
                return .limitReached
            }
            return readCount == 0 ? .openFirst(next) : .resume(next)
        }

        // 免费(已购全部)读尽仍有未 ok → 解印?无:无 next 且非全 ok 只剩
        // 付费未解锁(未购)或异常态;有锁 → 解印,否则(理论不可达)重读
        return hasLocked ? .unlockAll : .reread
    }
}

// MARK: - 链进度(2026-09-08 断点续跑:主页横幅纯派生)

/// v1 链进度与预计耗时(主页 chainBanner 消费,纯函数可测,与 ChapterRowModel
/// 同范式:视图层零分支)。
///
/// 口径:只统计「可跑」章——排除付费未解锁(locked 语义)与 M4/M5 未填输入
/// (needsInput 语义,它们等用户动作,不占生成时间);done 只数 runnable 中的
/// .ok(缓存回填的 ok 也算)。ETA 按每章 ~45s(实测 30-50s,90s 超时上限)
/// 向上取整分钟——宁多报不虚报。
enum ChainProgress {
    /// 单章预估耗时(LLM 实测 30-50s,取中位偏保守)。
    static let secondsPerChapter: TimeInterval = 45

    /// 剩余章数 → 预计分钟(向上取整;0 → 0)。
    static func estimatedMinutes(remaining: Int) -> Int {
        guard remaining > 0 else { return 0 }
        return Int(ceil(Double(remaining) * secondsPerChapter / 60))
    }

    /// 从模块状态派生进度四元组。
    static func resolve(
        moduleStates: [ModuleID: ModuleState],
        hasEntitlement: Bool,
        hasM4Input: Bool,
        hasM5Input: Bool
    ) -> (done: Int, total: Int, remaining: Int, estimatedMinutes: Int) {
        var done = 0
        var total = 0
        for module in ModuleID.allCases {
            let paidBlocked = module.isPaid && !hasEntitlement
            let inputBlocked = module.needsUserInput
                && (module == .m4 ? !hasM4Input : !hasM5Input)
            guard !paidBlocked, !inputBlocked else { continue }
            total += 1
            if moduleStates[module]?.isOk == true {
                done += 1
            }
        }
        let remaining = total - done
        return (done, total, remaining, estimatedMinutes(remaining: remaining))
    }
}
