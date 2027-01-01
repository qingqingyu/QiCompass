"""章节输出不合格(503)时退当天次数(TASK-31.4,D5)。

2026-12-30 起一律退(M4 / M5 不再收用户自由文本,原 D5 豁免取消),仍受每日退款上限约束。
理由:所有章节的 prompt 只含服务端数据(盘面 + 服务端缓存里的上游字段),用户没法故意让
它们输出不合格。

全部走 birth 路径(出生信息 → 服务端重算 + 从缓存取链字段):上游链用真实 /api/interpret
逐章生成,只把被测那一章的 LLM 输出换成不合格的。两条证据一起断言:

- 净计数:失败前后的每日计数相同 = 扣了又退;
- 退款次数表(`free_llm_quota_refunds`,`try_refund` 每退一次 +1):恰多 1 次。只看净计数分不出「扣了又退」和「根本没扣」,这张表是「确实退了」
  的直接证据;它也是每日退款上限(`REFUND_DAILY_LIMIT`)计数的地方。
"""

from __future__ import annotations

import json
import sqlite3

import pytest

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


# (模块, 不合格的 LLM 输出)
CASES = [
    pytest.param("m0_structure", '{"structure_fingerprint": "fp-甲"}',
                 id="m0-missing-chain-field"),
    pytest.param("m0_structure", _half(OUT["m0_structure"][ZH]),
                 id="m0-half-json"),
    pytest.param("m1_talent", _without("m1_talent", "one_leverage"),
                 id="m1-missing-chain-field"),
    pytest.param("m1_talent", _half(OUT["m1_talent"][ZH]), id="m1-half-json"),
    pytest.param("m2_high_low", _half(OUT["m2_high_low"][ZH]), id="m2-half-json"),
    pytest.param("m3_system", _half(OUT["m3_system"][ZH]), id="m3-half-json"),
    pytest.param("m4_health", _half({"energy": {"plan": "早睡早起"}}),
                 id="m4-half-json"),
    pytest.param("m4_health", "[]", id="m4-non-object-json"),
    pytest.param("m5_wealth", _half({"structure": {"monthly": "先储蓄"}}),
                 id="m5-half-json"),
    pytest.param("m6_dynamics", _without("m6_dynamics", "leverage"),
                 id="m6-missing-chain-field"),
    pytest.param("m7_manual", _half(OUT["m7_manual"][ZH]), id="m7-half-json"),
]


@pytest.fixture
def paid(tmp_entitlement_store):
    """M2 起的章节要权益才生成:给 PAID_USER 买下这张盘的深度解读。"""
    _seed_entitlement(tmp_entitlement_store, content_hash=H, module="bazi_deep",
                      user_local_id=PAID_USER)


@pytest.mark.parametrize("module, bad_output", CASES)
async def test_contract_failure_refund_by_module(
        interpret_client, mock_ai_client, tmp_free_quota_store, paid,
        module, bad_output):
    """503 之后退当天次数:净计数不变,退款次数表恰 +1。"""
    if module != "m0_structure":  # 上游链用真实生成逐章铺好(链字段取自缓存行)
        # M4 / M5 不在 CHAIN 里,统一铺到 M3(盖住 M5 的上游全集 M0–M3;M4 只用到 M1)
        await _gen_chain(
            interpret_client, mock_ai_client,
            upto="m3_system" if module in ("m4_health", "m5_wealth")
            else CHAIN[CHAIN.index(module) - 1])
    body = {
        "content_hash": H, "module": module, "birth": BIRTH_A, "target_date": None,
        "user_local_id": PAID_USER,
    }
    if module != "m0_structure":
        body["parent_fingerprint"] = _fp(ZH)
    before = _quota(tmp_free_quota_store)

    mock_ai_client.set_response(bad_output)
    resp = await interpret_client.post("/api/interpret", json=body)

    assert resp.status_code == 503, resp.text
    after = _quota(tmp_free_quota_store)
    refunded_times = _refunds(tmp_free_quota_store)
    assert after == before, f"{module} 输出不合格应退当天次数:前 {before} 后 {after}"
    assert refunded_times == 1, f"{module} 应恰退 1 次,退款次数表 {refunded_times}"


async def test_daily_fortune_contract_failure_refunded(
        interpret_client, mock_ai_client, tmp_free_quota_store):
    """daily_fortune 的 context 全部服务端确定性派生(盘 + 日期):输出不合格照退。"""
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
