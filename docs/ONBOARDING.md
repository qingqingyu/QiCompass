# ONBOARDING — 新人导读

> 目标读者:能力强但不了解本项目的工程师。按「第一天阅读路径」走一遍,即可开始改代码。
> 本文只做导航;规则与守护栏以 `CLAUDE.md` 为准,术语定义以 `CONTEXT.md` 为准。

## 名称对照

- **产品名**:KnowFate · 观命(繁體 觀命)。App Store 展示名、官网 knowfate.app 用的都是它。
- **内部工程名**:QiCompass。仓库名、Bundle ID(com.qicompass.app)、代码里的标识都是它,不随产品改名而改。
- **旧方案名**:玄机问道。第一版卷轴方案,已整体归档到 `archive/`;个别老文档标题仍用它,不是现行方案。

几个要靠口口相传的词:

- **章节编号**:prompt 模块 m0_structure … m7_manual 对应 App 里的壹章…捌章,M 编号 = 章序 − 1(m0 = 壹章)。
- **「v1」**:指 v1 prompt 系统(M0–M7 链式章节),与 HTTP API 版本无关。后端注册表里这一族的 `family` 叫 `chapter`(D5,2026-12-04 起),iOS 侧标识仍多用 `V1` 前缀(`runV1Chain` / `v1ChainFields`),`build_v1_chart` 指这一族共用的盘面 JSON。
- **「M」一词多义**:注释里的 `M4:`、`M5 slice` 多指里程碑(slice)编号,不是模块 m4_health / m5_wealth。
- **bazi_deep 一词两义**:一是权益 / 计次池名(现役,指"深度解析"这一 SKU);二是旧 prompt 模块名(遗留接口,新人别被它误导,深度解读现行走 M0–M7 链)。
- **决策编号**:D1、S3 这类编号是每份设计文档内部的局部编号,不同文档里的 D1 不是一回事。查决策先定位是哪份文档。

## 仓库地图

| 目录 | 是什么 | 现役 |
|---|---|---|
| `backend/` | FastAPI 后端:lunar_python 确定性排盘、AI 解读代理、SQLite 缓存、权益 / 配额 / 账号 / 云同步 | ✅ |
| `ios/QiCompass/` | SwiftUI App(iOS 17.2+,SwiftData 持久化) | ✅ |
| `site/` | 官网 knowfate.app(Astro 内容站 + 构建链检查) | ✅ |
| `tools/` | 检查 / 构建 / 导出脚本(统一入口 `tools/check.py`;字体 / 术语 / 日历类脚本依赖 backend venv,经 `tools/backend_python.py` 自动切换) | ✅ |
| `docs/` | 全部设计决策文档、`docs/adr/`、`docs/tasks/`(任务书归档) | ✅(部分历史) |
| `tmp/` | 整体忽略,只白名单放行 `tmp/promo-site/`、`tmp/app-store-launch/`、`tmp/social-seeding/` 三个目录(2026-12-04 D3);白名单内新建文件正常 `git add`,目录外照旧忽略 | 部分 |
| `.github/` | CI:backend pytest(ubuntu)+ iOS 无签名编译检查(macos) | ✅ |
| `archive/` | 旧「玄机问道」卷轴方案归档 | ❌ 历史 |
| `backend/spikes/` | 历史实验脚本 | ❌ 历史 |
| `backend/evalkit/` | prompt 回归评测机(dry-run / 真实 run);2026-12-21 起同目录还有去 AI 味的文风「尺子」与采样脚本(`checks/style.py` + `checks/style_words.tsv` / `style_sample.py` / `style_fixtures.py`;命书八章用 `chapter_style.py`,读主 runner 的 run,不调 AI;都不进主 runner) | ✅ |
| `docs/model-eval/` | 模型评测的两轮报告与原始输出 | ❌ 历史(报告可读) |

仓库根还有几份顶层文档:`bazi-app-design-doc.md`(主设计)、`命理引擎设计决策.md`、`DESIGN.md`(视觉事实源)、`MONETIZATION.md`(付费事实源)、`USER_STORIES.md`、`CONTEXT.md`(术语表)、`CLAUDE.md`(约束与守护栏)。

## 第一天阅读路径

