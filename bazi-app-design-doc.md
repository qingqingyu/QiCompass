# Design: KnowFate · 观命 — AI 八字深度解析 / 合盘 / 每日运势

Generated on 2026-07-09 (revised after lunar-python spike; last revised 2026-08-01 after grill-me strategic review)
Repo: QiCompass (greenfield)
Status: DRAFT — API 契约已用 lunar-python 实测字段校准
Mode: Builder

> **2027-01-02 修订**：产品名（原「玄机问道」）、付费模型、AI 写作规则改成现状，§AI Voice 整节重写；已经被推翻的决策在原处标了「已被替代」。本文其余部分是立项设计和当时的决策记录，和下面的事实源不一致时，以事实源为准：
> 付费 → `MONETIZATION.md`；视觉 → `DESIGN.md`（2026-08-26 起是水墨孤本，文中的「宋瓷」是旧方案）；prompt 正文 → `backend/app/ai/prompts.py` 的 `PROMPT_VERSIONS` 指向的模板；AI 供应商与缓存 → `docs/adr/0009`、`0010`；超时与输出上限 → `backend/app/config.py`。

> **2026-08-01 grill-me 决策**：本 doc 已同步战略 review 结论——入口改为今日运势 / B2 强制轻注册 / 深度解析改为 β 点击触发 / 三模块统一 Medium/Medium-deep 短句节奏 voice（voice 这一项已被替代，见 §AI Voice）。详见 §Tab 结构 + 默认 Tab + Onboarding 流 + §Module Specifications 各模块 voice 注记。代码 diff 待办见 `STRATEGIC_DIFF.md`。

> **配套文档**：`命理引擎设计决策.md` 含喜忌/神煞/ChartSnapshot 三项核心命理决策的详细规范。本设计文档与之分工：本文件管"产品形态 + 工程实现"，决策文件管"命理算法"。

## Problem Statement

原生 iOS App，把中国传统八字命理做成三个深度模块：**深度解析**（单人命盘）、**合盘**（两人兼容性）、**每日运势**（流日 + 流时指引）。所有排盘计算在后端用 `lunar_python`（6tail 出品，纯 Python 无依赖）做**确定性**计算，命书解读由后端选择的 Anthropic 或 OpenAI 模型生成。客户端只渲染，不算历法。

目标用户：海外华人（25-45）+ 对东方文化好奇的西方人（18-35）。收敛聚焦：从"三占卜工具 + 卷轴自传"改为"八字深度垂直"——做得更深，而不是更宽。

## What Makes This Cool

三个模块共享同一份用户命盘数据——B2 强制轻注册生成 chart 后，今日运势 / 深度解析 / 合盘都能复用。今日运势是**高频回访入口 + 默认 Tab**（2026-08-01 决策），合盘是社交裂变入口（两人才能完成），深度解析是**可选功能**（β 点击触发，不再自动跑）。视觉方向见 `DESIGN.md`（宋瓷气质，现代东方极简）。

## Constraints

- 原生 iOS（Swift/SwiftUI，iOS 17+）
- 后端代理封装 Anthropic/OpenAI API + lunar_python，API key 不进客户端；provider 只能由部署环境选择
- 八字计算必须**确定性**：同一输入永远同一输出
- 三模块：深度解析 / 合盘 / 每日运势。不做六爻、灵签、卷轴
- 单人 side project

## Premises

1. **八字垂直 > 多占卜横向**
2. **后端权威计算 + 客户端纯渲染**。所有排盘走后端，客户端不算历法
3. **每日运势依赖已存档的命盘**。B2 强制轻注册（2026-08-01 决策）后，用户填出生表单即生成 `ChartSnapshot` 存档——**不要求**跑深度解析 AI 命书。每日运势 = 命盘 × 流日柱
4. **合盘前置**：用户自己的命盘必须已存档（B2 表单提交后 `ChartSnapshot` 即视为存档，不要求跑过深度解析 AI），对方命盘可临时输入（"半游客模式"）
5. **格局判定延后**（详见 `命理引擎设计决策.md` §4）
6. **感觉即产品**——美学方向以 `DESIGN.md` 为事实源（宋瓷气质，现代东方极简；**预先存在的 drift**：本 doc 早期版本写"宫观古董美学"，已在 DESIGN.md 演化为宋瓷基调，此 Premise 措辞待下次视觉 slice 清理）

## Architecture Overview

> 下图展示**数据流**（三模块共享 ChartSnapshot），不是 Tab 顺序。Tab 顺序见 §App 结构 + Onboarding 流。

```text
┌─────────────────────────────────────────────┐
│             iOS App (SwiftUI)               │
│                                             │
│  ┌──────────┐ ┌──────────┐ ┌────────────┐  │
│  │ 今日运势  │ │ 深度解析  │ │  合盘      │  │
│  │ (默认Tab) │ │ (β触发)  │ │            │  │
│  └────┬─────┘ └────┬─────┘ └─────┬──────┘  │
│       └────────────┼─────────────┘         │
│                    ▼                        │
│         ┌──────────────────┐                │
│         │ SwiftData 本地存档 │                │
│         │ + ChartSnapshot   │                │
│ │   (内容寻址 immutable)    │                │
│         │ + UserSnapshotLink│                │
│         └──────────────────┘                │
└──────────────────┬──────────────────────────┘
                   │ HTTPS
                   ▼
┌─────────────────────────────────────────────┐
│              Backend Proxy                  │
│  ┌────────────────┐  ┌──────────────────┐   │
│  │ lunar_python   │  │ AIClient         │   │
│  │ 八字计算       │  │ Anthropic/OpenAI │   │
│  │ (确定性)       │  │ 命书解读          │   │
│  └────────────────┘  └──────────────────┘   │
└─────────────────────────────────────────────┘
```

### 后端库选型（已 spike 验证）

**`lunar_python`** (6tail/lunar-python, `pip install lunar_python`)。Spike 实测能力：

| 能力 | lunar_python 是否支持 | 说明 |
|---|---|---|
| 四柱（年月日时） | ✅ | `EightChar.getXxxGan/Zhi/WuXing/HideGan/NaYin` |
| 十神（天干 + 地支藏干） | ✅ | `getXxxShiShenGan` / `getXxxShiShenZhi`，**不用自己查表** |
| 纳音 | ✅ | `getXxxNaYin` |
| 藏干 | ✅ | `getXxxHideGan` |
| 十二长生 | ✅ | `getXxxDiShi` |
| 旬空 | ✅ | `getXxxXunKong` |
| 命宫/身宫/胎元/胎息 | ✅ | `getMingGong/ShenGong/TaiYuan/TaiXi` + NaYin |
| 大运 + 流年 + 流月 + 小运 | ✅ | `getYun(gender).getDaYun()[i].getLiuNian()/getLiuYue()/getXiaoYun()` |
| 子时换日规则 | ✅ | `setSect(1)`（子时换日）/ `setSect(2)`（早晚子时，**库默认**） |
| 流日流时 | ✅ | `Solar.fromDate(now).getLunar().getEightChar()` |
| 节气 + 立春换年 | ✅ | `getNextJieQi` / `getPrevJieQi` / `getYearInGanZhiByLiChun` |
| 黄历宜忌 / 吉神凶煞 / 方位 / 九星 | ✅ | `getDayYi/Ji` / `getDayJiShen/XiongSha` / `getDayPositionCai/Fu/Xi` / `getDayNineStar` |
| **决策 2 的八字神煞**（天乙/文昌/华盖等 20 个） | ❌ | 库不给，需自己写《三命通会》查表（详见 `命理引擎设计决策.md` §2） |
| **决策 1 的喜忌**（扶抑+调候） | ❌ | 库不给，需自己写规则引擎（详见 `命理引擎设计决策.md` §1） |

**两个坑（spike 发现）**：
1. **库默认 `sect=2`（早晚子时），必须强制 `ec.setSect(1)`** 才符合用户决策"默认 23:00 换日"
2. **大运第一步 `index=0` 的 `ganZhi=""`（空字符串）** = 起运前的童限过渡，前端必须跳过；真正第一步大运从 `index=1` 开始

