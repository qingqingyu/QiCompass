# TASK-36 情人节合盘 App 端:合盘分享卡、发消息问 TA 时辰、两个埋点(+ 兑换码绑定验证)

> 2026-12-14 拍板(`docs/情人节合盘-plan.md` §3:D4 分享卡提前到 v1、D5 称呼默认不显示可打开、D6 新增两个埋点、D8 创作者只送兑换码)。
> iOS,需要 macOS + Xcode。**依赖 TASK-34**(付费墙那批改动先编译通过,再在同一基线上加功能)。和 TASK-35 改的文件不重叠,可以并行。
> 时间:目标随 v1.0 在 2027-01-11 前提审;赶不上就在 v1.0 过审后马上提 1.0.1。In-App Event(2/1–2/15)的活动内容就是 36.1 的限时落款,1.0.1 没能在 2/1 前上线就不提交 Event(计划 §1)。
> 36.1 / 36.2 / 36.3 为 P1;36.2b 等用户确认;36.4 只验证,不改代码。

## 背景

情人节合盘计划(`docs/情人节合盘-plan.md` §4 的 V1–V3、V7)里需要改 App 的部分。这次活动只验证一件事:合盘有没有人买。App 里只加三件小事,**不改 prompt、不改价格、不加付费内容**。

文案红线以计划 §5 为准,写任何新文案前先读:不打分;不说准 / 灵验 / 预测 / 转运 / 改命 / 化解 / 正缘 / 能不能在一起;不预设关系和性别(用「TA」);不制造紧迫感;不吓人。

## 36.1 合盘分享卡

### 入口

- 合盘结果页 `CompatibilityMainView`(某一对已算出)最底部,在 AI 解读段和翻译提示条之后,加一个次级按钮「分享合盘卡」。
- 样式用 `HourUnknownGateNotice` 里补时辰 CTA 那种 hairline capsule chip(浓墨字、细描边、无底色)。**不用朱红,不用 `PrimaryCTAButton` 的实底样式**:主行动仍是付费解锁。
- 只在两边日柱都读得到(`makeDualPillars()` 非 nil,且两边日柱的 `gan` / `ganElement` 都有值)时出现。读不到就不出现,不放占位,记一条日志。
- 点按时先记埋点 `share_card_tapped`(36.3),再打开预览 sheet。

### 预览 sheet

- 上面是卡片的缩略预览(同一个视图按比例缩小)。
- 中间是开关「卡上显示称呼」,**每次打开都默认关**,不记忆(D5)。对方没有用户自己填的称呼时,不显示这个开关(见下文「称呼」)。
- 下面是 `ShareLink`「分享」,分享渲染好的图片(SwiftUI `Image` 是 Transferable),带 `SharePreview`。
- 拨动开关后重新渲染图片。

### 卡面

- 9:16,画布 360×640pt,`ImageRenderer` 的 `scale = 3`,输出 1080×1920px。
- 强制亮色:`.environment(\.colorScheme, .light)`,背景显式铺 `BaziTheme.paper`。深色模式下分享出去的图也是宣纸底。

从上到下:

| 区 | 内容 | 来源 |
|---|---|---|
| 品牌 | 「KnowFate · 观命」/「KnowFate · 觀命」/「KnowFate」 | 与 `InfoPlist.xcstrings` 的 `CFBundleDisplayName` 一致 |
| 主视觉 | 墨圆 + 一枚「合」印 | `EnsoView(size:, animated: false)`、`SealStamp(character: "合", stampDelay: nil)`(`Shared/InkKit.swift`)。动画必须关:ImageRenderer 不保证跑 `onAppear` |
| 称呼(开关打开时) | 「我 · 阿杰」;en「Me · 阿杰」 | 见下文「称呼」 |
| 两人日主 | 「甲木 · 丁火」;en「Jia Wood · Ding Fire」 | 双盘表日柱的 `gan` + `ganElement`;五行词的取法与 `DayMasterRelationPhrase` 内的 `elemLabel` 相同;en 的干字用 `BaziTerms.romanizedHyphen`(EN 常驻可见位置零汉字,今日页 D4 先例) |
| 日主关系 | 方向短语「日主 甲木生丁火」+ 一句解释「一方的日主天然滋养另一方。」 | `DayMasterRelationPhrase.make(...)` 的 `text`;en 把罗马化后的干字作为 `ganA` / `ganB` 传入(该函数的类别只由五行 key 判定,干字只用于显示和日志)。解释取 `AssessmentCardGrid` 解释表里该关系值的条目 |
| 五行互补 | 「五行 · 互补佳」+ 解释「从喜忌来看，你们的五行正好补上彼此缺的那部分。」 | `qualitativeAssessment.fiveElements` + 同一张解释表 |
| 落款 | 平时「两个人的盘」;限时窗口见「落款时令表」 | 时令表 |
| 页脚 | 「不打分 · 只讲清楚」+ `knowfate.app` | 新词条;域名不进 xcstrings |

