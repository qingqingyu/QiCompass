# TASK-43 问事聊天页:字号封顶、header 压成两行、失败气泡可重试且不进上文

> **改号说明(2026-12-21,实施方)**:本任务书原编号 TASK-42。与同日合入 main 的官网任务「TASK-42 官网标题 / 描述只写已上线内容」撞号,按 2026-12-17 两份 TASK-39 撞号时 TASK-39→TASK-40 的先例顺延为 **TASK-43**(已在 main 的任务保号);正文与子任务号随之改为 43.x,代码提交信息里的「TASK-42.1 / 42.2」即本任务的 43.1 / 43.2。

> 来源:用户 2026-12-19 真机截图(问事聊天页,暗色)反馈「字太大、header 太高」。review 方查代码后的结论与改法,用户 2026-12-20 同意按此出任务书。
>
> **分工**:本任务由实施方写代码,写完交回 review 方审。

**优先级**:App 上线前做完。

**平台**:iOS,需要 macOS + Xcode。在 Linux 上只能写代码、不能验收,不要标记完成。

**主文件**:`ios/QiCompass/QiCompass/Features/DailyFortune/DailyAskView.swift`(`DailyAskModel` 约 67 行起,`DailyAskChatView` 约 657 行起)。

---

## 查到的原因(review 方,2026-12-19)

1. **字大的主因是系统「文字大小」设置,不是代码里的字号**。代码里聊天页标题 17pt(`header`)、气泡正文 16pt(`bubble`)、余额 10.5pt。按截图里固定 30pt 的 ✕ 圆钮换算,标题实际约 23pt、正文约 20pt(放大约 1.3 倍),而「剩余 3 问」「戊辰日 · 伤官」仍是约 10.5pt。原因:`BaziFont.body` / `display` 用 `.custom(name, size:)` 加载打包宋体,**会跟随 Dynamic Type 放大**;`.system(size:)` 写死的 sans 小字**不放大**。结果是宋体大了、小字没动,比例失调。全仓目前没有任何 `dynamicTypeSize` 封顶。
2. **header 高**:标题(放大后)+ 干支副题 + 余额副题共三行,上下 padding 10 / 14。
3. **失败气泡会被当成 AI 回答送回服务端**:`send(_:)`(约 338 行)用 `messages` 组 `history`,失败气泡 `askReplyFailed`(「这一条没能作答，稍后再试。」)是普通 `.ai` 消息,下一问会把它作为上文发给模型;它还会经 `persistAITurn` 落进会话记录,重开会话后同样进上文。
4. **失败气泡没有重试入口**:用户只能重新打字;非 503 / 429 的失败连自动重试也没有。

## 本任务书定的实现口径(review 方定,不是用户拍板)

实施中发现某条不妥,停下来写进实施记录,不要自行改口径。

1. **聊天页 Dynamic Type 封顶到 `.large`(系统默认档)**:在 `DailyAskChatView` 根视图加 `.dynamicTypeSize(...DynamicTypeSize.large)`。效果:系统调大字号时,聊天页按设计字号显示,不再放大;调小时照常变小。**只改聊天页**,今日页等其他页面不在本任务(今日页正在 TASK-41 改版,避免冲突;是否全 App 封顶由用户另行决定)。代价:调大字号的用户在聊天页得不到放大,写进 DESIGN.md。
2. **header 压成两行**:第一行标题;第二行 =「戊辰日 · 伤官 · 剩余 3 问」。余额不能被截断——用 `HStack(spacing: 0)`,干支段 `lineLimit(1)` 可截断,「 · 剩余 N 问」段 `.fixedSize()` + 较高 `layoutPriority`;余额 nil / 0 / 只读线时不显示该段(沿用现在的显示条件)。两段同为 sans 11、inkMuted、tracking 1。header padding 改为上 8 / 下 10。
3. **AI 气泡去掉「问事」小标**(`bubble` 里 `.ai` 分支的 `L10n.DailyFortune.askTitle` 那一行)。`askTitle` 若还有别处使用就保留键,不删。
4. **输入框提示语改短**:`dailyfortune.ask.inputPlaceholder` 改为 zh「说你的事」/ zh-hant「說你的事」/ en「Ask about your day」。
5. **失败气泡改成「失败态消息」**:
   - `Message` 增加 `isFailure: Bool`(默认 false)。通用失败分支(`performReply` 的 else 分支)追加的气泡标 `isFailure = true`。
   - **失败气泡不进上文**:组 `history` 时过滤掉 `isFailure` 的消息。被失败的那条用户问题保留在上文里(用户确实问过)。
   - **失败气泡不落盘**:通用失败分支不再调用 `persistAITurn(L10n.DailyFortune.askReplyFailed)`。重开会话时只看到那条没有回答的问题,这是如实呈现。出生信息缺料气泡(`askReplyBirthUnavailable`)与 402 购买卡片**不在本条范围**,保持现状。
   - 已落盘的旧失败文本(开发数据)不做迁移;App 未上线,不为它写兼容代码。
