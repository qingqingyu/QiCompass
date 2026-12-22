# TASK-46 生肖 12 页 + 生肖总览 + 2026 马年 / 2027 羊年页 + 生肖查询

> 2026-12-21 来源:用户给的 6 条 SEO 原则走查。「Chinese zodiac」「year of the goat 2027」「horse personality」这类词是这个领域搜索量最大的一簇,官网目前一页都没有(`launch.json` 的 `zodiac` 分区关着,内容目录 `site/src/content/zodiac/` 是空的)。
> 规格基础:`docs/官网实现-slices/S11-程序化二批.md` 的生肖两行 + 「生肖页附带改动」,以及 `docs/design-ref/website/README.md` §4.3「生肖」「生肖年份」骨架。本任务书写清做法和与规格不同的地方。
> 范围:backend(只加一张名字表)+ 官网,Linux 即可。**有截止日期**,见下。**与 TASK-45(排盘器)并行做**(用户 2026-12-21 拍板);46.5 生肖查询依赖 TASK-45.1 的端点。
> 含真人步骤:用户抽审 + 标题草稿过目。

## 截止日期

| 日子 | 事 |
|---|---|
| 2027-01-05 | 草稿全部就绪,交用户抽审 |
| **2027-01-10** | 上线(分区打开 + 页面发布 + 部署)。给搜索引擎留近一个月收录时间 |
| 2027-02-04 09:46(北京时间) | 立春,丁未羊年开始 |
| 2027-02-06 | 春节 |

春节前是「year of the goat 2027」「chinese zodiac 2027」搜索最集中的时候,一年只有一次。

## 差异化:按立春换年(这一点要在每页讲清楚)

多数生肖网站按春节换年,本站和 App、排盘引擎一致按立春换年。按引擎实算(`lunar_python`):

| 年份 | 立春(北京时间) | 春节 | 两种算法结果不同的出生日期 |
|---|---|---|---|
| 2026 丙午 | 2026-02-04 04:02 | 2026-02-17 | 2-04 至 2-16 出生:按立春属马,按春节属蛇 |
| 2027 丁未 | 2027-02-04 09:46 | 2027-02-06 | 2-04 至 2-05 出生:按立春属羊,按春节属马 |
| 2028 戊申 | 2028-02-04 15:31 | 2028-01-26 | 1-26 至 2-04 出生:按春节属猴,按立春属羊 |

页面里的这类数字一律来自导出数据,不手写。

## 46.1 数据导出

在 `tools/export_site_programmatic.py` 里新增一类 `zodiac`(该脚本的 CATEGORIES 设计就是为此准备的,不另起脚本),输出 `site/src/data/zodiac.json`,确定性、进 git,`--check` 自动覆盖(`tools/check.py` 的 `site-compat-data` 项名可改成更通用的名字,改了就同步 CLAUDE.md)。

每个地支一条:
- 生肖网址段:后端 `app/engine/pillars.py::ZODIAC_NAME` 的英文名转小写(rat、ox、tiger、rabbit、dragon、snake、horse、goat、monkey、rooster、dog、pig)。
- 生肖中文名:后端目前只有英文名,繁简中文名只写在 iOS `ZodiacHelper.swift` 里。**在 `pillars.py` 的 `ZODIAC_NAME` 旁边加简体、繁体两张表**(繁体:鼠牛虎兔龍蛇馬羊猴雞狗豬),作为单一来源;加一条测试,用纯文本解析 `ZodiacHelper.swift` 的两张表,断言与后端一致(iOS 那份暂不改成生成,只锁一致)。
- 地支、五行(`ZHI_ELEMENT`)、阴阳、藏干、对应月份(寅为正月起)、对应时辰。
- 好朋友(六合 1 + 三合 2)与需磨合(六冲 1):直接用 `terms.json` 的 `branchRelations`(已从 `branch_relations.py` 导出),不重算。
- **生肖年份表**:1924–2043 年(120 年,每个生肖 10 行),每年:年柱干支、纳音、立春时刻(北京时间 + UTC)、春节日期。用 `lunar_python`,在 backend venv 里跑(照现有类的做法经 `tools/backend_python.py`)。

年份页(2026、2027)额外导出:年柱、纳音、起止时刻(立春到次年立春)、12 个生肖与该年年支的关系(本命 / 六合 / 三合 / 六冲 / 相害 / 相刑,只用 `branch_relations.py` 已有的表,不新增关系种类)。

查表失败、未知地支 → 抛错退出,不用默认值兜底。

## 46.2 地支链接改成生肖网址

- `tools/export_site_terms.py` 第 20 行的注释写明 `earthlyBranches` 的 `/zodiac/{pinyin}` 是临时写法,「S11 导出时改挂 animal slug」。现在改:路径改成 `/zodiac/{animal}`,重跑导出,`python3 tools/check_term_sync.py` PASS。
- 已发布的 20 个日主页(en / zh-hant 各 10)季节表里手写了 `/en/zodiac/xu "future"` 这类链接,用脚本统一换成生肖网址(只改链接地址,可见文字不变,不用重新过目)。
- 验收:全站源码和构建产物里没有 `/zodiac/{拼音}` 链接(写进测试);规划路由全集随 `terms.json` 自动更新,内容校验 PASS。

## 46.3 页面

所有页面都要有「In short」答案框和带固定锚点 id 的 FAQ(`python3 tools/add_faq_ids.py` 生成),H2 按 `site/CONTENT_GUIDE.md` 写法。

**生肖页 `/{lang}/zodiac/{animal}`(12 × 2)**:按规格 §4.3「生肖」骨架:
- 地支与五行、阴阳、月份与时辰;
- 性格倾向(善意、不贴标签;标题可以用 Personality,正文讲倾向——用户 2026-12-21 拍板);
- 好朋友与需磨合,措辞沿用 App:英文「Natural friends」「Needs patience」,中文「好朋友」「需磨合」(`ios/QiCompass/QiCompass/L10n/L10n.swift` 第 71–76 行);不用「不和谐」「相克」这类吓人的词;
- 该生肖的年份表(10 行,列出立春起始时刻,并列春节日期作对照);
- 为什么按立春、不按春节(用上表的真实例子);
- 生肖只是八字八个字里的一个 → 引向排盘器和日主页;
- 正文提到常见别名,方便搜索匹配:Goat(也叫 Sheep / Ram)、Pig(Boar)、Rat(Mouse)。

**生肖总览 `/{lang}/zodiac`**:12 个生肖入口(真实 `<a>`)、怎么确定自己的生肖(立春规则 + 上面三年的对照表)、生肖查询工具位置(46.5)、链到生肖配对总览(TASK-47)。

**年份页 `/{lang}/zodiac/year-of-the-horse-2026`、`/{lang}/zodiac/year-of-the-goat-2027`**:年柱与纳音、起止时刻(立春到次年立春,北京时间并注 UTC)、和春节算法的差别、12 个生肖与该年的关系(本命年只作说明)。**不写**「犯太岁」「化解」「冲太岁」之类(规格红线),不写当年运势预测。

**标题草稿(交用户过目,长度已核对)**:

| 页面 | 英文 | 繁中 |
|---|---|---|
| 生肖页 | `Chinese Zodiac {Horse}: Personality, Years & Compatibility`(最长 58) | `屬{馬}:{午}火生肖的性格傾向、年份與配對` |
| 总览 | `Chinese Zodiac: Find Your Animal by Birth Date (Lichun)`(55) | `十二生肖:按立春查你的生肖` |
| 年份页 | `Year of the Goat 2027: Dates, Element & Each Animal`(51) | `2027 丁未羊年:起止時間、納音與各生肖` |

