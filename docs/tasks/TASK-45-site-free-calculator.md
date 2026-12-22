# TASK-45 免费八字排盘器上线(S09 公开端点 + S10 排盘器 + 日主查询)

> 2026-12-21 来源:用户给的 6 条 SEO 原则走查。最大短板是**搜索量最大的那一页没有工具**:首页 H1 写着「Free BaZi Calculator」,排盘器页却是「即将开放,留下邮箱」的占位页,点进来的人会立刻跳回去。
> 规格基础是 `docs/官网实现-slices/S09-后端公开排盘端点.md` 和 `S10-排盘器完整版.md`,**本任务书只写与规格不同或规格没写到的地方**,其余照规格做。
> 范围:backend + 官网,Linux 即可。优先级 P1。**与 TASK-46(生肖页)并行做**(用户 2026-12-21 拍板)。
> 含真人步骤:标题 / 描述 / 隐私政策新句子交用户过目;后端部署由用户执行。

## 背景:规格写于 2026-11-24,之后这些事变了

| 规格原文 | 现在的情况 | 本任务的处理 |
|---|---|---|
| S09:`GET /api/public/chart?d=…&t=…`,便于 CDN 缓存 | uvicorn 每个请求写一行 access log(`backend/docker-compose.yml` 注释),GET 参数里的出生日期、时间会落进服务器日志 | **改成 POST JSON**(见 45.1) |
| S09:限流自己写令牌桶,30 次/分钟 + 500 次/天 | 2026-12-13 已有应用内限流(`app/core/rate_limit.py` + `app/api/rate_limit.py`,TASK-32.6) | 复用现有限流,不另写 |
| S09 验收:跑 `tests/test_context_binding.py` 做回归 | 该测试已随 context_token 机制整体删除(D4 B1 S4) | 改为后端全量测试 + `check.py` |
| S10:排盘器页 JSON-LD 加 `WebApplication` + `HowTo` | Google 2023 年起不再展示 HowTo 富结果 | 只加 `WebApplication`,不加 HowTo |
| S10:无 JS 时用 Cloudflare Pages Function 服务端渲染,或显示「需要 JavaScript」 | 官网是本机构建直传,没有 Functions | 选后者(见 45.3) |
| S10:城市数据人口 ≥ 15 万 + 全部首都 | `cities.sqlite` 有 `population` 列;但城市名只有简体 `name_zh` 和英文 `name_en`,没有繁体 | 繁中页不显示简体城市名(见 45.2) |
| — | 排盘器页标题、首页标题要改成「免费工具」的写法(TASK-44 有意留到工具上线时再改) | 45.5 |

## 45.1 后端公开端点 `POST /api/public/chart`

照 S09 做,改动如下:

1. **POST,请求体复用 `BaziCalculateRequest`**(`backend/app/models/bazi.py`,未知字段 422 的行为一并沿用)。不加 `Cache-Control`。
2. **与 App 同盘**:与 `POST /api/bazi/calculate` 共用同一个计算函数(抽共享函数,禁止复制粘贴);UTC 偏移按 D2 由服务端按 IANA 时区解析。
3. **响应裁剪**沿用 S09 第 3 条,另外加上 TASK-46 生肖查询要用的字段:年支生肖、按春节算的年份(与立春不一致时)、立春日时辰未知导致的年柱歧义标记——这些 `/api/bazi/calculate` 已经有,原样透出即可。**不返回** `content_hash`(测试锁)。
4. **限流**:挂现有机制,按 IP 计,但用**独立的桶**,官网流量不挤占 App 排盘的额度。新阈值变量 `RATE_LIMIT_PUBLIC_BURST` / `RATE_LIMIT_PUBLIC_PER_MIN`,和现有五个变量一样启动时校验正整数(容量 ≥ 10),`backend/conftest.py` 置大值,限流测试 teardown 还原。不另做按天上限。
   - CLAUDE.md「应用内限流守护栏」的三处要同步:`docs/后端部署设计决策.md` §3.1 挂载清单、`backend/tests/test_rate_limit.py` 的 `RATE_LIMITED_ROUTES`、CLAUDE.md 里「目前七条」改为八条。
   - 不鉴权,不得返回 401。
5. **CORS**:用 Starlette 自带的 `CORSMiddleware`(FastAPI 依赖里已有,不算新依赖),允许的来源从环境变量读,默认只有 `https://knowfate.app`;本地开发加 `http://localhost:4321`。只允许 POST 和 `Content-Type` 头,预检缓存 `max_age=86400`。非白名单来源不返回 CORS 头(测试锁)。
6. **日志里没有出生信息**:access log 不含请求体;应用自己的日志(含报错路径)也不得写出生日期、时间、经纬度。写一条测试:用 `caplog` 跑一次正常请求和一次 422 请求,断言日志里找不到输入的日期与时间串。
7. `lunar_python` 用 `run_in_threadpool` 包;参数非法 → 422 结构化错误,不猜默认值。

**验收**(在 S09 验收基础上替换 / 增补):
- 同一输入,公开端点与 `/api/bazi/calculate` 的四柱、十神、藏干、纳音、长生、大运、喜忌、神煞、真太阳时修正量**逐字段相等**:取现有对盘用例 ≥ 10 个,其中至少包括时辰未知、立春当天、23:30 出生、南半球、从格各一个。
- 1992-04-18 09:30 北京 男 → 壬申 甲辰 甲子 己巳,首步大运乙巳。
- 响应里没有 `content_hash`;超限 429 带 `Retry-After`;非白名单来源没有 `Access-Control-Allow-Origin`。
- 后端全量 pytest 全绿;`python3 tools/check.py` 命中项全过。

## 45.2 城市数据

- 新脚本 `tools/export_site_cities.py`:从 `ios/QiCompass/QiCompass/Resources/cities.sqlite` 导出人口 ≥ 15 万的城市和全部首都(英文名、简体名、国家、一级行政区、经纬度、IANA 时区)。确定性:同输入同字节;带 `--check`。在 `tools/check.py` 加映射(改了脚本或 `cities.sqlite` 就跑 `--check`),同步更新 CLAUDE.md 的检查入口说明。
- 搜索逻辑照 iOS `CitySearchEngine.swift`(前缀匹配优先、包含匹配其次、同层按人口排序),键的归一化照 `normalizeKey`。用 `tools/city-data/golden_queries.json` 写一个 node 测试:期望城市在导出子集里的条目,网页搜索结果第 1 名必须命中(与 iOS 同一份金标准,防止两端排序漂移)。
- 首屏不加载城市数据,用户第一次点开城市框时再加载;报告里写清文件大小(压缩前后)。
- **繁中页不显示简体城市名**(库里没有繁体名,也不为此引入简繁转换库):繁中页列表显示英文城市名 + 繁体国家名(国家名从 `tools/city-data/countries_zh.tsv` 取,没有繁体的在实施记录里列出);搜索仍可以输入简体、繁体常见写法或英文。

