# TASK-39 官网问答逐条锚点 + `llms.txt` 构建时生成 + Library 术语集合结构化数据

> 来源:2026-12-15 ~ 12-17 与用户讨论「让搜索引擎和 AI 能单独引用每个问答」。用户提出用页内锚点代替「把问答拆成单问页」,同意写成本任务书。
> 只动官网,Linux 即可。优先级 P2,建议在官网部署(S08)前完成:搜索引擎和 AI 第一次抓到的就是带锚点的版本。
> 含一步真人过目(39.5 的 Library 描述文案)。

## 背景

### 1. 每组问答没有自己的地址

现在官网的问答(按 `main` `dcdb3b66` 统计):

| 位置 | 问答数 |
|---|---|
| 154 篇已发布内容页(日主 20、十神 20、合盘配对 110、总览 4),来自 frontmatter `faq` | 462 |
| 首页(en / zh-hant 各 5)、排盘器页(各 3)、支持页(各 5),写在页面代码里 | 26 |

- 正文每一节已经有锚点(如 `#what-seven-killings-is`),整个问答区有 `#faq`;但**单条问答没有锚点**,只能链到整个问答区
- 「In short」答案框(`AnswerBox`)没有锚点,最适合被引用的那句定义没法单独链接
- 问答用 `<details>` 默认折叠;即使有锚点,打开链接时答案也不会自动展开
- 问答的结构化数据(FAQPage)里,每个问题没有自己的地址

做法是**给每组问答一个页内锚点**(`页面网址#faq-xxx`):每个答案有了独立、可分享、可引用的地址,页面本身不拆分,不会产生只有两三句的薄内容页。注意:锚点不会让搜索引擎多收录一页,收录和排名仍按整页算。

### 2. `llms.txt` 过期

`site/public/llms.txt` 是内容上线前手写的静态文件:

- 三个「总览」链接都指向 `/en/library`,其中十神总览其实已有独立页 `/en/ten-gods`
- 已发布的 154 篇内容页一篇都没列
- 开头写着站上有神煞和 60 日柱,这两类还没发布

AI 读到的是一份不准的目录。手写文件以后还会继续过期,应改为构建时按已发布页面生成。

### 3. Library 页结构化数据缺一块、描述不准

- 规格(`docs/design-ref/website/README.md` 第 142 行)写的是 `CollectionPage` + `DefinedTermSet`,实现只有 `CollectionPage`
- `site/src/pages/en/library.astro` 第 128 行(JSON-LD)和第 145 行(meta description)都写着「20 symbolic stars and all 60 day pillars」;繁中页 `zh-hant/library.astro` 第 125、142 行写着「20 顆神煞與六十甲子」。这些内容都还没发布,反倒是已经上线的合盘配对没提

## 用户决策(2026-12-17)

问答不拆成单问页,改为**每组问答一个页内锚点**。以后若做问答汇总页,直接链到这些锚点。

---

## 39.1 每组问答一个固定 id(数据)

1. **内容页**:`site/src/content.config.ts` 的 faq 条目加必填字段 `id`。
   - 格式:小写 ASCII 词用连字符连接(`^[a-z0-9]+(?:-[a-z0-9]+)*$`),不超过 48 个字符
   - 渲染出的锚点是 `faq-{id}`(39.2),所以 `id` 本身不带前缀。有了这个前缀,再加上 39.2 第 3 条(章节锚点不得以 `faq-` 开头),问答锚点不会与章节锚点或 `in-short` 冲突,生成时不必另外避让
   - 写法:放在该条 `a:` 之后,新起一行,缩进与 `a:` 相同:
     ```yaml
     faq:
       - q: "Is Geng Metal a good Day Master?"
         a: "No Day Master is better or worse. …"
         id: is-geng-metal-a-good-day-master
     ```
     这样既有的行一个字节都不动,diff 里只有新增行
