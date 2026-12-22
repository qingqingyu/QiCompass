# TASK-47 生肖配对 78 页 + 生肖配对总览

> 2026-12-21 来源:用户给的 6 条 SEO 原则走查。「Rat and Horse compatibility」这类生肖配对词是该领域最大的一簇长尾词,原计划里没有这类页面。**用户 2026-12-21 拍板:新增 78 对。**
> 做法沿用 TASK-37(日主配对 55 页)已经跑通的流水线:引擎导出数据 → 模板 + AI 起草正文 → 独有正文检查 → 用户抽审 10% → 整类发布。
> 范围:只动官网 + 导出脚本,Linux 即可。**依赖 TASK-46**(生肖网址、`zodiac` 分区、`zodiac.json`);46.1 的数据导出合入后即可开工,不必等 TASK-46 全部做完。
> 目标上线:与 TASK-46 同在 **2027-01-10**;最晚 2027-01-20(赶情人节 2-14 和春节 2-06 前的搜索)。
> 含真人步骤:用户抽审 + 标题草稿过目。

## 47.1 网址与数量

- 配对页:`/{lang}/zodiac/compatibility/{a}-and-{b}`,`a`、`b` 是生肖网址段,按地支顺序(子→亥:rat、ox、tiger、rabbit、dragon、snake、horse、goat、monkey、rooster、dog、pig)只建正序一页。
- 数量:66 个不同生肖组合 + 12 个自配对(如 `rat-and-rat`)= 78 页 × en / zh-hant。
- 反序网址 301 到正序:扩展 `site/scripts/gen-pair-redirects.mjs`。自配对不生成重定向(TASK-27 修过的「自配对页让构建失败」不能复发,加测试)。
- 总览:`/{lang}/zodiac/compatibility`,12 × 12 表格或按生肖分组的列表,每格是真实 `<a>`。
- 都在 `/zodiac` 前缀下,归 `zodiac` 分区管(TASK-46 打开)。

## 47.2 数据导出

在 `tools/export_site_programmatic.py` 新增一类 `zodiac-pairs`,输出 `site/src/data/zodiac-pairs.json`。每对只用后端已有的表(`backend/app/engine/branch_relations.py` 与 `pillars.py`),**不新增关系种类**:

- 六合(`LIUHE`)、三合(`SANHE`,同组时附该组五行 `SANHE_ELEMENT`)、三会同方(`SANHUI`,附 `SANHUI_ELEMENT`)、六冲(`LIUCHONG`)、相害(`XIANGHAI`)、相刑(两支同在 `SANXING` 某组内)。
- 两支各自的五行与阴阳,以及五行之间的生、克、同类关系(`ZHI_ELEMENT` + 现有生克表)。
- 一对可能同时有几种关系(例如寅申既是六冲又同在寅巳申刑组,巳申既是六合又同在刑组),全部列出;页面标题和开头用哪一种,按引擎 `analyze_natal_branch_relations` 的既有优先级(六合 → 六冲 → 相害 → 相刑)定,其余在正文里交代。
- 一种关系都没有的,标记为「无特殊关系」,照实写。
- 自配对标记为同生肖。

## 47.3 页面正文

骨架(H2 按 `site/CONTENT_GUIDE.md` 写法),每页有「In short」和带固定锚点 id 的 FAQ:

1. 两个生肖的关系:事实表(地支、五行、阴阳、上面导出的各种关系)。
2. 相处倾向:两个方向都写,只谈倾向,不打分数、不下「合 / 不合」的结论。
3. 只看生肖的局限:生肖只是八字八个字里的一个;完整合盘要看两人日主、五行互补和未来三年 → 链到 App 合盘、日主配对总览 `/{lang}/compatibility` 和排盘器。
4. FAQ。

措辞:
- 六合、三合沿用 App 的「好朋友 / Natural friends」;六冲沿用「需磨合 / Needs patience」(`ios/QiCompass/QiCompass/L10n/L10n.swift` 第 71–76 行)。
- 相害、相刑写成「需要多沟通的地方」一类的说法,不用「不和谐」「相克」「犯冲」等吓人的词;遵守 `site/CONTENT_GUIDE.md` 禁词清单。
- 正文提到常见别名,方便搜索匹配:Goat(Sheep / Ram)、Pig(Boar)、Rat(Mouse)。

