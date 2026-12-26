"""应用全局常量。"""

import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .module_registry import MODULES

# lunar_python 版本(与 requirements.txt 锁定一致)
LUNAR_PYTHON_VERSION = "1.4.8"

# 当前 schema 版本(ChartSnapshot D1)
SCHEMA_VERSION = 1

# 喜忌引擎规则版本(v2:月令十神分档/全柱通根/位置因子)。
# 观测通道:进 calcRuleSnapshot(响应字段可查,老快照缺省=1),
# **不进 content_hash**——「hash 掺规则版本」已两轮驳回,新老区分靠
# prompt_hash(喜忌进 prompt)与重排盘;老 snapshot 喜忌被 token 镜像
# 签死不受影响
XIJI_RULE_VERSION = 2

# API 模型标识
MODEL_ID = "bazi-calculate-v1"

# ---------- AI 解读(/api/interpret)----------

# 部署级 AI provider 选择。不允许客户端逐请求指定,避免成本/安全边界失控。
# 默认 anthropic 保持旧部署兼容;非法值必须在启动期暴露。
AI_PROVIDER = (os.environ.get("AI_PROVIDER") or "anthropic").strip().lower()
if AI_PROVIDER not in {"anthropic", "openai"}:
    raise ValueError(
        "AI_PROVIDER must be one of: anthropic, openai "
        f"(got {AI_PROVIDER!r})"
    )

# API key 缺失时启动不失败,调用 /api/interpret 时显式报 503。
# 其他路由如 /api/bazi/calculate 不需要 key,不应被拖累。
ANTHROPIC_API_KEY: str | None = os.environ.get("ANTHROPIC_API_KEY") or None
OPENAI_API_KEY: str | None = os.environ.get("OPENAI_API_KEY") or None

ANTHROPIC_MODEL = (
    os.environ.get("ANTHROPIC_MODEL") or "claude-sonnet-4-6"
).strip()
OPENAI_MODEL = (os.environ.get("OPENAI_MODEL") or "gpt-5.5").strip()
# OpenAI 兼容网关(如官方、Azure、第三方代理)。默认官方 endpoint。
# 末尾斜杠统一去掉,避免拼路径出现 //。
OPENAI_BASE_URL = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip().rstrip("/")

# Anthropic 协议中转(如 z.ai https://api.z.ai/api/anthropic);/v1/messages 由 client 拼。
# 留空走官方 https://api.anthropic.com。末尾斜杠统一去掉。
ANTHROPIC_BASE_URL: str | None = (
    os.environ.get("ANTHROPIC_BASE_URL") or ""
).strip().rstrip("/") or None

if not ANTHROPIC_MODEL:
    raise ValueError("ANTHROPIC_MODEL must not be blank")
if not OPENAI_MODEL:
    raise ValueError("OPENAI_MODEL must not be blank")
if not OPENAI_BASE_URL:
    raise ValueError("OPENAI_BASE_URL must not be blank")

# 两家统一调用参数;不自动重试/降级。
# 文本输出预算(正文预算):v1 长章(m1/m2/m3/m5/m7)正文 3000-4000 token + JSON 开销
# (cap≠目标:短模块输出由 prompt 篇幅约束;截断由 client 层 stop_reason/finish_reason 显式报错,
# 不静默)。DeepSeek(openai 协议,不产思维链)直接用它;translate 的原文长度防滥用上限
# (api/interpret/routes.py 的 _SOURCE_INTERPRETATION_CHAR_LIMITS,×1.5/×4)也按本值折算——
# 改这里须同步改那里。Anthropic 协议一路(含 z.ai 中转)**不**直接用它:那一路思维链计入
# max_tokens,上限另见下方 ANTHROPIC_MAX_OUTPUT_TOKENS。
AI_MAX_OUTPUT_TOKENS = 16384
# z.ai 中转(glm-5.3)的输出上限,只作用于 AnthropicClient:思维链 thinking 默认开启且 reasoning
# token 计入 max_tokens,16k 下模型常「想」到 3.5–4 万字把额度用光、正文只剩半句即被截断
# (2026-12-20 实测 8 次:3 次 stop=max_tokens、答案仅 3 字;合盘免费解读线上 5 次只成 1 次)。
# 用户拍板保留 thinking、大幅调大上限;z.ai 实测接受 65,536 / 98,304。
# 本值是 AnthropicClient 这一路的通用默认(不只 z.ai):把别的模型接进这一路(如回官方
# Anthropic)前先确认其输出上限 ≥ 本值,否则每次调用都被供应商 400 拒绝——部署自检
# app/ai_selfcheck 的探针只带 max_tokens=8,查不出这种不匹配。
ANTHROPIC_MAX_OUTPUT_TOKENS = 65536
# 2026-12-20 用户拍板保留 thinking:实测耗时合盘 97–295s(含被 16k 上限截断的样本)、每日运势
# 66–191s;而输出上限放到 65536 后,模型若真把额度用完,按实测速度(70–93 token/s)最慢要
# ~936s——用户要求上限按最坏情况留足,故 150 → 960(16 分钟档)。**全链路联动,改一处须同步**:Caddy
# response_header_timeout(须 ≥ iOS 资源超时)、iOS APIClient 的 timeoutIntervalForRequest /
# ForResource(请求超时须 > 本值:本值之外还有 entitlement 校验/缓存写/序列化,客户端先断会把
# 后端已成功的生成变成客户端失败而次数已扣)、run.sh 优雅停机宽限与 compose stop_grace_period
# (发版时让在飞的 LLM 请求跑完)。数值一致性由 tests/test_timeout_chain.py 锁;iOS 侧改值要发版。
AI_TIMEOUT_SECONDS = 960.0
# 建连超时单独压短(2026-12-20 review):AI_TIMEOUT_SECONDS 是「供应商生成」的读超时预算;httpx
# 的单值 timeout 会把 connect 也设成同一个数——上游不可达 / 丢包黑洞这类秒级就该失败的故障,
# 不该陪生成预算一起空等 16 分钟(上调前是 150s)。两个文本 client 的 httpx.Timeout 都按
# 「read / write / pool 用生成预算,connect 用本值」组装。
AI_CONNECT_TIMEOUT_SECONDS = 10.0

