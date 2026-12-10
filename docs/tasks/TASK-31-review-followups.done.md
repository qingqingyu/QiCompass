# TASK-31 审查跟进:测试隔离 / content_hash 护栏 / 翻译核验降耗 / 退次数口径 / 检查口径 / iOS 截断 / 文档收尾

> 来源:2026-12-08 对 `e760ec6..4e8d28a` 的代码审查(TASK-30 落地、D4 B1 服务端组装 S1–S5、2026-12-05 拍板批),加上 2026-12-09 写本任务书时补充核实的一个 hash 设计问题(见「背景」第 1 条)。本任务书所在提交只加文档,代码基线仍是 `4e8d28a`。优先级 P2:建议在后端部署(S4)前做完 31.1–31.5。D1–D6 已于 2026-12-09 逐题拍板,见「拍板记录」:D3、D5 并入本任务(31.2、31.4),其余由后续任务实施。
>
> **目标**:修掉审查发现的不一致和重复计算,补上缺失的护栏。**除 31.4 按 D5 收窄退次数豁免外,不改对外行为**:prompt 渲染结果、`content_hash` 公式、后端字段上限都不变。用户可见的变化有两处:31.4,M1–M3 / M6 / M7 输出不合格时也退当天次数;31.6,iOS 的输入截断改为同时满足后端的码位上限,含较多 emoji 的称呼不会再被后端拒绝。
>
> **结构**:7 个子任务,按编号顺序做,每个子任务单独 commit。31.1 先把测试修绿,之后每个 commit 都要让全部检查保持通过:做到一半停下,已完成的部分也能直接合入。
>
> **环境**:31.6 需要 macOS + Xcode,没有就跳过,并在实施记录里写明;其余子任务在 Linux 容器里就能完成。
>
> **完成协议**:文末追加「# 实施记录」,文件改名为 `TASK-31-review-followups.done.md`;需要用户亲自做的事单独列在实施记录末尾。「拍板记录」里标为「后续任务」的决定(D1、D1 补充、D2、D4、D6),本任务不做。

## 背景:审查发现了什么

D4 B1 之后,手机只发出生信息,服务端每次重新排盘、核对 `content_hash`,再组装 prompt。安全模型逐条对过代码,是成立的:先核对 hash 再查权益;M0 的 prompt 不含用户自由文本;其余上游章必须能按现役模板重新渲染、对上缓存键才会被采用;翻译按源语言重建完整缓存键后精确核对原文。问题集中在三处:

1. **`content_hash` 成了绑定,但它既不唯一,也不保证可复现,而且没有任何护栏**。
   - 不唯一:hash 按「墙钟 2 小时时辰桶」算,命盘却按精确到分钟的真太阳时排。真太阳时校正会把时辰边界移进桶里:北京 1990-03-15 生于 13:05 和 13:50,hash 完全相同,时柱却分别是庚午、辛未(附录 A2 可复现)。桶内每一分钟组装出的命盘上下文也都不同,因为里面有精确到分钟的 `meta.birth_local` 和 `meta.true_solar_time`。
   - 不保证可复现:hash 里有一项是系统 tzdata 给出的历史 UTC 偏移,而部署镜像的 tzdata 不固定版本。
   - 没有护栏:仓库里没有任何测试锁定具体的 hash 值;设计文档把 hash 变化描述成「换了一张盘」。
2. **服务端重算带来的 CPU 开销里,有一部分可以直接去掉**:合盘有一次排盘结果没人用;翻译原文核验对每个候选根都重新排一次盘,最多 16 次。
3. **双端口径、文档与代码不一致**:iOS 按字符截断,后端按码位限长;「链字段违约 → 503 + 退次数」只对 M0 成立,而锁定「M0 会退」的那条测试已在 D4 S4 随文件删除;`check.py` 在新检出的仓库里把环境缺失报成 FAIL 或 PASS,提交格式检查则永远报 PASS(从未真正执行);pytest 9.2 下全量有 3 个失败。

遇到任务书没写到的情况,按这条判断:**只消除不一致、重复计算和缺失的护栏,不改变对外行为**。凡是要改行为的,写进实施记录,交给用户拍板。

---

## 0. 执行须知(开工前读完)

### 0.1 规则

1. 先读 `CLAUDE.md` 全文。本任务书与 `CLAUDE.md` 冲突时,以 `CLAUDE.md` 为准:停下来,把冲突写进实施记录,不要自行取舍。(31.2、31.4、31.7 会改 `CLAUDE.md` 里与代码不符的句子,这不算冲突。)
2. 在独立分支上开发:分支名按你所在环境的要求,没有要求就用 `task-31-review-followups`;基于包含本任务书的提交。不直接提交 `main`,不改写历史,不 force push。
3. commit 标题用 `<type>(<scope>): TASK-31.N <标题>`,例如 `test(backend): TASK-31.1 改 app.state 一律显式保存与写回`。body 必须有 `Why:` / `What:` / `Impact:` 三段(`CLAUDE.md` 全局约束)。
4. 不新增任何依赖。新写的代码和测试只用标准库与仓库已有的依赖。
5. 错误显式传播:不写空 `except`,不用默认值掩盖失败。环境缺失要报「未执行」,不能伪装成通过。
6. **禁止改动**。任何子任务都不许碰下面这些;如果某一步看起来非改不可,停下来报告:
   - prompt 模板正文和任何 prompt 的渲染结果;`PROMPT_VERSIONS`、`COMPATIBILITY_RULE_VERSION`、`XIJI_RULE_VERSION`、iOS `expectedEngineRuleVersion`
   - `content_hash` 的计算公式(`backend/app/core/content_hash.py` 里的 payload)和时区解析规则(`backend/app/core/tz_resolution.py`)。31.2 只改该文件的 docstring
   - 退次数规则:`_REFUND_FIDELITY_EXEMPT_MODULES` 的取值,以及各项每日上限。`_REFUND_CONTRACT_EXEMPT_MODULES` 只在 31.4 按 D5 改,其他子任务不碰
   - 后端请求字段的 `max_length`(31.6 只改客户端);`_MAX_SOURCE_ROOTS` 的值
   - iOS 版本号、站点内容(`site/src/content/**`)、权益 / SKU 名
7. 本任务书里的行号以 `4e8d28a` 为准,只作定位参考;动手前按符号名搜索。
8. 附录里的脚本是临时工具:放在仓库外(例如 `/tmp/task31/`),**不要提交**。它们都已在 `4e8d28a` 上实测可用。

### 0.2 环境准备

```bash
python3 -m venv backend/.venv                          # .venv 已在 .gitignore
backend/.venv/bin/pip install -r backend/requirements.txt
(cd backend && .venv/bin/python -m pytest -q)          # 新装环境是 pytest 9.2:3 个已知失败,31.1 修
(cd site && npm ci)                                    # site-build / site-launch / site-node-tests 要用(Node 22 实测可用)
python3 -m pip install --user fonttools brotli         # site-og-fonts / songti 两项要用;装给运行 tools/check.py 的那个 python3
```

- 单独运行、会 import 后端代码的脚本(附录 A、B,`python -m app.hash_selfcheck`)需要环境变量 `JWT_SECRET_KEY`,随便给个字符串即可(import 链会读 `app.config`)。pytest 由 `backend/conftest.py` 自动设置。
- macOS:直接用已有的 `backend/.venv`;Rosetta(x86_64)终端里要加 `arch -arm64` 前缀,或用 `python3 tools/backend_python.py` 打印出的命令。

### 0.3 基线(`4e8d28a`,Linux 容器实测,2026-12-08)

| 检查 | 结果 |
|---|---|
| backend pytest,pytest 9.2.0(新装环境的默认版本) | 1641 passed / 3 failed(`tests/test_health.py` 的 3 条,31.1 修) |
| backend pytest,pytest 9.1.1 | 1644 passed |
| `python3 tools/check.py --all`(已 `npm ci`、已装 fontTools) | 除 backend-tests(同上)和 city-db 外全部 PASS 或 MANUAL。city-db 是 NOT-RUN:GeoNames 原始数据没下载,2026-12-03 已拍板暂不下载 |
| `python -m evalkit.runner --dry-run` | 160/160 |
| iOS QiCompassTests | 869(实现方在合并说明里报告的数,本次没有复核) |
| 环境 | Python 3.13.18;系统 tzdata `2026e`(`/usr/share/zoneinfo/tzdata.zi` 首行) |

测试数只允许因「新增测试」而增加。删除或合并任何测试,都要在该 commit 的 `Impact:` 写明原因。

### 0.4 遇到这些情况就停下

停下后写进实施记录,不要自己变通:

- 31.2 你算出的金样本 hash 与附录 A1 表里的值不一致。这说明你的环境(tzdata / Python)与审查环境算出的 hash 不同,恰好是本任务要暴露的问题。记下双方的 tzdata 版本、Python 版本和不一致的用例,**不要**拿你的值直接入库
- 任何改动让 prompt 渲染结果或缓存键发生变化(附录 C 的 dry-run 比对出现差异,或者缓存键相关的既有测试失败)
- 31.3 发现同一个请求里,不同根对应的基础 context 确实可能不同
- 31.4 发现现有的退次数行为与本任务书的描述不符(例如 M1 契约失败其实退了)
- 需要碰 0.1 第 6 条里的禁止项

---

## 总览

| 子任务 | 内容 | 阶段 | 环境 | 风险 | 依赖 |
|---|---|---|---|---|---|
| 31.1 | 测试改 `app.state` 一律显式保存与写回(pytest 9.2 下全绿) | A 测试与工具 | Linux | 低 | — |
| 31.2 | content_hash 金样本 + 部署前自检命令 + 写明 hash 的已知边界 | B 后端 | Linux | 低(只加测试、命令和文档) | 31.1 |
| 31.3 | 删掉合盘的重复排盘;翻译原文核验每个请求只排一次盘 | B | Linux | 低 | 31.1 |
| 31.4 | 退次数:按 D5 把豁免收窄到 M4 / M5,补回 HTTP 层测试,三处文字与代码一致 | B | Linux | 低(多退的次数受每日退款上限约束) | 31.1 |
| 31.5 | `tools/check.py`:环境缺失一律报 NOT-RUN;修掉 seo 与 commit-format 两个假通过 | A | Linux | 低 | — |
| 31.6 | iOS 输入截断同时满足后端的码位上限 | C iOS | macOS + Xcode | 低 | — |
| 31.7 | 文档收尾:测试基线、D5 改名遗漏 | D 收尾 | 任意 | 无 | 31.1–31.6 |

---

## 31.1 测试改 `app.state` 一律显式保存与写回

**现状**:

- 三处测试用 `monkeypatch.setattr` 直接改 `app.state` 的属性:
  - `backend/tests/test_ai_router.py:184` 和 `:217`(`ai_client`,带 `raising=False`)
  - `backend/tests/test_account_deletion.py:633`(`user_store`)