**标题草稿(交用户过目)**:
- 英文:`{Rat} and {Horse} Compatibility in Chinese Zodiac`(最长 51,不超限)。
- 繁中:`屬{鼠}和屬{馬}合不合?生肖配對`——贴近「屬鼠和屬馬合不合」的搜索习惯;正文照样只谈倾向。备选:`{鼠}與{馬}的生肖配對:{需磨合}`。
- 总览英文:`Chinese Zodiac Compatibility: All 78 Animal Pairs`(49)。

## 47.4 守护栏

照 TASK-37 / TASK-27 的做法补齐:
- `tools/check_site_content.py`:正文里(Markdown 链接和手写 `<a href>` 同一条规则)指向生肖配对的链接必须是正序、生肖名已知;规划路由全集加入 78 对 × 双语。
- 独有正文:每页去掉模板公共文字后 ≥ 300 词(英文),照 `site/tests/test_compat_unique.py` 加测试并挂进 `tools/check.py`,带负向夹具。
- `zodiac-pairs.json` 由 `--check` 拦手改与忘记重导(与 TASK-46.1 同一个脚本、同一项检查)。
- `llms.txt` 里生肖配对按地支顺序排列,单独成节。

## 47.5 抽审与发布

1. 全部草稿就绪(`published: false`)后,**用户抽审 10%(8 页)**,覆盖每种关系:六合、三合、六冲、相害、相刑、三会同方、无特殊关系、自配对各至少 1 页;每页给出英文和繁中。连同标题草稿一起过目。
2. 通过 → 整类改 `published: true` + `reviewedBy`;不通过 → 改模板或写作规范后整类重抽。
3. `zodiac` 分区已由 TASK-46 打开时,直接发布页面,不碰开关;若 TASK-47 先于 TASK-46 完成,则按 TASK-38.1 的规则与 TASK-46 的页面在同一次改动里开分区。
4. 发布当天从已发布页加内链:生肖页的「好朋友 / 需磨合」名单链到对应配对页;生肖总览链到配对总览;日主配对总览提一句并链到生肖配对总览。
5. 构建、合入 main,用户按上线手册部署。

## 验收

- `python3 tools/export_site_programmatic.py --check`、`python3 tools/check_site_content.py`、`cd site && npm run build` 全部 PASS;`python3 tools/check.py --all` 全过(城市库 NOT-RUN 可保留)。
- 构建产物里恰好 78 × 2 个配对页 + 2 个总览页;66 × 2 个反序网址 301 到正序;自配对没有重定向。
- 抽查 5 对的关系与 `branch_relations.py` 一致(含寅申、巳申这种多关系的一对)。
- 繁体检查、缺字检查 PASS(繁体字体超过 600 KB 预算时写实测值,见 TASK-48)。

## 全局约束

- 开工前读 CLAUDE.md 全文;动 UI 前读 `DESIGN.md`。
- 不加依赖;错误显式传播(未知生肖、查表失败 → 报错点名);提交三段式。
- 正文 AI 起草的写作辅助材料不进 git(照 TASK-37 的做法)。

---

# 实施记录(2026-12-21)

分支 `task47`(基于 main `ceea5a5`,即 TASK-46.1 合入后的 main;全部子任务提交后 `02d31f3c` 并入 main `47ffba86`——含 TASK-48 繁中字体拆片、inkIn 热修、TASK-42——检查与双 review 在新基线上重跑),工作树 `.worktrees/shengxiao-peidui`。做到 47.5 第 1 步(全部草稿就绪 + 抽审材料 + 标题待过目)为止;发布(第 3–5 步)等用户抽审。文件不改名、README 状态表未动。

## 提交

