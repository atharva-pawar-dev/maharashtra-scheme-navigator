from __future__ import annotations

import base64
import logging
import os
import random
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

# Use the restricted MessagePack deserializer for persisted LangGraph checkpoints.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langchain_core.runnables import RunnableConfig  # noqa: E402
from langgraph.checkpoint.base import (  # noqa: E402
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    get_checkpoint_id,
    get_checkpoint_metadata,
)
from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402

from scheme_navigator.core.db import (  # noqa: E402
    PostgresConnectionAdapter,
    ensure_postgres_schema,
    resolve_database_target,
)

logger = logging.getLogger(__name__)


class _PostgresCheckpointSaver(BaseCheckpointSaver[str]):
    """Durable PostgreSQL LangGraph checkpoint saver backed by psycopg connections."""

    def __init__(self, dsn: str) -> None:
        super().__init__()
        self._dsn = dsn

    def _connect(self) -> PostgresConnectionAdapter:
        return PostgresConnectionAdapter(self._dsn)

    def setup(self) -> None:
        ensure_postgres_schema(self._dsn)

    def get_next_version(self, current: str | None, channel: None) -> str:
        if current is None:
            current_v = 0
        elif isinstance(current, int):
            current_v = current
        else:
            current_v = int(str(current).split(".")[0])
        return f"{current_v + 1:032}.{random.random():016}"

    def _encode_typed(self, value: Any) -> tuple[str, str]:
        t_name, raw = self.serde.dumps_typed(value)
        return str(t_name), base64.b64encode(raw).decode("ascii")

    def _decode_typed(self, t_name: str, b64_val: str) -> Any:
        return self.serde.loads_typed((t_name, base64.b64decode(b64_val.encode("ascii"))))

    def _load_blobs(
        self, conn: PostgresConnectionAdapter, thread_id: str, checkpoint_ns: str, versions: ChannelVersions
    ) -> dict[str, Any]:
        if not versions:
            return {}
        out: dict[str, Any] = {}
        rows = conn.execute(
            """
            SELECT channel, version, type, blob_b64
            FROM interview_checkpoint_blobs
            WHERE thread_id = ? AND checkpoint_ns = ?
            """,
            (thread_id, checkpoint_ns),
        ).fetchall()
        by_key = {(str(r["channel"]), str(r["version"])): (str(r["type"]), str(r["blob_b64"])) for r in rows}
        for k, v in versions.items():
            pair = by_key.get((str(k), str(v)))
            if pair and pair[0] != "empty":
                out[k] = self._decode_typed(pair[0], pair[1])
        return out

    def _load_writes(
        self, conn: PostgresConnectionAdapter, thread_id: str, checkpoint_ns: str, checkpoint_id: str
    ) -> list[tuple[str, str, Any]]:
        rows = conn.execute(
            """
            SELECT task_id, idx, channel, type, value_b64
            FROM interview_checkpoint_writes
            WHERE thread_id = ? AND checkpoint_ns = ? AND checkpoint_id = ?
            ORDER BY task_id ASC, idx ASC
            """,
            (thread_id, checkpoint_ns, checkpoint_id),
        ).fetchall()
        return [
            (str(r["task_id"]), str(r["channel"]), self._decode_typed(str(r["type"]), str(r["value_b64"])))
            for r in rows
        ]

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        c = checkpoint.copy()
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        values: dict[str, Any] = c.pop("channel_values")  # type: ignore[misc]
        parent_id = config["configurable"].get("checkpoint_id")
        c_type, c_b64 = self._encode_typed(c)
        _, m_b64 = self._encode_typed(get_checkpoint_metadata(config, metadata))

        with self._connect() as conn:
            for k, v in new_versions.items():
                if k in values:
                    b_type, b_b64 = self._encode_typed(values[k])
                else:
                    b_type, b_b64 = "empty", ""
                conn.execute(
                    """
                    INSERT INTO interview_checkpoint_blobs (
                        thread_id, checkpoint_ns, channel, version, type, blob_b64
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT (thread_id, checkpoint_ns, channel, version) DO UPDATE SET
                        type = EXCLUDED.type,
                        blob_b64 = EXCLUDED.blob_b64
                    """,
                    (thread_id, checkpoint_ns, str(k), str(v), b_type, b_b64),
                )
            conn.execute(
                """
                INSERT INTO interview_checkpoints (
                    thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint_b64, metadata_b64
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (thread_id, checkpoint_ns, checkpoint_id) DO UPDATE SET
                    parent_checkpoint_id = EXCLUDED.parent_checkpoint_id,
                    type = EXCLUDED.type,
                    checkpoint_b64 = EXCLUDED.checkpoint_b64,
                    metadata_b64 = EXCLUDED.metadata_b64
                """,
                (thread_id, checkpoint_ns, checkpoint["id"], parent_id, c_type, c_b64, m_b64),
            )
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint["id"],
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"]["checkpoint_id"]
        with self._connect() as conn:
            for idx, (channel, value) in enumerate(writes):
                eff_idx = WRITES_IDX_MAP.get(channel, idx)
                v_type, v_b64 = self._encode_typed(value)
                conn.execute(
                    """
                    INSERT INTO interview_checkpoint_writes (
                        thread_id, checkpoint_ns, checkpoint_id, task_id, idx, channel, type, value_b64
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
                    DO UPDATE SET channel = EXCLUDED.channel, type = EXCLUDED.type, value_b64 = EXCLUDED.value_b64
                    """,
                    (thread_id, checkpoint_ns, checkpoint_id, task_id, int(eff_idx), str(channel), v_type, v_b64),
                )

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id: str = config["configurable"]["thread_id"]
        checkpoint_ns: str = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = get_checkpoint_id(config)
        with self._connect() as conn:
            if checkpoint_id:
                row = conn.execute(
                    """
                    SELECT checkpoint_id, parent_checkpoint_id, type, checkpoint_b64, metadata_b64
                    FROM interview_checkpoints
                    WHERE thread_id = ? AND checkpoint_ns = ? AND checkpoint_id = ?
                    """,
                    (thread_id, checkpoint_ns, checkpoint_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT checkpoint_id, parent_checkpoint_id, type, checkpoint_b64, metadata_b64
                    FROM interview_checkpoints
                    WHERE thread_id = ? AND checkpoint_ns = ?
                    ORDER BY checkpoint_id DESC
                    LIMIT 1
                    """,
                    (thread_id, checkpoint_ns),
                ).fetchone()
            if not row:
                return None
            eff_id = str(row["checkpoint_id"])
            parent_id = row["parent_checkpoint_id"]
            c_dict: Checkpoint = self._decode_typed(str(row["type"]), str(row["checkpoint_b64"]))
            c_dict["channel_values"] = self._load_blobs(conn, thread_id, checkpoint_ns, c_dict["channel_versions"])
            meta = self._decode_typed("msgpack", str(row["metadata_b64"]))
            writes = self._load_writes(conn, thread_id, checkpoint_ns, eff_id)
            return CheckpointTuple(
                config={
                    "configurable": {
                        "thread_id": thread_id,
                        "checkpoint_ns": checkpoint_ns,
                        "checkpoint_id": eff_id,
                    }
                },
                checkpoint=c_dict,
                metadata=meta,
                pending_writes=writes,
                parent_config=(
                    {
                        "configurable": {
                            "thread_id": thread_id,
                            "checkpoint_ns": checkpoint_ns,
                            "checkpoint_id": parent_id,
                        }
                    }
                    if parent_id
                    else None
                ),
            )

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        thread_id = config["configurable"]["thread_id"] if config else None
        checkpoint_ns = config["configurable"].get("checkpoint_ns") if config else None
        before_id = get_checkpoint_id(before) if before else None
        results: list[CheckpointTuple] = []
        with self._connect() as conn:
            if thread_id is not None and checkpoint_ns is not None:
                rows = conn.execute(
                    """
                    SELECT thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint_b64, metadata_b64
                    FROM interview_checkpoints
                    WHERE thread_id = ? AND checkpoint_ns = ?
                    ORDER BY checkpoint_id DESC
                    """,
                    (thread_id, checkpoint_ns),
                ).fetchall()
            elif thread_id is not None:
                rows = conn.execute(
                    """
                    SELECT thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint_b64, metadata_b64
                    FROM interview_checkpoints
                    WHERE thread_id = ?
                    ORDER BY checkpoint_id DESC
                    """,
                    (thread_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint_b64, metadata_b64
                    FROM interview_checkpoints
                    ORDER BY checkpoint_id DESC
                    """
                ).fetchall()

            for r in rows:
                cid = str(r["checkpoint_id"])
                if before_id and cid >= before_id:
                    continue
                meta = self._decode_typed("msgpack", str(r["metadata_b64"]))
                if filter and not all(v == meta.get(k) for k, v in filter.items()):
                    continue
                if limit is not None and len(results) >= limit:
                    break
                t_id = str(r["thread_id"])
                c_ns = str(r["checkpoint_ns"])
                c_dict: Checkpoint = self._decode_typed(str(r["type"]), str(r["checkpoint_b64"]))
                c_dict["channel_values"] = self._load_blobs(conn, t_id, c_ns, c_dict["channel_versions"])
                writes = self._load_writes(conn, t_id, c_ns, cid)
                parent_id = r["parent_checkpoint_id"]
                results.append(
                    CheckpointTuple(
                        config={"configurable": {"thread_id": t_id, "checkpoint_ns": c_ns, "checkpoint_id": cid}},
                        checkpoint=c_dict,
                        metadata=meta,
                        pending_writes=writes,
                        parent_config=(
                            {"configurable": {"thread_id": t_id, "checkpoint_ns": c_ns, "checkpoint_id": parent_id}}
                            if parent_id
                            else None
                        ),
                    )
                )
        yield from results

    def delete_thread(self, thread_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM interview_checkpoint_writes WHERE thread_id = ?", (thread_id,))
            conn.execute("DELETE FROM interview_checkpoint_blobs WHERE thread_id = ?", (thread_id,))
            conn.execute("DELETE FROM interview_checkpoints WHERE thread_id = ?", (thread_id,))


class InterviewSessionStore:
    """Persist LangGraph checkpoints and enforce a configurable session TTL."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        retention_hours: int = 24,
        database_url: str | None = None,
    ) -> None:
        use_pg, target = resolve_database_target(
            db_path=db_path,
            database_url=database_url,
            default_sqlite_path=os.getenv("INTERVIEW_DB_PATH", "data/interviews.sqlite3"),
        )
        self._is_postgres = use_pg
        self._pg_dsn = target if use_pg else ""
        self.retention_hours = max(1, int(retention_hours))
        self._lock = threading.RLock()
        self._closed = False

        if use_pg:
            self.db_path = None
            ensure_postgres_schema(self._pg_dsn)
            self.checkpointer = _PostgresCheckpointSaver(self._pg_dsn)
            self.checkpointer.setup()
            self._checkpoint_connection = None
            self._metadata_connection = None
        else:
            self.db_path = Path(target).expanduser().resolve()
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._checkpoint_connection = sqlite3.connect(
                str(self.db_path),
                timeout=10.0,
                check_same_thread=False,
            )
            self._checkpoint_connection.execute("PRAGMA busy_timeout = 10000")
            self.checkpointer = SqliteSaver(self._checkpoint_connection)
            # Create LangGraph checkpoint tables before any thread operation.
            self.checkpointer.setup()

            self._metadata_connection = sqlite3.connect(
                str(self.db_path),
                timeout=10.0,
                check_same_thread=False,
            )
            self._metadata_connection.row_factory = sqlite3.Row
            self._metadata_connection.execute("PRAGMA busy_timeout = 10000")
            self._initialize_metadata()

        self.last_purge_count = self.purge_expired()

    def _exec_metadata(self, callback):
        if self._is_postgres:
            with PostgresConnectionAdapter(self._pg_dsn) as conn:
                return callback(conn)
        assert self._metadata_connection is not None
        with self._metadata_connection:
            return callback(self._metadata_connection)

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    def _initialize_metadata(self) -> None:
        with self._metadata_connection:
            self._metadata_connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_sessions (
                    thread_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    last_activity_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            self._metadata_connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_interview_sessions_expiry "
                "ON interview_sessions(expires_at)"
            )

    def create_session(self, thread_id: str) -> None:
        """Register a new interview thread with a sliding inactivity expiry."""
        if not thread_id or not thread_id.strip():
            raise ValueError("thread_id must not be empty")

        self.purge_expired()
        now = self._now()
        now_text = now.isoformat()
        expires_text = (now + timedelta(hours=self.retention_hours)).isoformat()

        with self._lock:
            # A reused thread ID must never inherit checkpoints from an older run.
            self.checkpointer.delete_thread(thread_id)
            self._exec_metadata(
                lambda conn: conn.execute(
                    """
                    INSERT INTO interview_sessions (
                        thread_id, created_at, last_activity_at, expires_at
                    ) VALUES (?, ?, ?, ?)
                    ON CONFLICT(thread_id) DO UPDATE SET
                        created_at = excluded.created_at,
                        last_activity_at = excluded.last_activity_at,
                        expires_at = excluded.expires_at
                    """,
                    (thread_id, now_text, now_text, expires_text),
                )
            )

    def is_active(self, thread_id: str) -> bool:
        """Return whether the thread is registered and has not expired."""
        self.purge_expired()
        now_text = self._now().isoformat()
        with self._lock:
            row = self._exec_metadata(
                lambda conn: conn.execute(
                    "SELECT 1 FROM interview_sessions "
                    "WHERE thread_id = ? AND expires_at > ?",
                    (thread_id, now_text),
                ).fetchone()
            )
        return row is not None

    def touch_session(self, thread_id: str) -> bool:
        """Extend the inactivity TTL after a successfully processed answer."""
        now = self._now()
        now_text = now.isoformat()
        expires_text = (now + timedelta(hours=self.retention_hours)).isoformat()
        with self._lock:
            rowcount = self._exec_metadata(
                lambda conn: conn.execute(
                    """
                    UPDATE interview_sessions
                    SET last_activity_at = ?, expires_at = ?
                    WHERE thread_id = ? AND expires_at > ?
                    """,
                    (now_text, expires_text, thread_id, now_text),
                ).rowcount
            )
            return rowcount == 1

    def delete_session(self, thread_id: str) -> bool:
        """Delete both session metadata and all LangGraph checkpoints."""
        with self._lock:
            self.checkpointer.delete_thread(thread_id)
            rowcount = self._exec_metadata(
                lambda conn: conn.execute(
                    "DELETE FROM interview_sessions WHERE thread_id = ?",
                    (thread_id,),
                ).rowcount
            )
            return rowcount == 1

    def purge_expired(self) -> int:
        """Delete expired metadata and the matching LangGraph checkpoints."""
        now_text = self._now().isoformat()
        with self._lock:
            rows = self._exec_metadata(
                lambda conn: conn.execute(
                    "SELECT thread_id FROM interview_sessions WHERE expires_at <= ?",
                    (now_text,),
                ).fetchall()
            )

            deleted_ids: list[str] = []
            for row in rows:
                thread_id = str(row["thread_id"])
                try:
                    self.checkpointer.delete_thread(thread_id)
                except Exception:
                    logger.exception(
                        "Unable to purge expired interview checkpoint thread_id=%s",
                        thread_id,
                    )
                    continue
                deleted_ids.append(thread_id)

            if not deleted_ids:
                return 0

            placeholders = ",".join("?" for _ in deleted_ids)
            rowcount = self._exec_metadata(
                lambda conn: conn.execute(
                    f"DELETE FROM interview_sessions WHERE thread_id IN ({placeholders})",
                    deleted_ids,
                ).rowcount
            )
            return int(rowcount)

    @property
    def is_closed(self) -> bool:
        """Report whether the connections have been closed."""
        with self._lock:
            return self._closed

    def close(self) -> None:
        """Close SQLite connections during application shutdown."""
        with self._lock:
            if self._closed:
                return
            if self._metadata_connection is not None:
                self._metadata_connection.close()
            if self._checkpoint_connection is not None:
                self._checkpoint_connection.close()
            self._closed = True
