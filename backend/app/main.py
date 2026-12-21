"""FastAPI 应用:路由注册 + 异常 handler + request_id middleware。"""

from __future__ import annotations

import logging
import os
import uuid
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import Response

from .ai.cache import InterpretationCache
from .ai.image_cache import DailyImageCache
from .ai.image_client import ImageGenClient
from .ai.client import create_ai_client
from .ai.singleflight import SingleflightCoalescer
from .api import bazi as bazi_api
from .api import compatibility as compatibility_api
from .api import daily_ask as daily_ask_api
from .api import daily_fortune as daily_fortune_api
from .api import daily_image as daily_image_api
from .api import entitlement as entitlement_api
from .api import health as health_api
from .api import interpret as interpret_api
from .api import webhooks as webhooks_api
from .api import auth as auth_api
from .api import sync as sync_api
from .api import public_chart as public_chart_api
from .auth.apple_revocation import missing_apple_auth_vars, verify_key_signs
from .config import (
    AI_PROVIDER,
    AI_ROUTES,
    ANTHROPIC_API_KEY,
    ANTHROPIC_BASE_URL,
    ANTHROPIC_MODEL,
    APP_STORE_APP_APPLE_ID,
    APP_STORE_BUNDLE_ID,
    APP_STORE_ENVIRONMENT,
    APP_STORE_ISSUER_ID,
    APP_STORE_KEY_ID,
    IMAGE_API_BASE_URL,
    IMAGE_API_KEY,
    APP_STORE_PRIVATE_KEY,
    DB_PATH,
    DEVICECHECK_KEY_ID,
    DEVICECHECK_PRIVATE_KEY,
    DEVICECHECK_TEAM_ID,
    FEEDBACK_DAILY_LIMIT,
    MODEL_ID,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    OPENAI_MODEL,
    PUBLIC_CORS_ALLOWED_ORIGINS,
    RATE_LIMIT_IP_BURST,
    RATE_LIMIT_IP_PER_MIN,
    RATE_LIMIT_MAX_KEYS,
    RATE_LIMIT_PUBLIC_BURST,
    RATE_LIMIT_PUBLIC_PER_MIN,
    RATE_LIMIT_USER_BURST,
    RATE_LIMIT_USER_PER_MIN,
    apple_env_configured,
)
from .entitlement import EntitlementStore, MockAppleServerAPI
from .errors import BaziError
from .models.bazi import ErrorBody, ErrorResponse
from .models.entitlement import REBIND_MAX_ITEMS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """每请求生成 request_id,挂到 request.state + 响应头 X-Request-ID。"""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


# 官网公开端点的路径前缀(TASK-45.1):CORS 只对它生效
PUBLIC_API_PATH_PREFIX = "/api/public/"
# 预检结果在浏览器里缓存的秒数(任务书 45.1 第 5 条:86400 = 1 天)
PUBLIC_CORS_MAX_AGE = 86400


class PublicApiCorsMiddleware(CORSMiddleware):
    """只对 /api/public/ 前缀生效的 CORS;其他路径原样透传,不带任何 CORS 头。

    CORSMiddleware 本身是全局的:直接 add_middleware 会顺带给 /api/* 其他路由对白名单
    来源放开跨域读(带 Content-Type 的 POST)。官网只调公开排盘端点,所以按路径前缀收窄——
    其他路由的跨域行为与加这个中间件之前完全一致(tests/test_public_chart.py 锁)。

    挂在 RequestIdMiddleware **外层**(后 add 的在外):预检 OPTIONS 不进路由器就应答;
    429 / 422 等由异常 handler 生成的响应穿过本层时也带上 CORS 头,浏览器里 JS 才读得到
    错误体。(未捕获异常走 ServerErrorMiddleware 的 500 在本层之外,带不上 CORS 头——
    浏览器按网络失败处理,官网的错误态文案对 5xx 与断网同一套。)

    非白名单来源**一个 CORS 头都不返回**(任务书 45.1 第 5 条):Starlette 对不放行的预检回 400
    时仍原样带 Access-Control-Allow-Methods / Max-Age / Allow-Headers(preflight_headers 整份拷贝,
    只省掉 Allow-Origin),这里在 preflight_response 里把它们摘掉。
    """

    def __init__(self, app, *, path_prefix: str, **kwargs) -> None:
        super().__init__(app, **kwargs)
        self._path_prefix = path_prefix

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and not scope["path"].startswith(self._path_prefix):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    def preflight_response(self, request_headers: Headers) -> Response:
        response = super().preflight_response(request_headers)
        if not self.is_allowed_origin(request_headers["origin"]):
            for name in list(response.headers.keys()):
                if name.lower().startswith("access-control-"):
                    del response.headers[name]
        return response


