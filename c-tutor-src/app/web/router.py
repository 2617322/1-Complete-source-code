# -*- coding: utf-8 -*-
"""路由层：与 Web 框架解耦。

dispatch(method, path, form) -> Response 是纯函数，不依赖 FastAPI，
所以既能被 FastAPI 适配器调用，也能被标准库 http.server 调用，
还能在单元测试里直接调用——不启服务就能测完整流程。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import render


@dataclass
class Response:
    status: int
    body: str = ""
    content_type: str = "text/html; charset=utf-8"
    headers: dict = field(default_factory=dict)

    @classmethod
    def redirect(cls, location: str) -> "Response":
        # 303：POST 之后跳 GET，避免刷新重复提交
        return cls(status=303, headers={"Location": location})


class WebApp:
    def __init__(self, classifier, repo, kps: list, user_id: str = "demo"):
        self.classifier = classifier
        self.repo = repo
        self.kps = kps
        self.user_id = user_id

    # ---------- 辅助 ----------

    def pending(self) -> int:
        return len(self.repo.list_mistakes(self.user_id, only_review=True, limit=200))

    def _index(self, message: str = "", kind: str = "ok", status: int = 200) -> Response:
        rows = self.repo.list_mistakes(self.user_id, limit=100)
        return Response(status, render.index_page(rows, self.kps, self.pending(), message, kind))

    def _review(self, message: str = "", kind: str = "ok", status: int = 200) -> Response:
        rows = self.repo.list_mistakes(self.user_id, only_review=True, limit=100)
        return Response(status, render.review_page(rows, self.kps, self.pending(), message, kind))

    # ---------- 入口 ----------

    def dispatch(self, method: str, path: str, form: dict | None = None) -> Response:
        form = form or {}
        method = method.upper()

        if path == "/health":
            return Response(200, json.dumps({"status": "ok", "pending": self.pending()}),
                            content_type="application/json; charset=utf-8")

        if method == "GET" and path == "/":
            return self._index()
        if method == "GET" and path == "/review":
            return self._review()

        if method == "POST" and path == "/mistakes":
            return self._create(form)
        if method == "POST" and path.startswith("/review/"):
            return self._confirm(path, form)

        return Response(404, render.layout("页面不存在",
                        '<div class="card"><div class="empty">页面不存在。</div></div>'))

    # ---------- 业务 ----------

    def _create(self, form: dict) -> Response:
        stem = (form.get("stem") or "").strip()
        answer = (form.get("answer") or "").strip() or None
        if not stem:
            return self._index("题干不能为空", "bad", status=400)
        try:
            result = self.classifier.classify(stem, answer, user_id=self.user_id)
        except ValueError as exc:
            return self._index(str(exc), "bad", status=400)

        if result.out_of_scope:
            return self._index("这看起来不是 C 语言的题目，已忽略", "warn", status=422)

        if result.degraded:
            message = "模型暂时不可用，已用关键词兜底归类，请到「待确认」里核对"
            kind = "warn"
        elif result.need_review:
            message = "已归类，但置信度偏低，请到「待确认」里核对"
            kind = "warn"
        else:
            message = f'已归类为 {result.kp_id}，置信度 {result.confidence:.0%}'
            kind = "ok"
        return self._index(message, kind)

    def _confirm(self, path: str, form: dict) -> Response:
        try:
            mistake_id = int(path.rsplit("/", 1)[-1])
        except ValueError:
            return self._review("无效的错题编号", "bad", status=400)

        kp_id = (form.get("kp_id") or "").strip()
        try:
            ok = self.classifier.confirm(mistake_id, kp_id)
        except ValueError as exc:
            return self._review(str(exc), "bad", status=400)
        if not ok:
            return self._review("这条错题不存在或已被处理", "bad", status=404)

        return self._review(f"已确认为 {kp_id}，这条将计入掌握度统计", "ok")
