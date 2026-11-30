# TASK-24 繁中页大写数字改用繁体字 + 简体字混入检查

> 2026-11-30 外评复核(对象:`3f71ce75`)。建议在 TASK-23 之后做:本任务的检查规则加在 TASK-23 新建的 `tools/check_site_glyphs.py` 里。

## 背景(复核发现)

- 繁中首页 `site/dist/zh-hant.html` 有 **6 处简体「叁」**,繁体应为「參」(大写数字三;另有异体「叄」,站内其他页面统一用「參」,本任务也用「參」)。源码位置:`site/src/pages/zh-hant/index.astro` 第 76、154、177、216、231、247 行;第 4 行注释写着「數字符號用繁體(壹貳叁肆伍)」,把「叁」误当成了繁体
- 繁体字体里没有「叁」,浏览器会退回同一套思源宋体的简体子集显示,所以视觉上看不出来,但对繁体读者是错字;同一页别处又写的是「參」,前后不一致
- 大写数字表在仓库里有 4 份各自维护的副本:`site/src/components/ArticleLayout.astro`(约第 118–120 行)、`FaqBlock.astro`(约第 3–14 行)、`KitchenSink.astro`(约第 131–134 行),以及首页的手写字面量——首页没有用到已有的对照表,才漏成简体
- 实测扫描全部繁中页面的可见文字:不在繁体字符集 Big5 里的字**只有这一个「叁」**,说明「繁中页出现非 Big5 字即报错」这条规则几乎没有误报,适合放进构建链

## 方案

1. 新建共享模块 `site/src/data/numerals.ts`(或 `.mjs`,以组件导入方便为准),导出 `numerals(lang)`:
   - en:`["壹","贰","叁","肆","伍","陆","柒","捌"]`(en 页走简体字体腿,保持现状)
   - zh-hant:`["壹","貳","參","肆","伍","陸","柒","捌"]`
2. `ArticleLayout.astro`、`FaqBlock.astro`、`KitchenSink.astro` 改为引用该模块,删除各自的副本
3. `site/src/pages/zh-hant/index.astro`:6 处「叁」改用共享表或直接写「參」;修正第 4 行注释
4. 在 `tools/check_site_glyphs.py`(TASK-23 新建)里加一条规则:zh-hant 页面**可见文字**(去掉 `<script>`、`<style>`、HTML 注释后的文本,加上 `title` / `alt` / `aria-label` 属性值)中,不能用 `ch.encode("big5")` 编码的汉字 → FAIL,列出「页面 → 字」
   - 白名单从空开始;确有必要的非 Big5 字(例如人名用字)才加入,并在白名单旁写明原因
   - 只用标准库

## 测试

- 在某个 zh-hant 页面正文临时加一个简体字(例如「这」)→ `npm run build` FAIL,输出点名该页面和该字;还原后 PASS
- 断言 `site/dist/zh-hant.html` 与 `site/dist/zh-hant/**` 中不再出现「叁」「贰」「陆」
- en 页面不受影响:`site/dist/en.html` 的大写数字仍是简体「贰」「叁」「陆」

## 验收

- `cd site && npm run build` 通过(含新规则)
- `grep -rl "叁" site/dist/zh-hant.html site/dist/zh-hant/` 无结果
- 各组件不再自带大写数字表:`grep -rn '"叁"' site/src/components site/src/pages` 无结果(数字表只存在于共享模块 `site/src/data/numerals.*`)
- 若新增了 CJK 字(「參」已在繁体字体内,预期无需重建),仍跑一次 `python3 tools/build_site_fonts.py --verify` 确认 PASS

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文(「官网内容守护栏」「官网 SEO 守护栏」为强制项)
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播;不得新增任何依赖

## 实施记录(2026-11-30)

- 共享表 `site/src/data/numerals.mjs`(+ .d.mts):组件副本三份
  (ArticleLayout / FaqBlock / KitchenSink)与页面字面量全部接入;任务书验收
  `grep '"叁"' site/src/components site/src/pages` 为零,因此 en 首页与 en/app
  的简体字面量也一并改经表取(dist 输出字节不变,en 腿仍简体)。
- zh-hant 首页 6 处「叁」→ `numerals("zh-hant")[2]`(參),第 4 行注释同步更正。
- check_site_glyphs.py 新增规则 5:zh-hant 页**可见文字**(剥 script/style/注释
  后**再剥全部标签**只留文本节点 + title/alt/aria-label 属性值,实体还原)的
  汉字必须可 `ch.encode("big5")`;白名单从空开始。可见面第一版漏剥标签时
  data-zh/data-q 属性里的简体被误判——机器面属性不是可见文字,已按文本节点
  口径修正(任务书勘查「全站唯一漏网是叁」在十神页上线前的树上成立;本分支
  十神页存在后,数据属性里的 杀/财 若按错误口径会假报,正确口径下为零)。
- 测试:zh-hant 页加简体(这/测试)→ build FAIL 点名页面与字,还原复绿;
  dist/zh-hant.html 与 dist/zh-hant/** 无 叁/贰/陆;en 腿保留简体
  (en.html 贰×6/叁×6,en/app.html 陆×1);zh-hant/app.html 陸×2;
  build_site_fonts --verify PASS(參已在 TC 字体,无需重建)。