## 45.3 排盘器页面

照 S10 第 1–10 条做,改动如下:

- **无 JS**:显示「需要启用 JavaScript」的说明(`<noscript>`),不做 Pages Function。
- **带参数网址不被收录**:`robots.txt` 已禁止抓取 `?d=` `?t=` `?c=` 网址,canonical 指向不带参数的网址;S06 的客户端 noindex 机制保留。
- **JSON-LD**:加 `WebApplication`(`applicationCategory`、免费 `offers` 价格 0、语言),保留现有 FAQPage;不加 HowTo。
- **结果区里的链接**:日主 chip → 对应日主页;生肖 chip → `/{lang}/zodiac/{animal}`(TASK-46 的新网址,分区上线前按可达性规则自动灰显);十神、神煞照规格。
- **App 入口**:结果区「The reading」锁框里的 CTA 用现有 `NotifyOrAppStore` 组件——App 上架前是留邮箱,上架后自动变 App Store 按钮。
- **性能**:Lighthouse 移动端 Performance ≥ 90、LCP < 2.5 秒(英文页和繁中页各测一次,写进报告);排盘器脚本只在排盘器页和日主查询页加载。
- 红线不变:浏览器端零历法计算;出生数据不写 localStorage / cookie。

## 45.4 日主查询 `/{lang}/day-master-calculator`

- 照 S10 第 8 条:独立页 + 日主页右栏小工具,只填出生日期,调同一个端点(时辰未知)取日柱,结果显示日主、对应日主页的链接和该页「In short」那一句。
- 说明一行:23:00–24:00 出生的人日柱属于次日,需要用完整排盘器确认。
- 打开 `launch.json` 的 `dayMasterFinder`(与页面同一次改动)。
- 页面本身要有独立内容(什么是日主、怎么查、查到之后读什么,带 FAQ 和锚点),不是只有一个表单。

## 45.5 标题、描述、首页(交用户过目)

草稿,长度都已核对(标题 ≤ 60,英文描述 140–160,繁中描述 60–90):

| 位置 | 草稿 |
|---|---|
| 英文排盘器标题 | `Free BaZi Calculator: Four Pillars & Five Elements Chart`(56) |
| 英文排盘器描述 | `Free BaZi calculator: enter your birth date, time and city to see your Four Pillars, Day Master, Ten Gods and Five Elements on True Solar Time. No sign-up.`(155) |
| 繁中排盘器标题 | `免費八字排盤:四柱命盤、五行與十神,真太陽時修正` |
| 繁中排盘器描述 | 现有描述改为已开放的写法,并写明「免註冊」 |
| 英文日主查询标题 | `Day Master Calculator: What Is My Day Master?`(45) |
| 英文首页标题 | `Free BaZi Calculator & Chinese Astrology Birth Chart`(52;替换 TASK-44 的过渡标题) |
| 首页 hero | 按 S10 第 9 条换回排盘表单 |

另需用户过目:隐私政策(en / zh-hant)新增一句——排盘器把出生信息发到我们的服务器计算,不保存、不写日志、不用于其他用途。

## 实施顺序与用户步骤

1. 45.1 后端先做完、合入 main。
2. **用户部署后端**:`backend/deploy.sh <user@host>`(含 hash 自检和 AI 自检);部署后用 `curl` 从 `https://knowfate.app` 来源发一次预检和一次请求确认 CORS。
3. 45.2–45.5 官网部分合入后,用户按上线手册部署官网。
4. App 上架后(另开小任务):加 Smart App Banner(`apple-itunes-app` meta,需要 App ID),`NotifyOrAppStore` 切换到 App Store 链接。

## 验收(汇总)

- S09 / S10 验收清单中未被上面改动替换的条目全部满足。
- 后端全量 pytest、`python3 tools/check.py --all` 全过(城市库 NOT-RUN 为已拍板,可以保留)。
- `cd site && npm run build` PASS;node 测试(含城市金标准测试)全过。
- 浏览器 Network 面板:除排盘端点和同站静态文件外没有其他请求;接口 429 / 5xx / 断网时显示可重试的说明,不显示假数据。
- 用一个 Playwright 走查脚本(手动运行,放 `site/tests/`):英文和繁中各排一次盘、各查一次日主、模拟一次 429。

## 全局约束

- 开工前读 CLAUDE.md 全文;动 UI 前读 `DESIGN.md`。
- 不加依赖(`CORSMiddleware` 属于已有的 Starlette)。
- 错误显式传播;提交三段式。
- 八字计算只走后端;`setSect(1)`;大运跳过 index=0。

## 实施记录

### 45.1 后端公开端点(2026-12-21)

分支 `task45`(基于 origin/main `0fb72ab`),两个提交:`b61f6a0` feat + `f3fb480` fix(双 review 修复)。

**做了什么**

- `POST /api/public/chart`(`backend/app/api/public_chart.py`):与 `/api/bazi/calculate` 经同一个 `context_assembler.compute_chart`(钟面 → 绝对时刻 → `BaziEngine.calculate`,`setSect(1)`,大运跳过 index=0)排盘,`run_in_threadpool` 包;不签 token、不调 LLM、不写库、不鉴权。
- 请求体 `PublicChartRequest`(`backend/app/models/public_chart.py`):继承 App 的 `BaziCalculateRequest`(未知字段 422 等校验全部沿用),另禁 `utc_offset_seconds`(见下方偏离 1)。
- 响应 `PublicChartResponse` 白名单(`extra="forbid"` + `from_engine_result` 显式挑字段,19 个字段):`true_solar_time` / `true_solar_offset_minutes` / `pillars`(干支、十神、藏干、纳音、长生、旬空)/ `element_balance` / 喜忌六字段(`favorable_elements` / `unfavorable_elements` / `day_master_strength` / `pattern_hint` / `tiaoshou_applied` / `xiji_method`)/ `shensha` / `shensha_incomplete` / `luck_pillars` / `year_branch_zodiac` / `lunar_new_year_year` / `pillar_ambiguity` / `clock_time_pillars` / `dst_flags` / `calc_rule_snapshot`。没有 `content_hash`(错误体里也没有)、`utc_offset_seconds`、命宫 / 身宫 / 胎元、`anchor_sentence`、`meta` / `ten_god_weights` / `useful_god_candidates`、生肖关系、`born_before_lichun`、`past_node`、`current_*`、`boundary_warning`。不加 `Cache-Control`。
- 限流:第三个桶 `app.state.rate_limit_public`,依赖 `rate_limit_public`(不看 Authorization,恒按 IP 计,键 `public:<摘要>`);新变量 `RATE_LIMIT_PUBLIC_BURST`(默认 30,下限 10)/ `RATE_LIMIT_PUBLIC_PER_MIN`(默认 30);`startup ok` 日志末尾多了 `rate_limit_public=<容量>/<每分钟>`。
- CORS:`PublicApiCorsMiddleware`(`backend/app/main.py`,Starlette `CORSMiddleware` 子类):来源白名单 `PUBLIC_CORS_ALLOWED_ORIGINS`(默认只有 `https://knowfate.app`),只放行 POST 与 `Content-Type` 头(Starlette 会把 CORS 安全清单的 Accept / Accept-Language / Content-Language 一并列出,浏览器本来就不为它们预检),预检 `max-age=86400`,非白名单来源预检与实际请求都不返回任何 `Access-Control-*` 头。
- 日志不含出生信息:本端点只记 `request_id` / `hour_known` / `dst_flags` / 耗时 / 错误码 / 异常类型与帧(`_frames_only`,不记异常消息);422 路径记一条只含字段名 + 错误类型的 warning(`public.chart.invalid`);引擎里带 `content_hash` 的四条审计日志对公开请求关闭(`compute_chart(..., audit_log=False)`——`content_hash` 是出生信息的无密钥 sha256,拿到日志即可枚举反推)。任何异常都在路由层收口成脱敏 500,不落到全局兜底 handler 的 `logging.exception`。
- 文档:`docs/后端部署设计决策.md`(§3 表两行、§3.1 挂载清单与说明、新增 §3.2、§5 发版提示)、`backend/.env.example`、`backend/README.md`、`CLAUDE.md` 限流守护栏三句(八条路由 / 七个变量 / 六个阈值)。

