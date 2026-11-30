# TASK-25 TASK-20 跟进:锚定测试加固 + 测试容器生命周期 + 路径比较

> 2026-11-30 外评复核(对象:TASK-20 实现 `a5d589a5`)。TASK-20 主体正确(迁移目标改为 `config.url`、补救四分支有测试),本任务只处理复核中发现的测试与健壮性小问题,并记录用户决策。

## 用户决策(2026-11-30,记录在案)

复核指出:2026-11-01 至 11-28 期间的 TestFlight 版本在新布局系统上会把旧数据搬到 App 读不到的位置,而且那些版本首次启动时就已在实际位置建了一个空库,所以 TASK-20 的补救遇到的通常是「两处都有库」,按设计两份都保留、不自动救回。

用户确认:**这段时间只有用户本人的手机装过 TestFlight 版本**。因此:

- **不做**「实际位置是空库 → 备份后用旧库替换」的补救增强
- 用户本人手机若覆盖安装后数据不见:删除 App 重装、重新排盘,已购内容走「恢复购买」
- 把以上决策追加到 `docs/tasks/TASK-20-swiftdata-migration-destination.done.md` 的实施记录末尾

## 背景(复核发现)

1. **锚定测试在库已存在时恒真**:`LegacyStoreMigratorTests.test_storeLocationPin_migrationTargetMatchesActualLandingDirectory` 的契约 2 断言「打开容器后 `config.url` 处有库文件」,但若测试前该处已有库(`preExisting == true`),断言必然成立,验证不了「SwiftData 真的读写 `config.url`」。TASK-05 当年得出「库在共享容器根」的错误结论,很可能就是同一类漏洞:旧测试只要容器根已有库就会通过
2. **4 条 SwiftData「save failed」控制台日志未归属**(TASK-20 实施记录):锚定测试在 `container` 仍被持有时就删除了库文件,是最可能的来源
3. **路径比较不解析符号链接**:`ModelContainerFactory.remediateMisplacedGroupStore` 用 `standardizedFileURL` 比较 `actualStoreDirectory` 与 `groupRoot`,不会解析 `/private/var` 与 `/var` 这类符号链接。若两者实为同一目录但写法不同,会走进「两处都有库」分支,每次启动打一条误报 fault 日志(不会动数据,但会污染排查)
4. **实施记录标签写反**:`TASK-20-swiftdata-migration-destination.done.md` 实施记录约第 87 行写成了「新(容器根)/ 旧(`<group>/Library/Application Support/`)」,应为「新(`<group>/Library/Application Support/`)/ 旧(容器根)」

## 方案

### 1. 锚定测试改为「写入再读回」

不再依赖库文件是否预先存在:

1. 用与 `make()` 相同参数构造 group 配置 `config`,打开容器 A
2. 插入一条带唯一标识(例如 UUID)的哨兵记录并保存;哨兵用 `SchemaRegistry` 中字段最少、无必填关系的模型
3. **释放容器 A**(放进 `do { }` 作用域或显式置为 nil,确保 SQLite 连接关闭)
4. 用 `ModelConfiguration(url: config.url)`(同一 schema)打开容器 B,按唯一标识查回哨兵 → 断言能查到
5. 在容器 B 中删除哨兵并保存,释放容器 B
6. 继续保留契约 1(`migrationDestination(for:) == config.url` 所在目录)

### 2. 测试容器生命周期

- 所有在测试里打开的容器,删除库文件**之前**一律先释放
- 修完后跑全量测试,确认那 4 条 save-failed 日志消失;若仍出现,在实施记录里写明来源

### 3. 路径比较解析符号链接

`remediateMisplacedGroupStore` 中两侧都改为 `resolvingSymlinksInPath().standardizedFileURL` 再比较。新增单测:`groupRoot` 是指向 `actualStoreDirectory` 的符号链接时,返回 nil(不触发补救、不打 fault)。

### 4. 文档

- 更正 TASK-20 实施记录的新旧布局标签
- 追加上面的用户决策

## 测试

- `LegacyStoreMigratorTests` 全绿(含改写后的锚定测试与新增的符号链接用例)
- 在一台已有库的模拟器上跑锚定测试也能真实验证读写位置(验证:临时把读回用的 URL 改成一个错误目录,测试必须失败;还原后通过)
- 全量 iOS 测试全绿

## 验收

- iOS 全量测试全绿;控制台不再出现锚定测试引起的 save-failed 日志
- TASK-20 实施记录标签已更正,用户决策已追加
- 未改迁移与补救的业务逻辑(除路径比较外);未改 SKU / entitlement 映射(`tools/check_sku_sync.py` 不触发);未改 App Group 标识与 Bundle ID
- 真机覆盖安装走查仍为 HITL,并入改名 S06(与 TASK-20 相同,不在本任务范围)

