# TASK-26 繁中术语释义卡本地化(繁体字头 + 繁中释义,不回落英文)+ 可见文字检查补上释义卡属性

> 2026-11-30 外评复核(第五轮,对象:`main` `e0961b7a`)。**官网上线(S08)前必须完成。** 含一步真人过目(HITL):繁中释义文案要用户过目后才能上线。

## 背景(复核发现)

### 1. 繁中页的悬停释义卡显示简体字头 + 英文

繁中页正文里第一次出现的十神术语会自动加链接(`remark-term-links`),鼠标悬停 / 键盘聚焦时弹出释义卡。实测(Playwright,`/zh-hant/ten-gods/eating-god`)卡片内容:

```
七杀
Seven Killings
Seven Killings — the stem that controls the Day Master with matching polarity; in a chart it reads as concentrated pressure, drive and decisiveness.
閱讀完整條目
```

字头是**简体**「七杀」,后面是英文名和英文释义,只有最后的「閱讀完整條目」是繁中。受影响页面(扫 `site/dist`):

| 页面 | 弹卡的术语(卡片字头 → 正文用字) |
|---|---|
| `zh-hant/ten-gods/direct-officer` | 偏印、偏财 → 偏財、七杀 → 七殺 |
| `zh-hant/ten-gods/eating-god` | 七杀 → 七殺、偏财 → 偏財 |
| `zh-hant/ten-gods/hurting-officer` | 偏印、正财 → 正財 |
| `zh-hant/ten-gods/rob-wealth` | 七杀 → 七殺 |
| `zh-hant/ten-gods/seven-killings` | 偏印 |
| `zh-hant/kitchen-sink`(noindex 组件演示页) | 日主(英文标题与英文释义) |

公开页 5 页 9 处,加演示页 1 处。之前没暴露,是因为繁中内容页直到 S07 批次三才发布。

### 2. 根因

`site/src/plugins/remark-term-links.mjs` 第 114–116 行,繁中页和英文页取值一样:

- `zh: key`:terms.json 的组键是**简体**(七杀 / 偏财)
- `title: t.en`:英文名
- `def: defs[key]`:`site/src/data/term-defs.json` 从 S02 起就只有英文(文件 `_meta` 写的是「术语键 → 英文一句定义」,`site/CONTENT_GUIDE.md` 第 83 行同)

`site/src/scripts/enhance.ts` 第 127–140 行把 `data-zh` / `data-title` / `data-def` 原样写进卡片。所以这三个属性**是读者看得到的文字**。

另外,`site/src/components/KitchenSink.astro` 第 269 行的演示术语两种语言都写死英文。

### 3. TASK-24 的繁体检查漏了这里

`tools/check_site_glyphs.py` 规则 5(繁中页不得出现非 Big5 汉字)只查文本节点和 `title` / `alt` / `aria-label`。第 68 行注释写「data-* 是机器面,不查」,第 189 行同。`data-zh="七杀"` 里的「杀」「财」都不在 Big5 里,本应被拦下,却因为这个假设被排除了。

- `data-q`(Library 检索键,有意含简体,方便用简体输入也能搜到)确实不显示,排除是对的
- `data-zh` / `data-title` / `data-def` 会显示,不应排除

### 4. 顺带:繁中首页手写释义卡的字头重复

`site/src/pages/zh-hant/index.astro` 第 137 行手写的两个术语是 `data-zh="日主" data-title="日主"` 和 `data-zh="十神" data-title="十神"`。卡片字头因此显示成「日主 日主」:26px 大字和 18px 标题各一遍。Playwright 实测卡片文字为 `日主\n日主\n日柱的天干。命盤中其餘七字都相對它而讀。`

## 用户决策(2026-11-30)

**这次就补齐繁中释义**:

- 把现有 10 个十神的英文释义译成繁中,**交用户过目后**才上线
- 用户过目通过前,繁中页的十神术语不弹卡
- 任何时候繁中页都**不得回落到英文或简体**释义

## 方案

### 1. 释义表改为双语结构

`site/src/data/term-defs.json`:每个术语键的值由字符串改为对象,字段名与 terms.json 一致:

```json
"七杀": { "en": "Seven Killings — …", "zhHant": "…" }
```