# resolve_temperature 对未登记模块的兜底(现役模块都在注册表里,兜底不应触发;
# test_module_temperatures_covers_all_known_modules 锁全覆盖)
AI_DEFAULT_TEMPERATURE = 0.6
# 每模块的 temperature 由注册表声明(v1 M0-M2 结构层 0.3、叙述层 0.6;翻译压最低档)
MODULE_TEMPERATURES: dict[str, float] = {m.name: m.temperature for m in MODULES}


def resolve_temperature(module: str) -> float:
    """取 module 对应 temperature;未知 module 返回 AI_DEFAULT_TEMPERATURE(不抛错)。"""
    return MODULE_TEMPERATURES.get(module, AI_DEFAULT_TEMPERATURE)


# 每模块的思考强度由注册表声明,AnthropicClient 按 module 取值写进请求体 output_config.effort
# (OpenAI 协议一路不发:线上那一路是不产思维链的 DeepSeek)。
# 2026-12-24 实测 z.ai glm-5.3:不传 = 最高档,合盘一次先「想」3 万多字、等 187–204s,成品句子
# 短碎、满是「庚金生壬水」这类排盘话;"low" 同一对盘 12–20s,句子完整、平实。命书与合盘因此用
# "low"。2026-12-26 每日运势 / 问事也改成 "low":实测线上那一路(z.ai glm-5.3),
# 每日运势 v7 不传时两次分别 72s 与超过 100s,v8 配 "low" 12 次都在 4–9s。翻译没有实测过,保持供应商默认。
# 要退回最高档:注册表里删掉那一行 effort。
# 官方 Anthropic 从 Claude 4.6 起都接受 "low"(本项目默认的 claude-sonnet-4-6 在内),更早的
# Sonnet 4.5 / Haiku 4.5 会 400;部署自检的探针带同一字段,换到不支持的模型会在上线前拦住。
MODULE_EFFORTS: dict[str, str] = {m.name: m.effort for m in MODULES if m.effort}


def resolve_effort(module: str | None) -> str | None:
    """取 module 的思考强度;未声明 / 未知 / 不传 module → None(不发该字段,用供应商默认)。"""
    return MODULE_EFFORTS.get(module) if module else None


# ---------- 分模块模型路由(路由表留空 = 全走默认路由)----------
# 每条路由 = AI_ROUTE_{N}_MODULES / _PROVIDER / _MODEL / _BASE_URL / _API_KEY
# (N=1..8,flat 编号组,对齐本仓库 flat env 风格)。MODULES 逗号分隔的模块名
# 精确映射到该路;未命中模块走默认路由(现有 AI_PROVIDER/ANTHROPIC_*/
# OPENAI_* 主 env 名,evalkit 也读主名——单模型/run 语义不受影响)。
# 无 fallback(ADR-0010):路由是部署级静态决策,不是故障切换。
# 模块名合法性校验放 main.py 启动期(此层 import prompts 会环);
# provider 值与组完整性在此层 fail-fast。


@dataclass(frozen=True)
class AIRouteConfig:
    """一条编号路由组(纯数据,client 装配在 main.py)。"""

    index: int
    modules: tuple[str, ...]
    provider: str          # anthropic | openai
    model: str
    base_url: str | None   # None = 该协议官方端点
    api_key: str | None    # 缺失不阻启动,调用时显式 503(对齐主路由)