6. **失败气泡带「重试」**:只在**最后一条**消息是失败气泡、且没有作答在飞时显示。点击 = 用当初的问题与当初的 history 重发(与 65 分钟到期重发同一个执行体 `performReply`,不得复制粘贴一份);重发前移除这条失败气泡;重发成功后清掉自动重试档案(沿用 `clearAskRetry`)。余额为 0 时走现有 0 余额闸(不出网、置购买卡片)。样式:气泡下方一行 sans 12、inkMuted 的「重试」文字按钮,命中区 ≥ 44pt。新 L10n 键 `dailyfortune.ask.retry`:zh「重试」/ zh-hant「重試」/ en「Retry」。
7. 失败文案不改(「这一条没能作答，稍后再试。」),是否扣次数以服务端返回的余额为准,客户端不自行声明。

### 不做

- 不改后端、不改问事 prompt、不改扣次 / 退次逻辑。
- 不改气泡与标题的设计字号(16 / 17 不动,问题在口径 1 已解决)。
- 不查「为什么问事一直失败」——那是运行环境问题,另行排查(见文末)。
- 不改抽屉、购买卡片、今日页问事窄条。

---

## 0. 规则

- 每个子任务单独一个 commit,commit 正文按 `CLAUDE.md` 写 Why / What / Impact。
- 动 UI 前先读 `DESIGN.md`。
- 新增 / 修改含中文的界面词条后跑 `python3 tools/build_songti_fonts.py --verify`。
- 提交前跑 `python3 tools/check.py`,不能有 FAIL 或 NOT-RUN。
- `QiCompassTests` 全量跑,全绿才算完成。
- 不新建 .swift 文件(避免 pbxproj 四处登记);测试加进现有的 `ios/Tests/DailyFortune/DailyAskTests.swift`。
- 停止条件:发现要改后端、要加新依赖、要改 SwiftData 模型字段,或口径 1–7 与代码现状冲突,停下来写进实施记录。
- 做完把本文件改名为 `TASK-43-ask-chat-polish.done.md`,文末补「实施记录」,并在 `docs/tasks/README-2026-11-27.md` 末尾加一节 TASK-43 的状态表。

---

## 43.1 字号封顶 + header 两行 + 去小标 + 提示语

按口径 1–4 改。DESIGN.md Decisions Log 加 2026-12-20 一条:问事聊天页 Dynamic Type 封顶 `.large`(理由:打包宋体随 Dynamic Type 放大而 sans chrome 不放大,比例失调;代价如口径 1);header 两行;AI 气泡去小标。

**验收**:

- 系统「文字大小」调到最大档与默认档各截一张聊天页,两张的标题、气泡正文字号相同。
- 默认档下 header 两行,含余额;EN 下干支段过长时截断的是干支段,余额完整。
- 往日只读线、余额 nil 时第二行只有干支段。

## 43.2 失败气泡:不进上文、不落盘、可重试

按口径 5–7 改。

**验收**(`DailyAskTests` 新增,用假 answerer 控制成功 / 失败):

