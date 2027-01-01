# QiCompass — KnowFate · 观命(产品名 KnowFate · 观命;内部工程名仍为 QiCompass)

AI 八字命理 iOS App：深度解析 / 合盘 / 每日运势 三模块。

## 关键文档

- `docs/ONBOARDING.md` — 新人导读(仓库地图 / 阅读路径 / 事实源表 / 多义词),第一天从这里开始
- `bazi-app-design-doc.md` — 主设计文档（架构 / API 契约 / SwiftData / prompt 模板 / Next Steps）
- `命理引擎设计决策.md` — 命理层决策（决策 1 喜忌 / 决策 2 神煞 / 决策 3 ChartSnapshot / 决策 3b Schema 演化 / 决策 4 AI 缓存 / 决策 1b 从格边界）
- `archive/` — 旧"玄机问道"卷轴方案归档（参考用，不复用）
- `DESIGN.md` — 视觉设计系统事实源(美学 / 色板 / 字体 / 间距 / iOS SwiftUI 落地计划)
- `USER_STORIES.md` — 用户故事 + 验收标准 + 旅程地图(review 依据)
- `i18n-implementation-plan.md` — i18n 战略与执行决策(2026-08-12,v1 中英)
- `i18n-zh-hant-plan.md` — 繁体 + App 内语言切换方案(2026-09-07,D1-D10 决策 + S1-S7 slice,修订 08-12 plan 两项;10-01 增补 D9 单一语言开关 + D10 切语言翻译原文)
- `docs/后端部署设计决策.md` — 后端生产部署方案(2026-09-30 草案,10-10 更新,12-13 增补 §3.1 应用内限流;D1-D6 已拍板 2026-11-15:Vultr 东京 2c2g / Docker Compose / knowfate.app / R2;**S1–S3 已落地(S3 剩厂商控制台月度上限),S4 的服务器 / 域名 / 证书 / 发版脚本已落地并于 2026-12-17 部署到生产 `api.knowfate.app`**(备份 cron 核对 / 恢复演练 / 服务器加固未做,见 §7),发版 = `backend/deploy.sh <user@host>`(默认部署目录即服务器实际目录 `/srv/qicompass/backend`),见 §5)
- `docs/服务端上下文与章节链设计决策.md` — 由服务端组装 prompt 上下文的设计决策(2026-12-03 D4 / D4a 拍板:**B1 服务端重算 + 组装**,D4b 409 让手机重生成;S1 组装器 `backend/app/context_assembler.py`、S2 `backend/app/api/interpret/server_context.py`、S3 iOS 切 birth、S4 拆旧路径(含 D5 `v1_` → `chapter_` 改名,2026-12-04)已落地——**birth 是唯一路径,context_token 机制整体删除**;S5 文档收口;实施记录见该文档 §6)
- `docs/design-ref/website/` + `docs/官网实现-slices/` — 官网 knowfate.app 设计稿与实现规格(2026-11-24;README.md 为规格事实源)+ 12 个实施 slice(一期内容站 S01-S08,二期排盘器 S09-S12)
- `docs/官网-上线操作手册.md` — 官网已上线(2026-12-18,`https://knowfate.app`;Cloudflare Pages 项目 `knowfate-site`,本机构建直传、不连 GitHub):现状 / **发版流程**(`cd site && npm run build` 后 `npx -y wrangler@3 pages deploy dist …`;本机必须用 `wrangler@3`,v4 在 Node v23.5 上崩)/ 报错处理 / 已知缺口(首页「今日」条不自动换日)/ 待做的 Search Console。官网改完要重新部署时照这里
- `docs/App改名KnowFate设计决策.md` + `docs/App改名-slices/` — App 改名 KnowFate · 观命(2026-11-24 拍板:中文名观命(繁 觀命;初定知命因同品类撞名放弃)/ 品牌印「观」(图标 2026-12-17 改为无字「混沌与清晰」,见 DESIGN.md)/ 内部标识全部不改;S01 名称商标核查为前置关卡,待用户 App Store Connect 实测)
- `docs/去AI味-合盘与问事-plan.md` — 合盘 + 问事去 AI 味(2026-12-21 拍板 D1–D9:S1 风格检测器 `backend/evalkit/checks/style.py` + 词表 `style_words.tsv`、S2 采样脚本 `evalkit/style_sample.py`、S4–S6 三语模板 `compatibility_*` v7 / `daily_ask` v4 已落地;**第三轮 2026-12-24:合盘三语 v9 整份重写 + 合盘 / 命书思考强度降到 low**——强度按模块声明在 `module_registry.py` 的 `effort`,只有 Anthropic 协议一路会发,S7 盲评不再是合入前提;**第五轮 2026-12-26:每日运势 v8 + 问事 v5,正文不写术语,思考强度也降到 low**)。改 `compatibility_*` / `daily_ask` 模板先看这份;**不想让正文出现的东西不要放进 prompt**(四柱、大运流年干支给了就会漏),章标题由 `compat_postprocess._tidy_chapters` 照模板复原

## 全局约束（继承 ~/.claude/CLAUDE.md）

- **Git commit 三段式**：每个 commit 必须含 Description body，覆盖 Why（动机）/ What（改了哪些函数/类/文件）/ Impact（设计影响）
- **错误显式传播**：不静默吞异常，该报错就报错，该向上抛就向上抛。禁止空 catch / 吞异常 / 用默认值掩盖失败
- **不擅自加依赖**：引入任何新库/框架/外部依赖前必须征得同意。提出时说明：引入理由 / 替代方案 / 不引入的代价

## 项目特定约束

### 统一检查入口（2026-12-02，TASK-30.3）

- **提交前跑 `python3 tools/check.py`**：按改动文件自动跑该跑的检查（默认对比 origin/main 的 merge-base + 工作区暂存/未暂存/未跟踪；`--all` 全量、`--list` 看映射、`--base <ref>` 指定基准；状态 PASS / FAIL / NOT-RUN / MANUAL，有 FAIL 或 NOT-RUN 退出码 1）。下面各条守护栏是它的执行依据，**改守护栏规则时要同步改 `tools/check.py` 的映射表**。两条纯流程规则不映射：构建只用 `npm run build`（已内嵌在 site-build 检查的执行方式里）；动 UI 前必读 `DESIGN.md`（无法自动判定）。MANUAL 项（evalkit 真实 run / Xcode 测试 / Swift 字面量字体重建）仍须人工做。**iOS 常量生成区**（D6，2026-12-04）：`BaziTerms.swift` / `EntitlementDTOs.swift` / `ModuleDefinitions.swift` 的 `// BEGIN GENERATED` 区由 `python3 tools/gen_swift_contracts.py` 从后端单一来源写回——改了后端术语表 / SKU 表 / 模块清单或链式字段后跑它写回；`tools/check.py` 的 `swift-contracts` 项（`--check` 无 diff）拦截手改生成区与忘记写回，区外一个字节不动。**导出产物一律「导出脚本 `--check`」形态挂进映射表**（程序化数据 `site-programmatic-data`、官网城市子集 `site-cities-data` 等）：改生成器 / 产物 / 输入表任一都重算比对，JSON 不手改。

### 八字计算必须确定性