def _parse_ai_routes() -> list[AIRouteConfig]:
    # 越界序号守卫:AI_ROUTE_{N}_*(N∉1..8,如 AI_ROUTE_9_* / AI_ROUTE_10_*)
    # 在下方 range 之外会被静默忽略——operator 配错组号即整组无声失效,
    # 与「配置不完整显式报错不静默丢路由」同罪,扫全量 env 显式拒绝。
    # 前导零(如 AI_ROUTE_01_*)同罪:int("01")=1 守卫会放行,但解析循环
    # 只读 AI_ROUTE_1_* 键 → 整组照样静默忽略,故非规范十进制串一并拒绝。
    _ROUTE_INDEX_RE = re.compile(r"^AI_ROUTE_(\d+)_")
    for key in os.environ:
        m = _ROUTE_INDEX_RE.match(key)
        if not m:
            continue
        raw_index = m.group(1)
        if raw_index != str(int(raw_index)):
            raise ValueError(
                f"路由组号含前导零:{key}(组号须为 1..8 的规范十进制,如 "
                f"AI_ROUTE_1_*;AI_ROUTE_01_* 解析循环读不到,该组会被静默"
                f"忽略——显式报错)")
        if not 1 <= int(raw_index) <= 8:
            raise ValueError(
                f"路由组号越界:{key} 的组号 {raw_index} 不在 1..8 内"
                f"(该组会被静默忽略,模块无声回落默认路由——显式报错)")
    routes: list[AIRouteConfig] = []
    for i in range(1, 9):
        modules_raw = (os.environ.get(f"AI_ROUTE_{i}_MODULES") or "").strip()
        sibling_keys = (
            f"AI_ROUTE_{i}_PROVIDER", f"AI_ROUTE_{i}_MODEL",
            f"AI_ROUTE_{i}_BASE_URL", f"AI_ROUTE_{i}_API_KEY",
        )
        if not modules_raw:
            if any((os.environ.get(k) or "").strip() for k in sibling_keys):
                raise ValueError(
                    f"AI_ROUTE_{i}_* 配了 PROVIDER/MODEL 等但缺 "
                    f"AI_ROUTE_{i}_MODULES(配置不完整,显式报错不静默丢路由)")
            continue
        provider = (os.environ.get(f"AI_ROUTE_{i}_PROVIDER") or "").strip().lower()
        if provider not in {"anthropic", "openai"}:
            raise ValueError(
                f"AI_ROUTE_{i}_PROVIDER must be one of: anthropic, openai "
                f"(got {provider!r})")
        model = (os.environ.get(f"AI_ROUTE_{i}_MODEL") or "").strip()
        if not model:
            raise ValueError(f"AI_ROUTE_{i}_MODEL must not be blank")
        base_url = (os.environ.get(f"AI_ROUTE_{i}_BASE_URL") or "").strip().rstrip("/") or None
        api_key = os.environ.get(f"AI_ROUTE_{i}_API_KEY") or None
        modules = tuple(
            m.strip() for m in modules_raw.split(",") if m.strip())
        if not modules:
            # MODULES 只有分隔符/空白(如 "," 或 "  "):解析后零映射,
            # 该组静默失效——与缺 MODULES 同罪,显式报错。
            raise ValueError(
                f"AI_ROUTE_{i}_MODULES 值 {modules_raw!r} 解析后为空"
                f"(需逗号分隔的模块名;配置不完整,显式报错不静默丢路由)")
        routes.append(AIRouteConfig(
            index=i,
            modules=modules,
            provider=provider, model=model,
            base_url=base_url, api_key=api_key))
    return routes


AI_ROUTES: list[AIRouteConfig] = _parse_ai_routes()

# 后端 SQLite 缓存路径(D2 第二级);可被 env 覆盖
DB_PATH = os.environ.get("QICOMPASS_DB_PATH", "data/qicompass.db")

# ---------- 每日运势插画(gpt-image-2)----------
# 独立于文本 AI 的 OPENAI_* 配置:image 专用中转与 key,不共用。
# 缺失时启动不失败(对齐 AI key 缺失策略),调用生图端点时显式 503。
IMAGE_API_BASE_URL = (os.environ.get("IMAGE_API_BASE_URL") or "").strip().rstrip("/")
IMAGE_API_KEY: str | None = os.environ.get("IMAGE_API_KEY") or None
IMAGE_MODEL = (os.environ.get("IMAGE_MODEL") or "gpt-image-2").strip()
if not IMAGE_MODEL:
    raise ValueError("IMAGE_MODEL must not be blank")
# 实测 63-181s/张,240s 留余量;超时即显式报错不重试。
IMAGE_TIMEOUT_SECONDS = 240.0
# 全局日护栏:当日 generating+ready 行数达上限 → 429(成本护栏,不静默降级)。
DAILY_IMAGE_LIMIT = int(os.environ.get("DAILY_IMAGE_LIMIT") or "200")
if DAILY_IMAGE_LIMIT <= 0:
    raise ValueError(f"DAILY_IMAGE_LIMIT must be positive (got {DAILY_IMAGE_LIMIT})")
# 插画尺寸:gpt-image-2 无 16:9,1536×1024(3:2)为最接近横幅;与 iOS hero 容器 3:2 一致。
IMAGE_SIZE = "1536x1024"

