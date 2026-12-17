# TASK-32 拍板跟进:hash 精确到分钟与权益改绑 / 手机存 UTC 偏移 / 应用内限流 / 章节命盘 JSON 只留一份

> 来源:TASK-31「拍板记录」里标为「后续任务」的五项决定(D1、D1 补充、D2、D4、D6,2026-12-09 逐题拍板),加上写本任务书时逐题问用户的 4 个改绑细节(见「拍板记录」)。本任务书所在提交只加文档。
>
> **开工前提**:TASK-31 的 31.1–31.5 已完成并合入。31.2 的 hash 金样本与自检(`backend/app/hash_selfcheck.py`)是本任务的护栏,31.3 改过本任务也要动的 `server_context.py`。
>
> **时间要求**:必须在 App 上线前完成,建议在后端部署(S4)前完成。D1、D1 补充、D2 必须在同一个版本上线。
>
> **目标**:
> - 一个 `content_hash` 只对应一张盘(D1);已有用户的 hash 不再随服务端 tzdata 变化(D2)
> - 付费后修改出生信息,每笔购买可以改绑到新盘一次;转错了可以改回最初那张盘一次,改回后不能再转(D1 补充)
> - 纯计算的请求有限流(D4)
> - 线上章节 prompt 与评测机用同一份命盘 JSON(D6)
>
> **对外行为变化**(都来自拍板):
> - 所有 `content_hash` 都会变,开发数据要清(U1)
> - 时辰已知时出生时间的秒必须为 0
> - 解读类请求必须带 UTC 偏移(32.9 起)
> - 新增改绑接口、云同步的「替换」接口,以及 App 里的「修改出生信息」入口
> - 超限返回 429 `RATE_LIMITED`
> - 章节 prompt 里命盘 JSON 的格式变了,内容不变
>
> **结构**:9 个子任务,按编号顺序做,每个子任务单独 commit(32.7、32.8 可以拆成多个 commit)。
> - 32.1–32.6 是后端,每个都能单独合入。合入后旧版 iOS 照常可用,只是 32.3 之后要重新排盘。
> - 32.7、32.8 是 iOS。
> - 32.9 收尾:把偏移改为必填,并同步文档。
>
> **环境**:32.1–32.6 和 32.9 在 Linux 容器里就能完成。32.7、32.8 需要 macOS + Xcode;没有就做完 32.6 后停下,在实施记录里写明。32.9 依赖 32.7,也要等。
>
> **完成协议**:文末追加「# 实施记录」,文件改名为 `TASK-32-decision-followups.done.md`;需要用户亲自做的事单独列在实施记录末尾。

## 背景:为什么要做

1. **一个 hash 会对应两张盘,而且很普遍**。hash 按「墙钟 2 小时时辰桶」算,命盘却按精确到分钟的真太阳时排。真太阳时和钟表时间差几十分钟是常态,例如北京 1990-03-15 这天约差 24 分钟,所以几乎每个时辰桶都跨两个时辰,不是少见的边角情况。
   - 附录 A 扫了这一天的全天(每 5 分钟一个样本,共 288 个):只有 13 个不同的 hash,其中 12 个各自覆盖两种四柱。
   - D4 B1 之后,hash 就是权益和缓存的绑定。同一个 hash 对应两张盘,就是串盘:用户在同一档内改出生时间,手机会把旧盘的解读显示在新盘下面。
2. **hash 会随服务端 tzdata 变**。hash 里有服务端 tzdata 给出的历史 UTC 偏移,而部署镜像不固定 tzdata 版本。TASK-31.2 的金样本和发版自检能发现这种变化,但避免不了。
3. **付费后改出生信息就丢购买**。现在跨 2 小时档改时间就要重新买(`MONETIZATION.md`「修改生辰触发重购」);D1 之后改一分钟也是如此。
4. **纯计算请求没有限流**。入口 Caddy 不限流,应用的每日额度只数真正调用 AI 的请求;排盘一次约 55–80 ms,2 核服务器每秒几十个请求就能占满。
5. **评测机测的不是线上真实发出的 prompt**。线上章节命盘 JSON 由一个模仿旧 iOS 格式的函数生成,评测机用的是另一个函数(TASK-31 附录 D:400 盘里逐字节相同的是 0 个)。

遇到任务书没写到的情况,按这条判断:**按拍板记录执行;拍板没覆盖的,选不扩大数据保留、不放宽权益的做法,并写进实施记录交给用户确认。**

---

## 拍板记录

### 用户的决定

D1–D6 拍板于 2026-12-09(细节和当时核实的事实见 TASK-31「拍板记录」)。改绑的 4 个细节是写本任务书时问的,同日拍板。

| 编号 | 决定 | 落在 |
|---|---|---|
| D1 | `content_hash` 按精确到分钟的出生时刻计算,一个 hash 只对应一张盘 | 32.3 |
| D1 补充 | 付费后修改出生信息导致 hash 变化:权益可改绑到新 hash,每笔购买限 1 次,服务端记录 | 32.4、32.8 |
| 改绑 · 改回原盘 | 转错了可以改回这笔购买最初绑定的盘,限 1 次;改回后这笔购买不能再转到任何盘(包括刚才那张)。一笔购买最多看过两张盘(2026-12-09 拍板) | 32.4、32.8 |
| 改绑 · 身份 | 登录用户按账号核对;匿名用户凭「本机安装 ID(`user_local_id`)+ 交易号」核对,与现有兑换接口的本人核对同口径。删 App 重装后安装 ID 变了,匿名购买就改绑不了(与现在匿名重装后恢复不了购买一样) | 32.4 |
| 改绑 · 同步 | 以服务端为准:改绑时服务端直接把这笔购买绑定的命盘改成新盘,并记一条改绑记录(用来限次)。恢复购买、换设备拉取,拿到的都是新盘 | 32.4、32.5 |
| 改绑 · 旧解读 | 改绑后,旧盘在手机上已生成的付费解读删除。改绑视为「更正出生信息」,同时堵住「买一次,先看自己的,再改成别人的」 | 32.7、32.8 |
| 改绑 · 入口 | 「我的」页新增「修改出生信息」。改自己的信息时,深度解析和涉及自己的合盘购买一起改绑(每笔各算一次);在合盘里修改对方信息时,这一对的合盘购买改绑。改绑前弹确认框,写明每笔只能转一次(转错可改回原盘一次)、旧盘解读会删除 | 32.8 |
| D2 | 首次排盘时服务端返回算出的 UTC 偏移,手机存下;之后所有带出生信息的请求都带上它,服务端直接用,不再查 tzdata | 32.2、32.7、32.9 |
| D3 | hash 自检只在发版步骤里跑 | TASK-31.2 实现;本任务 32.2、32.3 更新样本 |
| D4 | 应用内令牌桶限流,按用户 / IP,只用标准库 | 32.6、32.7 |
| D6 | 去掉「与旧 iOS 逐字节一致」的约束,命盘 JSON 只留 `build_v1_chart` 一个生成函数,线上和评测机共用 | 32.1 |

### 本任务书定的实现口径(不是用户拍板)

下面这些是写任务书时为了把决定落地而定的。实施中发现某条不妥,停下来写进实施记录,不要自行改口径。

1. hash v2 的组成:墙钟时间精确到分钟 + UTC 偏移(秒)+ 性别 + 经度 + 子时规则。时辰未知分支只把偏移的单位从分钟改成秒,其余不变(32.3)。
2. 时辰已知时,出生时间的秒和微秒必须为 0,否则返回 422。允许秒,同一个 hash 又会对应不同的盘(32.3)。
3. 偏移只来自服务端的排盘响应,永远不从表单来;服务端只做 ±18 小时的防呆校验。tzdata 现在给出的偏移与请求不同时,只记日志,不改结果(32.2)。
4. 引擎计算「当前」四柱时,按出生地的 IANA 时区换算现在的时刻,不再用出生时刻的偏移(32.2,附录 B)。
5. 改绑接口:
   - 批量、全有或全无,带 `dry_run` 预检
   - 目标盘已有同类权益、目标与现绑定是同一张盘时,都不转
   - 已退款 / 吊销的购买不能转
   - 改回最初那张盘不占「1 次」,但也只能改回一次;改回后整笔冻结,不能再转(32.4)
6. 云同步加「替换记录」:换盘后旧盘不会被别的设备再推回云端,也不会被新设备拉下来。补时辰今天就有这个问题,一并修(32.5、32.7)。
7. 修改出生信息时,旧盘的本机解读一律删除,不论有没有购买、购买有没有转成功:旧盘修改后在 App 里已没有入口,留着也看不到(32.7)。
8. 限流的默认阈值与覆盖的端点见 32.6;改绑请求按项数扣令牌。
9. D6 不 bump `PROMPT_VERSIONS`;评测机里的链字段违约按线上 503 处理,不再用默认值兜底(32.1)。
10. 偏移到 32.9 才改为必填:这样 32.1–32.6 每个都能单独合入,不会让还没改的 iOS 立刻报错。

### 不做

- 问事:余额是全局钱包,不受影响;旧盘的问事对话也不删。
- 多人命盘管理 UI(v2)。
- 合盘对子的本机合盘快照不在,或 B 盘快照不在时,这一对的购买不能改绑,确认框里标「无法转移」。
- 已退款或吊销的购买不能改绑。

---

## 0. 执行须知(开工前读完)

### 0.1 规则

1. 先读 `CLAUDE.md` 全文。本任务书与 `CLAUDE.md` 冲突时,以 `CLAUDE.md` 为准:停下来,把冲突写进实施记录,不要自行取舍。下面这些改动是任务本身要做的,不算冲突:32.1、32.3、32.9 改写 `CLAUDE.md` 里与新代码不符的句子。
2. 在独立分支上开发:分支名按你所在环境的要求,没有要求就用 `task-32-decision-followups`。基于包含本任务书、且已合入 TASK-31 的提交。不直接提交 `main`,不改写历史,不 force push。
3. commit 标题用 `<type>(<scope>): TASK-32.N <标题>`,例如 `feat(backend): TASK-32.4 权益改绑接口`。body 必须有 `Why:` / `What:` / `Impact:` 三段(`CLAUDE.md` 全局约束)。`tools/check.py` 的提交格式检查在 TASK-31.5 之前从未真正执行过;开工时先确认它会对缺段的 commit 报 FAIL,不会就自己逐个核对。
4. 不新增任何依赖:后端只用标准库与已有依赖,iOS 不加新的 Swift Package。
5. 错误显式传播:不写空 `except` / 空 `catch`,不用默认值掩盖失败。
6. **禁止改动**。任何子任务都不许碰下面这些;如果某一步看起来非改不可,停下来报告:
   - prompt 模板正文;`PROMPT_VERSIONS`(32.1 明确不 bump)、`COMPATIBILITY_RULE_VERSION`、`XIJI_RULE_VERSION`、iOS `expectedEngineRuleVersion`
   - 排盘规则(四柱、真太阳时、喜忌、神煞、大运等)。允许的引擎改动只有 32.2 的两处:「当前时刻按出生地时区换算」,以及结果里新增 `utc_offset_seconds` 键
   - 每日额度和退次数规则(含 TASK-31.4 定的豁免集合)
   - SKU、`PRODUCT_MODULE_MAP`、购买 / 兑换 / 恢复流程。改绑是新增的接口,不改兑换
   - 后端请求字段的 `max_length`
   - 站点内容(`site/src/content/**`)。例外:32.9 核对隐私页后确实需要补一句的,按官网守护栏改