- 第一问失败 → 第二问发出时,answerer 收到的 history 不含失败文案,含第一条用户问题。
- 失败后会话记录(persistence)里没有失败文案那一轮。
- 最后一条是失败气泡时 `canRetry` 为真;再追加任何消息、或作答在飞时为假。
- 重试:answerer 收到的问题与 history 与第一次相同;失败气泡被移除;成功后流里是「问题 → 回答」。
- 重试再失败:流里仍只有一个失败气泡(不叠加)。
- 余额 0 时重试不出网,置购买卡片态。
- 402 与出生信息缺料两条分支行为不变(已有用例全绿)。

---

## 交回 review 时要附

1. commit 列表。
2. `python3 tools/check.py` 完整输出、`QiCompassTests` 用例数与结果。
3. 截图(deviceScale 2):暗色 zh 默认字号 / 最大字号各一张;亮色 EN 一张;失败气泡带「重试」一张;往日只读线 header 一张。
4. 实施记录:与本任务书的偏离、未处理项。

---

## 另行排查(不在本任务)

截图里两条问事都失败了。客户端失败的原始错误打在日志 `op=dailyAsk.reply failed ... error=...`;真机连 Xcode 看控制台即可知道是网络不通、后端未起、503 / 429 还是别的。

## 实施记录(2026-12-21)

实施方按本任务书执行,**口径 1–7 全部照办**;与任务书不一致、或任务书没写到而由实施方定的,单列在「偏离与实施方自定项」。工作分支 `task42`(基于 main `3b9a5ec`);任务书本身自远端分支 `claude/trusting-euler-m27zkw` 的 `c81aba7` cherry-pick 而来(保留 review 方的作者与提交)。

### 提交

| 子任务 | commit | 内容 |
|---|---|---|
| 任务书 | `56a3a34` | review 方的任务书(原编号 TASK-42,自远端分支 cherry-pick;正文未改) |
| 43.1 | `faf2a99` | `DailyAskChatView` 根视图 `.dynamicTypeSize(...DynamicTypeSize.large)`;header 第二行改「干支段(可截断)· 余额段(fixedSize + layoutPriority,不截断)」,两段 sans 11 / inkMuted / tracking 1,上下 padding 10 / 14 → 8 / 10;AI 气泡去 `askTitle` 小标行;`dailyfortune.ask.inputPlaceholder` 三语改短;DESIGN.md Decisions Log 2026-12-20 一行 |
| 43.2 | `cc84832` | `Message.isFailure`;`performReply` 通用失败分支追加的气泡标失败态、不再 `persistAITurn`;对话上文收口成 `conversationHistory`(排除开场白与失败态消息,截末 20 轮,send 与重试共用);`retryableFailureID` / `canRetry` / `retryLastFailure()`(与 65 分钟到期重发同一个执行体 `performReply`);失败气泡下「重试」文字按钮;新键 `dailyfortune.ask.retry`;`DailyAskTests` +7 例 |
| 双 review 修复 | `49c3474` | three-check + code-review-expert 3 轮收敛后的修复,清单见「双 review 修复」 |
| 收口 | 本提交 | 任务书改名 `.done.md`、本记录、`README-2026-11-27.md` 状态表、验收截图入 `docs/design-ref/ask-chat/shots/` |
| 并入 origin/main + 改号 | 本合并提交 | 推远端前发现 origin/main 已有另一个 TASK-42(官网标题 / 描述),本任务改号 TASK-43;README 保留两节;合并后全量复跑 1098/1098,见「改号与并入 origin/main」 |

### 验收证据

**测试**