### Backend API Contract

所有端点在用户已有的代理后。Bearer token 鉴权（构建时注入或 App 内配置）。

AI provider 为部署级配置,不允许客户端指定,也不做自动 fallback。下面是默认路由;2026-11-09 起还可以用 `AI_ROUTE_{1..8}_*` 给指定模块配另一家(写法见 `backend/.env.example`,决策见 `docs/adr/0010`):

```bash
# 默认 Anthropic
AI_PROVIDER=anthropic
ANTHROPIC_API_KEY=...
ANTHROPIC_MODEL=claude-sonnet-4-6

# 切换 OpenAI Responses API
AI_PROVIDER=openai
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-5.5
```

`AI_PROVIDER` 非法时启动失败；所选 provider 缺 key 时非 AI 路由仍可用,`/api/interpret` 返回 503。超时与输出 token 上限以 `backend/app/config.py` 为准（`AI_TIMEOUT_SECONDS` / `AI_MAX_OUTPUT_TOKENS` / `ANTHROPIC_MAX_OUTPUT_TOKENS`；最初的 15 秒 / 1024 早已作废）。

**POST /api/bazi/calculate** — 单人排盘
```json
Request: {
  "birth_datetime": "1990-03-15T14:30:00+08:00",
  "gender": "male",
  "city": "北京",
  "zi_hour_rule": "zi_next_day"
}
Response: {
  "content_hash": "sha256(...)",  // 内容寻址 ID（决策 3）
  "true_solar_time": "1990-03-15T14:33:12+08:00",
  "true_solar_offset_minutes": 3.2,
  "pillars": {
    "year":  {
      "gan_zhi": "庚午",
      "gan": "庚", "zhi": "午",
      "gan_element": "metal", "zhi_element": "fire",
      "hide_gan": ["丁", "己"],
      "shishen_gan": "伤官",
      "shishen_zhi": ["偏印", "比肩"],
      "nayin": "路旁土",
      "dishi": "临官",  // 十二长生
      "xunkong": "戌亥"
    },
    "month": { ... },
    "day":   { ... },  // day.shishen_gan = "日主"
    "hour":  { ... }
  },
  "ming_gong": { "gan_zhi": "癸未", "nayin": "杨柳木" },
  "shen_gong": { "gan_zhi": "丁亥", "nayin": "屋上土" },
  "tai_yuan": { "gan_zhi": "庚午", "nayin": "路旁土" },
  "element_balance": { "wood": 3, "fire": 2, "earth": 2, "metal": 2, "water": 0 },
  "favorable_elements": ["火", "土"],  // 决策 1 确定性输出
  "unfavorable_elements": ["水", "金"],
  "day_master_strength": "weak",  // strong | weak | balanced
  "tiaoshou_applied": false,
  "shensha": [  // 决策 2 八字神煞，20 个固定清单
    { "name": "天乙贵人", "position": "日柱", "source": "三命通会" },
    { "name": "文昌", "position": "时柱", "source": "三命通会" }
  ],
  "luck_pillars": [  // 大运，已跳过 index=0 童限
    { "gan_zhi": "戊寅", "start_year": 1993, "end_year": 2002, "start_age": 4, "end_age": 13 },
    { "gan_zhi": "丁丑", "start_year": 2003, "end_year": 2012, "start_age": 14, "end_age": 23 },
    ...
  ],
  "current_luck_pillar": { "gan_zhi": "乙亥", "start_year": 2023, "end_year": 2032 },
  "current_year_pillar": "丙午",  // 流年（按立春切换）
  "current_day_pillar": "甲申",   // 当日流日
  "current_hour_pillar": "辛未",  // 当前流时
  "calc_rule_snapshot": {
    "library": "lunar_python 1.4.8",
    "sect": 1,  // 子时换日规则
    "zi_hour_rule": "zi_next_day",
    "true_solar_longitude": 116.41,
    "true_solar_offset_minutes": -24.01,
    "schema_version": 1
    // 注:不含 calculated_at —— CLAUDE.md 确定性约束「同一输入永远同一输出」
    // 时间戳进日志,不进 snapshot。offset 示例为北京 3 月真值,文档示例数值为示意
  },
  "boundary_warning": null
}
```

**POST /api/bazi/compatibility** — 合盘
```json
Request: {
  "person_a_hash": "sha256(...)",  // 优先：引用已存档 snapshot
  "person_b": {  // 对方可临时输入
    "birth_datetime": "...", "gender": "...", "city": "...", "zi_hour_rule": "..."
  },
  "context": "general"  // general | marriage | business
}
Response: {
  "compatibility_hash": "sha256(...)",  // 内容寻址
  "person_a_chart": { ...同单人排盘 },
  "person_b_chart": { ...同单人排盘 },
  "qualitative_assessment": {  // 决策 A2：不给数字分，只给定性描述
    "five_elements": "互补佳",  // 一方多余是否另一方所需
    "day_master_relation": "相生",
    "zodiac_match": "六合",
    "branch_harmony": "无冲无刑"
  },
  "synced_fortune": [  // 流年同步性，未来 3 年定性
    { "year": 2026, "person_a": "乙亥运 丙午年", "person_b": "丁丑运 丙午年", "sync": "同步走强" },
    { "year": 2027, ... },
    { "year": 2028, ... }
  ],
  "calc_rule_snapshot": { ... }
}
```

**POST /api/bazi/daily-fortune** — 每日运势
```json
Request: {
  "chart_hash": "sha256(...)",  // 引用已存档命盘
  "target_date": "2026-07-09"
}
Response: {
  "day_pillar": "甲申",
  "day_relation_to_day_master": "偏官",  // 流日对日主关系
  "day_chong": "寅",  // 流日地支冲（lunar_python getDayChong）
  "hour_pillars": [  // 12 时辰
    { "hour": "子", "time_range": "23:00-01:00", "pillar": "甲子", "relation": "正官", "chong": "午" },
    { "hour": "丑", "time_range": "01:00-03:00", "pillar": "乙丑", "relation": "偏官", "chong": "未" },
    ...
  ],
  "current_hour_index": 5,
  "huangli_yi": ["嫁娶", "祭祀", "祈福", ...],  // 通用黄历宜（lunar_python getDayYi）
  "huangli_ji": ["赴任", "出行"],
  "calc_rule_snapshot": { ... }
}
```

**POST /api/interpret** — AI 命书解读（三模块共用）
```json
Request: {
  "content_hash": "命盘 hash / compatibility_hash",
  "module": "m0_structure" … "m7_manual" | "compatibility_free" | "compatibility_paid" | "daily_fortune",
  "birth": { ... 出生信息,与 /api/bazi/calculate 同一 schema,须带 utc_offset_seconds ... },
  "birth_b": { ... 仅合盘:B 盘出生信息,同样须带 utc_offset_seconds ... },
  "compat_context": "general" | "marriage" | "business",
  "name_a": "你", "name_b": "小丽",          // 仅合盘,≤40 字符
  "parent_fingerprint": "M0 输出的 structure_fingerprint",  // M1-M7 必填
  "m4_age": 30, "m4_current_concern": "睡眠",  // 仅 m4_health
  "m5_assets_summary": "…", "m5_preference": "平衡",  // 仅 m5_wealth
  "user_local_id": "付费 module 必填(entitlement 查询)",
  "target_date": "2026-07-16" | null,        // 仅 daily_fortune
  "question": null
}
// D4 B1(2026-12-04):prompt 上下文由服务端从 birth 重算命盘后组装,重算 hash 须等于
// content_hash(不等 → 422);链字段取自后端缓存行(找不到本链上游行 → 409 STALE_SOURCE,
// 客户端从 M0 重起链)。客户端不再发 context / context_token。
// 翻译 POST /api/interpret/translate 与每日问事 POST /api/bazi/daily-ask 同口径
// (问事请求体 = content_hash + birth + target_date + question/history/daily_interpretation)。
// 契约事实源:backend/app/models/interpret.py、backend/app/models/daily_ask.py。
Response: {
  "interpretation": "... 中文命书 ...",
  "prompt_version": 1,
  "cached": false,
  "generated_at": "2026-07-16T12:00:00+00:00",
  "provider": "anthropic" | "openai",
  "model": "claude-sonnet-4-6" | "gpt-5.5"
}
```

