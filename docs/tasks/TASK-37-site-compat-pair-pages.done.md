# TASK-37 官网合盘配对页提前上线(55 对 × en / zh-hant + 合盘总览页)

> 2026-12-14 拍板(`docs/情人节合盘-plan.md` §3 D9:配对页从二期 S11 提前到情人节前,内容 AI 起草,用户随机抽审 10%、至少 3 页)。
> 官网,Linux 即可,不需要 Mac。和 TASK-34 / 35 / 36 互不依赖。
> **上线依赖官网先部署**(S08,`docs/官网-上线操作手册.md`,真人步骤)。本任务做到「页面写好、抽审通过、开关可翻」为止;部署由用户做。
> 时间:新域名的搜索收录要几周,对 2/14 当天帮助有限,主要服务七夕和长期流量。越早发布越好,建议 1 月中旬前发布。

## 背景

- 规格事实源:`docs/官网实现-slices/S11-程序化二批.md`(只做其中「配对」这一类)、`docs/design-ref/website/README.md` §3 / §4.3(配对页 H2 骨架)/ §5(内链规则)。
- 现状:
  - 日主页「与其他日主」名单已按正序网址写好全部配对链接(灰显,`title="future"`),分区一开就点亮。
  - 反序网址 301 脚本 `site/scripts/gen-pair-redirects.mjs` 已就绪(TASK-27),配对页进 dist 后自动生效。
  - `tools/check_site_content.py` 的规划路由已含 55 对 × 两种语言(`compatibility_pair_routes`)。
  - `site/src/data/launch.json` 的 `compatibility` 分区目前是 `enabled: false`。
- 文案红线:官网红线(`site/CONTENT_GUIDE.md` 禁词)+ 情人节计划 §5:不打分;不说准 / 灵验 / 预测 / 转运 / 改命 / 化解;**不说正缘、能不能在一起、会不会结婚、必成 / 必分**;不预设关系与性别(配对页讲「两个人」,伴侣、朋友、同事、家人都适用);不吓人(不写「小心相冲」)。

## 37.1 数据导出

新建 `tools/export_site_programmatic.py`(S11 规定的脚本名;本任务只实现配对这一类,结构上留好以后加其他类的位置)。

- 输出 `site/src/data/compat-pairs.json`,确定性(固定排序、固定缩进、末尾换行),进 git;加 `--check` 模式(重算后与文件比对,有差异非零退出)。
- 调 backend 代码要走 backend venv,做法照 `tools/export_site_terms.py`(经 `tools/backend_python.py` 拿到解释器后用 subprocess 执行),不在系统 Python 里 import backend。
- 55 对 = 天干按 `STEM_ORDER` 排序后 a ≤ b 的全部组合(45 对不同天干 + 10 对自配对)。每对字段:

| 字段 | 内容 | 来源 |
|---|---|---|
| `slug` | `{a}-and-{b}`,如 `jia-wood-and-ji-earth`、`jia-wood-and-jia-wood` | 天干 slug 取 `site/src/data/terms.json` heavenlyStems 的 path 末段,和 `gen-pair-redirects.mjs` 同一来源 |
| `stemA` / `stemB` | 甲 / 己 | 按 `STEM_ORDER` |
| `elementA` / `elementB` | 木 / 土 | backend 的天干五行表 |
| `tenGodAtoB` / `tenGodBtoA` | A 看 B 是什么十神、B 看 A 是什么十神 | `backend/app/engine/pillars.py::ten_god`(**不要另写十神表**) |
| `dayMasterRelation` | 同气 / 相生 / 相克 | `backend/app/engine/compatibility.py::_assess_day_master`,和 App 合盘结果页同一个判定 |
| `generatingDirection` / `controllingDirection` | 相生、相克时谁生谁、谁克谁(同气为 null) | 由两边五行和 backend 的 `SHENG` / `KE` 表推出 |
| `stemCombine` | 是否天干五合(甲己、乙庚、丙辛、丁壬、戊癸) | backend 没有这张表:写在导出脚本里,加一条测试与 `site/src/lib/daymaster.mjs` 的 `STEM_COMBINE` 比对一致 |
| `stemClash` | 是否天干相冲(甲庚、乙辛、丙壬、丁癸;戊己居中无冲) | 写在导出脚本里,注释注明是通行口径 |

