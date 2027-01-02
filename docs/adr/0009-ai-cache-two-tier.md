# 0009 — AI 解读缓存 = 客户端 SwiftData + 后端 SQLite 两级(决策 4 / D2)

Status: accepted (2026-07-10), amended (2027-01-02)

> **2027-01-02 修订**:两级缓存的决定不变。下面三处按现状改过:缓存键从六维变成十维;singleflight 已经实现;`/api/health` 报的是默认路由的身份。

AI 解读(深度解析 / 合盘 / 每日运势)是项目最大 provider 成本来源(每次 200-700 字输出)。两级缓存:

- **客户端 SwiftData** `InterpretationCache`:每用户设备缓存自己的解读,命中零延迟
- **后端 SQLite** `interpretation_cache`:跨用户共享,同出生信息的两用户命中同一缓存(content_hash 内容寻址最大价值)

后端缓存键 = `(content_hash, module, prompt_version, target_date, prompt_hash, provider, model, parent_hash, user_input_hash, language)`,定义在 `backend/app/ai/cache_key.py`:

- `prompt_hash`:渲染后 prompt 的 sha256,防止相同业务 hash 携带不同 context 时互相污染
- `parent_hash`:命书 M1–M7 依赖的 M0 结果,M0 重新生成后下游不会拿到旧行
- `user_input_hash`:2026-12-30 起恒为空(M4 / M5 不再收用户输入),只为清旧行保留
- `language`:三语各存各的

客户端 SwiftData 按 `(content_hash, module, prompt_version, target_date, language, provider, model)` 读写,没有 `prompt_hash` 和 `parent_hash` 两维。

**Why**:
1. 同用户重复打开 = 重复调上游(钱白烧 + UX 差)
2. 多用户同出生信息 = 各自调上游(content_hash 跨用户共享价值失效)
3. prompt 改了输出也变,旧缓存必须失效 → `prompt_version +1` 自然 miss
4. provider/model 切换 = 旧结果不能冒充当前模型缓存 → 身份必须进缓存键

**客户端身份解析**:读 SwiftData AI 缓存统一经 `CachedInterpretationReader`,读前先调 `GET /api/health`(请求 `reloadIgnoringLocalCacheData`),只读 provider/model 完全匹配、且 prompt 版本等于服务端现役版本的行。nil 旧行永不命中。`POST /api/interpret` 响应中的 provider/model 是最终生成身份;部署竞态导致它与此前 health 不同时,以 interpret 响应为准写入缓存。

**已知限制(2026-11-09 分模块路由之后)**:`/api/health` 只报**默认路由**的 provider/model,而写进本地的是该模块实际走的那一家。走了别的路由的模块,本地行和 health 身份对不上,**永远不命中**,每次都回后端取(后端缓存命中,不重复调 AI,扣掉的次数也会退回;但离线看不到,而且请求前要先扣次数,当天本地次数用完时会被挡住)。未修;要修就让 health 按模块返回身份,iOS 按模块比对。

**Surprising without context**: 客户端读 AI 缓存前居然要先打一次 health,看起来"过度设计",其实是为了避免部署期间 provider 切换后老缓存冒充新模型。

**Real trade-off**:
- ✅ 两级缓存 — 客户端零延迟 + 后端跨用户共享
- ❌ 仅客户端缓存 — 跨用户共享价值失效
- ❌ Redis — side project 阶段运维成本不该烧,v2 再说
- ✅ Singleflight(**2027-01-02 更正**:原写「用户数少,v2 再加」,已实现)— `backend/app/ai/singleflight.py`,同 key 并发只调一次 LLM。只在**单个进程内**合并,多个 worker 各算各的;跨进程合并要 Redis,仍留到 v2

**Consequences**: prompt 改 → `prompt_version +1` 老缓存自然失效。lunar_python 升级(精度变化) → chart_hash 不变,建议清空缓存。详见 `命理引擎设计决策.md` §4。