# ---------- Apple App Store Server API(后端付费系统)----------
# 5 个 APP_STORE_* env 不齐时启动挂 MockAppleServerAPI:
# - APP_STORE_ENVIRONMENT=production → 启动 RuntimeError(fail-fast,
#   生产缺配 = 任意 transaction_id 免费兑换付费权益,不可静默)
# - sandbox → Mock 默认锁定(redeem 显式 503);dev 想走通链路须显式设
#   QICOMPASS_ALLOW_MOCK_APPLE=1
# TestFlight 阶段才需真值(去 App Store Connect > Users and Access > Keys 申请)。

APP_STORE_BUNDLE_ID: str | None = (
    os.environ.get("APP_STORE_BUNDLE_ID") or None
)  # e.g. "com.qicompass.app"
APP_STORE_KEY_ID: str | None = os.environ.get("APP_STORE_KEY_ID") or None
APP_STORE_ISSUER_ID: str | None = os.environ.get("APP_STORE_ISSUER_ID") or None
# 私钥是 Apple 签发的 ECDSA P-8 文件内容(.p8 文件读出来是 PEM 格式 str)
APP_STORE_PRIVATE_KEY: str | None = os.environ.get("APP_STORE_PRIVATE_KEY") or None
# "sandbox"(TestFlight / 开发)+ "production"(上架后);默认 sandbox
APP_STORE_ENVIRONMENT = (
    os.environ.get("APP_STORE_ENVIRONMENT") or "sandbox"
).strip().lower()
if APP_STORE_ENVIRONMENT not in {"sandbox", "production"}:
    raise ValueError(
        "APP_STORE_ENVIRONMENT must be one of: sandbox, production "
        f"(got {APP_STORE_ENVIRONMENT!r})"
    )
# App Apple ID(从 App Store Connect 拿,用于 SignedDataVerifier 的 bundle 校验;
# 与 BUNDLE_ID 不同,这是数字 ID)
APP_STORE_APP_APPLE_ID: str | None = os.environ.get("APP_STORE_APP_APPLE_ID") or None


def apple_env_configured() -> bool:
    """检查 Apple 配置是否齐全(用于 main.py lifespan 决定挂 Mock 还是真 SDK)。

    返回 True 当且仅当 5 个必填 env 全部存在:
    BUNDLE_ID / KEY_ID / ISSUER_ID / PRIVATE_KEY / APP_APPLE_ID
    """
    return all([
        APP_STORE_BUNDLE_ID,
        APP_STORE_KEY_ID,
        APP_STORE_ISSUER_ID,
        APP_STORE_PRIVATE_KEY,
        APP_STORE_APP_APPLE_ID,
    ])


# ---------- 自家 JWT + Sign in with Apple(后端账号系统)----------
# JWT_SECRET_KEY 必填,缺失启动失败(对齐 CLAUDE.md "错误显式传播")
JWT_SECRET_KEY: str = os.environ.get("JWT_SECRET_KEY") or ""
if not JWT_SECRET_KEY:
    raise ValueError(
        "JWT_SECRET_KEY 必填(PR2.5 后端账号系统)。"
        "本地开发:在 backend/.env 设置任意长字符串(如 'dev-secret-change-me-<random>')。"
        "生产:用 openssl rand -hex 32 生成,不要 commit .env"
    )

JWT_ALGORITHM = "HS256"  # 共享密钥
JWT_EXP_MINUTES = int(os.environ.get("JWT_EXP_MINUTES") or "43200")  # 默认 30 天
if JWT_EXP_MINUTES <= 0:
    raise ValueError(f"JWT_EXP_MINUTES must be positive (got {JWT_EXP_MINUTES})")

# Sign in with Apple ID Token 验证
# Bundle ID 作 expected audience(Apple aud claim)
APPLE_SIGN_IN_CLIENT_ID: str = (
    os.environ.get("APPLE_SIGN_IN_CLIENT_ID")
    or APP_STORE_BUNDLE_ID
    or "com.qicompass.app"
)
# Apple 公钥缓存 TTL(秒),默认 1 小时
APPLE_PUBLIC_KEYS_CACHE_TTL = int(
    os.environ.get("APPLE_PUBLIC_KEYS_CACHE_TTL") or "3600"
)


def normalize_pem_private_key(raw: str) -> str:
    """PEM 私钥归一化:strip + 字面 \\n 转回真换行。

    部署平台/env 常把 .p8 压成单行(换行写成字面 \\n)。模块常量 APPLE_AUTH_PRIVATE_KEY 与
    tests/test_apple_revocation.py 的字面 \\n 用例共用本函数——归一化若被回归破坏,测试直接
    打在这个函数上报警,而不是测试自己 replace 自证。
    """
    return (raw or "").strip().replace("\\n", "\n")


