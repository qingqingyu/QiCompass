# TASK-30 降低新人接手成本:文档纠错与导读 / 统一检查入口 / 删除遗留模块 / 拆分超大文件

> 来源:2026-12-02「新人接手认知成本评估」(对象:main `96091cf`;本任务书所在提交只加文档,代码基线仍是 `96091cf`)。优先级 P2。建议在后端部署(S4)前做完 30.1–30.10:上线前没有生产用户、没有线上缓存,删遗留、改结构的代价最低。
>
> **目标**:让一个能力强但完全不了解项目的工程师更快读懂代码。**不改任何用户可见行为**:API 响应、prompt 渲染结果、App 界面、站点产物都不变。唯一的接口收缩是 30.6 删除的 4 个旧 prompt 模块名,当前 App 已不再请求它们(30.6 开工前要再确认一次)。
>
> **结构**:5 个阶段、13 个子任务,按编号顺序做。每个子任务单独 commit(30.6、30.10 可以拆成几个 commit)。每个 commit 都要让全部检查保持通过:做到一半停下,已完成的部分也能直接合入。
>
> **环境**:30.1–30.10、30.13 在 Linux 容器里就能完成;30.11、30.12 需要 macOS + Xcode,没有就跳过,并在实施记录里写明。
>
> **完成协议**:文末追加「# 实施记录」,文件改名为 `TASK-30-cognitive-load-simplification.done.md`;需要用户亲自做的事单独列在实施记录末尾。「待决策」一节里的事实现方不做。

## 背景:接手成本主要从哪来

评估结论是三个根因。下面的子任务都在处理它们,遇到任务书没写到的情况,按这三条判断:

1. **客户端组装上下文**:prompt 上下文、命盘 JSON、章节链字段都在 iOS 端拼好再发给后端。为此后端要镜像同一套格式化规则,签发并验证 context token,还要按版本逐层回溯章节链来防伪造。这一整套机制的存在理由要读很多代码才能看懂。架构层面的改法只出设计文档(30.13),本任务不动。
2. **历史从不删除**:旧 prompt 模块(4 个)、与 `.md` 文件逐字节相同的内联模板副本、约 220 行的版本历史注释、按评审轮次写的叙事注释、49MB 原始评测输出、被现役代码 import 的实验脚本,都和现役代码混在一起。新人分不清哪份是真的。
3. **一致性靠记忆**:12 组跨端镜像(后端 / iOS / promo 各写一份);`CLAUDE.md` 里 15 条「强制」规则,其中大部分是「改完要跑的检查」,全靠人记得去跑,漏跑不会有任何提示。

---

## 0. 执行须知(开工前读完)

### 0.1 规则

1. 先读 `CLAUDE.md` 全文。本任务书与 `CLAUDE.md` 冲突时,以 `CLAUDE.md` 为准:停下来,把冲突写进实施记录,不要自行取舍。
2. 在独立分支上开发:分支名按你所在环境的要求,没有要求就用 `task-30-simplify`;基于包含本任务书的提交。不直接提交 `main`,不改写历史,不 force push。
3. commit 标题用 `<type>(<scope>): TASK-30.N <标题>`,例如 `refactor(backend): TASK-30.6 删除遗留 prompt 模块`。body 必须有 `Why:` / `What:` / `Impact:` 三段(`CLAUDE.md` 全局约束)。
4. 不新增任何依赖。本任务新写的脚本只用 Python 标准库。
5. 错误显式传播:不写空 `except`,不用默认值掩盖失败。检查脚本遇到环境缺失,要报「未执行」并以非零码退出,不能伪装成通过。
6. **禁止改动**。任何子任务都不许碰下面这些;如果某一步看起来非改不可,停下来报告:
   - prompt 模板正文(`backend/app/ai/prompts/**/*.md` 的内容),以及任何 prompt 的渲染结果
   - `PROMPT_VERSIONS` 的数值、`COMPATIBILITY_RULE_VERSION`、`XIJI_RULE_VERSION`、iOS `expectedEngineRuleVersion`
   - iOS 版本号(`MARKETING_VERSION` / `CURRENT_PROJECT_VERSION`)、站点内容(`site/src/content/**`)
   - 权益 / SKU 名(`EntitlementModule` 的取值、`PRODUCT_MODULE_MAP`)
7. `tmp/` 被 `.gitignore` 整体忽略,但 `tmp/promo-site/` 已被 git 跟踪。在里面**新建**文件必须 `git add -f`,提交后用 `git ls-files tmp/promo-site` 确认已入库。(2026-12-04 D3 落地后已过时:`tmp/promo-site/` / `tmp/app-store-launch/` / `tmp/social-seeding/` 是白名单,新建文件正常 `git add`;下文各处「记得 `git add -f`」同理,已是历史步骤。)
8. 本任务书里的行号以 `96091cf` 为准,只作定位参考;动手前按符号名搜索。
9. 附录里的脚本是临时工具:放在仓库外(例如 `/tmp/task30/`),**不要提交**。它们都已在 `96091cf` 上实测可用。

### 0.2 环境准备

Linux 容器:

```bash
python3 -m venv backend/.venv                        # .venv 已在 .gitignore
backend/.venv/bin/pip install -r backend/requirements.txt
(cd backend && .venv/bin/python -m pytest -q)        # 基线:1640 passed,约 35 秒
(cd site && npm ci)                                  # Node 22 实测可用
```

- macOS:直接用已有的 `backend/.venv`;在 Rosetta(x86_64)终端里要加 `arch -arm64` 前缀。30.2 完成后,两种平台都改用 `python3 tools/backend_python.py` 打印出的命令。
- 单独运行、会 import `app.config` 的脚本(evalkit、附录 A)需要环境变量 `JWT_SECRET_KEY`,随便给个字符串即可。pytest 由 `backend/conftest.py` 自动设置,不用管。
- `tools/check_prompt_sync.py`、`tools/check_term_sync.py` 要 import 后端代码,30.2 之前必须用 venv 的 python 跑,例如 `backend/.venv/bin/python tools/check_term_sync.py`。

### 0.3 基线(`96091cf`,Linux 容器实测)

| 检查 | 结果 |
|---|---|
| backend pytest | 1640 passed |
| `python -m evalkit.runner --dry-run` | 160/160 PASS,API 调用 0 次;两次运行的 prompt.txt 逐字节相同 |
| `check_prompt_sync.py` / `check_term_sync.py`(venv python) | PASS |
| `check_sku_sync.py` | PASS |

测试数只允许因「删除测试」而减少。删了哪些、为什么,写在该 commit 的 `Impact:` 里。

### 0.4 遇到这些情况就停下

停下后写进实施记录,不要自己变通:

- 某个检查失败,而修好它需要碰 0.1 第 6 条里的禁止项
- 发现本任务书说「无调用方 / 已死」的代码,其实有活的调用方
- 30.6 里有一处引用分不清属于哪一类
- 任何不变性校验(附录 A / D / E、promo 渲染比对)出现差异

---

## 总览

| 子任务 | 内容 | 阶段 | 环境 | 风险 | 依赖 |
|---|---|---|---|---|---|
| 30.1 | 文档纠错 + 新人导读 `docs/ONBOARDING.md` + 术语表补充 | A 文档与工具 | 任意 | 无(只改文档) | — |
| 30.2 | 统一 backend venv 的定位方式,去掉写死的本机路径 | A | Linux | 低 | — |
| 30.3 | `tools/check.py`:按改动文件自动跑该跑的检查 | A | Linux | 低 | 30.2 |
| 30.4 | 仓库瘦身:原始评测输出移出 HEAD,实验脚本冻结 | B 仓库卫生 | Linux | 低 | — |
| 30.5 | `engine/verification.py` 改名 `engine/past_nodes.py` | B | Linux | 低 | — |
| 30.6 | 删除遗留 prompt 模块(`bazi_deep` × 3 + prompt 模块 `compatibility`) | C 后端 | Linux | 中 | 30.3 |
| 30.7 | prompt 模板只留一份正文;版本历史移到 CHANGELOG | C | Linux | 低 | 30.6 |
| 30.8 | 模块注册表:约 20 个按模块划分的集合,改为从一处派生 | C | Linux | 中 | 30.7 |
| 30.9 | 注释瘦身:只动注释和 docstring,代码 AST 不变 | C | Linux | 低 | 30.8 |
| 30.10 | 拆分 `backend/app/api/interpret.py`(纯搬移) | C | Linux | 中 | 30.9 |
| 30.11 | iOS 死代码与过期注释清理 | D iOS | macOS | 低 | 30.6 |
| 30.12 | (可选,需用户先同意 D6)iOS 常量改由后端生成 | D | macOS | 中 | 30.8 |
| 30.13 | 设计文档:由服务端组装上下文(只写文档,不改代码) | E 设计 | 任意 | 无 | 30.6 |

---

## 30.1 文档纠错 + 新人导读

**现状**:新人最先读的三份文档里,有多处与代码不符,会直接误导:

- `CLAUDE.md`
  - 「prompt 三边一致性」说 promo-site 在 `tmp/promo-site/`(gitignore)。实际已被 git 跟踪(34 个文件)
  - 「AI 解读缓存」写「**不做** singleflight / Redis(v2 再说)」。实际 `backend/app/ai/singleflight.py` 已实现,并且在用
  - 「不做的事」列了「账号系统 + 云同步 / 英文国际化」。实际都已实现:`backend/app/auth/`、`backend/app/sync/`、iOS 的账号与同步管理,以及三语模板
  - 「当前阶段」还停在 2026-08
  - 「Prompt 回归守护栏」写的是「动了 `app/ai/prompts.py` 的 M0-M7 模板」才要跑 evalkit,但线上读的是 `.md` 文件。这一条留到 30.7 改,与删除 prompts.py 里的副本同步进行
  - 两处写死 `/Users/TWJ/...` 的命令,留到 30.2 处理
- `README.md`
  - 「项目结构」缺 `site/`、`tools/`、`backend/evalkit/`、`tmp/promo-site/`;`docs/` 被注释成「CI/CD + TestFlight 操作指南」,实际放的是全部设计文档
  - 写「两家当前统一使用 15 秒超时和最多 1024 个输出 token」。`backend/app/config.py` 里实际是 `AI_TIMEOUT_SECONDS = 150.0`、`AI_MAX_OUTPUT_TOKENS = 16384`,另外还有按模块路由(`AI_ROUTE_{N}_*`)
- `CONTEXT.md`(术语表)
  - 标题「QiCompass — 玄机问道」用的是已归档的旧方案名
  - 「每日一问」写「(规划中,M5 slice)」。实际已实现,代码名是 `daily_ask`(`backend/app/api/daily_ask.py`);文中的 `daily_question` 与代码对不上
  - AIClient 一条写「统一 15 秒超时 + 1024 输出 token」,同样过期

另外,有几个命名要靠口口相传才懂,文档里没有解释:

- **章节编号**:模块 `m0_structure` … `m7_manual` 对应 App 里的壹章 … 捌章,即 M 编号 = 章序 − 1
- **「v1」**:指 v1 prompt 系统(M0–M7 链式章节),跟 HTTP API 版本无关。`V1_MODULES`、context token 的 `v1` 族、`build_v1_chart` 都是这个意思
- **「M」一词多义**:注释里的 `M4:`、`M5 slice` 多指里程碑(slice)编号,不是模块 `m4_health` / `m5_wealth`
- **`bazi_deep` 一词两义**:一是权益 / 计次池名(长期保留),二是旧 prompt 模块名(30.6 删除)
- **决策编号**:D1、S3 这类编号是每份设计文档内部的局部编号,不同文档里的 D1 不是一回事

**改法**:

1. 逐条改正上面的文档错误。数值和事实一律从代码读,不要照抄本任务书,写之前再核对一遍。`CLAUDE.md` 只改事实性过期的内容,不改写任何规则
2. 新建 `docs/ONBOARDING.md`(不超过 250 行),内容:
   - **仓库地图**:每个顶层目录是什么;哪些是现役代码,哪些只是历史(`archive/`、`backend/spikes/`、`docs/model-eval/`、`docs/tasks/*.done.md`)
   - **第一天阅读路径**:`CLAUDE.md` → 本文 → `CONTEXT.md` → 主设计文档的关键小节(写出小节名) → 代码入口(后端:排盘、解读、prompt、context token;iOS:App 入口、三个模块的 orchestrator)
   - **事实源表**:每个子系统的单一事实源文件,以及改动后要跑的检查(prompt 正文、模块清单、术语、SKU、城市库、官网内容、视觉规范等)
   - **可以先跳过**:列出上面的历史目录,每个写一句为什么可以跳过
   - **名称对照**:产品名 KnowFate · 观命、内部工程名 QiCompass、旧方案名玄机问道,加上前面列的几个多义词
   - 所有路径都从仓库根写全(不要写「见 prompts.py」这种短名),方便点击,也方便附录 B 校验
3. `CONTEXT.md`:补上前面列的多义词条目,写简短即可,可以链接到 ONBOARDING
4. `CLAUDE.md`:「关键文档」第一行加上 `docs/ONBOARDING.md`;「当前阶段」改成 3–5 行的现状。现状从 `docs/tasks/README-2026-11-27.md` 和 `git log` 核实,不要编

**验收**:

```bash
grep -n "15 秒\|1024 个输出\|1024 输出" README.md CONTEXT.md     # 无结果
grep -n "规划中,M5" CONTEXT.md                                  # 无结果
grep -n "不做\*\* singleflight" CLAUDE.md                        # 无结果
git diff --stat HEAD~1 -- . ':!*.md'                             # 无输出(本 commit 只改 .md)
```

- 附录 B 对 `docs/ONBOARDING.md` 输出 `OK`

---

## 30.2 统一 backend venv 的定位方式,去掉写死的本机路径

**现状**:

- 4 处写死了作者本机路径 `/Users/TWJ/...`:
  - `CLAUDE.md`:context_token 守护栏的 pytest 命令
  - `backend/app/ai/prompts.py`:v1 设计源文档位置的注释
  - `site/tests/test_s02.py`:venv 路径,导致这条测试在别的机器上永远跳过
  - `tools/export_site_calendar.py`:用法说明
- 要 import 后端的工具脚本,各写各的调用方式:有的要求 `arch -arm64 backend/.venv/bin/python …`(Linux 上没有 `arch` 命令),有的写死路径。`tools/export_site_terms.py` 里的 `resolve_venv_python()` 已经处理好了 worktree 回退,但只有它自己在用

**改法**:

1. 新建 `tools/backend_python.py`,只用标准库:
   - `resolve_venv_python() -> Path`:从 `export_site_terms.py` 搬过来,逻辑不变,前面加一个候选:环境变量 `QICOMPASS_BACKEND_PYTHON`。设了这个变量但文件不存在,就直接报错,不再往下找。都找不到时抛 `ValueError`,消息里列出试过的路径
   - `backend_python_cmd() -> list[str]`:macOS(`sys.platform == "darwin"`)返回 `["arch", "-arm64", <venv python>]`,其它平台返回 `[<venv python>]`
   - `ensure_backend_python(probe=("pydantic", "lunar_python"))`:当前解释器 import 不了这些模块时,先在 stderr 打一行「改用 backend venv 重新执行:…」,再用 `os.execv` 换成 `backend_python_cmd()` 重跑当前脚本,参数原样传递。用环境变量 `QICOMPASS_REEXEC=1` 防止死循环:已经重跑过还是 import 失败,就直接报错,退出码 2
   - 命令行入口:`python3 tools/backend_python.py` 打印解析出的命令。这样既方便人看,也能在 shell 里写 `$(python3 tools/backend_python.py) -m pytest`
   - 其它脚本 import 它之前,先 `sys.path.insert(0, str(Path(__file__).resolve().parent))`,不要依赖当前目录(`python3 -I` 不会把脚本所在目录放进 sys.path)
2. `tools/export_site_terms.py`:删掉自己的 `resolve_venv_python()`,改用 `backend_python_cmd()`
3. `tools/check_term_sync.py`、`tools/check_prompt_sync.py`、`tools/export_site_calendar.py`:在 import 后端代码或 `lunar_python` **之前**调用 `ensure_backend_python()`。报错提示里的 `arch -arm64 backend/.venv/bin/python …` 改成 `python3 tools/<脚本名>`
4. `site/tests/test_s02.py`:改用 `[sys.executable, "tools/check_term_sync.py"]` 调用,脚本会自己切到 venv。只有 `resolve_venv_python()` 抛错时才跳过,跳过原因里带上错误信息
5. 文档里的命令统一成 `python3 tools/<脚本>`,涉及 `CLAUDE.md`(三语术语同步、官网内容守护栏的术语条目、context_token 守护栏)和 `site/CONTENT_GUIDE.md`。context_token 的 pytest 命令改成 `cd backend && $(python3 ../tools/backend_python.py) -m pytest tests/test_context_binding.py`;30.3 完成后也可以写成 `python3 tools/check.py`
6. `backend/app/ai/prompts.py` 那行设计源注释:去掉本机路径,改成「设计源 `bazi-prompt-system-v1.md` 尚未入库(见 TASK-30 用户动作 U1)」

**验收**:

```bash
git grep -nE "/Users/[A-Za-z]+" -- ':!docs/model-eval' ':!docs/tasks'      # 无结果
git grep -n "arch -arm64" -- ':!docs/tasks' ':!docs/model-eval' ':!docs/官网实现-slices' \
    ':!backend/spikes' ':!backend/run.sh' ':!tools/backend_python.py'      # 无结果
```

- Linux 上用系统 `python3` 直接跑 `tools/check_term_sync.py`、`tools/check_prompt_sync.py`,都 PASS,stderr 能看到切换 venv 的提示
- `python3 tools/export_site_terms.py` 跑完后 `git status` 干净(输出幂等)
- `python3 -I site/tests/test_s02.py`:原来跳过的那条现在会执行,并且通过
- 把 `QICOMPASS_BACKEND_PYTHON` 设成一个不存在的路径:上面的脚本都以非零码退出,并报出这个路径
- `backend/run.sh` 和 `backend/spikes/` 里的 `arch -arm64` 不动:前者是 macOS 启动脚本,后者见 30.4

---

## 30.3 `tools/check.py`:一个命令跑完所有该跑的检查

**现状**:`CLAUDE.md` 有 15 条「强制」规则,除了「构建只用 `npm run build`」和「UI 决策先读 `DESIGN.md`」这两条流程规则,其余都是「动了某些文件,就必须跑某个命令」。全靠人记得,漏跑不会有任何提示。其中有几条本来可以自动判断,却也写成了要人记的散文,例如:合盘规则版本号要与 iOS 常量同步 bump;新建的 `.swift` 文件要在 `project.pbxproj` 登记 4 处;commit body 必须有三段。

**改法**:新建 `tools/check.py`,只用标准库。用法:

```bash
python3 tools/check.py                 # 对比 origin/main 的 merge-base,外加暂存、未暂存、未跟踪的改动
python3 tools/check.py --base <ref>    # 指定对比基准
python3 tools/check.py --all           # 不看改动,能自动跑的检查全部跑
python3 tools/check.py --list          # 只打印「改动路径 → 检查」映射,不执行
```

行为:

- 按改动文件匹配要跑的检查,逐个执行,最后打一张汇总表。每项的状态是下面四种之一:
  - `PASS`
  - `FAIL`
  - `NOT-RUN`:环境缺东西,注明缺什么、怎么补
  - `MANUAL`:只能人工做,或只能在 macOS 上做,打印具体步骤
- 退出码:有 `FAIL` 或 `NOT-RUN` 时为 1;脚本自身出错为 2;否则为 0。`MANUAL` 不影响退出码,但要醒目地列在最后
- 需要后端环境的检查,用 30.2 的 `backend_python_cmd()` 执行。检查失败时打印它输出的最后 40 行

映射表是最低要求。实现时逐条对照 `CLAUDE.md` 原文核对,遗漏的规则补上;与原文不一致的,以 `CLAUDE.md` 为准:

| 检查 ID | 触发(改动了任一) | 执行 | `CLAUDE.md` 出处 |
|---|---|---|---|
| backend-tests | `backend/**`(不含 `backend/evalkit/runs/**`) | `cd backend && <venv> -m pytest -q` | 全局 |
| prompt-sync | `backend/app/ai/prompts.py`、`backend/app/ai/prompts/**`、`ios/**/PromptContextBuilder*.swift`、`ios/**/ModuleDefinitions.swift`、`tmp/promo-site/context_builder.py`、`tmp/promo-site/v1_chain.py`(30.8 之后加上 `backend/app/module_registry.py`) | `python3 tools/check_prompt_sync.py` | prompt 三边一致性 |
| template-parity | `backend/app/ai/prompts.py`、`backend/app/ai/prompts/**` | 由 backend-tests 覆盖(`tests/test_i18n.py::TestZhHantTemplateFileParity`),汇总表里单列一行结果 | 三语模板同步 |
| evalkit-dry | `backend/app/ai/prompts.py`、`backend/app/ai/prompts/**`、`backend/evalkit/**` | `cd backend && JWT_SECRET_KEY=… <venv> -m evalkit.runner --dry-run --output-dir <临时目录>` | Prompt 回归(冒烟) |
| evalkit-real | `backend/app/ai/prompts/*/m[0-7]_*.md`、`backend/app/ai/prompts.py` | `MANUAL`:有 AI key 的环境跑 `cd backend && python -m evalkit.runner`,要求无 regression | Prompt 回归 |
| term-sync | `backend/app/engine/term_translations.py`、`ios/**/BaziTerms.swift`、`site/src/data/terms.json` | `python3 tools/check_term_sync.py`;terms.json 改动时再跑 `python3 tools/export_site_terms.py`,然后 `git diff --exit-code site/src/data/terms.json` | 三语术语同步、官网内容 |
| sku-sync | `backend/app/models/entitlement.py`、`ios/**/PurchaseManager.swift`、`ios/**/EntitlementDTOs.swift`、`ios/**/PaywallViewModel.swift` | `python3 tools/check_sku_sync.py` | SKU→module 映射 |
| context-binding | `backend/app/context_binding.py`、`backend/app/api/interpret.py`(30.10 之后是 `backend/app/api/interpret/**`)、`backend/app/api/bazi.py`、`backend/app/api/compatibility.py`、`backend/app/api/daily_fortune.py`、`ios/**/PromptContextBuilder*.swift`、`ios/**/BaziDTOs.swift` | `cd backend && <venv> -m pytest tests/test_context_binding.py`,结果单列 | context_token 绑定 |
| rule-version | 每次都跑 | 见下方「可以自动判断的三条」第 1 条 | 引擎规则版本联动 |
| city-db | `tools/build_city_db.py`、`tools/city-data/**`、`**/cities.sqlite`、`ios/**/CitySearchEngine.swift` | 数据或脚本变了才跑 `python3 tools/build_city_db.py`,之后用 `git diff --exit-code` 证明产物逐字节一致;然后跑 `python3 tools/check_city_db.py`、`python3 tools/check_golden_queries.py`;iOS `GoldenQueriesTests` 标 `MANUAL`。构建需要的 GeoNames 原始数据缺失时报 `NOT-RUN` | 城市数据库 |
| site-build | `site/**`、`tools/check_site_*.py`、`tools/build_site_*.py`、`tools/export_site_*.py` | `cd site && npm run build`(构建链末尾已含 seo 与缺字检查),**之后**再跑 `python3 tools/check_site_content.py`(它读构建产物);`site/node_modules` 缺失时报 `NOT-RUN`,提示 `cd site && npm ci` | 官网内容、官网 SEO |
| site-launch | `site/src/data/launch.mjs`、`site/src/data/launch.json`、`site/tests/fixtures/launch-cases.json`、`tools/check_site_content.py` | `node --test site/tests/launch.test.mjs` 与 `python3 -I site/tests/test_launch.py` | 官网内容(上线开关) |
| site-future | `site/src/content/**`、`tools/check_site_content.py` | `python3 -I site/tests/test_content_future.py` | 官网内容(规划路由) |
| site-seo-tests | `tools/check_site_seo.py`、`site/scripts/gen-sitemap.mjs`、`site/scripts/gen-pair-redirects.mjs`、`site/public/robots.txt`、`site/public/llms.txt`、`site/src/data/site.ts` | `python3 -I site/tests/test_s06.py` | 官网 SEO |
| site-og-fonts | `tools/build_site_og.py`、`tools/build_site_fonts.py`、`site/public/fonts/**`、`site/public/og/**` | `python3 tools/build_site_fonts.py --verify` 与 `python3 tools/build_site_og.py --check`;缺 fontTools 等工具时报 `NOT-RUN` | 官网 SEO(OG 与字体) |
| site-node-tests | `site/src/**`、`site/tests/*.mjs` | `node --test site/tests/*.test.mjs` | 官网(既有验收惯例) |
| songti | `tools/build_songti_fonts.py`、`ios/**/QiSongti*.otf`、`ios/**/Localizable.xcstrings`、`backend/app/engine/term_translations.py` | `python3 tools/build_songti_fonts.py --verify`。另外,`ios/**/*.swift` 有改动时输出 `MANUAL`:新增了中文界面字面量就要重跑字体构建(`--verify` 查不到 Swift 字面量,见该脚本注释) | Design System |
| pbxproj | 相对 base 新增的 `ios/**/*.swift` | 见下方第 2 条 | Design System 段末 |
| commit-format | `base..HEAD` 里每个非 merge commit | 见下方第 3 条 | 全局约束 |
| ios-tests | `ios/**` | `MANUAL`:在 Xcode 里跑 `QiCompassTests` | — |
| check-self | `tools/check.py`、`tools/backend_python.py`、`tools/tests/**` | `python3 -m unittest discover -s tools/tests` | — |

