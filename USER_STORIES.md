# 用户故事 + 旅程地图

> 用作 review 依据:功能 review(用户故事 + 验收标准)+ 流程 review(旅程地图)。任何功能改动 / 流程调整,先回头读这里,确认是否偏离用户价值。

## 目的

- **功能 review**:每个用户故事(US)有唯一编号 + 验收标准,代码实现是否满足逐条对照
- **流程 review**:三条核心旅程(首次排盘 / 每日查看 / 合盘咨询)是否有断点
- **边界 review**:从格 / 童限 / 空态 / 错误态 / 离线 等边界情况是否覆盖

## 用户画像

| 画像 | 代表 | 核心诉求 | 关注点 |
|---|---|---|---|
| **命理爱好者** | 阿明,35 岁 | 用工具验证自己的命理推断 | 准确性 / 专业度 / 确定性 |
| **好奇新手** | 小雅,28 岁 | 通俗理解自己的命局,怕被忽悠 | 易读性 / 诚实度 / 不算命感 |
| **关系咨询者** | 大卫,40 岁 | 了解自己与伴侣/合作对象的契合度 | 多维评估 / 流年同步 / 关系决策 |

三条用户旅程分别对应三种画像的核心使用场景。

---

## 用户故事

### 模块一:深度解析(DeepAnalysis)

#### US-DA-01:排出自己的八字命盘
**作为**命理爱好者,**我想**排出自己的八字命盘(四柱 + 十神 + 纳音 + 神煞),**以便**后续研究自己的命局。

**验收标准:**
- 输入:出生时间(公历 DatePicker + 12 时辰快捷选)+ 性别 + 出生地(52 城市 / 手动经度)
- 后端 `lunar_python` 排盘,客户端不做历法计算
- 显示四柱(年/月/日/时),**日柱 cinnabar 高亮**(日主强调)
- 每柱显示:天干 / 地支 / 天干十神 / 地支十神 / 纳音 / 十二长生 / 旬空 / 藏干 chip(五行色)
- **同一输入永远同一输出**(含 `calcRuleSnapshot` 规则快照,确定性)
- 子时规则固定 `zi_next_day`(后端 `setSect(1)`),只读展示

#### US-DA-02:了解自己的喜忌
**作为**命理爱好者,**我想**看到自己命局的喜用神和忌神,**以便**知道哪些五行对自己有利/不利。

**验收标准:**
- 后端规则引擎(扶抑法 + 调候法 + 从格检测 D3)给定性结论
- LLM 只润色话术,**禁止**自行推断喜忌
- 喜用 jade 色 / 忌神 cinnabar 色,视觉区分
- 旺衰 badge:jade 底 jade 字
- 调候用神触发时显示 jade 标记
- **从格命中时**:喜忌留空,LLM 诚实告知"喜忌结论留空,详见命书",不编造
- **去绝对化**(2026-09-30 BP 评审):EN 标签 Favored / Less supportive(不用 "Avoid");zh 卡片标签 喜用 / 忌神(不用"忌讳");卡内常驻一行"喜忌指五行对命局平衡的助益方向,不是生活禁忌"

#### US-DA-03:看大运流年
**作为**命理爱好者,**我想**看自己的大运排列 + 当前大运标记,**以便**了解人生各阶段的五行走势。

**验收标准:**
- 大运 `index=0` 童限(`ganZhi=""`)跳过,从 `index=1` 开始展示
- 当前大运 cinnabar 文字 + cinnabarSoft 底 + cinnabar 描边
- "当前" 标签 cinnabar 色
- 显示起止年龄 + 干支(Kaiti SC)+ 起止年份
- 横向滚动,不挤

#### US-DA-04:生成 AI 命书
**作为**好奇新手,**我想**看一段 AI 生成的话术解读我的命局,**以便**用通俗语言理解命理术语。

**验收标准:**
- 子状态独立:`.idle` / `.fetching` / `.ok(text, cached)` / `.failed(msg)` / `.dailyLimitReached(nextReset)`
- LLM 基于规则引擎结论润色,**不编造**喜忌 / 格局
- 格局 v1 砍掉,用"命局呈现××倾向"模糊叙事,**禁止**给"正官格 / 偏印格"等硬分类
- 24h 缓存,缓存命中不消耗次数
- 每日 10 次上限,达上限显示倒计时到本地午夜
- CTA cinnabar + RoundedRectangle(Radius.sm)

#### US-DA-05:看辅柱信息
**作为**命理爱好者,**我想**看命宫 / 身宫 / 胎元,**以便**补充命局分析。