- Starlette 的 `State` 把属性存在内部字典 `_state` 里,实例 `__dict__` 里没有这些名字。pytest 9.2 为修 #10644,改成从实例 `__dict__` 取「旧值」(`_pytest/monkeypatch.py` 的 `setattr`),于是认定这些属性原本不存在,还原时直接 `delattr` 删掉。
- 连锁结果:之后 `backend/conftest.py` 的 `interpret_client` 等 fixture 用 `getattr(app.state, "ai_client", None)` 保存到的就是 None,teardown 时再把 None 写回;最终 `tests/test_health.py` 的 3 个用例在 `backend/app/api/health.py:39` 读 `ai_client.provider` 时报 AttributeError。
- pytest 9.1.1 全过,9.2.0 稳定 3 failed。`backend/requirements.txt` 写的是 `pytest>=8.0`,新装环境默认装到 9.2,新人第一次跑测试看到的就是红的。
- 仓库里已有正确写法:`backend/conftest.py` 的 `interpret_client`(约 160–173 行)和 `tests/test_daily_ask_api.py:123-139`,都是先保存、在 `finally` 里写回。

**改法**:

1. 在 `backend/tests/fixtures/` 新建一个小工具(例如 `app_state.py`),提供上下文管理器,在测试体内使用:
   ```python
   @contextmanager
   def patched_app_state(**values):
       """临时替换 app.state 的属性,退出时按原样写回(原来没有的就删掉)。

       不要用 monkeypatch.setattr(app.state, ...):State 把属性存在 _state 字典里,
       pytest 9.2 起 monkeypatch 还原时会把属性删掉,污染后续测试(TASK-31.1)。
       """
   ```
   用上下文管理器而不用 fixture,是为了让写回发生在测试体结束时,早于任何 fixture 的 teardown。做成 fixture 的话,它和 `interpret_client` 的 teardown 先后取决于参数顺序,可能把 mock 留在 `app.state` 上。
2. 三处改用它。只改替换方式,断言和测试意图不变。
3. 不改 `requirements.txt` 的 pytest 版本约束。

**验收**:

```bash
(cd backend && .venv/bin/python -m pytest -q)        # pytest 9.2.x:1644 passed,0 failed
mkdir -p /tmp/task31 && backend/.venv/bin/pip install -q --target /tmp/task31/pt91 "pytest==9.1.1"
(cd backend && PYTHONPATH=/tmp/task31/pt91 .venv/bin/python -m pytest -q)   # pytest 9.1.1:同样全绿
backend/.venv/bin/python - <<'EOF'      # 不再有 monkeypatch 直接改 app.state(含跨行写法)
import pathlib, re
pat = re.compile(r"monkeypatch\.setattr\(\s*(?:\w+\.)?app\.state\s*,")
hits = [str(p) for p in pathlib.Path("backend/tests").rglob("*.py") if pat.search(p.read_text())]
print(hits or "OK")
EOF
```

- `monkeypatch.setattr(app.state.cache, ...)` 这种改 state 里某个对象的属性的写法不受影响,不用改(例如 `tests/test_interpret_server_context.py:515`)

---

## 31.2 content_hash 金样本、部署前自检、写明已知边界

**现状**:

- D4 B1 起,每个付费请求都由服务端用出生信息重算 `content_hash`,与手机存的值比对,不等就返回 422 `BIRTH_HASH_MISMATCH`。权益、服务端与手机两级缓存、章节链都以它为键。
- hash 含 `utcoffset_minutes`(`backend/app/core/content_hash.py:104`、`:122`),也就是系统 tzdata 对该历史钟面时刻给出的 UTC 偏移。tzdata 每年发布多个版本,其中不时会修订历史时期的偏移数据;修订一旦覆盖到某位用户的出生时刻,这位用户的 hash 就会变。
- 部署镜像不固定 tzdata 版本:`backend/Dockerfile:22-25` 是 `FROM python:3.12-slim` 加 `apt-get install tzdata`,每次重建都可能换版本。而且 `tests/` 不进镜像(`backend/.dockerignore`),在 Mac 上跑测试验证的是 Mac 的 tzdata,验证不到生产镜像。
- 仓库里没有任何测试断言具体的 hash 值。
- hash 一旦变化:老用户的付费请求全部 422,手机引导「重新排盘」,重排后拿到新 hash,挂在旧 hash 上的权益和缓存都对不上。没有任何测试或告警会提示。
- 另一个已知边界(本任务不修,D1 已拍板由后续任务修):同一个 hash 可能对应时柱不同的两张盘(附录 A2)。现有文档没有写这一点,而且有两句不准确:`content_hash.py` 模块 docstring 说「同区同时辰仍共享」,`docs/服务端上下文与章节链设计决策.md` §6.4 第 3 条说「指纹变化 = 换了一张盘」。

**与拍板的关系**:D1(hash 精确到分钟)和 D2(手机存 UTC 偏移)会改 hash 公式,由后续任务实施。本子任务仍按现行公式做:后续任务改公式时有意重算金样本,自检让这次变化显式可见。D3 拍板为「只在发版步骤里跑」,与下面第 3 步一致。

**改法**:

1. 新建 `backend/app/hash_selfcheck.py`。放在 `app/` 下,才会进生产镜像:
   - 内含金样本:附录 A1 的 14 个用例(出生输入、期望 hash、期望 UTC 偏移分钟数),用 Python 字面量写死,不要运行时生成;另记生成它们时的环境(tzdata 版本、Python 版本)
   - `check() -> list[str]`:对每个用例走 `app.context_assembler.compute_chart`(与生产同一个入口,时区解析也包含在内),返回不一致用例的说明;全部一致返回空列表
   - 命令行入口 `python -m app.hash_selfcheck`:全部一致退出码 0;否则逐条打印「用例名 / 期望与实际 hash / 期望与实际 UTC 偏移 / 当前 tzdata 版本 / `zoneinfo.TZPATH`」,退出码 1
   - tzdata 版本从 `zoneinfo.TZPATH` 下的 `tzdata.zi` 首行或 `+VERSION` 文件读;读不到就写 `unknown`,不要抛异常(它只是诊断信息,不是检查本身)
   - 只用标准库;不要 import `app.main`,以免触发模块加载时的启动逻辑
2. 新建 `backend/tests/test_hash_selfcheck.py`:断言 `check() == []`;再加一条反例:改掉一个期望值后,`check()` 返回的说明里含用例名、两组偏移和 tzdata 版本。
3. `docs/后端部署设计决策.md` §5「发版流程」:在 `docker compose up -d` 之前加一步,在新镜像里跑自检:
   ```
   docker compose run --rm --no-deps api python -m app.hash_selfcheck    # 退出码非 0 就停,不要上线
   ```
   D3 已拍板:不接进服务启动流程,只在发版步骤里跑。
4. 文档写明已知边界:
   - `backend/app/core/content_hash.py` 模块 docstring:在「同区同时辰仍共享」后补一句:墙钟桶内的真太阳时可能跨时辰,同一个 hash 可能对应时柱不同的盘,见 TASK-31 D1。只改 docstring,公式不动
   - `docs/服务端上下文与章节链设计决策.md` §6.4 第 3 条:把「指纹变化 = 换了一张盘」改为列出 hash 变化的三种来源(用户改了出生信息 / 服务端 tzdata 变化 / hash 公式变化),再写上「同 hash 不同盘」的边界,指向 TASK-31 的 D1、D2 和 `app/hash_selfcheck.py`
   - `CLAUDE.md`「服务端组装 · hash 即绑定守护栏」补一句:hash 金样本与部署前自检在 `backend/app/hash_selfcheck.py`,由 backend-tests 覆盖(不新增 check.py 映射)

**验收**:

```bash
(cd backend && .venv/bin/python -m pytest -q tests/test_hash_selfcheck.py)
(cd backend && JWT_SECRET_KEY=x .venv/bin/python -m app.hash_selfcheck; echo "exit=$?")   # exit=0
```

- 14 个用例的 hash 与附录 A1 表逐个相同;不同就按 0.4 停下
- 反例:临时把 `hash_selfcheck.py` 里任一期望 hash 改一位,命令退出码为 1,输出含用例名和 tzdata 版本;然后改回
- `python3 tools/check.py` 的 backend-tests 项 PASS(新测试包含在全量 pytest 里)

---

## 31.3 删掉合盘的重复排盘;翻译原文核验每个请求只排一次盘

**现状**:

1. `backend/app/context_assembler.py:403` 的 `result_b = compute_chart(req_b)` 是死代码:到 `:419` 之前没有被用到,`:419` 又算一次并覆盖。合盘每次请求,B 盘实际排了 3 次(`:403`、`compute_compatibility` 内部一次、`:419`)。
2. 翻译原文核验 `verify_server_translation_source`(`backend/app/api/interpret/server_context.py:332`)对每个源语言 M0 根各调用一次 `resolve_server_context`(`:354`),每次都从出生信息重新排盘(`_assemble_context` → `compute_chart`,`:144`)。同一个请求里出生信息不变,每次排出的结果完全相同。根数上限是 16(`_MAX_SOURCE_ROOTS`,`:49`)。
3. 实测(附录 B,M1 翻译、伪造原文、注定 409):1 个根约 70–160 ms;16 个根约 0.9–1.4 s,绝大部分花在排盘上(每次约 55 ms);同一请求只排一次盘时,16 个根约 100 ms。
4. 根数可以被刻意堆高:同一个 hash 桶里每换一分钟出生时刻,M0 的 prompt 就不同(见 31.2 的已知边界),各自落一行缓存,成为一个新根。免费额度(每天 150 次)以内就能堆到上限。之后每个注定失败的翻译请求都要花约 1 s CPU,而核验失败(409)不计入每日额度;生产机只有 2 核。D1(hash 精确到分钟)落地后,每个 hash 只对应一张盘,这种堆法随之消失;请求限流已拍板为应用内令牌桶(D4),也由后续任务做。本子任务只去掉与根数成正比的重复排盘。

**改法**:

1. 删掉 `context_assembler.py:403` 这一行。保留 `:419`(上方注释说明了为什么展示字段要走这条路径)。
2. 翻译核验改为每个请求只组装一次基础 context:
   - 把 `resolve_server_context` 拆成两步:组装基础 context(`_assemble_context`,含 hash 核对),以及「在给定的基础 context 上补链字段、产出请求」。例如新增内部函数 `_resolve_with_base(request, language, cache, base_context)`,`resolve_server_context` 改为「组装 + 调用它」,对外行为不变。
   - `verify_server_translation_source` 在循环外组装一次基础 context,每个根传入一份 `copy.deepcopy`(补链字段会修改这个 dict,根与根之间不能互相污染)。无链模块(M0 / daily_fortune)同样只组装一次。
   - 不要做跨请求的缓存(`functools.lru_cache` 之类):那会把出生信息留在进程内存里,还会让 hash 核对被绕过。