- **不含**:出生日期 / 时辰 / 地点、四柱、生肖、地支合冲、流年、解读正文、任何分数 / 百分比 / 星级、content_hash / compatibilityHash、兜底名(兜底名含出生日期)。
- **结果照实显示**:相克、互补较弱、信息不足都照实上卡,和结果页评估卡同一口径(合盘 D9)。
- **只上两句**:计划只定了日主关系和五行互补,生肖、地支两张评估卡不上卡。
- 字号、间距、落款是否竖排,按 DESIGN.md 自己定;做完三语真机截图给用户过目。建议落款用竖排 `VText` 放右下(品牌指纹之一),不强制。

### 回退规则

- `DayMasterRelationPhrase.make` 返回的 `text` 为 nil(一致性守卫没过):日主关系一行只显示后端标签(如「相生」)和该标签的解释,不猜方向。
- 解释表查不到(未知值):只显示值,不显示解释。和评估卡一致,不编。
- `fiveElements` 为空:五行区整块不显示,记日志。
- 渲染失败(`renderer.uiImage == nil`):sheet 里显示一行「合盘卡生成失败，请重试」,记日志,不静默。

### 称呼(D5)

- 只用**用户自己填的对方称呼**:
  - 临时对方用 `RosterEntry.temp` 的 alias;
  - 存档对方用该存档命盘的 link alias(`ArchivedChart.alias`)。
  - trim 后为空就当作没有称呼,开关不显示。
- **兜底名不上卡**:`L10n.CompatibilityPartner.fallbackName(...)` 里有出生日期,违反「不含生辰」。
- 自己一侧写「我」/「我」/「Me」:卡是用户发出去的,收卡人读到的「我」就是发卡人。**不要用**结果页的 `L10n.Compatibility.selfDisplay`(「你」),发给对方会读反。
- 称呼落库时已截到 20 字(`CompatibilityViewModel.clampedPartnerAlias`),卡上再加 `lineLimit(1)` 防溢出。

### 落款时令表

| 窗口(设备本地日历,首尾两天都算) | zh-Hans | zh-Hant | en |
|---|---|---|---|
| 平时 | 两个人的盘 | 兩個人的盤 | A chart for two |
| 2027-02-01 至 2027-02-15 | 二〇二七 · 情人节 | 新春 · 情人節 | Valentine's Day |

- 写成一张小表(开始日、结束日、三语文本),以后 520 / 七夕加一行就行。不要写成「今天是不是情人节」的 if。
- 繁中用「新春 · 情人節」是 D3(春节 2/6 叠加情人节)的决定;简中保持计划原文。
- 「现在」和日历要可注入(测试用),默认 `Date()` 和 `Calendar.current`。
- 卡面不出现阿拉伯数字(年份用「二〇二七」),测试要断言卡面文本不含 0–9。

### 实现

- **纯函数** `PairShareCardContent`,新文件 `Features/Compatibility/PairShareCardContent.swift`:
  - 输入:两边日干与五行 key、后端 `dayMasterRelation`、`fiveElements`、对方称呼(可空)、是否显示称呼、语言(`AppLanguage`)、now、calendar。
  - 输出:卡面每一行的字符串,可缺的行用 Optional。
  - **卡面上的所有文字都由它产出**,视图只排版,单测只测它。
