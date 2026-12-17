# TASK-38 TASK-34~37 review 修复:发布顺序、渲染缓存漏失效、S06 测试隔离、pbxproj 小写 ID、分享卡公历,及若干小修

> 来源:2026-12-15 对 TASK-34~37 合入 `main` 的全部改动(`cd7f202c..4d8bf374`)做的 review,加上核对发布顺序时实测出来的一个新问题(38.2)。用户 2026-12-15 逐条拍板了 4 项(见「已拍板」)。
> 端:官网与工具部分(38.1–38.4、38.7、38.13)在 Linux 上就能做;iOS 部分(38.5、38.6、38.8–38.12)要 macOS + Xcode。
> 时间:**38.1–38.3 是合盘配对页发布的前提**(用户抽审 6 页通过后就要发布);38.5 必须赶在 2027-02-01 情人节落款生效前进 App(随 1.0 或 1.0.1);其余随下一次 iOS 提交。
> 依赖:无(TASK-34~37 已全部合入 `main`)。

## 背景

review 结论:四个任务的代码都按任务书做完了,编译与全量测试(iOS 1056 条)都通过。下面是需要修的地方。其中三处错误出在我写的任务书里,不是实施方的问题:38.1 的发布顺序、38.5 的日历、38.7 只认逐字重复的独有正文设计。

所有问题都在 `main` `4d8bf374` 上读代码核实过。38.1–38.3 还在 2026-12-15 实际跑过构建验证:临时改工作区、跑完即还原、没有提交。

## 已拍板(2026-12-15,用户逐条确认)

| 问题 | 决定 | 落在哪 |
|---|---|---|
| 分享卡称呼会去掉里面的数字(「阿杰1998」显示成「阿杰」) | **保持去掉**:防止称呼把出生年份印到会被转发的图上 | 38.14 只记录 |
| 繁中消息「我們倆」读起来偏大陆口吻 | **改成「我們兩個」** | 38.12 |
| 深度付费墙半屏只露到第一章章名,第一章「据」行要上滑才看到 | **接受现状**,不改版式 | 38.14 只记录 |
| 官网繁中字体 570.7 KB,超 400 KB 预算 | **预算放宽到 600 KB** | 38.13 |
| 「恢复购买」可点高度约 26pt,低于 44pt 建议值 | 知悉,不改(一行小字是 2026-12-14 付费墙 D 的决定) | 38.14 只记录 |

---

## 必修(配对页发布前做完 38.1–38.3)

### 38.1 合盘配对页的发布顺序写反了(只改文档)

**现状**:`CLAUDE.md` 第 96 行「合盘配对页两条映射」写的是「**发布顺序 = 先翻 112 页的 published、再翻 `launch.json`**」。`docs/tasks/TASK-37-site-compat-pair-pages.done.md` 里有两处同样的说法:第 91 行(37.5 第 4 步,还说「不要反过来:先开分区后发页,会出现指向不存在页面的链接」),以及第 155 行「页面状态」里的步骤。这个顺序是我在 TASK-37 任务书里写错的。

**实测**(默认 `npm run build`,每次都先删 `site/node_modules/.astro`,排除 38.2 的缓存干扰):

| 状态 | 结果 |
|---|---|
| 只把 112 页改成 `published: true`,分区开关还关着 | **构建失败**:110 个配对页报「孤页」(en、zh-hant 各 55 页)。分区关着时,所有指向配对页的链接都灰显,配对页没有任何入链;总览页靠配对页上的面包屑才没被报 |
| 只打开 `launch.json` 的 `compatibility`,页面仍是草稿 | 构建通过,dist 里指向合盘页的 `<a>` 是 0 条:草稿不可达,不出链 |
| 两边一起改 | 构建通过:sitemap 新增 112 个网址,`_redirects` 有 90 条归一规则,日主页里指向配对页的链接 200 条;`check_site_content.py` PASS |

道理和现有规则一致:可达 = 分区已开 ∧ 目标页已发布。CLAUDE.md 本来就写着「关分区前必须先把该分区已发布页改回 `published: false`,否则孤页检查拦截」,「先发页再开分区」走的正是这个被拦的状态。

**改法**:

1. 改正 `CLAUDE.md` 第 96 行那一句,改成下面的意思(措辞可调):
   > 发布 = **同一次改动**里把 `launch.json` 的 `compatibility` 改成 `enabled: true`,并把 112 页改成 `published: true` + `reviewedBy`,然后跑一次默认 build。只发页不开分区,会因 110 个孤页构建失败。如果要分两步,只能先开分区(页面还是草稿时不出链),再发页;38.2 合入前,第二步的 build 之前要先删 `site/node_modules/.astro`。
