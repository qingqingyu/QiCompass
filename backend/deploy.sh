#!/usr/bin/env bash
# 后端一键发版(S4,2026-12-17)。docs/后端部署设计决策.md §5 的脚本化:
#
#   Mac:    预检(HEAD == origin/main、backend/ 无未提交改动、pytest)
#           → 白名单 rsync 源码到服务器(天然同架构,绕开「Mac 构建 arm64、服务器 amd64」)
#   服务器: 预检(docker / curl / .env 必填项 / Apple 根证书)→ data/ 属主 + .env 组权限(uid 10001)
#           → 容器内备份 db → 回滚 tag(取**运行中容器**的镜像)→ compose build
#           → 容器内预检(.env / 证书可读)→ **新镜像里**跑 content_hash 金样本自检
#             + AI 路由鉴权自检(每家文本 AI 一个最小请求,不过不上线)
#           → up -d --force-recreate → /api/health + /api/health/llm + 启动日志核对
#
# 任何一步失败立即停(set -euo pipefail),不静默继续、不跳步。
#
# 用法:
#   backend/deploy.sh <user@host> [--skip-tests]   发版到服务器
#   backend/deploy.sh --rehearse <本机空目录>       把服务器那一段在本机演练一遍
#                                                  (不连远端;域名用 localhost,Caddy
#                                                  签自签证书;改脚本后先跑它。
#                                                  注意:Docker Desktop 忽略宿主 uid,
#                                                  属主/权限段被跳过,暴露不了 .env
#                                                  权限类问题——那类修复要在 Linux
#                                                  上实机验证)
# 环境变量:
#   API_DOMAIN  Caddy 服务的域名(默认 api.knowfate.app)。**命令行环境变量优先于
#               .env 里的同名变量**(compose 的 ${API_DOMAIN:-…} 读的是进程环境);
#               .env 里写 API_DOMAIN 不传环境变量是不生效的,勿照 compose 文件注释配
#   REMOTE_DIR  服务器部署目录(默认 /srv/qicompass/backend,即生产服务器的实际目录;
#               换服务器或换目录时用环境变量覆盖)
#   AI_SELFCHECK_SKIP  =1 跳过「AI 路由鉴权自检」(仅限确认是供应商侧临时故障、必须先
#               上线时;上线后请手动发一个真实解读请求核对。默认每次发版必跑;只认字面量 1,
#               空串 / 0 / true 等一律不跳过。本机环境变量:ssh 不转发环境,脚本把它归一成
#               0 / 1 后显式拼进服务器段命令串,远端才读得到)
#
# 首次部署前服务器上须人工备好(脚本只检查、不代做):
#   1. Docker Engine + compose 插件(`docker compose version` 可用)+ curl
#   2. $REMOTE_DIR/.env:由 production.env.example 填写(含密钥,不进 git / 镜像 / rsync)
#   3. $REMOTE_DIR/certs/*.cer:https://www.apple.com/certificateauthority/ 的 Apple Root CA - G3
set -euo pipefail

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$BACKEND_DIR")"
# 默认值 = 生产服务器的实际目录(与备份目录 /srv/qicompass/backup/ 并列)。2026-12-17 首发时
# 默认还是规划布局 /srv/qicompass,当时发版要手工带 REMOTE_DIR;2026-12-19 对齐后不再需要。
REMOTE_DIR="${REMOTE_DIR:-/srv/qicompass/backend}"
API_DOMAIN="${API_DOMAIN:-api.knowfate.app}"
RUN_TESTS=1
REHEARSAL_DIR=""
HOST=""