| 提交 | 内容 |
|---|---|
| `6f830c11` feat(tools) | 47.2 数据导出:zodiac-pairs.json(78 对)+ `--check` 覆盖 + 金标准测试 |
| `b4a1f487` feat(site) | 47.1 + 47.3:集合 / 路由 / 两个页面组件 / 反序 301 / 排序规则 + 总览两腿 + 首批 26 对 |
| `9e44f01d` `69f4ef44` feat(site) | 正文第二、三批(各 26 对 × 双语),78 对齐 |
| `6e2843c2` feat(site) | 47.4 守护栏:链接正序 / 独有正文 / frontmatter 正序 + 负向夹具 + check.py 映射 |
| `6ad035c1` fix(site) | 英文三合页补「三合」术语(事实对账脚本点名 12 页) |
| `b98c2689` fix(site) | 双 review 修复(见「双 review」一节) |
| `dc320f06` docs(tasks) | 本实施记录 |
| `02d31f3c` merge | Merge main(47ffba86:TASK-48 / inkIn 热修 / TASK-42),无冲突;新基线上 `python3 tools/check.py --base main` 13 项全 PASS,Three Check 与 code-review-expert 各复审一轮 0 问题 |

## 做了什么

1. **47.2 数据导出**:`tools/export_site_programmatic.py` 加 `zodiac-pairs` 类 → `site/src/data/zodiac-pairs.json`(48 KB,进 git)。事实经 backend venv subprocess 取:六合 / 三合 / 六冲 / 相害 / 相刑 调 `relations_between`(与年份页同一函数),三会读 `SANHUI` / `SANHUI_ELEMENT`,组五行读 `SANHE_ELEMENT`,五行生克查 `WO_SHENG` / `WO_KE`;自配对不记本命、不算三会。逐对校验:未知地支 / 未知标签 / 标签与组五行对不上 / 六合 · 三合 · 六冲 与 terms.json branchRelations(好朋友 / 需磨合)不一致 / 生克与方向不自洽 → 一律 ValueError 退出 2。`tools/check.py` 的 `site-programmatic-data` 触发加 `zodiac-pairs.json`。
2. **47.1 网址与数量**:集合 `zodiac-compatibility`(78 对 × en / zh-hant,文件 `site/src/content/zodiac-compatibility/{lang}/{a}-and-{b}.md`),URL `/{lang}/zodiac/compatibility/{a}-and-{b}`(地支顺序子→亥,只建正序);`reachability.mjs::contentRoute` 与 checker 的 `content_route()` 各加一张 `CONTENT_ROUTE_RULES` 特例表(两处同口径)。`gen-pair-redirects.mjs` 抽成 `collectPairRules`,日主配对之外再扫 `{lang}/zodiac/compatibility/`:66 对 × 2 语言 = 132 条反序 301,自配对不产出规则,认不出的生肖抛错(与 `section-order.mjs` 新增的 `animalSlugRanks` 共用一张表)。
3. **47.3 页面**:`ZodiacPairPage.astro`(ArticleLayout;事实格 = 两生肖的地支 · 五行 · 阴阳 / 全部关系 / 五行互动大白话;侧栏 A 的 12 个配对;面包屑可达才列 46 的生肖总览;canonical 走 `path` 覆盖)+ `ZodiacCompatibilityOverviewPage.astro`(78 对按生肖分 12 组,每格真实链接 + 短标,不可达灰显,构建期断言恰好 78 格)+ 总览两腿(四节 + 3 条 FAQ)。正文骨架三节 + FAQ:壹 两个生肖之间是什么关系(开场一句专属 → 事实句 → 主关系解释 → 次关系一句 → 五行一句)/ 贰 怎么相处(两个方向都写:8 句「A 的举止;B 的举止」、两句「在对方眼里可能显得」、两句「从 A 这边看 B 带来什么 / 从 B 这边看」、一段每对专属的「典型的一週」、阴阳一句、要点一句 + 各自需要什么)/ 叁 只看生肖漏掉了什么(→ App 合盘、日主配对总览、排盘器、生肖配对总览;再列两个生肖的好朋友与需磨合各链到对应配对页)。FAQ 3 条(合得來嗎 / X 是什麼意思 / 五行誰壓過誰),id 由 `add_faq_ids.py` 生成。正文提到别名:Rat = Mouse、Goat = Sheep / Ram、Pig = Boar。
4. **47.4 守护栏**:checker 规则 3c(正文里指向生肖配对的链接,Markdown 与手写 `<a href>` 同一条规则,须正序且生肖名已知)、规则 4c(frontmatter animalA / animalB 正序、slug = `{a}-and-{b}`、总览 slug 固定)、独有正文检查扩到 `zodiac-compatibility`(名字遮盖另含 terms.json earthlyBranches 与 zodiac-pairs.json 的生肖名)、规划路由全集加 78 对 × 双语、规则 9 扩到硬映射的配对总览页;`site/tests/test_zodiac_pair_pages.py` 16 用例挂进 `check.py`(`site-zodiac-pair-unique`);`test_s06.py` 加 4e–4h(反序别名规则 / 自配对无规则 / 未知生肖抛错 / 反序文件归一),`copy_dist_without_pairs` 同时清生肖配对目录;`section-order.mjs` 加 `animalSlugRanks` / `zodiacPairRanker` + 3 用例;CLAUDE.md、CONTENT_GUIDE.md 同步。

