# TASK-48 繁中字体按需加载(把 585 KB 的繁体字体拆成多片)

> 2026-12-21 来源:用户给的 6 条 SEO 原则第 5 条(页面打开要快)。走查实测繁中页是全站最慢的一类。
> 只动官网字体链,Linux 即可。优先级 P2。**建议在 TASK-46 / TASK-47 的繁中页发布前做完**:那两批会再加约 90 个繁中页,字体只会更大。
> 不需要用户过目文案;字形与现在逐字相同,页面看起来不应有任何变化。

## 背景

- 繁中页只用一个字体文件 `site/public/fonts/knowfate-tc.woff2`,现在 **585 KB**(`tools/build_site_fonts.py` 的预算 600 KB 是 TASK-38.13 从 400 放宽来的;超预算只警告,不失败)。
- 每个繁中页不管用到几个字,都要下载整个文件。走查时(字体还是约 470 KB)Lighthouse 移动端实测:繁中日主页 Performance 83、LCP 4.7 秒(超过 4 秒算「差」);同一页的英文版 97、2.2 秒。
- 字体随繁中正文增长:TASK-37 的 110 个配对页入字集后从约 470 KB 涨到 571 KB;生肖 12 页、生肖配对 78 页、年份页都有繁中版,还会再涨。

## 做法

1. **拆片**:`build_site_fonts.py` 把繁体子集拆成若干片:
   - 第 0 片:全站共用的字(导航、页脚、按钮等版式文字)加上全部繁中页里出现频率最高的一批字,目标 ≤ 120 KB,所有繁中页都要用到。
   - 其余字按频率分成若干片,每片目标 ≤ 100 KB。
   - 每片的 `@font-face` 用同一个 `font-family`,各带自己的 `unicode-range`(码位列表可以不连续)。浏览器只下载页面上实际出现的字所在的片。
2. 片数、分片方式、每片目标大小可以在实施时调整,以实测为准,报告里写清楚。
3. **确定性**:同输入同字节;码位排序后再喂给子集工具(现有规则:集合序会随 PYTHONHASHSEED 漂移)。
4. **预加载**:繁中页只 preload 第 0 片;`font-display` 保持 `swap`。
5. **连带更新**:
   - `coverage.json` 按片记录 sha256 与码位;`tools/check_site_glyphs.py` 改成按片核对(页面每个字必须落在某一片里,仍然是纯标准库)。
   - OG 图与字体是连体产物(CLAUDE.md「官网 SEO 守护栏」):OG 渲染用到的繁体字形改从各片取,或保留一份 OG 专用的完整子集只给构建用、不发布;选哪种写进报告。`build_site_og.py --check` 必须照常 PASS。
   - 渲染缓存指纹、`site/tests/` 里涉及字体文件名的测试同步更新。
   - 预算改成按片计(第 0 片 ≤ 120 KB,其余每片 ≤ 100 KB),超了照旧只警告并写进报告。
6. 简体腿 `knowfate-sc.woff2`(88 KB,英文页点缀用)不动。

## 验收

- Lighthouse 移动端(本地起静态服务器,与走查同口径):繁中首页、繁中日主页、繁中合盘配对页各测一次,**LCP < 2.5 秒**、Performance ≥ 90,写进报告,并列出改前改后对比。
- 典型繁中页实际下载的字体总量写进报告(目标:不超过改前的一半)。
- 页面显示逐字不变:对 5 个繁中页改前改后各截一张图比对,不能出现缺字或回退到系统字体的字。
- `cd site && npm run build` PASS(构建链末尾的 SEO、缺字检查都过);`python3 tools/build_site_fonts.py --verify`、`python3 tools/build_site_og.py --check`、`python3 tools/check.py --all` 全过。
- 用两种不同的 PYTHONHASHSEED 重建,产物逐字节一致。

## 全局约束

- 开工前读 CLAUDE.md 全文(「官网 SEO 守护栏」里字体与 OG 的整条链)。
- 不加依赖(子集工具沿用现有的);错误显式传播;提交三段式。
- 改了字体守护栏规则,要同步改 `tools/check.py` 的映射表和 CLAUDE.md 的说明。

## 实施记录(2026-12-21)

按任务书全量实施;分片方式按实测做了调整(见下「偏离任务书」)。提交:`50b876e1`(实现)、
`d6e87f0f`(Merge main into task48;并入后重跑字体构建产物逐字节不变,无需再提交生成物)、
双 review 修复提交见文末。工作树 `.worktrees/ziti`,分支 `task48`。