def _ensure_tzdata_available() -> None:
    """S02 时区解释前置自检:系统 tzdata 缺失 → 启动即失败(错误显式归因部署)。

    否则 stdlib zoneinfo 对所有合法 IANA 时区名抛 ZoneInfoNotFoundError,
    会被 validate_timezone 误判为客户端 422「非法时区名」——部署故障伪装成
    用户输入错误。Alpine 容器需 apk add tzdata(见 backend/README.md)。
    """
    try:
        ZoneInfo("Asia/Shanghai")
    except (ZoneInfoNotFoundError, ValueError, OSError) as e:
        # ValueError/OSError = tzdb 文件损坏等,同属部署层故障,统一归因
        raise RuntimeError(
            "系统 tzdata 不可用(zoneinfo 找不到 Asia/Shanghai):"
            "Alpine 容器请 apk add tzdata(backend/README.md 部署备忘)"
        ) from e


# 模块加载即自检(对齐下方 store 模块级初始化策略:测试 ASGITransport
# 不触发 lifespan,缺失时测试也应立即失败而非逐请求 422)
_ensure_tzdata_available()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """lifespan 启动:
    - mkdir -p data/ 目录
    - 初始化 SQLite 表(CREATE TABLE IF NOT EXISTS,幂等)
      - InterpretationCache(ai/cache.py)
      - EntitlementStore(entitlement/store.py,M2 新增)
    - 根据 AI_PROVIDER 构造单一 AIClient(key 缺失也构造,调用时显式报 503)
    - 构造 InterpretationCache + EntitlementStore 挂 app.state
    - M2a 阶段 apple_server_api 挂 Mock(M2b 切真 SDK 包装)
    """
    # TASK-17(2026-11-27):Apple 吊销密钥缺配警告——仅提醒不阻断(本地开发
    # 不需要);生产缺三者任一,**每一次删号都会 503**
    # (AppleRevocationNotConfiguredError,App Review 实测删号遇 503 =
    # 5.1.1(v) 拒审)。
    # 判定与 apple_revocation 的 503 门同源(missing_apple_auth_vars);
    # 发版自检含「启动日志无此 warning」(docs/后端部署设计决策.md §5)。
    missing_apple_auth = missing_apple_auth_vars()
    if missing_apple_auth:
        logger.warning(
            "apple.revocation.not_configured missing=%s —— 删号将全部 503"
            "(生产必须配齐,见 docs/后端部署设计决策.md §3 / TASK-17)",
            missing_apple_auth,
        )
    else:
        # 2026-11-27 外评(用户拍板):配齐 ≠ key 可用,试签一次防「坏 .p8
        # 拖到删号才炸」;失败记 ERROR 不阻断启动(与上方缺配 warning 同口径)
        try:
            verify_key_signs()
        except Exception:
            logger.exception(
                "apple.revocation.key_invalid —— APPLE_AUTH_PRIVATE_KEY 配置了"
                "但签不出 client_secret(检查 .p8 内容与换行是否完整);"
                "删号将全部 503")

    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    cache = InterpretationCache(DB_PATH)
    cache.init_schema()  # 幂等;失败则启动报错(不吞)
    app.state.cache = cache
    app.state.llm_singleflight = SingleflightCoalescer()

    # 章末「准 / 不准」反馈(2026-11-15):与 cache 共库不同表;
    # 反查 interpretation_cache 取版本/模型,故须在 cache 之后初始化
    from app.ai.feedback_store import ChapterFeedbackStore
    feedback_store = ChapterFeedbackStore(
        DB_PATH, daily_ip_limit=FEEDBACK_DAILY_LIMIT)
    feedback_store.init_schema()
    app.state.chapter_feedback_store = feedback_store

    # 每日运势插画(S2):状态缓存 + 生图客户端 + 生图 singleflight。
    # key/base 缺失也构造,调用端点时显式 503(对齐 ai_client 策略)。
    daily_image_cache = DailyImageCache(DB_PATH)
    daily_image_cache.init_schema()
    app.state.daily_image_cache = daily_image_cache
    app.state.image_client = ImageGenClient(
        api_key=IMAGE_API_KEY, base_url=IMAGE_API_BASE_URL,
    )
    app.state.image_singleflight = SingleflightCoalescer()

    # M2a 新增:EntitlementStore(与 InterpretationCache 共用同一 SQLite 文件,
    # 不同表:entitlement vs interpretation_cache)
    entitlement_store = EntitlementStore(DB_PATH)
    entitlement_store.init_schema()
    app.state.entitlement_store = entitlement_store

    # 2026-10-07:免费 LLM 生成每日配额 store(lifespan 正式实例,
    # 覆盖模块级 fallback;ASGITransport 单测由 conftest fixture 替换)
    from app.quota.store import FreeLLMQuotaStore
    free_quota_store = FreeLLMQuotaStore(DB_PATH)
    free_quota_store.init_schema()
    app.state.free_quota_store = free_quota_store

    # 问事窗 S4b-2(2026-10-25):钱包/限铸/购买留痕/重复问四表 +
    # DeviceCheck(未配三元组 → None,纯限铸闸降级)+ 铸造编排 service
    from app.ask.devicecheck import DeviceCheckClient
    from app.ask.service import AskGrantService
    from app.ask.store import AskCreditsStore
    ask_store = AskCreditsStore(DB_PATH)
    ask_store.init_schema()
    # TASK-13(2026-11-27):配额/限铸旧行 7 天保留到期即清——启动显式跑一次
    # (写路径另有当日首次顺带)。清理是非关键路径:失败记全量日志不阻断
    # 启动,下个写日自愈(与 store._maybe_purge 同口径)。
    try:
        free_quota_store.purge_old_rows(force=True)
        ask_store.purge_old_mints(force=True)
    except Exception:
        logger.exception("TASK-13 startup purge failed(非关键路径,不阻断启动)")
    app.state.ask_store = ask_store
    app.state.devicecheck_client = DeviceCheckClient.build_from_config(
        team_id=DEVICECHECK_TEAM_ID, key_id=DEVICECHECK_KEY_ID,
        private_key=DEVICECHECK_PRIVATE_KEY)
    app.state.ask_grant_service = AskGrantService(
        ask_store, app.state.devicecheck_client)

    # M2b:Apple Server API 切换
    # - env 配齐(5 个 Apple env)+ SDK 已装 → AppleServerAPIClient(真调 Apple)
    # - 否则 → MockAppleServerAPI(dev/test,iOS 用 mock transaction_id 走通链路)
    # M6 TestFlight 阶段才需要真 SDK;M2b 骨架阶段用户未 pip install
    app.state.apple_server_api = _build_apple_server_api()

    # 2026-10-09 监控闭环 A 档:LLM 调用结果计数 + 失败率告警。
    # store 与配额 store 同库共表空间;client 包一层 MeteredAIClient
    # (计数/告警只旁观,协议与行为零变化)。
    from app.monitoring.store import LLMOutcomeStore
    llm_metrics_store = LLMOutcomeStore(DB_PATH)
    llm_metrics_store.init_schema()
    app.state.llm_metrics_store = llm_metrics_store
    from app.monitoring.metered import MeteredAIClient
    # 分模块模型路由(2026-11-09):default 先包 Metered 再外套 router;
    # 路由表留空时 _build_ai_router 原样返回 default(零行为变化)
    app.state.ai_client = _build_ai_router(
        MeteredAIClient(_build_ai_client(), llm_metrics_store),
        llm_metrics_store)
    ai_client = app.state.ai_client
    selected_key_configured = (
        bool(ANTHROPIC_API_KEY)
        if ai_client.provider == "anthropic"
        else bool(OPENAI_API_KEY)
    )
    apple_kind = "mock" if isinstance(
        app.state.apple_server_api, MockAppleServerAPI) else "apple_sdk"
    from app.ai.router import AIClientRouter
    # 计数口径 = 被路由走的**模块**数(非路由组数;一组 7 模块 → 7)
    ai_route_count = (
        len(ai_client.routes) if isinstance(ai_client, AIClientRouter) else 0)
    logger.info(
        "startup ok db_path=%s ai_provider=%s ai_model=%s "
        "selected_api_key_configured=%s apple_server_api=%s "
        "ai_route_modules=%d rate_limit_user=%d/%d rate_limit_ip=%d/%d "
        "rate_limit_public=%d/%d",
        DB_PATH,
        ai_client.provider,
        ai_client.model,
        selected_key_configured,
        apple_kind,
        ai_route_count,
        RATE_LIMIT_USER_BURST, RATE_LIMIT_USER_PER_MIN,
        RATE_LIMIT_IP_BURST, RATE_LIMIT_IP_PER_MIN,
        RATE_LIMIT_PUBLIC_BURST, RATE_LIMIT_PUBLIC_PER_MIN,
    )
    yield
    # 后台计数任务收尾(2026-10-10 监控后台化):优雅停机时 join 在飞的
    # LLM 计数/告警任务,末尾几条监控不随进程退出丢失(暴力停机仍可能丢,
    # 监控本就是 best-effort,不因此阻塞停机——gather 无超时,任务只剩
    # SQLite 短连接操作,亚秒级)。
    from app.monitoring.metered import wait_for_pending_records
    await wait_for_pending_records()