**2026-12 增量(TASK-32)** — 上面 `/api/bazi/calculate` 的示例是立项初稿,字段以 `backend/app/models/bazi.py` 为准(`timezone` / `longitude` / `latitude`,不是 `city`)。
下列各条对照后端代码核实过,字段名以代码为准:

```json
// utc_offset_seconds(出生时刻的 UTC 偏移,秒;D2)
//   - 排盘请求:可选。首次排盘不带,服务端按出生地 IANA 时区解析
//   - 排盘响应:必回。之后所有带出生信息的请求原样回传它——服务端直接用它、不查 tzdata,
//     同一张盘的 hash 与命盘不再随服务端 tzdata 修订而变。iOS 只回传,不自己算
//   - 解读 / 翻译的 birth、birth_b 与问事的 birth:必填,缺 → 422(TASK-32.9)
//   - 合盘的 person_b:可选(首次输入的对方没有偏移)
//
// content_hash(v3,TASK-40.1,2026-12-17;v2 = TASK-32.3 / D1)= sha256(规范 JSON),
//   一个 hash 只对应一张盘(含「当前时柱」,它按出生地时区换算):
//   时辰已知 = 墙钟时间精确到分钟 + IANA 时区名 + UTC 偏移(秒) + 性别 + 经度(6 位小数) +
//     子时规则,出生时间的秒必须为 0(否则 422);时辰未知 = 日期 + 半夜标记 + 柱歧义标记 +
//     IANA 时区名 + 偏移 + 性别 + 经度 + 子时规则。时区名按请求原样参与、不做别名归一
//     (只改时区名、偏移不变也算新盘,走改绑)。地名、纬度不参与
//
// POST /api/entitlement/rebind(TASK-32.4):付费后修改出生信息,把购买改绑到新盘
//   Request: { user_local_id, dry_run, items: [{ transaction_id, module, birth, birth_b?,
//             compat_context? }] }      // 目标盘 hash 由服务端按 birth 重算,客户端不给;
//                                           // 一次 1–10 项,transaction_id 不得重复
//   Response: { dry_run, items: [{ transaction_id, module, status, to_hash, rebound_at,
//             reverted_at }] }
//   status:not_available / rebound / revertible / already_rebound / same_chart /
//          target_entitled / movable;提交成功每项都是 rebound
//   dry_run=true 只返回状态;false 全有或全无——有一项不可提交,整批不写、409 REBIND_CONFLICT
//   每笔购买只能改绑一次;转错可改回最初绑定的盘一次,改回后整笔冻结
//
// POST /api/sync/replace(TASK-32.5):{ old_hash, new_hash } —— 旧盘被新盘替换,服务端记一条
//   替换记录并让旧盘下云;pull 响应新增 replacements([{old_hash,new_hash,replaced_at}]),
//   push 响应新增 skipped_replaced([hash],被替换过的盘不再上传)
//
// 429 RATE_LIMITED(TASK-32.6,D4):应用内令牌桶限流,响应带 Retry-After(秒);与每日额度的
//   429 QUOTA_EXCEEDED 是两个错误码。挂载清单见 docs/后端部署设计决策.md §3.1
```

provider/model 由应用启动时装配的 `AIClient` 决定，请求体不接受 provider。所选 provider 缺 key 或上游调用失败统一返回显式错误，不自动调用另一供应商。

**GET /api/health**
```json
Response: {
  "status": "ok",
  "lunar_python_version": "1.4.8",
  "model": "bazi-calculate-v1",
  "ai_provider": "anthropic" | "openai",
  "ai_model": "claude-sonnet-4-6" | "gpt-5.5"
}
```

health 响应固定带 `Cache-Control: no-store`；其中 `model` 仍是排盘 API 版本，`ai_provider` / `ai_model` 是**默认路由**的解读模型（配了分模块路由的模块不在这里体现）。响应另带 `prompt_versions`（各模块现役 prompt 版本）。

## Module Specifications

### 1. 深度解析（单人命盘）

- **输入**：出生日期（DatePicker）、出生时辰（时辰选择器）、性别、出生城市（从城市经度表选）、子时规则（默认 zi_next_day，可改 zero_oclock）
- **计算**：后端 `lunar_python` 排盘，强制 `setSect(1)` 默认值
- **触发**：**β 点击触发**（2026-08-01 决策，对齐 B2"强制轻注册但不立刻跑深度 AI"）。用户切到深度解析 Tab → chart 立即可见（pillars/五行/十神/神煞，deterministic，instant）→ 顶部加 deterministic anchor sentence（"日主 X，命局 Y，喜 Z 忌 W"，0 AI 成本，字符串拼接）→ "生成免费解读"按钮显眼 → 用户点 → ~10s 跑免费 2 章 → fade in。返回用户走 `InterpretationCache`（决策 4）instant 命中缓存
- **显示**：
  - 顶部：命主信息 + 真太阳时（标注与输入时间的偏差分钟数）
  - **deterministic anchor sentence**（新增 2026-08-01）：1 句话总览，由后端 `day_master_strength` + `favorable_elements` + `unfavorable_elements` 拼接返回，0 AI 成本，instant（文案模板候选见 `STRATEGIC_DIFF.md` Open implementation question #2）
  - 四柱表：年/月/日/时四列，每列天干上 / 地支下，十神标在天干旁边，纳音小字在底部，藏干 chip 列表
  - 命宫/身宫/胎元小卡片（lunar_python 自带）
  - 五行平衡条形图
  - **喜忌区域**（决策 1）：`favorable_elements` + `unfavorable_elements`，标注"扶抑+调候"算法
  - 大运横向时间轴（跳过 index=0 童限）
  - 神煞 chip 列表（决策 2，20 个固定清单）
  - 流年/流日/流时当前状态小卡片
  - **"生成免费解读"按钮**（β 点击触发点）：默认显示，用户点击后跑 2 章免费 AI；点击后变成 disabled + "生成中..." skeleton
  - AI 命书区：八章（M0–M7；M0 + M1 免费，M2–M7 付费），每章按固定的小问题分节显示，写作规则见 §AI Voice
  - **不做"再生成"按钮**（2026-08-01 决策）：用户不能换 prompt 风格再跑一次
- **内容呈现规则**（2026-09-30 BP 内容评审采纳，详见 `docs/BP内容评审-2026-09-30.md` S1/S4/S5）：
  - **喜忌去绝对化**：EN 显示层 `Favored` / `Less supportive`（不用 "Avoid"，其 taboo 语感正是 `CONTEXT.md` 避讳项）；zh 竖注保留"喜/忌"，卡片标签用"喜用 / 忌神"（不用"忌讳"）；喜忌卡常驻一行释义"喜忌指五行对命局平衡的助益方向，不是生活禁忌"
  - **命书框架首屏说清**：目录区一句话交代"按章节生成的完整命盘解读：先主线与天赋（免费），再运行方式、财富、健康与行动"；EN 用 "Your reading" 替代 "book" 比喻；进度横幅写"免费 i/N 章"，**分母 = 可跑章数**（未购付费章不计，不虚报成 0/6）
  - **章名两层**：`M{N} · 术语章名` 作索引层，副标题一律写人话（"天生就会的 · 后天练出的 · 为自保养成、长期在消耗你的"），副标题必须如实反映该章 prompt 实际产出，不为卖点虚写领域（M3 = 运行方式，不是"事业·感情·财富"）
  - **M1 三层是免费示范卖点**：阅读页"天赋 / 训练 / 防御性能力"三节各配一句引导句
  - **术语释义层**：四柱十神、旺衰等术语点按出一句白话释义（共享静态词表 `BaziTermNotes`，今日页十神小注同源），不在 hero 内联