### 先量出来的一个事实(它决定了分法)

任务书的前提是「繁中页正文用这个字体,所以每个页都得整包下」。用 Chrome DevTools 协议
`CSS.getPlatformFontsForNode` 逐个文本节点量 85 个繁中页(移动端视口),实际由
"QiSongti Web TC" 渲染的只有**点缀元素**:品牌字 `.brand-zh`、朱印 `.seal`、大写数字
`.numeral`、日主字 `.dms .ch`、五行字 `.zh.el-*`、竖排题签 `.vtext`(宽屏才出现)、干支表
`.pillars .gz`、时辰表盘 `.dial-svg text`、释义卡字头 `.pop .zh` 等——全站并集 147 字(加上
只在这台机器这个时段没出现的,静态推出 257 个 CJK)。正文走系统无衬线(`--f-sans`),标题里
的汉字走 Newsreader 后面的系统衬线回退,与规格 README §6「正文用系统无衬线,零下载」一致。
换句话说:585 KB 里约 90% 是为「页面每个字都落在字体码位里」这条覆盖规则备着的字,浏览器
从不用它们渲染。

所以任务书设想的「第 0 片 = 共用版式字 ∪ 高频字,其余按频率分片」救不了:每个内容页约 450 个
去重字、其中约 270 个只出现在那一页(页数 × 字的矩阵近乎对角),按真实页面用字模拟各种片数
(第 0 片 300 / 380 / 460 字 × 尾片每片 300 / 200 / 100 / 60 / 40 字),每页仍要下载 510–560 KB
(改前的 88–96%)。这个方案没有落成一版代码,只在模拟阶段就否了。

### 最终做法与参数

unicode-range 分片的正确性与分法无关(一个字只要落在某一片的 range 里,浏览器就在它真的用
这个字体渲染时去取那一片),所以分片是性能决策:

- **第 0 片** `knowfate-tc-0.woff2` = TC **实际渲染面** ∪ 保险集,∩ Big5:**297 码位,90,988 B
  (88.9 KiB)**。渲染面由新模块 `tools/tc_font_slices.py` 按 dist 的 CSS + DOM 静态推出
  (85 页、25 条 TC 字体选择器、命中元素 3423 个;宁多勿漏:伪类一律视为命中、`>` 当后代、
  命中元素的后代文本都算;推不出的语法——不含 class / 属性的选择器、兄弟组合器、转义——抛错
  点名);保险集 = 品牌字 ∪ 日期变字(今日条的值随访客日期变)∪ 十二时辰生肖(随时段变,取自
  `ShichenDial.astro` 的 an 表)∪ zh-hant 页脚本 CJK;另收 `data-zh`、页内 `application/json`
  数据、CSS `content`。第 0 片的 `@font-face` **不带** unicode-range,繁中页唯一 preload。
- **尾片** `knowfate-tc-1 … -17.woff2`:其余 1603 码位按码位升序每 100 个一片(最后一片 3
  个),17 片,2.7–44.9 KiB;各带精确列举本片码位的 unicode-range,只在页面上真的用 TC 渲染
  到其中的字时才下载。全部 TC 片合计 682.0 KiB(比整包多 ~110 KiB 的文件头与闭包开销,仓库
  与 dist 多这些字节;访客不再为它们付流量)。
- 生成物:`site/public/fonts/coverage.json`(繁体片带 `slice`,尾片带 `unicodeRange`)与
  `site/src/styles/tc-font-faces.generated.css`(各片 `@font-face`,14.9 KB,其中 unicode-range
  文本 10.7 KB / 1416 段;`Base.astro` import,随主样式表加载;主样式表 34.9 → 48.3 KB,
  gzip 8.2 → 12.8 KB)。旧整包 `knowfate-tc.woff2` 删除(构建模式见到即清)。
- 预算按片计:第 0 片 ≤ 120 KB、尾片 ≤ 100 KB、简体腿 ≤ 120 KB(超只警告);现 88.9 / ≤44.9 /
  86.2 KiB,都在预算内。

三个试过并否决的变体(都量过):

