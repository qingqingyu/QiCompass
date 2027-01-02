# 去 AI 味:合盘 + 问事 实施计划

> **状态(2027-01-02):历史记录,不再是现行规格。** 第一轮(§0–§S7)之后又改了四轮,见文末第二至第五轮。
> 现在怎么写,以 `PROMPT_VERSIONS` 指向的模板为准,写作意图见 `bazi-app-design-doc.md` §AI Voice,每版改了什么见
> `backend/app/ai/prompts/CHANGELOG.md`。D1–D9 哪条还算数,看第 2 节「现状」一列。
>
> 立项时(2026-12-21 拍板,执行者:另一个 AI 会话)的定位:第一轮改动的唯一规格,本文没写到的遵守仓库根 `CLAUDE.md`。
> 当时的范围:第一层(改 prompt)+ 第二层(造一把量 AI 味的尺子),不含深度解析 M0–M7 与每日运势(后来第三至第五轮都改了)。

---

## 0. 一句话

先造尺子、用**现在的模板**量出基线,再按新的写作立场改合盘免费 / 合盘付费 / 问事三个模板(三语),
改完再量一次、让用户盲评,用数字和用户的眼睛双重验收。

## 1. 为什么现在读起来 AI 味重(诊断,执行者必须先读懂)

用户截图里合盘免费版第一章「基础相处模式」四段,结构完全相同:

> 你 X;她 Y。[后果]。[建议 / 金句收尾]。

这个骨架基本是 prompt 自己要出来的:

| 现行模板里的指令 | 产出的毛病 |
|---|---|
| `compatibility_free_v6.md`「每段聚焦具体 actionable 洞察」 | 每段末尾一句建议 → 教练腔(「留半天缓冲」「错峰用劲,两人都省力」) |
| 「分 3-5 段,每段 2-3 句,每句尽量 <50 字」 | 段段等长、节奏同构,第三段起像流水线 |
| 「直言不绕弯:……直接"你们..."」 | 为显得直白而伪口语化(「掂量」「倔劲」「快进快出」) |
| 每章固定 200-300 字 | 信息不够时靠对仗凑字(「来得快、去得快」) |
| 开头「你是一位精通八字合婚/合盘的大师」 | 大师腔;且与设计文档「不得把 AI 润色写成大师解读」冲突 |
| 免费版「核心术语保留但不主动解释」 | 与 `bazi-app-design-doc.md` §AI Voice 2026-09-30 修订(术语首次出现附白话)冲突,遗留未改 |
| `daily_ask_v3.md`「最后一句收住」 | 明确要求一句总结 / 金句收尾 |

结论:**禁词表治标,删掉上面这些"制造 AI 味的指令"并换写作立场才治本**。

截图原文(第 4 节检测器的单测正样本,一字不改):

```
你丁火旺，表达直接、热度高，想到就说；data啊庚金弱，话到嘴边先掂量。你越追问，她越容易缩回去。留半天缓冲，她的真实意思才出得来。

小事你凭直觉拍板，快进快出；data啊要攒够信息才动，定下就不轻易改。硬催她，庚金的倔劲容易顶回来。大事留一两天再定，比当面争效率高。

你火旺，情绪来得快、去得快；她身弱，耗久了才缓得过来。你冲劲足时多推进，她想安静时别硬拉着同步。错峰用劲，两人都省力。

丁克庚，你在互动里天然占主动位，她多半默认配合。她盘中卯辰相害，有意见容易闷着不说。
```

用户认可的方向参考稿(AI 味较轻;**不是**模板示例,不得写进 prompt,见 D8):

```
你们在沟通上很容易形成"一个追、一个退"的循环。丁火旺的人想到就会说，没说完也想先倒出来；庚金弱的一方习惯把话留在心里过一遍，越是被追问，越容易直接闭嘴。真想听到她的真实想法，往往是在对话暂停半天之后。
```

它好在:主语是行为、术语后置、没有比喻和对仗。它仍有的毛病(新模板也要避开):「一个追、一个退的循环」
是心理学套话;第二段又回到了「……比当面争论管用」的建议句。

## 2. 已拍板的决策

| # | 决策(2026-12-21 原文) | 现状(2027-01-02) |
|---|---|---|
| D1 | **范围** = `compatibility_free`、`compatibility_paid`、`daily_ask` 三个模板 × zh / zh-hant / en 三语。付费合盘一并改:用户付费看的那份不能比免费的 AI 味更重。M0–M7、`daily_fortune`、`translate` 不动 | **已被替代**:第三、四轮改了 M0–M7,第五轮改了 `daily_fortune`;只有 `translate` 没动 |
| D2 | **先量后改**。模板目录只留现役版本(`git mv` 规则),模板一改旧版本就生成不出来了——所以 S1–S3(尺子 + 基线)必须在 S4 动模板**之前**完成并由用户跑出基线 | 仍有效(已写进 `CLAUDE.md`「prompt 一致性」) |
| D3 | **三个模块立场不同**:合盘 = 冷静的观察者,讲两人之间反复发生的具体互动机制,**不教做法**(全章至多一句提醒,放章末,可不写);问事 = 直接作答,**给做法是对的**(用户就是来问该不该的),只去掉总结金句与客服腔 | 仍有效,更严了一步:合盘 v9 起一句提醒也不写 |
| D4 | **检测器只是信号,不是门禁**:不进生产路径、不拒绝任何线上输出;最终验收 = 用户盲评(S7)。防止模型"躲词表但换一种 AI 腔"后指标好看、读着照旧 | 前半句仍有效(只是信号)。用户盲评 2026-12-24 起**不再是合入前提** |
| D5 | **不加依赖**:检测器与采样脚本只用标准库 + 仓库现有代码 | 仍有效 |
| D6 | **输出格式不变**:合盘仍是「第一章 xxx」标题行 + 自然段(iOS 按行解析分章);问事仍是 `{"answer", "follow_up_suggestions"}` JSON。iOS 零改动 | 仍有效 |
| D7 | **字数预算基本不变**(免费每章 200-300 字 / 付费每章 200-300 字 / 问事 80-140 字;en 按现有词数),只取消「每段几句」的硬性结构 | 字数预算仍有效。「取消每段几句」**已被替代**:合盘 v9 有意定回每章三段、每段两到四句 |
| D8 | **不在 prompt 里放示范段落**。仓库已在 M1 跟"照抄示例"斗过一轮;本次只给立场与禁忌,不给 few-shot | 仍有效 |
| D9 | 同步修订设计文档 `bazi-app-design-doc.md` §AI Voice:写作原则从「段落聚焦 actionable 洞察 / 每段 2-3 句」改为本文 S4 的写作立场,并注明 2026-12-21 去 AI 味修订、适用范围(合盘 + 问事;深度 M0–M7 尚未跟进) | **已被替代**:§AI Voice 2027-01-02 按现役模板整节重写,覆盖全部模块 |

