"""D4 B1 服务端组装路径(/api/interpret 与 /translate 的 birth 请求)测试。

锁定:
1. birth 路径与客户端组装路径写同一个缓存键(同盘两次请求只烧一次 LLM)——prompt_hash 对齐
2. content_hash 绑定:出生信息重算出的 hash ≠ content_hash → 422
3. v1 链字段取自后端缓存:M0 行按 parent_fingerprint 匹配(D4b:找不到 → 409),
   M1 prompt 里注入的是缓存行的字段
4. schema 二选一与互斥字段;模式开关(client / server)
5. 翻译 birth 路径:防伪 = 原文逐字存在于源语言缓存行,不存在 → 409
"""
from __future__ import annotations

import json
from datetime import date, datetime

import pytest

from app.ai.prompts import PROMPT_VERSIONS
from app.context_assembler import (
    build_v1_chart,
    compat_context,
    compute_chart,
    daily_context,
)
from app.models.bazi import BaziCalculateRequest

M0_JSON = json.dumps({
    "structure_fingerprint": "fp-甲",
    "main_axis": {"dominant": "劫财", "secondary": "伤官"},
    "core_loop": {"from": "劫财", "to": "伤官"},
}, ensure_ascii=False)
M1_JSON = json.dumps({"innate": [{"name": "决断力"}], "one_leverage": "决断力"},
                     ensure_ascii=False)

BIRTH_A = {
    "birth_datetime": "1990-03-15T14:30:00", "timezone": "Asia/Shanghai", "gender": "male",
    "longitude": 116.41, "latitude": 39.9, "place_name": "北京", "zi_hour_rule": "zi_next_day",
}
BIRTH_B = {
    "birth_datetime": "1988-05-15T08:00:00", "timezone": "Asia/Shanghai", "gender": "female",
    "longitude": 121.47, "latitude": 31.2, "place_name": "上海", "zi_hour_rule": "zi_next_day",
}


def _req(d: dict) -> BaziCalculateRequest:
    return BaziCalculateRequest(**{**d, "birth_datetime": datetime.fromisoformat(d["birth_datetime"])})


def _hash(d: dict) -> str:
    return compute_chart(_req(d))["content_hash"]


def _chart_json(d: dict) -> str:
    return json.dumps(build_v1_chart(compute_chart(_req(d))), sort_keys=True,
                      ensure_ascii=False, separators=(",", ":"))


# ===== 1. 与客户端组装路径同键 =====


async def test_m0_birth_path_and_legacy_path_share_cache_key(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r1.status_code == 200, r1.text
    assert r1.json()["cached"] is False
    # 客户端组装路径:iOS 式 pretty JSON + 自动签发 token(钩子)→ 同一个缓存键
    ios_style = json.dumps(build_v1_chart(compute_chart(_req(BIRTH_A))),
                           ensure_ascii=False, indent=2, sort_keys=True)
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure",
        "context": {"chart": ios_style}, "target_date": None,
    })
    assert r2.status_code == 200, r2.text
    assert r2.json()["cached"] is True, "服务端组装与客户端组装必须写同一个缓存键"
    assert mock_ai_client.call_count == 1


async def test_daily_birth_path_and_legacy_path_share_cache_key(interpret_client, mock_ai_client):
    mock_ai_client.set_response(json.dumps({
        "headline": "h", "work": "w", "relationships": "r", "energy": "e", "reminder": "m"},
        ensure_ascii=False))
    target = date(2026, 12, 3)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "daily_fortune", "birth": BIRTH_A,
        "target_date": target.isoformat(),
    })
    assert r1.status_code == 200, r1.text
    legacy_ctx = daily_context(result=compute_chart(_req(BIRTH_A)), target_date=target)
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "daily_fortune",
        "context": legacy_ctx, "target_date": target.isoformat(),
    })
    assert r2.status_code == 200, r2.text
    assert r2.json()["cached"] is True
    assert mock_ai_client.call_count == 1