def _build_apple_server_api():
    """根据 env + SDK 安装情况构造 Apple Server API。

    返回:
        AppleServerAPIClient(若 env 齐;构造失败直接向上抛,启动 fail-fast)
        MockAppleServerAPI(env 不齐,dev/test 模式)

    2026-08-23 修复:env 配齐时不再对 SDK/证书失败降级 Mock——Mock 验证
    全通过,生产降级 = entitlement 校验形同虚设(fail-open,比启动失败更糟)。
    对齐 CLAUDE.md 错误显式传播:该报错就报错。
    """
    if not apple_env_configured():
        # 2026-10-07 收口:生产缺配 = 任意 transaction_id 免费兑换付费权益
        # (PoC 实证)——fail-fast,不再静默挂会放行的 Mock。sandbox 缺配仍挂
        # Mock(dev/test),但 Mock 默认锁定(redeem 503),须显式
        # QICOMPASS_ALLOW_MOCK_APPLE=1 才放行(见 protocol.py)。
        if APP_STORE_ENVIRONMENT == "production":
            raise RuntimeError(
                "APP_STORE_ENVIRONMENT=production 但 5 个 APP_STORE_* env 未配齐"
                "(BUNDLE_ID/KEY_ID/ISSUER_ID/PRIVATE_KEY/APP_APPLE_ID)——"
                "生产缺配会静默挂 Mock = 任意交易免费兑换付费权益,拒绝启动。"
                "请配齐 env 或显式降回 sandbox"
            )
        logger.info(
            "apple_server_api=mock_locked reason=env_incomplete "
            "(sandbox 默认锁定,redeem 显式 503;dev 走通链路设 "
            "QICOMPASS_ALLOW_MOCK_APPLE=1;生产须配齐 5 个 APP_STORE_* env)"
        )
        return MockAppleServerAPI()

    # env 齐:构造真 SDK 客户端(TASK-02 2026-11-01 起恒为 production +
    # sandbox 双环境:交易查询 prod 优先、仅 404 回落 sandbox;APP_STORE_
    # ENVIRONMENT 不再参与客户端构造,只作上方生产缺配 fail-fast 的部署
    # 意图声明)。SDK 未装 / 私钥格式不对 / Root CA 缺失
    # → RuntimeError 向上抛,lifespan 启动失败(不降级 Mock,理由见 docstring)
    from .entitlement.apple_client import AppleServerAPIClient
    return AppleServerAPIClient(
        bundle_id=APP_STORE_BUNDLE_ID,  # type: ignore[arg-type]
        key_id=APP_STORE_KEY_ID,  # type: ignore[arg-type]
        issuer_id=APP_STORE_ISSUER_ID,  # type: ignore[arg-type]
        private_key=APP_STORE_PRIVATE_KEY,  # type: ignore[arg-type]
        app_apple_id=APP_STORE_APP_APPLE_ID,  # type: ignore[arg-type]
    )