usage() { sed -n '/^# 用法:/,/^# 首次部署/p' "$0" | sed 's/^# \{0,1\}//'; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
step() { printf '\n==> %s\n' "$*"; }

# REMOTE_DIR / API_DOMAIN 要进 ssh 命令串、rsync 远端路径等多个 shell 语境,
# 空格或引号会静默劈裂成多个参数
case "$REMOTE_DIR$API_DOMAIN" in
  *[[:space:]\"\'\$\&\;\(\)]*) die "REMOTE_DIR / API_DOMAIN 不能含空格、引号或 shell 元字符(当前 REMOTE_DIR=$REMOTE_DIR API_DOMAIN=$API_DOMAIN)" ;;
esac

# AI_SELFCHECK_SKIP 只认字面量 1(空 / 0 / true 一律不跳过——跳过鉴权自检必须是显式决定)。
# ssh 不转发本机环境变量:服务器段要在远端读它,只能归一成 0 / 1 后拼进下方 ssh 命令串
# (值只会是 0 或 1,拼进单引号没有引号 / 元字符问题)。不归一直拼的话,值里的引号会劈裂命令串。
if [[ "${AI_SELFCHECK_SKIP:-}" == 1 ]]; then AI_SELFCHECK_SKIP=1; else AI_SELFCHECK_SKIP=0; fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-tests) RUN_TESTS=0 ;;
    --rehearse)
      shift
      [[ $# -gt 0 ]] || die "--rehearse 需要一个本机目录"
      REHEARSAL_DIR="$(cd "$1" 2>/dev/null && pwd)" || die "演练目录不存在: $1(先 mkdir)"
      ;;
    -h|--help) usage; exit 0 ;;
    -*) die "未知参数: $1(--help 看用法)" ;;
    *) [[ -z "$HOST" ]] || die "只能给一个目标主机"
       HOST="$1" ;;
  esac
  shift
done

# 同步范围 = 镜像输入(app/ requirements.txt run.sh Dockerfile .dockerignore)+ 编排文件
# (docker-compose.yml Caddyfile)+ production.env.example,**白名单而非排除法**:
# .env / data / certs 不出本机,服务器目录里运维自己放的文件(备份脚本、.p8 等)也不碰。
# app/ 内 --delete:仓库里删掉的模板文件不能残留在服务器,否则被 COPY 进镜像
# (2026-12-17 演练实测:排除法 + --delete 会删掉服务器目录里的非仓库文件)。
# 额外排除 macOS 垃圾文件与密钥:.DS_Store 与误放进 app/ 的 .p8/.pem 不该进镜像
# (git status 看不到它们,.dockerignore 也不拦)。
sync_to() {
  local dest="$1"
  rsync -az --delete \
    --exclude __pycache__/ --exclude '*.pyc' \
    --exclude .DS_Store --exclude '*.p8' --exclude '*.pem' \
    "$BACKEND_DIR/app/" "$dest/app/"
  rsync -az "$BACKEND_DIR/requirements.txt" "$BACKEND_DIR/run.sh" "$BACKEND_DIR/Dockerfile" \
    "$BACKEND_DIR/.dockerignore" "$BACKEND_DIR/docker-compose.yml" "$BACKEND_DIR/Caddyfile" \
    "$BACKEND_DIR/production.env.example" "$dest/"
}

if [[ -n "$REHEARSAL_DIR" ]]; then
  step "演练模式:同步到本机 $REHEARSAL_DIR(跳过 git 预检与 pytest)"
  sync_to "$REHEARSAL_DIR"
  # 服务器段先整段读进参数再执行(bash -c "$(cat)"),不能用 `bash -s` 边读边执行:
  # docker compose run / up 会接管 stdin,把脚本的剩余部分吃掉——2026-12-17 演练实测
  # 「自检通过、退出码 0、但后面的步骤全没跑」。
  remote_script="$(sed -n '/^# ===== 服务器段 开始/,/^# ===== 服务器段 结束/p' "$0" | sed '1d;$d')"
  [[ -n "$remote_script" ]] \
    || die "服务器段标记(===== 服务器段 开始/结束)丢失或被改名,演练什么都不会执行"
  (
    cd "$REHEARSAL_DIR"
    REMOTE_DIR="$REHEARSAL_DIR" API_DOMAIN=localhost REHEARSAL=1 bash -c "$remote_script"
  )
  exit 0
fi

[[ -n "$HOST" ]] || { usage; die "缺少目标主机(user@host)"; }

# ---------- 本机预检:发出去的必须是已推送的 main ----------
step "本机预检:HEAD == origin/main"
git -C "$REPO_ROOT" fetch --quiet origin main
head_sha="$(git -C "$REPO_ROOT" rev-parse HEAD)"
remote_sha="$(git -C "$REPO_ROOT" rev-parse origin/main)"
[[ "$head_sha" == "$remote_sha" ]] \
  || die "HEAD($head_sha)≠ origin/main($remote_sha):只能发已推送的 main。先合 main 并 push,再同步部署目录(git fetch origin && git merge --ff-only origin/main)"
