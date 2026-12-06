"""题目与判题记录的 SQLite 持久化层。

对上层仍然暴露原来的函数签名，router 不需要关心存储细节：
    save_exercise(ex, meta) -> exercise_id
    get_exercise(exercise_id) -> Exercise | None
    save_attempt(result) -> None
    list_attempts(exercise_id=None) -> list[JudgeResult]
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.db import clear_attempts, get_conn, init_db
from app.schemas import Exercise, JudgeResult

init_db()


def _now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def save_exercise(ex: Exercise, meta: dict | None = None) -> str:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO exercises "
            "(exercise_id, knowledge_point_id, difficulty, payload, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                ex.exercise_id,
                ex.knowledge_point_id,
                ex.difficulty,
                ex.model_dump_json(),
                _now(),
            ),
        )
    return ex.exercise_id


def get_exercise(exercise_id: str) -> Exercise | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT payload FROM exercises WHERE exercise_id = ?", (exercise_id,)
        ).fetchone()
    if row is None:
        return None
    try:
        return Exercise.model_validate_json(row["payload"])
    except Exception:
        return None


def save_attempt(result: JudgeResult) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO attempts "
            "(exercise_id, knowledge_point_id, is_correct, score, payload, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                result.exercise_id,
                result.knowledge_point_id,
                int(result.is_correct),
                result.score,
                result.model_dump_json(),
                _now(),
            ),
        )


def list_attempts(exercise_id: str | None = None) -> list[JudgeResult]:
    sql = "SELECT payload FROM attempts"
    params: tuple = ()
    if exercise_id is not None:
        sql += " WHERE exercise_id = ?"
        params = (exercise_id,)
    sql += " ORDER BY id"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [JudgeResult.model_validate_json(row["payload"]) for row in rows]


def stats_by_knowledge_point() -> dict[str, dict]:
    """按知识点聚合正确率，结果确定性可复现。"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT knowledge_point_id, COUNT(*) AS total, "
            "COALESCE(SUM(is_correct), 0) AS correct "
            "FROM attempts GROUP BY knowledge_point_id"
        ).fetchall()
    stats: dict[str, dict] = {}
    for row in rows:
        total = int(row["total"])
        correct = int(row["correct"])
        stats[row["knowledge_point_id"]] = {
            "total": total,
            "correct": correct,
            "accuracy": round(correct / total, 3) if total else 0.0,
        }
    return stats


def reset() -> None:
    """测试用：清空题目和判题记录。"""
    with get_conn() as conn:
        conn.execute("DELETE FROM attempts")
        conn.execute("DELETE FROM exercises")


def clear_all_attempts() -> int:
    return clear_attempts()
