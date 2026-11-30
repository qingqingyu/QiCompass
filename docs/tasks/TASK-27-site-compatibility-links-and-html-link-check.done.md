# TASK-27 合盘链接改成正序网址 + 自配对页不再让构建失败 + 正文 HTML 链接纳入校验 + `future` 规划路由补上站点固定页

> 2026-11-30 外评复核(第五轮,对象:`main` `e0961b7a`)。**二期合盘页(S11)上线前必须完成**;其中第 3、4 条是校验漏洞,现在写内容就会碰到,建议尽早做。

## 背景(复核发现)

### 1. 一半的合盘链接写成了反序网址

10 个日主页 × 2 种语言,每页「与其他日主」名单里有 10 条合盘链接,共 200 条。其中 **90 条是反序写法**:当前日主排在对方之后时,仍把自己写在前面。例如庚金页链 `/en/compatibility/geng-metal-and-jia-wood`,按天干顺序应写 `jia-wood-and-geng-metal`。

- 分布:乙木页 1 条、丙火页 2 条……癸水页 9 条,每种语言 45 条;只有甲木页没有
- 规格(S11 验收:「配对页只有无序 55 页,反序 URL 301」;S06 `gen-pair-redirects.mjs`)规定:合盘页只按天干顺序建页,反序网址只做 301 跳转,不会有页面
- 按 TASK-22 的规则,「目标页存在」才出链。所以合盘上线后,这 90 条链接**会一直是灰的**
- 就算改成能点,站内链接指向 301 跳转也会浪费抓取、稀释权重

这个问题从 S07 批次一就存在(上一轮复核只核了十神关系和五合,没看网址顺序,漏掉了)。

### 2. 自配对页会让构建直接失败

每个日主页还有 1 条自配对链接(如 `geng-metal-and-geng-metal`),共 20 条。规格的 55 对 = 45 个不同天干组合 + 10 个自配对,自配对是规划内的页面。

但 `site/scripts/gen-pair-redirects.mjs` 第 64 行遇到两个相同天干就返回 `null`,随后抛错。实测:在临时 dist 里放一个 `en/compatibility/geng-metal-and-geng-metal.html`,脚本报 `slug 解析不出两个不同天干` 并退出——二期一生成自配对页,整个构建就会失败。

### 3. 正文里手写的 HTML 链接完全不受校验

上面 200 条合盘链接都是正文 Markdown 里手写的 HTML(`<ul class="rel">` 里的 `<a href>`)。现状:

- `tools/check_site_content.py` 第 473 行只解析 Markdown 链接语法 `[文字](/路径)`,HTML 链接不做死链、`future`、规划路由的任何检查
- 构建产物的死链扫描只能看到降级后还剩下的 `<a>`;不可达的链接已经被 `rehype-gray-links` 降成灰 span,也看不到
- `site/src/plugins/rehype-gray-links.mjs` 第 21–23 行把这写成了「已知盲区」,靠人工评审(`reviewedBy`)把关;但本轮的 90 条反序链接说明,人工评审看的是文案,不看网址

实测:把甲木页一条链接改成拼错的 `/en/compatibilty/jia-wod-and-yi-wood`,`check_site_content.py` PASS,`npm run build` 也通过,页面上就是一个永远灰着的条目。

### 4. `future` 的规划路由全集漏了站点固定页

`check_site_content.py` 第 555 行:

```python
planned_routes = planned_route_set(terms) | all_content_routes
```

没有并入 `KNOWN_STATIC_ROUTES`,而文件头说明(第 17 行)、规则注释(第 495 行)和报错文案(第 505 行)都说包含它。

实测:在已发布页里写 `[guides hub](/en/guides "future")` 或 `/en/today "future"`,两条都 FAIL,报「疑似笔误」——它们明明是规划中的固定页(指南分区、今日页都还没上线)。

### 5. 小问题:报错行号可能不准

`line_of()`(第 340 行)按子串找第一处出现。例如上面的测试里,`/en/guides` 先匹配到了第 71 行的 `/en/guides/day-master-strength`,而真正写错的链接在文件最后一行。

## 方案

### 1. 内容:90 条反序链接改成正序

- 18 个文件(除甲木外的 9 个日主 × 2 种语言)里的反序 `href`,按天干顺序(`STEM_ORDER`)改成「排前的天干在前」
- **只改 `href`**,名单的显示顺序和可见文案一个字不动,因此不需要用户重新过目(S07 过目的对象是文案);diff 里应当只有 `<a ` 这些行变化
- 不改 frontmatter 的 `updated`(这不是内容更新)
- 可以写一次性脚本做替换,但提交前逐文件核对 diff

