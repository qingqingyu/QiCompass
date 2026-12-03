"""POST /api/interpret 路由包:解读 / 翻译 / 章末反馈三个端点(原单文件 api/interpret.py 纯搬移拆分,TASK-30.10)。

子模块按职责拆分(依赖方向:routes → 其余;server_context → prompt_prep / translate_chain 取共享 helper;其余之间无环):
- routes.py             三个端点与请求级编排
- prompt_prep.py        两端点共享的「校验 → 翻译 → 渲染 → 算缓存键」(缓存键对齐的唯一实现)
- quota.py              免费/付费分桶、扣/退/peek 与 entitlement 检查
- cache_guard.py        缓存命中行的禁词 / JSON 契约自愈
- output_contracts.py   LLM 输出契约(v1 JSON / daily 五键)与翻译保真校验
- compat_postprocess.py 合盘后置处理(A/B 代号替换 + 干支接地观测)
- translate_chain.py    翻译防伪的 v1 章节链回溯(客户端组装路径)
- server_context.py     D4 B1 birth 路径:出生信息 → 重算命盘 → 组装 context(v1 链字段取缓存行并
                        对键筛选)+ 翻译原文的源语言精确源键核验(双轨期开关也在这里判)

main.py 以 `interpret_api.router` 挂载。本文件只导出 router,**不转发私有名字**:
被转发的名字收不到 monkeypatch,测试会静默失效——测试直接从名字实际所在的子模块 import。

---- 以下是原单文件模块的流程说明 ----


流程(最终方案 §7):
1. 取 prompt_version = PROMPT_VERSIONS[req.module](后端配置,不从客户端读)
2. validate_context + render_prompt(纯 CPU,留 event loop),计算 prompt_hash
3. 查后端缓存(同步 → run_in_threadpool)
   命中 → 返回 InterpretResponse(cached=True)
   命中但 v1 坏 JSON(截断时代遗留)→ 删除中毒行后落穿重新生成(自愈)
4. 调用选中的 AI provider(async httpx,直接 await,不走线程池)
4.4 v1 JSON 契约校验:M0-M7 输出必须完整 JSON 对象,否则 AIProviderError(503)
    不进禁词扫描、不写缓存、不返回(截断半截 JSON 一旦入缓存会被 iOS 当散文渲染)
5. 写缓存(同步 → run_in_threadpool)
6. 返回 InterpretResponse(cached=False)

线程池策略:
- validate_context + render_prompt 纯字符串操作,快,留在 event loop
  (每请求一次的主渲染路径;**翻译防伪的源键核验除外**——见下)
- /api/interpret/translate 的源键核验(M1-M7 链重建 walk 按分支×版本重渲染 /
  链尾源键渲染 / M0+daily 源重渲染)一次请求可含多次渲染且模板加载带磁盘读
  (_load_template 无缓存),全部经 run_in_threadpool
- ai_client.interpret 走 async httpx 直接 await(不占线程池,根除并发瓶颈)
- cache.get / cache.set 仍走 run_in_threadpool(SQLite 同步)
  不与 provider 调用合并:缓存命中时零 LLM 调用
- provider 调用失败时不写缓存(步骤 4 抛异常中断流程)

错误显式传播:
- provider 失败 → AIProviderError(503),不吞不返回假文本
- SQLite 失败 → InterpretationCacheError(500),不降级调用 provider
"""

from .routes import router

__all__ = ["router"]