- `DailyAskTests`:35 例 → **44 例**(43.2 新增 7 例:不进上文 / 不落盘与重开 / `canRetry` 三态 / 往日只读线不可重试 / 重试复用问题与上文并清自动重试档案 / 重试再失败不叠加 / 余额 0 不出网;双 review 补 2 例:重试遇 402 / 重试遇 503)。既有用例 `test多会话_既有线追问与失败气泡_同口径落盘` 断言的正是「失败气泡入库」,与口径 5 相反——断言随口径改为不入库,用例改名 `test多会话_既有线追问与402_同口径落盘_失败气泡不入库`。
- 全量:`QiCompassTests` **1098 条全绿**(双 review 修复提交 `49c3474` 上跑;专用模拟器 QiCompass-task42-a7c3 = iPhone 16 Pro / iOS 18.3,`xcodebuild test -parallel-testing-enabled NO`,225s)。main `3b9a5ec` 为 1089,本任务净增 9。并入 origin/main 并改号后的最终树上复跑:仍 **1098 条全绿**(225s),问事相关三类 74/74。
- `python3 tools/check.py`(分支全部改动,基准 main):rule-version / songti / pbxproj(无新增 .swift)/ commit-format 四项 PASS;两项 MANUAL——ios-tests 即上面的全量,songti-manual 见下一条。
- 字体:新增的中文词条字(说 / 說 / 试 / 試)由 `build_songti_fonts.py --verify` 核对在两份宋体子集的硬性字符集内(PASS)。Swift 文件里新增的 CJK(注释与日志文案,共 425 字)逐字核对:全部在 `QiSongti-Regular.otf` 的 cmap 内;`QiSongtiTC-Regular.otf` 缺其中 94 个简体字——与既有注释同况(TW 源字体无简体字形,建子集时本就并入不了),全量重建不会改变两份产物。源字体不在本机,全量重建未跑(同 TASK-41)。

**43.1 验收**(截图见下一节)

- 系统字号最大档 vs 默认档:把模拟器的系统「文字大小」真调到最大档(`simctl ui … content_size accessibility-extra-extra-extra-large`)与默认档各截一组,**五张 zh 截图两组逐字节相同**(`cmp` 核对);`01` / `02` 即其中一对。另一组对照:同一行宋体 17pt 在最大档下未封顶高 192pt、封顶后 78.7pt——封顶确实生效,不是字号本来就不变。
- 默认档 header 两行含余额(`01`);EN 下干支段过长时截的是干支段、余额完整(`03`:「Wu-Chen day · Hurting… · 3 questions left」)。
- 往日只读线第二行只有干支段(`05` / `05b`)。
- 封顶不外溢到购买墙 sheet:用探针实测(见「偏离」1)。

**43.2 验收**(对应任务书七条,`DailyAskTests`)

| 任务书验收 | 用例 |
|---|---|
| 第一问失败 → 第二问的上文不含失败文案、含第一条用户问题 | `test失败气泡_不进对话上文_被失败的问题保留` |
| 失败后会话记录里没有失败文案那一轮 | `test失败气泡_不落盘_重开只见未答的问题`(并锁「已落盘的旧失败文本不迁移」)、`test多会话_既有线追问与402_同口径落盘_失败气泡不入库` |
| 末条是失败气泡时 `canRetry` 为真;追加消息 / 作答在飞时为假 | `test重试_canRetry_末条失败气泡才为真`(另:`test重试_往日只读线不可重试`) |
| 重试:问题与 history 与第一次相同;失败气泡被移除;成功后流为「问题 → 回答」 | `test重试_复用当初的问题与上文_成功后流为问答_清档案`(并锁成功清自动重试档案) |
| 重试再失败只有一个失败气泡 | `test重试_再失败_不叠加失败气泡` |
| 余额 0 时重试不出网、置购买卡片态 | `test重试_余额0_不出网_置购买卡片_气泡保留` |
| 402 与出生信息缺料分支行为不变 | 既有用例全绿;另补 `test重试_遇402_…` / `test重试_遇503_…` 锁「重试 × 这两个分支」 |

**截图**(`docs/design-ref/ask-chat/shots/`,deviceScale 2,393×852pt;测试宿主离屏渲染——临时 XCTest 里 `UIHostingController` + `drawHierarchy`,跑完即删、不进仓库;zh / EN 各跑一次测试进程,`xcodebuild -testLanguage en -testRegion en_US` 切宿主语言;暗色由 hosting window 的 `overrideUserInterfaceStyle` 给。在 `cc84832` 上出图;双 review 修复 `49c3474` 对视图只改了注释、对模型只改了 helper 内部,画面不变,未重出)

