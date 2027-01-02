# 付费系统设计决策(MONETIZATION)

Generated on 2026-07-18, last updated 2026-11-02(一)
Status: ACCEPTED（M2a/b/c + M3a/b/c + M4 已实现并合并 main，M5 问事窗 2026-10-25 重新立项、S4b/S4c 待实施，M6 TestFlight 待沙盒验证）
关联文档: `CLAUDE.md` / `bazi-app-design-doc.md` / `命理引擎设计决策.md` / `DESIGN.md`

> **2026-11-02 更新**:免费/付费分界改为 v1 链口径(TASK-10 复核返工)——免费 = M0 主线结构 + M1 天赋能力,付费 = M2-M7;商店文案(appstore-metadata.md)同步,旧「性格底色+事业」系 bazi_deep_free 时代误记。

> **2026-11-01 更新**:上架前口径修订(TASK-03,依据 2026-10-28 拍板)——①上架区域改**全球不含中国大陆**(APP 备案要求 + 命理内容下架风险 + 后端部署在新加坡);②商店文案 zh-Hans / zh-Hant / en 三语;③优惠码 v1 改用 **Apple Offer Codes(消耗型)** 赠送测评者。App Privacy 申报口径与 `docs/archive-testflight.md` §5、app 内 `PrivacyInfo.xcprivacy` 对齐。

> **2026-10-25 更新**：问事(原「每日一问」)重新立项进 v1——今日页 S4a 问事窗 UI 已合 main,计费经逐题拍板定为**独立次数包**(15 问/$4.99)+ 装机赠 3 次终身,详见 §问事窗。2026-08-01「移出 v1」决定作废;既有两个 SKU 与 per-命盘 entitlement 结构不变;次数包走独立钱包台账,不绑 content_hash。
>
> **2026-08-01 grill-me 更新**：每日一问(原 §每日一问 + Slice M5 + 验收标准相关条目)移出 v1,进 v2 backlog。其他付费结构(深度解析 2+5 / 合盘 half-free / 消耗型 IAP per-命盘 / $17.99 / $11.99 / 后端 entitlement 校验)**全部保持不变**。三模块 voice 改 Medium / Medium-deep 短句节奏（今日运势=Medium 50-80 字 / 深度解析=Medium-deep 200-300 字×7 章 / 合盘=Medium 200-300 字×6 章，详见 `bazi-app-design-doc.md` §AI Voice 规范），不影响付费结构。
>
> **2026-08-15 晚间更新**：应产品要求按传统命书框架重构付费章节,9 章→8 章——命盘/日元/五行/格局倾向/事业与财富/婚姻感情/学习成长/身体健康。原 v1 叙事三章拆并进命盘(主线结构)、事业与财富(系统模式+晚运)、婚姻感情(六亲)、学习成长(天赋+高低配);格局章按「格局倾向」模糊叙事红线执行(禁硬分类)。`bazi_deep_paid` prompt_version 4→5。免费 2 章(性格底色+事业方向)不变;v1 链 M0-M7 不动;五阶段叙事结构转由 promo 宣传加长版承载。
>
> **2026-08-15 更新**：深度解析付费再加 3 章——「天赋能力 / 高配版与低配版 / 人生系统模式」（v1 链 M1/M2/M3 结构叙事的 200-300 字精华版，完整 1500-2500 字版仍归 v1 链独占），付费 6 章→9 章，总 11 章（2 免费 + 9 付费）。`bazi_deep_paid` prompt_version 3→4。付费结构（消耗型 IAP / 价格 / entitlement 校验）不变。
>
> **2026-08-14 更新**：深度解析付费新增第一章「十神结构与命局主线」（承接 v1 设计文档 M0 叙事），付费 5 章→6 章，总 8 章（2 免费 + 6 付费）。`bazi_deep_paid` prompt_version 2→3。付费结构（消耗型 IAP / 价格 / entitlement 校验）不变。

## 设计哲学

跟 `DESIGN.md` 的 "专业不忽悠,不像算命软件" 完全对齐。付费模式必须:

- **诚实**:免费章节也是真 AI 内容(不是占位/缩水版),用户买之前能感知"AI 真有料"
- **可预期**:用户买之前明确知道能看什么章节,不靠模糊宣传
- **不连续付费骚扰**:**消耗型 IAP**,每次新命盘单独购买,不做订阅/月费/自动续费
- **越狱不可白嫖**:**后端 entitlement 校验**,iOS 绕过 UI 也拿不到付费内容(后端不返回)
- **价格诚实**:$18 单价对应"深度、定制、不水"的承诺,不做低价走量套路

## 决策汇总(已锁定 2026-07-18)

| 决策点 | 选择 | 理由 |
|---|---|---|
| Entitlement 模型 | **消耗型 IAP per-命盘** | 严格按 `content_hash` 绑定;付费后修改出生信息,购买可以**改绑一次**到新盘(2026-12-13 拍板,见 §修改出生信息),不再要求重新购买。2026-07-18 的「修改生辰要重新购买」被这次拍板取代 |
| 深度解析免费章节 | **主线结构 + 天赋能力(M0+M1,2 章)** | v1 链口径(2026-11-02 修正,旧「性格底色+事业」为 bazi_deep_free 时代误记);用户能从免费内容感知"AI 真有料"才肯买 |
| 深度解析付费章节 | **高配 vs 低配 / 系统模式 / 健康续航 / 财富结构 / 结构动力学 / 落地手册(M2-M7,6 模块,v1 链)** | v1 链口径(2026-11-02 修正,旧「命书框架 8 章」为 bazi_deep_free 时代误记);格局叙事按「模糊叙事」红线处理 |
| 合盘付费形态 | **跟深度解析同形态(半免费)** | UX 一致,降低实现复杂度 |
| 问事(原每日一问) | **独立次数包 15 问/$4.99 + 装机赠 3 次终身** — 2026-10-25 重新立项进 v1(见 §问事窗) | 今日页 S4a 问事窗 UI 已落地;habit 型轻付费,次数包锚点为命书价 28%;原 2026-08-01「移出 v1」决定作废 |
| 定价基准 | **深度解析 $17.99 / 合盘 $12.99(USD)** | 高端定位,跟 `DESIGN.md` 的"克制、专业"对齐;合盘内容更少所以更便宜。合盘 2027-01-02 按 App Store Connect 实配由 $11.99 改记为 $12.99(见下方商品 SKU 列表的变更记录) |
| 上架区域 | **全球不含中国大陆,苹果 Price Tier 自动换算(基准 $17.99/$12.99/$4.99)** | 不含大陆 = APP 备案要求 + 命理内容下架风险 + 后端在新加坡(2026-10-28 拍板);苹果自动按 Tier 处理汇率,商店文案 zh-Hans / zh-Hant / en 三语 |
| 后端校验 | **接 App Store Server API + 退款 webhook** | 越狱不可白嫖,收入保护优先;v1 用户量虽小但此基础设施一次建好,v2 复用 |

## 商品 SKU 列表

| product_id | 类型 | 基准价 | 苹果 Tier(估) | 备注 |
|---|---|---|---|---|
| `com.qicompass.deep_analysis.single` | Consumable | $17.99 | Tier 60 | 单次深度解析解锁,绑定到一个 `content_hash` |
| `com.qicompass.compatibility.single` | Consumable | $12.99 | ASC 价格点 | 单次合盘解锁,绑定到一个 `compatibility_hash`;2027-01-02 前文档记 $11.99 / Tier 35,实际在 App Store Connect 配的是 $12.99 |
| `com.qicompass.daily_ask.pack15` | Consumable | $4.99 | Tier 15 | 问事 15 问次数包,2026-10-25 新增;**全局钱包,不绑 content_hash**(见 §问事窗) |

**苹果 Price Tier 自动换算**(苹果按 Tier 算,开发者不逐市场设):
- 美区:$17.99 / $12.99 / $4.99
- 中国区:¥128 / ¥88 / ¥38(估,苹果按 Tier 自动算)
- 日区:¥2,400 / ¥1,800 / ¥750(估)
- 欧区:€18.99 / €12.99 / €5.99(估)

具体 Tier 编号以 App Store Connect 实际配置为准。