**验收标准:**
- 三小卡横排:命宫 / 身宫 / 胎元
- 干支 Kaiti SC + ink 主色
- 纳音 inkMuted 次要信息
- 圆角 Radius.sm

#### US-DA-06:看五行平衡
**作为**命理爱好者,**我想**看五行分布比例,**以便**快速判断命局五行强弱。

**验收标准:**
- 横向 5 段条形图(木/火/土/金/水),按计数比例
- 五行色降饱和 20-30%(适配宣纸米底)
- 图例:五行中文名 + 计数
- 圆角 Radius.sm

#### US-DA-07:看神煞
**作为**命理爱好者,**我想**看本命盘命中的神煞,**以便**了解命局的吉凶星曜。

**验收标准:**
- 20 个固定清单(11 吉 + 9 凶),《三命通会》单一来源
- 吉神 jade 描边 / 凶煞 暗朱砂描边
- chip 半透明底 + 0.5pt 描边
- 空态显式"本命盘未命中神煞",不静默空

---

### 模块二:合盘(Compatibility)

#### US-COMP-01:选两个命盘合盘
**作为**关系咨询者,**我想**选自己和对方的命盘合盘,**以便**看两人的契合度。

**验收标准(2026-09-29 结果页主页化修订):**
- 主页 = 结果页:合盘 tab 有命主盘时恒显示**结果壳**(顶部人物牌头「我 · 合印 · 对方」+ 下方内容区),全部状态原地呈现不跳页
- A 盘 = 命主(存档池恒命主一盘,不可切)
- 换人 2 步不离页:点头部对方牌 → `PartnerPickerSheet` 点另一位 → 关 sheet 原地推演出新结果
- B 盘两种来源:存档池行 / 临时输入(sheet 内「＋添加对方」push 表单;**提交 = 加入 + 选中 + 合盘**)
- 首次进入(名单空):页面直接给内联添加表单,提交即出结果;**无「开始合盘」按钮与空名单页**
- context 固定 "general"(2026-08-16 起,维度 picker 已移除)
- 子时规则固定 `zi_next_day`,只读提示
- 换人动效:头部「合」印重盖(stamp)+ 内容 ink-in;reduce-motion 全直出
- 名单管理:sheet「管理」模式(修改临时人 / 移出;移出当前对方进无已选态,不发请求);满员 8 添加置灰

#### US-COMP-02:看 4 维定性评估
**作为**关系咨询者,**我想**看 4 维定性评估,**以便**从多个角度理解关系。

**验收标准:**
- 4 张卡 2x2 网格:五行互补 / 日主关系 / 生肖匹配 / 地支合冲
- 每张卡:标题(inkMuted)+ 评估值(ink semibold)+ 简短解释(inkMuted)
- **不给数字分、不引入百分比**(定性不定量,决策 §D7)
- 未知值留空,不编造
- **人话解释**(2026-09-30 BP 评审):解释行用两人视角说结果("一方的日主天然滋养另一方"),不复述术语;字号 ≥12pt、不截断

#### US-COMP-03:看流年同步
**作为**关系咨询者,**我想**看未来 3 年两人的流年同步情况,**以便**预判关系节奏。

**验收标准:**
- 3 年流年表:年份 / A 流年 / B 流年 / 同步标签
- 同步走强 jade 底 + paper 字
- 同步承压 pressureWarning 红字
- 运势分化 / 难以定性 inkMuted
- 表头 inkMuted + 0.5pt hairline

#### US-COMP-04:生成合盘 AI 解读
**作为**关系咨询者,**我想**看一段 AI 解读合盘结果,**以便**用通俗语言理解命理术语。

**验收标准:**
- 独立 error 态,不污染整体 `.resultReady`(定性评估 + 流年同步已就绪即视为合盘成功)
- 付费后六章同在一页:免费的前两章不消失,付费章从第三章接着编号(2026-12-25)
- 400-500 字,涵盖五行 / 日主 / 流年同步
- 24h 缓存 + 每日 10 次上限
- 禁词守卫(后端拦截"百分百 / 一定"等绝对化用语)
- CTA cinnabar + RoundedRectangle(Radius.sm)

#### US-COMP-05:空态引导
**作为**新用户,**我想**没有存档时得到引导,**以便**知道该先做什么。

**验收标准:**
- 空态显示 `CompatibilityEmptyView`
- CTA "去深度解析" cinnabar
- CTA 触发 `.switchTab` Notification → RootTabView 切到 Tab 1