- 测试(放在 `tools/tests/`,沿用现有 tools 测试的写法):55 条、slug 唯一且正序、10 条自配对、`dayMasterRelation` 与 backend 函数一致、五合与 `STEM_COMBINE` 一致、`--check` 无差异。

## 37.2 内容集合与页面

### 内容文件

- 新 content collection `compatibility`,在 `site/src/content.config.ts` 定义,文件放 `site/src/content/compatibility/{en,zh-hant}/{slug}.md`。
  - 这样路由自动是 `/{lang}/compatibility/{slug}`,`site/src/data/reachability.mjs` 和 `check_site_content.py` 都按 content 文件推路由,**不需要额外登记**(S11 的 TASK-27 补注说的是「如果用 JSON 驱动的动态路由才要登记」)。
- schema 沿用 `base`(title / description / inShort / faq / published / reviewedBy 等),再加 `stemA`、`stemB`(`z.enum(stemKeys)`)。用 superRefine 校验:slug 必须等于两干 slug 按正序拼成的 `{a}-and-{b}`。
- 页面上的事实(十神、生克方向、合冲)**从 `compat-pairs.json` 取,不写在 md 里**;md 正文只放叙述。

### 正文骨架(四节,H2 写法按 `site/CONTENT_GUIDE.md` 的 `## 壹|标题`)

| 节 | 写什么 |
|---|---|
| 壹 十神关系 | 双向:A 看 B 是什么十神,B 看 A 是什么十神,各用一两句人话解释两个人之间的关系形态(支持、输出、压力、资源)。只讲倾向,不下结论 |
| 贰 天干合冲 | 有五合的讲五合(相合的吸引与牵制);有相冲的讲相冲(节奏不同,不是「不合」);都没有就讲两干的生克方向。**不吓人** |
| 叁 只看日主的局限 | 日主只是八个字里的一个;同一对日主的两个人,整张盘、五行多寡、喜忌、流年都可能完全不同。所以这一页只是起点 |
| 肆 用合盘真正看什么 | App 合盘看的四件事:日主关系、五行互补(按喜忌)、生肖与地支、流年同步(未来三年);不打分。接 App CTA |

- 每页 FAQ 2–4 条,问题写人会搜的问法(如「Is Jia Wood compatible with Ji Earth?」),回答不给是 / 否结论,讲清看什么。
- 自配对页(如甲木与甲木)写「同一个日主的两个人」:相似带来的默契与较劲。
- en 与 zh-hant 是同一页的两条语言腿,内容对应但不要求逐句直译;zh-hant 用台湾用语(`tools/check_site_glyphs.py` 的 `ZH_HANT_WORD_DENYLIST` 会拦误写)。
- 每页正文内链 ≥8(现有规则):至少链到两个日主页、相关十神页、合盘总览页,其余靠术语自动内链。
- `title` ≤60 字符;`description` en 140–160 字符、zh-hant 60–90 字;`inShort` en ≤60 词、中文 ≤120 字(现有规则)。

### 路由与模板

- `site/src/pages/en/compatibility/[slug].astro`、`site/src/pages/zh-hant/compatibility/[slug].astro`:照 `site/src/pages/en/day-master/[slug].astro` 的写法(草稿门:`published: false` 不进 dist,`SITE_PREVIEW_DRAFTS=1` 只用于本地预览)。
- 新组件 `CompatibilityPairPage.astro`:页头两个日主 + 事实块(读 `compat-pairs.json`)+ 正文 + FAQ + App CTA。版式参照 `DayMasterPage.astro` / `ArticleLayout.astro`,不另起视觉风格。
- App CTA 用现有两态组件 `site/src/components/NotifyOrAppStore.astro`(TASK-19:未上架是邮件订阅,上架后是 App Store)。
- OG 图用现有的 `'page'` 类型,**不新增 OG 类型**(新增会牵动 `OG_TYPES` 与 OG / 字体整条链)。
- JSON-LD:`Article` + `BreadcrumbList` + `FAQPage`,和其他内容页一致。

## 37.3 合盘总览页 `/{en,zh-hant}/compatibility`(新增,S11 未列)

