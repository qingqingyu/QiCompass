"""context_token:context 与 content_hash 绑定的签发-验签。

威胁模型(P0,已 PoC 实证):
/api/interpret 的权限检查只认 (content_hash, module, user_local_id),而渲染
prompt 的 context 完全由客户端提交、从不与 content_hash 对账——买一次盘 H
即可给任意其他命盘生成付费内容(3 张不同盘 context 全部 200 且真烧 LLM);
翻译端点同理可把「伪造原文」固化进受害者的目标语言共享缓存键。

修复思路(用户拍板:HMAC token 锁核心字段 + 付费免费一刀切):
- 排盘端点(/api/bazi/calculate)对每个命盘签发自包含签名 token,claims 绑定
  「盘身份核心字段」(四柱/藏干/纳音/喜忌/日主强度/大运等纯透传值);
- interpret/translate 一刀切强制验签(免费模块同样验,否则翻译投毒关不死);
- 合盘/每日端点的 chart_payload 客户端自持、与 hash 无法对证 → 请求须携带
  各盘的 per-chart token(payload 族),服务端验证 token↔hash↔payload 三方
  一致后再签发合盘/每日 token,杜绝「拿假 payload 换合法签发」的循环信任。

绑定字段子集原则(「少而稳」):
- 只锁服务端在签发时能独立复现的字段(引擎输出透传 + 确定性格式化镜像);
- 排除设备/用户/语言相关字段:true_solar_time(设备时区格式化)、city/place、
  gender(展示转换)、name_a/name_b(用户输入且随语言本地化——
  PromptContextBuilder+Compatibility.swift selfReferenceYou)、birth 展示串、
  synced_fortune_table(内嵌两人称呼)、v1 链式字段(M1-M7 上游 LLM 输出)、
  daily 的 date(设备日历)。未锁字段的注入面由 validate_context 长度上限兜底。

token 格式(自包含 claims,服务端签发、无需查库):
    v1.<base64url(canonical_json(claims))>.<hmac_sha256_hex>
- secret 从 JWT_SECRET_KEY 派生(HMAC 域分隔,无新增必填 env;两秘密同源
  落地半径,轮换 JWT_SECRET_KEY 即同时轮换本 token——老 token 全失效,
  客户端重排盘即可重取,无孤儿化)。
- canonical_json = json.dumps(sort_keys, ensure_ascii=False, separators=(",",":"))

语言维度:context 在 wire 上不随语言本地化(术语是 lunar_python 的中文值,
外加少量 iOS 侧派生的英文 key,如 daily 的 day_master_element="metal";术语
转换由后端 translate_context 做,见 api/interpret/prompt_prep.py _prepare_prompt_and_key),
绑定字段不含随语言本地化项,故 token 与语言无关、三语请求共用。

本文件只做签发 / 验签;claims 字段的格式化镜像(与 iOS 逐字节对齐)单一实现在
context_assembler.py。D4 B1(2026-12-03 拍板)落地 S4 拆旧路径后本模块整体删除。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
from typing import Any

from .config import JWT_SECRET_KEY
from .errors import ContextTokenInvalidError, ContextTokenRequiredError
from .context_assembler import build_v1_chart, payload_fields
from .module_registry import MODULES

logger = logging.getLogger(__name__)

_TOKEN_VERSION = "v1"
def _secret() -> bytes:
    """token 签名密钥:从 JWT_SECRET_KEY 做 HMAC 域分隔派生。"""
    return hmac.new(
        JWT_SECRET_KEY.encode("utf-8"),
        b"qicompass-context-token-v1",
        hashlib.sha256,
    ).digest()


def _canon(obj: Any) -> str:
    """canonical JSON(两端逐字节一致性的唯一裁判)。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def issue_token(*, content_hash: str, family: str, fields: dict) -> str:
    """签发自包含 token(仅服务端签发端点调用;测试辅助另见 tests fixtures)。"""
    claims = {"fam": family, "hash": content_hash, "fields": fields}
    body = base64.urlsafe_b64encode(
        _canon(claims).encode("utf-8")).decode("ascii")
    sig = hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{_TOKEN_VERSION}.{body}.{sig}"


