# TASK-41 今日页改版:去掉五行能量场,改成五行细条,解读提到第一屏

> 来源:用户 2026-12-19 对今日页三张真机截图不满意,要求去掉「五行力量 · 能量场」的圆圈。HTML 原型由 review 方写好,用户看过后拍板「就按 HTML 来改」。
>
> **设计稿**:`docs/design-ref/today-v2/today-redesign.html`(用浏览器打开,手机框可以滚动,右侧有改动说明)。
>
> **分工**:本任务由实施方写代码,写完交回 review 方审。

**优先级**:App 上线前做完(今日页会出现在 App Store 截图和推广视频里)。

**平台**:iOS,需要 macOS + Xcode。在 Linux 上只能写代码、不能验收,不要标记完成。

---

## 拍板记录(2026-12-19,用户)

| 编号 | 决定 |
|---|---|
| 1 | 去掉五行能量场(气泡圆圈),改成五行纯色细条 |
| 2 | 按 `today-v2/today-redesign.html` 的结构与视觉改今日页 |

## 本任务书定的实现口径(review 方定,不是用户拍板)

实施中发现某条不妥,停下来写进实施记录,不要自行改口径。

1. **HTML 是结构和比例的事实源,色值、字体、字号以现有代码 token 为准**。HTML 里的纸色 `#E7E2D5` 只是原型用色,今日 tab 仍用现有的 `todayPaper`(亮色 `#FAF8F2`、暗色夜宣纸);字体走 `BaziFont`,颜色走 `BaziTheme` / 现有五行色(`TodayDuelSection.elementColor` 的同一来源)。
2. **新页面顺序**(自上而下):头部(日期 + chips,不动)→ AI 解读(主句 + 事业 / 关系 / 精力三行 + 收尾句)→ **五行细条(新)** → **今日信号(合并后)** → 十二时辰谱 → 宜 / 忌 / 明日三栏 → 页脚免责 → (时辰未知盘)补时辰静默行。
3. **跟 HTML 不同、保留现状的三处**(有意为之,不算偏离):
   - 「今日解读」小标保留在主句**上方**(HTML 写在下方)。理由:推演中 / 失败 / 达限等状态也要显示这个小标,放上方各状态一致。
   - 收尾句(短墨横 + 宋体 20,如「量力而行，顺势而为。」)**保留**,位置仍在三行之后。HTML 为了简化没画。
   - 页脚免责声明「解读仅供参照」**保留**。
4. **数字对开(「100 / 0」两个大数字 + 今日最旺 / 今日最弱)整块删除**,不挪到别处。它的信息由五行细条的数字 + 一句总结替代。
5. **最旺 / 最弱有并列时全部列出**:截图那天土、金都是 0,总结写「水最旺，土、金最弱。」,不能只写「金最弱」(HTML 原型这里写得不准,以本条为准)。最旺并列同理。并列内部按木火土金水的显示序排。
6. **细条长度 = 值 / 100**,夹到 0…1。后端 `compute_day_element_strength` 已经把最高项归一到 100(见 `backend/app/engine/daily_fortune.py`),客户端不再做二次归一。值为 0 的行不画填充,只留空轨道,五行字用 `inkMutedSecondary`。
7. **喜 / 忌小标**只在 `day_signal` 命中该五行时出现:↓ = 「忌」朱红(`cinnabar`),↑ = 「喜」墨青(`jade`)。`day_signal` 空(时辰未知 / 从格 / 无交集)→ 整列都不标,不编喜忌。EN 用 `Unfav.` / `Fav.`(与现在气泡的 `tagText` 同口径),小标列宽按语言给(zh 族 18pt,EN 44pt 左右,以不截断为准)。
8. **两处今日信号合成一处**:删掉解读区里的「今日信号 火↓ 木↓」行(`DailyInterpretationSection.signalRow`),把下面的信号双栏(`TodaySignalColumnsSection`)改成 HTML 里的单行形态。合并后的信号区**不再依赖 AI 解读状态**——推演中、失败降级时也显示(它本来就是确定性数据)。
9. 十二时辰谱改**两行**(上地支、下十神短词),当前时辰两行都用朱红 + semibold,去掉「◂」。EN 维持现在的单行拼音,不加第二行。
10. **不新建 .swift 文件**:新视图和纯逻辑都写进现有的 `TodayVizSections.swift`,避免 pbxproj 四处登记。