- **持久化**：按决策 3 内容寻址生成 `ChartSnapshot`，不可变

### 2. 合盘（两人兼容）

- **输入**：A 盘从已存档 snapshot 选（必须），B 盘可临时输入或选已存档
- **context 选项**：general / marriage / business（**不影响计算**，只影响 LLM 命书侧重）
- **计算**：两个单人排盘 + 定性合盘描述 + 流年同步性
- **付费形态**：**半免费**（决策 2026-07-18 + 重申 2026-08-01）。基础相处模式 + 互补/冲突总览 = 免费；五行共振 / 合作事业 / 财运合拍 / 流年同步 = 付费（与深度解析同形态；第一章原「爱情深度」，2026-08-14 替换为「五行共振」，见 `docs/合盘五行共振章节决策.md`）
- **显示**：
  - 双盘对比：A 盘左、B 盘右，四柱并排
  - 定性卡片（决策 A2）：五行互补、日主关系、生肖匹配、地支合冲——**只给定性描述，不给数字分**。每格三层：标题 / 评估值（保留术语，专业层）/ 一句人话解释（两人视角、说结果，如"一方的日主天然滋养另一方"，承担普通用户理解；2026-09-30 BP 评审采纳，解释字号不小于 12pt、不截断）
  - 流年同步表：未来 3 年定性同步性
  - AI 合盘解读：六章（2 免费 + 4 付费），每章三段、200–300 字，只讲两个人怎么相处，不给建议，写作规则见 §AI Voice
- **持久化**：合盘结果按 `(min(a_hash, b_hash), max(a_hash, b_hash), context)` 内容寻址缓存

### 3. 每日运势（高频回访入口 / 视觉入口）

- **角色**：**默认 Tab + 首次注册后落地页**（2026-08-01 决策）。冷启动直接进入今日运势，不进深度解析
- **前置**：必须先完成 B2 强制轻注册（5 字段表单），生成 `ChartSnapshot` 存档。**不要求**跑深度解析 AI 命书——只要 chart 存在，今日运势就能拿到个性化层（流日对日主关系 + 喜忌层）
- **触发**：App 打开按需生成 + 24h 缓存（决策 A3，iOS Background Tasks 不可靠）。**瞬时层 + 异步 AI 流式追加**模式（Open Question 10 结论）：流日柱/冲/黄历宜忌 0 延迟显示，AI 总览 3-5s 流式追加
- **显示**：
  - 顶部：今日日期（农历 + 公历）+ 今日流日柱 + 流日对日主的关系（如"偏官日"）+ 流日冲
  - 中部：**AI 今日解读，五段**——今日主句 / 事业 / 关系 / 精力 / 收尾提醒，合计不超过 120 字，写作规则见 §AI Voice
    - **2026-09-30 BP 评审 S6（已拍板落地，commit 7d1da03）**：散文段改为上面的五段结构，AI 以 JSON 输出（各段字数以现役模板为准）；另加确定性**今日信号**（流日干支五行对喜忌的命中，如"火 ↑ · 木 ↓"，后端引擎字段 `day_elements` + `day_signal`，0 AI 成本；时辰未知/从格喜忌为空时只列五行不标 ↑↓）。目的：让用户看出"这是按我的八字给的今天"，而不是通用鸡汤。失败降级引擎模板同步拆为同构五段
    - **加载态**：不整屏占位——日期/星期本地先出，其余 hero 位 hairline 骨架，AI 区独立 `.fetching`
  - **宜/忌主视觉锚点**：每条 2-3 字 actionable bullet（如 "宜 果断 独处 / 忌 犹豫 争论"），东方黄历传统现代化，对应 CoStar 短句 actionable 但不是复制。**数据源待定**（Open implementation question）：候选 a = 后端基于 `favorable_elements` + 流日关系确定性映射到 actionable 词表（如 喜火+偏官日 → "宜 果断"）；候选 b = 由 AI 今日解读一起生成（但违背"UI 渲染而非 AI 输出"原则）；候选 c = 仍用 `getDayYi/Ji` 但前端做词汇风格转换。**推荐 a**（后端确定性 + iOS 渲染，与 anchor sentence 同源）
  - 12 时辰条：默认折叠，展开后显示每个时辰的流时柱 + 关系 + 冲。**当前时辰高亮**，手动下拉刷新（决策 B）
  - 通用黄历宜忌：lunar_python `getDayYi/Ji`（所有人一样，不个性化）
  - 底部：明日预告
- **缓存**：当日生成后缓存到 SwiftData，24h 内不重算
- **历史**：可回看过去 7 天（决策 B）
- **不做**：不在今日页强制阅读长命书段（CoStar 节奏）；不堆叠 12 时辰点评（保持折叠）

## App 结构 + Onboarding 流（2026-08-01 grill-me 决策）

### Tab 结构

4 个 Tab，从左到右：

| 顺序 | Tab | 角色 |
|---|---|---|
| 1 | **今日运势** | 默认 Tab（冷启动落地），高频回访入口 |
| 2 | **深度解析** | 第二功能，八章：M0 + M1 免费，M2–M7 付费 |
| 3 | **合盘** | 第三功能，half-free |
| 4 | **我的** | 新增。多命盘管理（`UserSnapshotLink`）/ 已购 entitlements / 设置（zi_hour_rule default / 主题 / 语言）/ 关于。v1.5 起含 Sign in with Apple 账号系统(ProfileView),entitlement + 命盘同步按 apple user 维度。**信息优先级**(2026-09-30 BP 评审采纳):我的命盘 → 数据状态 → 同步/账号——命主块(含日主,"查看完整命盘 ›")置顶,登录盒下移到名册之后且收成一行说明 + 按钮 |

**默认选中**：`.dailyFortune`（2026-08-01 决策，旧 `.deepAnalysis` 改掉）。

**不做**：不做"再生成"按钮（任何模块）——用户不能换 prompt 风格重跑同一命盘。

### Onboarding 流（B2 强制轻注册）

```text
首次启动
  ↓
OnboardingView（4 页 sheet，禁下滑 dismiss）
  ├─ Page 1: WelcomePage（背景图 + 印章「观」+ 经文）
  ├─ Page 2: StancePage（"不是算命软件" 留白叙事）
  ├─ Page 3: PrivacyPage（"数据在你设备上" 留白叙事）
  └─ Page 4: StartPage（印章「始」+ CTA "开始排盘")
       ↓ CTA 点击
BirthFormView（5 字段强制轻注册）
  ├─ 出生日期（DatePicker）
  ├─ 出生时辰（时辰选择器）
  ├─ 性别
  ├─ 出生城市（城市经度表）
  └─ 子时规则（默认 zi_next_day，可改 zero_oclock）
       ↓ 表单提交
后端 /api/bazi/calculate → ChartSnapshot 存档
       ↓
落地默认 Tab = 今日运势（已个性化，因 chart 已建）
       ↓
首次进入今日运势，AI 总览异步流式追加（3-5s）
```

**关键约束**：
- B2 表单**只**触发排盘计算（deterministic，instant），**不**触发深度解析 AI 命书生成
- 深度解析 AI 命书延后到用户**主动**切到深度解析 Tab + 点"生成免费解读"按钮（β 点击触发，2026-08-01 决策）
- 第二次冷启动起，`hasSeenOnboarding = true`，跳过 OnboardingView 直接到 TabView（落地今日运势）

## 排盘规则（Deterministic Calculation Rules）

详细规范见 `命理引擎设计决策.md`。摘要：