**偏离任务书的地方与理由**

1. 请求体是 `BaziCalculateRequest` 的子类、禁 `utc_offset_seconds`(任务书写「复用」):D2 规定偏移永远来自服务端响应、不从表单来;官网表单没有存档偏移可回传,端点只排一次盘,所以偏移恒由服务端按 `timezone` 解析。带了偏移 → 422(测试锁)。
2. 响应比 S09 第 3 条多带了 `true_solar_time` / `clock_time_pillars` / `dst_flags` 与喜忌块的后三个字段(`pattern_hint` / `tiaoshou_applied` / `xiji_method`):设计稿 `calculator.html` 的「True Solar Time ≈ 09:16 (−14 min) · still 巳时」要渲染修正后的钟面与「是否跨时辰」,浏览器零历法计算的红线下只能后端给(`clock_time_pillars` 也是真太阳时跨时辰 / 跨日的唯一结构化信号);夏令时跳过段 / 重复段不改成结构化码官网没法本地化提示;喜忌六字段是引擎 `compute_xiji` 的整块输出,拆开只取三个反而随意。
3. CORS 中间件按 `/api/public/` 前缀收窄(任务书预期全局挂 + 写清判断):全局挂会顺带给 `/api/*` 其他路由对 `knowfate.app` 来源放开跨域读(带 `Content-Type` 的 POST),收窄后其他路由与改动前逐字节一致(测试锁 `/api/bazi/calculate` 对白名单来源不带任何 CORS 头)。
4. 任务书没要求、但为了「不写日志」这句话成立而做的:引擎 `audit_log` 门控(否则每次公开请求都会写一条带 `content_hash` 的 `bazi.xiji` / `bazi.shensha` 审计行);路由层三层脱敏边界(路由函数 `except Exception`、`_PublicRoute` 的 422 日志与响应序列化守卫)。
5. 部署文档多加了一个 §3.2 小节(任务书只要求 §3.1 / §5 提一句):CORS / 隐私 / curl 验证需要一个能被发版人找到的位置。

**自定项**

- 环境变量名:`PUBLIC_CORS_ALLOWED_ORIGINS`(逗号分隔的 Origin;启动期校验形态,大小写不敏感、默认端口省略——与浏览器发 Origin 头的形态一致)。
- 公开桶默认 30 / 30(沿用 S09 规格的「30 次 / 分钟」;每个 worker 各自计数,`WEB_CONCURRENCY=2` 时实际 60)。
- 响应组装 / 序列化 / 引擎外的内部错误复用错误码 `BAZI_CALCULATION_FAILED`(500),文案「公开排盘失败(内部错误,按 request_id 查服务端日志)」。
- `tools/check.py` 的 `context-assembly` 映射**没有**加 `backend/app/api/public_chart.py`(任务书限定 CLAUDE.md 只改限流那几句,两处要同步改,留给主 agent 决定;`backend-tests` 已覆盖)。

**测试**

- `cd backend && python3 ../tools/backend_python.py -- -m pytest -q` → **2076 passed**(基线 1974,新增 102:`tests/test_public_chart.py` 94 条新文件,`tests/test_rate_limit.py` 58 → 66)。
- `python3 tools/check.py` → backend-tests / prompt-sync / context-assembly / rule-version / commit-format 五项全 PASS。
- 验收落点:10 条 upstream 对盘夹具(EightCharTest 7 + YunTest 3)直接对柱 / 首步大运 + 与 App 端点逐字段相等;另 18 个输入逐字段相等(含时辰未知、立春当天、23:30、南半球 Sydney / São Paulo、从格、西偏、夏令时跳过段、农历新年口径不一致);1992-04-18 09:30 北京男 → 壬申 甲辰 甲子 己巳、首步大运乙巳;无 `content_hash`;429 带 `Retry-After`;非白名单来源无 CORS 头(预检 / 实际各一条);永不 401;日志测试覆盖 200 / 422 / 引擎 500 / 组装 500 / 非 BaziError 500 / 序列化 500 六条路径。

**双 review(Three Check + code-review-expert 交替,5 轮收敛)**

| 轮 | Three Check | code-review-expert |
|---|---|---|
| 1 | 3 项:非 BaziError 异常会落到全局 `logging.exception`(改 `except Exception` 全量收口);Origin 配 `:443` 静默永不匹配、端口不可解析时报错不带变量名(拆 `_normalize_origin`);两处手写小限流器样板(收成 fixture) | 1 项 P2:响应**序列化**失败(`ResponseValidationError` / `PydanticSerializationError`)漏在脱敏边界外(`_PublicRoute` 增守卫,转带 CORS 头的 500) |
| 2 | 2 项 🟢:10 条夹具补「公开 vs App 逐字段」对拍;`.env.example` 补 Origin 归一说明 | 0 |
| 3 | 1 项 🟡:非白名单预检仍带 `Allow-Methods` / `Max-Age` / `Allow-Headers`(Starlette 原生),与「不返回任何 CORS 头」不符 → 覆写 `preflight_response` 摘头,测试收紧为「没有任何 `Access-Control-*`」 | 1 项 P3:一处测试 docstring 不准;补「有效 JWT 照常 200」用例 |
| 4 | 2 项 🟢:`_isoformat_whole_second` 的理由写成 iOS;导入未按字母序 | 0 |
| 5 | 0 | 0 → 收敛 |

累计:Three Check 发现 8 / 修复 8,code-review-expert 发现 2 / 修复 2;无互相矛盾的结论。

