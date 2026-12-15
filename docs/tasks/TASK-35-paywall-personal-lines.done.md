# TASK-35 付费墙 P2:每章露出个人化内容(+ 锁章优先、隐私政策链接)

> 2026-12-14 拍板(`docs/付费墙改版-plan.md` D1 = A+B,D5 = 赶 1/11 提审;赶不上进 1.0.1,**不为它推迟上架**)。
> iOS,需要 macOS + Xcode。**依赖 TASK-34**(同一批文件,先编译通过再改)。
> 35.1 / 35.2 为 P1;35.3 可选;35.4 等官网 `/privacy` 上线。

## 背景

外部意见:付费墙上六章的说明放在谁的命书里都一样,用户看不到自己会得到什么。原建议是「每章露一句付费章真实内容,其余打码」。

用户拍板的做法(D1 选 A+B):每章露出**已经存在的个人内容**(免费章已生成的结论 + 命盘里的确定性事实),再写清这一章交付什么。

**不做**:

- 买前先生成付费章开头、露一句其余遮住(D1 的 C 方案):每次展示付费墙都要花模型费用,还改变了免费 / 付费的分界。上线后有转化数据、确认付费墙是瓶颈时再议。
- 打码的假文字:暗示内容已经写好,不符合「专业不忽悠」。
- 五行计数(如「火 0」):会被读成「缺火」,和 M0「缺 / 藏 / 弱」的措辞纪律冲突。
- 盘里没有某类十神时写「你没有财星」之类的否定句。
- 任何买前还不存在的内容(付费章的结论、付费章的输出字段)。

## 35.1 深度付费墙

### 主线桥接(标题与章节清单之间,一处)

| 条件 | 显示 |
|---|---|
| M0 已生成且能取出结论句 | 「你的主线：{结论句}」+ 小字「后面陆章都接着这条主线写」 |
| M0 没有(没生成 / 失败 / 解析不出结论句) | 命盘事实一行:「日主 甲木 · 偏弱 · 喜 水 木」 |
| 从格(`day_master_strength == "special_pattern"`,喜忌为空) | 只显示日主和格局词,不写「喜」 |

- **结论句的取法和阅读页开篇完全一样**:`ChapterContent.parse(_, for: .m0)` 解析出的首节,`ChapterContentView.opensWithHeadline` 为真时取它的 `.headline`(即 M0 v13 的 `main_axis.headline`,阅读页那句 28pt 结论)。抽一个共享函数两处共用,**不要另写一套 JSON 解析**。
- 日主、旺衰、喜用神的显示词沿用主页 hero 与 `XijiCard` 现有的取法(`BaziTerms`),不另起一套。
- 时辰未知(日柱确定)的盘打开付费墙是拦截态,不显示清单,不用处理。

### 每章两行

章名下面原来是一行静态预告,改成两行:

- 第一行「据」:这一章真正会用到的个人内容。**只取该章 prompt 实际用到的输入**(已按 `backend/app/ai/prompts.py` 的 `REQUIRED_FIELDS` 核对),避免预告了正文不讲的东西。
- 第二行「交付」:这一章会给出什么(静态文案)。

| 付费章 | 模块与它的输入(`REQUIRED_FIELDS`) | 「据」(简中示例) | 「交付」 |
|---|---|---|---|
| 壹 高配 vs 低配 | `m2_high_low`:core_loop、innate、defensive | 据 · 天赋「{M1 innate[0].name}」/ 防御「{M1 defensive[0].name}」 | **新句**:同一套结构，用好和用坏的两种样子 |
| 贰 使用说明 | `m3_system`:main_axis、core_loop、innate、threshold | 据 · 主导十神 七杀 · 外部压力 | 沿用现有预告:怎样跑最顺，哪里会失灵 |
| 叁 精力曲线 | `m4_health`:innate、age、current_concern | 会先问你两件事：年龄、眼下最困扰的事 | 沿用现有预告:精力的起落与最佳回血法 |
| 肆 生财之道 | `m5_wealth`:innate、ideal_life_structure、assets_summary、preference | 会先问你两件事：资产 / 收入概况、风险偏好 | **新句**:稳健 / 平衡 / 进取三套做法 |
| 伍 升级路线 | `m6_dynamics`:core_loop、innate、defensive、threshold | 据 · 核心循环 {core_loop.from} → {core_loop.to} | 沿用现有预告:在哪儿使一分力，能得到三分的效果 |
| 陆 落地手册 | `m7_manual`:输入全部来自付费章 | 不显示(没有买前可用的个人内容) | 沿用现有预告:押注一件事，90天行动 |