## 全局约束(必读)

- 开工前读 `CLAUDE.md` 全文;SwiftData 约束见其「SwiftData」一节
- commit 必须三段式 body:Why / What / Impact
- 错误显式传播:测试清理里不要用 `try?` 吞掉失败,清理失败应让测试失败或明确记录
- 不得新增任何依赖;新 .swift 文件须 `project.pbxproj` 4 处登记一致 24 位 ID

## 实施记录(2026-11-30 收口,代码 commit `4601953`,文档 commit 见本文件 git blame)

按任务书四项工作实施(模拟器 iPhone 16 Pro Max DA0476D9,zh-Hans):

- **锚定测试改「写入再读回」**(`LegacyStoreMigratorTests`):哨兵用
  UserSnapshotLink(SchemaRegistry 中字段最少、无必填关系的模型,id 带
  `@Attribute(.unique)`);容器 A(group 配置,落盘位置由 SwiftData 自己决定)
  插入哨兵并保存 → do 作用域释放 → 容器 B(显式 `ModelConfiguration(schema:url:)`
  指向 config.url,「config.url 处的库」的独立事实源)按 UUID fetch 断言
  count == 1 → 按测试专属 userId 标记 `task25-anchor-sentinel` 删全部哨兵行
  (顺带清掉历史失败运行残留)→ 释放 B。契约 1(migrationDestination ==
  config.url 所在目录)保留;原「文件存在」契约 2 删除(库已存在时恒真,
  读写往返是严格更强的断言)。库非本次新建不删文件;删文件 removeItem
  显式 `try` 上抛,tearDown 的 `try?` 同步改掉。
- **负向对照实验**(任务书 §测试 第 2 条):临时把容器 B 读回 URL 改成
  测试临时目录下的错误 store → 锚定测试**红**(exit 65,
  `XCTAssertEqual failed: ("0") is not equal to ("1")`,断言文案即布局
  假设被打破);还原后**绿**。失败运行残留在真库的哨兵被还原后的绿跑按
  标记清掉(设计如此),sqlite 实测真库标记行归零。证明改写后的测试真的
  在验证读写位置,不是恒真。
- **测试容器生命周期**:锚定测试容器 A/B 改 do 作用域释放后再删文件;
  `AccountDeleteLocalDeactivationTests` 注入用例把 wContainer/roContainer
  收进 do 作用域——实测 Swift 的 defer 先于局部变量释放执行,容器若活到
  defer 的删文件,就带开着的 SQLite 句柄删库。此外两个 context 显式
  `autosaveEnabled = false`:注入失败留下的 dirty 只读容器会被 SwiftData
  autosave 机制持有到测试结束之后,反复重试 save 刷「save failed」日志
  (全量首跑 9 条:2 条注入用例自身 + 7 条散布在后续
  CompatibilityViewModelBatchTests / DeepAnalysisArchiveLoadTests /
  TranslationFlowTests 运行期间,storeURL 全部指向同一 task16-ro-*.store、
  `NSReadOnlyPersistentStoreOption = 1`);关 autosave 后终跑全量仅剩 2 条,
  均为注入用例的预期错误回显(该用例的注入机制锚点:save 必须真抛,
  测试设计如此,非锚定测试引起)。**TASK-20 记录的 4 条 save-failed
  日志归属至此闭环**:锚定测试 0 条。
- **路径比较解析符号链接**(唯一业务代码改动,
  `ModelContainerFactory.remediateMisplacedGroupStore`):两侧比较改为
  `resolvingSymlinksInPath().standardizedFileURL`;新增单测
  `test_remediationNotTriggeredWhenGroupRootIsSymlinkToActualDirectory`
  (groupRoot 为指向 actualStoreDirectory 的符号链接 → 返回 nil 不触发
  补救;旧实现此场景误报 destinationExists fault,该测试在旧实现下红)。
- **文档**:本文件改名 .done.md 并追加本记录;TASK-20 done.md 第 87 行
  「新(容器根)/旧(...)」标签更正为「新(`<group>/Library/Application
  Support/`)/旧(容器根)」+ 任务书 §用户决策 原文追加至其实施记录末尾;
  `docs/tasks/README-2026-11-27.md` 复核批表格 TASK-25 行由并行批次收尾
  统一更新(避免与 TASK-22 会话同文件撞车,2026-11-30 拍板)。
- 验证:改动前基线 `LegacyStoreMigratorTests` 11/11;改后该类 12/12
  (11 + 新增符号链接用例)+ `AccountDeleteLocalDeactivationTests` 6/6;
  全量 876 用例 0 失败(基线 875 + 新增 1),无环境级 flake;
  `tools/check_sku_sync.py` 未涉及(未动相关文件)。
- 遗留:真机覆盖安装走查仍为 HITL 并入改名 S06(与 TASK-20 相同,未做)。
