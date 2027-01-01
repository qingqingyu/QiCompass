# TASK-49 看别人的盘:换人看不挪命书,页面写清楚正在看谁

> 2026-12-31 用户看过可点击预览后拍板:「就按照你这个改后的样子」。
> 端:iOS(需要 macOS + Xcode)。优先级:App 上线前做完。**后端、服务器数据、prompt、合盘、改绑规则都不改。**
> 行号以 `92d6307` 为准(2026-12-31 的 origin/main);对不上时按函数名找,文末有锚点表。
> 预览:`docs/design-ref/viewing-chart/`(`overview.png` 八屏总览;`index.html` 可点)。预览与本文不一致时以本文为准。

## 先用大白话说一遍

现在 App 只认识一个人。想看妈妈的盘,只能去「修改出生信息」把自己的改成妈妈的,结果有两个问题:

1. 页面上还写着「我的命盘 · 我自己」,其实已经是妈妈的盘。
2. 买过命书的人,命书会跟着转到妈妈那里;再换成爸爸、再换回自己,自己的命书是锁着的。用户会觉得「我花钱买的东西没了」。

改完以后分成两件事:

- **填错了** → 「修改出生信息」,名字不变,命书跟着转(和现在一样)。
- **想看别人** → 新的「看别人的盘」,只换正在看的盘;命书留在自己那里,一点「换回我的盘」就回来。

## 用户决策(2026-12-31)

1. 「我的」页要写明正在看的是自己的盘还是别人的盘。
2. 「更正」和「看别人」分成两个入口,不共用一个。
3. 同一时间只记住**一个**别人(看爸爸会顶掉妈妈)。能存很多张、随时点选的命盘列表放第二版。
4. 合盘里的「我」始终是用户自己,不随正在看的盘变。
5. 每笔购买只能转移一次、转错可改回一次,这条规则不动。

---

## 1. 要做成什么样(文案照抄)

### 1.1 「我的」页

看自己的盘:

```
(生肖头像)  我的命盘 · 命主                          改名
            我自己
            1995 年生 · 乙亥 · 日主庚金
            查看完整命盘 ›
─────────────────────────────────
○ 修改出生信息                         填错了，更正 ›
○ 看别人的盘                           命书留在你这里 ›
（登录状态行）
已 购                                  凭 App Store 账号
深度解析 [已解锁]                       购买于 2026年12月20日
属于：我自己的命盘
```

看妈妈的盘:

```
(生肖头像)  正在看 · 他人的命盘                       改名
            妈妈
            1968 年生 · 戊申 · 日主戊土
            查看完整命盘 ›
┌───────────────────────────────┐
│ 换回我的盘                     › │   ← 描边按钮,放在原来那条细线的位置
└───────────────────────────────┘
○ 修改妈妈的出生信息                   填错了，更正 ›
○ 再换一个人看                         命书留在你这里 ›
```

- 「查看完整命盘 ›」预览图里没画,**要保留**,两种状态都有。时辰没填时的「补充出生时刻」行也保留,位置不变。
- 「换回我的盘」:高 48、1pt `inkDeep` 描边、圆角 5、15pt、左右内边距 14,整块可点。
- 两行入口:行高至少 44,左边 13pt `inkMuted`,右边 11.5pt `inkMutedSecondary`;「补充出生时刻」行跟着用同样字号,三行才整齐。英文放不下时右边小字先缩到 0.85,再不行换到第二行,不要截断。
- 「看别人的盘」只在已经有自己的盘时出现。
- 「改名」两种状态都能用:看别人时改的是那个人的称呼。

### 1.2 弹层「看别人的盘」

- 标题「看别人的盘」,右上「取消」。
- 说明:「只换现在看的盘。买过的命书留在你自己的盘上，随时能换回来。」
- 第一项「怎么称呼」,**必填**,提示字「妈妈 / 爸爸 / 朋友」,最多 20 字。下面两个小胶囊「妈妈」「爸爸」,点了只是把字填进去。胶囊高 44、按内容宽,不要撑满整行(现成的 `InkOptionChip` 会撑满,不能直接用)。
- 其余和排盘表单一样:日期、时刻(可以不知道)、出生地、性别。
- 按钮「开始排盘」。称呼空着时报「写一个称呼，换过去后好认是谁的盘」。
- 成功 → 关弹层 → 跳到「深度」页,显示这个人的盘。

### 1.3 弹层「更正出生信息」(原「修改出生信息」弹层)

- 标题改成「更正出生信息」,按钮仍是「保存并重排」。
- 说明,自己的盘:「填错了在这里改。买过的命书会跟着转到更正后的盘。」
- 说明,别人的盘:「填错了在这里改。称呼不变。」

### 1.4 确认框

| | 有已购内容 | 没有已购内容 |
|---|---|---|
| 标题 | 转移已购内容(不变) | 确认更正 |
| 购买清单和引导句 | 不变 | 不显示(现在会留一段空白和一条线,去掉) |
| 规则文字 | 不变 | 只剩「确认后，原来出生信息下已生成的解读会删除。」(现有逻辑) |
| 主按钮 | 有能转的:「是我填错了，转移」;都不能转:「确认」 | 确认 |
| 多一个描边按钮 | 「不是填错，我想看别人的盘」 | 同左 |
| 取消 | 不变 | 不变 |

- 描边按钮:高 52、1pt `inkDeep` 描边、圆角 5、16pt,在主按钮下面 10pt。**只在更正自己的盘时出现**;主按钮按下去以后(请求已发出)就不再显示。
- 点了它:这次更正作废,命书不动,打开「看别人的盘」弹层,刚才填的出生信息带过去,称呼留空。

### 1.5 「深度」页和「今日」页最上面一行

- 看别人:左边「正在看 · 妈妈的命盘」,右边带下划线的「换回我的盘」。
- 看自己:只有一行灰字「我自己的命盘」。
- 高至少 44,左右边距 28,14pt,下面一条 hairline;按钮可点区域高 44。只占一行,名字太长截断名字,按钮不许被挤没。
- 章节阅读页、排盘表单、排盘等待页不显示这一行。

### 1.6 底部提示

换回自己后,屏幕底部浮出「已换回你自己的盘」,约 2.6 秒消失。样子照 `QueuedChapterHintToast`(深度页那条灰字提示),不要用预览里的黑底。点「换回我的盘」不切页签,停在原来那一页。