### 2. `gen-pair-redirects.mjs` 接受自配对页

- `parsePair` 允许两个天干相同:自配对页的规范网址就是它自己
- **自配对不产出任何重定向规则**:它的「反序」和正序是同一个网址,产出规则就是自己跳到自己的死循环
- 解析不出天干、天干不在 `STEM_ORDER` 里,仍然照旧抛错
- 更新文件头注释(第 10–13 行「属同一对干(x-and-x)… → 直接抛错」)

### 3. 正文 HTML 链接与 Markdown 链接用同一条规则

`check_site_content.py` 同时解析正文里的 `<a ... href="/...">`,规则与 Markdown 链接完全相同:

- 目标可达 → 通过
- 目标不可达 → 必须显式声明 `title="future"`(与 Markdown 的 `"future"` 同一个标记,`rehype-gray-links` 已经会在可达时剥掉、降级时丢掉这个 title),并且目标必须在规划路由全集内,否则 FAIL
- 「≥ 8 条正文内链」的计数口径不变,仍只算 Markdown 链接;HTML 链接只做死链 / `future` / 规划路由 / 正序这几项校验
- 现有 200 条合盘链接(合盘分区未上线,全部不可达)补上 `title="future"`,和第 1 条一起改
- 改完后删掉 `rehype-gray-links.mjs` 第 21–23 行「已知盲区」那段,改写为现状

### 4. 规划路由全集补全

在 `planned_route_set()` / 第 555 行补两项:

- `KNOWN_STATIC_ROUTES`(修第 4 个问题,让代码与注释、报错文案一致)
- 合盘规划路由:55 对 × 2 种语言 = 110 条,只含**正序**(含 10 个自配对)
  - 天干 slug 取 terms.json `heavenlyStems` 各条 `path` 的末段(与 `gen-pair-redirects.mjs` 同法)
  - 天干顺序从 `site/src/lib/daymaster.mjs` 的 `STEM_ORDER` 解析(`site/tests/test_s06.py` 第 142 行已有同样做法),**不要**在 Python 里另写一份天干表;解析失败直接抛错

### 5. 新增「合盘链接必须正序」规则

正文里(Markdown 或 HTML)任何 `/{lang}/compatibility/{a}-and-{b}` 链接,若 `a` 排在 `b` 之后 → FAIL,报错里直接给出应写的正序网址,并注明原因(S11:只有无序 55 页,反序网址只做 301)。

### 6. 报错行号按链接语法定位

`line_of()` 改为按链接语法找位置(`](目标` 或 `href="目标"`);同一目标出现多处时全部列出。

### 7. 文档同步

- `site/CONTENT_GUIDE.md`:写明正文 HTML 链接的规则(同 Markdown,不可达须 `title="future"`)和合盘链接必须正序
- `CLAUDE.md`「官网内容守护栏」里描述 `future` 规划路由全集的那句,补上「∪ 合盘 55 对正序 × 双语」,并注明正文 HTML 链接同规则
- `docs/官网实现-slices/S11-程序化二批.md` 配对那一行补两点:
  - 55 对含 10 个自配对
  - 合盘页的路由必须能被 `site/src/data/reachability.mjs` 识别。若 S11 用 JSON 驱动的动态路由而不是内容文件,要同步登记;否则上线后全站合盘链接仍然是灰的

## 测试

- `site/tests/test_content_future.py` 增加:
  - F:`[x](/en/guides "future")`(固定页,在规划路由内)→ PASS
  - G:HTML 链接拼错且带 `title="future"`(如 `/en/compatibilty/jia-wod-and-yi-wood`)→ FAIL(不在规划路由内)
  - H:HTML 链接目标不可达、没写 `title="future"` → FAIL(死链)
  - I:反序合盘链接(Markdown 和 HTML 各一条)→ FAIL,报错里给出正序网址
  - J:正序合盘链接 + `future` → PASS;K:自配对 + `future` → PASS
  - 至少一个用例断言报错行号指向真正写错的那一行