可以自动判断、目前只写在散文里的三条,做成检查:

1. **规则版本联动**:静态解析 `backend/app/models/compatibility.py` 的 `COMPATIBILITY_RULE_VERSION` 和 iOS `CompatibilitySnapshotStore.swift` 的 `expectedEngineRuleVersion`,两者必须相等(每次都查)。如果前者相对 base 变了,还要满足:`PROMPT_VERSIONS` 里 `compatibility_free` 和 `compatibility_paid` 都比 base 大,对应的三语模板文件都存在;同时输出 `MANUAL`,提醒跑 evalkit 真实 run
2. **新 Swift 文件登记**:相对 base 新增的 `ios/**/*.swift`,文件名在 `ios/QiCompass/QiCompass.xcodeproj/project.pbxproj` 里至少出现 4 次(BuildFile / FileReference / Group / Sources 各一次;现有文件实测正好 4 次)
3. **commit 格式**:`base..HEAD` 里每个非 merge commit 的 body,都要有分别以 `Why:`、`What:`、`Impact:` 开头的行(半角或全角冒号都算)

另外:

- `CLAUDE.md`「项目特定约束」开头加一段:提交前跑 `python3 tools/check.py`;下面各条规则是它的执行依据,改规则时要同步改映射表
- 测试放 `tools/tests/test_check.py`,用 `unittest`。被测函数接收「改动文件列表 / 文件文本 / commit message」作为参数,测试不改动真实仓库

**测试**:

- 映射:改动 `backend/app/models/entitlement.py` → 选中 sku-sync;改动 `site/src/content/` 下的文件 → 选中 site-build;只改动 `docs/x.md` → 不选任何代码检查
- 规则版本:两个版本号不相等 → FAIL;规则版本变了但 `compatibility_paid` 没变 → FAIL
- pbxproj:新增的文件名只出现 2 次 → FAIL,并点名该文件
- commit:body 缺 `Impact:` → FAIL,并给出 commit hash

**验收**:

- `python3 tools/check.py --list` 覆盖 `CLAUDE.md` 里每一条「改完要跑命令」的强制规则,以及 Design System 段的字体护栏。实施记录附一张「规则 → 检查 ID」对照表,两条流程规则在表里注明「不适用」
- `python3 tools/check.py --all` 在本分支上,除 `MANUAL` 外全部 `PASS`(实施记录附输出摘要)
- 上面四组测试全部通过

---

## 30.4 仓库瘦身:原始评测输出移出 HEAD,实验脚本冻结

**现状**:

- `docs/model-eval/` 有 3522 个跟踪文件,约 49MB。其中只有 9 个是给人读的报告,其余都是原始模型输出(`case_*/`、`results.jsonl`、`meta.json`、`lang_meta.json`、`blind-expert/` 等)。仓库里没有任何代码或文档引用这些原始文件,它们却让 clone、grep、IDE 索引都变慢,搜代码时还会被大量命中淹没
- `backend/spikes/` 本该是历史实验,却仍被现役代码 import,所以新人没法放心跳过它:
  - 2 个后端测试 import `backend/spikes/prompt_validation/run_v1_chain_spike.py`(它本身只是转发 evalkit 的函数)
  - promo 的 `tmp/promo-site/v1_chain.py` import 其中的 `_build_chart_json`、`_call_module`
  - promo 的 `tmp/promo-site/context_builder.py` import `backend/spikes/prompt_validation/run_spike.py` 的 `build_bazi_deep_context`

**改法**:

1. `docs/model-eval/`:只保留每轮目录下的 9 个直属文件,其余全部 `git rm`(历史里还在)。保留的是:
   - `20261022/REPORT.md`
   - `round2-20261024/` 下的 `BLIND-REVIEW.md`、`REPORT.md`、`SEALED_expert.json`、`SEALED_personal.json`、`SUMMARY-en.md`、`SUMMARY-zh.md`、`blind-rankings.json`、`personal-ratings.md`

   新建 `docs/model-eval/README.md`,写明两轮评测各是什么、结论在哪份报告、原始输出怎么取回:
   ```bash
   git checkout 96091cf -- docs/model-eval/round2-20261024/<目录>
   ```
   保留的报告里如果有指向已删文件的相对链接,在链接旁注明「原始输出已移出,见 README」
2. 后端测试改为直接从 evalkit import 同名函数,不再经过 spikes
3. promo:把 `_build_chart_json`、`_call_module`、`build_bazi_deep_context` **原样**复制到新文件 `tmp/promo-site/spike_helpers.py`(记得 `git add -f`),文件头注明「复制自 `backend/spikes/...`(`96091cf`)」,promo 改为从这里 import。只复制、只改 import,不改函数体
4. 新建 `backend/spikes/README.md`:说明这里是冻结的历史实验脚本,`app/`、`tests/`、`evalkit/`、`tools/`、promo 都不许 import 它,保留只为追溯当时的实验

**验收**:

```bash
git -c core.quotepath=off ls-files docs/model-eval | wc -l    # 10(9 个报告 + README)
git grep -nE "from spikes|import spikes|spikes\." -- backend/app backend/tests backend/evalkit tools tmp/promo-site   # 无结果
```

- backend pytest 用例数不变
- 用 backend venv 在 `tmp/promo-site/` 下 import `context_builder`、`v1_chain`、`promo_prompts` 三个模块都成功。promo 怎么找到 backend 包,看它现有的 `sys.path` 处理;如果 backend venv 缺 promo 自己的依赖(如 `jinja2`),就不 import `main`

---

## 30.5 `engine/verification.py` 改名 `engine/past_nodes.py`

**现状**:文件名是 verification(验证),内容其实是「命局节点句引擎」:为生肖屏「只属于你」挑一个过去的命局节点(`pick_past_node`,返回 `PastNode`;设计见 `docs/生肖屏节点句设计决策.md`)。新人按文件名会以为它是校验逻辑。

**改法**:

- `git mv backend/app/engine/verification.py backend/app/engine/past_nodes.py`
- `git mv backend/tests/test_verification.py backend/tests/test_past_nodes.py`
- 改 `backend/app/engine/bazi_engine.py` 和测试里的 import
- 文档里提到这个文件的地方一并改;`docs/tasks/` 下的历史记录不改

**验收**:

```bash
git grep -n "engine.verification\|engine/verification\|test_verification" -- ':!docs/tasks'    # 无结果
```

- pytest 用例数不变

---

## 30.6 删除遗留 prompt 模块(`bazi_deep` / `bazi_deep_free` / `bazi_deep_paid` / prompt 模块 `compatibility`)

**现状**:这 4 个模块是 v1 章节体系之前的接口,注释写的是「向后兼容老 App」。但 App 还没上线,当前 iOS 代码也不再请求它们。它们仍然散布在 `Module` Literal、`PAID_MODULES`、权益映射、`PROMPT_VERSIONS`、`REQUIRED_FIELDS`、`_LEGACY_TEMPLATES`(zh 回落)、约 150 行内联模板、温度表、context token 的 `deep` 族,以及三边同步检查里。新人第一个困惑就是「深度解析到底走 `bazi_deep_paid` 还是 M0–M7」。

### 第一步:前置确认(任一不成立就停下)

1. 当前 iOS 不再请求这 4 个模块:
   - `DeepAnalysisOrchestrator.runInterpretation`(默认 module `"bazi_deep"`)没有调用方:`git grep -n "runInterpretation(" -- ios/QiCompass/QiCompass/Features/DeepAnalysis` 无结果(只有注释提到它)
   - 合盘 ViewModel 显式传 `compatibility_free` / `compatibility_paid`(`CompatibilityViewModel.swift` 里有 `let module = hasEntitlement ? "compatibility_paid" : "compatibility_free"`)。列出 `CompatibilityOrchestrator.runInterpretation(` 的全部调用点(含测试),确认每一处都显式传了 `module:`;只要有一处生产代码依赖默认值 `"compatibility"`,就停下报告
   - `CompatibilityOrchestrator.cachedInterpretationIfFresh` 读的是本地缓存里的 alias 键,不请求后端,不影响本子任务(见待决策 D1)
2. 没有已分发的构建依赖这几个模块(用户动作 U2)。任务书默认按「上线前、无外部调用方」处理

### 第二步:逐处分类

这几个名字有三种含义,必须逐处判断,**不能整体替换**:

| 类别 | 例子 | 处理 |
|---|---|---|
| A. prompt 模块名(接口的 `module` 参数、模板、缓存键维度) | `PROMPT_VERSIONS["bazi_deep_paid"]`、`Module` Literal 里的项、`_LEGACY_TEMPLATES`、`_MODULE_FAMILY["bazi_deep"]` | 删除 |
| B. 权益名 / 计次池名 | `EntitlementModule` 的 `"bazi_deep"` / `"compatibility"`、`entitlement_base_module()` 的**返回值**、iOS 计次池 `"bazi_deep"`、`PRODUCT_MODULE_MAP` | 保留,一个字不改 |
| C. 功能名 / Tab 名 | iOS `RootTabView` 的 `"compatibility"`、个人页的显示名 | 保留 |

### 第三步:改后端

- `backend/app/models/interpret.py`:
  - `Module` Literal 去掉这 4 个
  - `PAID_MODULES` 去掉 `bazi_deep_paid` 和 `compatibility`
  - `_ENTITLEMENT_BASE_MODULE` 去掉以它们为**键**的项;值 `"bazi_deep"` / `"compatibility"` 保留(m2–m7 → `"bazi_deep"`,`compatibility_paid` → `"compatibility"`)
  - 相关注释同步改