### 1.7 付费墙

看别人时打开付费墙,标题下面多一行小字:「这是妈妈的命书，和你自己那份分开购买」。看自己时没有。

### 1.8 合盘

不变,也没有顶上那一行。

### 1.9 三语文案

简体列是定稿;繁体、英文是草稿,可以微调。**改现有 key 的值**的三条已标出,其余是新 key(`extractionState: "manual"`,三种语言都要填)。

| key | 简体 | 繁體 | English |
|---|---|---|---|
| `viewing.strip.other` | 正在看 · %@的命盘 | 正在看 · %@的命盤 | Viewing · %@'s chart |
| `viewing.strip.own` | 我自己的命盘 | 我自己的命盤 | My own chart |
| `viewing.back` | 换回我的盘 | 換回我的盤 | Back to my chart |
| `viewing.toast.returned` | 已换回你自己的盘 | 已換回你自己的盤 | You're back on your own chart |
| `profile.identity.other` | 正在看 · 他人的命盘 | 正在看 · 他人的命盤 | Viewing · someone else's chart |
| `profile.editBirth.entryOther` | 修改%@的出生信息 | 修改%@的出生資訊 | Edit %@'s birth details |
| `profile.editBirth.hint` | 填错了，更正 | 填錯了，更正 | Fix a mistake |
| `profile.viewOther.entry` | 看别人的盘 | 看別人的盤 | View someone else's chart |
| `profile.viewOther.again` | 再换一个人看 | 再換一個人看 | View another person's chart |
| `profile.viewOther.hint` | 命书留在你这里 | 命書留在你這裡 | Your reading stays with you |
| `viewother.sheet.subtitle` | 只换现在看的盘。买过的命书留在你自己的盘上，随时能换回来。 | 只換現在看的盤。買過的命書留在你自己的盤上，隨時能換回來。 | This only changes whose chart you're viewing. Any reading you bought stays with your own chart, and you can switch back any time. |
| `viewother.name.label` | 怎么称呼 | 怎麼稱呼 | What do you call them? |
| `viewother.name.placeholder` | 妈妈 / 爸爸 / 朋友 | 媽媽 / 爸爸 / 朋友 | Mom / Dad / Friend |
| `viewother.name.mom` | 妈妈 | 媽媽 | Mom |
| `viewother.name.dad` | 爸爸 | 爸爸 | Dad |
| `viewother.name.empty` | 写一个称呼，换过去后好认是谁的盘 | 寫一個稱呼，換過去後好認是誰的盤 | Add a name so you'll know whose chart you're viewing |
| `editbirth.sheet.title`(改值) | 更正出生信息 | 更正出生資訊 | Correct birth details |
| `editbirth.sheet.subtitle`(改值) | 填错了在这里改。买过的命书会跟着转到更正后的盘。 | 填錯了在這裡改。買過的命書會跟著轉到更正後的盤。 | Fix a mistake here. Any reading you bought moves to the corrected chart. |
| `editbirth.sheet.subtitleOther` | 填错了在这里改。称呼不变。 | 填錯了在這裡改。稱呼不變。 | Fix a mistake here. The name stays the same. |
| `rebind.sheet.titleNone` | 确认更正 | 確認更正 | Confirm the correction |
| `rebind.sheet.action.correct` | 是我填错了，转移 | 是我填錯了，轉移 | My mistake — move it |
| `rebind.sheet.action.viewOther` | 不是填错，我想看别人的盘 | 不是填錯，我想看別人的盤 | Not a mistake — I want to view someone else's chart |
| `profile.purchase.owner.own` | 属于：我自己的命盘 | 屬於：我自己的命盤 | For: my own chart |
| `profile.purchase.owner.other` | 属于：%@的命盘 | 屬於：%@的命盤 | For: %@'s chart |
| `profile.purchase.owner.birthDate` | 属于：%@ 出生的命盘 | 屬於：%@ 出生的命盤 | For: chart born %@ |
| `profile.purchase.owner.missing` | 不在这台手机上：重新填一次出生信息就能看 | 不在這台手機上：重新填一次出生資訊就能看 | Not on this phone — re-enter the birth details to read it |
| `paywall.owner.other` | 这是%@的命书，和你自己那份分开购买 | 這是%@的命書，和你自己那份分開購買 | This is %@'s reading, bought separately from yours |

- `editbirth.sheet.title` / `.subtitle` 只有 `EditBirthSheet.swift` 在用,可以直接改值。
- `rebind.sheet.title` / `rebind.sheet.action.confirm` / `.confirmNone` **不要改值**:合盘修改对方也在用同一个确认框。
- 「修改出生信息」这一行沿用现有 `profile.editBirth.entry`(只有弹层标题变成「更正出生信息」)。

---

## 2. 数据怎么存(动手前先看懂这一节)

### 2.1 一条原则

`UserSnapshotLink` 的意思**不变:它只代表用户自己的盘**。正在看的别人的盘另存一份,只在这台手机上。

**绝对不要给别人的盘建 `UserSnapshotLink`**,三个后果都很严重:

- 合盘取最新一条 link 当「我」(`CompatibilityViewModel.loadArchivedCharts`),妈妈会变成「我」。
- `SyncManager.push()` 会把 link 对应的盘传上云,另一台手机可能把妈妈的盘当成用户自己的。
- `DeepAnalysisOrchestrator.runCalculation` 会删掉「上一条最新 link」,用户自己的盘就没了。

SwiftData 模型不加字段、不加新 `@Model`。

### 2.2 两份本机记录(UserDefaults)

**正在看的别人的盘**:key `com.qicompass.viewedChart`,没有记录 = 在看自己。

**买过命书的别人叫什么**:key `com.qicompass.purchasedChartNames`,`[content_hash: 称呼]`。只给「已购」那一行显示名字用,只有这两处写入:

- 看别人时购买 / 恢复成功(深度页 `onPurchaseSuccess`)
- 深度页打开别人的盘时发现这张盘已有深度权益(覆盖换手机、延迟到账)

改名时同步更新;更正出生信息换了 hash 时**复制**到新 hash,旧条目留着(购买可能转不走,仍在旧盘上);重置命盘时清掉。

### 2.3 「现在看的是哪张盘」只有一个答案

深度、今日、我的三页都问 `CurrentChartResolver`,不再各自去取最新 link。合盘、同步、排盘仍然用 link(它们要的就是用户自己)。