3. 测试(加在 `tests/test_translate_birth_chain.py` 或 `tests/test_interpret_server_context.py`;先写测试,确认它在改动前失败):
   - 造 N(≥3)个源语言 M0 根行,用 monkeypatch 给 `app.api.interpret.server_context.compute_chart` 计数,调用 `verify_server_translation_source`,断言计数为 1(改动前是 N)
   - 用 monkeypatch 给 `app.context_assembler.compute_chart` 计数,调用一次 `compat_context`,断言计数为 2(改动前是 3)
   - 已有的翻译、合盘、服务端组装测试一条都不改,全部通过

**验收**:

```bash
(cd backend && .venv/bin/python -m pytest -q tests/test_context_assembler.py tests/test_interpret_server_context.py \
    tests/test_translate_birth_chain.py tests/test_interpret_translate.py)
python3 tools/check.py      # context-assembly 项 PASS
```

- 附录 B 探针:16 个根时排盘次数为 1
- 附录 C:evalkit dry-run 与改动前逐字节相同

---

## 31.4 退次数:按 D5 把豁免收窄到 M4 / M5,补回 HTTP 层测试,三处文字与代码一致

**D5(2026-12-09 拍板)**:章节输出不合格(返回 503)时,只有 M4 / M5 不退当天次数,M0–M3 / M6 / M7 和 daily_fortune 都退,仍受每日退款上限(`REFUND_DAILY_LIMIT`,默认每天 5 次)约束。理由:D4 B1 之后,M1–M3 / M6 / M7 的 prompt 只含服务端数据(盘面,加服务端缓存里由 M0–M3 / M6 产出的上游字段),用户没法故意让它们输出不合格;只有 M4 / M5 带用户自由文本(M4 的 `current_concern`,M5 的 `assets_summary` / `preference`)。M4 / M5 的输出没有下游消费,不会把用户文本带进别的章节。

这条推翻了 `docs/维持不修决策评审-2026-10-08.md` 附表第 5 条的「驳回」:当时驳回的前提是「m1-m3/m6/m7 的链式字段同为客户端注入的 context」,D4 B1 之后已不成立。

**现状**:

- 章节输出违反 JSON 契约或链字段契约(`_validate_chapter_json` / `_validate_chain_fields`)时返回 503。退不退当天的次数,由 `backend/app/api/interpret/routes.py:204` 决定:模块不在 `_REFUND_CONTRACT_EXEMPT_MODULES` 里才退。这个集合等于 `CHAPTERS_WITH_UPSTREAM`(`backend/app/api/interpret/quota.py:291`),所以 **M0 和 daily_fortune 退,M1–M7 不退**。
- 链字段由 M0、M1、M2、M3、M6 产出(`backend/app/ai/prompts.py:189` 的 `CHAPTER_CHAIN_PRODUCER`),其中 M1 / M2 / M3 / M6 违约,走的都是「503,不退」。
- 但有三处文字写的是「503 + 退次数」,没有区分模块:
  - `CLAUDE.md`「服务端组装 · hash 即绑定守护栏」最后一条(约 122 行)
  - `docs/服务端上下文与章节链设计决策.md` §6.4 第 5 条(约 247 行)
  - `backend/app/api/interpret/output_contracts.py:85`(`_validate_chain_fields` 的 docstring)
- 测试缺口:
  - 「M0 契约失败会退」原本由 `test_quota_refunded_on_contract_failure` 锁定。它在 `tests/test_context_binding.py` 里,D4 S4(`f00ae62e`)整文件删除时一起删了,没有补回。`tests/test_interpret_translate.py:1299` 的 docstring 还在引用这条已不存在的测试。
  - 生成侧链字段校验的测试(`tests/test_interpret_server_context.py` 约 231–290 行)只覆盖 M0,而且都没有断言退不退。
  - 「M1 / M2 契约失败不退」有测试(`tests/test_interpret_translate.py:1299`、`:1438`),但 docstring 里的理由还是旧路径的(「链式字段是客户端自由文本」「context 由 token 绑定」),D4 B1 之后已不成立。
  - 集合取值本身由 `tests/test_module_registry.py:141` 锁定。

**改法**:

1. 先写测试,确认它们在改集合之前按预期失败(走 birth 路径,参数化;读当日计数的写法照抄 `tests/test_interpret_translate.py:1320-1331`):
   - M0 输出缺链字段 → 503,当日计数回到 0(退了)。改集合前后都应通过
   - M0 输出半截 JSON → 503,退了(补回被删的那条)。改集合前后都应通过
   - M1 输出缺链字段(例如缺 `one_leverage`)→ 503,退了。改集合前失败
   - M4(带 `current_concern`)输出半截 JSON → 503,当日计数为 1(没退)。改集合前后都应通过
   - 可选:M6 缺 `leverage` → 503,退了;M5 半截 JSON → 503,没退
2. 改集合:`backend/app/api/interpret/quota.py` 的 `_REFUND_CONTRACT_EXEMPT_MODULES` 从 `CHAPTERS_WITH_UPSTREAM` 改为 `CHAPTERS_NEEDING_USER_INPUT`(定义在 `backend/app/models/interpret.py:85`,即 `{"m4_health", "m5_wealth"}`)。同步改两处注释,写明现行理由(见上面的 D5):集合上方的注释(约 277–290 行),以及 `backend/app/api/interpret/routes.py` 约 199–203 行的注释。`_REFUND_FIDELITY_EXEMPT_MODULES` 和各项上限不变。
3. `tests/test_module_registry.py:141` 改为断言 `_REFUND_CONTRACT_EXEMPT_MODULES == CHAPTERS_NEEDING_USER_INPUT`。
4. `tests/test_interpret_translate.py:1299`、`:1438` 两条测试的结论随 D5 反转:改名为 `test_m1_contract_failure_refunded` / `test_m2_contract_failure_refunded`,断言改成退了(M1 免费桶净计数 0;M2 付费桶净计数 0),docstring 写现行理由,删掉对已删测试的引用。
5. 三处文字统一改成:「503;退当天次数,M4 / M5 除外(`_REFUND_CONTRACT_EXEMPT_MODULES`,理由见 `quota.py` 注释;受每日退款上限约束)」。
6. `docs/维持不修决策评审-2026-10-08.md` 附表第 5 条:按该文档已有的写法,在原文后追加「〔2026-12-09 拍板推翻:D4 B1 后链字段取自服务端缓存,豁免收窄到 m4/m5,见 TASK-31 D5〕」。原文不删。

**验收**:

```bash
(cd backend && .venv/bin/python -m pytest -q tests/test_interpret_server_context.py tests/test_interpret_translate.py \
    tests/test_module_registry.py)
git grep -n "503 + 退次数" -- CLAUDE.md docs backend ':!docs/tasks'     # 无结果
git grep -n "test_quota_refunded_on_contract_failure\|contract_failure_injected_not_refunded" -- backend   # 只剩新补的测试本身(如果沿用了旧名字)
git grep -n "_REFUND_CONTRACT_EXEMPT_MODULES.*=" -- backend/app          # 取值为 CHAPTERS_NEEDING_USER_INPUT
```

- `Impact:` 写明用户可见变化:M1–M3 / M6 / M7 输出不合格时也退当天次数

---

## 31.5 `tools/check.py`:环境缺失一律报 NOT-RUN,修掉两个假通过

**现状**:`check.py` 约定「环境缺东西 → NOT-RUN,并注明怎么补」(`tools/check.py` 文件头),但在新检出、还没跑 `npm ci` 的仓库里:

- `site-build` 正确报 NOT-RUN(`tools/check.py:372-373` 先检查 `site/node_modules`)
- `site-launch` 报 FAIL:`site/tests/test_launch.py` 里有用例要跑 astro 构建,找不到命令(exit 127)
- `site-node-tests` 报 FAIL:`site/tests/*.test.mjs` 依赖 `node_modules` 里的包
- 反过来,`site-seo-tests` 在 `site/dist` 不存在时报 PASS:`site/tests/test_s06.py:65-67` 打印 SKIP 后以退出码 0 结束,`check.py` 照单全收。什么都没跑,却显示通过

新人第一次跑 `check.py`,会看到几个其实只是环境没装好的红项,外加一个假绿项。

另一个假绿项(2026-12-09 记录拍板结果时发现,与环境无关):**`commit-format` 永远报 PASS「无新 commit」,三段式规则从未被 `check.py` 执行过**。
- 原因:`run_commit_format`(`tools/check.py:435`)从 `run_cmd` 返回值的 `output` 字段解析 `git log`;但 `run_cmd` 成功时只把输出的最后一行放进 `detail`,`output` 留空(`:175-177`,`output` 只在失败时保留)。于是一个 commit 也解析不出来。
- 测试只覆盖了解析之后的 `check_commit_bodies`,没覆盖 `run_commit_format`。
- 复现:HEAD 是非 merge 提交时,`(cd tools && python3 -c "import check; print(check.run_commit_format('HEAD~1'))")` 仍输出「无新 commit」。
- 用同一规则直接检查 `e760ec6..00acd2b6` 的 33 个非 merge 提交,没有问题;修好后不会把既有提交报红(默认基准是与 origin/main 的 merge-base,本来也只查分支上的新提交)。

**改法**:

1. 把「需要 `site/node_modules`」的前置检查提成一个函数,`run_site_build` / `run_site_launch` / `run_site_node_tests` 共用;缺失时返回 `NOT_RUN`,补法同为 `cd site && npm ci`
2. `run_site_seo_tests`:`site/dist` 不存在时直接返回 `NOT_RUN`(补法:`cd site && npm run build`,或与 site-build 同批跑),不再调用 `test_s06.py`。`test_s06.py` 自身的 SKIP 行为不改(它也会被单独调用)
3. 在 `tools/tests/test_check.py` 加测试:把判定用的根目录指向一个没有 `site/node_modules`、也没有 `site/dist` 的临时目录(或 monkeypatch 判定函数),断言这四项都是 NOT-RUN,不是 FAIL 也不是 PASS
4. 顺手检查其余检查项有没有同类问题(依赖缺失时报 FAIL 或 PASS);有的照同样方式改,写进 commit 的 `What:`
5. `run_commit_format` 改为拿到 `git log` 的完整 stdout:直接用 `subprocess.run`,或给 `run_cmd` 加一个保留完整输出的参数。不要改 `run_cmd` 对其他检查的默认行为;`git log` 失败仍报 FAIL。`check.py` 里目前只有这一处在成功路径上读 `output`,改完再 grep 确认一遍
6. 在 `tools/tests/test_check.py` 加 `run_commit_format` 的测试:在临时 git 仓库里造一个缺 `Impact:` 的提交,断言返回 FAIL;造一个三段齐全的提交,断言返回 PASS,且 detail 是「1 个 commit 三段式齐全」

**验收**:

```bash
(cd tools && python3 -m unittest discover -s tests)    # 与 check.py 的 check-self 项同一跑法
mkdir -p /tmp/task31 && mv site/node_modules /tmp/task31/node_modules.bak
python3 tools/check.py --all; mv /tmp/task31/node_modules.bak site/node_modules
#   site-build / site-launch / site-node-tests 显示 NOT-RUN(⊘),不是 FAIL(✗)
```

- 没有 `site/dist` 时 `run_site_seo_tests()` 返回 NOT-RUN、不是 PASS:由第 3 步的单元测试覆盖(`check.py` 没有只跑单项的参数)
- HEAD 是非 merge 提交时,`(cd tools && python3 -c "import check; print(check.run_commit_format('HEAD~1'))")` 输出「1 个 commit 三段式齐全」,不再是「无新 commit」

---

## 31.6 iOS 输入截断同时满足后端的码位上限(需要 macOS + Xcode)

**现状**:

- iOS 的 `String.count` / `prefix(n)` 按字符(grapheme cluster)计;后端 Pydantic 的 `max_length` 按码位(Python `len()`)计。一个 emoji 可能由多个码位组成,例如 👨‍👩‍👧‍👦 是 1 个字符、7 个码位。
- 合盘称呼:iOS 限 20 个字符(`CompatibilityViewModel.swift:2395-2399` 的 `clampedPartnerAlias`;输入框 `PartnerBirthForm.swift:117-118` 又写了一遍同样的截断),后端 `name_a` / `name_b` 限 40 个码位(`backend/app/models/interpret.py:137-138`)。实测 6 个 👨‍👩‍👧‍👦(共 42 个码位)后端返回 422;iOS 把合盘的 `INVALID_INPUT` 当终态 `.rejected`,只显示「请求未被接受」,不给重试,用户也看不出是称呼的问题。`CLAUDE.md` 说「后端 40 作为防线」,这个前提并不成立。
- 同类口径差(触发概率较低,一并修):

  | 位置 | iOS 截断 | 后端上限 |
  |---|---|---|
  | `DailyAskService.swift:29` 问题 | `prefix(200)` | `question` 200(`backend/app/models/daily_ask.py:37-38`) |
  | `DailyAskService.swift:34` 历史每轮 | `prefix(2000)` | `DailyAskTurn.text` 2000(`daily_ask.py:21`) |
  | `DailyAskService.swift:102-104` 今日解读正文 | `count > 4096` 时 `prefix(4096)` | `daily_interpretation` 4096(`daily_ask.py:44-45`) |
  | `ChapterReadingInputForm.swift:235` M5 资产概况 | `prefix(500)` | `m5_assets_summary` 500(`interpret.py` 约 120 行) |

- M4 的困扰、M5 的偏好是预设选项,不受影响。M4 / M5 的 422 已经会回到 `.needsInput` 让用户改了重交,但截断本身仍应与后端同口径。

**改法**:

1. 新增一个共用函数,例如 `ios/QiCompass/QiCompass/Shared/ServerTextLimit.swift`:
   ```swift
   /// 按「最多 maxCharacters 个字符,且最多 maxScalars 个码位」截断,只在字符边界截。
   /// 后端 Pydantic max_length 按码位(Python len)计,iOS String.count 按字符计,两者对 emoji 不同(TASK-31.6)。
   func clampedForServer(_ text: String, maxCharacters: Int, maxScalars: Int) -> String
   ```
   先按字符截到 `maxCharacters`,再从末尾逐个去掉整字符,直到 `unicodeScalars.count <= maxScalars`。不要在字符中间截断(会留下半个 emoji)。新建 .swift 文件必须在 pbxproj 登记 4 处、用同一个 24 位 ID(见 `CLAUDE.md`),`python3 tools/check.py` 的 pbxproj 项会检查;不想新建文件,也可以放进 `Shared/` 下的现有文件。
2. 上表与合盘称呼共五处截断改用它:
   - 合盘称呼:`maxCharacters: 20, maxScalars: 40`(界面仍是 20 字,同时保证不超后端 40 码位)。`clampedPartnerAlias` 和 `PartnerBirthForm` 的输入框共用同一个实现,不再各写一遍
   - 问题 200 / 200,历史每轮 2000 / 2000,今日解读正文 4096 / 4096,M5 资产概况 500 / 500
   - 日志里的长度(例如 `op=dailyAsk.interpretationClamped raw_len=`)保持现有含义即可
3. 测试(`ios/Tests/Shared/` 下新增,同样要登记 pbxproj):
   - 6 个 👨‍👩‍👧‍👦 按 (20, 40) 截断 → 5 个(35 个码位),结果是完整的 emoji
   - 20 个汉字;20 个 🇨🇳(各 2 个码位,共 40)→ 原样不变
   - 分解形式的 é(`e` + U+0301)只在字符边界截断
   - 任意输入截断后 `unicodeScalars.count <= maxScalars`、`count <= maxCharacters`
   - 已有的截断用例(`clampedPartnerAlias` 相关、`ios/Tests/DailyFortune/DailyAskTests.swift` 的 clamp 用例)若输入含多码位字符,按新口径更新,在 commit 的 `Impact:` 写明

**验收**:

- Xcode 跑 QiCompassTests 全绿,用例数 = 869 + 新增数
- `python3 tools/check.py` 的 pbxproj 项 PASS;songti-manual 若提示新增了中文字面量,按提示重跑字体脚本
- 后端不改

---

## 31.7 文档收尾:测试基线、D5 改名遗漏

**现状**:

- `CLAUDE.md:159`「当前阶段」的测试基线还写着 backend 1639 / iOS 862;最新合并说明里是 1644 / 869。
- D5(`v1_` → `chapter_`)按它的拍板范围(`docs/服务端上下文与章节链设计决策.md` §6.2:后端表示「章节模块 / 章节链」的 `v1_` 标识)漏了两处:
  - `backend/app/models/interpret.py:237`:校验器 `v1_children_require_parent_fingerprint`
  - `backend/app/api/interpret/routes.py:196`:日志事件 `interpret.v1_invalid_json`。这个分支同时处理 daily_fortune 的契约失败,改名时不要写成只属于章节
- 不在范围、不要改:`build_v1_chart*` / `enrich_v1_chart_*`(拍板明确保留,它们命名的是盘面 JSON schema);iOS 的 Swift 标识;evalkit 的 `validate_v1_module_output` / `_V1_EXTENDED_FORBIDDEN_WORDS`(冻结的 `backend/spikes/` 脚本 import 前者,改名会弄坏冻结脚本)

**改法**:

1. 校验器改名为 `chapter_children_require_parent_fingerprint`。Pydantic 校验器靠装饰器生效,改名不影响行为。
2. 日志事件改名为 `interpret.output_contract_invalid`(或其他同义、不含 `v1` 的名字)。先 `git grep -n "v1_invalid_json"` 全仓确认没有文档或监控说明引用它;有就一起改。
3. `CLAUDE.md:159` 的基线改成本任务完成后的实际数字。31.6 跳过的话,iOS 写 869 并注明未复核。

**验收**:

```bash
git grep -n "v1_children_require_parent_fingerprint\|v1_invalid_json" -- . ':!docs/tasks'    # 无结果
(cd backend && .venv/bin/python -m pytest -q)
python3 tools/check.py --all
```

---

## 拍板记录(2026-12-09,逐题问用户)

下表是用户的决定。每条的细节、拍板时补充核实的事实、后续任务书要定的问题写在表后;拍板前的问题与选项分析留在本节末尾,供写后续任务书时查。

编号说明:本节的 D1–D6 是本任务书自己的编号,与 `docs/服务端上下文与章节链设计决策.md` 里的 D4 / D5 无关(例如「D4 B1 服务端组装」「D5 改名 `v1_` → `chapter_`」,31.7 说的就是后者)。

| 编号 | 决定 | 谁来做 |
|---|---|---|
| D1 | `content_hash` 改为按精确到分钟的出生时刻计算,不再按 2 小时时辰桶;一个 hash 只对应一张盘 | 后续任务 |
| D1 补充 | 付费后修改出生信息导致 hash 变化:允许把权益改绑到新 hash,每笔购买限 1 次,服务端记录 | 后续任务,与 D1 同批上线 |
| D2 | 首次排盘时服务端把算出的 UTC 偏移返回给手机,手机存下;之后所有带出生信息的请求都带上它,服务端直接用,不再查 tzdata | 后续任务,与 D1 同批 |
| D3 | hash 自检只在发版步骤里跑,不接进服务启动 | 本任务 31.2(原样) |
| D4 | 应用内令牌桶限流,按用户 / IP,只用标准库 | 后续任务 |
| D5 | 退次数豁免收窄到 M4 / M5 | 本任务 31.4(已改写) |
| D6 | 去掉「服务端 prompt 与旧 iOS 逐字节一致」的约束:命盘 JSON 只留一个生成函数,线上和评测机共用 | 后续任务,建议与 D1 同批 |

后续任务书:`TASK-32-decision-followups.md`(2026-12-09 写好)。D1、D2、D6 都会让开发缓存整体失效,建议同一批做、一次清掉,并在后端部署(S4)前完成;D1 补充必须与 D1 同批上线。

### D1 与 D1 补充:hash 精确到分钟,权益可改绑一次

- 决定:hash 用精确到分钟的墙钟出生时刻(连同 UTC 偏移、性别、经度、子时规则)计算;时辰未知的分支照旧(日期 + `late_night` + 柱歧义)。备选的「不改 hash,改时间时清手机本地缓存」没有被采纳:用户要的是 hash 与盘一一对应。
- 改绑规则(后续任务书要把细节定死):
  - 触发:用户在 App 里修改出生信息并重新排盘,新 hash 与旧 hash 不同,且旧 hash 上有权益
  - 每笔购买限改绑 1 次,服务端记录旧 hash、新 hash、时间和对应交易;再改要重新购买。限次是为了防止「买一次,反复改成别人的出生信息看别人的盘」
  - 当时待定的三个细节(匿名购买怎么证明是本人;恢复购买、云同步怎么带上改绑记录;旧 hash 的手机本地解读删不删),以及改绑的入口与范围,已于 2026-12-09 写 TASK-32 时逐题拍板,见 `TASK-32-decision-followups.md`「拍板记录」
- 影响:
  - 所有 hash 都会变:清服务端开发缓存、evalkit 响应缓存和手机本地数据;31.2 的金样本有意重算
  - 31.2 写进文档的「同一个 hash 可能对应两张盘」随之删除;31.3 说的「桶内每换一分钟就多一个根」不再成立
  - 现在跨 2 小时档改出生时间就要重新购买;D1 之后改一分钟也会如此,所以改绑必须与 D1 同批上线

### D2:手机存 UTC 偏移,之后的请求带上

