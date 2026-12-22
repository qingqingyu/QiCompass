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

## 实施记录(2026-12-22)

分支 `guanwang`(基于 main `b577a3e5`,含生肖分区发布),两个提交:`0c22a27f`(44.1–44.4 标题 + 44.6 分享图副题)、`d9723068`(44.5 链接文字);并入 main `c5ae9b88`(TASK-45)后再做 44.5。

**双 review(2026-12-22,Three Check + code-review-expert 交替)**:没有查出代码 / 数据问题——130 个标题逐页对 `terms.json` / `compat-pairs.json` / 各页 `polarity` 核过,`<title>` / H1 / og:title / JSON-LD headline 与 frontmatter 一致,manifest 三向哈希(script / 12 张 PNG / 24 个字体)独立复核一致;修的只有文档:第 1 轮 Three Check 查出实施记录 4 处与事实不符(英文对照表 23 个占位页仍写意象版、合计行仍是「6 页」;粘贴进来的干跑文件自带第二个 H1 与「未写入,等确认」;兜底长度区间 43–47 实为 42–47;「以 description 首句顺序为准」对 6 页不成立),`b57ac0ff` 收口——四张对照表按已提交的 frontmatter 重新生成,其余三张与原表逐行相同;第 2 轮 Three Check 补本段(`9407d844`);第 2 轮 code-review-expert 查出 `README-2026-11-27.md` 状态表本任务仍写「待实施」,随本提交同步。标题 / 副题 / 链接文字(用户拍板的文案)一字未动。

**用户逐题拍板(2026-12-22,一题一题问)**
1. 占位意象的 23 个英文配对页 → 用兜底写法 `{A} and {B} Compatibility in BaZi`(与 6 页超长页同款,共 29 页;其余 26 页保留真意象)。
2. 繁中配对标题 → 默认案 `{甲木}與{庚金}合盤配對:{七殺}與{偏財}`(A 看 B 在前——任务书 44.2 文字里「先写 B 看 A」是笔误,以其例子为准;两个十神按 `compat-pairs.json` 的 `tenGodAtoB` / `tenGodBtoA` 取,不跟各页 description 首句走——那一句两个方向的先后并不统一,45 页里 39 页「A 看 B」在前、6 页「B 看 A」在前);自配对 `兩個{丙火}合盤配對:{比肩}相見`。(与 TASK-47 生肖配对的「合不合?」写法不同:两类页的搜索习惯不同,用户分别拍板。)
3. 排盘器页两处链接文字 → 英文按任务书、繁中用起草稿「真太陽時怎麼算」「為什麼 23:00 就換日」;首页标题的过渡版跳过(TASK-45.5 已直接换成 Free BaZi Calculator 版)。
4. Library 分享图副题 → en「Plain-English BaZi references」/ zh-hant「白話八字參考」(任务书原稿「子平八字的繁中參考」对繁中读者别扭,「繁中」是内部说法)。

**做了什么**
- 一次性脚本 `/tmp/task44/apply.py`(写完即删,不入库):名字一律取自 `terms.json` / `compat-pairs.json` 与各页 frontmatter;解析不出就报错点名;写入前断言 130 个新标题互不相同且 ≤ 60;只改 frontmatter 的 `title` 行(`git diff` 只有 `title:` 行)。
- 英文配对 55 页:`{A} and {B} Compatibility: {意象}`(50–60)/ 兜底 `{A} and {B} Compatibility in BaZi`(42–47);繁中配对 55 页 13–15 字;英文日主 10 页 54–59;英文十神 10 页 48–56。
- `tools/build_site_og.py` Library 副题;按连体产物链重建两张 OG 图 + manifest(字体子集无变化)。
- `CalculatorPage.astro` 四处链接文字。

