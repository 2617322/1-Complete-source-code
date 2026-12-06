"""C 出题 / 判题接口（原 8000 后端，路径保持不变）。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import catalog, generator, judge, sandbox, store
from app.config import offline_mode
from app.llm import LLMError
from app.schemas import (
    ExercisePublic,
    GenerateRequest,
    JudgeResult,
    Submission,
)

router = APIRouter(prefix="/api", tags=["exercise"])


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "compiler": sandbox.has_compiler(),
        "knowledge_points": len(catalog.all_points()),
        "offline_mode": offline_mode(),
    }


@router.get("/knowledge-points")
def knowledge_points() -> list[dict]:
    """前端下拉框用：统一返回 18 个 C01–C18。"""
    return [
        {"id": kp["id"], "name": kp["name"], "description": kp["description"]}
        for kp in catalog.all_points()
    ]


@router.post("/exercises", response_model=ExercisePublic)
def create_exercise(req: GenerateRequest) -> ExercisePublic:
    if not catalog.exists(req.knowledge_point_id):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "UNKNOWN_KNOWLEDGE_POINT",
                "message": f"知识点不存在：{req.knowledge_point_id}",
            },
        )

    # 旧英文 id（loop/array...）统一映射到 C05/C08...
    req = req.model_copy(
        update={"knowledge_point_id": catalog.normalize(req.knowledge_point_id)}
    )

    try:
        exercise, meta = generator.generate(req)
    except generator.GenerationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "EXERCISE_SCHEMA_INVALID",
                "message": "模型输出未通过结构校验，已重试",
                "attempts": exc.attempts,
                "errors": exc.errors,
            },
        ) from exc
    except LLMError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "LLM_UNAVAILABLE", "message": str(exc)},
        ) from exc

    store.save_exercise(exercise, meta)
    return ExercisePublic.from_exercise(exercise)


@router.post("/exercises/{exercise_id}/submit", response_model=JudgeResult)
def submit(exercise_id: str, sub: Submission) -> JudgeResult:
    exercise = store.get_exercise(exercise_id)
    if exercise is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "EXERCISE_NOT_FOUND", "message": "题目不存在或已过期"},
        )

    if exercise.type == "code":
        if not (sub.code or "").strip():
            raise HTTPException(
                status_code=422,
                detail={"code": "MISSING_CODE", "message": "编程题需要提交 code 字段"},
            )
    elif not (sub.answer or "").strip():
        raise HTTPException(
            status_code=422,
            detail={"code": "MISSING_ANSWER", "message": "请提交 answer 字段"},
        )

    try:
        result = judge.judge(exercise, sub)
    except sandbox.CompilerUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "COMPILER_UNAVAILABLE", "message": str(exc)},
        ) from exc

    store.save_attempt(result)
    return result


@router.get("/stats")
def stats() -> dict:
    return {"by_knowledge_point": store.stats_by_knowledge_point()}


@router.post("/stats/reset")
def reset_stats() -> dict:
    """清空练习/判题记录（前端“清空记录”按钮使用）。"""
    deleted = store.clear_all_attempts()
    return {"ok": True, "deleted": deleted}
