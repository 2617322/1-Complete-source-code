"""统一 SQLite 数据层。

合并后只保留一个数据库（默认 ``data/c_tutor.db``）：
- 错题（wrong_questions）：A 的错题录入 / 列表 / 薄弱点
- 题目（exercises）：C 的生成题目
- 判题记录（attempts）：C 的提交结果 / 学习统计
- 知识点（knowledge_points）：18 个知识点的幂等同步
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge_points (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    group_name  TEXT,
    description TEXT,
    order_idx   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS wrong_questions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             TEXT NOT NULL DEFAULT 'demo',
    question_text       TEXT NOT NULL,
    my_answer           TEXT NOT NULL DEFAULT '',
    correct_answer      TEXT NOT NULL DEFAULT '',
    error_reason        TEXT NOT NULL DEFAULT '',
    knowledge_point_id  TEXT,
    qtype               TEXT NOT NULL DEFAULT 'unknown',
    reason_tag          TEXT NOT NULL DEFAULT '未分类',
    confidence          REAL NOT NULL DEFAULT 1.0,
    evidence            TEXT NOT NULL DEFAULT '',
    need_review         INTEGER NOT NULL DEFAULT 0,
    degraded            INTEGER NOT NULL DEFAULT 0,
    source              TEXT NOT NULL DEFAULT 'manual',
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exercises (
    exercise_id         TEXT PRIMARY KEY,
    knowledge_point_id  TEXT NOT NULL,
    difficulty          INTEGER NOT NULL DEFAULT 1,
    payload             TEXT NOT NULL,
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id         TEXT NOT NULL,
    knowledge_point_id  TEXT NOT NULL,
    is_correct          INTEGER NOT NULL DEFAULT 0,
    score               REAL NOT NULL DEFAULT 0,
    payload             TEXT NOT NULL,
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cache (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_wq_user ON wrong_questions(user_id);
CREATE INDEX IF NOT EXISTS idx_wq_kp ON wrong_questions(knowledge_point_id);
CREATE INDEX IF NOT EXISTS idx_wq_review ON wrong_questions(need_review);
CREATE INDEX IF NOT EXISTS idx_ex_kp ON exercises(knowledge_point_id);
CREATE INDEX IF NOT EXISTS idx_attempt_kp ON attempts(knowledge_point_id);
"""

# 旧 A 后端创建的 wrong_questions 少这些列；启动时做一次轻量迁移。
_EXTRA_WRONG_COLUMNS = {
    "user_id": "TEXT NOT NULL DEFAULT 'demo'",
    "qtype": "TEXT NOT NULL DEFAULT 'unknown'",
    "reason_tag": "TEXT NOT NULL DEFAULT '未分类'",
    "confidence": "REAL NOT NULL DEFAULT 1.0",
    "evidence": "TEXT NOT NULL DEFAULT ''",
    "need_review": "INTEGER NOT NULL DEFAULT 0",
    "degraded": "INTEGER NOT NULL DEFAULT 0",
    "source": "TEXT NOT NULL DEFAULT 'manual'",
}


def db_path() -> Path:
    return Path(settings.db_path)


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_conn():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_columns(conn: sqlite3.Connection) -> None:
    rows = conn.execute("PRAGMA table_info(wrong_questions)").fetchall()
    existing = {row["name"] for row in rows}
    for name, definition in _EXTRA_WRONG_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE wrong_questions ADD COLUMN {name} {definition}")


def init_db() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _ensure_columns(conn)


def sync_knowledge_points(points: Iterable[dict]) -> int:
    """幂等同步 18 个知识点。"""
    with get_conn() as conn:
        for kp in points:
            conn.execute(
                "INSERT OR REPLACE INTO knowledge_points "
                "(id, name, group_name, description, order_idx) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    kp["id"],
                    kp["name"],
                    kp.get("group"),
                    kp.get("description"),
                    int(kp.get("order", 0) or 0),
                ),
            )
        return conn.execute("SELECT COUNT(*) FROM knowledge_points").fetchone()[0]


def clear_attempts() -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM attempts")
        return cur.rowcount