2. `CLAUDE.md` 第 97 行「写作规范事实源:`site/CONTENT_GUIDE.md`…」行首漏了 `- `,补上。它是独立的一条,现在被并进了上一条。
3. TASK-37 的 done 文档**不改原文**:在第 91 行(37.5 第 4 步)下面和第 155 行「页面状态」那一条下面,各加一段 `> **2026-12-15 更正(TASK-38.1)**:…`,写明正确顺序和上面的实测结果。
4. 全仓搜一遍,确认没有别的文档还写着「先翻 published 再翻 launch.json」:`grep -rn "再翻\|先翻" CLAUDE.md docs/`。

### 38.2 渲染缓存不会因为「别的页面改了发布状态」而失效

**现状**:`site/scripts/invalidate-render-cache.mjs`(prebuild 钩子)给一组渲染依赖文件算指纹,指纹变了才清 content-layer 缓存。依赖里有插件、`src/lib`、`launch.json`、`reachability.mjs` 的**源码**等。但一篇 Markdown 渲染成什么样,还取决于「全站哪些路由可达」:正文链接是活链还是灰显,由 `rehype-gray-links` 按 `isReachable` 决定,烙进缓存里的 `rendered.html`。可达集的输入有三样都不在指纹里:

- 每个内容 md 的 `published`(`reachability.mjs` 的 `publishedRoutes`)
- `SITE_PREVIEW_DRAFTS` 是否为 `1`(预览构建把草稿也算可达)
- `src/pages/` 下有哪些 `.astro` 文件(`staticRoutes`)

所以只改了别的页面的发布状态时,引用它的页面会复用旧的渲染结果。

**实测**(2026-12-15):

1. 先只开分区(页面是草稿),build:日主页的合盘链接是灰的,缓存记下了这个结果。
2. 再只把 112 页改成 published,build:prebuild 打印「渲染依赖未变,content-layer 缓存保留」,**构建全绿**,但日主页里指向配对页的 `<a>` 是 **0 条**。
3. 删 `site/node_modules/.astro` 再 build:200 条。

反方向也一样:页面从已发布改回草稿,别的页面缓存里的活链还在,于是构建报「内链 404」(实测见过)。同一个机制下,先跑预览构建、再跑默认构建,会把预览时指向草稿的活链带进默认 dist,而 TASK-37 的流程正好要求这么跑。现在合盘分区关着,两种模式下指向它的链接都灰显,所以还没出事;以后只要某个已开分区里还有草稿,就会碰到(这一条是按机制推出来的,没有单独实测)。

**线上不受影响**:Cloudflare Pages 的构建命令是 `cd site && npm ci && npm run build`,`npm ci` 会先删掉整个 `node_modules`,每次都是冷缓存。受影响的是本地验证,而发布前的核对恰恰在本地做。

**改法**:

1. 指纹里加上可达集的三样输入:每个内容 md 的(相对路径,是否已发布)、`src/pages/` 下的 `.astro` 文件列表、`SITE_PREVIEW_DRAFTS === "1"`。
   - 「是否已发布」的判定**和 `reachability.mjs` 共用同一个函数**:把 `publishedRoutes` 里那段判定抽出来导出,钩子直接 import。不要在钩子里再写一份 `published: true` 的正则。
   - 只放这些可达性输入,**不要放内容文件全文的 hash**。正文变了 Astro 自己会按 digest 失效;放全文的话,改一个字就清全部缓存。
2. 钩子改成可测试:指纹计算导出成函数,接受 `siteRoot` 和 `env` 参数;只有作为脚本直接运行时才删缓存、写指纹文件。
3. 更新 `CLAUDE.md`「构建只用 `cd site && npm run build`」那一条。它列的指纹输入还是「插件 + terms.json + term-defs.json + astro.config.mjs」,早就不全了;改成实际的输入,包括这次新加的三样。

**测试**:新增 `site/tests/render-cache.test.mjs`,只用 node 自带的 `node:test`,不加 npm 包。在临时目录搭一个最小的 site 根,断言:

- 改一个页面的 `published`,指纹变;
- 切换 `SITE_PREVIEW_DRAFTS`,指纹变;
- 在 `src/pages/` 加一个 `.astro`,指纹变;
- 只改某页正文,指纹**不变**。

`tools/check.py` 按目录展开 `site/tests/*.test.mjs`,新文件会自动跑到,不用登记。

**验收**:照上面「实测」的 1→2 步再做一遍,第 2 步的 build 不删缓存,日主页链接也应该是 200 条。做完用 `git checkout -- site/src/content site/src/data/launch.json` 还原,确认 `git status` 干净。**这些实验性改动不能提交**:配对页要等用户抽审通过才发布。

### 38.3 配对页一发布,S06 测试 4b / 4d 就会失败