1. `CLAUDE.md` — 全局约束 + 全部「强制」守护栏(改哪类文件要跑哪个检查,都在里面)
2. 本文(你在读)
3. `CONTEXT.md` — 术语表:领域词、数据实体、模块边界
4. 主设计文档 `bazi-app-design-doc.md` 的关键小节:
   - `## Architecture Overview`
   - `## Module Specifications`
   - `## 排盘规则(Deterministic Calculation Rules)`
   - `## Data Model(SwiftData,按决策 3 + 3b 内容寻址 + schema 演化)`
   - 再按需翻 `命理引擎设计决策.md`(喜忌 / 神煞 / ChartSnapshot / 从格边界)
5. 代码入口,按调用链读:
   - **后端排盘**:`backend/app/api/bazi.py` → `backend/app/engine/bazi_engine.py`(lunar_python 封装,`setSect(1)` 强制)
   - **后端解读**:路由包 `backend/app/api/interpret/`——`backend/app/api/interpret/routes.py`(三端点与请求级编排)、`backend/app/api/interpret/prompt_prep.py`(两端点共享的校验 → 翻译 → 渲染 → 算缓存键)、`backend/app/api/interpret/quota.py`(配额)、`backend/app/api/interpret/cache_guard.py`(缓存命中行自愈)、`backend/app/api/interpret/output_contracts.py`(输出契约)、`backend/app/api/interpret/compat_postprocess.py`(合盘后置处理)、`backend/app/api/interpret/server_context.py`(D4 B1:服务端组装 + 链字段选行 + 翻译源链重建与源键核验);职责边界见 `backend/app/api/interpret/__init__.py`
   - **prompt**:`backend/app/ai/prompts.py`(PROMPT_VERSIONS / REQUIRED_FIELDS / 渲染)与 `backend/app/ai/prompts/` 下三语模板
   - **prompt 上下文组装**:`backend/app/context_assembler.py`(出生信息 → 重算命盘 → 按模块族组装 context,单一实现)由 `backend/app/api/interpret/server_context.py` 接入 interpret / translate 两端点并核对 `content_hash`(D4 B1,2026-12-04 起是唯一路径:客户端只发出生信息,不再有 context_token / 客户端组装路径)
   - **iOS 入口**:`ios/QiCompass/QiCompass/QiCompassApp.swift` → `ios/QiCompass/QiCompass/App/RootTabView.swift`(四 tab)
   - **iOS 三模块编排**:`ios/QiCompass/QiCompass/Services/DeepAnalysisOrchestrator.swift`、`ios/QiCompass/QiCompass/Services/CompatibilityOrchestrator.swift`、`ios/QiCompass/QiCompass/Services/DailyFortuneOrchestrator.swift`
   - **iOS 解读请求的出生信息重建**:`ios/QiCompass/QiCompass/Services/ChartSnapshotStore.swift` 的 `birthRequest(contentHash:)`——深度 / 合盘 / 每日的 `/api/interpret` 与 `/translate` 与每日问事 `/api/bazi/daily-ask` 自 D4 B1 S3/S4(2026-12-04)起只发出生信息(+ `parent_fingerprint`),prompt 上下文由**服务端**组装;iOS 不组装 context、不带 token,`PromptContextBuilder*.swift` 已删。老快照(早于 3695b6a)缺排盘入参 → `BirthRequestError` → 落 `birthInfoUnavailable` 态(「请重新排盘」出口,无自动恢复)

## 事实源表

改动下面任何一列的文件,必须跑对应检查(出处与细节见 `CLAUDE.md` 各守护栏)。
统一入口:`python3 tools/check.py` 按改动文件自动选择该跑的检查;下表是它背后的映射:

**iOS 常量生成区(D6,2026-12-04)**:`BaziTerms.swift` / `EntitlementDTOs.swift` / `ModuleDefinitions.swift` 里 `// BEGIN GENERATED` 区由 `python3 tools/gen_swift_contracts.py` 从后端写回,区外不动;`tools/check.py` 的 `swift-contracts` 项 = `--check` 无 diff(手改生成区 / 忘记写回都拦)。

