"""SQLite cache: each English line is translated once."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from altyazi.textclean import normalize_key


class TranslationCache:
    """version separates entries made with different prompts or models."""

    def __init__(self, path: str | Path = ":memory:", version: str = ""):
        self._prefix = f"{version}|" if version else ""
        path = str(path)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS translations ("
            " key TEXT PRIMARY KEY,"
            " source TEXT NOT NULL,"
            " target TEXT NOT NULL,"
            " provider TEXT NOT NULL,"
            " created REAL NOT NULL)"
        )
        self._db.commit()

    def _key(self, text: str) -> str | None:
        key = normalize_key(text)
        return self._prefix + key if key else None

    def get(self, text: str) -> tuple[str, str] | None:
        """Return (translation, provider) or None."""
        key = self._key(text)
        if key is None:
            return None
        with self._lock:
            row = self._db.execute(
                "SELECT target, provider FROM translations WHERE key = ?", (key,)
            ).fetchone()
        return (row[0], row[1]) if row else None

    def put(self, text: str, translation: str, provider: str) -> None:
        key = self._key(text)
        if key is None or not translation:
            return
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO translations VALUES (?, ?, ?, ?, ?)",
                (key, text, translation, provider, time.time()),
            )
            self._db.commit()

    def __len__(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM translations").fetchone()[0]

    def clear(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM translations")
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()