1. **子时换日**：v1 固定 `sect=1`（子时属次日，23:00 换日），API 契约 `Literal["zi_next_day"]` 不可配置，「我的」设置页的子时换日行已于 2026-10-18 拔除（从未接线的死开关）。若将来支持早晚子时（`sect=2`），应在排盘表单内按盘选择（仅 23:00-24:00 出生时浮现）而非全局设置——规则随盘存档
2. **真太阳时**：城市经度表 + 均时差。边界提示
3. **十神**：直接用 `lunar_python` 的 `getXxxShiShenGan` / `getXxxShiShenZhi`（库自带，不必自己查表）
4. **喜忌**：后端确定性规则引擎，扶抑法 + 调候法（详见决策 1）。**从格/专旺检测命中**时输出 `day_master_strength="special_pattern"`，喜忌留空，LLM 诚实告知（详见决策 1b）
5. **格局判定**：MVP 砍掉，LLM 模糊叙事（详见决策 5）
6. **神煞**：20 个固定清单，《三命通会》单一来源，自写查表（详见决策 2）
7. **AI 缓存**：客户端 SwiftData + 后端 SQLite 两级缓存，至少按 `(content_hash, module, prompt_version, target_date, provider, model)` 隔离；后端另含 `prompt_hash` 防止不同上下文污染（详见决策 4）

## Data Model（SwiftData，按决策 3 + 3b 内容寻址 + schema 演化）

详细字段规范见 `命理引擎设计决策.md` §3 + §3b。摘要：

```swift
@Model
class ChartSnapshot {
    @Attribute(.unique) var contentHash: String  // SHA(birth+gender+lon+rule)，不含 schema_version
    var schemaVersion: Int = 1                   // 决策 3b：数据结构版本，独立字段
    var birthSolarTime: Date
    var gender: String
    var cityLongitude: Double
    var ziHourRule: String  // zi_next_day | zero_oclock

    var calcRuleSnapshot: Data  // JSON: library 版本、sect、offset、calculated_at
    var payload: Data           // JSON: pillars/mingGong/shenGong/taiYuan/elementBalance/喜忌/神煞/luckPillars（决策 3b 易变结构集中）
    // payload schema:
    //   {
    //     "pillars": {...}, "mingGong": {...}, "shenGong": {...}, "taiYuan": {...},
    //     "elementBalance": {...},
    //     "favorable_elements": [...], "unfavorable_elements": [...],
    //     "day_master_strength": "strong|weak|balanced|special_pattern",  // 决策 1b
    //     "tiaoshou_applied": false,
    //     "shensha": [...],
    //     "luck_pillars": [...]  // 跳过 index=0 童限
    //   }
}

@Model
class UserSnapshotLink {
    @Attribute(.unique) var id: UUID
    var userId: String
    var snapshotHash: String  // FK → ChartSnapshot.contentHash
    var alias: String  // "我自己" | "妈妈" | "男友"
    var createdAt: Date
}

@Model
class InterpretationCache {  // 决策 4：客户端 AI 缓存
    @Attribute(.unique) var id: UUID
    var contentHash: String       // 单盘 hash / 合盘 compatibility_hash
    var module: String            // bazi_deep | compatibility | daily_fortune
    var promptVersion: Int        // 后端 prompt 改了，老缓存失效
    var targetDate: Date?         // 每日运势专用，其他模块 nil
    var provider: String?         // optional 仅为轻量迁移；nil 旧行永不命中
    var model: String?            // 新写入必须有非空身份
    var interpretation: String
    var generatedAt: Date
}

@Model
class CompatibilitySnapshot {
    @Attribute(.unique) var compatibilityHash: String
    var personAHash: String
    var personBHash: String
    var context: String  // general | marriage | business
    var qualitativeAssessment: Data
    var syncedFortune: Data
    var interpretation: String?
    var interpretationProvider: String?  // 旧历史文本可为 nil
    var interpretationModel: String?
    var createdAt: Date
}

@Model
class DailyFortuneSnapshot {
    @Attribute(.unique) var id: UUID
    var chartHash: String  // FK → ChartSnapshot
    var targetDate: Date
    var dayPillar: String
    var dayRelation: String
    var hourPillars: Data
    var huangliYi: [String]
    var huangliJi: [String]
    var interpretation: String
    var interpretationProvider: String?  // 旧历史文本可为 nil
    var interpretationModel: String?
    var cachedUntil: Date  // 24h
}
```

**演化策略**（决策 3b）：加字段 = `payload` JSON 加 key + `schemaVersion +1`，老 snapshot lazy 重算。SwiftData 核心 schema 几乎不变。

**AI 缓存层**（决策 4）：客户端 `InterpretationCache` + 后端 SQLite 两级缓存。iOS 每次读取本地 AI 缓存前都用忽略 URL 缓存的 health 请求解析当前身份，只接受 provider/model 完全匹配的行；health 失败进入 AI error 状态。后端键为 `(content_hash, module, prompt_version, target_date, prompt_hash, provider, model)`，每日运势使用非空 `target_date`。旧 nil 身份行和历史 snapshot 文本可回看，但不能充当当前 provider 的缓存命中。

## 阅读次数限制

每日 AI 解读上限 10 次（UserDefaults + 日期 key，午夜重置）：
- 深度解析：1 次
- 合盘：1 次（不管两人，决策 B）
- 每日运势：1 次（缓存命中不消耗）
- AI 失败重试：**不消耗**次数（决策 B，用户没拿到结果不该扣）
- 达上限："今日机缘已尽，明日再来" + 倒计时

## Error Handling

按用户全局规范"错误显式传播，不静默吞"：

- **网络超时（>15s）/ 离线**：墨溅式错误卡 "天意未明"，重试按钮。排盘**不存档**
- **后端排盘库错误**：结构化 error，前端显示"排盘异常"，日志记录 library + input + error
- **AI 解读失败**：排盘已存档，AI 解读空缺。前端显示"命书生成失败" + 重试（重试不消耗次数）
- **城市经度表无该城市**：让用户选"最接近的城市"或手动输入经度
- **达日上限**：友好提示，不算错误

## Tech Stack

| 层 | 技术 |
|---|---|
| 前端 | Swift 5.9+ / SwiftUI / iOS 17.2+ |
| 持久化 | SwiftData（D1 设计：JSON payload + lazy 重算，**不用** VersionedSchema / SchemaMigrationPlan） |
| 字体 | iOS 系统衬线 Songti SC（显示/标题）+ PingFang SC（正文）+ SF Pro Text tabular-nums（数字），不打包自定义字体（详见 `DESIGN.md` §Typography） |
| 触感 | UIImpactFeedbackGenerator |
| 后端 | Python FastAPI |
| 八字计算 | **lunar_python 1.4.8+**（已 spike 验证 + 后端排盘核心已实现 + 30 用例对盘通过） |
| AI | provider-neutral `AIClient`，可按模块分路（`docs/adr/0010`）；Anthropic Messages API（默认 `claude-sonnet-4-6`）或 OpenAI Responses API（默认 `gpt-5.5`）经后端代理 |
| 部署 | TestFlight → App Store |

## Visual Design Tokens

> **2026-08-09 清理**：本节原列旧黑金色板（bgTop/bgMid/gold/亮金 等），与 `DESIGN.md` 决策的"现代东方极简 · 宋瓷气质"（paper #FDFCFA / cinnabar #C33B3B / jade #2C5F3F）**直接矛盾**。
> 视觉事实源已迁移到 `DESIGN.md` §Color（含 Light + Dark 墨夜瓷釉双值色板）/ §Typography / §Spacing / §Layout。
> iOS SwiftUI 落地 token 见 `ios/QiCompass/QiCompass/App/RootTabView.swift` `enum BaziTheme`，与 DESIGN.md 一一对应。
> 本节不再维护色板表，所有视觉决策以 `DESIGN.md` 为准。

## AI Voice 规范（2027-01-02 按现役模板重写）

**以什么为准**：线上实际怎么写，以 `backend/app/ai/prompts.py` 的 `PROMPT_VERSIONS` 指向的三语模板为准（`backend/app/ai/prompts/{zh,zh-hant,en}/`）；每一版为什么改、量出来多少，见同目录 `CHANGELOG.md`。本节只写跨模板的写作意图，不抄模板原文。**改模板的写作规则时，同一次提交里改本节。**

**已被替代**（在旧文档里看到这些，一律不作数）：

