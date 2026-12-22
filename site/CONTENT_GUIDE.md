# KnowFate 官网内容写作指南(S02)

给写内容的人(或 AI)看。事实源:`docs/design-ref/website/README.md`(规格)、
`docs/SEO站设计决策.md`(拍板)、backend 引擎与《三命通会》查表。本指南是它们的写作层落地。

## 守护栏(每次动内容必跑,不过不算完成;全部从仓库根跑)

```bash
python3 tools/check_site_content.py            # 内容校验(禁词/长度/frontmatter/内链)
cd site && npm run build                        # schema 校验(reviewedBy 缺审 = 构建失败;
                                                # prebuild 自动失效渲染缓存,见下)
python3 tools/check_site_content.py --dir site/tests/fixtures/content   # fixtures 回归
python3 tools/add_faq_ids.py --check            # faq 都有 id(新页忘了跑生成脚本时红)
```

动 `backend/app/engine/term_translations.py` 或 `site/src/data/terms.json` 另须跑:

```bash
python3 tools/check_term_sync.py
```

**渲染缓存陷阱**:Astro content layer 把条目渲染结果缓存在 `node_modules/.astro/`,
失效判据只有内容文件 digest——**插件 / terms.json / term-defs.json / astro.config.mjs
的变更不会触发重渲染**,build 照样全绿但 dist 静默复用旧 HTML。`npm run build` 的
prebuild 钩子(`site/scripts/invalidate-render-cache.mjs`)会对这组文件取指纹自动
失效,所以**永远用 `npm run build`,不要绕过 npm 直接调 astro build**。

## 文件布局与 frontmatter

- 路径:`site/src/content/{collection}/{lang}/{slug}.md`,collection ∈
  `day-master / ten-gods / five-elements / stars / guides / zodiac / zodiac-year /
  compatibility / zodiac-compatibility`;lang ∈ `en / zh-hant`。URL 默认是
  `/{lang}/{collection}/{slug}`;`overview`(分区总览)、`zodiac-compatibility`
  (`/{lang}/zodiac/compatibility/{slug}`,TASK-47)与 `zodiac-compatibility-overview`
  (`/{lang}/zodiac/compatibility`)三类是特例,登记在 `src/data/reachability.mjs` 的
  `CONTENT_ROUTE_RULES` 与 `tools/check_site_content.py` 的 `content_route()`(两处同口径)。
- `slug` = 文件名 = URL 末段(小写字母数字连字符);`lang` 必须与目录段一致。
- 必填:`title`(≤60 字符)、`description`(140–160 字符,一句完整回答,主词放最前)、
  `inShort`(答案框定义句:en ≤60 词 / 中文 ≤120 字)、`updated`("YYYY-MM-DD" **带引号**,
  不带引号会被 YAML 解析成 date 对象导致构建失败)、`faq`(2–4 条)、`slug`、`lang`。
- `faq` 每条带固定 `id`(TASK-39.1;放在该条 `a:` 下一行,缩进同 `a:`,值不带引号):
  小写字母数字加连字符,≤48 字符,同页唯一;en / zh-hant 双胞胎页按位置同 id
  (两种语言同一个锚点 `#faq-{id}`)。**已发布问答的 id 永不改**——改写问题措辞时
  保留原 id;删掉的问题,它的 id 不再在该页复用(外部链接和 AI 引用都靠它)。新页
  写完跑 `python3 tools/add_faq_ids.py` 生成(按 en 问题文本取实词拼接,繁中页按位置
  沿用;幂等,只插 `id:` 行);问题里没有 ASCII 词(纯中文)的条目要手写 id。
- `published: true` 必须有 `reviewedBy: {date, reviewer}` —— 缺审构建直接失败。
  S07 的流程:AI 起草 → `published: false` 入库 → 用户过目 → 填 reviewedBy + 开 published。
- 类型字段见 `site/src/content.config.ts` 注释。**禁手填**:`zodiac` 的 `friends/clash`
  (构建期从后端 branch_relations.py 导出)、`zodiac-year` 的 `startsAt/endsAt`(引擎导出立春时刻)。
- **日期一律带引号**;字符串值建议全部加引号。

## H2 章节约定

正文用 `## {中文数字}|{标题}` 形式,模板拆分后渲染大写数字编号:

```markdown
## 壹|描述什么
## 贰|按出生季节
```

编号壹–捌连续;不用 frontmatter sections 数组(以正文为单一事实源)。

## 语气与句式

- 专业不忽悠。描述**倾向**,不下结论:「传统上认为……」「命局呈现××倾向」「较易/较难」。
- 每页以 `inShort` 定义句开头(争取精选摘要/AI 概览引用)。
- 从格/专旺诚实降级:写 "Special pattern — preferences left open",**不猜喜忌**。
- 生肖措辞沿用 App 口径:「好朋友 / 需磨合」;不用「不和谐 / 相克 / 犯太岁化解」。

## 繁中用字(TASK-29,2026-11-30)

- 繁中页用字以**台湾教育部标准字形**为准,不是简体字的繁化。例:「夥伴 / 合夥」
  (「伙」用在「伙食」「伙房」才是繁体正确写法)。
- 误写词表在 `tools/check_site_glyphs.py` 的 `ZH_HANT_WORD_DENYLIST`(键 = 不得
  出现的写法,值 = 标准写法;构建链按词匹配繁中页可见文字,命中即 FAIL 并给出
  上下文片段)。发现新的误写就加进去,并在词表注释里注明来源(哪次复核、
  哪个页面)。

## H2 骨架(抄规格 README §4.3,保证每页独有内容)