2. **一次性生成**:新增 `tools/add_faq_ids.py`(入库,以后写新页也能用),覆盖全部内容文件(含草稿;复核时 `a:` 全是单行带引号的值,共 466 行):
   - 按 en 页的问题文本生成 id:取英文词、去标点、转小写,保留前 6 个左右实词,按**整词**截到 48 字符以内(不截半个词)
   - 同一页重复时加 `-2`、`-3`
   - 繁中页按**位置**沿用英文双胞胎页的 id(复核时实测 78 对双语页的问答条数全部一致),两种语言同一个锚点
   - 已有 id 的条目不动(幂等);只插入 `id:` 行,不改其他任何字节
3. **页面代码里的问答**(首页、排盘器页、支持页,各两种语言):在 `faq` 数组里手写 `id`,en 与 zh-hant 同一个 id。
4. **检查**(`tools/check_site_content.py`,内容页):每条都有 `id`、格式合法、同页不重复、en / zh-hant 双胞胎页按位置一一相等。违反 → FAIL 并报文件与行号。迷你 YAML 解析器同步支持 faq 条目里的 `id` 键。
5. **规则**(写进 `site/CONTENT_GUIDE.md`):已发布问答的 id **永不改**——改写问题措辞时保留原 id;删掉的问题,它的 id 不再在该页复用。外部链接和 AI 引用都靠它。
6. 只加 `id:` 行,可见文案一字不改,`updated` 与 `reviewedBy` 不动,**不需要用户重新过目**。

## 39.2 渲染锚点与结构化数据

1. `FaqList.astro`、`FaqBlock.astro`、首页两种语言的问答:`<details id="faq-{id}">`。
2. `AnswerBox.astro`:答案框加 `id="in-short"`。
3. `ArticleLayout.astro` 现有的「章节锚点不得为 `faq`」检查扩展为:章节锚点也不得为 `in-short`、不得以 `faq-` 开头。
4. FAQPage 结构化数据里每个 `Question` 加 `url`:页面规范网址(canonical)+ `#faq-{id}`。涉及 `ArticleLayout.astro`、首页、排盘器页。支持页目前没有 FAQPage 结构化数据,本任务不新增。
5. 不加任何新的可见元素(不加链接图标等),不涉及 `DESIGN.md`。

## 39.3 打开锚点即展开

在 `site/src/scripts/enhance.ts` 中:

- 页面加载时和 `hashchange` 时,如果地址里的锚点指向一个 `<details>`(或其内部元素),把它设为展开,并滚动到可见位置。系统开启「减少动态效果」时用瞬时滚动。
- 用户点开某条问答时,用 `history.replaceState` 把地址栏的锚点改成 `#faq-{id}`:页面不跳动,不新增历史记录,复制地址栏就能分享这条问答。收起时不改地址。
- 没有 JS 时,浏览器照常滚到该问答(保持折叠),可以接受。

## 39.4 `llms.txt` / `llms-full.txt` 构建时生成

1. **新增 `site/scripts/gen-llms.mjs`**,挂进 `site/package.json` 的 build 链:放在 `gen-pair-redirects` 之后、`check_site_seo` 之前。
   - 数据源是 dist 产物(与 sitemap 同一事实源),只取可收录页:不含 noindex 页、404、组件演示页
   - 删除 `site/public/llms.txt`
2. **`dist/llms.txt`**(按 llmstxt.org 格式):
   - 标题和一段站点简介。沿用现文件的写法,但「站上有哪些内容」那句改为按**实际有可收录页的分区**生成,不再写还没发布的分区
   - 「Method」一节:原样沿用现文件的要点
   - 按分区(日主 / 十神 / 合盘配对 / 总览 / 站务页)列出 en 页,每行 `- [标题](网址): In short 那句`
   - 繁中页单独一节,格式相同