---

### 模块三:每日运势(DailyFortune)

#### US-DF-01:看今日流日运势
**作为**命理爱好者,**我想**每天看今日流日柱 + 与日主的关系,**以便**规划当日活动。

**验收标准:**
- 流日柱浓墨大字(Kaiti SC)+ 关系 chip 朱色描边
- 显示流日与日主的关系(正官 / 偏财 等)jade chip
- 显示冲(如果有)+ 冲目标 chip(暗朱砂)
- 公历 + 农历日期(公历 display 字体,农历 subheadline)

#### US-DF-02:看 7 天历史
> **2026-09-07 拔除**(用户拍板「底部日期选择完全没必要」):7 天日期带 + 「更早」
> 锁框 + 历史回看解锁整体删除,今日 tab 转纯免费。下方验收标准仅存档。

**作为**命理爱好者,**我想**回看过去 7 天的流日运势,**以便**对照实际发生的事。

~~**验收标准:**~~
- 顶部 7 天历史 pill(今日 + 过去 6 天,按日期 DESC)
- 选中态 cinnabar 底 + paper 字
- 今日 pill 边框 cinnabar.opacity(0.5)
- 命中本地 snapshot 的日带圆点指示(cinnabar)
- 历史回看**不高亮当前时辰**(仅今日高亮)
- 加载失败显示 inkMuted 提示,不阻断主流程

#### US-DF-03:看 12 时辰
**作为**命理爱好者,**我想**看今日 12 时辰的干支 + 关系,**以便**按小时规划。

**验收标准:**
- 默认折叠,展开后显示 12 行
- 当前时辰(仅今日)cinnabar 文字 + cinnabarSoft 底 + "当下" 标签
- 显示:时辰字(Kaiti SC)+ 时间范围 + 干支 + 关系(jade)+ 冲(暗朱砂)
- 折叠时显示当前时辰一行(仅今日);历史回看显示"展开查看 12 时辰详情"

#### US-DF-04:看黄历宜/忌
**作为**好奇新手,**我想**看今日黄历宜/忌,**以便**参考日常活动。

**验收标准:**
- 宜 jade 色 tint / 忌 暗朱砂 tint
- chip 半透明底 + 0.5pt 描边
- 空时显示 "—"(inkMuted)

#### US-DF-05:看今日 AI 解读
**作为**好奇新手,**我想**进入今日页就看到一段 AI 解读今日流日,**以便**用通俗语言理解。

**验收标准:**
- **进入即自动生成**(2026-09-07 拍板,免点击):ready 且缓存未命中 → 自动发起;
  推演中显示静默「推演中 · 约需 3 分钟」指示(无按钮;2026-12-20 起带时长预期——保留 z.ai
  thinking 后实测 66–191s,用户拍板让用户知道大概要等多久)
- 50-80 字(Medium voice)
- **[已拍板落地]** 结构化今日洞察(2026-09-30 BP 评审 S6 拍板,commit 7d1da03):标题句 / 事业 / 关系 / 精力 / 收尾提醒五段(90-130 字)+ 确定性今日信号(流日五行对喜忌 ↑↓;喜忌为空时只列五行);失败降级模板同构五段
- 加载态不整屏空白:日期先出,hero 骨架占位
- 子状态独立(同 US-DA-04)
- 24h 缓存 + 每日 10 次上限(达限显示达限卡;自动发起前先查次数,不空调用)
- 离线查看:网络失败 fallback 到本地缓存,显示"离线查看(展示本地缓存,不扣次数)"角标(cinnabar);
  离线未生成过 → 保留手动 CTA(联网后点)
- 子时换日三重触发(app active / scenePhase active / NSCalendarDayChanged)

#### US-DF-06:看明日预告
**作为**命理爱好者,**我想**看明日流日柱预告,**以便**提前规划明日。

**验收标准:**
- 明日流日柱浓墨(Kaiti SC)
- 关系 chip jade + cinnabarSoft 底
- 冲(如果有)暗朱砂
- moon.stars 图标 inkMuted(克制)

---

### 模块四:Onboarding / 首启动

#### US-ON-01:首启动被吸引 → 体验出生输入 → 收到生肖反馈
**作为**新用户,**我想**首次打开 app 时被吸引、快速体验出生信息输入,**以便**立刻收到"我的生肖 + 人格 + 好朋友/需磨合"反馈并进入 app。