| 清单项 | 文件 | 看到的 |
|---|---|---|
| 暗色 zh · 系统默认字号 | `01-dark-zh-system-default-size.png` | 顶栏两行:会话标题 /「戊辰日 · 伤官 · 剩余 3 问」;AI 气泡无「问事」小标;输入框占位「说你的事」 |
| 暗色 zh · 系统最大字号 | `02-dark-zh-system-max-size.png` | 与 `01` 逐字节相同 |
| 亮色 EN | `03-light-en.png` | 「Wu-Chen day · Hurting… · 3 questions left」——截干支段,余额完整;占位「Ask about your day」 |
| 失败气泡带「重试」(亮 / 暗) | `04-light-zh-retry.png` / `04b-dark-zh-retry.png` | 气泡下一行 sans 12 inkMuted「重试」 |
| 往日只读线 header | `05-light-zh-readonly-header.png` / `05b-light-en-readonly-header.png` | 第二行只有「丁卯日 · 食神」,无余额段;底部为只读提示条 |

截图里两处不是版式问题:①宿主窗口没有状态栏内容与 tab 栏,顶上空出约 54pt 安全区;②短对话靠底对齐(`defaultScrollAnchor(.bottom)`),上方留白属常态。EN 截图里的会话内容是夹具:开场白与界面文案随宿主语言切到 EN,问答正文与落盘的副题(「丁卯日 · 食神」是记录定版值)仍是中文。

### 改号与并入 origin/main(2026-12-21,推远端前)

推远端前 fetch 发现 origin/main 在本分支合并之后被推进 2 个提交:review 方 2026-12-21 直接合入了另一个 **TASK-42**「官网标题 / 描述只写已上线内容」(`docs/tasks/TASK-42-site-copy-live-sections.md`),与本任务撞号。按 2026-12-17 两份 TASK-39 撞号时的处理(TASK-39→TASK-40):已在 main 的任务保号,本任务顺延为 **TASK-43**——任务书 `git mv` 为 `TASK-43-ask-chat-polish.done.md`,文首加改号说明,正文与子任务号 42.x 改为 43.x;`README-2026-11-27.md` 冲突按任务号顺序保留两节(先官网 TASK-42,后本任务);DESIGN.md 2026-12-20 一行与代码注释里的 `TASK-42` 同步改为 `TASK-43`(仅注释)。此前四个代码提交的信息里仍写「TASK-42.1 / 42.2」——未重写历史,即本任务的 43.1 / 43.2。合并后的树上问事相关三类 74/74、全量 1098/1098 复跑通过。

### 偏离与实施方自定项(请 review 方确认)

1. **封顶挂在根视图,与任务书一致;补了一条实测**:任务书口径 1 写「在根视图加」,实施时担心它会随环境漏进本页拉起的购买墙 sheet(付费墙本就不跟随系统字号,漏进去也看不出,但日后若让付费墙跟随会变成「从聊天页开被封顶、从别处开不被封顶」)。用临时 XCTest 探针把模拟器系统字号调到最大档实测:封顶挂在根视图、挂在内层内容、哪都不挂,sheet 内读到的都是系统档(`accessibility5`)——**sheet 的字号环境取系统设置,不继承呈现方**,按任务书原话挂根视图即可。真机未复核。
2. **`canRetry` 多一个条件 `!isReadOnly`**:任务书只写「最后一条是失败气泡、且没有作答在飞」。往日只读线的重发必被 `send` 同款只读闸拦下(跨午夜后旧线转只读即出现这种态),按本页「不可操作的信息不上屏」的既有口径不显示重试;有用例锁。
3. **重试的 0 余额分支**:置购买卡片态、失败气泡**保留**(买完余额回正,重试入口还在)、自动重试档案不动;不记 `askTrialExhausted` 分析事件(镜像 `handleRetryDue` 的既有口径——余额打空那一刻已记,重记会双计)。
4. **重试的上文按消息流重算,不另存档案**:失败气泡不进上文,且它后面一有追加就不再是可重试态,所以「问题之前、去掉失败气泡」的上文与当初逐字相同——send 与重试共用同一份 `conversationHistory`,不复制 65 分钟档案那套存储。有用例锁(问题与 history 与第一次逐字相同)。
5. **「重试」命中区的做法**:视觉一行 12pt 文字,`contentShape` 上下各外扩 15pt(行高约 14pt → 命中区约 44pt),与页头两枚圆钮同一种外扩手法;气泡与文字间距 6。
6. **既有用例断言随口径改**:见「验收证据 · 测试」第一条——不是口径冲突,是旧断言写的正是被本任务推翻的行为。
7. **重试在飞期间**复用既有的作答在飞呈现(三点气泡 +「思考中 · 约需 1 分钟」),没有为重试另做等待态。