**附带改动**(规格「生肖页附带改动」):
- `site/src/lib/sections.mjs` 加生肖分区(Library 页、`llms.txt`、Library 描述会自动带上);Library 新增生肖 12 格;页脚加「Chinese zodiac」链接。
- `llms.txt` 里生肖按子→亥排序(与 TASK-42.2 同一套排序规则)。
- 从已发布页加内链:合盘总览里讲「生肖与地支」的段落链到生肖总览;日主页的地支链接已由 46.2 指过来。

## 46.4 守护栏

- 内容校验:`zodiac-year` 的 `yearPillar` / `startsAt` / `endsAt` 必须与 `zodiac.json` 一致(schema 注释写着「引擎导出,不手填」,现在只有注释,没有检查);`zodiac` 的 `friends` / `clash` 已有检查,保留。
- 独有正文:12 个生肖页每页去掉模板公共文字后 ≥ 300 词(英文)——照 `site/tests/test_compat_unique.py` 的做法加一个测试,并挂进 `tools/check.py`。
- 以上新检查都要带负向夹具(故意改错能被拦下)。

## 46.5 生肖查询(依赖 TASK-45.1 端点已部署)

- 放在生肖总览页,以及每个生肖页的右栏,**不单独建页**(避免一个只有表单的薄页)。
- 输入出生日期;出生在立春前后一天内时,提示补出生时间和城市。调 TASK-45 的公开端点,显示生肖并链到对应生肖页。
- 端点返回「立春当天时辰未知、年柱无法确定」时,如实提示补时间,不猜。
- 按春节算的结果不同时加一句说明:「按春节换年的网站会说你属 X」。
- 浏览器零历法计算。这一步不卡 2027-01-10 的上线:端点没上线就先发页面,查询工具后补。

## 46.6 抽审与发布

1. 2027-01-05 前全部草稿就绪(`published: false`)。
2. **用户抽审**:至少 3 个生肖页(英文 + 繁中)、生肖总览、两个年份页,连同上面的标题草稿。
3. 通过后,在**同一次改动**里打开 `launch.json` 的 `zodiac` 并把全部页面改成 `published: true` + `reviewedBy`(TASK-38.1 的规则:分区首开时开关与发布状态同一次改)。
4. 构建、合入 main,用户按上线手册部署。

## 验收

- `python3 tools/export_site_programmatic.py --check`、`python3 tools/check_site_content.py`、`python3 tools/check_term_sync.py`、`cd site && npm run build` 全部 PASS;`python3 tools/check.py --all` 全过(城市库 NOT-RUN 可保留)。
- 抽查 3 个生肖页的好朋友 / 需磨合与 App 一致;2026 马年页起止为 2026-02-04 04:02 到 2027-02-04 09:46(北京时间)。
- 全站没有 `/zodiac/{拼音}` 链接;sitemap 和 `llms.txt` 自动纳入新页面。
- 繁体检查、缺字检查 PASS(繁中新页面带进新字时按字体链重建;繁体字体若超过 600 KB 预算,在报告里写实测值,见 TASK-48)。

## 全局约束

- 开工前读 CLAUDE.md 全文;动 UI 前读 `DESIGN.md`。
- 遵守 `site/CONTENT_GUIDE.md` 的禁词清单;不写生肖每日 / 每月运势。
- 不加依赖;错误显式传播;提交三段式。
- 改 `pillars.py` 后跑后端全量测试。

## 实施记录

### 46.1 数据导出(2026-12-21)

实施方:Claude,工作树 `.worktrees/shengxiao`(分支 `task46`,基于 `0fb72ab`)。只做 46.1;46.2–46.6 未动。文件不改名、README 状态表未动。

#### 提交

| 提交 | 内容 |
|---|---|
| `d9cba34` fix(backend) | `year_pillar_ganzhi` 锚点修正(任务书外的附带修正,见「偏离」第 1 条) |
| `b654c54` feat(site,backend) | 46.1 主体 |
| `544c039` fix(site,backend) | 双 review 修复 |
| (本条) docs(tasks) | 本实施记录 |

#### 做了什么

1. **后端生肖名表**(`backend/app/engine/pillars.py`):`ZODIAC_NAME` 旁加 `ZODIAC_NAME_ZH`(鼠牛虎兔龙蛇马羊猴鸡狗猪)与 `ZODIAC_NAME_ZH_HANT`(鼠牛虎兔龍蛇馬羊猴雞狗豬),三表键集合用模块级 `assert` 锁。`backend/tests/test_zodiac_names.py` 用纯文本解析 iOS `ZodiacHelper.swift` 的 `zodiacToChar` / `zodiacToCharHant` / `zhiToZodiac` 三张表与后端逐项比对(文件缺失或解析不出 12 项 → 测试失败,不 skip),简体表另与 lunar_python `LunarUtil.SHENGXIAO` 对账。iOS 那份本次不改成生成。
2. **两支关系函数**(`backend/app/engine/branch_relations.py`):新增 `PAIR_RELATION_ORDER` 与 `relations_between(a, b)`,只读既有表(六合 / 三合 / 六冲 / 相害 / 相刑),同支记「本命」,多标签全列、固定序;未知地支报错。
3. **导出类 `zodiac`**(`tools/export_site_programmatic.py`):`CATEGORIES` 加一项 → `site/src/data/zodiac.json`(42 KB,进 git)。事实经 backend venv subprocess 取(新通用入口 `run_backend`,原 `backend_facts` 改走它);好朋友 / 需磨合直接读 `terms.json` 的 `branchRelations`;立春取 lunar_python 节气表、秒截断到分,逐年对账「年柱 = 立春时刻干支」,春节两种取法互验;纳音须在 `terms.json nayin` 组。`main()` 的「已写入」摘要改成每类自述(`SUMMARIES`),不再写死 `len(pairs)`。
4. **`--check` 映射**:`tools/check.py` 的 `site-compat-data` 改名 `site-programmatic-data`,触发条件加 `site/src/data/zodiac.json` 与 `backend/app/engine/branch_relations.py`(其余保持);`tools/tests/test_check.py` 同步并锁「旧项名不残留」;CLAUDE.md「官网内容守护栏」那一句同步。
5. **分区登记**:`site/src/lib/sections.mjs` 的 `SECTIONS` 加 `zodiac`(en `Chinese Zodiac` / `the 12 Chinese zodiac animals`;zh-hant `生肖` / `十二生肖`,排在 `compatibility` 之后)。**`launch.json` 未改**(开关仍 `false`)。没有已发布页 → `sectionIsLive` 为 false,`llms.txt` 与 Library 描述不变;`gen-llms.mjs` 只对「有页却未登记的分区」抛错,对「已登记无页面」不抛(看过 `classify` 的逻辑,`npm run build` 也过了)。`site/tests/sections.test.mjs` 补了登记与未上线判定。
   > **2026-12-21 合入 main 前更正(主 agent)**:并行会话当天把 TASK-42 合进 main(`9043c7f`),它重写了 `sections.mjs`——每个分区多一个 `title` 短名,首页描述 / Library 标题由 `site/src/lib/site-copy.mjs` 按已上线分区拼句子。把 `zodiac` 登记进去后 7 条 node 测试变红(缺 `title`;四个分区都上线时首页描述 en 富版 187 / 简版 228 字符,超出 140–160 分带,`pickHomeDescription` 会抛错)。所以**这次合入把分区登记撤回**,挪到 46.3 与 `site-copy.mjs` 的第四分区模板(含新句子)一起做——那句首页描述是要交用户过目的文案,归 46.6 抽审;TASK-47 的草稿页(`published: false`)不进 dist,不依赖这条登记。