7. **上线前没有存量用户**:不为旧 hash、旧快照、旧缓存行写兼容或迁移代码。开发数据由用户清(U1)。新表一律 `CREATE TABLE IF NOT EXISTS`。
8. 本任务书里的行号以 `e4409656` 为准(TASK-31 会改其中一部分文件),只作定位参考;动手前按符号名搜索。
9. 附录里的脚本是临时工具:放在仓库外(例如 `/tmp/task32/`),**不要提交**。它们都已在 `e4409656` 上实测可用。
10. 新的 iOS `.swift` 文件必须在 `project.pbxproj` 里登记 4 处,用一致的 24 位 ID,漏登记会静默不编译。动 UI 前先读 `DESIGN.md`。新增含中文的界面文案后跑 `python3 tools/build_songti_fonts.py --verify`。

### 0.2 环境准备

```bash
python3 -m venv backend/.venv                          # .venv 已在 .gitignore
backend/.venv/bin/pip install -r backend/requirements.txt
(cd site && npm ci)                                    # check.py 的 site-* 项要用
python3 -m pip install --user fonttools brotli         # site-og-fonts / songti 两项要用
```

- 单独运行、会 import 后端代码的脚本(附录 A、B 和 `python -m app.hash_selfcheck`)需要环境变量 `JWT_SECRET_KEY`,随便给个字符串即可。pytest 由 `backend/conftest.py` 自动设置。
- macOS:直接用已有的 `backend/.venv`;Rosetta(x86_64)终端里要加 `arch -arm64` 前缀,或用 `python3 tools/backend_python.py` 打印出的命令。

### 0.3 基线(开工时自己记)

本任务基于 TASK-31 完成后的代码,测试数会变,所以基线由你开工时实测,写进实施记录:

| 检查 | 命令 |
|---|---|
| backend pytest | `(cd backend && .venv/bin/python -m pytest -q)` |
| 全量检查 | `python3 tools/check.py --all`(city-db 为 NOT-RUN 是已拍板的,其余应 PASS 或 MANUAL) |
| hash 自检 | `(cd backend && JWT_SECRET_KEY=x .venv/bin/python -m app.hash_selfcheck; echo "exit=$?")`,应为 0 |
| 评测机 dry-run | `(cd backend && JWT_SECRET_KEY=x .venv/bin/python -m evalkit.runner --dry-run --output-dir /tmp/task32/dry_base)`,160/160 |
| iOS | Xcode 跑 QiCompassTests(macOS) |
| 环境 | Python 版本;系统 tzdata 版本(`zoneinfo.TZPATH` 下 `tzdata.zi` 首行) |

测试数只允许因「新增测试」而增加。删除或合并任何测试,都要在该 commit 的 `Impact:` 写明原因。

### 0.4 遇到这些情况就停下

停下后写进实施记录,不要自己变通:

- TASK-31 没做完:`backend/app/hash_selfcheck.py` 不存在,或 TASK-31 的实施记录显示 31.1–31.5 有未完成项
- 32.1:评测机 dry-run 渲染与改动前不同(附录 C);或者合盘 / 每日的 prompt 会随当前时间变化,而且在测试里固定不了 `now`
- 32.2:任何一个金样本的 hash 变了(32.2 不应改变任何 hash);或者改完后附录 B 仍有「不同的键」
- 32.3:改完后附录 A 仍有一个 hash 覆盖两种四柱
- 32.4、32.5:发现权益表、同步表不在同一个 SQLite 文件里(两张新表的事务都依赖这一点;`app/auth/account_deletion.py` 的 docstring 说是单一文件)
- 32.7、32.8:需要给任何 SwiftData `@Model` 加字段(本任务的设计不需要),或者需要改购买 / 兑换流程
- 32.9:iOS 还没有在所有解读类请求里带偏移(32.7 没完成)
- 需要碰 0.1 第 6 条里的禁止项

---

## 总览

| 子任务 | 内容 | 阶段 | 环境 | 风险 | 依赖 |
|---|---|---|---|---|---|
| 32.1 | 章节命盘 JSON 只留 `build_v1_chart`;评测机改用线上同一套组装;删 iOS 镜像,合盘 / 每日 parity 测试改成固定快照(D6) | A 后端 | Linux | 中(线上章节 prompt 字节变化) | — |
| 32.2 | 请求 / 响应加 UTC 偏移;唯一的出生时刻解析入口;引擎「当前时刻」按出生地时区(D2,hash 值不变) | A | Linux | 低 | — |
| 32.3 | hash v2:精确到分钟 + 偏移秒;秒必须为 0;重算金样本(D1) | A | Linux | 中(全部 hash 变化) | 32.2 |
| 32.4 | 权益改绑接口 `POST /api/entitlement/rebind`(D1 补充) | A | Linux | 中(动权益表) | 32.3 |
| 32.5 | 云同步替换记录 `POST /api/sync/replace`,push / pull 配套 | A | Linux | 低 | — |
| 32.6 | 应用内令牌桶限流,429 `RATE_LIMITED`(D4) | A | Linux | 低 | 32.4 |
| 32.7 | iOS:存 / 带偏移;共用的「替换本机命盘」例程(补时辰改用它);同步替换;429 处理 | B iOS | macOS + Xcode | 中 | 32.2、32.5、32.6 |
| 32.8 | iOS:「修改出生信息」入口与改绑确认流程;合盘修改对方时改绑 | B | macOS + Xcode | 中 | 32.4、32.7 |
| 32.9 | 解读类请求的偏移改为必填;文档收尾 | C 收尾 | 任意 | 低 | 32.1–32.8 |

---

## 32.1 章节命盘 JSON 只留一份,评测机用线上同一套组装(D6)

**现状**:

- 线上章节(M0–M7)的命盘 JSON 由 `backend/app/context_assembler.py` 的 `build_v1_chart_mirror` 生成(约 123 行)。它是为了与旧 iOS 组装逐字节一致而手写的第二份实现。输出流程:先得到键名排序的紧凑 JSON,`translate_context` 的三个 enrich 再把它输出成 `indent=2`,键按字母序。
- 评测机的 `backend/evalkit/runner.py::_build_chart_json` 是 `build_v1_chart`(`engine/chart_builder.py`)加 `json.dumps(ensure_ascii=False, indent=2)`,键按插入序。`translate_context` 的注释写明:对 `build_v1_chart` 直出的 chart,enrich 是 no-op。
- 随机 400 盘(TASK-31 附录 D):逐字节相同的是 0 个,内容相同的 393 个;另外 7 个都是从格盘,线上没有 `xiji_detail` 键,评测机写的是 `null`。
- 链字段两边也不同:
  - 线上用 `canonical_chain_value`(`app/api/interpret/output_contracts.py`):键名排序 + 紧凑分隔符;生成侧链字段缺失或超长 → 503(`_validate_chain_fields`)
  - 评测机 `_write_back_chain_ctx`(约 538 行)用 `json.dumps(ensure_ascii=False)`,缺字段时用 `{}` / `[]` 兜底继续跑下游
- 镜像唯一的特殊处理(容忍时辰未知盘缺柱)在线上走不到:时辰未知盘的引擎结果里 `meta` 恒为 `None`,镜像因此返回 `None`,请求 422。
- 合盘 / 每日的逐字节 parity 测试(`tests/test_context_assembler.py` 的 `test_compat_prompt_bytes_equal_ios_assembly` / `test_daily_prompt_bytes_equal_ios_assembly`)依赖 `backend/tests/fixtures/ios_context_mirror.py`,即手写的旧 iOS 组装镜像。

**改法**:

1. 在 `context_assembler.py` 新增唯一实现 `chapter_chart_json(result) -> str`:
   - 先做完整性检查,缺任一项就抛 `InvalidInputError`(422,沿用 `chapter_chart_context` 现有文案)。逐条移植 `build_v1_chart_mirror` 现在返回 `None` 的条件(日柱缺失、`meta` 缺失、`current_year_pillar` 缺失等),一条不漏;再加上时柱缺失(`build_v1_chart` 遇到会直接 KeyError / TypeError)。
   - 然后返回 `json.dumps(build_v1_chart(result), ensure_ascii=False, indent=2)`,即评测机现行口径。
   - `chapter_chart_context` 改为调用它。
2. 删掉 `build_v1_chart_mirror`,以及删掉后不再被引用的辅助函数和常量。先 grep 确认再删;候选有 `_STRENGTH_LABEL`、`_gz`、`_zhis`。`_pillar_or_none` 还被合盘 / 每日使用,保留。模块 docstring 里「对 ios_context_mirror 逐行核对」之类的说法一并改掉。
3. 评测机:
   - `_build_chart_json` 改为直接调用 `chapter_chart_json`。
   - `output_contracts.py` 的 `_chain_fields_produced_by` 改名为公开的 `chain_fields_produced_by`,线上和评测机共用;`_validate_chain_fields` 同样公开为 `validate_chain_fields`。
   - `_write_back_chain_ctx` 改为:先调 `validate_chain_fields(module, parsed)`。违约就把该条目记为 error(文案写明「链字段违约,线上会 503」),不写回;写回时对 `chain_fields_produced_by(module)` 里的每个字段取 `canonical_chain_value(parsed[name])`。下游因此缺字段渲染失败时,按评测机现有的错误路径记 error,不用 `{}` / `[]` 兜底。
   - 评测结果里可能因此多出 error 条目。这些都是线上本来就会返回 503 的情况,D6 要的正是让评测机暴露它们。
   - dry-run 不经过写回(`runner.py` 约 489 行的 `if not dry_run`),占位链字段 `_DRY_RUN_PLACEHOLDERS` 不动。