**验收**:`python3 tools/check_site_content.py` PASS(344 个文件);`cd site && npm run build` PASS(360 页,SEO 检查标题 ≤ 60 且无重复);英文 55 个配对页标题都含 Compatibility、10 个日主页都含 Yang/Yin 与 Personality、10 个十神页都含 Meaning;繁中 55 个配对页标题互不相同;繁体检查、缺字检查 PASS;Lighthouse 移动端 SEO:排盘器页与日主查询页 en / zh-hant 均 100(改前排盘器页 92);`python3 tools/check.py --base main` 全 PASS。

**旧→新标题对照表**(2026-12-22 双 review 时按已提交的 frontmatter 重新生成,与写入结果逐行一致:英文配对的「新标题」列就是页面 `<title>` / H1 的本体,繁中并列默认案(已写入)与备选案)

拍板前交用户过目的干跑版(2026-12-21,`/tmp/task44/dry_run.py`)里,英文占位意象页的「新标题」列展示的是意象版(如「Bing Fire and Gui Water Compatibility: A Day Master Pair」),合计行写的是「退成兜底写法的 6 页」;拍板 1 之后这 23 页实际写入的是兜底写法,下表已按写入结果更新(备注列点明每页退成兜底的原因)。

| 页面 | 旧标题 | 长 | 新标题 | 长 | 备注 |
|---|---|---|---|---|---|
| bing-fire-and-bing-fire | Two Bing Fires: A Same-Stem BaZi Pair | 37 | Bing Fire and Bing Fire Compatibility in BaZi | 45 | 意象是占位「A Same-Stem BaZi Pair」,拍板 1 用兜底 |
| bing-fire-and-ding-fire | Bing Fire and Ding Fire: Sun and Lamp | 37 | Bing Fire and Ding Fire Compatibility: Sun and Lamp | 51 |  |
| bing-fire-and-geng-metal | Bing Fire and Geng Metal: Sun on Ore | 36 | Bing Fire and Geng Metal Compatibility: Sun on Ore | 50 |  |
| bing-fire-and-gui-water | Bing Fire and Gui Water: A Day Master Pair | 42 | Bing Fire and Gui Water Compatibility in BaZi | 45 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| bing-fire-and-ji-earth | Bing Fire and Ji Earth: The Sun over a Garden | 45 | Bing Fire and Ji Earth Compatibility: The Sun over a Garden | 59 |  |
| bing-fire-and-ren-water | Bing Fire and Ren Water: Sun and River | 38 | Bing Fire and Ren Water Compatibility: Sun and River | 52 |  |
| bing-fire-and-wu-earth | Bing Fire and Wu Earth: Sunlight on a Mountain | 46 | Bing Fire and Wu Earth Compatibility: Sunlight on a Mountain | 60 |  |
| bing-fire-and-xin-metal | Bing Fire and Xin Metal: A Day Master Pair | 42 | Bing Fire and Xin Metal Compatibility in BaZi | 45 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| ding-fire-and-ding-fire | Two Ding Fires: Lamps on the Same Desk | 38 | Ding Fire and Ding Fire Compatibility in BaZi | 45 | 超 60,退成兜底 |
| ding-fire-and-geng-metal | Ding Fire and Geng Metal: Flame and Ore | 39 | Ding Fire and Geng Metal Compatibility: Flame and Ore | 53 |  |
| ding-fire-and-gui-water | Ding Fire and Gui Water: Lamp in the Rain | 41 | Ding Fire and Gui Water Compatibility: Lamp in the Rain | 55 |  |
| ding-fire-and-ji-earth | Ding Fire and Ji Earth: A Day Master Pair | 41 | Ding Fire and Ji Earth Compatibility in BaZi | 44 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| ding-fire-and-ren-water | Ding Fire and Ren Water: A Day Master Pair | 42 | Ding Fire and Ren Water Compatibility in BaZi | 45 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| ding-fire-and-wu-earth | Ding Fire and Wu Earth: Lamp and Mountain | 41 | Ding Fire and Wu Earth Compatibility: Lamp and Mountain | 55 |  |
| ding-fire-and-xin-metal | Ding Fire and Xin Metal: A Day Master Pair | 42 | Ding Fire and Xin Metal Compatibility in BaZi | 45 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| geng-metal-and-geng-metal | Two Geng Metals: Two Blades, One Whetstone | 42 | Geng Metal and Geng Metal Compatibility in BaZi | 47 | 超 60,退成兜底 |
| geng-metal-and-gui-water | Geng Metal and Gui Water: Blade and Dew | 39 | Geng Metal and Gui Water Compatibility: Blade and Dew | 53 |  |
| geng-metal-and-ren-water | Geng Metal and Ren Water: The Blade in the River | 48 | Geng Metal and Ren Water Compatibility in BaZi | 46 | 超 60,退成兜底 |
| geng-metal-and-xin-metal | Geng Metal and Xin Metal: A Day Master Pair | 43 | Geng Metal and Xin Metal Compatibility in BaZi | 46 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| gui-water-and-gui-water | Two Gui Waters: Rain on the Same Roof | 37 | Gui Water and Gui Water Compatibility: Rain on the Same Roof | 60 |  |
| ji-earth-and-geng-metal | Ji Earth and Geng Metal: Soil and Raw Ore | 41 | Ji Earth and Geng Metal Compatibility: Soil and Raw Ore | 55 |  |
| ji-earth-and-gui-water | Ji Earth and Gui Water: A Day Master Pair | 41 | Ji Earth and Gui Water Compatibility in BaZi | 44 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| ji-earth-and-ji-earth | Two Ji Earths: Neighboring Gardens | 34 | Ji Earth and Ji Earth Compatibility: Neighboring Gardens | 56 |  |
| ji-earth-and-ren-water | Ji Earth and Ren Water: The Bank and the River | 46 | Ji Earth and Ren Water Compatibility: The Bank and the River | 60 |  |
| ji-earth-and-xin-metal | Ji Earth and Xin Metal: Garden Soil and a Jewel | 47 | Ji Earth and Xin Metal Compatibility in BaZi | 44 | 超 60,退成兜底 |
| jia-wood-and-bing-fire | Jia Wood and Bing Fire: The Tree and the Sun | 44 | Jia Wood and Bing Fire Compatibility: The Tree and the Sun | 58 |  |
| jia-wood-and-ding-fire | Jia Wood and Ding Fire: A Day Master Pair | 41 | Jia Wood and Ding Fire Compatibility in BaZi | 44 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| jia-wood-and-geng-metal | Jia Wood and Geng Metal: A Day Master Pair | 42 | Jia Wood and Geng Metal Compatibility in BaZi | 45 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| jia-wood-and-gui-water | Jia Wood and Gui Water: A Day Master Pair | 41 | Jia Wood and Gui Water Compatibility in BaZi | 44 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| jia-wood-and-ji-earth | Jia Wood and Ji Earth: A Day Master Pair | 40 | Jia Wood and Ji Earth Compatibility in BaZi | 43 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| jia-wood-and-jia-wood | Two Jia Woods: A Same-Stem BaZi Pair | 36 | Jia Wood and Jia Wood Compatibility in BaZi | 43 | 意象是占位「A Same-Stem BaZi Pair」,拍板 1 用兜底 |
| jia-wood-and-ren-water | Jia Wood and Ren Water: The Tree on the Riverbank | 49 | Jia Wood and Ren Water Compatibility in BaZi | 44 | 超 60,退成兜底 |
| jia-wood-and-wu-earth | Jia Wood and Wu Earth: Tree Against Mountain | 44 | Jia Wood and Wu Earth Compatibility: Tree Against Mountain | 58 |  |
| jia-wood-and-xin-metal | Jia Wood and Xin Metal: Pruning and Timber | 42 | Jia Wood and Xin Metal Compatibility: Pruning and Timber | 56 |  |
| jia-wood-and-yi-wood | Jia Wood and Yi Wood: Two Kinds of Wood | 39 | Jia Wood and Yi Wood Compatibility: Two Kinds of Wood | 53 |  |
| ren-water-and-gui-water | Ren Water and Gui Water: River and Rain | 39 | Ren Water and Gui Water Compatibility: River and Rain | 53 |  |
| ren-water-and-ren-water | Two Ren Waters: A Same-Stem BaZi Pair | 37 | Ren Water and Ren Water Compatibility in BaZi | 45 | 意象是占位「A Same-Stem BaZi Pair」,拍板 1 用兜底 |
| wu-earth-and-geng-metal | Wu Earth and Geng Metal: A Mountain Full of Ore | 47 | Wu Earth and Geng Metal Compatibility in BaZi | 45 | 超 60,退成兜底 |
| wu-earth-and-gui-water | Wu Earth and Gui Water: A Day Master Pair | 41 | Wu Earth and Gui Water Compatibility in BaZi | 44 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| wu-earth-and-ji-earth | Wu Earth and Ji Earth: Mountain and Field | 41 | Wu Earth and Ji Earth Compatibility: Mountain and Field | 55 |  |
| wu-earth-and-ren-water | Wu Earth and Ren Water: Levee and River | 39 | Wu Earth and Ren Water Compatibility: Levee and River | 53 |  |
| wu-earth-and-wu-earth | Two Wu Earths: A Same-Stem BaZi Pair | 36 | Wu Earth and Wu Earth Compatibility in BaZi | 43 | 意象是占位「A Same-Stem BaZi Pair」,拍板 1 用兜底 |
| wu-earth-and-xin-metal | Wu Earth and Xin Metal: A Day Master Pair | 41 | Wu Earth and Xin Metal Compatibility in BaZi | 44 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| xin-metal-and-gui-water | Xin Metal and Gui Water: A Day Master Pair | 42 | Xin Metal and Gui Water Compatibility in BaZi | 45 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| xin-metal-and-ren-water | Xin Metal and Ren Water: Needle in the River | 44 | Xin Metal and Ren Water Compatibility: Needle in the River | 58 |  |
| xin-metal-and-xin-metal | Two Xin Metals: A Same-Stem BaZi Pair | 37 | Xin Metal and Xin Metal Compatibility in BaZi | 45 | 意象是占位「A Same-Stem BaZi Pair」,拍板 1 用兜底 |
| yi-wood-and-bing-fire | Yi Wood and Bing Fire: A Day Master Pair | 40 | Yi Wood and Bing Fire Compatibility in BaZi | 43 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| yi-wood-and-ding-fire | Yi Wood and Ding Fire: A Day Master Pair | 40 | Yi Wood and Ding Fire Compatibility in BaZi | 43 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| yi-wood-and-geng-metal | Yi Wood and Geng Metal: The Vine and the Blade | 46 | Yi Wood and Geng Metal Compatibility: The Vine and the Blade | 60 |  |
| yi-wood-and-gui-water | Yi Wood and Gui Water: Rain on a Flower | 39 | Yi Wood and Gui Water Compatibility: Rain on a Flower | 53 |  |
| yi-wood-and-ji-earth | Yi Wood and Ji Earth: A Day Master Pair | 39 | Yi Wood and Ji Earth Compatibility in BaZi | 42 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| yi-wood-and-ren-water | Yi Wood and Ren Water: A Day Master Pair | 40 | Yi Wood and Ren Water Compatibility in BaZi | 43 | 意象是占位「A Day Master Pair」,拍板 1 用兜底 |
| yi-wood-and-wu-earth | Yi Wood and Wu Earth: Grass on the Ridge | 40 | Yi Wood and Wu Earth Compatibility: Grass on the Ridge | 54 |  |
| yi-wood-and-xin-metal | Yi Wood and Xin Metal: Shears and Flowers | 41 | Yi Wood and Xin Metal Compatibility: Shears and Flowers | 55 |  |
| yi-wood-and-yi-wood | Two Yi Woods: Vines on the Same Trellis | 39 | Yi Wood and Yi Wood Compatibility: Vines on the Same Trellis | 60 |  |