async def test_compat_birth_path_and_legacy_path_share_cache_key(interpret_client, mock_ai_client):
    ctx, compat_hash = compat_context(
        req_a=_req(BIRTH_A), req_b=_req(BIRTH_B), context="marriage", name_a="你", name_b="小丽")
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": compat_hash, "module": "compatibility_free",
        "birth": BIRTH_A, "birth_b": BIRTH_B, "compat_context": "marriage",
        "name_a": "你", "name_b": "小丽", "target_date": None,
    })
    assert r1.status_code == 200, r1.text
    r2 = await interpret_client.post("/api/interpret", json={
        "content_hash": compat_hash, "module": "compatibility_free",
        "context": ctx, "target_date": None,
    })
    assert r2.status_code == 200, r2.text
    assert r2.json()["cached"] is True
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


# ===== 3. v1 链字段取自缓存 =====


async def test_m1_chain_fields_come_from_cached_m0_row(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    r0 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r0.status_code == 200, r0.text
    mock_ai_client.set_response(M1_JSON)
    r1 = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m1_talent", "birth": BIRTH_A,
        "parent_fingerprint": "fp-甲", "target_date": None,
    })
    assert r1.status_code == 200, r1.text
    # M1 prompt 的链字段来自缓存里的 M0 行(fingerprint + M0 产出的 main_axis / core_loop)
    assert "fp-甲" in mock_ai_client.last_prompt
    assert "劫财" in mock_ai_client.last_prompt


async def test_m1_unknown_fingerprint_returns_409(interpret_client, mock_ai_client):
    mock_ai_client.set_response(M0_JSON)
    await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    mock_ai_client.set_response(M1_JSON)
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


# ===== 4. schema 与模式开关 =====


@pytest.mark.parametrize("payload, keyword", [
    ({"module": "m0_structure", "target_date": None}, "二选一"),  # 都没给
    ({"module": "m0_structure", "birth": BIRTH_A, "context": {"chart": "{}"},
      "target_date": None}, "不得同时提供"),
    ({"module": "m0_structure", "birth": BIRTH_A, "context_token": "x",
      "target_date": None}, "context_token"),
    ({"module": "compatibility_free", "birth": BIRTH_A, "target_date": None}, "birth_b"),
    ({"module": "m0_structure", "birth": BIRTH_A, "name_a": "你", "target_date": None}, "非合盘"),
])
async def test_birth_path_schema_rejections(interpret_client, payload, keyword):
    r = await interpret_client.post("/api/interpret", json={"content_hash": _hash(BIRTH_A), **payload})
    assert r.status_code == 422, r.text
    assert keyword in r.text


async def test_mode_client_rejects_birth_path(interpret_client, mock_ai_client, monkeypatch):
    import app.api.interpret.server_context as sc
    monkeypatch.setattr(sc, "CONTEXT_ASSEMBLY_MODE", "client")
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert mock_ai_client.call_count == 0


async def test_mode_server_rejects_client_path(interpret_client, mock_ai_client, monkeypatch):
    import app.api.interpret.server_context as sc
    monkeypatch.setattr(sc, "CONTEXT_ASSEMBLY_MODE", "server")
    r = await interpret_client.post("/api/interpret", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure",
        "context": {"chart": _chart_json(BIRTH_A)}, "target_date": None,
    })
    assert r.status_code == 422, r.text
    assert mock_ai_client.call_count == 0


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
    rt = await interpret_client.post("/api/interpret/translate", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None, "user_local_id": "u1",
        "source_language": "zh", "source_prompt_version": PROMPT_VERSIONS["m0_structure"],
        "source_interpretation": source,
    }, headers={"X-QiCompass-Lang": "zh-hant"})
    assert rt.status_code == 200, rt.text
    assert rt.json()["translated_from"] == "zh"
    # 伪造原文(后端缓存里没有这段文本)→ 409。换 en 作目标语言:zh-hant 键已被上一步
    # 译好,同键再请求会先命中目标缓存直接返回(先查后译在防伪之前,既有行为)
    mock_ai_client.set_response(M0_JSON)
    rbad = await interpret_client.post("/api/interpret/translate", json={
        "content_hash": _hash(BIRTH_A), "module": "m0_structure", "birth": BIRTH_A,
        "target_date": None, "user_local_id": "u1",
        "source_language": "zh", "source_prompt_version": PROMPT_VERSIONS["m0_structure"],
        "source_interpretation": M0_JSON.replace("fp-甲", "fp-伪造"),
    }, headers={"X-QiCompass-Lang": "en"})
    assert rbad.status_code == 409, rbad.text
    assert rbad.json()["error"]["code"] == "STALE_SOURCE"
