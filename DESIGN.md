# Design System — 观命 KnowFate(内部工程名仍为 QiCompass)

> 全局视觉事实源。任何 UI 决策(颜色 / 字体 / 间距 / 圆角 / 动效)都必须先读这里,偏离须用户明确批准。
>
> **2026-08-26 换轨**:宋瓷暖白 → **水墨孤本**(国画旧宣纸 / 焦墨 / 中文字体 / 印章级朱红;字体 2026-10-18 晚起为宋体,原楷体)。换轨依据:7 轮 design-shotgun 全旅程探索,决策记录与 24 屏参考在 `docs/design-ref/shuimo/`(approved.json 为事实源)。旧宋瓷系统的历史决策见文末 Decisions Log。

## Product Context

- **What this is:** AI 八字命理 iOS App,三模块(深度解析 / 合盘 / 每日运势)
- **Who it's for:** 想认真研究命理的中文用户(非娱乐化算命受众)
- **Space/industry:** 命理 / 玄学 / 占Astrology,对标:测测 / 知命 / 问真八字(国内)、Co-Star / The Pattern(海外)
- **Project type:** iOS native mobile app,SwiftUI,最低 iOS 17.2

## Memorable Thing

> **"专业不忽悠,不像算命软件。"**

用户第一次打开 3 秒后闭上眼,应该记住的事:一张**冷宣纸上的焦墨圆**,一枚**朱印**,一行**竖排宋体**。安静、克制、像一本还没翻开的宋刻孤本。

每个设计决策都要服务这件事。

## Aesthetic Direction

- **Direction:** 水墨孤本(禅意水墨极简)
- **Decoration level:** minimal — 冷灰宣纸底 + 确定性纸纹噪点(4% 级),无渐变,无装饰图案,留白驱动,**卡片让位于 hairline 分隔**(**唯一例外**:今日 hero「光晕」艺术层的五行色径向柔光,2026-10-14 拍板,见 Decisions Log;页面背景仍纯色)
- **Mood:** 冷宣纸 / 焦墨 / 竖排古书 / 印章落定。让命理内容自己说话,UI 不抢戏。
- **Signature elements(品牌指纹,跨模块复用):**
  - **墨圆 EnsoView** — 开机转场 / onboarding 承接 / 生肖揭晓 hero / 排盘布算
  - **朱印 SealStamp** — 品牌印「观」(繁体界面「觀」)、付费墙「解」印、合盘「合」印(章末「批」印 2026-12-19 退役,见 Decisions Log)
  - **竖排宋体 VText** — 标题、经文、批语、加载文案
  - **大写数字编号 壹-捌** — 深度解析捌章卷轴、付费章清单
- **App 图标(2026-12-17 定稿,与品牌印分离):** 「混沌与清晰」——暖灰纸底,上半颗粒墨雾、下半锐边实心墨半圆,同心同径;**无字、无朱红**。程序生成,事实源 `docs/design-ref/app-icon-guan/chaos-clarity/`(`icon.html` 参数 + `render.js`)。**图标例外**:允许确定性颗粒纹理(墨雾由随机墨点构成),不受「无渐变 / 纯色」约束;此例外只限 App 图标,不外溢到 App 内界面。App 内品牌印仍是朱印「观 / 觀」不变
- **Reference:** 探索产物 24 屏 HTML(`docs/design-ref/shuimo/`);精神参考不变(Co-Star 的克制 + 东方古籍气质)

## Typography

宋体 = **打包的思源宋体子集**(SC = `QiSongti-Regular.otf`,GBK 全汉字 + App 全词条;TC = `QiSongtiTC-Regular.otf`,Big5 + App 繁体词条(TW 源无简体字形,zh 串由 SC 腿渲染);OFL 保留名 "Source" 故子集改名;单一事实源 `tools/build_songti_fonts.py`)。2026-10-18 晚拍板**全宋体**:同日早间 S1b 打包的霞鹜文楷(教科书手写体血统,源自 Klee One)上真机目验后用户否决(「没有宋体那么好看」),主字体全宋体化(「宋刻孤本」),文楷 SC/TC(41MB)退役,「图内宋/文中楷」分层(2026-08-31)随之消解为单族。真机默认不带楷/宋 + Apple 下载 API 空成功(S1.0 探测实证)的结论不变;探测序 = 打包名优先、系统名(Songti SC/STSongti)回退。

- **Display/Hero/Heading/Ganzhi/品牌层:** `QiSongti`(思源宋体)— 宋体扛全部中文展示层,宋刻本气质呼应水墨孤本;竖排/朱印/墨圆指纹不变
- **Body(正文):** `QiSongti` — 阅读页宋体 16pt 行距 ~1.65×(2026-10-09 改版,收 09-01 的 2.15× 疏朗口径),不缩进、段间距 16pt(2026-10-21 A′ 修订「首行缩进 2em」,文内换行按段拆分)
- **Latin caps(KNOWFATE 标):** system + `.tracking(大间距)`(约 0.55em),8.5-10pt
- **Numeric/Data:** `SF Pro Text` + `tabular-nums` — 西文数字对齐(排盘表格 / 日期)
- **两族纪律(2026-09-25 成文):** 任何界面同时在场字族 ≤2(中文宋体 + 数字 SF Pro 视为基准族)。EN 路由 = 衬线标题(New York serif)+ 无衬线正文/按钮;mono 已除(2026-09-24)。登录按钮(Apple/Google 官方组件)字体锁定,豁免
- **zh-Hant 字形分流(2026-10-01,i18n-zh-hant-plan D7 对中文字体条款的显式扩展):** 繁体语言下取繁体字形——全宋体起为打包的 **QiSongtiTC**(Big5 子集;缺失回落 QiSongti 简形 → Songti TC)——zh-Hant 用户显示简体字形是错的。实现单一入口 `BaziFont.songtiName`(按 `AppLanguage.current` 分流),品牌层 `brush` 同口径。zh / en 路径不变。
- **子集字符集护栏(2026-10-18):** 动 `tools/build_songti_fonts.py` / 两 .otf 产物 / 新增含 CJK 的界面词条后,须 `python3 tools/build_songti_fonts.py`(重跑)或 `--verify`(仅校验)PASS——硬性字符(xcstrings 全语言 + 后端术语表)缺字 FAIL;子集外生僻字(用户姓名/LLM 罕见字)由 Core Text 逐字级联回退系统字体,属可接受降级

**Type scale(基于 iOS 17.2 Dynamic Type):**

| 角色 | 字号 | 字重 | 用途 |
|---|---|---|---|
| Display | 32pt | Medium | 命盘大标题 |
| H1 | 28pt | Medium | 页面标题 |
| H2 | 22pt | Medium | Section 标题 |
| H3 | 17pt | Medium | 卡片标题 |
| Body | 15.5-16pt | Regular | 正文(宋体;深度阅读页 16pt 行距 ~1.65×,2026-10-09 改版;2026-10-21 起不缩进、段间距 16pt) |
| Caption | 13pt | Regular | 说明 |
| Micro | 10-11pt | Regular | 标签 / 元信息 |
| LatinCaps | 8.5-10pt | Regular | KNOWFATE 字距标 |
| Ganzhi-L | 30-32pt | Medium | 八字天干地支(主显) |
| Ganzhi-M | 22pt | Medium | 大运干支 |
| Ganzhi-S | 14pt | Medium | 时辰干支 |

**SwiftUI 落地:** `BaziFont.display(size:)` 等既有 API 不变,内部换宋体(2026-10-18 前为 Kaiti);另有 `BaziFont.latinCaps(size:)`(KNOWFATE 字距标)。

## Color

**Approach:** restrained(克制)— 焦墨做主角(CTA 一律浓墨),朱红只做**印章级小元素**,墨青做吉向。颜色出现频率稀少且有意义。

| 角色 | Light Hex | Dark Hex(夜宣纸) | 用途 | SwiftUI 名 |
|---|---|---|---|---|
| 国画旧宣纸 / 夜宣纸 | `#E7E2D5` | `#171412` | 主背景 | `BaziTheme.paper` |
| 浅纸 / 深浅纸 | `#F7F5F0` | `#211E1B` | sheet 底 / 残留卡底(今日运势 V1 起兼做浮框纸面) | `BaziTheme.cardSurface` |
| 浓墨 / 米白 | `#1C1B1E` | `#EAE6DF` | 主文字 | `BaziTheme.ink` |
| 灰墨 / 浅灰墨 | `#77726A` | `#9B968C` | 弱说明文字 | `BaziTheme.inkMuted` |
| 淡灰墨(新) | `#A5A098` | `#8E897F` | 二级弱注 | `BaziTheme.inkMutedSecondary` |
| 焦墨 / 米白(新) | `#17161A` | `#EAE6DF` | **CTA 底** / enso 笔触(暗色反转) | `BaziTheme.inkDeep` |
| CTA 前景(新) | `#F3F1EC` | `#171412` | CTA 文字(与 inkDeep 成对) | `BaziTheme.onInkDeep` |
| 印章朱红 / 亮朱红 | `#A83226` | `#C25143` | **印章级专用:SealStamp / 付费标 / 聚焦线 / 当前时辰点 / 在读态。禁止 CTA、禁止大面积** | `BaziTheme.cinnabar` |
| 墨青 / 亮墨青 | `#2F5E4A` | `#6FA08A` | 吉向 / 好朋友 chip / 宜 | `BaziTheme.jade` |
| 黛墨蓝 / 亮黛蓝 | `#3D4A5C` | `#7E93AC` | 三强调 / 水行 / 链接(降饱和) | `BaziTheme.daiBlue` |
| 细线 | ink @ 18% | ink @ 22% | 0.5-1pt hairline divider | `BaziTheme.hairline` |
| 虚线细线(新) | inkMuted @ 35% | @ 40% | 锁定框 / 临时态虚线 | `BaziTheme.hairlineDashed` |
| 朱砂淡 | `#A83226 @ 10%` | `#C25143 @ 14%` | 选中态底色(极少量) | `BaziTheme.cinnabarSoft` |
| 破坏红 | `#A83226` | `#C25143` | 错误 / 破坏性(与 cinnabar 同值,语义独立) | `BaziTheme.destructive` |

