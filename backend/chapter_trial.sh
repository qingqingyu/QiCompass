#!/usr/bin/env bash
# 命书 M1 / M2 新旧模板对比 + 两种挑句改句的做法,产出划线清单与盲读表。真实 API,花小钱。
#
#   cd backend && ./chapter_trial.sh [旧版提交] [盘数]     默认 origin/main、3 盘
#   cd backend && ./chapter_trial.sh --score <盲读目录>     划完 mark.md 后算分,不调 AI
#
# 3 盘 = 24 次调用:M0 3 次(新旧共用)、旧版 6 次、新版 6 次、小白 3 次、编辑 6 次。
# 中途失败直接重跑:成功过的条目走 evalkit/runs/chapter-trial/.cache,不再花钱(小白与编辑除外)。
# .env 不在 backend/ 下时:ENV_FILE=/path/to/.env ./chapter_trial.sh
set -euo pipefail
cd "$(dirname "$0")"

BASE="${1:-origin/main}"
CASE_COUNT="${2:-3}"
ENV_FILE="${ENV_FILE:-.env}"
ROOT="$(cd .. && pwd)"
RUNS="$PWD/evalkit/runs/chapter-trial"
STAMP="$(date -u +%Y%m%dT%H%M%S)"
OLD_TREE="$ROOT/.worktrees/chapter-trial-$STAMP"

if [[ ! -f "$ENV_FILE" ]]; then
    echo "ERROR: 找不到 $ENV_FILE(需要里面的 AI key;可用 ENV_FILE=路径 指定)" >&2
    exit 1
fi
set -a; source "$ENV_FILE"; set +a

# 用当前仓库的 venv 跑;工作目录决定用哪一份模板
py() { python3 "$ROOT/tools/backend_python.py" -- "$@"; }

# runner 退出码 1 = 有条目没过质量判据,正文照样在,继续;2 = 根本没跑起来,停
generate() {  # <backend 目录> <run 名> <模块>
    local rc=0
    (cd "$1" && py -m evalkit.runner --skip-judge --case-limit "$CASE_COUNT" \
        --modules "$3" --output-dir "$RUNS/$2") >"$RUNS/$2.log" 2>&1 || rc=$?
    if (( rc > 1 )); then
        echo "ERROR: $2 没跑起来,日志 $RUNS/$2.log:" >&2
        tail -5 "$RUNS/$2.log" >&2
        return "$rc"
    fi
}

if [[ "$BASE" == --score ]]; then
    py -m evalkit.naive_reader --score "${2:?要给盲读目录}"
    exit
fi

mkdir -p "$RUNS"
git worktree add --quiet --detach "$OLD_TREE" "$BASE"
trap 'git worktree remove --force "$OLD_TREE"' EXIT

CHAIN=m0_structure,m1_talent,m2_high_low
echo "1/3 生成 M0(新旧共用)…"
generate "$PWD" "$STAMP-m0" m0_structure
echo "2/3 同时生成旧版($BASE)和新版的 M1 / M2…"
generate "$OLD_TREE/backend" "$STAMP-old" "$CHAIN" & old_pid=$!
generate "$PWD" "$STAMP-new" "$CHAIN" & new_pid=$!
rc=0
wait "$old_pid" || rc=$?
wait "$new_pid" || rc=$?
(( rc == 0 )) || exit "$rc"
echo "3/3 小白和编辑各处理一遍新版…"
py -m evalkit.naive_reader "$STAMP-old" "$STAMP-new" --runs-dir "$RUNS"