### 不做

- 不改后端、不改 prompt、不改 `day_element_strength` / `day_signal` 的口径。
- 不改头部(日期 / chips)、宜忌明日三栏、问事窄条、tab 栏。
- 不改其他三个 tab。
- 不改今日 tab 的纸色 token。

---

## 0. 规则

- 每个子任务单独一个 commit,commit 正文按 `CLAUDE.md` 写 Why / What / Impact。
- 动 UI 前先读 `DESIGN.md`(今日页相关段落与 Decisions Log 2026-10-25、2026-11-21 两条)。
- 新增含中文的界面词条后跑 `python3 tools/build_songti_fonts.py --verify`,缺字就按 `CLAUDE.md` 的字体链重建。
- 提交前跑 `python3 tools/check.py`,不能有 FAIL 或 NOT-RUN。
- `QiCompassTests` 全量跑,全绿才算完成。
- 停止条件:发现要改后端字段、要加新依赖、要新建 .swift 文件,或口径 1–10 与代码现状冲突,停下来写进实施记录,不要自行扩大范围。
- 做完把本文件改名为 `TASK-41-today-page-redesign.done.md`,文末补「实施记录」(每个子任务的验收证据、与任务书的偏离、未处理项),并在 `docs/tasks/README-2026-11-27.md` 末尾加一节 TASK-41 的状态表。

---

## 41.1 五行细条替换数字对开与气泡场

**现状**(`ios/QiCompass/QiCompass/Features/DailyFortune/`):

- `DailyFortuneMainView.swift` 约 293–317 行:`TodayStrengthDuel.make` 非 nil 时渲染 `TodayDuelSection`(两个 64pt 大数字)+ `TodayBubbleFieldSection`(五枚 RadialGradient 淡染圆)。
- `TodayVizSections.swift`:`TodayStrengthDuel`(make / tag / subnote)、`TodayDuelSection`、`TodayBubbleLayout`、`TodayBubble`、`TodayBubbleFieldSection`。
- L10n:`DailyFortune.fieldTitle`(五行力量 · 能量场)/ `fieldLegend`(圆 = 力量)/ `fieldCaption`(五枚色圆浮在纸上…)。
- 测试:`ios/Tests/DailyFortune/TodayVizLayoutTests.swift` 的 TodayStrengthDuel / TodayBubbleLayout 两组。

**改法**:

1. 在 `TodayVizSections.swift` 新增纯逻辑 `TodayElementBars`(internal,供测试):
   - `make(strength:daySignal:) -> TodayElementBars?`:行按 `TodayElementRank.ranked` 排序;guard 条件沿用 `TodayStrengthDuel.make`(有效键 < 2 / 最高值 ≤ 0 / 全相等 → nil,整块隐藏)。
   - 每行:五行、值、`fraction`(口径 6)、`signal`("up" / "down" / nil,口径 7)。
   - `summary(language:)`:口径 5。zh「水最旺，土、金最弱。」;zh-hant 同字(「最旺 / 最弱」繁简同形,五行字走 `BaziTerms.display`);EN「Strongest: Water · Weakest: Earth, Metal」。
   - `headerNote(dayRelation:language:)`:右上小注「比肩主事」,即现在 `TodayStrengthDuel.subnote` 匹配不上干支字时的那一支(zh / zh-hant「{十神}主事」,EN「{relation} presides」)。