- `site/tests/test_s06.py` 增加:自配对页 → 不抛错、不产出规则(`_redirects` 里没有自己跳自己);反序文件仍归一到正序;未知天干仍抛错
- 产物与源码断言:
  - 源码里反序合盘链接 0 条
  - `site/dist` 里没有残留的 `title="future"`
  - `_redirects` 生成段与改动前一致(当前没有合盘页,仍是 0 条)

## 验收

- `cd site && npm run build` 通过
- `python3 tools/check_site_content.py` PASS
- `python3 -I site/tests/test_content_future.py`、`python3 -I site/tests/test_s06.py` 全绿;`node --test site/tests/*.test.mjs` 全绿
- 前面背景里的 4 个实测场景复测:拼错的 HTML 链接、反序链接、自配对页、指向 `/en/guides` 的 `future`,结果都与本任务预期一致
- `CONTENT_GUIDE.md`、`CLAUDE.md`、`rehype-gray-links.mjs` 注释、S11 slice 文档已同步

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。「官网内容守护栏」「官网 SEO 守护栏」是强制项:
  - 动 `site/src/content/**` / `tools/check_site_content.py`,须过 `check_site_content.py` + `npm run build`
  - 动 `site/scripts/gen-pair-redirects.mjs`,须过 `npm run build` + `python3 -I site/tests/test_s06.py`
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播:`STEM_ORDER` 解析失败、天干 slug 对不上,一律直接抛错,不静默跳过
- 不得新增任何依赖
- 构建只用 `cd site && npm run build`

---

# 实施记录(2026-11-30,复核批二)

已全部实现并双 review 收敛(3 轮 6 修),commits `864e4cc` + `fbf2dc0`。

- **第 1 条**:一次性脚本(/tmp,不进仓)改 20 个日主页 md:90 条反序 href 按天干
  顺序改正序、200 条全部补 `title="future"`。diff 逐行核对:400 行变更 = 200 旧 +
  200 新、全部是 `<li><a>` 行,名单顺序与可见文案零变化,frontmatter `updated`
  未动;源码反序残留 0 条(程序化复核)。
- **第 2 条**:`parsePair` 接受自配对(a===b 合法)、自配对零重定向规则(自己跳
  自己 = 死循环);解析不出天干/未知天干仍抛错。双 review 补:**分区总览页
  index.html 显式豁免**(S11 上线后 index.html 与配对页同目录,此前会炸构建),
  test_s06 加用例锁定。
- **第 3 条**:正文手写 HTML `<a href>` 与 Markdown 链接同一条规则(死链 /
  future / 规划路由 / 合盘正序);**≥8 内链计数口径不变,仍只算 Markdown**(失败
  文案已标明口径,review 补)。rehype-gray-links「已知盲区」注释改写(盲区收窄到
  模板/组件锚点,dist 扫描兜底)。
- **第 4 条**:规划路由全集并入 KNOWN_STATIC_ROUTES + 合盘 55 对正序(45 组合 +
  10 自配对)× 双语;天干顺序从 daymaster.mjs STEM_ORDER 解析(与 gen-pair 同一
  事实源,不另写 Python 天干表),解析失败/两侧对不上 → exit 2(case L 锁定)。
- **第 5 条**:规则 3b——反序合盘链接 FAIL 并给出正序网址(注明 S11 只有正序页
  + 301 原因);draft 页同样生效。
- **第 6 条**:`line_of` 改按链接语法(`](url` / `href="url"`,边界断言防
  /en/guides 被 /en/guides/day-master-strength 前缀遮蔽),同一目标多处全列。
- **第 7 条**:CONTENT_GUIDE.md(HTML 同规则 + 正序约定)/ CLAUDE.md 官网内容
  守护栏(review 更正逐项归因:terms.json path 为 TASK-22 补,KNOWN_STATIC_ROUTES
  与合盘为 TASK-27 补)/ S11 slice 文档(55 对含 10 自配对;路由须被
  reachability.mjs 识别,否则上线后 200 条链接仍灰)同步。
- **测试**:test_content_future 6→12 用例(F–K + I2 行号断言 + L exit 2);
  test_s06 13→15;4 个背景实测场景复测全部符合预期(拼错 HTML 链接 FAIL /
  反序 FAIL / 自配对不炸 / future 固定页 PASS);dist 无残留 future 声明,
  _redirects 生成段仍 0 条。

显式遗留(非阻塞):check_file 10 个位置参数,后续加维度建议收敛为 context 对象;
compat_stem_slugs 集合不一致分支与 case L 共享同一条 exit-2 接线,未单独成测。