#### `zodiac.json` 结构(46.3 / 46.4 / TASK-47 照它取数)

顶层四个键:`_meta`(来源 / 排序 / 口径 / 字段说明,页面作者看它,不用读导出脚本)/ `animals` / `years` / `yearPages`。译名(地支、藏干、纳音、五行)一律走 `terms.json`,`zodiac.json` 不重复存。

**`animals[]`**——12 条,按地支顺序子→亥:

| 字段 | 口径 |
|---|---|
| `slug` | 生肖网址段 `/{lang}/zodiac/{slug}`:`rat` `ox` `tiger` `rabbit` `dragon` `snake` `horse` `goat` `monkey` `rooster` `dog` `pig`(`ZODIAC_NAME` 英文名转小写) |
| `en` / `zh` / `zhHant` | `Horse` / `马` / `馬` |
| `branch` | 地支 `午`;译名与内链走 `terms.json groups.earthlyBranches` |
| `element` / `elementZh` | 地支五行:英文 key(`ZHI_ELEMENT`,`fire`)与 `terms.json fiveElements` 键(`火`);**`zodiac` 内容集 frontmatter 的 `element` 填 `elementZh`** |
| `polarity` | `yang` / `yin`(地支序号子 = 0 的奇偶) |
| `hideGan[]` | 藏干,主气在前(`["丁", "己"]`);译名走 `terms.json heavenlyStems` |
| `month` | 节气月序号:寅 = 1(正月,立春起)… 丑 = 12(`午` = 5) |
| `hour` | `{ "start": "11:00", "end": "13:00" }`,北京时间墙钟,end 不含;子时 `23:00`–`01:00` 跨午夜 |
| `friends[]` / `clash` | 好朋友(六合 1 + 三合 2)与需磨合(六冲 1),地支,**= `terms.json branchRelations` 原值**;内容集的 `friends` / `clash` 可整字段省略,手填须相同 |

**`years[]`**——120 行,1924–2043 按公历年升序;筛 `animal` 即得某生肖的 10 行。每行:`year`、`animal`(网址段)、`yearPillar`、`branch`、`nayin`(`terms.json nayin` 的键,如 `天河水`)、`lichun`(北京时间 `YYYY-MM-DDTHH:mm`)、`lichunUtc`(减 8 小时)、`springFestival`(该农历年正月初一的公历日期,只作对照)。该生肖年的止点 = 下一行的 `lichun`。

**`yearPages[]`**——2026、2027 两条:`year`、`slug`(`year-of-the-horse-2026` / `year-of-the-goat-2027`)、`animal` / `en` / `zh` / `zhHant`、`yearPillar`、`branch`、`nayin`、`startsAt` / `endsAt`(当年立春 → 次年立春,北京时间,与 `zodiac-year` 内容集 `isoMoment` 同格式——**`yearPillar` / `startsAt` / `endsAt` 照它填**,46.4 的守护栏对照这三个字段)、`startsAtUtc` / `endsAtUtc`、`springFestival`、`relations[]`(12 条,子→亥:`branch` / `animal` / `relations[]`,全部标签、固定序 本命 → 六合 → 三合 → 六冲 → 相害 → 相刑,可为空数组)。

样例(原样取自产物):

```json
{"slug": "horse", "en": "Horse", "zh": "马", "zhHant": "馬", "branch": "午", "element": "fire", "elementZh": "火", "polarity": "yang", "hideGan": ["丁", "己"], "month": 5, "hour": {"start": "11:00", "end": "13:00"}, "friends": ["未", "寅", "戌"], "clash": "子"}
{"year": 2026, "animal": "horse", "yearPillar": "丙午", "branch": "午", "nayin": "天河水", "lichun": "2026-02-04T04:02", "lichunUtc": "2026-02-03T20:02", "springFestival": "2026-02-17"}
```

年份页关系(照抄用):2026 丙午——rat 六冲 / ox 相害 / tiger、dog 三合 / horse 本命 / goat 六合,其余空;2027 丁未——rat 相害 / ox 六冲 + 相刑 / rabbit、pig 三合 / horse 六合 / goat 本命 / dog 相刑,其余空。起止:2026 `2026-02-04T04:02` → `2027-02-04T09:46`;2027 `2027-02-04T09:46` → `2028-02-04T15:31`。

#### 偏离任务书与自定项

1. **附带修正 `year_pillar_ganzhi`(任务书外,单独一个提交 `d9cba34`)**:导出时逐年对账发现它以「2 月 4 日正午」为锚点,立春落在 2 月 5 日的年份(1900–2100 内是 1902–1980 共 34 年,导出窗内 20 年)正午仍在立春之前,返回上一年干支(1924 返回 癸亥,实为 甲子)。锚点改成 6 月 1 日正午(立春恒在 2 月 3–5 日)。App 侧合盘流年同步只看当年与未来三年,不受影响;生肖屏节点句 `pick_past_node` 与 `bazi_engine.born_before_lichun`(T17「生于立春前」对照)落在这些年份的结果由错转对。不涉及 hash / `calc_rule_snapshot` / 规则版本 / 缓存键。回归:`test_past_nodes.py` 已知值表加 1902 / 1924 / 1948 / 1960 / 1976 / 1980,另加「1924–2043 每年 年柱 = 立春时刻干支、立春前一分钟仍是上一年」对账用例。**用户若不想在本任务里动引擎,回退 `d9cba34` 的同时须改 `ZODIAC_FACTS_CODE` 里对 `year_pillar_ganzhi` 的对账(否则导出在 1924 年报错)。**
2. **两支关系的判定放在 backend(`relations_between`),没写在导出脚本里**:「哪些关系适用于一对地支」是行为不是数据,照 `export_site_terms.py` 调 `compute_friends_and_clash` 的先例放后端,TASK-47 生肖配对页可直接复用(届时加三会)。
3. **年份页的「相刑」按成对口径**:两支同属 `SANXING` 某组即计(寅巳申 / 丑戌未 两两成刑,子卯);三合同理(与好朋友的三合同口径)。`analyze_natal_branch_relations` 的组层条目要三支齐全,是四柱分析口径,这里不混用。所以猴年的虎 = 六冲 + 相刑、蛇 = 六合 + 相刑,任务书「一个生肖可能同时有多种关系,全部列出」。
4. **立春时刻秒截断不舍入**(`04:02:08` → `04:02`),与任务书对照表一致;UTC = 减 8 小时(立春在 2 月,不在夏时制期间)。
5. **五行给了两个字段**(`element` 英文 key + `elementZh` 术语键):站点两种用法都有(`calendar.json` 用英文 key,内容集 frontmatter 与 `compat-pairs.json` 用中文键),省得页面再建一张对照表;导出时两者互验(`ZHI_ELEMENT` ↔ `EN2ZH` ↔ `terms.json fiveElements`)。
6. **`site-programmatic-data` 的触发另加 `branch_relations.py`**(任务书只说改名与覆盖 `zodiac.json`):年份页关系来自它。
7. **CLAUDE.md 那一条的标题**由「合盘配对页两条映射」改成「合盘配对页 / 生肖程序化数据的检查映射」(双 review 第 1 轮 Three Check:第一项已扩到 zodiac 类,原标题不准)。这是唯一超出「只改项名与最小说明」的地方,正文其余未动;要严格按原话可把标题改回。
8. **多锁了两张表**(任务书只要求 iOS 两张中文表):`ZodiacHelper.zhiToZodiac`(地支 → 英文)与 lunar_python `SHENGXIAO`(简体)。顺手,成本一行。
9. **自定项**:年份页年份是常量 `ZODIAC_YEAR_PAGES = (2026, 2027)`;`yearPages[].slug` 形如 `year-of-the-{slug}-{year}`(按 46.3 的网址);时辰用 `{start, end}` 对象、月份用序号;导出脚本里的 `RELATION_LABELS` 是 backend `PAIR_RELATION_ORDER` 的镜像,有测试比对两侧相等。**没有导出**:三会(TASK-47 再加)、生肖别名(Goat / Sheep / Ram 等写进页面正文)、地支 / 藏干 / 纳音译名(走 `terms.json`)。

