import SwiftUI
import UIKit
import XCTest
@testable import QiCompass

/// 生肖反馈屏回归守护(2026-09-23 review 修复)。
///
/// 覆盖三块:
/// 1. **资产编译守护**:12 生肖 imageset 必须进 Assets.car——原 webp 被 actool
///    **静默丢弃**(构建绿、Assets.car 无条目、运行时 Image=nil),「顶部 1/4 屏
///    空白 + chip 图标占位文字偏右」两个视觉 bug 的共同根因。已转透明底 PNG,
///    本组测试防同类回归再次静默发生。
/// 2. **文案纯函数**:`revealTitle` / `revealPastYear` / `revealYearLine`(标题、过去那一年、
///    八字年)+ `revealDayMasterDisplay`(日主展示串,日柱歧义 nil 不猜)。
///    language 显式传参——`AppLanguage.current` 读系统语言且无测试注入通道,
///    设备语言会左右断言结果(2026-09-23 测试假红教训)。
/// 3. **整屏渲染走查**:临时 window 挂载真实 ZodiacRevealView(挂载范式同
///    PaywallLayoutTests),等盖章动效落定后快照,断言生肖图所在区域确实有墨(资产 ×
///    布局联动);快照进 xcresult 供人工走查(一屏放得下 / 图不压年柱 / 两行不折行)。
@MainActor
final class ZodiacRevealTests: XCTestCase {

    private static let phoneWidth: CGFloat = 393
    private static let phoneHeight: CGFloat = 852
    private static let allZodiacs = [
        "Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
        "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig",
    ]

    // MARK: - 1. 资产编译守护

    /// 12 × (light + dark) 全部可从主 bundle 解出,且 dark 是**真变体**。
    /// 两个坑都要绕开:
    /// 1. `UIImage(named:)` 按**宿主当前外观**解析——模拟器 test host 处于
    ///    dark 时它返回的直接是 dark 变体(09-23 实测,与既有「假红」同类
    ///    陷阱),light 参照必须同样走 `imageAsset.image(with:)` 显式 trait 解析。
    /// 2. `UIImageAsset.image(with:)` 对未注册 dark 的 imageset 会回落 base
    ///    (light)图且恒非 nil——notNil 断言对「Contents.json 删掉 dark 条目」
    ///    打不响,需像素级判定:dark 与 light 必须实质不同(本资产对
    ///    light=黑墨 / dark=浅墨,笔画 RGB 大面积不同)。
    /// 同时 dark 四角透明(白方块转换回退在 dark 一侧同样要防,light 一侧由
    /// 下方 Ox 抽查覆盖)。
    func test_allZodiacImages_compileIntoAssetCatalog() throws {
        for name in Self.allZodiacs {
            let anyVariant = try XCTUnwrap(
                UIImage(named: "Zodiac_\(name)"),
                "Zodiac_\(name) 未进 Assets.car——imageset 是否又用了被 actool 静默丢弃的格式(如 webp)?"
            )
            let asset = try XCTUnwrap(
                anyVariant.imageAsset,
                "Zodiac_\(name) 无 imageAsset(应有 light/dark appearance 变体)"
            )
            let light = try XCTUnwrap(
                asset.image(with: UITraitCollection(userInterfaceStyle: .light)),
                "Zodiac_\(name) light 变体缺失"
            )
            let dark = try XCTUnwrap(
                asset.image(with: UITraitCollection(userInterfaceStyle: .dark)),
                "Zodiac_\(name) dark 变体缺失"
            )
            let (lw, lh, lbuf) = try rgbaBuffer(of: light)
            let (dw, dh, dbuf) = try rgbaBuffer(of: dark)
            XCTAssertEqual([lw, lh], [dw, dh], "Zodiac_\(name) light/dark 尺寸不一致")
            // 像素 diff 只看 R/B 通道(premultiplied 下透明区 RGB 归零不误报),
            // 超阈早停防全图扫描拖慢 12 组循环
            var diff = 0
            for i in stride(from: 0, to: min(lbuf.count, dbuf.count), by: 4) {
                if lbuf[i] != dbuf[i] || lbuf[i + 2] != dbuf[i + 2] {
                    diff += 1
                    if diff > 200 { break }
                }
            }
            XCTAssertGreaterThan(
                diff, 200,
                "Zodiac_\(name) dark 与 light 像素相同——dark 变体未注册(UIImageAsset 回落 base 图，notNil 对此无效)"
            )
            let cornerAlpha = { (x: Int, y: Int) in dbuf[(y * dw + x) * 4 + 3] }
            XCTAssertLessThan(cornerAlpha(4, 4), 12, "Zodiac_\(name) dark 左上角不透明——透明底抠图回退")
            XCTAssertLessThan(cornerAlpha(dw - 5, 4), 12, "Zodiac_\(name) dark 右上角不透明——透明底抠图回退")
            XCTAssertLessThan(cornerAlpha(4, dh - 5), 12, "Zodiac_\(name) dark 左下角不透明——透明底抠图回退")
            XCTAssertLessThan(cornerAlpha(dw - 5, dh - 5), 12, "Zodiac_\(name) dark 右下角不透明——透明底抠图回退")
        }
    }