# Sign in with Apple token 吊销(账号删除,Apple 5.1.1(v) 硬性要求)
# 换 code 换 token + 调 revoke 端点需要 .p8 私钥签 ES256 client_secret JWT。
# 三者齐备才启用 Apple 账号删除(不齐 → 显式 503,不静默跳过吊销)。
APPLE_AUTH_TEAM_ID: str = (os.environ.get("APPLE_AUTH_TEAM_ID") or "").strip()
APPLE_AUTH_KEY_ID: str = (os.environ.get("APPLE_AUTH_KEY_ID") or "").strip()
# PEM 全文(含 BEGIN/END 行;换行用字面 \n 转义亦可——下方归一化处理)
APPLE_AUTH_PRIVATE_KEY: str = normalize_pem_private_key(
    os.environ.get("APPLE_AUTH_PRIVATE_KEY") or "")
APPLE_REVOKE_TIMEOUT_SECONDS = float(
    os.environ.get("APPLE_REVOKE_TIMEOUT_SECONDS") or "10.0")

# Sign in with Google ID Token 验证
# 无兜底默认(与 Apple 不同):Google client ID 是 Google Cloud Console 发的
# 一串 .apps.googleusercontent.com,没有可推导的默认值。未配置时
# provider=google 的登录显式抛 GOOGLE_SIGN_IN_NOT_CONFIGURED(503),
# 不静默放行也不阻断 Apple 登录(错误显式传播)。
GOOGLE_SIGN_IN_CLIENT_ID: str | None = os.environ.get("GOOGLE_SIGN_IN_CLIENT_ID") or None
# Google 公钥缓存 TTL(秒),默认 1 小时
GOOGLE_PUBLIC_KEYS_CACHE_TTL = int(
    os.environ.get("GOOGLE_PUBLIC_KEYS_CACHE_TTL") or "3600"
)

# prompt 版本号单一事实源:ai/prompts.py 的 PROMPT_VERSIONS,路由层从那里导入

# ---------- 免费 LLM 生成每日上限 ----------
# 只计真烧 LLM 的免费 module 生成(缓存命中不计;付费另见 PAID_DAILY_LIMIT 独立分桶)。
# 高于 iOS 本地 10/日,正常用户无感。150 而非 30:国内移动网/校园网 CGNAT 下大量真实用户
# 共用一个 IPv4 出口,30/日是全出口共享——正常使用即达限;脚本本可换 IP 绕过,30 挡住的
# 主要是共享出口的真实用户。放宽后单 IP 最坏 150 次/日(免费模块以 M0/每日短文为主),
# 成本可控。
FREE_DAILY_LIMIT = int(
    os.environ.get("QICOMPASS_FREE_DAILY_LIMIT") or "150")
if FREE_DAILY_LIMIT <= 0:
    raise ValueError(
        f"QICOMPASS_FREE_DAILY_LIMIT must be positive (got {FREE_DAILY_LIMIT})")

# ---------- 章末反馈 IP 日限 ----------
# 反馈端点免鉴权(尽量低门槛,匿名也可评),IP 是唯一可用的粗闸;客户端一次阅读会话最多
# 8 章,100/日对 CGNAT 共享出口也只按人头算(见上方 FREE_DAILY_LIMIT),不构成正常用户面。
FEEDBACK_DAILY_LIMIT = int(
    os.environ.get("QICOMPASS_FEEDBACK_DAILY_LIMIT") or "100")
if FEEDBACK_DAILY_LIMIT <= 0:
    raise ValueError(
        f"QICOMPASS_FEEDBACK_DAILY_LIMIT must be positive "
        f"(got {FEEDBACK_DAILY_LIMIT})")

# ---------- 免费配额退款每日上限 ----------
# 退款(服务商故障/契约截断/翻译保真失败)按 (bucket, day) 计数,超过上限不再退——
# 「构造可触发退款的失败 = 免费烧 LLM 不扣额」的通道被每日退款次数封顶。默认 5:正常用户
# 一天内触发 5 次以上非用户过错失败几乎不可能;服务商故障期集中失败由本值保护成本面。
REFUND_DAILY_LIMIT = int(
    os.environ.get("QICOMPASS_REFUND_DAILY_LIMIT") or "5")
if REFUND_DAILY_LIMIT <= 0:
    raise ValueError(
        f"QICOMPASS_REFUND_DAILY_LIMIT must be positive (got {REFUND_DAILY_LIMIT})")

# ---------- 付费 LLM 生成每日上限 ----------
# 付费 module 不豁免服务端计数:M4/M5 用户输入不绑 token,每次换输入 = 新缓存键 = 新 LLM
# 调用,已购用户可无限烧(成本 DoS 面)。按同款 bucket 维度(登录 user_id / 匿名 IP)独立
# 计数(paid: 前缀分桶,与免费互不挤兑),缓存命中不计。
# 500 而非 100:匿名付费按 IP 分桶,有与免费桶同样的 CGNAT 共享出口问题——每人每盘 6 个
# 付费章真烧(m0 bump 日全链重生成),一个出口下 ~16 盘就触顶;500 下正常群体几乎不可能集体
# 触顶(≈83 盘/日),脚本滥用仍有硬闸。
PAID_DAILY_LIMIT = int(
    os.environ.get("QICOMPASS_PAID_DAILY_LIMIT") or "500")
