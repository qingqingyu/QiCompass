# TASK-42 问事聊天页:字号封顶、header 压成两行、失败气泡可重试且不进上文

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
- 做完把本文件改名为 `TASK-42-ask-chat-polish.done.md`,文末补「实施记录」,并在 `docs/tasks/README-2026-11-27.md` 末尾加一节 TASK-42 的状态表。

---

## 42.1 字号封顶 + header 两行 + 去小标 + 提示语

按口径 1–4 改。DESIGN.md Decisions Log 加 2026-12-20 一条:问事聊天页 Dynamic Type 封顶 `.large`(理由:打包宋体随 Dynamic Type 放大而 sans chrome 不放大,比例失调;代价如口径 1);header 两行;AI 气泡去小标。

**验收**:

- 系统「文字大小」调到最大档与默认档各截一张聊天页,两张的标题、气泡正文字号相同。
- 默认档下 header 两行,含余额;EN 下干支段过长时截断的是干支段,余额完整。
- 往日只读线、余额 nil 时第二行只有干支段。

## 42.2 失败气泡:不进上文、不落盘、可重试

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