- 内容文件 `site/src/content/overview/{en,zh-hant}/compatibility.md`(overview 集合的 slug 即路由段),页面 `site/src/pages/[lang]/compatibility.astro`,照 `site/src/pages/[lang]/ten-gods.astro` 的写法。
- 内容:合盘看什么(日主关系 / 五行互补 / 生肖与地支 / 流年同步)、「只看日主的局限」、App CTA,以及 55 对的完整入口(10×10 三角表或按日主分组的列表,每格是真实 `<a>`)。
- 每个配对页链回总览页(面包屑或正文链接)。按规格 §5「新页导流」,发布当天从已发布的相关页(如十神总览、日主页)加上下文链接指向总览页。

## 37.4 守护栏(新增检查)

- `tools/check_site_content.py` 加「独有正文」检查(S11 验收项),先只对 `compatibility` 集合生效:
  - 正文 = md body(不含 frontmatter);在同一集合、同一语言里有 3 页以上逐字出现的句子视为模板文字,不计入;
  - en ≥300 词;zh-hant ≥500 个汉字(建议值,按中文一词约 1.5–2 字折算;实施时觉得不合适,在实施记录里写明理由再改);
  - 不达标 → FAIL,并点名页面和实际数量。
- 给这条检查加负向夹具测试(放 `site/tests/`,写法照现有 `test_content_future.py`),并在 `tools/check.py` 的映射表里登记它,让 `python3 tools/check.py` 会跑到。

## 37.5 抽审与发布

1. 110 个页面(55 对 × 2 种语言)全部写成 `published: false`,本地 `SITE_PREVIEW_DRAFTS=1` 预览构建自查。之后**必须再跑一次默认 build** 再跑 `check_site_content.py`(预览构建的 dist 含草稿)。
2. 随机抽 6 对(55 的 10% 向上取整),en 和 zh-hant 各 3 页,一共 6 页给用户过目。抽样用固定种子的脚本产生,种子和抽中的 slug 写进实施记录(可复现)。
3. 用户通过 → 整类发布:110 页 + 总览两页改 `published: true`,`reviewedBy` 的 `date` 填抽审通过日,`reviewer` 沿用现有页面的写法;实施记录写类级记录(抽了哪几页、谁审、哪天)。
   用户不通过 → 按意见改模板或写作规范后整类重抽,不逐页修补。
4. 发布后再把 `site/src/data/launch.json` 的 `compatibility` 改成 `enabled: true`(开关含义是「该分区允许出链」)。**不要反过来**:先开分区后发页,会出现指向不存在页面的链接。

> **2026-12-15 更正(TASK-38.1)**:上面这一步的顺序写反了(任务书 37.5 的错,原文保留)。实测(默认 `npm run build`,每次先删 `site/node_modules/.astro`):**只把 112 页改成 `published: true`、分区还关着 → 构建失败**,110 个配对页报「孤页」(en、zh-hant 各 55 页)——分区关着时指向配对页的链接全部灰显,配对页没有入链;**只开分区、页面还是草稿 → 构建通过**,但 dist 里指向合盘页的 `<a>` 是 0 条(草稿不可达,不出链),并没有「指向不存在页面的链接」;**两边一起改 → 构建通过**,sitemap 新增 112 个网址、`_redirects` 90 条归一规则、日主页指向配对页的链接 200 条。正确做法:**同一次改动**里把 `launch.json` 的 `compatibility` 改成 `enabled: true`,并把 112 页改成 `published: true` + `reviewedBy`,跑一次默认 build。要分两步只能先开分区、再发页(TASK-38.2 合入前,第二步的 build 之前先删 `site/node_modules/.astro`)。
5. 构建后核对:sitemap 含 110 + 2 个新网址;`dist/_redirects` 有 90 条反序 301(45 对 × 2 种语言;自配对不产出规则,构建日志里 `gen-pair-redirects: 90 条归一规则`);日主页的配对链接不再灰显。

## 37.6 情人节时令引言(不在首批提交里)

总览页在 2/1–2/15 加一段时令引言,2/16 删。做法:**单独一个 commit 加、2/16 单独 revert**,不写成构建时判断日期的逻辑。文案草稿(定稿前给用户看,过 §5 红线):