## `zodiac-pairs.json` 结构

顶层 `_meta`(来源 / 排序 / 口径 / 字段说明)/ `animals`(子→亥 12 条:slug / en / zh / zhHant / 地支 / 五行 / 阴阳)/ `pairs`(78 条,子→亥 a ≤ b)。每对样例(原样取自产物):

```json
{"slug": "tiger-and-monkey", "animalA": "tiger", "animalB": "monkey", "branchA": "寅", "branchB": "申", "selfPair": false, "relations": ["六冲", "相刑"], "headline": "六冲", "sanheElement": null, "sanhuiElement": null, "elementA": "wood", "elementB": "metal", "elementAZh": "木", "elementBZh": "金", "polarityA": "yang", "polarityB": "yang", "elementRelation": "相克", "generatingDirection": null, "controllingDirection": "B"}
```

- `relations`:两支之间的全部关系,固定序 六合 → 三合 → 三会 → 六冲 → 相害 → 相刑;可为空(无特殊关系);自配对恒空(`selfPair: true`,同支不算三会、不记本命)。
- `headline`:标题与开头用哪一种——引擎 `analyze_natal_branch_relations` 的单标签优先序 六合 → 六冲 → 相害 → 相刑,四者都没有时退到 三合 → 三会,一种都没有为 null(页面写「无特殊关系」)。其余关系在正文里交代。
- `sanheElement` / `sanhuiElement`:三合局 / 三会方的组五行(terms.json fiveElements 的键);`elementRelation` 同气 / 相生 / 相克 + `generatingDirection` / `controllingDirection`(A / B / null),与 compat-pairs.json 的 dayMasterRelation 同判定口径。

**关系分布(66 个不同生肖组合 + 12 个自配对)**:六合 6 / 三合 12 / 三会 12 / 六冲 6 / 相害 6 / 相刑 7(一对可同时有两种,共 8 对:子丑、午未 = 六合 + 三会;卯辰、酉戌 = 相害 + 三会;寅巳 = 相害 + 相刑;寅申 = 六冲 + 相刑;巳申 = 六合 + 相刑;丑未 = 六冲 + 相刑);至少一种关系 41 对;**无特殊关系 25 对**;自配对 12 对。按 headline 分:六合 6 / 六冲 6 / 相害 6 / 相刑 3 / 三合 12 / 三会 8 / 无 25 / 自 12。

## 页面清单与字数

- 配对页 78 × 2 = 156(`site/src/content/zodiac-compatibility/{en,zh-hant}/`)+ 总览 2(`site/src/content/zodiac-compatibility-overview/{en,zh-hant}/zodiac-compatibility.md`),全部 `published: false`、无 `reviewedBy`;正文合计约 1.1 MB。
- 独有正文(去掉 3 页以上重复的模板句后):**en 386–567 词(中位 439),zh-hant 571–806 汉字(中位 645)**,门槛 300 / 500 全部过线;最低的都是自配对页。
- 繁中标题后缀分布:好朋友 18 / 需磨合 6 / 需要多溝通 9 / 同一季 8 / 無特殊關係 25 / 同生肖 12。

## 47.5 第 1 步:抽审材料

