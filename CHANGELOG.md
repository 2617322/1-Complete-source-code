# CHANGELOG

## 2026-12-06

### Docker 前端联调修复
- 修复 Docker Compose 下前端报“后端没有响应：http://127.0.0.1:8000”的问题：`frontend/common.py` 现在优先读取 Compose 注入的 `BACKEND_URL`（如 `http://backend:8000`），再兼容本地 `run.sh` 使用的 `C_TUTOR_API_BASE`，最后才回退到 `127.0.0.1:8000`。
- 连接失败提示补充 Docker 排查信息，避免把“容器网络地址错误”误判为后端没启动。
- `docker-compose.yml` 增加 backend healthcheck，并让 frontend 等 `service_healthy` 后再启动，避免首屏加载时后端尚未就绪。
- README 增加 Docker 启动与 `BACKEND_URL` 排查说明。

### 后端合并
- 将两个 FastAPI 后端合并为唯一入口 `main.py`（端口 8000），C 的 `/api/*` 与 A 的 `/ping`、`/config`、`/wrong-question`、`/weak-points`、`/generate-exercise`、`/judge`、`/ask`、`/wrong-questions` 路径全部保留。
- 根目录误放的 A 入口 `main.py` 与 `database.py`、`models.py`、`llm_client.py`、`seed_data.py`、`services/` 移入 `legacy_backend/root_misfiled/`，不再形成第二个可启动入口。
- 原 C 的 `app/main.py`、`app/router.py` 副本归档为 `legacy_backend/root_misfiled/app_main_original.py`、`app_router_original.py`；运行入口改到 `main.py` + `app/c_api.py`。
- A 模块从 `c-tutor-src/app/` 迁移为 `ctutor/` 包，解决两个包都叫 `app`、无法在同一进程导入的问题。
- 修复 A 的 `app/config.py` 缺 `describe`、`get_llm_model`、`get_llm_base_url`、`get_llm_api_key`、`get_llm_timeout`、`ensure_llm_ready` 等函数导致 `/config`、`/config/test` 500 的问题；统一为 `app/config.py`。
- 修复 A 的 `llm_configured()` 为 async、`allow_rule_fallback()` 永远为 true 的配置错误。
- 将 A 的 FastAPI 真正接到 B 的 `Classifier`（18 知识点、低置信度复核、关键词兜底），不再使用旧的 8 知识点 LLM 客户端。
- 修复自动归类可能写入 `kp_03` 等非法知识点 ID 的问题；统一使用 C01–C18。
- 统一知识点主数据为 18 个 C01–C18；旧 8 个英文 id 通过别名映射兼容。
- 将 A 的 `wrong_questions` 与 B 的 `mistakes` 合并为统一 SQLite 的 `wrong_questions` 表。
- C 的题目与判题记录从内存改为 SQLite 持久化；重启后仍可提交已生成题目，`/api/stats` 不再清零。
- 新增显式离线演示模式：无 `LLM_API_KEY` 且 `ALLOW_RULE_FALLBACK=true` 时，C 出题和 A 问答/归类使用确定性兜底；前端显示“离线演示模式”。
- 修复 `seed_data.py` 指向不存在的 `app/app/data/sample_wrong_questions.json` 的错误；该脚本不再作为运行链路的一部分。

### 前端
- 将原 `fronted/` 的 6 个 HTML 页面迁移为 Streamlit 六页应用，使用 `st.navigation` + `st.Page`；原文件移到 `legacy_html/`。
- 新增 `frontend/pages/home.py`、`ask.py`、`mistake_add.py`、`mistakes.py`、`practice.py`、`stats.py`。
- 原 `fetch` 改为服务端 `httpx` 调用；表单用 `st.form`，状态用 `st.session_state`，确认/错误用 `st.warning` / `st.error` / 勾选确认。
- 修复 `pratice.html` 题库 `BANK = {}` 导致永远无法出题的问题；练习页改调 `/api/exercises` 与 `/api/exercises/{id}/submit`。
- 修复 `stats.html` 重复 doctype/html/head/body、重复 `id=stats`、只读 localStorage 的问题；统计页改读后端 API。
- 修复所有页面写死 `127.0.0.1:8001` 的问题；统一通过 `C_TUTOR_API_BASE` 指向 8000。
- 修复 `mistake-list.html` 用 `innerHTML` 拼接 API 数据造成的存储型 XSS 风险；Streamlit 使用自动转义组件。
- 修复 `askanswer.html` 不检查 `r.ok`、错误时显示 `undefined` 的问题。
- 修复 `mistake-add.html` 只能手动指定旧 8 知识点的问题；支持自动归类或手动选择 18 知识点。
- 新增 `/api/stats/reset` 与统计页的“清空练习记录”确认流程，替代原 `confirm()` + localStorage 清除。

### 主题与工程
- 新增深色主题 `.streamlit/config.toml` 与少量 `frontend/style.css`（只改颜色、字体、圆角、按钮/卡片边框，不使用 `!important` 改布局）。
- 新增 `run.sh` / `run.bat`，一条命令同时启动后端 8000 与前端 8501。
- 重写 `requirements.txt`：移除重复项与未使用的 `openai`、`requests`、`python-multipart`、`python-dotenv`；保留 FastAPI、uvicorn、pydantic、httpx、Streamlit；Streamlit 版本提升到支持 `st.navigation` 的 `>=1.36`。
- 新增 `pytest.ini`，只收集根目录 `tests/`，避免旧 `c-tutor-src/tests` 因同名 `app` 包而误导收集。
- 新增 `tests/test_routes.py`，把 15 个原 API 路径和旧 8 → 18 别名映射固化成契约测试。
- 更新 `README.md`、`.env.example`、`.gitignore`（忽略运行时 SQLite/日志）。