    /// 透明底抽查(牛,light 变体):四角全透明(白底已抠)+ 不透明笔画像素存在。
    /// 原 webp 是不透明白底黑线,转换回退会变成白色方块盖在宣纸上。
    /// 显式 `.light` trait 解析:`UIImage(named:)` 会跟宿主外观走(dark host
    /// 下验的就成 dark 变体,09-23 实测),钉死才有确定性。
    func test_zodiacLightVariant_hasKnockedOutBackground() throws {
        let anyVariant = try XCTUnwrap(UIImage(named: "Zodiac_Ox"))
        let asset = try XCTUnwrap(anyVariant.imageAsset, "Zodiac_Ox 无 imageAsset")
        let image = try XCTUnwrap(
            asset.image(with: UITraitCollection(userInterfaceStyle: .light)),
            "Zodiac_Ox light 变体缺失"
        )
        let (w, h, buf) = try rgbaBuffer(of: image)
        let cornerAlpha = { (x: Int, y: Int) in buf[(y * w + x) * 4 + 3] }
        XCTAssertLessThan(cornerAlpha(4, 4), 12, "左上角不透明——透明底抠图回退")
        XCTAssertLessThan(cornerAlpha(w - 5, 4), 12, "右上角不透明——透明底抠图回退")
        XCTAssertLessThan(cornerAlpha(4, h - 5), 12, "左下角不透明——透明底抠图回退")
        XCTAssertLessThan(cornerAlpha(w - 5, h - 5), 12, "右下角不透明——透明底抠图回退")
        let opaqueCount = buf.indices.filter { $0 % 4 == 3 && buf[$0] > 200 }.count
        XCTAssertGreaterThan(opaqueCount, 1_000, "Zodiac_Ox 笔画像素过少——资产内容异常")
    }

