# TASK-22 官网出链判断统一为「页面级可达」+ 打开日主分区 + 孤页检查

> 2026-11-30 外评复核(对象:官网 S06–S07 合入后的 `main`,`3f71ce75`)。**官网上线(S08)前必须完成。**

## 背景(复核发现)

### 1. 已发布的 10 个日主页是「孤页」

S07 批次一已发布 10 页(甲木 / 乙木 / 丙火 / 丁火 / 戊土 × en / zh-hant,均有 `reviewedBy`),它们**可被收录、也在 sitemap 里**(`sitemap-day-master.xml`),但 `launch.json` 的 `dayMaster` 分区是关的。实测(扫 `site/dist` 全部站内 `href`):

- 每个日主页**唯一**的入站链接来自它自己的另一语言版本(语言切换)
- 首页十日主矩阵、Library、页头、页脚都不链它们;页内「与其他日主」名单和上下篇导航指向已发布兄弟页的链接也被灰显(甲木页 82 处灰显)
- 搜索引擎只能从 sitemap 发现这些页,规格 §5「内链网状结构」在这里完全没有生效

另:`3f71ce75` 提交说明写「日主分区页面内容进 dist(noindex……)」,但产物里这 10 页**没有** noindex(只有草稿才 noindex),与说明不符。

### 2. 「S08 打开日主分区后链接自动恢复」做不到

实测临时把 `dayMaster.enabled` 改为 `true` 后构建:**构建失败,132 项**。

- 页脚(以及 About / App 等每个页面的页脚)链到 5 个**还没写**的日主页(己土 / 庚金 / 辛金 / 壬水 / 癸水)→ 产物死链
- `check_site_content.py` 判定戊土页里指向己土的 `future` 标记「既非草稿路由也不在未上线分区(疑似笔误)」→ FAIL

也就是说,照现在的机制,日主分区必须等 10 个日主全部发布才能打开;`docs/官网-上线操作手册.md` 第 10、161 行「S07 评审后逐批开分区」的流程走不通。

### 3. 根因:同一件事有三种判断

| 位置 | 判断方式 |
|---|---|
| 正文灰链插件 `rehype-gray-links.mjs`、日主页模板 `DayMasterPage.astro`、`NeighborsNav.astro` | `isReachable(path)` = 分区已上线 **且** 目标页确实存在(静态页或 `published: true` 的内容页)——**正确** |
| 页头 `Header.astro`、页脚 `Footer.astro` | `isLaunched(path)` = 只看分区开关,不看目标页是否存在 |
| 首页 `DayMasterGrid.astro`、`site/src/pages/en/library.astro`(及繁中版) | 写死 `not-launched`,不做任何判断 |

## 方案

### 1. 全站出链统一用 `isReachable`

- 把 `isReachable` 及其可达集计算从 `src/plugins/rehype-gray-links.mjs` 挪到数据层(建议 `site/src/data/reachability.mjs`),插件与组件都从这里导入——组件不应该从「插件文件」里取业务判断
- `Header.astro`、`Footer.astro`、`DayMasterGrid.astro`、`library.astro`(en / zh-hant)以及其他任何渲染站内链接的组件,一律改为:`isReachable(完整路径) ? <a> : 灰显`
  - 注意 `isReachable` 接收的是**带语言前缀的完整路径**(`/en/day-master/jia-wood`),而页头页脚现在传的是 `rest`;统一用 `langPath(lang, rest)` 转换后再判断
- 改完后 `isLaunched` 只在可达性模块内部使用,组件里不应再直接调用它;删除首页与 Library 里写死的 `not-launched`
- 全站搜索 `not-launched` 与 `isLaunched(`,逐处确认都已走 `isReachable`

### 2. 打开日主分区

- `site/src/data/launch.json` 的 `dayMaster.enabled` 改为 `true`
- **分区开关的含义随之改为「该分区允许出链」**:目标页存在才出链,没写的照旧灰显。在 `launch.json` 相关注释、`CLAUDE.md`「官网内容守护栏」的 launch.json 条目、`docs/官网-上线操作手册.md` 第 10 行与第 161 行、`docs/官网实现-slices/S07-首批内容生产.md` 的发布流程里同步写明这个含义
- 以后每发布一批内容页,不需要再等整个分区写完

### 3. 校验脚本的 `future` 规则改为按「规划路由」判断

`tools/check_site_content.py` 现在的规则是「`future` 只能指向草稿路由或未上线分区」,分区打开后指向尚未写的页(连草稿文件都没有)就会被误判为笔误。改为:

- `future` 合法 ⇔ 目标**不可达**,且目标在「规划路由全集」内
- 规划路由全集 = `KNOWN_STATIC_ROUTES` ∪ 内容文件(含草稿)推导的路由 ∪ `site/src/data/terms.json` 各组条目的 `path` × 两种语言(日主、十神、五行、神煞等)
- 不在规划路由全集内 → 仍判为疑似笔误 FAIL(保留拦截笔误的能力,例如 `/day-master/jia-wod`)
- Python 侧的可达性(用于源级死链判定)与 TS 侧 `isReachable` 同一口径:分区已上线 ∧(静态路由 ∨ 已发布内容)

### 4. 新增孤页检查(防止再出现)

在 `tools/check_site_seo.py`(已在构建链末尾)加一条:

- 每个 indexable 页,必须至少有 1 条来自**其他页面**的站内入链;入链来源排除自身和它的 hreflang 语言兄弟页
- 不满足 → FAIL,列出孤页及其语言兄弟
- 这条规则也意味着:以后要关掉某个分区,须先把该分区已发布的页改回 `published: false`,否则会被孤页检查拦下——在上线手册里写明

## 测试

- `site/tests/test_s06.py` 增加负向夹具:复制 dist,删除指向某个 indexable 页的全部入链(保留语言兄弟链接)→ checker FAIL 并点名该页;恢复后 PASS
- `site/tests/test_content_future.py`(或新文件)增加:
  - 分区已上线、目标无任何内容文件、但在 `terms.json` 规划路由内 → `future` 合法
  - 目标不在规划路由全集(笔误)→ FAIL
  - 目标已可达却仍标 `future` → 按现有规则处理(剥离或报错,保持现状)
- 构建产物断言:
  - 5 个已发布日主页在首页十日主矩阵、Library、页脚、兄弟页名单、上下篇导航中都是 `<a>`
  - 5 个未发布日主页在以上位置都是灰显,且 `site/dist` 中不存在指向它们的 `<a href>`

## 验收

- `cd site && npm run build` 通过(含 SEO checker 与新增的孤页检查);`python3 tools/check_site_content.py` PASS(产物死链 0)
- `node --test site/tests/*.test.mjs`、`python3 -I site/tests/test_launch.py`、`python3 -I site/tests/test_s06.py`、`python3 -I site/tests/test_content_future.py` 全部通过
- 交付报告附:10 个已发布日主页各自的入站链接数(排除语言兄弟页后应 ≥1,预期远多于 1)
- `grep -rn "isLaunched(" site/src/components site/src/pages` 无结果

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文(「官网内容守护栏」「官网 SEO 守护栏」为强制项)与 `docs/官网实现-slices/README.md` 全系列红线
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播:禁止空 catch / 吞异常 / 用默认值掩盖失败
- 不得新增任何依赖
- 构建只用 `cd site && npm run build`

## 实施记录(2026-11-30,commit `48eccb4`)

按任务书全量实施,另有两处按当前树状态(任务书针对 `3f71ce75` 写就,本分支已含 S07 批次二~五)的适配:

- **tenGods 分区一并打开**(任务书只点名 dayMaster):本分支十神 10+10 页与总览 1+1 页均已发布(published+reviewedBy),它们与日主页同为「已发布但分区关」的孤页形态——孤页检查上线上后必然命中;按「开关 = 允许出链」的新语义,分区内容齐备即可开。dayMaster 全 10 干同样已发布,「5 个未发布日主页灰显」的验收场景在本分支已不存在,对应断言转为「五行/神煞等未发布词条在 Library 保持灰显 + dist 无其 <a>」。
- **新建 `/guides/day-master-strength` 双语草稿**:新 future 规则暴露 42 处(十神 21 页 × 2 腿)指向该指南的 future 链接——指南在 S07 规划内但无内容文件,按 checker 既有哲学(「草稿也算规划中」)以 `published: false` 草稿声明路由,待指南批次填充与用户过目。
- 验证:`npm run build` 58 页 / SEO checker PASS(含孤页规则 13);`check_site_content.py` 44 文件 PASS;node 30/30、`test_launch` 5/5、`test_s02` 9/9、`test_content_future` 6/6(新增 C2/C/D/E 用例)、`test_s06` 11/11(新增孤页负向夹具,strip 29 页后 FAIL 点名)。
- 日主页入链数(排除自身与语言兄弟)55–56 条/页,孤页 0;`grep isLaunched( site/src/{components,pages}` 零残留。
- 验收中「删入链→FAIL→恢复 PASS」由 test_s06 夹具覆盖;「10 个已发布日主页为 <a>」升级为 20 页(双腿全发布)。
