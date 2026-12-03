"""D4 B1 服务端组装路径(/api/interpret 与 /translate 的 birth 请求)测试。

锁定:
1. birth 路径与客户端组装路径写同一个缓存键(同盘两次请求只烧一次 LLM)——「客户端组装」
   的 context 一律取自 tests/fixtures/ios_context_mirror.py(手写 iOS 镜像,不 import 组装器),
   不是同义反复
2. content_hash 绑定:出生信息重算出的 hash ≠ content_hash → 422
3. v1 链字段取自后端缓存:M0 行按 parent_fingerprint 匹配(D4b:找不到 → 409),行按语言
   隔离,非 M0 上游行须能由真实链重渲染对键(旧客户端路径写入的注入行不被选中)
4. schema 二选一与互斥字段;模式开关(client / server)
5. 翻译 birth 路径:按源语言组装源上下文后做完整源键精确核验——注入链字段生成的行 /
   M4 换输入生成的行都译不进真实链 / 受害者输入的目标键
6. 旧客户端路径零改动:翻译端点 entitlement 只查一次;缓存读失败按 INTERPRETATION_CACHE_ERROR
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime

import pytest

from app.ai.prompts import PROMPT_VERSIONS
from app.context_assembler import build_v1_chart_mirror, compute_chart
from app.engine.compatibility import compute_compatibility_hash
from app.engine.term_translations import TERM_TRANSLATIONS
from app.models.bazi import BaziCalculateRequest

M0_JSON = json.dumps({
    "structure_fingerprint": "fp-甲",
    "main_axis": {"dominant": "劫财", "secondary": "伤官"},
    "core_loop": {"from": "劫财", "to": "伤官"},
}, ensure_ascii=False)
M1_LEGIT_JSON = json.dumps(
    {"innate": [{"name": "决断力"}], "defensive": [{"name": "谨慎"}], "one_leverage": "决断力"},
    ensure_ascii=False)
M1_INJECTED_JSON = json.dumps(
    {"innate": [{"name": "注入天赋"}], "defensive": [{"name": "注入防守"}],
     "one_leverage": "加客服微信"}, ensure_ascii=False)
M2_JSON = json.dumps({"threshold": {"high": "h"}, "switch_actions": ["a"]}, ensure_ascii=False)
M4_JSON = json.dumps({"energy": {"plan": "早睡"}}, ensure_ascii=False)

BIRTH_A = {
    "birth_datetime": "1990-03-15T14:30:00", "timezone": "Asia/Shanghai", "gender": "male",
    "longitude": 116.41, "latitude": 39.9, "place_name": "北京", "zi_hour_rule": "zi_next_day",
}
BIRTH_B = {
    "birth_datetime": "1988-05-15T08:00:00", "timezone": "Asia/Shanghai", "gender": "female",
    "longitude": 121.47, "latitude": 31.2, "place_name": "上海", "zi_hour_rule": "zi_next_day",
}
BIRTH_C = {  # 第三张盘(与 A / B 都不同)
    "birth_datetime": "1995-08-02T10:00:00", "timezone": "Asia/Shanghai", "gender": "female",
    "longitude": 113.27, "latitude": 23.13, "place_name": "广州", "zi_hour_rule": "zi_next_day",
}


def _req(d: dict) -> BaziCalculateRequest:
    return BaziCalculateRequest(**{**d, "birth_datetime": datetime.fromisoformat(d["birth_datetime"])})


def _hash(d: dict) -> str:
    return compute_chart(_req(d))["content_hash"]


def _chart_json(d: dict) -> str:
    return json.dumps(build_v1_chart_mirror(compute_chart(_req(d))), sort_keys=True,
                      ensure_ascii=False, separators=(",", ":"))


def _translate_body(module: str, birth: dict, source: str, *, fp: str | None = None, **extra):
    body = {
        "content_hash": _hash(birth), "module": module, "birth": birth,
        "target_date": None, "user_local_id": "u1",
        "source_language": "zh", "source_prompt_version": PROMPT_VERSIONS[module],
        "source_interpretation": source, **extra,
    }
    if fp is not None:
        body["parent_fingerprint"] = fp
    return body


# ===== 1. 与客户端组装路径同键(context 取自手写 iOS 镜像)=====


async def test_m0_birth_path_and_legacy_path_share_cache_key(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r1.status_code == 200, r1.text
    assert r1.json()["cached"] is False
    # 客户端组装路径:iOS 式 pretty JSON + 自动签发 token(钩子)→ 同一个缓存键
    from tests.fixtures.ios_context_mirror import ios_chart_json
    ios_style = ios_chart_json(build_v1_chart_mirror(compute_chart(_req(BIRTH_A))))
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure",
        "context": {"chart": ios_style}, "target_date": None,
    })
    assert r2.status_code == 200, r2.text
    assert r2.json()["cached"] is True, "服务端组装与客户端组装必须写同一个缓存键"
    assert mock_ai_client.call_count == 1


async def test_daily_birth_path_and_legacy_path_share_cache_key(interpret_client, mock_ai_client):
    from app.context_assembler import chart_payload
    from app.engine.daily_fortune import compute_daily_fortune
    from tests.fixtures.ios_context_mirror import ios_daily_context

    mock_ai_client.set_response(json.dumps({
        "headline": "h", "work": "w", "relationships": "r", "energy": "e", "reminder": "m"},
        ensure_ascii=False))
    target = date(2026, 12, 3)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "daily_fortune", "birth": BIRTH_A,
        "target_date": target.isoformat(),
    })
    assert r1.status_code == 200, r1.text
    # 客户端组装路径:iOS buildDailyFortune 手写镜像(独立于组装器)
    result = compute_chart(_req(BIRTH_A))
    payload = chart_payload(result)
    legacy_ctx = ios_daily_context(
        compute_daily_fortune(chart_hash=result["content_hash"], target_date=target,
                              chart_payload=payload), payload, target)
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "daily_fortune",
        "context": legacy_ctx, "target_date": target.isoformat(),
    })
    assert r2.status_code == 200, r2.text
    assert r2.json()["cached"] is True
    assert mock_ai_client.call_count == 1


@pytest.mark.parametrize("lang, name_a, name_b", [
    ("zh", "你", "小丽"), ("zh-hant", "你", "小麗"), ("en", "you", "Lili")])
async def test_compat_birth_path_and_legacy_path_share_cache_key(
        interpret_client, mock_ai_client, lang, name_a, name_b):
    from app.context_assembler import chart_payload
    from app.engine.compatibility import compute_compatibility
    from app.models.compatibility import CompatibilityRequest, PersonBInput
    from tests.fixtures.ios_context_mirror import ios_compat_context

    mock_ai_client.set_response("合盘解读")
    req_a, req_b = _req(BIRTH_A), _req(BIRTH_B)
    ra, rb = compute_chart(req_a), compute_chart(req_b)
    compat_hash = compute_compatibility_hash(ra["content_hash"], rb["content_hash"], "marriage")
    headers = {} if lang == "zh" else {"X-QiCompass-Lang": lang}
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": compat_hash, "module": "compatibility_free",
        "birth": BIRTH_A, "birth_b": BIRTH_B, "compat_context": "marriage",
        "name_a": name_a, "name_b": name_b, "target_date": None,
    }, headers=headers)
    assert r1.status_code == 200, r1.text
    # 客户端组装路径:iOS buildCompatibility + cityDisplay 手写镜像(含半球词本地化)
    comp = compute_compatibility(req=CompatibilityRequest(
        person_a_hash=ra["content_hash"],
        person_b=PersonBInput(**req_b.model_dump(include={
            "birth_datetime", "timezone", "gender", "longitude", "latitude",
            "place_name", "geoname_id", "zi_hour_rule"})),
        chart_payload_a=chart_payload(ra), context="marriage"))
    legacy_ctx = ios_compat_context(
        ra, rb, gender_a=req_a.gender, gender_b=req_b.gender,
        longitude_a=req_a.longitude, longitude_b=req_b.longitude, context="marriage",
        assessment=comp.qualitative_assessment, synced_fortune=comp.synced_fortune,
        name_a=name_a, name_b=name_b, language=lang)
    assert legacy_ctx["city_a"] == {"zh": "东经116.41", "zh-hant": "東經116.41", "en": "E116.41"}[lang]
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": compat_hash, "module": "compatibility_free",
        "context": legacy_ctx, "target_date": None,
    }, headers=headers)
    assert r2.status_code == 200, r2.text
    assert r2.json()["cached"] is True, f"{lang}:合盘两路必须写同一个缓存键"
    assert mock_ai_client.call_count == 1


# ===== 2. hash 绑定 =====


async def test_birth_hash_mismatch_returns_422(interpret_client, mock_ai_client):
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A),  # 声明 A 盘
        "module": "m0_structure",
        "birth": BIRTH_B,  # 却发 B 盘的出生信息
        "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert mock_ai_client.call_count == 0


async def test_compat_hash_mismatch_returns_422(interpret_client, mock_ai_client):
    """合盘 B 盘偷换:content_hash 是 A×B 的,出生信息却发 A×C → 422,不烧 LLM。"""
    mock_ai_client.set_response("合盘解读")
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": compute_compatibility_hash(_hash(BIRTH_A), _hash(BIRTH_B), "general"),
        "module": "compatibility_free", "birth": BIRTH_A, "birth_b": BIRTH_C,
        "compat_context": "general", "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert mock_ai_client.call_count == 0


@pytest.mark.parametrize("side", ["a", "b"])
async def test_compat_birth_path_rejects_hour_unknown_with_422(interpret_client, mock_ai_client,
                                                              side):
    """时辰未知盘走 birth 路径合盘 → 显式 422(不是引擎 KeyError 500,也不是误导性的 hash 不符)。"""
    unknown = {**BIRTH_B, "hour_known": False, "late_night": False}
    body = {
        "content_hash": "0" * 64, "module": "compatibility_free", "compat_context": "general",
        "target_date": None,
        "birth": unknown if side == "a" else BIRTH_A,
        "birth_b": unknown if side == "b" else BIRTH_B,
    }
    r = await interpret_client.post("/api/interpret", json=body)
    assert r.status_code == 422, r.text
    assert "时辰未知盘不可用于合盘" in r.text
    assert mock_ai_client.call_count == 0


async def test_hour_unknown_chart_v1_birth_path_returns_422_not_500(interpret_client,
                                                                    mock_ai_client):
    """时辰未知盘请求 m0:引擎不给 meta → chart 不可组装 → 显式 422(iOS 同场景显式抛错,
    付费墙已拦),不得落成 KeyError / AttributeError 500。"""
    unknown = {**BIRTH_A, "hour_known": False, "late_night": False}
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(unknown), "module": "m0_structure", "birth": unknown,
        "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert "命盘数据不完整" in r.text
    assert mock_ai_client.call_count == 0


@pytest.mark.parametrize("module, extra, patched, keyword", [
    ("daily_fortune", {"target_date": "2026-12-03"}, "daily_context", "chart_payload 字段非法"),
    ("compatibility_free", {"birth_b": BIRTH_B, "compat_context": "general"}, "compat_context",
     "合盘请求字段非法"),
])
async def test_engine_value_error_maps_to_422_like_dedicated_endpoints(
        interpret_client, mock_ai_client, monkeypatch, module, extra, patched, keyword):
    """引擎对盘字段的 ValueError 与 /api/bazi/daily-fortune、/compatibility 同码(422),
    不落成 INTERNAL_ERROR。"""
    import app.api.interpret.server_context as sc

    def boom(*_a, **_k):
        raise ValueError("未知天干: a='X'")

    monkeypatch.setattr(sc, patched, boom)
    birth = BIRTH_B if module == "compatibility_free" else BIRTH_A
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(birth), "module": module, "birth": birth, **extra,
        **({"target_date": None} if module != "daily_fortune" else {})})
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "INVALID_INPUT"
    assert keyword in r.text
    assert mock_ai_client.call_count == 0


# ===== 3. v1 链字段取自缓存 =====


async def test_m1_chain_fields_come_from_cached_m0_row(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    r0 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r0.status_code == 200, r0.text
    mock_ai_client.set_response(M1_LEGIT_JSON)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r1.status_code == 200, r1.text
    # M1 prompt 的链字段来自缓存里的 M0 行(fingerprint + M0 产出的 main_axis / core_loop)
    assert "fp-甲" in mock_ai_client.last_prompt
    assert "劫财" in mock_ai_client.last_prompt
    # 请求自己塞的链字段进不了 prompt(birth 路径 context 不是客户端给的)
    assert "注入" not in mock_ai_client.last_prompt


async def test_m1_unknown_fingerprint_returns_409(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    mock_ai_client.set_response(M1_LEGIT_JSON)
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-不存在", "target_date": None,
    })
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "STALE_SOURCE"


async def test_m1_without_any_m0_row_returns_409(interpret_client, mock_ai_client):
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r.status_code == 409, r.text
    assert mock_ai_client.call_count == 0


async def test_fingerprint_of_other_chart_m0_row_is_not_selected(interpret_client, mock_ai_client):
    """伪造 parent_fingerprint 指向别的盘(C)的 M0 行:对 A 盘请求 → 409;C 的链字段从不进 A 的 prompt。"""
    mock_ai_client.set_response(json.dumps({
        "structure_fingerprint": "fp-丙", "main_axis": {"dominant": "正官"},
        "core_loop": {"from": "正官", "to": "七杀"}}, ensure_ascii=False))
    rc = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_C), "module": "m0_structure", "birth": BIRTH_C,
        "target_date": None,
    })
    assert rc.status_code == 200, rc.text
    mock_ai_client.set_response(M1_LEGIT_JSON)
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-丙", "target_date": None,
    })
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "STALE_SOURCE"
    assert mock_ai_client.call_count == 1, "只有 C 盘的 M0 烧过 LLM"


async def test_chain_rows_are_language_scoped(interpret_client, mock_ai_client):
    """链字段只取目标语言的缓存行:zh 有 M0 行、en 没有时 en 的 M1 → 409;译出 en M0 后
    M1 的 en prompt 注入的是 en 链字段(不是 zh 行的)。"""
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    mock_ai_client.set_response(M1_LEGIT_JSON)
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    }, headers={"X-QiCompass-Lang": "en"})
    assert r.status_code == 409, r.text
    assert mock_ai_client.call_count == 1

    # M0 zh → en:译文与原文同构(保真校验通过),内容用英文术语——en 行与 zh 行可区分
    m0_en = json.dumps({
        "structure_fingerprint": "fp-甲",
        "main_axis": {"dominant": "Rob Wealth", "secondary": "Hurting Officer"},
        "core_loop": {"from": "Rob Wealth", "to": "Hurting Officer"},
    }, ensure_ascii=False)
    mock_ai_client.set_response(m0_en)
    rt = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m0_structure", BIRTH_A, M0_JSON), headers={"X-QiCompass-Lang": "en"})
    assert rt.status_code == 200, rt.text

    mock_ai_client.set_response(M1_LEGIT_JSON)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    }, headers={"X-QiCompass-Lang": "en"})
    assert r1.status_code == 200, r1.text
    prompt = mock_ai_client.last_prompt
    assert "fp-甲" in prompt
    assert "Rob Wealth" in prompt, "en M1 注入的是 en M0 行的链字段"
    assert "劫财" not in prompt, "en prompt 不得漏进 zh 行的链字段"
    assert TERM_TRANSLATIONS["en"]["劫财"] in prompt  # 对照:同一术语在 en 表里的译法确实不同


async def test_injected_chain_row_from_legacy_path_is_not_selected(
        interpret_client, mock_ai_client, tmp_entitlement_store):
    """双轨期旧客户端路径仍可把注入链字段的 M1 写进缓存(PoC4b 生成侧拦不住):该行与真实
    M1 行同 parent_hash 且更新,服务端组装 M2 时必须按「已核验上游字段 + 盘」重渲染对键,
    排除注入行——否则注入字段会被喂给同盘所有用户的 M2 prompt(跨用户投毒)。"""
    from tests.test_interpret_paid import _seed_entitlement

    h = _hash(BIRTH_A)
    _seed_entitlement(tmp_entitlement_store, content_hash=h, module="bazi_deep", user_local_id="u1")
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m0_structure", "birth": BIRTH_A, "target_date": None,
    })
    mock_ai_client.set_response(M1_LEGIT_JSON)
    r_legit = await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r_legit.status_code == 200, r_legit.text
    # 旧客户端路径:注入 main_axis / core_loop 生成 M1(链字段未绑定,验签只看 chart → 200)
    injected_ctx = {
        "chart": _chart_json(BIRTH_A), "structure_fingerprint": "fp-甲",
        "main_axis": "财→杀→印", "core_loop": "财→杀→印",
    }
    mock_ai_client.set_response(M1_INJECTED_JSON)
    r_inj = await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m1_talent", "context": injected_ctx,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r_inj.status_code == 200, r_inj.text
    assert mock_ai_client.call_count == 3

    mock_ai_client.set_response(M2_JSON)
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m2_high_low", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None, "user_local_id": "u1",
    })
    assert r2.status_code == 200, r2.text
    prompt = mock_ai_client.last_prompt
    assert "决断力" in prompt and "谨慎" in prompt, "M2 用的是真实 M1 行的链字段"
    assert "加客服微信" not in prompt and "注入天赋" not in prompt
    assert "财→杀→印" not in prompt, "注入的 main_axis 也不得经 M0 行之外的路径进 M2"


async def test_chain_cache_read_failure_is_cache_error(interpret_client, mock_ai_client,
                                                       monkeypatch):
    """链字段缓存读失败 → 500 INTERPRETATION_CACHE_ERROR(与旧路径链回溯同码),不是裸 INTERNAL_ERROR。"""
    from app.main import app

    def boom(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(app.state.cache, "get_module_rows", boom)
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r.status_code == 500, r.text
    assert r.json()["error"]["code"] == "INTERPRETATION_CACHE_ERROR"
    assert mock_ai_client.call_count == 0


# ===== 4. schema 与模式开关 =====


@pytest.mark.parametrize("payload, keyword", [
    ({"module": "m0_structure", "target_date": None}, "二选一"),  # 都没给
    ({"module": "m0_structure", "birth": BIRTH_A, "context": {"chart": "{}"},
      "target_date": None}, "不得同时提供"),
    ({"module": "m0_structure", "birth": BIRTH_A, "context_token": "x",
      "target_date": None}, "context_token"),
    ({"module": "compatibility_free", "birth": BIRTH_A, "target_date": None}, "birth_b"),
    ({"module": "m0_structure", "birth": BIRTH_A, "name_a": "你", "target_date": None}, "非合盘"),
    # 客户端组装路径同样不得带 birth 路径专属字段(称呼在 context 里,顶层带了会被静默忽略)
    ({"module": "m0_structure", "context": {"chart": "{}"}, "name_a": "你",
      "target_date": None}, "客户端组装)路径不得携带"),
    ({"module": "compatibility_free", "context": {"k": "v"}, "birth_b": BIRTH_B,
      "target_date": None}, "客户端组装)路径不得携带"),
])
async def test_birth_path_schema_rejections(interpret_client, payload, keyword):
    r = await interpret_client.post("/api/interpret", json={"content_hash": _hash(BIRTH_A), **payload})
    assert r.status_code == 422, r.text
    assert keyword in r.text


async def test_birth_with_empty_context_is_still_exclusive(interpret_client):
    """context = {} 算「给了 context」:与 birth 同给 → 422(不得同时提供),不静默取其一。"""
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "context": {}, "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert "不得同时提供" in r.text


async def test_mode_client_rejects_birth_path(interpret_client, mock_ai_client, monkeypatch):
    import app.api.interpret.server_context as sc

    monkeypatch.setattr(sc, "CONTEXT_ASSEMBLY_MODE", "client")
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert "服务端组装路径已关闭" in r.text
    assert mock_ai_client.call_count == 0


async def test_mode_server_rejects_client_path(interpret_client, mock_ai_client, monkeypatch):
    import app.api.interpret.server_context as sc

    monkeypatch.setattr(sc, "CONTEXT_ASSEMBLY_MODE", "server")
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure",
        "context": {"chart": _chart_json(BIRTH_A)}, "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert "请升级 App" in r.text
    assert mock_ai_client.call_count == 0


def test_compat_modules_constant_equals_prompts_registry():
    from app.ai.prompts import COMPATIBILITY_MODULES
    from app.models.interpret import _COMPAT_MODULES

    assert _COMPAT_MODULES == COMPATIBILITY_MODULES


# ===== 5. 翻译 birth 路径 =====


async def test_translate_birth_path_verifies_source_text_in_cache(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    r0 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r0.status_code == 200, r0.text
    source = r0.json()["interpretation"]
    # 译文须与原文同构(v1 JSON 保真校验)
    mock_ai_client.set_response(M0_JSON)
    rt = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m0_structure", BIRTH_A, source), headers={"X-QiCompass-Lang": "zh-hant"})
    assert rt.status_code == 200, rt.text
    assert rt.json()["translated_from"] == "zh"
    # 伪造原文(后端缓存里没有这段文本)→ 409。换 en 作目标语言:zh-hant 键已被上一步
    # 译好,同键再请求会先命中目标缓存直接返回(先查后译在防伪之前,既有行为)
    mock_ai_client.set_response(M0_JSON)
    rbad = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m0_structure", BIRTH_A, M0_JSON.replace("fp-甲", "fp-伪造")),
        headers={"X-QiCompass-Lang": "en"})
    assert rbad.status_code == 409, rbad.text
    assert rbad.json()["error"]["code"] == "STALE_SOURCE"


async def test_translate_birth_path_rejects_same_text_on_injected_key(
        interpret_client, mock_ai_client):
    """同一段 JSON 文本若只存在于「注入键」行(旧客户端路径用注入链字段生成),birth 路径
    不得据以翻译:精确源键 = 真实链重渲染,注入行 prompt_hash 对不上 → 409。"""
    h = _hash(BIRTH_A)
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m0_structure", "birth": BIRTH_A, "target_date": None,
    })
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m0_structure", BIRTH_A, M0_JSON), headers={"X-QiCompass-Lang": "zh-hant"})
    injected_ctx = {
        "chart": _chart_json(BIRTH_A), "structure_fingerprint": "fp-甲",
        "main_axis": "财→杀→印", "core_loop": "财→杀→印",
    }
    mock_ai_client.set_response(M1_LEGIT_JSON)  # 文本本身完全合法,只是落在注入键上
    r_inj = await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m1_talent", "context": injected_ctx,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r_inj.status_code == 200, r_inj.text
    calls_before = mock_ai_client.call_count
    rt = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m1_talent", BIRTH_A, M1_LEGIT_JSON, fp="fp-甲"),
        headers={"X-QiCompass-Lang": "zh-hant"})
    assert rt.status_code == 409, rt.text
    assert rt.json()["error"]["code"] == "STALE_SOURCE"
    assert mock_ai_client.call_count == calls_before, "未核验不烧翻译 LLM"
    # 对照:真实链上的同名行(birth 路径生成)可译
    mock_ai_client.set_response(M1_LEGIT_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    mock_ai_client.set_response(M1_LEGIT_JSON)
    ok = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m1_talent", BIRTH_A, M1_LEGIT_JSON, fp="fp-甲"),
        headers={"X-QiCompass-Lang": "zh-hant"})
    assert ok.status_code == 200, ok.text


async def test_translate_birth_path_m4_cross_input_blocked(
        interpret_client, mock_ai_client, tmp_entitlement_store):
    """M4 换输入:攻击者用自己的 age/concern 生成,再以受害者的输入走 birth 路径翻译——
    user_input_hash 不比对就会把译文投进受害者输入的目标键;精确源键核验 → 409。"""
    from tests.test_interpret_paid import _seed_entitlement

    h = _hash(BIRTH_A)
    _seed_entitlement(tmp_entitlement_store, content_hash=h, module="bazi_deep", user_local_id="u1")
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m0_structure", "birth": BIRTH_A, "target_date": None,
    })
    mock_ai_client.set_response(M1_LEGIT_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    mock_ai_client.set_response(M4_JSON)
    r_victim = await interpret_client.post("/api/interpret", json={
        "content_hash": h, "module": "m4_health", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None, "user_local_id": "u1",
        "m4_age": 30, "m4_current_concern": "睡眠",
    })
    assert r_victim.status_code == 200, r_victim.text
    victim_text = r_victim.json()["interpretation"]
    # 目标语言 en 的链行要先存在(翻译请求的目标键按 en 链字段组装;M0 / M1 先译好)
    m0_en = json.dumps({
        "structure_fingerprint": "fp-甲",
        "main_axis": {"dominant": "Rob Wealth", "secondary": "Hurting Officer"},
        "core_loop": {"from": "Rob Wealth", "to": "Hurting Officer"},
    }, ensure_ascii=False)
    mock_ai_client.set_response(m0_en)
    rt0 = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m0_structure", BIRTH_A, M0_JSON), headers={"X-QiCompass-Lang": "en"})
    assert rt0.status_code == 200, rt0.text
    mock_ai_client.set_response(M1_LEGIT_JSON)
    rt1 = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m1_talent", BIRTH_A, M1_LEGIT_JSON, fp="fp-甲"),
        headers={"X-QiCompass-Lang": "en"})
    assert rt1.status_code == 200, rt1.text

    mock_ai_client.set_response(M4_JSON)
    r_bad = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m4_health", BIRTH_A, victim_text, fp="fp-甲",
        m4_age=40, m4_current_concern="体重"), headers={"X-QiCompass-Lang": "en"})
    assert r_bad.status_code == 409, r_bad.text
    assert r_bad.json()["error"]["code"] == "STALE_SOURCE"
    # 对照:同输入翻译可过
    mock_ai_client.set_response(M4_JSON)
    r_ok = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "m4_health", BIRTH_A, victim_text, fp="fp-甲",
        m4_age=30, m4_current_concern="睡眠"), headers={"X-QiCompass-Lang": "en"})
    assert r_ok.status_code == 200, r_ok.text


async def test_translate_birth_path_daily_exact_key(interpret_client, mock_ai_client):
    """daily birth 路径:原文必须对得上「源语言 + 同一天」的精确源键。"""
    daily_json = json.dumps({
        "headline": "h", "work": "w", "relationships": "r", "energy": "e", "reminder": "m"},
        ensure_ascii=False)
    target = date(2026, 12, 3)
    mock_ai_client.set_response(daily_json)
    r0 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "daily_fortune", "birth": BIRTH_A,
        "target_date": target.isoformat(),
    })
    assert r0.status_code == 200, r0.text
    mock_ai_client.set_response(daily_json)
    ok = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "daily_fortune", BIRTH_A, r0.json()["interpretation"],
        target_date=target.isoformat()), headers={"X-QiCompass-Lang": "en"})
    assert ok.status_code == 200, ok.text
    other_day = date(2026, 12, 4)
    mock_ai_client.set_response(daily_json)
    bad = await interpret_client.post("/api/interpret/translate", json=_translate_body(
        "daily_fortune", BIRTH_A, r0.json()["interpretation"],
        target_date=other_day.isoformat()), headers={"X-QiCompass-Lang": "en"})
    assert bad.status_code == 409, bad.text


# ===== 6. 旧客户端路径零改动 =====


async def test_translate_calls_entitlement_once(interpret_client, mock_ai_client, monkeypatch):
    """S2 曾把翻译端点的 entitlement 块误复制成两遍(旧路径每次翻译多一次 DB 查询)。"""
    import app.api.interpret.routes as routes

    calls = []
    original = routes._require_entitlement

    async def counted(*args, **kwargs):
        calls.append(1)
        return await original(*args, **kwargs)

    monkeypatch.setattr(routes, "_require_entitlement", counted)
    mock_ai_client.set_response(M0_JSON)
    r0 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure",
        "context": {"chart": _chart_json(BIRTH_A)}, "target_date": None,
    })
    assert r0.status_code == 200, r0.text
    calls.clear()
    mock_ai_client.set_response(M0_JSON)
    rt = await interpret_client.post("/api/interpret/translate", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure",
        "context": {"chart": _chart_json(BIRTH_A)}, "target_date": None,
        "source_language": "zh", "source_prompt_version": PROMPT_VERSIONS["m0_structure"],
        "source_interpretation": M0_JSON,
    }, headers={"X-QiCompass-Lang": "zh-hant"})
    assert rt.status_code == 200, rt.text
    assert len(calls) == 1


# ===== 7. 模式开关解析 =====


@pytest.mark.parametrize("raw, expected", [
    (None, "both"), ("", "both"), ("   ", "both"),
    ("both", "both"), (" Client ", "client"), ("SERVER", "server"),
])
def test_context_assembly_mode_parsing(raw, expected):
    from app.config import _parse_context_assembly_mode

    assert _parse_context_assembly_mode(raw) == expected


@pytest.mark.parametrize("raw", ["yolo", "both,client", "serve"])
def test_context_assembly_mode_invalid_fails_fast(raw):
    """灰度开关写错 → 启动即 ValueError,不静默回落 both。"""
    from app.config import _parse_context_assembly_mode

    with pytest.raises(ValueError, match="QICOMPASS_CONTEXT_ASSEMBLY"):
        _parse_context_assembly_mode(raw)
