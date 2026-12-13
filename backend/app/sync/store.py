"""UserChartSync 表 SQLite Store(PR3.1)。

表结构:
- PK = id(服务端 UUID)
- UNIQUE(user_id, content_hash):同用户同命盘去重(content_hash 内容寻址)
- 包含 ChartSnapshot + UserSnapshotLink 合并字段(同步时一次往返)

策略(对齐 plan):
- 全量同步(不做 lastSyncAt 增量,v2 用户命盘少)
- 冲突解决 last-write-wins(updated_at 最新覆盖)
- UPSERT:INSERT OR REPLACE 或显式 SELECT+UPDATE

- 替换记录 user_chart_replacement(TASK-32.5):改出生信息 / 补时辰后旧盘被新盘
  替换,见 UserChartSyncStore:replace 写记录并把旧盘下云,upsert_unless_replaced
  让 push 跳过已被替换的盘,list_replacements 供 pull 下发

错误显式传播(对齐 entitlement/store.py + user_store.py):sqlite3 异常不吞。
"""

from __future__ import annotations

import logging
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from ..errors import InterpretationCacheError

logger = logging.getLogger(__name__)

# 建表语句(幂等,lifespan 启动时执行)
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_chart_sync (
    id                  TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL,
    content_hash        TEXT NOT NULL,
    alias               TEXT NOT NULL,
    schema_version      INTEGER NOT NULL,
    birth_solar_time    TEXT NOT NULL,
    gender              TEXT NOT NULL,
    city_longitude      REAL NOT NULL,
    city_timezone       TEXT,
    zi_hour_rule        TEXT NOT NULL,
    calc_rule_snapshot  TEXT NOT NULL,
    payload             TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    UNIQUE(user_id, content_hash)
);
"""

# 老库迁移:CREATE IF NOT EXISTS 不会给已存在的表补列,显式 ALTER(幂等)
MIGRATE_ADD_CITY_TIMEZONE_SQL = (
    "ALTER TABLE user_chart_sync ADD COLUMN city_timezone TEXT"
)

CREATE_INDEX_USER_SQL = """
CREATE INDEX IF NOT EXISTS idx_user_chart_sync_user
ON user_chart_sync(user_id);
"""

# 替换记录(TASK-32.5):用户在设备 A 改出生信息 / 补时辰后,旧盘在云端被新盘替换。
# - push:该用户已被替换的 old_hash 不再写入(老设备把旧盘推回来时跳过)
# - pull:返回全部替换记录,设备据此在本机做同样的替换(旧盘不再被别的设备拉下来)
# 一行 = 一次「旧盘 → 新盘」;同一 old_hash 再次被替换时覆盖(链条折叠见 replace)
CREATE_TABLE_REPLACEMENT_SQL = """
CREATE TABLE IF NOT EXISTS user_chart_replacement (
    user_id      TEXT NOT NULL,
    old_hash     TEXT NOT NULL,
    new_hash     TEXT NOT NULL,
    replaced_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, old_hash)
);
"""


@dataclass(frozen=True)
class UserChartSync:
    """user_chart_sync 行(只读)。"""

    id: str
    user_id: str
    content_hash: str
    alias: str
    schema_version: int
    birth_solar_time: str
    gender: str
    city_longitude: float
    city_timezone: str | None  # S02 契约;老数据 NULL
    zi_hour_rule: str
    calc_rule_snapshot: str  # Base64
    payload: str  # JSON 字符串
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ChartReplacement:
    """user_chart_replacement 行:某用户的一张旧盘被新盘替换(只读)。"""

    user_id: str
    old_hash: str
    new_hash: str
    replaced_at: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class UserChartSyncStore:
    """user_chart_sync 表 CRUD(对齐 entitlement/store.py + user_store.py 模式)。"""

    def __init__(self, db_path: str):
        self._db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def init_schema(self) -> None:
        """lifespan 启动时调用,幂等建表 + 老库补列。"""
        with self._connect() as conn:
            conn.execute(CREATE_TABLE_SQL)
            conn.execute(CREATE_INDEX_USER_SQL)
            conn.execute(CREATE_TABLE_REPLACEMENT_SQL)
            cols = {r[1] for r in conn.execute(
                "PRAGMA table_info(user_chart_sync)")}
            if "city_timezone" not in cols:
                conn.execute(MIGRATE_ADD_CITY_TIMEZONE_SQL)

    def upsert(
        self,
        *,
        user_id: str,
        content_hash: str,
        alias: str,
        schema_version: int,
        birth_solar_time: str,
        gender: str,
        city_longitude: float,
        city_timezone: str | None,
        zi_hour_rule: str,
        calc_rule_snapshot: str,
        payload: str,
        created_at: str,
    ) -> UserChartSync:
        """按 (user_id, content_hash) upsert。

        - 不存在 → 插入新行(id 服务端 UUID,updated_at = now)
        - 已存在 → 更新所有字段(包括 alias / payload),updated_at = now
          created_at 保持原值(客户端首次创建时间)
        - **不查替换记录**:线上 push 走 upsert_unless_replaced;本方法只给测试播种等
          不需要墓碑检查的场合用

        Returns:
            UserChartSync(upsert 后的最终状态)
        """
        now = _now_iso()
        with self._connect() as conn:
            return self._upsert_row(
                conn, user_id=user_id, content_hash=content_hash, alias=alias,
                schema_version=schema_version, birth_solar_time=birth_solar_time,
                gender=gender, city_longitude=city_longitude,
                city_timezone=city_timezone, zi_hour_rule=zi_hour_rule,
                calc_rule_snapshot=calc_rule_snapshot, payload=payload,
                created_at=created_at, now=now)

    @staticmethod
    def _upsert_row(conn: sqlite3.Connection, *, user_id: str, content_hash: str,
                    alias: str, schema_version: int, birth_solar_time: str,
                    gender: str, city_longitude: float, city_timezone: str | None,
                    zi_hour_rule: str, calc_rule_snapshot: str, payload: str,
                    created_at: str, now: str) -> UserChartSync:
        """在给定连接上按 (user_id, content_hash) 插入或更新(upsert / upsert_unless_replaced 共用)。"""
        existing = conn.execute(
            "SELECT * FROM user_chart_sync WHERE user_id=? AND content_hash=?",
            (user_id, content_hash),
        ).fetchone()

        if existing is None:
            new_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO user_chart_sync
                   (id, user_id, content_hash, alias, schema_version,
                    birth_solar_time, gender, city_longitude,
                    city_timezone, zi_hour_rule,
                    calc_rule_snapshot, payload, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (new_id, user_id, content_hash, alias, schema_version,
                 birth_solar_time, gender, city_longitude,
                 city_timezone, zi_hour_rule,
                 calc_rule_snapshot, payload, created_at, now),
            )
            return UserChartSync(
                id=new_id, user_id=user_id, content_hash=content_hash,
                alias=alias, schema_version=schema_version,
                birth_solar_time=birth_solar_time, gender=gender,
                city_longitude=city_longitude, city_timezone=city_timezone,
                zi_hour_rule=zi_hour_rule,
                calc_rule_snapshot=calc_rule_snapshot, payload=payload,
                created_at=created_at, updated_at=now,
            )
        else:
            # 保留 created_at(客户端首次创建时间),更新其他字段 + updated_at
            conn.execute(
                """UPDATE user_chart_sync SET
                     alias=?, schema_version=?, birth_solar_time=?,
                     gender=?, city_longitude=?, city_timezone=?, zi_hour_rule=?,
                     calc_rule_snapshot=?, payload=?, updated_at=?
                   WHERE user_id=? AND content_hash=?""",
                (alias, schema_version, birth_solar_time,
                 gender, city_longitude, city_timezone, zi_hour_rule,
                 calc_rule_snapshot, payload, now,
                 user_id, content_hash),
            )
            return UserChartSync(
                id=existing["id"], user_id=user_id, content_hash=content_hash,
                alias=alias, schema_version=schema_version,
                birth_solar_time=birth_solar_time, gender=gender,
                city_longitude=city_longitude, city_timezone=city_timezone,
                zi_hour_rule=zi_hour_rule,
                calc_rule_snapshot=calc_rule_snapshot, payload=payload,
                created_at=existing["created_at"], updated_at=now,
            )

    def list_by_user(self, user_id: str) -> list[UserChartSync]:
        """按 user_id 查所有命盘(created_at ASC)。"""
        with self._connect() as conn:
            return self._select_charts(conn, user_id)

    @staticmethod
    def _select_charts(conn: sqlite3.Connection, user_id: str) -> list[UserChartSync]:
        rows = conn.execute(
            "SELECT * FROM user_chart_sync WHERE user_id=? "
            "ORDER BY created_at ASC",
            (user_id,),
        ).fetchall()
        return [
            UserChartSync(
                id=r["id"], user_id=r["user_id"], content_hash=r["content_hash"],
                alias=r["alias"], schema_version=r["schema_version"],
                birth_solar_time=r["birth_solar_time"], gender=r["gender"],
                city_longitude=r["city_longitude"],
                city_timezone=r["city_timezone"], zi_hour_rule=r["zi_hour_rule"],
                calc_rule_snapshot=r["calc_rule_snapshot"], payload=r["payload"],
                created_at=r["created_at"], updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def pull_snapshot(
        self, user_id: str,
    ) -> tuple[list[UserChartSync], list[ChartReplacement]]:
        """pull 用:同一个读事务里取云端盘 + 替换记录,二者是一个一致的快照。

        分两次读会错位:盘先读到旧盘 X,随后别的设备调了 replace,替换记录里已有
        X→Y——这一次 pull 就既下发 X、又下发它的替换记录,与「旧盘不在 charts 里」
        的保证矛盾。

        Raises:
            sqlite3.Error: 读失败(不吞)
        """
        with self._transaction("BEGIN") as conn:
            return self._select_charts(conn, user_id), self._select_replacements(conn, user_id)

    def count_by_user(self, user_id: str) -> int:
        """统计 user 命盘数量(/api/sync/push 响应用)。"""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM user_chart_sync WHERE user_id=?",
                (user_id,),
            ).fetchone()
        return int(row["cnt"])

    # ---------- 替换记录(TASK-32.5)----------

    def replace(self, *, user_id: str, old_hash: str, new_hash: str) -> ChartReplacement:
        """记录「旧盘被新盘替换」,并在一个事务里按序做五件事:

        1. 删 user_chart_sync 里该用户的 old_hash 行(旧盘下云)
        2. 删该用户 old_hash = new_hash 的替换记录——「改回来」的情况:之前被替换掉的盘
           重新成为当前盘,不能再当墓碑
        3. 把该用户 new_hash = 本次 old_hash 的记录改指向本次的 new_hash,折叠链条:
           先 W→X、再 X→Y,结果是 W→Y、X→Y
        4. 写入或覆盖 old_hash → new_hash
        5. 断言该用户没有 old_hash = new_hash 的行(第 2 步删过,这里只是不变量;
           不成立就抛错回滚)

        同一请求重放,结果不变。

        Args:
            user_id: 当前登录用户(JWT sub)
            old_hash / new_hash: 64 位小写十六进制且不相同(请求模型已校验)

        Raises:
            InterpretationCacheError: 不变量不成立(整批回滚)
            sqlite3.Error: 读写失败(不吞,事务回滚)
        """
        now = _now_iso()
        with self._transaction("BEGIN IMMEDIATE") as conn:
            conn.execute(
                "DELETE FROM user_chart_sync WHERE user_id=? AND content_hash=?",
                (user_id, old_hash))
            conn.execute(
                "DELETE FROM user_chart_replacement WHERE user_id=? AND old_hash=?",
                (user_id, new_hash))
            # 指向旧盘的记录(W→X)改指向本次的新盘(→Y);replaced_at 保留原值
            # (它记的是 W 被替换的时间)
            conn.execute(
                "UPDATE user_chart_replacement "
                "SET new_hash=? WHERE user_id=? AND new_hash=?",
                (new_hash, user_id, old_hash))
            conn.execute(
                "INSERT INTO user_chart_replacement "
                "(user_id, old_hash, new_hash, replaced_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(user_id, old_hash) DO UPDATE SET "
                "new_hash=excluded.new_hash, replaced_at=excluded.replaced_at",
                (user_id, old_hash, new_hash, now))
            self._assert_replacement_invariant(conn, user_id, new_hash)
        return ChartReplacement(
            user_id=user_id, old_hash=old_hash, new_hash=new_hash, replaced_at=now)

    @contextmanager
    def _transaction(self, begin: str):
        """一个显式事务:写用 BEGIN IMMEDIATE(多步原子 / 先查后写),读快照用 BEGIN。

        正常退出 COMMIT。异常时:事务还活着才 ROLLBACK(语句失败时 SQLite 可能已自动
        回滚,再 ROLLBACK 只会报「没有活动事务」),ROLLBACK 自身失败只记日志——两种
        情况下都把**原始**异常原样向上抛。BEGIN 本身失败(锁超时)时还没有事务,
        异常直接穿出,连接照常关闭。
        """
        # isolation_level=None:关掉 sqlite3 模块的隐式事务,BEGIN / COMMIT 全由这里管
        conn = sqlite3.connect(self._db_path, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(begin)
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        logger.warning(
                            "sync.store.rollback_failed(回滚失败,保留原始异常)")
                raise
        finally:
            conn.close()

    def upsert_unless_replaced(
        self,
        *,
        user_id: str,
        content_hash: str,
        alias: str,
        schema_version: int,
        birth_solar_time: str,
        gender: str,
        city_longitude: float,
        city_timezone: str | None,
        zi_hour_rule: str,
        calc_rule_snapshot: str,
        payload: str,
        created_at: str,
    ) -> UserChartSync | None:
        """同 upsert,但该 (user_id, content_hash) 已被替换时**不写**,返回 None。

        墓碑检查与写入在同一个写事务里(TASK-32.5):push 若「先查墓碑再逐条写」,
        中间有别的设备调 replace 时,刚被替换的旧盘会被写回云端;而 push 只是不写、
        不会删云端已有的行,这条旧盘就会一直留在云端,新设备拉得到。

        Raises:
            sqlite3.Error: 读写失败(不吞,事务回滚)
        """
        with self._transaction("BEGIN IMMEDIATE") as conn:
            replaced = conn.execute(
                "SELECT 1 FROM user_chart_replacement "
                "WHERE user_id=? AND old_hash=?",
                (user_id, content_hash),
            ).fetchone()
            if replaced is not None:
                return None
            return self._upsert_row(
                conn, user_id=user_id, content_hash=content_hash, alias=alias,
                schema_version=schema_version, birth_solar_time=birth_solar_time,
                gender=gender, city_longitude=city_longitude,
                city_timezone=city_timezone, zi_hour_rule=zi_hour_rule,
                calc_rule_snapshot=calc_rule_snapshot, payload=payload,
                created_at=created_at, now=_now_iso())

    @staticmethod
    def _assert_replacement_invariant(conn: sqlite3.Connection, user_id: str,
                                      new_hash: str) -> None:
        """第 5 步:该用户不得有 old_hash = new_hash 的替换记录。

        第 2 步已删过这类记录,这里是事务内的事后校验;不成立说明前面的步骤有 bug,
        抛错让整个事务回滚(不放行一个自相矛盾的替换表)。
        """
        broken = conn.execute(
            "SELECT 1 FROM user_chart_replacement "
            "WHERE user_id=? AND old_hash=? LIMIT 1",
            (user_id, new_hash),
        ).fetchone()
        if broken:
            raise InterpretationCacheError(
                "同步替换的不变量不成立(存在 old_hash = new_hash 的替换记录),整批回滚")

    def list_replacements(self, user_id: str) -> list[ChartReplacement]:
        """该用户的全部替换记录(replaced_at 升序)。"""
        with self._connect() as conn:
            return self._select_replacements(conn, user_id)

    @staticmethod
    def _select_replacements(conn: sqlite3.Connection, user_id: str) -> list[ChartReplacement]:
        rows = conn.execute(
            "SELECT user_id, old_hash, new_hash, replaced_at "
            "FROM user_chart_replacement WHERE user_id=? "
            "ORDER BY replaced_at ASC",
            (user_id,),
        ).fetchall()
        return [
            ChartReplacement(
                user_id=r["user_id"], old_hash=r["old_hash"],
                new_hash=r["new_hash"], replaced_at=r["replaced_at"],
            )
            for r in rows
        ]