3. **`dist/llms-full.txt`**:每个可收录页依次写标题、网址、In short,以及全部问答,每条问答带锚点网址 `网址#faq-{id}`。
4. 输出确定(按网址排序),重跑逐字节相同。
5. **`tools/check_site_seo.py` 新增规则**:
   - 两个文件里的每个网址都指向 dist 里的可收录页;带锚点的网址,锚点在该页存在
   - 每个可收录内容页都出现在 `llms.txt` 里;不得列 noindex 页
   - 任一页面内出现重复的 `id` 属性 → FAIL(通用规则,同时兜住 39.1、39.2)
6. **文档与映射同步**:
   - `CLAUDE.md`「官网 SEO 守护栏」里的 `site/public/llms.txt` 改为 `site/scripts/gen-llms.mjs`
   - `tools/check.py` 的 `site-seo-tests` 映射同样替换
   - `site/tests/test_s06.py` 补负向夹具:死链、锚点不存在、列了 noindex 页、漏列可收录页

## 39.5 Library 补术语集合,描述只写已有的内容

1. en / zh-hant 两个 Library 页的结构化数据加 `DefinedTermSet`(名称、网址),`hasDefinedTerm` 列出页面上**可点击**(可达)的每个词条:`DefinedTerm` 带 `name`(本页语言)、`alternateName`(另一种写法)、`url`、`inDefinedTermSet`。
   - 词条与可达判断复用页面渲染已在用的数据(`site/src/lib/library-links.mjs` 与 `reachability.mjs` 的 `isReachable`),不另起一份
   - 灰显(未发布)的词条不列
2. 描述改为只写已上线的分区。JSON-LD 的 `description` 与 meta description 用同一句,按已上线分区生成,分区名表与 39.4 共用一份。
3. **新文案(en / zh-hant 各一句模板 + 当前生成结果)交用户过目,通过后再合入**,过目记录写进实施记录。

## 不做

- 不把问答拆成单问页;本任务也不做问答汇总页(以后做时直接链到 39.1 的锚点)
- 不改 sitemap(锚点不进 sitemap)、不改 `robots.txt`
- 除 39.5 的 Library 描述外,不改任何可见文案
- 不做 id 变更的历史锁定文件,靠 39.1 第 5 条的规则约束

## 测试

- `check_site_content.py` 负向夹具(新测试文件,或并入 `site/tests/test_s02.py`):缺 id、格式不合法、同页重复、双胞胎页 id 不一致 → 各自 FAIL 并报文件与行号
- 产物断言(脚本或测试均可):
  - dist 里所有问答 `<details>` 都有 `id="faq-…"`,且同页唯一
  - 每个内容页恰好有一个 `id="in-short"`
  - 每个 `Question.url` 等于 canonical + `#faq-{id}`,且该锚点在页面上存在
- `gen-llms.mjs`:输出确定性(连跑两次逐字节相同);`test_s06.py` 的四类负向夹具
- Playwright 走查(deviceScaleFactor 1):
  - 打开 `/en/ten-gods/seven-killings#faq-{某个 id}` → 该条展开且在视口内
  - 同一页改锚点 → 新的那条展开
  - 点开一条问答 → 地址栏锚点变成该条
  - 繁中双胞胎页用同一锚点同样有效
- 渲染缓存:`content.config.ts` 已在指纹清单内;跑一次默认构建,确认 dist 里确实出现新 id(不是复用旧 HTML)

## 验收

- `cd site && npm run build` 通过(含新的 llms 生成与 SEO 规则)
- `python3 tools/check_site_content.py` PASS;`python3 tools/check.py` 的 site-* 项全部 PASS
- `node --test site/tests/*.test.mjs` 与各 `python3 -I site/tests/test_*.py` 全绿,测试数只增不减
- 内容文件的 diff 只有新增的 `id:` 行(用 `git diff -U0 -- site/src/content | grep '^[-+][^-+]'` 核对,只应出现 `+    id: …` 形式的行)
- dist 里没有缺锚点的问答;`llms.txt` 列全了所有可收录内容页
- 39.5 的新描述文案有用户过目记录

