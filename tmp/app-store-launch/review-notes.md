# App Review 备注草稿（v0.2，2026-12-28）

> 用途：App Store Connect →「App 审核信息 → 备注」。审核员读英文，正文用英文；中文对照供拍板。
> 目的：①让审核员走通免费 + 付费流程（2.1）；②主动回应 4.3(b)——苹果把算命类（fortune telling）列为饱和品类，要求有明显不同或更好的体验；③说明第三方 AI 数据共享的授权位置（5.1.2(i)）。
> 字数上限 4000 字符。三个内购各自的审核备注在 `iap-listing.md`。
> v0.2 改动：删 Google 登录（App 内已无入口）；问事免费次数「每天几次」→「一共 3 次」；等待时间、标签名、按钮名按 App 英文界面核对；补出生地；补第二个人的样例生辰；补第五、六章会先问两个问题。

---

## English（粘贴用）

```
KnowFate is a reference tool for BaZi (Four Pillars), a traditional Chinese framework for describing personality and life rhythms. It is presented as cultural self-reflection, not fortune-telling: it does not predict events, and every purchase screen states "For entertainment purposes only".

HOW KNOWFATE DIFFERS FROM OTHER ASTROLOGY APPS
- Deterministic chart engine: the chart is calculated on our server with a fixed, versioned rule set. The same birth data always produces the same chart and the same favorable/unfavorable element analysis.
- AI writes, it does not decide: all structural judgments (element balance, favorable elements, special patterns) come from the rule engine. The AI model turns those results into readable prose, and an output filter blocks absolute claims such as "destined to" or "guaranteed".
- Honest about edge cases: when a chart falls outside what the rules can judge, or the birth hour is unknown, the app says so instead of guessing.
- Fully localized in Simplified Chinese, Traditional Chinese and English.

HOW TO TEST (no account needed)
1. Launch the app and tap "Get my free chart". Sample birth: 15 March 1990, 10:30, Taipei, female. On the confirmation screen, tick the data-sharing consent box and continue.
2. Chart tab: the first two chapters are free. They are written by an AI service on request and usually take a minute or two. You can leave the screen while they generate.
3. Tap a locked chapter (chapter 3 or later) to open the purchase screen. This is a one-time consumable purchase, not a subscription. "Restore purchases" is on the same screen. After purchase the remaining six chapters are written one after another, which can take several minutes. Chapters 5 and 6 first ask two short questions.
4. Today tab: a daily reading (up to about 3 minutes the first time each day). The Ask feature includes 3 free questions in total per install; after that, a consumable pack of 15 questions is offered.
5. Match tab: tap "Add partner". Sample: 20 August 1988, 14:00, Taipei, male. Two chapters are free (up to about 5 minutes); the other four are a separate consumable purchase.

ACCOUNT
- Sign in with Apple is optional. It is only used to keep charts and purchases when the user changes phones.
- Account deletion: Me tab > Settings > Delete Account (shown when signed in).

PRIVACY AND THIRD-PARTY AI
- Before the first chart is calculated, the user must tick a consent box. The "Privacy details" link next to it names the third-party AI providers (Z.ai and DeepSeek) and what they receive: chart data, birth time, birthplace and gender, plus names entered for compatibility readings and questions typed in Ask.
- Privacy Policy: Me tab > About, and on every purchase screen. https://knowfate.app/en/privacy

Contact: hello@knowfate.app
```

---

## 中文对照（拍板用）

观命是八字（四柱）参考工具，定位传统文化自我认知，不预测事件；每个付费页都写「内容仅供娱乐参考」。

**与同类 App 的区别**：确定性排盘引擎（同输入永远同盘、同喜忌）；AI 只写不判断，结构判断全来自规则引擎，输出端拦截绝对化用语；特例和时辰未知如实告知；简繁英三语。

**测试步骤**（不用登录）：
1. 点「免费排盘」，样例生辰：1990-03-15 10:30 台北 女；确认页勾选数据授权。
2. 「深度」页前两章免费，AI 现写，通常一两分钟。
3. 点第三章以后的锁章 → 付费墙（消耗型、非订阅、同页有恢复购买）。买后六章依次生成，要几分钟；第五、六章会先问两个问题。
4. 「今日」页每日解读，当天第一次最多约 3 分钟；问事每次安装一共送 3 次，用完可买 15 次包。
5. 「合盘」页点「添加对方」，样例：1988-08-20 14:00 台北 男；两章免费（最多约 5 分钟），另外四章单独购买。

**账号**：只有 Apple 登录，可选，只用来换手机时找回命盘和购买；删号在「我的 → 设置 → 删除账号」，登录后才显示。

**隐私与第三方 AI**：首次排盘前必须勾选授权；旁边的「隐私说明」点名 Z.ai 与 DeepSeek，并列出它们收到什么。

## 提交前要确认

- [ ] **先补隐私披露，再提交**：第五章（精力）会收年龄和近来状况，第六章（财富）会收资产 / 收入概况和风险偏好，这些都会发给第三方 AI。但 App 内「隐私说明」、隐私政策第 1、2 节都没写，第 6 节还写着「只提供上述出生信息」。补完后，把上面英文「what they receive」一句的末尾改成：`plus names entered for compatibility readings, questions typed in Ask, and the answers given in chapters 5 and 6 (age, how you have been feeling, assets and income, risk appetite).`
- [x] 两个样例生辰在生产后端能出盘（2026-12-28 用公开排盘接口实测，两张都是普通盘，喜忌正常给出）
- [ ] 用送审的那个包，按上面 5 步在真机上原样走一遍，核对等待时间和按钮名（出盘以外的 AI 生成这次没有实测）
- [ ] 第三方 AI 服务商以生产 `.env` 为准，与 App 内隐私说明、隐私政策三处一致