- 抽样脚本 `sample_zodiac_pairs.py`,固定种子 **20261221**,按 headline 分层每层 1 对,共 8 对、每对 en + zh-hant 各一页 = 16 页(同一种子同一结果):

  | headline | 配对 | 关系 | 英文页 | 繁中页 |
  |---|---|---|---|---|
  | 六合 | 龍 × 雞 | 六合 | `zodiac-compatibility/en/dragon-and-rooster.md` | `…/zh-hant/dragon-and-rooster.md` |
  | 三合 | 虎 × 狗 | 三合 | `…/en/tiger-and-dog.md` | `…/zh-hant/tiger-and-dog.md` |
  | 三会 | 猴 × 雞 | 三会 | `…/en/monkey-and-rooster.md` | `…/zh-hant/monkey-and-rooster.md` |
  | 六冲 | 虎 × 猴 | 六冲 + 相刑 | `…/en/tiger-and-monkey.md` | `…/zh-hant/tiger-and-monkey.md` |
  | 相害 | 鼠 × 羊 | 相害 | `…/en/rat-and-goat.md` | `…/zh-hant/rat-and-goat.md` |
  | 相刑 | 鼠 × 兔 | 相刑 | `…/en/rat-and-rabbit.md` | `…/zh-hant/rat-and-rabbit.md` |
  | 无 | 龍 × 馬 | 无 | `…/en/dragon-and-horse.md` | `…/zh-hant/dragon-and-horse.md` |
  | 自 | 馬 × 馬 | 同生肖 | `…/en/horse-and-horse.md` | `…/zh-hant/horse-and-horse.md` |

  虎 × 猴同时覆盖六冲与相刑;巳申(六合 + 相刑)不在抽中的 8 对里,关系与 `branch_relations.py` 的一致性由测试锁(`tools/tests/test_export_site_programmatic.py` 金标准含寅申、巳申、子丑、子午、卯辰、子卯、子辰、亥子,另逐对与 backend `relations_between` / `SANHUI` / `SANHE_ELEMENT` / `WO_SHENG` / `WO_KE` 独立比对)。
- 截图(无头 Chrome,深色跟随本机系统;桌面 1280 + 手机 390 各一张,另总览两腿):`/Users/TWJ/.claude/jobs/seo-batch-2026-12-21/task47-screens/`,文件名 `{lang}_zodiac-pair_{slug}-{desktop|mobile}.png`、`{lang}_zodiac-pair-overview-desktop.png`。**zodiac 分区还关着,生肖页 / 配对页之间的链接在截图里是灰显的**(46 打开分区后自动恢复),不是坏链。
- 本地预览:`cd site && SITE_PREVIEW_DRAFTS=1 npm run build && npx astro preview`,打开 `http://127.0.0.1:4321/en/zodiac/compatibility/rat-and-horse`、`http://127.0.0.1:4321/zh-hant/zodiac/compatibility/rat-and-horse`、总览 `/en/zodiac/compatibility`;看完**必须重跑默认构建** `cd site && npm run build`(默认构建 170 页,与改前一致;预览构建 328 页、222 条归一规则)。

## 字体

- 新页带入新字,本地重建后才预览构建全绿;顺序上要**先预览构建再重建字体**(对着默认 dist 重建会漏掉草稿页用字,预览构建的字形检查照样 FAIL,本次实测踩了一次)。字体 / OG 产物与 `tc-font-faces.generated.css` 未提交,提交前已 `git checkout --` 还原。
- 并入 TASK-48 之后按新链实测(`SITE_PREVIEW_DRAFTS=1 npm run build` → `build_site_fonts.py` → `build_site_og.py` → 再预览构建,PASS):繁体仍是 **18 片**;**第 0 片 91,752 字节(89.6 KiB,302 码位,预算 120 KB 内)**——生肖配对草稿页的正文用字全部进尾片,访客照旧只下第 0 片;**尾片 17 片,最大尾片 44,144 字节(43.1 KiB,第 12 片;每片预算 100 KB)**;18 片合计 2031 字形 / 713.5 KB(对比入库 1950 字形 / 681.8 KiB)。简体腿 92,800 字节(384 字形)。发布时由主 agent 统一按新链重建。
- (并入 TASK-48 之前的整包口径留作对照:含草稿页的 TC 整包 611,876 字节 / 2017 字形,超 600 KB 预算——这正是 TASK-48 拆片的起因。)