| 子系统 | 单一事实源 | 改动后要跑 |
|---|---|---|
| prompt 正文(三语模板) | `backend/app/ai/prompts/` + `backend/app/ai/prompts.py` 的 `PROMPT_VERSIONS`(改模板流程见 `backend/app/ai/prompts/README.md`) | `tools/check_prompt_sync.py`、backend pytest(含三语 parity 测试)、evalkit(改 M0–M7 模板正文时真实 run);改 `compatibility_*` 模板后跑 `python3 tools/regen_prompt_snapshots.py` 重生成 6 个合盘字节快照(自查 diff 只有模板文字行);改 `compatibility_*` / `daily_ask` 模板前后人工跑去 AI 味风格采样并盲评(`cd backend && python -m evalkit.style_sample`,真实 API;`tools/check.py` 的 `style-sample-manual` 项只提醒;基线须在动模板之前跑,见 `docs/去AI味-合盘与问事-plan.md`) |
| prompt 上下文字段映射 | `backend/app/ai/prompts.py` 的 `REQUIRED_FIELDS` ↔ `backend/app/context_assembler.py`(服务端组装器,运行时输出键须覆盖 REQUIRED)↔ `tmp/promo-site/context_builder.py` | `tools/check_prompt_sync.py` |
| 命理术语三语 | `backend/app/engine/term_translations.py`(单一来源)→ `ios/QiCompass/QiCompass/L10n/BaziTerms.swift` 生成区(改后跑 `python3 tools/gen_swift_contracts.py` 写回;手写区另维护)↔ `site/src/data/terms.json` | `tools/check_term_sync.py`(① = `gen_swift_contracts.py --check` 无 diff);动 terms.json 前先 `tools/export_site_terms.py`。注意 `term_translations.py` 的**全部** CJK(含注释)都在 iOS 宋体与站点 TC 字体的硬性集里:改它后 `python3 tools/build_songti_fonts.py --verify` 与 `python3 tools/build_site_fonts.py --verify` 须 PASS,新字要按 CLAUDE.md 字体守护栏重建 |
| SKU → module 映射 | `backend/app/models/entitlement.py` 的 `PRODUCT_MODULE_MAP`(单一来源)→ `ios/QiCompass/QiCompass/Networking/DTOs/EntitlementDTOs.swift` 常量生成区(改后跑 `python3 tools/gen_swift_contracts.py` 写回);`Services/PurchaseManager.swift` 的 switch / restore 集合、`Features/Paywall/PaywallViewModel.swift` 配对手写 | `tools/check_sku_sync.py`(⓪ = `gen_swift_contracts.py --check` 无 diff) |
| 服务端组装(hash 即绑定) | `backend/app/context_assembler.py` + `backend/app/api/interpret/server_context.py`(链字段选行 / 翻译源链重建);章节命盘 JSON = `chapter_chart_json`(线上与评测机唯一实现,D6);合盘 / 每日 prompt 字节锚 = `backend/tests/fixtures/prompt_snapshots/`(固定 now 下生成的快照;合盘 6 个用 `tools/regen_prompt_snapshots.py` 重生成,每日快照不在脚本范围) | `backend/tests/test_context_assembler.py` + `test_interpret_server_context.py` + `test_translate_birth_chain.py` + `test_prompt_parity_online_evalkit.py`(`tools/check.py` 的 context-assembly 项) |
| 城市搜索库 | `tools/city-data/` + `tools/build_city_db.py` → `ios/QiCompass/QiCompass/Resources/cities.sqlite`;排序逻辑 `ios/QiCompass/QiCompass/Features/Place/CitySearchEngine.swift` | `tools/build_city_db.py` + `tools/check_city_db.py` + `tools/check_golden_queries.py` + iOS `GoldenQueriesTests` |
| 官网内容 | `site/src/content/` + `site/CONTENT_GUIDE.md`(写作规范;每条 faq 带固定 `id`,新页跑 `python3 tools/add_faq_ids.py` 生成,TASK-39.1) | `tools/check_site_content.py` + `python3 -I site/tests/test_faq_ids.py` + `cd site && npm run build` |
| 官网上线开关 | `site/src/data/launch.json` | `node --test site/tests/launch.test.mjs` + `python3 -I site/tests/test_launch.py` |
| 官网 SEO / OG / 字体 | `tools/check_site_seo.py`、`site/scripts/` 的 `gen-sitemap.mjs` / `gen-pair-redirects.mjs` / `gen-llms.mjs`(sitemap / 配对重定向 / `llms.txt` 与 `llms-full.txt` 构建时按 dist 生成,分区名表 `site/src/lib/sections.mjs`,条目顺序 `site/src/lib/section-order.mjs`;Library 页标题 / 首页描述按已上线分区生成,模板在 `site/src/lib/site-copy.mjs`)、`tools/build_site_og.py`、`tools/build_site_fonts.py`、`site/public/` 产物 | `cd site && npm run build` + `python3 -I site/tests/test_s06.py`;OG 与字体连体重建,顺序见 `CLAUDE.md` 官网 SEO 守护栏 |
| 官网发版(部署) | `docs/官网-上线操作手册.md`(现状 / 发版流程 / 报错处理 / 已知缺口;Cloudflare Pages 项目 `knowfate-site`,本机构建直传、不连 GitHub) | 无自动检查;发版 = `cd site && npm run build` 全绿后 `npx -y wrangler@3 pages deploy dist --project-name knowfate-site --branch main`(必须 `wrangler@3`),发版前先 `python3 tools/export_site_calendar.py`(首页「今日」条取它的 buildDay;它改写的 `calendar.json` 提交并 push);五步流程与报错处理以手册为准 |
| App 中文字体(思源宋体子集) | `tools/build_songti_fonts.py` + `ios/QiCompass/QiCompass/` 下两个 .otf | `tools/build_songti_fonts.py --verify` |
| 视觉规范 | `DESIGN.md`(水墨孤本) | 无命令;动任何 UI 前必读,偏离须用户批准 |
| 付费策略 | `MONETIZATION.md` | 无命令;改 SKU / 次数包口径先改这份再动代码 |
| 模块属性(付不付费 / 请求形状族 / 温度 / 可否翻译 / 章节上游) | `backend/app/module_registry.py`(其余按模块划分的集合都从它派生) | `backend/tests/test_module_registry.py`(含在 backend pytest 里);章节模块清单与链式字段 → `ios/QiCompass/QiCompass/Models/ModuleDefinitions.swift` 生成区(`ModuleID` case 列表 / `requiredChainFields`,改后跑 `python3 tools/gen_swift_contracts.py` 写回) |