**给用户的提示(部署)**

- 服务器 `.env` **不必加**任何变量:`RATE_LIMIT_PUBLIC_BURST` / `RATE_LIMIT_PUBLIC_PER_MIN`(默认 30 / 30)与 `PUBLIC_CORS_ALLOWED_ORIGINS`(默认 `https://knowfate.app`)不配即生效。要放行别的来源(如 Cloudflare Pages 预览域名 `*.knowfate-site.pages.dev`)或调阈值再加,改了 `.env` 须重建容器(`deploy.sh` 会 `--force-recreate`)。
- 部署后(`backend/deploy.sh <user@host>`)核对 `startup ok` 行末尾有 `rate_limit_public=30/30`,然后:
  ```
  # 预检(期望 200 + allow-origin: https://knowfate.app / allow-methods: POST / max-age: 86400)
  curl -s -o /dev/null -D - -X OPTIONS https://api.knowfate.app/api/public/chart \
    -H 'Origin: https://knowfate.app' -H 'Access-Control-Request-Method: POST' \
    -H 'Access-Control-Request-Headers: Content-Type' | grep -i access-control
  # 实际请求(期望 200 + allow-origin)
  curl -s -X POST https://api.knowfate.app/api/public/chart -H 'Content-Type: application/json' \
    -d '{"birth_datetime":"1992-04-18T09:30:00","timezone":"Asia/Shanghai","gender":"male","longitude":116.4074}' \
    -H 'Origin: https://knowfate.app' -D - -o /dev/null | grep -i access-control-allow-origin
  # 非白名单来源(期望输出 0)
  curl -s -o /dev/null -D - -X OPTIONS https://api.knowfate.app/api/public/chart \
    -H 'Origin: https://evil.example' -H 'Access-Control-Request-Method: POST' | grep -ci access-control-
  ```
- 官网侧(45.3)两条约束:fetch 只打 `POST /api/public/chart`、出生信息只在 JSON 请求体里——**不要放进 URL 查询串**(uvicorn access log 记查询串;这正是规格 GET 改 POST 的原因);请求不带 `Authorization` 也行,带了也按 IP 计。
- 45.4 日主查询 / 46.5 生肖查询用同一端点时,请求仍须带 `timezone` 与 `longitude`(模型必填,不默认 UTC+8);时辰未知走 `hour_known=false`,立春日年柱不确定时看 `pillar_ambiguity.year` 与 `year_branch_zodiac=null`。

### 45.2 城市数据(2026-12-21)

分支 `task45`,提交 `7e379420`。

- `tools/export_site_cities.py`(纯标准库):`cities.sqlite` → `site/src/data/cities.json`(人口 ≥ 15 万的 4034 城 + 补入首都 83 = **4117 城 / 243 国 / 327 个时区 / 13430 个搜索键**;字段按产物 `_meta.columns`:geoname_id / 英文名 / 简体名 / 国家码 / 一级行政区英文名 / 纬度 / 经度 / tz_index / 人口 / search_keys;cities 按 geoname_id 升序、一城一行)+ `site/src/data/site-countries.json`(en 252 / zh-hant 261 个国家展示名);`--check` 重算逐字节比对。统一入口 `site-cities-data`。
- **文件大小**:原始 562,952 B(550 KB)/ gzip-9 201,442 B(197 KB)/ brotli-11 158,452 B。首屏不加载,第一次点开城市框(或带参网址要解析城市)才 fetch。
- 首都判定:`cities.sqlite` 没有 feature_code,来源是 `tools/city-data/capitals.tsv`(GeoNames countryInfo.txt 第 6 列,244 条:去掉已解体的 AN / CS,KZ 照库写 Astana);按「同国家码 ∩ 名字类搜索键 / 主名 / 英文名 = 首都名」解析,多条取人口最大;解析不到的必须登记在 `KNOWN_UNMATCHED_CAPITALS`(目前只有帕劳 Melekeok),新出现的直接报错点名。
- 另两张静态表:`admin1_en.tsv`(admin1CodesASCII.txt 3803 条;库里的 admin1_name 是「中文优先」,英文站用不上)、`countries_zh_hant.tsv`(CLDR 49 zh-Hant territories 261 条;HK / MO 沿用「中國香港 / 中國澳門」口径)。
- **没有繁体名的国家**:只有 AN(Netherlands Antilles)/ CS(Serbia and Montenegro)两个已解体代码——城市库里的城市已归到后继代码(CW / BQ / RS / ME / XK),导出脚本校验「子集里出现的国家码都有繁体名」,页面上不会缺。
- 网页搜索 `site/src/lib/city-search.mjs` 是 iOS `CitySearchEngine` 的 JS 复刻(匹配质量前缀 > 包含 > 人口降序 > 汉字查询中国优先 > geoname_id;归一化同 `normalize_key`:`is_cn` 列就是 `country_code == "CN"`,与 JS 的 `cc !== "CN"` 等价)。`site/tests/city-search.test.mjs` 读同一份 `golden_queries.json`:105 条里期望城市落在子集的 98 条,网页第 1 名 / 前 top 名逐位一致(开发期另按 geoname_id 对拍 top-30 全序 0 差异)。
- 繁中页列表显示**英文城市名 + 英文一级行政区 + 繁体国家名**(如「Beijing · Beijing, 中國」),不显示简体城市名;搜索可输入简体 / 繁体 / 拼音 / 英文(四类搜索键都在)。

### 45.3 排盘器页面(2026-12-21)

提交 `806c398c`。架构与红线见 CLAUDE.md「排盘器 / 日主查询页」一条(`CalculatorPage.astro` / `calculator-view.mjs` / `calculator-data.mjs` / `scripts/calculator.ts` / 两页共用件 `scripts/{city-autocomplete,public-chart,calc-form}.ts` / `calculator.css`)。城市数据体积见 45.2;无 JS 显示「需要启用 JavaScript」(`<noscript>`),不做 Pages Function;JSON-LD 只加 `WebApplication`。

**偏离任务书 / 设计稿的地方与理由**

1. **锁框 CTA** 用任务书指定的 `NotifyOrAppStore` 两态组件(`source="calculator-reading"`:上架前邮箱表单 / 上架后 App Store 徽章,随 config.mjs 自动切);`cta.notifyForm=false`(2026-12-17 拍板:Buttondown 列表未建)且未上架时该组件只剩一句静态「即将上线」,锁框里就没有可点的下一步——这一态再补一个直指 `/{lang}/app` 的按钮(「Read chapters 1–2 free / 免費讀第 1–2 章」),上架后按钮消失、只剩徽章。
2. **半夜问题做成三态**(否 / 是 / 不确定;设计稿只有「不知时辰」一个勾选):D3 的日柱歧义判据是 `late_night` 三态 × 真太阳时偏移的区间测试,不问会把一半日期判成「日柱不确定」。
3. **en 页藏干行的十神同时带英文名与简体名**两个 span,窄屏只显示两个字的简体名(英文名 nowrap 会把四柱表撑出视口,390 宽实测被撑到 573)。
4. **大运横轴不标顺逆**:方向要由年干与性别推,浏览器零历法计算,接口也没有方向字段。
5. **繁中页英文城市名 + 繁体国家名**(任务书 45.2 已定):城市库没有繁体城市名,不为此引入简繁转换库。