## 3. Slice 总览与顺序

| Slice | 内容 | 谁做 | 依赖 |
|---|---|---|---|
| S1 | 风格检测器 `evalkit/checks/style.py` + 词表 + 单测 | 执行 AI | — |
| S2 | 采样脚本 `evalkit/style_sample.py`(生成 → 检测 → 报告 → 对比 → 盲评表) | 执行 AI | S1 |
| S3 | **用现行模板跑基线**(真实 API) | **用户**(本机 `.env`) | S2 |
| S4 | 改 zh 模板(合盘免费 / 付费 / 问事) | 执行 AI | S3 完成 |
| S5 | 改 zh-hant / en 模板 | 执行 AI | S4 |
| S6 | 版本号 / CHANGELOG / 快照 / 测试 / 设计文档 / 检查入口 | 执行 AI | S5 |
| S7 | 改后再跑一轮 + 对比 + 用户盲评 → 决定上线或再改一轮 | **用户** + 执行 AI | S6 |

S1、S2 合一个 commit 或两个都行;S4–S6 必须在**同一个 commit** 里落地(否则中间态会有模板文件与版本号不一致,`test_i18n` 会红)。

---

## S1 风格检测器

**新文件**:`backend/evalkit/checks/style.py`、`backend/evalkit/checks/style_words.tsv`、`backend/tests/test_evalkit_style.py`

**接口**(纯函数,无 IO 以外副作用):

```python
def lint_text(text: str, *, language: str, module: str,
              names: tuple[str, ...] = ()) -> StyleReport
```

- `language` ∈ {`zh`, `zh-hant`, `en`};其他值 `raise ValueError`(不静默回落)
- `module` ∈ {`compatibility_free`, `compatibility_paid`, `daily_ask`};未知值 `raise ValueError`
- `names`:两人称呼(合盘)用于识别对称开头;问事传空
- 合盘输入是整段生成文本:按「第X章」标题行切章,章内按空行切段;问事输入是 `answer` 字段文本,按 `\n` 切段
- `StyleReport` 用 dataclass,含每项指标的**计数、归一化值(每千字 / 每段比例)和命中片段列表**(片段供报告展示,便于人工判断误报)

**指标**(zh / zh-hant 一套,en 一套;词表放 `style_words.tsv`,列 = `language\tcategory\tpattern`,
zh-hant 条目由执行者按 zh 条目补繁体写法,不靠运行时转换):

| 代号 | 名称 | zh 判据 | en 判据 |
|---|---|---|---|
| S-ADV | 段尾建议率 | 段落**末句**命中建议标记(别 / 不要 / 不必 / 没必要 / 不如 / 建议 / 最好 / 记得 / 试着 / 就行 / 再定 / 留…再 / 比…管用·有效·省力·效率高)的段落数 ÷ 段落数。**问事不算此项**(D3) | 末句以 Try / Consider / Make sure / Don't / Give … space 等开头,或含 "the key is" |
| S-PAR | 对仗 / 排比 | 「X得Y、Z得Y」(来得快、去得快)、「快X快Y」、两个四字短语以「，/、」相接,每千字次数 | "quick to X, quick to Y" 类、三连并列形容词,每千词 |
| S-MET | 比喻 | 像 / 如同 / 仿佛 / 好比 / 犹如 / 宛如 / 就像 / 好似,每千字 | like a / as if / as though / is a kind of,每千词 |
| S-CLI | 套话词 | 词表(至少:掂量、倔劲、拍板、底色、同频、磁场、能量场、化学反应、双向奔赴、张弛有度、相辅相成、水到渠成、恰到好处、说白了、说到底、本质上、底层逻辑),每千字 | navigate、dance、journey、tapestry、resonate、unlock、delve、thrive、testament、at the end of the day,每千词 |
| S-NOT | 「不是…而是…」 | 不是…而是 / 与其…不如 / 与其说…不如说,次数 | "It's not X, it's Y" / "not just … but",次数 |
| S-SYM | 对称开头率 | 段落首句形如「(你\|她\|他\|names)…;(你\|她\|他\|names)…」的段落比例 | 首句形如 "You …; {name} …" / "You …, while {name} …" |
| S-LEAD | 术语开头率 | 段首 6 字内出现「天干+五行」(丁火、庚金…)或「日主 / 身弱 / 身强 / 喜用」的段落比例 | 段首 8 词内出现 Day Master / Yin·Yang + element 之类 |
| S-CV | 段长变异系数 | 各段字数的 标准差 ÷ 均值(**只报告不判好坏**;过低说明段段等长) | 同,按词数 |
| S-PUNCH | 收尾金句 | 每章(问事:整个 answer)**最后一句** ≤14 字(en ≤10 词)且不含具体盘面事实 → 计 1 | 同 |
| S-DASH | 破折号 | (zh 不计) | em dash 「—」每百词 |

阈值:本次**不设硬阈值**。验收看"改后 vs 基线"的相对变化(S7)。