| 情况 | 结果 |
|---|---|
| 没有自己的盘 | 清掉记录,返回 nil |
| 没有记录 | 自己 |
| 记录的 hash 就是自己的盘 | 清掉记录,返回自己 |
| 记录的盘在本机找不到,或内容解不开 | 记 error 日志 + 清掉记录,返回自己 |
| 查询 SwiftData 出错 | **往上抛**,不能当成「找不到」 |
| 其余 | 别人 |

---

## 3. 实施(六片,按顺序,一片一个提交)

每一片都要能单独编译、测试全绿;用到的文案跟着那一片一起加。

**最容易出大错的三处,写完自己先查一遍:**

1. 给别人的盘建了 `UserSnapshotLink`(见 2.1;`runCalculation`、`replaceLocally(alias:)`、`displayAlias` 三条路都会建)。
2. 今日页旧任务的结果写到换过来的那张盘上(见 49.2 今日页第 1 条)。
3. 更正别人的盘时,按「用户自己换盘」发了通知或上报(见 49.4 第 2 条)。

### 49.1 存储与判断(没有界面变化)

**新文件 `Shared/ViewedChart.swift`**(示意,以能编译为准):

```swift
struct ViewedChart: Codable, Equatable {
    let contentHash: String
    var alias: String
}

extension Notification.Name {
    /// 正在看的盘变了:换人 / 换回 / 更正后换了 hash / 只改名。收到后一律重新 resolve。
    static let viewedChartChanged = Notification.Name("com.qicompass.viewedChartChanged")
    /// 用户换回了自己的盘 → 根视图弹提示。
    static let returnedToOwnChart = Notification.Name("com.qicompass.returnedToOwnChart")
}

@MainActor
enum ViewedChartPersistence {
    static let key = "com.qicompass.viewedChart"
    static func load(from defaults: UserDefaults = .standard) -> ViewedChart?      // 解不开:error 日志 + 清掉 + nil
    static func save(_ chart: ViewedChart, to defaults: UserDefaults = .standard) throws
    static func rename(to alias: String, in defaults: UserDefaults = .standard) throws
    static func remapHash(from old: String, to new: String, in defaults: UserDefaults = .standard) throws  // 记录不是 old 就什么都不做
    static func clear(_ defaults: UserDefaults = .standard)          // 没有记录时不发通知
    static func returnToOwn(_ defaults: UserDefaults = .standard)    // clear + 发 returnedToOwnChart
}

@MainActor
enum PurchasedChartNames {
    static let key = "com.qicompass.purchasedChartNames"
    static func all(_ defaults: UserDefaults = .standard) -> [String: String]
    static func set(_ name: String, for hash: String, in defaults: UserDefaults = .standard)
    static func renameIfPresent(_ name: String, for hash: String, in defaults: UserDefaults = .standard)
    static func copyName(from old: String, to new: String, in defaults: UserDefaults = .standard)
    static func clear(_ defaults: UserDefaults = .standard)
}
```

- 先写存储、后发通知;`save` / `rename` / `remapHash` / `clear` 都发 `viewedChartChanged`。
- 称呼是隐私:日志里只写 hash 前 8 位,不写称呼(`saveAlias` 现在把名字写进公开日志,不要照抄)。

**新文件 `Services/CurrentChartResolver.swift`**:

```swift
struct CurrentChart: Equatable {
    enum Owner: Equatable { case own, other(alias: String) }
    let contentHash: String
    let owner: Owner
    let ownHash: String          // 看别人时也带着,「已购」归属要用
    var otherAlias: String? { if case .other(let alias) = owner { alias } else { nil } }
}

@MainActor
struct CurrentChartResolver {
    let linkStore: UserSnapshotLinkStore
    let chartStore: ChartSnapshotStore
    var defaults: UserDefaults = .standard
    func resolve() throws -> CurrentChart?       // 规则见 2.3;自己的盘用 linkStore.latestLink()
}
```

在 `AppEnvironment.init` 里建好,作为 `env.currentChartResolver` 给三页用。

**改现有代码**

1. `ChartReplacementService.replaceLocally`:加参数 `remapRoster: Bool = true`(false 时跳过合盘名单那一行,M4 / M5 输入照旧跟随);在三个删除都成功之后、返回之前,加 `try ViewedChartPersistence.remapHash(...)` 和 `PurchasedChartNames.copyName(...)`。放这里,是为了从合盘给妈妈补时辰时,正在看的记录也能跟到新盘。
2. `ChartSnapshotStore.deleteIfUnreferenced`:正在看的盘、`purchasedChartNames` 里的盘也算「被引用」,返回 false。加 `defaults: UserDefaults = .standard`。不加的话有个少见的坑:正在看妈妈、解读还没生成出来时,在合盘里把某个对方改成和妈妈一样的生日又取消,妈妈的盘会被当成没人用的删掉。
3. `ProfileView.resetAllData`:在 `hasSeenOnboarding = false` **之前**清掉两份记录。

**测试**(新 `ios/Tests/Shared/ViewedChartTests.swift`)

- 存取一轮;内容损坏时自动清掉并返回 nil
- 2.3 表里每一行一个用例,含「查询出错要抛出来」
- 只改名也发通知;没有记录时 `clear` 不发通知
- `replaceLocally` 后记录跟到新 hash;`remapRoster: false` 时合盘名单不变、M4 / M5 输入仍跟随
- 正在看的盘、买过的别人的盘不会被 `deleteIfUnreferenced` 删掉
- 名字表:更正后新旧 hash 都有名字

### 49.2 三个页面改用同一个判断 + 顶上一行 + 换回我的盘

**新组件**

- `Shared/ViewedChartStrip.swift`:`ViewedChartStrip(current:surface:onBack:)`,规格见 1.5。背景用页面自己的底色,并向上铺到状态栏(`.ignoresSafeArea(edges: .top)`)。
- `Shared/ReturnedToOwnToast.swift`:照 `Shared/ChainDoneToast.swift` 写(收通知、可取消的计时、VoiceOver 播报、减弱动态效果时只淡入淡出),样子照 `QueuedChapterHintToast`,离底 96,`allowsHitTesting(false)`。挂在 `RootTabView.rootTabs` 的 `ChainDoneToast` 旁边。

**深度页 `DeepAnalysisView`**