## 偏离任务书与自定项

1. **集合名**:任务书没定,用 `zodiac-compatibility` 与 `zodiac-compatibility-overview`(总览一页两腿,slug 固定 `zodiac-compatibility`);两者的 URL 不走默认 `/{lang}/{collection}/{slug}`,在 `reachability.mjs` / checker 各加一张 `CONTENT_ROUTE_RULES` 特例表(46 给 `zodiac-year` 加特例时可在同一张表登记)。
2. **自配对**:`relations` 为空、`selfPair: true`,页面写「同生肖」,不写本命(本命年是年支对年支的概念)、不算三会(与 `relations_between` 同支记本命的口径区分开)。
3. **headline 的兜底**:任务书只给了六合 → 六冲 → 相害 → 相刑;四者都没有时依次退到 三合 → 三会,一种都没有为 null——写进 `_meta.conventions.headline`。
4. **五行生克用大白话**(水養木 / 土為水引路 / 水讓火小下來;英文 feeds / calms / trims…),页面与正文不出现「相剋 / 剋」(任务书要求生肖页不用吓人词;合盘配对页仍沿用「相剋」,两处口径不同属有意)。
5. **总览页用按生肖分组的列表**(照合盘总览的 `.pair-row` / `.pair-list` 版式,每格带短标:好朋友 / 需磨合 / 多溝通 / 同一季 / — / 同生肖),没用 12 × 12 表格(手机上要横滚);任务书二选一。
6. **繁中标题按主 agent 口径填默认案** `{鼠}與{馬}的生肖配對:{需磨合}`(任务书原稿首选「屬{鼠}和屬{馬}合不合?生肖配對」列为备选),等用户定;英文按任务书 `{Rat} and {Horse} Compatibility in Chinese Zodiac`(最长 51)。
7. **三会 = 同一季 / same season**(亥子丑冬 / 寅卯辰春 / 巳午未夏 / 申酉戌秋),相害 / 相刑统一成「需要多溝通 / Open communication helps」,只在事实格里并列出术语(相害 / 相刑)。
8. **llms.txt 的排序**:`section-order.mjs` 加了 `animalSlugRanks` / `zodiacPairRanker`(子→亥,先比第一个生肖)+ 测试,**没有接进 `buildSectionOrder`**——`zodiac` 分区还没在 `sections.mjs` 登记(46.3 做),接进去要和 46 的生肖页 / 年份页排序一起定;到时注意 `/en/zodiac/compatibility` 总览页会被 `gen-llms.mjs` 的 `classify` 当成 zodiac 分区的详情页(slug = `compatibility`),ranker 必须认得它,否则构建直接抛「认不出」。「单独成节」同理留给分区登记时做。
9. **英文三合页的术语**:双 review 前的事实对账发现 12 页壹节只有 "three harmony" 没有「三合」,已补。
10. **FAQ 3 条**(任务书没定条数):合得來嗎 → 只讲倾向;X 是什麼意思;五行誰壓過誰 → 倾向不是排名。

## 写作辅助(仓库外,不进 git)

`/Users/TWJ/.claude/jobs/seo-batch-2026-12-21/task47-writing/`:`ZODIAC_PAIR_WRITING_GUIDE.md`(写作指引)、`kb_en.py` / `kb_zh.py`(每生肖 10 条举止短语、印象短语、78 对开场句、六种关系的说法与相处句尾)、`kb_scenes_en.py` / `kb_scenes_zh.py`(78 对「典型的一週」)、`kb_extra.py`(每生肖「什么对他们有帮助」、同生肖 12 段、要点句框)、`compose_zodiac_pairs.py`(生成器,内置长度 / 禁词 / 链接正序 / Big5 自检)、`factcheck_zodiac_pairs.py`(事实对账 7 项:壹节关系术语 = relations、title 生肖顺序与后缀、vtext、事实句地支阴阳、五行句施受方、自配对写法、FAQ 五行施受方)、`measure_unique.py`(独有正文计数)、`sample_zodiac_pairs.py`(抽样)、`shoot.sh`(截图)。改写作素材后:`compose_zodiac_pairs.py --force && python3 tools/add_faq_ids.py`,再跑 factcheck / measure;现版重生成 156 页与入库逐字节相同。