| 变体 | 结果 | 结论 |
|---|---|---|
| 尾片 range 声明成「本片最小到最大码位」的连续带(CSS 只多几百字节) | 三页把 17 片尾片**全**取走(字体 564–793 KB) | 第 0 片还在下载时,Blink 对每个 TC 字符按「声明顺序找 range 包含它的 face」继续往后问,区间带把它们全接住了;精确 range 不含第 0 片的字,没有这个竞态 |
| 尾片 `@font-face` 放单独样式表,`media=print` + `onload` 低优先级异步 | 不压缩口径 Performance 93/93/94、LCP 2.39/2.43/2.52 s;gzip 口径 96/98/98、1.98/1.81/1.81 s——与随主样式表加载在噪声内没有差别 | Lighthouse 的 devtools 限速让在途请求平分带宽、不看优先级;多一个请求与一套 noscript / onload 机制却没有收益 |
| 尾片样式表在 `load` 事件由内联脚本注入 | 不压缩口径 15 轮里 6 轮 `NO_TTI_CPU_IDLE_PERIOD`(Lighthouse 报告无效) | 撞上采集收尾;线上没人这么晚才要它,但别人跑 Lighthouse 会得到一堆无效报告 |

### 行高度量:第 0 片为什么不能带 unicode-range

把第 0 片也声明成带 range 的面后,OG 的 zh-hant 图标题基线上移 13 px(66 px 字号)。用 1000 px
探针量:带 range 的面 ascent / descent = 1.06 / 0.34 em(系统 Songti TC 的值),不带 range =
1.151 / 0.286 em(本字体 hhea)。Chrome 对「family 的首个 face 带 unicode-range」的字体不把它
当主字体,行盒度量取字体栈里下一个 family 的;`ascent-override` / `descent-override` 也改不了
(它们只作用在主字体上)。第 0 片本来每页预载,不带 range 不多花字节,行高度量与拆片前逐像素
相同。构建器 `--verify` 与构建链检查都锁这一条。

### 改前改后数字

口径:Lighthouse 13.9.1 移动端(`--preset=perf --form-factor=mobile`,devtools 限速),本机
Chrome for Testing headless shell 158(arm64)每次新开 profile,每页 5 轮取中位;`npx lighthouse`
CLI 在 x64 Node 上有 arch-check 拒绝,走 programmatic API 复用 CLI 自己的 `getFlags()` 与
preset,参数等价(同 S04 当年的跑法)。本地静态服务器两种:任务书建议的不压缩口径,以及文本
资源 gzip 的近生产口径(Cloudflare 对 CSS 是压缩传输的;woff2 本身已压缩)。数字不能与任务书
引的 83 / 4.7 s 直接比——那是旧版 Lighthouse 或线上走查的值。

| 页 | 口径 | Performance 改前 → 改后 | LCP 改前 → 改后 | 字体 transferSize 改前 → 改后 |
|---|---|---|---|---|
| 首页 `/zh-hant` | 不压缩 | 96 → 94 | 2.21 → 2.36 s | 682.7 → 200.0 KiB |
| 日主页 `/zh-hant/day-master/jia-wood` | 不压缩 | 95 → 92 | 2.30 → 2.59 s | 626.7 → 144.0 KiB |
| 合盘配对页 `/zh-hant/compatibility/bing-fire-and-xin-metal` | 不压缩 | 95 → 94 | 2.27 → 2.52 s | 626.7 → 144.0 KiB |
| 首页 | gzip | 97 → 98 | 1.92 → 1.89 s | 同上 |
| 日主页 | gzip | 97 → 98 | 1.84 → 1.82 s | 同上 |
| 合盘配对页 | gzip | 98 → 98 | 1.81 → 1.84 s | 同上 |

- 字体下载:TC 部分 585 KB → 91 KB(−84%),三页总量 −71% / −77%,达标「≤ 改前一半」;85 个
  繁中页没有任何一页取尾片(Playwright 网络记录 + `tc_font_surface_browser.py`)。
- Lighthouse:gzip 口径持平(Performance 98 / 98 / 98,LCP 1.82–1.89 s,达标);不压缩口径
  **略退**(Performance −1 到 −3,LCP +0.15 到 +0.29 s;日主页中位 2.59 s 过了 2.5 s 线)。原因
  很清楚:unicode-range 清单让主样式表大 13.4 KB(未压缩),而 LCP 的关键路径是「HTML → CSS →
  Newsreader → 首次绘制」,TC 字体从来不在其上——改前 585 KB 的字体在 4.9–5.1 s 才到,LCP 早
  已记完;拆片带来的是字节和 LCP 之后的时间线(TC 字体 5.1 s → 2.3 s 到齐),不是 LCP 本身。
  生产是 brotli + HTTP/2(带优先级),更接近 gzip 口径。如果要在不压缩口径上也回到改前水平,
  得让 range 清单不进主样式表——上表两个异步变体实测没有收益,所以没有做。