**Dark mode 实现策略:** 走 `Color(UIColor { traitCollection in ... })` 动态色(`BaziTheme.dyn` helper),色值集中在 RootTabView.swift 单文件与本表一一对应。夜宣纸不是反转而是**暖的**(2026-09-25 暗色走查拍板,修订 08-26「冷调」):底 `#171412`、纸面 `#211E1B`、米白文字 `#EAE6DF`——暖墨黑与朱红/宣纸/米白暖色系统一;**焦墨 CTA 在暗色下反转**(米白底 + 暖墨字)。二级弱注暗色 `#8E897F` 对 paper ≈5.3:1 / cardSurface ≈4.8:1(WCAG AA)。

**五行色映射(降饱和 ~40%,进一步压向墨色):**

| 五行 | Hex | 用途 |
|---|---|---|
| 木 | `#466F46` | 木行段 |
| 火 | `#A85A42` | 火行段 |
| 土 | `#A6801E` | 土行段 |
| 金 | `#807E76` | 金行段 |
| 水 | `#3C5568` | 水行段 |

> 暗色各提亮约 20% 亮度。五行色保持"可识别但不鲜艳"。

## Spacing

- **Base unit:** 8pt(不变)
- **Density:** comfortable,水墨语言下更松——正文区左右 margin 34-36pt,阅读页更宽
- **Scale:** `xs 4 / sm 8 / cmd 12 / md 16 / lg 24 / xl 32 / xxl 48`(`BaziTheme.Spacing`,不变)

## Layout

- **Approach:** 开放布局优先——**卡片让位于 hairline 分隔**;仅 sheet / 锁框保留容器底色
- **分隔策略:**
  - 0.5-1pt hairline(ink @ 18%)做行/段分隔
  - **dashed hairline**(inkMuted @ 35%,dash [4,3])专用于锁定框 / 临时态 / 未登录框
  - 不用阴影 / neumorphism / 玻璃态(不变)
- **Border radius:** `sm 4pt`(默认)/ CTA 5pt / `md 8pt`(sheet)/ `lg 12pt`(modal);Capsule 只留给 chip
- **章节编号:** 大写数字(壹贰叁肆伍陆柒捌)圆徽——实线圆=可读,虚线圆=锁定(`NumeralBadge`)
- **付费标识:** `PaidTag`「付费」白字朱底小方标,旋转 -6°,**只此一处用朱底块**
- **Tab:** 墨物线描四枚矢量图标(`TabIcons.swift`)+ 宋体文字,tint=ink;系统 TabView + ImageRenderer 模板渲染(2026-08-30 拍板,替代原纯文字 tab;几何事实源 `~/.gstack/projects/qingqingyu-QiCompass/designs/tab-icons-20260830/finalized.html`。今日=墨圆环抱点(EnsoView 同源)/深度=三叠横墨/合盘=双环交叠/我的=未钤空心印**内半身像**;朱红不出现在 tab 层)。**2026-10-18 S5 修订 09-29 D4**:线宽统一 5.5%(今日为基准,合盘原 3.9%/我的原 4.2% 对齐;深度实心笔画不动),造型立意不变;「我的」人形改**半身像**(肩弧两端落在印框底边,原悬空弧被读成「撇嘴的脸」);今日页滚动边缘效果 `.hard`→`.soft`(去 tab 栏上方硬色带,修订 10-02)
- **每日运势 V4「一幅图为主角」+ V1 元素整合**(2026-08-30 V4 拍板 / 2026-08-31 V1 元素并入,事实源 `~/.gstack/projects/qingqingyu-QiCompass/designs/daily-fortune-art-20260830/`):第一屏 = 三行日期区(公历大字 21+周几小字/符牌图+农历·干支/短标签+关系+冲 chips 含古篆符牌)→ **3:2 五行小景水墨插画**(左右 17pt 边距,右下干支竖排+左下朱印为客户端宋体矢量叠加,不靠生图写字;暗色 2026-09-25 起换**夜景版底图**(HeroLandscape dark variant,深墨底淡白山影,修订 08-30「保持纸底」——亮画夜里像一盏灯且冷白文字压亮画不可读))→ 宜忌单行居中**入亮纸框** → AI 解读**入框**(无剩余次数)→ hairline 小注;第二屏 = 7 日历史带 + 明日预告(吸顶折叠机制随 V4 移除)。2026-09-01 起底图改**单张固定资产**(HeroLandscape,画布定稿浅绛山水):iOS 不再调生图 API,零成本/零延迟/零 IMAGE_API_KEY 依赖;后端生图端点与浅绛 prompt(v3)保留休眠,恢复动态时还原客户端接线(git 931b6b5→本 commit 之间的删除段)。**2026-10-18 今日页视觉评审(S2-S6 修订)**:左缘统一 24(宜忌 28 遗留值拔除);解读区标签列按语言 52(zh)/92(EN)+缩放兜底,**今日信号行改与事业/关系/精力三行同构**(修订 D5「左右分立」,标签 12.5 medium inkMuted + 值左对齐);标题 17→19、**收尾句改整页收尾**(短墨横 16×1.5 + 宋体 20 居中,原 caption 小灰字退役);纵向节奏:宜忌条目 9→11 / 宜忌→解读 24→40 / 标题→领域行 11→16 / 领域行 11→13 / 页脚上距 26→36;**光晕加渐变遮罩到宜忌底 +16 淡出**(解读区不再洇进光晕,修订 10-15「溢出不裁切」)+ 主光团 0.85→0.60(压「忌」朱红字的污渍感);chips 加 7pt chevron 可点提示;**页脚只留免责声明**(「乙丑日 · 偏财 · …」与头部重复,修订 10-01)。**2026-10-25 字号梯度修订**(外评 7 条,对比稿 `docs/design-ref/today-type/今日页字号梯度.html`):大字只留两处——日期数字 58→**72** + 右侧三行(meta 14/12.5/12.5)改**底部对齐数字基线**(修「星期六顶高过数字、农历离底线远」);主句 19→**24**(zh 族;EN 待走查);结语居中→**左对齐**(20pt 近占满行时居中读作多缩进一截);正文 14→**17** 行高 ≈1.65、宜忌词条 15→**17**(zh 族)+ 行距 11→9 + 表头下补 hairline;四类标签(今日解读 kicker/宜忌表头/领域行/信号行)统一 **sans 13 medium**,tracking 1.5 仅 zh 族——EN 领域行/信号行标签 tracking 0(13pt+tracking1.5 的 "Today's signal"≈109pt 超 92pt 列宽且越过缩放地板,无字距 100% 装下;kicker/宜忌表头 EN 无固定列宽保留 1.5);kicker/领域行/信号行 inkMuted,宜忌表头保留墨青/朱红语义色,EN kicker 保留全大写惯例,标签列 52→58;散文快照 16→17。**2026-12-19 改版**(修订 2026-11-21 试点,事实源 `docs/design-ref/today-v2/today-redesign.html`,口径见 Decisions Log 2026-12-19 b 条):页面顺序改为 头部 → AI 解读(进第一屏)→ 今日五行细条 → 今日信号 → 十二时辰谱 → 宜忌明日三栏 → 页脚;数字对开与纸上气泡场退役,五行改**纯色细条**(每行 28:五行字 | 3pt 纯色条,条长 = 值 / 100 | 数值 | 喜忌小标,下一句「水最旺，土、金最弱。」);解读区信号行与信号双栏合并成单行「标签列 + 值列」(标签列宽同领域行 58/92),不再随 AI 解读状态隐现;时辰谱两行(上地支 12 / 下十神短词 10);纵向节奏:头部→解读 32、解读→五行 28、五行→信号 26,其后不变;「今日解读」小标仍在主句上方,收尾句与页脚免责保留
- **深度解析「盘面小景」读查分离**(2026-09-01 design-shotgun D 拍板,事实源 `~/.gstack/projects/qingqingyu-QiCompass/designs/deep-analysis-20260901/finalized.html` 11 屏;**2026-10-01 主页按用户 mock「QiCompass Chart」重构**):主页 = **hero 四柱横排**(四列 1 : 1 : 1.35 : 1(年|月|日|时,日列加宽);干支分字渲染 25pt / 日主 34pt,**全柱五行着色**(`ElementColors` 降饱和五行色,修订 09-01「纯墨浓淡」,用户批准);en 柱下带调拼音小字;柱底 hairline 十神块(70% 列宽,日柱「日主」朱红,en 追加意译小字);日列左缘 VText 旺衰(释义点按保留);墨圆居中垫底 7% 透明度;时柱未知 → dashed 圆位可点补时辰)→ **喜忌一行**(「玄」印 30 移此 + 单行「喜 火 土 · 忌 木」分元素五行着色;从格 → 「从格 · 喜忌留空」)→ 锚句 17pt display → **命书目录**(「命书」22pt 大标题 + 右已读 x/8 + 2pt 进度条;NumeralBadge 38 实/虚线 + 章名 16.5pt + 副题 + 已读墨点 + › / 付费标 / 生成中)→ 沉底 CTA 五态(开卷/续读/解印全本/次数用尽 ghost/重读 ghost;状态派生 `HomeCTAModel`);**阅读页** = 独立沉浸页 push(**2026-11-28 版式改版:章名进顶 bar、竖章号栏与章题退役、M0 结论即标题 + 三栏十神、文末下一章取代翻章条,见 Decisions Log——下列竖章号栏/章题/翻章条口径已被取代**;自定义顶 bar 隐藏系统导航;左缘竖章号栏 36pt(2026-10-08 收窄)hairline 分隔 + 章题 30pt/副题 13 + **正文 16pt · 行距 ~1.65× · 不缩进、段间距 16pt**(2026-10-09 目标稿改版 + 2026-10-21 A′ 修订段首不缩进;小节题 20pt + 16×1.5 短墨横 / 值 16 / 注 12.5;结论句章见 Decisions Log 2026-10-21)+ 章末 closing hairline(「批」印 34 于 2026-12-19 退役)+ 底部翻章条 15pt;生成中 = 三墨点 breathe + 竖排「布算中」;失败原地重试;M4/M5 页内亮纸框两问,chip 选中 cinnabarSoft——授权场景);**细目页** = 九卡确定性数据 hairline 分节收编(`HairlineSection`:节标 14.5pt 宋体 + 右小注,边距 32,「卡片让位 hairline」在此落地;**2026-10-14 四柱表格化**(仿用户 HTML 目标稿,布局仿 HTML/颜色走既有 token:行标签列(主星/天干/地支/藏干/纳音/星运/空亡)+ Grid 逐行对齐,藏干=「干+十神」小行;日主强调=**整列 cinnabarSoft 通栏底 + 左右朱红 hairline,干支保持五行色**——修订原「日柱 cinnabar 文字」口径,与主页 hero 全柱五行着色统一;页头三行化 chips/大字日期/meta 行,hash 行移除;五行分布=细比例条+五列大数字图例+「缺」徽章;辅柱干支逐字五行着色));付费墙 sheet 挂栈根(阅读页 push 中可触发,购买成功 retryLockedV1Modules 不 pop);legacy 单文本命书 UI 移除(InterpretState 枚举保留;老缓存不清库)。设计稿④「全章待时辰拦截」按产品事实修正为 S07 语义(时辰未知日柱确定 → 免费两章照给,付费墙内引导补时辰)

