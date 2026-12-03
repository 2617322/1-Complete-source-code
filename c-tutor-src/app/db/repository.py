# -*- coding: utf-8 -*-
"""数据访问层。用标准库 sqlite3，不引 ORM：表少、查询少，评审一行命令能跑起来更重要。"""
from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


class Repository:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")   # 读写不互相阻塞
        return conn

    @contextmanager
    def _session(self):
        """with 语句只负责提交不负责关闭，这里显式关掉，避免 Windows 下文件被锁。"""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._session() as conn:
            conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))

    # ---------- 知识点 ----------

    def sync_knowledge_points(self, kps: list) -> int:
        """把 knowledge_points.json 同步进库；幂等，可随容器启动反复执行。"""
        with self._session() as conn:
            for kp in kps:
                conn.execute(
                    "INSERT OR REPLACE INTO knowledge_points "
                    "(id, name, group_name, description, order_idx) VALUES (?, ?, ?, ?, ?)",
                    (kp["id"], kp["name"], kp.get("group"), kp.get("description"), kp.get("order", 0)),
                )
            return conn.execute("SELECT COUNT(*) FROM knowledge_points").fetchone()[0]

    # ---------- 错题 ----------

    def add_mistake(self, user_id: str, raw_stem: str, raw_answer, result, source: str = "llm") -> int:
        with self._session() as conn:
            cursor = conn.execute(
                "INSERT INTO mistakes (user_id, raw_stem, raw_answer, kp_id, qtype, reason_tag,"
                " confidence, evidence, need_review, degraded, source, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, raw_stem, raw_answer, result.kp_id, result.qtype, result.reason_tag,
                 result.confidence, result.evidence, int(result.need_review),
                 int(result.degraded), source, time.strftime("%Y-%m-%dT%H:%M:%S")),
            )
            return int(cursor.lastrowid)

    def list_mistakes(self, user_id: str, only_review: bool = False, limit: int = 100) -> list:
        sql = ("SELECT id, raw_stem, kp_id, qtype, reason_tag, confidence, evidence,"
               " need_review, degraded, source, created_at FROM mistakes WHERE user_id = ?")
        params: list = [user_id]
        if only_review:
            sql += " AND need_review = 1"
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._session() as conn:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def update_kp(self, mistake_id: int, kp_id: str, reviewer: str = "manual") -> bool:
        """人工复核：改正知识点后清掉待复核标记，并把来源标成人工。"""
        with self._session() as conn:
            cursor = conn.execute(
                "UPDATE mistakes SET kp_id = ?, need_review = 0, source = ?, confidence = 1.0"
                " WHERE id = ?",
                (kp_id, reviewer, mistake_id),
            )
            return cursor.rowcount > 0

    # ---------- 给"针对性练习"用的聚合 ----------

    def weakness_counts(self, user_id: str, include_review: bool = False) -> list:
        """每个知识点的错题数。功能③的出题优先级直接吃这张表。"""
        sql = ("SELECT kp_id, COUNT(*) AS n FROM mistakes"
               " WHERE user_id = ? AND kp_id IS NOT NULL")
        if not include_review:
            sql += " AND need_review = 0"   # 未复核的脏数据不进统计
        sql += " GROUP BY kp_id ORDER BY n DESC"
        with self._session() as conn:
            return [dict(row) for row in conn.execute(sql, (user_id,)).fetchall()]

    def close(self) -> None:
        pass