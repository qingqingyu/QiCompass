# TASK-28 官网小修合集:页脚五行逐项出链 / 孤页检查排除 nofollow 来源 / 大写数字全走共享表 / 缺字检查覆盖脚本 / TASK-23 记录更正

> 2026-11-30 外评复核(第五轮,对象:`main` `e0961b7a`)。优先级 P3,都不影响现在的读者。第 4 条和 TASK-26 改的是同一个文件(`tools/check_site_glyphs.py`),请在 TASK-26 之后做。

## 1. 页脚五行改为逐项判断

**现状**:`site/src/components/Footer.astro` 第 112 行,五行分两行显示(木 · 火 · 土 / 金 · 水),判断方式是 `row.every(...)`:一行里的元素要**全部**可达,这一行才出链。只发布「木」时,整行都灰,连木也没有链接。这与 TASK-22 定下的「逐页判断、发布一批开一批」原则不一致。

**改法**:

- 每个元素单独判断:可达就是 `<a>`,不可达就是灰 span
- 分隔符「 · 」照常保留,`<li>` 本身不再整行加 `not-launched`
- 维持 `<ul>` 下只有 `<li>` 子节点的结构

**测试**:临时放一篇已发布的木页,并打开 `fiveElements` 分区,然后构建。断言页脚第一行里木是 `<a>`、火和土是灰 span;测试结束后还原。可参照 `site/tests/test_launch.py` 临时改开关再还原的做法。

## 2. 孤页检查排除 nofollow 来源页

**现状**:`tools/check_site_seo.py` 规则 13 统计入链时,把全部 dist 页都算作来源。第 344–345 行注释的理由是「noindex 页被爬虫抓取后,其链接照样可被跟随」。但组件演示页 `kitchen-sink` 和 `404` 都是 `noindex, nofollow`,nofollow 的意思正是「不跟随本页链接」。

目前没有页面只靠它们撑着:实测每个可收录页至少还有 20 个正常来源页。所以这是口径问题,不是现有缺陷。

**改法**:

- `<meta name="robots">` 含 `nofollow` 的页面,不算入链来源
- 改正注释:noindex 但不带 nofollow 的页,链接仍会被跟随,继续算入链

**测试**:在 `site/tests/test_s06.py` 加负向夹具。复制 dist,让某个可收录页只剩一条来自 nofollow 页的入链 → FAIL 并点名该页;恢复后 PASS。

## 3. 大写数字编号全部走共享表

**现状**:TASK-24 新建了 `site/src/data/numerals.mjs`,但页面里只换掉了 en 与 zh-hant 字形不同的那几个字,其余仍是手写:

- `site/src/pages/zh-hant/app.astro` 第 13–20 行全部手写(壹貳參肆伍陸柒捌)
- `site/src/pages/zh-hant/index.astro` 手写「壹 / 貳 / 肆 / 伍」,只有「參」走了表
- `site/src/pages/en/index.astro` 手写「壹 / 肆 / 伍」

字都写对了,而且 TASK-24 的繁体检查能兜底,所以不影响读者。但「数字表只有一份」的目标只做了一半,首页当初漏成简体「叁」,正是因为页面没用表。

**改法**:页面和组件里所有用作编号的大写数字,一律写成 `numerals(lang)[i]`。

**验收**:

- 下面这条命令无结果(复核时命中 3 个文件 46 处:en/index 19、zh-hant/index 19、zh-hant/app 8):
  ```
  grep -rnE '(zh|n|char)[:=] ?"(壹|贰|貳|叁|參|肆|伍|陆|陸|柒|捌)"' site/src/pages site/src/components
  ```
- 改动前后 `site/dist` 的全部 HTML 逐字节一致(只换了数字的来源,渲染结果不应有任何变化)

## 4. 缺字检查也覆盖页面引用的脚本

**现状**:`tools/build_site_fonts.py` 的繁体部分会收录 zh-hant 页引用的 `dist/_astro/*.js` 里的汉字;但 `tools/check_site_glyphs.py` 只扫 HTML,不扫脚本。如果哪天前端脚本里新增了中文文案,而字体没重建,构建链拦不住。

**改法**:

- `check_site_glyphs.py` 收集 en 与 zh-hant 页面 `<script src="/_astro/*.js">` 引用的脚本,要求脚本里的 CJK ⊆ 简体 ∪ 繁体字体码位
- 用并集是因为同一个脚本同时被 en 与 zh-hant 页引用,例如 `Base` 脚本里的「閱讀完整條目」只在繁中页显示
- 页面引用的脚本文件不存在 → FAIL,与 `build_site_fonts.py` 同一态度
- 只用标准库