- 同一输入永远同一输出（含 `calcRuleSnapshot` 规则快照）
- 所有排盘走后端 `lunar_python`，客户端不做历法计算
- `lunar_python` **强制 `setSect(1)`**（库默认 `sect=2` 早晚子时，与产品决策"默认 23:00 换日"冲突）
- 大运 `index=0` 的 `ganZhi=""` 是童限过渡，前端跳过，从 `index=1` 开始展示
- **出生时刻的 UTC 偏移只有服务端算**（D2，TASK-32.2 / 32.9）：首次排盘不带偏移（服务端按出生地 IANA 时区解析），实际用的偏移随排盘响应 `utc_offset_seconds` 返回；之后所有带出生信息的请求原样回传——解读 / 翻译的 `birth`、`birth_b` 与问事的 `birth` **必填**（缺 → 422，`test_utc_offset.py` 锁），合盘 `person_b` 可选。服务端给了偏移就不查 tzdata，同一张盘的 hash 与命盘不随 tzdata 修订而变。iOS 只回传不自己算（`ChartSnapshotStore.birthRequest` 是唯一来源）；「必填」的规则只有一份实现（`backend/app/core/tz_resolution.py::require_utc_offset`，`InterpretRequest` / `DailyAskRequest` / 改绑的 `RebindItem` 共用），改口径只改那一处
- **iOS 节气表是生成物**(2026-12-28):`ios/QiCompass/QiCompass/Shared/SolarTermTable.swift` 由 `tools/export_ios_solar_terms.py`(backend venv 的 lunar_python)整文件生成——引导流程日期弹层的「实时读出三柱」只查这张表 + 做公历日数差,**不是客户端排盘**(真正的四柱仍走后端);查表与交界判据在 `Features/DeepAnalysis/BirthPillarPreview.swift`(与后端口径的边界见其头注)。改范围 / 口径改脚本后重跑写回,`tools/check.py` 的 `ios-solar-terms` 项(`--check`,自带 749 个抽样日与 lunar_python 直排比对)拦手改生成物与忘记写回
- **节气边界按北京标准钟面**(2026-12-29,命理引擎设计决策.md 决策 5):`lunar_python` 的节气表是北京时间(固定 UTC+8),年柱 / 月柱 / 节气名 / 起运时长 / 时辰未知的年月探针一律用「真太阳时放到北京标准钟面」那份 EightChar(`backend/app/core/term_clock.py::term_clock` = 真太阳时组件 + (UTC+8 − 出生地标准偏移),标准偏移 = 实际偏移 − 夏令时偏移,夏令时偏移按 `birth_timezone` 查 tzdata——首次排盘与回传 `utc_offset_seconds` 两路同源才一致),日柱 / 时柱 / 命宫的时支仍用当地真太阳时钟面;出生地标准偏移为 UTC+8(中国,含 1986–1991 夏令时期间)两份相同、复用同一对象(结果一字不动),只有海外交节窗口内由错转对。**夏令时只扣一次**:真太阳时伪时刻 `adjusted` 挂的 tzinfo 含夏令时,对它直接 `beijing_clock()` 会再减 1 小时(交节后 1 小时内出生的人拿到交节前的柱);`beijing_clock()` 只给真实时刻用(钟表时间对照柱 / 流年)。`build_pillars(ec, ec_terms)` / `build_auxiliary_gong(ec, ec_terms)` 的拼装路径(年月柱十神 / 地势按当地日主重算,命宫身宫胎元按库算式重算)由 `backend/tests/test_term_clock.py` 对库输出锁死——改 lunar_python 版本或这两处算式必跑它。真太阳时修正、content_hash、calc_rule_snapshot 都不动,已落库存档不因此重算

### LLM 边界：只润色不判断

- **喜忌**：后端确定性规则引擎（扶抑法 + 调候法 + 从格检测 D3），LLM 只润色话术，**禁止**自行推断喜忌
- **格局**：MVP 砍掉，LLM 用"命局呈现××倾向"模糊叙事，**禁止**给出"正官格 / 偏印格"等硬分类结论
- **神煞**：20 个固定清单（11 吉 + 9 凶），《三命通会》单一来源，自写查表（库不给）
- **从格检测**：3-4 条 if 检测特征（专旺：日主同气 ≥6/8；从格：日主孤立 + 某行 ≥5/8），命中输出 `day_master_strength="special_pattern"`，喜忌留空，LLM 诚实告知

### prompt 一致性（2026-08-14 拍板；2026-12-04 D4 B1 S4 改单边）

- prompt 文本单一事实源在 backend 的三语模板文件 `backend/app/ai/prompts/{zh,zh-hant,en}/{module}_v{version}.md`（`app/ai/prompts.py` 只存 `PROMPT_VERSIONS` / `REQUIRED_FIELDS` 与渲染逻辑，无内联副本；目录规则见 `backend/app/ai/prompts/README.md`，版本历史见同目录 `CHANGELOG.md`），iOS 与 promo-site（`tmp/promo-site/`）都只是消费者。`tmp/` 整体 gitignore，只白名单放行 `tmp/promo-site/`、`tmp/app-store-launch/`、`tmp/social-seeding/` 三个目录（D3，2026-12-04；`tools/tests/test_check.py::test_tmp_gitignore_whitelist` 锁定），白名单内新建文件正常 `git add`，不必再 `-f`。**上下文字段只有一份实现**：backend `context_assembler.py`（iOS 自 S4 起不再组装 context，`PromptContextBuilder*.swift` 已删）；章节模块（M0–M7，注册表 `family="chapter"`）清单在 backend 与 iOS 各写一遍
- **iOS `ModuleDefinitions.swift` 的 `ModuleID` case 列表与 `requiredChainFields` 在生成区**（D6，2026-12-04）：由 `tools/gen_swift_contracts.py` 从 `module_registry.MODULES`（family `chapter`）+ `REQUIRED_FIELDS` 写回——**加 / 改章节模块只改后端，再跑 `python3 tools/gen_swift_contracts.py` 写回**（`dependencies` / `displayName` 等仍是手写）；`check_prompt_sync.py` 规则 ②③ 的 iOS 侧 = `--check` 无 diff
- **强制**：动了以下任一文件，必须跑 `python3 tools/check_prompt_sync.py` 且 PASS 才算完成——backend `app/ai/prompts.py`（REQUIRED_FIELDS / PROMPT_VERSIONS / 模板）、`app/module_registry.py`（模块属性单一声明处）、`app/context_assembler.py`（组装器输出键）、iOS `ModuleDefinitions.swift`、promo `context_builder.py` / `v1_chain.py`
- 校验内容：① 合盘 / 每日 REQUIRED ⊆ 组装器运行时输出键，并与 promo builder 输出键比对；② 章节模块 ID 集合 backend = iOS = promo；③ v1 链式字段 REQUIRED 减固定集 = iOS `requiredChainFields`；promo 缺失（CI 场景）自动 SKIP
- **去 AI 味风格采样（2026-12-21，人工步骤）**：改 `compatibility_free` / `compatibility_paid` / `daily_ask` 模板时，基线要在**动模板之前**用现行模板跑一轮（模板目录只留现役版本，改完就生成不出旧版 prompt），改后再跑一轮：`cd backend && python -m evalkit.style_sample --languages zh`（真实 API，花小钱；`--dry-run` 不调 AI），`--compare <基线> <新>` 看文风指标、`--blind <基线> <新>` 出盲评表（run 目录 `backend/evalkit/runs/style/<UTC>_<模块=版本串>`，gitignore；两个参数写目录名〔在当前 `runs/style/` 下找〕或路径都行）；两次 run 之间不要改 `style_words.tsv`（`meta.json` 不记词表版本，compare 察觉不到口径变化；要改就先重算旧 run 或重跑基线）；检测器 `evalkit/checks/style.py` 只是信号不是门禁，最终以用户盲评为准（`docs/去AI味-合盘与问事-plan.md`；`tools/check.py` 的 `style-sample-manual` 项只做提醒——它出现在你改完模板之后，那时还没有基线的话，用合并前的 main 跑）
- 不接 GitHub Actions（用户工作流本地优先，2026-08-14 决定），拦截靠本规则

### 城市数据库守护栏（2026-08-15，城市搜索 S06）

- **强制**：动了 `tools/build_city_db.py` / `tools/city-data/`（curated_aliases.tsv / golden_queries.json / countries_zh.tsv）/ `cities.sqlite` / iOS `CitySearchEngine.swift` 排序逻辑任一，必须全过才算完成：
  1. `python3 tools/build_city_db.py`（数据或脚本变更时重跑，产出 byte-identical）
  2. `python3 tools/check_city_db.py` PASS（结构 / manifest hash / 抽查）
  3. `python3 tools/check_golden_queries.py` PASS（全量条目 ≥80，XCTest 前的快速预检）
  4. iOS `GoldenQueriesTests` PASS（读同一份 golden_queries.json）
  5. 官网城市子集：`python3 -I tools/export_site_cities.py --check` PASS（统一入口 `site-cities-data`；城市库或 city-data 表变了要重跑导出写回 `site/src/data/{cities,site-countries}.json`。city-data 下的 `capitals.tsv` / `admin1_en.tsv` / `countries_zh_hant.tsv` 是静态表，只进这一项，不进 1–4；其中 `admin1_en.tsv` 同时打进 App，英文界面写行政区名用——不参与搜索排序，改了还要过 iOS `CityNameLanguageTests`）
- 搜索质量缺口修复路径：优先补 `curated_aliases.tsv` 回管线重建；**禁止**为单条 query 改排序公式特例（排序公式变更必须显式过全量 golden 表）

### Prompt 回归守护栏（2026-08-18，evalkit S06）