**定价变更记录**:2027-01-02(提审前核对)——合盘 `com.qicompass.compatibility.single` 基准价按 App Store Connect 实配更新为 **$12.99**(原定 $11.99);深度 $17.99、问事 15 问 $4.99 不变。App 内付费墙加载中 / 加载失败时的兜底价(`PaywallViewModel.fallbackPrice`)同日由人民币估价 `¥128` / `¥88` 改为美元基准价 `$17.99` / `$12.99`(v1 不上中国大陆;问事包本就是 `$4.99`),本地测试配置 `Products.storekit` 的合盘价同步为 12.99——**以后改基准价,这两处要一起改**;`Localizable.xcstrings` 不含价格。上表中国区 / 日区 / 欧区三行的合盘估价仍是 $11.99 口径,未按 ASC 实配重估。`docs/adr/0013-*` 与早期 plan 文档里的 $11.99 是当时的决策记录,不改写。

## 免费 / 付费内容分界

### 深度解析(v1 链 8 模块 → 2 免费 + 6 付费)

**免费模块**(`ModuleID.isFree`,无 entitlement 也能看):
1. **M0 · 人生主线** — 你的盘是什么类型
2. **M1 · 天赋本事** — 天生就会的 · 后天练出的 · 为自保养成、长期在消耗你的

**付费模块**(需 entitlement,`m2`~`m7`):
3. **M2 · 高配 vs 低配** — 如有神助和倒霉透顶，差的不是运气
4. **M3 · 使用说明** — 最佳运行条件 · 容易失灵的时候 · 适合你的节奏
5. **M4 · 精力曲线** — 精力的起落规律，和最有效的恢复方式
6. **M5 · 生财之道** — 适合你的赚钱方式，攒什么家底替你挣钱
7. **M6 · 升级路线** — 能量怎么转、能量在哪儿使用最值得、往上走卡在哪、分几步走
8. **M7 · 落地手册** — 最值得押注的一件事,和接下来 90 天的行动

> 2026-11-02 修正(TASK-10):原「10 章 / 性格底色+事业免费」是 bazi_deep_free
> 时代口径,与 v1 链实际不符;现以 `Models/ModuleDefinitions.swift` 为事实源
> (章节名与一句话描述逐字取自该文件)。

### 每日运势

**解读本体 v1 全免费,无付费触点**(2026-09-07 拍板)。原「历史回看解锁」(2026-08-30,
免费 7 天 / 任意购买解锁全部)随底部日期带整体拔除——今日 tab 定位是留存/习惯
钩子,付费转化主战场在深度解析与合盘。

**2026-10-25 增补**:今日页新增**问事窗**付费触点(独立次数包,见 §问事窗)——
解读五段本体仍全免费,今日 tab 留存定位不变;问事属 habit 型轻付费,价格锚点
明显低于命书,不与解读冲突。

### 合盘(M4 已拆分,2026-08-14 五行共振改造)

跟深度解析同形态:
- **免费**:基础相处模式 + 互补/冲突总览
- **付费**:五行共振 / 合作事业 / 财运合拍 / 流年同步
  (第一章原「爱情深度」,2026-08-14 决策替换为「五行共振」——合盘定位升级为
  「两人磁场是否合拍」单轨叙事,详见 `docs/合盘五行共振章节决策.md`)

## Entitlement 数据模型

### 客户端 SwiftData

```swift
@Model final class Entitlement {
    @Attribute(.unique) var transactionId: String      // Apple JWS transactionId
    var productId: String       // "com.qicompass.deep_analysis.single" / ".compatibility.single"
    var contentHash: String     // 绑定到具体命盘(content_hash 或 compatibility_hash)
    var module: String          // "bazi_deep" / "compatibility"
    var userLocalId: String     // 客户端生成的 UUID(未登录购买兜底;登录后跟 userId 共存,留作历史溯源)
    var userId: String?         // 后端 qicompass_user.id(Slice 3 加,登录后写入;老数据为 nil)
    var purchasedAt: Date       // 后端写入 entitlement 表的时间
    var originalPurchaseDate: Date  // Apple 返回的原始购买时间
    var isActive: Bool          // 退款/撤销后置 false
}
```