def _build_ai_client():
    return create_ai_client(
        provider=AI_PROVIDER,
        anthropic_api_key=ANTHROPIC_API_KEY,
        anthropic_model=ANTHROPIC_MODEL,
        anthropic_base_url=ANTHROPIC_BASE_URL,
        openai_api_key=OPENAI_API_KEY,
        openai_model=OPENAI_MODEL,
        openai_base_url=OPENAI_BASE_URL,
    )


def _build_ai_router(default_client, metrics_store):
    """默认路由 + AI_ROUTES 路由表 → AIClientRouter(每路独立 Metered)。

    启动期校验(fail-fast,对齐 _build_apple_server_api 先例):
    - 路由表模块名必须 ∈ PROMPT_VERSIONS ∪ {daily_ask}(防 typo 静默丢路由)
    - 同一模块不得分配到多条路由(首条生效的静默遮蔽不可接受)
    key 缺失不阻启动(调用时显式 503,对齐主路由 key 策略)。
    """
    from app.ai.client import AIClient
    from app.ai.prompts import PROMPT_VERSIONS
    from app.ai.router import AIClientRouter
    from app.monitoring.metered import MeteredAIClient

    valid_modules = set(PROMPT_VERSIONS) | {"daily_ask"}
    routes: dict[str, AIClient] = {}
    for route in AI_ROUTES:
        if route.api_key is None:
            # key 缺失不阻启动(对齐主路由),但运行期 503 文案只点名
            # ANTHROPIC_API_KEY/OPENAI_API_KEY——路由场景实际缺的是
            # AI_ROUTE_{N}_API_KEY,启动期留痕防 operator 被引去查错变量。
            logger.warning(
                "ai_route_%d provider=%s model=%s 缺 AI_ROUTE_%d_API_KEY"
                "(不阻启动;该路模块=%s 调用时将显式 503)",
                route.index, route.provider, route.model, route.index,
                ",".join(route.modules))
        for module in route.modules:
            if module not in valid_modules:
                raise RuntimeError(
                    f"AI_ROUTE_{route.index}_MODULES 含未知模块 {module!r}"
                    f"(合法集合:PROMPT_VERSIONS 全部键 + daily_ask;"
                    f"防 typo 静默丢路由,启动期显式暴露)")
            if module in routes:
                raise RuntimeError(
                    f"模块 {module!r} 被分配到多条路由"
                    f"(AI_ROUTE_{route.index} 与先前路由重复;静态映射须无歧义)")
            routes[module] = MeteredAIClient(create_ai_client(
                provider=route.provider,
                anthropic_api_key=(
                    route.api_key if route.provider == "anthropic" else None),
                anthropic_model=(
                    route.model if route.provider == "anthropic" else ""),
                anthropic_base_url=(
                    route.base_url if route.provider == "anthropic" else None),
                openai_api_key=(
                    route.api_key if route.provider == "openai" else None),
                openai_model=route.model if route.provider == "openai" else "",
                openai_base_url=(
                    route.base_url or "https://api.openai.com/v1"),
            ), metrics_store)
    if not routes:
        return default_client  # 表留空:零路由,行为与今日逐字节一致
    return AIClientRouter(default=default_client, routes=routes)