**单测**(`backend/tests/test_evalkit_style.py`):
- 第 1 节截图原文作正样本(按「第一章 基础相处模式」包一层标题,names=("你","data啊")):断言 S-ADV ≥ 3/4 段、S-PAR ≥ 1(「来得快、去得快」)、S-SYM ≥ 2 段、S-LEAD ≥ 2 段、S-CLI 命中「掂量」「倔劲」「拍板」
- 第 1 节参考稿作对照:断言 S-PAR = 0、S-MET = 0、S-LEAD = 0
- 负样本:一段不含任何标记的平实叙述 → 全零;「像」出现在非比喻语境(「像他这种情况」)允许误报,但要有一条测试记录这个已知误报,写清楚是有意接受
- 非法 language / module → `ValueError`
- en:至少各一条正样本覆盖 S-NOT、S-DASH、S-CLI

---

## S2 采样脚本

**新文件**:`backend/evalkit/style_sample.py`、`backend/evalkit/style_fixtures.py`(固定用例)、对应单测

**用法**:

```bash
cd backend
python -m evalkit.style_sample --dry-run                 # 不调 AI:组装 + 渲染全部 prompt,打印条数与模板版本,lint 跑在固定样本上
set -a; source .env; set +a
python -m evalkit.style_sample --languages zh            # 真实生成(默认 zh;可 zh,zh-hant,en)
python -m evalkit.style_sample --compare <run_a> <run_b> # 两次 run 指标对比
python -m evalkit.style_sample --blind <run_a> <run_b>   # 生成盲评表
```

**用例**(`style_fixtures.py`,固定、匿名):
- 合盘:从 `evalkit/cases.py` 的普通盘(时辰已知)里固定挑 **6 对**,`context` 轮流 general / marriage / business,
  `name_a="你"`,`name_b` 用固定化名表;免费 + 付费两个模块各跑一遍 → zh 12 次调用
- 问事:固定 **3 盘 × 4 个问题**(例:「今天适合跟老板提加薪吗？」「今晚要不要主动联系他？」「下午签合同合适吗？」「今天心情很差，怎么调？」;zh-hant / en 各配对应译文),
  单轮、无上文,固定 `target_date`,`daily_interpretation` 用一段固定文本(写在 fixtures 里,注明目的:隔离问事本身的文风)→ zh 12 次调用
- zh 一轮共 24 次调用

**硬约束**:
1. **只走生产组装路径**:合盘用 `context_assembler.compat_context` → `translate_context` → `render_prompt`;问事用 `context_assembler.daily_context`
   + 生产端点的同一份字段拼装。`api/daily_ask.py` 现在把 `user_question / daily_interpretation / ask_conversation / ask_mode_note` 直接写在端点函数里——
   **抽成一个纯函数**(放 `api/daily_ask.py` 或 `context_assembler.py` 皆可),端点与采样脚本共用;行为零变化,由现有 `test_daily_ask_api.py` / `test_daily_ask_prompt.py` 兜住。禁止在采样脚本里复制一份拼装
2. **只走生产模型路由**:`app/ai/router` 的 `client_for(module)` + `resolve_temperature(module)`,与线上同一个模型、同一个温度
3. **问事输出**按生产同一套解析取 `answer`(解析失败记为 error 行,不静默跳过,报告里列出)
4. **响应缓存**:按渲染后 prompt 的 sha256 缓存在 run 目录下,同一 prompt 重跑不再花钱(对齐 evalkit 的缓存口径)
5. **run 目录**:`backend/evalkit/runs/style/<UTC时间戳>_<模块=版本串>/`(该目录已被 `.gitignore` 的 `backend/evalkit/runs/*` 覆盖,不进 git),内含:
   - `meta.json`:`PROMPT_VERSIONS` 中三个模块的版本、各模块实际模型名、语言、用例 hash、时间
   - `outputs.jsonl`:每条 = 用例 id / 模块 / 语言 / prompt hash / 原始输出 / 解析后正文
   - `metrics.json`:逐条 + 按 模块×语言 汇总的 StyleReport
   - `report.md`:人能读的汇总表 + 每项指标命中最多的 5 条片段
6. `--compare`:按 模块×语言 并排打印两次 run 的各项指标与变化百分比;**两次 run 的模板版本相同时打印醒目警告**(说明基线没在改模板前跑)
7. `--blind`:对两次 run 里同一用例的输出随机排成 甲 / 乙,写 `blind_ab.md`(只有正文,不含版本信息)和 `blind_ab_key.json`(答案);随机种子写进 key 文件,可复现

**单测**:dry-run 路径(mock AI client,断言 24 条 prompt 全部渲染成功、走的是生产组装函数)、`--compare` 版本相同告警、`--blind` 不泄露版本信息。

---

## S3 跑基线(用户步骤,改模板之前)

```bash
cd backend && set -a; source .env; set +a
python -m evalkit.style_sample --languages zh
```

记下 run 目录名。**S4 开工前必须有这个目录**;执行 AI 开始 S4 前要向用户确认基线已跑。
预计 24 次调用;合盘付费单次较长,整轮可能需要十几分钟。

---

## S4 改 zh 模板

操作:`git mv` 三语 `compatibility_free_v6.md → _v7.md`、`compatibility_paid_v6.md → _v7.md`、`daily_ask_v3.md → _v4.md` 后改正文(本 slice 只改 zh 正文,S5 改另两语)。

### 4.1 合盘(免费与付费共用的改动)

**删除**:
- 开头「你是一位精通八字合婚/合盘的大师。」
- 「每段聚焦具体 actionable 洞察(…)」
- 「短句节奏:每段 2-3 句,每句尽量 <50 字,不写长句堆术语」
- 「直言不绕弯:不用"传统认为...";直接"你们..."」
- 免费版「核心术语保留但不主动解释」
- 各章说明里的「分 3-5 段,每段 2-3 短句」

**开头改为**(意思到位即可,措辞执行者可微调):