- 决定:首次排盘(`POST /api/bazi/calculate`)时,服务端按 tzdata 算出该出生时刻的 UTC 偏移,在响应里返回;手机存进快照;之后所有带出生信息的请求(章节解读、翻译、合盘的 A / B 盘、每日运势、问事)都带上它,服务端用它算 hash、排盘,不再查 tzdata。
- 效果:已有用户的 hash 和盘不再随服务端 tzdata 变化;新排的盘用当时最新的 tzdata。
- 后续任务书要定:
  - 偏移的合法性校验:取值范围和粒度(历史上的地方平时偏移不是 15 分钟的整数倍;hash 里现在存的是取整到分钟的 `utcoffset_minutes`)
  - 合盘 B 盘同样要存偏移
  - 首次排盘遇到夏令时重叠 / 空隙时刻,偏移沿用 `backend/app/core/tz_resolution.py` 的规则
  - 上线前没有存量用户,可以直接把偏移设为必填,不做「旧快照没有偏移」的兼容
  - 31.2 的自检补「请求带偏移」这条路径的样例
- 安全:偏移和出生时间一样由手机提交;改了偏移 hash 就变,权益对不上。除了 D1 补充里的那一次改绑,它不会让「买一张盘看另一张」变容易。

### D3:自检只在发版步骤里跑

- 31.2 原样执行:新镜像里跑 `python -m app.hash_selfcheck`,退出码非 0 就不上线(U3)。不接进服务启动,也不在 `/api/health` 标出。

### D4:应用内令牌桶限流

- 决定:在应用内按用户 / IP 做令牌桶,只用标准库,不加依赖(不用 Caddy 插件)。
- 后续任务书要定:
  - 覆盖端点:翻译、排盘、合盘、每日运势、问事、解读(包括命中缓存、422、409 这些不计入每日额度的路径)
  - 键:登录用户按 `user_id`,匿名按客户端 IP;IP 只信 Caddy 设置的头,不信客户端自带的 `X-Forwarded-For`
  - 每个 worker 各自计数,`WEB_CONCURRENCY=2` 时实际上限翻倍;国内移动网络大量用户共用出口 IP,阈值要放宽
  - 超限返回 429,错误码与每日额度的 429 区分开;iOS 当作「稍后再试」,不当终态
  - 清理过期的桶,限制内存占用

### D5:退次数豁免收窄到 M4 / M5

- 已并入 31.4,理由和改法见 31.4。

### D6:去掉「与旧 iOS 逐字节一致」的约束

- 决定:线上章节的命盘 JSON 只用 `build_v1_chart` 一个函数生成,评测机用同一个函数和同一套序列化;删掉为了与旧 iOS 逐字节一致而维持的第二份实现。
- 拍板时补充核实的事实(2026-12-09,`00acd2b6`,随机 400 盘,脚本见附录 D):
  - **评测机测的 prompt 与线上实际发出的格式不同,内容一致**:
    - 命盘 JSON:线上是 `build_v1_chart_mirror` → 键名排序的紧凑 JSON → `translate_context` 里的三个 enrich 按 `indent=2` 重新输出,键按字母序;评测机是 `build_v1_chart` 直接 `indent=2` 输出,键按插入序。400 盘里逐字节相同的是 0 个,内容相同的 393 个;另外 7 个都是从格盘,线上没有 `xiji_detail` 键,评测机写的是 `null`
    - M1–M7 的上游链字段:线上用 `canonical_chain_value`(键名排序 + 紧凑分隔符);评测机用 `json.dumps(ensure_ascii=False)`(插入序 + 带空格的分隔符,见 `backend/evalkit/runner.py` 的 `_write_back_chain_ctx`)
    - 所以现有 BASELINE(`20261110T103535-4dd69d`)的质量结论,对应的不是线上真实发出的 prompt
  - 镜像函数唯一的特殊处理(容忍时辰未知盘缺柱)在线上走不到:时辰未知盘的引擎结果里 `meta` 恒为 `None`(随机 100 盘全部如此),镜像因此返回 `None`,请求 422;iOS 付费页也拦住了时辰未知盘(`paywall.hourUnknown.*`)
- 后续任务要做:
  1. 线上章节命盘改用 `build_v1_chart`;盘不完整(时辰未知 / 日柱歧义 / 缺 meta 或流年)仍在调用前显式 422。删掉 `build_v1_chart_mirror` 和只为它存在的辅助函数
  2. 评测机改用线上同一个函数生成命盘 JSON,链字段改用 `canonical_chain_value`:组装代码只留一份,评测机直接调用
  3. 删掉 `backend/tests/fixtures/ios_context_mirror.py`;合盘 / 每日的逐字节 parity 测试(`test_compat_prompt_bytes_equal_ios_assembly` / `test_daily_prompt_bytes_equal_ios_assembly`)改成三语的固定期望输出快照(用改动前的组装器生成一次)
  4. 章节 prompt 的字节会变:服务端缓存键含 `prompt_hash`,自然失效;开发库里的章节链会 409、重新生成。模板正文不变,要不要 bump `PROMPT_VERSIONS` 由后续任务书定
  5. 跑一轮 evalkit 真实评测(160 次调用 + L2 失败项人工复核),与现有 BASELINE 比对无 regression。评测机改用线上序列化后,渲染出的 prompt 全部变化,这一轮本来就要跑
  6. 改写 `CLAUDE.md`「服务端组装 · hash 即绑定守护栏」的硬约束 ②(同一张盘服务端组装与手写 iOS 镜像渲染出逐字节相同的 prompt)和相关设计文档

### 拍板前的问题与选项(留档)

- **D1 同一个 content_hash 可能对应两张不同的盘**(写任务书时新核实;建议在后端部署前定):
  - 现象:hash 按墙钟 2 小时桶算,命盘按真太阳时排。北京经度、3 月中旬,真太阳时比墙钟慢约 24 分钟,所以 13:00–13:24 出生落在午时,13:25–14:59 落在未时,两段是同一个 hash(附录 A2)。
  - 后果:
    - 手机本地的解读缓存、每日运势缓存都按 `content_hash` 取。用户把出生时间从 13:05 改成 13:50 重新排盘,快照会按 hash 覆盖成新盘(`ChartSnapshotStore.upsert`),但旧盘(庚午时)的解读缓存不会失效,会显示在新盘(辛未时)下面。之后再生成下游章节时,服务端用「新盘 + 旧 M0 的结论」拼 prompt,因为 M0 根行只按 fingerprint 选,不做重渲染核对
    - 权益按 hash 记:买一张盘,等于同时买了桶内另一张时柱不同的盘(影响小)
    - 桶内每一分钟的 M0 都是不同的缓存行,可以用来堆高翻译核验的根数(31.3)
  - 选项:
    - (a) hash 改用真太阳时所在的时辰(与时柱一致),或直接用精确到分钟的出生时刻。所有 hash 都会变;上线前只有开发数据,代价最低。手机只存服务端返回的 hash、不自己算(`ChartSnapshotStore.upsert` 取的是 `response.contentHash`),改动集中在后端;要同步重算 31.2 的金样本、清理开发缓存与 evalkit 缓存
    - (b) 不改 hash:手机发现「同 hash 快照的盘面变了」时,清掉该 hash 的本地解读缓存;服务端 M0 根行也加盘面核对。改动分散,边界难测全
    - (c) 维持现状,只在文档里写明
  - 不论选哪个:付费后修改出生时间、盘变了,权益要不要跟着迁移,需要一条产品规则(与 D2 的迁移问题是同一个)
  - 建议 (a),和 D2 一起定:都是改 hash 公式,一次改完

- **D2 hash 依赖服务端的 tzdata**:
  - 现象见 31.2。31.2 只能在部署时发现变化,不能阻止变化。
  - 选项:
    - (a) 固定 tzdata 版本:把一份指定版本的 zoneinfo 数据随仓库或镜像固定下来,用 `PYTHONTZPATH` 指向它(不引入新依赖);或改用 PyPI 的 `tzdata` 包并钉版本(新依赖,需要同意)。升级 tzdata 变成显式事件,升级前由 31.2 的自检列出受影响的用例
    - (b) 手机排盘时把服务端算出的 UTC 偏移存下来,之后的请求带上,服务端用它而不是重新查 tzdata(接口变化,要定偏移的合法性校验)
    - (c) 维持现状,只靠 31.2 在部署时发现
  - 还要定:hash 合法变化(采纳 tzdata 修订、改公式、用户改出生信息)时,挂在旧 hash 上的权益怎么办:自动迁移、客服处理,还是接受损失
  - 建议 (a) 的第一种做法,和 D1 一起定

- **D3 hash 自检要不要接进服务启动**:
  - (a) 启动时跑,不一致就拒绝启动(与现有的 `_ensure_tzdata_available` 同款;代价是 tzdata 一变,整个服务都起不来)
  - (b) 启动时跑,不一致只记 error 日志,并在 `/api/health` 标出
  - (c) 不接,只在发版步骤里跑(31.2 已加)
  - 建议 (c);如果 D2 选了 (a),可以再加 (b)

- **D4 请求限流**:
  - 现状:Caddy 没有限流(`backend/Caddyfile`);应用里的每日额度只数真正调用 LLM 的请求。纯 CPU 的请求都不受限:排盘、合盘、每日端点,解读的缓存命中 / 422 / 409 路径,以及注定失败的翻译核验。排盘一次约 55 ms,2 核机器每秒几十个请求就能占满;D4 B1 又让每个解读请求多了一次排盘。
  - 选项:
    - (a) Caddy 限流插件(要自编 Caddy,属于新依赖)
    - (b) 应用内按 IP / 用户的令牌桶,只用标准库。每个 worker 各有一份计数,`WEB_CONCURRENCY=2` 时实际上限翻倍;要用 Caddy 传来的可信客户端 IP;国内移动网络大量用户共用出口 IP,阈值要放宽
    - (c) 上线后看数据再定
  - 建议 (b),先覆盖翻译和排盘类端点

- **D5 退次数豁免是否收窄到 M4 / M5**:D4 B1 之后,M1–M3 / M6 / M7 的 prompt 只含服务端数据(盘面,加服务端缓存里的上游输出),客户端无法故意触发它们的契约失败;只有 M4 / M5 带用户自由文本。收窄后,这些章节失败也退次数(仍受每日退款上限约束),对用户更公平。改了要同步 `quota.py` 注释、`tests/test_module_registry.py:141`、31.4 新加的测试和三处文字。建议收窄。

- **D6 上线前是否去掉「与旧 iOS 逐字节一致」的约束**:现在服务端组装的 prompt 必须与 iOS 旧实现逐字节相同,为此维持了两套实现:`context_assembler.build_v1_chart_mirror`(约 90 行)和测试用的手写 iOS 镜像 `tests/fixtures/ios_context_mirror.py`(136 行)。它保护的是存量缓存继续命中,而 App 还没上线,存量只有开发库。去掉后可以直接用 `build_v1_chart`;代价是章节 prompt 可能变化:缓存失效,要 bump 版本并跑一轮 evalkit 真实评测(160 次调用加人工复核)。要做就上线前做,上线后代价更大;如果 D1 选 (a),可以合并成同一次「上线前清缓存」。

