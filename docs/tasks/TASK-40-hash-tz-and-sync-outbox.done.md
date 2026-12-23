# TASK-40 hash 加入时区名 / 待上报队列按账号隔离 / push 先上传后补报

> 来源:TASK-32 实施记录末尾的 5 项取舍,用户 2026-12-17 逐题拍板(记录见 `TASK-32-decision-followups.done.md`「取舍拍板」)。其中 3 项要改代码,写成本任务:
> - hash 加入 IANA 时区名(40.1,后端,Linux 即可)
> - 待上报队列按账号隔离(40.2,iOS,需 macOS + Xcode)
> - `push()` 改成先上传、后补报(40.3,iOS,需 macOS + Xcode)
>
> 另外两项(删号多清的两处、`CLAUDE.md` 限流守护栏)已接受、不改代码。

**优先级**:App 上线前必须做完。40.1 改 hash 公式,做完要再清一次开发数据(U1),建议在后端部署 S4 之前做。

---

## 拍板记录(2026-12-17,用户逐题拍板)

| 编号 | 决定 | 落在 |
|---|---|---|
| 1 | hash 加入 IANA 时区名。一个 hash 对应一张完整的盘,包括「当前时柱」。用户只改时区名、偏移没变时,也算新盘,要走改绑 | 40.1 |
| 2 | 待上报队列按账号隔离:入队时记下当时的账号,只报给同一账号;未登录时入队的,报给下一个登录的账号 | 40.2 |
| 3 | `push()` 改成先上传、后补报;上传失败就不补报,云端至少保有一张盘 | 40.3 |

### 本任务书定的实现口径(不是用户拍板)

实施中发现某条不妥,停下来写进实施记录,不要自行改口径。

1. 时区名按请求里通过 `validate_timezone` 的字符串原样进 hash,不做别名归一(`Asia/Calcutta` 与 `Asia/Kolkata` 算两张盘)。理由:iOS 存档会原样回传同一个字符串,已排的盘不受影响;归一要维护别名表,tzdata 改名时反而会动到已有用户的 hash。
2. 时辰已知、时辰未知两条分支都加时区名。
3. 引擎的 `birth_timezone` 改为必填。所有生产调用点今天已经都传了;测试和对盘 fixture 里不传的调用点补上真实时区名,不允许给 hash 留「没有时区名」的分支。
4. 40.2 的账号用 iOS `UserIdentity.currentUserId` 在**已登录**时的值(即后端 user id);未登录时入队的记为 `nil`。
5. 40.2 队列仍然整体先入先出,但补报时只挑属于当前账号(或 `nil`)的项,按原顺序报;别的账号的项留在原位。
6. 40.3 之后,`push()` 与 `reportReplacement` 处理「改回原盘」的方式一致:补报之后,如果第一次上传有被服务端以 `skipped_replaced` 跳过的盘,再上传一次。

### 不做

- 不改 `content_hash` 的其他组成,不改合盘 hash 的公式(它由两张盘的 hash 派生,会自动跟着变)。
- 不做时区别名归一(见口径 1)。
- 不改服务端同步接口。

---

## 0. 规则

- 每个子任务单独一个 commit,commit 正文按 `CLAUDE.md` 写 Why / What / Impact。
- 提交前跑 `python3 tools/check.py`,不能有 FAIL 或 NOT-RUN(NOT-RUN 是环境没装的,装好再跑)。
- 40.2、40.3 需要 macOS + Xcode:跑 `QiCompassTests` 全量,全绿才算完成。在 Linux 上只能写代码、不能验收,不要标记完成。
- 停止条件:发现要改服务端同步接口、要改合盘 hash 公式、要加新依赖,或口径 1–6 与代码现状冲突,停下来写进实施记录,不要自行扩大范围。
- 做完把本文件改名为 `TASK-40-hash-tz-and-sync-outbox.done.md`,文末补「实施记录」(每个子任务的验收证据、与任务书的偏离、未处理项),并更新 `docs/tasks/README-2026-11-27.md` 的状态。

---

## 40.1 hash 加入 IANA 时区名(后端)

**现状**:

- `backend/app/core/content_hash.py::compute_content_hash` 的 payload:时辰已知 = 墙钟分钟 + 偏移(秒)+ 性别 + 经度 + 子时规则;时辰未知 = 日期 + late_night + 歧义标记 + 偏移 + 性别 + 经度 + 子时规则。都不含时区名。
- 唯一调用点是 `backend/app/engine/bazi_engine.py` 第 3.5 步(约 227 行)。引擎的 `birth_timezone: str | None = None` 可选;传 None 时「当前时刻」退回 `birth.tzinfo`。
- 生产调用点都传了时区名:`app/context_assembler.py`(`birth_timezone=req.timezone`)、`app/engine/compatibility.py`(B 盘 `birth_timezone=pb.timezone`)。`evalkit/runner.py` 与约 10 个测试文件直接调 `calculate(...)`,有的不传。
- 后果(TASK-32 实施记录「已知边界」第 1 条):同墙钟、同偏移、同经度、不同时区名 → 同一个 hash;本命盘一致,但「当前时柱」按出生地时区换算,可能不同(实测甲午 / 乙未)。

**改法**:

1. `compute_content_hash` 加必填关键字参数 `timezone_name: str`,两条分支的 payload 都加 `"timezone": timezone_name`。空串 → `ValueError`(显式报错)。
2. 引擎 `calculate` 的 `birth_timezone` 改为必填(去掉默认值 `None` 和「退回 `birth.tzinfo`」的分支),并传给 `compute_content_hash`。
3. 所有调用点补上时区名:`evalkit/runner.py`,以及 `tests/` 下直接调 `calculate(...)` 的文件(`grep -rn "\.calculate(" backend/tests backend/evalkit`)。对盘 fixture 用 fixture 自己的出生地时区;没有出生地的,用与它的偏移一致的真实时区(如 +8 → `Asia/Shanghai`),并在测试里注明。
4. `app/hash_selfcheck.py`:14 个金样本按新公式重算并写回,文件里记一笔「hash v3(TASK-40.1,2026-12-xx):加入 IANA 时区名」。
5. 文档:
   - `content_hash.py` 模块 docstring:改为 hash v3,说明时区名为什么进 hash(当前时柱)、为什么不做别名归一。
   - `CLAUDE.md`「hash 金样本与部署前自检」那条:「现行 hash 为 v2」改为 v3,组成加时区名。
   - `命理引擎设计决策.md` 决策 3 的 hash 说明、`MONETIZATION.md`「命盘的识别」:同步改成 v3。
   - TASK-32 done 文档「已知边界」第 1 条加一句「已由 TASK-40.1 修掉」。
6. 测试(加在 `tests/test_hash_v2.py`,可改名为 `test_content_hash_formula.py`):
   - 同墙钟、同偏移、同经度,`Asia/Shanghai` 与 `Asia/Taipei`(或 `Asia/Hong_Kong`)→ hash 不同。两条分支各一条。
   - 同一输入跑两次 → hash 相同(确定性)。
   - `compute_content_hash(..., timezone_name="")` → `ValueError`。
   - 引擎不传 `birth_timezone` → `TypeError`(必填)。
   - 合盘:B 盘只改时区名 → `compatibility_hash` 不同。

**影响**:所有 hash 再变一次,开发库和 App 存档全部失效(U1)。iOS 不算 hash,不用改代码;改绑与 TASK-33 的「日期、时间、时区都没改时沿用存档偏移」逻辑照旧成立,只是只改时区名也会被当成新盘,走改绑确认框(这正是拍板要的)。

**验收**:`python3 tools/check.py` 全部 PASS;`cd backend && python -m app.hash_selfcheck` 退出码 0;`python3 tools/check_prompt_sync.py` PASS(动了 `context_assembler.py` 调用点时)。

---

## 40.2 待上报队列按账号隔离(iOS)

**现状**:

- `ios/QiCompass/QiCompass/Services/ChartReplacementOutbox.swift`:UserDefaults 键 `sync.pendingChartReplacements`,元素 `Pending(oldHash, newHash)`,整台设备一份。`removeFirst()` 只删队首。
- `SyncManager.reportReplacement` 先入队、再(已登录时)上传和补报;`drainOutbox` 每轮读队首上报,成功后 `removeFirst()`。
- 后果:A 账号时入队的替换,换登 B 后会报到 B 的云端,给 B 写一条无关的替换记录;B 以后若有同一个 hash 的盘,这张盘会上不了 B 的云端。

**改法**:

1. `Pending` 加字段 `accountId: String?`。解码时缺这个字段的旧数据视为 `nil`(App 未上线,只是不让开发机上的旧队列解码失败)。
2. `enqueue(oldHash:newHash:accountId:)`:去重比较三个字段。`SyncManager.reportReplacement` 入队时传「已登录 ? `UserIdentity.currentUserId` : nil」。
3. 补报只处理属于当前账号的项:`drainOutbox` 每轮取「第一个 `accountId == 当前账号` 或 `accountId == nil` 的项」上报;成功后按值删掉这一项(新方法 `remove(_ item:)`,只删第一个相等的元素),不再用 `removeFirst()`。其他账号的项保持原位置。
   - `nil` 项上报成功后直接删除,不需要先改写成当前账号。
   - 当前账号在上报时用 `UserIdentity.currentUserId`,并要求 `auth.isLoggedIn`;未登录时不补报(现有行为)。
