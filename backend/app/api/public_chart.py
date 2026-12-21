"""POST /api/public/chart —— 官网免费排盘器的公开端点(TASK-45.1;规格 docs/官网实现-slices/S09)。

与 POST /api/bazi/calculate **同盘**:两条路由都经 context_assembler.compute_chart(单一实现:
钟面 → 绝对时刻 → BaziEngine.calculate,强制 setSect(1),大运跳过 index=0)。这里不复制任何
排盘逻辑,只做三件事:

1. 裁剪响应(models/public_chart.py 的白名单):不返回 content_hash / utc_offset_seconds /
   任何 prompt 字段,App 专用字段也不透出;引擎失败时错误体里同样不带 content_hash。
2. 日志不含出生信息(官网对访客的承诺是「不保存、不写日志」):本模块只记 request_id /
   hour_known / 耗时 / 错误码 / 异常类型与帧,不记出生日期、时间、经纬度、城市、时区;
   失败时不记异常消息和 traceback 文本(lunar_python 的异常消息可能回显日期,pydantic 的
   校验错误文本带 input_value)——所以任何异常都在这里收口,不让它落到全局兜底 handler 的
   `logging.exception`;引擎里带 content_hash 的审计日志对公开请求关闭(content_hash 是出生
   信息的无密钥 sha256,拿到日志即可枚举反推)。422 路径由 _PublicRoute 记一条只含字段名 +
   错误类型的 warning——响应仍由 main.py 的全局 422 handler 生成。
3. 限流走独立桶(rate_limit_public,按 IP),不挤占 App 排盘额度;不鉴权,永不 401。

跨域(CORS)在 main.py 的 PublicApiCorsMiddleware,只对 /api/public/ 前缀生效。
"""

from __future__ import annotations

import logging
import time
import traceback
import uuid

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.routing import APIRoute
from pydantic_core import PydanticSerializationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from ..context_assembler import compute_chart
from ..errors import BaziCalculationFailedError, BaziError
from ..models.public_chart import PublicChartRequest, PublicChartResponse
from .rate_limit import rate_limit_public

logger = logging.getLogger(__name__)


def _frames_only(exc: BaseException) -> str:
    """异常链的帧信息(文件 / 行号 / 源码行)与各层异常类型名,**不含任何异常消息**。

    异常消息可能回显入参(引擎把 lunar_python 的原话拼进 BaziCalculationFailedError 的
    message;pydantic 的 ValidationError 文本带 input_value=...),所以公开端点的失败日志
    只留帧与类型——足够定位到代码行;复现细节在本机用同一请求体重跑 App 端点即可拿到。
    """
    lines: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        lines.append(f"\n{type(current).__module__}.{type(current).__qualname__}\n")
        lines.extend(traceback.format_tb(current.__traceback__))
        current = (current.__cause__ if current.__cause__ is not None
                   else None if current.__suppress_context__ else current.__context__)
    return "".join(lines)


def _log_failure(request_id: str | None, exc: BaseException, start: float,
                 *, code: str) -> None:
    """失败日志只记 request_id / 错误码 / 耗时 / 异常类型与帧——不记异常消息(见 _frames_only)。"""
    logger.error(
        "public.chart.failed request_id=%s code=%s elapsed_ms=%.1f frames=%s",
        request_id, code, (time.perf_counter() - start) * 1000, _frames_only(exc))


def _invalid_fields(exc: RequestValidationError) -> list[str]:
    """出错的字段路径 + 错误类型(如 "body.longitude: less_than_equal")。

    只取 loc 与 type:msg 会回显入参(「收到 15 秒」「收到 'Mars/Olympus'」),input 更是原值。
    """
    return [
        f"{'.'.join(str(part) for part in err.get('loc', ()))}: {err.get('type', '')}"
        for err in exc.errors()
    ]


class _PublicRoute(APIRoute):
    """公开排盘路由:在路由函数之外的两条校验路径上守住「日志不含出生信息」。

    - 请求体校验失败(422):记一条**不含入参值**的 warning 再原样上抛,响应仍由 main.py 的全局
      RequestValidationError handler 生成(单一实现,不在这里重拼)。没有这条日志,官网改版
      发错字段时服务器上查不到任何痕迹。
    - 响应序列化失败(FastAPI 在路由返回后按 response_model 序列化:字段序列化器抛错时是
      PydanticSerializationError,值不符 response_model 时是 ResponseValidationError):路由函数里的
      except 管不到这一步;放任它上抛会落到全局兜底 handler 的 `logging.exception`——那条日志的
      异常文本可能带 pydantic 的 input,即整份响应(含 true_solar_time)。所以这里转成脱敏的 500
      (经 bazi_error_handler,带 CORS 头),只记帧。
    """

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def validated_handler(request: Request) -> Response:
            start = time.perf_counter()
            request_id = getattr(request.state, "request_id", None)
            try:
                return await original_handler(request)
            except RequestValidationError as exc:
                logger.warning(
                    "public.chart.invalid request_id=%s fields=%s",
                    request_id, _invalid_fields(exc))
                raise
            except (ResponseValidationError, PydanticSerializationError) as exc:
                failure = BaziCalculationFailedError("公开排盘响应序列化失败(内部错误,按 request_id 查服务端日志)")
                _log_failure(request_id, exc, start, code=failure.code)
                raise failure from None

        return validated_handler


router = APIRouter(route_class=_PublicRoute)


@router.post("/api/public/chart", response_model=PublicChartResponse,
             dependencies=[rate_limit_public])  # TASK-45.1 独立桶限流(按 IP,不鉴权)
async def public_chart(req: PublicChartRequest, request: Request) -> PublicChartResponse:
    """官网排盘:与 App 同盘,响应裁剪,不签 token、不调 LLM、不写库。"""
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    start = time.perf_counter()

    try:
        # 同步 CPU-bound → 线程池;audit_log=False:公开请求不让引擎记带 content_hash 的审计日志
        result = await run_in_threadpool(compute_chart, req, audit_log=False)
        response = PublicChartResponse.from_engine_result(result)
    except BaziError as e:
        # 引擎的 BaziCalculationFailedError 自带 content_hash:公开端点连错误体里也不透出
        e.content_hash = None
        _log_failure(request_id, e, start, code=e.code)
        raise
    except Exception as e:
        # 其余一切异常(响应组装失败 = 响应模型与引擎输出不符的 ValidationError / KeyError,以及
        # 引擎 try 块之外冒出来的任何 bug):不放它落到 main.py 的全局兜底 handler——那里会
        # `logging.exception` 把异常消息 + traceback 原样写进日志,而 pydantic 的 ValidationError
        # 文本带 input_value(整份引擎结果,含出生时间)。这里只记帧与类型,对外统一 500
        failure = BaziCalculationFailedError("公开排盘失败(内部错误,按 request_id 查服务端日志)")
        _log_failure(request_id, e, start, code=failure.code)
        raise failure from None

    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "public.chart.ok request_id=%s hour_known=%s dst_flags=%s elapsed_ms=%.1f",
        request_id, req.hour_known, sorted(result.get("dst_flags") or []), elapsed_ms,
    )
    return response
