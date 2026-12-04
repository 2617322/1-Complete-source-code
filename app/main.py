"""FastAPI 入口。

启动：
    uvicorn app.main:app --reload
文档：
    http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .router import router

app = FastAPI(
    title="C 语言学习辅导 AI 助教",
    version="0.3.0",
    description=(
        "成长赛道项目 · 第 3 部分：出题与判题约束。\n\n"
        "- POST /api/exercises 生成一道题（不含答案）\n"
        "- POST /api/exercises/{id}/submit 判题（返回解析与正确答案）"
    ),
)

# 本地开发放开跨域；Streamlit 是服务端调用，其实用不到，但方便直接用浏览器调试
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def root() -> dict:
    return {"service": "c-tutor-api", "docs": "/docs", "health": "/api/health"}
