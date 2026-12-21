# TASK-44 官网标题加上用户真正会搜的词(合盘配对 / 日主 / 十神 / 首页)

> 2026-12-21 来源:用户给的 6 条 SEO 原则(分词、一页一事、长尾、交集匹配 + 外链、点击率、真回答),review 方对照官网代码逐条走查后的改进计划第一批。
> 只动官网,Linux 即可。优先级 P1(改动小、见效快)。**排在 TASK-42 之后做**(两者都改首页)。
> 含一步真人过目:各类标题的**模板**和几个特例,交用户过目后再批量写入(不是逐页过目)。
> 官网 2026-12-18 已上线:合入后按 `docs/官网-上线操作手册.md` 重新部署才生效。

## 背景

走查时统计了英文可收录页(84 页)里用户常搜的说法:

| 搜索说法 | 出现页数 | 说明 |
|---|---|---|
| compatibility(配对页标题里) | 55 个配对页 **0 个** | 标题是「Bing Fire and Geng Metal: Sun on Ore」,用户搜的是「bing fire geng metal compatibility」 |
| Yang Wood / Yin Wood 等(日主页标题里) | 10 个日主页 **0 个** | 标题是「Jia Wood Day Master (甲木)」,英文用户大量按「yang wood day master personality」搜 |
| personality | 0 | 同上 |
| chinese astrology | 2 | App 英文名就是「KnowFate - Chinese Astrology」,首页标题却没有 |

繁中配对页的标题更弱:45 页的副题都是「只看日主的一對」,10 个自配对都是「同一個日主的一對」,标题之间几乎只差两个天干。

**用户决策(2026-12-21)**:标题可以用「personality」这个词,正文仍按「倾向」写、不下定论。

### 关键事实(改之前先知道)

- 内容页的 `<title>` 和 H1 是同一个字段(frontmatter `title`,`ArticleLayout.astro` 第 238 行直接渲染)。改标题 = 同时改 H1,这正是想要的(标题、H1 都带关键词)。
- `BaseHead.astro` 只在「标题 + ` | KnowFate`」总长 ≤ 60 时才加品牌后缀;SEO 检查 `TITLE_MAX = 60` 按整串算。标题本体超过 49 个字符时后缀会自动去掉,这没关系。
- OG 图不用标题文字(`tools/build_site_og.py` 按页面类型写固定文字),改标题**不用**重建 OG 图和字体。
- 问答锚点 id 不受影响(id 已发布,永不改)。
- 只改 `title`,**不改** `description`、正文、`updated` 日期和 `reviewedBy`(标题措辞调整不算内容修订)。

## 44.1 英文合盘配对页(55 页)

- 模板:`{A} and {B} Compatibility: {意象}`,`{意象}` 沿用现有标题冒号后面的部分。
- 自配对页把「Two Ji Earths」这类写法统一改成 `{A} and {A}`,因为用户搜的是「ji earth and ji earth compatibility」。
- 套模板后超过 60 个字符的,退成 `{A} and {B} Compatibility in BaZi`。按现在的意象算,会退的有 6 页:Ding/Ding、Geng/Geng、Geng/Ren、Ji/Xin、Jia/Ren、Wu/Geng(实施时用脚本重算,以脚本为准)。
- 例:`Bing Fire and Geng Metal Compatibility: Sun on Ore`(50)。

## 44.2 繁中合盘配对页(55 页)

现在的副题「只看日主的一對 / 同一個日主的一對」每页都一样,换成每页不同、带关键词的写法。草稿模板(交用户过目):

- 不同天干:`{甲木}與{庚金}合盤配對:{七殺}與{偏財}`——两个十神取自 `site/src/data/compat-pairs.json`(先写「B 看 A」,再写「A 看 B」,与该页描述第一句的顺序一致)。
- 自配对:`兩個{丙火}合盤配對:{比肩}相見`。
- 备选(用户也可以选这种):`{甲木}和{庚金}合不合?八字日主配對`——贴近「合不合」的搜索习惯,但读起来像要给结论,和「不打分数」有点冲突,所以默认用上一种。