app = FastAPI(title="QiCompass Bazi Backend", version=MODEL_ID, lifespan=lifespan)
# ASGITransport 单测不触发 lifespan;先挂默认实例,启动时再重建一次。
# entitlement_store / apple_server_api 也挂 fallback(测试 fixture 可覆盖)。
# ai_client 默认实例在下方 DB 目录就绪后统一挂 MeteredAIClient 包装版。
# 模块加载时确保 DB 目录存在(对齐 lifespan 内 makedirs,fix CI 全新 checkout
# 没有 data/ 目录导致 sqlite3 open 失败)。lifespan 内同名调用保留作 production
# startup 的 defense-in-depth。
_db_dir = os.path.dirname(DB_PATH)
if _db_dir:
    os.makedirs(_db_dir, exist_ok=True)
_default_entitlement_store = EntitlementStore(DB_PATH)
_default_entitlement_store.init_schema()
app.state.entitlement_store = _default_entitlement_store
# PR2.5:UserStore(同 DB_PATH,共用 SQLite 文件,不同表 qicompass_user)
from app.auth.user_store import UserStore  # noqa: E402
_default_user_store = UserStore(DB_PATH)
_default_user_store.init_schema()
app.state.user_store = _default_user_store
# PR3.1:UserChartSyncStore(命盘跨设备同步,同 DB_PATH)
from app.sync.store import UserChartSyncStore  # noqa: E402
_default_chart_sync_store = UserChartSyncStore(DB_PATH)
_default_chart_sync_store.init_schema()
app.state.user_chart_sync_store = _default_chart_sync_store
# 2026-10-07:免费 LLM 生成每日配额 store(同 DB_PATH,多 worker 共库计数)
from app.quota.store import FreeLLMQuotaStore  # noqa: E402
_default_free_quota_store = FreeLLMQuotaStore(DB_PATH)
_default_free_quota_store.init_schema()
app.state.free_quota_store = _default_free_quota_store
# 问事窗 S4b-2 默认实例(对齐 free_quota_store 双轨:lifespan 覆盖,
# ASGITransport 单测不触发 lifespan 也有可用实例;fixture 按需替换)
from app.ask.devicecheck import DeviceCheckClient  # noqa: E402
from app.ask.service import AskGrantService  # noqa: E402
from app.ask.store import AskCreditsStore  # noqa: E402
_default_ask_store = AskCreditsStore(DB_PATH)
_default_ask_store.init_schema()
app.state.ask_store = _default_ask_store
app.state.devicecheck_client = DeviceCheckClient.build_from_config(
    team_id=DEVICECHECK_TEAM_ID, key_id=DEVICECHECK_KEY_ID,
    private_key=DEVICECHECK_PRIVATE_KEY)
