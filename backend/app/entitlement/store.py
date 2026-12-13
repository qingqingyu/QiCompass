"""Entitlement 表 SQLite Store(对齐 ai/cache.py 模式)。

表结构(对齐 MONETIZATION.md §后端 SQLite):
- PK = transaction_id(Apple JWS transactionId,全局唯一)
- module 字段存**基础名**(bazi_deep / compatibility),不存 _free/_paid
  因为 entitlement 是"用户买过该命盘付费内容",与具体 prompt 版本无关
- is_active:退款 / 撤销后置 0
- refunded_at / revoked_at:记录 deactivate 原因和时间

错误显式传播(口径同 ai/cache.py 模块 docstring):
- sqlite3 异常不吞,向上抛 → 路由层包成 BaziError(500)
- insert 用 INSERT OR IGNORE 幂等(并发 redeem 不炸)
- deactivate 用 WHERE is_active=1 幂等(重复 webhook 不重复扣)

线程池策略:同步 sqlite3,每次操作短连接,路由层 run_in_threadpool 调用。
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any, Literal

from ..errors import RebindConflictError
from .rebind import (
    COMMITTABLE, MOVABLE, REBOUND, REVERTIBLE, RebindOwner, evaluate_status,
)

logger = logging.getLogger(__name__)

# 建表语句(幂等,lifespan 启动时执行)
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS entitlement (
    transaction_id         TEXT PRIMARY KEY,
    product_id             TEXT NOT NULL,
    content_hash           TEXT NOT NULL,
    module                 TEXT NOT NULL,
    user_local_id          TEXT NOT NULL,
    purchased_at           TEXT NOT NULL,
    original_purchase_date TEXT NOT NULL,
    is_active              INTEGER NOT NULL DEFAULT 1,
    refunded_at            TEXT,
    revoked_at             TEXT,
    user_id                TEXT,
    environment            TEXT
);
"""

# 权益改绑记录(TASK-32.4 / D1 补充):一笔购买只能有一行,即只能改绑一次。
# reverted_at 非空 = 已改回最初绑定的盘,整笔冻结,不能再转到任何盘。
# from_hash / to_hash 可穷举还原出生信息:删号时与 entitlement 行同款匿名化
# (app/auth/account_deletion.py)。建在权益表所在的同一个 SQLite 文件里——
# 改绑的「更新权益行 + 写改绑记录」必须在一个事务里完成。
CREATE_TABLE_REBIND_SQL = """
CREATE TABLE IF NOT EXISTS entitlement_rebind (
    transaction_id         TEXT PRIMARY KEY,
    from_hash              TEXT NOT NULL,
    to_hash                TEXT NOT NULL,
    rebound_at             TEXT NOT NULL,
    reverted_at            TEXT
);
"""

CREATE_INDEX_LOOKUP_SQL = """
CREATE INDEX IF NOT EXISTS idx_entitlement_lookup
ON entitlement(content_hash, module, is_active);
"""

CREATE_INDEX_USER_SQL = """
CREATE INDEX IF NOT EXISTS idx_entitlement_user
ON entitlement(user_local_id, is_active);
"""

# PR2.5:新增 user_id 字段索引(登录用户查询走 user_id 优先)
CREATE_INDEX_USER_ID_SQL = """
CREATE INDEX IF NOT EXISTS idx_entitlement_user_id
ON entitlement(user_id, is_active);
"""

# 列集合校验:旧表 schema 不匹配时丢弃(策略同 ai/cache.py 的 _drop_legacy_cache_if_needed)
# 注:entitlement 表是 M2 新建的,无 legacy;但保留校验防御未来 schema 演化
# PR2.5 加 user_id 字段(老表 schema 不含 user_id,_drop_legacy 会触发重建 —
# 但我们改用 ALTER TABLE 增量加 user_id 字段避免丢数据,见 _add_user_id_column_if_needed)
_EXPECTED_COLUMNS = frozenset({
    "transaction_id", "product_id", "content_hash", "module", "user_local_id",
    "purchased_at", "original_purchase_date", "is_active",
    "refunded_at", "revoked_at", "user_id", "environment",
})