- en:「Valentine's Day is a good excuse to look at two charts side by side. Start with your Day Masters below — then read the whole pair in the app.」
- zh-hant:「情人節,正好把兩個人的盤並排看一次。先從下面的日主配對看起,再到 App 裡看完整的合盤。」

本任务只把这段写进实施记录备用;2/1 前提醒用户,由用户决定何时加。

## 37.7 用户步骤(不是代码,列出来避免遗漏)

- 抽审 6 页(37.5 第 2 步)。
- 官网部署(S08)和每次内容发布后的重新部署。
- TelemetryDeck Web 的 appId:`site/src/config.mjs` 的 `telemetry.appId` 还是空的,页面不会上报;用户注册拿到 appId 后填上,同时按 S06 遗留项决定 SDK 加 SRI 还是自托管。不填就看不到官网到 App Store 的点击(计划 §6)。

## 验收

- `python3 tools/export_site_programmatic.py --check` 无差异,导出脚本测试全过。
- `python3 tools/check_site_content.py` PASS(含新的独有正文检查)+ `cd site && npm run build` 通过(构建链末尾的 SEO / 字形检查全过)。
- `node --test site/tests/launch.test.mjs`、`python3 -I site/tests/test_launch.py`、`python3 -I site/tests/test_content_future.py`、`python3 -I site/tests/test_s06.py` 全过;新增的负向夹具测试全过。
- 字体:zh-hant 新内容带进新字时,`check_site_glyphs.py` 会在构建末尾 FAIL;按 CLAUDE.md 的顺序重建:`python3 tools/build_site_fonts.py` → `python3 tools/build_site_og.py` → `python3 tools/build_site_og.py --check`。
- 抽审记录、类级记录、抽样种子写进实施记录。
- `python3 tools/check.py` 无 FAIL。

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文(重点:官网内容守护栏、官网 SEO 守护栏);写内容前读 `site/CONTENT_GUIDE.md` 和 `docs/情人节合盘-plan.md` §5 红线;动版式前读 `docs/design-ref/website/README.md`
- 在独立分支开发(没有要求就用 `task-37-site-compat-pair-pages`),不直接提交 `main`,不改写历史
- commit 标题 `<type>(<scope>): TASK-37.N <标题>`,body 必须三段式 Why / What / Impact
- 构建只用 `cd site && npm run build`,不要绕过 npm 直接调 astro build(否则渲染缓存不失效,dist 静默复用旧 HTML)
- `site/src/data/terms.json` 不手改(由 `tools/export_site_terms.py` 生成);本任务不需要改它
- 不改后端代码、不改 App;不加依赖(npm / pip 都不加)
- 错误显式传播:导出脚本遇到未知天干、查表失败一律抛错,不用默认值兜底
- 完成后在文末追加「# 实施记录」,文件改名为 `TASK-37-site-compat-pair-pages.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态


# 实施记录(2026-12-15)

分支 `task-37-site-compat-pair-pages`(基于 main `3e4784d`,即 TASK-34 合入后的 main),worktree `.worktrees/peidui`。四个实现提交:`1c808f3`(37.1 导出脚本 + `compat-pairs.json`)、`6ac6aac`(37.2 / 37.3 内容集合、路由、页面、总览页 + 6 页样张)、`380d70c`(37.4 独有正文检查)、`67c803f`(其余 106 页 + 字体 / OG 重建),双 review 修复 `9ed5140`。

## 结果

