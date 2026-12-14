# TASK-33 修改出生信息的两处防护:有购买时不允许改成「不知道出生时间」/ 日期时间时区没改时沿用存档偏移

> 2026-12-14 外评复核(对象:`main` `14d70eb6`,TASK-32 合入后)。两项都在 iOS,需要 macOS + Xcode。
> 33.1 为 P1:涉及用户已付费的内容,必须在 App 上线前完成。33.2 为 P3:只在服务端 tzdata 更新后才会触发。

## 背景

2026-12-11 复核 TASK-32 任务书时提了 8 条意见。用户同意补进去的时候,TASK-32 已经实现并合入 `main`(`14d70eb6`)。逐条对照代码后,结论如下:

| 复核意见 | TASK-32 实现里的状态 |
|---|---|
| 删号要连同改绑记录、替换记录里的旧盘一起清理含用户自填文字的缓存 | ✅ 已处理(`account_deletion.py` 先把两张表里的 hash 并入清理范围;`tests/test_account_deletion.py` 锁定) |
| 合盘 prompt 的出生时间串不要再经 tzdata 换算(`_birth_clock_text`) | ✅ 已处理(直接格式化出生时刻自带的偏移) |
| 有购买时改成「不知道出生时间」,购买会悬空 | ⚠️ 做法与用户决定不一致,见 33.1 |
| 日期、时间、时区都没改时沿用存档偏移 | ❌ 未处理,见 33.2 |
| 崩溃恢复要存完整的改绑请求(含偏移),不要重新排盘 | ✅ 已处理(`BirthEditJournal` 存的新盘请求带偏移) |
| 改绑按项数扣令牌,通用依赖做不到 | ✅ 已处理(包装依赖 `_rebind_rate_limit`,有遍历路由的测试) |
| 隐私核对要包括新增的替换记录 | ✅ 已处理(官网隐私页与 App Store 隐私政策都补了) |
| 未登录时修改出生信息,替换也要上报 | ✅ 已处理(进待上报队列,登录后补报) |

剩下的两条都在 iOS 的「修改出生信息」流程里。

## 用户决策(2026-12-14)

有购买时,「修改出生信息」**不允许改成「不知道出生时间」**。这是复核时的建议,用户 2026-12-14 同意。

---

## 33.1 有购买时不允许改成「不知道出生时间」

### 现状

TASK-32.8 的做法是**允许修改**:新盘时辰未知时,确认框逐项写「无法转移:新盘时辰未知」(`AffectedPurchase.UnavailableReason.newChartHourUnknown`);用户确认后旧解读删除,购买留在旧盘上。问题是旧盘被替换后:

- 旧盘在 App 里没有入口,这笔购买实际上看不到了
- 之后再补时辰,补时辰流程不做改绑,购买仍在旧盘上
- 唯一的找回办法是再改回与原来**完全相同**的出生信息,用户很难想到

付费内容和改绑都要求时辰已知(付费墙与后端 `RebindItem` 都拦时辰未知盘),所以这笔购买不可能跟着转到时辰未知的新盘。

### 改法

1. **「有购买」的口径**:与 `EntitlementRebindService.affectedByChartChange` 收集受影响购买的口径相同——当前盘上有效的深度解析权益,或 A 盘是当前盘、且有有效合盘权益的合盘对子。新增一个只按旧 hash 收集的查询(不依赖新盘请求),供下面两处共用。
2. **提交时的拦截(必须做,以它为准)**:`EditBirthViewModel.submit()` 在排新盘**之前**检查——表单选了「不知道出生时间」且当前盘有购买 → 不排盘、不改任何东西,表单显示错误并保持打开。登录用户先 `entitlementStore.synchronizeFromBackend` 再判断,与现有流程一致。
3. **表单上的提示**:打开表单时按本机记录判断一次。有购买就把「不知道出生时间」选项置灰,并在下方显示一行说明。
   - `BirthFormView` 增加一个可选参数(例如 `hourUnknownDisabledReason: String?`),非空时置灰并显示该文字;排盘流程(新录入)不传,行为不变。
   - 建议文案(可微调,三语一致):简「这张命盘有已购买的内容,出生时间不能改成「不知道」」/ 繁「這張命盤有已購買的內容,出生時間不能改成「不知道」」/ en "This chart has purchases, so the birth time can't be changed to unknown."
   - 动 UI 前先读 `DESIGN.md`;新文案进 `Localizable.xcstrings` 三语齐全,跑 `python3 tools/build_songti_fonts.py --verify`。