### 后端 SQLite

```sql
CREATE TABLE entitlement (
    transaction_id         TEXT PRIMARY KEY,    -- Apple JWS transactionId
    product_id             TEXT NOT NULL,
    content_hash           TEXT NOT NULL,       -- 绑定到命盘
    module                 TEXT NOT NULL,       -- "bazi_deep" / "compatibility"
    user_local_id          TEXT NOT NULL,       -- 客户端 UUID(未登录兜底,登录后跟 user_id 共存)
    user_id                TEXT,                -- 后端 qicompass_user.id(登录后填,可空=老数据)
    purchased_at           TEXT NOT NULL,       -- ISO 8601 UTC(后端写)
    original_purchase_date TEXT NOT NULL,       -- Apple 原始购买时间
    is_active              INTEGER NOT NULL DEFAULT 1,
    refunded_at            TEXT,                -- 退款 webhook 写入
    revoked_at             TEXT                 -- 家庭共享撤销写
);
CREATE INDEX idx_entitlement_lookup ON entitlement(content_hash, module, is_active);
CREATE INDEX idx_entitlement_user ON entitlement(user_local_id, is_active);
```

## 购买 + 校验流程

### iOS → 后端 Redeem

```
1. iOS StoreKit 2: Product.purchase()
2. Apple 完成交易,返回 VerificationResult<Transaction>(StoreKit 2 本地校验 JWS 签名)
3. iOS POST /api/entitlement/redeem
     {
       transaction_id: "...',
       product_id: "com.qicompass.deep_analysis.single",
       content_hash: "...",
       module: "bazi_deep",
       user_local_id: "<client UUID>"
     }
4. 后端调 Apple App Store Server API getTransactionInfo(transaction_id):
     - 验证 Apple JWT 签名有效(用苹果官方库)
     - 检查 productId 匹配请求
     - 检查 transaction 未被退款(statusField)
5. 后端 INSERT entitlement 表
6. 后端返回 { entitled: true, purchased_at, original_purchase_date }
7. iOS 调 Transaction.finish() 完成交易
8. iOS SwiftData 本地存 Entitlement 记录
```

### 后端付费接口拦截(`/api/interpret`)

新增 entitlement 中间件,**按 module + 章节范围**:

| 请求 | entitlement 要求 |
|---|---|
| `module=bazi_deep`,prompt=`bazi_deep_free` | **无要求**,返回免费 2 章 |
| `module=bazi_deep`,prompt=`bazi_deep_paid` | **要求 entitlement active**,返回付费 8 章(命书框架) |
| `module=compatibility`,prompt=`compatibility_free` | **无要求**,返回免费章节 |
| `module=compatibility`,prompt=`compatibility_paid` | **要求 entitlement active**,返回付费章节 |

**实现关键**:
- 现在的 `bazi_deep` prompt 拆成 `bazi_deep_free`(2 章)+ `bazi_deep_paid`(8 章命书框架,2026-08-15 晚重构)
- 客户端调 `/api/interpret` 时传 `module=bazi_deep_free` 或 `bazi_deep_paid`,后端根据 module 检查 entitlement
- 缓存键 `(content_hash, module, ...)` 自动分开两份,不会污染

**越狱保护**:
- iOS 越 UI 绕过锁标 → 调 `/api/interpret bazi_deep_paid` → 后端检查 entitlement → 无 entitlement → 403
- 即使有人 reverse engineer iOS binary,也拿不到付费内容(prompt_hash + 后端 cache 拆分 + entitlement 三重保护)

### 退款 webhook

```
1. Apple App Store Server Notifications V2 → POST /api/webhooks/appstore
2. 后端解析 JWS,验证签名(用苹果官方库)
3. 通知类型:
   REFUND       → entitlement.is_active=0, refunded_at=now
   REVOKE       → entitlement.is_active=0, revoked_at=now
   (DID_RENEW / SUBSCRIBED 等订阅事件本场景不触发,消耗型)
4. 用户下次调付费接口会拿到 403(因为 is_active=0)
```

## 修改出生信息:购买改绑(2026-12-13 拍板,TASK-32)