## 用户动作

- **U1(39.5)**:过目 Library 新描述文案(en / zh-hant)。
- **U2(S08 部署时)**:到 Cloudflare 后台的 AI 爬虫 / 机器人设置里看一眼。据复核时所知,Cloudflare 自 2025 年 7 月起对新接入的域名默认拦截 AI 爬虫;开着的话,`robots.txt` 写了放行也没用。决定是否放行 AI 搜索类爬虫,并记下决定。

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。「官网内容守护栏」「官网 SEO 守护栏」是强制项:
  - 动 `site/src/content/**`、`content.config.ts`、`tools/check_site_content.py`,须过 `check_site_content.py` + `npm run build`
  - 动 `tools/check_site_seo.py` 与 build 链脚本,须过 `npm run build` + `python3 -I site/tests/test_s06.py`
- 构建只用 `cd site && npm run build`(依赖 prebuild 钩子让渲染缓存失效)
- 不新增任何依赖:Node 只用标准库与已有依赖,Python 只用标准库
- 在独立分支开发(没有要求就用 `task-39-site-faq-anchors`);commit 标题 `<type>(<scope>): TASK-39.N <标题>`,body 必须三段式 Why / What / Impact
- 错误显式传播:生成脚本遇到缺 id、缺 In short、链接解析失败,一律报错退出,不静默跳过
- 完成后文末追加「# 实施记录」,文件改名为 `TASK-39-site-faq-anchors-llms.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态

# 实施记录(2026-12-17)

分支 `youhua`(worktree `.worktrees/youhua`),基于 main `b4a7189`;7 个 commit,**每个子任务单独走「实现 → 统一检查 → 双 review 循环(Three Check × code-review-expert 交替到收敛)→ 提交」**,最后整批再做一次总 review(修复 `e55c961`)。**未合 main、未推**——合并与推送等用户明确说。

## 各子任务

| 子任务 | commit | 双 review | 要点 |
|---|---|---|---|
| 39.1 固定 id | `33965b4` | 4 轮,10 / 4 | 生成脚本 `tools/add_faq_ids.py`(去虚词取实词、整词截 48、同页撞车 -2/-3、繁中按位置沿用、幂等只插 `id:` 行、数据形态不符 exit 2 报文件:行号);156 文件 466 行 `id:`、0 删改;`content.config.ts` faqId 必填 + 同页唯一;checker 规则 2b(缺 id 报 `- q:` 行、格式 / 重复报 id 行、双胞胎按位置比对);页面代码里 26 条手写 id;`site-faq-ids` 检查映射;CONTENT_GUIDE 写入「已发布 id 永不改」 |
| 39.2 锚点渲染 | `d1e5a5d` | 4 轮,15 / 2 | `site/src/lib/faq-anchor.mjs` 唯一实现(`faqAnchor` 对非法 id 抛错、`isReservedAnchor`、`assertFaqItems`);`<details id="faq-{id}">`、答案框 `id="in-short"`、Question.url = canonical + `#faq-{id}`;check_site_seo 规则 14(任一页重复 id)/ 15(details 锚点 / Question.url / 可见问答与 FAQPage 一一对应 / Article 页恰一个 in-short;只看去注释标记、排除 data-*-id、schema.org 单值 / 数组都认) |
| 39.3 打开即展开 | `80278be` | 4 轮,8 / 3(修 2) | `enhance.ts`:加载与 hashchange 展开并 `scrollIntoView`(自己滚:内部元素的原生滚动在展开前;载入中改锚点 Chromium 会略过那次滚动,实测 271px → 88px);点开 `replaceState` 同步地址、收起不改;只认真变化(解析器给 `<details open>` 也排 toggle);Playwright 走查脚本 13 条(Chromium / Firefox 一致,WebKit 本机协议不兼容未实测) |
| 顺带 | `09d9189` | — | 修 main 上既有的 `test_glyphs_zh_hant_words.py` 2 条红(TASK-29 后 TC 子集无「伙」,用例给 TC 腿码位补字,与 SC 腿同手法);与本批无关,但任务书验收要求各 test_*.py 全绿 |
| 39.4 llms 生成 | `6244058` | 6 轮,12 / 8 | `gen-llms.mjs` 挂构建链(gen-pair-redirects 之后、check_site_seo 之前);`sections.mjs` 分区名表 + `sectionIsLive`;域名 / 品牌后缀从 site.ts 按字面量正则读;实体解码只认数值 + amp/lt/gt/quot/apos/nbsp,未登记抛错;删 `site/public/llms.txt`;check_site_seo 规则 16;test_s06 15 → 51 |
| 39.5 Library | `dc02184` | **中断**:子 agent 轮 1 后撞 5 小时用量上限,修复落盘由主会话复核;总审补审 | `library-jsonld.mjs` 纯函数(domain 由页面传:Vite SSR chunk 里 `import.meta.url` 不可靠);DefinedTermSet 只列 isReachable 词条(每腿 20);描述按已上线分区生成、JSON-LD 与 meta 同一句、长度按 SEO 带 trim 口径断言、零分区抛错 |
| 总 review | `e55c961` | 4 轮,9 / 5(修 3) | 跨子任务一致性:faq id 四份口径锁 + `check_site_seo.py` 前缀镜像锁;两处「分区已上线」输入等价性锁(预览构建是唯一分叉);词条 alternateName 逐条锁(修前改坏全绿);`joinZh` 两分区态「以及 十神」多空格;查表缺键抛错;首页 `id="faq"` 用常量;ONBOARDING 事实源表同步。产物零变化 |