各字段的来源与缺省:

- **M1 的 innate / defensive**:`moduleStates[.m1]` 为 `.ok` 时解析 M1 JSON(v7 输出:`innate[{name, behavior, evidence, energy}]`、`defensive[{name, looks_like, actual_cost, evidence}]`),各取第一项的 `name`。M1 没有、或两个 name 有一个取不到 → 这一章不显示「据」行。
- **主导十神**:取阅读页三栏十神同一来源——`ChapterContent` 产出的 `.layers`,role 为「主导」那一栏的 `names` 和 `termKeys`;短释用 `BaziTermNotes`(三语已有,如七杀 →「外部压力」)。阅读页只在三层全部识别为十神名时才产出 `.layers`,这里同一规则:产不出就不显示「据」行。并列最重时显示全部名字,用「、」连接。
- **核心循环**:M0 v13 `core_loop.from` / `core_loop.to`(都是十神名,阅读页「核心循环」节那行小字)。任一缺失 → 不显示「据」行。
- **M4 / M5 的两问**:静态文案,问题措辞与现有输入表单一致(`L10n.HealthForm` 的年龄与近况两问、`L10n.WealthForm` 的「资产 / 收入概况」「风险偏好」)。
- `moduleStates` 里的文本是用户当前语言的(切语言后 VM 会翻译,见 `TranslationFlowTests`);直接用,不自己判断语言。

### 实现

- 纯函数(暂名 `PaywallPersonalLines`):输入 = 命盘响应(`BaziResponse`)+ M0 / M1 的模块文本(可空);输出 = 桥接行 + 每个付费章的(据?, 交付)。不碰 SwiftData,不发请求。
- 弹出付费墙的 `DeepAnalysisView` 手里有 `DeepAnalysisViewModel.moduleStates` 和命盘响应,在构造 `PaywallViewModel` 时把算好的结果传进去(给 `PaywallViewModel.init` 加一个可空参数;不传时付费墙退回现在的静态预告,`PaywallLayoutTests` 等现有调用不用改)。
- **版式**:读 `DESIGN.md` 后定稿。建议:
  - 「据」行用宋体 12.5pt `ink`(这一行是个人内容,是主角)。
  - 「交付」行沿用现在预告行的 `BaziFont.caption(size: 11)` + `inkMuted`。
  - 桥接行:小标 11pt `inkMuted` + 结论句宋体 15pt `ink`,上下 hairline 分隔。
  - 不加卡片底,不用朱红。
- 清单变高后,按钮仍固定在底部(TASK-34 已做),`PaywallLayoutTests` 的「.medium 不裁切」不变量照常成立。

### 三语文案

新增词条进 `Localizable.xcstrings`(简中为源语言,三语齐全)。草稿如下,可微调,三语须同义:

| 用途 | 简中 | 繁中 | 英文 |
|---|---|---|---|
| 桥接 | 你的主线：%@ | 你的主線：%@ | Your through-line: %@ |
| 桥接小字 | 后面陆章都接着这条主线写 | 後面陸章都接著這條主線寫 | The next six chapters build on it |
| 命盘事实 | 日主 %1$@ · %2$@ · 喜 %3$@ | 日主 %1$@ · %2$@ · 喜 %3$@ | Day Master %1$@ · %2$@ · Favors %3$@ |
| 壹 据 | 据 · 天赋「%1$@」/ 防御「%2$@」 | 據 · 天賦「%1$@」/ 防禦「%2$@」 | From your talent “%1$@” and your defense “%2$@” |
| 贰 据 | 据 · 主导十神 %@ | 據 · 主導十神 %@ | Built on your dominant Ten God: %@ |
| 叁 据 | 会先问你两件事：年龄、眼下最困扰的事 | 會先問你兩件事：年齡、眼下最困擾的事 | Asks you two things first: your age and what's bothering you most |
| 肆 据 | 会先问你两件事：资产 / 收入概况、风险偏好 | 會先問你兩件事：資產 / 收入概況、風險偏好 | Asks you two things first: your assets and income, and your risk appetite |
| 伍 据 | 据 · 核心循环 %1$@ → %2$@ | 據 · 核心循環 %1$@ → %2$@ | Built on your core loop: %1$@ → %2$@ |
| 壹 交付(新) | 同一套结构，用好和用坏的两种样子 | 同一套結構，用好和用壞的兩種樣子 | The same structure, used well and used badly |
| 肆 交付(新) | 稳健 / 平衡 / 进取三套做法 | 穩健 / 平衡 / 進取三套做法 | Three plans: steady, balanced, bold |