def _drop_legacy_entitlement_if_needed(conn: sqlite3.Connection) -> None:
    """旧表 schema 不匹配(缺列/多列)时丢弃。

    entitlement 表是 M2 全新表,首次启动无 legacy,但保留校验防御未来字段演化。
    与 ai/cache.py 的 _drop_legacy_cache_if_needed 策略一致:不冒险 migrate,直接 DROP 重建。

    改绑记录 entitlement_rebind(TASK-32.4)跟着一起丢:它的行靠同一 transaction_id 的权益行
    归属,权益表一重建这些行就成了孤儿——改绑限次对不上任何购买,from_hash / to_hash 却
    留在库里(可穷举还原出生信息,删号时正是为此把它们匿名化)。
    """
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='entitlement'"
    ).fetchone()
    if row is None:
        return
    columns = {
        str(col[1])
        for col in conn.execute("PRAGMA table_info(entitlement)").fetchall()
    }
    if columns != _EXPECTED_COLUMNS:
        conn.execute("DROP TABLE entitlement")
        conn.execute("DROP TABLE IF EXISTS entitlement_rebind")


def _add_user_id_column_if_needed(conn: sqlite3.Connection) -> None:
    """PR2.5:老表(无 user_id 字段)增量加列,避免 DROP 丢数据。

    首次 PR2.5 部署时 entitlement 表已存在(无 user_id 字段),_drop_legacy 触发
    会丢用户购买数据。本函数先 ALTER TABLE ADD COLUMN user_id TEXT(默认 NULL),
    然后 _EXPECTED_COLUMNS 校验通过,避免 DROP。

    新表(本 commit 后)CREATE TABLE 已含 user_id,此函数无操作。
    """
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='entitlement'"
    ).fetchone()
    if row is None:
        return
    columns = {
        str(col[1])
        for col in conn.execute("PRAGMA table_info(entitlement)").fetchall()
    }
    if "user_id" not in columns:
        conn.execute("ALTER TABLE entitlement ADD COLUMN user_id TEXT")


def _add_environment_column_if_needed(conn: sqlite3.Connection) -> None:
    """TASK-02(2026-11-01):老表(无 environment 字段)增量加列。

    语义同 _add_user_id_column_if_needed:先 ALTER 避免 _drop_legacy 把
    带购买数据的老表 DROP 掉。environment 记录交易来源环境
    (production / sandbox),对账时排除沙盒(App Review / TestFlight)
    记录用;老行为 NULL(未知环境,不猜)。
    """
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='entitlement'"
    ).fetchone()
    if row is None:
        return
    columns = {
        str(col[1])
        for col in conn.execute("PRAGMA table_info(entitlement)").fetchall()
    }
    if "environment" not in columns:
        try:
            conn.execute("ALTER TABLE entitlement ADD COLUMN environment TEXT")
        except sqlite3.OperationalError as e:
            # 多 worker 并发启动竞态(run.sh 默认 WEB_CONCURRENCY=2):
            # 另一进程刚加完列,本进程的 ALTER 撞 "duplicate column name"。
            # 重查 PRAGMA 验证列已在场 = 收敛成功(显式验证,非吞错);
            # 其余 OperationalError(磁盘满/锁超时等)原样上抛。
            if "duplicate column" not in str(e).lower():
                raise
            columns_after = {
                str(col[1])
                for col in conn.execute(
                    "PRAGMA table_info(entitlement)").fetchall()
            }
            if "environment" not in columns_after:
                raise


# rebind() 返回给调用方的键:响应字段 + current_hash。current_hash **不是**响应字段
# (接口日志里作 from hash 用),构造 RebindItemResult 时靠 pydantic 默认的 extra='ignore'
# 丢掉——改响应模型时不要把 extra 设成 'forbid',或在这里先 pop 掉。
_REBIND_PUBLIC_KEYS = (
    "transaction_id", "module", "status", "current_hash",
    "to_hash", "rebound_at", "reverted_at")


def _public(result: dict[str, Any]) -> dict[str, Any]:
    """去掉事务内落库用的中间值(下划线开头的键,如 _from_hash),只留上面列的键。"""
    return {k: result[k] for k in _REBIND_PUBLIC_KEYS}