- **强制**：动了 `backend/app/ai/prompts/{zh,zh-hant,en}/m[0-7]_*.md`（M0-M7 模板文件）任一，或改变了 `render_prompt` 的渲染逻辑，必须 `cd backend && python -m evalkit.runner` 跑一轮且**无 regression**（退出码 0）才算完成
- 改模板必须同时 bump 对应 `PROMPT_VERSIONS`（老缓存自然失效，同时让 run 身份可辨认；evalkit 响应缓存按渲染后 prompt hash 失效，只重跑改动模块及下游）
- **模板目录只留现役版本**（D2，2026-12-04 拍板，`tools/check.py` 的 `template-current` 项拦截）：改模板一律 `git mv` 三语 `{module}_v{N}.md` → `_v{N+1}.md` 后改正文，不新建一份把旧的留在目录里；历史只在 `prompts/CHANGELOG.md` 与 git 历史里。旧版本的缓存行不会报错（解读按当前版本取键；链字段选行 / 翻译原文核验遇到旧版本上游行直接排除 → 409 重生成）
- 有 regression 的正确处理：`cd backend && ./eval.sh` 起 UI（127.0.0.1:8899）看退化清单逐条判断——真退化就改模板，判据误报就修 `evalkit/checks/`；**禁止**直接改 BASELINE 掩盖退化
- 首轮基线未定（真实跑 20 盘 × 8 模块 = 160 次调用 + L2 failure 全量人工复核 + S05 裁判校准，属真人步骤）；基线定了之后 `backend/evalkit/runs/BASELINE` 进 git
- **命书八章去 AI 味(2026-12-24)**:M0–M7 三语整份重写成「写给不懂命理的人的信」,2026-12-25 按实测再改一轮(先量后改,尺子 `evalkit/chapter_style.py`,`cd backend && python -m evalkit.chapter_style <旧 run> <新 run>` 不调 AI;旧 run 要在动模板之前跑好),依据、改法与数字见 `prompts/CHANGELOG.md` 共享一节,来由见 `docs/去AI味-合盘与问事-plan.md` 第四轮。以后改这八章守住四条(`tests/test_v1_prompt_render.py` 锁):**上游章节只把名字和依据传给下游 prompt,不传写给收信人的成句正文**(`prompts.condense_chain_fields`,新增链字段时在 `_CHAIN_PROMPT_KEYS` 登记要留的键;传了 DeepSeek 就照抄,写「别照抄」没用);八章开头(怎么写 / 不能写 / 格式)逐字相同,要改一起改;不加字数下限、不要求写场景;中文模板的字段说明里指收信的人只写「你」,写「他」或「读者」模型会照抄进正文。`cd backend && ./chapter_trial.sh [旧版提交] [盘数]`(真实 API)可以出 M1 / M2 新旧盲读表,小白(挑句由代码删)与编辑(先挑后改)都在 `evalkit/naive_reader.py`,只在测试时用,不进线上请求
- L3 裁判配置：`JUDGE_PROVIDER` / `JUDGE_MODEL` / `JUDGE_API_KEY`（默认回落 `AI_*`）；真实 run 默认开裁判，`--skip-judge` 跳过
- 不接 GitHub Actions（对齐 2026-08-14「本地优先」决定），拦截靠本规则
- 事实源：`docs/prompt评测机设计决策.md`（含实施偏差记录）+ `docs/prompt评测机-slices/`

### 三语模板/术语同步守护栏（2026-10-01，yuyan S2-S7）

- **强制**：动 `backend/app/ai/prompts.py` 或 bump 任何 `PROMPT_VERSIONS`（含 `translate`），新版本模板文件须 **zh / zh-hant / en 三语同步创建**——`backend/tests/test_i18n.py::TestZhHantTemplateFileParity` 锁定（漏一语 → zh-hant 用户版本切换后直接 FileNotFoundError → 500）
- **iOS `BaziTerms.swift` 的术语表在生成区**（D6，2026-12-04）：五行 / 十神 / 日主 / 纳音 / 十二长生 / 神煞 / 合盘枚举 / 干支 / 旺衰 chart 词汇由 `tools/gen_swift_contracts.py` 从后端表写回——**改词只在后端 `term_translations.py` 改，然后跑 `python3 tools/gen_swift_contracts.py` 写回**（条目上下的注释按条目保留，可手改；手写区——旺衰 UI 词汇 / `pillarPositions` / `xijiMethods` / `romanization`——仍人工维护：后端无表或只有键）。同一条 `check_term_sync.py` 规则 ① = `gen_swift_contracts.py --check` 无 diff
- **强制**：动 `backend/app/engine/term_translations.py` 的 zh-hant 表或 iOS `BaziTerms.swift` 的 zhHant 列任一，必须 `python3 tools/check_term_sync.py` PASS（backend 表经 chart_builder 依赖 pydantic；脚本经 `tools/backend_python.py` 自动切 backend venv——非 venv / 架构不符的解释器会自动重新执行，venv 缺失则显式报错）——① 组 = 生成区 `--check` 无 diff（**en/zh-hant 值三相等**由此保证：后端改词未写回、或手改了 iOS 生成区，都 FAIL），③ 组只比柱位键集合；zh-hant 术语用词以 iOS 人工校对稿为锚（信息不足→信息不足 是有意锁定，勿单侧改 資訊不足）
- 翻译端点 `POST /api/interpret/translate`（D10）：译后内容落**目标语言正常生成的缓存键**（`_prepare_prompt_and_key` 共享函数，双端点共用，禁止复制粘贴）；动 iOS 翻译链时 `TranslationFlowTests` 的「译后 M0 fingerprint 驱动 M1 请求」用例是键对齐的回归锚点
- 全仓语言来源唯一：iOS 只经 `AppLanguage.current` / `currentWire` 取语言（D9）；zh-hant 干支术语连写无空格（`_TERM_JOINERS`），en 拼音空格分隔——加语言时在 `_TERM_JOINERS` / `_UNKNOWN_HOUR_SUFFIXES` / `_match_language` 三处登记

### SKU→module 映射同步守护栏（2026-09-30，防漏单 review）

- **iOS `EntitlementDTOs.swift` 的 `AppleProductID` / `EntitlementModule` 常量在生成区**（D6，2026-12-04）：由 `tools/gen_swift_contracts.py` 从 backend `PRODUCT_MODULE_MAP` 写回（常量名由值派生：`deep_analysis.single` → `deepAnalysisSingle`）——**加 SKU 只改后端表，再跑 `python3 tools/gen_swift_contracts.py` 写回**，然后补 `PurchaseManager.swift` 的 switch / restore 集合与 `PaywallViewModel.swift` 配对（这三处手写）；`check_sku_sync.py` 规则 ⓪ = `--check` 无 diff
- **强制**：动了以下任一，必须 `python3 tools/check_sku_sync.py` 且 PASS 才算完成——backend `app/models/entitlement.py`（`PRODUCT_MODULE_MAP` / `ProductId` / `EntitlementModule`）、iOS `PurchaseManager.swift`（`module(forProductID:)` switch / restore `productIds` 集合）、`EntitlementDTOs.swift`（`AppleProductID` / `EntitlementModule` 常量）、`PaywallViewModel.swift`（`PaywallModule` 的 `productId` / `entitlementModule` 配对）
- 为什么拦：同一 SKU 双端 module 值不同 → 客户端 guard 放行 → 后端 403 `ENTITLEMENT_ERROR` → 客户端当终态 `finish()` 销毁已付款消耗型交易（不可逆资损）。加新 SKU 只加一边不致命（502 非终态 / 返 nil 跳过）但同样算漂移
- 规则 ①–⑤ 纯 stdlib 静态解析；规则 ⓪ 经 `gen_swift_contracts.py --check` 要 backend venv（venv 缺失时 `tools/check.py` 报 NOT-RUN、单独跑脚本则显式非零退出，都不静默 PASS；TASK-31.5）；不接 GitHub Actions，拦截靠本规则

### 官网内容守护栏(2026-11-25,官网 S02)