## 44.3 英文日主页(10 页)

- 模板:`{Jia Wood} ({Yang Wood}) Day Master: Personality & Strengths`。阴阳取自 `terms.json` / 引擎,不手写。最长的是 Geng Metal,59 个字符。
- 繁中日主页标题已经有「性格傾向」,不改。

## 44.4 英文十神页(10 页)

- 模板:`{Seven Killings} ({七杀}) in BaZi: Meaning & How to Find It`,最长 56 个字符。现在的写法是「… in Your BaZi Chart」,用户搜的是「seven killings bazi meaning」。
- 繁中十神页不改。

## 44.5 首页和排盘器页

- 英文首页标题现在是「BaZi (Four Pillars of Destiny), read honestly」,改成带「Chinese Astrology」的写法。草稿:`BaZi & Chinese Astrology: Four Pillars, Read Honestly`(52)。
- 排盘器页现在还是占位页(「即将开放,留下邮箱」),**标题先不改成「Free BaZi Calculator…」**:工具没做出来就承诺免费工具,点进来的人会立刻跳回去。等 TASK-45 上线排盘器时,由 TASK-45 一起换。
- 排盘器页上两个「Read more」(`site/src/pages/en/bazi-calculator.astro`,都指向 `/en/about`)改成说明去向的链接文字,例如「How True Solar Time is calculated」「Why the day changes at 23:00」(按链接所在段落定)。繁中页同位置的两个「了解更多」(`site/src/pages/zh-hant/bazi-calculator.astro`)同样处理。这是 Lighthouse SEO 92 分的唯一扣分项。

## 44.6 Library 的 OG 图副题

- `tools/build_site_og.py` 第 69–70 行,Library 的 OG 副题写着「Day masters, ten gods, five elements」「日主 · 十神 · 五行」,五行还没上线(和 TASK-42 处理的标题同一个问题)。
- 改成不列举分区的写法,以后开新分区也不会过期。草稿:`Plain-English BaZi references` / `子平八字的繁中參考`(交用户过目)。
- 这一步要走 OG + 字体链(CLAUDE.md「官网 SEO 守护栏」):`build_site_fonts.py` → `build_site_og.py` → `build_site_og.py --check`。

## 做法

1. 写一个一次性脚本(放 `tools/`,或写完即删,在实施记录里说明),按 44.1–44.4 的模板改 frontmatter `title`。模板里用到的名字一律从 `terms.json` / `compat-pairs.json` 取,不手写。
2. 先输出一份「旧标题 → 新标题」对照表(四类各全量列出,含长度),连同 44.2 的两种写法、44.5 的首页草稿、44.6 的 OG 副题,**交用户过目**。用户确认前不写入。
3. 用户确认后写入、构建、提交。

## 验收

- `python3 tools/check_site_content.py` PASS;`cd site && npm run build` PASS(SEO 检查:标题 ≤ 60、无重复标题)。
- 英文 55 个配对页标题都含「Compatibility」;10 个日主页标题都含「Yang/Yin」和「Personality」;10 个十神页标题都含「Meaning」。
- 繁中 55 个配对页标题互不相同,不再有「只看日主的一對」「同一個日主的一對」。
- 除 `title` 外,内容文件没有别的改动(`git diff` 只有 `title:` 行)。
- 排盘器页的 Lighthouse SEO 分数回到 100。
- 繁体检查、缺字检查 PASS(新标题里的字若不在繁体字体里,按字体链重建)。

## 全局约束

- 开工前读 CLAUDE.md 全文;官网内容守护栏、SEO 守护栏照做。
- 提交三段式(Why / What / Impact)。
- 不加依赖;脚本出错要报错,不用默认值兜底(例如某页的意象解析不出来 → 报错并点名该页)。
