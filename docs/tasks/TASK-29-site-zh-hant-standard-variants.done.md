# TASK-29 繁中页「伙伴 / 合伙」改为台湾标准写法「夥伴 / 合夥」+ 繁中误写词表检查

> 2026-11-30 外评复核(第六轮,对象:`main` `09927be9`)。优先级 P2,建议官网上线(S08)前顺手做。

## 背景(复核发现)

第六轮复核了 TASK-26 ~ TASK-28,三项都通过。唯一遗留的是繁中用字。

### 1. 繁中内容写成了「伙伴」「合伙」,共 13 处

| 文件 | 伙伴 | 合伙 | 所在行 |
|---|---|---|---|
| `site/src/content/ten-gods/zh-hant/companion.md` | 3 | 5 | 18、22、27、48、50、61、71、84 |
| `site/src/content/ten-gods/zh-hant/indirect-wealth.md` | 1 | 1 | 91 |
| `site/src/content/ten-gods/zh-hant/rob-wealth.md` | 0 | 2 | 22、84 |
| `site/src/data/term-defs.json`(比肩的 `zhHant` 释义) | 1 | 0 | 40 |

- 台湾教育部标准字形是「夥伴」「合夥」。繁体里「伙」用于「伙食」「伙房」,用在「伙伴」「合伙」里是简体习惯写法
- App 的繁中 AI 模板用的是「夥伴」(如 `backend/app/ai/prompts/zh-hant/m0_structure_v12.md`),站点与 App 不一致
- 产物里只有 3 个繁中十神页含这两个词:可见文字 12 处(companion 8、indirect-wealth 2、rob-wealth 2),另有 3 处在页面的 FAQ 结构化数据(JSON-LD)里。比肩的繁中释义暂时没有页面弹出,所以 term-defs 那 1 处还没有出现在产物里

### 2. 现有检查拦不住

「伙」本身在 Big5 字符集里,TASK-24 的「繁中页不得出现非 Big5 汉字」检查对这类简体习惯写法无效。

### 3. 其他常见混用字已抽查,无需处理

复核时还抽查了 里 / 后 / 着 / 么 / 范 / 采 / 准 / 松 / 斗 / 卷 / 尽 / 发 / 历 / 胡 / 朴 / 吃 等常见的简繁混用字。繁中页上的用法都正确,例如「松柏木」「開卷」「吃飯」「先等一句准」(准 = 准許)。

## 用户决策(2026-11-30)

用户同意把「伙伴 / 合伙」统一改为「夥伴 / 合夥」:

- 只换字形、不改措辞,**不需要逐页重新过目**
- 各页 `reviewedBy` 保持不变;这条决策记在本任务里

## 方案

### 1. 替换 13 处

- 「伙伴」→「夥伴」、「合伙」→「合夥」,只动这两个词;diff 里应当只有这些字的变化
- 不改 frontmatter 的 `updated`:只换字形,不算内容更新

### 2. 加一条繁中误写词表检查

在 `tools/check_site_glyphs.py` 新增规则 7:繁中页可见文字里出现词表中的写法 → FAIL。

- 可见文字的范围与规则 5 相同:文本节点 + 可见属性(`data-zh` / `data-title` / `data-def` / `placeholder` / `title` / `alt` / `aria-label`)+ meta description / og:title / og:description 的 `content`;`data-q` 照旧排除
- 词表:`ZH_HANT_WORD_DENYLIST = {"伙伴": "夥伴", "合伙": "合夥"}`
  - 按**词**匹配,不按单字。「伙食」「伙房」在繁体里是对的,按单字会误报
  - 从这两个实际出现过的词开始;以后发现新的误写再加,每条注明来源(哪次复核、哪个页面)
- 报错写明:页面、命中的词、建议写法,以及前后各几个字的片段(方便作者在源文件里搜到)
- 只用标准库;同步更新文件头 docstring 的规则列表

### 3. 文档

在 `site/CONTENT_GUIDE.md` 写明:

- 繁中用字以台湾教育部标准字形为准(例:夥伴 / 合夥)
- 误写词表在 `tools/check_site_glyphs.py` 的 `ZH_HANT_WORD_DENYLIST`,发现新的误写就加进去

## 字体

「夥」已经在繁体字体里,预期**不需要重建字体**,改完跑 `python3 tools/build_site_fonts.py --verify` 确认 PASS 即可。

替换后「伙」不再有页面使用,留在字体里也无害,下次因为别的原因重建字体时会自然剔除,不需要为此单独重建。

## 测试