## 用户动作

- **U1**:(2026-12-09 已完成)D1–D6 已逐题拍板,见「拍板记录」。后续任务书已写好(`TASK-32-decision-followups.md`),请审阅
- **U2**:实现方没有 macOS 时,在 macOS 上执行 31.6 并跑 Xcode 测试
- **U3**:S4 首次部署,以及之后每次重建镜像,按 31.2 新加的发版步骤在新镜像里跑 `python -m app.hash_selfcheck`

## 验收(整体)

- 每个已完成子任务的验收全部满足;跳过的子任务在实施记录里写明原因
- 最后一个 commit 上,backend pytest 在 pytest 9.2.x 和 9.1.1 下都全绿;用例数变化 = 新增测试数,逐项写在对应 commit 的 `Impact:` 里
- `python3 tools/check.py --all` 除 MANUAL 和 city-db(NOT-RUN,GeoNames 原始数据未下载)外全部 PASS
- evalkit `--dry-run` 160/160,与基线逐字节相同(附录 C)
- 本任务不改 prompt 模板和渲染结果,不需要 evalkit 真实 run

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文。所有「强制」守护栏照常有效,由 `python3 tools/check.py` 统一执行
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播;不新增任何依赖
- 构建只用 `cd site && npm run build`
- 不改 0.1 第 6 条列出的禁止项

---

## 附录:临时校验脚本(不入库)

以下脚本都在 `4e8d28a` 上实测过。脚本存到 `/tmp/task31/`,在 `backend/` 目录下用 `backend/.venv` 的 python 运行,并设置 `JWT_SECRET_KEY`(任意字符串)。

### 附录 A1:金样本的用例与期望值(31.2)

生成环境:Python 3.13.18,系统 tzdata `2026e`,`lunar_python==1.4.8`。`zi_hour_rule` 取默认值。时辰未知的用例,钟面时刻按表里的 12:00 传(引擎会换成占位时刻)。

| 用例 | 出生(本地钟面) | 时区 | 性别 | 经度 | 纬度 | 时辰已知 | late_night | UTC 偏移(分钟) | content_hash |
|---|---|---|---|---|---|---|---|---|---|
| `cn_baseline` | 1990-03-15 14:30 | Asia/Shanghai | male | 116.40 | 39.90 | 是 | — | 480 | `8530d4675b28a2f3d7222da3c38d4475ce991e6193fc92e950b8df668df1afb9` |
| `cn_dst_1988` | 1988-07-15 10:00 | Asia/Shanghai | female | 121.47 | 31.23 | 是 | — | 540 | `8345eaf1264e6c45f5ab492bcaf1c5d8b89483be9b0cbe167ee4ead5b46b2de1` |
| `cn_1940s` | 1946-06-01 08:00 | Asia/Shanghai | male | 121.47 | 31.23 | 是 | — | 540 | `edca878a2ff4249077f8f8adcaa89ead2de8fe6169afbe07f778bd63e0b3f44c` |
| `tw_dst_1975` | 1975-06-01 12:00 | Asia/Taipei | female | 121.56 | 25.03 | 是 | — | 540 | `ab9391cc8c429939a317f81421036e8c517314ad1ceb6bd8871f8c0202ddfbd1` |
| `hk_1970` | 1970-06-01 12:00 | Asia/Hong_Kong | male | 114.17 | 22.32 | 是 | — | 540 | `74f06b902cb40c8cbfae86bac0d1b87137a972e4ddf63f710b01d0cee97d553b` |
| `in_1945` | 1945-08-15 12:00 | Asia/Kolkata | female | 88.36 | 22.57 | 是 | — | 390 | `4bfd1a9a3a87c13af436234746aef07255e5a39a604ed0d9c8ad8f43b0bb309e` |
| `uk_bst_1968` | 1968-11-01 12:00 | Europe/London | male | -0.13 | 51.51 | 是 | — | 60 | `ae42016f86ea123bc26cd80639075728a0fb55e3f49bafde688460083bf7b4dc` |
| `us_gap_2021` | 2021-03-14 02:30(春令时跳过段) | America/New_York | female | -74.01 | 40.71 | 是 | — | -300 | `57b7a5df5e70dc748ad361cd81ffb29991810db7d6039134c6ae780d325d4067` |
| `us_overlap_2021` | 2021-11-07 01:30(秋令时重复段) | America/New_York | male | -74.01 | 40.71 | 是 | — | -240 | `1c4ae2546c6cfd4e3959ce0353cac37f6fcff92ad33929939a6d31ae046a5b64` |
| `br_dst_1995` | 1995-01-15 12:00 | America/Sao_Paulo | female | -46.63 | -23.55 | 是 | — | -120 | `3d2cd8851797f1a2e5f6cc9e72b411a024b211ba93065fcc39d4c3d5f9d3cdd6` |
| `cn_unknown_hour` | 1995-05-20 12:00 | Asia/Shanghai | male | 116.40 | 39.90 | 否 | 未答 | 480 | `4a253199edbc01cb808f881a7d06c744ed671d3102903743513ed8b307651643` |
| `cn_unknown_lichun` | 2000-02-04 12:00(立春当日,三柱都有歧义) | Asia/Shanghai | female | 116.40 | 39.90 | 否 | 未答 | 480 | `7995593b69b4d3cb7b8d9395fafc281e8bab9a5b8d5b820c6ade135e5d1af67c` |
| `cn_unknown_latenight` | 1992-08-08 12:00 | Asia/Shanghai | male | 116.40 | 39.90 | 否 | 是 | 480 | `ed3e090d283a1402f69588cf4005dd07a969eaeec98157d1dd558249e519b090` |
| `cn_unknown_daytime` | 1992-08-08 12:00 | Asia/Shanghai | male | 116.40 | 39.90 | 否 | 否 | 480 | `26c38bda87855bf62e89eae062b1182de02a51893b92802c0e75a275f2123a2a` |

用例覆盖:中国 1986–1991 夏令时、1940 年代;台湾、香港的历史夏令时;印度战时时区;英国 1968–1971 全年夏令时;美国夏令时的跳过段与重复段(验证 fold 规则);巴西夏令时(2019 年已废止);时辰未知的三种 late_night 状态和节气当日的柱歧义。

生成脚本 `gen_golden.py`:

```python
"""content_hash 金样本:对一组时区历史敏感的出生输入算 content_hash(只读,不改仓库)。"""
import json, logging, os, sys
from datetime import datetime
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
from app.context_assembler import compute_chart
from app.models.bazi import BaziCalculateRequest

CASES = [
    ("cn_baseline",          "1990-03-15T14:30", "Asia/Shanghai",     "male",   116.40,  39.90, True,  None),
    ("cn_dst_1988",          "1988-07-15T10:00", "Asia/Shanghai",     "female", 121.47,  31.23, True,  None),
    ("cn_1940s",             "1946-06-01T08:00", "Asia/Shanghai",     "male",   121.47,  31.23, True,  None),
    ("tw_dst_1975",          "1975-06-01T12:00", "Asia/Taipei",       "female", 121.56,  25.03, True,  None),
    ("hk_1970",              "1970-06-01T12:00", "Asia/Hong_Kong",    "male",   114.17,  22.32, True,  None),
    ("in_1945",              "1945-08-15T12:00", "Asia/Kolkata",      "female",  88.36,  22.57, True,  None),
    ("uk_bst_1968",          "1968-11-01T12:00", "Europe/London",     "male",    -0.13,  51.51, True,  None),
    ("us_gap_2021",          "2021-03-14T02:30", "America/New_York",  "female", -74.01,  40.71, True,  None),
    ("us_overlap_2021",      "2021-11-07T01:30", "America/New_York",  "male",   -74.01,  40.71, True,  None),
    ("br_dst_1995",          "1995-01-15T12:00", "America/Sao_Paulo", "female", -46.63, -23.55, True,  None),
    ("cn_unknown_hour",      "1995-05-20T12:00", "Asia/Shanghai",     "male",   116.40,  39.90, False, None),
    ("cn_unknown_lichun",    "2000-02-04T12:00", "Asia/Shanghai",     "female", 116.40,  39.90, False, None),
    ("cn_unknown_latenight", "1992-08-08T12:00", "Asia/Shanghai",     "male",   116.40,  39.90, False, True),
    ("cn_unknown_daytime",   "1992-08-08T12:00", "Asia/Shanghai",     "male",   116.40,  39.90, False, False),
]
out = []
for name, dt, tz, g, lon, lat, hk, ln in CASES:
    req = BaziCalculateRequest(birth_datetime=datetime.fromisoformat(dt), timezone=tz, gender=g,
                               longitude=lon, latitude=lat, hour_known=hk, late_night=ln)
    out.append({"name": name, "content_hash": compute_chart(req)["content_hash"]})
json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
```

```bash
cd backend && JWT_SECRET_KEY=x .venv/bin/python /tmp/task31/gen_golden.py
```

UTC 偏移可以用 `app.core.tz_resolution.resolve_wall_time(naive, tz).aware.utcoffset()` 核对。

### 附录 A2:同一个 hash、两张时柱不同的盘(D1 的证据)

```python
"""同一 content_hash 桶内,时柱不同的两张盘。"""
import logging, os, sys
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
from datetime import datetime
from app.context_assembler import compute_chart
from app.models.bazi import BaziCalculateRequest
for h, m in ((13, 5), (13, 50)):
    r = compute_chart(BaziCalculateRequest(
        birth_datetime=datetime(1990, 3, 15, h, m), timezone="Asia/Shanghai",
        gender="male", longitude=116.4, latitude=39.9, hour_known=True))
    print(f"{h:02d}:{m:02d} hash={r['content_hash'][:16]} 真太阳时={r['true_solar_time']} "
          f"时柱={r['pillars']['hour']['gan_zhi']}")
```

`4e8d28a` 上的输出(hash 相同,时柱不同):

```
13:05 hash=8530d4675b28a2f3 真太阳时=1990-03-15 12:40:56.952839+08:00 时柱=庚午
13:50 hash=8530d4675b28a2f3 真太阳时=1990-03-15 13:25:56.952839+08:00 时柱=辛未
```

两张盘的章节上下文(`chapter_chart_context(result)["chart"]`)除时柱外,五行计数、十神权重、`meta.birth_local`、`meta.true_solar_time` 也都不同。逐分钟扫 13:00–14:59:hash 全部相同,时柱在 13:25 由庚午变为辛未,上下文 120 分钟两两不同。

### 附录 B:翻译核验的排盘次数(31.3)