4. 合盘 / 每日的 parity 测试改成固定快照:
   - **先**在改动前的代码上,为这两个测试覆盖的每一组(语言 × 模块 / 盘)生成服务端组装渲染出的 prompt,存成 `backend/tests/fixtures/prompt_snapshots/` 下的文本文件,文件名包含语言和模块。这些输出现在与 iOS 镜像逐字节相等,所以快照就是旧口径本身。
   - 生成前确认这些 prompt 不随当前时间变化:用两个不同的 `now` 各生成一次,应逐字节相同。不同就在测试里固定 `now`,并在实施记录里说明。
   - 两个测试改为断言「服务端组装渲染结果 == 快照文件」,测试名去掉 `ios`。
   - 删掉 `backend/tests/fixtures/ios_context_mirror.py` 和对它的所有引用,包括 `tools/check.py` 的 `context-assembly` 映射里那一行,以及 `tests/test_interpret_server_context.py` 里调用 `build_v1_chart_mirror` 的辅助函数(改用 `chapter_chart_json`)。
5. 新增两条测试,锁定「线上 = 评测机」:
   - 同一张盘(普通盘和从格盘各一),线上组装渲染出的 M0 prompt 与评测机渲染出的 M0 prompt 逐字节相同。
   - 给定同一组 M0–M6 的固定输出,评测机为 M1–M7 渲染的 prompt 与线上服务端组装渲染的 prompt 逐字节相同。线上侧直接调用组装与渲染函数即可,不必走 HTTP。
6. `PROMPT_VERSIONS` 不 bump:模板正文没变,而 32.3 改 hash 后所有缓存键都会变,旧缓存反正用不上。在 `backend/app/ai/prompts/CHANGELOG.md` 记一条:章节命盘 JSON 改由 `build_v1_chart` 生成,键序变化,从格盘多出 `"xiji_detail": null`;模板未改、版本不变,原因同上。
7. 文档:
   - `CLAUDE.md`「服务端组装 · hash 即绑定守护栏」:强制项的文件清单删去 `ios_context_mirror.py`;硬约束 ② 改为「合盘 / 每日 prompt 与 `tests/fixtures/prompt_snapshots/` 逐字节相同(三语);章节 prompt 与评测机渲染逐字节相同」。
   - `docs/服务端上下文与章节链设计决策.md`(约 23 行,以及 §6 里提到镜像的地方)、`docs/ONBOARDING.md` 里提到镜像的地方同步改。

**验收**:

- `python3 tools/check.py` 的 context-assembly、backend-tests 两项 PASS。
- 评测机 dry-run 渲染与改动前逐字节相同(附录 C)。线上章节 prompt 变了而评测机没变,说明是线上向评测机对齐了。
- `grep -rn "build_v1_chart_mirror\|ios_context_mirror" backend tools CLAUDE.md docs` 只剩 `docs/tasks/` 下的历史记录。
- 评测机真实评测(160 次调用 + L2 失败项人工复核)由用户做(U2),不在本子任务内跑。

---

## 32.2 请求带 UTC 偏移;唯一的出生时刻解析入口;「当前时刻」按出生地时区(D2)

**现状**:

- 每个带出生信息的请求,服务端都用 tzdata 把钟面时间解析成带偏移的时刻(`app/core/tz_resolution.py::resolve_wall_time`),再算 hash、排盘。解析发生在两处:
  - `context_assembler.compute_chart`:排盘、解读、翻译、问事
  - `engine/compatibility.py` 的合盘 B 盘(约 372 行)
- 带出生信息的请求模型有两个:`BaziCalculateRequest`(排盘;解读 / 翻译的 `birth`、`birth_b`,问事的 `birth` 都复用它)和合盘的 `PersonBInput`。
- 排盘响应 `BaziCalculateResponse` 不返回用到的偏移,iOS 也不存。hash 里的偏移是 `utcoffset_minutes`,即向下取整到分钟的偏移。
- 引擎 `bazi_engine.py` 约 302 行:`now_local = self._now.astimezone(birth.tzinfo)`,用出生时刻的 tzinfo 换算「现在」。附录 B 的结果:出生时刻换成固定偏移后,14 个金样本用例的 hash 和四柱全部一致,只有 3 个用例的 `current_hour_pillar` 不同。这 3 个用例出生时的偏移与该时区现在的偏移不同(印度 1945、美国夏令时重复段、巴西夏令时)。

**改法**:

1. 请求加字段 `utc_offset_seconds: int | None = None`,`BaziCalculateRequest` 和 `PersonBInput` 都加。
   - 校验:整数,`-64800 ≤ x ≤ 64800`(±18 小时)。tzdata 里 1900 年以后的真实偏移都在 ±15 小时以内,这只是防呆。
   - 字段描述写明:首次排盘不传;之后从存档快照里取服务端返回的值,原样回传。
2. 排盘响应 `BaziCalculateResponse` 加 `utc_offset_seconds: int`(必有),即本次排盘实际用的偏移。
   - 引擎结果新增同名键,值为出生时刻 `utcoffset()` 的秒数。它不进 v1 chart,也不进 prompt。
   - 合盘响应的 `person_b_chart` 是同一个模型,自然带上 B 盘的偏移。
3. 在 `tz_resolution.py` 新增唯一的解析入口 `resolve_birth_instant(wall, tz_name, utc_offset_seconds)`:
   - 没给偏移:行为与现在的 `resolve_wall_time` 完全相同,PEP 495 fold=0 规则不变。
   - 给了偏移:出生时刻 = `wall.replace(tzinfo=timezone(timedelta(seconds=x)))`,不查 tzdata。
   - `dst_flags` 仍用 `resolve_wall_time(wall, tz)` 求,只用于提示文案,不进 hash、不进命盘。
   - tzdata 现在给出的偏移与 x 不同时,记一条 info 日志 `tz.offset_drift`,字段只含时区名、出生年份和两个偏移,不记完整出生时间。请求照常成功。
   - `ResolvedBirth` 增加 `utc_offset_seconds`。`compute_chart` 和合盘 B 盘的解析都改用这个入口,不再各自调 `resolve_wall_time`。
4. 引擎:`now_local` 改按 `ZoneInfo(birth_timezone)` 换算。`birth_timezone` 为 `None` 时保留 `birth.tzinfo`;现有调用点都传了时区,补一条测试确认这一点。
5. **hash 公式不动**,仍是 `utcoffset_minutes`,32.3 再改。所以本子任务不改变任何 hash,31.2 的金样本必须原样通过。
6. `app/hash_selfcheck.py` 增加「带偏移」路径:14 个用例各再跑一次,把该用例自己的偏移作为 `utc_offset_seconds` 传入,结果必须与不带偏移时相同。输出里区分两类用例:不带偏移的用例变了,说明 tzdata 变了(只影响新排的盘);带偏移的用例变了,说明 hash 公式或引擎变了。两类都按 D3 退出码 1,不上线。
7. 测试:
   - 14 个金样本用例带偏移与不带偏移:hash、四柱、`dst_flags` 都相同。
   - 带一个与 tzdata 不同的偏移(例如北京 1990 年传 +9 小时):hash 与不传时不同,`tz.offset_drift` 日志被记录,请求成功。
   - 超出 ±18 小时、非整数 → 422。
   - 固定 `now`:印度 1945 用例带偏移与不带偏移的 `current_hour_pillar` 相同。
   - `/api/bazi/calculate` 响应含 `utc_offset_seconds`,等于 `resolve_wall_time` 给出的偏移。
   - 合盘模式 B:`person_b` 带偏移时,B 盘按这个偏移排;`person_b_chart.utc_offset_seconds` 等于传入值。

**验收**:

- `python3 tools/check.py` 全部 PASS,包括 31.2 的金样本测试和 context-assembly。
- 附录 B 的 14 行全部是 `不同的键=[]`。

---

## 32.3 hash v2:精确到分钟,偏移按秒(D1)

**现状**:

- `backend/app/core/content_hash.py`,时辰已知分支的 payload:`birth_2h_bucket`(墙钟 2 小时时辰桶)+ `utcoffset_minutes` + `gender` + `longitude`(6 位小数)+ `zi_hour_rule`。时辰未知分支:日期 + `late_night` + 柱歧义 + `utcoffset_minutes` + 性别 + 经度 + 子时规则。
- 附录 A:北京 1990-03-15 全天 288 个样本只有 13 个 hash,其中 12 个各覆盖两种四柱。

**改法**:

1. 时辰已知分支的 payload 改为:
   ```python
   {
       "birth_wall_minute": "1990-03-15T13:05",  # 墙钟时间,精确到分钟
       "utcoffset_seconds": 28800,
       "gender": gender,
       "longitude": round(longitude, 6),
       "zi_hour_rule": zi_hour_rule,
   }
   ```
   - 时辰未知分支:`utcoffset_minutes` 改为 `utcoffset_seconds`,其余不变。
   - 删掉 `birth_two_hour_bucket`,先 grep 确认没有别处引用。`shichen_bucket` 还被真太阳时的边界检测使用,保留。
2. 时辰已知时,`birth_datetime` 的秒和微秒必须为 0,否则 422。
   - 校验加在 `BaziCalculateRequest` 和 `PersonBInput` 的校验器里;时辰未知时不校验,钟面时间只取日期。
   - iOS 现有的构造点都已经把秒置 0:`DeepAnalysisViewModel.swift` 两处 `second: 0`(约 654、777 行),`ChartSnapshotStore.addHourRequest` 的 `comps.second = 0`。32.7 补测试锁定。
3. 改写 `content_hash.py` 的模块 docstring:
   - 删掉「同区同时辰仍共享」「birth_2h_bucket」等旧说法,以及 31.2 补的「同一个 hash 可能对应时柱不同的盘」。
   - 写明 hash v2 的组成;一个 hash 只对应一张盘;偏移来自请求(D2),首次排盘时来自 tzdata。
4. 重算 31.2 的金样本:14 个用例的 hash 全部会变,这是有意的。把新值和生成环境写进 `hash_selfcheck.py`,记录的偏移从分钟改成秒。commit 的 `Impact:` 写明「全部 hash 变化,开发数据需清空(U1)」。
5. 测试:
   - 把附录 A 改写成 pytest,控制在几秒内:北京 1990-03-15 13:00–13:59 每分钟一个样本。断言不同 hash 的个数 = 样本数,且没有一个 hash 覆盖两种四柱。
   - 时辰已知、秒不为 0 → 422;时辰未知、秒不为 0 → 照常通过。
   - 夏令时重复段:同一钟面时间、两个不同偏移 → 两个不同的 hash。
6. 文档:
   - `docs/服务端上下文与章节链设计决策.md` §6.4 第 3 条(31.2 改过):hash 变化的来源只剩「用户改了出生信息 / hash 公式变化」。删去「服务端 tzdata 变化」(D2 之后已有的盘不受影响,只有新排的盘用新数据)和「同 hash 不同盘」。
   - `命理引擎设计决策.md` 决策 3 的 `snapshot_id` 定义写的是「精确到时辰, 2小时粒度」:加一段 2026-12 修订,说明改为精确到分钟,并指向本任务。历史叙述不删。
   - `docs/时辰未知设计决策.md` 里把 2 小时时辰桶当作现行契约的地方(约 25、222 行)加注:时辰已知分支已改为精确到分钟。