### 双 review 修复(2026-12-21;43.2 提交之后,单独提交 `49c3474`)

three-check + code-review-expert 交替审查,3 轮收敛(第 3 轮两个 skill 都是 0 问题);Three Check 累计 6 处、code-review-expert 1 处,均未改口径 1–7,无两个 skill 互相矛盾的发现:

- **上文 helper 去掉静默回落**:初版 `conversationHistory(before: UUID?)` 在 boundary 找不到时会静默改用全量上文——那会把失败的问题本身重复注入而不报错。改为 `conversationHistory(upTo: Int?)`,开场白排除 + 失败态过滤 + 截末 20 轮收成一条链 `prefix(end ?? count).dropFirst().filter.suffix(20)`,调用方只传上界。
- **重试入口与下标**:`guard canRetry` 即知失败气泡是末条,下标直接取 `count - 1`,用 `lastIndex` 一次拿到问题下标(不再按 UUID 回查两次)。行为不变。
- **补「重试 × 402 / 503」两例**:任务书验收第 7 条只覆盖首发路径;重试特有的前置动作(先移除气泡)与这两个分支的组合此前没用例——402:气泡已移除、卡片即回应、流尾回到问题、无重试入口、清档案;503:只补回一条、在飞期间入口关闭、上文与当初相同、登记 65 分钟兜底。
- 注释按现状改写五处(`canRetry` 的消费方、`lastFailedQuestion` 档案理由里「失败气泡会被重复注入」已不成立、`performReply` 三个入口、`.dynamicTypeSize` 查因补「中文 UI 下」限定与 EN 固定字号的说明);DESIGN.md 同一行同步补 EN 说明。

### 观察项(未改,请 review 方知悉)

- **0 余额时「重试」按钮与购买卡片并存**:口径 6 要求 0 余额「走现有 0 余额闸」,按钮必须可点才触发得了;首次点击有可见反馈(卡片出现),其后重复点击只是重复置位 + 一条 notice 日志。
- **重开会话后,那条没有回答的问题没有重试入口**:失败态不落盘(口径 5)→ 重开的流尾是普通用户问题,用户需重新输入;65 分钟兜底档案是会话作用域(纯内存),新模型没有档案。口径的直接推论。
- **65 分钟到期重发成功后,原失败气泡仍留在流中间**([问, 失败气泡, 回答]):既有行为,有既有用例锁定 count == 4;现在它既是不可重试的失败态消息、又不在落盘记录里——会话内可见、重开不可见。要不要在重发成功时顺手移除,任务书没说,未动。
- **重试 = 一次新的 `reply` 请求**:不带幂等键;503 后「手动重试」与「65 分钟自动重发」可能各发一次(既有自动重发机制如此;是否扣次以服务端返回的余额为准,口径 7)。
- `Message.isFailure` 是布尔标志(口径 5 规定):类型上「.user + isFailure」可表示,当前唯一写入点是 `.ai + isFailure: true`。
- EN 只读提示条在 393pt 下两行截断(「…start a new thread to kee…」):既有文案,不在本任务范围(截图 `05b` 可见)。
- 真机未复核:全部验收在模拟器(iPhone 16 Pro / iOS 18.3)上做;封顶与 sheet 的结论、重试按钮命中区建议真机过一眼。

### 未处理项

- 无。全量字体重建未能在本机执行(源字体缺失),见「验收证据 · 字体」;预期产物字节不变。
