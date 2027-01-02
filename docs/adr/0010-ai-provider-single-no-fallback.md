# 0010 — AI provider 由部署配置静态决定(可按模块分路),不自动 fallback

Status: accepted (2026-07-09), amended (2027-01-02)

> **2027-01-02 修订**:「不自动 fallback」不变,仍是硬约束。「全站只用一家」已经不成立:2026-11-09 起可以按模块指定不同的供应商。原文的 15 秒超时 / 1024 token 也早已作废。

后端启动时按环境变量装配好 AI 供应商,之后不再变:

- **默认路由**:`AI_PROVIDER=anthropic|openai` 选协议,`*_BASE_URL` 可以指向兼容该协议的别家
- **分模块路由**(可选):`AI_ROUTE_{1..8}_MODULES / _PROVIDER / _MODEL / _BASE_URL / _API_KEY`,把列出的模块固定给另一家,没列到的走默认路由。实现在 `backend/app/ai/router.py`,写法见 `backend/.env.example`。线上用法(2026-12-19 事故记录):合盘 / 每日运势 / 问事走 z.ai,命书走 DeepSeek
- **超时与输出上限**:以 `backend/app/config.py` 为准(`AI_TIMEOUT_SECONDS`、`AI_MAX_OUTPUT_TOKENS`、`ANTHROPIC_MAX_OUTPUT_TOKENS`),这里不抄数字

`AI_PROVIDER` 或路由配置非法、不完整时启动失败。某一路缺 key 时非 AI 接口仍可用,走那一路的请求返回 503。发版时 `python -m app.ai_selfcheck` 对每一路各发一个最小请求,有一路不通就不上线。上游超时 / 网络错误 / 拒绝 / 空响应 / 非成功状态都显式传播,**禁止调用另一供应商兜底**——分模块路由是部署时定死的分工,不是故障切换。

**Why**:
1. prompt 模板对每个 provider 单独调优,自动 fallback 会让用户拿到不同风格的命书,破坏一致性体验
2. provider 切换是部署级事件,不应该由运行时按"可用性"自动决定
3. 跨 provider 缓存污染 — Anthropic 缓存的结果不能冒充 OpenAI 缓存(见 ADR 0009 缓存键含 provider/model)

**Surprising without context**: 一般 AI gateway 默认会做 fallback(主 provider 挂了切备用),这里故意不做。`AI_PROVIDER` 非法直接启动失败而不是默认 Anthropic,也是同样的"显式失败优于隐式默认"哲学。

**Real trade-off**:
- ✅ 每个模块固定一家 + 显式错误 — 一致性 + 可预测 + 缓存干净
- ❌ 多 provider + 自动 fallback — 复杂度高 + 风格不一致 + 缓存污染
- ❌ LiteLLM / portkey 等统一层 — 引入新依赖(违反 CLAUDE.md "不擅自加依赖")

**Consequences**: provider 切换是部署级操作(改环境变量 + 重启),不是运行时决策。用户感知到的 provider 切换 = 换了供应商的那些模块旧缓存全部 miss + 按新身份重新生成。
