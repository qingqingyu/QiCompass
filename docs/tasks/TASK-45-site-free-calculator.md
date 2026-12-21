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