**现状**:`site/tests/test_s06.py` 的用例 3、4、4b、4c、4d 用 `copy_dist`(第 45 行)复制**真实**的 dist,再往里放夹具文件。4b(第 191 行起)和 4d(第 217 行起)断言 `_redirects` 里**没有** `generated: pair canonicalization` 段。配对页发布后,真实 dist 里有 110 个配对页,生成器本来就会写出 90 条规则,这两个用例必然失败,卡住构建检查。

4c(只有反序文件、没有正序文件)也会失去意义:发布后真实 dist 里已经有正序文件,不管处理反序文件的分支对不对,期望的那条规则都在,用例照样通过。用例 3 同理。

**实测**:用 `SITE_PREVIEW_DRAFTS=1` 构建的 dist(含草稿,对这几个用例来说等同于发布后),以及 38.1 里「两边一起改」那次构建的 dist,`test_s06.py` 都是 `13 passed, 2 failed`,失败的是 `pair_redirects_selfpair_no_rule` 和 `pair_redirects_compat_index_skipped`。

**改法**:加一个 helper `copy_dist_without_pairs(tmp)`,用例 3、4、4b、4c、4d 都改用它:

- 复制 dist 后,删掉 `en/compatibility/` 和 `zh-hant/compatibility/` 两个目录。只删目录;总览页 `en/compatibility.html` 在语言根下,留着。
- 把 `_redirects` 截到 MARKER 那一行之前。MARKER 文本从 `site/scripts/gen-pair-redirects.mjs` 里用正则读 `const MARKER = "…"`,不要在测试里再写一份。

这样不管真实 dist 处在哪个状态,这几个用例测的都是它们注释里说的那件事。

**验收**:

1. `cd site && SITE_PREVIEW_DRAFTS=1 npm run build`,然后 `python3 -I site/tests/test_s06.py`:15 passed。修之前是 13/2。
2. `cd site && npm run build`(默认),再跑一次:15 passed。38.2 合入前,两次 build 之间要删 `site/node_modules/.astro`。

### 38.4 pbxproj 撞号检查漏掉小写十六进制 ID

**现状**:`tools/check.py` 第 149–160 行 `check_pbxproj_object_ids` 的正则是 `[0-9A-F]{20,32}`,只认大写。工程里有 16 个对象 ID 带小写字母(如 `AA560000000000000000010a`,这批新加的),它们之间撞号查不到。另外,同一个 ID、同一个注释名被**定义了两次**时也不报(`first != name` 不成立),这通常是合并冲突时一段定义被留了两份。

`main` 目前没有撞号(按不分大小写扫过:490 个定义,0 个重复),所以这是防线漏洞,不是已经坏了。

**改法**:

- 正则改成 `[0-9A-Fa-f]{20,32}`。
- 按**原字符串**比较,不统一大小写:Xcode 把 ID 当普通字符串,`…010a` 和 `…010A` 是两个对象,不算撞号。
- 同一个 ID 出现两次定义,不管注释名是否相同都报,同名时报「被定义了两次」。
- docstring 同步。

**测试**:在 `tools/tests/test_check.py` 的 `test_duplicate_object_ids_fail_even_without_new_files` 旁边加两例:小写 ID 撞号 → 1 条问题;同 ID 同名定义两次 → 1 条问题。原有断言照旧通过;对真实的 `ios/QiCompass/QiCompass.xcodeproj/project.pbxproj` 跑一遍是 0 条。

### 38.5 分享卡的情人节落款要按公历判断日期

**现状**:`ios/QiCompass/QiCompass/Features/Compatibility/PairShareCardContent.swift` 第 39 行 `Input.calendar` 默认是 `.current`。第 227 行起的 `seasonLine` 用这个日历取年月日,再拼成 `yyyymmdd` 和时令表(2027-02-01…02-15)比较。手机日历设成佛历(2570 年)、日本年号(令和 9 年)或民国历(116 年)时,年份对不上,2/1–2/15 永远显示平时落款。这个落款就是 In-App Event 的活动内容,台湾用户里民国历并不少见。错在我的 TASK-36 任务书写了「默认 `Calendar.current`」。

**改法**:保留 `calendar` 这个注入点(测试靠它注入时区),但 `seasonLine` 内部一律换成公历:

```swift
var gregorian = Calendar(identifier: .gregorian)
gregorian.timeZone = calendar.timeZone
```

用 `gregorian` 取年月日。文档注释改成「按设备时区的公历日判定」。

**测试**:`ios/Tests/Compatibility/PairShareCardContentTests.swift` 加一例。分别用 `.buddhist`、`.japanese`、`.republicOfChina` 三种日历(时区 `Asia/Taipei`)断言:

- 2027-02-14 中午 → 情人节落款(三种语言);
- 2027-02-15 23:59 → 仍是情人节落款;
- 2027-02-16 00:00 → 平时落款。

