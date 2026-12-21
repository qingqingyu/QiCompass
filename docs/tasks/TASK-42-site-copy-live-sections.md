# TASK-42 官网标题 / 描述只写已上线的内容 + `llms.txt` 排序与措辞小修

> 2026-12-21 复核 TASK-39(对象:`main` `3b9a5ecb`)。TASK-39 复核通过,本任务处理复核时发现的几处遗留。
> 只动官网,Linux 即可。优先级 P2。含一步真人过目(42.1、42.3 的新文案)。
> 官网 2026-12-18 已上线:改完要按 `docs/官网-上线操作手册.md` 的发版流程重新部署,才会在线上生效。

## 背景

### 1. 四处标题 / 描述还写着没上线的内容

| 位置 | 现在的文字 | 问题 |
|---|---|---|
| `site/src/pages/en/library.astro` 第 167 行 `title` | The BaZi Library — Day Masters, Ten Gods, Five Elements | 五行还没发布;已上线的合盘配对没提 |
| `site/src/pages/zh-hant/library.astro` 第 172 行 `title` | 八字知識庫——日主、十神、五行、神煞 | 五行、神煞都还没发布;合盘配对没提 |
| `site/src/pages/en/index.astro` 第 105 行 `description` | …plus a plain-English library of Day Masters, Ten Gods and the Five Elements… | 同上 |
| `site/src/pages/zh-hant/index.astro` 第 102 行 `description` | …附日主、十神、五行、神煞的繁體中文知識庫… | 同上 |

这几句会出现在:
- 浏览器标签和搜索结果
- 分享卡片:`BaseHead.astro` 用同一个 title / description 输出 `og:title` / `og:description`
- `llms.txt`:Library 那一行的链接标题,首页那一行的摘要

TASK-39.5 已经把 Library 页的描述改成按已上线分区生成(`site/src/lib/library-jsonld.mjs`),这四处还是手写死的。

### 2. `llms.txt` 里的条目按网址字母排

日主按拼音字母排成 Bing、Ding、Geng、Gui、Ji、Jia……,不是甲→癸;合盘配对、十神同理。读者(包括 AI)看到的顺序没有意义。`llms-full.txt` 同样如此。

### 3. `llms.txt` 的 Method 一节提到没上线的术语表

`site/scripts/gen-llms.mjs` 沿用了旧手写文件的一句:「English-Chinese terminology is anchored to one translation table shared with the app and this site's glossary.」。站上还没有 glossary 分区。

### 4. 拼接列表的函数有两份

`joinEn` 在 `gen-llms.mjs` 与 `library-jsonld.mjs` 各写了一份(TASK-39 实施记录「已知未修」)。42.1 还要再用它,先收成一份。

---

## 42.1 四处标题 / 描述改为按已上线分区生成

1. **列表拼接收成一份**:把 `joinEn` / `joinZh` 移到 `site/src/lib/sections.mjs`(分区名表已经在那里),`gen-llms.mjs` 与 `library-jsonld.mjs` 改为从它导入,删掉各自的副本。
2. **新增两个生成函数**(放在 `library-jsonld.mjs` 旁边或新建 `site/src/lib/site-copy.mjs`,二选一),判定「分区已上线」与 `libraryDescription` 用**同一份输入、同一条规则**(`sectionIsLive` + 可达路由):
   - `libraryTitle(lang)`:Library 页标题,列出已上线分区的短名(`sections.mjs` 的 `heading`)
   - `homeDescription(lang)`:首页描述,保留现在句子的其余部分不变,只把「library of …」那段换成已上线分区
3. **模板与长度**:
   - 沿用 39.5 的做法:每处准备两个模板(较完整的和较短的),生成结果超出长度规则就退到短的,两个都超就构建失败并点名
   - 长度规则用站上现有的:`tools/check_site_seo.py` 的 `TITLE_MAX = 60`(整体,含 `BaseHead` 按需加的品牌后缀)与 `DESC_BAND`(en 140–160 字符、zh-hant 60–90 字)
   - 零个分区上线时:Library 标题与 39.5 的描述一样构建失败;首页描述去掉「library of …」那一段,不报错(首页本身照常有内容)
4. 四个页面改为调用生成函数,不再手写这四句。`og:title` / `og:description` 由 `BaseHead` 跟随,不用另改。
5. **用户过目(HITL)**:把每处的两个模板和当前生成结果(en / zh-hant)交给用户,**通过后再合入**,过目记录写进实施记录。参考写法(实现方可以调整):
   - en Library 标题:`The BaZi Library — Day Masters, Ten Gods, Pairs`(47 字符,加品牌后缀 58,在 60 以内)
   - zh-hant Library 标题:`八字知識庫——日主、十神、合盤配對`
   - en 首页描述:`Deterministic BaZi charts with True Solar Time, plus a plain-English library of Day Masters, Ten Gods and compatibility pairs. No predictions, no labels.`(153 字符,在 140–160 内;若用 `sections.mjs` 里带数量的 `mention` 会超 160,首页这句应取短名)
   - zh-hant 首页描述:`確定性八字排盤(真太陽時修正、23:00 換日),附日主、十神與合盤配對的繁體中文知識庫;AI 只潤色不判斷,不作預測,不貼標籤。`(65 字,在 60–90 内)