4. `AffectedPurchase.UnavailableReason.newChartHourUnknown` 保留作防御分支:正常流程到不了,到达时记 error 日志。后端 `RebindItem` 的时辰已知校验不动。
5. **合盘修改对方不用改**:临时对方的表单没有「不知道时辰」选项(`PersonBInput` 没有 `hour_known`,`combinedTempBirthDate` 必须有时刻),`PartnerEditRebind` 里对时辰未知新盘的判断只是防御,保持现状。

### 测试

- 有深度解析购买 + 表单选「不知道出生时间」→ 提交被拦:没有调用排盘接口,本机存档 / 关联 / 解读 / 权益记录都不变,表单显示错误
- 只有合盘购买(A 盘是当前盘)→ 同样被拦
- 没有任何购买 → 照常允许改成「不知道出生时间」,行为与现在相同
- 登录用户:本机没有记录、服务端刷新后才出现的购买 → 提交时仍被拦
- 有购买、但改的是别的字段(时辰仍已知)→ 照常走确认框与改绑
- 表单打开时有购买 → 「不知道出生时间」选项置灰并显示说明;无购买 → 不置灰

## 33.2 出生日期、时间、时区都没改时,沿用存档偏移

### 现状

`EditBirthViewModel.submit()` 构造新盘请求时一律不带偏移(「首次排盘:不带偏移」);合盘修改对方的 `PartnerEditRebind` 用 `BaziCalculateRequest.archiveRequest(for:)` 也不带偏移。服务端因此用**当前的** tzdata 重新求偏移。

### 问题

如果这张盘首次排盘之后,服务端 tzdata 更新过、改了那个历史时刻的偏移,那么用户**没改出生时间**(例如只改了地名,坐标相同)也会得到不同的偏移,从而 hash 变化,被当成「换了一张盘」:

- 每笔购买唯一的一次改绑被用掉
- 旧盘的解读被删除

这与 D2「已有的盘不随服务端 tzdata 变化」的目的相反。触发需要 tzdata 恰好改了该时刻的偏移,概率低,但用掉的是用户的付费权益。

### 改法

1. **自己的盘**:新旧请求**都是时辰已知**,且钟面时间(精确到分钟)和时区名都与存档相同时,新请求带上存档的偏移(`chartStore.utcOffsetSeconds(contentHash: oldHash)`)。其他情况(日期 / 时间 / 时区有任一变化,或时辰已知与否变了)照旧不带偏移,按首次排盘处理。
2. **合盘对方**:同样规则,存档偏移取旧 B 盘(`oldBHash`)的快照。
3. 存档偏移取不到(快照缺失 / payload 解码失败)→ 退回不带偏移,记 warning 日志。
4. 这是对 TASK-32 实现口径第 3 条(「修改出生信息时不带偏移」)的细化:偏移仍然只来自服务端的排盘响应(这里是存档里的那一次),永远不来自表单。把这一点写进 `EditBirthViewModel` 与 `PartnerEditRebind` 的注释,并在 `TASK-32-decision-followups.done.md` 实施记录末尾追加一行指向本任务。

### 测试

- 存档偏移与服务端现在会给的偏移不同(mock 返回不同偏移)时:
  - 只改地名(坐标、时间、时区都不变)→ 请求带存档偏移 → 新 hash 与旧 hash 相同 → 走「没换盘」分支,不弹确认框、不删解读
  - 改了出生时间 → 请求不带偏移
  - 改了时区 → 请求不带偏移
- 时辰未知的旧盘改成时辰已知(相当于补时辰)→ 请求不带偏移
- 存档偏移取不到 → 请求不带偏移,有 warning 日志
- 合盘对方同样四种情况各一条

## 验收

- Xcode `QiCompassTests` 全绿(测试数只增不减);既有的 `EditBirth*`、`PartnerEditRebind*`、`TranslationFlowTests` 等用例不改断言即通过
- `python3 tools/check.py` 全部 PASS 或 MANUAL(包括 songti、pbxproj)
- 新增 `.swift` 文件在 `project.pbxproj` 登记 4 处,用一致的 24 位 ID
- 补充用户动作(并入 TASK-32 的 U3 沙盒走查):用已购买深度解析的盘打开「修改出生信息」,确认「不知道出生时间」置灰、强行提交被拦;三语下说明文字折行正常

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文;动 UI 前读 `DESIGN.md`
- 在独立分支开发(没有要求就用 `task-33-birth-edit-guards`),不直接提交 `main`,不改写历史
- commit 标题 `<type>(<scope>): TASK-33.N <标题>`,body 必须三段式 Why / What / Impact
- 错误显式传播:不写空 `catch`,不用默认值掩盖失败(33.2 退回不带偏移时必须留日志)
- 不新增任何依赖;不改后端;不改购买 / 兑换 / 恢复流程;不给 SwiftData `@Model` 加字段
- 完成后文末追加「# 实施记录」,文件改名为 `TASK-33-birth-edit-guards.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态

