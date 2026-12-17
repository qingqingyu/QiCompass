"""QiCompass 宣传网站(promo-site)— 内部生成工具。

复用 backend/ 的 engine + ai client 模块(sys.path.insert),不走 HTTP 调用。
**绝不** import backend.app.config(JWT_SECRET_KEY 在 import 时会 raise)。

启动:
    cd tmp/promo-site
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=...   # 或 OPENAI_API_KEY
    export AI_PROVIDER=anthropic    # 或 openai
    uvicorn main:app --reload --port 8765

设计约束(DESIGN.md):
- 色板:#FDFCFA 极浅暖白 / #EBE3D0 卡片底 / #C33B3B 朱砂 CTA / #1C1C1C 浓墨文字
- 字体:Songti SC(标题/干支)+ PingFang SC(正文)+ SF Pro Text tabular-nums(数字)
- 8pt 基准网格;0.5pt hairline 分隔;无阴影/渐变/玻璃态
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import sqlite3
import sys
import time
import traceback
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
import markdown as md
from markupsafe import Markup

# ---------- sys.path 注入 backend(仅一次,在任何 backend import 之前) ----------
_PROMO_ROOT = Path(__file__).resolve().parent
_BACKEND_ROOT = _PROMO_ROOT.parent.parent / "backend"
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

# ---------- JWT_SECRET_KEY 占位符(必须在任何 backend import 之前) ----------
# 原因:backend/app/config.py 在 import 时强制检查 JWT_SECRET_KEY 必填,
# 而 app.ai.client → app.ai.anthropic_client 间接 import config。
# promo-site 不用 JWT(无用户系统),设一个 dev 占位符通过 import 守卫。
# 用户 shell 已设则不覆盖。
if not os.environ.get("JWT_SECRET_KEY"):
    os.environ["JWT_SECRET_KEY"] = "promo-site-dev-not-used"

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.concurrency import run_in_threadpool  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.templating import Jinja2Templates  # noqa: E402

# backend 模块复用(注意:不 import app.config,JWT_SECRET_KEY 会 raise)
from app.ai.client import create_ai_client  # noqa: E402
from app.ai.forbidden_words import validate_interpretation  # noqa: E402
from app.ai.forbidden_words import scan as scan_forbidden  # noqa: E402
from app.ai.prompts import PROMPT_VERSIONS  # noqa: E402
from app.engine.bazi_engine import BaziEngine  # noqa: E402
from app.engine.compatibility import compute_compatibility  # noqa: E402
from app.engine.daily_fortune import compute_daily_fortune  # noqa: E402
from app.engine.shensha import AUSPICIOUS  # noqa: E402  吉神 frozenset(11 个)
from app.models.compatibility import CompatibilityRequest  # noqa: E402
from app.models.daily_fortune import ChartPayload  # noqa: E402

from app.errors import (  # noqa: E402
    AIProviderError,
    BaziCalculationFailedError,
    InterpretationForbiddenError,
)

from context_builder import (  # noqa: E402
    build_bazi_context,
    build_compat_context,
    build_daily_context,
)

from v1_chain import (  # noqa: E402
    MODULE_META as V1_MODULE_META,
    V1UserInput,
    run_v1_chain,
)

import legacy_prompts
from promo_prompts import (  # noqa: E402
    CHART_QA_MAX_OUTPUT_TOKENS,
    CHART_QA_TIMEOUT_SECONDS,
    LENGTH_TIERS,
    LENGTH_TIER_APP,
    LENGTH_TIER_LABELS,
    LENGTH_TIER_PROMO,
    PROMO_MAX_OUTPUT_TOKENS,
    PROMO_TIMEOUT_SECONDS,
    render_chart_qa_prompt,
    render_prompt_with_length,
)

from console_orders import (  # noqa: E402
    delete_order,
    deterministic_parse,
    finalize_record,
    get_order,
    insert_order,
    list_by_status,
    list_orders,
    missing_critical,
    normalize_date,
    normalize_time,
    resolve_city,
    set_status,
    split_blocks,
    status_counts,
    transition_status,
    update_fields,
    update_fields_if_not_status,
)
from console_orders import birth_datetime as _order_birth_datetime  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("promo-site")


# ---------- FastAPI app ----------

app = FastAPI(title="QiCompass Promo Site", version="0.1.0")


# ---------- 未捕获异常兜底(2026-08-23 加) ----------
# 背景:handler 只捕获 engine/AI/禁词三类已知错误渲染成样式化错误页;其余异常
# (如 08-23 修的 _reality KeyError)会变成裸 "Internal Server Error",无页面
# 无日志细节,只能靠猜。本工具 localhost only(README 明确不部署公网),把
# traceback 直接显示在 500 页上 + logger.exception 打进 uvicorn 终端。
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # 用 exc 自带的 __traceback__ 拼(不依赖调用点是否处于 except 块内)
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    logger.exception("unhandled_exception path=%s", request.url.path)
    return HTMLResponse(
        status_code=500,
        content=f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>未捕获异常 · QiCompass</title>
<style>body{{font-family:PingFang SC,-apple-system,sans-serif;background:#FDFCFA;color:#1C1C1C;
margin:0;padding:40px;}} h1{{font-size:20px;color:#C33B3B;}} pre{{background:#EBE3D0;padding:16px;
border-radius:4px;white-space:pre-wrap;word-break:break-all;font-size:13px;line-height:1.6;}}
a{{color:#C33B3B;}}</style></head><body>
<h1>未捕获异常(请把下方 Traceback 发给开发者)</h1>
<p><a href="{request.url.path}">← 返回重试</a></p>
<pre>{tb}</pre>
</body></html>""",
    )

templates = Jinja2Templates(directory=str(_PROMO_ROOT / "templates"))
app.mount("/static", StaticFiles(directory=str(_PROMO_ROOT / "static")), name="static")


# ---------- 全量城市库(GeoNames cities500,2026-08-15) ----------
# data/cities.db 由 tools/build_city_db.py 生成(254k 行 / 235k 城市,含中文别名 +
# IANA 时区)。缺库不静默降级:搜索接口显式报错并给出构建指引。
# 连接策略:每请求独立只读连接(URI connect 微秒级)。不用全局连接——
# sqlite3 默认 check_same_thread=True,跨线程复用会 ProgrammingError(踩过)。

_CITY_DB_PATH = _PROMO_ROOT / "data" / "cities.db"


