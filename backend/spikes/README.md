# spikes — 冻结的历史实验脚本

这里是排盘引擎 / prompt 系统立项阶段的实验脚本,有价值的产物已沉淀进
`backend/app/` 与 `backend/evalkit/`。2026-12-02(TASK-30.4)起**冻结**:

- `app/`、`tests/`、`evalkit/`、`tools/`、`tmp/promo-site/` 一律**不许 import** 本目录
  (promo 曾依赖的三个 helper 已原样冻结到 `tmp/promo-site/spike_helpers.py`)
- 保留仅为追溯当时的实验过程;不会再修 bug、不会跟进 backend API 变化,
  import 它 = 引入随时会烂的依赖
- 想跑当年的实验:先读文件头注释,自担 API 漂移风险