    /// chip 专用小图(`ZodiacChip_*`,2026-12-25):12 个都进了 Assets.car、点尺寸
    /// = 24pt(与 `ZodiacRevealView.chipImageSize` 对齐,不再运行时缩放)、有墨且四角透明。
    /// 资产名拼错或被 actool 丢弃时 SwiftUI `Image` 不报错、只留空白,必须在这里拦。
    func test_allZodiacChipImages_compileIntoAssetCatalog() throws {
        for name in Self.allZodiacs {
            let image = try XCTUnwrap(
                UIImage(named: "ZodiacChip_\(name)"),
                "ZodiacChip_\(name) 未进 Assets.car——重跑 tools/build_zodiac_chip_icons.py"
            )
            XCTAssertEqual(image.size, CGSize(width: 24, height: 24), "ZodiacChip_\(name) 点尺寸不是 24")
            let (w, h, buf) = try rgbaBuffer(of: image)
            let alpha = { (x: Int, y: Int) in buf[(y * w + x) * 4 + 3] }
            for (x, y) in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)] {
                XCTAssertLessThan(alpha(x, y), 12, "ZodiacChip_\(name) 角 (\(x),\(y)) 不透明")
            }
            let inked = buf.indices.filter { $0 % 4 == 3 && buf[$0] > 120 }.count
            XCTAssertGreaterThan(inked, w * h / 20, "ZodiacChip_\(name) 笔画过少——线条又断成碎点了")
        }
    }

    // MARK: - 2. 文案纯函数

    /// 大标题:中文「属牛」(年柱干支另在图左竖排),英文 "Wood Ox"。
    func test_revealTitle_threeLanguages() {
        func title(_ zodiac: String?, _ element: String?, _ language: AppLanguage) -> String? {
            ZodiacHelper.revealTitle(zodiac: zodiac, yearGanElement: element, language: language)
        }
        XCTAssertEqual(title("Ox", "wood", .zh), "属牛")
        XCTAssertEqual(title("Dragon", "metal", .zhHant), "屬龍", "繁体生肖字")
        XCTAssertEqual(title("Ox", "wood", .en), "Wood Ox")
        // 五行 key 缺失(理论不可达)→ 退裸生肖,不编造
        XCTAssertEqual(title("Ox", nil, .en), "Ox")
        // 年柱歧义 / 未知生肖 → nil(降级态不渲染标题)
        for language in AppLanguage.allCases {
            XCTAssertNil(title(nil, "wood", language))
            XCTAssertNil(title("", "wood", language))
        }
    }

    /// 日主展示串:zh「丁火」/ en "Ding Fire";日柱歧义(任一输入 nil)→ nil 不猜。
    func test_revealDayMasterDisplay() {
        XCTAssertEqual(
            ZodiacHelper.revealDayMasterDisplay(gan: "丁", ganElement: "fire", language: .zh),
            "丁火"
        )
        XCTAssertEqual(
            ZodiacHelper.revealDayMasterDisplay(gan: "丁", ganElement: "fire", language: .zhHant),
            "丁火"
        )
        XCTAssertEqual(
            ZodiacHelper.revealDayMasterDisplay(gan: "丁", ganElement: "fire", language: .en),
            "Ding Fire"
        )
        XCTAssertNil(ZodiacHelper.revealDayMasterDisplay(gan: nil, ganElement: "fire", language: .en),
                     "日柱歧义必须 nil(不猜)")
        XCTAssertNil(ZodiacHelper.revealDayMasterDisplay(gan: "丁", ganElement: nil, language: .zh),
                     "五行字段缺失必须 nil(不猜)")
        XCTAssertNil(ZodiacHelper.revealDayMasterDisplay(gan: "??", ganElement: "fire", language: .zh),
                     "未知天干必须 nil(fail-fast 而非展示错字)")
    }

    private static let pastYearKinds: [(kind: String, key: String)] = [
        ("chong_day_pillar", "onboarding.reveal.node.chongDayPillar"),
        ("chong_day_zhi", "onboarding.reveal.node.chongDayZhi"),
        ("chong_month_zhi", "onboarding.reveal.node.chongMonthZhi"),
        ("luck_transition", "onboarding.reveal.node.luckTransition"),
    ]

    /// 过去那一年的模板映射 + 插值(docs/生肖屏节点句设计决策.md):四 kind 各取自己的两句,
    /// 年龄插进依据句;未知 kind(未来后端新枚举 × 老客户端)→ nil 不猜。
    /// 断言用与生产同源的 format 运行时拼接(设备语言无关,2026-09-23 教训范式)。
    func test_revealPastYear_kindMappingAndInterpolation() throws {
        for pair in Self.pastYearKinds {
            let text = try XCTUnwrap(L10n.Onboarding.revealPastYear(kind: pair.kind, age: 16), pair.kind)
            XCTAssertEqual(
                text.lead, String(localized: String.LocalizationValue(pair.key + ".lead")),
                "kind → 模板映射断裂: \(pair.kind)")
            XCTAssertEqual(
                text.basis,
                String(format: String(localized: String.LocalizationValue(pair.key + ".basis")), 16),
                "kind → 模板映射或插值断裂: \(pair.kind)")
        }
        XCTAssertNil(L10n.Onboarding.revealPastYear(kind: "unknown_kind", age: 16), "未知 kind 必须 nil(不猜)")
    }

    /// 三语齐全守护(裸 key 坑,2026-09-24 zh-Hant 教训):八 key × 三语在编译产物 .strings 里
    /// 都必须有非空译文——漏一语 = 对应设备回落裸 key 直接上屏。依据句须带年龄占位;大白话
    /// 那句没有占位(年份另作大字)。
    func test_revealPastYearKeys_allThreeLanguagesPresent() throws {
        for lang in ["zh-Hans", "zh-Hant", "en"] {
            let path = try XCTUnwrap(
                Bundle.main.path(
                    forResource: "Localizable", ofType: "strings",
                    inDirectory: nil, forLocalization: lang
                ),
                "\(lang) 编译产物缺 Localizable.strings"
            )
            let dict = try XCTUnwrap(
                NSDictionary(contentsOfFile: path) as? [String: String],
                "\(lang) Localizable.strings 解析失败"
            )
            for key in Self.pastYearKinds.map(\.key) {
                let lead = try XCTUnwrap(dict[key + ".lead"], "\(lang) 缺 key \(key).lead——裸 key 会上屏")
                XCTAssertFalse(lead.isEmpty || lead.contains("%"), "\(lang) \(key).lead: \(lead)")
                let basis = try XCTUnwrap(dict[key + ".basis"], "\(lang) 缺 key \(key).basis——裸 key 会上屏")
                XCTAssertEqual(
                    basis.components(separatedBy: "%lld").count, 2,
                    "\(lang) \(key).basis 须恰有一个年龄占位: \(basis)")
            }
        }
    }

    // MARK: 标题下的年份行

    /// 八字年 ≠ 公历年的人(1 月 1 日到立春之间出生)必须写八字年:直接写公历年会自相矛盾——
    /// 1986 年 1 月出生是木牛,写成「Wood Ox · 1986」,而 1986 是虎年。
    func test_revealYearLine_usesBaziYear() {
        XCTAssertEqual(
            OnboardingView.revealYearLine(lnyMismatch: nil, bornBeforeLichun: true, birthYear: 1986),
            L10n.Onboarding.revealYearBeforeLichun(baziYear: 1985))
        XCTAssertEqual(
            OnboardingView.revealYearLine(lnyMismatch: nil, bornBeforeLichun: false, birthYear: 1985),
            L10n.Onboarding.revealYear(1985))
    }

    /// 两句的年份槽位不能对调:八字年在前(%1$lld),它结束的那年在后(%2$lld)。
    func test_revealYearBeforeLichun_slots() {
        let template = String(localized: String.LocalizationValue("onboarding.reveal.year.beforeLichun"))
        XCTAssertEqual(
            L10n.Onboarding.revealYearBeforeLichun(baziYear: 1985), String(format: template, 1985, 1986))
        XCTAssertTrue(template.contains("%1$lld") && template.contains("%2$lld"), template)
    }

    /// 同屏只讲一件换年的事:农历新年对照(K4)优先;立春前后不确定 → 不写,不猜。
    func test_revealYearLine_priorityAndUnknown() {
        XCTAssertEqual(
            OnboardingView.revealYearLine(lnyMismatch: "对照句", bornBeforeLichun: true, birthYear: 1986),
            "对照句")
        XCTAssertNil(
            OnboardingView.revealYearLine(lnyMismatch: nil, bornBeforeLichun: nil, birthYear: 1986))
        XCTAssertNil(
            OnboardingView.revealYearLine(lnyMismatch: nil, bornBeforeLichun: false, birthYear: nil))
    }

    // MARK: - 3. 整屏渲染走查

    /// 正常态亮色:盖章动效落定后,生肖图那一块必须有墨——资产没进
    /// Assets.car 或画面区布局塌掉都会让它空白。
    /// 显式 .light:模拟器系统外观不可控(09-23 实测设备处于 dark,
    /// unspecified 会继承成夜宣纸,断言口径跟着错)。
    func test_fullContent_light_rendersStampInk() async throws {
        try await assertRevealRendersStamp(interfaceStyle: .light, name: "light")
    }

    /// 正常态暗色:dark 变体资产 + 夜宣纸(2026-09-23 dark 快照走查)。
    func test_fullContent_dark_rendersStampInk() async throws {
        try await assertRevealRendersStamp(interfaceStyle: .dark, name: "dark")
    }

    // MARK: - 实现

    @MainActor
    private func assertRevealRendersStamp(
        interfaceStyle: UIUserInterfaceStyle,
        name: String
    ) async throws {
        let host = mountReveal(interfaceStyle: interfaceStyle)
        defer { host.view.removeFromSuperview() }

        // 盖章动效三拍错峰总 ~1.15s(内容 opacity 由 .task 驱动从 0 起步),
        // 等动效落定再快照;Task.sleep 不阻塞 main runloop(动效可推进)。
        try await Task.sleep(for: .milliseconds(1800))

        let data = try XCTUnwrap(snapshotPng(host.view), "快照渲染失败")
        let dark = interfaceStyle == .dark
        let totalInk = Self.inkPixelCount(data, dark: dark)
        XCTAssertGreaterThan(totalInk, 3_000, "整页几乎无墨——内容 opacity 未落定或整屏空白")

        // 生肖图在右上(scale1 快照 393×852,窗口无安全区插入):边长随屏高 130–250pt,右缘
        // 距屏边 19pt。取左缘 180 起避开左列的年柱、下缘 120 止避开标题(图最小时标题从
        // y≈146 起)——资产被丢时这一块只剩留白。
        let stampInk = Self.inkPixelCount(
            data,
            band: CGRect(x: 180, y: 10, width: 194, height: 110),
            dark: dark
        )
        XCTAssertGreaterThan(stampInk, 150, "生肖图没有墨——Zodiac_* 资产未渲染(2026-09-23 webp 被 actool 丢弃的同款回归)")

        // 快照落盘 + 进 xcresult,供人工走查
        let url = URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent("qicompass_zodiac_reveal_\(name).png")
        try data.write(to: url)
        let attachment = XCTAttachment(
            uniformTypeIdentifier: "public.png",
            name: "zodiac-reveal-\(name).png",
            payload: data,
            userInfo: nil
        )
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    /// 挂载范式同 PaywallLayoutTests.mountInWindow(interfaceStyle 必须在
    /// makeKeyAndVisible 之前设,BaziTheme 动态色才会按 trait 解析)。
    private func mountReveal(interfaceStyle: UIUserInterfaceStyle) -> UIHostingController<ZodiacRevealView> {
        let reveal = ZodiacRevealView(
            zodiac: "Ox",
            yearPillar: "乙丑",
            title: "属牛",
            yearLine: "1985 年生",
            friendZodiacs: ["Rat", "Snake", "Rooster"],
            clashZodiac: "Goat",
            pastYear: .init(
                year: 2016,
                lead: "自己的生活容易变动的一年",
                basis: "那年你约 31 岁。命理上叫流年冲日支。"),
            onComplete: {}
        )
        let host = UIHostingController(rootView: reveal)
        host.overrideUserInterfaceStyle = interfaceStyle
        let window = UIWindow(
            frame: CGRect(origin: .zero, size: CGSize(width: Self.phoneWidth, height: Self.phoneHeight))
        )
        window.overrideUserInterfaceStyle = interfaceStyle
        window.rootViewController = host
        window.makeKeyAndVisible()
        host.view.frame = window.bounds
        host.view.layoutIfNeeded()
        window.layoutIfNeeded()
        return host
    }

    private func snapshotPng(_ view: UIView) -> Data? {
        // scale 钉 1:快照恒 393×852(屏幕 scale 会出 @3x 1179×2556,
        // band 像素坐标随之错位——09-23 dark 断言 0 墨的假失败根因)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let renderer = UIGraphicsImageRenderer(bounds: view.bounds, format: format)
        return renderer.image { _ in
            view.drawHierarchy(in: view.bounds, afterScreenUpdates: true)
        }.pngData()
    }

    /// 与背景纸色的偏离计数(1pt=1px 按 scale1 快照)。
    /// 阈值按「偏离纸色 >25」:scale1 下细线笔画被抗锯齿冲淡(实测印章环
    /// lum≈140-170),按绝对暗/亮阈值会漏计出「0 墨」假失败;纸色本身
    /// light≈225 / dark≈20,25 的余量既不数纸也不丢淡笔画。
    /// band 为 nil 时统计整图。
    private static func inkPixelCount(_ png: Data, band: CGRect? = nil, dark: Bool) -> Int {
        guard let image = UIImage(data: png), let cg = image.cgImage else { return 0 }
        let w = cg.width, h = cg.height
        guard w > 0, h > 0 else { return 0 }
        guard let ctx = CGContext(
            data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB)!,
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return 0 }
        ctx.draw(cg, in: CGRect(x: 0, y: 0, width: w, height: h))
        guard let base = ctx.data else { return 0 }
        let buf = base.bindMemory(to: UInt8.self, capacity: w * h * 4)

        let xRange: Range<Int>, yRange: Range<Int>
        if let band {
            xRange = Int(band.minX)..<min(Int(band.maxX), w)
            yRange = Int(band.minY)..<min(Int(band.maxY), h)
        } else {
            xRange = 0..<w
            yRange = 0..<h
        }
        let paperLum = dark ? 20 : 225
        var count = 0
        for y in yRange {
            for x in xRange {
                let p = (y * w + x) * 4
                let lum = (Int(buf[p]) * 299 + Int(buf[p + 1]) * 587 + Int(buf[p + 2]) * 114) / 1000
                if abs(lum - paperLum) > 25 { count += 1 }
            }
        }
        return count
    }

    /// RGBA 像素 buffer(资产透明度检查用)。
    private func rgbaBuffer(of image: UIImage) throws -> (Int, Int, [UInt8]) {
        let cg = try XCTUnwrap(image.cgImage, "UIImage 无 cgImage")
        let w = cg.width, h = cg.height
        let ctx = CGContext(
            data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB)!,
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        )!
        ctx.draw(cg, in: CGRect(x: 0, y: 0, width: w, height: h))
        let base = ctx.data!
        let buf = base.bindMemory(to: UInt8.self, capacity: w * h * 4)
        return (w, h, Array(UnsafeBufferPointer(start: buf, count: w * h * 4)))
    }
}