dirty="$(git -C "$REPO_ROOT" status --porcelain -- backend)"
[[ -z "$dirty" ]] || die "backend/ 有未提交改动,发出去的代码将无法追溯:$dirty"

if [[ "$RUN_TESTS" == 1 ]]; then
  step "本机预检:backend pytest"
  (
    cd "$BACKEND_DIR"
    python3 "$REPO_ROOT/tools/backend_python.py" -- -m pytest -q
  )
fi

# ---------- 同步源码 ----------
step "同步源码 → $HOST:$REMOTE_DIR/"
ssh "$HOST" "mkdir -p '$REMOTE_DIR'"
sync_to "$HOST:$REMOTE_DIR/"

# ---------- 服务器段 ----------
# 服务器段经 stdin 传输;远端用 bash -c "$(cat)" 先整段读完再执行(原因见演练模式处注释)。
# REMOTE_DIR / API_DOMAIN / REHEARSAL / AI_SELFCHECK_SKIP 显式写在命令串里:远端 shell 的
# 环境是全新的,本机环境变量(除 ssh 配置转发的少数几个)不会自己过去。
if ssh "$HOST" "cd '$REMOTE_DIR' && REMOTE_DIR='$REMOTE_DIR' API_DOMAIN='$API_DOMAIN' REHEARSAL=0 AI_SELFCHECK_SKIP='$AI_SELFCHECK_SKIP' bash -c \"\$(cat)\"" <<'REMOTE'
# ===== 服务器段 开始
set -euo pipefail
cd "$REMOTE_DIR"
step() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
# 有 root 用 root,没有则试免密 sudo;都不行让调用方决定(返回非零)
priv() {
  if [[ "$(id -u)" -eq 0 ]]; then "$@"
  elif sudo -n "$@" 2>/dev/null; then :
  else return 1
  fi
}

step "预检:Docker / curl / .env 存在 / Apple 根证书"
docker compose version >/dev/null 2>&1 \
  || die "docker compose 不可用:先装 Docker Engine + compose 插件(docs §2.1;若报权限问题,把当前用户加入 docker 组或用能访问 docker 的账号)"
command -v curl >/dev/null || die "服务器缺 curl(健康检查要用)"
[[ -f .env ]] || die "$REMOTE_DIR/.env 不存在:cp production.env.example .env,按注释填值"
[[ -n "$(ls certs/*.cer 2>/dev/null)" ]] \
  || die "certs/ 下没有 .cer:用**浏览器**打开 https://www.apple.com/certificateauthority/ 下载 Apple Root CA - G3(.cer)再传到 $REMOTE_DIR/certs/(2026-12-17 实测 curl 取 .cer 一律 403)"