## 加一个模块要改哪里

模块 = 解读端点 POST /api/interpret 的一个 `module` 取值(或 ask / image / translate 这类独立入口)。属性只在一处声明,其余自动派生:

1. `backend/app/module_registry.py`:在 `MODULES` 加一行 `ModuleSpec`(入口 / 权益名 / 请求形状族 / 温度 / 可否翻译 / 章节上游)
2. 三语模板:在 `backend/app/ai/prompts/` 的 zh / zh-hant / en 三个目录下各建一份 v1 版模板文件(module_v1.md 命名)(目录规则与改模板流程见 `backend/app/ai/prompts/README.md`)
3. `backend/app/ai/prompts.py`:`REQUIRED_FIELDS` 加字段清单;`PROMPT_VERSIONS` 加版本号(走 v1 章节链的还要在 `CHAPTER_CHAIN_PRODUCER` 登记它产出的链字段)
4. 走 POST /api/interpret 的模块还要加进 `backend/app/models/interpret.py` 的 `Module` Literal(静态 Literal 没法派生,漏了会被 `backend/tests/test_module_registry.py` 拦下)

然后跑 `python3 tools/gen_swift_contracts.py` 把新模块写进 `ModuleDefinitions.swift` 的生成区(`ModuleID` case / `requiredChainFields`;`displayName` / `dependencies` 等手写部分自己补)。

不用手改的(都从注册表派生):`PAID_MODULES` / `_ENTITLEMENT_BASE_MODULE` / `TRANSLATE_MODULES` / `CHAPTER_MODULES` / `CHAPTERS_WITH_UPSTREAM` / `COMPATIBILITY_MODULES` / `MODULE_TEMPERATURES` / 上游全集 `_CHAPTER_UPSTREAMS`(`api/interpret/server_context.py`)/ 术语翻译分组。例外:契约退款豁免集 `_REFUND_CONTRACT_EXEMPT_MODULES` 自 2026-12-09(TASK-31 D5)起 = `CHAPTERS_NEEDING_USER_INPUT`(`models/interpret.py` 里的手写字面量 `{m4_health, m5_wealth}`),不再从注册表派生——新增带用户输入的章节时要手改它(同时要在 `prompt_prep._hash_user_input` 补分支,漏了会抛 `RuntimeError`)。iOS 侧的模块清单(`ModuleDefinitions.swift` 生成区)不用手改——上面「加一个模块」末尾的生成器写回,`python3 tools/check_prompt_sync.py` 校验。

## 可以先跳过

- `archive/` — 旧「玄机问道」方案,已归档不复用,读它会误导。
- `backend/spikes/` — 当年的实验脚本,产物已沉淀进正式代码,只在追溯历史时翻。
- `docs/model-eval/` — 模型评测原始输出;要看结论只读各轮目录下的 REPORT / SUMMARY 类报告。
- `docs/tasks/*.done.md` — 已收口任务书的实施记录,按需检索,不必通读。
- `backend/evalkit/runs/` — 评测 run 输出;`BASELINE` 是回归基线,别动;`runs/style/` 是去 AI 味风格采样的 run 与响应缓存(同样 gitignore)。