def verify_token(
    token: str | None, *, content_hash: str, family: str,
) -> dict:
    """验签并返回 claims。

    Raises:
        ContextTokenRequiredError: 未携带 token(403)
        ContextTokenInvalidError: 格式/签名/hash/族不匹配(403)
    """
    if not token or not token.strip():
        raise ContextTokenRequiredError(
            f"module 需要 context_token(排盘端点签发;family={family})",
            content_hash=content_hash)
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != _TOKEN_VERSION:
        raise ContextTokenInvalidError(
            "context_token 格式非法(期望 v1.<body>.<sig>)",
            content_hash=content_hash)
    _, body, sig = parts
    # body/sig 必须是 ASCII(base64url body + hex sig):非 ASCII 会让 body.encode("ascii")
    # 抛 UnicodeEncodeError、compare_digest 遇非 ASCII str 抛 TypeError——畸形 token
    # 不得打出 500,一律收口 403。
    try:
        body_bytes = body.encode("ascii")
        sig_bytes = sig.encode("ascii")
    except UnicodeEncodeError as e:
        raise ContextTokenInvalidError(
            "context_token 含非 ASCII 字符(期望 base64url body + hex sig)",
            content_hash=content_hash) from e
    expected = hmac.new(_secret(), body_bytes, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig_bytes, expected.encode("ascii")):
        raise ContextTokenInvalidError(
            "context_token 签名不匹配(伪造或 secret 已轮换,请重新排盘获取)",
            content_hash=content_hash)
    try:
        padded = body + "=" * (-len(body) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ContextTokenInvalidError(
            f"context_token claims 解码失败:{e}", content_hash=content_hash
        ) from e
    if not isinstance(claims, dict):
        raise ContextTokenInvalidError(
            "context_token claims 顶层非对象", content_hash=content_hash)
    if claims.get("fam") != family:
        raise ContextTokenInvalidError(
            f"context_token 族不匹配(期望 {family},实为 {claims.get('fam')!r})",
            content_hash=content_hash)
    if claims.get("hash") != content_hash:
        raise ContextTokenInvalidError(
            "context_token 与请求 content_hash 不符(token 属于其他命盘)",
            content_hash=content_hash)
    return claims


# ---------- 族定义:module → 验签族 ----------

# m7_manual 无 chart 字段(基于 M1-M6 结论),退化为「签名 + hash + 族」校验
# (仍要求攻击者取得该盘的合法签发;其 prompt 注入面由长度上限兜底)。
# 族归属取自注册表 family(daily_ask 复用 daily 族:上下文=命盘+今日,正是 daily
# 族绑的两维,MONETIZATION.md §问事窗拍板);family 为空的模块(插画 / translate)不签发 token。
_MODULE_FAMILY: dict[str, str] = {m.name: m.family for m in MODULES if m.family}


def verify_payload_against_chart(
    token: str | None, *, chart_hash: str, chart_payload,
) -> dict:
    """合盘/每日端点入口:验证 per-chart token 与请求 payload 一致。

    Args:
        token: 客户端从排盘响应存档的 payload 族 token
        chart_hash: 请求引用的 content_hash(person_a_hash / chart_hash)
        chart_payload: ChartPayload(合盘)或 DailyFortuneRequest.chart_payload

    Returns:
        验签通过的 claims["fields"](含 element_balance,供下游合盘/每日
        token 派生)

    Raises:
        ContextTokenRequiredError / ContextTokenInvalidError
    """
    claims = verify_token(token, content_hash=chart_hash, family="payload")
    expected = claims["fields"]
    actual = {
        "day_master": chart_payload.day_master,
        "day_master_element": chart_payload.day_master_element,
        "day_master_strength": chart_payload.day_master_strength,
        "favorable_elements": list(chart_payload.favorable_elements),
        "unfavorable_elements": list(chart_payload.unfavorable_elements),
        "four_pillars": {
            pos: {"gan": p.gan, "zhi": p.zhi}
            for pos, p in chart_payload.four_pillars.items()
        },
    }
    for key, value in actual.items():
        if _canon(expected.get(key)) != _canon(value):
            raise ContextTokenInvalidError(
                f"chart_payload 与 context_token 不符(字段 {key};"
                f"token 属于该 hash 的真实排盘,payload 被篡改或错盘)",
                content_hash=chart_hash)
    return expected


# ---------- compat 族:合盘 context 核心字段 ----------

_COMPAT_BIND_FIELDS: tuple[str, ...] = (
    "context_label",
    "day_master_a", "day_master_strength_a", "favorable_a",
    "year_a", "month_a", "day_a", "hour_a", "element_balance_a",
    "day_master_b", "day_master_strength_b", "favorable_b",
    "year_b", "month_b", "day_b", "hour_b", "element_balance_b",
    "five_elements_assessment", "day_master_relation",
    "zodiac_match", "branch_harmony",
)


# ---------- daily 族:每日运势 context 核心字段 ----------

_DAILY_BIND_FIELDS: tuple[str, ...] = (
    "day_master", "day_master_element", "day_master_strength",
    "favorable_elements", "unfavorable_elements",
    "day_pillar", "day_stem", "day_stem_element",
    "day_branch", "day_branch_element", "day_relation", "day_chong",
    "lunar_date", "huangli_yi", "huangli_ji",
    "hour_pillars_with_relations",
)
# claims 内附加维度(不在 context 里,单独比对)
_DAILY_CLAIM_EXTRA = ("target_date",)


# ---------- interpret/translate 端点验签入口 ----------

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict:
    """json.loads 的 object_pairs_hook:对象内同名键重复即抛错。

    json.loads 默认保留重复键的**最后一个**值,而渲染层用原始字符串——
    「{"current_luck":"注入指令",…真实命盘(含 current_luck)…}」解析值与
    token 镜像完全相等 → 验签通过,但注入文本原样进 zh prompt(落注入
    prompt_hash 键);translate 目标侧 loads+dumps 重序列化又把重复键折叠
    → 毒译文落**干净共享键**(M0 精确核验 / 链走查同时被绕过)。拒绝重复键,
    让「验签解析到的」与「渲染的」内容恒一致。
    """
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"对象含重复键 {key!r}")
        out[key] = value
    return out


