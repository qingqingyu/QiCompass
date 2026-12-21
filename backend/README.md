# QiCompass 后端(FastAPI)

排盘 / 合盘 / 每日运势 API。`lunar_python` 同步 CPU-bound,路由层用
`run_in_threadpool` 包;API key 只在后端,不进客户端。

## 部署备忘

> **文档分工**:`docs/后端部署设计决策.md` 是部署**设计**事实源(选址 /
> 形态 / 备份策略 / 发版流程 / 生产 env 全表,D1-D6 已拍板 2026-11-15);本节是
> 贴着代码的**操作清单**。环境变量全量清单与逐项注释见 `.env.example`
> (变量名与默认值的事实源,含生成命令与取值口径)。

### 环境与启动

- **tzdata 必须可用**(S02 时区解释依赖 stdlib `zoneinfo`):macOS/Linux 开发
  环境自带零动作;**Alpine 容器需 `apk add tzdata`**,否则历史夏令时规则
  (1986-91 中国夏令时等)缺失,启动自检会直接失败(`app/main.py` 探针)。
- 运行:`./run.sh`(多 worker uvicorn,worker 数 `WEB_CONCURRENCY`,默认 2);
  测试:`python3 -m pytest tests/ -q`(根目录 `pytest.ini`)。
- `.env` 从 `.env.example` 复制,`run.sh` 显式 source。必填项缺失即启动
  失败:`JWT_SECRET_KEY`(生产 `openssl rand -hex 32`)。
- **付费上线(App Store 验证)须配齐 `APP_STORE_*` 5 项**(申请步骤见
  `.env.example`):缺配时 Mock 锁定、redeem 显式 503;production 缺配直接
  拒绝启动,不会带 Mock 假验证上线。
- **交易验证恒为双环境**(2026-11-01 TASK-02):后端同时持有 production +
  sandbox 两套 client/verifier,`getTransactionInfo` 先查 production,仅
  404(交易不存在)回落 sandbox——App Review 与 TestFlight 在生产构建里
  用的是沙盒交易,单查 production 必失败(Guideline 2.1)。交易来源环境
  落 `entitlement` / `ask_purchases` 的 `environment` 列,对账可排除沙盒
  记录;webhook 按 JWS payload 的 `environment` claim 路由验签器。
  `APP_STORE_ENVIRONMENT` 不再决定客户端环境,只作 production 缺配
  fail-fast 的部署意图声明。
- **Docker 部署首次起容器前**:`sudo chown -R 10001:10001 ./data`——镜像以
  非 root uid 10001 运行(2026-11-21),宿主 bind mount 属主不符时 run.sh
  启动自检 fail-fast 并带该指引(不会静默降级)。已有旧 data/ 换新镜像时同样执行。
- 部署后核对:`GET /api/health` 的 `prompt_versions` / `lunar_python_version`
  / `ai_provider` 与预期版本一致,再放流量。

### 反代与真实客户端 IP(必配;漏配 = 全站匿名共享一份免费配额)

- `run.sh` 已带 `--proxy-headers --forwarded-allow-ips`;信任的反代地址由
  `FORWARDED_ALLOW_IPS` 配置,默认 `127.0.0.1`(反代与后端同机)。
- **Docker Compose(反代独立容器)必须填 compose 网段**(本仓
  `docker-compose.yml` 已固定 `172.28.0.0/16`,照抄;勿抄 Docker 默认池的
  `172.18.0.0/16`,CIDR 永不命中且无报错)或反代容器 IP——否则
  `X-Forwarded-For` 不被信任,所有匿名用户按反代地址共享一份每日免费配额和一个限流桶。
- CIDR 写法需 uvicorn>=0.31(requirements 已锁下界);`*` 只在信任边界完全
  可控(端口不直连暴露)时用,否则任意客户端可伪造转发头刷额度。

### 服务端 LLM 配额(2026-10-08 拍板口径;改 `.env` 后重启生效)

| 变量 | 默认 | 口径 |
|---|---|---|
| `QICOMPASS_FREE_DAILY_LIMIT` | 150 | 免费 module 每日上限,只计真烧 LLM(缓存命中不计) |
| `QICOMPASS_PAID_DAILY_LIMIT` | 500 | 付费按购买主体独立分桶,与免费互不挤兑,拦脚本滥用 |
| `QICOMPASS_REFUND_DAILY_LIMIT` | 5 | 分类退(服务商故障/截断/翻译保真失败退;禁词、合盘保真失败等用户可触发失败不退,明细见 `.env.example`)的每日退款上限,堵「构造失败免费烧 LLM」 |