- **视图** `PairShareCardView`(同目录新文件):只读 `PairShareCardContent` 的输出来排版。
- **预览 sheet** `PairShareSheet`(可以和视图放同一文件):持有开关状态,调用 `ImageRenderer`,放 `ShareLink`。`ImageRenderer` 只在主线程用,和 `Shared/TabIcons.swift:208` 的用法一样。
- **解释表**:把 `AssessmentCardGrid.explanation(for:)` 从 `private static` 改成 `static`(internal)给卡片复用。**不要复制这张表**。
- **语言**:界面语言只能经 `AppLanguage.current` 取(CLAUDE.md D9)。纯函数接收 language 参数方便测试,调用处传 `AppLanguage.current`。
- **字体**:沿用现有 `BaziFont`(QiSongti / QiSongtiTC),不加新字体。
- 不加依赖。新 `.swift` 文件在 `project.pbxproj` 登记 4 处。

### 三语文案(新增词条)

| 用途 | zh-Hans | zh-Hant | en |
|---|---|---|---|
| 入口按钮 | 分享合盘卡 | 分享合盤卡 | Share pair card |
| sheet 标题 | 合盘卡 | 合盤卡 | Pair card |
| 称呼开关 | 卡上显示称呼 | 卡上顯示稱呼 | Show names on the card |
| 分享按钮 | 分享 | 分享 | Share |
| 自己一侧 | 我 | 我 | Me |
| 五行区前缀 | 五行 | 五行 | Elements |
| 平时落款 | 两个人的盘 | 兩個人的盤 | A chart for two |
| 情人节落款 | 二〇二七 · 情人节 | 新春 · 情人節 | Valentine's Day |
| 页脚 | 不打分 · 只讲清楚 | 不打分 · 只講清楚 | No scores — just clarity |
| 渲染失败 | 合盘卡生成失败，请重试 | 合盤卡生成失敗，請重試 | Couldn't make the card. Please try again. |

加完词条跑 `python3 tools/build_songti_fonts.py --verify`;缺字就按 CLAUDE.md 的字体链重建。

### 范围文档同步

- `CLAUDE.md`「不做的事」里「命盘导出图片(v2+)」后补一句:合盘分享卡(只含日主关系与五行互补两句,不含生辰)按 2026-12-14 情人节 D4 提前到 v1,其他导出仍是 v2+。
- `DESIGN.md` 的 Decisions Log 末尾加一行:分享卡强制亮色宣纸底、一枚「合」印、次级 chip 入口、不含生辰与分数。2026-08-26「T3 签纸分享卡 backlog」那一行原文不改,在新行里注明「合盘卡已做,签纸卡仍在 backlog」。

## 36.2 发消息问 TA 时辰

### 规则

| 情况 | 现有表现 | 本任务 |
|---|---|---|
| 自己缺时辰(包括两边都缺) | 整个名单锁定,补时辰指向自己的盘 | 不变,不出现「问 TA」 |
| 对方(存档命盘)缺时辰,自己有 | 名单行标「不可合盘」,点行直达补时辰 sheet;跨启动恢复的对显示拦截卡 + 补时辰 | 加「发消息问 TA」 |
| 临时对方 | 表单必须填时刻,不存在缺时辰 | 不涉及(见 36.2b) |

「缺的是谁」写成纯函数,例如 `PairHourGap.resolve(selfHourUnknown:partnerHourUnknown:)`,返回 `.none` / `.selfMissing` / `.partnerMissing`。自己优先,与 `CompatibilityViewModel.addHourTargetHash(forBlockedPair:)` 的路由一致。单测覆盖四种组合。

### 放在哪

1. **补时辰 sheet**:`CompatibilityView.openAddHourSheet` 已经把目标分成 `.selfChart` 和 `.partnerChart(hash:)`。目标是对方的盘时,在 `AddHourSheet`(`Features/DeepAnalysis/AddHourSheet.swift`)的时刻选择下方加一行「不知道 TA 的时辰？发消息问 TA」(`ShareLink`)。
   - `AddHourSheet` 深度解析也在用,所以加一个可选参数,默认 nil = 不显示;深度解析的调用处不改。
