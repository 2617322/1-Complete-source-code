#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标准库开发服务器：没装 FastAPI 也能把页面跑起来。

    python scripts/serve.py          # http://127.0.0.1:8000
    python scripts/serve.py 8080

用途：评审验证、演示、以及没有 pip 环境时的兜底。
生产/容器里仍用 docker compose 起的 uvicorn。
"""
from __future__ import annotations

import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import Settings                                   # noqa: E402
from app.db.repository import Repository                              # noqa: E402
from app.services.classifier import Classifier, load_knowledge_points  # noqa: E402
from app.services.stub_llm import StubLLM                             # noqa: E402
from app.web.router import WebApp                                     # noqa: E402


def build_app() -> WebApp:
    settings = Settings.load(require_key=False)
    repo = Repository(settings.db_path)
    kps = load_knowledge_points()
    repo.sync_knowledge_points(kps)
    llm = StubLLM() if not settings.api_key else None
    if llm is not None:
        print("[warn] 未设置 LLM_API_KEY，使用离线假模型")
    return WebApp(Classifier(settings=settings, repo=repo, kps=kps, llm=llm), repo, kps)


def make_handler(web: WebApp):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CTutorDev/1.0"

        def _handle(self, method: str) -> None:
            parsed = urlparse(self.path)
            form = None
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8") if length else ""
                form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
            result = web.dispatch(method, parsed.path, form)
            body = result.body.encode("utf-8")
            self.send_response(result.status)
            self.send_header("Content-Type", result.content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in result.headers.items():
                self.send_header(key, value)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self):        # noqa: N802
            self._handle("GET")

        def do_POST(self):       # noqa: N802
            self._handle("POST")

        def log_message(self, fmt, *args):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    return Handler


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    web = build_app()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(web))
    print(f"serving on http://127.0.0.1:{port}  (Ctrl+C 退出)")
    server.serve_forever()


if __name__ == "__main__":
    main()
