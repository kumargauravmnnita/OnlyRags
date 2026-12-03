from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid
from typing import Any


DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"
DEFAULT_DB_PATH = Path(
    os.getenv("CACHE_DB_PATH", str(DEFAULT_CACHE_DIR / "cache.db"))
)


class SessionStore:
    """
    SQLite-backed store for persistent investigation sessions and
    bookmarked evidence citations.
    """

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> closing[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return closing(conn)

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS investigation_sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    messages_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence_bookmarks (
                    citation TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    snippet TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def create_session(
        self,
        title: str = "New Investigation",
        messages: list[dict[str, Any]] | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        sid = session_id or uuid.uuid4().hex[:12]
        now = time.time()
        msgs = messages or []
        clean_title = (title or "New Investigation").strip()[:120]
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO investigation_sessions
                    (session_id, title, messages_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    title = excluded.title,
                    messages_json = excluded.messages_json,
                    updated_at = excluded.updated_at
                """,
                (sid, clean_title, json.dumps(msgs, ensure_ascii=False), now, now),
            )
            conn.commit()
        return {
            "session_id": sid,
            "title": clean_title,
            "messages": msgs,
            "message_count": len(msgs),
            "created_at": now,
            "updated_at": now,
        }

    def list_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT session_id, title, messages_json, created_at, updated_at
                FROM investigation_sessions
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        results = []
        for row in rows:
            msgs = json.loads(row["messages_json"])
            results.append(
                {
                    "session_id": row["session_id"],
                    "title": row["title"],
                    "message_count": len(msgs),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
        return results

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT session_id, title, messages_json, created_at, updated_at
                FROM investigation_sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        msgs = json.loads(row["messages_json"])
        return {
            "session_id": row["session_id"],
            "title": row["title"],
            "messages": msgs,
            "message_count": len(msgs),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def update_session(
        self,
        session_id: str,
        title: str | None = None,
        messages: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        existing = self.get_session(session_id)
        if existing is None:
            return None
        new_title = title.strip()[:120] if title is not None and title.strip() else existing["title"]
        new_msgs = messages if messages is not None else existing["messages"]
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE investigation_sessions
                SET title = ?, messages_json = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (new_title, json.dumps(new_msgs, ensure_ascii=False), now, session_id),
            )
            conn.commit()
        return {
            "session_id": session_id,
            "title": new_title,
            "messages": new_msgs,
            "message_count": len(new_msgs),
            "created_at": existing["created_at"],
            "updated_at": now,
        }

    def delete_session(self, session_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM investigation_sessions WHERE session_id = ?",
                (session_id,),
            )
            conn.commit()
            return cur.rowcount > 0

    def toggle_bookmark(
        self,
        citation: str,
        source_type: str,
        title: str,
        snippet: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT citation FROM evidence_bookmarks WHERE citation = ?",
                (citation,),
            ).fetchone()
            if existing is not None:
                conn.execute(
                    "DELETE FROM evidence_bookmarks WHERE citation = ?",
                    (citation,),
                )
                conn.commit()
                return {"citation": citation, "bookmarked": False}

            conn.execute(
                """
                INSERT INTO evidence_bookmarks
                    (citation, source_type, title, snippet, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (citation, source_type, title[:200], snippet[:500], now),
            )
            conn.commit()
            return {"citation": citation, "bookmarked": True}

    def list_bookmarks(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT citation, source_type, title, snippet, created_at
                FROM evidence_bookmarks
                ORDER BY created_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]