- `en`:现有文案**逐字不变**,en 页的渲染结果不应有任何变化
- `zhHant`:可以缺省,缺省 = 繁中页不弹卡;**禁止**为了让卡片出现而填英文或简体
- 更新文件里的 `_meta`
- 更新 `site/CONTENT_GUIDE.md` 第 83 行:写明释义卡有两种语言,繁中释义和正文一样要用户过目,用户确认后才写入 `zhHant`
- 不要新建文件。新文件还得加进 `site/scripts/invalidate-render-cache.mjs` 的指纹清单,在原文件里扩展结构更简单

### 2. 插件按页面语言取值

改 `remark-term-links.mjs` 的 `buildMatchers`:

| 属性 | en 页 | zh-hant 页 |
|---|---|---|
| `data-zh` | 组键(简体,不变) | `t.zhHant`(繁体:七殺 / 偏財) |
| `data-title` | `t.en`(不变) | 不输出(见第 3 条卡头规则) |
| `data-def` | `defs[key].en` | `defs[key].zhHant`;缺省就不输出(卡不弹) |

- 读取时显式校验结构:值不是对象,或 `en` 不是字符串 → 构建期抛错并点名该键。**不许**静默当成「没有释义」
- `site/astro.config.mjs` 的读取逻辑不变:文件不存在 = 没有释义卡,仍然合法
- `KitchenSink.astro` 第 269 行的演示术语改为按语言取值(zh-hant 用繁中示例),演示页和真实页口径一致

### 3. 卡头只显示一次

改 `enhance.ts` 的 `showPop`:`data-title` 缺省,或者与 `data-zh` 相同时,不渲染标题 span。

- 繁中卡头只显示一次繁体术语(大字)
- en 卡头保持「七杀 Seven Killings」不变
- 首页手写的「日主」「十神」卡也随之只显示一次。手写处可以保留 `data-title` 交给这条规则去重,也可以直接删掉 `data-title`,两种都行,全站保持一致即可

### 4. 可见文字检查补上释义卡属性

`tools/check_site_glyphs.py` 规则 5 的可见属性集合加入以下几项:

- `data-zh`、`data-title`、`data-def`:由 enhance.ts 渲染进释义卡
- `placeholder`
- `<meta name="description">`、`og:title`、`og:description` 的 `content`:会出现在搜索结果和分享卡片里

`data-q` 继续排除,注释里写明原因:检索键,有意含简体。同时改正第 68 行和第 189 行「data-* 是机器面」的注释。

插件和检查放在同一个提交里改。如果先单独加检查,现有 5 页会立刻 FAIL——这本身就是检查有效的证明,可以留作负向用例。

### 5. 繁中释义:起草 → 用户过目 → 写入(HITL)

1. 先完成第 1–4 条。此时 `zhHant` 全空,繁中页十神不弹卡,其余照常;跑一遍全量校验
2. 起草 10 条繁中释义:七杀、食神、伤官、正官、偏印、比肩、劫财、偏财、正财、正印
   - 以 en 现有文案为蓝本意译,不要逐词硬译
   - 只写「是什么」的定义句,不写判断和吉凶;遵守 `CONTENT_GUIDE.md` 禁词
   - 术语用字以 terms.json 的 `zhHant` 为准(七殺 / 偏財 / 正財 / 傷官 / 劫財 …)
   - 每条一句话,长度与繁中首页手写卡相当(约 20–40 字)
3. 把 10 条草稿连同对应的 en 原文交给用户,**停下来等用户反馈**;用户通过后再写入 `zhHant`
4. 写入后,繁中释义里的新字可能不在繁体字体里。按 CLAUDE.md「官网 SEO 守护栏」的顺序重建:`python3 tools/build_site_fonts.py` → `python3 tools/build_site_og.py` → `python3 tools/build_site_og.py --check`。漏了这一步,`check_site_glyphs.py` 会报缺字

## 测试

- `site/tests/remark-terms.test.mjs` 增加:
  - zh-hant 页:`data-zh` 是繁体(七殺)、没有 `data-title`、`data-def` 取自 `zhHant`;`zhHant` 缺省时没有 `data-def`,也不出现英文
  - en 页:三个属性与改动前完全一致
  - term-defs 结构不符(值是字符串,或缺 `en`)→ 抛错并点名该键
- `check_site_glyphs.py` 负向用例:在某个繁中页的 `data-def` 里放一个简体字 → FAIL,并点名页面和这个字;`data-q` 里的简体不报
- 产物断言(写成脚本或测试都可以):
  - 繁中页所有 `.term` 的 `data-zh` 都等于 terms.json 里对应的 `zhHant`;有 `data-def` 的,内容不含拉丁字母
  - en 页所有 `.term` 的 `data-zh` / `data-title` / `data-def` 与改动前逐条相同
