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
4. 合盘(`compatibility_free` / `compatibility_paid`):跑 `python3 tools/regen_prompt_snapshots.py [zh zh-hant en]`
   重生成 `backend/tests/fixtures/prompt_snapshots/compat_*.txt`(与 `tests/test_context_assembler.py` 同一固定 now),
   `git diff` 自查只有模板文字行变——命盘数据 / 定性评估 / 流年同步表逐字节不变,变了说明动到了组装格式
5. 合盘 / 问事(`compatibility_*` / `daily_ask`):动模板**之前**先用现行模板跑一轮去 AI 味风格采样基线
   (目录只留现役版本,改完就生成不出旧版 prompt),改完再跑一轮 `--compare` / `--blind`
   (真实 API,人工步骤;`docs/去AI味-合盘与问事-plan.md`)

## 改模板要过的检查

- `python3 tools/check_prompt_sync.py`:合盘 / 每日必填字段 ⊆ 组装器 / promo builder 输出键
- backend pytest(三语 parity、渲染占位符、从格条款等模板内容断言;合盘模板还有 6 个字节快照,见上面第 4 步)
- `cd backend && python -m evalkit.runner`:动的是 M0–M7 模板(`m[0-7]_*.md`)或 `render_prompt` 的渲染逻辑时,
  真实 run 要求无 regression(CLAUDE.md「Prompt 回归守护栏」;`--dry-run` 只渲染不调 AI)。
  合盘 / 问事模板不在主 runner 范围,走上面第 5 步的风格采样
- `cd backend && ./chapter_trial.sh [旧版提交] [盘数]`:M1 / M2 的文风盲读(真实 API,默认 3 盘 24 次调用)。
  新旧模板各生成一份,新版再过两种做法:「小白」挑句由代码删、「编辑」按 Humanizer-zh 的规则挑句再改写。先在
  `mark.md` 人工划线,再在 `blind.md` 盲选,最后 `--score` 看两种做法挑得准不准;`edits.md` 开头有四样 AI 腔的计数对比(依据见 `evalkit/naive_reader.py`)。
  旧版提交要选改模板之前的(默认 `origin/main`,合并后要显式传)
- `cd backend && python -m evalkit.chapter_style <旧 run> <新 run>`:命书八章的文风对比(不调 AI,读 evalkit 的 run)。
  旧 run 要在动模板**之前**跑好(目录只留现役版本);`--show 20` 列出命中的原文,先读原文再信数字
- 统一入口 `python3 tools/check.py` 会按改动文件挑出该跑的检查