取代 2026-07-18 的「修改生辰触发重购」:付费后改正出生信息,**已购内容可以跟着转到新盘**,不再要求重新购买。

**命盘的识别(hash v3,TASK-40.1,2026-12-17;v2 见 TASK-32.3 / D1)**

- 时辰已知的盘:`content_hash = sha256(出生的墙钟时间(精确到分钟) + 出生地 IANA 时区名 + 出生时刻的 UTC 偏移(秒) + 性别 + 经度(6 位小数) + 子时规则)`;时辰未知的盘:日期 + 半夜标记 + 柱歧义标记 + 时区名 + 偏移 + 性别 + 经度 + 子时规则
- 一个 hash 只对应一张盘(含「当前时柱」:它按出生地时区换算,只改时区名、偏移不变也算新盘,走改绑)。时辰已知的盘,出生时间的秒必须为 0(否则 422);地名、纬度这类不参与排盘的字段不进 hash;时区名不做别名归一(`Asia/Calcutta` 与 `Asia/Kolkata` 算两张盘)
- 偏移由服务端按出生地时区解析,随排盘响应(`utc_offset_seconds`)返回;之后带出生信息的请求原样回传——同一张盘的 hash 不随 tzdata 修订而变。iOS 只回传,不自己算

**入口**

- 「我的」页「修改出生信息」(有当前盘时显示):预填存档的出生信息,改完重新排盘
- 合盘名单里修改对方:旧对方的盘已解析过、且「自己 + 旧对方」上有合盘购买时,同样走这条流程
- **「看别人的盘」不是更正,不转移购买**(TASK-49,2026-12-31):「我的」页另一个入口,只换正在看的盘——排盘存档但不建 `UserSnapshotLink`、命书留在用户自己的盘上。想看别人的命书要在那张盘上单独买(付费墙写明「这是妈妈的命书,和你自己那份分开购买」;「已购」每笔深度解析标明属于哪张盘)。一笔购买最多看两张盘的规则没变
- 看别人时走「修改出生信息」= 更正那个人的盘:同样按下面的流程走(别人的盘买过命书也转一次),只是不建 link、不动合盘名单、不上报云端

**流程**

1. 按新的出生信息排盘(首次排盘不带偏移,按出生地时区解析)
2. 新 hash 与旧 hash 相同(只改了地名之类)→ 存档更新,结束
3. 不同 → 收集受影响的购买:旧盘上的深度解析购买 + 「自己 = 旧盘」的每个合盘快照上的合盘购买;每个 (module, hash) 只取最近一笔有效购买。登录用户先从服务端刷新权益列表
4. 预检(`POST /api/entitlement/rebind`,`dry_run=true`)→ 确认框逐项写明去向
5. 确认 → 提交改绑(`dry_run=false`):只提交确认框里可转的项,不可转的留在原处;服务端对**提交的这一批全有或全无**——预检之后状态又变(并发改绑 / 刚退款)才整批不写、409,客户端重新预检刷新确认框 → 本机权益记录改到新盘 → 新盘替换旧盘

**规则**

- **每笔购买只能改绑一次**;转错了可以改回这笔购买**最初绑定**的出生信息,限一次;改回后整笔冻结,不能再转到任何盘(包括刚才那张)。一笔购买最多看过两张盘
- 已退款 / 吊销的购买不能转
- 身份核对与兑换接口同口径:登录用户按账号或本机安装 ID 任一命中,匿名用户只按本机安装 ID
- **旧解读删除**:改绑视为「更正出生信息」——确认后,旧出生信息下已生成的解读(章节 / 每日运势 / 以旧盘为己方的合盘)在本机删除,云端记一条替换记录让旧盘下云;旧快照在本机保留为未关联状态。这也堵住了「买一次,先看自己的,再改成别人的」
- **例外:问事次数包不绑 content_hash**——改出生信息 / 换盘 / 删盘均不影响问事余额(全局钱包,见 §问事窗)

**无法转移的情形**(确认框逐项写明;这些购买留在原处,新盘需要重新购买)

