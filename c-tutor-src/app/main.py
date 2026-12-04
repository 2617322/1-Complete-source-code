# -*- coding: utf-8 -*-
"""FastAPI 入口（薄适配层）。

业务逻辑全在 app/web/router.py，这里只负责：
    1. 启动时装配依赖（配置、数据库、分类器）
    2. 把 HTTP 请求翻译成 dispatch() 调用
换成 Flask / Django 时，这个文件重写即可，路由和渲染不用动。

启动：uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import Response as RawResponse

from .core.config import Settings
from .db.repository import Repository
from .services.classifier import Classifier, load_knowledge_points
from .services.stub_llm import StubLLM
from .web.router import WebApp


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 缺密钥也会正常起服务，但会打印警告并退化为离线假模型，方便评审先看流程
    settings = Settings.load(require_key=False)
    repo = Repository(settings.db_path)
    kps = load_knowledge_points()
    repo.sync_knowledge_points(kps)

    llm = StubLLM() if not settings.api_key else None
    if llm is not None:
        print("[warn] 未设置 LLM_API_KEY，使用离线假模型；归结果为演示用，不代表真实效果")

    app.state.web = WebApp(Classifier(settings=settings, repo=repo, kps=kps, llm=llm), repo, kps)
    yield


app = FastAPI(title="C 语言错题助教", lifespan=lifespan)


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def route(request: Request, path: str):
    form = dict(await request.form()) if request.method == "POST" else None
    result = request.app.state.web.dispatch(request.method, "/" + path, form)
    return RawResponse(
        content=result.body,
        status_code=result.status,
        media_type=result.content_type,
        headers=result.headers,
    )
