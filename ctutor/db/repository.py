"""A 模块数据访问层：复用统一 SQLite 的 ``wrong_questions`` 表。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.db import get_conn, init_db


def _now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


class Repository:
    def __init__(self, db_path=None):
        self.db_path = Path(db_path) if db_path else None
        # db_path 由 app.config 统一提供；这里只负责确保表存在。
        init_db()

    # ---------- 知识点 ----------

    def sync_knowledge_points(self, kps: list) -> int:
        from app.db import sync_knowledge_points

        return sync_knowledge_points(kps)

    # ---------- 错题 ----------

    def add_mistake(
        self,
        user_id: str,
        raw_stem: str,
        raw_answer,
        result,
        source: str = "llm",
        *,
        correct_answer: str = "",
        error_reason: str = "",
    ) -> int:
        with get_conn() as conn:
            cursor = conn.execute(
                "INSERT INTO wrong_questions "
                "(user_id, question_text, my_answer, correct_answer, error_reason, "
                "knowledge_point_id, qtype, reason_tag, confidence, evidence, "
                "need_review, degraded, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    raw_stem,
                    raw_answer or "",
                    correct_answer or "",
                    error_reason or "",
                    result.kp_id,
                    result.qtype,
                    result.reason_tag,
                    result.confidence,
                    result.evidence,
                    int(result.need_review),
                    int(result.degraded),
                    source,
                    _now(),
                ),
            )
            return int(cursor.lastrowid)

    def add_manual(
        self,
        user_id: str,
        raw_stem: str,
        raw_answer,
        kp_id: str,
        *,
        correct_answer: str = "",
        error_reason: str = "",
    ) -> int:
        with get_conn() as conn:
            cursor = conn.execute(
                "INSERT INTO wrong_questions "
                "(user_id, question_text, my_answer, correct_answer, error_reason, "
                "knowledge_point_id, qtype, reason_tag, confidence, evidence, "
                "need_review, degraded, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'unknown', '未分类', 1.0, '手动指定', 0, 0, 'manual', ?)",
                (
                    user_id,
                    raw_stem,
                    raw_answer or "",
                    correct_answer or "",
                    error_reason or "",
                    kp_id,
                    _now(),
                ),
            )
            return int(cursor.lastrowid)

    def get_mistake(self, mistake_id: int) -> dict | None:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM wrong_questions WHERE id = ?", (mistake_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_mistakes(
        self,
        user_id: str,
        only_review: bool = False,
        limit: int = 100,
    ) -> list:
        sql = (
            "SELECT id, question_text, my_answer, correct_answer, error_reason, "
            "knowledge_point_id, qtype, reason_tag, confidence, evidence, "
            "need_review, degraded, source, created_at "
            "FROM wrong_questions WHERE user_id = ?"
        )
        params: list = [user_id]
        if only_review:
            sql += " AND need_review = 1"
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with get_conn() as conn:
            rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
        # 兼容 B 模块 render.py 使用的字段名
        for row in rows:
            row["raw_stem"] = row["question_text"]
            row["raw_answer"] = row["my_answer"]
            row["kp_id"] = row["knowledge_point_id"]
        return rows

    def update_kp(self, mistake_id: int, kp_id: str, reviewer: str = "manual") -> bool:
        with get_conn() as conn:
            cursor = conn.execute(
                "UPDATE wrong_questions SET knowledge_point_id = ?, need_review = 0, "
                "source = ?, confidence = 1.0, degraded = 0 WHERE id = ?",
                (kp_id, reviewer, mistake_id),
            )
            return cursor.rowcount > 0

    # ---------- 聚合 ----------

    def weakness_counts(self, user_id: str, include_review: bool = False) -> list:
        sql = (
            "SELECT knowledge_point_id AS kp_id, COUNT(*) AS n "
            "FROM wrong_questions WHERE user_id = ? AND knowledge_point_id IS NOT NULL "
            "AND knowledge_point_id <> ''"
        )
        if not include_review:
            sql += " AND need_review = 0"
        sql += " GROUP BY knowledge_point_id ORDER BY n DESC, kp_id ASC"
        with get_conn() as conn:
            return [dict(row) for row in conn.execute(sql, (user_id,)).fetchall()]

    def close(self) -> None:
        pass