app.state.ask_grant_service = AskGrantService(
    _default_ask_store, app.state.devicecheck_client)
# 2026-10-09 监控:metrics store 默认实例 + 默认 ai_client 包 MeteredAIClient
# (ASGITransport 单测不触发 lifespan 也有监控;测试 fixture 整体替换
# app.state.ai_client 为裸 mock 时计数自然旁路,不影响行为断言)
from app.monitoring.metered import MeteredAIClient  # noqa: E402
from app.monitoring.store import LLMOutcomeStore  # noqa: E402
# 应用内令牌桶限流(TASK-32.6 / D4):每个 worker 进程各一份,只存在内存里。
# 测试夹具按需把 app.state 上的这几个换成小容量 + 注入时钟的实例
from .api.rate_limit import (  # noqa: E402
    _LogThrottle, build_ip_limiter, build_public_limiter, build_user_limiter, check_cost_fits,
)
app.state.rate_limit_user = build_user_limiter()
app.state.rate_limit_ip = build_ip_limiter()
# 官网公开排盘端点的独立桶(TASK-45.1):不参与改绑按项数扣,不进 check_cost_fits
app.state.rate_limit_public = build_public_limiter()
app.state.rate_limit_log_throttle = _LogThrottle(RATE_LIMIT_MAX_KEYS)
# 改绑按项数扣令牌(单请求最多 REBIND_MAX_ITEMS 项):桶容量比它小是配置错误,启动即抛
check_cost_fits(
    max_cost=REBIND_MAX_ITEMS,
    limiters={"RATE_LIMIT_USER_BURST": app.state.rate_limit_user,
              "RATE_LIMIT_IP_BURST": app.state.rate_limit_ip},
)