**验收**:

- `python3 tools/check.py` 全部 PASS。
- `(cd backend && JWT_SECRET_KEY=x .venv/bin/python -m app.hash_selfcheck; echo "exit=$?")` 输出 `exit=0`。
- 附录 A 输出 `不同 hash=288 覆盖不止一种四柱的 hash=0`。

---

## 32.4 权益改绑接口(D1 补充)

**现状**:

- 权益表 `entitlement`(`backend/app/entitlement/store.py`)以 `transaction_id` 为主键。`content_hash` 列存的是深度解析的命盘 hash,或合盘的 `compatibility_hash`。`get_active` 按 (hash, module, user_id 或 user_local_id) 查有效权益。
- 兑换接口 `POST /api/entitlement/redeem`(`backend/app/api/entitlement.py`)这样核对本人:登录用户 `user_id` 相同,或 `user_local_id` 相同;匿名请求不走 `user_id` 维度。同一交易换 hash 重放 → 403(2026-08-23 的修复)。
- 现在没有任何改绑能力。

**改法**:

1. 新表,建在权益表所在的 SQLite 文件里,由 `EntitlementStore.init_schema` 创建:
   ```sql
   CREATE TABLE IF NOT EXISTS entitlement_rebind (
       transaction_id TEXT PRIMARY KEY,   -- 一笔购买只能有一行,即只能改绑一次
       from_hash      TEXT NOT NULL,
       to_hash        TEXT NOT NULL,
       rebound_at     TEXT NOT NULL,
       reverted_at    TEXT               -- 改回原盘的时间;非空 = 已改回,整笔冻结
   );
   ```
2. 新接口 `POST /api/entitlement/rebind`,放在 `api/entitlement.py`。请求:
   ```
   user_local_id: str          # 与 redeem 同口径(strip + 非空)
   dry_run: bool = False
   items: list[RebindItem]     # 1–10 项,transaction_id 不得重复
   RebindItem:
     transaction_id: str
     module: "bazi_deep" | "compatibility"
     birth: BaziCalculateRequest           # 深度解析 = 新盘;合盘 = A 盘
     birth_b: BaziCalculateRequest | None  # 合盘必填(B 盘);深度解析必须为空
     compat_context: Context | None        # 合盘必填;深度解析必须为空
   ```
   - `birth` / `birth_b` 必须带 `utc_offset_seconds`(新接口没有旧客户端),且时辰已知;合盘的两张盘都不能是日柱歧义盘。这与付费墙、合盘的现有限制同口径,违反 → 422。
   - 目标 hash 由服务端计算:深度解析 = `compute_chart(birth)["content_hash"]`;合盘 = `compute_compatibility_hash(A 盘 hash, B 盘 hash, compat_context)`。排盘走 `run_in_threadpool`。
3. 每一项的状态。`dry_run=true` 时只返回状态,不写库:

   | 状态 | 条件 |
   |---|---|
   | `not_available` | 交易不存在;或不属于请求方(与 redeem 同口径的本人核对);或已退款 / 吊销;或 `module` 与交易不符 |
   | `rebound` | 已有改绑记录,且权益行当前就绑在本次目标上:未改回时目标 = `to_hash`,已改回时目标 = `from_hash`(重试,幂等成功) |
   | `revertible` | 已有改绑记录、尚未改回,目标 = `from_hash`(改回最初那张盘) |
   | `already_rebound` | 已有改绑记录,目标不是上面两种:未改回时转到第三张盘;已改回后再转到任何盘(包括 `to_hash`) |
   | `same_chart` | 没有改绑记录,目标等于当前绑定的 hash |
   | `target_entitled` | 请求方在目标 hash、同一 module 上已有有效权益(改回时也查:用户可能已经给原盘重新买过) |
   | `movable` | 以上都不是(没有改绑记录的首次转移) |

   判定顺序:`not_available` → `rebound` → `same_chart` → `target_entitled`(查的是本交易以外的权益)→ `revertible` / `already_rebound` → `movable`。

4. `dry_run=false`:
   - 在一个 SQLite 事务里(`BEGIN IMMEDIATE`)重新判定所有项。只要有一项不是 `movable`、`revertible` 或 `rebound`,整批不写,返回 409 `REBIND_CONFLICT`(新错误码)。`not_available` 也返回 409 而不是 403:不比 dry_run 多暴露「交易存不存在」,也避免 iOS 把它当成兑换失败的 403 处理。
   - 全部可行时,对每个 `movable` 项先执行 `UPDATE entitlement SET content_hash=:to WHERE transaction_id=? AND content_hash=:from AND is_active=1`,影响行数必须为 1,否则回滚并返回 409;再插入 `entitlement_rebind`。
   - 对每个 `revertible` 项:`UPDATE entitlement SET content_hash=:from_hash WHERE transaction_id=? AND content_hash=:to_hash AND is_active=1`,再 `UPDATE entitlement_rebind SET reverted_at=? WHERE transaction_id=? AND reverted_at IS NULL`,两条影响行数都必须为 1,否则回滚并返回 409。
   - 响应:`{"dry_run": bool, "items": [{"transaction_id", "module", "status", "to_hash", "rebound_at", "reverted_at"}]}`(`to_hash` 是本次目标)。提交成功时每项都是 `rebound`。
   - 日志与 redeem 同口径(`user_local_id` 只记前 8 位):记 transaction_id、module、状态,以及 from / to hash 的前 12 位。
5. 新错误类 `RebindConflictError`(409,code `REBIND_CONFLICT`),加在 `app/errors.py`。
6. 删号:`app/auth/account_deletion.py` 在同一个事务里匿名化该用户交易的 `entitlement_rebind` 行,`from_hash` / `to_hash` 改为哨兵 `deleted`,与 entitlement 行的处理同口径(hash 可以穷举还原出生信息)。模块 docstring 的表清单、`tests/test_account_deletion.py`、`docs/账号删除端点设计决策-2026-11-24.md` 的数据清单都补上。
7. 退款 / 吊销 webhook 不用改:它们按 `transaction_id` 停用权益行,改绑后行里的 hash 已经是新盘,停用的就是新盘的权益。补一条测试锁定。
8. 兑换接口不改:改绑后用旧 hash 重放 `redeem`,仍按现有的换 hash 拒绝逻辑返回 403。补一条测试锁定。
9. 测试(新文件 `tests/test_entitlement_rebind.py`):
   - 表里每个状态各一条。
   - 匿名本人(`user_local_id`)和登录本人(`user_id`)都能改绑;他人的交易 → `not_available`,提交时 409。
   - 一批两项、其中一项冲突 → 整批不写。
   - 改绑后 `get_active(新 hash)` 命中,`get_active(旧 hash)` 不命中;`GET /api/entitlement/list` 返回新 hash。
   - 重试幂等。
   - 改绑后再改到第三张盘 → `already_rebound`。
   - 改回原盘:dry_run → `revertible`;提交后 `get_active(原盘)` 命中、`get_active(Y)` 不命中,`reverted_at` 非空;重试 → `rebound`。
   - 改回后再转到 Y 或第三张盘 → `already_rebound`。
   - 用户已给原盘重新买过,再改回 → `target_entitled`。
   - 合盘项:目标 = 按新 A、B 盘和语境算出的 `compatibility_hash`。

**验收**:`python3 tools/check.py` 全部 PASS。如果改了 `models/entitlement.py`,sku-sync、swift-contracts 两项也会跑,应照常通过,因为 `PRODUCT_MODULE_MAP` 没动。

---

## 32.5 云同步的替换记录

**现状**:

- 云同步表 `user_chart_sync`(`backend/app/sync/store.py`)按 (user_id, content_hash) 唯一。`/api/sync/push` 全量 UPSERT 本机已关联的盘;`/api/sync/pull` 返回云端全部盘。iOS `SyncManager.mergeToLocal` 只补本机缺的盘,不删。
- 同步没有删除。用户在设备 A 改出生信息(或补时辰,`AddHourSheet`)后:
  - 旧盘留在云端;
  - 设备 B 拉取后,新旧两张盘都被关联;新设备拉取也一样;
  - 设备 B 下次推送,还会把旧盘写回云端。
- 这与拍板「换设备拉取,拿到的都是新盘」和「旧盘解读删除」矛盾。补时辰今天就有这个问题。

**改法**:

1. 新表,建在同步表所在的 SQLite 文件里,由 sync store 创建:
   ```sql
   CREATE TABLE IF NOT EXISTS user_chart_replacement (
       user_id     TEXT NOT NULL,
       old_hash    TEXT NOT NULL,
       new_hash    TEXT NOT NULL,
       replaced_at TEXT NOT NULL,
       PRIMARY KEY (user_id, old_hash)
   );
   ```
2. 新接口 `POST /api/sync/replace`,要求登录,鉴权与 push 相同。请求 `{old_hash, new_hash}`,两者都是 64 位小写 hex 且不相同,否则 422。在一个事务里按顺序做:
   1. 删除 `user_chart_sync` 里该用户的 `old_hash` 行。
   2. 删除该用户 `old_hash = new_hash` 的替换记录。这是「改回来」的情况:之前被替换掉的盘重新成为当前盘,不能再当墓碑。
   3. 把该用户 `new_hash = 本次 old_hash` 的记录改指向本次的 `new_hash`,折叠链条:先 W→X、再 X→Y,结果是 W→Y、X→Y。
   4. 写入或覆盖 `old_hash → new_hash`。
   5. 断言该用户没有 `old_hash = new_hash` 的行,有就抛错回滚。
   - 同一请求重放,结果不变。
3. push:该用户已被替换的 `old_hash` 不再写入。响应新增 `skipped_replaced: list[str]`;老客户端会忽略未知字段。
4. pull:响应新增 `replacements: [{old_hash, new_hash, replaced_at}]`,即该用户的全部替换记录。
5. 删号:`account_deletion.py` 在同一个事务里删除该用户的 `user_chart_replacement` 行。docstring 的表清单、删号测试、删号设计文档的数据清单同步补上。
6. 测试:
   - 替换后 pull 不含旧盘,含替换记录。
   - 旧设备再 push 旧盘 → 被跳过,列在 `skipped_replaced` 里。
   - X→Y 再 Y→Z → 记录变为 X→Z、Y→Z。
   - X→Y 再 Y→X → 只剩 Y→X,X 可以再被 push。
   - 重放幂等;未登录 401;删号后表里没有该用户的行。

