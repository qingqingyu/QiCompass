# 内购商品文案（三语，v0.3，2027-01-02）

> 字数上限（App Store Connect）：显示名称 2–30 字符，描述 ≤45 字符，审核备注 ≤4000 字符。下面每条后面括号里是实际字数。
> 三个商品都是**消耗型**，没有订阅。商品 ID 与基准价以 `MONETIZATION.md` 为准，**ID 一个字都不能改**。
> v0.2 改动：补问事次数包，补繁体和英文；章节名按 App 现行目录重写（v0.1 的「十神结构、财运、爱情、健康、六亲、晚年」「爱情深度」都已不存在）。
> v0.3 改动：合盘基准价按 App Store Connect 实配由 $11.99 改为 $12.99（文案不变，定价依据见 `MONETIZATION.md` §商品 SKU 列表的变更记录）。
> 改章节名或章数时，这里要一起改。

## 1. 深度命书

- 商品 ID：`com.qicompass.deep_analysis.single`
- 参考名称（只在后台显示）：`Deep Analysis Single`
- 基准价：$17.99

| 语言 | 显示名称 | 描述 |
|---|---|---|
| 简体 | `深度命书 · 余下六章` | `解锁一份命盘的第三至第八章，含精力、财富与行动手册。一次买断，不过期。` |
| 繁體 | `深度命書 · 餘下六章` | `解鎖一份命盤的第三至第八章，含精力、財富與行動手冊。一次買斷，不過期。` |
| English | `Full Reading: 6 More Chapters` | `Unlocks chapters 3–8 for one birth chart.` |

审核备注：

```
Consumable. One purchase unlocks chapters 3–8 of the reading for one birth chart. It is a one-time purchase, does not expire, and is not a subscription. It is consumable because a user can buy it again for a different birth chart.
Where to find it: create a chart, open the Chart tab, tap any locked chapter (chapter 3 or later). The purchase screen opens. "Restore purchases" is on the same screen.
```

## 2. 合盘

- 商品 ID：`com.qicompass.compatibility.single`
- 参考名称：`Compatibility Single`
- 基准价：$12.99（2027-01-02 按 App Store Connect 实配，见上方 v0.3 改动）

| 语言 | 显示名称 | 描述 |
|---|---|---|
| 简体 | `合盘解读 · 余下四章` | `解锁一对关系的后四章：五行共振、合作事业、财运合拍、流年同步。一次买断。` |
| 繁體 | `合盤解讀 · 餘下四章` | `解鎖一對關係的後四章：五行共振、合作事業、財運合拍、流年同步。一次買斷。` |
| English | `Compatibility: 4 More Chapters` | `Unlocks 4 more chapters for one pair.` |

审核备注：

```
Consumable. One purchase unlocks the four remaining compatibility chapters for one pair of charts. It is a one-time purchase, does not expire, and is not a subscription. It is consumable because a user can buy it again for a different pair.
Where to find it: create a chart, open the Match tab, tap "Add partner" and enter a second birth (the birth hour is required). Read the two free chapters, then unlock the rest. "Restore purchases" is on the same screen.
```

## 3. 问事次数包

- 商品 ID：`com.qicompass.daily_ask.pack15`
- 参考名称：`Daily Ask Pack 15`
- 基准价：$4.99

| 语言 | 显示名称 | 描述 |
|---|---|---|
| 简体 | `问事次数包 · 15 问` | `可提问 15 次，每发一条消息用一次。不过期，不限命盘。` |
| 繁體 | `問事次數包 · 15 問` | `可提問 15 次，每發一則訊息用一次。不過期，不限命盤。` |
| English | `Ask Pack: 15 Questions` | `15 questions, one per message. Never expire.` |

审核备注：

```
Consumable. Adds 15 questions to the Ask feature on the Today tab. Each message sent uses one question. Questions never expire. New installs include 3 free questions in total.
Where to find it: open the Today tab, open Ask, and use the 3 free questions. The "+15 questions" button then appears.
```

## 每个商品还要做的（后台操作）

- [ ] 上传一张**审核截图**（只给审核员看，拍对应的付费墙即可；三个商品各一张）
- [ ] 定价填基准价，其他地区由苹果自动换算；提交前看一眼台币、港币、新币显示价
- [ ] 销售地区去掉中国大陆，与 App 本体一致
- [ ] 首次提交时，在 App 版本页把三个商品**一起勾选送审**；漏勾的话商品不会跟着版本过审，上架后买不了