- 「贰 据」的 `%@` 是「十神名 · 短释」,两部分都已是用户语言(短释取 `BaziTermNotes`)。
- 「命盘事实」的旺衰与喜用神用现有术语显示词;英文「Favors」如果与 App 现有英文喜用神标签不一致,改用现有标签。
- 新中文词条跑 `python3 tools/build_songti_fonts.py --verify`。

## 35.2 合盘付费墙

用两人的**确定性评估**(引擎结果,不依赖 AI 解读):

| 付费章 | 「据」 | 「交付」 |
|---|---|---|
| 壹 五行共振 | 五行互补的结论值 +「据」:如「据 · 五行互补：互补佳」 | 沿用现有预告:谁滋养谁，谁消耗谁 |
| 贰 合作事业 | 日主关系方向短语(复用 `DayMasterRelationPhrase`,如「甲木生丁火」);派生不出或与后端不一致时用后端标签(该类型已有的回退规则) | 沿用现有预告:共事契合与分工 |
| 叁 财运合拍 | 不显示 | 沿用现有预告:金钱观与共同财运 |
| 肆 流年同步 | 快照里实际的三个年份,如「据 · 2027–2029 三年」 | 沿用现有预告:未来三年的同频窗口 |

- 数据来源:`CompatibilityView` 弹付费墙时,`vm.state` 为 `.detail` 时手里的 `CompatibilityResponse`(`qualitativeAssessment`、`syncedFortune`)与双盘源(`vm.makeDualPillars`)。五行互补的显示值与 `AssessmentCardGrid` 的取法一致。
- **流年年份必须取快照里的真实年份**:引擎从下一年起算三年(`backend/app/engine/compatibility.py`),不能写「今年」,也不能写死年份。
- 主线桥接合盘不做(合盘没有 M0)。

## 35.3(可选)从哪章点进来,先显示哪章

从目录或阅读页「下一章」的锁章点进付费墙时,把那一章排到清单最前,**保留它原来的章号徽**(肆仍显示肆),其余按原顺序。

- 需要宿主告诉付费墙「从哪一章点进来」:给 `PaywallViewModel` 加一个可空的 `focusChapter`;从「解印全本」等非具体章节入口进来时为空,清单顺序不变。
- 赶时间可以不做,不影响 35.1 / 35.2。

## 35.4 隐私政策链接(等官网 `/privacy` 上线)

- 上架清单 #6:付费墙要有使用条款和隐私政策两条链接。现在只有使用条款,`PaywallLegalFooter` 的注释里预留了隐私政策的位置。
- URL:繁中界面 `https://knowfate.app/zh-hant/privacy`,其余(简中、英文)`https://knowfate.app/en/privacy`(官网没有简中版;App Store Connect 填的也是 `/en/privacy`,见 `docs/官网-上线操作手册.md`)。**上线前请用户确认这个对应关系。**
- 前提:`/privacy` 已能公开访问(官网 S08 由用户部署)。没上线就不加,**不放占位链接**。
- 和使用条款同一行、同一样式;问事次数包付费墙共用 `PaywallLegalFooter`,一起生效。

## 测试

- `PaywallPersonalLines` 单测:
  - M0、M1 都有 / 只有 M0 / 只有 M1 / 都没有。
  - 从格盘;三层十神识别不全(不显示贰的「据」);core_loop 缺 from 或 to(不显示伍的「据」)。
  - 三语。
  - 断言输出里没有付费章才有的字段,没有五行计数,没有否定句式。
- 合盘:五行互补四个值 × 日主关系三类;流年年份取自快照(用非当年的年份做 fixture,确认不是写死的)。
- `PaywallContractStepTests` 里「预告 ≤16 字」改成新口径:交付行 ≤16 字;「据」行的模板部分不计入用户内容长度。
- `PaywallLayoutTests`:「.medium 不裁切」不变量与底栏高度预算照常通过;快照换成带个人化内容的版本。
- 35.3:有 / 无 `focusChapter` 时的清单顺序与章号。

## 验收