### 应用内令牌桶限流(2026-12-13 TASK-32.6 / D4;改 `.env` 后重启生效)

与每日额度是两套东西:额度数「今天烧了几次 LLM」,限流挡「这一会儿请求太快」(排盘 / 合盘 /
每日这类纯计算也计)。挂在排盘、合盘、每日、问事、解读、翻译、改绑七条路由,以及官网公开排盘
`POST /api/public/chart`(`app/api/public_chart.py`,TASK-45.1)上;超限 429 `RATE_LIMITED` 并带
`Retry-After`。每个 worker 各自计数。

| 变量 | 默认 | 口径 |
|---|---|---|
| `RATE_LIMIT_USER_BURST` / `RATE_LIMIT_USER_PER_MIN` | `30` / `60` | 登录用户桶的容量 / 每分钟补充数 |
| `RATE_LIMIT_IP_BURST` / `RATE_LIMIT_IP_PER_MIN` | `60` / `120` | 匿名 IP 桶(IPv6 收敛到 /64);比用户桶宽:国内移动网络大量用户共用出口 IP |
| `RATE_LIMIT_PUBLIC_BURST` / `RATE_LIMIT_PUBLIC_PER_MIN` | `30` / `30` | 官网公开排盘端点的独立桶:只按 IP 计(访客不登录,带 token 也按 IP),与 App 的两个桶互不挤占 |
| `RATE_LIMIT_MAX_KEYS` | `50000` | 每个桶最多记多少个键;超过淘汰最久未用的键 |

七个值都必须是正整数,三个桶的容量都不能小于 10(改绑按项数扣;公开桶是任务书 45.1 的同口径
下限,在 `config.py` 单独校验),否则启动即失败。挂载清单、与额度的关系、已知边界见
`docs/后端部署设计决策.md` §3.1。

### 官网公开排盘端点 `POST /api/public/chart`(2026-12-21 TASK-45.1)

官网 knowfate.app 免费排盘器用的端点(`app/api/public_chart.py`):与 `/api/bazi/calculate` 同盘
(同一个 `compute_chart`),响应是白名单裁剪(`app/models/public_chart.py`,无 `content_hash` /
prompt 字段 / App 专用字段),不签 token、不调 LLM、不写库、不鉴权(永不 401)。限流走上表的
独立桶。CORS 来源白名单 `PUBLIC_CORS_ALLOWED_ORIGINS`(默认只有 `https://knowfate.app`;本地开发
官网加 `http://localhost:4321`),只放行 POST 与 `Content-Type` 头,中间件只对 `/api/public/` 前缀
生效。**日志不含出生信息**(官网承诺不写日志):本端点只记 request_id / hour_known / 耗时 /
错误码 / 异常帧,不记异常消息;引擎带 `content_hash` 的审计日志对公开请求关闭。测试
`tests/test_public_chart.py` + `tests/test_rate_limit.py`。

### LLM 监控(2026-10-09 A 档 + 10-10 鉴权收口)

- 告警:当前 UTC 小时桶调用数 ≥ `QICOMPASS_LLM_ALERT_MIN_CALLS`(默认 5)
  且失败率 ≥ `QICOMPASS_LLM_ALERT_FAILURE_RATE`(默认 0.5)→ ERROR 日志
  `ALERT llm_failure_rate`(进程内 10min 节流,多 worker 独立);恢复打
  `ALERT_RESOLVED llm_failure_rate`。无外部推送通道(不引入新依赖的代价),
  靠日志平台 grep / hook 该锚点。
- 出口:**`GET /api/health/llm` 需要 Bearer token**——未配置
  `QICOMPASS_LLM_HEALTH_TOKEN` 时端点整体 404(fail-closed,不暴露存在性);
  配置后须带 `Authorization: Bearer <token>`(token 仅 ASCII、无首尾空白,
  违者启动即拒)。该端点暴露 provider 身份/按模块调用量/provider 原始错误片段
  (URL 已脱敏),只限运维本人查:
  `curl -H "Authorization: Bearer $QICOMPASS_LLM_HEALTH_TOKEN" .../api/health/llm`

### 轮换 `JWT_SECRET_KEY` 的影响

所有已发登录 JWT 立即失效,用户需重新登录;服务端无需清理任何存储(解读
缓存按 content_hash 寻址,与 JWT 无关;context_token 机制已于 2026-12-04
D4 B1 S4 删除)。