## 用户过目记录(39.5 文案,2026-12-17)

两句均选「模板生成」的 A 案(即实现里的 `rich` 模板;分区减少出带时自动退更长的 `lean` 模板,两个都出带则构建失败点名):

- en(156 字符):**Every term in a BaZi chart, explained plainly: the ten Day Masters, the Ten Gods and the 55 Day Master compatibility pairs, each with a one-line definition.**
- zh-hant(63 字):**命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神,以及 55 組日主合盤配對——每頁開頭一句簡答,附出處,持續增補。**

JSON-LD `description` 与 meta description 用同一句(此前繁中两处是两句不同的话,现统一);Library 页可见 lede 未动(任务书「不做」:除描述外不改可见文案)。锁定句在 `site/tests/library-jsonld.test.mjs`,改句须同步。

## 实施取舍与偏差(相对任务书)

1. **id 词数**:任务书写「保留前 6 个左右实词」,实现只按 48 字符整词截断、未加词数硬上限(实际 2–9 词,90 条 ≥ 7 词)。加 6 词上限会产出 `two-wu-earth-day-masters-get` 这类断尾 id,可读性更差;倾向维持。id 尚未发布,要改现在是最后的窗口(改 `base_id` 一行 + 剥掉现有 id 行重跑生成脚本 + 更新「与入库夹具一致」用例)。
2. **虚词表**:`STOPWORDS` 是有意的最小集合(冠词 / 代词 / 助动词 / 介词 / 连接词 / 疑问词 + not/no/so/too/very/just/also/such/between/rather);one / two / same / have 这类可作实词的保留。任务书示例 `is-geng-metal-a-good-day-master` 未去虚词,实现是 `geng-metal-good-day-master`——「实词」按字面取。
3. **纯中文问题**:`伤官见官` 一条算法无从取词,生成脚本对「无 ASCII 词」报错退出(不写 `q{N}` 占位——写完 `--check` 就绿没人回头看);该条两腿手写 `hurting-officer-meets-direct-officer`。
4. **llms.txt 结构**:标题 = `<title>` 去品牌后缀;In short 只取答案框最后一个 `<p>`(前面是 kicker);问答问题剥掉大写数字圆;站务页没有 In short,用 meta description(llms-full 里标 `Summary:`);Method 沿用手写版 H2 不含链接;`## Optional` 指向 llms-full;答案里的内链拍平成纯文本;零分区时简介句去掉「of …」短语(不报错);标题含 `[` `]` 会破坏 markdown 链接语法(现无实例,未加守卫)。
5. **Question.url 与可见问答一一对应**(规则 15 多做的):有 FAQPage 的页,`<details id>` 集合 = Question 的锚点集合——任务书只要求「url 等于 canonical + #faq-id 且锚点存在」,加这条是因为 FAQPage 与页面可见条目本就声明「一一对应」。
6. **支持页不加 FAQPage**(任务书明文),所以支持页的问答只有锚点、没有 Question.url;llms-full 里照常列出。
7. **Playwright 走查是手动脚本**(`site/tests/faq_anchor_visual.py`,依赖环境预装的 playwright 包,与 `visual_check.py` 同口径),不进 check.py。
8. **39.5 的双 review 不完整**:子 agent 轮 1 修了几处后撞用量上限;总 review 以「39.5 补审」名义补做(alternateName 逐条锁、分区口径锁、joinZh、查表缺键抛错),4 轮收敛。

