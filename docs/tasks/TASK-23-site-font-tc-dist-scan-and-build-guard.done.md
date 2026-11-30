# TASK-23 繁体字体改扫构建产物 + 缺字检查进构建链

> 2026-11-30 外评复核(对象:`3f71ce75`)。

## 背景(复核发现)

### 1. 字体校验第三次在 `main` 上不通过

`python3 tools/build_site_fonts.py --verify` 在 `main` 上 FAIL:繁体子集(`knowfate-tc.woff2`)缺「塌」「盲」「裹」「陷」。这 4 个字**全部来自代码注释**,页面上并不显示:

| 字 | 出处 |
|---|---|
| 塌 | `site/src/components/ArticleLayout.astro` 第 538 行(CSS 注释)、`site/src/plugins/rehype-gray-links.mjs` 第 37 行 |
| 陷 | `site/src/plugins/rehype-gray-links.mjs` 第 37 行 |
| 盲 | `site/src/plugins/rehype-gray-links.mjs` 第 27 行 |
| 裹 | `site/src/components/NeighborsNav.astro` 第 31 行 |

前两次分别是:S02 新增术语表后未重建(11-25 复核)、S04/S05 合并后未重建(11-28 复核)。

### 2. 根因有两个

- **繁体腿仍然扫描源码(含注释)**。简体腿在 `3d90398d` 已改为扫构建产物,同类问题在简体侧已根治;繁体腿还是源码扫描,于是每写一句带新汉字的注释,字体校验就会变红。`CLAUDE.md`「官网 SEO 守护栏」第二条末尾把这个坑写成了人工规定(「注释引入新汉字后同样须重跑字体脚本」),是用流程去绕,而不是修掉
- **字体校验不在构建链里**。`npm run build` 末尾只挂了 SEO checker;`--verify` 需要 fontTools 和 brotli,部署环境(Cloudflare Pages)不一定有,所以没法直接挂进构建链——结果就是校验红着也能合并

## 方案

### 1. 繁体腿改扫构建产物

`tools/build_site_fonts.py` 的 `scan_site_chars()`:

- 删除繁体腿的源码扫描分支
- 繁体腿改为:`site/dist/zh-hant.html` 与 `site/dist/zh-hant/**/*.html` 的全部 CJK(与简体腿一致,扫整份 HTML 文本——属性值和内联数据会被前端脚本渲染,不能只取可见文本;但要**先去掉 `<!-- -->` HTML 注释**)
- 硬性集合中仍保留:术语表全量(`term_translations.py`,为后续内容批次预备)、`calendar.json`(繁中首页「今日」条随日期变化)、`og_image_chars()` 的繁体部分、品牌字
- 若 `dist` 中有 zh-hant 页面引用的 `dist/_astro/*.js`,把这些脚本里的 CJK 也并入繁体腿(构建后的脚本已压缩,不含注释)

### 2. 字体覆盖清单 + 构建链里的标准库缺字检查

- `build_site_fonts.py` 重建字体时,额外写出 `site/public/fonts/coverage.json`:每个 woff2 的文件名、sha256、覆盖的码位列表(排序后写出,保证 byte-identical)
- `--verify` 增加一项:`coverage.json` 与实际 woff2 文件一致(sha256 与码位集都对得上)
- 新建 `tools/check_site_glyphs.py`(**只用 Python 标准库**,部署环境也能跑):
  - 读 `coverage.json`,用 `hashlib` 核对清单与 `site/public/fonts/*.woff2` 的 sha256 一致(防止清单过期)
  - 扫 `site/dist`:en 页面(含首页 `en.html`)的 CJK 必须 ⊆ 简体字体码位;zh-hant 页面的 CJK 必须 ⊆ 繁体字体码位 ∪ 简体字体码位(Big5 外的字由简体字体兜底渲染)
  - 404 页不用站点字体,跳过(在脚本里写明原因)
  - 缺字 → FAIL,列出「页面 → 缺的字」
- `site/package.json` 的 `build` 脚本末尾追加 `&& python3 ../tools/check_site_glyphs.py`

### 3. 更新 `CLAUDE.md`

- 删除「官网 SEO 守护栏」第二条末尾「**注意**:共享组件/布局里中文**注释**的字也进 TC 硬性集……注释引入新汉字后同样须重跑字体脚本」这段
- 改写为:字体两条腿都按构建产物取字,注释不影响字体;构建链末尾的 `check_site_glyphs.py` 拦截页面缺字;改了字体或 OG 用字仍按原顺序重建(`build_site_fonts.py` → `build_site_og.py` → `build_site_og.py --check`)

## 测试

- 在某个共享组件里加一句含新汉字的注释 → 不重建字体,`build_site_fonts.py --verify` 与 `npm run build` 都仍然 PASS(验证后还原)
- 在某个 zh-hant 页面正文里加一个字体里没有的字 → `npm run build` FAIL,输出点名该页面和该字(验证后还原)
- 改动 `coverage.json` 一个码位 → `check_site_glyphs.py` 因 sha256 / 码位不一致 FAIL
- `build_site_fonts.py` 连跑两次,`coverage.json` 与 woff2 产出 byte-identical

