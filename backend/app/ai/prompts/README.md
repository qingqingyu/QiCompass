# prompt 模板目录

模板正文只存这里一份;`backend/app/ai/prompts.py` 只保留 `PROMPT_VERSIONS`(版本号)、
`REQUIRED_FIELDS`(必填字段)与渲染 / 校验逻辑,不再有内联模板副本。

## 目录结构与寻址:`prompts/{language}/{module}_v{version}.md`

- `language`:`zh` / `zh-hant` / `en`;`module`:`PROMPT_VERSIONS` 的键
- 版本号等于 `PROMPT_VERSIONS[module]` 的那一份是**现役文件**(`_load_template` 按此加载),
  其它版本号是历史文件(为什么还留着见下)
- 变体:`daily_fortune_unknown_hour_v{version}.md` 是 `daily_fortune` 的时辰未知降级变体,
  与主模板**共用版本号**,没有独立的 `PROMPT_VERSIONS` 条目
- `daily_fortune_image` 在 `PROMPT_VERSIONS` 里但**没有模板文件**:插画 prompt 由
  `backend/app/ai/image_prompt.py` 代码拼装,版本号只作缓存键维度

## 为什么旧版本文件还留着

翻译端点(`POST /api/interpret/translate`)的防伪核对会用上游缓存行**自己的**
`prompt_version` 重新渲染上游 prompt 来比对 hash(`api/interpret/server_context.py` 里的
`_render_upstream_prompt_hash` → `render_prompt(..., prompt_version=...)`)。删掉旧版本文件,
由旧版本上游生成的缓存行就核对不了,这类翻译请求会 409,客户端改走重新生成(多一次 LLM 调用)。
去留是产品决策(TASK-30 待决策 D2),拍板前不删任何 `.md`。

## 改模板的流程

1. 新建三语 `prompts/{zh,zh-hant,en}/{module}_v{N+1}.md`(三语缺一,`zh-hant` / `en`
   用户版本切换后 `FileNotFoundError` → 500;`tests/test_i18n.py::TestZhHantTemplateFileParity` 锁定)
2. bump `PROMPT_VERSIONS[module]`(老缓存自然失效;漏 bump = 改了模板老用户仍命中旧解读)
3. 在 `prompts/CHANGELOG.md` 对应小节顶部记一条(历史与动机只写在那里)

## 改模板要过的检查

- `python3 tools/check_prompt_sync.py`:三模块必填字段 ⊆ iOS / promo builder 键
- backend pytest(三语 parity、渲染占位符、从格条款等模板内容断言)
- `cd backend && python -m evalkit.runner`:真实 run 要求无 regression(`--dry-run` 只渲染不调 AI)
- 统一入口 `python3 tools/check.py` 会按改动文件挑出该跑的检查