- `backend/app/ai/prompts.py`,删除以下内容:
  - `PROMPT_VERSIONS` 和 `REQUIRED_FIELDS` 里的这 4 项;只为它们存在的字段子列表一并删除
  - `_LEGACY_TEMPLATES`,以及 `_load_template` 里的 zh 回落分支。删除后 zh 缺文件同样显式抛 `FileNotFoundError`
  - 常量 `_BAZI_DEEP_HEADER`、`BAZI_DEEP_TEMPLATE`、`BAZI_DEEP_FREE_TEMPLATE`、`BAZI_DEEP_PAID_TEMPLATE`、`BAZI_DEEP_SPECIAL_PATTERN_SUFFIX`、`BAZI_DEEP_UNKNOWN_HOUR_SUFFIX*`、`_COMPATIBILITY_LEGACY_HEADER`、`COMPATIBILITY_TEMPLATE`
  - `COMPATIBILITY_MODULES` 里的 `"compatibility"`
  - `render_prompt` 里只服务这些模块的后缀分支(从格、时辰未知),以及对应的 docstring
- `backend/app/ai/prompts/{zh,zh-hant,en}/`:删除只属于这 4 个模块的模板文件,包括 `_special_pattern_suffix_v*.md`。删之前先 grep `_special_pattern_suffix`,确认它只被 bazi_deep 系列使用
- `backend/app/config.py`:`MODULE_TEMPERATURES` 去掉这 4 项
- `backend/app/context_binding.py`:`_MODULE_FAMILY` 去掉这 4 项。如果 `deep` 族因此没人用了,连同只为它存在的字段镜像函数,以及 `build_chart_tokens` 里签发 `deep` token 的分支一起删除(`payload`、`v1` 不动)。排盘响应的 `context_tokens` 从此不再含 `"deep"` 键;iOS 只在已经死掉的 bazi_deep 分支里读它(30.11 清理)
- `backend/app/api/interpret.py`:`_COMPAT_POSTPROCESS_MODULES` 去掉 `"compatibility"`,以及其它只为这 4 个模块存在的分支
- `backend/app/ai/cache_key.py`、`backend/app/auth/account_deletion.py`、`backend/app/engine/term_translations.py`:先逐处分类再动,其中不少很可能属于 B 类

### 第四步:改工具和 promo

- `tools/check_prompt_sync.py`:规则 1 删掉 `bazi_deep` 项,即 iOS `PromptContextBuilder.build` 与 promo `build_bazi_deep_context` 的那组比对。规则 2、3 不变
- `tmp/promo-site`:promo 的「深度解析」页面仍在用 `bazi_deep_free` / `bazi_deep_paid`(`main.py` 里 `module = f"bazi_deep_{module_tier}"`,以及 `render_chart_qa_prompt`)。合盘页面用的是现役的 `compatibility_free` / `compatibility_paid`,不受影响。
  - 新建 `tmp/promo-site/legacy_prompts.py`(记得 `git add -f`),把 promo 需要的东西**原样冻结**进来:
    - 两个 zh 模板正文(`bazi_deep_free` v3、`bazi_deep_paid` v6),以基线提交上 `_load_template(m, "zh", PROMPT_VERSIONS[m])` 的返回值为准
    - 从格后缀、时辰未知后缀两个 zh 常量
    - 这两个模块的必填字段列表
    - `render_legacy(module, context)`:行为与基线的 `render_prompt(module, context)`(zh)完全一致,即先做必填校验,再 `format_map(_StrictFormatDict)`,最后按原条件追加从格 / 时辰未知后缀(条件照抄)
  - `promo_prompts.py` 里凡是对这两个模块调用 `render_prompt` / `_load_template` / `validate_context` / `BAZI_DEEP_SPECIAL_PATTERN_SUFFIX` 的地方,改走 `legacy_prompts`;其它模块仍然走 backend
  - 文件头注明:「冻结自 `96091cf`;backend 已删除这些模块,本文件不再与 backend 同步」

### 测试

- 后端测试里有 18 个文件、187 处命中这几个名字(`git grep -cE '"(bazi_deep|bazi_deep_free|bazi_deep_paid|compatibility)"' -- backend/tests`)。逐处分类处理:
  - B / C 类:不动,例如 `tests/entitlement/test_store.py`、`tests/test_entitlement_redeem.py` 里的权益模块名
  - A 类,且**测的就是遗留模块本身**:删除。例如遗留模板内容、zh 回落、bazi_deep 的从格 / 时辰后缀、`deep` 族及其 Swift 镜像 parity(`test_deep_token_parity_with_swift_style_context`)
  - A 类,但只是拿遗留模块**当例子**测通用行为(缓存、配额、付费闸、prompt_version、翻译白名单、错误码):换成现役模块,保持断言含义不变。免费的例子用 `m0_structure` 或 `compatibility_free`,付费的例子用 `m2_high_low` 或 `compatibility_paid`。复用 `tests/test_interpret_v1_modules.py` 和 `tests/fixtures/context_token_helper.py` 里现成的 context 与 token 构造,不要另写一套
  - commit 的 `Impact:` 里列出每个被删的测试函数及理由;被替换的列出「原模块 → 新模块」
- **promo 渲染不变性**(本子任务的硬性验收):先在**基线提交**上生成金标准,再改代码,改完重跑比对:
  1. 用 promo 自己的 context 构造,为 3 个固定盘生成 context:普通盘、从格盘(`day_master_strength == "special_pattern"`)、时辰未知盘。盘可以取 `backend/evalkit` 的 CASES 或测试 fixture,在脚本里写死
  2. 对每个盘 × {`bazi_deep_free`, `bazi_deep_paid`} × `length_tier` ∈ {`app`, `promo`} 记录渲染结果;再加上 `bazi_deep_paid_reality`(只有 promo 档)和 `render_chart_qa_prompt`(固定一个问题)
  3. 改完后用同一脚本重跑,输出必须逐字节相同。脚本放仓库外,不入库;实施记录写明选了哪几个盘、比对了多少条、是否全部一致

### 验收

```bash
git grep -nE '"(bazi_deep_free|bazi_deep_paid)"' -- backend tools tmp/promo-site ':!tmp/promo-site/legacy_prompts.py'   # 无结果
```

- `"bazi_deep"` / `"compatibility"` 剩下的命中逐条都属于 B / C 类。实施记录列出剩余命中及其分类
- 附录 A 快照与基线相比,只少了这 4 个模块(及 `deep` 族)相关的条目;其余集合、全部现役模板的 sha256 完全相同
- backend pytest 全绿,用例数的变化等于删除的测试数(替换的不算减少);`python3 tools/check_prompt_sync.py`、`python3 tools/check_sku_sync.py` PASS;`tests/test_context_binding.py` 全绿
- evalkit `--dry-run` 160/160,且 prompt.txt 与基线逐字节相同(附录 E)
- promo 渲染不变性脚本全部一致
- `CLAUDE.md`「context_token 绑定守护栏」:删掉对 `deep` 族和 `test_deep_token_parity_with_swift_style_context` 的描述(「五族」改为「四族」),其余不动;其它守护栏如提到 bazi_deep 的 prompt 模块,同步更新

---

## 30.7 prompt 模板只留一份正文

**现状**:

- `backend/app/ai/prompts.py` 里有一批内联常量,与现役 `.md` 文件逐字节相同:`COMPATIBILITY_FREE_TEMPLATE`、`COMPATIBILITY_PAID_TEMPLATE`、`_V1_SYSTEM_PROMPT`、`M0_STRUCTURE_TEMPLATE` … `M7_MANUAL_TEMPLATE` 等。线上只读 `.md`,这些常量只被测试使用(`tests/test_v1_prompt_render.py`、`tests/test_interpret_render.py`)。改模板时两边都得改,否则测试变红;「哪份才是真的」是新人的第一个困惑
- `PROMPT_VERSIONS` 的每个模块上方都堆着几十行版本历史,合计约 220 行,真正的数值淹没在注释里

**改法**:

1. 测试改为读 `.md`:`_load_template(module, "zh", PROMPT_VERSIONS[module])`,需要的话在测试里封装一个小 helper。断言内容不变。「`.md` 与常量逐字节相同」这类测试随常量一起删除,并列入 `Impact:`
2. 删除这些常量,以及只为拼接它们而存在的片段(如 `_COMPATIBILITY_HEADER`、`_M0_NEWLINE_ESCAPE_CHECK`、`_V1_LENGTH_HINT_LONG`)。每删一个先 grep,确认没有其它引用
3. `PROMPT_VERSIONS` 改成每个模块一行,可以带一句当前版本说明。历史原样移到新文件 `backend/app/ai/prompts/CHANGELOG.md`:按模块分节、时间倒序,内容照搬,不改写。`prompts.py` 顶部加一句:改模板 = 新建三语的 `{module}_v{N+1}.md` + bump 这里 + 在 CHANGELOG 记一条
4. 新建 `backend/app/ai/prompts/README.md`(不超过 40 行),写清楚:
   - 目录结构和寻址规则 `{language}/{module}_v{version}.md`
   - 哪个文件是现役的:`PROMPT_VERSIONS` 指向的那一份
   - 变体规则:`daily_fortune_unknown_hour` 与 `daily_fortune` 共用版本号
   - 旧版本文件为什么还留着:翻译防伪会按上游缓存行自己的版本重新渲染上游 prompt 来核对 hash(`render_prompt(prompt_version=...)`),见待决策 D2
   - 改模板要过哪些检查:三语同步、evalkit、check_prompt_sync
   - `daily_fortune_image` 在 `PROMPT_VERSIONS` 里但没有模板文件,它的版本号只用于缓存键(先核实再写)
5. 不删除任何 `.md` 文件(见待决策 D2)
6. `CLAUDE.md`「Prompt 回归守护栏」的触发条件,从「动了 `app/ai/prompts.py` 的 M0-M7 模板」改为「动了 `backend/app/ai/prompts/{zh,zh-hant,en}/m[0-7]_*.md`,或改变了 `render_prompt` 的渲染逻辑」。30.3 的映射表同步改

关于 evalkit 真实 run:本子任务删的常量线上不读,删除它们不改变任何渲染结果,附录 E 的 dry-run 逐字节相同就是证明,所以不属于「改模板」。环境里有 AI key 的话仍然可以跑一轮;没有就在实施记录写明,由用户确认(用户动作 U4)。

**验收**:

- `backend/app/ai/prompts/**/*.md` 没有任何改动,只新增了 `CHANGELOG.md` 和 `README.md`
- 附录 A 快照与 30.6 完成后的快照完全相同:版本号、必填字段、模板 sha256 全部不变
- evalkit `--dry-run` 与基线逐字节相同;pytest 全绿;`check_prompt_sync` PASS
- 实施记录写明 `prompts.py` 改动前后的行数

---

## 30.8 模块注册表:一处声明,其余派生

**现状**:一个模块的属性(付不付费、属于哪个 token 族、能否翻译、温度、章节上游……)散落在 5 个文件、约 20 个集合和字典里:

- `backend/app/ai/prompts.py`:`PROMPT_VERSIONS`、`COMPATIBILITY_MODULES`、`REQUIRED_FIELDS`、`V1_CHAIN_PRODUCER`、`_FIELD_CHAR_LIMITS`
- `backend/app/config.py`:`MODULE_TEMPERATURES`
- `backend/app/engine/term_translations.py`:`_V1_DEEP_MODULES`、`_COMPAT_FREE_PAID_MODULES`
- `backend/app/api/interpret.py`:`_COMPAT_POSTPROCESS_MODULES`、`_V1_SOURCE_WALK_DEPS`、`_REFUND_CONTRACT_EXEMPT_MODULES`、`_REFUND_FIDELITY_EXEMPT_MODULES`、`_TRANSLATE_COMPAT_MODULES`
- `backend/app/models/interpret.py`:`Module`(Literal)、`V1_MODULES`、`PAID_MODULES`、`_ENTITLEMENT_BASE_MODULE`、`V1_CHILDREN_MODULES`、`TRANSLATE_MODULES`
- `backend/app/context_binding.py`:`_MODULE_FAMILY`

