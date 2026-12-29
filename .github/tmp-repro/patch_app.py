#!/usr/bin/env python3
"""临时复现工具:只在 CI 的检出副本里改 App 源码,改动不进任何提交。

- QiCompassApp.swift 末尾接上 ReproSeed.swift.txt:写入两张测试盘(虚构生日,后端真实排盘)
  和一次合盘结果,打开合盘页就是结果页;按「我的 → 语言」那段代码写语言偏好;主线程心跳。
- PairShareSheet.render() 记开始 / 结束时间。
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
APP_DIR = HERE.parents[1] / "ios/QiCompass/QiCompass"


def replace_once(path: pathlib.Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: 要替换的那段出现 {text.count(old)} 次,补丁对不上")
    path.write_text(text.replace(old, new), encoding="utf-8")
    print("patched", path.name)


fixture = json.loads((HERE / "fixture.json").read_text(encoding="utf-8"))
seed = (HERE / "ReproSeed.swift.txt").read_text(encoding="utf-8")
for key, value in fixture.items():
    seed = seed.replace(f"@@{key.upper()}@@", json.dumps(value, ensure_ascii=False))
if "@@" in seed:
    raise SystemExit("ReproSeed 里还有没填的占位")

app = APP_DIR / "QiCompassApp.swift"
replace_once(
    app,
    """        _env = StateObject(wrappedValue: AppEnvironment(
            modelContainer: container, apiClient: client, useMockClient: useMock
        ))
""",
    """        ReproSeed.prepare(client)
        let reproEnv = AppEnvironment(
            modelContainer: container, apiClient: client, useMockClient: useMock)
        ReproSeed.seed(reproEnv)
        _env = StateObject(wrappedValue: reproEnv)
""")
app.write_text(app.read_text(encoding="utf-8") + "\n" + seed, encoding="utf-8")

replace_once(
    APP_DIR / "Features/Compatibility/PairShareSheet.swift",
    "        let renderer = ImageRenderer(",
    r"""        let reproStart = CFAbsoluteTimeGetCurrent()
        ReproLog.line("render begin names=\(showNames)")
        defer {
            ReproLog.line(String(
                format: "render end %.3fs size=%@", CFAbsoluteTimeGetCurrent() - reproStart,
                rendered.map { "\($0.size)" } ?? "nil"))
        }
        let renderer = ImageRenderer(""")

tests = HERE.parents[1] / "ios/Tests/Compatibility/PairShareCardContentTests.swift"
if "count(near:" in tests.read_text(encoding="utf-8"):
    replace_once(
        tests,
        "            XCTAssertGreaterThanOrEqual(sealPixels, 150,",
        """            print("REPRO-PIXELS image \\(context) seal=\\(sealPixels)")
            XCTAssertGreaterThanOrEqual(sealPixels, 150,""")
    replace_once(
        tests,
        "                    isCardVisible = pixels.count(near:",
        """                    print("REPRO-PIXELS preview \\(context) red30=\\(pixels.count(near: (0xA8, 0x32, 0x26), tolerance: 30)) paper=\\(pixels.count(near: (0xE7, 0xE2, 0xD5), tolerance: 3))")
                    isCardVisible = pixels.count(near:""")