| 旧规则 | 定于 | 现在 |
|---|---|---|
| Medium / Medium-deep 短句节奏：每段 2–3 短句，每句尽量短 | 2026-08-01 | 句子该长就长，完整平实；篇幅按下面「各模块」 |
| 每段聚焦一个 actionable 洞察 | 2026-08-01 | 作废。它正是「每段一个建议 + 金句收尾」的来源 |
| 核心术语保留，首次出现附一句白话 | 2026-09-30 | AI 正文里作废，改为正文不写术语；界面文案仍按下面「语言层级」 |
| 今日解读 50–80 字，后改 90–130 字 | 2026-08-01 / 09-30 | 五段合计不超过 120 字 |
| 命书 7 章（2 免费 + 5 付费），每章 200–300 字 | 2026-08-01 | 八章 M0–M7（2 免费 + 6 付费），按字段定长短，不设每章字数下限 |

### 通用原则（AI 正文，所有模块）

- **写给不懂命理的人**。正文讲人、讲事，不讲盘。十神、五行、干支、喜忌用来判断，不写出来；例外只有下面「各模块」列出的几处和从格条款
- **平实完整的句子**，像跟熟人说话。不打比方，不对仗，不写总结句、警句、祝福和鼓励的话，不用客服腔，也不为了显得亲切用俗语
- **不用报告里的词**：模式、机制、能量、输出、闭环、杠杆这一类不进正文（各模块的完整清单在模板里）
- **只写命盘看得出来的**。不知道对方做什么工作、身边有谁，就不提；不编场合、对话和数字
- **不确定就说「多半 / 容易 / 往往」**，禁用「必 / 一定 / 肯定」。合盘另收紧（v10，2027-01-02）：这三个词一章里最多出现一次，反复会有的事直接说他怎么做——原写法下模型几乎句句照加
- **不想让正文出现的东西，不要放进 prompt**。给了再写「不要提」，模型照样会漏；也不在 prompt 里放示范段落，模型会照抄

### 各模块

| 模块 | 篇幅与形式 | 正文里的术语 | 给不给建议 |
|---|---|---|---|
| 命书 M0–M7 | 一封写给「你」的信，JSON 按字段分节，每个字段的长短由模板定 | 只写进 `evidence` 这类依据字段。例外：M0 主线可以点出十神名并马上用白话解释；讲时间时可以写「约 X 岁起的那十年（某某运）」 | M0 / M1 只讲清楚，不给建议；M2–M7 给具体做法 |
| 合盘 | 六章（2 免费 + 4 付费），每章三段、每段两到四句，全章 200–300 字 | 每章一两句提到五行，半句带过；其余术语不写 | **不给**。只讲两个人会怎样，不评对错，不替他们定关系 |
| 每日运势 | 五段 JSON，合计不超过 120 字；另有三条候选问题，合计不超过 45 字 | 完全不写 | 只在收尾提醒里给一件今天能照着做的事；不预告会发生什么 |
| 问事 | 80–140 字，1–3 个短段，第一句直接回答 | 完全不写 | **给**。要有一个具体做法，可带时间 |

（篇幅是 2027-01-02 的现役口径，英文按词数另定，以模板为准。）

**看起来互相矛盾、其实是有意区分的**：

- 合盘不教做法，问事要给做法：合盘不知道两个人是什么关系，教了就是瞎指挥；问事的用户就是来问该不该的
- 命书把术语写进 `evidence`，每日运势和问事完全不写：命书是深读，要让人查得到依据；每日是扫一眼就走
- 合盘固定三段、每段两到四句，是 2026-12-24 整份重写时有意加回来的（v9，实测见 CHANGELOG），不是旧的「每段 2–3 短句」没删干净
- 正文禁用的词（如「能量」）可以出现在章节标题和小问题里：那是单独定稿的界面文案，禁词只管 AI 写的正文。「杠杆」「循环」「运行模式」2027-01-02 已从标题里换掉，是文案取舍，不是硬规则

**验收**：文风检测器（`backend/evalkit/checks/style.py`、`backend/evalkit/chapter_style.py`）只是信号，不是门禁，用法见 `CLAUDE.md`「prompt 一致性」与「Prompt 回归守护栏」。

### 语言层级（界面文案）

2026-09-30 BP 内容评审采纳；原来 AI 正文也共用，2027-01-02 起只管界面上的固定文案，AI 正文按上面的规则。

| 层 | 例 | 目标占比 | 用在哪 |
|---|---|---|---|
| **普通语言**（主语言） | "一方的日主天然滋养另一方" / "How you run best" | ~60% | 解释句、副标题、引导句 |
| **命理术语**（专业底层） | 日主 / 伤官 / 七杀 / 相生 / 喜忌 | ~30% | 评估值、四柱标注、章名索引层；出现即配白话（点按释义） |
| **产品叙事**（少量包装） | 命书 / 钤印 / 章成点亮 | ~10% | 仅品牌位与仪式位；首次出现须有一句交代它是什么（如"命书 = 按章节生成的完整命盘解读"） |

- 比例是方向，不是机检指标
- **绝对化用语禁用于喜忌**：EN 不用 "Avoid"，用 "Less supportive"；喜忌处常驻"不是生活禁忌"释义
- 信任三条（同一组生辰同一张盘 / 规则决定、AI 润色 / 边界情况如实标注）是产品人格的锚，新文案不得与之冲突（如不得把 AI 润色写成"大师解读"）

### 禁止事项（所有 module 共享）

- 不写"必成 / 必分 / 必破财 / 必有大灾"等绝对结论；对婚姻、生死、疾病不下断言
- 不自创格局硬分类（"正官格 / 偏印格" 禁用）
- **喜忌不得自行推断或修改**——严格按后端 `favorable_elements` / `unfavorable_elements`
- **从格诚实降级**：`day_master_strength == "special_pattern"` 时不下喜忌结论，并按模板的从格条款如实告诉用户（对齐 CLAUDE.md "从格检测…LLM 诚实告知"）

### B2 触发约束（2026-08-01 决策）

- **深度解析 AI 命书不在表单提交时自动跑**——延后到用户主动点深度解析 Tab 的"生成免费解读"按钮（β 点击触发）
- **今日运势 AI 总览在表单提交后立即异步触发**——用户落地今日页时流式追加（3-5s）
- chart 排盘本身是 deterministic + instant，不阻塞 B2 流程

## Open Questions

**已拍板（参考 `命理引擎设计决策.md`）**：
1. **产品名**：KnowFate · 观命（2026-11-24 拍板，见 `docs/App改名KnowFate设计决策.md`；内部工程名仍是 QiCompass）。**已被替代**：~~保留"玄机问道"（决策 B，MVP 跑通后再决定）~~
2. **付费模型**：消耗型内购，不做订阅（2026-07-18 起，见 `MONETIZATION.md`）。命书 M0 + M1 免费、M2–M7 付费；合盘 2 章免费、4 章付费；问事送 3 次，之后按次数包。**已被替代**：~~MVP 全免费（决策 B）~~

**P0 已锁定（plan-eng-review 2026-07-10）**：
3. **Schema 演化策略**：D1 → B+C 融合（决策 3b）
4. **AI 缓存层**：D2 → 客户端 + 后端 SQLite（决策 4）
5. **喜忌 10% 从格边界**：D3 → 检测特征 + 诚实降级（决策 1b）

**P1 已锁定（plan-eng-review 后续 2026-07-10）**：
6. **神煞代码化工作量**：**2.5-3 工作日**。先写通用模板（日干查表/三合局查表）+ 对盘脚手架（1 天）→ 填数据（1-1.5 天）→ 对盘测试（0.5 天）。原估合理，不调整
7. **iOS 最低版本**：**iOS 17.2+**（Xcode `IPHONEOS_DEPLOYMENT_TARGET = 17.2`）。SwiftData `@Relationship` 在 17.0/17.1 有 crash；D1 减轻了 VersionedSchema 依赖，但 `@Relationship`（UserSnapshotLink ↔ ChartSnapshot）仍要用
8. **对盘 ground truth 数据源**：**lunar_python 测试套件（主）+ 问真八字 App 抽样 5-10 个（辅）**。库的 `test/` 目录有 22 个测试文件，`LunarTest.py` 含完整 `toFullString` 断言（自带四柱/纳音/方位/冲煞全字段答案），可信度极高

