from __future__ import annotations

import base64
import hashlib
import hmac
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DEFAULT_DB_PATH = Path(
    os.getenv("NER_USERS_DB", "/app/data/ner_users.sqlite3")
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    iterations = 260_000
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    return "pbkdf2_sha256${}${}${}".format(
        iterations,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def _verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations_raw, salt_raw, digest_raw = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_raw)
        salt = base64.b64decode(salt_raw)
        expected = base64.b64decode(digest_raw)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


class UserStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or DEFAULT_DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def _user(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "username": row["username"],
            "role": row["role"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def ensure_admin(self, username: str, password: str) -> None:
        username = username.strip().lower()
        if not username or not password:
            return
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            now = _now()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO users
                        (id, username, password_hash, role, is_active,
                         created_at, updated_at)
                    VALUES (?, ?, ?, 'admin', 1, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        username,
                        _hash_password(password),
                        now,
                        now,
                    ),
                )
            else:
                conn.execute(
                    "UPDATE users SET role = 'admin', is_active = 1, "
                    "updated_at = ? WHERE username = ?",
                    (now, username),
                )
            conn.commit()

    def get_by_username(self, username: str) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username.strip().lower(),),
            ).fetchone()
        return self._user(row) if row else None

    def get_by_id(self, user_id: str) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return self._user(row) if row else None

    def authenticate(self, username: str, password: str) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username.strip().lower(),),
            ).fetchone()
        if row is None or not row["is_active"]:
            return None
        if not _verify_password(password, row["password_hash"]):
            return None
        return self._user(row)

    def list_users(self) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM users ORDER BY created_at, username"
            ).fetchall()
        return [self._user(row) for row in rows]

    def create_user(
        self,
        username: str,
        password: str,
        role: str = "user",
        is_active: bool = True,
    ) -> dict:
        username = username.strip().lower()
        role = "admin" if role == "admin" else "user"
        now = _now()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if existing is not None:
                raise ValueError("Пользователь с таким логином уже существует")
            user_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO users
                    (id, username, password_hash, role, is_active,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    username,
                    _hash_password(password),
                    role,
                    1 if is_active else 0,
                    now,
                    now,
                ),
            )
            conn.commit()
        return self.get_by_id(user_id) or {}

    def update_user(
        self,
        user_id: str,
        *,
        role: str | None = None,
        is_active: bool | None = None,
        password: str | None = None,
    ) -> dict:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Пользователь не найден")
            assignments = []
            args: list = []
            if role is not None:
                assignments.append("role = ?")
                args.append("admin" if role == "admin" else "user")
            if is_active is not None:
                assignments.append("is_active = ?")
                args.append(1 if is_active else 0)
            if password:
                assignments.append("password_hash = ?")
                args.append(_hash_password(password))
            if assignments:
                assignments.append("updated_at = ?")
                args.extend([_now(), user_id])
                conn.execute(
                    f"UPDATE users SET {', '.join(assignments)} WHERE id = ?",
                    tuple(args),
                )
                conn.commit()
        return self.get_by_id(user_id) or {}

    def delete_user(self, user_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()

    def count_admins(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM users "
                "WHERE role = 'admin' AND is_active = 1"
            ).fetchone()
        return int(row["total"] if row else 0)


user_store = UserStore()