**验收**:`python3 tools/check.py` 全部 PASS。

---

## 32.6 应用内令牌桶限流(D4)

**现状**:

- 入口 Caddy 不限流。应用的每日额度(`app/api/interpret/quota.py`)只数真正调用 AI 的请求。以下请求都不受限:排盘、合盘、每日端点;命中缓存或被拒(422 / 409)的解读;注定失败的翻译核验。
- `backend/run.sh` 默认 `WEB_CONCURRENCY=2`,即 2 个 worker 进程。
- 可以复用的部件:
  - `quota.py` 的 `_normalize_client_ip`:IPv6 收敛到 /64,并解出 IPv4 映射地址
  - `app/core/ip_digest.py`:HMAC 摘要,服务端不存明文 IP
  - `app/auth/dependencies.py` 的 `get_current_user_id`
- uvicorn 以 `--proxy-headers --forwarded-allow-ips` 启动,`request.client.host` 就是 Caddy 传来的客户端地址。不要自己解析 `X-Forwarded-For`。

**改法**:

1. 新模块 `backend/app/core/rate_limit.py`,只用标准库:
   - 令牌桶 `TokenBucketLimiter(capacity, refill_per_sec, max_keys, clock=time.monotonic)`。
   - 方法 `try_acquire(key, cost=1) -> float | None`:放行返回 `None`,否则返回还要等的秒数。
   - 内部用 `OrderedDict` 按最近使用排序,超过 `max_keys` 就淘汰最久未用的键。被淘汰的键下次按满桶算:宁可放行,也要让内存有上界。
   - 用 `threading.Lock` 保护。
2. 把 `_normalize_client_ip` 移到 `app/core/`(例如 `client_ip.py`),额度和限流共用。`ip_digest.py` 新增 purpose `RATE_LIMIT_IP_PURPOSE = "rate-limit-ip-v1"`。
3. FastAPI 依赖 `require_rate_limit`,放在新文件 `app/api/rate_limit.py`:
   - 登录用户的键是 `user:<user_id>`,走「用户」桶;匿名的键是 `ip:<摘要>`,走「IP」桶。
   - 超限时抛新错误 `RateLimitedError`:429,code `RATE_LIMITED`,带 `Retry-After` 头,值为向上取整的秒数。
   - `BaziError` 增加可选的 `headers` 属性(默认 `None`),`app/main.py` 的 `bazi_error_handler` 把它传给 `JSONResponse`。
4. 挂在这些路由上(`dependencies=[Depends(require_rate_limit)]`):
   - `/api/bazi/calculate`、`/api/bazi/compatibility`、`/api/bazi/daily-fortune`、`/api/bazi/daily-ask`
   - `/api/interpret`、`/api/interpret/translate`
   - `/api/entitlement/rebind`,按项数扣令牌
   - 其余路由本轮不挂:健康检查、登录、同步、兑换、webhook,以及已有 `DAILY_IMAGE_LIMIT` 的图片接口。
5. 配置写在 `app/config.py`,启动时校验必须是正整数,不合法直接抛错:

   | 变量 | 默认 | 含义 |
   |---|---|---|
   | `RATE_LIMIT_USER_BURST` | 30 | 登录用户桶的容量 |
   | `RATE_LIMIT_USER_PER_MIN` | 60 | 登录用户每分钟补充的令牌 |
   | `RATE_LIMIT_IP_BURST` | 60 | 匿名 IP 桶的容量 |
   | `RATE_LIMIT_IP_PER_MIN` | 120 | 匿名 IP 每分钟补充的令牌。国内移动网络多人共用出口 IP,所以比用户桶宽 |
   | `RATE_LIMIT_MAX_KEYS` | 50000 | 每个桶的键数上限 |

   - 每个 worker 各自计数,`WEB_CONCURRENCY=2` 时实际上限翻倍。
   - 默认值的依据:一次完整的深度解析约 10 个请求(排盘 + M0–M7),整条链翻译约 8 个,正常用户远低于上限。
   - 把配置表、依据和「上线后按 `rate_limit.exceeded` 日志调阈值」写进 `docs/后端部署设计决策.md`。
6. 测试环境:`backend/conftest.py` 把四个阈值设得足够大,避免既有测试互相耗尽令牌;限流自己的测试用注入的时钟和小容量。
7. 日志:超限时记 warning `rate_limit.exceeded`,字段 = 桶类型、键的前 12 位、路径;同一个键每分钟最多记一条,避免被刷日志。
8. 测试:
   - 令牌桶的补充和容量上限;淘汰最久未用的键。
   - 429 的 body code 和 `Retry-After` 头。
   - 登录与匿名分开计数;IPv6 同一 /64 共用一个桶。
   - 第 4 条列出的路由超限都返回 429(参数化);没挂的路由不受影响。
   - 改绑请求按项数扣令牌。

**验收**:`python3 tools/check.py` 全部 PASS。

---

## 32.7 iOS:存 / 带偏移,替换本机命盘,同步替换,429 处理(需要 macOS + Xcode)

**现状**:

- DTO `BaziCalculateRequest` / `PersonBInput`(`Networking/DTOs/`)没有偏移字段;`BaziResponse` 不解码偏移。
- `ChartSnapshotStore.rebuiltBirthRequest` 从存档快照重建出生信息请求,解读、翻译、每日、问事都用它。
- 合盘模式 B 的 B 盘以「未关联快照」存档(`CompatibilityOrchestrator.swift` 约 94 行的 `chartStore.upsert`);名单里临时对方的 `RosterEntry.temp` 有 `resolvedContentHash`。
- `AddHourSheet.submit`(约 183 行):补时辰 → 新 hash → `replaceLink`(旧 → 新)→ 名单和 M4/M5 输入 remap;旧快照保留;不通知云端。
- `SyncManager`:pull 只补缺,push 全量上传。
- `APIError.isRetryable503Or429` 只认裸 503 / 429 和 `QUOTA_EXCEEDED`。

**改法**:

1. 偏移(D2):
   - DTO `BaziCalculateRequest` / `PersonBInput` 加 `utcOffsetSeconds: Int?`,编码为 `utc_offset_seconds`,为 nil 时不发送这个键。`BaziResponse` 加 `utcOffsetSeconds: Int`。
   - **偏移只来自服务端响应,永远不来自表单**:
     - 从存档快照重建请求(`rebuiltBirthRequest`)时,带上快照 payload 里的偏移
     - 新录入、修改出生信息、补时辰都不带(首次排盘)
     - 合盘 B 盘:名单条目有 `resolvedContentHash` 时,从这个 hash 的快照里取偏移带上;没有就不带
   - 偏移就存在快照的 payload JSON 里(payload 是排盘响应的原样存档),**不加 SwiftData 字段**。
2. 共用的「替换本机命盘」例程,新类型,例如 `ChartReplacementService`。输入:旧 hash、已存档的新快照。依次:
   1. 当前用户的关联改到新盘(`UserSnapshotLinkStore.replaceLink`)。
   2. 名单与 M4/M5 输入 remap(`CompatibilityRosterPersistence.remapHash`、`DeepUserInputPersistence.remapHash`)。
   3. 删除旧盘的本机解读:章节解读缓存(该 hash 的全部模块)、每日运势缓存、A 盘为旧 hash 的合盘快照(连同其解读)。
   4. 旧快照保留为未关联状态,与现在的补时辰相同。
   5. 登录时:先 push(新盘上云),再调 `/api/sync/replace`(旧 → 新)。失败只记日志,把待上报的替换记进 UserDefaults,下次 pull / push 前先补报。
   - `AddHourSheet.submit` 改用这个例程。补时辰之前的盘是时辰未知盘,买不了付费内容,不涉及改绑。
3. 同步拉取:pull 响应里的 `replacements` 在合并新盘之后处理。
   - 当前用户关联着 `old_hash`,而且新盘快照在本机 → 调用上面的例程,但不再上报 replace。
   - 新盘不在本机 → 跳过,记日志,下次 pull 再处理。
   - push 响应的 `skipped_replaced` 只记日志。
4. 限流(D4):
   - `APIError` 新增 `isRateLimited`(code `RATE_LIMITED`),并纳入 `isRetryable503Or429`。生成类请求走 `GenerationRetryScheduler` 自动重试;调度器支持的话,用 `Retry-After` 作为最短等待。
   - 非生成类请求(排盘、合盘确定性部分、改绑)映射到新的 `UserFacingError.rateLimited`:文案「请求太频繁,请稍后再试」,带重试按钮,`Localizable.xcstrings` 三语补齐。
5. 测试(QiCompassTests),上面每条行为各一条:
   - 重建请求带偏移;新录入、补时辰不带;B 盘有 / 无 `resolvedContentHash` 两种情况。
   - 所有构造 `BaziCalculateRequest` / `PersonBInput` 的地方,时辰已知时秒都是 0(D1 之后后端会 422)。
   - 替换例程:关联、remap、删除旧解读;登录时依次调 push、replace;replace 失败时留下待上报记录。
   - pull 带 `replacements` 时的两种情况。
   - `RATE_LIMITED` 的映射。

**验收**:

- Xcode 全部测试通过;`TranslationFlowTests` 等既有测试全绿。
- `python3 tools/check.py` 全部 PASS,包括 songti、swift-contracts、sku-sync。

---

## 32.8 iOS:「修改出生信息」与改绑确认(需要 macOS + Xcode)

**现状**:

- App 里没有修改自己出生信息的入口,只能「重置全部数据」重来。
- 合盘名单里的临时对方可以修改(`CompatibilityViewModel.updateTempEntry`,约 942 行):输入变了就清空 `resolvedContentHash`,下次重算。
- 本机权益记录 `Entitlement`(`Models/Entitlement.swift`)有 `transactionId`、`contentHash`、`module`、`isActive` 等字段。

**改法**:

1. 入口:「我的」页(`Features/Profile/ProfileView.swift`)加一行「修改出生信息」,只在有当前盘时显示。动 UI 前先读 `DESIGN.md`;新文案三语齐全,跑 songti `--verify`。
2. 表单:以 sheet 打开,复用排盘表单的字段和 `buildRequest()`(`DeepAnalysisViewModel` 的表单状态)。预填当前盘的存档出生信息:钟面时间(`ArchivedWallClock`)、时区、经纬度、地名、性别、是否知道时辰、`late_night`。提交时不带偏移,按首次排盘处理。
3. 提交后的流程:
   1. 调 `/api/bazi/calculate` 排新盘。新 hash 与旧 hash 相同(例如只改了地名)→ 更新存档,结束,不弹确认框。
   2. hash 不同时,收集受影响的购买。登录用户先从服务端刷新权益列表。
      - 深度解析:本机权益里 `module == bazi_deep`、`contentHash == 旧 hash` 且有效的;每个 module 只取最近一笔,与后端 `get_active` 同口径。
      - 合盘:本机合盘快照里 A 盘是旧 hash 的,取其 `compatibilityHash` 上的有效合盘权益。
      - B 盘快照不在本机的合盘项,标为「无法转移(缺少对方出生信息)」,不发给服务端。
   3. 有受影响的购买时,调改绑接口 `dry_run=true` 拿到每项状态,再弹确认框。
      - 逐项写明:可以转到新盘(`movable`);可以改回原来的出生信息(`revertible`);或已经转过、不能再转(`already_rebound`,新盘需要重新购买);或无法转移。
      - 写明「每笔购买只能转移一次;转错了可以改回原来的出生信息一次,改回后不能再转」和「确认后,旧出生信息下已生成的解读会删除」。
      - 没有受影响的购买时,确认框只写后一句。
   4. 用户确认后,对 `movable` 和 `revertible` 项调改绑(`dry_run=false`)。
      - 409 `REBIND_CONFLICT` → 重新 dry_run,刷新确认框。
      - 网络失败 → 提示重试,本机不做任何改动。
   5. 改绑成功,或者没有可转的项:存档新盘,调用 32.7 的替换例程(关联、remap、删旧解读、同步);按响应把本机权益记录的 `contentHash` 改成 `to_hash`;回到新盘。
   6. 用户取消 → 什么都不改,丢弃新排的盘。
   7. 改绑请求发出之后、本机替换完成之前 App 被杀,下次启动时本机权益记录会与服务端不一致。处理办法:
      - 发改绑请求前,把「待完成的修改」(新盘的排盘请求 + 旧 hash)写进 UserDefaults;替换完成后删除。
      - 启动时发现有待完成的修改,就重新排盘,以同一目标重放改绑(服务端对同一目标幂等,返回 `rebound`),然后完成替换。
4. 合盘名单里修改对方(`updateTempEntry`):对方输入变了,而且旧对方的 hash 已知(`resolvedContentHash`)时,收集「A 盘 + 旧 B 盘」在各个语境下的合盘权益。有权益就按顺序:
   1. 为新输入排 B 盘(`/api/bazi/calculate`):结果按未关联快照存档,并回填名单条目的 `resolvedContentHash`。
   2. dry_run → 确认框 → 改绑。items 的 `birth` 是 A 盘的存档请求,`birth_b` 是新 B 盘的请求。
   3. 删除旧对子的合盘快照。
   4. 继续现有的「改了当前对方就强制重算」流程。
   - 没有权益时,行为与现在相同。
5. 测试:单元测试覆盖收集受影响购买的规则、确认框的状态映射、409 后重新 dry_run、取消时不做改动、待完成修改的恢复。真机走查列入用户动作 U3。

**验收**:Xcode 全部测试通过;`python3 tools/check.py` 全部 PASS。

---

## 32.9 偏移改为必填;文档收尾

**改法**:

1. 解读类请求的偏移改为必填,`utc_offset_seconds` 为空 → 422:
   - `InterpretRequest.birth_shape_check`:`birth` 和 `birth_b`,翻译请求继承同一校验
   - `DailyAskRequest`
   - `/api/bazi/calculate` 和合盘的 `person_b` 保持可选,因为首次排盘不带
   - 前提是 32.7 已让 iOS 在这些请求里都带上偏移,否则按 0.4 停下
2. 文档:
   - `MONETIZATION.md`:按拍板重写「修改生辰触发重购」一节(改绑一次、旧盘解读删除、无法转移的几种情形),并修正其中过时的 hash 公式描述;决策汇总表的「Entitlement 模型」一行、风险表的「用户改生辰后失去付费内容不爽」一行、验收清单的「修改生辰」一条同步改。
   - `CLAUDE.md`:「服务端组装 · hash 即绑定守护栏」补上 hash v2 和偏移;「当前阶段」的测试基线改成实测数。如果新增了守护栏规则,同步 `tools/check.py` 的映射表。
   - `bazi-app-design-doc.md` 的 API 契约:`utc_offset_seconds`、改绑接口、`/api/sync/replace`、pull / push 的新字段、429 `RATE_LIMITED`。
   - `docs/服务端上下文与章节链设计决策.md`、`docs/后端部署设计决策.md`(发版自检改用 hash v2 金样本)。
   - `USER_STORIES.md`:有修改出生信息相关的故事或验收标准就同步。
   - 隐私:核对 `tmp/app-store-launch/privacy-policy.md` 和官网隐私页的数据清单是否需要补「改绑记录」。需要改官网内容的,走官网守护栏(`python3 tools/check_site_content.py` + `cd site && npm run build`)。
   - `docs/tasks/README-2026-11-27.md` 里 TASK-32 那一行改状态。
3. 写实施记录和用户动作。

**验收**:`python3 tools/check.py --all` 除 city-db(已拍板 NOT-RUN)外全部 PASS 或 MANUAL;hash 自检退出码 0。

---

## 用户动作

- **U1 清开发数据**(32.3 合入后):
  - 删除后端开发库(`DB_PATH` 指向的 SQLite 文件)并重启,建表是幂等的。
  - 开发机和 TestFlight 上的 App 删除重装:旧快照的 hash 全部对不上,不重装也会走「重新排盘」。
  - 评测机的响应缓存不用清,它按渲染后的 prompt 自动失效。
- **U2 评测机真实评测**(32.1 合入后):
  - 跑 `cd backend && python -m evalkit.runner`(160 次调用)。
  - 人工复核 L2 失败项,与现有 BASELINE(`20261110T103535-4dd69d`)比对,不能有 regression。
  - 有 regression 按 `CLAUDE.md`「Prompt 回归守护栏」处理,禁止直接改 BASELINE 掩盖。
  - 无 regression 时,决定是否把 BASELINE 指向这次 run。
- **U3 iOS 测试与真机走查**(32.7、32.8):
  - 用沙盒账号购买深度解析和一对合盘。
  - 修改出生信息 → 确认框 → 改绑 → 新盘解锁,旧解读消失。
  - 第二台设备登录同一账号 → 只看到新盘。
  - 再改回原来的出生信息 → 确认框提示「可以改回」→ 原盘解锁。
  - 再改一次 → 确认框提示不能再转。
  - 匿名(不登录)购买走一遍同样的流程。
- **U4 限流阈值**:上线后看 `rate_limit.exceeded` 日志,调 32.6 的五个配置。

---

## 验收(整体)

1. `python3 tools/check.py --all`:除 city-db 外全部 PASS 或 MANUAL。
2. hash 自检退出码 0;附录 A 输出 `不同 hash=288 覆盖不止一种四柱的 hash=0`;附录 B 的 14 行全部 `不同的键=[]`。
3. 评测机 dry-run 渲染与 32.1 开工前逐字节相同(附录 C)。
4. iOS QiCompassTests 全绿(macOS)。
5. `grep -rn "birth_2h_bucket\|build_v1_chart_mirror\|ios_context_mirror" backend tools CLAUDE.md` 无结果。
6. 每个 commit 的 body 都有 Why / What / Impact。

## 全局约束(必读)

- **Git commit 三段式**:每个 commit 必须有 Description body,覆盖 Why / What / Impact。
- **错误显式传播**:不静默吞异常,该报错就报错,该向上抛就向上抛。
- **不擅自加依赖**:本任务不引入任何新依赖。
- **八字计算确定性**:同一输入永远同一输出;所有排盘走后端 `lunar_python`,客户端不做历法计算。iOS 只回传服务端给的偏移,不自己算。

---

## 附录:临时校验脚本(不入库)

### 附录 A:一个 content_hash 覆盖几张盘(D1 的证据与 32.3 的验收)

```python
# 附录 A:一个 content_hash 覆盖几张盘(D1 的证据与验收探针)。
# 在 backend/ 下运行:JWT_SECRET_KEY=x .venv/bin/python <本文件>
# 走服务端唯一排盘入口 context_assembler.compute_chart,不直接调 content_hash 模块,
# 所以 D1 / D2 改了 hash 的入参之后脚本不用改(若 BaziCalculateRequest 新增必填字段,只补请求构造)。
import json, logging, os, sys
from collections import defaultdict
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
from datetime import datetime, timedelta
from app.context_assembler import compute_chart
from app.models.bazi import BaziCalculateRequest

STEP_MIN = 5
day = datetime(1990, 3, 15)
by_hash = defaultdict(list)
n = 0
for m in range(0, 24 * 60, STEP_MIN):
    wall = day + timedelta(minutes=m)
    r = compute_chart(BaziCalculateRequest(
        birth_datetime=wall, timezone="Asia/Shanghai", gender="male", longitude=116.4))
    p = r["pillars"]
    four = tuple(p[k]["gan_zhi"] for k in ("year", "month", "day", "hour"))
    by_hash[r["content_hash"]].append((wall.strftime("%H:%M"), four))
    n += 1

multi_pillars = {h: v for h, v in by_hash.items() if len({f for _, f in v}) > 1}
print(f"样本={n}(北京 1990-03-15,每 {STEP_MIN} 分钟一个) 不同 hash={len(by_hash)} "
      f"覆盖不止一种四柱的 hash={len(multi_pillars)}")
for h, v in sorted(multi_pillars.items(), key=lambda kv: kv[1][0][0])[:3]:
    seen = {}
    for t, f in v:
        seen.setdefault(f, t)
    print("  例:", h[:12], " / ".join(f"{t} 起 {' '.join(f)}" for f, t in seen.items()))
```

`e4409656` 上的输出(约 22 秒):

```
样本=288(北京 1990-03-15,每 5 分钟一个) 不同 hash=13 覆盖不止一种四柱的 hash=12
  例: 9661781b45d9 01:00 起 庚午 己卯 己卯 甲子 / 01:25 起 庚午 己卯 己卯 乙丑
  例: 919033caeefb 03:00 起 庚午 己卯 己卯 乙丑 / 03:25 起 庚午 己卯 己卯 丙寅
  例: 06887b92750d 05:00 起 庚午 己卯 己卯 丙寅 / 05:25 起 庚午 己卯 己卯 丁卯
```

- 13 个而不是 12 个:子时规则是 `zi_next_day`,这一天 23 点那一档归到次日的桶里,与当天 0 点那一档分开算。
- 真太阳时比钟表时间慢约 24 分钟,所以每一档从 :25 起换成下一个时辰。
- 32.3 之后应输出 `不同 hash=288 覆盖不止一种四柱的 hash=0`,不再有「例」行。

### 附录 B:用固定 UTC 偏移排盘,结果是否与现行路径一致(D2 的前提与 32.2 的验收)