加一个模块要改多处,漏掉一处,要么 KeyError,要么静默走错分支。读代码的人要把这些拼起来,才知道「m4_health 付不付费、能不能翻译、走哪个 token 族」。

**改法**:

1. 新建 `backend/app/module_registry.py`。用这个名字是为了不和 `app/models/` 混淆;文件只用标准库、不 import 任何 app 内模块,避免循环依赖。用 `@dataclass(frozen=True) class ModuleSpec` 描述每个模块,用 `MODULES: tuple[ModuleSpec, ...]` 列出全部模块,覆盖 `PROMPT_VERSIONS` 的所有键(含 `daily_ask`、`daily_fortune_image`、`translate` 这类不走 `/api/interpret` 的,用一个字段区分入口)
2. 字段只取「派生上面那些集合所必需」的,不多加。能从别的字段推出、并且语义上本来就是同一件事的,不加字段:写一行派生,再加一句注释说明为什么等价(例如「合盘后处理的模块 = compat 族」)。只是碰巧相等的,保留独立字段
3. 现有集合**保留原名、原位置**,改成从 `MODULES` 派生的一行表达式,调用方一处都不改。下面几类例外:
   - `PROMPT_VERSIONS` 留在 `prompts.py` 作为版本号的唯一来源,bump 流程不变;注册表不重复存版本号
   - `REQUIRED_FIELDS`、`V1_CHAIN_PRODUCER`、`_FIELD_CHAR_LIMITS` 是字段级的 prompt 契约,留在 `prompts.py`
   - `Module` 必须是静态 Literal(pydantic 和类型检查要用),继续手写
   - 以上例外都由下面的测试锁定与注册表一致
4. 新增 `backend/tests/test_module_registry.py`:
   - 名字唯一
   - `typing.get_args(Module)` 等于注册表里走 `/api/interpret` 的模块名集合
   - `PROMPT_VERSIONS` 的键等于注册表全部名字;`REQUIRED_FIELDS` 的键是其子集
   - 付费模块都有权益名,免费模块没有
   - 章节上游只引用 v1 模块,并且无环
5. `docs/ONBOARDING.md` 补一节「加一个模块要改哪里」:注册表、三语模板、`REQUIRED_FIELDS`、`PROMPT_VERSIONS`,其余自动派生

**验收**:

- 附录 A 快照与 30.7 完成后的快照**完全相同**
- pytest 全绿(新增的注册表测试计入用例数);`python3 tools/check_prompt_sync.py` PASS
- 各集合定义处只剩一行派生表达式。实施记录列出「集合 → 派生方式 / 例外理由」

---

## 30.9 注释瘦身(只动注释和 docstring)

**现状**:核心文件里注释和 docstring 占非空行的比例(附录 F 实测):

| 文件 | 行数 | 注释与 docstring 占比 |
|---|---|---|
| `backend/app/config.py` | 509 | 43% |
| `backend/app/ai/prompts.py` | 1530 | 41%(30.6、30.7 之后会下降) |
| `backend/app/api/interpret.py` | 2438 | 37% |
| `backend/app/engine/chart_builder.py` | 422 | 35% |
| `backend/app/models/interpret.py` | 434 | 30% |
| `backend/app/context_binding.py` | 711 | 23% |

注释里大量是评审过程的叙事,例如「2026-10-08 十六轮 neirong #3」「双 review 修复」「十四轮外评 #9」。读者想知道的「为什么这样写」被埋在「当时怎么改过来的」里。另有 27 处写着 `xxx.py:123` 式的行号引用,代码一改就失效(`git grep -nE "[A-Za-z_]+\.(py|swift|ts|mjs):[0-9]+" -- backend/app ios/QiCompass tools site/src site/scripts 'tmp/promo-site/*.py'`)。

**规则**:

- **保留**:为什么这样写(约束、不变量、安全理由、踩坑后的结论)、对外契约、反直觉的地方,以及指向设计文档的引用(写文档路径 + 小节名)
- **删除或压缩成一句结论**:评审轮次叙事、修复过程、已经不存在的旧方案对比、复述代码本身的注释
- **历史不丢**:commit message 和 docs 里已有记录。确实需要保留的决策背景,移到对应的设计文档(只追加,不改写)
- 行号引用改成「文件 + 符号名」
- 中文注释保持中文。**不改代码、不改字符串字面量、不改日志文案**

**范围**:上表 6 个文件,加上这些文件之外、Python / JS 里的行号引用。Swift 文件里的行号引用留到 30.11。

**验收**:

- 附录 C 以本子任务开始前的提交为 base,对所有改动过的 `.py` 文件输出 `OK`
- pytest 全绿,用例数不变
- 范围内的行号引用 grep 无结果
- 实施记录附改动前后的占比表(附录 F)。参考目标是 `interpret.py`、`prompts.py`、`config.py` 都降到 25% 以下,但这不是硬指标:**不要为了凑数字删有用的注释**

---

## 30.10 拆分 `backend/app/api/interpret.py`(纯搬移)

**现状**:一个文件 2438 行,里面有 3 个端点(解读 `interpret`、翻译 `interpret_translate`、章节反馈 `chapter_feedback`),外加配额、缓存校验、输出契约、合盘后处理、章节链防伪回溯。改任何一块都得先在两千多行里找边界。测试从这个文件 import 了大量私有名字。

**改法**:

1. 把 `interpret.py` 改成包 `backend/app/api/interpret/`。`__init__.py` 只做 `from .routes import router`(加 `__all__ = ["router"]`),`backend/app/main.py` 的 `interpret_api.router` 不用改。建议的拆分如下,具体按代码实际边界调整,每个文件尽量不超过 700 行:

   | 模块 | 内容 |
   |---|---|
   | `routes.py` | 3 个端点和请求级编排 |
   | `prompt_prep.py` | `_prepare_prompt_and_key` 及其辅助函数(`CLAUDE.md` 要求两个端点共用这一个函数,不许复制) |
   | `quota.py` | 免费每日计数、付费上限等配额逻辑 |
   | `cache_guard.py` | `_load_validated_cache_row` 等缓存校验 |
   | `output_contracts.py` | 输出校验、退款契约 |
   | `compat_postprocess.py` | 只属于合盘的后处理 |
   | `translate_chain.py` | 章节链回溯:`_extract_v1_output`、`_render_v1_upstream_prompt_hash`、两个预算常量、`_match_exact_v1_rows`、`_iter_v1_chain_branches`、`_verify_v1_chain_translation_source` |

2. 依赖方向:`routes` 依赖其它模块,其它模块之间不能形成环
3. **纯搬移**:函数体、常量值、docstring 一个字都不改,只调整 import。共享的可变状态(锁、进程内字典等)只能定义一次,别处 import,不许复制
4. 测试的 import 改到名字实际所在的子模块。`__init__.py` **不要**为了兼容旧路径而转发私有名字:被转发的名字收不到 monkeypatch,测试会因此静默失效
5. monkeypatch 要改到名字**被查找的位置**:
   - `"app.api.interpret.PAID_DAILY_LIMIT"`(2 处):改成 `quota.py` 里的那个名字
   - `interpret_module._V1_CHAIN_WALK_RENDER_BUDGET`(`tests/test_interpret_translate.py`):改成 `translate_chain` 模块
   - 每改一处都要确认 patch 真的生效:临时把被 patch 的值改坏,测试应该失败;确认后再改回来
6. logger 名会变成 `app.api.interpret.<子模块>`,是 `app.api.interpret` 的子 logger,所以 7 处 `caplog.set_level(..., logger="app.api.interpret")` 仍然有效。逐个确认这些测试通过;如果有测试断言 `record.name == "app.api.interpret"`,就改断言
7. `CLAUDE.md` 和 30.3 映射表里的 `app/api/interpret.py` 改成 `app/api/interpret/`

**验收**:

- 附录 D 以本子任务开始前的提交为 base:`move_check.py <base> backend/app/api/interpret.py backend/app/api/interpret/*.py` 输出 `OK`
- pytest 全绿,用例数不变;`python3 tools/check.py --all` PASS
- 实施记录列出每个新文件的行数和职责

---

## 30.11 iOS 死代码与过期注释清理(需要 macOS + Xcode)

**现状**:

- `DeepAnalysisOrchestrator.runInterpretation` 没有调用方(只有注释提到它),它是旧 `bazi_deep` 单文本解读的入口
- `PromptContextBuilder.build(response:request:)` 只被上面这个死函数和 3 个测试调用;`PromptContextBuilder.swift` 文件头还写着「必须覆盖后端 `REQUIRED_FIELDS["bazi_deep"]` 全部 40 个字段」
- `BaziDTOs.contextToken(forModule:)` 有一个 `"bazi_deep", "bazi_deep_free", "bazi_deep_paid"` 分支,读的是 30.6 之后后端不再签发的 `deep` token
- `CompatibilityOrchestrator.runInterpretation` 的参数默认值 `module: String = "compatibility"` 是旧 alias,所有调用方都显式传了 free / paid
- 12 处行号引用(`PromptContextBuilder.swift` 10 处、`PromptContextBuilder+Compatibility.swift` 1 处、`AssessmentCardGrid.swift` 1 处);`CompatibilityOrchestrator.swift` 里 `enum ForbiddenWords` 的注释说它在单独的文件里,实际不是

**改法**:

1. 删除 `DeepAnalysisOrchestrator.runInterpretation`,以及只被它使用的代码。动手时再 grep 一次,确认仍然没有调用方
2. 删除 `PromptContextBuilder.build(response:request:)`。仍被现役 builder 使用的共享 helper 保留,例如 `chartContext`、`hourUnknownPlaceholder`、`birthClockText`、`contextLabel`、`buildV1ChartJSON`、`buildCompatibility`、`buildDailyFortune`。`ios/Tests/Shared/DeepAnalysisViewModelFormTests.swift` 里的 3 个测试(`testPromptContextBuilderHourUnknownPlaceholders`、`testPromptContextBuilderDayAndYearAmbiguityPlaceholders`、`testPromptContextBuilderFullPillarsUnchanged`)这样处理:
   - 如果它们覆盖的占位逻辑在仍被现役 builder 使用的共享 helper 里,就改成通过那个现役入口测试
   - 否则删除,并写明理由
3. `BaziDTOs.contextToken(forModule:)`:删掉 bazi_deep 那个分支
4. `CompatibilityOrchestrator.runInterpretation`:去掉 `module` 参数的默认值,改为必填。编译错误会列出所有调用方,每一处都显式传 `compatibility_free` / `compatibility_paid`(含测试)。`cachedInterpretationIfFresh` 不动(见待决策 D1)
5. 注释:修正上面的过期描述;行号引用改成「文件 + 符号名」;`ForbiddenWords` 只改注释,不挪文件(新建 Swift 文件需要在 pbxproj 登记 4 处,不值得)
6. 本子任务预计不新建、不删除整个 `.swift` 文件。如果确实要删整个文件,同时删掉它在 pbxproj 里的 4 处登记

**验收**:

- Xcode 编译通过;`QiCompassTests` 全绿。实施记录写明改动前后的用例数
- `python3 tools/check_prompt_sync.py`、`python3 tools/check.py` PASS
- `git grep -n "bazi_deep_free\|bazi_deep_paid" -- ios/QiCompass` 无结果

---

## 30.12 (可选)iOS 常量改由后端生成(需要 macOS;用户同意 D6 之后才做)

**现状**:术语译名(`BaziTerms.swift` ↔ `backend/app/engine/term_translations.py`)、SKU → module 映射(`PurchaseManager.swift` / `EntitlementDTOs.swift` ↔ `backend/app/models/entitlement.py`)、v1 模块清单(`ModuleDefinitions.swift` ↔ 后端),都是两边各手写一份,再由检查脚本解析 Swift 源码来比对。

**改法**(D6 获批后):

