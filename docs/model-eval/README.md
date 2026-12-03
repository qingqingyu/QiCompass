# 模型评测归档

两轮 LLM 模型评测的**原始输出**(case 目录、逐盘 jsonl、盲评明细等)已于
2026-12-02(TASK-30.4)移出 git 跟踪:3522 个跟踪文件瘦身为本目录 10 个,
clone / grep / IDE 索引不再被 ~49MB 原始输出拖慢。历史提交里仍在,随时可取回。

## 现存报告(结论都在这里)

- `20261022/REPORT.md` — 第一轮:GLM vs DeepSeek(2026-10-22,A/B 评测)
- `round2-20261024/` — 第二轮(2026-10-24,五模型多语盲评):
  `REPORT.md`(总报告)/ `SUMMARY-zh.md` + `SUMMARY-en.md`(摘要)/
  `BLIND-REVIEW.md`(盲评设计)/ `blind-rankings.json`(盲评排名)/
  `SEALED_expert.json` + `SEALED_personal.json`(封存原始评分)/
  `personal-ratings.md`(个人评分)

## 取回原始输出

按目录名从瘦身前的提交检出(基线 `96091cf`):

```bash
git checkout 96091cf -- docs/model-eval/round2-20261024/<目录名>
```

目录名见各报告正文(如 `claude-zh-final/`、`blind-expert/`、`gemini-zh/` 等);
看完用 `git restore --staged --worktree docs/model-eval` 撤回,别把原始输出提交回来。
