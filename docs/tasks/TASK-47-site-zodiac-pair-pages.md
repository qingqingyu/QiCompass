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