- **37.1 数据导出**:`tools/export_site_programmatic.py` 产出 `site/src/data/compat-pairs.json`(55 对,`_meta` / `stemOrder` / `stemSlugs` / `pairs`),排序固定、缩进固定、末尾换行;`--check` 重算后比对,有差异非零退出。十神走 backend venv 子进程调 `pillars.py::ten_god`,生克方向由 backend 的 `SHENG` / `KE` 表推,`STEM_COMBINE` / `STEM_CLASH` 从 `compatibility.py` 源码解析(源码改格式时解析抛错,不给空值)。子进程 env 补了 `JWT_SECRET_KEY` 占位——导入 backend 模块时 settings 要求它存在,导出不用它签任何东西。导出脚本测试 12 条(`tools/tests/test_export_site_programmatic.py`)。
- **37.2 内容集合与页面**:`content.config.ts` 新增 `compatibility` 集合(frontmatter 键 `stemA` / `stemB` / `vtext` / `inShort` / `faq`,`superRefine` 校验 A 不晚于 B、slug = `{a}-and-{b}`)。路由 `site/src/pages/{en,zh-hant}/compatibility/[slug].astro`,页面组件 `CompatibilityPairPage.astro`:事实格(十神 A→B / B→A、五行关系、合冲)全部读 `compat-pairs.json`,正文只放叙述;右侧「A 的全部配对」入口。两语言各 55 页,四节骨架 `## 壹|…` 到 `## 肆|…`(互看 / 五行关系 / 只看日主漏掉什么 / 完整合盘看什么)+ 3 条 FAQ。
- **37.3 合盘总览页**:`site/src/content/overview/{en,zh-hant}/compatibility.md` + `CompatibilityOverviewPage.astro`(55 对入口按日主分 10 组,构建期断言恰好 55 格),路由 `/en/compatibility`、`/zh-hant/compatibility`。
- **37.4 独有正文检查**:`check_site_content.py` 新增 `unique_body_failures()`——同集合同语言 3 页以上重复的句子视为模板句,剔掉模板后 en ≥300 词 / zh-hant ≥500 汉字;先只对 `compatibility` 集合生效。负向夹具 `site/tests/test_compat_unique.py` 8 用例;`tools/check.py` 新增 `site-compat-unique`。另加规则 4b:配对 slug 必须正序。
- **37.5 第 1 步(已完成)**:`SITE_PREVIEW_DRAFTS=1` 预览构建 170 页、`gen-pair-redirects: 90 条归一规则`、SEO / 字形检查全过;之后**已重跑默认构建**(58 页,与改前一致),`python3 tools/check_site_content.py` PASS(156 个文件:禁词 / 长度 / frontmatter / 内链 / 术语取值 / 独有正文)。
- **37.5 第 2 步(已完成,待用户)**:抽样脚本固定种子 **20261215**,从 55 对里抽 3 对、每对 en + zh-hant 各一页,共 6 页:

  | 配对 | 关系 | 英文页 | 繁中页 |
  |---|---|---|---|
  | 丙火 × 辛金 | 相剋,且天干相合(丙辛合) | `site/src/content/compatibility/en/bing-fire-and-xin-metal.md` | `site/src/content/compatibility/zh-hant/bing-fire-and-xin-metal.md` |
  | 己土 × 己土 | 同气,无合无冲 | `…/en/ji-earth-and-ji-earth.md` | `…/zh-hant/ji-earth-and-ji-earth.md` |
  | 甲木 × 壬水 | 相生(水生木) | `…/en/jia-wood-and-ren-water.md` | `…/zh-hant/jia-wood-and-ren-water.md` |

  三对正好覆盖「相剋 + 合」「同气」「相生」三种形态。抽样脚本与复现命令在下面「写作辅助」一节。

## 页面状态:全部草稿,等抽审

- 110 个配对页 + 总览 2 页全部 `published: false`,没有 `reviewedBy`;默认构建不产出它们,sitemap / `_redirects` 不含配对网址,日主页上的配对链接仍灰显。
- `site/src/data/launch.json` 的 `compatibility` 分区**没有翻**。
- 用户抽审通过后要做(37.5 第 3–5 步,本记录没做):112 页改 `published: true` + `reviewedBy`(日期填抽审通过日)→ 默认 build → `check_site_content.py` → 翻 `launch.json` → 再 build 并核对 sitemap 112 个新网址、`_redirects` 90 条 301、日主页配对链接点亮 → 部署。

> **2026-12-15 更正(TASK-38.1)**:上面「先发页、再翻 `launch.json`」的顺序写反了(原文保留)。实测:只发页不开分区,构建因 110 个孤页失败;只开分区不发页,构建通过但指向合盘页的 `<a>` 是 0 条;两边一起改才通过(sitemap +112、`_redirects` 90 条、日主页配对链接 200 条)。正确顺序见 37.5 第 4 步下面的更正:同一次改动里改 `launch.json` 与 112 页,跑一次默认 build。

