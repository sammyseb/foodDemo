"""SQLite storage for the gateway."""

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id         TEXT NOT NULL,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    messages   TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, id)
);
CREATE INDEX IF NOT EXISTS conversations_by_user ON conversations (user_id, updated_at);
CREATE TABLE IF NOT EXISTS usage (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day     TEXT NOT NULL,
    count   INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);
"""


class EmailTakenError(Exception):
    """An account with this email already exists."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """
    A small SQLite database. One connection is shared behind a lock: the
    queries are tiny, so this is simple and fast enough for one gateway
    process. Use a server database (e.g. PostgreSQL) to run several.
    """

    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON")
            if path != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    # --- Users ---------------------------------------------------------

    def create_user(self, email: str, name: str, password_hash: str) -> dict:
        user = {"id": uuid.uuid4().hex[:16], "email": email, "name": name, "created_at": _now()}
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO users (id, email, name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    (user["id"], email, name, password_hash, user["created_at"]),
                )
        except sqlite3.IntegrityError as e:
            raise EmailTakenError(email) from e
        return user

    def get_user_by_email(self, email: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return dict(row) if row else None

    def get_user(self, user_id: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    # --- Daily usage ---------------------------------------------------

    def use_quota(self, user_id: str, day: str, limit: int) -> Optional[int]:
        """
        Count one use for the day if the user is under the limit.
        Returns the new count, or None if the limit was already reached.
        """
        with self._lock, self._conn:
            row = self._conn.execute("SELECT count FROM usage WHERE user_id = ? AND day = ?", (user_id, day)).fetchone()
            used = row["count"] if row else 0
            if used >= limit:
                return None
            self._conn.execute(
                "INSERT INTO usage (user_id, day, count) VALUES (?, ?, 1) "
                "ON CONFLICT (user_id, day) DO UPDATE SET count = count + 1",
                (user_id, day),
            )
            return used + 1

    def usage(self, user_id: str, day: str) -> int:
        with self._lock:
            row = self._conn.execute("SELECT count FROM usage WHERE user_id = ? AND day = ?", (user_id, day)).fetchone()
        return row["count"] if row else 0

    # --- Conversations -------------------------------------------------

    @staticmethod
    def _conversation(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "messages": json.loads(row["messages"]),
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
        }

    def list_conversations(self, user_id: str, limit: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM conversations WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?", (user_id, limit)
            ).fetchall()
        return [self._conversation(r) for r in rows]

    def save_conversation(self, user_id: str, conversation: dict[str, Any], keep: int) -> None:
        """Insert or replace a conversation, keeping only the user's `keep` most recent."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO conversations (id, user_id, title, messages, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (user_id, id) DO UPDATE SET title = excluded.title, "
                "messages = excluded.messages, updated_at = excluded.updated_at",
                (
                    conversation["id"],
                    user_id,
                    conversation["title"],
                    json.dumps(conversation["messages"]),
                    conversation["createdAt"],
                    conversation["updatedAt"],
                ),
            )
            self._conn.execute(
                "DELETE FROM conversations WHERE user_id = ? AND id NOT IN ("
                "SELECT id FROM conversations WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?)",
                (user_id, user_id, keep),
            )

    def delete_conversation(self, user_id: str, conversation_id: str) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "DELETE FROM conversations WHERE user_id = ? AND id = ?", (user_id, conversation_id)
            )
        return cursor.rowcount > 0


_database: Optional[Database] = None


def get_database() -> Database:
    """The gateway's database, opened on first use at settings.database_path."""
    global _database
    if _database is None:
        from app.config import settings

        _database = Database(settings.database_path)
    return _database


def set_database(database: Optional[Database]) -> None:
    """Replace the database (tests use an in-memory one)."""
    global _database
    _database = database