合计 55 页:保留真意象的 26 页;用兜底写法的 29 页 = 套模板后超 60 的 6 页(ding-fire-and-ding-fire, geng-metal-and-geng-metal, geng-metal-and-ren-water, ji-earth-and-xin-metal, jia-wood-and-ren-water, wu-earth-and-geng-metal)+ 意象是占位的 23 页(备注列「拍板 1 用兜底」的各行)。

| 页面 | 旧标题 | 新标题(默认案,已写入) | 长 | 备选案 | 长 |
|---|---|---|---|---|---|
| bing-fire-and-bing-fire | 兩位丙火:同一個日主的一對 | 兩個丙火合盤配對:比肩相見 | 13 | 兩個丙火合不合?八字日主配對 | 14 |
| bing-fire-and-ding-fire | 丙火與丁火:只看日主的一對 | 丙火與丁火合盤配對:劫財與劫財 | 15 | 丙火和丁火合不合?八字日主配對 | 15 |
| bing-fire-and-geng-metal | 丙火與庚金:只看日主的一對 | 丙火與庚金合盤配對:偏財與七殺 | 15 | 丙火和庚金合不合?八字日主配對 | 15 |
| bing-fire-and-gui-water | 丙火與癸水:只看日主的一對 | 丙火與癸水合盤配對:正官與正財 | 15 | 丙火和癸水合不合?八字日主配對 | 15 |
| bing-fire-and-ji-earth | 丙火與己土:太陽底下的一畝田 | 丙火與己土合盤配對:傷官與正印 | 15 | 丙火和己土合不合?八字日主配對 | 15 |
| bing-fire-and-ren-water | 丙火與壬水:太陽與大江 | 丙火與壬水合盤配對:七殺與偏財 | 15 | 丙火和壬水合不合?八字日主配對 | 15 |
| bing-fire-and-wu-earth | 丙火與戊土:日照山岡 | 丙火與戊土合盤配對:食神與偏印 | 15 | 丙火和戊土合不合?八字日主配對 | 15 |
| bing-fire-and-xin-metal | 丙火與辛金:只看日主的一對 | 丙火與辛金合盤配對:正財與正官 | 15 | 丙火和辛金合不合?八字日主配對 | 15 |
| ding-fire-and-ding-fire | 兩位丁火:同一張桌上的兩盞燈 | 兩個丁火合盤配對:比肩相見 | 13 | 兩個丁火合不合?八字日主配對 | 14 |
| ding-fire-and-geng-metal | 丁火與庚金:爐火與礦 | 丁火與庚金合盤配對:正財與正官 | 15 | 丁火和庚金合不合?八字日主配對 | 15 |
| ding-fire-and-gui-water | 丁火與癸水:雨中的燈 | 丁火與癸水合盤配對:七殺與偏財 | 15 | 丁火和癸水合不合?八字日主配對 | 15 |
| ding-fire-and-ji-earth | 丁火與己土:只看日主的一對 | 丁火與己土合盤配對:食神與偏印 | 15 | 丁火和己土合不合?八字日主配對 | 15 |
| ding-fire-and-ren-water | 丁火與壬水:只看日主的一對 | 丁火與壬水合盤配對:正官與正財 | 15 | 丁火和壬水合不合?八字日主配對 | 15 |
| ding-fire-and-wu-earth | 丁火與戊土:只看日主的一對 | 丁火與戊土合盤配對:傷官與正印 | 15 | 丁火和戊土合不合?八字日主配對 | 15 |
| ding-fire-and-xin-metal | 丁火與辛金:只看日主的一對 | 丁火與辛金合盤配對:偏財與七殺 | 15 | 丁火和辛金合不合?八字日主配對 | 15 |
| geng-metal-and-geng-metal | 兩位庚金:兩把刀,一塊砥石 | 兩個庚金合盤配對:比肩相見 | 13 | 兩個庚金合不合?八字日主配對 | 14 |
| geng-metal-and-gui-water | 庚金與癸水:只看日主的一對 | 庚金與癸水合盤配對:傷官與正印 | 15 | 庚金和癸水合不合?八字日主配對 | 15 |
| geng-metal-and-ren-water | 庚金與壬水:河床上的刀 | 庚金與壬水合盤配對:食神與偏印 | 15 | 庚金和壬水合不合?八字日主配對 | 15 |
| geng-metal-and-xin-metal | 庚金與辛金:只看日主的一對 | 庚金與辛金合盤配對:劫財與劫財 | 15 | 庚金和辛金合不合?八字日主配對 | 15 |
| gui-water-and-gui-water | 兩位癸水:落在同一片屋頂上的雨 | 兩個癸水合盤配對:比肩相見 | 13 | 兩個癸水合不合?八字日主配對 | 14 |
| ji-earth-and-geng-metal | 己土與庚金:田土與生鐵 | 己土與庚金合盤配對:傷官與正印 | 15 | 己土和庚金合不合?八字日主配對 | 15 |
| ji-earth-and-gui-water | 己土與癸水:只看日主的一對 | 己土與癸水合盤配對:偏財與七殺 | 15 | 己土和癸水合不合?八字日主配對 | 15 |
| ji-earth-and-ji-earth | 兩位己土:同一個日主的一對 | 兩個己土合盤配對:比肩相見 | 13 | 兩個己土合不合?八字日主配對 | 14 |
| ji-earth-and-ren-water | 己土與壬水:只看日主的一對 | 己土與壬水合盤配對:正財與正官 | 15 | 己土和壬水合不合?八字日主配對 | 15 |
| ji-earth-and-xin-metal | 己土與辛金:田土裡的一枚珠玉 | 己土與辛金合盤配對:食神與偏印 | 15 | 己土和辛金合不合?八字日主配對 | 15 |
| jia-wood-and-bing-fire | 甲木與丙火:只看日主的一對 | 甲木與丙火合盤配對:食神與偏印 | 15 | 甲木和丙火合不合?八字日主配對 | 15 |
| jia-wood-and-ding-fire | 甲木與丁火:只看日主的一對 | 甲木與丁火合盤配對:傷官與正印 | 15 | 甲木和丁火合不合?八字日主配對 | 15 |
| jia-wood-and-geng-metal | 甲木與庚金:只看日主的一對 | 甲木與庚金合盤配對:七殺與偏財 | 15 | 甲木和庚金合不合?八字日主配對 | 15 |
| jia-wood-and-gui-water | 甲木與癸水:只看日主的一對 | 甲木與癸水合盤配對:正印與傷官 | 15 | 甲木和癸水合不合?八字日主配對 | 15 |
| jia-wood-and-ji-earth | 甲木與己土:只看日主的一對 | 甲木與己土合盤配對:正財與正官 | 15 | 甲木和己土合不合?八字日主配對 | 15 |
| jia-wood-and-jia-wood | 兩位甲木:同一個日主的一對 | 兩個甲木合盤配對:比肩相見 | 13 | 兩個甲木合不合?八字日主配對 | 14 |
| jia-wood-and-ren-water | 甲木與壬水:只看日主的一對 | 甲木與壬水合盤配對:偏印與食神 | 15 | 甲木和壬水合不合?八字日主配對 | 15 |
| jia-wood-and-wu-earth | 甲木與戊土:大樹與山 | 甲木與戊土合盤配對:偏財與七殺 | 15 | 甲木和戊土合不合?八字日主配對 | 15 |
| jia-wood-and-xin-metal | 甲木與辛金:一把小刀與一根大樹 | 甲木與辛金合盤配對:正官與正財 | 15 | 甲木和辛金合不合?八字日主配對 | 15 |
| jia-wood-and-yi-wood | 甲木與乙木:同一種五行的兩個人 | 甲木與乙木合盤配對:劫財與劫財 | 15 | 甲木和乙木合不合?八字日主配對 | 15 |
| ren-water-and-gui-water | 壬水與癸水:只看日主的一對 | 壬水與癸水合盤配對:劫財與劫財 | 15 | 壬水和癸水合不合?八字日主配對 | 15 |
| ren-water-and-ren-water | 兩位壬水:同一個日主的一對 | 兩個壬水合盤配對:比肩相見 | 13 | 兩個壬水合不合?八字日主配對 | 14 |
| wu-earth-and-geng-metal | 戊土與庚金:山裡的礦脈 | 戊土與庚金合盤配對:食神與偏印 | 15 | 戊土和庚金合不合?八字日主配對 | 15 |
| wu-earth-and-gui-water | 戊土與癸水:只看日主的一對 | 戊土與癸水合盤配對:正財與正官 | 15 | 戊土和癸水合不合?八字日主配對 | 15 |
| wu-earth-and-ji-earth | 戊土與己土:只看日主的一對 | 戊土與己土合盤配對:劫財與劫財 | 15 | 戊土和己土合不合?八字日主配對 | 15 |
| wu-earth-and-ren-water | 戊土與壬水:堤防與大江 | 戊土與壬水合盤配對:偏財與七殺 | 15 | 戊土和壬水合不合?八字日主配對 | 15 |
| wu-earth-and-wu-earth | 兩位戊土:同一個日主的一對 | 兩個戊土合盤配對:比肩相見 | 13 | 兩個戊土合不合?八字日主配對 | 14 |
| wu-earth-and-xin-metal | 戊土與辛金:只看日主的一對 | 戊土與辛金合盤配對:傷官與正印 | 15 | 戊土和辛金合不合?八字日主配對 | 15 |
| xin-metal-and-gui-water | 辛金與癸水:只看日主的一對 | 辛金與癸水合盤配對:食神與偏印 | 15 | 辛金和癸水合不合?八字日主配對 | 15 |
| xin-metal-and-ren-water | 辛金與壬水:針落長河 | 辛金與壬水合盤配對:傷官與正印 | 15 | 辛金和壬水合不合?八字日主配對 | 15 |
| xin-metal-and-xin-metal | 兩位辛金:同一個日主的一對 | 兩個辛金合盤配對:比肩相見 | 13 | 兩個辛金合不合?八字日主配對 | 14 |
| yi-wood-and-bing-fire | 乙木與丙火:只看日主的一對 | 乙木與丙火合盤配對:傷官與正印 | 15 | 乙木和丙火合不合?八字日主配對 | 15 |
| yi-wood-and-ding-fire | 乙木與丁火:只看日主的一對 | 乙木與丁火合盤配對:食神與偏印 | 15 | 乙木和丁火合不合?八字日主配對 | 15 |
| yi-wood-and-geng-metal | 乙木與庚金:只看日主的一對 | 乙木與庚金合盤配對:正官與正財 | 15 | 乙木和庚金合不合?八字日主配對 | 15 |
| yi-wood-and-gui-water | 乙木與癸水:夜露與花 | 乙木與癸水合盤配對:偏印與食神 | 15 | 乙木和癸水合不合?八字日主配對 | 15 |
| yi-wood-and-ji-earth | 乙木與己土:只看日主的一對 | 乙木與己土合盤配對:偏財與七殺 | 15 | 乙木和己土合不合?八字日主配對 | 15 |
| yi-wood-and-ren-water | 乙木與壬水:只看日主的一對 | 乙木與壬水合盤配對:正印與傷官 | 15 | 乙木和壬水合不合?八字日主配對 | 15 |
| yi-wood-and-wu-earth | 乙木與戊土:山稜上的草 | 乙木與戊土合盤配對:正財與正官 | 15 | 乙木和戊土合不合?八字日主配對 | 15 |
| yi-wood-and-xin-metal | 乙木與辛金:花與剪 | 乙木與辛金合盤配對:七殺與偏財 | 15 | 乙木和辛金合不合?八字日主配對 | 15 |
| yi-wood-and-yi-wood | 兩位乙木:同一座棚架上的兩條藤 | 兩個乙木合盤配對:比肩相見 | 13 | 兩個乙木合不合?八字日主配對 | 14 |

