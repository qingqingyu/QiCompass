import ObjectiveC
import XCTest

/// 临时复现:中文界面下「分享合盘卡 → 分享」点不动。只在 CI 上跑,复现完整个目录删掉。
final class ReproUITests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = true
        Self.skipAnimationIdleWait()
    }

    func test1_zh() { scenario(lang: "zh", entry: "分享合盘卡", share: "分享") }
    func test2_en() { scenario(lang: "en", entry: "Share pair card", share: "Share") }
    func test3_zhHant() { scenario(lang: "zh-hant", entry: "分享合盤卡", share: "分享") }
    /// App 内不选语言、跟随系统(系统语言由运行脚本先改成中文)
    func test4_systemZh() { scenario(lang: "system", entry: "分享合盘卡", share: "分享") }

    /// 先用英文打开过合盘页(本机留下英文解读),再在 App 内切到中文——打开时会走自动翻译
    func test5_enThenZh() { scenario(lang: "zh", entry: "分享合盘卡", share: "分享", warmUpIn: "en") }

    private let start = Date()

    private func mark(_ text: String) {
        print(String(format: "REPRO-UI %6.1fs %@", Date().timeIntervalSince(start), text))
    }

    private func shot(_ name: String) {
        let image = XCUIScreen.main.screenshot()
        let attachment = XCTAttachment(screenshot: image)
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
        if let dir = ProcessInfo.processInfo.environment["REPRO_OUT"] {
            let url = URL(fileURLWithPath: dir).appendingPathComponent("\(name).png")
            do { try image.pngRepresentation.write(to: url) } catch { mark("shot write failed \(error)") }
        }
        mark("shot \(name)")
    }

    private func dump(_ app: XCUIApplication, _ title: String) {
        print("REPRO-TREE BEGIN \(title)")
        print(app.debugDescription)
        print("REPRO-TREE END \(title)")
    }

    private func scenario(lang: String, entry: String, share: String, warmUpIn: String? = nil) {
        let app = XCUIApplication(bundleIdentifier: "com.qicompass.app")
        if let warmUpIn {
            app.launchEnvironment = ["REPRO_SEED": "1", "REPRO_SETLANG": warmUpIn]
            app.launch()
            sleep(5)
            app.terminate()
            app.launchEnvironment = ["REPRO_SEED": "1"]
            app.launch()
            sleep(6)
            let tab = app.tabBars.buttons.element(boundBy: 2)
            if tab.waitForExistence(timeout: 30) { tab.tap() }
            sleep(8)
            shot("0-warmup-\(warmUpIn)")
            app.terminate()
            mark("warm up in \(warmUpIn) done")
        }
        // 第一次启动:写测试盘 + 按「我的 → 语言」那段代码写语言偏好;第二次启动才生效
        app.launchEnvironment = ["REPRO_SEED": "1", "REPRO_SETLANG": lang]
        app.launch()
        mark("first launch lang=\(lang)")
        sleep(6)
        app.terminate()
        app.launchEnvironment = ["REPRO_SEED": "1"]
        app.launch()
        mark("second launch")
        sleep(6)
        shot("1-launch")

        let tab = app.tabBars.buttons.element(boundBy: 2)
        guard tab.waitForExistence(timeout: 30) else {
            dump(app, "no-tab-bar"); XCTFail("没有 tab bar"); return
        }
        tab.tap()
        mark("tab tapped label=\(tab.label)")
        sleep(6)
        shot("2-hepan")

        let entryButton = app.buttons[entry]
        var swipes = 0
        while !(entryButton.exists && entryButton.isHittable) && swipes < 25 {
            app.swipeUp(velocity: .fast)
            swipes += 1
        }
        mark("entry exists=\(entryButton.exists) hittable=\(entryButton.exists && entryButton.isHittable) swipes=\(swipes)")
        shot("3-entry")
        guard entryButton.exists else {
            dump(app, "no-entry"); XCTFail("没有「\(entry)」"); return
        }
        entryButton.tap()
        mark("entry tapped")
        sleep(5)
        shot("4-sheet")

        let shareButton = app.buttons[share]
        let t0 = Date()
        let found = shareButton.waitForExistence(timeout: 30)
        mark("share exists=\(found) waited=\(String(format: "%.1f", Date().timeIntervalSince(t0)))s")
        dump(app, "sheet")
        guard found else { XCTFail("sheet 里没有「\(share)」"); return }
        mark("share hittable=\(shareButton.isHittable) enabled=\(shareButton.isEnabled) frame=\(shareButton.frame)")
        shareButton.tap()
        mark("share tapped")
        sleep(6)
        shot("5-after-share-tap")
        dump(app, "after-share-tap")
        let activity = app.otherElements["ActivityListView"]
        let presented = activity.waitForExistence(timeout: 20)
        mark("RESULT lang=\(lang) system share sheet presented=\(presented)")
        XCTAssertTrue(presented, "点「\(share)」后没有弹出系统分享面板")

        // 关掉分享面板,看 App 还能不能点
        if presented {
            let close = app.buttons.matching(
                NSPredicate(format: "identifier == 'header.closeButton' OR label IN {'关闭', '關閉', 'Close'}")
            ).firstMatch
            if close.exists { close.tap(); mark("activity closed by button") } else {
                app.swipeDown(velocity: .fast); mark("activity closed by swipe")
            }
            sleep(3)
            shot("6-after-close")
        }
        let toggle = app.switches.firstMatch.exists
            ? app.switches.firstMatch
            : app.buttons.matching(NSPredicate(
                format: "label CONTAINS '称呼' OR label CONTAINS '稱呼' OR label CONTAINS 'names'")).firstMatch
        if toggle.exists {
            toggle.tap()
            sleep(3)
            shot("7-names-on")
            mark("names toggled; share exists=\(shareButton.exists) hittable=\(shareButton.exists && shareButton.isHittable)")
            if shareButton.exists {
                shareButton.tap()
                sleep(4)
                shot("8-share-again")
                mark("RESULT lang=\(lang) second share presented=\(activity.waitForExistence(timeout: 15))")
            }
        } else {
            mark("names toggle not found")
        }
    }

    /// XCUITest 每一步都等 App「动画停下来」;App 里有常驻的呼吸动画,会一直等到超时。
    /// 只在这个临时测试里把等待换成空操作。
    private static func skipAnimationIdleWait() {
        guard let cls = NSClassFromString("XCUIApplicationProcess") else { return }
        if let method = class_getInstanceMethod(
            cls, NSSelectorFromString("waitForQuiescenceIncludingAnimationsIdle:")) {
            let block: @convention(block) (AnyObject, Bool) -> Void = { _, _ in }
            method_setImplementation(method, imp_implementationWithBlock(block))
        }
        if let method = class_getInstanceMethod(
            cls, NSSelectorFromString("waitForQuiescenceIncludingAnimationsIdle:isPreEvent:")) {
            let block: @convention(block) (AnyObject, Bool, Bool) -> Void = { _, _, _ in }
            method_setImplementation(method, imp_implementationWithBlock(block))
        }
    }
}
