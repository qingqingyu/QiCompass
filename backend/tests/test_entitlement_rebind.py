"""POST /api/entitlement/rebind:权益改绑(TASK-32.4 / D1 补充,2026-12-13)。

规则(用户拍板):每笔购买只能改绑一次;转错了可以改回这笔购买最初绑定的盘,限一次;
改回后整笔冻结,不能再转到任何盘。批量、全有或全无;本人核对与 redeem 同口径。

盘都按真实出生信息算 hash(走生产同一个入口 compute_chart),不手写 hash——
目标盘 hash 由服务端重算,测试要能验证「算出来的就是它」。
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime

import pytest

from app.context_assembler import compute_chart
from app.engine.compatibility import compute_compatibility_hash
from app.entitlement.rebind import RebindOwner
from app.errors import RebindConflictError
from app.models.bazi import BaziCalculateRequest
# 复用 redeem 测试的夹具:redeem_client(临时权益库 + JWT 用户播种 + Apple mock)、
# auth_headers、mock_apple
from tests.test_entitlement_redeem import (  # noqa: F401
    TEST_USER_ID,
    auth_headers,
    mock_apple,
    redeem_client,
)

LOCAL_ID = "install-id-abcdef123456"
OTHER_LOCAL_ID = "someone-else-device-id"
NOW = "2026-12-13T12:00:00+00:00"


# ---------- 盘(出生信息 → hash,走生产入口) ----------

def _birth(minute: int = 30, *, day: int = 15, gender: str = "male",
           lon: float = 116.4, offset: int = 28800) -> BaziCalculateRequest:
    return BaziCalculateRequest(
        birth_datetime=datetime(1990, 3, day, 14, minute), timezone="Asia/Shanghai",
        gender=gender, longitude=lon, latitude=39.9, utc_offset_seconds=offset)


_HASH_CACHE: dict[str, str] = {}


def _hash(birth: BaziCalculateRequest) -> str:
    """按出生信息算盘 hash(走生产入口;同一份出生信息只排一次)。"""
    key = birth.model_dump_json()
    if key not in _HASH_CACHE:
        _HASH_CACHE[key] = compute_chart(birth)["content_hash"]
    return _HASH_CACHE[key]


# 原盘 X、新盘 Y、第三张盘 Z:同一天差几分钟,各不相同(hash v2 精确到分钟)
X, Y, Z = _birth(30), _birth(35), _birth(40)
HX, HY, HZ = _hash(X), _hash(Y), _hash(Z)
# 合盘:用户 A 盘 + 对方 B 盘;换对方 = B2
A, B, B2 = _birth(30), _birth(10, day=20, gender="female"), _birth(25, day=22, gender="female")
H_AB = compute_compatibility_hash(_hash(A), _hash(B), "business")
H_AB2 = compute_compatibility_hash(_hash(A), _hash(B2), "business")

assert len({HX, HY, HZ}) == 3


def _wire(birth: BaziCalculateRequest) -> dict:
    return birth.model_dump(mode="json")


def _deep_item(tx: str, birth: BaziCalculateRequest) -> dict:
    return {"transaction_id": tx, "module": "bazi_deep", "birth": _wire(birth)}


def _compat_item(tx: str, partner: BaziCalculateRequest) -> dict:
    return {"transaction_id": tx, "module": "compatibility", "birth": _wire(A),
            "birth_b": _wire(partner), "compat_context": "business"}


def _body(items: list[dict], *, dry_run: bool = False, local_id: str = LOCAL_ID) -> dict:
    return {"user_local_id": local_id, "dry_run": dry_run, "items": items}


def _seed(store, tx: str, content_hash: str, *, module: str = "bazi_deep",
          local_id: str = LOCAL_ID, user_id: str | None = None, active: bool = True) -> None:
    store.insert(
        transaction_id=tx,
        product_id=("com.qicompass.compatibility.single" if module == "compatibility"
                    else "com.qicompass.deep_analysis.single"),
        content_hash=content_hash, module=module, user_local_id=local_id,
        purchased_at=NOW, original_purchase_date=NOW, user_id=user_id,
        environment="sandbox",
    )
    if not active:
        store.deactivate(transaction_id=tx, reason="refund", at_iso=NOW)


async def _post(client, body: dict, headers: dict | None = None):
    return await client.post("/api/entitlement/rebind", json=body, headers=headers or {})


def _statuses(resp) -> list[str]:
    return [item["status"] for item in resp.json()["items"]]


def _bound_hash(store, tx: str) -> str:
    return store.get_by_transaction(tx)["content_hash"]


@pytest.fixture
def store(tmp_entitlement_store):
    return tmp_entitlement_store


@pytest.fixture
async def client(redeem_client):  # noqa: F811
    yield redeem_client


# ---------- 表里每个状态各一条 ----------

async def test_movable_on_dry_run_and_nothing_written(client, store):
    _seed(store, "tx-1", HX)
    resp = await _post(client, _body([_deep_item("tx-1", Y)], dry_run=True))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dry_run"] is True
    assert _statuses(resp) == ["movable"]
    assert body["items"][0]["to_hash"] == HY
    assert body["items"][0]["rebound_at"] is None
    assert _bound_hash(store, "tx-1") == HX  # dry_run 不写


async def test_rebound_after_commit_and_on_retry(client, store):
    _seed(store, "tx-1", HX)
    resp = await _post(client, _body([_deep_item("tx-1", Y)]))
    assert resp.status_code == 200, resp.text
    assert _statuses(resp) == ["rebound"]
    item = resp.json()["items"][0]
    assert item["to_hash"] == HY and item["rebound_at"] and item["reverted_at"] is None
    assert _bound_hash(store, "tx-1") == HY

    # 重试(幂等成功):同目标再来一次,仍是 rebound,不报错也不多写
    again = await _post(client, _body([_deep_item("tx-1", Y)]))
    assert again.status_code == 200, again.text
    assert _statuses(again) == ["rebound"]
    assert _bound_hash(store, "tx-1") == HY


async def test_revertible_then_revert(client, store):
    """改回原盘:dry_run → revertible;提交后原盘解锁、Y 不再命中;再重试 → rebound。"""
    _seed(store, "tx-1", HX)
    await _post(client, _body([_deep_item("tx-1", Y)]))

    preview = await _post(client, _body([_deep_item("tx-1", X)], dry_run=True))
    assert _statuses(preview) == ["revertible"]

    resp = await _post(client, _body([_deep_item("tx-1", X)]))
    assert _statuses(resp) == ["rebound"]
    item = resp.json()["items"][0]
    assert item["to_hash"] == HX and item["reverted_at"] is not None
    assert _bound_hash(store, "tx-1") == HX
    assert store.get_active(content_hash=HX, module="bazi_deep", user_local_id=LOCAL_ID)
    assert not store.get_active(content_hash=HY, module="bazi_deep", user_local_id=LOCAL_ID)

    retry = await _post(client, _body([_deep_item("tx-1", X)]))
    assert _statuses(retry) == ["rebound"]


async def test_already_rebound_to_third_chart(client, store):
    _seed(store, "tx-1", HX)
    await _post(client, _body([_deep_item("tx-1", Y)]))
    resp = await _post(client, _body([_deep_item("tx-1", Z)]))
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "REBIND_CONFLICT"
    assert _bound_hash(store, "tx-1") == HY  # 没动


async def test_already_rebound_after_revert_even_back_to_y(client, store):
    """改回之后再转到 Y 或第三张盘都不行:一笔购买最多看过两张盘。"""
    _seed(store, "tx-1", HX)
    await _post(client, _body([_deep_item("tx-1", Y)]))
    await _post(client, _body([_deep_item("tx-1", X)]))
    for target in (Y, Z):
        resp = await _post(client, _body([_deep_item("tx-1", target)], dry_run=True))
        assert _statuses(resp) == ["already_rebound"], target
    assert _bound_hash(store, "tx-1") == HX


async def test_same_chart(client, store):
    _seed(store, "tx-1", HX)
    resp = await _post(client, _body([_deep_item("tx-1", X)], dry_run=True))
    assert _statuses(resp) == ["same_chart"]
    assert _bound_hash(store, "tx-1") == HX


async def test_target_entitled_when_requester_already_owns_target(client, store):
    """请求方在目标盘上已有另一笔有效权益 → 不转(target_entitled)。"""
    _seed(store, "tx-1", HX)
    _seed(store, "tx-2", HY)
    resp = await _post(client, _body([_deep_item("tx-1", Y)], dry_run=True))
    assert _statuses(resp) == ["target_entitled"]
    # 他人(不同 user_local_id)在目标盘上有权益不算
    _seed(store, "tx-3", HZ, local_id=OTHER_LOCAL_ID)
    resp = await _post(client, _body([_deep_item("tx-1", Z)], dry_run=True))
    assert _statuses(resp) == ["movable"]


async def test_revert_blocked_when_requester_rebought_original_chart(client, store):
    """用户已给原盘重新买过,再改回 → target_entitled(改回时也查)。"""
    _seed(store, "tx-1", HX)
    await _post(client, _body([_deep_item("tx-1", Y)]))
    _seed(store, "tx-2", HX)
    resp = await _post(client, _body([_deep_item("tx-1", X)], dry_run=True))
    assert _statuses(resp) == ["target_entitled"]


@pytest.mark.parametrize("label", ["missing", "someone_elses", "refunded", "module_mismatch"])
async def test_not_available(client, store, label):
    if label == "someone_elses":
        _seed(store, "tx-1", HX, local_id=OTHER_LOCAL_ID)
    elif label == "refunded":
        _seed(store, "tx-1", HX, active=False)
    elif label == "module_mismatch":
        _seed(store, "tx-1", "some-compat-hash", module="compatibility")
    # missing:库里根本没有这笔交易
    # module_mismatch:这笔购买是合盘权益,却按深度解析来改
    item = _deep_item("tx-1", Y)
    resp = await _post(client, _body([item], dry_run=True))
    assert _statuses(resp) == ["not_available"]


# ---------- 本人核对:匿名与登录 ----------

async def test_anonymous_owner_by_local_id_can_rebind(client, store):
    _seed(store, "tx-1", HX)
    resp = await _post(client, _body([_deep_item("tx-1", Y)]))  # 不带 JWT
    assert resp.status_code == 200, resp.text
    assert _bound_hash(store, "tx-1") == HY


async def test_signed_in_owner_by_user_id_can_rebind_even_with_new_local_id(
        client, store, auth_headers):
    """登录用户按账号核对:换设备(user_local_id 变了)也能改绑自己账号下的购买。"""
    _seed(store, "tx-1", HX, user_id=TEST_USER_ID)
    resp = await _post(client, _body([_deep_item("tx-1", Y)], local_id="new-device-id"),
                       headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert _bound_hash(store, "tx-1") == HY


async def test_other_users_transaction_is_not_available_and_commit_409(
        client, store, auth_headers):
    _seed(store, "tx-1", HX, local_id=OTHER_LOCAL_ID)
    resp = await _post(client, _body([_deep_item("tx-1", Y)], dry_run=True),
                       headers=auth_headers)
    assert _statuses(resp) == ["not_available"]
    resp = await _post(client, _body([_deep_item("tx-1", Y)]), headers=auth_headers)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "REBIND_CONFLICT"
    assert _bound_hash(store, "tx-1") == HX


@pytest.mark.parametrize("row_user_id", ["some-account", None])
async def test_anonymous_owner_never_matches_on_user_id(client, store, row_user_id):
    """匿名请求不走 user_id 维度:他人交易不会被 user_id 恒真命中。

    row_user_id=None 是关键那条:匿名行(user_id NULL)+ 异本机 ID + 匿名请求。若 owns
    里没有「请求方登录才比 user_id」的守卫,NULL == NULL 恒真,任何匿名调用方都能改绑
    他人的匿名购买。只测「带账号的行」锁不住这个守卫(local_id 不同也会 not_available)。
    """
    _seed(store, "tx-1", HX, user_id=row_user_id, local_id="owner-device")
    assert store.get_by_transaction("tx-1")["user_id"] == row_user_id
    resp = await _post(client, _body([_deep_item("tx-1", Y)], dry_run=True))
    assert _statuses(resp) == ["not_available"]
    # 提交也不写,且是 409(不比 dry_run 多暴露「交易存不存在」)
    resp = await _post(client, _body([_deep_item("tx-1", Y)]))
    assert resp.status_code == 409, resp.text
    assert _bound_hash(store, "tx-1") == HX
    assert store.get_by_transaction("tx-1")["user_id"] == row_user_id  # 没被顺手补绑


def test_owns_guard_is_load_bearing():
    """纯逻辑层直接锁守卫:匿名 owner 对「user_id 同为 NULL」的行必须判不属于本人。"""
    from app.entitlement.rebind import owns

    anon_row = {"user_id": None, "user_local_id": "victim-device"}
    assert not owns(anon_row, RebindOwner(user_id=None, user_local_id="attacker"))
    assert owns(anon_row, RebindOwner(user_id=None, user_local_id="victim-device"))
    # 登录用户:同账号换设备可以;别的账号(本机 ID 也不同)不行
    assert owns({"user_id": "u1", "user_local_id": "old"},
                RebindOwner(user_id="u1", user_local_id="new"))
    assert not owns({"user_id": "u2", "user_local_id": "x"},
                    RebindOwner(user_id="u1", user_local_id="y"))


# ---------- 批量:全有或全无 ----------

async def test_batch_with_one_conflict_writes_nothing(client, store):
    _seed(store, "tx-1", HX)
    _seed(store, "tx-2", HY)
    await _post(client, _body([_deep_item("tx-2", Z)]))   # tx-2 已用掉它的一次
    # tx-2 想再转到第三张盘 → already_rebound;tx-1 本可转,但整批不写
    resp = await _post(client, _body([_deep_item("tx-1", Y), _deep_item("tx-2", X)]))
    assert resp.status_code == 409, resp.text
    assert _bound_hash(store, "tx-1") == HX  # 本可转的那项也没动
    assert _bound_hash(store, "tx-2") == HZ


async def test_batch_all_good_commits_together(client, store):
    _seed(store, "tx-1", HX)
    _seed(store, "tx-2", HX)
    resp = await _post(client, _body([_deep_item("tx-1", Y), _deep_item("tx-2", Z)]))
    assert resp.status_code == 200, resp.text
    assert _statuses(resp) == ["rebound", "rebound"]
    assert [_bound_hash(store, tx) for tx in ("tx-1", "tx-2")] == [HY, HZ]


# ---------- 改绑后权益与列表跟着走 ----------

async def test_get_active_and_list_follow_the_new_hash(client, store, auth_headers):
    _seed(store, "tx-1", HX, user_id=TEST_USER_ID)
    await _post(client, _body([_deep_item("tx-1", Y)]), headers=auth_headers)
    assert store.get_active(content_hash=HY, module="bazi_deep", user_local_id=LOCAL_ID,
                            user_id=TEST_USER_ID)
    assert not store.get_active(content_hash=HX, module="bazi_deep",
                                user_local_id=LOCAL_ID, user_id=TEST_USER_ID)
    listed = await client.get("/api/entitlement/list", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    assert [e["content_hash"] for e in listed.json()["entitlements"]] == [HY]


# ---------- 合盘项 ----------

async def test_compat_item_targets_compatibility_hash(client, store):
    _seed(store, "tx-1", H_AB, module="compatibility")
    resp = await _post(client, _body([_compat_item("tx-1", B2)]))
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"][0]["to_hash"] == H_AB2
    assert _bound_hash(store, "tx-1") == H_AB2
    assert store.get_active(content_hash=H_AB2, module="compatibility",
                            user_local_id=LOCAL_ID)


# ---------- 退款 / 兑换不受影响 ----------

async def test_refund_after_rebind_deactivates_the_rebound_row(client, store):
    """退款 / 吊销按 transaction_id 停用权益行:改绑后行里已是新盘,停用的就是新盘的权益。"""
    _seed(store, "tx-1", HX)
    await _post(client, _body([_deep_item("tx-1", Y)]))
    assert store.deactivate(transaction_id="tx-1", reason="refund", at_iso=NOW) is True
    assert not store.get_active(content_hash=HY, module="bazi_deep", user_local_id=LOCAL_ID)
    # 停用后不能再转
    resp = await _post(client, _body([_deep_item("tx-1", X)], dry_run=True))
    assert _statuses(resp) == ["not_available"]


async def test_redeem_replay_with_old_hash_after_rebind_still_403(client, store, auth_headers):
    """改绑后用旧 hash 重放 redeem:仍按既有「换 hash 拒绝」逻辑 403(兑换接口不改)。"""
    _seed(store, "tx-1", HX, user_id=TEST_USER_ID)
    await _post(client, _body([_deep_item("tx-1", Y)]), headers=auth_headers)
    resp = await client.post("/api/entitlement/redeem", headers=auth_headers, json={
        "transaction_id": "tx-1",
        "product_id": "com.qicompass.deep_analysis.single",
        "content_hash": HX, "module": "bazi_deep", "user_local_id": LOCAL_ID,
    })
    assert resp.status_code == 403, resp.text


# ---------- 请求校验 ----------

def _bad_payloads() -> dict[str, dict]:
    no_offset = _deep_item("tx-1", Y)
    del no_offset["birth"]["utc_offset_seconds"]       # 新接口没有旧客户端:必须带偏移
    hour_unknown = _deep_item("tx-1", Y)
    hour_unknown["birth"]["hour_known"] = False        # 时辰未知 / 日柱歧义盘不可改绑
    return {
        "no_offset": _body([no_offset]),
        "hour_unknown": _body([hour_unknown]),
        "dup_tx": _body([_deep_item("tx-1", Y), _deep_item("tx-1", Z)]),
        "too_many": _body([_deep_item(f"tx-{i}", Y) for i in range(11)]),
        "empty_items": _body([]),
        # 深度解析却带了 birth_b;合盘缺 birth_b / compat_context 同理
        "shape_mismatch": _body([{"transaction_id": "tx-1", "module": "bazi_deep",
                                  "birth": _wire(Y), "birth_b": _wire(Z)}]),
        "compat_without_partner": _body([
            {"transaction_id": "tx-1", "module": "compatibility", "birth": _wire(A)}]),
        "blank_local_id": _body([_deep_item("tx-1", Y)], local_id="   "),
    }


@pytest.mark.parametrize("label", sorted(_bad_payloads()))
async def test_request_validation_422(client, store, label):
    resp = await _post(client, _bad_payloads()[label])
    assert resp.status_code == 422, resp.text


# ---------- 事务:判定后状态又变 → 整批回滚 ----------

def _rebind_rows(store, tx: str) -> list[tuple]:
    conn = sqlite3.connect(store._db_path)
    try:
        return conn.execute(
            "SELECT from_hash, to_hash, rebound_at, reverted_at "
            "FROM entitlement_rebind WHERE transaction_id=?", (tx,)).fetchall()
    finally:
        conn.close()


def _stale_store(store, stale_tx: str):
    """子类:把 stale_tx 那一项「判定时的绑定」改成不存在的值——模拟判定与落库之间
    被别处改过(生产里 BEGIN IMMEDIATE 挡住了这种交错,只能这样注入)。"""
    class _Stale(store.__class__):
        def _rebind_evaluate(self, conn, item, owner):
            result = super()._rebind_evaluate(conn, item, owner)
            if item["transaction_id"] == stale_tx:
                result["current_hash"] = "stale-hash"
            return result
    return _Stale(store._db_path)


def test_store_rolls_back_writes_made_before_a_conflicting_item(tmp_entitlement_store):
    """第 1 项已落库(权益行 + 改绑记录都写了),第 2 项落库时 WHERE 不命中:
    抛错,且第 1 项已写的两处都被 ROLLBACK 撤掉——证明的是回滚,不只是「没写」。"""
    store = tmp_entitlement_store
    _seed(store, "tx-1", HX)
    _seed(store, "tx-2", HX)

    with pytest.raises(RebindConflictError, match="整批未写入"):
        _stale_store(store, "tx-2").rebind(
            [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HY},
             {"transaction_id": "tx-2", "module": "bazi_deep", "target_hash": HZ}],
            dry_run=False, owner=RebindOwner(user_id=None, user_local_id=LOCAL_ID),
            now_iso=NOW)
    assert _bound_hash(store, "tx-1") == HX
    assert _bound_hash(store, "tx-2") == HX
    assert _rebind_rows(store, "tx-1") == [] and _rebind_rows(store, "tx-2") == []
    # 回滚后连接已关、写锁已释放:正常再提交一次能成功(锁没被泄漏的事务占着)
    assert store.rebind(
        [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HY}],
        dry_run=False, owner=RebindOwner(user_id=None, user_local_id=LOCAL_ID),
        now_iso=NOW)[0]["status"] == "rebound"


def test_store_conflict_on_first_item_writes_nothing_and_closes_connection(
        tmp_entitlement_store):
    """冲突项排在第一位:后面本可转的项一笔都不写;抛错后连接一定关闭。"""
    store = tmp_entitlement_store
    _seed(store, "tx-1", HX)
    _seed(store, "tx-2", HX)
    with pytest.raises(RebindConflictError, match="整批未写入"):
        _stale_store(store, "tx-1").rebind(
            [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HY},
             {"transaction_id": "tx-2", "module": "bazi_deep", "target_hash": HZ}],
            dry_run=False, owner=RebindOwner(user_id=None, user_local_id=LOCAL_ID),
            now_iso=NOW)
    assert _bound_hash(store, "tx-1") == HX
    assert _bound_hash(store, "tx-2") == HX
    assert _rebind_rows(store, "tx-1") == [] and _rebind_rows(store, "tx-2") == []


def test_store_duplicate_transaction_ids_cannot_double_rebind(tmp_entitlement_store):
    """绕过接口的重复校验、直接对 store 传重复 transaction_id:
    第 2 份的 UPDATE 不再命中判定时的 hash → 冲突、整批回滚(首次转移 / 改回两种都锁)。"""
    owner = RebindOwner(user_id=None, user_local_id=LOCAL_ID)
    dup = [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HY}] * 2
    _seed(tmp_entitlement_store, "tx-1", HX)
    with pytest.raises(RebindConflictError, match="整批未写入"):
        tmp_entitlement_store.rebind(dup, dry_run=False, owner=owner, now_iso=NOW)
    assert _bound_hash(tmp_entitlement_store, "tx-1") == HX
    assert _rebind_rows(tmp_entitlement_store, "tx-1") == []

    # 已改绑到 Y 之后,拿「改回 X」重复两份:改回也只可能生效一次
    tmp_entitlement_store.rebind(dup[:1], dry_run=False, owner=owner, now_iso=NOW)
    revert_dup = [
        {"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HX}] * 2
    with pytest.raises(RebindConflictError, match="整批未写入"):
        tmp_entitlement_store.rebind(revert_dup, dry_run=False, owner=owner, now_iso=NOW)
    assert _bound_hash(tmp_entitlement_store, "tx-1") == HY  # 回滚到「绑在 Y、未改回」
    assert _rebind_rows(tmp_entitlement_store, "tx-1") == [(HX, HY, NOW, None)]


def test_concurrent_rebinds_of_one_purchase_only_one_lands(tmp_entitlement_store):
    """真实两连接同时改绑同一笔(上面几条是子类注入,这里走真正的 BEGIN IMMEDIATE):
    无论谁先拿到写锁,后到的都在锁后**重新判定**——看不到 movable,只能 already_rebound。
    一笔购买最终只落一次转移、只有一行改绑记录(每笔购买最多两张盘)。"""
    import threading

    _seed(tmp_entitlement_store, "tx-1", HX)
    owner = RebindOwner(user_id=None, user_local_id=LOCAL_ID)
    barrier = threading.Barrier(2)
    outcomes: dict[str, list[dict]] = {}

    def run(name: str, target: str) -> None:
        # 各开一个 store:生产里每个请求是各自的新连接
        store = tmp_entitlement_store.__class__(tmp_entitlement_store._db_path)
        barrier.wait(timeout=5)
        outcomes[name] = store.rebind(
            [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": target}],
            dry_run=False, owner=owner, now_iso=NOW)

    threads = [
        threading.Thread(target=run, args=("to_y", HY)),
        threading.Thread(target=run, args=("to_z", HZ)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert set(outcomes) == {"to_y", "to_z"}  # 两个请求都跑完,没有一个卡死在锁上

    statuses = {name: outcomes[name][0]["status"] for name in outcomes}
    assert sorted(statuses.values()) == ["already_rebound", "rebound"], statuses
    winner = next(name for name, st in statuses.items() if st == "rebound")
    bound = {"to_y": HY, "to_z": HZ}[winner]
    assert _bound_hash(tmp_entitlement_store, "tx-1") == bound
    assert _rebind_rows(tmp_entitlement_store, "tx-1") == [(HX, bound, NOW, None)]


def test_concurrent_identical_rebinds_are_idempotent(tmp_entitlement_store):
    """同一目标并发重试(网络重发的形态):两次都返回 rebound,只落一行改绑记录。"""
    import threading

    _seed(tmp_entitlement_store, "tx-1", HX)
    owner = RebindOwner(user_id=None, user_local_id=LOCAL_ID)
    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def run() -> None:
        store = tmp_entitlement_store.__class__(tmp_entitlement_store._db_path)
        barrier.wait(timeout=5)
        status = store.rebind(
            [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HY}],
            dry_run=False, owner=owner, now_iso=NOW)[0]["status"]
        with lock:
            results.append(status)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert sorted(results) == ["rebound", "rebound"], results
    assert _bound_hash(tmp_entitlement_store, "tx-1") == HY
    assert _rebind_rows(tmp_entitlement_store, "tx-1") == [(HX, HY, NOW, None)]


# ---------- 日志脱敏 ----------

async def test_logs_mask_local_id_and_hash(client, store, caplog):
    _seed(store, "tx-1", HX)
    with caplog.at_level(logging.INFO, logger="app.api.entitlement"):
        await _post(client, _body([_deep_item("tx-1", Y)]))
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert LOCAL_ID[:8] in text and LOCAL_ID not in text       # 只记前 8 位
    assert HX[:12] in text and HX not in text                   # hash 只记前 12 位
    assert HY[:12] in text and HY not in text                   # 目标 hash 同样只记前 12 位
    assert "1990-03-15" not in text                            # 出生时间不进日志
    assert "status=rebound" in text
    assert "entitlement.rebind.ok" in text


# ---------- 响应模型与判定模块的状态取值:单一来源锁 ----------

def test_response_status_literal_matches_rebind_module():
    """RebindStatus(响应模型)与 ALL_STATUSES(判定模块)是同一组字符串的两份声明。

    必须锁住:响应模型在 store **COMMIT 之后**才构造——判定模块加了新状态而这里没跟上,
    RebindItemResult 校验会抛错变 500,但库已经写了(客户端看到失败,重试才拿到 rebound)。
    """
    from typing import get_args

    from app.entitlement.rebind import ALL_STATUSES, COMMITTABLE
    from app.models.entitlement import RebindStatus

    assert set(get_args(RebindStatus)) == set(ALL_STATUSES)
    assert COMMITTABLE <= set(ALL_STATUSES)


# ---------- 权益表因旧 schema 被丢弃重建时,改绑记录跟着丢 ----------

def test_legacy_schema_rebuild_drops_orphaned_rebind_rows(tmp_entitlement_store):
    """init_schema 发现 entitlement 是旧 schema(列不齐)会 DROP 重建——改绑记录的行靠
    同一 transaction_id 的权益行归属,权益表一重建它们就是孤儿:限次对不上任何购买,
    from_hash / to_hash(可穷举还原出生信息)却留在库里。必须一并丢弃。
    schema 正常时改绑记录不动。
    """
    from app.entitlement.store import _EXPECTED_COLUMNS

    store = tmp_entitlement_store
    _seed(store, "tx-1", HX)
    store.rebind(
        [{"transaction_id": "tx-1", "module": "bazi_deep", "target_hash": HY}],
        dry_run=False, owner=RebindOwner(user_id=None, user_local_id=LOCAL_ID), now_iso=NOW)
    # schema 没变:重复 init_schema 不动改绑记录
    store.init_schema()
    assert _rebind_rows(store, "tx-1") == [(HX, HY, NOW, None)]

    # 换成旧 schema(缺列)→ init_schema 丢弃重建权益表,改绑记录随之清空
    conn = sqlite3.connect(store._db_path)
    try:
        conn.execute("DROP TABLE entitlement")
        conn.execute(
            "CREATE TABLE entitlement (transaction_id TEXT PRIMARY KEY, product_id TEXT)")
        conn.commit()
    finally:
        conn.close()
    store.init_schema()
    conn = sqlite3.connect(store._db_path)
    try:
        columns = {str(col[1]) for col in conn.execute("PRAGMA table_info(entitlement)")}
        left = conn.execute("SELECT transaction_id FROM entitlement_rebind").fetchall()
    finally:
        conn.close()
    assert columns == _EXPECTED_COLUMNS
    assert left == []