```python
"""附录 B:用「固定 UTC 偏移」代替 IANA 时区排盘,结果是否与现行路径一致(D2 的前提)。

用例与 TASK-31 附录 A1 的金样本同一批(14 个)。现行路径 = context_assembler.compute_chart;
固定偏移路径 = 同样的入参,只把出生时刻的 tzinfo 换成 timezone(timedelta(seconds=偏移))。
在 backend/ 下运行:JWT_SECRET_KEY=x .venv/bin/python <本文件>
"""
import json, logging, os, sys
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
from datetime import datetime, timedelta, timezone
from app.context_assembler import compute_chart
from app.core.tz_resolution import resolve_wall_time
from app.engine.bazi_engine import BaziEngine, hour_unknown_placeholder
from app.models.bazi import BaziCalculateRequest

CASES = [  # 与 TASK-31 附录 A1 gen_golden.py 相同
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
SKIP = {"calc_rule_snapshot"}  # 诊断字段,两条路径传同一个 birth_timezone,不比


def ser(v):
    # 按序列化结果比:落在夏令时跳变段 / 重复段的带时区时间,跨 tzinfo 用 == 比较恒为 False(PEP 495)
    return json.dumps(v, ensure_ascii=False, sort_keys=True,
                      default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o))


now = datetime.now(timezone.utc)  # 两条路径用同一个「现在」,排除跨秒差异
for name, dt, tz, g, lon, lat, hk, ln in CASES:
    req = BaziCalculateRequest(birth_datetime=datetime.fromisoformat(dt), timezone=tz, gender=g,
                               longitude=lon, latitude=lat, hour_known=hk, late_night=ln)
    wall = req.birth_datetime if hk else hour_unknown_placeholder(req.birth_datetime, ln)
    res = resolve_wall_time(wall, tz)
    off = int(res.aware.utcoffset().total_seconds())
    kw = dict(gender=g, longitude=lon, zi_hour_rule=req.zi_hour_rule, dst_flags=res.dst_flags,
              birth_timezone=tz, hour_known=hk, late_night=ln)
    a = BaziEngine(now=now).calculate(birth=res.aware, **kw)
    b = BaziEngine(now=now).calculate(birth=wall.replace(tzinfo=timezone(timedelta(seconds=off))), **kw)
    assert a["content_hash"] == compute_chart(req)["content_hash"], "现行路径应与 compute_chart 一致"
    diff = sorted(k for k in set(a) | set(b) if k not in SKIP and ser(a.get(k)) != ser(b.get(k)))
    print(f"{name:21s} 偏移={off:+6d}s hash相同={a['content_hash'] == b['content_hash']} "
          f"四柱相同={ser(a['pillars']) == ser(b['pillars'])} 不同的键={diff}")
```

`e4409656` 上的输出(2026-12-09 实测):

```
cn_baseline           偏移=+28800s hash相同=True 四柱相同=True 不同的键=[]
cn_dst_1988           偏移=+32400s hash相同=True 四柱相同=True 不同的键=[]
cn_1940s              偏移=+32400s hash相同=True 四柱相同=True 不同的键=[]
tw_dst_1975           偏移=+32400s hash相同=True 四柱相同=True 不同的键=[]
hk_1970               偏移=+32400s hash相同=True 四柱相同=True 不同的键=[]
in_1945               偏移=+23400s hash相同=True 四柱相同=True 不同的键=['current_hour_pillar']
uk_bst_1968           偏移= +3600s hash相同=True 四柱相同=True 不同的键=[]
us_gap_2021           偏移=-18000s hash相同=True 四柱相同=True 不同的键=[]
us_overlap_2021       偏移=-14400s hash相同=True 四柱相同=True 不同的键=['current_hour_pillar']
br_dst_1995           偏移= -7200s hash相同=True 四柱相同=True 不同的键=['current_hour_pillar']
cn_unknown_hour       偏移=+28800s hash相同=True 四柱相同=True 不同的键=[]
cn_unknown_lichun     偏移=+28800s hash相同=True 四柱相同=True 不同的键=[]
cn_unknown_latenight  偏移=+28800s hash相同=True 四柱相同=True 不同的键=[]
cn_unknown_daytime    偏移=+28800s hash相同=True 四柱相同=True 不同的键=[]
```

- `current_hour_pillar` 不同,是因为引擎按出生时刻的偏移换算「现在」:这 3 个用例出生时的偏移与该时区现在的偏移不同。32.2 改成按出生地的 IANA 时区换算之后,应全部为 `不同的键=[]`。
- 比较必须按序列化结果比。最初直接比 `datetime` 对象时,`us_gap_2021` 的 `true_solar_time` 被误报为不同,但两边打印出的值完全相同:按 PEP 495,落在跳变段的带时区时间跨 tzinfo 比较恒为不等。
- 32.3 之后 hash 值会变,但「hash相同」一列仍应全为 True。

### 附录 C:评测机 dry-run 渲染比对(32.1)

方法与 TASK-31 附录 C 相同,基线取 32.1 开工前的提交:

```bash
mkdir -p /tmp/task32
git worktree add /tmp/task32/base <32.1 开工前的提交>
VENV_PY="$PWD/backend/.venv/bin/python"
(cd /tmp/task32/base/backend && JWT_SECRET_KEY=dry-run-only "$VENV_PY" -m evalkit.runner --dry-run --output-dir /tmp/task32/dry_base)
(cd backend && JWT_SECRET_KEY=dry-run-only "$VENV_PY" -m evalkit.runner --dry-run --output-dir /tmp/task32/dry_after)
diff -r -x meta.json -x results.jsonl /tmp/task32/dry_base /tmp/task32/dry_after && echo IDENTICAL
git worktree remove /tmp/task32/base
```

- 输出目录必须是新目录。
- `meta.json` 和 `results.jsonl` 含时间戳与耗时,要排除;`prompt.txt` 和 `chart.json` 必须完全相同。
- dry-run 不经过链字段写回,所以它只证明命盘 JSON 与渲染没变。链字段的对齐靠 32.1 第 5 条的两条新测试保证。

---

# 实施记录(2026-12-13 ~ 12-14)

分支 `task-32-decision-followups`(基于 `1e34f82`),worktree `.worktrees/renwu`。流程:每个子任务单独 commit,各自 Three Check × code-review-expert 串行循环到收敛;全部做完后整条分支从头再做一轮;最后按验收清单复核。

## 各子任务

| 子任务 | commit | 双 review 轮数 | 备注 |
|---|---|---|---|
| 32.1 章节命盘 JSON 只留一份 | `33cab31` | 5 | 合盘 prompt 含流年同步表、随真实年份变化 → 逐字节锚改用固定 now 的快照 |
| 32.2 请求带 UTC 偏移 | `870d66d` | 2 | — |
| 32.3 hash v2 | `27805a5` | 4 | 金样本重算(生成环境 Python 3.12.1 / tzdata 2026f-rearguard / lunar_python 1.4.8) |
| 32.4 权益改绑接口 | `a7127b8` | 4 | — |
| 32.5 云同步替换记录 | `7227590` | 3 | — |
| 32.6 令牌桶限流 | `20e2958` | 5 | — |
| 32.7 iOS 偏移 / 替换例程 / 429 | `0f69fa9` | 4 | — |
| 32.8 iOS 修改出生信息与改绑 | `b13eeef` | 4 | 另含 review 后主 agent 处置的 3 个判断点 |
| 32.9 偏移必填与文档收尾 | `7166da8` | 3 | — |
| 整体从头 review | `775a0a6` | 2 | 修 10 处接缝问题(见下) |

## 验收结果(2026-12-14 实测)

- 基线变化:backend pytest 1683 → **1875**;iOS QiCompassTests 879 → **990**。
- `python3 tools/check.py --all`:除 `city-db`(NOT-RUN,本机没有 GeoNames 原始 dump)外全部 PASS;MANUAL 三项是 evalkit-real / songti-manual / ios-tests(ios-tests 已用 xcodebuild 实跑,990 条全绿)。
- hash 自检退出码 0(14 个金样本,带偏移 / 不带偏移两条路径)。
- 附录 A:`样本=288(北京 1990-03-15,每 5 分钟一个) 不同 hash=288 覆盖不止一种四柱的 hash=0`。
- 附录 B:14 行全部 `hash相同=True 四柱相同=True 不同的键=[]`。
- 附录 C:评测机 dry-run(160/160)与 32.1 开工前(`1e34f82`)逐字节相同(`diff -r -x meta.json -x results.jsonl` 无输出)。
- `grep -rn "birth_2h_bucket\|build_v1_chart_mirror\|ios_context_mirror" backend tools CLAUDE.md` 无结果。
- 宋体与站点字体:`--verify` PASS(宋体源字体不在本机,未重建;硬性集含 xcstrings 全部语言值,新文案已覆盖)。官网 `cd site && npm run build` 通过。

## 与任务书不一致的地方

**32.1**
- 手写 iOS 镜像删除后,合盘 / 每日 prompt 的逐字节锚改用**固定快照**(`backend/tests/fixtures/prompt_snapshots/`,固定 now = 2026-12-03T12:00Z):合盘 prompt 含流年同步表,随真实年份变化,原先「线上 = 镜像」的写法换成任何两份实现都会在跨年时假红。

**32.2 / 32.3 / 32.9**
- 偏移校验的规则(`utc_offset_seconds` 必填)抽成 `backend/app/core/tz_resolution.py::require_utc_offset`,解读的 `birth` / `birth_b`、问事的 `birth`、改绑的 `birth` / `birth_b` 三处共用;任务书写的是加在 `birth_shape_check` 里,实际是独立的 `birth_requires_utc_offset` 校验器(语义相同)。
- 时辰已知且秒 / 微秒非 0 → 422,覆盖排盘、合盘模式 B、解读、翻译、问事(`hour_known` 缺省 true,漏传又带秒的请求也会 422)。

**32.4**
- 删号时改绑记录并入「含用户输入缓存清理」:记录保留,但 `from_hash` / `to_hash` 换成固定哨兵串(任务书只写了权益行匿名化)。隐私政策据此补了一句。

**32.5**
- push 的墓碑检查与写入在**同一个事务**里(`upsert_unless_replaced`),不是任务书写的「先查后写」。

