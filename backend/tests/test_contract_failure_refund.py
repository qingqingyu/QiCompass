"""章节输出不合格(503)时退不退当天次数——按模块(TASK-31.4,D5)。

D5(2026-12-09 拍板):只有 M4 / M5 不退,其余(M0–M3 / M6 / M7)都退,仍受每日退款上限约束。
理由:D4 B1 之后 M1–M3 / M6 / M7 的 prompt 只含服务端数据(盘面 + 服务端缓存里由
M0–M3 / M6 产出的上游字段),用户没法故意让它们输出不合格;只有 M4 / M5 带用户自由文本
(M4 的 current_concern,M5 的 assets_summary / preference)。

全部走 birth 路径(出生信息 → 服务端重算 + 从缓存取链字段):上游链用真实 /api/interpret
逐章生成,只把被测那一章的 LLM 输出换成不合格的。两条证据一起断言:

- 净计数:失败前后的每日计数相同 = 扣了又退;多 1 = 扣了没退;
- 退款次数表(`free_llm_quota_refunds`,`try_refund` 每退一次 +1):退了的模块恰多 1 次,
  不退的模块一行不增。只看净计数分不出「扣了又退」和「根本没扣」,这张表是「确实退了」
  的直接证据;它也是每日退款上限(`REFUND_DAILY_LIMIT`)计数的地方。
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from app.models.interpret import CHAPTERS_NEEDING_USER_INPUT
from tests.test_interpret_paid import _seed_entitlement
from tests.test_interpret_server_context import BIRTH_A
from tests.test_translate_birth_chain import (
    CHAIN,
    H,
    OUT,
    PAID_USER,
    ZH,
    _fp,
    _gen_chain,
)


def _rows(store, sql: str) -> list[tuple[str, int]]:
    conn = sqlite3.connect(store._db_path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _quota(store) -> dict[str, int]:
    """每个配额桶的当日净计数 {bucket: count}(与 test_interpret_translate 同一张表)。

    退款是把同一行减 1,行本身留着(计数可为 0);为 0 的桶不列,「扣了又退」与
    「没扣过」在这里同为空。"""
    return {bucket: count for bucket, count
            in _rows(store, "SELECT bucket, count FROM free_llm_quota") if count}


def _refunds(store) -> int:
    """当日已用掉的退款次数(各桶合计)。"""
    return sum(count for _, count
               in _rows(store, "SELECT bucket, count FROM free_llm_quota_refunds"))


def _half(obj: dict) -> str:
    """合法输出截到一半(截断形态)。"""
    text = json.dumps(obj, ensure_ascii=False)
    return text[: len(text) // 2]


def _without(module: str, *fields: str) -> str:
    out = {k: v for k, v in OUT[module][ZH].items() if k not in fields}
    return json.dumps(out, ensure_ascii=False)


M4_INPUTS = {"m4_age": 36, "m4_current_concern": "最近睡眠不好"}
M5_INPUTS = {"m5_assets_summary": "工资为主,少量存款", "m5_preference": "平衡"}

# (模块, 不合格的 LLM 输出, 请求附带的用户输入, 失败后是否退当天次数)
CASES = [
    pytest.param("m0_structure", '{"structure_fingerprint": "fp-甲"}', {}, True,
                 id="m0-missing-chain-field"),
    pytest.param("m0_structure", _half(OUT["m0_structure"][ZH]), {}, True,
                 id="m0-half-json"),
    pytest.param("m1_talent", _without("m1_talent", "one_leverage"), {}, True,
                 id="m1-missing-chain-field"),
    pytest.param("m1_talent", _half(OUT["m1_talent"][ZH]), {}, True, id="m1-half-json"),
    pytest.param("m2_high_low", _half(OUT["m2_high_low"][ZH]), {}, True, id="m2-half-json"),
    pytest.param("m3_system", _half(OUT["m3_system"][ZH]), {}, True, id="m3-half-json"),
    pytest.param("m4_health", _half({"energy": {"plan": "早睡早起"}}), M4_INPUTS, False,
                 id="m4-half-json-with-concern"),
    pytest.param("m4_health", "[]", M4_INPUTS, False, id="m4-non-object-json"),
    pytest.param("m5_wealth", _half({"structure": {"monthly": "先储蓄"}}), M5_INPUTS, False,
                 id="m5-half-json-with-input"),
    pytest.param("m6_dynamics", _without("m6_dynamics", "leverage"), {}, True,
                 id="m6-missing-chain-field"),
    pytest.param("m7_manual", _half(OUT["m7_manual"][ZH]), {}, True, id="m7-half-json"),
]


@pytest.fixture
def paid(tmp_entitlement_store):
    """M2 起的章节要权益才生成:给 PAID_USER 买下这张盘的深度解读。"""
    _seed_entitlement(tmp_entitlement_store, content_hash=H, module="bazi_deep",
                      user_local_id=PAID_USER)


@pytest.mark.parametrize("module, bad_output, user_inputs, refunded", CASES)
async def test_contract_failure_refund_by_module(
        interpret_client, mock_ai_client, tmp_free_quota_store, paid,
        module, bad_output, user_inputs, refunded):
    """503 之后:除 M4 / M5 外都退当天次数(净计数不变);M4 / M5 不退(净计数 +1)。"""
    if module != "m0_structure":  # 上游链用真实生成逐章铺好(链字段取自缓存行)
        # M4 / M5 不在 CHAIN 里,统一铺到 M3(盖住 M5 的上游全集 M0–M3;M4 只用到 M1)
        await _gen_chain(
            interpret_client, mock_ai_client,
            upto="m3_system" if module in CHAPTERS_NEEDING_USER_INPUT
            else CHAIN[CHAIN.index(module) - 1])
    body = {
        "content_hash": H, "module": module, "birth": BIRTH_A, "target_date": None,
        "user_local_id": PAID_USER, **user_inputs,
    }
    if module != "m0_structure":
        body["parent_fingerprint"] = _fp(ZH)
    before = _quota(tmp_free_quota_store)

    mock_ai_client.set_response(bad_output)
    resp = await interpret_client.post("/api/interpret", json=body)

    assert resp.status_code == 503, resp.text
    after = _quota(tmp_free_quota_store)
    refunded_times = _refunds(tmp_free_quota_store)
    if refunded:
        assert after == before, f"{module} 输出不合格应退当天次数:前 {before} 后 {after}"
        assert refunded_times == 1, f"{module} 应恰退 1 次,退款次数表 {refunded_times}"
    else:
        delta = sum(after.values()) - sum(before.values())
        assert delta == 1, f"{module} 输出不合格不退(带用户自由文本):前 {before} 后 {after}"
        assert refunded_times == 0, f"{module} 不得进退款次数表,实际 {refunded_times}"


async def test_daily_fortune_contract_failure_refunded(
        interpret_client, mock_ai_client, tmp_free_quota_store):
    """daily_fortune 的 context 全部服务端确定性派生(盘 + 日期):输出不合格照退,
    D5 只动章节的豁免范围,每日不受影响。"""
    before = _quota(tmp_free_quota_store)
    mock_ai_client.set_response('{"day_signal": "宜静')
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": H, "module": "daily_fortune", "birth": BIRTH_A,
        "target_date": "2026-12-09",
    })
    assert resp.status_code == 503, resp.text
    assert _quota(tmp_free_quota_store) == before
    assert _refunds(tmp_free_quota_store) == 1


async def test_contract_failure_refund_capped_by_daily_limit(
        interpret_client, mock_ai_client, tmp_free_quota_store, monkeypatch):
    """D5 多退的次数仍受每日退款上限约束:M1(收窄后新进「退」的集合)同一天连续
    两次输出不合格,退款上限设为 1 → 只退第一次,第二次扣了不退(净计数 +1),
    退款次数表停在上限。上限本身不动(REFUND_DAILY_LIMIT 默认 5,这里只是缩短用例)。"""
    monkeypatch.setattr("app.api.interpret.quota.REFUND_DAILY_LIMIT", 1)
    await _gen_chain(interpret_client, mock_ai_client, upto="m0_structure")  # 成功生成不占退款次数
    before = sum(_quota(tmp_free_quota_store).values())
    body = {"content_hash": H, "module": "m1_talent", "birth": BIRTH_A,
            "target_date": None, "parent_fingerprint": _fp(ZH)}
    mock_ai_client.set_response(_half(OUT["m1_talent"][ZH]))

    for _ in range(2):
        resp = await interpret_client.post("/api/interpret", json=body)
        assert resp.status_code == 503, resp.text

    after = sum(_quota(tmp_free_quota_store).values())
    assert after - before == 1, f"上限 1:两次失败只退一次,净增应恰为 1,实际 {after - before}"
    assert _refunds(tmp_free_quota_store) == 1, "退款次数表停在上限"
