"""云同步的替换记录(TASK-32.5):/api/sync/replace + push / pull 配套 + 删号。

用户在设备上改出生信息 / 补时辰后,旧盘被新盘替换:旧盘下云,别的设备既拉不到它、
也不会把它推回来(此前:旧盘留在云端,设备 B 拉取后新旧两张盘都被关联,下次 push
还会把旧盘写回云端)。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from app.errors import InterpretationCacheError
from app.sync.store import UserChartSyncStore
# 复用删号测试的夹具:shared_db(含全部表的单文件库)
from tests.test_account_deletion import shared_db  # noqa: F401

USER = "user-replace-001"
OTHER = "user-other-002"

X, Y, Z, W = "a" * 64, "b" * 64, "c" * 64, "d" * 64


def _push(store: UserChartSyncStore, user_id: str, *hashes: str) -> list:
    """模拟 push:与路由相同,逐条走 upsert_unless_replaced,返回各条结果(None = 被跳过)。"""
    return [
        store.upsert_unless_replaced(
            user_id=user_id, content_hash=h, alias="我", schema_version=1,
            birth_solar_time="1990-03-15T14:05:56", gender="male",
            city_longitude=116.4, city_timezone="Asia/Shanghai",
            zi_hour_rule="zi_next_day", calc_rule_snapshot="snAPsh0t==",
            payload="{}", created_at="2026-08-15T00:00:00+00:00")
        for h in hashes
    ]


def _chart(content_hash: str, alias: str = "我") -> dict:
    return {
        "content_hash": content_hash, "alias": alias, "schema_version": 1,
        "birth_solar_time": "1990-03-15T14:05:56+08:00", "gender": "male",
        "city_longitude": 116.4, "city_timezone": "Asia/Shanghai",
        "zi_hour_rule": "zi_next_day", "calc_rule_snapshot_base64": "snAPsh0t==",
        "payload_json": '{"pillars": {}}', "created_at": "2026-08-15T00:00:00+00:00",
    }


def _seed(store: UserChartSyncStore, user_id: str, *hashes: str) -> None:
    for h in hashes:
        store.upsert(user_id=user_id, content_hash=h, alias="我", schema_version=1,
                     birth_solar_time="1990-03-15T14:05:56", gender="male",
                     city_longitude=116.4, city_timezone="Asia/Shanghai",
                     zi_hour_rule="zi_next_day", calc_rule_snapshot="snAPsh0t==",
                     payload="{}", created_at="2026-08-15T00:00:00+00:00")


def _cloud(store: UserChartSyncStore, user_id: str) -> set[str]:
    return {c.content_hash for c in store.list_by_user(user_id)}


def _records(store: UserChartSyncStore, user_id: str) -> dict[str, str]:
    """{old_hash: new_hash}(同一 old_hash 多行时后者覆盖——不应发生,PK 保证)。"""
    return {r.old_hash: r.new_hash for r in store.list_replacements(user_id)}


# ---------- store 层 ----------

@pytest.fixture
def store(tmp_path) -> UserChartSyncStore:
    s = UserChartSyncStore(str(tmp_path / "sync.db"))
    s.init_schema()
    return s


def test_replace_removes_old_chart_and_records_it(store):
    _seed(store, USER, X, Y)
    record = store.replace(user_id=USER, old_hash=X, new_hash=Y)
    assert (record.old_hash, record.new_hash, record.user_id) == (X, Y, USER)
    assert _cloud(store, USER) == {Y}
    assert _records(store, USER) == {X: Y}
    assert [r.old_hash for r in store.list_replacements(USER)] == [X]


def test_replay_is_idempotent(store):
    _seed(store, USER, X, Y)
    store.replace(user_id=USER, old_hash=X, new_hash=Y)
    first = store.list_replacements(USER)[0]
    second = store.replace(user_id=USER, old_hash=X, new_hash=Y)
    assert _records(store, USER) == {X: Y}
    assert len(store.list_replacements(USER)) == 1
    assert second.replaced_at >= first.replaced_at  # 覆盖为最新一次的时间


def test_chain_folds_x_to_y_then_y_to_z(store):
    """X→Y 再 Y→Z:记录变为 X→Z、Y→Z。"""
    _seed(store, USER, X, Y, Z)
    store.replace(user_id=USER, old_hash=X, new_hash=Y)
    store.replace(user_id=USER, old_hash=Y, new_hash=Z)
    assert _records(store, USER) == {X: Z, Y: Z}
    assert _cloud(store, USER) == {Z}


def test_switch_back_clears_the_old_tombstone(store):
    """X→Y 再 Y→X:只剩 Y→X;X 可以再被 push(不再是墓碑)。"""
    _seed(store, USER, X, Y)
    store.replace(user_id=USER, old_hash=X, new_hash=Y)
    store.replace(user_id=USER, old_hash=Y, new_hash=X)
    assert _records(store, USER) == {Y: X}
    assert _push(store, USER, X)[0] is not None   # X 不再是墓碑,可以再被 push
    assert _cloud(store, USER) == {X}


def test_replacement_is_scoped_to_the_user(store):
    _seed(store, USER, X)
    _seed(store, OTHER, X, Y)
    store.replace(user_id=USER, old_hash=X, new_hash=Y)
    assert _cloud(store, USER) == set()
    assert _cloud(store, OTHER) == {X, Y}       # 他人的同 hash 盘不动
    assert store.list_replacements(OTHER) == []
    assert _push(store, OTHER, X)[0] is not None  # 别人的墓碑不拦我 push 同一个 hash


def test_push_write_skips_replaced_chart_at_write_time(store):
    """push 的写入(upsert_unless_replaced):被替换的盘不写、返回 None;别的盘照常。"""
    _seed(store, USER, X)
    _seed(store, OTHER, Y)
    store.replace(user_id=USER, old_hash=X, new_hash=Y)
    skipped, written = _push(store, USER, X, Z)
    assert skipped is None and written is not None
    assert _cloud(store, USER) == {Z}
    assert _push(store, OTHER, X)[0] is not None  # 按用户隔离


def test_sqlite_error_midway_rolls_back_everything(store):
    """①–④ 之间任一语句抛 sqlite3.Error:抛原始异常,前面的步骤全部回滚。

    用临时触发器让第 ④ 步的写入失败(RAISE(ABORT) 只回滚该语句,事务仍开着——
    正是「必须自己 ROLLBACK」的路径)。
    """
    _seed(store, USER, W, X, Y)
    store.replace(user_id=USER, old_hash=W, new_hash=X)   # 制造一条待折叠的 W→X
    conn = sqlite3.connect(store._db_path)
    conn.execute(
        "CREATE TRIGGER boom BEFORE INSERT ON user_chart_replacement "
        "BEGIN SELECT RAISE(ABORT, 'boom'); END")
    conn.commit()
    conn.close()

    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        store.replace(user_id=USER, old_hash=X, new_hash=Y)
    # 第 ① 步的删除、第 ③ 步的折叠都没有留下痕迹
    assert _cloud(store, USER) == {X, Y}
    assert _records(store, USER) == {W: X}


def test_sqlite_error_in_upsert_unless_replaced_writes_nothing(store):
    """upsert_unless_replaced 写入失败:抛原始异常,不留下半行。"""
    conn = sqlite3.connect(store._db_path)
    conn.execute(
        "CREATE TRIGGER boom BEFORE INSERT ON user_chart_sync "
        "BEGIN SELECT RAISE(ABORT, 'boom'); END")
    conn.commit()
    conn.close()
    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        _push(store, USER, X)
    assert _cloud(store, USER) == set()


def test_pull_snapshot_reads_charts_and_replacements_together(store):
    """pull 用同一个读事务取两样:返回 (云端盘, 替换记录);没有数据的用户得到两个空列表。"""
    _seed(store, USER, X, Y)
    store.replace(user_id=USER, old_hash=X, new_hash=Y)
    charts, replacements = store.pull_snapshot(USER)
    assert [c.content_hash for c in charts] == [Y]
    assert [(r.old_hash, r.new_hash) for r in replacements] == [(X, Y)]
    assert store.pull_snapshot(OTHER) == ([], [])


def test_invariant_violation_rolls_back_everything(store, monkeypatch):
    """第 5 步的不变量不成立 → 抛错,且前面四步全部回滚(旧盘还在云上、没有写入记录)。"""
    _seed(store, USER, X, Y)
    calls: list = []

    def _broken(conn, user_id, new_hash):
        calls.append(new_hash)
        raise InterpretationCacheError("不变量被破坏(测试桩)")

    monkeypatch.setattr(
        UserChartSyncStore, "_assert_replacement_invariant", staticmethod(_broken))
    with pytest.raises(InterpretationCacheError, match="不变量"):
        store.replace(user_id=USER, old_hash=X, new_hash=Y)
    assert calls == [Y]                        # 确实走到了第 5 步
    assert _cloud(store, USER) == {X, Y}       # 第 1 步的删除被回滚
    assert _records(store, USER) == {}          # 第 4 步的写入被回滚


def test_invariant_check_detects_self_replacement(store):
    """真实的不变量检查:替换表里若出现 old_hash = new_hash 的行(不该有),它会抛错。"""
    conn = sqlite3.connect(store._db_path)
    conn.execute(
        "INSERT INTO user_chart_replacement (user_id, old_hash, new_hash, replaced_at) "
        "VALUES (?, ?, ?, '2026-12-13T00:00:00+00:00')", (USER, X, X))
    conn.commit()
    with pytest.raises(InterpretationCacheError, match="old_hash = new_hash"):
        UserChartSyncStore._assert_replacement_invariant(conn, USER, X)
    UserChartSyncStore._assert_replacement_invariant(conn, USER, Y)  # 别的 hash 不受影响
    UserChartSyncStore._assert_replacement_invariant(conn, OTHER, X)  # 别的用户不受影响
    conn.close()


# ---------- 接口层 ----------

@pytest.fixture
async def sync_client(interpret_client, tmp_path):
    """ASGI client:同步库换成临时库;播种一个账号(JWT sub),强登录路由要求账号存在。"""
    from app.auth.jwt_service import create_access_token
    from app.auth.user_store import UserStore
    from app.main import app

    sync_store = UserChartSyncStore(str(tmp_path / "sync_api.db"))
    sync_store.init_schema()
    users_db = str(tmp_path / "users.db")
    user_store = UserStore(users_db)
    user_store.init_schema()
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(users_db)
    for uid in (USER, OTHER):
        conn.execute(
            "INSERT INTO qicompass_user (id, provider, provider_user_id,"
            " email, created_at, last_login_at) VALUES (?,?,?,?,?,?)",
            (uid, "google", f"sub-{uid}", None, now, now))
    conn.commit()
    conn.close()

    saved_sync = app.state.user_chart_sync_store
    saved_users = getattr(app.state, "user_store", None)
    app.state.user_chart_sync_store = sync_store
    app.state.user_store = user_store
    try:
        yield interpret_client, sync_store, {"Authorization": f"Bearer {create_access_token(USER)}"}
    finally:
        app.state.user_chart_sync_store = saved_sync
        app.state.user_store = saved_users


async def test_pull_after_replace_excludes_old_chart_and_carries_replacements(sync_client):
    client, store, headers = sync_client
    _seed(store, USER, X, Y)
    resp = await client.post("/api/sync/replace", json={"old_hash": X, "new_hash": Y},
                             headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"user_id": USER, "old_hash": X, "new_hash": Y,
                           "replaced_at": resp.json()["replaced_at"]}

    pulled = await client.post("/api/sync/pull", headers=headers)
    assert pulled.status_code == 200, pulled.text
    body = pulled.json()
    assert [c["content_hash"] for c in body["charts"]] == [Y]
    assert body["replacements"] == [
        {"old_hash": X, "new_hash": Y, "replaced_at": resp.json()["replaced_at"]}]


async def test_push_skips_replaced_chart_and_lists_it(sync_client):
    """老设备把旧盘推回来:被跳过、列在 skipped_replaced 里,云上不出现旧盘。"""
    client, store, headers = sync_client
    _seed(store, USER, X, Y)
    await client.post("/api/sync/replace", json={"old_hash": X, "new_hash": Y},
                      headers=headers)

    resp = await client.post("/api/sync/push", headers=headers,
                             json={"charts": [_chart(X), _chart(Y), _chart(Z)]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["skipped_replaced"] == [X]
    assert body["upserted_count"] == 2
    assert _cloud(store, USER) == {Y, Z}


async def test_push_without_replacements_reports_empty_skip_list(sync_client):
    client, store, headers = sync_client
    resp = await client.post("/api/sync/push", headers=headers,
                             json={"charts": [_chart(X)]})
    assert resp.status_code == 200, resp.text
    assert resp.json()["skipped_replaced"] == []
    pulled = await client.post("/api/sync/pull", headers=headers)
    assert pulled.json()["replacements"] == []


async def test_switch_back_lets_x_be_pushed_again(sync_client):
    client, store, headers = sync_client
    _seed(store, USER, X, Y)
    await client.post("/api/sync/replace", json={"old_hash": X, "new_hash": Y},
                      headers=headers)
    await client.post("/api/sync/replace", json={"old_hash": Y, "new_hash": X},
                      headers=headers)
    resp = await client.post("/api/sync/push", headers=headers,
                             json={"charts": [_chart(X)]})
    assert resp.json()["skipped_replaced"] == []
    assert _cloud(store, USER) == {X}


async def test_chain_x_to_y_then_y_to_z_over_http(sync_client):
    client, store, headers = sync_client
    _seed(store, USER, X, Y, Z)
    for old, new in ((X, Y), (Y, Z)):
        resp = await client.post("/api/sync/replace", json={"old_hash": old, "new_hash": new},
                                 headers=headers)
        assert resp.status_code == 200, resp.text
    pulled = (await client.post("/api/sync/pull", headers=headers)).json()
    assert {r["old_hash"]: r["new_hash"] for r in pulled["replacements"]} == {X: Z, Y: Z}


async def test_replay_same_request_is_idempotent_over_http(sync_client):
    client, store, headers = sync_client
    _seed(store, USER, X, Y)
    bodies = []
    for _ in range(2):
        resp = await client.post("/api/sync/replace", json={"old_hash": X, "new_hash": Y},
                                 headers=headers)
        assert resp.status_code == 200, resp.text
        bodies.append(resp.json())
    first, second = bodies
    # 响应形状不变;replaced_at 是服务端写入时间,重放只会更新为不早于上一次的值
    assert {k: v for k, v in first.items() if k != "replaced_at"} == {
        "user_id": USER, "old_hash": X, "new_hash": Y}
    assert second["replaced_at"] >= first["replaced_at"]
    assert _records(store, USER) == {X: Y}
    assert len(store.list_replacements(USER)) == 1
    assert second["replaced_at"] == store.list_replacements(USER)[0].replaced_at


async def test_store_failure_is_500_not_swallowed(sync_client, monkeypatch):
    """store 抛非业务异常:不吞、不伪装成功——500 + 结构化错误码,记录没有写入。"""
    client, store, headers = sync_client
    _seed(store, USER, X, Y)

    def _boom(**_):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store, "replace", _boom)
    resp = await client.post("/api/sync/replace", json={"old_hash": X, "new_hash": Y},
                             headers=headers)
    assert resp.status_code == 500, resp.text
    assert resp.json()["error"]["code"] == "INTERPRETATION_CACHE_ERROR"
    assert _records(store, USER) == {}


async def test_replace_requires_login(sync_client):
    client, store, headers = sync_client
    resp = await client.post("/api/sync/replace", json={"old_hash": X, "new_hash": Y})
    assert resp.status_code == 401, resp.text


@pytest.mark.parametrize("label, body", [
    ("same", {"old_hash": X, "new_hash": X}),
    ("not_hex", {"old_hash": "z" * 64, "new_hash": Y}),
    ("uppercase", {"old_hash": "A" * 64, "new_hash": Y}),
    ("short", {"old_hash": "a" * 63, "new_hash": Y}),
    ("missing", {"old_hash": X}),
], ids=["same", "not_hex", "uppercase", "short", "missing"])
async def test_replace_validation_422(sync_client, label, body):
    client, store, headers = sync_client
    resp = await client.post("/api/sync/replace", json=body, headers=headers)
    assert resp.status_code == 422, resp.text
    assert _records(store, USER) == {}


async def test_replaced_hash_of_another_user_does_not_block_push(sync_client):
    """替换记录按用户隔离:别人的墓碑不影响我 push 同一个 hash。"""
    client, store, headers = sync_client
    store.replace(user_id=OTHER, old_hash=X, new_hash=Y)
    resp = await client.post("/api/sync/push", headers=headers, json={"charts": [_chart(X)]})
    assert resp.json()["skipped_replaced"] == []
    assert _cloud(store, USER) == {X}


# ---------- 删号 ----------

def test_account_deletion_removes_only_that_users_replacements(shared_db):
    from app.auth.account_deletion import delete_user_data

    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(shared_db)
    for uid in (USER, OTHER):
        conn.execute(
            "INSERT INTO qicompass_user (id, provider, provider_user_id,"
            " email, created_at, last_login_at) VALUES (?,?,?,?,?,?)",
            (uid, "google", f"sub-{uid}", None, now, now))
    conn.executemany(
        "INSERT INTO user_chart_replacement (user_id, old_hash, new_hash, replaced_at) "
        "VALUES (?,?,?,?)",
        [(USER, X, Y, now), (USER, Y, Z, now), (OTHER, X, Y, now)])
    conn.commit()
    conn.close()

    stats = delete_user_data(shared_db, USER)
    assert stats["user_chart_replacement"] == 2
    conn = sqlite3.connect(shared_db)
    left = conn.execute(
        "SELECT user_id, old_hash, new_hash FROM user_chart_replacement").fetchall()
    conn.close()
    assert left == [(OTHER, X, Y)]