- 新建 `tools/gen_swift_contracts.py`,只用标准库。它从后端单一来源生成 Swift 代码块,写进对应 Swift 文件里 `// BEGIN GENERATED (tools/gen_swift_contracts.py)` 与 `// END GENERATED` 之间的区域
- 相应的 `check_*` 脚本改为检查「重新生成后没有 diff」,不再解析 Swift 语法
- 不新建 Swift 文件(避免改 pbxproj)

**验收**:生成器幂等(连跑两次,第二次没有 diff);Xcode 测试全绿;`check_term_sync`、`check_sku_sync`、`check_prompt_sync` PASS。

---

## 30.13 设计文档:由服务端组装上下文(只写文档,不改代码)

**现状**:见「背景」第 1 条。这是接手成本最大的单一来源,但改动面跨后端、iOS 和缓存键,必须先有决策文档。

**改法**:新建 `docs/服务端上下文与章节链设计决策.md`,格式参考 `docs/后端部署设计决策.md`。内容:

1. **问题量化**,数字都要实测,不要估:
   - 因「客户端组装上下文」而存在的代码,包括 `backend/app/context_binding.py`、`interpret.py` 里章节链回溯的部分、iOS `PromptContextBuilder*.swift`、相关测试
   - 依赖这套机制的 `CLAUDE.md` 守护栏条目
2. **方案**:
   - A. 维持现状
   - B. 服务端组装:客户端只发 `content_hash`(缓存未命中时附出生信息)和 module;服务端确定性地重算命盘、组装上下文,章节链字段取自服务端自己的缓存行。context token 不再承担上下文完整性的职责,翻译防伪退化为按键查缓存
   - C. 服务端签发加密上下文:客户端只保存不透明的密文(`cryptography` 已在 `backend/requirements.txt` 里,不需要新依赖)。镜像格式化可以去掉,但状态仍由客户端持有
3. **逐项对比**:每个方案各删掉哪些代码和守护栏;迁移成本(上线前没有数据要迁);风险(服务端要保存还是重算命盘、出生信息的隐私处理、离线时的行为、iOS 本地缓存键是否改变);对 evalkit 和 promo 的影响
4. **推荐方案与分步实施切片**,每一步都要有可验证的验收标准
5. 写明:本文档只是决策草案,落地另行立项(待决策 D4)

**验收**:文档里引用的代码都写「文件 + 符号名」,并且都能找到;本 commit 只新增这一个 `.md` 文件。

---

## 待决策(实现方不做,由用户拍板)

> **2026-12-03 已全部拍板**:D1–D6 与用户动作 U2 / U4 / U5 的结论见文末「拍板记录(2026-12-03)」;下文保留拍板前的选项原文作对照,现状以文末记录为准。

- **D1 合盘「瞬时显示」预查永远不命中**:iOS `CompatibilityOrchestrator.cachedInterpretationIfFresh` 只读旧 alias 键 `"compatibility"`,而当前 App 只写 `compatibility_free` / `compatibility_paid`,所以预查永远落空。之后靠自动起链里的缓存检查兜底:命中后退还次数,净消耗为零。测试 `testOpenDetail_24h缓存命中_自动链零消耗` 的注释也确认了这一点。选项:
  - (a) 删掉预查:行为不变,因为它从来不命中
  - (b) 改读真实 module:属于行为变化,进入详情时能瞬时显示 24 小时内的解读,也不再走「先扣次数再退还」这一圈
  - (c) 维持现状
  - 建议 (b),属产品体验改进,需要确认
- **D2 旧版本 prompt 模板文件的去留**:`backend/app/ai/prompts/` 共 250 个文件,现役的只有 42 个,另有 61 个与上一版逐字节相同(只是为了让缓存失效而 bump 的)。删掉旧版本后,翻译防伪核对不了由旧版本上游生成的缓存行:这类翻译请求会返回 409,客户端改走重新生成,多花一次 LLM 调用。上线前删除没有代价。建议:上线前删除,之后 bump 一律 `git mv`;或者约定只保留上一版
- **D3 `.gitignore` 的 `tmp/` 规则**:`tmp/` 被整体忽略,但 `tmp/promo-site/`、`tmp/app-store-launch/`、`tmp/social-seeding/` 都有文件被跟踪,在这些目录里新建的文件会被静默忽略。选项:改成 `/tmp/*` 加白名单,或者把 promo 移出 `tmp/`(例如移到 `tools/promo-site/`)。改规则前先确认这些目录里没有本机密钥文件(如 `.env`)
- **D4** 30.13 设计文档的推荐方案是否立项实施
- **D5 是否改掉代码里的 `v1_` 前缀**(例如改成 `chapter_`):context token 的 `v1` 族名会随之改变,老 token 全部 403,重新排盘即可恢复。上线前做代价最低。建议暂不做,先靠 ONBOARDING 和术语表说明
- **D6 是否采纳 30.12**:iOS 常量改由脚本生成,生成结果入库。不引入新依赖,但会改变 iOS 的开发流程

## 用户动作

> 2026-12-03 更新:U2 / U4 / U5 已随拍板完成,U3 已完成;仅 U1 仍待用户。现状以文末「需要用户亲自做的事」为准。

- **U1**:把 v1 prompt 系统的设计源 `bazi-prompt-system-v1.md` 提交到 `docs/`(目前只在作者本机),之后 `prompts.py` 注释和 ONBOARDING 改为引用仓库内路径
- **U2**:30.6 开工前确认:没有已分发的 TestFlight / App Store 构建会请求 prompt 模块 `bazi_deep` / `bazi_deep_free` / `bazi_deep_paid` / `compatibility`
- **U3**:在 macOS 上执行 30.11(以及获批后的 30.12),并跑 Xcode 测试
- **U4**:确认 30.6、30.7 用「dry-run 逐字节一致」代替 evalkit 真实 run(这两步不改模板、不改渲染结果),或者在有 AI key 的环境补跑一轮
- **U5**:审阅上面的「待决策」D1–D6

## 验收(整体)

- 每个已完成子任务的验收全部满足;未完成或跳过的,在实施记录里写明原因
- 最后一个 commit 上 `python3 tools/check.py --all` 除 `MANUAL` 外全部 `PASS`
- backend pytest 全绿,用例数变化 = 删除的测试数 + 新增的测试数,每一项都写在对应 commit 的 `Impact:` 里
- evalkit `--dry-run` 160/160,prompt.txt 与基线逐字节相同
- `git grep -nE "/Users/[A-Za-z]+" -- ':!docs/model-eval' ':!docs/tasks'` 无结果

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。所有「强制」守护栏照常有效;30.3 之后由 `python3 tools/check.py` 统一执行
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播;不新增任何依赖;新脚本只用标准库
- 构建只用 `cd site && npm run build`
- 不改 0.1 第 6 条列出的禁止项

---

## 附录:临时校验脚本(不入库)

以下脚本都在 `96091cf` 上实测过:正例通过,反例能拦住。在仓库根执行。需要后端环境的,用 `backend/.venv/bin/python`(30.2 之后可以用 `$(python3 tools/backend_python.py)`),并设置 `JWT_SECRET_KEY`。

### 附录 A:模块注册表与现役模板快照(30.6–30.8)

`registry_snapshot.py` 输出各模块集合,以及「全部模块 × 三语」现役模板的 sha256。改动前后各跑一次,然后 `diff` 两份 JSON。基线上有 54 个模板条目,其中 11 个 `MISSING`:旧模块没有 en / zh-hant 模板,`daily_fortune_image` 没有任何模板。

```python
"""TASK-30 不变量快照。用法(仓库根):
  JWT_SECRET_KEY=snapshot-only backend/.venv/bin/python registry_snapshot.py OUT.json
"""
import hashlib, importlib, json, sys, typing
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "backend"))

NAMES = {
    "app.ai.prompts": ["PROMPT_VERSIONS", "COMPATIBILITY_MODULES", "REQUIRED_FIELDS",
                       "V1_CHAIN_PRODUCER", "_FIELD_CHAR_LIMITS"],
    "app.config": ["MODULE_TEMPERATURES"],
    "app.engine.term_translations": ["_V1_DEEP_MODULES", "_COMPAT_FREE_PAID_MODULES"],
    "app.api.interpret": ["_COMPAT_POSTPROCESS_MODULES", "_V1_SOURCE_WALK_DEPS",
                          "_REFUND_CONTRACT_EXEMPT_MODULES", "_REFUND_FIDELITY_EXEMPT_MODULES",
                          "_TRANSLATE_COMPAT_MODULES"],
    "app.models.interpret": ["V1_MODULES", "PAID_MODULES", "_ENTITLEMENT_BASE_MODULE",
                             "V1_CHILDREN_MODULES", "TRANSLATE_MODULES"],
    "app.context_binding": ["_MODULE_FAMILY"],
}

def norm(v):
    if isinstance(v, (set, frozenset)):
        return sorted(norm(x) for x in v)
    if isinstance(v, dict):
        return {str(k): norm(v[k]) for k in sorted(v, key=str)}
    if isinstance(v, (list, tuple)):
        return [norm(x) for x in v]
    return v

out = {}
for mod_name, names in NAMES.items():
    mod = importlib.import_module(mod_name)
    for n in names:
        out[f"{mod_name}.{n}"] = norm(getattr(mod, n))  # 名字不存在 = AttributeError,显式失败
mi = importlib.import_module("app.models.interpret")
out["app.models.interpret.Module(Literal)"] = sorted(typing.get_args(mi.Module))

prompts = importlib.import_module("app.ai.prompts")
tpl = {}
for module, version in sorted(prompts.PROMPT_VERSIONS.items()):
    for lang in ("zh", "zh-hant", "en"):
        try:
            text = prompts._load_template(module, lang, version)
            tpl[f"{module}/{lang}/v{version}"] = hashlib.sha256(text.encode()).hexdigest()
        except FileNotFoundError:
            tpl[f"{module}/{lang}/v{version}"] = "MISSING"
out["templates_sha256"] = tpl

Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
print(f"wrote {sys.argv[1]}: {len(out)} keys, {len(tpl)} templates")
```

30.6 删掉的名字或条目,会在 diff 里表现为删除,这是预期的。30.8 要求所有名字仍留在原位置(作为派生值),所以脚本不用改。30.10 之后 `app.api.interpret` 变成了包,本脚本不再适用,30.10 改用附录 D 校验。

### 附录 B:文档路径存在性(30.1)

