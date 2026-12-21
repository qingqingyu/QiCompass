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