| 页面 | 旧标题 | 新标题 | 长 |
|---|---|---|---|
| bing-fire | Bing Fire Day Master (丙火) | Bing Fire (Yang Fire) Day Master: Personality & Strengths | 57 |
| ding-fire | Ding Fire Day Master (丁火) | Ding Fire (Yin Fire) Day Master: Personality & Strengths | 56 |
| geng-metal | Geng Metal Day Master (庚金) | Geng Metal (Yang Metal) Day Master: Personality & Strengths | 59 |
| gui-water | Gui Water Day Master (癸水) | Gui Water (Yin Water) Day Master: Personality & Strengths | 57 |
| ji-earth | Ji Earth Day Master (己土) | Ji Earth (Yin Earth) Day Master: Personality & Strengths | 56 |
| jia-wood | Jia Wood Day Master (甲木) | Jia Wood (Yang Wood) Day Master: Personality & Strengths | 56 |
| ren-water | Ren Water Day Master (壬水) | Ren Water (Yang Water) Day Master: Personality & Strengths | 58 |
| wu-earth | Wu Earth Day Master (戊土) | Wu Earth (Yang Earth) Day Master: Personality & Strengths | 57 |
| xin-metal | Xin Metal Day Master (辛金) | Xin Metal (Yin Metal) Day Master: Personality & Strengths | 57 |
| yi-wood | Yi Wood Day Master (乙木) | Yi Wood (Yin Wood) Day Master: Personality & Strengths | 54 |