#### 测试

- 后端全量 `cd backend && python3 ../tools/backend_python.py -- -m pytest -q`:**1992 passed**(基线 1974;`test_zodiac_names.py` +6,`test_branch_relations.py` +5,`test_past_nodes.py` +7)。
- `cd tools && python3 -m unittest discover -s tests`:**125**(+22:`tools/tests/test_export_site_programmatic.py` 15 → 37)。金标准 = 任务书顶部对照表:2026 立春 `2026-02-04T04:02` / 春节 `2026-02-17`;2027 `09:46` / `02-06`;2028 `15:31` / `01-26`;年份页 2026 `04:02` → `2027-02-04T09:46`。另有:两次构建字节相同且等于入库文件、`yearPillar` 与 backend `year_pillar_ganzhi` 逐年一致、年份页关系与 backend `relations_between` 逐对一致、`--check` 对手改 / 缺失的 `zodiac.json` 非零退出、未知地支 / 纳音不在术语表 / 标签不规范 / 条数与年份范围不符 / backend 非零退出或返回非 JSON 一律报错。
- `cd site && node --test tests/sections.test.mjs`:4 pass。
- `python3 tools/export_site_programmatic.py --check`:`compat-pairs.json` / `zodiac.json` 均一致(`compat-pairs.json` 字节未变)。
- `python3 tools/check.py`(基准 `0fb72ab`,命中 8 项):全 PASS——backend-tests / rule-version / site-build(156 个文件全过)/ site-programmatic-data / site-seo-tests(s06 51 passed)/ site-node-tests / commit-format / check-self。

#### 双 review(`dual-review-loop`,范围 `git diff 0fb72ab..HEAD`)

4 轮收敛,无互相矛盾的结论。Three Check 累计发现 10 / 修复 10,code-review-expert 发现 4 / 修复 4;修复在 `544c039`。

| 轮 | Three Check | code-review-expert |
|---|---|---|
| 1 | 9:`build_zodiac` 185 行三段职责 → 拆四个段函数 + `ZODIAC_META`;backend 路径由源码 `.replace()` 改走 argv;`SUMMARIES` 缺项检查提前到写文件之前;terms / relations 条目形状不对会抛裸栈 → 点名;`EightChar.MONTH_ZHI` 下标依赖库常量首位是空串 → 注释;空行;测试 `_build` 的 `or` 假值陷阱;`_swift_dict` 先截 `]` 再剥注释;CLAUDE.md 标题 | 3:`year_pillar_ganzhi` docstring 的受影响年份数写窄(实测 1902–1980 共 34 年)+ 加 1902 样例;时辰公式魔法数;`relations[]` 条目非对象的裸栈 |
| 2 | 0 | 1:`_venv_json` 自己拼子进程调用、没走生产路径 → 改调 `exp.run_backend` |
| 3 | 1:docstring 单一事实源清单漏 `EightChar.MONTH_ZHI` | 0 |
| 4 | 0 | 0(收敛) |

循环里的修复重新生成 `zodiac.json` 后与 `b654c54` 逐字节相同。

#### 注意事项(给 46.2–46.6 与 TASK-47)

1. **引擎的年柱按立春时刻切换,不按立春日**:`EightChar.getYear()` = `getYearInGanZhiExact()`,2026-02-04 00:00–04:02 出生的年柱仍是乙巳。任务书对照表「2-04 至 2-16 出生按立春属马」在立春当天只对 04:02 之后成立——页面写例子时带上 `lichun` 的时刻,不要只写日期。
2. **46.6 打开 `zodiac` 开关时 Library 描述句会多一个分区**:en 富版 187 字符 / 简版 228,都超出 140–160 分带,`site/src/lib/library-jsonld.mjs` 的 `pickDescription` 会在构建期抛错;届时改句子模板并同步 `site/tests/library-jsonld.test.mjs` 的锁定句(zh-hant 67,在带内)。
3. 46.4 守护栏:`zodiac-year` 的 `yearPillar` / `startsAt` / `endsAt` 对照 `yearPages[]`;`zodiac` 的 `friends` / `clash` 现有检查读 `terms.json branchRelations`,`animals[]` 的值与它相同,两者任选其一做事实源,别各写一份。
4. iOS `ZodiacHelper.swift` 第 22–23 行注释仍写「后端只出英文 asset name,简繁由展示层分表」,与本任务的单一来源相反。本次没动 iOS 文件(动 `.swift` 要顾及宋体子集扫描),建议 iOS 侧下次顺手改注释。`docs/生肖屏节点句设计决策.md` §2.5 仍记旧锚点 `Solar(year, 2, 4, 12, 0, 0)`,历史记录未改。
5. 存量影响(第 1 条附带修正的延伸):1902–1980 中立春落 2 月 5 日的年份,流年干支由错转对;只影响很老用户在过去年份上的节点句 / T17 对照,已落库的存档不因此触发重算。是否需要别的处理,请用户定。
6. lunar_python 节气表的「立春」键按公历年编表;取法 `Solar.fromYmdHms(Y, 2, 4, 12, 0, 0).getLunar().getJieQiTable()["立春"]`,并校验返回年份 == Y(导出与 `test_past_nodes.py` 都是这么取)。
7. `zodiac.json` 带进 龍馬雞豬 四个繁体字;页面建好后繁体字体链按产物扫字重建(TASK-48 的 600 KB 预算)。

### 46.2–46.4 生肖页草稿(2026-12-21)

实施方:Claude,工作树 `.worktrees/shengxiao`(分支 `task46`,基于 main `ceea5a5`)。本节只做 46.2 / 46.3 / 46.4 与分区登记、site-copy 模板;**46.5 生肖查询与 46.6 发布未动**,`launch.json` 一个字未改,全部新页 `published: false`、无 `reviewedBy`。文件不改名、README 状态表未动。

#### 提交

| 提交 | 内容 |
|---|---|
| `08454f6` feat(site) | 46.2 地支链接改生肖网址 + 守护栏「无 `/zodiac/{拼音}` 链接」 |
| `9c78eca` feat(site) | 46.3 页面与模板 + 30 个草稿 + 分区登记 / site-copy 第四分区 / Library 与页脚入口 / llms 排序 / 合盘总览导流 |
| `cf8c9b7` feat(site) | 46.4 守护栏:年份页事实对照 + 生肖页独有正文 + 负向夹具挂进统一入口 |
| `bbd3cc8` docs(tasks) | 本实施记录(初版) |
| `e500c08` fix(site) | 双 review 第 1 轮修复(年份页 `{CALC}` 占位漏出 / 繁中「化解」/ future 写法统一 / zodiac.json 数据形状守卫 / Library 描述死候选) |
| `50080cf` fix(site) | 双 review 第 2 轮修复(四个生肖页的年份表范围写错 / 规则 11 补扫 `.js` `.css` / 形状守卫补 null 与报错定位) |
| `6e4c6af` test(site) | 双 review 第 2 轮补 `content_route ↔ reachability.contentRoute` 逐文件 parity 用例 |
| `e0bcb90` docs(tasks) | 实施记录补双 review 一节 |
| `c7e8772` Merge main into task46 | 并入 main `47ffba86`(热修 inkIn / TASK-48 繁中字体拆片 / 46.1);无冲突(global.css 两处改动不同 hunk),并入后在新基线上重跑全部检查与双 review |
| (本条) docs(tasks) | 实施记录按新基线更新(字体按片实测 / 检查数字 / 并入后的 review 轮) |