**性能**(Lighthouse 移动端,本机 programmatic API,两轮):en 排盘器 98 / 100(LCP 1.20 / 1.35 s)、zh-hant 排盘器 100 / 100(LCP 1.35 s)。

**字体**:数据岛与文案带进新字(繁体国家名 / 术语 / 界面字),按链重建 `knowfate-sc` / `knowfate-tc`(TC 603KB,超 600KB 预算,TASK-48 在拆片)与 OG 图。

### 45.4 对 timezone / longitude 的处理(2026-12-21)

提交 `f391b5e4`。日主查询(`/{lang}/day-master-calculator` 独立页 + 20 个日主页的右栏小工具)与排盘器同一端点 `POST /api/public/chart`、`hour_known=false`。

- **为什么不是「只填日期」**(任务书 / 规格 S10 第 8 条的写法):端点的 `timezone` 与 `longitude` 是必填(45.1 契约,不默认 UTC+8);而日柱能否确定取决于真太阳时偏移——`late_night` 三态 × 真太阳时 offset 的区间测试(`true_solar_time.day_pillar_ambiguous`)。不填出生地只能用假坐标,半夜那一问的答案会在一半日期上被判成「不确定」(日柱置 null、页面诚实留白)。所以出生地必选、半夜问题必答;`late_night` 照常传。
- **性别**:端点的 `gender` 必填,但它只决定大运顺逆,与日柱无关——固定送占位值 `female`(不改 45.1 的请求契约,响应里的 `luck_pillars` 不读)。
- **右栏小工具的代价**:20 × 2 个日主页多加载一个 ~3KB 的查询脚本 + 懒加载城市数据;右栏实例不改所在页网址(日主页的规范网址);无 JS 时提交按钮 disabled 并给一行说明(原生提交只会带参重载日主页、什么也不出)。精简数据岛只带天干 / 五行 / 日主表 / 表单·结果·错误三组文案(en 日主页不背纳音 / 长生 / 神煞的简体键进 SC 字体)。
- **OG 图沿用 `calculator` 类型**(未新增 OG 类型)。23:00–24:00 的说明一行在页头导语与问答里。
- `launch.json` 的 `dayMasterFinder` 与页面同一次改动打开;规划路由登记在 `tools/check_site_content.py` 的 `KNOWN_STATIC_ROUTES`(任务书写的 `check_site_seo.py`)。

### 45.5 标题、描述、首页(2026-12-21)

提交 `02850388`。标题 / 描述按任务书草稿(繁中排盘器描述、日主查询两条繁中为本次起草)——**仍待用户过目**。

- 首页 hero `QuickBirthForm`:原生 GET → `/{lang}/bazi-calculator?d=&t=&c=[&nt=1]`;性别首页不问(排盘器回填后被点名,不自动排);首页零 JS、不加载城市数据。页头按钮锚点 `#notify` → `#app`(邮箱表单现在在首页 App 区)。
- CTA:`CtaInline` / `CtaPanel` / `ArticleLayout` 新增 `calculatorCta`(默认 true):排盘器上线后的 prelaunch 态也直指排盘器并用 live 态文案;合盘两页传 false(它们的 CTA 说的是 App)。`features.calculator` 开关从此只管这些 CTA 的目标,排盘器页与首页速填表单不受它控制。
- 隐私政策(en / zh-hant)§2 新增「Web calculator / 網頁排盤器」一条(只计算、不保存、不写日志、不作他用);事实源 `tmp/app-store-launch/privacy-policy.md` 同步。
- 上线顺序与走查步骤记在 `docs/官网-上线操作手册.md`(先发后端、构建不带 `PUBLIC_API_BASE_URL`、发版前重跑默认构建)。

### 双 review 循环(2026-12-21 ~ 12-22,Three Check + code-review-expert 交替,6 轮收敛)

对 `ceea5a5..HEAD`(45.2–45.5 的 5 个提交)做循环审查,修复全部落在工作区(未提交)。累计:Three Check 发现 31 / 修复 31,code-review-expert 发现 12 / 修复 10(2 项有意延后,见下);两个 skill 没有互相矛盾的结论。每轮末尾 `python3 tools/check.py`(除 city-db 本机无 GeoNames 缓存的 NOT-RUN)与 `npm run build` 全绿;node 测试 127 条、走查 `calculator_visual.py` 71 项全过。

| 轮 | Three Check | code-review-expert |
|---|---|---|
| 1 | 19 项:两项中等——**同名同国的城市在「看完整命盘」带过去 / replaceState 后刷新时被静默换掉**(`c` 只带「城市, 国家」,Springfield, Massachusetts 落到密苏里州那座,时区都不同);**繁中错误态掉系统字体**(只在错误文案里出现的 檢 / 秒 / 逾 不在 TC 子集——文案留在 JS 里时落在两个入口 chunk 共享的传递依赖 chunk,字体脚本只扫 HTML 与页面直接引用的脚本,`check_site_glyphs` 也只看 HTML,守护栏看不见)。其余:422 后端原文进页面文案;`calculator.ts` 用 `textContent` 换按钮文案抹掉 `.seal-dot`;rail 小工具无 JS 时可提交、在设 `dateInput.max` 前就 return;`utcOffsetLabel` 对 UTC+0 返回 null;自动补全防抖期内回车选中上一轮结果;429 倒计时计时器不存句柄;`fetchPublicChart` 丢弃底层异常;导出脚本「都走索引」的注释失实(`key = ?` 是 BINARY 比较,实际 `SCAN search_keys`);任务书缺 45.2–45.5 实施记录且代码注释引用了不存在的章节;锁框 CTA 偏离未记录 + 死导入;`CtaPanel` 同一段 JSX 重复;`calculator.css` 三条规则与 global.css 重复;`ArticleLayout` 新 prop 的 JSDoc 挤掉默认插槽的注释;config / QuickBirthForm / index 注释仍写「锁框版」「随 features.calculator 翻回」;走查脚本 `--screens` 默认写死个人目录、循环体内 import、未用参数、rail 实例零覆盖 | 10 项:P2 两页脚本重复的表单 / 错误态 / 倒计时小件(已经漂移过一次)→ 抽 `scripts/calc-form.ts`;`city-autocomplete.ts` 一个模块管 combobox + 端点 fetch + noindex(SRP)→ 拆 `scripts/public-chart.ts`。P3:`.then()` 无 `.catch`;魔数(单列断点 1000、Retry-After 兜底 30);字段错误没和控件关联(aria-describedby / aria-live);走查脚本函数内 import;导出脚本 sqlite 连接异常路径不关;`showFieldError` 三层嵌套三元;延后 2 项(见下) |
| 2 | 6 项:防抖期每个键都收起列表会闪 → 只作废键盘选中;`exact` 只看「查询词等于某个搜索键」,只写 London / Springfield 也会自动排 → 改成「套上提示后没有别的时区的同名候选」才 exact(同名同时区的别名键不算);解析不出唯一城市时错误句说「从列表里选」但列表没开 → `open()`;文档 / 注释滞后 3 处 | 1 项:防抖期旧选项 `aria-selected` 残留 |
| 3 | 3 项:hero 换速填表单后 `.hero-cta` CSS / 遥测 "hero" 槽位 / `#notify` 注释成死代码;`.field-error:empty { display:none }` 让上一轮加的 aria-live 不生效(区域在写入前不在无障碍树)→ 不占位但留在树里;隐私政策事实源里混入内部任务号 | 1 项:CLAUDE.md「当前阶段」仍写二期排盘器未开工 |
| 4 | 1 项:走查脚本 docstring 丢了一句;另做了一轮真实浏览器边界探测(残缺参数 / 垃圾城市 / 携带无性别 / 未来日期上限 / 数据岛可解析 / robots / noindex),全部符合预期 | 0 |
| 5 | 2 项(全量静态扫):global.css 第 11 节标题仍写「一期锁框版」;NotifyOrAppStore 的 source 示例是不再存在的 `calculator-lock` | 0 |
| 6 | 0 | 0 → 收敛 |

