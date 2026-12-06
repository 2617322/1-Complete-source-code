# -*- coding: utf-8 -*-
"""
FastAPI 入口。

接口清单：
  GET  /ping                    健康检查
  GET  /config                  配置自检（是否配好 LLM_API_KEY / 模型 / 兜底开关）
  GET  /config/test             最小连通性测试（真的发一次请求给大模型）
  POST /wrong-question          错题录入（自动归类 或 手动指定）
  GET  /weak-points             薄弱点统计（COUNT + GROUP BY）
  POST /generate-exercise       针对性出题（ExerciseResponse 校验，失败 422）
  POST /judge                   判题（确定性，字符串精确匹配）
  POST /ask                     知识点问答（限定 C 语言范围）
  GET  /wrong-questions         错题列表（调试 / 前端扩展用）
"""
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.config import ConfigError
from app.database import init_db, get_conn
from app.llm_client import (
    classify_knowledge_point, generate_exercise, answer_question,
    test_llm, VALID_IDS,
)
from app.models import (
    WrongQuestionCreate, WrongQuestionResponse,
    WeakPoint, ExerciseRequest, ExerciseResponse,
    AskRequest, AskResponse, JudgeRequest, JudgeResponse,
)
from app.services.judge import judge_answer, _to_letter
from app.services.stats import weak_points

logger = logging.getLogger("c_tutor")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- 服务启动前执行 ----
    if not config.llm_configured():
        if config.allow_rule_fallback():
            logger.warning(
                "没有可用的 LLM_API_KEY，已启用 ALLOW_RULE_FALLBACK 规则兜底"
                "（归类与出题结果为占位内容，仅供验证链路）。"
            )
        else:
            logger.warning(
                "后端已启动，但没有可用的 LLM_API_KEY：录入错题时会返回 503。\n"
                "请在 %s 中配置 LLM_API_KEY（可参考 .env.example），"
                "或在仅验证链路时设置 ALLOW_RULE_FALLBACK=true。",
                config.ENV_FILE,
            )
    init_db()
    yield
    # ---- 服务关闭后执行（如果有清理逻辑写在这里，没有可留空） ----


app = FastAPI(title="C 语言错题 AI 助教", version="1.0.0", lifespan=lifespan)

# 前端是 Streamlit，本身在服务端发请求，不强制需要 CORS；
# 但打开可以方便本地 Postman / 浏览器 / 未来扩展的浏览器直连。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


@app.exception_handler(ConfigError)
async def config_error_handler(request, exc: ConfigError):
    """配置缺失属于“服务端暂时不可用”，用 503 而不是 500。

    这样前端能明确区分：
    - 503：后端配置问题（去改 .env）
    - 500：真的调用失败（网络 / 模型返回不合法）
    """
    return JSONResponse(
        status_code=503,
        content={
            "detail": str(exc),
            "hint": "修改项目根目录的 .env 后重启后端；可直接访问 /config 查看当前配置状态",
        },
    )


# ---------------------------------------------------------------------------
# 健康检查 / 配置自检
# ---------------------------------------------------------------------------
@app.get("/ping")
def ping():
    return {"status": "ok"}


@app.get("/config")
def get_config():
    """不返回 Key 明文，只返回脱敏信息，方便前端提示 + 排查。"""
    return config.describe()


@app.get("/config/test")
def config_test():
    """真的发一次极小请求，验证 Key / BaseURL / Model 是否可用。

    永远返回 200，用 ok 字段区分成功失败，便于前端直接展示原因。
    """
    if not config.llm_configured():
        return {"ok": False, "error": config.missing_key_message()}
    try:
        sample = test_llm()
        return {
            "ok": True,
            "model": config.get_llm_model(),
            "base_url": config.get_llm_base_url(),
            "sample": (sample or "")[:80],
        }
    except Exception as e:
        return {
            "ok": False,
            "model": config.get_llm_model(),
            "base_url": config.get_llm_base_url(),
            "error": f"{type(e).__name__}: {e}",
        }