- **强制**：动了 `site/src/content/**`、`site/src/plugins/**`、`site/src/data/term-defs.json`、`site/src/data/launch.json`(上线开关)或 `tools/check_site_content.py` 任一，必须 `python3 tools/check_site_content.py` PASS（禁词 / frontmatter 长度与 reviewedBy / 内链 ≥8 且无死链 / 术语键取值;TASK-47 起独有正文检查也对 `zodiac-compatibility` 集合生效——名字遮盖另含地支与 `zodiac.json` 的生肖名(2026-12-22 TASK-46 × TASK-47 集成起三个目标集合同取这一份),正文里指向 `/{lang}/zodiac/compatibility/{a}-and-{b}` 的链接(两种语法)须按地支顺序正序且生肖名已知,frontmatter 的 animalA / animalB 须正序、slug = `{a}-and-{b}`）+ `cd site && npm run build` 通过才算完成
- **强制**(TASK-18,2026-11-27;开关语义 TASK-22 修订 2026-11-30):上线开关唯一事实源是 `site/src/data/launch.json`——翻开关只改该文件;**开关含义 =「该分区允许出链」**:出链判定统一走页面级可达 `isReachable`(`site/src/data/reachability.mjs` 单一数据层 = 分区已上线 ∧ 目标页存在;组件禁止再调 isLaunched 或写死灰显),发布一批内容页即可开对应分区、不必等整分区写完;**关分区前必须先把该分区已发布页改回 `published: false`**,否则 `check_site_seo.py` 的孤页检查(indexable 页必须有其他页面的站内入链,语言兄弟互指不算)拦截。匹配规则 TS/Python 两侧各有一份实现(`site/src/data/launch.mjs` matchSection × checker `is_launched`),改动须两侧同步并过 `node --test site/tests/launch.test.mjs` + `python3 -I site/tests/test_launch.py`(共读 `site/tests/fixtures/launch-cases.json` 锁 parity;规则:整路径或 `prefix+"/"` 才命中、最长前缀胜出、未登记恒上线);checker 的 `future` 豁免按「规划路由全集」(KNOWN_STATIC_ROUTES ∪ 内容路由含草稿 ∪ terms.json path × 双语 ∪ 合盘 55 对正序 slug × 双语 ∪ 生肖配对 78 对正序 slug × 双语;terms.json path 为 TASK-22 补,KNOWN_STATIC_ROUTES 与合盘为 TASK-27 补,生肖配对为 TASK-47 补)校验,**正文手写 HTML(`<a href>`)链接与 Markdown 链接同一条规则**(死链/future/规划路由/合盘正序,TASK-27;生肖配对正序,TASK-47),规划中的未写页面须以草稿文件声明,过 `python3 -I site/tests/test_content_future.py`
- **强制**：动了 `site/src/data/terms.json`（或 backend 术语表变更波及站点），必须重跑 `python3 tools/export_site_terms.py`（幂等,勿手改 JSON）且 `python3 tools/check_term_sync.py` PASS（脚本自动切 backend venv）——⑤ 组锁 terms.json ↔ backend 七组三相等 + branchRelations 直算一致
- **强制**：构建只用 `cd site && npm run build`（勿绕过 npm 直接调 astro build）——prebuild 钩子 `site/scripts/invalidate-render-cache.mjs` 按指纹失效 content-layer 渲染缓存，指纹输入 = 逐文件 SHA-256 的 `astro.config.mjs` / `src/content.config.ts` / `src/data/{terms,term-defs,launch}.json` / `src/data/launch.mjs` / `src/data/reachability.mjs` / `src/plugins/` / `src/lib/` 顶层的 `.mjs` / `.js`(按目录展开,非递归)，加上可达集的三样输入（每个内容 md 的(相对路径，是否已发布)、`src/pages/` 下的 `.astro` 列表、`SITE_PREVIEW_DRAFTS === "1"`；判定与枚举 import 自 `reachability.mjs`，TASK-38.2）——**不放内容全文 hash**（正文变了 Astro 自己按 digest 失效）；这组文件变更 Astro 自己不感知（失效判据只有内容 digest），绕过钩子 = build 全绿但 dist 静默复用旧 HTML（2026-11-25 实测；2026-12-15 另实测只改别的页发布状态 / 切预览构建同样滞灰，指纹计算由 `site/tests/render-cache.test.mjs` 锁）
- **合盘配对页 / 生肖程序化数据的检查映射**(TASK-37,2026-12-15;TASK-46.1 起第一项扩到 zodiac 类;TASK-47 起再扩到 zodiac-pairs 类):`tools/check.py` 的 `site-programmatic-data`(= `python3 tools/export_site_programmatic.py --check`,逐类重算比对:拦手改 `site/src/data/compat-pairs.json` 与改了 backend 十神 / 生克 / 合冲表或 `daymaster.mjs` 的 `STEM_ORDER` 后忘记重新导出;项名 2026-12-21 TASK-46.1 起由 `site-compat-data` 改来,并多导出一类 `site/src/data/zodiac.json`——生肖 12 条 + 1924–2043 生肖年份表 + 2026 / 2027 年份页数据,输入另含 `pillars.py` 的 `ZODIAC_NAME*` 生肖名表与 `branch_relations.py`;TASK-47 再多一类 `site/src/data/zodiac-pairs.json`——生肖配对 78 对的六合 / 三合 / 三会 / 六冲 / 相害 / 相刑 + 组五行 + 五行生克 + headline,输入同上三类)、`site-compat-unique`(= `site/tests/test_compat_unique.py`,独有正文检查的负向夹具)与 `site-zodiac-pair-unique`(= `site/tests/test_zodiac_pair_pages.py`,TASK-47:生肖配对页的独有正文 / 链接正序 / frontmatter 正序负向夹具);动了导出脚本 / `compat-pairs.json` / `zodiac.json` / `zodiac-pairs.json` / `pillars.py` / `compatibility.py` / `branch_relations.py` / `daymaster.mjs` / `terms.json` 任一,前者须 PASS。配对页与总览页 2026-12-16 已整类发布(用户抽审 6 页通过,112 页 `published: true` + `reviewedBy`,`launch.json` 的 `compatibility` 已开,`/compatibility` 分区 112 个网址);**以后新增 / 下架配对页的规则**:分区已开时,新增页直接改 `published: true` + `reviewedBy`、下架页直接改回 `published: false`,不碰开关;分区关着(首开或重开)时,开关与页面发布状态要在**同一次改动**里改(TASK-38.1 更正,原「先发页再开分区」写反了)——只发页不开分区会因孤页构建失败,要分两步只能先开分区(目标页还是草稿时不出链)再发页(渲染缓存指纹已含发布态,第二步不必手动删缓存);**关分区前必须先把该分区已发布页改回 `published: false`**(与上方「官网内容守护栏」同一条)
- **合盘配对页 / 生肖程序化数据的检查映射**(TASK-37,2026-12-15;TASK-46.1 起第一项扩到 zodiac 类):`tools/check.py` 的 `site-programmatic-data`(= `python3 tools/export_site_programmatic.py --check`,逐类重算比对:拦手改 `site/src/data/compat-pairs.json` 与改了 backend 十神 / 生克 / 合冲表或 `daymaster.mjs` 的 `STEM_ORDER` 后忘记重新导出;项名 2026-12-21 TASK-46.1 起由 `site-compat-data` 改来,并多导出一类 `site/src/data/zodiac.json`——生肖 12 条 + 1924–2043 生肖年份表 + 2026 / 2027 年份页数据,输入另含 `pillars.py` 的 `ZODIAC_NAME*` 生肖名表与 `branch_relations.py`)与 `site-compat-unique`(= `site/tests/test_compat_unique.py`,独有正文检查的负向夹具);动了导出脚本 / `compat-pairs.json` / `zodiac.json` / `pillars.py` / `compatibility.py` / `branch_relations.py` / `daymaster.mjs` / `terms.json` 任一,前者须 PASS。配对页与总览页 2026-12-16 已整类发布(用户抽审 6 页通过,112 页 `published: true` + `reviewedBy`,`launch.json` 的 `compatibility` 已开,`/compatibility` 分区 112 个网址);**以后新增 / 下架配对页的规则**:分区已开时,新增页直接改 `published: true` + `reviewedBy`、下架页直接改回 `published: false`,不碰开关;分区关着(首开或重开)时,开关与页面发布状态要在**同一次改动**里改(TASK-38.1 更正,原「先发页再开分区」写反了)——只发页不开分区会因孤页构建失败,要分两步只能先开分区(目标页还是草稿时不出链)再发页(渲染缓存指纹已含发布态,第二步不必手动删缓存);**关分区前必须先把该分区已发布页改回 `published: false`**(与上方「官网内容守护栏」同一条)
- **官网城市子集**(TASK-45.2,2026-12-21):`tools/export_site_cities.py` 从 `cities.sqlite` 导出 `site/src/data/cities.json`(人口 ≥ 15 万 ∪ 全部首都;首屏不加载,用户第一次点开城市框才 fetch)与 `site/src/data/site-countries.json`(国家英文名 / 繁体名,排盘器页静态 import 进页面数据岛——繁体国家名要在 HTML 里,字体子集才扫得到);`tools/check.py` 的 `site-cities-data`(= `python3 -I tools/export_site_cities.py --check`,纯标准库)拦手改 JSON 与改了城市库 / 四张静态表(`capitals.tsv` 首都 / `admin1_en.tsv` 一级行政区英文名 / `countries_zh_hant.tsv` 国家繁体名 / `countries_zh.tsv`)后忘记重导出。网页搜索逻辑在 `site/src/lib/city-search.mjs`(iOS `CitySearchEngine` 的 JS 复刻:前缀 > 包含 > 人口 > 汉字查询中国优先 > geoname_id,归一化同 `normalize_key`),`site/tests/city-search.test.mjs` 读同一份 `golden_queries.json` 锁两端排序(期望城市落在子集里的条目,网页第 1 名必须命中);繁中页列表显示英文城市名 + 繁体国家名(城市库没有繁体城市名,不为此引入简繁转换库),搜索可输入简体 / 繁体 / 拼音 / 英文
- **排盘器 / 日主查询页**(TASK-45.3 / 45.4,2026-12-21):`components/CalculatorPage.astro`(en / zh-hant 同一模板,静态文案在组件的 PAGE 表;结果区 / 错误态 / 城市列表的文案在 `lib/calculator-strings.mjs`,**构建期经页面数据岛 `strings` 下发、浏览器脚本从数据岛读**——字体子集只扫 HTML ∪ 页面直接 `<script src>` 引用的脚本,文案若留在 JS 里会落进两个入口 chunk 共享的 `city-autocomplete.*.js`(传递依赖,扫不到),只在错误文案里出现的字进不了繁体字体,2026-12-21 review 实测)+ `lib/calculator-view.mjs`(纯函数:表单 → 请求体、网址参数 ↔ 表单、响应 → HTML;`site/tests/calculator-view.test.mjs` 拿 `site/tests/fixtures/public-chart/*.json` 真实响应锁各态)+ `scripts/calculator.ts`(DOM 接线;两页共用件拆成三个模块:`scripts/city-autocomplete.ts` 城市 combobox、`scripts/public-chart.ts` `POST /api/public/chart` 的 fetch / 失败类型 / noindex 补 meta、`scripts/calc-form.ts` 字段错误 / 错误态 + 429 倒计时 / 带参回填)+ `styles/calculator.css`(只由这两页 import)。红线:浏览器端零历法计算(结果区每个事实都来自接口字段,连大运顺逆都不在浏览器推)、出生数据只在表单内存与网址参数里(不写 localStorage / cookie;出生地参数 `c` 写「城市, 一级行政区, 国家」三段——同名同国的城市靠一级行政区分开,`resolvePlaceText` 两段 / 三段都认;`exact` = 套上提示后叫这个名字的候选里没有**别的时区**的,不 exact(只写 London、Springfield)就不自动排、列表按原文搜出来让用户挑,同名同时区的别名键不算歧义)、fetch 只打 `POST {apiBaseUrl}/api/public/chart` 且出生信息只在 JSON 请求体里(422 的后端校验原文只进控制台,页面文案说人话)(端点基址 = `config.mjs` 的 `api.baseUrl`,构建期 `PUBLIC_API_BASE_URL` 可覆盖供本地走查,覆盖后的产物不部署);带参网址 `noindex,follow`(BaseHead 内联脚本 + 脚本 replaceState 后补的同一枚 meta),canonical 恒指干净网址;术语表 / 可达集 / 国家名在**查表数据岛** `<script type="application/vnd.knowfate.data+json" data-calc-data>`(`lib/calculator-data.mjs` 构建期拼,查表用的键——纳音 / 长生 / 十神 / 神煞的简体键——转义成 \\uXXXX:字体子集按 HTML 取字,键不该进字体;**类型必须是 vendor 类型而不是 `application/json`**:TASK-48 的 `tools/tc_font_slices.page_json_data_chars` 把每个 `application/json` 数据块的全部字符串值当成渲染面整包放进繁中唯一预载的第 0 片,查表岛一千多个汉字实测把第 0 片从 91 KB 撑到 249 KB;这些文案在页面上由系统无衬线渲染,只落尾片、从不被下载;**真正用 TC 字体渲染的运行时整句**(结果区 `.zh` 的真太阳时注记两句)另放一个小的 `application/json` 渲染面小岛 `data-calc-surface`——神煞 chip 在繁中页没有 `.zh`,不列),改了 terms.json / zodiac.json / site-countries.json 或 launch.json 开关后结果区的内链 / 灰显随构建变;城市数据首屏不加载(第一次点开城市框才 fetch cities.json);完整排盘器脚本(CalculatorPage chunk)只挂在排盘器页,日主查询脚本(day-master-finder,城市自动补全同一份)挂在日主查询页与 20 个日主页的右栏小工具(`DayMasterPage` 的 rail 槽,小工具不改所在页网址;独立页`/day-master-calculator` 由 `components/DayMasterCalculatorPage.astro` 渲染,`launch.json` 的 `dayMasterFinder` 分区 2026-12-21 已开,规划路由登记在 `tools/check_site_content.py` 的 `KNOWN_STATIC_ROUTES`),首页 / 其他知识页不加载任何一个(`site/tests/calculator_visual.py` 走查脚本锁,手动跑:本地后端 + `PUBLIC_API_BASE_URL` 构建,见脚本 docstring);页面数据岛 / 文案带进新字 → 按字体链重建(繁体腿 TASK-48 起按 unicode-range 分片,本分支合并后 19 片 = 第 0 片 + 18 片尾片:第 0 片 = 静态渲染面 ∪ 保险集 ∪ 渲染面小岛,2026-12-22 第二轮 review 后 304 码位 / 92,164 B(90.0 KiB;main 是 297 码位 / 91 KB),预算 120 KB;运行时真正用 TC 渲染的字 ⊆ 第 0 片由 `calculator-view.test.mjs` 静态锁 + `calculator_visual.py` 走查的 CDP 实测锁,改了结果区走 TC 的文案而没重建字体 → node 测试红)
- **faq 固定 id(TASK-39.1,2026-12-17)**:内容页每条 `faq` 带必填 `id`(页内锚点 `#faq-{id}`,结构化数据 `Question.url` 指向它;**已发布问答的 id 永不改**),新页跑 `python3 tools/add_faq_ids.py` 生成(繁中页按位置沿用英文页;`--check` 幂等检查);checker 规则 2b + `site/tests/test_faq_ids.py`(统一入口 `site-faq-ids` 项)锁格式 / 同页唯一 / 双胞胎一致与 TS·Python·mjs 四份口径相等;渲染唯一实现在 `site/src/lib/faq-anchor.mjs`,产物侧由 seo checker 规则 14 / 15 兜底;打开锚点即展开在 `site/src/scripts/enhance.ts`,Playwright 走查 `python3 site/tests/faq_anchor_visual.py`(手动)
- **生肖页三条检查(TASK-46.2 / 46.4,2026-12-21)**:`tools/check.py` 的 `site-zodiac-pages`(= `python3 -I site/tests/test_zodiac_pages.py`,负向夹具)锁 `tools/check_site_content.py` 的三条规则——① 规则 11「地支链接口径」:site/src 源码与 dist 产物里不得有 `/{lang}/zodiac/{拼音}` 链接(地支与生肖合一,`terms.json earthlyBranches.path` 挂动物名 `/{lang}/zodiac/{animal}`,与 `zodiac.json animals[].slug` 同一张 backend 表;拼音表由 en 译名推导,`tools/tests/test_export_site_terms.py` 锁两支导出逐支相等);② 规则 4c:`zodiac-year` 内容集的 `year / yearPillar / startsAt / endsAt / slug` 必须与 `zodiac.json yearPages[]` 一致(引擎导出不手填,页面层 `ZodiacYearPage` 同口径再拦一次);③ 独有正文的 `UNIQUE_BODY_COLLECTIONS` 加 `zodiac`(en ≥300 词 / zh-hant ≥500 汉字;名字遮盖表多 `earthlyBranches` 组与 zodiac.json 的生肖名 en / 小写 / zh / zhHant——只换生肖名的句子按模板剔除)。动了 checker / `site/src/content/{zodiac,zodiac-year}/**` / `zodiac.json` / `zodiac-pairs.json`(夹具走 checker 的完整 main(),同一次加载它)/ `terms.json` / 该测试任一都跑;`zodiac-year` 的网址是 `/{lang}/zodiac/{slug}`(与生肖页同一个动态路由 `pages/[lang]/zodiac/[slug].astro`),`reachability.mjs::contentRoute` 与 checker 的 `content_route()` 对它的特例两处不得分叉;TASK-47 的 `/zodiac/compatibility/…` 靠静态目录优先于 `[slug]`,内容集合里出现 `compatibility` 保留段路由层直接抛错
- 写作规范事实源:`site/CONTENT_GUIDE.md`(H2 章节约定 `## 壹|标题`、禁词清单、术语自动内链的匹配面);`published: true` 必须带 `reviewedBy`,缺审 = Astro 构建失败(非警告)
- 不接 GitHub Actions(本地优先),拦截靠本规则