```python
"""用法(仓库根):python3 doc_paths.py docs/ONBOARDING.md [更多 .md]
只查「像路径」的反引号片段:含 / 或以常见扩展名结尾,且不含空格。
含 * 的按 glob 展开,至少命中 1 个;`path:行号`、`file::Test` 会先去掉后缀再查。
"""
import glob, re, sys
from pathlib import Path

EXT = (".md", ".py", ".swift", ".json", ".mjs", ".ts", ".astro", ".sh", ".txt", ".yml", ".tsv", ".sqlite", ".otf")

def main() -> int:
    bad = []
    for doc in sys.argv[1:]:
        for tok in re.findall(r"`([^`\n]+)`", Path(doc).read_text(encoding="utf-8")):
            if " " in tok or tok.startswith(("http", "-", "$")):
                continue
            if "/" not in tok and not tok.endswith(EXT):
                continue
            path = re.sub(r":\d+(-\d+)?$", "", tok.split("::")[0])
            ok = glob.glob(path, recursive=True) if "*" in path else Path(path).exists()
            if not ok:
                bad.append(f"{doc}: `{tok}`")
    print("\n".join(bad) if bad else "OK: 全部路径存在")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
```

### 附录 C:只动注释与 docstring 的等价校验(30.9)

```python
"""用法(仓库根):python3 ast_equiv.py <base-ref> <file.py>...
比较 <base-ref> 版本与工作区版本:去掉模块 / 类 / 函数的 docstring 后,ast.dump 必须完全相同
(注释本来就不进 AST)。任一文件不同 → 打印文件名,exit 1。
"""
import ast, subprocess, sys

def normalized(src: str, label: str) -> str:
    tree = ast.parse(src, filename=label)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree, include_attributes=False)

def main() -> int:
    base, files = sys.argv[1], sys.argv[2:]
    if not files:
        raise SystemExit("用法: ast_equiv.py <base-ref> <file.py>...")
    bad = []
    for f in files:
        old = subprocess.run(["git", "show", f"{base}:{f}"], capture_output=True,
                             text=True, check=True).stdout
        new = open(f, encoding="utf-8").read()
        if normalized(old, f"{base}:{f}") != normalized(new, f):
            bad.append(f)
    for f in bad:
        print(f"AST 不等价(改到了代码,不只是注释): {f}")
    print("OK" if not bad else f"FAIL: {len(bad)} 个文件")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
```

### 附录 D:拆文件「纯搬移」校验(30.10)

```python
"""用法(仓库根):python3 move_check.py <base-ref> <旧文件路径> <新文件1.py> [新文件2.py ...]
把 <base-ref> 里旧文件的每个顶层语句(import / `logger = ...` / `router = ...` 除外)
与新文件集合的顶层语句逐条比对(不区分 docstring):每条必须在新文件里恰好出现一次,
新文件里也不能多出旧文件没有的顶层语句。exit 0 = 纯搬移。
"""
import ast, subprocess, sys
from collections import Counter

SKIP_TARGETS = {"logger", "router"}

def strip_doc(node):
    for n in ast.walk(node):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            b = n.body
            if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                    and isinstance(b[0].value.value, str):
                n.body = b[1:] or [ast.Pass()]
    return node

def top_level(src: str, label: str) -> Counter:
    tree = strip_doc(ast.parse(src, filename=label))
    out = Counter()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id in SKIP_TARGETS for t in targets):
                continue
        out[ast.dump(node, include_attributes=False)] += 1
    return out

def describe(dump: str) -> str:
    return dump[:120] + ("…" if len(dump) > 120 else "")

def main() -> int:
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    base, old_path, new_files = sys.argv[1], sys.argv[2], sys.argv[3:]
    old_src = subprocess.run(["git", "show", f"{base}:{old_path}"], capture_output=True,
                             text=True, check=True).stdout
    old = top_level(old_src, old_path)
    new = Counter()
    for f in new_files:
        new += top_level(open(f, encoding="utf-8").read(), f)
    missing, extra = old - new, new - old
    for d in missing:
        print("旧文件有、新文件没有(或次数变少):", describe(d))
    for d in extra:
        print("新文件多出(新增或重复定义):", describe(d))
    ok = not missing and not extra
    print(f"OK: {sum(old.values())} 个顶层语句全部恰好搬移一次" if ok
          else f"FAIL: 缺 {sum(missing.values())} / 多 {sum(extra.values())}")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
```

### 附录 E:evalkit dry-run 渲染比对(30.6–30.10)

dry-run 不调用 AI,会对 20 个盘 × 8 个模块渲染 prompt,写到 `<输出目录>/case_XX/<module>/prompt.txt`。输出目录必须是新目录(runner 拒绝复用已有 `results.jsonl` 的目录)。基线可以用 worktree 在旧提交上跑,venv 共用:

```bash
mkdir -p /tmp/task30
git worktree add /tmp/task30/base <基线提交>
VENV_PY="$PWD/backend/.venv/bin/python"
(cd /tmp/task30/base/backend && JWT_SECRET_KEY=dry-run-only "$VENV_PY" -m evalkit.runner --dry-run --output-dir /tmp/task30/dry_base)
(cd backend && JWT_SECRET_KEY=dry-run-only "$VENV_PY" -m evalkit.runner --dry-run --output-dir /tmp/task30/dry_after)
diff -r -x meta.json -x results.jsonl /tmp/task30/dry_base /tmp/task30/dry_after && echo IDENTICAL
git worktree remove /tmp/task30/base
```

`meta.json` 和 `results.jsonl` 含时间戳与耗时,要排除;`prompt.txt` 和 `chart.json` 必须完全相同。在 `96091cf` 上连跑两次,结果实测一致。

### 附录 F:注释与 docstring 占比(30.9)

```python
"""用法:python3 prose_ratio.py <file.py>... 输出每个文件的注释与 docstring 占非空行的比例。"""
import ast, io, sys, tokenize

def ratio(path):
    src = open(path, encoding="utf-8").read()
    lines = src.splitlines()
    prose = {t.start[0] for t in tokenize.generate_tokens(io.StringIO(src).readline)
             if t.type == tokenize.COMMENT}
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            b = node.body
            if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                    and isinstance(b[0].value.value, str):
                prose.update(range(b[0].lineno, b[0].end_lineno + 1))
    nonblank = [i for i, l in enumerate(lines, 1) if l.strip()]
    p = sum(1 for i in nonblank if i in prose)
    return len(lines), p, p / max(1, len(nonblank))

for f in sys.argv[1:]:
    n, p, r = ratio(f)
    print(f"{f}: lines={n} prose_lines={p} prose_ratio={r:.0%}")