1. 加 `@State currentChart: CurrentChart?`。`resolveArchivedChart()` 里取最新 link 的那段换成 `env.currentChartResolver.resolve()`,先设 `currentChart`,再 `loadArchivedChart`。
2. resolve 返回 nil:`vm.state` 是 `.ready` 或 `.chartFailed` 时 `vm.reset()`;正在排盘时不动。
3. 两个失败分支(存档找不到、解不开)都**先 `vm.reset()` 再设 `.chartFailed`**。`loadArchivedChart` 只有从 `.ready(旧盘)` 过来才清旧章节,从失败态过来不清,下一张盘会显示上一个人的正文。
4. 收到 `viewedChartChanged`:hash 没变 → 只更新 `currentChart`(改名);变了 → `path = []`、关付费墙、`hasResolvedArchive = false`,重新 resolve。放进 `Task` 里做(resolver 自清时会同步发通知)。
5. **四个会回到排盘表单的出口收成一个函数**:看别人 → `ViewedChartPersistence.returnToOwn()`;看自己 → 原来的 `vm.reset()`。不改的话,看妈妈时点「返回表单」再排盘,会把用户自己的盘顶掉。四处是:章节页 `onRecalculateChart`、日柱不确定页的按钮、「数据异常:无请求记录」页、`errorView` 的 `onBack`。看别人时,后三处的按钮文字换成「换回我的盘」。原来就有的 `path = []`(章节页)和 `archiveLoadFailed = false`(`onBack`)保留。
6. 已有的 `.onChange(of: vm?.state)` 里补一段:进入 `.ready` 且 hash 和 `currentChart` 不同时重新取 `currentChart`(首次排盘后顶上一行才会出现)。
7. 加 `@AppStorage("hasSeenOnboarding")` 和 `.onChange`:任何变化都 `hasResolvedArchive = false`,下次进页面重新取盘;变成 false(重置命盘)时再 `path = []`、关付费墙、`vm?.reset()`、`currentChart = nil`。按代码看,现在重置后深度页会停在旧盘上,直到重启。
8. 布局:`ZStack { 底色; VStack(spacing: 0) { 顶上一行; content 撑满 } }`。只在 `.ready` 和 `.chartFailed` 时显示那一行。

**今日页 `DailyFortuneView` + `DailyFortuneViewModel`**

1. VM 加 `resetForChartChange()`:推进 `pipelineGeneration`,**取消 `determinantTask`、`interpretTask`、`silentRetryTask` 三个任务**,清 `cachedChartPayload` / `lastInterpretHash` / `silentRetryUsed` / `isSilentRetrying` / `isOffline`,`state = .empty`,不发请求。
   为什么三个都要取消:现在换盘是设 `state = .empty` 后紧接着 `load()`,由 `load()` 取消旧任务;本任务里页面不在屏幕上时不会马上 `load()`,旧盘的管线会继续跑完并自动扣一次解读。只推进世代号也不够:`generateInterpretation` 有一条「同一天迟到的成功结果照常展示」的分支,世代对不上照样写到当前盘,除非 `interpretTask` 已取消——妈妈的运势会出现在自己的页面里。
2. `resolveCurrentChart()` 改用 resolver,hash 变了调 `vm?.resetForChartChange()`(替换原来的 `state = .empty`)。
3. 加 `@State isOnScreen`(在 `NavigationStack` 外层用 `onAppear` / `onDisappear` 维护)。收到 `viewedChartChanged`:立刻更新顶上那行;hash 变了就 `resetForChartChange()` + `currentChartHash = nil`;**页面在屏幕上才重新加载**,不在就等下次进来的 `.task`。不做这一步,用户没点开今日页也会白扣一次当天的解读。
4. `.failed` 的重试:`currentChartHash == nil` 时改为重跑 `resolveCurrentChart()`。直接 `vm.onAppear(nil)` 会显示「还没有命盘」。
5. 布局同深度页,底色 `todayPaper`。

**我的页 `ProfileView`**

1. 加 `@State current: CurrentChart?`,在 `onAppear`、`viewedChartChanged`、`primaryChartReplaced`、`snapshotLinks` 变化时刷新。`@Query` 感知不到 UserDefaults,不能指望它自动更新。
2. `PrimaryProfileInfo` 的 `link` 改成可选,加「是不是别人」。看别人时用 `current` 的 hash 去 `chartSnapshots` 里找盘;看自己时走原来的路径不变。
3. 小字、名字、「换回我的盘」按钮按 1.1。
4. 别人的改名用**另一个** sheet 状态(不要塞进 `linkToEdit`),保存时去首尾空格 + `CompatibilityViewModel.clampedPartnerAlias`,然后 `ViewedChartPersistence.rename` + `PurchasedChartNames.renameIfPresent`。不调 `syncManager.push()`。

**测试**

- 今日 VM:换盘后旧管线、旧解读、静默重试的结果都不落地,也不扣次数
- 页面不在屏幕上时换盘,不发请求;再进页面才发
- 深度:从失败态换到另一张盘,不残留上一张盘的章节;看别人时四个出口都回到自己的盘,用户自己的 link 没变
- `DailyFortuneHourUnknownGateTests` 等会真的加载页面的用例,用的是 `UserDefaults.standard`,在 setUp / tearDown 清掉两份记录

### 49.3 「看别人的盘」弹层

**新文件** `Features/Profile/ViewOtherChartViewModel.swift`、`ViewOtherChartSheet.swift`(弹层照 `EditBirthSheet` 的结构)。

提交顺序:

1. 正在提交就直接返回。
2. 称呼去空格后为空 → 报 1.2 的错;再接上 `form.validateForm()` 的错。注意 `validateForm()` **不检查称呼**,而 `form.alias` 默认是「我自己」,要在打开时清空。错误显示走 `form.state = .formInvalid([...])`。
3. `orchestrator.runAddHourRecalculation(request: try form.buildRequest())`。它只排盘、存档,**不建 link**,也不扣每日次数。绝对不要用 `form.calculate()` 或 `runCalculation`。
4. 新 hash = 自己的盘 → `returnToOwn()`;否则 `save(ViewedChart(...))`(同一个人再填一次 = 只改称呼)。
5. 关弹层,发 `.switchTab` 去深度页。
6. 失败:弹层留着、可重试,正在看的盘不变。文案复用 `L10n.EditBirth.errorSubmit`。

其他改动:

- `BirthFormView` 加一个可选参数控制称呼那一行的标签、提示字和小胶囊;不传时和现在完全一样。
- 20 字上限照 `PartnerBirthForm` 的边输边截写法。
- 预填(给 49.4 用):可以从另一份表单拷贝性别、日期、时刻、是否选过时刻、是否知道时辰、半夜答案、出生地、子时规则;**不拷称呼**。
- 「我的」页加这一行入口。

**测试**(新 `ios/Tests/Shared/ViewOtherChartFlowTests.swift`)

- 换到别人后:没有新 link;自己的 link、解读、权益都没变;没有改绑请求
- 称呼为空:拦下,没有网络请求;超过 20 字被截断
- 填的就是自己的盘:回到自己;填的是正在看的人:只改称呼
- 排盘失败:正在看的盘不变
- 看别人时跑一次 `SyncManager.push()`:上传内容里没有这张盘

### 49.4 更正出生信息

1. `EditBirthViewModel.make` 加 `viewedAlias: String? = nil`。给了它 = 在更正别人的盘:`oldAlias` **必须是 nil**(传了称呼就会给别人建 link),表单里的称呼用它。
2. `BirthEditCompletion.finish` 加 `isViewedOther: Bool = false`。为 true 时:`replaceLocally(alias: nil, remapRoster: false)`;不发 `primaryChartReplaced`(合盘会以为「我」换了);不上报云端替换。页面刷新靠 `replaceLocally` 里发的 `viewedChartChanged`。权益改到新盘那一步照做:别人的盘买过命书,同样按「转一次、可改回一次」走。
3. `PendingBirthEdit` 加 `var isViewedOther: Bool? = nil`,`EditBirthRecovery` 重放时传下去。**必须是可选类型**:自动合成的解码不认默认值,写成 `Bool = false` 会让老记录解不开。
4. `RebindConfirmSheet` 加三个可选参数,默认值保持现状(合盘修改对方不传):`titleWhenEmpty: String?`、`confirmTitle: String?`、`onNotAMistake: (() async -> Void)?`。没有购买时(`model.purchases.isEmpty`)不显示引导句和清单。描边按钮的显示条件:`onNotAMistake != nil && !model.commitAttempted`,忙时禁用。
5. 点「不是填错」:`commitAttempted` 为 false 才执行 → 走现成的 `cancelConfirmation()`(清待办记录、丢掉刚排的盘)→ 等约 450 毫秒 → 关外层弹层 → 在外层 `.sheet` 的 `onDismiss` 里打开「看别人的盘」。两层弹层同一拍关掉会卡住,`onReplaced` 里现有的等待就是为这个。
6. 补时辰:`AddHourViewModel.make` 加 `titleAlias: String? = nil`,只用来显示标题「为「妈妈」补充出生时辰」(`displayAlias` 为空时用它)。**不要把称呼传给 `displayAlias`**,那会给别人建 link。深度、今日、我的三处打开补时辰时都要传。补时辰现有的云端上报对没有 link 的盘也会跑一次,只发两个 hash,合盘的对方现在就是这样,不用改。
7. 弹层标题、说明按 1.3。

**测试**(加进 `BirthEditFlowTests` / `AddHourFlowTests`,原有用例一条不改)

- 更正妈妈:没有新 link,自己的 link 不变,正在看的记录和称呼跟到新 hash,没有上报、没有 `primaryChartReplaced`
- 妈妈的盘买过命书:能转一次,权益到新 hash
- App 在更正妈妈的中途被杀:下次启动按「别人」收尾
- 不带新字段的老记录仍能解开
- 「不是填错」:没有提交请求,自己的盘和权益不变,表单带过去、称呼为空
- 给妈妈补时辰:没有 link,正在看的记录跟到新 hash

### 49.5 已购归属 + 付费墙一行

1. 「已购」里每笔**深度解析**加一行归属,按顺序判断:hash 是自己的盘 → 属于：我自己的命盘;是正在看的人,或名字表里有 → 属于：%@的命盘;本机有这张盘 → 属于：%@ 出生的命盘(日期用现有 `fallbackBirthDate(for:)`);都没有 → 不在这台手机上：……。合盘购买那一行不变。
2. 2.2 说的两处写入名字。
3. `PaywallViewModel` 加 `ownerLine: String? = nil`,`PaywallView` 在 `freeChaptersHint` 下面显示。只加在标题区;底部购买区的高度有 `PaywallLayoutTests` 量着,不要动。
4. **预览图里没有、建议一起做:让归属行可以点。** 看过妈妈、给她买了命书,再换成爸爸以后,妈妈就没有入口了,只能重新填一遍她的出生信息,差一分钟都打不开那本命书。做法:名字和盘都在本机、且不是正在看的那张时,行尾加「›」,点了就换过去(自己那笔 = 换回我的盘),再跳深度页。用户说不要就跳过这一条。

**测试**:四种归属各一例;购买成功 / 打开已购的别人的盘都会记名字;付费墙有无归属行两种高度都放得下。

### 49.6 收尾

- `DESIGN.md` 决策表加一行(2026-12-31):两个入口、顶上一行、换回提示、确认框多一个按钮
- `MONETIZATION.md`「修改出生信息:购买改绑」:入口补「看别人的盘不是更正,不转移购买」;说明一笔购买最多看两张盘的规则没变
- `USER_STORIES.md`:补「看家人的盘」「更正出生信息」两条
- `CLAUDE.md`:SwiftData 一节加一句「`UserSnapshotLink` 只代表用户自己的盘;正在看的别人的盘是本机记录,取当前盘一律走 `CurrentChartResolver`」
- `docs/tasks/README-2026-11-27.md` 更新状态,本文末尾写「# 实施记录」,改名 `.done.md`

---

## 4. 已知行为(不是 bug,写进实施记录)

- 免费解读每天 10 次是**手机上**的限制(`DailyReadCounter.ReadLimit.globalDaily`),看别人和看自己共用。看一个新的人用 2 次,再点开今日页多 1 次。看多了,当天自己的今日运势可能要等明天。
- 换回看过的人不再扣次数;换掉的人没有入口,重新填同样的出生信息会直接用上次的解读。
- 正在看谁只记在这台手机上,换手机、退出登录都不影响自己的盘。
- 自己的命书写到一半去看别人,会停下;换回来接着写。
- 合盘名单里的妈妈和「看别人的盘」里的妈妈是两份,更正一处不影响另一处(补时辰会一起跟)。
- 今日页的问事,问的是正在看的那张盘。解读正文仍然称呼「你」,prompt 不改。

