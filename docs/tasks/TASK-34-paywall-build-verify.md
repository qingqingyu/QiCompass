# TASK-34 付费墙改版 P0+P1:Mac 编译、跑测试、真机走查

> 2026-12-14。对象:`main` `b77c008`(付费墙改版 P0+P1 = 提交 `29b8cbe`)。需要 macOS + Xcode。
> **P0**:App 提审前必须完成;而且要在 TASK-35 / TASK-36 开工前做完——它们改的是同一批文件。

## 背景

`29b8cbe` 是在没有 Xcode 的环境里写的,**从未编译过**。做了什么、为什么这样做、和计划的偏差,见:

- `docs/付费墙改版-plan.md`:第 3 节拍板记录(D1–D5)、第 9 节实施记录
- `DESIGN.md` Decisions Log 的 2026-12-14 条

命书阅读页改版(`60f3a2e`)不在本任务范围:它已于 2026-11-28 在 Mac 上编译并跑通全量测试(见 `ed15dc9` 的提交说明)。真机走查有没有做过,仓库里没有记录;走查付费墙时顺手看一眼阅读页即可。

改动涉及的文件(路径相对 `ios/QiCompass/QiCompass/`):

| 文件 | 改了什么 |
|---|---|
| `Features/Paywall/PaywallView.swift` | 重写:价格块删除;按钮固定在 sheet 底部(`PaywallPurchaseFooter`,`safeAreaInset`);购买成功后未绑定账号的原地面板(`PaywallUnlockedPanel`);恢复购买没找到时的登录取回;`PaywallAccountBindingControls`;sheet 去留由 `@Environment(\.dismiss)` 自己决定 |
| `Features/Paywall/PaywallViewModel.swift` | 新增 `headerTitle` / `unlockedTitle` / `bindingPitch`、`PaywallBindingOffer.isNeeded`;删除 `chineseUpperPrice` 与 `ChineseUpperPrice` |
| `Features/Paywall/AskPaywallView.swift` | 价格行删除;说明行挪到按钮下;恢复购买改小字链接 |
| `Shared/PrimaryCTAButton.swift` | 尾端朱色菱形删除(全 App 主按钮生效) |
| `Features/DeepAnalysis/DeepAnalysisView.swift`、`Features/Compatibility/CompatibilityView.swift` | `onPurchaseSuccess` 不再关 sheet,只开始生成付费内容 |
| `L10n/L10n.swift`、`Resources/Localizable.xcstrings` | 新增 / 改写词条;繁中「帳號 / 裝置 / 登入 / 登出 / 資訊」 |
| `ios/Tests/Paywall/PaywallContractStepTests.swift`、`ios/Tests/Shared/PaywallLayoutTests.swift`、`ios/Tests/Paywall/AskPackRedeemTests.swift` | 删 8 个用例、加 7 个(含一个改名),净减 1 |

## 34.1 编译并跑测试

1. Xcode 构建 QiCompass(Debug,模拟器)。
2. 跑 `QiCompassTests` 全量。`CLAUDE.md` 记的基线是 990(2026-12-14 TASK-32 后),本次净减 1,预期 989;实际数字要能和这个对上,对不上要说明原因。
3. 编译错误或测试失败,按下面的口径处理:
   - **只修实现,不改设计决定**。价格只在按钮上、登录在购买后、菱形去掉、固定字号这些都是用户拍板的(计划第 3 节),不要因为好改就换做法。
   - 某个做法在 SwiftUI 里确实走不通(例如 `.presentationDetents(_:selection:)` 切 detent 不生效),先停下,把现象写清楚问用户,不要自行换方案。
   - `PaywallLayoutTests.test_purchaseFooter_fitsMediumDetentBudget` 的 200pt 上限是估算的(中文约 160pt、英文小字折两行约 175pt)。实测超了先看是哪一行折行;**不要直接调大上限**,把实测值写进实施记录后问用户。

## 34.2 快照目检

`PaywallLayoutTests` 会把快照写进模拟器临时目录,并附在 xcresult 里:

- `qicompass_paywall_medium_deep.png` / `qicompass_paywall_medium_deep_dark.png`:.medium 高度下,清单顶部(「解」印 + 标题 +「壹」)可见,按钮在底部
- `qicompass_paywall_full_deep.png`:整页,清单全部 + 固定底栏
- `qicompass_paywall_unlocked_footer.png`:购买成功面板 + 固定底栏

逐张看,截图存到 `docs/design-ref/paywall/`,文件名带日期。

## 34.3 真机走查

至少走一遍繁中(主攻市场),英文和简中抽看。逐项记录结果:

1. **深度付费墙**:
   - 价格只出现在按钮上。
   - 按钮固定在底部,清单滚动时按钮不动。
   - 按钮下一行小字:「一次买断，不含订阅 · 出生信息填错可免费更正一次」。
   - 「恢复购买」是一行小字。
   - 页面上没有「通过 Apple 登录」。
2. **主按钮**:全 App 抽看两三个主按钮,尾端没有红色菱形。
3. **系统字号开到最大**:付费墙底部几行和上方内容字号一致,不会大一截。
4. **未登录 → 沙盒购买成功**:
   - 原地显示「陆章已解锁」、绑定理由、Apple 登录、「先去读」。
   - 付费章已经开始生成:关掉付费墙后,章节在生成或已生成。
   - 这时登录 → 显示「已绑定，换手机登录同一账号即可找回」和「去读」,不自动关闭。
5. **已登录(已绑定)→ 购买成功**:付费墙直接关闭。
6. **未登录 → 点「恢复购买」**(这台设备没买过):
   - 显示登录取回提示和 Apple 登录,sheet 自动拉高到 .large。
   - 登录后自动再恢复一次:账号下有购买 → 关闭;没有 → 显示「未找到可恢复的购买」。
7. **合盘付费墙**:同第 1、4、5、6 项,章数是「肆」,文案是「这对合盘」。
8. **问事次数包付费墙**:没有价格块;说明小字在按钮下;恢复购买是小字链接;没有登录入口。
9. **时辰未知拦截态**(用无时辰的盘打开付费墙):补时辰按钮字号固定,其余和改版前一样。
10. **繁中用词**:「我的」页和登录相关页面抽看「帳號 / 裝置 / 登入 / 登出 / 資訊」。
11. **英文标题**:深度「Unlock the remaining six chapters」、合盘「Unlock the remaining four chapters」,没有混进中文数字。

已知旧问题,**本任务不修**:章节徽章的大写数字(`NumeralBadge`)在繁中和英文界面也显示简体(「陆」而不是「陸」)。

## 验收

- `QiCompassTests` 全绿,用例数与 34.1 的预期能对上
- `python3 tools/check.py` 全部 PASS 或 MANUAL
- 34.2 的快照与 34.3 的走查结果写进 `docs/付费墙改版-plan.md` 第 9 节末尾(修了什么、为什么、截图路径)

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文;动 UI 前读 `DESIGN.md`
- 在独立分支开发(没有要求就用 `task-34-paywall-build-verify`),不直接提交 `main`,不改写历史
- commit 标题 `<type>(<scope>): TASK-34 <标题>`,body 必须三段式 Why / What / Impact
- 错误显式传播:不写空 `catch`,不用默认值掩盖失败
- 不新增依赖;不改后端;不改 `PurchaseManager` 的购买 / 兑换 / 恢复逻辑
- `Localizable.xcstrings` 里有一条既有重复键(「如有神助和倒霉透顶，差的不是运气」),只能按文本编辑,**不能整个读成 JSON 再写回**(会丢掉重复键里的一条)
- 新增中文词条后跑 `python3 tools/build_songti_fonts.py --verify`
- 新增 `.swift` 文件要在 `project.pbxproj` 登记 4 处,用一致的 24 位 ID
- 完成后在文末追加「# 实施记录」,文件改名为 `TASK-34-paywall-build-verify.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态
