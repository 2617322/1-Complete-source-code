"""合并后入口的契约测试：所有旧路径必须仍然存在。"""

from app import catalog
from main import app


def test_all_original_paths_are_registered():
    paths = set(app.openapi()["paths"])
    expected = {
        "/",
        "/api/health",
        "/api/knowledge-points",
        "/api/exercises",
        "/api/exercises/{exercise_id}/submit",
        "/api/stats",
        "/ping",
        "/config",
        "/config/test",
        "/wrong-question",
        "/weak-points",
        "/generate-exercise",
        "/judge",
        "/ask",
        "/wrong-questions",
    }
    assert expected <= paths


def test_legacy_knowledge_point_aliases():
    assert catalog.normalize("loop") == "C05"
    assert catalog.normalize("array") == "C08"
    assert catalog.normalize("string") == "C10"
    assert catalog.normalize("function") == "C06"
    assert catalog.normalize("C01") == "C01"