## 5. 不做

命盘列表;别人的盘上云;服务器、改绑规则、prompt、合盘的任何改动;把「我」的解读改成第三人称。

另外读代码时看到一处,**没有真机验证,也不在本任务里**:重置命盘后,欢迎页好像要重启 App 才出现(`RootTabView` 只在 `onAppear` 判断一次)。49.2 只修深度页停在旧盘的问题;走查时顺便看一眼,是真的就另开任务。

## 6. 验收

### 6.1 自动检查

```bash
python3 tools/check.py                       # 必须没有 FAIL / NOT-RUN;MANUAL 项人工做
python3 tools/build_songti_fonts.py --verify # 新文案缺字就去掉 --verify 重建
python3 tools/check_sku_sync.py              # 49.5 动了 PaywallViewModel
xcodebuild test -scheme QiCompass -project ios/QiCompass/QiCompass.xcodeproj \
  -destination 'platform=iOS Simulator,name=iPhone 17,OS=latest' CODE_SIGNING_ALLOWED=NO
```

### 6.2 手机上走一遍

先用沙盒账号买好自己的完整命书。

1. 我的 → 看别人的盘 → 填妈妈 → 开始排盘。应该跳到深度页,顶上写「正在看 · 妈妈的命盘」,壹贰能看,叁到捌锁着。
2. 今日页顶上也是妈妈。合盘里的「我」还是自己。
3. 点「换回我的盘」:底部出现提示,自己的八章都能直接打开,不用重新生成。
4. 再看爸爸,再换回来,自己的命书还在。(改之前,走到这一步命书是锁着的。)
5. 我的 → 修改出生信息 → 把自己的时间改一分钟 → 确认框选「是我填错了，转移」:命书跟过去,名字不变。
6. 再改一次,选「不是填错，我想看别人的盘」:弹层带着刚填的信息,命书没动。
7. 看着妈妈的盘,把 App 划掉再打开:还是妈妈,顶上写得清楚。
8. 妈妈填「不知道时间」:补时辰的标题写着妈妈;补完还在看妈妈。
9. 看着妈妈时重置命盘:什么都不剩。
10. 深色、英文、繁体各看一遍;再用 **Release** 包看一遍深度页顶部(Debug 包多一条导航栏,位置不一样)。
11. 小屏机(375pt 宽)看今日页:如果顶上这一行把解读挤出第一屏,截图给用户看,不要自己改设计。今日页头部的彩色光晕被这一行挡住时有没有硬边,也看一眼。

## 7. 全局约束(必读)

- 先读 `CLAUDE.md`;动界面前先读 `DESIGN.md`:字号固定(不跟系统「文字大小」),不用渐变,朱红只给印章级小元素,主按钮圆角 5
- 本文在分支 `claude/birthdate-modification-limit-m41hno` 上(从 `main` 的 `92d6307` 分出,只加了文档)。从它开新分支,例如 `claude/task-49-view-other-chart`;不直接推 `main`,用户没说就不开 PR
- 每片一个提交,标题 `<type>(<scope>): TASK-49.N <标题>`,正文三段分别以 `Why:` / `What:` / `Impact:` 开头
- 新 `.swift` 文件(测试也算)在 `project.pbxproj` 登记 4 处,24 位 ID 用 `AA49` 开头(目前没人用);照 `BirthEditJournal.swift` 和 `Shared/BirthEditFlowTests.swift` 的写法
- 不加第三方依赖;不写空 `catch`,出错要么处理要么往上抛
- 新增的函数参数都带默认值,现有测试一条不改就应该全过;要改现有用例,先在实施记录里说明理由

## 附:代码锚点(`92d6307`)

App 文件在 `ios/QiCompass/QiCompass/` 下,测试在 `ios/Tests/` 下。

| 文件 | 位置(行号) |
|---|---|
| `Services/UserSnapshotLinkStore.swift` | latestLink() 103 · findAlias 198 · replaceLink 141 |
| `Services/ChartSnapshotStore.swift` | get(contentHash:) 117 · deleteIfUnreferenced 156 · birthRequest 190 · decodeResponse 214 · archivedDisplayRequest 329 |
| `Services/ChartReplacementService.swift` | replaceLocally 54 · 名单 remap 73 · 删旧解读 77 |
| `Services/DeepAnalysisOrchestrator.swift` | runCalculation(会建 link) 47 · runAddHourRecalculation(不建 link) 101 |
| `Services/EntitlementRebindService.swift` | affectedByChartChange 125 · applyLocalHashes 339 |
| `Services/BirthEditJournal.swift` | PendingBirthEdit 9 |
| `Services/DailyReadCounter.swift` | globalDaily 37 |
| `App/AppEnvironment.swift` | init 51 |
| `App/RootTabView.swift` | rootTabs 79 · ChainDoneToast 挂载 121 · hasSeenOnboarding 判断 143 |
| `Shared/ChainDoneToast.swift` | ChainDoneToast 13 |
| `Features/DeepAnalysis/DeepAnalysisHomeView.swift` | 盖住状态栏的底色 98 · QueuedChapterHintToast 783 |
| `Features/DeepAnalysis/DeepAnalysisView.swift` | 出口 1 onRecalculateChart 71 · onPurchaseSuccess 106 · primaryChartReplaced 132 · onChange(vm?.state) 200 · resolveArchivedChart 218 · openAddHourSheet 306 · 兜底表单 340 · 出口 2 backToForm 377 · 出口 3 无请求记录 406 · 出口 4 onBack 418 · errorView 按钮 460 |
| `Features/DeepAnalysis/DeepAnalysisViewModel.swift` | alias 159 · validateForm 683 · buildRequest 739 · loadArchivedChart 914 · 换盘清洗条件 920 · reset 2527 · hasDeepEntitlement 2578 |
| `Features/DeepAnalysis/BirthFormView.swift` | 参数 20 · aliasRow 153 |
| `Features/DeepAnalysis/AddHourSheet.swift` | displayAlias 92 · make 116 · replaceLocally 调用 222 · 标题 340 |
| `Features/DailyFortune/DailyFortuneView.swift` | primaryChartReplaced 51 · .task 66 · resolveCurrentChart 107 · .failed 重试 192 · openAddHourSheet 221 · refreshAfterAddHour 245 |
| `Features/DailyFortune/DailyFortuneViewModel.swift` | 三个任务 93 · pipelineGeneration 145 · onAppear 232 · generateInterpretation 299 · load 531 · runFullPipeline 552 |
| `Features/Profile/ProfileView.swift` | 命主块 271 · PrimaryProfileInfo 418 · profileModel 463 · addHourRow 486 · editBirthRow 517 · entitlementsSection 546 · purchaseRow 564 · fallbackBirthDate(for:) 637 · openAddHourSheet 1013 · openEditBirthSheet 1031 · 450 毫秒等待 1051 · saveAlias 1067 · resetAllData 1388 · hasSeenOnboarding = false 1425 |
| `Features/Profile/AliasEditView.swift` | AliasEditView 7 |
| `Features/Profile/EditBirthViewModel.swift` | BirthEditCompletion.finish 29 · oldAlias 78 · make 158 · seed 220 · submit 295 · confirmReplacement 408 · cancelConfirmation 449 · resumePending 567 · postReplaced 668 |
| `Features/Profile/EditBirthSheet.swift` | BirthFormView 21 · RebindConfirmSheet 46 · header 65 |
| `Shared/RebindConfirmSheet.swift` | 主按钮 35 · header 69 · purchasesSection 84 · rulesSection 123 |
| `Shared/RebindConfirmationModel.swift` | purchases 52 · commitAttempted 59 |
| `Features/Compatibility/CompatibilityViewModel.swift` | loadArchivedCharts(最新 link = 我) 388 · clampedPartnerAlias 2503 |
| `Features/Compatibility/CompatibilityView.swift` | primaryChartReplaced 101 |
| `Features/Compatibility/PartnerBirthForm.swift` | 边输边截 117 |
| `Features/Paywall/PaywallView.swift` | freeChaptersHint 140 |
| `Features/Paywall/PaywallViewModel.swift` | init 219 |
| `Tests/Shared/BirthEditFlowTests.swift` | setUp 27 · makeVM 95 |
| `Tests/Shared/ChartReplacementTests.swift` | 无 link 用例 128 |
| `Tests/Shared/ChartReplacementTestDoubles.swift` | StubReplacementReporting 10 |
| `Tests/DailyFortune/DailyFortuneHourUnknownGateTests.swift` | 加载整页的用例 354 |
| `Shared/InkKit.swift` | InkOptionChip 574 |