```python
"""翻译原文核验(M1)在 N 个源语言 M0 根下的排盘次数与耗时。用法:roots_probe.py N"""
import asyncio, json, logging, os, sys, tempfile, time
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
from datetime import datetime
from app.ai.cache import InterpretationCache
from app.ai.cache_key import CacheKey
from app.ai.prompts import PROMPT_VERSIONS
from app.api.interpret import server_context as sc
from app.context_assembler import compute_chart
from app.models.bazi import BaziCalculateRequest
from app.models.interpret import InterpretRequest

birth = BaziCalculateRequest(birth_datetime=datetime(1990, 3, 15, 14, 30), timezone="Asia/Shanghai",
                             gender="male", longitude=116.4, latitude=39.9, hour_known=True)
h = compute_chart(birth)["content_hash"]
cache = InterpretationCache(os.path.join(tempfile.mkdtemp(), "probe.db"))
cache.init_schema()
N = int(sys.argv[1])
for i in range(N):  # N 个不同的 M0 根行(真实场景:同一 hash 桶里不同分钟各生成一次 M0)
    key = CacheKey(content_hash=h, module="m0_structure", prompt_version=PROMPT_VERSIONS["m0_structure"],
                   target_date=None, prompt_hash=f"{i:064x}", provider="openai", model=f"m{i}",
                   parent_hash="", user_input_hash="", language="zh")
    cache.set(key, json.dumps({"structure_fingerprint": f"fp-{i}", "main_axis": "印",
                               "core_loop": {"from": "a"}}, ensure_ascii=False),
              f"2026-12-0{1 + i % 8}T00:00:{i:02d}+00:00")
calls = {"n": 0}
orig = sc.compute_chart
def counting(req):
    calls["n"] += 1
    return orig(req)
sc.compute_chart = counting
class AI:
    provider, model = "openai", "x"
req = InterpretRequest(content_hash=h, module="m1_talent", birth=birth, parent_fingerprint="fp-target")
t = time.perf_counter()
ok = asyncio.run(sc.verify_server_translation_source(
    req, cache, source_language="zh", source_interpretation='{"forged": 1}', target_date_iso=None,
    prompt_version=PROMPT_VERSIONS["m1_talent"], request_id="r", start=t, ai_client=AI()))
print(f"roots={N} verified={ok} compute_chart_calls={calls['n']} "
      f"elapsed_ms={(time.perf_counter() - t) * 1000:.0f}")
```

```bash
cd backend && for n in 1 16; do JWT_SECRET_KEY=x .venv/bin/python /tmp/task31/roots_probe.py $n; done
```

`4e8d28a` 上:`roots=1` 排盘 1 次,`roots=16` 排盘 16 次、约 0.9–1.4 s(`verified=False`,伪造原文本该如此)。31.3 完成后,`roots=16` 应为排盘 1 次、约 100 ms。

### 附录 C:evalkit dry-run 渲染比对(31.3 及以后)

dry-run 不调用 AI,对 20 个盘 × 8 个模块渲染 prompt,写到 `<输出目录>/case_XX/<module>/prompt.txt`。输出目录必须是新目录。基线用 worktree 在 `4e8d28a` 上跑,venv 共用:

```bash
mkdir -p /tmp/task31
git worktree add /tmp/task31/base 4e8d28a
VENV_PY="$PWD/backend/.venv/bin/python"
(cd /tmp/task31/base/backend && JWT_SECRET_KEY=dry-run-only "$VENV_PY" -m evalkit.runner --dry-run --output-dir /tmp/task31/dry_base)
(cd backend && JWT_SECRET_KEY=dry-run-only "$VENV_PY" -m evalkit.runner --dry-run --output-dir /tmp/task31/dry_after)
diff -r -x meta.json -x results.jsonl /tmp/task31/dry_base /tmp/task31/dry_after && echo IDENTICAL
git worktree remove /tmp/task31/base
```

`meta.json` 和 `results.jsonl` 含时间戳与耗时,要排除;`prompt.txt` 和 `chart.json` 必须完全相同。dry-run 不经过 `resolve_server_context`,所以它只证明渲染没变;31.3 的行为不变,靠既有的翻译与服务端组装测试保证。

### 附录 D:线上章节命盘 JSON 与评测机的差异(D6 的证据)

拍板 D6 时用来核实「评测机测的 prompt 与线上不同」。只在 `00acd2b6` 这类仍有 `build_v1_chart_mirror` 的代码上能跑;D6 落地后镜像函数被删,脚本随之失效。

```python
import json, logging, os, random, sys
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
from datetime import datetime
from app.context_assembler import compute_chart, chapter_chart_context, build_v1_chart_mirror
from app.engine.chart_builder import (build_v1_chart, enrich_v1_chart_ten_gods,
    enrich_v1_chart_branch_relations, enrich_v1_chart_xiji_detail)
from app.models.bazi import BaziCalculateRequest

random.seed(7)
zones = [("Asia/Shanghai", 116.4, 39.9), ("Asia/Taipei", 121.56, 25.03),
         ("America/New_York", -74.0, 40.7), ("Europe/London", -0.13, 51.5),
         ("Asia/Kolkata", 88.36, 22.57)]
n = same_bytes = same_content = same_if_null_dropped = special_among_diff = 0
for _ in range(400):
    tz, lon, lat = random.choice(zones)
    dt = datetime(random.randint(1930, 2024), random.randint(1, 12), random.randint(1, 28),
                  random.randint(0, 23), random.randint(0, 59))
    r = compute_chart(BaziCalculateRequest(birth_datetime=dt, timezone=tz,
        gender=random.choice(["male", "female"]), longitude=lon, latitude=lat, hour_known=True))
    # 线上:镜像 → canonical → translate_context 里的三个 enrich(同序)
    online = enrich_v1_chart_xiji_detail(enrich_v1_chart_branch_relations(
        enrich_v1_chart_ten_gods(chapter_chart_context(r)["chart"])))
    # 评测机:evalkit/runner.py 的 _build_chart_json
    b = build_v1_chart(r)
    evalkit = json.dumps(b, ensure_ascii=False, indent=2)
    n += 1
    same_bytes += online == evalkit
    o = json.loads(online)
    same_content += o == b
    same_if_null_dropped += o == {k: v for k, v in b.items()
                                  if not (k == "xiji_detail" and v is None)}
    special_among_diff += (o != b) and r["day_master_strength"] == "special_pattern"
print(f"n={n} 逐字节相同={same_bytes} 内容相同={same_content} "
      f"去掉 xiji_detail=null 后内容相同={same_if_null_dropped} 差异盘中从格={special_among_diff}")

# 时辰未知盘:meta 是否恒为 None,镜像是否恒返回 None(= 请求 422)
random.seed(3)
meta_none = mirror_ok = 0
for _ in range(100):
    dt = datetime(random.randint(1930, 2024), random.randint(1, 12), random.randint(1, 28), 12, 0)
    r = compute_chart(BaziCalculateRequest(birth_datetime=dt, timezone="Asia/Shanghai",
        gender="male", longitude=116.4, latitude=39.9, hour_known=False, late_night=False))
    meta_none += r["meta"] is None
    mirror_ok += build_v1_chart_mirror(r) is not None
print(f"时辰未知 100 盘:meta 为 None={meta_none} 镜像返回非 None={mirror_ok}")
```

```bash
mkdir -p /tmp/task31   # 把上面的脚本存为 /tmp/task31/d6_probe.py
cd backend && JWT_SECRET_KEY=x .venv/bin/python /tmp/task31/d6_probe.py
```

`00acd2b6` 上的输出:

```
n=400 逐字节相同=0 内容相同=393 去掉 xiji_detail=null 后内容相同=400 差异盘中从格=7
时辰未知 100 盘:meta 为 None=100 镜像返回非 None=0
```

---

# 实施记录

实施日期 2026-12-09 ~ 12-10。分支 `task-31-review-followups`(基于 `e440965`,中途并入 origin/main 的两个 TASK-32 文档提交)。7 个子任务全部完成,每个子任务一个 commit;每个子任务做完都过了一遍双 review(Three Check × code-review-expert,交替审查 + 修复,直到某一轮双方都是 0 问题),全部做完后又对整个分支从头做了一次双 review。没有跳过的子任务(31.6 在 macOS + Xcode 26.6 上完成)。

## 各子任务

| 子任务 | commit | 双 review | 验收结果 |
|---|---|---|---|
| 31.1 测试改 app.state 显式保存写回 | `57fe384` | 2 轮收敛 | pytest 9.2.0 与 9.1.1 都是 1649 passed(改前 9.2.0 下 3 failed 已复现);验收正则输出 `OK` |
| 31.2 content_hash 金样本 + 部署前自检 | `da44cf1` | 2 轮收敛 | 14 个金样本与附录 A1 逐字相同;自检 exit=0;改一位期望值 → exit=1 且输出含用例名与 tzdata 版本 |
| 31.3 删掉重复排盘 | `8ba1c48` | 2 轮收敛 | 附录 B:roots=16 时排盘 1 次、约 91 ms(改前 16 次);附录 C:dry-run 与改前逐字节相同 |
| 31.4 退次数豁免收窄到 M4 / M5 | `710ff37` | 3 轮收敛 | 改集合之前新测试 6 条失败(M1×2 / M2 / M3 / M6 / M7)、5 条通过(M0×2 / M4×2 / M5);四条验收 grep 符合 |
| 31.5 check.py 口径 | `9c57284` | 3 轮收敛 | 缺 node_modules / dist / venv 时逐项 NOT-RUN;`run_commit_format('HEAD~1')` 输出「1 个 commit 三段式齐全」 |
| 31.6 iOS 截断按码位 | `0447a0f` | 3 轮收敛 | QiCompassTests 879 passed / 0 failed;pbxproj 项 PASS;`build_songti_fonts.py --verify` PASS |
| 31.7 文档收尾 | `102c8fe` | 1 轮收敛 | 两条改名验收 grep 无结果;`check.py --all` 全绿 |
| 整体从头 review 的收敛 | `3f68e12` | 2 轮收敛 | 见下面「整体从头 review」 |

## 最终验收(在 `3f68e12` 上;之后的提交只动 `docs/tasks/`)

| 检查 | 结果 |
|---|---|
| backend pytest,pytest 9.1.1 | 1683 passed |
| backend pytest,pytest 9.2.0 | 1683 passed |
| iOS QiCompassTests(Xcode 全量,iPhone 16 Pro Max / iOS 18.3 模拟器) | 879 passed / 0 failed |
| `tools/tests` 单测 | 82 OK(`python3` 与无 fontTools 的 `/usr/bin/python3` 各跑一遍) |
| `python3 tools/check.py --all` | 除 3 项 MANUAL(evalkit-real / songti-manual / ios-tests)与 city-db(NOT-RUN:GeoNames 原始数据未下载,2026-12-03 已拍板暂不下载)外全部 PASS |
| `python -m app.hash_selfcheck` | exit=0,14 / 14 |
| evalkit `--dry-run` | 160 / 160,与 `4e8d28a` 上跑出的结果逐字节相同 |