#### 做了什么

1. **46.2 地支链接**:`tools/export_site_terms.py` 新增 `branch_animal_slugs()`(AST 静态解析 `pillars.py::ZODIAC_NAME`,英文名转小写;键集合须与地支表相等、网址段纯小写字母且互不重复,不符即抛错,不回落拼音),`earthlyBranches.path` 由 `/zodiac/{拼音}` 改为 `/zodiac/{animal}`,重跑导出。已发布 20 个日主页季节表等处 **256 条**链接用一次性脚本统一换掉(映射取自 git 里新旧 `terms.json`,不手写表;只改链接地址,可见文字与 `updated` / `reviewedBy` 不动;脚本在仓库外跑完即删)。守护栏:`check_site_content.py` 规则 11 扫 `site/src` 与 `site/dist` 的文本文件,出现 `/{lang}/zodiac/{拼音}` 即 FAIL 并报文件:行号(拼音表由 `terms.json` 的 en 译名推导,与导出脚本同一 slugify 规则);`tools/tests/test_export_site_terms.py`(新)锁 terms.json ↔ zodiac.json 的生肖网址段逐支相等。
2. **路由**:`pages/[lang]/zodiac.astro`(总览,`overview` 集合 `slug=zodiac`)+ `pages/[lang]/zodiac/[slug].astro`(生肖页与年份页**共用**:`zodiac` / `zodiac-year` 两集合合并出路径,按集合分发给 `ZodiacPage` / `ZodiacYearPage`;同语言撞 slug、或内容集合占用 TASK-47 的保留段 `compatibility` → 抛错)。不用 `[...slug]`,静态段优先,`/zodiac/compatibility/…` 留给 TASK-47 的静态目录。`reachability.mjs::contentRoute` 与 `check_site_content.py::content_route()` 对 `zodiac-year` 同步特例(`/{lang}/zodiac/{slug}`),两处不得分叉;`test_launch.py` 的翻转夹具改走新网址并临时打开 zodiac 区块(finally 还原)。
3. **页面层**(版式沿用 `ArticleLayout`,不另起视觉):`lib/zodiac.mjs`(`createZodiac`:zodiac.json ↔ terms.json 两份数据一致性校验 + 查表;年份表 / 关系表 / 三年对照表渲染成 HTML 字符串;`injectBlock` 要求占位恰好出现一次)、`lib/zodiac-data.mjs`(组件侧入口)、`ZodiacPage` / `ZodiacYearPage` / `ZodiacOverviewPage` / `ZodiacRail`。**事实全部取 zodiac.json 与 terms.json,md 只放叙述**:正文里留 `<!-- zodiac-years -->`(生肖页年份表)/ `<!-- zodiac-relations -->`(年份页 12 生肖关系表)/ `<!-- zodiac-animals -->`、`<!-- zodiac-lookup -->`、`<!-- zodiac-lichun -->`(总览三块),页面层替换;frontmatter 的 `friends` / `clash` 整字段省略。事实格 8 格(生肖页:地支 / 五行 / 阴阳 / 藏干 / 节气月 / 时辰 / 好朋友 / 需磨合;年份页:年柱 / 纳音 / 开始 / 结束(北京时间并注 UTC)/ 春节对照 / 生肖 / 五行 / 阴阳)。措辞:英文 Natural friends / Needs patience,繁中 好朋友 / 需磨合;年份页关系标签 `RELATION_LABELS`(本命 / 六合 / 三合 / 六冲 / 相害 / 相刑,相害 / 相刑写成 Needs more communication / Needs more patience、需要多溝通 / 需要多點耐性)。
4. **内容(30 个 md,全草稿)**:12 生肖页 × en / zh-hant(六节:地支与五行 / 性格倾向 / 好朋友与需磨合 / 年份表 / 生肖按立春换年不按春节 / 生肖只是八字的一个字 + 3 条 FAQ;立春例子每个生肖用自己年份表里的两年,带时刻;正文提到别名 Rat(Mouse)/ Ox(Cow, Buffalo, Bull)/ Goat(Sheep, Ram)/ Pig(Boar)/ Rooster(Chicken)与越南 Cat);总览 × 2(12 个真实 `<a>` 入口 / 怎么查 / 三年对照表 2026–2028 / 生肖查询工具位置——46.5 前是一句说明 + 排盘工具入口 / 链 TASK-47 配对总览 `title="future"`);年份页 `year-of-the-horse-2026` / `year-of-the-goat-2027` × 2(年柱与纳音 / 起止北京时间并注 UTC / 与春节算法的差别 / 12 生肖与该年的关系 / 本命年只作说明;不写犯太岁 / 化解,不写当年运势)。合盘总览「生肖与地支」段各加一句链到生肖总览(`title="future"`;`updated` 改 2026-12-21,`reviewedBy` 未动,等抽审)。faq id 由 `add_faq_ids.py` 生成。
5. **分区登记 + site-copy 第四分区**:`sections.mjs` 加 `zodiac`(en:Chinese Zodiac / the 12 Chinese zodiac animals / Zodiac;zh-hant:生肖 / 十二生肖 / 生肖);`section-order.mjs` 加生肖名次(子→亥经 `terms.json earthlyBranches` path 末段,年份页 `[1, 年份]` 排在 12 生肖之后;TASK-47 的配对页届时要在这里登记,否则 `gen-llms` 抛「认不出」);`site-copy.mjs` 首页描述候选扩成 [富 / 尾长] × [heading / 短名] 四个,Library 标题加裸标题退让(四个分区都上线时 en 连短名版 + 后缀 = 66 > 60,按规格 §6 超长去后缀,主词自身仍 ≤ 60;三个分区及以下的行为与 TASK-42.1 完全相同);`library-jsonld.mjs` Library 描述加「宽版(短名)」与「简版换短名」两个候选。四个分区的 **15 种组合**全部落带(只有十神一个分区上线的形态 Library 描述不落带,属 TASK-42.1 之前的既有边界,没有为它新写永远不显示的句子)。
6. **入口**:Library 两语言页加生肖 12 格(照日主行写法;**只在生肖分区已上线且总览页已发布时渲染**——分区关着时 12 格全灰没有信息量,且 en 页的生肖简体字不在当前 SC 子集里,现在渲染会让默认构建的缺字检查变红);页脚加「Chinese Zodiac / 生肖」列(`foot-grid` 5 → 6 列;总览行 + 12 生肖,分区未开按可达性灰显;en 腿只放英文名);`site.ts` 加 `colZodiac` / `colZodiacOverview` 词条。
7. **46.4 守护栏**:`check_site_content.py` 规则 4c(`zodiac-year` 的 `year / yearPillar / startsAt / endsAt / slug` 与 `zodiac.json yearPages[]` 一致,缺字段 / 年份不在 / 任一值不同 / slug 不同 → FAIL 点名);独有正文 `UNIQUE_BODY_COLLECTIONS` 加 `zodiac`,名字遮盖表多 `earthlyBranches` 组与生肖名(en / en 小写 / zh / zhHant)。`tools/check.py` 新增 `site-zodiac-pages`(= `site/tests/test_zodiac_pages.py`,12 用例:P1–P3 地支链接口径 + U-A–C 独有正文 + Y-A/B 年份页事实对照,全部带负向夹具);CLAUDE.md「官网内容守护栏」加一条。