## 字体 / OG

- 新页带入此前字集没有的字,按 CLAUDE.md 的顺序重建:`build_site_fonts.py` → `build_site_og.py` → `--check` PASS。顺序上有一个坑:字体必须对着**含新页的 dist** 重建(先预览构建,再重建字体,最后默认构建),对着默认 dist 重建会漏掉草稿页用字,翻开关后 `check_site_glyphs.py` 会 FAIL。
- **TC 子集 470 KB → 570.7 KB,超过 400 KB 预算**。预算在 `3e4784d` 时就已经超了(S07 十神 22 页带进去的,当时 490.5 KB,后来 TASK-23 把注释剔出字集降到 470 KB);这次又涨约 100 KB,来源是 55 × 2 页繁中正文里的新字。验收条款写的是「超预算须写实测值与原因」,不要求压回去;要压只能给 zh-hant 腿再做一层按需子集(按页拆字体),属于另一项工作,没做。
- `site/public/og/manifest.json` 随字体重渲染,12 张 1200×630,`check_site_og` PASS。

## 写作取舍与拿不准的点(供抽审时留意)

- **H2「叁 / 肆」55 页同款**:「只看日主,漏掉了什麼」「完整的合盤看什麼」两节的标题按规格骨架固定;正文每页不同。独有正文检查会把这种 3 页以上重复的句子当模板剔掉再计数,不影响通过。
- **「七殺」字面**:`terms.json` 的繁中译名是「七殺」(TASK-29 拍板),页面术语内链处照用;正文叙述里多数写「七殺」,不另改成「七杀」以外的词。
- **「半合」「拱」「暗合」等术语口径**:正文尽量只用天干五合 / 相冲 / 相生 / 相剋这几个有数据支撑的说法,月支举例多数只讲季节与水量(子 / 巳 / 亥 / 未等),但个别页写了地支的冲与半合(如甲木 × 庚金两语言:「蛇年 / 猪年 … 地支相沖;羊年配豬年 … 合着」,即巳亥冲、亥未半合)——比这条口径越了一步,属抽审范围,若要收紧按意见整类改写作指引;若抽审看到觉得越界的句子,按意见整类改写作指引,不逐页补。
- **十神「滋味」比喻属新写,不是事实数据**:每页第一节用一段比喻讲「A 看 B 是什么感受」(河与树、两块园子、铁块与斧头之类),这是写作者的创作,不来自 backend;事实格与生克 / 合冲说法才是数据。比喻若与某对十神的通行理解不符,请在抽审意见里点名,统一改指引。
- **vtext(竖排短句)简繁**:繁中页的 `vtext` 用繁体,英文页也用四个汉字(站内既有做法,竖排宋体是品牌指纹)。
- **合盘总览页的 FAQ**:总览页第一条问答「哪两个日主合得来?」答「没有单纯的好坏」——按 §5 红线不打分、不下结论写的;抽审时请确认语气没有显得在回避。
- **37.4 的 zh-hant 500 汉字门槛**:实测 110 页 en 528–826 词(均 662),zh-hant 691–1027 汉字(均 836),门槛没有卡住任何一页,维持建议值没改。
- **写作过程中改掉的 4 条 FAQ 问句**:初稿里有 4 条问法带评判或吓人(类似「X 日主和 Y 日主能不能在一起」「要不要小心相冲」),已改成「A 看 B 是什么十神」「水多一定更好吗」这种中性问法。

## 写作辅助(仓库外,不进 git)

- `/Users/TWJ/.claude/jobs/dd899911/tmp/task32/PAIR_WRITING_GUIDE.md`:给写作者的逐页指引(四节各写什么、禁词、术语用字、举例边界)。
- `validate_pair.py <md>` / `--all`:与 `check_site_content.py` 同源的快速校验 + 更严的写作约定(姻缘类词 / 关系结论式问法 / 吓人说法 / 预设关系性别 / 繁中页 Big5 编不出的字),110 页全过。
- `factcheck_pairs.py .`:110 页十神方向、加粗里的十神名、加粗 / H2 里的合冲与生剋字面,逐页与 `compat-pairs.json` 对账;只剩 4 条误报(`yi-wood-and-yi-wood` / `geng-metal-and-geng-metal` 两页的 H2「nothing combines, nothing clashes」是否定句,各报 combine / clash 一次),内容无误。
- `sample_pairs.py . 20261215`:抽样脚本,同一种子同一结果。
- 这些脚本随 job 临时目录清理;要长期留的话,`factcheck_pairs.py` 值得搬进 `tools/` 并挂进 `check.py`(本次没做,任务书没要求)。