**测试数变化**(只增不减,没有删除或合并任何测试):

- backend 1644 → 1683(+39):31.1 +5(上下文管理器 5 条)、31.2 +14(自检 10 条 + tzdata 版本探测 4 条)、31.3 +7(翻译核验 6 条 + 合盘排盘计数 1 条)、31.4 +13(按模块的退款口径 12 条 + 每日退款上限 1 条)
- tools 63 → 82(+19):31.5 +17(环境缺失 11 条 + commit-format 6 条),整体 review +2
- iOS 869 → 879(+10):31.6 +9(截断函数)+ 1(问事请求);另有 1 条既有用例的期望值按新口径更新(见下)

## 与任务书的偏离

1. **31.2 发版命令**(任务书 0.1 第 6 条之外的文档改动):任务书给的 `docker compose run --rm --no-deps api python -m app.hash_selfcheck` 实测失败(exit=1)——它绕过了 `run.sh`,而 import 链读 `app.config`,缺 `JWT_SECRET_KEY` 直接 ValueError。部署文档 §5 写成 `docker compose run --rm --no-deps api bash -c 'set -a; . ./.env; set +a; python -m app.hash_selfcheck'`(与 `run.sh` 的 source `.env` 同语义)。两种写法都在临时目录用仓库的 `Dockerfile` / `docker-compose.yml` 原样跑过:改后的 exit=0、14 / 14;原写法 exit=1。镜像里的自检本身也在按 `backend/Dockerfile` 实际构建的生产镜像上验证过(Python 3.12.16 / Debian tzdata 2026f,14 / 14;镜像用完即删)。
2. **31.3 改了测试垫片** `backend/tests/fixtures/legacy_birth.py`(仅测试环境):`resolve_server_context` 拆成两步之后,垫片原先替换的那一个名字不再是翻译原文核验的入口;改为替换 `server_context._assemble_context` 与 `_resolve_with_base`。这是「存量翻译 / 合盘 / 服务端组装测试一条都不改」的前提下的最小改法;存量测试的断言一条没动。
3. **31.4 超出任务书清单的改动**:
   - 新测试同时断言退款次数表(`free_llm_quota_refunds`)——只看净计数分不出「扣了又退」和「根本没扣」。
   - 新增 1 条每日退款上限 `REFUND_DAILY_LIMIT` 封顶的测试(D5 依赖它,此前全仓没有测试锁定)。
   - `docs/维持不修决策评审-2026-10-08.md` 除任务书点名的附七第 5 条外,附六 S2(同一口径的出处,写着「豁免集扩到 m1-m7」)也追加了同款推翻标注,原文都不删。
   - `docs/ONBOARDING.md`:「不用手改的派生集合」清单里去掉了退款豁免集(它现在等于 `models/interpret.py` 里的手写字面量),改写为例外说明。
   - `tests/test_interpret_translate.py` 的 m2 测试:任务书只要求改名与反转断言;另外删掉了尾部一条「不得出现退款后的零计数行」——退款是把同一行减 1、行不删,零计数行是退款后的正常形态,这条断言只在「不退」的前提下成立;换成「行存在且 paid 桶净计数 0」。
4. **31.5 超出任务书清单的改动**(第 4 步「顺手检查」发现的同类问题):
   - `site-og-fonts`:`build_site_fonts.py --verify` 按构建产物取字,`site/dist` 不存在时脚本自身报错 → 同样先判 dist → NOT-RUN。
   - 缺 backend venv 时 `prompt-sync` / `term-sync` / `sku-sync` / `swift-contracts` 原先报 FAIL(脚本各自退出 1 / 2)→ NOT-RUN。`CLAUDE.md`「SKU→module 映射同步守护栏」里「缺失显式 FAIL」一句同步改写;脚本自身的退出码没改。
   - 「`site/node_modules` 存在」不够:prebuild 钩子会在 `node_modules/.astro/` 下写缓存指纹,依赖没装时跑过一次 build 就会留下只含 `.astro` 的空壳目录(本机实测)。「不可用」= 目录不存在,**或**一个非隐藏条目都没有。
   - 整体 review 又补了两处:`npm run build` / `node --test` 返回 NOT-RUN 时原样返回(此前会带着旧 dist 继续跑后面的检查);git 二进制缺失时 `run_commit_format` 报 NOT-RUN(`9c57284` 的 Impact: 里记成 FAIL 的说法已被 `3f68e12` 更正)。
5. **31.6 超出任务书清单的改动**:`DailyAskContext.interpretationText` 的提前返回条件从「字符数 > 4096」改成「截断结果有没有变」——字符数不超、码位数超的多码位输入此前根本不会进截断。既有用例 `test_对方称呼_超20字截断_短的原样` 的输入含多码位字符(25 个 👨‍👩‍👧,每个 5 码位),期望值按新口径从 20 个改为 8 个(40 码位)。
6. **31.7 超出任务书清单的改动**:双 review 独立核对「其余 D5 改名遗漏」时,发现同文件里章末反馈的校验器 `module_must_be_v1` 与被改名的那个校验器同类、同文件,且不在任何保留清单里——一并改为 `module_must_be_chapter`(零行为变化)。另在 `docs/服务端上下文与章节链设计决策.md` §6.2 的 D5 条后补了一段补遗。

## 没有触发的停下条件(0.4)

- 31.2 金样本:本机 venv(Python 3.12.1 / macOS tzdata 2026f)与生产镜像(Python 3.12.16 / Debian tzdata 2026f)算出的 14 个 hash 都与附录 A1 相同(生成环境是 Python 3.13.18 / tzdata 2026e)——没有遇到「环境不同导致 hash 不同」。
- prompt 渲染结果与缓存键:附录 C 的 dry-run 比对在 31.3 之后与整体 review 之后各做一次,都逐字节相同;缓存键相关的既有测试全过。
- 31.3:同一个请求里不同根对应的基础 context 确实相同(`_with_root` 只改 `parent_fingerprint`,而 `_assemble_context` 读的字段在各根间一致;有双根测试锁定)。
- 31.4:现有退次数行为与任务书描述一致(M0 和 daily_fortune 退,M1–M7 不退)。
- 没有碰 0.1 第 6 条的任何禁止项;与 `CLAUDE.md` 没有冲突。改了 `CLAUDE.md` 五处,都是让文字与代码对齐(31.2 hash 自检一句、31.4 / 31.6 两句现行口径、31.5 一句、31.7 测试基线)。

## 整体从头 review

7 个子任务各自收敛后,对整个分支(36 个文件)又从头做了一次双 review:2 轮收敛(Three Check 发现 3 / 修复 3;code-review-expert 0 个实质问题,3 条 P3 风格项记「不改」),修复在 `3f68e12`:

- `tools/check.py`:`npm run build` 与 `node --test` 返回 NOT-RUN 时原样返回(此前只拦 FAIL,会带着旧 dist 或没有 dist 继续跑 `check_site_content.py`,出假 PASS / 假 FAIL);git 二进制缺失时 `run_commit_format` 报 NOT-RUN。
- 文档:`docs/服务端上下文与章节链设计决策.md` §6.4 第 6 条与 `CLAUDE.md` 里「iOS 限 20 字、后端 40 作防线」的描述补上 31.6 的现行口径。

这三处都是单看某个子任务的 diff 时看不出来的(别处被默认是对的)。

## 未处理(需要用户知道或拍板)

1. **`check.py` 仍会报 FAIL 的一种「环境缺失」**:venv 在、但依赖没装全(脚本 exit 2,backend-tests 报 `No module named pytest`)。要判它得先定「探哪些依赖」,探针也追不上各脚本真实的 import 链,本任务没做。另一种边界:系统 python 自带 pydantic / lunar_python 且没有 venv 时,`prompt-sync` 等会被报 NOT-RUN(脚本其实能跑)——本机不属于这种情形。
2. **「v1」字样的残留**(31.7 明示不在范围,未动):`backend/tests/` 里约 40 个 `test_v1_*` 函数名与两个测试文件名;`backend/app/` 里约 60 处注释 / docstring 的「v1 链」「v1 chart」;错误串与 OpenAPI description 里的「v1 模块」(例如 `models/interpret.py` 的章末反馈校验器已改名 `module_must_be_chapter`,报错文案仍是「不在 v1 模块集」——它会进 422 错误体,改它要同步测试断言);evalkit 里其余 `_V1_` 常量(与明确保留的 `validate_v1_module_output` 同属冻结评测机)。要改请另立项。
3. **翻译端点整体仍排 2 次盘**(目标语言组装一次 + 源语言核验一次):31.3 只去掉了与根数成正比的那部分;合并两处改动面更大,没做。按根数堆 CPU 的路径(同一 hash 桶内每换一分钟出生时刻就是一个新根)要等 D1 落地才消失。
4. **`backend/README.md` 的「部署备忘」没有列 hash 自检命令**:该节写明发版流程以设计文档为事实源,不算不一致;可顺手补。
5. **App 未上线,本次没有真机走查**:31.4(退款口径)与 31.6(截断)是用户可见的变化,iOS 侧只有单元测试覆盖。

## 需要用户亲自做

- **U3(部署时)**:S4 首次部署及之后每次重建镜像,在新镜像里跑 `python -m app.hash_selfcheck`,退出码非 0 不上线——命令用 `docs/后端部署设计决策.md` §5 里那条(带 `source .env` 的写法)。
- **U1(已有新内容)**:TASK-32 任务书已写好(`TASK-32-decision-followups.md`),请审阅;TASK-31 的 D1 / D1 补充 / D2 / D4 / D6 由它实施,本任务没有做。
- **city-db 检查仍是 NOT-RUN**:GeoNames 原始数据未下载(2026-12-03 已拍板暂不下载),本任务没有动城市库。
- **推送**:见最终报告(分支与 main 的推送状态以 git 为准)。

## 实施期间对本机环境做的事(都已还原)

- 为验证 31.2 的发版命令,启动过 Docker Desktop(`open -g -a Docker`),构建过镜像,用完删除并退出;原有的 `qicompass-api:review` / `:usercheck` / `:smoke` 三个镜像没动。
- 31.5 验收时按任务书写法临时移走过 `site/node_modules` 与 `site/dist`。**这个写法有坑**:`test_launch.py` / prebuild 钩子会在移走期间重建 `site/node_modules` 空壳,`mv` 回去时真实依赖被嵌进了空壳里(表现:`astro: command not found`)。已恢复(250 项,`.bin/astro` 在位),并因此把前置判断收紧成「目录不存在或没有装任何包」。以后复现缺依赖请用单测里的办法(patch `check_mod.ROOT` / `venv_cmd_or_notrun`),不要移目录。
- iOS 测试用的是私有模拟器 iPhone 16 Pro Max(`DA0476D9`,当时另有会话在用默认的那台);DerivedData 放在任务临时目录,SourcePackages 从主仓的 DerivedData 拷贝。