// MARK: - T7 yearSignLabel(2026-11-22 竞品差评对照)

extension ZodiacRevealTests {
    func test_yearSignLabel_englishElementPlusAnimal() {
        XCTAssertEqual(
            ZodiacHelper.yearSignLabel(yearGanElement: "wood", zodiac: "Ox"), "Wood Ox")
        XCTAssertEqual(
            ZodiacHelper.yearSignLabel(yearGanElement: "water", zodiac: "Rat"), "Water Rat")
    }

    func test_yearSignLabel_missingInputsReturnNil() {
        // 任一缺失 → nil(调用方决定降级,不静默编造)
        XCTAssertNil(ZodiacHelper.yearSignLabel(yearGanElement: nil, zodiac: "Ox"))
        XCTAssertNil(ZodiacHelper.yearSignLabel(yearGanElement: "wood", zodiac: ""))
        XCTAssertNil(ZodiacHelper.yearSignLabel(yearGanElement: "unknown-key", zodiac: "Ox"))
    }

    /// ProfileView 命主行年柱段(T7):zh 干支原值;en "Wood Ox";降级退干支。
    func test_yearPillarSegment_threeLanguages() {
        for language: AppLanguage in [.zh, .zhHant] {
            XCTAssertEqual(
                ProfileView.yearPillarSegment(
                    ganZhi: "乙亥", ganElement: "wood", zodiac: "Pig", language: language),
                "乙亥")
        }
        XCTAssertEqual(
            ProfileView.yearPillarSegment(
                ganZhi: "乙亥", ganElement: "wood", zodiac: "Pig", language: .en),
            "Wood Pig")
        // en 生肖未知(年柱歧义理论不可达 + 防御)→ 退干支,信息不丢
        XCTAssertEqual(
            ProfileView.yearPillarSegment(
                ganZhi: "乙亥", ganElement: "water", zodiac: nil, language: .en),
            "乙亥")
    }
}