4. `clear()`(重置命盘)保持清整个队列。删号成功后(找到删号成功的回调,在 `AccountManager` 或 Profile 的删号流程里)删掉该账号的项,`nil` 项保留。
5. 测试(加在 `Tests/Shared/ChartReplacementTests.swift`,测试替身照现有写法注入账号):
   - A 登录时入队 → 登出 → B 登录 → push / pull:不上报 A 的项,A 的项仍在队列。
   - 未登录入队 → B 登录 → 上报给 B,项被删除。
   - 队列 [A1, B1, A2],当前 A:按 A1、A2 的顺序上报,B1 留在原位。
   - 旧格式数据(无 `accountId`)能解码,视为 `nil`。
   - 删号后该账号的项被删,`nil` 项保留。
   - 现有用例(先入先出、失败停下、并发补报不丢项)全部照过。

**验收**:Xcode 跑 `QiCompassTests` 全量全绿;`python3 tools/check.py` PASS。

---

## 40.3 push 改成先上传、后补报(iOS)

**现状**:`SyncManager.push()` 先 `flushPending()` 再 `uploadLocalCharts()`。补报成功、上传失败时(例如网络恰好断了),服务端已经把旧盘下云,新盘又没传上去,云端短暂新旧两张盘都没有;这段时间在新设备登录会拉不到这张盘。`reportReplacement` 已经是先上传后补报。

**改法**:

1. `push()` 改为:
   1. `let skipped = await uploadLocalCharts()`;失败(nil)→ 直接返回,不补报。
   2. `await flushPending()`。
   3. `skipped` 非空时再 `uploadLocalCharts()` 一次(口径 6:被跳过的盘可能是刚改回的原盘,补报之后它才不再是「已被替换的盘」)。
2. 改 `push()` 的文档注释,写明顺序的理由。
3. 测试:
   - 改写 `testPushFlushesPendingAndToleratesSkippedReplaced`:断言请求顺序是 push → replace。
   - 新增:上传失败 → 不发 replace,队列不变。
   - 新增:上传成功、补报失败 → 队列保留,`state` 为上传成功的状态。
   - 新增:上传返回 `skipped_replaced` 非空 → 补报后再上传一次;为空 → 只上传一次。

**验收**:Xcode 跑 `QiCompassTests` 全量全绿;`python3 tools/check.py` PASS。

---

## 需要用户做的事

- **U1 清开发数据**(40.1 后所有 hash 又变了):删除后端开发库(`DB_PATH` 指向的 SQLite 文件)并重启;开发机与 TestFlight 上的 App 删除重装。
- **U2 沙盒走查补一步**(并入 TASK-32 的 U3):「修改出生信息」只改城市、换到同偏移的另一个时区 → 应弹出改绑确认框;换设备登录同一账号走一遍,确认不会把 A 账号的替换报到 B。

---

## 验收(整体)

- `python3 tools/check.py` 全部 PASS。
- `cd backend && python -m app.hash_selfcheck` 退出码 0。
- Xcode `QiCompassTests` 全量全绿(40.2、40.3)。
- 文档里不再有「现行 hash 为 v2」的说法(`grep -rn "hash v2" --include=*.md . | grep -v docs/tasks/` 只剩历史说明)。

---

## 实施记录(2026-12-17,zirenwu worktree)

三个子任务各一个 commit,各过一轮 review;总双 review 见文末。分支 commit:
`6125c94`(40.1)→ `ca35567`(40.2)→ `88c31ba`(40.3)→ `0838387`(review 修正)。

### 40.1 hash v3(commit 6125c94)

**验收**:
- backend pytest 全量 **1881 passed**(改动前基线 1875;新增用例净增 6)
- `python -m app.hash_selfcheck` 退出码 0(本机 tzdata 2026f-rearguard,与金样本生成环境一致;带偏移 / 不带偏移两条路径都验)
- `tools/check.py` 全 PASS;`tools/check_prompt_sync.py` PASS
- 新用例 6 个:`test_content_hash_formula.py`(由 `test_hash_v2.py` git mv 改名,任务书允许)——时区名分叉两条分支(先断言偏移相同再断言 hash 不同)、确定性、空串 ValueError、引擎必填 TypeError、合盘 B 盘只改时区名 compatibility_hash 分叉