def verify_interpret_context(
    token: str | None, *, module: str, content_hash: str, context: dict,
    target_date_iso: str | None = None,
) -> None:
    """interpret/translate 一刀切验签(P0 收口主闸,免费+付费)。

    Raises:
        ContextTokenRequiredError / ContextTokenInvalidError
    """
    family = _MODULE_FAMILY[module]
    claims = verify_token(token, content_hash=content_hash, family=family)
    expected = claims.get("fields")
    if not isinstance(expected, dict):
        raise ContextTokenInvalidError(
            "context_token claims 缺 fields", content_hash=content_hash)

    if family == "v1":
        if module == "m7_manual":
            return  # 无 chart 字段,签名+hash+族校验即全部可验证项
        chart = context.get("chart")
        if not isinstance(chart, str):
            raise ContextTokenInvalidError(
                "v1 模块 context.chart 缺失或非字符串(无法与 token 比对)",
                content_hash=content_hash)
        try:
            parsed = json.loads(chart, object_pairs_hook=_reject_duplicate_keys)
        except json.JSONDecodeError as e:
            raise ContextTokenInvalidError(
                f"context.chart 非合法 JSON,无法验签:{e}",
                content_hash=content_hash) from e
        except (ValueError, RecursionError) as e:
            # ValueError:重复键(见 _reject_duplicate_keys——验签解析值与
            # 渲染原文的内容分叉 = 注入通道,一律拒绝);RecursionError:深
            # 嵌套负载,对齐 canonicalize_v1_chain_fields 的「不可解析同款
            # 处理」先例,不让滥用负载打出 500。
            raise ContextTokenInvalidError(
                f"context.chart 无法安全验签:{e}",
                content_hash=content_hash) from e
        if _canon(parsed) != _canon(expected.get("chart")):
            raise ContextTokenInvalidError(
                "context.chart 与 token 不符(chart 被篡改或属于其他命盘)",
                content_hash=content_hash)
        return

    bind = (
        _COMPAT_BIND_FIELDS if family == "compat"
        else _DAILY_BIND_FIELDS
    )
    extracted = {name: context.get(name) for name in bind}
    if _canon(extracted) != _canon({k: expected.get(k) for k in bind}):
        raise ContextTokenInvalidError(
            f"context 核心字段与 token 不符(family={family};"
            f"盘身被篡改或 token 属于其他命盘)",
            content_hash=content_hash)
    if family == "daily":
        if expected.get("target_date") != target_date_iso:
            raise ContextTokenInvalidError(
                f"daily token 日期不符(token={expected.get('target_date')!r}"
                f" 请求={target_date_iso!r};须重取当日 daily-fortune token)",
                content_hash=content_hash)


def build_chart_tokens(result: dict) -> dict[str, str]:
    """/api/bazi/calculate 签发:payload + v1 两族 token。

    v1 族对时辰未知/数据缺失盘不签发(iOS 端同场景显式抛错,v1 链不可达);
    客户端对老快照无 token 的迁移:重跑 calculate 即可(确定性,同 hash)。
    """
    h = result["content_hash"]
    tokens = {
        "payload": issue_token(
            content_hash=h, family="payload", fields=payload_fields(result)),
    }
    chart = build_v1_chart(result)
    if chart is not None:
        tokens["v1"] = issue_token(
            content_hash=h, family="v1", fields={"chart": chart})
    return tokens