# ---------------------------------------------------------------------------
# 错题录入
# ---------------------------------------------------------------------------
@app.post("/wrong-question", response_model=WrongQuestionResponse)
def create_wrong_question(payload: WrongQuestionCreate):
    kp_id: Optional[str] = payload.knowledge_point_id

    if kp_id:
        # 手动指定也必须合法，防止脏数据
        if kp_id not in VALID_IDS:
            raise HTTPException(
                status_code=422,
                detail=f"非法知识点 id: {kp_id}，必须是 {sorted(VALID_IDS)} 之一",
            )
    else:
        try:
            kp_id = classify_knowledge_point(
                payload.question_text, payload.error_reason
            )
        except ConfigError:
            # 交给全局处理器转 503，明确告诉用户是配置问题
            raise
        except RuntimeError as e:
            # 归类失败明确报错，不静默落库（e 已包含“已重试 2 次”与最后一次原因）
            raise HTTPException(status_code=500, detail=str(e))

    created_at = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(
        timespec="seconds"
    )
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO wrong_questions
                (question_text, my_answer, correct_answer, error_reason,
                 knowledge_point_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                payload.question_text,
                payload.my_answer or "",
                payload.correct_answer or "",
                payload.error_reason or "",
                kp_id,
                created_at,
            ),
        )
        new_id = cur.lastrowid

    return WrongQuestionResponse(
        id=new_id,
        question_text=payload.question_text,
        my_answer=payload.my_answer or "",
        correct_answer=payload.correct_answer or "",
        error_reason=payload.error_reason or "",
        knowledge_point_id=kp_id,
        created_at=created_at,
    )


# ---------------------------------------------------------------------------
# 薄弱点统计
# ---------------------------------------------------------------------------
@app.get("/weak-points", response_model=List[WeakPoint])
def get_weak_points():
    return weak_points()


# ---------------------------------------------------------------------------
# 出题
# ---------------------------------------------------------------------------
@app.post("/generate-exercise", response_model=ExerciseResponse)
def create_exercise(payload: ExerciseRequest):
    if payload.knowledge_point_id not in VALID_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"未知知识点: {payload.knowledge_point_id}",
        )
    try:
        data = generate_exercise(payload.knowledge_point_id, payload.difficulty)
    except ConfigError:
        raise
    except RuntimeError as e:
        # generate_exercise 内部已做两次重试 + ExerciseResponse 校验，
        # 到这里说明两次都失败 → 把最后一次原因直接暴露给前端
        raise HTTPException(status_code=500, detail=str(e))
    except ValueError as e:
        # Pydantic 校验失败（极端情况下）→ 422
        raise HTTPException(status_code=422, detail=str(e))

    # 再兜一道 Pydantic 校验，保证出口结构
    try:
        return ExerciseResponse(**data)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"题目结构不合法：{e}")


# ---------------------------------------------------------------------------
# 判题（可选接口，前端目前用本地精确匹配，这里保持一致实现）
# ---------------------------------------------------------------------------
@app.post("/judge", response_model=JudgeResponse)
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


# ---------------------------------------------------------------------------
# 问答
# ---------------------------------------------------------------------------
@app.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest):
    try:
        answer = answer_question(payload.question)
    except ConfigError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=f"问答失败：{e}")
    return AskResponse(answer=answer)


# ---------------------------------------------------------------------------
# 调试：错题列表（前端可选扩展）
# ---------------------------------------------------------------------------
@app.get("/wrong-questions", response_model=List[WrongQuestionResponse])
def list_wrong_questions(limit: int = 50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM wrong_questions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        WrongQuestionResponse(
            id=r["id"],
            question_text=r["question_text"],
            my_answer=r["my_answer"] or "",
            correct_answer=r["correct_answer"] or "",
            error_reason=r["error_reason"] or "",
            knowledge_point_id=r["knowledge_point_id"],
            created_at=r["created_at"],
        )
        for r in rows
    ]
