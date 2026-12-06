# -*- coding: utf-8 -*-
"""薄弱点统计：COUNT + GROUP BY，结果确定性可复现。"""
from typing import List, Dict

from app.database import get_conn


def weak_points() -> List[Dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT knowledge_point_id, COUNT(*) AS cnt
            FROM wrong_questions
            WHERE knowledge_point_id IS NOT NULL
              AND knowledge_point_id <> ''
            GROUP BY knowledge_point_id
            ORDER BY cnt DESC, knowledge_point_id ASC
            """
        ).fetchall()
    return [
        {"knowledge_point_id": r["knowledge_point_id"], "count": int(r["cnt"])}
        for r in rows
    ]