测试里的日期用公历日历构造。

---

## 小修

### 38.6 「发消息问 TA」要在「我确实不知道」之后也看得到

**现状**:`ios/QiCompass/QiCompass/Features/DeepAnalysis/AddHourSheet.swift`

- 第 287 行 `if !vm.hourUnknownAccepted { timeSection }`;
- `askPartnerRow` 放在 `timeSection` 里(第 392–393 行);
- `hourUnknownAccepted` 的初值来自 `payload.isHourSilenced`(第 132 行),点「我确实不知道」后变 true(第 171 行)。

结果有两种情况看不到这一行:用户点了「我确实不知道」之后,以及打开一张以前就标过「不知道」的对方命盘。而这正是最需要问对方的人。

**改法**:把 `askPartnerRow` 从 `timeSection` 挪到 `body`,放在时刻区(显示时)和 `giveUpSection` 之间。显示条件只看 `hourGap == .partnerMissing`,不看 `hourUnknownAccepted`。样式不变。动之前读 `DESIGN.md`。

**测试**:把「显示不显示」抽成一个纯函数,单测覆盖 partnerMissing × 是否已接受「不知道」四种组合。真机走查两种情况:点「我确实不知道」后这一行还在;打开一张以前标过「不知道」的对方命盘,这一行在。

### 38.7 独有正文检查:换了名字的套话也要认出来

**现状**:`tools/check_site_content.py` 第 305–338 行 `unique_body_failures`:

1. 模板句只认「3 页以上**逐字**相同」的句子。换个日主名的同一句,每页都算独有。
2. zh-hant 用 `CJK_RE`(第 63 行,U+3000–U+9FFF 等)计数,`。、「」『』` 等标点也算成汉字。
3. 同一页里重复的句子会重复计数。
4. frontmatter 用 `text.split("---", 2)` 切,frontmatter 某个值里含 `---` 时会切错。
5. 夹具 `site/tests/test_compat_unique.py` 的 case B,注释写「三页正文是同一篇(只换日主名)」,实际三页正文完全相同,没有换名字。

**改法**:

1. 找模板句时先遮盖名字:天干、五行、十神的名字,取自 `site/src/data/terms.json` 的 `heavenlyStems` / `fiveElements` / `tenGods`(键、`en`、`zhHant` 三种写法,长的先替换),替换成同一个占位符后再统计「几页出现」。计数仍按原句文字算。
2. 每页先按遮盖后的句子去重,再计数。
3. zh-hant 改用新的 `HAN_RE` 只数汉字(U+3400–U+4DBF、U+4E00–U+9FFF、U+F900–U+FAFF)。**不要改 `CJK_RE`**,第 528 行 en 页的 `inShort` 检查还在用它。
4. frontmatter 用按行锚定的方式切:检查器里已有切 frontmatter 的函数就复用,没有就用 `^---\s*$` 的行正则。
5. 夹具:
   - case B 改成真的换名字:同一篇模板,三页分别填不同的两个日主,期望三页都 FAIL。
   - 新增一例:zh-hant 页只有 480 个汉字、另加大量标点,期望 FAIL。
   - 新增一例:同一页把同一句重复很多遍,只算一次。

**预期**:我按上面的规则模拟过现有 110 页,全部过线,而且余量不小:

- en 独有正文最少 472 词(中位 584,门槛 300);
- zh-hant 最少 600 个汉字(中位 768,门槛 500)。

如果实现后有页面不过线,说明实现和模拟不一致,先查实现。确实不过线时,报告给用户,**不要降门槛,也不要逐页补字**。如果不过线的是用户正在抽审的 6 页之一(`bing-fire-and-xin-metal`、`ji-earth-and-ji-earth`、`jia-wood-and-ren-water` 的 en / zh-hant),要告诉用户这一页得重新审。

### 38.8 付费墙主线句为空时不显示

**现状**:`ios/QiCompass/QiCompass/Features/DeepAnalysis/ChapterContent.swift`

- 第 469–472 行:只要 M0 的 `main_axis.headline` 是字符串,就生成 `.headline(h)`,空字符串也一样(`m0String` 在第 693 行,原样返回 `""`)。
- 第 149–153 行 `openingHeadline` 把它原样交出去。
- `PaywallPersonalLines.swift` 第 57 行拿去做主线桥接,付费墙上就出现「你的主线:」后面什么都没有。阅读页也会渲染出一个空的大字结论。

**改法**:

- 去掉首尾空白后为空的 headline 不生成 `.headline` 节点,留一条 warning 日志。
- `openingHeadline` 对空白文字也返回 `nil`,作为第二道防线。
- **不改**第 217 行的 v9 判定:有 `headline` 键就走 v9 路径。