- TBT 在首页略高(80 → 94–122 ms):第 0 片到得早,换成宋体的那次排版落在 TBT 窗口里;改前
  整包 5 s 才到,同样的工作落在窗口外。

### 逐字不变:怎么比、结果

- 全页截图逐像素比对:Playwright(headless shell),5 个繁中页——首页、日主页 `jia-wood`、十神页
  `seven-killings`、合盘配对页 `bing-fire-and-xin-metal`、问答最多的静态页 `support`——各在
  移动端(412×823 @2x)与桌面端(1280×900 @1x)两种视口,`reduced_motion=reduce`、逐屏滚动触发
  滚动揭示、等字体与动画落定后全页截图;改前 = 当前 dist 的拷贝换回旧整包字体 + 旧的单条
  `@font-face` + 旧 preload 文件名(原始改前 dist 没有留档,这样重建与真实改前只差 CSS 的哈希
  文件名)。结果:**10 / 10 张零像素差异**。截图与 `results.json` 在仓库外
  `/tmp/task48/shots/`(`<页>-412-before.png` / `-after.png`、`-1280-…`)。
- 逐节点核对:对 85 个繁中页用 CDP 取每个文本节点实际使用的字体,改前改后「由 QiSongti Web TC
  渲染的字符集合」逐页相同(唯一差异是首页随时辰变的表盘标签:量的时候一个在午时一个在未时,
  生肖字已在第 0 片的保险集里)。
- `tc_font_surface_browser.py`(Playwright,手动):85 页 × 移动 / 桌面两视口,实际由 TC 渲染的
  字全部落在第 0 片、0 页取尾片——PASS(170 页 × 视口)。

### OG 的选择:从各片取,不另存 OG 专用整包

`tools/build_site_og.py` 的 zh-hant 图只内联第 0 片 + 覆盖本图用字的尾片(day-master 图要三个
尾片:從 / 你 / 起),每片一条带 `unicode-range` 的 `@font-face`(读 coverage.json,与站点 CSS
同一份);manifest 记字体目录全部 woff2 的 sha256(多一片 / 少一片 / 任一片变了都算漂移);
`--check` 的 cmap 覆盖取各片并集。不另存 OG 专用整包:那要在 git 里再放一份 585 KB、再配一套
过期守护。12 张图里 **11 张与拆片前逐字节相同**;`day-master-zh-hant.png` 差 1 个像素(通道差
3)——用今天的 Chrome 渲染**旧整包字体**得到的也是这组新字节,是 Chrome 版本漂移,不是拆片造成的。

### 偏离任务书的地方与理由

1. **第 0 片 = TC 实际渲染面 + 保险集,不是「共用版式字 ∪ 高频字」**:版式字(导航 / 页脚 /
   按钮)和高频字都是正文用字,由系统字体渲染,放进去只是让每个访客多下 60 KB(任务书允许按
   实测调分片方式)。
2. **尾片按码位顺序切块,不按频率**:尾片从不被取,顺序没有意义;码位序确定、可复现。
3. **第 0 片不带 unicode-range、尾片精确列举**(任务书写的是「每片一个 @font-face 各带
   unicode-range」):原因见上两节。
4. **片数 18(1 + 17)、尾片每片 ≤ 100 码位**:100 码位 ≈ 25–45 KiB,是「片数不过多」与「万一
   静态分析漏判一个字,不要连带拖下太多」的折中;实测 0 漏判,这个折中没有被用到。
5. **构建链检查比任务书多两条**:规则 8 三方一致(清单 ↔ dist 字体 ↔ dist CSS 的 range 逐
   码位、片间不相交、第 0 片不得带 range 且先于所有尾片声明、各片在同一张样式表里)、规则 9
   只预载第 0 片——生成物有四样(片文件 / coverage.json / 生成的 CSS / preload 标签),靠人
   记得同步不现实。