- 已经转移过一次(`already_rebound`)
- 已退款 / 撤销 / 不属于本人(`not_available`)
- 新盘上同一模块已有别的有效购买(`target_entitled`——新盘本就有权益,不需要转)
- **新盘时辰未知**(含日柱歧义):后端不接受时辰未知的盘做改绑目标,客户端不发请求
- 合盘:对方的存档不在本机(重建不出对方的出生信息),或对方时辰未知

**半途中断**:改绑请求发出之前,客户端把这次修改落一条待完成记录;本机替换完成后删除。App 在两步之间被杀,下次启动重新排盘、以同一目标重放改绑(服务端对同一目标幂等),然后完成替换。

## 问事窗(今日页 · 滚到底滑出) — **v1 立项(2026-10-25 拍板)**

> **状态变更**：原「每日一问」2026-08-01 移出 v1 进 backlog;今日页 S1-S4a 改版
> (2026-10-24~25)落地问事窗 UI 后,2026-10-25 经逐题拍板**重新立项进 v1**,口径全部
> 重定。原 v2 backlog 设计(每天 1 次 / 共用 `DailyReadCounter` 10 次池 /
> `POST /api/daily_question`)整体作废,见 git 历史。

### 产品口径

| 决策点 | 口径 |
|---|---|
| 计费形态 | **独立次数包**(新消耗型 SKU `daily_ask.pack15`,15 问/$4.99),与命书解耦;不挂命书、不做订阅 |
| 免费试用 | **装机即领 3 次,终身**——匿名=注册(2026-09-27 匿名购买落地后身份已拉平),锚 `user_local_id`,不区分登录态 |
| 钱包属性 | **全局**:不绑盘、不绑日、永不过期;匿名可买(沿用匿名购买链路,可后绑) |
| 扣费粒度 | **每条用户消息 1 次**(候选点选直发同价);开场白/候选列表/AI 回答/`follow_up_suggestions` 不扣 |
| 重复问 | **照常扣 + AI 接住**:同用户同盘同日重问同题不免费重放——prompt 带重复语境重新作答并主动追问(「还在犹豫说明心里有事」),把重复变成往深聊的入口;纯重放(不烧 LLM,如回看历史)免费;跨用户同盘同题罕见命中免费秒回 |
| 发散引导 | AI 每次作答末尾带 1-3 条「接着问」候选(`follow_up_suggestions` 字段,随作答返回;与今日解读返回的 `ask_suggestions` 入口候选(盘+日期维度)是两个字段,iOS 渲染可点 chip)——问事的价值在对话里,不在单条答案里 |

### 技术口径

| 决策点 | 口径 |
|---|---|
| 扣减时机 | 服务端**预扣 + 失败自动退**(对齐 2026-10-08 分类退纪律);用户体感=成功才算一次 |
| 钱包模型 | **不复用 per-命盘 entitlement 行**(次数包不绑 content_hash)——新 `ask_credits` 台账:redeem +15、ask -1;Apple 验证/redeem 流程复用现有链路;退款 webhook 扣回(下限 0) |
| 防刷 | **IP 限铸造,不限调用**:每 IP 每日最多 20-30 个**新试用身份**铸造;已存身份的调用不占 IP 名额(公共网络真实用户互不挤占,2026-10-25 拍板改此口径);另设每 IP 300 次/日纯防脚本硬上限(正常用户不可达) |
| 设备指纹 | **DeviceCheck v1 集成**(苹果系统 API,跨重装 2 比特,卸载重装不重置)——重装不再重发试用,2026-10-25 拍板 v1 就加 |
| 盘身核验 | 2026-12-04(D4 B1 S4)起:请求体带**出生信息**(`birth`,与 `/api/bazi/calculate` 同一 schema)+ `target_date`,服务端重算命盘并核对 `content_hash`(不等 → 422),盘面上下文由服务端用 `daily_fortune` 同一份组装器产出——不再有 context_token;今日解读正文仍是客户端回传(指纹进缓存键) |
| 缓存 | 键 = 盘 + 日期 + 问题哈希 + 对话上下文指纹;命中即免费秒回(对齐全仓「缓存命中不计」);同用户重复问走「重复语境重生成」分支(真烧 LLM 故扣费),不走重放 |
| 模板/护栏 | 新 prompt 模板 `daily_ask`(zh/zh-hant/en 三语同步创建);新 SKU 双端登记走 `tools/check_sku_sync.py`;模板变更走 `check_prompt_sync` + evalkit 全套护栏 |