2. **结果列表的拦截卡**:`PairSummaryCard` 的 `.hourUnknownBlocked` 布局里,缺的是对方时,在 `HourUnknownGateNotice` 下方加同一个 `ShareLink`,样式与补时辰 CTA 相同(hairline capsule)。
   - **不要改 `HourUnknownGateNotice` 本身**:它在付费墙、深度整拦页、合盘对卡、每日运势四处共用。

### 消息文本(不带链接)

| zh-Hans | zh-Hant | en |
|---|---|---|
| 我在用观命看我们俩的合盘，还差你的出生时辰。你知道自己几点出生吗？不确定可以问问家里人。 | 我在用觀命看我們倆的合盤，還差你的出生時辰。你知道自己幾點出生嗎？不確定可以問問家裡人。 | I'm using KnowFate to read our pair and still need your birth time. Do you know what time you were born? If not, your family might. |

- 按钮文字:「发消息问 TA」/「發訊息問 TA」/「Ask them」;sheet 里那一行:「不知道 TA 的时辰？发消息问 TA」/「不知道 TA 的時辰？發訊息問 TA」/「Don't know their birth time? Ask them」。
- 不带 App Store 链接:收消息的人不需要装 App,上架前也没有链接。
- 不记埋点:D6 只批了两个事件。

### 36.2b(可选,**等用户确认,默认不做**)

临时对方表单(`PartnerBirthForm`)的出生时刻行下面,加一行小字链接「不知道 TA 几点出生？发消息问问 TA」,发同一段消息。

情人节场景里这种情况可能更常见(对方多半是现场填的),但计划原文只写了「被拦的是对方时」,所以列为可选。用户确认前不做。

## 36.3 两个埋点(D6)

| 事件 | 参数 | 什么时候记 |
|---|---|---|
| `share_card_tapped` | `module=compat`(复用 `Analytics.Module`) | 点「分享合盘卡」入口时。`ShareLink` 拿不到是否真的发出,复盘时别当成发送量 |
| `partner_added` | `hour_known=true` / `false` | 见下 |

**`partner_added` 的触发点和计划原文有出入:**

- 计划写的是「对方加入名单时记一次」。但现有守卫(S11)不让缺时辰的存档命盘进名单,临时表单又必须填时刻。照原文实现,`hour_known=false` 永远不会出现,也就看不出缺时辰造成的流失。
- 所以这样记:
  - `true`:`addTempToRoster()` 成功,即新录入一个对方。修改已有的临时对方(编辑 / 改绑路径)不记。
  - `false`:在对象选择 sheet(`PartnerPickerSheet`)里点了缺时辰的存档命盘行,即 `onTap` 里 `row.isBlockedHour` 的分支。每点一次记一次,不去重,复盘时当「尝试次数」看。
  - 选已有时辰的存档命盘不记:存档行是「成员即勾选」,切换对象时会反复进出名单,记了就是重复计数。
- 已知盲区:不知道对方时辰、在临时表单里直接放弃的人,这个事件看不到。要量化就得再加事件,须用户拍板,不在本任务。

**实现:**

- `Services/Analytics.swift` 加两个函数:`shareCardTapped(module:)`、`partnerAdded(hourKnown:)`。参数仍只用 enum / 布尔,不传称呼、hash 或任何自由文本。
- 事件注释「2026-11-01 用户确认的 12 项」后面补一句「2026-12-14 情人节 D6 新增 2 项」。
- `ios/Tests/Shared/AnalyticsContractTests.swift`:事件名白名单加这两项;确认 `compat` 和布尔字面量已经在参数值白名单里(按现有代码应已在),不在就补。
- 事件表文档 `docs/tasks/TASK-06-telemetrydeck.done.md` 末尾追加一段「2026-12-14 新增」,写明两个事件和触发点。原表不改。

## 36.4 兑换码绑定验证(不改代码)

