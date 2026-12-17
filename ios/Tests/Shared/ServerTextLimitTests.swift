// TASK-31.6(2026-12-09):输入截断同时满足后端的码位上限。
// 后端 Pydantic max_length 按码位计(Python len()),iOS String.count / prefix 按字符
// (字素簇)计;👨‍👩‍👧‍👦 是 1 个字符、7 个码位,只按字符截会被后端 422。
// 这里锁:① 多码位 emoji 的截断结果;② 上限内原样返回;③ 只在字符边界截;
// ④ 任意输入截断后不超两个上限且是原串的前缀;⑤ 调用点(合盘称呼、今日解读正文)
// 走同一口径。问题 / 历史每轮的调用点见 DailyAskServiceTests。
import XCTest
@testable import QiCompass

final class ServerTextLimitTests: XCTestCase {
    /// 👨‍👩‍👧‍👦:1 个字符、7 个码位
    private var familyEmoji: String { "👨‍👩‍👧‍👦" }
    /// e + U+0301(组合用重音符):分解形式的 é,1 个字符、2 个码位
    private var decomposedE: String { "e\u{301}" }

    func test_家族emoji六个_按20字40码位_截到五个且完整() {
        XCTAssertEqual(familyEmoji.count, 1)
        XCTAssertEqual(familyEmoji.unicodeScalars.count, 7)
        let six = String(repeating: familyEmoji, count: 6)  // 6 个字符、42 个码位

        let clamped = six.clampedForServer(maxCharacters: 20, maxScalars: 40)

        XCTAssertEqual(clamped, String(repeating: familyEmoji, count: 5))
        XCTAssertEqual(clamped.count, 5)
        XCTAssertEqual(clamped.unicodeScalars.count, 35)
    }

    func test_汉字二十个_与国旗二十个_原样不变() {
        let han = String(repeating: "名", count: 20)
        XCTAssertEqual(han.clampedForServer(maxCharacters: 20, maxScalars: 40), han)

        let flags = String(repeating: "🇨🇳", count: 20)  // 每面旗 1 个字符、2 个码位
        XCTAssertEqual(flags.count, 20)
        XCTAssertEqual(flags.unicodeScalars.count, 40)
        XCTAssertEqual(flags.clampedForServer(maxCharacters: 20, maxScalars: 40), flags)
    }

    func test_分解形式的é_只在字符边界截断() {
        XCTAssertEqual(decomposedE.count, 1)
        let text = String(repeating: decomposedE, count: 21)

        // 字符上限先生效:截到 20 个完整的 é
        XCTAssertEqual(text.clampedForServer(maxCharacters: 20, maxScalars: 1000),
                       String(repeating: decomposedE, count: 20))
        // 码位上限生效:21 个 é = 42 个码位,上限 20 → 整个字符地去到 10 个,
        // 不留下孤立的 e,也不留下开头的变音符号
        XCTAssertEqual(text.clampedForServer(maxCharacters: 21, maxScalars: 20),
                       String(repeating: decomposedE, count: 10))
    }

    func test_单个字符就超码位上限_整个去掉_不拆成半个字符() {
        let one = "a" + String(repeating: "\u{301}", count: 20)  // 1 个字符、21 个码位
        XCTAssertEqual(one.count, 1)
        XCTAssertEqual(one.unicodeScalars.count, 21)

        XCTAssertEqual(one.clampedForServer(maxCharacters: 20, maxScalars: 21), one)
        // 码位上限 20:这唯一的字符放不下,只能整个去掉——不输出「a + 19 个变音符号」
        XCTAssertEqual(one.clampedForServer(maxCharacters: 20, maxScalars: 20), "")
    }

    func test_上限内原样返回_含空串() {
        XCTAssertEqual("".clampedForServer(maxCharacters: 0, maxScalars: 0), "")
        XCTAssertEqual("小丽".clampedForServer(maxCharacters: 20, maxScalars: 40), "小丽")
        XCTAssertEqual("abc".clampedForServer(maxCharacters: 3, maxScalars: 3), "abc")
        XCTAssertEqual("abcd".clampedForServer(maxCharacters: 3, maxScalars: 3), "abc")
    }