---

# 实施记录(2027-01-01)

分支 `task49-view-other-chart`(自 `claude/birthdate-modification-limit-m41hno` 的 `65626cea` 开出;未合 main、未开 PR)。六片六个提交,每片编译通过、全量测试全绿,再经双 review(Three Check × code-review-expert 交替到收敛)后提交;最后过一遍总 review。端:iOS,后端 / 服务器 / prompt / 合盘 / 改绑规则一字未动。

| 片 | 提交 | iOS 全量 | 双 review |
|---|---|---|---|
| 49.1 存储与判断 | `be2bcd39` | 1178 → 1205 | 1 轮收敛,零必改;采纳 2 条提示(`ChartReplacementService` 头注补 3b、名字表 decode 失败日志只记错误类型——`[String:String]` 的 DecodingError 路径会带出完整 64 位 hash) |
| 49.2 三页改用判定 + 顶上一行 + 换回 | `71090864` | → 1220 | 3 轮:Three Check 5 修 5 / code-review-expert 4 条 P3 修 1。**抓到的真问题**:深度页收到 `viewedChartChanged` 只改名也重跑 `loadArchivedChart` → hydrate + 自动续链(改个称呼会让命书在后台接着写、扣次数),改成先 resolve 比 hash |
| 49.3 「看别人的盘」弹层 | `809cfb9d` | → 1229 | 2 轮:Three Check 3 修 3(全在测试:补权益断言、补真的重试路径、去多余 `try`)/ code-review-expert 0 |
| 49.4 更正出生信息 | `75f66088` | → 1236 | 2 轮:Three Check 3 修 3 / code-review-expert 1 P2 记走查项。**抓到的真问题**:「不是填错」后 450ms 等待窗口里确认框已收起、表单仍可点「保存并重排」→ 孤儿盘;加 `isClosing` 冻结表单(CTA / 取消 / 下滑 / 再提交)修掉;重放路径补「不发 `primaryChartReplaced`」断言 |
| 49.5 已购归属 + 付费墙一行 | `f1233978` | → 1241 | 3 轮:Three Check 1 修 1 / code-review-expert 1 修 1。**抓到的真问题**:归属行「换过去」写记录失败时 catch 只记日志仍切页,改成失败不切 |
| 49.6 收尾 | 本提交 | — | 总 review |

`tools/check.py` 每片 PASS(rule-version / songti / pbxproj / sku-sync / commit-format);`build_songti_fonts.py --verify` 两条腿全覆盖(新文案全部走 xcstrings,简体 GBK / 繁体 Big5 本就在子集里,没有重建字体);`check_sku_sync.py` PASS(49.5 动了 `PaywallViewModel`)。

## 总 review(2027-01-01)

双 review 循环 2 轮收敛(Three Check → code-review-expert 交替):六条问题逐条核实——三条红线成立(`runCalculation` / `replaceLocally(alias:)` / `displayAlias` 三个建 link 口子都不会作用到别人的盘;今日页 `refresh()` 直连管线有世代号、`handleRetryDue` 与 `checkBusinessDateChanged` 都要求 `.ready`,`resetForChartChange` 后不会再写旧盘;更正别人的盘 `finish(isViewedOther:)` 与重放路径都不发 `primaryChartReplaced`、不上报),`viewedChartChanged` 自清再发一次即收敛、补时辰的「通知 + onDismiss」双重 resolve 同 hash 幂等,任务书 §1.1–1.9 文案尺寸与 §49.1–49.5 测试清单全部有实现 / 用例。变异验证 12 处(取消三个任务 / `isOnScreen` 守卫 / 只改名不重载 / `titleAlias` 不进 `displayAlias` / `deleteIfUnreferenced` 两道引用 / `runCalculation` 换 `runAddHourRecalculation` / `finish` 的 `isViewedOther` / `remapRoster`……)全部变红;**三处现有用例锁不住的接线补了用例**(+3):`replaceLocally` 里的 `PurchasedChartNames.copyName`(`testReplaceLocallyCopiesPurchasedNameToNewHash`)、`purchaseOwner` 的 link 先于名字表(`testPurchaseOwnChartLinkWinsOverARecordedName`)、`EditBirthViewModel.make(viewedAlias:)` 在盘带老安装存量 link 时仍强制 `oldAlias` 为 nil(`testCorrectingAnotherPerson_OldAliasStaysNilEvenWithALegacyLink`)。生产代码零改动;iOS 全量 1241 → 1244 全绿。