// MARK: - T6 农历新年口径对照句(2026-11-22 竞品差评对照;lnyMismatchText 拼串)

extension ZodiacRevealTests {
    /// 期望值用与生产同源的 format 运行时拼接(设备语言无关,2026-09-23 教训
    /// 范式,同 test_revealPastYear_*):模板随 bundle 双侧同变,断言
    /// 只锁**参数与槽位**——抓得住 %1$@/%2$@ 对调,不锁 xcstrings 译文。
    private static let lnyMismatchTemplate =
        String(localized: String.LocalizationValue("zodiac.lnyMismatch"))

    func test_lnyMismatchText_chineseAnimalsAndGanZhi() throws {
        // zh / zh-Hant:%1$@ = 生肖字,%2$@ = 干支 + 全角括号生肖「丙寅（虎）」
        let zh = try XCTUnwrap(OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "乙丑", zodiac: "Ox"),
            lichunGanZhi: "丙寅", lichunZodiac: "Tiger", language: .zh))
        XCTAssertEqual(
            zh, String(format: Self.lnyMismatchTemplate, "牛", "丙寅（虎）"),
            "zh 参数拼装或槽位断裂: \(zh)")
        // zh-Hant:生肖字走 animalCharHant(龙/龍 异形足以锁定分支)
        let hant = try XCTUnwrap(OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "庚辰", zodiac: "Dragon"),
            lichunGanZhi: "丙寅", lichunZodiac: "Tiger", language: .zhHant))
        XCTAssertEqual(
            hant, String(format: Self.lnyMismatchTemplate, "龍", "丙寅（虎）"),
            "zh-Hant 繁体生肖字/槽位断裂: \(hant)")
    }

    func test_lnyMismatchText_englishElementPlusAnimal() throws {
        // en:两侧都是「元素 + 动物」(yearSignLabel 复用,干支天干查五行;
        // 乙=wood / 丙=fire);同源 format 拼接等值,锁槽位不锁译文
        let en = try XCTUnwrap(OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "乙丑", zodiac: "Ox"),
            lichunGanZhi: "丙寅", lichunZodiac: "Tiger", language: .en))
        XCTAssertEqual(
            en, String(format: Self.lnyMismatchTemplate, "Wood Ox", "Fire Tiger"),
            "en 参数拼装或槽位断裂: \(en)")
    }

    func test_lnyMismatchText_missingInputsReturnNil() {
        // 两口径相同 → 后端本就不透出(lny nil);字段缺失/生肖未知 → nil 不猜
        XCTAssertNil(OnboardingView.lnyMismatchText(
            lny: nil, lichunGanZhi: "丙寅", lichunZodiac: "Tiger", language: .zh))
        XCTAssertNil(OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "乙丑", zodiac: "Ox"),
            lichunGanZhi: nil, lichunZodiac: "Tiger", language: .zh))
        XCTAssertNil(OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "乙丑", zodiac: "Ox"),
            lichunGanZhi: "丙寅", lichunZodiac: nil, language: .zh))
        XCTAssertNil(OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "乙丑", zodiac: "NotAZodiac"),
            lichunGanZhi: "丙寅", lichunZodiac: "Tiger", language: .zh))
    }
}

