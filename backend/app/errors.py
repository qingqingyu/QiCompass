"""自定义异常类(错误显式传播:不静默吞,向上抛)。"""


class BaziError(Exception):
    """八字排盘基础异常。"""

    code = "BAZI_ERROR"
    http_status = 500

    def __init__(self, message: str, *, request_id: str | None = None,
                 content_hash: str | None = None,
                 headers: dict[str, str] | None = None):
        super().__init__(message)
        self.message = message
        self.request_id = request_id
        self.content_hash = content_hash
        # 随错误响应一并下发的 HTTP 头(如限流的 Retry-After);None = 不加
        self.headers = headers


class InvalidInputError(BaziError):
    """输入参数非法(语义层面的,Pydantic 已覆盖格式校验)。

    S02 后城市查表(CITY_NOT_FOUND)已随 city_longitude.py 删除:
    非法时区名 / 越界经纬度由 Pydantic validator 直接 422。
    """

    code = "INVALID_INPUT"
    http_status = 422


class BirthHashMismatchError(InvalidInputError):
    """出生信息重算出的 hash 与请求声明的 content_hash 不符(D4 B1「hash 即绑定」)。

    独立错误码(2026-12-05 拍板):同一请求重试必再失败,客户端须走「重新排盘」出口,
    不能当通用失败给重试按钮。常见成因:服务端时区库 / 引擎规则演化后,老存档的出生
    信息重算出不同的 hash。
    """

    code = "BIRTH_HASH_MISMATCH"
    http_status = 422


class BaziCalculationFailedError(BaziError):
    """lunar_python 内部异常。不吞,向上抛,带原始 traceback。"""

    code = "BAZI_CALCULATION_FAILED"
    http_status = 500


class AIProviderError(BaziError):
    """AI provider 调用失败(超时/限流/5xx/空内容/key 未配置)。

    错误显式传播:不吞、不重试、不自动 fallback,失败即报错。

    reason(2026-10-09 监控):机器可读失败分型,client 层(anthropic/
    openai)全 raise 点标注,供 MeteredAIClient 落计数表——对外契约不变
    (仍是同一 code/message/http_status,iOS 零感知;不进响应负载,只进
    日志与 metrics)。取值:
    - no_api_key:key 未配置(调用即失败,零网络往返)
    - timeout / rate_limit / auth / http_error / network:HTTP 层
    - bad_response:响应形状非法(非 JSON / 空 content / 无 text 等)
    - truncated:stop_reason=max_tokens / finish_reason=length 截断
    - content_filter:OpenAI 内容过滤拒绝(anthropic 无此分型)
    - unexpected:client 未包到的异常(MeteredAIClient 兜底计数)
    - unknown:默认值(interpret.py 的契约/保真等 pipeline 失败不参与
      provider 可用性统计,不细分)

    provider_status(2026-12-20 部署自检):供应商那头的 HTTP 状态码。两个文本 AI
    client(anthropic_client / openai_client)里只要上游回了响应就填:非 2xx 走
    HTTPStatusError 分支(401 / 429 / 404 / 5xx,以及没被跟随的 3xx 重定向——httpx
    的 raise_for_status 对一切非 2xx 都抛),「2xx 但回复不完整 / 形状不符」
    (truncated / bad_response / content_filter)也带(恒为 2xx);超时 / 网络类
    (没拿到响应)为 None。其他 raise 点(image_client、daily_ask / interpret 的
    契约与 pipeline 校验)不填,同样是 None——所以「不带 ≠ 出错前没拿到响应」只对
    两个文本 client 成立。与类属性 `http_status`(= 本错误对客户端的 503)不是
    一回事。只供 `app/ai_selfcheck.py` 按「对方回了什么」给人话排查提示:3xx 单独
    提示「接口地址被重定向」,「回复不完整」必须同时是 2xx 才算通过;同 reason
    一样不进响应负载。
    """

    code = "AI_PROVIDER_ERROR"
    http_status = 503

    def __init__(self, message: str, *, request_id: str | None = None,
                 content_hash: str | None = None,
                 reason: str = "unknown",
                 provider_status: int | None = None):
        super().__init__(message, request_id=request_id,
                         content_hash=content_hash)
        self.reason = reason
        self.provider_status = provider_status


class InterpretationCacheError(BaziError):
    """后端 SQLite 缓存层异常。

    错误显式传播:读失败不降级为 provider 调用,写失败不返回"成功但没缓存",
    让用户看到失败重试,不静默掩盖缓存层故障。
    """

    code = "INTERPRETATION_CACHE_ERROR"
    http_status = 500


class InterpretationForbiddenError(BaziError):
    """AI 解读包含禁词,被后端拦截(US-COMP-04)。

    错误显式传播:不替换文本,不返回原文,直接抛错让客户端进入 error 态。
    客户端保留二次扫描作防御性兜底,但后端是最终防线(客户端可被绕过)。
    """

    code = "INTERPRETATION_FORBIDDEN"
    http_status = 422


class StaleSourceError(BaziError):
    """翻译端点(/api/interpret/translate)原文不可用(D10.1 + 防伪收口)。

    409 两种触发,客户端处理一致(走正常 /api/interpret 重新生成,不重试翻译):
    - source_prompt_version ≠ 当前 PROMPT_VERSIONS[module]:原文来自旧
      prompt,本来就该按新版本重新生成(而非翻译)
    - 服务端原文防伪:原文在后端缓存不可核验(清库/换环境/伪造文本)——
      译文落跨用户共享键,未经后端生成过的文本不予翻译
    """

    code = "STALE_SOURCE"
    http_status = 409