class EntitlementStore:
    """Entitlement 表 CRUD + active 查询。

    同步 I/O,每次操作开短连接。路由层应通过 run_in_threadpool 调用。
    """

    def __init__(self, db_path: str):
        """Args:
            db_path: SQLite 文件路径(与 InterpretationCache 共用 config.DB_PATH)
        """
        self._db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        """开短连接 + busy_timeout=5s(对齐 ai/cache.py 的 InterpretationCache._connect)。"""
        return sqlite3.connect(self._db_path, timeout=5.0)

    def init_schema(self) -> None:
        """建表 + 索引(幂等)。lifespan 启动时调用。

        与 InterpretationCache 共用同一 SQLite 文件,但不同表(entitlement vs
        interpretation_cache)。WAL 模式由 InterpretationCache.init_schema 设置
        (持久 PRAGMA),此处不重复设。

        PR2.5:先 _add_user_id_column_if_needed(老表加列),再 _drop_legacy 校验
        完整 schema(避免老表被误 DROP 丢数据)。

        Raises:
            sqlite3.Error: 建表失败(不吞,向上抛)
        """
        with self._connect() as conn:
            _add_user_id_column_if_needed(conn)  # 先加 user_id 避免被 _drop_legacy DROP
            _add_environment_column_if_needed(conn)  # TASK-02:同上,先加 environment
            _drop_legacy_entitlement_if_needed(conn)
            conn.execute(CREATE_TABLE_SQL)
            conn.execute(CREATE_TABLE_REBIND_SQL)
            conn.execute(CREATE_INDEX_LOOKUP_SQL)
            conn.execute(CREATE_INDEX_USER_SQL)
            conn.execute(CREATE_INDEX_USER_ID_SQL)
            conn.commit()

    def get_by_transaction(self, transaction_id: str) -> dict[str, Any] | None:
        """按 transaction_id 查单条(用于 redeem 幂等)。

        Returns:
            dict 包含全字段 + is_active 状态;未找到 → None

        Raises:
            sqlite3.Error: 读失败(不吞)
        """
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT transaction_id, product_id, content_hash, module, "
                "       user_local_id, user_id, purchased_at, "
                "       original_purchase_date, is_active, refunded_at, "
                "       revoked_at, environment "
                "FROM entitlement WHERE transaction_id=?",
                (transaction_id,),
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def get_active(
        self, *, content_hash: str, module: str, user_local_id: str,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        """查命盘维度的有效 entitlement(用于 /api/interpret 拦截)。

        一个 (content_hash, module, user_*) 可能有多笔(用户改生辰重购),
        任意一笔 active 即视为有权。取最近一笔(purchased_at DESC LIMIT 1)。

        **PR2.5 双轨策略**:
        - 有 user_id(iOS PR2.5 登录)→ 优先 WHERE user_id=? 查
        - user_id 未命中或为 None → 兜底 WHERE user_local_id=?(老 iOS 客户端)
        - 两步都未命中 → None

        Args:
            content_hash: 命盘 hash
            module: 基础名(bazi_deep / compatibility,**不含** _free/_paid 后缀)
            user_local_id: 客户端 UUID(老 iOS 兜底用)
            user_id: PR2.5 登录后的服务端 user.id(优先)

        Returns:
            命中 active → dict;未命中 → None

        Raises:
            sqlite3.Error: 读失败(不吞)
        """
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            # 优先按 user_id 查(登录用户)
            if user_id:
                row = conn.execute(
                    "SELECT transaction_id, product_id, content_hash, module, "
                    "       user_local_id, purchased_at, original_purchase_date, "
                    "       is_active, refunded_at, revoked_at, user_id, "
                    "       environment "
                    "FROM entitlement "
                    "WHERE content_hash=? AND module=? AND user_id=? "
                    "  AND is_active=1 "
                    "ORDER BY purchased_at DESC LIMIT 1",
                    (content_hash, module, user_id),
                ).fetchone()
                if row is not None:
                    return dict(row)
            # 兜底:按 user_local_id 查(老 iOS 客户端 / 老 entitlement 行 user_id 为 NULL)
            row = conn.execute(
                "SELECT transaction_id, product_id, content_hash, module, "
                "       user_local_id, purchased_at, original_purchase_date, "
                "       is_active, refunded_at, revoked_at, user_id "
                "FROM entitlement "
                "WHERE content_hash=? AND module=? AND user_local_id=? "
                "  AND is_active=1 "
                "ORDER BY purchased_at DESC LIMIT 1",
                (content_hash, module, user_local_id),
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def insert(
        self, *, transaction_id: str, product_id: str, content_hash: str,
        module: str, user_local_id: str, purchased_at: str,
        original_purchase_date: str, user_id: str | None = None,
        environment: str,
    ) -> bool:
        """写入 entitlement(INSERT OR IGNORE,同 PK 幂等)。

        Args:
            transaction_id: Apple JWS transactionId(全局唯一 PK)
            product_id: com.qicompass.deep_analysis.single / .compatibility.single
            content_hash: 命盘 hash
            module: 基础名(bazi_deep / compatibility)
            user_local_id: 客户端 UUID
            purchased_at: ISO 8601 UTC(后端写入时间)
            original_purchase_date: ISO 8601 UTC(Apple 返回的原始购买时间)
            user_id: PR2.5 登录用户的服务端 user.id(可选,登录时填)
            environment: 交易来源环境(TASK-02,"production" / "sandbox",
                取 AppleTransactionInfo.environment;对账排除沙盒记录用。
                必传——不设默认值,调用方忘传是类型/运行期错误而非静默错标)

        Returns:
            True = 新插入;False = PK 已存在(幂等,未修改)

        Raises:
            sqlite3.Error: 写失败(不吞)
        """
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO entitlement "
                "(transaction_id, product_id, content_hash, module, user_local_id, "
                " purchased_at, original_purchase_date, is_active, user_id, "
                " environment) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (transaction_id, product_id, content_hash, module, user_local_id,
                 purchased_at, original_purchase_date, user_id, environment),
            )
            conn.commit()
            return cursor.rowcount > 0

    def deactivate(
        self, *, transaction_id: str,
        reason: Literal["refund", "revoke"], at_iso: str,
    ) -> bool:
        """标记 entitlement 为 inactive(退款 / 撤销)。

        Args:
            transaction_id: 要 deactivate 的交易 ID
            reason: "refund"(Apple REFUND)或 "revoke"(Apple REVOKE)
            at_iso: ISO 8601 UTC 时间字符串

        Returns:
            True = 实际更新了行;False = 该 tx 不存在或已是 inactive(幂等)

        Raises:
            sqlite3.Error: 写失败(不吞)
            ValueError: reason 不在 {"refund", "revoke"}
        """
        if reason not in ("refund", "revoke"):
            raise ValueError(
                f"reason 必须是 'refund' 或 'revoke',收到 {reason!r}")
        column = "refunded_at" if reason == "refund" else "revoked_at"
        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE entitlement SET is_active=0, {column}=? "
                "WHERE transaction_id=? AND is_active=1",
                (at_iso, transaction_id),
            )
            conn.commit()
            return cursor.rowcount > 0

    def list_by_user_id(self, user_id: str) -> list[dict[str, Any]]:
        """按 user_id 拉当前用户的全部 entitlement(含 inactive)。

        用于 GET /api/entitlement/list:iOS 登录后批量同步本地 SwiftData,
        支持跨设备 / 重装 / 退登回登场景的购买找回。

        **包含 inactive 记录**:客户端拿到后自行筛选。这样客户端能正确把
        "远端已退款但本地仍 active" 的记录同步成 inactive(避免显示已退款内容)。

        Args:
            user_id: 后端 qicompass_user.id(JWT sub)

        Returns:
            list[dict]:按 purchased_at DESC 排序;空列表表示该用户暂无 entitlement

        Raises:
            sqlite3.Error: 读失败(不吞)
        """
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT transaction_id, product_id, content_hash, module, "
                "       user_local_id, user_id, purchased_at, "
                "       original_purchase_date, is_active, refunded_at, "
                "       revoked_at, environment "
                "FROM entitlement WHERE user_id=? "
                "ORDER BY purchased_at DESC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def rebind(
        self, items: list[dict[str, str]], *, dry_run: bool,
        owner: RebindOwner, now_iso: str,
    ) -> list[dict[str, Any]]:
        """权益改绑:批量、全有或全无(TASK-32.4;判定规则见 app/entitlement/rebind.py)。

        整批在**一个事务**里完成:`BEGIN IMMEDIATE` 取写锁后重新判定每一项(不信任
        调用方此前读到的状态),全部可提交才写;有任何一项不可提交,整批不写。
        dry_run=True 只判定不写。

        Args:
            items: [{transaction_id, module, target_hash}];target_hash 是服务端按新
                出生信息算出的目标盘 hash,不是客户端给的
            dry_run: True = 只返回状态
            owner: 请求方身份(本人核对与 target_entitled 查询都用它)
            now_iso: ISO 8601 UTC,写 rebound_at / reverted_at

        Returns:
            每项一个 dict(顺序同 items):{transaction_id, module, status, current_hash,
            to_hash, rebound_at, reverted_at}。status 为提交后的状态(可提交项都是 rebound);
            dry_run 时为判定出的状态。调用方据「是否有不可提交项」决定 409。

        Raises:
            sqlite3.Error: 读写失败(不吞,事务回滚)
        """
        conn = sqlite3.connect(self._db_path, timeout=5.0, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN IMMEDIATE")
            try:
                results = [
                    self._rebind_evaluate(conn, item, owner) for item in items]
                committable = all(r["status"] in COMMITTABLE for r in results)
                if committable and not dry_run:
                    for item, result in zip(items, results):
                        self._rebind_apply(conn, item, result, now_iso)
                elif not dry_run:
                    # 有不可提交项:整批不写。事务里还没写过任何东西,ROLLBACK
                    # 只是为了释放写锁
                    self._rollback(conn)
                    return [_public(r) for r in results]
                conn.execute("COMMIT")
            except BaseException:
                self._rollback(conn)
                raise
            return [_public(r) for r in results]
        finally:
            conn.close()

    @staticmethod
    def _rollback(conn: sqlite3.Connection) -> None:
        """回滚并释放写锁;回滚本身不可用时保留并上抛**原始**异常。

        SQLITE_FULL / IOERR / NOMEM 等错误会让 SQLite 自动回滚事务,此时再 ROLLBACK
        会抛 "cannot rollback - no transaction is active"——不能让它盖掉真正的原因
        (口径同 app/auth/account_deletion.py 的异常分支)。
        """
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error as e:
            logger.warning(
                "entitlement.rebind.rollback_unavailable(无活动事务,保留原始异常) "
                "error=%r", e)

    def _rebind_evaluate(
        self, conn: sqlite3.Connection, item: dict[str, str], owner: RebindOwner,
    ) -> dict[str, Any]:
        """事务内判定一项(只读)。"""
        tid, module, target = (
            item["transaction_id"], item["module"], item["target_hash"])
        row = conn.execute(
            "SELECT transaction_id, content_hash, module, user_local_id, "
            "       user_id, is_active FROM entitlement WHERE transaction_id=?",
            (tid,),
        ).fetchone()
        rebind_row = conn.execute(
            "SELECT transaction_id, from_hash, to_hash, rebound_at, reverted_at "
            "FROM entitlement_rebind WHERE transaction_id=?",
            (tid,),
        ).fetchone()
        status = evaluate_status(
            row=dict(row) if row is not None else None,
            rebind_row=dict(rebind_row) if rebind_row is not None else None,
            module=module, target_hash=target, owner=owner,
            target_has_other_entitlement=lambda: self._has_other_active(
                conn, target, module, tid, owner),
        )
        return {
            "transaction_id": tid, "module": module, "status": status,
            "to_hash": target,
            "rebound_at": rebind_row["rebound_at"] if rebind_row is not None else None,
            "reverted_at": rebind_row["reverted_at"] if rebind_row is not None else None,
            # 判定时权益行绑的盘:落库时作 WHERE 条件,接口日志里作 from hash
            "current_hash": row["content_hash"] if row is not None else None,
            "_from_hash": rebind_row["from_hash"] if rebind_row is not None else None,
        }

    def _has_other_active(
        self, conn: sqlite3.Connection, content_hash: str, module: str,
        transaction_id: str, owner: RebindOwner,
    ) -> bool:
        """请求方在 (content_hash, module) 上是否有本交易以外的有效权益。

        身份口径同 get_active / redeem:登录用户按 user_id 或 user_local_id,匿名只按
        user_local_id(不让匿名请求靠 user_id IS NULL 命中他人的行)。
        """
        row = conn.execute(
            "SELECT 1 FROM entitlement "
            "WHERE content_hash=? AND module=? AND is_active=1 "
            "  AND transaction_id != ? "
            "  AND (user_local_id=? OR (? IS NOT NULL AND user_id=?)) LIMIT 1",
            (content_hash, module, transaction_id,
             owner.user_local_id, owner.user_id, owner.user_id),
        ).fetchone()
        return row is not None

    def _rebind_apply(
        self, conn: sqlite3.Connection, item: dict[str, str],
        result: dict[str, Any], now_iso: str,
    ) -> None:
        """事务内落一项的改动。影响行数不是 1 = 状态在判定后变了,抛错回滚整批。

        Raises:
            RebindConflictError: 并发改绑 / 退款让「判定时的状态」不再成立
        """
        tid = item["transaction_id"]
        status = result["status"]
        if status == REBOUND:
            return  # 幂等重试:已经是目标状态,不写
        if status == MOVABLE:
            moved = conn.execute(
                "UPDATE entitlement SET content_hash=? "
                "WHERE transaction_id=? AND content_hash=? AND is_active=1",
                (item["target_hash"], tid, result["current_hash"]),
            ).rowcount
            if moved != 1:
                raise RebindConflictError(
                    f"交易 {tid} 的绑定在判定后发生变化,整批未写入")
            conn.execute(
                "INSERT INTO entitlement_rebind "
                "(transaction_id, from_hash, to_hash, rebound_at) VALUES (?, ?, ?, ?)",
                (tid, result["current_hash"], item["target_hash"], now_iso),
            )
            result["rebound_at"] = now_iso
        elif status == REVERTIBLE:
            # 改回:权益行从「首次转移的目标」(即当前绑定)改回最初绑定的盘,
            # 并把改绑记录标记为已改回(整笔此后冻结)
            reverted = conn.execute(
                "UPDATE entitlement SET content_hash=? "
                "WHERE transaction_id=? AND content_hash=? AND is_active=1",
                (result["_from_hash"], tid, result["current_hash"]),
            ).rowcount
            frozen = conn.execute(
                "UPDATE entitlement_rebind SET reverted_at=? "
                "WHERE transaction_id=? AND reverted_at IS NULL",
                (now_iso, tid),
            ).rowcount
            if reverted != 1 or frozen != 1:
                raise RebindConflictError(
                    f"交易 {tid} 的改回在判定后发生变化,整批未写入")
            result["reverted_at"] = now_iso
        else:  # pragma: no cover - 调用方已按 COMMITTABLE 过滤
            raise RebindConflictError(f"交易 {tid} 的状态 {status} 不可提交")
        result["status"] = REBOUND

    def backfill_user_id_by_local_id(
        self, *, user_id: str, user_local_id: str,
    ) -> int:
        """把老 entitlement(仅有 user_local_id,user_id 为 NULL)补上 user_id。

        用于 /api/auth/sign-in 流程:用户登录时若客户端传了 user_local_id,
        后端把该 UUID 下既有但未绑账号的购买记录补绑到当前 qicompass_user.id。
        让匿名时期的购买能跟随 Apple 账号迁移。

        **幂等**:仅更新 user_id IS NULL 的行;已有 user_id 的不动(避免覆盖)。
        **不影响 backfill 后的 redeem**:redeem 走 INSERT OR IGNORE,同 transaction_id
        不会重复插入,backfill 只是补字段。

        Args:
            user_id: 后端 qicompass_user.id
            user_local_id: 客户端 lazy UUID

        Returns:
            实际更新行数(0 = 无老数据需要 backfill)

        Raises:
            sqlite3.Error: 写失败(不吞)
        """
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE entitlement SET user_id=? "
                "WHERE user_local_id=? AND user_id IS NULL",
                (user_id, user_local_id),
            )
            conn.commit()
            return cursor.rowcount

    def claim_user_id(self, *, transaction_id: str, user_id: str) -> bool:
        """按 transaction 把匿名购买(user_id NULL)补绑到登录账号。

        用于 /api/entitlement/redeem 幂等分支:匿名购买后用户登录,再带 JWT
        redeem 同一笔交易时,把存量行的 user_id 从 NULL 升级为当前账号
        (backfill_user_id_by_local_id 覆盖登录时点之前落库的行;本方法覆盖
        redeem 时点撞上的行——购买进行中登录的竞态,两处互补)。

        **幂等**:仅更新 user_id IS NULL 的行;已绑其他账号的行不动(拒绝
        抩夺由调用方 user_match 校验先行保证,这里 WHERE 条件兜底)。

        Args:
            transaction_id: Apple 原始交易 id(entitlement 表主键维度)
            user_id: 后端 qicompass_user.id

        Returns:
            是否实际更新(False = 行不存在 / 已有 user_id)

        Raises:
            sqlite3.Error: 写失败(不吞)
        """
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE entitlement SET user_id=? "
                "WHERE transaction_id=? AND user_id IS NULL",
                (user_id, transaction_id),
            )
            conn.commit()
            return cursor.rowcount > 0