if PAID_DAILY_LIMIT <= 0:
    raise ValueError(
        f"QICOMPASS_PAID_DAILY_LIMIT must be positive (got {PAID_DAILY_LIMIT})")

# ---------- 问事(今日页问事窗;MONETIZATION.md §问事窗) ----------
ASK_TRIAL_CREDITS = int(
    os.environ.get("QICOMPASS_ASK_TRIAL_CREDITS") or "3")
if ASK_TRIAL_CREDITS <= 0:
    raise ValueError(
        f"QICOMPASS_ASK_TRIAL_CREDITS must be positive (got {ASK_TRIAL_CREDITS})")
# 防刷闸 = IP 限铸造(非限调用):每 IP 每日最多 N 个**新试用身份**;已存身份的调用不占 IP
# 名额(公共网络真实用户互不挤占)。正常出口一天出 25 个「新装+首次问事」真人的场景不存在;
# 重装农场一天最多铸 25 号 × 3 问封顶,无利可图。
ASK_MINT_LIMIT_PER_IP = int(
    os.environ.get("QICOMPASS_ASK_MINT_LIMIT_PER_IP") or "25")
if ASK_MINT_LIMIT_PER_IP <= 0:
    raise ValueError(
        "QICOMPASS_ASK_MINT_LIMIT_PER_IP must be positive "
        f"(got {ASK_MINT_LIMIT_PER_IP})")
# 次数包(SKU com.qicompass.daily_ask.pack15)单包次数
ASK_PACK_CREDITS = int(
    os.environ.get("QICOMPASS_ASK_PACK_CREDITS") or "15")
if ASK_PACK_CREDITS <= 0:
    raise ValueError(
        f"QICOMPASS_ASK_PACK_CREDITS must be positive (got {ASK_PACK_CREDITS})")
# 次数包 product_id(Apple 配置与 iOS PurchaseManager 双端一致;不入 PRODUCT_MODULE_MAP——
# 它不是 module 权益,走 /api/ask/redeem 独立入账)
ASK_PACK_PRODUCT_ID = (
    os.environ.get("QICOMPASS_ASK_PACK_PRODUCT_ID")
    or "com.qicompass.daily_ask.pack15")
# 问事调用侧纯防脚本硬上限(每 IP 每日,只计真烧 LLM;正常用户不可达,是「限铸造非限调用」
# 的兜底闸)
ASK_IP_DAILY_LIMIT = int(
    os.environ.get("QICOMPASS_ASK_IP_DAILY_LIMIT") or "300")
if ASK_IP_DAILY_LIMIT <= 0:
    raise ValueError(
        f"QICOMPASS_ASK_IP_DAILY_LIMIT must be positive (got {ASK_IP_DAILY_LIMIT})")
# Apple DeviceCheck(跨重装设备指纹):三元组齐才启用,缺任一 → 纯限铸闸降级(启动 warning,
# 非静默)。PRIVATE_KEY 支持 "@路径"。
DEVICECHECK_TEAM_ID: str = os.environ.get("QICOMPASS_DEVICECHECK_TEAM_ID") or ""
DEVICECHECK_KEY_ID: str = os.environ.get("QICOMPASS_DEVICECHECK_KEY_ID") or ""
DEVICECHECK_PRIVATE_KEY: str = (
    os.environ.get("QICOMPASS_DEVICECHECK_PRIVATE_KEY") or "")

# ---------- LLM 失败率告警阈值 ----------
# 近 1h 窗口内 provider 调用总数 ≥ LLM_ALERT_MIN_CALLS 且失败率 ≥ LLM_ALERT_FAILURE_RATE 时,
# MeteredAIClient 打 ERROR 级「ALERT llm_failure_rate」标记日志(grep/外接 hook 可消费;不引入
# 外部告警服务,进程内 10min 节流,多 worker 各自独立节流)。min_calls 下限防低流量误报
# (如 1 次调用失败 = 100% 失败率不该告警)。
LLM_ALERT_FAILURE_RATE = float(
    os.environ.get("QICOMPASS_LLM_ALERT_FAILURE_RATE") or "0.5")
if not (0 < LLM_ALERT_FAILURE_RATE <= 1):
    raise ValueError(
        "QICOMPASS_LLM_ALERT_FAILURE_RATE must be in (0, 1] "
        f"(got {LLM_ALERT_FAILURE_RATE})")
LLM_ALERT_MIN_CALLS = int(
    os.environ.get("QICOMPASS_LLM_ALERT_MIN_CALLS") or "5")
if LLM_ALERT_MIN_CALLS <= 0:
    raise ValueError(
        f"QICOMPASS_LLM_ALERT_MIN_CALLS must be positive (got {LLM_ALERT_MIN_CALLS})")