2. 新增视图 `TodayElementBarsSection`,按 HTML `.wx` 段:
   - 标题行:左「今日五行」(新 L10n 键 `dailyfortune.bars.title`,zh「今日五行」/ zh-hant「今日五行」/ en「Today's elements」;sans 13 medium、inkMuted、tracking 1.5 仅 zh 族,与其他小标同款),右 `headerNote`(12、inkMutedSecondary)。
   - 五行:每行高 28;列 = 五行字(宋体 16,五行色;值 0 用 inkMutedSecondary)| 轨道(高 3,底 ink @ 7%,纯色填充五行色,**不用渐变、不加阴影**)| 数值(SF tabular-nums 13;第一行 ink semibold,其余 inkMuted)| 喜忌小标(11,口径 7)。列间距 10。
   - 总结行:12、inkMuted,上距 8。
   - 无障碍:整块一个元素,朗读「水 100、木 50 忌、火 50 忌、土 0、金 0;水最旺,土、金最弱」这一类(三语)。
3. `DailyFortuneMainView` 用 `TodayElementBarsSection` 替换 Duel + Bubble 两块;位置按口径 2(在解读区之后)。
4. 删除不再使用的:`TodayDuelSection`、`TodayBubbleLayout`、`TodayBubble`、`TodayBubbleFieldSection`、`TodayStrengthDuel.tag`,以及 `fieldTitle` / `fieldLegend` / `fieldCaption` 三个 L10n 键(`L10n.swift` + `Localizable.xcstrings` 三语)。`TodayStrengthDuel` 其余部分若无调用方也删;`TodayDuelSection.elementColor` 有别处在用(信号区),挪到 `TodayElementBars` 或独立的 `enum` 里,调用方同步改。删之前 `grep -rn` 全仓确认(`DailyImageHeroSection.swift` 顶部注释提到过这些类型,注释同步改)。

**验收**:

- `TodayVizLayoutTests`:删掉 Bubble / Duel 的旧用例;新增 `TodayElementBars` 用例——排序与并列序、fraction 夹取(-5 / 0 / 50 / 100 / 1000)、guard 三种 nil、喜忌映射(up / down / 未命中)、总结三语 × 并列(单个最弱 / 两个并列最弱 / 两个并列最旺)、headerNote 三语。
- 截图那天的数据(水 100、木 50、火 50、土 0、金 0,day_signal = 火↓ 木↓)渲染结果与 HTML 一致(总结按口径 5 写「土、金最弱」)。

## 41.2 解读区提到第一屏

**改法**:

- `DailyFortuneMainView` 按口径 2 重排。解读区上距:头部之后 32(原来接在气泡场后是 40);五行细条上距 28;信号区上距 26;后面各块上距不变。
- 各块 `inkIn` 延迟按新顺序重排(0 / .08 / .12 / .16 / .18 / .20 / .22),保持依次入场。
- 解读区内部除口径 8 删掉的信号行外不动(小标、主句 24、三行 17、收尾句 20 都不变)。

**验收**:iPhone 15 / 16 尺寸真机或模拟器,首屏不滚动能看到日期、chips、主句和事业 / 关系 / 精力三行(解读成功态)。iPhone SE(第 3 代)尺寸至少能看到主句。

## 41.3 今日信号合成一处

**现状**:同一份 `day_signal` 现在显示两次——解读区里的 `signalRow`(「今日信号 火↓ 木↓」)和下面的 `TodaySignalColumnsSection`(「↓ 丁火 / ↓ 卯木 + 精力折损快,日程留白。」)。

**改法**:

1. 从 `DailyInterpretationSection` 删除 `signalRow`、`uniqueElements`,以及只为它存在的参数 `dayElements` / `daySignal` / `signalNote`;调用方同步。
2. 把 `TodaySignalColumnsSection` 改写为 `TodaySignalSection`(按 HTML `.signal` 段),与解读区三行同构的「标签列 + 值列」:
   - 标签列:沿用 `L10n.DailyFortune.insightSignal`(「今日信号」,已有三语,不新增键;HTML 写的「信号」以这里为准),宽度沿用解读区 `labelColumnWidth` 的口径(zh 58 / EN 92)。
   - 值列第一行:逐条「丁火↓ 卯木↓」(干支字用 `TodayPillarChar.match`,匹配不上只显五行;EN 用 `romanizedHyphen` + 五行英文名,如「Ding Fire ↓」);↑ 在前 ↓ 在后;sans 13 semibold;↑ 墨青、↓ 朱红。每条无障碍朗读沿用现在的「喜用 火 / 忌神 木」。
   - 值列第二行起:每个出现过的方向一句 `TodaySignalAdvice.text`(↑ 一句、↓ 一句,只有一个方向就一句),宋体 15、ink、行距 6。
   - `day_signal` 空但 `dayElements` 在:第一行只显流日五行(去重、ink、不标箭头),第二行显 `signalNote`(MainView 现有的计算属性,非 nil 才显;12、inkMuted)。
   - `dayElements` nil 且 `day_signal` 空(老后端 / 老快照):整块不渲染。
3. MainView 的渲染条件从「`daySignal` 非空」改为「`daySignal` 非空 **或** `dayElements` 非 nil」。

**验收**:新增纯函数测试——条目文本(干支字匹配 / 不匹配 / EN)、↑↓ 排序、建议句按方向去重、空信号 + 有注释 / 无注释、两者都缺时返回不渲染。

## 41.4 十二时辰谱改两行

**改法**:`TodayHourLineSection.cell` 改为 `VStack(spacing: 3)`:上地支(12)、下十神短词(10、inkMutedSecondary);当前时辰两行都朱红 semibold,去掉「◂」。EN 不变(单行拼音)。上下 1pt ink 线、无障碍文本不变。

**验收**:zh / zh-hant 两行对齐不换行;iPhone SE 宽度下 12 格不截断(现有 `minimumScaleFactor(0.7)` 可保留);EN 与现在一致。

## 41.5 DESIGN.md 同步

- Decisions Log 加 2026-12-19 一条:去掉数字对开与气泡场(修订 2026-11-21),五行改纯色细条(回到 2026-10-25 五行条方向,纯色无渐变);解读区挪到头部之后;两处信号合并;时辰谱两行。事实源指向 `docs/design-ref/today-v2/today-redesign.html` 与本任务书。
- 今日页结构说明段落同步新顺序。气泡场的 RadialGradient 随代码删除,若 DESIGN.md 有为它写的渐变例外说明,一并收回。
- `DailyFortuneMainView.swift` 顶部文档注释的布局描述同步改。

---

## 交回 review 时要附

1. commit 列表(每个子任务一个)。
2. `python3 tools/check.py` 完整输出、`QiCompassTests` 用例数与结果(基线见 TASK-40:1073)。
3. 截图(deviceScale 2):
   - 亮色 zh:首屏 + 滚到底各一张(截图那天的数据,或任一天 `day_signal` 有 ↓ 的数据);
   - 暗色 zh:首屏一张;
   - zh-hant、EN:各一张五行细条 + 信号区;
   - 时辰未知盘:五行细条 + 信号区(无喜忌小标、显降级注释);
   - AI 解读失败降级态:首屏一张(确认信号区仍在);
   - iPhone SE 尺寸:首屏一张。
4. 实施记录:与本任务书的偏离、未处理项。

---

## 实施记录(2026-12-19 ~ 12-20)

实施方按本任务书执行,**口径 1–10 全部照办**;与任务书不一致、或任务书没写到而由实施方定的,单列在「偏离与实施方自定项」。工作分支 `claude/trusting-euler-m27zkw`,开工前与 41.5 前各合入一次 main(`94a8d53`、`e119c2e`,均无冲突)。

### 提交

| 子任务 | commit | 内容 |
|---|---|---|
| 41.1 | `399e4e8` | `TodayElementBars`(纯逻辑)+ `TodayElementBarsSection`;删 `TodayStrengthDuel` / `TodayDuelSection` / `TodayBubbleLayout` / `TodayBubble` / `TodayBubbleFieldSection`;L10n 删 `fieldTitle` / `fieldLegend` / `fieldCaption`,增 `dailyfortune.bars.title`;`DailyImageHeroSection.swift` 两处注释同步;`TodayVizLayoutTests` 删 Duel / Bubble 8 例、增 7 例 |
| 41.1 修复 | `e2aae09` | EN 五行字列宽 44 → 60(截图实测「Water / Wood」被截断,见偏离 1) |
| 41.2 | `c5e1aba` | 新顺序;解读区上距 40 → 32、五行细条 28、信号区 32 → 26;inkIn 延迟 0 / .08 / .12 / .16 / .18 / .20 / .22;`DailyFortuneMainView` 顶部文档注释与头部区注释同步 |
| 41.3 | `48cfe8c` | `TodaySignalModel`(纯逻辑)+ `TodaySignalSection` 取代 `TodaySignalColumnsSection`;解读区删 `signalRow` / `uniqueElements` 与 `dayElements` / `daySignal` / `signalNote` 三个参数;`labelColumnWidth` 提成 static 两区共用;`TodayVizLayoutTests` 增 4 例 |
| 41.4 | `d9c4978` | 时辰谱 cell 改两行(上地支 12 / 下十神短词 10),当前时辰两行朱红 semibold、去「◂」,EN 单行不变 |
| 41.5 | `ca60c11` | DESIGN.md Decisions Log 2026-12-19 b + §Layout 今日页结构说明 |
| 收口 | `985fed0` | 任务书改名 `.done.md`、本记录、`README-2026-11-27.md` 状态表、验收截图入 `docs/design-ref/today-v2/shots/` |

### 验收证据

**测试**

- `TodayVizLayoutTests`:改版前 11 例 → 14 例(Duel 5 + Bubble 3 删除;新增 TodayElementBars 7 例——行序与并列序 / fraction 夹取 / guard 三种 nil / 喜忌映射 / 总结三语 × 并列 / headerNote 三语 / a11y 朗读;TodaySignalModel 4 例——条目文本与排序 / 建议句按方向去重 / 空信号降级与都缺不渲染 / 标签列宽两区同源;原 3 例保留)。
- 全量:`QiCompassTests` **1084 条全绿**(iPhone 16 Pro / iOS 18.3 模拟器,`xcodebuild test -parallel-testing-enabled NO`,224s)。较任务书写的基线 1073 多 11:本任务净增 3,其余来自同期合入 main 的 iOS 修复。
- `python3 tools/check.py`(五个子任务提交后跑):backend-tests 1881 passed、rule-version PASS、songti PASS、pbxproj PASS(无新增 .swift 文件)、commit-format PASS;两项 MANUAL——ios-tests 即上面的全量,songti-manual 见下一条。
- 字体:新增的中文 Swift 字面量只有「喜 / 忌 / 主事 / 最旺 / 最弱」,逐字核对都在 `QiSongti-Regular.otf` 与 `QiSongtiTC-Regular.otf` 的 cmap 内。全量重建 `tools/build_songti_fonts.py` 没跑成——源字体不在本机(`/private/tmp/s1b-fonts` 已清,脚本 FAIL 退出);字集没有新字符,字体文件不需要变化。

**截图**(`docs/design-ref/today-v2/shots/`,deviceScale 2;测试宿主离屏渲染——临时 XCTest 里 `UIHostingController` + `drawHierarchy`,跑完即删、不进仓库;三语各跑一次测试进程,`xcodebuild -testLanguage` 切宿主语言。**2026-12-20 双 review 后整套重出**:信号区标签改基线对齐之后初版图已不反映真实渲染;整页图直接宿主 `DailyFortuneMainView`(成功态正文取比肩引擎模板、主句按 v6 两短句形态),裁切图单独宿主五行细条 + 信号 + 时辰谱三块)

| 清单项 | 文件 | 看到的 |
|---|---|---|
| 亮色 zh 首屏 | `01-firstscreen-light-zh.png` | 日期、chips、主句、事业 / 关系 / 精力三行、收尾句、五行细条;今日信号首行贴 852pt 屏底(建议句在屏外) |
| 亮色 zh 滚到底 | `02-bottom-light-zh.png` | 五行细条、信号(标签与首行基线对齐)、时辰谱两行(当前时辰「丑 / 财」朱红)、宜 / 忌 / 明日三栏、页脚 |
| 暗色 zh 首屏 | `03-firstscreen-dark-zh.png` | 夜宣纸底,细条与数值可读 |
| zh-hant 五行 + 信号 | `04-bars-signal-hours-zh-hant.png` | 「今日信號」「丁火↓ 卯木↓」,时辰短词繁体(殺 / 傷) |
| EN 五行 + 信号 | `04-bars-signal-hours-en.png` | 「Today's elements」「Companion presides」「Strongest: Water · Weakest: Earth, Metal」,时辰谱单行拼音 |
| 时辰未知盘 | `05-bars-signal-hour-unknown-zh.png` | 无喜忌小标;信号区「火 木」+「喜忌待补时辰，暂不标方向」 |
| AI 解读失败降级态首屏 | `06-firstscreen-degraded-zh.png` | 引擎模板正文(单行主句)+ 降级小注;五行细条与信号区照常显示 |
| iPhone SE 首屏 | `07-firstscreen-iphone-se-zh.png`(375×667) | 主句与三行都可见 |
| 补充:SE 宽度的五行 + 信号 + 时辰谱 | `08-se-width-bars-signal-hours-zh.png` / `-en.png` | 12 格两行不截断 |

截图那天的数据(水 100 / 木 50 / 火 50 / 土 0 / 金 0,day_signal = 火↓ 木↓)渲染结果与 HTML 一致,总结按口径 5 写「水最旺，土、金最弱。」。

截图里三处不是版式问题:①宿主窗口没有状态栏内容与 tab 栏,「滚到底」那张的问事窄条因此压在页脚免责上(真机上窄条在 tab 栏上方);②整页图保留了宿主视图的 54pt 顶部安全区(iPhone 16 Pro 模拟器,状态栏位,无内容),页面内容因此比初版截图整体低约 35pt;③重出时间在 2026-12-20 01:0x(业务日 20 日),日期头显示 20、时辰谱当前标记落在「丑」。

**首屏范围提示(请 review 方知悉,非验收缺口)**:没有 tab 栏的 852pt 宿主里今日信号首行已贴屏底;真机(灵动岛 / 刘海机型状态栏约 44–59pt + tab 栏连同底部安全区约 80pt)首屏大约到五行细条最后一行为止,总结句(约 790pt 处)落在 tab 栏之下,今日信号区更要上滑才进入视野。任务书 41.2 的首屏验收(日期 / chips / 主句 / 三行;SE 至少主句)不受影响。HTML 原型也是如此:按其 CSS 推算,五行细条止于约 700px、今日信号 726–777px、时辰谱 807–864px,而问事条固定在 696–748px、tab 栏 758–822px——原型首屏可见部分同样到五行细条为止,信号与时辰谱压在问事条 / tab 栏之下。

### 偏离与实施方自定项(请 review 方确认)

1. **EN 五行字列宽 60**(`e2aae09`):任务书没给 EN 的五行字列宽(HTML 首列 22px 只够一个汉字)。初版按估算给 44,EN 截图里「Water」「Wood」被截成「Wat…」「Wo…」,改为 60;喜忌小标列 EN 给 44。
2. **喜 / 忌小标 EN 文案**:按任务书正文写「Fav.」/「Unfav.」。任务书同句括注「与现在气泡的 `tagText` 同口径」,而原气泡是「Favorable」/「Unfav.」——两处不一致,以任务书给出的词为准。
3. **信号条目同方向内不重排**:口径只要求「↑ 在前 ↓ 在后」,同一方向内保持 `day_signal` 给的顺序。EN 干支字匹配不上时写「Earth ↓」(箭头前留空格,与「Ding Fire ↓」一致)。
4. **时辰谱**:两行后块上下 padding 维持 12(HTML 是 11),任务书没要求改;十神短词查不到时以空格占位,12 格保持等高。
5. **标签列宽的实现位置**:`labelColumnWidth` 从解读区私有属性提成 `DailyInterpretationSection.labelColumnWidth(for:)`(internal static),信号区复用同一来源;解读区自身行为不变。
6. **逐提交的验证范围**:每个子任务提交前只跑受影响的测试类(`TodayVizLayoutTests`、`DailyImageHeroCopyTests`)与编译;全量 `QiCompassTests` 与 `check.py` 在五个子任务全部提交后跑一次(结果见上)。


### 双 review 修复(2026-12-20;收口提交之后,单独提交)

three-check + code-review-expert 交替审查后的修复,均未改口径 1–10:

- **信号区标签改与值列首行基线对齐**(41.3 的视觉修订,请 review 方确认):初版 `HStack(alignment: .top)` + 标签 `.padding(.top, 4)` 是 HTML `.signal .label{padding-top:4px}` 的字面搬运;HTML 首行是 15px / 1.7 行盒(文字被行高推下,标签与首行墨迹顶只差 ≈1px),SwiftUI 首行是独立 HStack 自然行高,字面搬 4pt 后标签比首行**低 4pt**(初版截图 `01` / `04` 像素实测:标签墨迹顶比首行低 8px @2x)。改为 `HStack(alignment: .firstTextBaseline)`、去掉上距,与解读区三行领域行同一种对齐(任务书 41.3「与解读区三行同构」)。
- **验收截图 10 张整套重出**:初版图是标签改对齐之前渲染的,已不反映真实渲染;重出后 zh / zh-hant / EN 三语的标签与首行墨迹顶 / 庘认同(像素实测),其余版式与初版一致。重出办法同初版(临时 XCTest 离屏渲染,跑完即删);整页图这次保留了宿主的 54pt 顶部安全区,画面说明与「首屏范围提示」见上方截图一节。
- 注释失真 / 过时六处:`TodayElementBars.elementColor` 与 `DailyImageHeroSection.swift` 顶部注释原写「细条 / 今日信号共用(五行取色)」——今日信号区按方向取 jade / cinnabar,不取五行色;`DailyImageHeroSection.swift` 农历行的「signalRow 标签 0.85 先例」引用已删除的 `signalRow`;同文件顶部「气泡场试点验收后决定(光晕)回退或删除」的前提已到(试点 12-19 否决,光晕代码去留仍待拍板,注释如实写明);解读区收尾句注释「仍在信号行之后」、主视图「信号行整体隐藏」与 `MARK: - hero 小注` 在信号行移出后不再成立;`TodayVizLayoutTests` 文件头「dominant/borrow 语义在此延续钉死」——本类并无这两项用例(从 main 旧头注释带进来的),改为陈述实际被钉死的判定序。
- 命名 / 格式:`TodaySignalModel.advices` → `adviceLines`(advice 不可数,测试同步改名);五行细条数值列宽从裸字面量提成 `valueColumnWidth = 34`(同列其余列宽都是具名 static);`// MARK: - 今日信号(视图)` 前补空行(DailyFortune 目录里唯一一处 MARK 紧贴上一个 `}`)。
- 文档:DESIGN.md §Layout「口径见 Decisions Log 同日条」指明为 2026-12-19 b 条(同日另有「批」印退役一条);本记录提交表「收口」一行补上 commit 号;`README-2026-11-27.md` 状态表与本记录的截图一节随修复同步(重出后的画面说明、「首屏范围提示」)。
- **review 循环范围外的注释残留(主 agent 提交时顺手改,仅注释)**:`APIClient.swift` mock 响应注释两处仍写「数字对开 + 气泡场」「今日信号行…隐藏路径」、`L10n.swift` 一处写「今日信号行标签」——按 41.1 第 4 步「注释同步改」的同一口径改成现状说法,无行为变化。
- 以上修复由主 agent 落在一个提交里(review 循环按约定只改工作树);提交后由主 agent 重跑全量 `QiCompassTests` 与 `check.py`,结果见本节末尾「复验」。

### 未处理项

- 全量字体重建未能在本机执行(源字体缺失),见「验收证据 · 字体」;需要时按 `tools/build_songti_fonts.py` 文件头说明下载源字体后重跑,预期产物字节不变。

**复验(修复后、提交前,同一工作树)**:`QiCompassTests` 1084 条全绿(iPhone 16 Pro / iOS 18.3,221s);`python3 tools/check.py` backend-tests 1881 passed、rule-version / songti / pbxproj / commit-format PASS,两项 MANUAL 同前(ios-tests 即全量;songti-manual 无新字)。