**验收标准(2026-08-13 三屏重构;2026-12-26 版式与文案改版):**
- 三屏流程:
  1. **Welcome**(吸引屏):毛笔墨圆 + 竖排《论语》题字与「观」印 + 一句大标题 + 一段说明(八字是什么、不判吉凶)+ 一个写着「免费」的主按钮 + 免费 / 买断边界。打开 3 秒内能看出先读哪句、下一步点哪里
  2. **出生表单**(点按钮进入,左上返回):日期 / 时刻 / 出生地 / 性别;出生地紧跟时刻,一段话说清为什么要填(八字按太阳算时间,夏令时与真太阳时由我们换算);不知道时刻可直接在时刻行选「不知道」;主按钮与隐私小字钉在底部,任何机型都完整可见
  3. **生肖反馈**(终态屏,提交成功后整体切换,无 swipe 回退):生肖印章图(盖章动效)+ 年柱竖排 + 「属龙」/ "Metal Dragon" + 八字年(不是公历年)+ 过去那一年(先大白话、再年龄与命理依据;没有合格节点则不显示)+ 人格段落 + 好朋友 / 需磨合两行 + CTA「看我的命盘」(钉底)
- 信任文案下沉:隐私微文案 → 表单页底;完整版 → Profile 关于页(立场微文案原在反馈屏底,**2026-10-11 拍板删除**——工程腔生硬且无引导作用)
- `@AppStorage("hasSeenOnboarding")` 只做启动 gate;引导的显示由 `showOnboarding` 独立 @State 控制
- 提交成功(chart 已存档)即设 `hasSeenOnboarding = true`(kill 重启不重走 onboarding,避免重复排盘)
- 点反馈屏 CTA → 收起引导 + 落地深度解析 Tab(2026-08-31 改,原今日运势)
- **全屏呈现、不能下滑关闭**(`.fullScreenCover`,2026-12-26;原 sheet 顶上露灰底)
- 提交前二次确认页(防首次输错 → 重置代价大);授权复选框默认不勾,与主按钮同屏
- **英文界面不出现中文句子**:城市、行政区、国家写英文名;汉字只作干支、章号、印章与题字
- 无障碍:VoiceOver 由标题与正文朗读(生肖图整体隐藏;CTA hint 已于 2026-09-23 删除——硬编码中文对 EN VoiceOver 是噪音),Reduce Motion 跳过盖章动效

---

## 用户旅程地图

### 旅程 A:新用户首次排盘(核心路径,对应画像:好奇新手)

```
首启动
  ↓
Onboarding(全屏 3 屏,不能下滑关闭;2026-08-13 三屏重构,2026-12-26 改版)
  ├─ 屏 1 Welcome(墨圆 + 题字 + 大标题 + 「免费排盘」按钮)
  ├─ 屏 2 出生表单(日期 / 时刻 / 出生地 + 真太阳时说明 / 性别;
  │          提交 → 二次确认页(含数据授权)→ 排盘 + chart 存档)
  └─ 屏 3 生肖反馈(提交成功整体切换,终态无回退:
     盖章动效印章图 + 年柱 + 属龙 + 八字年 + 过去那一年 + 人格段落 +
     好朋友 / 需磨合两行 + CTA 钉底)
  ↓ 点 CTA「看我的命盘」,收起引导,落地深度解析 Tab(2026-08-31 改)
深度解析 Tab(命书链已于排盘成功时自动开跑,2026-09-08 起;
  β 点击触发已废,推翻 08-01「用户主动触发」)
  ↓
DeepAnalysisResultView(ScrollView)
  ├─ ChartHeaderView(命主信息 + 真太阳时偏差 + 边界 warning)
  ├─ PillarsTable(四柱,日柱 cinnabar 高亮)
  ├─ AuxiliaryCards(命宫 / 身宫 / 胎元)
  ├─ ElementBalanceBar(五行平衡条)
  ├─ XijiCard(喜用 jade / 忌神 cinnabar / 旺衰 badge)
  ├─ ShenshaChips(吉 jade / 凶 暗朱砂)
  ├─ LuckPillarsTimeline(大运,当前柱 cinnabar)
  ├─ CurrentStatusCard(当下大运/流年/流日/流时)
  └─ InterpretationSection(AI 命书,排盘成功即自动起链,idle 手动 CTA 已废——2026-09-08)
之后切 Tab 3 →
今日运势 Tab:首次进入即自动生成 AI 解读(2026-09-07 起)
```