**与任务书的偏离 / 补充**:
1. 任务书列的调用点之外,`tools/check_prompt_sync.py` 的自检盘(两处)与 `tmp/promo-site/main.py`(六处)也补了 `birth_timezone`——`check_prompt_sync` 实跑拦出来的,属「所有调用点」口径的一部分。promo 表单只有整数小时偏移、无城市时区字段,兜底 `Asia/Shanghai`(优先用表单 city_tz);仅 +8 时与偏移一致,其余偏移下 promo 页当前时柱按上海时间算——近似,promo 的 content_hash 不进权益,注释已写明(review P2 修正过措辞)。
2. 引擎「不传 birth_timezone → TypeError」用例同时落在 `test_content_hash_formula.py` 与 `test_utc_offset.py`(后者是原「退回 birth.tzinfo」回退用例的位置,就地替换)。review 判为无害冗余,保留。
3. `tests/test_content_hash.py`、`test_pillar_ambiguity.py`、`test_hour_unknown.py` 的 `compute_content_hash` 直调补 `timezone_name="Asia/Shanghai"`(夹具只记 +08:00 偏移、无出生地,取偏移一致的真实时区,与任务书第 3 条同口径)。
4. review 确认的已知边界(不改):纯空白串 `" "` 能过 `compute_content_hash` 的空串校验——HTTP 边界 `validate_timezone` 会 422、引擎 `ZoneInfo()` 显式抛,不会静默产出错盘;`CalcRuleSnapshot.birth_timezone` 保持可选(审计字段,老快照缺省)。

**review 结论**:P0 / P1 零发现;P2 两条均在 promo-site,注释措辞已修正并 amend 进 commit。

### 40.2 待上报队列按账号隔离(commit ca35567)

**验收**:
- `ChartReplacementTests` 子集 30/30 → 最终 33/33 全绿(见 40.3)
- 全量 `QiCompassTests` 见文末总验收

**与任务书的偏离 / 补充**:
1. 账号注入:`SyncManager` 加 `currentAccountId: () -> String?` 闭参(默认读 `UserIdentity.currentUserId`);测试闭包拨账号(Keychain 单测构造不出来),多账号用例经 `makeSyncManager(defaults:)` 共享同一份 UserDefaults。
2. `remove(_ item:)` 找不到项显式抛错(任务书未规定;漏删 = 重复上报且队列永不清空,错误显式传播)。review 修正(commit 0838387):独立 `itemNotFound` case,drain 按它区分「并发 clear()/removeAll() 清掉的合法竞态」(info 级日志)与存储故障(error 级)。
3. 删号清理位置:`ProfileView.performAccountDeletion`,成功删除 + signOut 之后、`Analytics.accountDeleted()` 之前;失败只记日志、不做补偿标记(云端账号已删,残留只是本机报不出去的 JSON,不构成资损;对比 entitlement 清理要打 pending 标记是因为关联真金白银)。
4. review 确认的记录项:`auth.isLoggedIn`(AccountManager.state)与账号值(Keychain)是两个来源,出现「state 已 signedIn 但 Keychain 未写回」窗口时 accountId 会记成 userLocalId——enqueue 与 drain 用同一个函数读,隔离语义自洽;将来改 `UserIdentity` fallback 逻辑时须意识到它是队列的账号键。

**review 结论**:P0 / P1 零发现;P2 三条已处理或记录如上。

### 40.3 push 先上传后补报(commit 88c31ba)

**验收**:
- `ChartReplacementTests` 子集 **33/33** 全绿(改写 2 个用例 + 新增 3 个 + push 失败恢复段按新顺序改写)
- 全量 `QiCompassTests` 见文末总验收

**review 结论**:P0 零发现。三个分支逐一推演通过;第二次补传失败可安全忽略(墓碑已清,下次 push 自愈,与 reportReplacement 同款)。

**review 移交的已知边界(任务书范围外,未改)**:
- **pull 路径仍保留同类空窗**:`pull()` 仍是先 `flushPending()` 再 `syncPull()`。未登录时入队、或 reportReplacement 上传失败留在队列的替换(X→Y、Y 未上云),下次登录 pull 会先补报(旧盘 X 下云)再拉空——云端短暂没有任何盘,且 push 只在创建 / 修改命盘时触发,该空窗无自然愈合点。任务书口径明说「不改服务端同步接口」、40.3 范围只写 push,故未动。**建议后续任务**:pull 的 flush 之后补一次 push,或把「入队但未上云的替换」与 pull 解耦。
- 内容级测试缺口:push 的第三次补传只锁了调用顺序(charts: 0),没锁「真的把被跳过的盘传上去」;机制本身由 reportReplacement 的同款用例证明。任务书只要求锁顺序,接受。

### 总验收

