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