// MARK: - T17 立春前出生说明(2026-11-23 竞品差评对照;beforeLichunText 拼串)

extension ZodiacRevealTests {
    func test_beforeLichunText_chineseGanZhiWithAnimal() {
        let zh = OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: 1986,
            lichunGanZhi: "乙丑", lichunZodiac: "Ox", language: .zh)
        XCTAssertNotNil(zh)
        XCTAssertTrue(zh?.contains("1986") == true, zh ?? "")
        XCTAssertTrue(zh?.contains("乙丑（牛）") == true, "干支+生肖,全角括号对齐 K4:\(zh ?? "")")
        let hant = OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: 1986,
            lichunGanZhi: "乙丑", lichunZodiac: "Ox", language: .zhHant)
        XCTAssertTrue(hant?.contains("乙丑（牛）") == true, "简繁同形:\(hant ?? "")")
    }

    func test_beforeLichunText_englishYearSignLabel() {
        let en = OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: 1986,
            lichunGanZhi: "乙丑", lichunZodiac: "Ox", language: .en)
        XCTAssertNotNil(en)
        XCTAssertTrue(en?.contains("Wood Ox") == true, "en 用 yearSignLabel:\(en ?? "")")
        XCTAssertTrue(en?.contains("1986") == true, en ?? "")
    }

    func test_beforeLichunText_missingInputsReturnNil() {
        for flag in [nil, false] {
            XCTAssertNil(OnboardingView.beforeLichunText(
                bornBeforeLichun: flag, birthYear: 1986,
                lichunGanZhi: "乙丑", lichunZodiac: "Ox", language: .zh))
        }
        XCTAssertNil(OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: nil,
            lichunGanZhi: "乙丑", lichunZodiac: "Ox", language: .zh))
        XCTAssertNil(OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: 1986,
            lichunGanZhi: nil, lichunZodiac: "Ox", language: .zh))
        XCTAssertNil(OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: 1986,
            lichunGanZhi: "乙丑", lichunZodiac: nil, language: .zh))
    }

    func test_beforeLichunText_priorityK4Wins() {
        // 任务书第二批 Review 检查点 5:K4(农历新年差异)与 K5(立春前)
        // 同屏最多一条,K4 优先。两个纯函数都命中时消费方取 K4(?? 链)——
        // 此处锁两函数各自可产出,优先级由调用点 ?? 保证(见 OnboardingView)
        let k4 = OnboardingView.lnyMismatchText(
            lny: LunarNewYearYearDTO(ganZhi: "乙丑", zodiac: "Ox"),
            lichunGanZhi: "丙寅", lichunZodiac: "Tiger", language: .zh)
        let k5 = OnboardingView.beforeLichunText(
            bornBeforeLichun: true, birthYear: 1986,
            lichunGanZhi: "乙丑", lichunZodiac: "Ox", language: .zh)
        XCTAssertNotNil(k4)
        XCTAssertNotNil(k5)
        XCTAssertNotEqual(k4, k5)
    }
}