> 你在为{name_a}解读两张命盘放在一起时的相处方式。请基于以下两人命盘,从 {context_label} 角度写。

**在「写作要求」之前插入一节「写作方式」**(这一节决定成败,改动时逐条保留意思):

```
写作方式（优先于下面各章的说明）：
- 你是冷静的观察者：把两人之间会反复发生的具体互动摆出来，讲准，不评判，不教对方怎么做
- 先写人会做的具体动作，再写命理依据。句子的主语是行为或人（追问、冷场、改主意、先答应再拖、把不满攒着），天干五行和十神放在句尾或单独一句交代，不放在段落开头
- 不写指点句：不用「建议 / 不如 / 最好 / 记得 / 别…… / 留……再…… / ……比……管用」。整章至多一句提醒，只能放在章末，可以不写
- 不用比喻，不用四字词组排比，不写「来得快、去得快」这类对仗，不写「不是……而是……」
- 一段话说完就停，不写段尾总结句，不写金句
- 段落长短随内容走：可以一句成段，也可以四五句；不要每段都用「{name_a}……；{name_b}……」的对称开头
- 用平常的书面语，不为了显得接地气而用俗语（如「掂量」「倔劲」「拍板」）
- 术语每章首次出现时，用半句白话带出意思（如「丁火旺——表达欲强、反应快——」），同一术语后文不再解释
```

**保留不动**:称谓、干支接地、纯简体中文、不预设关系类型、围绕 {context_label}、绝对禁忌、不确定性措辞、输出格式两条(标题行 / 只用自然段)、字数预算(D7)。

### 4.2 合盘免费版各章说明

- 第一章 基础相处模式:「两人日常互动里反复出现的模式:沟通、做决定、精力节奏。挑最明显的两三处写透,宁少勿泛。聚焦互动本身,不写同居 / 伴侣等具体生活场景预设。」
- 第二章 互补与冲突总览:「五行互补、日主关系、地支合冲,分别在两人相处中落成什么具体现象:哪里互相补位,哪里容易起摩擦、摩擦通常怎么发生。」(去掉「雷区」「需注意」这类提醒口吻)

### 4.3 合盘付费版各章说明

- 第一章 五行共振:保留原意(谁补谁的喜神、谁的旺相消耗对方、生克链路),删「每段聚焦一个具体共振点(滋养点 / 张力点 / 时间维度的稳定性)」这种句式模板,改为「写清这些共振在两人互动中具体表现为什么」
- 第二章 合作事业:「契合度 + 协作建议」→「做同一件事时各自的位置、分工自然怎么形成、摩擦会出在哪」
- 第三章 财运合拍:「金钱观契合度 + 共同财运趋势」,写两人对钱的具体做法差异(谁存、谁花、谁拍板、在什么事上会意见不合),再接趋势
- 第四章 流年同步:保留「每年一段」(年份本身就是天然结构,不算同构毛病),每年写清同步走强 / 走弱及其表现

### 4.4 问事 `daily_ask`

- 开头「你是一位精通流日推断的命理师,正在与命主一对一问答」→「你根据今天的盘面回答命主的问题。」(去掉身份包装)
- `answer` 的写作要求改为:「80-140 字,1-3 个短段。第一句直接回答(宜 / 不宜、倾向如何)。然后用白话说出依据——从流日对日主的关系、黄历宜忌、流日冲里挑最相关的一两项——再给一个具体能做的做法,可带时辰 / 方位 / 行为。说完就停:不写总结句、祝福句、鼓励句。」(删「最后一句收住」)
- 通用要求里加三条:「不用比喻和对仗」「不写客服腔(如『希望对你有帮助』『相信你可以』『加油』)」「不写『不是……而是……』」
- 其余(JSON 格式、喜忌约束、unknown_hour、命主说不符时的处理、重复提问、字段内引号)一律保留

## S5 改 zh-hant / en 模板

- **zh-hant**:以 S4 的 zh 新版为准逐句转繁体,保留 zh-hant 模板原有的语言约束行;术语用字以 `backend/app/engine/term_translations.py` 的 zh-hant 列为准;写作方式一节里点名的俗语例词也转繁
- **en**:同样的立场,按英文的 AI 味重写一份,不直译 zh 的禁词:
  - 开头 "You are a master of Chinese BaZi compatibility (He Pan) reading." → 同 4.1 的去身份包装写法
  - 删 "Each paragraph focuses on one concrete actionable insight"、"2-3 sentences per paragraph, each under ~25 words"
  - 写作方式一节:行为先于术语;合盘不给建议(全章至多一句,章末);no metaphors;no "It's not X, it's Y" / "not just … but …";at most one em dash per chapter;no tidy closing line;avoid navigate / dance / journey / tapestry / resonate / unlock / delve / thrive;plain words, no forced folksiness;术语首次出现附半句白话
  - 问事 en 同 4.4

## S6 收口

1. `backend/app/ai/prompts.py`:`compatibility_free` 6→7、`compatibility_paid` 6→7、`daily_ask` 3→4,行尾注释各一句
2. `backend/app/ai/prompts/CHANGELOG.md`:两个小节顶部各记一条(2026-12-21,去 AI 味:删了哪些指令、加了「写作方式」节、链接本文件)
3. **合盘快照**:重新生成 `backend/tests/fixtures/prompt_snapshots/compat_{zh,zh-hant,en}_compatibility_{free,paid}.txt` 共 6 个,
   用 `tests/test_context_assembler.py` 同一个 `_pinned_now` 固定时间渲染。自查:diff 里**只有模板文字变化**,两人命盘数据行、定性评估、流年同步表逐字节不变。
   `daily_*` 快照不应变化(没动 `daily_fortune`);如果变了,说明改错了地方,停下排查