背景:创作者拿到的是苹果 Offer Code(消耗型,`docs/上架清单拍板-2026-10-28.md` #4)。兑换产生的交易没有 App 内的购买上下文,`PurchaseManager.handleRedeemContinuation` 的第 3 分支会**保留、不 finish**,等用户在对应模块的付费墙点「恢复购买」时绑到当前那一对(`restorePurchases(contentHash:module:)`)。代码不用改,但这条路要实测。

步骤:

1. 在 App Store Connect 给 `com.qicompass.compatibility.single` 建一枚 Offer Code。消耗型能不能建、沙盒或 TestFlight 能不能兑换,以苹果当时的文档为准;如果只能在正式环境兑换,就在上架后、发码给创作者前,用一枚自留的码实测。
2. 兑换 → 打开 App → 算一对合盘 → 点任一付费章打开付费墙 → 点「恢复购买」。
3. 预期:付费四章解锁并开始生成。换另一对再点「恢复购买」,不会再解锁(一枚码只绑一对)。
4. 结果不符:记下现象和日志回报。**不要改 `PurchaseManager`**,那是防漏单逻辑,改动要单独评审。

结果写进本文件的实施记录。另外把「兑换后怎么用」三步(算一对 → 打开付费墙 → 恢复购买)写进给创作者的说明(计划 V7)。

## 测试

- `PairShareCardContentTests`(新):
  - 3 种日主关系 × 4 种五行值 × 3 种语言;
  - 卡面所有文本不含 0–9,不含出生日期和兜底名;
  - 开关关时没有称呼;开时有「我 · {称呼}」;没有称呼时不提供开关;
  - 时令表边界:1/31 23:59 平时、2/1 00:00 情人节、2/15 23:59 情人节、2/16 00:00 平时;
  - 一致性守卫没过时回退后端标签。
- `PairHourGapTests`(新):四种组合。
- `AnalyticsContractTests`:新事件名。
- 合盘与补时辰相关的既有测试(含 `PaywallHourUnknownGateTests`)全过。

## 验收

- QiCompassTests 全过(数量 = TASK-34 跑出的基线 + 本任务新增)。
- 真机三语各截一张分享卡(平时落款),再用注入的 now(或把设备日期调到 2027-02-01)截一张情人节落款。截图存 `docs/design-ref/share-card/`,给用户过目。
- 真机:深色模式下分享出去的图仍是宣纸底;分享到「照片」和「信息」各试一次;称呼开关每次打开都是关。
- 真机:存档对方缺时辰时,补时辰 sheet 和拦截卡都出现「发消息问 TA」;自己缺时辰时不出现;深度解析的补时辰 sheet 不出现。
- TelemetryDeck testMode 能看到两个新事件,参数只有 `module` / `hour_known`。
- 36.4 的实测结果已记录。
- `build_songti_fonts.py --verify` PASS,`python3 tools/check.py` 无 FAIL。

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文;动 UI 前读 `DESIGN.md`;写文案前读 `docs/情人节合盘-plan.md` §5 红线
- 在独立分支开发(没有要求就用 `task-36-valentine-compat-app`),不直接提交 `main`,不改写历史
- commit 标题 `<type>(<scope>): TASK-36.N <标题>`,body 必须三段式 Why / What / Impact
- 错误显式传播:不写空 `catch`;渲染失败、数据读不到都要留日志再走缺省显示,不能静默吞
- **不改 prompt、不改后端**;不加依赖;不改 `PurchaseManager` 的购买 / 兑换 / 恢复逻辑;不给 SwiftData `@Model` 加字段
- 朱红只用于那一枚「合」印;不用渐变;卡片与按钮遵守 DESIGN.md 的 hairline / chip 规则
- `Localizable.xcstrings` 有一条既有重复键(「如有神助和倒霉透顶，差的不是运气」),只能按文本编辑,不能整个读成 JSON 再写回
- 新增 `.swift` 文件要在 `project.pbxproj` 登记 4 处,用一致的 24 位 ID
- 完成后在文末追加「# 实施记录」,文件改名为 `TASK-36-valentine-compat-app.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态