### 官网 SEO 守护栏(2026-11-28,官网 S06)

- **强制**:动了 `tools/check_site_seo.py`、`site/scripts/gen-sitemap.mjs`、`site/scripts/gen-pair-redirects.mjs`、`site/scripts/gen-llms.mjs`(2026-12-17 TASK-39.4 起 `llms.txt` / `llms-full.txt` 构建时按 dist 可收录页生成,`site/public/llms.txt` 已删;分区名表在 `site/src/lib/sections.mjs`,TASK-39.5 的 Library 页描述共用同一份;2026-12-21 TASK-42 起 Library 页标题 / 首页描述也按已上线分区生成,模板在 `site/src/lib/site-copy.mjs`,`llms.txt` 的日主 / 十神 / 合盘配对按领域顺序排,规则在 `site/src/lib/section-order.mjs`,与 `gen-pair-redirects.mjs` 共用 `daymaster.mjs` 的 `stemSlugRanks`——`section-order.mjs` 与 `daymaster.mjs` 这两个 lib 文件同样在本守护栏与 `check.py` 的 `site-seo-tests` 映射里;`site-copy.mjs` 不进该映射,由 site-build 的 SEO checker(`site-copy.mjs` 镜像的就是它的规则 1 / 2)与 site-node-tests 的产物锁兜住)、`site/public/robots.txt`、`site/src/data/site.ts` 的 `OG_TYPES` 任一,必须 `cd site && npm run build` PASS(构建链末尾已自动挂 seo checker,见 `site/package.json`)+ `python3 -I site/tests/test_s06.py` 全绿(负向夹具:重复 title / hreflang 语言映射错位 / 幽灵重定向目标 / og:image 语言腿 / OG 枚举双源漂移 / 未知天干抛错 / 孤页 / 重复 id · 问答缺锚点 · Question.url 指错 · 缺 in-short / llms 死链 · 非规范网址 · 锚点不存在 · 列 noindex 页 · 漏列可收录页 / gen-llms 确定性、各条报错路径、零分区简介句、认不出的 slug · llms 条目顺序)才算完成
- **强制**:OG 图与站点字体是连体产物——动 `tools/build_site_og.py`(文案/版式/字体栈)或 OG 用字波及字集时,必须按序:`python3 tools/build_site_fonts.py`(TC 硬性集含 `og_image_chars()`)→ `python3 tools/build_site_og.py`(重渲染,含排版探针:标题折行/与副题间距 <12px 即抛)→ `python3 tools/build_site_og.py --check`(manifest 三向哈希 script/fonts/pngs + woff2 cmap 覆盖);跳步 = --check 按漂移源点名。**注释不入字集**(TASK-23,2026-11-30):字体两条腿都按构建产物取字(TC 腿同 SC 腿口径,HTML 注释两侧都剥、zh-hant 页引用的 `_astro/*.js` 并入 TC),中文注释(JS/CSS/frontmatter/模板)不再影响字体;`build_site_fonts.py` 重建时写出 `site/public/fonts/coverage.json`(每字体 sha256 + 码位清单;繁体尾片另带 `slice` / `unicodeRange`)与生成物 `site/src/styles/tc-font-faces.generated.css`(繁体各片的 `@font-face`,`Base.astro` import、随主样式表加载;约 12KB 的 unicode-range 清单也在里面——连续码位带 / media=print 异步表 / load 后注入三种写法实测都没有可测收益,各带竞态或不稳定,见 TASK-48 实施记录;**勿手改**——`--verify` 逐字节校验它与清单同步),构建链末尾的 `tools/check_site_glyphs.py`(**纯标准库**,部署环境可跑)按清单核对 sha256 并拦截页面缺字(en ⊆ SC;zh-hant ⊆ TC ∪ SC;404 跳过),并核对繁体分片三方一致(清单 ↔ dist 字体 ↔ dist CSS 的 `unicode-range` 逐码位、片间不相交、繁中页只预载第 0 片);subsetter 码位按排序喂入(集合序随 PYTHONHASHSEED 漂移会破 byte-identical)。**繁体腿按 unicode-range 拆片(TASK-48,2026-12-21)**:TC 字体在页面上只渲染点缀元素(品牌字 / 朱印 / 大写数字 / 日主字 / 竖排题签……正文走系统无衬线,规格 §6),第 0 片 = 这份**实际渲染面**(`tools/tc_font_slices.py` 按 dist 的 CSS + DOM 静态推出,漏判只是多拉一片尾片、断不了字)+ 保险集(品牌字 / 日期变字 / 十二时辰生肖 / zh-hant 脚本 CJK),约 90 KB、唯一预载;尾片(每片 ≤ 100 码位)只在页面上真的用 TC 渲染到其中的字时才下载;预算按片计(第 0 片 ≤ 120 KB、尾片 ≤ 100 KB,超了只警告);**第 0 片的 `@font-face` 不带 `unicode-range`、尾片带且精确列举本片码位**(Chrome 对首面带 range 的 family 改取下一个 family 的行高度量,带了 range 行盒就变;曾试过把尾片声明成连续码位带以省体积,实测第 0 片下载期间 Blink 按区间把 17 片尾片全取走,否决);渲染缓存指纹不含字体 / 生成的 CSS(它们在布局层,不进 content-layer 缓存);给 `.zh` / `.vtext` / `.seal` 等加新的 TC 字体选择器或改点缀文案 → 重跑字体构建(第 0 片随渲染面变,`--verify` 会报第 0 片缺字);实际渲染面的浏览器复核 `python3 site/tests/tc_font_surface_browser.py`(Playwright,手动,改样式后跑)
- **强制**:`backend/app/engine/term_translations.py` 的**全部** CJK(含注释)同时在站点 TC 腿硬性集(`build_site_fonts.py::scan_hard_chars`)与 iOS 宋体硬性集(`build_songti_fonts.py`)里——改它之后 `python3 tools/build_site_fonts.py --verify` 与 `python3 tools/build_songti_fonts.py --verify` 须 PASS;新字须按上面的字体链重建(`tools/check.py` 的 site-og-fonts / songti 两项按改动文件自动跑;TASK-30.10 实测一条注释里的新字即 FAIL)
- sitemap/pair 重定向以 dist 产物为单一事实源(构建后扫),页面 canonical/hreflang/noindex 变更靠重跑 build 链生效,不手改产物