# ---------- Entitlement(M2 后端付费系统)----------


class EntitlementError(BaziError):
    """Entitlement 相关通用错误(如交易已退款/撤销无法激活)。

    错误显式传播:不静默放行,不返回 entitled=True 掩盖失败。
    """

    code = "ENTITLEMENT_ERROR"
    http_status = 403


class EntitlementNotFoundError(BaziError):
    """付费 module 调用但未找到有效 entitlement(越狱保护核心防线)。

    403 而非 404:语义是"知道你是谁但没权限",不是"资源不存在"。
    越狱设备绕过 iOS UI 直调 /api/interpret bazi_deep_paid → 此处拦下。
    """

    code = "ENTITLEMENT_NOT_FOUND"
    http_status = 403


class RebindConflictError(BaziError):
    """权益改绑整批未写入(TASK-32.4 / D1 补充):有一项不可转。

    409 而不是 403:改绑是批量、全有或全无,响应体只有 code / message / request_id
    (bazi_error_handler 统一格式,**不带**逐项状态);客户端收到后重新 dry_run 刷新确认框
    (逐项状态只在 200 响应里给,含 dry_run=true 的不可转项)。
    「交易不存在或不属于本人」也归到这里——不比 dry_run 多暴露「交易存不存在」,
    也避免 iOS 把它当成兑换失败的 403 处理。
    """

    code = "REBIND_CONFLICT"
    http_status = 409


class AppleVerificationError(BaziError):
    """Apple App Store Server API 验证失败(网络/签名无效/transaction 不存在)。

    502 Bad Gateway:上游(Apple)故障,与 AIProviderError(503)语义对齐。
    不静默放行:Apple 说不行就是不行,不允许写 entitlement 表。
    """

    code = "APPLE_VERIFICATION_ERROR"
    http_status = 502


# ---------- 每日运势插画(2026-08-30「一幅图」)----------


class DailyImageLimitError(BaziError):
    """当日全局生图量达 DAILY_IMAGE_LIMIT 上限(成本护栏)。

    429 显式拒绝,不静默降级(不偷偷回旧图/不偷偷跳过生成)——
    上限是运营闸门,触发即该被看见。
    """

    code = "DAILY_IMAGE_LIMIT"
    http_status = 429


class AskCreditsRequiredError(BaziError):
    """问事次数耗尽(试用 3 次 + 钱包余额皆空;铸造被 DC/限铸拦同理)。

    402 + ASK_CREDITS_REQUIRED:iOS 据此弹次数包 paywall(S4c 契约)。
    三种触发共用一个 code(iOS 只需一个分支):
    - 试用+钱包余额为 0(正常商业路径)
    - 新身份被 DeviceCheck 拦(同设备已铸过)/ IP 限铸拦(出口已被铸满)
      ——购买次数包不铸造新身份,买后即解锁,402 仍是对的出口
    """

    code = "ASK_CREDITS_REQUIRED"
    http_status = 402


class QuotaExceededError(BaziError):
    """解读生成的每日服务端上限触发(2026-10-07 匿名滥用收口)。

    计数口径:真烧 LLM 的生成(缓存命中不计);bucket = 登录 user_id,
    匿名按 IP;免费/付费分档(2026-10-08 第十四轮拍板:付费不再豁免,
    独立 paid: 前缀分桶)。免费上限 QICOMPASS_FREE_DAILY_LIMIT(默认
    150:CGNAT 共享 IPv4 出口下 30/日是全出口共享,正常用户互相挤兑;
    脚本可换 IP 绕过,上限主要约束共享出口成本面);付费上限
    QICOMPASS_PAID_DAILY_LIMIT(默认 500,拦 M4/M5 换输入无限烧 LLM 的
    脚本滥用;2026-10-08 十六轮拍板 100 → 500——匿名付费按 IP 分桶,
    CGNAT 共享出口下 100 会让正常付费群体互相挤兑触顶)。
    """

    code = "QUOTA_EXCEEDED"
    http_status = 429


class RateLimitedError(BaziError):
    """应用内令牌桶限流触发(D4 拍板,TASK-32.6)。

    与 QuotaExceededError 同为 429 但错误码不同:每日额度是「今天用完了」(iOS 映射到
    达限态,等 UTC 零点);限流是「这一会儿太快了」,客户端应当作「稍后再试」并自动重试,
    不当终态。Retry-After 头与 retry_after_seconds 都是「建议至少等多少秒」(向上取整)。
    """

    code = "RATE_LIMITED"
    http_status = 429

    def __init__(self, message: str, *, retry_after_seconds: int,
                 request_id: str | None = None, content_hash: str | None = None):
        if not isinstance(retry_after_seconds, int) or retry_after_seconds < 1:
            # 只收整数:调用方先向上取整(require_rate_limit 的 math.ceil);传小数进来
            # 再 int() 会把等待时间悄悄截短
            raise ValueError(
                f"retry_after_seconds 必须是 ≥ 1 的整数(收到 {retry_after_seconds!r})")
        self.retry_after_seconds = retry_after_seconds
        super().__init__(
            message, request_id=request_id, content_hash=content_hash,
            headers={"Retry-After": str(self.retry_after_seconds)})