# /api/health/llm 运维只读出口的 Bearer token:该端点返回当前 provider/模型身份、按模块
# 调用量与 provider 原始错误信息片段(可能含中转地址/上游响应内容),不得匿名公开。
# 未配置 → 端点整体 404(fail-closed:连存在性都不暴露);配置后须带
# Authorization: Bearer <token> 访问,不匹配 → 401。生产用 `openssl rand -hex 32` 生成。
LLM_HEALTH_TOKEN = os.environ.get("QICOMPASS_LLM_HEALTH_TOKEN") or ""
if LLM_HEALTH_TOKEN and not LLM_HEALTH_TOKEN.isascii():
    # fail-fast:Bearer 头经 latin-1 传输,非 ASCII token 会让 secrets.compare_digest 恒抛
    # TypeError → 恒 401(端点静默不可用且无根因线索),配置错误在启动时报。
    raise ValueError(
        "QICOMPASS_LLM_HEALTH_TOKEN must be ASCII-only (Bearer header 是 "
        "latin-1 字节,非 ASCII 令 compare_digest 恒 TypeError → 端点永远 "
        "401);请用 `openssl rand -hex 32` 生成")
if LLM_HEALTH_TOKEN != LLM_HEALTH_TOKEN.strip():
    # fail-fast(同上类别):鉴权侧对请求 token 做 .strip() 而配置侧不 strip——首尾空白
    # (CRLF .env 的经典事故)会让 compare_digest 恒 False → 端点静默永远 401。
    raise ValueError(
        "QICOMPASS_LLM_HEALTH_TOKEN 首尾不得有空白(请求侧 token 会 "
        "strip 而配置侧不 strip → compare_digest 恒不匹配,端点永远 401);"
        "请检查 .env 行尾换行/引号内空格")

# ---------- evalkit L3 裁判(默认回落生成侧,现有部署零感知) ----------
# 独立 env:同模型自评有系统性偏袒;独立配置才能"用更强的模型当裁判",
# 也才能做「Anthropic 生成 / OpenAI 裁判」交叉验证。换裁判 = 换一批分数,
# 不与旧分数混比(JUDGE_MODEL 进 evalkit RunIdentity)。
# ADR-0010「provider 单选无 fallback」评测侧同样适用。
JUDGE_PROVIDER: str = (
    os.environ.get("JUDGE_PROVIDER") or AI_PROVIDER
).strip().lower()
if JUDGE_PROVIDER not in {"anthropic", "openai"}:
    raise ValueError(
        "JUDGE_PROVIDER must be one of: anthropic, openai "
        f"(got {JUDGE_PROVIDER!r})"
    )

# 默认回落对应 provider 的生成侧 model
JUDGE_MODEL: str = (
    os.environ.get("JUDGE_MODEL")
    or (ANTHROPIC_MODEL if JUDGE_PROVIDER == "anthropic" else OPENAI_MODEL)
).strip()
if not JUDGE_MODEL:
    raise ValueError("JUDGE_MODEL must not be blank")

# 默认回落对应 provider 的生成侧 key
JUDGE_API_KEY: str | None = (
    os.environ.get("JUDGE_API_KEY")
    or (ANTHROPIC_API_KEY if JUDGE_PROVIDER == "anthropic" else OPENAI_API_KEY)
)

# 裁判 base_url 覆盖(默认回落生成侧;跨 provider 交叉验证时裁判流量
# 可指向不同网关,避免生成侧中转只代理特定模型导致裁判莫名 4xx)。
# 仅 openai 裁判分支消费(anthropic 裁判走官方默认 endpoint)。
JUDGE_BASE_URL: str = (
    os.environ.get("JUDGE_BASE_URL") or OPENAI_BASE_URL
).strip().rstrip("/")
if not JUDGE_BASE_URL:
    raise ValueError("JUDGE_BASE_URL must not be blank")


# ---------- 应用内令牌桶限流(D4 拍板,TASK-32.6)----------
# 入口 Caddy 不限流;每日额度只数真烧 LLM 的请求。排盘一次约 55–80 ms,2 核机器每秒
# 几十个纯计算请求就能占满 CPU——按用户 / IP 做令牌桶,只用标准库。
# 每个 worker 各自计数(WEB_CONCURRENCY=2 时实际上限翻倍)。
# 默认值的依据:一次完整的深度解析约 10 个请求(排盘 + M0–M7),整条链翻译约 8 个,
# 正常用户远低于上限。上线后按 rate_limit.exceeded 日志调阈值。


def _positive_int_env(name: str, default: int) -> int:
    """读正整数配置;缺省用默认值,给了一旦不是正整数就抛错(启动即失败,不静默降级)。"""
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(
            f"{name} 必须是正整数(收到 {raw!r};缺省 {default})") from None
    if value <= 0:
        raise ValueError(f"{name} 必须是正整数(收到 {raw!r};缺省 {default})")
    return value


