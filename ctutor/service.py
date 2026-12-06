"""A 模块装配：FastAPI 启动时创建一个 Classifier 单例。"""

from __future__ import annotations

from ctutor.core.config import Settings
from ctutor.db.repository import Repository
from ctutor.services.classifier import Classifier, load_knowledge_points
from ctutor.services.llm_client import LLMCache, LLMClient


def build_classifier() -> Classifier:
    settings = Settings.load(require_key=False)
    kps = load_knowledge_points()
    repo = Repository(settings.db_path)
    repo.sync_knowledge_points(kps)

    cache = LLMCache(settings.db_path) if settings.cache_enabled else None
    llm = LLMClient(settings, cache=cache)
    return Classifier(settings=settings, repo=repo, kps=kps, llm=llm)