#### 页面清单(全部 `published: false`)

| 内容文件 | 网址 | 篇数 |
|---|---|---|
| `site/src/content/zodiac/{en,zh-hant}/{rat,ox,tiger,rabbit,dragon,snake,horse,goat,monkey,rooster,dog,pig}.md` | `/{lang}/zodiac/{animal}` | 24 |
| `site/src/content/overview/{en,zh-hant}/zodiac.md` | `/{lang}/zodiac` | 2 |
| `site/src/content/zodiac-year/{en,zh-hant}/year-of-the-{horse-2026,goat-2027}.md` | `/{lang}/zodiac/year-of-the-{animal}-{year}` | 4 |

字数(正文 body,去链接语法;括号内为去掉模板句后的独有量,即 46.4 的计数口径):生肖页 en 826–957 词(718–920)、zh-hant 1007–1133 字(859–1051);年份页 en 632–697 词、zh-hant 721–768 字;总览 en 668 词、zh-hant 814 字。门槛 en 300 词 / zh-hant 500 字没有卡住任何一页。

#### 标题表(**待用户过目**;长度已核对,title ≤ 60,英文超过 55 的不加品牌后缀)

| 页面 | 英文(title 长度) | 繁中 | 竖排题签 en / 繁中 |
|---|---|---|---|
| 生肖页 | `Chinese Zodiac {Rat}: Personality, Years & Compatibility`(54–58) | `屬{鼠}:{子}水生肖的性格傾向、年份與配對`(18;五行字随生肖:子水 / 丑土 / 寅木 / 卯木 / 辰土 / 巳火 / 午火 / 未土 / 申金 / 酉金 / 戌土 / 亥水) | 鼠咬天开 / 鼠咬天開、丑牛耕春、寅虎生风 / 寅虎生風、玉兔东升 / 玉兔東升、辰龙行云 / 辰龍行雲、灵蛇含珠 / 靈蛇含珠、午马奔腾 / 午馬奔騰、未羊知恩、申猴摘月、酉鸡司晨 / 酉雞司晨、戌狗守夜、亥猪满圈 / 亥豬滿圈 |
| 总览 | `Chinese Zodiac: Find Your Animal by Birth Date (Lichun)`(55) | `十二生肖:按立春查你的生肖` | 十二生肖 / 十二生肖 |
| 年份页 | `Year of the Horse 2026: Dates, Element & Each Animal` / `Year of the Goat 2027: …`(52 / 51) | `2026 丙午馬年:起止時間、納音與各生肖` / `2027 丁未羊年:…` | 丙午天河水 / 丁未天河水 |

#### site-copy 第四分区新句子(**待用户过目**;四个分区都上线后自动生效,现在不显示)

| 位置 | 语言 | 句子 |
|---|---|---|
| 首页描述 | en | Deterministic BaZi charts with True Solar Time, plus a plain-English library of Day Masters, Ten Gods, Pairs and Zodiac. No predictions, no labels.(147;富版 169 / 尾长版 196 出带,所以换成短名) |
| 首页描述 | zh-hant | 確定性八字排盤(真太陽時修正、23:00 換日),附日主、十神、合盤配對與生肖的繁體中文知識庫;AI 只潤色不判斷,不作預測,不貼標籤。(68;同一模板多一个分区) |
| Library 标题 | en | The BaZi Library — Day Masters, Ten Gods, Pairs, Zodiac(55,**不带品牌后缀**——短名版 + `\| KnowFate` = 66 超 60;备选 `Library — Day Masters, Ten Gods, Pairs, Zodiac \| KnowFate`(57,保留后缀但丢掉 BaZi),要换请说) |
| Library 标题 | zh-hant | 八字知識庫——日主、十神、合盤配對、生肖 \| 觀命 KnowFate(34) |
| Library 描述 | en | Every term in a BaZi chart, explained plainly: Day Masters, Ten Gods, Pairs and Zodiac, each with a one-line definition and a note on its classical source.(155;富版 187 / 简版 228 出带) |
| Library 描述 | zh-hant | 命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神、55 組日主合盤配對,以及十二生肖——每頁開頭一句簡答,附出處,持續增補。(67;同一模板多一个分区) |
| 合盘总览新增句 | en | Each of the twelve animals has its own page — with the Lichun rule for where the zodiac year begins — in the [Chinese zodiac overview](future)。 |
| 合盘总览新增句 | zh-hant | 十二生肖各有專頁,也說明了生肖年從立春起算的規則,見[生肖總覽](future)。 |
| 页脚新列 | en / zh-hant | 列头 Chinese Zodiac / 生肖;首行 All 12 animals / 十二生肖總覽 |
| Library 新分区 | en / zh-hant | Chinese Zodiac 生肖 / 生肖 Chinese Zodiac(分区上线后才渲染) |
| 总览「生肖查询」说明 | en | A small birth-date zodiac lookup will appear here. Until then, use the Lichun rule below, or let the free BaZi calculator read your year branch from a birth date. |
| 总览「生肖查询」说明 | zh-hant | 輸入出生日期就能查出生肖的小工具將放在這裡。在那之前,按下面的立春規則自己對照,或用免費排盤工具從出生日期讀出年支。 |
| 页面模板文案 | — | 事实格标签(好朋友 / 需磨合、节气月、納音…)、年份页关系标签(本命年(同一生肖) / 好朋友(六合) / 需磨合(六沖) / 需要多溝通(相害) / 需要多點耐性(相刑))、CTA 问句(「你屬馬嗎?」)、来源句——与其他页同一套写法 |

#### 抽样与截图

- 抽样脚本固定种子 **20261221**(照 TASK-37 `sample_pairs.py` 的做法,脚本在仓库外):从 12 生肖抽 **dog / ox / rat**,每页 en + zh-hant,加生肖总览两语言、两个年份页两语言,共 12 页:

  | 页 | 英文 | 繁中 |
  |---|---|---|
  | 属狗 / 属牛 / 属鼠 | `site/src/content/zodiac/en/{dog,ox,rat}.md` | `site/src/content/zodiac/zh-hant/{dog,ox,rat}.md` |
  | 生肖总览 | `site/src/content/overview/en/zodiac.md` | `site/src/content/overview/zh-hant/zodiac.md` |
  | 2026 马年 / 2027 羊年 | `site/src/content/zodiac-year/en/year-of-{horse-2026,goat-2027}.md` | `site/src/content/zodiac-year/zh-hant/year-of-{horse-2026,goat-2027}.md` |

