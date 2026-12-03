"""临时存储层：先用内存字典，等 A 的 SQLite 做好后替换这里的函数即可。

对上层暴露的接口保持不变：
    save_exercise(ex, meta) -> exercise_id
    get_exercise(exercise_id) -> Exercise | None
    save_attempt(result) -> None
    list_attempts(exercise_id=None) -> list[JudgeResult]

A 接入 SQLite 时，只需要把下面 4 个函数改成读写数据库，
router.py 一行都不用动。
"""

from __future__ import annotations

from .schemas import Exercise, JudgeResult

_EXERCISES: dict[str, dict] = {}
_ATTEMPTS: list[JudgeResult] = []


def save_exercise(ex: Exercise, meta: dict | None = None) -> str:
    _EXERCISES[ex.exercise_id] = {"exercise": ex, "meta": meta or {}}
    return ex.exercise_id


def get_exercise(exercise_id: str) -> Exercise | None:
    item = _EXERCISES.get(exercise_id)
    return item["exercise"] if item else None


def save_attempt(result: JudgeResult) -> None:
    _ATTEMPTS.append(result)


def list_attempts(exercise_id: str | None = None) -> list[JudgeResult]:
    if exercise_id is None:
        return list(_ATTEMPTS)
    return [a for a in _ATTEMPTS if a.exercise_id == exercise_id]


def stats_by_knowledge_point() -> dict[str, dict]:
    """给 A 的统计接口做参考：按知识点聚合正确率。"""
    stats: dict[str, dict] = {}
    for attempt in _ATTEMPTS:
        item = stats.setdefault(
            attempt.knowledge_point_id,
            {"total": 0, "correct": 0},
        )
        item["total"] += 1
        item["correct"] += 1 if attempt.is_correct else 0
    for item in stats.values():
        item["accuracy"] = round(item["correct"] / item["total"], 3) if item["total"] else 0.0
    return stats


def reset() -> None:
    """测试用：清空内存数据。"""
    _EXERCISES.clear()
    _ATTEMPTS.clear()