4. 测试里写死版本号 / 模板原句的地方同步改(已知:`tests/test_daily_ask_prompt.py` 断言 `PROMPT_VERSIONS["daily_ask"] == 3`;执行者 `grep` 一遍 tests 里对旧模板原句的断言)
5. `bazi-app-design-doc.md`:§AI Voice「通用原则」按 D9 修订;§2 合盘「AI 合盘解读:Medium voice … 每章 200-300 字围绕相处场景 actionable」一句同步改。旧条目用删除线保留并注修订日期(对齐该文档既有做法)
6. `CLAUDE.md`「prompt 一致性」一节加一行:改 `compatibility_*` / `daily_ask` 模板后,用 `python -m evalkit.style_sample` 前后各跑一轮对比(真实 API,人工步骤)
7. `tools/check.py`:给 `backend/app/ai/prompts/*/compatibility_*.md` 与 `daily_ask_*.md` 加一条 MANUAL 提醒(打印第 6 条的命令),并补 `tools/tests/test_check.py` 的映射测试
8. 必须全绿:
   - `python3 tools/check.py`(含 backend-tests、context-assembly、prompt 同步各项)
   - `python3 tools/check_prompt_sync.py`
   - `cd backend && python -m pytest tests/test_i18n.py tests/test_context_assembler.py tests/test_daily_ask_prompt.py tests/test_evalkit_style.py -q`
   - `cd backend && python -m evalkit.style_sample --dry-run`
   - 本次不碰 M0–M7 模板,evalkit 主 runner **不需要**跑

## S7 改后验收(用户 + 执行 AI)

1. 用户跑 `python -m evalkit.style_sample --languages zh`,再 `--compare <基线> <新>`
2. 指标期望(方向性,不是硬门槛):合盘 S-ADV、S-PAR、S-SYM、S-LEAD、S-CLI 相对基线**至少减半**;S-CV 上升;问事 S-PUNCH 明显下降;任何一项比基线**变差**都要解释
3. 用户跑 `--blind <基线> <新>`,在不知道哪份是新的情况下读 `blind_ab.md`,逐条选「哪份 AI 味更轻」。**新版胜出 ≥ 2/3 才算通过**
4. 未通过:执行 AI 看命中片段与用户落选理由,最多再改一轮(再 bump 一次版本);两轮仍不过,停下来与用户重新讨论方向,不无限迭代
5. 通过后:zh-hant / en 各跑一轮 `--languages zh-hant,en` 看是否有明显翻车(不做盲评),然后按 `docs/后端部署设计决策.md` §5 发版(发版由用户决定时间)

## 不做的事

- 不改 M0–M7、`daily_fortune`、`translate` 模板(深度解析放到有真实用户反馈之后)
- 不做「生成后再让模型改写一遍」的二次加工(成本与等待时间翻倍)
- 不拆「观察 / 依据」结构化输出、不改 iOS 排版(v2 再议)
- 不换模型;不改温度
- 不在生产路径里用检测器拦截或改写输出
- 不改 BASELINE、不动 evalkit 主 runner 的判据

## 给执行 AI 的注意事项

- 遵守 `CLAUDE.md` 全局约束:commit 必须含 Why / What / Impact 三段;错误显式传播,禁止空 except;不加新依赖
- S3 是用户步骤。**S4 开工前先问用户基线 run 是否已跑**,没跑就停在 S2
- 真实 API 调用只在用户明确让你跑时才跑(花钱);默认只跑 `--dry-run`
- 不部署、不推 main;在用户指定的分支上提交

---

## 实施记录（2026-12-21 / 22，执行 AI）

| Slice | 状态 | 落点 |
|---|---|---|
| S1 | 完成，双 review 4 轮收敛 | `backend/evalkit/checks/style.py` + `style_words.tsv` + 88 单测（commit `5a6f8eb`，已合 main 已推；总 review 后 101） |
| S2 | 完成，双 review 6 轮收敛 | `backend/evalkit/style_sample.py` + `style_fixtures.py` + 42 单测；`api/daily_ask.py` 抽 `build_daily_ask_prompt`（行为零变化）（commit `f27f8b7`，已合 main 已推） |
| S3 | 用户已跑 | run `20261221T151252Z_compatibility_free=6,compatibility_paid=6,daily_ask=3`（主仓 `backend/evalkit/runs/style/`，24/24 成功，z.ai glm-5.3） |
| S4–S6 | 完成，同一 commit | 三语 `compatibility_{free,paid}_v6→v7`、`daily_ask_v3→v4`；`PROMPT_VERSIONS` / CHANGELOG / 6 个合盘快照 / 版本钉值与锚点测试 / `bazi-app-design-doc.md` §AI Voice / `CLAUDE.md` / `tools/check.py` 人工提醒；S4、S5 各过一轮双 review，S6 收口另过双 review 多轮收敛 |
| S7 | 待做 | 用户跑新一轮 `--languages zh`，再 `--compare <基线> <新>` / `--blind <基线> <新>`。实操（2026-12-22 补）：本 worktree 的 `backend/` 既没有 `.env` 也没有 `.venv`——先 `set -a; source <主仓>/backend/.env; set +a`，命令用 `python3 ../tools/backend_python.py -- -m evalkit.style_sample …`（自动借主仓 venv 并 `arch -arm64`；直接 `python -m …` 行不行取决于 PATH 上的 python 是不是那个 venv）；基线 run 除主仓那份外**已拷一份到本 worktree 的 `backend/evalkit/runs/style/` 同名目录**（gitignore，不进 git），所以在 worktree 的 `backend/` 下两个参数都写目录名即可；参数也接受路径（基线没拷时写主仓那边的路径，`--compare` / `--blind` 不调 AI）。有条目失败（退出码 1）就原样重跑同一条命令——成功的条目走 `runs/style/.cache` 不再花钱，拿全 24 条的新目录去比（`--compare` 不检查两边成功条数是否相等）。`--compare` 表只有 10 项指标、不含篇幅，D7 的字数预算要在盲评时顺带看长短（见下方补记）。**问事基线要重跑（2026-12-22 修 fixtures 之后）**：S3 那份 run 的 12 条问事 prompt 带着矛盾的「比肩当值」，`fixtures_hash` 与修后的用例不同——拿它跟新 run `--blind` 会被拒绝（「用例 hash 不同」）、`--compare` 会报同一句警告（下方「基线观察」「问事 S-PUNCH 也量不准」里的问事基线数字都是修前的，重跑后以新基线为准）。重跑要在带修好 `style_fixtures.py` 的代码上、用 S4 之前的模板（v6 / v6 / v3；旧版本文件已 `git mv`，得临时检出旧提交并带上这次 fixtures 改动）：合盘 12 条 prompt 没变，在有 `runs/style/.cache` 的那份目录下跑不再花钱（本 worktree 的 `.cache` 是空的；主仓 `runs/style/.cache/` 里应有 S3 那轮落下的 24 条，跑之前看一眼），实际只重烧 12 条问事 |