_default_llm_metrics_store = LLMOutcomeStore(DB_PATH)
_default_llm_metrics_store.init_schema()
app.state.llm_metrics_store = _default_llm_metrics_store
app.state.ai_client = _build_ai_router(
    MeteredAIClient(_build_ai_client(), _default_llm_metrics_store),
    _default_llm_metrics_store)
app.state.apple_server_api = MockAppleServerAPI()
# 测试环境 fallback:ASGITransport 单测不触发 lifespan,挂默认 singleflight 实例
# 避免路由层 AttributeError(与 cache / entitlement_store 同策略)
app.state.llm_singleflight = SingleflightCoalescer()
# S2 每日运势插画:同策略挂默认(测试 fixture 可覆盖 image_client 为 Mock)
_default_daily_image_cache = DailyImageCache(DB_PATH)
_default_daily_image_cache.init_schema()
app.state.daily_image_cache = _default_daily_image_cache
app.state.image_client = ImageGenClient(
    api_key=IMAGE_API_KEY, base_url=IMAGE_API_BASE_URL,
)
app.state.image_singleflight = SingleflightCoalescer()
app.add_middleware(RequestIdMiddleware)
# 官网公开端点的 CORS(TASK-45.1):只放行配置的来源、只放行 POST 与 Content-Type 头、
# 预检缓存 1 天;非白名单来源不返回任何 CORS 头。后 add 的在外层——见类注释
app.add_middleware(
    PublicApiCorsMiddleware,
    path_prefix=PUBLIC_API_PATH_PREFIX,
    allow_origins=list(PUBLIC_CORS_ALLOWED_ORIGINS),
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
    max_age=PUBLIC_CORS_MAX_AGE,
)

app.include_router(health_api.router)
app.include_router(bazi_api.router)
app.include_router(compatibility_api.router)
app.include_router(daily_ask_api.router)
app.include_router(daily_fortune_api.router)
app.include_router(daily_image_api.router)
app.include_router(interpret_api.router)
app.include_router(entitlement_api.router)
app.include_router(webhooks_api.router)
app.include_router(auth_api.router)
app.include_router(sync_api.router)
app.include_router(public_chart_api.router)


# ---------- 异常 handler(错误显式传播,统一响应结构)----------


@app.exception_handler(BaziError)
async def bazi_error_handler(request: Request, exc: BaziError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or exc.request_id
    body = ErrorBody(
        code=exc.code,
        message=exc.message,
        request_id=request_id,
        content_hash=exc.content_hash,
    )
    return JSONResponse(
        status_code=exc.http_status,
        content=ErrorResponse(error=body).model_dump(),
        headers=exc.headers,  # 如限流的 Retry-After;None = 不加
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError,
) -> JSONResponse:
    """Pydantic 422 → 结构化错误(含 detail)。"""
    request_id = getattr(request.state, "request_id", None)
    details = exc.errors()
    msg = "; ".join(
        f"{'.'.join(str(x) for x in e.get('loc', []))}: {e.get('msg', '')}"
        for e in details
    )
    body = ErrorBody(
        code="INVALID_INPUT",
        message=msg or "请求参数校验失败",
        request_id=request_id,
    )
    return JSONResponse(
        status_code=422,
        content=ErrorResponse(error=body).model_dump(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底:任何未捕获异常 → 500 结构化错误(不裸露 stack 给客户端)。"""
    request_id = getattr(request.state, "request_id", None)
    logging.exception(
        "unhandled exception request_id=%s: %s", request_id, exc,
    )
    body = ErrorBody(
        code="INTERNAL_ERROR",
        message=f"服务内部错误: {type(exc).__name__}",
        request_id=request_id,
    )
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(error=body).model_dump(),
    )
