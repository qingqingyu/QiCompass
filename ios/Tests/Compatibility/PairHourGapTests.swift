import XCTest
@testable import QiCompass

/// TASK-36.2「发消息问 TA 时辰」:`PairHourGap.resolve` 四种组合 + 消息文案三语收口。
final class PairHourGapTests: XCTestCase {

    // MARK: - 四种组合

    func test两边都有时辰_bothKnown() {
        // TASK-38.11:原 `case none` 改名——`PairHourGap?` 上写 `== .none` 比的是 nil,
        // 不是「两边都有」;改名后没有叫 none 的 case,不会再被当成它
        XCTAssertEqual(
            PairHourGap.resolve(selfHourUnknown: false, partnerHourUnknown: false), .bothKnown)
    }

    func test自己缺_selfMissing() {
        XCTAssertEqual(
            PairHourGap.resolve(selfHourUnknown: true, partnerHourUnknown: false), .selfMissing)
    }

    func test对方缺_partnerMissing() {
        XCTAssertEqual(
            PairHourGap.resolve(selfHourUnknown: false, partnerHourUnknown: true), .partnerMissing)
    }

    func test两边都缺_自己优先_selfMissing() {
        // 与 addHourTargetHash(forBlockedPair:) 的路由一致:补时辰指向自己的盘,不出「问 TA」
        XCTAssertEqual(
            PairHourGap.resolve(selfHourUnknown: true, partnerHourUnknown: true), .selfMissing)
    }

    // MARK: - 文案

    func test发消息文案三语且不带链接() throws {
        // 读编译产物(app bundle 各 lproj):验证的是真正随包发布的目录
        let expected: [String: [String: String]] = [
            "en": [
                "hepan.paircard.askCta": "Ask them",
                "hepan.paircard.askPrompt": "Don't know their birth time? Ask them",
                "hepan.paircard.askMessage":
                    "I'm using KnowFate to read our pair and still need your birth time. "
                    + "Do you know what time you were born? If not, your family might.",
            ],
            "zh-Hans": [
                "hepan.paircard.askCta": "发消息问 TA",
                "hepan.paircard.askPrompt": "不知道 TA 的时辰？发消息问 TA",
                "hepan.paircard.askMessage":
                    "我在用观命看我们俩的合盘，还差你的出生时辰。你知道自己几点出生吗？不确定可以问问家里人。",
            ],
            "zh-Hant": [
                "hepan.paircard.askCta": "發訊息問 TA",
                "hepan.paircard.askPrompt": "不知道 TA 的時辰？發訊息問 TA",
                "hepan.paircard.askMessage":
                    "我在用觀命看我們兩個的合盤，還差你的出生時辰。你知道自己幾點出生嗎？不確定可以問問家裡人。",
            ],
        ]
        for (localization, values) in expected {
            let path = try XCTUnwrap(
                Bundle.main.path(
                    forResource: "Localizable", ofType: "strings",
                    inDirectory: nil, forLocalization: localization),
                "\(localization).lproj/Localizable.strings 不在 app bundle")
            let table = try XCTUnwrap(
                NSDictionary(contentsOfFile: path) as? [String: String],
                "\(localization) Localizable.strings 解析失败:\(path)")
            for (key, value) in values {
                let actual = try XCTUnwrap(table[key], "\(localization) 缺词条 \(key)")
                XCTAssertEqual(actual, value, "\(localization) 词条 \(key)")
                // 不带链接:收消息的人不需要装 App,上架前也没有链接
                for marker in ["http", "www.", ".com", ".app"] {
                    XCTAssertFalse(actual.contains(marker), "\(localization) \(key) 不得带链接")
                }
                // 不预设关系和性别(用 TA / them),不用男友 / 女友
                for word in ["男友", "女友", "男朋友", "女朋友", "boyfriend", "girlfriend"] {
                    XCTAssertFalse(actual.contains(word), "\(localization) \(key) 不得预设关系")
                }
            }
        }
    }
}
