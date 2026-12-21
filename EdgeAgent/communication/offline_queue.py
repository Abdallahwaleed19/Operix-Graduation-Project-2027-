"""SQLite-backed persistent offline event queue for the OptiWork Edge Agent."""
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger("optiwork.edge_agent.offline_queue")


@dataclass(frozen=True)
class QueuedEventRecord:
    seq: int
    path: str
    event_id: Optional[str]
    payload: Dict[str, Any]
    attempts: int
    next_retry_at: float


class SQLiteOfflineQueue:
    """Thread-safe, restart-persistent FIFO queue with explicit overflow & dead-letter tracking."""

    def __init__(
        self,
        db_path: Optional[Union[str, Path]] = None,
        max_size: int = 2000,
    ) -> None:
        self.db_path = str(db_path) if db_path is not None else ":memory:"
        self.max_size = max(1, int(max_size))
        self._lock = threading.Lock()
        self.overflow_count: int = 0
        self.permanent_failures_count: int = 0
        self.last_error: Optional[str] = None
        self.last_permanent_error: Optional[str] = None

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        with self._lock:
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS queued_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    event_id TEXT,
                    payload_json TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_retry_at REAL NOT NULL DEFAULT 0.0,
                    last_error TEXT,
                    created_at REAL NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dead_letter_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    event_id TEXT,
                    payload_json TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    error_message TEXT NOT NULL,
                    failed_at REAL NOT NULL
                )
                """
            )
            self._conn.commit()

    def enqueue(
        self,
        path: str,
        payload: Dict[str, Any],
        next_retry_at: float = 0.0,
        attempts: int = 0,
        last_error: Optional[str] = None,
        replace_existing: bool = False,
    ) -> bool:
        event_id = str(payload.get("event_id")) if payload.get("event_id") is not None else None
        payload_json = json.dumps(payload)
        now = time.time()
        with self._lock:
            if replace_existing:
                self._conn.execute("DELETE FROM queued_events WHERE path = ?", (path,))
            cur_count = self._conn.execute("SELECT COUNT(*) FROM queued_events").fetchone()[0]
            if cur_count >= self.max_size:
                self.overflow_count += 1
                self.last_error = (
                    f"Offline queue capacity reached ({cur_count}/{self.max_size}); "
                    f"refusing to drop existing queued events (path={path}, event_id={event_id})."
                )
                logger.error(self.last_error)
                return False

            self._conn.execute(
                """
                INSERT INTO queued_events (path, event_id, payload_json, attempts, next_retry_at, last_error, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (path, event_id, payload_json, attempts, float(next_retry_at), last_error, now),
            )
            self._conn.commit()
            return True

    def fetch_due(self, now: float, force: bool = False, limit: int = 100) -> List[QueuedEventRecord]:
        with self._lock:
            if force:
                rows = self._conn.execute(
                    """
                    SELECT seq, path, event_id, payload_json, attempts, next_retry_at
                    FROM queued_events
                    ORDER BY CASE WHEN path LIKE '%/events%' THEN 0 ELSE 1 END, seq ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT seq, path, event_id, payload_json, attempts, next_retry_at
                    FROM queued_events
                    WHERE next_retry_at <= ?
                    ORDER BY CASE WHEN path LIKE '%/events%' THEN 0 ELSE 1 END, seq ASC
                    LIMIT ?
                    """,
                    (float(now), limit),
                ).fetchall()
        records: List[QueuedEventRecord] = []
        for seq, path, event_id, payload_json, attempts, next_retry_at in rows:
            records.append(
                QueuedEventRecord(
                    seq=seq,
                    path=path,
                    event_id=event_id,
                    payload=json.loads(payload_json),
                    attempts=attempts,
                    next_retry_at=next_retry_at,
                )
            )
        return records

    def ack(self, seq: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM queued_events WHERE seq = ?", (seq,))
            self._conn.commit()

    def reschedule(self, seq: int, attempts: int, next_retry_at: float, last_error: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE queued_events
                SET attempts = ?, next_retry_at = ?, last_error = ?
                WHERE seq = ?
                """,
                (attempts, float(next_retry_at), last_error, seq),
            )
            self._conn.commit()

    def move_to_dead_letter(self, seq: int, status_code: int, error_message: str) -> None:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT path, event_id, payload_json FROM queued_events WHERE seq = ?",
                (seq,),
            ).fetchone()
            if row is not None:
                path, event_id, payload_json = row
                self._conn.execute(
                    """
                    INSERT INTO dead_letter_events (path, event_id, payload_json, status_code, error_message, failed_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (path, event_id, payload_json, status_code, error_message, now),
                )
                self._conn.execute("DELETE FROM queued_events WHERE seq = ?", (seq,))
                self._conn.commit()
            self.permanent_failures_count += 1
            self.last_permanent_error = f"HTTP {status_code}: {error_message}"
            logger.error("Permanent client error for queued event seq=%d: %s", seq, self.last_permanent_error)

    def record_permanent_failure(
        self,
        path: str,
        payload: Dict[str, Any],
        status_code: int,
        error_message: str,
    ) -> None:
        event_id = str(payload.get("event_id")) if payload.get("event_id") is not None else None
        payload_json = json.dumps(payload)
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO dead_letter_events (path, event_id, payload_json, status_code, error_message, failed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (path, event_id, payload_json, status_code, error_message, now),
            )
            self._conn.commit()
            self.permanent_failures_count += 1
            self.last_permanent_error = f"HTTP {status_code} ({path}, event_id={event_id}): {error_message}"
            logger.error("Permanent client error: %s", self.last_permanent_error)

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM queued_events").fetchone()[0])

    def dead_letter_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM dead_letter_events").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()