| 类型 | H2 骨架 |
|---|---|
| 日主 | 描述什么 / 长短 / 按出生季节 / 旺与弱 / 与其他九日主 / 工作学习 / 在自己盘里怎么看 / FAQ |
| 十神 | 是什么关系 / 透干与藏干的区别 / 过多与缺失 / 在各柱的含义 / 与其他十神的组合 / FAQ |
| 五行 | 象与性 / 过多 / 缺失 / 生克关系 / 季节 / FAQ |
| 神煞 | 查法(按日干或年支查表)/ 在各柱 / 常见误读 / FAQ |
| 日柱 | 干支与纳音 / 自坐十神与长生 / 近期日期(未来 12 个同柱日)/ FAQ(名人不写) |
| 配对 | 十神关系 / 天干合冲 / 只看日主的局限 / 用合盘真正看什么 → App 合盘 |
| 生肖配对 | 两个生肖的关系(地支 · 五行 · 阴阳 · 全部关系)/ 相处倾向(两个方向都写,只谈倾向)/ 只看生肖的局限 → App 合盘、日主配对总览、排盘器 |
| 生肖 | 地支与五行 / 性格倾向 / 好朋友与需磨合 / 生肖年份列表 / 生肖按立春换年,不按春节 / 生肖只是八字的一个字 → 排盘器 |
| 生肖年份 | 该年年柱干支与纳音 / 起止时间(立春到次年立春)/ 与各生肖的关系 / 本命年说明 / FAQ |
| 入口指南 | Chinese astrology 有哪些体系 / 生肖只是年柱一个字 / 什么时候看生肖、什么时候要排盘 |

## 内链规则(校验强制)

- 每页正文站内链接 **≥ 8 条**(计数只算 Markdown 语法),全部指向存在的路由
  (死链 FAIL;固定路由表在 `tools/check_site_content.py` 的
  `KNOWN_STATIC_ROUTES`,与 Header/Footer 同步)。
- **正文手写 HTML(`<a href="/…">`)与 Markdown 链接同一条规则**(TASK-27):
  死链、`"future"` 豁免、规划路由、合盘正序校验对两种语法同等生效——不可达的
  HTML 链接同样要写 `title="future"`,拼错的目标同样 FAIL。
- 术语自动内链:`src/plugins/remark-term-links.mjs` 会把正文里
  **十神 / 神煞 / 五行(en 页)** 与 **十神 / 神煞(zh-hant 页)** 术语的首次出现
  包成术语链接(标题、已有链接、代码、本页自身除外)。
  干支单字不自动链:en 里 "Wu" 同时是 戊(天干)与 午(地支),裸拼音必误链;
  zh 里五行单字必然误切复合词(甲木/木火通明)。日主 / 地支 / 纳音 / 长生的链接
  由正文手写(描述性锚文本,如 "Jia Wood Day Master",不用 "click here")。
- 术语释义卡:`src/data/term-defs.json`(术语键 → `{ en, zhHant? }` 双语对象)。
  en 页取 `en`;zh-hant 页取 `zhHant`,**缺省 = 繁中页不弹卡**,禁止为让卡片
  出现而填英文或简体兜底。繁中释义与正文一样要用户过目:草稿先交用户确认,
  通过后才写入 `zhHant`。写新页时给新出现的术语补 def;只写「是什么」,
  不写判断。
- 手写链接指向术语页 = 消耗该术语的首次出现(同术语本页只链一次)。
- 合盘链接**必须正序**(TASK-27,S11):`/{lang}/compatibility/{a}-and-{b}`
  里 a 按天干顺序排在 b 之前(含自配对 x-and-x);配对页只有无序 55 页,
  反序网址只做 301,写反序 = 目标页不存在、上线后永远灰链(checker FAIL
  并给出正序网址)。生肖配对 `/{lang}/zodiac/compatibility/{a}-and-{b}`(TASK-47)同理:
  a 按地支顺序子→亥排在 b 之前,生肖名须是 `zodiac-pairs.json` 的网址段,反序 / 认不出
  checker FAIL。生肖配对页的事实(关系 / 五行 / 阴阳)从 `zodiac-pairs.json` 取,页面层渲染,
  md 只放叙述;frontmatter 只写 `animalA` / `animalB`(须正序,slug = `{a}-and-{b}`)。
  措辞:六合、三合 = 好朋友 / Natural friends,六冲 = 需磨合 / Needs patience,相害、相刑写成
  「需要多溝通」一类,三会 = 同一季 / same season;不用「相剋」「犯沖」。正文与 FAQ 里「谁生谁 /
  谁克谁」的五行跟施方 / 受方走(方向为 B 的一对不能把两支五行对调写);英文正文提常见别名
  (Rat = Mouse、Goat = Sheep / Ram、Pig = Boar)方便搜索匹配;繁中事实句写「地支「子」」,不注拼音。

## 事实来源与禁止事项

- 事实骨架**只能**来自:后端引擎输出、《三命通会》查表(神煞)、`terms.json` 术语。
  不自造数据;拿不准就留 open,不猜。
- 禁词(校验强制 FAIL):「准 / 灵验 / 预测 / 转运 / 改命 / 化解」家族(backend
  `forbidden_words`)+ 英文 accurate / predict(ion) / guarantee / lucky charm /
  cure / remedy / change your fate + 格局硬分类(「正官格 / 偏印格 / ……格」;
  英文 "{十神} structure" 结论式)。**从格 / 专旺不禁**(App 诚实降级概念)。
- 名人不写(真实人物命盘);个人出生数据不入内容页。
- 每页底部免责由模板统一渲染(「仅供娱乐与自我认知参考」),正文不用重复写。
