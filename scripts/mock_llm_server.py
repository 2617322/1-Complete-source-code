"""本地假模型：不需要 API Key 也能把整条链路跑通（演示 / 前端联调 / CI 都能用）。

用法：
    python scripts/mock_llm_server.py --port 8130
    # 另开一个终端：
    set LLM_BASE_URL=http://127.0.0.1:8130/v1
    set LLM_API_KEY=mock
    set LLM_MODEL=mock
    python scripts/demo_cli.py --kp loop --difficulty 2 --answer A

它实现了 OpenAI 兼容的 POST /v1/chat/completions，按用户消息里的题型关键词返回不同的题。
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHOICE = {
    "knowledge_point_id": "loop",
    "type": "single_choice",
    "difficulty": 2,
    "stem": "下面程序执行后 s 的值是多少？\nint s=0; for(int i=1;i<=5;i++) s+=i;",
    "code_snippet": None,
    "options": [
        {"key": "A", "text": "15"},
        {"key": "B", "text": "10"},
        {"key": "C", "text": "14"},
        {"key": "D", "text": "5"},
    ],
    "answer": "A",
    "explanation": "1+2+3+4+5=15；选 10 通常是循环条件写成 i<5。",
    "test_cases": [],
}

CODE = {
    "knowledge_point_id": "loop",
    "type": "code",
    "difficulty": 3,
    "stem": "输入一个整数 n，输出 1 到 n 的和。",
    "code_snippet": None,
    "options": [],
    "answer": (
        "#include <stdio.h>\n"
        "int main(void){int n,i,s=0;if(scanf(\"%d\",&n)!=1)return 1;"
        "for(i=1;i<=n;i++)s+=i;printf(\"%d\\n\",s);return 0;}\n"
    ),
    "explanation": "循环累加 1 到 n，注意从 1 开始。",
    "test_cases": [
        {"stdin": "5\n", "expected_stdout": "15\n"},
        {"stdin": "1\n", "expected_stdout": "1\n"},
    ],
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", "replace")

        is_code = "题型：编程题" in body
        payload = CODE if is_code else CHOICE

        content = json.dumps(payload, ensure_ascii=False)
        resp = {
            "id": "mock-1",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }
        data = json.dumps(resp, ensure_ascii=False).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:  # 安静一点
        print("[mock]", fmt % args)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8130)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"mock LLM listening on http://127.0.0.1:{args.port}/v1")
    server.serve_forever()


if __name__ == "__main__":
    main()