## Motion

- **Approach:** 墨的物理——入场即墨迹落纸,克制而确定
- **三式标准动效:**

| 名称 | 参数 | 用途 |
|---|---|---|
| ink-in | blur 7→0,1.2-1.6s easeOut(2026-11-28 拍板去掉 opacity 淡入——`opacity:0` 挡 LCP paint,官网首页模拟 LCP 3.8s→1.1s;墨晕感不变,文字第一帧即模糊可见) | 墨圆 / 大标题入场 |
| stamp | scale 1.9→1,spring 回弹,0.5s | 印章落定(SealStamp) |
| breathe | opacity 1↔0.92,7-8s 循环 | 常驻元素微呼吸(墨圆/水印) |

- **Reduce Motion:** 全部降级为 0.3s 纯淡入或不动的静态呈现(`MotionPreferences`)
- **禁止:** 弹簧反弹( stamp 除外)、视差滚动、自动轮播、装饰性发光(不变)

## SAFE CHOICES(国内用户期待的底线)

1. **保留命理文化感** — 宋体 + 墨圆 + 朱印,文化分量比宋瓷更足,且依然不是黑金套路
2. **五行色映射可识别** — 木青 / 火赤 / 土黄 / 金白 / 水玄,降饱和但保持色相
3. **保留排盘表格结构** — 四柱 / 神煞 / 五行 / 喜忌 / 大运的信息层级符合用户心智(不因去卡片化破坏)

## RISKS(差异化来源)

1. **宋体扛全部展示层(2026-10-18 起)** — 08-26 曾以楷体求手抄孤本差异化,文楷真机目验后被否决(教科书手写体血统,软而失神)
   - **得到:** 宋刻本气质 + 屏显对比度(横细竖粗),长文阅读性更优;差异化交给 hairline/留白/朱印/竖排系统而非字体本身
   - **代价:** 与竞品宋体的字体层差异消失;单 Regular 一档,层级靠字号/浓淡维持
2. **卡片让位 hairline** — 国内 App 习惯卡片分层
   - **得到:** 留白驱动的"一卷读完",最不像软件
   - **代价:** 结构重排工作量大(分四阶段);层级感靠 spacing + hairline + 字重维持
3. **朱红退出 CTA** — 朱底按钮是行业肌肉记忆
   - **得到:** 朱印级朱红出现即有意义(付费标 / 印章 / 当前时辰),稀缺即贵
   - **代价:** CTA 依赖浓墨块的对比度,暗色下反转逻辑必须成对(inkDeep/onInkDeep)

## iOS SwiftUI 落地计划

### Step 1: BaziTheme token 换值(Phase 1,P0)

**token 名全部保留**(600+ 引用零改动),就地改值 + 增补新 token。`cinnabar` 语义注释改为「印章级专用,禁止 CTA」。

```swift
enum BaziTheme {
    static let paper    = dyn(#E7E2D5, #171412)   // 国画旧宣纸 / 夜宣纸(2026-08-31 换轨;09-25 暗色转暖)
    static let cardSurface = dyn(#F7F5F0, #211E1B)
    static let ink      = dyn(#1C1B1E, #EAE6DF)
    static let inkMuted = dyn(#77726A, #9B968C)
    static let inkMutedSecondary = dyn(#A5A098, #8E897F)  // 新(09-25 暗色提亮至 AA)
    static let inkDeep  = dyn(#17161A, #EAE6DF)   // 新:焦墨 CTA 底(暗色反转)
    static let onInkDeep = dyn(#F3F1EC, #17161A)  // 新:CTA 前景
    static let cinnabar = dyn(#A83226, #C25143)   // 印章级专用,禁止 CTA
    static let cinnabarSoft = cinnabar.opacity(0.10)
    static let jade     = dyn(#2F5E4A, #6FA08A)
    static let daiBlue  = dyn(#3D4A5C, #7E93AC)
    static let hairline = ink.opacity(0.18)
    static let hairlineDashed = inkMuted.opacity(0.35)  // 新
    // Spacing / Radius 不变;PrimaryCTAButton 内部 radius 用 5
}
```

### Step 2: 全局散点修复(代码搜索)