6. 锁定句写进测试(同 `site/tests/library-jsonld.test.mjs` 的做法),改句须同步改测试。

## 42.2 `llms.txt` / `llms-full.txt` 按领域顺序排列

- **日主**:按 `site/src/lib/daymaster.mjs` 的 `STEM_ORDER`(甲→癸)。slug 与天干的对应取 terms.json `heavenlyStems` 的 `path`,与 `gen-pair-redirects.mjs` 同法,不另写一份天干表。
- **十神**:按 terms.json `tenGods` 组的条目顺序(比肩、劫财、食神、伤官、偏财、正财、正官、七杀、正印、偏印)。别名 `偏官` 与七杀同一路径,只列一次。
- **合盘配对**:按正序配对的天干顺序排,先比第一个天干,再比第二个。
- **总览页、站务页**:保持现在的网址顺序。
- 上述三个分区里出现认不出的 slug → 抛错终止构建,不静默放到末尾。
- 两个文件同一套顺序;输出仍须确定(重跑逐字节相同);同步更新 `site/tests/test_s06.py` 里与顺序相关的期望。

## 42.3 Method 一节不提未上线的术语表

把那一句改成不依赖未上线页面的说法,例如「…anchored to one translation table shared with the app and every page on this site.」。这是给 AI 看的站点说明,也属于文案,与 42.1 的新文案一起交用户过目。

## 不做

- **不改任何问答锚点 id**:官网 12-18 已上线,按「已发布问答的 id 永不改」规则,复核时提到的几个读起来别扭的 id(如 `seven-killings-bad-thing-have`)维持原样
- 不改可见正文;Library 页里五行 / 神煞等灰显词条保持(灰显 = 即将上线,是设计)
- TASK-39 实施记录里另外两个已知小项(`check_site_seo.py` 对「可收录但无 canonical」的页会崩、`enhance.ts` 的 `instantScroll` 只在载入时取一次)本任务不处理

## 测试

- 生成函数:
  - 用分区夹具分别模拟「只有日主上线」「三个分区都上线」「零个分区」,断言四句的内容与长度规则,以及零分区时的处理(Library 标题报错、首页描述去掉那一段)
  - 「只有日主上线」时,四句里不得出现十神、合盘、五行、神煞的字样
- 默认构建的产物:四处 `<title>` / `<meta name="description">` / `og:*` 与锁定句一致
- `llms.txt`:日主一节的顺序是甲→癸;十神一节与 terms.json 顺序一致;合盘配对一节的前几条是 `jia-wood-and-jia-wood`、`jia-wood-and-yi-wood`……
- 认不出的 slug → `gen-llms.mjs` 报错退出(`test_s06.py` 负向夹具)
- `joinEn` / `joinZh` 只剩一份:`grep -rn "function joinEn\|function joinZh" site/` 只命中 `sections.mjs`

## 验收

- `cd site && npm run build` 通过(含 SEO 检查的标题 / 描述长度规则)
- `python3 tools/check.py` 的 site-* 项全部 PASS;`node --test site/tests/*.test.mjs` 与各 `python3 -I site/tests/test_*.py` 全绿,测试数只增不减
- 新文案有用户过目记录
- 合入后按上线手册重新部署,线上抽查:Library 页标题、首页描述、`https://knowfate.app/llms.txt` 的顺序与 Method 一句

## 用户动作

- **U1**:过目 42.1 的四处新文案与 42.3 的一句。
- **U2**:合入后重新部署官网(`docs/官网-上线操作手册.md` 的发版流程:`cd site && npm run build`,再 `npx -y wrangler@3 pages deploy dist …`)。

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。「官网 SEO 守护栏」是强制项:动 `site/scripts/gen-llms.mjs`、`tools/check_site_seo.py`,须过 `npm run build` + `python3 -I site/tests/test_s06.py`
- 构建只用 `cd site && npm run build`(`src/lib/` 顶层 `.mjs` 在渲染缓存指纹清单内)
- 不新增任何依赖
- 在独立分支开发(没有要求就用 `task-42-site-copy-live-sections`);commit 标题 `<type>(<scope>): TASK-42.N <标题>`,body 必须三段式 Why / What / Impact
- 错误显式传播:生成结果超长、零分区(Library 标题)、认不出的 slug,一律报错,不静默截断或跳过
- 完成后文末追加「# 实施记录」,文件改名为 `TASK-42-site-copy-live-sections.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态