# 必填项用 bash 自己 source 一遍来查:run.sh 就是这样加载的,.env 写法有问题(引号 / 语法)在这里暴露。
check_env() (
  set -euo pipefail
  set -a; . ./.env || exit 1; set +a
  missing=()
  need() { [[ -n "${!1:-}" ]] || missing+=("$1"); }
  for k in JWT_SECRET_KEY APP_STORE_BUNDLE_ID APP_STORE_KEY_ID APP_STORE_ISSUER_ID \
           APP_STORE_PRIVATE_KEY APP_STORE_APP_APPLE_ID APPLE_AUTH_TEAM_ID APPLE_AUTH_KEY_ID \
           APPLE_AUTH_PRIVATE_KEY IMAGE_API_BASE_URL IMAGE_API_KEY \
           QICOMPASS_LLM_HEALTH_TOKEN; do
    need "$k"
  done
  # GOOGLE_SIGN_IN_CLIENT_ID 不在必填清单:Google 登录 UI 2026-09-27 起已整体移除
  # (休眠链路,App 内无入口),后端 Google exchange 不会被触发
  case "${AI_PROVIDER:-}" in
    anthropic) need ANTHROPIC_API_KEY ;;
    openai) need OPENAI_API_KEY ;;
    *) missing+=("AI_PROVIDER(anthropic|openai)") ;;
  esac
  [[ "${APP_STORE_ENVIRONMENT:-}" == production ]] \
    || missing+=("APP_STORE_ENVIRONMENT=production(当前:${APP_STORE_ENVIRONMENT:-空})")
  [[ "${FORWARDED_ALLOW_IPS:-}" == 172.28.0.0/16 ]] \
    || missing+=("FORWARDED_ALLOW_IPS=172.28.0.0/16(当前:${FORWARDED_ALLOW_IPS:-空})")
  case "${JWT_SECRET_KEY:-}" in *dev-secret*) missing+=("JWT_SECRET_KEY(仍是 .env.example 的开发值)") ;; esac
  if (( ${#missing[@]} > 0 )); then
    printf '  .env 必填项缺失或不符(对照 production.env.example):\n' >&2
    printf '    %s\n' "${missing[@]}" >&2
    exit 1
  fi
)
check_env || die "修好 .env 后重跑"

# 镜像以非 root uid 10001 运行(2026-11-21):./data 要归 10001(首写 EACCES 会 fail-fast,
# §4);.env 是**文件挂载**,bind mount 保留宿主属主与权限——600 且属主非 10001 时容器内
# source 直接 Permission denied,而宿主侧 check_env 全过,症状指向极远(Docker Desktop
# 演练不可能暴露,2026-12-17 外评 P0-1)。改 640 + 组 10001:属主仍是 ssh 用户(宿主可
# 继续编辑),组可读。
# 演练模式跳过整段:Docker Desktop 的文件共享自行映射属主,这些操作无意义。
if [[ "${REHEARSAL:-0}" != 1 ]]; then
  step "属主与权限(uid 10001:./data 可写;.env 组可读)"
  mkdir -p data
  if ! priv chown -R 10001:10001 data; then
    die "无法修正 data/ 属主。手工执行后重跑:sudo chown -R 10001:10001 $REMOTE_DIR/data"
  fi
  if ! priv chgrp 10001 .env; then
    die "无法把 .env 的属组改为 10001。手工执行后重跑:sudo chgrp 10001 $REMOTE_DIR/.env && chmod 640 $REMOTE_DIR/.env"
  fi
  chmod 640 .env
  # 修正后回读验证,不打印一句 OK 就算数
  if [[ -n "$(find data -not -uid 10001 -print -quit)" ]] \
      || [[ "$(stat -c %g .env)" != "10001" ]]; then
    die "属主修正未生效(回读不符):ls -ln data .env 看实际属主"
  fi
  echo "data/ 归 10001、.env 组 10001 可读:OK"
fi

# 在**旧镜像**的容器里以应用用户(uid 10001)备份:data/ 首次部署后已 chown 给 10001,
# 非 root 的 ssh 用户在宿主机上建不了 backups/ 也删不了旧备份(2026-12-17 自查)。
# 存在性判断也不能只看宿主:属主 700 的 data/ 下 -f 恒假,会被误报成「首次部署」跳过备份。
# 在线 .backup 不能换成 cp:WAL 模式下 cp 会拿到不一致快照。
step "备份 db(容器内在线 .backup)"
if [[ -f data/qicompass.db ]] || priv test -f data/qicompass.db; then
  docker compose run --rm --no-deps -T api python - "$(date +%Y%m%d-%H%M%S)" <<'PY'
import os, sqlite3, sys, time
os.makedirs("data/backups", exist_ok=True)
dst_path = f"data/backups/qc-{sys.argv[1]}.db"
src = sqlite3.connect("data/qicompass.db")
dst = sqlite3.connect(dst_path)
with dst:
    src.backup(dst)
dst.close(); src.close()
print(f"backup -> {dst_path}")
# 本机保留 30 天;异地(R2)每日备份是另一条 cron(docs §4),不在发版流程里
cutoff = time.time() - 30 * 86400
for name in os.listdir("data/backups"):
    path = os.path.join("data/backups", name)
    if name.startswith("qc-") and name.endswith(".db") and os.path.getmtime(path) < cutoff:
        os.remove(path)
        print(f"expired  -> {path}")
PY
else
  echo "(首次部署,尚无 db)"
fi

# 回滚点取**正在运行的容器**所用的镜像,而非 :local 标签——上一轮 build 过但自检/验证
# 失败时,:local 已指向那个从未上线的镜像,拿它当回滚点会「回滚」到坏版本(2026-12-17
# 外评 P1-1)。首启或服务已停时没有可回滚对象,如实说明。
step "保留回滚点(以运行中容器为准)"
cid="$(docker compose ps -q api 2>/dev/null || true)"
if [[ -n "$cid" ]] && [[ "$(docker inspect -f '{{.State.Running}}' "$cid" 2>/dev/null || echo false)" == "true" ]]; then
  docker tag "$(docker inspect -f '{{.Image}}' "$cid")" qicompass-api:prev
  echo "上一版镜像(运行中)→ qicompass-api:prev"
else
  echo "(无运行中的 api 容器:首次部署或服务已停,本次不设回滚点)"
fi

step "docker compose build"
docker compose build

# 容器视角预检(uid 10001):.env 与证书必须可读。bind mount 的权限问题只有容器内
# 才暴露,宿主侧怎么检查都查不到(2026-12-17 外评 P0-1)。
step "容器内预检:.env / 证书可读(uid 10001 视角)"
docker compose run --rm --no-deps -T api bash -c '
  test -r .env || { echo "ERROR: .env 在容器内不可读(uid $(id -u));宿主侧: ls -ln .env"; exit 1; }
  ls app/entitlement/certs/*.cer >/dev/null || { echo "ERROR: app/entitlement/certs/*.cer 不可读"; ls -l app/entitlement/certs; exit 1; }
  echo "可读 OK"'

# 必须在**新镜像里**跑:hash 含出生时刻的 UTC 偏移,镜像的 tzdata 每次 build 都可能换;
# Mac 上测试验证的是 Mac 的 tzdata(docs §5「content_hash 自检」,TASK-31.2 / D3)。
# bash -c 里也要 set -e:source 失败不能继续跑 python。
step "新镜像里跑 content_hash 金样本自检"
if ! docker compose run --rm --no-deps -T api \
    bash -c 'set -euo pipefail; set -a; . ./.env; set +a; python -m app.hash_selfcheck'; then
  die "自检未通过,不上线(容器仍在跑旧镜像)。先看是 .env 读不到还是 hash 不符:前者按上一步「容器内预检」排查,后者按 docs §5「content_hash 自检」分清是 tzdata 换版还是 hash 公式被改"
fi

# AI 路由鉴权自检(2026-12-20):2026-12-19 事故——服务器 .env 的 z.ai key 是旧的(401),
# 合盘解读 / 每日运势 / 问事全部 503,三天没人发现:上面的自检只验排盘(不走 AI)与
# .env 可读,后面的 health 不碰供应商,key 坏了要等第一个真实请求才暴露。这里用
# **新镜像 + 服务器 .env** 对每一路文本 AI(默认路由 + AI_ROUTE_N)各发一个
# max_tokens=8 的最小请求,任何一路不被供应商接受就不上线(app/ai_selfcheck.py)。
# 演练模式没有真 key,跳过;供应商侧临时故障须显式 AI_SELFCHECK_SKIP=1(留提示;该变量由
# 本机脚本归一后经 ssh 命令串带过来,见脚本上方)。
step "新镜像里跑 AI 路由鉴权自检(每家 AI 一个最小请求)"
if [[ "${REHEARSAL:-0}" == 1 ]]; then
  echo "演练模式:.env 无真实 key,跳过 AI 路由鉴权自检(正式发版必跑)"
elif [[ "${AI_SELFCHECK_SKIP:-0}" == 1 ]]; then
  echo "提示:AI_SELFCHECK_SKIP=1 —— 已跳过 AI 路由鉴权自检(仅限确认是供应商侧临时故障时使用;上线后请手动发一个真实解读请求核对)"
elif ! docker compose run --rm --no-deps -T api \
    bash -c 'set -euo pipefail; set -a; . ./.env; set +a; python -m app.ai_selfcheck'; then
  die "AI 鉴权自检未通过,不上线(容器仍在跑旧镜像)。看上方逐路结果:[401/403] key 无效或未授权——对照本地 backend/.env 的同名变量,把有效 key 同步到服务器 .env;[404/400] 模型名或接口地址配错;[3xx] 接口地址被重定向,核对 *_BASE_URL;[429/402] 限流或余额不足;[超时/网络] 服务器出网不通。确认是供应商侧临时故障、必须先上线时,可 AI_SELFCHECK_SKIP=1 重跑"
fi

# --force-recreate:.env 是文件挂载,compose 只看路径不看内容——改了 .env 而代码没变
# (镜像 ID 不变)时,不带它 up -d 不会重建容器,新 .env 不生效。
step "启动(api 健康后 Caddy 才起)"
docker compose up -d --force-recreate --wait --wait-timeout 180

# 清掉回滚点移标后留下的悬空镜像:40GB 盘上每轮 ~320MB 会攒满盘,盘上还有 entitlement
# 的钱和账号(:prev 已单独 tag,不受 prune 影响)
docker image prune -f >/dev/null

# 首次启动 Caddy 要向 Let's Encrypt 签证书(走 80 口):24 轮 ×(curl 最长 10s + sleep 5s)
# 上限约 6 分钟;演练模式是自签证书故 -k。
step "验证 https://$API_DOMAIN/api/health(最多约 6 分钟)"
curl_opts=(--max-time 10)
[[ "${REHEARSAL:-0}" == 1 ]] && curl_opts+=(-k)
body=""
for _ in $(seq 1 24); do
  if body="$(curl -fsS "${curl_opts[@]}" "https://$API_DOMAIN/api/health" 2>/dev/null)"; then
    break
  fi
  body=""; sleep 5
done
[[ -n "$body" ]] || die "健康检查不通。依次看:DNS A 记录是否已指向本机且为灰云(不开橙云,§0 C3)/ 防火墙 80+443 / docker compose logs caddy"
echo "$body"

token="$(bash -c 'set -a; . ./.env; set +a; printf %s "$QICOMPASS_LLM_HEALTH_TOKEN"')"
step "验证 /api/health/llm(Bearer;不配 token 时该端点 404)"
# token 走 stdin(-H @-)而非 argv:argv 在 ps 里可见
printf 'Authorization: Bearer %s\n' "$token" \
  | curl -fsS "${curl_opts[@]}" -H @- "https://$API_DOMAIN/api/health/llm" >/dev/null \
  || die "/api/health/llm 不通:确认 .env 的 QICOMPASS_LLM_HEALTH_TOKEN 与请求一致,且 docker compose logs api 无报错"
echo "ok"

step "启动日志核对"
logs="$(docker compose logs --no-color api)"
# not_configured = 三元组缺配;key_invalid = .p8 填了但无效/截断(app/main.py 启动验签)。
# 两者后果相同:每次删号 503(App Review 5.1.1(v) 拒审项),且都只是 warning 不阻断启动。
if grep -Eq 'apple\.revocation\.(not_configured|key_invalid)' <<<"$logs"; then
  die "APPLE_AUTH_* 缺配或私钥无效:此状态下每次删号都 503(App Review 5.1.1(v) 拒审项)。核对 .env 三个 APPLE_AUTH_* 值后:docker compose up -d --force-recreate api"
fi
if grep -q 'devicecheck 未配置' <<<"$logs"; then
  echo "提示:DeviceCheck 未配置——问事试用降级为纯 IP 限铸闸,不阻塞"
fi
echo "无 apple.revocation 异常日志"

step "完成"
echo "健康检查:curl https://$API_DOMAIN/api/health"
if docker image inspect qicompass-api:prev >/dev/null 2>&1; then
  echo "回滚:    cd $REMOTE_DIR && docker tag qicompass-api:prev qicompass-api:local && docker compose up -d"
else
  echo "(首次部署,无回滚点)"
fi
# ===== 服务器段 结束
REMOTE
then
  :
else
  status=$?
  die "服务器段失败(退出码 $status)。容器若仍在跑旧镜像则服务未受影响;已 up 但验证不过且有回滚点时:
  ssh $HOST 'cd $REMOTE_DIR && docker tag qicompass-api:prev qicompass-api:local && docker compose up -d'"
fi
