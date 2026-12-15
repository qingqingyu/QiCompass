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