- Xcode `QiCompassTests` 全绿(用例数只增不减)
- `python3 tools/check.py` 全部 PASS 或 MANUAL(含 songti、pbxproj)
- 用户用 3 张真实命盘 × 三语看一遍付费墙措辞(截图存 `docs/design-ref/paywall/`)
- `DESIGN.md` Decisions Log 记一条(付费墙章节两行 + 主线桥接的版式)
- `docs/付费墙改版-plan.md` 第 9 节追加 P2 的实施记录

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文;动 UI 前读 `DESIGN.md`
- 在独立分支开发(没有要求就用 `task-35-paywall-personal-lines`),不直接提交 `main`,不改写历史
- commit 标题 `<type>(<scope>): TASK-35.N <标题>`,body 必须三段式 Why / What / Impact
- 错误显式传播:不写空 `catch`;解析失败要留日志再走缺省显示,不能静默吞
- **不改 prompt、不改后端**;不加依赖;不改 `PurchaseManager` 的购买 / 兑换 / 恢复逻辑;不给 SwiftData `@Model` 加字段
- `Localizable.xcstrings` 有一条既有重复键(「如有神助和倒霉透顶，差的不是运气」),只能按文本编辑,不能整个读成 JSON 再写回
- 新增 `.swift` 文件要在 `project.pbxproj` 登记 4 处,用一致的 24 位 ID
- 完成后在文末追加「# 实施记录」,文件改名为 `TASK-35-paywall-personal-lines.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态

# 实施记录(2026-12-15)

分支 `task-35-paywall-personal-lines`(基于 main `912a3dd`,即 TASK-34 收口后的 main),worktree `.worktrees/renwu`。实现 `d55cd7b`(35.1 / 35.2),双 review 修复 `3684dc9`。

## 结果

- **35.1 深度付费墙**:新建 `Features/Paywall/PaywallPersonalLines.swift`,纯函数 `PaywallPersonalLines.deep(response:m0:m1:module:language:)` → 桥接行 + 每个付费章的(据?, 交付)。
  - 桥接:M0 有结论句 → `PaywallBridge.headline`(结论句 + 小字);M0 没有 / 解析不出 / 三层不全是十神名 → `PaywallBridge.chartFacts`(日主 · 旺衰 · 喜 喜用神,显示词走 `BaziTerms`);从格喜忌为空 → 只写日主与格局词,不写「喜」。
  - 结论句的取法与阅读页共用:`ChapterContent` 新增 `openingHeadline`(首节首子节点是 `.headline` 且章内含结论句),`ChapterContentView` / `ChapterReadingView` 原先各自的 `opensWithHeadline` 判定改用同一属性——**只有一份实现**,没有另写 JSON 解析。
  - 每章「据」按 `REQUIRED_FIELDS` 逐章取:壹 = M1 `innate[0].name` / `defensive[0].name`;贰 = M0 三栏十神格「主导」栏的名字 + `BaziTermNotes.shortGloss` 短释(并列最重全列);叁 / 肆 = 静态两问;伍 = `core_loop.from → to`;陆 = 不显示。取不到就不显示该行,不兜底、不给默认值。
  - 交付:壹 / 肆用新句,其余沿用 `PaywallModule.chapterTeasers`。
  - 宿主:`DeepAnalysisView` 构造 `PaywallViewModel` 时传 `moduleStates[.m0]` / `[.m1]` 的文本算好的结果;`PaywallViewModel.init` 新增可空参数 `personal`(缺省 nil → 付费墙退回改版前的静态预告,现有调用不用改)。
- **35.2 合盘付费墙**:`PaywallPersonalLines.compat(response:pillars:module:)`——壹 = 五行互补结论值(显示值与 `AssessmentCardGrid` 同一取法 `BaziTerms.display`);贰 = `DayMasterRelationPhrase.make` 的方向短语,快照派生不出或与后端标签不一致 → 用后端标签(该类型既有的回退);叁 = 不显示;肆 = 快照 `syncedFortune` 的首尾年份(不是当年、不写死;**恰好三年才显示**——判据原是 `count >= 2`,快照只有两年时会拼出「两年 · 三年」的假话,双 review 改掉)。`CompatibilityViewModel.paywallPersonalLines()` 在 `.detail` 态取响应与 `makeDualPillars`,失败记日志回后端标签。合盘不做桥接。
- **版式**(`DESIGN.md` Decisions Log 2026-12-15 行 + `docs/付费墙改版-plan.md` §9.3):桥接块小标 11pt `inkMuted` + 结论句 15pt `ink`,上下 hairline;每章「据」宋体 12.5pt `ink`(个人内容是主角)、「交付」`caption 11` `inkMuted`;无卡片底、无朱红、无渐变。清单变高后按钮仍固定在底部,`.medium 不裁切` 不变量与底栏预算不变。
- **三语**:新增 `L10n.PaywallPersonal` 14 个词条(`paywall.personal.*`),xcstrings 按文本插入(文件有既有重复键,不能整体重序列化)。英文喜用神标签沿用 App 现有的「Favored」。`build_songti_fonts.py --verify` PASS。
- **测试**:`PaywallPersonalLinesTests` 23 条(M0 / M1 四种组合、从格、三层识别不全、core_loop 缺端点、三语、合盘五行四值 × 日主关系三类、年份取自快照、输出不含付费章字段 / 五行计数 / 否定句式;双 review 后补主导键缺失、合盘宿主、三语占位符三条);`PaywallContractStepTests` 改口径(交付行 ≤16 字;据行模板部分 ≤22 字);`PaywallLayoutTests` 快照换带个人化内容的版本,新增「回退不裁切」「个人化更高仍可滚动」两条。全量 **QiCompassTests 1032 条全绿**(1006 + 26;实现提交时是 1029)。
- **快照**:`docs/design-ref/paywall/2026-12-15-快照-P2-深度-{全高,medium,medium-暗色}-个人化.png`。
- **35.3(可选,没做)**:从哪章点进来先显示哪章——任务书标注「赶时间可以不做」,为赶 1/11 提审先不做;要做时给 `PaywallViewModel` 加可空 `focusChapter`。
- **35.4 隐私政策链接(没做)**:等官网 `/privacy` 能公开访问后再加,不放占位链接。届时对应关系(繁中 → `/zh-hant/privacy`,其余 → `/en/privacy`)请用户确认。

