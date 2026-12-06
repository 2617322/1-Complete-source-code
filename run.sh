#!/usr/bin/env bash
# 一条命令同时启动 FastAPI 后端（8000）和 Streamlit 前端（8501）。
# Linux / macOS / Windows Git Bash 均可使用。
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

BACKEND_PORT="${BACKEND_PORT:-8000}"
STREAMLIT_PORT="${STREAMLIT_PORT:-8501}"
API_BASE="http://127.0.0.1:${BACKEND_PORT}"
export C_TUTOR_API_BASE="$API_BASE"

# 优先使用项目虚拟环境，其次 PYTHON，最后在 python / python3 中找一个装好依赖的。
CANDIDATES=()
if [ -n "${PYTHON:-}" ]; then
  CANDIDATES+=("$PYTHON")
fi
if [ -x ".venv/Scripts/python.exe" ]; then
  CANDIDATES+=(".venv/Scripts/python.exe")
elif [ -x ".venv/bin/python" ]; then
  CANDIDATES+=(".venv/bin/python")
fi
CANDIDATES+=(python python3)

PY=""
for candidate in "${CANDIDATES[@]}"; do
  if { command -v "$candidate" >/dev/null 2>&1 || [ -x "$candidate" ]; } \
     && "$candidate" -c "import fastapi, uvicorn, streamlit, httpx" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done

if [ -z "$PY" ]; then
  echo "[错误] 找不到能导入 fastapi/uvicorn/streamlit/httpx 的 Python。"
  echo "请先执行：python -m pip install -r requirements.txt"
  echo "或用 PYTHON=/path/to/python bash run.sh 指定解释器。"
  exit 1
fi

mkdir -p logs
BACKEND_LOG="logs/backend-${BACKEND_PORT}.log"
BACK_PID=""
UI_PID=""

cleanup() {
  trap - EXIT INT TERM
  if [ -n "$UI_PID" ] && kill -0 "$UI_PID" 2>/dev/null; then
    kill "$UI_PID" 2>/dev/null || true
  fi
  if [ -n "$BACK_PID" ] && kill -0 "$BACK_PID" 2>/dev/null; then
    kill "$BACK_PID" 2>/dev/null || true
  fi
  wait "$UI_PID" 2>/dev/null || true
  wait "$BACK_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[1/2] 启动统一 FastAPI 后端：$API_BASE"
"$PY" -m uvicorn main:app --host 127.0.0.1 --port "$BACKEND_PORT" --log-level info \
  >"$BACKEND_LOG" 2>&1 &
BACK_PID=$!

READY=0
TRIES=0
while [ "$TRIES" -lt 40 ]; do
  TRIES=$((TRIES + 1))
  if ! kill -0 "$BACK_PID" 2>/dev/null; then
    echo "[错误] 后端进程已退出，日志："
    tail -n 40 "$BACKEND_LOG" 2>/dev/null || true
    exit 1
  fi
  if "$PY" - "$API_BASE" >/dev/null 2>&1 <<'PY'
import sys
import urllib.request

url = sys.argv[1] + "/api/health"
with urllib.request.urlopen(url, timeout=1) as response:
    if response.status != 200:
        raise SystemExit(1)
PY
  then
    READY=1
    break
  fi
  sleep 1
done

if [ "$READY" -ne 1 ]; then
  echo "[错误] 后端 40 秒内没有就绪，日志："
  tail -n 60 "$BACKEND_LOG" 2>/dev/null || true
  exit 1
fi

echo "[2/2] 启动 Streamlit 前端：http://127.0.0.1:${STREAMLIT_PORT}"
echo "     后端文档：${API_BASE}/docs"
echo "     按 Ctrl+C 同时停止前后端。"
echo

"$PY" -m streamlit run frontend/app.py \
  --server.address 127.0.0.1 \
  --server.port "$STREAMLIT_PORT" \
  --server.headless true \
  --browser.gatherUsageStats false &
UI_PID=$!

wait "$UI_PID"