**有意延后(不算未修缺陷,等用户拍板)**

1. `features.calculator === "off"` 的 CTA 分支(回 Library、prelaunch 文案)自开关恒为 `"on"` 起不可达。开关是规格 S10 第 9 条的切换点,留着当 kill-switch(只管知识页 CTA 的目标,排盘器页与首页速填表单不受它控制——config.mjs 注释已写明);要删的话连带 `labelPrelaunch` 一批文案与三处 `calcOn` 判断,建议另开小任务。
2. `site/tests/test_faq_ids.py` L' 组用正则解析 .astro 源码锁问答 id,对含转义引号的文案脆弱;有「夹具自检失败」断言兜底,且项目要求纯标准库,暂不换成 AST 方案。

**循环里定下来的几条口径(CLAUDE.md 已同步)**

- 客户端渲染的文案一律经页面数据岛下发,脚本不 import 文案表(字体链只看 HTML ∪ 页面直接引用的脚本);`strings` 的键递归转义,接口枚举键(如 `时柱`)不进字体。字体链按序重建过一次:TC 子集恰好只多 檢 / 秒 / 逾 三个字(603.4 KB,仍超 600KB 预算,TASK-48 拆片),SC 子集逐字节不变。
- 出生地参数 `c` 写「城市, 一级行政区, 国家」;`resolvePlaceText` 的 `exact` = 无歧义(同名且**不同时区**的候选才算歧义),不 exact 不自动排、列表按原文搜出来让用户挑。
- 422 的后端校验原文只进 `console.warn`,页面文案说人话;底层 fetch / 解析异常同样留一条 `console.warn`(不静默丢弃)。
- 右栏小工具的提交按钮无 JS 时 disabled + `<noscript>` 一行说明;三种实例(排盘器 / 独立页 / 右栏)的出生日期上限都由脚本设为访客当天。
- 字段错误槽位 `aria-describedby` 关联控件、`aria-live="polite"` 播报。

### 合并 main 与第二轮双 review(2026-12-22)

分支提交一览(相对 main):`7e37942` 45.2 / `eeffd15a` inkIn 热修(主 agent 已单独合 main `63d03704`)/ `806c398` 45.3 / `f391b5e` 45.4 / `02850388` 45.5 / `f3f3db2` 走查补繁中截图 / `6eb278b` 第一轮双 review 修复 / `43bf7a59` **Merge main(`47ffba86`)** / `81d8b052` 第二轮修复 / `4bd45344` 字体生成物 / `a3e9427b` 第二轮修复(续)。**未合 main、未 push。**

**合并 main 的适配(TASK-48 繁体字体拆片)**:冲突只在生成物(`coverage.json` / `knowfate-tc.woff2` / `og/manifest.json`),按新链重跑(`npm run build` → `build_site_fonts.py` → `build_site_og.py` → `npm run build`)。合并时发现拆片工具的 `tools/tc_font_slices.page_json_data_chars` 把每个 `type="application/json"` 数据块的**全部字符串值**当成「客户端脚本渲染到页面、走 TC 字体」的渲染面整包放进繁中唯一预载的第 0 片——排盘器查表数据岛(国家名 / 术语 / 界面文案)一千多个汉字,实测把第 0 片从 91 KB 撑到 249 KB(预算 120 KB)。处理:查表数据岛改 vendor 类型 `application/vnd.knowfate.data+json`(不进第 0 片,仍按页面文字进尾片),真正用 TC 字体渲染的运行时整句(结果区 `.zh` 的真太阳时注记两句)另放一个小的 `application/json` 渲染面小岛(`buildSurfaceIsland`;第二轮 review 把神煞名从中移出——繁中页神煞 chip 不走 TC 字体)。最终第 0 片 **304 码位 / 92,164 B(90.0 KiB;main 297 / 91 KB)**,尾片 18 片;`tc_font_surface_browser.py` 172 页 × 视口全部只渲染第 0 片、尾片 0 请求;繁中排盘器排完盘(接口夹具)也只取第 0 片。

**第二轮(合并 main 后,串行:子 agent 跑完第 1 轮被网关熔断打断,其余由主 agent 接着做)**

| 轮 | Three Check | code-review-expert |
|---|---|---|
| 1 | 11 项,两项要紧:**勾「不知道时辰」后时间框其实没藏住**(作者样式 `.field { display: grid }` 压过浏览器默认 `[hidden] { display: none }`,此前走查只查 hidden 属性没查计算样式);渲染面小岛把 20 个神煞名也列进去(白背几十个字)。其余:繁中神煞键没转义、`buildDayMasterData` 的多余 extra 参数、注释 / 文档滞后、`offsetLabel` −0、`lunar_new_year_year` 与大运数字字段不校验、不确定格标签跟着进 TC 渲染面、`tools/check.py` 的 `site-faq-ids` 映射没登记两个组件 | 8 项:两页 JSON-LD 骨架重复 → `lib/tool-jsonld.mjs`;`live ∨ features.calculator` 五处各写一遍 → `config.mjs` 的 `CALCULATOR_CTA`;`splitPlaceText` 从末尾拆段(城市名可含逗号)、`open(query)`、`setSubmitBusy` / `limitDateToToday` 收进 calc-form、`resolvePlaceText` 认繁体国名等 |
| 2 | 3 项:**城市框 keydown 不看 `isComposing`**(Safari 上输入法确认候选的 Enter 是 key "Enter" + isComposing=true,会选中第一项并吞掉候选提交——繁中页的主要输入方式);blur 路径 `resolvePlaceText` 没传 countryNames(手打「London, 英國」再离开选不中);勾「不知道时辰」清掉全部字段错误 / 日主查询带参不齐时静默 | 2 项(P3):en 页数据岛白带 252 个国家名(en 路径走 cities.json 的 countries 表)→ 置空;`resolveText` 晚到结果覆盖用户刚输入的内容 → 发起时记「输入框是否为空」 |
| 3 | 1 项:CtaPanel live 分支仍直接看 `features.calculator`,与 prelaunch 分支的 `calcCta` 口径不一 | 0 |
| 4 | 1 项:走查脚本 docstring 第 17 项(繁中字体面)与新加的「城市框边角」块编号撞车 → 改 18 并补 docstring | 0 |
| 5 | 0 | 0 → 收敛 |