| 页面 | 旧标题 | 新标题 | 长 |
|---|---|---|---|
| companion | Companion (比肩) in Your BaZi Chart | Companion (比肩) in BaZi: Meaning & How to Find It | 48 |
| direct-officer | Direct Officer (正官) in Your BaZi Chart | Direct Officer (正官) in BaZi: Meaning & How to Find It | 53 |
| direct-resource | Direct Resource (正印) in Your BaZi Chart | Direct Resource (正印) in BaZi: Meaning & How to Find It | 54 |
| direct-wealth | Direct Wealth (正财) in Your BaZi Chart | Direct Wealth (正财) in BaZi: Meaning & How to Find It | 52 |
| eating-god | Eating God (食神) in Your BaZi Chart | Eating God (食神) in BaZi: Meaning & How to Find It | 49 |
| hurting-officer | Hurting Officer (伤官) in Your BaZi Chart | Hurting Officer (伤官) in BaZi: Meaning & How to Find It | 54 |
| indirect-resource | Indirect Resource (偏印) in Your BaZi Chart | Indirect Resource (偏印) in BaZi: Meaning & How to Find It | 56 |
| indirect-wealth | Indirect Wealth (偏财) in Your BaZi Chart | Indirect Wealth (偏财) in BaZi: Meaning & How to Find It | 54 |
| rob-wealth | Rob Wealth (劫财) in Your BaZi Chart | Rob Wealth (劫财) in BaZi: Meaning & How to Find It | 49 |
| seven-killings | Seven Killings (七杀) in Your BaZi Chart | Seven Killings (七杀) in BaZi: Meaning & How to Find It | 53 |