## 验收(任务书「验收」逐条,最终状态)

| 验收项 | 结果 |
|---|---|
| `cd site && npm run build` 通过(含 llms 生成与 SEO 规则) | PASS:`gen-llms: 168 页 / 488 条问答`,`check_site_seo: PASS(168 indexable / 488 条问答锚点)`,glyphs PASS |
| `check_site_content.py` PASS;`check.py` 的 site-* 全 PASS | PASS:156 文件 + 4 夹具;`tools/check.py` 10/10 PASS |
| node 与各 test_*.py 全绿、测试数只增不减 | node 43 → **65**;test_s06 15 → **51**;test_s02 9 → **10**;test_launch 7;test_content_future 12;test_compat_unique 10;glyphs 5 / 3 / 5;新增 test_faq_ids **64**;tools unittest 102 |
| 内容文件 diff 只有新增 `id:` 行 | `git diff -U0 b4a7189..HEAD -- site/src/content`:466 行 `+    id: …`,非 id 行 0,删除 0 |
| dist 没有缺锚点的问答;`llms.txt` 列全可收录内容页 | 规则 15 / 16 PASS;462 内容页 + 首页 10 + 排盘器页 6 + 支持页 10 = 488 条锚点;168 个可收录页全在两个 llms 文件里 |
| 39.5 新描述文案有用户过目记录 | 见上「用户过目记录」 |
| Playwright 走查(任务书「测试」节四条) | `faq_anchor_visual.py` 13/13:带锚点打开展开且贴顶 / 载入后立刻改锚点新条展开并贴顶 / 点开同步地址、收起不变、历史不增长 / 繁中双胞胎页同一锚点 / 首页地址栏干净 / reduce-motion 滚动 behavior / 内部元素 / 无 JS 折叠但滚到位 |
| 渲染缓存:默认构建后 dist 确实出现新 id | `content.config.ts` 在指纹清单内,39.2 后的构建即出现(488 条锚点由 checker 实数核对) |

## 留给用户 / 后续

- **U2(S08 部署时)**:Cloudflare 后台看一眼 AI 爬虫是否被默认拦截(2025-07 起新域名默认拦),决定是否放行 AI 搜索类爬虫并记下决定。
- **id 词数**(上文取舍 1)如要加硬上限,趁未发布改。
- **合 main / 推**:本批在 `youhua` 分支,未合未推。
- 已知未修(非本批引入):`check_site_seo.py` 对「可收录但无 canonical」的页会在规则 7 崩(构建链里 gen-llms 先抛错,实际到不了);`enhance.ts` 的 `instantScroll` 只在载入时取一次;`joinEn` 在 gen-llms / library-jsonld 各一份。