执行偏差（相对本文；除用户拍板的条目外，均在「措辞执行者可微调」之内；每条都有单测 / 快照锁或 docstring 记录）：

- 合盘开头句：「你在为{name_a}解读…」→「请基于以下两人命盘，从 {context_label} 角度，为{name_a}解读两张命盘放在一起时的相处方式。」——name_a=「你」时原句渲染成「你在为你解读」。
- 付费第三章「谁拍板」→「谁做决定」——「拍板」是同一节写作方式点名禁用的俗语例词。
- zh-hant 写作方式里两处大陆口语改成台湾说法（用户 2026-12-22 拍板；v7 尚未发布故不另 bump）：
  「……比……管用」→「……比……有效」、「不為了顯得接地氣」→「不為了顯得親切」；俗语例词「掂量」「倔勁」「拍板」
  仍按 §S5「逐句转繁」保留。
- S1 判据相对 §S1 指标表放宽三处（S-ADV 补「留+数量词」「省力 / 管用」；S-LEAD 补「五行+旺弱」「天干生克天干」与十神；S-SYM 首分句容 3 字话题前缀），否则 §S1 自带的截图断言过不了；详见 `style.py` 模块 docstring。
- S2：en 采样 A 方称呼用 `you`（镜像 iOS `hepan.names.self`）；并发默认 4；timeout / network / rate_limit 退避重试；
  问事「今日解读」用固定文本**按盘给三段**（2026-12-22 修正：原先三盘共用一段「比肩当值」，而 `daily_context` 算出的
  day_relation 是 正财 / 正财 / 七杀，与 prompt 里的流日关系自相矛盾；`test_ask_interpretation_matches_day_relation`
  锁二者相等）。另：合盘输出章数 ≠ 模板要求（免费 2 / 付费 4）时 report.md / `--compare` / CLI 汇总醒目警告（同日加）。
- 合盘快照重生成脚本进仓库：`python3 tools/regen_prompt_snapshots.py`（与 `test_context_assembler.py` 的 `_pin_now` 共用同一份钉法——fixture `_pinned_now` 抽成普通函数 `_pin_now(mp)`；`test_prompt_snapshot_regen.py` 锁「脚本产出 = 仓库快照」逐字节，只改脚本也会在 `tools/check.py` 里选中 backend-tests）。每日快照不在脚本范围。
- 新增守护：`test_i18n.py::test_zh_hant_template_files_have_no_simplified_only_glyphs`（S5 review 指出 zh-hant 模板此前没有简体字形检查）。
- 基线观察：当前模型（z.ai glm-5.3 开思考）的基线比 §1 截图轻得多——合盘免费 S-ADV 0.30、S-SYM 0.04、S-LEAD 0.21（截图 3/4、3/4、3/4），付费 S-ADV 0.10、S-SYM 0.01；S7「至少减半」里 S-SYM 会落在噪声里，最终以盲评为准。

总 review 补记（2026-12-22，Three Check + code-review-expert 交替审 5 轮收敛——第 5 轮双方 0 问题；切片各自的 review 看不到的跨切片问题记在这里）：