```

---

# 实施记录(2026-12-02 ~ 12-03,分支 `task/task30-simplify`,worktree `.worktrees/renwu`)

## 环境

- macOS(Darwin 25.5.0)+ Xcode 26.6;backend venv 借主仓 `backend/.venv`(30.2 后经 `python3 tools/backend_python.py` 解析,自动带 `arch -arm64`)。
- 基线 `e760ec6`(任务书所在提交;`git diff --stat 96091cf e760ec6 -- backend tools tmp/promo-site` 为空,代码同 `96091cf`)。
- 30.1–30.3 由上一会话完成,本次接手时逐项复核验收(见各条);30.4–30.13 本次完成。
- 机械校验脚本放 `/tmp/task30/`(不入库):附录 A 快照、附录 C AST 等价、附录 D 纯搬移(含只允许相对 import 层级差异的归一化版)、附录 E dry-run 比对、promo 渲染不变性、pytest 逐文件计数、iOS 测试跑法。

## 逐子任务

| 子任务 | commit | 验收证据 / 偏差 |
|---|---|---|
| 30.1 文档纠错 + ONBOARDING | `b3e7f18` | 复核:三条 grep 无结果;`git diff --stat b3e7f18~1 b3e7f18 -- . ':!*.md'` 为空;附录 B 对 `docs/ONBOARDING.md` OK(96 行 ≤ 250) |
| 30.2 统一 venv 定位 | `d41b84a` | 复核:`/Users/` 与 `arch -arm64` 两条 grep 无结果;`QICOMPASS_BACKEND_PYTHON=/nonexistent/python` 显式 ValueError 并报出路径;`python3 tools/export_site_terms.py` 幂等(`git status` 干净);`python3 -I site/tests/test_s02.py` 9 过 / 0 跳过 |
| 30.3 `tools/check.py` | `ee04db7` | 复核:`--list` 覆盖全部「改完要跑命令」规则(对照表见下);`--all` 除 MANUAL / city-db NOT-RUN 外全 PASS;`tools/tests` 全过 |
| 30.4 仓库瘦身 | `fdc91d5` | 前一会话 commit 自带:pytest 1640 → 1638(删 2 个 spike 自身函数的测试);`docs/model-eval` 跟踪文件 10 个 |
| 30.5 `verification.py` → `past_nodes.py` | `044832a` + `1e0a35c` | **实施偏差**:`044832a` 只把新文件入库,旧文件删除留在暂存区 → HEAD 新旧并存、用例数虚高 20;按 0.1 第 2 条不改写历史,用 `1e0a35c` 补提删除,pytest 回到 1638 |
| 30.6 删遗留 prompt 模块 | `be27423` | 前置确认:`DeepAnalysis` 下 `runInterpretation(` 零调用方;合盘唯一调用点显式传 `module:`。**接手现场修正**:前一会话误删两个与 deep 族无关的测试(`test_v1_token_parity_with_ios_style_chart_json`——CLAUDE.md 点名的 parity 锁、`test_payload_token_matches_chart_payload_shape`),已恢复;两个无人用的 helper 与一处文不对题的 docstring 修正;验收 grep 残留 2 处改为通用锁;`legacy_prompts.py` 未 `git add -f`,已补。pytest 1638 → 1614(-25 删 / +1 增,逐条在 commit body);附录 A vs 基线 0 新增 / 190 删除,全是 4 模块(+deep 族)条目;附录 E 160/160 逐字节相同;promo 渲染不变性 19 条 sha256 一致(盘:普通 1990-03-15 14:30 北京男 / 从格 1903-12-01 00:30 / 时辰未知 1990-03-15 上海女)。**发现**:基线上 promo 自身 context 构造对时辰未知盘抛 AttributeError(`true_solar_time=None`),两边一致;时辰未知后缀分支用探针(同盘 hour_known=True 建 context 再置 `day_master_strength`)覆盖,free\|app 带后缀、paid 不带 |
| 30.7 模板只留一份正文 | `ed343b7` | `prompts.py` 1206 → 462 行;CHANGELOG 289 行(注释原样搬运,节内倒序);README 36 行;`M0_V9_EXAMPLE_PHRASES` 保留(evalkit grounding 消费);删 1 替 1 测试,1614 不变;附录 A 同 30.6;附录 E 逐字节相同;CLAUDE.md 守护栏触发改为 `.md` 文件 + `render_prompt` 逻辑,`check.py` 映射无需改 |
| 30.8 模块注册表 | `eedd9d5` | `backend/app/module_registry.py`(ModuleSpec 7 字段,paid 为派生属性);14 个集合改为派生表达式、3 处例外留原处(对照见 commit body);+7 测试(1614 → 1621);附录 A 同 30.7;附录 E 逐字节相同;ONBOARDING 加「加一个模块要改哪里」;顺带修正 30.6 写错的 docstring(`daily_ask` 不在 `Module` Literal)。清单外仍手写:`V1_NEEDS_USER_INPUT`(可从 REQUIRED_FIELDS 用户输入字段推但口径不稳) |
| 30.9 注释瘦身 | `472dcac` | 附录 C(base `eedd9d5`)12 个文件 OK;行号引用 17 处改「文件 + 符号名」(Swift 内留 30.11);附录 F 前→后:config 43→38%、prompts 56→51%、interpret 37→34%、chart_builder 35→34%、models/interpret 31→30%、context_binding 25→24%,共删 205 行。**未到 25% 参考线**:剩余为契约 / 安全理由 / 配额与缓存键不变量,按任务书「不为凑数字删有用注释」止步 |
| 30.10 拆 `interpret.py` | `eb725c8` | 包 `backend/app/api/interpret/`:`__init__` 48 / routes 785 / translate_chain 457 / output_contracts 311 / quota 282 / prompt_prep 219 / compat_postprocess 189 / cache_guard 108;依赖 routes → 其余,其余无环。附录 D 原版:差异 = 恰好 6 个带函数内相对 import 的函数 + `__init__` 的 `__all__`(任务书要求);归一化版(只允许 ImportFrom 相对层级差)排除 `__init__` → **OK:59 个顶层语句全部恰好搬移一次**。pytest 1621;附录 E 逐字节相同;`check.py --all` 除 MANUAL / city-db NOT-RUN 外 PASS;monkeypatch 三处负向验证(改无效位置 / 改坏值 → FAIL)。**实施偏差**:① 原版附录 D 把嵌套 ImportFrom 算进函数体,「只调整 import」必被报差异;② routes.py 785 行超「尽量 700」(translate 端点约 400 行编排不可拆;`chapter_feedback` 因 main.py 只挂 `interpret_api.router` 留在 routes)。`api/daily_ask.py` 生产代码也从 `.interpret` import 私有 helper,改到子模块 |
| 30.11 iOS 死代码与过期注释 | `edcdf87` | 删 `DeepAnalysisOrchestrator.runInterpretation`、`PromptContextBuilder.build(response:request:)` 与独占的 `formatShensha`、`contextToken(forModule:)` 的 bazi_deep 分支;合盘 `runInterpretation` 的 `module` 改必填(唯一调用方本就显式传);12 处行号引用改符号名;3 个测试改为经现役入口 `chartContext` 测(占位逻辑在共享 helper)。Xcode 26.6 编译通过,`QiCompassTests` **876 passed / 0 failed**(改动前同 876);`check_prompt_sync` PASS;三条验收 grep 无结果;无新建 / 删除 .swift,pbxproj 零改动 |
| 30.12 iOS 常量由后端生成 | — | **跳过**:当时待决策 D6 未拍板(2026-12-03 D6 已拍板采纳,另行立项,见下「拍板记录」) |
| 30.13 服务端上下文设计文档 | `6d2b295` | `docs/服务端上下文与章节链设计决策.md`(164 行):§1 行数全部实测(生产 ~1740 / 测试 ~5950,逐文件);推荐 B1 + S1-S5 切片;只新增这一个文件;代码引用「文件 + 符号名」全部可找到 |

## 规则 → 检查 ID 对照表(`python3 tools/check.py --list`)

| `CLAUDE.md` 规则 | 检查 ID |
|---|---|
| commit 三段式 body | `commit-format` |
| prompt 三边一致性 | `prompt-sync` |
| 城市数据库 | `city-db`(GoldenQueriesTests 为 MANUAL,并入 `ios-tests`) |
| Prompt 回归守护栏 | `evalkit-dry`(冒烟)+ `evalkit-real`(MANUAL:有 AI key 的环境跑真实 run) |
| 三语模板 / 术语同步守护栏 | 模板:`template-parity`;术语:`term-sync` + `songti`(该表也在思源宋体字集里) |
| SKU→module 映射 | `sku-sync` |
| 官网内容守护栏 | `site-build`(链尾含 seo / 缺字)+ `site-launch` + `site-future` + `site-node-tests`;「构建只用 `npm run build`」为流程规则——`site-build` 的执行命令就是它 |
| 官网 SEO 守护栏 | `site-seo-tests` + `site-og-fonts` + `site-build` |
| 引擎规则版本 × 合盘 prompt 版本联动 | `rule-version`(静态比对两个版本号;bump 时提示 evalkit 真实 run) |
| context_token 绑定守护栏 | `context-binding` |
| SwiftData(最低 iOS 17.2 / D1 设计) | **不适用**(设计约束,无「改完要跑的命令」) |
| Design System:任何 UI 决策先读 `DESIGN.md` | **不适用**(流程规则,无命令) |
| Design System:新 .swift 文件 pbxproj 4 处登记 | `pbxproj` |
| Design System:思源宋体子集护栏 | `songti`(`--verify`)+ `songti-manual`(Swift 字面量查不到,MANUAL) |
| iOS 测试(Xcode) | `ios-tests`(MANUAL,需 macOS + Xcode) |
| `tools/check.py` 自身 | `check-self` |

## 整体验收

- backend pytest:基线 1640 → **1621**(-2 为 30.4 删 spike 测试,-25/+1 为 30.6,-1/+1 为 30.7,+7 为 30.8;每一项在对应 commit 的 `Impact:`)。
- evalkit `--dry-run` 160/160,`prompt.txt` / `chart.json` 与基线逐字节相同(30.6–30.10 每步都跑)。
- 附录 A 快照:30.7、30.8、30.9 三步与上一步完全相同(30.10 起包化,改用附录 D)。
- 最后一个 commit 上 `python3 tools/check.py --all`:除 MANUAL(`evalkit-real` / `ios-tests` / `songti-manual` 为 `--all` 无条件提示)与 **city-db NOT-RUN**(本 worktree 与主仓都没有 GeoNames 缓存,需 `alternateNamesV2.zip` 数百 MB 下载;本分支未动城市库任何文件)外全部 PASS。
- `git grep -nE "/Users/[A-Za-z]+" -- ':!docs/model-eval' ':!docs/tasks'` 无结果。

## 拍板记录(2026-12-03)

「待决策」D1–D6 与用户动作 U2 / U4 / U5 于 2026-12-03 逐题拍板:

| 项 | 拍板 | 要点 / 代价 |
|---|---|---|
| **D4 / D4a** 服务端组装上下文 | 立项实施,**B1 服务端重算 + 组装** | 生成请求带出生信息,后端重算命盘并核对 `content_hash` 相等(不等 → 422);不存盘、不落库,保住「后端对命盘无状态」;删约 1600 行生产代码与对应测试;按 `docs/服务端上下文与章节链设计决策.md` S1-S5 推进 |
| **D4b** 链选择 | **(a) 409 让手机重生成** | 手机回传的 `parent_fingerprint` 只作选择提示;后端缓存里找不到对应 M0 行 → 409 `STALE_SOURCE`,走既有重新生成路径;手机看到的 M0 与后端用的保证同版 |
| **D1** 合盘瞬显预查 | **(b) 改读真实键** | `CompatibilityOrchestrator.cachedInterpretationIfFresh` 从 legacy 键 `compatibility` 改读 `compatibility_free` / `compatibility_paid`;不再走「先扣次数再退还」;相关测试同步改 |
| **D2** 旧版本模板文件 | **上线前全删,之后 `git mv`** | `backend/app/ai/prompts/` 三语目录拍板时有 244 个模板文件(任务书 D2 写的 250 个是 30.6 删遗留模板前的数),上线前删到只剩现役 42 个(`backend/app/ai/prompts/README.md` / `backend/app/ai/prompts/CHANGELOG.md` 不动);`tools/check.py` 加「目录里只允许现役版本」检查,防忘 `git mv` 直接新建又堆回来 |
| **D6** iOS 常量由后端生成(30.12) | **采纳,立项** | 新建 `tools/gen_swift_contracts.py`,从后端单一来源生成 Swift 代码块(`// BEGIN GENERATED` 区);检查脚本改为「重跑生成无 diff」;不新建 Swift 文件、不改 pbxproj |
| **D3** `tmp/` 忽略规则 | **改规则加白名单** | `.gitignore` 的 `tmp/` 改 `/tmp/*` + 白名单 `tmp/promo-site/` / `tmp/app-store-launch/` / `tmp/social-seeding/`;动手改规则前须复查 `tmp/` 下无 `.env` / `.p8` / `.pem`(2026-12-03 预查主仓与 worktree 均无) |
| **D5** `v1_` 前缀 | **D4 落地时顺手改** | B1 的 S4 拆旧路径时把 `v1_` 改 `chapter_`(token 族名随 token 退役,无失效问题);窗口期靠 ONBOARDING 名称对照 |
| **U2** 已分发旧构建 | **确认没有** | 30.6 删除遗留模块保持原样,不加兼容层 |
| **U4** evalkit 真实 run | **接受 dry-run 替代** | 30.6 / 30.7 不改现役模板,160 份 prompt 与基线逐字节相同 |
| city-db GeoNames 缓存 | **暂不下载** | 等真要改城市库时再下;`check.py --all` 的 city-db 保持 NOT-RUN(环境状态,非 FAIL) |
| 推 main | **已推** | 2026-12-03 `origin/main` = 本地 main = `1be6d4b` |

拍板 ≠ 授权实施:各项动手须用户明说;2026-12-03 用户已说「按 1-2-3-4 开始」——顺序:① 本记录入库 ② D4 按 S1 起步 ③ D2 / D3 / D6 独立小批次 ④ U1。顺序未含 D1(改读真实键),何时动手待用户明说;D5 绑在 D4 的 S4。

U1(提交 `bazi-prompt-system-v1.md` 设计源)仍待用户。

**拍板落地记录(2026-12-04)**:D4 / D4b / D1→见 `docs/服务端上下文与章节链设计决策.md`(S1–S4 已合 main;**D1 已于 2026-12-05 落地**,见 §6.4);D5 随 S4 落地(后端 snake 标识,见设计文档 §6.2);**D2 已落地**(三语目录 244 → 42,只留现役版本;`tools/check.py` 新增 `template-current` 项;`render_prompt` 去掉按指定版本取模板的参数,链字段选行遇旧版本上游行直接排除);**D3 已落地**(`.gitignore` 改 `/tmp/*` + 三目录白名单,`tools/tests/test_check.py::test_tmp_gitignore_whitelist` 锁定;改前复查 `tmp/` 下无 `.env` / `.p8` / `.pem`);**D6 已落地**:`tools/gen_swift_contracts.py` 把后端单一来源写进 `BaziTerms.swift`(术语表 10 张)/ `EntitlementDTOs.swift`(SKU / module 常量)/ `ModuleDefinitions.swift`(`ModuleID` case 列表 + `requiredChainFields`)的 `// BEGIN GENERATED` 区——改后端后跑 `python3 tools/gen_swift_contracts.py` 写回,`--check` 无 diff 由 `tools/check.py` 的 `swift-contracts` 项与 `check_term_sync` / `check_sku_sync` / `check_prompt_sync` 的 iOS 侧规则共用;条目锚定的注释保留,手写区(旺衰 UI 词汇 / 柱位 / xijiMethods / romanization / `dependencies`)仍人工维护;细节见 CLAUDE.md 三条守护栏。

## 需要用户亲自做的事

- **U1** 提交 `bazi-prompt-system-v1.md` 设计源到 `docs/`(目前 `prompts.py` 与 ONBOARDING 仍写「尚未入库」)。
- **U2** ~~确认没有已分发的构建在请求旧模块~~ → **2026-12-03 已确认没有**,30.6 保持原样。
- **U3** 已完成:30.11 在 macOS + Xcode 26.6 上实施并跑过 `QiCompassTests`(876 全绿)。
- **U4** ~~确认用 dry-run 代替 evalkit 真实 run~~ → **2026-12-03 已接受**(两步不改模板、不改渲染结果)。
- **U5** ~~审阅待决策 D1–D6~~ → **2026-12-03 已逐题拍板**(30.13 的推荐与 D4a / D4b 子项见设计文档 §5),结论见上「拍板记录(2026-12-03)」。
- **city-db**:**2026-12-03 拍板暂不下载**;等真要改城市库时执行一次 `python3 tools/build_city_db.py` 下载 GeoNames 缓存。
- 合并与推送:双 review 3 轮收敛后(`01c2b46`,Three Check 发现 19 / 修 19,code-review-expert 发现 8 / 修 5,
  3 项 P3 列 concerns),分支 15 个 commit 于 2026-12-03 以 `--no-ff` 合入 main(`8095002`);~~**未推送 origin**~~ → **2026-12-03 已推送**,`origin/main` = 本地 main = `1be6d4b`。

## 实施中发现的坑(供后来者)

- **`backend/app/engine/term_translations.py` 的全部 CJK 字符(含注释)都在站点 TC 字体硬性集里**(`tools/build_site_fonts.py` 的 `scan_hard_chars` 整文件收录):在该文件改注释引入新字(本次「适用」的「适」)会让 `build_site_fonts --verify` FAIL,要么重建字体链,要么改措辞避开。
- Python 3.8+ 的 `FunctionDef.lineno` 指向 `def` 行,装饰器在 `decorator_list` 里——按 `lineno` 切源码会丢装饰器(30.10 首版把 `@router.post` 全丢,157 个 404)。
- `from __future__ import annotations` 下注解不求值,symtable 看不到注解里的名字——按 symtable 生成 import 头要单独补注解名。
- 附录 D 原版把函数内嵌套 ImportFrom 算进函数体 AST;包化后局部相对 import 层级 +1 是「只调整 import」的必然结果,需用归一化版校验。
- iOS 测试跑法见记忆要领:UDID destination + `pipefail` + `-parallel-testing-enabled NO` + 独立 `-derivedDataPath`(拷兄弟 DerivedData 的 `SourcePackages`)+ `-skipPackageUpdates`。