// MARK: - 分三屏(2026-12-28):流程纯函数 + 第 ②③ 屏渲染冒烟

extension ZodiacRevealTests {

    func testRevealStages_skipPastYearWhenMissing() {
        XCTAssertEqual(ZodiacRevealFlow.stages(hasPastYear: true), [.identity, .pastYear, .relations])
        XCTAssertEqual(ZodiacRevealFlow.stages(hasPastYear: false), [.identity, .relations])
    }

    func testRevealCTA_announcesNextStage() {
        let full = ZodiacRevealFlow.stages(hasPastYear: true)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .identity, stages: full).title, L10n.Onboarding.revealStageCTAPastYear)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .pastYear, stages: full).title, L10n.Onboarding.revealStageCTARelations)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .relations, stages: full).title, L10n.Onboarding.revealCTA)
        // 读屏标签 = 下一屏标题,不带箭头
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .identity, stages: full).accessibilityLabel, L10n.Onboarding.revealStagePastYearTitle)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .relations, stages: full).accessibilityLabel, L10n.Onboarding.revealCTA)
    }

    func testRevealCTA_withoutPastYearGoesStraightToRelations() {
        let short = ZodiacRevealFlow.stages(hasPastYear: false)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .identity, stages: short).title, L10n.Onboarding.revealStageCTARelations)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .identity, stages: short).accessibilityLabel, L10n.Onboarding.revealStageRelationsTitle)
        XCTAssertEqual(ZodiacRevealFlow.cta(stage: .relations, stages: short).title, L10n.Onboarding.revealCTA)
    }

    func testRevealCTAHasChevronAndLabelHasNot() {
        let full = ZodiacRevealFlow.stages(hasPastYear: true)
        for stage in [ZodiacRevealStage.identity, .pastYear] {
            let flow = ZodiacRevealFlow.cta(stage: stage, stages: full)
            XCTAssertTrue(flow.title.hasSuffix("›"), "预告下一屏的按钮带箭头: \(flow.title)")
            XCTAssertFalse(flow.accessibilityLabel.hasSuffix("›"))
        }
    }

    func testRevealBeats_identityIsStaggeredLaterStagesAreQuick() {
        let identity = ZodiacRevealFlow.beats(for: .identity)
        XCTAssertEqual(identity.body, 0.6)
        XCTAssertEqual(identity.secondary, 1.1)
        XCTAssertEqual(identity.cta, 1.6)
        for stage in [ZodiacRevealStage.pastYear, .relations] {
            let beats = ZodiacRevealFlow.beats(for: stage)
            XCTAssertEqual(beats.body, 0.25)
            XCTAssertNil(beats.secondary)
            XCTAssertEqual(beats.cta, 0.9)
        }
    }

    /// 第 ②③ 屏(缩小的生肖图 + 页标题 + 正文)body 求值不 crash、可布局。
    func testLaterStagesRenderSmoke() {
        for startStage in 1...2 {
            let view = ZodiacRevealView(
                zodiac: "Pig", yearPillar: "乙亥", title: "属猪", yearLine: "1995 年生", basisLine: nil,
                friendZodiacs: ["Tiger", "Rabbit", "Goat"], clashZodiac: "Snake",
                pastYear: .init(year: 2018, lead: "自己的生活容易变动的一年", basis: "那年你约 23 岁。命理上叫流年冲日支。"),
                startStage: startStage, onComplete: {})
            let vc = UIHostingController(rootView: view)
            let size = vc.view.sizeThatFits(CGSize(width: 393, height: 852))
            XCTAssertGreaterThan(size.height, 0, "第 \(startStage + 1) 屏须可布局")
        }
    }

    /// 没有过去那一年:第 ① 屏渲染冒烟(按钮直接预告「谁与你相合」)。
    func testIdentityStageWithoutPastYearRenderSmoke() {
        let view = ZodiacRevealView(
            zodiac: "Pig", yearPillar: "乙亥", title: "属猪", yearLine: "1995 年生", basisLine: nil,
            friendZodiacs: ["Tiger", "Rabbit", "Goat"], clashZodiac: "Snake", pastYear: nil,
            startStage: 0, onComplete: {})
        let vc = UIHostingController(rootView: view)
        XCTAssertGreaterThan(vc.view.sizeThatFits(CGSize(width: 393, height: 852)).height, 0)
    }
}