**断点风险:**
- BirthFormView 校验失败 → `.formInvalid` 显示内联错误(Color.red)
- 排盘失败 → `.chartFailed` 显示 ErrorStateView + retry(连续 3 次 → persistentFailure 引导重启;**2026-09-07 修订**:persistentFailure 死胡同已拔除,重试按钮永久保留,失败计数仅日志)
- 反馈屏 kill App → 提交成功已设 hasSeenOnboarding=true,重启直接进主 App(不重复排盘)

---

### 旅程 B:每日查看运势(对应画像:命理爱好者)

```
打开 app(hasSeenOnboarding = true,已排过盘)
  ↓
Tab 1 深度解析(.chartReady 态,直接看结果)
  ↓ 切到 Tab 3(每日运势)
Tab 3 每日运势
  ↓ VM.onAppear 检查 chartHash + ziHourRule
状态机:
  - .empty → LoadingStateView("准备中…")
  - .loading → LoadingStateView("推演流日中…")
  - .chartMissing → DailyFortuneEmptyView(命盘存档缺失空态;首启被引导页盖住、完成落地本 Tab 时经 hasSeenOnboarding onChange 自动加载,正常流程基本不可见)
  - .hourAmbiguousBlocked → HourUnknownGateNotice(S09 日柱歧义全拦,CTA 进补时辰 sheet)
  - .ready → DailyFortuneMainView
  - .failed → ErrorStateView

DailyFortuneMainView(ScrollView,下拉刷新)
  ├─ 离线角标(如果 fallback 本地缓存)
  ├─ DailyImageHeroSection(glass-v2 玻璃全信息卡:日期+chips+宜忌双列入图)
  ├─ DailyInterpretationSection(AI 解读,进入即自动生成;推演中静默指示)
  ├─ heroFootnote(hairline 小注:干支 · 十神 · 免责)
  └─ 补时辰静默行(仅时辰未知·日柱确定的降级盘,点击进补时辰 sheet)
  ↓ ready 且解读缓存未命中 → 自动发起(免点击;离线兜底保留手动 CTA)
AI 解读生成(fetching → ok)
  ↓
用户阅读(可看 12 时辰展开)
  ↓ 子时换日触发(app active / scenePhase / NSCalendarDayChanged)
重新计算流日 + 刷新 UI
```

**断点风险:**
- 网络失败 → fallback 本地缓存,显示离线角标
- AI 解读达上限 → 达限卡显示倒计时到午夜(自动发起前先查次数,不发起空调用;无生成按钮)

---

### 旅程 C:合盘咨询(对应画像:关系咨询者)

```
打开 app
  ↓ 切到 Tab 2(合盘)
Tab 2 合盘(结果页主页化,2026-09-29)
  ↓ VM.task 加载命盘存档 + 跨启动恢复「上次那位」detail(零 API)
状态机(全部渲染在结果壳内:人物牌头 + 内容区,不跳页):
  - .loading → LoadingStateView
  - .empty(0 存档)→ CompatibilityEmptyView(CTA "去深度解析")
  - .configuring → 名单空 = 内联添加表单(提交即合盘)/ 非空无已选 = 提示行
  - .computing → 内容区原地推演态(三墨点 breathe,单选无 i/N)
  - .list → 内容区单卡(单对失败重试 / 时辰拦截补时辰 CTA)
  - .detail → CompatibilityMainView
  - .failed → ErrorStateView

换人(2 步不离页):
  点头部对方牌 → PartnerPickerSheet 点另一位 → 关 sheet 原地推演 → 结果
  (sheet 内「＋添加对方」push 表单,提交 = 加入+选中+合盘;
   「管理」= 修改临时人 / 移出;满员 8 置灰)

CompatibilityMainView(ScrollView,ink-in 入场)
  ├─ DualPillarsTable(双盘对比,日柱 hairline 强调,中轴「甲木生丁火 · 相生」方向派生)
  ├─ AssessmentCardGrid(4 维定性,2x2,评估值 ink semibold)
  ├─ SyncedFortuneTable(3 年流年同步,走强 jade / 承压 红)
  └─ CompatibilityInterpretationSection(AI 解读,idle 态 CTA)
  ↓ 点 "生成合盘解读" CTA
AI 解读生成(400-500 字)
```

**断点风险:**
- 命主无时辰 → 表单/名单全锁(S07),头部「补时辰」是唯一解锁路径
- 合盘计算失败 → 单对失败卡 + 「重试这一对」(对级隔离,不拖垮整体)
- 双盘数据读取失败 → 显示 "双盘数据读取失败"(暗朱砂),不阻断其他 section
- AI 解读独立 error → 不污染 detail,可单独重试