def _int_env_at_least(name: str, default: int, *, minimum: int) -> int:
    """正整数配置 + 下限校验:低于 `minimum` 同样启动即失败(不静默抬到下限)。"""
    value = _positive_int_env(name, default)
    if value < minimum:
        raise ValueError(f"{name} 必须 ≥ {minimum}(收到 {value};缺省 {default})")
    return value


def _origin_list_env(name: str, *, default: tuple[str, ...]) -> tuple[str, ...]:
    """逗号分隔的 Origin 列表(CORS 白名单);缺省用默认值,任一项不是合法 Origin 就抛错。

    归一成浏览器序列化 Origin 头的形态(中间件按字符串精确匹配,差一个字符就静默永不命中):
    - 协议与主机小写(两者大小写不敏感,RFC 3986 §3.1 / §6.2.2)
    - 省略默认端口(`https://x:443` → `https://x`,RFC 6454 §6.2)
    """
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip()
        if not origin:
            continue
        origins.append(_normalize_origin(name, origin, default))
    if not origins:
        raise ValueError(f"{name} 配置了但没有任何有效项(缺省 {','.join(default)})")
    return tuple(origins)


_DEFAULT_PORTS = {"http": 80, "https": 443}


def _normalize_origin(name: str, origin: str, default: tuple[str, ...]) -> str:
    """校验单个 Origin 并归一;不是「协议://主机[:端口]」形态就抛错(启动即失败)。"""
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError as e:
        # 例如 https://host:abc(urlsplit 自己的 ValueError,英文且不带变量名)
        raise ValueError(
            f"{name} 的每一项必须是 Origin(协议://主机[:端口]),收到 {origin!r};"
            f"缺省 {','.join(default)}") from e
    if (parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc
            or parts.path or parts.query or parts.fragment):
        raise ValueError(
            f"{name} 的每一项必须是 Origin(协议://主机[:端口],不带路径 / 尾斜杠 / "
            f"查询串),收到 {origin!r};缺省 {','.join(default)}")
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"  # IPv6 字面量带端口时须加方括号
    if port is not None and port != _DEFAULT_PORTS[scheme]:
        host = f"{host}:{port}"
    return f"{scheme}://{host.lower()}"


RATE_LIMIT_USER_BURST = _positive_int_env("RATE_LIMIT_USER_BURST", 30)
RATE_LIMIT_USER_PER_MIN = _positive_int_env("RATE_LIMIT_USER_PER_MIN", 60)
RATE_LIMIT_IP_BURST = _positive_int_env("RATE_LIMIT_IP_BURST", 60)
# 匿名 IP 桶比用户桶宽:国内移动网络大量用户共用一个出口 IP
RATE_LIMIT_IP_PER_MIN = _positive_int_env("RATE_LIMIT_IP_PER_MIN", 120)
RATE_LIMIT_MAX_KEYS = _positive_int_env("RATE_LIMIT_MAX_KEYS", 50000)


# ---------- 官网公开排盘端点 POST /api/public/chart(TASK-45.1,S09)----------
# 官网 knowfate.app 的免费排盘器调这条端点(不登录、不签 token、不调 LLM、不落库)。
# 限流走**独立桶**:官网流量不挤占 App 排盘的匿名 IP 桶,App 也不会被官网的爬虫拖慢。
# 官网访客没有登录态,所以只按 IP 计,没有用户桶维度(带了 JWT 也照样按 IP 计)。
# 默认 30 / 30 沿用 S09 规格的「30 次 / 分钟」:访客一次访问通常排 1–5 次盘,
# 共享出口 IP(公司 / 学校 / 咖啡馆)下几个人同时用也够;每个 worker 各自计数。

# 容量下限 10:与上面两个桶同口径(任务书 45.1 第 4 条)。公开桶不参与改绑的
# 按项数扣,所以不走 main.py 的 check_cost_fits(那条的报错文案讲的是改绑),在这里直接校验。
RATE_LIMIT_PUBLIC_BURST_MIN = 10
RATE_LIMIT_PUBLIC_BURST = _int_env_at_least(
    "RATE_LIMIT_PUBLIC_BURST", 30, minimum=RATE_LIMIT_PUBLIC_BURST_MIN)
RATE_LIMIT_PUBLIC_PER_MIN = _positive_int_env("RATE_LIMIT_PUBLIC_PER_MIN", 30)

# 允许跨域调用公开端点的来源(浏览器请求头 Origin 的精确匹配,逗号分隔)。默认只有生产
# 官网;本地开发(Astro dev server)在 .env 里加 http://localhost:4321。
# 每项必须是「协议://主机[:端口]」:带路径 / 尾斜杠 / 查询串的值浏览器永远不会以这种形态
# 发 Origin,配了等于静默永不匹配——启动期直接报错,不静默降级成「跨域全挂」。
PUBLIC_CORS_ALLOWED_ORIGINS: tuple[str, ...] = _origin_list_env(
    "PUBLIC_CORS_ALLOWED_ORIGINS", default=("https://knowfate.app",))