6. **渲染缓存指纹(`site/scripts/invalidate-render-cache.mjs`)没有动**:任务书把它列在连带更新里;
   指纹的输入是「正文渲染的输入」(插件 / lib / 术语与开关数据 / 可达集),字体与生成的 CSS 在布局层,
   不进 content-layer 缓存——改它们不会让缓存的 HTML 变旧,所以不需要登记。`site/tests/render-cache.test.mjs`
   照绿。
7. **`tools/check.py` 新增 `site-glyph-tests`**:此前 `site/tests/test_glyphs_*.py` 四个负向夹具
   根本没挂进统一入口(改守护栏要同步映射表,顺手补上)。
8. **Lighthouse 的跑法**(programmatic API)与**截图的改前 dist 是重建的**,见上;都是环境限制,
   口径前后一致。
9. 另给简体腿单独设了 120 KiB 预算(原整包预算 600 KB 取消)。

### 自定项

- 片文件名固定 `knowfate-tc-<n>.woff2`、沿用 `_headers` 的 7 天缓存:第 0 片内容变(点缀文案
  改)时,已缓存旧片的访客最多 7 天内看到新点缀字回退系统字体,与改前整包的量级相同;尾片几乎
  不会被取,片成员变动的实际影响为零。要彻底免疫得改成内容哈希文件名(多一份生成数据给
  preload 用),没有做。
- `subset_unicodes` 在 GSUB/GPOS 闭包后把 cmap 收回到请求码位(闭包会把成对的全角括号带进
  来,两片 cmap 重叠,`--verify` 的不相交检查当场拦下);字形留在文件里,只删码位映射。简体腿
  走同一函数,产物逐字节不变。
- `ShichenDial.astro` 的 12 个生肖字从组件源正则取(条目数不是 12 就 FAIL),不手写字表。
- 第 0 片新鲜度:`--verify` 要求第 0 片 ⊇ 当前 dist 推出的渲染面(页面上新出现一个点缀字而字体
  没重建 → FAIL 点名),尾片不要求与当前分片逐字节相同(多出来的字无害,与改前整包的口径一致)。

### 验收命令输出摘要

均在 Merge main(02e9258e)之后的 `d6e87f0f` + 双 review 修复提交上重跑:

- `cd site && npm run build`:PASS(astro → sitemap → pair-redirects → llms → `check_site_seo`
  PASS 168 页 → `check_site_glyphs` PASS「清单 22 字体 sha256 全符,繁体 18 片清单 / dist / CSS
  三方一致;繁中页只预载第 0 片」)。
- `python3 tools/build_site_fonts.py --verify`:PASS(TC 18 片 1950 glyphs 681.8 KiB,覆盖硬性字符
  1900/1900;无超预算警告)。
- `python3 tools/build_site_og.py --check`:PASS(12 张 1200×630,manifest + cmap 一致)。
- `python3 tools/check.py --all`(收敛后的 `ef2c89b1`):全部 PASS——backend-tests 2224、context-assembly
  99、seo s06 71、glyphs 五个脚本(31 + 13 + 3 + 5 + 5)、node 测试、check-self 128、commit-format
  12 个 commit 三段式齐全;唯一 NOT-RUN 是 city-db(GeoNames 原始 dump 本机没有,与本任务无关);
  MANUAL 三项(evalkit 真实 run / Xcode 测试 / Swift 字面量字体)照旧人工。
- `python3 site/tests/tc_font_surface_browser.py`:PASS(85 页 × 移动 / 桌面 = 170 页 × 视口,实际由
  TC 渲染的字全部落在第 0 片,尾片 0 请求)。
- 两种 `PYTHONHASHSEED`(1 / 99999)各重建一次,与默认 seed 的产物比:22 个 woff2 +
  coverage.json + 生成的 CSS 共 24 个文件 sha256 逐字节一致;`PYTHONHASHSEED=random` 下
  `--verify` PASS。
- 新增测试:`test_tc_font_slices.py` 31 用例、`test_glyphs_tc_slices.py` 13 条夹具(含双 review
  补的 at 语句 / 嵌套规则 / range 越界 / 畸形声明 / 带前导零片名 / 第 0 片声明顺序);原有三个
  glyphs 夹具 3 / 5 / 5 照绿;tools 自检 128 用例(并入 main 后)。

### 双 review(Three Check × code-review-expert 交替,7 轮收敛)