**测试**:`ios/Tests/Shared/ChapterContentTests.swift` 加一例:v9 M0 的 `headline` 是 `"  "`,断言节点里没有 `.headline`,且 `openingHeadline == nil`。`ios/Tests/Paywall/PaywallPersonalLinesTests.swift` 加一例:同样的 M0,主线桥接退回现有的命盘事实那一句。

### 38.9 付费墙交付行缺失时要留日志

**现状**:`ios/QiCompass/QiCompass/Features/Paywall/PaywallPersonalLines.swift`

- 第 134 行 `index < teaser.count ? teaser[index] : ""`
- 第 284–288 行 `teaser.at(i) ?? ""`

预告文案数组和付费章数量对不上时,两处都静默显示空行,违反「错误显式传播」。

**改法**:取不到时 `AppLogger.app.error("op=paywallPersonal.teaserMissing module=… index=…")`,显示照旧(这一章只显示章名)。另加一个测试,断言深度和合盘的 `chapterTeasers` 条数与付费章数相同(三种语言);已有同样断言的就不重复。

### 38.10 个人化内容每次弹出付费墙只算一次

**现状**:`DeepAnalysisView.swift` 第 93 行附近、`CompatibilityView.swift` 第 64 行附近,都在 `.sheet` 的内容闭包里现算 `PaywallPersonalLines`。父视图每刷新一次,就新建一个 `PaywallViewModel`,把 M0 / M1 重新解析一遍,日志也再打一遍。

`PaywallView` 用 `@State` 只留第一次的 VM(`PaywallView.swift` 第 26 行),后面算出来的都扔掉了,所以不影响行为,也不影响「看到付费墙」埋点(它在 `.onAppear` 里发)。但白算,还刷屏日志。

**改法**:在打开付费墙的地方先算好,存进 `@State private var paywallPersonal: PaywallPersonalLines?`,再设 `showPaywall = true`;sheet 闭包只读存好的值。打开的地方是:

- `DeepAnalysisView.swift` 第 60、372 行的 `onShowPaywall`;
- `CompatibilityView.swift` 第 313 行的 `onShowPaywall`。

**不要**用 `.onChange(of: showPaywall)` 去算:sheet 内容可能在 onChange 之前就求值,而 `PaywallView` 只认第一次的 VM,付费墙就会一直停在静态预告行。

**验收**:打开一次付费墙,`op=paywallPersonal` 相关日志各只出现一次。

### 38.11 `PairHourGap.none` 改名 `.bothKnown`

**现状**:`ios/QiCompass/QiCompass/Features/Compatibility/PairHourGap.swift` 第 15–23 行有 `case none`。`AddHourSheet.hourGap` 的类型是 `PairHourGap?`,以后谁写 `hourGap == .none`,比较的会是可选值的 `nil`,不是「两边都有时辰」;编译器只给警告。

**改法**:改名 `.bothKnown`,同步改:

- `PairHourGap.swift` 第 22 行;
- `CompatibilityViewModel.swift` 第 793 行的注释;
- `ios/Tests/Compatibility/PairHourGapTests.swift` 第 11 行。

---

## 拍板落地

### 38.12 繁中「我們倆」改「我們兩個」

`ios/QiCompass/QiCompass/Resources/Localizable.xcstrings` 第 11026 行(键 `hepan.paircard.askMessage` 的 zh-Hant 值)。

- `我們倆的合盤` 改成 `我們兩個的合盤`,简中「我们俩」和英文不动。
- **只按文本编辑**:这个文件有一条既有的重复键,读成 JSON 再写回会出问题。
- 改完 `grep -n "倆" ios/QiCompass/QiCompass/Resources/*.xcstrings` 应为 0 条。
- `python3 tools/build_songti_fonts.py --verify` PASS。

### 38.13 官网字体预算放宽到 600 KB

- `tools/build_site_fonts.py` 第 457–458 行:门槛 `400` 改 `600`,提示文字同步。在旁边注释原因:
  - 2026-12-15 用户拍板;
  - 繁中子集随正文增长(TASK-37 后 570.7 KB);
  - 繁中页只预加载一次,之后各页共用缓存;
  - 上线后实测首屏慢,再另立任务按字频拆分字体。
- `docs/官网实现-slices/S01-站点骨架与设计token.md` 第 30 行的验收项,后面补「(2026-12-15 放宽到 600KB,见 TASK-38.13)」。
- 以前各任务的 done 文档是历史记录,不改。

**验收**:`python3 tools/build_site_fonts.py --verify` PASS,且不再打印 `knowfate-tc` 超预算的警告。

### 38.14 记录不改的决定

在 `DESIGN.md` 的 Decisions Log 加一行 2026-12-15,写三件事:

- 分享卡称呼去掉数字,保持(防出生年份上图);
- 深度付费墙半屏只露到第一章章名,接受;
- 「恢复购买」可点高度约 26pt,知悉不改。

---

## 测试

- **iOS**:38.5、38.6、38.8、38.9、38.11 的新增 / 改动测试;全量 `QiCompassTests`(基线 1056 条 + 新增)全绿。
- **Python**:
  - `tools/tests/test_check.py`(38.4)
  - `python3 -I site/tests/test_compat_unique.py`(38.7)
  - `python3 -I site/tests/test_s06.py`(38.3,预览 dist 与默认 dist 各跑一次)
- **Node**:`site/tests/render-cache.test.mjs`(38.2,新增),加上原有的 `node --test site/tests/*.test.mjs`。
- 后端不动。

## 验收

- `python3 tools/check.py` 没有 FAIL / NOT-RUN。MANUAL 项人工做:Xcode 全量测试。
- 官网:
  - `cd site && npm run build` 全绿;
  - `python3 tools/check_site_content.py` PASS;
  - `test_s06.py` 在预览 dist 和默认 dist 上都是 15 passed;
  - 38.2 的复现步骤第 2 步不删缓存也是 200 条链接。
- iOS 真机:38.6 的两种情况。
- **配对页仍全部是草稿,`launch.json` 不改**:发布是用户抽审通过之后的事。所有实验性改动做完即还原,不提交。

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文;动 UI 前(38.6)读 `DESIGN.md`。
- 在独立分支开发(没有要求就用 `task-38-review-fixes`),不直接提交 `main`,不改写历史。
- commit 标题 `<type>(<scope>): TASK-38.N <标题>`,body 必须三段式 Why / What / Impact。
- 错误显式传播:不写空 `catch`,取不到的数据要留日志再走缺省显示。
- 不加依赖:38.2 的测试只用 `node:test`,不装 npm 包;不改后端、不改 prompt。
- 官网守护栏:
  - 动 `site/scripts/**`、`site/src/data/reachability.mjs`、`site/src/plugins/**` 后,`cd site && npm run build` + `python3 tools/check_site_content.py`;
  - 动 `site/tests/test_s06.py` 后跑它;
  - 构建只用 `npm run build`。
- `Localizable.xcstrings` 只能按文本编辑。
- 不需要新增 `.swift` 文件。如果确实新增,要在 `project.pbxproj` 登记 4 处、用一致的 24 位 ID,并过 `tools/check.py` 的 pbxproj 检查。
- 完成后在文末追加「# 实施记录」,文件改名为 `TASK-38-review-fixes.done.md`,并更新 `docs/tasks/README-2026-11-27.md` 里本任务的状态。


# 实施记录(2026-12-16)

分支 `task-38-review-fixes`(iOS 路,worktree `.worktrees/renwu`)与 `task-38-site`(官网 / 工具路,worktree `.worktrees/peidui`),都基于 main `c89cef7`;两路在 `task-38-merge` 上合并(合并提交 `41e5785`),总 review 修复 `c4853e3`。**每个子任务单独走「实现 → 提交 → 双 review 循环到收敛 → 修复提交」**,合并后再做一次总 review。

## 各子任务