- `site/tests/test_glyphs_visible_attrs.py`(或新建测试文件)增加以下用例:
  - 繁中页正文写「伙伴」→ FAIL,点名页面、词和建议写法
  - 写在 `data-def` 里 → FAIL
  - 写在 `data-q` 里 → 不报
  - 「伙食」→ 不报(按词匹配,不误伤)
  - en 页出现「伙伴」→ 不报(规则只管繁中页)
- 产物断言:下面这条命令无结果
  ```
  grep -rn "伙伴\|合伙" site/dist/zh-hant.html site/dist/zh-hant/
  ```

## 验收

- `cd site && npm run build` 通过(含新规则 7)
- `python3 tools/check_site_content.py` PASS
- `python3 tools/build_site_fonts.py --verify` PASS
- 站点测试全绿:`node --test site/tests/*.test.mjs` 与各 `python3 -I site/tests/test_*.py`
- 改动前后产物对比:只有 companion / indirect-wealth / rob-wealth 三个繁中页有变化(可见文字 12 处 + FAQ 结构化数据 3 处),其余页面逐字节一致

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。「官网内容守护栏」是强制项:动 `site/src/content/**` 或 `site/src/data/term-defs.json`,须过 `check_site_content.py` + `npm run build`
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播;不得新增任何依赖
- 构建只用 `cd site && npm run build`:term-defs.json 的改动要靠 prebuild 钩子让渲染缓存失效

---

# 实施记录(2026-11-30,复核批三)

已全部实现,单 commit;无依赖新增(检查器纯标准库)。

1. **替换 13 处**:`companion.md`(伙伴 3 / 合伙 5)、`indirect-wealth.md`(各 1)、
   `rob-wealth.md`(合伙 2)、`term-defs.json` 比肩 zhHant(伙伴 1),sed 词级替换
   一次完成;frontmatter `updated` 未动。产物里原有的「合夥」(yi-wood、
   十神总览)本就正确,未触碰。
2. **规则 7**:`tools/check_site_glyphs.py` 新增 `ZH_HANT_WORD_DENYLIST`
   (伙伴→夥伴 / 合伙→合夥),与规则 5 同一可见面(visible 与 attr_text 分开
   查,避免两段拼接边界的假匹配);按词匹配,命中 FAIL 并给页面、词数、
   建议写法、前后 6 字片段。docstring 规则列表与 PASS 摘要行同步更新。
3. **文档**:`site/CONTENT_GUIDE.md` 新增「繁中用字」一节(台湾教育部标准字形 +
   词表位置与加词条流程)。
4. **测试**:新增 `site/tests/test_glyphs_zh_hant_words.py` 5 用例(正文 FAIL
   点名 / data-def FAIL / data-q 不报 / 「伙食」不报 / en 页不报)。en 用例在
   夹具里给 SC 码位补上「伙伴」二字(模拟 en 页真用这两个词、字体重建后的
   状态),排除规则 2 缺字抢跑,只隔离规则 7 作用域;断言用错误行特征词
   (含误写/应作),不用「误写」二字——PASS 摘要行含「繁中误写词表 N 词
   0 命中」会撞串(review 自修)。
5. **字体**:`build_site_fonts.py --verify` PASS(「夥」已在 TC 码位,零重建;
   TC 470.6 KB 超 400KB 预算为既有状态,见 TASK-23 记录)。

## 验收(全过)

- `cd site && npm run build` 全链绿(astro → sitemap → pair-redirects → seo
  → glyphs,规则 7 挂链:繁中误写词表 2 词 0 命中)
- `python3 tools/check_site_content.py` PASS(44 文件)
- `python3 tools/build_site_fonts.py --verify` PASS
- 站点测试全绿:node 37/37;test_content_future 12、test_glyphs_script_coverage 3、
  test_glyphs_visible_attrs 5、test_glyphs_zh_hant_words 5(新)、test_launch 7、
  test_s02 9、test_s06 15
- 产物 grep:`grep -rn "伙伴\|合伙" site/dist/zh-hant.html site/dist/zh-hant/` 无结果
- **产物逐字节对比**(新旧两次完整构建 diff -r):仅
  `zh-hant/ten-gods/{companion,indirect-wealth,rob-wealth}.html` 三页有变化,
  页内 diff 除 diff 头/分隔符外全部是字形替换行(companion 8 行、
  indirect-wealth 1 行、rob-wealth 3 行,可见文字 + FAQ JSON-LD 合计 12+3 处),
  其余 53 页逐字节一致
- 规则 7 真实负向验证:临时还原旧内容重建,构建链当场 FAIL 并逐页点名 13 处
  (companion 8 / indirect-wealth 1 / rob-wealth 2 + term-defs 未进产物)
