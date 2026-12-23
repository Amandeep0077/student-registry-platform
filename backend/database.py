"""SQLite connection management, schema initialization, and seed loading."""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS students (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 2 AND 50),
    age         INTEGER NOT NULL CHECK(age BETWEEN 1 AND 100),
    course      TEXT NOT NULL CHECK(length(trim(course)) BETWEEN 1 AND 50),
    marks       INTEGER NOT NULL CHECK(marks BETWEEN 0 AND 100),
    email       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_students_course ON students(course COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_students_marks ON students(marks);
CREATE INDEX IF NOT EXISTS idx_students_name ON students(name COLLATE NOCASE);
"""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def create_connection(db_path: Path) -> sqlite3.Connection:
    """Open a configured SQLite connection with row dicts and foreign keys."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


@contextmanager
def db_session(db_path: Path) -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding a transactional SQLite connection."""
    conn = create_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database(db_path: Path, seed_file_path: Path | None = None) -> int:
    """Initialize schema and seed sample students when the table is empty.

    Returns the number of seeded rows inserted (0 if table already had data).
    """
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if count > 0 or not seed_file_path or not seed_file_path.exists():
            return 0

        raw = json.loads(seed_file_path.read_text(encoding="utf-8"))
        now = utc_now_iso()
        inserted = 0

        if isinstance(raw, dict):
            items = [{"id": sid, **info} for sid, info in raw.items()]
        elif isinstance(raw, list):
            items = raw
        else:
            logger.warning("Seed file %s has unsupported JSON structure.", seed_file_path)
            return 0

        for item in items:
            conn.execute(
                """
                INSERT OR IGNORE INTO students
                    (id, name, age, course, marks, email, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(item["id"]).strip().upper(),
                    str(item["name"]).strip().title(),
                    int(item["age"]),
                    str(item["course"]).strip(),
                    int(item["marks"]),
                    str(item["email"]).strip().lower(),
                    now,
                    now,
                ),
            )
            inserted += conn.total_changes > 0 and 1 or 0

        final_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        logger.info("Initialized SQLite DB at %s with %d seed students.", db_path, final_count)
        return final_count


def check_database_health(db_path: Path) -> tuple[bool, int]:
    """Verify database connectivity and return (is_healthy, student_count)."""
    with db_session(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM students").fetchone()
        return True, int(row["cnt"])
