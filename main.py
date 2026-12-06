"""统一 FastAPI 入口。

启动：
    uvicorn main:app --host 127.0.0.1 --port 8000

原来的两个后端路径全部保留：
- C：/api/health、/api/knowledge-points、/api/exercises、/api/exercises/{id}/submit、/api/stats
- A：/ping、/config、/config/test、/wrong-question、/weak-points、
       /generate-exercise、/judge、/ask、/wrong-questions
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import catalog, config
from app.c_api import router as c_router
from app.config import ConfigError
from app.db import init_db, sync_knowledge_points
from ctutor.api import router as a_router
from ctutor.service import build_classifier

logger = logging.getLogger("c_tutor")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    sync_knowledge_points(catalog.all_points())
    app.state.classifier = build_classifier()

    if not config.llm_configured():
        if config.allow_rule_fallback():
            logger.warning(
                "没有 LLM_API_KEY，已启用离线演示模式（ALLOW_RULE_FALLBACK=true）。"
                "前端会显示离线标识；配置 Key 后重启即可走真实模型。"
            )
        else:
            logger.warning(
                "没有 LLM_API_KEY，且 ALLOW_RULE_FALLBACK=false："
                "出题/问答/自动归类会返回 503。请在 %s 中配置。",
                config.ENV_FILE,
            )
    yield


app = FastAPI(
    title="C 语言学习辅导 AI 助教",
    version="2.0.0",
    description=(
        "统一后端：C 出题/判题 + A 错题/问答。\n\n"
        "文档：/docs\n"
        "前端：Streamlit（默认 http://127.0.0.1:8501）"
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(c_router)
app.include_router(a_router)


@app.exception_handler(ConfigError)
async def config_error_handler(request, exc: ConfigError):
    return JSONResponse(
        status_code=503,
        content={
            "detail": str(exc),
            "hint": "修改项目根目录的 .env 后重启后端；可访问 /config 查看配置状态",
        },
    )


@app.get("/")
def root() -> dict:
    return {
        "service": "c-tutor-api",
        "version": app.version,
        "docs": "/docs",
        "health": "/api/health",
        "config": "/config",
        "ui": "http://127.0.0.1:8501",
        "offline_mode": config.offline_mode(),
    }