- Playwright 走查(deviceScaleFactor 1 即可):
  - 繁中十神页悬停一个术语,卡片是「繁体字头 + 繁中释义 + 閱讀完整條目」
  - 繁中首页「日主」卡头只出现一次
  - en 页卡片不变

## 验收

- `cd site && npm run build` 通过(含扩展后的 `check_site_glyphs.py`)
- `python3 tools/check_site_content.py` PASS;`node --test site/tests/*.test.mjs` 全绿
- 繁中页的释义卡里不再出现简体字和英文;没经过用户过目的繁中释义没有写进 `term-defs.json`
- 用户过目记录(日期 + 结论)写进本任务 done.md 的实施记录
- 如果重建了字体:`python3 tools/build_site_fonts.py --verify` 与 `python3 tools/build_site_og.py --check` PASS

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。「官网内容守护栏」「官网 SEO 守护栏」是强制项;动 `term-defs.json` 或 `src/plugins/**` 必须过 `check_site_content.py` + `npm run build`
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播:释义表结构不符就直接抛错;不得用英文或简体兜底
- 不得新增任何依赖
- 构建只用 `cd site && npm run build`:插件改动要靠 prebuild 钩子让渲染缓存失效,绕过它会静默复用旧 HTML

---

# 实施记录(2026-11-30,复核批二)

已全部实现(第 1–4 条 `f993b03` + 双 review `f58acc9`;第 5 条 HITL `d8a4740`),
commits 共 3 个;任务书改名 .done。

- **第 1 条**:term-defs.json 改 `{ en, zhHant? }` 双语结构,en 文案逐字未动;
  `_meta` 与 CONTENT_GUIDE.md 写明双语结构 + HITL 约定。插件 validateDefs 构建
  期校验结构(旧字符串格式/缺 en/空 zhHant/孤儿键一律抛错点名,review 补孤儿键
  校验),不静默降级。
- **第 2 条**:remark-term-links 按页面语言取值——en 页三属性与改动前逐条一致
  (/tmp 基线快照比对 + term-cards.test.mjs 独立第二实现锁定);zh-hant 页
  data-zh=繁体字头、不输出 data-title、data-def 取 zhHant,缺省不弹卡、禁英文/
  简体兜底。KitchenSink 演示术语按语言取值(繁中示例),TermLink.title 改可选。
- **第 3 条**:enhance.ts 卡头只显示一次(data-title 缺省或与 data-zh 相同不渲染
  标题 span);zh-hant 首页手写卡删冗余 data-title。Playwright 实测「日主」卡头
  单次、en 卡「七杀 Seven Killings」不变。
- **第 4 条**:check_site_glyphs 规则 5 可见面补 data-zh/data-title/data-def/
  placeholder + meta description/og:title/og:description content;data-q 显式
  排除(检索键,有意含简体)并修正两处「data-* 是机器面」注释;属性锚
  `(?<![\w-])` 防 data-* 变体中段误吸(review 加固)。
- **第 5 条(HITL)**:10 条繁中释义草稿以繁中十神页已过目行文为锚起草,**用户
  逐条过目(AskUserQuestion 一题一问,2026-11-30)——10/10 全部选「带字头版」**
  (卡身以「{字頭}——」开头,与 en 卡结构一致;卡头字头单次由第 3 条去重承担,
  卡身重复字头为用户知情取舍)。通过后写入 zhHant:写前复验字头与 terms.json
  一致 + 全文 Big5;字体重建链 fonts → og → --check 全 PASS,TC 470.6KB 零新增
  码位(释义用字全在既有繁体集)。终态 Playwright 走查:eating-god 页七殺卡 =
  「七殺」字头单次 + 繁中释义 + 閱讀完整條目,无简体无英文;en 卡逐字不变。
- **测试**:remark-terms 新增 zh-hant/结构校验/孤儿键用例;term-cards.test.mjs
  (dist 产物断言:zh-hant data-zh=繁体、data-def=zhHant 且无拉丁字母、en 三属性
  与数据文件一致);test_glyphs_visible_attrs.py 5 用例(含 data-def 混简体必
  FAIL 点名 + data-q/前缀变体排除)。最终全量:build 链绿、node 37/37、content
  44 文件、glyphs 5/5 + 3/3、s06 15/15、launch 7/7、content_future 12/12、s02 9/9。

双 review 显式遗留(非阻塞):KitchenSink 与 zh-hant 首页日主繁中 def 字符串两处
重复(抽常量不值,drift 可容忍)。
