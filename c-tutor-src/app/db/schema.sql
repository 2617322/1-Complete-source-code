-- 错题归类模块用到的最小表结构；其余业务表由后端同学扩展
CREATE TABLE IF NOT EXISTS knowledge_points (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    group_name  TEXT,
    description TEXT,
    order_idx   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS mistakes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    raw_stem    TEXT NOT NULL,
    raw_answer  TEXT,
    kp_id       TEXT REFERENCES knowledge_points(id),
    qtype       TEXT,
    reason_tag  TEXT,
    confidence  REAL,
    evidence    TEXT,
    need_review INTEGER NOT NULL DEFAULT 0,
    degraded    INTEGER NOT NULL DEFAULT 0,
    source      TEXT NOT NULL DEFAULT 'llm',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mistakes_user   ON mistakes(user_id);
CREATE INDEX IF NOT EXISTS idx_mistakes_kp     ON mistakes(kp_id);
CREATE INDEX IF NOT EXISTS idx_mistakes_review ON mistakes(need_review);