**2026-08-01 grill-me 战略 review 锁定**：
9. **视觉层不动**（**已被替代**：2026-08-26 换轨水墨孤本，见 `DESIGN.md`）：DESIGN.md "宋瓷气质，不取 CoStar 纯黑白" 决策保持。CoStar 启发只取表层 copy 腔调，不动 IA / 视觉 token / 色板
10. **CoStar 腔调 = 宜/忌传统现代化**（不是复制 CoStar；其中 AI 正文的写法**已被替代**，见 §AI Voice）：短句 actionable + 直言不绕弯 + 每段聚焦一个具体洞察。深度 + 短句 可共存（不推翻"研究型用户"画像）
11. **入口 = 今日运势**（默认 Tab）：旧"深度解析为基础"叙事改为"今日运势为视觉入口，深度解析为可选功能"
12. **B2 强制轻注册**：首次打开必须填出生信息（5 字段）→ chart 创建（deterministic, instant）→ 落地今日运势（已个性化）。**不**立刻跑深度解析 AI
13. **深度解析 Tab = β 点击触发**：用户切 Tab → chart 可见 + deterministic anchor sentence → 点"生成免费解读"按钮 → 跑免费 2 章。**不**自动跑（cost control + 显式 intent 匹配研究型用户心理）
14. **三模块统一 Medium / Medium-deep voice**（**已被替代**，见 §AI Voice）：今日页 AI 总览 50-80 字 / 深度章节 200-300 字 × 7 章 / 合盘 200-300 字 × 6 章。**砍掉旧 300-500 字 / 400-500 字 / 150-200 字**
15. **不做"再生成"按钮**：任何模块都不放。用户不能换 prompt 风格重跑同一命盘
16. **每日一问出 v1**（**已被替代**：2026-10-25 改名「问事」重新进 v1，已做进今日页，见 `MONETIZATION.md` §问事窗）：移到 v2 backlog（详见 `MONETIZATION.md` 标记 + §Next Steps 调整）
17. **Tab 结构 4 个**：今日运势 / 深度解析 / 合盘 / 我的（新增"我的"含多命盘管理 / entitlements / 设置 / 关于）
18. **Onboarding 保留现有 4 页设计**：WelcomePage（背景图 + 印章「观」+ 经文）/ StancePage / PrivacyPage / StartPage。`hasSeenOnboarding` 已实现首启动 flag

**P1/P2 未决（不阻塞开工）**：
21. **喜忌规则引擎权重**：得令/得地/得势的权重值需要标定（spike 阶段跑 50 个真实命盘）
22. **从格检测阈值**：决策 1b 的初值（专旺 ≥6/8、从格 ≥5/8）需用真实命盘验证

**已关闭的 P1/P2 项**（保留索引，不占未决编号）：
- ~~每日运势冷启动 UX~~ ✅ 已拍板（2026-08-01 grill-me 决策 #14 配套）：瞬时显示流日基本信息（流日柱/冲/黄历宜忌，0 延迟）+ AI 总览异步流式追加（3-5s）。已并入 §Module Specifications §3
- ~~CI/CD~~ ✅ 已拍板（2026-07-13）：选 **GitHub Actions**。详见 §Distribution Plan
- ~~19. 大运第一步（童限）展示~~ ✅ 已关闭（2026-08-09）：选**跳过 index=0**。后端 `backend/app/engine/luck.py` 已跳过 `ganZhi=""` 童限项，测试 `test_bazi_calculate.py` / `test_dui_pan.py` 验证；iOS `LuckPillarsTimeline.swift` 防御性二次过滤
- ~~20. lunar_python 同步库 × FastAPI async~~ ✅ 已实现：排盘调用已用 `starlette.concurrency.run_in_threadpool` 包（详见 backend 排盘代码）
- ~~23. 城市经度表数据源~~ ✅ 已关闭（2026-08-09）：选**自己整理**。`BirthFormView.swift` `CityList.cities` 50+ 个城市(中国一线/省会/重要城市 + 海外主要城市)，未引入外部 cities.json 依赖

**已清理的 doc drift**（2026-08-09 PR #12 完成）：
- ~~§Visual Design Tokens 旧黑金色板~~ ✅ 已清理，本节改为引用 `DESIGN.md` §Color
- ~~§V1 Minimum Viable Aesthetic "金底深色 + ZCOOL XiaoWei"~~ ✅ 已清理，本节改为已实现范围清单

## Success Criteria

- TestFlight 可用，三模块跑通端到端
- 排盘确定性：同一输入跑 100 次，结果完全一致（含规则快照）
- **对盘验证（双重 ground truth）**：
  - **lunar_python 测试套件**（30-50 个用例自带答案）：我们的封装输出 = 测试套件期望答案，四柱/十神/纳音/大运 100% 一致
  - **问真八字 App 抽样**（5-10 个真实命盘）：与行业标杆 100% 一致（注意 `sect=1` 默认值）
- AI 命书：喜忌只用后端给出的，无硬性格局结论，写法符合 §AI Voice（2027-01-02 更新：旧标准要求正文写出五行、十神、神煞，与现行写法相反）
- 首次使用（B2 流）到落地今日运势：瞬时层（流日柱/冲/黄历）< 1 秒，AI 总览流式完成 < 5 秒（2026-08-01 决策更新：不再测 "首次到出深度解析"，深度解析改为 β 点击触发）
- 深度解析 β 点击触发后：免费 2 章 < 15 秒（~10s AI + 渲染）

## Distribution Plan

> 2026-07-13 拍板。原 Open Question 12（CI/CD 选型）结论并入本章节，集中描述 CI + TestFlight 发布路径。操作级细节见 repo 根 `README.md`、`docs/archive-testflight.md`、`docs/testflight-seed-users.md`。

### CI/CD 选型：GitHub Actions

| 维度 | Xcode Cloud | GitHub Actions（选） |
|---|---|---|
| 与 Xcode 集成 | 原生 | 写 YAML |
| 后端 pytest | ❌ 完全管不到 | ✅ ubuntu 跑 |
| 一站式覆盖 backend + iOS | 不行 | 单 workflow 双 job |
| 计费（私有 repo） | 25 compute min/mo 免费 | Free 2000 min/mo，macOS runner 10x 计费 |

**选 GitHub Actions 的理由**：本项目有 FastAPI 后端，Xcode Cloud 无法覆盖 backend pytest；单 workflow 同时跑 backend（ubuntu）+ iOS（macos）符合双端形态。

### CI workflow（`.github/workflows/ci.yml`）

| Job | Runner | 触发 | 做什么 |
|---|---|---|---|
| `backend-test` | `ubuntu-latest`（1x 计费） | 每次 push + PR | `pip install` + `pytest -q` |
| `ios-build` | `macos-latest`（10x 计费） | `ios/**` 或 ci.yml 变更 | `xcodebuild build CODE_SIGNING_ALLOWED=NO`（编译检查，不签名） |

**前置条件（用户必须先做）**：iOS scheme 当前未 Shared（`xcshareddata/xcschemes/` 不存在）。用户必须在 Xcode → Product → Scheme → Manage Schemes 勾 Shared，并 commit `QiCompass.xcscheme` 到 repo，否则 CI `xcodebuild -scheme QiCompass` 找不到 scheme。

**省 macOS minute 策略**（私有 repo 关键，macOS runner 10x 计费）：
- 首选：repo 设为 **public**（macOS 免费、无限制）
- 私有降级：iOS job 仅在 `ios/**` 或 ci.yml 变更时跑（见 ci.yml 的 `detect-ios-changes` job，原生 bash 实现，零第三方 action）；backend 跑在 ubuntu（1x）每次都跑
- 接近上限：升级 GitHub Pro（$4/mo → 3000 min）

**CI 不做的事**：不做 signing/archive/upload（本地手动或后续 release workflow）；不跑 iOS unit test（目前无）；不自动上传 TestFlight（side project 阶段手动）。

### TestFlight 发布路径（手动 archive 主路径）

