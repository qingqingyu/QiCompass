# prompt 模板目录

模板正文只存这里一份;`backend/app/ai/prompts.py` 只保留 `PROMPT_VERSIONS`(版本号)、
`REQUIRED_FIELDS`(必填字段)与渲染 / 校验逻辑,不再有内联模板副本。

## 目录结构与寻址:`prompts/{language}/{module}_v{version}.md`

- `language`:`zh` / `zh-hant` / `en`;`module`:`PROMPT_VERSIONS` 的键
- 版本号等于 `PROMPT_VERSIONS[module]` 的那一份是**现役文件**(`_load_template` 按此加载);
  目录里**只保留现役版本**(2026-12-04 拍板 D2:`tools/check.py` 的 `template-current` 项拦截
  旧版本文件,历史只在 `CHANGELOG.md` + git 历史里)
- 变体:`daily_fortune_unknown_hour_v{version}.md` 是 `daily_fortune` 的时辰未知降级变体,
  与主模板**共用版本号**,没有独立的 `PROMPT_VERSIONS` 条目
- `daily_fortune_image` 在 `PROMPT_VERSIONS` 里但**没有模板文件**:插画 prompt 由
  `backend/app/ai/image_prompt.py` 代码拼装,版本号只作缓存键维度

## 旧版本文件去哪了

旧版本的缓存行(本地 24h 缓存 + 后端 SQLite)不会因为文件被删而报错:解读请求按当前
`prompt_version` 取键,旧键永不命中;链字段选行 / 翻译原文核验遇到旧版本的上游行直接
排除(→ 409 STALE_SOURCE,客户端从 M0 重起链)。所以模板目录只留现役版本,改动模板
一律 **`git mv` 旧文件到新版本号再改正文**(让 git 记成 rename,历史可追),不要新建一份
把旧的留在目录里。

## 改模板的流程

1. `git mv` 三语 `prompts/{zh,zh-hant,en}/{module}_v{N}.md` → `_v{N+1}.md` 后改正文
   (三语缺一,`zh-hant` / `en` 用户版本切换后 `FileNotFoundError` → 500;
   `tests/test_i18n.py::TestZhHantTemplateFileParity` 锁定;目录里留有旧版本文件 →
   `tools/check.py` 的 `template-current` 项 FAIL)
2. bump `PROMPT_VERSIONS[module]`(老缓存自然失效;漏 bump = 改了模板老用户仍命中旧解读)
3. 在 `prompts/CHANGELOG.md` 对应小节顶部记一条(历史与动机只写在那里)

## 改模板要过的检查

- `python3 tools/check_prompt_sync.py`:合盘 / 每日必填字段 ⊆ 组装器 / promo builder 输出键
- backend pytest(三语 parity、渲染占位符、从格条款等模板内容断言)
- `cd backend && python -m evalkit.runner`:真实 run 要求无 regression(`--dry-run` 只渲染不调 AI)
- 统一入口 `python3 tools/check.py` 会按改动文件挑出该跑的检查