---

# 实施记录(2026-12-14)

分支 `task-33-birth-edit-guards`(基于 `763b750`),worktree `.worktrees/renwu`。双 review(Three Check × code-review-expert 串行循环)第 4 轮收敛:Three Check 6 条、code-review-expert 4 条,共 10 条全部修复。实现落在同一个 commit `367889a`(两个子任务改的是同一批函数——`EditBirthViewModel.submit` 与 `EntitlementRebindService`——拆开会让其中一个 commit 的测试跑不过)。

## 验收结果(实测)

- iOS `QiCompassTests` 990 → **1007** 条全绿。`BirthEditFlowTests` 33 → 42,`PartnerEditRebindTests` 14 → 19,`EntitlementRebindTests` 24 → 27。
- 既有断言被改的只有任务书点名的两处(行为按任务书变):`testSubmitToTheSameChartEndsRightThere`(表单没改 → 现在带存档偏移)、`testSubmitToHourUnknownNewChartOffersNoTransfer`(换成拦截)。
- `python3 tools/check.py` 全 PASS / MANUAL(没有新增 `.swift` 文件,pbxproj 无需登记);`build_songti_fonts.py --verify` PASS。

## 与任务书不一致的地方

- **33.2 的「时辰未知的旧盘改成时辰已知」在合盘对方上没有测**:临时对方的表单没有「不知道时辰」选项,`PersonBInput` 没有 `hour_known`,旧 B 盘存档恒时辰已知,这一条造不出来;在自己的盘上测了。合盘对方的第四条换成「旧 B 盘存档没了 / 读不出 → 不带偏移」。
- **33.2 第 3 条的落点**:修改对方时旧 B 盘存档读不出(payload 损坏)原先会让 `prepare` 抛错、整个修改对方失败;现在退回不带偏移并记日志,与任务书一致。旧 B 盘存档读不出时一次会出三条日志(解码失败、`prepare` 的 error、`archivedOffsetToCarry` 的 warning),嫌吵可以删中间那条。
- **警告日志的测法**:项目没有日志捕获设施,`archivedOffsetToCarry` 的留痕做成可注入的闭包(`onOffsetMissing`,默认记 warning),测试注入闭包断言被调用。
- **双 review 带来的两处行为修订**:① 提交在等权益列表刷新时 CTA 还能再点(两个 submit 并发)→ 先置 submitting、在飞时再点直接跳过;② 服务端刷新后才发现购买而拦下时,同步把表单「不知道」置灰(此前 chip 仍可点)。

## 已知边界(未处理)

1. **拦截是纯客户端的**:后端 `RebindItem` 的校验按任务书没动;改过的客户端仍能让自己的购买悬空,只伤自己。
2. **权益列表拉取失败而排盘接口可用**:`synchronizeFromBackend` 内部吞掉拉取失败(既有代码),拦截分不清「已同步、没有购买」和「没同步成功」。登录用户本机无记录、购买在别的设备上时会放行。纯离线时排盘也会失败,不触发;只有部分失败才触发。
3. **未登录用户只看本机记录**:重装或换机后本机没有记录,服务端的购买拦不住,要等登录同步。
4. **本机记录过期**(服务端已退款、本机仍是有效):「不知道」一直置灰,到不了会刷新的提交拦截;要等别处触发一次同步才解开。
5. **旧盘本身时辰未知且有购买**(现有流程造不出这种盘):表单一打开停在「不知道」模式,锁住的 chip 同时是选中态,说明行会叠着显示。没有为它加分支。
6. **表单置灰的样式只过了代码审查**(dashed hairline 锁框 + 弱墨字,没有真机 / 截图)。

## 需要用户亲自做的事

- **并入 TASK-32 的 U3 沙盒走查**:用已购买深度解析的盘打开「修改出生信息」,确认时刻 sheet 里「不知道出生时间」置灰、下方有说明;强行提交被拦、错误显示在表单上;三语下说明文字折行正常。顺带看一眼:只改地名提交后盘不变、不弹确认框。