| 搜索 | 替换 / 处理 | 语义 |
|---|---|---|
| `cinnabar` 全部引用 | 逐个复核:强调误用 → `ink`;印章时刻保留 | 朱红语义收窄 |
| `PrimaryCTAButton` 样式 | bg `inkDeep` / fg `onInkDeep` / radius 5(尾端朱色菱形印点 2026-12-14 退役,见 Decisions Log) | 全 App CTA 浓墨化 |
| `Label(_, systemImage:)` tabItem | `Label { Text } icon: { TabIcons 模板图 }` + `.tint(ink)` | 墨物线描矢量 tab(2026-08-30 迭代) |
| `AccentColor.colorset`(#C9A03C 金) | `#F3F1EC`(launch 底色=转场底色) | 启动屏与转场无缝 |
| `WelcomeBackground` 资产 | 删除(仅 WelcomePage 引用,改原生墨圆构图) | 壁画图与新语言冲突 |
| `Capsule()` 非 chip 用途 | radius 4-5 圆角 | Capsule 只留 chip |

### Step 3: 逐模块 UI 重构(优先级 = 实施阶段)

> **落地状态(2026-08-26):四阶段全部完成并合入 main(merge d9d99d2;Phase 提交 909edbe / ce925f2 / b77d63b / b2e63c5),每阶段 161 测试全绿。**

| 阶段 | 模块 | 主要工作 | 参考 | 状态 |
|---|---|---|---|---|
| Phase 1 | RootTabView + BaziTheme + BaziFont + PrimaryCTAButton + 新组件 InkKit/SplashTransitionView | token/字体/CTA/tab/启动转场 | variant-c-shuimo.html | ✅ |
| Phase 2 | Onboarding O1-O4 + DailyFortune T1 | O1 墨圆承接(删壁画图) / O3 墨圆布算 / T1 去卡重排;**O2 表单与 O4 揭晓为 token 携带**(结构重排遗留) | onboarding-o*.html / daily-t1.html | ✅(含遗留) |
| Phase 3 | DeepAnalysis 捌章卷轴 + PaywallView + 阅读页 | NumeralBadge 行 / 「解」印 sheet;**朱字批语未做**(需 prompt 输出,动 prompts.py 触发 evalkit 守护栏须先跑基线);2026-09-01 盘面小景重排:主页 hero+目录 / 沉浸阅读页 / 细目页(见 §Layout) | deep-p1..p4.html + deep-analysis-20260901/finalized.html | ✅(含遗留) |
| Phase 4 | Compatibility H1-H3 + Profile M1/M2 | 对卡/合印/定性网格/命主块;**双柱合印中轴与 M2 引导盒为 token 携带** | hepan-*.html / mine-*.html | ✅(含遗留) |

**新组件(Shared/InkKit.swift):** `VText` / `EnsoView` / `SealStamp`(自 OnboardingView 迁出) / `PaperGrain`(Canvas 确定性噪点) / `NumeralBadge` / `PaidTag`;**Shared/SplashTransitionView.swift**。新文件须 pbxproj 4 处登记一致 24 位 ID(objectVersion 56)。

### Step 4: 验收清单(2026-08-26 核对)

- [x] 每阶段 xcodebuild build + 全量测试绿(161/161 × 4 阶段;commits 三段式 Why/What/Impact)
- [x] `cinnabar` 零 CTA / 零大面积底色使用(全 App grep 清零,仅印章级授权场景)
- [x] 所有 CTA = inkDeep 底 + onInkDeep 字(暗色正确反转)
- [x] Kaiti SC 在模拟器真实渲染(非系统回退;截图核对)
- [x] 竖排文字全部走 VText;章节编号全部大写数字
- [x] 开机转场:冷启动墨圆 ink-in → 玄印 stamp → 1.65s 淡出,全程 allowsHitTesting(false),reduce-motion 静态降级
- [ ] Dark mode 夜宣纸全页走查(转场/欢迎/浅深截图已核,余下三 tab 深色人工走查待用户验收)
- [x] `WelcomeBackground` 引用与资产清零
- [x] 对照 docs/design-ref/shuimo/ 逐屏核对(对照板:`~/.gstack/.../compare-ios-vs-html.html`,结构性还原 8 屏 / token 携带 6 屏 / 未做 1 屏)
- [ ] **英文 locale 走查**:宋体(思源宋体子集)拉丁字形与 VText 竖排的英文适配(见 Decisions Log 待办;字体 2026-10-18 晚起为宋体,原 Kaiti)

## Decisions Log

| Date | Decision | Rationale |
|---|---|---|
| 2026-07-13 | 初始设计系统创建(宋瓷极简) | design-consultation 基于 EUREKA 推导 + 竞品研究 |
| 2026-07-13 | 砍掉黑金渐变 / Songti SC 扛标题 / 朱砂替代金 CTA / 五行降饱和 | 反向操作国内命理套路 |
| 2026-07-22 | paper 宣纸米 `#F5EFE1` 调浅为 `#FDFCFA` | 留白驱动,暖色收进卡片 |
| 2026-08-01 | Copy voice 不进 DESIGN.md | voice 归 prompt 工程范畴,视觉与文案解耦 |
| 2026-08-26 | **换轨:宋瓷暖白 → 水墨孤本** | 7 轮 design-shotgun 全旅程探索(开机页/onboarding/今日/深度付费/合盘/我的),黑金/星空/国潮均未入选,两轮内部迭代回到最留白原案——留白审美是稳定硬约束。事实源 `docs/design-ref/shuimo/approved.json` |
| 2026-08-26 | 朱红退出 CTA,降为印章级点缀 | 「极少量高饱和点缀」原则;CTA 一律浓墨(inkDeep/onInkDeep 成对,暗色反转) |
| 2026-08-26 | Songti SC → Kaiti SC(楷体)全展示层 | 孤本手抄气质;竖排/批语/大写数字为品牌指纹 |
| 2026-08-26 | 卡片让位 hairline;dashed 锁框;纸纹 Canvas 确定性噪点(不引入图片链路) | 开放布局 + 零新依赖 |
| 2026-08-26 | **待办:英文 locale 字体路由**——Kaiti SC 拉丁字形偏楷书衬线,英文正文可用性待验证;方向:display 中文 Kaiti / 英文回退系统 serif;body 英文走系统 sans;VText 仅用于中文(英文横排,沿用 SutraView locale 分流模式);印章/品牌字(玄机问道/玄/解/合)保持中文不翻译(决策 7 术语族) | i18n v1 中英开口子(2026-08-12)与新字体体系交叉,落地前须英文截图走查 |
| 2026-08-26 | T3 签纸分享卡 backlog(不做入 v1 换装) | 分享卡是图片生成新功能,与换装解耦;今日首页用 T1 墨白节奏 |
| 2026-08-31 | **paper 冷灰宣纸 `#F3F1EC` → 国画旧宣纸 `#E7E2D5`(全 App)** | 今日运势 V1 画布(daily-fortune-20260830)拍板:「底暗框亮」浮框结构(cardSurface 纸面浮起)依赖压暗一档的暖调底;全 App 换轨避免 tab 切换底色跳变。Dark 夜宣纸不变 |
| 2026-09-01 | **深度解析改「盘面小景」读查分离**(hero+捌章目录 / 沉浸阅读页 / 细目页;§Body 古籍排版首次落地) | design-shotgun 5 方向对比 D 5/5 直选;长文排版是核心诉求;legacy 单文本命书 UI 随之移除 |
| 2026-09-24 | **glass-v2 EN 配方修订:Menlo 等宽条目作废** → EN 图内宜忌条目与列头同走系统 serif(New York 系);`BaziFont.mono` 删除 | 外部评审 6 条之一「一屏约 5 种字体,等宽与水墨不搭」;字体收敛到衬线一族(图内宋/文中楷分层不变)。同轮拍板:AI 失败降级引擎模板文案+静默重试、EN 冲 chip 用生肖动物名(Clashes with Goat)、宜/忌列头 EN 注音 yí/jì、Do/Don't EN 词表重写(去合规手册腔)、首页命名保留「每日运势」 |
| 2026-09-25 | **每日 hero 三处打磨**(外评小项收尾):飞鸟连体双拱改两只分离错落简笔并上移 y89→72(「24 下不明波浪线」误读);hero 底缘 78%→93% 线性融纸(山水下边缘与宜忌文字糊);「我的」tab 未钤空心印加印心极简人形(头点复用今日中心墨点语言+肩弧,「印中有我」) | tab 高频位不应依赖品牌语境才能读懂;印章立意保留(印面仍无字),形制微扩属 tab-icons-20260830 方向 A 的演化 |
| 2026-09-25 | **暗色模式走查修订(外部评审 11 条逐项核实,18.3+26.5 双 runtime 实拍)**:①夜宣纸冷调 → 暖墨黑(paper `#141317`→`#171412` / cardSurface `#1E1D23`→`#211E1B` / 文字冷白→米白 `#EAE6DF`,修订 08-26「冷调」决策);②二级弱注暗色提亮至 AA(`#6E6A62`→`#8E897F`≈5:1);③EN 字体两族纪律成文(§Typography);④hero 暗色改**夜景版底图**(修订 08-30「保持纸底」——当时未虑及亮度刺眼+冷白文字对比);⑤iOS 26 `toolbarColorScheme(.light, for: .navigationBar)` 泄漏致滚动后标题对比塌+tab 选中 tint 解析为暗值 → 全 App 移除(18.3 无此泄漏);⑥登录按钮随 colorScheme 切官方样式(Apple `.black`/`.white`,Google `.light`/`.dark`) | 暗色此前只是 token 反转未整体设计;评审「标题黑字/选中更深」为 iOS 26 特有(18.3 不复现),根因单一。Liquid Glass tab 栏滚动透视维持系统行为(静止位实测让位);中英混排归 i18n T2-T6 轨道 |
| 2026-09-28 | **每日运势设计评审修复(外评 S01-S06)**:宜忌词表⟷失败兜底模板一致性守护入测试(劫财宜「结伴/Team Up/Take the Lead」等 7 处换词);失败态小注改「以上为今日通用参考」口径,原始错误移入 a11y hint + VM 日志;hero 内容内边距 4→20 与解读卡左缘对齐(列距 34→24 补宽);EN 解读小标改全大写 latinCaps + tracking 2(大字距只留给全大写);hero 新增四边融纸层(顶/左右窄渐变压纸,消矩形硬边);关系 chip 朱红违规改 ink + hero chips Dynamic Type cap large + VoiceOver label 补读冲 | 见 docs/每日运势设计评审修复-slices.md;飞鸟删除/导航标题/十神 chip 解释/「Rob Wealth」译名等 5 项未拍板不做 |
| 2026-09-29 | **每日运势评审第二轮(D1-D5 全拍板落地)**:①hero 飞鸟层删除(两次打磨仍被外评读成乱码,视觉减法);②四 tab 去系统导航标题,栏本身保留(合盘「编辑名单」按钮在栏上;二级页/ sheet 标题不动);③十神 chip 点开释义小卡——确定性静态表 `HeroShiShenNotes` 11 键三语(键集合=BaziTerms.tenGods,偏官=七杀同文),LLM 不参与;VO 命名 action(`dailyfortune.shiShenNoteAction`)与 chip 双入口同源;S01「宜词不落告诫半句」守护升格三语(含 EN 子串比对);④劫财 en 译名 Rob Wealth→Wealth Rival(backend/iOS 术语表同步,Joey Yap 体系显式例外,check_term_sync PASS) | 见 docs/每日运势设计评审修复-slices.md「已拍板项」;D4 Chart tab 图标维持 tab-icons-20260830 定稿不换 |
| 2026-10-01 | **深度解析主页按用户 mock「QiCompass Chart」重构**:四柱竖列 → 横排四列(1:1:1.35:1,日列加宽);hero 干支全柱五行着色(修订 09-01「纯墨浓淡」,用户批准——五行色是既有降饱和色系用途扩展);喜忌从右下竖注改为「玄」印 + 横排一行分元素着色(玄印从 hero 左下移入此行);锚句 15→17pt display;命书目录小标改 22pt 大标题(命书/The Book)+ 已读 x/8 + 2pt 进度条;章节行放大(徽 30→38 / 章名 15→16.5 / 行距 15 / 可点行尾 ›) | 用户提供 HTML 目标样式稿定稿效果;同轮拍板:拼音维持 EN-only(mock 为 EN 稿)、章节行保持点进阅读页(不做行内摘录展开)、tab/CTA/chainBanner/细目/补时辰/S5 释义语义全部不动 |
| 2026-10-02 | **Today hero 裁顶部空天 916:1000→916:780 底对齐 + 落款 16→22 + 宜忌融纸提前 + iOS 26 scroll edge effect** | 外评「画卡上部太空」部分采纳(方案 docs/today-hero-留白修复-plan.md):实测山顶在全图 38%(资产注释 25% 系设计意图与成品不符),顶部 ~135pt 空天无内容撑持;裁顶后山顶落新卡 ≈20.5%,水面倒影/宜忌像素不动。同轮:落款适度放大 1.4×(不加印章,D1 不变)、融纸 0.66→0.46 三停点(像素剖面数值验证宜忌 2/3 行最坏对比 ≥12:1)、tab 透字走系统 scrollEdgeEffectStyle(.hard) 不手写渐变;LLM 标题进画当题字**未采纳**(异步跳变+违 D1,前提见方案 §5) |
| 2026-10-06 | **Today hero 暗色裁切修正:底对齐 → 按外观分道(亮 .bottom / 暗 .center 居中)** | 10-02 底对齐按亮图空天标定,漏了暗图:夜景无空天,山脊在全图 24-25%(清晰轮廓 L>70-80 像素剖面复测),底对齐把山脊裁进卡顶 0-14% 纸色渐隐区(edgeFadeLayer)——山被横截洗掉,复现 09-28「顶部矩形切边」;暗图底部 88% 以下纯黑死水(亮像素 0),居中裁(顶/底各 110)山脊落 ≈16-18% 与亮色 20.5% 呼应、月光倒影 56-86% 回到接近原 916:1000 构图。对比度复核(全图层合成+WCAG):宜忌正文行 1-3 全 ≥4.5:1,行 2/3 仍 ≥12:1,10-02 承诺不破;表头 宜/忌(墨青/朱红)两种裁法下均未达 4.5(暗 1.3-3.4 / 亮 3.4)——预存正交问题(jade/cinnabar 既有 dyn 值,非裁切引入),不在本轮范围。视觉模型双盲复核居中版「山脊完整、山水 6:4、可直接采用」;裁切对齐属布局参数(10-02 已定),底图/滤镜逐像素不动约束不破;截图验收(3 屏宽×亮暗×三语)仍归用户清单 |
| 2026-10-09 | **深度阅读页排版按用户 HTML 目标稿「QiCompass Chart Redesign」改版(仅字体/字号/层级,结构与交互不动)**:章题 21→30 tracking 3→1 / 副题 10.5→13 / 小节题 15→20(短墨横 12×1.2→16×1.5,tracking 3→1;嵌套 13→15.5)/ 值 14.5→16 / 条目 14.5→15 / 条目题 14→16 / 注 11→12.5 / 正文行距 2.15×→~1.65×(EN/zh 统一密度,废止 2026-10-08 分档)/ 章末 closing hairline +「批」印 26→34 / 章首 hairline 去右端 34pt 缺口收满幅(与章末 closing 对称)/ 翻章条 11.5→15 / 小节间距 20→28、节内 11→16 | 用户提供 HTML 目标稿定稿效果(排版问题三连:字号偏小/层级不清/行距过疏);首行缩进 2em 保留;左缘章号栏 36pt 维持 10-08「收窄」拍板不动;据/注维持静态单行(目标稿的 disclosure 折叠属交互变更,不在本轮) |
| 2026-10-14 | **Today hero 换 B「光晕」:浅绛山水玻璃画卡 → 流日五行色柔光晕 + 竖排「今日一签」** | 用户在设计画布「今日页 · 窗影改稿」A/B/C 中选 B,只换 hero(头部/chips/解读不动)。光晕色确定性取自流日天干/地支五行 + 首个喜用信号;一签按流日十神静态表(zh/繁/EN,EN 横排);宜忌双列移到光晕下。**破例**:光晕为 RadialGradient+blur 色团,属「禁止渐变」的 hero 艺术层豁免(非页面背景);字体保持楷体(B 稿思源宋体不采纳);五行强弱竖条因后端无分布数据未做;HeroLandscape 资产暂留未删 |
| 2026-10-15 | **光晕改用独立饱和色板 + 伴色;取色规则改为「喜用命中优先、否则我生 + 我克」(修订 10-14 取色:副=地支五行/小=喜用信号作废)** | 2026-10-15 用户五行光晕视觉规格(方案 docs/today-hero-光晕配色-plan.md):新增 `HaloColors`(每行五行主色+伴色共 10 色,比 ElementColors 饱和,亮暗同值、暗色只压透明度 0.55;ElementColors 不动);四团光 = 主光 main/伴光 tint/辅一/辅二,尺寸与中心按 390×420 设计坐标系换算,不透明度 0.85/0.70/0.55/0.50;漂移补 scale 1→1.05(半程 6.0/6.8/5.6/7.4s 近似错相,禁 .delay)。**未采纳**:规格底色 #F1EEE8(页面底保持 #E7E2D5/夜宣纸)、颗粒 PNG(RootTabView 已全局 PaperGrain)、LLM 出 palette(prompt/版本零变更)、五行强弱条(后端无当日分布数据)、「宜借/气偏旺」提示语(宜借属喜忌判断,只来自后端规则引擎,选色推法不落文字) |
| 2026-10-15 | **Today hero 去「今日一签」,光晕改为头部 + 宜忌的衬底(贴 B 稿)** | 用户对照画布 B · 光晕与 iOS 实机后拍板:B 稿没有签文,iOS 多出的两句竖排签文删除(`HeroDailyLot` 及测试一并移除);光晕不再占 340pt 独立舞台,改为头部 / chips / 宜忌区的 `.background`(全屏宽、420pt 高、顶边低于头部 34pt、溢出不裁切),宜忌紧跟 chips(上间距 30)。光晕色板 / 取色规则 / 四团光参数 / 动效不变。光晕「禁止渐变背景」例外范围不扩大:仍只是页面顶部的 hero 艺术层,页面底色纯色宣纸。B 稿的五行竖条与「宜借」提示语仍不采纳(理由同 10-15)。 |
| 2026-10-18 | **今日页视觉评审修复 S1-S7(用户全部拍板;方案 docs/今日页视觉评审修复-plan.md)**:①字体真相——楷体/宋体是系统**可下载**字体,真机默认不带(探测实证)而模拟器自带,iOS 27 真机 Apple 下载 API 0 字节空成功 → **S1b 同日落地:打包霞鹜文楷 Regular + 文楷 TC(zh-hant 腿)+ 思源宋体子集 QiSongti(图内宋,OFL 保留名故改名)**,探测序打包优先/系统回退,S1a 下载机制退役;②左缘统一 24 + 标签列 zh 52/EN 92 + 今日信号行与三行同构(修订 D5「左右分立」);③收尾句改楷体 20 居中 + 短墨横整页收尾,标题 19,纵向节奏拉匀(修订 09-07 后「上挤下空」);④光晕渐变遮罩到宜忌底淡出 + 主光团 0.85→0.60(修订 10-15「溢出不裁切」);⑤Tab:滚动边缘 .hard→.soft(修订 10-02)、图标线宽统一 5.5%、「我的」人形改半身像(修订 09-29 D4,造型立意不变);⑥chips 加 chevron;页脚只留免责声明(修订 10-01);⑦daily prompt v5:headline 零括注/全文至多一处括注/禁文言缩略(修订 v4 首现括注规则,三语) | 真机截图 + 外部 AI 评审 13 条(A-M)逐项核实:字体未生效是「模拟器验收盲区」结构性问题;其余均为可量化的对齐/节奏/层级缺口。S5「我的」半身像留用户目验确认;文楷手写感比 STKaiti 更软,楷体视觉基调整体更换为霞鹜文楷一家 |
| 2026-10-18 晚 | **全宋体:主字体楷体(霞鹜文楷)→ 宋体(思源宋体子集),文楷退役(修订同日 S1b 与 08-26 楷体决策)** | 用户真机目验 S1b 后否决文楷:「没有宋体那么好看」。根因:文楷血统是 Klee One(日本小学教科书手写体),软/圆/铅笔感,与模拟器时代校准的 Apple Kaiti SC(书法楷)气质不同;且真机同屏对照组 = hero 图内宋(QiSongti)vs 文中楷,宋体胜出。落地:QiSongti 从图内宋专用 799 字扩为 **GBK 全汉字 + App 全词条**(防命主名缺字);zh-hant 腿新增 **QiSongtiTC**(Big5);文楷 SC/TC 41MB 退役,字体总量 ~41MB→~14.4MB(SC 8.61 + TC 5.76);「图内宋/文中楷」分层(08-31)消解为单族;`tools/build_songti_fonts.py` 单一事实源 + 硬性字符校验护栏(§Typography);设计叙事「手抄孤本」→「宋刻孤本」,竖排/朱印/墨圆指纹不动 |
| 2026-10-21 | **命书阅读页段落排版 A′「结论即标题,段首不缩进」(修订 2026-10-09「首行缩进 2em 保留」)** | 用户在四版对比稿(docs/design-ref/mingshu-paragraph/对比稿.html)中拍板 A′。口径:①正文**全部章节**去段首全角空格缩进(M0-M7 结构化渲染 + 散文回退态),分段靠段间距 16pt,文内换行经 `ChapterContent.leadParagraphs` 拆段(单源实现,两渲染路径共用);②**结论句 21pt**(原 17pt)tracking 0.5 行距 ~1.5×,与下方正文间距 14pt——宋体单字重靠字号+浓墨分层的强化;③**章内含任一结论句即本章所有小节题统一降小标**(同日 review 修订,原按节判定——模型偶发漏写某节 headline 会让该节回退 20pt 大标题,同章两种样式混排):12.5pt inkMuted tracking 2 + 前置 12×1 短横(原 20pt + 16×1.5 墨横);④含结论句章节小节间距 28→**44**(只用留白不加线),老缓存章节(无 headline)零变化;⑤M0 `core_loop.leak` 模板 v11 起固定三段(\n 分隔:代价/何时会变/现在怎么做),配合 ② 的拆段渲染。不新增颜色、字重、字体;M1-M7 除去缩进外视觉零变化 |
| 2026-10-25 | **今日页字号梯度「大字只留两处:日期 72 与主句 24」**(修订 2026-10-18 S2-S6 的字号层级;依据 = 外评 7 条 + 对比稿 `docs/design-ref/today-type/`) | 外评:四级字号挤 19-27pt 层级打架 / 宜忌表头与词条同大 / 结语居中占满行像歪了 / 全角逗号洞 / 样式 8-9 种 / 日期区错位 / 冲 chip 半角括号。口径:①日期数字 58→**72**,右侧三行(星期 14 medium ink/月年·农历 12.5 inkMuted)由顶对齐改**底部对齐数字基线**(alignmentGuide .bottom→firstTextBaseline);②主句 19→**24** 行距 ~1.5(zh 族;EN 19 待真机走查,沿 A′ S3 先例);③结语(reminder)**居中→左对齐**,墨横随左,上距 40→44;④正文 14→**17** 行高 ≈1.65、散文快照 16→17;⑤宜忌词条 15→**17**(zh 族;EN 15 不动)+ 行距 11→9 + **表头降统一小标**(原 serif 16 → sans 13 medium tracking 1.5,保留墨青/朱红语义色)+ 表头下补 hairline;⑥**四类标签统一一种**:今日解读 kicker/宜忌表头/领域行/信号行 = sans 13 medium,tracking 1.5 仅 zh 族(EN 领域行/信号行标签 tracking 0——13pt+tracking1.5 的 "Today's signal"≈109pt 超 92pt 列宽且越过 0.85 缩放地板;kicker/宜忌表头 EN 无固定列宽保留 1.5;review 修复);kicker/领域行/信号行 inkMuted,宜忌表头保留墨青/朱红语义色(修订 D5「全屏唯一字距标签」与 09-28 S04 中文 10+4pt 口径;EN kicker 保留全大写惯例),标签列 52→58;⑦信号值 12→13。不新增颜色/字重/字体;chips 与页脚不动。主句拆两行去逗号 = prompt v6 范畴(随 S2 落地),本批 iOS 侧先行;**2026-10-25 b**:宜忌与解读之间插入「**今日五行**」五根条(S3,翻案 10-15 未采纳,口径见 Decisions Log 同日条) |
| 2026-10-25 b | **今日五行条复活——翻案 2026-10-15「五行强弱条 + 宜借/气偏旺提示语未采纳」**(依据 = 用户拍板 B 稿五行块 + 数据版对比稿 `docs/design-ref/today-type/今日五行条.html`) | 10-15 砍它的两条理由均不再成立,显式翻案:①「后端无当日分布数据」→ 本批补齐:引擎新增确定性纯函数 `compute_day_element_strength`(流日天干 ×1.0 + 流日地支藏干 主1.0/中0.5/余0.25 + 月令地支藏干 ×2 当令加倍,归一化最高=100;藏干表用 lunar_python EightChar hideGan 单一事实源,键序木火土金水后端锚定),随 daily response 透传 `day_element_strength`,三锚点回归锁(2026-10-24 辛未/戌月 = 土100金67火33木8水0;11-25 癸卯/亥 = 水旺;2027-02-04 甲寅/寅 = 木旺);②「宜借属喜忌判断,只许规则引擎出,选色推法不落文字」→ 宜借标/hint 改引 **day_signal ↑(引擎产物)**,气偏旺 = 分布最高项(纯历法)——均不经光晕选色推法(我生/我克仍只取色不落字,10-15 该约束对光晕层继续有效)。附带口径:光晕主色 = 流日天干五行、条形图过旺 = 当令加权最高项,两者语义不同(气色 vs 力量)**有意并存不强统一**(今日金/土不同即为例);零高度条诚实保留(今日无水 = 空轨道);iOS `DailyElementStrengthSection` 落在宜忌→解读之间(上距 44),标签走统一小标口径,条色 HaloColors,Optional 解码老快照整块隐藏 |
| 2026-10-28 | **Dynamic Type 全 App 不跟随(v1 明示决策)** | 双轮设计审查(mobile-ios-design + swiftui-expert-skill)H1 项拍板。现状核实:全链固定字号(BaziFont 无 `relativeTo:`、62 处 `.system(size:)`、无 `dynamicTypeSize` cap——09-28 曾为 hero chips 落 cap,随 10-01 Today 页定稿重构已不在码中),iOS「更大字体」设置全 App 无效。维持理由:A′ 排版体系(结论句 21pt/小标/44 间距,2026-10-21)按固定字号手工调级,四柱 Grid/竖排 VText/chips 换行策略均假设现字号,跟随 = 全布局重验证;v1 无真实用户反馈校准此投入。**v2 首杠杆路径已定**:命书阅读页新 `readingBody()` API(`.custom(name, size:, relativeTo: .body)`)+ 页级 `.dynamicTypeSize(...accessibility2)` 封顶,只动 ChapterReadingView/ChapterContentView,触发条件 = TestFlight/付费用户可读性反馈,触发即做;全量跟随(重调 A′,周级)不做。技术前提已核:打包思源宋体子集可 `relativeTo:` 跟随,字体打包不构成障碍。同轮审查代码修复(P1 今日页滚动探针过阈化 + H2 问事窗命中目标 44pt,24a33a8)已合 main |
| 2026-10-28 b | **inkMutedSecondary Light ≈2.0:1 维持(审查 H3 拍板;Dark 09-25 已调 AA,Light 不做对称调整)** | 双轮审查 H3。核实:Light `#A5A098` 在宣纸 `#E7E2D5` 上 ≈2.0:1、inkMuted `#77726A` ≈3.7:1(WCAG AA 小字 4.5:1 参照);调用面约 110 处,功能性与装饰性混用(出生表单/城市选择**占位符**、表格列标、评估卡标签 vs 「润金」竖排/页脚免责声明/latinCaps 小签)。维持理由:暖宣纸上「两档弱注层级清晰」与「两档均可读」不可兼得——secondary 拉到 ≈3:1 需深至 ≈#7E7970,与 inkMuted(3.7:1)层级挤死;占位符低对比属平台惯例;无用户反馈前不动 token。**首杠杆已定路径**:可读性反馈出现时,优先把功能性用例(表单占位符类)升 inkMuted(改调用点、不动 token),装饰性弱注维持耳语;若改 token 值须整轮真机目验(110 处同变,单点改动全局生效) |
| 2026-11-03 | **今日问事框窄条化:四段大卡 → 单行窄条(与 tab 栏同宽)** | 用户四轮 HTML 目验定稿(`docs/design-ref/today-type/今日问事-窄条.html`:稍窄→同宽→去虚→量化拍板「透底+减影」)。口径:高 44 / 左右边距 14 与 tab 栏对齐 / **radius = 高度一半(Capsule)——「Capsule 只留 chip」显式扩位:浮动控制条属与系统 tab 栏同语言的新形态类目**(非卡非 chip);一行 = 墨青灯点 + 问事 + 竖分隔 + 短引导 + 余额签 + ›;**虚一档** = cardSurface 0.86 不透明度(纸色透上来,边界对比弱半档)+ 影 ink 0.08·radius 13·y 10(秤砣比 tab 轻半档),**不描边**(细描边箍浅色窄条读作勾出来的框/临时态,四副量化配方中未取);候选 chips 与「展开对话」脚注随卡退役——候选只在聊天页开场携带;0 次加购态同形一行(标题位「问事次数已用完」+ 尾部加购签,点条弹购买墙);composerLine 三语改短(zh「%@当值 · 有事来问」/ zh-Hant「%@當值 · 有事來問」/ en "%@ day · your move");一行放不下时 **ViewThatFits 先掉余额签保引导完整**(同轮 review 拍板 A:退化确定性 = 放不下不显示不截断;zh 余量 ~40pt 永不触发,**EN 为常态触发**——带余额整行实测 ≥426pt 屏宽,标准机型(375-402pt)不显余额仅 Plus/Max 可显,余额仍见聊天页 header 且 VO 标签恒播报);余额键 en 补复数变体("%ld question left"/"%ld questions left");VO 标签改组合播报(打开问事对话+剩余 N 问 / 次数尽状态+加购动作) |
| 2026-11-04 | **今日问事多会话方案定稿:左上三叠横墨 → 左滑「问事录」抽屉;今日线可聊/往日线只读/不跨天续聊** | 用户目验 `docs/design-ref/today-type/今日问事-多会话.html` 定稿(可交互方案稿,浏览器真点认可)。口径:①聊天页顶栏左端**三叠横墨钮**(沿用「深度」tab 线描语言、中画略重,与右上 ✕ 对称的 30pt 描边圆钮,不引入系统 hamburger 图形)→ **左滑抽屉**(78% 宽,纸面浮层 + 压暗层,标题「问事录」与「命书」同族书卷命名);②**每次对话一条**:标题 = 首问截断自动命名(确定性,不烧 LLM)、副行末轮预览、当前条 = 墨青灯点 + 淡墨底(与窄条灯点同语言)、右上「＋ 新开一问」;③**生命周期拍板**:今日线可聊 / 往日线只读 / **不跨天续聊**——盘面每日换,旧线回答踩旧盘,续聊「昨天的盘说X、今天的盘说Y」语义打架,且后端作答端点把上下文钉死今日盘(prompt 版本/缓存键/计费口径全重拍),往日价值在回看不在续问;④交互:窄条点开 = 最近一条(无会话则新开);每线独立 ≤20 轮(服务端契约本来如此);计费照旧按问题计;跨午夜当前线转只读 + 提示换日;换盘抽屉只显当前盘会话;⑤数据:SwiftData `AskConversation`((contentHash, dateKey) 双键 + 消息子实体),顺手修掉「杀 App 丢会话」既有缺陷(现单会话仅内存);**后端零改动**。落地未做,切片 S1 模型迁移 / S2 顶栏钮+抽屉 UI / S3 切换+新开+只读态+跨午夜 / S4 真机走查,待用户开工令 |
| 2026-11-06 | **问事多会话落地修订:11-04 定稿的三处事实校正(只读判定 / 数据形态 / 陈旧页死控件)** | 双 review(Three Check + code-review-expert)对 56a8513 落地批的补记。①**只读判定 = `AskDayKey.isPastDay`(早于墙钟今日才只读),非「≠ 今日」**——`zi_next_day`(APIClient 硬编码产品默认)23:00 滚日窗口 23:00–00:00 页面 businessDate 已前移而墙钟未跨日,该窗口新线踩的是已解锁的新盘必须可聊,判 `!=` 会每晚一小时全部 born-readonly、「+ 新开一问」成死控件;模型 isReadOnly / store 归组与 resolveRecord / 抽屉往日签四处同源。②**数据形态**:11-04 定稿写「消息子实体」,落地为 **JSON payload 列**(`AskConversation.messagesData`,D1 哲学同 DailyFortuneSnapshot 易变结构:整取整存免关系排序/级联删除簿记,SwiftData to-many 无序是纯负担),SchemaRegistry 登记。③**离线陈旧页**(页面日落后墙钟日)新线必只读,「+ 新开一问」chip 按 store.canStartNewThread 隐藏(pageDateKey 由 syncDay 注入)。S1-S3 已合 main(56a8513),S4 真机走查待做 |
| 2026-11-15 | **章末「说得准吗」反馈控件定稿:B6 极简 × B9 三拍退场(HTML 对比稿 12 画框 5 轮拍板)** | 对比稿 `tmp/chapter-feedback-compare/`(A 现状 + B1-B9 结构变体 + C1/C2 定稿候选,全部可交互)。**定稿口径**:①位置 = 章末落款行左侧,与「批」印同一行、同一条 closing hairline,每章一组,仅在 `.ok` 正常成文态出现(与批印同生命周期);②静默态 = 只放「准 · 不准」两词,11.5pt 墨灰 tracking 1 纯文字,**无问句无底色无边框**(拍板 B6:刚读完一章的人不需要被问);③选中态 = 点中字浓墨、另一字退淡墨、中点最淡,**不用朱红**(旁边已有一枚印);④**三拍反馈**(拍板修订 2:选中即消失无回执 =「点下来跟失败一样」)——选中标志停拍 ~0.4s → 词组位换「收到」小字(ink-in 淡入)→ 停 ~0.9s 整组消失,章末回到批印独处,**不留常驻回执**(「已记·准」被否决);⑤「不准」= 展开小节 chip(**单选、无提示词、无确认按钮**,拍板修订:「既可多选又可不选」提示与「收起」按钮均砍),选中一枚即三拍收场;展开态再点「不准」= 只记总评收场;⑥反馈一次性:本地标记(ChapterFeedbackStore,UserDefaults,超 2000 整清),选后不可改、本章不再显示;⑦触觉 = 有效点击 HapticEngine.light(真机层,HTML 演示不了);⑧上报 = 后端 `POST /api/interpret/feedback` 落 chapter_feedback 表(prompt_version/provider/model 由后端从缓存行 best-effort 反查,客户端只报展示层事实),免鉴权幂等,IP 日限 100。**不采纳**:B2 分离式(多占一行)、B5 合并式(M1-M7 无据折叠区两章结构不一致)、B7 竖排式(问句立答案躺,真机待验不急于 v1)、B8 量表式(调研工具语言与命书气质冲突,五档数据对两动作是浪费)、朱点小圆点选中回执(B9 原案,被「整组消失不留痕」覆盖)。视觉零新增:无新色、无新字体、chip 复用 Capsule+hairline 语言 |
| 2026-11-21 | **今日 tab 视觉改版试点:暖白纸 `#FAF8F2`(仅今日 tab,`todayPaper` token;Dark 仍夜宣纸)+ 数字对开(峰/谷 64pt 宋体数字)+ 纸上气泡场(五行力量五枚淡染色圆)+ 编辑导语下半(信号双栏/十二时辰谱/宜忌明日三栏)。光晕 hero(HaloBackdrop)与五行条(DailyElementStrengthSection)退役出布局,代码保留;HaloColors 转为气泡/对开取色源。宜忌沿用 HeroYiJiColumns 静态十神查表(不换后端黄历)。事实源 `docs/design-ref/wuxing-styles/11-merged.html`(Mobbin 三方向组合,用户四项拍板);测试 TodayVizLayoutTests 11 例守护判定序迁移 | 用户在 Mobbin 风格探索(五流派 × 变体 × 三组合)后拍板;72pt 大日期保留(10-25 字号梯度锚点不动);试点验收后再决定纸色是否推全局 |
| 2026-11-24 | **改名 KnowFate · 观命:品牌印玄→观,内部标识全不改** | `docs/App改名KnowFate设计决策.md`(S01 核查:初定「知命」与同品类产品撞名放弃;中文名「观命」按「应能通过保存」推进,**未经 App Store Connect 实测**(2026-11-27 外评更正:S06 真机走查/ASC 提交时实测;英文名「KnowFate - Chinese Astrology」已定))。现行规范段落同步:标题、品牌印、KNOWFATE 字距标(本表);历史条目里的「玄」「QiCompass」保留(当时事实)。Memorable Thing 不变(宣纸、焦墨圆、一枚朱印、一行竖排宋体) |
| 2026-11-28 | **命书阅读页版式改版「结论即标题 + 三栏十神」(修订 09-01 左缘竖章号栏 / 10-08 顶 bar 去中央章题 / 10-09 章题 30pt + 底部翻章条)** | 用户在「人生主线排版对比」四版稿(`docs/design-ref/mingshu-layout/对比稿.html`,现在/重排/从零设计/结论即标题)中选第三、四版合并改造。**版式取稿、颜色不取稿**:稿为暗底旧金,落地仍走水墨 token,旧金不进;唯一朱红 = 问句引子前 18×1 短线(DESIGN.md 已授权的「聚焦线」)。口径:①**章名收进顶 bar**:‹ /「壹 人生主线」15pt 宋体绝对居中 / 目录;正文不再有 30pt 章题(各态统一),10-08「与正文大标题复读」的顾虑随之消失;左缘 36pt 竖章号栏退役,章号改为正文右上 220pt 淡墨水印(ink@4%,breathe,读屏隐藏)。②**含结论句章(M0 v9+)首节升开篇**:问句引子 13.5pt inkMuted + 朱红聚焦线 → 结论句 **28pt**(全页最大字;其余节结论句仍 21pt)→ **十神分层格** → 展开段 16pt;副题不显示(问句接替进门作用)。其余章副题改为同款章首引子。③**十神分层格**:main_axis.dominant/secondary/latent 从「据」折叠上移为三栏(上下 hairline + 栏间竖 hairline,等高);层名 11pt / 十神名 21pt(en 15pt;主导 ink、次要潜伏 inkMuted,强弱只靠墨色,不加条形/新色)/ 单名给短释 11.5pt(`BaziTermNotes.shortGlosses`,三语静态表,口径取 M0 prompt 白话释义)、并列给「并列最重」;任一层非纯十神名(老缓存/违约)→ 不成格,照旧进据 fold 首行。④**底部固定翻章条 → 文末「下一章」行**(hairline 上边,「下一章」12pt + 「贰 · 天赋本事」18pt + ›;锁章 lock 图标弹付费墙;末章「读完了 / 回到目录」);上一章入口随之退役(回看走目录/右滑)。⑤阅读页隐藏 Tab 栏。正文左右边距 24/26 → 28/28(去栏后对称)。不新增字体、字重;稿中 v3 卡片底与强弱条形未取(卡片让位 hairline / 无渐变) |
| 2026-12-14 | **付费墙改版「价格让位内容、按钮固定底部、登录挪到购买后」(修订 2026-09-05 付费墙 B 变体「润金」大写落价——此前只在代码注释登记 / 2026-09-27 付费墙内绑定行 / `PrimaryCTAButton` 尾端朱色菱形)** | 外评 5 条 + 用户逐条拍板(`docs/付费墙改版-plan.md` D2–D5;改版前截图 `docs/design-ref/paywall/`)。口径:①**价格块退役**(深度 / 合盘 / 问事次数包三处):「润金」竖排 + 大写落价删除,价格只在 CTA 文案里出现一次;②**CTA 固定底部**:`safeAreaInset(edge: .bottom)` 底栏 = 错误行 + CTA + 小字「一次买断,不含订阅 · 出生信息填错可免费更正一次」(原按钮上方「更正出生信息需重新购买」已被 TASK-32 改绑规则推翻)+ 恢复购买 + 免责 / 条款,cardSurface 底 + 顶 hairline;章节清单在上方滚动,底栏空闲态高度 ≤200pt(`PaywallLayoutTests` 守护,免得 .medium 下清单被挤没);③**登录挪出付费墙**(D4,匿名购买不变):已绑定账号 → 买完直接关;未绑定 → 原地「解」印再落 +「陆章已解锁」+ 绑定理由 + Apple 登录 +「先去读」小字;恢复购买没找到且未绑定 → 提示登录取回并拉到 .large,登录完成自动再恢复一次;问事次数包不加登录入口;④**CTA 尾端朱色菱形全局退役**(D3,只改 `PrimaryCTAButton` 一处,全 App 主按钮同时生效):初次看到的人读不出意思,放在价格后面像警示符号;朱红回到印章本身;⑤**付费墙 sheet 内全部固定字号**(落实 2026-10-28「Dynamic Type 全 App 不跟随」:原恢复购买 / 免责条款 / 补时辰按钮用 `.caption` / `.caption2`,大字号设置下比上方内容大一截);⑥恢复购买由胶囊描边粗体降为 12pt inkMuted 文字链接;副题 10.5pt 字距 2 → 11.5pt 字距 0.5;章节预告行 9.5pt inkMutedSecondary → 11pt inkMuted(原约 2:1 太淡);⑦标题改按模块整句词条(「解锁余下陆章」/ en「Unlock the remaining six chapters」——原句插大写数字,英文界面读作「remaining 陆 chapters」)。不新增颜色 / 字体 / token。**未做**(P2,目标 1/11 提审前):每章露出个人化内容(D1 用免费章已生成的结论 + 命盘事实) |
| 2026-12-15 | **付费墙章节两行 + 主线桥接(付费墙改版 P2,TASK-35 / D1 = A+B)**:每章「据」行 宋体 12.5pt `ink`(个人内容是主角)+「交付」行 caption 11pt `inkMuted`;标题与清单之间加主线桥接——M0 结论句宋体 15pt `ink` + 一行 11pt `inkMuted` 小字,或命盘事实一行;上下 hairline 分隔;不加卡片底、不用朱红;字号固定不跟系统字号 | 外评「六章说明放在谁的命书里都一样」;只露出已存在的个人内容(免费章结论 + 命盘确定性事实),买前生成付费章开头(C 方案)每次展示都花模型费用,用户拍板不做(`docs/付费墙改版-plan.md` 第 3 节 D1);快照 `docs/design-ref/paywall/2026-12-15-快照-P2-*.png`) |
| 2026-12-14 | **合盘分享卡(TASK-36.1,情人节 D4):强制亮色宣纸底、一枚「合」印、次级 chip 入口,不含生辰与分数** | 用户拍板把合盘分享卡从 v2+ 提前到 v1(`docs/情人节合盘-plan.md` D4 / D5)。口径:卡面 9:16(360×640pt,`ImageRenderer` scale 3),`.environment(\.colorScheme, .light)` + 显式 `BaziTheme.paper` 底——深色模式下分享出去的图也是宣纸底;主视觉 = `EnsoView(animated: false)` + `SealStamp(character: "合", stampDelay: nil)`(全卡唯一朱红);右下竖排 `VText` 落款(平时「两个人的盘」,情人节窗口走时令表);内容只有两句——日主关系方向短语 + 五行互补,各自带评估卡同一张解释表的一句话,结果照实显示;**不含**出生日期 / 时辰 / 地点、四柱、生肖、地支合冲、流年、解读正文、任何分数 / 百分比 / 星级、hash、兜底名;称呼默认不显示、sheet 里可打开(D5),只用用户自己填的称呼;入口是结果页底部的 hairline capsule chip(浓墨字、细描边、无底色),不用 `PrimaryCTAButton`、不用朱红——主行动仍是付费解锁。2026-08-26「T3 签纸分享卡 backlog」那一行原文不改:**合盘卡已做,签纸卡仍在 backlog**。不新增颜色 / 字体 / token |
| 2026-12-15 | **TASK-38 复核:三处「记录不改」**(2026-12-15 用户逐条拍板) | ①合盘分享卡称呼**去掉数字,保持**:防止称呼把出生年份印到会被转发的图上(「阿杰1998」显示成「阿杰」);②深度付费墙半屏只露到第一章章名、第一章「据」行要上滑才看到,**接受现状**,不改版式;③付费墙「恢复购买」(一行小字链接)可点高度约 26pt,低于 44pt 建议值,**知悉不改**——一行小字是 2026-12-14 付费墙 D 的决定 |
| 2026-12-17 | **App 图标改为「混沌与清晰」(无字),图标与品牌印分离** | 用户多轮选稿(墨圆 / 四柱 / 3D / 设计字「观」/ 阴阳双逗号 / 参考图方向)后选定:上半颗粒墨雾(混沌)+ 下半锐边墨半圆(清晰),喻「观命 = 拨云见日」。构图思路借自用户提供的参考图,成品为程序重绘的原创图形(`docs/design-ref/app-icon-guan/chaos-clarity/`,Playwright canvas,种子固定可复现);暖灰纸 `#E6E3DC` 在纯白 / 浅灰 / 深色三种壁纸上边界都成立(近白底在白壁纸上无边界,已比较否决)。**图标例外**:允许颗粒纹理,仅限图标。修订 2026-11-25 S02「A 同构 · 宋体『观』」;App 内品牌印「观 / 觀」朱印不变 |
| 2026-12-19 | **章末「批」印退役(阅读页收笔只留 closing hairline)** | 用户拍板:章末右侧那枚 34pt 朱批「批」印挨着「准 · 不准」反馈,读起来像「批准 / 不批准」的结果章,而不管点哪个它都在 → 删印。现状:章末 = 上缘 closing hairline(2026-10-09 口径不变);未反馈时线下左侧只挂「准 · 不准」(2026-11-15 B6×B9 动线不变),反馈走完三拍整组退场后章末只剩这条线。其他印不动(品牌印「观 / 觀」、付费墙「解」「时」、合盘「合」、命书完成「成」、「我」页「我」、问事「问」)。`ChapterReadingView.chapterSeal` 随之改名 `chapterClosing`。「朱字批语」(竖排朱字评点)仍是未做的 backlog,与这枚印无关。 |
| 2026-12-19 b | **今日页改版:去掉数字对开与纸上气泡场,五行改纯色细条;解读区提到第一屏;两处今日信号合并;十二时辰谱改两行**(修订 2026-11-21「今日 tab 视觉改版试点」;五行回到 2026-10-25 b 的五行条方向,纯色无渐变) | 用户看三张真机截图后对「五行力量 · 能量场」的圆圈与「100 / 0」两个大数字不满意,拍板「就按 HTML 来改」(设计事实源 `docs/design-ref/today-v2/today-redesign.html`;任务书 `docs/tasks/TASK-41-today-page-redesign.done.md`)。口径:①新顺序 = 头部 → AI 解读(主句 + 事业 / 关系 / 精力 + 收尾句)→ 今日五行细条 → 今日信号 → 十二时辰谱 → 宜 / 忌 / 明日三栏 → 页脚;②五行细条:五行字(宋体 16,五行色;值 0 退 inkMutedSecondary)→ 3pt 纯色条(底 ink @ 7%,条长 = 值 / 100——后端 `compute_day_element_strength` 已归一,客户端不二次归一)→ 数值(SF tabular 13,首行浓墨 semibold)→ 喜 / 忌小标(11;↓ 朱红 / ↑ 墨青,`day_signal` 命中才标,空表不编);右上小注「{十神}主事」;下一句总结,最旺 / 最弱有并列**全部列出**(「水最旺，土、金最弱。」,并列按木火土金水序);纸色仍 `todayPaper`,色值与字体以现有 token 为准(HTML 的 `#E7E2D5` 只是原型用色);③与 HTML 有意不同的三处:「今日解读」小标保留在主句上方(推演中 / 失败 / 达限态一致)、收尾句(短墨横 + 宋体 20)与页脚免责保留;④数字对开(64pt 大数字 + 今日最旺 / 最弱)整块删除、不挪别处;两处今日信号合成一处(解读区信号行删除,下方信号区改「标签列 + 值列」单行,确定性数据不随 AI 解读状态隐现);⑤时辰谱两行(上地支 / 下十神短词),当前时辰两行朱红 semibold、去「◂」,EN 仍单行拼音;⑥今日 tab 纸色 token 不动(2026-11-21 试点结论仍是仅今日 tab)。气泡场的 RadialGradient 随代码删除——径向渐变的例外只剩已退役、代码保留的光晕层(2026-10-14)。未采纳:HTML 的纸色 `#E7E2D5`、「今日解读」小标放主句下方、删收尾句与页脚免责 |
