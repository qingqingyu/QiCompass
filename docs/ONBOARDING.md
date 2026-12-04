# ONBOARDING — 新人导读

> 目标读者:能力强但不了解本项目的工程师。按「第一天阅读路径」走一遍,即可开始改代码。
> 本文只做导航;规则与守护栏以 `CLAUDE.md` 为准,术语定义以 `CONTEXT.md` 为准。

## 名称对照

- **产品名**:KnowFate · 观命(繁體 觀命)。App Store 展示名、官网 knowfate.app 用的都是它。
- **内部工程名**:QiCompass。仓库名、Bundle ID(com.qicompass.app)、代码里的标识都是它,不随产品改名而改。
- **旧方案名**:玄机问道。第一版卷轴方案,已整体归档到 `archive/`;个别老文档标题仍用它,不是现行方案。

几个要靠口口相传的词:

- **章节编号**:prompt 模块 m0_structure … m7_manual 对应 App 里的壹章…捌章,M 编号 = 章序 − 1(m0 = 壹章)。
- **「v1」**:指 v1 prompt 系统(M0–M7 链式章节),与 HTTP API 版本无关。`V1_MODULES`、context token 的 `v1` 族、`build_v1_chart` 都是这个意思。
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
| `tmp/` | 被 .gitignore 整体忽略;`tmp/promo-site/` 等 3 个子目录的文件已被 git 跟踪,里面**新建**文件须 `git add -f` | 部分 |
| `.github/` | CI:backend pytest(ubuntu)+ iOS 无签名编译检查(macos) | ✅ |
| `archive/` | 旧「玄机问道」卷轴方案归档 | ❌ 历史 |
| `backend/spikes/` | 历史实验脚本 | ❌ 历史 |
| `backend/evalkit/` | prompt 回归评测机(dry-run / 真实 run) | ✅ |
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
   - **后端解读**:路由包 `backend/app/api/interpret/`——`backend/app/api/interpret/routes.py`(三端点与请求级编排)、`backend/app/api/interpret/prompt_prep.py`(两端点共享的校验 → 翻译 → 渲染 → 算缓存键)、`backend/app/api/interpret/quota.py`(配额)、`backend/app/api/interpret/cache_guard.py`(缓存命中行自愈)、`backend/app/api/interpret/output_contracts.py`(输出契约)、`backend/app/api/interpret/compat_postprocess.py`(合盘后置处理)、`backend/app/api/interpret/translate_chain.py`(翻译链回溯)、`backend/app/api/interpret/server_context.py`(D4 B1 birth 路径:服务端组装 + 链字段选行 + 翻译源键核验);职责边界见 `backend/app/api/interpret/__init__.py`
   - **prompt**:`backend/app/ai/prompts.py`(PROMPT_VERSIONS / REQUIRED_FIELDS / 渲染)与 `backend/app/ai/prompts/` 下三语模板
   - **context token**:`backend/app/context_binding.py`(签发 / 验签,客户端组装上下文的配套防伪;与 iOS 逐字节对齐的字段镜像在 `backend/app/context_assembler.py`,它同时是 D4 B1 服务端组装器——birth 路径由 `backend/app/api/interpret/server_context.py` 接入两端点,双轨期开关 `QICOMPASS_CONTEXT_ASSEMBLY`)
   - **iOS 入口**:`ios/QiCompass/QiCompass/QiCompassApp.swift` → `ios/QiCompass/QiCompass/App/RootTabView.swift`(四 tab)
   - **iOS 三模块编排**:`ios/QiCompass/QiCompass/Services/DeepAnalysisOrchestrator.swift`、`ios/QiCompass/QiCompass/Services/CompatibilityOrchestrator.swift`、`ios/QiCompass/QiCompass/Services/DailyFortuneOrchestrator.swift`
   - **iOS 解读请求的出生信息重建**:`ios/QiCompass/QiCompass/Services/ChartSnapshotStore.swift` 的 `birthRequest(contentHash:)`——深度 / 合盘 / 每日的 `/api/interpret` 与 `/translate` 自 D4 B1 S3(2026-12-04)起只发出生信息 + `parent_fingerprint`,prompt 上下文由**服务端**组装(`backend/app/api/interpret/server_context.py`);iOS 不再为这三族组装 context、不带 token。`ios/QiCompass/QiCompass/Services/PromptContextBuilder.swift` 仍被每日问事(`buildDailyFortune`)使用,其 `chartContext` / `buildCompatibility` 在生产路径已无调用方(随 S4 清理;其中 `buildCompatibility` 仍被 `tools/check_prompt_sync.py` ① 静态提取——先删函数会让检查 FAIL,须与该检查的改写同批)

## 事实源表

改动下面任何一列的文件,必须跑对应检查(出处与细节见 `CLAUDE.md` 各守护栏)。
统一入口:`python3 tools/check.py` 按改动文件自动选择该跑的检查;下表是它背后的映射:

| 子系统 | 单一事实源 | 改动后要跑 |
|---|---|---|
| prompt 正文(三语模板) | `backend/app/ai/prompts/` + `backend/app/ai/prompts.py` 的 `PROMPT_VERSIONS` | `tools/check_prompt_sync.py`、backend pytest(含三语 parity 测试)、evalkit(改模板正文时真实 run) |
| prompt 上下文字段映射 | `backend/app/ai/prompts.py` 的 `REQUIRED_FIELDS`(镜像 `ios/QiCompass/QiCompass/Services/PromptContextBuilder*.swift`、`tmp/promo-site/context_builder.py`) | `tools/check_prompt_sync.py` |
| 命理术语三语 | `backend/app/engine/term_translations.py` ↔ `ios/QiCompass/QiCompass/L10n/BaziTerms.swift` ↔ `site/src/data/terms.json` | `tools/check_term_sync.py`;动 terms.json 前先 `tools/export_site_terms.py`。注意 `term_translations.py` 的**全部** CJK(含注释)都在 iOS 宋体与站点 TC 字体的硬性集里:改它后 `python3 tools/build_songti_fonts.py --verify` 与 `python3 tools/build_site_fonts.py --verify` 须 PASS,新字要按 CLAUDE.md 字体守护栏重建 |
| SKU → module 映射 | `backend/app/models/entitlement.py` ↔ `ios/QiCompass/QiCompass/Services/PurchaseManager.swift`、`ios/QiCompass/QiCompass/Networking/DTOs/EntitlementDTOs.swift`、`ios/QiCompass/QiCompass/Features/Paywall/PaywallViewModel.swift` | `tools/check_sku_sync.py` |
| context token 绑定字段 + 服务端组装 parity | `backend/app/context_binding.py`(签发 / 验签)与 `backend/app/context_assembler.py`(字段镜像单一实现)↔ iOS 两个 builder / `CompatibilityViewModel.cityDisplay` / `ios/QiCompass/QiCompass/Networking/DTOs/BaziDTOs.swift` | `backend/tests/test_context_binding.py` + `test_context_assembler.py` + `test_interpret_server_context.py` |
| 城市搜索库 | `tools/city-data/` + `tools/build_city_db.py` → `ios/QiCompass/QiCompass/Resources/cities.sqlite`;排序逻辑 `ios/QiCompass/QiCompass/Features/Place/CitySearchEngine.swift` | `tools/build_city_db.py` + `tools/check_city_db.py` + `tools/check_golden_queries.py` + iOS `GoldenQueriesTests` |
| 官网内容 | `site/src/content/` + `site/CONTENT_GUIDE.md`(写作规范) | `tools/check_site_content.py` + `cd site && npm run build` |
| 官网上线开关 | `site/src/data/launch.json` | `node --test site/tests/launch.test.mjs` + `python3 -I site/tests/test_launch.py` |
| 官网 SEO / OG / 字体 | `tools/check_site_seo.py`、`tools/build_site_og.py`、`tools/build_site_fonts.py`、`site/public/` 产物 | `cd site && npm run build` + `python3 -I site/tests/test_s06.py`;OG 与字体连体重建,顺序见 `CLAUDE.md` 官网 SEO 守护栏 |
| App 中文字体(思源宋体子集) | `tools/build_songti_fonts.py` + `ios/QiCompass/QiCompass/` 下两个 .otf | `tools/build_songti_fonts.py --verify` |
| 视觉规范 | `DESIGN.md`(水墨孤本) | 无命令;动任何 UI 前必读,偏离须用户批准 |
| 付费策略 | `MONETIZATION.md` | 无命令;改 SKU / 次数包口径先改这份再动代码 |
| 模块属性(付不付费 / token 族 / 温度 / 可否翻译 / 章节上游) | `backend/app/module_registry.py`(其余按模块划分的集合都从它派生) | `backend/tests/test_module_registry.py`(含在 backend pytest 里) |

## 加一个模块要改哪里

模块 = 解读端点 POST /api/interpret 的一个 `module` 取值(或 ask / image / translate 这类独立入口)。属性只在一处声明,其余自动派生:

1. `backend/app/module_registry.py`:在 `MODULES` 加一行 `ModuleSpec`(入口 / 权益名 / token 族 / 温度 / 可否翻译 / 章节上游)
2. 三语模板:在 `backend/app/ai/prompts/` 的 zh / zh-hant / en 三个目录下各建一份 v1 版模板文件(module_v1.md 命名)(目录规则与改模板流程见 `backend/app/ai/prompts/README.md`)
3. `backend/app/ai/prompts.py`:`REQUIRED_FIELDS` 加字段清单;`PROMPT_VERSIONS` 加版本号(走 v1 章节链的还要在 `V1_CHAIN_PRODUCER` 登记它产出的链字段)
4. 走 POST /api/interpret 的模块还要加进 `backend/app/models/interpret.py` 的 `Module` Literal(静态 Literal 没法派生,漏了会被 `backend/tests/test_module_registry.py` 拦下)

不用手改的(都从注册表派生):`PAID_MODULES` / `_ENTITLEMENT_BASE_MODULE` / `TRANSLATE_MODULES` / `V1_MODULES` / `V1_CHILDREN_MODULES` / `COMPATIBILITY_MODULES` / `MODULE_TEMPERATURES` / `_MODULE_FAMILY` / `_V1_SOURCE_WALK_DEPS` / 退款豁免集 / 术语翻译分组。iOS 侧的模块清单 `ios/QiCompass/QiCompass/Models/ModuleDefinitions.swift` 仍要手动同步,`python3 tools/check_prompt_sync.py` 会比对。

## 可以先跳过

- `archive/` — 旧「玄机问道」方案,已归档不复用,读它会误导。
- `backend/spikes/` — 当年的实验脚本,产物已沉淀进正式代码,只在追溯历史时翻。
- `docs/model-eval/` — 模型评测原始输出;要看结论只读各轮目录下的 REPORT / SUMMARY 类报告。
- `docs/tasks/*.done.md` — 已收口任务书的实施记录,按需检索,不必通读。
- `backend/evalkit/runs/` — 评测 run 输出;`BASELINE` 是回归基线,别动。