## 双 review(范围 `git diff 3e4784d..`,四个实现提交 + 修复)

三轮收敛,累计发现 14 / 修复 14,无互相矛盾的建议。要紧的几条:
- **事实错**:甲木 × 庚金两语言正文都把天干相冲写成「六冲」(six / 六沖),实际是甲庚 / 乙辛 / 丙壬 / 丁癸四组,已改「四冲」。这一页**不在抽审的 6 页里**。
- **总览页标题样式从未生效**:`.pairs-title` / `.pair-a` 只写 class 的 scoped 规则特异性低于 `ArticleLayout` 的 `.prose h2/h3`,24px / 15px 与边距被压掉、10 行 h3 各带 40px 上边距;改成 `h2.pairs-title` / `h3.pair-a` 提权。
- **手改数据拦不住**:`tools/check.py` 新增 `site-compat-data`,把 `export_site_programmatic.py --check` 挂进统一入口(此前手改 `compat-pairs.json`、或改 backend 的十神 / 生克 / 合冲表后忘记重新导出,`check.py` 照样全绿);导出脚本自己也在导出时校验十神在 `terms.json` 里,不必等到 Astro 构建才炸。
- `site/tests/test_s06.py` 的负向夹具在 dist 里已有 `en/compatibility/` 时会 FileExistsError(SEO 守护栏会变红),`mkdir` 加 `exist_ok`。
- 其余:繁中事实格不再重复显示「正財 · 正財」;en 页「相沖」→「相冲」、繁中来源句「生克」→「生剋」(与站内 45 处一致);甲甲样张的 vtext 改回简体「两木并立」(与其余 54 个 en 页一致);独有正文的句子切分补全角「！？」;导出脚本的「确定性」用例改成真的重算两次比对,新增「未知十神抛错」「输出缺失非零」。

核对过、没改的:`--check` 实测改一个值、只改空白都退出 1,连跑两次输出逐字节相同;`compat-pairs.json` 与 backend 手工对了四对(丙辛 / 乙丁 / 甲壬 / 己己),没有「既合又冲」的数据;天干顺序只有一个来源(`daymaster.mjs` 的 `STEM_ORDER`);草稿门 / 404 / 301 与 `day-master`、`ten-gods` 写法一致;TC 字体新增 330 字全部能在新页正文或组件文案里找到;繁中页抽查简体专用写法(里 / 么 / 为 / 后 / 于 / 并 / 冲 / 克 / 准 / 制 / 占 / 注 / 干…)没发现该改的。

## 内容层拿不准的点(属主观文案,没动,请抽审时一并看)

- 总览页事实格的「完整合盤 / Full reading」链接在 App 未上架时去 `/library`,但文字写「在 App 裡」;文内 CTA 有两态文案,这一格没有。
- 繁中事实格「相剋:甲木 剋 己土」在「剋」两侧带空格,中文排版里偏少见;属样式口径。
- 独有正文计数把四个 H2 标题也算进去(en 约 30 词 / zh-hant 约 48 字,占门槛一成);规格写的是「md body」,按字面保留。
- 任务书里两条命令按原样跑不通,不是回归:`node --test site/tests/`(Node 23 把目录当模块)要用 `node --test site/tests/*.test.mjs`;`python3 -I tools/tests/test_*.py` 缺 `tools/` 在 sys.path,要在 `tools/` 下 `python3 -m unittest discover -s tests`。`check.py` 内部用的是能跑的形态。
- 页面发布前若有人对着默认 dist 重跑 `build_site_fonts.py`,TC 字体会缩回去,发布后字形检查会红——按顺序对着预览 dist 重建即可(已记进 CLAUDE.md)。

## 37.6 情人节时令引言(备用,未加)