## 双 review(`dual-review-loop`,范围 `git diff ceea5a5..HEAD`)

2 轮收敛,累计发现 20 / 修复 17,无互相矛盾的结论;修复在 `b98c2689`。要紧的几条:

- **内容事实错(Three Check 第 1 轮)**:156 页里 FAQ 第 3 条「五行谁压过谁」把施方 / 受方的五行写反——生成器换了生肖名没换五行,方向为 B 的 22 对 × 2 腿 = 44 页(如鼠牛页写成「屬牛的水會讓屬鼠的土小下來」,正文那句是对的)。此前的事实对账只核正文不核 FAQ,一直 PASS;已改成正文与 FAQ 共用同一句施受方说法,对账脚本加第 7 项锁住。
- 任务书 47.3 要求的别名(Sheep / Ram / Boar / Mouse)此前 0 处 → 英文正文每页补一句(「Naming note: …」)。
- 自配对页「两个方向」同义反复(「From the Horse's side, the Horse… From the Horse's side, the Horse…」)、inShort 与 FAQ1 重复 → 改同生肖写法;繁中「帶來的也是——」残句 78 页 → 「帶來的則相反——」;英文 a Ox ×17 / a earth ×10 → an;繁中事实句注拼音 → 改「地支「子」」(与 46 口径一致);组件「(水 trio)」「a Rat Rat–Ox pair」「two Oxs」、总览 aria-label。
- 守护栏:check.py 映射补 `zodiac-pairs.json`(夹具的生肖网址段读它)、checker 单次加载 zodiac-pairs.json、content.config 反序时不叠报 slug、用例数 15 → 16。

核对过、没改的:繁中标题用了默认案(主 agent 口径,任务书原稿首选是备选案),属 HITL 待拍板;两个新组件与日主配对两个组件之间的类型 / `EL_CLASS` / 阅读时长重复,沿用站内「每页层各写一份」的模式,抽公共模块波及 4 个组件,留作后续。

双 review 在并入 main(`47ffba86`)之后于新基线上又各复审一轮(Three Check → code-review-expert,串行),两边 0 问题。

最终测试(新基线):`python3 tools/check.py --base main` 13 项全 PASS(含 site-build 314 个文件 / site-zodiac-pair-unique 16 用例 / site-programmatic-data 三类一致 / site-seo-tests 75 passed);tools 测试 143 OK;node 106 pass;事实对账 156 页 PASS;预览构建 328 页 / 222 条归一规则全绿,默认构建 170 页 / 90 条归一规则与改前一致。

## 47.5 第 3–5 步发布清单(本次没做,等用户抽审)

1. 用户抽审上面 8 对 16 页 + 标题两案(默认 `{鼠}與{馬}的生肖配對:{需磨合}` / 备选 `屬{鼠}和屬{馬}合不合?生肖配對`);不通过 → 改写作指引 / 素材后整类重抽,不逐页补。
2. 通过 → 158 页(156 配对 + 2 总览)改 `published: true` + `reviewedBy: { date: 抽审通过日, reviewer: … }`(繁中标题若改用备选案,改 `kb_zh.py` 的 title 模板重新生成,再跑 add_faq_ids);改写作素材后重新生成会覆盖手改,别逐页改。
3. 与 46 的衔接:`zodiac` 分区由 46 打开(`launch.json` 本分支一个字没动);若 47 先于 46 完成,按 TASK-38.1 的规则与 46 的页面在**同一次改动**里开分区——只发页不开分区会因孤页构建失败(156 个配对页没有入链)。`sections.mjs` 登记 zodiac 分区时,把 `zodiacPairRanker`(与 46 的生肖排序)一起接进 `buildSectionOrder`,并让 ranker 认得总览页 slug `compatibility`;`llms.txt` 单独成节也在这一步定。
4. 字体:发布前按 TASK-48 的新链重建(`npm run build` → `build_site_fonts.py` → `build_site_og.py` → 再 `npm run build`);顺序仍是先让 dist 含新页(预览构建,或发布后的默认构建)再重建字体。按本次实测,发布后第 0 片约 90 KiB、尾片 17 片最大 43 KiB,都在预算内。
5. 内链(发布当天从已发布页加):46 的生肖页「好朋友 / 需磨合」名单链到对应配对页(本页正文里已有反向链接);46 的生肖总览链到配对总览;日主配对总览 `/{lang}/compatibility` 提一句并链到生肖配对总览。配对页的面包屑在 `/en/zodiac` 可达后自动多一层「Chinese Zodiac / 生肖」。
6. 构建、合入 main,用户按上线手册部署;发布后核对:sitemap +158 个网址、`_redirects` 132 条生肖归一规则 + 90 条日主规则 = 222 条、`llms.txt` 列出 158 页。