过程备注:`-only-testing` 带多个标识符时 xcodebuild 偶发漏跑 `ViewOtherChartFlowTests`(定向总数 118 而不是 127,xcresult 里只剩四个 suite;同样的命令重跑一次就在)——定向跑完要按 xcresult 核对五个 suite 都在,总数对不上就重跑。

## 与任务书不一致的地方(都有理由,review 时已逐条核对)

1. **顶上一行用 `.safeAreaInset(edge: .top)`,不是任务书写的 `ZStack { 底色; VStack { 顶上一行; content } }`**:`DeepAnalysisHomeView` 有一条「盖住状态栏的宣纸」overlay,在 VStack 里它会盖住上一行的兄弟;`safeAreaInset` 把那一行画在内容之上、内容从它下面开始,背景向上铺到状态栏,效果与任务书一致。没有那一行时布局一字不变。
2. **入口行右侧小字「先缩到 0.85,再不行换到第二行」**:SwiftUI 纯布局做不出两段(`ViewThatFits` 按理想宽度判断),实现为「放得下一行 / 放不下换行,不截断」+ `minimumScaleFactor(0.85)` 兜边缘。
3. **今日页顶上一行在 `.hourAmbiguousBlocked` 也显示**(深度页 dayAmbiguous 拦截页的对应态是 `.ready`,本来就显示):不显示就没有「换回」出口。
4. **`CurrentChartResolver` 依赖两个薄协议** `OwnLinkProviding` / `ArchivedChartProviding`(真实实现 = `UserSnapshotLinkStore` / `ChartSnapshotStore`):SwiftData 查询失败在内存容器里造不出来(实体不在 schema 里只返回空、不抛),要锁「查询出错原样上抛」只能靠替身;任务书写明结构「示意,以能编译为准」。
5. **测试注入口与静态函数**:`DeepAnalysisView.init(vm:)`(默认 nil,行为不变)、`backToOwnOrForm(vm:currentChart:)`、`ProfileView.primaryInfo(...)` / `purchaseOwner(...)` / `purchaseOwnerAction(...)`——XCTest 里拿不到 SwiftUI 文本的无障碍标签,页面内容靠注入 VM 的状态 / 请求 payload / 静态函数断言,不做像素或标签断言。
6. **49.5 第 4 条「归属行可点」做了**:`.own` 看别人时 = 换回我的盘;`.named` 名字和盘都在本机、且不是正在看的那张 → 换过去并跳深度页;`.dated` / `.missing` 不可点(没有名字,换过去顶上那行没法称呼)。用户不要就删 `purchaseOwnerAction` 的 `.switchTo` 分支。
7. **`resolveCurrentChart()` 没有自己的盘那一支也调 `resetForChartChange()`** 再置 `.chartMissing`(原代码只置状态):顺带取消旧盘在飞的任务。
8. 「修改出生信息」入口行沿用现有 key(任务书 1.9 明说),只有弹层标题变成「更正出生信息」。

## 已知行为(§4 原文保留;下面是实施中新发现的)

- **一次性 `DeepAnalysisViewModel` 的重试观察者**(既有、非本任务引入):「看别人的盘」表单、`EditBirthViewModel.make` 的表单都在 `init` 注册 `.deepModule` 重试观察者,其 `handleRetryDue` 在 `state ≠ .ready` 时会 `GenerationRetryScheduler.shared.clear(.deepModule)`——65 分钟到期通知若恰在这样的弹层打开期间触发,深度页真 VM 刚顺延的下一轮重试会被清掉。窄窗口;修法在 `DeepAnalysisViewModel.handleRetryDue`(只在该 VM 持有排程时才 clear),建议另开任务。
- **重置命盘后权益本地副本仍在而盘已删**:「已购」归属显示「不在这台手机上:重新填一次出生信息就能看」——字面正确(重填同样出生信息 hash 相同、权益自动匹配),不加兜底。
- **「我的」页首帧**:`current` 在 onAppear 刷新前为 nil,身份块走 link 路径(自己的盘),看别人时下一帧内切到别人——是否可见闪一帧,留真机走查。
- 任务书 §5 提到的「重置命盘后欢迎页要重启才出现」没有验证、不在本任务;49.2 只修了深度页停在旧盘的问题。
- 新增 xcstrings key 追加在文件末尾(文本手术,不做 JSON 重写):文件本就没按 key 排序(相邻两项逆序:任务前 122 处,追加后 136 处),Xcode 下次保存会重排,无功能影响。

## 合入主线时的 reconcile(2027-01-02)

推远端前把 `origin/main`(上架前改动 `2f6a1e1f`「第伍、陆章不再向用户提问」)合进来:`DeepUserInputPersistence` 整个已删——`replaceLocally` 里 M4 / M5 输入 remap 那一行随之去掉,`remapRoster: false` 只剩「跳过合盘名单」一层语义,任务书 49.1「M4 / M5 输入照旧跟随」作废;`ViewedChartTests` 对应用例改名为 `…KeepsRosterAndViewedStillFollows`。xcstrings 由 git 三方自动合并(校验:26 个 TASK-49 key 齐全、改值 intact、远端删掉的 key 不在)。

## 留给真机走查(§6.2 之外新增)

- 「不是填错」后立刻点取消 / 下滑:应全部无响应,450ms 后自动开「看别人的盘」(视图层冻结单测覆盖不到)。
- 今日页头部彩色光晕被顶上一行遮挡处有无硬边;375pt 小屏第一屏(§6.2 第 11 条)。
- 「怎么称呼」行两个小胶囊的间距(10;性别 chip 是 12 / 14),以目验为准。
- 归属行「换过去」后深度页阅读页关闭 / 付费墙关闭的时序;`.medium` 付费墙下归属行的实际观感(布局测试已量:标题区变高、超出 .medium 仍在滚动区)。
- Debug 包深度页多一条导航栏,顶上一行位置以 Release 包为准(§6.2 第 10 条)。