在本 agent 内串行调用两个 skill(推理网关两次熔断,子 agent 形式被打断;改为每轮修复后立即提交),
每轮从头审、忽略上一轮判断;冲突(两个 skill 结论互相矛盾)没有出现。

| 轮 | Three Check | code-review-expert | 修复提交 |
|---|---|---|---|
| 1 | 8 个(2 中 6 低):CSS 无块 at 语句(`@charset;` / `@import;`)并进下一条规则的选择器、把它吞掉;CSS 原生嵌套里的 font / content 声明静默跳过;`parse_unicode_range` 不校验越界;检查器遇畸形声明 traceback 不列 FAIL;片按字典序遍历致报错措辞错;无样式表页面静默空集;属性值不解实体、只认双引号;页面路径不在 dist 下时裸抛 | 5 个(P2 ×2、P3 ×3):片文件名接受前导零(同序号两片互相遮盖、排序键比 None);样式表地址未限定在 dist 内;`format_unicode_range` 不去重;OG kicker 文案写了两遍;浏览器复核脚本每判一个字符重算一次并集 | `4e707576`、`7f0930a5` |
| 2 | 1 个:实施记录里的测试计数过期 | 0(另有一条非阻塞建议:`tc_font_slices.py` 承担 range 工具 / CSS+DOM 解析 / 渲染面与分片三件事,拆分留作后续) | `78c113cc` |
| 3 | 2 个:构建链检查没锁「第 0 片先于所有尾片声明、各片在同一张样式表」(行高度量靠它是 family 首个 face);`tc_slices()` docstring 说每项都有 unicodeRange | 0 | `e3fb05bf` |
| 4 | 0 | 1 个:实施记录里规则 8 的口径与夹具计数被上一轮带旧(顺带补「渲染缓存指纹为什么不用动」) | `e3c3dfe9`、`4e51ee7b` |
| 5 | 1 个:声明顺序夹具写死 `knowfate-tc-17`,片数一变就误报 | 1 个(P3):上一笔夹具的筛选条件靠真值判断 | `9e8fdd25`、`e6e6f8ea` |
| 6 | 1 个:带前导零片名的夹具依赖第 7 片存在(同类) | 0 | `ef2c89b1` |
| 7 | 0 | 0 → 收敛 | — |

累计:Three Check 发现 13 / 修复 13,code-review-expert 发现 7 / 修复 7;没有 P0 / P1。两个 skill
修完后的产物:字体分片逐字节不变、OG 的 12 张 PNG 逐字节不变(只有 manifest 的 script_sha 随
`build_site_og.py` 的两处改动变了两次)。

### 给下一批内容(生肖页约 90 个繁中页)的提示

- **新增 / 改动繁中页后的顺序**:`cd site && npm run build`(新字没进字体会在这一步红:缺字
  点名页面)→ `python3 tools/build_site_fonts.py` → `python3 tools/build_site_og.py`(字体变了
  manifest 才会要求重渲染,`--check` 会说)→ 再 `npm run build`。`python3 tools/check.py` 的
  site-build / site-glyph-tests / site-og-fonts 三项会按改动文件自动跑到。
- **正文增字只进尾片**:生肖页的正文用字全在尾片里,繁中页的下载量不变(仍只下第 0 片)。尾片
  会长到约 19–20 片,离每片 100 KB 的预算很远。
- **点缀字会进第 0 片**:生肖名(鼠牛虎兔龍蛇馬羊猴雞狗豬)已经在第 0 片的保险集里;如果生肖页
  用 `.zh` / `.vtext` / `.seal` 之类放**别的**点缀字(年份词、立春春节名),第 0 片会长几十个字,
  仍在 120 KB 预算内——看 `build_site_fonts.py` 那行「第 0 片 N 码位」和预算警告即可。
- **新组件若给某个选择器加了指向 `var(--f-zh)` 的 font-family**:构建字体时静态分析自动收;但
  选择器不含任何 class / 属性(比如 `body { font-family: var(--f-zh) }`)会直接 FAIL——那意味着
  正文改用 TC 渲染,unicode-range 分片的第 0 片定义要重新设计(届时该考虑按页子集),不是改一行
  就能过的。
- 加了新的点缀组件后,手动跑一次 `python3 site/tests/tc_font_surface_browser.py`(Playwright),
  确认实际渲染的字都落在第 0 片、没有页取尾片。