累计:Three Check 发现 16 / 修复 16,code-review-expert 发现 10 / 修复 10;无互相矛盾的结论。有意延后同第一轮的 2 项(`features.calculator=off` 的 CTA 分支不可达、`test_faq_ids.py` L' 用正则解析 .astro)。

**最终检查(合并 main + 两轮 review 之后)**:`python3 tools/check.py --all` → 除 `city-db`(本机无 GeoNames 缓存,已拍板保留)外全 PASS:backend-tests 2224 / prompt-sync / template-parity / template-current / evalkit-dry / term-sync / sku-sync / swift-contracts / context-assembly 99 / rule-version / site-build 156 文件 / site-launch 7 / site-future 12 / site-faq-ids / site-compat-unique 10 / site-programmatic-data / site-cities-data / site-seo-tests 71 / site-glyph-tests 5 脚本 / site-og-fonts / site-node-tests 131 / songti / pbxproj / commit-format / check-self;MANUAL(evalkit-real / ios-tests / songti-manual)属环境与真人步骤。

### Lighthouse(移动端,本机 programmatic API,每页两轮,合并 main 后的最终构建)

| 页面 | Performance | LCP | FCP | CLS | TBT |
|---|---|---|---|---|---|
| en/bazi-calculator | 100 / 100 | 1353 / 1352 ms | 1353 ms | 0.007 | 0 |
| zh-hant/bazi-calculator | 100 / 100 | 1356 / 1352 ms | 1356 ms | 0.001 | 0 |
| en/day-master-calculator | 100 / 100 | 1353 / 1352 ms | 1353 ms | 0.001 | 0 |
| zh-hant/day-master-calculator | 100 / 100 | 1352 / 1353 ms | 1352 ms | 0.001 | 0 |
| en 首页(参照) | 100 / 100 | 1354 / 1353 ms | 1354 ms | 0.001 | 0 |
| zh-hant 首页(参照) | 100 / 100 | 1353 / 1352 ms | 1353 ms | 0.033 | 0 |

环境:arm64 `chrome-headless-shell` 1254、mobile 模拟节流(simulate,4× CPU / 1638 Kbps)、`benchmarkIndex 3036.5`、本地静态服务(faq_anchor_visual 同款产物路由)。本机 Node 是 x64,Lighthouse CLI 的 arch-check 拒绝启动,走 programmatic API(与 `--preset=perf --form-factor=mobile` 等价,报告 `configSettings.throttlingMethod=simulate` 核过)。合并前(整包 TC 字体 603 KB 时)en 排盘器 98 / 100、LCP 1204 / 1352 ms;拆片后两页都 100。排盘器脚本只在排盘器页加载、城市数据不计入首屏(走查 1a / 1b 锁)。

### 走查结果

`python3 site/tests/calculator_visual.py --screens <目录>`(Playwright + ms-playwright 缓存里的 Chromium 1255,系统 Chrome 可用 `--executable` 指定;手动跑,不进 check.py,不加依赖):**79 项全部通过**——空态与懒加载 / 两语各排一次(壬申 甲辰 甲子 己巳,首步乙巳 7 岁)/ 时辰未知(量 computed display)/ 从格 / 真实 429(两语)/ 500 拦截 → 重试成功 / 断网 → 恢复重试 / 坏响应两种 / 无 JS(两语)/ 带参直达(含城市名带逗号的回显、同名城市解析不唯一时列表按城市名搜)/ 释义卡 / reduce-motion / 手机宽度无横向溢出 / 日主查询两语 / 首页速填 → 排盘器回填两语 + 勾「不知道时辰」/ 右栏小工具两语 + 无 JS / 繁中结果区字体面(CDP 实测只渲染第 0 片、0 尾片)/ 输入法组合期 Enter 与繁中国名 blur 路径。Network 面板口径(走查 2g):除 `POST /api/public/chart` 与同站静态文件外没有任何其他请求。

一处操作瑕疵,如实记:合并后第一次跑走查时忘了先用本地基址构建,默认构建的产物指向生产端点,那一轮走查(含 429 场景的 ~40 次打桶请求)打到了 `https://api.knowfate.app`(全部 200 / 429,量在公开桶的限流之内;这说明用户已部署含 45.1 端点的后端)。之后的走查都按 docstring 先 `PUBLIC_API_BASE_URL=http://127.0.0.1:8000` 构建。

**截图**(无头 Chrome,`/Users/TWJ/.claude/jobs/seo-batch-2026-12-21/task45-screens/`,英文繁中各一套):`{en,zh-hant}-calculator-empty-{top,calc}.png` 空态 / `-calculator-result.png` 结果态(1992-04-18 09:30 北京 男)/ `-calculator-hour-unknown.png` / `-calculator-special-pattern.png`(1961-11-07 10:00 北京 女)/ `-calculator-429.png` / `-calculator-nojs.png` / `-calculator-mobile-{empty,result}.png` / `-day-master-{empty-top,empty-calc,result}.png`;另英文 `-calculator-offline.png`、`-calculator-server-error-retried.png`,首页 `{en,zh-hant}-home-hero{,-mobile}.png`(45.5 的新 hero),`en-day-master-jia-wood-rail.png`(日主页右栏小工具)、`en-jia-wood-cta-panel.png`(知识页文末 CTA 新形态)。共 36 张。

### 待用户过目的文案表

长度按 `tools/check_site_seo.py` 规则核过(标题 ≤ 60;en 描述 140–160;zh-hant 描述 60–90)。完整文案表在 `site/src/lib/calculator-strings.mjs`(界面话术,两语)与两个组件的 `PAGE` 表(页面正文);下面是搜索结果与转化路径上最要紧的那些。

| # | 位置 | 语言 | 文案 | 长度 | 来源 |
|---|---|---|---|---|---|
| 1 | 排盘器 `<title>` | en | Free BaZi Calculator: Four Pillars & Five Elements Chart | 56 | 任务书草稿 |
| 2 | 排盘器 description | en | Free BaZi calculator: enter your birth date, time and city to see your Four Pillars, Day Master, Ten Gods and Five Elements on True Solar Time. No sign-up. | 155 | 任务书草稿 |
| 3 | 排盘器 `<title>`(主词) | zh-hant | 免費八字排盤:四柱命盤、五行與十神,真太陽時修正(成品带后缀「| 觀命 KnowFate」共 38) | 25 | 任务书草稿 |
| 4 | 排盘器 description | zh-hant | 免費八字排盤器,免註冊:輸入出生日期、時間與城市,即看四柱、日主、十神、五行強弱與大運,真太陽時修正、確定性引擎計算,不作預測。 | 64 | 本次起草 |
| 5 | 日主查询 `<title>`(主词) | en | Day Master Calculator: What Is My Day Master?(成品带后缀共 56) | 45 | 任务书草稿 |
| 6 | 日主查询 description | en | Free Day Master calculator: enter your birth date and city to find the stem of the day you were born — your Day Master — and what it means. No sign-up. | 151 | 本次起草 |
| 7 | 日主查询 `<title>`(主词) | zh-hant | 日主查詢:輸入出生日期,查出你的日主(成品带后缀共 32) | 16 | 本次起草 |
| 8 | 日主查询 description | zh-hant | 免費日主查詢,免註冊:輸入出生日期與出生地,查出你出生那天的天干——你的日主,看它是十日主中的哪一個、代表什麼、該從哪裡讀起。 | 63 | 本次起草 |
| 9 | 首页 `<title>` | en | Free BaZi Calculator & Chinese Astrology Birth Chart | 52 | 任务书草稿(替换 TASK-44 过渡标题) |
| 10 | 隐私政策 §2 新条 | en | **Web calculator** — the free calculator on this website sends the birth details you type to our server to compute the chart. They are not saved, not written to logs and not used for anything else. | — | 本次起草 |
| 11 | 隐私政策 §2 新条 | zh-hant | **網頁排盤器**:本網站的免費排盤器把你輸入的出生資料傳到我們的伺服器計算命盤:不保存、不寫進日誌,也不用於其他用途。 | — | 本次起草(事实源 `tmp/app-store-launch/privacy-policy.md` 同步一句简体) |
| 12 | 首页 hero 表单 | en | Birth date · Time · Birthplace(City, e.g. Taipei)· Cast my chart — free · I don't know my birth time · No sign-up · Nothing stored | — | 设计稿 home.html 原文 |
| 13 | 首页 hero 表单 | zh-hant | 出生日期 · 出生時間 · 出生地(城市,例如台北)· 免費排我的命盤 · 不知道出生時辰 · 免註冊 · 不保存任何資料 | — | 本次起草 |
| 14 | 排盘器页 H1 / 导语 / 5 条问答 / 方法论 / 锁框 | en / zh-hant | `CalculatorPage.astro` 的 `PAGE` 表(问答:Is the BaZi calculator free? / Why is my hour pillar different on another site? / What does the calculator show? / I don't know my birth time — can I still use it? / Does the calculator keep my birth details?;繁中對譯;锁框 CTA「Read chapters 1–2 free / 免費讀第 1–2 章」) | — | 一期文案沿用 + 3 条改写(「即将开放」→ 已开放) |
| 15 | 排盘器界面话术 | en / zh-hant | 生辰帖字段名、半夜问题(No / Yes / Not sure)、结果区各块标题、旺衰五态、错误态五句(Too many charts in a minute — try again in {s} s. / The chart service hit an error… / Can't reach the chart service… / took too long… / sent an unexpected answer…)、无 JS 说明 | — | `calculator-strings.mjs`(半夜问法照搬 iOS `birthform.lateNight.*`) |
| 16 | 日主查询页正文 | en / zh-hant | 答案框 + 三节(What a Day Master is / How this finder works / Once you know your Day Master)+ 3 条问答 + 「23:00 到 24:00 之間出生?你的日柱屬於次日,請用完整排盤器確認。」 | — | 本次起草 |
| 17 | 知识页 CTA 说明句 | en | The free calculator reads it from a birth date and hour — no sign-up.(日主页)/ …reads all ten gods…(十神页) | — | 本次改写(原「The app reads… — free, no sign-up.」;按开关二选一,关掉排盘器时回原文) |
| 18 | 知识页 CTA 说明句 | zh-hant | 免費排盤器從出生日期與時辰讀出——免註冊。/ 免費排盤器從出生日期與時辰讀出全部十神——免註冊。 | — | 本次改写(同上) |
| 19 | 首页导语下的入口 | en / zh-hant | Only want your Day Master? Use the Day Master calculator (date only). / 只想查日主?用日主查詢(只要出生日期)。 | — | 本次起草 |

### 本地预览方法

这些是静态页,不需要 `SITE_PREVIEW_DRAFTS`:`cd site && npm run build && npm run preview` 即可看空态与首页;要在浏览器里真的排一盘,得有后端——按 `site/tests/calculator_visual.py` 开头 docstring 起本地后端(含 CORS 放行 `http://localhost:4321`)并用 `PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run build`;看完重跑一次默认构建(走查脚本每次都断言产物里的端点基址可达,所以带本地基址的产物别拿去发)。

### 用户步骤(部署顺序)

1. **先部署后端**(`backend/deploy.sh <user@host>`,含 hash 自检与 AI 自检;45.1 已合 main,核对命令见上方 45.1 记录)。走查误打生产那一轮返回 200 / 429,看起来后端已经是含该端点的版本——仍以 curl 核对为准。后端没部署就发官网,排盘器只会显示「排盘服務出錯」的错误态(不显示假数据)。
2. **再部署官网**(按 `docs/官网-上线操作手册.md` 发版流程;手册已补「排盘器 / 日主查询」一节):在 main 最新、干净的检出里 `cd site && npm run build`(**不要带 `PUBLIC_API_BASE_URL`**),`npx -y wrangler@3 pages deploy dist --project-name knowfate-site --branch main`;验证多两条 curl(`/en/bazi-calculator`、`/en/day-master-calculator` 均 200)并在手机浏览器排一次盘。首页首屏以下区块不可见的线上 bug 由热修 `63d03704` 修,随同一次官网部署生效。
3. 文案过目后如需改动:标题 / 描述在 `CalculatorPage.astro` / `DayMasterCalculatorPage.astro` 的 `PAGE` 表与 `pages/en/index.astro`;隐私新句在 `pages/{en,zh-hant}/privacy.astro`(事实源 `tmp/app-store-launch/privacy-policy.md` 同步);改了繁中可见文字要按 TASK-48 的字体链重建。
4. App 上架后(另开小任务):`NotifyOrAppStore` 切 App Store、Smart App Banner、知识页 CTA 的 `cta.state` 两态;`features.calculator=off` 分支与 `test_faq_ids.py` 的正则解析两项延后由用户拍板。