### 引擎规则版本 × 合盘 prompt 版本联动守护栏(2026-10-07,第九轮外评)

- **强制**:bump `backend/app/models/compatibility.py::COMPATIBILITY_RULE_VERSION` 时,必须同一次变更里同步做三件事,缺一不可:
  1. iOS `CompatibilitySnapshotStore.expectedEngineRuleVersion` 同步 bump(既有纪律,见该文件注释)——快照重算判定用
  2. `compatibility_free` / `compatibility_paid` 的 `PROMPT_VERSIONS` 各 +1(zh/zh-hant/en 三语模板文件同步创建,跑 `tools/check_prompt_sync.py` PASS)——**旧标签生成的既有解读失效**:客户端 24h 缓存键含 prompt_version,bump 后老缓存自然 miss,重开走引擎规则门内重生成;不 bump 则规则重算后旧解读继续命中缓存,与新评估卡同屏错配 24h+(第八轮遗留「解读缓存键加规则版本」的拍板结论:**走 prompt 版本联动,不改缓存键**——不动 entitlement 键、无 SwiftData 迁移)
  3. `cd backend && python -m evalkit.runner` 无 regression(改模板的既有护栏)
- 门(生成侧)与 prompt 版本(展示侧)互补不可互替:prompt bump 盖不住「重算在飞窗口」的生成侧毒化(旧标签照样能写进新版本键的缓存),`engineRuleBecameFresh` 门保留
- 「hash 掺规则版本」方案已两轮驳回(entitlement/缓存键孤儿化,见 `backend/app/engine/compatibility.py::compute_compatibility_hash` 注释)

### 服务端组装 · hash 即绑定守护栏（2026-12-04，D4 B1 S4 收口；取代 2026-10-07 的 context_token 守护栏）