## 发布记录(2026-12-22,47.5 第 2–5 步,类级)

- **抽审**:固定种子 20261221 分层抽 8 对(六合 龍×雞 / 三合 虎×狗 / 三会 猴×雞 / 六冲+相刑 虎×猴 / 相害 鼠×羊 / 相刑 鼠×兔 / 无 龍×馬 / 自配對 馬×馬),每对 en + zh-hant 共 16 页;用户 2026-12-22 在本地预览(集成分支的发布态预演产物)过目,**内容按现状通过**。
- **标题拍板**:英文 `{Rat} and {Horse} Compatibility in Chinese Zodiac`、总览两语标题不变;**繁中改用任务书原稿首选的「合不合?」写法** `屬{鼠}和屬{馬}合不合?生肖配對`(自配对 `屬{狗}和屬{狗}合不合?生肖配對`),78 页标题由脚本按 zodiac-pairs.json animals 的 zhHant 重写(`49d0c898`),互不相同、每个都是 13 字(生肖名各一字;提交说明里的「最长 15 字」是笔误,发布双 review 第 1 轮核实为 13);只改 `title`,description / 正文 / faq id 不动。
- **集成**:与 TASK-46.2–46.4 在分支 `zodiac-publish` 上合并(`f5d5c120`,4 处冲突按「两边都加」解;生肖配对名次接进 `buildSectionOrder`、llms.txt 单独成小节 en「Chinese Zodiac Compatibility」/ 繁中「生肖配對」),集成经双 review 4 轮收敛(`edbe9253` / `90a64c60` / `dbaa04ef`:review 抓到 llms 顺序测试在发布态必红的正则笔误等 21 处)。
- **发布提交 `47458181`**:158 页(156 配对 + 2 总览)`published: true` + `reviewedBy: { date: "2026-12-22", reviewer: "qingqingyu" }`、`updated` 2026-12-22;与 46 的 30 页、`launch.json` 的 `zodiac` 开关**同一次改动**;46 的生肖页「好朋友 / 需磨合」名单改为链到对应配对页(47.5 第 4 步);产物锁定句测试(`site-copy.test.mjs` / `library-jsonld.test.mjs`)改成按站点状态选四分区句子。字体按 TASK-48 新链对含已发布页的 dist 重建(`e6b39647`,繁体 19 片)。
- **构建核对**(默认 `npm run build`):358 页;`gen-sitemap: 356 页 / 6 shard(zodiac=188)`;`gen-pair-redirects: 222 条归一规则`(90 日主 + 132 生肖);`gen-llms: 356 页 / 1052 条问答`;`check_site_seo: PASS`(含孤页检查);`check_site_glyphs: PASS`;`check_site_content.py` 344 个文件 PASS;node 120、`test_s06` 101、`test_zodiac_pair_pages` 16 全过。
- **没做 / 留后续**:日主配对总览 `/{lang}/compatibility`「提一句并链到生肖配对总览」(47.5 第 4 步的第三处内链)——新增一句文案须用户过目,待句子里转后再加;官网部署与 Search Console 提交是用户步骤。写作素材与生成器在仓库外 `/Users/TWJ/.claude/jobs/seo-batch-2026-12-21/task47-writing/`(不进 git)。