### 实施顺序(2026-10-25)

1. **S4a UI 已合 main**(`52b74a5`:滚到底滑出问事框 + 整页聊天 sheet + 候选点选直发;作答暂为 `ServicePendingAskAnswerer` 诚实占位)
2. **S4b 后端**:`POST /api/bazi/daily-ask`(验签→DeviceCheck/限铸→钱包配额→缓存→LLM→扣费,与 `/api/bazi/daily-fortune` 同前缀同 kebab-case 惯例)+ `ask_credits` 台账 + `daily_ask` 三语模板
3. **S4c iOS**:次数包 SKU 接入 PurchaseManager/Paywall + 作答链路替换占位 + `follow_up_suggestions` chip + 试用/余额展示与付费错误码→paywall

## 实施路径(分 Slice)

| Slice | 内容 | 工作量估 | 依赖 |
|---|---|---|---|
| **M1** | 本 doc 用户 review 通过 | - | - |
| **M2** | 后端:entitlement 表 + `/api/entitlement/redeem` + App Store Server API 集成 + 退款 webhook + prompt 拆分(`bazi_deep_free` / `_paid`) | 大 | M1 |
| **M3** | iOS:StoreKit 2 + PurchaseManager + 购买 UI + 锁标 + 付费章节展开 UI + Entitlement SwiftData model | 中 | M2 |
| **M4** | 合盘付费(M2/M3 复制粘贴 + 价格档 + 合盘 prompt 拆分) | 中 | M3 |
| **M5** | 问事窗:S4a UI 已合 main;S4b 后端(端点/钱包/防刷/模板)+ S4c iOS(购买链)待做——2026-10-25 重新立项,详见 §问事窗 | 大 | M2-M4(redeem/退款/StoreKit 基建复用) |
| **M6** | App Store Connect 配置三个 Consumable(含 `daily_ask.pack15`)+ TestFlight 沙盒账号验证购买/退款流程 | 小 | M2-M4 |

### 新依赖待用户同意

按 `~/.claude/CLAUDE.md` "不擅自加依赖"原则,以下新依赖在 M2/M5 实施前需用户单独确认:

| 依赖 | 引入理由 | 替代方案 | 不引入的代价 |
|---|---|---|---|
| **Python: `app-store-server-library`** | 苹果官方 SDK,封装 App Store Server API 的 JWT 签名 + JWS 验证 + transaction 查询 | 自己用 `httpx` + `cryptography` 手写 JWT 签名 + ECDSA P-256 验证(数百行) | 手写 crypto 错误风险高,且苹果升级 API 时要自己跟 |
| **iOS: StoreKit 2** | 苹果系统自带,Swift 原生 API | — | 不引入 = 不能做 IAP |
| **iOS: DeviceCheck** | 苹果系统自带,问事试用防卸载重装重刷(跨重装 2 比特;2026-10-25 拍板 v1 集成,同意已给) | 自建设备指纹(无法跨重装,防不住);或只靠 IP 限铸兜底 | 不引入 = 卸载重装可重刷 3 次试用 |
| **iOS: SwiftData** | 项目已用,无新依赖 | — | — |

## 不做(v1 范围外,延后到 v2)

- **订阅制**(月 / 年 / 终身买断)— v1 只做消耗型
- **家庭共享** — 苹果自动支持家庭共享消耗型 IAP,但 v1 不主动配置(`IS_FAMILY_SHAREABLE = false`)
- ~~**跨设备 entitlement 同步** — v1 无账号系统~~ **已实现(Slice 1-6)**:v1.5 接 Sign in with Apple
  + entitlement.user_id 字段 + /api/entitlement/list 批量同步 + 登录时 backfill + PurchaseManager
  传 appAccountToken(qicompass_user.id)。换设备 / 重装 / 退登回登场景全部 work:登录触发
  onSignedIn 链式 syncManager.pull → entitlementStore.synchronizeFromBackend → syncManager.push