def _search_cities(like: str) -> list[sqlite3.Row]:
    """城市模糊搜索(在调用线程内执行,conn 用完即关,线程安全)。"""
    if not _CITY_DB_PATH.exists():
        raise FileNotFoundError(
            f"城市库缺失:{_CITY_DB_PATH}"
            "(构建方式见 tools/build_city_db.py 文件头注释)")
    conn = sqlite3.connect(f"file:{_CITY_DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            """SELECT name_zh, name, lat, lng, country, admin1, population, tz
               FROM cities
               WHERE name_zh LIKE ? OR name LIKE ?
               ORDER BY population DESC
               LIMIT 20""",
            (like, like),
        ).fetchall()
    finally:
        conn.close()


@app.get("/geo/search")
async def geo_search(q: str = ""):
    """城市搜索(中文别名 / 拼音 / 英文名模糊匹配,人口优先,top 20)。

    sqlite LIKE 全表扫 25 万行是同步 CPU 活,按项目规则丢线程池,不阻塞 event loop。
    """
    query = q.strip()
    if not query:
        return JSONResponse({"error": "q 不能为空"}, status_code=400)
    try:
        rows = await run_in_threadpool(_search_cities, f"%{query}%")
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    return {
        "q": query,
        "results": [
            {"zh": r["name_zh"], "name": r["name"], "lat": r["lat"],
             "lng": r["lng"], "country": r["country"], "admin1": r["admin1"],
             "population": r["population"], "tz": r["tz"]}
            for r in rows
        ],
    }


@app.get("/geo/tz_offset")
async def geo_tz_offset(tz: str, dt: str):
    """出生时刻的精确 UTC 偏移(按 IANA 历史规则,含 1986-1991 中国夏令时)。

    dt 是"当地钟面时刻"(YYYY-MM-DDTHH:MM,无 tzinfo);
    偏移 = 该地区该钟面时刻的真实规则(夏令时期间自动 +1)。
    DST 切换瞬间的 fold 歧义取 fold=0(误差至多 1h,极边缘,注释留档)。
    """
    tz_name = tz.strip()
    if not tz_name:
        return JSONResponse({"error": "tz 不能为空"}, status_code=400)
    try:
        zone = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as e:
        return JSONResponse(
            {"error": f"未知 IANA 时区: {tz_name!r}({e})"}, status_code=400,
        )
    if not dt.strip():
        return JSONResponse(
            {"error": "dt 不能为空(YYYY-MM-DDTHH:MM)"}, status_code=400)
    try:
        naive = datetime.fromisoformat(dt.strip())
    except ValueError as e:
        return JSONResponse(
            {"error": f"dt 解析失败: {e}(期望 YYYY-MM-DDTHH:MM)"}, status_code=400,
        )
    aware = naive.replace(tzinfo=zone)
    offset_h = aware.utcoffset().total_seconds() / 3600
    dst = aware.dst()
    return {
        "tz": tz_name,
        "offset_hours": offset_h,
        "is_dst": bool(dst) if dst is not None else False,
    }


# ---------- Jinja 过滤器 ----------

def _md_filter(text: Any) -> Markup:
    """markdown → HTML(Jinja 安全标记,免 autoescape)。

    v1 结果页 module 文本(LLM 输出)含 **粗体** 等 markdown 语法,
    模板 `{{ value | md }}` 渲染;null-ish 值渲染成空串。
    """
    if text is None:
        return Markup("")
    return Markup(_render_markdown_to_html(str(text)))


templates.env.filters["md"] = _md_filter


# ---------- AI client(启动时构造;key 缺失也构造,调用时显式报错) ----------

_ai_client = create_ai_client(
    provider=os.environ.get("AI_PROVIDER", "anthropic"),
    anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY"),
    anthropic_model=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
    openai_api_key=os.environ.get("OPENAI_API_KEY"),
    openai_model=os.environ.get("OPENAI_MODEL", "gpt-4o"),
    openai_base_url=os.environ.get(
        "OPENAI_BASE_URL", "https://api.openai.com/v1"
    ),
)


def _get_client_for_request(form) -> tuple[Any, str, str]:
    """按表单提交的 AI 配置选 client(网页填 key 优先,fallback 到 env)。

    用户决策(2026-08-13):网页上填 provider/api_key/base_url/model(可选),
    没填则 fallback 到启动时构造的 _ai_client(env key)。

    Returns:
        (client, provider_str, model_str) — 给模板展示用
    """
    api_key = (form.get("ai_api_key") or "").strip()
    if not api_key:
        # fallback:用启动时构造的 client(env key)
        return _ai_client, _ai_client.provider, _ai_client.model

    # 网页填了 key → 临时构造 client(覆盖 env)
    provider = (form.get("ai_provider") or "anthropic").strip().lower()
    base_url = (form.get("ai_base_url") or "").strip()
    model = (form.get("ai_model") or "").strip()

    if provider == "anthropic":
        anthropic_model = model or "claude-sonnet-4-6"
        # base_url 透传(Anthropic 协议中转,如 z.ai /api/anthropic);不填走官方
        return (
            create_ai_client(
                provider="anthropic",
                anthropic_api_key=api_key,
                anthropic_model=anthropic_model,
                openai_api_key=None,
                openai_model="gpt-4o",
                anthropic_base_url=base_url or None,
            ),
            "anthropic",
            anthropic_model,
        )
    elif provider == "openai":
        openai_model = model or "gpt-4o"
        openai_base_url = base_url or "https://api.openai.com/v1"
        return (
            create_ai_client(
                provider="openai",
                anthropic_api_key=None,
                anthropic_model="claude-sonnet-4-6",
                openai_api_key=api_key,
                openai_model=openai_model,
                openai_base_url=openai_base_url,
            ),
            "openai",
            openai_model,
        )
    else:
        raise ValueError(f"未知 ai_provider: {provider}(必须 anthropic 或 openai)")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """首页:三模块入口卡片。"""
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "ai_provider": _ai_client.provider,
            "ai_model": _ai_client.model,
        },
    )


@app.get("/health")
async def health():
    """健康检查 + 配置自检。"""
    return {
        "status": "ok",
        "ai_provider": _ai_client.provider,
        "ai_model": _ai_client.model,
        "backend_root": str(_BACKEND_ROOT),
    }


# AI 连通性探针超时(秒):探针 max_tokens=1,15s 覆盖连接+首 token 绰绰有余;
# 比正式解读的 AI_TIMEOUT_SECONDS 短,避免用户等一个死连接等太久。
_AI_TEST_TIMEOUT = httpx.Timeout(15.0)


@app.post("/ai/test")
async def ai_test(request: Request):
    """AI 配置连通性探针:向 LLM endpoint 发一次 max_tokens=1 的真实 ping。

    验证四件事:URL 通不通 / key 有效无效 / model 名对不对 / 有没有被限流。
    key 来源口径与 _get_client_for_request 一致:表单填了用表单,没填 fallback 环境变量。

    返回 200 + {ok: false, error}:探针失败是业务结果不是服务端错误,
    错误文本直接展示给用户(错误显式传播,不吞)。
    """
    form = await request.form()
    provider = (form.get("ai_provider") or "").strip().lower()
    api_key = (form.get("ai_api_key") or "").strip()
    base_url = (form.get("ai_base_url") or "").strip()
    model = (form.get("ai_model") or "").strip()

    if provider not in ("anthropic", "openai"):
        return JSONResponse(
            {"ok": False, "error": f"未知 ai_provider:{provider!r}(必须 anthropic 或 openai)"},
        )

    key_source = "form"
    if not api_key:
        env_name = "ANTHROPIC_API_KEY" if provider == "anthropic" else "OPENAI_API_KEY"
        api_key = os.environ.get(env_name) or ""
        key_source = "env"
    if not api_key:
        return JSONResponse(
            {"ok": False,
             "error": "API key 未填,环境变量也没有"
                      f"(export {env_name}=... 后重启,或在表单里填 key)"},
        )

    if provider == "anthropic":
        # 对齐 AnthropicClient:base_url 可选(Anthropic 协议中转),不填走官方
        base = (base_url or "https://api.anthropic.com").rstrip("/")
        url = f"{base}/v1/messages"
        model = model or "claude-sonnet-4-6"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
    else:
        base = (base_url or "https://api.openai.com/v1").rstrip("/")
        url = f"{base}/chat/completions"
        model = model or "gpt-4o"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
    payload = {
        "model": model,
        "max_tokens": 1,
        "temperature": 0,
        "messages": [{"role": "user", "content": "ping"}],
    }

    start = time.perf_counter()
    try:
        # trust_env=False 对齐 OpenAIClient:本地代理(Clash 等)TLS-in-TLS
        # 隧道会造成假失败,探针必须绕开用户级代理才反映真实连通性。
        async with httpx.AsyncClient(timeout=_AI_TEST_TIMEOUT, trust_env=False) as client:
            resp = await client.post(url, headers=headers, json=payload)
        latency_ms = round((time.perf_counter() - start) * 1000)
    except httpx.TimeoutException as e:
        return JSONResponse(
            {"ok": False,
             "error": f"超时(15s 内无响应,{type(e).__name__})— "
                      "URL 不通或该 endpoint 需要代理"},
        )
    except httpx.RequestError as e:
        return JSONResponse(
            {"ok": False,
             "error": f"连接失败({type(e).__name__}):{e} — "
                      "检查 Base URL 拼写 / DNS / 网络"},
        )

    if resp.status_code == 401:
        return JSONResponse({"ok": False, "error": "HTTP 401 — API key 无效或未授权"})
    if resp.status_code == 403:
        return JSONResponse(
            {"ok": False,
             "error": "HTTP 403 — key 无权限,或请求地区被拒"
                      "(Anthropic 对部分地区直接回 403 Request not allowed,"
                      "官方 endpoint 需代理;中转 endpoint 则检查 key 是否开通该模型)"},
        )
    if resp.status_code == 404:
        return JSONResponse(
            {"ok": False,
             "error": "HTTP 404 — Base URL 或 model 名不对"
                      "(OpenAI 系检查路径是否以 /v1 结尾)"},
        )
    if resp.status_code == 429:
        return JSONResponse(
            {"ok": False, "error": "HTTP 429 — 限流(key 额度或频率受限)"},
        )
    if resp.status_code >= 400:
        # 其他 4xx/5xx:带响应体片段,便于第三方网关(clawto.link 等)排查
        return JSONResponse(
            {"ok": False, "error": f"HTTP {resp.status_code}:{resp.text[:200]}"},
        )

    return JSONResponse({
        "ok": True,
        "provider": provider,
        "model": model,
        "key_source": key_source,
        "latency_ms": latency_ms,
    })


# ---------- 深度解析(阶段 2) ----------

# element 英文 → 中文(与 backend/spikes/prompt_validation/run_spike.py 的 _ELEMENT_ZH 表对齐)
_ELEMENT_ZH = {"wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水"}

_STRENGTH_LABEL_ZH = {
    "strong": "偏旺",
    "weak": "偏弱",
    "balanced": "中和",
    "special_pattern": "呈现从格特征",
}


def _render_markdown_to_html(text: str) -> str:
    """markdown 文本 → 安全 HTML(extensions 选用 nl2br + 标题/列表/引用基础语法)。

    不引入 bleach / nh3(避免新依赖);AI 输出已过 forbidden_words 校验,
    且 LLM 模板严格约束输出格式(不会主动产 <script>),HTML 注入风险可接受。
    若后续要更严格,引入 nh3 (~1MB pure Python)。
    """
    return md.markdown(
        text,
        extensions=["nl2br", "tables", "fenced_code"],
        output_format="html5",
    )


def _parse_birth_from_form(form) -> tuple[datetime, str, float, str]:
    """从表单数据构造 birth datetime / gender / longitude。

    表单字段:birth_date(YYYY-MM-DD)/ birth_time(HH:MM)/ tz_offset(整数小时) /
            gender(male/female) / longitude(float)
    """
    birth_date_str = form.get("birth_date")
    birth_time_str = form.get("birth_time")
    tz_offset_str = form.get("tz_offset", "8")
    gender = form.get("gender", "male")
    longitude_str = form.get("longitude", "116.4074")

    if not birth_date_str or not birth_time_str:
        raise ValueError("birth_date 和 birth_time 必填")

    # 拼成 naive datetime 然后附 tz_offset(timedelta)
    naive = datetime.fromisoformat(f"{birth_date_str}T{birth_time_str}:00")
    tz = timezone(timedelta(hours=int(tz_offset_str)))
    birth = naive.replace(tzinfo=tz)
    # 引擎 birth_timezone(hash v3,TASK-40.1 起必填):表单只有整数小时偏移,
    # 没有城市时区(/bazi 表单无 city_tz 字段)——兜底 Asia/Shanghai。仅 +8 时
    # 与偏移一致;其余偏移下当前时柱按上海时间算,是近似(promo 的 content_hash
    # 不进权益,仅供缓存 / 日志,可接受;promo 页本就是物料预览工具)
    tz_name = (form.get("city_tz") or "").strip() or "Asia/Shanghai"
    return birth, gender, float(longitude_str), tz_name


def _parse_length_tier(form) -> str:
    """解析篇幅档表单字段(默认加长版 — promo 物料是本工具主用途)。

    非法值显式抛 ValueError(由各 handler 的表单 try 捕获 → 400 页),
    不静默纠正。
    """
    tier = (form.get("length_tier") or "promo").strip().lower()
    if tier not in LENGTH_TIERS:
        raise ValueError(f"未知 length_tier:{tier!r}(必须 promo 或 app)")
    return tier


# ---------- 命盘问答预填(2026-08-16:命书结果页内嵌提问框) ----------

# 出生信息字段白名单:命书 → 问答 同一张盘的携带口径。
# 故意不含 ai_api_key / ai_base_url 等(key 不落服务端渲染的页面源码)。
# AI 配置由 key_manager.js 在内嵌框提交瞬间从 localStorage 注入 hidden
# fields(2026-08-30);未保存过配置则走 env fallback(_get_client_for_request)。
_ASK_PREFILL_KEYS = (
    "birth_date", "birth_time", "gender", "longitude", "tz_offset", "city", "city_tz",
)


def _ask_prefill_from_form(form) -> dict[str, str]:
    """从已验证的出生表单取原始字符串,供内嵌提问框隐藏携带。

    city / city_tz 手动经度模式下可能缺失 → 不带该键(GET /ask 端不预填那两项)。
    """
    return {k: form[k] for k in _ASK_PREFILL_KEYS if form.get(k)}


def _ask_prefill_url(prefill: dict[str, str]) -> str:
    """/ask 预填回链(query 参数化,供「再问一个」/ 错误页返回不断链)。"""
    return "/ask?" + urlencode(prefill)


# ---------- 禁词柔化(2026-08-23,用户决策) ----------
# backend D10(App 路径)保持「命中即拦截」不变 — 那是产品防线,替换会掩盖 AI 故障。
# promo-site 不同:用户本人过目后才导出发平台,命中一个词整篇作废太狠。
# 策略:替换成产品口径的模糊叙事词(倾向/大概率)→ 复扫 → 仍有残留(backend
# 词表新增且本表没跟上映射)才走原 422 拦截。替换情况在结果页横幅明示,不静默。
_FORBIDDEN_SOFTENERS: dict[str, str] = {
    "必成": "大概率会成",
    "必分": "大概率会分",
    "必破财": "大概率破财",
    "必定": "大概率",
    "一定会": "很可能会",
    "一定不会": "很可能不会",
    "必然": "大概率",
    "绝对": "基本",
    "百分之百": "十有八九",
    "铁定": "大概率",
    "注定": "大概率",
}


def _soften_forbidden(text: str) -> tuple[str, list[str]]:
    """替换禁词为模糊叙事词,返回 (新文本, 替换说明 如 '必然→大概率 ×2')。

    无命中文本原样返回。替换词本身不含任何禁词子串,替换后必过复扫;
    复扫(由调用方调 validate_interpretation)仍命中 = 词表有未映射新词,显式拦截。
    """
    notes: list[str] = []
    for word, soft in _FORBIDDEN_SOFTENERS.items():
        count = text.count(word)
        if count:
            text = text.replace(word, soft)
            notes.append(f"{word} → {soft} ×{count}")
    return text, notes


async def _interpret_with_tier(client: Any, prompt: str, length_tier: str) -> str:
    """按篇幅档调 AI:加长版放大 max_tokens + 超时,App 标准走 config 默认。

    加长版每章 1000-1500 字(付费 6 章总 6000-9000 字),config 默认
    1024 token / 90s 必然截断/超时,故 promo 档单独放大。
    """
    if length_tier == LENGTH_TIER_PROMO:
        return await client.interpret(
            prompt, temperature=0.6,
            max_tokens=PROMO_MAX_OUTPUT_TOKENS,
            timeout=PROMO_TIMEOUT_SECONDS,
        )
    return await client.interpret(prompt, temperature=0.6)


def _strip_code_fences(text: str) -> str:
    """剥 LLM 违约附加的 ```json 围栏(镜像 backend/app/api/interpret/output_contracts.py
    `_strip_code_fences`,后者又镜像 iOS OrderedJSONParser.stripCodeFences,
    三处算法必须逐字符对齐——口径:容忍围栏,prompt 已禁只是防御)。
    不直接 import backend 那份:它是 api 层的下划线私有函数,跨层引用会把
    promo 启动绑到 backend api 内部布局(重命名即炸);本地镜像,改算法时
    三处同步。
    """
    t = text.strip()
    if not t.startswith("```"):
        return t
    t = t[3:]
    i = 0
    while i < len(t) and t[i].isalpha():
        i += 1
    t = t[i:].lstrip()
    fence_end = t.rfind("```")
    if fence_end != -1:
        t = t[:fence_end]
    return t.strip()


def _daily_json_to_markdown(text: str) -> str:
    """daily_fortune v4 起 App 档返回 JSON 五段,转 markdown 卡片式展示(2026-10-07)。

    backend 契约(v4 起,当前 v6)= {headline, work, relationships, energy,
    reminder} 五个字符串字段(v6 新增可选 ask_suggestions,promo 不消费)。
    五键齐全才转;不合规(非 JSON / 缺键)原样返回
    并留 warning 日志——裸文本可见即诚实降级,不静默吞。围栏容忍口径与
    backend 校验层/iOS 渲染层对齐(_strip_code_fences)。仅 App 档调用
    (/daily handler 按档分流);promo 长文档返回散文,由 handler 直接
    透传不进本函数。
    """
    try:
        payload = json.loads(_strip_code_fences(text))
    except ValueError:
        logger.warning("daily.json_parse_failed:非 JSON 响应,按原文展示")
        return text
    if not isinstance(payload, dict):
        logger.warning("daily.json_non_dict:顶层非 object,按原文展示")
        return text
    keys = ("headline", "work", "relationships", "energy", "reminder")
    if not all(isinstance(payload.get(k), str) and payload[k].strip() for k in keys):
        logger.warning("daily.json_keys_incomplete keys=%s,按原文展示", sorted(payload, key=str))
        return text
    # v6(2026-10-25)起 headline 为两短句(\n 分隔,模型偶发双写转义):
    # markdown 单行标题跨行加粗会碎,拼回「 · 」单行展示;App 内两行渲染是
    # iOS 的事,promo 只管展示完整。ask_suggestions 为 v6 新增可选键,promo
    # 不展示(五键校验宽容多余键,天然兼容)。
    headline = payload["headline"].strip().replace("\\n", "\n").replace("\n", " · ")
    return "\n".join([
        f"**{headline}**",
        "",
        f"**事业** — {payload['work'].strip()}",
        "",
        f"**关系** — {payload['relationships'].strip()}",
        "",
        f"**精力** — {payload['energy'].strip()}",
        "",
        f"> {payload['reminder'].strip()}",
    ])


@app.get("/bazi", response_class=HTMLResponse)
async def bazi_form(request: Request):
    """深度解析输入表单。"""
    return templates.TemplateResponse(
        "bazi_form.html",
        {"request": request},
    )


def _prepare_chart_for_template(chart: dict) -> None:
    """给 chart dict 加模板需要的派生字段(in-place 修改,对齐 iOS 模板字段)。

    - 每柱补 gan_element_zh / zhi_element_zh / hide_gan_with_shishen(藏干 zip 十神)
    - shensha 分吉/凶两组(对齐 backend AUSPICIOUS frozenset)
    - element_balance 总数(供条形图算百分比)
    - strength_label / favorable_zh / unfavorable_zh 中文映射
    """
    # 1. 每柱补中文五行 + 藏干 zip 十神
    for pos in ('year', 'month', 'day', 'hour'):
        p = chart['pillars'][pos]
        p['gan_element_zh'] = _ELEMENT_ZH.get(p['gan_element'], '?')
        p['zhi_element_zh'] = _ELEMENT_ZH.get(p['zhi_element'], '?')
        # 藏干 zip 十神(过滤空值,日主柱可能特殊)
        hide_gan = p.get('hide_gan', []) or []
        shishen_zhi = p.get('shishen_zhi', []) or []
        p['hide_gan_with_shishen'] = list(zip(hide_gan, shishen_zhi))

    # 2. 神煞分组(对齐 backend AUSPICIOUS frozenset,11 吉 + 9 凶)
    ji, xiong = [], []
    for s in chart.get('shensha', []):
        (ji if s['name'] in AUSPICIOUS else xiong).append(s)
    chart['shensha_ji'] = ji
    chart['shensha_xiong'] = xiong

    # 3. 五行总数(供条形图百分比)
    eb = chart['element_balance']
    chart['element_total'] = sum(eb.values()) or 1  # 防 0 除

    # 4. 中文映射
    chart['strength_label'] = _STRENGTH_LABEL_ZH.get(
        chart['day_master_strength'], chart['day_master_strength'],
    )
    chart['favorable_zh'] = '、'.join(
        _ELEMENT_ZH.get(e, e) for e in chart['favorable_elements']
    ) or '—'
    chart['unfavorable_zh'] = '、'.join(
        _ELEMENT_ZH.get(e, e) for e in chart['unfavorable_elements']
    ) or '—'

    # 5. 出生信息格式化(供 chart-header 显示)
    birth_dt = chart.get('true_solar_time')
    if birth_dt:
        chart['true_solar_time_str'] = birth_dt.strftime('%Y-%m-%d %H:%M')


@app.post("/bazi", response_class=HTMLResponse)
async def bazi_handler(request: Request):
    """深度解析主流程:出生信息 → BaziEngine → render_prompt → AI → markdown。

    错误显式传播:engine 失败 / AI 失败 / 禁词命中 都显式渲染到结果页,
    不静默吞。日志记录全部细节。
    """
    form = await request.form()
    try:
        birth, gender, longitude, tz_name = _parse_birth_from_form(form)
        length_tier = _parse_length_tier(form)
    except (ValueError, TypeError) as e:
        logger.warning("bazi.form_parse_failed error=%s", e)
        return templates.TemplateResponse(
            "bazi_result.html",
            _form_error_ctx(request, e, "/bazi"),
            status_code=400,
        )

    try:
        # ① engine 排盘(CPU-bound,放线程池)
        engine = BaziEngine()
        chart = await run_in_threadpool(
            engine.calculate,
            birth=birth,
            gender=gender,
            longitude=longitude,
            zi_hour_rule="zi_next_day",  # 产品默认(对齐 CLAUDE.md "强制 setSect(1)")
            birth_timezone=tz_name,
        )

        # ② 拍平成 prompt context(转调 spike builder)
        city = form.get("city") or None  # 手动经度模式下为 None
        context = build_bazi_context(chart, birth, gender, longitude, city=city)

        # ③ 渲染 prompt + 调 AI(网页填 key 优先,fallback env)
        client, _used_provider, _used_model = _get_client_for_request(form)
        module_tier = (form.get("module_tier") or "paid").strip().lower()
        if module_tier not in {"paid", "free"}:
            module_tier = "paid"
        module = f"bazi_deep_{module_tier}"
        # 现实对照变体(2026-08-15 方案 A+C):付费+加长版 且 填了现状 → 第七阶段
        reality = (form.get("reality_summary") or "").strip()
        if reality and module == legacy_prompts.PAID and length_tier == LENGTH_TIER_PROMO:
            module = "bazi_deep_paid_reality"
            context["reality_summary"] = reality
        prompt = render_prompt_with_length(module, context, length_tier)
        markdown_text = await _interpret_with_tier(client, prompt, length_tier)

        # ④ 禁词校验(强制:promo 物料上公开平台,命中即 raise)
        # 禁词柔化(2026-08-23):先替换,残留才拦(见 _soften_forbidden 注释)
        markdown_text, forbidden_notes = _soften_forbidden(markdown_text)
        validate_interpretation(markdown_text)
        if forbidden_notes:
            logger.warning("promo.forbidden_softened notes=%s", forbidden_notes)

        # ⑤ 给模板加派生字段(中文映射 + 神煞分组 + 五行总数 + 藏干 zip)
        _prepare_chart_for_template(chart)

        logger.info(
            "bazi.ok content_hash=%s day_master=%s strength=%s",
            chart["content_hash"], chart["pillars"]["day"]["gan"], chart["day_master_strength"],
        )

        return templates.TemplateResponse(
            "bazi_result.html",
            {
                "request": request,
                "chart": chart,
                "gender": gender,
                "markdown_html": _render_markdown_to_html(markdown_text),
                "markdown_text": markdown_text,
                "module_name": module,
                "length_label": LENGTH_TIER_LABELS[length_tier],
                "ai_provider": client.provider,
                "ai_model": client.model,
                "forbidden_notes": forbidden_notes,
                # `_reality` 是 promo 本地变体名,不在 backend PROMPT_VERSIONS 里;
                # 直接用 module 查会 KeyError → AI 生成完之后裸 500(2026-08-23 修,
                # 取 base module 的版本号)
                "prompt_version": PROMPT_VERSIONS[module.removesuffix("_reality")],
                # 内嵌提问框隐藏携带(命书 → 问答 同一张盘)
                "ask_prefill": _ask_prefill_from_form(form),
            },
        )

    except BaziCalculationFailedError as e:
        logger.error("bazi.engine_failed content_hash=%s error=%s", getattr(e, "content_hash", "?"), e)
        return templates.TemplateResponse(
            "bazi_result.html",
            _engine_error_ctx(request, e),
            status_code=500,
        )
    except AIProviderError as e:
        logger.error("bazi.ai_failed error=%s", e)
        return templates.TemplateResponse(
            "bazi_result.html",
            _ai_error_ctx(request, e),
            status_code=503,
        )
    except InterpretationForbiddenError as e:
        logger.warning("bazi.forbidden_words_hit error=%s", e)
        return templates.TemplateResponse(
            "bazi_result.html",
            _forbidden_error_ctx(request, e),
            status_code=422,
        )


# ---------- 错误上下文 helper(三模块共用) ----------

_HINTS = {
    "engine": "排查方向:① 出生时间是否合理(年份 1900+、月日时分合法);② 经度范围 -180~180;③ 时间是否在子时边界(23:00-01:00)。",
    "ai_provider": "排查方向:① <code>export ANTHROPIC_API_KEY=sk-ant-...</code> 或 <code>export OPENAI_API_KEY=sk-...</code>(二选一,与 <code>AI_PROVIDER</code> 对齐);② key 余额/有效性;③ 网络(国内访问 Anthropic/OpenAI 需代理)。",
    "forbidden": "AI 输出命中绝对化用语(必成 / 注定 / 一定 等)。处理:① 在表单里换一组出生信息重试;② 若反复命中,可能 prompt 模板有问题,需在 <code>backend/app/ai/prompts.py</code> 强化约束。",
}


def _form_error_ctx(request: Request, e: Exception, back_url: str = "/bazi") -> dict:
    return {
        "request": request,
        "error": f"表单解析失败:{e}",
        "error_type": "表单错误",
        "error_hint": "排查方向:① 出生日期 / 时间字段格式(YYYY-MM-DD + HH:MM);② 经度数值范围 -180 ~ 180;③ 时区整数(-12 ~ 14)。",
        "back_url": back_url,
    }


def _engine_error_ctx(request: Request, e: Exception, back_url: str = "/bazi") -> dict:
    return {
        "request": request,
        "error": f"排盘失败:{e}",
        "error_type": "排盘失败",
        "error_hint": _HINTS["engine"],
        "back_url": back_url,
    }


def _ai_error_ctx(request: Request, e: Exception, back_url: str = "/bazi") -> dict:
    return {
        "request": request,
        "error": f"AI 调用失败:{e}",
        "error_type": "AI 调用失败",
        "error_hint": _HINTS["ai_provider"],
        "back_url": back_url,
    }


def _forbidden_error_ctx(request: Request, e: Exception, back_url: str = "/bazi") -> dict:
    return {
        "request": request,
        "error": f"禁词拦截:{e}",
        "error_type": "禁词拦截",
        "error_hint": _HINTS["forbidden"],
        "back_url": back_url,
    }


# ---------- 合盘(阶段 3) ----------

def _chart_dict_to_payload(chart: dict) -> ChartPayload:
    """从 BaziEngine.calculate() dict 构造 ChartPayload(供 compatibility / daily_fortune 用)。

    BaziEngine 返回 dict 字段对齐 ChartPayload schema( Pydantic 自动验证)。
    four_pillars 需要手动提炼成 {pos: PillarRef(gan, zhi)}。
    """
    p = chart["pillars"]
    return ChartPayload(
        day_master=p["day"]["gan"],
        day_master_element=p["day"]["gan_element"],
        day_master_strength=chart["day_master_strength"],
        favorable_elements=chart["favorable_elements"],
        unfavorable_elements=chart["unfavorable_elements"],
        four_pillars={
            pos: {"gan": p[pos]["gan"], "zhi": p[pos]["zhi"]}
            for pos in ("year", "month", "day", "hour")
        },
        luck_pillars=chart["luck_pillars"],  # model_validate 自动转 list[LuckPillar]
        calc_rule_snapshot=chart.get("calc_rule_snapshot"),
    )


@app.get("/compat", response_class=HTMLResponse)
async def compat_form(request: Request):
    """合盘输入表单(两人)。"""
    return templates.TemplateResponse(
        "compat_form.html",
        {"request": request},
    )


@app.post("/compat", response_class=HTMLResponse)
async def compat_handler(request: Request):
    """合盘主流程:两人出生信息 → BaziEngine × 2 → compute_compatibility → AI → markdown。"""
    form = await request.form()
    try:
        birth_a, gender_a, longitude_a, tz_name_a = _parse_birth_from_form_with_prefix(form, "a")
        birth_b, gender_b, longitude_b, tz_name_b = _parse_birth_from_form_with_prefix(form, "b")
        context_label_key = form.get("context_label", "general")
        length_tier = _parse_length_tier(form)
    except (ValueError, TypeError) as e:
        logger.warning("compat.form_parse_failed error=%s", e)
        return templates.TemplateResponse(
            "compat_result.html",
            _form_error_ctx(request, e, "/compat"),
            status_code=400,
        )

    try:
        # ① 跑两人排盘(并行线程池)
        engine = BaziEngine()
        chart_a, chart_b = await run_in_threadpool(
            _calculate_two_charts,
            engine, birth_a, gender_a, longitude_a,
            birth_b, gender_b, longitude_b,
        )

        # ② 构造 CompatibilityRequest(模式 A:两人 hash + payload)
        compat_req = CompatibilityRequest(
            person_a_hash=chart_a["content_hash"],
            person_b_hash=chart_b["content_hash"],
            chart_payload_a=_chart_dict_to_payload(chart_a),
            chart_payload_b=_chart_dict_to_payload(chart_b),
            context=context_label_key,
        )
        compat_resp = await run_in_threadpool(compute_compatibility, req=compat_req)

        # ③ 渲染 prompt + 调 AI(网页填 key 优先,fallback env)
        client, _used_provider, _used_model = _get_client_for_request(form)
        module_tier = (form.get("module_tier") or "paid").strip().lower()
        if module_tier not in {"paid", "free"}:
            module_tier = "paid"
        module = f"compatibility_{module_tier}"
        city_a = form.get("city_a") or None
        city_b = form.get("city_b") or None
        context = build_compat_context(
            chart_a, chart_b, compat_resp,
            birth_a, birth_b,
            gender_a, gender_b,
            longitude_a, longitude_b,
            context_label_key=context_label_key,
            city_a=city_a, city_b=city_b,
        )
        prompt = render_prompt_with_length(module, context, length_tier)
        markdown_text = await _interpret_with_tier(client, prompt, length_tier)

        # ④ 禁词校验
        # 禁词柔化(2026-08-23):先替换,残留才拦(见 _soften_forbidden 注释)
        markdown_text, forbidden_notes = _soften_forbidden(markdown_text)
        validate_interpretation(markdown_text)
        if forbidden_notes:
            logger.warning("promo.forbidden_softened notes=%s", forbidden_notes)

        # 给两人 chart 加派生字段(供模板对齐 iOS DualPillarsTable)
        _prepare_chart_for_template(chart_a)
        _prepare_chart_for_template(chart_b)

        logger.info(
            "compat.ok hash_a=%s hash_b=%s five_elements=%s",
            chart_a["content_hash"][:8], chart_b["content_hash"][:8],
            compat_resp.qualitative_assessment.five_elements,
        )

        return templates.TemplateResponse(
            "compat_result.html",
            {
                "request": request,
                "chart_a": chart_a, "chart_b": chart_b,
                "compat_resp": compat_resp,
                "assessment": compat_resp.qualitative_assessment,
                "synced_fortune": compat_resp.synced_fortune,
                "context_label_zh": _CONTEXT_LABEL_ZH.get(context_label_key, context_label_key),
                "markdown_html": _render_markdown_to_html(markdown_text),
                "markdown_text": markdown_text,
                "module_name": module,
                "length_label": LENGTH_TIER_LABELS[length_tier],
                "ai_provider": client.provider,
                "ai_model": client.model,
                "forbidden_notes": forbidden_notes,
                "prompt_version": PROMPT_VERSIONS[module],
            },
        )

    except BaziCalculationFailedError as e:
        logger.error("compat.engine_failed error=%s", e)
        return templates.TemplateResponse(
            "compat_result.html",
            _engine_error_ctx(request, e, "/compat"),
            status_code=500,
        )
    except AIProviderError as e:
        logger.error("compat.ai_failed error=%s", e)
        return templates.TemplateResponse(
            "compat_result.html",
            _ai_error_ctx(request, e, "/compat"),
            status_code=503,
        )
    except InterpretationForbiddenError as e:
        logger.warning("compat.forbidden_words_hit error=%s", e)
        return templates.TemplateResponse(
            "compat_result.html",
            _forbidden_error_ctx(request, e, "/compat"),
            status_code=422,
        )


def _calculate_two_charts(engine, birth_a, gender_a, longitude_a, tz_a,
                          birth_b, gender_b, longitude_b, tz_b):
    """同步跑两人排盘(供 run_in_threadpool 调用,内部两次串行 calculate)。"""
    chart_a = engine.calculate(
        birth=birth_a, gender=gender_a,
        longitude=longitude_a, zi_hour_rule="zi_next_day",
        birth_timezone=tz_a,
    )
    chart_b = engine.calculate(
        birth=birth_b, gender=gender_b,
        longitude=longitude_b, zi_hour_rule="zi_next_day",
        birth_timezone=tz_b,
    )
    return chart_a, chart_b


def _parse_birth_from_form_with_prefix(form, prefix: str) -> tuple[datetime, str, float, str]:
    """带前缀的表单解析(prefix='a' 读 birth_date_a / birth_time_a / ...)。"""
    birth_date_str = form.get(f"birth_date_{prefix}")
    birth_time_str = form.get(f"birth_time_{prefix}")
    tz_offset_str = form.get(f"tz_offset_{prefix}", "8")
    gender = form.get(f"gender_{prefix}", "male")
    longitude_str = form.get(f"longitude_{prefix}", "116.4074")

    if not birth_date_str or not birth_time_str:
        raise ValueError(f"birth_date_{prefix} 和 birth_time_{prefix} 必填")

    naive = datetime.fromisoformat(f"{birth_date_str}T{birth_time_str}:00")
    tz = timezone(timedelta(hours=int(tz_offset_str)))
    birth = naive.replace(tzinfo=tz)
    # 引擎 birth_timezone(hash v3,TASK-40.1 起必填):/compat 表单无城市时区
    # 字段,兜底 Asia/Shanghai(仅 +8 时与偏移一致,其余偏移下近似);
    # promo 的 content_hash 不进权益
    tz_name = (form.get(f"city_tz_{prefix}") or "").strip() or "Asia/Shanghai"
    return birth, gender, float(longitude_str), tz_name


# ---------- 每日运势(阶段 3) ----------

_CONTEXT_LABEL_ZH = {"general": "通用", "marriage": "婚姻", "business": "事业"}


@app.get("/daily", response_class=HTMLResponse)
async def daily_form(request: Request):
    """每日运势输入表单(出生信息 + 目标日期)。"""
    return templates.TemplateResponse(
        "daily_form.html",
        {"request": request},
    )


@app.post("/daily", response_class=HTMLResponse)
async def daily_handler(request: Request):
    """每日运势主流程:出生信息 → BaziEngine → compute_daily_fortune → AI → markdown。"""
    form = await request.form()
    try:
        birth, gender, longitude, tz_name = _parse_birth_from_form(form)
        target_date_str = form.get("target_date")
        if not target_date_str:
            raise ValueError("target_date 必填")
        target_date = datetime.fromisoformat(target_date_str).date()
        length_tier = _parse_length_tier(form)
    except (ValueError, TypeError) as e:
        logger.warning("daily.form_parse_failed error=%s", e)
        return templates.TemplateResponse(
            "daily_result.html",
            _form_error_ctx(request, e, "/daily"),
            status_code=400,
        )

    try:
        # ① 先跑 BaziEngine 拿 chart_payload(用户填出生信息,不是命盘 JSON)
        engine = BaziEngine()
        chart = await run_in_threadpool(
            engine.calculate,
            birth=birth, gender=gender,
            longitude=longitude, zi_hour_rule="zi_next_day",
            birth_timezone=tz_name,
        )

        # ② 转 ChartPayload 类型
        chart_payload = _chart_dict_to_payload(chart)

        # ③ compute_daily_fortune
        daily_resp = await run_in_threadpool(
            compute_daily_fortune,
            chart_hash=chart["content_hash"],
            target_date=target_date,
            chart_payload=chart_payload,
        )

        # ④ 渲染 prompt + AI(网页填 key 优先,fallback env)
        client, _used_provider, _used_model = _get_client_for_request(form)
        module = "daily_fortune"
        context = build_daily_context(chart, daily_resp, target_date)
        prompt = render_prompt_with_length(module, context, length_tier)
        markdown_text = await _interpret_with_tier(client, prompt, length_tier)

        # ⑤ 禁词校验
        # 禁词柔化(2026-08-23):先替换,残留才拦(见 _soften_forbidden 注释)
        markdown_text, forbidden_notes = _soften_forbidden(markdown_text)
        validate_interpretation(markdown_text)
        if forbidden_notes:
            logger.warning("promo.forbidden_softened notes=%s", forbidden_notes)
        # App 档(v4 起 JSON 五段)转 markdown 卡片式展示;promo 长文档透传。
        # 只对 app 档调用:promo 散文是契约输出,透传即可,进函数只会误打
        # json_parse_failed warning(期望路径不该记成故障)。
        if length_tier == LENGTH_TIER_APP:
            markdown_text = _daily_json_to_markdown(markdown_text)

        # ⑥ 给 chart 加派生字段(供模板对齐 iOS)
        _prepare_chart_for_template(chart)

        logger.info(
            "daily.ok content_hash=%s target=%s day_pillar=%s",
            chart["content_hash"][:8], target_date, daily_resp.day_pillar,
        )

        return templates.TemplateResponse(
            "daily_result.html",
            {
                "request": request,
                "chart": chart,
                "daily_resp": daily_resp,
                "target_date": target_date,
                "markdown_html": _render_markdown_to_html(markdown_text),
                "markdown_text": markdown_text,
                "module_name": module,
                "length_label": LENGTH_TIER_LABELS[length_tier],
                "ai_provider": client.provider,
                "ai_model": client.model,
                "forbidden_notes": forbidden_notes,
                "prompt_version": PROMPT_VERSIONS[module],
            },
        )

    except BaziCalculationFailedError as e:
        logger.error("daily.engine_failed error=%s", e)
        return templates.TemplateResponse(
            "daily_result.html",
            _engine_error_ctx(request, e, "/daily"),
            status_code=500,
        )
    except AIProviderError as e:
        logger.error("daily.ai_failed error=%s", e)
        return templates.TemplateResponse(
            "daily_result.html",
            _ai_error_ctx(request, e, "/daily"),
            status_code=503,
        )
    except InterpretationForbiddenError as e:
        logger.warning("daily.forbidden_words_hit error=%s", e)
        return templates.TemplateResponse(
            "daily_result.html",
            _forbidden_error_ctx(request, e, "/daily"),
            status_code=422,
        )


# ---------- 命盘问答(2026-08-15 加,用户模板拆解方案 B) ----------


@app.get("/ask", response_class=HTMLResponse)
async def ask_form(request: Request):
    """命盘问答输入表单(出生信息 + 任意问题)。

    支持 query 预填(_ASK_PREFILL_KEYS 同名字段):命书结果页内嵌提问框
    提交出错、或 ask_result「再问一个」回链携带,避免重复填出生信息。
    """
    prefill = {k: request.query_params[k] for k in _ASK_PREFILL_KEYS if k in request.query_params}
    return templates.TemplateResponse(
        "ask_form.html", {"request": request, "prefill": prefill},
    )


@app.post("/ask", response_class=HTMLResponse)
async def ask_handler(request: Request):
    """命盘问答主流程:出生信息 → BaziEngine → QA prompt(结论/根因/行动/反直觉/反问)→ AI。

    错误显式传播,与三模块同口径(engine/AI/禁词分别渲染错误页)。
    表单解析成功后错误页返回链带出生信息预填(不断链);解析失败返回裸 /ask
    (此时字段值本身可疑,预填无意义)。
    """
    form = await request.form()
    try:
        birth, gender, longitude, tz_name = _parse_birth_from_form(form)
        question = (form.get("question") or "").strip()
        if not question:
            raise ValueError("问题不能为空")
    except (ValueError, TypeError) as e:
        logger.warning("ask.form_parse_failed error=%s", e)
        return templates.TemplateResponse(
            "ask_result.html",
            _form_error_ctx(request, e, "/ask"),
            status_code=400,
        )
    prefill = _ask_prefill_from_form(form)
    ask_back_url = _ask_prefill_url(prefill)

    try:
        engine = BaziEngine()
        chart = await run_in_threadpool(
            engine.calculate,
            birth=birth,
            gender=gender,
            longitude=longitude,
            zi_hour_rule="zi_next_day",
            birth_timezone=tz_name,
        )
        city = form.get("city") or None
        context = build_bazi_context(chart, birth, gender, longitude, city=city)

        client, used_provider, used_model = _get_client_for_request(form)
        prompt = render_chart_qa_prompt(context, question)
        markdown_text = await client.interpret(
            prompt,
            temperature=0.6,
            max_tokens=CHART_QA_MAX_OUTPUT_TOKENS,
            timeout=CHART_QA_TIMEOUT_SECONDS,
        )

        # 禁词柔化(2026-08-23):先替换,残留才拦(见 _soften_forbidden 注释)
        markdown_text, forbidden_notes = _soften_forbidden(markdown_text)
        validate_interpretation(markdown_text)
        if forbidden_notes:
            logger.warning("promo.forbidden_softened notes=%s", forbidden_notes)
        _prepare_chart_for_template(chart)

        logger.info(
            "ask.ok content_hash=%s question_len=%d",
            chart["content_hash"][:8], len(question),
        )
        return templates.TemplateResponse(
            "ask_result.html",
            {
                "request": request,
                "chart": chart,
                "content_hash_short": chart["content_hash"][:8],
                "question": question,
                "markdown_html": _render_markdown_to_html(markdown_text),
                "markdown_text": markdown_text,
                "ai_provider": used_provider,
                "ai_model": used_model,
                "forbidden_notes": forbidden_notes,
                "prefill": prefill,
            },
        )

    except BaziCalculationFailedError as e:
        logger.error("ask.engine_failed error=%s", e)
        return templates.TemplateResponse(
            "ask_result.html", _engine_error_ctx(request, e, ask_back_url), status_code=500,
        )
    except AIProviderError as e:
        logger.error("ask.ai_failed error=%s", e)
        return templates.TemplateResponse(
            "ask_result.html", _ai_error_ctx(request, e, ask_back_url), status_code=503,
        )
    except InterpretationForbiddenError as e:
        logger.warning("ask.forbidden_words_hit error=%s", e)
        return templates.TemplateResponse(
            "ask_result.html", _forbidden_error_ctx(request, e, ask_back_url), status_code=422,
        )


# ---------- 接单台(console,2026-10-25) ----------
# Reddit「每周一轮免费解读」的批量收单:粘贴评论 → 解析(确定性优先,
# LLM 兜底)→ 人工确认 flagged 项 → 批量跑 /ask 同款链路 → 出回帖文案。
# 边界拍板:自动化到「生成完、待发送」;发送与过目永远留人。
# 队列/解析/城市逻辑见 console_orders.py;本节只做路由与执行。

# 回帖脚手架(英文,Reddit 英文市场):占位 {username} / {result}
_CONSOLE_REPLY_TEMPLATE = """@{username} — here's your reading (free round):

{result}

---
This was generated with my app QiCompass — same engine, true solar time. I open a free round like this every week; if you don't want to wait, the app gives 3 free questions when you sign up (link in my profile)."""

_CONSOLE_EXTRACT_PROMPT = """Extract birth data from a social media comment for a BaZi (Chinese astrology) chart reading. Return ONLY a JSON object (no prose) with these keys, using null for anything not clearly stated — never guess:
- username: the commenter's handle if present (string|null)
- birth_date: "YYYY-MM-DD" (string|null)
- birth_time: "HH:MM" 24-hour format (string|null)
- gender: "male" or "female" (string|null)
- city: city of birth, English or Chinese name (string|null)
- question: what they want to know, one concise sentence in English (string|null)

Comment:
<<<
{comment}
>>>"""

_console_run_task: asyncio.Task | None = None
# 同步哨兵:console_run 的「任务在跑吗」检查与 create_task 之间隔着 await
# 让出点,双击可双开两个批次。event loop 单线程,本 flag 的置位先于任何
# await,窗口关闭;由 create_task 成功后的任务本体在 finally 释放,
# 未成功启动的路径由 console_run 自己释放。
_console_run_launching = False

# 单次收单块数上限:每块一次 LLM 兜底(60s 超时)顺序执行,粘贴过多
# 会让一次请求拖到分钟级,浏览器/代理先超时 → 操作者重粘 → 重复订单。
_MAX_INTAKE_BLOCKS = 30


async def _console_llm_extract(client: Any, block: str) -> dict[str, Any]:
    """LLM 兜底提取;输出必须是 JSON object,否则显式抛(调用方记 note 不中断)。"""
    raw = await client.interpret(
        _CONSOLE_EXTRACT_PROMPT.format(comment=block[:2000]),
        temperature=0, max_tokens=512, timeout=60,
    )
    payload = json.loads(_strip_code_fences(raw))
    if not isinstance(payload, dict):
        raise ValueError(f"LLM 提取返回非 JSON object:{type(payload).__name__}")
    return payload


def _merge_llm_extract(rec: dict[str, Any], payload: dict[str, Any],
                       notes: list[str]) -> None:
    """LLM 结果只填确定性阶段没拿到的字段(不覆盖),并做形状校验。

    补齐的字段在 note 留痕(「LLM 补齐:birth_time,city」)——LLM 兜底是
    设计内行为、不强制 review,但来源要在队列页可见,不静默。
    """
    filled: list[str] = []
    username = payload.get("username")
    if not rec.get("username") and isinstance(username, str) and username.strip():
        rec["username"] = username.strip()[:40]
    bd, err = normalize_date(payload.get("birth_date") if isinstance(payload.get("birth_date"), str) else None)
    if err:
        notes.append(f"LLM 日期被弃:{err}")
    if not rec.get("birth_date") and bd:
        rec["birth_date"] = bd
        filled.append("birth_date")
    bt, err = normalize_time(payload.get("birth_time") if isinstance(payload.get("birth_time"), str) else None)
    if err:
        notes.append(f"LLM 时刻被弃:{err}")
    if not rec.get("birth_time") and bt:
        rec["birth_time"] = bt
        filled.append("birth_time")
    gender = payload.get("gender")
    if not rec.get("gender") and gender in ("male", "female"):
        rec["gender"] = gender
        filled.append("gender")
    city = payload.get("city")
    if isinstance(city, str) and city.strip() and not rec.get("city"):
        rec["city"] = city.strip()[:80]  # 仅暂存名称,resolve_city 决定采用与否
        filled.append("city")
    question = payload.get("question")
    if not rec.get("question") and isinstance(question, str) and question.strip():
        rec["question"] = question.strip()[:300]
        filled.append("question")
    if filled:
        notes.append("LLM 补齐:" + ",".join(filled))


async def _resolve_city_into(rec: dict[str, Any], notes: list[str]) -> None:
    """把 rec['city'](名称)解析成 city_tz/longitude;解析不了转 note + review。

    resolve_city 对 cities.db(25 万行)做 LIKE 全表扫,是同步 CPU 活,
    与 /geo/search 同口径丢线程池,不阻塞 event loop。
    """
    name = rec.get("city")
    if not name or rec.get("city_tz"):
        return
    crec, candidates = await run_in_threadpool(resolve_city, name)
    if crec:
        rec.update(crec)
        return
    if candidates:
        notes.append(f"城市多候选:{';'.join(candidates[:3])}")
    else:
        notes.append(f"城市未命中库:{name}")
    rec["force_review"] = True


async def _requeue_stuck_running() -> int:
    """无批次任务在跑时,把残留 running 单降级回 ready(重启/崩溃自愈)。

    批次跑一半服务重启(--reload / 手动)→ 内存任务消失,DB 里 running 行
    永远不会被 runner 重选(只取 ready)。页面加载时发现「无任务却有
    running 单」→ 全部降级 ready + note 留痕,重开批次即可续跑。
    有任务在跑时不动(那些 running 是真在跑)。注意:判定只看本进程
    任务引用——同时起两个实例共享 console.db 时,另一实例的页面加载会
    把本实例在跑的单降级(重跑幂等无害,但会双烧 LLM,勿双开)。
    """
    rows = await run_in_threadpool(list_by_status, "running")
    for o in rows:
        note = o["note"] or ""
        mark = "批次中断重启,已降级重排"
        if mark not in note:
            note = (note + ";" + mark).strip(";")
        await run_in_threadpool(
            update_fields, o["id"],
            {"status": "ready", "note": note[:500]},
        )
        logger.warning("console.requeue_stuck_running id=%s", o["id"])
    return len(rows)


async def _console_run_queue(client: Any) -> None:
    """顺序跑全部 ready 单(/ask 同款链路)。单单失败落库不炸整批。

    SQLite 同步调用一律 run_in_threadpool(项目规则:不阻塞 event loop)。
    """
    try:
        for o in await run_in_threadpool(list_by_status, "ready"):
            # 条件抢单:批量启动后被操作者改成 review / 删除的单自然跳过
            # (不覆盖人工决定);抢单成功后重取行,用最新数据而非启动快照
            claimed = await run_in_threadpool(
                transition_status, o["id"], "ready", "running")
            if not claimed:
                logger.info("console.order_skipped id=%s(批量启动后状态已变)", o["id"])
                continue
            o = await run_in_threadpool(get_order, o["id"])
            if o is None:
                continue
            try:
                birth = _order_birth_datetime(o)
                chart = await run_in_threadpool(
                    BaziEngine().calculate,
                    birth=birth, gender=o["gender"],
                    longitude=float(o["longitude"]),
                    zi_hour_rule="zi_next_day",
                )
                context = build_bazi_context(
                    chart, birth, o["gender"], float(o["longitude"]),
                    city=o["city"] or None,
                )
                prompt = render_chart_qa_prompt(context, o["question"])
                text = await client.interpret(
                    prompt, temperature=0.6,
                    max_tokens=CHART_QA_MAX_OUTPUT_TOKENS,
                    timeout=CHART_QA_TIMEOUT_SECONDS,
                )
                text, notes = _soften_forbidden(text)
                if not text or not text.strip():
                    # validate_interpretation 只扫禁词不拦空串;空文本落
                    # done 会造成「已完成却无结果」的矛盾态,按失败处理
                    raise ValueError("AI 返回空文本")
                validate_interpretation(text)
                await run_in_threadpool(
                    set_status, o["id"], "done", result=text,
                    forbidden_notes=";".join(notes), error=None)
                logger.info("console.order_done id=%s", o["id"])
            except Exception as e:  # noqa: BLE001 —— 显式落库+日志,不静默
                logger.exception("console.order_failed id=%s", o["id"])
                await run_in_threadpool(
                    set_status, o["id"], "failed",
                    error=f"{type(e).__name__}: {e}")
    except Exception:
        # 批次级崩溃(如 DB 持续故障):日志留痕;状态由页面轮询暴露
        logger.exception("console.run_queue_crashed")
    finally:
        global _console_run_launching
        _console_run_launching = False


def _order_prefill(o: Any) -> dict[str, str]:
    """订单行 → /ask 预填(与 _ASK_PREFILL_KEYS 同字段口径)。

    tz_offset 只在有 city_tz 时携带:/ask 表单的 form.js 会按 city_tz 重算
    偏移(含 DST),携带是安全的;反之手动时区单(有 tz 无 city_tz)带
    tz_offset 进 /ask 会被 Asia/Shanghai 默认值静默重算覆盖(ask_form.html
    记载过的海外盘换时区坑),宁可不带。
    """
    out: dict[str, str] = {}
    for k in ("birth_date", "birth_time", "gender", "city", "city_tz"):
        if o[k]:
            out[k] = str(o[k])
    if o["longitude"] is not None:
        out["longitude"] = str(o["longitude"])
    if o["tz_offset"] is not None and o["city_tz"]:
        out["tz_offset"] = str(o["tz_offset"])
    return out


@app.get("/console", response_class=HTMLResponse)
async def console_page(request: Request):
    """接单台主页:队列 + 粘贴入口 + 运行按钮(模板 console.html)。

    顺带自愈:无批次任务在跑却存在 running 单(服务重启/崩溃残留)→
    降级回 ready,避免永久卡死(见 _requeue_stuck_running)。
    """
    running = _console_run_task is not None and not _console_run_task.done()
    if not running:
        await _requeue_stuck_running()
    orders = await run_in_threadpool(list_orders)
    counts = await run_in_threadpool(status_counts)
    return templates.TemplateResponse(
        "console.html",
        {
            "request": request,
            "orders": orders,
            "counts": counts,
            "running": running,
            "reply_template": _CONSOLE_REPLY_TEMPLATE,
        },
    )


@app.post("/console/intake")
async def console_intake(request: Request):
    """粘贴评论 → 逐块解析(确定性 → LLM 兜底 → 城市解析)→ 落库。

    防护:块数上限(_MAX_INTAKE_BLOCKS);与库内 raw_text 完全相同的
    重复块跳过(重复粘贴/浏览器重试不重复烧 LLM);cities.db 缺失属
    基础设施错误,显式中止收单不半批落库后静默。
    """
    form = await request.form()
    blob = (form.get("blob") or "").strip()
    blocks = await run_in_threadpool(split_blocks, blob)
    if not blocks:
        return RedirectResponse("/console?err=empty-blob", status_code=303)
    if len(blocks) > _MAX_INTAKE_BLOCKS:
        return RedirectResponse("/console?err=too-many", status_code=303)
    try:
        client, _, _ = _get_client_for_request(form)
    except ValueError as e:
        logger.warning("console.intake_ai_config_failed error=%s", e)
        return RedirectResponse("/console?err=ai-config", status_code=303)

    existing = {o["raw_text"] for o in await run_in_threadpool(list_orders)}
    skipped_dup = 0
    for block in blocks:
        if block in existing:
            skipped_dup += 1
            continue
        rec = await run_in_threadpool(deterministic_parse, block)
        notes = [rec["note"]] if rec["note"] else []
        needs_llm = bool(missing_critical(rec)) or not rec.get("username") \
            or not rec.get("city")
        if needs_llm:
            try:
                payload = await _console_llm_extract(client, block)
                _merge_llm_extract(rec, payload, notes)
            except Exception as e:  # noqa: BLE001 —— 记 note,保留确定性结果
                notes.append(f"LLM 兜底提取失败:{type(e).__name__}")
                logger.warning("console.llm_extract_failed error=%s", e)
        try:
            await _resolve_city_into(rec, notes)
        except FileNotFoundError as e:
            logger.error("console.intake_city_db_missing error=%s", e)
            return RedirectResponse("/console?err=city-db", status_code=303)
        rec["note"] = ";".join(n for n in notes if n)
        rec = await run_in_threadpool(finalize_record, rec)
        await run_in_threadpool(insert_order, rec)
        logger.info("console.intake user=%s status=%s note=%.120s",
                    rec.get("username") or "-", rec.get("status"),
                    rec.get("note") or "")
    if skipped_dup:
        logger.info("console.intake_dup_skipped n=%d", skipped_dup)
        return RedirectResponse("/console?err=dup", status_code=303)
    return RedirectResponse("/console", status_code=303)


@app.post("/console/update/{order_id}")
async def console_update(order_id: int, request: Request):
    """人工修正 flagged 单;提交即视为对歧义 note 的人工确认。

    running 单拒绝修改:批次 runner 持有旧行在跑,期间改出生字段会造成
    终态 done 的 result(旧数据生成)与新字段重排的盘面错配 —— 等批次
    结束再改(失败单/落 review 单随时可改)。
    """
    form = await request.form()
    o = await run_in_threadpool(get_order, order_id)
    if not o:
        return RedirectResponse("/console?err=not-found", status_code=303)
    if o["status"] == "running":
        return RedirectResponse("/console?err=is-running", status_code=303)
    rec = {
        "username": (form.get("username") or "").strip()[:40],
        "birth_date": (form.get("birth_date") or "").strip() or None,
        "birth_time": (form.get("birth_time") or "").strip() or None,
        "gender": form.get("gender") or None,
        "question": (form.get("question") or "").strip()[:300] or None,
        "note": o["note"] or "",
    }
    lng_raw = (form.get("longitude") or "").strip()
    tz_raw = (form.get("tz_offset") or "").strip()
    try:
        rec["longitude"] = float(lng_raw) if lng_raw else None
        rec["tz_offset"] = float(tz_raw) if tz_raw else None
    except ValueError as e:
        logger.warning("console.update_numeric_failed id=%s error=%s", order_id, e)
        return RedirectResponse("/console?err=numeric", status_code=303)
    for label, value, bound in (
            ("longitude", rec["longitude"], 180.0),
            ("tz_offset", rec["tz_offset"], 14.0)):
        # float() 收 nan/inf 不抛错;NaN 入库变 NULL 但内存判定仍非 None,
        # 会误判 ready。有限性 + 物理范围一起拦。
        if value is not None and (not math.isfinite(value) or abs(value) > bound):
            logger.warning("console.update_numeric_out_of_range id=%s %s=%r",
                           order_id, label, value)
            return RedirectResponse("/console?err=numeric", status_code=303)
    if rec["gender"] not in ("male", "female"):
        rec["gender"] = None
    # 城市名可能被改;有 city_tz 就信(操作者可用 /geo/search 自查),没有则解析
    rec["city"] = (form.get("city") or "").strip() or None
    rec["city_tz"] = (form.get("city_tz") or "").strip() or None
    if rec["city_tz"]:
        try:
            ZoneInfo(rec["city_tz"])
        except (ZoneInfoNotFoundError, ValueError) as e:
            # finalize_record 会拿它算 tz_offset,坏名字提前拦下,
            # 不让 ZoneInfoNotFoundError 裸奔成 500
            logger.warning("console.update_bad_tz id=%s tz=%s error=%s",
                           order_id, rec["city_tz"], e)
            return RedirectResponse("/console?err=bad-tz", status_code=303)
    notes = [rec["note"]] if rec["note"] else []
    await _resolve_city_into(rec, notes)
    rec["note"] = ";".join(n for n in notes if n)
    rec["force_review"] = False  # 人工提交 = 对历史 note 的确认
    rec = await run_in_threadpool(finalize_record, rec)
    written = await run_in_threadpool(
        update_fields_if_not_status, order_id,
        {
            "username": rec["username"], "status": rec["status"],
            "note": rec["note"], "birth_date": rec["birth_date"],
            "birth_time": rec["birth_time"], "gender": rec["gender"],
            "city": rec["city"], "city_tz": rec["city_tz"],
            "longitude": rec["longitude"], "tz_offset": rec["tz_offset"],
            "question": rec["question"], "error": None,
        },
        "running")
    if not written:
        # 入口检查之后、落库之前被 runner 抢单(毫秒级竞态)——条件写入兜底
        logger.warning("console.update_rejected_running id=%s", order_id)
        return RedirectResponse("/console?err=is-running", status_code=303)
    return RedirectResponse("/console", status_code=303)


@app.post("/console/delete/{order_id}")
async def console_delete(order_id: int):
    await run_in_threadpool(delete_order, order_id)
    return RedirectResponse("/console", status_code=303)


@app.post("/console/run")
async def console_run(request: Request):
    """启动批量生成(后台任务);已在跑/无 ready 单/配置坏 → 带 err 回跳。"""
    global _console_run_task, _console_run_launching
    if _console_run_task is not None and not _console_run_task.done():
        return RedirectResponse("/console?err=running", status_code=303)
    if _console_run_launching:
        return RedirectResponse("/console?err=running", status_code=303)
    _console_run_launching = True  # 同步占位,先于下方任何 await
    launched = False
    try:
        form = await request.form()
        try:
            client, _, _ = _get_client_for_request(form)
        except ValueError as e:
            logger.warning("console.run_ai_config_failed error=%s", e)
            return RedirectResponse("/console?err=ai-config", status_code=303)
        ready = await run_in_threadpool(list_by_status, "ready")
        if not ready:
            return RedirectResponse("/console?err=no-ready", status_code=303)
        _console_run_task = asyncio.create_task(_console_run_queue(client))
        launched = True
        return RedirectResponse("/console", status_code=303)
    finally:
        if not launched:
            # 未成功启动(ai-config/no-ready/异常):哨兵立即释放
            _console_run_launching = False


@app.get("/console/status.json")
async def console_status():
    """页面轮询:批次运行态 + 各状态计数。"""
    counts = await run_in_threadpool(status_counts)
    running = _console_run_task is not None and not _console_run_task.done()
    return {"running": running, "counts": counts}


@app.get("/console/order/{order_id}", response_class=HTMLResponse)
async def console_order(request: Request, order_id: int):
    """单结果页:复用 ask_result.html(含截图模式/PNG 导出)。

    引擎确定性 → 同输入重排同结果,故盘面按存档字段现算而不落盘 chart。
    """
    o = await run_in_threadpool(get_order, order_id)
    if not o or o["status"] != "done" or not o["result"]:
        return RedirectResponse("/console?err=not-ready", status_code=303)
    try:
        birth = _order_birth_datetime(o)
        chart = await run_in_threadpool(
            BaziEngine().calculate,
            birth=birth, gender=o["gender"],
            longitude=float(o["longitude"]),
            zi_hour_rule="zi_next_day",
        )
    except (ValueError, BaziCalculationFailedError) as e:
        logger.error("console.order_page_chart_failed id=%s error=%s", order_id, e)
        return RedirectResponse("/console?err=chart", status_code=303)
    _prepare_chart_for_template(chart)
    notes = [n for n in (o["forbidden_notes"] or "").split(";") if n]
    return templates.TemplateResponse(
        "ask_result.html",
        {
            "request": request,
            "chart": chart,
            "content_hash_short": chart["content_hash"][:8],
            "question": o["question"],
            "markdown_html": _render_markdown_to_html(o["result"]),
            "markdown_text": o["result"],
            "ai_provider": "console",
            "ai_model": "batch",
            "forbidden_notes": notes,
            "prefill": _order_prefill(o),
        },
    )


# ---------- v1 prompt 系统(M0-M7 链式,2026-08-13 加) ----------


@app.get("/bazi-v1", response_class=HTMLResponse)
async def bazi_v1_form(request: Request):
    """v1 链输入表单(bazi 出生信息 + M4/M5 用户输入)。"""
    return templates.TemplateResponse(
        "bazi_v1_form.html",
        {"request": request},
    )


@app.post("/bazi-v1", response_class=HTMLResponse)
async def bazi_v1_handler(request: Request):
    """v1 链主流程:出生信息 → BaziEngine → run_v1_chain(M0-M7)→ 8 module 结果。

    注意:全链 4-7 分钟(8 个 LLM 调用串行),浏览器会一直 loading。
    """
    form = await request.form()
    try:
        birth, gender, longitude, tz_name = _parse_birth_from_form(form)
        city = form.get("city") or None
        user_input = V1UserInput(
            m4_age=(form.get("m4_age") or "").strip(),
            m4_current_concern=(form.get("m4_current_concern") or "").strip(),
            m5_assets_summary=(form.get("m5_assets_summary") or "").strip(),
            m5_preference=(form.get("m5_preference") or "").strip(),
        )
    except (ValueError, TypeError) as e:
        logger.warning("bazi_v1.form_parse_failed error=%s", e)
        return templates.TemplateResponse(
            "bazi_v1_result.html",
            _form_error_ctx(request, e, "/bazi-v1"),
            status_code=400,
        )

    try:
        # ① engine 排盘
        engine = BaziEngine()
        chart = await run_in_threadpool(
            engine.calculate,
            birth=birth,
            gender=gender,
            longitude=longitude,
            zi_hour_rule="zi_next_day",
            birth_timezone=tz_name,
        )

        # ② 选 AI client(网页填 key 优先,fallback env)
        client, used_provider, used_model = _get_client_for_request(form)

        # ③ 跑 v1 链(8 个 module 串行,~4-7 分钟)
        logger.info(
            "bazi_v1.start content_hash=%s provider=%s model=%s",
            chart["content_hash"][:8], used_provider, used_model,
        )
        statuses = await run_v1_chain(
            client=client,
            chart=chart,
            user_input=user_input,
        )

        # ④ 给 chart 加派生字段(模板展示命盘概览)
        _prepare_chart_for_template(chart)

        ok_count = sum(1 for s in statuses if s["ok"])
        logger.info(
            "bazi_v1.ok content_hash=%s modules_ok=%s/8",
            chart["content_hash"][:8], ok_count,
        )

        return templates.TemplateResponse(
            "bazi_v1_result.html",
            {
                "request": request,
                "chart": chart,
                "gender": gender,
                "statuses": statuses,
                "module_meta": V1_MODULE_META,
                "ai_provider": used_provider,
                "ai_model": used_model,
                "ok_count": ok_count,
                "total_count": len(statuses),
                "user_input": {
                    "m4_age": user_input.m4_age,
                    "m4_current_concern": user_input.m4_current_concern,
                    "m5_assets_summary": user_input.m5_assets_summary,
                    "m5_preference": user_input.m5_preference,
                },
            },
        )

    except BaziCalculationFailedError as e:
        logger.error("bazi_v1.engine_failed error=%s", e)
        return templates.TemplateResponse(
            "bazi_v1_result.html",
            _engine_error_ctx(request, e, "/bazi-v1"),
            status_code=500,
        )
    except AIProviderError as e:
        logger.error("bazi_v1.ai_failed error=%s", e)
        return templates.TemplateResponse(
            "bazi_v1_result.html",
            _ai_error_ctx(request, e, "/bazi-v1"),
            status_code=503,
        )
    except InterpretationForbiddenError as e:
        logger.warning("bazi_v1.forbidden_words_hit error=%s", e)
        return templates.TemplateResponse(
            "bazi_v1_result.html",
            _forbidden_error_ctx(request, e, "/bazi-v1"),
            status_code=422,
        )

