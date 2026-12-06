"""接口层测试：不调真实模型（monkeypatch 掉 generator.generate）。"""

from fastapi.testclient import TestClient

from app import generator, store
from app.main import app
from app.schemas import Exercise
from tests.fixtures_data import VALID_CHOICE

client = TestClient(app)


def test_health():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["knowledge_points"] >= 1


def test_knowledge_points_list():
    resp = client.get("/api/knowledge-points")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()]
    assert "C05" in ids
    assert "loop" not in ids  # 旧英文 id 通过 /api/exercises 入参兼容，不再出现在目录里
    assert all("name" in item for item in resp.json())


def test_create_exercise_never_leaks_answer(monkeypatch):
    exercise = Exercise.model_validate(VALID_CHOICE)
    monkeypatch.setattr(
        generator, "generate", lambda req: (exercise, {"attempts": 1, "warnings": []})
    )

    resp = client.post("/api/exercises", json={"knowledge_point_id": "loop", "difficulty": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["exercise_id"] == exercise.exercise_id
    for leaked in ("answer", "test_cases", "explanation"):
        assert leaked not in body


def test_unknown_knowledge_point_returns_422():
    resp = client.post("/api/exercises", json={"knowledge_point_id": "nope", "difficulty": 2})
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "UNKNOWN_KNOWLEDGE_POINT"


def test_generation_failure_returns_422(monkeypatch):
    def boom(req):
        raise generator.GenerationError(["options: 单选题至少需要 2 个选项"], 3)

    monkeypatch.setattr(generator, "generate", boom)
    resp = client.post("/api/exercises", json={"knowledge_point_id": "loop", "difficulty": 2})
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["code"] == "EXERCISE_SCHEMA_INVALID"
    assert detail["attempts"] == 3


def test_invalid_request_body_returns_422():
    resp = client.post("/api/exercises", json={"knowledge_point_id": "loop", "difficulty": 9})
    assert resp.status_code == 422


def test_submit_choice_correct_and_wrong(choice_exercise):
    store.save_exercise(choice_exercise)
    url = f"/api/exercises/{choice_exercise.exercise_id}/submit"

    right = client.post(url, json={"answer": "A"})
    assert right.status_code == 200
    assert right.json()["is_correct"] is True
    assert right.json()["correct_answer"] == "A"
    assert right.json()["knowledge_point_id"] == "loop"

    wrong = client.post(url, json={"answer": "B"})
    assert wrong.status_code == 200
    assert wrong.json()["is_correct"] is False
    assert wrong.json()["error_type"] == "wrong_answer"
    assert wrong.json()["score"] == 0.0


def test_submit_without_answer_returns_422(choice_exercise):
    store.save_exercise(choice_exercise)
    resp = client.post(
        f"/api/exercises/{choice_exercise.exercise_id}/submit", json={}
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "MISSING_ANSWER"


def test_submit_unknown_exercise_returns_404():
    resp = client.post("/api/exercises/does-not-exist/submit", json={"answer": "A"})
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "EXERCISE_NOT_FOUND"


def test_stats_by_knowledge_point(choice_exercise):
    store.save_exercise(choice_exercise)
    url = f"/api/exercises/{choice_exercise.exercise_id}/submit"
    client.post(url, json={"answer": "A"})
    client.post(url, json={"answer": "B"})

    resp = client.get("/api/stats")
    data = resp.json()["by_knowledge_point"]["loop"]
    assert data["total"] == 2
    assert data["correct"] == 1
    assert data["accuracy"] == 0.5