- **优惠码(App Offer Codes)** — v1 用**消耗型**赠送测评者(2026-10-28 拍板);推广活动 — v2
- **礼物卡 / 赠送** — v2
- **苹果促销代码** — 免费 App 下载兑换码,与上面的优惠码(Offer Codes)是两种东西;App 本体免费下载 + IAP 付费,v1 用不上,不主动发
- **企业批量授权** — v2 B2B

## 风险 + 取舍

| 风险 | 缓解 |
|---|---|
| App Store Server API 集成复杂(签名/JWT/证书) | 用苹果官方 `app-store-server-library`,签名封装好;M2 实施时另立 spike |
| $18 单价高 → 转化率低 | 免费章节质量必须够好(M0 主线结构 + M1 天赋能力是"硬菜"不是"前菜"),让用户"看完想买"。监控转化率,必要时调整免费/付费分界 |
| 越狱破解(即使后端校验也有路径,例如有人共享 transactionId) | v1 用户量小,风险低;后端可加 transactionId → user_local_id 绑定校验(同一 transactionId 不能换 user) |
| 用户改出生信息后失去付费内容不爽 | 购买可改绑一次(确认框逐项写明去向);转错可改回最初那张盘一次。代价:旧出生信息下已生成的解读按拍板删除,不再保留 |
| 苹果抽成 30% | $18 → 苹果 $5.4,你拿 $12.6;小开发者 < $1M/年营收抽成 15%(苹果 Small Business Program),前期能省一半 |
| 中国大陆 App Store 命理类审核严格 | 文案避免"算命 / 预测绝对",用"倾向 / 参考 / 命局呈现";加"玄学娱乐,理性参考"免责声明 |
| 苹果 Price Tier 自动换算的 ¥128 在中国偏高 | 接受,跟"高端定位"一致;若转化率低,后续单独配 China region 价格档(苹果允许逐市场覆盖) |

## Open Questions(后续 review 可能调整)

- **免费试用期?** 目前不需要(免费章节已经是常驻免费,等于"永久试用 2 章")
- **邀请好友送 1 次深度解析?** v2 推广功能,需要后端 referral 表 + 苹果 Promotion Codes 配合
- **深度解析包月不限次?** 跟"消耗型 IAP per-命盘"冲突,不做。如果用户反馈强烈,v2 加订阅
- **跨模块打包**(深度解析 + 合盘 bundle)? v2,需要新 product_id
- **订阅用户专享高级功能**(如流年同步全年)? v2

## 验收标准(M6 TestFlight 完成)

- [ ] 沙盒账号能完成深度解析购买流程(SKpayment → redeem → entitlement 入表 → 付费章节解锁)
- [ ] 沙盒账号能完成合盘购买流程
- [ ] 修改出生信息 → content_hash 变 → 确认框 → 购买改绑到新盘,付费章节在新盘解锁,旧出生信息下的解读删除;改回原来的出生信息 → 确认框提示「可以改回」→ 原盘解锁;再改一次 → 确认框提示不能再转(新盘需重新购买)
- [ ] 沙盒模拟退款 → 后端 webhook 收到 → entitlement `is_active=0` → 付费章节 403
- [ ] 越狱设备(或调试模式跳过 StoreKit)直接调 `/api/interpret bazi_deep_paid` → 403
- [ ] 问事:沙盒购买 15 问包 → `ask_credits` +15 → 逐条扣减 → 余额尽返回付费错误码 → iOS 弹次数包 paywall
- [ ] 问事:装机 3 次试用用尽 → 弹次数包 paywall;卸载重装(DeviceCheck 命中)不再重发试用;同一 IP 铸新试用超限被限铸闸拦截
- [ ] 问事:作答失败自动退次数;同用户重复问同题扣 1 次且 AI 带重复语境作答并追问;跨用户同盘同题命中缓存免费秒回;每次作答带 `follow_up_suggestions` 候选
- [ ] App Store Connect 三个 product 配置正确,在 TestFlight build 上可见可购
- [ ] **M6 配 ASC 时 product_id 与 `ios/QiCompass/QiCompass/Products.storekit` 1:1 校对**(product_id / displayPrice / type=Consumable 三字段对齐,防止 .storekit 与 ASC 漂移)