**32.6**
- **任务书第 4 条原文的 `dependencies=[Depends(require_rate_limit)]` 不能照抄**:FastAPI 会把 `cost` / `current_user_id` 当成 query 参数(`?cost=0` → 500,`?current_user_id=x` → 客户端自己挑桶)。实现用包装依赖(`rate_limit_strict` / `rate_limit_lenient` / `_rebind_rate_limit`),并有遍历全部路由的测试拦截(`test_limiter_is_never_mounted_directly_as_a_dependency`)。任务书原文未改,以本记录为准。
- 新增一条启动约束:两个桶的容量必须 ≥ 10(改绑按项数扣,单请求最多 10 项),否则启动失败;任务书的配置表没写。
- 三条此前不鉴权的路由(排盘 / 合盘 / 每日)用宽松依赖:带过期 / 畸形 token 不新增 401,按匿名 IP 桶计。
- `CLAUDE.md` 新增「应用内限流守护栏」一节(任务书只点名 32.1 / 32.3 / 32.9 可改 `CLAUDE.md`;这是新增机制的说明,不是改写既有规则;不需要可撤)。

**32.7**
- 补时辰改走共用替换例程后,关联 / 名单 / 解读删除任一步的 SwiftData 错误**显式上抛**(此前关联 / 名单失败只记日志)。按「错误显式传播」取舍:盘已落库,再按一次 CTA 重算得同一 hash、例程幂等,自愈。
- 未登录时替换也进待上报队列(登录后第一次 pull 前补报)——任务书没写登录态边界;不这么做的话「登出后补时辰」会让旧盘永远留在云端。
- 云端上报放后台,补时辰不等网络(`SyncManager.reportReplacement`:先 push 新盘,再 `/api/sync/replace`)。

**32.8**(任务书只写了主干,以下分支是实现时按后端契约补的)
- 新盘时辰未知(含日柱歧义):后端不接受它做改绑目标(`RebindItem` 校验 `hour_known`)。不向服务端发任何改绑请求,确认框逐项写「无法转移:新盘时辰未知」,确认后旧解读照样删除、购买留在旧盘。
- 提交只发可提交的项(`movable` / `revertible` / 预检里已是 `rebound` 的);预检里 `already_rebound` / `not_available` / `same_chart` / `target_entitled` 的项不进提交(服务端全有或全无,带着它们发必然 409)。一项都不可提交时不发请求。
- 提交请求网络失败后用户取消:先向服务端预检核实——没有一项是 `rebound`(没写)→ 普通取消;有 `rebound`(上次其实成功了)→ 按成功收尾;核实不了(仍没网)→ 记录标「用户已取消」留给下次启动,那时预检:服务端没写就按取消丢弃(清记录、丢新盘),写了才补完本机。
- 取消 / 409 时丢弃新排的盘:只删**未被引用**的存档(`ChartSnapshotStore.deleteIfUnreferenced`)。
- 修改对方:只改称呼不触发(称呼在条目 id 里但不在输入里);新对方排出来 hash 没变或时辰未知也不弹确认框,走原来的「改了当前对方就强制重算」。确认之前名单保持 `updateTempEntry` 的结果;取消时名单还原、新 B 盘丢弃。
- 重放连续失败 5 次(`BirthEditJournal.maxAttempts`)放弃并清记录;记录损坏也清;重排出的 hash 与记录里的新盘不一致 → 记 error、保留记录。
- 「回到新盘」= 关确认框与 sheet 后切到深度解析;另加 `primaryChartReplaced` 通知让深度 / 今日 / 合盘三页重新解析当前盘。

**32.9**
- `USER_STORIES.md` 没有修改出生信息相关的故事,未改。`MONETIZATION.md` / `bazi-app-design-doc.md` 里原先的 hash 公式描述已改;`tmp/app-store-launch/listing-zh.md` 的一句「同一时辰永远同一张盘」与 `backend/app/engine/true_solar_time.py` 顶部一条已失效的注释**未改**(不在任务书点名范围)。
- 官网隐私页(zh-hant / en)与 App Store 隐私政策各补两句(命盘替换记录随删号清除;购买改绑记录保留但哈希换成固定字符串),走了官网守护栏。

**整体从头 review 修的接缝问题(`775a0a6`)**
- 改回原盘时,新盘在服务端仍是墓碑,首次 push 被 `skipped_replaced` 跳过 → 替换记录上报后补传一次(否则云端短暂两张盘都没有)。
- `flushPending` 并发进入从「跳过」改为等在飞的 drain 跑完;换设备拉到替换记录后发 `primaryChartReplaced`(此前三页不刷新)。
- 权益表因旧 schema 被丢弃重建时一并丢 `entitlement_rebind`。
- 限流:`APIError.rateLimited` 的用户可见文案去掉「(Retry-After Ns)」;问事把限流归到「未达端点」,不置铸造 flag。
- 「重置命盘」现在也清待完成记录与待上报队列。

## 已知边界(未处理,按影响面排序)

1. **hash 不含 IANA 时区名**(32.3,口径内):同墙钟、同偏移、同经度、不同时区名 → 同一个 hash;本命四柱 / 喜忌 / 神煞 / 大运完全一致,但「当前时柱」按出生地时区换算,可能不同(实测甲午 / 乙未)。「一个 hash 只对应一张盘」对本命盘成立,对当前时柱不严格成立。——**已由 TASK-40.1 修掉**(hash v3,2026-12-17:时区名入 hash)。
2. **待上报队列不分账号**(32.7 / 32.8):`sync.pendingChartReplacements` 是设备级的。A 账号入队、B 账号登录后补报,会给 B 写一条替换记录;只有 B 以后推同一 hash 的盘才会被挡。要不要按账号隔离需拍板。
3. **`push()` 先补报后上传**(任务书口径):补报成功而上传失败时,云端短暂两张盘都没有(下次 push 自愈)。改顺序要改任务书口径和一条测试。
4. **乱序重放会丢记录**(32.5,任务书既定行为):X→Y 上报失败后 Y→Z 先到、再补报 X→Y → Y→Z 被折叠掉。iOS 已保证待上报替换先入先出、且在新 replace 之前补报。
5. **`/api/sync/replace` 行数无上界**:登录用户可用随机 `old_hash` 无限写,只影响自己,删号会清(同步路由不挂限流)。
6. **限流不覆盖的请求**:JSON 解析不出的请求与严格路由上验不过的 token(401)不经限流(各不到 1 ms,不排盘);登录接口没有限流。
7. **登录用户改出生信息前的权益刷新**:`synchronizeFromBackend` 失败只记日志、流程照常;购买只在别的设备上时会漏收集(登录时已同步过,概率低)。
8. **修改对方路径不设待完成记录**:服务端提交之后的三步本机写是连续的同步写,被杀的后果是本机权益留在旧对子上(下次登录的权益同步按服务端补回)。
9. **确认框的错误文案**:除限流与 422 之外的错误(含 500)统一说「请检查网络后重试」;同步替换与改绑的存储异常在后端都包成 `INTERPRETATION_CACHE_ERROR`(500),码名与语义不符(iOS 不按码特殊处理)。
10. **pbxproj 里有 23 个既有的 23 位 ID**(main 上就有,各自唯一、能编译),未动。本批两批新文件共 20 个 ID 已重编为规范 24 位;`tools/check.py` 的 pbxproj 项只数登记处数,不校验位数与唯一性。
11. **补时辰从「我的」页换盘后,深度 / 今日 / 合盘三页要重启 App 才刷新**:既有缺口;新流程(修改出生信息 / 换设备应用替换)已用 `primaryChartReplaced` 补上,补时辰没动。
12. **`EditBirthSheet` 的版式**(去掉外层 ScrollView,对齐 onboarding 表单页)没有做真机 / 模拟器目验。

## 需要用户亲自做的事

- **U1 清开发数据**(32.3 后所有 hash 都变了,上线前必须做一次):删除后端开发库(`DB_PATH` 指向的 SQLite 文件)并重启,建表幂等;开发机与 TestFlight 上的 App 删除重装(旧快照的 hash 全部对不上,不重装也会走「重新排盘」);评测机的响应缓存不用清。
- **U2 评测机真实评测**:`cd backend && python -m evalkit.runner`(160 次调用),人工复核 L2 失败项,与 BASELINE(`20261110T103535-4dd69d`)比对,不能有 regression;有 regression 按「Prompt 回归守护栏」处理,禁止直接改 BASELINE。dry-run 已确认与开工前逐字节相同(附录 C),但 dry-run 不经过链字段写回。
- **U3 iOS 沙盒走查**(需真机 / 沙盒账号;代码只过了单元测试):沙盒购买深度解析和一对合盘 → 修改出生信息 → 确认框 → 改绑 → 新盘解锁、旧解读消失 → 第二台设备登录同一账号只看到新盘 → 再改回原来的出生信息,确认框提示「可以改回」,原盘解锁 → 再改一次,确认框提示不能再转 → 匿名(不登录)购买走一遍同样的流程。顺带目验:「修改出生信息」sheet 的版式、确认框在中英繁三语下的折行、修改合盘对方后的确认框、限流文案。
- **U4 限流阈值**:上线后看 `rate_limit.exceeded` 日志,调 32.6 的五个配置(部署在 `docs/后端部署设计决策.md` §3.1)。
- **部署顺序**:后端必须与 32.7 之后的 iOS 同批上线——后端要求解读 / 翻译 / 问事带 `utc_offset_seconds`(缺 → 422),新 iOS 打旧后端也会 422(`extra=forbid`)。
- **取舍拍板(2026-12-17,逐题问用户)**:
  - 「已知边界」第 1 条(hash 不含时区名):**不接受,hash 加入 IANA 时区名**。一个 hash 对应一张完整的盘(含当前时柱)。代价:再改一次 hash 公式、金样本重算、开发数据再清一次;只改时区名(偏移不变)也会变成新盘、走改绑。**待实施**,见 `TASK-40-hash-tz-and-sync-outbox.md` 40.1。
  - 第 2 条(待上报队列不分账号):**按账号隔离**。入队时记下当时的账号,只报给同一账号;未登录时入队的,报给下一个登录的账号。**待实施**,见 TASK-40 40.2(iOS,需 macOS)。
  - 第 3 条(`push()` 顺序):**改成先上传、后补报**,上传失败就不补报,云端至少保有一张盘。**待实施**,见 TASK-40 40.3(iOS,需 macOS;改一条测试)。
  - 删号时「多清一步」的两处:**都接受**,不改代码。
  - `CLAUDE.md`「应用内限流守护栏」一节:**保留**。

> **2026-12-14 补充(TASK-33 修订了两条口径)**:上面 32.7 / 32.8 的两处做法已被 `TASK-33-birth-edit-guards.done.md` 改掉——① 修改出生信息不再一律不带偏移:日期、时间、时区都没改(且都时辰已知)时沿用存档里的偏移,免得服务端 tzdata 更新后「没改时间也换 hash」用掉唯一一次改绑;② 有购买时不允许改成「不知道出生时间」(排新盘之前就拦下),不再走「无法转移:新盘时辰未知」那条分支——那会让购买留在没有入口的旧盘上。
