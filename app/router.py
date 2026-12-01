"""HTTP 接口：给 D（前端）和 A（统计）用的契约。

错误码约定（答辩时可以直接讲这一页）：
- 422  参数不合法 / 模型生成的题目不合规（可重试，不写库）
- 404  题目不存在（一般是前端缓存了过期 exercise_id）
- 502  模型服务不可用（网络、鉴权、超时）
- 503  服务器缺少 C 编译器（环境问题，不是学生的错）
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from . import catalog, generator, judge, sandbox, store
from .llm import LLMError
from .schemas import (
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
    }


@router.get("/knowledge-points")
def knowledge_points() -> list[dict]:
    """前端下拉框用：只返回 id / name / description，不带提示词用的内部字段也无妨。"""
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
    else:
        if not (sub.answer or "").strip():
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
    """临时统计接口；A 做完 SQLite 后由 A 的版本替换。"""
    return {"by_knowledge_point": store.stats_by_knowledge_point()}