- **背景**：context_token 是「客户端组装 context」时代的防伪配套（买一次盘给任意命盘生成付费内容 / 伪造原文投毒共享缓存键）。D4 B1 起客户端只发出生信息，服务端重算命盘并核对 `content_hash`——**hash 即绑定**，签发 / 验签 / 重签 / 双轨开关整体删除（`context_binding.py`、`translate_chain.py`、`CONTEXT_ASSEMBLY_MODE`、iOS 重签机制与 token 字段）
- **强制**：动了以下任一，必须 `python3 tools/check.py` 的 `context-assembly` 项全绿才算完成（= `tests/test_context_assembler.py` + `tests/test_interpret_server_context.py` + `tests/test_translate_birth_chain.py` 链翻译真实流程 + `tests/test_prompt_parity_online_evalkit.py` 线上=评测机 parity）——backend `app/context_assembler.py`、`app/api/interpret/`（路由包；birth 路径的链字段选行与翻译源链重建在 `server_context.py`）、`app/api/{bazi,compatibility,daily_fortune,daily_ask,public_chart}.py`（排盘 / 合盘 / 每日端点与官网公开排盘 `POST /api/public/chart` 只跑确定性引擎、不再对账 token——伪 chart_payload 只骗到自己的定性卡片，付费解读一律从出生信息重算）、`app/module_registry.py`、`app/models/interpret.py`（`birth_shape_check`）、`backend/tests/fixtures/prompt_snapshots/**`（合盘 / 每日 prompt 字节锚；D6 起取代已删的手写 iOS 镜像——改合盘模板或合盘 prompt 组装后，用 `python3 tools/regen_prompt_snapshots.py [zh zh-hant en]` 按 `test_context_assembler.py` 里 `_pinned_now` 的同一固定 now 重新生成 `compat_*` 六个快照，并核对 diff 只有模板文字行；`daily_*` 快照不在该脚本范围，需要更新时按同一 `_pinned_now` 手工渲染，别指望跑脚本）
- **硬约束，均有测试锁**：①客户端发什么都进不了 prompt——hash 不符 422；链字段只取**目标语言**同 content_hash 的缓存行，非 M0 上游行须是**现役 prompt 版本**且能由「已核验上游字段 + 盘」按现役模板重渲染对键（旧版本行 / 注入键上的行不被选中）；上游行**产出不全**（缺本次走查需要的链字段——v1 输出契约只保证「JSON 对象」，拦不住缺 key）或字段超 `validate_context` 长度上限的，**整行**剪枝 → 409 重生成（不放行成 422，422 不是「让手机重生成」的信号）；②合盘 / 每日 prompt 与 `tests/fixtures/prompt_snapshots/` 逐字节相同（三语；`test_compat_prompt_bytes_equal_snapshot` / `test_daily_prompt_bytes_equal_snapshot`，快照在固定 now 下生成——合盘 prompt 含流年同步表、随真实年份变化）；章节 prompt 与评测机渲染逐字节相同（`tests/test_prompt_parity_online_evalkit.py`；D6 起命盘 JSON 只剩 `chapter_chart_json` 一份实现，链字段同一条 `canonical_chain_value`，违约按线上 503 记 error）；③翻译原文防伪 = 按**源语言**重建源链后做完整源键精确核验（prompt_hash / parent_hash / user_input_hash 三维全比）——M0 译文的结构指纹是译后文本，源链的根从源语言 M0 行枚举（`_source_chain_fingerprints`，新→旧、封顶 `_MAX_SOURCE_ROOTS=16` 并留痕——防「反复重生成 M0 攒根 → 每次翻译把全部根各重建一遍」的 CPU 放大），请求回传的目标语言指纹只用于目标侧组装；注入键上的行 / M4-M5 换输入生成的行都译不进真实链
- **hash 金样本与部署前自检**：`backend/app/hash_selfcheck.py`，对 14 个时区历史敏感的出生输入重算 `content_hash`，由 backend-tests 覆盖（不新增 check.py 映射）；只在发版步骤里于新镜像跑 `python -m app.hash_selfcheck`，退出码非 0 不上线（TASK-31.2 / D3，步骤见 `docs/后端部署设计决策.md` §5）；同一阶段（hash 自检之后、`up -d` 之前）2026-12-20 起再跑 `python -m app.ai_selfcheck`——用服务器 `.env` 对每一路文本 AI（默认路由 + `AI_ROUTE_N`）各发一个最小请求，任何一路鉴权不过就不上线（起因：12-19 服务器 z.ai key 是旧的，合盘 / 每日 / 问事全 503 三天没人发现；演练模式跳过，仅供应商临时故障可 `AI_SELFCHECK_SKIP=1`）。改两个 AI client 的报错分支（HTTP 出错与拿到响应后的形状 / 截断判定）时同步维护 `AIProviderError.provider_status`（自检按它给人话提示，并要求「回复不完整」同时带 2xx 状态码才通过、3xx 重定向单独提示）。现行 hash 为 v3（TASK-40.1，2026-12-17；v2=TASK-32.3 / D1，2026-12-13）：墙钟时间精确到分钟 + IANA 时区名 + UTC 偏移（秒）+ 性别 + 经度 + 子时规则，一个 hash 只对应一张盘（含「当前时柱」：按出生地时区换算，只改时区名也算新盘）；时辰已知时出生时间的秒必须为 0（否则 422）。金样本是 hash v3 的值；改 hash 公式或引擎排盘规则时有意重算并在 `hash_selfcheck.py` 记一笔
- **409 STALE_SOURCE = 让手机重生成**（D4b）：目标语言上游行缺失、中段换模型重生的变体分叉（每级只取最新合规行，不回溯——旧客户端路径的链回溯与渲染预算已随路径退役）、chart 逐年漂移后旧链行对不上键，都 409；iOS 上游章从 M0 重起链（每条用户发起的链一次，回炉章本地不扣次）
- 合盘 `city` 展示串 iOS 侧是「半球词 + `%.2f` 经度」且随语言本地化，服务端在产地选词（`_city_display`），`translate_context` 对 city 不翻译；付费版未来三年那几行同口径（`_format_synced_fortune`，直接写「你顺，小林费力」，不带大运流年干支）；时辰未知盘（含日柱歧义盘）不可用于合盘（422）；每日端点 `daily_fortune` 与问事 `daily_ask` 都从出生信息重算（`daily_context` 同一份）
- 免费滥用护栏不变：context 字段长度上限（`validate_context`，默认 4096/chart 64KB/总量 128KB）+ 免费 / 付费 module 真烧 LLM 的服务端每日计数（登录按 user_id 匿名按 IP，缓存命中不计）；存量用合成 hash 的行为测试经 `tests/fixtures/legacy_birth.py` 垫片改写成 birth 形态过 schema（仅测试环境）
- 合盘 `name_a` / `name_b` 后端 schema `max_length=40`（防线），iOS 输入框限 20 字 + 落库 / 发送前截断（`CompatibilityViewModel.clampedPartnerAlias`，2026-12-05 拍板；2026-12-10 TASK-31.6 起截断同时满足后端的码位上限——后端 `max_length` 按码位计、`String.prefix` 按字符计，共用 `String.clampedForServer(maxCharacters:maxScalars:)`，问事输入同口径）；服务端重算 hash 与 `content_hash` 不符 → `BIRTH_HASH_MISMATCH`（422），iOS 走「重新排盘」出口，其余 `INVALID_INPUT` → 终态 `.rejected`（不显示重试）；章节生成侧校验下游消费的链字段（`_validate_chain_fields`，缺 / 空 / 超长 → 503；退当天次数，受每日退款上限约束）；**第伍、陆章（M4 / M5）2026-12-30 起不再向用户提问**：请求不带年龄 / 身体状况 / 资产 / 风险偏好，旧包发来的由 schema 忽略，`user_input_hash` 列只为清旧行保留

### 应用内限流守护栏(2026-12-13,TASK-32.6,D4)

- 限流是路由依赖:依赖在 `backend/app/api/rate_limit.py`(`rate_limit_strict` / `rate_limit_lenient` / `rate_limit_public`),桶在 `backend/app/core/rate_limit.py`,只用标准库;超限 429 `RATE_LIMITED` 带 `Retry-After`
- **强制**:动了 `backend/app/api/rate_limit.py`、`backend/app/core/rate_limit.py`、`backend/app/core/client_ip.py`,或给任何路由挂 / 摘限流,必须 `python3 tools/check.py` 的 backend-tests 命中项 PASS,并核对 `docs/后端部署设计决策.md` §3.1 的挂载清单与 `backend/tests/test_rate_limit.py` 的 `RATE_LIMITED_ROUTES` / `UNTHROTTLED_ROUTES` 三处一致(目前八条:排盘 / 合盘 / 每日宽松,问事 / 解读 / 翻译 / 改绑严格,官网公开排盘 `POST /api/public/chart` 用独立桶 `rate_limit_public`——按 IP、不鉴权、永不 401,不挤占 App 的额度,TASK-45.1;登录、同步、兑换、webhook、健康检查、图片接口不挂)
- 依赖怎么选:本就解析 JWT 的路由用 strict(与端点共用同一次 `get_current_user_id`,坏 token 照旧 401);此前不鉴权的路由用 lenient(验不过按匿名 IP 桶计,**不得新增 401**——存量 iOS 带着 token 过期的请求要照常排盘);要按项数扣就包一层依赖再挂(改绑的 `_rebind_rate_limit`),**不得直接挂 `Depends(require_rate_limit)`**——FastAPI 会把 `cost` / `current_user_id` 当 query 参数,客户端可自行挑桶(`test_limiter_is_never_mounted_directly_as_a_dependency` 拦)
- 键的口径只有一份实现:IP 归一化 `core/client_ip.normalize_client_ip`(额度与限流共用,不各写一份);Bearer 拆法 `auth/dependencies.bearer_token`(可选登录与宽松依赖共用);匿名键是带密钥摘要,日志只记前 12 位
- 限流不得改变每日额度的计数 / 扣费 / 退款 / peek;`RATE_LIMITED` 与 `QUOTA_EXCEEDED` 是两个错误码,只有前者带 `Retry-After`
- 七个 `RATE_LIMIT_*` 必须是正整数、三个桶的容量都 ≥ 10(App 两个桶是改绑按项数扣;公开桶是任务书 45.1 的同口径下限,在 `config.py` 单独校验),否则启动失败;`backend/conftest.py` 把六个阈值设成 1e8,限流自己的测试用注入时钟的小容量实例,teardown 必须还原 `app.state` 上的三个限流器与日志节流表
- 已知边界(不修,记在部署文档 §3.1):请求体在限流之前解析,JSON 解析不出的请求到不了限流(422,约 0.6 ms,不排盘)

### SwiftData

- 最低 iOS 17.2（17.0/17.1 SwiftData `@Relationship` 有 crash）
- `IPHONEOS_DEPLOYMENT_TARGET = 17.2`
- **ChartSnapshot 用 D1 设计**：`contentHash`（按出生信息算，**不含** schema_version）+ `schemaVersion` 独立字段 + `payload` JSON Data 承载易变结构（pillars/十神/纳音/神煞/喜忌/luck_pillars）
- **不用** VersionedSchema / SchemaMigrationPlan（D1 减轻依赖，演化靠 JSON payload + lazy 重算）
- **`UserSnapshotLink` 只代表用户自己的盘**（TASK-49，2026-12-31）；正在看的别人的盘是本机记录（`ViewedChartPersistence`，UserDefaults），取当前盘一律走 `CurrentChartResolver`——**绝不给别人的盘建 link**（合盘取最新 link 当「我」、`SyncManager.push()` 按 link 上云、`runCalculation` 会删上一条最新 link）