完整步骤见 `docs/archive-testflight.md`，操作流：
1. **前置**：Apple Developer Program 会员（$99/年）+ Xcode 选 Signing Team（填 `DEVELOPMENT_TEAM`，当前为空）+ Bundle ID `com.qicompass.app` 注册 + App Store Connect 创建 App
2. **递增 build number**：每次上传前 `CURRENT_PROJECT_VERSION` +1（Apple 强制），否则拒收
3. **Archive**：Xcode → Any iOS Device → Product → Archive → Distribute App → App Store Connect → Upload
4. **Processing**：Apple 服务端处理 ~15-30 min → TestFlight 标签页可见
5. **邀请 tester**：外部测试组，首次 build 需 beta review（~1 天）

### 种子用户（5 人，外部测试组）

详见 `docs/testflight-seed-users.md`。选外部测试组（非内部）：只需 email 不占 Team 席位，代价首次 build 需 beta review。反馈主推 TestFlight 内置反馈（自动带截图 + build 号 + 设备信息），SLA：单人开发 48h ack / 1 周集中回复。

### v1 不做的事（Distribution 相关）

- CI 自动 upload TestFlight（secrets 维护成本 + macOS archive 时间，side project 一周一次手动更简单）
- 内部测试组（tester 必须在 Apple Team，占席位 / 权限风险）
- TestFlight 公开邀请链接默认启用（泄露则任何人可装，默认关闭，需要时临时开）
- App Store 正式上架（TestFlight 内测验证后再说）

## Next Steps

1. ~~库选型 spike~~ ✅ 完成（lunar_python 1.4.8，所有期望字段已验证）
2. ~~plan-eng-review P0~~ ✅ 完成（2026-07-10，D1/D2/D3 三项锁定）
3. ~~plan-eng-review P1~~ ✅ 完成（2026-07-10，神煞工作量/iOS 17.2/对盘数据源三项锁定）
4. ~~后端排盘原型~~ ✅ 完成（30 用例对盘通过：库层 20 + 封装层 10）
5. ~~喜忌规则引擎~~ ✅ 完成（扶抑 + 调候 + D3 从格检测）
6. ~~神煞查表~~ ✅ 完成（《三命通会》20 个神煞）
7. ~~三模块 + 付费 + 可观测性~~ ✅ 完成（深度解析 / 合盘 / 每日运势 / M3 付费墙 / iOS 全量日志）
8. ~~CI/CD + TestFlight 基础设施~~ ✅ 完成（GitHub Actions，详见 §Distribution Plan）
9. ~~2026-08-01 grill-me 战略 review~~ ✅ 完成（详见 §Open Questions §2026-08-01 锁定段）
10. **B2 onboarding 重构**（中等）：RootTabView 改 default Tab = `.dailyFortune` + 加 `.profile`（我的）Tab + onboarding CTA 后接 BirthFormView 强制轻注册 + 表单提交后落地今日运势（不跑深度解析 AI）。代码 diff 见 `STRATEGIC_DIFF.md`
11. **深度解析 β 点击触发重构**（中等）：DeepAnalysisView / ViewModel 从 auto-generate 改为 click-to-generate（"生成免费解读"按钮），加 chart 顶部 deterministic anchor sentence
12. **三模块 prompt voice 重写**（中等；**已完成，写法后来又被替代**，见 §AI Voice）：`backend/app/ai/prompts.py` 5 个模板按 §AI Voice 规范 重写。bump `PROMPT_VERSIONS` 让老缓存自动失效。**必须用真实命盘 spike 验证**：跑 20 个盘看输出 voice 是否落地 Medium / Medium-deep，长句占比 < 20%
13. **今日页 UI Medium 重排**（小；篇幅**已被替代**，见 §AI Voice）：DailyFortuneView 重排——AI 总览压到 50-80 字 / 宜/忌升为主视觉锚点 / 12 时辰保持默认折叠。参 §Module Specifications §3
14. **合盘页 UI Medium 重排**（小；篇幅**已被替代**，见 §AI Voice）：CompatibilityView 同 Medium 节奏调整
15. **MVP 视觉打磨**（3-5 天）
16. **TestFlight 内测**（流程见 §Distribution Plan）
17. **根据真实命书质量迭代 prompt**

**2026-09-30 BP 内容评审 slice**（评审拆解 / 代码比对 / 完整方案见 `docs/BP内容评审-2026-09-30.md`）：

18. **S1 喜忌去绝对化**（小，P0，纯 iOS 文案）：EN "Avoid" → "Less supportive"、"Favorable" → "Favored"；zh 卡片"忌讳" → "忌神"；喜忌卡加"不是生活禁忌"释义行
19. **S4 命书框架 + 章名人话化**（小，P1）：目录首屏一句话交代命书；进度横幅"免费 i/N 章"（分母仍为可跑章）；8 章副标题改人话；M1 三节引导句；EN "book" → "reading"。动 `ModuleDefinitions.swift` 须跑 `check_prompt_sync.py`
20. **S3 合盘四格人话化**（小，P1）：`AssessmentCardGrid.explanations` 全量改写为两人视角结果句，解释字号 10 → 12、不截断
21. **S2 我的页重排**（小，P1）：命主块 meta 加日主 + "查看完整命盘 ›"；登录盒下移到名册后并减重
22. **S6 今日页结构化今日洞察**（中，P0，✅ 已拍板落地 2026-09-30，篇幅 90-130 字）：后端 `day_elements` / `day_signal` 确定性字段 + `daily_fortune` v4 JSON 五段 + iOS 结构化渲染 + 降级模板同构 + 加载态骨架。守护栏：`check_prompt_sync.py`
23. **S5 术语释义层**（中，P1）：`BaziTermNotes` 三语静态词表，挂四柱十神/旺衰/合盘十神点按释义，今日页十神小注并入
24. **S7 prompt 层语言比例**（**已被替代**：AI 正文改为不写术语，见 §AI Voice）：首次术语附白话，按 Prompt 回归守护栏跑 evalkit

**移到 v2 backlog**（2026-08-01 决策）：
- ~~每日一问~~（**已被替代**：2026-10-25 以「问事」重新进 v1，见 `MONETIZATION.md` §问事窗）

**预先存在的 doc drift 待清理**（不在本次 grill 范围）：
- §Visual Design Tokens + §V1 Minimum Viable Aesthetic 还是旧黑金色板，与 DESIGN.md 决策矛盾。下次视觉相关 slice 起手时清理

## V1 Minimum Viable Aesthetic

> **2026-08-09 清理**：本节原写"金底深色（不可协商）+ ZCOOL XiaoWei 显示字体"，与 `DESIGN.md` 决策的"极浅暖白 paper + Songti SC 系统衬线"**直接矛盾**。
> V1 视觉方向已锁定为"现代东方极简 · 宋瓷气质"，详见 `DESIGN.md` §现代东方极简装饰核心。
> 落地范围（已实现）：
> - 8pt 基准网格 + 圆角 4pt 克制层级 + 0.5pt hairline 分隔
> - 朱砂 / 墨青 / 黛蓝 三强调色克制使用（CTA + 当前柱 + 吉神）
> - Songti SC + PingFang SC 双字体分工（标题/八字 vs 正文）
> - Dark mode 墨夜瓷釉（Light/Dark 双值 token，PR #9 落地）
> - 淡入过渡（fadeIn / riseIn modifier，不做粒子/笔锋/烟雾）
> - 触感反馈（UIImpactFeedbackGenerator.medium 在 CTA + 错误重试）
>
> 后期迭代 backlog（v2+）：粒子、笔锋、烟雾、SVG 动画

## Future Considerations（v2+，不在 v1 数据模型里）

- 紫微斗数（独立立项）
- 流月、流年深度运势
- 账号系统 + 云端同步（合盘邀请另一半需要）
- 严谨格局引擎（基于 v1 用户反馈立项）
- 英文国际化
- 命盘导出图片分享
- 多人命盘管理（v1 已通过 UserSnapshotLink 支持，UI 进 v2）