## 双 review(范围 `git diff 912a3dd..`,即实现提交 + 修复)

三轮收敛,累计发现 11 / 修复 11,无互相矛盾的建议。要紧的三条:
- **主导十神取错栏**:`ChapterContent.dominantLayer` 原先取 `.layers` 第一栏,M0 的 `dominant` 键缺失、次要 / 潜伏各自成栏时,会把次要十神写成「主导十神」。改为按层名取,加用例。
- **流年行写假话**:见上文「恰好三年才显示」。
- **英文界面显示中文**:合盘日主关系回退时直接用后端中文原值,英文会显示「…: 相生」。改为 `BaziTerms.display(_:language:)`,与评估卡同一取法。
其余:5 个词条 × 简繁的标点被写成半角 `:` `,`,与同屏静态预告(全角)和任务书三语文案对不上,已按任务书改回全角(**属还原拍板稿,不是改稿**);core loop 取不到补 info 日志(与 M1 同口径);`paywallPersonalLines()` 复用既有的快照查询;新增「14 个新 key 三语占位符多重集相等」用例(`String(format:)` 参数错位只在运行时炸);`docs/付费墙改版-plan.md` §9.3 数字按实际改;三张 P2 快照重新导出。

核对过、没改的:「据」逐章对照 `REQUIRED_FIELDS` 都是该章真实输入(M4 / M5 的 `innate` 没写进「据」,不预告);`openingHeadline` 与原 `opensWithHeadline` 语义等价,`ChapterContentTests` 47 条 / `ChapterReadingViewTests` 14 条全绿;解析函数对非对象 / 空数组 / name 非字符串都返回 nil,不崩不给默认值;年份取自 `syncedFortune`;字号固定不跟 Dynamic Type。

## 留给用户知情的点(不算缺陷,没动)

- **`.medium` 档**现在露出:印章 + 标题 + 桥接块 + 第一章章名;第一章的「据」行被底栏压住(可滚动,不裁切不变量成立)。是否接受这个取舍由用户定。
- **英文 / 繁中折行没在 Mac 上实测**(测试环境是简中)。en 的 M5「据」77 字符、M1 是 `From your talent “…” and your defense “…”`,12.5pt 下大概率 2–3 行;桥接结论句 15pt 在 en 下更长。简中下 M5 的 22 字刚好单行,壹章的「据」已折两行。
- `PaywallPersonalLines.deep` 在 `.sheet` 闭包里随 `DeepAnalysisView` body 每次重算(M0 解析两遍 + M1);同处原本就每次重建 `PaywallViewModel`,属既有结构。
- 本机 `build_songti_fonts.py` 重建跑不了(源字体 `/private/tmp/s1b-fonts/` 已不在),只能 `--verify`(PASS);本次新字只有全角「，」「：」,既有词条大量使用,子集已含。

## 需要用户做的

1. **3 张真实命盘 × 三语**看付费墙措辞(任务书验收项),截图存 `docs/design-ref/paywall/`;重点看英文 / 繁中的折行和 `.medium` 档露出的内容。
2. 35.4 隐私政策链接:官网上线后告知,届时确认繁中 → `/zh-hant/privacy`、其余 → `/en/privacy` 的对应关系。
3. 35.3(先显示点进来的那章)要不要做:赶 1/11 提审可不做;要做的话给 `PaywallViewModel` 加可空 `focusChapter`。
