# -*- coding: utf-8 -*-
"""把 data/sample_wrong_questions.json 导入 SQLite。幂等：已有数据则跳过。"""
import json
from datetime import datetime
from pathlib import Path

# 因为 seed_data.py 在外层，而 database.py 在 app 里面，所以需要这样导入
from app.database import init_db, get_conn

# 注意这里：加上了 "app"，指向 app/data 文件夹
DATA_DIR = Path(__file__).parent / "app" / "data"


def main() -> None:
    init_db()
    with open(DATA_DIR / "sample_wrong_questions.json", encoding="utf-8") as f:
        samples = json.load(f)

    with get_conn() as conn:
        existing = conn.execute(
            "SELECT COUNT(*) AS c FROM wrong_questions"
        ).fetchone()["c"]
        if existing > 0:
            print(f"已有 {existing} 条数据，跳过 seeding。")
            return

        now = datetime.utcnow().isoformat(timespec="seconds")
        for item in samples:
            conn.execute(
                """
                INSERT INTO wrong_questions
                    (question_text, my_answer, correct_answer, error_reason,
                     knowledge_point_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    item["question_text"],
                    item.get("my_answer", ""),
                    item.get("correct_answer", ""),
                    item.get("error_reason", ""),
                    item.get("knowledge_point_id"),
                    item.get("created_at") or now,
                ),
            )
    print(f"已导入 {len(samples)} 条示例错题。")


if __name__ == "__main__":
    main()
