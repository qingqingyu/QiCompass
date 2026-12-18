# App Review 备注草稿(v0.1,2026-12-18)

> 用途:App Store Connect →「App 审核信息 → 备注」。审核员读英文,正文用英文;中文对照供拍板。
> 目的:①让审核员 5 分钟内走通免费 + 付费流程(2.1);②主动回应 4.3(b)「算命类饱和」——说清楚与同类 App 的区别;③说明第三方 AI 数据共享的授权位置(5.1.2(i))。
> 提交前要填:测试出生信息确认能出盘(TestFlight 生产后端实测);沙盒测试账号无需提供(消耗型 IAP 审核员用自己的沙盒账号)。
> 字数上限 4000 字符。

---

## English(粘贴用)

KnowFate is a reference tool for BaZi (Four Pillars), a traditional Chinese framework for describing personality and life rhythms. It is presented as cultural self-reflection, not fortune-telling: the app makes no predictions and states "For entertainment purposes only" on every purchase screen.

How KnowFate differs from other astrology apps
- Deterministic chart engine: the chart is calculated on our server with a fixed, versioned rule set. The same birth data always produces the same chart and the same favorable/unfavorable element analysis.
- AI only writes, never decides: all structural judgments (element balance, favorable elements, special patterns) come from the rule engine. The AI model only turns those fixed results into readable prose, and an output filter blocks absolute claims ("destined to", "guaranteed").
- Honest about edge cases: when the chart falls outside what the rules can judge, or the birth hour is unknown, the app says so instead of guessing.
- Fully localized in Simplified Chinese, Traditional Chinese and English.

How to test (no login required)
1. Launch the app and enter a sample birth: 15 March 1990, 10:30, Taipei, Female. Tick the data-sharing consent box and confirm.
2. Chart tab: the first two chapters (Main Structure, Talents) are free and generate in about 10–60 seconds.
3. Tap a locked chapter → paywall → "Unlock" (consumable IAP, one-time purchase, no subscription). "Restore Purchases" is on the same screen.
4. Today tab: a daily reading; the Ask box offers a few free questions per day, then a consumable question pack.
5. Compatibility tab: add a second birth to see a free compatibility card; the full reading is a separate consumable IAP.

Account
- Sign in with Apple / Google is optional and only used to sync charts and purchases across devices.
- Account deletion: Me → Settings → Delete Account (shown when signed in).

Privacy and third-party AI
- Before the first chart, the user must tick a consent box. The linked "Privacy details" sheet names the third-party AI providers (Z.ai and DeepSeek) and lists what they receive: chart data, birth time and gender; compatibility nicknames and Ask questions.
- Privacy Policy: Me → About → Privacy Policy, and on every paywall. URL: https://knowfate.app/en/privacy

Contact: hello@knowfate.app

---

## 中文对照(拍板用)

观命是八字(四柱)参考工具,定位传统文化自我认知,不做预测;每个付费页都写「内容仅供娱乐参考」。

与同类 App 的区别:确定性排盘引擎(同输入永远同盘、同喜忌);AI 只润色不判断,结构判断全来自规则引擎,输出端拦截绝对化用语;特例如实告知;简繁英三语。

测试步骤:样例出生信息 → 免费两章 → 付费墙(消耗型、无订阅、有恢复购买)→ 今日页与问事 → 合盘免费卡与付费解读。登录可选;删号入口在「我的 · 设置」;第三方 AI 授权在「确认排盘」勾选框,隐私政策在「我的 · 关于」与每个付费墙。

## 待确认

- [ ] 样例出生信息在生产后端实测能出盘(换成你常用的测试盘也行)
- [ ] 第 4 步问事每日免费次数的说法与当前配置一致
- [ ] 第三方 AI 服务商名称以生产 `.env` 为准(与 App 内隐私说明、隐私政策三处一致)
