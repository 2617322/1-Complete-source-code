"""A 后端接口（原 8001 后端，路径保持不变）。

合并后由根目录 ``main.py`` 挂载到同一个 FastAPI 应用，端口 8000。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app import catalog, config
from app import generator as c_generator
from app import llm as c_llm
from app import offline as c_offline
from app.config import ConfigError
from app.schemas import GenerateRequest as CGenerateRequest
from ctutor.models import (
    AskRequest,
    AskResponse,
    ExerciseRequest,
    ExerciseResponse,
    JudgeRequest,
    JudgeResponse,
    WeakPoint,
    WrongQuestionCreate,
    WrongQuestionResponse,
)
from ctutor.service import build_classifier
from ctutor.services.judge import _to_letter, judge_answer

router = APIRouter(tags=["assistant"])

DIFFICULTY_MAP = {"easy": 1, "medium": 3, "hard": 5}


def _classifier(request: Request):
    classifier = getattr(request.app.state, "classifier", None)
    if classifier is None:
        classifier = build_classifier()
        request.app.state.classifier = classifier
    return classifier


def _to_response(row: dict) -> WrongQuestionResponse:
    return WrongQuestionResponse(
        id=row["id"],
        question_text=row["question_text"],
        my_answer=row.get("my_answer") or "",
        correct_answer=row.get("correct_answer") or "",
        error_reason=row.get("error_reason") or "",
        knowledge_point_id=row.get("knowledge_point_id"),
        created_at=row["created_at"],
    )


@router.get("/ping")
def ping() -> dict:
    return {"status": "ok", "service": "c-tutor-assistant", "offline_mode": config.offline_mode()}


@router.get("/config")
def get_config() -> dict:
    return config.describe()


@router.get("/config/test")
def config_test() -> dict:
    """永远返回 200，用 ok 字段区分成功/失败，方便前端展示原因。"""
    if not config.llm_configured():
        return {
            "ok": False,
            "offline": config.allow_rule_fallback(),
            "error": config.missing_key_message(),
        }
    try:
        sample = c_llm.chat(
            [
                {"role": "system", "content": "你是连接测试助手。"},
                {"role": "user", "content": "只回复两个字母：OK"},
            ]
        )
        return {
            "ok": True,
            "model": config.get_llm_model(),
            "base_url": config.get_llm_base_url(),
            "sample": (sample or "")[:80],
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": config.get_llm_model(),
            "base_url": config.get_llm_base_url(),
            "error": f"{type(exc).__name__}: {exc}",
        }


@router.post("/wrong-question", response_model=WrongQuestionResponse)
def create_wrong_question(payload: WrongQuestionCreate, request: Request):
    classifier = _classifier(request)
    manual_kp = (payload.knowledge_point_id or "").strip()

    if manual_kp:
        kp_id = catalog.normalize(manual_kp)
        if not catalog.exists(kp_id):
            raise HTTPException(
                status_code=422,
                detail=f"非法知识点 id: {manual_kp}，必须是 C01–C18 或旧版 8 个英文 id 之一",
            )
        new_id = classifier.repo.add_manual(
            "demo",
            payload.question_text,
            payload.my_answer,
            kp_id,
            correct_answer=payload.correct_answer,
            error_reason=payload.error_reason,
        )
    else:
        try:
            result = classifier.classify(
                payload.question_text,
                payload.my_answer or None,
                user_id="demo",
                persist=False,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if result.out_of_scope:
            raise HTTPException(status_code=422, detail="这看起来不是 C 语言的题目，已忽略")

        kp_id = catalog.normalize(result.kp_id) if result.kp_id else "C18"
        source = "rule" if result.degraded else "llm"
        new_id = classifier.repo.add_mistake(
            "demo",
            payload.question_text,
            payload.my_answer,
            result,
            source=source,
            correct_answer=payload.correct_answer,
            error_reason=payload.error_reason,
        )

    row = classifier.repo.get_mistake(new_id)
    if row is None:
        raise HTTPException(status_code=500, detail="错题保存后读取失败")
    return _to_response(row)


@router.get("/weak-points", response_model=list[WeakPoint])
def weak_points(request: Request):
    classifier = _classifier(request)
    # 保持原接口语义：统计所有已录入错题（包括待人工确认）。
    counts = classifier.repo.weakness_counts("demo", include_review=True)
    return [
        WeakPoint(knowledge_point_id=item["kp_id"], count=int(item["n"]))
        for item in counts
    ]


@router.post("/generate-exercise", response_model=ExerciseResponse)
def generate_exercise(payload: ExerciseRequest):
    kp_id = catalog.normalize(payload.knowledge_point_id)
    if not catalog.exists(kp_id):
        raise HTTPException(status_code=422, detail=f"未知知识点: {payload.knowledge_point_id}")

    try:
        exercise, _meta = c_generator.generate(
            CGenerateRequest(
                knowledge_point_id=kp_id,
                difficulty=DIFFICULTY_MAP[payload.difficulty],
                type="single_choice",
            )
        )
    except c_generator.GenerationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except c_llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    options = [f"{opt.key}. {opt.text}" for opt in exercise.options]
    return ExerciseResponse(
        question=exercise.stem,
        options=options,
        correct_option=exercise.answer,
        explanation=exercise.explanation,
        difficulty=payload.difficulty,
    )


@router.post("/judge", response_model=JudgeResponse)
def judge(payload: JudgeRequest):
    user_letter = _to_letter(payload.user_answer, payload.options)
    correct_letter = _to_letter(payload.correct_option, payload.options)
    if not user_letter or not correct_letter:
        raise HTTPException(status_code=422, detail="答案无法归一化为 A/B/C/D")
    return JudgeResponse(
        correct=judge_answer(payload.user_answer, payload.correct_option, payload.options),
        user_letter=user_letter,
        correct_letter=correct_letter,
    )


@router.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="问题不能为空")

    if config.offline_mode():
        return AskResponse(answer=c_offline.answer_question(question))

    kp_text = "\n".join(
        f"{kp['id']} {kp['name']}：{kp['description']}" for kp in catalog.all_points()
    )
    try:
        answer = c_llm.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是 C 语言助教，只能回答 C 语言相关问题。"
                        "如果问题与 C 语言无关，礼貌拒绝并提示只回答 C 语言内容。"
                    ),
                },
                {
                    "role": "user",
                    "content": f"可回答的知识点范围：\n{kp_text}\n\n请用简洁中文回答，200 字以内。\n\n问题：{question}",
                },
            ]
        )
    except c_llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=f"问答失败：{exc}") from exc
    return AskResponse(answer=answer)


@router.get("/wrong-questions", response_model=list[WrongQuestionResponse])
def list_wrong_questions(request: Request, limit: int = 50):
    limit = max(1, min(int(limit), 200))
    classifier = _classifier(request)
    rows = classifier.repo.list_mistakes("demo", limit=limit)
    return [_to_response(row) for row in rows]