**测试**:往 dist 副本的某个脚本里写入一个字体里没有的字 → FAIL,并点名脚本和这个字。

## 5. TASK-23 实施记录更正

**现状**:TASK-23 的提交说明和 done.md 写的是「繁体字体超 400KB 预算是术语表全量主导」。复核实测(`site/public/fonts/coverage.json` × 繁中页产物):

- 繁体字体共 1554 个汉字码位,其中 1385 个是繁中页面正在用的
- 只来自术语表 / OG 图 / 品牌字的仅 162 个

所以超预算的主因是正文用字。繁中内容越多,字体还会继续变大。

**改法**:

- 实施时按同样方法重新测一次
- 在 `docs/tasks/TASK-23-site-font-tc-dist-scan-and-build-guard.done.md` 末尾追加「记录更正」小节,写明实测数字,并说明原记录的结论不准确
- 同一小节记一条**后续建议(本任务不实施)**:繁中内容继续增加后,可以考虑把繁体字体按 unicode-range 分片(常用字一片,其余按需加载),届时单独立项

## 验收(整体)

- `cd site && npm run build` 通过
- `python3 tools/check_site_content.py` PASS
- `python3 -I site/tests/test_s06.py`、`python3 -I site/tests/test_launch.py` 全绿;`node --test site/tests/*.test.mjs` 全绿
- 以上 5 项各自的测试 / 验收条件满足

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。「官网内容守护栏」「官网 SEO 守护栏」是强制项;动 `tools/check_site_seo.py` 须过 `npm run build` + `python3 -I site/tests/test_s06.py`
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播;不得新增任何依赖(`check_site_glyphs.py` 只用标准库)
- 构建只用 `cd site && npm run build`

---

# 实施记录(2026-11-30,复核批二)

已全部实现并双 review 收敛(2 轮 10 修),commits `491acfe` + `6af35a5`。

1. **页脚五行逐元素出链**:可达 `<a>` / 不可达灰 span,分隔符「 · 」归入其后元素
   的灰显状态(review 修:全灰行不裸留全亮分隔符)。test_launch 新增真实构建测试
   (WOOD_EN 木页夹具 + 翻 fiveElements):木 `<a>`、火/土灰 span、旧整行形态
   不回归、finally 还原复绿。**已知缺口(测试锁定)**:five-elements 集合无
   pages/ 路由,内容先行时页脚出链会被 seo checker 报内链 404——S11/S12 建路由
   后自然消除,测试断言 seo 失败恰好全部由 wood 404 构成。
2. **孤页来源排除 nofollow**:`is_nofollow`(robots meta 含 nofollow 不算入链
   来源;noindex 不带 nofollow 仍算);review 把 robots 正则提单源
   `robots_content()`(is_indexable / is_nofollow 不再各写一份)。test_s06 2b
   负向夹具:about 只剩 kitchen-sink 一条入链 → FAIL 点名。
3. **数字共享表**:46 处属性形态归零 + review 补漏「不玄 · 叁」纯文本插值形态
   (grep 对该形态是盲区,已改 `{N[2]}`);数字替换部分 dist 逐字节一致
   (构建比对 0 差异);zh-hant/app 章名表加长度守卫(失配构建期抛错)。
4. **缺字检查覆盖脚本**:check_site_glyphs 新增规则 6——en/zh-hant 页面引用的
   `/_astro/*.js` CJK ⊆ SC ∪ TC(并集:同一脚本两腿共用,按引用页语言分腿会让
   同一文件两套口径),引用文件缺失 FAIL;新增 test_glyphs_script_coverage.py
   (正向 / 缺字 FAIL 点名 / 缺文件 FAIL,3 用例;注入字「㐀」实测不在码位)。
5. **TASK-23 记录更正**:done.md 末尾追加「记录更正」小节。双 review 对数字做了
   三重复测(coverage.json × dist × 旧字体 cmap)后整段重写:is_cjk 口径
   1570 / 在用 1397(89.0%)/ 页外 173,纯汉字口径对照 1554 / 1385 / 169
   (与第五轮复核前两数精确吻合;其「162」系 1554−1385 的旧账笔误,一并更正);
   归因更正——TASK-23 字体重建是缩量(1630 → 1570)零新增,1554 与 1570 之差
   是口径差;论点「正文用字主导 ~89%」成立保留。unicode-range 分片为后续建议,
   本任务不实施。