### AI 解读缓存（D2）

- 客户端 SwiftData `InterpretationCache` + 后端 SQLite 两级缓存
- 缓存键：`(content_hash, module, prompt_version)`，每日运势多一维 `target_date`
- prompt 改 → `prompt_version +1` → 老缓存自然失效（desired behavior）
- singleflight 已实现（`backend/app/ai/singleflight.py`，同 key 并发只烧一次 LLM）；**不做** Redis（v2 再说）

### 后端

- FastAPI + `lunar_python`（同步 CPU-bound 库，用 `anyio.to_thread.run_sync()` 或 `starlette.concurrency.run_in_threadpool` 包，避免阻塞 event loop）
- 排盘调用 + AI 解读调用都走后端，API key 不进客户端

### 测试策略

- **对盘 ground truth**：`6tail/lunar-python` 仓库 `test/` 目录 22 个测试文件（含 `LunarTest.py` 完整 `toFullString` 断言）作为主数据源
- 辅以问真八字 App 抽样 5-10 个真实命盘做行业标杆对标
- 三层对盘验证：封装层 / 库层 / 行业层

## 不做的事（v1 范围外，明确砍掉）

- 六爻 / 灵签 / 卷轴命运地图（旧"玄机问道"方案已归档到 `archive/`）
- 格局判定规则引擎（延后立项，等付费用户反馈）
- 紫微斗数 / 流月流年深度运势 / 命盘导出图片（v2+;合盘分享卡按 2026-12-14 情人节 D4 提前到 v1——2026-12-19 改为合盘页同款版式且**四柱上卡**(用户拍板,修订原「不含四柱 / 生肖 / 地支」),仍不含出生日期 / 时辰 / 地点与分数,见 DESIGN.md 当日决策行;其他导出仍是 v2+）。注:账号系统 + 云同步与三语国际化**已实现**（`backend/app/auth/`、`backend/app/sync/`、三语模板）,不再是"不做"
- 多人命盘管理 UI（v1 通过 `UserSnapshotLink` 数据层支持多 snapshot，UI 进 v2）
- Background Tasks 预生成每日运势（iOS 不可靠，改用按需生成 + 24h 缓存）

## 当前阶段(2026-12)

- 前后端功能全量:三模块(深度 / 合盘 / 每日)+ 今日页问事窗 + 匿名购买 / 恢复 + Sign in with Apple / Google 账号 + 云同步 + 三语(zh / zh-hant / en)。基线:backend pytest 1875 用例、iOS QiCompassTests 1056 用例(2026-12-15 TASK-34~37 合并批后)。
- 官网 knowfate.app 一期内容站(S01–S08,astro + SEO / OG / 字体全链检查)**已于 2026-12-18 上线**(Cloudflare Pages 本机直传,发版见 `docs/官网-上线操作手册.md`);二期排盘器 S09(公开端点 `POST /api/public/chart`,TASK-45.1)/ S10(排盘器页 + 日主查询,TASK-45.2–45.5)2026-12-21 已落地,**发版顺序是先后端(`backend/deploy.sh`,含该端点)再官网**——顺序反了排盘器只会显示错误态(见上线手册);S11 合盘配对页 / 合盘总览页已随 TASK-37 上线;**生肖分区(TASK-46 / 47:12 生肖页 + 总览 + 2026 / 2027 年份页 + 78 对生肖配对 + 配对总览,188 页,按立春换年)2026-12-22 合入 main,与排盘器同一批部署**(`launch.json` zodiac 已开,构建 360 页 / sitemap 6 shard;生肖查询小工具 46.5 待做);S12 未开工。
- 外评复核批(TASK-13 ~ TASK-29)已全部收口,记录在 `docs/tasks/README-2026-11-27.md`。
- 后端已于 2026-12-17 部署到生产(`https://api.knowfate.app`,发版见 `docs/后端部署设计决策.md` §5)。
- 官网首页「今日」条 2026-12-20 起由浏览器按访客当天从内联的 400 天窗口取数(`site/src/lib/today-window.mjs`,测试 `site/tests/today-window.test.mjs`),不再依赖每日重建;窗口离到期不足 30 天时构建失败(手册发版流程 ② 重导)。
- 待办:Search Console / Bing、后端 S4 收尾(备份 cron 核对 / 恢复演练 / 服务器加固)与 S5 收尾(App Store Connect webhook URL 未填、TestFlight 全链路走查未做)、TASK-17 真机删号走查(Apple 吊销密钥 12-17 已配)、App Store 提审。**App 未上线**。

## Design System

**强制**:任何 UI / 视觉决策(颜色 / 字体 / 间距 / 圆角 / 动效)必须先读 `DESIGN.md`,偏离须用户明确批准。

**2026-08-26 换轨**:宋瓷暖白 → **水墨孤本**。参考屏与决策记录在 `docs/design-ref/shuimo/`(approved.json 为事实源)。

关键约束(摘自 `DESIGN.md`):

- **美学方向**:水墨孤本(禅意水墨极简),不是国内命理黑金套路
- **Memorable Thing**:"专业不忽悠,不像算命软件" — 宣纸上的焦墨圆、一枚朱印、一行竖排宋体
- **色板**:`#E7E2D5` 国画旧宣纸(主背景,2026-08-31 换轨,原冷宣纸 `#F3F1EC`) / `#17161A` 焦墨(CTA 底,`inkDeep`;暗色反转) / `#A83226` 印章朱红(`cinnabar`,**仅印章级小元素:SealStamp/付费标/聚焦线/当前时辰点,禁止 CTA 与大面积**) / `#2F5E4A` 墨青(吉) / `#1C1B1E` 浓墨文字;Dark = 夜宣纸(dyn 双值保留)
- **字体**:中文全走宋体 = **打包思源宋体子集**(SC=`QiSongti-Regular.otf` GBK 全汉字+App 词条;zh-hant=`QiSongtiTC-Regular.otf` Big5;OFL 保留名 "Source" 故子集改名)——2026-10-18 晚拍板全宋体(同日 S1b 文楷真机目验被用户否决);真机默认无楷/宋且 Apple 下载 API 在 iOS 27 空成功,系统字体不可依赖(S1.0 结论不变);BaziFont 探测序打包名优先/系统名回退 + SF Pro Text tabular-nums(数字) + latinCaps 大字距小写标(QICOMPASS)。**护栏**:动 `tools/build_songti_fonts.py` / 两 .otf / 新增含 CJK 界面词条后须跑该脚本(或 `--verify`)PASS
- **品牌指纹**:毛笔墨圆 BrushEnsoView(小图标用矢量 EnsoView)/ 朱印 SealStamp / 竖排 VText / 大写数字编号(壹-捌)
- **生肖 chip 小图标**(2026-12-25):`ZodiacChip_*.imageset` 是 `tools/build_zodiac_chip_icons.py` 从 `Zodiac_*` 原图生成的产物,勿手改;换原图或改脚本后重跑,`tools/check.py` 的 `zodiac-chip-icons` 项(`--check`)拦截
- **布局**:卡片让位 hairline(ink@18%);dashed hairline 专用于锁框/临时态;Capsule 只留 chip;CTA radius 5
- **动效三式**:ink-in(blur 7→0) / stamp(1.9→1 spring) / breathe(7s);reduce-motion 全降级
- **渐变**:禁止 `backgroundGradient` 渐变背景,纯色 only
- **AI slop 反模式**:不堆叠黑金/卷轴纹/古纹装饰,不用 Inter/Roboto 系列字体,朱红不做大色块

iOS 落地代码骨架见 `DESIGN.md` § iOS SwiftUI 落地计划(token 换值 + 散点修复 + 四阶段优先级 + 验收清单)。**新 .swift 文件须 pbxproj 4 处登记一致 24 位 ID**(objectVersion 56 传统结构,漏登记=静默不编译)。

## Skill routing

When the user's request matches an available skill, invoke it via the Skill tool. When in doubt, invoke the skill.

Key routing rules:
- Product ideas/brainstorming → invoke /office-hours
- Strategy/scope → invoke /plan-ceo-review
- Architecture → invoke /plan-eng-review
- Design system/plan review → invoke /design-consultation or /plan-design-review
- Full review pipeline → invoke /autoplan
- Bugs/errors → invoke /investigate
- QA/testing site behavior → invoke /qa or /qa-only
- Code review/diff check → invoke /review
- Visual polish → invoke /design-review
- Ship/deploy/PR → invoke /ship or /land-and-deploy
- Save progress → invoke /context-save
- Resume context → invoke /context-restore
- Author a backlog-ready spec/issue → invoke /spec