| 子任务 | commit | 双 review | 要点 |
|---|---|---|---|
| 38.1 发布顺序(只改文档) | `608db1d` | 1 轮,0 / 0 | `CLAUDE.md` 改成「同一次改动里开分区并发页」+ 补行首 `- `;TASK-37 done 文档两处加更正段,原文未动;全仓无别处还写旧顺序 |
| 38.2 渲染缓存指纹 | `159aa77` | 1 轮,0 / 0 | 指纹加 `reachability:content-published` / `reachability:pages-astro` / `reachability:SITE_PREVIEW_DRAFTS`;判定与枚举从 `reachability.mjs` 导出(`isPublishedContent` / `listContentPublished` / `listAstroFiles`),钩子里无正则副本;不放全文 hash;新测试 `site/tests/render-cache.test.mjs` |
| 38.3 S06 测试隔离 | `612d121` | 1 轮,0 / 0 | `copy_dist_without_pairs`;预览 dist 15 passed(改前 13 / 2),默认 dist 15 passed |
| 38.4 pbxproj 小写 ID | `db1162a` | 1 轮,0 / 0 | 正则 `[0-9A-Fa-f]{20,32}`,按原字符串比较,同 ID 定义两次恒报;真实工程 490 个定义、16 个带小写、0 条问题 |
| 38.5 公历落款 | `5852524` + `e028385` | 2 轮,1 / 1 | `seasonLine` 内部一律公历 + 注入日历的时区;新用例 3 种非公历日历 × 3 语言 × 3 个日期(带「注入日历年份 ≠ 2027」前提断言,旧实现下 18 处失败);修的一条是测试里过时的注释 |
| 38.6 「發訊息問 TA」位置 | `72596dd` | 1 轮,0 / 0 | `askPartnerRow` 挪到 body,显示只看 `hourGap == .partnerMissing`;纯函数 `showsAskPartnerRow` 四组合 + nil 两例;六处 `AddHourSheet` 装配点只有合盘传 `hourGap` |
| 38.7 独有正文 | `c9becbb` | 1 轮,0 / 0 | 名字遮盖(terms.json 三组 × 键 / en / zhHant,长的先替换)、同页去重、`HAN_RE` 只数汉字、frontmatter 行锚定;夹具 case B 改成真换名字 + 2 例。**110 页全过线**:en 最少 472 词(中位 589),zh-hant 最少 600 汉字(中位 768);抽审 6 页 636–710 / 759–828,不需要重审 |
| 38.8 空主线句 | `6d2b92c` | 1 轮,0 / 0 | 空白 headline 不生成 `.headline` 节点 + warning 日志;`openingHeadline` 第二道防线;v9 判定不动。**范围比任务书字面宽**:同一规则落到 M0 v9 另外三处生成结论句的地方(`core_loop` / `capability_source` 的 headline、`structure_type` 的 name)——空白 `core_loop.headline` 同样会渲染空的大字结论;四节都是 `!children.isEmpty` 才成节,不会产出空节,测试 `test_m0_v9BlankHeadlinesEverywhereCreateNoHeadlineNode` 覆盖全部四处 |
| 38.9 交付行缺失留日志 | `92a33a6` + `862a951` | 2 轮,1 / 1 | 取不到 teaser 时 `AppLogger.app.error("op=paywallPersonal.teaserMissing …")`,标签只在 `teaserLine` 一处;`PaywallViewModel` 拆出 `chapterTeaserKeys`,`chapterTeasers` 由它 map,行为不变;逐语言测试 = 键数与当前语言条数 = 付费章数 + 每个键三语 `Localizable.strings` 有非空译文;删掉私有的 `Array.at` |
| 38.10 只算一次 | `e7d4866` | 1 轮,0 / 0 | 三处打开点先写 `@State paywallPersonal` 再 `showPaywall = true`,sheet 闭包只读;没用 `.onChange` |
| 38.11 改名 `.bothKnown` | `f08f89f` + `8b79132` | 2 轮,1 / 1 | 改名 + 两处注释 / 测试;全仓无残留(剩下的 `.none` 是 `PairHourGap?` 的 Optional nil) |
| 38.12 繁中用词 | `cd2bcc2` | 1 轮,0 / 0 | xcstrings 按文本改一行;`grep "倆"` 两个 xcstrings 均 0 条 |
| 38.13 字体预算 | `fe8471d` + `f87af58` | 2 轮,1 / 1 | 门槛 400 → 600 KB + 注释原因;S01 规格补注;`--verify` PASS、不再打印 `knowfate-tc`(570.7 KB)超预算警告;字体 / OG 未重建。修的一条是常量提到模块级 |
| 38.14 记录不改的决定 | `f229510` | 1 轮,0 / 0 | `DESIGN.md` Decisions Log 加 2026-12-15 一行,三条与拍板表一致 |

## 38.2 验收实验(改前先提交,实验后 `git checkout -- site/src/content site/src/data/launch.json` 还原)

1. 只开 `launch.json` 的 `compatibility`、页面是草稿 → build 通过,日主页指向配对页的 `<a>` 0 条。
2. 再把 112 页改 `published: true`、**不删缓存** → 钩子打印「渲染依赖有变更,已失效」,build 通过,**`<a>` 200 条**,`gen-pair-redirects: 90 条归一规则`。
3. 第三次无改动 build → 「渲染依赖未变,content-layer 缓存保留」,仍 200 条。

实验改动一行未进 commit(112 页全 `published: false`,`launch.json` 相对 main 零 diff)。38.3 的两次 build(预览 → 默认)之间也没有手动删 `node_modules/.astro`,由钩子自动失效。

## 合并与总 review

合并干净(29 个文件),合并后全量 iOS **1064 条全绿**(1056 + 8)、`tools/check.py` 无 FAIL。总 review(三查 + code-review-expert 各一轮)修 3 处:

- **`tools/check.py` 映射缺口**:`site-seo-tests` 不含 `site/tests/test_s06.py`、`site-launch` 不含 `reachability.mjs`——改它们不会自动跑对应检查。补上,并顺手让三个 Python 站点测试改了自己跑自己(`test_s06.py` / `test_launch.py` / `test_content_future.py`);`MappingTest` 加断言。`site-launch` 多了 `reachability.mjs` 触发后,改它会多跑约 5 次 astro build。
- **JS 侧 frontmatter 切分**:`reachability.mjs::isPublishedContent` 的 `text.split('---', 2)[1]` 与 38.7 修掉的 Python 侧同一类隐患。改用 Astro(`@astrojs/markdown-remark` 的 `frontmatterRE`)同一条正则——Astro 的结束围栏是「换行后的第一个 `---`」,不要求独占一行;草稿门走的是 Astro 自己的解析,对齐它才不会一个认已发布、一个认草稿。`render-cache.test.mjs` 补 2 例(行内 `---` 翻 published 指纹变;用 Astro 的 `parseFrontmatter` 对 7 个边界形态 + 真实 156 个内容文件逐个锁 parity)。
- 钩子头注释的运算优先级加括号。

其余点名 10 处核对无误:38.7 的 en 整词边界只会让遮盖更窄(独有数偏高);38.8 的扩展安全;38.10 三处打开点顺序正确、合盘 `vm` 为 nil 的 sheet 空是既有行为且 `.detail` 态必非 nil;`CLAUDE.md` 指纹清单与钩子真实输入逐项对得上(顺手把 `src/plugins/**` / `src/lib/**` 改成「顶层 `.mjs` / `.js`,非递归」);`DESIGN.md` 新行、xcstrings 一行、配对页草稿态与 `launch.json` 零 diff 都成立。

最终检查:全量 iOS 1064(总 review 没改 Swift);`check.py --base main` 无 FAIL / NOT-RUN;node 43 过(render-cache 6 例);`test_s06` 预览 / 默认 dist 各 15 passed;`test_compat_unique` 10 过;tools unittest 102 OK;默认构建通过、dist 不含配对页;`build_songti_fonts.py --verify` 与 `build_site_fonts.py --verify` PASS。

## 评估后不改 / 拿不准的点

- `isPublishedContent` 的取值正则 `^\s*published:\s*true\s*$` 与 Astro 有两处既有偏差(38.2 只是搬家没改语义):嵌套键 `reviewedBy:\n  published: true` 判成已发布(Astro 不认)、`published: True` 判成草稿(Astro 认)。两种输入都不现实,且两种偏差下构建都会红(内链 404 / 孤页),不是静默错;要不要收紧另行拍板。
- `check_site_content.parse_frontmatter`(行锚定结束围栏)与 Astro(换行后第一个 `---`)是两套切法;只在块标量里出现顶格 `---` 这类不现实的输入下分叉。
- 38.6:`showsAskPartnerRow` 的第二个参数在函数体内没用到——任务书要的「四种组合」契约测试,参数即契约(仓内已有同类写法);行从 `timeSection`(spacing md 16)挪到 body VStack(spacing lg 24),行自身样式不变,行下方到「我确实不知道」的间距 16 → 24。
- 38.11 的 `f08f89f` 提交说明 Impact 段有一句错话(「改名后 `hourGap == .none` 直接编译不过」不成立——`hourGap` 是 Optional,`== .none` 仍解析成 nil,照样编译通过);按「不改写历史」没 amend,`8b79132` 更正了注释。改名的实际作用是枚举里不再有叫 `none` 的成员。
- 38.10 的「日志各只出现一次」**没断言也没实测**(单测触发不了 sheet、捕获不了 OSLog);代码上能确认三处打开点顺序正确、sheet 闭包只读存好的值。
- 38.11 首轮全量报 7 条失败,都是 `.strings` 路径落到模拟器的 `containermanagerd/Dead/temp…` 目录;不改代码重跑即全绿,定性为环境噪声。
- 没补 `rehype-gray-links.mjs` 到 `site-launch` 触发:有 `site/**` → `site-build` 兜底(seo checker 抓死链 / 孤页),再加会每次多跑 5 次 astro build。

## 需要用户做的(真机)

- 38.6:点「我确实不知道」后「發訊息問 TA」还在;打开一张以前就标过「不知道」的对方命盘,这一行在(时刻区收起时它紧挨锚点行下方,看间距是否顺眼)。
- 38.5:系统日历改成民国历 / 佛历 / 日本年号,2027-02-01 之后分享卡落款是情人节。
- 38.10:深度与合盘各打开一次付费墙,控制台里 `op=paywallPersonal` 相关日志各只出现一次。
- 38.12:繁中界面点「發訊息問 TA」,发出的消息是「我們兩個的合盤」。

## 发布配对页(38.1–38.3 已就绪,等用户抽审 6 页通过)

在同一次改动里:`launch.json` 的 `compatibility` 改 `enabled: true` + 112 页改 `published: true` 与 `reviewedBy` → `cd site && npm run build` → `check_site_content.py` → 核对 sitemap 新增 112 个网址、`_redirects` 90 条、日主页配对链接 200 条 → 部署。
