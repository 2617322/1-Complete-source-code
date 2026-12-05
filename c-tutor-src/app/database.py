# -*- coding: utf-8 -*-
"""SQLite 连接与建表。数据文件默认落在 app/data/wrong_questions.db。"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_DB_PATH = str(DATA_DIR / "wrong_questions.db")
DB_PATH = os.getenv("DB_PATH", DEFAULT_DB_PATH)


def init_db() -> None:
    """幂等建表：wrong_questions + knowledge_point_id 索引。"""
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS wrong_questions (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                question_text      TEXT NOT NULL,
                my_answer          TEXT DEFAULT '',
                correct_answer     TEXT DEFAULT '',
                error_reason       TEXT DEFAULT '',
                knowledge_point_id TEXT,
                created_at         TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_wq_kp "
            "ON wrong_questions(knowledge_point_id)"
        )


@contextmanager
def get_conn():
    """每次调用新建连接，用完即关（SQLite 足够）。失败回滚。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()