- 截图(无头 Chrome,深色,桌面 1280 + 手机 390 两版,另加一张 en Library 页脚新列):`/Users/TWJ/.claude/jobs/seo-batch-2026-12-21/task46-screens/`,文件名 `{lang}_zodiac_{animal}-desktop.png` / `-mobile.png`、`{lang}_zodiac-desktop.png`(总览)、`{lang}_zodiac_year-of-the-horse-2026-…`。
- **本地预览命令**(仓库根):`cd site && SITE_PREVIEW_DRAFTS=1 npm run build`。提交的字体产物不含草稿页的新字,这一步会在链尾的缺字检查变红(dist 已生成);要看页面接着跑 `python3 tools/build_site_fonts.py && python3 tools/build_site_og.py` 再跑一次预览构建即全绿(字体必须对着**含草稿的 dist** 重建,对着默认 dist 重建会漏掉草稿页用字——TASK-37 记过的同一个坑);看完 **`git checkout -- site/public/fonts site/public/og site/src/styles/tc-font-faces.generated.css` 还原后重跑默认 `npm run build`**(字体 / OG 产物不提交,发布时由主 agent 按 TASK-48 的新链统一重建;并入 main 之后预览构建的字体重建就是新链:`build_site_fonts.py` 产 18 片 + `tc-font-faces.generated.css`)。起静态服务 `cd site/dist && python3 -m http.server 4399 --bind 127.0.0.1`,开 `http://127.0.0.1:4399/en/zodiac.html`(静态服务不认 `/en/zodiac` 这种无 `.html` 的站内链接,地址栏要带 `.html`)。预览里指向生肖页 / 年份页 / 总览的链接全是灰的——`launch.json` 的 zodiac 分区还关着,可达性按「分区已上线 ∧ 页面存在」判;页面本身都在。
- 验收核对(`factcheck_zodiac.py`,仓库外):① 好朋友 / 需磨合 `zodiac.json` ↔ iOS `ZodiacHelper.swift` 的 liuhe / liuchong / sanheGroups 表 **12 支全比一致**;抽查 3 页产物事实格——属狗 Natural friends = Rabbit, Tiger, Horse / Needs patience = Dragon;属牛 好朋友 = 鼠、蛇、雞 / 需磨合 = 羊;属鼠 Natural friends = Ox, Dragon, Monkey / Needs patience = Horse;② 2026 马年页 Starts = 2026-02-04 04:02 (Beijing time) · 2026-02-03 20:02 UTC,Ends = 2027-02-04 09:46 · 01:46 UTC。

#### 检查与构建

- 预览构建(`SITE_PREVIEW_DRAFTS=1`,本地重建字体后):**200 页**,`gen-sitemap: 168 页 / 5 shard`(草稿 noindex,不进 sitemap / llms),`check_site_seo` PASS,`check_site_glyphs` PASS。
- 默认构建(并入 main `47ffba86` 之后):**170 页 / 226 个产物文件**(209 + TASK-48 的 17 个繁体尾片);`check_site_seo` / `check_site_glyphs`(22 字体清单、繁体 18 片三方一致)/ `check_site_content`(186 个文件)/ `check_term_sync` PASS。并入前在同一基线上量过:170 页 / 209 个文件,与改前一致(只有 `_astro/compatibility.*.css` 因页脚样式改了换了哈希名)。
- 测试(双 review 收敛后,新基线):node 114 过(+6 `zodiac.test.mjs`,开发中抓到年份表年份链少写了 `the-` 的 bug);`test_s06` 71 过(+2 生肖 llms 顺序,有可收录页时才比);`test_launch` 7 过;`test_zodiac_pages` 13 过(12 + 路由口径 parity);`test_compat_unique` 10 过;`test_content_future` 12 过;`test_faq_ids` / `test_s02` / `test_tc_font_slices` 全过;tools/tests 133 过。`python3 tools/check.py`(并入后基准 `02e9258e`,125 个改动文件,命中 15 项)全部 PASS:term-sync / rule-version / site-build / site-launch / site-future / site-faq-ids / site-compat-unique / site-zodiac-pages / site-programmatic-data / site-seo-tests / site-glyph-tests / site-og-fonts / site-node-tests / commit-format / check-self。
- **含草稿页的繁体字体(并入 TASK-48 的拆片链之后按新链实测;整包已不存在)**:`knowfate-tc-*` 仍是 **18 片**——第 0 片(实际渲染面 ∪ 保险集,唯一预载)**97,860 字节 = 95.6 KiB**(入库版 90,988 字节 = 88.9 KiB;生肖页的竖排题签 / 印章 / 大写数字带进 22 个渲染面字符),17 个尾片合计 621,424 字节、**最大尾片 46,656 字节 = 45.6 KiB**(预算第 0 片 ≤ 120 KB、尾片 ≤ 100 KB,都在内),18 片合计 719,284 字节 = 702.4 KiB;2003 字形(入库 1990 → 草稿页新字进尾片,访客不下载)。`knowfate-sc.woff2` 95,704 字节 = 93.5 KB(入库版 88,308 字节;en 页生肖简体字 鼠牛虎兔龙蛇猴鸡猪、肖 与竖排题签)。并入前按旧的整包链量过:TC 603,764 字节 = 589.6 KB(入库 571.6 KB),也在 600 KB 预算内。

#### 偏离任务书与自定项