- **代码 / 模板改动（文档同步见末条）**：① en 合盘模板的术语释义示例原为 `"Ding Fire, strong — quick to speak, quick to react"`，同时违反同一节的两条规则（at most one em dash / no "quick to X, quick to Y" pairings），模型照抄会被 S-DASH、S-PAR 量到——改为 `"Ding Fire, strong, meaning eager to speak and quick to react"`（en 快照已重生成，diff 只有这一行）；② 尺子补 en S-ADV：此前只认句首 Try / Consider / Make sure / Don't / Give … space，量不到 en 模板点名的 you should / give it a day before / works better than（`style_words.tsv` en adv 加两条 + 单测）；③ zh-hant 写作方式按 §S5「逐句转繁」保留了大陆口语「管用」「接地氣」（只是指令文字，不面向用户；输出仍受「全文用繁體中文書寫，不得夾雜簡體字與英文單詞」约束）——S5 review 提过，按计划未改，要让指令也用台湾用语是下一轮 bump 时的事。**同日更新**：用户拍板不等下一轮 bump，在尚未发布的 v7 内直接改成台湾说法（见上方「执行偏差」），本条「按计划未改」自此作废。另更正：这里原引的约束行写作「全文用繁體中文（台灣慣用語）書寫」，多了「（台灣慣用語）」——合盘模板没有这条用语要求，「台灣慣用語」只在问事 / 每日 / M0–M7 / translate 模板里。
- **S-ADV 会把 D3 允许的那一句也算进去（读 S7 时最要紧的一条）**：D3 允许合盘「整章至多一句提醒，只能放在章末」，而 S-ADV 量的正是段落末句——那句提醒只要用了 别 / 不要 / 建议 这类词就会命中。基线里免费 16 次命中有 5 次落在章末，付费 11 次 0 次在章末；新模板下 12 个免费章 / 24 个付费章若每章都用这一句，光这一项就是 12 / 24 次——付费 S-ADV 很可能**上升**，这是合规不是变差。计数口径不改（plan §S1，基线才可比），改的是可读性：落在各章最后一段的命中片段尾部带「 [章末]」，报告出处带「·章末」；**只数不带标记的**再和基线比。短的章末提醒同时会被 S-PUNCH 计一次，同理。
- **问事 S-PUNCH 也量不准「金句」**：S-PUNCH 的判据是「最后一句 ≤14 字且不含盘面事实」，分不清金句和短的做法句。基线的 2 次命中（2/12）本身就是做法句——「点到即止，等他接了话再往下走。」「守好界限再签，这约才立得稳。」——不是金句；新模板把「做法」放在 answer 最后一句，短的做法句照样会计入。所以 §S7「问事 S-PUNCH 明显下降」在 12 条样本上既可能是 2→0，也可能是 2→4，两个方向都说明不了金句有没有去掉，以盲评为准。
- **改前改后只差模板文字**：2026-12-22 用新模板组装 24 条 zh prompt，命盘 / 定性评估 / 流年同步表（2027–2029）/ 问事问题的数据块与基线 `prompts/` 里的逐字节相同；`evalkit/cases.py` 自 2026-11-09 未改。**同日更正**：问事的固定「今日解读」原先写死「比肩当值」、与 prompt 里的流日关系矛盾（见上方 S2 条），已改成按盘三段（正财 / 正财 / 七杀）——12 条问事 prompt 的这一块与 2026-12-21 基线**不再**逐字节相同，`FIXTURES_HASH` 随之变了；合盘 12 条 prompt 不含这块，逐字节不变。两个前提要在 S7 里保持：别在跑之前改 `cases.py`（`FIXTURES_HASH` 只含下标与用例规格，不含盘本身，改了 compare / blind 都不会报），别跨年到 2027 再跑（流年同步表按 now 取年，会换一批年份）。
- **zh / zh-hant 词表一个字没动**：基线 run 的 `metrics.json` 是按当时词表算的，`meta.json` 不记词表版本、`--compare` 察觉不到口径变化——动 zh 侧会让 S7 对比悄悄变成两把尺子。2026-12-22 用当前词表重算基线 24 条，与 `metrics.json` 逐项一致。以后两轮 run 之间要改词表，先重算旧 run 或重跑基线。
- **尺子 ↔ 模板对不上的地方（S7 解读时用）**：
  - 模板禁了、尺子不量：问事「不写客服腔」没有对应指标，只能盲评；合盘「不写段尾总结句」只量章末句（S-PUNCH），非末段不管；「不用比喻」只认带 像 / 如同 / as if 这类标记的明喻；合盘指点句只量**段末句**（S-ADV），段中的不管。
  - 尺子量了、模板例词没列：zh S-ADV 还收 不要 / 不必 / 没必要 / 试着 / 就行 / 再定 / 省力、比…有效·效率高·更稳·更好（规则「不写指点句」本意覆盖，只是例词没点到；S7 若 S-ADV 没降够，先看命中片段是不是这几个）；en S-CLI 收 testament（模板词表没列）。
  - zh S-PAR 的「两个四字短语相接」会把盘面事实并列也算进去（基线付费 13 次里有「甲己相合，正财贴身」「喜土喜火，正盼有人托底」这类），该项降不下读命中片段再判。
- **噪声量级**（S7「至少减半」在这些项上说明不了问题）：合盘免费 S-SYM 2/53、S-PAR 3 次；问事 S-PUNCH 2/12（见上条）。合盘 S-PUNCH（不在 §S7 期望清单里）基线免费 2/12、付费 6/24，新模板「不写金句」应当往下走。
- **`--compare` 表只有 10 项指标，不含篇幅**：D7「字数预算基本不变」要盲评时顺带看长短（`outputs.jsonl` 每条有 `text`，`metrics.json` 的 per_item 有 char_count）；给 compare 加篇幅行是增强，不在 §S2 第 6 条的范围里，没做。
- 文档同步：`CLAUDE.md` 关键文档列表补本文件、风格采样一条理顺时序（基线须在动模板之前跑）；`docs/ONBOARDING.md` 事实源表补快照重生成与风格采样；`prompts/README.md` 改模板流程补第 4 / 5 步、evalkit.runner 一条收窄到 M0–M7（守护栏本来的口径）；`prompts/CHANGELOG.md` 头部「新建 _v{N+1}.md」改为 git mv 口径；`bazi-app-design-doc.md` §AI Voice 的「直言不绕弯」注更正为整行删除、compat 表行「爱情」更正为「五行共振」（2026-08-14 已换）；`docs/prompt评测机设计决策.md` 补记风格检测同目录不同机。
- 采样脚本两处读数改进（不改任何计数）：`--compare` 表末尾加「读数提示」（即上面 S-ADV 章末 / 问事 S-PUNCH 两条），A / B 两列按全表最宽的值撑开（原来定宽 20，「2.1(13 次 / 6340 字)」正好占满，两列贴在一起）。

## 第二轮（2026-12-22，S7 盲评未过 → 改完再验）

用户读前五对盲评,甲乙都不满意;三条落选理由(多选拍板):命理味太重 / 句子太长太绕 / 编得太具体。
量化(改后 vs 基线):十神每千字 免费 1.4→6.5、付费 2.5→10.0;柱位每千字 5.9→13.1、4.1→10.0;
句均 20→36-39 字;每条「——白话释义——」0→6-8 处;免费 594→661 字、付费 1056→1284 字。
用户对十神分寸拍板:**五行为主,十神点到**。

改法(合盘三语 v7→v8,问事 v4 不动):
- 写作方式三条改写:①「动作写模式,不编场景」(说「意见不合时一个先停、一个过两天再提」,不写
  某一次去了哪说了哪句);②命理依据点到为止——用五行说(丁火旺、庚金弱),一句带过不展开讲盘,
  十神名能不用就不用、一章至多一两次,不写柱位(年干 / 月支 / 时柱);③一句只说一件事,平均
  二三十字,不用破折号、少用分号;术语能用白话代替就用白话,要用的顺着句子带半句意思,**不加
  破折号夹注**(v7 的释义示例正是夹注 tic 的来源,示例一并改掉)
