import SwiftUI

// MARK: - 缺的是谁的时辰(TASK-36.2,2026-12-14 情人节 V2)

/// 一对里缺时辰的是谁——纯函数,决定「发消息问 TA」出不出现。
///
/// 自己优先,与 `CompatibilityViewModel.addHourTargetHash(forBlockedPair:)` 的路由一致:
/// - 自己缺时辰(包括两边都缺):整个名单锁定,补时辰指向自己的盘,**不出现**「问 TA」;
/// - 对方(存档命盘)缺、自己有:出现「发消息问 TA」(补时辰 sheet + 结果列表拦截卡);
/// - 临时对方:表单必须填时刻,不存在缺时辰,不涉及(36.2b 等用户确认)。
///
/// 「两边都有」叫 `bothKnown` 而不是 `none`(TASK-38.11):消费方 `AddHourSheet.hourGap`
/// 是 `PairHourGap?`,在它上面写 `hourGap == .none` 比较的是可选值的 nil,不是这个 case。
/// 改名后枚举里不再有叫 `none` 的成员,没人会用 `== .none` 表达「两边都有」;
/// 注意这**不**等于编译器拦住了 `Optional == .none`(那仍是合法写法,语义就是 nil)。
enum PairHourGap: Equatable {
    /// 两边都有时辰。
    case bothKnown
    /// 自己缺(含两边都缺——补上自己的才解锁全部对)。
    case selfMissing
    /// 对方缺、自己有。
    case partnerMissing

    static func resolve(selfHourUnknown: Bool, partnerHourUnknown: Bool) -> PairHourGap {
        if selfHourUnknown { return .selfMissing }
        if partnerHourUnknown { return .partnerMissing }
        return .bothKnown
    }
}

// MARK: - 发消息问 TA(TASK-36.2)

/// 「发消息问 TA」:发一段不带链接的文字(收消息的人不需要装 App,上架前也没有
/// App Store 链接)。补时辰 sheet(目标是对方的盘)与结果列表拦截卡(缺的是对方)共用;
/// 样式与补时辰 CTA 相同(hairline capsule)。不记埋点(D6 只批了两个事件)。
struct PartnerHourAskLink: View {
    /// 要发的消息(三语,xcstrings);默认取词条,参数只为可测。
    var message: String = L10n.PairCard.askMessage

    var body: some View {
        ShareLink(item: message) {
            HairlineCapsuleChip(text: L10n.PairCard.askCta)
        }
        .buttonStyle(.plain)
    }
}