文案按任务书草稿原样备用,2/1 前提醒用户;加法是单独一个 commit、2/16 单独 revert:
- en:「Valentine's Day is a good excuse to look at two charts side by side. Start with your Day Masters below — then read the whole pair in the app.」
- zh-hant:「情人節,正好把兩個人的盤並排看一次。先從下面的日主配對看起,再到 App 裡看完整的合盤。」

## 37.7 用户步骤

- **抽审上面 6 页**(重点看:十神方向有没有写反、比喻是否得体、FAQ 问句是否中性、繁中用字)。通过 → 告知后做 37.5 第 3–5 步整批发布;不通过 → 给意见,按意见改写作指引后整类重抽。
- 官网部署(S08,`docs/官网-上线操作手册.md`)和发布后的重新部署。
- TelemetryDeck Web 的 appId(`site/src/config.mjs` 的 `telemetry.appId` 仍为空)。

## 2026-12-16 发布记录(37.5 第 3–5 步,类级)

- **抽审**:用户 2026-12-16 过目固定种子 20261215 抽出的 6 页——`bing-fire-and-xin-metal` / `ji-earth-and-ji-earth` / `jia-wood-and-ren-water` 的 en 与 zh-hant(本地预览构建,`127.0.0.1:4321`),结论「这 6 页 ok」。
- **发布**(分支 `task-37-publish`,在 TASK-38 合入后的 main 上):112 页(110 配对 + 2 总览)改 `published: true` + `reviewedBy: { date: "2026-12-16", reviewer: "qingqingyu" }`,`updated` 同步到 2026-12-16,头部注释由「先 published: false…」改为发布日期;**同一次改动**里把 `site/src/data/launch.json` 的 `compatibility` 改成 `enabled: true`(顺序按 TASK-38.1 的更正,不是本记录上文写的「先发页再开分区」)。
- **构建核对**(默认 `npm run build`):170 页;`gen-sitemap: 168 页 / 5 shard(compatibility=112 …)`,即 sitemap 新增 112 个网址;`gen-pair-redirects: 90 条归一规则`;`check_site_seo: PASS(168 indexable 页 / 168 sitemap URL / 5 shard)`;`check_site_glyphs: PASS`;`check_site_content.py` PASS(156 个文件);日主页上每个日主 10 条配对链接全部点亮(两语言合计 200 条),页面里不再有 `title="future"` 的配对链接;`test_s06.py` 15 passed、`test_compat_unique.py` 10 过、`test_content_future.py` 12 过;`tools/check.py` 无 FAIL。
- **37.3 的导流链接**(发布提交 `7b9a9e8` 里没做,当时 `/{en,zh-hant}/compatibility` 的站内入链只有 110 个配对页的面包屑与正文链接——孤页检查因此通过——日主页只直达 10 个配对页、不链总览;**2026-12-16 当天补上**,分支 `task-37-overview-links`,用户拍板「要」):20 个日主页「与其他日主」一节的引言句末尾各加一句链到总览页(en:「All 55 Day Master pairs, each with its own page, are listed in the compatibility overview.」;zh-hant:「55 種日主配對各有專頁,見合盤總覽。」),两语言的十神总览页末尾各加一段(en:「The same ten labels also name how two people's Day Masters read each other. The compatibility overview lists all 55 Day Master pairs, each with its own page.」;zh-hant:「這十個標籤也用來描述兩個人的日主怎麼互看。合盤總覽列出全部 55 種日主配對,每一種各有專頁。」);22 页 `updated` 改 2026-12-16,`reviewedBy` 保留原人工过目记录——**这四句话是实施方写的,请用户过目**。构建后总览页每语言有 11 条来自已发布页的入链(10 日主页 + 十神总览)+ 110 条配对页入链。
- **还没做**:官网部署与重新部署(S08,用户步骤);TelemetryDeck Web 的 appId 仍空;37.6 的情人节时令引言等用户决定何时加(2/1 前提醒);**上面四句新增文案待用户过目**——通过后把这 22 页的 `reviewedBy` 改成过目当天(现为 `updated` 晚于 `reviewedBy.date`,检查不拦:`check_site_content.py` 与 `content.config.ts` 只要求 `published: true` 时 `reviewedBy` 非空,不比对两个日期)。