- 采样器两处修正先落(`5a757e2b`):问事固定「今日解读」按盘对齐 day_relation(原「比肩当值」与
  盘面矛盾);合盘章数不符 report / CLI / --compare 醒目警告。FIXTURES_HASH 已变,**基线与改后
  都要用修好的采样器重跑**(v6 基线在 `.worktrees/style-baseline-v6`,已拷入修好的采样器)
- 验证:跑 v6 基线 → 用 v8 跑改后一轮 → `--compare` + 重新盲评,新版胜出 ≥ 2/3 才过

## 第三轮（2026-12-24，换做法：重写，不再加规则）

用户的要求变了：不想再盲评，直接要一个能用的方案。这一轮由 Claude 用线上同一个模型（z.ai glm-5.3）自己跑样张、
自己对照盘面核对，合盘与命书一起做；每日运势与问事没动。

查到的原因（按影响大小）：
1. **思考强度**：z.ai 不传强度就是最高档，合盘一次先「想」三万多字、等 187–204 秒，成品反而短碎、满是排盘话。
   同一对盘改成低档，8–27 秒，句子完整。12-20 拍板的「保留 thinking」没变——还开着，只是不用最高档；
   要退回：`module_registry.py` 里删掉对应模块的 `effort="low"`。
2. **给了什么就写什么**：四柱、大运流年干支放在 prompt 里，再写「不要提」也会漏。v9 干脆不给。
3. **给少了就编**：流年同步表只说「运势分化」，没说是谁顺，模型每年都在猜。改成直接写「你顺，小林费力」。
4. **旧骨架加规则没用**：v7、v8 都在原模板上加禁令，术语越禁越多（见上一轮的量化）。v9 整份重写，改动与实测数字见
   `backend/app/ai/prompts/CHANGELOG.md` 合盘一节。

D1–D9 里仍然有效的：D3（冷静的观察者、不教做法）、D7（篇幅）、D8（prompt 里不放示范段落）、「五行为主、十神点到」。
S7 的盲评不再是合入前提（用户 2026-12-24）；尺子 `evalkit/checks/style.py` 与采样脚本照旧可用。

## 第四轮（2026-12-25，只动命书：先量后改）

用户给了开源项目 [Lieflat Less AI Tone](https://github.com/larashero3-dotcom/lieflat-less-ai-tone) 的拆解，要把它的思路用到
命书上。读了原仓库再动手，有两处跟拆解不一样：

- **许可证是 CC BY-NC 4.0，不许商用**（商用要另买授权）。观命是收费 App，所以只用做法，不用它的代码、词表、语料。
  以后也不要把那个 skill 直接装进来跑，或抄它的词表。
- 拆解漏了三项通用特征：不敢重复用词、结构切得太碎、句子长短太匀。原仓库还列了一份「不用改」的清单，
  比如「首先 / 其次」「这意味着」、精确数字、明喻，真人用得一样多甚至更多。

搬过来的做法：真人文字和 AI 文字配对着量，只改量得出差距的，改完用同一把尺子再量；看一个数之前先读原文；能少改就少改。
它是写完再修，我们不加这一步：命书每章都在用户等着的时候生成，再调一次 AI，用户就要多等一轮。改在模板和上游字段上。

- 尺子：`backend/evalkit/chapter_style.py`，不调 AI，读 evalkit 的 run。跟 S1 的 `checks/style.py` 一样是信号，不是门禁。
- 真人对照：[HC3-Plus](https://github.com/suu990901/chatgpt-comparison-detection-HC3-Plus)（CC BY-SA）里挑出 240 条真人中文回答，
  再让线上同款 DeepSeek 把同样的内容重写一遍。仓库里只存统计数字，不存原文。
- 改了什么、前后数字、试过不要的：`backend/app/ai/prompts/CHANGELOG.md` M0–M7 共享一节 v15。

还留着的：

- 跨章重复每本还剩一两处，多半是第六章（生财）说生活安排时贴着第四章的原话。第六章要跟第四章对得上，那几句只能照传。
- 「想清楚」成了新的口头词：平均每本 1.1 次 → 3.2 次，个别盘到 14 次。整句不再重复，尺子的几行量不到它，
  只能读原文发现。每本自己反复用的词总体是少了的（每五千字出现五次以上的特有三字片段，25 个 → 5 个）。
- 恢复方式偶尔两章说得不一样：第四章说一个人待着，第五章又说找人聊。第五章拿不到第四章那一条，要给它就得加一个链字段，
  手机端也要跟着改，这一轮没做。

## 第五轮（2026-12-26，每日运势 + 问事）

用户上传了一份词表，要求拿它再检测一遍、把 AI 味去掉。那份词表抄自第四轮说的不许商用的项目，所以只在本机临时跑了
一次诊断，词和正则都没有进代码、模板或 `style_words.tsv`。

量出来的结果：

- **合盘 12 篇、命书 10 本（4.6 万字）基本干净**，没有动。命书剩一个偏差：分号每千字 3.3 个（真人 0.77），集中在第四、
  七章，读着不别扭，这一轮没改。
- **每日运势和问事是重灾区**：24 条里条条有术语。前四轮没动过每日运势，它又是用户每天最先看到的免费内容。

改了什么、前后数字、试过不要的：`backend/app/ai/prompts/CHANGELOG.md` 的 daily_fortune v8 与 daily_ask v5。

两个要记住的：

- 每日运势、问事、合盘线上走 z.ai，命书走 DeepSeek（2026-12-19 事故记录）。改前三个模板，要在 z.ai 上也跑一遍再定。
- zh-hant 模板里「全文用繁體中文書寫」那一行丢了，问事 24 条有 9 条整段变成简体。现在有测试锁着。