- backend:`tools/check.py` 全 PASS(backend-tests 1881 / prompt-sync / evalkit-dry / rule-version / pbxproj / commit-format);`hash_selfcheck` 退出码 0
- iOS:全量 `QiCompassTests` **1073 passed / 0 failed / 0 skipped**(基线 1056;+17 来自新增用例)
- 文档 `grep -rn "hash v2" --include=*.md`(排除 docs/tasks/):仅剩历史说明(CHANGELOG、决策文档的编年记录),无「现行 hash 为 v2」表述

### 未处理项(用户动作)

- **U1 清开发数据**:40.1 后所有 hash 又变了——删后端开发库(DB_PATH 的 SQLite)并重启;开发机与 TestFlight 上的 App 删除重装。
- **U2 沙盒走查补一步**(并入 TASK-32 的 U3):「修改出生信息」只改城市、换到同偏移的另一个时区 → 应弹改绑确认框;换设备登录同一账号走一遍,确认不会把 A 账号的替换报到 B。
- 40.1 建议在后端部署 S4 之前完成(已满足:本任务先于 S4 落地)。

### 总双 review(2026-12-17,dual-review-loop)

3 轮收敛:R1 Three Check 1 个 P3(test_dui_pan.py 注释缩进,修 `37a2955`)+ code-review-expert 0;R2 Three Check 0 + code-review-expert 1 个 P2(promo `_parse_birth_from_form` 返回注解仍是 3 元组,修 `d5ef4e2`,纯注解);R3 双零收敛。两笔修复零行为变化;backend 1881 全绿(`check.py` 全 PASS),iOS 零改动、维持批次基线 1073 passed。已知接受边界全部维持原判,未重开。

### 复核修复(2026-12-23,review 方直接改)

用户 2026-12-23 要求复核后把发现的问题直接改掉、合进 main。

- **pull 路径同类空窗(上文「review 移交的已知边界」第一条)已修**:`SyncManager.pull()` 在队列里有属于当前账号的待补报项时,拉取前先走与 `push` 共用的 `uploadThenFlushPending`(上传 → 补报 → 补传被跳过的盘),本机的盘没有全部传上去就连拉取一起跳过(state 保持上传失败;首次上传失败时旧盘还在云端,拉取会经 `mergeToLocal` 把它塞回本机)。没有待补报项时与原来一样直接拉取。挑「该由当前账号补报的项」的口径抽成 `nextReportablePending()`,`drainOutbox` 与 pull 预检共用;预检读队列失败按「没有」处理并记 error(补报读同一份队列,同样发不出去)。测试:改写 `testPullFlushesPendingBeforePulling`(→ `testPullUploadsThenFlushesPendingBeforePulling`)与 `testReplacementQueuedWhileSignedOutIsReportedBeforeFirstPullAfterSignIn` 的期望顺序,新增 4 条(预先上传的确实是本机新盘 / 预先上传失败不补报不拉取 / 跳过的盘补报后补传再拉取 / 只有别的账号的项时直接拉取)。**这部分未经 Xcode 编译与测试**(review 方在 Linux 容器里改,当时没有可连的 Mac)——见下方 U3。
- 文档漏改两处:`bazi-app-design-doc.md` 接口说明的 content_hash 改到 v3(两条分支都含 IANA 时区名);`docs/时辰未知设计决策.md` 契约行补「TASK-40.1 两条分支都加入时区名」。任务书的文档清单漏了这两处(任务书由 review 方写)。
- `backend/spikes/` 三个实验脚本(`prompt_validation/run_v1_chain_spike.py`、`prompt_validation/run_spike.py`、`xiji_v2_calibration.py`)的 `engine.calculate` 补 `birth_timezone="Asia/Shanghai"`(用例都只记 +08:00,与 `evalkit/runner.py`、`tests/test_xiji.py` 同口径);此前一跑就 TypeError,它们不在任何检查里。
- 范围外顺带:`tests/test_public_chart.py::test_logs_never_contain_birth_info_when_engine_fails`(TASK-45.1)在 Python 3.13 下红——3.13 的回溯会印出整条多行 raise 语句的源码,消息字面量 "bad date" 写在 raise 里就被断言当成泄露。改成先拼好消息再 raise;用「把异常消息拼进日志」的变异实测该用例仍会红。部署镜像是 3.12,线上不受影响。

**U3(需 macOS + Xcode)**:跑 `ChartReplacementTests` 与全量 `QiCompassTests`,确认上面的 iOS 改动编译通过、全绿(预期 1073 + 4 = 1077);红了按测试改,不改期望顺序的口径(先上传 → 补报 → 拉取)。