---

## Review 检查清单

### 功能 review(对照用户故事)

- [ ] US-DA-01:四柱 + 日柱 cinnabar 高亮 + 确定性输出
- [ ] US-DA-02:喜忌规则引擎 + LLM 只润色 + 从格降级
- [ ] US-DA-03:大运童限跳过 + 当前柱 cinnabar
- [ ] US-DA-04:AI 命书子状态独立 + 24h 缓存 + 每日上限
- [ ] US-DA-05:辅柱三小卡 + Kaiti SC
- [ ] US-DA-06:五行平衡条 + 降饱和色
- [ ] US-DA-07:神煞 20 个固定 + 吉凶分色
- [ ] US-COMP-01:结果壳人物牌换人 + sheet 添加即合盘(2026-09-29 主页化)
- [ ] US-COMP-02:4 维定性 + 不给分
- [ ] US-COMP-03:3 年流年同步 + 颜色编码
- [ ] US-COMP-04:合盘 AI 解读 400-500 字 + 独立 error
- [ ] US-COMP-05:空态引导去深度解析
- [ ] US-DF-01:流日柱 cinnabar + 关系 chip
- [ ] US-DF-02:7 天历史 pill + 选中态
- [ ] US-DF-03:12 时辰折叠/展开 + 当前高亮
- [ ] US-DF-04:黄历宜/忌 + chip 样式
- [ ] US-DF-05:今日 AI 解读 + 离线 fallback
- [ ] US-DF-06:明日预告 + cinnabar
- [ ] US-ON-01:三屏 onboarding(Welcome → 表单 → 生肖反馈)+ 禁止下滑 + 提交成功即 hasSeenOnboarding=true(2026-08-13 三屏重构)

### 流程 review(对照旅程地图)

- [ ] 旅程 A:首启动 → 三屏 onboarding(表单排盘 → 生肖反馈)→ CTA 落地今日运势 → 深度解析(无断点)
- [ ] 旅程 B:打开 app → Tab 3 → 今日运势 → AI 解读(无断点)
- [ ] 旅程 C:Tab 2 → 配置 → 合盘 → 4 维定性 → AI 解读(无断点)
- [ ] 三旅程状态切换平滑(loading / empty / error / success)
- [ ] 视觉一致性(DESIGN.md token)贯穿全程

### 边界 review

- [ ] 从格检测命中 → 喜忌留空 + LLM 诚实告知(US-DA-02)
- [ ] 大运 index=0 童限 → 跳过(US-DA-03)
- [ ] 神煞空态 → 显式"未命中"(US-DA-07)
- [ ] 合盘双盘数据读取失败 → 局部错误不阻断(旅程 C)
- [ ] AI 解读达上限 → 倒计时 + 禁用按钮(US-DA-04 / US-DF-05)
- [ ] 网络失败 → 离线查看本地缓存(US-DF-05)
- [ ] 历史加载失败 → 提示不阻断(US-DF-02)
- [ ] 排盘失败 → ErrorStateView + 重试(旅程 A)
- [ ] 合盘计算失败 → ErrorStateView + 重试(旅程 C)
- [ ] 子时换日 → 三重触发(US-DF-05)

### 数据 review

- [ ] 同一输入永远同一输出(含 `calcRuleSnapshot`)
- [ ] LLM 只润色不判断(喜忌 / 格局 / 神煞边界守卫)
- [ ] 缓存键 `(content_hash, module, prompt_version)`,prompt 改版自动失效
- [ ] 每日运势多一维 `target_date`
- [ ] API key 不进客户端(所有排盘 + AI 走后端)
- [ ] `lunar_python` 强制 `setSect(1)`(产品决策"默认 23:00 换日")

### 无障碍 review

- [ ] Onboarding VoiceOver 走查(主/次文字朗读;印章组合隐藏;CTA hint 2026-09-23 已删)
- [ ] Onboarding Reduce Motion(墨圆与文字入场、盖章动效全部跳过)
- [ ] 主要 CTA 有 accessibilityHint(待补全)
- [ ] 装饰性元素 accessibilityHidden(待补全)
- [ ] Dynamic Type 支持(待验证)

---

## 文档维护

- 任何功能改动 → 先回头读对应 US,确认是否偏离用户价值
- 新增功能 → 加新 US(编号递增,如 US-DA-08)
- 验收标准变更 → 直接改本文档,commit message 注明"改 US-XX 验收标准"
- 旅程变更 → 改对应旅程图,commit message 注明"改旅程 X"