    func test_先按字符截_再按码位截() {
        // 20 个汉字 + 1 个家族 emoji:字符上限截掉 emoji,码位数本就不超
        let text = String(repeating: "名", count: 20) + familyEmoji + "尾"
        XCTAssertEqual(text.clampedForServer(maxCharacters: 20, maxScalars: 40),
                       String(repeating: "名", count: 20))
    }

    /// 独立写法的参照实现:逐字符累加,两个上限都不超才留——「同时满足两个上限的最长前缀」。
    private func referenceClamp(_ text: String, maxCharacters: Int, maxScalars: Int) -> String {
        var kept = ""
        for character in text {
            let candidate = kept + String(character)
            if candidate.count > maxCharacters || candidate.unicodeScalars.count > maxScalars {
                break
            }
            kept = candidate
        }
        return kept
    }

    func test_任意输入_截断结果是同时满足两个上限的最长前缀() {
        let alphabet = ["a", "名", "é", decomposedE, familyEmoji, "🇨🇳", "👍🏽", "🏳️‍🌈", "🙂", " "]
        let limits: [(characters: Int, scalars: Int)] = [
            (20, 40), (200, 200), (2000, 2000), (4096, 4096), (500, 500), (1, 1), (3, 2), (5, 0),
        ]
        // 确定性伪随机(线性同余):每次跑同一批输入,失败可复现
        var state: UInt64 = 31
        func next(_ n: Int) -> Int {
            state = state &* 6364136223846793005 &+ 1442695040888963407
            return Int((state >> 33) % UInt64(n))
        }
        for _ in 0..<400 {
            let text = (0..<next(30)).map { _ in alphabet[next(alphabet.count)] }.joined()
            for limit in limits {
                let clamped = text.clampedForServer(maxCharacters: limit.characters,
                                                     maxScalars: limit.scalars)
                let expected = referenceClamp(text, maxCharacters: limit.characters,
                                              maxScalars: limit.scalars)
                XCTAssertEqual(clamped, expected, "输入:\(text.debugDescription) 上限:\(limit)")
                // 不变量单独再锁一遍(参照实现写错时不至于一起错)
                XCTAssertLessThanOrEqual(clamped.count, limit.characters)
                XCTAssertLessThanOrEqual(clamped.unicodeScalars.count, limit.scalars)
                XCTAssertTrue(text.hasPrefix(clamped), "结果不是原串的前缀")
            }
        }
    }

    /// 调用点级回归锚:今日解读正文的截断条件须同时看字符数与码位数——
    /// 字符数不超 4096、码位数超(4096 面 🇨🇳 = 8192 码位)时也必须截,
    /// 提前返回条件若被回退成「只看字符数」这条会红
    func test_调用点_今日解读正文_字符数不超但码位数超_同样截断() {
        let flags = String(repeating: "🇨🇳", count: 4096)
        XCTAssertEqual(flags.count, 4096)
        XCTAssertEqual(flags.unicodeScalars.count, 8192)

        let clamped = DailyAskContext.interpretationText(
            for: .offlineLegacy(text: flags, languageNote: nil), relation: "比肩")

        XCTAssertEqual(clamped, String(repeating: "🇨🇳", count: 2048))
        XCTAssertEqual(clamped.count, 2048)
        XCTAssertEqual(clamped.unicodeScalars.count, 4096)
    }

    func test_调用点_合盘称呼_同时满足20字与40码位() {
        XCTAssertEqual(CompatibilityViewModel.partnerAliasMaxLength, 20)
        XCTAssertEqual(CompatibilityViewModel.partnerAliasMaxScalars, 40)
        let six = String(repeating: familyEmoji, count: 6)
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias(six),
                       String(repeating: familyEmoji, count: 5))
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias("小丽"), "小丽")
        XCTAssertEqual(CompatibilityViewModel.clampedPartnerAlias(""), "")
    }
}