1. **Library 12 格「分区关着时不显示」按字面做**:整段只在分区已上线且总览页已发布时渲染,而不是照五行 / 神煞那样灰着渲染。理由见上(SC 子集缺生肖简体字)。副作用:默认构建的 Library 页与改前逐字节相同。
2. **en Library 标题四个分区时去掉品牌后缀**(裸标题退让),与 TASK-42.1「保证后缀不被剥」的口径不同;备选句见待过目表。`pickLibraryTitle` 新增 `libraryTitleHasSuffix()` 供测试区分。
3. **Library 描述也加了候选**(任务书只点名首页描述与 Library 标题):四个分区都上线时 `pickDescription` 同样出带(46.1 记录里的注意事项 2),不加就开不了分区。
4. **规则 4c 多锁了 slug**(`year-of-the-{animal}-{year}` 由导出决定),任务书只说三个字段。
5. **年份页与生肖页共用一个动态路由文件**(任务书允许二选一),保留段 `compatibility` 在路由层显式拒绝。
6. **en 页 inShort 去掉汉字**:checker 与 `content.config.ts` 见到 CJK 就按中文 ≤120 字符量,英文定义句带「(午)」「(丙午)」必超;日主页的 inShort 短所以没撞上。
7. 总览三年对照表的年份是常量 `[2026, 2027, 2028]`(`LICHUN_EXAMPLE_YEARS`),对应任务书顶部对照表;46.6 之后逐年滚动时改这一处。
8. 事实格用 8 格(日主页 4 格),生肖页多出节气月 / 时辰 / 藏干 / 好朋友 / 需磨合。
9. 关系标签英文名沿用 backend `COMPAT_TERMS_EN` 的 Six Harmony / Three Harmony / Six Clash / Harm / Punishment 放在括号里;这些标签不在 terms.json 七组里,登记在 `lib/zodiac.mjs::RELATION_LABELS`(TASK-47 共用)。
10. `test_launch.py` 的翻转夹具改到 `/en/zodiac/year-of-the-horse-2026` 并临时开 zodiac 区块(年份页网址归 zodiac 分区管后,原夹具的「无区块恒上线」前提不成立)。
11. 生肖名遮盖连 en 小写一起遮(`horse` 与 `Horse`):英文正文两种写法都常见,不遮小写会让「The horse year begins …」换个动物每页都算独有。
12. 写作上的自定:英文正文用英制拼法(colouring / centre / favour);H2 英文标题每个生肖前缀地支拼音(如「Wu, the Horse's branch and element」);别名 Cat(越南)写在属兔 FAQ。

#### 双 review(`three-check` + `code-review-expert` 交替,范围 `git diff ceea5a5..HEAD`)

3 轮收敛 + 并入 main 后复核 1 轮,无互相矛盾的结论。第 1 轮的 Three Check 由子 agent 执行到一半时被推理网关熔断打断(网关当天两次熔断;之后按主 agent 的约束改成在本 agent 内串行调用两个 skill,一轮一个,每轮修复落盘),Three Check 累计发现 13 / 修复 13,code-review-expert 发现 1 / 修复 1;修复在 `e500c08` `50080cf` `6e4c6af`。

| 轮 | Three Check | code-review-expert |
|---|---|---|
| 1 | 10:两个年份页「本命年」一节把链接写成字面 `{CALC}`(生成脚本那一行不是 f-string,占位原样进 md;**页面会显示 `{CALC}` 四个字符**);繁中同段带 CONTENT_GUIDE 禁词「化解」×2;指向年份页的链接一半 `future` 一半当已发布写(总览 / 生肖页 / 年份页互链);繁中 12 页 frontmatter 注释夹简体「由页面层替换」;`lib/zodiac.mjs` 对 zodiac.json 只校验骨架——字段坏了会渲染成 undefined、polarity 坏值会被三元式静默落到「陰」(补 animals / years / yearPages 逐字段形状守卫,含与 years[] 的互验:起点 = 当年立春、止点 = 次年立春、年柱同);`library-jsonld.mjs` 的 zh-hant 宽版与简版逐字相同(死候选,删);`GANZHI_RE` 字面 CJK 区间端点(改 `\u` 转义,否则 build_site_fonts 会把端点当正文用字);子 agent 中断前未跑测试,续做时发现它新加的年份页网址段校验把 `year-of-the-horse-2026` 写成 `year-of-horse-2026`(与 46.3 开发中同一个坑),按 `YEAR_SLUG_RE` 捕获组比对修正 | 未跑(网关熔断) |
| 2 | 3:猴 / 鸡 / 狗 / 猪四页(两语言 8 处)年份表引言的年份范围写成「首年 + 108」(1932–2044 等),导出窗口 1924–2043 内这四个生肖只到 2040 / 2041 / 2042 / 2043——逐句核对正文里全部立春 / 春节日期与时刻(en 87 处 + 繁中 49 处)只有这一类错;规则 11 的扫描后缀漏 `.js` `.css`(组件链接编进 `dist/_astro/*.js`,只扫 .html 看不见;补上并给 P2 夹具加两条);形状守卫 `checkAnimal` 遇 null 条目抛裸 TypeError、years 报错定位在校验 year 之前取值 | 1:「`content_route()` 与 `contentRoute()` 两处不得分叉」只有注释没有锁(overview 特例 S07 批次五靠人眼发现漏过,这次又加 zodiac-year 特例)→ `test_zodiac_pages.py` 加 case R:临时全开分区、预览模式下 node 跑 `knownReachableRoutes()`,186 个内容文件逐个比对 + 点名四条特例路由在集合里(首跑实测 guides 被开关过滤造成假分叉,所以分区必须全开) |
| 3 | 0 | 0(收敛) |
| 4(并入 main `47ffba86` 之后,范围 `git diff 47ffba86..HEAD`) | 0:核对合并面——main 在 `global.css` 只改了 inkIn 热修(与页脚六列不同 hunk),`sections.mjs` / `site-copy.mjs` 自 `ceea5a5` 起 main 无改动,合并后 zodiac 登记、四个候选、`foot-grid` 六列都在;新基线上全部套件与 `check.py` 15 项重跑全绿 | 0 |

核对过、没改的:名字遮盖表把 `earthlyBranches` 的 en 译名(含 `You`)按整词遮盖——英文句首的代词 You 也会被遮成占位符,只会让比对更保守(多剔不会少剔),与 TASK-38.7 天干遮盖同一取舍;`ZodiacPage` 事实格的链接 HTML 由 zodiac.json / terms.json(导生产物)拼出、不经 `esc()`,与日主页 / 配对页同一写法;`LICHUN_EXAMPLE_YEARS = [2026, 2027, 2028]` 是常量(46.6 之后逐年滚动时改这一处)。

#### 46.6 发布清单(本次未做)

1. 用户抽审上面 12 页 + 标题表 + site-copy 新句子;通过后 **同一次改动**里:30 个 md 改 `published: true` + `reviewedBy`(日期填抽审通过日,reviewer 沿用 `qingqingyu`)+ 合盘总览两页的 `reviewedBy` 改当天 + **`launch.json` 的 `zodiac` 改 `enabled: true`**(TASK-38.1 规则:只发页不开分区 = 30 个孤页,构建失败)。
2. **TASK-47 的配对总览链接**:总览页里 `/zodiac/compatibility "future"` 在总览页发布后要过 checker 的 future 合理性校验——该路由目前不在规划路由全集(没有内容文件,也不是固定路由),**46.6 构建前要么 TASK-47 的配对页草稿已进 content(规划全集自动收录),要么先把这一句删掉 / 改成 46.5 的查询工具说明**。同理 TASK-47 发布前要在 `section-order.mjs` 登记配对页名次(`gen-llms` 遇到认不出的 slug 直接抛错),并在 `test_s06.py` 的 8l' 生肖顺序断言里补期望顺序。
3. 字体:合入 TASK-48 的繁体字体拆片后按新链重建(`build_site_fonts.py` → `build_site_og.py` → `--check`),对着**含已发布页的 dist**;TC 子集预计 ≈ 590 KB。
4. `cd site && npm run build` PASS → `python3 tools/check_site_content.py` → `python3 tools/check.py` → 合入 main → 按 `docs/官网-上线操作手册.md` 部署;核对:首页描述 / Library 标题与描述换成第四分区句子(`site-copy.test.mjs` / `library-jsonld.test.mjs` 的锁定句要同步改成四个分区的句子)、Library 生肖 12 格点亮、页脚生肖列点亮、日主页季节表的地支链接点亮、sitemap 新增 `zodiac` shard 30 个网址、`llms.txt` 多出 `## Chinese Zodiac` / `### 生肖` 小节且顺序为子→亥 → 年份页。
5. 46.5 生肖查询工具(总览 + 每个生肖页右栏,调 TASK-45.1 的 `POST /api/public/chart`):总览的 `<!-- zodiac-lookup -->` 占位与 `ZodiacOverviewPage` 里的 `lookupHtml` 是它的落点。

### 46.6 发布(2026-12-22,第 1–3 步;46.5 查询工具未做)

- **抽审**:固定种子 20261221 抽 属狗 / 属牛 / 属鼠 × en + zh-hant、生肖总览 × 2、2026 马年 / 2027 羊年 × 2 共 12 页;用户 2026-12-22 在本地预览过目,**内容与三类标题按现状通过**。第四分区上线后生成的句子里,Library 英文标题拍板用「保 BaZi 去后缀」版 `The BaZi Library — Day Masters, Ten Gods, Pairs, Zodiac`(备选「Library — … | KnowFate」不采用),首页描述 / Library 描述 / 合盘总览新增句 / 页脚列 / 总览占位句按现状。
- **发布提交 `47458181`**(与 TASK-47 的 158 页、`launch.json` 的 `zodiac: enabled: true` 同一次改动,在集成分支 `zodiac-publish` 上):30 页(12 生肖 × 2 + 总览 × 2 + 年份页 × 4)`published: true` + `reviewedBy: { date: "2026-12-22", reviewer: "qingqingyu" }`、`updated` 2026-12-22;头注释改成发布事实。构建 358 页、sitemap `zodiac=188`、孤页检查 PASS、字体重建后缺字检查 PASS(字体 / OG 生成物 `e6b39647`,繁体 19 片)。
- **分区登记与 site-copy 第四分区模板**随 46.3 落地(`9c78eca2`),发布态下首页描述 / Library 标题 / 描述自动换成四分区版;两处产物锁定句测试改成按站点状态选。
- **46.5 生肖查询工具**:等 TASK-45 官网部分合入后,复用其公开端点请求代码在集成分支上补做(总览 `<!-- zodiac-lookup -->` 与 `ZodiacOverviewPage` 的 `lookupHtml` 是落点);不卡 2027-01-10 上线。
- **用户步骤**:合入 main 后按 `docs/官网-上线操作手册.md` 部署官网;Search Console 重新提交 sitemap。