## 验收

- `python3 tools/build_site_fonts.py --verify` PASS;`python3 tools/build_site_og.py --check` PASS
- `cd site && npm run build` 通过(含新增 `check_site_glyphs.py`)
- 交付报告写明繁体字体改造前后的字形数与体积(预期只减不增,注释用字被剔除)
- `CLAUDE.md` 中不再有「注释引入新汉字须重跑字体脚本」的规定

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文(「官网内容守护栏」「官网 SEO 守护栏」为强制项)
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播:`coverage.json` 缺失或结构不符直接 FAIL,不静默跳过
- 不得新增任何依赖:`check_site_glyphs.py` 只用标准库;fontTools、brotli 仅在 `build_site_fonts.py` 中使用(已批准)

## 实施记录(2026-11-30)

按任务书全量实施,另有两处任务书未点名但同根的修复:

- **HTML 注释两条腿都剥**:任务书只要求 TC 腿剥 `<!-- -->`;实测 Astro 会把模板
  HTML 注释原样渲进产物,SC 腿不剥则含新汉字的模板注释照样经产物漏进字体集
  (测试用例「加注释 → 不重建仍 PASS」对任意注释形态都须成立)。CSS/JS/
  frontmatter 注释本就不进产物,天然免疫。
- **subsetter 码位排序喂入**:TC 产物曾随 PYTHONHASHSEED 漂移(集合迭代序影响
  glyph 闭包顺序;进程内双跑检查同 seed 抓不到,跨进程/跨 seed 字节不同,破
  byte-identical 承诺)——`populate(unicodes=sorted(...))` 修复,跨 seed
  (1 / 99999 / 随机)三跑全部 byte-identical(woff2 + coverage.json)。
- 体积/字形:TC 1663 字形 / 490.5KB → **1599 字形 / 470.6KB**(注释用字剔除,
  只减不增;超 400KB 预算为术语表全量主导,既有状态);SC 351 / 82.3KB →
  324 / 75.5KB。coverage.json 5 字体登记,--verify 含清单核对。
- 测试矩阵全过:模板 HTML 注释与 frontmatter JS 注释加新汉字(龘䲜龖)→ 不
  重建字体,build 与 --verify 均 PASS;zh-hant 正文加「龘」→ build FAIL 点名
  `zh-hant/about.html 缺字 龘`,还原复绿;coverage.json 改一个 sha256 → FAIL
  (sha 不一致);删 TC 独有且页面在用的码位(「上」)→ FAIL 点名缺字;双跑
  byte-identical。404 页跳过(实测不引用站点字体)。
- 验证:`build_site_fonts.py --verify` PASS;`build_site_og.py --check` PASS
  (字体重建后 OG 按连体链重渲染);`npm run build` PASS(链尾新增
  check_site_glyphs,现全链 = astro → sitemap → pair-redirects → seo → glyphs)。

## 记录更正(2026-11-30,TASK-28 第 5 条;同日双 review 复测修正数字与归因)

本文件上文与提交说明写的「**超 400KB 预算为术语表全量主导**」经复核实测**不成立**,
主因是正文用字。按 `site/public/fonts/coverage.json` × 繁中页产物测量(2026-11-30;
口径 = check_site_glyphs 的 is_cjk,即字体码位全集,含少量全角标点与排版符号;
测量面 = `dist/zh-hant/**` 与 `dist/zh-hant.html` 剥 HTML 注释 + 各页引用的
`/_astro/*.js` 脚本,双 review 环境可复现):

- 繁体字体共 **1570** 个码位(其中纯汉字区间 **1554**);繁中页正在用 **1397**
  个(占 **89.0%**)
- 只来自术语表全量 / OG 图 / 品牌字等页外来源的仅 **173** 个
- 纯汉字口径对照:1554 里在用 **1385**、页外 **169**

繁中内容越多,字体还会继续变大——正文才是体积主导项。

(与第五轮复核记录 1554 / 1385 / 162 的关系:前两数与纯汉字口径**精确吻合**
——同一字体、同一产物,当时就是这套口径;本节换报 is_cjk 字体码位全集
1570 / 1397。第五轮的页外 162 与其自身口径不符(1554 − 1385 = 169),
系旧账笔误,一并更正为 169。另归因更正:TASK-23 的字体重建是**缩量**
(is_cjk 1630 → 1570,见上文「只减不增」),重建之后字体未再变动——
1554 与 1570 之差是「纯汉字 vs 含标点」的口径差,与重建补字无关。)

**后续建议(本任务不实施)**:繁中内容继续增加后,可以考虑把繁体字体按
unicode-range 分片(常用字一片,其余按需加载),届时单独立项。
